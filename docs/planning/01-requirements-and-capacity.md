# 01 — Requirements & Capacity: Data and RAG (2008–2026)

Status: **plan only.** Nothing in `python_backend/` or `src/` is modified by this document, no ETL is
implemented, and no tracked file changed. This is the contract the rest of the plan is judged
against: three lists (functional, non-functional, out-of-scope) and the arithmetic that turns every
"it fits" into a number.

Branch: `refactor/coding-practices` · `HEAD` `26d71ab4f002d91a56ae0a94733d021c8c003f45` ·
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
> free tiers that cap memory at 512 MB and the chat provider at **~8,000 tokens per minute and
> ~200,000 tokens per day**.

Two clauses in that sentence are the whole design. *"Arithmetically correct"* rules out approximate
retrieval over facts. The token cap makes **tokens per minute and per day**, not latency, not storage
and **not call count**, the resource the architecture is optimised against.

> **This sentence was rewritten on 2026-12-18 and the change is not cosmetic.** Until the provider
> decision (ADR-0013, `docs/planning/06-llm-provider.md`) this document said *"an unverified daily
> number"* and concluded that **calls**, not tokens, were binding — a conclusion that shaped nfr-4,
> PRM-5's CI ceiling, the justification for deleting table selection, and the ranking in §6.9. Groq is
> now primary for chat and is **token-bound**; Gemini drops to embeddings plus fallback at **~20
> requests/day per model per Cloud project**. §6.5, §6.6, §6.8 and §6.9 below are re-derived against
> those limits, and the former unknown #1 ("read Gemini's RPM/RPD") is **closed by decision**, not by
> measurement. What replaces it is sharper: none of the Groq numbers has ever been measured either.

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
| **Peak factor** | **10×** on aggregate QPS. But see §6.9 — aggregate peak is not the risk; a *single question's burst* against a per-minute **token** limit is: one question plus one repair is ~8,000 tokens, which is Groq's entire minute | **[A]** for the 10×; **[C]** for the burst, from `06` §2's published TPM |

**The scale number deserves one sentence of defence, and now a warning.** 300 questions/day is low
enough that every concurrency, bandwidth and QPS question answers itself (§7), which is exactly why
this document spends its length on **memory and tokens** instead. A capacity plan that sized request
throughput here would be computing numbers that cannot change a decision.

**The warning: 300 questions/day is a statement of demand, and the free tier supplies about 20.** At
the target prompt size (§6.6) one question costs ~9,700 tokens end to end, so Groq's ~200,000 tokens/day
buys **~20 questions/day — roughly 3 DAU at 6 questions each** **[C]**. Everything downstream of that
number has to be read as *"if the traffic existed"*; what actually exists is a single-user demo with a
published ceiling. This is not a reason to re-size the architecture — the architecture is sized by
memory and by correctness — but it **is** the reason nfr-4b exists, the reason the stuffed context is
trimmed (PRM-7), and the reason the demo needs a visible "busy, try again in a minute" rather than a
502.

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
| **nfr-1** | **accuracy** | **≥85% result-row exact match at ≥70% coverage**, on a frozen **80-question** gold set with gold SQL *and* gold result rows, with the confidently-wrong count published as **the observed count plus its exact 95% upper bound** — *not* as a bare ≤2%, which n=80 cannot certify (04 §T3 option (a): a flawless run bounds it at 4.51%; n=183 is the smallest set on which a flawless run certifies 2%, n=277 to survive one error) | Eval in CI; scored by **result rows**, not SQL string similarity; every rate printed with its Clopper-Pearson interval (EVAL-1) | **Unmeasurable today.** The published 43% rests on a 10-case file no `.py` reads **[M-prior]**. Note also that an observed 85% at n=80 has a 95% interval of [75.3%, 92.0%], which *contains* PROD-10's own 75% stop trigger — so the interval is published with the decision, not after it |
| **nfr-2** | **latency** | Every query shape the corpus teaches completes inside **`sql_timeout_ms=2000`** on 0.1 CPU (10× **[A]**) | Hot-shape timings in CI | **1.13× margin today** — 176.9 ms local ⇒ ≈1,769 ms at 10× **[M]**. Negative at Cricsheet scale |
| **nfr-3** | **memory** | Steady-state RSS **≤330 MB of 512 MB**, including the vector index and its tmpfs dump — which is charged **twice** during `load()` | RSS probe at boot and after first query | Projected **189–310 MB** **[C]** → **20 MB of slack (6%)** against the target in the worst case. See §6.4 |
| **nfr-4** | **calls** | **No more LLM calls per question than today. A design that adds a call must delete one** | Call counter per endpoint in the eval harness (EVAL-9) | Satisfied by construction: 3–5 chat + 2 embed → **2 chat + 1 embed** **[M]**. No longer the *binding* constraint — at 300 q/day × 2 chat = 600 calls against Groq's ~1,000 requests/day, calls have ~40% headroom while tokens are 15× short **[C]** |
| **nfr-4b** | **tokens/minute** | `sql_generation` **≤6,000 tok** so it plus one ~2,000-tok repair stays inside Groq's **~8,000 TPM** on `openai/gpt-oss-120b`; prose runs on the separate ~70K TPM bucket (`llama-3.1-8b-instant`). **A TPM 429 degrades to a friendly retry, never a 502** | CI token-budget assertions: PRM-1 (schema ≤1,200), PRM-7 (stuffed block ≤1,700), PRM-5 (assembled ≤6,000), EVAL-9 (per question ≤~9,700) | **Not met by the current design on paper.** The untrimmed prompt is 9,738–10,938 tok **[C]** — more than one minute's entire allowance for a single call. PRM-7's trim is what brings it inside |
| **nfr-4c** | **embedding quota** | **≤1 `embed_query` per cold question** against the new Gemini project's **~20 requests/day/model**, and retrieval **must answer with the lexical leg alone** when that quota or the endpoint is gone | Embed counter in EVAL-9; the lexical-only degradation path asserted by a test (RET-3/RET-4) | **Structurally short by 15×** at 300 q/day **[C]**. The design's answer is not more quota, it is that the dense leg is best-effort and the lexical leg is the floor — see §6.5 |
| **nfr-5** | **reproducibility** | Identical **row counts and per-table checksums over sorted rows**. File bytes explicitly **not** promised | Manifest diff in CI | Not implemented; there is **no CI at all** **[M]** |
| **nfr-6** | **build memory** | ETL peak RSS **≤50 MB**, and never inside the web process | `resource.getrusage` in the ETL gate | Projected **36 MB** streaming vs **485 MB** materialised **[M-prior]** |
| **nfr-7** | **integrity** | The SQL guard's authorizer allowlist is **not widened**; no retrieval structure lives in the database the generated SQL reads | Authorizer test; FTS5 lives in a separate file behind a separate connection | Holds — and is the reason FTS5 is not added to the main file |
| **NFR-8** | **cold start** | A woken instance must not *also* have to embed: the index dump is **shipped with the image** (not merely written to `/tmp`) and the frontend pings `/health` on page load | Boot-to-first-answer timing with a cold container; a test asserting the embeddings client is never called when a dump is present | ~**1 minute** container wake is accepted **[V]**; the embedding stall on top of it is not — and at ~20 embedding requests/day it is a *quota* failure, not just a slow start (§6.5). **Two gaps, both named:** the build-time credential path is unresolved (RET-5 picks one; `06` LLM-7 is the same change from the other side), and **the `/health` ping is owned by neither plan** (03 §10, D-7) |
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

### 6.5 Embedding calls — the quota that does not fit, and what the design does about it

The provider decision moved embeddings onto a **new Gemini key in a new Cloud project, capped at ~20
requests/day per model per project [V]**. Groq has no embedding endpoint, so there is no second source.
Every number in this subsection was re-derived against 20/day, and the conclusion changed.

| Quantity | Value | Against a ~20/day quota | Mark |
|---|---:|---|---|
| Per-request `embed_query` | **1 round trip per cold `/query`** (today 2; `/h2h` today 4) | 1 question = 5% of the day | **[M]** |
| Embed requests/day at 300 questions | **300** target (600 today) | **15× over quota** | **[C]** |
| Questions/day the dense leg can serve | **~20 distinct cold questions** | this *is* the ceiling | **[C]** |
| 512-entry `embed_query` LRU | removes the round trip for repeats | closes the gap **only for repeats** — a demo's common case, but not a capacity argument | **[A]** |
| Index build: 720 vectors at batch size 100 | **8 HTTP requests**, ~1–2 s wall | **40% of a day's quota per build** | **[C]** from **[M-prior]** (111 docs = 2 requests) |
| When the build runs | at image build **if a credential reaches the build**, otherwise **on every cold start** | `INDEX_CACHE_DIR` is `/tmp` (tmpfs) and the instance sleeps after 15 min, so "once per deploy" is false | **[R]** `render.yaml`, **NFR-8** |
| Cache invalidation | `sha256(embedding class ‖ model id ‖ dims ‖ every doc id/text/metadata)`, **split per corpus** so one glossary line does not re-embed the pairs | a fingerprint miss costs a full rebuild | design |

**Three consequences, and the first one reverses an earlier claim in this document.**

1. **Build cost is *not* a non-issue.** An earlier draft said so. At 8 requests it is 40% of a day's
   embedding quota per build, Render redeploys on every push matching `buildFilter` (04 §T10), and
   because the dump lives in tmpfs on an instance that sleeps every 15 minutes, the rebuild recurs **per
   cold start** rather than per deploy. A handful of wakes exhausts the day. That is why shipping a
   prebuilt dump (RET-5 here, LLM-7 in `06`) is **mandatory**, not an optimisation — and why an
   embeddings 429 inside `build_planners()` currently 500s every analysis endpoint instead of degrading.
2. **The dense leg cannot be on the critical path.** At 300 questions/day against 20 requests/day the
   arithmetic does not close by tuning; it closes by design. DESIGN.md §3 makes the **lexical/FTS5 leg
   the floor and the dense leg best-effort**: on a 429, timeout or outage, retrieval runs the lexical leg
   alone, RRF fuses one leg, and the answer is returned flagged `retrieval=lexical-only`, never failed.
   That is survivable precisely because the *discriminating* tokens here are exact and rare
   (`death overs`, `2016`, `at Chinnaswamy`) — the lexical leg's strength. What is lost is the paraphrase
   recall the dense leg was added for, which is exactly what the hybrid-vs-dense-only ablation measures.
3. **The two routes that would actually close the gap are both out of this area** and neither is
   adopted here: move the dense leg to a provider with a free embedding endpoint (Cloudflare Workers AI
   `bge-m3` is already in the provider research), or pre-embed a fixed bank of canonical queries at build
   time and lexically nearest-match typed questions against it. Recorded so the next person does not
   rediscover them as if they were new.

### 6.6 Tokens per question — the binding resource

**Calls, for completeness. They are no longer what binds.**

| Endpoint | Chat calls today | Embed today | Chat target | Embed target | Mark |
|---|---:|---:|---:|---:|---|
| `/query` | **3–5** | 2 | **2** | **1** | **[M-prior]** → design |
| `/summary` | 4–6 | 2 | 3 | 1 | **[M-prior]** → **[C]** |
| `/what-if` | 4–6 | 2 | 3 | 1 | **[M-prior]** → **[C]** |
| `/h2h` | **5–9** | **4** | **3** | **2** | **[M-prior]** → **[C]** |

At 300 questions/day: **900–1,500 chat + 600 embed calls/day today → 600 chat + 300 embed** **[C]**.
Against Groq's **~1,000 requests/day** that is ~60% utilisation — *not* the limit. Against Gemini's
**~20 embedding requests/day** the 300 embeds are 15× over, which §6.5 answers. The call count still
matters, but as a latency and quota-hygiene number, not as the ceiling.

**Tokens.**

| Prompt | Today | Target | Mark |
|---|---:|---:|---|
| Whole-schema render (14 tables) | — | **981 tok** | **[M]** |
| Today's 5-table selection, for comparison | **983 tok** | — | **[M]** — *the whole schema is cheaper than selecting part of it* |
| `sql_generation` | **4,336 tok** @ k=4 | **≤6,000 tok** (untrimmed it is 8,500–9,700) | **[M]** / design — the trim is PRM-7 |
| …marginal cost per extra few-shot example | ~**+770 tok** | — | **[M-prior]** |
| …entire corpus stuffed instead of retrieved | 23,473 tok (55 docs) → **~81,000 tok** (180 docs) | — | **[M-prior]** / design |
| `result_formatting` @ 500 rows | **10,778 tok** | — | **[M-prior]** |
| `result_formatting` @ `prompt_max_rows=50` | — | **~1,238 tok** (178 fixed + 1,060 rows) | **[C]** |
| **Input tokens per `/query`, untrimmed** | ~5,574 **plus a table-selection call** | **9,738–10,938** | **[C]** |
| **Input tokens per `/query`, trimmed to budget** | — | **~5,800–6,000** | **[C]** — PRM-5's CI ceiling |
| Output tokens per `/query` | ~550 | ~550 | **[A]** |
| **Total tokens per question, end to end** | — | **~9,700** (≤6,000 SQL + ≤2,000 repair + ~1,100 prose + ~550 completion) | **[C]** |
| **Questions/day inside ~200K tokens** | — | **~20** | **[C]** |
| **Questions/minute inside ~8K tokens** | — | **<1** — one question with a repair *is* the minute | **[C]** |
| **Tokens/day** at the *assumed* 300 questions | — | **~2.9 M, i.e. 14.5× the daily cap** | **[C]** |

**The trade this design was making has been inverted by the provider decision, and the document now
says so.** An earlier draft read: *"the design doubles input tokens while halving calls … tokens are
not metered against anything that binds here, calls are."* That is false since 2026-12-18. Tokens are
metered twice — **per minute and per day** — and calls have headroom. Three things follow:

1. **The prompt must shrink, and the shrink is a retreat from "stuff everything".** Schema (981) + k=4
   pairs (3,088) + system/entity/question (~250) is already ~4,320 of the ~6,000 available, which leaves
   **~1,700 tok for glossary + table docs + coverage against the ~5,340 those three files hold**
   (~2,400 + ~1,540 + ~1,400 — the trim is PRM-7). Every added token is still schema truth, a metric
   denominator or a coverage caveat; the change is that so is every token that has to be removed to make
   room for it.
2. **Prose moves to the second model.** `result_formatting` runs on `llama-3.1-8b-instant`, whose ~70K
   TPM is a **separate bucket**, so formatting never competes with SQL generation. Quality is given up
   on prose, which is the cheapest place to give it up.
3. **`RAG_K` and `PROMPT_MAX_ROWS` are capacity settings now, not quality knobs.** At ~770 tok per extra
   exemplar, raising `RAG_K` from 4 to 6 costs ~1,540 tok — a quarter of `sql_generation`'s whole
   allowance, which takes the day from ~20 questions to ~17 **[C]** and pushes the prompt back over the
   per-minute window once a repair is counted.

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
| Groq chat round trips, 2 × (SQL + prose; repair makes it 3) | — | seconds | `llm_timeout_s=30.0`, `request_budget_s=55.0` **[R]**. A TPM 429 adds a *user-visible* wait of up to a minute, which is a product state ("busy — try again in a minute"), not a latency line |
| Container cold wake | — | **~60 s** **[V]** | Mitigated by a `/health` ping on page load |

**Read that table for its ratios, not its decimals.** The architecture-deciding fact is that the
rollup path and the view path differ by **133×**, which moves a 1.71× margin to a 227× one. The
second fact is that the LLM round trips dominate the wall clock by two orders of magnitude over the
SQL — so **SQL latency is a watchdog-compliance question, not a user-experience question**.

### 6.8 Free-tier limits

**Render free (backend) [V].** 512 MB / 0.1 CPU, sleeps after 15 min idle, ~1 min wake.

| Limit | Allowance | Projected use | Utilisation |
|---|---:|---:|---|
| Memory | 512 MB | **189–310 MB** | **37–61%** **[C]** — the binding *Render* limit, and the only one that can stop the service booting. Across the whole stack it is **no longer the first limit reached**: the chat token budget is (§6.9) |
| CPU | 0.1 share | assumed 10× penalty | **[?]** never measured on Render |
| Bandwidth | 5 GB/mo | 300 q/day × 5 KB × 30 = **45 MB** | **0.9%** **[C]** |
| Instance hours | 750/mo/workspace | 730 h if always-on; ~300 h at 10 h/day awake | **40%** **[C]** — and **one service only** |
| Build minutes | 500/mo | minutes per build | tens of builds/mo **[C]** |

**LLM free tiers, as decided on 2026-12-18 [V, vendor docs — none of it measured].** The earlier
sensitivity table over *"if Gemini's chat RPD is 50 / 100 / 250 / 1,000 / 1,500"* is **deleted, not
updated**: Gemini is no longer the chat provider, so the table was sensitivity analysis over a quantity
that no longer appears in the design.

| Role | Provider / model | Published free limit | What it buys here |
|---|---|---|---|
| text-to-SQL, repair | **Groq** `openai/gpt-oss-120b` | **~8K tokens/min · ~200K tokens/day** · ~30 RPM · ~1,000 req/day | **~20 questions/day; <1 question/minute** **[C]** |
| prose / what-if | **Groq** `llama-3.1-8b-instant` | **~70K tokens/min**, separate bucket · **~250 req/day** | formatting never competes with SQL generation. Its ~250 requests/day comfortably covers the ~20 questions the SQL stage can feed, so the request cap is **not** binding — but it would be at the assumed 300 q/day, which is worth knowing before anyone treats the 8B model as spare capacity |
| embeddings | **Gemini** `gemini-embedding-001` (new key, new project) | **~20 requests/day/model/project** | ~20 cold questions/day on the dense leg; §6.5 |
| fallback chat on 429 | **Gemini** `gemini-3.5-flash` | ~20 requests/day | a safety net for ~20 answers, **not capacity** |

**The sharper form of the risk is per-minute, and it is now about tokens rather than calls** **[C]**:

| Burst, one question | Tokens | % of Groq's ~8K-token minute |
|---|---:|---:|
| `sql_generation` at the untrimmed 9,738–10,938 | 9,738–10,938 | **122–137% — cannot be served at all** |
| `sql_generation` trimmed to budget | ~6,000 | 75% |
| …plus one repair attempt | ~8,000 | **100% — the whole minute** |
| …plus prose (separate 70K bucket) | ~1,100 | 1.6% of *that* bucket |

So a single question with one repair consumes **an entire minute's token allowance**, and
`MAX_CONCURRENT_PIPELINES=2` in `render.yaml` **[R]** permits a second question to start inside that
minute — which will 429. DB-4 lowers it to 1 or replaces it with a token-aware gate. That is the
concrete content of **nfr-4b**: it is not an aesthetic rule, it is the difference between a demo that
answers and one that 429s on its second click, and the mitigation is a friendly *"busy — try again in
a minute"*, never a 502.

**None of these six numbers has been measured.** They are vendor-doc figures carried from
`docs/research/free-llm-providers-2026-12.md`; `06`'s **LLM-6** replaces them with real ones on the first
deploy, and EVAL-9 records tokens per question from the first key-gated run. The former unknown #1 —
*"read Gemini's RPM/RPD by hand"* — is **closed by decision**: that number no longer governs anything,
and the measurement that replaces it is Groq's real TPM (§8).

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
| **Groq tokens/day** (~200K ÷ ~9,700 per question) | **~20 questions/day ⇒ ~3 DAU** | **1 — binding, by an order of magnitude** |
| **Groq tokens/minute** (~8K) | **<1 question/minute** — a burst limit, not a DAU limit, and the one a visitor actually hits | **2 — binding on every second click** |
| **Gemini embedding requests/day** (~20) | **~20 cold questions/day** on the dense leg ⇒ ~3 DAU | **3 — binding, but *degradable*:** the lexical floor answers without it (nfr-4c) |
| Groq requests/day (~1,000) | ~500 questions/day ⇒ ~83 DAU | 4 — ~40% headroom at the assumed load; **not** the limit |
| **Vercel Hobby provisioned memory** @ 2 GB × 55 s | **~65 DAU** | 5 — the first *non-LLM* limit |
| …@ 2 GB × 30 s | ~120 DAU | |
| …@ 2 GB × 10 s | ~360 DAU | |
| Render memory | **not a function of DAU** — fixed cost, verified once at boot | — |
| Render instance hours (750/mo) | 25 h/day of awake time for one service | not reachable |
| Render bandwidth (5 GB/mo) | 1,000,000 answers/mo at 5 KB | not reachable |
| SQLite throughput (~1,000 QPS) | **28,800× headroom** at 0.035 peak QPS | not reachable |

**The ordering is the point, and it changed on 2026-12-18.** The top three limits are now all
**token- or quota-shaped**, they bind at **~3 DAU** rather than ~21, and the gap between the top limit
(~20 questions/day) and the next non-LLM one (~65 DAU ≈ 390 questions/day) is a factor of **20**. Three
consequences for where the engineering goes:

- Spend it on **prompt size** (nfr-4b: PRM-7's trim, PRM-5's ceiling, `RAG_K`, `PROMPT_MAX_ROWS`), which
  is the only lever that moves the binding limit at all.
- Spend it on **graceful degradation** — a TPM 429 rendered as "busy, try again in a minute", an
  embedding 429 that falls back to the lexical leg instead of 500-ing the endpoint (nfr-4c, `06` LLM-3).
  On a free tier, *hitting* the limit is the normal case, not the exception.
- Spend none of it on throughput, and none on call count for its own sake. Also: **publish the ceiling.**
  A demo that says "about 20 questions a day on free tiers" is credible; one that 429s silently at
  question 21 is not.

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
| 1 | ~~Gemini free-tier RPM/RPD~~ — **closed by decision, 2026-12-18.** Gemini is embeddings + fallback at ~20 requests/day/model/project; it is no longer the chat budget, so its RPD no longer governs anything | Nothing further. It was never measured and no longer needs to be | **Closed.** Recorded here rather than deleted, because four documents were written against the answer it was waiting for |
| 1b | **Groq's real TPM and the real tokens per question** **[?]** — ~8K/min, ~200K/day and ~1,000 req/day are all vendor-doc figures | *Everything about nfr-4b.* Materially above ~8K TPM and PRM-7's trim relaxes; materially below and the stuffed block shrinks again, `RAG_K` drops, and the published questions/day ceiling falls | **One deploy.** `06` LLM-6 measures it; EVAL-9 records tokens per question from the first key-gated run. **Now the cheapest high-value measurement in the plan** |
| 2 | **The 0.1 CPU penalty** **[A]** — assumed 10×, never measured on Render | If it is ~3×, Candidate A's latency objection mostly dissolves and the compatibility path becomes attractive again | One deploy, one timing endpoint, one afternoon |
| 3 | **Steady-state RSS on Render** **[C] not [M]** — projected 189–310 MB against nfr-3's 330 MB | 20 MB of slack is thin; if the framework lands at the top of its 150–250 MB range *and* the tmpfs dump is charged twice, nfr-3 fails and the host moves to Cloud Run | One deploy with an RSS probe at boot and after the first query |
| 4 | **Vercel per-request wall time** **[A]** — 10 / 30 / 55 s drives 14% / 42% / 76% of the GB-hr allowance | Whether the frontend tier is comfortable or 76% consumed; also whether function memory should be lowered from 2 GB | One deploy; Vercel reports it |
| 5 | **Cost per authored NL→SQL pair** **[?]** | If one verified pair takes >2 hours, 180 pairs is a quarter, not a phase, and the corpus should be staged at 40 pairs first | Author five pairs and time them |
| 6 | **`player_meta` licence** **[?]** — blocks **fr-7** and nothing else | Whether handedness/bowling type reach the remaining 503 players at all | A user decision, not an engineering task |

**One honesty note on the DAU figure, and it is sharper than it was.** 50 DAU × 6 questions is **[A]**
and nothing measures it. It is also, now, **about 16× more traffic than the free tier can serve**:
§6.9 puts the ceiling at ~20 questions/day, i.e. ~3 DAU. The architecture is therefore sized for a load
it will not see, which is the safe direction for every *non-LLM* limit (all of which keep 10²–10⁴×
headroom) and the unsafe direction for exactly one thing: **what a visitor experiences at question 21.**
That is a product decision, not a capacity one — publish the ceiling, queue or refuse politely, and keep
the Gemini fallback for the handful of answers it can cover.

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
| nfr-1 | ≥85% at ≥70% coverage at n=80; confidently-wrong reported as an observed count + its 95% upper bound (4.51% on a flawless run) | Eval in CI, **no-regression** not absolute; intervals printed by EVAL-1 | No |
| nfr-2 | 0.88 ms rollup → ~9 ms at 10×, **227× margin** **[C]** | Hot-shape timing assertion | No |
| nfr-3 | 189–310 MB of 512, **20 MB slack** **[C]** | RSS probe at boot | No |
| nfr-4 | 2 chat + 1 embed, against ~1,000 Groq requests/day (~40% headroom) **[C]** | Call counter per endpoint (EVAL-9) | No |
| nfr-4b | ≤6,000 tok assembled, ~8,000 with a repair = one whole Groq minute; ~9,700/question ⇒ ~20 questions/day **[C]** | PRM-1 / PRM-7 / PRM-5 CI token budgets + EVAL-9's per-question assertion | No |
| nfr-4c | 1 embed per cold question against ~20/day; 8 requests per index build = 40% of a day **[C]** | Embed counter + the lexical-only degradation test | No |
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

**Non-functional:** ≥85% at ≥70% coverage, with the confidently-wrong count published as an observed
count plus its exact 95% upper bound (n=80 cannot certify 2%) · every taught query shape inside
2,000 ms on 0.1 CPU · ≤330 MB RSS of 512 · no more LLM calls than today · **≤6,000 tok per
`sql_generation` prompt so one question plus a repair fits Groq's ~8K-token minute** · **≤1 embedding
request per cold question against ~20/day, degrading to the lexical leg rather than failing** ·
checksum reproducibility · ≤50 MB ETL RSS · an unwidened SQL guard · no embedding at wake · $0 and no
card · pipeline-fidelity wording only.

**Out of scope:** live data · all scraping (prohibited, gated, or simply pointless against a 6.86 MB
zip) · writes · managed vector infrastructure and rerankers · generated narratives as stored
documents · accounts and billing · every form of horizontal scale.

**Treat all three as a hypothesis.** The three inputs that would force a re-scope are named in §8:
**Groq's measured TPM and the real tokens per question** (changes nfr-4b, the prompt budget and the
published questions/day ceiling — unknown 1b, which replaced the now-closed Gemini RPD question), the
real CPU penalty (changes nfr-2 and could reopen the rejected candidate), and the cost of authoring one
NL→SQL pair (changes the whole schedule).
