"""Offline suite. Never opens an installed workspace or uses provider credentials."""
import base64
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import pymupdf
from fastapi.testclient import TestClient
from backend import backup
from backend.app import create_app
from backend.config import Config
from backend.passwords import derive
from backend.store import Store
from backend.vault_identity import LinuxVaultIdentity, WindowsVaultIdentity

PASSWORD='Local sample phrase 123'
BACKUP='Portable sample phrase 456'
NEW='Different sample passphrase!'
ORIGIN='http://127.0.0.1:4176'


def workspace(title):
    note=dict(id='local',kind='note',title=title,html='<p>ș 📚 漢字</p>',favorite=False,folder='A')
    canvas=dict(id='canvas',kind='canvas',title='Map',favorite=False,folder='A')
    card=dict(id='c1',type='card',title='Idea',body='Link',x=0,y=0,w=100,h=100,color='violet',noteLinkId='local')
    return dict(notes=[note,canvas],folders=['A'],ideaMap=dict(nodes=[card],edges=[],zoom=1,panX=0,panY=0),
                workspaceTrash=[dict(kind='note',entry={**note,'id':'old'},deletedAt=123)])

def pdf(text=True):
    with pymupdf.open() as doc:
        page=doc.new_page()
        if text:page.insert_text((50,50),'Searchable local document')
        doc.new_page()
        return doc.tobytes()

def encoded(raw):return dict(file=base64.b64encode(raw).decode(),password=BACKUP)


class Local(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        self.time=100
        self.open('original')

    def open(self,name):
        root=self.base/name
        root.mkdir(exist_ok=True)
        if os.name=='nt':
            # Use a unique test registry subtree, never the application's production anchor.
            import winreg
            key='Software\\BlackBoxBrainTest_'+self.base.name+'_'+name
            identity=WindowsVaultIdentity(root,_registry_base=key)
            def cleanup():
                for path in [identity._registry_path,key]:
                    try:winreg.DeleteKey(winreg.HKEY_CURRENT_USER,path)
                    except FileNotFoundError:pass
            self.addCleanup(cleanup)
        else:
            identity=LinuxVaultIdentity(root,state_dir=self.base/'state')
        self.identity=identity
        app=create_app(Config(data_dir=root/'data'),vault_identity=identity,clock=lambda:self.time)
        self.client=self.enterContext(TestClient(app,base_url=ORIGIN,client=('127.0.0.1',44444)))
        self.store=app.state.store

    def request(self,path,body=None,expect=200,method=None,**kw):
        response=self.client.request(method or ('POST' if body is not None else 'GET'),'/api/'+path,json=body,**kw)
        self.assertEqual(response.status_code,expect,(path,response.text[:250] if response.status_code!=expect else ''))
        return response

    def prepare(self,label='Source secret',password=PASSWORD):
        data=self.request('auth/setup',dict(password=password,enable_recovery=True)).json()
        self.client.headers['Authorization']='Bearer '+data['token']
        self.save(label,0)
        return data

    def save(self,label,rev,expect=200):
        return self.request('workspace',dict(revision=rev,data=workspace(label)),expect,method='PUT')

    def export(self):
        return self.request('backup/export',dict(password=BACKUP,preferences={'theme':'dark','navigation':True})).content

    def inspect(self,raw):
        return dict(confirm=True,token=self.request('backup/inspect',encoded(raw)).json()['token'])

    def test_password_change_and_reset_preserve_draft_access(self):
        self.prepare()
        def draft():
            return self.request('workspace/draft-key').json()
        first=draft()
        changed=self.request('auth/change-password',dict(current_password=PASSWORD,new_password=NEW)).json()
        self.client.headers['Authorization']='Bearer '+changed['token']
        second=draft()
        self.assertNotEqual(first['key'],second['key'])
        self.assertIn(first['key'],second['previous'])
        reset=self.request('auth/recover',dict(code=changed['recovery_code'],new_password=PASSWORD)).json()
        self.client.headers['Authorization']='Bearer '+reset['token']
        third=draft()
        self.assertEqual(set(third['previous']),{first['key'],second['key']})

    def test_library_roundtrip_after_edits(self):
        from backend.markdown_library import ingest, archive, render
        from io import BytesIO
        from zipfile import ZipFile
        def cycle(body):
            entry=dict(id='a',kind='note',title='Example',folder='Notes',html=body)
            for _ in range(3):
                with ZipFile(BytesIO(archive(dict(notes=[entry])))) as z:
                    files=[dict(path=k,data=base64.b64encode(z.read(k)).decode()) for k in z.namelist()]
                entry=ingest(dict(name='Saved',files=files),dict(folders=[]))[0][0]
                self.assertEqual(entry['html'],body)
                body+='<p>edit</p>'
                entry['html']=body
        cycle('<p>First</p><p>Second</p>')
        cycle('<pre data-language="md"><code>start\n```\n~~~\n  end</code></pre>')
        cycle('<p><a href="https://example.org/a_(b)?x=1&amp;y=2" rel="noopener noreferrer">Read</a></p>')
        png='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
        img='<img src="data:image/png;base64,'+png+'">'
        cycle('<p>'+img+'</p>')
        self.assertEqual(render('# Example\n\n'+img,'Example.md',{}),'<p>'+img+'</p>')
        self.assertEqual(render('~~~~\n~~~\n```\n~~~~','a.md',{}),'<pre><code>~~~\n```</code></pre>')
        self.assertEqual(render('## Intro\n\n# Content','a.md',{}),'<h2>Intro</h2><h1>Content</h1>')
        html=render('[local](other.md) [bad](file:///tmp/x) [user](https://user@example.com) ![pic](https://example.org/x)','a.md',{'other.md':'a'*24})
        self.assertIn('data-bbb-md-link=',html)
        self.assertEqual(html.count('<a '),1)
        self.assertNotIn('<img',html)

    def test_markdown_budget_matches_utf8(self):
        self.prepare()
        data=workspace('Unicode')
        # 16.5 MB as stored, over 30 MiB if escaped to ASCII.
        data['notes'][0]['html']='漢'*5500000
        self.request('workspace',dict(revision=1,data=data),method='PUT')
        payload=dict(revision=2,name='Sample',files=[dict(path='plain.md',data='YQ==')])
        self.assertEqual(len(self.request('markdown-library/import',payload).json()['notes']),1)

    def test_library_virtual_root_and_long_paths(self):
        from io import BytesIO
        from zipfile import ZipFile
        self.prepare()
        parent='/'.join(['a'*65]*3)+'/'
        names=[parent+'b'*27+'.md',parent+'c'*29+'.md',parent+'d'*28+'.txt']
        self.assertEqual(list(map(len,names)),[228,230,230])
        files=[dict(path=n,data=base64.b64encode(text.encode()).decode()) for n,text in zip(names,
               ['[doc]('+names[1].split('/')[-1]+')','[asset]('+names[2].split('/')[-1]+')','data'])]
        result=self.request('markdown-library/import',dict(revision=1,name='Export',files=files)).json()
        self.assertEqual(len(result['assets']),1)
        self.assertTrue(all('data-bbb-md-link' in n['html'] for n in result['notes']))
        saved=self.request('workspace').json()
        self.assertEqual(saved['data']['markdownAssets'],result['assets'])
        raw=self.request('markdown-library/share',dict(ids=[n['id'] for n in result['notes']],all=False)).content
        with ZipFile(BytesIO(raw)) as z:
            self.assertEqual(len(z.namelist()),3)
            self.assertTrue(all(len(p)<=230 for p in z.namelist()))
        for path in ['../bad.md','x'*228+'.md']:
            self.request('markdown-library/import',dict(revision=saved['revision'],name='Export',
                         files=[dict(path=path,data='YQ==')]),400)

    def test_rich_library_and_portable_names(self):
        from backend.markdown_library import ingest, archive
        from io import BytesIO
        from zipfile import ZipFile
        doc=dict(id='a',kind='note',title='Example',folder='Notes',
                 html='<p style="color:#ff0000">Important</p><pre><code>print(1)</code></pre>')
        with ZipFile(BytesIO(archive(dict(notes=[doc])))) as z:
            raw=z.read('Notes/Example.md')+b'<script>unwanted()</script>'
        files=[dict(path='Example.md',data=base64.b64encode(raw).decode())]
        entries,_,_=ingest(dict(name='Saved',files=files),{'folders':[]})
        self.assertIn(doc['html'],entries[0]['html'])
        with ZipFile(BytesIO(archive(dict(notes=entries)))) as z:
            self.assertNotIn(b'unwanted',z.read('Saved/Example.md'))
        folder='a'*75+'/'+'b'*75+'/'+'c'*72
        docs=[dict(doc,id=str(i),folder=folder) for i in range(12)]
        docs.append(dict(doc,title='📘'*70,folder='📗'*70))
        with ZipFile(BytesIO(archive(dict(notes=docs)))) as z:
            names=z.namelist()
            self.assertEqual(len(set(names)),len(docs))
            self.assertTrue(all(n.startswith(folder+'/') for n in names[:2]))
            for name in names:
                self.assertLessEqual(len(name.encode('utf-16-le')),460)
                self.assertTrue(all(len(part.encode())<=255 for part in name.split('/')))

    def test_deep_export_and_heading_boundaries(self):
        from backend.markdown_library import ingest,archive
        from backend.note_exports import export
        from io import BytesIO
        from zipfile import ZipFile
        files=[dict(path='deep/sub/'+name,data=base64.b64encode(text).decode())
               for name,text in [('old.md',b'[file](only.txt)'),('only.txt',b'content')]]
        entries,_,assets=ingest(dict(name='Research',files=files),{'folders':[]})
        entries[0]['title']='Changed'
        with ZipFile(BytesIO(archive(dict(notes=entries,markdownAssets=assets)))) as z:
            self.assertEqual(set(z.namelist()),{'Research/deep/sub/Changed.md','Research/deep/sub/only.txt'})
            self.assertIn(b'(only.txt)',z.read('Research/deep/sub/Changed.md'))
        entry=dict(title='Doc',html='<ol start="3"><li>third</li></ol><h4>A</h4><h5>B</h5><h6>C</h6>')
        self.assertEqual(export(entry,'txt')[0].decode().split(),['3.','third','A','B','C'])
        self.assertEqual([v for v in export(entry,'md')[0].decode().splitlines() if v],
                         ['# Doc','3. third','#### A','##### B','###### C'])

    def test_share_only_current_note_and_keep_code_indent(self):
        self.prepare()
        self.request('markdown-library/import',dict(revision=1,name='PrivateFolder',files=[
            dict(path='OldName.md',data=base64.b64encode(b'Old private text').decode())]))
        workspace=self.request('workspace').json()
        item=workspace['data']['notes'][-1]
        code='    first\n\tsecond\n    third  '
        item.update(title='Public',html='<pre><code>'+code+'</code></pre>',
                    history=[dict(at=1,html='Previous version')],pinned=True,modified=2)
        self.request('workspace',workspace,method='PUT')
        url='notes/'+item['id']+'/export/'
        self.assertEqual(self.request(url+'json').json(),dict(schema='blackboxbrain.note',version=1,
            note=dict(kind='note',title='Public',html=item['html'])))
        self.assertEqual(self.request(url+'txt').text,code)
        self.assertIn(code,self.request(url+'md').text)
        self.assertEqual(self.request('workspace').json()['data']['notes'][-1],item)

    def test_note_upgrade_and_folder_backup(self):
        from io import BytesIO
        from zipfile import ZipFile
        self.request('workspace/draft-key',expect=401)
        self.prepare()
        self.assertEqual(len(base64.b64decode(self.request('workspace/draft-key').json()['key'])),32)
        data=workspace('Shared')
        entry=data['notes'][0]
        entry.update(pinned=True,modified=100,history=[dict(at=99,html='private-history')],
                     html='<ol start="4"><li>Fourth</li></ol><table><tr><td>One</td><td>Two</td></tr></table>',
                     attachments=[dict(mime='text/html',data='SGVsbG8=')])
        data['markdownAssets']=[dict(id='f'*24,path='Research/other.txt',data='QQ==')]
        data['workspaceTrash'].append(dict(kind='folder',deletedAt=22,
            entry=dict(id='folder1',title='Inbox',style={'color':'#ff9900'},notes=[
                dict(id='child',kind='note',title='private-child',folder='Inbox',favorite=False,html='archive')])))
        self.request('workspace',dict(revision=1,data=data),method='PUT')
        self.request('workspace',dict(revision=1,data=data),409,method='PUT')
        self.assertNotIn(b'private-history',self.request('notes/local/export/json').content)
        txt=self.request('notes/local/export/txt').text
        self.assertIn('4. Fourth',txt)
        self.assertIn('One\tTwo',txt)
        for full in [False,True]:
            raw=self.request('markdown-library/share',{'ids':['local'],'all':full}).content
            with ZipFile(BytesIO(raw)) as z:
                self.assertEqual('Research/other.txt' in z.namelist(),full)
                self.assertIn('Note attachments/1-Shared/1.html.txt',z.namelist())
                self.assertNotIn(b'private-',b''.join(z.read(n) for n in z.namelist()))
        self.request('markdown-library/share',{'ids':['child']},400)
        archive=self.export()
        self.save('Replacement',2)
        self.request('backup/restore',self.inspect(archive))
        self.assertEqual(self.request('workspace').json()['data'],data)
        data['workspaceTrash'][-1]['entry']['notes'][0]['id']='local'
        self.request('workspace',dict(revision=self.request('workspace').json()['revision'],data=data),400,method='PUT')

    def test_portable_restore_and_recovery(self):
        self.prepare()
        raw=pdf()
        self.request('pdfs/extract',method='POST',content=pdf(False),expect=422)
        self.request('pdfs/extract',method='POST',content=b'invalid',expect=400)
        result=self.request('pdfs/extract',method='POST',content=raw).json()
        self.assertNotIn('thumbnail',result)
        self.assertTrue(result['partial'])
        self.assertEqual(result['pages'],[{'page':1,'text':'Searchable local document'}])
        metadata=self.request('pdfs/save',method='POST',content=raw,headers={'X-File-Name':'Example.pdf'}).json()
        ident=metadata['id']
        self.assertEqual(ident,hashlib.sha256(raw).hexdigest())
        self.assertEqual(self.request('pdfs?q=searchable').json()['matches'][0]['page'],1)
        rev=self.request('pdfs/'+ident+'/remove',{}).json()['archive_revision']
        self.request(f'pdf-trash/{ident}/restore?archive_revision={rev+1}',{},409)
        self.request(f'pdf-trash/{ident}/restore?archive_revision={rev}',{})
        archive=self.export()
        self.assertNotIn(b'Source secret',archive)
        summary=self.request('backup/verify',encoded(archive)).json()
        self.assertEqual((summary['notes'],summary['maps'],summary['pdfs'],summary['trash_items']),(1,1,1,1))
        self.open('fresh')
        initial=self.prepare('Before recovery',password=NEW)
        self.request('ai/usage/reset',{'confirm':True})
        other=self.request('auth/login',{'password':NEW}).json()
        pending=self.inspect(archive)
        res=self.request('backup/restore',pending).json()
        self.request('backup/restore',pending,400)
        self.request('workspace',headers={'Authorization':'Bearer '+other['token']},expect=401)
        self.assertEqual(self.request('workspace').json()['data'],workspace('Source secret'))
        self.assertEqual(self.request('ai/usage').json()['session']['calls'],0)
        self.assertEqual(self.request('pdfs/'+ident+'/download').content,raw)
        self.assertEqual(self.request('preferences').json()['theme'],'dark')
        self.request('auth/login',{'password':PASSWORD},403)
        reset=self.request('auth/recover',dict(code=initial['recovery_code'],new_password=PASSWORD)).json()
        self.request('workspace',expect=401)
        self.client.headers['Authorization']='Bearer '+reset['token']
        self.request('auth/recover',dict(code=initial['recovery_code'],new_password=NEW),403)
        self.assertIn(res['recovery_id'],self.request('backup/recovery').json()['points'])
        recovery=dict(id=res['recovery_id'],revision=self.request('workspace').json()['revision'],confirm=True)
        self.request('backup/recover',recovery)
        self.assertEqual(self.request('workspace').json()['data'],workspace('Before recovery'))
        self.assertFalse(self.request('pdfs').json()['matches'])
        self.assertEqual(self.store.db.execute('PRAGMA integrity_check').fetchall(),[('ok',)])
        self.assertNotIn(b'Before recovery',self.store.path.read_bytes())

    def test_bad_backups_stale_previews_and_timeout(self):
        self.request('workspace',expect=401)
        self.request('auth/status',headers={'Origin':'https://example.invalid'},expect=403)
        self.prepare()
        data=self.export()
        before=self.request('workspace').json()
        for raw in [data[:-1],data[:42]+bytes([data[42]^1])+data[43:],b'bad']:
            self.request('backup/inspect',encoded(raw),400)
        self.request('backup/verify',{**encoded(data),'password':NEW},400)
        pending=self.inspect(data)
        self.request('preferences',dict(theme='dark',navigation=False),method='PUT')
        self.request('backup/restore',pending,409)
        self.assertEqual(self.request('workspace').json(),before)
        self.save('Out of date',0,409)
        self.assertEqual(self.request('backup/recovery').json()['points'],[])
        self.time+=301
        self.request('workspace',expect=401)

    def test_io_failure_and_atomic_rollback(self):
        self.prepare()
        raw=self.export()
        self.save('Keep me',1)
        before=self.request('workspace').json()
        pending=self.inspect(raw)
        with patch('backend.backup.os.replace',side_effect=OSError('synthetic disk error')):
            self.request('backup/restore',pending,503)
        self.assertEqual(self.request('workspace').json(),before)
        self.assertEqual(self.request('backup/recovery').json()['points'],[])
        key=self.store.unlock(PASSWORD)
        records=backup.read_verified(**encoded(raw))
        current=backup.revisions(self.store)
        with patch.object(self.store,'refresh_identity_seal',side_effect=sqlite3.OperationalError('synthetic abort')):
            with self.assertRaises(sqlite3.OperationalError):
                backup.replace(self.store,key,records,current)
        self.assertEqual(self.request('workspace').json(),before)
        self.assertEqual(backup.revisions(self.store),current)
        point=next((self.store.path.parent/'recovery').glob('*.sqlite3'))
        point.write_bytes(b'bad')
        self.request('backup/recover',dict(id=point.name,revision=before['revision'],confirm=True),400)
        self.assertEqual(self.request('workspace').json(),before)

    def test_scheduled_rotation_and_restore(self):
        path='backup/automatic'
        self.request(path,expect=401)
        self.prepare()
        auto=self.client.app.state.desktop.backups
        self.request(path,dict(hours=1,keep=0,password=BACKUP),400)
        self.request(path,dict(hours=1,keep=2,password=BACKUP,directory='other'),400)
        result=self.request(path,dict(hours=1,keep=2,password=BACKUP))
        self.assertNotIn(BACKUP,result.text)
        self.assertNotIn(BACKUP.encode(),auto.policy.read_bytes())
        key=self.store.login(PASSWORD)
        first=auto.read(key)
        other=auto.root/'manual.backup'
        other.write_bytes(b'untouched')
        self.save('Updated',1)
        auto.due(key)
        self.assertEqual(first,auto.read(key))
        with patch('backend.automatic.time.time',return_value=first['last']+3601):
            auto.due(key)
        second=auto.read(key)
        self.assertEqual(len(second['files']),2)
        with patch('backend.automatic.time.time',return_value=second['last']+3601):
            auto.due(key)
        self.assertEqual(auto.read(key),second)
        self.request(path,dict(action='run'))
        self.assertFalse((auto.root/first['files'][0]).exists())
        self.assertEqual(other.read_bytes(),b'untouched')
        raw=(auto.root/second['files'][-1]).read_bytes()
        self.assertNotIn(b'Updated',raw)
        self.save('Changed again',2)
        self.request('backup/restore',self.inspect(raw))
        self.assertEqual(self.request('workspace').json()['data'],workspace('Updated'))
        self.request(path,dict(action='disable'))
        self.assertFalse(auto.policy.exists())
        self.assertEqual(len(list(auto.root.glob('BBB-*.backup'))),2)

    def test_schedule_password_rotation_and_failure(self):
        self.prepare()
        path='backup/automatic'
        auto=self.client.app.state.desktop.backups
        self.request(path,dict(hours=24,keep=1,password=BACKUP))
        before=auto.policy.read_bytes()
        with patch('backend.automatic.os.replace',side_effect=OSError('disk full')):
            self.request(path,dict(action='run'),507)
        self.assertEqual(auto.policy.read_bytes(),before)
        self.assertEqual(len(list(auto.root.glob('BBB-*.backup'))),1)
        self.assertFalse(list(auto.root.glob('.bbb-*')))
        new=self.request('auth/change-password',dict(current_password=PASSWORD,new_password=NEW)).json()
        self.client.headers['Authorization']='Bearer '+new['token']
        self.assertTrue(self.request(path).json()['enabled'])
        self.request(path,dict(action='run'))
        self.assertTrue(auto.read(self.store.login(NEW))['files'])
        auto.policy.write_bytes(b'corrupt')
        self.request(path,expect=409)
        self.request(path,dict(action='disable'))
        self.request('auth/lock',{})
        self.request(path,dict(action='run'),401)

    def test_desktop_auth_and_shutdown(self):
        path='desktop/quit'
        self.request(path,{},401)
        self.prepare()
        self.request(path,{},409)
        desktop=self.client.app.state.desktop
        stopped=[]
        desktop.stop=lambda:stopped.append(True)
        self.request(path,{},403,headers={'Origin':'https://example.org'})
        second=self.request('auth/login',dict(password=PASSWORD)).json()
        self.request(path,{},409)
        self.request('auth/lock',{},headers={'Authorization':'Bearer '+second['token']})
        self.assertFalse(stopped)
        self.assertFalse(self.request('auth/status').json()['stopping'])
        self.assertTrue(self.request(path,{}).json()['stopping'])
        self.assertTrue(self.request('auth/status').json()['stopping'])
        self.request('auth/login',dict(password=PASSWORD),409)
        import time
        time.sleep(.45)
        self.assertEqual(stopped,[True])

    def test_password_change_restart_and_foreign_vault(self):
        session=self.prepare()
        new=self.request('auth/change-password',dict(current_password=PASSWORD,new_password=NEW)).json()
        self.assertNotEqual(session['recovery_code'],new['recovery_code'])
        self.request('workspace',expect=401)
        self.request('auth/login',dict(password=PASSWORD),403)
        self.request('auth/login',dict(password=NEW))
        self.store.close()
        with self.subTest('reopen'):
            original=Store(self.store.path.parent,identity=self.identity)
            try:self.assertEqual(original.read('workspace',original.login(NEW))[1],workspace('Source secret'))
            finally:original.close()
        other=Store(self.base/'other')
        other.setup(NEW)
        other.close()
        shutil.copyfile(other.path,self.store.path)
        foreign=Store(self.store.path.parent,identity=self.identity)
        self.assertEqual(foreign.identity_status(),'mismatch')
        self.assertIsNone(foreign.db)

    def test_capacity_limit(self):
        self.prepare()
        used=self.store.db.execute('SELECT sum(length(payload)-28) FROM encrypted_records').fetchone()[0]
        with patch.object(backup,'MAX',used+backup.RESERVE):
            self.save('Source secret',1)
            self.save('Source secret!',2,413)
        self.assertEqual(self.request('workspace').json()['revision'],2)

    def test_preexisting_v2_format(self):
        # Generated independently with libsodium Argon2id and the original v2 layout.
        self.prepare()
        payload=dict(file=Path(__file__).with_name('portable-v2.b64').read_text().strip(),
                     password='Fixture-only password')
        self.assertEqual(self.request('backup/verify',payload).json()['notes'],1)
        token=self.request('backup/inspect',payload).json()['token']
        self.request('backup/restore',dict(token=token,confirm=True))
        restored=self.request('workspace').json()['data']
        self.assertEqual(restored['notes'][0]['html'],'<p>preserved</p>')
        self.assertEqual(self.request('backup/verify',encoded(self.export())).json()['notes'],1)

    def test_local_boundary(self):
        for headers in [{'Host':'example.invalid'}, {'Host':'localhost:bad'},
                        {'Origin':'null'}, {'Sec-Fetch-Site':'cross-site'}]:
            self.request('auth/status',headers=headers,expect=403)
        self.request('workspace',expect=401)
        self.prepare()
        self.request('preferences',dict(theme=[],navigation=True),method='PUT',expect=400)
        for path in ['/data/blackboxbrain.sqlite3','/startup.py','/backend/requirements.txt']:
            self.assertEqual(self.client.get(path).status_code,404)
        response=self.client.get('/')
        self.assertIn("frame-ancestors 'none'",response.headers['content-security-policy'])
        self.assertEqual(response.headers['cache-control'],'no-store')

    def test_submap_export_isolated(self):
        self.prepare()
        data=workspace('Private note')
        for ident,width in [('small',220),('other',500)]:
            card=dict(data['ideaMap']['nodes'][0],title=ident,body='Card text',w=width)
            canvas=dict(data['ideaMap'],nodes=[card])
            data['notes'].append(dict(id=ident,kind='canvas',mapParent='canvas',mapCanvas=canvas,
                                      title=ident,folder='A',favorite=False))
        self.request('workspace',dict(revision=1,data=data),method='PUT')
        def fetch(fmt,ident='small',status=200):
            return self.request('idea-map/export/'+fmt+'?submap='+ident,expect=status)
        result=fetch('json').json()
        self.assertEqual(result['title'],'small')
        self.assertEqual(len(result['workspace']['notes']),1)
        self.assertEqual(result['workspace']['ideaMap'],data['notes'][2]['mapCanvas'])
        self.assertNotIn('Private note',str(result))
        svg=fetch('svg').text
        self.assertIn('SMALL',svg)
        self.assertNotIn('OTHER',svg)
        with pymupdf.open(stream=fetch('pdf').content,filetype='pdf') as pdf:
            self.assertEqual(len(pdf),1)
            self.assertAlmostEqual(pdf[0].rect.width/pdf[0].rect.height,280/160,places=2)
        png=pymupdf.Pixmap(fetch('png').content)
        self.assertAlmostEqual(png.width/png.height,280/160,places=2)
        for ident in ['canvas','local','missing','']:
            fetch('pdf',ident,404)
        self.request('auth/lock',{})
        fetch('json','small',401)

    def test_exports_and_live_credentials(self):
        self.prepare()
        for path in ['notes/local/export/pdf','idea-map/export/pdf']:
            with pymupdf.open(stream=self.request(path).content,filetype='pdf') as result:
                self.assertGreater(result.page_count,0)
        self.request('settings',{'api_key':'fake-key-for-this-test'},method='PUT')
        settings=self.request('settings').json()
        self.assertTrue(settings['api_key_set'])
        self.assertNotIn('api_key',settings)
        self.assertNotIn(b'fake-key-for-this-test',self.export())
        self.request('auth/lock',{})
        self.request('settings',expect=401)

    def test_model_key_bound_to_destination(self):
        self.prepare()
        c=dict(id='a',name='Test',provider='Custom',kind='Local',model='sample',variant='',
               endpoint='http://127.0.0.1:9101',api_key='test-key',auth_type='bearer')
        self.request('ai/configurations',dict(configs=[c],revision=0),method='PUT')
        data=self.request('ai/configurations').json()
        row=data['configs'][0]
        self.assertNotIn('api_key',row)
        row['endpoint']='http://127.0.0.1:9102'
        self.request('ai/configurations',dict(configs=[row],revision=data['revision']),400,method='PUT')
        self.assertEqual(self.request('ai/configurations').json()['configs'][0]['endpoint'],c['endpoint'])

    def test_expired_preview(self):
        self.prepare()
        pending=self.inspect(self.export())
        self.time+=190
        self.request('auth/activity',{})
        self.time+=111
        self.request('backup/restore',pending,400)
        self.assertEqual(self.request('workspace').json()['revision'],1)

    def test_legacy_derivation(self):
        self.assertEqual(derive('test',b'A'*16).hex(),'a550e8b103e71cd5cd9d2c8c29c081657362245eff81858e75d9877a8655f22c')


if __name__=='__main__':unittest.main()
