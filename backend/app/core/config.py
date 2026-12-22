from pathlib import Path
from typing import Literal

from pydantic import (
    AnyHttpUrl,
    EmailStr,
    Field,
    PostgresDsn,
    SecretStr,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, make_url


class GenerationSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    frontend_url: AnyHttpUrl
    cerebras_api_key: SecretStr | None = None
    cloudflare_account_id: SecretStr | None = None
    cloudflare_api_token: SecretStr | None = None
    cloudflare_fallback_account_id: SecretStr | None = None
    cloudflare_fallback_api_token: SecretStr | None = None
    cloudflare_text_model: str = ""
    cloudflare_vision_model: str = ""
    cloudflare_image_model: str = ""
    cloudflare_base_url: str = ""
    cloudflare_workers_free_confirmed: bool = False
    asset_max_bytes: int = Field(default=5242880, ge=1, le=52428800)


class Settings(GenerationSettings):
    """Legacy migration and regression harness only."""

    asset_root: Path = Path(__file__).resolve().parents[2] / ".assets"
    secret_key: SecretStr = Field(min_length=32)
    cookie_secure: bool = True
    session_seconds: int = Field(default=86400, ge=60, le=2592000)
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_tls: Literal["starttls", "ssl"] = "starttls"
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    email_from: EmailStr | None = None
    database_url: PostgresDsn | None = None
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    postgres_db: str = "posterai"
    postgres_user: str = "posterai"
    postgres_password: SecretStr | None = None

    @model_validator(mode="after")
    def validate_connection(self) -> "Settings":
        if not self.cookie_secure and self.frontend_url.host not in {
            "localhost",
            "127.0.0.1",
            "[::1]",
        }:
            raise ValueError("Insecure cookies require a local frontend")
        if bool(self.smtp_username) != bool(self.smtp_password):
            raise ValueError("Set both SMTP credentials together")
        if not self.database_url and not self.postgres_password:
            raise ValueError("Configure DATABASE_URL or POSTGRES_PASSWORD")
        return self

    @property
    def sqlalchemy_url(self) -> URL:
        if self.database_url:
            return make_url(str(self.database_url)).set(drivername="postgresql+psycopg")
        assert self.postgres_password
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )
