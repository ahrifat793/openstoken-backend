from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings, read from environment variables or the .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True, extra="ignore")

    app_env: Literal["local", "production"] = "local"
    database_url: str
    cors_origins: list[str] = []
    upload_dir: Path = Path("uploads")

    jwt_secret_key: str = Field(min_length=32)
    access_token_minutes: int = 15
    refresh_token_days: int = 7

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None

    # Without a key only the AI is closed, the rest of the app works
    openai_api_key: str | None = None
    mentor_model: str = "gpt-6-luna"
    study_plan_model: str = "gpt-6-luna"
    improvement_plan_model: str = "gpt-6-luna"
    career_model: str = "gpt-6-luna"
    resume_score_model: str = "gpt-6-luna"
    interview_model: str = "gpt-6-luna"
    chat_daily_limit: int = 50
    # For each of the other AI services
    ai_daily_limit: int = 5

    @model_validator(mode="after")
    def check_settings(self) -> Self:
        email = (self.smtp_host, self.smtp_user, self.smtp_password)
        if any(email) and not all(email):
            raise ValueError("Set SMTP_HOST, SMTP_USER and SMTP_PASSWORD together")
        if self.app_env == "production" and not all(email):
            raise ValueError("Email settings are required in production")
        if self.app_env == "production" and any(
            not address.startswith("https://") for address in self.cors_origins
        ):
            raise ValueError("In production CORS_ORIGINS may only have https:// addresses")
        return self


settings = Settings()
