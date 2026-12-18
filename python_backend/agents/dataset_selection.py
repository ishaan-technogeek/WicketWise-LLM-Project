"""Table selection: which tables does this question need?

Three defects from the audit are fixed here at once:

* The user's question used to be f-string-interpolated into the *system* message
  and the result handed to ``ChatPromptTemplate.from_messages``, which then
  parsed it for placeholders. A question containing ``{Virat Kohli}`` became an
  undeclared template variable and 500'd every endpoint; a lone ``{`` raised
  during parsing. The prompt below is a module-level template whose text never
  changes, and the question arrives as a *value*.
* Instructions and untrusted text shared the highest-trust role. The question
  now sits in a human message inside explicit data markers, with
  :data:`~python_backend.llm.DATA_BLOCK_RULES` saying it is data.
* The returned names were trusted. They are parsed, bounded and handed back as
  plain strings; canonicalisation and schema intersection happen downstream
  before any name reaches a pragma call.

The two dead helpers ``RAG_select_database`` and
``create_prompt_with_examples_tableSelection`` are gone: both duplicated this
class, and the former would have raised ``KeyError`` on ``ex['sql']`` because no
entry in the table-selection corpus has a ``sql`` key.
"""

import json
import logging
import re
import sqlite3

from langchain_core.documents import Document
from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.vectorstores import VectorStore

from python_backend.db import list_tables
from python_backend.errors import SqlGenerationError
from python_backend.llm import DATA_BLOCK_RULES, as_data_block, invoke_text

__all__ = ["DatasetSelectionAgent"]

logger = logging.getLogger(__name__)

MAX_SELECTED_TABLES = 12
"""Upper bound on the table list. A longer reply is a runaway model, not a 12-way join."""

_FENCED_JSON_RE = re.compile(r"```(?:json)?\s*(.+?)```", re.DOTALL | re.IGNORECASE)

TABLE_SELECTION_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You choose the database tables needed to answer a question about IPL cricket data.\n\n"
            "Available tables:\n{table_list}\n\n"
            "Worked examples of questions and the tables they need:\n{examples}\n\n"
            "{data_rules}\n\n"
            "Guidelines:\n"
            "- Reply with a JSON array of table names and nothing else: no SQL, no prose, no markdown.\n"
            "- Use only names from the available tables above, copied with their exact casing.\n"
            "- Include every table the question's joins need, lookup tables for roles, venues, "
            "dismissal types and match outcomes included.\n"
            "- Keep the list minimal: leave out tables the question does not need.\n"
            "- If the question names a role such as batsman, bowler, all-rounder or wicketkeeper, "
            "include the tables that describe that role.",
        ),
        ("human", "Which tables are needed to answer the question below?\n\n{question}\n\nJSON array:"),
    ]
).partial(data_rules=DATA_BLOCK_RULES)
"""Fixed template. Only values change between calls, so no user text is ever parsed as a template."""


def _render_examples(documents: list[Document]) -> str:
    """Render retrieved examples as question/tables pairs for the prompt."""
    blocks = []
    for document in documents:
        tables = ", ".join(document.metadata.get("tables", []))
        blocks.append(f"Question: {document.page_content}\nTables: [{tables}]")
    return "\n\n".join(blocks) if blocks else "(no examples retrieved)"


def _parse_table_list(reply: str) -> list[str]:
    """Parse the model's reply into a list of table-name strings.

    Args:
        reply: The raw model reply, possibly wrapped in a markdown fence.

    Returns:
        The names as written by the model, trimmed and capped at
        :data:`MAX_SELECTED_TABLES`.

    Raises:
        SqlGenerationError: If the reply is not a JSON array of strings. The
            reply itself goes to ``detail`` only - it is model output shaped by
            user text and must not reach a client.
    """
    fenced = _FENCED_JSON_RE.search(reply)
    payload = (fenced.group(1) if fenced else reply).strip()
    try:
        parsed = json.loads(payload)
    except json.JSONDecodeError as error:
        raise SqlGenerationError(
            detail=f"table selection reply is not JSON: {error}; reply={payload[:300]!r}"
        ) from error
    if not isinstance(parsed, list) or not all(isinstance(item, str) for item in parsed):
        raise SqlGenerationError(detail=f"table selection reply is not a JSON array of strings: {payload[:300]!r}")
    names = [item.strip() for item in parsed if item.strip()]
    if len(names) > MAX_SELECTED_TABLES:
        logger.warning("table selection returned %d names; keeping the first %d", len(names), MAX_SELECTED_TABLES)
        names = names[:MAX_SELECTED_TABLES]
    return names


class DatasetSelectionAgent:
    """Picks the tables a question needs, using retrieved examples as guidance."""

    def __init__(self, llm: BaseChatModel, vector_store: VectorStore, k: int) -> None:
        """Initialise the agent.

        Args:
            llm: A deterministic chat client from
                :func:`~python_backend.llm.chat_model`. No API key is accepted
                here or anywhere else in the agent layer.
            vector_store: Index over the table-selection corpus.
            k: Number of examples to retrieve. Applied through
                ``search_kwargs``, which is the only place the retriever reads
                it from.

        Raises:
            ValueError: If ``k`` is less than 1.
        """
        if k < 1:
            raise ValueError(f"'k' must be at least 1, got {k}")
        self.llm = llm
        self.vector_store = vector_store
        self.k = k
        self._retriever = vector_store.as_retriever(search_type="similarity", search_kwargs={"k": k})
        self._chain = TABLE_SELECTION_PROMPT | llm | StrOutputParser()

    def select_dataset(
        self, query: str, connection: sqlite3.Connection, *, known: frozenset[str] | None = None
    ) -> list[str]:
        """Return the tables the model considers necessary for ``query``.

        Args:
            query: The user's question. Passed as a template value, so braces
                in it are harmless.
            connection: A read-only connection, used only to list the real
                tables offered to the model.
            known: The real table names, when the caller already has them. The
                pipeline does, and passing it saves a second full
                ``sqlite_master`` scan in the same request.

        Returns:
            Table names exactly as the model wrote them, deduplicated by the
            caller. They are not yet verified against the schema.

        Raises:
            SchemaError: If the table list cannot be read.
            UpstreamLLMError: If the model call fails.
            SqlGenerationError: If the reply is not a JSON array of strings.
        """
        available = sorted(known) if known is not None else list_tables(connection)
        retrieved = self._retriever.invoke(query)
        logger.debug("table selection retrieved %d example(s) for k=%d", len(retrieved), self.k)
        reply = invoke_text(
            self._chain,
            {
                "table_list": ", ".join(available),
                "examples": _render_examples(retrieved),
                "question": as_data_block(query),
            },
            stage="table_selection",
        )
        logger.debug("table selection reply: %s", reply)
        names = _parse_table_list(reply)
        logger.debug("table selection chose %d name(s): %s", len(names), ", ".join(names))
        return names
