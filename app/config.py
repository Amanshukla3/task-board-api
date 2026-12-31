"""Application settings, loaded from the .env file."""

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        extra="ignore",
        # Without this, an error message could print the secrets themselves.
        hide_input_in_errors=True,
    )

    # No default value = required. The app will not start without them.
    database_url: str
    jwt_secret: str

    # Only needed for automated tests and test migrations.
    test_database_url: str | None = None

    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_expire_minutes: int = Field(default=30, gt=0)

    @field_validator("database_url", "test_database_url")
    @classmethod
    def check_database_url(cls, value):
        if value is None:  # only possible for test_database_url
            return value
        if not value.startswith("postgresql+psycopg://"):
            raise ValueError("The database URL must start with postgresql+psycopg://")
        if "USER:PASSWORD@" in value:
            raise ValueError("The database URL is still the placeholder from .env.example")
        return value

    @model_validator(mode="after")
    def check_databases_are_different(self):
        # Tests delete data, so they must never point at the development database.
        if self.test_database_url:
            dev_name = self.database_url.split("?")[0].rsplit("/", 1)[-1]
            test_name = self.test_database_url.split("?")[0].rsplit("/", 1)[-1]
            if dev_name == test_name:
                raise ValueError("TEST_DATABASE_URL must use a different database")
        return self

    @field_validator("jwt_secret")
    @classmethod
    def check_jwt_secret(cls, value):
        if value.startswith("REPLACE_WITH"):
            raise ValueError("JWT_SECRET is still the placeholder from .env.example")
        if len(value) < 32:
            raise ValueError("JWT_SECRET must have at least 32 characters")
        return value


settings = Settings()
