# 01 — Requirements & Capacity: Data and RAG (2008–2026)

Status: **plan only.** Nothing in `python_backend/` or `src/` is modified by this document, no ETL is
implemented, and no tracked file changed. This is the contract the rest of the plan is judged
against: three lists (functional, non-functional, out-of-scope) and the arithmetic that turns every
"it fits" into a number.

Branch: `refactor/coding-practices` · `HEAD` `f977f470aae318a513ae510196d5bfda823429ca` ·
Companion documents: the recommended design is `docs/design/data-and-rag/DESIGN.md` (stay consistent
with it — where this document computes something new, it says so); vision and OKRs are
`docs/planning/00-vision.md`; the product case is `docs/product-analysis.md`.

**Provenance marks used throughout.** Numbers are useless without their origin, so each one carries
one:

| Mark | Meaning |
|---|---|
| **[M]** | Measured in the design run by a throwaway spike; recorded in `DESIGN.md` / `docs/research/` |
| **[M-prior]** | Measured in earlier research (`docs/research/data-profile-2026-12.md`, `retrieval.md`) |
| **[R]** | Read from the repository — a config default, a source line |
| **[V]** | Vendor-published limit, fetched and recorded in `docs/research/free-hosting-2026-12.md` |
| **[C]** | **Computed in this document** from the inputs beside it. Arithmetic checked by a throwaway measurement spike under `/tmp/wicketwise-spike/requirements-capacity/` (`calc.py`, `ceilings.py`) — spikes, not deliverables, and not to be committed |
| **[A]** | **Assumption.** Stated so it can be argued with, not hidden |
| **[?]** | **Not established.** No measurement exists |

Timings are Apple M4 Pro. Render free is a 0.1 CPU share, so every timing is used as a **ratio** and
multiplied by an assumed **10×** penalty. That multiplier is **[A]** and is load-bearing for the
whole latency argument — see §9.

---

## 1. The problem, restated in one sentence

> A single-user-at-a-time web app that answers natural-language questions about every IPL delivery
> from 2008-04-18 to 2026-05-31 by generating SQL against a read-only SQLite file, where the answer
> is either **arithmetically correct and re-derivable** or an **explicit refusal**, running inside
> free tiers that cap memory at 512 MB and LLM calls at an unverified daily number.

Two clauses in that sentence are the whole design. *"Arithmetically correct"* rules out approximate
retrieval over facts. *"An unverified daily number"* makes **LLM call count**, not latency and not
storage, the resource the architecture is optimised against.

---

## 2. Clarify-first: the inputs, and which ones are assumed

The five highest-leverage questions, answered. Where the user has not answered, the assumption is
written down rather than left silent.

| Question | Answer | Source |
|---|---|---|
| **Who uses it, and how?** | One developer plus demo visitors, through a Next.js dashboard; eight feature panels, four of which call the LLM backend. No accounts, no tenancy, no API consumers | `docs/product-analysis.md`; `docs/planning/05-frontend-ux-and-navigation.md` |
| **Core journeys** | (1) type a question → read a number with its SQL; (2) compare two players head-to-head; (3) read a generated summary | `/query`, `/h2h`, `/summary` **[R]** `python_backend/main.py:723–836` |
| **Scale?** | **50 DAU × 6 questions/day = 300 questions/day** | **[A]** — a portfolio/demo figure, carried from `DESIGN.md`'s capacity table. Nobody has measured traffic because there is none yet |
| **Read:write ratio** | **100:0.** The serving system has no write path at all; every write is build-time and off the serving box | `DESIGN.md` §Capacity (DATA-2) |
| **Latency / availability target** | One statement must finish inside `sql_timeout_ms=2000`; one request's model calls inside `request_budget_s=55.0`. Availability target: **none stated**, and the host sleeps after 15 minutes idle, so a ~1 minute cold wake is accepted | **[R]** `config.py:139`, `config.py:130`; **[V]** Render free |
| **Freshness / loss tolerance** | Upstream publishes roughly **1–2 times a year** with **no SLA**; staleness of weeks is acceptable; data loss is impossible because the database is a rebuildable derived artifact | `DESIGN.md` §Operations |
| **Peak factor** | **10×** on aggregate QPS **[A]**. But see §6.9 — aggregate peak is not the risk; a *single question's burst* against a per-minute rate limit is |

**The scale number deserves one sentence of defence.** 300 questions/day is low enough that every
concurrency, bandwidth and QPS question answers itself (§7), which is exactly why this document
spends its length on **memory, call count and token count** instead. A capacity plan that sized
request throughput here would be computing numbers that cannot change a decision.

---

## 3. Functional requirements

Verb-first, user-visible, testable. The `fr-*` ids match `DESIGN.md` §Requirements so the two
documents stay one contract; `FR-9`–`FR-11` are added here because a requirements document owes the
reader the operational surface the design assumes.

| id | The system must… | How it is tested | Priority |
|---|---|---|---|
| **fr-1** | Answer aggregate questions over **every delivery 2008-04-18 → 2026-05-31** (1,243 matches, 295,732 deliveries) | Gold-set partition **P2** (2017–2026) moves from 0% — the rows do not exist today — to ≥85% | **core** |
| **fr-2** | Compute metrics with the **correct denominators**: strike rate over *balls faced*, economy over *legal balls* and *bowler-charged runs*, wickets *excluding run-outs* | The three-bowler regression table (Zaheer 7.56, Malinga 6.67, Harbhajan 7.00) is reproduced as a test, not prose | **core** |
| **fr-3** | Resolve the names users actually type, and **ask a disambiguation question rather than guess** | Entity-resolution top-1 scored separately from accuracy; 40/40 on the gold set today **[M-prior]** | **core** |
| **fr-4** | State explicitly when an attribute is **not held**, instead of reporting it as zero or silently dropping the row | Gold-set partition **P3** (20 questions) where an explicit *"not held"* scores as **correct** | **core** |
| **fr-5** | Answer across seasons, phases, venues, franchise renames, super overs and D/L results | Covered by P1/P2; the 19 season labels, 11 franchises, 36 venues and 16 super-over matches are fixtures | **core** |
| **fr-6** | Refresh from upstream **without re-authoring anything**, detecting change by `Last-Modified` and SHA-256 | A second ETL run over unchanged inputs ends in one request (304) and reproduces identical per-table checksums | **core** |
| **fr-7** | Answer matchup questions needing handedness or bowling type ("Kohli vs left-arm pace, overs 16–20") | — | **stretch, blocked** on a licence decision (§8, open question 1) |
| **fr-8** | Answer recall-shaped narrative questions ("find matches like the 2019 final") | — | **stretch, deferred** behind the accuracy gate |
| **FR-9** | Report its own data coverage from the data (`MIN`/`MAX(match date)`), never from a hand-written string | The eight hard-coded "2008 to 2016" sites are deleted, including the **four test files that currently pin the wrong claim** **[M]** | **core** |
| **FR-10** | Expose `pipeline_version` and `schema_version` on `/health`, and **refuse to serve** a database whose version disagrees with the corpus | `/health` assertion; startup refusal test | **core** |
| **FR-11** | Ship the ODC-By attribution notice **and** licence text beside the committed artifact (conveying the database, §4.2, not merely a Produced Work, §4.3) | File presence check in CI; UI footer and README line | **core** |

**Ranked to the core three.** If only three survive, they are **fr-2** (correct denominators),
**fr-1** (the last ten seasons), **fr-4** (refuse rather than invent). That ordering is deliberate
and contradicts the user's framing: the complaint was "the data is old", but a correct pipeline over
stale data is recoverable by one refresh, whereas fresh data under a corpus that computes economy
7.4% wrong produces *more* confidently wrong answers than it does today, over 2.2× as many matches.

---

## 4. Non-functional requirements

Each target carries the measurement that decides it and the place it binds. A requirement without a
number is a wish; a number without a measurement method is a different kind of wish.

| id | Axis | Target | Measured by | Current standing |
|---|---|---|---|---|
| **nfr-1** | **accuracy** | **≥85% result-row exact match at ≥70% coverage, ≤2% confidently wrong**, on a frozen **80-question** gold set with gold SQL *and* gold result rows | Eval in CI; scored by **result rows**, not SQL string similarity | **Unmeasurable today.** The published 43% rests on a 10-case file no `.py` reads **[M-prior]** |
| **nfr-2** | **latency** | Every query shape the corpus teaches completes inside **`sql_timeout_ms=2000`** on 0.1 CPU (10× **[A]**) | Hot-shape timings in CI | **1.13× margin today** — 176.9 ms local ⇒ ≈1,769 ms at 10× **[M]**. Negative at Cricsheet scale |
| **nfr-3** | **memory** | Steady-state RSS **≤330 MB of 512 MB**, including the vector index and its tmpfs dump — which is charged **twice** during `load()` | RSS probe at boot and after first query | Projected **189–310 MB** **[C]** → **20 MB of slack (6%)** against the target in the worst case. See §6.4 |
| **nfr-4** | **calls** | **No more LLM calls per question than today. A design that adds a call must delete one** | Call counter per endpoint in the eval harness | Satisfied by construction: 3–5 chat + 2 embed → **2 chat + 1 embed** **[M]** |
| **nfr-5** | **reproducibility** | Identical **row counts and per-table checksums over sorted rows**. File bytes explicitly **not** promised | Manifest diff in CI | Not implemented; there is **no CI at all** **[M]** |
| **nfr-6** | **build memory** | ETL peak RSS **≤50 MB**, and never inside the web process | `resource.getrusage` in the ETL gate | Projected **36 MB** streaming vs **485 MB** materialised **[M-prior]** |
| **nfr-7** | **integrity** | The SQL guard's authorizer allowlist is **not widened**; no retrieval structure lives in the database the generated SQL reads | Authorizer test; FTS5 lives in a separate file behind a separate connection | Holds — and is the reason FTS5 is not added to the main file |
| **NFR-8** | **cold start** | A woken instance must not *also* have to embed: the index is pre-warmed at image build and the frontend pings `/health` on page load | Boot-to-first-answer timing with a cold container | ~**1 minute** container wake is accepted **[V]**; the embedding stall on top of it is not |
| **NFR-9** | **cost** | **$0/month**, and **no credit card** anywhere in the stack | Any host requiring a card is disqualified | Binds the host choice — see the conflict in §6.8 |
| **NFR-10** | **licence compliance** | Attribution and licence text ship with the artifact; any SLA is worded as **pipeline fidelity, never factual accuracy** | File presence check; wording review | Two obligations, not one — ODC-By §4.2 *and* §4.3 **[M]** |

**Top three characteristics** (assumed, not user-stated, and consistent with `DESIGN.md`):
**reliability → performance → evolvability.** Reliability leads because nfr-1 makes a confidently
wrong number *the* defining failure. Performance is second because 0.1 CPU and a 2,000 ms watchdog
decide whether a correct query ever returns. Evolvability is third because the few-shot corpus is
bound to the schema, so changing the schema later costs the corpus a second time.

---

## 5. Out of scope

Deferral is a decision. Each exclusion carries the *kind* of reason, because "we chose not to" and
"we are not permitted to" are different facts.

| Excluded | Kind of reason | Reason |
|---|---|---|
| Live, in-play or same-day data | **Focus** | The archive publishes 1–2×/year with no SLA. A T+24h corpus cannot serve a T+2h job, and pretending otherwise is the strategy contradiction already named in `product-analysis.md` §(a) |
| **Scraping ESPNcricinfo** | **Prohibited** | Terms bar automated extraction *expressly including* for developing an AI tool; the edge 403s even on `robots.txt` |
| **Scraping iplt20.com** | **Prohibited** | Barred by terms despite a permissive `robots.txt`. **`robots.txt` is not a licence** |
| **Kaggle as a source** | **Gated** | Behind authentication; crawling it means evading auth |
| **"Scrape those sites recursively"** (the user's phrasing) | **Unnecessary *and* prohibited** | One 6.86 MB zip replaces ~2,487 requests for the *same bytes* **[M-prior]** — crawling is slower, more fragile and ruder to a volunteer-run site for **zero extra data** |
| Wikipedia for franchise renames | **Disproportionate** | ~60 rename facts; hand-curated and reviewable beats a crawler |
| Writes of any kind (accounts, saved queries, feedback) | **Focus** | A read-only serving system is what makes rollback one env var and no migration |
| Managed vector DB / ANN / cross-encoder / LLM rerank / HyDE / multi-query | **Cost** | ~300 documents make brute force 1.4 ms **[M-prior]**; no reranker model fits 512 MB; the rest add the one resource that binds — **calls** |
| LLM-generated narrative summaries as *stored documents* | **Focus + cost** | ~4,600 generation calls on a free tier, and a second source of truth that can contradict the SQL answer |
| Captain/keeper flags, Man of the Series, Orange and Purple Cap as **source** facts | **Scope** | Derivable or absent upstream; P3 treats them as honest refusals |
| Multi-region, autoscaling, read replicas, caching tier, queues | **Scale** | §7 shows the numbers that make each unnecessary; building any of them is the failure mode this document exists to prevent |
| Accounts, metering, quotas, billing | **Focus** | `product-analysis.md` already prices this at 3–4 unscoped weeks; it sits *after* the accuracy gate, not before |

**Not excluded to dodge difficulty.** The two genuinely hard parts stay in: the semantic layer
(fr-2) and an accuracy number anyone can re-derive (nfr-1). What is cut is everything that would let
the project look busy without moving either.

---

## 6. Capacity

### 6.1 Inputs, in one place

| Input | Value | Mark |
|---|---:|---|
| DAU | 50 | **[A]** |
| Questions per user per day | 6 | **[A]** |
| Questions/day | **300** | **[C]** |
| Read:write | 100:0 | design |
| Peak factor (aggregate) | 10× | **[A]** |
| Answer payload | ~5 KB | **[A]** |
| Retention | Indefinite; the artifact is rebuilt, not accumulated | design |
| `rag_k` | 4 | **[R]** `config.py:148` |
| `prompt_max_rows` / `sql_max_rows` | 50 / 500 | **[R]** `config.py:141`, `:133` |
| `sql_timeout_ms` / `request_budget_s` | 2,000 ms / 55.0 s | **[R]** `config.py:139`, `:130` |
| Embedding model / dims | `models/gemini-embedding-001` / **768** | **[R]** `config.py:104`, `:109` |

### 6.2 Data volumes

| Quantity | Value | Mark |
|---|---:|---|
| Deliveries | **295,732** | **[M-prior]** |
| Matches | **1,243** (2008-04-18 → 2026-05-31) | **[M-prior]** |
| Innings rows | 2,514 (max 136 deliveries in one innings) | **[M-prior]** |
| Seasons | 19 labels — three are split-year (`2007/08`, `2009/10`, `2020/21`), so **there is no plain `2008`** | **[M-prior]** |
| People in the registry / in this archive | 19,065 / **964** (967 name strings) | **[M-prior]** |
| Raw venue strings → venue ids | 60 → **36** | **[M-prior]** |
| Team strings → franchises | 19 → **11** | **[M-prior]** |
| Squad rows | 27,909 | **[M-prior]** |
| Player-season pairs (batted or bowled) | 3,343 | **[M-prior]** |
| Download / extracted | 6.86 MB zip → **94.98 MB** extracted (**13.8×**) | **[M-prior]**, ratio **[C]** |
| `all_matches.csv` | 45.51 MB, 27 columns | **[M-prior]** |
| Per-match `_info.csv` total | 3.48 MB across 1,243 files | **[M-prior]** |
| What the legacy DB holds by comparison | 577 matches, 136,590 balls, 469 players — **46.4% of matches, 0% of the last ten seasons** | **[M-prior]** |

**Growth is a season, not a stream.** One IPL season adds ~74 matches and **~17,500 deliveries** —
**+5.9%** on the delivery count, once a year **[C]**. Nothing about this workload is incremental in
the streaming sense, which is why the refresh story is "re-ingest whole in 1.2 s" and not a merge
engine.

### 6.3 Database size

| Artifact | Size | Mark |
|---|---:|---|
| Rebuilt database, index-free | **39.53 MB** | **[M-prior]** |
| …gzip -9 | **8.91 MB** (4.44× compression **[C]**) | **[M-prior]** |
| …with Cricsheet text ids as fact foreign keys instead | 49.82 MB — **+26% on the smaller base** **[C]** (`DESIGN.md` quotes 23%; the 10.29 MB delta is 26% of 39.53 or 21% of 49.82, so state the base) | **[M-prior]** |
| …denormalised wide table | 78.6 MB vs 37.9 MB | **[M-prior]** |
| Legacy shipped DB, for scale | 12.79 MB at 2.2× fewer matches | **[M-prior]** |
| Each `delivery` index | 2.7–4.8 MB; everything off the fact ≤0.3 MB | **[M-prior]** |
| Index build in the Docker layer | 0.33 s | **[M-prior]** |
| Per-season growth | **+2.34 MB raw / +0.53 MB gz** | **[C]** from 17,500 ÷ 295,732 × 39.53 MB |
| Repository growth | ~9 MB per refresh; **~85 MB over five years** at 1–2 refreshes/year | **[C]** |

**Why indexes are not committed.** They are *derived*: 2.7–4.8 MB each against a 0.33 s rebuild. The
artifact ships index-free and the Docker layer builds them — which also keeps the committed-history
growth at ~9 MB/refresh rather than ~20 MB. The stated escalation trigger is **100 MB of artifact
history** (reached at ~11 refreshes, i.e. 5–10 years at the expected cadence **[C]**), at which point
the artifact moves to a GitHub Release asset.

### 6.4 Index size and RAM — the constraint that decides the architecture

**The planned index.** 180 NL→SQL pairs × (1 question + 3 paraphrases) = **720 vectors**.

| Quantity | Value | Mark |
|---|---:|---|
| float32 payload | **2.21 MB** (base-10) = **2.11 MiB** (base-2) | **[C]** — `DESIGN.md`'s "2.11 MB" is MiB; same bytes, different unit |
| `InMemoryVectorStore` RSS @ 28 KB/doc | **19.7 MB** | **[C]** from **[M-prior]** |
| JSON dump @ 21 KB/doc | **14.8 MB** | **[C]** from **[M-prior]** |
| Peak during `load()` (JSON text **and** parsed floats resident) | **~34 MB** | **[C]** |
| `similarity_search(k=4)` @ ~11 µs/doc | **7.9 ms** local → **~79 ms at 10×** | **[C]** from **[M-prior]** |
| `embed_query` LRU, 512 entries × 768 float32 | **1.57 MB** | **[C]** |
| Storage-swap ceiling (~1,500 vectors) | **375 pairs** before a float32 `.npy` matrix earns its rewrite | **[C]** |

So the 180-pair plan sits at **48% of its own storage ceiling** — roughly 2× headroom before the
`InMemoryVectorStore` → `.npy` decision has to be revisited (`.npy` is 7× smaller and 140–550× faster
**[M-prior]**, but it is a rewrite, and 720 vectors do not need it).

**The 512 MB budget, itemised [C].**

| Component | MB | Basis |
|---|---:|---|
| Python 3.12 + FastAPI + uvicorn + `langchain-core` + `langchain-google-genai` + `google-genai` | 150–250 | **[M-prior]** |
| SQLite page cache over a 39.53 MB `mmap`'d file | 2–8 | **[M-prior]** |
| Vector index, 720 vectors in `InMemoryVectorStore` | 20 | **[C]** |
| tmpfs dump, charged while loading | 15–30 | **[M-prior]** (`index_cache_dir` defaults to `/tmp`, which is tmpfs on Render) |
| `embed_query` LRU | 2 | **[C]** |
| **Total** | **189–310** | **37–61% of 512** |

Against **nfr-3's 330 MB**, the worst case leaves **20 MB of slack — 6%** **[C]**. That is thin
enough to state as a risk rather than a pass, and it is why pre-warming the index at image build is
mandatory: the 15–30 MB tmpfs charge is the one line that can be paid at build time instead of at
wake time.

**The two numbers that kill the alternative designs [M]:**

| Rejected shape | RSS | Query | Verdict |
|---|---:|---:|---|
| Deliveries as vectors (295,732 × 768 × 4 B) | **908 MB** = 866 MiB — **1.7× the box** **[C]** (`DESIGN.md` says 1.8×; 866 MiB ÷ 512 MiB = 1.69×) | ~32.5 s at 10× | Never |
| …in `InMemoryVectorStore`'s Python-float form | ~**8 GB**, ~6 GB dump | — | Never |
| Narrative card corpus, 7,510 vectors | **205 MB** resident | **826 ms** at 10× — 41% of the request budget before the model is called | Deferred |
| Same facts as SQLite | **2–8 MB** page cache over a 39.53 MB `mmap` | **0.88 ms** | Chosen |

**A point worth making explicitly: RAM here is a fixed cost, not a per-user cost.** The index, the
framework and the page cache are paid once at boot; a request adds a 500-row result set and a 50-row
prompt. So "does it fit in 512 MB?" is answerable **once, at startup, with an RSS probe** — it does
not need a load test, and no amount of traffic growth changes the answer. That is an unusual property
and it is worth not forgetting, because it means the memory risk is a *deployment* risk, not a
*scaling* risk.

### 6.5 Embedding calls and time

| Quantity | Value | Mark |
|---|---:|---|
| Build: 720 vectors at batch size 100 | **8 HTTP requests**, ~1–2 s wall | **[C]** from **[M-prior]** (111 docs = 2 requests) |
| When the build runs | **At image build**, never at wake | design — **NFR-8** |
| Per-request `embed_query` | **1 round trip per `/query`** (today 2; `/h2h` today 4) | **[M]** |
| Embed calls/day at 300 questions | **300** target vs **600** today | **[C]** |
| Cache invalidation | `sha256(embedding class ‖ model id ‖ dims ‖ every doc id/text/metadata)`, **split per corpus** so one glossary line does not re-embed the pairs | design |
| LRU hit effect | Removes the whole round trip for repeat/near-repeat questions — the common case in a demo | **[A]** |

**Build cost is a non-issue and should stop being discussed as one.** Eight HTTP requests, once, at
image build. The cost that matters is the **per-request round trip**, which is why the plan deletes
one of the two (`table_selection`'s) rather than optimising the index.

### 6.6 LLM calls and tokens per question

**Calls — the binding resource.**

| Endpoint | Chat calls today | Embed today | Chat target | Embed target | Mark |
|---|---:|---:|---:|---:|---|
| `/query` | **3–5** | 2 | **2** | **1** | **[M-prior]** → design |
| `/summary` | 4–6 | 2 | 3 | 1 | **[M-prior]** → **[C]** |
| `/what-if` | 4–6 | 2 | 3 | 1 | **[M-prior]** → **[C]** |
| `/h2h` | **5–9** | **4** | **3** | **2** | **[M-prior]** → **[C]** |

At 300 questions/day: **900–1,500 chat + 600 embed calls/day today → 600 chat + 300 embed** **[C]**.

**Tokens.**

| Prompt | Today | Target | Mark |
|---|---:|---:|---|
| Whole-schema render (14 tables) | — | **981 tok** | **[M]** |
| Today's 5-table selection, for comparison | **983 tok** | — | **[M]** — *the whole schema is cheaper than selecting part of it* |
| `sql_generation` | **4,336 tok** @ k=4 | **8,500–9,700 tok** | **[M]** / design |
| …marginal cost per extra few-shot example | ~**+770 tok** | — | **[M-prior]** |
| …entire corpus stuffed instead of retrieved | 23,473 tok (55 docs) → **~81,000 tok** (180 docs) | — | **[M-prior]** / design |
| `result_formatting` @ 500 rows | **10,778 tok** | — | **[M-prior]** |
| `result_formatting` @ `prompt_max_rows=50` | — | **~1,238 tok** (178 fixed + 1,060 rows) | **[C]** |
| **Input tokens per `/query`** | ~5,574 **plus a table-selection call** | **9,738–10,938** | **[C]** |
| Output tokens per `/query` | ~550 | ~550 | **[A]** |
| **Tokens/day** at 300 questions | — | **~3.4 M** | **[C]** |
| **Tokens/month** | — | **~103 M** | **[C]** |

The design **doubles input tokens while halving calls**, and that is the trade it is making on
purpose: tokens are not metered against anything that binds here, calls are. Every added token is
schema truth, a metric denominator or a coverage caveat — which beats a 5th and 6th exemplar at ~770
tok each.

**The `prompt_max_rows=50` finding is worth stating plainly** **[C]**: because the formatter prompt
is ~90% result rows, the knob that controls formatting cost is `prompt_max_rows`, not prompt wording.
At 500 rows the formatter prompt (10,778 tok) is *larger than the SQL prompt*; at 50 it is 1,238.
`sql_max_rows=500` and `prompt_max_rows=50` being separate settings **[R]** is the thing that keeps
that true, and neither should be raised without recomputing this line.

### 6.7 Request latency budget

| Stage | Local | At 10× **[A]** | Against |
|---|---:|---:|---|
| Entity resolution (lexical) | <1 ms | <10 ms | — |
| Hybrid retrieval, 720 vectors | **7.9 ms** **[C]** | **~79 ms** | `request_budget_s` 55 s |
| FTS5 lexical leg | 0.07–2.5 ms **[M]** | ≤25 ms | — |
| **Rollup hot path** | **0.88 ms** **[M]** | **~9 ms** | **227× margin** vs 2,000 ms **[C]** |
| Raw-fact aggregate, no rollup | 96.41 ms **[M]** | ~964 ms | 2.07× margin **[C]** |
| SQL view instead of a rollup | 116.9 ms **[M]** | ~1,169 ms | 1.71× **[C]** — *a view costs 0 bytes and 0 speed* |
| Corpus's most-retrieved shape, shipped DB | 176.9 ms **[M]** | ~1,769 ms | **1.13×** **[C]** — today's actual margin |
| Candidate A's hot shape | 458–491 ms **[M]** | ~4.6–4.9 s | **0.41× — the watchdog kills it** **[C]** |
| Gemini chat round trips, 2 × | — | seconds | `llm_timeout_s=30.0`, `request_budget_s=55.0` **[R]** |
| Container cold wake | — | **~60 s** **[V]** | Mitigated by a `/health` ping on page load |

**Read that table for its ratios, not its decimals.** The architecture-deciding fact is that the
rollup path and the view path differ by **133×**, which moves a 1.71× margin to a 227× one. The
second fact is that the LLM round trips dominate the wall clock by two orders of magnitude over the
SQL — so **SQL latency is a watchdog-compliance question, not a user-experience question**.

### 6.8 Free-tier limits

**Render free (backend) [V].** 512 MB / 0.1 CPU, sleeps after 15 min idle, ~1 min wake.

| Limit | Allowance | Projected use | Utilisation |
|---|---:|---:|---|
| Memory | 512 MB | **189–310 MB** | **37–61%** **[C]** — the binding one |
| CPU | 0.1 share | assumed 10× penalty | **[?]** never measured on Render |
| Bandwidth | 5 GB/mo | 300 q/day × 5 KB × 30 = **45 MB** | **0.9%** **[C]** |
| Instance hours | 750/mo/workspace | 730 h if always-on; ~300 h at 10 h/day awake | **40%** **[C]** — and **one service only** |
| Build minutes | 500/mo | minutes per build | tens of builds/mo **[C]** |

**Gemini free tier (LLM) [?].** **The exact RPM/RPD is not established** — the rate-limit page
returns **403 to automated clients**, so no number could be fetched. What is confirmed: a free tier
exists, `gemini-4-hydrogen` is on it, and the Flex/Priority inference tiers are paid-only. Since this
is the resource the whole architecture is optimised against, it is presented as a **sensitivity
table** rather than a figure **[C]**:

| If chat RPD is… | Questions/day today (3–5 calls) | Questions/day at target (2 calls) | Implied DAU @ 6 q/day |
|---:|---:|---:|---:|
| 50 | 10–16 | **25** | 4 |
| 100 | 20–33 | **50** | 8 |
| 250 | 50–83 | **125** | 21 |
| 1,000 | 200–333 | **500** | 83 |
| 1,500 | 300–500 | **750** | 125 |

**The sharper form of this risk is per-minute, not per-day** **[C]**. Rate limits on free tiers are
usually RPM, and one question is a *burst*:

| Endpoint | Calls today | % of an RPM-10 budget, from **one question** | At target |
|---|---:|---:|---:|
| `/query` | 3–5 | 50% | 20% |
| `/summary`, `/what-if` | 4–6 | 60% | 30% |
| **`/h2h`** | **5–9** | **90%** | **30%** |

A single `/h2h` question can consume **90% of a one-minute budget by itself** if RPM is 10. That is
the concrete content of **nfr-4** — "a design that adds a call must delete one" is not an aesthetic
rule, it is the difference between a demo that works and one that 429s on its second click.

**Vercel Hobby (frontend) [V].** 2 GB / 1 vCPU fluid functions, 300 s max duration.

| Limit | Allowance | Projected use | Utilisation |
|---|---:|---:|---|
| Invocations | 1,000,000/mo | 9,000 | **0.9%** **[C]** |
| Fast data transfer | 100 GB/mo | ~0.27 GB | **0.3%** **[C]** |
| Active CPU | 4 CPU-hrs/mo | 0.12–0.50 CPU-hrs @ 50–200 ms/request **[A]** | **3–13%** **[C]** |
| **Provisioned memory** | **360 GB-hrs/mo** | **50 / 150 / 275 GB-hrs** at 10 / 30 / 55 s wall | **14% / 42% / 76%** **[C]** |

**This is a finding, not a restatement.** A server action that holds a 2 GB fluid function open while
the backend waits on two sequential Gemini calls is charged **provisioned memory for the whole wall
time**, including the time it spends doing nothing. At the worst case permitted by
`request_budget_s=55.0` **[R]**, 300 questions/day consumes **76% of the Hobby provisioned-memory
allowance** **[C]** — the second-tightest limit in the entire stack, and one that nothing in the
current plan monitors. Two cheap mitigations exist and neither is in the plan yet: configure the
function below 2 GB (the allowance is GB-hrs, so 1 GB doubles every figure), and keep the per-request
wall time down, which is the same thing as keeping the call count down. Also recorded: Vercel ToS §4
restricts Hobby to **personal/non-commercial** use, which is consistent with a portfolio deployment
and inconsistent with `product-analysis.md`'s monetisation paths.

**An accepted conflict, recorded rather than resolved silently.** `docs/planning/refactor/plan.json`'s `target_stack`
selects **Google Cloud Run at 1 GiB** as the backend host, because 512 MB "sits at or under the
LangChain + google-genai working set". `DESIGN.md` sizes everything against **Render free at
512 MB / 0.1 CPU**. Both are defensible and they are not the same box.
**Resolution: size for Render, deploy where the card allows.** Render is the stricter box *and* the
only card-free one (**NFR-9**), so designing to 512 MB keeps the project honest; Cloud Run's 1 GiB is
then the documented escape hatch if the RSS probe comes in above nfr-3's 330 MB, and it buys a real
CPU too, which would retire the 10× assumption entirely. Note the consequence: **moving to Cloud Run
invalidates the latency argument in the generous direction**, so it is a safe move, never a forced
rework.

### 6.9 Which limit binds first

Ceilings, expressed as the DAU at which each limit is reached, 6 questions/day each **[C]**:

| Limit | Ceiling | Rank |
|---|---:|---|
| **Gemini free-tier chat RPD** (if 250) | **~21 DAU** | **1 — binding, and [?] unverified** |
| **Vercel Hobby provisioned memory** @ 2 GB × 55 s | **~65 DAU** | **2** |
| …@ 2 GB × 30 s | ~120 DAU | |
| …@ 2 GB × 10 s | ~360 DAU | |
| Render memory | **not a function of DAU** — fixed cost, verified once at boot | — |
| Render instance hours (750/mo) | 25 h/day of awake time for one service | not reachable |
| Render bandwidth (5 GB/mo) | 1,000,000 answers/mo at 5 KB | not reachable |
| SQLite throughput (~1,000 QPS) | **28,800× headroom** at 0.035 peak QPS | not reachable |

**The ordering is the point.** The two limits that bind are both **external and per-call**, and the
one everybody instinctively worries about — the 512 MB box — is a fixed cost that does not move with
traffic. Which means: spend the engineering on **call count** (nfr-4) and on an **RSS probe at boot**
(nfr-3), and spend none of it on throughput.

---

## 7. What capacity explicitly does *not* constrain

Written down so that no one later builds for it, and so that a reviewer can see the omissions are
decisions:

| Non-constraint | Number | Consequence |
|---|---|---|
| **Concurrency / QPS** | 0.0035 avg, 0.035 peak QPS; one SQLite node sustains ~1,000 **[C]** | No connection pool sizing, no replicas, no load balancer, no autoscaling policy |
| **Write throughput** | **n/a** — the serving system has no write path | No transactions, no locking strategy, no WAL tuning, no backup/restore runbook. The database is derived; "restore" means "rebuild in 1.2 s" |
| **Read-through cache** | **n/a** at 0.88 ms | No Redis, no cache invalidation problem. The only caches are SQLite's page cache and a 512-entry `embed_query` LRU (1.57 MB) |
| **Bandwidth / egress** | A few kB at 0.035 peak QPS | No CDN decision for API responses |
| **Sharding / partitioning** | 39.53 MB on one node | Not a conversation |
| **Durability / data loss** | Loss is impossible by construction | The artifact is reproducible from a checksummed upstream archive. No RPO, no RTO |

---

## 8. Open unknowns, ranked by what they would change

| # | Unknown | What it would change | Cost to close |
|---|---|---|---|
| 1 | **Gemini free-tier RPM/RPD** **[?]** — the page 403s automated clients | *Everything about nfr-4.* If RPM is generous, deleting table selection is optional; if RPM is 10, `/h2h` needs restructuring before launch | **Minutes**, in a browser, by a human reading AI Studio. **The cheapest high-value measurement in the entire plan and it is still open** |
| 2 | **The 0.1 CPU penalty** **[A]** — assumed 10×, never measured on Render | If it is ~3×, Candidate A's latency objection mostly dissolves and the compatibility path becomes attractive again | One deploy, one timing endpoint, one afternoon |
| 3 | **Steady-state RSS on Render** **[C] not [M]** — projected 189–310 MB against nfr-3's 330 MB | 20 MB of slack is thin; if the framework lands at the top of its 150–250 MB range *and* the tmpfs dump is charged twice, nfr-3 fails and the host moves to Cloud Run | One deploy with an RSS probe at boot and after the first query |
| 4 | **Vercel per-request wall time** **[A]** — 10 / 30 / 55 s drives 14% / 42% / 76% of the GB-hr allowance | Whether the frontend tier is comfortable or 76% consumed; also whether function memory should be lowered from 2 GB | One deploy; Vercel reports it |
| 5 | **Cost per authored NL→SQL pair** **[?]** | If one verified pair takes >2 hours, 180 pairs is a quarter, not a phase, and the corpus should be staged at 40 pairs first | Author five pairs and time them |
| 6 | **`player_meta` licence** **[?]** — blocks **fr-7** and nothing else | Whether handedness/bowling type reach the remaining 503 players at all | A user decision, not an engineering task |

**One honesty note on the DAU figure.** 50 DAU × 6 questions is **[A]** and nothing measures it. It
is, however, a *conservative* assumption in the only direction that matters: at the Gemini ceiling in
§6.9, the free tier may not even support 50 DAU, so the architecture is already sized for less
traffic than assumed — and every non-LLM limit has 10²–10⁴× headroom, so being wrong by 10× on
traffic changes nothing except the LLM tier.

---

## 9. Traceability: requirement → number → gate

The point of this document is that every requirement has something to be measured against, and every
measurement has somewhere to run. The last column is where this currently breaks.

| Requirement | The number it rests on | The gate that enforces it | Exists? |
|---|---|---|---|
| fr-1 | 1,243 matches / 295,732 deliveries / 2,514 innings / 401,738 runs | ETL completeness axis | No — **no CI** **[M]** |
| fr-2 | Zaheer 7.56 / Malinga 6.67 / Harbhajan 7.00 **[M]** | Regression test + rollups-equal-facts | No |
| fr-3 | 40/40 top-1 **[M-prior]** | Entity-resolution score, reported separately | No |
| fr-4 | 1 of 331 bowlers and 7 of 136,590 deliveries dropped today by an `INNER JOIN` **[M]** | Gold-set partition P3 | No |
| fr-6 | SHA-256 per artifact; 304 ends the run in one request | Refresh dry-run in CI | No |
| FR-9 | Eight hard-coded sites, **four of them tests** **[M]** | Derived-coverage assertion | No |
| nfr-1 | ≥85% at ≥70% coverage, ≤2% confidently wrong, n=80 | Eval in CI, **no-regression** not absolute | No |
| nfr-2 | 0.88 ms rollup → ~9 ms at 10×, **227× margin** **[C]** | Hot-shape timing assertion | No |
| nfr-3 | 189–310 MB of 512, **20 MB slack** **[C]** | RSS probe at boot | No |
| nfr-4 | 2 chat + 1 embed; `/h2h` at 90% of an RPM-10 minute **[C]** | Call counter per endpoint | No |
| nfr-5 | Row counts + per-table checksums over sorted rows | Manifest diff | No |
| nfr-6 | 36 MB streaming vs 485 MB materialised **[M-prior]** | `getrusage` in the ETL gate | No |
| nfr-7 | Authorizer denies action 19 (`PRAGMA data_version`) **[M]** | Authorizer test; FTS5 in a separate file | Partly (the guard exists; no test pins it) |
| NFR-10 | ODC-By §4.2 **and** §4.3 **[M]** | File-presence check | No |
| Schema token budget | 981 tok, fail above **1,200** **[M]** | Schema-token assertion | No |

**Fourteen of fifteen rows say "No" for the same reason: there is no `.github/` directory [M].**
That is why "stand up CI" is step 1 of the ship order and not a hygiene task — it is the
precondition for every number in this document meaning anything after the day it was written.

---

## 10. The three lists, in one screen

**Functional (core):** answer over all 1,243 matches · correct denominators · resolve names or ask ·
refuse rather than invent · seasons/phases/venues/renames/super-overs/DLS · refresh by hash ·
derived coverage window · versioned `/health` · licence shipped.
*(Stretch: handedness matchups — blocked on a licence decision; narrative recall — deferred.)*

**Non-functional:** ≥85% at ≥70% coverage with ≤2% confidently wrong · every taught query shape
inside 2,000 ms on 0.1 CPU · ≤330 MB RSS of 512 · no more LLM calls than today · checksum
reproducibility · ≤50 MB ETL RSS · an unwidened SQL guard · no embedding at wake · $0 and no card ·
pipeline-fidelity wording only.

**Out of scope:** live data · all scraping (prohibited, gated, or simply pointless against a 6.86 MB
zip) · writes · managed vector infrastructure and rerankers · generated narratives as stored
documents · accounts and billing · every form of horizontal scale.

**Treat all three as a hypothesis.** The three inputs that would force a re-scope are named in §8:
the Gemini rate limit (changes nfr-4), the real CPU penalty (changes nfr-2 and could reopen the
rejected candidate), and the cost of authoring one NL→SQL pair (changes the whole schedule).
