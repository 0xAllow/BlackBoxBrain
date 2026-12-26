"""Bounds and validates saved map versions carried in the encrypted workspace."""
import json
from .errors import ServiceError


def validate_map_versions(data, validate_canvas, valid_map_reference):
    versions = data.get('mapVersions', [])
    if not isinstance(versions, list) or len(versions) > 24:
        raise ServiceError('Invalid map history.', 400)
    valid = {entry['id'] for entry in data['notes'] if entry['kind'] == 'canvas'}
    valid.update(row['entry']['id'] for row in data['ideaMap'].get('mapTrash', []))
    per_map = {}
    for version in versions:
        if not isinstance(version, dict) or set(version) != {'mapId', 'savedAt', 'canvas'}:
            raise ServiceError('Invalid map version.', 400)
        map_id, at, canvas = version['mapId'], version['savedAt'], version['canvas']
        if not valid_map_reference(map_id) or map_id not in valid or type(at) is not int or not 0 <= at <= 8640000000000000:
            raise ServiceError('Invalid map history reference.', 400)
        per_map[map_id] = per_map.get(map_id, 0) + 1
        if per_map[map_id] > 8 or not isinstance(canvas, dict) or not {'nodes', 'edges'} <= set(canvas) or set(canvas) - {'nodes', 'edges', 'creativeTour'}:
            raise ServiceError('Invalid map history canvas.', 400)
        validate_canvas({**canvas, 'zoom': 1, 'panX': 0, 'panY': 0})
        if 'creativeTour' in canvas:
            tour = canvas['creativeTour']
            ids = {card['id'] for card in canvas['nodes']}
            if not isinstance(tour, list) or not 1 <= len(tour) <= 50 or not all(isinstance(item, str) and item in ids for item in tour) or len(tour) != len(set(tour)):
                raise ServiceError('Invalid map history tour.', 400)
    try:
        # Match the browser's UTF-8 size bound, including non-ASCII and escaped surrogates.
        raw = json.dumps(versions, ensure_ascii=False, separators=(',', ':')).encode('utf-8', 'backslashreplace')
    except (TypeError, ValueError, RecursionError):
        raise ServiceError('Invalid map history encoding.', 400)
    if len(raw) > 1024 * 1024:
        raise ServiceError('Map history exceeds its size limit.', 400)
