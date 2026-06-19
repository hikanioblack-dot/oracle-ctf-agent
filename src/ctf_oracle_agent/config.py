from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    ollama_base_url: str
    ollama_model: str
    oracle_dsn: str
    oracle_user: str
    oracle_password: str
    max_steps: int
    require_confirmation: bool


def load_settings() -> Settings:
    load_dotenv()

    return Settings(
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        ollama_model=os.getenv("OLLAMA_MODEL", "llama3"),
        oracle_dsn=os.getenv("ORACLE_DSN", "localhost:1521/FREEPDB1"),
        oracle_user=os.getenv("ORACLE_USER", "system"),
        oracle_password=os.getenv("ORACLE_PASSWORD", ""),
        max_steps=int(os.getenv("AGENT_MAX_STEPS", "20")),
        require_confirmation=os.getenv("AGENT_REQUIRE_CONFIRMATION", "false").lower()
        in {"1", "true", "yes", "y"},
    )
