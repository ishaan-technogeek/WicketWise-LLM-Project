"""Loading and validation of the two few-shot corpora.

The corpora used to be Python literals: 1,994 of ``text_to_sql.py``'s 2,119
lines were a single list, and ``dataset_selection.py`` held another 32 entries
on 300-character lines. They now live in versioned JSON under ``data/`` so they
can be validated, diffed and regression-tested without touching code - which is
also what made it cheap to rescue the 24 further examples stranded in the
deleted ``Model_train_RAG.py``.

The important retrieval decision lives here too: :func:`to_documents` embeds the
**question only**. Previously ``page_content`` was ``f"Q: {question}\\nSQL: {sql}"``,
and the SQL bodies average ~1,700 characters of near-identical CTE boilerplate,
so similarity was dominated by SQL shape rather than by what was being asked.
The SQL and the table list move to :attr:`~langchain_core.documents.Document.metadata`
and are rendered into the prompt after retrieval.

Importing this module reads nothing; the loaders touch the filesystem only when
called.
"""

import json
import logging
from collections.abc import Iterable
from pathlib import Path

from langchain_core.documents import Document
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from python_backend.errors import ConfigError

__all__ = [
    "Example",
    "load_table_selection_examples",
    "load_text_to_sql_examples",
    "to_documents",
]

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent / "data"
"""Directory holding the two corpus files. Resolved from this file, never from the CWD."""

TEXT_TO_SQL_CORPUS = DATA_DIR / "text_to_sql_examples.json"
TABLE_SELECTION_CORPUS = DATA_DIR / "table_selection_examples.json"

SUPPORTED_CORPUS_VERSION = 1
"""Schema version this module understands. A newer file fails the load rather than being misread."""


class Example(BaseModel):
    """One few-shot example: a question and the answer it demonstrates.

    Attributes:
        id: Stable identifier, for example ``ts-007``. Unique within a corpus.
        question: The natural-language question. This is the only text embedded.
        tables: Tables the answer touches.
        sql: The demonstrated statement. ``None`` in the table-selection corpus,
            which teaches table choice rather than SQL.
        duplicate_of: Set when this entry repeats an earlier question verbatim,
            naming the canonical id.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    tables: list[str]
    sql: str | None = None
    duplicate_of: str | None = None

    @field_validator("question", "sql", mode="after")
    @classmethod
    def _strip_source_whitespace(cls, value: str | None) -> str | None:
        """Trim the leading newline and block indent the Python literals carried over."""
        return value.strip() if value is not None else None

    @field_validator("tables", mode="after")
    @classmethod
    def _strip_table_names(cls, value: list[str]) -> list[str]:
        """Trim table names so a stray space cannot defeat the schema intersection."""
        return [table.strip() for table in value if table.strip()]


class _Corpus(BaseModel):
    """The on-disk envelope around a list of examples."""

    model_config = ConfigDict(extra="forbid")

    version: int
    examples: list[Example]


def _load_corpus(path: Path) -> list[Example]:
    """Read, parse and validate one corpus file.

    Args:
        path: Absolute path to the JSON file.

    Returns:
        The validated examples, in file order.

    Raises:
        ConfigError: If the file is missing, is not valid JSON, fails schema
            validation, declares an unsupported version, repeats an id, or
            points ``duplicate_of`` at an id the corpus does not contain. The
            specifics go to ``detail`` (logs only), never to the client message.
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ConfigError(detail=f"few-shot corpus missing: {path}") from error
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigError(detail=f"cannot read few-shot corpus {path}: {error}") from error

    try:
        corpus = _Corpus.model_validate(raw)
    except ValidationError as error:
        raise ConfigError(detail=f"invalid few-shot corpus {path}: {error}") from error

    if corpus.version != SUPPORTED_CORPUS_VERSION:
        raise ConfigError(
            detail=f"corpus {path} declares version {corpus.version}, expected {SUPPORTED_CORPUS_VERSION}"
        )

    identifiers = [example.id for example in corpus.examples]
    duplicates = sorted({name for name in identifiers if identifiers.count(name) > 1})
    if duplicates:
        raise ConfigError(detail=f"corpus {path} repeats example id(s): {', '.join(duplicates)}")

    known = set(identifiers)
    dangling = sorted(
        {
            example.duplicate_of
            for example in corpus.examples
            if example.duplicate_of and example.duplicate_of not in known
        }
    )
    if dangling:
        raise ConfigError(detail=f"corpus {path} has duplicate_of pointing at unknown id(s): {', '.join(dangling)}")

    logger.debug("loaded %d example(s) from %s", len(corpus.examples), path.name)
    return corpus.examples


def load_text_to_sql_examples() -> list[Example]:
    """Load the text-to-SQL corpus.

    Returns:
        Every example in the file, each carrying a question, its tables and its
        SQL. 58 are shipped; three repeat an earlier question and are dropped by
        :func:`to_documents`, so 55 reach the index.

    Raises:
        ConfigError: If the file is missing or invalid. A corrupt corpus must
            fail the boot, not degrade retrieval silently.
    """
    return _load_corpus(TEXT_TO_SQL_CORPUS)


def load_table_selection_examples() -> list[Example]:
    """Load the table-selection corpus.

    Returns:
        Every example in the file - 56 are shipped - each carrying a question
        and the tables it needs. ``sql`` is ``None`` throughout: this corpus
        teaches table choice only.

    Raises:
        ConfigError: If the file is missing or invalid.
    """
    return _load_corpus(TABLE_SELECTION_CORPUS)


def to_documents(examples: Iterable[Example]) -> list[Document]:
    """Convert examples into retrieval documents, embedding the question only.

    Entries whose question is a verbatim repeat of an earlier one are dropped:
    identical text embeds to an identical vector, so keeping all three copies of
    the Sachin Tendulkar question would spend three of ``rag_k`` slots on one
    example. Entries that merely share a SQL body keep their own document,
    because their questions differ and so does what they match; the duplicate
    *statement* is collapsed later, when the retrieved set is rendered.

    Args:
        examples: Examples from either loader.

    Returns:
        One document per distinct question, in input order. ``page_content`` is
        the question; ``metadata`` carries ``id``, ``tables`` and ``sql``.
    """
    documents: list[Document] = []
    first_seen: dict[str, str] = {}
    total = 0
    for example in examples:
        total += 1
        key = " ".join(example.question.split()).casefold()
        canonical = first_seen.get(key)
        if canonical is not None:
            logger.debug("example %s repeats the question of %s; not indexed twice", example.id, canonical)
            continue
        first_seen[key] = example.id
        documents.append(
            Document(
                id=example.id,
                page_content=example.question,
                metadata={"id": example.id, "tables": example.tables, "sql": example.sql or ""},
            )
        )
    logger.debug("built %d document(s) from %d example(s)", len(documents), total)
    return documents
