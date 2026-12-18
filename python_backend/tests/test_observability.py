"""Logging configuration and the two things the boot log has to say.

:func:`~python_backend.logging_config.configure_logging` had no tests at all,
which let a pin go stale without anything noticing: ``httpx`` and ``httpcore``
were held at WARNING, but the Gemini path in this dependency set runs on
``httpx2``/``httpcore2`` - google-genai 3.x hard-requires it and only falls back
to plain ``httpx`` if it is installed - so at the deployed ``LOG_LEVEL=INFO``
every outbound request still logged a line on a 0.1-CPU box.

The startup warning is here for a different reason. Authentication fails *open*:
``API_SHARED_SECRET`` is optional, a blank value is treated as unset, and the
Render blueprint ships it ``sync: false`` where the platform prompts but accepts
a blank answer. Failing open is a supported configuration - local development
and this suite depend on it - but on a public URL it leaves every endpoint
reachable with no credential, with no rate limiting, each POST spending ~111
embedding calls plus several Gemini calls on the owner's key. So it must never
be *silent*, which is what ``Settings.auth_enabled`` existed for before anything
in production read it.
"""

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from python_backend import main
from python_backend.errors import ConfigError
from python_backend.logging_config import (
    REQUEST_ID_HEADER,
    UNSET_REQUEST_ID,
    RequestIdFilter,
    bind_request_id,
    configure_logging,
    get_request_id,
    new_request_id,
    reset_request_id,
)

HTTP_CLIENT_LOGGERS = [
    pytest.param("httpx", id="httpx"),
    pytest.param("httpcore", id="httpcore"),
    pytest.param("httpx2", id="httpx2"),
    pytest.param("httpcore2", id="httpcore2"),
]
"""Both generations. The old names stay for the dev-only client Starlette's TestClient uses."""


@pytest.fixture
def restore_logging() -> Iterator[None]:
    """Undo whatever ``configure_logging`` does to the root logger.

    ``dictConfig`` replaces the root handler list wholesale, which would
    otherwise leak into every test that runs afterwards in the same session.

    Yields:
        Nothing; the restoration is the point.
    """
    root = logging.getLogger()
    handlers = list(root.handlers)
    level = root.level
    overrides = {
        name: logging.getLogger(name).level for name in ("httpx", "httpcore", "httpx2", "httpcore2", "uvicorn")
    }
    try:
        yield
    finally:
        root.handlers = handlers
        root.setLevel(level)
        for name, original in overrides.items():
            logging.getLogger(name).setLevel(original)


class TestHttpClientNoise:
    """One log line per outbound Gemini call is noise this service does not need."""

    @pytest.mark.parametrize("name", HTTP_CLIENT_LOGGERS)
    def test_every_http_client_logger_is_pinned(self, restore_logging, name: str) -> None:
        """A pin that names only the old client leaves the new one at the root level.

        At ``INFO`` ``httpx2`` logs ``HTTP Request: ... "%s %d %s"`` with the full
        request URL for every call, duplicating this service's own request line.
        """
        configure_logging("INFO")

        assert logging.getLogger(name).getEffectiveLevel() == logging.WARNING

    def test_the_pin_holds_even_at_debug(self, restore_logging) -> None:
        """A developer asking for DEBUG wants *this* service's detail, not the transport's."""
        configure_logging("DEBUG")

        assert logging.getLogger("httpx2").getEffectiveLevel() == logging.WARNING
        assert logging.getLogger("python_backend").getEffectiveLevel() == logging.DEBUG

    def test_the_root_level_is_what_was_asked_for(self, restore_logging) -> None:
        """The level reaches the root logger, so application modules honour it."""
        configure_logging("WARNING")

        assert logging.getLogger().level == logging.WARNING

    def test_an_unknown_level_is_a_configuration_error(self, restore_logging) -> None:
        """A typo must fail loudly rather than silence the logs."""
        with pytest.raises(ConfigError):
            configure_logging("VERBOSE")


class TestRequestId:
    """The correlation id, which is the only handle a client gets on a 500."""

    def test_the_filter_supplies_a_placeholder_when_nothing_is_bound(self) -> None:
        """Every record must carry the attribute, or the formatter raises mid-log."""
        record = logging.LogRecord("test", logging.INFO, __file__, 1, "message", None, None)

        assert RequestIdFilter().filter(record) is True
        assert record.request_id == UNSET_REQUEST_ID

    def test_the_bound_id_reaches_the_record(self) -> None:
        """This is what ties a generic error body back to the traceback in the logs."""
        token = bind_request_id("abc123")
        try:
            record = logging.LogRecord("test", logging.INFO, __file__, 1, "message", None, None)
            RequestIdFilter().filter(record)
        finally:
            reset_request_id(token)

        assert record.request_id == "abc123"

    def test_a_blank_inbound_id_is_replaced_rather_than_trusted(self) -> None:
        """An empty ``X-Request-ID`` must not produce an empty correlation id."""
        token = bind_request_id("   ")
        try:
            bound = get_request_id()
        finally:
            reset_request_id(token)

        assert bound.strip()
        assert bound != UNSET_REQUEST_ID

    def test_generated_ids_are_unique(self) -> None:
        """Two concurrent requests must not share a handle."""
        assert new_request_id() != new_request_id()

    def test_the_placeholder_is_exported(self) -> None:
        """``main`` imports it across the module boundary, so it belongs to the public surface."""
        from python_backend import logging_config

        assert "UNSET_REQUEST_ID" in logging_config.__all__


class TestStartupDisclosure:
    """What the boot log says about how this process is configured."""

    @pytest.fixture
    def quiet_lifespan(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Stop the lifespan reconfiguring logging, so ``caplog`` keeps its handler.

        ``configure_logging`` replaces the root handler list, which would detach
        the capture handler before the lines under test are emitted.
        :class:`TestHttpClientNoise` covers the configuration itself.

        Args:
            monkeypatch: The test's patcher.
        """
        monkeypatch.setattr(main, "configure_logging", lambda *args, **kwargs: None)

    def test_an_unset_secret_is_warned_about_at_boot(
        self, env, tmp_db: Path, quiet_lifespan: None, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Failing open is allowed; failing open quietly is not.

        ``auth_enabled`` was defined and asserted in the settings tests, but no
        production code read it, so the normal way to misconfigure the blueprint
        produced a publicly reachable URL with no auth and nothing anywhere
        saying so.
        """
        with caplog.at_level(logging.WARNING, logger="python_backend.main"), TestClient(main.create_app()):
            pass

        assert "API_SHARED_SECRET is unset" in caplog.text
        assert "BACKEND_SHARED_SECRET" in caplog.text

    def test_a_configured_secret_produces_no_warning(
        self, env, tmp_db: Path, quiet_lifespan: None, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The warning has to mean something, so a correct deployment must not emit it."""
        env.set(API_SHARED_SECRET="shared-secret-value")

        with caplog.at_level(logging.WARNING, logger="python_backend.main"), TestClient(main.create_app()):
            pass

        assert "API_SHARED_SECRET is unset" not in caplog.text

    @pytest.mark.parametrize("secret", ["", "   "])
    def test_a_blank_secret_is_warned_about_too(
        self, env, tmp_db: Path, quiet_lifespan: None, caplog: pytest.LogCaptureFixture, secret: str
    ) -> None:
        """A blank value copied from ``.env.example`` is the misconfiguration, so it must warn."""
        env.set(API_SHARED_SECRET=secret)

        with caplog.at_level(logging.WARNING, logger="python_backend.main"), TestClient(main.create_app()):
            pass

        assert "API_SHARED_SECRET is unset" in caplog.text

    def test_the_startup_line_states_the_auth_state_and_the_caps(
        self, env, tmp_db: Path, quiet_lifespan: None, caplog: pytest.LogCaptureFixture
    ) -> None:
        """An operator reading one line should be able to tell how the process is protected."""
        env.set(API_SHARED_SECRET="shared-secret-value", MAX_REQUEST_BYTES="4096")

        with caplog.at_level(logging.INFO, logger="python_backend.main"), TestClient(main.create_app()):
            pass

        starting = [record for record in caplog.records if record.message.startswith("starting")]
        assert starting
        assert "auth=on" in starting[0].message
        assert "max_body=4096B" in starting[0].message

    def test_the_boot_log_never_prints_the_secret(
        self, env, tmp_db: Path, quiet_lifespan: None, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The state is reportable; the value is not."""
        env.set(API_SHARED_SECRET="shared-secret-value")

        with caplog.at_level(logging.DEBUG, logger="python_backend"), TestClient(main.create_app()):
            pass

        assert "shared-secret-value" not in caplog.text


class TestResponseCorrelation:
    """The id a client is given is the id the logs carry."""

    def test_every_response_carries_the_header(self, client: TestClient) -> None:
        """Including the ones the application never routed."""
        assert client.get("/health").headers[REQUEST_ID_HEADER]

    def test_an_inbound_id_is_echoed(self, client: TestClient) -> None:
        """A caller that already has a trace id keeps it across the hop."""
        response = client.get("/health", headers={REQUEST_ID_HEADER: "caller-supplied-id"})

        assert response.headers[REQUEST_ID_HEADER] == "caller-supplied-id"
