"""The read-only SQL guard and the authorizer allowlist.

Two independent layers are tested here, and the second test class exists because
the first layer is *not sufficient*: ``ATTACH DATABASE`` runs happily on a
``mode=ro`` connection, which
:func:`test_attach_succeeds_on_a_plain_read_only_connection` proves on this
machine before :func:`test_authorizer_denies_attach` shows the authorizer
stopping it. Dropping ``set_authorizer`` would therefore reopen a hole that a
reader of ``mode=ro`` alone would assume was closed.
"""

import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest

from python_backend.db import assert_select_only, list_tables, run_select
from python_backend.errors import SqlGuardError

ACCEPTED_STATEMENTS = [
    pytest.param("SELECT Player_Name FROM Player", id="plain-select"),
    pytest.param("select player_name from player", id="lowercase-select"),
    pytest.param("  \n SELECT 1 \n ", id="surrounding-whitespace"),
    pytest.param("SELECT Player_Name FROM Player;", id="trailing-semicolon"),
    pytest.param("SELECT 1; ; ", id="trailing-empty-statements"),
    pytest.param("SELECT 1 -- trailing line comment", id="line-comment"),
    pytest.param("/* leading block comment */ SELECT 1", id="block-comment"),
    pytest.param(
        "WITH top AS (SELECT Player_Id FROM Player) SELECT * FROM top",
        id="with-select",
    ),
    pytest.param(
        "WITH RECURSIVE counter(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM counter WHERE n < 5) SELECT n FROM counter",
        id="with-recursive",
    ),
    pytest.param("SELECT 'drop table Player' AS note", id="forbidden-word-in-string-literal"),
    pytest.param('SELECT Player_Name AS "delete" FROM Player', id="forbidden-word-as-quoted-identifier"),
    pytest.param("SELECT 'it''s fine' AS note", id="escaped-quote-in-literal"),
]

FORBIDDEN_STATEMENTS = [
    pytest.param("DROP TABLE Player", id="drop"),
    pytest.param("DELETE FROM Player", id="delete"),
    pytest.param("UPDATE Player SET Player_Name = 'x'", id="update"),
    pytest.param("INSERT INTO Player VALUES (9, 'x', 'y', 'z')", id="insert"),
    pytest.param("ALTER TABLE Player ADD COLUMN x TEXT", id="alter"),
    pytest.param("CREATE TABLE evil (x TEXT)", id="create"),
    pytest.param("PRAGMA table_info('Player')", id="pragma"),
    pytest.param("ATTACH DATABASE '/tmp/other.db' AS other", id="attach"),
    pytest.param("DETACH DATABASE other", id="detach"),
    pytest.param("VACUUM", id="vacuum"),
    pytest.param("BEGIN; SELECT 1", id="begin"),
    pytest.param("REINDEX Player", id="reindex"),
    pytest.param("ANALYZE Player", id="analyze"),
]

REJECTED_SHAPES = [
    pytest.param("", id="empty"),
    pytest.param("   \n\t ", id="whitespace-only"),
    pytest.param("-- only a comment", id="comment-only"),
    pytest.param("/* only a comment */", id="block-comment-only"),
    pytest.param("SELECT 1; SELECT 2", id="two-statements"),
    pytest.param("SELECT 1; DROP TABLE Player", id="select-then-drop"),
    pytest.param("SELECT 1 /* unterminated", id="unterminated-block-comment"),
    pytest.param("SELECT 'unterminated", id="unterminated-string-literal"),
    pytest.param("EXPLAIN SELECT 1", id="explain-prefix"),
    pytest.param("I cannot answer that question.", id="prose"),
    pytest.param("WITH top AS (VALUES (1)) INSERT INTO Player SELECT 1", id="with-then-insert"),
    pytest.param("SELECT * FROM Player WHERE Player_Id = ?", id="qmark-parameter"),
    pytest.param("SELECT * FROM Player WHERE Player_Id = :pid", id="named-parameter"),
]


class TestStatementGuard:
    """:func:`~python_backend.db.assert_select_only` - the statement layer."""

    @pytest.mark.parametrize("statement", ACCEPTED_STATEMENTS)
    def test_accepts_read_only_statements(self, statement: str) -> None:
        """A single SELECT or WITH...SELECT survives the guard."""
        normalised = assert_select_only(statement)

        assert normalised
        assert not normalised.endswith(";")
        assert normalised == normalised.strip()

    @pytest.mark.parametrize("statement", FORBIDDEN_STATEMENTS)
    def test_rejects_write_and_meta_statements(self, statement: str) -> None:
        """DDL, DML and meta statements are refused by keyword, not by prefix alone."""
        with pytest.raises(SqlGuardError):
            assert_select_only(statement)

    @pytest.mark.parametrize("statement", REJECTED_SHAPES)
    def test_rejects_unusable_shapes(self, statement: str) -> None:
        """Empty, multi-statement, unterminated, parameterised and prose inputs are refused."""
        with pytest.raises(SqlGuardError):
            assert_select_only(statement)

    def test_strips_a_trailing_comment_so_it_cannot_swallow_the_row_cap(self) -> None:
        """The returned form is what ``run_select`` wraps, so ``-- ...`` must already be gone.

        Without this, ``SELECT 1 -- x`` would become
        ``SELECT * FROM (SELECT 1 -- x) LIMIT ?`` and the injected cap would be
        inside the comment.
        """
        assert assert_select_only("SELECT 1 -- and now a comment") == "SELECT 1"

    def test_rejects_a_select_hidden_behind_a_forbidden_keyword(self) -> None:
        """A statement that starts with SELECT but names a write keyword is still refused."""
        with pytest.raises(SqlGuardError):
            assert_select_only("SELECT 1 FROM Player; DROP TABLE Player")

    def test_error_detail_is_not_the_client_message(self) -> None:
        """The rejected statement goes to ``detail`` (logs) and never to ``message``."""
        with pytest.raises(SqlGuardError) as raised:
            assert_select_only("DROP TABLE Player")

        assert "DROP" not in raised.value.message
        assert raised.value.http_status == 400
        assert raised.value.code == "sql_guard"

    def test_multi_statement_count_is_reported_internally(self) -> None:
        """Two statements are reported as a count, with no SQL in the client message."""
        with pytest.raises(SqlGuardError) as raised:
            assert_select_only("SELECT 1; SELECT 2")

        assert "found 2" in (raised.value.detail or "")
        assert "SELECT" not in raised.value.message


class TestAuthorizer:
    """``set_authorizer`` - the layer that ``mode=ro`` does not provide."""

    def test_attach_succeeds_on_a_plain_read_only_connection(
        self, tmp_path: Path, make_db: Callable[..., Path], player_count: int
    ) -> None:
        """``mode=ro`` alone does **not** block ATTACH.

        This is the premise of the whole authorizer layer, asserted rather than
        assumed: if a future SQLite release starts refusing ATTACH on a read-only
        connection this test fails, and the comment in ``db.py`` justifying the
        authorizer can be revisited.
        """
        main_db = make_db(tmp_path / "main.db")
        other_db = make_db(tmp_path / "other.db", tables=("Player",))
        unguarded = sqlite3.connect(f"{main_db.as_uri()}?mode=ro", uri=True)
        try:
            unguarded.execute("ATTACH DATABASE ? AS other", (str(other_db),))
            attached = unguarded.execute("SELECT count(*) FROM other.Player").fetchone()[0]
        finally:
            unguarded.close()

        assert attached == player_count

    def test_authorizer_denies_attach(
        self, ro_conn: sqlite3.Connection, tmp_path: Path, make_db: Callable[..., Path]
    ) -> None:
        """ATTACH on a guarded connection is refused by the authorizer."""
        other_db = make_db(tmp_path / "other.db", tables=("Player",))

        with pytest.raises(sqlite3.DatabaseError) as raised:
            ro_conn.execute("ATTACH DATABASE ? AS other", (str(other_db),))

        assert getattr(raised.value, "sqlite_errorname", "") == "SQLITE_AUTH"

    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param("PRAGMA table_info('Player')", id="pragma"),
            pytest.param("CREATE TABLE evil (x TEXT)", id="create"),
            pytest.param("DROP TABLE Player", id="drop"),
            pytest.param("INSERT INTO Player VALUES (9, 'x', 'y', 'z')", id="insert"),
            pytest.param("UPDATE Player SET Player_Name = 'x'", id="update"),
            pytest.param("DELETE FROM Player", id="delete"),
        ],
    )
    def test_authorizer_denies_writes_and_pragmas_bypassing_the_guard(
        self, ro_conn: sqlite3.Connection, statement: str
    ) -> None:
        """Code that reaches the connection directly still cannot write or introspect."""
        with pytest.raises(sqlite3.DatabaseError) as raised:
            ro_conn.execute(statement)

        assert getattr(raised.value, "sqlite_errorname", "") == "SQLITE_AUTH"

    def test_authorizer_denies_load_extension(self, ro_conn: sqlite3.Connection) -> None:
        """``load_extension`` cannot run, even though SQLITE_FUNCTION is allowed.

        The denial is asserted by message rather than by ``sqlite_errorname``
        because SQLite reports a refused *function* as ``SQLITE_ERROR`` - see
        :meth:`test_a_denied_function_is_still_classified_as_a_guard_rejection`.
        """
        with pytest.raises(sqlite3.DatabaseError) as raised:
            ro_conn.execute("SELECT load_extension('evil.so')")

        assert "not authorized" in str(raised.value)

    @pytest.mark.parametrize(
        "statement",
        [
            pytest.param("SELECT name, sql FROM sqlite_master", id="sqlite_master"),
            pytest.param("SELECT name FROM sqlite_schema", id="sqlite_schema"),
            pytest.param("SELECT * FROM sqlite_master WHERE type = 'table'", id="filtered-sqlite_master"),
            pytest.param("SELECT m.name FROM sqlite_master AS m", id="aliased-sqlite_master"),
        ],
    )
    def test_generated_sql_cannot_read_the_catalogue(self, ro_conn: sqlite3.Connection, statement: str) -> None:
        """``sqlite_master`` holds the DDL of every table, including the ones this question left out.

        ``SQLITE_READ`` was allowlisted for every table name, so a generated
        statement could read complete ``CREATE TABLE`` text - columns, primary
        keys, foreign keys - for all 21 tables. Those rows then flow into the
        result-formatting prompt as "result rows", where the model is told to
        answer from them, so a prompt-injected question could have the whole
        schema echoed back in the user-visible answer. The statement passes
        :func:`~python_backend.db.assert_select_only` cleanly - no forbidden
        keyword matches ``sqlite_master`` - which is why the authorizer has to be
        the layer that stops it.
        """
        with pytest.raises(SqlGuardError):
            run_select(ro_conn, statement)

    def test_the_module_can_still_read_the_catalogue_itself(self, ro_conn: sqlite3.Connection) -> None:
        """The denial is scoped to generated SQL: ``list_tables`` is the allowlist's own source.

        Closing the read entirely would break the table allowlist every other
        layer checks against, so the window is opened explicitly by
        ``_introspection_scope`` and by nothing else.
        """
        assert "Player" in list_tables(ro_conn)

    def test_a_table_whose_name_merely_starts_with_sqlite_is_not_special(self, ro_conn: sqlite3.Connection) -> None:
        """The prefix check must not become a way to hide a real table from the model."""
        assert [name for name in list_tables(ro_conn) if name.lower().startswith("sqlite_")] == []

    def test_ordinary_functions_are_still_allowed(self, ro_conn: sqlite3.Connection) -> None:
        """The function allowlist must not break normal SQL."""
        result = run_select(ro_conn, "SELECT upper(Player_Name) AS name FROM Player ORDER BY Player_Id")

        assert result.rows[0][0] == "VIRAT KOHLI"

    def test_recursive_cte_is_allowed(self, ro_conn: sqlite3.Connection) -> None:
        """SQLITE_RECURSIVE is on the allowlist, so a bounded recursive CTE runs."""
        result = run_select(
            ro_conn,
            "WITH RECURSIVE counter(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM counter WHERE n < 4) "
            "SELECT n FROM counter",
        )

        assert [row[0] for row in result.rows] == [1, 2, 3, 4]

    def test_a_denied_function_is_still_classified_as_a_guard_rejection(self, ro_conn: sqlite3.Connection) -> None:
        """A refused *function* becomes ``SqlGuardError``, despite its ``SQLITE_ERROR`` code.

        ``load_extension('x.so')`` is the one denial that can get past the
        statement guard - it is an ordinary function call inside a plain SELECT -
        and SQLite classifies a refused function as ``SQLITE_ERROR`` rather than
        the ``SQLITE_AUTH`` a refused *action* gets. Matching only the latter let
        this escape as a bare :class:`sqlite3.Error`, which the repair loop then
        treated as a repairable SQL fault: up to ``sql_repair_attempts`` model
        round trips on a statement that can never succeed, answered 502
        ``sql_generation`` instead of 400 ``sql_guard``. Both denial shapes are
        now recognised, so neither is retried through the LLM.
        """
        with pytest.raises(SqlGuardError):
            run_select(ro_conn, "SELECT load_extension('evil.so')")

    def test_both_denial_shapes_are_recognised(self, ro_conn: sqlite3.Connection) -> None:
        """The action form and the function form must classify the same way.

        This is the pair that makes the previous test more than an assertion
        about one builtin: a denied action reports ``SQLITE_AUTH`` and a denied
        function reports ``SQLITE_ERROR``, and the guard has to catch both.
        """
        for statement in ("SELECT * FROM pragma_database_list", "SELECT load_extension('evil.so')"):
            with pytest.raises(SqlGuardError):
                run_select(ro_conn, statement)
