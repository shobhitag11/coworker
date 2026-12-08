"""Runtime configuration.

All settings are read from environment variables prefixed ``COWORKER_`` (or
a local ``.env`` file). Secrets are typed as ``SecretStr`` so they are never
printed in logs or reprs (README section 10: secrets never in logs).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="COWORKER_", env_file=".env", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"

    # --- persistence ---------------------------------------------------------
    # SQLite by default: nothing to install or run. PostgreSQL URLs still work (production).
    database_url: str = f"sqlite:///{REPO_ROOT / 'var' / 'coworker.db'}"
    data_dir: Path = Field(default=REPO_ROOT / "var", description="Object store, repositories, workspaces")

    # --- identity --------------------------------------------------------------
    # Only the development identity provider exists in the MVP; enterprise SSO
    # is an open decision (README section 16).
    auth_mode: Literal["dev"] = "dev"
    jwt_secret: SecretStr | None = None
    jwt_ttl_minutes: int = 480
    cors_origins: list[str] = ["http://localhost:3000"]

    # --- model gateway -------------------------------------------------------
    model_provider: Literal["openai", "azure_openai"] = "openai"
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4.1"
    openai_base_url: str = "https://api.openai.com/v1"
    azure_openai_endpoint: str | None = None
    azure_openai_deployment: str | None = None
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_api_key: SecretStr | None = None
    model_timeout_seconds: float = 300.0
    model_max_output_tokens: int = 32000
    model_schema_repair_attempts: int = 1
    # Maximum assistant turns in one engineering tool loop (one task or fix).
    agent_max_turns: int = 50

    # --- demo accelerator: recorded builds of the sample use cases (demo-library/) -----------
    demo_library_dir: Path = REPO_ROOT / "demo-library"
    demo_pace: float = Field(default=1.0, ge=0, description="Speed of recorded builds; 0 = instant, 2 = twice as slow")

    # --- build/test sandbox (no Docker: local toolchain + resource-limited processes) ---------
    toolchain_path: Path | None = Field(default=None, description="Override for <data_dir>/toolchain")
    sandbox_cpu_seconds: int = 600  # CPU-time limit per step
    sandbox_timeout_seconds: int = 300  # wall-clock limit per step

    # --- knowledge / uploads -------------------------------------------------
    upload_max_bytes: int = 10 * 1024 * 1024
    allowed_classifications: list[str] = ["PUBLIC", "INTERNAL", "CONFIDENTIAL"]
    retrieval_top_k: int = 6

    # --- orchestration -------------------------------------------------------
    job_max_attempts: int = 3
    job_retry_base_seconds: float = 5.0
    build_max_fix_iterations: int = 4
    # Rework loop after the build: test, verify end to end, fix, repeat. It ends when everything passes, when the
    # round budget is used up, or when the same problems survive `rework_stall_limit` rounds in a row.
    max_rework_rounds: int = 6
    rework_stall_limit: int = 3
    worker_poll_interval_seconds: float = 2.0
    # When true the API executes queued jobs synchronously after the request
    # (used by automated tests; never enable in shared environments).
    orchestrator_inline: bool = False

    @model_validator(mode="after")
    def _validate(self) -> Settings:
        if self.jwt_secret is None or len(self.jwt_secret.get_secret_value()) < 32:
            raise ValueError("COWORKER_JWT_SECRET must be set to a random value of at least 32 characters")
        if self.environment == "production" and self.orchestrator_inline:
            raise ValueError("orchestrator_inline must not be enabled in production")
        return self

    @property
    def object_store_dir(self) -> Path:
        return self.data_dir / "objects"

    @property
    def repositories_dir(self) -> Path:
        return self.data_dir / "repositories"

    @property
    def workspaces_dir(self) -> Path:
        return self.data_dir / "workspaces"

    @property
    def toolchain_dir(self) -> Path:
        """Pinned Python venv + frontend node_modules used to build, test and preview generated apps."""
        return self.toolchain_path or self.data_dir / "toolchain"

    @property
    def previews_dir(self) -> Path:
        return self.data_dir / "previews"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
