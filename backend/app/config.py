from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Studyport"
    max_upload_mb: int = 10
    upload_dir: Path = Path("data/uploads")
    chroma_dir: Path = Path("data/chroma")  # the vector store (ChromaDB)
    database_url: str
    test_database_url: str = ""

    # Login tokens (JWT)
    secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    # AI (Groq). With no key, the AI features answer "not set up".
    groq_api_key: SecretStr = SecretStr("")
    groq_model: str = "openai/gpt-oss-120b"
    llm_max_tokens: int = 1024
    llm_timeout_seconds: float = 30.0
    chat_daily_limit: int = 30  # questions per user per day (UTC)

    model_config = SettingsConfigDict(env_file=".env")


@lru_cache
def get_settings() -> Settings:
    return Settings()
