# ADR-0009: Ship the database as a committed gzip; reproducibility is a checksum contract, not a byte contract

**Status**: Proposed
**Date**: 2026-12-18
**Area**: data / build / repo
**Amends**: `DATA-1` (keep the 12 MB database in-tree, no Git LFS) — which named "a second, larger
database" as its own revisit trigger. On acceptance, `DATA-1`'s *sizing* is superseded; its no-LFS,
no-build-time-network and no-runtime-download properties are preserved.

## Context

The rebuilt database is **39.53 MB raw / 8.91 MB gzip** (against 12.79 MB for the legacy file at 2.2×
fewer matches). It has to reach a Render Free container that has 512 MB, 0.1 CPU, no paid disk, and
sleeps after 15 minutes of idle.

Separately, "the pipeline is reproducible" needs a definition precise enough to assert in CI.

## Decision Drivers

- No build-time network dependency: a deploy must not depend on a volunteer-run site being up. **This
  now extends to the raw input too** — `data/raw/cricsheet/2026-12-17/` (7.7 MB) is committed, so the
  ETL itself runs offline and two builds months apart read identical bytes.
- No runtime download and no build-at-container-start: rebuilding on 0.1 CPU while a user waits is not
  a design.
- A reproducibility claim that is *testable* and does not produce false failures.

## Considered Options

### Option 1: Commit the gzip (8.91 MB), gunzip in the Docker build stage

- **Pros**: zero network at build and run; the deployed bytes are the reviewed bytes; `git` is the
  artifact store.
- **Cons**: ~9 MB per refresh of permanent history, ~85 MB over five years at 1–2 refreshes/year.

### Option 2: GitHub Release asset

- **Pros**: no repository growth.
- **Cons**: reintroduces a build-time network dependency for a ~9 MB fetch — the exact property
  Option 1 is chosen for. Necessary at Candidate C's ~62 MB; unnecessary at 8.91 MB.

### Option 3: Git LFS

- **Cons**: rejected by `DATA-1` for install friction, smudge filters and CI configuration.

### Option 4: Download at container start / build the DB at image build

- **Cons**: network dependency plus non-determinism on a box that sleeps every 15 minutes.

### Option 5: Byte-identical reproducibility (hash the `.db` file)

- **Cons**: **produces false failures.** SQLite page layout varies by library version, so the gate
  would fail for a reason that has nothing to do with the data.

## Decision

**Commit `python_backend/data/wicketwise.db.gz` (8.91 MB), index-free, and gunzip it in the Docker
build stage; build the indexes in the same layer (0.33 s).**

**Reproducibility is a checksum contract, not a byte contract.** The manifest records **row counts
plus a per-table checksum over sorted rows**, and CI asserts on those. File bytes are explicitly
**not** promised.

The pipeline is six stages, in one committed script (`python_backend/etl/build_db.py`) that the web
process **never** imports:

| Stage | What happens | Contract |
|---|---|---|
| **extract** | Default: verify the **committed snapshot** at `data/raw/cricsheet/<date>/` against its `SHA256SUMS`, expand into the gitignored `data/work/cricsheet/extract`. Refresh path only: conditional `GET`, landing a **new dated snapshot directory** | Offline and deterministic by default; a 304 ends a refresh run in one request |
| **stage** | One `csv.reader` **generator** per source; nothing materialised | 36 MB peak RSS vs **485 MB** materialised |
| **transform** | Pure functions: season label → `season_year`, over/ball split, `phase`, derived flags, ISO dates | Deterministic; no timestamps, no `AUTOINCREMENT` |
| **load** | `executemany` into a **new** file | 295,732 rows in 1.2 s |
| **validate** | Four-axis gate, fail-closed | Non-zero exit **deletes the candidate file**; the previous artifact stays published |
| **publish** | `os.replace()` (atomic within a filesystem), then `gzip -9` | 39.53 MB → 8.91 MB |

**Validation — four axes, all blocking:**

- *Completeness* — 295,732 deliveries, 1,243 matches, 2,514 innings, 401,738 total runs.
- *Uniqueness* — primary keys; no orphan ball-level rows; **no two legacy names mapping to one
  player**.
- *Validity* — **dates are ISO-8601**; all **41 info-file venue strings** map to one of 36 registry ids
  (measured 0 registry-absent); all **19 team strings** map to one of **15** franchises; every striker,
  non-striker and bowler appears in that match's squad (measured 0 violations); and no `player_alias`
  row names someone who appears only as an umpire or match referee.
- *Consistency* — rollup totals equal fact totals; plus the 2008–2016 cross-check against the legacy
  database (ADR-0011).

**Refresh** is `HEAD` with `If-Modified-Since` per artifact against the stored `Last-Modified`. The
zip and `people.csv` version **independently** — measured six weeks apart (2026-11-03 vs 2026-12-16) —
so each carries its own `provenance` row. There is **no published SLA**, so change is detected by hash,
never by calendar. On change, re-ingest whole: the load is 1.2 s, so per-`match_id` incremental merge
logic is unjustified; a revised upstream match is delete-and-reinsert inside one transaction.

## Rationale

At 8.91 MB, the committed artifact buys an offline, deterministic deploy for about the cost of one
medium image per refresh. Every alternative trades that property away for bytes the repository can
afford.

The checksum contract is the honest form of the claim: it asserts *the data is the same*, which is
what anyone actually wants, and it does not fail when a SQLite minor version rearranges pages.

## Consequences

### Positive

- `git clone` + `docker build` reproduces the deployment with no credentials and no network — **and so
  does the ETL**, because its input is committed beside the artifact rather than fetched.
- A failed validation leaves the **previous** artifact published; a bad build cannot reach users.
- Rollback is one env var: the new database is a **new file**, `WICKETWISE_DB_PATH` selects it, the
  legacy file stays tracked for one release, and **nothing is migrated in place** — so the rollback
  that usually fails (previous binary incompatible with migrated data) cannot happen here.

### Negative

- **~16.7 MB of permanent history per refresh** — the 8.91 MB artifact **plus** the 7.7 MB committed
  raw snapshot (`ipl_csv2.zip` + `people.csv` + `LICENSE.txt` + `SHA256SUMS`) that a reproducible,
  network-free build requires. The earlier ~9 MB figure counted the artifact alone.
- Indexes must be rebuilt at image build (0.33 s) because they are deliberately not shipped — each
  `delivery` index is 2.7–4.8 MB of derived bytes.
- ODC-By **§4.2** applies because the database itself is conveyed: the licence text and intact notices
  must ship beside the artifact (`LICENSE` next to `data/wicketwise.db.gz`), *in addition to* the
  §4.3 attribution notice on published answers. It applies to the **committed raw snapshot** for the
  same reason, which `data/raw/cricsheet/2026-12-17/LICENSE.txt` already satisfies.

### Risks

- **Escalation trigger, stated rather than discovered**: move to a GitHub Release asset when committed
  data history exceeds **100 MB**, or when refreshes become more frequent than twice a year. At 16.7 MB
  per refresh that trigger arrives at the **6th** refresh — roughly year 3 at twice a year, not year 11.
- `/health` must report `pipeline_version` and `schema_version`, and the process must **refuse to
  serve** a database whose expected tables are absent or whose version disagrees with the corpus —
  otherwise a deploy mismatch is inferred rather than seen.

## Implementation Notes

- The ETL never runs in the web process. It runs locally or in CI.
- No timestamps and no `AUTOINCREMENT` anywhere in `transform`, or the checksum contract is void.
- `provenance(artifact PK, url, last_modified, bytes, sha256, fetched_at, pipeline_version,
  schema_version, row_counts_json, table_checksums_json)`.

## Related Decisions

- [ADR-0001](0001-cricsheet-single-source-of-truth.md) · [ADR-0004](0004-materialised-rollups-not-views.md)
  · [ADR-0005](0005-integer-surrogate-keys-cricsheet-natural-key.md) · [ADR-0011](0011-parity-harness-is-a-regression-detector.md)
- Register: `DATA-1`, `DATA-2`, `HOST-1`, `HOST-8`, `HOST-9`, `PROD-8`

## References

- `docs/design/data-and-rag/DESIGN.md` §2, §Operations and rollout
