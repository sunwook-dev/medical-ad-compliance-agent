from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: Literal["dev", "staging", "prod"] = "dev"
    log_level: str = "INFO"
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b-instruct"

    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    google_api_key: str | None = None
    cloud_model: str = "gpt-4o-mini"

    embedding_model: str = "BAAI/bge-m3"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    hf_home: str = "./models_cache"

    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_collection: str = "medmkt_regulations"

    law_api_oc: str | None = None
    law_api_base: str = "https://www.law.go.kr/DRF"

    langsmith_api_key: str | None = None
    langsmith_project: str = "medmkt"
    langsmith_tracing: bool = False

    data_dir: Path = Field(default=PROJECT_ROOT / "data")
    cache_dir: Path = Field(default=PROJECT_ROOT / ".cache")

    @property
    def project_root(self) -> Path:
        return PROJECT_ROOT

    @property
    def laws_dir(self) -> Path:
        return self.data_dir / "laws"

    @property
    def cases_dir(self) -> Path:
        return self.data_dir / "cases"

    @property
    def benchmarks_dir(self) -> Path:
        return self.data_dir / "benchmarks"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
