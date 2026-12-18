"""The /h2h planner: a head-to-head comparison of two entities.

The endpoint existed but the UI never reached it, and the implementation made it
hard to reach: ``user_input.lower().split(" vs ")`` required exactly one " vs "
separator, so "CSK versus MI", "CSK v/s MI" and "CSK vs MI vs RCB" all returned
an error dict - and the ``.lower()`` mangled the names it did parse, so they no
longer matched the data. The request is now structured
(:class:`~python_backend.schemas.H2HRequest`), which deletes the separator
parsing instead of regexing around it.

The two directional passes are kept, because batsman-versus-bowler is not a
symmetric question, but a failing or empty side no longer aborts the request:
"bowler Kallis against batsman Ashwin" legitimately returns nothing, and the old
code threw away the half that worked.
"""

import logging
import sqlite3
from typing import Any

from python_backend.agents.budget import Deadline
from python_backend.agents.planner import Planner, PlanResult, SqlPipeline
from python_backend.agents.result_formatting import ResultFormattingAgent
from python_backend.errors import WicketWiseError
from python_backend.schemas import H2HRequest

__all__ = ["H2HPlanner"]

logger = logging.getLogger(__name__)

COMPARISON_COLUMN = "comparison"
"""Label added to every row naming the direction it came from."""


class H2HPlanner(Planner):
    """Answers /h2h: two entities compared in both directions."""

    def __init__(self, *, pipeline: SqlPipeline, result_formatting: ResultFormattingAgent) -> None:
        """Initialise the planner.

        Args:
            pipeline: The shared selection-to-execution pipeline.
            result_formatting: Writes the user-facing answer.
        """
        self.pipeline = pipeline
        self.result_formatting = result_formatting

    def plan(self, request: H2HRequest, conn: sqlite3.Connection) -> PlanResult:
        """Compare the two entities, tolerating one failing direction.

        Args:
            request: The validated request carrying both entities and whether
                they are players or teams.
            conn: A read-only connection.

        Returns:
            The answer and the combined row statistics of both directions.

        Raises:
            WicketWiseError: If *both* directions failed. The first failure is
                re-raised, so the status code still describes what went wrong.
        """
        rows: list[dict[str, Any]] = []
        truncated = False
        failures: list[WicketWiseError] = []
        # One budget for the whole request: the two directions share it, rather
        # than each being allowed the full worst case in turn.
        deadline = Deadline()

        for first, second in ((request.entity1, request.entity2), (request.entity2, request.entity1)):
            label = f"{first} vs {second}"
            question = self._build_question(first, second, request.compare_by)
            try:
                execution = self.pipeline.execute(question, conn, deadline=deadline)
            except WicketWiseError as error:
                # One direction of a head-to-head can legitimately have no answer.
                logger.warning("head-to-head direction %r failed: %s", label, error.detail or error.message)
                failures.append(error)
                continue
            truncated = truncated or execution.result.truncated
            direction_rows = execution.result.to_dicts()
            logger.debug("direction %r returned %d row(s)", label, len(direction_rows))
            if direction_rows and COMPARISON_COLUMN in direction_rows[0]:
                logger.warning("generated SQL produced a %r column; the direction label replaces it", COMPARISON_COLUMN)
            # The label is applied AFTER **row, so a generated column that happens
            # to be named `comparison` cannot overwrite the only thing telling the
            # formatter which direction a row came from - which would leave both
            # directions indistinguishable and let the prose attribute one
            # entity's figures to the other.
            rows.extend({**row, COMPARISON_COLUMN: label} for row in direction_rows)

        if len(failures) == 2:
            logger.error("both head-to-head directions failed")
            raise failures[0]

        deadline.check("result_formatting")
        summary = self.result_formatting.format_results(
            self._build_question(request.entity1, request.entity2, request.compare_by),
            rows,
            row_count=len(rows),
            truncated=truncated,
        )
        return PlanResult(summary=summary, row_count=len(rows), truncated=truncated)

    @staticmethod
    def _build_question(first: str, second: str, compare_by: str) -> str:
        """Phrase one direction of the comparison as a natural-language question.

        The names are interpolated into a plain string that is later passed as a
        template *value*, never into template source, so a brace in a name
        cannot break prompt construction.

        Args:
            first: The entity taking the active role (batting side).
            second: The entity taking the opposing role (bowling side).
            compare_by: ``"player"`` or ``"team"``.

        Returns:
            The question to send through the pipeline.
        """
        if compare_by == "team":
            return (
                f"Head-to-head record of team {first} against team {second} in the IPL: "
                "matches played, wins, losses and the seasons involved."
            )
        return (
            f"Head-to-head statistics for batsman {first} against bowler {second}: "
            "runs scored, balls faced, dismissals and strike rate in the deliveries they faced each other."
        )
