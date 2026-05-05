from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "PERFORM+ Star Analytics"
    database_url: str = Field(default="postgresql+psycopg2://psa:psa@localhost:5432/psa")
    jwt_secret_key: str = Field(default="prototype-secret-key")
    openai_api_key: str | None = Field(default=None)
    openai_model: str = Field(default="gpt-4o-mini")
    synthetic_member_count: int = Field(default=50_000)
    synthetic_gap_count: int = Field(default=120_000)


settings = Settings()
