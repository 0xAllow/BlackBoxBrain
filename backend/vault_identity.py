"""Per-installation vault anchor for the current Windows user.

The anchor is not stored in the workspace or its backups. This is not a
sandbox against programs already running as the same Windows account.
"""
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import secrets
import sys
import time

REGISTRY_BASE = r"Software\BlackBoxBrain\VaultIdentity\v1"
_VALUE = "Anchor"
_KEY_BYTES = 32
_MAX_PROTECTED = 4096
_RETRY_SECONDS = 1.0


class VaultIdentityError(RuntimeError):
    """The protected local anchor is invalid or could not be accessed."""


class _IncompleteAnchor(VaultIdentityError):
    pass


@lru_cache(maxsize=1)
def _dpapi():
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.c_void_p)]

    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    protect = crypt.CryptProtectData
    protect.argtypes = [
        ctypes.POINTER(Blob), wintypes.LPCWSTR, ctypes.POINTER(Blob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob),
    ]
    protect.restype = wintypes.BOOL
    unprotect = crypt.CryptUnprotectData
    unprotect.argtypes = [
        ctypes.POINTER(Blob), ctypes.POINTER(wintypes.LPWSTR),
        ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
        wintypes.DWORD, ctypes.POINTER(Blob),
    ]
    unprotect.restype = wintypes.BOOL
    local_free = ctypes.WinDLL("kernel32", use_last_error=True).LocalFree
    local_free.argtypes = [ctypes.c_void_p]
    local_free.restype = ctypes.c_void_p
    return Blob, protect, unprotect, local_free


def _transform(data, entropy, *, encrypt):
    import ctypes

    try:
        Blob, protect, unprotect, local_free = _dpapi()
    except (OSError, AttributeError):
        raise VaultIdentityError("Windows data protection is unavailable.") from None

    input_buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    entropy_buffer = (ctypes.c_ubyte * len(entropy)).from_buffer_copy(entropy)
    incoming = Blob(len(data), ctypes.addressof(input_buffer))
    optional = Blob(len(entropy), ctypes.addressof(entropy_buffer))
    outgoing = Blob()
    # User scope is the default. Never pass CRYPTPROTECT_LOCAL_MACHINE and
    # never let the OS present credential or consent UI from the service.
    forbid_ui = 0x1
    try:
        if encrypt:
            ok = protect(ctypes.byref(incoming), "BlackBoxBrain vault identity",
                         ctypes.byref(optional), None, None, forbid_ui,
                         ctypes.byref(outgoing))
        else:
            ok = unprotect(ctypes.byref(incoming), None, ctypes.byref(optional),
                           None, None, forbid_ui, ctypes.byref(outgoing))
        if not ok or not outgoing.pbData:
            raise VaultIdentityError("Windows could not protect or open the vault identity.")
        if encrypt:
            valid = 0 < outgoing.cbData <= _MAX_PROTECTED
        else:
            valid = outgoing.cbData == _KEY_BYTES
        if not valid:
            raise VaultIdentityError("Invalid Windows vault identity data.")
        return ctypes.string_at(outgoing.pbData, outgoing.cbData)
    finally:
        ctypes.memset(ctypes.addressof(input_buffer), 0, len(input_buffer))
        if outgoing.pbData:
            # The output pointer is allocated by Windows and must use LocalFree.
            if not encrypt and outgoing.cbData:
                ctypes.memset(outgoing.pbData, 0, outgoing.cbData)
            local_free(outgoing.pbData)


@lru_cache(maxsize=1)
def _reg_create():
    import ctypes
    from ctypes import wintypes

    create = ctypes.WinDLL("advapi32", use_last_error=True).RegCreateKeyExW
    create.argtypes = [
        wintypes.HKEY, wintypes.LPCWSTR, wintypes.DWORD, wintypes.LPWSTR,
        wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        ctypes.POINTER(wintypes.HKEY), ctypes.POINTER(wintypes.DWORD),
    ]
    create.restype = wintypes.LONG
    return create


class WindowsVaultIdentity:
    """Read or explicitly initialize one DPAPI key for an installation path."""

    def __init__(self, install_root: Path, *, _registry_base=REGISTRY_BASE):
        try:
            root = Path(install_root).resolve(strict=True)
        except (OSError, RuntimeError, ValueError):
            raise VaultIdentityError("The vault installation path cannot be resolved.") from None
        name = os.path.normcase(os.path.normpath(str(root))).encode("utf-8", "surrogatepass")
        self._name = hashlib.sha256(name).hexdigest()
        self._entropy = hashlib.sha256(b"BlackBoxBrain installation anchor v1\0" + name).digest()
        self._registry_base = _registry_base
        self._registry_path = _registry_base + "\\" + self._name

    @staticmethod
    def _registry():
        if sys.platform != "win32":
            raise VaultIdentityError("Windows user vault identity is unavailable on this platform.")
        try:
            import winreg
        except ImportError:
            raise VaultIdentityError("The Windows registry is unavailable.") from None
        return winreg

    def _read_key(self, registry, *, flush=False):
        try:
            key = registry.OpenKey(registry.HKEY_CURRENT_USER, self._registry_path,
                                   0, registry.KEY_QUERY_VALUE)
        except FileNotFoundError:
            return None
        with key:
            try:
                boxed, kind = registry.QueryValueEx(key, _VALUE)
            except FileNotFoundError:
                # A writer may have just won the registry creation race.
                raise _IncompleteAnchor("The Windows vault identity entry is incomplete.") from None
            if kind != registry.REG_BINARY or not isinstance(boxed, bytes) or not 0 < len(boxed) <= _MAX_PROTECTED:
                raise VaultIdentityError("Invalid Windows vault identity entry.")
            anchor = _transform(boxed, self._entropy, encrypt=False)
            if flush:
                registry.FlushKey(key)
            return anchor

    def _wait_read(self, registry, *, flush=False):
        deadline = time.monotonic() + _RETRY_SECONDS
        while True:
            try:
                return self._read_key(registry, flush=flush)
            except _IncompleteAnchor:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.02)

    def read(self):
        """Read without creating anything; an invalid existing entry is an error."""
        registry = self._registry()
        try:
            return self._wait_read(registry)
        except OSError:
            raise VaultIdentityError("The Windows vault identity could not be read.") from None

    def ensure(self, *, require_new=False):
        """For explicit binding only; require_new permits exactly one publisher."""
        import ctypes
        from ctypes import wintypes

        registry = self._registry()
        try:
            current = self._wait_read(registry, flush=True)
            if current is not None:
                if require_new:
                    raise VaultIdentityError("A Windows vault identity already exists for this installation.")
                return current
            anchor = secrets.token_bytes(_KEY_BYTES)
            boxed = _transform(anchor, self._entropy, encrypt=True)
            with registry.CreateKeyEx(registry.HKEY_CURRENT_USER, self._registry_base,
                                      0, registry.KEY_CREATE_SUB_KEY) as base:
                handle = wintypes.HKEY()
                disposition = wintypes.DWORD()
                result = _reg_create()(
                    int(base), self._name, 0, None, 0,
                    registry.KEY_QUERY_VALUE | registry.KEY_SET_VALUE, None,
                    ctypes.byref(handle), ctypes.byref(disposition),
                )
                if result or not handle.value:
                    raise VaultIdentityError("The Windows vault identity entry could not be created.")
                try:
                    if disposition.value == 1:  # REG_CREATED_NEW_KEY: atomic claim.
                        registry.SetValueEx(handle.value, _VALUE, 0, registry.REG_BINARY, boxed)
                        registry.FlushKey(handle.value)
                        return anchor
                    if disposition.value != 2:  # REG_OPENED_EXISTING_KEY
                        raise VaultIdentityError("The Windows vault identity registry state is unexpected.")
                finally:
                    registry.CloseKey(handle.value)
            # Another process won after our initial read. It must finish writing
            # its value; never replace it, even if it is missing or fails DPAPI.
            if require_new:
                raise VaultIdentityError("A Windows vault identity already exists for this installation.")
            current = self._wait_read(registry, flush=True)
            if current is None:
                raise VaultIdentityError("The Windows vault identity entry disappeared during setup.")
            return current
        except (OSError, AttributeError):
            raise VaultIdentityError("The Windows vault identity could not be persisted.") from None



class LinuxVaultIdentity:
    """User-only installation key separate from the SQLite directory.

    Linux file permissions protect against other ordinary users, not programs
    running as this account. The anchor is not the vault decryption key.
    """
    def __init__(self, install_root, *, state_dir=None):
        base = state_dir or Path.home()/'.local'/'state'
        self.directory = base/'blackboxbrain'
        name = hashlib.sha256(os.fsencode(Path(install_root).resolve())).hexdigest()
        self.path = self.directory/(name+'.key')

    @staticmethod
    def _private(info):
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise VaultIdentityError('Installation identity permissions are not private.')

    def _check_directory(self):
        import stat
        info = self.directory.lstat()
        if not stat.S_ISDIR(info.st_mode):
            raise VaultIdentityError('Invalid identity folder.')
        self._private(info)

    def read(self):
        import stat
        try:
            self._check_directory()
            info=self.path.lstat()
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
            raise VaultIdentityError('Invalid key file.')
        with os.fdopen(os.open(self.path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
            actual=os.fstat(f.fileno())
            if not os.path.samestat(info,actual):
                raise VaultIdentityError('Installation identity changed.')
            self._private(actual)
            key=f.read(_KEY_BYTES+1)
        if len(key)!=_KEY_BYTES:
            raise VaultIdentityError('Invalid key size.')
        return key

    def ensure(self, *, require_new=False):
        self.directory.mkdir(mode=0o700,parents=True,exist_ok=True)
        self._check_directory()
        key=secrets.token_bytes(_KEY_BYTES)
        try:
            fd=os.open(self.path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        except FileExistsError:
            if require_new:raise VaultIdentityError('Installation key exists.')
            return self.read()
        with os.fdopen(fd,'wb') as f:
            f.write(key)
            f.flush()
            os.fsync(f.fileno())
        folder=os.open(self.directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:os.fsync(folder)
        finally:os.close(folder)
        if self.read()!=key:raise VaultIdentityError('Cannot verify installation key.')
        return key
