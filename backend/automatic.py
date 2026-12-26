"""Device-local backup policy. Only verified copies from this schedule rotate."""
import hashlib
import json
import os
import re
import secrets
import tempfile
import time
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from . import backup
from .errors import ServiceError

CONTEXT = b'BlackBoxBrain/automatic/v1'
INTERVALS = (1, 6, 12, 24, 168)


def atomic(path, content, check=None):
    fd, filename = tempfile.mkstemp(dir=path.parent, prefix='.bbb-')
    temp = Path(filename)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        if check:
            digest = hashlib.sha256(content).digest()
            del content
            raw = temp.read_bytes()
            if hashlib.sha256(raw).digest() != digest:
                raise OSError('Backup write mismatch')
            check(raw)
        os.replace(temp, path)
        if os.name == 'posix':
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        temp.unlink(missing_ok=True)


class Automatic:
    def __init__(self, store):
        self.store = store
        self.root = store.path.parent / 'automatic-backups'
        self.policy = self.root / '.schedule'
        self.error = False

    def _check(self):
        if self.root.is_symlink() or self.root.resolve() != self.root.parent.resolve() / self.root.name:
            raise OSError('Unsafe backup folder')
        if self.policy.is_symlink():
            raise OSError('Unsafe schedule')

    @staticmethod
    def _cipher(key):
        derived = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=CONTEXT).derive(bytes(key))
        return AESGCM(derived)

    def read(self, key):
        self._check()
        if not self.policy.exists():
            return {}
        try:
            if self.policy.stat().st_size > 65536:
                raise ValueError()
            data = self.policy.read_bytes()
            try:
                return json.loads(self._cipher(key).decrypt(data[:12], data[12:], CONTEXT))
            except InvalidTag:
                # The vault rotates its data key on password change and recovery.
                for previous in self.store.recovery_keys(key)[1:]:
                    try:
                        return json.loads(self._cipher(previous).decrypt(data[:12],data[12:],CONTEXT))
                    except InvalidTag:
                        continue
                raise
        except Exception:
            raise ServiceError('Cannot open this device’s schedule. Check the vault or disable the schedule and configure it again.',409) from None

    def status(self, key):
        policy = self.read(key)
        return dict(enabled=bool(policy), hours=policy.get('hours',24), keep=policy.get('keep',7),
                    last=policy.get('last'), failed=self.error)

    def update(self, key, body):
        self._check()
        if body == {'action':'disable'}:
            self.policy.unlink(missing_ok=True)
            self.error = False
            return
        old = self.read(key)
        if body == {'action':'run'} and old:
            self.write(key,old)
            return
        if not isinstance(body,dict) or set(body) != {'hours','keep','password'}:
            raise ServiceError('Invalid backup settings.',400)
        hours,keep,password = body['hours'],body['keep'],body['password']
        if (type(hours) is not int or hours not in INTERVALS or type(keep) is not int
                or not 1<=keep<=30 or not isinstance(password,str) or not 12<=len(password)<=1024):
            raise ServiceError('Choose a supported interval, 1–30 copies and a password of 12–1024 characters.',400)
        # A new password starts a separate retention set.
        files = old.get('files',[]) if old.get('password') == password else []
        self.write(key,dict(body,files=files))

    def due(self, key):
        policy = self.read(key)
        if policy and time.time() >= policy['last'] + 3600*policy['hours']:
            if backup.revisions(self.store) != policy['revisions'] or not (self.root / policy['files'][-1]).is_file():
                self.write(key,policy)

    def write(self, key, policy):
        self.root.mkdir(mode=0o700,exist_ok=True)
        self._check()
        password = policy['password']
        revisions = backup.revisions(self.store)
        name = time.strftime('BBB-%Y%m%d-%H%M%S-') + secrets.token_hex(8) + '.backup'
        def verify(raw):
            backup.validate(backup.decrypt(raw,password))
        target = self.root / name
        atomic(target,backup.export(self.store,key,password,None),verify)
        files = policy['files'] + [name]
        policy.update(files=files[-policy['keep']:],last=int(time.time()),revisions=revisions)
        nonce = secrets.token_bytes(12)
        atomic(self.policy,nonce+self._cipher(key).encrypt(nonce,json.dumps(policy).encode(),CONTEXT))
        for expired in files[:-policy['keep']]:
            if re.fullmatch(r'BBB-\d{8}-\d{6}-[a-f0-9]{16}\.backup',expired):
                (self.root / expired).unlink(missing_ok=True)
        self.error = False
