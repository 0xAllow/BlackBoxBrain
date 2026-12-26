"""Provider routing for explicitly selected private content; models initialize remotely."""
import httpx
from .errors import ServiceError
from .network import PublicHTTP

DEFAULTS=dict(local_model='',cloud_model='',max_local_model_gb=8,max_output_tokens=512)

def targeted_context(text,query,limit=8000):
    terms=set(query.lower().split())
    paragraphs=[p.strip() for p in text.split('\n\n') if p.strip()]
    ranked=sorted(enumerate(paragraphs),key=lambda p:(-sum(term in p[1].lower() for term in terms),p[0]))
    return '\n\n'.join(p for _,p in ranked)[:limit]

class AIRouter:
    def __init__(self,config,local_transport=None,public_http=None):
        self.config=config;self.local_transport=local_transport;self.public_http=public_http or PublicHTTP(provider_timeout=config.ai_timeout)

    async def local_models(self):
        try:
            async with httpx.AsyncClient(transport=self.local_transport,trust_env=False,timeout=3,follow_redirects=False) as client:
                response=await client.get(self.config.ollama_url+'/api/tags');response.raise_for_status()
                catalog=response.json()
                models=catalog.get('models') if isinstance(catalog,dict) else None
                if not isinstance(models,list):return []
                return [m for m in models if isinstance(m,dict) and isinstance(m.get('name'),str)
                        and ':cloud' not in m['name'].lower() and not m.get('remote_model') and not m.get('remote_host')
                        and type(m.get('size',0)) is int and m.get('size',0)>=0]
        except (httpx.HTTPError,ValueError):return []

    async def analyze(self,text,query,mode,settings,cache,private=True,cloud_authorized=False):
        if mode not in {'Local','Cloud','Auto'}:raise ServiceError('Invalid AI mode.',400)
        if not settings.get('model_configs',{}).get('configs'):
            # Preserve the older explicit-analysis endpoint without restoring research.
            configs=[]
            if mode!='Cloud':
                available=await self.local_models();wanted=settings.get('local_model')
                local=next((m for m in available if (m['name']==wanted if wanted else True) and m.get('size',0)<=settings['max_local_model_gb']*1024**3),None)
                if local:configs.append(dict(id='legacy-local',name='Local',kind='Local',provider='Ollama',protocol='ollama',auth_type='none',model=local['name'],variant='',endpoint=self.config.ollama_url,api_key='',reasoning=settings.get('reasoning')))
            if self.config.cloud_base_url and settings.get('cloud_model') and settings.get('api_key'):
                configs.append(dict(id='legacy-cloud',name='Cloud',kind='Cloud',provider=self.config.cloud_provider,protocol='openai',auth_type='bearer',model=settings['cloud_model'],variant='',endpoint=self.config.cloud_base_url,api_key=settings['api_key']))
            if not configs:raise ServiceError('Save an exact model connection in Models & Processing AI first.',409)
            settings={**settings,'model_configs':{'configs':configs,'default_id':configs[0]['id'],'auto_policy':'local-first'}}
        from .models import configured_analysis
        return await configured_analysis(self,text,query,mode,settings,cache,True,cloud_authorized)
