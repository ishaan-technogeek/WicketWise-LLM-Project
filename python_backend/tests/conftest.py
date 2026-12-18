"""Shared fixtures for the backend suite.

The suite has to pass in a container with **no Gemini key and no network**, so
three guarantees are enforced here rather than remembered test by test:

* **No network.** :func:`block_network` replaces ``socket.connect`` and friends
  for the whole session. A test that accidentally constructs a real Gemini
  client fails immediately with a readable error instead of hanging for the
  30 s client timeout or billing somebody's account. Every model and embedding
  in this suite is a ``langchain_core`` fake.
* **No ambient configuration.** ``.env`` is disabled and every variable the
  backend reads is cleared before each test, so a developer's local file cannot
  change an assertion. ``GOOGLE_API_KEY`` is set to a dummy value because
  :class:`~python_backend.config.Settings` requires it - nothing ever sends it
  anywhere.
* **No state shared between tests.** ``get_settings``'s ``lru_cache`` and the
  process-wide index memo in :mod:`python_backend.index_store` are both cleared
  around every test, so a test that asserts a *build* cannot be served by
  whatever an earlier test memoised.

The API fixtures use the dependency seam rather than monkey-patching: ``client``
overrides :func:`~python_backend.deps.get_app_state` with fake planners and
:func:`~python_backend.deps.get_connection` with a temporary database, and the
``TestClient`` is deliberately *not* entered as a context manager, so the
lifespan - which would resolve settings strictly and verify the shipped
snapshot - never runs.
"""

import asyncio
import socket
import sqlite3
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models import SimpleChatModel
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from pydantic import Field
from starlette.testclient import TestClient

from python_backend import deps, index_store, main
from python_backend.agents import Planner, PlanResult
from python_backend.config import Settings, get_settings
from python_backend.db import read_only_connection

DUMMY_API_KEY = "dummy-key-not-a-real-credential"
"""Value given to ``GOOGLE_API_KEY``. Settings require the field; nothing calls Google."""

EMBEDDING_SIZE = 8
"""Dimensionality of the fake embedding. Large enough to rank, small enough to be free."""

MANAGED_ENV_VARS = (
    "GOOGLE_API_KEY",
    "API_SHARED_SECRET",
    "WICKETWISE_DB_PATH",
    "DB_PATH",
    "INDEX_CACHE_DIR",
    "GEMINI_CHAT_MODEL",
    "GEMINI_EMBEDDING_MODEL",
    "EMBEDDING_DIMENSIONS",
    "LLM_TIMEOUT_S",
    "LLM_MAX_RETRIES",
    "REQUEST_BUDGET_S",
    "SQL_MAX_ROWS",
    "SQL_MAX_CELL_BYTES",
    "SQL_TIMEOUT_MS",
    "SQL_REPAIR_ATTEMPTS",
    "PROMPT_MAX_ROWS",
    "RAG_K",
    "ALLOWED_ORIGINS",
    "MAX_CONCURRENT_PIPELINES",
    "MAX_REQUEST_BYTES",
    "LOG_LEVEL",
    "DEBUG",
)
"""Every variable :class:`~python_backend.config.Settings` reads, cleared before each test."""

TABLE_DEFINITIONS: dict[str, str] = {
    "Player": (
        "CREATE TABLE Player ("
        "Player_Id INTEGER PRIMARY KEY, "
        "Player_Name TEXT NOT NULL, "
        "Country_Name TEXT, "
        "Batting_Hand TEXT)"
    ),
    "Team": "CREATE TABLE Team (Team_Id INTEGER PRIMARY KEY, Team_Name TEXT NOT NULL)",
    "Season": "CREATE TABLE Season (Season_Id INTEGER PRIMARY KEY, Season_Year INTEGER)",
    "Match": (
        "CREATE TABLE Match ("
        "Match_Id INTEGER PRIMARY KEY, "
        "Season_Id INTEGER, "
        "Team_1 INTEGER, "
        "FOREIGN KEY (Season_Id) REFERENCES Season(Season_Id), "
        "FOREIGN KEY (Team_1) REFERENCES Team(Team_Id))"
    ),
    "Player_Match": (
        "CREATE TABLE Player_Match ("
        "Match_Id INTEGER NOT NULL, "
        "Player_Id INTEGER NOT NULL, "
        "Role_Desc TEXT, "
        "PRIMARY KEY (Match_Id, Player_Id), "
        "FOREIGN KEY (Player_Id) REFERENCES Player(Player_Id))"
    ),
    "Ball_by_Ball": (
        "CREATE TABLE Ball_by_Ball ("
        "Match_Id INTEGER NOT NULL, "
        "Over_Id INTEGER NOT NULL, "
        "Ball_Id INTEGER NOT NULL, "
        "Innings_No INTEGER NOT NULL, "
        "Striker INTEGER, "
        "PRIMARY KEY (Match_Id, Over_Id, Ball_Id, Innings_No))"
    ),
    "Batsman_Scored": (
        "CREATE TABLE Batsman_Scored ("
        "Match_Id INTEGER, Over_Id INTEGER, Ball_Id INTEGER, Runs_Scored INTEGER, Innings_No INTEGER)"
    ),
    "Wicket_Taken": (
        "CREATE TABLE Wicket_Taken ("
        "Match_Id INTEGER, Over_Id INTEGER, Ball_Id INTEGER, Player_Out INTEGER, Innings_No INTEGER)"
    ),
}
"""A miniature of the real snapshot: the tables :data:`python_backend.main.EXPECTED_TABLES` requires.

Composite primary keys and foreign keys are declared because the schema renderer
and the authorizer's introspection window are both exercised against them.
"""

PLAYER_ROWS: tuple[tuple[int, str, str, str], ...] = (
    (1, "Virat Kohli", "India", "Right-hand"),
    (2, "Rohit Sharma", "India", "Right-hand"),
    (3, "Chris Gayle", "West Indies", "Left-hand"),
    (4, "AB de Villiers", "South Africa", "Right-hand"),
    (5, "Lasith Malinga", "Sri Lanka", "Right-hand"),
)
"""Five rows, so a cap of 3 truncates and a cap of 5 sits exactly on the boundary."""

DEFAULT_PLAN_RESULT = PlanResult(summary="Virat Kohli scored 973 runs in 2016.", row_count=1, truncated=False)
"""The answer every fake planner returns unless a test replaces it."""


class EnvControl:
    """Sets backend environment variables and keeps the settings cache honest.

    ``get_settings`` is an ``lru_cache``, so changing a variable without clearing
    it changes nothing. Every mutation here clears the cache, which is why tests
    can set ``API_SHARED_SECRET`` *after* the application has been created and
    still have the next request see it.
    """

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Bind the control to one test's monkeypatch.

        Args:
            monkeypatch: The test's patcher, so every change is undone at teardown.
        """
        self._monkeypatch = monkeypatch

    def set(self, **values: str) -> None:
        """Set one or more variables and invalidate the settings cache.

        Args:
            **values: Variable name to value, for example ``RAG_K="2"``.
        """
        for name, value in values.items():
            self._monkeypatch.setenv(name, value)
        get_settings.cache_clear()

    def unset(self, *names: str) -> None:
        """Remove variables and invalidate the settings cache.

        Args:
            *names: Variable names to delete. Absent names are ignored.
        """
        for name in names:
            self._monkeypatch.delenv(name, raising=False)
        get_settings.cache_clear()


class ScriptedChatModel(FakeListChatModel):
    """A fake chat model that cycles scripted replies and records its prompts.

    ``prompts`` holds the rendered content of every message the chain sent, which
    is how the prompt-robustness tests assert that a brace-laden question arrived
    as *data* rather than being parsed as a template placeholder.
    """

    prompts: list[str] = Field(default_factory=list)
    """One entry per call: every message's content, joined by blank lines."""

    def _call(self, *args: Any, **kwargs: Any) -> str:
        """Record the rendered prompt, then return the next scripted reply."""
        messages = args[0] if args else kwargs.get("messages", ())
        self.prompts.append("\n\n".join(str(message.content) for message in messages))
        return super()._call(*args, **kwargs)

    @property
    def calls(self) -> int:
        """Return how many times the model was invoked."""
        return len(self.prompts)


class FailingChatModel(SimpleChatModel):
    """A chat model that always raises, standing in for an unreachable provider.

    The exception type is deliberately a plain :class:`RuntimeError`: the point
    of the test is that :func:`~python_backend.llm.invoke_text` turns *anything*
    the provider raises into an ``UpstreamLLMError`` whose message is client-safe.
    """

    message: str = "simulated provider outage"
    """Text carried by the raised error. Tests assert it never reaches a response body."""

    calls: int = 0
    """Incremented on every attempt, so a test can prove the retry budget."""

    @property
    def _llm_type(self) -> str:
        """Return the model type name LangChain uses in callbacks."""
        return "failing-chat-model"

    def _call(self, *args: Any, **kwargs: Any) -> str:
        """Raise unconditionally."""
        self.calls += 1
        raise RuntimeError(self.message)


class CountingEmbeddings(DeterministicFakeEmbedding):
    """A deterministic fake embedding that counts what it was asked to embed.

    The counters are what make "the index is built at most once" an assertion
    rather than a claim.
    """

    documents_embedded: int = 0
    """Total documents passed to :meth:`embed_documents`."""

    queries_embedded: int = 0
    """Total calls to :meth:`embed_query`."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed ``texts`` and record how many there were."""
        self.documents_embedded += len(texts)
        return super().embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        """Embed ``text`` and record the call."""
        self.queries_embedded += 1
        return super().embed_query(text)


class FakePlanner(Planner):
    """A planner that records its calls and returns - or raises - what a test set.

    Handlers receive a :class:`~python_backend.deps._DeferredPlanner` wrapping
    this object, so tests assert on ``calls`` rather than on planner identity.
    """

    def __init__(self, result: PlanResult = DEFAULT_PLAN_RESULT) -> None:
        """Initialise the planner.

        Args:
            result: The answer to return. Replaceable per test.
        """
        self.result = result
        self.error: BaseException | None = None
        self.calls: list[Any] = []

    def plan(self, request: Any, conn: sqlite3.Connection) -> PlanResult:
        """Record the request and return ``result``, or raise ``error``.

        Args:
            request: The validated request model.
            conn: The request's read-only connection.

        Returns:
            The configured :class:`~python_backend.agents.PlanResult`.

        Raises:
            BaseException: Whatever ``error`` was set to.
        """
        self.calls.append(request)
        if self.error is not None:
            raise self.error
        return self.result


def _blocked(*args: Any, **kwargs: Any) -> Any:
    """Stand-in for a socket operation, raising instead of reaching the network."""
    raise RuntimeError(
        "network access is blocked in the test suite; a test tried to open a connection. "
        "Use the fake chat model and embedding fixtures instead of a real client."
    )


@pytest.fixture(scope="session", autouse=True)
def block_network() -> Iterator[None]:
    """Make every outbound connection attempt fail for the whole session.

    ``socketpair`` and the event loop's self-pipe are untouched, so
    ``TestClient`` - which speaks ASGI in-process and opens no socket at all -
    keeps working.

    Yields:
        Nothing; the patched socket module is the point.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket.socket, "connect", _blocked)
        patch.setattr(socket.socket, "connect_ex", _blocked)
        patch.setattr(socket, "create_connection", _blocked)
        patch.setattr(socket, "getaddrinfo", _blocked)
        yield


@pytest.fixture(autouse=True)
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[EnvControl]:
    """Give each test a clean, fully controlled configuration environment.

    ``.env`` is disabled for the duration: the file is read relative to the
    process working directory, so a developer's local copy would otherwise leak
    real values - including a real key - into assertions about defaults.

    Args:
        monkeypatch: The test's patcher.
        tmp_path: Per-test directory, used for the index cache so no test writes
            to the shared ``/tmp/wicketwise-index``.

    Yields:
        An :class:`EnvControl` for setting further variables mid-test.
    """
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    for name in MANAGED_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GOOGLE_API_KEY", DUMMY_API_KEY)
    monkeypatch.setenv("INDEX_CACHE_DIR", str(tmp_path / "index-cache"))
    get_settings.cache_clear()
    index_store.reset_cache()
    try:
        yield EnvControl(monkeypatch)
    finally:
        get_settings.cache_clear()
        index_store.reset_cache()


@pytest.fixture
def make_db() -> Callable[..., Path]:
    """Return a builder for miniature snapshots.

    Returns:
        ``make_db(path, tables=None, players=PLAYER_ROWS)`` which creates the
        named tables (all of :data:`TABLE_DEFINITIONS` by default), inserts the
        player rows and returns the path.
    """

    def build(
        path: Path,
        *,
        tables: tuple[str, ...] | None = None,
        players: tuple[tuple[int, str, str, str], ...] = PLAYER_ROWS,
    ) -> Path:
        names = tuple(TABLE_DEFINITIONS) if tables is None else tables
        connection = sqlite3.connect(path)
        try:
            for name in names:
                connection.execute(TABLE_DEFINITIONS[name])
            if "Player" in names and players:
                connection.executemany("INSERT INTO Player VALUES (?, ?, ?, ?)", players)
            connection.commit()
        finally:
            connection.close()
        return path

    return build


@pytest.fixture
def player_count() -> int:
    """Return how many rows :func:`make_db` puts in ``Player``.

    Returns:
        The row count, so cap and truncation assertions do not hardcode it.
    """
    return len(PLAYER_ROWS)


@pytest.fixture
def tmp_db(env: EnvControl, tmp_path: Path, make_db: Callable[..., Path]) -> Path:
    """Create a miniature snapshot and point ``WICKETWISE_DB_PATH`` at it.

    Args:
        env: Configuration control, so the path reaches ``Settings``.
        tmp_path: Per-test directory.
        make_db: The snapshot builder.

    Returns:
        Path to the database file.
    """
    path = make_db(tmp_path / "wicketwise-test.db")
    env.set(WICKETWISE_DB_PATH=str(path))
    return path


@pytest.fixture
def ro_conn(tmp_db: Path) -> Iterator[sqlite3.Connection]:
    """Yield a guarded read-only connection to :func:`tmp_db`.

    The path arrives through ``WICKETWISE_DB_PATH`` rather than as an argument,
    so the settings-resolution half of
    :func:`~python_backend.db.read_only_connection` is exercised too.

    Args:
        tmp_db: The temporary snapshot.

    Yields:
        An open connection carrying the authorizer and the statement watchdog.
    """
    with read_only_connection() as connection:
        yield connection


@pytest.fixture
def fake_chat_model() -> Callable[..., ScriptedChatModel]:
    """Return a factory for scripted chat models.

    Returns:
        ``fake_chat_model(*responses)`` which builds a
        :class:`ScriptedChatModel` cycling through ``responses``.
    """

    def build(*responses: str) -> ScriptedChatModel:
        return ScriptedChatModel(responses=list(responses) or ["SELECT 1"])

    return build


@pytest.fixture
def failing_chat_model() -> FailingChatModel:
    """Return a chat model that raises on every call.

    Returns:
        A :class:`FailingChatModel`, standing in for an unreachable provider.
    """
    return FailingChatModel()


@pytest.fixture
def fake_embeddings() -> CountingEmbeddings:
    """Return a deterministic, call-counting fake embedding client.

    Returns:
        A :class:`CountingEmbeddings` of :data:`EMBEDDING_SIZE` dimensions. It
        issues no network call: vectors are seeded from the text itself.
    """
    return CountingEmbeddings(size=EMBEDDING_SIZE)


@pytest.fixture
def fake_planners() -> dict[str, FakePlanner]:
    """Return one :class:`FakePlanner` per endpoint, keyed as the registry is.

    Returns:
        A registry covering every name in
        :data:`~python_backend.deps.PLANNER_NAMES`.
    """
    return {name: FakePlanner() for name in deps.PLANNER_NAMES}


@pytest.fixture
def app(fake_planners: dict[str, FakePlanner], tmp_db: Path) -> Iterator[FastAPI]:
    """Build the real application with the two process-wide dependencies faked.

    ``factory`` is left unset, so :meth:`~python_backend.deps.AppState.planner`
    serves the fakes and never tries to build the agent graph.

    Args:
        fake_planners: The planner registry to serve.
        tmp_db: The snapshot ``get_connection`` is redirected to.

    Yields:
        The configured application.
    """
    application = main.create_app()
    state = deps.AppState(
        planners=dict(fake_planners),
        semaphore=asyncio.Semaphore(4),
    )

    def connection() -> Iterator[sqlite3.Connection]:
        with read_only_connection(tmp_db) as open_connection:
            yield open_connection

    application.dependency_overrides[deps.get_app_state] = lambda: state
    application.dependency_overrides[deps.get_connection] = connection
    try:
        yield application
    finally:
        application.dependency_overrides.clear()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """Return a test client over :func:`app`, without running the lifespan.

    The ``TestClient`` is not entered as a context manager on purpose: the
    lifespan resolves settings strictly and verifies the *shipped* snapshot, so
    running it here would couple every API test to the 12 MB database file.

    Args:
        app: The application with fakes installed.

    Yields:
        A client whose requests need no key, no network and no real snapshot.
    """
    yield TestClient(app)
