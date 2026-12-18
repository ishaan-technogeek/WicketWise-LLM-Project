"""Logging setup and request-id correlation.

Two responsibilities:

* :func:`configure_logging` installs a single stdout handler through
  ``logging.config.dictConfig``. It is idempotent - calling it again replaces
  the handler instead of adding a second one - so re-running it from a test or
  a reloaded lifespan never duplicates log lines.
* A ``request_id`` context variable plus :class:`RequestIdFilter` stamp every
  record with the id of the request being served, so the generic 500 body a
  client receives can be tied back to the traceback in the logs.

The HTTP client loggers are pinned to WARNING on purpose: at INFO each one logs
a line per outbound Gemini request, which is noise this service does not need on
a 0.1-CPU instance that already logs its own request lines. It is *not* a
credential measure - google-genai sends the key in the ``x-goog-api-key``
header, not in the URL. Both generations of the client are named, because the
Gemini path in this dependency set runs on ``httpx2``/``httpcore2`` while
Starlette's test client uses plain ``httpx``.

Example:
    >>> configure_logging("DEBUG")
    >>> token = bind_request_id()                # doctest: +SKIP
    >>> logging.getLogger(__name__).info("handling request")   # doctest: +SKIP
    >>> reset_request_id(token)                  # doctest: +SKIP
"""

import logging
import logging.config
import uuid
from contextvars import ContextVar, Token

from python_backend.errors import ConfigError

__all__ = [
    "REQUEST_ID_HEADER",
    "UNSET_REQUEST_ID",
    "RequestIdFilter",
    "bind_request_id",
    "configure_logging",
    "get_request_id",
    "new_request_id",
    "reset_request_id",
]

REQUEST_ID_HEADER = "X-Request-ID"
"""Response header carrying the id that also appears in error bodies and logs."""

UNSET_REQUEST_ID = "-"
"""Placeholder used for log records emitted outside a request."""

LOG_FORMAT = "%(asctime)s %(levelname)-8s [%(request_id)s] %(name)s: %(message)s"
DATE_FORMAT = "%Y-%m-%dT%H:%M:%S%z"

_request_id: ContextVar[str] = ContextVar("wicketwise_request_id", default=UNSET_REQUEST_ID)


class RequestIdFilter(logging.Filter):
    """Attach the current request id to every record passing through a handler."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Set ``record.request_id`` when it is not already present.

        Args:
            record: The record about to be formatted.

        Returns:
            Always ``True``; this filter annotates rather than drops records.
        """
        if not hasattr(record, "request_id"):
            record.request_id = get_request_id()
        return True


def new_request_id() -> str:
    """Return a fresh, URL-safe correlation id."""
    return uuid.uuid4().hex


def get_request_id() -> str:
    """Return the current request id, or ``"-"`` outside a request."""
    return _request_id.get()


def bind_request_id(request_id: str | None = None) -> Token[str]:
    """Bind a request id to the current context.

    Args:
        request_id: Id to bind. A fresh one is generated when omitted or blank.

    Returns:
        The context token, to be passed to :func:`reset_request_id`.
    """
    return _request_id.set((request_id or "").strip() or new_request_id())


def reset_request_id(token: Token[str]) -> None:
    """Restore the request id bound before ``token`` was issued."""
    _request_id.reset(token)


def configure_logging(level: str = "INFO") -> None:
    """Install the process-wide logging configuration.

    Safe to call more than once: ``dictConfig`` clears the handlers it owns
    before re-adding them, so repeated calls neither duplicate output nor leak
    handlers. A later call with a different level takes effect immediately.

    Args:
        level: Root log level name, e.g. ``"INFO"``. Case-insensitive.

    Raises:
        ConfigError: If ``level`` is not a level name :mod:`logging` knows.
    """
    normalised = level.strip().upper()
    if normalised not in logging.getLevelNamesMapping():
        raise ConfigError(detail=f"unknown log level {level!r}")

    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "filters": {"request_id": {"()": RequestIdFilter}},
            "formatters": {"default": {"format": LOG_FORMAT, "datefmt": DATE_FORMAT}},
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "stream": "ext://sys.stdout",
                    "formatter": "default",
                    "filters": ["request_id"],
                },
            },
            "loggers": {
                # Named explicitly so uvicorn's own handlers are replaced rather than
                # left in place alongside ours, which would print every line twice.
                "uvicorn": {"level": normalised, "handlers": ["console"], "propagate": False},
                "uvicorn.error": {"level": normalised, "handlers": ["console"], "propagate": False},
                "uvicorn.access": {"level": normalised, "handlers": ["console"], "propagate": False},
                # One INFO line per outbound Gemini call, which duplicates this
                # service's own request logging. google-genai 3.x talks over
                # httpx2/httpcore2, so pinning only the original names left the
                # noise in place; both generations are listed because the test
                # client still uses plain httpx.
                "httpx": {"level": "WARNING"},
                "httpcore": {"level": "WARNING"},
                "httpx2": {"level": "WARNING"},
                "httpcore2": {"level": "WARNING"},
            },
            "root": {"level": normalised, "handlers": ["console"]},
        }
    )
    logging.captureWarnings(capture=True)
