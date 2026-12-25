from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "TokenPlatter.ai"
    debug: bool = False
    cors_origins: str = "http://localhost:4200,http://127.0.0.1:4200"

    # Groq
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_fast_model: str = "openai/gpt-oss-20b"
    groq_rpm: int = 30
    groq_rpd: int = 1000
    groq_tpm: int = 8000
    groq_tpd: int = 200000

    # Budgets & Limits
    max_request_tokens: int = 6000
    max_run_tokens: int = 40000
    max_run_model_calls: int = 20
    daily_run_limit: int = 4

    # Embeddings & Reranking
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimensions: int = 384
    rerank_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"

    # Search
    tavily_api_key: str = ""

    # Database & Vector Store
    database_url: str = "postgresql+psycopg://tokenplatter:tokenplatter@localhost:5432/tokenplatter"
    chroma_host: str = "localhost"
    chroma_port: int = 8000

    # Auth & Security
    firebase_project_id: str = ""
    google_application_credentials: str = ""
    allowed_emails: str = ""
    max_upload_mb: int = 10
    upload_dir: str = "uploads"
    dev_auth_bypass: bool = False
    dev_user_id: str = "dev-local-user"
    dev_user_email: str = "dev@localhost"
    dev_user_name: str = "Local Dev User"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.allowed_emails.split(",") if e.strip()}


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
