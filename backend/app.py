import asyncio
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import dataclass,field
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
import time
from typing import Literal
from urllib.parse import urlsplit
from fastapi import FastAPI,Request,Depends
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse,FileResponse,Response,StreamingResponse
from pydantic import BaseModel,Field,ConfigDict,StrictBool,model_validator
from .config import Config,ROOT
from .backup import FILENAME as BACKUP_FILENAME, MAX_ENCODED_FILE, revisions
from .errors import ServiceError
from .store import Store
from .password_recovery import METADATA as RECOVERY_META, fresh_recovery, install_recovery, parse_code, recover_workspace
from .ai import AIRouter,DEFAULTS

@dataclass
class Session:
    key: bytearray
    created: float
    last: float
    cache: OrderedDict=field(default_factory=OrderedDict)
    usage_id: str=field(default_factory=lambda:secrets.token_urlsafe(16))
    active: dict|None=None
    pending_restore: dict|None=None
    assistant_epoch: int=0
    def clear(self):
        self.pending_restore=None;self.key[:]=b'\0'*len(self.key);self.cache.clear()

class StrictModel(BaseModel):model_config=ConfigDict(extra='forbid')
class Password(StrictModel):password:str=Field(max_length=1024)
class WorkspaceSetup(Password):enable_recovery:StrictBool=False
class WorkspaceLogin(Password):pair_vault:StrictBool=False
class PasswordChange(StrictModel):current_password:str=Field(max_length=1024);new_password:str=Field(min_length=12,max_length=1024)
class RecoveryInstall(StrictModel):
    current_password:str=Field(max_length=1024)
    code:str|None=Field(default=None,min_length=1,max_length=160)
    confirm:StrictBool
    generate:StrictBool=False
class RecoveryUse(StrictModel):code:str=Field(min_length=1,max_length=160);new_password:str=Field(min_length=12,max_length=1024)
class BackupInput(StrictModel):
    file:str=Field(min_length=1,max_length=MAX_ENCODED_FILE)
    password:str=Field(min_length=12,max_length=1024)
class Workspace(StrictModel):revision:int=Field(ge=0);data:dict;purge:StrictBool=False
class AIInput(StrictModel):
    mode:Literal['Local','Cloud','Auto']='Auto'
    text:str=Field(default='',max_length=100000)
    task:str=Field(default='Summarize the supplied material.',max_length=500)
    cloud_authorized:StrictBool=False
class Settings(StrictModel):
    local_model:str=Field(default='',max_length=200)
    cloud_model:str=Field(default='',max_length=200)
    api_key:str|None=Field(default=None,max_length=4096)
    @model_validator(mode='before')
    @classmethod
    def legacy_settings(cls,value):
        if isinstance(value,dict):return {k:v for k,v in value.items() if k not in {'allow_cloud_public','analysis_enabled','structured_documents'}}
        return value
    max_local_model_gb:int=Field(default=8,ge=1,le=128)
    max_output_tokens:int=Field(default=512,ge=64,le=1024)

def validate_note_fields(n):
    from .markdown_library import validate_note
    if not isinstance(n.get('id'),str) or not isinstance(n.get('title'),str) or not isinstance(n.get('folder'),str) or len(n['folder'])>1000:raise ServiceError('Invalid note fields.',400)
    if len(n['id'])>128 or not all(c.isalnum() or c in '-_' for c in n['id']) or len(n['title'])>1000 or not isinstance(n.get('favorite'),bool) or not isinstance(n.get('html',''),str):raise ServiceError('Invalid note fields.',400)
    if type(n.get('pinned',False)) is not bool or type(n.get('modified',0)) is not int:
        raise ServiceError('Invalid note metadata.',400)
    if 'history' in n:
        history=n['history']
        if not isinstance(history,list) or len(history)>5 or any(not isinstance(v,dict) or set(v)!={'at','html'} or type(v['at']) is not int or not isinstance(v['html'],str) or len(v['html'])>150000 for v in history):
            raise ServiceError('Invalid note history.',400)
    if 'attachments' in n:
        import base64
        attachments=n['attachments']
        if not isinstance(attachments,list) or len(attachments)>20:raise ServiceError('Invalid note attachments.',400)
        for a in attachments:
            if not isinstance(a,dict) or a.get('mime') not in ('image/png','text/html') or not isinstance(a.get('data'),str) or len(a['data'])>12*1024*1024:raise ServiceError('Invalid capture attachment.',400)
            try:raw=base64.b64decode(a['data'],validate=True)
            except ValueError:raise ServiceError('Corrupted capture attachment.',400)
            if a['mime']=='image/png' and not raw.startswith(b'\x89PNG\r\n\x1a\n'):raise ServiceError('Invalid screenshot attachment.',400)
    if 'markdown' in n:validate_note(n)


def validate_workspace(data):
    if set(data)-{'notes','folders','ideaMap','organization','workbench','mapVersions','markdownAssets','resume','workspaceTrash'} or not {'notes','folders','ideaMap'}<=set(data):raise ServiceError('Invalid workspace fields.',400)
    if not isinstance(data['notes'],list) or not isinstance(data['folders'],list) or not isinstance(data['ideaMap'],dict):raise ServiceError('Invalid workspace data.',400)
    if len(data['notes'])>10000 or len(data['folders'])>10000:raise ServiceError('Workspace has too many items.',400)
    from .markdown_library import validate_assets
    if 'markdownAssets' in data:validate_assets(data['markdownAssets'])
    folders=data['folders'];ids=set()
    if not all(isinstance(f,str) and len(f)<=1000 for f in folders):raise ServiceError('Invalid folders.',400)
    for n in data['notes']:
        if not isinstance(n,dict) or not isinstance(n.get('id'),str) or n['id'] in ids or n.get('kind') not in ('note','canvas') or n.get('folder') not in folders or not isinstance(n.get('title'),str):raise ServiceError('Invalid notes.',400)
        validate_note_fields(n)
        ids.add(n['id'])
    if 'organization' in data:
        import re
        organization=data['organization']
        if not isinstance(organization,dict) or set(organization)!={'folders','notes'}:raise ServiceError('Invalid organization metadata.',400)
        for kind,valid in [('folders',set(folders)),('notes',ids)]:
            records=organization[kind]
            if not isinstance(records,dict) or len(records)>10000:raise ServiceError('Invalid Explorer styles.',400)
            for identifier,style in records.items():
                # Stale style entries are harmless after the original delete/rename commands.
                if not isinstance(identifier,str) or not isinstance(style,dict) or set(style)-{'color','bold'}:raise ServiceError('Invalid Explorer style.',400)
                if 'color' in style and (not isinstance(style['color'],str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',style['color'])):raise ServiceError('Invalid Explorer color.',400)
                if 'bold' in style and type(style['bold']) is not bool:raise ServiceError('Invalid Explorer weight.',400)
    if 'resume' in data and (not isinstance(data['resume'],str) or data['resume'] not in ids):raise ServiceError('Invalid workspace resume point.',400)
    validate_canvas(data['ideaMap'])
    by_id={entry['id']:entry for entry in data['notes']}
    for entry in data['notes']:
        if 'mapParent' not in entry and 'mapCanvas' not in entry:continue
        parent=entry.get('mapParent')
        root=by_id.get(parent) if isinstance(parent,str) else None
        if entry['kind']!='canvas' or not root or root['kind']!='canvas' or root is entry or 'mapParent' in root or 'mapCanvas' in root:
            raise ServiceError('Invalid sub-map parent.',400)
        validate_canvas(entry.get('mapCanvas'))
    trash=data['ideaMap'].get('mapTrash',[])
    if not isinstance(trash,list) or len(trash)>100:raise ServiceError('Invalid sub-map trash.',400)
    archived_ids=set()
    for item in trash:
        archive=item.get('entry') if isinstance(item,dict) else None
        if not isinstance(archive,dict) or not valid_map_reference(archive.get('id')) or archive['id'] in ids or archive['id'] in archived_ids:
            raise ServiceError('Invalid archived map.',400)
        if archive.get('kind')!='canvas' or not valid_map_reference(archive.get('mapParent')) or not isinstance(archive.get('title'),str) or len(archive['title'])>1000 or not isinstance(archive.get('folder'),str) or len(archive['folder'])>1000 or type(archive.get('favorite')) is not bool:
            raise ServiceError('Invalid archived map fields.',400)
        if type(item.get('deletedAt')) is not int or not 0<=item['deletedAt']<=8640000000000000:
            raise ServiceError('Invalid archive date.',400)
        validate_canvas(archive.get('mapCanvas'))
        archived_ids.add(archive['id'])
    from .workspace_trash import validate_trash
    validate_trash(data, ids, archived_ids, valid_map_reference, validate_canvas, validate_note_fields)
    if 'workbench' in data:
        from .work_dossiers import validate_workbench
        validate_workbench(data['workbench'])
    from .map_versions import validate_map_versions
    validate_map_versions(data, validate_canvas, valid_map_reference)

def shareable_map(workspace,submap=None):
    # This is a sharing export, not a backup. Never serialize unrelated workspace records.
    maps = [entry for entry in workspace['notes'] if entry['kind'] == 'canvas']
    main = next((entry for entry in maps if entry['id']=='canvas' and not entry.get('mapParent')), None)
    if main is None:
        main = next((entry for entry in maps if not entry.get('mapParent')), None)
    def canvas_view(canvas):
        return {key: canvas[key] for key in ('nodes','edges','panX','panY','zoom','creativeTour') if key in canvas}
    if submap is not None:
        child=next((m for m in maps if m['id']==submap and main and m.get('mapParent')==main['id']),None)
        if child is None:
            raise ServiceError('Sub-map not found.',404)
        row=dict(id='canvas',title=child['title'],folder=child['folder'],kind='canvas',favorite=False)
        return dict(notes=[row],folders=[row['folder']],ideaMap=canvas_view(child['mapCanvas']))
    entries = []
    for entry in maps:
        if main is None or (entry is not main and entry.get('mapParent') != main['id']):
            continue
        row = {key: entry[key] for key in ('id','title','folder','kind','favorite')}
        if entry is not main:
            row.update(mapParent=main['id'], mapCanvas=canvas_view(entry['mapCanvas']))
        entries.append(row)
    return {'notes':entries, 'folders':list(dict.fromkeys(entry['folder'] for entry in entries)),
            'ideaMap':canvas_view(workspace['ideaMap'])}


def valid_map_reference(value):
    return isinstance(value,str) and 1<=len(value)<=128 and all(c.isalnum() or c in '-_' for c in value)

def validate_canvas(c):
    if not isinstance(c,dict) or not isinstance(c.get('nodes'),list) or not isinstance(c.get('edges'),list) or len(c['nodes'])>10000 or len(c['edges'])>30000:raise ServiceError('Invalid map.',400)
    import math
    for key in ['zoom','panX','panY']:
        if type(c.get(key)) not in (int,float) or abs(c[key])>1e8 or not math.isfinite(c[key]):raise ServiceError('Invalid map geometry.',400)
    node_ids=set()
    for node in c['nodes']:
        if not isinstance(node,dict) or not valid_map_reference(node.get('id')) or node['id'] in node_ids or node.get('type') not in ('card','ellipse','sticky','text','image') or node.get('color') not in ('violet','blue','green','yellow','pink') or not isinstance(node.get('title'),str) or not isinstance(node.get('body'),str):raise ServiceError('Invalid map card.',400)
        for field in ['x','y','w','h']:
            if type(node.get(field)) not in (int,float) or abs(node[field])>1e8 or not math.isfinite(node[field]):raise ServiceError('Invalid card geometry.',400)
        if 'noteLinkId' in node and not valid_map_reference(node['noteLinkId']):
            raise ServiceError('Invalid card note link.',400)
        if 'style' in node:
            import re
            style=node['style']
            if not isinstance(style,dict) or set(style)-{'fill','border','text','border_width','font_size','bold','italic'}:raise ServiceError('Invalid shape style.',400)
            for key in ['fill','border','text']:
                if key in style and (not isinstance(style[key],str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',style[key])):raise ServiceError('Invalid shape color.',400)
            for key,low,high in [('border_width',0,12),('font_size',8,72)]:
                if key in style and (type(style[key]) not in {int,float} or not low<=style[key]<=high):raise ServiceError('Invalid shape size.',400)
            if any(key in style and type(style[key]) is not bool for key in ['bold','italic']):raise ServiceError('Invalid shape text style.',400)
        node_ids.add(node['id'])
    if not all(isinstance(edge,dict) and isinstance(edge.get('from'),str) and isinstance(edge.get('to'),str) and edge['from'] in node_ids and edge['to'] in node_ids for edge in c['edges']):raise ServiceError('Invalid map edges.',400)
    # Geometry and user HTML are never executed by the backend. The existing renderer remains intact.

ASSETS={name for name in ['assistant-runtime.css','ai-assistant.js','ai-assistant.css','note-attachments.js','notes-toolbar.js','backup-ui.js','note-layout.js','note-export.js','note-import.js','workspace-plus.js','code-blocks.js','note-images.js','explorer-tools.js','notes-extra.css','editor-tools.js','workspace-tools.js','ai-settings.js','map-tools.js','note-colors.js','usage-ui.js','enhancements.css','index.html','app.js','styles.css','localization.js','search.js','modules.js','modules.css','chrome.js','chrome.css','backend-client.js','backend-runtime.js','map-trash.js','workspace-trash.js','password-recovery.js','map-card-search.js','map-note-links.js','map-versions.js','map-history.js','map-backlinks.js','map-creative.js','markdown-library.js','pdf-library.js']}
SECURITY_HEADERS={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-src 'none'; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"}

def create_app(config=None,*,router=None,clock=time.time,vault_identity=None):
    config=config or Config.from_env()
    for value,cloud in [(config.ollama_url,False),(config.cloud_base_url,True)]:
        if not value:continue
        parsed=urlsplit(value)
        if parsed.scheme not in ({'https'} if cloud else {'http','https'}) or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError('Service base URLs must use HTTP(S) without embedded credentials, query, or fragment; cloud requires HTTPS.')
    if config.public_origin:
        parsed=urlsplit(config.public_origin)
        if parsed.scheme!='https' or not parsed.hostname or parsed.path or parsed.username or parsed.password or parsed.query or parsed.fragment:raise ValueError('BBB_ORIGIN must be an exact HTTPS origin without a trailing slash.')
    if config.protect_vault and vault_identity is None:
        from .vault_identity import WindowsVaultIdentity,LinuxVaultIdentity
        vault_identity=WindowsVaultIdentity(ROOT) if os.name=='nt' else LinuxVaultIdentity(config.data_dir.parent)
    store=Store(config.data_dir,identity=vault_identity)
    sessions={};auth_lock=asyncio.Lock();work_limit=asyncio.Semaphore(2)
    router=router or AIRouter(config)
    from .assistant import Assistant
    assistant=Assistant(store,router,work_limit)
    def revoke(token):
        session=sessions.pop(token,None)
        if session:assistant.drop_owner(session);session.clear()
    def prune():
        for token,s in list(sessions.items()):
            if s.pending_restore and s.pending_restore['expires']<clock():s.pending_restore=None
            if clock()-s.last>=config.idle_seconds or clock()-s.created>=config.absolute_seconds:revoke(token)
    async def sweep():
        while True:await asyncio.sleep(1);prune()
    @asynccontextmanager
    async def lifespan(app):
        task=asyncio.create_task(sweep())
        desktop.worker=asyncio.create_task(desktop.schedule())
        if desktop.stop and os.environ.get('BBB_NO_TRAY')!='1':
            desktop.monitor=asyncio.create_task(desktop.watch_tray())
        try:yield
        finally:
            task.cancel()
            await desktop.close()
            await assistant.close()
            for token in list(sessions):revoke(token)
            store.close()
    app=FastAPI(title='BlackBoxBrain',version='1.0',docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
    app.state.store=store;app.state.sessions=sessions

    @app.exception_handler(ServiceError)
    async def service_error(req,error):return JSONResponse({**error.public(),**({'partial':error.partial} if hasattr(error,'partial') else {})},status_code=error.status)
    @app.exception_handler(RequestValidationError)
    async def validation_error(req,error):return JSONResponse({'error':'Invalid request fields or values.'},status_code=400)
    @app.exception_handler(UnicodeDecodeError)
    @app.exception_handler(json.JSONDecodeError)
    async def invalid_json(req,error):return JSONResponse({'error':'Invalid JSON request.'},status_code=400)
    @app.exception_handler(Exception)
    async def internal_error(req,error):return JSONResponse({'error':'Request failed. No data has been reset.'},status_code=500)

    def auth(req:Request):
        try:store.require_identity(check_anchor=True)
        except ServiceError as error:
            if error.category in {'vault_identity_mismatch','vault_identity_unavailable'}:
                for token in list(sessions):revoke(token)
            raise
        prune();header=req.headers.get('authorization','')
        token=hashlib.sha256(header[7:].encode()).hexdigest() if header.startswith('Bearer ') else ''
        session=sessions.get(token)
        if not session:raise ServiceError('Workspace locked. Enter your password.',401)
        return session
    public_auth={'/api/auth/status','/api/auth/login','/api/auth/setup','/api/auth/recover'}
    @app.middleware('http')
    async def boundary(req,call_next):
        host=req.headers.get('host','');origin=req.headers.get('origin')
        try:
            if len(req.headers.getlist('host'))!=1 or len(req.headers.getlist('origin'))>1:
                raise ServiceError('Invalid host or origin.',403)
            try:
                authority=urlsplit('http://'+host)
                hostname=authority.hostname
                port=authority.port
            except ValueError:
                raise ServiceError('Invalid host.',403) from None
            if (authority.username is not None or any(c in host for c in '/?#\\')
                    or any(ord(c)<=32 for c in host) or host.endswith(':') or port==0):
                raise ServiceError('Invalid host.',403)
            expected=config.public_origin or f'http://{host}'
            allowed={'localhost','127.0.0.1','::1'}
            if config.public_origin:allowed.add(urlsplit(config.public_origin).hostname)
            if hostname not in allowed or (origin and origin!=expected) or req.headers.get('sec-fetch-site') in {'cross-site','same-site'}:raise ServiceError('Unexpected host or origin.',403)
            path=req.url.path
            if path.startswith('/api/') and path not in public_auth:auth(req)
            limit=config.max_upload if path in {'/api/pdfs/extract','/api/pdfs/save'} else MAX_ENCODED_FILE+16384 if path in {'/api/backup/verify','/api/backup/inspect'} else 32*1024*1024
            if path.startswith('/api/auth/') or path=='/api/backup/automatic':limit=16384
            if desktop.closing and path in public_auth and req.method=='POST':
                raise ServiceError('BlackBoxBrain is stopping.',409)
            if path.startswith('/api/assistant/'):limit=2*1024*1024
            length=req.headers.get('content-length','0')
            if not length.isascii() or not length.isdecimal() or len(length)>18:
                raise ServiceError('Invalid content length.',400)
            if int(length)>limit:raise ServiceError('Request exceeds the size limit.',413)
            # Bound streaming request bodies before parsing; never spool plaintext uploads to disk.
            if req.method in {'POST','PUT'}:
                content=bytearray()
                async for part in req.stream():
                    content.extend(part)
                    if len(content)>limit:raise ServiceError('Request exceeds the size limit.',413)
                req._body=bytes(content)
                del content
            response=await call_next(req)
            if path.startswith('/api/') and path not in public_auth|{'/api/auth/lock','/api/auth/change-password'}:auth(req)
        except ServiceError as error:response=JSONResponse(error.public(),status_code=error.status)
        for name,value in SECURITY_HEADERS.items():response.headers[name]=value
        return response

    from .desktop import Desktop
    desktop=app.state.desktop=Desktop(app,store,sessions,auth,revoke,work_limit)
    def issue(key):
        if desktop.closing:raise ServiceError('BlackBoxBrain is stopping.',409)
        prune()
        if len(sessions)>=8:revoke(next(iter(sessions)))
        token=secrets.token_urlsafe(32);sessions[hashlib.sha256(token.encode()).hexdigest()]=Session(bytearray(key),clock(),clock())
        return {'token':token,'idle_seconds':config.idle_seconds,'absolute_seconds':config.absolute_seconds,'recovery_enabled':bool(store.meta(RECOVERY_META)),'vault_identity':store.identity_status()}
    def allowed_attempt():
        state=store.meta('attempts',{'failures':0,'retry_at':0})
        if state['retry_at']>clock():raise ServiceError('Too many password attempts. Try again shortly.',429)
    def failure():
        with store.lock,store.db:
            state=store.meta('attempts',{'failures':0,'retry_at':0});count=min(1000,state['failures']+1)
            store.set_meta('attempts',{'failures':count,'retry_at':clock()+(0 if count<5 else min(300,2**min(9,count-5)))})
    def reset_attempts():
        with store.lock,store.db:store.set_meta('attempts',{'failures':0,'retry_at':0})
    def settings(session):return {**DEFAULTS,**store.read('settings',session.key,{})[1],'model_configs':store.read('models',session.key,{})[1]}
    def password_bytes(value):
        try:return len(value.encode('utf-8'))
        except UnicodeEncodeError:raise ServiceError('Enter a valid UTF-8 password.',400) from None
    @app.get('/api/auth/status')
    async def status():
        with store.lock:
            identity=store.identity_status(check_anchor=True)
            blocked=identity in {'mismatch','unavailable'}
            if blocked:
                for token in list(sessions):revoke(token)
            can_recover=identity in {'ready','disabled'}
            return {'initialized':None if blocked else store.initialized,'mode':'backend','vault_identity':identity,
                    'recovery_enabled':can_recover and bool(store.meta(RECOVERY_META)),
                    'recovery_at_setup':not blocked,'idle_seconds':config.idle_seconds,
                    'desktop':bool(desktop.stop),'stopping':desktop.closing,'launcher_instance':os.environ.get('BBB_LAUNCHER_INSTANCE','')}
    @app.post('/api/auth/setup')
    async def setup(body:WorkspaceSetup,req:Request):
        async with auth_lock:
            store.require_identity(check_anchor=True);allowed_attempt()
            if req.client.host not in {'127.0.0.1','::1'}:raise ServiceError('Initial setup requires a local connection.',403)
            if len(body.password)<12 or password_bytes(body.password)>1024:raise ServiceError('Use at least 12 characters and at most 1024 UTF-8 bytes.',400)
            if body.enable_recovery:
                key,code=await asyncio.to_thread(store.setup,body.password,fresh_recovery)
                return {**issue(key),'recovery_code':code}
            key=await asyncio.to_thread(store.setup,body.password);return issue(key)
    @app.post('/api/auth/login')
    async def login(body:WorkspaceLogin,req:Request):
        async with auth_lock:
            identity=store.require_identity(allow_unprotected=body.pair_vault,check_anchor=True)
            if identity=='unprotected' and req.client.host not in {'127.0.0.1','::1'}:
                raise ServiceError('Pair the vault on this computer.',403)
            allowed_attempt()
            if password_bytes(body.password)>1024:raise ServiceError('Password too long.',400)
            key=await asyncio.to_thread(store.login,body.password,body.pair_vault)
            if key is None:failure();raise ServiceError('Incorrect password.',403)
            reset_attempts();return issue(key)
    @app.post('/api/auth/lock')
    async def lock(req:Request,session=Depends(auth)):
        for token,s in list(sessions.items()):
            if s is session:revoke(token)
        return {'locked':True}
    @app.post('/api/auth/activity')
    async def activity(session=Depends(auth)):session.last=clock();return {'idle_seconds':config.idle_seconds}
    @app.post('/api/auth/change-password')
    async def change(body:PasswordChange,req:Request,session=Depends(auth)):
        async with auth_lock:
            allowed_attempt();key=bytes(session.key)
            if max(password_bytes(body.current_password),password_bytes(body.new_password))>1024:raise ServiceError('Password exceeds 1024 UTF-8 bytes.',400)
            def still_authorized():
                if session not in sessions.values() or clock()-session.last>=config.idle_seconds or clock()-session.created>=config.absolute_seconds:raise ServiceError('Session expired during password change.',401)
            result=await asyncio.to_thread(store.change_password,body.current_password,body.new_password,key,still_authorized,
                                           fresh_recovery if store.meta(RECOVERY_META) else None)
            if not result:failure();raise ServiceError('Incorrect current password.',403)
            return finish_password_reset(result)

    def finish_password_reset(result):
        key,code=result
        for token in list(sessions):revoke(token)
        reset_attempts()
        return {**issue(key),**({'recovery_code':code} if code else {})}

    @app.post('/api/auth/recovery-code')
    async def enable_recovery(body:RecoveryInstall,req:Request,session=Depends(auth)):
        async with auth_lock:
            auth(req);allowed_attempt()
            if req.client.host not in {'127.0.0.1','::1'}:raise ServiceError('Manage password recovery on this computer.',403)
            if password_bytes(body.current_password)>1024:raise ServiceError('Password too long.',400)
            secret=parse_code(body.code)
            if not body.confirm or (body.generate and body.code is not None) or (not body.generate and secret is None):
                raise ServiceError('Confirm a valid recovery-code operation.',400)
            def still_authorized():
                if session not in sessions.values() or clock()-session.last>=config.idle_seconds or clock()-session.created>=config.absolute_seconds:
                    raise ServiceError('Session expired during recovery setup.',401)
            result=await asyncio.to_thread(install_recovery,store,body.current_password,bytes(session.key),secret,still_authorized)
            if not result:
                failure();raise ServiceError('Incorrect current password.',403)
            reset_attempts()
            return {'recovery_enabled':True,**({'recovery_code':result} if isinstance(result,str) else {})}

    @app.post('/api/auth/recover')
    async def recover(body:RecoveryUse,req:Request):
        async with auth_lock:
            if req.client.host not in {'127.0.0.1','::1'}:raise ServiceError('Recover the workspace on this computer.',403)
            store.require_identity(check_anchor=True);allowed_attempt()
            if password_bytes(body.new_password)>1024:raise ServiceError('Password too long.',400)
            result=await asyncio.to_thread(recover_workspace,store,body.code,body.new_password)
            if not result:failure();raise ServiceError('Recovery code was not accepted.',403)
            return finish_password_reset(result)

    @app.get('/api/workspace')
    async def workspace(session=Depends(auth)):
        revision,data=store.read('workspace',session.key,None);return {'revision':revision,'data':data}
    @app.put('/api/workspace')
    async def save_workspace(body:Workspace,session=Depends(auth)):
        validate_workspace(body.data)
        revision=store.write('workspace',session.key,body.data,body.revision);session.last=clock()
        return {'revision':revision, **({'journal_cleaned':store.clean_journal()} if body.purge else {})}
    @app.post('/api/markdown-library/import')
    async def import_markdown(req:Request,session=Depends(auth)):
        from .markdown_library import ingest,validate_assets
        try: body=await req.json()
        except (ValueError,TypeError):raise ServiceError('Invalid Markdown library request.',400)
        expected=body.get('revision') if isinstance(body,dict) else None
        if type(expected) is not int or expected<0:raise ServiceError('Invalid workspace revision.',400)
        revision,data=store.read('workspace',session.key,None)
        if data is None or revision!=expected:raise ServiceError('Workspace changed in another tab. Reload before importing.',409)
        async with work_limit: added,folders,assets=await asyncio.to_thread(ingest,body,data)
        auth(req)
        combined=data.get('markdownAssets',[])+assets
        result={**data,'notes':data['notes']+added,'folders':data['folders']+folders,'markdownAssets':combined}
        validate_assets(combined)
        validate_workspace(result)
        if len(json.dumps(result,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8'))>30*1024*1024:raise ServiceError('The workspace would exceed its size limit.',413)
        revision=store.write('workspace',session.key,result,expected)
        return {'revision':revision,'notes':added,'folders':folders,'assets':assets}

    @app.get('/api/workspace/draft-key')
    async def draft_key(session=Depends(auth)):
        import base64, hmac
        # Separate key for tab-local recovery. Never expose the vault key.
        # Keep new drafts tied to the current key. Previously sealed drafts
        # can still be opened after a password change or recovery.
        def derive(key):
            return base64.b64encode(hmac.digest(key,b'BlackBoxBrain/tab-draft/v1','sha256')).decode('ascii')
        keys=store.recovery_keys(session.key)
        return {'key':derive(keys[0]),'previous':[derive(k) for k in keys[1:]]}

    @app.post('/api/markdown-library/share')
    async def share_notes(req:Request,session=Depends(auth)):
        from .markdown_library import archive
        try:body=await req.json()
        except ValueError:raise ServiceError('Invalid export selection.',400)
        data=store.read('workspace',session.key,{'notes':[]})[1] or {'notes':[]}
        selected=body.get('ids') if isinstance(body,dict) else None
        if not isinstance(selected,list) or len(selected)>10000 or not all(isinstance(x,str) for x in selected):
            raise ServiceError('Invalid export selection.',400)
        ids=set(selected)
        full=body.get('all') is True
        entries=[n for n in data['notes'] if n['kind']=='note' and (full or n['id'] in ids)]
        if not full and (not ids or len(entries)!=len(ids)):raise ServiceError('Check selected notes.',400)
        async with work_limit:content=await asyncio.to_thread(archive,{**data,'notes':entries},full,True)
        return Response(content,media_type='application/zip')

    @app.get('/api/markdown-library/export')
    async def export_markdown(session=Depends(auth)):
        from .markdown_library import archive
        data=store.read('workspace',session.key,{'notes':[]})[1]
        async with work_limit:content=await asyncio.to_thread(archive,data)
        return Response(content,media_type='application/zip',
                        headers={'Content-Disposition':'attachment; filename="BlackBoxBrain-Markdown.zip"'})

    @app.get('/api/markdown-library/assets/{identifier}')
    async def markdown_asset(identifier:str,session=Depends(auth)):
        from .markdown_library import binary
        data=store.read('workspace',session.key,{})[1]
        asset=next((x for x in data.get('markdownAssets',[]) if x['id']==identifier),None)
        if asset is None:raise ServiceError('Attachment not found.',404)
        return Response(binary(asset['data']),media_type='application/octet-stream',
                        headers={'Content-Disposition':'attachment'})

    @app.get('/api/idea-map/export/{format}')
    async def export_map(format:str,req:Request,theme:Literal['dark','light']='dark',submap:str|None=None,session=Depends(auth)):
        from .exports import export
        workspace=store.read('workspace',session.key,None)[1]
        if workspace is None:raise ServiceError('Save the workspace before exporting.',409)
        workspace=shareable_map(workspace,submap)
        name='IdeaMap' if submap is None else 'SubMap'
        title=workspace['notes'][0]['title'] if submap is not None else None
        async with work_limit:
            auth(req)
            content,mime=await asyncio.to_thread(export,workspace,format,theme,title=title)
            auth(req)
        return Response(content,media_type=mime,headers={'Content-Disposition':f'attachment; filename="BlackBoxBrain-{name}.{format}"'})
    @app.get('/api/notes/{identifier}/export/{format}')
    async def export_note(identifier:str,format:str,session=Depends(auth)):
        from .note_exports import export
        workspace=store.read('workspace',session.key,{'notes':[]})[1]
        current=next((n for n in workspace['notes'] if n['id']==identifier and n['kind']=='note'),None)
        if current is None:raise ServiceError('Note not found.',404)
        async with work_limit:content,mime=await asyncio.to_thread(export,current,format)
        return Response(content,media_type=mime,headers={'Content-Disposition':f'attachment; filename="BlackBoxBrain-Note.{format}"'})
    @app.get('/api/settings')
    async def get_settings(session=Depends(auth)):
        s=settings(session);s.pop('model_configs',None);s.pop('allow_cloud_public',None);s.pop('analysis_enabled',None);s.pop('structured_documents',None);s['api_key_set']=bool(s.pop('api_key',None));return {**s,'cloud_provider':config.cloud_provider,'cloud_base_url':config.cloud_base_url}
    @app.put('/api/settings')
    async def put_settings(body:Settings,session=Depends(auth)):
        value=body.model_dump();old=settings(session)
        if value['api_key'] is None:value['api_key']=old.get('api_key','')
        store.write('settings',session.key,value);session.cache.clear();return {'saved':True}
    @app.get('/api/ai/configurations')
    async def model_configurations(session=Depends(auth)):
        from .models import public_models
        revision,data=store.read('models',session.key,{'configs':[],'default_id':'','auto_policy':'local-first'})
        from .connections import read as connection_read
        return {'revision':revision,**public_models(data),'active':session.active,'statuses':{c['id']:connection_read(store,session.key,c) for c in data.get('configs',[])}}
    @app.put('/api/ai/configurations')
    async def save_model_configurations(req:Request,session=Depends(auth)):
        from .models import validate_models
        body=await req.json()
        if not isinstance(body,dict) or type(body.get('revision')) is not int:raise ServiceError('Configuration revision required.',400)
        old=store.read('models',session.key,{})[1];value=validate_models(body,old)
        revision=store.write('models',session.key,value,body['revision']);session.cache.clear()
        return {'saved':True,'revision':revision}
    @app.post('/api/ai/configurations/{identifier}/test')
    async def test_model_configuration(identifier:str,session=Depends(auth)):
        from .models import inspect_model
        c=next((c for c in store.read('models',session.key,{} )[1].get('configs',[]) if c['id']==identifier),None)
        if not c:raise ServiceError('Model configuration not found.',404)
        from .auth_diagnostics import diagnostics
        facts=diagnostics(c,c)
        from .connections import record as connection_record
        try:
            info=await inspect_model(c,router);connection_record(store,session.key,c,info);return {**info,'diagnostics':facts}
        except ServiceError as error:
            error.diagnostics=facts
            connection_record(store,session.key,c,{},error.message)
            return JSONResponse({'status':'Disconnected' if error.status in {409,503} else 'Error',**error.public()},status_code=error.status)
    @app.post('/api/ai/discover')
    async def discover_configuration(req:Request,session=Depends(auth)):
        from .models import validate_models,inspect_model
        from .protocols import catalog
        body=await req.json()
        if not isinstance(body,dict) or set(body)-{'config','inspect'}:raise ServiceError('Invalid discovery request.',400)
        c=body.get('config')
        old=store.read('models',session.key,{})[1]
        value=validate_models({'configs':[c],'confirm_delete':True},old)['configs'][0]
        from .auth_diagnostics import diagnostics,record_discovery
        stored=next((v for v in old.get('configs',[]) if v['id']==value['id']),None)
        facts=diagnostics(value,stored,entered=c.get('api_key') is not None)
        async with work_limit:
            # Exact model checks must not depend on catalog-list permissions.
            try:
                result={} if body.get('inspect') else await catalog(value,router)
                if body.get('inspect') or (result.get('discovery_supported') is False and value['protocol'] not in {'openai','hermes'}):
                    verified=await inspect_model(value,router)
                    result.update(verified)
                    if not result.get('manual_model') and verified.get('model_verified'):
                        result.update(models=verified.get('variants',[value['model']]),discovery_supported=True)
                    auth(req);record_discovery(store,session.key,value,result)
                auth(req);return {**result,'diagnostics':facts}
            except ServiceError as error:
                error.diagnostics=facts;raise
    @app.post('/api/ai/configurations/{identifier}/verify')
    async def verify_generation(identifier:str,req:Request,session=Depends(auth)):
        from .models import generation_info
        from .streaming import generate_stream
        from .usage import record
        c=next((c for c in store.read('models',session.key,{})[1].get('configs',[]) if c['id']==identifier),None)
        if not c:raise ServiceError('Model configuration not found.',404)
        from .auth_diagnostics import diagnostics
        facts=diagnostics(c,c)
        async with work_limit:
            try:
                info=await generation_info(c,router)
                prompt=[{'role':'system','content':'This is a connection test. Reply with OK only.'},{'role':'user','content':'Reply OK.'}]
                # Exercise the same wire format and completion checks as this saved connection.
                usage=None
                async for event in generate_stream(c,router,prompt,settings(session),info):
                    if event['type']=='done':usage=event['usage']
                if usage is None:raise ServiceError('The provider did not finish its response.',502)
            except ServiceError as error:
                from .connections import record as connection_record
                error.diagnostics=facts
                auth(req);connection_record(store,session.key,c,{},error.message)
                if hasattr(error,'usage'):record(store,session,{**{k:c[k] for k in ['provider','model','variant']},'usage':error.usage,'cached':False,'failed':True})
                raise
            auth(req);result={k:c[k] for k in ['provider','model','variant']}
            result.update(configuration_id=c['id'],usage=usage,cached=False)
            record(store,session,result)
            from .connections import record as connection_record
            connection_record(store,session.key,c,{**info,'status':'Connected','inference_verified':True})
            from .connections import read as connection_read
            return {**connection_read(store,session.key,c),'status':'Connected','inference_verified':True,'model':c['model'],'reasoning':c.get('reasoning'),'usage':usage,'diagnostics':facts,**{k:info[k] for k in ['reasoning_values','temperature_supported','max_output_tokens'] if k in info}}
    @app.get('/api/ai/models')
    async def models(session=Depends(auth)):
        available=await router.local_models();return {'local':[{'name':m['name'],'size':m.get('size',0)} for m in available],'cloud_configured':bool(config.cloud_base_url and settings(session).get('api_key'))}
    @app.post('/api/pdfs/extract')
    async def extract_pdf(req:Request,session=Depends(auth)):
        from .pdf_text import extract
        async with work_limit:
            auth(req)
            result=await extract(await req.body(),config.max_pages,preview=req.query_params.get('preview')=='1')
            auth(req)
            return result

    @app.post('/api/pdfs/save')
    async def save_pdf(req:Request,session=Depends(auth)):
        from urllib.parse import unquote
        from . import pdf_library as pdf
        from .pdf_text import extract
        name=pdf.file_name(unquote(req.headers.get('x-file-name','document.pdf')))
        content=await req.body()
        async with work_limit:
            auth(req)
            # Derive the index from the exact bytes being saved, never browser-supplied text.
            result=await extract(content,config.max_pages)
            document=pdf.capture(content,name,result['pages'],result['total_pages'],result['partial'])
            auth(req)
            revision,record=store.read(pdf.RECORD,session.key,{})
            record=await asyncio.to_thread(pdf.add,record,document)
            auth(req)
            store.write(pdf.RECORD,session.key,record,revision)
        return pdf.metadata(document)

    @app.get('/api/pdfs')
    async def find_pdfs(q:str='',case:bool=False,session=Depends(auth)):
        from . import pdf_library as pdf
        if len(q)>500:raise ServiceError('Search for up to 500 characters.',400)
        async with work_limit:
            record=store.read(pdf.RECORD,session.key,{})[1]
            return {'matches':await asyncio.to_thread(pdf.find,record,q,case)}

    @app.get('/api/pdfs/{identifier}/page/{page}')
    async def saved_pdf_page(identifier:str,page:int,session=Depends(auth)):
        from . import pdf_library as pdf
        document=pdf.get(store.read(pdf.RECORD,session.key,{})[1],identifier)
        current=next((p for p in document['pages'] if p['page']==page),None)
        if current is None:raise ServiceError('No text was indexed for this page.',404)
        return {**pdf.metadata(document),**current,'pages':[p['page'] for p in document['pages']]}

    @app.get('/api/pdfs/{identifier}/download')
    async def download_pdf(identifier:str,session=Depends(auth)):
        from . import pdf_library as pdf
        document=pdf.get(store.read(pdf.RECORD,session.key,{})[1],identifier)
        return Response(pdf.decode(document['data']),media_type='application/octet-stream',
                        headers={'Content-Disposition':'attachment'})

    @app.post('/api/pdfs/{identifier}/remove')
    async def remove_pdf(identifier:str,session=Depends(auth)):
        from . import pdf_library as pdf
        revision,record=store.read(pdf.RECORD,session.key,{})
        record=pdf.change_trash(record,identifier,'archive',int(time.time()*1000))
        committed_revision=store.write(pdf.RECORD,session.key,record,revision)
        return {'removed':True,'archive_revision':committed_revision}

    @app.get('/api/pdf-trash')
    async def pdf_trash(session=Depends(auth)):
        from . import pdf_library as pdf
        record=store.read(pdf.RECORD,session.key,{})[1]
        return {'items':[{**pdf.metadata(row['document']),'deletedAt':row['deletedAt']} for row in record.get('trash',[])]}

    @app.post('/api/pdf-trash/{identifier}/{action}')
    async def change_pdf_trash(identifier:str,action:Literal['restore','purge'],archive_revision:int|None=None,session=Depends(auth)):
        from . import pdf_library as pdf
        revision,record=store.read(pdf.RECORD,session.key,{})
        # The fast Undo can only restore the as-archived revision. If another
        # operation changed this library, use the regular Trash view to decide.
        if archive_revision is not None and (action!='restore' or archive_revision<=0 or revision!=archive_revision):
            raise ServiceError('The saved PDF library has changed. Check Trash to restore this item.',409)
        store.write(pdf.RECORD,session.key,pdf.change_trash(record,identifier,action),revision)
        return {'saved':True,**({'journal_cleaned':store.clean_journal()} if action=='purge' else {})}


    @app.post('/api/ai/analyze')
    async def analyze(body:AIInput,req:Request,session=Depends(auth)):
        async with work_limit:
            text=body.text;private=True
            if not text.strip():raise ServiceError('No text to analyze.',400)
            try:result=await router.analyze(text,body.task,body.mode,settings(session),session.cache,private,body.cloud_authorized)
            except ServiceError as error:
                from .usage import record
                auth(req)
                for charge in getattr(error,'charges',[]):record(store,session,charge)
                raise
            from .usage import record
            auth(req);record(store,session,result)
            return result
    @app.post('/api/assistant/route')
    async def assistant_route(req:Request,session=Depends(auth)):
        body=await req.json()
        if not isinstance(body,dict) or set(body)-{'mode','configuration_id'} or not isinstance(body.get('mode'),str) or body.get('mode') not in {'Auto','Local','Cloud'}:raise ServiceError('Invalid routing request.',400)
        c,info=await assistant.choose(settings(session),body['mode'],body.get('configuration_id'))
        auth(req)
        return {k:c[k] for k in ['id','provider','model','kind','reasoning']}|{'reasoning_values':info.get('reasoning_values',[])}
    @app.get('/api/assistant/chats')
    async def list_chats(session=Depends(auth)):
        return {'chats':assistant.read(session)['chats']}
    @app.post('/api/assistant/chats')
    async def new_chat(session=Depends(auth)):
        return assistant.create(session)
    @app.delete('/api/assistant/chats/{identifier}')
    async def delete_chat(identifier:str,session=Depends(auth)):
        assistant.delete(session,identifier);return {'deleted':True}
    @app.post('/api/assistant/chats/{identifier}/stop')
    async def stop_chat(identifier:str,session=Depends(auth)):
        assistant.find(session,identifier)
        return assistant.cancel(session,identifier)
    @app.post('/api/assistant/chats/{identifier}/preview')
    async def preview_message(identifier:str,req:Request,session=Depends(auth)):
        configuration=settings(session)
        prepared=await assistant.prepare(session,identifier,await req.json(),configuration,preview=True)
        auth(req)
        return JSONResponse(assistant.save_preview(session,identifier,prepared,configuration),headers={'Cache-Control':'no-store'})
    @app.post('/api/assistant/chats/{identifier}/messages')
    async def send_message(identifier:str,req:Request,session=Depends(auth)):
        configuration=settings(session);body=await req.json()
        if isinstance(body,dict) and 'preview_token' in body:
            prepared=assistant.consume_preview(session,identifier,body,configuration)
        else:
            prepared=await assistant.prepare(session,identifier,body,configuration)
        auth(req);assistant.reserve(session,identifier,prepared);session.last=clock()
        async def events():
            async for event in assistant.stream(session,identifier,prepared,configuration,lambda:auth(req)):
                yield 'data: '+json.dumps(event,ensure_ascii=False)+'\n\n'
        return StreamingResponse(events(),media_type='text/event-stream',headers={'X-Accel-Buffering':'no','Cache-Control':'no-store'})
    @app.get('/api/ai/usage')
    async def usage(session=Depends(auth)):
        from .usage import EMPTY,read_usage
        data=read_usage(store,session.key)
        return {**data,'session':data['sessions'].get(session.usage_id,dict(EMPTY)),'active':session.active,'estimated':False}
    @app.post('/api/ai/usage/reset')
    async def reset_usage(req:Request,session=Depends(auth)):
        if (await req.json())!={'confirm':True}:raise ServiceError('Confirm statistics reset.',400)
        from .usage import EMPTY
        store.write('usage',session.key,{'totals':dict(EMPTY),'models':{},'days':{},'sessions':{}})
        return {'reset':True}
    @app.post('/api/backup/export')
    async def create_backup(req:Request,session=Depends(auth)):
        from .backup import export
        body=await req.json()
        if not isinstance(body,dict):raise ServiceError('Invalid backup request.',400)
        preferences=body.get('preferences',{})
        if not isinstance(preferences,dict) or set(preferences)-{'theme','navigation'} or len(json.dumps(preferences))>4096:raise ServiceError('Invalid backup preferences.',400)
        async with work_limit:content=await asyncio.to_thread(export,store,session.key,body.get('password'),preferences)
        auth(req);return Response(content,media_type='application/octet-stream',headers={'Content-Disposition':f'attachment; filename="{BACKUP_FILENAME}"'})
    @app.post('/api/backup/verify')
    async def verify_backup(body:BackupInput,req:Request,session=Depends(auth)):
        from .backup import verify
        async with work_limit:summary=await asyncio.to_thread(verify,body.file,body.password)
        auth(req)
        return summary
    @app.post('/api/backup/inspect')
    async def inspect_backup(body:BackupInput,req:Request,session=Depends(auth)):
        from .backup import read_verified,summarize
        session.pending_restore=None
        baseline=revisions(store)
        async with work_limit:records=await asyncio.to_thread(read_verified,body.file,body.password)
        auth(req);token=secrets.token_urlsafe(24)
        session.pending_restore={'records':records,'token':token,'expires':clock()+300,'revision':baseline}
        return {'token':token,**summarize(records),'notice':'Replaces the current managed workspace and settings, including API credentials. Login password stays unchanged. An encrypted recovery point is created first.'}
    async def apply_restore(records,revision,session,req):
        from .backup import replace
        assistant.drop_owner(session)
        # No await between atomic replacement and revoking other sessions.
        recovery=replace(store,session.key,records,revision)
        for token,other in list(sessions.items()):
            if other is not session:revoke(token)
        session.pending_restore=None;session.cache.clear();session.active=None
        return {'restored':True,'recovery_id':recovery,'preferences':records.get('preferences',{})}
    @app.post('/api/backup/restore')
    async def restore_backup(req:Request,session=Depends(auth)):
        body=await req.json();pending=session.pending_restore
        if not isinstance(body,dict) or not pending or pending['expires']<clock() or body.get('token')!=pending['token'] or body.get('confirm') is not True:raise ServiceError('Verify the backup again and explicitly confirm replacement.',400)
        session.pending_restore=None
        return await apply_restore(pending['records'],pending['revision'],session,req)
    @app.get('/api/backup/recovery')
    async def list_recovery(session=Depends(auth)):
        path=store.path.parent/'recovery'
        if path.is_symlink() or path.resolve()!=store.path.parent.resolve()/'recovery':
            raise ServiceError('Invalid recovery directory.',400)
        points=sorted((p for p in path.glob('before-restore-*.sqlite3') if not p.is_symlink() and p.is_file()),key=lambda p:p.stat().st_mtime,reverse=True)
        return {'points':[p.name for p in points],'times':{p.name:int(p.stat().st_mtime*1000) for p in points}}
    @app.post('/api/backup/recover')
    async def restore_recovery(req:Request,session=Depends(auth)):
        from .backup import recovery_records
        body=await req.json()
        if not isinstance(body,dict) or body.get('confirm') is not True:raise ServiceError('Confirm recovery replacement.',400)
        baseline=revisions(store)
        if body.get('revision')!=baseline.get('workspace'):
            raise ServiceError('Workspace changed. Review it before recovering.',409)
        records=recovery_records(store,session.key,body.get('id'))
        return await apply_restore(records,baseline,session,req)
    @app.put('/api/preferences')
    async def put_preferences(req:Request,session=Depends(auth)):
        body=await req.json()
        if not isinstance(body,dict) or set(body)!={'theme','navigation'} or body['theme'] not in ('light','dark') or type(body['navigation']) is not bool:raise ServiceError('Invalid preferences.',400)
        store.write('preferences',session.key,body);return {'saved':True}
    @app.get('/api/preferences')
    async def get_preferences(session=Depends(auth)):
        return store.read('preferences',session.key,{})[1]
    @app.get('/api/capabilities')
    async def capabilities(session=Depends(auth)):
        return {'pymupdf':bool(importlib.util.find_spec('pymupdf')),'ollama_url_configured':bool(config.ollama_url)}
    @app.get('/')
    async def index():return FileResponse(ROOT/'index.html')
    @app.get('/{name}')
    async def asset(name:str):
        if name not in ASSETS:raise ServiceError('Not found.',404)
        return FileResponse(ROOT/name)
    return app
