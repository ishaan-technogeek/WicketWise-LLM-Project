"""The /query planner: a direct answer to a direct question.

This planner used to construct five agents inside ``plan()`` - rebuilding two
vector stores, about 66 embedding calls, on every request - and then wrap the
whole body in ``except Exception: return {"error": str(e)}``, which turned every
failure into an HTTP 200 carrying a stack-trace fragment. It now receives the
shared pipeline and lets typed errors reach the single exception handler.
"""

import logging
import sqlite3

from python_backend.agents.budget import Deadline
from python_backend.agents.planner import Planner, PlanResult, SqlPipeline
from python_backend.agents.result_formatting import ResultFormattingAgent
from python_backend.schemas import QueryRequest

__all__ = ["QueryPlanner"]

logger = logging.getLogger(__name__)


class QueryPlanner(Planner):
    """Answers /query: one question, one statement, one answer."""

    def __init__(self, *, pipeline: SqlPipeline, result_formatting: ResultFormattingAgent) -> None:
        """Initialise the planner.

        Args:
            pipeline: The shared selection-to-execution pipeline.
            result_formatting: Writes the user-facing answer.
        """
        self.pipeline = pipeline
        self.result_formatting = result_formatting

    def plan(self, request: QueryRequest, conn: sqlite3.Connection) -> PlanResult:
        """Answer the question.

        Args:
            request: The validated request carrying the question.
            conn: A read-only connection.

        Returns:
            The answer and its row statistics.

        Raises:
            WicketWiseError: On any deliberate failure.
        """
        deadline = Deadline()
        execution = self.pipeline.execute(request.query, conn, deadline=deadline)
        row_count = len(execution.result.rows)
        logger.debug("query answered from %d row(s)", row_count)
        deadline.check("result_formatting")
        summary = self.result_formatting.format_results(
            request.query,
            execution.result.to_dicts(),
            row_count=row_count,
            truncated=execution.result.truncated,
        )
        return PlanResult(summary=summary, row_count=row_count, truncated=execution.result.truncated)
