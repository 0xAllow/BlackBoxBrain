from dataclasses import dataclass
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent

@dataclass(frozen=True)
class Config:
    data_dir: Path = ROOT / 'data'
    ollama_url: str = 'http://127.0.0.1:11434'
    cloud_base_url: str = ''
    cloud_provider: str = 'OpenAI-compatible'
    idle_seconds: int = 300
    absolute_seconds: int = 43200
    public_origin: str = ''
    ai_timeout: int = 90
    max_upload: int = 20 * 1024 * 1024
    max_pages: int = 300
    protect_vault: bool = False

    @classmethod
    def from_env(cls):
        return cls(data_dir=Path(os.environ.get('BBB_DATA_DIR', ROOT/'data')).resolve(),
                   ollama_url=os.environ.get('BBB_OLLAMA_URL','http://127.0.0.1:11434').rstrip('/'),
                   cloud_base_url=os.environ.get('BBB_CLOUD_BASE_URL','').rstrip('/'),
                   cloud_provider=os.environ.get('BBB_CLOUD_PROVIDER','OpenAI-compatible'),
                   public_origin=os.environ.get('BBB_ORIGIN',''),
                   idle_seconds=int(os.environ.get('BBB_IDLE_SECONDS','300')),
                   ai_timeout=max(10,min(180,int(os.environ.get('BBB_AI_TIMEOUT_SECONDS','90')))),
                   max_pages=max(1,min(300,int(os.environ.get('BBB_PDF_MAX_PAGES','300')))))
