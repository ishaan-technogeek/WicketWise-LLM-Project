# Candidate C — COMPATIBILITY-FIRST: rebuild the legacy schema from Cricsheet

Planning artifact; no tracked file changed. **[spike]** numbers come from
`/tmp/wicketwise-spike/scripts/compat_rebuild.py` and `compat_parity.py` (throwaway, `python -I`,
offline). Others cite `docs/research/{data-profile,data-sources,retrieval}.md`.

> **Entity counts superseded.** This candidate predates the one-definition-per-entity reconciliation in
> [`../DESIGN.md`](../DESIGN.md) §Identity. The authoritative counts are **812 players** (the squad
> universe — the 964 `registry,people` ids include 148 umpires and match referees), **15 franchises**
> (19 team strings − 4 rename pairs), **36 venues** (from 41 info-file registry names; 42 further
> delivery-row spellings need a reviewed `venues.csv`). Where the text below says 964, 11, 45 or
> "60 → 36 in the registry", read §Identity instead. The candidate is kept unedited as a record of the
> alternative that was weighed.

## 0. Thesis, and the contract it rests on

Keep the 22 legacy table names, the 90 column names and the composite key
`(Match_Id, Over_Id, Ball_Id, Innings_No)`; repoint them at Cricsheet. The 58 few-shot SQL bodies —
the largest hidden migration cost in this project (`retrieval.md` §1.6) — survive untouched, and the
risk drops from "rewrite 55 exemplars against an unproven schema" to "load 3.6× more rows behind the
same names". The compatibility surface, measured across every example body:

| Surface | Measured |
|---|---|
| Numeric id literals (`Match_Id = 335987`) | **0** — surrogate keys may be renumbered freely |
| Year literals (`Season_Year = 2016`) | **0** — `Season_Year` is only `SELECT`/`GROUP BY`ed |
| Entity literals | **31**: 19 player *full names*, 10 team names, `'run out'`, `'-'` |
| Those 19 names in legacy `Player` / 10 team strings verbatim in Cricsheet | 19/19 / 10/10 (B.3) |

So the contract is narrow: table names, column names, join keys, `Player_Name` in full-name form,
`Team_Name` verbatim. Everything else is free.

**Proof [spike].** I rebuilt that schema from Cricsheet (1,243 matches, 295,732 deliveries) and ran
all 58 bodies verbatim:

| Check | Legacy | Rebuilt |
|---|---|---|
| Corpus bodies executing without error | 58/58 | **58/58** |
| `ts-010` Zaheer Khan, 10 columns, clamped ≤2016-05-29 | 88 / 2030 / 2383 / 107 / 7.04 … | **identical, all 10** |
| `ts-001` Kohli ≤2016: runs / balls / 4s / 6s | 4105 / 3165 / 360 / 148 | 4115 / 3153 / 361 / 149 |
| `ts-001` Kohli, full range | 4105 | **9346** |
| `ts-010` Bumrah wickets, full range | 30 | **208** |

The clamped deltas (+0.24% runs, −0.38% balls) are the 8 deliveries and 53 runs Cricsheet has and
Kaggle lost (B.5): the rebuild is *more* correct, not differently correct. The full-range rows are
the product.

## 1. Ingestion — which files, and why

**Both representations, for different tables.** `all_matches.csv` and the 1,243 per-match delivery
CSVs are content-identical — 295,732 rows each, identical sorted SHA-256 `35eccfc3…`, identical row
order, one header variant (A.1). The per-match ball files add nothing and cost 1,243 opens, so
deliveries come from one streaming pass over `all_matches.csv`. The 1,243 `_info.csv` files are
**mandatory**: toss, winner, margin, outcome/method/eliminator, player-of-match, umpires, city, DLS
target, super-over markers, 27,909 squad rows, and the archive's **only stable ids** (964 people,
36 venues) exist nowhere else. JSON/YAML rejected: same facts, ~5× bytes, extra parser.

**Refresh.** Conditional `GET` with `If-Modified-Since` per artifact; the zip and `people.csv`
version independently (measured six weeks apart). On change, diff by Cricsheet `match_id` — new ids
append, changed ids (SHA-256 per `_info.csv`) replace that match's rows, cheap because every
ball-level row is keyed by `Match_Id`. A full rebuild is 6.8 s **[spike]**, so incremental is an
optimisation; tracking ids is for provenance.

## 2. Build pipeline

| Stage | What happens | Idempotency / validation |
|---|---|---|
| Extract | `GET` zip + `people.csv` into an empty dir; record URL, `Last-Modified`, bytes, SHA-256 | unchanged `Last-Modified` ⇒ no-op |
| Stage | unzip; parse 1,243 `_info.csv` into dimensions (0.30 s **[spike]**) | assert 1,243 files, `version=2.4.0`, 964 registry ids |
| Transform | deterministic ids: players by registry id, teams/cities by name, seasons by first date | same bytes ⇒ byte-identical DB; no timestamps, no `AUTOINCREMENT` |
| Load | generator → `executemany`, `journal_mode=off` (1.82 s **[spike]**) | `INSERT OR IGNORE` absorbs the 4 seven-legal-ball anomalies |
| Validate | ~30 assertions (§6) + the 577-match parity harness | non-zero exit aborts before publish |
| Publish | `VACUUM`, `ANALYZE`, 7 indexes (0.33 s), write `.new`, `os.replace()` | atomic swap; the live process keeps its inode until restart |

**Runs as a local/CI script, never at container start**, and the built file is committed — what
`DATA-1` already decided for the 12 MB legacy file. Size **[spike]**: 26.93 MB without indexes,
**37.84 MB with 7**, 12.08 MB gzipped. A 38 MB blob *replaces* 12.8 MB and changes ~3×/year; the
alternatives are worse — a build-time download makes every deploy depend on cricsheet.org, a release
artifact adds fetch-and-verify to a cold start on a box that sleeps after 15 minutes. Commit
index-free (26.93 MB) and build the 7 indexes in the Docker layer (0.33 s): index bytes are derived.

## 3. Schema (DDL sketch) — legacy names, corrected bodies

Identical to the current DDL except as noted; four columns **added** (additive is compat-safe — the
corpus never does `SELECT *`).

```
Ball_by_Ball (Match_Id, Over_Id, Ball_Id, Innings_No) PK   -- Over_Id = cricsheet over + 1
    Team_Batting/Team_Bowling→Team, Striker_Batting_Position,  -- Ball_Id = cricsheet `ball` seq
    Striker/Non_Striker/Bowler→Player                      --           (counts re-bowls)
  + Legal_Ball_Id                                          -- NEW: `actual_delivery`, legal ball 1..6
Batsman_Scored (same 4-col PK) Runs_Scored                 -- row omitted iff wides>0 → 285,856 rows
Extra_Runs     (same 4-col PK) Extra_Type_Id→Extra_Type, Extra_Runs
Wicket_Taken   (same 4-col PK) Player_Out→Player, Kind_Out→Out_Type, Fielders→Player
Match (Match_Id PK) Team_1, Team_2, Match_Date, Season_Id, Venue_Id, Toss_Winner, Toss_Decide,
      Win_Type, Win_Margin, Outcome_type, Match_Winner, Man_of_the_Match
    + Cricsheet_Match_Id                                   -- NEW: provenance; Match_Id = cricsheet+5
Player (Player_Id PK) Player_Name, DOB, Batting_hand→Batting_Style,
       Bowling_skill→Bowling_Style, Country_Name→Country
    + Cricsheet_Id, Scorecard_Name                         -- NEW: 'V Kohli' beside 'Virat Kohli'
Player_Match (Match_Id, Player_Id) PK, Role_Id→Rolee, Team_Id→Team
Season (Season_Id PK) Season_Year, Man_of_the_Series, Orange_Cap, Purple_Cap
13 lookup/dimension tables (Team, Venue, City, Country, …)  -- shape unchanged
```

Three measured decisions:

1. **`Match_Id = cricsheet_id + 5`** — the offset is `+5` for all 577 overlapping matches (B.5), so
   every legacy id keeps its meaning. No SQL depends on it; it buys traceability for free.
2. **Reproduce the `Batsman_Scored` wides quirk, because it is correct.** Legacy omits a row for
   3,493 wides and 45 examples `JOIN` it to count balls faced — and omitting wides *is* the official
   balls-faced denominator. The ETL makes the rule total (omit iff `wides>0` → 285,856 =
   295,732 − 9,876 **[spike]**): correct cricket, and a ≤660-row deviation from legacy's inconsistent
   application that the parity harness reports rather than hides.
3. **Declare only real foreign keys.** Kaggle declares 35 junk self-referential FKs that dominate the
   prompt. Through the repo's own `schema_context.render()` on the standard 5-table set **[spike]**:
   legacy **3,933 chars / 983 tok** → correct-FK rebuild **2,540 / 635 tok** (−35%), cutting
   `sql_repair` to ~700 tok for free.

**Corpus: keep 58 of 58, patch 16 under eval gate.** Two bounded patches, each shipped only if the
eval says it helps: (a) push `WHERE Player_Name = …` into the CTEs of the two career-summary bodies —
identical result, **475 ms → 170 ms [spike]**, and those bodies are 16 of 58 examples;
(b) `COUNT(wt.Player_Out)` credits bowlers with run-outs, a real bug for a 7-example patch. Add ~30
examples for what the new data enables: post-2016 seasons, super overs, `Legal_Ball_Id` economy,
`LIMIT` top-N (the corpus teaches **zero** `LIMIT` and zero window functions).

## 4. Identity, aliases, enrichment

**Players** key on the Cricsheet registry id (964 people, 967 name strings, 0 name→multi-id).
`Player_Name` keeps the **full-name** form the corpus and the UI placeholders already use;
`Scorecard_Name` holds `V Kohli`. At query time the lexical resolver already validated at **40/40
top-1** (`retrieval.md` §5) rewrites the user's string to canonical `Player_Name`.

**The attribute port is the honest weak point [spike].** Resolving 469 legacy full names to Cricsheet
scorecard names (surname + initials-as-prefix + appearance prior) reaches **467/469 (99.6%)** — but
produces **6 collisions** (`Rohit Sharma` *and* `Raman Sharma` → `RG Sharma`), so only 461 rows port,
and a silent false attribution is worse than a NULL. Collisions are detectable (two legacy names →
one id) and get a 6-row reviewed override file. K1 coverage lands at **461/964 players;
delivery-weighted batting-hand coverage 77.9% overall — 99.8% pre-2016, 59.1% post-2016 [spike]**.
That leaves 41% of modern deliveries without handedness, so `cricketdata`'s `player_meta` (P3-1:
`key_cricinfo` → `cricinfo_id`, zero ESPN requests) is needed for the modern era — a user decision,
because the data is ESPN-derived. Either way `Batting_hand`/`Bowling_skill` get an `'Unknown'` lookup
*row*, not NULL: 22 of 58 examples `INNER JOIN Country` and 8 join `Batting_Style`, so a NULL would
silently drop the player.

**Franchises and venues** get hand-curated `teams.csv` (19 strings → 11 franchises, 4 rename
boundaries) and `venues.csv` (60 delivery strings → 36 registry ids; the delivery-row venue
disagrees with the match's own info venue in **845/1,243 matches, 68%**), raw strings retained for
audit. `Season_Year` = calendar year of the first match, fixing the `2007/08` / `2009/10` / `2020/21`
trap where `season = 2010` silently returns nothing. `Orange_Cap`/`Purple_Cap` are derived from the
deliveries and validate against reality (2024 Kohli, 2025 Sai Sudharsan) **[spike]**;
`Man_of_the_Series` is not derivable → 19-row curated CSV or NULL.

## 5. RAG — what is embedded, and what is not

The smallest change of any candidate: the corpus survives, so the index does too.

| Document type | Count | Chunking | Destination |
|---|---|---|---|
| D1 NL→SQL pairs | 58 → ~88 | 1 pair = 1 chunk; **embed the question only** (~23 tok), SQL in metadata | hybrid, k=4 |
| D1b table-selection pairs | 56 | same | retrieval, k=4 |
| D2 table/column docs | 22 | 1 table = 1 chunk, never split | **stuffed** |
| D3 glossary (strike rate, economy, death/powerplay, not-outs, super over, DLS) | 25–40 | 1 metric = 1 chunk, formula **plus** its SQL fragment | **stuffed** |
| D5 coverage notes (range now ends 2026-05-31; no bowling style for 503 players) | 5–15 | 1 claim = 1 chunk | **stuffed** |
| Entity cards | — | — | **not embedded** — SQL dimensions + resolver |
| Narratives, deliveries | — | — | **not embedded** |

Model stays `gemini-embedding-001` @ **768 dims**: already configured, already in the cache
fingerprint, `task_type` asymmetry already right. Storage stays `InMemoryVectorStore` — at **28 KB
RSS / 21 KB dump per document** (`retrieval.md` §4.2), 150 documents is 4.2 MB / 3.2 MB, far under
the ~1,500-vector ceiling where a float32 `.npy` matrix (7× smaller, 140–550× faster) earns its
rewrite. Retrieval becomes **hybrid**: dense ⊕ a stdlib char-trigram/BM25 leg, fused by RRF at
document-id level, because the discriminating tokens here are exact and rare (`death overs`,
`super over`, `at Chinnaswamy`) and embeddings blur precisely those. No reranker (none fits 512 MB),
no HyDE, no multi-query — each adds an LLM call, the binding free-tier constraint.

**Prompt assembly:** system role + schema (635 tok, down from 983) + D2/D3/D5 stuffed (3–6k) + k=4
pairs (3,088) + resolved entity hint + question ⇒ `sql_generation` ≈ 7–10k tok, up from 4,336 — and
every added token is schema truth, a metric denominator or a coverage caveat, which beats a 5th and
6th exemplar at ~770 tok each. **Calls per question unchanged** (`/query` 3–5 chat + 2 embed; `/h2h`
5–9 + 4), plus a bounded `embed_query` LRU (512 entries ≈ 1.5 MB).

**Why ball-by-ball facts stay in SQL.** 295,732 × 768 × 4 B = **908 MB** of float32 vectors, 1.8× the
whole Render box (≈8 GB in Python-float form); brute-force cosine at ~11 µs/doc is ~3.3 s/query on a
laptop. And no `k` makes top-k equal `GROUP BY`: "economy in the death overs since 2020" needs *all*
matching rows, and an approximately-retrieved average is a confidently-stated wrong number — the K4
failure exactly. Retrieval teaches the *query*; SQL computes the *answer*.

## 6. Evaluation, and proving "more data → better answers"

Freeze a **70-question gold set** first, with gold SQL **and** gold result rows, scored on
**result-row exact match**:

- **P1 regression (25 q, 2008–2016).** Legacy vs rebuilt, clamped; target identical rows. Every
  residual delta must be attributed to Cricsheet's +8 deliveries / +53 runs, not waved through.
- **P2 newly answerable (30 q, 2017–2026).** Legacy baseline is **0% by construction** — the rows do
  not exist. Rebuilt target ≥80%. That is the improvement proof, and the before-number is unarguable.
- **P3 honesty (15 q: bowling style for a 2026 debutant, Man of the Series).** Correct answer is an
  explicit "not held". Guards the 503 `'Unknown'` players.

Plus recall@k on D1 and an ablation at k ∈ {2,4,6} with and without the glossary. CI gates: ~30 ETL
assertions (row counts, PK uniqueness, no orphan ball-level rows, season-label coverage, every
striker in that match's squad — measured 0 violations), the P1 harness, and `RAG-7`'s rule that every
example SQL must execute. A merge that moves P1 or drops P2 fails.

## 7. Capacity — Render 512 MB / Gemini free tier

| Resource | Number |
|---|---|
| DB file | 37.84 MB with indexes **[spike]**, `mmap`ed not resident |
| ETL peak RSS | 146 MB **[spike]** (my spike materialised one row list); fully streaming is **21.4 MB** vs 485 MB materialised (D.2) — and it runs offline anyway |
| Runtime RSS | 150–250 MB framework + ~4 MB index + page cache |
| Index dumps (tmpfs = RAM) | ~3.2 MB vs a ~40 MB ceiling |
| **Query latency — the real risk** | career-summary body: legacy 165 ms → rebuilt **445–475 ms [spike]** on an M4 Pro, and Render is **0.1 CPU**. **`sql_timeout_ms = 2000` will kill it.** Raise to 8,000–10,000 *and* apply the filter pushdown (→170 ms) |
| LLM calls | unchanged — the binding constraint is untouched |

## 8. Failure modes

| Failure | Mitigation |
|---|---|
| Legacy-name false positive (6 measured) | reviewed override file; harness fails if two legacy names map to one id |
| 503 `'Unknown'` players answered as fact | `'Unknown'` row (not NULL) + D5 note + P3 partition |
| `sql_timeout_ms=2000` kills career queries on 0.1 CPU | raise watchdog; filter pushdown; rollups only if P2 latency still fails |
| 38 MB DB in git history | commit index-free (26.9 MB); build indexes in the image layer |
| Prompt still claims "2008 to 2016" (3 call sites + `db.py` docstring) | derive from `MIN/MAX(Match_Date)` at startup — first task, not last |
| Cricsheet revises a published match | SHA-256 per `_info.csv`; changed ids replace by `Match_Id`; provenance table records it |
| 28 multi-extra deliveries unrepresentable in `Extra_Runs`'s PK | collapse to dominant type, keep summed runs, record the count in D5 |

## 9. Effort (days)

ETL skeleton 1 · info parsing 1 · streaming load 1 · teams/venues curation 1 · attribute port +
review 1 · validation suite 1 · build/publish + Docker index 0.5 · unclamp 0.5 · gold set 2 · parity
harness 1 · D2/D3/D5 authoring 1.5 · stuffing 0.5 · hybrid leg 1 · resolver wiring 1 · +30 examples
1 · corpus patches 1 · attribution 0.25. **≈16 days**; first shippable slice ≈ 7.

## 10. What changes

**`python_backend/`** — new `etl/` package (extract/stage/transform/load/validate/publish) that
nothing at runtime imports; `wicketwise.db` replaced; `agents/text_to_sql.py:59`,
`agents/result_formatting.py:49`, `agents/sql_debugging.py:136`, `db.py:25` lose the hard-coded
range; `config.py` gains `sql_timeout_ms=8000`; new `glossary.py`, `entity_resolution.py`,
`hybrid.py`; `index_store.py` gains per-type cache splitting; `data/` gains `glossary.json`,
`table_docs.json`, `coverage.json`, `teams.csv`, `venues.csv`, `player_overrides.csv`.
**Unchanged: `schema_context.py`, `schema_cleaning.py`, `examples.py`, `deps.py`, `main.py`, every
endpoint and Pydantic schema.**

**`src/`** — effectively nothing: no date-range copy exists in the frontend (checked) and the
placeholders already use full names. The one addition is a licence obligation — the ODC-By line in
the layout footer and README.

## 11. Rollback and migration

Rollback is a `git revert` of one blob plus four string reverts — no schema migration, no index
rebuild, no re-embedding, because the corpus fingerprint is unchanged. No dual-run is needed: every
column name and the API contract are identical, so the file swaps behind a running deploy and is
verified by the P1 harness. Ship order: unclamp the range → ETL + validation behind a flag → swap the
DB → stuff glossary/coverage → hybrid + resolver → corpus patches. Each step reverts alone.

## Rejected

- **Greenfield normalised schema** — invalidates all 55 exemplars; that rewrite *is* the risk.
- **Denormalised wide table (direct `all_matches.csv` load)** — 78.6 MB vs 37.8 MB, no compatibility.
- **Per-match delivery CSVs** — content-identical (same sorted SHA-256), 1,243× the opens.
- **Cricsheet JSON/YAML** — same facts, ~5× bytes, extra parser.
- **ESPNcricinfo / iplt20.com / recursive crawling** — ToU prohibit it; bulk zips make it pointless.
- **Kaggle** — unverifiable here, token-gated, usually repackages Cricsheet.
- **Keeping the 35 junk FKs for "fidelity"** — 348 tok/prompt, and they teach wrong joins.
- **Vectorising deliveries** — 908 MB of float32; top-k ≠ `GROUP BY`.
- **Generated narratives** — 4,586 vectors ≈ 129 MB, ~4,600 calls, and a second source of truth.
- **Managed vector DB / ANN / cross-encoder / HyDE** — unjustified below ~100k vectors, or adds calls.
- **Runtime ETL at container start** — a cold start that also rebuilds 37.8 MB on 0.1 CPU.
- **Pure string similarity for the attribute port** — 6 measured false attributions; `key_cricinfo`
  plus a reviewed override file is the only safe route.
