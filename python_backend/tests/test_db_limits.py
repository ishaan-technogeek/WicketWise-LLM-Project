"""The row cap, the truncation flag, column capture and the empty-result contract.

The most important test in this file is
:meth:`TestEmptyResult.test_no_matching_rows_is_not_an_error`: the previous
implementation raised ``sqlite3.Error("No rows returned")`` for a query that
legitimately matched nothing, which drove the repair loop through two extra
model round trips and then surfaced "SQL failed after 3 attempts" to a user whose
honest answer was "the database holds no matching data" (be-5). The dataset
stops at 2016, so that is a routine path, not an exotic one.
"""

import sqlite3
from pathlib import Path

import pytest

from python_backend.config import get_settings
from python_backend.db import (
    SelectResult,
    list_tables,
    read_only_connection,
    run_select,
    table_foreign_keys,
    table_info,
)
from python_backend.errors import DatabaseUnavailableError, SchemaError, SqlExecutionError
from python_backend.schema_context import build_schema_context

ALL_PLAYERS = "SELECT Player_Id, Player_Name FROM Player ORDER BY Player_Id"


class TestRowCap:
    """``max_rows`` and the ``truncated`` flag."""

    def test_cap_truncates_and_reports_it(self, ro_conn: sqlite3.Connection, player_count: int) -> None:
        """Exactly ``max_rows`` rows come back, and ``truncated`` says more existed."""
        limit = player_count - 2
        result = run_select(ro_conn, ALL_PLAYERS, max_rows=limit)

        assert len(result.rows) == limit
        assert result.truncated is True

    def test_boundary_is_not_reported_as_truncated(self, ro_conn: sqlite3.Connection, player_count: int) -> None:
        """A cap equal to the row count returns everything and is not truncated.

        This is the off-by-one that matters: ``run_select`` fetches ``limit + 1``
        rows to detect the overflow, so the boundary is where a naive
        implementation reports a phantom truncation.
        """
        result = run_select(ro_conn, ALL_PLAYERS, max_rows=player_count)

        assert len(result.rows) == player_count
        assert result.truncated is False

    def test_one_row_over_the_boundary_is_truncated(self, ro_conn: sqlite3.Connection, player_count: int) -> None:
        """One fewer than the row count is the first truncating cap."""
        result = run_select(ro_conn, ALL_PLAYERS, max_rows=player_count - 1)

        assert len(result.rows) == player_count - 1
        assert result.truncated is True

    def test_cap_above_the_row_count_returns_everything(self, ro_conn: sqlite3.Connection, player_count: int) -> None:
        """A generous cap neither truncates nor pads."""
        result = run_select(ro_conn, ALL_PLAYERS, max_rows=player_count + 50)

        assert len(result.rows) == player_count
        assert result.truncated is False

    def test_default_cap_comes_from_settings(self, env, ro_conn: sqlite3.Connection, player_count: int) -> None:
        """With ``max_rows`` omitted, ``SQL_MAX_ROWS`` applies."""
        env.set(SQL_MAX_ROWS="2")

        result = run_select(ro_conn, ALL_PLAYERS)

        assert get_settings().sql_max_rows == 2
        assert len(result.rows) == 2
        assert result.truncated is True
        assert player_count > 2

    @pytest.mark.parametrize("limit", [0, -1])
    def test_a_nonsensical_cap_is_a_programming_error(self, ro_conn: sqlite3.Connection, limit: int) -> None:
        """A cap below 1 is ``ValueError``, not a silently empty result."""
        with pytest.raises(ValueError, match="at least 1"):
            run_select(ro_conn, ALL_PLAYERS, max_rows=limit)

    def test_the_cap_survives_a_trailing_comment(self, ro_conn: sqlite3.Connection) -> None:
        """A trailing ``--`` comment cannot swallow the injected ``LIMIT``.

        The guard returns the comment-stripped statement and ``run_select`` wraps
        *that*, so ``SELECT ... -- note`` still gets capped.
        """
        result = run_select(ro_conn, f"{ALL_PLAYERS} -- show me everything", max_rows=1)

        assert len(result.rows) == 1
        assert result.truncated is True


class TestColumns:
    """``columns`` comes from ``cursor.description``, including aliases."""

    def test_columns_are_captured_from_the_cursor(self, ro_conn: sqlite3.Connection) -> None:
        """Column labels are the ones SQLite reports, in order."""
        result = run_select(ro_conn, "SELECT Player_Id, Player_Name, Country_Name FROM Player")

        assert result.columns == ["Player_Id", "Player_Name", "Country_Name"]

    def test_aliases_are_used_as_labels(self, ro_conn: sqlite3.Connection) -> None:
        """An ``AS`` alias is what the formatter sees, which is the point of labelling."""
        result = run_select(ro_conn, "SELECT count(*) AS total_players FROM Player")

        assert result.columns == ["total_players"]

    def test_rows_can_be_labelled_as_dicts(self, ro_conn: sqlite3.Connection) -> None:
        """``to_dicts`` pairs every value with its label, which is what reaches the prompt."""
        result = run_select(ro_conn, "SELECT Player_Id, Player_Name FROM Player ORDER BY Player_Id", max_rows=1)

        assert result.to_dicts() == [{"Player_Id": 1, "Player_Name": "Virat Kohli"}]

    def test_columns_are_populated_even_with_no_rows(self, ro_conn: sqlite3.Connection) -> None:
        """An empty result still describes its shape, so the formatter can name the fields."""
        result = run_select(ro_conn, "SELECT Player_Id, Player_Name FROM Player WHERE Player_Id < 0")

        assert result.columns == ["Player_Id", "Player_Name"]
        assert result.rows == []


class TestEmptyResult:
    """An empty result set is a valid answer, not a failure (regression: be-5)."""

    def test_no_matching_rows_is_not_an_error(self, ro_conn: sqlite3.Connection) -> None:
        """A query that matches nothing returns ``rows=[]`` without raising."""
        result = run_select(ro_conn, "SELECT Player_Name FROM Player WHERE Country_Name = 'Atlantis'")

        assert result == SelectResult(columns=["Player_Name"], rows=[], truncated=False)

    def test_an_empty_table_is_not_an_error(self, ro_conn: sqlite3.Connection) -> None:
        """A table with no rows at all behaves the same way."""
        result = run_select(ro_conn, "SELECT Match_Id FROM Match")

        assert result.rows == []
        assert result.truncated is False

    def test_an_aggregate_over_nothing_still_returns_a_row(self, ro_conn: sqlite3.Connection) -> None:
        """``count(*)`` over an empty table is one row of zero, which must not look truncated."""
        result = run_select(ro_conn, "SELECT count(*) AS total FROM Match")

        assert result.to_dicts() == [{"total": 0}]
        assert result.truncated is False


class TestWatchdog:
    """The statement deadline aborts a runaway query."""

    def test_an_unbounded_recursive_cte_is_aborted(self, env, ro_conn: sqlite3.Connection) -> None:
        """An infinite recursive CTE is stopped by the progress handler, not by the row cap.

        The cap alone cannot save this query: the wrapping ``LIMIT`` is applied to
        a subquery SQLite has to keep generating, so without the watchdog the
        statement pins the container's single CPU.
        """
        env.set(SQL_TIMEOUT_MS="1")

        with pytest.raises(SqlExecutionError) as raised:
            run_select(
                ro_conn,
                "WITH RECURSIVE forever(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM forever) "
                "SELECT count(*) FROM forever",
            )

        assert "too long" in raised.value.message
        assert raised.value.code == "sql_execution"
        assert raised.value.http_status == 502


class TestCellSize:
    """``SQLITE_LIMIT_LENGTH`` - the bytes-per-cell bound the other layers do not give.

    The row cap bounds rows and the watchdog bounds time; neither bounds *bytes*.
    SQLite's own default here is 1 GB, so ``SELECT hex(zeroblob(120000000))`` is
    a single row that finishes in a fraction of the 2000 ms deadline and still
    allocates more memory than the whole 512 MB instance has. It passes every
    other layer cleanly: it starts with ``SELECT``, holds no forbidden keyword,
    no pragma and no bind parameter, and the authorizer allows ``hex`` and
    ``zeroblob`` because ``SQLITE_FUNCTION`` is allowlisted for everything but
    ``load_extension``.
    """

    def test_a_single_oversized_cell_is_refused(self, ro_conn: sqlite3.Connection) -> None:
        """The allocation never happens: SQLite refuses the value, it does not build it."""
        with pytest.raises(sqlite3.DataError, match="too big"):
            run_select(ro_conn, "SELECT hex(zeroblob(120000000)) AS big", max_rows=1)

    def test_the_cap_is_configurable(self, env, tmp_db: Path) -> None:
        """A deployment with more memory can raise it; the floor stops it being set to nothing."""
        env.set(SQL_MAX_CELL_BYTES="4096")

        with read_only_connection() as connection:
            assert connection.getlimit(sqlite3.SQLITE_LIMIT_LENGTH) == 4096

    def test_a_cell_under_the_cap_is_returned_normally(self, env, tmp_db: Path) -> None:
        """The bound must be invisible to any value a real answer contains."""
        env.set(SQL_MAX_CELL_BYTES="100000")

        with read_only_connection() as connection:
            result = run_select(connection, "SELECT hex(zeroblob(1000)) AS small", max_rows=1)

        assert len(result.rows[0][0]) == 2000

    def test_ordinary_queries_are_unaffected(self, ro_conn: sqlite3.Connection, player_count: int) -> None:
        """The guard bounds cell size, not result size, so a normal query is untouched."""
        assert len(run_select(ro_conn, ALL_PLAYERS).rows) == player_count


class TestConnection:
    """Opening the snapshot: read-only, absolute, and never created."""

    def test_a_missing_file_is_not_created(self, tmp_path: Path) -> None:
        """``mode=ro`` must refuse to invent an empty database.

        The old code created one silently and then blamed the model for finding
        no tables.
        """
        missing = tmp_path / "absent.db"

        with pytest.raises(DatabaseUnavailableError) as raised, read_only_connection(missing):
            pass

        assert not missing.exists()
        assert raised.value.http_status == 503
        assert str(missing) not in raised.value.message

    def test_a_directory_is_not_a_database(self, tmp_path: Path) -> None:
        """A path that is not a file fails closed rather than raising deep in sqlite3."""
        with pytest.raises(DatabaseUnavailableError), read_only_connection(tmp_path):
            pass

    def test_a_non_database_file_is_rejected_when_read(self, tmp_path: Path) -> None:
        """Garbage bytes open but cannot be queried; nothing is corrupted or created."""
        junk = tmp_path / "not-a-db.db"
        junk.write_text("this is not a database", encoding="utf-8")

        with read_only_connection(junk) as connection, pytest.raises(SchemaError):
            list_tables(connection)

    def test_the_connection_is_read_only(self, ro_conn: sqlite3.Connection) -> None:
        """Even bypassing the guard, nothing can be written through this connection."""
        with pytest.raises(sqlite3.DatabaseError):
            ro_conn.execute("INSERT INTO Player VALUES (99, 'Nobody', 'Nowhere', 'Right-hand')")


class TestIntrospection:
    """Schema reads: the only pragmas allowed, and only from this module."""

    def test_list_tables_is_sorted_and_excludes_sqlite_internals(self, ro_conn: sqlite3.Connection) -> None:
        """The allowlist every model-chosen name is checked against."""
        tables = list_tables(ro_conn)

        assert "Player" in tables
        assert tables == sorted(tables)
        assert not [name for name in tables if name.startswith("sqlite_")]

    def test_table_info_reports_types_and_keys(self, ro_conn: sqlite3.Connection) -> None:
        """Column metadata carries the type, the NOT NULL flag and the key position."""
        columns = {column.name: column for column in table_info(ro_conn, "Player")}

        assert columns["Player_Id"].primary_key_position == 1
        assert columns["Player_Name"].not_null is True
        assert columns["Player_Name"].type == "TEXT"
        assert columns["Country_Name"].not_null is False

    def test_composite_primary_keys_keep_their_order(self, ro_conn: sqlite3.Connection) -> None:
        """A four-column key must render in declaration order or every ball-level join is wrong."""
        positions = {column.name: column.primary_key_position for column in table_info(ro_conn, "Ball_by_Ball")}

        assert [name for name, position in sorted(positions.items(), key=lambda item: item[1]) if position] == [
            "Match_Id",
            "Over_Id",
            "Ball_Id",
            "Innings_No",
        ]

    def test_foreign_keys_are_reported(self, ro_conn: sqlite3.Connection) -> None:
        """Declared relationships reach the prompt; missing keys drive wrong joins."""
        declared = table_foreign_keys(ro_conn, "Match")
        keys = {(key.column, key.references_table, key.references_column) for key in declared}

        assert ("Season_Id", "Season", "Season_Id") in keys
        assert ("Team_1", "Team", "Team_Id") in keys

    @pytest.mark.parametrize(
        "reader",
        [table_info, table_foreign_keys],
        ids=["table_info", "table_foreign_keys"],
    )
    def test_an_unknown_table_never_reaches_a_pragma(self, ro_conn: sqlite3.Connection, reader) -> None:
        """A hallucinated table name is refused before it is interpolated into a pragma."""
        with pytest.raises(SchemaError):
            reader(ro_conn, "batting_stats")

    def test_columns_follow_declaration_order(self, ro_conn: sqlite3.Connection) -> None:
        """Column order is the schema's, not alphabetical: the rendered schema reads like the DDL."""
        names = [column.name for column in table_info(ro_conn, "Player")]

        assert names == ["Player_Id", "Player_Name", "Country_Name", "Batting_Hand"]

    def test_schema_context_drops_names_that_do_not_exist(self, ro_conn: sqlite3.Connection) -> None:
        """Invented tables are dropped and recorded rather than rendered as empty brackets."""
        context = build_schema_context(ro_conn, ["Player", "batting_stats", "Player"])

        assert context.tables == ["Player"]
        assert context.dropped == ["batting_stats"]
        assert "Player(Player_Id INTEGER" in context.render()

    def test_an_empty_selection_renders_as_nothing(self, ro_conn: sqlite3.Connection) -> None:
        """No surviving table means no schema text, which the pipeline treats as fatal."""
        context = build_schema_context(ro_conn, ["batting_stats", "partnerships"])

        assert not context
        assert context.render() == ""
