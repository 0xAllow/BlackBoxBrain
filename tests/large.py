"""Optional high-memory regression for the previous 64 MiB ceiling."""
from pathlib import Path
import tempfile
import hashlib
import secrets
from contextlib import closing
import pymupdf
from backend import backup, pdf_library
from backend.store import Store
from .test_local import workspace, PASSWORD, BACKUP, encoded

def run():
    with tempfile.TemporaryDirectory() as tmp, closing(Store(Path(tmp))) as store:
        key=store.setup(PASSWORD)
        data=workspace('Large test')
        data['notes'][0]['html']='a'*(28*1024**2)
        store.write('workspace',key,data)
        del data
        library={}
        for i in range(2):
            with pymupdf.open() as doc:
                doc.new_page().insert_text((60,60),'Large sample')
                doc.embfile_add('data.bin',secrets.token_bytes(14*1024**2))
                content=doc.tobytes()
            library=pdf_library.add(library,pdf_library.capture(content,str(i)+'.pdf',[{'page':1,'text':'Large sample'}],1,False))
        store.write('pdf_library',key,library)
        ids=[doc['id'] for doc in library['documents']]
        del library,content
        archive=backup.export(store,key,BACKUP,{})
        size=len(archive)
        assert 64*1024**2<size<backup.MAX
        store.write('workspace',key,workspace('Reset'))
        store.write('pdf_library',key,{})
        restored=backup.read_verified(**encoded(archive))
        del archive
        backup.replace(store,key,restored,backup.revisions(store))
        del restored
        assert store.read('workspace',key)[1]['notes'][0]['html']=='a'*(28*1024**2)
        docs=store.read('pdf_library',key)[1]['documents']
        assert [hashlib.sha256(pdf_library.decode(d['data'])).hexdigest() for d in docs]==ids
        print('Large restore OK:',size,'bytes, both document hashes match')

if __name__=='__main__':run()
