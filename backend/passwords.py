"""In-process Argon2id; only salted verifiers are persisted."""
import base64
import hmac
import re
import secrets

from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

_PATTERN = re.compile(r'^\$argon2id\$v=19\$m=65536,t=3,p=1\$([A-Za-z0-9+/]{22})\$([A-Za-z0-9+/]{43})$')

def derive(password, salt):
    return Argon2id(salt=salt, length=32, iterations=3, lanes=1, memory_cost=65536).derive(password.encode('utf-8'))

def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = derive(password, salt)
    b64 = lambda b: base64.b64encode(b).decode().rstrip('=')
    return f'$argon2id$v=19$m=65536,t=3,p=1${b64(salt)}${b64(digest)}'

def verify_password(password, encoded):
    match = _PATTERN.fullmatch(encoded)
    if not match:
        raise RuntimeError('Unsupported or damaged password hash.')
    return hmac.compare_digest(derive(password, base64.b64decode(match[1]+'==')), base64.b64decode(match[2]+'='))
