"""Cloud HTTP with connection-time DNS validation and IP pinning.
"""
import asyncio
import ipaddress
import socket
import ssl
from urllib.parse import urlsplit, urlunsplit, urljoin
import httpcore
import httpx
from httpcore._backends.auto import AutoBackend
from .errors import ServiceError

MAX_RESPONSE=4*1024*1024

def provider_error(status,raw,request_id=None):
    import json,re
    reasons={'organization_verification_required':'The provider reports that organization verification is required for this request. Review organization verification with the provider.','streaming_not_allowed':'The provider reports that streaming is not available for this request. You can explicitly disable Stream responses in this connection before a separate test.','server_error':'Upstream generation failed internally. No automatic retry was made.','model_overloaded':'The selected model is temporarily overloaded.','invalid_prompt':'The provider rejected the input.','invalid_api_key':'The provider rejected the credential sent with this request. Re-enter the complete API key in Edit, save, and check its project and endpoint permissions.','authentication_failed':'Provider authentication failed. Check the saved credential and its project permissions.','insufficient_quota':'API quota or billing balance is insufficient.','billing_not_active':'API billing is not active.','model_not_found':'Model is unavailable to this account.','rate_limit_exceeded':'Provider rate limit reached.','unsupported_parameter':'A configured parameter is unsupported.','unsupported_value':'A configured parameter value is unsupported.','invalid_parameter':'A configured parameter is invalid.','invalid_request_error':'Invalid provider request.','permission_denied':'API project or model permission denied.','context_length_exceeded':'The model context limit was exceeded.'}
    fallback={400:'invalid_request_error',401:'authentication_failed',403:'permission_denied',404:'model_not_found',429:'rate_limit_exceeded'}
    try:
        body=json.loads(raw);detail=body.get('error') or (body if status is None else {});code=detail.get('code') or detail.get('type')
    except (ValueError,AttributeError):detail={};code=None
    # Keep bounded schema identifiers, never free-form messages or credential-like text.
    safe_code=code if isinstance(code,str) and re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,63}',code) and not code.lower().startswith(('sk_','bearer')) and code.lower()!='error' else None
    provider_message=detail.get('message','') if isinstance(detail,dict) else ''
    text=provider_message.lower() if isinstance(provider_message,str) else ''
    if ('organization must be verified' in text or 'organization needs to be verified' in text or 'verify your organization' in text):safe_code='organization_verification_required'
    elif 'stream' in text and any(phrase in text for phrase in ['not supported','does not support','not allowed','not enabled','not permitted']):safe_code='streaming_not_allowed'
    category=safe_code or fallback.get(status,'provider_service_error')
    param=detail.get('param') if isinstance(detail,dict) else None
    safe_param=param if isinstance(param,str) and param in {'model','reasoning','reasoning.effort','temperature','max_tokens','max_output_tokens','max_completion_tokens','input','messages','store'} else None
    message=(f'Provider returned HTTP {status} [{category}]. ' if status is not None else f'Provider stream error [{category}]; no upstream HTTP failure status was reported. ')+reasons.get(category,'The provider rejected generation with this error code; no automatic retry was made. Raw provider text was withheld to protect private content.')
    if safe_param:message+=' Parameter: '+safe_param+'.'
    import re
    if isinstance(request_id,str) and re.fullmatch(r'req_[A-Za-z0-9_-]{1,128}',request_id) and 'sk-' not in request_id.lower():message+=' OpenAI request ID: '+request_id+'.'
    return ServiceError(message,502,category,status)

def public_ip(value):
    try:
        address=ipaddress.ip_address(value.split('%')[0])
        if '%' in value:return False
        if getattr(address,'ipv4_mapped',None):address=address.ipv4_mapped
        return address.is_global and str(address) not in {'168.63.129.16','169.254.169.254'}
    except ValueError:return False

def normalize_public_url(value):
    if len(value)>4096 or any(ord(c)<33 or ord(c)==127 for c in value) or '\\' in value:
        raise ServiceError('Invalid public URL.',400)
    try:
        p=urlsplit(value)
        if p.scheme not in {'http','https'} or not p.hostname or p.username or p.password:raise ValueError()
        host=p.hostname.encode('idna').decode('ascii').lower().rstrip('.')
        if host in {'localhost','metadata.google.internal'} or host.endswith(('.localhost','.local','.internal')):raise ValueError()
        if p.port not in {None,80,443}:raise ValueError()
        try:ipaddress.ip_address(host)
        except ValueError:pass
        else:
            if not public_ip(host):raise ValueError()
        authority=('['+host+']' if ':' in host else host)+(f':{p.port}' if p.port else '')
        return urlunsplit((p.scheme,authority,p.path or '/',p.query,''))
    except (ValueError,UnicodeError):raise ServiceError('Only public HTTP/HTTPS URLs on ports 80/443 are permitted.',400)

async def resolve_public(host,port):
    try:
        addresses=await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo(host,port,type=socket.SOCK_STREAM),3)
    except (OSError,asyncio.TimeoutError):raise ServiceError('Public-source DNS resolution failed.',502)
    ips=list(dict.fromkeys(item[4][0] for item in addresses))
    if not ips or not all(public_ip(ip) for ip in ips):raise ServiceError('Private, reserved, or mixed public/private addresses are blocked.',400)
    return ips

class PublicBackend(AutoBackend):
    async def connect_tcp(self,host,port,timeout=None,local_address=None,socket_options=None):
        # httpcore retains the original origin for TLS SNI/certificate verification.
        ips=await resolve_public(host,port)
        return await super().connect_tcp(ips[0],port,timeout,local_address,socket_options)

class ResponseStream(httpx.AsyncByteStream):
    def __init__(self,stream):self.stream=stream
    async def __aiter__(self):
        async for part in self.stream:yield part
    async def aclose(self):await self.stream.aclose()

class PublicTransport(httpx.AsyncBaseTransport):
    def __init__(self):
        self.pool=httpcore.AsyncConnectionPool(ssl_context=ssl.create_default_context(),network_backend=PublicBackend(),max_connections=4,max_keepalive_connections=0)
    async def handle_async_request(self,request):
        req=httpcore.Request(method=request.method,url=httpcore.URL(scheme=request.url.raw_scheme,host=request.url.raw_host,port=request.url.port,target=request.url.raw_path),headers=request.headers.raw,content=request.stream,extensions=request.extensions)
        response=await self.pool.handle_async_request(req)
        return httpx.Response(response.status,headers=response.headers,stream=ResponseStream(response.stream),extensions=response.extensions)
    async def aclose(self):await self.pool.aclose()

class PublicHTTP:
    def __init__(self,transport=None,provider_timeout=90):self.transport=transport;self.provider_timeout=provider_timeout
    async def request(self,url,method='GET',payload=None,headers=None):
        url=normalize_public_url(url)
        if headers and any(k.lower() in {'authorization','x-api-key','x-goog-api-key'} for k in headers) and not url.startswith('https://'):raise ServiceError('API credentials require HTTPS.',400)
        transport=self.transport or PublicTransport()
        credential_request=bool(headers and any(k.lower() in {'authorization','x-api-key','x-goog-api-key'} for k in headers))
        deadline=self.provider_timeout if credential_request else 25
        try:
            async with asyncio.timeout(deadline),httpx.AsyncClient(transport=transport,trust_env=False,follow_redirects=False,timeout=httpx.Timeout(deadline,connect=10)) as client:
                for _ in range(4):
                    async with client.stream(method,url,json=payload if method!='GET' else None,headers={'Accept-Encoding':'identity','User-Agent':'BlackBoxBrain/1.0',**(headers or {})}) as response:
                        if response.status_code in {301,302,303,307,308}:
                            if method!='GET' or headers and any(k.lower() in {'authorization','x-api-key','x-goog-api-key'} for k in headers):raise ServiceError('Redirects are not accepted for credential-bearing requests.',502)
                            location=response.headers.get('location')
                            if not location:raise ServiceError('Invalid source redirect.',502)
                            target=normalize_public_url(urljoin(url,location))
                            if url.startswith('https:') and target.startswith('http:'):raise ServiceError('HTTPS downgrade redirect blocked.',400)
                            url=target;continue
                        if response.status_code>=400:
                            if credential_request:
                                raw=bytearray()
                                async for part in response.aiter_bytes():
                                    raw.extend(part)
                                    if len(raw)>16384:break
                                raise provider_error(response.status_code,raw,response.headers.get('x-request-id') if urlsplit(url).hostname=='api.openai.com' else None)
                            raise ServiceError(f'Public source returned HTTP {response.status_code}.',502)
                        body=bytearray()
                        async for part in response.aiter_bytes():
                            body.extend(part)
                            if len(body)>MAX_RESPONSE:raise ServiceError('Public response exceeds the 4 MiB limit.',413)
                        return bytes(body),str(response.url),response.headers.get('content-type','')
                raise ServiceError('Too many redirects.',502)
        except ServiceError:raise
        except (TimeoutError,httpx.TimeoutException,httpcore.TimeoutException):
            raise ServiceError('Provider request exceeded its bounded timeout. No automatic retry was made; check provider usage before retrying.' if credential_request else 'Public-source request timed out.',504,'provider_timeout' if credential_request else None)
        except (httpx.HTTPError,httpcore.NetworkError,OSError):
            if credential_request:raise ServiceError('Provider network or TLS request failed. Check DNS, TLS certificates and network access. No automatic retry was made.',502,'network_error')
            raise ServiceError('Public-source request timed out or failed.',502)
