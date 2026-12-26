"""Bounded encrypted daily/model/session aggregates. Unknown counts stay unknown."""
from datetime import datetime,timezone

EMPTY={'input_tokens':0,'output_tokens':0,'total_tokens':0,'calls':0,'unreported_calls':0,'estimated_cost_usd':0.0,'priced_calls':0,'unpriced_calls':0}
def add(bucket,usage):
    bucket.setdefault('estimated_cost_usd',0.0);bucket.setdefault('priced_calls',0);bucket.setdefault('unpriced_calls',bucket['calls'])
    bucket['calls']+=1
    cost=usage.get('estimated_cost_usd')
    if type(cost) in {int,float} and cost>=0:
        bucket['estimated_cost_usd']=round(bucket['estimated_cost_usd']+cost,10);bucket['priced_calls']+=1
    else:bucket['unpriced_calls']+=1
    if usage.get('input_tokens') is None or usage.get('output_tokens') is None:bucket['unreported_calls']+=1
    for key in ['input_tokens','output_tokens','total_tokens']:
        value=usage.get(key)
        if type(value) is int and value>=0:bucket[key]+=value

def read_usage(store,key):
    return store.read('usage',key,{})[1] or {'totals':dict(EMPTY),'models':{},'days':{},'sessions':{}}

def validate_usage(stats):
    import math
    groups=[stats[k] for k in ('models','days','sessions')]
    if not all(isinstance(group,dict) for group in groups):raise ValueError()
    for bucket in [stats['totals'],*(item for group in groups for item in group.values())]:
        if not isinstance(bucket,dict) or not {'calls','input_tokens','output_tokens','total_tokens','unreported_calls'}<=bucket.keys():
            raise ValueError()
        if not all(type(v) in (float,int) and math.isfinite(v) and v>=0 for v in bucket.values()):raise ValueError()

def record(store,session,result):
    if not result.get('cached'):
        for extra in result.get('extra_usage',[]):record(store,session,extra)
    if not result.get('failed'):session.active={k:result.get(k) for k in ['provider','model','variant','configuration_id']}
    if result.get('cached'):return
    stats=read_usage(store,session.key)
    provider=result['provider'];model=result['model'];variant=result.get('variant') or model;identity=provider+' / '+model+' / '+variant
    usage=result.get('usage',{});day=datetime.now(timezone.utc).date().isoformat()
    add(stats['totals'],usage)
    for group,key in [('models',identity),('days',day),('sessions',session.usage_id)]:
        bucket=stats[group].setdefault(key,dict(EMPTY));add(bucket,usage)
    # Keep lifetime totals while bounding the detailed history.
    for group,limit in [('models',200),('days',365),('sessions',50)]:
        while len(stats[group])>limit:del stats[group][next(iter(stats[group]))]
    store.write('usage',session.key,stats)

def provider_usage(data,local=False):
    raw=data if local else data.get('usage',{})
    if not isinstance(raw,dict):raw={}
    def count(key):
        value=raw.get(key);return value if type(value) is int and value>=0 else None
    inputs=count('prompt_eval_count' if local else 'prompt_tokens');outputs=count('eval_count' if local else 'completion_tokens')
    total=count('total_tokens') if not local else None
    if total is None and inputs is not None and outputs is not None:total=inputs+outputs
    return {'input_tokens':inputs,'output_tokens':outputs,'total_tokens':total,'source':'provider-reported' if inputs is not None or outputs is not None else 'unavailable','estimated':False}


def priced_usage(model,data,usage):
    """Standard text rate snapshot, 2026-12-04. Never infer prices for unknown models."""
    rates={'gpt-6-sol':(2.0,.2,10.0),'gpt-6-luna':(.1,.01,.5)}
    if model not in rates or data.get('service_tier','default') not in {'default','standard'}:return usage
    inputs=usage.get('input_tokens');outputs=usage.get('output_tokens')
    details=data.get('usage',{}).get('prompt_tokens_details') or {}
    cached=details.get('cached_tokens')
    if not all(type(v) is int and v>=0 for v in [inputs,outputs,cached]) or cached>inputs or inputs>272000 or details.get('cache_creation_tokens',0):return usage
    input_rate,cached_rate,output_rate=rates[model]
    return {**usage,'estimated_cost_usd':round(((inputs-cached)*input_rate+cached*cached_rate+outputs*output_rate)/1000000,10),'pricing_date':'2026-12-04','pricing_source':'https://developers.openai.com/api/docs/models/'+model,'pricing_basis':'Standard text tokens; excludes taxes, regional premiums and account discounts'}
