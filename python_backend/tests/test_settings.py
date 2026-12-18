"""Typed settings: secret masking, validation, env overrides and the no-network guarantee.

This file is not in the lead's six-file layout; it was added because the
orchestrator's coverage list names settings secret masking explicitly, and
because two properties the rest of the suite relies on are worth asserting
directly rather than assuming:

* ``SecretStr`` really does keep the key out of ``repr``, ``str``, ``model_dump``
  and a logged settings object - the backend logs its configuration at startup,
  so an unmasked field would put a credential in every deployment's log.
* The suite genuinely cannot reach the network, which is what makes "every LLM
  call is mocked" a property rather than a convention.
"""

import json
import logging
import os
import socket
import tempfile
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from python_backend.config import DEFAULT_DB_PATH, DEFAULT_INDEX_CACHE_DIR, Settings, get_settings

MASK = "**********"
"""What pydantic renders in place of a ``SecretStr``."""


class TestSecretMasking:
    """A credential must not be reachable by accident."""

    def test_the_key_is_masked_in_repr(self, env) -> None:
        """``repr(settings)`` is what ends up in a traceback frame."""
        env.set(GOOGLE_API_KEY="super-secret-key-value")

        rendered = repr(get_settings())

        assert "super-secret-key-value" not in rendered
        assert MASK in rendered

    def test_the_key_is_masked_in_str(self, env) -> None:
        """``str(settings)`` is what an f-string in a log call produces."""
        env.set(GOOGLE_API_KEY="super-secret-key-value")

        assert "super-secret-key-value" not in str(get_settings())

    def test_the_key_is_masked_in_model_dump(self, env) -> None:
        """A settings dump - the obvious thing to log at startup - stays masked.

        Both dump modes are checked: the Python dump keeps the ``SecretStr``
        wrapper (whose ``repr`` is the mask) and the JSON dump renders the mask
        directly, so neither serialisation route exposes the value.
        """
        env.set(GOOGLE_API_KEY="super-secret-key-value")
        settings = get_settings()

        dumped = settings.model_dump()
        as_json = settings.model_dump(mode="json")

        assert str(dumped["google_api_key"]) == MASK
        assert as_json["google_api_key"] == MASK
        assert "super-secret-key-value" not in json.dumps(dumped, default=str)
        assert "super-secret-key-value" not in json.dumps(as_json)

    def test_the_key_is_masked_in_a_log_record(self, env, caplog: pytest.LogCaptureFixture) -> None:
        """The end-to-end form: logging the settings object does not log the key."""
        env.set(GOOGLE_API_KEY="super-secret-key-value")

        with caplog.at_level(logging.INFO):
            logging.getLogger("probe").info("settings=%s", get_settings())

        assert "super-secret-key-value" not in caplog.text

    def test_the_shared_secret_is_masked_too(self, env) -> None:
        """``API_SHARED_SECRET`` is a credential as well, and is typed the same way."""
        env.set(API_SHARED_SECRET="shared-secret-value")

        assert "shared-secret-value" not in repr(get_settings())

    def test_the_value_is_still_reachable_deliberately(self, env) -> None:
        """Masking must not break the one place that needs the real value."""
        env.set(GOOGLE_API_KEY="super-secret-key-value")

        assert get_settings().google_api_key.get_secret_value() == "super-secret-key-value"

    def test_the_key_is_required(self, env) -> None:
        """A missing key fails validation naming the field, so boot fails with a readable list."""
        env.unset("GOOGLE_API_KEY")

        with pytest.raises(ValidationError) as raised:
            get_settings()

        assert "google_api_key" in str(raised.value)


class TestModelIds:
    """Model ids are research-derived defaults, so they must be overridable."""

    def test_the_defaults_are_the_researched_ones(self, env) -> None:
        """``gemini-1.5-flash`` has been retired since 2025-09-24; these are the live ids."""
        settings = get_settings()

        assert settings.gemini_chat_model == "gemini-3.5-flash"
        assert settings.gemini_embedding_model == "models/gemini-embedding-001"

    def test_both_model_ids_are_overridable(self, env) -> None:
        """Google retiring or renaming a model must not require a code change."""
        env.set(GEMINI_CHAT_MODEL="gemini-9-future", GEMINI_EMBEDDING_MODEL="models/embedding-future")

        settings = get_settings()

        assert settings.gemini_chat_model == "gemini-9-future"
        assert settings.gemini_embedding_model == "models/embedding-future"

    @pytest.mark.parametrize("variable", ["GEMINI_CHAT_MODEL", "GEMINI_EMBEDDING_MODEL"])
    def test_an_empty_override_falls_back_to_the_default(self, env, variable: str) -> None:
        """``env_ignore_empty`` means ``GEMINI_CHAT_MODEL=`` is "unset", not "the empty string"."""
        env.set(**{variable: ""})

        settings = get_settings()

        assert settings.gemini_chat_model == "gemini-3.5-flash"
        assert settings.gemini_embedding_model == "models/gemini-embedding-001"

    @pytest.mark.parametrize("variable", ["GEMINI_CHAT_MODEL", "GEMINI_EMBEDDING_MODEL"])
    def test_a_whitespace_only_model_id_is_accepted_today(self, env, variable: str) -> None:
        """``min_length=1`` counts the spaces, so a whitespace-only id passes validation.

        The consequence is small but real: the boot succeeds and the first Gemini
        call 404s instead of the process refusing to start with a named field.
        Documented rather than silently tolerated. If ``config.py`` gains a
        stripping validator on the two model ids, flip this to expect
        :class:`~pydantic.ValidationError`.
        """
        env.set(**{variable: "   "})

        assert get_settings().model_dump()[variable.lower()] == "   "


class TestValidation:
    """Values that would fail later are refused at boot instead."""

    def test_a_wildcard_origin_is_refused(self, env) -> None:
        """The browser never calls this API directly, so ``*`` is never right."""
        env.set(ALLOWED_ORIGINS="*")

        with pytest.raises(ValidationError, match="explicit origins"):
            get_settings()

    def test_origins_are_split_and_trimmed(self, env) -> None:
        """A CSV with stray spaces and a trailing comma still yields clean origins."""
        env.set(ALLOWED_ORIGINS=" https://a.example , https://b.example ,, ")

        assert get_settings().origin_list == ["https://a.example", "https://b.example"]

    def test_no_origins_by_default(self, env) -> None:
        """CORS is off unless somebody configures it."""
        assert get_settings().origin_list == []

    def test_an_unknown_log_level_is_refused(self, env) -> None:
        """A typo in ``LOG_LEVEL`` fails at boot rather than silencing the logs."""
        env.set(LOG_LEVEL="VERBOSE")

        with pytest.raises(ValidationError, match="unknown log level"):
            get_settings()

    def test_the_log_level_is_normalised(self, env) -> None:
        """``debug`` and ``DEBUG`` are the same level name."""
        env.set(LOG_LEVEL="debug")

        assert get_settings().log_level == "DEBUG"

    @pytest.mark.parametrize(
        ("variable", "value"),
        [
            pytest.param("SQL_MAX_ROWS", "0", id="sql_max_rows-zero"),
            pytest.param("SQL_TIMEOUT_MS", "0", id="sql_timeout_ms-zero"),
            pytest.param("SQL_REPAIR_ATTEMPTS", "-1", id="sql_repair_attempts-negative"),
            pytest.param("RAG_K", "0", id="rag_k-zero"),
            pytest.param("LLM_TIMEOUT_S", "0", id="llm_timeout_s-zero"),
            pytest.param("LLM_MAX_RETRIES", "-1", id="llm_max_retries-negative"),
            pytest.param("MAX_CONCURRENT_PIPELINES", "0", id="max_concurrent_pipelines-zero"),
            pytest.param("EMBEDDING_DIMENSIONS", "0", id="embedding_dimensions-zero"),
            pytest.param("SQL_MAX_ROWS", "many", id="sql_max_rows-not-a-number"),
            pytest.param("SQL_MAX_CELL_BYTES", "1023", id="sql_max_cell_bytes-below-floor"),
            pytest.param("MAX_REQUEST_BYTES", "1023", id="max_request_bytes-below-floor"),
            pytest.param("PROMPT_MAX_ROWS", "0", id="prompt_max_rows-zero"),
            pytest.param("REQUEST_BUDGET_S", "0", id="request_budget_s-zero"),
        ],
    )
    def test_a_nonsensical_bound_is_refused(self, env, variable: str, value: str) -> None:
        """Every numeric knob carries a bound, so a bad value is a boot failure."""
        env.set(**{variable: value})

        with pytest.raises(ValidationError):
            get_settings()

    def test_every_offending_field_is_named_at_once(self, env) -> None:
        """A boot failure lists all the problems, not just the first one."""
        env.unset("GOOGLE_API_KEY")
        env.set(LOG_LEVEL="VERBOSE", RAG_K="0")

        with pytest.raises(ValidationError) as raised:
            get_settings()

        reported = str(raised.value)
        assert "google_api_key" in reported
        assert "log_level" in reported
        assert "rag_k" in reported

    def test_an_unknown_variable_is_ignored(self, env) -> None:
        """``extra="ignore"`` keeps an unrelated platform variable from failing the boot."""
        env.set(SOME_PLATFORM_VARIABLE="whatever")

        assert get_settings().rag_k == 4


class TestAuthToggle:
    """``api_shared_secret`` decides whether ``x-api-key`` is required."""

    def test_auth_is_disabled_by_default(self, env) -> None:
        """Local development needs no secret at all."""
        settings = get_settings()

        assert settings.api_shared_secret is None
        assert settings.auth_enabled is False

    def test_a_secret_enables_auth(self, env) -> None:
        """Setting the variable is the whole opt-in."""
        env.set(API_SHARED_SECRET="shared-secret-value")

        assert get_settings().auth_enabled is True

    @pytest.mark.parametrize("value", ["", "   ", "\t"])
    def test_a_blank_secret_means_disabled_not_empty(self, env, value: str) -> None:
        """``API_SHARED_SECRET=`` copied from ``.env.example`` must not enable auth with no secret.

        Treating a blank value as "the empty string" would turn auth on while
        accepting an empty header - strictly worse than off.
        """
        env.set(API_SHARED_SECRET=value)

        settings = get_settings()

        assert settings.api_shared_secret is None
        assert settings.auth_enabled is False

    def test_a_secret_is_not_trimmed_into_a_different_value(self, env) -> None:
        """Only a wholly blank secret is treated as unset; padding is preserved."""
        env.set(API_SHARED_SECRET=" padded ")

        assert get_settings().api_shared_secret == SecretStr(" padded ")


class TestPaths:
    """Paths are absolute, so the process working directory is never load-bearing."""

    def test_the_database_path_defaults_next_to_the_package(self, env) -> None:
        """The snapshot ships inside the package, not relative to the CWD."""
        assert get_settings().db_path == DEFAULT_DB_PATH
        assert DEFAULT_DB_PATH.is_absolute()

    def test_the_database_path_comes_from_its_own_variable(self, env, tmp_path: Path) -> None:
        """``WICKETWISE_DB_PATH`` does not collide with an unrelated ``DB_PATH`` convention."""
        env.set(WICKETWISE_DB_PATH=str(tmp_path / "snapshot.db"))

        assert get_settings().db_path == (tmp_path / "snapshot.db").resolve()

    def test_a_bare_db_path_variable_is_ignored(self, env, tmp_path: Path) -> None:
        """``DB_PATH`` is somebody else's convention and must not repoint the snapshot.

        The field is named ``db_path``, so an alias list containing ``"db_path"``
        re-enabled the collision the custom variable name exists to avoid -
        pydantic matches aliases case-insensitively. A sidecar or platform that
        exports ``DB_PATH`` for an unrelated database would then silently point
        this service at a file with no cricket tables in it, turning every
        request into a 503.
        """
        env.set(DB_PATH=str(tmp_path / "somebody-elses.db"))

        assert get_settings().db_path == DEFAULT_DB_PATH

    def test_the_dedicated_variable_still_wins_over_a_bare_one(self, env, tmp_path: Path) -> None:
        """With both exported, only the namespaced one is read."""
        env.set(DB_PATH=str(tmp_path / "somebody-elses.db"), WICKETWISE_DB_PATH=str(tmp_path / "ours.db"))

        assert get_settings().db_path == (tmp_path / "ours.db").resolve()

    def test_a_relative_database_path_is_resolved(self, env) -> None:
        """A relative value is made absolute rather than quietly following the CWD."""
        env.set(WICKETWISE_DB_PATH="data/snapshot.db")

        assert get_settings().db_path.is_absolute()

    def test_the_index_cache_defaults_to_a_per_user_temporary_directory(self) -> None:
        """Temporary because the index is a rebuildable cache; per-user because it is prompt input.

        A fixed, world-known path such as ``/tmp/wicketwise-index`` belongs to
        whichever local user creates it first, and the dump it holds becomes
        the few-shot examples in the SQL-generation prompt. The uid suffix
        removes that race on a shared developer machine. The deployed
        container pins INDEX_CACHE_DIR explicitly, so this governs local runs.
        """
        assert DEFAULT_INDEX_CACHE_DIR.is_absolute()
        assert DEFAULT_INDEX_CACHE_DIR.parent == Path(tempfile.gettempdir())
        assert DEFAULT_INDEX_CACHE_DIR.name == f"wicketwise-index-{os.getuid()}"

    def test_a_relative_cache_dir_is_made_absolute(self, env) -> None:
        """Absolute, but not ``resolve()``d: that would rewrite ``/tmp`` to ``/private/tmp`` on macOS."""
        env.set(INDEX_CACHE_DIR="cache/index")

        assert get_settings().index_cache_dir.is_absolute()


class TestCaching:
    """``get_settings`` parses the environment exactly once per process."""

    def test_the_same_instance_is_returned(self, env) -> None:
        """Every module observes the same values, with no re-parsing cost."""
        assert get_settings() is get_settings()

    def test_clearing_the_cache_re_reads_the_environment(self, env) -> None:
        """Which is what makes the ``env`` fixture able to change a setting mid-test."""
        first = get_settings().rag_k
        env.set(RAG_K="7")

        assert first == 4
        assert get_settings().rag_k == 7

    def test_importing_the_module_resolves_nothing(self) -> None:
        """No module-level ``Settings()`` instance exists, which is what keeps imports key-free."""
        import python_backend.config as config_module

        assert not [name for name, value in vars(config_module).items() if isinstance(value, Settings)]


class TestSuiteIsolation:
    """The guarantees this suite makes about itself."""

    def test_network_access_is_blocked(self) -> None:
        """ "Every LLM call is mocked" is enforced, not just intended."""
        with pytest.raises(RuntimeError, match="network access is blocked"):
            socket.create_connection(("generativelanguage.googleapis.com", 443))

        with pytest.raises(RuntimeError, match="network access is blocked"):
            socket.socket().connect(("127.0.0.1", 9))

        with pytest.raises(RuntimeError, match="network access is blocked"):
            socket.getaddrinfo("generativelanguage.googleapis.com", 443)

    def test_no_real_credential_is_present(self, env) -> None:
        """The suite's key is a placeholder; nothing here is a usable credential."""
        assert not get_settings().google_api_key.get_secret_value().startswith("AIza")

    def test_the_dotenv_file_is_disabled(self, env) -> None:
        """A developer's local ``.env`` cannot change an assertion about a default."""
        assert Settings.model_config["env_file"] is None
