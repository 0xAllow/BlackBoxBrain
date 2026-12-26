"""Bounds for private project dossiers and resumable workspace positions."""
from .errors import ServiceError


def validate_workbench(value):
    def fail():
        raise ServiceError('Invalid work dossier or resume capsule.', 400)

    def fields(record, names):
        if not isinstance(record, dict) or set(record) != set(names.split()):
            fail()

    def string(text, limit, required=False):
        if not isinstance(text, str) or len(text) > limit or (required and not text.strip()):
            fail()

    fields(value, 'dossiers')
    dossiers = value['dossiers']
    if not isinstance(dossiers, list) or len(dossiers) > 40:
        fail()
    ids = set()
    for dossier in dossiers:
        fields(dossier, 'id question conclusion openItems sources capsule')
        string(dossier['id'], 128, True)
        if dossier['id'] in ids:
            fail()
        ids.add(dossier['id'])
        string(dossier['question'], 240, True)
        string(dossier['conclusion'], 6000)
        string(dossier['openItems'], 6000)
        if not isinstance(dossier['sources'], list) or len(dossier['sources']) > 40:
            fail()
        for source in dossier['sources']:
            fields(source, 'kind ref label excerpt')
            if source['kind'] not in ('note', 'map', 'document', 'pdf', 'ocr'):
                fail()
            string(source['ref'], 128, source['kind'] in ('note', 'map'))
            if source['kind'] in ('document', 'pdf', 'ocr') and source['ref']:
                fail()
            string(source['label'], 240, True)
            string(source['excerpt'], 3000)
        capsule = dossier['capsule']
        if capsule is not None:
            fields(capsule, 'ref nextStep scroll')
            string(capsule['ref'], 128)
            string(capsule['nextStep'], 1000)
            if type(capsule['scroll']) is not int or not 0 <= capsule['scroll'] <= 10_000_000:
                fail()
