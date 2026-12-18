"""Reading a statement out of a model reply, and the bounded repair loop.

:data:`RECORDED_REPAIR_REPLY` is the shape the old loop could not survive
(be-4): the previous ``_strip_markdown`` *deleted* the fence markers with
``re.sub`` and kept the surrounding analysis, so English prose plus SQL arrived
at ``cursor.execute`` as one blob, failed with a fresh syntax error, and the next
attempt was fed something worse - while the original, nearly-correct statement
was thrown away.
"""

import sqlite3
from collections.abc import Callable

import pytest

from python_backend.agents.sql_debugging import GIVE_UP_SENTINEL, SQLDebuggingAgent
from python_backend.agents.text_to_sql import extract_sql
from python_backend.db import assert_select_only
from python_backend.errors import SqlGenerationError, SqlGuardError, UpstreamLLMError
from python_backend.schema_context import build_schema_context

RECORDED_REPAIR_REPLY = """Looking at the error, the problem is that the column `Name` does not exist on
`Player`; the schema calls it `Player_Name`.

1. The statement references a column that is not in the schema.
2. Substituting the real column name fixes it.

```sql
SELECT Player_Name FROM Player ORDER BY Player_Id
```

Hope that helps! Let me know if you would like the result ordered differently.
"""
"""A verbatim prose-plus-fenced-block reply, the kind the repair prompt used to invite."""

REPAIRED_STATEMENT = "SELECT Player_Name FROM Player ORDER BY Player_Id"
"""The only part of :data:`RECORDED_REPAIR_REPLY` that may reach the database."""

BROKEN_STATEMENT = "SELECT Name FROM Player"
"""Passes the guard, fails in SQLite: ``Name`` is spelled ``Player_Name``."""


@pytest.fixture
def schema_text(ro_conn: sqlite3.Connection) -> str:
    """Return the rendered schema the repair prompt is given."""
    return build_schema_context(ro_conn, ["Player"]).render()


class TestExtractSql:
    """:func:`~python_backend.agents.text_to_sql.extract_sql`."""

    def test_only_the_statement_survives_a_prose_plus_fence_reply(self) -> None:
        """The fenced block is captured; the analysis around it is discarded."""
        assert extract_sql(RECORDED_REPAIR_REPLY) == REPAIRED_STATEMENT

    def test_the_extracted_statement_passes_the_guard(self) -> None:
        """Extraction and the guard agree, which is what makes the repair loop able to succeed."""
        assert assert_select_only(extract_sql(RECORDED_REPAIR_REPLY)) == REPAIRED_STATEMENT

    def test_the_whole_reply_would_not_pass_the_guard(self) -> None:
        """The contrast that makes the previous test meaningful: the raw reply is refused."""
        with pytest.raises(SqlGuardError):
            assert_select_only(RECORDED_REPAIR_REPLY)

    @pytest.mark.parametrize(
        "reply",
        [
            pytest.param("```sql\nSELECT 1\n```", id="tagged-fence"),
            pytest.param("```\nSELECT 1\n```", id="untagged-fence"),
            pytest.param("```SQL\nSELECT 1\n```", id="uppercase-tag"),
            pytest.param("Here you go:\n```sql\nSELECT 1\n```\nenjoy", id="fence-with-prose"),
            pytest.param("SELECT 1", id="bare-statement"),
            pytest.param("  SELECT 1  \n", id="padded-statement"),
            pytest.param("Certainly. Here is the query:\nSELECT 1", id="preamble-then-own-line"),
        ],
    )
    def test_common_reply_shapes_reduce_to_the_statement(self, reply: str) -> None:
        """Every shape a model actually emits yields the statement alone."""
        assert extract_sql(reply) == "SELECT 1"

    def test_only_the_first_fenced_block_is_used(self) -> None:
        """A chatty reply with two blocks must not concatenate them into two statements."""
        reply = "First try:\n```sql\nSELECT 1\n```\nor maybe:\n```sql\nSELECT 2\n```"

        assert extract_sql(reply) == "SELECT 1"

    def test_prose_is_returned_untouched_for_the_guard_to_refuse(self) -> None:
        """The statement opener is anchored to the start of a line on purpose.

        An unanchored search would treat the ordinary English "with" in "I cannot
        help with that" as the start of the statement and hand the guard a
        plausible-looking fragment.
        """
        reply = "I cannot help with that request."

        assert extract_sql(reply) == reply
        with pytest.raises(SqlGuardError):
            assert_select_only(extract_sql(reply))

    def test_an_empty_reply_stays_empty(self) -> None:
        """Nothing in means nothing out; the caller treats that as "no statement"."""
        assert extract_sql("   \n  ") == ""

    def test_the_agent_reads_a_reply_the_same_way_the_generator_does(
        self, fake_chat_model: Callable[..., object]
    ) -> None:
        """Generation and repair must not drift apart in how they read a reply.

        Asserted through ``_repair`` rather than through a passthrough method:
        the agent calls :func:`extract_sql` directly, so what matters is that a
        prose-plus-fence repair reply yields the same statement the generator
        would have taken from it.
        """
        agent = SQLDebuggingAgent(llm=fake_chat_model(RECORDED_REPAIR_REPLY), attempts=1)

        repaired = agent._repair("SELECT 1", sqlite3.OperationalError("no such column: x"), "Player(Player_Id)")

        assert repaired == extract_sql(RECORDED_REPAIR_REPLY)


class TestRepairLoop:
    """:meth:`~python_backend.agents.sql_debugging.SQLDebuggingAgent.debug_sql`."""

    def test_a_prose_plus_fence_repair_is_executed(
        self, ro_conn: sqlite3.Connection, schema_text: str, fake_chat_model, player_count: int
    ) -> None:
        """The recorded reply repairs a genuinely broken statement end to end."""
        model = fake_chat_model(RECORDED_REPAIR_REPLY)
        agent = SQLDebuggingAgent(llm=model, attempts=2)

        executed = agent.debug_sql(BROKEN_STATEMENT, ro_conn, schema_text)

        assert executed.sql == REPAIRED_STATEMENT
        assert len(executed.result.rows) == player_count
        assert model.calls == 1

    def test_a_working_statement_costs_no_repair_call(
        self, ro_conn: sqlite3.Connection, schema_text: str, fake_chat_model
    ) -> None:
        """The happy path never reaches the model."""
        model = fake_chat_model(RECORDED_REPAIR_REPLY)
        agent = SQLDebuggingAgent(llm=model, attempts=2)

        executed = agent.debug_sql(REPAIRED_STATEMENT, ro_conn, schema_text)

        assert executed.sql == REPAIRED_STATEMENT
        assert model.calls == 0

    def test_an_empty_result_is_a_success_not_a_retry(
        self, ro_conn: sqlite3.Connection, schema_text: str, fake_chat_model
    ) -> None:
        """Regression (be-5): "no matching data" must not burn repair round trips.

        The dataset ends in 2016, so a question about a later season or an absent
        player lands here routinely. The old code raised
        ``sqlite3.Error("No rows returned")`` and spent two model calls before
        reporting "SQL failed after 3 attempts".
        """
        model = fake_chat_model(RECORDED_REPAIR_REPLY)
        agent = SQLDebuggingAgent(llm=model, attempts=2)

        executed = agent.debug_sql(
            "SELECT Player_Name FROM Player WHERE Country_Name = 'Atlantis'", ro_conn, schema_text
        )

        assert executed.result.rows == []
        assert executed.result.truncated is False
        assert model.calls == 0

    def test_a_guard_rejection_of_the_generated_statement_is_not_retried(
        self, ro_conn: sqlite3.Connection, schema_text: str, fake_chat_model
    ) -> None:
        """Repair cannot fix "this is not read-only SQL", so no model call is made."""
        model = fake_chat_model(RECORDED_REPAIR_REPLY)
        agent = SQLDebuggingAgent(llm=model, attempts=2)

        with pytest.raises(SqlGuardError):
            agent.debug_sql("DROP TABLE Player", ro_conn, schema_text)

        assert model.calls == 0

    def test_a_guard_rejected_repair_falls_back_to_the_original(
        self, ro_conn: sqlite3.Connection, schema_text: str, fake_chat_model
    ) -> None:
        """A dangerous "correction" is discarded; the original statement is retried instead.

        The failure that escapes is ``SqlGenerationError`` for the *original*
        statement, not ``SqlGuardError`` for the repair - the model's bad
        suggestion never becomes the thing the client is told about.
        """
        model = fake_chat_model("```sql\nDROP TABLE Player\n```")
        agent = SQLDebuggingAgent(llm=model, attempts=2)

        with pytest.raises(SqlGenerationError) as raised:
            agent.debug_sql(BROKEN_STATEMENT, ro_conn, schema_text)

        assert model.calls == 1
        assert BROKEN_STATEMENT in (raised.value.detail or "")

    def test_the_give_up_sentinel_stops_the_loop(
        self, ro_conn: sqlite3.Connection, schema_text: str, fake_chat_model
    ) -> None:
        """A model that declines is believed, rather than asked again."""
        model = fake_chat_model(GIVE_UP_SENTINEL)
        agent = SQLDebuggingAgent(llm=model, attempts=3)

        with pytest.raises(SqlGenerationError):
            agent.debug_sql(BROKEN_STATEMENT, ro_conn, schema_text)

        assert model.calls == 1

    def test_a_statementless_repair_stops_the_loop(
        self, ro_conn: sqlite3.Connection, schema_text: str, fake_chat_model
    ) -> None:
        """An empty reply is not fed back as a candidate."""
        model = fake_chat_model("   ")
        agent = SQLDebuggingAgent(llm=model, attempts=3)

        with pytest.raises(SqlGenerationError):
            agent.debug_sql(BROKEN_STATEMENT, ro_conn, schema_text)

        assert model.calls == 1

    def test_zero_attempts_disables_repair(
        self, ro_conn: sqlite3.Connection, schema_text: str, fake_chat_model
    ) -> None:
        """``SQL_REPAIR_ATTEMPTS=0`` means the first SQL fault is final."""
        model = fake_chat_model(RECORDED_REPAIR_REPLY)
        agent = SQLDebuggingAgent(llm=model, attempts=0)

        with pytest.raises(SqlGenerationError):
            agent.debug_sql(BROKEN_STATEMENT, ro_conn, schema_text)

        assert model.calls == 0

    def test_the_attempt_budget_is_bounded(
        self, ro_conn: sqlite3.Connection, schema_text: str, fake_chat_model
    ) -> None:
        """A model that keeps returning a broken statement is asked exactly ``attempts`` times."""
        model = fake_chat_model(f"```sql\n{BROKEN_STATEMENT}\n```")
        agent = SQLDebuggingAgent(llm=model, attempts=2)

        with pytest.raises(SqlGenerationError):
            agent.debug_sql(BROKEN_STATEMENT, ro_conn, schema_text)

        assert model.calls == 2

    def test_the_sqlite_message_stays_out_of_the_client_message(
        self, ro_conn: sqlite3.Connection, schema_text: str, fake_chat_model
    ) -> None:
        """SQLite text names real tables and columns, so it belongs in ``detail`` only."""
        agent = SQLDebuggingAgent(llm=fake_chat_model(GIVE_UP_SENTINEL), attempts=0)

        with pytest.raises(SqlGenerationError) as raised:
            agent.debug_sql(BROKEN_STATEMENT, ro_conn, schema_text)

        assert "no such column" in (raised.value.detail or "")
        assert "no such column" not in raised.value.message
        assert "Player" not in raised.value.message
        assert raised.value.http_status == 502

    def test_a_provider_failure_during_repair_is_typed(
        self, ro_conn: sqlite3.Connection, schema_text: str, failing_chat_model
    ) -> None:
        """An unreachable provider becomes ``UpstreamLLMError``, never a raw transport error."""
        agent = SQLDebuggingAgent(llm=failing_chat_model, attempts=2)

        with pytest.raises(UpstreamLLMError) as raised:
            agent.debug_sql(BROKEN_STATEMENT, ro_conn, schema_text)

        assert failing_chat_model.message not in raised.value.message
        assert raised.value.http_status == 502

    def test_negative_attempts_are_a_programming_error(self, fake_chat_model) -> None:
        """The budget is validated at construction, so a bad setting fails at boot."""
        with pytest.raises(ValueError, match="zero or more"):
            SQLDebuggingAgent(llm=fake_chat_model("unused"), attempts=-1)
