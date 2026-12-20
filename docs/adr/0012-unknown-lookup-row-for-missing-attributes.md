# ADR-0012: Missing player attributes are an `'Unknown'` lookup row, never `NULL`

**Status**: Proposed
**Date**: 2026-12-18
**Area**: data / product honesty

## Context

Risk **K1**: **Cricsheet carries no batting handedness and no bowling style for anyone.** The legacy
database being replaced has `Batting_hand` for all 469 of its players and `Bowling_skill` for 426
across 14 categories — so a straight source swap *loses* attributes and kills matchup queries ("Kohli
vs left-arm pace, overs 16–20", fr-7).

The winning design candidate claimed a **469/469** port from the legacy database. That claim was
checked and **refuted**: legacy full names match Cricsheet initial-forms on only **61 of 469 (13%)**
by the stated method.

## Decision Drivers

- fr-4: state explicitly when an attribute is **not held**, instead of reporting it as zero or
  dropping the row.
- nfr-1 counts a **confidently wrong** answer as the defining failure.
- No scraping (ADR-0001), and no source that cannot be attributed.

## Considered Options

### Option 1: `NULL` for unknown, dimension joined with `INNER JOIN`

- **Pros**: conventional.
- **Cons**: the row silently **disappears from the answer**. Today the exposure looks tiny — measured,
  an `INNER JOIN` drops 1 of 331 bowlers and 7 of 136,590 deliveries — but it scales with the gap: at
  ~351 unknown players (812 − 461) it would silently delete 43% of the population.

### Option 2: `NULL` for unknown, with `LEFT JOIN` discipline in every generated query

- **Cons**: relies on a *model* choosing `LEFT JOIN` every time. That is prompt-space discipline, which
  is exactly what ADR-0003 exists to stop relying on.

### Option 3: An `'Unknown'` lookup **row** in the dimension

- **Pros**: an `INNER JOIN` keeps the row, and the answer says *"Unknown"* out loud. The honest answer
  becomes the default one.
- **Cons**: `'Unknown'` can be aggregated as if it were a category — e.g. "the most common bowling
  style is Unknown".

## Decision

**`batting_hand` and `bowling_style` are dimension tables containing an explicit `'Unknown'` row.
Player rows point at it rather than carrying `NULL`.** Every player row also carries `attr_source
NOT NULL` and `appearances NOT NULL`.

**Scope of the attribute port, corrected against evidence:** the measured ceiling is **461 of 812
players (56.8%)** — the denominator is the **squad universe**, not the 964 `registry,people` ids, 148
of which are umpires and match referees who do not belong in `player` at all (DESIGN.md §Identity).
467 of the 469 legacy names resolve, but 6 collide (`Rohit Sharma` *and* `Raman Sharma` →
`RG Sharma`), so 461 rows port behind a **reviewed override file**. Delivery-weighted batting-hand
coverage lands at **77.9% overall — 99.8% pre-2016 but only 59.1% post-2016**, so **41% of modern
deliveries have no handedness**. Budget days, not hours.

**fr-7 (matchup queries) is a stretch goal blocked on a user decision**, not an engineering task.

## Rationale

The dimension row is justified **prospectively, and that is the honest framing** — today's exposure is
7 deliveries. The reason to pay for it now is that the gap is about to grow by two orders of magnitude
and the failure mode is *silent row deletion*, which is indistinguishable from a correct small answer.

The validation rule matters more than the number. An independent appearance-count audit found 458 of
461 ported rows correct and **3 wrong** — including **Ankeet Chavan, 2 legacy appearances against 13
rebuilt**: a silent false attribution that absorbed rows belonging to another player. Many-to-one
collision detection **cannot** catch that, because the other player resolved to nothing rather than
colliding. So the gate is: **compare per-player 2008–2016 appearance counts against the legacy
database**, not only detect collisions (ADR-0011).

## Consequences

### Positive

- An attribute gap produces the word *"Unknown"* in an answer instead of a shorter, wrong-looking list.
- P3 of the gold set can score an explicit *"not held"* as **correct**, which is what stops "I don't
  know" being answered as "0".
- `attr_source` makes every attribute's provenance queryable, which is a prerequisite for any future
  enrichment.

### Negative

- `'Unknown'` is a value the model can group by and report as a category. Mitigation: the stuffed
  coverage notes (~1,400 tok, ADR-0007) say so explicitly, in every prompt.
- ~351 players have no handedness at all, so matchup questions about modern players cannot be answered
  — only *refused clearly*.

### Risks

- **The remaining attributes cannot be closed from open data.** The `cricketdata` CRAN snapshot
  (`player_meta`, 16,101 × 11, as at 2025-03-24, zero requests to ESPN) is the only no-scrape route,
  but the data is ESPNcricinfo-derived and the package author **explicitly declines to relicense it**.
  - **Open question for the user.** Recommended for a personal/portfolio deployment with clear
    attribution (attribute the package — GPL-3, Hyndman et al. — *and* ESPNcricinfo as the metadata's
    origin, and record the 2025-03-24 snapshot date in `provenance`); a **hand-curated CSV for the
    players actually queried** if there is any commercial intent. This blocks fr-7 and nothing else.

## Implementation Notes

- The override file is **reviewed, not generated**: 461 rows a human has signed off, with the 6
  collisions resolved by hand.
- Resolution for the port uses the same lexical machinery as query-time entity resolution (ADR-0007):
  accent folding, particle-aware surname parsing, initials-as-prefix matching, appearance-count prior.
- Do **not** backfill `'Unknown'` by guessing from a player's country, era or name. A guessed attribute
  is a confidently wrong answer with extra steps.

## Related Decisions

- [ADR-0001](0001-cricsheet-single-source-of-truth.md) — the source that lacks these attributes
- [ADR-0005](0005-integer-surrogate-keys-cricsheet-natural-key.md) — `key_cricinfo` as the documented join path
- [ADR-0011](0011-parity-harness-is-a-regression-detector.md) — the appearance-count check
- Register: `DATA-5` (risk K1), `PROD-8` (open data only), `PROD-7` (coverage-capped accuracy metric)

## References

- `docs/design/data-and-rag/DESIGN.md` §Identity, aliases, enrichment; §Open questions for the user
- `docs/product-analysis.md` (risk K1)
