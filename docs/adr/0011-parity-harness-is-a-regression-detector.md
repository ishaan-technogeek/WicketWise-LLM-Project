# ADR-0011: The legacy parity harness is a regression detector, not an acceptance gate

**Status**: Proposed
**Date**: 2026-12-18
**Area**: data / quality

## Context

The rebuilt database overlaps the legacy one on 2008–2016. That overlap is the only before/after
comparison this project has, which makes a parity harness obviously worth building.

But the *obvious* way to use it is wrong. The compatibility candidate's acceptance gate was "rebuilt
must equal legacy", and the legacy corpus's bowling template computes economy as 7.04 for Zaheer Khan
where the correct value is 7.56. **A parity gate would certify the bug.** The project's own accuracy
target (nfr-1) and a parity gate point in opposite directions.

## Decision Drivers

- nfr-1 — ≥85% result-row exact match, ≤2% confidently wrong — is the stated goal of the initiative.
- The 2008–2016 overlap is genuinely valuable: it catches silent ETL errors nothing else can.
- There is a measured, concrete example of a parity-identical wrong number.

## Considered Options

### Option 1: Parity as the acceptance gate ("rebuilt must equal legacy")

- **Pros**: an unambiguous, mechanical gate.
- **Cons**: certifies 7.04 as correct and blocks every deliberate semantic correction in ADR-0003. It
  optimises for *bug-compatibility*.

### Option 2: Drop the harness; trust the new semantics

- **Cons**: throws away the only cross-source check available. It would not have caught the attribute
  misattribution described below.

### Option 3: Parity as a regression *detector* with a written cause per delta

- **Pros**: keeps the signal, removes the veto.
- **Cons**: requires human judgement per delta, so it cannot be a pass/fail robot.

## Decision

**The legacy parity harness runs on every build over the 2008–2016 overlap, and every delta must have
a written cause. `"deliberate semantic correction"` is an allowed cause, alongside `"Cricsheet has 8
more deliveries and 53 more runs"`. It is not an acceptance gate and it cannot block a correction.**

Known-good reference points (2008–2016 overlap): 577 matches, 6,727 wicket rows, 7,469 extras rows,
deliveries within **+8**, runs within **+53**.

The acceptance gate is separate and is nfr-1, measured on a **frozen 80-question gold set** with gold
SQL *and* gold result rows, scored on **result-row exact match** — not SQL string similarity, because
there are many correct statements and one correct answer:

| Partition | n | Legacy baseline | Target |
|---|---:|---|---|
| **P1 era-invariant** (2008–2016) | 40 | the pre-migration score | no regression |
| **P2 newly answerable** (2017–2026) | 20 | **0% by construction** — the rows do not exist | ≥85% |
| **P3 honesty** (bowling style for a 2026 debutant, Man of the Series) | 20 | — | an explicit *"not held"* scores as **correct** |

**Freeze the gold set before anything changes.** The published 43% is unreproducible (`QA-3`), so this
is the first honest number the project will have. P2 is the only unarguable before-number available;
P3 is what stops "I don't know" being answered as "0".

## Rationale

Parity and accuracy are both real signals measuring different things. Parity answers *"did the ETL
lose rows?"*; accuracy answers *"is the number right?"*. Making parity a gate subordinates the second
question to the first, which is backwards for a product whose positioning is "the stat you can
publish".

**Accuracy wins, and the conflict is recorded rather than smoothed over.**

The harness earns its keep on a case that has nothing to do with economy rates: an independent
appearance-count audit of ADR-0012's attribute port found 458 of 461 rows correct and **3 wrong** —
including **Ankeet Chavan, 2 legacy appearances against 13 rebuilt**, a silent false attribution that
absorbed rows belonging to another player. Many-to-one collision detection *cannot* catch that,
because the other player resolved to nothing rather than colliding. The check that caught it is a
**per-player 2008–2016 appearance-count comparison against the legacy database** — i.e. the parity
harness.

## Consequences

### Positive

- Deliberate semantic corrections can land without fighting a gate designed to prevent them.
- A real class of silent ETL defect (row absorption, misattribution) has a detector.

### Negative

- Every delta needs a human-written cause, so this is not a fully automatable check. The temptation
  will be to paper over deltas with a generic cause — the list of allowed causes must stay short and
  specific.
- Two quality systems to maintain: the parity harness and the gold-set eval.

### Risks

- **There is no CI at all** — no `.github/` directory exists, while the register records `QA-4`'s CI
  gate and `RAG-7`'s execute-every-example rule as *implemented*. **Code outranks prose: standing up
  CI is task one**, because every gate in this design otherwise has nowhere to run.
- **Accuracy may not improve.** If P1 is flat and P2 lands below 85%, the thesis that semantics belong
  in the schema is wrong and the effort should go to the corpus alone against the existing schema.
  `PROD-10`'s pre-committed stop trigger is a plateau below 75% after six focused weeks.

## Implementation Notes

- The legacy database stays tracked for one release so the harness has something to compare against.
- CI gates on **no-regression, not on an absolute** — an absolute gate on an unmeasured baseline is a
  coin flip.
- Score contributions separately so they are distinguishable: retrieval recall@4 against the gold
  `doc_id`, entity-resolution top-1, accuracy with and without the stuffed glossary, hybrid vs
  dense-only, and k ∈ {2,4,6}. `temperature=0` is already pinned (`LLM-4`), so this is reproducible.

## Related Decisions

- [ADR-0003](0003-model-first-star-schema-derived-semantic-columns.md) — the corrections parity must not block
- [ADR-0009](0009-committed-gzip-checksum-reproducibility.md) — the four-axis gate this sits beside
- [ADR-0012](0012-unknown-lookup-row-for-missing-attributes.md) — the port this harness validates
- Register: `QA-3` (delete the accuracy claim, rebuild the eval), `QA-4` (CI gate), `PROD-7`
  (≥85% at ≥70% coverage, refusal rate in the headline), `PROD-10`

## References

- `docs/design/data-and-rag/DESIGN.md` §Evaluation, §Accepted conflicts, §Identity
