# ADR-0008: Ball-by-ball facts stay in SQL and are never embedded

**Status**: Accepted
**Date**: 2026-12-18 (restates and re-grounds `RAG-3`, the operating architecture since the refactor)
**Area**: rag / architecture

## Context

WicketWise is widely described — including by its own README history — as a "RAG pipeline". That
phrase invites a specific mistake: putting the 295,732 deliveries into a vector store so the model can
"retrieve the data". This ADR exists to make the line explicit, with numbers, so nobody re-litigates
it from intuition.

The user asked this directly: *what are the documents, and why do ball-by-ball facts belong in SQL
rather than a vector store — or argue otherwise with evidence.*

## Decision Drivers

- The product positioning is **"the cricket stat you can publish"** (`PROD-3`), so exactness is the
  product.
- nfr-1 counts a **confidently wrong** answer as the defining failure (≤2%).
- 512 MB total, 0.1 CPU, a 2,000 ms watchdog.

## Considered Options

### Option 1: Embed every delivery

- **Cons, measured**:
  - **Memory** — 295,732 × 768 × 4 B = **908 MB** of float32, 1.8× the entire instance, and ~8 GB in
    `InMemoryVectorStore`'s Python-float form at 28 KB/doc. The same facts are 39.53 MB of `mmap`'d
    SQLite.
  - **Latency** — at 11 µs/document, brute-force cosine over 295,732 documents is 3.25 s locally and
    **~32.5 s** at a 10× penalty, against **0.88 ms** for the indexed aggregate.
  - **Correctness** — "economy in the death overs since 2020" needs *every* matching delivery; top-k
    returns the most *similar* ones. **There is no k for which nearest-neighbour search equals
    `GROUP BY`.**

### Option 2: Embed per-match / per-player-season summary documents

- **Pros**: 7,010 documents instead of 295,732; answers recall-shaped questions.
- **Cons**: loses arbitrary aggregation — any question the summariser did not anticipate is
  unanswerable. Measured at **205 MB resident and 826 ms/query** at 10×, i.e. 41% of the request
  budget consumed before the model is called. 6,642 of the 7,010 serve a route the research says to
  build last.

### Option 3: Facts in SQL; the vector store holds exemplars only

- **Pros**: exact, complete, citable, re-derivable, 0.88 ms.
- **Cons**: everything depends on text-to-SQL accuracy — the project's weakest number.

## Decision

**Ball-by-ball facts live in SQLite and are never embedded. The vector index holds exemplars
(question→SQL pairs) and nothing else.**

> Retrieval teaches the **query**. SQL computes the **answer**.

## Rationale

Five reasons, four of them numeric: arithmetic-not-recall, 908 MB, ~32.5 s/query, exactness-as-product,
and freshness (new rows re-ingest in 1.2 s; a vector index must be re-embedded, with a window in which
the two disagree — a search index is a *derived, eventually-consistent copy*, never the system of
record).

The sixth reason is the one that settles it for *this* codebase rather than in general: **the measured
failure here is not a retrieval miss, it is a retrieved example whose SQL computes the wrong number**
(ADR-0003's 5.6–11.2% economy error). Moving facts *into* the retriever would not have prevented a
single observed error. Moving semantics into the schema prevents all of them.

## Consequences

### Positive

- Every answer can be re-derived, diffed in an eval, and shown to the user as a derivation.
- An empty result set is a *valid answer* rather than a retrieval failure (`LLM-9`).
- Memory and latency budgets have three orders of magnitude of headroom.

### Negative

- **Everything rides on text-to-SQL accuracy.** The published 43% is unreproducible (`QA-3`), so the
  first honest number this project reports could be worse than the one it deleted.
- The schema becomes a hard contract: change it and the corpus is re-authored (ADR-0003).
- Genuinely fuzzy questions — "find matches like the 2019 final", "which innings felt like a
  collapse" — are **not answerable** today.

### Risks

- The counter-case is real and is taken seriously: fuzzy recall *would* benefit from vectors — but
  over **narrative documents**, not deliveries, and that is a second product rather than a better
  implementation of this one. **Revisit after the accuracy gate passes**, not before.

## Implementation Notes

- The additive case worth building first, if any, is **definitions and rules** (what counts as a death
  over, DLS, impact-player innings) — which this design handles by *stuffing* a glossary rather than
  retrieving it (ADR-0007), because ~2,400 tokens is cheaper than an embedding round trip.
- Do not let "RAG" in documentation imply facts are retrieved. The README and any write-up should say
  *text-to-SQL with retrieved few-shot exemplars*.

## Related Decisions

- [ADR-0003](0003-model-first-star-schema-derived-semantic-columns.md) — where semantics went instead
- [ADR-0007](0007-index-only-nl-sql-pairs.md) — what *is* indexed
- Register: `RAG-3` (the original statement), `RAG-1` (no vector database), `PROD-3`, `PROD-7`, `LLM-9`

## References

- `docs/design/data-and-rag/DESIGN.md` §4, §Capacity numbers
- `docs/research/retrieval-2026-12.md` §6.2–6.3
