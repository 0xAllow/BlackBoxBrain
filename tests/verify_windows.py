"""Private Windows verification. Never install into an existing workspace."""
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def stage(root):
    for folder in ('backend','tests'):
        (root/folder).mkdir()
        for file in (ROOT/folder).glob('*.py'):
            shutil.copyfile(file,root/folder/file.name)
    for name in ('startup.py','backend/requirements.txt','tests/portable-v2.b64','index.html',
                 'INSTALL_Windows.bat','START_BlackBoxBrain.bat'):
        shutil.copyfile(ROOT/name,root/name)


def native():
    """Called under the disposable venv only."""
    from backend import shortcuts
    from importlib.metadata import version
    from startup import pins
    for pin in pins():
        name,expected=pin.split('==')
        if version(name)!=expected:
            raise RuntimeError('Unexpected dependency version: '+name)
    dest=ROOT/'links'
    for name in ('Programs','Desktop'):
        (dest/name).mkdir(parents=True)
    shortcuts.icon()
    shortcuts.windows(dest)
    for name in ('Programs','Desktop'):
        if not (dest/name/'BlackBoxBrain.lnk').is_file():
            raise RuntimeError('Shortcut was not created.')


def main(wheelhouse=None):
    if sys.platform!='win32' or sysconfig.get_platform()!='win-amd64' or sys.implementation.name!='cpython':
        raise SystemExit('Native Windows and x64 CPython are required.')
    sys.path.insert(0,str(ROOT))
    from startup import PIP,clean_env,pins
    report={'version':'1.0','python':platform.python_version(),'platform':sysconfig.get_platform(),
            'required':pins(),'steps':{},'status':'failed'}
    step='setup'
    start=time.monotonic()
    def check(label,operation):
        nonlocal step
        step=label
        print('Checking '+label+' ...',flush=True)
        before=time.monotonic()
        operation()
        report['steps'][label]=round(time.monotonic()-before,3)

    try:
        with tempfile.TemporaryDirectory(prefix='BBB verification ') as path:
            root=Path(path).resolve()
            stage(root)
            wheels=root/'wheels'
            py=root/'.venv/Scripts/python.exe'
            env={k:v for k,v in clean_env().items() if not k.upper().startswith('BBB_')}
            env.update(PIP_CONFIG_FILE=os.devnull,BBB_NO_PAUSE='1')
            def run(*args,timeout=240):
                subprocess.run(args,cwd=root,env=env,check=True,timeout=timeout)
            check('fresh environment',lambda:run(sys.executable,'-I','-m','venv',str(root/'.venv')))
            source=['--no-index','--find-links',Path(wheelhouse).resolve().as_uri()] if wheelhouse else ['--index-url','https://pypi.org/simple/']
            check('download pinned binaries',lambda:run(py,'-I','-m','pip','--disable-pip-version-check',
                'download','--no-input','--only-binary=:all:','--dest',wheels,*source,PIP,'-r','backend/requirements.txt',timeout=600))
            cmd=Path(os.environ['SystemRoot'])/'System32/cmd.exe'
            check('installer, PDF checksum, pip check and extraction',lambda:run(cmd,'/d','/c','INSTALL_Windows.bat',
                '--no-shortcuts','--wheelhouse','wheels',timeout=600))
            prefix="import sys;sys.path.insert(0,sys.argv[1]);"
            check('version and shortcut readback',lambda:run(py,'-I','-B','-c',prefix+
                'from tests.verify_windows import native; native()',root))
            for case in ('local_boundary','portable_restore_and_recovery','password_change_restart_and_foreign_vault',
                         'submap_export_isolated','exports_and_live_credentials','scheduled_rotation_and_restore',
                         'desktop_auth_and_shutdown'):
                check(case,lambda:run(py,'-B','-m','unittest','tests.test_local.Local.test_'+case))
            # Inspect the windowless interpreter rather than inheriting the caller console.
            gui=py.with_name('pythonw.exe')
            probe=prefix+"""import ctypes
if ctypes.windll.kernel32.GetConsoleWindow():sys.exit(2)
from backend.tray import windows
sys.exit(0 if windows(probe=True) else 3)"""
            check('pythonw and tray registration',lambda:run(gui,'-I','-B','-c',probe,root,timeout=30))
            step='temporary file cleanup'
        report['status']='passed'
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
        report['failed_step']=step
        report['error_type']=type(error).__name__
        if isinstance(error,subprocess.CalledProcessError):
            report['exit_code']=error.returncode
        print('Verification stopped at '+step+'.',file=sys.stderr)
        if isinstance(error,ValueError):
            print(str(error),file=sys.stderr)
    report['elapsed_seconds']=round(time.monotonic()-start,3)
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=ROOT,prefix='Windows-check-',suffix='.json',delete=False) as out:
        json.dump(report,out,indent=2)
    print('Windows verification '+report['status']+'. Report saved as '+Path(out.name).name)
    return int(report['status']!='passed')


if __name__=='__main__':
    raise SystemExit(main(*sys.argv[1:]))
