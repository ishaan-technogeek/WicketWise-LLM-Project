# 00 — Vision & PRD: Data and RAG (2008–2026)

Status: **plan only.** Nothing in `python_backend/` or `src/` is modified by this document, and no
ETL is implemented. Every number below is either measured in the design run (marked **[M]**) or
carried from `docs/product-analysis.md`. Estimates are marked *(est.)*.

Branch: `refactor/coding-practices` · Companion documents: the recommended design is
`docs/design/data-and-rag/DESIGN.md`; the product and market case is `docs/product-analysis.md`.

---

## 1. Summary

WicketWise answers cricket questions in English by writing SQL. Today it answers them over
**577 matches that stop on 2016-05-29** — 46% of IPL history, none of the last ten seasons — and the
worked examples it copies compute cricket **wrongly**: the shipped corpus reports Zaheer Khan's
economy as 7.04 when it is 7.56, and his bowling average as 22.27 when it is 26.84 **[M]**. This
initiative replaces the data with Cricsheet's **1,243 matches and 295,732 deliveries through
2026-05-31**, and moves cricket's definitions out of prompt text and into typed database columns, so
the model cannot get a denominator wrong. Now, because the full archive is already downloaded, the
gap is reproducible against the *current* database, and nothing downstream — pricing, accounts, a
benchmark, a single customer conversation — can start until the numbers are right.

---

## 2. Background

Two problems hide behind one complaint ("the data is old"), and the second is the harder one.

| Problem | Evidence |
|---|---|
| **Stale inventory.** 577 matches, 2008-04-18 → 2016-05-29, 469 players, 136,590 balls. Gujarat Titans and Lucknow Super Giants do not exist in the schema | `wicketwise.db`, queried directly |
| **Wrong cricket.** The few-shot bowling template counts wides and no-balls in the over denominator while omitting the extras the bowler is charged for, and credits run-outs to the bowler. Economy understated 5.6–11.2%, average 10.7–20.5%, across three bowlers | **[M]**, executed against the *shipped* database — so the defect is the corpus's, not the data source's |
| **The defect is the most-retrieved one.** 7 of 58 examples carry that body; 27 of 58 are four templates with a name substituted, and `rag_k=4` | **[M]** · `python_backend/config.py:148` |
| **No reproducible accuracy number.** The published 43% comes from a 10-case file no `.py` reads, referencing tables that do not exist | `docs/product-analysis.md` §2 |
| **No enforcement point.** The repository has no `.github/` directory, although the decision register records the corpus↔schema CI gate as *implemented* | **[M]** |

**Why now.** The archive (`ipl_csv2.zip`, ODC-By 1.0) and the player register are already on disk, so
the data cost is zero and the question is only how to model it. The measurement above only became
visible once someone executed the corpus SQL — which turns a vague "improve RAG" into a named bug
class with a named fix.

---

## 3. Objective

Make every answer either **correct and citable** or **explicitly refused** — over all of IPL history,
on a free-tier box, with a number anyone can re-derive.

Aligns with the recorded vision: *any cricket question, answered correctly, with its working shown*
(`docs/product-analysis.md` §5). It feeds the north star, **Verified Answers Published**, by fixing
its two blockers: an inventory that cannot answer about the last decade, and an accuracy figure
nobody can reproduce.

### Key Results

| # | Key result | Baseline | Target | Measured by |
|---|---|---|---|---|
| KR1 | **Accuracy at stated coverage** — result-row exact match on a frozen 80-question gold set | unknown (43% is unreproducible) | **≥85% at ≥70% coverage**, with the confidently-wrong count published as an observed count **plus its exact 95% upper bound** (n=80 cannot certify 2%; a flawless run bounds it at 4.5% — `04` §T3) | eval in CI, through the prediction runner EVAL-9; P2 partition moves 0% → ≥85% |
| KR2 | **Refusal is reported, not hidden** — coverage and refusal rate printed beside every accuracy figure; an explicit *"not held"* scores as correct on the 20-question honesty partition | not reported at all | 100% of reported scores carry a coverage denominator | P3 partition |
| KR3 | **Freshness** — matches served through the last Cricsheet match date; upstream change detected by SHA-256 and `Last-Modified`, never by calendar | 2016-05-29 (10 seasons stale) | **2026-05-31**; re-ingest in 1.2 s; 1–2 refreshes/year | ETL manifest + provenance table |
| KR4 | **Latency inside the existing watchdog** — every query shape the corpus teaches finishes under `sql_timeout_ms=2000` on 0.1 CPU | 170–177 ms hot shape, ≈1.7 s at the assumed 10× penalty (1.13× margin) | **0.88 ms** rollup hot path, ≈8.8 ms at 10× (227× margin) | timing fixtures in CI |

**Guardrails, not goals.** LLM calls per `/query` must not rise (3–5 chat + 2 embed → **2 chat +
1 embed**) **and neither may prompt tokens**: the assembled `sql_generation` prompt stays **≤6,000
tokens** so one question plus a repair fits the chat provider's ~8,000-token minute, and retrieval
spends **≤1 embedding request per cold question** against a ~20/day quota — falling back to the lexical
leg rather than failing when it is gone. Steady-state RSS stays **≤330 MB of 512**; the SQL guard's
authorizer allowlist is not widened.

---

## 4. Market Segments

Defined by the job, following `docs/product-analysis.md` §3.

- **S1 — Content creators and small-media stat desks** (the beachhead, *provisional*: nobody has
  counted it, risk K5). The only segment with a quantifiable cost of being wrong in public.
- **S2 — Product teams at cricket apps** (expansion; the only path with scale economics). This
  release is their **precondition, not their product** — accounts, metering and billing are out of
  scope here.

Constraints that bind both: Render free (512 MB, 0.1 CPU, sleeps after 15 minutes); a free chat tier
where **tokens, not calls, are the binding limit** — Groq's `openai/gpt-oss-120b` at **~8,000 tokens per
minute and ~200,000 per day**, which at ~9,700 tokens per question is **about 20 questions a day and
under one a minute** (`06`, ADR-0013) — plus a separate Gemini key for embeddings capped at **~20
requests/day**, so the dense half of retrieval is best-effort and the lexical half is the floor; open
data only, so handedness and bowling style are not fully obtainable; and one or two people, no funding.

**That ceiling is a product fact, not a footnote.** Twenty questions a day is a portfolio demo with a
published limit, not a service — which is why S2 (product teams) is a *precondition* story rather than a
sellable one until someone pays for inference, and why the honest UI state is "busy — try again in a
minute" rather than a spinner that ends in a 502.

*Also served, and worth naming:* technical reviewers of this repository as a portfolio artifact —
a reproducible benchmark and a typed semantic layer are the evidence they are looking for.

---

## 5. Value Propositions

### S1 — Content creators and small-media stat desks

| Part | |
|---|---|
| **Who** | A creator or a two-person stat desk publishing a cricket angle under their own name. |
| **Why** | They need a number that will survive being read by 50,000 people. A wrong stat costs credibility, which is the whole asset. |
| **What before** | StatsGuru, which requires knowing the filter in advance and cannot express "death overs since 2020"; or a general assistant, which answers unsourced and sometimes wrong; or a friend who writes SQL. |
| **How** | Cricket's definitions live in typed `NOT NULL` columns — legal ball, ball faced, bowler-charged runs, bowler wicket, phase — so the wrong-denominator class of error becomes **unexpressible**, not merely discouraged. Every answer ships the SQL, the row count and the coverage window; when an attribute is not held, the system says so instead of returning zero. |
| **What after** | One sentence in, a publishable number out, over 2008–2026 rather than 2008–2016 — and a visible refusal where today there is a confident wrong answer. |
| **Alternatives** | AskCricinfo (free, authoritative, JioStar-distributed) and the assistants. We do not beat them on breadth or brand; we are differentiated only where the split is non-standard and the derivation must be shown. |

**Statement.** For creators who have to publish a number, WicketWise gives the full 2008–2026 record
with the working attached — and refuses out loud instead of guessing.

### S2 — Product teams at cricket apps

| Part | |
|---|---|
| **Who** | A team with a cricket app and no query layer over its data. |
| **Why** | They want "ask in English" without owning cricket semantics. |
| **What before** | Data vendors sell rows; CricViz sells to broadcasters; LLM APIs have no cricket semantics. |
| **How** | The same backend, behind a key, on a schema whose columns *are* the semantic layer — plus a published accuracy figure at a stated coverage they can underwrite. |
| **What after** | They ship Q&A without hiring a cricket statistician. |
| **Alternatives** | Build it. Build wins unless our accuracy number is independently checkable — which is exactly what KR1 produces. |

---

## 6. Solution

### 6.1 Key features

| # | Feature | Why it is a must-have |
|---|---|---|
| F1 | **Cricsheet ETL** — six stages (extract, stage, transform, load, validate, publish), one committed script the web process never imports. Streaming generators: **36 MB peak RSS** vs 485 MB materialised | The 485 MB variant does not fit the box at all |
| F2 | **Five-axis validation gate, fail-closed** — completeness, uniqueness, validity, consistency, and the reduced-overs axis (`04` §T5); a failing run deletes the candidate file and the previous artifact stays published | Including the ISO-8601 assertion: a lexical date filter against the info files' slash format returns **517 of 577** matches, silently dropping the entire 2016 season **[M]**. The fifth axis exists because 34 of 46 D/L innings are bowled under 20 overs, so `phase` would label 2,653 deliveries `'powerplay'` that were not one — the bug class this schema exists to kill, inside the semantic layer itself |
| F3 | **Star schema whose derived columns are the semantic layer** — one fact table, six dimensions, five materialised rollups (0.88 ms vs 116.9 ms as views) | This is the fix for the wrong-cricket defect |
| F4 | **Lexical entity resolution** — 40/40 top-1 on the gold set at zero embedding calls, and it fails legibly: 2–3 candidates become a disambiguation question | A cosine score of 0.83 cannot ask a question |
| F5 | **Retrieval of NL→SQL pairs only** (120–180 documents, hybrid dense + lexical, RRF at `doc_id`, k=4); the whole 14-table schema plus a **trimmed ~1,700-token** block of glossary, table docs and coverage notes are **stuffed** | The whole schema renders at **981 tok** — *less* than today's 5-table selection at **983** **[M]** — so deleting the table-selection stage removes one chat call and one embed call *and* leaves nothing silently omitted. The stuffed block is trimmed from ~5,340 tok because the provider's ~8,000-token minute has to hold the prompt **and** a repair: stuffing is now budgeted, not unlimited |
| F6 | **Frozen 80-question gold set with gold result rows**, partitioned P1 era-invariant (40) / P2 newly answerable (20) / P3 honesty (20), scored in CI on no-regression | The first honest accuracy number this project will have |
| F7 | **`'Unknown'` lookup rows, never NULL**, with `attr_source` and coverage notes in every prompt | A dimension `INNER JOIN` on NULL silently deletes the population from the answer |

### 6.2 Technology

Unchanged where it works: the four-layer SQL guard, `llm.py`, every endpoint and Pydantic schema, and
the frontend boundary. The retrieval index stays **out of** the LLM-facing database (FTS5 in a
separate file behind a separate connection), because the shipped authorizer denies `MATCH` by design
and that decision is not being reversed. The artifact ships as a committed **8.91 MB gzip** (39.53 MB
raw), gunzipped in the Docker build — no build-time network, no runtime download.

### 6.3 Assumptions and open questions

| | Item | Status |
|---|---|---|
| A1 | The 0.1-CPU penalty is **~10×** | **Assumed, never measured.** Cheapest unknown to close. At ~3× the rejected compatibility path becomes attractive again |
| A2 | One verified NL→SQL pair takes ~2 hours to author | Unmeasured. Above that, 120–180 pairs is a quarter, not a phase, and a staged 40-pair corpus wins |
| A3 | ≥85% at ≥70% coverage is the right gate | **Open question for the user.** Higher coverage, lower accuracy is a defensible alternative |
| A4 | The `cricketdata` CRAN `player_meta` snapshot may be used | **Blocking fr-7 and nothing else.** ESPN-derived, author declines to relicense. Recommended for a portfolio deployment with attribution; hand-curated CSV if there is commercial intent. A "yes" starts with **SPK-1**, the gated `pyreadr`-on-3.12 reader spike — it is a scheduled task now rather than unestimated work |
| A5 | Committing ~9 MB per refresh (~85 MB over 5 years) is acceptable | Open; the alternative is a GitHub Release asset from day one |
| A6 | Narrative/recall questions are wanted at all | Open. Decides whether the card corpus is deferred or dropped |
| A7 | The beachhead exists (K5), provenance creates publishability (K3), and a T+24h window serves the job (K2) | **Untested by anyone.** Out of this initiative's scope; accuracy is the precondition for testing them, not a substitute |

---

## 7. How this de-risks K1 and K4

| Risk | What the product analysis said | What this initiative changes |
|---|---|---|
| **K1** — "Cricsheet migration is the cheap 2-week data fix" | *Partly disproven.* Cricsheet carries no bowler type, bowling arm or batter handedness; migration invalidates schema-bound few-shots | **We stop pretending it is cheap.** The plan takes the **6–10 week** range, and names the long pole correctly: the corpus, not the ETL (which loads in 1.2 s). The attribute gap is **measured, not assumed** — the claimed 469/469 port has a real ceiling of **461 of 964 players**, delivery-weighted batting-hand coverage of **77.9% overall but 59.1% post-2016**, and an independent appearance-count audit found **3 of 461 ported rows wrong**, including a silent false attribution that collision detection could not catch. So the gap becomes a **typed `'Unknown'` row scored as a correct refusal** (F7, P3), and matchup questions (fr-7) are isolated as a stretch goal behind **one licence decision (A4) that blocks nothing else** |
| **K4** — "≥90% correct / ≤2% confidently wrong is the right gate" | *Suspect.* Above BIRD's top published score, on a self-authored eval, and refusals have no denominator — so refusing half the questions still reports 90%+ | **The gate is replaced with the coverage-capped metric K4's own kill criterion prescribes**: ≥85% correct **at ≥70% coverage**, ≤2% confidently wrong, refusal rate in the headline (KR1, KR2). Scoring is **result-row exact match**, not SQL similarity. Retrieval recall@4, entity-resolution top-1, and accuracy with/without the glossary are scored **separately**, so the headline number is attributable rather than a single opaque figure. The one piece of K4 that was open is now **scheduled rather than asserted**: its stated test — **two annotators, 30 questions, agreement ≥90%** — is **EVAL-10**, and `EVAL-6` (the freeze) depends on it, so the set cannot be frozen before the test has run or been explicitly waived in writing. Two halves of it remain **owner actions** and no task can do them: naming one eval owner, and funding the second annotator (`04` §T8). If the answer is "no second annotator", EVAL-10's output is a dated waiver recording that the gate rests on G-1's single-lead re-derivation — which is a defensible choice and an indefensible silence |

---

## 8. Release

Each slice reverts alone. Relative timeframes; the total is DATA-5's **6–10 weeks**, not 2.

| Slice | Contents | Size | Why here |
|---|---|---|---|
| **0** | Stand up CI. Derive the coverage window from `MIN/MAX(match date)` and fix the four hand-written strings **and** the four test files that pin the wrong claim | days | Every other gate needs a runner. The coverage fix is the cheapest item in the plan and a day-one visible win |
| **1** | Freeze the 80-question gold set **against the current database**, with gold SQL and gold result rows. Run K4's annotator-agreement test first — **EVAL-10**, which `EVAL-6` depends on. Build the prediction runner (**EVAL-9**) in the same slice: without it every later "accuracy" number is a gold-SQL run with no model in the loop | ~1 week | Produces the first reproducible baseline — a **data-parity** baseline, to be precise; the first model-in-the-loop number arrives in slice 3's gate. Freezing *after* the change would make the before-number unknowable |
| **2** | ETL + validation gate behind a flag; then swap the database via `WICKETWISE_DB_PATH` | 1–2 weeks | P2 goes from 0%-by-construction to measurable |
| **3** | Prompts: whole schema, glossary, coverage notes | ~1 week | Deletes nothing yet; pure addition, measurable in isolation |
| **4** | Retrieval: lexical resolver, lexical leg, metadata pre-filter — **then** delete table selection | 1–2 weeks | Ordering constraint, not a preference: the deleted stage is currently the only intent classifier the metadata filter needs |
| **5** | Corpus v2 — 120–180 verified NL→SQL pairs, every one executed in CI | weeks; the long pole | The defect this initiative exists to fix lives here |

**Later:** matchup attributes (fr-7, gated on A4) · narrative/recall questions and the card corpus
(gated on A6) · accounts, metering and billing (3–4 unscoped weeks, and not this initiative's job).

**Explicitly not doing:** live or in-play data · scraping ESPNcricinfo, iplt20.com or recursive
crawling of anything (prohibited, blocked, or simply unnecessary — one 6.86 MB zip replaces ~2,487
requests) · Kaggle as a source · writes of any kind · embedding ball-by-ball facts (908 MB of
float32 against a 512 MB box, ~32.5 s/query, and **there is no k for which nearest-neighbour search
equals `GROUP BY`**) · managed vector DBs, ANN, cross-encoders, HyDE or multi-query · LLM-generated
narratives · widening the SQL guard · byte-identical build reproducibility (the contract is row
counts plus per-table checksums over sorted rows).

**Pre-committed stop trigger, carried forward:** if P1 stays flat and P2 lands below 85% after six
focused weeks, the thesis that semantics belong in the schema is wrong — put the effort into the
corpus alone against the existing schema, and say so publicly.
