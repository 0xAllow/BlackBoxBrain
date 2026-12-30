"""Offline AI integration tests. Every upstream request ends at a mock transport."""
import json
from pathlib import Path
import tempfile
import unittest

import httpx
from fastapi.testclient import TestClient

from backend.ai import AIRouter
from backend.app import create_app
from backend.config import Config
from backend.network import PublicHTTP
from tests.test_local import ORIGIN, PASSWORD, BACKUP, workspace, pdf, encoded

KEY = 'fake-test-value'
BASES = {
    'DeepSeek':'https://api.deepseek.com',
    'Kimi':'https://api.moonshot.ai/v1',
    'OpenRouter':'https://openrouter.ai/api/v1',
    'Hermes':'http://127.0.0.1:8642/v1',
    'OpenAI':'https://api.openai.com/v1',
    'Ollama':'http://127.0.0.1:11434',
    'Claude':'https://api.anthropic.com/v1',
    'Gemini':'https://generativelanguage.googleapis.com/v1beta'
}


def connection(provider, **kwargs):
    protocol={'Claude':'anthropic','Gemini':'gemini','Ollama':'ollama','Hermes':'hermes'}.get(provider,'openai')
    auth={'Claude':'x-api-key','Gemini':'x-goog-api-key','Ollama':'none'}.get(provider,'bearer')
    model={'OpenRouter':'sample/chat','Hermes':'hermes-agent'}.get(provider,'sample')
    return dict(id=provider,provider=provider,name=provider,variant='',model=model,
                kind='Local' if provider in ('Hermes','Ollama') else 'Cloud',
                endpoint=BASES[provider],protocol=protocol,auth_type=auth,
                api_key=KEY if auth!='none' else '',streaming=provider!='Hermes') | kwargs


class Provider:
    def __init__(self):
        self.calls=[]
        self.failure=None
        self.finish='stop'

    def app(self, directory):
        config=Config(data_dir=directory)
        transport=httpx.MockTransport(self.reply)
        return create_app(config,router=AIRouter(config,transport,PublicHTTP(transport)))

    def reply(self, request):
        path=request.url.path
        body=json.loads(request.content or '{}')
        self.calls.append((request,body))
        if self.failure:
            return httpx.Response(self.failure,json={'error':{'message':'withheld '+KEY}})
        def result(**fields):
            return httpx.Response(200,json=fields)
        def events(*rows):
            return httpx.Response(200,text=''.join('data: '+json.dumps(row)+'\n\n' for row in rows))
        if path.endswith('/models'):
            return result(data=[{'id':i} for i in ('sample','sample/chat','hermes-agent')])
        if path.endswith('/models/sample'):
            return result(id='sample',name='models/sample')
        if path.endswith('/tags'):
            return result(models=[{'name':'sample','size':20}])
        if path.endswith('/show'):
            return result(capabilities=['completion'])
        text='Evidence [1]'
        if path.endswith('/api/chat'):
            row=dict(message=dict(content=text),done=True,eval_count=2,prompt_eval_count=8)
            return httpx.Response(200,text=json.dumps(row)+'\n')
        if path.endswith('/responses'):
            if body.get('stream'):
                return events(dict(type='response.output_text.delta',delta=text),dict(type='response.completed',response={}))
            return result(status='completed',output=[dict(type='message',content=[dict(type='output_text',text=text)])])
        if path.endswith('/messages'):
            if body.get('stream'):
                return events(dict(type='content_block_delta',delta=dict(type='text_delta',text=text)),dict(type='message_stop'))
            return result(content=[dict(type='text',text=text)])
        if 'generateContent' in path or 'streamGenerateContent' in path:
            row=dict(candidates=[dict(content=dict(parts=[dict(text=text)]),finishReason='STOP')])
            return events(row) if 'streamGenerateContent' in path else result(**row)
        if path.endswith('/chat/completions'):
            if body.get('stream'):
                return events(dict(choices=[dict(delta=dict(content=text),finish_reason=self.finish)]),
                              dict(choices=[],usage=dict(prompt_tokens=8,completion_tokens=2,total_tokens=10)))
            return result(choices=[dict(message=dict(content=text),finish_reason=self.finish)])
        raise AssertionError(path)


def sample():
    data=workspace('Private note')
    node=data['ideaMap']['nodes'][0]
    section=dict(data['ideaMap'], nodes=[dict(node,title='Europa',body='Ice'),
                 dict(node,id='c2',type='image',title='Jupiter',body='private-image-data')],
                 edges=[{'from':'c1','to':'c2'}])
    data['notes'].append(dict(id='section',kind='canvas',mapParent='canvas',mapCanvas=section,
                              title='Moons',folder='A',favorite=False))
    return data


class AssistantTests(unittest.TestCase):
    def setUp(self):
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.provider=Provider()
        app=self.provider.app(Path(tmp)/'data')
        self.client=self.enterContext(TestClient(app,base_url=ORIGIN,client=('127.0.0.1',44444)))
        self.call('ai/configurations',status=401)
        token=self.call('auth/setup',dict(password=PASSWORD,enable_recovery=False))['token']
        self.client.headers['Authorization']='Bearer '+token
        self.call('workspace',dict(revision=0,data=sample()),method='PUT')
        self.chat='assistant/chats/'+self.call('assistant/chats',{})['id']

    def call(self,path,data=None,status=200,method=None):
        res=self.client.request(method or ('POST' if data is not None else 'GET'),'/api/'+path,json=data)
        self.assertEqual(res.status_code,status,(path,res.text[:250]))
        self.assertNotIn(KEY,res.text)
        if status==200 and path.endswith('/messages'):
            return [json.loads(row[6:]) for row in res.text.splitlines() if row.startswith('data: ')][-1]
        return res.json()

    def save(self,*configs,policy='local-first',revision=0,status=200):
        return self.call('ai/configurations',dict(configs=list(configs),revision=revision,auto_policy=policy),status,'PUT')

    def review(self,provider,context=(),**extra):
        data=dict(prompt='Explain',configuration_id=provider,context=list(context))
        return self.call(self.chat+'/preview',data|extra)

    def send(self,preview,status=200):
        return self.call(self.chat+'/messages',dict(preview_token=preview['preview_token'],confirmed=True),status)

    def test_protocols_and_response_tests(self):
        self.save(*(connection(name) for name in BASES))
        self.assertEqual(self.provider.calls,[])
        for name,base in BASES.items():
            with self.subTest(name=name):
                config=connection(name)
                path='ai/configurations/'+name
                self.assertTrue(self.call(path+'/verify',{})['inference_verified'])
                self.assertNotIn('Private note',str(self.provider.calls[-1][1]))
                verify_path=self.provider.calls[-1][0].url.path
                preview=self.review(name,[dict(kind='note',id='local')])
                self.assertEqual(preview['target']['endpoint'],base)
                result=self.send(preview)
                self.assertEqual(result['status'],'done',result)
                self.assertEqual(result['message']['text'],'Evidence [1]')
                req,payload=self.provider.calls[-1]
                self.assertEqual(req.url.path,verify_path)
                self.assertTrue(str(req.url).startswith(base+'/'))
                if name=='OpenAI':self.assertFalse(payload['store'])
                elif name=='Ollama':self.assertNotIn('Authorization',req.headers)
                if config['auth_type']=='bearer':self.assertEqual(req.headers['Authorization'],'Bearer '+KEY)
                elif config['auth_type']!='none':self.assertEqual(req.headers[config['auth_type']],KEY)
                if name in ('DeepSeek','Kimi','OpenRouter','Hermes'):
                    self.assertEqual(str(req.url),base+'/chat/completions')
                    self.assertEqual(payload['messages'],preview['messages'])
                    self.assertEqual(payload['model'],config['model'])
                    self.assertNotIn('tools',payload)
                    if name!='Hermes':self.assertEqual(result['usage']['total_tokens'],10)
        self.call('ai/configurations')

    def test_map_pdf_review_and_encrypted_backup(self):
        self.save(connection('OpenRouter'))
        doc=self.client.post('/api/pdfs/save',content=pdf(),headers={'X-File-Name':'Sample.pdf'}).json()
        page=dict(kind='page',id=doc['id']+':1')
        preview=self.review('OpenRouter',[dict(kind='map',id='section'),page],redactions=['Ice'])
        text=preview['messages'][-1]['content']
        for value in ('Europa','Jupiter','Links to cards: 2','Sample.pdf · page 1','Searchable local document'):
            self.assertIn(value,text)
        for value in ('private-image-data','Private note','Ice','Idea Map'):
            self.assertNotIn(value,text)
        self.assertFalse(self.provider.calls)
        result=self.send(preview)
        self.assertEqual(result['message']['sources'][1]['id'],page['id'])
        self.send(preview,409)
        self.assertEqual(len(self.provider.calls),1)
        raw=self.client.post('/api/backup/export',json=dict(password=BACKUP,preferences={})).content
        self.assertNotIn(KEY.encode(),raw)
        self.call('backup/verify',encoded(raw))
        self.call('pdfs/'+doc['id']+'/remove',{})
        self.call(self.chat+'/preview',dict(prompt='read',context=[page]),404)
        self.call(self.chat,method='DELETE')
        self.call('ai/configurations',dict(configs=[],revision=1,confirm_delete=True),method='PUT')
        token=self.call('backup/inspect',encoded(raw))['token']
        self.call('backup/restore',dict(token=token,confirm=True))
        restored=self.call('assistant/chats')['chats'][0]['messages'][-1]
        self.assertEqual(restored['sources'],result['message']['sources'])
        self.assertTrue(self.call('ai/configurations')['configs'][0]['api_key_set'])
        self.assertEqual(self.send(self.review('OpenRouter',[page]))['status'],'done')
        self.assertEqual(self.provider.calls[-1][0].headers['Authorization'],'Bearer '+KEY)

    def test_policy_preview_and_credentials(self):
        self.save(connection('Hermes'),connection('DeepSeek'),policy='local-only')
        self.call('assistant/route',dict(mode='Auto'),409)
        self.call('assistant/route',dict(mode='Auto',configuration_id='DeepSeek'),409)
        for name in ('Hermes','DeepSeek'):
            self.call(self.chat+'/messages',dict(mode=connection(name)['kind'],configuration_id=name,prompt='hello'),403)
        preview=self.review('Hermes',mode='Local')
        self.assertTrue(preview['target']['agent'])
        self.save(connection('Hermes'),connection('DeepSeek'),revision=1)
        self.send(preview,409)
        self.save(connection('Hermes',kind='Cloud',endpoint=BASES['Kimi']),connection('DeepSeek'),revision=2,status=400)
        self.save(connection('Hermes'),connection('DeepSeek',api_key=None,endpoint=BASES['Kimi']),revision=2,status=400)
        self.save(connection('Hermes'),connection('DeepSeek',endpoint='https://[bad'),revision=2,status=400)
        self.assertFalse(self.provider.calls)

    def test_selection_paragraphs_and_private_title(self):
        data=sample()
        data['notes'][0]['html']='<p>One</p><p>Two</p><p>Not selected</p>'
        self.call('workspace',dict(revision=1,data=data),method='PUT')
        self.save(connection('Kimi',streaming=False))
        choice=dict(kind='selection',id='local',text='ne\nTw',title='Private note')
        preview=self.review('Kimi',[choice],omit_history=True)
        request=preview['messages'][-1]['content']
        self.assertIn('ne\nTw',request)
        self.assertNotIn('Private note',request)
        self.assertNotIn('Not selected',request)
        self.assertIn('[1] Selected text',request)
        self.call(self.chat+'/preview',dict(prompt='Explain',configuration_id='Kimi',
                  context=[dict(choice,text='unrelated text')]),status=409)

    def test_non_streaming_and_selected_text(self):
        names=[name for name in BASES if name!='Hermes']
        self.save(*(connection(name,streaming=False) for name in names))
        for name in names:
            with self.subTest(name=name):
                self.assertTrue(self.call('ai/configurations/'+name+'/verify',{})['inference_verified'])
                self.assertFalse(self.provider.calls[-1][1].get('stream'))
        preview=self.review('Kimi',[dict(kind='selection',id='local',text='漢字')])
        self.assertIn('漢字',preview['messages'][-1]['content'])
        self.assertNotIn('📚',preview['messages'][-1]['content'])
        self.assertEqual(self.send(preview)['status'],'done')
        self.assertEqual(self.review('Kimi',[])['history_messages'],0)

    def test_manual_models_and_failures(self):
        self.save(connection('OpenRouter'))
        path='ai/configurations/OpenRouter'
        listing=self.call(path+'/test',{})
        self.assertTrue(listing['model_verified'])
        self.assertFalse(listing['credentials_verified'])
        self.assertEqual(self.provider.calls[-1][0].url.path,'/api/v1/models')
        self.provider.failure=401
        self.call(path+'/verify',{},502)
        self.provider.failure=None
        self.provider.finish='length'
        answer=self.send(self.review('OpenRouter'))
        self.assertEqual(answer['status'],'error')
        self.assertIn('Evidence',answer['message']['text'])
        self.call(path+'/verify',{},502)
