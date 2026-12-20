# ADR-0007: Index only NL→SQL pairs; stuff glossary, table docs and coverage; resolve entities lexically

**Status**: Proposed
**Date**: 2026-12-18
**Area**: rag / retrieval
**Premise amended by**: [ADR-0013](0013-llm-provider-groq-primary-gemini-embeddings.md) — stuffed
context is now charged against a **token-per-minute** budget, and embeddings against a **~20
requests/day** quota. The indexing decision stands; the stuffing *volume* does not.

## Context

"Make the RAG pipeline genuinely good" invites adding documents. The inventory of *candidate*
documents for this product is large: NL→SQL pairs, a metric glossary, table and column docs, coverage
notes, player/franchise/venue aliases, per-match narratives (1,243), per-player-season narratives
(3,343), and 295,732 deliveries.

Every document in a vector index costs three things on this deployment: embedding API calls at build
time, resident RAM (measured ~28 KB/doc in `InMemoryVectorStore`), and query latency (measured ~11
µs/doc for brute-force cosine, ×10 on 0.1 CPU).

Under ADR-0013 the embedding budget is **~20 requests per day, per model, per Cloud project** on a free
Gemini key. Build-time embedding is fine — the index is fingerprinted and cached, so it costs a handful
of calls per deploy — but the **per-question `embed_query` round trip is not**: at one per cold
question it supports ~20 distinct questions/day against the capacity plan's 300.

So the design question is not "what could we index" but **"what must be indexed, because nothing
cheaper works?"**

## Decision Drivers

- Retrieval exists to pick a *worked example*; it does not compute answers (ADR-0008).
- An embedding round trip is only worth paying where user phrasing genuinely diverges from every
  indexed token.
- Failures should be *legible*. A resolver that returns 2–3 candidates can ask a question; a cosine
  score of 0.83 cannot.

## Considered Options

### Option 1: Index everything (the RAG reflex)

- **Cons**: 7,010 narrative documents measure **205 MB resident and 826 ms/query** at a 10× penalty —
  41% of the request budget before the model is called. 6,642 of those 7,010 serve a route the research
  itself says to build last.

### Option 2: Index nothing; stuff everything

- **Cons**: the pair corpus stuffed whole is ~81,000 tokens. Not viable.

### Option 3: Index only the pairs; stuff the small corpora; resolve entities lexically

- **Pros**: ~720 vectors total; everything else is either free (stuffed) or deterministic (resolver).
- **Cons**: stuffed context is paid on every question whether or not it is needed.

## Decision

**Exactly one document type is in the vector index: a natural-language question paired with the SQL
that answers it. 120–180 of them.**

| Document type | Count | Treatment | Why |
|---|---:|---|---|
| NL→SQL pairs | 120–180 | **Indexed** (hybrid, k=4) | The only place user phrasing genuinely diverges from every indexed token |
| Whole schema | 17 tables rendered (of 18) | **Stuffed** | ~981 tok measured over a 14-table list — a lower bound, re-measure (ADR-0006) |
| Glossary (metric + formula + SQL fragment) | ~30 | **Stuffed** | ~2,400 tok; retrieving it would spend an embed round trip to save tokens we already have |
| Table/column docs | 14 | **Stuffed** | ~1,540 tok; column semantics `PRAGMA` cannot express |
| Coverage notes | ~10 | **Stuffed** | ~1,400 tok; the honesty layer |
| Player / franchise / venue aliases | **812 / 15 / 36** | **SQL dimensions + lexical resolver** | 40/40 top-1 over the 812-name squad universe, at zero embedding calls; fails *legibly* |
| Match / player-season narratives | 1,243 / 3,343 | **Out of scope** | 205 MB, 826 ms/query; a second product |
| Deliveries | 295,732 | **Never** | ADR-0008 |

**Chunking.** The governing rule for this domain is *a chunk is the unit you want injected whole*.
Every document here is already an atomic record, so recursive character splitting — the default RAG
reflex — is actively harmful: **half a CTE teaches a syntax error**. One pair is one chunk, never
split, **with no overlap anywhere**. Overlap exists to rescue prose split mid-argument; none of these
documents has a mid-argument.

**What is embedded** is the **question only** (~23 tokens), plus 2–3 hand-written paraphrases indexed
as extra vectors pointing at the same `doc_id`. The SQL (up to 3,044 chars), the table list and the
intent tags travel in `Document.metadata` and are rendered into the prompt *after* retrieval.

**Retrieval is hybrid**: a dense leg (`gemini-embedding-001` @ 768 dims) fused with a lexical leg by
**reciprocal rank fusion at `doc_id` level**, then a metadata pre-filter from the entity ids the
resolver already produced, `k=4`.

**The dense leg is best-effort; the lexical leg is the floor.** Because the embedding quota is ~20
requests/day (above), **on a 429, timeout or outage the retriever runs the lexical leg alone and RRF
fuses one leg** — the question is answered, flagged `retrieval=lexical-only` for the recall metric, and
never failed. A 512-entry `embed_query` LRU absorbs repeats but cannot create quota. This is survivable
only because this ADR's own argument is that the *discriminating* tokens here are exact and rare, which
is the lexical leg's strength; what degrades is the paraphrase recall the dense leg was added for.

## Rationale

**Why question-only embedding.** When `page_content` was `question + SQL`, ~97% of every embedded
string was near-identical CTE boilerplate, so cosine similarity ranked by **SQL shape** rather than by
what was asked. This is already `RAG-2` in the register and is the single highest-leverage retrieval
decision in the codebase; this ADR keeps it and must keep it.

**Why hybrid and not dense alone.** The question corpus has a tiny, highly-overlapping vocabulary
("most runs", "best economy"), while the *discriminating* tokens are exact and rare — `death overs`,
`super over`, `2016`, `at Chinnaswamy`, `vs`. Embeddings blur precisely the tokens that decide which
worked example is right.

**Why a lexical resolver instead of vector entity matching.** Measured **40/40 top-1** on the gold set
at zero embedding calls, using accent folding, particle-aware surname parsing, **initials-as-prefix**
matching (`R` ⊂ `RG Sharma`) and an appearance-count prior. The prefix insight is what moved it from
95% to 100%: a user types *first given name + surname*, so the query yields one initial while
Cricsheet carries all of them. And it fails legibly — a 2–3 candidate set becomes a disambiguation
question (fr-3).

**Prompt assembly** for `sql_generation`: system role + whole schema (981) + glossary (~2,400) +
table docs (~1,540) + coverage (~1,400) + k=4 pairs (3,088) + resolved entity hint + question ≈
**9,700 tokens**, falling to ~8,500 once new pairs are the expected ~40% shorter.

## Consequences

### Positive

- ~720 vectors = 2.11 MB float32 / 19.7 MB in `InMemoryVectorStore` — comfortably under the
  ~1,500-vector ceiling where a float32 `.npy` matrix (7× smaller, 140–550× faster) would earn its
  rewrite, so `InMemoryVectorStore` stays (`RAG-1`).
- Entity resolution costs zero API calls and is unit-testable without a key.

### Negative

- The stuffed corpora are paid on every question — and under ADR-0013's ~8K TPM they **no longer fit
  at full size**. ~5,340 tokens of glossary + docs + coverage must come down to ~1,700 so that
  `sql_generation` plus a repair attempt stays inside one minute's budget (DESIGN.md §3). **This is a
  real retreat from "stuff everything", and the trim is unargued detail until it is authored:** the
  glossary keeps the metrics the corpus actually uses, table docs keep the fact table and the rollups,
  coverage keeps the window and the handedness caveat.
- **Retrieving the glossary instead of stuffing it is now genuinely arguable**, where it was not when
  tokens were free — but it would cost a second embed round trip against a 20/day quota, which is the
  scarcer resource. Rejected for that reason, not because tokens are cheap.
- Hand-written paraphrases are authoring work, and they are the lever to pull if recall@4 is weak.
- Narrative questions (fr-8) stay unanswerable.

### Risks

- **The dense leg may be unavailable most of the day.** 20 embedding requests against 300 questions
  means the lexical-only path is the *common* path, not the exception, unless the dense leg moves to a
  provider with a free embedding endpoint (Cloudflare `bge-m3`) or a pre-embedded canonical query bank
  is built. Neither is decided here. **Measure hybrid vs lexical-only in the ablation — it now measures
  the normal case.**
- **A bare multi-term FTS5 `MATCH` is an implicit AND and returns silent zero recall.** Measured:
  `death overs economy since 2020` returns **0 hits** conjunctively and 2 with an OR rewrite. A hybrid
  leg with this bug contributes nothing and *looks like it is working*. **A fixture test asserting
  non-zero hits on a fixed query set is mandatory, not optional.**
- The corpus is the schedule. 120–180 verified pairs is weeks of work *before any eval number exists*;
  if authored against a schema detail that then changes, they are authored twice.

## Implementation Notes

- Keep the content fingerprint `sha256(embedding class ‖ model ‖ dims ‖ every doc id/text/metadata)`,
  but **split the cache per corpus** so one new glossary line does not re-embed the pairs. Add a
  bounded 512-entry `embed_query` LRU (≈1.5 MB). **Pre-warming at image build is a task, not a
  property** — `python_backend/Dockerfile` has no such step today, and a build-time pre-warm needs an
  embedding credential that Render's `sync: false` runtime secrets do not supply to the build. See
  DESIGN.md §Operations for the two credential paths.
- Corpus v2 intent buckets: 25 batting, 25 bowling, 20 phase/venue/season, 15 matchup, 15
  match/result, 10 super-over & DLS edge cases, **10 top-N with `LIMIT` and window functions** — the
  current corpus teaches **zero** `LIMIT`, **zero** window functions, **zero** `LIKE` and **zero**
  `strftime`, so "top 5 run scorers in 2026" has no idiom to copy.
- Every pair must execute against the real database (`RAG-7`) **and** return an author-asserted row
  count.
- Score retrieval separately from accuracy: recall@4 against the gold `doc_id`, entity-resolution
  top-1, accuracy with and without the glossary, hybrid vs dense-only, k ∈ {2,4,6}.

## Related Decisions

- [ADR-0013](0013-llm-provider-groq-primary-gemini-embeddings.md) — **the provider decision that
  re-opened this ADR's stuffing volume and capped the embedding budget**
- [ADR-0006](0006-delete-table-selection-stuff-whole-schema.md) — the calls this decision spends
- [ADR-0008](0008-facts-stay-in-sql-never-embedded.md) — the line this decision does not cross
- [ADR-0010](0010-retrieval-index-outside-llm-facing-database.md) — where the lexical leg lives
- Register: `RAG-1`, `RAG-2`, `RAG-4`, `RAG-5`, `RAG-6`, `RAG-7`, `LLM-2`

## References

- `docs/design/data-and-rag/DESIGN.md` §3, §Retrieval design and prompt assembly
- `docs/research/retrieval-2026-12.md` §2–§5
