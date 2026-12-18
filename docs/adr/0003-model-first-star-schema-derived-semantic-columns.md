# ADR-0003: A model-first star schema whose derived columns are the semantic layer

**Status**: Proposed
**Date**: 2026-12-18
**Area**: data / llm
**Note**: This is the load-bearing decision of the whole data initiative. Read it before 0004–0007.

## Context

The measured defect in this project is **wrong cricket, not missing rows**. Executed against the
*shipped* database — so the error is attributable to the few-shot corpus alone, not to any change of
data source:

| Bowler | Corpus economy | Correct | Corpus average | Correct |
|---|---:|---:|---:|---:|
| Zaheer Khan | 7.04 | **7.56** (+7.4%) | 22.27 | **26.84** (+20.5%) |
| Lasith Malinga | 6.00 | **6.67** (+11.2%) | 15.14 | **17.80** (+17.6%) |
| Harbhajan Singh | 6.63 | **7.00** (+5.6%) | 23.67 | **26.21** (+10.7%) |

The error is systematic and *compounding*: the denominator counts wides and no-balls as balls bowled
while the numerator omits the extras the bowler is charged for, so both push economy the same way. It
also credits run-outs to the bowler (Zaheer: 107 wickets claimed, 92 bowler-credited). **Seven of 58
examples carry that body, and 27 of 58 are four templates with a name substituted**, so with `rag_k=4`
this is the group retrieval keeps returning.

The real question is therefore not "which ETL" but **where cricket semantics live** — in prompt text
the model may ignore, or in columns it cannot misapply.

## Decision Drivers

- fr-2: compute metrics with the **correct denominators**.
- nfr-1: ≥85% result-row exact match at ≥70% coverage, ≤2% confidently wrong.
- The failure must become *unexpressible*, not merely *documented*.

## Considered Options

### Option 1: Rebuild the legacy schema from Cricsheet (Candidate A)

- **Pros**: all 58 corpus bodies execute unchanged; ~16 days.
- **Cons**: **preserves the wrong cricket** — its own acceptance gate ("rebuilt must equal legacy")
  would certify 7.04 as correct. Its most-retrieved query shape measures **458–491 ms** locally,
  ≈4.6–4.9 s at the assumed 10× penalty, against a verified `sql_timeout_ms=2000` — the watchdog kills
  it. Its composite key cannot represent 28 multi-extra deliveries or 545 multi-fielder dismissals.

### Option 2: Document the semantics in the prompt (glossary only)

- **Pros**: cheap; no schema work.
- **Cons**: leaves the definition in prose the model may ignore, and keeps 58 worked examples
  demonstrating the opposite. Prose loses to a retrieved exemplar.

### Option 3: Model-first star schema with derived semantic columns (Candidate B)

- **Pros**: each denominator becomes a typed `NOT NULL` column, so the wrong form has nowhere to live.
- **Cons**: the corpus must be re-authored against it — weeks of work, and it is the schedule.

### Option 4: Denormalised wide table

- **Cons**: 78.6 MB vs 37.9 MB, and it re-imports the 60-venue / 19-team ambiguity into the fact.

## Decision

**A star schema — one `delivery` fact, six dimensions, five materialised rollups, one `provenance`
table — in which the cricket definitions are expressed as typed `NOT NULL` derived columns computed
once in the ETL, with the raw components kept beside them.**

```sql
is_legal_ball            NOT NULL,  -- 0 for wide or no-ball   -> the OVER denominator
is_ball_faced            NOT NULL,  -- 0 for wides only        -> the STRIKE-RATE denominator
runs_conceded_by_bowler  NOT NULL,  -- bat + wides + noballs + penalty (NOT byes/legbyes)
is_bowler_wicket         NOT NULL,  -- excludes run out / retired / obstructing
phase                    TEXT NOT NULL, -- 'powerplay' | 'middle' | 'death'
is_four, is_six, is_dot  NOT NULL
```

The vocabulary the schema enforces, and which the project is strict about:

- **delivery** — one ball bowled, re-bowls included (295,732).
- **legal ball** — not a wide and not a no-ball. The *over* denominator.
- **ball faced** — not a wide. The *strike-rate* denominator. **Not the same as a legal ball.**
- **runs conceded by the bowler** — bat + wides + no-balls + penalty. **Not** byes or leg-byes.
- **bowler wicket** — excludes run out, retired hurt, retired out, obstructing the field.

## Rationale

Candidate A's gate certifies the bug; a glossary asks the model to prefer prose over a worked example;
only typed columns make the error class *unexpressible*. `SUM(is_legal_ball)` cannot accidentally
include a wide the way `COUNT(*)` can.

Candidate B is also the only candidate that *reduces* LLM calls — the binding free-tier limit — and
the measurement justifying that is counter-intuitive: the whole 14-table schema renders at **981
tok**, *less* than today's 5-table selection at **983 tok** through the repo's own renderer. That is
what makes ADR-0006 possible.

Hot-path cost: **0.88 ms** against Candidate A's 458–491 ms on the same question shape.

## Consequences

### Positive

- The bug class is removed from the space of writable queries, not from a document.
- The hot path has 227× margin against the 2,000 ms watchdog even at a 10× CPU penalty.
- Raw components (`wides`, `noballs`, `byes`, `legbyes`, `penalty`, `runs_off_bat`, `extras`) are kept
  beside every flag, so **any flag is recomputable** and a mistake is auditable.

### Negative

- **The corpus is re-authored, not migrated.** 120–180 new NL→SQL pairs; this, not the ETL, is the
  critical path. Seed it by mechanically translating the 35 distinct legacy bodies *with their
  semantics corrected*, so the author starts from working SQL.
- Four test files and two behavioural sites pin the old coverage claim and must change together.

### Risks

- **Centralising semantics centralises the blast radius** — one wrong flag reaches every answer. The
  trade is that the error becomes detectable in one place instead of 58, and the gate asserts rollups
  equal facts plus a 2008–2016 cross-check against the legacy database.

## Implementation Notes

- Store `season_year` beside `season_label`: three labels are split-year (`2007/08`, `2009/10`,
  `2020/21`) and there is no plain `2008` or `2010`, so `season = 2010` silently returns nothing.
- Declare **only real** foreign keys. The legacy schema's 35 junk self-referential FKs are ~1,900 of
  3,933 rendered characters and teach wrong joins — they are paid for twice per question.
- Every rate metric gets a stated **qualification floor** convention (minimum balls/innings).

## Related Decisions

- [ADR-0004](0004-materialised-rollups-not-views.md) · [ADR-0005](0005-integer-surrogate-keys-cricsheet-natural-key.md)
  · [ADR-0006](0006-delete-table-selection-stuff-whole-schema.md) · [ADR-0011](0011-parity-harness-is-a-regression-detector.md)
- Register: `DATA-3` (schema is introspected, so the schema *is* the prompt), `DATA-5`, `RAG-7`

## References

- `docs/design/data-and-rag/DESIGN.md` §Schema, §Alternatives considered
