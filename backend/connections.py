"""Encrypted historical verification, distinct from current network availability."""
import hashlib,json
from datetime import datetime,timezone

def identity(c):
    fields=['kind','endpoint','protocol','auth_type','model','api_key']
    return hashlib.sha256(json.dumps({k:c.get(k) for k in fields},sort_keys=True).encode()).hexdigest()
def parameters(c):
    values=[identity(c),c.get('reasoning'),c.get('temperature'),c.get('output_tokens')]
    if c.get('streaming',True) is False:values.append(False)
    return hashlib.sha256(json.dumps(values,sort_keys=True).encode()).hexdigest()
def read(store,key,c):
    info=store.read('connections',key,{})[1].get(c['id'],{})
    if info.get('identity')!=identity(c):return {}
    result={k:v for k,v in info.items() if k not in {'identity','parameters'}}
    if info.get('parameters')!=parameters(c):
        result.pop('inference_verified_at',None);result['inference_verified']=False
        if result.get('status')=='Connected':result['status']='Metadata verified' if result.get('credentials_verified_at') else 'Unverified'
    result['availability']='Historical verification only; current availability is not continuously monitored.'
    return result

def record(store,key,c,info,error=None):
    with store.lock:
        all_status=store.read('connections',key,{})[1];old=read(store,key,c)
        now=datetime.now(timezone.utc).isoformat();value={**old,'identity':identity(c),'parameters':parameters(c),'checked_at':now}
        if error:
            value.update(status='Error',error=error,inference_verified=False)
            value.pop('inference_verified_at',None)
        else:
            value['metadata_error']=info.get('metadata_error','')
            value.update(status='Unverified' if info.get('manual_model') else 'Connected' if info.get('inference_verified') else 'Metadata verified',error='')
            if info.get('status') in {'Connected','Metadata verified'}:value.update(credentials_verified_at=now,model_verified=True)
            if info.get('inference_verified'):value.update(inference_verified_at=now,inference_verified=True)
            for k in ['reasoning_values','temperature_supported','max_output_tokens']:
                if k in info:value[k]=info[k]
        all_status[c['id']]=value
        while len(all_status)>1000:del all_status[next(iter(all_status))]
        store.write('connections',key,all_status)
