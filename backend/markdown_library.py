"""Bounded, local folder interchange. Never interprets a path as a server filename."""
import base64
from binascii import Error as BinaryError
import hashlib
from html import escape
import io
import posixpath
import re
import secrets
from urllib.parse import quote, unquote, urlsplit
from zipfile import ZipFile, ZIP_DEFLATED
from .errors import ServiceError
from .note_exports import SafeHTML, export as export_note

MAX_FILES = 500
MAX_BYTES = 8 * 1024 * 1024
MAX_TEXT = 256 * 1024
ASSET_EXT = {'.png','.jpg','.jpeg','.gif','.webp','.bmp','.tif','.tiff','.pdf','.csv','.txt','.json',
             '.mp3','.wav','.ogg','.mp4','.webm','.docx','.xlsx','.pptx','.odt','.ods','.zip'}
BLOCKED_NAMES = re.compile(r'^(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])$', re.I)
ASCII_ID = re.compile(r'[a-z0-9]{24}')
LINK = re.compile(r'!?\[\[([^\]\n]{1,500})\]\]|!?\[([^\]\n]{0,500})\]\(((?:[^()\n]|\((?:[^()\n]|\([^()\n]*\))*\)){1,500})\)')

def fail(message, status=400):
    raise ServiceError(message, status)

def filename(path, *, stored=False):
    # The virtual library root is not part of the selected relative file path.
    if not isinstance(path, str) or not path or len(path) > (461 if stored else 230):
        fail('Invalid Markdown library path.')
    if stored and any(len(part)>230 for part in path.split('/',1)):
        fail('Invalid Markdown library path.')
    for part in path.split('/'):
        if (not part or part.startswith('.') or part.endswith((' ', '.')) or
            re.search(r'[\\:<>"|?*\x00-\x1f\x7f]', part) or BLOCKED_NAMES.fullmatch(part.split('.')[0])):
            fail('The folder contains a path that cannot be used safely on Windows and Linux.')
    return path

def binary(text):
    if not isinstance(text, str) or len(text) > MAX_BYTES * 4 // 3 + 4:
        fail('Invalid attachment.')
    try:
        return base64.b64decode(text, validate=True)
    except (ValueError, BinaryError):
        fail('Invalid attachment encoding.')

def digest(html):
    return hashlib.sha256(html.encode('utf-8')).hexdigest()

def validate_assets(assets):
    total = 0
    seen = set()
    ids = set()
    if not isinstance(assets, list) or len(assets) > MAX_FILES:
        fail('Too many Markdown library attachments.')
    for asset in assets:
        if not isinstance(asset, dict) or set(asset) != {'id','path','data'}:
            fail('Invalid Markdown library attachment.')
        path = filename(asset['path'],stored=True)
        if (posixpath.splitext(path)[1].lower() not in ASSET_EXT or
            path.casefold() in seen or not isinstance(asset['id'], str) or
            not ASCII_ID.fullmatch(asset['id']) or asset['id'] in ids):
            fail('Conflicting or unsupported Markdown library attachment.')
        total += len(binary(asset['data']))
        if total > MAX_BYTES:
            fail('The stored Markdown library exceeds its 8 MiB attachment limit.', 413)
        seen.add(path.casefold())
        ids.add(asset['id'])

def validate_note(note):
    meta = note.get('markdown')
    if not isinstance(meta, dict) or set(meta) != {'path','original','digest','title','folder'}:
        fail('Invalid Markdown note metadata.')
    if (not filename(meta['path'],stored=True).lower().endswith('.md') or
        not isinstance(meta['original'], str) or len(meta['original'].encode('utf-8')) > MAX_TEXT or
        not isinstance(meta['digest'], str) or not re.fullmatch(r'[0-9a-f]{64}', meta['digest']) or
        not all(isinstance(meta[k], str) and len(meta[k]) <= 1000 for k in ('title','folder'))):
        fail('Invalid Markdown note metadata.')

def link_id(target, source, paths, wiki):
    try:
        uri = urlsplit(target.strip().strip('<>'))
    except ValueError:
        return None
    if uri.scheme or uri.netloc or not uri.path or uri.path.startswith(('/', '\\')):
        return None
    part = unquote(uri.path)
    if '\\' in part:
        return None
    sibling = posixpath.normpath(posixpath.join(posixpath.dirname(source), part))
    candidates = [sibling] + ([posixpath.normpath(part)] if wiki else [])
    for key in candidates:
        for name in (key, key+'.md'):
            if name.casefold() in paths:
                return paths[name.casefold()]
    if wiki and '/' not in part:
        matches = [ident for key,ident in paths.items() if posixpath.basename(key) in (part.casefold(),part.casefold()+'.md')]
        if len(matches) == 1:
            return matches[0]
    return None

def external_url(value):
    if re.search(r'[\s\\\x00-\x1f\x7f]',value):
        return False
    try:
        uri=urlsplit(value)
        return (uri.scheme in ('http','https') and bool(uri.hostname) and
                uri.username is None and uri.port != 0)
    except ValueError:
        return False


class RichNoteHTML(SafeHTML):
    """Use the export allowlist, resolving only relative links to library entries."""
    def __init__(self,source,paths):
        super().__init__()
        self.source,self.paths=source,paths

    def handle_starttag(self,tag,attributes):
        if not self.blocked and tag=='a':
            href=dict(attributes).get('href')
            ident=link_id(href,self.source,self.paths,False) if href else None
            if ident and ASCII_ID.fullmatch(ident):
                self.out.append(f'<a href="#" data-bbb-md-link="{ident}">')
                return
            attributes=[(k,v) for k,v in attributes if k!='href' or (v and external_url(v))]
        super().handle_starttag(tag,attributes)


def render(raw, source, paths):
    rich=re.match(r'^# [^\r\n]*\r?\n\r?\n<!-- BlackBoxBrain rich note -->\r?\n',raw)
    if rich:
        parser=RichNoteHTML(source,paths)
        parser.feed(raw[rich.end():])
        parser.close()
        return ''.join(parser.out)
    def text_links(line):
        fragments = []
        prev = 0
        for match in LINK.finditer(line):
            fragments.append(escape(line[prev:match.start()], quote=False))
            wiki, label, dest = match.groups()
            label = (wiki.split('|',1)[-1] if wiki else label) or dest or ''
            ident = link_id(wiki.split('|',1)[0] if wiki else dest, source, paths, bool(wiki))
            if ident:
                fragments.append(f'<a href="#" data-bbb-md-link="{ident}">{escape(label,quote=False)}</a>')
            elif dest and not match[0].startswith('!') and external_url(dest):
                fragments.append(f'<a href="{escape(dest)}" rel="noopener noreferrer">{escape(label,quote=False)}</a>')
            else:
                fragments.append(escape(match[0],quote=False))
            prev = match.end()
        fragments.append(escape(line[prev:], quote=False))
        return ''.join(fragments)

    def inline(line):
        # Older exports embedded images directly in plain Markdown.
        parts = re.split(r'(<img\s+[^<>]*>)',line,flags=re.I)
        for i,part in enumerate(parts):
            if i%2:
                image=SafeHTML()
                image.feed(part)
                image.close()
                parts[i]=''.join(image.out) or escape(part,quote=False)
            else:
                parts[i]=text_links(part)
        return ''.join(parts)

    output = []
    code = None
    lines=raw.splitlines()
    # A generated heading duplicates the filename already used as the note title.
    if (len(lines)>1 and not lines[1] and lines[0].startswith('# ') and
            clean_part(lines[0][2:],'Note')==posixpath.basename(source)[:-3]):
        lines=lines[2:]
    for line in lines:
        if code is not None:
            marker=line.lstrip(' ')
            if len(line)-len(marker)<=3 and marker.startswith(fence) and not marker.rstrip(' \t').strip(fence[0]):
                output.append('<pre'+language+'><code>'+escape('\n'.join(code),quote=False)+'</code></pre>')
                code = None
            else:
                code.append(line)
            continue
        opening=re.fullmatch(r' {0,3}(`{3,}|~{3,})(.*)',line)
        if opening:
            fence,info=opening.groups()
            lang=info.strip().lower()
            language=f' data-language="{lang}"' if re.fullmatch(r'[a-z0-9+-]{1,30}',lang) else ''
            code=[]
            continue
        heading = re.match(r'^(#{1,6})\s+(.+)$', line)
        if heading:
            tag = f'h{len(heading[1])}'
            output.append(f'<{tag}>{inline(heading[2])}</{tag}>')
        elif line.strip():
            # Paragraph elements already supply spacing; separators are not extra paragraphs.
            output.append('<p>'+inline(line)+'</p>')
    if code is not None:
        output.append('<pre'+language+'><code>'+escape('\n'.join(code),quote=False)+'</code></pre>')
    return ''.join(output) or '<p><br></p>'

def ingest(payload, workspace):
    if not isinstance(payload,dict) or not isinstance(payload.get('files'),list) or not 1<=len(payload['files'])<=MAX_FILES:
        fail('Select a folder with between 1 and 500 supported files.')
    root = filename(payload.get('name'))
    if '/' in root:
        fail('Choose one Markdown folder.')
    prefix = root
    occupied = {folder.casefold().split('/')[0] for folder in workspace['folders']}
    occupied.update(a['path'].split('/')[0].casefold() for a in workspace.get('markdownAssets',[]))
    counter = 2
    while prefix.casefold() in occupied:
        suffix = f' ({counter})'
        prefix = root[:230-len(suffix)].rstrip(' .') + suffix
        counter += 1
    paths, parsed, total = {}, [], 0
    for file in payload['files']:
        if not isinstance(file,dict) or set(file) != {'path','data'}:
            fail('Invalid Markdown library file.')
        path = filename(file['path'])
        filename(prefix+'/'+path,stored=True)
        key = path.casefold()
        if key in paths:
            fail('Two selected paths differ only in case.')
        ext = posixpath.splitext(path)[1].lower()
        raw = binary(file['data'])
        total += len(raw)
        if total > MAX_BYTES:
            fail('The import exceeds 8 MiB.',413)
        if ext == '.md':
            if len(raw) > MAX_TEXT:
                fail('A Markdown file exceeds 256 KiB.',413)
            try:
                raw = raw.decode('utf-8')
            except UnicodeDecodeError:
                fail('Markdown files must be encoded as UTF-8.')
        elif ext not in ASSET_EXT:
            fail('The folder contains an unsupported file type.')
        ident = secrets.token_hex(12)
        paths[key] = ident
        parsed.append((path, ident, raw))
    for path in paths:
        parents = path.split('/')
        if any('/'.join(parents[:i]) in paths for i in range(1,len(parents))):
            fail('A file and a folder have the same path.')
    notes, assets, folders = [], [], set()
    for path, ident, raw in parsed:
        full = prefix+'/'+path
        if isinstance(raw,str):
            folder, basename = posixpath.split(full)
            title = basename[:-3]
            html = render(raw.removeprefix('\ufeff'), path, paths)
            folders.add(folder)
            notes.append({'id':ident,'kind':'note','title':title,'folder':folder,'favorite':False,'html':html,
                          'markdown':{'path':full,'original':raw,'digest':digest(html),'title':title,'folder':folder}})
        else:
            assets.append({'id':ident,'path':full,'data':base64.b64encode(raw).decode('ascii')})
    if not notes:
        fail('The selection contains no Markdown notes.')
    return notes, sorted(folders), assets

def clean_part(value, fallback):
    result=re.sub(r'[\\/:<>"|?*\x00-\x1f\x7f]','_',value).strip(' .')[:75].rstrip(' .')
    if not result or BLOCKED_NAMES.fullmatch(result.split('.')[0]):
        return fallback
    return result


class SharingHTML(SafeHTML):
    """Emit opaque, local placeholders for valid managed links in the active HTML."""
    def __init__(self, source, destination_paths):
        super().__init__()
        self.source = source
        self.destination_paths = destination_paths
        self.references = {}
        self.anchors = []

    def handle_starttag(self, tag, attributes):
        if not self.blocked and tag == 'a':
            managed = [value for name, value in attributes if name == 'data-bbb-md-link']
            if managed:
                hrefs = [value for name, value in attributes if name == 'href']
                # A forged/ambiguous attribute must not opt an unrelated asset into export.
                ident = managed[0] if len(managed) == 1 and hrefs == ['#'] else None
                path = self.destination_paths.get(ident) if isinstance(ident, str) and ASCII_ID.fullmatch(ident) else None
                if not path:
                    self.anchors.append(False)
                    return
                token = 'https://markdown.invalid/' + secrets.token_hex(12)
                relative = quote(posixpath.relpath(path, posixpath.dirname(self.source) or '.'))
                self.references[token] = (ident, relative)
                self.anchors.append(True)
                return super().handle_starttag(tag, [('href', token)])
            self.anchors.append(True)
        return super().handle_starttag(tag, attributes)

    def handle_endtag(self, tag):
        if not self.blocked and tag == 'a':
            if not self.anchors or not self.anchors.pop():
                return
        return super().handle_endtag(tag)


def indexed_import_paths(originals):
    """Rebuild only unambiguous original import links; omit conflicting paths."""
    by_root = {}
    for ident, path in originals.items():
        root, sep, relative = path.partition('/')
        if not sep or not relative:
            continue
        paths = by_root.setdefault(root.casefold(), {})
        key = relative.casefold()
        if key in paths and paths[key] != ident:
            paths[key] = None
        else:
            paths[key] = ident
    return {root: {path: ident for path, ident in paths.items() if ident}
            for root, paths in by_root.items()}


def bounded(text, units=230, octets=255):
    # Windows counts UTF-16 code units, Linux commonly limits each component to 255 bytes.
    return text.encode('utf-8')[:octets].decode('utf-8','ignore').encode('utf-16-le')[:2*units].decode('utf-16-le','ignore').rstrip(' .')


def allocate(preferred, used, directories, counters):
    folders,leaf=posixpath.split(preferred)
    parts=[bounded(part) or 'Folder' for part in folders.split('/') if part]
    stem,ext=posixpath.splitext(leaf)
    parent='/'.join(parts)
    if parent:parent+='/'
    room=230-len(parent.encode('utf-16-le'))//2-len(ext)
    if room<1 or any('/'.join(parts[:i]).casefold() in used for i in range(1,len(parts)+1)):
        parent='';room=230-len(ext)
    token=(parent+stem+ext).casefold()
    i=counters.get(token,1)
    while True:
        suffix='' if i==1 else f' ({i})'
        if len(suffix)>=room:
            suffix=str(i)
            if len(suffix)>room:
                parent='';room=230-len(ext);continue
            base=''
        else:
            base=bounded(stem,room-len(suffix),255-len((suffix+ext).encode())) or '_'
            if BLOCKED_NAMES.fullmatch(base.split('.')[0]):base='_'
        path=parent+base+suffix+ext
        key=path.casefold()
        if key not in used and key not in directories:
            filename(path)
            used.add(key)
            counters[token]=i+1
            if parent:
                directories.update('/'.join(parts[:j]).casefold() for j in range(1,len(parts)+1))
            return path
        i+=1


def archive(workspace, include_all=False, captures=False):
    assets = workspace.get('markdownAssets',[])
    validate_assets(assets)
    plans = []
    used,directories,counters=set(),set(),{}
    ids={a['id']:allocate(a['path'],used,directories,counters) for a in assets}
    asset_paths=ids.copy();original_assets={a['id']:a['path'] for a in assets}
    entries = [n for n in workspace.get('notes',[]) if n.get('kind') == 'note']
    originals={**original_assets,**{n['id']:n['markdown']['path'] for n in entries if n.get('markdown')}}
    ambiguous_ids = set(ids) & {n['id'] for n in entries}
    for ident in ambiguous_ids:
        originals.pop(ident,None)
    for n in sorted(entries,key=lambda n: not bool(n.get('markdown'))):
        meta = n.get('markdown')
        if meta:
            validate_note(n)
        if meta and n['title'] == meta['title'] and n['folder'] == meta['folder']:
            preferred = meta['path']
        else:
            folder = (meta['path'].rpartition('/')[0] if meta and n['folder']==meta['folder']
                      else '/'.join(clean_part(p,'Folder') for p in n['folder'].split('/')))
            preferred=folder+'/'+clean_part(n['title'],'Note')+'.md'
        path=allocate(preferred,used,directories,counters)
        ids[n['id']] = path
        plans.append((n,path))
    for ident in ambiguous_ids:
        ids.pop(ident,None)
    retained = set()
    original_paths = indexed_import_paths(originals)
    output=io.BytesIO()
    with ZipFile(output,'w',ZIP_DEFLATED,compresslevel=3) as zipfile:
        for note,path in plans:
            meta = note.get('markdown')
            html = note.get('html','')
            marking = SharingHTML(path, ids)
            marking.feed(html)
            marking.close()
            referenced = {ident for ident, _ in marking.references.values()}
            unchanged = (meta and '<!-- BlackBoxBrain rich note -->' not in meta['original'] and path==meta['path'] and digest(html)==meta['digest'] and
                         all(ids[ident]==originals.get(ident) for ident in referenced))
            if unchanged:
                root, _, source = meta['path'].partition('/')
                # Do not let a saved digest or a dangling/ambiguous HTML link
                # authorize an attachment missing from the original Markdown.
                unchanged = bool(source and render(meta['original'].removeprefix('\ufeff'), source,
                                                   original_paths.get(root.casefold(),{})) == html)
            if unchanged:
                # Preserve raw formatting, front matter and wiki links for unchanged imports.
                text = meta['original'].encode('utf-8')
                retained.update(referenced)
            else:
                changed={**note,'html':''.join(marking.out)}
                text=export_note(changed,'md')[0].decode('utf-8')
                for token,(ident,relative) in marking.references.items():
                    if token in text:
                        text=text.replace(token,relative)
                        retained.add(ident)
                text=text.encode('utf-8')
            zipfile.writestr(path,text)
        for asset in assets:
            if include_all or asset['id'] in retained:
                zipfile.writestr(asset_paths[asset['id']],binary(asset['data']))
        if captures:
            prefix='Note attachments'
            while any(p.startswith(prefix.casefold()+'/') for p in used): prefix+='_'
            for i,(note,path) in enumerate(plans,1):
                for j,a in enumerate(note.get('attachments',[]),1):
                    ext='png' if a['mime']=='image/png' else 'html.txt'
                    zipfile.writestr(f"{prefix}/{i}-{bounded(clean_part(note['title'],'Note'),150,230)}/{j}.{ext}",base64.b64decode(a['data'],validate=True))
    return output.getvalue()
