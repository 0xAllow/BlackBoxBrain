"""BlackBoxBrain's project-local bootstrap. Python 3.11–3.13, standard library only."""
import argparse
from contextlib import contextmanager
from http.client import HTTPException
import hashlib
import shutil
import tempfile
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
MARKER = VENV / ".blackboxbrain-instance.json"
URL = "http://127.0.0.1:4176"
CORE = ROOT / "backend" / "requirements.txt"
PIP = "pip==26.3"
PROBE = """
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import sys
if (sys.implementation.name != 'cpython' or not (3,11) <= sys.version_info[:2] <= (3,13)
        or sys.maxsize <= 2**32 or sys.prefix == sys.base_prefix
        or Path(sys.prefix).resolve() != Path(sys.argv[1]).resolve()):
    sys.exit(2)
valid=True
for pin in sys.argv[2:]:
    name, expected = pin.split('==', 1)
    try:
        actual = version(name.split('[', 1)[0])
    except PackageNotFoundError:
        actual = "missing"
    if actual != expected:
        print(f"{name}: required {expected}, found {actual}")
        valid=False
sys.exit(0 if valid else 1)
"""

def clean_env():
    return {
        key: value for key, value in os.environ.items()
        if not key.upper().startswith(("PIP_", "PYTHON"))
    }

def command(args, **kwargs):
    return subprocess.run(args, cwd=ROOT, env=clean_env(), creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0, **kwargs)

def pins():
    result = [PIP]
    for raw in CORE.read_text(encoding="utf-8").splitlines():
        line=raw.strip()
        if '==' in line and not line.startswith(('#','-')):
            result.append(line)
    return result

def ready(dependencies, *, details=False):
    if VENV.is_symlink() or VENV.resolve()!=VENV or not PYTHON.is_file():
        return False
    try:
        result = command(
            [str(PYTHON), "-I", "-B", "-c", PROBE, str(VENV), *dependencies],
            stdout=subprocess.PIPE if details else subprocess.DEVNULL, stderr=subprocess.DEVNULL,timeout=30,
        )
        if details and result.stdout:
            print(result.stdout.decode('ascii',errors='replace').strip())
        return result.returncode == 0
    except (OSError,subprocess.TimeoutExpired):
        return False

PDF_WHEEL = 'pymupdf-2.2-cp311-abi3-win_amd64.whl'
# https://pypi.org/project/pymupdf/2.2/#files
PDF_DIGEST = 'c22e081d07d4b5596ca11c4fda6c8a6bd882205cebe956e063796672374a5e76'


def verify_pdf(folder):
    files = [p for p in folder.iterdir() if p.name.lower().startswith('pymupdf-')]
    if len(files)!=1 or files[0].name.lower()!=PDF_WHEEL:
        raise ValueError('Expected exactly one PyMuPDF 2.2 Windows x64 wheel.')
    with files[0].open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=PDF_DIGEST:
            raise ValueError('Incorrect PyMuPDF wheel checksum. Installation stopped.')
    return files[0]


@contextmanager
def pdf_source(wheelhouse, env):
    """Keep the exact verified bytes private until pip finishes."""
    if sys.platform != 'win32':
        yield []
        return
    with tempfile.TemporaryDirectory(prefix='BBB PDF ') as path:
        folder = Path(path)
        if wheelhouse:
            candidate = wheelhouse / PDF_WHEEL
            if not candidate.is_file():
                raise RuntimeError('Missing Windows x64 wheel: ' + PDF_WHEEL)
            shutil.copyfile(candidate, folder / PDF_WHEEL)
        else:
            subprocess.run([str(PYTHON), '-I', '-m', 'pip', '--disable-pip-version-check',
                            'download', '--only-binary=:all:', '--no-deps', '--no-input',
                            '--index-url', 'https://pypi.org/simple/', '--dest', path,
                            'PyMuPDF==2.2'], check=True, env=env, cwd=ROOT, timeout=600)
        try:
            wheel = verify_pdf(folder)
        except ValueError as error:
            raise RuntimeError(str(error)) from error
        yield [str(wheel)]


def setup(dependencies,repair=False,wheelhouse=None):
    if VENV.is_symlink() or VENV.resolve()!=VENV:
        raise RuntimeError("The .venv folder must not be a symlink or junction.")
    lock = ROOT / ".setup.lock"
    try:
        lock.mkdir()
    except FileExistsError:
        raise RuntimeError(
            "Another setup may be running. If it has stopped, remove the empty .setup.lock folder and retry."
        ) from None
    try:
        if ready(dependencies) and not repair:
            return
        if not ready([]):
            if VENV.exists():
                if not repair:
                    raise RuntimeError("The .venv interpreter is not usable. Restore its base Python, rename .venv, or run --repair.")
                renamed = ROOT / (".venv-broken-" + secrets.token_hex(4))
                VENV.rename(renamed)
                print("Preserved the previous environment at " + str(renamed), flush=True)
            print("Creating a project-local Python environment...", flush=True)
            result = command([sys.executable, "-I", "-m", "venv", str(VENV)])
            if result.returncode:
                raise RuntimeError(
                    "Could not create .venv. On Debian/Ubuntu install python3-venv, "
                    "then rename the incomplete .venv folder and retry."
                )
        source = (["--no-index", "--find-links", wheelhouse.as_uri()] if wheelhouse
                  else ["--index-url", "https://pypi.org/simple/"])
        print(f"Installing packages from {wheelhouse or 'PyPI'} into .venv...", flush=True)
        pip_install = [
            str(PYTHON), "-I", "-m", "pip", "--disable-pip-version-check",
            "install", "--no-input", "--no-compile", *source,
            "--only-binary=:all:",
        ]
        args = [*pip_install, "-r", str(CORE)]
        if repair:args.append("--force-reinstall")
        env = {**clean_env(), "PIP_CONFIG_FILE": os.devnull}
        if subprocess.run([str(PYTHON),"-I","-m","pip","--version"],env=env,cwd=ROOT,
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
            if command([str(PYTHON),"-I","-m","ensurepip","--upgrade"]).returncode:
                raise RuntimeError("Cannot initialize pip. Install the matching venv package and retry.")
        if not ready([PIP]):
            # Only the project-local pip is upgraded, before resolving application wheels.
            if subprocess.run([*pip_install, PIP], cwd=ROOT, env=env).returncode:
                raise RuntimeError("The project pip could not be updated. Check access to PyPI or provide a trusted --wheelhouse.")
        with pdf_source(wheelhouse, env) as pdf:
            failed = subprocess.run([*args, *pdf], cwd=ROOT, env=env).returncode
        if failed or not ready(dependencies):
            raise RuntimeError("Dependency installation did not complete. Read the pip error above and retry.")
        if subprocess.run(
            [str(PYTHON), "-I", "-m", "pip", "--disable-pip-version-check", "check"],
            cwd=ROOT, env=env,
        ).returncode:
            raise RuntimeError("The installed Python packages have conflicting requirements.")
    finally:
        lock.rmdir()

def status_at(url):
    try:
        class Direct(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args):return None
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),Direct())
        with opener.open(url + "/api/auth/status", timeout=0.5) as response:
            value = json.loads(response.read(8192))
            return value if isinstance(value,dict) else {}
    except (OSError,ValueError,HTTPException):
        return {}

def instance_at(url):
    return status_at(url).get("launcher_instance")

def saved_instance():
    try:
        value = json.loads(MARKER.read_text(encoding="utf-8"))
        return value.get("instance") if isinstance(value, dict) else None
    except (OSError, ValueError):
        return None

def open_page(no_browser):
    print("BlackBoxBrain is ready at " + URL, flush=True)
    if not no_browser:
        if not webbrowser.open(URL):popup("Open "+URL+" in your browser.")

def serve(no_browser):
    old = saved_instance()
    status = status_at(URL) if old else {}
    ours = old and status.get("launcher_instance") == old
    if ours and not status.get("stopping"):
        record("reused")
        open_page(no_browser)
        return 0
    # Wait for the previous worker to release both the listener and SQLite.
    # This also handles a listener that has closed before cleanup finishes.
    if old:
        with process_lock(".backend.lock"):
            pass
    with socket.socket() as sock:
        sock.settimeout(0.3)
        if sock.connect_ex(("127.0.0.1", 4176)) == 0:
            record("port-busy")
            raise RuntimeError("Port 4176 is used by another process. Stop that process before starting this project.")
    instance = secrets.token_urlsafe(24)
    # This edition must never inherit an older workspace's data path.
    data = ROOT / "data"
    if data.is_symlink() or (hasattr(data, "is_junction") and data.is_junction()) or data.resolve() != data:
        raise RuntimeError("The BlackBoxBrain data folder must not point elsewhere.")
    for suffix in ("", "-journal", "-wal", "-shm"):
        member = data / ("blackboxbrain.sqlite3" + suffix)
        if member.is_symlink() or (member.exists() and (not member.is_file() or member.stat().st_nlink != 1)):
            raise RuntimeError("The BlackBoxBrain database files must be ordinary local files.")
    defaults = {k: v for k, v in clean_env().items()
                if k.upper() not in {"BBB_OLLAMA_URL", "BBB_CLOUD_BASE_URL", "BBB_CLOUD_PROVIDER"}}
    environment = {
        **defaults, "BBB_LAUNCHER_INSTANCE": instance,
        "BBB_DATA_DIR": str(data), "BBB_ORIGIN": "",
    }
    hidden = dict(stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                  **({'creationflags':subprocess.CREATE_NO_WINDOW} if os.name=='nt' else {'start_new_session':True}))
    child = subprocess.Popen([str(PYTHON),"-I","-B","-c",
        "import sys; sys.path.insert(0,sys.argv[1]); from startup import worker; worker()",str(ROOT)],
        cwd=ROOT,env=environment,**({} if no_browser else hidden))
    started = False
    try:
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if child.poll() is not None:
                record("backend-exited")
                raise RuntimeError("Backend could not start. Run the checker or start with --no-browser for details.")
            if instance_at(URL) == instance:
                temp = MARKER.with_suffix(".tmp-"+secrets.token_hex(5))
                temp.write_text(json.dumps({"instance":instance}),encoding="utf-8")
                temp.replace(MARKER)
                started = True
                record("ready")
                open_page(no_browser)
                return child.wait() if no_browser else 0
            time.sleep(.2)
        record("health-timeout")
        raise RuntimeError("Backend did not become ready in 45 seconds.")
    except KeyboardInterrupt:
        return 0
    finally:
        if not started and child.poll() is None:
            child.terminate()
        if no_browser and saved_instance()==instance:
            MARKER.unlink(missing_ok=True)


def record(event):
    # Fixed event codes only. No exception bodies, command lines or user content.
    try:
        if VENV.is_symlink() or VENV.resolve()!=VENV:
            return
        file = VENV / "launcher.log"
        if file.is_symlink() or (file.exists() and (not file.is_file() or file.stat().st_nlink!=1)):
            return
        with file.open('w' if file.exists() and file.stat().st_size>32768 else 'a') as log:
            print(time.strftime('%Y-%m-%d %H:%M:%S'),event,file=log)
    except OSError:
        pass


@contextmanager
def process_lock(name):
    with (VENV / name).open('a+b') as handle:
        deadline = time.monotonic() + 45
        while True:
            try:
                if os.name=='nt':
                    import msvcrt
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    import fcntl
                    fcntl.flock(handle,fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except (PermissionError,BlockingIOError):
                if time.monotonic() >= deadline:
                    raise RuntimeError("The previous launch or shutdown is still running. Try again shortly.") from None
                time.sleep(.1)
        yield


def worker():
    with process_lock(".backend.lock"):
        from backend.__main__ import main
        main()


def launch(no_browser):
    if no_browser:
        return serve(True)
    with process_lock(".launch.lock"):
        return serve(False)


def popup(message):
    if os.name=='nt':
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,message,'BlackBoxBrain',0x10)
    else:
        for tool,option in (('/usr/bin/zenity',['--error','--text']),('/usr/bin/notify-send',['BlackBoxBrain']),('/usr/bin/xmessage',['-center'])):
            if Path(tool).exists():
                subprocess.run([tool,*option,message])
                break


def main():
    parser = argparse.ArgumentParser(description="Check dependencies, prepare a local environment and start BlackBoxBrain.")
    action=parser.add_mutually_exclusive_group()
    action.add_argument("--verify-windows",action="store_true",help="Verify a disposable Windows installation.")
    action.add_argument("--check",action="store_true",help="Verify the environment without installing.")
    action.add_argument("--prepare",action="store_true",help="Install dependencies and verify imports.")
    action.add_argument("--repair",action="store_true",help="Reinstall application packages and verify imports.")
    parser.add_argument("--desktop",action="store_true",help="Launch from the installed shortcut.")
    parser.add_argument("--no-shortcuts",action="store_true",help="Skip desktop integration.")
    parser.add_argument("--no-browser",action="store_true",help="Do not launch a browser window.")
    parser.add_argument("--wheelhouse",type=Path,help="Install offline from a trusted directory of binary wheels.")
    args=parser.parse_args()
    if args.wheelhouse:
        args.wheelhouse=args.wheelhouse.resolve()
        if not args.wheelhouse.is_dir() or not (args.prepare or args.repair or args.verify_windows):
            parser.error("--wheelhouse requires a local directory and --prepare, --repair or --verify-windows.")
    if sys.implementation.name != "cpython" or not (11 <= sys.version_info.minor <= 13 and sys.version_info.major == 3) or sys.maxsize <= 2**32:
        parser.exit(2, "BlackBoxBrain needs 64-bit CPython 3.11, 3.12 or 3.13.\n")
    try:
        if args.verify_windows:
            if sys.platform!='win32':
                raise RuntimeError("The Windows verification requires native Windows x64.")
            return subprocess.run([sys.executable,'-I','-B',str(ROOT/'tests'/'verify_windows.py'),
                                   *([str(args.wheelhouse)] if args.wheelhouse else [])],
                                  cwd=ROOT,env=clean_env()).returncode
        dependencies=pins()
        installed=ready(dependencies,details=args.check)
        if args.desktop and not installed:
            record("environment-mismatch")
            raise RuntimeError("Run the installer again in this folder to repair the desktop shortcut.")
        if args.check and not installed:
            print("Local environment missing or versions differ. Run the installer.")
            return 1
        if args.repair or not installed:
            previous=saved_instance()
            if previous and instance_at(URL)==previous:
                raise RuntimeError("Stop this installation before updating packages.")
            setup(dependencies,repair=args.repair,wheelhouse=args.wheelhouse)
        if not installed or args.check or args.prepare or args.repair:
            if command([str(PYTHON),"-B","-m","backend.check_install"]).returncode:
                raise RuntimeError("Environment check failed. Run --repair to reinstall the packages.")
        if (args.prepare or args.repair or not installed) and not args.no_shortcuts:
            if command([str(PYTHON),"-I","-B",str(ROOT/"backend"/"shortcuts.py")]).returncode:
                if os.name=="nt" and (args.prepare or args.repair):
                    raise RuntimeError("Dependencies installed but Windows shortcuts failed. Check permissions or use --no-shortcuts.")
                print("Shortcut installation failed. Start with the launcher script or reinstall after checking permissions.",file=sys.stderr)
        return 0 if args.check or args.prepare or args.repair else launch(args.no_browser)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        record("launch-failed")
        if args.desktop:
            popup(str(error))
            return 1
        parser.exit(1, f"BlackBoxBrain: {error}\n")

if __name__ == "__main__":
    raise SystemExit(main())
