import os
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]

# Tests set RAG_IGNORE_ENV_FILE=1 so they never read a developer's real .env file.
ENV_FILE = None if os.getenv("RAG_IGNORE_ENV_FILE") else BACKEND_DIR / ".env"


class Settings(BaseSettings):
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    database_url: str = ""
    content_dir: Path = BACKEND_DIR / "data" / "sample"
    index_dir: Path = BACKEND_DIR / "data" / "index"
    model_cache_dir: Path = BACKEND_DIR / "data" / "models"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    frontend_url: str = "http://localhost:3000"
    site_url: str = "https://laviyxlearn.com"

    # Retrieval and agent tuning
    top_k: int = 6
    max_retries: int = 2
    relevance_threshold: float = 0.65  # demo-mode grading only; see README

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    @field_validator("content_dir", "index_dir", "model_cache_dir")
    @classmethod
    def relative_to_backend(cls, value: Path) -> Path:
        """Relative paths in .env are resolved from the backend folder."""
        return value if value.is_absolute() else BACKEND_DIR / value

    @property
    def llm_mode(self) -> str:
        return "groq" if self.groq_api_key else "demo"


@lru_cache
def get_settings() -> Settings:
    return Settings()
