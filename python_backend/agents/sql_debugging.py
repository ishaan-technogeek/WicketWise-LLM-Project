"""Execution of generated SQL, with a bounded repair loop.

The previous loop could essentially never succeed. Its prompt asked the model to
"identify and explain the likely cause" and then "suggest a corrected SQL
query", and ``_strip_markdown`` deleted the fence markers while keeping the
explanation, so the "corrected" string was English prose with SQL embedded in
it. That blob went straight to ``cursor.execute``, failed with a new syntax
error, and the next attempt was fed something worse - while the original,
possibly nearly-correct statement was discarded.

Four changes make the loop meaningful:

* The prompt demands the corrected statement and nothing else, and
  :func:`~python_backend.agents.text_to_sql.extract_sql` *captures* the fenced
  block instead of deleting fences.
* Every candidate - generated or repaired - goes through
  :func:`~python_backend.db.assert_select_only`, and a repair candidate that
  fails the guard is discarded in favour of the original statement rather than
  replacing it.
* Execution goes through :func:`~python_backend.db.run_select`, so the row cap,
  truncation flag, column labels and timeout watchdog all apply.
* An empty result set is a valid answer. The old ``if not results: raise
  sqlite3.Error("No rows returned")`` is gone, so a question whose honest answer
  is "no matching data" no longer burns two repair round trips and then fails.
  The loop retries genuine :class:`sqlite3.Error` only.
"""

import logging
import sqlite3
from dataclasses import dataclass

from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from python_backend.agents.budget import Deadline
from python_backend.agents.text_to_sql import extract_sql
from python_backend.db import SelectResult, assert_select_only, run_select
from python_backend.errors import SqlGenerationError, SqlGuardError
from python_backend.llm import DATA_BLOCK_RULES, invoke_text

__all__ = ["ExecutedQuery", "SQLDebuggingAgent"]

logger = logging.getLogger(__name__)

GIVE_UP_SENTINEL = "ERROR"
"""Reply that means the model cannot repair the statement. Checked case-insensitively."""

SQL_REPAIR_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You repair SQLite SELECT statements for a read-only IPL cricket database.\n\n"
            # This prompt is fed the generated statement, which routinely embeds
            # user text the generator copied into a string literal
            # (WHERE Player_Name = '<user text>'), so it needs the same framing
            # as every other agent prompt.
            "{data_rules}\n\n"
            "Database schema, authoritative - these are the only tables and columns that exist:\n"
            "{schema}\n\n"
            "Guidelines:\n"
            "- Reply with the corrected statement and nothing else: one SQLite statement starting with "
            "SELECT or WITH, no explanation, no commentary, no markdown fences.\n"
            "- Keep the original intent. Change only what the error requires.\n"
            "- Use only the tables and columns in the schema above, with the exact casing shown there.\n"
            "- Correct misspelled player, team, venue and column names using the schema.\n"
            f"- If you cannot produce a corrected statement, reply with exactly {GIVE_UP_SENTINEL}.",
        ),
        (
            "human",
            "Statement that failed:\n{sql}\n\nSQLite reported:\n{error}\n\nCorrected statement:",
        ),
    ]
).partial(data_rules=DATA_BLOCK_RULES)
"""Fixed template. The statement and the SQLite message are values, so braces in them are harmless."""


@dataclass(frozen=True)
class ExecutedQuery:
    """A statement that ran successfully, with its result.

    Attributes:
        sql: The statement that actually executed, after any repair. This is the
            normalised form the guard returned, not the raw model reply.
        result: Labelled columns, capped rows and the truncation flag.
    """

    sql: str
    result: SelectResult


class SQLDebuggingAgent:
    """Runs a candidate statement, repairing it a bounded number of times."""

    def __init__(self, llm: BaseChatModel, attempts: int) -> None:
        """Initialise the agent.

        Args:
            llm: A deterministic chat client, normally from
                :func:`~python_backend.llm.repair_chat_model` so that client
                retries and this loop do not multiply.
            attempts: Repair attempts after the first failure, from
                ``settings.sql_repair_attempts``. ``0`` disables repair.

        Raises:
            ValueError: If ``attempts`` is negative.
        """
        if attempts < 0:
            raise ValueError(f"'attempts' must be zero or more, got {attempts}")
        self.llm = llm
        self.attempts = attempts
        self._chain = SQL_REPAIR_PROMPT | llm | StrOutputParser()

    def debug_sql(
        self,
        sql_query: str,
        connection: sqlite3.Connection,
        schema_text: str,
        *,
        deadline: Deadline | None = None,
    ) -> ExecutedQuery:
        """Execute ``sql_query``, repairing it on genuine SQL errors.

        Args:
            sql_query: Candidate statement from
                :meth:`~python_backend.agents.text_to_sql.TextToSQLAgent.generate_sql`.
            connection: A connection from
                :func:`~python_backend.db.read_only_connection`.
            schema_text: Rendered schema, shown to the model when repairing.
            deadline: The request's wall-clock budget. Checked before each
                repair call, so a request that has already spent its time stops
                buying more round trips instead of adding two.

        Returns:
            The statement that ran and its result. ``result.rows`` may be empty:
            the dataset ends in 2016, so "no rows" is a routine answer.

        Raises:
            SqlGuardError: If the *generated* statement is not a single
                read-only SELECT. Repair cannot fix a guard rejection, so it is
                not retried.
            SqlExecutionError: If the watchdog aborts the statement or the
                request budget runs out before a repair.
            UpstreamLLMError: If a repair call fails.
            SqlGenerationError: If every attempt failed with a SQL error. The
                SQLite message is kept in ``detail`` for the logs only; it names
                real tables and columns.
        """
        original = sql_query
        candidate = sql_query
        last_error: sqlite3.Error | None = None

        for attempt in range(self.attempts + 1):
            try:
                statement = assert_select_only(candidate)
            except SqlGuardError:
                if candidate == original:
                    # The model's own output is not read-only SQL. Nothing to repair.
                    raise
                logger.warning("repair candidate rejected by the SQL guard; keeping the original statement")
                candidate = original
                continue

            try:
                result = run_select(connection, statement)
            except sqlite3.Error as error:
                # Guard rejections and watchdog aborts arrive as WicketWiseError and
                # are deliberately not caught here: only a genuine SQL fault - a bad
                # column, a syntax error - is worth another model round trip.
                last_error = error
                logger.info("attempt %d/%d failed: %s", attempt + 1, self.attempts + 1, error)
                if attempt == self.attempts:
                    break
                if deadline is not None:
                    deadline.check("sql_repair")
                repaired = self._repair(statement, error, schema_text)
                if repaired is None:
                    break
                candidate = repaired
                continue

            logger.debug("statement succeeded on attempt %d with %d row(s)", attempt + 1, len(result.rows))
            return ExecutedQuery(sql=statement, result=result)

        raise SqlGenerationError(
            detail=f"statement failed after {self.attempts + 1} attempt(s): {last_error}; last sql={candidate[:300]!r}"
        ) from last_error

    def _repair(self, statement: str, error: sqlite3.Error, schema_text: str) -> str | None:
        """Ask the model for a corrected statement.

        Args:
            statement: The statement that failed.
            error: The SQLite error it raised.
            schema_text: Rendered schema.

        Returns:
            The corrected statement, or ``None`` when the model declines or
            returns nothing usable.

        Raises:
            UpstreamLLMError: If the model call fails.
        """
        reply = invoke_text(
            self._chain,
            {"schema": schema_text, "sql": statement, "error": str(error)},
            stage="sql_repair",
        )
        if reply.strip().upper() == GIVE_UP_SENTINEL:
            logger.info("model declined to repair the statement")
            return None
        # extract_sql, shared with the generator, so the two cannot drift apart
        # in how they read a reply.
        repaired = extract_sql(reply)
        if not repaired:
            logger.warning("repair reply contained no statement")
            return None
        logger.debug("repair candidate: %s", repaired)
        return repaired
