"""The HTTP surface: the four routes, the status-code map, validation, auth and leaks.

Every test here goes through the real application - real middleware, real
exception handlers, real routing - with exactly two things replaced through
``app.dependency_overrides``: the process-wide :class:`~python_backend.deps.AppState`
(so fake planners answer instead of the agent graph) and
:func:`~python_backend.deps.get_connection` (so a miniature snapshot answers
instead of the 12 MB file). No Gemini client is ever constructed and no socket is
ever opened.

Three properties are asserted here that the audit found broken:

* a failed request never returns 200 with an ``{"error": ...}`` body (sec-3),
* no error body carries generated SQL, SQLite text, a credential or a traceback
  (sec-3), and
* empty, blank and oversized questions are refused *before* any planner runs
  (sec-5).
"""

import asyncio
import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from python_backend import __version__, deps, main
from python_backend.agents import PlanResult
from python_backend.db import read_only_connection
from python_backend.errors import (
    ConfigError,
    DatabaseUnavailableError,
    SchemaError,
    SqlExecutionError,
    SqlGenerationError,
    SqlGuardError,
    UpstreamLLMError,
    WicketWiseError,
)
from python_backend.logging_config import REQUEST_ID_HEADER

QUERY_ROUTES = [
    pytest.param("/summary", deps.SUMMARY_PLANNER, id="summary"),
    pytest.param("/query", deps.QUERY_PLANNER, id="query"),
    pytest.param("/what-if", deps.WHAT_IF_PLANNER, id="what-if"),
]
"""The three routes taking a ``QueryRequest``."""

ALL_ROUTES = [*QUERY_ROUTES, pytest.param("/h2h", deps.H2H_PLANNER, id="h2h")]

QUESTION = {"query": "Which bowler took the most wickets in 2016?"}
H2H_BODY = {"entity1": "Virat Kohli", "entity2": "Rohit Sharma", "compare_by": "player"}

ERROR_KEYS = {"detail", "code", "request_id"}
"""The only keys any error body may carry."""

# Built by concatenation so the repository-wide secret-scan grep for the Google key
# prefix does not match this file. The leak assertions below search for "AIza" alone.
FAKE_API_KEY = "AIza" + "Sy" + "ThisIsNotARealCredential0000000000"
"""A Google-shaped key, planted in internal error text to prove it is never serialised."""

LEAKED_SQL = "SELECT Player_Name, Country_Name FROM Player WHERE Player_Id = 42"
LEAKED_SQLITE_TEXT = "no such column: Player.Nmae"
LEAKED_PATH = "/srv/wicketwise/python_backend/wicketwise.db"

LEAKY_DETAIL = (
    f"statement failed: {LEAKED_SQL}; sqlite said {LEAKED_SQLITE_TEXT}; "
    f"upstream url https://generativelanguage.googleapis.com/v1/models?key={FAKE_API_KEY}; "
    f"db at {LEAKED_PATH}"
)
"""Internal context containing every category of secret the audit found leaking."""

FORBIDDEN_FRAGMENTS = (
    "AIza",
    "select",
    " from ",
    "sqlite",
    "no such column",
    "traceback",
    "googleapis",
    "wicketwise.db",
    "player_id",
)
"""Substrings no error body may contain, matched case-insensitively."""


def body_of(response: Any) -> dict[str, Any]:
    """Return the decoded JSON body of ``response``."""
    return response.json()


def assert_error_envelope(response: Any, *, status: int, code: str) -> dict[str, Any]:
    """Assert the uniform error shape and return the body.

    Args:
        response: The HTTP response.
        status: Expected status code.
        code: Expected machine-readable error code.

    Returns:
        The decoded body, for further assertions.
    """
    assert response.status_code == status
    body = body_of(response)
    assert set(body) == ERROR_KEYS
    assert body["code"] == code
    assert body["detail"]
    assert body["request_id"] == response.headers[REQUEST_ID_HEADER]
    return body


def _application_with(db_path: Path, planners: dict[str, Any]) -> FastAPI:
    """Build an application wired to ``planners`` and ``db_path``.

    Used by the handful of tests that need to construct the app themselves -
    because they change a setting that ``create_app`` reads - rather than take
    the ``app`` fixture.

    Args:
        db_path: Snapshot ``get_connection`` is redirected to.
        planners: The planner registry to serve.

    Returns:
        The configured application, with no lifespan run.
    """
    application = main.create_app()
    state = deps.AppState(planners=dict(planners), semaphore=asyncio.Semaphore(1))

    def connection() -> Iterator[sqlite3.Connection]:
        with read_only_connection(db_path) as open_connection:
            yield open_connection

    application.dependency_overrides[deps.get_app_state] = lambda: state
    application.dependency_overrides[deps.get_connection] = connection
    return application


def post(client: TestClient, path: str, **kwargs: Any) -> Any:
    """POST the body each route expects.

    Args:
        client: The test client.
        path: Route path.
        **kwargs: Extra arguments forwarded to ``client.post``.

    Returns:
        The response.
    """
    payload = H2H_BODY if path == "/h2h" else QUESTION
    return client.post(path, json=payload, **kwargs)


class TestHappyPath:
    """Each route returns 200 and an ``AnswerResponse``-shaped body."""

    @pytest.mark.parametrize(("path", "planner_name"), ALL_ROUTES)
    def test_route_returns_an_answer(
        self, client: TestClient, fake_planners: dict[str, Any], path: str, planner_name: str
    ) -> None:
        """The planner for that route runs, and its result is what comes back."""
        response = post(client, path)

        assert response.status_code == 200
        assert body_of(response) == {
            "summary": fake_planners[planner_name].result.summary,
            "row_count": fake_planners[planner_name].result.row_count,
            "truncated": fake_planners[planner_name].result.truncated,
        }

    @pytest.mark.parametrize(("path", "planner_name"), ALL_ROUTES)
    def test_only_that_routes_planner_runs(
        self, client: TestClient, fake_planners: dict[str, Any], path: str, planner_name: str
    ) -> None:
        """Routes are wired to distinct planners, so no endpoint answers with another's."""
        post(client, path)

        assert len(fake_planners[planner_name].calls) == 1
        assert [name for name, planner in fake_planners.items() if planner.calls] == [planner_name]

    @pytest.mark.parametrize(("path", "planner_name"), QUERY_ROUTES)
    def test_the_planner_receives_the_normalised_question(
        self, client: TestClient, fake_planners: dict[str, Any], path: str, planner_name: str
    ) -> None:
        """Whitespace is collapsed and trimmed before the question reaches a prompt."""
        client.post(path, json={"query": "  Who   scored\tthe most\nruns?  "})

        assert fake_planners[planner_name].calls[0].query == "Who scored the most runs?"

    def test_h2h_receives_both_entities_structured(self, client: TestClient, fake_planners: dict[str, Any]) -> None:
        """The comparison arrives as fields, so no separator parsing can misread a name."""
        post(client, "/h2h")

        request = fake_planners[deps.H2H_PLANNER].calls[0]
        assert (request.entity1, request.entity2, request.compare_by) == ("Virat Kohli", "Rohit Sharma", "player")

    def test_a_truncated_answer_reports_it(self, client: TestClient, fake_planners: dict[str, Any]) -> None:
        """``truncated`` reaches the client, so the UI can say the answer is partial."""
        fake_planners[deps.QUERY_PLANNER].result = PlanResult(summary="Partial.", row_count=500, truncated=True)

        assert body_of(post(client, "/query"))["truncated"] is True

    def test_an_empty_result_is_a_successful_answer(self, client: TestClient, fake_planners: dict[str, Any]) -> None:
        """Regression (be-5): zero rows is a 200 with prose, not a 500."""
        fake_planners[deps.QUERY_PLANNER].result = PlanResult(
            summary="The database holds no matching data; it covers IPL seasons 2008 to 2016.",
            row_count=0,
            truncated=False,
        )

        response = post(client, "/query")

        assert response.status_code == 200
        assert body_of(response)["row_count"] == 0


class TestErrorMapping:
    """Every typed failure maps to its status code and its stable code."""

    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            pytest.param(SqlGuardError(detail=LEAKY_DETAIL), 400, "sql_guard", id="sql_guard"),
            pytest.param(SqlGenerationError(detail=LEAKY_DETAIL), 502, "sql_generation", id="sql_generation"),
            pytest.param(SqlExecutionError(detail=LEAKY_DETAIL), 502, "sql_execution", id="sql_execution"),
            pytest.param(UpstreamLLMError(detail=LEAKY_DETAIL), 502, "upstream_llm", id="upstream_llm"),
            pytest.param(
                DatabaseUnavailableError(detail=LEAKY_DETAIL), 503, "database_unavailable", id="database_unavailable"
            ),
            pytest.param(SchemaError(detail=LEAKY_DETAIL), 500, "schema", id="schema"),
            pytest.param(ConfigError(detail=LEAKY_DETAIL), 500, "config", id="config"),
        ],
    )
    def test_a_typed_planner_failure_maps_to_its_status(
        self,
        client: TestClient,
        fake_planners: dict[str, Any],
        error: WicketWiseError,
        status: int,
        code: str,
    ) -> None:
        """The handler reads the exception's own status and code; routes do not translate."""
        fake_planners[deps.QUERY_PLANNER].error = error

        assert_error_envelope(post(client, "/query"), status=status, code=code)

    @pytest.mark.parametrize(("path", "planner_name"), ALL_ROUTES)
    def test_every_route_maps_errors_the_same_way(
        self, client: TestClient, fake_planners: dict[str, Any], path: str, planner_name: str
    ) -> None:
        """One handler serves all four routes, so the mapping cannot drift between them."""
        fake_planners[planner_name].error = SqlGuardError(detail=LEAKY_DETAIL)

        assert_error_envelope(post(client, path), status=400, code="sql_guard")

    @pytest.mark.parametrize(
        "error",
        [
            pytest.param(RuntimeError(LEAKY_DETAIL), id="runtime-error"),
            pytest.param(KeyError(LEAKY_DETAIL), id="key-error"),
            pytest.param(ValueError(LEAKY_DETAIL), id="value-error"),
            pytest.param(sqlite3.OperationalError(LEAKED_SQLITE_TEXT), id="raw-sqlite-error"),
        ],
    )
    def test_an_unexpected_failure_is_a_generic_500(
        self, client: TestClient, fake_planners: dict[str, Any], error: BaseException
    ) -> None:
        """Anything with no deliberate mapping becomes the one generic body."""
        fake_planners[deps.QUERY_PLANNER].error = error

        body = assert_error_envelope(post(client, "/query"), status=500, code="internal")

        assert body["detail"] == main.INTERNAL_MESSAGE

    def test_a_failure_is_never_a_200(self, client: TestClient, fake_planners: dict[str, Any]) -> None:
        """Regression (sec-3): planners used to return ``{"error": str(e)}`` with HTTP 200."""
        fake_planners[deps.QUERY_PLANNER].error = RuntimeError(LEAKY_DETAIL)

        response = post(client, "/query")

        assert response.status_code != 200
        assert "error" not in body_of(response)

    def test_a_missing_app_state_is_a_config_error(self, tmp_db: Path) -> None:
        """Without the lifespan there is no state, and that is a 500 - never a silent default.

        This is also the proof that the state really does arrive through
        ``Depends``: remove the override and the request fails.
        """
        application = main.create_app()

        response = TestClient(application).post("/query", json=QUESTION)

        assert_error_envelope(response, status=500, code="config")

    def test_an_unknown_planner_name_is_a_config_error(self, app: FastAPI, fake_planners: dict[str, Any]) -> None:
        """A registry missing an endpoint's planner fails loudly rather than answering wrongly."""
        state = deps.AppState(
            planners={deps.QUERY_PLANNER: fake_planners[deps.QUERY_PLANNER]},
            semaphore=asyncio.Semaphore(1),
        )
        app.dependency_overrides[deps.get_app_state] = lambda: state

        assert_error_envelope(TestClient(app).post("/summary", json=QUESTION), status=500, code="config")


class TestErrorLeakage:
    """No error body carries internals (regression: sec-3)."""

    @pytest.mark.parametrize(
        "error",
        [
            pytest.param(SqlGuardError(detail=LEAKY_DETAIL), id="sql_guard"),
            pytest.param(SqlGenerationError(detail=LEAKY_DETAIL), id="sql_generation"),
            pytest.param(SqlExecutionError(detail=LEAKY_DETAIL), id="sql_execution"),
            pytest.param(UpstreamLLMError(detail=LEAKY_DETAIL), id="upstream_llm"),
            pytest.param(DatabaseUnavailableError(detail=LEAKY_DETAIL), id="database_unavailable"),
            pytest.param(ConfigError(detail=LEAKY_DETAIL), id="config"),
            pytest.param(RuntimeError(LEAKY_DETAIL), id="unexpected"),
            pytest.param(sqlite3.OperationalError(LEAKED_SQLITE_TEXT), id="raw-sqlite"),
        ],
    )
    def test_no_internal_text_reaches_the_client(
        self, client: TestClient, fake_planners: dict[str, Any], error: BaseException
    ) -> None:
        """Every error path is checked against the same forbidden-fragment list."""
        fake_planners[deps.QUERY_PLANNER].error = error

        response = post(client, "/query")
        raw = response.text.lower()

        assert set(body_of(response)) == ERROR_KEYS
        assert [fragment for fragment in FORBIDDEN_FRAGMENTS if fragment in raw] == []

    def test_the_validation_body_does_not_echo_the_question(self, client: TestClient) -> None:
        """FastAPI's default 422 reflects the input back; this one names the field only.

        The question is padded past the 500-character limit so that it is
        rejected *and* carries every secret-shaped fragment.
        """
        secret_question = f"my key is {FAKE_API_KEY} and my SQL is {LEAKED_SQL} " + "x" * 500

        response = client.post("/query", json={"query": secret_question})
        raw = response.text.lower()

        assert response.status_code == 422
        assert [fragment for fragment in FORBIDDEN_FRAGMENTS if fragment in raw] == []

    @pytest.mark.parametrize("debug", ["false", "true"])
    def test_the_debug_setting_cannot_turn_on_tracebacks(
        self, env, tmp_db: Path, fake_planners: dict[str, Any], debug: str
    ) -> None:
        """``DEBUG=true`` must not change an error body.

        Starlette's ``ServerErrorMiddleware`` renders a traceback into the
        response when ``app.debug`` is set, and it sits outside every exception
        handler - so the sanitised shape has to hold in exactly the configuration
        a developer is most likely to run locally.
        """
        env.set(DEBUG=debug)
        application = _application_with(tmp_db, fake_planners)
        fake_planners[deps.QUERY_PLANNER].error = RuntimeError(LEAKY_DETAIL)

        response = TestClient(application).post("/query", json=QUESTION)
        body = body_of(response)
        body.pop("request_id")

        assert (response.status_code, body) == (500, {"detail": main.INTERNAL_MESSAGE, "code": "internal"})


class TestValidation:
    """Input is refused at the edge, before anything expensive runs (regression: sec-5)."""

    @pytest.mark.parametrize(
        "query",
        [
            pytest.param("", id="empty"),
            pytest.param("   ", id="spaces"),
            pytest.param("\t\n ", id="whitespace"),
            pytest.param("ab", id="too-short"),
            pytest.param("x" * 5000, id="five-thousand-characters"),
            pytest.param("x" * 501, id="one-over-the-limit"),
            pytest.param("runs\u0000scored", id="null-byte"),
            pytest.param("runs‍scored", id="zero-width-joiner"),
        ],
    )
    @pytest.mark.parametrize(("path", "planner_name"), QUERY_ROUTES)
    def test_a_rejected_question_never_reaches_a_planner(
        self,
        client: TestClient,
        fake_planners: dict[str, Any],
        path: str,
        planner_name: str,
        query: str,
    ) -> None:
        """422 is returned and the planner's call count stays at zero.

        The planner is resolved lazily for exactly this reason: FastAPI solves a
        route's dependencies before it validates the body, so an eager lookup
        would have built the whole agent graph - about 111 embedding calls on a
        cold instance - for a request that is about to be rejected.
        """
        response = client.post(path, json={"query": query})

        assert_error_envelope(response, status=422, code="validation")
        assert fake_planners[planner_name].calls == []

    @pytest.mark.parametrize(
        "payload",
        [
            pytest.param({}, id="missing-field"),
            pytest.param({"query": None}, id="null"),
            pytest.param({"query": 42}, id="wrong-type"),
            pytest.param({"query": ["a question"]}, id="list"),
            pytest.param({"question": "Who scored most runs?"}, id="wrong-field-name"),
            pytest.param({"query": "Who scored most runs?", "extra": 1}, id="unexpected-field"),
        ],
    )
    def test_a_malformed_body_is_refused(
        self, client: TestClient, fake_planners: dict[str, Any], payload: dict[str, Any]
    ) -> None:
        """``extra="forbid"`` means an unexpected key is a client bug, not a silent drop."""
        response = client.post("/query", json=payload)

        assert_error_envelope(response, status=422, code="validation")
        assert fake_planners[deps.QUERY_PLANNER].calls == []

    @pytest.mark.parametrize(
        "payload",
        [
            pytest.param({"entity1": "Virat Kohli", "entity2": "Rohit Sharma"}, id="missing-compare_by"),
            pytest.param({**H2H_BODY, "compare_by": "venue"}, id="unknown-compare_by"),
            pytest.param({**H2H_BODY, "entity1": "V"}, id="entity-too-short"),
            pytest.param({**H2H_BODY, "entity2": "x" * 101}, id="entity-too-long"),
            pytest.param({**H2H_BODY, "entity1": "   "}, id="blank-entity"),
            pytest.param({"query": "Virat Kohli vs Rohit Sharma"}, id="old-sentence-shape"),
        ],
    )
    def test_h2h_requires_a_structured_body(
        self, client: TestClient, fake_planners: dict[str, Any], payload: dict[str, Any]
    ) -> None:
        """The separator parsing is gone, so a sentence is refused rather than mis-split."""
        response = client.post("/h2h", json=payload)

        assert_error_envelope(response, status=422, code="validation")
        assert fake_planners[deps.H2H_PLANNER].calls == []

    def test_the_boundary_length_is_accepted(self, client: TestClient, fake_planners: dict[str, Any]) -> None:
        """Exactly 500 characters is valid; the limit is a cap, not an off-by-one."""
        response = client.post("/query", json={"query": "x" * 500})

        assert response.status_code == 200
        assert len(fake_planners[deps.QUERY_PLANNER].calls) == 1

    def test_the_validation_body_names_the_field(self, client: TestClient) -> None:
        """A client needs to know *what* was wrong, without the value being echoed."""
        body = assert_error_envelope(client.post("/query", json={"query": ""}), status=422, code="validation")

        assert "query" in body["detail"]
        assert "string_too_short" in body["detail"]

    @pytest.mark.parametrize("path", ["/summary", "/query", "/what-if", "/h2h"])
    def test_a_brace_laden_question_is_accepted(
        self, client: TestClient, fake_planners: dict[str, Any], path: str
    ) -> None:
        """Regression (be-6): ``{Virat Kohli}`` used to 500 all four endpoints.

        The body shape differs per route, so the braces are placed in whichever
        free-text field that route has.
        """
        payload = (
            {**H2H_BODY, "entity1": "{Virat Kohli}"}
            if path == "/h2h"
            else {"query": "How many runs did {Virat Kohli} score in {2016}?"}
        )

        assert client.post(path, json=payload).status_code == 200


class TestBodySizeLimit:
    """The outermost middleware: a body over the cap is refused before it is read.

    This is the half of sec-5 the ``QueryText`` constraint cannot cover. FastAPI
    reads and JSON-parses the whole body while solving the route, which happens
    *before* ``require_api_key`` and before any field validator, so an
    unauthenticated POST of a few hundred megabytes used to be materialised in
    RAM and only then answered 401 - an out-of-memory kill on a 512 MB instance.
    Neither uvicorn nor Starlette caps it: ``Request.body()`` is an uncapped
    accumulate-then-join loop.
    """

    def _oversized(self, cap: int) -> bytes:
        """Return a syntactically valid JSON body comfortably over ``cap``."""
        return b'{"query": "' + b"a" * (cap * 2) + b'"}'

    @pytest.mark.parametrize("path", ["/summary", "/query", "/what-if", "/h2h"])
    def test_an_oversized_body_is_refused_on_every_route(
        self, client: TestClient, fake_planners: dict[str, Any], path: str
    ) -> None:
        """413 in the standard envelope, and no planner work at all."""
        response = client.post(
            path,
            content=self._oversized(64_000),
            headers={"content-type": "application/json"},
        )

        assert_error_envelope(response, status=413, code="payload_too_large")
        assert all(planner.calls == [] for planner in fake_planners.values())

    def test_the_cap_is_applied_before_authentication(
        self, env, client: TestClient, fake_planners: dict[str, Any]
    ) -> None:
        """Ordering proof, and the reason the middleware is registered last.

        With a secret configured, a wrong key still gets 413 rather than 401:
        the body was never read, so the request never reached the point where a
        credential could be checked. A 401 here would mean the megabytes had
        already been buffered.
        """
        env.set(API_SHARED_SECRET="shared-secret-value")

        response = client.post(
            "/query",
            content=self._oversized(64_000),
            headers={"content-type": "application/json", "x-api-key": "wrong-key"},
        )

        assert response.status_code == 413
        assert fake_planners[deps.QUERY_PLANNER].calls == []

    def test_a_chunked_body_with_no_declared_length_is_also_capped(
        self, client: TestClient, fake_planners: dict[str, Any]
    ) -> None:
        """``Content-Length`` is a claim, not a guarantee, so the bytes are counted too."""

        def chunks() -> Iterator[bytes]:
            yield b'{"query": "'
            for _ in range(40):
                yield b"a" * 5_000
            yield b'"}'

        response = client.post(
            "/query",
            content=chunks(),
            headers={"content-type": "application/json"},
        )

        assert_error_envelope(response, status=413, code="payload_too_large")
        assert fake_planners[deps.QUERY_PLANNER].calls == []

    def test_a_body_within_the_cap_is_unaffected(self, client: TestClient) -> None:
        """The guard must be invisible to every request a client legitimately makes."""
        assert client.post("/query", json=QUESTION).status_code == 200

    def test_an_overlong_but_small_question_still_gets_422(self, client: TestClient) -> None:
        """The cap is two orders of magnitude above the field limit, so 422 still does its job.

        A 501-character question is a *validation* failure, not a payload one;
        conflating them would hide the field name from the client.
        """
        response = client.post("/query", json={"query": "x" * 501})

        assert_error_envelope(response, status=422, code="validation")

    def test_the_cap_is_configurable(self, env, tmp_db: Path, fake_planners: dict[str, Any]) -> None:
        """Deployments differ, so the limit is a setting rather than a constant."""
        env.set(MAX_REQUEST_BYTES="2048")
        application = _application_with(tmp_db, fake_planners)
        try:
            client = TestClient(application)
            response = client.post(
                "/query",
                content=self._oversized(2_048),
                headers={"content-type": "application/json"},
            )
        finally:
            application.dependency_overrides.clear()

        body = assert_error_envelope(response, status=413, code="payload_too_large")
        assert "2048" in body["detail"]

    def test_the_rejection_carries_a_correlatable_request_id(self, client: TestClient) -> None:
        """The response is produced outside the request-context middleware, so it needs its own id."""
        response = client.post(
            "/query",
            content=self._oversized(64_000),
            headers={"content-type": "application/json"},
        )

        assert response.headers[REQUEST_ID_HEADER]
        assert body_of(response)["request_id"] == response.headers[REQUEST_ID_HEADER]

    def test_a_get_request_is_not_disturbed(self, client: TestClient) -> None:
        """A bodyless request has no ``Content-Length`` to compare and must pass straight through."""
        assert client.get("/health").status_code == 200


class TestAuth:
    """The optional shared secret (``API_SHARED_SECRET``)."""

    @pytest.mark.parametrize("path", ["/summary", "/query", "/what-if", "/h2h"])
    def test_no_secret_configured_means_no_header_needed(self, client: TestClient, path: str) -> None:
        """Local development and this suite run with auth disabled."""
        assert post(client, path).status_code == 200

    @pytest.mark.parametrize(("path", "planner_name"), ALL_ROUTES)
    def test_a_configured_secret_is_required(
        self, env, client: TestClient, fake_planners: dict[str, Any], path: str, planner_name: str
    ) -> None:
        """Without the header the request is refused with 401 on every analysis route.

        Authentication is a route-level dependency, so it is solved before a
        connection is opened or a concurrency slot is taken.
        """
        env.set(API_SHARED_SECRET="shared-secret-value")

        assert_error_envelope(post(client, path), status=401, code="unauthorized")
        assert fake_planners[planner_name].calls == []

    def test_the_correct_secret_is_accepted(self, env, client: TestClient) -> None:
        """A matching header passes through to the planner."""
        env.set(API_SHARED_SECRET="shared-secret-value")

        response = client.post("/query", json=QUESTION, headers={"x-api-key": "shared-secret-value"})

        assert response.status_code == 200

    @pytest.mark.parametrize(
        "supplied",
        [
            pytest.param("wrong-secret", id="wrong"),
            pytest.param("", id="empty"),
            pytest.param("shared-secret-valu", id="prefix"),
            pytest.param("shared-secret-value ", id="trailing-space"),
            pytest.param("SHARED-SECRET-VALUE", id="wrong-case"),
        ],
    )
    def test_a_wrong_secret_is_refused(self, env, client: TestClient, supplied: str) -> None:
        """The comparison is exact and constant-time; no prefix or case variation passes."""
        env.set(API_SHARED_SECRET="shared-secret-value")

        response = client.post("/query", json=QUESTION, headers={"x-api-key": supplied})

        assert_error_envelope(response, status=401, code="unauthorized")

    def test_auth_runs_before_validation(self, env, client: TestClient, fake_planners: dict[str, Any]) -> None:
        """An unauthenticated caller cannot probe the validation rules either."""
        env.set(API_SHARED_SECRET="shared-secret-value")

        response = client.post("/query", json={"query": ""})

        assert_error_envelope(response, status=401, code="unauthorized")
        assert fake_planners[deps.QUERY_PLANNER].calls == []

    def test_a_blank_configured_secret_means_auth_is_disabled(self, env, client: TestClient) -> None:
        """``API_SHARED_SECRET=`` copied from ``.env.example`` must not enable auth with no secret."""
        env.set(API_SHARED_SECRET="   ")

        assert post(client, "/query").status_code == 200

    def test_the_secret_is_never_echoed(self, env, client: TestClient) -> None:
        """Neither the expected nor the supplied value may appear in the 401 body."""
        env.set(API_SHARED_SECRET="shared-secret-value")

        response = client.post("/query", json=QUESTION, headers={"x-api-key": "guessed-value"})

        assert "shared-secret-value" not in response.text
        assert "guessed-value" not in response.text

    def test_probes_stay_unauthenticated(self, env, client: TestClient) -> None:
        """``/`` and ``/health`` are reachable without the header, so a platform probe works."""
        env.set(API_SHARED_SECRET="shared-secret-value")

        assert client.get("/").status_code == 200
        assert client.get("/health").status_code == 200


class TestHealth:
    """``/health`` - liveness plus database readiness, and never a Gemini call."""

    def test_health_reports_ok(self, client: TestClient) -> None:
        """A servable snapshot gives the three-field payload."""
        response = client.get("/health")

        assert response.status_code == 200
        assert body_of(response) == {"status": "ok", "database": "ok", "version": __version__}

    def test_health_fails_closed_on_an_incomplete_snapshot(
        self, app: FastAPI, tmp_path: Path, make_db: Callable[..., Path]
    ) -> None:
        """A database missing an expected table is 503, not a cheerful 200.

        Failing closed is what lets the platform take the instance out of
        rotation rather than serve errors to users.
        """
        incomplete = make_db(tmp_path / "incomplete.db", tables=("Player", "Team"))

        def connection() -> Iterator[sqlite3.Connection]:
            with read_only_connection(incomplete) as open_connection:
                yield open_connection

        app.dependency_overrides[deps.get_connection] = connection

        assert_error_envelope(TestClient(app).get("/health"), status=503, code="database_unavailable")

    def test_health_fails_closed_when_the_file_is_missing(self, app: FastAPI, tmp_path: Path) -> None:
        """An absent snapshot is 503, and the path is not disclosed."""

        def connection() -> Iterator[sqlite3.Connection]:
            with read_only_connection(tmp_path / "absent.db") as open_connection:
                yield open_connection

        app.dependency_overrides[deps.get_connection] = connection

        body = assert_error_envelope(TestClient(app).get("/health"), status=503, code="database_unavailable")
        assert str(tmp_path) not in body["detail"]

    def test_health_needs_no_planner(self, client: TestClient, fake_planners: dict[str, Any]) -> None:
        """The probe must pass before the agent graph exists, so it calls no planner."""
        client.get("/health")

        assert [name for name, planner in fake_planners.items() if planner.calls] == []

    def test_the_expected_tables_are_a_core_subset(self) -> None:
        """The check names the tables generated SQL relies on, not all 21 user tables.

        A future snapshot that drops an unused lookup table must not fail the
        probe; a snapshot missing ``Ball_by_Ball`` must.
        """
        assert "Ball_by_Ball" in main.EXPECTED_TABLES
        assert len(main.EXPECTED_TABLES) == 8

    def test_the_root_route_still_answers(self, client: TestClient) -> None:
        """``/`` kept its legacy payload, which the old deployment advertised."""
        assert body_of(client.get("/")) == {"message": "Backend is running"}


class TestRequestCorrelation:
    """``X-Request-ID`` on every response, matching the body and the logs."""

    @pytest.mark.parametrize("path", ["/", "/health", "/query", "/nonexistent"])
    def test_every_response_carries_a_request_id(self, client: TestClient, path: str) -> None:
        """Including 404s, which are generated inside the routing stack."""
        response = client.post(path, json=QUESTION) if path == "/query" else client.get(path)

        assert response.headers[REQUEST_ID_HEADER]

    def test_the_error_body_and_the_header_agree(self, client: TestClient, fake_planners: dict[str, Any]) -> None:
        """The id in the body is the handle for the log line that holds the details."""
        fake_planners[deps.QUERY_PLANNER].error = RuntimeError(LEAKY_DETAIL)

        response = post(client, "/query")

        assert body_of(response)["request_id"] == response.headers[REQUEST_ID_HEADER]

    def test_a_safe_inbound_id_is_honoured(self, client: TestClient) -> None:
        """A caller can correlate its own request with the backend's logs."""
        response = client.get("/health", headers={REQUEST_ID_HEADER: "frontend-abc_123.4"})

        assert response.headers[REQUEST_ID_HEADER] == "frontend-abc_123.4"

    @pytest.mark.parametrize(
        "supplied",
        [
            pytest.param("has spaces", id="spaces"),
            pytest.param("x" * 65, id="too-long"),
            pytest.param("semi;colon", id="punctuation"),
            pytest.param("", id="empty"),
        ],
    )
    def test_an_unsafe_inbound_id_is_replaced(self, client: TestClient, supplied: str) -> None:
        """The id is echoed into logs, so an unconstrained header is a log-forgery primitive."""
        response = client.get("/health", headers={REQUEST_ID_HEADER: supplied})

        assert response.headers[REQUEST_ID_HEADER] != supplied

    def test_each_request_gets_a_distinct_id(self, client: TestClient) -> None:
        """Ids are per request, so two calls are distinguishable in the logs."""
        first = client.get("/health").headers[REQUEST_ID_HEADER]
        second = client.get("/health").headers[REQUEST_ID_HEADER]

        assert first != second


class TestSchemaExposure:
    """The OpenAPI schema is developer documentation, not a public contract."""

    @pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
    def test_the_schema_is_off_by_default(self, client: TestClient, path: str) -> None:
        """With ``DEBUG`` unset, the documentation routes do not exist."""
        assert client.get(path).status_code == 404

    @pytest.mark.parametrize("path", ["/docs", "/openapi.json"])
    def test_the_schema_is_available_in_debug(self, env, path: str) -> None:
        """A developer running with ``DEBUG=true`` gets the documentation back."""
        env.set(DEBUG="true")

        assert TestClient(main.create_app()).get(path).status_code == 200

    def test_the_published_errors_match_the_implementation(self, env) -> None:
        """Every status the handlers can produce is declared on the analysis routes."""
        env.set(DEBUG="true")

        schema = TestClient(main.create_app()).get("/openapi.json").json()
        declared = set(schema["paths"]["/query"]["post"]["responses"])

        assert {"400", "401", "413", "422", "500", "502", "503"} <= declared

    def test_the_health_example_matches_a_real_response(self, env, client: TestClient) -> None:
        """A published example is something clients write literal checks against.

        ``HealthResponse`` documented and exemplified ``database: "ready"`` while
        the route has always returned ``"ok"``, so every real response disagreed
        with the schema.
        """
        env.set(DEBUG="true")
        live = body_of(client.get("/health"))

        schema = TestClient(main.create_app()).get("/openapi.json").json()
        example = schema["components"]["schemas"]["HealthResponse"]["examples"][0]

        assert set(example) == set(live)
        assert example["database"] == live["database"]
        assert example["status"] == live["status"]
