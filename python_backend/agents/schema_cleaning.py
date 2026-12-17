"""Canonicalisation of model-chosen table names.

What this agent used to do was lowercase everything::

    "tables": [t.strip().lower() for t in dataset_info["selected_tables"]]

which produced ``ball_by_ball(match_id, ...)`` in the prompt while every
retrieved few-shot example wrote ``Ball_by_Ball bbb ... bbb.Striker``. The model
was shown two casings of the same schema and had to guess. Worse, the lowercased
name no longer matched ``sqlite_master``, so the exact-match guard in
:mod:`python_backend.db` would reject it.

What it does now is the useful half of the same idea: strip the quoting and
whitespace a model sometimes emits, drop empties, collapse duplicates, and
resolve each name case-insensitively to the *real* table name. SQLite resolves
identifiers case-insensitively, so ``player`` and ``Player`` denote the same
table - but only the latter passes the exact-match guard, so the mapping has to
happen somewhere, and it happens here. Names that resolve to nothing are
dropped and logged.
"""

import logging
from collections.abc import Iterable

__all__ = ["SchemaCleaningAgent"]

logger = logging.getLogger(__name__)

_STRIPPED_CHARS = " \t\r\n`\"'[]();,"
"""Characters a model wraps identifiers in. Stripped before matching, never from the middle."""


class SchemaCleaningAgent:
    """Normalises a model's table list against the real schema. Stateless."""

    def clean_tables(self, names: Iterable[str], known_tables: Iterable[str]) -> list[str]:
        """Canonicalise ``names`` against ``known_tables``.

        Args:
            names: Table names as the model wrote them.
            known_tables: The real table names, from
                :func:`~python_backend.db.list_tables`.

        Returns:
            Real table names with the schema's own casing, in first-seen order
            and without duplicates. Unresolvable names are omitted.

        Example:
            >>> SchemaCleaningAgent().clean_tables(["`player`", "PLAYER"], ["Player"])
            ['Player']
        """
        by_fold = {table.casefold(): table for table in known_tables}
        cleaned: list[str] = []
        unknown: list[str] = []
        for name in names:
            candidate = name.strip(_STRIPPED_CHARS).strip()
            if not candidate:
                continue
            resolved = by_fold.get(candidate.casefold())
            if resolved is None:
                unknown.append(candidate)
                continue
            if resolved not in cleaned:
                cleaned.append(resolved)
        if unknown:
            logger.warning("model named %d table(s) that do not exist: %s", len(unknown), ", ".join(unknown))
        return cleaned
