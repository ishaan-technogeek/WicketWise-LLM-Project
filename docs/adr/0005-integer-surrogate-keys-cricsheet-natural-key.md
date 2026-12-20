# ADR-0005: Integer surrogate keys, with the Cricsheet registry id kept as a natural key

**Status**: Proposed
**Date**: 2026-12-18
**Area**: data / schema

## Context

Cricsheet identifies a player by a `registry,people` id — a text string such as `a1b2c3d4`. The fact
table carries five player references per row (striker, non-striker, bowler, player out, up to three
fielders) across 295,732 rows, plus two team references and a venue reference. The artifact is
committed to git (ADR-0009), so every byte is paid for on every clone and on every refresh.

Name strings cannot be the key: **967 name strings map to 964 people**, and Cricsheet's own
`Arshad Khan (2)` shows how it handles a collision.

## Decision Drivers

- Artifact size, because it is committed.
- Join cost on a 0.1 CPU box.
- Traceability back to the source, which the refresh in ADR-0001 depends on.

## Considered Options

### Option 1: Cricsheet text ids as the fact's foreign keys

- **Pros**: one fewer mapping; a row is self-describing against the archive.
- **Cons**: measured **49.82 MB** against 39.53 MB — a **23%** larger database for no gain, with wider
  index entries on every delivery index.

### Option 2: Integer surrogate keys only, text id discarded

- **Pros**: smallest.
- **Cons**: a refresh could not match a rebuilt row to its upstream record, and `AUTOINCREMENT`-style
  assignment is non-deterministic across builds, breaking the checksum contract.

### Option 3: Integer surrogate keys, with the Cricsheet id retained as a `UNIQUE` natural key

- **Pros**: 39.53 MB; stable joins; the upstream id is still queryable and still the refresh anchor.
- **Cons**: one extra column per dimension and a deterministic assignment rule to maintain.

## Decision

**Integer surrogate primary keys on every dimension; the Cricsheet registry id retained as a `UNIQUE`
natural-key column** (`player.cricsheet_id`, `match.cricsheet_match_id`). Surrogate ids are assigned
**deterministically** — ordered by the natural key, never by `AUTOINCREMENT` and never by insertion
order — so two builds of the same input produce the same ids.

Identity is the registry id. The scorecard name is **not** an identity; it is an alias
(`player_alias`).

## Rationale

23% of a committed artifact is the whole argument on size, and determinism is what lets ADR-0009's
checksum contract exist at all. Keeping the text id costs one column per dimension and buys back
everything the surrogate key gives up: an auditable path from any row to its upstream record, and a
join key for `people.csv` external ids such as `key_cricinfo`.

## Consequences

### Positive

- 39.53 MB raw / 8.91 MB gzip, against 12.79 MB for a legacy database with 2.2× fewer matches.
- Dimension renames (franchises, venues) are expressible without touching 295,732 fact rows.
- `key_cricinfo` gives a documented join path for any future attribute enrichment (ADR-0012).

### Negative

- Reading raw rows requires a join to be meaningful — which is fine for a system whose only reader is
  generated SQL working from a schema that is fully in-prompt (ADR-0006).
- The deterministic assignment rule is an invariant a future contributor can break without noticing;
  the checksum gate is what catches it.

### Risks

- A surrogate id is **not** stable across a schema rebuild if the assignment rule changes. Anything
  external that stores a `player_id` would break. Nothing does today, and nothing should — the
  `cricsheet_id` is the id to export.

## Implementation Notes

- `delivery` is `WITHOUT ROWID` with `PRIMARY KEY (match_id, innings_no, over_no, ball_in_over)`.
  `ball_in_over` counts re-bowls, which is what makes the key unique; `legal_ball_in_over` (1..6) sits
  beside it and the two differ on 35,647 rows (12.1%).
- Dimension sizes, each measured and each with one definition (DESIGN.md §Identity):
  **812 players** — the squad universe. The `registry,people` file holds 967 names → 964 ids, but **155
  of those names never appear on a squad line and 148 of them are umpires and match referees**, who go
  in a separate `official` dimension. Keying `player` off the registry would put officials in the
  player table and in the resolver's alias set.
  **15 franchises** from 19 team strings — 19 minus the four rename pairs (Daredevils → Capitals 2019,
  Kings XI → Punjab Kings 2021, Bangalore → Bengaluru 2024, Supergiant → Supergiants). Deccan Chargers
  and Sunrisers Hyderabad stay **distinct**, which is why the figure is 15 and not 14.
  **36 venues** from the **41 info-file names in `registry,venues`** — 5 ids legitimately carry two
  canonical names from genuine renames (Feroz Shah Kotla → Arun Jaitley). The *delivery* rows carry 60
  spellings, **42 of which are absent from the registry** and need a reviewed `venues.csv`; they are
  retained in `venue_name` with a `source` column so every mapping stays auditable.
- There is **no team registry anywhere in the archive**, so the ETL owns team identity, derived from
  uncopyrightable facts with the rename boundaries above.

## Related Decisions

- [ADR-0002](0002-combined-csv-for-deliveries-info-files-for-matches.md) — where the registries come from
- [ADR-0007](0007-index-only-nl-sql-pairs.md) — the lexical resolver that maps typed names to these ids
- [ADR-0009](0009-committed-gzip-checksum-reproducibility.md) — the determinism requirement

## References

- `docs/design/data-and-rag/DESIGN.md` §Schema, §Identity, aliases, enrichment
