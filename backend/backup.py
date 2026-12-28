"""Versioned authenticated workspace backup. All managed attachments are inline encrypted records."""
import base64,json,secrets,sqlite3,os,tempfile
from contextlib import closing
from pathlib import Path
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from .passwords import derive
from .errors import ServiceError
MAGIC=b'BBBBAK02'
LEGACY_MAGIC=b'BBBBAK01'
VERSION=2
FILENAME='BlackBoxBrain.backup'
MAX=96*1024*1024
RESERVE=8192
ENVELOPE_OVERHEAD=52
MAX_ENCODED_FILE=4*((MAX+ENVELOPE_OVERHEAD+2)//3)

def export(store,key,password,preferences):
    if not isinstance(password,str) or not 12<=len(password)<=1024:raise ServiceError('Backup password must contain 12–1024 characters.',400)
    with store.lock:
        key=bytes(key)
        store.require_current_key(key)
        records={name:store.read(name,key)[1] for (name,) in store.db.execute('SELECT name FROM encrypted_records').fetchall()}
    if preferences is not None:records['preferences']=preferences
    validate(records)
    raw=json.dumps({'version':VERSION,'records':records},ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    if len(raw)>MAX:raise ServiceError('Backup exceeds the 96 MiB limit.',413)
    salt=secrets.token_bytes(16);nonce=secrets.token_bytes(12);header=MAGIC+salt+nonce
    del records
    cipher=AESGCM(derive(password,salt))
    payload=cipher.encrypt(nonce,raw,header)
    if cipher.decrypt(nonce,payload,header)!=raw:
        raise ServiceError('Backup self-check failed.',500)
    return header+payload

def decrypt(content,password):
    if not isinstance(password,str) or not 12<=len(password)<=1024:raise ServiceError('Enter the backup password (12–1024 characters).',400)
    if content[:8]==LEGACY_MAGIC:raise ServiceError('Older BlackBoxBrain backups cannot be opened in BlackBoxBrain.',400)
    if not ENVELOPE_OVERHEAD<=len(content)<=MAX+ENVELOPE_OVERHEAD or content[:8]!=MAGIC:
        raise ServiceError('Invalid or incompatible BlackBoxBrain backup format.',400)
    try:
        raw=AESGCM(derive(password,content[8:24])).decrypt(content[24:36],content[36:],content[:36])
        data=json.loads(raw)
        if not isinstance(data,dict) or data.get('version')!=VERSION or not isinstance(data.get('records'),dict):raise ValueError()
    except Exception:raise ServiceError('Incorrect backup password or corrupted backup. No data was changed.',400)
    return data['records']

def validate(records):
    try:
        _validate(records)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError) as exc:
        raise ServiceError('Invalid data in backup. Nothing was restored.',400) from exc


def _validate(records):
    from .app import validate_workspace,Settings
    from .models import validate_models
    allowed={'workspace','pdf_library','preferences','settings','models','assistant','usage','connections'}
    if not isinstance(records,dict) or set(records)-allowed or any(not isinstance(v,dict) for v in records.values()):
        raise ServiceError('Unsupported record in this backup.',400)
    if not isinstance(records.get('workspace'),dict):raise ServiceError('Backup contains no valid workspace.',400)
    body_size=sum(len(json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode())
                  for k,v in records.items() if k!='preferences')
    if body_size+RESERVE>MAX:
        raise ServiceError('Backup exceeds the workspace capacity.',413)
    validate_workspace(records['workspace'])
    if 'pdf_library' in records:
        from .pdf_library import validate as validate_pdf_library
        validate_pdf_library(records['pdf_library'])
    if 'assistant' in records and records['assistant']:
        from .assistant import validate_history
        validate_history(records['assistant'])
    if 'models' in records and records['models']!={}:validate_models(records['models'],{})
    if 'settings' in records:
        try:Settings.model_validate(records['settings'])
        except Exception:raise ServiceError('Incompatible settings in backup.',400)
    prefs=records.get('preferences',{})
    if set(prefs)-{'theme','navigation'} or prefs.get('theme','light') not in ('light','dark') or type(prefs.get('navigation',False)) is not bool:
        raise ServiceError('Invalid saved preferences.',400)
    usage=records.get('usage')
    if usage:
        from .usage import validate_usage
        validate_usage(usage)
    if any(not isinstance(item,dict) for item in records.get('connections',{}).values()):
        raise ServiceError('Invalid connection status.',400)

def read_verified(file,password):
    """Use exactly the same authentication and schema checks for verify and restore preview."""
    try:content=base64.b64decode(file,validate=True)
    except (ValueError,TypeError):raise ServiceError('Invalid backup file.',400) from None
    records=decrypt(content,password)
    validate(records)
    return records


def summarize(records):
    """Only aggregate counts, keeping all titles, contents and credentials private."""
    workspace=records['workspace']
    maps=[entry for entry in workspace['notes'] if entry['kind']=='canvas']
    notes=[entry for entry in workspace['notes'] if entry['kind']=='note']
    pdfs=records.get('pdf_library',{})
    canvases=[workspace['ideaMap'],*(entry['mapCanvas'] for entry in maps if 'mapCanvas' in entry)]
    return {'notes':len(notes),'folders':len(workspace['folders']),'maps':len(maps),
            'map_elements':sum(len(canvas['nodes']) for canvas in canvases),
            'pdfs':len(pdfs.get('documents',[])),
            'attachments':sum(len(entry.get('attachments',[])) for entry in notes)+len(workspace.get('markdownAssets',[])),
            'trash_items':len(workspace.get('workspaceTrash',[]))+len(workspace['ideaMap'].get('mapTrash',[]))+len(pdfs.get('trash',[]))}


def verify(file,password):
    return summarize(read_verified(file,password))


def revisions(store):
    with store.lock:
        return dict(store.db.execute('SELECT name,revision FROM encrypted_records'))


def _recovery_copy(store,key):
    directory=store.path.parent/'recovery'
    directory.mkdir(mode=0o700,exist_ok=True)
    if directory.resolve()!=store.path.parent.resolve()/'recovery' or directory.is_symlink():
        raise ServiceError('Invalid recovery directory.',400)
    final=directory/('before-restore-'+secrets.token_hex(12)+'.sqlite3')
    fd,name=tempfile.mkstemp(dir=directory,suffix='.partial')
    os.close(fd)
    temp=Path(name)
    try:
        with closing(sqlite3.connect(temp)) as copy:
            store.db.backup(copy)
            if copy.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:
                raise ServiceError('Recovery copy failed integrity checks.',500)
            if store._identity_state(copy) not in {'ready','disabled'}:
                raise ServiceError('Recovery copy failed identity checks.',500)
            for record,revision,payload in copy.execute('SELECT name,revision,payload FROM encrypted_records'):
                store.unseal(key,payload,f'bbb:{record}:{revision}')
        with temp.open('r+b') as handle:os.fsync(handle.fileno())
        os.replace(temp,final)
        if os.name=='posix':
            descriptor=os.open(directory,os.O_RDONLY)
            try:os.fsync(descriptor)
            finally:os.close(descriptor)
        return final
    finally:
        temp.unlink(missing_ok=True)


def replace(store,key,records,expected):
    """One SQLite transaction; encrypted recovery DB written before replacement."""
    validate(records)
    with store.lock:
        key=bytes(key)
        store.require_identity(check_anchor=True)
        store.require_current_key(key)
        current=revisions(store)
        if current!=expected:
            raise ServiceError('Data changed after preview. Prepare the restore again.',409)
        if 'workspace' not in current:
            raise ServiceError('Save a workspace before restoring.',409)
        try:
            recovery=_recovery_copy(store,key)
        except (OSError,sqlite3.Error,InvalidTag) as exc:
            raise ServiceError('Could not verify the recovery copy. Check free space and permissions. Nothing was replaced.',503) from exc
        prepared=[(name,current.get(name,0)+1,value) for name,value in records.items()]
        # Tombstones preserve revision monotonicity even when a backup omits newer record types.
        for name,revision in current.items():
            if name not in records:prepared.append((name,revision+1,{}))
        with store.db:
            store.db.execute('BEGIN IMMEDIATE')
            for name,revision,value in prepared:
                store.db.execute('INSERT INTO encrypted_records VALUES (?,?,?) ON CONFLICT(name) DO UPDATE SET revision=excluded.revision,payload=excluded.payload',(name,revision,store.seal(key,value,f'bbb:{name}:{revision}')))
            store.refresh_identity_seal()
            store.require_backup_capacity()
            for name,revision,value in prepared:
                if store.read(name,key)!=(revision,value):
                    raise ServiceError('Restore check failed. Changes rolled back.',500)
        return recovery.name

def recovery_records(store,key,name):
    try:return _recovery_records(store,key,name)
    except (OSError,sqlite3.Error,InvalidTag,ValueError,TypeError,OverflowError) as exc:
        raise ServiceError('Recovery point is damaged or unavailable.',400) from exc


def _recovery_records(store,key,name):
    import re
    if not isinstance(name,str) or not re.fullmatch(r'before-restore-[a-f0-9]{24}\.sqlite3',name):raise ServiceError('Invalid recovery ID.',400)
    path=store.path.parent/'recovery'/name
    if path.resolve()!=store.path.parent.resolve()/'recovery'/name or not store._checked_file(path):raise ServiceError('Recovery point not found.',404)
    with store.lock, closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)] or store._identity_state(db) not in {'ready','disabled','unprotected'}:
            raise ServiceError('Recovery point integrity or identity check failed.',400)
        keys=store.recovery_keys(key)
        records=db.execute('SELECT name,revision,payload FROM encrypted_records ORDER BY name')
        first=records.fetchone()
        if first is None:
            raise ServiceError('Recovery point contains no workspace.',400)
        record,revision,payload=first
        for candidate in keys:
            try:
                value=store.unseal(candidate,payload,f'bbb:{record}:{revision}')
            except InvalidTag:
                continue
            try:
                return {record:value,**{name:store.unseal(candidate,blob,f'bbb:{name}:{rev}') for name,rev,blob in records}}
            except InvalidTag:
                break
        raise ServiceError('Recovery point cannot be decrypted with this workspace key.',400)
