"""Bounded provider streaming. No SDK, tools, retries or credential-bearing redirects."""
import asyncio
import codecs
import json
from urllib.parse import quote
import httpcore
import httpx
from .errors import ServiceError
from .network import PublicTransport,normalize_public_url,provider_error
from .protocols import headers,protocol
from .usage import provider_usage,priced_usage

async def wire_events(c,router,path,payload):
    cloud=c['kind']=='Cloud'
    url=c['endpoint'].rstrip('/')+path
    if cloud:
        url=normalize_public_url(url)
        if not url.startswith('https://'):raise ServiceError('Cloud endpoints require HTTPS.',400)
    transport=(getattr(router.public_http,'transport',None) or PublicTransport()) if cloud else router.local_transport
    limit=router.config.ai_timeout
    trace={'host':url.split('/')[2],'path':path,'model':c['model'],'reasoning':c.get('reasoning'),'max_output_tokens':payload.get('max_output_tokens',payload.get('max_tokens')),'streaming':True}
    try:
        async with asyncio.timeout(limit),httpx.AsyncClient(transport=transport,trust_env=False,follow_redirects=False,timeout=httpx.Timeout(limit,connect=10)) as client:
            async with client.stream('POST',url,headers={**headers(c),'Accept-Encoding':'identity'},json=payload) as response:
                trace['upstream_http_status']=response.status_code
                request_id=response.headers.get('x-request-id')
                import re
                if request_id and re.fullmatch(r'req_[A-Za-z0-9_-]{1,128}',request_id) and 'sk-' not in request_id.lower():trace['request_id']=request_id
                if response.status_code>=300:
                    raw=bytearray()
                    async for part in response.aiter_bytes():
                        raw.extend(part)
                        if len(raw)>=16384:break
                    raise provider_error(response.status_code,raw[:16384],response.headers.get('x-request-id') if c['endpoint']=='https://api.openai.com/v1' else None)
                buffer='';total=0;data=[];decoder=codecs.getincrementaldecoder('utf-8')()
                async for part in response.aiter_bytes():
                    total+=len(part)
                    if total>4*1024*1024:raise ServiceError('Provider stream exceeds 4 MiB.',502,'response_limit')
                    buffer+=decoder.decode(part)
                    if len(buffer)>512000:raise ServiceError('Provider stream line exceeds the limit.',502)
                    while '\n' in buffer:
                        line,buffer=buffer.split('\n',1);line=line.rstrip('\r')
                        if protocol(c)=='ollama':
                            if line.strip():
                                event=json.loads(line)
                                if isinstance(event,dict):event['_bbb_trace']=trace
                                yield event
                        elif line.startswith('data:'):data.append(line[5:].lstrip())
                        elif not line and data:
                            raw='\n'.join(data);data=[]
                            if raw=='[DONE]':yield {'_done':True}
                            else:
                                event=json.loads(raw)
                                if isinstance(event,dict):event['_bbb_trace']=trace
                                yield event
                if data:
                    raw='\n'.join(data)
                    if raw!='[DONE]':
                        event=json.loads(raw)
                        if isinstance(event,dict):event['_bbb_trace']=trace
                        yield event
                if buffer.strip() and protocol(c)=='ollama':
                    event=json.loads(buffer)
                    if isinstance(event,dict):event['_bbb_trace']=trace
                    yield event
    except ServiceError as error:
        error.diagnostics=trace;raise
    except (TimeoutError,httpx.TimeoutException,httpcore.TimeoutException):raise ServiceError('Generation reached its finite timeout. Partial text is preserved; check usage before retrying.',504,'provider_timeout')
    except (httpx.HTTPError,httpcore.NetworkError,OSError):raise ServiceError('Provider network or TLS request failed. No automatic retry was made.',502,'network_error')
    except (ValueError,TypeError,KeyError):raise ServiceError('Provider returned an unsupported stream format.',502,'invalid_stream')

def payload_for(c,messages,settings,info):
    p=protocol(c);maximum=c.get('output_tokens') or settings['max_output_tokens'];reason=c.get('reasoning');temp=c.get('temperature')
    if type(info.get('max_output_tokens')) is int:maximum=min(maximum,info['max_output_tokens'])
    if reason is not None and reason not in info.get('reasoning_values',[]):raise ServiceError('Reasoning effort is not verified for the exact selected model.',400,'unsupported_reasoning')
    if temp is not None and not info.get('temperature_supported'):raise ServiceError('Temperature is not verified for this model.',400)
    base={'model':c['model'],'stream':True}
    if p=='ollama':
        base.update(messages=messages,options={'num_predict':maximum,'num_ctx':16384},keep_alive='2m')
        if reason is not None:base['think']=reason
        if temp is not None:base['options']['temperature']=temp
        return '/api/chat',base
    if p=='anthropic':
        base.update(system=messages[0]['content'],messages=messages[1:],max_tokens=maximum)
        if temp is not None:base['temperature']=temp
        return '/messages',base
    if p=='gemini':
        config={'maxOutputTokens':maximum}
        if temp is not None:config['temperature']=temp
        return '/models/'+quote(c['model'].removeprefix('models/'),safe='')+':streamGenerateContent?alt=sse',{'systemInstruction':{'parts':[{'text':messages[0]['content']}]},'contents':[{'role':'model' if m['role']=='assistant' else 'user','parts':[{'text':m['content']}]} for m in messages[1:]],'generationConfig':config}
    if c['endpoint']=='https://api.openai.com/v1':
        base.update(instructions=messages[0]['content'],input=messages[1:],max_output_tokens=maximum,store=False)
        if reason is not None:base['reasoning']={'effort':reason}
        path='/responses'
    else:
        base.update(messages=messages,max_tokens=maximum)
        if p!='hermes':base['stream_options']={'include_usage':True}
        if reason is not None:base['reasoning_effort']=reason
        path='/chat/completions'
    if temp is not None:base['temperature']=temp
    return path,base

def normalized_usage(c,data):
    p=protocol(c)
    if p=='ollama':return provider_usage(data,True)
    if p=='gemini':
        u=data.get('usageMetadata') or {};out=u.get('candidatesTokenCount')
        if type(out) is int and type(u.get('thoughtsTokenCount',0)) is int:out+=u.get('thoughtsTokenCount',0)
        return provider_usage({'usage':{'prompt_tokens':u.get('promptTokenCount'),'completion_tokens':out,'total_tokens':u.get('totalTokenCount')}})
    if p=='anthropic':
        u=data.get('usage') or {};inputs=u.get('input_tokens');cache=[u.get(k,0) for k in ['cache_creation_input_tokens','cache_read_input_tokens']]
        if type(inputs) is int and all(type(v) is int for v in cache):inputs+=sum(cache)
        return provider_usage({'usage':{'prompt_tokens':inputs,'completion_tokens':u.get('output_tokens')}})
    if c['endpoint']=='https://api.openai.com/v1':
        u=data.get('usage') or {};raw={'usage':{'prompt_tokens':u.get('input_tokens'),'completion_tokens':u.get('output_tokens'),'total_tokens':u.get('total_tokens'),'prompt_tokens_details':u.get('input_tokens_details')}}
        return priced_usage(c['model'],raw,provider_usage(raw))
    return provider_usage(data)

async def generate_stream(c,router,messages,settings,info):
    if c.get('streaming') is False:
        from .protocols import generate
        text,usage=await generate(c,router,messages,settings,info)
        yield {'type':'delta','text':text}
        yield {'type':'done','usage':{**usage,'complete':True}}
        return
    path,payload=payload_for(c,messages,settings,info);p=protocol(c)
    usage=provider_usage({});anthropic_usage={};completed=False;length=0;incomplete=False;visible=False
    try:
        async for event in wire_events(c,router,path,payload):
            if not isinstance(event,dict):raise ServiceError('Invalid provider event.',502)
            if event.get('error') or event.get('type')=='error':
                error=provider_error(None,json.dumps(event).encode(),event.get('_bbb_trace',{}).get('request_id'))
                error.diagnostics=event.get('_bbb_trace',{});raise error
            text=''
            if p=='ollama':
                text=event.get('message',{}).get('content','')
                if event.get('done'):
                    usage=normalized_usage(c,event);completed=True
                    incomplete=event.get('done_reason')=='length'
            elif p=='anthropic':
                kind=event.get('type')
                if kind=='message_start':anthropic_usage.update(event.get('message',{}).get('usage') or {})
                if kind=='content_block_delta' and event.get('delta',{}).get('type')=='text_delta':text=event['delta'].get('text','')
                if kind=='message_delta':
                    anthropic_usage.update(event.get('usage') or {})
                    incomplete=(event.get('delta') or {}).get('stop_reason') in {'max_tokens','tool_use','pause_turn','model_context_window_exceeded'}
                if kind=='message_stop':completed=True
                usage=normalized_usage(c,{'usage':anthropic_usage})
            elif p=='gemini':
                candidate=(event.get('candidates') or [{}])[0]
                text=''.join(v.get('text','') for v in candidate.get('content',{}).get('parts',[]) if not v.get('thought'))
                if 'usageMetadata' in event:usage=normalized_usage(c,event)
                if candidate.get('finishReason'):
                    completed=True;incomplete=candidate['finishReason']!='STOP'
            elif c['endpoint']=='https://api.openai.com/v1':
                kind=event.get('type')
                if kind=='response.output_text.delta':text=event.get('delta','')
                if kind in {'response.completed','response.incomplete','response.failed'}:
                    usage={**normalized_usage(c,event.get('response',{})),'complete':True};completed=kind=='response.completed'
                    if kind=='response.failed':
                        error=provider_error(None,json.dumps({'error':event.get('response',{}).get('error')}).encode(),event.get('_bbb_trace',{}).get('request_id'))
                        error.usage=usage;error.diagnostics=event.get('_bbb_trace',{});raise error
                    if not completed:
                        error=ServiceError('Provider response is incomplete. Partial text and reported usage are preserved.',502,'incomplete_response');error.usage=usage;raise error
            else:
                if event.get('usage'):usage=normalized_usage(c,event)
                choices=event.get('choices') or []
                if choices:
                    text=(choices[0].get('delta') or {}).get('content') or ''
                    finish=choices[0].get('finish_reason')
                    if finish is not None:completed=True
                    if finish in {'length','content_filter','error','tool_calls','function_call'}:incomplete=True
                if event.get('_done'):completed=True
            if text:
                if not isinstance(text,str):raise ServiceError('Invalid response text.',502)
                visible=visible or bool(text.strip())
                length+=len(text)
                if length>100000:raise ServiceError('Response exceeds the 100,000 character limit.',502,'response_limit')
                yield {'type':'delta','text':text}
            if completed:usage={**usage,'complete':True}
            if usage.get('source')=='provider-reported':yield {'type':'usage','usage':usage}
        if incomplete:raise ServiceError('Incomplete answer. Partial text is preserved. Check the output limit and model settings.',502,'incomplete_response')
        if not completed:raise ServiceError('Provider stream ended before completion. Partial text is preserved.',502,'interrupted_stream')
        if not length or not visible:raise ServiceError('Provider returned no visible text. Review the output limit and reasoning effort.',502,'empty_output')
        yield {'type':'done','usage':usage}
    except (ValueError,TypeError,KeyError,AttributeError,IndexError):
        error=ServiceError('Provider returned an unsupported stream format.',502,'invalid_stream')
        error.usage=usage
        raise error from None
    except ServiceError as error:
        if not hasattr(error,'usage'):error.usage=usage
        raise
