"""Current-note exports with an inert HTML allowlist and embedded local images only."""
import io
import json
import re
from html import escape
from html.parser import HTMLParser
from .errors import ServiceError
TAGS={'p','br','div','span','strong','b','em','i','u','s','ul','ol','li','blockquote','h1','h2','h3','h4','pre','code','a','img','font','table','thead','tbody','tr','td','th','hr','h5','h6','mark','sub','sup','caption','tfoot','del','kbd'}
VOID={'br','img','hr'}
class SafeHTML(HTMLParser):
    def __init__(self):super().__init__();self.out=[];self.blocked=0
    def handle_starttag(self,tag,attributes):
        if tag in {'script','style','iframe','object'}:self.blocked+=1;return
        if self.blocked or tag not in TAGS:return
        attrs=[]
        for name,value in attributes:
            if value is None:continue
            if (tag,name) in {('ol','start'),('li','value')} and re.fullmatch(r'-?[0-9]{1,8}',value):attrs.append((name,value))
            elif name=='style':
                allowed={'color','background-color','font-size','font-weight','font-style','text-decoration','text-align','margin-left','margin-bottom','line-height','width','height','max-width'};styles=[]
                for part in value.split(';'):
                    key,_,val=part.partition(':');key=key.strip();val=val.strip()
                    if key in allowed and re.fullmatch(r'[#a-zA-Z0-9.,()%\s-]{1,100}',val) and not re.search(r'url|expression',val,re.I):styles.append(key+':'+val)
                attrs.append(('style',';'.join(styles)))
            elif tag=='a' and name=='href' and re.match(r'^https?://',value,re.I):attrs.extend([('href',value),('rel','noopener noreferrer')])
            elif tag=='img' and name=='src' and re.fullmatch(r'data:image/(?:png|jpeg|gif|webp);base64,[A-Za-z0-9+/=\s]+',value):attrs.append((name,value))
            elif tag=='img' and name in {'width','height'} and value.isdigit() and 1<=int(value)<=10000:attrs.append((name,value))
            elif name=='data-bbb-color' and value=='default':attrs.append((name,value))
            elif name=='data-token' and value in {'keyword','string','number','comment'}:attrs.append((name,value))
            elif tag=='font' and name=='color' and re.fullmatch(r'#[0-9a-fA-F]{6}',value):attrs.append((name,value))
            elif name=='data-language' and re.fullmatch(r'[a-z0-9+-]{1,30}',value):attrs.append((name,value))
        if tag=='img' and not any(k=='src' for k,v in attrs):return
        self.out.append('<'+tag+''.join(' '+k+'="'+escape(v,quote=True)+'"' for k,v in attrs)+'>')
    def handle_endtag(self,tag):
        if tag in {'script','style','iframe','object'}:self.blocked=max(0,self.blocked-1);return
        if not self.blocked and tag in TAGS and tag not in VOID:self.out.append('</'+tag+'>')
    def handle_data(self,data):
        if not self.blocked:self.out.append(escape(data))
def sanitize(html):
    parser=SafeHTML();parser.feed(html);return ''.join(parser.out)

class Text(HTMLParser):
    def __init__(self,markdown=False):super().__init__();self.out=[];self.md=markdown;self.pre=None;self.language='';self.link='';self.lists=[];self.columns=0
    def handle_starttag(self,tag,attributes):
        attrs=dict(attributes)
        if tag=='pre':self.pre=[];self.language=attrs.get('data-language','');return
        if self.pre is not None:
            if tag=='code':self.language=attrs.get('data-language',self.language)
            if tag=='br':self.pre.append('\n')
            return
        if tag in ('h4','h5','h6'):
            self.out.append('\n'+('#'*int(tag[1])+' ' if self.md else ''))
            return
        if tag in ('ol','ul'):
            self.lists.append(int(attrs.get('start','1')) if tag=='ol' else None);return
        if tag=='li' and self.lists:
            index=self.lists[-1]
            if index is not None:
                index=int(attrs.get('value',index));self.lists[-1]=index+1
            self.out.append('\n'+'  '*(len(self.lists)-1)+(str(index)+'. ' if index is not None else '- '));return
        if tag=='tr':self.out.append('\n');self.columns=0
        if tag in ('th','td'):
            if self.columns:self.out.append('\t')
            self.columns+=1
        self.out.append({'p':'\n\n','div':'\n','br':'\n','h1':'\n# ' if self.md else '\n','h2':'\n## ' if self.md else '\n','h3':'\n### ' if self.md else '\n','li':'\n- ','blockquote':'\n> ' if self.md else '\n','strong':'**' if self.md else '','b':'**' if self.md else '','em':'*' if self.md else '','i':'*' if self.md else '','code':'`' if self.md else ''}.get(tag,''))
        if self.md and tag=='a':self.out.append('[');self.link=attrs.get('href','')
        if self.md and tag=='img':self.out.append('<img '+ ' '.join(k+'="'+escape(v,quote=True)+'"' for k,v in attributes)+'>')
    def handle_endtag(self,tag):
        if tag=='pre' and self.pre is not None:
            code=''.join(self.pre);fence='`'*max(3,max([len(m[0])+1 for m in re.finditer(r'`+',code)] or [3]));self.out.append('\n\n'+(fence+self.language+'\n'+code+'\n'+fence if self.md else code)+'\n\n');self.pre=None;return
        if self.pre is not None:return
        if tag in ('ol','ul') and self.lists:self.lists.pop()
        if self.md:self.out.append({'strong':'**','b':'**','em':'*','i':'*','code':'`','a':']('+self.link+')'}.get(tag,''))
        if tag in {'p','h1','h2','h3','h4','h5','h6'}:self.out.append('\n\n')
    def handle_data(self,data):(self.pre if self.pre is not None else self.out).append(data)

def export(note,format):
    if format=='json':return json.dumps({'schema':'blackboxbrain.note','version':1,'note':{'kind':'note','title':note['title'],'html':note.get('html','')}},ensure_ascii=False,indent=2).encode(),'application/json'
    html=sanitize(note.get('html',''));title=escape(note['title'])
    if format in {'txt','md'}:
        parser=Text(format=='md');parser.feed(html);text=''.join(parser.out).strip('\n')
        if format=='md':text='# '+note['title']+'\n\n'+('<!-- BlackBoxBrain rich note -->\n'+html if re.search(r'<(?:table|img)\b|style="[^"]*(?:color|text-align|margin|line-height)',html) else text)
        return text.encode(),'text/markdown' if format=='md' else 'text/plain'
    document='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src &#39;none&#39;; img-src data:; style-src &#39;unsafe-inline&#39;"><title>'+title+'</title><style>body{font-family:sans-serif;line-height:1.6;max-width:850px;margin:32px auto;padding:20px}img{max-width:100%;height:auto}[data-bbb-color=default]{color:#222!important}[data-token=keyword]{color:#7651c8}[data-token=string]{color:#278356}[data-token=number]{color:#986722}[data-token=comment]{color:#777}pre{white-space:pre-wrap;background:#f2f2f2;padding:12px}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:6px}</style></head><body><h1>'+title+'</h1>'+html+'</body></html>'
    if format=='html':return document.encode(),'text/html'
    if format!='pdf':raise ServiceError('Unsupported note export format.',400)
    import base64
    try:
        import pymupdf
        from PIL import Image
    except ImportError as exc:
        raise ServiceError("PDF export requires PyMuPDF and Pillow in the application Python environment. Other formats remain available.",503) from exc
    pixels=0
    for encoded in re.findall(r'<img[^>]*src="data:image/[^;]+;base64,([^"]+)"',html):
        try:
            with Image.open(io.BytesIO(base64.b64decode(encoded))) as image:
                count=image.width*image.height
                if count>30_000_000:raise ServiceError('An image exceeds the PDF export pixel budget.',400)
                pixels+=count
        except ServiceError:raise
        except Exception:raise ServiceError('An embedded image cannot be decoded for PDF export.',422)
    if pixels>60_000_000:raise ServiceError('Embedded images exceed the total PDF export pixel budget.',400)
    story=pymupdf.Story(html=document)
    def rectfn(number,filled):
        if number>200:raise ServiceError('Note exceeds the 200-page export budget.',400)
        page=pymupdf.paper_rect('a4');return page,page+(40,40,-40,-40),None
    with story.write_with_links(rectfn) as pdf:return pdf.tobytes(deflate=True),'application/pdf'
