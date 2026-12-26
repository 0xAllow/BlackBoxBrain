"""Offline workspace recovery: a random 256-bit code wraps the workspace key."""
import base64
import hashlib
import hmac
import re
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

METADATA = 'password_recovery'
_CONTEXT = b'blackboxbrain/recovery/v1'
_HEX = re.compile(r'[0-9a-fA-F]{64}\Z', re.ASCII)


def parse_code(code):
    if not isinstance(code, str) or len(code) > 160:
        return None
    plain = re.sub(r'[ \t\r\n-]', '', code)
    return bytes.fromhex(plain) if _HEX.fullmatch(plain) else None


def wrap_key(secret, key):
    # This code is independently random. Domain separate it from other uses.
    wrapping_key = hmac.new(secret, _CONTEXT, hashlib.sha256).digest()
    nonce = secrets.token_bytes(12)
    envelope = nonce + AESGCM(wrapping_key).encrypt(nonce, bytes(key), _CONTEXT)
    return {'version': 1, 'wrapped': base64.b64encode(envelope).decode('ascii')}


def unwrap_key(secret, credential):
    if secret is None or credential is None:
        return None
    try:
        if not isinstance(credential, dict) or set(credential) != {'version','wrapped'} or credential['version'] != 1:
            return None
        envelope = base64.b64decode(credential['wrapped'], validate=True)
        if len(envelope) != 60:
            return None
        wrapping_key = hmac.new(secret, _CONTEXT, hashlib.sha256).digest()
        key = AESGCM(wrapping_key).decrypt(envelope[:12], envelope[12:], _CONTEXT)
        return key if len(key) == 32 else None
    except (InvalidTag, ValueError, TypeError):
        return None


def fresh_recovery(key):
    secret = secrets.token_bytes(32)
    value = secret.hex().upper()
    return ('-'.join(value[i:i+8] for i in range(0, len(value), 8)), wrap_key(secret, key))


def install_recovery(store, password, expected_key, secret, authorize):
    with store.lock, store.db:
        store.db.execute('BEGIN IMMEDIATE')
        key = store.unlock(password)
        if key is None or not hmac.compare_digest(key, expected_key):
            return False
        store.require_identity(check_anchor=True)
        authorize()
        if secret is None:
            code,credential=fresh_recovery(key)
            store.set_meta(METADATA,credential)
            store.refresh_identity_seal()
            return code
        store.set_meta(METADATA,wrap_key(secret,key))
        store.refresh_identity_seal()
        return True


def recover_workspace(store, code, new_password):
    with store.lock:
        store.require_identity()
        key = unwrap_key(parse_code(code), store.meta(METADATA))
        if key is None:
            return None
        # The old code is consumed atomically with the key change.
        return store.reset_password(new_password, key, recovery_factory=fresh_recovery)
