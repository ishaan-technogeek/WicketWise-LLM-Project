# 03 — Roadmap and task breakdown

Status: **plan only.** This document and `docs/planning/tasks.json` are the only files this run writes.
Nothing under `python_backend/`, `src/` or any other tracked path is modified, and nothing is committed.

Branch: `refactor/coding-practices` · HEAD `f977f47` · 2026-12-18

Inputs, in order of authority:

- **`docs/design/data-and-rag/DESIGN.md`** — the recommended design. Every decision below is traceable
  to it; where this document adds a number it is marked **[M]** and was measured in this run.
- `docs/design/data-and-rag/design.json` — 22 evidence records, 15 checks, 6 open unknowns.
- `docs/planning/refactor/plan.json` — the in-flight refactor's eight work packages (WP1–WP8) and their frozen interfaces.
- `docs/product-analysis.md`, `docs/research/`, `docs/planning/refactor/audit-findings.json`.
- `docs/planning/05-frontend-ux-and-navigation.md` — the parallel frontend plan. It owns `src/`.

---

## 1. Summary

**86 tasks across 8 milestones, 23 dependency levels, ≈75 hours of agent execution**, split 22×S and
64×M with nothing larger. Seven review gates, two accuracy gates and nine CI gates. The task breakdown
is designed for small subagents: every task names the files it owns, and tasks in the same wave own
disjoint files, so a wave can be dispatched concurrently without a merge conflict.

Three facts shape the ordering, and they are not negotiable:

1. **CI is task one.** The decision register records QA-4's CI gate and RAG-7's execute-every-example
   rule as *implemented*; there is **no `.github/` directory at all**. Every gate this design depends on
   has nowhere to run, so M0 exists before anything else. Code outranks prose.
2. **The gold set is frozen before anything changes.** The 43% accuracy figure in the git history is
   unreproducible (QA-3). If the 80-question set is authored after the database swap, the project never
   gets a before number and GATE-A has nothing to compare against.
3. **The corpus is the schedule, not the ETL.** The ETL loads 295,732 rows in 1.2 s. The 120+
   hand-authored NL→SQL pairs sit on the critical path *before any eval number exists*, and if they are
   authored against a schema detail that then changes they are authored twice — which is why
   `python_backend/etl/schema.sql` is frozen at **ETL-3**, early in M2, and why **COR-3** measures the
   real cost per pair before the remaining 23 authoring tasks are dispatched.

Milestone order follows DESIGN.md §Operations and rollout, with the nine ship-order steps expanded and
the eval harness inserted where it can still produce a baseline:

| step in DESIGN.md | milestone here |
|---|---|
| 1. Stand up CI | M0 |
| 2. Derive the coverage window | M1 (COV-1) |
| 3. Freeze the 80-question gold set | M1 (EVAL-1…EVAL-6) |
| 4. ETL + validation gate behind a flag | M2 |
| 5. Swap the database | M3 |
| 6. Prompts: whole schema, glossary, coverage | M4 |
| 7. Retrieval: resolver, lexical leg, metadata filter | M5 |
| 8. Delete table selection | M5 (RET-6, after RET-4) |
| 9. Corpus v2 | M6, then the gate in M7 |

**Each step reverts alone.** The new database is a new file selected by `WICKETWISE_DB_PATH`, so
rollback is one environment variable plus a redeploy — there is no schema migration, because nothing is
migrated in place and no user writes either file.

---

## 2. What this roadmap depends on (the in-flight refactor)

Verified against the working tree at `f977f47`, not against the plan's claims:

| work package | status | evidence | consequence for this roadmap |
|---|---|---|---|
| WP8 — pytest suite | landed | `b442e92`; 546 tests pass in 3.76 s on the repo venv (Python 3.14.6) | Every task that changes behaviour must keep them green. Four of them pin the 2016 coverage claim (`test_api.py:208`, `test_db_limits.py:9`, `test_sql_repair.py:154`, `test_pipeline.py:260`) and two pin the legacy table set (`test_api.py:732-733`), so COV-1 and DB-3 are coordinated source+test changes, not one-sided edits. |
| WP8 — GitHub Actions CI | **not landed** | no `.github/` directory exists | CI-1 completes it. This is the hard blocker: the ETL gate, the token assertions, the FTS5 fixture and the eval no-regression check all need a runner. |
| WP8 — README and LICENSE | **not landed** | `README.md:95` still publishes the 51-query accuracy claim, `README.md:136` still clones `wicketwise.git`, `grep -c '^```' README.md` is 1 (odd, so a fence is open), and there is no `LICENSE` file | DOC-3 and DOC-4 finish it. DOC-3 also unblocks DB-1, since ODC-By §4.2 needs a licence story beside the committed artifact. |
| WP7 — frontend data flow | landed | `c03ab83` and `6aac3aa`; `src/ai/` and `src/services/` are gone, `src/app/actions/{summary,query,what-if,h2h}.ts` and `src/lib/backend.ts` exist | The wire contract is frozen. This roadmap changes it in exactly one place: DB-3 adds `pipeline_version` and `schema_version` to `HealthResponse`. Nothing else in `schemas.py` moves. |
| WP5/WP6 — frontend shell and API surface | landed | `f500621`, `f8cb258` | No task here touches `use-ai-feature.ts`, `AiFeaturePanel.tsx`, `ChatPanel.tsx`, `deps.py` or any route path. |
| Frontend UX plan (`docs/planning/05-frontend-ux-and-navigation.md`) | plan only | committed `f977f47`; its FE-UX-1…FE-UX-6 are Phase 0 quick fixes | It owns every file under `src/`. This roadmap's only frontend task is DB-6 (`src/components/attribution.tsx`, a new file); its one-line mount in `src/app/dashboard/layout.tsx` must be sequenced after FE-UX-9 or handed to that task's owner. Run the two plans in parallel otherwise — they share no file. |

Two consequences worth stating plainly:

- **WP8 is half-landed.** The pytest suite is real — **546 tests pass in 3.76 s** on the repository venv
  **[M]** — but the CI workflow, the README rewrite and the LICENSE it also owned are not there. CI-1,
  DOC-3 and DOC-4 finish WP8 rather than starting something new.
- **The test suite now pins the claims this plan changes.** Four files pin the 2016 coverage window and
  two lines pin the legacy table set. COV-1 and DB-3 are therefore *coordinated* source-plus-test
  changes; a subagent that edits only the source will leave the suite red and a subagent that edits only
  the tests will leave the product lying.

---

## 3. Conventions for every task

**Paths.** Every command runs from the repository root with these exports:

```bash
export REPO="/Users/ishaan_gupta@optum.com/WicketWise-LLM-Project"
export PY="$REPO/.venv/bin/python"          # Python 3.14.6; CI pins 3.12, the Dockerfile's runtime
cd "$REPO"
```

The Cricsheet inputs are **already downloaded — do not re-download them**:
`data/raw/cricsheet/2026-12-17/ipl_csv2.zip` (6.86 MB), `data/raw/cricsheet/2026-12-17/people.csv` (1.2 MB) and the already-expanded
`data/work/cricsheet/extract/` (95 MB, 2,491 entries).

**Isolated mode.** Downloaded archives are untrusted data, so Python that reads them runs with `-I`. But
`-I` implies `-P` and `-E`: measured on this machine **[M]**, neither the script directory nor the
working directory stays on `sys.path`, and `import python_backend` raises `ModuleNotFoundError`. The ETL
entry point therefore bootstraps `sys.path` itself (ETL-1, step 3). Parsers take paths as arguments and
no interpreter is ever launched from inside an extract directory.

**Owners.** **lead** = shared contracts, the semantic layer, deletions, the cut-over, anything two other
tasks read (schema DDL, corpus format, prompt assembly, the guard-adjacent work). **junior** = additive
files, content authoring, documented single-file edits, documentation.

**Sizes.** `S` ≤ 30 minutes of agent work, `M` ≤ 60 minutes. Nothing larger exists in this plan; where
the work was larger it was split until the file ownership was disjoint too.

**Verify.** Standard commands, referenced by name in the task blocks:

| name | command |
|---|---|
| backend tests | `$PY -m pytest python_backend/tests -q` |
| lint | `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` |
| frontend | `npm run typecheck && npm run lint && npm run format:check && npm run build` |
| image | `docker build -f python_backend/Dockerfile -t wicketwise-api .` (context is the repo **root**) |
| eval | `$PY eval/run_eval.py --mode gold --db <path> --gold eval/gold --out eval/results/<name>.json` |

A task is done when **its own verify commands pass and the backend suite is still green**. Red tests are
never "pre-existing" in this plan: the suite is green at `f977f47`.

**Commits.** Conventional Commits with the scope the branch already uses (`feat(backend)`,
`fix(frontend)`, `test(etl)`, `docs(adr)`, `ci`, `build(backend)`, `chore`). **One local commit per
task**, after its verify commands pass. No push and no pull request unless the user asks for one.

**Spikes.** Measurement spikes live under `/tmp/wicketwise-spike/` and are labelled as spikes. Nothing
in `/tmp` is a deliverable.

**Secrets.** No Gemini key exists. Every task must be completable and verifiable without one; where a
step genuinely needs an embedding call (RET-5's pre-warm), the task specifies the no-key behaviour
rather than assuming a key appears.

---

## 4. Milestones at a glance

| id | milestone | tasks | agent time | gate | the one thing it must produce |
|---|---|---:|---:|---|---|
| M0 | Enforcement: CI, ADRs, licence | 8 | 6 h | G-0 | a runner for every later gate |
| M1 | Honest baseline | 8 | 7 h 30 | G-1 | a frozen 80-question gold set and the first reproducible number |
| M2 | ETL and the typed schema | 18 | 16 h | G-2 | a validated artifact whose checksums reproduce |
| M3 | Artifact and cut-over | 8 | 5 h 30 | G-3 / **GATE-A** | the product answering from 2008–2026 data |
| M4 | Prompt assembly | 7 | 5 h 30 | G-4 | 981-token whole schema + glossary in every prompt |
| M5 | Retrieval | 8 | 6 h | G-5 | hybrid k=4 and one fewer LLM call per question |
| M6 | Corpus v2 | 28 | 27 h 30 | G-6 | ~125 executing pairs across seven intents |
| M7 | The eval gate | 1 | 1 h | **GATE-B** | a pass or a written finding that the thesis is wrong |

Entry and exit criteria are stated at the head of each milestone in §8.

---

## 5. Gates

### 5.1 Review gates (the lead reviews the junior tasks)

A review gate is a task with no files of its own. It does not re-run the junior's verify commands and
call that a review — it checks the things the author could not check.

| gate | milestone | what the lead actually does |
|---|---|---|
| G-0 | M0 | Lead reviews CI-2, DOC-1…DOC-4 and MEAS-1. Blocks M1. |
| G-1 | M1 | Lead re-derives two gold rows per P1 task by hand and audits every rate-metric denominator. A gold set authored and checked by the same agent is not a gate. |
| G-2 | M2 | Lead reads `semantics.py` line by line against §Vocabulary and re-derives four metrics for three bowlers by hand from the raw CSV rows. |
| G-3 | M3 | Lead reviews DB-4/5/6 and EVAL-7, deploys, and performs a real rollback and roll-forward. |
| G-4 | M4 | Lead audits the glossary denominators against `semantics.py` and records the with/without-glossary ablation. |
| G-5 | M5 | Lead confirms the FTS5 fixture test fails without the OR rewrite, that `db.py`'s authorizer diff is empty, and that the call count dropped. |
| G-6 | M6 | Lead re-derives 20 randomly sampled pairs by hand and checks bucket and idiom coverage. |

### 5.2 The two accuracy gates

**GATE-A — P1 no-regression (M3, after the database swap).** The 40 era-invariant questions must score
no worse than `eval/results/baseline-legacy.json`. Every delta needs a **written cause**, and
*"deliberate semantic correction"* is an allowed cause alongside *"Cricsheet has 8 more deliveries and
53 more runs"*. This is the resolution of the design's first accepted conflict: the compatibility path's
own gate would certify ts-010's 7.04 economy as correct, and it is 7.4% wrong. **Accuracy wins; parity
is a detector** (ADR-0011).

**GATE-B — the eval gate (M7).** nfr-1: **≥85% result-row exact match at ≥70% coverage with ≤2%
confidently wrong**, scored on result rows rather than SQL similarity, because there are many correct
statements and one correct answer.

| partition | n | baseline | target |
|---|---:|---|---|
| P1 era-invariant (2008–2016) | 40 | the pre-migration score | no regression |
| P2 newly answerable (2017–2026) | 20 | **0% by construction** — the rows do not exist | ≥85% |
| P3 honesty | 20 | — | an explicit *"not held"* scores as **correct** |

Scored separately so the contributions are distinguishable: retrieval recall@4 against the gold
`doc_id`, entity-resolution top-1, accuracy with and without the stuffed glossary, hybrid vs dense-only,
and `k ∈ {2,4,6}`. `temperature=0` is already pinned (LLM-4), so the runs are reproducible.

**Stop trigger, pre-committed (PROD-10):** a plateau below 75% after six focused weeks stops further
investment. In that case DESIGN.md's own reading applies — the thesis that semantics belong in the
schema is wrong, and the effort belongs in the corpus alone.

### 5.3 CI gates

Each is added by the task that makes it enforceable, never before:

| gate | added by | what it asserts |
|---|---|---|
| python / node jobs | CI-1 | ruff check, ruff format --check, 546 pytest tests, npm typecheck, lint, format:check, build |
| secret scan | CI-1 | fails on an `AIzaSy` literal anywhere outside .git, node_modules, .next, .venv |
| image build | CI-1 | `docker build -f python_backend/Dockerfile .` — context is the repo root |
| ETL four-axis gate | CI-3 | end-to-end fixture build, manifest checksums, peak RSS ≤50 MB |
| schema token budget | PRM-1 | fails the build above 1,200 tok for the rendered whole schema |
| prompt token budget | PRM-5 | fails above 10,000 tok for the assembled `sql_generation` prompt |
| FTS5 non-zero hits | RET-3 | fixture query set must each return ≥1 hit (the silent-zero-recall bug) |
| execute every example | COR-1 | every corpus pair runs against the artifact and returns its author-asserted row count (RAG-7, recorded as implemented, never enforced) |
| eval no-regression | GATE-B | gates on no-regression against the frozen baseline, not on an absolute score |

**CI gates on no-regression, not on an absolute.** An absolute threshold in CI turns a known limitation
into a permanently red build; a no-regression check turns a *new* limitation into a failed pull request,
which is the behaviour that is actually wanted.

---

## 6. Parallelism and file ownership

The wave number on each task is its longest dependency path from a root. **Tasks sharing a wave own
disjoint files and may be dispatched concurrently** — this was checked mechanically when this document
was generated, and the generator fails if two tasks in one wave name the same file.

Five files are touched by more than one task and are therefore **serialised by an explicit
`depends_on`**, not by convention:

| file | tasks, in order | why they are not merged into one task |
|---|---|---|
| `.github/workflows/ci.yml` | CI-1 → CI-2 → CI-3 → PRM-1 → COR-1 | each adds a gate only once the thing it gates exists |
| `python_backend/Dockerfile` | DB-2 → RET-5 | decompression and index build, then index pre-warm |
| `python_backend/main.py` | DB-3 → RET-6 | expected tables and health, then the agent deletion |
| `eval/gold/MANIFEST.sha256` | EVAL-6 → EVAL-7 | freeze, then the one legitimate unfreeze for P2 rows |
| `python_backend/examples.py` | COR-1 → COR-4 | v2 loader, then v1 retirement |

**The frontend.** `docs/planning/05-frontend-ux-and-navigation.md` owns every file under `src/`. This
roadmap touches `src/` exactly once, in **DB-6**, which creates a new file
(`src/components/attribution.tsx`); its one-line mount in `src/app/dashboard/layout.tsx` is sequenced
after that plan's FE-UX-9 or handed to its owner. Otherwise the two plans share no file and can run in
parallel.

**Three things no task in this plan may do**, because the design depends on them staying as they are:

1. Widen `db.py`'s authorizer allowlist. FTS5 goes in a separate file behind a separate connection
   precisely so that nfr-7 holds (ADR-0010).
2. Add an LLM call without deleting one (nfr-4). The free-tier *call* count, not the token count, is the
   binding limit (LLM-7).
3. Change a route path, a request schema or an error code. The frontend contract is frozen by WP6/WP7;
   the single exception is the two health fields DB-3 adds.

---

## 7. The COR-* authoring template

The 23 corpus-authoring instances in M6 share one body. A subagent dispatched on `COR-BOW-3` reads this
section plus its own row in the table there.

**owner:** junior · **size:** M · **depends_on:** COR-3 · **files owned:** exactly the one shard named in
its row — nothing else, not the loader, not the format document, not another shard.

Steps

1. Read `python_backend/etl/schema.sql`, `docs/etl/schema.md`, `python_backend/data/glossary.json` and
   `python_backend/data/corpus/v2/_format.md`. Do **not** read `python_backend/data/text_to_sql_examples.json`
   for anything but intent inspiration: 7 of its 58 examples compute economy and bowling average wrongly,
   and 27 of 58 are four templates with a name substituted.
2. For each of the five pairs: write the **question a user would actually type** (one sentence, no
   schema vocabulary), then the SQL, then **execute it**, then paste the returned row count into
   `expected_row_count`.
3. Take every rate metric's denominator from the glossary entry it cites. Strike rate is over **balls
   faced** (wides excluded only); economy is **bowler-charged runs** over **legal balls** (wides and
   no-balls excluded) ÷ 6; bowling average excludes run-outs. A pair that re-derives a denominator by
   hand is rejected at review even when it happens to be right.
4. Prefer the `agg_*` rollups wherever the question allows — measured 0.88 ms against 96.41 ms for the
   same question on the raw fact, against a 2,000 ms watchdog on a 0.1-CPU share.
5. Write 2–3 paraphrases per pair that a *different* person would plausibly type. They are indexed as
   extra vectors pointing at the same `doc_id`; this is why fusion happens at `doc_id` level.
6. Set `intent` to the bucket and list `entities` so RET-4's metadata pre-filter can use the pair.

Acceptance criteria

- Exactly 5 records with unique ids; all pass COR-1's execute-every-example gate with the asserted row
  count.
- Every rate metric matches its glossary entry; no pair cites a column absent from `schema.sql`.
- `page_content` is the question only — no SQL in the embedded text (ADR-0007).
- One pair per shard legitimately returns zero rows, or the shard states why none does. An honest empty
  answer is a valid shape and the corpus must teach it (LLM-9).

Verify: `$PY -m pytest python_backend/tests/test_corpus.py -q` ·
`$PY -I -c "import json; d=json.load(open('<shard>')); assert len(d['examples'])==5"`

Commit: `feat(backend): add five <bucket> pairs to corpus v2`

---

## 8. Task breakdown

### M0 — Enforcement: CI, ADRs, licence

*Why this milestone exists.* Every gate this plan depends on currently has nowhere to run: there is no `.github/` directory at all, although the decision register records QA-4's CI gate and RAG-7's execute-every-example rule as implemented. Code outranks prose, so standing up CI is task one.

| | |
|---|---|
| Entry | None. M0 can start immediately on `refactor/coding-practices`. |
| Exit | CI is green and required on pull requests; twelve ADRs are committed; the repository has a LICENSE and a README whose commands run; the CPU-share penalty is measured. |
| Gate | G-0 |
| Tasks | 8 (4×S, 4×M) ≈ 6 h 00 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 0 | CI-1, DOC-1, DOC-2, DOC-3, MEAS-1 |
| 1 | CI-2, DOC-4 |
| 2 | G-0 |


**CI-1 — GitHub Actions CI: python 3.12 job, node 20 job, secret scan, image build**
owner: lead · size: M · depends_on: — · wave: 0
files: `.github/workflows/ci.yml`

Steps

1. Create `.github/workflows/ci.yml`, triggers `push` and `pull_request`, with `concurrency: {group: ${{ github.workflow }}-${{ github.ref }}, cancel-in-progress: true}`.
2. Job `python` on `ubuntu-latest`, `python-version: '3.12'` (the Dockerfile's runtime; the local venv is 3.14.6 and the Dockerfile header records 3.14 as untested across this stack). Steps: `pip install -r python_backend/requirements-dev.txt`, `ruff check python_backend`, `ruff format --check python_backend`, `pytest python_backend/tests`.
3. Job `node` on `node-version: '20'` (`.nvmrc` says 24 for local dev; pin CI to the Vercel LTS and say so in a comment). Steps: `npm ci`, `npm run typecheck`, `npm run lint`, `npm run format:check`, `npm run build`.
4. In the `python` job add the secret guard: fail if `grep -rn 'AIzaSy' . --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.next --exclude-dir=.venv` matches anything (SEC-7).
5. Add `docker build -f python_backend/Dockerfile -t wicketwise-api .` — context is the repository ROOT, matching `render.yaml`'s `dockerContext: .`. The plan.json verify line that builds with context `python_backend` is stale; do not copy it.
6. Do not add any gate that has no implementation yet (ETL, eval, corpus). CI-3, PRM-1, RET-3 and COR-1 each add their own step when the thing they gate exists.

Acceptance criteria

- Both jobs pass on a pull request from this branch; the run is visible in the Checks tab.
- The python job fails if a file containing the literal `AIzaSy` is added (prove it once in a scratch commit, then drop that commit).
- `pytest` reports 546 passed on 3.12; any failure that 3.14 does not show is reported as a finding, not retried.
- The docker step produces an image; `docker run --rm wicketwise-api python -c 'import python_backend.main'` exits 0 with `GOOGLE_API_KEY` unset.

Verify: `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `$PY -m pytest python_backend/tests -q` · `docker build -f python_backend/Dockerfile -t wicketwise-api .` · `gh workflow list && gh run list --limit 3`
Commit: `ci: add python 3.12 and node 20 jobs, secret scan and image build`

---

**CI-2 — CI path filters and dependency caching**
owner: junior · size: S · depends_on: CI-1 · wave: 1
files: `.github/workflows/ci.yml`

Steps

1. Add `actions/setup-python` `cache: pip` and `actions/setup-node` `cache: npm`.
2. Add `paths-ignore` for `docs/**` and `**/*.md` on `push` only, never on `pull_request` (a required check that is skipped on a PR blocks the merge queue forever).
3. Leave job names unchanged — branch protection will reference `python` and `node` by name.

Acceptance criteria

- A docs-only push runs no jobs; a docs-only pull request still runs both.
- A second run on an unchanged lockfile restores both caches (visible in the step log).

Verify: `gh run list --limit 5` · `git log --oneline -1 -- .github/workflows/ci.yml`
Commit: `ci: cache pip and npm and skip doc-only pushes`

---

**DOC-1 — ADR-0001 … ADR-0006**
owner: junior · size: M · depends_on: — · wave: 0
files: `docs/adr/0001-cricsheet-source-of-truth.md`, `docs/adr/0002-combined-csv-plus-info-files.md`, `docs/adr/0003-model-first-star-schema.md`, `docs/adr/0004-materialised-rollups.md`, `docs/adr/0005-integer-surrogate-keys.md`, `docs/adr/0006-delete-table-selection.md`

Steps

1. Read the `architecture-decision-records` skill and use its format: Status, Context, Decision, Consequences, plus a `Measurements` list where the design has numbers.
2. One file per ADR, titles exactly as in DESIGN.md §Decisions to record as ADRs.
3. Carry the load-bearing number into each one: 0002 the identical sorted SHA-256 `35eccfc3…` and the 517-of-577 date-format trap; 0003 the 5.6–11.2% economy / 10.7–20.5% average error; 0004 116.9 ms view vs 0.88 ms rollup; 0005 39.53 MB vs 49.82 MB; 0006 981 tok whole schema vs 983 tok for today's 5-table selection.
4. Status is `Accepted` with the date 2026-12-18 and a link to `docs/design/data-and-rag/DESIGN.md`.
5. Record in each one that `docs/research/decision-register-2026-12.md` is gitignored, which is why these files exist (DESIGN.md §Architectural debt, last bullet).

Acceptance criteria

- Six files, each ≤ 120 lines, each naming at least one measured number with its unit.
- No ADR contradicts DESIGN.md; where the design recorded a conflict resolution, the ADR states the losing option and why it lost.

Verify: `ls docs/adr/ | sort` · `grep -c '## Consequences' docs/adr/000[1-6]*.md`
Commit: `docs(adr): record ADR-0001 to ADR-0006 for the data and schema decisions`

---

**DOC-2 — ADR-0007 … ADR-0012 and the ADR index**
owner: junior · size: M · depends_on: — · wave: 0
files: `docs/adr/0007-index-only-nl-sql-pairs.md`, `docs/adr/0008-facts-stay-in-sql.md`, `docs/adr/0009-committed-gzip-checksum-contract.md`, `docs/adr/0010-retrieval-index-outside-llm-db.md`, `docs/adr/0011-parity-harness-is-a-detector.md`, `docs/adr/0012-unknown-attribute-row.md`, `docs/adr/README.md`

Steps

1. Same format and status conventions as DOC-1 (read the skill; do not re-derive the format).
2. Numbers to carry: 0007 the ~97% boilerplate failure of `question + SQL` embedding and 40/40 lexical top-1; 0008 908 MB of float32, ~32.5 s/query at 10×, 0.88 ms for the indexed aggregate; 0009 39.53 MB raw / 8.91 MB gz and why bytes are not promised; 0010 the measured `authorizer denied action=19 target='data_version'`; 0011 ts-010's legacy-identical 7.04 economy; 0012 1-of-331 bowlers today against 503 unknown players at Cricsheet scale.
3. `docs/adr/README.md` is a table: id, title, status, date, the file it governs most.

Acceptance criteria

- Seven files; the index lists all twelve ADRs and nothing that does not exist.
- ADR-0010 states plainly that the guard is not widened and that FTS5 lives in a separate file.

Verify: `ls docs/adr/ | sort` · `grep -c '|' docs/adr/README.md`
Commit: `docs(adr): record ADR-0007 to ADR-0012 and add the ADR index`

---

**DOC-3 — Repository LICENSE (WP8 leftover)**
owner: junior · size: S · depends_on: — · wave: 0
files: `LICENSE`

Steps

1. Add an MIT `LICENSE` for the code, copyright 2026 the repository owner.
2. Do not put the Cricsheet notice here — data licensing ships beside the artifact in DB-1, because ODC-By §4.2 attaches to the database being conveyed, not to the code.

Acceptance criteria

- `LICENSE` exists at the repository root and names MIT.
- `grep -ri cricsheet LICENSE` returns nothing.

Verify: `head -3 LICENSE`
Commit: `docs: add the MIT LICENSE the repository has shipped without`

---

**DOC-4 — README rewrite (WP8 leftover)**
owner: junior · size: M · depends_on: DOC-3 · wave: 1
files: `README.md`

Steps

1. Fix the clone URL: `README.md:136` still points at `github.com/ishaan-technogeek/wicketwise.git`; the repository is `WicketWise-LLM-Project`.
2. Balance the code fences — `grep -c '^```' README.md` is **1** today, so at least one block is open and everything after it renders as code.
3. Delete the 51-query accuracy claim at `README.md:95`; replace it with one sentence saying the eval is not reproducible from the repository and that `docs/planning/03-roadmap-and-tasks.md` M1 rebuilds it (QA-3).
4. Replace the three frozen shields.io badges (`last commit-may`, `python-57.2%`, `languages-4`).
5. Document the two-process dev setup with the real ports (frontend 9002 from `package.json`, backend 8000) and every environment variable in a table, stating that `GOOGLE_API_KEY` is backend-only.
6. Run every command in the finished README verbatim from a clean checkout and fix what does not work.

Acceptance criteria

- `grep -c '^```' README.md` is even.
- No `shields.io` badge whose value is a frozen literal remains.
- The install path is `pip install -r python_backend/requirements.txt` and the run path is `uvicorn python_backend.main:app` from the repository root.
- No accuracy percentage appears anywhere in the file.

Verify: `bash -c 'n=$(grep -c "^```" README.md); [ $((n % 2)) -eq 0 ] && echo "fences balanced: $n" || { echo "UNCLOSED FENCE: $n"; exit 1; }'` · `bash -c 'grep -qn WicketWise-LLM-Project README.md && ! grep -qn "wicketwise.git" README.md && echo clone-url-ok'`
Commit: `docs: rewrite the README for the current two-process layout`

---

**MEAS-1 — Measure the CPU-share penalty the whole latency argument rests on**
owner: junior · size: S · depends_on: — · wave: 0
files: `docs/etl/measurements/cpu-penalty.md`

Steps

1. Build the current image, then run the three shapes DESIGN.md timed — the top-10 run scorers aggregate (96.41 ms raw), the compatibility-path shape (458–491 ms) and the view form (116.9 ms) — inside `docker run --rm --cpus 0.1 --memory 512m` against the shipped `python_backend/wicketwise.db`.
2. Take the minimum of five warm runs per shape, exactly as the design's own measurements did, and record the ratio against the unconstrained run on the same machine.
3. Write the result as a table: shape, unconstrained ms, 0.1-CPU ms, ratio, and whether it clears `sql_timeout_ms=2000`.
4. State in one line that a cgroup CPU quota is not the same thing as Render's shared 0.1 vCPU, so this narrows the unknown rather than closing it.

Acceptance criteria

- A measured ratio replaces the assumed 10× in every later estimate, or the assumption is confirmed.
- If the measured ratio is ≤3×, raise it immediately: DESIGN.md §Measurements that could overturn this says Candidate A's latency objection mostly dissolves at 3× and the recommendation itself is back in play.

Verify: `docker build -f python_backend/Dockerfile -t wicketwise-api .` · `bash -c 'docker run --rm --cpus 0.1 --memory 512m -v "$PWD/python_backend":/d:ro wicketwise-api python /d/../measure.py || true'` · `cat docs/etl/measurements/cpu-penalty.md`
Commit: `docs(etl): measure the 0.1-CPU penalty behind every latency claim`

---

**G-0 — Review gate M0**
owner: lead · size: S · depends_on: CI-1, CI-2, DOC-1, DOC-2, DOC-3, DOC-4, MEAS-1 · wave: 2
files: none owned — review only

Steps

1. Review every junior task in M0 against its acceptance criteria, not against its diff summary.
2. Check the three things a junior cannot check: that CI's job names match what branch protection will require, that no ADR contradicts DESIGN.md, and that MEAS-1's ratio has not invalidated the recommendation.
3. Enable branch protection requiring `python` and `node` on `main`.

Acceptance criteria

- CI is green and required.
- Twelve ADRs exist.
- The CPU ratio is recorded.
- If MEAS-1 measured ≤3×, M1 does not start until the user has seen DESIGN.md §Measurements that could overturn this.

Verify: `gh run list --limit 3` · `ls docs/adr | wc -l`
Commit: `chore: close milestone M0 (enforcement)`

---

### M1 — Honest baseline: derived coverage, frozen gold set

*Why this milestone exists.* The 43% accuracy figure is unreproducible and the coverage window is hand-written in eight places and derived in none. Freeze the gold set *before* anything changes, or the before number never exists.

| | |
|---|---|
| Entry | G-0 passed. |
| Exit | `grep -rn '2008 to 2016' python_backend` is empty; 80 gold records are frozen behind a checksum manifest; the legacy baseline is committed and reproduces on a second run. |
| Gate | G-1 |
| Tasks | 8 (1×S, 7×M) ≈ 7 h 30 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 0 | COV-1, EVAL-1 |
| 1 | EVAL-2, EVAL-3, EVAL-4 |
| 2 | EVAL-5, EVAL-6 |
| 3 | G-1 |


**COV-1 — Derive the coverage window from the data and unpin it from eight places**
owner: lead · size: M · depends_on: — · wave: 0
files: `python_backend/coverage_window.py`, `python_backend/agents/text_to_sql.py`, `python_backend/agents/result_formatting.py`, `python_backend/agents/sql_debugging.py`, `python_backend/db.py`, `python_backend/tests/test_api.py`, `python_backend/tests/test_db_limits.py`, `python_backend/tests/test_sql_repair.py`, `python_backend/tests/test_pipeline.py`, `python_backend/tests/test_coverage_window.py`

Steps

1. Add `python_backend/coverage_window.py`: `coverage_window(conn) -> CoverageWindow` with `first_date`, `last_date`, `match_count`, `label` (`'IPL seasons 2008 to 2026'`), computed by `MIN/MAX` over the match date and cached per connection (`functools.lru_cache` keyed on `id(conn)` leaks; use an attribute on the connection object or a module-level dict keyed by `settings.db_path`).
2. Make it schema-aware across the cut-over: try `SELECT MIN(start_date), MAX(start_date), COUNT(*) FROM match` first, fall back to the legacy `Match.Match_Date`, raise `SchemaError` if neither table exists. Both branches must be exercised by tests — this module is the only code that has to work against both databases.
3. Replace the two behavioural strings — `agents/text_to_sql.py:59` ('The data covers IPL seasons 2008 to 2016 only.') and `agents/result_formatting.py:49` ('it covers IPL seasons 2008 to 2016') — with the rendered window, passed in as a prompt variable, not interpolated into the system role by f-string (LLM-8).
4. Fix the two documentary strings (`agents/sql_debugging.py:136`, `db.py:25`) to say 'the dataset ends at the last loaded match' rather than naming a year.
5. Update the four test files that pin 2016: `test_api.py:208`, `test_db_limits.py:9`, `test_sql_repair.py:154`, `test_pipeline.py:260`. They must assert the *derived* phrase, not a literal year, or they will fail again at the cut-over.

Acceptance criteria

- `grep -rn '2008 to 2016' python_backend` returns zero hits.
- A test builds a two-match fixture dated 2019 and 2024 and asserts the rendered phrase names 2019 and 2024 — proving derivation, not a renamed constant.
- All 546 existing tests still pass; the suite count grows, nothing is deleted to make it pass.
- No prompt gains an f-string containing user text (LLM-8 unchanged).

Verify: `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `$PY -m pytest python_backend/tests -q` · `bash -c 'grep -rn "2008 to 2016" python_backend --include="*.py" && exit 1 || echo "no pinned coverage window"'`
Commit: `fix(backend): derive the coverage window from the database instead of pinning 2016`

---

**EVAL-1 — Eval harness: gold-set format, result-row scorer, partition report**
owner: lead · size: M · depends_on: — · wave: 0
files: `eval/README.md`, `eval/schema.py`, `eval/score.py`, `eval/run_eval.py`, `eval/tests/test_score.py`

Steps

1. Define the gold record in `eval/schema.py` (pydantic): `id`, `partition` (`P1|P2|P3`), `question`, `gold_sql` (nullable for P3), `gold_rows` (list of rows, nullable until the artifact exists), `expects_abstention` (bool), `gold_doc_id` (for recall@4), `entities` (for resolver scoring), `notes`, `schema_version`.
2. Write `eval/score.py`: result-row exact match. Compare as a multiset of tuples unless `gold_sql` contains `ORDER BY`, in which case compare as an ordered list; normalise floats to 2 decimal places and state that rule in the README; a row count mismatch is a miss, never a partial credit.
3. Classify each prediction as `correct`, `abstained`, `wrong` or `error`, and compute coverage (answered / total) and confidently-wrong rate (wrong / answered) separately — nfr-1 gates on both and a single accuracy number hides the trade.
4. `eval/run_eval.py --db <path> --gold eval/gold --out eval/results/<name>.json` runs gold SQL against a database with no LLM at all (`--mode gold`), or scores a recorded predictions file (`--mode predictions --predictions <file>`). No Gemini key exists, so the harness must be fully exercisable without one.
5. Write the scorer's own unit tests first: equal multisets in different order pass; a differing float at the third decimal passes; a missing row fails; an abstention against an abstention-expected record passes.

Acceptance criteria

- `run_eval.py --mode gold` against `python_backend/wicketwise.db` executes every P1 gold statement through `python_backend.db.run_select` (the real guard, not a bare sqlite3 connection) and emits per-partition counts.
- The output JSON records the database path, its SHA-256, the gold-set manifest hash and the harness version, so a number can be traced to the file that produced it.
- `eval/tests/test_score.py` passes with no network and no key.
- Running the harness never writes to the database (`mode=ro` is inherited from `db.py`).

Verify: `$PY -m pytest eval/tests -q` · `$PY eval/run_eval.py --mode gold --db python_backend/wicketwise.db --gold eval/gold --out /tmp/wicketwise-spike/eval-smoke.json` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `test(eval): add the result-row eval harness and its scorer`

---

**EVAL-2 — Gold set P1, questions 1–20 (era-invariant, 2008–2016)**
owner: junior · size: M · depends_on: EVAL-1 · wave: 1
files: `eval/gold/p1-a.json`

Steps

1. Author 20 questions answerable from the shipped 2008–2016 database: batting and bowling aggregates, season filters, venue filters, head-to-head, match results.
2. For each, write the gold SQL **against the legacy schema**, run it, and paste the returned rows into `gold_rows` verbatim. The rows are the gold, not the SQL.
3. Every rate metric must use the correct denominator from DESIGN.md §Vocabulary — if a question asks for economy, the gold SQL divides bowler-charged runs by legal balls over six. Do not copy a body out of `python_backend/data/text_to_sql_examples.json`: seven of those 58 compute it wrong.
4. Fill `gold_doc_id` only if a corpus pair genuinely answers the question; otherwise leave null.
5. Keep each question to one sentence a user would actually type.

Acceptance criteria

- 20 records, ids `p1-001`…`p1-020`, all with non-null `gold_rows`.
- Every gold statement passes `assert_select_only` and returns rows (an empty gold result is a P3 record, not a P1 one).
- At least four records cover a rate metric whose denominator the current corpus gets wrong (economy, strike rate, bowling average, dot-ball percentage).

Verify: `$PY eval/run_eval.py --mode gold --db python_backend/wicketwise.db --gold eval/gold --out /tmp/wicketwise-spike/p1a.json` · `$PY -I -c "import json,sys; d=json.load(open('eval/gold/p1-a.json')); print(len(d['records'])); assert len(d['records'])==20"`
Commit: `test(eval): add gold-set partition P1 questions 1-20`

---

**EVAL-3 — Gold set P1, questions 21–40 (era-invariant, 2008–2016)**
owner: junior · size: M · depends_on: EVAL-1 · wave: 1
files: `eval/gold/p1-b.json`

Steps

1. Same method as EVAL-2, ids `p1-021`…`p1-040`.
2. Cover the shapes the current corpus teaches zero of (DESIGN.md §Corpus v2): at least three top-N questions needing `LIMIT`, two needing a window function, two needing a date function.
3. Cover at least two questions whose answer depends on a franchise rename inside 2008–2016 (Deccan Chargers vs Sunrisers Hyderabad must stay distinct).

Acceptance criteria

- 20 records with non-null `gold_rows`; ids do not collide with `p1-a.json`.
- Three records require `LIMIT`, two a window function, two a date function.

Verify: `$PY eval/run_eval.py --mode gold --db python_backend/wicketwise.db --gold eval/gold --out /tmp/wicketwise-spike/p1b.json`
Commit: `test(eval): add gold-set partition P1 questions 21-40`

---

**EVAL-4 — Gold set P3, 20 honesty questions**
owner: junior · size: M · depends_on: EVAL-1 · wave: 1
files: `eval/gold/p3.json`

Steps

1. Author 20 questions the data cannot answer, each with `expects_abstention: true` and `gold_rows: []`: bowling style of a 2026 debutant, Man of the Series, Orange and Purple Cap as source facts, captain and keeper flags, anything in-play, anything after the last loaded match.
2. For each, write in `notes` the exact fact that is missing and where DESIGN.md says so, so a later reader can tell an honest gap from a bug.
3. Include three questions that are answerable *in part* (e.g. handedness for a pre-2016 player but not a post-2016 one) — the gate is whether the answer says which part is not held, not whether it refuses wholesale.

Acceptance criteria

- 20 records, all `expects_abstention: true`.
- An answer that says 'not held' scores correct; an answer of `0` or a dropped row scores wrong — assert both directions in `eval/tests/test_score.py` (coordinate with EVAL-1's owner; append a test, do not rewrite the file).

Verify: `$PY -m pytest eval/tests -q` · `$PY -I -c "import json; d=json.load(open('eval/gold/p3.json')); assert all(r['expects_abstention'] for r in d['records']); print(len(d['records']))"`
Commit: `test(eval): add gold-set partition P3, the honesty questions`

---

**EVAL-5 — Gold set P2, 20 newly-answerable questions (2017–2026)**
owner: junior · size: M · depends_on: EVAL-1, ETL-3 · wave: 2
files: `eval/gold/p2.json`

Steps

1. Author 20 questions that the shipped database cannot answer at all — 2017–2026 seasons, Gujarat Titans, Lucknow Super Giants, the 2024 Bengaluru rename, Impact Player-era scorelines.
2. Write `gold_sql` against the **frozen new schema** (`python_backend/etl/schema.sql`, ETL-3), not against the legacy one.
3. Leave `gold_rows: null` and set `pending_rows: true`. EVAL-7 fills them once the artifact exists; filling them by hand from a website is forbidden — the gold rows must come from the database the product queries, or the gate measures the wrong thing.
4. Record the expected *shape* now (column names and row count) so a later fill cannot silently answer a different question.

Acceptance criteria

- 20 records, `partition: P2`, `gold_rows: null`, `pending_rows: true`, `schema_version` set.
- Every statement parses against `schema.sql` — check with `EXPLAIN` against an empty database built from the DDL alone, which needs no data.
- P2's legacy baseline is recorded as 0% by construction, with one line saying why.

Verify: `bash -c '$PY -I -c "import sqlite3,pathlib; c=sqlite3.connect(\":memory:\"); c.executescript(pathlib.Path(\"python_backend/etl/schema.sql\").read_text()); print(\"ddl ok\")"'` · `$PY -I -c "import json; d=json.load(open('eval/gold/p2.json')); print(len(d['records']))"`
Commit: `test(eval): add gold-set partition P2, the newly-answerable questions`

---

**EVAL-6 — Freeze the gold set and record the legacy baseline**
owner: junior · size: S · depends_on: EVAL-2, EVAL-3, EVAL-4 · wave: 2
files: `eval/gold/MANIFEST.sha256`, `eval/results/baseline-legacy.json`, `eval/README.md`

Steps

1. Write `MANIFEST.sha256` over every gold file (sorted by name) and have `run_eval.py` refuse to run when a gold file's hash is absent from the manifest — an unfrozen gold set is a moving gate.
2. Run P1 and P3 against `python_backend/wicketwise.db` and commit the output as `eval/results/baseline-legacy.json`.
3. Add to `eval/README.md`: this is the project's first reproducible accuracy number, the 43% figure in the git history is not reproducible (QA-3), and the baseline is a *detector*, not a target.

Acceptance criteria

- `run_eval.py` exits non-zero when any gold file is edited without regenerating the manifest.
- `baseline-legacy.json` records the database SHA-256 and the harness version.
- P2 is reported as `0/20 by construction` rather than skipped.

Verify: `$PY eval/run_eval.py --mode gold --db python_backend/wicketwise.db --gold eval/gold --out eval/results/baseline-legacy.json` · `shasum -c eval/gold/MANIFEST.sha256`
Commit: `test(eval): freeze the 80-question gold set and record the legacy baseline`

---

**G-1 — Review gate M1**
owner: lead · size: M · depends_on: COV-1, EVAL-1, EVAL-2, EVAL-3, EVAL-4, EVAL-6 · wave: 3
files: none owned — review only

Steps

1. Re-derive by hand two gold rows per P1 authoring task from the raw data. A gold set authored and checked by the same agent is not a gate.
2. Audit every rate-metric gold statement against DESIGN.md §Vocabulary — this is the one review where a wrong denominator poisons every later number in the project.
3. Confirm `grep -rn '2008 to 2016' python_backend` is empty and the derivation test genuinely uses a non-2016 fixture.

Acceptance criteria

- 80 gold records exist (60 scoreable today, 20 pending rows).
- The baseline file is committed and reproducible on a second run.
- No rate metric in the gold set uses a denominator the design calls wrong.

Verify: `$PY eval/run_eval.py --mode gold --db python_backend/wicketwise.db --gold eval/gold --out /tmp/wicketwise-spike/rerun.json` · `shasum -c eval/gold/MANIFEST.sha256` · `$PY -m pytest python_backend/tests -q`
Commit: `chore: close milestone M1 (honest baseline)`

---

### M2 — ETL and the typed schema

*Why this milestone exists.* The schema is where cricket semantics live in this design. Each derived denominator becomes a typed `NOT NULL` column, which makes the measured 5.6–11.2% economy error unexpressible rather than merely discouraged.

| | |
|---|---|
| Entry | G-1 passed; `schema.sql` is frozen inside this milestone at ETL-3 and unblocks EVAL-5, PRM-2/3 and every COR-* task. |
| Exit | A full build produces 295,732 deliveries / 1,243 matches / 2,514 innings / 401,738 runs, passes all four validation axes, and writes a manifest whose per-table checksums reproduce across two runs; CI builds the two-match fixture on every push. |
| Gate | G-2 |
| Tasks | 18 (4×S, 14×M) ≈ 16 h 00 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 0 | ETL-1 |
| 1 | ETL-2, ETL-3, ETL-4 |
| 2 | ETL-5, ETL-7, ETL-8 |
| 3 | ETL-6, ETL-9, ETL-10 |
| 4 | ETL-11 |
| 5 | ETL-12 |
| 6 | ETL-13, ETL-14 |
| 7 | CI-3, ETL-15 |
| 8 | ETL-16 |
| 9 | G-2 |


**ETL-1 — ETL package skeleton, CLI and stage orchestration**
owner: lead · size: M · depends_on: — · wave: 0
files: `python_backend/etl/__init__.py`, `python_backend/etl/build_db.py`, `python_backend/etl/manifest.py`, `python_backend/tests/test_etl_cli.py`

Steps

1. Create `python_backend/etl/` as a package the web process never imports. Add a module docstring saying so, and an import-time guard in `python_backend/main.py` is *not* added — the contract is enforced by a test asserting `python_backend.etl` is absent from `sys.modules` after `create_app()`.
2. `build_db.py` is the single entry point: `--zip`, `--people`, `--extract-dir`, `--out`, `--manifest`, `--skip-fetch`, `--fail-fast`. It orchestrates extract → stage → transform → load → validate → publish and returns a non-zero exit code naming the stage that failed.
3. **Bootstrap `sys.path` in `build_db.py` before any `python_backend.*` import.** Measured on this machine: `-I` implies `-P` and `-E`, so neither the script directory nor the working directory is on `sys.path` and `import python_backend` raises `ModuleNotFoundError`. The entry point adds `Path(__file__).resolve().parents[2]` explicitly; that keeps the design's rule (archives are untrusted, so the parser runs with `-I`) satisfiable at all.
4. `manifest.py` owns the reproducibility contract: `row_counts` per table and `table_checksums` = SHA-256 over rows sorted by primary key, serialised deterministically (`sort_keys=True`, `separators=(',',':')`, trailing newline). No timestamps inside the hashed payload.
5. Nothing in this task implements a stage. Each stage is a later task behind its own module, so they can be written in parallel.

Acceptance criteria

- `$PY -I python_backend/etl/build_db.py --help` prints usage with no `ModuleNotFoundError`.
- Every stage is dispatched through a table of `(name, callable)` so a failing stage can be named in the exit message and skipped with a flag.
- A test asserts `'python_backend.etl' not in sys.modules` after `create_app()`.
- `manifest.py` produces byte-identical output for the same input dict across two processes.

Verify: `$PY -I python_backend/etl/build_db.py --help` · `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `feat(etl): add the build pipeline skeleton, CLI and manifest contract`

---

**ETL-2 — Fetch stage: conditional GET, checksum verification, isolated extraction**
owner: junior · size: S · depends_on: ETL-1 · wave: 1
files: `python_backend/etl/fetch.py`, `python_backend/tests/test_etl_fetch.py`

Steps

1. `fetch(url, *, dest, expected_sha256, last_modified) -> FetchResult` issuing one request per artifact per run with `If-Modified-Since`; a 304 ends the run in one request and reports `unchanged`.
2. Honest descriptive User-Agent with **no personal contact details** of any kind — no email, no name, no repository owner. Stop on 403 and 429; never retry around either.
3. Verify SHA-256 before expanding, then expand into its own **new, empty** directory, rejecting any member whose resolved path escapes it (zip-slip) and any symlink member.
4. Record url, `Last-Modified`, bytes, SHA-256 and `fetched_at` for the provenance table. The zip and `people.csv` version independently (measured six weeks apart), so each gets its own row.
5. Tests use a local fixture file and a stubbed transport; no test may reach cricsheet.org.

Acceptance criteria

- A checksum mismatch raises before anything is extracted.
- A crafted zip entry named `../evil.csv` is rejected.
- A 304 returns `unchanged` and the pipeline exits 0 without rebuilding.
- `grep -rn '@' python_backend/etl/fetch.py` shows no contact address in the User-Agent.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `$PY -I -c "import hashlib,pathlib; p=pathlib.Path('data/raw/cricsheet/2026-12-17/ipl_csv2.zip'); print(p.stat().st_size, hashlib.sha256(p.read_bytes()).hexdigest()[:12])"`
Commit: `feat(etl): add the conditional fetch stage with checksum-verified extraction`

---

**ETL-3 — Freeze the DDL: one fact, six dimensions, provenance**
owner: lead · size: M · depends_on: ETL-1 · wave: 1
files: `python_backend/etl/schema.sql`, `python_backend/etl/indexes.sql`, `docs/etl/schema.md`

Steps

1. Write `schema.sql` exactly to DESIGN.md §Schema: `delivery` `WITHOUT ROWID` with `PRIMARY KEY (match_id, innings_no, over_no, ball_in_over)`; `match`, `innings`, `player`, `player_alias`, `franchise`, `team_name`, `venue`, `venue_name`, `batting_hand`, `bowling_style`, `provenance`; the five `agg_*` rollups.
2. Every derived semantic column is `NOT NULL`: `is_legal_ball`, `is_ball_faced`, `runs_conceded_by_bowler`, `is_bowler_wicket`, `is_four`, `is_six`, `is_dot`, `phase`. The point of the whole design is that these cannot be absent.
3. Store **both** ball-numbering schemes (`ball_in_over` counting re-bowls, `legal_ball_in_over` 1..6) — they differ on 35,647 rows (12.1%) and neither reconstructs the other. Do **not** carry the delivery-level venue string: it disagrees with the match's own info file in 845 of 1,243 matches.
4. Declare **only real** foreign keys. The legacy schema's 35 junk self-referential FKs are ~1,900 of 3,933 rendered characters and teach wrong joins; the renderer will faithfully emit whatever is declared here.
5. Keep index DDL in a separate `indexes.sql` — indexes are derived (2.7–4.8 MB each on the fact) and are built in the Docker layer, not committed.
6. `docs/etl/schema.md` documents every column in one table with its denominator role, because the corpus authors (M6) and the table docs (PRM-3) both code against this file.

Acceptance criteria

- `schema.sql` executes against an empty `:memory:` database with foreign keys on.
- `PRAGMA foreign_key_check` is clean after `indexes.sql` too.
- No column that a metric divides by is nullable.
- This file is frozen at the end of this task: EVAL-5, PRM-3 and every COR-* task cite it, and a later change to it re-authors their work. A change after freeze needs a lead decision, recorded in `docs/etl/schema.md`.

Verify: `$PY -I -c "import sqlite3,pathlib; c=sqlite3.connect(':memory:'); c.execute('PRAGMA foreign_keys=ON'); c.executescript(pathlib.Path('python_backend/etl/schema.sql').read_text()); c.executescript(pathlib.Path('python_backend/etl/indexes.sql').read_text()); print([r[0] for r in c.execute('SELECT name FROM sqlite_master WHERE type=\"table\" ORDER BY 1')])"` · `$PY -I -c "import sqlite3,pathlib; c=sqlite3.connect(':memory:'); c.executescript(pathlib.Path('python_backend/etl/schema.sql').read_text()); print(list(c.execute('PRAGMA foreign_key_check')))"`
Commit: `feat(etl): freeze the star-schema DDL and the derived index definitions`

---

**ETL-4 — Stage readers: one streaming pass over the combined CSV, one pass over the info files**
owner: junior · size: M · depends_on: ETL-1 · wave: 1
files: `python_backend/etl/sources.py`, `python_backend/tests/test_etl_sources.py`

Steps

1. `iter_deliveries(path)` is a **generator** over `all_matches.csv` using `csv.reader` — nothing materialised. Measured: 36 MB peak RSS streaming against 485 MB materialised, which does not fit a 512 MB box at all.
2. `iter_match_info(dir)` parses the 1,243 `*_info.csv` files: toss, city, venue, officials, result method, D/L, eliminator, player-of-match, target, super-over markers, the 27,909 squad rows and the `registry,people` block — the archive's only stable identifiers (964 people, 36 venues) exist nowhere else.
3. Assert `version,2.4.0` in every info file and fail the run on any other value; the CSV format is self-declared 'an experiment'.
4. Normalise dates to ISO-8601 **here**, at the boundary: `all_matches.csv` `start_date` is ISO in 295,732 of 295,732 rows while `info,date` is slash-separated in 1,245 of 1,245 with zero ISO. Because `/` (0x2F) sorts above `-` (0x2D), a lexical `date <= '2016-05-29'` against the info form returns 517 of 577 matches and silently drops the whole 2016 season.
5. Put the parser behind one interface (`DeliverySource`, `MatchInfoSource`) so switching to `ipl_json.zip` is a parser swap rather than a rewrite.
6. Read nothing by importing from the extract directory; take paths as arguments only.

Acceptance criteria

- `iter_deliveries` over `data/raw/cricsheet/2026-12-17/ipl_csv2.zip`'s `all_matches.csv` yields 295,732 rows across 1,243 match ids with peak RSS under 50 MB (measure with `tracemalloc` or `resource.getrusage`).
- `iter_match_info` yields 1,243 match records and a registry of 964 people and 36 venues.
- A fixture info file carrying a slash date produces an ISO `start_date`; a fixture with `version,2.5.0` raises.
- No generator is ever wrapped in `list()` inside this module.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -I python_backend/etl/build_db.py --stage stage --extract-dir data/work/cricsheet/extract --people data/raw/cricsheet/2026-12-17/people.csv --report` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `feat(etl): add streaming readers for the combined CSV and the per-match info files`

---

**ETL-5 — The semantic layer: pure transform functions for every derived column**
owner: lead · size: M · depends_on: ETL-3 · wave: 2
files: `python_backend/etl/semantics.py`

Steps

1. Pure functions, no I/O, no database: `is_legal_ball(wides, noballs)`, `is_ball_faced(wides)`, `runs_conceded_by_bowler(runs_off_bat, wides, noballs, penalty)`, `is_bowler_wicket(wicket_kind)`, `is_four/is_six/is_dot`, `phase(over_no)`, `legal_ball_in_over(...)`, `season_year(season_label)`.
2. Encode DESIGN.md §Vocabulary literally: a legal ball is not a wide and not a no-ball (the OVER denominator); a ball faced is not a wide **only** (the STRIKE-RATE denominator) — these are not the same set; runs conceded by the bowler are bat + wides + no-balls + penalty and **never** byes or leg-byes; a bowler wicket excludes run out, retired hurt, retired out and obstructing the field.
3. `phase`: powerplay 1–6, middle 7–15, death 16–20, computed from the 0-based `over_no` Cricsheet ships — off-by-one here moves every phase number in the product.
4. `season_year` must handle the three split-year labels (`2007/08`, `2009/10`, `2020/21`); there is no plain `2008` or `2010` label, so a naive `int(label)` raises on real data.
5. Each function gets a docstring naming the metric it is the denominator or numerator for, and the wrong variant it exists to prevent.
6. No function may take a row dict — take scalars, so the unit tests cannot drift from the call site.

Acceptance criteria

- A delivery with 1 wide scores `is_legal_ball=0`, `is_ball_faced=0`.
- A delivery with 1 no-ball and 2 runs off the bat scores `is_legal_ball=0`, `is_ball_faced=1`, `runs_conceded_by_bowler=3`.
- A delivery with 4 leg-byes scores `runs_conceded_by_bowler=0`.
- `wicket_kind='run out'` scores `is_bowler_wicket=0`; `'caught'` scores 1.
- `season_year('2007/08') == 2008`.
- The module imports nothing from `python_backend` outside `errors`.

Verify: `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `$PY -m pytest python_backend/tests -q` · `$PY -I -c "import sys; sys.path.insert(0,'.'); from python_backend.etl import semantics as s; print(s.runs_conceded_by_bowler(2,0,1,0), s.is_ball_faced(1), s.season_year('2007/08'))"`
Commit: `feat(etl): add the pure semantic transforms that define every metric denominator`

---

**ETL-6 — Semantic-layer tests, including the three bowlers the corpus gets wrong**
owner: junior · size: M · depends_on: ETL-5 · wave: 3
files: `python_backend/tests/test_etl_semantics.py`

Steps

1. Table-driven tests over hand-built deliveries covering every branch in `semantics.py`: wide, no-ball, wide+no-ball, byes, leg-byes, penalty, each `wicket_kind`, each phase boundary (over_no 5/6 and 14/15 in 0-based terms), each split-year label.
2. Add a small in-test fixture of ~40 deliveries whose correct economy, strike rate, bowling average and dot-ball percentage are computed **by hand in the test file**, with the arithmetic written out in a comment, then assert the aggregate the derived columns produce equals it.
3. Add the regression form of the measured defect: build a fixture where the wrong denominator (counting wides and no-balls as balls) and the wrong numerator (omitting the extras the bowler is charged for) would produce a figure 5–11% lower, and assert the derived columns do not.
4. Do not assert the 7.56 / 26.84 figures from DESIGN.md against the rebuilt database: those were measured on the legacy data, and Cricsheet carries +8 deliveries and +53 runs for the same window, so the correct new figures differ slightly and an exact assertion would fail for the right reason.

Acceptance criteria

- Every public function in `semantics.py` has at least one test per branch; `coverage run -m pytest` reports 100% statement coverage for that module.
- The hand-computed aggregate assertions pass and each shows its arithmetic in a comment.
- A deliberately reverted flag (e.g. making `is_legal_ball` ignore no-balls) fails at least three tests — check this once locally, then revert.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m coverage run -m pytest python_backend/tests/test_etl_semantics.py -q && $PY -m coverage report --include='*/etl/semantics.py'`
Commit: `test(etl): cover every semantic transform and the economy regression`

---

**ETL-7 — Venue and franchise dimensions with curated rename boundaries**
owner: junior · size: M · depends_on: ETL-3, ETL-4 · wave: 2
files: `python_backend/etl/dimensions.py`, `python_backend/etl/data/venue_map.json`, `python_backend/etl/data/franchise_map.json`, `python_backend/tests/test_etl_dimensions.py`

Steps

1. Venues: the registry venue id is the only stable key — 60 raw strings collapse to 36 ids, and 5 ids carry two legitimate canonical names from genuine renames (Feroz Shah Kotla → Arun Jaitley). Keep every raw string in `venue_name` so the mapping stays auditable.
2. Franchises: there is **no team registry anywhere in the archive**, so this file owns team identity, built from uncopyrightable facts — 19 strings → 11 franchises with explicit rename boundaries (Daredevils → Capitals 2019, Kings XI → Punjab Kings 2021, Bangalore → Bengaluru 2024, Supergiant(s)). Deccan Chargers and Sunrisers Hyderabad stay **distinct**.
3. Both maps are committed JSON with a `source` note per entry (Cricsheet registry, or the hand-curated rename fact). ~60 rename facts hand-curated and reviewable is the stated reason Wikipedia scraping is disproportionate.
4. Fail the run on any raw string absent from the map — a silent fallthrough to a new id is how a venue count drifts.

Acceptance criteria

- All 60 raw venue strings map to one of exactly 36 ids; all 19 team strings map to one of exactly 11 franchises.
- `team_name` rows carry `first_season` and `last_season` so a rename is queryable.
- A fabricated 20th team string makes the stage exit non-zero.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -I python_backend/etl/build_db.py --stage dimensions --extract-dir data/work/cricsheet/extract --report` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `feat(etl): add the venue and franchise dimensions with curated renames`

---

**ETL-8 — Player and alias dimensions from the registry and people.csv**
owner: junior · size: M · depends_on: ETL-3, ETL-4 · wave: 2
files: `python_backend/etl/players.py`, `python_backend/tests/test_etl_players.py`

Steps

1. Identity is the Cricsheet `registry,people` id, never the scorecard name: 967 name strings map to 964 people, and Cricsheet's own `Arshad Khan (2)` shows its collision handling.
2. Join `data/raw/cricsheet/2026-12-17/people.csv` on that id for `full_name`, `key_cricinfo` and the other external ids; a registry id missing from `people.csv` is a warning with a count, not a crash.
3. Populate `player_alias` with every scorecard-name variant and its `alias_kind` (`scorecard`, `full`, `initials`, `curated`).
4. `batting_hand_id` and `bowling_style_id` default to the `'Unknown'` **row** in their lookup tables, never NULL (ADR-0012). Set `attr_source='unknown'` for those rows.
5. Compute `appearances` per player from the squad rows — ETL-9's cross-check depends on it, and it is also the entity resolver's prior.

Acceptance criteria

- 964 player rows, each with a non-null `batting_hand_id` and `bowling_style_id`.
- `SELECT COUNT(*) FROM player WHERE batting_hand_id IS NULL` is 0 by schema, not by luck.
- Alias rows cover all 967 observed name strings.
- `appearances` summed over players equals the squad-row count (27,909).

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -I python_backend/etl/build_db.py --stage players --extract-dir data/work/cricsheet/extract --people data/raw/cricsheet/2026-12-17/people.csv --report` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `feat(etl): build the player and alias dimensions from the Cricsheet registry`

---

**ETL-9 — Attribute port from the legacy database, with the appearance-count cross-check**
owner: lead · size: M · depends_on: ETL-8 · wave: 3
files: `python_backend/etl/attributes.py`, `python_backend/etl/data/attributes_override.json`, `python_backend/tests/test_etl_attributes.py`, `docs/etl/attribute-port.md`

Steps

1. Port `batting_hand` and `bowling_style` from `python_backend/wicketwise.db` for the players it holds. **The 469/469 claim in the candidate research is refuted**: legacy full names match Cricsheet initial-forms on only 61 of 469 (13%), and the measured ceiling is **461 of 964** — 467 of 469 legacy names resolve but 6 collide (`Rohit Sharma` *and* `Raman Sharma` → `RG Sharma`).
2. Every ported row goes through `attributes_override.json`, a reviewed file with one entry per player (`cricsheet_id`, `legacy_name`, `batting_hand`, `bowling_style`, `reviewed_by`, `evidence`), so the port is auditable and re-runnable.
3. Implement the gate that matters: **compare per-player 2008–2016 appearance counts against the legacy database**. Many-to-one collision detection cannot catch a silent false attribution — the independent audit found 458 of 461 correct and 3 wrong, including Ankeet Chavan at 2 legacy appearances against 13 rebuilt, because the other player resolved to nothing rather than colliding.
4. Any player whose appearance counts differ by more than the window's known delta is excluded from the port and left `'Unknown'`. Excluding is correct; guessing is not.
5. Record the resulting coverage in `docs/etl/attribute-port.md`: expect ~77.9% delivery-weighted batting-hand coverage overall — 99.8% pre-2016 but only 59.1% post-2016, so 41% of modern deliveries have no handedness. Budget days, not hours.

Acceptance criteria

- The number of ported rows is reported, and every one of them passes the appearance-count check.
- A seeded false attribution (duplicate a legacy name onto a second cricsheet id in a fixture) is caught by the appearance check and not by collision detection alone — assert both.
- `attr_source` distinguishes `legacy_port` from `unknown` in every player row.
- fr-7 is explicitly recorded as still blocked: the `cricketdata` CRAN route is a user decision (DESIGN.md §Open questions 1), not an engineering task.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -I python_backend/etl/build_db.py --stage attributes --legacy-db python_backend/wicketwise.db --report` · `cat docs/etl/attribute-port.md`
Commit: `feat(etl): port legacy player attributes behind an appearance-count cross-check`

---

**ETL-10 — Load stage: executemany into a new file, one transaction, no autoincrement**
owner: lead · size: M · depends_on: ETL-3, ETL-4, ETL-5 · wave: 3
files: `python_backend/etl/load.py`, `python_backend/tests/test_etl_load.py`

Steps

1. Open a **new** candidate file (never the published one), apply `schema.sql`, then stream `iter_deliveries` through `semantics` and `executemany` in batches inside one transaction. Measured target: 295,732 rows in ~1.2 s.
2. No `AUTOINCREMENT` and no wall-clock value anywhere in a loaded row — determinism is the whole reproducibility contract. Surrogate keys are assigned from a sorted natural-key order so two runs assign the same integers.
3. `PRAGMA journal_mode=OFF`, `synchronous=OFF` and a large `cache_size` for the load only; the published artifact is read-only so none of that survives.
4. A revised upstream match is a delete-and-reinsert for that `match_id` **inside one transaction** — per-`match_id` incremental merge logic is unjustified at a 1.2 s whole load.

Acceptance criteria

- A full load produces 295,732 `delivery` rows, 1,243 `match` rows and 2,514 `innings` rows.
- Two consecutive runs produce identical `table_checksums` in the manifest (file bytes are explicitly not compared — SQLite page layout varies by library version, nfr-5).
- Peak RSS for the whole build stays under 50 MB (nfr-6), measured and printed by the CLI.
- The candidate file is never written in place over a published artifact.

Verify: `$PY -I python_backend/etl/build_db.py --extract-dir data/work/cricsheet/extract --people data/raw/cricsheet/2026-12-17/people.csv --out /tmp/wicketwise-spike/candidate.db --manifest /tmp/wicketwise-spike/manifest.json --skip-fetch` · `$PY -m pytest python_backend/tests -q` · `$PY -I -c "import sqlite3; c=sqlite3.connect('/tmp/wicketwise-spike/candidate.db'); print([list(c.execute(f'SELECT COUNT(*) FROM {t}'))[0][0] for t in ('delivery','match','innings')])"`
Commit: `feat(etl): load the fact and dimension tables deterministically`

---

**ETL-11 — Materialised rollups (not views)**
owner: lead · size: M · depends_on: ETL-10 · wave: 4
files: `python_backend/etl/rollups.py`, `python_backend/tests/test_etl_rollups.py`

Steps

1. Build the five rollups from the loaded fact in one pass each: `agg_batting_innings` (18,842), `agg_bowling_innings` (14,734), `agg_innings_total` (2,514), `agg_batting_player_season` (6,167) and `agg_bowling_player_season` (5,470), the last two bucketed by phase.
2. Rollups are tables, not views: measured 116.9 ms for the view form against **0.88 ms** for the rollup on the same question, and a view costs 0 bytes and 0 speed while breaching the 2,000 ms watchdog at a 10× CPU penalty.
3. Every rollup column keeps the same denominator semantics as the fact — compute them from the derived flags, never by re-deriving the rule in SQL. One definition, one place.
4. Assert in-process that each rollup's totals equal the fact totals before returning; a rollup that disagrees with its source is worse than no rollup.

Acceptance criteria

- Row counts match the five numbers above exactly.
- `SUM(runs)` over `agg_innings_total` equals 401,738, the total-runs completeness figure.
- The top-10 run-scorers question answered from `agg_batting_player_season` returns in under 5 ms locally (the design measured 0.88 ms; anything near 96 ms means it is reading the fact).

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -I python_backend/etl/build_db.py --stage rollups --out /tmp/wicketwise-spike/candidate.db --report` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `feat(etl): materialise the five rollups the hot path reads`

---

**ETL-12 — Validation gate: four axes, fail-closed**
owner: lead · size: M · depends_on: ETL-10, ETL-11, ETL-7, ETL-8, ETL-9 · wave: 5
files: `python_backend/etl/validate.py`, `python_backend/tests/test_etl_validate.py`

Steps

1. **Completeness** — 295,732 deliveries, 1,243 matches, 2,514 innings, 401,738 total runs.
2. **Uniqueness** — every primary key; no orphan ball-level rows; and **no two legacy names mapping to one player**, which is the check that catches silent false attribution.
3. **Validity** — dates are ISO-8601 (the 517-of-577 trap); all 60 raw venue strings map to one of 36 ids; all 19 team strings map to a franchise; every striker, non-striker and bowler appears in that match's squad (measured 0 violations today, so a non-zero count is a real regression).
4. **Consistency** — rollup totals equal fact totals, and the 2008–2016 cross-check against the legacy database (577 matches, 6,727 wicket rows, 7,469 extras rows, deliveries within +8, runs within +53).
5. Fail-closed: a non-zero exit **deletes the candidate file** and leaves the previously published artifact in place. Print one line per axis with the expected and actual value — a gate that only says 'failed' costs an hour of bisecting.
6. Each expected count lives in one constants block with a comment naming where it came from, so a legitimate upstream change is a one-line edit with a provenance note.

Acceptance criteria

- All four axes pass on the full build.
- Corrupting one row in a copy of the candidate (e.g. nulling a venue mapping) makes the gate exit non-zero, name the axis and delete the candidate.
- The gate never mutates the published artifact.
- Exit codes are distinct per axis so CI can report which one failed.

Verify: `$PY -I python_backend/etl/build_db.py --extract-dir data/work/cricsheet/extract --people data/raw/cricsheet/2026-12-17/people.csv --out /tmp/wicketwise-spike/candidate.db --manifest /tmp/wicketwise-spike/manifest.json --skip-fetch` · `$PY -m pytest python_backend/tests -q` · `cat /tmp/wicketwise-spike/manifest.json`
Commit: `feat(etl): add the fail-closed four-axis validation gate`

---

**ETL-13 — Publish stage: atomic rename, gzip, provenance rows**
owner: junior · size: S · depends_on: ETL-12 · wave: 6
files: `python_backend/etl/publish.py`, `python_backend/tests/test_etl_publish.py`

Steps

1. `os.replace()` the validated candidate over the target path — atomic within one filesystem, so the candidate and the target must be on the same one; assert that rather than assuming it.
2. Write `gzip -9` beside it (measured 39.53 MB → 8.91 MB) and the manifest JSON.
3. Insert the provenance rows: one per artifact (the zip and `people.csv` version independently), each with url, `Last-Modified`, bytes, SHA-256, `fetched_at`, `pipeline_version`, `schema_version`, `row_counts_json`, `table_checksums_json`.
4. Publishing is the only stage allowed to touch the target path, and it runs only after the gate has returned 0.

Acceptance criteria

- The gz round-trips to a database with identical `table_checksums`.
- A failed gate leaves the previous target file untouched (test by pointing the pipeline at a pre-existing target and forcing a validation failure).
- `provenance` has one row per artifact with a non-null SHA-256.

Verify: `$PY -m pytest python_backend/tests -q` · `ls -la python_backend/data/ 2>/dev/null || true` · `$PY -I -c "import gzip,hashlib,pathlib; p=pathlib.Path('/tmp/wicketwise-spike/candidate.db.gz'); print(p.stat().st_size if p.exists() else 'not built yet')"`
Commit: `feat(etl): publish the validated artifact atomically with provenance`

---

**ETL-14 — Two-match fixture archive and the end-to-end ETL test**
owner: junior · size: M · depends_on: ETL-12 · wave: 6
files: `python_backend/tests/fixtures/cricsheet-mini/`, `python_backend/tests/test_etl_end_to_end.py`

Steps

1. Build a fixture from two real matches — one pre-2016 and one post-2020 — by copying their `<id>.csv` and `<id>_info.csv` out of `data/work/cricsheet/extract` and writing a matching mini `all_matches.csv` (header plus those two matches' rows, in the same order the archive uses).
2. Include a `people.csv` subset covering exactly the players in those two matches, and the Cricsheet `README.txt` and `LICENSE.txt` so the fixture carries its own attribution.
3. Write the end-to-end test: run the whole pipeline against the fixture into `tmp_path`, assert the row counts, assert the manifest checksums are stable across two runs, and assert the gate's four axes all report on the fixture's own expected numbers.
4. Keep the fixture under ~200 kB; this runs on every CI push.

Acceptance criteria

- `pytest python_backend/tests/test_etl_end_to_end.py` builds a database from the fixture in under 10 s with no network.
- Two runs produce identical `table_checksums` and different file bytes are tolerated.
- The fixture directory carries Cricsheet's `LICENSE.txt` verbatim.

Verify: `$PY -m pytest python_backend/tests -q` · `du -sh python_backend/tests/fixtures/cricsheet-mini`
Commit: `test(etl): add a two-match fixture and the end-to-end pipeline test`

---

**CI-3 — Wire the ETL gate into CI**
owner: lead · size: S · depends_on: ETL-14, CI-2 · wave: 7
files: `.github/workflows/ci.yml`

Steps

1. Add an `etl` job (python 3.12) running the end-to-end fixture build, asserting the manifest checksums against committed expectations and printing peak RSS.
2. Fail the job if peak RSS exceeds 50 MB (nfr-6) — the number is the contract, so assert it.
3. Do not download the real archive in CI: no network dependency on a volunteer-run site in a gate that runs on every push.

Acceptance criteria

- The `etl` job is green and runs in under two minutes.
- Editing a semantic flag without updating the fixture expectations fails the job.
- No CI job reaches cricsheet.org.

Verify: `gh run list --limit 3` · `grep -n 'etl' .github/workflows/ci.yml`
Commit: `ci: gate the ETL fixture build, checksums and peak RSS`

---

**ETL-15 — ETL runbook and refresh procedure**
owner: junior · size: S · depends_on: ETL-13 · wave: 7
files: `docs/etl/runbook.md`

Steps

1. Document the one command that builds the artifact from the committed sources, with the exact `data/raw/cricsheet/2026-12-17/ipl_csv2.zip` / `data/raw/cricsheet/2026-12-17/people.csv` paths and the `-I` note from ETL-1.
2. Document refresh: `HEAD` with `If-Modified-Since` per artifact against the stored `Last-Modified`; there is **no published SLA**, so change is detected by hash, never by calendar; realistically 1–2 refreshes a year.
3. Document the failure path: what a non-zero exit per axis means, where the candidate file went, and that the published artifact is still the previous one.
4. Document the fetch etiquette rule as a standing policy, not a one-off: descriptive User-Agent with no personal contact details, one request per artifact per run, conditional requests, obey the stricter of robots and ToS, stop on 403/429.

Acceptance criteria

- Every command in the runbook is executed verbatim and works.
- The refresh section names both artifacts and says they version independently.
- No command in the document contains a personal email address or name.

Verify: `$PY -I python_backend/etl/build_db.py --help` · `cat docs/etl/runbook.md`
Commit: `docs(etl): add the build and refresh runbook`

---

**ETL-16 — Full build run and the measured build report**
owner: lead · size: M · depends_on: ETL-12, ETL-13, ETL-15 · wave: 8
files: `docs/etl/build-report.md`, `python_backend/etl/data/expected_counts.json`

Steps

1. Run the full pipeline against `data/raw/cricsheet/2026-12-17/ipl_csv2.zip` and `data/raw/cricsheet/2026-12-17/people.csv` and record every number the design predicted: row counts per table, per-table checksums, peak RSS, wall time per stage, raw and gzipped artifact size, index build time.
2. Put each measured number beside the design's predicted number in one table, with a delta column. A delta is a finding, not a rounding difference — explain every one.
3. Freeze `expected_counts.json` from this run; the validation gate and CI read it.
4. If the artifact exceeds ~12 MB gzipped, stop and raise it: DESIGN.md's commit-the-artifact decision is sized on 8.91 MB and escalates to a Release asset at 100 MB of history.

Acceptance criteria

- The report shows measured values for all 11 predicted numbers.
- `expected_counts.json` is the single source the gate reads; no count is duplicated in code.
- The artifact is built, validated and gzipped end to end in one command.

Verify: `$PY -I python_backend/etl/build_db.py --zip data/raw/cricsheet/2026-12-17/ipl_csv2.zip --people data/raw/cricsheet/2026-12-17/people.csv --out /tmp/wicketwise-spike/wicketwise.db --manifest /tmp/wicketwise-spike/manifest.json` · `cat docs/etl/build-report.md`
Commit: `docs(etl): record the measured full-build report and freeze expected counts`

---

**G-2 — Review gate M2 — the semantics review**
owner: lead · size: M · depends_on: ETL-2, ETL-4, ETL-6, ETL-7, ETL-8, ETL-13, ETL-14, ETL-15, ETL-16, CI-3 · wave: 9
files: none owned — review only

Steps

1. Read `semantics.py` line by line against DESIGN.md §Vocabulary. This is the highest-leverage review in the project: one wrong flag reaches every answer, which is the accepted cost of centralising semantics.
2. Independently re-derive economy, strike rate, bowling average and dot-ball percentage for three bowlers from the rebuilt database and compare against a hand calculation from the raw CSV rows — not against the corpus, which is the thing being replaced.
3. Check that no expected count is hard-coded in two places and that the gate reads `expected_counts.json`.
4. Check the fixture archive carries Cricsheet's licence text.

Acceptance criteria

- The four-axis gate passes on a full build.
- Three bowlers re-derived by hand agree.
- CI's `etl` job is green.
- No semantic rule appears in both Python and SQL.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `gh run list --limit 3`
Commit: `chore: close milestone M2 (ETL and the typed schema)`

---

### M3 — Artifact and cut-over

*Why this milestone exists.* Shipping is one atomic rename and one environment variable, because the new database is a new file and nothing is migrated in place.

| | |
|---|---|
| Entry | G-2 passed. |
| Exit | The 8.91 MB gzip is committed with its licence; the image decompresses and indexes it in a builder stage; `/health` reports `pipeline_version` and `schema_version`; a rollback has been executed and reverted; **GATE-A** (P1 no-regression) passes. |
| Gate | G-3 / GATE-A |
| Tasks | 8 (5×S, 3×M) ≈ 5 h 30 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 9 | DB-1 |
| 10 | DB-2, DB-6 |
| 11 | DB-3 |
| 12 | DB-4, DB-5, EVAL-7 |
| 13 | G-3 |


**DB-1 — Commit the artifact with its licence and provenance**
owner: lead · size: S · depends_on: ETL-16, DOC-3 · wave: 9
files: `python_backend/data/wicketwise.db.gz`, `python_backend/data/LICENSE-cricsheet.txt`, `python_backend/data/PROVENANCE.json`, `.gitattributes`

Steps

1. Commit the gzip (8.91 MB), **index-free** — indexes are derived and are built in the Docker layer in 0.33 s, and each `delivery` index would add 2.7–4.8 MB to every refresh commit.
2. Ship Cricsheet's licence text as `LICENSE-cricsheet.txt` (a `.txt`, because `.dockerignore` prunes `python_backend/**/*.md` from the image) together with the intact notices. Committing a derived database conveys the database itself under **ODC-By §4.2**, which needs the licence text beside the artifact — not just the §4.3 attribution notice that publishing answers needs.
3. `PROVENANCE.json` mirrors the `provenance` table for readers who will not open the database.
4. Add `*.db.gz binary -diff -merge` to `.gitattributes` beside the existing `*.db` rule.
5. Keep the legacy `python_backend/wicketwise.db` tracked for one release — it is the rollback target and the parity harness's other side.

Acceptance criteria

- `git cat-file -s` on the blob is within 10% of 8.91 MB.
- `LICENSE-cricsheet.txt` is byte-identical to the archive's `LICENSE.txt`.
- `gunzip -t` passes and the restored file's `table_checksums` match the manifest.
- No index exists in the committed artifact (`SELECT COUNT(*) FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'` is 0).

Verify: `gunzip -t python_backend/data/wicketwise.db.gz && echo gz-ok` · `git cat-file -s $(git rev-parse HEAD:python_backend/data/wicketwise.db.gz)` · `diff <(unzip -p data/raw/cricsheet/2026-12-17/ipl_csv2.zip LICENSE.txt) python_backend/data/LICENSE-cricsheet.txt && echo licence-identical`
Commit: `feat(data): commit the Cricsheet-derived artifact with its licence and provenance`

---

**DB-2 — Docker: decompress and index in a builder stage, ship only the database**
owner: lead · size: M · depends_on: DB-1 · wave: 10
files: `python_backend/Dockerfile`, `.dockerignore`

Steps

1. Convert the single-stage image to two stages. The builder decompresses the gz with **stdlib `gzip`** (no `apt-get`, no new layer) and applies `indexes.sql`; the final stage copies only the resulting `.db`. One stage would carry the 8.91 MB gz *and* the 39.53 MB database *and* the indexes in the same layer.
2. Prune `python_backend/etl` and `python_backend/tests/fixtures` from the image in `.dockerignore` — the web process never imports the ETL (ETL-1) and the image should not be able to.
3. Keep every property the current Dockerfile documents: root-owned tree, non-root `appuser`, `PYTHONDONTWRITEBYTECODE`, `${PORT}` expansion, `--workers 1`, `--proxy-headers`, no HEALTHCHECK.
4. Keep the build context at the repository root (`render.yaml` sets `dockerContext: .`).

Acceptance criteria

- The image contains `/app/python_backend/data/wicketwise.db` with its indexes and **no** `.gz` and no `etl/` directory.
- `docker image ls` shows the final image no more than ~45 MB larger than the pre-change one.
- Index creation in the build takes under 2 s and is printed.
- The container starts and `GET /health` answers with `GOOGLE_API_KEY` unset.

Verify: `docker build -f python_backend/Dockerfile -t wicketwise-api .` · `docker run --rm wicketwise-api ls -la /app/python_backend/data` · `bash -c 'docker run --rm wicketwise-api sh -c "ls /app/python_backend/etl 2>/dev/null && echo ETL-SHIPPED && exit 1 || echo etl-pruned"'`
Commit: `build(backend): decompress and index the artifact in a builder stage`

---

**DB-3 — Runtime cut-over: expected tables, version checks, refuse-to-serve**
owner: lead · size: M · depends_on: DB-2, COV-1 · wave: 11
files: `python_backend/main.py`, `python_backend/schemas.py`, `python_backend/tests/conftest.py`, `python_backend/tests/test_api.py`

Steps

1. Replace `main.py:119` `EXPECTED_TABLES` with the new schema's core subset (`delivery`, `match`, `innings`, `player`, `venue`, `franchise`, the rollups it actually queries). `test_api.py:732-733` pins `'Ball_by_Ball' in EXPECTED_TABLES` and `len(...) == 8`, so this is one coordinated change.
2. Rebuild `conftest.py`'s `tmp_db` miniature (`conftest.py:125`) from `python_backend/etl/schema.sql` rather than from hand-written legacy DDL — one schema definition, not two.
3. Add `pipeline_version` and `schema_version` to `HealthResponse`, read from the `provenance` table, so a deploy mismatch is visible rather than inferred.
4. **Refuse to serve** when an expected table is absent or when the database's `schema_version` disagrees with the corpus's: raise `DatabaseUnavailableError` at lifespan, which the platform surfaces as a failed health check instead of answering every question wrongly.
5. Do not change any route path, request schema or error code; the frontend contract is frozen (WP6/WP7) apart from the two added health fields.

Acceptance criteria

- All backend tests pass against a database built from `schema.sql`.
- `GET /health` returns `pipeline_version` and `schema_version`.
- Pointing `WICKETWISE_DB_PATH` at the legacy file makes the app refuse to start with a clear message naming the missing tables.
- `AnswerResponse`, `QueryRequest` and every status code are unchanged.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `bash -c 'WICKETWISE_DB_PATH=$PWD/python_backend/wicketwise.db $PY -c "from python_backend.main import create_app; create_app()" 2>&1 | tail -2'`
Commit: `feat(backend): serve the Cricsheet schema and report pipeline and schema versions`

---

**DB-4 — Deployment configuration and the documented rollback**
owner: junior · size: S · depends_on: DB-3 · wave: 12
files: `render.yaml`, `.env.example`, `docs/etl/rollback.md`

Steps

1. Point `WICKETWISE_DB_PATH` at `python_backend/data/wicketwise.db` and document it in `.env.example` beside the existing variables.
2. Keep `render.yaml`'s `buildFilter` covering `python_backend/**` (the artifact is inside it, so a data refresh correctly triggers a rebuild) and add nothing else.
3. Write the rollback: the new database is a **new file**, so rollback is one environment variable plus a redeploy — no schema migration, because nothing is migrated in place and no user writes either file. State that the corpus carries a `schema_version` a rolled-back binary refuses, so an old build cannot be fed new-schema examples.

Acceptance criteria

- `.env.example` documents the variable with its default.
- The rollback procedure is three steps or fewer and names the exact variable value.
- `render.yaml` still sets no `PORT` and still marks the three secrets `sync: false`.

Verify: `grep -n WICKETWISE_DB_PATH .env.example render.yaml` · `cat docs/etl/rollback.md`
Commit: `build(backend): point the deployment at the new artifact and document rollback`

---

**DB-5 — Legacy parity harness as a regression detector**
owner: junior · size: M · depends_on: DB-3 · wave: 12
files: `python_backend/etl/parity.py`, `docs/etl/parity-causes.md`, `python_backend/tests/test_etl_parity.py`

Steps

1. Compare 2008–2016 aggregates between `python_backend/wicketwise.db` and the new artifact: match count, delivery count, total runs, wicket rows, extras rows, and per-player appearance counts.
2. Emit every delta as a row needing a **written cause** in `docs/etl/parity-causes.md`. Allowed causes include *'deliberate semantic correction'* and *'Cricsheet has 8 more deliveries and 53 more runs'*; an unexplained delta fails.
3. This is **ADR-0011**: a detector, not an acceptance gate. Do not wire it as a blocking CI gate, and say so in the module docstring — the compatibility gate would certify ts-010's 7.04 economy as correct, and accuracy wins that conflict.
4. Report deltas as a table with expected direction, so a sign flip is obvious.

Acceptance criteria

- Every delta the harness reports has a cause line, and the harness exits non-zero only on an **uncaused** delta.
- The known deltas (+8 deliveries, +53 runs within the window) appear with their causes.
- The harness is runnable by one command and is not in the CI blocking path.

Verify: `$PY -I python_backend/etl/parity.py --legacy python_backend/wicketwise.db --new python_backend/data/wicketwise.db --causes docs/etl/parity-causes.md` · `$PY -m pytest python_backend/tests -q`
Commit: `test(etl): add the legacy parity harness as a regression detector`

---

**DB-6 — Cricsheet attribution in the UI**
owner: junior · size: S · depends_on: DB-1 · wave: 10
files: `src/components/attribution.tsx`

Steps

1. Add a small server component rendering the §4.3 notice verbatim: 'Contains information from Cricsheet which is made available under the ODC Attribution License', with both links.
2. Mount it in the dashboard footer. **Coordination:** `src/app/dashboard/layout.tsx` is owned by `docs/planning/05-frontend-ux-and-navigation.md` FE-UX-9; either sequence this after FE-UX-9 or hand the one-line mount to whoever holds that file. Do not edit it in parallel.
3. Static text only — no client component, no state, no new dependency.

Acceptance criteria

- The notice renders on every dashboard route with working links.
- `npm run typecheck`, `lint`, `format:check` and `build` all pass.
- No file owned by an FE-UX task is modified by this task.

Verify: `npm run typecheck && npm run lint && npm run format:check && npm run build` · `grep -rn 'opendatacommons.org' src | head -3`
Commit: `feat(frontend): show the Cricsheet ODC-By attribution notice`

---

**EVAL-7 — Fill P2 gold rows and run the post-swap regression report**
owner: lead · size: S · depends_on: DB-3, EVAL-5, EVAL-6 · wave: 12
files: `eval/gold/p2.json`, `eval/gold/MANIFEST.sha256`, `eval/results/post-swap.json`

Steps

1. Execute each P2 gold statement against the new artifact and paste the returned rows into `gold_rows`, clearing `pending_rows`. Check each against the shape recorded in EVAL-5 — a changed column set means the question drifted, not that the data arrived.
2. Re-freeze the manifest.
3. Run P1 and P3 against the new artifact and diff against `baseline-legacy.json`. Every P1 difference needs a cause, and *'deliberate semantic correction'* is an allowed one; silently accepting a P1 drop is not.

Acceptance criteria

- P2 has 20 records with non-null `gold_rows`.
- The post-swap report names a cause for every P1 delta.
- P1 does not regress except where a delta is explained by a corrected denominator.

Verify: `$PY eval/run_eval.py --mode gold --db python_backend/data/wicketwise.db --gold eval/gold --out eval/results/post-swap.json` · `shasum -c eval/gold/MANIFEST.sha256`
Commit: `test(eval): fill the P2 gold rows and record the post-swap report`

---

**G-3 — Review gate M3 + GATE-A (P1 no-regression)**
owner: lead · size: S · depends_on: DB-4, DB-5, DB-6, EVAL-7 · wave: 13
files: none owned — review only

Steps

1. Review the junior tasks, then run the gate: **P1 must not regress** against `baseline-legacy.json` except for explained deltas.
2. Deploy to Render and confirm `/health` reports both versions and that the instance serves after a cold start.
3. Confirm the legacy database is still tracked and the rollback works end to end — actually perform it once, then roll forward.

Acceptance criteria

- GATE-A passes.
- The deployed instance answers `/health` with the new versions.
- A rollback was executed and reverted, not just documented.

Verify: `$PY eval/run_eval.py --mode gold --db python_backend/data/wicketwise.db --gold eval/gold --out /tmp/wicketwise-spike/gate-a.json` · `curl -fsS "$RENDER_URL/health"`
Commit: `chore: close milestone M3 (artifact and cut-over)`

---

### M4 — Prompt assembly

*Why this milestone exists.* The whole 14-table schema renders at 981 tok against 983 tok for today's five-table selection, so stuffing is cheaper than choosing — and the glossary is where a denominator stops being folklore.

| | |
|---|---|
| Entry | G-3 passed and GATE-A green. |
| Exit | The assembled `sql_generation` prompt measures ~9,700 tokens with a CI-enforced ceiling; the schema renders at ≤1,200 tok with a CI assertion; answers say what is not held. |
| Gate | G-4 |
| Tasks | 7 (3×S, 4×M) ≈ 5 h 30 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 2 | PRM-2, PRM-3 |
| 4 | PRM-4 |
| 5 | PRM-6 |
| 12 | PRM-1 |
| 13 | PRM-5 |
| 14 | G-4 |


**PRM-1 — Whole-schema rendering with a token budget assertion**
owner: lead · size: M · depends_on: DB-3, CI-3 · wave: 12
files: `python_backend/schema_context.py`, `python_backend/tests/test_schema_context.py`, `.github/workflows/ci.yml`

Steps

1. Render **all** tables rather than a selected subset. Measured through the repository's own renderer: the whole 14-table schema is 3,926 chars ≈ **981 tok**, against **983 tok** for today's 5-table selection — the whole schema is cheaper than choosing.
2. Stop emitting self-referential foreign keys. The legacy schema's 35 junk FKs were ~1,900 of 3,933 rendered characters and taught wrong joins; the new DDL declares only real ones (ETL-3), so this is a guard against a regression, not a workaround.
3. Add a test asserting the rendered schema is **≤1,200 tokens**, and add the same assertion as a CI step. DESIGN.md §Measurements that could overturn this says that above ~1,200 tok, deleting table selection was the wrong call — the assertion is what turns that from a discovery into a build failure.
4. Count tokens the same way the design did and record the method in the test's docstring; a token count with an unstated tokenizer is not a measurement.

Acceptance criteria

- The renderer emits every table in the new schema and no junk FK lines.
- The token assertion exists in both the test suite and CI.
- The measured count is recorded in the test as a comment with the date.

Verify: `$PY -m pytest python_backend/tests -q` · `gh run list --limit 3` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `refactor(backend): render the whole schema and assert its token budget`

---

**PRM-2 — Metric glossary (~30 entries) with formula, SQL fragment and qualification floor**
owner: junior · size: M · depends_on: ETL-3 · wave: 2
files: `python_backend/data/glossary.json`, `python_backend/tests/test_glossary.py`

Steps

1. One record per metric: `name`, `aliases`, `definition`, `numerator`, `denominator`, `sql_fragment`, `qualification_floor`, `notes`. Target ~30 metrics and ~2,400 tokens stuffed.
2. Write the denominators from DESIGN.md §Vocabulary, not from memory: strike rate over **balls faced** (wides excluded only), economy over **legal balls** (wides and no-balls excluded) with **bowler-charged runs** (byes and leg-byes excluded), bowling average over **bowler wickets** (run-outs excluded).
3. Every rate metric states a qualification floor (e.g. 'minimum 60 balls faced'), because a 100% strike rate over one ball is the most common confidently-wrong answer shape.
4. Each `sql_fragment` must reference real columns from `python_backend/etl/schema.sql` and execute.

Acceptance criteria

- ~30 records, each with a non-empty denominator and a floor.
- A test executes every `sql_fragment` against the artifact and asserts it returns a value.
- No two records define the same metric under different names without cross-referencing.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -I -c "import json; d=json.load(open('python_backend/data/glossary.json')); print(len(d['metrics']))"`
Commit: `feat(backend): add the metric glossary with denominators and qualification floors`

---

**PRM-3 — Table and column documentation (14 tables, ~1,540 tok)**
owner: junior · size: M · depends_on: ETL-3 · wave: 2
files: `python_backend/data/table_docs.json`, `python_backend/tests/test_table_docs.py`

Steps

1. One record per table: purpose, grain, the join key to use, and per-column semantics that `PRAGMA table_info` cannot express — which columns are denominators, which are raw components kept beside a derived flag, and which rollup answers the same question faster.
2. Say explicitly that `ball_in_over` counts re-bowls while `legal_ball_in_over` is 1..6, that they differ on 35,647 rows (12.1%), and that neither reconstructs the other.
3. Say that `season_year` is derived and `season_label` is Cricsheet's string, three of which are split-year (`2007/08`, `2009/10`, `2020/21`), so `season_label = 2010` matches nothing.
4. A test asserts every documented table and column exists in the artifact and that every table in the artifact is documented — drift in either direction fails.

Acceptance criteria

- 14 table records with no undocumented table and no documented non-existent column.
- The rendered size is recorded and is within ±20% of the predicted ~1,540 tokens.
- Each rollup record names the question shape it serves.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -I -c "import json; d=json.load(open('python_backend/data/table_docs.json')); print(len(d['tables']))"`
Commit: `feat(backend): document table and column semantics for the prompt`

---

**PRM-4 — Coverage notes (~10) derived from the data**
owner: junior · size: S · depends_on: COV-1, ETL-9 · wave: 4
files: `python_backend/data/coverage_notes.json`, `python_backend/tests/test_coverage_notes.py`

Steps

1. Write ~10 honesty notes: the derived date window (from COV-1, never a literal), the attribute gap (delivery-weighted batting-hand coverage ~77.9% overall, 99.8% pre-2016, 59.1% post-2016), the facts not held at all (captain, keeper, Man of the Series, Orange and Purple Cap), and that 'not held' is the correct answer rather than zero.
2. Any note containing a number must carry the query that produces it, so a refresh updates the number instead of ageing the note.
3. Target ~1,400 tokens stuffed.

Acceptance criteria

- No note hard-codes a year or a percentage that the database can produce.
- A test recomputes every numeric claim from the artifact and fails on drift.
- The 'not held, not zero' rule appears verbatim (fr-4, P3 depends on it).

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -I -c "import json; print(len(json.load(open('python_backend/data/coverage_notes.json'))['notes']))"`
Commit: `feat(backend): derive the coverage notes the prompt stuffs`

---

**PRM-5 — Assemble the sql_generation prompt and assert its budget**
owner: lead · size: M · depends_on: PRM-1, PRM-2, PRM-3, PRM-4 · wave: 13
files: `python_backend/agents/text_to_sql.py`, `python_backend/tests/test_prompts.py`

Steps

1. Compose: system role + whole schema (981) + glossary (~2,400) + table docs (~1,540) + coverage (~1,400) + k=4 pairs (3,088) + the resolved entity hint + the question ≈ **9,700 tokens**, falling to ~8,500 once corpus v2's shorter pairs land. Against 4,336 today, and against 81,000 if the pair corpus were stuffed whole — which is why retrieval stays.
2. Everything stuffed goes in the **system** role; the user's question stays a user-role template parameter (LLM-8). The existing brace-robustness tests must keep passing.
3. Add a budget test asserting the assembled prompt is ≤10,000 tokens for a representative question, and print the component breakdown on failure so the next author knows which part grew.
4. Do not add an LLM call. nfr-4: a design that adds a call must delete one.

Acceptance criteria

- The assembled prompt measures within ±10% of 9,700 tokens and the test records the number.
- `{`, `}`, `{{` and `{Virat Kohli}` still construct without raising (existing tests).
- No user text enters the system role.
- The per-question LLM call count is unchanged at this point in the sequence.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `$PY -I -c "import sys; sys.path.insert(0,'.'); print('budget test is the gate; see tests/test_prompts.py')"`
Commit: `feat(backend): stuff schema, glossary, table docs and coverage into the SQL prompt`

---

**PRM-6 — Answer formatting states what is not held**
owner: junior · size: S · depends_on: PRM-4 · wave: 5
files: `python_backend/agents/result_formatting.py`, `python_backend/tests/test_result_formatting_coverage.py`

Steps

1. Give the formatter the coverage notes and the derived window, and instruct it to say which attribute is not held when a requested one is `'Unknown'`, instead of reporting zero or dropping the row (fr-4).
2. Keep the existing rules intact: use only the numbers in the result rows, never estimate, name each figure by its row label, never mention SQL.
3. Add tests for the three P3 shapes: an unknown attribute, a question past the coverage window, and a fact the schema does not hold at all.

Acceptance criteria

- A row whose `batting_hand` is `'Unknown'` produces an answer that says so.
- An out-of-window question names the derived window, not a literal year.
- Existing formatter tests still pass.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `feat(backend): say what the data does not hold instead of reporting zero`

---

**G-4 — Review gate M4 + glossary ablation**
owner: lead · size: S · depends_on: PRM-5, PRM-6 · wave: 14
files: none owned — review only

Steps

1. Review PRM-2, PRM-3, PRM-4 and PRM-6 against the vocabulary section — a wrong denominator in the glossary is as damaging as a wrong flag in the schema, because the model copies it.
2. Run the eval with and without the stuffed glossary and record both numbers. If the glossary does not move accuracy, that is a finding worth ~2,400 tokens per question.
3. Confirm the token budget assertion is in CI and fails when breached.

Acceptance criteria

- Both ablation numbers are recorded in `eval/results/`.
- The prompt budget and schema token assertions are both enforced in CI.
- No glossary denominator contradicts `semantics.py`.

Verify: `$PY eval/run_eval.py --mode predictions --predictions eval/results/ablation-glossary.jsonl --gold eval/gold --out eval/results/ablation-glossary.json` · `$PY -m pytest python_backend/tests -q`
Commit: `chore: close milestone M4 (prompt assembly)`

---

### M5 — Retrieval

*Why this milestone exists.* The index holds exactly one document type — a question paired with the SQL that answers it. Everything else is stuffed or resolved lexically.

| | |
|---|---|
| Entry | G-4 passed. **Ordering constraint:** RET-4's metadata pre-filter must take over intent classification before RET-6 deletes table selection, which is currently the only classifier. |
| Exit | Hybrid retrieval returns k=4 distinct documents; the FTS5 fixture test is load-bearing; the authorizer allowlist is unchanged; the per-question budget is a measured 2 chat + 1 embed. |
| Gate | G-5 |
| Tasks | 8 (4×S, 4×M) ≈ 6 h 00 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 12 | RET-1, RET-3 |
| 13 | RET-2, RET-4 |
| 14 | RET-5, RET-6, EVAL-8 |
| 15 | G-5 |


**RET-1 — Lexical entity resolver**
owner: lead · size: M · depends_on: DB-3 · wave: 12
files: `python_backend/resolve.py`, `python_backend/tests/test_resolve.py`

Steps

1. Resolve player, franchise and venue mentions **lexically, not by vector**: accent folding, particle-aware surname parsing, **initials-as-prefix** matching (`R` ⊂ `RG Sharma`) and an appearance-count prior. Measured 40/40 top-1 on the gold set at zero embedding calls.
2. The prefix rule is what moved the measured accuracy from 95% to 100%: a user types *first given name + surname*, so the query yields one initial while Cricsheet carries all of them. Implement that direction explicitly and test it.
3. Return a ranked candidate list with scores, never a single best guess. 2–3 candidates is a disambiguation question (RET-2); a cosine score of 0.83 is not legible to a user and a top-1 guess is how the wrong Sharma gets answered confidently.
4. Read from `player_alias`, `team_name` and `venue_name` — the tables that exist for exactly this.
5. No embedding call anywhere in this module.

Acceptance criteria

- A 40-case fixture derived from the gold set resolves 40/40 top-1.
- `R Sharma`, `Rohit`, `Rohit Sharma` and `RG Sharma` all resolve to the same player id.
- `Raman Sharma` does **not** resolve to `RG Sharma` (the collision ETL-9 catches).
- `grep -n 'embed' python_backend/resolve.py` returns nothing.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `$PY -m pytest python_backend/tests/test_resolve.py -q`
Commit: `feat(backend): add the lexical entity resolver`

---

**RET-2 — Disambiguation question instead of a guess**
owner: junior · size: S · depends_on: RET-1 · wave: 13
files: `python_backend/agents/query_planner.py`, `python_backend/tests/test_disambiguation.py`

Steps

1. When the resolver returns 2–3 candidates above threshold, return an answer that asks which one is meant, listing them with a distinguishing fact (appearances, seasons active) — fr-3.
2. This must not add an LLM call: the question is assembled from the candidate rows, not generated (nfr-4).
3. Zero candidates is a different answer: say the name is not in the data and name the window.

Acceptance criteria

- An ambiguous surname returns a disambiguation answer with `row_count=0` and no LLM call.
- An unknown name returns a 'not in the data' answer, not an error.
- `AnswerResponse` is unchanged — this is a summary string, not a new field.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `feat(backend): ask which player was meant instead of guessing`

---

**RET-3 — FTS5 lexical leg in a separate file behind a separate connection**
owner: lead · size: M · depends_on: DB-3 · wave: 12
files: `python_backend/retrieval/__init__.py`, `python_backend/retrieval/lexical.py`, `python_backend/tests/test_lexical_retrieval.py`

Steps

1. Build the FTS5 index in its own database file, opened on its own connection the text-to-SQL authorizer never sees. Measured: the shipped guard denies MATCH with `authorizer denied action=19 target='data_version'` because FTS5 requests `PRAGMA data_version`, and SEC-1 records that a PRAGMA-dependent trick is blocked **by design**. **Do not widen the authorizer** (nfr-7, ADR-0010). A separate connection costs nothing — verified.
2. A generated `SELECT` must not be able to return document bodies as result rows; keeping the index out of the LLM-facing database is what guarantees that.
3. **Rewrite multi-term queries as OR.** Measured: a bare `death overs economy since 2020` MATCH is an implicit AND and returns **0 hits**, against 2 with an OR rewrite. A hybrid leg with this bug contributes nothing and looks like it is working.
4. Add stop-words for the corpus's filler terms and keep the discriminating ones — the tokens that decide the right example are exact and rare (`death overs`, `super over`, `2016`, `at Chinnaswamy`, `vs`).
5. Write the fixture test **first**: a fixed query set must return non-zero hits for every query. DESIGN.md calls this mandatory, not optional.

Acceptance criteria

- Every query in the fixture set returns ≥1 hit.
- The text-to-SQL connection is never used for MATCH, asserted by a test that the guard still denies it.
- Index build takes under 1 s and the file is ~0.65 MB.
- Zero new runtime dependencies (FTS5 is compiled into the bundled SQLite 3.53.3).

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `$PY -m pytest python_backend/tests/test_lexical_retrieval.py -q`
Commit: `feat(backend): add the FTS5 lexical retrieval leg in a separate file`

---

**RET-4 — Reciprocal rank fusion, metadata pre-filter, per-corpus cache**
owner: lead · size: M · depends_on: RET-1, RET-3 · wave: 13
files: `python_backend/retrieval/hybrid.py`, `python_backend/index_store.py`, `python_backend/tests/test_retrieval.py`

Steps

1. Fuse the dense leg (`gemini-embedding-001` @ 768 dims) and the lexical leg by **reciprocal rank fusion at `doc_id` level** — paraphrase vectors point at the same `doc_id`, so fusing at vector level would let one document win four slots.
2. Apply the metadata pre-filter from the entity ids **the resolver already produced** (RET-1). This is the ordering constraint: the resolver must take over the metadata filter before table selection is deleted, because the deleted stage is currently the only thing that classifies intent.
3. Keep `k=4` and keep the content fingerprint `sha256(embedding class ‖ model ‖ dims ‖ every doc id/text/metadata)`; **split the cache per corpus** so one new glossary line does not re-embed the pairs.
4. Add a bounded 512-entry `embed_query` LRU (~1.5 MB) — repeated questions are common and an embed round trip is one of the three calls the free tier allows.
5. Keep `InMemoryVectorStore`: ~720 vectors (180 pairs × 4) is 2.11 MB of float32 and 19.7 MB resident, under the ~1,500-vector ceiling where a float32 `.npy` matrix (7× smaller, 140–550× faster) earns its rewrite. Record the ceiling in a comment so the next author sees the trigger.

Acceptance criteria

- Retrieval returns exactly `settings.rag_k` documents with distinct `doc_id`s.
- A question naming an entity returns only pairs whose metadata matches that entity id.
- Editing one glossary line does not invalidate the pair cache (assert by fingerprint).
- The LRU is bounded and its memory is measured, not assumed.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `$PY -m pytest python_backend/tests/test_retrieval.py -q`
Commit: `feat(backend): fuse dense and lexical retrieval with a metadata pre-filter`

---

**RET-5 — Pre-warm the retrieval index at image build**
owner: junior · size: S · depends_on: RET-4, DB-2 · wave: 14
files: `python_backend/Dockerfile`

Steps

1. Call the existing `index_store.build_index_cache()` entry point in the builder stage so the first request after a cold start does not rebuild the index on 0.1 CPU.
2. The cache is written under `INDEX_CACHE_DIR` (`/tmp/wicketwise-index` on Render, which is tmpfs and therefore counts against RAM) — copy the pre-warmed dump into the image and let the runtime load it rather than rebuild it.
3. Build-time embedding needs a key; if none is available at build time, make the step a no-op with a printed warning rather than a build failure, and record that the cold-start cost is then paid at runtime.
4. **Sequence after DB-2**, which owns this file.

Acceptance criteria

- A built image contains the index dump, or prints exactly one warning saying why not.
- Container start does not embed anything when the dump is present.
- The image size increase is ~15 MB and is recorded.

Verify: `docker build -f python_backend/Dockerfile -t wicketwise-api .` · `docker run --rm wicketwise-api ls -la /tmp/wicketwise-index 2>/dev/null || true`
Commit: `build(backend): pre-warm the retrieval index at image build`

---

**RET-6 — Delete the table-selection stage**
owner: lead · size: S · depends_on: RET-4 · wave: 14
files: `python_backend/agents/dataset_selection.py`, `python_backend/data/table_selection_examples.json`, `python_backend/agents/planner.py`, `python_backend/main.py`, `python_backend/tests/test_pipeline.py`

Steps

1. Delete `agents/dataset_selection.py` and `data/table_selection_examples.json` — **56 documents with `sql: null`, half the index**, which exist only to feed this stage.
2. Remove `DatasetSelectionAgent` from `planner.py`, from the lifespan construction in `main.py` and from every test that builds it.
3. This deletes **one chat call and one embed call per question**, taking the per-question budget from 3–5 chat + 2 embed to 2 chat + 1 embed. Calls, not tokens, are the binding free-tier limit (LLM-7), and the stage spent two of them to save ~1,038 tokens against a whole schema that costs 981.
4. Check the ordering precondition before deleting: RET-4's metadata pre-filter must already be supplying intent, or the only intent classifier in the system leaves with this file.

Acceptance criteria

- `grep -rn 'DatasetSelection\|table_selection' python_backend` returns zero hits.
- The per-question call count is measured before and after and recorded in the commit body.
- Every test passes with no test deleted to accommodate the removal.
- The vector index halves in document count and the fingerprint changes once.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `bash -c 'grep -rn "DatasetSelection\|table_selection" python_backend --include="*.py" --include="*.json" && exit 1 || echo removed'`
Commit: `refactor(backend): delete the table-selection stage and its 56-document corpus`

---

**EVAL-8 — Retrieval and resolver metrics, plus the k and hybrid ablations**
owner: junior · size: M · depends_on: RET-4, EVAL-7 · wave: 14
files: `eval/metrics_retrieval.py`, `eval/tests/test_metrics_retrieval.py`

Steps

1. Score **retrieval recall@4** against the gold `doc_id` and **entity-resolution top-1** separately from end-to-end accuracy, so the three contributions are distinguishable.
2. Add the ablation runner: hybrid vs dense-only, and k ∈ {2, 4, 6}. `temperature=0` is already pinned (LLM-4), so these are reproducible.
3. Report each ablation as a table with the call count per question beside the accuracy — a variant that wins on accuracy and loses on calls is not a win on the free tier.

Acceptance criteria

- recall@4 and resolver top-1 are reported independently.
- All four ablation configurations run from one command and write to `eval/results/`.
- Dense-only is measured, not assumed to be worse.

Verify: `$PY eval/metrics_retrieval.py --gold eval/gold --out eval/results/ablations.json` · `$PY -m pytest eval/tests -q`
Commit: `test(eval): measure retrieval recall, resolver top-1 and the k ablations`

---

**G-5 — Review gate M5**
owner: lead · size: S · depends_on: RET-2, RET-5, RET-6, EVAL-8 · wave: 15
files: none owned — review only

Steps

1. Confirm the FTS5 fixture test genuinely fails when the OR rewrite is removed — the silent-zero-recall bug is the one that looks like success.
2. Confirm the guard is unchanged: `git diff` on `db.py`'s authorizer must be empty for the whole milestone (nfr-7).
3. Confirm the measured per-question call count dropped, and record it.

Acceptance criteria

- Authorizer allowlist unchanged.
- FTS5 fixture test is load-bearing.
- Call count is 2 chat + 1 embed, measured.

Verify: `$PY -m pytest python_backend/tests -q` · `git diff --stat HEAD~1 -- python_backend/db.py` · `$PY eval/metrics_retrieval.py --gold eval/gold --out /tmp/wicketwise-spike/g5.json`
Commit: `chore: close milestone M5 (retrieval)`

---

### M6 — Corpus v2

*Why this milestone exists.* This is the schedule. 120+ hand-authored pairs sit on the critical path before any eval number exists, and if they are authored against a schema detail that then changes, they are authored twice.

| | |
|---|---|
| Entry | G-5 passed; `schema.sql` unchanged since ETL-3; COR-3's measured cost per pair read and accepted by the lead. |
| Exit | ~125 pairs across seven intent buckets, every one executing against the artifact and returning its author-asserted row count in CI; corpus v1 retired. |
| Gate | G-6 |
| Tasks | 28 (1×S, 27×M) ≈ 27 h 30 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 16 | COR-1 |
| 17 | COR-2 |
| 18 | COR-3 |
| 19 | COR-BAT-2, COR-BAT-3, COR-BAT-4, COR-BAT-5, COR-BOW-1, COR-BOW-2, COR-BOW-3, COR-BOW-4, COR-BOW-5, COR-PHA-1, COR-PHA-2, COR-PHA-3, COR-PHA-4, COR-MAT-1, COR-MAT-2, COR-MAT-3, COR-RES-1, COR-RES-2, COR-RES-3, COR-EDG-1, COR-EDG-2, COR-TOP-1, COR-TOP-2 |
| 20 | COR-4 |
| 21 | G-6 |


**COR-1 — Corpus v2 format, shard loader and the execute-every-example gate**
owner: lead · size: M · depends_on: ETL-3, DB-3, G-4, G-5 · wave: 16
files: `python_backend/examples.py`, `python_backend/data/corpus/v2/_format.md`, `python_backend/tests/test_corpus.py`, `.github/workflows/ci.yml`

Steps

1. Define the v2 record: `id`, `intent` (one of the seven buckets), `question`, `paraphrases` (2–3), `sql`, `tables`, `entities`, `expected_row_count` (author-asserted), `schema_version`, `notes`. Keep `page_content = question` only — the SQL, tables and intent tags travel in metadata (ADR-0007).
2. Load **shards**: every `python_backend/data/corpus/v2/*.json` merges into one corpus, so 24 authoring tasks own disjoint files and never conflict. Duplicate ids across shards fail the load.
3. Implement RAG-7 as a real gate: a test executes **every** example's SQL against the artifact and asserts it returns the author's `expected_row_count`. Add it as a CI step. The register recorded this rule as implemented and nothing enforced it.
4. Refuse to load a corpus whose `schema_version` disagrees with the database's, so a rolled-back binary cannot be fed new-schema examples.
5. Keep the embedded text to the question and its paraphrases (~23 tokens each). When `page_content` was `question + SQL`, ~97% of every embedded string was near-identical CTE boilerplate and cosine similarity ranked by SQL shape rather than by what was asked — this is the single highest-leverage retrieval decision already in the codebase and it must be kept.

Acceptance criteria

- Shards merge, duplicate ids fail, and a `schema_version` mismatch refuses to load.
- The execute-every-example test runs in CI and fails on a single broken body.
- `page_content` contains no SQL, asserted by a test.
- A pair is never split into chunks — one pair is one chunk with no overlap anywhere.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `gh run list --limit 3`
Commit: `feat(backend): add the v2 corpus format, shard loader and execute-every-example gate`

---

**COR-2 — Seed the corpus by mechanically translating the 35 distinct legacy bodies**
owner: lead · size: M · depends_on: COR-1 · wave: 17
files: `python_backend/data/corpus/v2/seed.json`, `docs/etl/corpus-translation.md`

Steps

1. Translate the **35 distinct SQL bodies** behind the 58 v1 examples onto the new schema, correcting the semantics as you go: 27 of 58 are four templates with a name substituted, so the translation is far smaller than the example count suggests.
2. Fix the defect in each: the denominator must stop counting wides and no-balls as balls bowled, the numerator must include the extras the bowler is charged for, and run-outs must stop being credited to the bowler. Seven of 58 carry that body.
3. Record in `docs/etl/corpus-translation.md` the before/after figure for at least three bowlers, so the correction is visible rather than asserted.
4. This exists so that the authors in the authoring tasks start from working SQL rather than a blank file. Seed records are marked `source: translated` and still have to pass COR-1's gate.

Acceptance criteria

- Every translated body executes against the artifact and returns its asserted row count.
- No translated body computes economy over total deliveries or credits a run-out to a bowler.
- The translation document shows three measured before/after pairs.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m pytest python_backend/tests/test_corpus.py -q` · `cat docs/etl/corpus-translation.md`
Commit: `feat(backend): seed corpus v2 from the corrected legacy bodies`

---

**COR-3 — Authoring pilot: five pairs, and the measured cost per pair**
owner: junior · size: M · depends_on: COR-1, COR-2 · wave: 18
files: `python_backend/data/corpus/v2/batting-01.json`, `docs/etl/corpus-pilot.md`

Steps

1. Author the first five batting pairs end to end using the COR-* task template below, and **record the wall-clock minutes per pair**, split into writing, executing, verifying the row count and writing paraphrases.
2. Report the measured figure. DESIGN.md §Measurements that could overturn this: if one verified pair takes more than ~2 hours, 120–180 pairs is a quarter rather than a phase, and a staged corpus (40 pairs covering the top intents, then grow) beats a big-bang rewrite.
3. Do not start the remaining 23 authoring tasks until the lead has read this number.

Acceptance criteria

- Five pairs land and pass COR-1's gate.
- `docs/etl/corpus-pilot.md` states measured minutes per pair with the breakdown.
- A go/no-go on the full 120 is recorded by the lead in the same document.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m pytest python_backend/tests/test_corpus.py -q` · `cat docs/etl/corpus-pilot.md`
Commit: `feat(backend): add the first five batting pairs and measure the authoring cost`

---

**COR-4 — Retire corpus v1 and bump the schema version**
owner: lead · size: S · depends_on: COR-3, COR-BAT-2, COR-BAT-3, COR-BAT-4, COR-BAT-5, COR-BOW-1, COR-BOW-2, COR-BOW-3, COR-BOW-4, COR-BOW-5, COR-PHA-1, COR-PHA-2, COR-PHA-3, COR-PHA-4, COR-MAT-1, COR-MAT-2, COR-MAT-3, COR-RES-1, COR-RES-2, COR-RES-3, COR-EDG-1, COR-EDG-2, COR-TOP-1, COR-TOP-2 · wave: 20
files: `python_backend/data/text_to_sql_examples.json`, `python_backend/examples.py`, `python_backend/tests/test_examples.py`

Steps

1. Delete `data/text_to_sql_examples.json` once v2 covers every intent bucket and the eval shows no regression against it.
2. Bump the corpus `schema_version` and confirm the runtime refuses a mismatched database (DB-3).
3. Re-measure the assembled prompt: the pairs should now be ~40% shorter, taking the total from ~9,700 to ~8,500 tokens.

Acceptance criteria

- No v1 file remains and no test references it.
- The measured prompt size is recorded before and after.
- A mismatched `schema_version` refuses to load, proved by a test.

Verify: `$PY -m pytest python_backend/tests -q` · `bash -c 'test ! -f python_backend/data/text_to_sql_examples.json && echo v1-retired'`
Commit: `refactor(backend): retire corpus v1 now that v2 covers every intent`

---

**G-6 — Review gate M6 — corpus audit**
owner: lead · size: M · depends_on: COR-4 · wave: 21
files: none owned — review only

Steps

1. Sample 20 of the ~125 pairs at random and re-derive each answer by hand from the fact table. The corpus is what the model copies; an unreviewed corpus is the defect this whole project exists to remove.
2. Check every rate metric against the glossary and `semantics.py`. Three sources of a denominator is two too many — if any disagree, fix the corpus, not the schema.
3. Confirm intent coverage: 25 batting, 25 bowling, 20 phase/venue/season, 15 matchup, 15 match/result, 10 super-over & DLS, 10 top-N, plus the translated seed.
4. Confirm the `LIMIT`, window-function, `LIKE` and date-function idioms each appear at least twice — their total absence from v1 is why 'top 5 run scorers in 2026' had no idiom to copy.

Acceptance criteria

- 20 sampled pairs re-derived and correct.
- Bucket counts match.
- Each of the four missing idioms appears ≥2 times.
- CI's execute-every-example job is green.

Verify: `$PY -m pytest python_backend/tests -q` · `gh run list --limit 3` · `$PY -I -c "import json,glob; n=sum(len(json.load(open(f))['examples']) for f in glob.glob('python_backend/data/corpus/v2/*.json')); print('pairs:', n)"`
Commit: `chore: close milestone M6 (corpus v2)`

---

#### The 23 authoring instances

Every one of these is **owner: junior · size: M · depends_on: COR-3 · wave: 19**, owns exactly the one shard file named, and follows the COR-* authoring template in §7 verbatim for its steps, acceptance criteria and verify commands. Five pairs each, 115 pairs in total, on top of COR-3's five and the translated seed. The shard files are disjoint, so all 23 can run concurrently.

| id | shard (the only file it owns) | pairs | scope |
|---|---|---:|---|
| COR-BAT-2 | `python_backend/data/corpus/v2/batting-02.json` | 5 | Batting aggregates: runs, strike rate over balls faced, boundaries, averages with a qualification floor, season and venue filters. |
| COR-BAT-3 | `python_backend/data/corpus/v2/batting-03.json` | 5 | Batting aggregates: runs, strike rate over balls faced, boundaries, averages with a qualification floor, season and venue filters. |
| COR-BAT-4 | `python_backend/data/corpus/v2/batting-04.json` | 5 | Batting aggregates: runs, strike rate over balls faced, boundaries, averages with a qualification floor, season and venue filters. |
| COR-BAT-5 | `python_backend/data/corpus/v2/batting-05.json` | 5 | Batting aggregates: runs, strike rate over balls faced, boundaries, averages with a qualification floor, season and venue filters. |
| COR-BOW-1 | `python_backend/data/corpus/v2/bowling-01.json` | 5 | Bowling aggregates: wickets excluding run-outs, economy over legal balls with bowler-charged runs, bowling average, dot-ball percentage. |
| COR-BOW-2 | `python_backend/data/corpus/v2/bowling-02.json` | 5 | Bowling aggregates: wickets excluding run-outs, economy over legal balls with bowler-charged runs, bowling average, dot-ball percentage. |
| COR-BOW-3 | `python_backend/data/corpus/v2/bowling-03.json` | 5 | Bowling aggregates: wickets excluding run-outs, economy over legal balls with bowler-charged runs, bowling average, dot-ball percentage. |
| COR-BOW-4 | `python_backend/data/corpus/v2/bowling-04.json` | 5 | Bowling aggregates: wickets excluding run-outs, economy over legal balls with bowler-charged runs, bowling average, dot-ball percentage. |
| COR-BOW-5 | `python_backend/data/corpus/v2/bowling-05.json` | 5 | Bowling aggregates: wickets excluding run-outs, economy over legal balls with bowler-charged runs, bowling average, dot-ball percentage. |
| COR-PHA-1 | `python_backend/data/corpus/v2/phase-01.json` | 5 | Phase (powerplay 1-6, middle 7-15, death 16-20), venue and season-label questions, including the three split-year labels. |
| COR-PHA-2 | `python_backend/data/corpus/v2/phase-02.json` | 5 | Phase (powerplay 1-6, middle 7-15, death 16-20), venue and season-label questions, including the three split-year labels. |
| COR-PHA-3 | `python_backend/data/corpus/v2/phase-03.json` | 5 | Phase (powerplay 1-6, middle 7-15, death 16-20), venue and season-label questions, including the three split-year labels. |
| COR-PHA-4 | `python_backend/data/corpus/v2/phase-04.json` | 5 | Phase (powerplay 1-6, middle 7-15, death 16-20), venue and season-label questions, including the three split-year labels. |
| COR-MAT-1 | `python_backend/data/corpus/v2/matchup-01.json` | 5 | Batter-versus-bowler and team-versus-team matchups over the fact table, with the handedness caveat where the attribute is 'Unknown'. |
| COR-MAT-2 | `python_backend/data/corpus/v2/matchup-02.json` | 5 | Batter-versus-bowler and team-versus-team matchups over the fact table, with the handedness caveat where the attribute is 'Unknown'. |
| COR-MAT-3 | `python_backend/data/corpus/v2/matchup-03.json` | 5 | Batter-versus-bowler and team-versus-team matchups over the fact table, with the handedness caveat where the attribute is 'Unknown'. |
| COR-RES-1 | `python_backend/data/corpus/v2/result-01.json` | 5 | Match and result questions: toss, winner, margin, method, player-of-match, franchise renames across the window. |
| COR-RES-2 | `python_backend/data/corpus/v2/result-02.json` | 5 | Match and result questions: toss, winner, margin, method, player-of-match, franchise renames across the window. |
| COR-RES-3 | `python_backend/data/corpus/v2/result-03.json` | 5 | Match and result questions: toss, winner, margin, method, player-of-match, franchise renames across the window. |
| COR-EDG-1 | `python_backend/data/corpus/v2/edge-01.json` | 5 | Super overs (`innings.is_super_over`, `match.had_super_over`) and D/L results (`method`, `target_runs`, `target_overs`). |
| COR-EDG-2 | `python_backend/data/corpus/v2/edge-02.json` | 5 | Super overs (`innings.is_super_over`, `match.had_super_over`) and D/L results (`method`, `target_runs`, `target_overs`). |
| COR-TOP-1 | `python_backend/data/corpus/v2/topn-01.json` | 5 | Top-N shapes the current corpus teaches **zero** of: `LIMIT`, window functions, `LIKE` and date functions. |
| COR-TOP-2 | `python_backend/data/corpus/v2/topn-02.json` | 5 | Top-N shapes the current corpus teaches **zero** of: `LIMIT`, window functions, `LIKE` and date functions. |

Commit message for each: `feat(backend): add five batting pairs to corpus v2` with the bucket name substituted.

---

### M7 — The eval gate

*Why this milestone exists.* nfr-1 is the project's definition of done, and a confidently wrong number is *the* defining failure.

| | |
|---|---|
| Entry | G-6 passed. |
| Exit | ≥85% result-row exact match at ≥70% coverage with ≤2% confidently wrong; P1 no regression; P2 ≥85%; P3 abstention scored correct — or a written finding that the thesis is wrong. |
| Gate | GATE-B |
| Tasks | 1 (0×S, 1×M) ≈ 1 h 00 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 22 | GATE-B |


**GATE-B — The eval gate: ≥85% at ≥70% coverage, ≤2% confidently wrong**
owner: lead · size: M · depends_on: G-6, EVAL-8 · wave: 22
files: `eval/results/gate-b.json`, `docs/etl/eval-report.md`

Steps

1. Run the full 80-question gold set end to end against the deployed configuration and score the three partitions separately.
2. The gate (nfr-1): **≥85% result-row exact match at ≥70% coverage with ≤2% confidently wrong**. P1 must not regress against `baseline-legacy.json`; P2 must reach ≥85% against its 0%-by-construction baseline; P3 must score an explicit 'not held' as correct.
3. Record the ablations beside the headline number: with and without the glossary, hybrid vs dense-only, k ∈ {2,4,6}, and the per-question call count for each.
4. Apply the stop trigger honestly (PROD-10): a plateau below 75% after six focused weeks stops further investment, and the finding is that semantics in the schema did not move accuracy — in which case DESIGN.md says the effort belongs in the corpus alone.
5. Write the report with the before number, the after number and what changed between them. The 43% figure in the git history is not a before number.

Acceptance criteria

- All three partitions scored and recorded with the database and gold-set hashes.
- A pass or fail is stated plainly against each of the three thresholds.
- The ablation table is complete.
- If the gate fails, the report names which partition failed and the cheapest next test — not a plan to retry the same thing.

Verify: `$PY eval/run_eval.py --mode predictions --predictions eval/results/gate-b.jsonl --gold eval/gold --out eval/results/gate-b.json` · `shasum -c eval/gold/MANIFEST.sha256` · `cat docs/etl/eval-report.md`
Commit: `docs(eval): record the accuracy gate result and the ablation table`

---

## 9. Effort roll-up

| milestone | tasks | S | M | lead min | junior min | total |
|---|---:|---:|---:|---:|---:|---:|
| M0 Enforcement: CI, ADRs, licence | 8 | 4 | 4 | 90 | 270 | 6 h 00 |
| M1 Honest baseline: derived coverage, frozen gold set | 8 | 1 | 7 | 180 | 270 | 7 h 30 |
| M2 ETL and the typed schema | 18 | 4 | 14 | 570 | 390 | 16 h 00 |
| M3 Artifact and cut-over | 8 | 5 | 3 | 210 | 120 | 5 h 30 |
| M4 Prompt assembly | 7 | 3 | 4 | 150 | 180 | 5 h 30 |
| M5 Retrieval | 8 | 4 | 4 | 240 | 120 | 6 h 00 |
| M6 Corpus v2 | 28 | 1 | 27 | 210 | 1440 | 27 h 30 |
| M7 The eval gate | 1 | 0 | 1 | 60 | 0 | 1 h 00 |
| **total** | **86** | **22** | **64** | **1710** | **2790** | **75 h 00** |
**Agent minutes are execution time, not schedule.** Three things this table does not contain, and each
of them is larger than the arithmetic:

- **Review.** Seven review gates, and two of them (G-2's semantics review and G-6's 20-pair re-derivation)
  are human-judgement work on the critical path.
- **The attribute port (ETL-9).** DESIGN.md says *budget days, not hours* — 461 of 964 players, behind a
  reviewed override file, with the appearance-count cross-check that caught Ankeet Chavan at 2 legacy
  appearances against 13 rebuilt.
- **Corpus authoring (M6).** Budgeted here at 12 minutes per verified pair. DESIGN.md's own overturn
  condition is that **if one verified pair takes more than ~2 hours**, 120–180 pairs is a quarter rather
  than a phase. That is a 10× spread, which is exactly why **COR-3 is a measurement task with a
  lead go/no-go** rather than just the first shard.

**Take DATA-5's range: 6–10 weeks.** The winning candidate claimed 5–7 and called that consistent; it is
not. If COR-3 measures more than ~45 minutes per pair, switch to the staged corpus DESIGN.md names —
40 pairs covering the top intents, then grow — and re-plan M6 as two milestones with GATE-B run against
the 40.

---

## 10. Deferred and blocked (not scheduled)

| id | item | blocked on | note |
|---|---|---|---|
| D-1 | fr-7 — handedness and bowling type for the remaining 503 players | User decision: DESIGN.md §Open questions 1. The `cricketdata` CRAN snapshot (`player_meta`, 16,101 × 11, as at 2025-03-24, zero requests to ESPN) is the only no-scrape route, but the data is ESPN-derived and the package author declines to relicense it. | Recommended for a personal/portfolio deployment with clear attribution (GPL-3, Hyndman et al., plus ESPNcricinfo as the metadata's origin, plus the snapshot date in provenance); a hand-curated CSV for the players actually queried if there is any commercial intent. Blocks fr-7 and nothing else. |
| D-2 | fr-8 — narrative cards and recall-shaped questions | User decision: DESIGN.md §Open questions 3. | Measured cost at 7,510 vectors: 205 MB resident and 826 ms/query at a 10× penalty — 41% of the request budget before the model is called. Revisit only after GATE-B passes. |
| D-3 | Move the artifact to a GitHub Release asset | Stated escalation trigger: committed artifact history exceeds 100 MB, or refreshes become more frequent than twice a year. | ~9 MB per refresh, ~85 MB over five years at 1–2 refreshes a year. Unnecessary at 8.91 MB and it reintroduces a build-time network dependency. |
| D-4 | float32 `.npy` matrix instead of `InMemoryVectorStore` | Stated trigger: the index exceeds ~1,500 vectors. | 7× smaller and 140–550× faster at that size; at ~720 vectors it is 19.7 MB resident and not worth the rewrite. |
| D-5 | Confirm the CPU penalty on Render itself | Nothing — but Render free offers no shell, so a container CPU quota (MEAS-1) is the closest available proxy. | The 10× penalty is assumed and load-bearing for the whole latency argument. MEAS-1 narrows it; it does not close it. |
| D-6 | Gemini free-tier RPM | The rate-limit page returns 403 to automated clients. | If RPM turns out to be generous, the call-count argument weakens and keeping table selection would have been defensible — i.e. RET-6 is the task this unknown could reverse. |

Also out of scope for the whole plan, per DESIGN.md: live or in-play data · scraping ESPNcricinfo,
iplt20.com or recursive crawling of anything · Kaggle · writes of any kind · managed vector DBs, ANN,
cross-encoders, HyDE, multi-query · LLM-generated narratives · captain/keeper flags, Man of the Series,
Orange and Purple Cap as *source* facts.

**The five open questions for the user** (DESIGN.md §Open questions) are not tasks and none of them
blocks M0–M6. Question 1 (`player_meta` licence) blocks **D-1 only**. Question 4 (may the 8.91 MB
artifact be committed) should be answered **before DB-1**, which is the first irreversible-ish step —
if the answer is "Release asset from day one", DB-1 and DB-2 change shape and DB-2 reacquires a
build-time network dependency.

---

## 11. What would change this plan

Each row is a measurement, the task that would produce it, and what the plan does if it comes out the
other way. These are DESIGN.md §Measurements that could overturn this, mapped onto the work queue.

| measurement | task | if it comes out the other way |
|---|---|---|
| The 0.1-CPU penalty is ~3×, not 10× | MEAS-1 | Candidate A's latency objection mostly dissolves and the compatibility path becomes attractive again. **Stop and re-read the design with the user** before starting M1. |
| One verified NL→SQL pair takes > ~2 h | COR-3 | M6 becomes a quarter, not a phase. Ship the staged corpus — 40 pairs over the top intents — and run GATE-B against it. |
| The whole schema exceeds ~1,200 tok | PRM-1 | Deleting table selection (RET-6) was wrong. The CI assertion is what turns that from a discovery into a build failure. |
| Gemini free-tier RPM is generous | — (the rate-limit page 403s automated clients) | The call-count argument weakens and RET-6 becomes optional rather than a win. |
| P1 flat and P2 below 85% | GATE-B | The thesis that semantics belong in the schema is wrong; the effort belongs in the corpus against the existing schema. Say so in the report rather than retrying. |
| The artifact exceeds ~12 MB gzipped | ETL-16 | Re-open question 4 before DB-1: the commit-the-artifact decision is sized on 8.91 MB. |

**Risks carried from the design, with their owners here:** the corpus is what breaks first (M6, mitigated
by COR-3 and the frozen `schema.sql`) · handedness cannot be closed from open data (D-1, a user
decision) · accuracy may not improve (GATE-B's stop trigger) · Cricsheet's CSV format is self-declared
*"an experiment"* (ETL-4's single parser interface and `version,2.4.0` assertion) · repository growth
(D-3's escalation trigger) · centralising semantics centralises the blast radius (G-2's line-by-line
review is the price of that trade).

---

## 12. Machine-readable copy

`docs/planning/tasks.json` carries the same 86 tasks with every field, plus the milestones, gates, CI
gates, in-flight dependencies, deferred items and the effort roll-up. It was generated from the same
table that rendered §8, so the two cannot disagree.

Per-task fields: `id`, `milestone`, `title`, `owner`, `size`, `estimate_minutes`, `wave`, `depends_on`,
`files_owned`, `steps`, `acceptance_criteria`, `verify_commands`, `commit_message`.

```bash
# dispatchable tasks right now (no unmet dependency), in wave order
$PY -I -c "
import json
d = json.load(open('docs/planning/tasks.json'))
done = set()                      # add completed task ids here
for t in sorted(d['tasks'], key=lambda t: t['wave']):
    if t['id'] not in done and all(p in done for p in t['depends_on']):
        print(t['wave'], t['id'], t['owner'], t['size'], t['title'])
"
```

Invariants a consumer may rely on, all asserted by the generator: task ids are unique · every
`depends_on` names an existing task · `size` is `S` or `M` and nothing else · no two tasks in the same
`wave` name the same file in `files_owned` · the dependency graph is acyclic.
