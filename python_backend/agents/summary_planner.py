"""The /summary planner: a career or team summary for one named entity.

The old implementation spent an LLM call extracting a name and then threw the
question away, generating SQL from ``f"get career statistics for {player_name}"``.
Everything that distinguished "Summarize bowling stats for Zaheer Khan" from
"Tell me about batsman Virat Kohli" was discarded *before* retrieval - even
though the corpus is split into batting-template and bowling-template examples
for exactly that distinction, and the generation prompt explicitly asks the
model to match the role in the question.

Now the original question reaches
:meth:`~python_backend.agents.text_to_sql.TextToSQLAgent.generate_sql` and the
extracted name fills its own slot. An extraction that finds nothing is no longer
fatal either: it used to return ``{"error": "Could not identify a player or team
name in the query."}`` for any question phrased without a proper noun.
"""

import logging
import sqlite3

from langchain_core.language_models import BaseChatModel
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from python_backend.agents.budget import Deadline
from python_backend.agents.planner import Planner, PlanResult, SqlPipeline
from python_backend.agents.result_formatting import ResultFormattingAgent
from python_backend.errors import UpstreamLLMError
from python_backend.llm import DATA_BLOCK_RULES, as_data_block, invoke_text
from python_backend.schemas import QueryRequest

__all__ = ["SummaryPlanner"]

logger = logging.getLogger(__name__)

MAX_ENTITY_CHARS = 100
"""Longest reply accepted as an entity name. Anything longer is a sentence, not a name."""

_NO_ENTITY_REPLIES = frozenset({"", "none", "null", "n/a", "unknown"})

ENTITY_EXTRACTION_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You extract the single player or team name that a cricket question is about.\n\n"
            "{data_rules}\n\n"
            "Guidelines:\n"
            "- Reply with the name only: no explanation, no punctuation, no quotes.\n"
            "- If the question names no player or team, reply with exactly NONE.",
        ),
        ("human", "{question}\n\nName:"),
    ]
).partial(data_rules=DATA_BLOCK_RULES)
"""Fixed template. The question is a value, so braces in it are harmless."""


class SummaryPlanner(Planner):
    """Answers /summary: a statistical summary of one player or team."""

    def __init__(
        self,
        *,
        pipeline: SqlPipeline,
        result_formatting: ResultFormattingAgent,
        entity_llm: BaseChatModel,
    ) -> None:
        """Initialise the planner.

        Args:
            pipeline: The shared selection-to-execution pipeline.
            result_formatting: Writes the user-facing answer.
            entity_llm: A deterministic chat client used only to name the entity.
        """
        self.pipeline = pipeline
        self.result_formatting = result_formatting
        self.entity_llm = entity_llm
        self._entity_chain = ENTITY_EXTRACTION_PROMPT | entity_llm | StrOutputParser()

    def plan(self, request: QueryRequest, conn: sqlite3.Connection) -> PlanResult:
        """Summarise the entity the question is about.

        Args:
            request: The validated request carrying the question.
            conn: A read-only connection.

        Returns:
            The answer and its row statistics.

        Raises:
            WicketWiseError: On any deliberate failure.
        """
        deadline = Deadline()
        entity = self._extract_entity(request.query)
        execution = self.pipeline.execute(request.query, conn, entity=entity, deadline=deadline)
        deadline.check("result_formatting")
        summary = self.result_formatting.format_results(
            request.query,
            execution.result.to_dicts(),
            row_count=len(execution.result.rows),
            truncated=execution.result.truncated,
        )
        return PlanResult(
            summary=summary,
            row_count=len(execution.result.rows),
            truncated=execution.result.truncated,
        )

    def _extract_entity(self, query: str) -> str | None:
        """Name the player or team the question is about.

        A failure here is tolerated rather than fatal: the entity only fills a
        hint slot, and the question itself still carries everything the
        generator needs.

        Args:
            query: The user's question.

        Returns:
            The extracted name, or ``None`` when the model names nobody, the
            reply is implausible as a name, or the call fails.
        """
        try:
            reply = invoke_text(self._entity_chain, {"question": as_data_block(query)}, stage="entity_extraction")
        except UpstreamLLMError as error:
            logger.warning("entity extraction failed; continuing without an entity hint: %s", error.detail)
            return None

        name = " ".join(reply.split())
        if name.casefold() in _NO_ENTITY_REPLIES:
            logger.debug("no entity named in the question")
            return None
        if len(name) > MAX_ENTITY_CHARS:
            logger.warning("entity reply was %d characters; ignoring it", len(name))
            return None
        logger.debug("entity extracted: %s", name)
        return name
