# Architecture Decision Records

Architecture Decision Records for **WicketWise** — natural-language Q&A over IPL cricket via an LLM
text-to-SQL pipeline.

An ADR here records one significant decision: the context that forced it, the options weighed, the
choice, the honest trade-off, and the condition under which it should be revisited. ADRs are
*immutable once accepted* — to change a decision, write a new ADR that supersedes the old one.

**Start with [`../KNOWLEDGE.md`](../KNOWLEDGE.md).** It is the engineer's guide to this project: a
concepts primer, the full decision index (111 decisions, not just the 15 with ADRs), and lessons
learned. These ADRs are the depth behind its most load-bearing entries.

## Index

| ADR | Title | Status | Area | Date |
|---|---|---|---|---|
| [0001](0001-cricsheet-single-source-of-truth.md) | Cricsheet is the single source of truth for match and ball-by-ball facts | Accepted (direction) | data | 2026-12-18 |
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
| [0013](0013-llm-provider-groq-primary-gemini-embeddings.md) | Groq is the primary chat/SQL provider; a new Gemini key serves embeddings and fallback | Accepted (direction) | llm / provider | 2026-12-18 |
| [0014](0014-route-based-frontend-navigation.md) | Route segments, not React state or search params, carry feature identity | Proposed | frontend / navigation | 2026-12-18 |
| [0015](0015-split-input-token-from-border-token.md) | `--input` is split from `--border` so control boundaries meet WCAG 1.4.11 | Proposed | frontend / accessibility | 2026-12-20 |

0001–0012 come from the data/RAG design run. 0013, 0014 and 0015 were taken afterwards, from
[`../planning/06-llm-provider.md`](../planning/06-llm-provider.md) and
[`../planning/05-frontend-ux-and-navigation.md`](../planning/05-frontend-ux-and-navigation.md) §4/§10.

`05` §10 drafted four summaries, lettered **ADR-A…ADR-D**, and all four now have a home: **ADR-A** is
ADR-0014, **ADR-B** is ADR-0015, and **ADR-C** (shared links pre-fill, never auto-run) and **ADR-D**
(in-flight requests live in the dashboard layout) are carried as consequences inside ADR-0014 rather
than numbered separately — they are inseparable from the routing decision, while the token split is
not.

## Reading order

The first twelve are not independent. Read them in this order:

1. **0001 → 0002** — what the data is and which files it comes from.
2. **0003** — the load-bearing one. *Where cricket semantics live.* Everything from 0004 to 0007
   follows from it.
3. **0004 → 0005** — how the schema is shaped and keyed.
4. **0006 → 0007 → 0008** — the retrieval argument: what is stuffed, what is indexed, what is never
   embedded.
5. **0009 → 0010** — how the artifact ships, and the security boundary that constrains retrieval.
6. **0011 → 0012** — how correctness is judged, and how absence is expressed.

Then, before writing any of it:

7. **0013** — which provider actually runs the calls, and **why it re-opens step 4's premise.**
   0006 and 0007 were argued on "calls, not tokens, are the binding limit"; Groq inverts that. Read
   0013 *after* 0006/0007 so the inversion lands on an argument you already hold, but **before** any
   `DATA-*` or `LLM-*` implementation.
8. **0014 → 0015** — the frontend half, independent of 1–7: where feature identity lives, then the
   one token value that fails WCAG 1.4.11 today. 0015 is a Phase 0 fix and lands first in practice.

## Status vocabulary

| Status | Meaning |
|---|---|
| **Proposed** | Chosen direction, under review. The twelve `Proposed` ADRs here are planning artifacts: **nothing in them is implemented**, and `python_backend/` and `src/` are untouched. |
| **Accepted** | Decided and binding. Either already implemented, or restating a decision that is. ADR-0008 is the only one of these: it restates implemented `RAG-3`. |
| **Accepted (direction)** | The owner has accepted the direction and it is binding, but **nothing is implemented and it is not yet buildable** — it still depends on owner actions (approval, accounts, keys). ADR-0001 (awaiting approval of the data/RAG plan) and ADR-0013 (awaiting two provider accounts) are both in this state. |
| **Deprecated** | No longer relevant. |
| **Superseded** | Replaced by a later ADR. Kept, because the reasoning is the point. |
| **Rejected** | Considered and declined. Kept, because rejected options are the most useful part of a record. |

## Amendments to register decisions

| Register id | What changed | By |
|---|---|---|
| `DATA-1` | Keep the 12 MB database in-tree, no Git LFS — **sizing premise superseded**; its no-LFS, no-build-time-network and no-runtime-download properties are preserved | ADR-0009 |
| `RAG-3` | Restated and re-grounded with measurements — not changed | ADR-0008 |
| `LLM-1`, `LLM-2` | Gemini is no longer the only provider: chat/SQL move to Groq, `gemini-3.5-flash` becomes the fallback, embeddings stay Gemini on a **new key in a new Cloud project** | ADR-0013 |
| `LLM-7` | "Treat free-tier RPM, not cost, as the binding limit" — **premise reversed.** The primary provider is token-per-minute bound (~8K TPM), not request bound | ADR-0013 |
| `FE-11` | "Dashboard stays a `useState` feature switch; no route segments" — its own revisit trigger ("if shareable deep links become a requirement") fired. **Superseded in proposal** | ADR-0014 |
| `HOST-6` | Python 3.12 stays the build/deploy runtime; the "all verification runs in a container" half is amended — Docker is unavailable locally, so verification runs in `.venv` (3.14) with 3.12 parity enforced by CI | `HOST-10` (no ADR) |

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
- [ ] Related ADRs and register ids linked. ADR → register goes in *Related Decisions*; register → ADR
      goes in the **Amendments** table above, because the register itself is frozen and is not edited
- [ ] Index updated — this file **and** `KNOWLEDGE.md` Part 4, with the decision count bumped

## Where the rest of the record lives

| Artifact | What it holds | Tracked? |
|---|---|---|
| [`../KNOWLEDGE.md`](../KNOWLEDGE.md) | All 111 decisions, concepts primer, lessons learned | yes |
| [`../HANDOFF.md`](../HANDOFF.md) | Where the work stands, owner actions, environment quirks | yes |
| [`../design/data-and-rag/DESIGN.md`](../design/data-and-rag/DESIGN.md) | The full recommended design these ADRs come from | yes |
| [`../design/data-and-rag/architecture.html`](../design/data-and-rag/architecture.html) | The system diagram | yes |
| [`../design/navigation/`](../design/navigation/) | Current-state navigation map + the two candidates behind ADR-0014 | yes |
| [`../product-analysis.md`](../product-analysis.md) | Product, market and risk analysis (K1, K4, K7) | yes |
| [`../research/decision-register-2026-12.md`](../research/decision-register-2026-12.md) | The 95-entry source register, **frozen at 2026-12-17** | yes |
| [`../planning/`](../planning/) | `00-vision` · `01-requirements-and-capacity` · `02-data-sources` · `03-roadmap-and-tasks` · `04-pre-mortem` · [`05-frontend-ux-and-navigation`](../planning/05-frontend-ux-and-navigation.md) (→ ADR-0014, ADR-0015) · [`06-llm-provider`](../planning/06-llm-provider.md) (→ ADR-0013) · `tasks.json` | yes |
| [`../planning/refactor/`](../planning/refactor/) | `audit-findings.json` / `.md` (125 findings) and `plan.json` / `README.md` (the refactor plan) | yes |

**The register is frozen; this index is not.** `decision-register-2026-12.md` is a snapshot of the
record up to 2026-12-17 and is not updated in place — it carries no forward references to ADRs, and
three of its "decisions waiting to be made" have since been decided. For current status, read
`KNOWLEDGE.md` Part 4 and the Amendments table above, not the register.

The table used to read "gitignored" against the register and the refactor artifacts. That was the
finding that produced this directory: the **originals** lived under `.team/`, which is ignored at
`.gitignore:43`, so ninety-five recorded architecture decisions were invisible to every clone and every
reviewer. They were copied into `docs/research/` and `docs/planning/` in `9aea145` and `93f1d76`, and
every row above is tracked today. `KNOWLEDGE.md` and this directory exist because that gap existed.
