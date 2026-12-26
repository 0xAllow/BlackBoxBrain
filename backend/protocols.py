"""Explicit wire protocols. Provider display names never choose request formats."""
import json
from urllib.parse import quote
import httpx
from .errors import ServiceError
from .usage import provider_usage
PROTOCOLS={'openai','hermes','ollama','anthropic','gemini'}

def protocol(c):return c.get('protocol') or ('ollama' if c['provider']=='Ollama' else 'openai')
def headers(c):
    auth=c.get('auth_type',('none' if c['kind']=='Local' else 'bearer'));key=c.get('api_key','')
    if c['endpoint']=='https://api.openai.com/v1':
        from .models import credential
        auth='bearer';key=credential(key,True)
    if auth!='none' and not key:raise ServiceError('The selected authentication type requires a credential.',400)
    h={}
    if auth=='bearer':h['Authorization']='Bearer '+key
    elif auth in {'x-api-key','x-goog-api-key'}:h[auth]=key
    if protocol(c)=='anthropic':h['anthropic-version']='2023-06-01'
    return h

async def request(router,c,path,method='GET',payload=None):
    url=c['endpoint'].rstrip('/')+path;h=headers(c)
    try:
        if c['kind']=='Cloud':
            raw,_,_=await router.public_http.request(url,method=method,payload=payload,headers=h)
        else:
            async with httpx.AsyncClient(transport=router.local_transport,trust_env=False,timeout=router.config.ai_timeout,follow_redirects=False) as client:
                async with client.stream(method,url,headers=h,json=payload if method!='GET' else None) as response:
                    content=bytearray()
                    async for part in response.aiter_bytes():
                        content.extend(part)
                        if len(content)>4*1024*1024:raise ServiceError('Provider response exceeds the size limit.',502)
                    raw=bytes(content)
                    if response.status_code>=300:
                        from .network import provider_error
                        raise provider_error(response.status_code,raw[:16384])
        result=json.loads(raw)
        if isinstance(result,dict) and result.get('error'):
            from .network import provider_error
            raise provider_error(None,raw[:16384])
        if not isinstance(result,dict):raise ValueError()
        return result
    except httpx.HTTPStatusError as error:
        from .network import provider_error
        raise provider_error(error.response.status_code,error.response.content[:16384])
    except (httpx.HTTPError,ValueError,TypeError):raise ServiceError('Provider request failed or returned invalid JSON. Check the endpoint, protocol and network connection.',502)

async def catalog(c,router):
    p=protocol(c);ids=[];cursor=''
    for _ in range(10):
        path='/api/tags' if p=='ollama' else '/models'+cursor
        try:data=await request(router,c,path)
        except ServiceError as error:
            if c['endpoint']!='https://api.openai.com/v1' and any('HTTP '+str(code) in error.message for code in [404,405,501]):return {'models':[],'truncated':False,'discovery_supported':False}
            raise
        if p=='ollama':
            ids=[m['name'] for m in data.get('models',[]) if isinstance(m,dict) and isinstance(m.get('name'),str) and not m.get('remote_model') and not m.get('remote_host') and ':cloud' not in m['name']];break
        if p=='gemini':
            ids.extend(m['name'].removeprefix('models/') for m in data.get('models',[]) if isinstance(m,dict) and isinstance(m.get('name'),str) and 'generateContent' in m.get('supportedGenerationMethods',[]))
            token=data.get('nextPageToken');cursor='?pageToken='+quote(str(token),safe='') if token else ''
        else:
            ids.extend(m['id'] for m in data.get('data',[]) if isinstance(m,dict) and isinstance(m.get('id'),str))
            token=data.get('last_id') if p=='anthropic' and data.get('has_more') else None
            cursor='?after_id='+quote(str(token),safe='') if token else ''
        if not cursor:break
    return {'models':sorted(set(ids))[:5000],'truncated':bool(cursor)}

async def discover(c,router):
    p=protocol(c);model=c['model'];reasoning=[];temperature=False;limit=None;size=0
    if p=='ollama':
        data=await request(router,c,'/api/tags');models=[m for m in data.get('models',[]) if isinstance(m,dict) and isinstance(m.get('name'),str) and not m.get('remote_model') and not m.get('remote_host') and ':cloud' not in m['name']]
        variants=[m['name'] for m in models];selected=next((m for m in models if m['name']==model),None)
        if not selected:raise ServiceError('The exact local model is not installed.',409)
        info=await request(router,c,'/api/show','POST',{'model':model})
        if info.get('remote_model') or info.get('remote_host'):raise ServiceError('Cloud-backed Ollama models are not accepted as Local AI.',400)
        if info.get('capabilities') and 'completion' not in info['capabilities']:raise ServiceError('This model does not support text generation.',400)
        reasoning=info.get('thinking',{}).get('values',[]);reasoning=reasoning if isinstance(reasoning,list) and reasoning!=[False] else []
        temperature=True;size=selected.get('size',0)
    elif p=='gemini':
        data=await request(router,c,'/models/'+quote(model.removeprefix('models/'),safe=''))
        if 'generateContent' not in data.get('supportedGenerationMethods',['generateContent']):raise ServiceError('This model does not support generateContent.',400)
        variants=[data.get('name',model).removeprefix('models/')];temperature='temperature' in data;limit=data.get('outputTokenLimit')
    elif p=='anthropic':
        data=await request(router,c,'/models/'+quote(model,safe=''));variants=[data.get('id',model)];limit=data.get('max_tokens')
    elif c['endpoint']!='https://api.openai.com/v1':
        listing=await catalog(c,router)
        variants=listing['models']
        # A public catalogue (e.g. OpenRouter) says nothing about the supplied key.
        listed=model in variants
        return dict(status='Model listed' if listed else 'Unverified',manual_model=True,
                    model_verified=listed,credentials_verified=False,inference_verified=False,
                    variants=variants,reasoning_values=[],temperature_supported=False,size=0,max_output_tokens=None,
                    metadata_error='Model listed. Credentials and generation untested.' if listed else 'Model not listed. Check the exact ID.')
    else:
        variants=[]
        try:
            detail=await request(router,c,'/models/'+quote(model,safe=''))
            if detail.get('id')!=model:raise ServiceError('Provider returned a different model identifier.',502)
            variants=[model]
        except ServiceError as error:
            if any('HTTP '+str(code) in error.message for code in [403,404,405,501]):
                return {'status':'Unverified','manual_model':True,'reasoning_values':[],'temperature_supported':False,'max_output_tokens':None,'variants':[],'size':0,'metadata_error':error.message}
            raise
        if c['endpoint']=='https://api.openai.com/v1':
            from .models import OPENAI_REASONING
            reasoning=OPENAI_REASONING.get(model,[]) 
            temperature=model in {'gpt-4o','gpt-4o-mini','gpt-4.1','gpt-4.1-mini','gpt-4.1-nano'}
    return {'status':'Metadata verified','credentials_verified':True,'model_verified':True,'inference_verified':False,'reasoning_values':[v for v in reasoning if type(v) in {str,bool}],'temperature_supported':temperature,'max_output_tokens':limit,'variants':variants,'size':size}

async def generate(c,router,messages,settings,info):
    try:return await _generate(c,router,messages,settings,info)
    except (ValueError,TypeError,KeyError,IndexError,AttributeError):
        raise ServiceError('Unsupported provider response. Check the protocol and model.',502,'invalid_response') from None

async def _generate(c,router,messages,settings,info):
    p=protocol(c);model=c['model'];maximum=c.get('output_tokens') or settings['max_output_tokens'];reason=c.get('reasoning');temp=c.get('temperature')
    if type(info.get('max_output_tokens')) is int:maximum=min(maximum,info['max_output_tokens'])
    if reason is not None and reason not in info['reasoning_values']:raise ServiceError('Reasoning setting is unsupported by this exact model. Choose Provider default or a verified supported value.',400,'unsupported_reasoning')
    if temp is not None and not info['temperature_supported']:raise ServiceError('Temperature is not verified for this model.',400)
    if p=='ollama':
        payload={'model':model,'messages':messages,'stream':False,'options':{'num_predict':maximum,'num_ctx':16384},'keep_alive':'2m'}
        if reason is not None:payload['think']=reason
        if temp is not None:payload['options']['temperature']=temp
        data=await request(router,c,'/api/chat','POST',payload);text=data.get('message',{}).get('content');usage=provider_usage(data,True)
    elif p=='anthropic':
        payload={'model':model,'system':messages[0]['content'],'messages':messages[1:],'max_tokens':maximum}
        data=await request(router,c,'/messages','POST',payload);text='\n'.join(b['text'] for b in data.get('content',[]) if b.get('type')=='text');u=data.get('usage',{})
        inputs=u.get('input_tokens');cache=[u.get(k,0) for k in ['cache_creation_input_tokens','cache_read_input_tokens']]
        if type(inputs) is int and all(type(v) is int for v in cache):inputs+=sum(cache)
        usage=provider_usage({'usage':{'prompt_tokens':inputs,'completion_tokens':u.get('output_tokens')}})
    elif p=='gemini':
        config={'maxOutputTokens':maximum}
        if temp is not None:config['temperature']=temp
        payload={'systemInstruction':{'parts':[{'text':messages[0]['content']}]},'contents':[{'role':'model' if m['role']=='assistant' else 'user','parts':[{'text':m['content']}]} for m in messages[1:]],'generationConfig':config}
        data=await request(router,c,'/models/'+quote(model.removeprefix('models/'),safe='')+':generateContent','POST',payload)
        text='\n'.join(part['text'] for candidate in data.get('candidates',[])[:1] for part in candidate.get('content',{}).get('parts',[]) if 'text' in part and not part.get('thought'))
        u=data.get('usageMetadata',{});out=u.get('candidatesTokenCount')
        if type(out) is int and type(u.get('thoughtsTokenCount',0)) is int:out+=u.get('thoughtsTokenCount',0)
        usage=provider_usage({'usage':{'prompt_tokens':u.get('promptTokenCount'),'completion_tokens':out,'total_tokens':u.get('totalTokenCount')}})
    elif c['endpoint']=='https://api.openai.com/v1':
        payload={'model':model,'instructions':messages[0]['content'],'input':messages[1:],'max_output_tokens':maximum,'store':False}
        if reason is not None:payload['reasoning']={'effort':reason}
        if temp is not None:payload['temperature']=temp
        data=await request(router,c,'/responses','POST',payload)
        text='\n'.join(part['text'] for item in data.get('output',[]) if item.get('type')=='message' for part in item.get('content',[]) if part.get('type')=='output_text' and isinstance(part.get('text'),str))
        u=data.get('usage') or {}
        normalized={'usage':{'prompt_tokens':u.get('input_tokens'),'completion_tokens':u.get('output_tokens'),'total_tokens':u.get('total_tokens'),'prompt_tokens_details':u.get('input_tokens_details')}}
        usage=provider_usage(normalized)
        from .usage import priced_usage
        usage=priced_usage(model,normalized,usage)
        if data.get('status')=='failed' and data.get('error'):
            from .network import provider_error
            error=provider_error(None,json.dumps({'error':data['error']}).encode());error.usage=usage;raise error
        if data.get('status') in {'failed','queued','in_progress','cancelled','incomplete'}:
            error=ServiceError('Provider returned an unsuccessful response state. No automatic retry was made.',502,'provider_response_state');error.usage=usage;raise error
    else:
        payload={'model':model,'messages':messages,'max_completion_tokens' if c['endpoint']=='https://api.openai.com/v1' else 'max_tokens':maximum}
        if reason is not None:payload['reasoning_effort']=reason
        if temp is not None:payload['temperature']=temp
        data=await request(router,c,'/chat/completions','POST',payload)
        try:text=data['choices'][0]['message']['content']
        except (KeyError,IndexError,TypeError):raise ServiceError('Unsupported OpenAI-compatible response.',502)
        usage=provider_usage(data)
    if (p=='ollama' and (data.get('done_reason')=='length' or data.get('done') is False)
        or p=='anthropic' and data.get('stop_reason') in {'max_tokens','tool_use','pause_turn','model_context_window_exceeded'}
        or p=='gemini' and (data.get('candidates') or [{}])[0].get('finishReason','STOP')!='STOP'
        or p in {'openai','hermes'} and c['endpoint']!='https://api.openai.com/v1'
           and data['choices'][0].get('finish_reason') in {'length','content_filter','error','tool_calls','function_call'}):
        error=ServiceError('Provider returned an incomplete answer. Check output limits and model settings.',502,'incomplete_response')
        error.usage=usage
        raise error
    if not isinstance(text,str) or not text.strip():
        category='output_limit' if p=='openai' and (data.get('incomplete_details') or {}).get('reason')=='max_output_tokens' else 'empty_output'
        error=ServiceError('Provider returned no visible text. The output budget may have been used for reasoning; increase the limit or select a lower supported effort. No automatic retry was made.',502,category);error.usage=usage;raise error
    if p=='openai' and c['endpoint']=='https://api.openai.com/v1' and 'choices' in data:
        from .usage import priced_usage
        usage=priced_usage(model,data,usage)
    if len(text)>100000:raise ServiceError('Response exceeds the 100,000 character limit.',502,'response_limit')
    return text,usage
