"""The /what-if planner: real rows first, then a projection from them.

Two things went away here. The regex ``re.search(r"If (.*?) played", user_input)``
extracted a player name that the rest of the method never used, and the
``except Exception: return {"error": str(e)}`` wrapper reported every failure as
a success. The ``finally: if 'conn' in locals()`` dance went too: the connection
now belongs to the request, not to the planner.
"""

import logging
import sqlite3

from python_backend.agents.budget import Deadline
from python_backend.agents.hypothetical_analysis import HypotheticalAnalysisAgent
from python_backend.agents.planner import Planner, PlanResult, SqlPipeline
from python_backend.agents.result_formatting import ResultFormattingAgent
from python_backend.schemas import QueryRequest

__all__ = ["WhatIfPlanner"]

logger = logging.getLogger(__name__)


class WhatIfPlanner(Planner):
    """Answers /what-if: a hypothetical projected from real statistics."""

    def __init__(
        self,
        *,
        pipeline: SqlPipeline,
        hypothetical_analysis: HypotheticalAnalysisAgent,
        result_formatting: ResultFormattingAgent,
    ) -> None:
        """Initialise the planner.

        Args:
            pipeline: The shared selection-to-execution pipeline.
            hypothetical_analysis: Projects the scenario from the real rows.
            result_formatting: Writes the user-facing answer.
        """
        self.pipeline = pipeline
        self.hypothetical_analysis = hypothetical_analysis
        self.result_formatting = result_formatting

    def plan(self, request: QueryRequest, conn: sqlite3.Connection) -> PlanResult:
        """Pull the real data behind the scenario, then project it.

        Args:
            request: The validated request carrying the scenario.
            conn: A read-only connection.

        Returns:
            The answer and its row statistics.

        Raises:
            WicketWiseError: On any deliberate failure.
        """
        deadline = Deadline()
        execution = self.pipeline.execute(request.query, conn, deadline=deadline)
        rows = execution.result.to_dicts()
        row_count = len(execution.result.rows)
        logger.debug("projecting a what-if from %d real row(s)", row_count)
        deadline.check("hypothetical_analysis")
        projection = self.hypothetical_analysis.analyze(rows, request.query)
        deadline.check("result_formatting")
        summary = self.result_formatting.format_results(
            request.query,
            rows,
            row_count=row_count,
            truncated=execution.result.truncated,
            analysis=projection,
        )
        return PlanResult(summary=summary, row_count=row_count, truncated=execution.result.truncated)
