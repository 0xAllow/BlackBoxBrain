"""Read-only actual disk inventory. Missing paths are reported, never guessed."""
import importlib.metadata as md,json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def size(path):
    path=Path(path)
    if not path.exists():return {'path':str(path),'bytes':None,'status':'Not installed / missing'}
    total=0;errors=0
    for root,dirs,files in os.walk(path,followlinks=False):
        dirs[:]=[d for d in dirs if not (Path(root)/d).is_symlink()]
        for file in files:
            try:
                p=Path(root)/file
                if not p.is_symlink():total+=p.stat().st_size
            except OSError:errors+=1
    return {'path':str(path),'bytes':total,'unreadable_files':errors}
def report():
    result={'interpreter':sys.executable,'note':'Logical file bytes, not allocated blocks. Categories overlap and must not be added together. Shared caches may serve other applications. No files are removed.','paths':{}}
    paths={'project':ROOT,'venv':sys.prefix,'python_dependencies':Path(sys.prefix)/('Lib/site-packages' if os.name=='nt' else f'lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages'),'application_data':Path(os.environ.get('BBB_DATA_DIR',ROOT/'data')),'project_test_temporary':ROOT/'.test-tmp'}
    try:paths['pip_cache']=subprocess.check_output([sys.executable,'-m','pip','cache','dir'],text=True,timeout=10).strip()
    except (subprocess.SubprocessError,OSError):pass
    for label,path in paths.items():result['paths'][label]=size(path)
    result['packages']={}
    for name in ['fastapi','cryptography','pymupdf','pillow','httpx','uvicorn']:
        try:
            d=md.distribution(name);files=[Path(d.locate_file(f)) for f in d.files or []];total=sum(p.stat().st_size for p in files if p.is_file() and not p.is_symlink());result['packages'][name]={'version':d.version,'bytes':total}
        except (md.PackageNotFoundError,OSError):result['packages'][name]={'bytes':None,'status':'Missing / unreadable'}
    return result
if __name__=='__main__':print(json.dumps(report(),indent=2))
