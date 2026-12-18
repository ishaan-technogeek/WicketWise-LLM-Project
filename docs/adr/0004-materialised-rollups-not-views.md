# ADR-0004: Materialised rollups, not SQL views

**Status**: Proposed
**Date**: 2026-12-18
**Area**: data / performance

## Context

Most questions users ask are per-innings or per-player-season aggregates over the 295,732-row fact
table. The serving box is Render Free: **512 MB and a 0.1 CPU share**, with a verified
`sql_timeout_ms=2000` watchdog implemented as a SQLite progress handler. Local timings must therefore
be read as ratios, with an assumed 10× penalty.

## Decision Drivers

- nfr-2: every query shape the corpus teaches must complete inside 2,000 ms on 0.1 CPU.
- The watchdog value stays at 2,000 ms; raising it hides the problem instead of fixing it.
- Artifact size matters, because ADR-0009 commits the artifact.

## Considered Options

### Option 1: SQL views over the fact table

- **Pros**: zero extra bytes; always consistent with the fact by construction; no rebuild step.
- **Cons**: measured **116.9 ms** for the hot shape against **0.88 ms** for the rollup. A view costs
  0 bytes *and* 0 speed — SQLite inlines it, so the scan still happens. At a 10× penalty that is ~1.2 s
  of a 2,000 ms budget for one question.

### Option 2: Query the raw fact directly

- **Cons**: measured 96.41 ms raw for the top-10 run-scorers shape — ≈1 s at 10×, and worse for
  phase-filtered variants. This is the fallback path, not the path.

### Option 3: Materialised rollup tables, rebuilt whole by the ETL

- **Pros**: **0.88 ms** hot path — ≈8.8 ms at 10×, a **227× margin** against the watchdog.
- **Cons**: extra bytes; a consistency obligation between rollup and fact.

## Decision

**Five rollup tables are materialised by the ETL and shipped inside the artifact:**

```
agg_batting_innings        18,842
agg_bowling_innings        14,734
agg_innings_total           2,514
agg_batting_player_season   6,167   (by phase)
agg_bowling_player_season   5,470   (by phase)
```

They are rebuilt whole on every build and published by the same atomic rename as the fact tables.
Raw-fact scans remain legal and are the fallback for questions no rollup anticipates.

## Rationale

A 133× speed-up on the shape the corpus teaches most, for a few MB in an artifact that is already
committed, on a box where the alternative breaches the watchdog at the assumed CPU penalty. There is
no incremental-refresh complexity to weigh against it because the whole load is 1.2 s — the rollups
are recomputed, never patched.

## Consequences

### Positive

- The common questions sit three orders of magnitude inside the deadline, so the watchdog stays at
  2,000 ms rather than being raised to 8–10 s (which Candidate A required).
- Rollup-vs-fact equality becomes a *cheap, mechanical* CI assertion and therefore a real gate.

### Negative

- Rollups are a second place a definition can be wrong, and they encode the ADR-0003 flags a second
  time. Mitigation: the consistency gate asserts rollup totals equal fact totals, so a divergence
  fails the build rather than reaching an answer.
- The model must be taught which rollup answers which question — these tables are part of the 981-token
  whole-schema prompt (ADR-0006) and part of the stuffed table docs (ADR-0007).

### Risks

- A question just outside the rollups' shape silently falls back to the 96 ms raw path, which is still
  inside budget today but is not guaranteed at Cricsheet scale for phase-filtered joins. Hot-shape
  timings are a CI gate for exactly this reason.

## Implementation Notes

- Rollups are **derived**: so are indexes. Each `delivery` index costs 2.7–4.8 MB while everything off
  the fact is ≤0.3 MB, so the artifact ships **index-free** and indexes are built in the Docker layer
  in 0.33 s. Derived bytes do not belong in git history.
- Rollups carry `phase` so powerplay/middle/death questions never touch the fact.

## Related Decisions

- [ADR-0003](0003-model-first-star-schema-derived-semantic-columns.md) — the flags the rollups aggregate
- [ADR-0009](0009-committed-gzip-checksum-reproducibility.md) — what ships and what is rebuilt
- Register: `DATA-6` (row cap, truncation flag, watchdog)

## References

- `docs/design/data-and-rag/DESIGN.md` §Capacity numbers, §Schema
