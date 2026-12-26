"""Per-user desktop entries. No elevation or autostart."""
from pathlib import Path
import os
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def icon():
    from PIL import Image,ImageDraw
    im = Image.new('RGBA',(512,512))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((12,12,499,499),112,'#161326','#8c76d7',14)
    for r,fill in [(196,'#b89aff'),(98,'#faf6ff')]:
        d.polygon([(256+x*r,256+y*r) for x,y in [(0,-1),(.24,-.24),(1,0),(.24,.24),(0,1),(-.24,.24),(-1,0),(-.24,-.24)]],fill)
    im.resize((256,256),Image.Resampling.LANCZOS).save(ROOT/'.venv'/('blackboxbrain.ico' if os.name=='nt' else 'blackboxbrain.png'))


def windows(test_folder=None):
    exe = ROOT/'.venv'/'Scripts'/'pythonw.exe'
    if not exe.is_file():
        raise OSError('Missing pythonw.exe')
    script = r"""
$ErrorActionPreference = 'Stop'
$ws = New-Object -ComObject WScript.Shell
foreach ($where in 'Desktop','Programs') {
    if ($env:BBB_CHECK_FOLDER) {
        $dir = Join-Path $env:BBB_CHECK_FOLDER $where
    } else {
        $dir = [Environment]::GetFolderPath($where)
    }
    if (!$dir) {throw 'Windows shortcut folder is unavailable.'}
    $file = Join-Path $dir 'BlackBoxBrain.lnk'
    $link = $ws.CreateShortcut($file)
    if ((Test-Path -LiteralPath $file) -and $link.WorkingDirectory -ne $env:BBB_ROOT) {
        throw 'A shortcut already exists for a different installation.'
    }
    $link.TargetPath = $env:BBB_PYTHONW
    $link.WorkingDirectory = $env:BBB_ROOT
    $link.Arguments = '-I -B "' + (Join-Path $env:BBB_ROOT 'startup.py') + '" --desktop'
    $link.IconLocation = (Join-Path $env:BBB_ROOT '.venv\blackboxbrain.ico') + ',0'
    $link.Description = 'Open BlackBoxBrain'
    $link.Save()
    $saved = $ws.CreateShortcut($file)
    if (!(Test-Path -LiteralPath $file) -or $saved.TargetPath -ne $env:BBB_PYTHONW -or
        $saved.Arguments -ne $link.Arguments -or $saved.WorkingDirectory -ne $env:BBB_ROOT) {
        throw 'Windows could not verify the saved shortcut.'
    }
}
"""
    shell = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    subprocess.run([shell,'-NoProfile','-NonInteractive','-Command',script],
                   env={**os.environ,'BBB_ROOT':str(ROOT),'BBB_PYTHONW':str(exe),'BBB_CHECK_FOLDER':str(test_folder or '')},check=True,timeout=30)


def quote(value):
    text = str(value).replace('%','%%')
    for ch in ('\\','"',chr(96),'$'):
        text = text.replace(ch,'\\'+ch)
    return '"'+text.replace('\\','\\\\')+'"'


def linux():
    if any(ord(c)<32 for c in str(ROOT)):
        raise ValueError('Unsupported install path')
    home = Path.home()
    data = Path(os.environ.get('XDG_DATA_HOME',''))
    if not data.is_absolute():
        data = home/'.local/share'
    desktop = home/'Desktop'
    helper = '/usr/bin/xdg-user-dir'
    if Path(helper).is_file():
        result = subprocess.run([helper,'DESKTOP'],capture_output=True,text=True,timeout=5)
        path = Path(result.stdout.strip())
        if result.returncode==0 and path.is_absolute():
            desktop = path
    folders = [data/'applications']
    if desktop != home and desktop.is_dir():
        folders.append(desktop)
    exe = ROOT/'.venv/bin/python'
    image = str(ROOT/'.venv/blackboxbrain.png').replace('\\','\\\\')
    entry = f"""[Desktop Entry]
Type=Application
Name=BlackBoxBrain
Comment=Open your local encrypted workspace
Exec={quote(exe)} -I -B {quote(ROOT/'startup.py')} --desktop
Icon={image}
Terminal=false
Categories=Office;
StartupNotify=false
"""
    for folder in folders:
        folder.mkdir(parents=True,exist_ok=True)
        target = folder/'blackboxbrain.desktop'
        if target.is_symlink() or (target.exists() and quote(ROOT/'startup.py') not in target.read_text()):
            raise OSError('Existing shortcut belongs to another installation')
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=folder,delete=False) as f:
            f.write(entry)
        temp = Path(f.name)
        temp.chmod(0o755)
        os.replace(temp,target)


if __name__=='__main__':
    icon()
    if os.name=='nt':
        windows()
    else:
        linux()
    print('BlackBoxBrain shortcuts installed for this user.')
