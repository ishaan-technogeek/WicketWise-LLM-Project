"""Text-to-SQL generation over retrieved few-shot examples.

This file used to be 2,119 lines, 1,994 of which were one list literal; the
corpus now lives in ``data/text_to_sql_examples.json`` and is loaded by
:mod:`python_backend.examples`. The duplicated ``base_messages`` prompt - built
in ``__init__``, read nowhere, and near-identically rebuilt inline on every call
- is gone too: there is one module-level template, and nothing about it changes
between calls.

Retrieval now matters. Documents embed the question only, the retriever is
built with ``search_kwargs={"k": k}`` (a bare ``k=3`` was silently dropped by
pydantic, so every lookup actually ran at the library default), and examples
that share a statement are collapsed before rendering so ``k`` slots carry ``k``
distinct answers.
"""

import logging
import re

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.vectorstores import VectorStore

from python_backend.llm import DATA_BLOCK_RULES, as_data_block, invoke_text

__all__ = ["TextToSQLAgent", "extract_sql"]

logger = logging.getLogger(__name__)

_FENCED_SQL_RE = re.compile(r"```(?:sql)?\s*(.+?)```", re.DOTALL | re.IGNORECASE)
"""Capturing pattern for the first fenced block. Capturing, not deleting: prose outside the fence is discarded."""

_STATEMENT_START_RE = re.compile(r"^[ \t]*(?:WITH|SELECT)\b", re.IGNORECASE | re.MULTILINE)
"""A statement opener at the start of a line. Anchored deliberately: an unanchored search
would treat the ordinary English "with" in "I cannot help with that" as the statement."""

SQL_GENERATION_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are an expert SQLite developer working against a read-only IPL cricket database.\n"
            "Translate the user's question into exactly one SQLite SELECT statement.\n\n"
            "Database schema, authoritative - these are the only tables and columns that exist:\n"
            "{schema}\n\n"
            "Worked examples retrieved for this question:\n{examples}\n\n"
            "{data_rules}\n\n"
            "Guidelines:\n"
            "- Output exactly one statement, starting with SELECT or WITH. No prose, no comments, "
            "no markdown fences, no second statement.\n"
            "- The connection is read-only: never emit INSERT, UPDATE, DELETE, DROP, ALTER, ATTACH or PRAGMA.\n"
            "- Use only the tables and columns in the schema above, with the exact casing shown there, "
            "and never invent a name.\n"
            "- Join along the PRIMARY KEY and FOREIGN KEY lines in the schema; ball-level joins need the "
            "whole composite key.\n"
            "- Match the role the question asks about - batsman, bowler, all-rounder, wicketkeeper - to the "
            "worked example that answers the same kind of question.\n"
            "- The data covers IPL seasons 2008 to 2016 only.",
        ),
        (
            "human",
            "Answer this cricket question with one SQLite statement.\n\n{question}\n\n{entity_hint}SQL statement:",
        ),
    ]
).partial(data_rules=DATA_BLOCK_RULES)
"""Fixed template. The question, entity, schema and examples are values, never template source."""


def extract_sql(text: str) -> str:
    """Pull the SQL statement out of a model reply.

    The first fenced block is *captured*, not merely unfenced: the previous
    implementation deleted the fence markers with ``re.sub`` and kept the
    surrounding analysis, so prose and SQL arrived at ``cursor.execute`` as one
    blob and every repair attempt failed on a fresh syntax error. When there is
    no fence, a preamble is dropped only if the statement starts its own line,
    so an ordinary sentence is returned untouched and rejected by the guard
    rather than being sliced at the word "with".

    Args:
        text: The raw model reply.

    Returns:
        The statement, stripped of fences, backticks and surrounding
        whitespace. Returns whatever is left when the reply holds no statement;
        the guard, not this function, decides what may run.

    Example:
        >>> extract_sql("Here is the fix:\\n```sql\\nSELECT 1\\n```\\nHope that helps!")
        'SELECT 1'
    """
    fenced = _FENCED_SQL_RE.search(text)
    candidate = (fenced.group(1) if fenced else text).strip().strip("`").strip()
    match = _STATEMENT_START_RE.search(candidate)
    if match and match.start() > 0:
        logger.debug("discarding %d character(s) of preamble before the statement", match.start())
        candidate = candidate[match.start() :]
    return candidate.strip()


def _render_examples(documents: list[Document]) -> str:
    """Render retrieved examples as question/SQL pairs, collapsing repeated statements."""
    blocks: list[str] = []
    seen: set[str] = set()
    for document in documents:
        sql = str(document.metadata.get("sql", "")).strip()
        if not sql:
            continue
        key = " ".join(sql.split()).casefold()
        if key in seen:
            logger.debug("example %s repeats an already rendered statement", document.metadata.get("id"))
            continue
        seen.add(key)
        blocks.append(f"Question: {document.page_content}\nSQL:\n{sql}")
    return "\n\n".join(blocks) if blocks else "(no examples retrieved)"


class TextToSQLAgent:
    """Generates one SQLite SELECT statement for a question."""

    def __init__(self, llm: BaseChatModel, vector_store: VectorStore, k: int) -> None:
        """Initialise the agent.

        Args:
            llm: A deterministic chat client from
                :func:`~python_backend.llm.chat_model`.
            vector_store: Index over the text-to-SQL corpus.
            k: Number of examples to retrieve, applied through
                ``search_kwargs``.

        Raises:
            ValueError: If ``k`` is less than 1.
        """
        if k < 1:
            raise ValueError(f"'k' must be at least 1, got {k}")
        self.llm = llm
        self.vector_store = vector_store
        self.k = k
        self._retriever = vector_store.as_retriever(search_type="similarity", search_kwargs={"k": k})
        self._chain = SQL_GENERATION_PROMPT | llm | StrOutputParser()

    def generate_sql(self, user_query: str, schema_text: str, *, entity: str | None = None) -> str:
        """Generate a candidate statement for ``user_query``.

        Args:
            user_query: The user's original question, verbatim. Role and intent
                words such as "bowling" steer retrieval, so the caller must not
                replace it with an extracted name.
            schema_text: Rendered schema from
                :meth:`~python_backend.schema_context.SchemaContext.render`.
            entity: Optional player or team name extracted upstream. It fills
                its own slot instead of overwriting the question.

        Returns:
            The extracted statement. It is a *candidate*: nothing here executes
            it, and :func:`~python_backend.db.assert_select_only` is the only
            thing that decides whether it may run.

        Raises:
            UpstreamLLMError: If the model call fails.
        """
        retrieved = self._retriever.invoke(user_query)
        logger.debug("sql generation retrieved %d example(s) for k=%d", len(retrieved), self.k)
        hint = f"The question is about:\n{as_data_block(entity)}\n\n" if entity else ""
        reply = invoke_text(
            self._chain,
            {
                "schema": schema_text,
                "examples": _render_examples(retrieved),
                "question": as_data_block(user_query),
                "entity_hint": hint,
            },
            stage="sql_generation",
        )
        statement = extract_sql(reply)
        logger.debug("generated statement: %s", statement)
        return statement
