"""Read-only SQLite access for model-generated SQL.

Everything the LLM produces is executed through this module, which applies four
independent layers of defence. Each one is necessary; none is sufficient alone:

1. **Read-only URI** - the file is opened as ``file:<absolute path>?mode=ro``,
   so SQLite refuses writes and, crucially, refuses to *create* a database when
   the path is wrong (the old code silently created an empty one and then blamed
   the model for finding no tables).
2. **Statement guard** - :func:`assert_select_only` requires exactly one
   statement that starts with ``SELECT`` or ``WITH``, with comments stripped and
   DDL/DML keywords rejected.
3. **Authorizer allowlist** - :func:`sqlite3.Connection.set_authorizer` denies
   every action except ``SQLITE_SELECT``, ``SQLITE_READ``, ``SQLITE_FUNCTION``
   and ``SQLITE_RECURSIVE``. This is what actually stops ``ATTACH DATABASE``,
   which a ``mode=ro`` connection otherwise executes happily.
4. **Row cap, byte cap and deadline** - every statement is wrapped in
   ``SELECT * FROM (...) LIMIT ?``, each cell is bounded by
   ``SQLITE_LIMIT_LENGTH`` (``sql_max_cell_bytes``) and the statement is aborted
   by a progress-handler watchdog once ``sql_timeout_ms`` elapses. Without the
   byte cap the other two are not enough: ``SELECT hex(zeroblob(120000000))``
   is one row that completes in a fraction of the deadline and still allocates
   more memory than the whole container has.

An empty result set is a valid answer, not an error: the dataset stops at 2016,
so "no rows" is routine and must not trigger an LLM repair round-trip.

Error contract for callers (the repair loop in particular):

* :class:`~python_backend.errors.SqlGuardError` - rejected by layer 2 or 3.
  Retrying the same statement cannot help.
* :class:`~python_backend.errors.SqlExecutionError` - the watchdog aborted the
  statement. Retrying cannot help either.
* :class:`sqlite3.Error` - a genuine SQL problem (bad column, syntax error).
  It propagates unchanged so the repair loop can feed the message back to the
  model. Callers must convert it to a typed error before it reaches a client;
  SQLite messages disclose real table and column names.
"""

import logging
import re
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from python_backend.config import get_settings
from python_backend.errors import DatabaseUnavailableError, SchemaError, SqlExecutionError, SqlGuardError

__all__ = [
    "ColumnInfo",
    "ForeignKey",
    "SelectResult",
    "assert_select_only",
    "list_tables",
    "read_only_connection",
    "run_select",
    "table_foreign_keys",
    "table_info",
]

logger = logging.getLogger(__name__)

PROGRESS_HANDLER_INSTRUCTIONS = 1000
"""VDBE instructions between watchdog checks. Small enough to abort promptly, large enough to be free."""

_ALLOWED_AUTHORIZER_ACTIONS = frozenset(
    {
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_FUNCTION,
        # Read-only traversal of a recursive CTE. `WITH RECURSIVE ... SELECT` is
        # accepted by the statement guard, so denying this would break valid
        # read-only SQL while blocking nothing a SELECT cannot already do.
        sqlite3.SQLITE_RECURSIVE,
    }
)

_DENIED_SQL_FUNCTIONS = frozenset({"load_extension"})

_INTROSPECTION_PRAGMAS = frozenset({"table_info", "table_xinfo", "foreign_key_list"})
"""Pragmas this module needs. Allowed only inside :func:`_introspection_scope`, never to generated SQL."""

_INTERNAL_TABLE_PREFIX = "sqlite_"
"""Prefix of SQLite's own tables. Readable only inside :func:`_introspection_scope`."""

_ALLOWED_STATEMENT_PREFIXES = frozenset({"SELECT", "WITH"})

_FORBIDDEN_KEYWORDS = frozenset(
    {
        "ALTER",
        "ANALYZE",
        "ATTACH",
        "BEGIN",
        "COMMIT",
        "CREATE",
        "DELETE",
        "DETACH",
        "DROP",
        "GRANT",
        "INSERT",
        "PRAGMA",
        "REINDEX",
        "RELEASE",
        "ROLLBACK",
        "SAVEPOINT",
        "TRUNCATE",
        "UPDATE",
        "VACUUM",
    }
)

_WORD_RE = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")
_PARAMETER_RE = re.compile(r"\?|[:@$][A-Za-z_0-9]+")
_QUOTE_PAIRS = {"'": "'", '"': '"', "`": "`", "[": "]"}


class _ThreadState(threading.local):
    """Per-thread execution state.

    SQLite callbacks fire synchronously on the thread running the statement and
    a connection is used by one thread at a time, so thread-local state is the
    correct scope for both the watchdog deadline and the introspection window.
    """

    deadline: float | None = None
    introspection: bool = False


_state = _ThreadState()


@dataclass(frozen=True)
class SelectResult:
    """The outcome of a capped SELECT.

    Attributes:
        columns: Column names taken from ``cursor.description``.
        rows: Up to ``max_rows`` result rows.
        truncated: Whether the statement had more rows than the cap allowed.
    """

    columns: list[str]
    rows: list[tuple]
    truncated: bool

    def to_dicts(self) -> list[dict]:
        """Return the rows as column-labelled dicts, ready for a prompt or JSON."""
        return [dict(zip(self.columns, row, strict=False)) for row in self.rows]


@dataclass(frozen=True)
class ColumnInfo:
    """One column of a table, as reported by ``pragma_table_info``."""

    name: str
    type: str
    not_null: bool
    primary_key_position: int


@dataclass(frozen=True)
class ForeignKey:
    """One declared foreign key, as reported by ``pragma_foreign_key_list``."""

    column: str
    references_table: str
    references_column: str


def _authorizer(action: int, arg1: str | None, arg2: str | None, _db_name: str | None, _trigger: str | None) -> int:
    """Allow read-only actions and deny everything else.

    Args:
        action: One of the ``sqlite3.SQLITE_*`` action codes.
        arg1: Table name, or pragma name for ``SQLITE_PRAGMA``.
        arg2: Column name, or function name for ``SQLITE_FUNCTION``.
        _db_name: Database name ("main"); unused.
        _trigger: Inner-most trigger or view; unused.

    Returns:
        ``sqlite3.SQLITE_OK`` or ``sqlite3.SQLITE_DENY``.
    """
    if action == sqlite3.SQLITE_READ and (arg1 or "").lower().startswith(_INTERNAL_TABLE_PREFIX):
        # sqlite_master carries the DDL of all 21 tables, including the ones
        # build_schema_context deliberately left out of this question's prompt.
        # Those rows would otherwise flow into the formatter as "result rows",
        # so an injected question could have the whole schema read back to the
        # user. This module's own introspection opens the window explicitly.
        if not _state.introspection:
            logger.warning("sqlite authorizer denied a read of internal table %r", arg1)
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    if action in _ALLOWED_AUTHORIZER_ACTIONS:
        if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() in _DENIED_SQL_FUNCTIONS:
            logger.warning("sqlite authorizer denied function %r", arg2)
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_PRAGMA and _state.introspection and arg1 in _INTROSPECTION_PRAGMAS:
        return sqlite3.SQLITE_OK
    logger.warning("sqlite authorizer denied action=%d target=%r", action, arg1)
    return sqlite3.SQLITE_DENY


def _progress_guard() -> int:
    """Abort the running statement once the thread's deadline has passed."""
    deadline = _state.deadline
    if deadline is not None and time.monotonic() > deadline:
        return 1
    return 0


@contextmanager
def _statement_deadline(timeout_ms: int) -> Iterator[None]:
    """Arm the watchdog for the duration of the block."""
    previous = _state.deadline
    _state.deadline = time.monotonic() + timeout_ms / 1000.0
    try:
        yield
    finally:
        _state.deadline = previous


@contextmanager
def _introspection_scope() -> Iterator[None]:
    """Permit this module's own schema pragmas for the duration of the block."""
    previous = _state.introspection
    _state.introspection = True
    try:
        yield
    finally:
        _state.introspection = previous


def _was_interrupted(error: sqlite3.Error) -> bool:
    """Return whether ``error`` is the watchdog's abort rather than a SQL fault."""
    return getattr(error, "sqlite_errorname", "") == "SQLITE_INTERRUPT"


def _was_unauthorized(error: sqlite3.Error) -> bool:
    """Return whether ``error`` came from the authorizer denying an action.

    Two shapes have to be recognised, because SQLite does not report them the
    same way: a denied *action* raises ``SQLITE_AUTH`` ("not authorized"), while
    a denied *function* raises ``SQLITE_ERROR`` ("not authorized to use
    function: load_extension"). Matching only the first let a denied function
    escape as a bare :class:`sqlite3.Error`, which the repair loop then spent up
    to two Gemini calls trying to fix.
    """
    if getattr(error, "sqlite_errorname", "") == "SQLITE_AUTH":
        return True
    return "not authorized" in str(error).lower()


def _split_statements(sql: str) -> list[tuple[str, str]]:
    """Split ``sql`` on top-level semicolons, stripping comments.

    Quoted strings and quoted identifiers are tracked so a ``;``, ``--`` or
    ``/*`` inside a literal is not mistaken for a separator or a comment.

    Args:
        sql: Raw statement text.

    Returns:
        One ``(text, masked)`` pair per statement. ``text`` is the statement
        with comments removed; ``masked`` additionally has the contents of every
        quoted literal removed, so keyword scanning cannot be fooled by a string
        such as ``'drop table'`` or by a column quoted as ``"delete"``.

    Raises:
        SqlGuardError: If a string literal or block comment is unterminated.
    """
    statements: list[tuple[str, str]] = []
    text: list[str] = []
    masked: list[str] = []
    index = 0
    length = len(sql)

    while index < length:
        char = sql[index]
        following = sql[index + 1] if index + 1 < length else ""

        if char == "-" and following == "-":
            end = sql.find("\n", index)
            index = length if end == -1 else end + 1
            text.append(" ")
            masked.append(" ")
            continue

        if char == "/" and following == "*":
            end = sql.find("*/", index + 2)
            if end == -1:
                raise SqlGuardError(detail="unterminated block comment in generated SQL")
            index = end + 2
            text.append(" ")
            masked.append(" ")
            continue

        if char in _QUOTE_PAIRS:
            closing = _QUOTE_PAIRS[char]
            text.append(char)
            masked.append(char)
            index += 1
            while True:
                if index >= length:
                    raise SqlGuardError(detail="unterminated quoted literal in generated SQL")
                current = sql[index]
                text.append(current)
                index += 1
                if current != closing:
                    continue
                if index < length and sql[index] == closing and closing != "]":
                    # A doubled quote is an escaped quote, not the end of the literal.
                    text.append(closing)
                    index += 1
                    continue
                masked.append(closing)
                break
            continue

        if char == ";":
            statements.append(("".join(text), "".join(masked)))
            text = []
            masked = []
            index += 1
            continue

        text.append(char)
        masked.append(char)
        index += 1

    statements.append(("".join(text), "".join(masked)))
    return statements


def assert_select_only(sql: str) -> str:
    """Validate that ``sql`` is a single read-only statement.

    Args:
        sql: Candidate statement, typically straight from the model.

    Returns:
        The normalised statement: comments stripped, trailing semicolon and
        surrounding whitespace removed. This is the form
        :func:`run_select` wraps, so a trailing ``--`` comment can never
        swallow the injected ``LIMIT``.

    Raises:
        SqlGuardError: If the input is empty, holds more than one statement,
            does not start with ``SELECT`` or ``WITH``, contains a DDL/DML
            keyword or a bind parameter, or has an unterminated literal or
            comment.

    Example:
        >>> assert_select_only("SELECT 1;  -- trailing comment")
        'SELECT 1'
    """
    parsed = [(text.strip(), mask) for text, mask in _split_statements(sql)]
    present = [(text, mask) for text, mask in parsed if text]

    if not present:
        raise SqlGuardError("No query was provided.", detail="empty statement after comment stripping")
    if len(present) > 1:
        raise SqlGuardError(detail=f"expected exactly one statement, found {len(present)}")

    statement, mask = present[0]
    words = [word.upper() for word in _WORD_RE.findall(mask)]
    if not words or words[0] not in _ALLOWED_STATEMENT_PREFIXES:
        raise SqlGuardError(detail=f"statement does not start with SELECT or WITH: {statement[:120]!r}")

    forbidden = sorted(_FORBIDDEN_KEYWORDS.intersection(words))
    if forbidden:
        raise SqlGuardError(detail=f"statement contains forbidden keyword(s): {', '.join(forbidden)}")
    if "SELECT" not in words:
        raise SqlGuardError(detail="WITH clause is not followed by a SELECT")
    if _PARAMETER_RE.search(mask):
        # run_select binds exactly one parameter (the row cap); another marker would
        # shift that binding and fail with a confusing "incorrect number of bindings".
        raise SqlGuardError(detail="statement contains a bind parameter marker")

    return statement


@contextmanager
def read_only_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Open a guarded, read-only connection to the cricket database.

    The connection carries the authorizer allowlist and the watchdog progress
    handler, so even code that bypasses :func:`run_select` cannot write, attach
    or run a pragma through it.

    Args:
        db_path: Overrides ``settings.db_path``. Intended for tests.

    Yields:
        An open :class:`sqlite3.Connection`, closed when the block exits.

    Raises:
        DatabaseUnavailableError: If the file is missing, is not a file, or
            SQLite refuses to open it. The database is never created.
    """
    path = (db_path if db_path is not None else get_settings().db_path).expanduser().resolve()
    if not path.is_file():
        raise DatabaseUnavailableError(detail=f"database file not found: {path}")

    try:
        # as_uri() percent-encodes the path, so spaces and '?' in a directory name
        # cannot be misread as URI syntax. mode=ro also prevents file creation.
        #
        # check_same_thread=False: FastAPI runs a sync dependency and the sync
        # handler it feeds as separate threadpool tasks, which may land on
        # different worker threads. One read-only connection per request is still
        # only ever used by one thread at a time, so the handoff is safe - and the
        # watchdog state is thread-local to whichever thread runs the statement.
        connection = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, check_same_thread=False)
    except sqlite3.Error as error:
        raise DatabaseUnavailableError(detail=f"cannot open {path}: {error}") from error

    try:
        connection.set_authorizer(_authorizer)
        connection.set_progress_handler(_progress_guard, PROGRESS_HANDLER_INSTRUCTIONS)
        # The row cap bounds rows and the watchdog bounds time; neither bounds
        # bytes. SQLite's own default here is 1 GB, so a single generated cell
        # can out-allocate the whole 512 MB instance in a tenth of a second.
        connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, get_settings().sql_max_cell_bytes)
        yield connection
    finally:
        connection.close()


def run_select(connection: sqlite3.Connection, sql: str, *, max_rows: int | None = None) -> SelectResult:
    """Validate and execute a read-only statement under a row cap and a deadline.

    Args:
        connection: A connection from :func:`read_only_connection`.
        sql: Candidate statement, typically straight from the model.
        max_rows: Row cap for this call. Defaults to ``settings.sql_max_rows``.

    Returns:
        A :class:`SelectResult`. ``rows`` is empty - without raising - when the
        statement legitimately matches nothing.

    Raises:
        ValueError: If ``max_rows`` is less than 1.
        SqlGuardError: If the statement fails :func:`assert_select_only` or the
            authorizer denies an action it attempts.
        SqlExecutionError: If the watchdog aborts the statement.
        sqlite3.Error: For a genuine SQL fault, so a repair loop can read the
            message. Never return it to a client verbatim.
    """
    settings = get_settings()
    limit = settings.sql_max_rows if max_rows is None else max_rows
    if limit < 1:
        raise ValueError(f"'max_rows' must be at least 1, got {limit}")

    statement = assert_select_only(sql)
    wrapped = f"SELECT * FROM (\n{statement}\n) LIMIT ?"
    logger.debug("executing capped statement with limit=%d: %s", limit, statement)

    try:
        with _statement_deadline(settings.sql_timeout_ms):
            cursor = connection.execute(wrapped, (limit + 1,))
            fetched = cursor.fetchmany(limit + 1)
    except sqlite3.Error as error:
        if _was_interrupted(error):
            raise SqlExecutionError(
                "That query took too long to run. Please try a narrower question.",
                detail=f"aborted after {settings.sql_timeout_ms} ms: {statement[:200]}",
            ) from error
        if _was_unauthorized(error):
            raise SqlGuardError(detail=f"authorizer denied an action in: {statement[:200]}") from error
        raise

    columns = [description[0] for description in cursor.description or ()]
    truncated = len(fetched) > limit
    rows = [tuple(row) for row in fetched[:limit]]
    logger.debug("statement returned %d row(s), truncated=%s", len(rows), truncated)
    return SelectResult(columns=columns, rows=rows, truncated=truncated)


def list_tables(connection: sqlite3.Connection) -> list[str]:
    """Return the user tables in the database, excluding SQLite internals.

    Args:
        connection: A connection from :func:`read_only_connection`.

    Returns:
        Sorted table names. This is the allowlist every model-chosen table name
        must be checked against before it reaches a pragma call.

    Raises:
        SchemaError: If ``sqlite_master`` cannot be read.
    """
    try:
        # This module's own read of sqlite_master, which the authorizer allows
        # only inside the introspection window - generated SQL gets no such read.
        with _introspection_scope():
            rows = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
    except sqlite3.Error as error:
        raise SchemaError(detail=f"cannot list tables: {error}") from error
    return [row[0] for row in rows]


def _require_known_table(connection: sqlite3.Connection, table: str, known: frozenset[str] | None = None) -> None:
    """Raise unless ``table`` is a real table in this database.

    Args:
        connection: A connection from :func:`read_only_connection`.
        table: The name to check.
        known: An already-computed table set. Passing it avoids a fresh
            ``sqlite_master`` scan per call, which is what turned a five-table
            selection into roughly 13 scans of the same catalogue on a 0.1-CPU
            instance.

    Raises:
        SchemaError: If the name is unknown. Model output must never be
            interpolated into a pragma call without passing through here.
    """
    names = known if known is not None else frozenset(list_tables(connection))
    if table not in names:
        raise SchemaError(detail=f"unknown table requested: {table!r}")


def table_info(connection: sqlite3.Connection, table: str, *, known: frozenset[str] | None = None) -> list[ColumnInfo]:
    """Return full column metadata for ``table``.

    Args:
        connection: A connection from :func:`read_only_connection`.
        table: Table name. Must appear in :func:`list_tables`.
        known: An already-computed table set, to skip re-listing the catalogue.

    Returns:
        One :class:`ColumnInfo` per column, in declaration order.

    Raises:
        SchemaError: If the table is unknown or the pragma fails.
    """
    _require_known_table(connection, table, known)
    try:
        with _introspection_scope():
            rows = connection.execute(
                'SELECT name, type, "notnull", pk FROM pragma_table_info(?)',
                (table,),
            ).fetchall()
    except sqlite3.Error as error:
        raise SchemaError(detail=f"cannot read columns of {table!r}: {error}") from error
    return [
        ColumnInfo(name=name, type=(column_type or ""), not_null=bool(not_null), primary_key_position=int(pk or 0))
        for name, column_type, not_null, pk in rows
    ]


def table_foreign_keys(
    connection: sqlite3.Connection, table: str, *, known: frozenset[str] | None = None
) -> list[ForeignKey]:
    """Return the declared foreign keys of ``table``.

    Args:
        connection: A connection from :func:`read_only_connection`.
        table: Table name. Must appear in :func:`list_tables`.
        known: An already-computed table set, to skip re-listing the catalogue.

    Returns:
        One :class:`ForeignKey` per declared relationship. Rows whose target
        column is undeclared (an implicit primary-key reference) are kept with
        an empty ``references_column``.

    Raises:
        SchemaError: If the table is unknown or the pragma fails.
    """
    _require_known_table(connection, table, known)
    try:
        with _introspection_scope():
            rows = connection.execute(
                'SELECT "from", "table", "to" FROM pragma_foreign_key_list(?)',
                (table,),
            ).fetchall()
    except sqlite3.Error as error:
        raise SchemaError(detail=f"cannot read foreign keys of {table!r}: {error}") from error
    return [
        ForeignKey(column=column, references_table=target_table, references_column=target_column or "")
        for column, target_table, target_column in rows
    ]
