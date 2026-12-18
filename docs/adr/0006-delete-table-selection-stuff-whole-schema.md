# ADR-0006: Delete the table-selection stage and stuff the whole schema into every prompt

**Status**: Proposed
**Date**: 2026-12-18
**Area**: llm / retrieval

## Context

The pipeline today runs a **dataset-selection** stage: an LLM call, fed by a 32-example
`table_selection_examples.json` corpus (documents with `sql: null`), whose job is to pick which tables
the text-to-SQL prompt should describe. It exists to keep the schema section of the prompt small.

Two facts reframe it. First, **requests per minute, not tokens, is the binding constraint**: the
Gemini free-tier limit is the resource that runs out, one `/query` costs 3–5 chat calls plus 2 embed
calls, and `LLM_TIMEOUT_S`/`max_retries` multiply that. Second, measured through the repository's own
schema renderer, **the whole 14-table target schema renders at 981 tokens — less than today's
5-table selection at 983 tokens.**

## Decision Drivers

- nfr-4: no more LLM calls per question than today. **A design that adds a call must delete one.**
- The stage's failure mode is *silently omitting a table*, which produces confidently wrong SQL.
- Half the vector index (56 of ~114 documents) exists only to feed this stage.

## Considered Options

### Option 1: Keep table selection

- **Pros**: bounded prompt growth if the schema ever becomes large; the stage currently doubles as the
  only intent classifier in the pipeline.
- **Cons**: spends two LLM calls (one chat, one embed) to save ~1,038 tokens that the new schema does
  not even cost. Its omission failure is silent.

### Option 2: Heuristic (non-LLM) table selection

- **Pros**: no call.
- **Cons**: a hand-written keyword→table map is a second semantic layer to maintain beside ADR-0003's
  columns, and it fails the same silent way.

### Option 3: Delete the stage; render the whole schema in every text-to-SQL prompt

- **Pros**: −1 chat call, −1 embed call, −56 index documents, and the model **cannot be missing a
  table it referenced**.
- **Cons**: the prompt carries every table on every question, and the intent classifier disappears.

## Decision

**Delete `agents/dataset_selection.py` and `data/table_selection_examples.json`. Render the whole
schema — all 14 tables, real foreign keys only — into every `sql_generation` prompt.**

Add a **CI assertion that fails the build if the rendered schema exceeds 1,200 tokens.** That
assertion is what turns "the schema grew and table selection should come back" from a discovery into a
build failure.

## Rationale

The measurement inverts the premise. Table selection was buying prompt-size reduction that the new
schema does not need, at the price of the one resource that is actually scarce. Deleting it takes
`/query` from 3–5 chat + 2 embed calls to **2 chat + 1 embed**, which is what lets the rest of this
design *add* stuffed context (glossary, table docs, coverage — ADR-0007) without violating nfr-4.

The `sql_generation` prompt grows from 4,336 to ~8,500–9,700 tokens. Every added token is schema
truth, a metric denominator or a coverage caveat — which beats a 5th and 6th few-shot exemplar at
~770 tokens each. For scale: stuffing the whole pair corpus instead of retrieving it would be ~81,000
tokens, which is why retrieval stays.

## Consequences

### Positive

- One fewer failure mode (omitted table), one fewer corpus to keep in sync with the schema, one fewer
  LLM call per question against an unverified free-tier RPM limit.
- The index halves, which shortens cold-start embedding time on a box that sleeps every 15 minutes.

### Negative

- Prompt tokens roughly double. Acceptable because tokens are not the binding limit; calls are.
- **Deleting this stage also deletes the only intent classifier**, which the retrieval metadata filter
  in ADR-0007 depends on. This is an *ordering constraint*, not an open question: the lexical resolver
  and intent tagging must take over the metadata filter **before** the stage is deleted.
- `planner.py` imports `DatasetSelectionAgent` and changes with it.

### Risks

- If Gemini's free-tier RPM turns out to be generous, the call-count argument weakens and keeping the
  stage becomes defensible again. The rate-limit page returns 403 to automated clients, so this is
  **unverified** — see `LLM-7`.
- If the schema ever exceeds ~1,200 tokens, this decision was wrong. The CI assertion is the tripwire.

## Implementation Notes

- Ship order matters: resolver + intent tagging (step 7) land **before** the deletion (step 8).
- Declare only real foreign keys. The legacy renderer faithfully emitted 35 junk self-referential FKs
  — ~1,900 of 3,933 rendered characters — which is both wasted budget and a lesson in wrong joins.
- Keep the repair loop. The model can still invent a *column*; it can no longer reference a table that
  was never shown to it. Log unknown-column repair errors as an eval signal.

## Related Decisions

- [ADR-0003](0003-model-first-star-schema-derived-semantic-columns.md) — why 14 tables render so cheaply
- [ADR-0007](0007-index-only-nl-sql-pairs.md) — what else is stuffed, and what stays retrieved
- Register: `DATA-3` (runtime introspection), `LLM-7` (RPM is the binding limit), `RAG-6` (corpora as
  versioned JSON), `LLM-6` (timeout and retry budget)

## References

- `docs/design/data-and-rag/DESIGN.md` §Capacity numbers, §Architectural debt
- `docs/research/retrieval-2026-12.md` §1.4–1.5
