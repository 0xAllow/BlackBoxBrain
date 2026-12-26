"""Safe authentication facts; never expose keys, key hashes or header values."""
import hmac
from .connections import parameters
from .models import credential
from .protocols import headers

def diagnostics(c,stored,entered=False):
    if c['endpoint']!='https://api.openai.com/v1':return {}
    value=credential(c.get('api_key',''),True)
    saved=credential(stored.get('api_key',''),True) if stored else None
    outbound=headers(c).get('Authorization','') if value else ''
    return {'host':'api.openai.com','authentication':'Bearer','credential_source':'entered' if entered else 'stored',
            'credential_present':bool(value),'authorization_matches_credential':bool(value) and hmac.compare_digest(outbound.encode(),('Bearer '+value).encode()),
            'credential_matches_saved':hmac.compare_digest(value.encode(),saved.encode()) if saved is not None else None,
            'configuration_matches_saved':bool(stored and parameters(c)==parameters(stored)),
            'storage_authenticated':bool(stored)}

def record_discovery(store,key,c,info):
    # Testing unsaved settings must not replace the status of an existing saved key.
    current=next((v for v in store.read('models',key,{})[1].get('configs',[]) if v['id']==c['id']),None)
    if current and parameters(c)!=parameters(current):return
    from .connections import record
    record(store,key,c,info)
