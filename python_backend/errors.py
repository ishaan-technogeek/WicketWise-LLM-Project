"""Application exception hierarchy for the WicketWise backend.

Every failure the backend raises deliberately inherits from
:class:`WicketWiseError`, which carries exactly what the single FastAPI
exception handler needs:

* ``message`` - a curated, client-safe sentence. It never contains generated
  SQL, raw SQLite text, upstream provider payloads or credentials.
* ``code`` / ``http_status`` - the machine-readable code and HTTP status the
  handler renders into an :class:`~python_backend.schemas.ErrorResponse`.
* ``detail`` - optional internal context (the statement that failed, the
  SQLite message, the upstream status). It is logged server-side and MUST NOT
  be serialised into a response body.

Subclasses set ``code``, ``http_status`` and ``default_message`` as class
attributes, so ``raise SqlGuardError()`` already produces a sane client
message. Raises inside an ``except`` block must always chain the cause with
``raise ... from e``.

Example:
    >>> err = SqlGuardError(detail="rejected: DROP TABLE Player")
    >>> err.http_status, err.code
    (400, 'sql_guard')
"""

__all__ = [
    "ConfigError",
    "DatabaseUnavailableError",
    "SchemaError",
    "SqlExecutionError",
    "SqlGenerationError",
    "SqlGuardError",
    "UpstreamLLMError",
    "WicketWiseError",
]


class WicketWiseError(Exception):
    """Base class for every deliberate backend failure.

    Attributes:
        message: Client-safe description of the failure.
        code: Stable machine-readable error code for API clients.
        http_status: HTTP status the API layer should respond with.
        detail: Internal context for logs only; never sent to a client.
    """

    code: str = "internal"
    http_status: int = 500
    default_message: str = "An internal error occurred."

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        http_status: int | None = None,
        detail: str | None = None,
    ) -> None:
        """Initialise the error.

        Args:
            message: Client-safe message. Falls back to ``default_message``
                when omitted or blank.
            code: Overrides the class-level error code.
            http_status: Overrides the class-level HTTP status.
            detail: Internal context for logging. Never returned to clients.
        """
        self.message = (message or "").strip() or type(self).default_message
        if code is not None:
            self.code = code
        if http_status is not None:
            self.http_status = http_status
        self.detail = detail
        super().__init__(self.message)

    def __repr__(self) -> str:
        """Return a debugging representation that excludes ``detail``."""
        return f"{type(self).__name__}(code={self.code!r}, http_status={self.http_status!r}, message={self.message!r})"


class ConfigError(WicketWiseError):
    """The service is misconfigured (missing or invalid settings)."""

    code = "config"
    http_status = 500
    default_message = "The server is misconfigured."


class SqlGuardError(WicketWiseError):
    """A statement was rejected by the read-only SQL guard or the authorizer."""

    code = "sql_guard"
    http_status = 400
    default_message = "That request could not be answered with a read-only query."


class SqlGenerationError(WicketWiseError):
    """The model could not produce a usable SQL statement for the question."""

    code = "sql_generation"
    http_status = 502
    default_message = "Could not turn that question into a database query."


class SqlExecutionError(WicketWiseError):
    """A validated statement failed or timed out while executing."""

    code = "sql_execution"
    http_status = 502
    default_message = "The database query could not be completed."


class UpstreamLLMError(WicketWiseError):
    """The Gemini API failed, timed out or rejected the request."""

    code = "upstream_llm"
    http_status = 502
    default_message = "The language model service is unavailable right now."


class SchemaError(WicketWiseError):
    """The database schema could not be read, or an unknown table was named."""

    code = "schema"
    http_status = 500
    default_message = "The database schema could not be read."


class DatabaseUnavailableError(WicketWiseError):
    """The SQLite database file is missing, unreadable or not a database."""

    code = "database_unavailable"
    http_status = 503
    default_message = "The cricket database is currently unavailable."
