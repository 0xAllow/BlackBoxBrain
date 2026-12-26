"""SQLite stores ciphertext only. The data key is wrapped with a separate Argon2id salt."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import stat
import threading
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from .passwords import derive, hash_password, verify_password
from .errors import ServiceError
from .sqlite_policy import configure_journal

_IDENTITY_FIELDS=('credentials','password_recovery','key_id','snapshot_key_history','vault_instance')
_IDENTITY_SEAL='vault_authentication_seal'
# Stable cryptographic domain for existing vaults. Independent of display name.
_IDENTITY_DOMAIN=b'BlackBoxBrain Next vault verification v1\0'


class Store:
    def __init__(self, directory, identity=None):
        self.path = directory/'blackboxbrain.sqlite3'
        self.lock = threading.RLock()
        self.db = None
        self.identity=identity
        self._identity_key=None
        self._identity_problem=None
        if not self._preflight_identity():return
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(self.path, check_same_thread=False, timeout=5)
        try:
            # Recheck on the opened connection before any schema, permission or journal change.
            self.db.execute('PRAGMA trusted_schema=OFF')
            state=self._identity_state(self.db)
            if state in {'mismatch','unavailable'}:
                self._identity_problem=state
                self.close()
                return
            os.chmod(directory, 0o700)
            os.chmod(self.path, 0o600)
            self.db.execute('PRAGMA busy_timeout=5000')
            # The application shares this connection. Avoid concurrent connections
            # to older system SQLite versions, including their WAL checkpoint risk.
            if self.db.execute('PRAGMA locking_mode=EXCLUSIVE').fetchone()!=('exclusive',):
                raise RuntimeError('Could not reserve this workspace for a single local service.')
            self.journal_mode = configure_journal(self.db)
            if self.journal_mode == 'delete':
                # EXCLUSIVE may keep a rollback journal after each commit.
                # SQLite truncates its contents safely before reusing it.
                self.db.execute('PRAGMA journal_size_limit=0')
            self.db.execute('PRAGMA synchronous=' + ('EXTRA' if self.journal_mode == 'delete' else 'FULL'))
            self.db.execute('PRAGMA secure_delete=ON')
            required_sync=3 if self.journal_mode == 'delete' else 2
            if self.db.execute('PRAGMA synchronous').fetchone()!=(required_sync,):
                raise RuntimeError('Could not enable durable SQLite commits.')
            self.db.executescript('''CREATE TABLE IF NOT EXISTS metadata (name TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS encrypted_records (name TEXT PRIMARY KEY, revision INTEGER NOT NULL, payload BLOB NOT NULL);''')
            self.db.commit()
            # With an existing database, CREATE TABLE IF NOT EXISTS may not write.
            # Acquire the exclusive lock now, not only after the first real write.
            self.db.execute('BEGIN EXCLUSIVE')
            self.db.commit()
        except sqlite3.OperationalError as exc:
            self.db.close()
            if getattr(exc,'sqlite_errorcode',None) in {sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED}:
                raise RuntimeError('The workspace is already open by another service or SQLite tool.') from exc
            raise
        except BaseException:
            self.db.close()
            raise

    @staticmethod
    def _checked_file(path):
        try:info=path.lstat()
        except FileNotFoundError:return False
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or
            getattr(info,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0)):
            raise ValueError('Unsafe vault file')
        return True

    def _read_anchor(self):
        from .vault_identity import VaultIdentityError
        try:key=self.identity.read()
        except (OSError,VaultIdentityError):
            self._identity_problem='unavailable'
            return None
        if key is not None and (not isinstance(key,bytes) or len(key)!=32):
            self._identity_problem='unavailable'
            return None
        return key

    def _preflight_identity(self):
        if self.identity is not None:self._identity_key=self._read_anchor()
        if self._identity_problem:return False
        try:
            existing=self._checked_file(self.path)
            if not existing:
                if self._identity_key is not None:
                    self._identity_problem='mismatch'
                    return False
                return True
            if self.identity is not None:
                for suffix in ('-wal','-shm','-journal'):
                    self._checked_file(self.path.with_name(self.path.name+suffix))
            # Immutable mode does not create sidecar files or replay a journal in
            # an unknown database. The regular connection rechecks before writing.
            probe=sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
            try:state=self._identity_state(probe)
            finally:probe.close()
            if state in {'mismatch','unavailable'}:self._identity_problem=state;return False
            return True
        except (sqlite3.DatabaseError,ValueError,OSError):
            self._identity_problem='mismatch'
            return False

    @staticmethod
    def _identity_rows(db):
        tables={name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if not tables:return {},[]
        if tables!={'metadata','encrypted_records'}:raise ValueError('Unrecognized vault layout')
        fields=(*_IDENTITY_FIELDS,_IDENTITY_SEAL)
        rows=dict(db.execute('SELECT name,value FROM metadata WHERE name IN ('+','.join('?'*len(fields))+')',fields))
        record_index=db.execute('SELECT name,revision FROM encrypted_records ORDER BY name').fetchall()
        return rows,record_index

    @staticmethod
    def _identity_hmac(key,rows,record_index):
        payload=json.dumps([[name,rows[name]] for name in _IDENTITY_FIELDS if name in rows]+[['records',record_index]],
                           ensure_ascii=True,separators=(',',':'),allow_nan=False).encode('ascii')
        return hmac.digest(key,_IDENTITY_DOMAIN+payload,'sha256').hex()

    def _identity_state(self,db):
        try:
            rows,record_index=self._identity_rows(db)
            sealed=rows.pop(_IDENTITY_SEAL,None)
            if self.identity is None:
                return 'unavailable' if sealed is not None or 'vault_instance' in rows else 'disabled'
            key=self._identity_key
            if key is None:
                if sealed is not None or 'vault_instance' in rows:return 'mismatch'
                if 'credentials' in rows and json.loads(rows['credentials']) is not None:return 'unprotected'
                return 'ready' if not rows and not record_index else 'mismatch'
            if sealed is None or 'vault_instance' not in rows or 'credentials' not in rows:return 'mismatch'
            seal=json.loads(sealed)
            if isinstance(seal,str) and seal.isascii() and hmac.compare_digest(seal,self._identity_hmac(key,rows,record_index)):
                return 'ready'
            return 'mismatch'
        except (sqlite3.DatabaseError,ValueError,TypeError,OverflowError):return 'mismatch'

    def identity_status(self,*,check_anchor=False):
        with self.lock:
            if self._identity_problem:return self._identity_problem
            if check_anchor and self.identity is not None:
                key=self._read_anchor()
                if self._identity_problem:return self._identity_problem
                before=self._identity_key
                if (key is None)!=(before is None) or (key is not None and not hmac.compare_digest(key,before)):
                    self._identity_problem='mismatch'
                    return self._identity_problem
            if self.identity is None:return 'disabled'
            state=self._identity_state(self.db)
            if state in {'mismatch','unavailable'}:self._identity_problem=state
            return state

    def require_identity(self,*,allow_unprotected=False,check_anchor=False):
        state=self.identity_status(check_anchor=check_anchor)
        if state=='mismatch':raise ServiceError('The vault does not match this installation. No data was changed.',409,'vault_identity_mismatch')
        if state=='unavailable':raise ServiceError('Vault identity is unavailable. No data was changed.',503,'vault_identity_unavailable')
        if state=='unprotected' and not allow_unprotected:
            raise ServiceError('Confirm pairing and enter the current password for this vault.',409,'vault_identity_unprotected')
        return state

    def _bind_identity(self):
        if self.identity is None:return
        from .vault_identity import VaultIdentityError
        # No registry key is ever replaced here. If creation succeeds and the
        # SQLite transaction later fails, startup cannot trust the incomplete vault.
        try:
            if self.identity.read() is not None:
                self._identity_problem='mismatch'
                self.require_identity()
            key=self.identity.ensure(require_new=True)
            if not isinstance(key,bytes) or len(key)!=32:raise VaultIdentityError('Invalid identity key')
        except (OSError,VaultIdentityError):
            self._identity_problem='unavailable';self.require_identity()
        self._identity_key=key
        self.set_meta('vault_instance',secrets.token_hex(32))
        self.refresh_identity_seal()

    def refresh_identity_seal(self):
        """Called in the same transaction that changes sealed metadata or record index."""
        with self.lock:
            if self._identity_key is None:return
            if not self.db.in_transaction:raise RuntimeError('Vault identity writes require a transaction.')
            rows,record_index=self._identity_rows(self.db)
            self.set_meta(_IDENTITY_SEAL,self._identity_hmac(self._identity_key,rows,record_index))

    def meta(self, name, default=None):
        with self.lock:
            row=self.db.execute('SELECT value FROM metadata WHERE name=?',(name,)).fetchone()
            return json.loads(row[0]) if row else default

    def set_meta(self,name,value):
        with self.lock:
            self.db.execute('INSERT INTO metadata VALUES (?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value',(name,json.dumps(value)))

    @property
    def initialized(self):
        return self.meta('credentials') is not None

    def seal(self,key,value,context):
        nonce=secrets.token_bytes(12)
        return nonce+AESGCM(bytes(key)).encrypt(nonce,json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode(),context.encode())

    def unseal(self,key,payload,context):
        return json.loads(AESGCM(bytes(key)).decrypt(payload[:12],payload[12:],context.encode()))

    def credentials(self,password,key):
        salt=secrets.token_bytes(16)
        kek=derive(password,salt)
        return dict(hash=hash_password(password),salt=base64.b64encode(salt).decode(),
                    wrapped=base64.b64encode(self.seal(kek,base64.b64encode(key).decode(),'bbb:key:v1')).decode())

    def setup(self,password,recovery_factory=None):
        with self.lock:
            self.require_identity(check_anchor=True)
            return self._setup(password,recovery_factory)

    def _setup(self,password,recovery_factory):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            if self.initialized: raise ServiceError('A password is already configured.',409)
            key=secrets.token_bytes(32)
            self.set_meta('credentials',self.credentials(password,key))
            self.set_meta('key_id',self._key_id(key))
            self.set_meta('attempts',dict(failures=0,retry_at=0))
            if recovery_factory is not None:
                code,envelope=recovery_factory(key)
                self.set_meta('password_recovery',envelope)
            if self.identity is not None:self._bind_identity()
            return (key,code) if recovery_factory is not None else key

    def _unlock(self,password):
        with self.lock:
            try:
                creds=self.meta('credentials')
                if not creds or not verify_password(password,creds['hash']):return None
                kek=derive(password,base64.b64decode(creds['salt'],validate=True))
                key=base64.b64decode(self.unseal(kek,base64.b64decode(creds['wrapped'],validate=True),'bbb:key:v1'),validate=True)
                if len(key)!=32:raise ValueError('Invalid vault key')
                self.require_current_key(key)
                return key
            except (InvalidTag,KeyError,ValueError,TypeError,RuntimeError):
                if self.identity is not None:
                    self._identity_problem='mismatch';self.require_identity()
                raise

    def unlock(self,password):
        with self.lock:
            self.require_identity()
            return self._unlock(password)

    def login(self,password,pair=False):
        with self.lock:
            state=self.require_identity(allow_unprotected=pair,check_anchor=True)
            with self.db:
                if state=='unprotected':self.db.execute('BEGIN IMMEDIATE')
                key=self._unlock(password)
                if key is None:return None
                if self.identity is not None:
                    try:
                        for name,revision,payload in self.db.execute('SELECT name,revision,payload FROM encrypted_records'):
                            self.unseal(key,payload,f'bbb:{name}:{revision}')
                    except (InvalidTag,ValueError,TypeError):
                        self._identity_problem='mismatch';self.require_identity()
                    if state=='unprotected':self._bind_identity()
                return key

    @staticmethod
    def _key_id(key):
        # The data key is a uniformly random 256-bit value, not a password.
        return hashlib.sha256(b'bbb:dek-id:v1:' + bytes(key)).hexdigest()

    def require_current_key(self,key):
        key_id = self.meta('key_id')
        if key_id is not None and not hmac.compare_digest(key_id, self._key_id(key)):
            raise ServiceError('Workspace key changed. Unlock the workspace again.',401)

    def recovery_keys(self,key):
        """Current key first, then prior keys accessible only with the current key."""
        with self.lock:
            key=bytes(key)
            self.require_current_key(key)
            saved=self.meta('snapshot_key_history')
            history=[] if saved is None else self.unseal(key,base64.b64decode(saved,validate=True),'bbb:snapshot-keys:v1')
            return [bytes(key),*(base64.b64decode(value,validate=True) for value in history)]

    def _rotate_password(self,new,key,authorize,recovery_factory):
        # Caller holds the Store lock and a write transaction. Live revisions stay
        # unchanged; only credential metadata and the encrypted envelopes rotate.
        self.require_current_key(key)
        next_key=secrets.token_bytes(32)
        creds=self.credentials(new,next_key)
        prior=[base64.b64encode(value).decode() for value in self.recovery_keys(key)]
        key_history=base64.b64encode(self.seal(next_key,prior,'bbb:snapshot-keys:v1')).decode()
        code,envelope=recovery_factory(next_key) if recovery_factory is not None else (None,None)
        for (name,) in self.db.execute('SELECT name FROM encrypted_records').fetchall():
            revision,payload=self.db.execute('SELECT revision,payload FROM encrypted_records WHERE name=?',(name,)).fetchone()
            context=f'bbb:{name}:{revision}'
            try:value=self.unseal(key,payload,context)
            except (InvalidTag,ValueError,TypeError):
                if self.identity is not None:
                    self._identity_problem='mismatch';self.require_identity()
                raise
            self.db.execute('UPDATE encrypted_records SET payload=? WHERE name=?',(self.seal(next_key,value,context),name))
        self.require_identity(check_anchor=True)
        authorize()
        self.set_meta('credentials',creds)
        self.set_meta('key_id',self._key_id(next_key))
        self.set_meta('snapshot_key_history',key_history)
        if envelope is not None:
            self.set_meta('password_recovery',envelope)
        else:
            self.db.execute("DELETE FROM metadata WHERE name='password_recovery'")
        self.refresh_identity_seal()
        return next_key,code

    def change_password(self,current,new,key,authorize=lambda:None,recovery_factory=None):
        with self.lock,self.db:
            self.db.execute('BEGIN IMMEDIATE')
            current_key=self.unlock(current)
            if current_key is None:return False
            if not hmac.compare_digest(current_key,bytes(key)):
                raise ServiceError('Workspace key changed. Unlock the workspace again.',401)
            return self._rotate_password(new,key,authorize,recovery_factory)

    def reset_password(self,new,key,authorize=lambda:None,recovery_factory=None):
        """Reset only with a key already authenticated through the recovery envelope."""
        with self.lock,self.db:
            self.db.execute('BEGIN IMMEDIATE')
            self.require_identity()
            if not self.initialized:raise ServiceError('Workspace password is not configured.',409)
            return self._rotate_password(new,key,authorize,recovery_factory)

    def read(self,name,key,default=None):
        with self.lock:
            key=bytes(key)
            self.require_current_key(key)
            row=self.db.execute('SELECT revision,payload FROM encrypted_records WHERE name=?',(name,)).fetchone()
            return (row[0],self.unseal(key,row[1],f'bbb:{name}:{row[0]}')) if row else (0,default)

    def require_backup_capacity(self):
        # AES-GCM adds 12 bytes of nonce and 16 bytes of tag per record.
        # Reserve space for the envelope, record names and export preferences.
        from .backup import MAX,RESERVE
        size=self.db.execute("SELECT coalesce(sum(length(payload)-28),0) FROM encrypted_records WHERE name!='preferences'").fetchone()[0]
        if size+RESERVE>MAX:
            raise ServiceError('Save exceeds backup capacity. Reduce attachments or documents and try again.',413)

    def write(self,name,key,value,expected=None):
        with self.lock,self.db:
            key=bytes(key)
            self.db.execute('BEGIN IMMEDIATE')
            self.require_identity(check_anchor=True)
            self.require_current_key(key)
            row=self.db.execute('SELECT revision FROM encrypted_records WHERE name=?',(name,)).fetchone()
            revision=row[0] if row else 0
            if expected is not None and expected!=revision:raise ServiceError('Workspace changed in another tab. Preserve unsaved edits before reloading.',409)
            revision+=1
            self.db.execute('INSERT INTO encrypted_records VALUES (?,?,?) ON CONFLICT(name) DO UPDATE SET revision=excluded.revision,payload=excluded.payload',
                            (name,revision,self.seal(key,value,f'bbb:{name}:{revision}')))
            self.require_backup_capacity()
            self.refresh_identity_seal()
            return revision

    def clean_journal(self):
        """Best effort after a committed purge; a cleanup failure does not roll back the save."""
        with self.lock:
            if self.journal_mode == 'delete':
                journal=self.path.with_name(self.path.name+'-journal')
                try:
                    return journal.stat().st_size == 0
                except FileNotFoundError:
                    return True
                except OSError:
                    return False
            try:
                return self.db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone() == (0, 0, 0)
            except sqlite3.Error:
                return False

    def close(self):
        with self.lock:
            if self.db is not None:
                self.db.close()
                self.db=None
