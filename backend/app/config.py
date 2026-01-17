from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql://user:password@postgres/db"

    # AI Models
    ollama_base_url: str = "http://ollama:11434"
    default_embedding_model: str = "nomic-embed-text"
    default_llm_model: str = "deepseek-coder"

    # Vector Databases
    qdrant_url: str = "http://qdrant:6333"
    weaviate_url: str = "http://weaviate:8080"

    # Redis
    redis_url: str = "redis://redis:6379"

    # Application
    app_name: str = "AI Code Intelligence Platform"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Security
    secret_key: str = "change-this-in-production"
    encryption_master_key: Optional[str] = None
    allowed_hosts: str = "*"

    # OAuth
    github_client_id: Optional[str] = None
    github_client_secret: Optional[str] = None
    gitlab_client_id: Optional[str] = None
    gitlab_client_secret: Optional[str] = None

    # Webhooks
    github_webhook_secret: Optional[str] = None
    gitlab_webhook_secret: Optional[str] = None

    class Config:
        env_file = ".env"
        case_sensitive = False

settings = Settings()
