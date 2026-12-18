"""The one schema renderer the four planners share.

Each planner used to hand-build the same string with its own loop::

    schema_lines.append(f"{tbl}({', '.join(cols)})")

which produced ``ball_by_ball(match_id, over_id, ...)`` - no column types, no
primary keys, no foreign keys, and a table rendered as ``batting_stats()`` when
the model hallucinated a name. Missing keys are the single biggest driver of
wrong joins in text-to-SQL, and this schema has a four-column composite primary
key on ``Ball_by_Ball`` that every ball-level join must use.

:func:`build_schema_context` replaces all four loops. It is also the enforcement
point for model-chosen names: the list is intersected with
:func:`~python_backend.db.list_tables`, so nothing the model invents ever
reaches a pragma call, and a table whose column list comes back empty is dropped
rather than rendered as an empty pair of brackets.
"""

import logging
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass, field

from python_backend.db import ColumnInfo, ForeignKey, list_tables, table_foreign_keys, table_info

__all__ = ["SchemaContext", "build_schema_context"]

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SchemaContext:
    """The schema of the tables selected for one question.

    Attributes:
        tables: Verified table names, in the order they were requested.
        columns: Column metadata per table, in declaration order.
        foreign_keys: Declared foreign keys per table.
        dropped: Requested names that were discarded, for logging and tests.
    """

    tables: list[str]
    columns: dict[str, list[ColumnInfo]] = field(default_factory=dict)
    foreign_keys: dict[str, list[ForeignKey]] = field(default_factory=dict)
    dropped: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        """Return whether any table survived verification."""
        return bool(self.tables)

    def render(self) -> str:
        """Render the schema for a prompt.

        Returns:
            One block per table: a signature line of ``column TYPE`` entries
            (with ``NOT NULL`` where declared), then a ``PRIMARY KEY`` line when
            one is declared, then a ``FOREIGN KEY ... REFERENCES ...`` line per
            relationship. Returns the empty string when no table survived.

        Example:
            >>> SchemaContext(tables=[]).render()
            ''
        """
        blocks: list[str] = []
        for table in self.tables:
            columns = self.columns.get(table, [])
            signature = ", ".join(_render_column(column) for column in columns)
            lines = [f"{table}({signature})"]
            key_columns = sorted((column for column in columns if column.primary_key_position), key=_primary_key_order)
            primary_key = [column.name for column in key_columns]
            if primary_key:
                lines.append(f"  PRIMARY KEY ({', '.join(primary_key)})")
            for foreign_key in self.foreign_keys.get(table, []):
                target = foreign_key.references_table
                if foreign_key.references_column:
                    target = f"{target}({foreign_key.references_column})"
                lines.append(f"  FOREIGN KEY ({foreign_key.column}) REFERENCES {target}")
            blocks.append("\n".join(lines))
        return "\n".join(blocks)


def _render_column(column: ColumnInfo) -> str:
    """Render one column as ``name TYPE`` plus ``NOT NULL`` when declared."""
    parts = [column.name]
    if column.type:
        parts.append(column.type)
    if column.not_null:
        parts.append("NOT NULL")
    return " ".join(parts)


def _primary_key_order(column: ColumnInfo) -> int:
    """Sort key placing composite primary-key columns in their declared order."""
    return column.primary_key_position


def build_schema_context(
    connection: sqlite3.Connection, tables: Iterable[str], *, known: frozenset[str] | None = None
) -> SchemaContext:
    """Collect the schema of the requested tables, discarding whatever is not real.

    Args:
        connection: A connection from
            :func:`~python_backend.db.read_only_connection`.
        tables: Table names, typically the model's choice after
            :meth:`~python_backend.agents.schema_cleaning.SchemaCleaningAgent.clean_tables`
            has canonicalised their casing. Duplicates are collapsed and the
            requested order is preserved.
        known: The real table names, when the caller already has them. The
            pipeline does, so passing it collapses the per-table
            ``sqlite_master`` scans this function would otherwise trigger twice
            per table.

    Returns:
        A :class:`SchemaContext` holding only tables that exist and have at
        least one column. An empty result is returned rather than raised: the
        caller decides whether an empty selection is fatal.

    Raises:
        SchemaError: If the table list or a pragma cannot be read at all.
    """
    names = known if known is not None else frozenset(list_tables(connection))
    verified: list[str] = []
    columns: dict[str, list[ColumnInfo]] = {}
    foreign_keys: dict[str, list[ForeignKey]] = {}
    dropped: list[str] = []
    seen: set[str] = set()

    for name in tables:
        table = name.strip()
        if not table or table in seen:
            continue
        seen.add(table)
        if table not in names:
            # Defence in depth: the agent layer already canonicalises names, but
            # this function is the last stop before a pragma call.
            dropped.append(table)
            continue
        table_columns_info = table_info(connection, table, known=names)
        if not table_columns_info:
            dropped.append(table)
            continue
        verified.append(table)
        columns[table] = table_columns_info
        foreign_keys[table] = table_foreign_keys(connection, table, known=names)

    if dropped:
        logger.warning("dropped %d unusable table name(s) from the selection: %s", len(dropped), ", ".join(dropped))
    logger.debug("schema context covers %d table(s): %s", len(verified), ", ".join(verified))
    return SchemaContext(tables=verified, columns=columns, foreign_keys=foreign_keys, dropped=dropped)
