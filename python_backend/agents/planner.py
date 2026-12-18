"""The one planner contract, and the pipeline all four planners share.

Four ``Planner`` classes used to exist: this module's, plus a three-line
copy-paste in ``summary_planner``, ``h2h_planner`` and ``query_planner`` - each
with the weaker ``-> dict`` return type, and one of them sitting *above* its own
imports. ``isinstance(x, Planner)`` was therefore meaningless across modules and
a change to the base contract silently reached one subclass. There is now
exactly one :class:`Planner`, and every planner imports it from here.

:class:`SqlPipeline` is the other half of the deduplication. The four planners
ran the same five steps with four copies of the same schema-building loop and
four sets of agents constructed per request. The steps now live here once, the
agents are injected once, and each planner is reduced to the part that is
actually specific to it.

Planners raise :class:`~python_backend.errors.WicketWiseError` subclasses. None
of them returns ``{"error": ...}``: an HTTP-200 body carrying an error field
made every failure look like a success to the frontend, and lost the status
code that said what kind of failure it was.
"""

import logging
import sqlite3
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from python_backend.agents.budget import Deadline
from python_backend.agents.dataset_selection import DatasetSelectionAgent
from python_backend.agents.schema_cleaning import SchemaCleaningAgent
from python_backend.agents.sql_debugging import ExecutedQuery, SQLDebuggingAgent
from python_backend.agents.text_to_sql import TextToSQLAgent
from python_backend.db import list_tables
from python_backend.errors import SqlGenerationError
from python_backend.schema_context import build_schema_context

__all__ = ["PlanResult", "Planner", "SqlPipeline"]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PlanResult:
    """What a planner returns. Mirrors the fields of
    :class:`~python_backend.schemas.AnswerResponse`.

    Attributes:
        summary: The prose answer.
        row_count: Rows the underlying query returned, after the row cap.
        truncated: Whether the row cap discarded further rows.
    """

    summary: str
    row_count: int
    truncated: bool


class Planner(ABC):
    """A request-to-answer pipeline for one endpoint."""

    @abstractmethod
    def plan(self, request: Any, conn: sqlite3.Connection) -> PlanResult:
        """Answer ``request`` using ``conn``.

        Args:
            request: The validated request model for this endpoint -
                :class:`~python_backend.schemas.QueryRequest` for three of the
                four planners, :class:`~python_backend.schemas.H2HRequest` for
                the head-to-head one.
            conn: A read-only connection from
                :func:`~python_backend.db.read_only_connection`. Planners never
                open their own: the connection's lifetime belongs to the request.

        Returns:
            The answer and its row statistics.

        Raises:
            WicketWiseError: On any deliberate failure. Never returns an error
                dict.
        """


class SqlPipeline:
    """Table selection, schema rendering, SQL generation and guarded execution."""

    def __init__(
        self,
        *,
        dataset_selection: DatasetSelectionAgent,
        schema_cleaning: SchemaCleaningAgent,
        text_to_sql: TextToSQLAgent,
        sql_debugging: SQLDebuggingAgent,
    ) -> None:
        """Initialise the pipeline with one shared set of agents.

        Args:
            dataset_selection: Chooses the tables.
            schema_cleaning: Canonicalises the chosen names.
            text_to_sql: Generates the statement.
            sql_debugging: Guards, executes and repairs it.
        """
        self.dataset_selection = dataset_selection
        self.schema_cleaning = schema_cleaning
        self.text_to_sql = text_to_sql
        self.sql_debugging = sql_debugging

    def execute(
        self,
        question: str,
        connection: sqlite3.Connection,
        *,
        entity: str | None = None,
        deadline: Deadline | None = None,
    ) -> ExecutedQuery:
        """Answer one question with one executed statement.

        Args:
            question: The question to answer, verbatim. Role and intent words
                steer retrieval, so callers must not reduce it to a bare name.
            connection: A read-only connection.
            entity: Optional player or team name for the generator's entity slot.
            deadline: The request's wall-clock budget, checked before each model
                call. ``None`` starts a fresh one, so a direct caller is bounded
                too; ``/h2h`` passes one instance so both directions share it.

        Returns:
            The statement that ran and its labelled result.

        Raises:
            SqlGenerationError: If no table the model named exists, or it
                produced no statement, or every attempt failed.
            SqlGuardError: If the generated statement is not read-only SQL.
            SqlExecutionError: If the watchdog aborted the statement or the
                request budget ran out.
            UpstreamLLMError: If a model call fails.
            SchemaError: If the schema cannot be read.
        """
        budget = deadline if deadline is not None else Deadline()
        # One catalogue scan per request: list_tables is a full sqlite_master
        # query, and the selection agent and the schema builder both need it.
        known = frozenset(list_tables(connection))

        budget.check("table_selection")
        selected = self.dataset_selection.select_dataset(question, connection, known=known)
        cleaned = self.schema_cleaning.clean_tables(selected, known)
        schema = build_schema_context(connection, cleaned, known=known)
        if not schema:
            # The names are computed here, not read off schema.dropped:
            # clean_tables has already discarded everything unresolvable, so
            # schema.dropped is empty in exactly the case this message explains.
            unresolved = sorted(set(selected) - set(cleaned))
            raise SqlGenerationError(
                detail=(
                    f"no requested table exists; model named {selected!r}, "
                    f"unresolved {unresolved!r}, dropped {schema.dropped!r}"
                )
            )

        schema_text = schema.render()
        logger.debug("schema context for this question:\n%s", schema_text)
        budget.check("sql_generation")
        statement = self.text_to_sql.generate_sql(question, schema_text, entity=entity)
        if not statement:
            raise SqlGenerationError(detail="model returned no statement for the question")
        return self.sql_debugging.debug_sql(statement, connection, schema_text, deadline=budget)
