from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AgentOps"
    database_url: str = "sqlite:///./agentops.db"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "dev-super-secret-jwt-key-change-in-prod"
    jwt_algorithm: str = "HS256"
    supabase_url: str = ""
    supabase_service_key: str = ""
    ollama_url: str = "http://localhost:11434"
    anthropic_api_key: str = ""
    rate_limit_rpm: int = 600
    stream_name: str = "agentops:events"
    stream_dlq: str = "agentops:events:dlq"
    stream_group: str = "agentops-workers"
    stream_maxlen: int = 100000


settings = Settings()
