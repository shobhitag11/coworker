"""Configuration read from environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    frontend_dist: Path


def get_settings() -> Settings:
    default_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    return Settings(
        database_url=os.environ.get("DATABASE_URL", "sqlite:///./app.db"),
        frontend_dist=Path(os.environ.get("FRONTEND_DIST", str(default_dist))),
    )
