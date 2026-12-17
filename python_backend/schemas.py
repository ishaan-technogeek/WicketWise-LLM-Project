"""Pydantic request and response models - the HTTP wire contract.

These models are the only description of what the API accepts and returns, and
they are what FastAPI publishes in the OpenAPI schema. The frontend's typed
client validates against the same shapes.

Two deliberate choices:

* Request models set ``extra="forbid"``. An unexpected key is a client bug and
  should fail loudly at the edge rather than be silently dropped.
* User-supplied text is stripped, length-bounded and whitespace-normalised, and
  control characters are rejected. Length bounds keep an oversized prompt out of
  the LLM; normalisation keeps newlines and zero-width characters out of logs
  and out of prompt construction.

``needs_chart`` is intentionally absent: it was computed by every planner and
consumed by nothing.
"""

import unicodedata
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

__all__ = [
    "AnswerResponse",
    "ErrorResponse",
    "H2HRequest",
    "HealthResponse",
    "QueryRequest",
]

_CONTROL_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Co", "Cn"})

QueryText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
EntityName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]


def _clean_text(value: str) -> str:
    """Collapse whitespace runs and reject control characters.

    Tabs and newlines become single spaces so a pasted multi-line question is
    accepted, while genuine control characters - NUL, escape sequences,
    zero-width joiners, bidirectional overrides - are refused. Those have no
    place in a cricket question and are the cheap building blocks of log forgery
    and prompt smuggling.

    Args:
        value: Text already stripped and length-checked by the field constraint.

    Returns:
        The normalised text.

    Raises:
        ValueError: If a control character survives normalisation.
    """
    collapsed = " ".join(value.split())
    for character in collapsed:
        if unicodedata.category(character) in _CONTROL_CATEGORIES:
            raise ValueError("must not contain control characters")
    return collapsed


class _RequestModel(BaseModel):
    """Base for request bodies: unknown fields are an error."""

    model_config = ConfigDict(extra="forbid")


class QueryRequest(_RequestModel):
    """A natural-language question for /summary, /query or /what-if."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"query": "Which bowler took the most wickets in 2016?"}]},
    )

    query: QueryText = Field(description="The user's question, 3-500 characters after trimming.")

    @field_validator("query", mode="after")
    @classmethod
    def _normalise_query(cls, value: str) -> str:
        return _clean_text(value)


class H2HRequest(_RequestModel):
    """A structured head-to-head comparison request for /h2h.

    The two entities arrive as separate fields rather than one sentence split on
    " vs ", so no separator parsing can misread a name.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"entity1": "Virat Kohli", "entity2": "Rohit Sharma", "compare_by": "player"}]},
    )

    entity1: EntityName = Field(description="First player or team to compare.")
    entity2: EntityName = Field(description="Second player or team to compare.")
    compare_by: Literal["player", "team"] = Field(description="Whether the entities are players or teams.")

    @field_validator("entity1", "entity2", mode="after")
    @classmethod
    def _normalise_entity(cls, value: str) -> str:
        return _clean_text(value)


class AnswerResponse(BaseModel):
    """The successful result of any of the four analysis endpoints."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "summary": "Bhuvneshwar Kumar led the 2016 season with 23 wickets.",
                    "row_count": 1,
                    "truncated": False,
                }
            ]
        }
    )

    summary: str = Field(description="Model-written prose answering the question.")
    row_count: int = Field(ge=0, description="Rows the underlying query returned, after the row cap.")
    truncated: bool = Field(description="Whether the row cap discarded additional rows.")


class ErrorResponse(BaseModel):
    """The body returned for every failure. It never carries internal detail.

    No generated SQL, SQLite message, upstream payload or credential appears
    here; ``request_id`` is the handle for correlating with the server logs that
    do hold the specifics.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "detail": "The cricket database is currently unavailable.",
                    "code": "database_unavailable",
                    "request_id": "9f2b7c1d4e6a8b05",
                }
            ]
        }
    )

    detail: str = Field(description="Client-safe description of the failure.")
    code: str = Field(description="Stable machine-readable error code.")
    request_id: str = Field(description="Correlation id, also returned in the X-Request-ID header.")


class HealthResponse(BaseModel):
    """The /health probe body."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"status": "ok", "database": "ready", "version": "1.0.0"}]}
    )

    status: str = Field(description='"ok" when the service can answer requests.')
    database: str = Field(description='"ready" when the read-only database opened and has the expected tables.')
    version: str = Field(description="Backend package version.")
