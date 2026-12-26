"""Encrypted PDF originals and page text, stored outside editor snapshots."""
import base64
import hashlib
import re
from .errors import ServiceError

RECORD = 'pdf_library'
MAX_BYTES = 20 * 1024 * 1024
MAX_LIBRARY_BYTES = 30 * 1024 * 1024
MAX_TEXT = 500_000
MAX_PAGES = 300
MAX_DOCS = 100
ID = re.compile(r'[a-f0-9]{64}\Z')

def is_pdf(content):
    return b'%PDF-' in content[:1024]

def file_name(name):
    name = re.sub(r'[\x00-\x1f\x7f<>:"/\\|?*]+', '_', name).strip(' .')[:180]
    if not name or not name.lower().endswith('.pdf'):
        name = (name or 'Document') + '.pdf'
    return name

def metadata(document):
    return {key:document[key] for key in ('id','name','partial','total_pages')}

def decode(payload):
    if not isinstance(payload,str) or len(payload) > (MAX_BYTES+2)//3*4:
        raise ServiceError('Invalid saved PDF data.',400)
    try: raw = base64.b64decode(payload,validate=True)
    except ValueError: raise ServiceError('Invalid saved PDF encoding.',400)
    if not raw or len(raw)>MAX_BYTES or not is_pdf(raw):
        raise ServiceError('Invalid saved PDF file.',400)
    return raw

def validate(record):
    if record == {}:
        return
    if not isinstance(record,dict) or set(record)-{'documents','trash'} or not isinstance(record.get('documents'),list) or not isinstance(record.get('trash',[]),list):
        raise ServiceError('Invalid PDF library.',400)
    trash=record.get('trash',[])
    if len(record['documents'])+len(trash)>MAX_DOCS:raise ServiceError('PDF library is full, including Trash.',413)
    for row in trash:
        if not isinstance(row,dict) or set(row)!={'document','deletedAt'} or type(row['deletedAt']) is not int or not 0<=row['deletedAt']<=8640000000000000:
            raise ServiceError('Invalid archived PDF.',400)
    total=0
    seen=set()
    for doc in [*record['documents'],*(row['document'] for row in trash)]:
        if not isinstance(doc,dict) or set(doc)!={'id','name','partial','total_pages','pages','data'}:
            raise ServiceError('Invalid saved PDF.',400)
        ident=doc['id']
        if (not isinstance(ident,str) or not ID.fullmatch(ident) or ident in seen or
            not isinstance(doc['name'],str) or file_name(doc['name'])!=doc['name'] or
            type(doc['partial']) is not bool or type(doc['total_pages']) is not int or
            not 1<=doc['total_pages']<=100000 or not isinstance(doc['pages'],list) or
            not 1<=len(doc['pages'])<=MAX_PAGES):
            raise ServiceError('Invalid saved PDF metadata.',400)
        raw=decode(doc['data'])
        if hashlib.sha256(raw).hexdigest()!=ident:
            raise ServiceError('Saved PDF integrity check failed.',400)
        total+=len(raw);seen.add(ident)
        if total>MAX_LIBRARY_BYTES:raise ServiceError('PDF library exceeds its storage limit.',413)
        last=count=0
        for page in doc['pages']:
            if (not isinstance(page,dict) or set(page)!={'page','text'} or type(page['page']) is not int or
                not last<page['page']<=doc['total_pages'] or not isinstance(page['text'],str) or not page['text'].strip()):
                raise ServiceError('Invalid saved PDF page.',400)
            last=page['page'];count+=len(page['text'])
        if count>MAX_TEXT:raise ServiceError('Saved PDF text exceeds its limit.',413)

def capture(content,name,pages,total,partial):
    if len(content)>MAX_BYTES or not is_pdf(content):
        raise ServiceError('Only supported PDF files can be saved to Search.',400)
    clean=[]; remaining=MAX_TEXT; scanned=set()
    for item in sorted(pages,key=lambda p:p['page']):
        number=item['page'];text=item.get('text','')
        if type(number) is not int or not 1<=number<=100000 or number in scanned or not isinstance(text,str) or not text.strip():
            continue
        if not remaining or len(clean)>=MAX_PAGES:
            partial=True
            break
        scanned.add(number)
        if len(text)>remaining:partial=True;text=text[:remaining]
        clean.append({'page':number,'text':text});remaining-=len(text)
    if not clean:
        raise ServiceError('This PDF has no indexed text. Finish extraction before saving it.',409)
    return {'id':hashlib.sha256(content).hexdigest(),'name':file_name(name),
            'partial':bool(partial),'total_pages':max(total or 0,clean[-1]['page']),'pages':clean,
            'data':base64.b64encode(content).decode('ascii')}

def add(record, document):
    # Re-saving the same original explicitly restores and merges its existing page index.
    if any(row['document']['id']==document['id'] for row in record.get('trash',[])):
        record=change_trash(record,document['id'],'restore')
    docs=list(record.get('documents',[]))
    for index,existing in enumerate(docs):
        if existing['id']!=document['id']:continue
        # A partial rerun must not erase text previously captured for the same PDF.
        pages={page['page']:page for page in document['pages']}
        pages.update({page['page']:page for page in existing['pages'] if page['page'] not in pages or (document['partial'] and len(page['text'])>len(pages[page['page']]['text']))})
        merged=sorted(pages.values(),key=lambda page:page['page'])
        prefer=existing if document['partial'] and not existing['partial'] else document
        docs[index]={**prefer,'pages':merged,'partial':existing['partial'] and document['partial']}
        result={**record,'documents':docs}
        try:validate(result)
        except ServiceError:
            docs[index]=prefer
            validate(result)
        return result
    result={**record,'documents':[*docs,document]}
    validate(result)
    return result

def change_trash(record, identifier, action, deleted_at=None):
    if action not in ('archive','restore','purge'):raise ValueError('Unknown PDF Trash action.')
    trash=record.get('trash',[])
    docs=record.get('documents',[])
    if action=='archive':
        document=get(record,identifier)
        revised={'documents':[item for item in docs if item['id']!=identifier],
                 'trash':[*trash,{'document':document,'deletedAt':deleted_at}]}
    else:
        row=next((item for item in trash if item['document']['id']==identifier),None)
        if row is None:raise ServiceError('Archived PDF not found.',404)
        revised={'documents':[*docs,row['document']] if action=='restore' else docs,
                 'trash':[item for item in trash if item is not row]}
    validate(revised)
    return revised


def find(record,query,match_case=False):
    docs=record.get('documents',[])
    if not query.strip():
        return [{**metadata(doc),'page':doc['pages'][0]['page'],'excerpt':''} for doc in reversed(docs)]
    pattern=re.compile(re.escape(query.strip()),0 if match_case else re.IGNORECASE)
    hits=[]
    for doc in reversed(docs):
        for page in doc['pages']:
            match=pattern.search(page['text'])
            if match:
                excerpt=page['text'][max(0,match.start()-55):match.end()+95].strip()
                hits.append({**metadata(doc),'page':page['page'],'excerpt':excerpt})
                if len(hits)>=30:return hits
    return hits

def get(record,identifier):
    doc=next((doc for doc in record.get('documents',[]) if doc['id']==identifier),None)
    if doc is None:raise ServiceError('Saved PDF not found.',404)
    return doc
