"""Request-scoped dependencies and the process-wide application state.

This module is the seam. Everything a handler needs - the planner for its
endpoint, a read-only database connection, a concurrency slot, the optional
shared-secret check - arrives through ``Depends``, so a test can replace any one
of them with ``app.dependency_overrides`` instead of monkey-patching module
globals. That is only possible because nothing here is constructed at import
time: :class:`AppState` is built by the application lifespan and the planners
themselves are built on first use.

Why the planners are built lazily rather than in the lifespan handler: the two
few-shot indexes cost ~111 embedding calls when no dump is cached, and the
deploy target sleeps after 15 minutes of inactivity. Paying for them during
startup would mean every wake-up blocks the platform health check behind two
round trips to Gemini, and a container with a dummy key could not even report
``/health``. :meth:`AppState.planner` therefore builds the whole object graph
once, on the first request that needs it, under a lock so that concurrent
requests wait rather than build it twice.
"""

import asyncio
import hmac
import logging
import sqlite3
import threading
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import dataclass, field
from typing import Annotated, Any

from fastapi import Depends, Header, Request

from python_backend.agents import Planner
from python_backend.config import get_settings
from python_backend.db import read_only_connection
from python_backend.errors import ConfigError, WicketWiseError

__all__ = [
    "H2H_PLANNER",
    "PLANNER_NAMES",
    "QUERY_PLANNER",
    "STATE_ATTRIBUTE",
    "SUMMARY_PLANNER",
    "WHAT_IF_PLANNER",
    "AppState",
    "get_app_state",
    "get_connection",
    "get_planner",
    "pipeline_slot",
    "require_api_key",
]

logger = logging.getLogger(__name__)

SUMMARY_PLANNER = "summary"
QUERY_PLANNER = "query"
H2H_PLANNER = "h2h"
WHAT_IF_PLANNER = "what_if"

PLANNER_NAMES = frozenset({SUMMARY_PLANNER, QUERY_PLANNER, H2H_PLANNER, WHAT_IF_PLANNER})
"""The registry keys :meth:`AppState.planner` accepts. Also the keys tests populate."""

STATE_ATTRIBUTE = "wicketwise"
"""Attribute on ``app.state`` holding the :class:`AppState` for this process."""

UNAUTHORIZED_CODE = "unauthorized"
"""Error code returned when the shared secret is required and does not match."""


@dataclass
class AppState:
    """Everything built once per process and shared by every request.

    Attributes:
        planners: Planner by endpoint name, keyed by the constants in
            :data:`PLANNER_NAMES`. Empty in the real application until the first
            request fills it through ``factory``; a test populates it directly
            with fakes and leaves ``factory`` unset.
        semaphore: Caps how many planner pipelines run at once, so a small
            container cannot be pushed into swap by concurrent LLM round trips.
        factory: Builds the planner registry on first use. ``None`` means
            ``planners`` is already complete, which is how tests inject fakes.
    """

    planners: dict[str, Planner]
    semaphore: asyncio.Semaphore
    factory: Callable[[], dict[str, Planner]] | None = None
    _build_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def planner(self, name: str) -> Planner:
        """Return the planner registered under ``name``, building the registry if needed.

        The lock is a :class:`threading.Lock` rather than an
        :class:`asyncio.Lock` on purpose: this runs in the threadpool, called
        from a synchronous dependency, and a build involves blocking HTTP calls
        to the embedding API.

        Args:
            name: One of :data:`PLANNER_NAMES`.

        Returns:
            The planner for that endpoint.

        Raises:
            ConfigError: If no planner is registered under ``name``.
            WicketWiseError: Whatever the first build raises - typically
                :class:`~python_backend.errors.UpstreamLLMError` when the
                embedding API is unreachable. A failed build leaves the registry
                empty, so the next request retries instead of inheriting a
                half-built graph.
        """
        with self._build_lock:
            if not self.planners and self.factory is not None:
                logger.info("building the planner graph on first use")
                self.planners = self.factory()
            planner = self.planners.get(name)
        if planner is None:
            raise ConfigError(detail=f"no planner registered under {name!r}")
        return planner


def get_app_state(request: Request) -> AppState:
    """Return the :class:`AppState` the lifespan handler stored on the app.

    Args:
        request: The incoming request, used only to reach ``request.app.state``.

    Returns:
        The process-wide state.

    Raises:
        ConfigError: If the lifespan handler has not run. ``TestClient(app)``
            used without its context manager is the usual cause.
    """
    state = getattr(request.app.state, STATE_ATTRIBUTE, None)
    if state is None:
        raise ConfigError(detail="application state is missing; the lifespan handler did not run")
    return state


class _DeferredPlanner(Planner):
    """A planner handle that resolves the real planner when it is first used.

    The indirection exists for one measured reason: FastAPI solves a route's
    dependencies *before* it validates the request body, so a dependency that
    looked the planner up eagerly would build the whole agent graph - roughly 111
    embedding calls on a cold process - for a request that is about to be
    rejected with 422. Resolving inside :meth:`plan` moves the build strictly
    after validation, which is what keeps an empty or oversized question free of
    LLM cost on an instance that has just woken from sleep.

    It is otherwise transparent: the route receives a :class:`Planner`, and the
    first call forwards to the registered one.
    """

    __slots__ = ("_name", "_state")

    def __init__(self, state: AppState, name: str) -> None:
        """Bind the handle to one process state and one endpoint name.

        Args:
            state: The process-wide state holding the registry.
            name: One of :data:`PLANNER_NAMES`.
        """
        self._state = state
        self._name = name

    def plan(self, request: Any, conn: sqlite3.Connection) -> Any:
        """Resolve the planner for this endpoint and delegate to it.

        Args:
            request: The validated request model.
            conn: A read-only connection owned by the request.

        Returns:
            The planner's :class:`~python_backend.agents.PlanResult`.

        Raises:
            WicketWiseError: From the first build, or from the planner itself.
        """
        return self._state.planner(self._name).plan(request, conn)

    def __repr__(self) -> str:
        """Return a representation naming the endpoint this handle serves."""
        return f"{type(self).__name__}(name={self._name!r})"


def get_planner(name: str) -> Callable[..., Planner]:
    """Return a dependency that provides the planner for one endpoint.

    Args:
        name: One of :data:`PLANNER_NAMES`.

    Returns:
        A callable for ``Depends`` that yields a :class:`Planner` for ``name``.
        It is a :class:`_DeferredPlanner`, so the registry is read - and built,
        if this is the first use - when the handler calls ``plan``, not while
        dependencies are being solved.

    Raises:
        ValueError: If ``name`` is not a known planner. This fires at import
            time, when the routes are declared, so a typo is a boot failure
            rather than a 500 on one endpoint.
    """
    if name not in PLANNER_NAMES:
        raise ValueError(f"'name' must be one of {sorted(PLANNER_NAMES)}, got {name!r}")

    def provide_planner(state: Annotated[AppState, Depends(get_app_state)]) -> Planner:
        return _DeferredPlanner(state, name)

    return provide_planner


async def pipeline_slot(state: Annotated[AppState, Depends(get_app_state)]) -> AsyncIterator[None]:
    """Hold one concurrency slot for the lifetime of the request.

    This is how a synchronous handler gets an asynchronous semaphore: the
    dependency is awaited on the event loop before the handler is dispatched to
    the threadpool and released after the response is produced, so the slot
    covers the whole planner call without the handler having to await anything.

    Args:
        state: The process-wide state, for its semaphore.

    Yields:
        Nothing; the slot is the point.
    """
    async with state.semaphore:
        yield


def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None:
    """Enforce the optional shared secret.

    A no-op when ``API_SHARED_SECRET`` is unset, so local development and the
    test suite need no secret at all. When it is set, every request must present
    it in the ``x-api-key`` header - the Next.js server actions are the only
    intended caller, and they send it from the server side.

    Args:
        x_api_key: The ``x-api-key`` request header, if present.

    Raises:
        WicketWiseError: With status 401 when a secret is configured and the
            header is absent or does not match. The comparison is constant-time
            and neither the expected nor the supplied value is ever logged.
    """
    secret = get_settings().api_shared_secret
    if secret is None:
        return
    supplied = (x_api_key or "").encode("utf-8")
    expected = secret.get_secret_value().encode("utf-8")
    if not hmac.compare_digest(supplied, expected):
        logger.warning("rejected a request with a missing or invalid x-api-key header")
        raise WicketWiseError(
            "A valid x-api-key header is required.",
            code=UNAUTHORIZED_CODE,
            http_status=401,
            detail="x-api-key absent or did not match API_SHARED_SECRET",
        )


def get_connection() -> Iterator[sqlite3.Connection]:
    """Yield a guarded, read-only database connection for one request.

    The connection carries the authorizer allowlist and the statement watchdog,
    and is closed when the response has been produced. One connection per
    request keeps a slow query from blocking an unrelated one.

    Yields:
        An open read-only connection.

    Raises:
        DatabaseUnavailableError: If the database file is missing or unreadable,
            which the API layer renders as 503.
    """
    with read_only_connection() as connection:
        yield connection
