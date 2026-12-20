---
date: 2026-12-18
commit: f977f470aae318a513ae510196d5bfda823429ca
mode: repo
status: draft
slug: data-and-rag
---

# WicketWise data and RAG: 2008–2026 ball-by-ball facts with a typed semantic layer

Recommended design. Planning artifact only — nothing here is implemented, and this run modified no
tracked file. Interactive report: `design.json` beside this file renders via the `system-design`
skill. Diagram: [`architecture.html`](architecture.html).

Numbers marked **[M]** were measured in this run by throwaway spikes under
`/tmp/wicketwise-spike/lead-architect/`. Numbers marked **[M-prior]** come from earlier research and
candidate spikes and were re-verified here where they were load-bearing. Timings are Apple M4 Pro;
Render free is a 0.1 CPU share, so **treat every timing as a ratio and assume a 10× penalty** — that
assumption is itself an open unknown.

---

## Context

WicketWise answers natural-language questions about the IPL by generating SQL against SQLite. The
shipped database is a 2010-era Kaggle export: **577 matches ending 2016-05-29** — 46.4% of the matches
and 46.2% of the deliveries Cricsheet now publishes, **0% of the last ten seasons**, and it does not
know Gujarat Titans or Lucknow Super Giants exist.

The initiative is to integrate the latest, most accurate ball-by-ball data (2008–2026) and make the
retrieval pipeline genuinely good. The audit says those are two different problems, and the second one
is the harder one.

**The finding that shaped this design.** The few-shot SQL the model copies gets cricket wrong.
Executed against the *shipped* database, so the error is attributable to the corpus alone and not to
any change of data source **[M]**:

| Bowler | Corpus economy | Correct | Corpus average | Correct |
|---|---:|---:|---:|---:|
| Zaheer Khan | 7.04 | **7.56** (+7.4%) | 22.27 | **26.84** (+20.5%) |
| Lasith Malinga | 6.00 | **6.67** (+11.2%) | 15.14 | **17.80** (+17.6%) |
| Harbhajan Singh | 6.63 | **7.00** (+5.6%) | 23.67 | **26.21** (+10.7%) |

The error is systematic and *compounding*: the denominator counts wides and no-balls as balls bowled
while the numerator omits the extras the bowler is charged for, so both push economy the same way. It
also credits run-outs to the bowler (Zaheer: 107 wickets claimed, 92 bowler-credited). Seven of 58
examples carry that body, and 27 of 58 are four templates with a name substituted **[M]**, so with
`rag_k=4` this is the group retrieval keeps returning.

So the question is not "which ETL" but **where cricket semantics live** — in prompt text the model may
ignore, or in columns it cannot misapply.

### Vocabulary this design is strict about

- **delivery** — one ball bowled, including re-bowls. 295,732 of them.
- **legal ball** — not a wide and not a no-ball. The **over** denominator.
- **ball faced** — not a wide. The **strike-rate** denominator. *Not the same thing as a legal ball.*
- **runs conceded by the bowler** — bat runs + wides + no-balls + penalty. **Not** byes or leg-byes.
- **bowler wicket** — excludes run out, retired hurt, retired out, obstructing the field.
- **phase** — powerplay (1–6), middle (7–15), death (16–20).
- **season label** — Cricsheet's string. Three are split-year (`2007/08`, `2009/10`, `2020/21`); there
  is no plain `2008` or `2010`.

Conflating any pair of those is the bug class this design exists to eliminate.

---

## The user's questions, answered

### 1. Multiple per-match CSVs, or the one combined CSV?

**Both, for different tables** — and the split is settled by measurement, not taste.

For **deliveries** the two packagings are content-identical **[M-prior]**: 295,732 rows each, the same
1,243 match ids, zero per-match row-count deltas, identical row *order*, one header variant, and the
same SHA-256 over sorted rows (`35eccfc3…`). The 351,486-byte difference is *exactly* 1,242 repeated
283-byte header lines. So deliveries come from **one streaming pass over `all_matches.csv`** — fewer
syscalls, lower memory, and the 1,243 per-match *ball* files are used for nothing at all.

But `all_matches.csv` carries **no match metadata whatsoever**, and there is no consolidated
equivalent. Toss, city, officials, result method and D/L, eliminator, player-of-match, target,
super-over markers, 27,909 squad rows, and **the archive's only stable identifiers** (964 people, 36
venues) exist *solely* in the 1,243 `_info.csv` files. A plan that reads only the combined file loses
the name→id registry and is forced back onto fragile string matching; a plan that reads only per-match
files does 2,486 file opens for data it could have streamed once.

There is a sting in the tail that only shows up when you read both. **The two files disagree on date
format [M]**: `all_matches.csv` `start_date` is ISO-8601 in 295,732 of 295,732 rows, while
`info,date` is slash-separated in 1,245 of 1,245 rows with *zero* ISO. Because `/` (0x2F) sorts above
`-` (0x2D), a lexical filter of `date <= '2016-05-29'` against the info-file form returns **517
matches instead of 577** — silently dropping *the entire 2016 season*, all 60 matches. And the match
dimension can only be built from the info files. That is why ISO-8601 normalisation is a blocking
gate, not hygiene.

### 2. How exactly does the database get built?

Six stages, one committed script (`python_backend/etl/build_db.py`), which the web process **never**
imports.

| Stage | What happens | Contract |
|---|---|---|
| **extract** | Default: verify the **committed snapshot** at `data/raw/cricsheet/<date>/` against its `SHA256SUMS` and expand into the gitignored `data/work/cricsheet/extract`. Refresh path only: conditional `GET`, which *produces* a new dated snapshot directory | Offline and deterministic by default; a 304 ends a refresh run in one request |
| **stage** | One `csv.reader` **generator** per source; nothing materialised | 36 MB peak RSS vs **485 MB** materialised **[M-prior]**, which does not fit the box at all |
| **transform** | Pure functions: season label → `season_year`, over/ball split, `phase`, the derived semantic flags, ISO dates | Deterministic; no timestamps, no `AUTOINCREMENT` |
| **load** | `executemany` into a **new** file | 295,732 rows in 1.2 s **[M-prior]** |
| **validate** | The four-axis gate below, fail-closed | Non-zero exit **deletes the candidate file**; the previous artifact stays published |
| **publish** | `os.replace()` (atomic within a filesystem), then `gzip -9` | 39.53 MB → 8.91 MB **[M-prior]** |

**The raw input is committed, not fetched.** `data/raw/cricsheet/2026-12-17/` already holds
`ipl_csv2.zip` (6,856,404 B) + `people.csv` (1,208,905 B) + `LICENSE.txt` + `SHA256SUMS` — **7.7 MB**
— with the verify-and-extract procedure in `docs/HANDOFF.md` §5. The ETL consumes *that*, so a build
needs no network at all and two builds six months apart read identical bytes. A refresh is the only
step that touches cricsheet.org, and it lands a **new dated directory** beside the old one rather than
overwriting it. ODC-By **§4.2** therefore applies to the committed raw zip as well as to the derived
artifact, which the `LICENSE.txt` in that directory already satisfies.

**Idempotency is a checksum contract, not a byte contract.** Same inputs ⇒ same *content*: the manifest
records **row counts plus a per-table checksum over sorted rows**, and CI asserts on those. File bytes
are explicitly **not** promised, because SQLite page layout varies by library version and a file-hash
gate would fail for a reason that has nothing to do with the data.

**Validation — four axes, all blocking.**

- *Completeness* — 295,732 deliveries, 1,243 matches, 2,514 innings, 401,738 total runs.
- *Uniqueness* — primary keys; no orphan ball-level rows; **no two legacy names mapping to one
  player** (see §Identity — this is the check that catches silent false attribution).
- *Validity* — **dates are ISO-8601**; all **41 info-file venue strings** map to one of 36 registry ids
  (mechanical — measured 0 registry-absent **[M]**); all **19 team strings** map to one of **15**
  franchises; every striker, non-striker and bowler appears in that match's squad (measured 0
  violations **[M-prior]**); and **no `player_alias` row names someone who appears only as an
  umpire, TV umpire, reserve umpire or match referee** (see §Identity — the registry is not a player
  registry).
- *Consistency* — rollup totals equal fact totals; and the **2008–2016 cross-check against the legacy
  database** (577 matches, 6,727 wicket rows, 7,469 extras rows, deliveries within +8, runs within
  +53).

**Refresh.** `HEAD` with `If-Modified-Since` per artifact against the stored `Last-Modified`. The zip
and `people.csv` version **independently** — measured six weeks apart (2026-11-03 vs 2026-12-16) — so
each carries its own provenance row. There is **no published SLA**, so change is detected by hash,
never by calendar. On change, re-ingest whole: the load is 1.2 s, so per-`match_id` incremental merge
logic is unjustified; a revised upstream match is a delete-and-reinsert inside one transaction.

### 3. What are the documents and chunks, and how does RAG over them actually work?

**Exactly one document type is in the vector index**: a natural-language question paired with the SQL
that answers it. 120–180 of them.

The governing chunking rule for this domain is **a chunk is the unit you want injected whole**. Every
candidate document here is already an atomic record, so recursive character splitting — the default
RAG reflex — is the wrong tool and actively harmful: *half a CTE teaches a syntax error*. One pair is
one chunk, never split, **with no overlap anywhere**. Overlap exists to rescue prose split
mid-argument; none of these documents has a mid-argument.

**What is embedded** is the *question only* (~23 tokens), plus 2–3 hand-written paraphrases indexed as
extra vectors pointing at the same `doc_id`. The SQL (up to 3,044 chars), the table list and the
intent tags travel in metadata and are rendered into the prompt *after* retrieval. That asymmetry is
the single highest-leverage retrieval decision already made in this codebase and it must be kept: when
`page_content` was `question + SQL`, ~97% of every embedded string was near-identical CTE boilerplate
and cosine similarity ranked by **SQL shape** rather than by what was asked.

**Retrieval is hybrid.** A dense leg (`gemini-embedding-001` @ 768 dims) fused by **reciprocal rank
fusion at `doc_id` level** with a lexical leg, then a metadata pre-filter from the entity ids the
resolver already produced, `k=4`. Dense alone is weak here for a measurable reason: the question corpus
has a tiny, highly-overlapping vocabulary ("most runs", "best economy"), while the *discriminating*
tokens are exact and rare — `death overs`, `super over`, `2016`, `at Chinnaswamy`, `vs`. Embeddings
blur precisely the tokens that decide which worked example is right.

**The dense leg is best-effort; the lexical leg is the floor.** This is forced, not chosen. The
embedding provider is a Gemini free key whose quota is **~20 requests per day, per model, per Cloud
project** (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`). The hot path costs **one
`embed_query` round trip per cold question**, so the dense leg supports roughly **20 distinct
questions/day** against the capacity table's 50 DAU × 6 q/day = **300 q/day** — a 15× shortfall that
the 512-entry `embed_query` LRU only closes for *repeats*. The build-time index embedding is not the
problem (a handful of calls per deploy, cached behind the content fingerprint); the per-request query
embedding is.

So the degradation rule is part of the design, not an afterthought: **on an embedding 429, timeout or
outage, retrieval runs the lexical leg alone and RRF fuses one leg — the question is answered, flagged
`retrieval=lexical-only` for the recall metric, never failed.** This is survivable precisely because
§3's argument says the *discriminating* tokens here are exact and rare, which is the lexical leg's
strength; what is lost is the paraphrase recall the dense leg was added for. Two ways to actually close
the gap, neither adopted here because both reach outside this area: move the dense leg to a provider
with a free embedding endpoint (Cloudflare Workers AI `bge-m3` is already in the provider research), or
pre-embed a fixed bank of canonical queries at build time and nearest-match typed questions against it
lexically. **The hybrid-vs-dense-only ablation in §Evaluation is now doing double duty** — it also
measures what the fallback costs.

**Everything else that looks like a document is stuffed, not retrieved:**

| Document type | Count | Treatment | Why |
|---|---:|---|---|
| NL→SQL pairs | 120–180 | **Indexed** (hybrid, k=4) | The only place user phrasing genuinely diverges from every indexed token |
| Whole schema | 17 tables (§Schema enumerates them) | **Stuffed** | ~981 tok **[M]**, measured over a 14-table rendering — a **lower bound**, see §Schema |
| Glossary (metric + formula + SQL fragment) | ~30 | **Stuffed** | ~2,400 tok; retrieving it would spend an embed round trip to save tokens we already have |
| Table/column docs | 14 | **Stuffed** | ~1,540 tok; column semantics `PRAGMA` cannot express |
| Coverage notes | ~10 | **Stuffed** | ~1,400 tok; the honesty layer |
| Player / franchise / venue aliases | 812 / 15 / 36 | **SQL dimensions + lexical resolver** | 40/40 top-1 over the 812-name squad universe at zero embedding calls **[M-prior]**; fails *legibly* |
| Match / player-season narratives | 1,243 / 3,343 | **Out of scope** | A second product; see §4 |
| Deliveries | 295,732 | **Never** | See §4 |

**Prompt assembly** for `sql_generation`: system role + whole schema (981) + glossary (~2,400) + table
docs (~1,540) + coverage (~1,400) + k=4 pairs (3,088) + resolved entity hint + question ≈ **9,700
tokens**, falling to ~8,500 once new pairs are the expected ~40% shorter. Against 4,336 today — and
against **81,000** if the pair corpus were stuffed whole, which is why retrieval stays. Every added
token is schema truth, a metric denominator or a coverage caveat, which beats a 5th and 6th exemplar
at ~770 tok each.

#### The token budget, and why it now binds

The provider decision accepted on 2026-12-18 (`docs/planning/06-llm-provider.md`) **inverts the
constraint this design was first sized against.** Groq is primary for chat, and Groq's free limit on
`openai/gpt-oss-120b` is **~8,000 tokens per minute** against ~1,000 requests per day. *Tokens per
minute, not requests, is now the resource that runs out* — so an unbudgeted 9,700-token prompt spends
more than a whole minute's allowance on a single call.

| Call | Provider / model | Budget bucket | Tokens |
|---|---|---|---:|
| `sql_generation` | **Groq** `openai/gpt-oss-120b` | ~8K TPM | 9,700 → **target ≤6,000** |
| SQL repair (0–1 per question) | **Groq** `openai/gpt-oss-120b` | same bucket | ~2,000 |
| `result_formatting` / prose | **Groq** `llama-3.1-8b-instant` | **separate ~70K TPM bucket** | ~1,100 |
| `embed_query` | **Gemini** `gemini-embedding-001` (new key, new project) | ~20 requests/**day** | n/a |
| Fallback chat on 429/outage | **Gemini** `gemini-3.5-flash` | ~20 requests/day | — |

Three consequences, all of which this design adopts:

1. **Prose moves off the 120B model.** `result_formatting` goes to `llama-3.1-8b-instant`, whose 70K
   TPM is a different bucket, so formatting never competes with SQL generation. This costs quality
   only on prose, which is the one stage where quality is cheapest to give up.
2. **The stuffed block must be trimmed to fit, which is a real retreat from "stuff everything".**
   Keeping `sql_generation` plus one repair attempt inside 8,000 tok caps generation at ~6,000, and
   schema (981) + k=4 pairs (3,088) + system/entity/question (~250) is already ~4,320. That leaves
   **~1,700 tok for glossary + table docs + coverage, against the ~5,340 tok §3 asks for.** The
   glossary trims to the metrics the corpus actually uses, table docs to the fact table and the
   rollups, coverage to the window plus the handedness caveat — with the exact trim an implementation
   task gated by the CI token assertion below.
3. **Even trimmed, one question with a repair sits at roughly one minute's whole budget.** Two
   questions inside the same minute will 429, and `MAX_CONCURRENT_PIPELINES=2` in `render.yaml` permits
   exactly that. At the capacity table's 0.035 peak QPS (≈2 questions/minute) this is a *real,
   user-visible* ceiling on a free tier, not a rounding error. It is **accepted and surfaced**: a TPM
   429 renders as "busy — try again in a minute", never a 502, and the Gemini fallback at ~20
   requests/day is a safety net rather than capacity.

Note what this does *not* change: deleting table selection is still right. That stage saved ~1,038
tokens and cost a chat call plus an embed call, so keeping it would leave generation at ~8,660 — still
over budget — while spending from the request and embedding budgets too. The remedy is trimming
stuffed context and splitting models, not restoring the stage (ADR-0006).

### 4. Why do ball-by-ball facts belong in SQL rather than a vector store?

Five reasons, four of them numeric.

1. **Arithmetic, not recall.** "Economy in the death overs since 2020" needs *every* matching
   delivery; top-k returns the most *similar* ones. **There is no k for which nearest-neighbour search
   equals `GROUP BY`.** An approximately-retrieved average is not an approximately correct answer — it
   is a wrong number stated confidently, which is exactly what the ≤2%-confidently-wrong gate exists
   to catch.
2. **Memory.** 295,732 × 768 × 4 B = **908 MB** of float32 — 1.8× the entire 512 MB instance — and
   ~8 GB in `InMemoryVectorStore`'s Python-float form at the measured 28 KB/doc. The same facts are
   39.53 MB of `mmap`'d SQLite.
3. **Latency.** At the measured 11 µs/document, brute-force cosine over 295,732 documents is 3.25 s
   locally and **~32.5 s** at a 10× penalty, against **0.88 ms** for the indexed aggregate **[M]**.
4. **Exactness is the product.** "How many sixes did Kohli hit in 2016" has one correct value that SQL
   can cite, re-derive and diff in an eval. A vector store returns a ranked list of plausible
   neighbours.
5. **Freshness.** New rows re-ingest in 1.2 s; a vector index must be re-embedded, with a window in
   which the two disagree. A search index is a *derived, eventually-consistent copy*, never the system
   of record.

**The counter-case, taken seriously.** Genuinely fuzzy questions — "find matches like the 2019 final",
"which innings felt like a collapse" — *would* benefit from vectors. But over **narrative documents**,
not deliveries, and that is a second product rather than a better implementation of this one. Measured
cost of that corpus at 7,510 vectors: **205 MB resident** and **826 ms/query** at a 10× penalty **[M]**
— 41% of the request budget consumed before the model is called. Revisit after the accuracy gate
passes.

And note the symmetry that makes this more than a storage preference: **the measured failure in this
codebase is not a retrieval miss, it is a retrieved example whose SQL computes the wrong number.**
Moving facts *into* the retriever would not have prevented a single observed error; moving semantics
into the schema prevents all of them.

> Retrieval teaches the **query**. SQL computes the **answer**.

---

## Architecture

**Diagram: [`architecture.html`](architecture.html)** — self-contained dark-theme HTML + SVG, 16
components, renders offline, with PNG/PDF export. For the full canvas with clickable flows and the
component inspector, render `design.json` and open the `#b` tab.

The request path is a chain, not a star:

```
browser → server actions → FastAPI → planner → lexical resolver → hybrid retrieval → text-to-SQL
                                                      ↓                 ↑              ↓
                                            dense + lexical index   schema (981 tok)  SQL guard
                                                                                        ↓
                        formatter ← rollups / fact table ← ────────────────────────── (4 layers)
```

Build-time is a separate band that never runs on Render: `cricsheet.org → ETL → validate → artifact →
(Docker build) → database`.

**What changes against Architecture 0:**

- **Added** — ETL package, lexical entity resolver, lexical retrieval leg, materialised rollups,
  committed artifact, CI gates.
- **Deleted** — `agents/dataset_selection.py` and `data/table_selection_examples.json` (56 documents,
  half the index).
- **Modified** — the database, the corpus, `text_to_sql.py`, `result_formatting.py`,
  `schema_context.py`, `index_store.py`, `planner.py` (it imports `DatasetSelectionAgent`), plus
  `tests/test_prompts.py`, `tests/test_retrieval.py` and `tests/test_api.py:208`, which currently
  *pins* the wrong coverage string.
- **Unchanged and deliberately so** — `db.py`'s four-layer guard (no authorizer widening anywhere in
  this design), `llm.py`, `errors.py`, `deps.py`, every endpoint and Pydantic schema, and the
  frontend's server-action/Zod boundary.

---

## Requirements

### Functional

| id | Requirement | Priority |
|---|---|---|
| fr-1 | Answer aggregate questions over every delivery 2008-04-18 → 2026-05-31 (1,243 matches, 295,732 deliveries) | core |
| fr-2 | Compute metrics with the **correct denominators** — strike rate over balls faced, economy over legal balls and bowler-charged runs, wickets excluding run-outs | core |
| fr-3 | Resolve the names users actually type, and ask a disambiguation question rather than guessing | core |
| fr-4 | State explicitly when an attribute is **not held**, instead of reporting it as zero or dropping the row | core |
| fr-5 | Answer across seasons, phases, venues, franchise renames, super overs and D/L results | core |
| fr-6 | Refresh from upstream without re-authoring anything, detecting change by `Last-Modified` and SHA-256 | core |
| fr-7 | Answer matchup questions needing handedness or bowling type ("Kohli vs left-arm pace, overs 16–20") | stretch |
| fr-8 | Answer recall-shaped narrative questions | stretch |

### Non-functional

| id | Axis | Target |
|---|---|---|
| nfr-1 | accuracy | **≥85% result-row exact match at ≥70% coverage, ≤2% confidently wrong**, on a frozen 80-question gold set with gold SQL *and* gold result rows |
| nfr-2 | latency | Every query shape the corpus teaches completes within `sql_timeout_ms=2000` on 0.1 CPU (assumed 10× penalty) |
| nfr-3 | memory | Steady-state RSS ≤330 MB of 512 MB, including the vector index and its tmpfs dump — which is charged *twice* while loading |
| nfr-4 | calls | No more LLM calls per question than today. **A design that adds a call must delete one** |
| nfr-4b | **tokens/minute** | `sql_generation` + one repair attempt stay within Groq's **~8,000 TPM** on `openai/gpt-oss-120b`; prose stages run on the separate ~70K TPM bucket. **A TPM 429 degrades to a friendly retry, never a 502** |
| nfr-4c | **embedding quota** | ≤1 `embed_query` per cold question against the Gemini free key's **~20 requests/day/model/project**, and retrieval **must answer with the lexical leg alone** when that quota or the endpoint is gone |
| nfr-5 | reproducibility | Identical row counts and per-table checksums over sorted rows. File bytes explicitly **not** promised |
| nfr-6 | build memory | ETL peak RSS ≤50 MB, and never inside the web process |
| nfr-7 | integrity | The SQL guard's authorizer allowlist is **not widened**. No retrieval structure lives in the database the generated SQL reads |

**Top three characteristics** (assumed, not user-stated): **reliability, performance, evolvability.**
Reliability leads because the stated goal is accuracy and the recorded gate makes a confidently wrong
number *the* defining failure. Performance is second because 0.1 CPU and a 2,000 ms watchdog decide
whether a correct query ever returns. Evolvability is third because the corpus is bound to the schema,
so changing it later costs the corpus twice.

### Out of scope

Live or in-play data · scraping ESPNcricinfo, iplt20.com, or recursive crawling of anything · Kaggle
· writes of any kind · managed vector DBs, ANN, cross-encoders, HyDE, multi-query · LLM-generated
narratives · captain/keeper flags, Man of the Series, Orange and Purple Cap as *source* facts.

### Accepted conflicts

1. **Compatibility vs accuracy.** The compatibility path's gate ("rebuilt must equal legacy") and
   nfr-1 point in opposite directions: ts-010's 7.04 economy is legacy-identical and 7.4% wrong.
   **Resolution: accuracy wins.** The parity harness survives as a *regression detector*, not an
   acceptance gate — every delta needs a written cause, and *"deliberate semantic correction"* is an
   allowed cause alongside *"Cricsheet has 8 more deliveries and 53 more runs"*.
2. **Recorded CI vs actual CI.** The decision register records QA-4's CI gate and RAG-7's
   execute-every-example rule as *implemented*; the repository has **no `.github/` directory at all**
   **[M]**. **Resolution: code outranks prose.** Standing up CI is task one.
3. **DATA-1's in-tree database.** It rejects LFS but names a larger database as its own revisit
   trigger. **Resolution: commit the 8.91 MB gzip**, keeping DATA-1's no-LFS, no-build-time-network,
   no-runtime-download properties.
4. **Effort.** DATA-5 says 6–10 weeks; the winning candidate claimed 5–7 and called that consistent.
   **Resolution: take DATA-5's range.** The corpus rewrite, not the ETL, is the long pole.

---

## Capacity numbers

| Metric | Value | Derivation |
|---|---|---|
| Read QPS | 0.0035 avg / 0.035 peak | 50 DAU × 6 q/day ÷ 86,400, peak ×10. One SQLite node sustains ~1,000 QPS → **28,800× headroom**. *SQLite concurrency is not a constraint here* — **the LLM provider's TPM is** (nfr-4b) |
| Whole-schema prompt | 2,021 → **~981 tok** | Repo's own renderer: 8,085 → 3,926 chars **[M]**, via chars÷4 — **±15%**, and taken over a 14-table list where §Schema enumerates 17. **Not** decisive against the 5-table selection at 983 tok; see ADR-0006 |
| `sql_generation` prompt | 4,336 → 9,700, **trimmed target ≤6,000 tok** | Components in §3. Must fit Groq's ~8K TPM alongside a ~2,000-tok repair (nfr-4b) |
| LLM calls per `/query` | 3–5 chat + 2 embed → **2 chat + 1 embed** | Deleting table selection removes one of each; `/h2h` saves double. Split by provider: **1–2 Groq 120B (SQL + repair), 1 Groq 8B (prose), 1 Gemini embed** — §3 |
| Hot-path query | 96.41 ms raw → **0.88 ms** rollup | Top-10 run scorers, min of 5 warm runs **[M]**. ≈8.8 ms at 10× against a 2,000 ms watchdog = **227× margin** |
| Compatibility path, same shape | **458–491 ms** | ≈4.6–4.9 s at 10× **[M]** — the watchdog kills it |
| Artifact | 39.53 MB raw / **8.91 MB** gz | vs 12.79 MB legacy at 2.2× fewer matches. Integer keys 39.53 vs text ids 49.82 MB (**23%**) |
| Repository growth | **~16.7 MB/refresh**, ~85–170 MB over 5 years | 7.7 MB committed raw snapshot **+** 8.91 MB artifact, at 1–2 refreshes/year. The 100 MB escalation trigger arrives at the **6th** refresh (~year 3 at twice a year), not the 11th. Indexes are **derived** → built in the Docker layer (0.33 s) |
| ETL peak RSS | **36 MB** streaming / 485 MB materialised | Streaming is not an optimisation, it is the only option |
| Runtime RSS | **189–310 MB** of 512 (61% worst case) | 150–250 framework + 2–8 page cache + 20 index + 15–30 tmpfs dump + 2 LRU |
| Vector index | 720 vectors = **2.11 MB** float32 / 19.7 MB in `InMemoryVectorStore` | 180 pairs × 4; under the ~1,500-vector ceiling where a float32 matrix becomes necessary |
| Facts as vectors *(rejected)* | **908 MB**, ~32.5 s/query | §4 |
| Card corpus as vectors *(deferred)* | 7,510 vectors = 22 MB float32, **205 MB** resident, 826 ms/query | §4 |
| Storage growth per season | ~17,500 deliveries, ~2.3 MB raw / ~0.5 MB gz | One season a year, not a stream |
| Cache footprint | **n/a** | No read-through cache and no reason for one at 0.88 ms. Only the `embed_query` LRU (1.5 MB) and SQLite's page cache |
| Write QPS | **n/a** | The run-time system has no write path (DATA-2). Every write is build-time, off the serving box |
| Bandwidth / egress | **n/a** | A few kB of prose at 0.035 peak QPS |

---

## Data pipeline

Covered in §2 above. Three properties worth stating separately because they are what make the pipeline
*safe* rather than merely correct:

- **It never runs in the web process.** A 1.2 s load needs no infrastructure, so it runs locally or in
  CI. A build-time download makes every deploy depend on a volunteer-run site; building at container
  start means rebuilding on 0.1 CPU while a user waits.
- **Downloaded archives are untrusted data.** Each is expanded into its own new, empty directory;
  parsers live elsewhere and take paths as arguments; Python that reads them runs with `-I`. The CSV
  format is self-declared *"an experiment"* and JSON is canonical, so the parser sits behind one
  interface and switching to `ipl_json.zip` is a parser swap, not a rewrite. `version,2.4.0` is
  asserted in every info file.
- **Fetch etiquette is a standing rule**: honest descriptive User-Agent with no personal contact
  details, one request per artifact per run, conditional requests, obey the stricter of robots and
  ToS, and stop on 403/429 rather than retrying around it.

---

## Schema

**Eighteen tables, enumerated once so the count stops drifting:** one fact (`delivery`); eleven
dimensions and lookups (`match`, `innings`, `player`, `player_alias`, `official`, `batting_hand`,
`bowling_style`, `franchise`, `team_name`, `venue`, `venue_name`); five materialised rollups
(`agg_batting_innings`, `agg_bowling_innings`, `agg_innings_total`, `agg_batting_player_season`,
`agg_bowling_player_season`); and `provenance`. `provenance` is **not rendered into the prompt** —
generated SQL has no reason to read it — so **17 tables reach the schema context**, against the "14
tables" the 981-token measurement was taken over. The three or four extra are small lookups, so the
rendered figure is perhaps ~1,080 tok rather than 981 — **but it has not been re-measured, and it must
be, over this exact list, before the CI threshold is set** (§Evaluation). DDL sketch — the derived
columns **are** the semantic layer:

```sql
CREATE TABLE delivery (                   -- 295,732 rows
  match_id, innings_no, over_no,          -- over_no 0-based, as Cricsheet
  ball_in_over,                           -- counts re-bowls (Cricsheet `ball`)
  legal_ball_in_over,                     -- 1..6          (Cricsheet `actual_delivery`)
  phase            TEXT NOT NULL,         -- 'powerplay' | 'middle' | 'death'
  striker_id, non_striker_id, bowler_id, batting_team_id, bowling_team_id,
  runs_off_bat, extras, wides, noballs, byes, legbyes, penalty,
  is_legal_ball            NOT NULL,      -- 0 for wide or no-ball      -> the OVER denominator
  is_ball_faced            NOT NULL,      -- 0 for wides only           -> the STRIKE-RATE denominator
  runs_conceded_by_bowler  NOT NULL,      -- bat + wides + noballs + penalty (NOT byes/legbyes)
  is_bowler_wicket         NOT NULL,      -- excludes run out / retired / obstructing
  is_four, is_six, is_dot  NOT NULL,
  wicket_kind, player_out_id, fielder1_id, fielder2_id, fielder3_id,
  PRIMARY KEY (match_id, innings_no, over_no, ball_in_over)
) WITHOUT ROWID;

match(match_id PK, cricsheet_match_id, season_year, season_label, start_date /*ISO, asserted*/,
      venue_id, team1_id, team2_id, toss_winner_id, toss_decision, winner_id /*NULLABLE*/,
      result_kind, win_margin, win_by, method, player_of_match_id, target_runs, target_overs,
      match_number, had_super_over)
innings(match_id, innings_no PK, batting_team_id, bowling_team_id, is_super_over)
player(player_id PK, cricsheet_id UNIQUE, scorecard_name, full_name,   -- 812 squad members, NOT 964
       batting_hand_id -> batting_hand, bowling_style_id -> bowling_style,   -- 'Unknown' ROW, never NULL
       birth_date, key_cricinfo, attr_source NOT NULL, appearances NOT NULL)
player_alias(alias PK, player_id, alias_kind)
official(official_id PK, cricsheet_id UNIQUE, name)   -- 148 umpires/referees, kept OUT of `player`
batting_hand(batting_hand_id PK, label)   bowling_style(bowling_style_id PK, label)  -- 'Unknown' rows
franchise(franchise_id PK, name, short_name)
team_name(team_name PK, franchise_id, first_season, last_season)   -- 19 strings -> 15 franchises
venue(venue_id PK, venue_name, city)      -- 36 registry ids, from 41 info-file names
venue_name(raw_name PK, venue_id, source) -- 41 registry-derived + 42 reviewed delivery-row spellings
provenance(artifact PK, url, last_modified, bytes, sha256, fetched_at,
           pipeline_version, schema_version, row_counts_json, table_checksums_json)

-- derived, rebuilt whole, published by the same atomic rename
agg_batting_innings 18,842 | agg_bowling_innings 14,734 | agg_innings_total 2,514
agg_batting_player_season 6,167 | agg_bowling_player_season 5,470        (both by phase)
```

Four decisions settled by measurement:

| Decision | Evidence |
|---|---|
| **Derived semantic columns**, raw components kept beside them | The 5.6–11.2% / 10.7–20.5% error table **[M]** |
| **Materialised rollups, not SQL views** | 116.9 ms view vs 0.88 ms rollup **[M]**; a view costs 0 bytes and 0 speed, and breaches the watchdog at 10× |
| **Integer surrogate keys**, `cricsheet_id` kept as a natural key | 39.53 MB vs 49.82 MB on disk **[M-prior]** |
| **Only real foreign keys declared** | The legacy schema's 35 junk self-referential FKs are ~1,900 of 3,933 rendered chars **[M]** and teach wrong joins |

Both ball-numbering schemes are stored: they differ on **35,647 rows (12.1%)** and neither can be
reconstructed from the other. `season_year` sits beside `season_label` because three labels are
split-year. The delivery row's `venue` string is **dropped from the fact** — it disagrees with the
match's own info file in **845 of 1,243 matches (68%)** — so venue comes from `match.venue_id` alone.
It is **not** discarded from the pipeline: those 60 strings are the audit input to `venue_name`, which
is why that table carries a `source` column distinguishing the 41 mechanically-derived registry names
from the 42 that need review (§Identity).

The `delivery` primary key is unique over all 295,732 rows — **0 duplicate keys, measured [M]** — which
is what makes `WITHOUT ROWID` safe rather than hopeful.

Index bytes are **derived**: each `delivery` index costs 2.7–4.8 MB and everything off the fact is
≤0.3 MB, so the artifact is committed index-free and the indexes are built in the Docker layer in
0.33 s.

---

## Identity, aliases, enrichment

**One definition per entity, derived here and referenced everywhere else.** Earlier drafts and the
candidates circulate 964/812 players, 11/15 franchises and 36/45/60 venues; the counts below are the
only ones this design uses, and each is measured over `data/work/cricsheet/extract` **[M]**.

| Entity | Count | Derivation |
|---|---:|---|
| `player` | **812** | distinct names appearing on a squad line (`info,player`). 819 if the 7 registry players with no squad line are kept |
| `official` | **151**, of which **148** are official-only | registry names appearing as umpire / TV umpire / reserve umpire / match referee. **3 are also squad members** — ex-players who now officiate — so the two dimensions legitimately overlap and the gate is "no alias for an *official-only* person", not "no person in both" |
| `franchise` | **15** | 19 team strings − 4 rename pairs |
| `venue` | **36** | distinct `registry,venues` ids, from 41 info-file names |
| `venue_name` | **83** | 41 registry-derived names + 42 delivery-row spellings absent from the registry |

**Players — and why 964 is the wrong number.** The Cricsheet `registry,people` id is the identity; the
scorecard name is **not** — 967 name strings map to 964 ids, and Cricsheet's own `Arshad Khan (2)` shows
its collision handling. But **`registry,people` is not a player registry.** Measured: **155 of the 967
names never appear on a squad line, and 148 of those are umpires and match referees** (119 umpire names
and 32 referee names — 151 distinct officials, all present in the registry, 3 of whom are also squad
members and so legitimately appear in both dimensions); the remaining 7 are players with no
squad line (`AV Wankhade`, `B Aparajith`, `JM Cox`, `Milind Kumar`, `Sonu Yadav`, `Subhransu
Senapati`, `Tanay Thyagarajan`).

Building `player` and `player_alias` at 964 would therefore put **match officials into the player
dimension and into the lexical resolver's alias table** — so *"how many runs did Nitin Menon score"*
would resolve to an umpire and return 0 instead of failing legibly, which is precisely the property
this design sells. So **`player` is the squad universe (812), officials go in their own `official`
dimension, and the validity gate asserts that no `player_alias` row names an official-only person.**
The resolver's measured 40/40 top-1 was itself taken over the 812-name universe, not over 964.

Resolution at query time is **lexical, not vector**: accent folding, particle-aware surname parsing,
**initials-as-prefix** matching (`R` ⊂ `RG Sharma`) and an appearance-count prior. Measured 40/40
top-1 on the gold set at zero embedding calls **[M-prior]**, and it fails *legibly* — a 2–3 candidate
set becomes a disambiguation question, where a cosine score of 0.83 does not. The prefix insight is
what moved it from 95% to 100%: a user types *first given name + surname*, so the query yields one
initial while Cricsheet carries all of them.

**Franchises — 19 strings → 15, not 11.** There is **no team registry anywhere in the archive**, so the
ETL owns team identity, from uncopyrightable facts. The 19 measured strings resolve to 15 franchises
once the four rename pairs are merged and Deccan is kept distinct from Sunrisers. An 11-row `franchise`
table cannot satisfy the validity gate — five team strings would have nowhere to land.

- **Four rename boundaries, merged:** Delhi Daredevils → Delhi Capitals (2019) · Kings XI Punjab →
  Punjab Kings (2021) · Royal Challengers Bangalore → Bengaluru (2024) · Rising Pune Supergiant →
  Supergiants (a one-season spelling change).
- **Ten current franchises:** Chennai Super Kings, Delhi Capitals, Gujarat Titans, Kolkata Knight
  Riders, Lucknow Super Giants, Mumbai Indians, Punjab Kings, Rajasthan Royals, Royal Challengers
  Bengaluru, Sunrisers Hyderabad.
- **Five defunct or one-off, which the "11" dropped:** Deccan Chargers (kept **distinct** from
  Sunrisers — a franchise termination and re-auction, not a rename), Kochi Tuskers Kerala, Pune
  Warriors India, Gujarat Lions, Rising Pune Supergiant(s).

**Venues — two different mappings that must not be conflated.** The earlier claim that the registry
supplies "60 raw strings → 36 ids" is wrong: the registry holds **41 names → 36 ids**, and **42 of the
60 delivery-row venue strings appear nowhere in the info files or the registry [M]**. So:

- **Registry mapping (mechanical, gated):** 41 info-file names → 36 ids, 0 registry-absent. 5 ids
  legitimately carry two canonical names from genuine renames (Feroz Shah Kotla → Arun Jaitley). This
  is the mapping the validity gate asserts.
- **Delivery-row spellings (reviewed, not mechanical):** the other 42 strings need a hand-curated,
  reviewed `venues.csv` mapping each to a registry id. They are retained as `venue_name` rows with
  `source='delivery'` so every mapping stays auditable, and they are an **audit input only** — the
  fact table's `venue` column is dropped, so no answer depends on them.

That curation is **~42 reviewed rows of work and a line item in the effort estimate**, not hygiene;
it was previously invisible because the two mappings were stated as one.

**Attributes (risk K1) — re-scoped against the evidence.** Cricsheet carries no handedness and no
bowling style for anyone. The winning candidate claimed a 469/469 port from the legacy database; that
is **not achievable by the stated method** — legacy full names match Cricsheet initial-forms on only
**61 of 469 (13%)**. The measured ceiling is **461 of the 812 squad players (56.8%)** — not 461 of 964,
which counted umpires and referees into the denominator: 467 of 469 legacy names resolve
but 6 collide (`Rohit Sharma` *and* `Raman Sharma` → `RG Sharma`), so 461 rows port behind a reviewed
override file. Delivery-weighted batting-hand coverage lands at **77.9% overall — 99.8% pre-2016 but
only 59.1% post-2016**, so 41% of modern deliveries have no handedness. **Budget days, not hours.**

The validation rule matters more than the number. An independent appearance-count audit **[M]** found
458 of 461 ported rows correct and **3 wrong** — including **Ankeet Chavan, 2 legacy appearances
against 13 rebuilt**, a silent false attribution that absorbed rows belonging to another player.
Many-to-one collision detection *cannot* catch it, because the other player resolved to nothing rather
than colliding. So the gate is: **compare per-player 2008–2016 appearance counts against the legacy
database**, not only detect collisions.

Two consequences:

- `batting_hand` / `bowling_style` get an **`'Unknown'` lookup ROW, not NULL.** Today the exposure is
  tiny — a dimension `INNER JOIN` drops 1 of 331 bowlers and 7 of 136,590 deliveries **[M]** — but it
  scales with the gap: at **~351 unknown players (812 − 461)** it would silently delete 43% of the
  population from the
  answer. The graft is justified *prospectively*, and that is the honest framing.
- fr-7 stays a **stretch goal blocked on a user decision**: the `cricketdata` CRAN snapshot
  (`player_meta`, 16,101 × 11, as at 2025-03-24, zero requests to ESPN) is the only no-scrape route to
  the remaining players, but the data is ESPN-derived and the package author explicitly declines to
  relicense it. The fallback is a hand-curated CSV for the players actually queried.

---

## Retrieval design and prompt assembly

Covered in §3. Two implementation points the measurements settle:

**The lexical leg lives outside the LLM-facing database.** SQLite FTS5 is the obviously better leg —
0.65 MB of index, zero new dependencies, zero resident RAM, 0.07–2.5 ms — and it is compiled into the
bundled SQLite 3.53.3. But the shipped guard **denies MATCH**: measured, the query dies with
`authorizer denied action=19 target='data_version'`, because FTS5 requests `PRAGMA data_version`, and
SEC-1 records that a PRAGMA-dependent trick is *blocked by design* and *"that is the intended trade"*
**[M]**. So FTS5 is adopted **in a separate file behind a separate connection** the text-to-SQL
authorizer never sees. nfr-7 holds, no recorded decision is reversed, and a generated `SELECT` cannot
return document bodies as result rows. A separate connection costs nothing — verified.

**A bare multi-term FTS5 `MATCH` is an implicit AND and returns silent zero recall.** Measured: `death
overs economy since 2020` returns **0 hits** conjunctively and 2 with an OR rewrite **[M]**. A hybrid
leg with this bug contributes nothing and *looks like it is working*, so a fixture test asserting
non-zero hits on a fixed query set is mandatory, not optional.

**Index storage stays `InMemoryVectorStore`** at ~720 vectors (19.7 MB RSS, ~15 MB dump) — under the
~1,500-vector ceiling where a float32 `.npy` matrix (7× smaller, 140–550× faster) earns its rewrite.
Keep the content fingerprint `sha256(embedding class ‖ model ‖ dims ‖ every doc id/text/metadata)`,
**split the cache per corpus** so one new glossary line does not re-embed the pairs, pre-warm at image
build, and add a bounded 512-entry `embed_query` LRU (≈1.5 MB).

**Corpus v2.** 120–180 pairs bucketed by intent: 25 batting, 25 bowling, 20 phase/venue/season, 15
matchup, 15 match/result, 10 super-over & DLS edge cases, **10 top-N with `LIMIT` and window
functions** — the current corpus teaches **zero** `LIMIT`, **zero** window functions, **zero** `LIKE`
and **zero** `strftime` **[M-prior]**, so "top 5 run scorers in 2026" has no idiom to copy. Every pair
must execute (RAG-7) *and* return an author-asserted row count. Seed it by **mechanically translating
the 35 distinct legacy bodies with their semantics corrected**, so the author starts from working SQL
rather than a blank file. Every rate metric gets a stated **qualification floor** convention.

---

## Evaluation

**Freeze the gold set before anything changes.** 80 questions with gold SQL **and** gold result rows,
scored on **result-row exact match** — not SQL string similarity, because there are many correct
statements and one correct answer. The 43% baseline is unreproducible, so this is the first honest
number the project will have.

| Partition | n | Legacy baseline | Target |
|---|---:|---|---|
| **P1 era-invariant** (2008–2016) | 40 | the pre-migration score | no regression |
| **P2 newly answerable** (2017–2026) | 20 | **0% by construction** — the rows do not exist | ≥85% |
| **P3 honesty** (bowling style for a 2026 debutant, Man of the Series) | 20 | — | an explicit *"not held"* scores as **correct** |

P2 is the only unarguable before-number this project has, and P3 is what stops "I don't know" being
answered as "0".

Score separately so contributions are distinguishable: **retrieval recall@4** against the gold
`doc_id`, **entity-resolution top-1**, accuracy **with and without** the stuffed glossary, and
**hybrid vs dense-only**. Ablate k ∈ {2,4,6}. `temperature=0` is already pinned, so this is
reproducible.

**CI gates** (all of which need a runner that does not yet exist): the four-axis ETL gate · the
legacy parity harness with a written cause per delta · RAG-7's execute-every-example rule · a
**schema-token assertion** — re-measure the rendered **17-table** schema with a real tokenizer and set
the threshold from that figure with explicit headroom; 1,200 tok was set against a 981-token reading of
a *smaller* 14-table list, so it is provisional, not a gate · the FTS5 non-zero-hits fixture · the
hot-shape timings · eval no-regression. **CI gates on no-regression, not on an absolute.**

---

## Operations and rollout

**Refresh cadence.** Detection by hash, not calendar — there is no SLA. Realistically 1–2 refreshes a
year: the IPL zip's `Last-Modified` of 2026-11-03 sits well after the last match (2026-05-31),
consistent with periodic rebuild. `people.csv` refreshes more often and independently.

**Shipping to Render.** `python_backend/data/wicketwise.db.gz` (8.91 MB) is committed and gunzipped in
the Docker build stage; indexes are built in the same layer. No build-time network, no runtime
download, on a box that sleeps every 15 minutes. **Escalation trigger, stated rather than
discovered:** move to a GitHub Release asset when **committed data history** — artifact *plus* raw
snapshots — exceeds 100 MB, or refreshes become more frequent than twice a year. At ~16.7 MB per
refresh that is the **6th** refresh, roughly year 3 at twice a year. The raw snapshots are the first
candidate to move, since only the ETL reads them.

**Monitoring.** `/health` reports `pipeline_version` and `schema_version`, so a deploy mismatch is
*visible* rather than inferred, and the process **refuses to serve** a database whose expected tables
are absent or whose version disagrees with the corpus. Log unknown-column repair errors as an eval
signal, and the retrieval misses as a recall signal. Cover the 15-minute sleep with a frontend
`/health` ping on page load.

**Index pre-warm is a task, not a property — and it is not done.** `python_backend/Dockerfile` has two
`RUN` steps (`useradd`, `pip install`) and no pre-warm, and a build-time pre-warm needs an embedding
credential that Render's `sync: false` runtime secrets **do not supply to the build**. It also competes
with the ~20 requests/day serving quota if it re-embeds. Two credential paths, pick one explicitly:

1. **Bake the dump in CI.** A workflow step with the key as a CI secret runs
   `python -m python_backend.index_store`, and the resulting dump is published as a build artifact the
   Docker layer copies in. Keeps the key out of the image and the build off the network.
2. **Commit the dump**, keyed by the existing content fingerprint
   `sha256(embedding class ‖ model ‖ dims ‖ every doc id/text/metadata)`, so a stale dump is detected
   rather than silently served. ~15 MB per corpus is the cost, against §Capacity's repository budget.

Until one lands, **cold-start embedding is an open cost, not a mitigated risk** — a woken container
re-embeds ~720 vectors on 0.1 CPU against a 20/day quota before it can serve its first question.

**Ship order — each step reverts alone.**

1. Stand up CI. *Every other gate needs a runner.*
2. Derive the coverage window from `MIN/MAX(match date)`; replace the four hand-written strings *and*
   the four test files that pin them. **Still the cheapest item in the plan and a day-one win.**
3. Freeze the 80-question gold set **against the current database**.
4. ETL + validation gate behind a flag.
5. Swap the database (`WICKETWISE_DB_PATH`).
6. Prompts: whole schema, glossary, coverage.
7. Retrieval: resolver, lexical leg, metadata filter. **The resolver must take over the metadata
   filter before table selection is deleted** — the deleted stage is currently the only thing that
   classifies intent.
8. Delete table selection.
9. Corpus v2.

**Rollback.** The new database is a **new file**; `WICKETWISE_DB_PATH` selects it, and the legacy file
stays tracked for one release. Rollback is one env var plus a redeploy — **no schema migration,
because nothing is migrated in place, and no user writes either file.** The rollback that usually
fails — previous artifact incompatible with migrated data — cannot happen here. The corpus carries a
`schema_version` a rolled-back binary refuses, so an old build cannot be fed new-schema examples.

---

## Failure modes

| Failure | Mitigation |
|---|---|
| A derived flag authored wrong propagates to every answer | Raw components kept beside every flag so any flag is recomputable; the gate asserts rollups equal facts; the 2008–2016 legacy cross-check runs every gold question against both databases |
| Season label read as a year (`season = 2010` returns nothing) | `season_year` derived in ETL, `season_label` kept for display, both asserted |
| **Date-format trap** — a lexical ISO filter against info-file dates loses the whole 2016 season | ISO-8601 assertion in the validity gate. Measured: 517 of 577 **[M]** |
| Corpus drifts from the schema | RAG-7's execute-every-example rule **in CI**, plus `schema_version` refused on mismatch |
| Model invents a column | Whole schema in-prompt (it cannot be missing a table it referenced) + repair loop; unknown-column errors logged as an eval signal |
| Attribute gaps answered as "0" | `'Unknown'` lookup ROW, `attr_source`, coverage notes stuffed every prompt, and P3 counts abstention as correct |
| Silent false attribution in the attribute port | Per-player appearance-count cross-check against the legacy database — the check that caught Ankeet Chavan |
| FTS5 conjunctive MATCH → silent zero recall | OR-rewrite + stop-words, with a fixture test asserting non-zero hits on a fixed query set |
| Watchdog kills the hot path on 0.1 CPU | Rollups put the common questions at 0.88 ms; raw-fact scans are the fallback, not the path. **`sql_timeout_ms` stays 2,000** |
| Upstream format change (CSV is "an experiment") | Parser behind one interface, `version,2.4.0` asserted, JSON a swap; a failed gate leaves the old artifact published |
| Cricsheet revises a published match | SHA-256 per artifact; changed ids delete-and-reinsert in one transaction; provenance records it |
| Repo bloat from refreshes | Commit the 8.91 MB gz index-free; escalate to a Release asset at the stated trigger |
| Cold start after a 15-minute sleep | `/health` ping on page load. **Index pre-warm is specified but unimplemented** (no step in the Dockerfile, no build-time credential path) — see §Operations; until it lands this row is partially mitigated only |

**What breaks first:** the **corpus**. Not the ETL — the ETL loads in 1.2 s. The 120–180 pairs are
weeks of work on the critical path *before any eval number exists*, and if they are authored against a
schema detail that then changes, they are authored twice.

---

## Security and licensing

**SQL guard.** Unchanged, and deliberately: read-only URI on an absolute path; an authorizer allowlist
denying `ATTACH`, `PRAGMA` and `load_extension`; a single-statement `SELECT`/`WITH` prefix check; and
a row cap, per-cell byte cap and progress-handler watchdog. **No part of this design widens it** —
which is precisely why FTS5 goes in a separate file. The per-cell byte cap is not optional: without
it, one row of `hex(zeroblob(120000000))` completes well inside the deadline and allocates more than
the container has.

**Untrusted input** terminates at the Pydantic validator and then travels as a *user-role template
parameter* — never into the system role (LLM-8). Downloaded archives are untrusted data and are
handled as described in §Data pipeline.

**ODC-By 1.0 — two obligations, not one [M].** Publishing *answers* is a Produced Work under §4.3 and
needs only the attribution notice:

> Contains information from [Cricsheet](https://cricsheet.org) which is made available under the
> [ODC Attribution License](https://opendatacommons.org/licenses/by/1-0/).

But this design **commits the derived database**, which is conveying the database itself under **§4.2**
— so the licence text and intact notices must ship beside the artifact. Both are required: a UI footer
and README line, *and* `LICENSE` beside `data/wicketwise.db.gz`. Not legal advice; and PROD-8
separately records that the licence may not reach the underlying *facts* as distinct from the
compilation, so an SLA is worded as **pipeline fidelity, never factual accuracy**.

**ToS policy — no, per source, and only one of the reasons is legal.** Cricsheet: *unnecessary* (one
6.86 MB zip replaces ~2,487 requests for the same bytes — crawling is slower, more fragile and ruder
to a volunteer-run site for zero extra data). ESPNcricinfo: *prohibited and blocked* (terms bar
automated extraction expressly including for developing an AI tool; the edge 403s even on
`robots.txt`). iplt20.com: *prohibited by terms* despite a permissive `robots.txt` — **robots.txt is
not a licence**. Kaggle: *gated*, so crawling means evading auth. Wikipedia: *disproportionate* — ~60
rename facts, hand-curated and reviewable. If `cricketdata` is adopted, attribute the package (GPL-3,
Hyndman et al.) **and** ESPNcricinfo as the metadata's origin, and record the 2025-03-24 snapshot date
in provenance.

---

## Architectural debt in the current system

Audited against the recommended design, seven categories examined. Severity is looked up from
consequence × exposure, never chosen.

- **No CI anywhere, so RAG-7's corpus↔schema gate has no enforcement point** — no `.github/` exists
  and no test executes the corpus SQL, although the register records both QA-4 and RAG-7 as
  *implemented*. Every gate this design depends on has nowhere to run. Violates nfr-1, nfr-5.
  *(blocking, high confidence)*
- **The coverage window is hand-written in eight places and derived in none** — two behavioural
  (`text_to_sql.py:59`, `result_formatting.py:49`), two documentary (`sql_debugging.py:136`,
  `db.py:25`), and **four test files that pin the wrong claim** (`test_api.py:208`,
  `test_db_limits.py:9`, `test_sql_repair.py:154`, `test_pipeline.py:260`). The test suite landed
  *during* this design run, so the correct behaviour now fails the tests and the fix is a coordinated
  change across both sides — re-scoped from XS to S. Violates nfr-1, fr-1, fr-4. *(blocking, high
  confidence)*
- **The 2,000 ms watchdog has no measured headroom over the shape the corpus teaches most** —
  170.0/176.9 ms on the shipped database **[M]**, ≈1.7 s at 10×, a 1.13× margin, and negative at
  Cricsheet scale. The value has no recorded derivation. Violates nfr-2. *(blocking, medium confidence
  — the 10× penalty is assumed, not measured)*
- **Table selection spends two LLM calls to save ~1,038 tokens**, and its omission failure is silent.
  Under the accepted provider decision **tokens per minute is now the binding limit** (nfr-4b), so the
  saving is no longer worthless — but it is also nowhere near enough: ~1,038 tokens off a 9,700-token
  prompt still leaves it over Groq's ~8K TPM, while spending a chat call and an embed call against a
  ~20/day embedding quota. The finding stands; its *reason* changed. Half the index (56 documents with `sql: null`) exists only to feed it, and its
  failure mode is silently omitting a table. *(medium, high confidence)*
- **The schema renderer faithfully emits 35 junk self-referential foreign keys** — ~1,900 of 3,933
  rendered chars, paid twice per question. DATA-3 chose introspection assuming declarations mean
  something; here they do not. *(medium, medium confidence — DATA-3 does accept "the prompt grows with
  the schema")*
- **Every recorded architecture decision *used to* live in a gitignored file** *(observation,
  **resolved**)* — during this design run, 90+ decisions sat in `docs/research/decision-register-2026-12.md`
  under an ignored `.team/` (`.gitignore:43`, not `:41`) with no `docs/adr/` at all, so the run had to
  treat as constraints a set of decisions no clone or reviewer would ever have. **Fixed by commits
  `8554a6f` and `d5a2404`:** the register, `plan.json` and `audit-findings.json` are all tracked
  (`git check-ignore` matches none of them) and `docs/adr/` now holds ADR-0001…0014 plus a README. The
  lesson stands in the past tense; the finding does not stand in the present.

**Deleted at the gates, recorded so the reader can see the audit working:** `main.py` as a hub
(BE-2/BE-3 decide flat modules and the `create_app()` factory — a recorded decision, not debt) · the
2016-bounded database (DATA-5 records it as risk K1 — the *subject* of this design, not a finding
against it) · the vector index as a derived store and its tmpfs dump (RAG-4 names the fingerprint,
the rebuild path and the RAM charge as accepted costs).

---

## Alternatives considered

| Alternative | Measured cost | Why rejected |
|---|---|---|
| **Candidate A — rebuild the legacy schema from Cricsheet** | 58/58 bodies execute; ~16 days; 458–491 ms hot path **[M]** | Preserves the corpus's wrong cricket; its gate would certify 7.04 as correct; needs the watchdog raised to 8–10 s; composite key cannot represent 28 multi-extra deliveries or 545 multi-fielder dismissals |
| **Candidate C — corpus as a derived view, ~7,010 cards** | 4.3 s to render, 0 LLM calls; 205 MB resident, 826 ms/query **[M]** | 6,642 of 7,010 documents serve a route its own research says to build **last**; leaves semantics in prompt space; widens the authorizer; 230–330 MB of 512 |
| Mechanical port of the Kaggle schema | — | Keeps 3,493 missing wide rows, one extra per ball, one fielder per dismissal |
| Denormalised wide table | 78.6 MB vs 37.9 MB | Re-imports the 60-venue / 19-team ambiguity into the fact |
| SQL views instead of materialised rollups | 116.9 ms vs 0.88 ms | 0 bytes and 0 speed; breaches the watchdog at 10× |
| Cricsheet text ids as fact foreign keys | 49.82 vs 39.53 MB | 23% for no gain; kept as a natural key column instead |
| Per-match delivery CSVs | 1,243 extra file opens | Content-identical: same sorted SHA-256 |
| Cricsheet JSON/YAML as primary | ~5× bytes, extra parser | Same facts; kept as the format-change hedge |
| Embedding deliveries | 908 MB, ~32.5 s/query | top-k ≠ `GROUP BY` |
| LLM-generated narratives | ~4,600 free-tier calls | A second source of truth that can contradict the SQL answer |
| Managed vector DB / ANN (Chroma, Pinecone, faiss) | — | ~300 documents; brute force is 1.4 ms, and the wheels do not fit. The archetype's own anti-gate fires below a few million documents |
| Cross-encoder / LLM rerank / HyDE / multi-query | — | No model fits 512 MB; the rest add the one resource that binds — calls |
| Local embedding model | torch wheel alone > 512 MB | — |
| Postgres / DuckDB | — | No free managed Postgres without a card; read-only SQLite in-image already fits |
| Runtime DB download or build-at-image-time | — | Network dependency and non-determinism on a box that sleeps every 15 minutes |
| Git LFS | — | Rejected by DATA-1 for install friction and CI configuration |
| GitHub Release asset | ~62 MB fetch at image build | Necessary at Candidate C's size; unnecessary at 8.91 MB, and it reintroduces a build-time network dependency |
| Keeping table selection | 2 calls to save ~1,038 tok | Still over Groq's ~8K TPM afterwards (~8,660), and it spends a chat call plus an embed call. Silent omission is the decisive objection, not the ~981-vs-983 token comparison, which sits inside a ±15% error bar |
| Scraping / recursive crawling | — | See §Security and licensing |

---

## Measurements that could overturn this

- **If the real 0.1-CPU penalty is ~3× rather than 10×**, Candidate A's latency objection mostly
  dissolves and compatibility becomes much more attractive. *This is the cheapest unknown to close and
  it is not closed.*
- **If one verified NL→SQL pair takes more than ~2 hours to author**, 120–180 pairs is a quarter, not
  a phase, and a staged corpus (40 pairs covering the top intents, then grow) beats a big-bang
  rewrite.
- **If the accuracy gate does not move** — P1 flat and P2 below 85% — the thesis that semantics belong
  in the schema is wrong, and the effort should go to the corpus alone against the existing schema.
- **If Groq's measured TPM on `openai/gpt-oss-120b` is materially above ~8,000**, the stuffed-context
  trim in §3 relaxes and the full ~5,340-token glossary/docs/coverage block fits again. *This is now
  the cheapest unknown worth closing — one authenticated request shows the rate-limit headers — and no
  valid key exists on this project yet.* Note it does **not** revive table selection: silent omission,
  not token cost, is what condemns that stage.
- **If a free embedding endpoint is adopted for the dense leg** (Cloudflare `bge-m3`), the ~20/day
  query-embedding ceiling disappears and hybrid retrieval becomes the normal path instead of the
  best-effort one.
- **If the whole schema ever exceeds ~1,200 tokens**, deleting table selection was wrong; the CI
  assertion is what turns that from a discovery into a build failure.

---

## Risks

- **The 120–180 hand-authored pairs are the schedule, not the ETL.** Weeks, on the critical path
  before any eval number exists.
- **Handedness and bowling style cannot be closed from open data.** 461 of 812 players; 41% of modern
  deliveries uncovered. A blocking user decision, not an engineering task.
- **Accuracy may not improve.** The 43% baseline is unreproducible, so the first honest number could be
  worse. PROD-10's own stop trigger is a plateau below 75% after six focused weeks.
- **Cricsheet's CSV format is self-declared "an experiment."**
- **Repository growth** — **~16.7 MB/refresh** (7.7 MB raw snapshot + 8.91 MB artifact), ~85–170 MB over five years.
- **Centralising semantics centralises the blast radius** — one wrong flag reaches every answer. The
  trade is that the error becomes detectable in one place instead of 58.
- **Deleting table selection also deletes the only intent classifier** the retrieval metadata filter
  depends on. An ordering constraint, not an open question.

---

## Open questions for the user

1. **`player_meta` licence, and commercial intent.** The ESPN-derived CRAN snapshot is the only
   no-scrape route to handedness for the **~351** players the legacy port cannot reach. Recommended for a
   personal/portfolio deployment with clear attribution; a hand-curated CSV if there is any commercial
   intent. **This blocks fr-7 and nothing else.**
2. **Is ≥85% at ≥70% coverage the right gate**, or should coverage be higher and accuracy lower?
3. **Is the narrative capability wanted at all**, or is "a number you can publish" the whole product?
   The answer decides whether Candidate C's card corpus is deferred or dropped.
4. **May the 8.91 MB artifact be committed**, accepting ~85 MB of history over five years, or should
   it go to a Release asset from day one?
5. **Accept the 6–10 week range**, or ship a narrower first slice — unclamp the range, swap the
   database, keep the existing corpus patched — and defer corpus v2?

---

## Decisions to record as ADRs

| ADR | Title |
|---|---|
| ADR-0001 | Cricsheet is the single source of truth for match and ball-by-ball facts |
| ADR-0002 | Deliveries from the combined CSV, the match dimension from the per-match info files |
| ADR-0003 | A model-first star schema whose derived columns are the semantic layer |
| ADR-0004 | Materialised rollups, not SQL views |
| ADR-0005 | Integer surrogate keys with the Cricsheet registry id as a natural key |
| ADR-0006 | Delete the table-selection stage and stuff the whole schema into every prompt |
| ADR-0007 | Index only NL→SQL pairs; stuff glossary, table docs and coverage; resolve entities lexically |
| ADR-0008 | Ball-by-ball facts stay in SQL and are never embedded |
| ADR-0009 | Ship the database as a committed gzip; reproducibility is a checksum contract, not a byte contract |
| ADR-0010 | Keep the retrieval index out of the LLM-facing database; do not widen the SQL guard |
| ADR-0011 | The legacy parity harness is a regression detector, not an acceptance gate |
| ADR-0012 | Missing player attributes are an 'Unknown' lookup row, never NULL |

---

## Investigation: evidence, checks and what is not established

20 evidence records, 7 questions (all answered), 6 open unknowns, 12 checks.

**Checks that passed:** structural validation of `design.json` · the economy/average bug reproduced
and generalised to three bowlers · the whole-schema-is-cheaper measurement through the repo's own
renderer · FTS5 is denied by the guard *and* the requirement is avoidable · the ISO-date assertion is
a real gate, root-caused upstream · the ODC-By double obligation · the render payload · no tracked
file changed.

**Checks that failed (and changed the design):** the 469/469 attribute-port claim is **refuted** and
re-scoped to 461/812 with an appearance-count validation rule · the gates this design depends on have
**nowhere to run**.

**Not established:**

- **Query latency on Render's 0.1 CPU** — nothing was measured there; the 10× penalty is an
  assumption and it is load-bearing for the whole latency argument.
- ~~**Gemini free-tier RPM**~~ — **resolved from vendor documentation**: ~**20 requests per day, per
  model, per Cloud project** (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`), which is what makes
  the lexical-only degradation rule in §3 mandatory rather than defensive. Still not *observed* — there
  is no valid key on this project — and Groq's ~8K TPM is documentation-derived for the same reason.
- **Obsolescence lookups** for the six pinned runtime dependencies — no package-registry lookup ran,
  so no finding was raised in that category rather than one being raised at low confidence.
- **Report layout** — the inspection *was* performed and all five `report-diagnostics` counters read
  **0** on fresh loads of `#current`, `#a`, `#b` and `#c`, but it is recorded as *unknown* rather than
  *pass* because a browser reading has no local source the runtime can re-hash. A future session must
  re-read the page rather than inherit it.
- Three evidence records rest only on throwaway `/tmp` spikes and carry **unknown freshness** by
  design; two more went **stale** when superseded, and nothing depends on them.

Two layout defects were found and fixed while verifying: 39 route collisions, caused by modelling the
request path as a star fanning out of the planner (fixed by rewiring it as a left-to-right chain on a
wider spine), and one label occlusion from the full-width formatter→browser return edge (fixed by
removing that edge, since the flows already end at the browser where the final effect belongs).

### A note on what this design read

`HEAD` moved **during** this run: a concurrent session landed four commits
(`6aac3aa` → `f977f47`, 33 files, 5,033 insertions across `python_backend/` and `src/`). Every
load-bearing reference was re-verified against the new `HEAD` and **all hold unchanged** —
`text_to_sql.py:59`, `result_formatting.py:49`, `sql_debugging.py:136`, `db.py:25`, `config.py:139`
(`sql_timeout_ms=2000`), the narrow authorizer allowlist, and the continued absence of any `.github/`.
A `resume` pass re-hashed every recorded source and marked **none** newly stale, which establishes
that those commits staged the exact working tree this design audited rather than editing it further.
The one substantive change is that the newly committed test suite **pins the 2016 coverage claim in
four files instead of one**, which strengthens that finding and re-scopes its remedy.

---

## Notes
