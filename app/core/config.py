from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_name: str = "AI Animation Studio"
    media_dir: Path = Path("media")
    production_state_db: Path = Path("media/production_state.sqlite3")
    llm_base_url: str = ""
    llm_api_key: str = ""
    gemini_api_key: str = ""
    llm_model: str = ""
    llm_timeout_seconds: float = 60
    elevenlabs_api_key: str = ""
    piper_executable: str = "piper"
    piper_voice_model: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
