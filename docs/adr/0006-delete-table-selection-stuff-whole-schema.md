# ADR-0006: Delete the table-selection stage and stuff the whole schema into every prompt

**Status**: Proposed
**Date**: 2026-12-18
**Area**: llm / retrieval
**Premise amended by**: [ADR-0013](0013-llm-provider-groq-primary-gemini-embeddings.md) — the binding
limit is **tokens per minute**, not requests. The decision below survives; the argument for it changed,
and the Context and Risks sections have been corrected rather than left standing as written.

## Context

The pipeline today runs a **dataset-selection** stage: an LLM call, fed by a **56**-example
`table_selection_examples.json` corpus (documents with `sql: null`), whose job is to pick which tables
the text-to-SQL prompt should describe. It exists to keep the schema section of the prompt small.

Three facts reframe it.

1. **The binding constraint is tokens per minute, not requests.** This ADR was first drafted against
   Gemini, where requests were scarce; the provider decision of 2026-12-18 (ADR-0013) makes **Groq**
   primary, and Groq's free limit on `openai/gpt-oss-120b` is ~**8,000 tokens/minute** against ~1,000
   requests/day. *That is the opposite scarce resource.* An unbudgeted 9,700-token `sql_generation`
   prompt spends more than one minute's entire allowance on a single call.
2. **Measured through the repository's own schema renderer, the whole target schema renders cheaply** —
   8,085 → 3,926 characters, about **981 tokens [M]**. This is *not*, however, decisively smaller than
   today's 5-table selection: see Rationale, where that comparison is retired.
3. **The stage's own cost is a prompt as well as a call.** Table selection sends its own prompt plus
   its retrieved exemplars, so deleting it removes tokens from the minute budget too — which is why the
   decision survives the inverted premise.

## Decision Drivers

- nfr-4: no more LLM calls per question than today. **A design that adds a call must delete one.**
- nfr-4b: `sql_generation` plus one repair attempt must fit Groq's ~8,000 TPM (ADR-0013).
- The stage's failure mode is *silently omitting a table*, which produces confidently wrong SQL.
- Half the vector index (**56 of 111** indexed documents — 56 table-selection plus 55 NL→SQL, after 3
  duplicate questions are dropped from 58) exists only to feed this stage.

## Considered Options

### Option 1: Keep table selection

- **Pros**: bounded prompt growth if the schema ever becomes large; the stage currently doubles as the
  only intent classifier in the pipeline.
- **Cons**: spends two LLM calls (one chat, one embed) **and its own prompt** to save ~1,038 tokens —
  not enough to bring `sql_generation` inside Groq's ~8K TPM, so it does not even solve the problem it
  would now be kept for. Its omission failure is silent.

### Option 2: Heuristic (non-LLM) table selection

- **Pros**: no call **and** no tokens — under a TPM-bound provider this is the option that gets
  *cheaper*, not more attractive-looking, since it trims the prompt without spending a request.
- **Cons**: a hand-written keyword→table map is a second semantic layer to maintain beside ADR-0003's
  columns, and it fails the same silent way — omitting a table the question needed, with no signal.
- **Verdict**: still rejected, but now on the *silent-omission* argument alone rather than on cost.
  Trimming stuffed context (below) buys the same tokens without a second semantic layer. **Revisit this
  option, not the LLM stage, if the trim cannot reach the budget.**

### Option 3: Delete the stage; render the whole schema in every text-to-SQL prompt

- **Pros**: −1 chat call, −1 embed call, −56 index documents, and the model **cannot be missing a
  table it referenced**.
- **Cons**: the prompt carries every table on every question, and the intent classifier disappears.

## Decision

**Delete `agents/dataset_selection.py` and `data/table_selection_examples.json`. Render the whole
schema — real foreign keys only — into every `sql_generation` prompt.** That is **17 tables**
(`provenance` is excluded; DESIGN.md §Schema enumerates all 18), not the 14 this ADR was first written
against.

Route the calls that remain by budget bucket (ADR-0013): `sql_generation` and SQL repair on Groq
`openai/gpt-oss-120b` (~8K TPM), prose formatting on Groq `llama-3.1-8b-instant` (~70K TPM, a separate
bucket), `embed_query` on the Gemini key.

Add a **CI assertion on the rendered schema's token count.** The 1,200-token threshold was set when the
measured figure was 981 over a 14-table list — only ~22% of headroom, and over a *smaller* schema than
the one now specified. **Re-measure the rendered 17-table schema with a real tokenizer and set the
threshold from that figure with explicit headroom**; until then treat 1,200 as provisional. The
assertion is what turns "the schema grew and table selection should come back" from a discovery into a
build failure.

## Rationale

**The 981-vs-983 comparison is retired, not relied on.** A 0.2% difference cannot carry a decision
when the project's own research labels these figures **±15%** (they are `chars ÷ 4`, not a tokenizer),
and the two numbers are not even like-for-like: 981 is the *new* Cricsheet schema, 983 is the *legacy*
5-table selection, and the same research reports 875 tok for 5 typical legacy tables. The like-for-like
measurement — the new schema with 5 tables selected — was never taken.

What survives the error bar, and is what this decision now rests on:

- **The silent-omission failure mode.** A stage that drops a needed table produces confidently wrong
  SQL with no signal, which is the exact failure class nfr-1's ≤2%-confidently-wrong gate exists to
  catch. Stuffing the schema makes "missing a table it referenced" unrepresentable.
- **A deleted call is a deleted prompt.** Under a TPM-bound provider the stage costs tokens as well as
  a request — its own instructions plus its retrieved exemplars — so deleting it helps the budget that
  now binds, not just the one that used to.
- **56 documents of corpus disappear**, halving the index and the build-time embedding it needs against
  a ~20-requests/day embedding quota.

**Where the prompt budget actually lands.** Generation goes from 4,336 to ~9,700 tokens, of which
~5,340 is ADR-0007's stuffed glossary, table docs and coverage, not the schema. Against ~8,000 TPM,
with a ~2,000-token repair attempt to leave room for, **generation must come down to ~6,000** — so the
stuffed block is trimmed to ~1,700 tokens (DESIGN.md §3). Keeping table selection would not fix this:
it saved ~1,038 tokens, leaving generation at ~8,660, *still over budget*, while also spending a chat
call and an embed call. **The remedy is trimming stuffed context and splitting models by bucket, not
restoring this stage.** For scale, stuffing the whole pair corpus instead of retrieving it would be
~81,000 tokens, which is why retrieval stays.

## Consequences

### Positive

- One fewer failure mode (omitted table), one fewer corpus to keep in sync with the schema, one fewer
  LLM call per question against an unverified free-tier RPM limit.
- The index halves, which shortens cold-start embedding time on a box that sleeps every 15 minutes.

### Negative

- **Prompt tokens roughly double, and under ADR-0013 that is the binding limit.** This is the real
  cost of the decision, not a footnote: it forces ADR-0007's stuffed context down from ~5,340 to ~1,700
  tokens, and it leaves one question-plus-repair at roughly one minute's whole Groq allowance, so two
  questions in the same minute will 429. Accepted, surfaced as "busy — try again in a minute".
- **Deleting this stage also deletes the only intent classifier**, which the retrieval metadata filter
  in ADR-0007 depends on. This is an *ordering constraint*, not an open question: the lexical resolver
  and intent tagging must take over the metadata filter **before** the stage is deleted.
- `planner.py` imports `DatasetSelectionAgent` and changes with it.

### Risks

- **The ~8K TPM figure is vendor documentation, not an observation.** No valid Groq key exists on this
  project yet, so the number that now carries the argument has never been seen in a response header.
  Confirm it in the Groq console before the trim is sized (ADR-0013). If it is materially *higher*, the
  stuffed-context trim relaxes — but this decision does not, because it no longer rests on budget.
- If the rendered schema exceeds the re-measured CI threshold, this decision was wrong. The assertion
  is the tripwire — and it must be re-derived over the 17-table list before it can play that role.
- The *heuristic* table filter (Option 2), not the LLM stage, is what to reconsider if the prompt cannot
  be trimmed into budget.

## Implementation Notes

- Ship order matters: resolver + intent tagging (step 7) land **before** the deletion (step 8).
- Declare only real foreign keys. The legacy renderer faithfully emitted 35 junk self-referential FKs
  — ~1,900 of 3,933 rendered characters — which is both wasted budget and a lesson in wrong joins.
- Keep the repair loop. The model can still invent a *column*; it can no longer reference a table that
  was never shown to it. Log unknown-column repair errors as an eval signal.

## Related Decisions

- [ADR-0013](0013-llm-provider-groq-primary-gemini-embeddings.md) — **the provider decision that
  inverted this ADR's premise**; read it immediately after this one
- [ADR-0003](0003-model-first-star-schema-derived-semantic-columns.md) — why the schema renders so cheaply
- [ADR-0007](0007-index-only-nl-sql-pairs.md) — what else is stuffed, and what stays retrieved
- Register: `DATA-3` (runtime introspection), `LLM-7` (RPM is the binding limit — **premise reversed
  by ADR-0013**), `RAG-6` (corpora as versioned JSON), `LLM-6` (timeout and retry budget)

## References

- `docs/design/data-and-rag/DESIGN.md` §3 ("The token budget, and why it now binds"), §Capacity
  numbers, §Architectural debt
- `docs/research/retrieval-2026-12.md` §1.4–1.5 (and §1 on the ±15% `chars ÷ 4` caveat)
- `docs/research/free-llm-providers-2026-12.md` (the ~1,000 RPD / ~8K TPM figures)
- `docs/planning/06-llm-provider.md` §3 — "**Token budget, not request budget, is the Groq limit**"
