"""Desktop smoke test for disposable CI checkouts with a fresh installer-created venv."""
import concurrent.futures
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import urllib.request

from startup import ROOT, VENV, URL, instance_at, saved_instance


def main():
    if os.getenv('GITHUB_ACTIONS')!='true' or (ROOT/'data').exists() or Path(sys.prefix).resolve()!=VENV:
        raise RuntimeError('Run only in a clean CI checkout with the installed environment.')
    if os.name=='nt':
        subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',r"""
        $w=New-Object -ComObject WScript.Shell
        $link=$w.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Programs')) 'BlackBoxBrain.lnk'))
        if ($link.TargetPath -ne (Resolve-Path '.venv\Scripts\pythonw.exe').Path -or
            $link.Arguments -notlike '*--desktop*') {exit 1}
        """],check=True)
    else:
        folder=Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')
        entry=(folder/'applications/blackboxbrain.desktop').read_text()
        assert 'Terminal=false' in entry and '--desktop' in entry
    # Exercise the installed launcher, replacing only the external browser invocation.
    code="""import runpy,webbrowser,sys
webbrowser.open=lambda url: url=='http://127.0.0.1:4176'
sys.argv=['startup.py','--desktop']
runpy.run_path('startup.py',run_name='__main__')
"""
    exe=VENV/'Scripts/pythonw.exe' if os.name=='nt' else sys.executable
    def launch(_):
        subprocess.run([exe,'-I','-B','-c',code],cwd=ROOT,timeout=65,check=True)
        return instance_at(URL)
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        a,b=pool.map(launch,range(2))
    assert a and a==b==saved_instance()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def post(path,body,token=None):
        headers={'Content-Type':'application/json'}
        if token:
            headers['Authorization']='Bearer '+token
        with opener.open(urllib.request.Request(URL+'/api/'+path,data=json.dumps(body).encode(),headers=headers),timeout=15) as result:
            return json.load(result)
    password=secrets.token_urlsafe(24)
    token=post('auth/setup',{'password':password,'enable_recovery':False})['token']
    assert post('desktop/quit',{},token)['stopping']
    # Launch immediately, while the old process may still be answering status.
    restarted=launch(0)
    assert restarted and restarted!=a and restarted==saved_instance()
    token=post('auth/login',{'password':password})['token']
    assert post('desktop/quit',{},token)['stopping']
    for _ in range(100):
        if not instance_at(URL):
            print('Desktop shortcut, single instance, immediate restart, login and shutdown OK')
            return
        time.sleep(.1)
    raise RuntimeError('The desktop process did not stop.')


if __name__=='__main__':
    main()
