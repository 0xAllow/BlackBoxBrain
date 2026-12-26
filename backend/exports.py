"""Read-only exports from a saved workspace. No remote resources or model calls."""
import base64
from datetime import datetime,timezone
from html import escape
from html.parser import HTMLParser
import json
import math
import re
import pymupdf
from .errors import ServiceError

PALETTES={'violet':('#332d42','#8870be','#f0e9ff'),'blue':('#243a49','#62a8cc','#e6f5ff'),'green':('#254039','#69bb9e','#e4fff3'),'yellow':('#4a402a','#cfb364','#fff3ce'),'pink':('#482f3d','#c77fa8','#ffebf5')}
HEX=re.compile(r'^#[0-9a-fA-F]{6}$')
def color(value,fallback):return value if isinstance(value,str) and HEX.fullmatch(value) else fallback

def node_style(n):
    p=PALETTES.get(n.get('color'),PALETTES['violet']);style=n.get('style',{})
    return {'fill':color(style.get('fill'),p[0]),'border':color(style.get('border'),p[1]),'text':color(style.get('text'),p[2]),'border_width':style.get('border_width',1),'font_size':style.get('font_size',13),'bold':style.get('bold',False),'italic':style.get('italic',False)}

def wrap(text,width,size):
    font=pymupdf.Font('helv');lines=[]
    for paragraph in text.split('\n'):
        line=''
        for token in re.findall(r'\S+|\s+',paragraph):
            if line and font.text_length(line+token,fontsize=size)>width:lines.append(line);line=''
            for char in token:
                if line and font.text_length(line+char,fontsize=size)>width:lines.append(line);line=''
                line+=char
        lines.append(line)
    return lines

def svg(workspace,theme='dark'):
    nodes=workspace['ideaMap']['nodes'];edges=workspace['ideaMap']['edges'];by_id={n['id']:n for n in nodes}
    x=min([n['x'] for n in nodes] or [0])-30;y=min([n['y'] for n in nodes] or [0])-30
    width=max([n['x']+n['w'] for n in nodes] or [640])-x+30;height=max([n['y']+n['h'] for n in nodes] or [480])-y+30
    if any(n['w']<=0 or n['h']<=0 for n in nodes):raise ServiceError('Map cards must have positive dimensions.',400)
    if width>100000 or height>100000:raise ServiceError('Map dimensions exceed the export limit.',400)
    background='#faf9fc' if theme=='light' else '#19191b';edge_color='#9b8cb1' if theme=='light' else '#9f91b8'
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="{x} {y} {width} {height}"><title>BlackBoxBrain Idea Map</title><rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{background}"/>']
    for e in edges:
        a=by_id.get(e['from']);b=by_id.get(e['to'])
        if not a or not b:continue
        ax=a['x']+a['w']/2;ay=a['y']+a['h']/2;bx=b['x']+b['w']/2;by=b['y']+b['h']/2;dx=bx-ax;sign=1 if dx>=0 else -1
        x1=ax+sign*min(a['w']/2,abs(dx)*.42);x2=bx-sign*min(b['w']/2,abs(dx)*.42);mid=(x1+x2)/2
        out.append(f'<path d="M{x1} {ay} C{mid} {ay},{mid} {by},{x2} {by}" fill="none" stroke="{edge_color}" stroke-width="2"/><path d="M{x2-sign*8} {by-4} L{x2} {by} L{x2-sign*8} {by+4}" fill="none" stroke="{edge_color}" stroke-width="1.5"/>')
    for i,n in enumerate(nodes):
        s=node_style(n);nx,ny,w,h=[n[k] for k in ['x','y','w','h']];kind=n['type'];fill='none' if kind=='text' and not n.get('style',{}).get('fill') else s['fill'];border='none' if kind=='text' and not n.get('style',{}).get('border') else s['border']
        if kind=='text' and not n.get('style',{}).get('text'):s['text']='#292832' if theme=='light' else '#e6e5e7'
        out.append(f'<g transform="translate({nx} {ny})'+(f' rotate(-1 {w/2} {h/2})' if kind=='sticky' else '')+'">')
        shape=f'<ellipse cx="{w/2}" cy="{h/2}" rx="{w/2}" ry="{h/2}"' if kind=='ellipse' else f'<rect width="{w}" height="{h}" rx="{3 if kind=="sticky" else 10}"'
        out.append(shape+f' fill="{fill}" stroke="{border}" stroke-width="{s["border_width"]}"/>')
        clip=f'<ellipse cx="{w/2}" cy="{h/2}" rx="{max(1,w/2-1)}" ry="{max(1,h/2-1)}"/>' if kind=='ellipse' else f'<rect x="1" y="1" width="{max(1,w-2)}" height="{max(1,h-2)}"/>'
        out.append(f'<defs><clipPath id="node{i}">{clip}</clipPath></defs><g clip-path="url(#node{i})">')
        if kind=='image':
            if re.fullmatch(r'data:image/(?:png|jpeg|gif|webp);base64,[A-Za-z0-9+/=\s]+',n['body']):out.append(f'<image width="{w}" height="{h}" preserveAspectRatio="xMidYMid slice" xlink:href="{escape(n["body"],quote=True)}"/>')
        else:
            pad=30 if kind=='ellipse' else 16;anchor='middle' if kind=='ellipse' else 'start';tx=w/2 if kind=='ellipse' else pad;size=s['font_size'];lines=wrap(n['body'],max(10,w-pad*2),size)
            titlelines=wrap(n['title'].upper(),max(10,w-pad*2),10) if n['title'] else []
            ty=max(25,(h-(len(lines)*size*1.45+len(titlelines)*14))/2+10) if kind=='ellipse' else 25
            for line in titlelines:out.append(f'<text x="{tx}" y="{ty}" text-anchor="{anchor}" font-family="sans-serif" font-size="10" font-weight="bold" fill="{s["text"]}" opacity=".7">{escape(line)}</text>');ty+=14
            if titlelines:ty+=8
            for line in lines:out.append(f'<text x="{tx}" y="{ty}" text-anchor="{anchor}" font-family="sans-serif" font-size="{size}" font-weight="{"bold" if s["bold"] else "normal"}" font-style="{"italic" if s["italic"] else "normal"}" fill="{s["text"]}" xml:space="preserve">{escape(line)}</text>');ty+=size*1.45
        out.append('</g></g>')
    return ''.join(out)+'</svg>'

class Markdown(HTMLParser):
    def __init__(self):super().__init__();self.out=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs);self.out.append({'p':'\n\n','div':'\n','br':'\n','h1':'\n# ','h2':'\n## ','h3':'\n### ','h4':'\n#### ','li':'\n- ','strong':'**','b':'**','em':'*','i':'*','blockquote':'\n> ','pre':'\n```\n','code':'`'}.get(tag,''))
        if tag in {'span','font'}:
            value=attrs.get('color') or next((v.split(':',1)[1].strip() for v in attrs.get('style','').split(';') if v.strip().startswith('color:')),None)
            self.out.append(f'<span style="color:{escape(value)}">' if value else '<span>')
        if tag=='a':self.out.append('[')
        if tag=='img':self.out.append('![Image]('+attrs.get('src','')+')')
        if tag=='a':self.href=attrs.get('href','')
    def handle_endtag(self,tag):self.out.append({'p':'\n\n','strong':'**','b':'**','em':'*','i':'*','pre':'\n```\n','code':'`','span':'</span>','font':'</span>'}.get(tag,']('+getattr(self,'href','')+')' if tag=='a' else ''))
    def handle_data(self,data):self.out.append(data)

def export(workspace,format,theme='dark',*,title=None):
    if format=='json':return json.dumps({**({'title':title} if title is not None else {}),'schema':'blackboxbrain.idea-map','version':1,'exported_at':datetime.now(timezone.utc).isoformat(),'workspace':workspace},ensure_ascii=False,indent=2).encode(),'application/json'
    if format=='md':
        text=['# Idea Map\n']
        for n in workspace['ideaMap']['nodes']:
            text.extend(['\n## '+(n['title'] or n['id'])+'\n',f'<!-- id: {n["id"]}; position: {n["x"]}, {n["y"]} -->\n',n['body'] if n['type']!='image' else '![Image]('+n['body']+')','\n'])
        for e in workspace['ideaMap']['edges']:text.append(f'\n- [[{e["from"]}]] → [[{e["to"]}]]')
        for n in workspace['notes']:
            if n['kind']=='note':
                parser=Markdown();parser.feed(n.get('html',''));text.extend(['\n\n# '+n['title']+'\n',''.join(parser.out)])
        return ''.join(text).encode(),'text/markdown'
    if format not in {'svg','png','pdf'}:raise ServiceError('Unsupported export format.',400)
    image=svg(workspace,theme).encode()
    if format=='svg':return image,'image/svg+xml'
    with pymupdf.open(stream=image,filetype='svg') as document:
        if format=='pdf':return document.convert_to_pdf(),'application/pdf'
        page=document[0];scale=min(2,16384/max(page.rect.width,page.rect.height),math.sqrt(24_000_000/max(1,page.rect.width*page.rect.height)))
        return page.get_pixmap(matrix=pymupdf.Matrix(scale,scale),alpha=False).tobytes('png'),'image/png'
