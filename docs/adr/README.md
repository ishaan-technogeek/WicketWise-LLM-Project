# Architecture Decision Records

Architecture Decision Records for **WicketWise** — natural-language Q&A over IPL cricket via an LLM
text-to-SQL pipeline.

An ADR here records one significant decision: the context that forced it, the options weighed, the
choice, the honest trade-off, and the condition under which it should be revisited. ADRs are
*immutable once accepted* — to change a decision, write a new ADR that supersedes the old one.

**Start with [`../KNOWLEDGE.md`](../KNOWLEDGE.md).** It is the engineer's guide to this project: a
concepts primer, the full decision index (107 decisions, not just the 12 with ADRs), and lessons
learned. These ADRs are the depth behind its most load-bearing entries.

## Index

| ADR | Title | Status | Area | Date |
|---|---|---|---|---|
| [0001](0001-cricsheet-single-source-of-truth.md) | Cricsheet is the single source of truth for match and ball-by-ball facts | Accepted | data | 2026-12-18 |
| [0002](0002-combined-csv-for-deliveries-info-files-for-matches.md) | Deliveries from the combined CSV, the match dimension from the per-match info files | Proposed | data / etl | 2026-12-18 |
| [0003](0003-model-first-star-schema-derived-semantic-columns.md) | A model-first star schema whose derived columns are the semantic layer | Proposed | data / llm | 2026-12-18 |
| [0004](0004-materialised-rollups-not-views.md) | Materialised rollups, not SQL views | Proposed | data / performance | 2026-12-18 |
| [0005](0005-integer-surrogate-keys-cricsheet-natural-key.md) | Integer surrogate keys, with the Cricsheet registry id kept as a natural key | Proposed | data / schema | 2026-12-18 |
| [0006](0006-delete-table-selection-stuff-whole-schema.md) | Delete the table-selection stage and stuff the whole schema into every prompt | Proposed | llm / retrieval | 2026-12-18 |
| [0007](0007-index-only-nl-sql-pairs.md) | Index only NL→SQL pairs; stuff glossary, table docs and coverage; resolve entities lexically | Proposed | rag / retrieval | 2026-12-18 |
| [0008](0008-facts-stay-in-sql-never-embedded.md) | Ball-by-ball facts stay in SQL and are never embedded | Accepted | rag / architecture | 2026-12-18 |
| [0009](0009-committed-gzip-checksum-reproducibility.md) | Ship the database as a committed gzip; reproducibility is a checksum contract, not a byte contract | Proposed | data / build | 2026-12-18 |
| [0010](0010-retrieval-index-outside-llm-facing-database.md) | Keep the retrieval index out of the LLM-facing database; do not widen the SQL guard | Proposed | security / retrieval | 2026-12-18 |
| [0011](0011-parity-harness-is-a-regression-detector.md) | The legacy parity harness is a regression detector, not an acceptance gate | Proposed | data / quality | 2026-12-18 |
| [0012](0012-unknown-lookup-row-for-missing-attributes.md) | Missing player attributes are an `'Unknown'` lookup row, never `NULL` | Proposed | data / honesty | 2026-12-18 |

## Reading order

The twelve are not independent. Read them in this order:

1. **0001 → 0002** — what the data is and which files it comes from.
2. **0003** — the load-bearing one. *Where cricket semantics live.* Everything from 0004 to 0007
   follows from it.
3. **0004 → 0005** — how the schema is shaped and keyed.
4. **0006 → 0007 → 0008** — the retrieval argument: what is stuffed, what is indexed, what is never
   embedded.
5. **0009 → 0010** — how the artifact ships, and the security boundary that constrains retrieval.
6. **0011 → 0012** — how correctness is judged, and how absence is expressed.

## Status vocabulary

| Status | Meaning |
|---|---|
| **Proposed** | Chosen direction, under review. The ten `Proposed` ADRs here are planning artifacts: **nothing in them is implemented**, and `python_backend/` and `src/` are untouched. |
| **Accepted** | Decided and binding. Either already implemented, or restating a decision that is. |
| **Deprecated** | No longer relevant. |
| **Superseded** | Replaced by a later ADR. Kept, because the reasoning is the point. |
| **Rejected** | Considered and declined. Kept, because rejected options are the most useful part of a record. |

`DATA-1` (keep the 12 MB database in-tree, no Git LFS) is **amended by ADR-0009**: its sizing premise
is superseded; its no-LFS, no-build-time-network and no-runtime-download properties are preserved.
`HOST-2` (Google Cloud Run) is the project's one fully superseded decision — see `KNOWLEDGE.md`.

## Creating a new ADR

1. Copy the closest existing ADR as a starting point — ADR-0003 for a decision settled by measurement,
   ADR-0012 for one gated on a user choice.
2. Number it `NNNN-kebab-title.md`, next free number, never reuse.
3. Fill in: Status · Context · Decision Drivers · Considered Options (with pros **and** cons) ·
   Decision · Rationale · Consequences (positive / negative / risks) · Implementation Notes · Related
   Decisions · References.
4. **Numbers over adjectives.** "458–491 ms against a 2,000 ms watchdog" beats "slow". If a number is
   assumed rather than measured, say so — the 10× Render CPU penalty in these ADRs is assumed and
   load-bearing.
5. Record the **rejected** alternatives and why. Several decisions in this project are deliberately the
   less obvious option; without the reasoning a future contributor will "fix" them (`PROC-8`).
6. Update this index and the decision index in `../KNOWLEDGE.md`.
7. To change an accepted decision, write a new ADR and set the old one to `Superseded`. Do not edit
   the old one.

## Review checklist

- [ ] Context explains the forcing problem, not just the choice
- [ ] All viable options considered, with honest cons on the winner
- [ ] Consequences include the negative ones and the named risks
- [ ] Every load-bearing number is sourced, and assumptions are labelled as assumptions
- [ ] "How to revisit" states a **trigger**, not a vague "later"
- [ ] Related ADRs and register ids linked both ways
- [ ] Index updated

## Where the rest of the record lives

| Artifact | What it holds | Tracked? |
|---|---|---|
| [`../KNOWLEDGE.md`](../KNOWLEDGE.md) | All 107 decisions, concepts primer, lessons learned | yes |
| [`../design/data-and-rag/DESIGN.md`](../design/data-and-rag/DESIGN.md) | The full recommended design these ADRs come from | yes |
| [`../design/data-and-rag/architecture.html`](../design/data-and-rag/architecture.html) | The system diagram | yes |
| [`../product-analysis.md`](../product-analysis.md) | Product, market and risk analysis (K1, K4, K7) | yes |
| `docs/research/decision-register-2026-12.md` | The 95-entry source register | **no — gitignored** |
| `docs/planning/refactor/audit-findings.json`, `docs/planning/refactor/plan.json` | Audit findings and the refactor plan | **no — gitignored** |

That last row is itself a finding: every recorded architecture decision lived in a gitignored file
that no clone or reviewer would ever have. `KNOWLEDGE.md` and this directory exist to fix that.
