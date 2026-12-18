"""The per-request wall-clock budget shared by the pipeline and the repair loop.

Its own module rather than a name in :mod:`python_backend.agents.planner`
because both the pipeline and
:class:`~python_backend.agents.sql_debugging.SQLDebuggingAgent` check it, and
the pipeline already imports the debugging agent - putting the class in either
one would make the pair import each other.

Nothing else bounds a request end to end. ``/h2h`` runs two directions
sequentially, each costing table selection, SQL generation and up to
``sql_repair_attempts`` repairs, plus one formatting call for the pair - up to
nine Gemini calls at ``llm_timeout_s`` each, a worst case past four minutes.
The handlers are synchronous ``def``, so a client that gives up does not cancel
the threadpool work, and :func:`~python_backend.deps.pipeline_slot` holds its
semaphore slot until the handler returns: with ``MAX_CONCURRENT_PIPELINES=2``,
two abandoned ``/h2h`` requests would occupy the whole instance for minutes.
"""

import logging
import time

from python_backend.config import get_settings
from python_backend.errors import SqlExecutionError

__all__ = ["Deadline"]

logger = logging.getLogger(__name__)


class Deadline:
    """A wall-clock budget for one request, checked between model calls.

    A planner creates one at the top of ``plan()`` and the same instance covers
    every call it makes, so the two ``/h2h`` directions *share* the budget rather
    than each getting their own.

    The check happens before a call, never during it, so this bounds how many
    calls a request may *start*, not how long the last one runs. The worst case
    is therefore the budget plus one call's full transport budget -
    ``(llm_max_retries + 1) * llm_timeout_s``, 90 s on the defaults - so 55 s
    here is not a promise to answer within the frontend's 90 s abort. It is the
    bound that matters for the server: ``/h2h`` went from nine sequential Gemini
    calls, well past four minutes, to at most two or three, and the concurrency
    slot is released at the check rather than held for the calls it prevented.
    """

    __slots__ = ("_budget_s", "_expires_at")

    def __init__(self, budget_s: float | None = None) -> None:
        """Start the clock.

        Args:
            budget_s: Seconds allowed. Defaults to ``settings.request_budget_s``.
        """
        self._budget_s = get_settings().request_budget_s if budget_s is None else budget_s
        self._expires_at = time.monotonic() + self._budget_s

    @property
    def remaining_s(self) -> float:
        """Return the seconds left, which goes negative once the budget is spent."""
        return self._expires_at - time.monotonic()

    def check(self, stage: str) -> None:
        """Raise if the budget is spent, naming the stage that would have run next.

        Args:
            stage: Short pipeline stage name, for the log line and the error
                detail - for example ``"sql_generation"``.

        Raises:
            SqlExecutionError: If the budget is exhausted. Raised *before* the
                call rather than after it, so the concurrency slot is released
                while the calls it saved would still have been running.
        """
        if self.remaining_s > 0:
            return
        logger.warning("request budget of %.1fs exhausted before stage=%s", self._budget_s, stage)
        raise SqlExecutionError(
            "That question took too long to answer. Please try a narrower question.",
            detail=f"request budget of {self._budget_s:.1f}s exhausted before stage={stage}",
        )
