"""Validation for recoverable records carried inside the encrypted workspace."""
from .errors import ServiceError


def validate_trash(data, active, archived, valid_ref, validate_canvas, validate_note):
    rows = data.get('workspaceTrash', [])
    if not isinstance(rows, list) or len(rows) > 500:
        raise ServiceError('Invalid workspace trash.', 400)
    maps = {entry['id'] for entry in data['notes'] if entry['kind'] == 'canvas'} | archived
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or type(row.get('deletedAt')) is not int or not 0 <= row['deletedAt'] <= 8640000000000000:
            raise ServiceError('Invalid workspace trash row.', 400)
        entry = row.get('entry')
        if not isinstance(entry, dict) or not isinstance(entry.get('id'), str):
            raise ServiceError('Invalid item in workspace trash.', 400)
        identifier = entry['id']
        kind = row.get('kind')
        common = {'kind', 'entry', 'deletedAt'}
        if kind == 'folder':
            children=entry.get('notes')
            title=entry.get('title')
            if set(row)!=common or not isinstance(title,str) or not title or len(title)>1000 or not isinstance(children,list) or len(children)>10000:
                raise ServiceError('Invalid archived folder.',400)
            moved=entry.get('moved',[])
            if not isinstance(moved,list) or len(moved)>10000 or not all(isinstance(x,str) for x in moved) or not isinstance(entry.get('destination',''),str):
                raise ServiceError('Invalid archived folder references.',400)
            style=entry.get('style',{})
            import re
            if not isinstance(style,dict) or set(style)-{'bold','color'} or type(style.get('bold',False)) is not bool or not re.fullmatch(r'#[0-9a-fA-F]{6}',str(style.get('color','#000000'))):
                raise ServiceError('Invalid archived folder style.',400)
            for child in children:
                if not isinstance(child,dict) or child.get('kind')!='note' or child.get('folder')!=title:
                    raise ServiceError('Invalid archived folder contents.',400)
                validate_note(child)
                cid=child['id']
                if cid in active or cid in archived or ('note',cid) in seen:raise ServiceError('Duplicate archived note.',400)
                seen.add(('note',cid))
            key=('folder',identifier)
        elif kind == 'note':
            if set(row) != common or entry.get('kind') != 'note' or identifier in active or identifier in archived:
                raise ServiceError('Invalid note in workspace trash.', 400)
            validate_note(entry)
            key = ('note', identifier)
        elif kind == 'card':
            parent = row.get('mapId')
            if set(row) != common | {'mapId', 'edges', 'tourIndex'} or not valid_ref(parent) or parent not in maps:
                raise ServiceError('Invalid parent of card in workspace trash.', 400)
            validate_canvas({'nodes': [entry], 'edges': [], 'zoom': 1, 'panX': 0, 'panY': 0})
            tour = row['tourIndex']
            edges = row['edges']
            if type(tour) is not int or not -1 <= tour < 10000 or not isinstance(edges, list) or len(edges) > 30000:
                raise ServiceError('Invalid archived card position or connections.', 400)
            for edge in edges:
                if not isinstance(edge, dict) or not isinstance(edge.get('from'), str) or not isinstance(edge.get('to'), str) or identifier not in (edge['from'], edge['to']):
                    raise ServiceError('Invalid archived card connection.', 400)
            key = ('card', parent, identifier)
        else:
            raise ServiceError('Invalid workspace trash item type.', 400)
        if key in seen:
            raise ServiceError('Duplicate item in workspace trash.', 400)
        seen.add(key)
