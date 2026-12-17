from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"

load_dotenv(dotenv_path=ENV_PATH, override=False)


class Settings:
    """Runtime configuration loaded from environment variables."""

    def __init__(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        load_dotenv(dotenv_path=ENV_PATH, override=True)
        self.hindsight_api_key: str = os.getenv("HINDSIGHT_API_KEY", "").strip()
        self.hindsight_url: str = os.getenv("HINDSIGHT_URL", "https://api.hindsight.vectorize.io").strip()
        self.groq_api_key: str = os.getenv("GROQ_API_KEY", "").strip()
        self.groq_primary_model: str = os.getenv("GROQ_PRIMARY_MODEL", "openai/gpt-oss-120b").strip()
        self.groq_fallback_model: str = os.getenv("GROQ_FALLBACK_MODEL", "openai/gpt-oss-20b").strip()
        self.bank_prefix: str = os.getenv("HINDSIGHT_BANK_PREFIX", "collections-agent").strip() or "collections-agent"
        self.db_path: Path = Path(os.getenv("COLLECTIONS_DB_PATH", str(BASE_DIR / "collections.db")))

    @property
    def has_hindsight(self) -> bool:
        return bool(self.hindsight_api_key)

    @property
    def has_groq(self) -> bool:
        return bool(self.groq_api_key)


settings = Settings()
