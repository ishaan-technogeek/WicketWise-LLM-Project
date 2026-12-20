# Candidate design — RETRIEVAL-FIRST

Planning artifact; nothing implemented. **[spike]** numbers come from throwaway scripts in
`/tmp/wicketwise-spike/retrieval-scripts/` (`spike_doc_corpus.py`, `spike_fts5.py`,
`spike_fts5_or.py`), run offline with `python -I`, no key. Others cite `docs/research/`.

> **Entity counts superseded.** This candidate predates the one-definition-per-entity reconciliation in
> [`../DESIGN.md`](../DESIGN.md) §Identity. The authoritative counts are **812 players** (the squad
> universe — the 964 `registry,people` ids include 148 umpires and match referees), **15 franchises**
> (19 team strings − 4 rename pairs), **36 venues** (from 41 info-file registry names; 42 further
> delivery-row spellings need a reviewed `venues.csv`). Where the text below says 964, 11, 45 or
> "60 → 36 in the registry", read §Identity instead. The candidate is kept unedited as a record of the
> alternative that was weighed.

## 0. Thesis

Make retrieval the centre, but make the corpus a **derived view of the database**, not a parallel
knowledge base. One pipeline builds `wicketwise.db`; its last stage projects the loaded tables into
~7,000 deterministic, template-rendered documents (innings cards, player cards, entity/alias cards,
glossary, table docs, coverage notes, NL→SQL pairs), indexes them with **SQLite FTS5 + a float32
vector matrix inside the same file**, and publishes DB and index together by atomic swap. Retrieval is
hybrid (BM25 ⊕ dense, RRF-fused, metadata-filtered) and feeds the SQL generator; the same index
answers narrative questions directly from cards. Because cards are generated from the rows SQL
queries, the "two sources of truth" objection to a rich corpus is closed at the build boundary.

## 1. Ingestion — which files, and refresh

| Input | Use | Why |
|---|---|---|
| `all_matches.csv` (45.5 MB, 295,732 rows) | **Deliveries fact table** | Byte-proven identical to the union of the per-match CSVs: same 27-col header, same rows, same order, identical sorted SHA-256 `35eccfc3…`. One streaming pass beats 1,243 file opens. |
| 1,243 `<id>_info.csv` (3.5 MB) | **Match dimension, squads, officials, registries** | No consolidated equivalent. Toss, city, umpires, DLS method, eliminator, `player_of_match`, `target_runs`, super-over markers and the only stable ids (964 people, 36 venues) exist nowhere else. |
| 1,243 `<id>.csv` | **Unused** | The 351,486-byte delta is 1,242 repeated header lines. |
| `people.csv` (1.2 MB) | Player identity + `key_cricinfo` | 964/964 IPL ids resolve; 100% carry `key_cricinfo`. |
| `ipl_json.zip` | Hedge only | CSV2 is self-declared "an experiment"; a thin parser keeps JSON a swap, not a rewrite. |

**Refresh** is a `HEAD` with `If-Modified-Since` against the stored `Last-Modified` (measured
`ipl_csv2.zip` 2026-11-03, `people.csv` 2026-12-16 — independently versioned). 304 ⇒ stop. On change,
re-ingest **whole**: a rebuild is 0.79 s of load plus ~5 s of rendering **[spike]**, so incremental
per-`match_id` merge logic is unjustified. A partial run is replayable anyway, since `match_id` is the key.

## 2. Build pipeline

```
extract(zip, pinned sha256) → stage(raw CSV → *_raw tables, strings kept)
  → transform(canonical ids, aliases, both ball counters) → load(streaming executemany)
  → validate(assertions, fail closed) → derive(rollups → cards → FTS5 → vectors)
  → publish(atomic rename wicketwise-<buildid>.db → wicketwise.db)
```

- **Determinism.** Every stage is a pure function of (input SHA-256, pipeline version, template
  version); cards are Python templates — **no LLM in the build** — and rows are emitted in sorted key
  order. Embeddings are the only non-local step, content-addressed by `sha256(model‖dims‖doc_text)`,
  so a rebuild re-embeds only changed cards.
- **Memory.** Streaming generator → `executemany`: **21.4 MB peak RSS**; materialising with
  `list(csv.DictReader(...))`: **485 MB** — does not fit Render free. Streaming is not optional.
- **Where it runs.** Locally or in GitHub Actions, never on Render: 0.1 CPU and 500 build-min/month
  cannot absorb a 95 MB extract plus ~70 embedding batches, and a build-time download makes images
  non-reproducible.
- **Shipping.** CI publishes `wicketwise-<date>.db` (≈62 MB, §7) + `SHA256SUMS` as a **GitHub Release
  asset**; the Dockerfile fetches the pinned tag and verifies the checksum. A 62 MB binary whose
  vector BLOBs change wholesale would otherwise add ~62 MB of git history per refresh, and `plan.json`
  already rejected LFS. The legacy 12 MB DB stays in-tree until cutover.

## 3. Schema (DDL sketch)

```sql
deliveries(delivery_id PK, match_id, innings, over_no,
  ball_in_over, legal_ball_in_over,               -- BOTH: they differ on 35,647 rows (12.1%)
  striker_id, non_striker_id, bowler_id, batting_team_id, bowling_team_id,
  runs_off_bat, extras, wides, noballs, byes, legbyes, penalty, non_boundary,
  wicket_type, player_dismissed_id, fielder_1_id..fielder_3_id,
  UNIQUE(match_id, innings, over_no, ball_in_over))
matches(match_id PK, season_label, season_year, start_date, venue_id, city, team1_id, team2_id,
  toss_winner_id, toss_decision, winner_id, win_runs, win_wickets, outcome, method,
  eliminator_id, player_of_match_id, target_runs, target_overs, match_number, is_super_over)
match_players(match_id, player_id, team_id, PK(match_id, player_id))
players(player_id PK /*registry id*/, name, unique_name, key_cricinfo,
  batting_style NULL, bowling_style NULL, dob NULL, country NULL, appearances)
player_alias(alias, player_id)   teams(team_id PK, franchise_id, name, first_season, last_season)
franchises(franchise_id PK, display_name)        team_alias(alias, franchise_id)
venues(venue_id PK /*registry id*/, canonical_name, city)
venue_alias(raw_string, venue_id)  -- 60 raw strings → 36 ids; 845/1,243 matches disagree with their own info file
innings_totals, batting_innings, bowling_innings  -- +1.2 MB; top-10 run scorers 45 ms → 4 ms
docs(doc_id PK, doc_type, body, season_label, venue_id, player_id, team_id, match_id)
doc_fts USING fts5(body, content='docs', content_rowid='rowid')
doc_vec(doc_id PK, vec BLOB)                     -- float32, 3,072 B/row
provenance(artifact, url, last_modified, bytes, sha256, fetched_at, pipeline_version)
```

`season_year` sits beside `season_label` because the labels are strings and three are split-year
(`2007/08`, `2009/10`, `2020/21`): a `season = 2010` filter silently returns nothing. The corpus routes
every date filter through a season handle (`Match.Match_Date` is used by 0 of 58 examples), so that
handle must survive the migration.

**Few-shot corpus: rewrite, don't port.** All 55 SQL bodies target the legacy schema, so Cricsheet
invalidates 100% of them. 27 of 58 (47%) are 4 templates with substituted names — collapse to 4
parameterised exemplars, then author ~150–250 pairs covering what the corpus never taught (zero
`LIMIT`, zero window functions, zero `LIKE`, no top-N idiom). Pairs are tagged (`intent`, `tables`,
`metrics`) so retrieval can filter, and 2–4 hand-written paraphrases per pair are indexed as extra
vectors pointing at the same `doc_id` (+500 vectors ≈ 1.5 MB).

## 4. Identity and aliases

- **Players:** registry id is the PK (967 names → 964 ids; `Arshad Khan (2)` proves names are not safe
  long-term). Resolution is **lexical, not vector**: accent folding, particle-aware surname parsing,
  initials-as-**prefix** matching (`R` ⊂ `RG Sharma`) and an appearance-count prior — measured **40/40
  top-1**, 0 embedding calls, sub-ms, and it fails legibly (a 2–3 candidate set becomes a
  disambiguation question; cosine 0.83 cannot).
- **Franchises:** 19 strings → ~11, hand-curated with rename boundaries (Daredevils→Capitals 2019,
  Kings XI→Punjab Kings 2021, Bangalore→Bengaluru 2024, Supergiant(s)); Deccan ≠ Sunrisers.
- **Venues:** the registry id is the only stable key; 17 of 36 ids carry multiple delivery-row
  spellings. Raw strings are retained so mappings stay auditable.
- **Attributes (K1):** nullable `batting_style`/`bowling_style` from the `cricketdata` `player_meta`
  snapshot (2025-03-24, zero ESPN requests), joined `key_cricinfo`→`cricinfo_id` with `key_cricinfo_2`
  fallback — **pending the user's licence/commercial-intent decision**; fallback is a curated CSV.
  Either way 2026 debutants are NULL, so the coverage card and abstention rule are mandatory.

## 5. RAG — documents, chunking, index, retrieval, prompt

### 5.1 Corpus (all counts **[spike]** unless cited)

| Doc type | Count | tok/doc | Chunking |
|---|---:|---:|---|
| Innings cards (`matchteamvenuedatescore/wkts/overs, top 4 scorers, top 3 bowlers, toss, result, POTM`) | **2,514** | **122** (max 147) | 1 innings = 1 chunk |
| Player-season cards | **3,341** | **32** | 1 player-season = 1 chunk |
| Player career cards (aliases in the body) | **787** | **25** | 1 player = 1 chunk |
| Venue + franchise cards | ~56 | 40–80 | 1 entity = 1 chunk |
| Glossary (strike rate, economy, death/powerplay, impact player, DLS…) each carrying its SQL fragment | 40 | 40–120 | 1 metric = 1 chunk |
| Table/column docs | 12 | 80–150 | 1 table = 1 chunk |
| Coverage notes (no handedness; season labels; impact player 2023+; ends 2026-05-31) | 10 | 80–200 | 1 claim = 1 chunk |
| NL→SQL pairs (+paraphrase vectors) | 250 (+500) | 450 rendered | 1 pair = 1 chunk, question embedded, SQL in metadata |
| **Total** | **≈7,010 docs / 7,510 vectors** | | No overlap anywhere — every chunk is an atomic record |

Rendering the whole card corpus from the raw CSVs takes **4.3 s, 87 MB peak RSS and zero LLM calls
[spike]** — the decisive difference from LLM-written narratives, which would need ~4,600 free-tier
generation calls and could contradict SQL.

### 5.2 Index

`gemini-embedding-001` @ 768 dims, `task_type` asymmetry kept, one vendor, one key.
**Leave `InMemoryVectorStore`:** at a measured 28 KB RSS and 21 KB dump per document, 7,010 docs cost
**196 MB RSS + 147 MB dump**, and the dump lands on Render's tmpfs where loading holds JSON text *and*
parsed floats at once. Instead:

| Leg | Storage | Size | Latency |
|---|---|---|---|
| Dense | `doc_vec` BLOBs → one float32 `numpy` matrix at boot | **23.1 MB** (7,510×768×4) | top-k via `argpartition`, 0.41 ms at 20k docs |
| Lexical | **SQLite FTS5**, same file, `content='docs'` | **0.65 MB index over 5,752 docs [spike]** | bm25 top-8: **0.07 ms conjunctive, 0.36–2.24 ms OR-rewritten [spike]** |

FTS5 is available in the bundled SQLite 3.53.3 **[spike]** — zero new dependencies, zero resident RAM.
Build = ~70 batched embedding requests (batch 100), once, offline.

### 5.3 Query path (LLM calls per question unchanged: 3–5 for `/query`)

0. **Resolve entities** lexically → `player_id`/`franchise_id`/`venue_id`/`season` filters. 0 calls.
1. **Route inside the existing table-selection call**, which also emits `route ∈ {aggregate,
   narrative}`. 0 extra calls.
2. **Retrieve**: 1 `embed_query` (LRU of 512 normalised questions ≈1.5 MB float32 removes the round
   trip on repeats) ⊕ FTS5 BM25 over an **OR-rewritten, stop-worded** query — bare multi-term `MATCH`
   is conjunctive and returned **0 hits on 3 of 5 realistic queries** where the OR rewrite hit **6 of
   6 [spike]**. RRF-fuse at `doc_id` level (no weights), pre-filter by `doc_type` and resolved ids,
   then a deterministic rerank (entity-id match, season match, doc-type prior).
3. **Assemble**: stuffed glossary + table docs + coverage (≈3–6k tok) + k=4 NL→SQL pairs (3,088 tok) +
   schema for the selected tables (875 tok) ≈ **8–10k tok** for `sql_generation`, versus 4,336 today
   and 23,473 if the pair corpus were stuffed whole — retrieval still saves ~19k tokens.
4. **Answer.** `aggregate` → SQL is authoritative (pipeline, repair loop and formatter unchanged).
   `narrative` → answer from k=6 innings cards with cited `match_id`s, every number quoted verbatim
   from a card. Cards project the same rows, so the paths cannot disagree except by build skew, which
   the shared fingerprint detects.

### 5.4 Why ball-by-ball facts stay in SQL

Top-k ≠ `GROUP BY`: "death-overs economy since 2020" needs *all* matching rows, and no k equals an
aggregate — an approximately-retrieved average is a confidently wrong number, which is what the K4
gate exists to catch. Cost: 295,732 delivery documents × 768 × 4 B = **908 MB** of float32 (1.8× the
whole instance; ~8 GB in `InMemoryVectorStore` form), against an indexed SQL aggregate at 30–45 ms
(4 ms with rollups). What gets embedded is the *aggregated projection* — 7,010 docs, 23 MB — which
serves the recall-shaped questions ("which innings was a collapse", "matches like the 2019 final")
that SQL serves badly. That split is the whole design.

## 6. Evaluation

Freeze an **80-question gold set** with gold SQL *and* gold result rows, split **era-invariant
(2008–2016, 40 q)** / **era-new (2017–2026, 40 q)**. Metrics: result-row exact match (primary),
retrieval recall@k against the gold NL→SQL `doc_id`, entity-resolution top-1, **abstention accuracy**
on K1 attribute questions (saying "no bowling-style data" scores as correct), narrative groundedness.
CI gate: era-invariant must not regress below the pre-migration baseline, era-new must exceed 0%, and
a fixture test asserts the hard-coded "2008 to 2016" string is gone. **Proof that more data helps** is
that same split run against both DBs: legacy scores 0/40 on era-new by construction (window ends
2016-05-29) while era-invariant holds parity. Ablations: hybrid vs dense-only, glossary on/off,
k ∈ {2,4,6}. `temperature=0` keeps it reproducible.

## 7. Capacity

| Item | Size |
|---|---|
| DB (normalised, 10 indexes) + rollups | 36.2 MB |
| `docs` + `doc_fts` | ~2.7 MB **[spike]** |
| `doc_vec` BLOBs | 23.1 MB |
| **Shipped artifact** | **≈62 MB** (vs 12.8 MB legacy) |
| Runtime RSS: interpreter + FastAPI + LangChain + google-genai | 150–250 MB |
| + vector matrix + query cache + alias tables | ~26 MB |
| + SQLite page cache | tens of MB |
| **Estimated peak** | **≈230–330 MB of 512 MB** |

Gemini: call count unchanged (3–5 chat + ≤2 embed per `/query`); ~70 build-time embedding batches run
off-platform. The 15-minute sleep is covered by pre-warming the matrix in the image and a frontend
`/health` ping on page load.

## 8. Failure modes

| Mode | Mitigation |
|---|---|
| FTS5 conjunctive `MATCH` → silent zero recall **[spike]** | OR-rewrite + stop-words; a test asserts non-zero hits on 6 fixed queries |
| Corpus/DB skew after a partial publish | One file, atomic swap; `provenance.pipeline_version` checked at boot, refuses to serve on mismatch |
| Vector/model drift | Per-`doc_type` fingerprint `sha256(model‖dims‖doc_text)`; mismatch ⇒ rebuild, never serve stale |
| Season-label filter returns nothing | `season_year` column + a glossary card listing all 19 labels |
| Venue/team string drift | Alias tables + retained raw string; validation asserts every raw string maps |
| `ball` vs `actual_delivery` confusion | Both columns stored; the table doc names the legal-ball counter |
| K1 NULL attributes answered as 0 | Nullable columns + coverage card + abstention test in CI |
| Narrative path invents a number | Numbers quoted from cited cards only; groundedness metric gates it |
| Render OOM | Vectors are the only large resident object; a `doc_type` can be dropped from the matrix alone |
| Cricsheet CSV format changes | Thin parser, `version,2.4.0` asserted, JSON fallback |

## 9. Effort (small tasks)

extract+stage+provenance (S) · transform/identity + alias curation (M) · streaming load (S) ·
validation suite (M) · rollups (S) · card renderers (M) · FTS5+vector derive (S) · publish/atomic swap
+ CI release (M) · **NL→SQL corpus rewrite, 250 pairs (L — largest single item)** · retrieval module:
RRF, filters, rerank, query cache (M) · entity resolver (M) · prompt assembly + route (S) · narrative
path (M) · gold set + eval harness + CI gate (L) · frontend coverage/attribution (S). ≈2 L, 7 M, 5 S.

## 10. Code impact

**New:** `python_backend/etl/`, `python_backend/retrieval/` (hybrid, rrf, resolver, corpus),
`data/{glossary,tables,coverage,teams,venues}.json`, `eval/`. **Changed:** `config.py`
(+`retrieval_mode`, per-route `rag_k`; `index_cache_dir` retired), `index_store.py` → numpy matrix
loader, `examples.py` (tags, paraphrases), `agents/text_to_sql.py` (drop "2008 to 2016", stuffed
blocks, resolver-filled `entity_hint`), `agents/dataset_selection.py` (+route),
`agents/result_formatting.py` (coverage-aware), `schema_context.py` (new FK graph; legacy junk FKs
cost ~1,900 chars/prompt), `db.py` (the authorizer must newly allow FTS5 `MATCH` — a deliberate,
reviewed widening of the SQL guard). **Frontend:** `src/lib/backend.ts` + components gain a
coverage/attribution line and a name-disambiguation prompt; no new routes.

## 11. Rollback / migration

Legacy and new artifacts are interchangeable files, so rollback is a `WICKETWISE_DB_PATH` flip plus
redeploy (legacy stays in-tree and in the image for one release). The NL→SQL corpus carries
`schema_version: 2` and `examples.py` refuses a corpus whose version disagrees with
`provenance.pipeline_version`, so a rolled-back DB cannot be served with the new corpus. The narrative
route is a flag, default off until groundedness passes.

## Rejected

**Embed deliveries** — 908 MB of vectors; top-k ≠ `GROUP BY`. · **LLM-written narratives** — ~4,600
free-tier calls plus a second source of truth; templates are free and deterministic. · **Keep
`InMemoryVectorStore`** — 196 MB RSS + 147 MB tmpfs dump at 7,010 docs. · **Managed vector DB** — ops
overhead for 7.5k vectors; `plan.json` already removed Chroma. · **ANN (faiss/hnswlib)** — unjustified
below ~100k vectors and the wheels don't fit. · **Cross-encoder / LLM rerank / HyDE / multi-query** —
no model fits the box; the rest add the one resource that binds (calls). · **Local embeddings
(MiniLM + torch)** — the wheel alone exceeds the budget. · **Commit the 62 MB artifact** — ~62 MB of
history per refresh. · **Build the DB in the Docker build** — non-reproducible, burns build minutes. ·
**Incremental per-match ETL** — full rebuild is ~5 s. · **Denormalised wide table** — 78.6 MB vs
36.2 MB, no alias layer. · **Per-match delivery CSVs** — byte-identical, 1,243 extra file opens. ·
**Kaggle / ESPNcricinfo / iplt20 / recursive crawling** — unverifiable, prohibited, prohibited,
unnecessary.
