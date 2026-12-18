"""Typed application settings for the WicketWise backend.

All environment-specific values live here and nowhere else: no module may call
``os.getenv`` or hardcode a model id, path, timeout or credential.

Importing this module performs no I/O and instantiates nothing. Configuration
is resolved by calling :func:`get_settings`, which is cached so the environment
is parsed exactly once per process. The application lifespan calls it first, so
a missing or invalid setting fails the boot with the full field list rather
than surfacing as a 500 mid-request.

Example:
    >>> settings = get_settings()                     # doctest: +SKIP
    >>> settings.gemini_chat_model                    # doctest: +SKIP
    'gemini-3.5-flash'
"""

import logging
import os
import tempfile
from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

__all__ = ["Settings", "get_settings"]

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "wicketwise.db"


def _default_index_cache_dir() -> Path:
    """Return a per-user cache directory under the system temporary directory.

    The temporary directory is deliberate: the index is a rebuildable cache and
    free-tier hosts give no persistent disk. The *uid suffix* is the security
    part - a fixed, world-known path such as ``/tmp/wicketwise-index`` is owned
    by whichever local user creates it first, and the dump it holds becomes the
    few-shot examples injected into the SQL-generation prompt. On a shared
    developer machine that is a prompt-injection foothold; per-user paths remove
    the race. The deployed container is single-tenant and pins
    ``INDEX_CACHE_DIR`` explicitly, so this default only governs local runs.
    """
    uid = getattr(os, "getuid", None)
    suffix = f"-{uid()}" if uid is not None else ""
    return Path(tempfile.gettempdir()) / f"wicketwise-index{suffix}"


DEFAULT_INDEX_CACHE_DIR = _default_index_cache_dir()


class Settings(BaseSettings):
    """Backend configuration resolved from the environment and an optional ``.env``.

    Attributes are populated from the upper-cased environment variable of the
    same name, except ``db_path`` which reads ``WICKETWISE_DB_PATH`` so it does
    not collide with unrelated ``DB_PATH`` conventions.

    Every model id is overridable because the defaults are research-derived:
    the Gemini chat and embedding model ids must be changeable without a code
    change when Google retires or renames a model.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        # An empty value (`API_SHARED_SECRET=` copied from .env.example) must mean
        # "unset", not "the empty string", or auth would be enabled with no secret.
        env_ignore_empty=True,
    )

    # --- credentials -------------------------------------------------------
    google_api_key: SecretStr = Field(
        description="Gemini API key. Required: the backend is the only LLM caller in the system.",
    )
    api_shared_secret: SecretStr | None = Field(
        default=None,
        description="Optional shared secret required in the x-api-key header. Auth is disabled when unset.",
    )

    # --- data --------------------------------------------------------------
    db_path: Path = Field(
        default=DEFAULT_DB_PATH,
        # Exactly one alias, deliberately. Adding "db_path" back would make
        # case-insensitive matching accept DB_PATH again - the very collision the
        # class docstring says the custom name avoids - so an unrelated sidecar
        # exporting DB_PATH would repoint the snapshot and 503 every request.
        validation_alias=AliasChoices("WICKETWISE_DB_PATH"),
        description="Absolute path to the read-only SQLite snapshot.",
    )
    index_cache_dir: Path = Field(
        default=DEFAULT_INDEX_CACHE_DIR,
        description="Directory for the dumped vector index. Ephemeral storage is fine; it is rebuilt on miss.",
    )

    # --- Gemini ------------------------------------------------------------
    gemini_chat_model: str = Field(
        default="gemini-3.5-flash",
        min_length=1,
        description="Chat model id. 3.5-flash is the newest model that still honours temperature=0.",
    )
    gemini_embedding_model: str = Field(
        default="models/gemini-embedding-001",
        min_length=1,
        description="Embedding model id used for the few-shot retrieval index.",
    )
    embedding_dimensions: int = Field(
        default=768,
        ge=1,
        description="output_dimensionality for the embedding model; keeps the cached index small.",
    )
    llm_timeout_s: float = Field(default=30.0, gt=0, description="Per-request timeout for every Gemini call.")
    llm_max_retries: int = Field(
        default=2,
        ge=0,
        description=(
            "Client-side retries per Gemini call, not counting the first attempt. "
            "python_backend.llm converts this to the SDK's total-attempt count."
        ),
    )
    request_budget_s: float = Field(
        default=55.0,
        gt=0,
        description=(
            "Wall-clock budget for one request's model calls. Checked before each call, so it "
            "bounds how many calls a request may start, not how long the last one runs."
        ),
    )

    # --- SQL execution -----------------------------------------------------
    sql_max_rows: int = Field(default=500, ge=1, description="Hard row cap applied to every generated SELECT.")
    sql_max_cell_bytes: int = Field(
        default=1_000_000,
        ge=1_024,
        description="SQLITE_LIMIT_LENGTH for generated SQL, bounding bytes per cell as the row cap bounds rows.",
    )
    sql_timeout_ms: int = Field(default=2000, ge=1, description="Watchdog deadline for a single statement.")
    sql_repair_attempts: int = Field(default=2, ge=0, description="LLM repair attempts after a genuine SQL error.")
    prompt_max_rows: int = Field(
        default=50,
        ge=1,
        description="Rows serialised into a prompt. Separate from sql_max_rows so token cost is its own knob.",
    )

    # --- retrieval ---------------------------------------------------------
    rag_k: int = Field(default=4, ge=1, description="Few-shot examples retrieved per prompt.")

    # --- HTTP --------------------------------------------------------------
    allowed_origins: str = Field(
        default="",
        description="Comma-separated CORS origins. Empty by default; '*' is rejected.",
    )
    max_concurrent_pipelines: int = Field(
        default=4,
        ge=1,
        description="Cap on concurrently running planner pipelines, protecting a small container.",
    )
    max_request_bytes: int = Field(
        default=64_000,
        ge=1_024,
        description=(
            "Largest request body accepted, enforced before the body is buffered or authenticated. "
            "Two orders of magnitude above the 500-character question the API actually takes."
        ),
    )

    # --- observability -----------------------------------------------------
    log_level: str = Field(default="INFO", description="Root log level name, e.g. DEBUG or INFO.")
    debug: bool = Field(default=False, description="FastAPI debug mode. Must stay False in production.")

    @field_validator("db_path", mode="after")
    @classmethod
    def _canonical_db_path(cls, value: Path) -> Path:
        """Expand ``~`` and fully resolve, so the process CWD is never load-bearing."""
        return value.expanduser().resolve()

    @field_validator("index_cache_dir", mode="after")
    @classmethod
    def _absolute_cache_dir(cls, value: Path) -> Path:
        """Make the cache directory absolute without following symlinks.

        ``resolve()`` would rewrite the ``/tmp`` default to ``/private/tmp`` on
        macOS, which is correct but confusing in logs.
        """
        expanded = value.expanduser()
        return expanded if expanded.is_absolute() else Path.cwd() / expanded

    @field_validator("log_level", mode="after")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        """Normalise the level name and reject anything :mod:`logging` cannot use."""
        level = value.strip().upper()
        if level not in logging.getLevelNamesMapping():
            valid = ", ".join(sorted(logging.getLevelNamesMapping()))
            raise ValueError(f"unknown log level {value!r}; expected one of: {valid}")
        return level

    @field_validator("allowed_origins", mode="after")
    @classmethod
    def _reject_wildcard_origin(cls, value: str) -> str:
        """Refuse a wildcard CORS origin; the browser never calls this API directly."""
        if "*" in value:
            raise ValueError("ALLOWED_ORIGINS must list explicit origins; '*' is not accepted")
        return value.strip()

    @field_validator("api_shared_secret", mode="after")
    @classmethod
    def _blank_secret_is_unset(cls, value: SecretStr | None) -> SecretStr | None:
        """Treat a blank shared secret as "auth disabled" rather than "secret is empty"."""
        if value is not None and not value.get_secret_value().strip():
            return None
        return value

    @property
    def origin_list(self) -> list[str]:
        """Return ``allowed_origins`` as a list of trimmed, non-empty origins."""
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def auth_enabled(self) -> bool:
        """Return whether an ``x-api-key`` header is required."""
        return self.api_shared_secret is not None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings, parsing the environment on first call.

    The result is cached, so later calls are free and every module observes the
    same values. Tests that change the environment must call
    ``get_settings.cache_clear()`` first.

    Returns:
        The validated :class:`Settings` instance.

    Raises:
        pydantic.ValidationError: If a required variable (``GOOGLE_API_KEY``)
            is missing or any value fails validation. The error lists every
            offending field, so a boot failure names all of them at once.
    """
    return Settings()
