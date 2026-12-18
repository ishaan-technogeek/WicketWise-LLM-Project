"""The composition root: the FastAPI application, its lifespan and its routes.

Everything the service needs is built here and nowhere else. The module itself
is inert - importing it opens no database, builds no LLM client, embeds no
document and touches no network - so ``import python_backend.main`` is safe in a
test, in a linter and in a container that has no API key. Construction happens
in :func:`lifespan`, which runs when the server actually starts.

Three properties this module is responsible for:

* **No raw failure text ever reaches a client.** Exactly three exception
  handlers plus two middlewares produce every error body, and all of them return
  the same :class:`~python_backend.schemas.ErrorResponse` shape - a curated
  message, a stable code and the request id. Generated SQL, SQLite messages,
  provider payloads and tracebacks go to the log and only to the log.
* **An oversized body is refused before it is read.**
  :class:`BodySizeLimitMiddleware` is the outermost layer, because FastAPI
  otherwise buffers and parses the whole body before authentication runs.
* **A failed request never returns 200.** Planners raise; nothing in this layer
  turns an exception into a successful-looking body.
* **Correlation.** Every response carries ``X-Request-ID``; the same id appears
  in every error body and in every log line emitted while serving that request.

Run it from the repository root, where the package is importable::

    uvicorn python_backend.main:app --host 0.0.0.0 --port 8000 --workers 1
"""

import asyncio
import logging
import re
import sqlite3
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from python_backend import __version__
from python_backend.agents import (
    DatasetSelectionAgent,
    H2HPlanner,
    HypotheticalAnalysisAgent,
    Planner,
    QueryPlanner,
    ResultFormattingAgent,
    SchemaCleaningAgent,
    SQLDebuggingAgent,
    SqlPipeline,
    SummaryPlanner,
    TextToSQLAgent,
    WhatIfPlanner,
)
from python_backend.config import Settings, get_settings
from python_backend.db import list_tables, read_only_connection
from python_backend.deps import (
    H2H_PLANNER,
    QUERY_PLANNER,
    STATE_ATTRIBUTE,
    SUMMARY_PLANNER,
    WHAT_IF_PLANNER,
    AppState,
    get_connection,
    get_planner,
    pipeline_slot,
    require_api_key,
)
from python_backend.errors import (
    ConfigError,
    DatabaseUnavailableError,
    UpstreamLLMError,
    WicketWiseError,
)
from python_backend.logging_config import (
    REQUEST_ID_HEADER,
    UNSET_REQUEST_ID,
    bind_request_id,
    configure_logging,
    get_request_id,
    new_request_id,
    reset_request_id,
)
from python_backend.schemas import (
    AnswerResponse,
    ErrorResponse,
    H2HRequest,
    HealthResponse,
    QueryRequest,
)

__all__ = ["BodySizeLimitMiddleware", "app", "create_app", "lifespan", "router"]

logger = logging.getLogger(__name__)

APP_TITLE = "WicketWise API"
APP_SUMMARY = "Natural-language questions about IPL cricket data, answered with generated read-only SQL."

OK_STATUS = "ok"
"""Value reported by ``/health`` for both ``status`` and ``database`` when healthy."""

INTERNAL_CODE = "internal"
"""Error code for anything this layer did not anticipate."""

VALIDATION_CODE = "validation"
"""Error code for a request body FastAPI rejected."""

PAYLOAD_TOO_LARGE_CODE = "payload_too_large"
"""Error code for a request body rejected before it was read."""

INTERNAL_MESSAGE = "An internal error occurred."
"""The only message an unanticipated failure may show a client."""

EXPECTED_TABLES = frozenset(
    {
        "Ball_by_Ball",
        "Batsman_Scored",
        "Match",
        "Player",
        "Player_Match",
        "Season",
        "Team",
        "Wicket_Taken",
    }
)
"""Tables the generated SQL relies on. A snapshot without them is not servable.

Deliberately a core subset rather than all 21 user tables: the check must fail
on "the wrong file is mounted" or "the image shipped an empty database" without
failing on a future snapshot that drops a lookup table nothing queries.
"""

_SAFE_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
"""Shape an inbound ``X-Request-ID`` must have to be trusted.

An id is echoed into logs, so an unconstrained header value would let a caller
inject newlines and forge log lines. Anything that does not match is replaced
with a fresh id rather than rejected - correlation is a convenience, not a
contract.
"""

_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorResponse, "description": "The question could not be answered with a read-only query."},
    401: {"model": ErrorResponse, "description": "The x-api-key header is missing or wrong."},
    413: {"model": ErrorResponse, "description": "The request body is larger than MAX_REQUEST_BYTES."},
    422: {"model": ErrorResponse, "description": "The request body failed validation."},
    500: {"model": ErrorResponse, "description": "Unexpected server error."},
    502: {"model": ErrorResponse, "description": "The language model or the generated query failed."},
    503: {"model": ErrorResponse, "description": "The cricket database is unavailable."},
}
"""The error map every analysis route publishes, so the OpenAPI schema matches reality."""

router = APIRouter()


# --- error rendering ---------------------------------------------------------


def _request_id_of(request: Request) -> str:
    """Return the id bound to this request, falling back to a fresh one.

    The id is read from the request scope rather than the context variable
    because Starlette's outermost error handler runs after the middleware that
    bound the variable has already unwound.

    Args:
        request: The request being answered.

    Returns:
        The correlation id for this request.
    """
    request_id = getattr(request.state, "request_id", None)
    if isinstance(request_id, str) and request_id:
        return request_id
    current = get_request_id()
    return current if current != UNSET_REQUEST_ID else new_request_id()


def _error_response(*, status: int, detail: str, code: str, request_id: str) -> JSONResponse:
    """Render one error body in the single shape every failure uses.

    Args:
        status: HTTP status to return.
        detail: Client-safe message. Never internal context.
        code: Stable machine-readable error code.
        request_id: Correlation id, also set as the response header.

    Returns:
        The JSON response.
    """
    body = ErrorResponse(detail=detail, code=code, request_id=request_id)
    return JSONResponse(
        status_code=status,
        content=body.model_dump(),
        headers={REQUEST_ID_HEADER: request_id},
    )


def _internal_error_response(request: Request, error: BaseException) -> JSONResponse:
    """Log an unanticipated failure in full and return a generic 500 body.

    This is the only place an unknown exception becomes a response, and it is
    reached from two directions - the request middleware (which runs even when
    ``debug`` is on, where Starlette would otherwise render the traceback into
    the body) and the registered catch-all handler. Both share this function so
    the sanitised shape cannot drift between them.

    Args:
        request: The request being answered.
        error: The exception to log. It is never serialised.

    Returns:
        A 500 response carrying only the generic message and the request id.
    """
    request_id = _request_id_of(request)
    logger.exception(
        "unhandled error serving %s %s request_id=%s",
        request.method,
        request.url.path,
        request_id,
        exc_info=error,
    )
    return _error_response(status=500, detail=INTERNAL_MESSAGE, code=INTERNAL_CODE, request_id=request_id)


async def handle_wicketwise_error(request: Request, error: Exception) -> JSONResponse:
    """Map a deliberate backend failure onto its status code and code.

    ``error.message`` is written by the raising module for exactly this purpose;
    ``error.detail`` carries the statement, the SQLite text or the upstream
    status and is logged here and never serialised.

    Args:
        request: The request being answered.
        error: A :class:`~python_backend.errors.WicketWiseError` subclass.

    Returns:
        The error body for that failure.
    """
    if not isinstance(error, WicketWiseError):  # pragma: no cover - registration guarantees the type
        return _internal_error_response(request, error)

    request_id = _request_id_of(request)
    log = logger.error if error.http_status >= 500 else logger.warning
    log(
        "request failed code=%s status=%d request_id=%s detail=%s",
        error.code,
        error.http_status,
        request_id,
        error.detail or "-",
    )
    return _error_response(
        status=error.http_status,
        detail=error.message,
        code=error.code,
        request_id=request_id,
    )


async def handle_validation_error(request: Request, error: Exception) -> JSONResponse:
    """Return a rejected request body in the same shape as every other failure.

    FastAPI's own handler answers with ``{"detail": [{...}]}`` and echoes the
    offending input back; this one keeps the three-key envelope and names only
    the field and the kind of problem, so a client gets a uniform body and the
    user's text is not reflected.

    Args:
        request: The request being answered.
        error: The :class:`~fastapi.exceptions.RequestValidationError` raised
            while validating the body.

    Returns:
        A 422 response listing at most five offending fields.
    """
    problems: list[str] = []
    if isinstance(error, RequestValidationError):
        for item in error.errors()[:5]:
            location = ".".join(str(part) for part in item["loc"][1:]) or "body"
            problems.append(f"{location} ({item['type']})")
    request_id = _request_id_of(request)
    logger.info("rejected an invalid request body request_id=%s fields=%s", request_id, "; ".join(problems) or "-")
    detail = "The request body failed validation."
    if problems:
        detail = f"{detail} Check: {'; '.join(problems)}."
    return _error_response(status=422, detail=detail, code=VALIDATION_CODE, request_id=request_id)


async def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    """Catch-all for anything with no deliberate mapping.

    Args:
        request: The request being answered.
        error: The exception that escaped every other handler.

    Returns:
        The generic 500 body.
    """
    return _internal_error_response(request, error)


async def request_context(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Bind a request id for the whole request and guarantee the error envelope.

    Runs outside the routing and exception-handling stack, so it sees every
    response - including 404s, CORS preflights and the sanitised 500 it produces
    itself - and stamps each one with ``X-Request-ID``.

    It catches ``Exception`` rather than leaving that to Starlette's outermost
    handler on purpose: with ``debug`` enabled that handler renders the traceback
    into the response body, which would make the API leak internals in exactly
    the configuration a developer is most likely to run.

    Args:
        request: The incoming request.
        call_next: The rest of the application.

    Returns:
        The downstream response, or a generic 500 if the application raised.
    """
    supplied = request.headers.get(REQUEST_ID_HEADER, "")
    request_id = supplied if _SAFE_REQUEST_ID.fullmatch(supplied) else new_request_id()
    request.state.request_id = request_id
    token = bind_request_id(request_id)
    try:
        try:
            response = await call_next(request)
        except Exception as error:
            response = _internal_error_response(request, error)
        response.headers[REQUEST_ID_HEADER] = request_id
        return response
    finally:
        reset_request_id(token)


class BodySizeLimitMiddleware:
    """Reject an oversized request body before anything buffers it.

    This is raw ASGI rather than a ``BaseHTTPMiddleware`` dispatch function
    because the whole point is to act *before* the body exists as an object.
    FastAPI reads and JSON-parses the entire body while solving the route, which
    happens before :func:`~python_backend.deps.require_api_key` runs and before
    the 500-character ``QueryText`` constraint can apply - so an unauthenticated
    POST of a few hundred megabytes is fully materialised in RAM and only then
    answered with 401. On a 512 MB instance that is an out-of-memory kill, and
    neither uvicorn nor Starlette caps it anywhere: ``Request.body()`` is an
    uncapped accumulate-then-join loop.

    Both framings are covered:

    * a declared ``Content-Length`` over the cap is refused outright, so not one
      byte of the body is read;
    * a chunked body with no declared length is counted as it streams and cut
      off at the same cap.

    It is registered last, which makes it the outermost layer, so it also sits
    outside CORS and the request-context middleware. That costs this one
    response its CORS headers and its contextual request id - acceptable,
    because the only intended caller is a server-side action, and the body still
    carries the standard three-key envelope with a fresh id.
    """

    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        """Bind the middleware to one byte cap.

        Args:
            app: The application to wrap.
            max_bytes: Largest body accepted, from ``settings.max_request_bytes``.
        """
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Pass the request through unless its body exceeds the cap."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = _declared_content_length(scope)
        if declared is not None and declared > self.max_bytes:
            await self._reject(scope, send, declared)
            return

        received = 0
        over_cap = False
        started = False
        answered = False

        async def counting_receive() -> Message:
            nonlocal received, over_cap
            message = await receive()
            if message["type"] != "http.request":
                return message
            received += len(message.get("body", b""))
            if received > self.max_bytes:
                over_cap = True
                # Ending the stream here is what keeps the rest of the body out
                # of memory; `guarded_send` turns whatever the application makes
                # of the truncated read into the 413 this is really answering.
                return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal started, answered
            if not over_cap or started:
                # `started` matters for an application that begins a response
                # before reading the body: once response headers are out, a
                # second ``http.response.start`` is an ASGI protocol violation,
                # so the original response is let through rather than replaced.
                started = started or message["type"] == "http.response.start"
                await send(message)
                return
            if not answered:
                answered = True
                await self._reject(scope, send, received)

        await self.app(scope, counting_receive, guarded_send)
        if over_cap and not started and not answered:
            # The application returned without producing a response at all.
            await self._reject(scope, send, received)

    async def _reject(self, scope: Scope, send: Send, size: int) -> None:
        """Answer one oversized request with the standard error envelope."""
        request_id = new_request_id()
        logger.warning(
            "rejected an oversized body on %s %s request_id=%s bytes>%d",
            scope.get("method", "?"),
            scope.get("path", "?"),
            request_id,
            self.max_bytes,
        )
        response = _error_response(
            status=413,
            detail=f"The request body is too large. The limit is {self.max_bytes} bytes.",
            code=PAYLOAD_TOO_LARGE_CODE,
            request_id=request_id,
        )
        await response(scope, _no_more_body, send)


async def _no_more_body() -> Message:
    """Stand in for ``receive`` when answering without reading the request."""
    return {"type": "http.disconnect"}


def _declared_content_length(scope: Scope) -> int | None:
    """Return the request's declared body size, or ``None`` when it has none.

    Args:
        scope: The ASGI connection scope.

    Returns:
        The parsed ``Content-Length``, or ``None`` when the header is absent or
        malformed. A malformed header is left to the HTTP layer rather than
        guessed at here; the streaming counter still bounds the body.
    """
    for name, value in scope.get("headers", ()):
        if name == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None
    return None


# --- startup -----------------------------------------------------------------


def _resolve_settings() -> Settings:
    """Resolve settings, turning a validation failure into a readable boot error.

    Returns:
        The validated settings.

    Raises:
        ConfigError: If any variable is missing or invalid. The message names
            every offending field, and raising it from the lifespan makes the
            process exit non-zero instead of serving requests that would fail
            one Gemini call later.
    """
    try:
        return get_settings()
    except ValidationError as error:
        fields = "; ".join(f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}" for item in error.errors())
        message = f"Configuration error - fix these environment variables and restart: {fields}"
        logger.critical("%s", message)
        raise ConfigError(message, detail=f"{error.error_count()} invalid setting(s)") from error


def _assert_expected_tables(connection: sqlite3.Connection) -> str:
    """Verify the snapshot carries the tables the generated SQL needs.

    Args:
        connection: A read-only connection.

    Returns:
        :data:`OK_STATUS`, so callers can put it straight into a response.

    Raises:
        DatabaseUnavailableError: If any expected table is absent. Failing
            closed is deliberate: a probe must not report a database that would
            make every question fail as healthy.
        SchemaError: If the table list itself cannot be read.
    """
    present = set(list_tables(connection))
    missing = sorted(EXPECTED_TABLES - present)
    if missing:
        raise DatabaseUnavailableError(detail=f"snapshot is missing expected table(s): {', '.join(missing)}")
    return OK_STATUS


def verify_database(settings: Settings) -> str:
    """Open the configured snapshot once and check it is servable.

    Args:
        settings: Resolved settings, for ``db_path``.

    Returns:
        :data:`OK_STATUS`.

    Raises:
        DatabaseUnavailableError: If the file is missing, unreadable or
            incomplete.
    """
    with read_only_connection(settings.db_path) as connection:
        return _assert_expected_tables(connection)


def build_planners(settings: Settings) -> dict[str, Planner]:
    """Build the whole agent graph once and return the planner registry.

    One embedding client, two few-shot indexes and three chat clients are shared
    by every planner, so a process pays for them once. The temperatures are not
    uniform: selection, generation, repair and entity extraction are
    deterministic, while the two agents that write prose get a little freedom.

    This is called on the first request that needs a planner rather than during
    startup. The two indexes cost ~111 embedding calls when no dump is cached,
    and the deploy target sleeps after 15 idle minutes; paying for them in the
    lifespan would block the platform's health check behind two Gemini round
    trips on every wake-up.

    Args:
        settings: Resolved settings.

    Returns:
        The four planners, keyed by the endpoint names in
        :data:`~python_backend.deps.PLANNER_NAMES`.

    Raises:
        WicketWiseError: If a corpus is missing (``ConfigError``) or the
            embedding API cannot be reached (``UpstreamLLMError``).
    """
    # Imported here, not at module scope: this is the only code path that needs
    # the Gemini SDK, and keeping it out of the import graph keeps an idle
    # container (and `import python_backend.main`) that much smaller.
    from python_backend import index_store, llm

    logger.info("building the agent graph")
    try:
        embedding_client = llm.embeddings(settings=settings)
        selection_index = index_store.load_corpus_index(
            index_store.TABLE_SELECTION_INDEX, embedding_client, settings=settings
        )
        generation_index = index_store.load_corpus_index(
            index_store.TEXT_TO_SQL_INDEX, embedding_client, settings=settings
        )
        deterministic = llm.chat_model(settings=settings)
        prose = llm.chat_model(deterministic=False, settings=settings)
        repair = llm.repair_chat_model(settings=settings)
    except WicketWiseError:
        raise
    except Exception as error:
        # Includes transport failures from the embedding calls. The class name is
        # enough for the log line; the traceback is logged by the caller.
        raise UpstreamLLMError(detail=f"{type(error).__name__} while building the agent graph") from error

    pipeline = SqlPipeline(
        dataset_selection=DatasetSelectionAgent(llm=deterministic, vector_store=selection_index, k=settings.rag_k),
        schema_cleaning=SchemaCleaningAgent(),
        text_to_sql=TextToSQLAgent(llm=deterministic, vector_store=generation_index, k=settings.rag_k),
        sql_debugging=SQLDebuggingAgent(llm=repair, attempts=settings.sql_repair_attempts),
    )
    result_formatting = ResultFormattingAgent(llm=prose)

    planners: dict[str, Planner] = {
        SUMMARY_PLANNER: SummaryPlanner(
            pipeline=pipeline, result_formatting=result_formatting, entity_llm=deterministic
        ),
        QUERY_PLANNER: QueryPlanner(pipeline=pipeline, result_formatting=result_formatting),
        H2H_PLANNER: H2HPlanner(pipeline=pipeline, result_formatting=result_formatting),
        WHAT_IF_PLANNER: WhatIfPlanner(
            pipeline=pipeline,
            hypothetical_analysis=HypotheticalAnalysisAgent(llm=prose),
            result_formatting=result_formatting,
        ),
    }
    logger.info("agent graph ready with %d planner(s)", len(planners))
    return planners


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Resolve configuration, verify the database and publish the app state.

    Deliberately short: it validates what must be true before the service can
    answer anything - the settings parse, the snapshot opens and carries the
    expected tables - and installs the state handlers read through ``Depends``.
    The agent graph itself is built by :func:`build_planners` on first use.

    Args:
        app: The application whose ``state`` receives the shared objects.

    Yields:
        Nothing; the running service is the point.

    Raises:
        ConfigError: If settings validation fails. Uvicorn turns an exception
            here into a non-zero exit, so a missing ``GOOGLE_API_KEY`` is a boot
            failure, not a 500 halfway through someone's question.
        DatabaseUnavailableError: If the snapshot is missing or incomplete.
    """
    configure_logging()
    settings = _resolve_settings()
    configure_logging(settings.log_level)
    logger.info(
        "starting %s version=%s debug=%s workers=1 pipelines<=%d auth=%s max_body=%dB budget=%.0fs",
        APP_TITLE,
        __version__,
        settings.debug,
        settings.max_concurrent_pipelines,
        "on" if settings.auth_enabled else "OFF",
        settings.max_request_bytes,
        settings.request_budget_s,
    )
    if not settings.auth_enabled:
        # Failing open is a supported configuration - local development and the
        # test suite rely on it - but it must never be a silent one. Unset on a
        # public URL means every endpoint is reachable with no credential, and
        # each POST spends ~111 embedding calls plus several Gemini calls on the
        # owner's key. Rate limiting is a documented deferral; this is not.
        logger.warning(
            "API_SHARED_SECRET is unset - every endpoint is reachable without a credential. "
            "Set it (and the same value as BACKEND_SHARED_SECRET on the frontend) for any deployment."
        )
    verify_database(settings)
    logger.info("snapshot verified at %s", settings.db_path)

    state = AppState(
        planners={},
        semaphore=asyncio.Semaphore(settings.max_concurrent_pipelines),
        factory=lambda: build_planners(settings),
    )
    setattr(app.state, STATE_ATTRIBUTE, state)
    logger.info("ready; the agent graph will be built on the first analysis request")
    try:
        yield
    finally:
        logger.info("shutting down")


# --- routes ------------------------------------------------------------------

ANALYSIS_DEPENDENCIES = [Depends(require_api_key), Depends(pipeline_slot)]
"""Applied to the four analysis routes, in order: authenticate, then take a slot.

Route-level dependencies are solved before the handler's own, so an
unauthenticated caller is turned away before a connection is opened or a
concurrency slot is held.
"""

ConnectionDep = Annotated[sqlite3.Connection, Depends(get_connection)]


@router.get("/", include_in_schema=False)
def read_root() -> dict[str, str]:
    """Return the legacy liveness payload the old deployment advertised."""
    return {"message": "Backend is running"}


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: _ERROR_RESPONSES[503]},
    summary="Liveness and database readiness probe",
)
def health(connection: ConnectionDep) -> HealthResponse:
    """Report whether this instance can answer questions.

    The probe opens the snapshot and checks :data:`EXPECTED_TABLES` on every
    call, so it fails closed - a 503 - when the database is missing or wrong,
    which is what lets the platform take the instance out of rotation instead of
    serving errors. It never touches Gemini: a health check must not cost a
    round trip, and must pass before the agent graph exists.

    Args:
        connection: A read-only connection for this request.

    Returns:
        The health payload, including the package version.

    Raises:
        DatabaseUnavailableError: If the snapshot is missing or incomplete.
    """
    return HealthResponse(status=OK_STATUS, database=_assert_expected_tables(connection), version=__version__)


@router.post(
    "/summary",
    response_model=AnswerResponse,
    responses=_ERROR_RESPONSES,
    dependencies=ANALYSIS_DEPENDENCIES,
    summary="Summarise a player or team",
)
def generate_summary(
    payload: QueryRequest,
    planner: Annotated[Planner, Depends(get_planner(SUMMARY_PLANNER))],
    connection: ConnectionDep,
) -> AnswerResponse:
    """Answer a request for a statistical summary.

    Declared ``def``, not ``async def``: the planner is a deep synchronous stack
    of LangChain and sqlite3 calls, so FastAPI must run it in the threadpool.
    An ``async def`` handler would block the event loop for the whole LLM round
    trip and serialise every other request behind it.

    Args:
        payload: The validated question.
        planner: The summary planner for this process.
        connection: A read-only connection for this request.

    Returns:
        The prose answer and its row statistics.

    Raises:
        WicketWiseError: Whatever the planner raises; the registered handler
            maps it to a status code.
    """
    return _answer(planner, payload, connection)


@router.post(
    "/query",
    response_model=AnswerResponse,
    responses=_ERROR_RESPONSES,
    dependencies=ANALYSIS_DEPENDENCIES,
    summary="Answer a free-form question",
)
def answer_query(
    payload: QueryRequest,
    planner: Annotated[Planner, Depends(get_planner(QUERY_PLANNER))],
    connection: ConnectionDep,
) -> AnswerResponse:
    """Answer a free-form question about the dataset.

    Args:
        payload: The validated question.
        planner: The query planner for this process.
        connection: A read-only connection for this request.

    Returns:
        The prose answer and its row statistics.

    Raises:
        WicketWiseError: Whatever the planner raises.
    """
    return _answer(planner, payload, connection)


@router.post(
    "/what-if",
    response_model=AnswerResponse,
    responses=_ERROR_RESPONSES,
    dependencies=ANALYSIS_DEPENDENCIES,
    summary="Project a hypothetical from real statistics",
)
def analyze_what_if(
    payload: QueryRequest,
    planner: Annotated[Planner, Depends(get_planner(WHAT_IF_PLANNER))],
    connection: ConnectionDep,
) -> AnswerResponse:
    """Answer a hypothetical scenario, grounded in real rows.

    Args:
        payload: The validated scenario.
        planner: The what-if planner for this process.
        connection: A read-only connection for this request.

    Returns:
        The prose answer and its row statistics.

    Raises:
        WicketWiseError: Whatever the planner raises.
    """
    return _answer(planner, payload, connection)


@router.post(
    "/h2h",
    response_model=AnswerResponse,
    responses=_ERROR_RESPONSES,
    dependencies=ANALYSIS_DEPENDENCIES,
    summary="Compare two players or two teams",
)
def analyze_h2h(
    payload: H2HRequest,
    planner: Annotated[Planner, Depends(get_planner(H2H_PLANNER))],
    connection: ConnectionDep,
) -> AnswerResponse:
    """Compare two entities, each named in its own field.

    The two entities arrive structured rather than as one sentence split on
    " vs ", so no separator parsing can misread a name.

    Args:
        payload: The validated comparison request.
        planner: The head-to-head planner for this process.
        connection: A read-only connection for this request.

    Returns:
        The prose answer and the combined row statistics.

    Raises:
        WicketWiseError: Whatever the planner raises.
    """
    return _answer(planner, payload, connection)


def _answer(planner: Planner, payload: QueryRequest | H2HRequest, connection: sqlite3.Connection) -> AnswerResponse:
    """Run one planner and shape its result into the wire response.

    Args:
        planner: The planner for this endpoint.
        payload: The validated request model.
        connection: A read-only connection for this request.

    Returns:
        The answer, field for field from
        :class:`~python_backend.agents.PlanResult`.
    """
    result = planner.plan(payload, connection)
    return AnswerResponse(summary=result.summary, row_count=result.row_count, truncated=result.truncated)


# --- application ---------------------------------------------------------------


def _settings_for_construction() -> Settings | None:
    """Return settings if they resolve, or ``None`` if the environment is incomplete.

    Only ``debug`` and the CORS origins are needed before the server starts, and
    neither is worth making ``import python_backend.main`` fail over: an
    unconfigured process must still import so that ``--help``, a linter, a test
    collector and the lifespan's own readable boot error can run. The lifespan
    resolves settings again, strictly, a moment later.

    Returns:
        The settings, or ``None`` when they do not validate.
    """
    try:
        return get_settings()
    except ValidationError:
        return None


def create_app(*, settings: Settings | None = None) -> FastAPI:
    """Build the application.

    Args:
        settings: Settings to construct with. Defaults to the resolved
            environment, or to safe values (no debug, no CORS origins) when the
            environment is incomplete - in which case the lifespan refuses to
            start.

    Returns:
        A configured :class:`~fastapi.FastAPI` instance.
    """
    resolved = settings or _settings_for_construction()
    debug = bool(resolved and resolved.debug)
    origins = resolved.origin_list if resolved else []

    app = FastAPI(
        title=APP_TITLE,
        summary=APP_SUMMARY,
        version=__version__,
        debug=debug,
        lifespan=lifespan,
        # The schema describes an API whose only client is a server action, so it
        # is developer documentation, not a public contract: off unless DEBUG.
        docs_url="/docs" if debug else None,
        redoc_url="/redoc" if debug else None,
        openapi_url="/openapi.json" if debug else None,
    )

    # Added first, so it sits *inside* the request-context middleware: every
    # response a handler or exception handler produces passes back out through
    # CORS, and then through the middleware that stamps the request id.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        # No cookies or Authorization: the shared secret travels in a header the
        # server actions set, so credentialed cross-origin requests are not a
        # thing this API supports.
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["content-type", "x-api-key", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER],
        max_age=600,
    )
    app.add_middleware(BaseHTTPMiddleware, dispatch=request_context)
    # Added last, so it is the OUTERMOST layer and runs first: returning from
    # here is what keeps an oversized body from ever being buffered. A cap taken
    # from settings only when they resolve, falling back to the field default,
    # because an unconfigured process must still import.
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=resolved.max_request_bytes if resolved else Settings.model_fields["max_request_bytes"].default,
    )

    app.add_exception_handler(WicketWiseError, handle_wicketwise_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(Exception, handle_unexpected_error)

    app.include_router(router)
    return app


app = create_app()
