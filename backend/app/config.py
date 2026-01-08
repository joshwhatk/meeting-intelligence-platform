"""Application configuration using pydantic-settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Literal


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # API Configuration
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    environment: Literal["development", "staging", "production"] = "development"

    # Database Configuration
    database_url: str = "sqlite:///./data/meeting.db"

    # OpenAI API Configuration
    openai_api_key: str

    # Logging
    log_level: str = "INFO"

    # Audio Processing Configuration
    max_chunk_duration_seconds: int = 45
    min_chunk_duration_seconds: int = 3
    vad_silence_threshold_ms: int = 800
    audio_sample_rate: int = 16000

    # LLM Configuration
    summary_update_interval_seconds: int = 30
    gpt_model: str = "gpt-4o-mini"
    gpt_temperature: float = 0.3
    gpt_max_tokens: int = 500

    # Transcription Configuration
    whisper_model: str = "whisper-1"
    transcription_timeout_seconds: int = 30

    # CORS Configuration
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    cors_allow_credentials: bool = True
    cors_allow_methods: list[str] = ["*"]
    cors_allow_headers: list[str] = ["*"]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


# Global settings instance
settings = Settings()
