from typing import Annotated

from fastapi import Depends
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Configuration read from environment variables (names are not case-sensitive)."""

    # Default: the model picked by the model test (docs/model-eval/README.md).
    openrouter_model: str = "google/gemma-4-26b-a4b-it"

    # SecretStr hides the key in logs and error messages ("**********").
    # Without a key, OpenRouter answers 401 and the Visitor sees "Analyst offline".
    openrouter_api_key: SecretStr = SecretStr("")

    # The most chat requests per UTC day (see daily_cap.py: per warm instance).
    # Set DAILY_CHAT_LIMIT to change it.
    daily_chat_limit: int = Field(default=500, ge=1)


def get_settings() -> Settings:
    return Settings()


SettingsDep = Annotated[Settings, Depends(get_settings)]
