"""The endpoint-to-planner-to-pipeline-to-formatter path, driven end to end.

Every other module in this suite tests one layer. This one builds the *real*
agent graph - the real :class:`~python_backend.agents.planner.SqlPipeline`, the
real four planners, the real guard and the real SQLite snapshot - and only
replaces the two things that would leave the process: the chat clients
(:class:`~langchain_core.language_models.fake_chat_models.FakeListChatModel`)
and the embeddings (``DeterministicFakeEmbedding``).

It exists because the API tests replace the whole planner registry with a stub,
so ``plan()`` and ``SqlPipeline.execute`` - the code this refactor rewrote - were
executed by nothing. Coverage of the four planner modules sat at 38-74%, with
every ``plan()`` body among the missing lines.

One scripted model *per role* rather than one shared client, which is the one
deliberate difference from :func:`~python_backend.main.build_planners`: the
production graph hands the same deterministic client to table selection, SQL
generation and entity extraction, so a shared reply list would make "which agent
asked for what" depend on call ordering. Separate fakes keep each stage's script
and call count independently assertable; the wiring under test is unchanged.
"""

import asyncio
import sqlite3
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from langchain_core.vectorstores import InMemoryVectorStore
from starlette.testclient import TestClient

from python_backend import deps, main
from python_backend.agents import (
    DatasetSelectionAgent,
    Deadline,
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
from python_backend.agents import h2h_planner as h2h_module
from python_backend.agents.h2h_planner import COMPARISON_COLUMN
from python_backend.db import read_only_connection
from python_backend.errors import SqlExecutionError, SqlGenerationError, SqlGuardError
from python_backend.examples import Example, to_documents
from python_backend.schemas import H2HRequest, QueryRequest

PLAYER_QUESTION = "Who are the players in the dataset?"
"""The question most tests ask. Any phrasing works: retrieval is a fake."""

PLAYER_SQL = "SELECT Player_Name FROM Player ORDER BY Player_Id"
"""A statement the guard accepts and the miniature snapshot answers with five rows."""

EMPTY_SQL = "SELECT Player_Name FROM Player WHERE Country_Name = 'Atlantis'"
"""Valid SQL with no matching row. An empty result is an answer, not a failure."""

BROKEN_SQL = "SELECT Player_Name FROM Playerz"
"""A genuine SQL fault - a typo in a table name - which is what repair exists for."""

PROSE_ANSWER = "I am afraid I cannot help with that request."
"""A reply with no statement in it. The guard, not the extractor, must reject it."""

SELECTION_EXAMPLES = [
    Example(id="sel-1", question="Who scored the most runs?", tables=["Player"], sql="SELECT 1"),
    Example(id="sel-2", question="Which bowler took the most wickets?", tables=["Player"], sql="SELECT 2"),
]
"""Two few-shot documents, which is enough for a retriever at ``k=2``."""

RETRIEVAL_K = 2
"""Retrieval depth. Small on purpose: these tests assert pipeline behaviour, not ranking."""


@dataclass
class Graph:
    """The real agent graph over scripted models, with the fakes kept reachable.

    Attributes:
        pipeline: The real pipeline every planner shares.
        summary: The /summary planner.
        query: The /query planner.
        h2h: The /h2h planner.
        what_if: The /what-if planner.
        selection: Fake behind table selection.
        generation: Fake behind SQL generation.
        repair: Fake behind the repair loop.
        prose: Fake behind result formatting.
        entity: Fake behind /summary's entity extraction.
        analysis: Fake behind /what-if's projection.
    """

    pipeline: SqlPipeline
    summary: SummaryPlanner
    query: QueryPlanner
    h2h: H2HPlanner
    what_if: WhatIfPlanner
    selection: Any
    generation: Any
    repair: Any
    prose: Any
    entity: Any
    analysis: Any
    executed_deadlines: list[Deadline | None] = field(default_factory=list)
    """Every ``deadline`` the pipeline was called with, in order. See :meth:`spy_on_deadlines`."""

    def spy_on_deadlines(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Record the deadline each ``pipeline.execute`` call receives.

        Identity matters, not just presence: ``/h2h`` is only bounded as a whole
        if both directions are handed the *same* instance.

        Args:
            monkeypatch: The test's patcher.
        """
        original = self.pipeline.execute

        def recording(*args: Any, **kwargs: Any) -> Any:
            self.executed_deadlines.append(kwargs.get("deadline"))
            return original(*args, **kwargs)

        monkeypatch.setattr(self.pipeline, "execute", recording)

    @property
    def planners(self) -> dict[str, Planner]:
        """Return the registry keyed exactly as :data:`~python_backend.deps.PLANNER_NAMES`."""
        return {
            deps.SUMMARY_PLANNER: self.summary,
            deps.QUERY_PLANNER: self.query,
            deps.H2H_PLANNER: self.h2h,
            deps.WHAT_IF_PLANNER: self.what_if,
        }


@pytest.fixture
def build_graph(fake_embeddings, fake_chat_model) -> Callable[..., Graph]:
    """Return a factory for the real agent graph over scripted replies.

    Returns:
        ``build_graph(selection=..., generation=..., ...)``, where each keyword
        is the reply list for one role. ``FakeListChatModel`` cycles its list, so
        a single-element list answers every call in that role identically.
    """
    store = InMemoryVectorStore.from_documents(to_documents(SELECTION_EXAMPLES), fake_embeddings)

    def build(
        *,
        selection: tuple[str, ...] = ('["Player"]',),
        generation: tuple[str, ...] = (PLAYER_SQL,),
        repair: tuple[str, ...] = (PLAYER_SQL,),
        prose: tuple[str, ...] = ("Five players appear in the dataset.",),
        entity: tuple[str, ...] = ("NONE",),
        analysis: tuple[str, ...] = ("The scenario would change little.",),
        attempts: int = 2,
    ) -> Graph:
        selection_model = fake_chat_model(*selection)
        generation_model = fake_chat_model(*generation)
        repair_model = fake_chat_model(*repair)
        prose_model = fake_chat_model(*prose)
        entity_model = fake_chat_model(*entity)
        analysis_model = fake_chat_model(*analysis)

        pipeline = SqlPipeline(
            dataset_selection=DatasetSelectionAgent(llm=selection_model, vector_store=store, k=RETRIEVAL_K),
            schema_cleaning=SchemaCleaningAgent(),
            text_to_sql=TextToSQLAgent(llm=generation_model, vector_store=store, k=RETRIEVAL_K),
            sql_debugging=SQLDebuggingAgent(llm=repair_model, attempts=attempts),
        )
        result_formatting = ResultFormattingAgent(llm=prose_model)
        return Graph(
            pipeline=pipeline,
            summary=SummaryPlanner(pipeline=pipeline, result_formatting=result_formatting, entity_llm=entity_model),
            query=QueryPlanner(pipeline=pipeline, result_formatting=result_formatting),
            h2h=H2HPlanner(pipeline=pipeline, result_formatting=result_formatting),
            what_if=WhatIfPlanner(
                pipeline=pipeline,
                hypothetical_analysis=HypotheticalAnalysisAgent(llm=analysis_model),
                result_formatting=result_formatting,
            ),
            selection=selection_model,
            generation=generation_model,
            repair=repair_model,
            prose=prose_model,
            entity=entity_model,
            analysis=analysis_model,
        )

    return build


@pytest.fixture
def graph(build_graph: Callable[..., Graph]) -> Graph:
    """Return a graph on the default happy-path script."""
    return build_graph()


def _ask(text: str = PLAYER_QUESTION) -> QueryRequest:
    """Return a validated request, so the planners see what a handler would pass."""
    return QueryRequest(query=text)


def _application(graph: Graph, db_path: Path) -> FastAPI:
    """Return the real application with ``graph``'s planners behind the routes.

    Only the two process-wide dependencies are overridden - the planner registry
    and the connection - so the middleware stack, the handlers, the response
    models and the exception handlers are all the shipped ones.

    Args:
        graph: The graph whose planners should serve every endpoint.
        db_path: The miniature snapshot each request reads.

    Returns:
        The configured application.
    """
    application = main.create_app()
    state = deps.AppState(planners=graph.planners, semaphore=asyncio.Semaphore(4))

    def connection() -> Iterator[sqlite3.Connection]:
        with read_only_connection(db_path) as open_connection:
            yield open_connection

    application.dependency_overrides[deps.get_app_state] = lambda: state
    application.dependency_overrides[deps.get_connection] = connection
    return application


class TestQueryPlannerEndToEnd:
    """/query: the shortest path through the pipeline, so the stages show plainly."""

    def test_a_question_becomes_a_statement_an_execution_and_prose(
        self, graph: Graph, ro_conn: sqlite3.Connection, player_count: int
    ) -> None:
        """The happy path: every stage runs once and the formatter's text is the answer."""
        result = graph.query.plan(_ask(), ro_conn)

        assert result.summary == "Five players appear in the dataset."
        assert result.row_count == player_count
        assert result.truncated is False
        assert (graph.selection.calls, graph.generation.calls, graph.prose.calls) == (1, 1, 1)
        assert graph.repair.calls == 0

    def test_the_rows_reach_the_formatter_as_labelled_data(self, graph: Graph, ro_conn: sqlite3.Connection) -> None:
        """The prompt carries the real result rows, column names included."""
        graph.query.plan(_ask(), ro_conn)

        assert '"Player_Name": "Virat Kohli"' in graph.prose.prompts[0]

    def test_an_empty_result_set_is_an_answer_not_a_repair(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection
    ) -> None:
        """The dataset stops at 2016, so "no rows" is routine and must not cost a round trip."""
        graph = build_graph(generation=(EMPTY_SQL,), prose=("No player from Atlantis appears in the data.",))

        result = graph.query.plan(_ask(), ro_conn)

        assert result.row_count == 0
        assert result.truncated is False
        assert graph.repair.calls == 0
        assert result.summary == "No player from Atlantis appears in the data."

    def test_the_row_cap_is_reported_as_truncation(
        self, env, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection, player_count: int
    ) -> None:
        """A capped result says so, so the formatter can tell the user it is a prefix."""
        env.set(SQL_MAX_ROWS=str(player_count - 2))
        graph = build_graph()

        result = graph.query.plan(_ask(), ro_conn)

        assert result.row_count == player_count - 2
        assert result.truncated is True
        assert "first" in graph.prose.prompts[0]

    def test_a_model_naming_only_unreal_tables_fails_before_generating(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection
    ) -> None:
        """No schema means no prompt: the generator is never called.

        The detail must also *name* what was lost. ``schema.dropped`` cannot
        carry it - ``clean_tables`` discards an unresolvable name before
        ``build_schema_context`` ever sees it, so that list is empty in exactly
        this case - which left the one diagnostic for "the model invented a
        table" saying ``dropped []``.
        """
        graph = build_graph(selection=('["batting_stats", "player_totals"]',))

        with pytest.raises(SqlGenerationError) as raised:
            graph.query.plan(_ask(), ro_conn)

        detail = raised.value.detail or ""
        assert "unresolved ['batting_stats', 'player_totals']" in detail
        assert graph.generation.calls == 0

    def test_a_partially_real_selection_keeps_the_real_tables(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection
    ) -> None:
        """One invented name among real ones is dropped, not fatal."""
        graph = build_graph(selection=('["batting_stats", "Player"]',))

        result = graph.query.plan(_ask(), ro_conn)

        assert result.row_count > 0
        assert "Player_Name" in graph.generation.prompts[0]

    def test_prose_instead_of_sql_is_rejected_by_the_guard(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection
    ) -> None:
        """A refusal is not a statement. It must never reach ``cursor.execute``."""
        graph = build_graph(generation=(PROSE_ANSWER,))

        with pytest.raises(SqlGuardError):
            graph.query.plan(_ask(), ro_conn)

        assert graph.prose.calls == 0

    def test_an_empty_reply_fails_before_the_guard(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection
    ) -> None:
        """ "The model said nothing" is its own failure, distinct from "it said something bad"."""
        graph = build_graph(generation=("   ",))

        with pytest.raises(SqlGenerationError) as raised:
            graph.query.plan(_ask(), ro_conn)

        assert "no statement" in (raised.value.detail or "")

    def test_a_guard_rejection_is_not_sent_to_the_repair_loop(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection
    ) -> None:
        """Repair cannot turn a write into a read, so spending a call on it is waste."""
        graph = build_graph(generation=("DROP TABLE Player",))

        with pytest.raises(SqlGuardError):
            graph.query.plan(_ask(), ro_conn)

        assert graph.repair.calls == 0


class TestRepairPathEndToEnd:
    """The repair loop, reached through the pipeline rather than called directly."""

    def test_a_broken_statement_is_repaired_and_then_answered(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection, player_count: int
    ) -> None:
        """One genuine SQL fault costs exactly one repair call and still answers."""
        graph = build_graph(generation=(BROKEN_SQL,), repair=(PLAYER_SQL,))

        result = graph.query.plan(_ask(), ro_conn)

        assert result.row_count == player_count
        assert graph.repair.calls == 1

    def test_the_repair_prompt_carries_the_schema_and_the_sqlite_message(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection
    ) -> None:
        """The model needs both to fix anything, and both are values, never template source."""
        graph = build_graph(generation=(BROKEN_SQL,), repair=(PLAYER_SQL,))

        graph.query.plan(_ask(), ro_conn)

        prompt = graph.repair.prompts[0]
        assert "Playerz" in prompt
        assert "no such table" in prompt
        assert "Player_Name" in prompt

    def test_a_statement_that_never_recovers_exhausts_the_attempts_once(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection
    ) -> None:
        """``sql_repair_attempts`` bounds the spend; the client never sees the SQLite text."""
        graph = build_graph(generation=(BROKEN_SQL,), repair=(BROKEN_SQL,), attempts=2)

        with pytest.raises(SqlGenerationError) as raised:
            graph.query.plan(_ask(), ro_conn)

        assert graph.repair.calls == 2
        assert "Playerz" not in raised.value.message


class TestSummaryPlannerEndToEnd:
    """/summary: the pipeline plus an entity hint."""

    def test_the_extracted_entity_fills_its_own_slot(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection
    ) -> None:
        """The hint is added to the prompt; it never replaces the question."""
        question = "Summarise Virat Kohli's batting record."
        graph = build_graph(entity=("Virat Kohli",), prose=("Kohli scored heavily.",))

        result = graph.summary.plan(_ask(question), ro_conn)

        prompt = graph.generation.prompts[0]
        assert "The question is about:" in prompt
        assert question in prompt
        assert result.summary == "Kohli scored heavily."

    def test_no_named_entity_leaves_the_hint_out(self, graph: Graph, ro_conn: sqlite3.Connection) -> None:
        """ "NONE" means no slot, not the literal word in the prompt."""
        graph.summary.plan(_ask(), ro_conn)

        assert "The question is about:" not in graph.generation.prompts[0]

    def test_a_failing_entity_call_does_not_fail_the_request(
        self, graph: Graph, ro_conn: sqlite3.Connection, failing_chat_model
    ) -> None:
        """The hint is optional, so losing it degrades the answer rather than the request."""
        planner = SummaryPlanner(
            pipeline=graph.pipeline,
            result_formatting=graph.query.result_formatting,
            entity_llm=failing_chat_model,
        )

        result = planner.plan(_ask(), ro_conn)

        assert result.row_count > 0
        assert "The question is about:" not in graph.generation.prompts[0]


class TestWhatIfPlannerEndToEnd:
    """/what-if: real rows first, then a projection, then one prose answer."""

    def test_the_projection_is_folded_into_the_answer(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection, player_count: int
    ) -> None:
        """Both model stages run once, and the formatter is given the projection."""
        graph = build_graph(analysis=("Totals would rise by about 10%.",), prose=("Roughly 10% more runs.",))

        result = graph.what_if.plan(_ask("What if every player batted one place higher?"), ro_conn)

        assert result.summary == "Roughly 10% more runs."
        assert result.row_count == player_count
        assert graph.analysis.calls == 1
        assert "Totals would rise by about 10%." in graph.prose.prompts[0]

    def test_the_projection_sees_the_real_rows(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection
    ) -> None:
        """A what-if is anchored to data, so the rows must reach the analysis prompt."""
        graph = build_graph()

        graph.what_if.plan(_ask("What if Kohli had opened every innings?"), ro_conn)

        assert "Virat Kohli" in graph.analysis.prompts[0]


class TestH2HPlannerEndToEnd:
    """/h2h: two directions, one answer, and the label that distinguishes them."""

    def test_both_direction_labels_reach_the_formatter(
        self, graph: Graph, ro_conn: sqlite3.Connection, player_count: int
    ) -> None:
        """The label is the only thing saying which side a row belongs to."""
        request = H2HRequest(entity1="Virat Kohli", entity2="Lasith Malinga", compare_by="player")

        result = graph.h2h.plan(request, ro_conn)

        prompt = graph.prose.prompts[0]
        assert "Virat Kohli vs Lasith Malinga" in prompt
        assert "Lasith Malinga vs Virat Kohli" in prompt
        assert result.row_count == player_count * 2

    def test_a_generated_comparison_column_cannot_overwrite_the_label(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Regression: ``{COMPARISON_COLUMN: label, **row}`` let the row's own key win.

        A generated column aliased ``comparison`` - which nothing stops a model
        from writing - replaced the direction label on every row, so both
        directions arrived at the formatter indistinguishable and the prose could
        attribute one entity's figures to the other. SQLite does not
        disambiguate it: the clash is between the planner's dict key and the
        row's, not between two SQL columns.
        """
        graph = build_graph(generation=(f"SELECT Player_Name AS {COMPARISON_COLUMN} FROM Player LIMIT 2",))
        request = H2HRequest(entity1="Virat Kohli", entity2="Lasith Malinga", compare_by="player")

        with caplog.at_level("WARNING"):
            graph.h2h.plan(request, ro_conn)

        prompt = graph.prose.prompts[0]
        assert f'"{COMPARISON_COLUMN}": "Virat Kohli vs Lasith Malinga"' in prompt
        assert f'"{COMPARISON_COLUMN}": "Lasith Malinga vs Virat Kohli"' in prompt
        # The generated column's own value must not be what the formatter reads
        # as the direction - that is precisely the overwrite being guarded against.
        assert f'"{COMPARISON_COLUMN}": "Rohit Sharma"' not in prompt
        assert COMPARISON_COLUMN in caplog.text

    def test_one_failing_direction_still_answers(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection, player_count: int
    ) -> None:
        """ "Bowler X against batsman Y" can legitimately have no answer one way round."""
        graph = build_graph(generation=(PLAYER_SQL, "DROP TABLE Player"))
        request = H2HRequest(entity1="Virat Kohli", entity2="Lasith Malinga", compare_by="player")

        result = graph.h2h.plan(request, ro_conn)

        assert result.row_count == player_count
        assert graph.prose.calls == 1

    def test_both_directions_failing_raises(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection
    ) -> None:
        """Nothing to compare is a failure, not an empty success."""
        graph = build_graph(generation=("DROP TABLE Player",))
        request = H2HRequest(entity1="Virat Kohli", entity2="Lasith Malinga", compare_by="player")

        with pytest.raises(SqlGuardError):
            graph.h2h.plan(request, ro_conn)

        assert graph.prose.calls == 0

    def test_a_team_comparison_asks_a_team_question(self, graph: Graph, ro_conn: sqlite3.Connection) -> None:
        """``compare_by`` chooses the phrasing, which is what steers retrieval."""
        request = H2HRequest(entity1="Mumbai Indians", entity2="Chennai Super Kings", compare_by="team")

        graph.h2h.plan(request, ro_conn)

        assert "team Mumbai Indians" in graph.generation.prompts[0]


class TestRequestBudget:
    """The per-request wall clock, which nothing bounded before."""

    def test_an_exhausted_budget_stops_before_the_first_model_call(
        self, graph: Graph, ro_conn: sqlite3.Connection
    ) -> None:
        """Checked *before* the call, so the concurrency slot is freed instead of held."""
        with pytest.raises(SqlExecutionError) as raised:
            graph.pipeline.execute(PLAYER_QUESTION, ro_conn, deadline=Deadline(budget_s=-1.0))

        assert graph.selection.calls == 0
        assert "table_selection" in (raised.value.detail or "")

    def test_the_client_message_names_no_internals(self, graph: Graph, ro_conn: sqlite3.Connection) -> None:
        """A timeout is a user-facing condition, but the budget figure is not the user's business."""
        with pytest.raises(SqlExecutionError) as raised:
            graph.pipeline.execute(PLAYER_QUESTION, ro_conn, deadline=Deadline(budget_s=-1.0))

        assert "budget" not in raised.value.message.lower()
        assert "too long" in raised.value.message.lower()

    def test_a_live_budget_does_not_interfere(self, graph: Graph, ro_conn: sqlite3.Connection) -> None:
        """The guard must be invisible on every request that finishes in time."""
        execution = graph.pipeline.execute(PLAYER_QUESTION, ro_conn, deadline=Deadline(budget_s=60.0))

        assert execution.result.rows

    def test_the_default_budget_comes_from_settings(self, env) -> None:
        """Overridable, because the right value depends on the host's own timeout."""
        env.set(REQUEST_BUDGET_S="7.5")

        assert Deadline().remaining_s == pytest.approx(7.5, abs=0.5)

    def test_a_planner_without_one_still_gets_a_budget(
        self, graph: Graph, ro_conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Every planner is bounded, including a direct call that passes nothing."""
        graph.spy_on_deadlines(monkeypatch)

        graph.query.plan(_ask(), ro_conn)

        assert len(graph.executed_deadlines) == 1
        assert isinstance(graph.executed_deadlines[0], Deadline)

    def test_both_head_to_head_directions_share_one_budget(
        self, graph: Graph, ro_conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Identity, not presence: a budget per direction would let /h2h take twice as long."""
        graph.spy_on_deadlines(monkeypatch)
        request = H2HRequest(entity1="Virat Kohli", entity2="Lasith Malinga", compare_by="player")

        graph.h2h.plan(request, ro_conn)

        assert len(graph.executed_deadlines) == 2
        assert graph.executed_deadlines[0] is graph.executed_deadlines[1]

    def test_an_exhausted_budget_fails_a_head_to_head_rather_than_half_answering(
        self, graph: Graph, ro_conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Both directions hit the same spent budget, so the pair fails without calling a model.

        The clock is replaced rather than raced: a real budget small enough to
        expire between two statements would make this test a coin toss.
        """
        monkeypatch.setattr(h2h_module, "Deadline", lambda: Deadline(budget_s=-1.0))
        request = H2HRequest(entity1="Virat Kohli", entity2="Lasith Malinga", compare_by="player")

        with pytest.raises(SqlExecutionError):
            graph.h2h.plan(request, ro_conn)

        assert graph.selection.calls == 0
        assert graph.prose.calls == 0


class TestCatalogueScans:
    """``sqlite_master`` is read once per request, not once per helper call."""

    def test_one_request_scans_the_catalogue_once(self, graph: Graph, ro_conn: sqlite3.Connection) -> None:
        """Re-listing per ``table_info`` turned a five-table selection into ~13 scans.

        On a 0.1-CPU instance that is pure waste: the pipeline already knows the
        table set and now passes it down to the selection agent, the schema
        builder and both introspection helpers.
        """
        scans: list[str] = []
        ro_conn.set_trace_callback(lambda statement: scans.append(statement))
        try:
            graph.query.plan(_ask(), ro_conn)
        finally:
            ro_conn.set_trace_callback(None)

        assert len([statement for statement in scans if "sqlite_master" in statement]) == 1

    def test_a_multi_table_selection_does_not_multiply_the_scans(
        self, build_graph: Callable[..., Graph], ro_conn: sqlite3.Connection
    ) -> None:
        """The count must not grow with the number of tables the model picks."""
        graph = build_graph(selection=('["Player", "Match", "Season", "Team", "Player_Match"]',))
        scans: list[str] = []
        ro_conn.set_trace_callback(lambda statement: scans.append(statement))
        try:
            graph.query.plan(_ask(), ro_conn)
        finally:
            ro_conn.set_trace_callback(None)

        assert len([statement for statement in scans if "sqlite_master" in statement]) == 1


class TestThroughTheApi:
    """The last link: a real planner behind a real route, mapped onto the response model."""

    @pytest.fixture
    def real_client(self, graph: Graph, tmp_db: Path) -> Iterator[TestClient]:
        """Yield a client whose endpoints are served by the real agent graph.

        Args:
            graph: The graph built over scripted models.
            tmp_db: The miniature snapshot every request reads.

        Yields:
            A client with only the two process-wide dependencies overridden.
        """
        application = _application(graph, tmp_db)
        try:
            yield TestClient(application)
        finally:
            application.dependency_overrides.clear()

    @pytest.mark.parametrize("path", ["/summary", "/query", "/what-if"])
    def test_a_question_endpoint_answers_from_the_real_pipeline(
        self, real_client: TestClient, path: str, player_count: int
    ) -> None:
        """``PlanResult`` reaches the client as ``AnswerResponse``, field for field."""
        response = real_client.post(path, json={"query": PLAYER_QUESTION})

        assert response.status_code == 200
        assert response.json() == {
            "summary": "Five players appear in the dataset.",
            "row_count": player_count,
            "truncated": False,
        }

    def test_head_to_head_answers_from_the_real_pipeline(self, real_client: TestClient, player_count: int) -> None:
        """Both directions are merged into one row count before the response is built."""
        response = real_client.post(
            "/h2h",
            json={"entity1": "Virat Kohli", "entity2": "Lasith Malinga", "compare_by": "player"},
        )

        assert response.status_code == 200
        assert response.json()["row_count"] == player_count * 2

    def test_a_guard_rejection_becomes_400_without_the_statement(
        self, build_graph: Callable[..., Graph], tmp_db: Path
    ) -> None:
        """The whole point of the typed errors: the generated SQL stays in the log."""
        graph = build_graph(generation=("DROP TABLE Player",))
        application = _application(graph, tmp_db)
        try:
            response = TestClient(application).post("/query", json={"query": PLAYER_QUESTION})
        finally:
            application.dependency_overrides.clear()

        assert response.status_code == 400
        assert "DROP" not in response.text
        assert set(response.json()) == {"detail", "code", "request_id"}

    def test_an_oversized_question_never_reaches_a_planner(self, real_client: TestClient, graph: Graph) -> None:
        """The body cap is outside the route, so a huge payload costs no pipeline work."""
        response = real_client.post("/query", json={"query": "a" * 200_000})

        assert response.status_code == 413
        assert graph.selection.calls == 0
