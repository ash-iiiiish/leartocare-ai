"""Application settings, loaded from environment variables or backend/.env."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "LearnToCare AI"
    log_level: str = "INFO"

    # Comma-separated list of frontend origins allowed by CORS.
    cors_origins: str = "http://localhost:5500,http://127.0.0.1:5500"

    session_idle_timeout_minutes: int = Field(default=60, ge=1)
    max_sessions: int = Field(default=500, ge=1)

    # "sqlite" keeps sessions across restarts; "memory" does not.
    session_store: Literal["memory", "sqlite"] = "sqlite"
    sqlite_path: str = "data/sessions.db"
    history_retention_days: int = Field(default=7, ge=1)
    # Serve ../frontend from this server. Turn off to deploy it separately.
    serve_frontend: bool = True

    # Per client IP, per minute.
    rate_limit_per_minute: int = Field(default=60, ge=1)
    session_create_limit_per_minute: int = Field(default=10, ge=1)

    max_body_bytes: int = Field(default=16_384, ge=1024)

    # Shown to a student who needs help. Separate contacts with ";".
    support_contacts: str = ""
    trainer_contact: str = ""

    # "mock" returns scripted replies and needs no key.
    llm_provider: Literal["groq", "mock"] = "groq"
    llm_timeout_seconds: float = Field(default=20, gt=0, le=120)
    history_window: int = Field(default=24, ge=4)
    max_student_turns: int = Field(default=60, ge=1)

    groq_api_key: SecretStr | None = None
    groq_character_model: str = "openai/gpt-oss-120b"
    groq_analysis_model: str = "openai/gpt-oss-20b"

    # Margaret's voice. "groq" uses natural speech and falls back to the browser's voice.
    tts_provider: Literal["groq", "browser"] = "groq"
    groq_tts_model: str = "canopylabs/orpheus-v1-english"
    tts_voice: str = "diana"  # women's voices: autumn, diana, hannah
    tts_direction: str = "softly"

    # LangSmith tracing (see docs/TRACING.md). Text is left out unless trace_content is on.
    langsmith_tracing: bool = False
    langsmith_trace_content: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "learntocare-ai"
    langsmith_endpoint: str = "https://api.smith.langchain.com"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def llm_configured(self) -> bool:
        if self.llm_provider == "mock":
            return True
        return bool(self.groq_api_key and self.groq_api_key.get_secret_value().strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()
