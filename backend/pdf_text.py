"""Read the embedded text layer in a short-lived process. No file persistence."""
import asyncio
import json
from pathlib import Path
import sys


async def extract(content, limit, *, preview=False):
    from .errors import ServiceError
    from .pdf_library import is_pdf, MAX_BYTES, MAX_TEXT, MAX_PAGES
    if not content or len(content)>MAX_BYTES or not is_pdf(content):
        raise ServiceError('Choose a valid PDF up to 20 MiB.',400)
    child=await asyncio.create_subprocess_exec(
        sys.executable,'-I','-B',str(Path(__file__).resolve()),str(min(limit,MAX_PAGES)),str(MAX_TEXT),str(int(preview)),
        creationflags=0x08000000 if sys.platform=='win32' else 0,
        stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
    try:
        raw,_=await asyncio.wait_for(child.communicate(content),timeout=45)
    except asyncio.TimeoutError:
        raise ServiceError('PDF processing timed out. Try a smaller document.',422) from None
    finally:
        if child.returncode is None:
            try:child.kill()
            except ProcessLookupError:pass
            await child.wait()
    if child.returncode or not raw:
        raise ServiceError('Could not read the PDF. Check the file or try a smaller PDF.',422)
    result=json.loads(raw)
    if 'error' in result:raise ServiceError(result['error'],422)
    return result


def read_pages(data,limit,budget,preview=False):
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    with pymupdf.open(stream=data,filetype='pdf') as doc:
        if doc.needs_pass:return {'error':'Unlock this PDF before importing it.'}
        total=doc.page_count
        if not 1<=total<=100000:return {'error':'Unsupported PDF page count.'}
        pages=[]
        partial=total>limit
        for i in range(min(total,limit)):
            if not budget:
                partial=True
                break
            try:
                text=doc[i].get_text('text',sort=True).replace('\x00','').strip()
            except Exception:
                text=''
            if not text:
                partial=True
                continue
            if len(text)>budget:partial=True
            pages.append({'page':i+1,'text':text[:budget]})
            budget-=len(pages[-1]['text'])
        if not pages:return {'error':'No selectable text found. Image-only pages cannot be indexed.'}
        result={'pages':pages,'total_pages':total,'partial':partial}
        if preview:
            # One bounded thumbnail, never embedded in the vault or backup.
            import base64
            try:
                page=doc[0]
                side=max(page.rect.width,page.rect.height)
                if 0 < side <= 100000:
                    scale=min(1.5,640/side)
                    image=page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False,annots=False)
                    png=image.tobytes('png')
                    if len(png)<=512*1024:
                        result['thumbnail']=base64.b64encode(png).decode('ascii')
            except Exception:
                pass  # A rendering error must not discard extracted text.
        return result


if __name__=='__main__':
    if sys.platform.startswith('linux'):
        import resource
        for key,bound in ((resource.RLIMIT_AS,1024**3),(resource.RLIMIT_CPU,35),(resource.RLIMIT_CORE,0)):
            hard=resource.getrlimit(key)[1]
            resource.setrlimit(key,(bound if hard<0 else min(bound,hard),hard))
    def offline(event,args):
        if event.startswith('socket.'):raise OSError('PDF processing is local.')
    sys.addaudithook(offline)
    try:
        result=read_pages(sys.stdin.buffer.read(),int(sys.argv[1]),int(sys.argv[2]),sys.argv[3]=='1')
    except Exception:
        result={'error':'Cannot read this PDF. Check the file and PDF installation.'}
    sys.stdout.buffer.write(json.dumps(result,ensure_ascii=True).encode('ascii'))
