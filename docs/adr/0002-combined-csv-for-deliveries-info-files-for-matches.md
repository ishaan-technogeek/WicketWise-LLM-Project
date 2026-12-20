# ADR-0002: Deliveries from the combined CSV, the match dimension from the per-match info files

**Status**: Proposed
**Date**: 2026-12-18
**Area**: data / etl

## Context

The Cricsheet CSV2 archive ships the same deliveries twice: once as `all_matches.csv` and once as
1,243 per-match `<id>.csv` files, each with a sibling `<id>_info.csv`. The decision register records
this as **open item 1 — "no decision exists yet"**. Choosing wrongly costs either memory or
identifiers.

## Decision Drivers

- ETL peak RSS ≤50 MB (nfr-6) — the build must be runnable anywhere, including a small CI runner.
- Every identifier and every match attribute the schema needs must be reachable.
- Fewest moving parts; fewest file handles.

## Considered Options

### Option 1: `all_matches.csv` only

- **Pros**: one streaming pass, one file handle.
- **Cons**: carries **no match metadata whatsoever**. Toss, city, officials, result method and D/L,
  eliminator, player-of-match, target, super-over markers, 27,909 squad rows, and **the archive's
  only stable identifiers** (964 `registry,people` ids and 36 venue ids — note that 148 of the people
  are umpires and match referees, so the `player` dimension is the 812-name squad universe, and the 36
  venue ids come from 41 info-file names, not from the 60 delivery-row spellings; DESIGN.md §Identity)
  exist *solely* in the info files. Without them
  the pipeline falls back to string matching for identity.

### Option 2: Per-match `<id>.csv` files only

- **Pros**: metadata is right beside the balls.
- **Cons**: 2,486 file opens for data that could have been streamed once, for **content-identical**
  rows — measured: 295,732 rows each, the same 1,243 match ids, zero per-match row-count deltas,
  identical row *order*, one header variant, and the same SHA-256 over sorted rows (`35eccfc3…`). The
  351,486-byte size difference is *exactly* 1,242 repeated 283-byte header lines.

### Option 3: Both — deliveries from the combined file, the match dimension from the info files

- **Pros**: one streaming pass for 295,732 rows; full metadata and both registries.
- **Cons**: two parsers, and the two sources must be reconciled.

## Decision

**Deliveries come from one streaming `csv.reader` pass over `all_matches.csv`. The match dimension,
the squads, and the player and venue registries come from the 1,243 `<id>_info.csv` files. The 1,243
per-match ball files are used for nothing at all.**

## Rationale

The delivery packaging choice is settled by measurement rather than taste: the two forms are byte-
equivalent after sorting, so the only difference is 1,243 extra file opens. The metadata choice is
settled by necessity: there is no consolidated equivalent of the info files, and the registries are
the input to ADR-0005.

Streaming is not an optimisation here, it is the only option — measured **36 MB** peak RSS streaming
against **485 MB** materialised, and 485 MB does not fit a 512 MB box at all.

## Consequences

### Positive

- 295,732 rows load in 1.2 s with a generator per source and nothing materialised.
- The name→id registry exists, so ADR-0005's natural key and the lexical resolver are possible.

### Negative

- Two parse paths to keep in sync, and reconciliation rules where the sources disagree.
- One reconciliation is already known and is a **deletion**, not a merge: the delivery row's `venue`
  string disagrees with the match's own info file in **845 of 1,243 matches (68%)**, so the delivery
  `venue` column is dropped and venue comes from `match.venue_id` alone.

### Risks

- **The two files disagree on date format, and the failure is silent.** Measured: `all_matches.csv`
  `start_date` is ISO-8601 in 295,732 of 295,732 rows, while `info,date` is slash-separated in 1,245
  of 1,245 rows with **zero** ISO. Because `/` (0x2F) sorts above `-` (0x2D), a lexical filter of
  `date <= '2016-05-29'` against the info form returns **517 matches instead of 577** — dropping the
  entire 2016 season, all 60 matches, with no error. And the match dimension can *only* be built from
  the info files.
  **Mitigation: ISO-8601 normalisation is a blocking validity gate, not hygiene.**

## Implementation Notes

- One `csv.reader` generator per source; never `list()` a source.
- Assert `version,2.4.0` in every info file before parsing it.
- Store both ball-numbering schemes — Cricsheet's `ball` (counts re-bowls) and `actual_delivery`
  (1..6). They differ on **35,647 rows (12.1%)** and neither can be reconstructed from the other.

## Related Decisions

- [ADR-0001](0001-cricsheet-single-source-of-truth.md) — the source
- [ADR-0005](0005-integer-surrogate-keys-cricsheet-natural-key.md) — what the registries feed
- [ADR-0009](0009-committed-gzip-checksum-reproducibility.md) — the validation gate this date rule lives in

## References

- `docs/design/data-and-rag/DESIGN.md` §"The user's questions, answered" Q1, §Failure modes
- `docs/research/data-profile-2026-12.md`
