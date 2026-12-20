# Candidate M — MODEL-FIRST: an analytical star schema plus a semantic layer

Planning artifact. Nothing implemented; no tracked file touched. Numbers marked **[M]** are measured
by throwaway spikes in `/tmp/wicketwise-spike/model-first/` (`scripts/build_modelfirst.py`,
`build_modelfirst_intkeys.py`, `bench_modelfirst.py`), run with `python -I`, offline, no API key.
Timings are Apple M4 Pro — Render free is 0.1 CPU, so treat them as **ratios, not SLOs** (assume 5–10×).

> **Entity counts superseded.** This candidate predates the one-definition-per-entity reconciliation in
> [`../DESIGN.md`](../DESIGN.md) §Identity. The authoritative counts are **812 players** (the squad
> universe — the 964 `registry,people` ids include 148 umpires and match referees), **15 franchises**
> (19 team strings − 4 rename pairs), **36 venues** (from 41 info-file registry names; 42 further
> delivery-row spellings need a reviewed `venues.csv`). Where the text below says 964, 11, 45 or
> "60 → 36 in the registry", read §Identity instead. The candidate is kept unedited as a record of the
> alternative that was weighed.

## Thesis

The accuracy problem is a **modelling** problem, not a data-volume problem. Today the LLM must
rediscover cricket semantics in every prompt: that wides are not balls faced, that `Ball_Id` counts
re-bowls, that `Batsman_Scored` silently has no row for 3,493 wides. Move those semantics **into the
schema** as typed, pre-computed columns, keep the whole schema small enough to stuff into every prompt,
and text-to-SQL collapses from "derive cricket from a Kaggle export" to "sum columns whose names say
what they mean".

The migration cost usually quoted against this is already sunk: all 55 SQL bodies target the legacy
schema and the RAG-7 gate forces a rewrite whichever target we pick. **Pay once, for a schema worth
keeping.**

---

## 1. Ingestion — which files, and why

| Source | Used for | Why |
|---|---|---|
| `all_matches.csv` (45.5 MB, 295,732 rows) | the `delivery` fact | Measured identical to the union of the 1,243 per-match CSVs (same sorted SHA-256, same row order, zero count deltas). One streaming pass beats 1,243 file opens. |
| 1,243 `<id>_info.csv` (3.5 MB) | `match`, `innings`, registries, squads | **No alternative exists.** Toss, city, winner, margin, outcome/method/eliminator, player-of-match, umpires, DLS target, super-over markers, 27,909 squad rows and the only stable ids (964 people, 36 venues) live nowhere else. |
| `people.csv` | `key_cricinfo` per player | 100% of the 964 IPL ids carry one — the join key for §4 enrichment. |
| per-match `<id>.csv` | **nothing** | Redundant: the 351,486-byte delta is exactly 1,242 repeated headers. |
| `ipl_json.zip` | fallback parser only | Cricsheet calls CSV "an experiment"; JSON is canonical. Keep the reader behind one interface so a format switch is a parser swap. |

**Incremental refresh.** `HEAD` the zip, compare `Last-Modified` + `ETag` against a stored manifest;
304 ⇒ stop (one request instead of 6.9 MB). On change, diff `match_id` sets: new ids appended, changed
ids deleted-and-reinserted in one transaction. `people.csv` refreshes independently (Dec 16 vs Nov 3
**[M]**). No SLA is published, so detection is by hash, never by calendar.

## 2. The build pipeline

`extract → stage → transform → load → validate → publish`, one committed script
(`python_backend/etl/build_db.py`), **never** running inside the web process.

1. **extract** — verify the zip's SHA-256 against the manifest; expand into a scratch dir.
2. **stage** — one `csv.reader` generator per source; nothing materialised into a list. Peak RSS
   **36.0 MB streaming [M]** versus **485 MB** materialising, which does not fit 512 MB at all.
3. **transform** — pure functions: season label → `season_year` (`2007/08`→2008, `2009/10`→2010,
   `2020/21`→2020); over/ball split; `phase` from `over_no`; the derived flags of §3.
4. **load** — `executemany` into a **new file**; 295,732 rows in **1.2 s [M]**.
5. **validate** — the §6 gate; a failure deletes the candidate file and exits non-zero.
6. **publish** — `os.replace()` onto the target path (atomic within a filesystem), then `gzip -9`.

**Idempotency.** Same inputs ⇒ same content. File bytes are *not* promised (SQLite page layout varies
by version), so the manifest records **row counts plus a per-table checksum over sorted rows** and CI
asserts on those, not on the file hash.

**Where it runs, how it ships.** Locally or in GitHub Actions — a 1.2 s load needs no infrastructure.
The artifact is **`python_backend/data/wicketwise.db.gz`, committed in-tree (8.91 MB [M])**, gunzipped
in the Dockerfile build stage. The raw 39.5 MB file would add 39.5 MB of undeltifiable blob per refresh
(DATA-1's own revisit trigger); the gz costs ~9 MB, 1–2 refreshes a year, with no LFS, no build-time
network and no runtime download on a box that sleeps every 15 minutes. A GitHub Release asset is the
fallback if growth bites.

## 3. Schema (DDL sketch) and the few-shot rewrite

Star shape: one fact, six dimensions, five materialised aggregates.

```sql
CREATE TABLE delivery (                -- 295,732 rows; derived columns ARE the semantic layer
  match_id, innings_no, over_no,       -- over_no 0-based, as Cricsheet
  ball_in_over,                        -- counts re-bowls  (Cricsheet `ball`)
  legal_ball_in_over,                  -- 1..6             (Cricsheet `actual_delivery`)
  phase TEXT NOT NULL,                 -- 'powerplay' | 'middle' | 'death'
  striker_id, non_striker_id, bowler_id, batting_team_id, bowling_team_id,
  runs_off_bat, extras, wides, noballs, byes, legbyes, penalty,
  is_legal_ball,            -- 0 for wide/no-ball
  is_ball_faced,            -- 0 for wides only → the strike-rate denominator
  runs_conceded_by_bowler,  -- bat + wides + noballs + penalty → economy numerator
  is_four, is_six, is_dot, wicket_kind, player_out_id,
  is_bowler_wicket,         -- excludes run out / retired / obstructing
  fielder1_id, fielder2_id, fielder3_id,
  PRIMARY KEY (match_id, innings_no, over_no, ball_in_over)
) WITHOUT ROWID;

player(player_id PK, cricsheet_id UNIQUE, scorecard_name, full_name, batting_hand,
       bowling_arm, bowling_kind, birth_date, key_cricinfo, attr_source)
player_alias(alias, player_id, alias_kind)        franchise(franchise_id PK, name, short_name)
team_name(team_name PK, franchise_id, first_season, last_season)  -- 19 strings → 11 franchises
venue(venue_id PK, venue_name, city)   venue_name(raw_name PK, venue_id)  -- 60 → 36
match(match_id PK, season_year, season_label, start_date, venue_id, team1_id, team2_id,
      toss_winner_id, toss_decision, winner_id, result_kind, win_margin, win_by, method,
      player_of_match_id, target_runs, target_overs, match_number, had_super_over)
innings(match_id, innings_no PK, batting_team_id, bowling_team_id, is_super_over)
agg_batting_innings 18,842 | agg_bowling_innings 14,734 | agg_innings_total 2,514
agg_batting_player_season 6,167 | agg_bowling_player_season 5,470   (both by phase)
```

Measured build **[M]**:

| Stage | Size | Note |
|---|---|---|
| base, PK only | **16.83 MB** | derived flag columns cost ~1.8 MB over a plain port |
| + 10 indexes | **37.87 MB** | every `delivery` index costs 2.7–4.8 MB; dimension indexes are free |
| + 5 rollups | **39.53 MB** | +1.12 MB |
| gzip −9 | **8.91 MB** | the committed artifact |

Two decisions settled by measurement: **integer surrogate player keys with `cricsheet_id` kept as a
natural key** (38.41 MB vs **49.82 MB** for text ids — 23% **[M]**), and **materialised aggregates, not
SQL views** (views cost 0 bytes but 0 speed: `v_batting_innings` 112.8 ms vs materialised **0.92 ms**,
123× **[M]**; at a 10× CPU penalty the view breaches the 2,000 ms watchdog).

| Query | raw fact | rollup |
|---|---:|---:|
| Top-10 run scorers, all time | 83.0 ms | **0.4 ms** |
| Death-over economy since 2020, min 300 balls | 22.0 ms | **0.2 ms** |
| Highest individual innings | 112.8 ms | **0.92 ms** |
| Batter-vs-bowler strike rate (index seek) | 1.7 ms | — |

**Few-shot rewrite.** 58 examples collapse to 35 distinct SQL bodies (27 are 4 templates with names
substituted). Target **120–180 pairs**, authored *against the new schema* and bucketed: 25 batting, 25
bowling, 20 phase/venue/season, 15 matchup (needs §4), 15 match/result, 10 super-over & DLS edge cases,
10 top-N with `LIMIT` and window functions (the current corpus has **zero** of either), plus
`duplicate_of` dedup. Every pair must execute (RAG-7 kept) **and** return a row-count the author
asserts. Expect each new pair to be ~40% shorter than the legacy average of 1,695 chars, because
`SUM(is_ball_faced)` replaces a `LEFT JOIN Batsman_Scored` + `CASE` chain.

## 4. Identity and aliases

- **Players:** the `registry,people` id is the primary key — 967 names → 964 ids, **0** name→multi-id,
  100% resolvable in `people.csv`. `player_alias` carries the scorecard form, the full name and a
  hand-written nickname row for the ~20 most-asked players. Resolution is **lexical, not vector**:
  initials-as-prefix plus an appearance-count prior scored **40/40 top-1** on the gold set at zero
  embedding calls, and fails legibly (a 2–3 candidate set is a disambiguation question).
- **Franchises:** no registry exists, so the ETL owns it — 19 strings → 11 franchises in a curated
  table with `first_season`/`last_season`, from uncopyrightable facts. Deccan Chargers and Sunrisers
  Hyderabad stay distinct; Rising Pune Supergiant(s) collapse.
- **Venues:** the `registry,venues` id is the only stable key — 60 delivery strings → 36 ids, and
  **845/1,243 matches (68%)** disagree between their delivery rows and their own info file. The
  delivery `venue` column is therefore **dropped**; venue comes from `match.venue_id` alone.
- **Attributes (risk K1):** Cricsheet has no handedness or bowling style. Two tiers: (a) port the
  legacy DB's `batting_hand` 469/469 and `bowling_skill` 426/469 via `legacy.Match_Id = cricsheet_id+5`
  (verified for all 577) plus a hand-built Cricinfo-id table, since legacy full names match Cricsheet
  initial-forms on only **61/469 (13%)**; (b) `cricketdata`'s CRAN `player_meta.rda` (16,101×11) for
  2017–2026 players, **pending a user decision** (GPL-3 covers the code, not the ESPN-derived data).
  Every row carries `attr_source`, and coverage is stuffed as a note so "no data" is never a "0".

## 5. RAG — what is embedded, and what is not

| Doc type | Count | Treatment |
|---|---:|---|
| NL→SQL pairs (D1) | 120–180 | **The only thing indexed.** 1 pair = 1 chunk, never split; question only in `page_content` (≈23 tok), SQL + tables + intent tags in metadata; optionally 2–3 hand-written paraphrases per pair as extra vectors. |
| Table docs (D2) + glossary (D3) + coverage notes (D5) | 14 + 25–40 + 5–15 | **Always stuffed, never retrieved** (1 table / 1 metric / 1 claim per chunk). 5–13k tok total; retrieving them would spend an `embed_query` round trip to save tokens we already have. |
| Player / franchise / venue aliases (D4) | 812 / 11 / 45 | **SQL dimension tables + lexical resolver.** No vectors. |
| Match / player-season narratives (D6) | 1,243 / 3,343 | **Out of scope.** Derived prose that can contradict the SQL answer; 4,586 vectors ≈ 129 MB RSS and ~4,600 generation calls. |
| Deliveries (D7) | 295,732 | **Never.** §5.1. |

Embedding stays `gemini-embedding-001` @768 dims (one vendor, one key, task-type asymmetry already
right). Index stays `InMemoryVectorStore` + the content-fingerprint disk dump: ~290 docs ≈ 8 MB RSS /
6 MB dump, well under the ~1,500-vector ceiling where a float32 `.npy` matrix (7× smaller, 140–550×
faster) becomes necessary. Cache split per corpus so one new glossary line does not re-embed the pairs.

**Retrieval:** hybrid over D1 only — dense ⊕ a stdlib char-trigram/BM25 leg, RRF-fused at document id,
then a metadata filter on intent tags, k=4. Dense alone blurs the discriminating tokens (`death overs`,
`super over`, `2016`, `vs`); lexical alone misses paraphrase. No cross-encoder (no model fits 512 MB),
no LLM rerank, no HyDE/multi-query (each adds a call — the binding constraint).

**Prompt assembly and budget.** One `sql_generation` prompt = whole schema + glossary + coverage + k=4
examples. **The whole 14-table schema renders at 981 tokens [M]** (legacy: 2,021 tok for 22 tables;
core 6 tables 730 tok). Because the entire schema fits, **the table-selection agent is deleted** — the
step that costs a chat call, an embed call and 440 tok, and whose failure mode is silently omitting the
table the SQL then references.

| Endpoint | Chat calls now → after | Embed calls now → after |
|---|---|---|
| `/query` | 3–5 → **2–4** | 2 → **1** |
| `/summary`, `/what-if` | 4–6 → **3–5** | 2 → **1** |
| `/h2h` | 5–9 → **3–7** | 4 → **2** |

### 5.1 Why ball-by-ball facts stay in SQL

1. **Arithmetic, not recall.** "Economy in the death overs since 2020" needs *all* matching
   deliveries; top-k returns the *most similar*. There is no k that equals `GROUP BY`.
2. **Memory.** 295,732 × 768 × 4 B = **908 MB** of float32 — 1.8× the whole instance; ~8 GB in
   `InMemoryVectorStore`'s Python-float form. The same facts are 39.5 MB of mmap'd SQLite.
3. **Latency.** Brute-force cosine at ~11 µs/doc ⇒ ~3.3 s per query over 296k docs before the 0.1-CPU
   penalty; the indexed aggregate is 0.2–0.9 ms **[M]**.
4. **Exactness is the product**, and **freshness**: new rows re-ingest in 1.2 s, whereas a vector index
   must be re-embedded, with a disagreement window in between.

The honest counter-case — "find matches like the 2019 final" — needs narratives (D6), a *second*
product rather than a better implementation of this one. Revisit after the accuracy gate passes.

## 6. Evaluation and data quality

**Data-quality gate (ETL, blocking).** One assertion each for completeness, uniqueness, validity and
consistency: 295,732 delivery rows / 1,243 matches; every striker, bowler and dismissed id resolves in
`player`; `SUM(runs_off_bat+extras)` = 401,738; 16 matches with `innings_no > 2`, 9 no-results, 23 D/L,
2 penalty deliveries, 29 `non_boundary`; all 60 raw venue strings map to one of 36 ids and all 19 team
strings to a franchise; and the **2008–2016 cross-check against the legacy DB** (577 matches, 6,727
wickets, 7,469 extras, deliveries within +8, runs within +53). Runs in CI on the committed `.gz`.

**Answer eval.** Freeze **80 questions** with gold SQL *and* gold result rows before any change (the
43% baseline is unreproducible). Score **result-row exact match**, plus refusal and confidently-wrong
rates at a stated coverage — K4 restated as "≥85% correct at ≥70% coverage, ≤2% confidently wrong",
because refusals have no denominator today. 20 of the 80 are **post-2016** questions unanswerable now:
that subset is the only honest proof that more data → better answers (0% → target ≥85%). Retrieval
recall@4 and accuracy with/without the stuffed glossary are scored separately, so the schema's
contribution is distinguishable from retrieval's. CI gates on no-regression, not on an absolute.

## 7. Capacity

| Item | Budget |
|---|---|
| Python + FastAPI + LangChain + google-genai | 150–250 MB |
| SQLite pages touched by a rollup query | a few MB (file is 39.5 MB, mmap'd not resident) |
| Vector index RSS + `/tmp` dump (tmpfs = RAM) | ~8 MB + ~6 MB |
| Peak during index `load()` (JSON text + parsed floats) | ~15 MB |
| **Total** | **~200–290 MB of 512 MB** |

ETL never runs on Render. Gemini free tier: fewer calls per question than today (§5), 2–3 batched
embedding requests for a cold index build, pre-warmed at image build.

## 8. Failure modes

| Failure | Mitigation |
|---|---|
| Upstream format change (CSV is "an experiment") | Parser behind one interface; the gate fails the build and the old `.db` stays published |
| Season label read as a year (`2010` returns nothing) | `season_year` derived in ETL, `season_label` kept for display, both asserted in the gate |
| Few-shot corpus drifts from the schema | RAG-7 execute-every-example gate in CI; corpus `version` bumped to 2 so an old file fails loudly |
| Model invents a column | Whole schema in-prompt + repair loop; unknown-column errors logged as an eval signal |
| Attribute gaps answered as "0" | `attr_source` + coverage notes stuffed every prompt; refusals counted in the metric |
| Rollup disagrees with the fact | Rebuilt in the same transaction; the gate asserts rollup totals equal fact totals |
| Repo bloat from refreshes | Commit the 8.91 MB `.gz`; escalate to a Release asset if it bites |
| 2,000 ms watchdog on 0.1 CPU | Rollups put the common questions at 0.2–0.9 ms; raw-fact scans are the fallback, not the path |

## 9. Effort (small tasks, ≤½ day each)

Phase A ETL (8): zip verify+manifest · info-file reader · delivery streamer · dimension builders ·
franchise/venue curated maps · load+atomic publish · validation gate · gzip+CI job.
Phase B identity (4): lexical resolver · alias tables · legacy attribute port · `attr_source` + coverage notes.
Phase C prompts & retrieval (6): delete table-selection · stuff schema+glossary+coverage · hybrid RRF leg ·
corpus v2 loader · rewrite 120–180 pairs (the long pole, ~4 tasks) · index cache split.
Phase D eval (4): 80-question gold set · runner + metrics · CI gate · baseline report.
Phase E ship (3): Dockerfile gunzip stage · frontend coverage/attribution · rollback switch.
**≈25 tasks, 5–7 weeks solo** — consistent with DATA-5's 6–10 week semantic-layer estimate.

## 10. What changes

**`python_backend/`** — new `etl/` package and `data/wicketwise.db.gz`; `agents/dataset_selection.py`
and `data/table_selection_examples.json` **deleted**; `text_to_sql.py` prompt rewritten (hard-coded
"2008 to 2016" removed, schema + glossary slots added); `result_formatting.py` no-rows text fixed;
`schema_context.py` gains a static column-semantics overlay; `examples.py` corpus version 2;
`index_store.py` per-corpus cache split; `main.py` loses a pipeline stage. Reused unchanged: `db.py`
(four-layer SQL guard, row cap, watchdog), `llm.py`, `errors.py`, `deps.py`.

**`src/`** — "2008–2016" → "2008–2026" wherever it appears, season selectors sourced from the API, an
ODC-By footer line ("Contains information from Cricsheet…"), and a disambiguation control for a 2–3
candidate player set. No structural change; the server actions and Zod boundary already match.

## 11. Rollback and migration

The new DB is a **new file**; `WICKETWISE_DB_PATH` selects it. Keep the legacy `wicketwise.db` tracked
for one release — rollback is one env var and a redeploy, with no schema migration because nothing is
migrated in place. The corpus version bump means a rolled-back binary refuses the v2 corpus rather than
feeding it legacy-schema examples. Cut over behind the eval gate: the new stack must beat the legacy
baseline on the 60 pre-2017 questions *before* the 20 post-2016 questions count.

## Rejected

- **Mechanical port of the Kaggle schema** — keeps 3,493 missing-wide rows, one-extra-per-ball and one-fielder dismissals; the corpus rewrite is owed anyway.
- **Denormalised wide table** — 78.6 MB vs 37.9 MB, and names in the fact re-import the 60-venue / 19-team ambiguity.
- **SQL views instead of materialised aggregates** — 0 bytes, 0 speed (112.8 ms vs 0.92 ms).
- **Cricsheet text ids as fact foreign keys** — 49.82 MB vs 38.41 MB for no gain; kept as a natural key column.
- **Per-match delivery CSVs** — 1,243 files measured identical to the combined one.
- **Scraping ESPNcricinfo / iplt20.com / recursive crawling** — ToU bars automated extraction for AI tooling and derivative works; bulk zips make crawling pointless anyway.
- **Embedding deliveries or narratives** — 908 MB, and ~4,600 generation calls respectively.
- **Managed vector DB / ANN (Chroma, Pinecone, faiss)** — 290 documents; brute force is 1.4 ms.
- **Local embedding model** — the torch wheel alone exceeds 512 MB.
- **Postgres / DuckDB** — no free managed Postgres without a card; read-only SQLite in-image already fits at 39.5 MB.
- **Runtime DB download or build-at-image-time from upstream** — network dependency and non-determinism on a box that sleeps every 15 minutes.
- **Keeping table selection** — the whole schema is 981 tok; the agent costs a call, a round trip and a failure mode to save nothing.
