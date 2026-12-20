# 03 — Roadmap and task breakdown

Status: **plan only.** This document and `docs/planning/tasks.json` are the only files this run writes.
Nothing under `python_backend/`, `src/` or any other tracked path is modified, and nothing is committed.

Branch: `refactor/coding-practices` · HEAD `26d71ab` · 2026-12-18 (the `f977f47` this plan was
first written against is 13 commits behind: the twelve ADRs and the raw Cricsheet snapshot have
landed since, and §2 and DOC-1 are restated against the current tree)

Inputs, in order of authority:

- **`docs/design/data-and-rag/DESIGN.md`** — the recommended design. Every decision below is traceable
  to it; where this document adds a number it is marked **[M]** and was measured in this run.
- `docs/design/data-and-rag/design.json` — 22 evidence records, 15 checks, 6 open unknowns.
- `docs/planning/refactor/plan.json` — the in-flight refactor's eight work packages (WP1–WP8) and their frozen interfaces.
- `docs/product-analysis.md`, `docs/research/`, `docs/planning/refactor/audit-findings.json`.
- `docs/planning/05-frontend-ux-and-navigation.md` — the parallel frontend plan. It owns `src/`.
- `docs/planning/06-llm-provider.md` — the **accepted** LLM-provider decision (Groq for chat, a new
  Gemini key for embeddings and fallback, 2026-12-18). It owns `python_backend/llm.py` and
  `config.py`, and its LLM-3/LLM-4 touch three files this plan also touches (§2, §6).
- `docs/planning/04-pre-mortem.md` — the risk register for exactly this plan. Its eight launch-blocking
  Tigers are **mapped to task ids in both directions**: 04 §7 names the task that lands each mitigation,
  and the tasks that carry one say so in their steps (T5 → ETL-3/ETL-12, T3 → EVAL-1/GATE-B,
  T8 → EVAL-10, T11 → EVAL-9, T1 → CI-1/G-0, T7 → DOC-4/DB-1/DB-6, T6 → COR-3, T10 → DB-2/DB-4).
  A mitigation with no task id is a mitigation nobody will land — see §5.4.

---

## 1. Summary

**90 tasks across 8 milestones, 37 dependency levels, ≈78 h 30 of agent execution**, split 23×S and
67×M with nothing larger. Seven review gates, two accuracy gates and ten CI gates. The task breakdown
is designed for small subagents: every task names the files it owns, and tasks in the same wave own
disjoint files, so a wave can be dispatched concurrently without a merge conflict.

**The review gates are dependencies, not prose.** Each milestone's *"Entry: G-n passed"* is encoded
in `tasks.json`: `COV-1`/`EVAL-1` depend on `G-0`, `ETL-1` on `G-1`, `DB-1` on `G-2`, `PRM-1`/`PRM-6`
on `G-3`, `RET-2`/`RET-4` on `G-4`, `COR-1` on `G-4` and `G-5`, `GATE-B` on `G-6`. A dispatcher that
follows wave order therefore cannot start a milestone before its gate closes — which is why the wave
count is 37 rather than the 23 an un-gated graph produces. Two exceptions are stated rather than
hidden, because both are content authoring behind a frozen DDL and nothing imports them until a later
task does: **PRM-2/PRM-3/PRM-4** (glossary, table docs, coverage notes — every COR-* task reads them)
and **RET-1/RET-3** (the resolver and the FTS5 leg, fused only by RET-4). `EVAL-5` (gold P2) sits in
M1 but depends on M2's `ETL-3`, so M1 and M2 overlap by one task, by design.

Three preconditions are encoded the same way, because a precondition stated only in prose is a
precondition nobody waits for: `EVAL-6` (the gold-set freeze) depends on **`EVAL-10`**, the
two-annotator agreement test that 00 §7 calls blocking; `PRM-5` (prompt assembly) depends on
**`PRM-7`**, the stuffed-context trim without which its ≤6,000-token ceiling is unreachable; and
`GATE-B`, the only task that runs the product end to end, depends on **`EVAL-9`**, the prediction
runner that produces the file it scores.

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

Verified against the working tree at `26d71ab`, not against the plan's claims. Two rows changed
when the tree moved past `f977f47`: the twelve ADRs are **committed** (`8554a6f`), so DOC-1 audits
them instead of authoring them, and the raw Cricsheet snapshot is committed too (`2bd5989`).

| work package | status | evidence | consequence for this roadmap |
|---|---|---|---|
| WP8 — pytest suite | landed | `b442e92`; 546 tests pass in 3.76 s on the repo venv (Python 3.14.6) | Every task that changes behaviour must keep them green. Four of them pin the 2016 coverage claim (`test_api.py:208`, `test_db_limits.py:9`, `test_sql_repair.py:154`, `test_pipeline.py:260`) and two pin the legacy table set (`test_api.py:732-733`), so COV-1 and DB-3 are coordinated source+test changes, not one-sided edits. |
| WP8 — GitHub Actions CI | **not landed** | no `.github/` directory exists | CI-1 completes it. This is the hard blocker: the ETL gate, the token assertions, the FTS5 fixture and the eval no-regression check all need a runner. |
| WP8 — README and LICENSE | **not landed** | `README.md:95` still publishes the 51-query accuracy claim, `README.md:136` still clones `wicketwise.git`, `grep -c '^```' README.md` is 1 (odd, so a fence is open), and there is no `LICENSE` file | DOC-3 and DOC-4 finish it. DOC-3 also unblocks DB-1, since ODC-By §4.2 needs a licence story beside the committed artifact. |
| WP7 — frontend data flow | landed | `c03ab83` and `6aac3aa`; `src/ai/` and `src/services/` are gone, `src/app/actions/{summary,query,what-if,h2h}.ts` and `src/lib/backend.ts` exist | The wire contract is frozen. This roadmap changes it in exactly one place: DB-3 adds `pipeline_version` and `schema_version` to `HealthResponse`. Nothing else in `schemas.py` moves. |
| WP5/WP6 — frontend shell and API surface | landed | `f500621`, `f8cb258` | No task here touches `use-ai-feature.ts`, `AiFeaturePanel.tsx`, `ChatPanel.tsx`, `deps.py` or any route path. |
| Frontend UX plan (`docs/planning/05-frontend-ux-and-navigation.md`) | plan only | committed; its FE-UX-1…FE-UX-6 are Phase 0 quick fixes and FE-NAV-1…FE-NAV-16 the route-based navigation | It owns every file under `src/`. This roadmap's only frontend task is DB-6 (`src/components/attribution.tsx`, a new file); its one-line mount in `src/app/dashboard/layout.tsx` must be sequenced after **FE-NAV-2**, which rewrites that file wholesale, or handed to its owner. (The task id in earlier drafts, `FE-UX-9`, does not exist in `05`.) Run the two plans in parallel otherwise — they share no other file. |
| LLM-provider plan (`docs/planning/06-llm-provider.md`) | **decision accepted 2026-12-18**, implementation not started | ADR-0013; LLM-1…LLM-6 | **Three file collisions, and they are not optional.** LLM-3 owns `main.py`, `errors.py` and `schemas.py` to report provider + model on `/health`; DB-3 adds `pipeline_version` and `schema_version` to the same response and RET-6 deletes an agent from the same file. LLM-4 owns `render.yaml` and `.env.example`; DB-4 documents the same deploy. Serialise DB-3 and RET-6 after LLM-3, and DB-4 after LLM-4, or fold each pair into one change. The provider decision also replaces this plan's call-count argument with a token budget — see §6. |
| ADRs (`docs/adr/`) | **landed** | `8554a6f`: 0001–0012 plus `README.md`, and 0013 for the provider decision | DOC-1 audits and indexes them. Authoring them again would create a second `0001` — ten of the twelve are still `Status: Proposed`, which is correct until the owner approves the design. |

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
`data/work/cricsheet/extract/` (95 MB, 2,489 top-level entries, re-counted on this machine). Verify the
checksums before reading any of it: `(cd data/raw/cricsheet/2026-12-17 && shasum -a 256 -c SHA256SUMS)`.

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
| image **(CI-only)** | `docker build -f python_backend/Dockerfile -t wicketwise-api .` (context is the repo **root**) |
| $GH | `$GH` = `env -u GITHUB_TOKEN -u GH_TOKEN GH_CONFIG_DIR=$HOME/.config/gh-personal gh` |
| eval | `$PY eval/run_eval.py --mode gold --db <path> --gold eval/gold --out eval/results/<name>.json` |

**Docker is a CI step, never a local one.** Decision (c) of 2026-12-18 rules out Docker locally and
Docker/colima is not running on this machine (HANDOFF §5). Every `docker build` and `docker run` in
this plan — CI-1, MEAS-1, DB-2, RET-5 — executes on the GitHub `ubuntu-latest` runner, which has
Docker and honours `--cpus`. Locally those steps are **skipped and recorded as skipped**, not faked.

**`gh` is prefixed, always.** The global `gh` credential on this machine is a work account. Every
`gh` invocation in this plan is written `$GH …` (`env -u GITHUB_TOKEN -u GH_TOKEN
GH_CONFIG_DIR=$HOME/.config/gh-personal gh`), and a bare `gh` in a task is a bug.

A task is done when **its own verify commands pass and the backend suite is still green**. Red tests are
never "pre-existing" in this plan: the suite is green at `26d71ab` (546 tests collected, 271 test
functions across 11 files — the two numbers describe the same suite).

**Commits.** Conventional Commits with the scope the branch already uses (`feat(backend)`,
`fix(frontend)`, `test(etl)`, `docs(adr)`, `ci`, `build(backend)`, `chore`). **One local commit per
task**, after its verify commands pass. No push and no pull request unless the user asks for one.

**Spikes.** Measurement spikes live under `/tmp/wicketwise-spike/` and are labelled as spikes. Nothing
in `/tmp` is a deliverable.

**Secrets and providers.** No key of any kind exists yet. Since 2026-12-18 the stack is **Groq for
chat** (`openai/gpt-oss-120b`: ~8K tokens/min, ~200K tokens/day, ~1,000 requests/day) and a **new
Gemini key for embeddings and fallback** (~20 requests/day per model per Cloud project) —
`docs/planning/06-llm-provider.md`, ADR-0013. Two consequences bind this plan: **tokens, not calls,
are the chat limit** (PRM-7, PRM-5, RET-6, nfr-4b — ~9,700 tok per question divides into ~200K/day as
**~20 questions/day**), and **embedding requests are so scarce that query-time embedding cannot be on
the critical path** (nfr-4c: RET-3's lexical leg is the primary retriever and the dense leg is
opportunistic, so an embeddings 429 degrades to `retrieval=lexical-only` instead of failing). Every
task must be completable and verifiable without a key. Three touch the key boundary and each says so
in its own text: **EVAL-9** is fully exercised against a fake client and exits non-zero with the
variable's name when a real run is attempted without one; **RET-5**'s pre-warm becomes a no-op with one
warning; **GATE-B** cannot run at all, which is M7's entry criterion. The shared secret is
`API_SHARED_SECRET` on Render and `BACKEND_SHARED_SECRET` on Vercel, same value, sent as `x-api-key`.

---

## 4. Milestones at a glance

| id | milestone | tasks | agent time | gate | the one thing it must produce |
|---|---|---:|---:|---|---|
| M0 | Enforcement: CI, ADR audit, licence | 7 | 5 h | G-0 | a runner for every later gate |
| M1 | Honest baseline | 10 | 9 h | G-1 | a frozen 80-question gold set whose ground truth is recorded, the legacy parity number, and the prediction runner every later gate scores |
| M2 | ETL and the typed schema | 20 | 18 h | G-2 | a validated artifact whose checksums reproduce |
| M3 | Artifact and cut-over | 8 | 5 h 30 | G-3 / **GATE-A** | the product answering from 2008–2026 data |
| M4 | Prompt assembly | 8 | 6 h 30 | G-4 | a ≤6,000-token prompt: 981-tok whole schema + a 1,700-tok stuffed block |
| M5 | Retrieval | 8 | 6 h | G-5 | hybrid k=4, a lexical floor that survives a 429, and one fewer call *and* ~1,038 fewer tokens per question |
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
| G-0 | M0 | Lead reviews CI-2, DOC-1, DOC-3, DOC-4 and MEAS-1 (there is no DOC-2 — the twelve ADRs are committed, so DOC-1 audits them and DOC-2 was deleted rather than left to author a duplicate set). Confirms CI's first green run and enables branch protection. Blocks M1. |
| G-1 | M1 | Lead re-derives two gold rows per P1 task by hand and audits every rate-metric denominator. A gold set authored and checked by the same agent is not a gate. |
| G-2 | M2 | Lead reads `semantics.py` line by line against §Vocabulary and re-derives four metrics for three bowlers by hand from the raw CSV rows. |
| G-3 | M3 | Lead reviews DB-4/5/6 and EVAL-7, deploys, and performs a real rollback and roll-forward. |
| G-4 | M4 | Lead audits the glossary denominators against `semantics.py` and records the with/without-glossary ablation. |
| G-5 | M5 | Lead confirms the FTS5 fixture test fails without the OR rewrite, that `db.py`'s authorizer diff is empty, and that the call count dropped. |
| G-6 | M6 | Lead re-derives 20 randomly sampled pairs by hand and checks bucket and idiom coverage. |

### 5.2 The two accuracy gates

**What the two gates can and cannot see.** Both baselines before G-4 are produced by `--mode gold`,
which executes the gold SQL with **no model in the loop**. So GATE-A compares one gold-SQL run against
another: it is a **data-and-semantics parity detector**, exactly as ADR-0011 frames it, and it cannot
certify accuracy. The project's first model-in-the-loop number is produced by `eval/run_predictions.py`
(**EVAL-9**) and read at **G-4**; GATE-B is the only task that runs the full product end to end, and it
cannot run at all until the owner provisions a chat key (M7 entry).

**GATE-A — P1 no-regression (M3, after the database swap).** The 40 era-invariant questions must score
no worse than `eval/results/baseline-legacy.json`. Every delta needs a **written cause**, and
*"deliberate semantic correction"* is an allowed cause alongside *"Cricsheet has 8 more deliveries and
53 more runs"*. This is the resolution of the design's first accepted conflict: the compatibility path's
own gate would certify ts-010's 7.04 economy as correct, and it is 7.4% wrong. **Accuracy wins; parity
is a detector** (ADR-0011).

**GATE-B — the eval gate (M7).** nfr-1: **≥85% result-row exact match at ≥70% coverage**, with the
confidently-wrong count reported as *the observed count plus its exact 95% upper bound* — at n=80 a
flawless run certifies only **≤4.5%**, so a bare "≤2%" is not a claim this sample size can support
(04 §T3, option (a); n=183 would be needed for a flawless run to certify 2%, n=277 to survive one
error). Scored on result rows rather than SQL similarity, because there are many correct statements and
one correct answer.

| partition | n | baseline | target |
|---|---:|---|---|
| P1 era-invariant (2008–2016) | 40 | the pre-migration score | no regression |
| P2 newly answerable (2017–2026) | 20 | **0% by construction** — the rows do not exist | ≥85% |
| P3 honesty | 20 | — | an explicit *"not held"* scores as **correct** |

Scored separately so the contributions are distinguishable: retrieval recall@4 against the gold
`doc_id`, entity-resolution top-1, accuracy with and without the stuffed glossary, hybrid vs dense-only,
and `k ∈ {2,4,6}`. `temperature=0` is pinned, so the runs are reproducible and EVAL-9's cache makes a
re-run free for anything that did not change — which matters, because the full matrix is ~2,304 chat
calls (04 §T11) and, at nfr-4b's ~9,700 tokens per question, about **9.3 M tokens against a ~200K/day
cap — roughly 47 days of quota**, with one single-configuration run costing ~776K tokens, i.e. ~4 days.
Order the ablations by information: glossary on/off and hybrid vs dense-only first, `k` last.

**Stop trigger, pre-committed (PROD-10):** a plateau below 75% after six focused weeks stops further
investment. In that case DESIGN.md's own reading applies — the thesis that semantics belong in the
schema is wrong, and the effort belongs in the corpus alone.

### 5.3 CI gates

Each is added by the task that makes it enforceable, never before:

| gate | added by | what it asserts |
|---|---|---|
| python / node jobs | CI-1 | ruff check, ruff format --check, 546 pytest tests, npm typecheck, lint, format:check, build |
| secret scan | CI-1 | fails on an `AIzaSy` literal anywhere outside .git, node_modules, .next, .venv |
| image build **(CI-only)** | CI-1 | `docker build -f python_backend/Dockerfile .` — context is the repo root |
| ETL five-axis gate | CI-3 | end-to-end fixture build, manifest checksums, peak RSS ≤50 MB, and the reduced-innings axis (04 §T5) |
| schema token budget | PRM-1 | fails the build above 1,200 tok for the rendered whole schema |
| stuffed-context budget | PRM-7 | fails above **~1,700 tok** for glossary + table docs + coverage together (DESIGN.md §3 trims them from ~5,340) |
| prompt token budget | PRM-5 | fails above **6,000 tok** for the assembled `sql_generation` prompt — the ceiling is the provider's, not the content's: Groq's ~8K tokens/min must hold this prompt *plus* a ~2,000-tok repair (DESIGN.md §3, nfr-4b) |
| per-question token budget | EVAL-9 | a prediction run fails when a question exceeds **~9,700 tok** end to end (≤6,000 SQL + ≤2,000 repair + ~1,100 prose + ~550 completion) and records token count beside call count — ~9,700 divides into Groq's ~200K/day as **~20 questions/day**, which is the real capacity figure |
| FTS5 non-zero hits | RET-3 | fixture query set must each return ≥1 hit (the silent-zero-recall bug) |
| execute every example | COR-1 | every corpus pair runs against the artifact and returns its author-asserted row count (RAG-7, recorded as implemented, never enforced) |
| eval no-regression | GATE-B | gates on no-regression against the frozen baseline, not on an absolute score |

**CI gates on no-regression, not on an absolute.** An absolute threshold in CI turns a known limitation
into a permanently red build; a no-regression check turns a *new* limitation into a failed pull request,
which is the behaviour that is actually wanted.

### 5.4 Where the pre-mortem's launch-blockers land

`docs/planning/04-pre-mortem.md` ranks eleven Tigers, eight of them launch-blocking, and assigns them to
**role labels with calendar dates**. A role label cannot be dispatched. This table is the other half of
04 §7's: every launch-blocking mitigation either names the task that carries it or is named an **owner
action** — and nothing is left implied.

| risk (04) | mitigation | lands in |
|---|---|---|
| **T1** — no CI, no key | two workflows: `ci.yml` keyless, `eval.yml` `workflow_dispatch` + key | **CI-1** (ci.yml), **EVAL-9** (the key-gated runner `eval.yml` invokes), **G-0** (owner push) |
| **T2** — leaked keys, open endpoint | rotate, restrict, alert, secret scanner | **owner action** (HANDOFF §3.1–3.2) + **CI-1**'s `AIzaSy` guard |
| **T3** — ≤2% unmeasurable at n=80 | option (a): publish the observed count and its 95% upper bound | **EVAL-1** (the scorer prints intervals), **EVAL-6** (README wording), **GATE-B** (the gate's own statement) |
| **T4** — P2 gold rows circular | independent reader, literal gold values, blocking diff | **EVAL-5** (authored behind the frozen DDL), **EVAL-7** (fills the rows post-swap) |
| **T5** — `phase` wrong for reduced-overs innings | `is_reduced` + balls/overs bowled, fifth validation axis, glossary wording, a D/L gold question | **ETL-3** (columns, before ETL-11), **ETL-12** (fifth axis), **PRM-2** (glossary wording), **COR-EDG-1** (the D/L question) |
| **T6** — corpus v2 is the schedule | time ten pairs, then decide staged vs big-bang | **COR-3** (measures cost per pair; lead go/no-go) |
| **T7** — ODC-By §4.2 undone on a public repo | artifact + licence text + notice + in-DB row in one commit, asserted by a grep | **DB-1** (licence text + provenance), **DB-6** (the UI notice), **DOC-4** (README notice + the §9 grep) |
| **T8** — nobody owns the eval; P3 needs a judge | name one EVAL owner; budget a second annotator; run K4's 30-question agreement test | **EVAL-10** (runs and records it), and the owner actions beside it — naming the owner and funding the annotator are **not** agent-doable |
| T9 — attribute error budget | appearance-count cross-check, `'Unknown'` rows | **ETL-9**, **PRM-4**, **PRM-6** |
| T10 — build trigger and gunzip layer | gunzip in a builder stage; stop redeploying prod on every ETL commit | **DB-2** (builder stage), **DB-4** (`buildFilter`, concurrency) |
| T11 — ablation matrix vs the quota | cache per `(config, question)`; run the matrix once; order by information | **EVAL-9** (the cache), **GATE-B** (ablation order) |

Two of 04's launch-blockers are **owner actions with no task**, and they are the two this plan cannot
start without: key rotation (T2) and naming an eval owner plus funding the second annotator (T8). Both
belong in HANDOFF §3's owner list; this document can only point at them.

---

## 6. Parallelism and file ownership

The wave number on each task is its longest dependency path from a root. **Tasks sharing a wave own
disjoint files and may be dispatched concurrently.** Both halves are checked mechanically against
`tasks.json`, and the three tables in this section — the shared-file list, every milestone's lane
table, and §9's roll-up — are **generated from it**, so prose cannot drift from data. The invariant
actually checked is the stronger one: *every file named by more than one task is **transitively
ordered** by `depends_on`*, not merely absent from a shared wave.

**Eleven** files are touched by more than one task and are therefore **serialised by an explicit
`depends_on`**, not by convention. The table is generated from `tasks.json`, in wave order, so it
cannot drift from the data:

| file | tasks, in order | why they are not merged into one task |
|---|---|---|
| `.github/workflows/ci.yml` | CI-1 → CI-2 → CI-3 → PRM-1 → PRM-7 → COR-1 | each adds a gate only once the thing it gates exists |
| `eval/README.md` | EVAL-1 → EVAL-6 | harness documentation, then the baseline's provenance |
| `python_backend/agents/result_formatting.py` | COV-1 → PRM-6 | derived coverage window, then "what is not held" |
| `python_backend/agents/text_to_sql.py` | COV-1 → PRM-5 | derived coverage window, then the stuffed prompt |
| `python_backend/tests/test_api.py` | COV-1 → DB-3 | the 2016 pins, then the expected-table set |
| `python_backend/tests/test_pipeline.py` | COV-1 → RET-6 | the 2016 pin, then the deleted agent |
| `eval/gold/MANIFEST.sha256` | EVAL-6 → EVAL-7 | freeze, then the one legitimate unfreeze for P2 rows |
| `eval/gold/p2.json` | EVAL-5 → EVAL-7 | questions with `pending_rows`, then the gold rows |
| `python_backend/Dockerfile` | DB-2 → RET-5 | decompression and index build, then index pre-warm |
| `python_backend/main.py` | DB-3 → RET-6 | expected tables and health, then the agent deletion |
| `python_backend/examples.py` | COR-1 → COR-4 | v2 loader, then v1 retirement |

**Three files are shared with the other two plans and cannot be serialised by `depends_on`**, because
the other id lives in another document. They carry an `external_coordination` note in `tasks.json`
instead, and their owners must agree an order: `python_backend/main.py` + `schemas.py` (DB-3, RET-6 ↔
**06**'s LLM-3), `render.yaml` + `.env.example` (DB-4 ↔ **06**'s LLM-4), and
`src/app/dashboard/layout.tsx` (DB-6's mount ↔ **05**'s FE-NAV-2).

**The frontend.** `docs/planning/05-frontend-ux-and-navigation.md` owns every file under `src/`. This
roadmap touches `src/` exactly once, in **DB-6**, which creates a new file
(`src/components/attribution.tsx`); its one-line mount in `src/app/dashboard/layout.tsx` is sequenced
after that plan's **FE-NAV-2**, which rewrites that file wholesale, or handed to its owner. Otherwise
the two plans share no file and can run in parallel. One NFR falls between them and is listed as a
cross-plan follow-up rather than silently assumed: **NFR-8's `/health` ping on page load** is owned by
neither plan today.

**Three things no task in this plan may do**, because the design depends on them staying as they are:

1. Widen `db.py`'s authorizer allowlist. FTS5 goes in a separate file behind a separate connection
   precisely so that nfr-7 holds (ADR-0010).
2. Add an LLM call **or a prompt token** without deleting one (nfr-4). Since the provider decision of
   2026-12-18 the binding chat limit is **tokens** — ~8K/min and ~200K/day on Groq — and the binding
   retrieval limit is **embedding requests**, ~20/day on the new Gemini project. The old form of this
   rule ("the free-tier *call* count, not the token count, is the binding limit", LLM-7) is void, and
   the tasks that rested on it (PRM-5's ceiling, RET-6's justification) are restated in §8.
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

Commit: `feat(backend): add five <bucket> pairs to corpus v2 (<shard>)` — **the shard basename in
parentheses is part of the subject, not optional.** Without it the five tasks in one wave produce five
commits all reading `add five bowling pairs to corpus v2`, and `git log --oneline` stops being a record
of which shard landed. `tasks.json` carries all 23 literal subjects, one per shard.

---

## 8. Task breakdown

### M0 — Enforcement: CI, ADR audit, licence

*Why this milestone exists.* Every gate this plan depends on currently has nowhere to run: there is no `.github/` directory at all, although the decision register records QA-4's CI gate and RAG-7's execute-every-example rule as implemented. Code outranks prose, so standing up CI is task one. The ADR half of this milestone changed shape when the tree moved past `f977f47`: the twelve ADRs are committed, so DOC-1 **audits** them rather than authoring a second set under different slugs.

| | |
|---|---|
| Entry | None. M0 can start immediately on `refactor/coding-practices`. |
| Exit | The CI workflow is authored and locally proven (the owner's push makes it green and required, at G-0); the twelve committed ADRs are audited and indexed; the repository has a LICENSE and a README whose commands run; the CPU baseline is recorded, with the 0.1-CPU ratio either measured on the CI runner or explicitly deferred to the first deploy (D-5). |
| Gate | G-0 |
| Tasks | 7 (4×S, 3×M) ≈ 5 h 00 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 0 | CI-1, DOC-1, DOC-3, MEAS-1 |
| 1 | CI-2, DOC-4 |
| 2 | G-0 |


**CI-1 — GitHub Actions CI: python 3.12 job, node 24 job, secret scan, image build**
owner: lead · size: M · depends_on: — · wave: 0
files: `.github/workflows/ci.yml`

Steps

1. Create `.github/workflows/ci.yml`, triggers `push` and `pull_request`, with `concurrency: {group: ${{ github.workflow }}-${{ github.ref }}, cancel-in-progress: true}`.
2. Job `python` on `ubuntu-latest`, `python-version: '3.12'` (the Dockerfile's runtime; the local venv is 3.14.6 and the Dockerfile header records 3.14 as untested across this stack). Steps: `pip install -r python_backend/requirements-dev.txt`, `ruff check python_backend`, `ruff format --check python_backend`, `pytest python_backend/tests`.
3. Job `node` with `node-version-file: .nvmrc` — **24**, matching `package.json`'s `engines: {node: "24.x"}` and the Vercel runtime (decision (c) of 2026-12-18). Do not pin `'20'`: CI would then test a version nothing deploys on. Steps: `npm ci`, `npm run typecheck`, `npm run lint`, `npm run format:check`, `npm run build`.
4. In the `python` job add the secret guard: fail if `grep -rn 'AIzaSy' . --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.next --exclude-dir=.venv` matches anything (SEC-7).
5. Add `docker build -f python_backend/Dockerfile -t wicketwise-api .` — context is the repository ROOT, matching `render.yaml`'s `dockerContext: .`. The plan.json verify line that builds with context `python_backend` is stale; do not copy it.
6. Do not add any gate that has no implementation yet (ETL, eval, corpus). CI-3, PRM-1, RET-3 and COR-1 each add their own step when the thing they gate exists.

Acceptance criteria

- The workflow is authored and every command that *can* run here does: ruff, 546 pytest tests and the secret grep. `npm ci` (needs the configured mirror) and the Docker step are **CI-only** and are recorded as skipped locally, not faked.
- The secret guard is proven negatively **without a commit**: a scratch file containing `AIzaSy` under the repo tree makes the grep step exit non-zero, and deleting it makes it pass. Do not prove it by pushing a scratch commit — this plan does not push (§3).
- `pytest` reports 546 passed locally; the 3.12 run is CI's job, and any failure that 3.14 does not show is reported as a finding, not retried.
- The workflow **parses**, its job names are exactly `python` and `node` (branch protection will require those strings), every `uses:` is a pinned published action, and `node-version-file: .nvmrc` resolves to 24 here.
- **It passes on the owner's first push** — no "fix CI" follow-up commit. That is the real bar, and it is met by only writing steps whose local equivalents are green *before* the commit, never by iterating against the runner. This task does **not** push and does **not** open a pull request (§3, HANDOFF §1); whether the first run was green is checked at G-0, by the owner, and a red first run is a finding against this task.
- No criterion here requires a pull request to exist. A subagent that cannot satisfy a criterion without pushing has found a bug in the criterion, not a reason to push.

Verify: `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `$PY -m pytest python_backend/tests -q` · `bash -c 'python3 -c "import yaml; yaml.safe_load(open(\".github/workflows/ci.yml\"))" && echo workflow-parses'`
Commit: `ci: add python 3.12 and node 24 jobs, secret scan and image build`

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

Verify: `$GH run list --limit 5` · `git log --oneline -1 -- .github/workflows/ci.yml`
Commit: `ci: cache pip and npm and skip doc-only pushes`

---

**DOC-1 — Audit the twelve committed ADRs against DESIGN.md**
owner: junior · size: S · depends_on: — · wave: 0
files: `docs/adr/0001-cricsheet-single-source-of-truth.md` … `docs/adr/0012-unknown-lookup-row-for-missing-attributes.md`, `docs/adr/README.md` (the twelve committed files, listed in full in `tasks.json`)

Steps

1. **These ADRs already exist**, committed in `8554a6f` with different slugs from the ones earlier drafts of this plan invented (`0001-cricsheet-single-source-of-truth.md`, not `0001-cricsheet-source-of-truth.md`, and so on). Do not author new files and do not renumber: a second `0001` would collide with the committed one. Note that the directory holds **more than the twelve this task audits**: 0013 (Groq/Gemini), 0014 (route-based navigation) and 0015 (the `--input`/`--border` split) belong to `06` and `05` and are **not** in this task's scope — but the index in step 5 must still list them, because the index describes the directory, not this task. Read the `architecture-decision-records` skill for the format this audit checks against.
2. Check each file carries its load-bearing number with a unit — 0002 the identical sorted SHA-256 `35eccfc3…` and the 517-of-577 date-format trap; 0003 the 5.6–11.2% economy / 10.7–20.5% average error; 0004 116.9 ms view vs 0.88 ms rollup; 0005 39.53 MB vs 49.82 MB; 0006 981 tok whole schema vs 983 tok for today's 5-table selection; 0007 the ~97% boilerplate failure and 40/40 lexical top-1; 0008 908 MB of float32 and ~32.5 s/query at 10×; 0009 39.53 MB raw / 8.91 MB gz; 0010 the measured `authorizer denied action=19 target='data_version'`; 0011 ts-010's legacy-identical 7.04 economy; 0012 1-of-331 bowlers against 503 unknown players — and add any that is missing.
3. Check each against DESIGN.md. Where they disagree, write the disagreement up for the lead (G-0); do **not** edit an accepted ADR. An accepted decision is superseded by a new ADR, never rewritten.
4. Leave the ten `Status: Proposed` ADRs proposed. Promotion is the owner's act, when the data/RAG design is approved (HANDOFF §3.5).
5. Make `docs/adr/README.md`'s index list exactly the files on disk, with the status each file declares — **re-read the directory rather than trusting any count in a planning document**, because `05` and `06` are adding ADRs (0014, 0015) concurrently.

Acceptance criteria

- No new ADR file and no renumbering; the count on disk is unchanged except for a genuinely missing file.
- Every ADR names at least one measured number with its unit, and none contradicts DESIGN.md.
- `docs/adr/README.md` lists exactly the files present, with honest statuses.
- Contradictions are findings for G-0, not silent edits.

Verify: `ls docs/adr/ | sort` · `bash -c 'for f in docs/adr/0*.md; do grep -q "## Consequences" "$f" || echo "MISSING Consequences: $f"; done; echo audited'` · `bash -c 'for f in docs/adr/0*.md; do grep -q "$(basename $f)" docs/adr/README.md || echo "NOT INDEXED: $f"; done; echo indexed'`
Commit: `docs(adr): audit the committed ADRs against the design and fix the index`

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
6. **Carry the canonical ODC-By attribution sentence and assert it with a grep** (02 §5.2, §9 — 04 §T7). The sentence is canonical in 02 §5.2 and byte-identical in ADR-0001; copy it, never re-word it. The check is one command over the carriers that exist *at this point in the plan*:
   `grep -rLF 'Contains information from' README.md data/raw/*/README.md` — it must print nothing. Today it prints `README.md`, which is this task's starting condition. The other two carriers arrive later and are asserted by their own owners: `src/components/attribution.tsx` by **DB-6** and the artifact-side notice by **DB-1**; `data/NOTICE.md`, if the owner wants a repository-root notice, is **unowned by any task** and is listed as a cross-plan follow-up rather than quietly assumed. The full four-carrier grep becomes a CI step only once every carrier exists — G-3 is the gate that checks it.
7. Run every command in the finished README verbatim from a clean checkout and fix what does not work.

Acceptance criteria

- `grep -c '^```' README.md` is even.
- No `shields.io` badge whose value is a frozen literal remains.
- The install path is `pip install -r python_backend/requirements.txt` and the run path is `uvicorn python_backend.main:app` from the repository root.
- No accuracy percentage appears anywhere in the file.
- `grep -rLF 'Contains information from' README.md data/raw/*/README.md` prints nothing, and the sentence is byte-identical to 02 §5.2's.

Verify: `bash -c 'n=$(grep -c "^```" README.md); [ $((n % 2)) -eq 0 ] && echo "fences balanced: $n" || { echo "UNCLOSED FENCE: $n"; exit 1; }'` · `bash -c 'grep -qn WicketWise-LLM-Project README.md && ! grep -qn "wicketwise.git" README.md && echo clone-url-ok'` · `bash -c 'out=$(grep -rLF "Contains information from" README.md data/raw/*/README.md); [ -z "$out" ] && echo attribution-present-everywhere || { echo "MISSING ATTRIBUTION: $out"; exit 1; }'`
Commit: `docs: rewrite the README for the current two-process layout`

---

**MEAS-1 — Measure the CPU-share penalty the whole latency argument rests on**
owner: junior · size: M · depends_on: — · wave: 0
files: `scripts/measure_cpu_penalty.py`, `docs/etl/measurements/cpu-penalty.md`, `.github/workflows/measure.yml`

Steps

1. Write `scripts/measure_cpu_penalty.py` — **this task creates it; no earlier task did.** It takes `--db`, runs the three shapes DESIGN.md timed (the top-10 run scorers aggregate at 96.41 ms raw, the compatibility-path shape at 458–491 ms, the view form at 116.9 ms) through `python_backend.db.run_select`, takes the minimum of five warm runs per shape, and prints one JSON record.
2. Run it **unconstrained on this machine** and record the baseline column. This half needs no Docker and is the half that runs here.
3. The constrained half is a CI job, not a local command (§3: Docker is CI-only). Add `.github/workflows/measure.yml`, `workflow_dispatch` only: build the image, then `docker run --rm --cpus 0.1 --memory 512m -v "$PWD":/repo:ro wicketwise-api python /repo/scripts/measure_cpu_penalty.py --db /repo/python_backend/wicketwise.db`. Note the mount — `/repo`, the repository root. The form earlier drafts carried (`-v "$PWD/python_backend":/d:ro … python /d/../measure.py`) resolved to the container root and could never have run.
4. Write the result as a table: shape, unconstrained ms, 0.1-CPU ms, ratio, clears `sql_timeout_ms=2000`? If the CI job has not been dispatched, write `deferred (D-5)` in the ratio column and say so. An empty column is honest; a guessed one is not.
5. State in one line that a cgroup CPU quota is not Render's shared 0.1 vCPU, so this narrows the unknown rather than closing it (D-5) — and that 04 §8 rank 3 measures Render's *memory* on the same deploy, which is the experiment that can invalidate the winner.

Acceptance criteria

- `scripts/measure_cpu_penalty.py` exists, runs here with no Docker, and emits the three baseline timings.
- A measured ratio replaces the assumed 10× in every later estimate, **or** the document records the ratio as deferred with the reason.
- If the measured ratio is ≤3×, raise it immediately: DESIGN.md §Measurements that could overturn this says Candidate A's latency objection mostly dissolves at 3× and the recommendation itself is back in play.

Verify: `$PY scripts/measure_cpu_penalty.py --db python_backend/wicketwise.db` · `cat docs/etl/measurements/cpu-penalty.md` · `bash -c 'python3 -c "import yaml; yaml.safe_load(open(\".github/workflows/measure.yml\"))" && echo measure-workflow-parses'`
Commit: `docs(etl): measure the 0.1-CPU penalty behind every latency claim`

---

**G-0 — Review gate M0**
owner: lead · size: S · depends_on: CI-1, CI-2, DOC-1, DOC-3, DOC-4, MEAS-1 · wave: 2
files: none owned — review only

Steps

1. Review every junior task in M0 against its acceptance criteria, not against its diff summary.
2. Check the three things a junior cannot check: that CI's job names match what branch protection will require, that no ADR contradicts DESIGN.md, and that MEAS-1's ratio has not invalidated the recommendation.
3. **Owner action, and the only step in M0 that leaves this machine:** push the branch, open the pull request, confirm the first green run in the Checks tab, then enable branch protection requiring `python` and `node` on `main`. Nothing in M0 is pushed before the owner asks (§3).

Acceptance criteria

- CI is green and required on `main` — confirmed by the owner, because pushing is an owner action.
- The twelve committed ADRs are audited, the index matches the files on disk, and any contradiction with DESIGN.md is written up rather than silently edited.
- The CPU baseline is recorded, and the ratio is either measured on the runner or marked deferred (D-5).
- If MEAS-1 measured ≤3×, M1 does not start until the user has seen DESIGN.md §Measurements that could overturn this.

Verify: `$GH run list --limit 3` · `ls docs/adr | wc -l`
Commit: `chore: close milestone M0 (enforcement)`

---

### M1 — Honest baseline: derived coverage, frozen gold set

*Why this milestone exists.* The 43% accuracy figure is unreproducible and the coverage window is hand-written in eight places and derived in none. Freeze the gold set *before* anything changes, or the before number never exists.

| | |
|---|---|
| Entry | G-0 passed — **encoded**: COV-1 and EVAL-1 depend on `G-0`, so wave order enforces it. K4's two-annotator, 30-question, ≥90%-agreement test is now **EVAL-10**, and **EVAL-6 depends on it**, so the gold set cannot be frozen before the test has run or been explicitly waived in writing (00 §7, 04 §T8). Two halves of it stay **owner actions** that no task can perform: naming one eval owner, and funding the second annotator (₹4,000–12,000). |
| Exit | `grep -rn '2008 to 2016' python_backend` is empty; 80 gold records are frozen behind a checksum manifest; the legacy **data-parity** baseline is committed and reproduces on a second run; the prediction runner every later gate scores exists and is unit-tested without a key. |
| Gate | G-1 |
| Tasks | 10 (2×S, 8×M) ≈ 9 h 00 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 3 | COV-1, EVAL-1 |
| 4 | EVAL-2, EVAL-3, EVAL-4, EVAL-9 |
| 5 | EVAL-10 |
| 6 | EVAL-6 |
| 7 | G-1 |
| 10 | EVAL-5 |


**COV-1 — Derive the coverage window from the data and unpin it from eight places**
owner: lead · size: M · depends_on: G-0 · wave: 3
files: `python_backend/coverage_window.py`, `python_backend/agents/text_to_sql.py`, `python_backend/agents/result_formatting.py`, `python_backend/agents/sql_debugging.py`, `python_backend/db.py`, `python_backend/tests/test_api.py`, `python_backend/tests/test_db_limits.py`, `python_backend/tests/test_sql_repair.py`, `python_backend/tests/test_pipeline.py`, `python_backend/tests/test_coverage_window.py`

Steps

1. Add `python_backend/coverage_window.py`: `coverage_window(conn) -> CoverageWindow` with `first_date`, `last_date`, `match_count`, `label` (`'IPL seasons 2008 to 2026'`), computed by `MIN/MAX` over the match date and cached per connection (`functools.lru_cache` keyed on `id(conn)` leaks; use an attribute on the connection object or a module-level dict keyed by `settings.db_path`).
2. Make it schema-aware across the cut-over: try `SELECT MIN(start_date), MAX(start_date), COUNT(*) FROM match` first, fall back to the legacy `Match.Match_Date`, raise `SchemaError` if neither table exists. Both branches must be exercised by tests — this module is the only code that has to work against both databases.
3. Replace the two behavioural strings — `agents/text_to_sql.py:59` ('The data covers IPL seasons 2008 to 2016 only.') and `agents/result_formatting.py:49` ('it covers IPL seasons 2008 to 2016') — with the rendered window, passed in as a prompt variable, not interpolated into the system role by f-string (LLM-8).
4. Fix the two documentary strings (`agents/sql_debugging.py:136`, `db.py:25`) to say 'the dataset ends at the last loaded match' rather than naming a year.
5. Update the four test files that pin 2016: `test_api.py:208`, `test_db_limits.py:9`, `test_sql_repair.py:154`, `test_pipeline.py:260`. They must assert the *derived* phrase, not a literal year, or they will fail again at the cut-over.
6. **Prefer provenance over inference where provenance exists.** Once the new artifact ships (DB-1/DB-3) the database carries a provenance row — snapshot date, `pipeline_version`, `schema_version`. Read the window from it when the table is present and fall back to `MIN/MAX(match date)` when it is not, so the rendered string is *the artifact's own claim about itself* rather than a second derivation that can disagree with it. Both branches are tested; neither is a literal year. This is the whole of the "replace the hard-coded coverage string" follow-up — `agents/text_to_sql.py`, `agents/result_formatting.py`, `agents/sql_debugging.py`, `db.py` and their four tests are all owned here, so no other task may touch those strings.

Acceptance criteria

- `grep -rn '2008 to 2016' python_backend` returns zero hits.
- A test builds a two-match fixture dated 2019 and 2024 and asserts the rendered phrase names 2019 and 2024 — proving derivation, not a renamed constant.
- All 546 existing tests still pass; the suite count grows, nothing is deleted to make it pass.
- No prompt gains an f-string containing user text (LLM-8 unchanged).

Verify: `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `$PY -m pytest python_backend/tests -q` · `bash -c 'grep -rn "2008 to 2016" python_backend --include="*.py" && exit 1 || echo "no pinned coverage window"'`
Commit: `fix(backend): derive the coverage window from the database instead of pinning 2016`

---

**EVAL-1 — Eval harness: gold-set format, result-row scorer, partition report**
owner: lead · size: M · depends_on: G-0 · wave: 3
files: `eval/README.md`, `eval/schema.py`, `eval/score.py`, `eval/run_eval.py`, `eval/tests/test_score.py`

Steps

1. Define the gold record in `eval/schema.py` (pydantic): `id`, `partition` (`P1|P2|P3`), `question`, `gold_sql` (nullable for P3), `gold_rows` (list of rows, nullable until the artifact exists), `expects_abstention` (bool), `gold_doc_id` (for recall@4), `entities` (for resolver scoring), `notes`, `schema_version`.
2. Write `eval/score.py`: result-row exact match. Compare as a multiset of tuples unless `gold_sql` contains `ORDER BY`, in which case compare as an ordered list; normalise floats to 2 decimal places and state that rule in the README; a row count mismatch is a miss, never a partial credit.
3. Classify each prediction as `correct`, `abstained`, `wrong` or `error`, and compute coverage (answered / total) and confidently-wrong rate (wrong / answered) separately — nfr-1 gates on both and a single accuracy number hides the trade.
4. `eval/run_eval.py --db <path> --gold eval/gold --out eval/results/<name>.json` runs gold SQL against a database with no LLM at all (`--mode gold`), or scores a predictions file produced by `eval/run_predictions.py` (`--mode predictions --predictions <file>`, **EVAL-9** — this harness never calls a model itself). Be precise about what each mode measures: `--mode gold` measures the data and the harness; only `--mode predictions` measures the product. No key exists, so the harness must be fully exercisable without one.
5. Write the scorer's own unit tests first: equal multisets in different order pass; a differing float at the third decimal passes; a missing row fails; an abstention against an abstention-expected record passes.
6. Report every rate with its **exact Clopper-Pearson two-sided 95% interval** (04 §T3, option (a)): at n=80 a flawless run certifies only ≤4.51% confidently wrong, so the scorer prints `0 of 80 wrong, 95% upper bound 4.5%` and never a bare `≤2%`. Print the interval beside accuracy too — 68/80 is [75.3%, 92.0%], which contains PROD-10's own 75% stop trigger, and a gate whose pass and kill criteria share an interval decides nothing until the interval is published.

Acceptance criteria

- `run_eval.py --mode gold` against `python_backend/wicketwise.db` executes every P1 gold statement through `python_backend.db.run_select` (the real guard, not a bare sqlite3 connection) and emits per-partition counts.
- The output JSON records the database path, its SHA-256, the gold-set manifest hash and the harness version, so a number can be traced to the file that produced it.
- `eval/tests/test_score.py` passes with no network and no key.
- Running the harness never writes to the database (`mode=ro` is inherited from `db.py`).
- Every reported rate carries its 95% interval, and `eval/README.md` states that n=80 cannot certify 2% (n=183 for a flawless run, n=277 to survive one error).

Verify: `$PY -m pytest eval/tests -q` · `$PY eval/run_eval.py --mode gold --db python_backend/wicketwise.db --gold eval/gold --out /tmp/wicketwise-spike/eval-smoke.json` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `test(eval): add the result-row eval harness and its scorer`

---

**EVAL-2 — Gold set P1, questions 1–20 (era-invariant, 2008–2016)**
owner: junior · size: M · depends_on: EVAL-1 · wave: 4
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
owner: junior · size: M · depends_on: EVAL-1 · wave: 4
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
owner: junior · size: M · depends_on: EVAL-1 · wave: 4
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
owner: junior · size: M · depends_on: EVAL-1, ETL-3 · wave: 10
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
owner: junior · size: S · depends_on: EVAL-2, EVAL-3, EVAL-4, EVAL-10 · wave: 6
files: `eval/gold/MANIFEST.sha256`, `eval/results/baseline-legacy.json`, `eval/README.md`

Steps

1. Write `MANIFEST.sha256` over every gold file (sorted by name) and have `run_eval.py` refuse to run when a gold file's hash is absent from the manifest — an unfrozen gold set is a moving gate.
2. Run P1 and P3 against `python_backend/wicketwise.db` and commit the output as `eval/results/baseline-legacy.json`.
3. Add to `eval/README.md`: `baseline-legacy.json` is produced by `--mode gold`, so it is the project's first reproducible **data-parity** number — gold SQL executed against the legacy database with **no model in the loop**. It is a *detector* for the cut-over (ADR-0011), not an accuracy baseline and not a target; the first accuracy number arrives at G-4, through `eval/run_predictions.py`. The 43% figure in the git history is not reproducible (QA-3).
4. Record which ground-truth route the gold set took, in one line, before the freeze: either K4's two-annotator / 30-question / ≥90%-agreement test ran (give the date and the figure), or the owner waived it and G-1's single-lead re-derivation is the substitute (00 §7).

Acceptance criteria

- `run_eval.py` exits non-zero when any gold file is edited without regenerating the manifest.
- `baseline-legacy.json` records the database SHA-256 and the harness version.
- P2 is reported as `0/20 by construction` rather than skipped.
- `eval/README.md` names the ground-truth route — the agreement figure or the recorded waiver — and calls `baseline-legacy.json` a data-parity detector rather than an accuracy figure.

Verify: `$PY eval/run_eval.py --mode gold --db python_backend/wicketwise.db --gold eval/gold --out eval/results/baseline-legacy.json` · `shasum -c eval/gold/MANIFEST.sha256`
Commit: `test(eval): freeze the 80-question gold set and record the legacy baseline`

---

**EVAL-9 — Prediction runner: question → the real pipeline → a recorded predictions file**
owner: lead · size: M · depends_on: EVAL-1 · wave: 4
files: `eval/run_predictions.py`, `eval/tests/test_run_predictions.py`

*Why this task exists.* Before it, **no task in this plan ran the product.** GATE-B and G-4 both score a `.jsonl` predictions file that nothing produced, and every number the plan generated came from `--mode gold`, which executes gold SQL with no model involved. This is the missing half of the definition of done.

Steps

1. `eval/run_predictions.py --gold eval/gold --config <name> --out eval/results/<name>.jsonl` takes each gold question through the **real** pipeline — the same `build_planners` graph the API uses, never a re-implementation — and records one JSON line per question: `id`, `predicted_sql`, `rows`, `abstained`, `chat_calls`, `embed_calls`, `prompt_tokens`, `completion_tokens`, `provider`, `model`, `latency_ms`, `error`.
2. Key-gated and cached per `(config, question, corpus fingerprint)`, so a re-run pays only for what changed; `temperature=0` is pinned, so a cached prediction is as valid as a fresh one (04 §T11 mitigation 1). With no key the command exits non-zero with a one-line message naming the environment variable — never a traceback and never a silent empty file.
3. Record the **token count beside the call count** and fail a run when a question exceeds nfr-4's per-question budget (~4,800 tok end to end). On Groq the day is ~200K tokens and the minute is ~8K, so a prompt that silently doubles exhausts the day rather than slowing down.
4. Throttle to the provider's pacing — one question per minute is the realistic ceiling at that budget — and resume from a partial `.jsonl` rather than restarting, so a 429 costs one question instead of a whole run.
5. Unit-test against a fake chat client: a recorded file round-trips through `eval/score.py`, a missing key exits non-zero with the variable's name, the cache is hit on a second identical call, and a token-budget breach raises. No network and no key in the tests.

Acceptance criteria

- `eval/run_eval.py --mode predictions` consumes the emitted `.jsonl` unchanged — the two formats are one contract, asserted by a test.
- Call count **and** token count are in every record; a run prints both totals and the implied share of the ~200K-token daily cap.
- With no key the command exits non-zero with a one-line message; with a fake client the whole path is exercised in CI.
- A second run over an unchanged configuration makes zero provider calls, proven by a test.

Verify: `$PY -m pytest eval/tests -q` · `$PY eval/run_predictions.py --gold eval/gold --config smoke --out /tmp/wicketwise-spike/pred-smoke.jsonl || echo 'expected: exits non-zero without a key'` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `test(eval): add the key-gated prediction runner behind the accuracy gates`

---

**EVAL-10 — Run K4's annotator-agreement test before the gold set is frozen**
owner: lead · size: S · depends_on: EVAL-2, EVAL-3, EVAL-4 · wave: 5
files: `eval/gold/agreement/sample-30.json`, `docs/etl/measurements/annotator-agreement.md`

*Why this task exists.* `00-vision.md` §7 says K4's stated test — **two annotators, 30 questions, agreement ≥90%** — "must run *before* the gold set is frozen (Slice 1), or the gate again has no ground truth", and 00 §8 makes it the first item of Slice 1. 04 §T8 makes it launch-blocking and due 22 Dec. Until now **no milestone and no task contained it**, so the one precondition both documents call blocking was the one piece of work nobody had been asked to do. EVAL-6 cannot freeze the set before this task has either run or been explicitly waived.

Steps

1. Draw **30 of the 80** gold questions at random with a recorded seed — stratified 15 P1 / 5 P2-shaped / 10 P3, so the honesty partition (where agreement is hardest and matters most) is not under-sampled. Write them to `eval/gold/agreement/sample-30.json` with the seed and the draw date.
2. Have **two people independently** label each sampled record: is the gold answer *correct*, *wrong*, or *should abstain*? The labels are on the **answer**, not the SQL — two correct statements with different SQL must both label `correct`, or the exercise measures style instead of truth.
3. Compute raw agreement **and Cohen's κ**; record both with the per-partition breakdown. Raw agreement alone flatters a sample where almost everything is `correct` — κ is what shows whether the agreement is better than chance.
4. **If no second annotator exists, the honest output is a recorded waiver, not a fabricated number.** 04 §T8's mitigation names the budget (₹4,000–12,000); whether to spend it is an **owner action**. Write the waiver with its date, who decided, and the substitute (G-1's single-lead re-derivation of two rows per P1 task), and say plainly that the gate then rests on one person's reading.
5. Where the two annotators disagree, fix the gold record *before* EVAL-6 freezes it, and record every change. A disagreement that survives into the frozen set is a gate scoring itself against an answer its own authors could not agree on.

Acceptance criteria

- `docs/etl/measurements/annotator-agreement.md` records the sample seed, the two label sets, raw agreement, Cohen's κ, the per-partition split, and every gold record the exercise changed — **or** the dated waiver, its decider, and the substitute.
- Agreement **≥90%** on the 30, or a named list of the records that disagreed and what was done about each.
- EVAL-6 cites this file by name when it freezes the manifest; the frozen set carries no unresolved disagreement.
- Nothing here invents a second annotator. One person labelling twice is not two annotators and must not be recorded as agreement.

Verify: `$PY -I -c "import json; d=json.load(open('eval/gold/agreement/sample-30.json')); print('sampled:', len(d['records']), 'seed:', d['seed'])"` · `cat docs/etl/measurements/annotator-agreement.md` · `bash -c 'grep -qEi "cohen|kappa|waiver" docs/etl/measurements/annotator-agreement.md && echo agreement-or-waiver-recorded'`
Commit: `test(eval): record the two-annotator agreement test behind the gold-set freeze`

---

**G-1 — Review gate M1**
owner: lead · size: M · depends_on: COV-1, EVAL-1, EVAL-2, EVAL-3, EVAL-4, EVAL-6, EVAL-9, EVAL-10 · wave: 7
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
| Entry | G-1 passed — **encoded**: ETL-1 depends on `G-1`, so every M2 task sits behind the gold-set freeze. That ordering is the point: `schema.sql` is frozen at ETL-3, and freezing the DDL *before* the gold set would let the corpus be authored against a moving schema. `schema.sql` unblocks EVAL-5, PRM-2/3 and every COR-* task — so **EVAL-5 (gold P2) lands inside M2's span**, after ETL-3. M1 and M2 overlap by exactly that one task, by design, and the wave numbers say so. |
| Exit | A full build produces 295,732 deliveries / 1,243 matches / 2,514 innings / 401,738 runs, passes **all five** validation axes (the fifth is 04 §T5's reduced-innings check), and writes a manifest whose per-table checksums reproduce across two runs; CI builds the two-match fixture on every push; the 42 delivery-row venue spellings are curated with per-row evidence (ETL-17). **SPK-1 is conditional** — it is dispatched only if the owner answers "yes" to the `player_meta` licence question, and M2 closes without it otherwise. |
| Gate | G-2 |
| Tasks | 20 (4×S, 16×M) ≈ 18 h 00 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 8 | ETL-1 |
| 9 | ETL-2, ETL-3, ETL-4 |
| 10 | ETL-5, ETL-7, ETL-8 |
| 11 | ETL-6, ETL-17, SPK-1, ETL-9, ETL-10 |
| 12 | ETL-11 |
| 13 | ETL-12 |
| 14 | ETL-13, ETL-14 |
| 15 | CI-3, ETL-15 |
| 16 | ETL-16 |
| 17 | G-2 |


**ETL-1 — ETL package skeleton, CLI and stage orchestration**
owner: lead · size: M · depends_on: G-1 · wave: 8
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
owner: junior · size: S · depends_on: ETL-1 · wave: 9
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
owner: lead · size: M · depends_on: ETL-1 · wave: 9
files: `python_backend/etl/schema.sql`, `python_backend/etl/indexes.sql`, `docs/etl/schema.md`

Steps

1. Write `schema.sql` exactly to DESIGN.md §Schema: `delivery` `WITHOUT ROWID` with `PRIMARY KEY (match_id, innings_no, over_no, ball_in_over)`; `match`, `innings`, `player`, `player_alias`, `franchise`, `team_name`, `venue`, `venue_name`, `batting_hand`, `bowling_style`, `provenance`; the five `agg_*` rollups.
2. Every derived semantic column is `NOT NULL`: `is_legal_ball`, `is_ball_faced`, `runs_conceded_by_bowler`, `is_bowler_wicket`, `is_four`, `is_six`, `is_dot`, `phase`. The point of the whole design is that these cannot be absent.
3. Store **both** ball-numbering schemes (`ball_in_over` counting re-bowls, `legal_ball_in_over` 1..6) — they differ on 35,647 rows (12.1%) and neither reconstructs the other. Do **not** carry the delivery-level venue string: it disagrees with the match's own info file in 845 of 1,243 matches.
4. Declare **only real** foreign keys. The legacy schema's 35 junk self-referential FKs are ~1,900 of 3,933 rendered characters and teach wrong joins; the renderer will faithfully emit whatever is declared here.
5. Keep index DDL in a separate `indexes.sql` — indexes are derived (2.7–4.8 MB each on the fact) and are built in the Docker layer, not committed.
6. `docs/etl/schema.md` documents every column in one table with its denominator role, because the corpus authors (M6) and the table docs (PRM-3) both code against this file.
7. **Reduced-overs innings** (04 §T5, launch-blocking — this is the one schema addition the pre-mortem demands and the plan did not carry): add `innings.balls_bowled INTEGER NOT NULL`, `innings.overs_bowled REAL NOT NULL` and `innings.is_reduced INTEGER NOT NULL` (derived: any innings whose last over is below 19 whose match has a `method`, an early chase completion or an all-out). 34 of 46 D/L innings are bowled at under 20 overs and 158 of 2,514 innings never reach over 16, so without these columns `phase` labels 2,653 deliveries `'powerplay'` that were not one — the exact bug class this schema exists to kill, inside the semantic layer itself. The columns must exist **before ETL-11** builds the rollups, because the rollups aggregate by phase.
8. State the convention verbatim in `docs/etl/schema.md`: *`phase` is absolute over position, not the playing conditions' proportional powerplay.*

Acceptance criteria

- `schema.sql` executes against an empty `:memory:` database with foreign keys on.
- `PRAGMA foreign_key_check` is clean after `indexes.sql` too.
- No column that a metric divides by is nullable.
- This file is frozen at the end of this task: EVAL-5, PRM-3 and every COR-* task cite it, and a later change to it re-authors their work. A change after freeze needs a lead decision, recorded in `docs/etl/schema.md`.

Verify: `$PY -I -c "import sqlite3,pathlib; c=sqlite3.connect(':memory:'); c.execute('PRAGMA foreign_keys=ON'); c.executescript(pathlib.Path('python_backend/etl/schema.sql').read_text()); c.executescript(pathlib.Path('python_backend/etl/indexes.sql').read_text()); print([r[0] for r in c.execute('SELECT name FROM sqlite_master WHERE type=\"table\" ORDER BY 1')])"` · `$PY -I -c "import sqlite3,pathlib; c=sqlite3.connect(':memory:'); c.executescript(pathlib.Path('python_backend/etl/schema.sql').read_text()); print(list(c.execute('PRAGMA foreign_key_check')))"`
Commit: `feat(etl): freeze the star-schema DDL and the derived index definitions`

---

**ETL-4 — Stage readers: one streaming pass over the combined CSV, one pass over the info files**
owner: junior · size: M · depends_on: ETL-1 · wave: 9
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
owner: lead · size: M · depends_on: ETL-3 · wave: 10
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
owner: junior · size: M · depends_on: ETL-5 · wave: 11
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
owner: junior · size: M · depends_on: ETL-3, ETL-4 · wave: 10
files: `python_backend/etl/dimensions.py`, `python_backend/etl/data/venue_map.json`, `python_backend/etl/data/franchise_map.json`, `python_backend/tests/test_etl_dimensions.py`

Steps

1. Venues — **two mappings that DESIGN.md §Schema warns must not be conflated, and this task owns only the first.** The registry venue id is the only stable key: **41 info-file names → 36 ids**, 0 registry-absent, with 5 ids legitimately carrying two canonical names from genuine renames (Feroz Shah Kotla → Arun Jaitley). That is the mechanical mapping the validity gate asserts. The **other 42 delivery-row venue spellings appear nowhere in the info files or the registry** **[M]** and are hand-curated in **ETL-17**, not here — do not invent entries for them. Keep every raw string in `venue_name` with its `source` so both mappings stay auditable.
2. Franchises: there is **no team registry anywhere in the archive**, so this file owns team identity, built from uncopyrightable facts — 19 strings → 11 franchises with explicit rename boundaries (Daredevils → Capitals 2019, Kings XI → Punjab Kings 2021, Bangalore → Bengaluru 2024, Supergiant(s)). Deccan Chargers and Sunrisers Hyderabad stay **distinct**.
3. Both maps are committed JSON with a `source` note per entry (Cricsheet registry, or the hand-curated rename fact). ~60 rename facts hand-curated and reviewable is the stated reason Wikipedia scraping is disproportionate.
4. Fail the run on any raw string absent from the map — a silent fallthrough to a new id is how a venue count drifts.

Acceptance criteria

- All **41 registry/info-file** venue names map to one of exactly 36 ids with zero registry-absent rows; all 19 team strings map to one of exactly 11 franchises. The 42 delivery-row spellings are reported as *unmapped, owned by ETL-17* — counted, never guessed.
- `team_name` rows carry `first_season` and `last_season` so a rename is queryable.
- A fabricated 20th team string makes the stage exit non-zero.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -I python_backend/etl/build_db.py --stage dimensions --extract-dir data/work/cricsheet/extract --report` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `feat(etl): add the venue and franchise dimensions with curated renames`

---

**ETL-17 — Curate the 42 delivery-row venue spellings (`venues.csv`)**
owner: junior · size: M · depends_on: ETL-7 · wave: 11
files: `python_backend/etl/data/venues.csv`, `python_backend/tests/test_etl_venues.py`

*Why this task exists.* DESIGN.md §Schema corrects a claim the earlier plan carried: the registry holds **41 names → 36 ids**, and **42 of the 60 delivery-row venue strings appear nowhere in the info files or the registry** **[M]**. Those 42 are *reviewed* work, not mechanical mapping — DESIGN.md calls them "~42 reviewed rows of work and a line item in the effort estimate, not hygiene; it was previously invisible because the two mappings were stated as one." No task carried that line item until this one.

Steps

1. Extract the exact unmapped set from the data rather than trusting any count in a document: read the distinct `venue` strings from `all_matches.csv`, subtract the 41 names ETL-7 mapped, and write the remainder — expected **42** — into `venues.csv` as `raw_string,venue_id,canonical_name,city,evidence`. If the count is not 42, stop and report it; a drifted count means the snapshot moved.
2. Map each raw string to a **registry venue id that already exists**. These are spellings ("M Chinnaswamy Stadium, Bengaluru" vs "M.Chinnaswamy Stadium"), not new grounds. Creating a new id here would re-introduce exactly the silent venue-count drift ETL-7 fails closed on.
3. `evidence` is mandatory per row and names *why* the mapping is right — the matching info-file name, the `city` field the same match carries (`_info.csv` has `city` for all 1,243 matches **[M-prior]**), or the rename fact with its hyperlink. A row whose evidence is "obvious" is rejected at review.
4. Record what these rows are **for**: they are an **audit input only**. The fact table's `venue` column is dropped (DESIGN.md §Schema), so no answer depends on them — which is why this is a reviewed CSV rather than a gate-blocking map, and why a wrong row here cannot produce a wrong answer, only a wrong audit.
5. Keep it a CSV, not JSON: it is reviewed by a human in a pull request, 42 rows, one per line, and a diff over CSV rows is readable in a way a reformatted JSON object is not. State that reason in the header comment.

Acceptance criteria

- `venues.csv` has exactly one row per unmapped delivery-row spelling (expected 42), each with a non-empty `venue_id` that exists in ETL-7's registry mapping and a non-empty `evidence`.
- A test asserts: every `venue_id` resolves, no row invents an id, no duplicate `raw_string`, and the union of ETL-7's 41 and this file's 42 covers every distinct delivery-row venue string in the fixture.
- The file states in its header that these rows are an audit input and that `fact.venue` is dropped.

Verify: `$PY -m pytest python_backend/tests/test_etl_venues.py -q` · `$PY -I -c "import csv; rows=list(csv.DictReader(open('python_backend/etl/data/venues.csv'))); print('rows:', len(rows)); assert all(r['venue_id'] and r['evidence'] for r in rows), 'missing id or evidence'"` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `feat(etl): curate the 42 delivery-row venue spellings with per-row evidence`

---

**ETL-8 — Player and alias dimensions from the registry and people.csv**
owner: junior · size: M · depends_on: ETL-3, ETL-4 · wave: 10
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
owner: lead · size: M · depends_on: ETL-8 · wave: 11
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

**SPK-1 — Conditional spike: read `player_meta.rda` with `pyreadr` on Python 3.12**
owner: lead · size: M · depends_on: ETL-8 · wave: 11
files: `scripts/spike_player_meta.py`, `docs/etl/spikes/player-meta-rda.md`

*Why this task exists, and why it may never be dispatched.* `02-data-sources.md` §3.2 approves the `cricketdata` CRAN `player_meta` snapshot **conditionally**, blocked on one owner decision (02 §7 item 1; 00 §6.3 A4; `tasks.json` deferred **D-1**). It also records that *"no task in `03`/`tasks.json` covers that spike today, so a 'yes' currently starts with unestimated work"*. This is that task. **It is dispatched only if the owner answers "yes" to the licence question** — on a "no" it is closed unstarted and D-1 stands, and on a "hand-curated CSV instead" it is replaced by an authoring task that is not this one.

Steps

1. **Check the gate first.** If 02 §7 item 1 is unanswered, stop and report *blocked on an owner decision* — do not install anything. The whole point of the gating is that `pyreadr` is not added to the dependency tree on a maybe.
2. Install `pyreadr` **into a throwaway `/tmp/wicketwise-spike/rda/` virtualenv on Python 3.12**, not into `.venv` and not into `python_backend/requirements.txt`. Whether a 3.12 wheel exists at all is **[UNVERIFIED]** in 02 §3.2 — that unknown is the first thing this spike closes, and a build from source on the deploy runtime is itself a finding.
3. Read the bundled `data/player_meta.rda` (471,381 B) and **assert the 11 column names**. 02 §8.2 records that they are *inferred from the package source, never read*: 7 core fields from `fetch_player_meta.R`, `cricsheet_id`/`unique_name` from `update_player_meta.R`, and `birthplace`/`playing_role` from a vignette only. Print what is actually there and mark each column *confirmed* or *absent* — a changed column set invalidates the join plan, not just the reader.
4. Emit **one vendored CSV carrying its provenance** — source URL, package version (0.3.0), licence (GPL-3), snapshot date (2025-03-24), row count (documented 16,101) and the `.rda`'s SHA-256 — so the join never reads a binary R artifact at build time and `pyreadr` disappears with the conversion rather than becoming a dependency.
5. Do **not** join yet, and do not call `core.espnuk.org` or any ESPN host — ever, from any code path (02 §4). The join path is published (`identifier` ↔ `key_cricinfo`, `key_cricinfo_2` as the two-profile fallback) and is copied, not rediscovered, by whatever task follows this one.
6. Write the finding up either way: wheel installs or not, 11 columns confirmed or not, rows read, and the honest coverage consequence — the snapshot is frozen at 2025-03-24 while the matches run to 2026-05-31, so IPL 2025-post-March and every 2026 debutant are **absent**, the join succeeds structurally and returns nothing, and ADR-0012's `'Unknown'` row is what catches it.

Acceptance criteria

- The spike reports a decision-grade answer: `pyreadr` on 3.12 **installs / does not install**, the 11 columns **are / are not** what 02 §8.2 inferred, and the row count read.
- A vendored CSV exists with every provenance field above, **or** the document states why none was produced.
- Nothing outside `scripts/` and `docs/` changes: no `requirements.txt` edit, no `.venv` mutation, no network call to any ESPN host.
- The document closes or re-states 02 §8.2's unknown #2 in one line, so the next reader does not re-run the spike.

Verify: `bash -c 'test -f docs/etl/spikes/player-meta-rda.md && grep -qiE "pyreadr|wheel" docs/etl/spikes/player-meta-rda.md && echo spike-recorded'` · `bash -c 'git diff --name-only -- python_backend/requirements.txt python_backend/requirements-dev.txt | grep . && { echo "LEAKED DEPENDENCY"; exit 1; } || echo no-dependency-added'` · `bash -c 'grep -rn "espnuk\|espncricinfo.com/ci" scripts/spike_player_meta.py && exit 1 || echo no-espn-call'`
Commit: `docs(etl): record the gated player_meta.rda reader spike and its provenance CSV`

---

**ETL-10 — Load stage: executemany into a new file, one transaction, no autoincrement**
owner: lead · size: M · depends_on: ETL-3, ETL-4, ETL-5 · wave: 11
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
owner: lead · size: M · depends_on: ETL-10 · wave: 12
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

**ETL-12 — Validation gate: five axes, fail-closed**
owner: lead · size: M · depends_on: ETL-10, ETL-11, ETL-7, ETL-8, ETL-9, ETL-17 · wave: 13
files: `python_backend/etl/validate.py`, `python_backend/tests/test_etl_validate.py`

Steps

1. **Completeness** — 295,732 deliveries, 1,243 matches, 2,514 innings, 401,738 total runs.
2. **Uniqueness** — every primary key; no orphan ball-level rows; and **no two legacy names mapping to one player**, which is the check that catches silent false attribution.
3. **Validity** — dates are ISO-8601 (the 517-of-577 trap); all 60 raw venue strings map to one of 36 ids; all 19 team strings map to a franchise; every striker, non-striker and bowler appears in that match's squad (measured 0 violations today, so a non-zero count is a real regression).
4. **Consistency** — rollup totals equal fact totals, and the 2008–2016 cross-check against the legacy database (577 matches, 6,727 wicket rows, 7,469 extras rows, deliveries within +8, runs within +53).
5. Fail-closed: a non-zero exit **deletes the candidate file** and leaves the previously published artifact in place. Print one line per axis with the expected and actual value — a gate that only says 'failed' costs an hour of bisecting.
6. Each expected count lives in one constants block with a comment naming where it came from, so a legitimate upstream change is a one-line edit with a provenance note.
7. **Fifth axis** (04 §T5): every innings either has ≥1 row in each phase **or** is flagged `is_reduced`. Expected: 34 flagged D/L innings and 158 innings with no over-16 rows. The four original axes cannot catch this, because every row has a valid `phase` value — which is precisely why a fifth one is needed.

Acceptance criteria

- All five axes pass on the full build, and the fifth fails a fixture whose reduced innings is not flagged.
- Corrupting one row in a copy of the candidate (e.g. nulling a venue mapping) makes the gate exit non-zero, name the axis and delete the candidate.
- The gate never mutates the published artifact.
- Exit codes are distinct per axis so CI can report which one failed.

Verify: `$PY -I python_backend/etl/build_db.py --extract-dir data/work/cricsheet/extract --people data/raw/cricsheet/2026-12-17/people.csv --out /tmp/wicketwise-spike/candidate.db --manifest /tmp/wicketwise-spike/manifest.json --skip-fetch` · `$PY -m pytest python_backend/tests -q` · `cat /tmp/wicketwise-spike/manifest.json`
Commit: `feat(etl): add the fail-closed five-axis validation gate`

---

**ETL-13 — Publish stage: atomic rename, gzip, provenance rows**
owner: junior · size: S · depends_on: ETL-12 · wave: 14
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
owner: junior · size: M · depends_on: ETL-12 · wave: 14
files: `python_backend/tests/fixtures/cricsheet-mini/`, `python_backend/tests/test_etl_end_to_end.py`

Steps

1. Build a fixture from two real matches — one pre-2016 and one post-2020 — by copying their `<id>.csv` and `<id>_info.csv` out of `data/work/cricsheet/extract` and writing a matching mini `all_matches.csv` (header plus those two matches' rows, in the same order the archive uses).
2. Include a `people.csv` subset covering exactly the players in those two matches, and the Cricsheet `README.txt` and `LICENSE.txt` so the fixture carries its own attribution.
3. Write the end-to-end test: run the whole pipeline against the fixture into `tmp_path`, assert the row counts, assert the manifest checksums are stable across two runs, and assert the gate's five axes all report on the fixture's own expected numbers.
4. Keep the fixture under ~200 kB; this runs on every CI push.

Acceptance criteria

- `pytest python_backend/tests/test_etl_end_to_end.py` builds a database from the fixture in under 10 s with no network.
- Two runs produce identical `table_checksums` and different file bytes are tolerated.
- The fixture directory carries Cricsheet's `LICENSE.txt` verbatim.

Verify: `$PY -m pytest python_backend/tests -q` · `du -sh python_backend/tests/fixtures/cricsheet-mini`
Commit: `test(etl): add a two-match fixture and the end-to-end pipeline test`

---

**CI-3 — Wire the ETL gate into CI**
owner: lead · size: S · depends_on: ETL-14, CI-2 · wave: 15
files: `.github/workflows/ci.yml`

Steps

1. Add an `etl` job (python 3.12) running the end-to-end fixture build, asserting the manifest checksums against committed expectations and printing peak RSS.
2. Fail the job if peak RSS exceeds 50 MB (nfr-6) — the number is the contract, so assert it.
3. Do not download the real archive in CI: no network dependency on a volunteer-run site in a gate that runs on every push.

Acceptance criteria

- The `etl` job is green and runs in under two minutes.
- Editing a semantic flag without updating the fixture expectations fails the job.
- No CI job reaches cricsheet.org.

Verify: `$GH run list --limit 3` · `grep -n 'etl' .github/workflows/ci.yml`
Commit: `ci: gate the ETL fixture build, checksums and peak RSS`

---

**ETL-15 — ETL runbook and refresh procedure**
owner: junior · size: S · depends_on: ETL-13 · wave: 15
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
owner: lead · size: M · depends_on: ETL-12, ETL-13, ETL-15 · wave: 16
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
owner: lead · size: M · depends_on: ETL-2, ETL-4, ETL-6, ETL-7, ETL-8, ETL-13, ETL-14, ETL-15, ETL-16, CI-3, ETL-17 · wave: 17
files: none owned — review only

Steps

1. Read `semantics.py` line by line against DESIGN.md §Vocabulary. This is the highest-leverage review in the project: one wrong flag reaches every answer, which is the accepted cost of centralising semantics.
2. Independently re-derive economy, strike rate, bowling average and dot-ball percentage for three bowlers from the rebuilt database and compare against a hand calculation from the raw CSV rows — not against the corpus, which is the thing being replaced.
3. Check that no expected count is hard-coded in two places and that the gate reads `expected_counts.json`.
4. Check the fixture archive carries Cricsheet's licence text.

Acceptance criteria

- The five-axis gate passes on a full build.
- Three bowlers re-derived by hand agree.
- CI's `etl` job is green.
- No semantic rule appears in both Python and SQL.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `$GH run list --limit 3`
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
| 18 | DB-1 |
| 19 | DB-2, DB-6 |
| 20 | DB-3 |
| 21 | DB-4, DB-5, EVAL-7 |
| 22 | G-3 |


**DB-1 — Commit the artifact with its licence and provenance**
owner: lead · size: S · depends_on: ETL-16, DOC-3, G-2 · wave: 18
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
owner: lead · size: M · depends_on: DB-1 · wave: 19
files: `python_backend/Dockerfile`, `.dockerignore`

Steps

1. Convert the single-stage image to two stages. The builder decompresses the gz with **stdlib `gzip`** (no `apt-get`, no new layer) and applies `indexes.sql`; the final stage copies only the resulting `.db`. One stage would carry the 8.91 MB gz *and* the 39.53 MB database *and* the indexes in the same layer.
2. Prune `python_backend/etl` and `python_backend/tests/fixtures` from the image in `.dockerignore` — the web process never imports the ETL (ETL-1) and the image should not be able to.
3. Keep every property the current Dockerfile documents: root-owned tree, non-root `appuser`, `PYTHONDONTWRITEBYTECODE`, `${PORT}` expansion, `--workers 1`, `--proxy-headers`, no HEALTHCHECK.
4. Keep the build context at the repository root (`render.yaml` sets `dockerContext: .`).

Acceptance criteria

- The image contains `/app/python_backend/data/wicketwise.db` with its indexes and **no** `.gz` and no `etl/` directory. *Asserted on the CI runner;* locally the same properties are asserted against the Dockerfile text and a real gunzip-plus-index run in `/tmp/wicketwise-spike/`.
- `docker image ls` shows the final image no more than ~45 MB larger than the pre-change one — **CI-only**, recorded as deferred if the image job has not run.
- Index creation takes under 2 s and is printed. The timing is measurable here: apply `indexes.sql` to a decompressed copy in `/tmp/wicketwise-spike/` with the project venv.
- The container starts and `GET /health` answers with `GOOGLE_API_KEY` unset — **CI-only**. Locally, prove the same property without Docker: `GOOGLE_API_KEY= $PY -c 'import python_backend.main'` must not raise, since nothing may touch the network at import.

Verify: `bash -c 'mkdir -p /tmp/wicketwise-spike && $PY -I -c "import gzip,shutil; shutil.copyfileobj(gzip.open(\"python_backend/data/wicketwise.db.gz\",\"rb\"), open(\"/tmp/wicketwise-spike/db-check.db\",\"wb\"))" && sqlite3 /tmp/wicketwise-spike/db-check.db < python_backend/etl/indexes.sql && echo gunzip-and-index-ok'` · `bash -c 'grep -qn "^FROM .* AS builder" python_backend/Dockerfile && grep -qn "gzip" python_backend/Dockerfile && echo builder-stage-present'` · `bash -c 'grep -q "python_backend/etl" .dockerignore && grep -q "tests/fixtures" .dockerignore && echo etl-pruned-from-context'` · `bash -c 'GOOGLE_API_KEY= $PY -c "import python_backend.main" && echo imports-without-key'`
Commit: `build(backend): decompress and index the artifact in a builder stage`

---

**DB-3 — Runtime cut-over: expected tables, version checks, refuse-to-serve**
owner: lead · size: M · depends_on: DB-2, COV-1 · wave: 20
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
owner: junior · size: S · depends_on: DB-3 · wave: 21
files: `render.yaml`, `.env.example`, `docs/etl/rollback.md`

Steps

1. Point `WICKETWISE_DB_PATH` at `python_backend/data/wicketwise.db` and document it in `.env.example` beside the existing variables.
2. Keep `render.yaml`'s `buildFilter` covering `python_backend/**` (the artifact is inside it, so a data refresh correctly triggers a rebuild) and add nothing else. Record 04 §T10's objection in `docs/etl/rollback.md` rather than silently accepting it: that filter means **every ETL commit redeploys production**, and the trade (a data refresh must redeploy) is the reason it stays.
3. **Lower `MAX_CONCURRENT_PIPELINES` from 2 to 1, or gate on tokens instead of requests.** This is a capacity fix, not tuning: at nfr-4b's budget one question plus a repair is roughly a whole ~8K-token minute, so a second concurrent pipeline cannot be served and `=2` only converts a queue into a 429 (DESIGN.md §3, consequence 3). If a token-aware gate is preferred over a hard `=1`, say so in `docs/etl/rollback.md` and leave the task to 06 — do not ship both.
4. **Do not add `GROQ_API_KEY` here.** `render.yaml`'s provider env block belongs to **06**'s LLM-4, which owns this same file; adding the key in both tasks guarantees a conflict. This task adds `WICKETWISE_DB_PATH` and the concurrency value and nothing provider-shaped.
5. Write the rollback: the new database is a **new file**, so rollback is one environment variable plus a redeploy — no schema migration, because nothing is migrated in place and no user writes either file. State that the corpus carries a `schema_version` a rolled-back binary refuses, so an old build cannot be fed new-schema examples.

Acceptance criteria

- `.env.example` documents the variable with its default.
- The rollback procedure is three steps or fewer and names the exact variable value.
- `render.yaml` still sets no `PORT`, and **every secret it declares is `sync: false`** — stated as a property, not a count, because LLM-4 adds `GROQ_API_KEY` to the same list and a criterion that says "the three secrets" is falsified the moment it lands (HANDOFF §3.3 lists four).
- `MAX_CONCURRENT_PIPELINES` is 1, or the token-aware alternative is named with its owner.

Verify: `grep -n WICKETWISE_DB_PATH .env.example render.yaml` · `cat docs/etl/rollback.md` · `bash -c 'grep -c "sync: false" render.yaml; grep -n "MAX_CONCURRENT_PIPELINES" -A1 render.yaml'`
Commit: `build(backend): point the deployment at the new artifact and document rollback`

---

**DB-5 — Legacy parity harness as a regression detector**
owner: junior · size: M · depends_on: DB-3 · wave: 21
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
owner: junior · size: S · depends_on: DB-1 · wave: 19
files: `src/components/attribution.tsx`

Steps

1. Add a small server component rendering the §4.3 notice verbatim: 'Contains information from Cricsheet which is made available under the ODC Attribution License', with both links.
2. **This task owns the `<footer>` the notice lives in** — the element and its markup ship inside `attribution.tsx`, so mounting it is one import plus one `<Attribution />` line and nothing else. That is deliberate: the less the mount is, the less there is to conflict over.
3. **Coordination, and the id matters:** `src/app/dashboard/layout.tsx` is owned by `docs/planning/05-frontend-ux-and-navigation.md` **FE-NAV-2**, which rewrites that file wholesale as the server shell. (Earlier drafts of this plan named `FE-UX-9`; `05` defines FE-UX-1…FE-UX-6 and FE-NAV-1…FE-NAV-16, and no FE-UX-9 exists.) So either sequence this after FE-NAV-2 and add the one line, or hand the line to FE-NAV-2's owner and let the rewrite carry it. Never edit that file in parallel with FE-NAV-2 — a wholesale rewrite will not merge with a one-line insert.
4. Static text only — no client component, no state, no new dependency.

Acceptance criteria

- The notice renders on every dashboard route with working links, inside a `<footer>` this task owns.
- `npm run typecheck`, `lint`, `format:check` and `build` all pass.
- No file owned by an FE-UX or FE-NAV task is modified by this task; the mount is recorded as *done by FE-NAV-2* or *pending FE-NAV-2*, never as silently applied.
- `grep -rLF 'Contains information from' src/components/attribution.tsx` prints nothing (02 §9's canonical-sentence check, on the carrier this task owns).

Verify: `npm run typecheck && npm run lint && npm run format:check && npm run build` · `grep -rn 'opendatacommons.org' src | head -3` · `bash -c 'grep -LF "Contains information from" src/components/attribution.tsx | grep . && exit 1 || echo attribution-string-present'`
Commit: `feat(frontend): show the Cricsheet ODC-By attribution notice`

---

**EVAL-7 — Fill P2 gold rows and run the post-swap regression report**
owner: lead · size: S · depends_on: DB-3, EVAL-5, EVAL-6 · wave: 21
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
owner: lead · size: S · depends_on: DB-4, DB-5, DB-6, EVAL-7 · wave: 22
files: none owned — review only

Steps

1. Review the junior tasks, then run the gate: **P1 must not regress** against `baseline-legacy.json` except for explained deltas.
2. Deploy to Render and confirm `/health` reports both versions and that the instance serves after a cold start.
3. Confirm the legacy database is still tracked and the rollback works end to end — actually perform it once, then roll forward.
4. **Run the full attribution grep, which only becomes runnable here** (02 §9, 04 §T7): every carrier now exists — README.md (DOC-4), `data/raw/*/README.md`, the artifact-side licence text and provenance row (DB-1), and the UI notice (DB-6). This is the first point in the plan where the four-carrier check can pass, so it is the gate's job, not an earlier task's. `data/NOTICE.md` is deliberately **not** in the list (D-8: no task owns it).
5. Read GATE-A as what it is: a **data-parity** comparison of one gold-SQL run against another, with no model in the loop (ADR-0011). It cannot certify accuracy, and the first accuracy number is G-4's, from EVAL-9's predictions. Record any delta's cause in those terms.

Acceptance criteria

- GATE-A passes, and the report says explicitly that it is a parity result rather than an accuracy result.
- The deployed instance answers `/health` with the new versions.
- A rollback was executed and reverted, not just documented.
- `grep -rLF 'Contains information from' README.md data/raw/*/README.md src/components/attribution.tsx python_backend/data/PROVENANCE.json` prints nothing, and the notice row is present inside the database.

Verify: `$PY eval/run_eval.py --mode gold --db python_backend/data/wicketwise.db --gold eval/gold --out /tmp/wicketwise-spike/gate-a.json` · `curl -fsS "$RENDER_URL/health"` · `bash -c 'out=$(grep -rLF "Contains information from" README.md data/raw/*/README.md src/components/attribution.tsx python_backend/data/PROVENANCE.json); [ -z "$out" ] && echo all-carriers-attributed || { echo "MISSING: $out"; exit 1; }'`
Commit: `chore: close milestone M3 (artifact and cut-over)`

---

### M4 — Prompt assembly

*Why this milestone exists.* The whole 14-table schema renders at 981 tok against 983 tok for today's five-table selection, so stuffing is cheaper than choosing — and the glossary is where a denominator stops being folklore.

| | |
|---|---|
| Entry | G-3 passed and GATE-A green for everything that touches the serving path — **encoded**: PRM-1 and PRM-6 depend on `G-3`, and PRM-7 then PRM-5 follow PRM-1. **Stated exception:** PRM-2 (glossary), PRM-3 (table docs) and PRM-4 (coverage notes) author data files plus their tests and are wired in only by PRM-7/PRM-5, so they start as soon as ETL-3/ETL-9 land. Every COR-* task reads them, which is why they are deliberately early — and why **PRM-7 trims at assembly time rather than editing those files**. |
| Exit | The assembled `sql_generation` prompt measures **≤6,000 tokens** with a CI-enforced ceiling — the whole schema at ≤1,200 tok plus a stuffed block trimmed to ~1,700 tok, both asserted in CI — so one question plus a ~2,000-token repair fits inside Groq's ~8K-token minute (nfr-4b); and answers say what is not held. |
| Gate | G-4 |
| Tasks | 8 (3×S, 5×M) ≈ 6 h 30 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 10 | PRM-2, PRM-3 |
| 12 | PRM-4 |
| 23 | PRM-1, PRM-6 |
| 24 | PRM-7 |
| 25 | PRM-5 |
| 26 | G-4 |


**PRM-1 — Whole-schema rendering with a token budget assertion**
owner: lead · size: M · depends_on: DB-3, CI-3, G-3 · wave: 23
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

Verify: `$PY -m pytest python_backend/tests -q` · `$GH run list --limit 3` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `refactor(backend): render the whole schema and assert its token budget`

---

**PRM-2 — Metric glossary (~30 entries) with formula, SQL fragment and qualification floor**
owner: junior · size: M · depends_on: ETL-3 · wave: 10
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
owner: junior · size: M · depends_on: ETL-3 · wave: 10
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
owner: junior · size: S · depends_on: COV-1, ETL-9 · wave: 12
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

**PRM-7 — Trim the stuffed context to ~1,700 tok and gate it in CI**
owner: lead · size: M · depends_on: PRM-1, PRM-2, PRM-3, PRM-4 · wave: 24
files: `python_backend/prompt_context.py`, `python_backend/tests/test_prompt_context.py`, `.github/workflows/ci.yml`

*Why this task exists.* PRM-2, PRM-3 and PRM-4 author ~2,400 + ~1,540 + ~1,400 = **~5,340 tok** of glossary, table docs and coverage notes. DESIGN.md §3 (the token budget section, written after the 2026-12-18 provider decision) says that keeping `sql_generation` plus one repair inside Groq's ~8,000-token minute caps generation at ~6,000, and that schema (981) + k=4 pairs (3,088) + system/entity/question (~250) is already ~4,320 — leaving **~1,700 tok for all three**. It calls the trim "a real retreat from *stuff everything*" and makes the exact trim "an implementation task gated by the CI token assertion". This is that task; without it PRM-5 cannot meet its ceiling and the design's own arithmetic does not close.

Steps

1. Add `python_backend/prompt_context.py`: one function that assembles the stuffed block from the three data files and returns it **with its token count and per-source breakdown**. Nothing else may assemble that block — PRM-5 consumes this and the eval harness reports it, so there is exactly one place the budget can be violated.
2. Trim by the rule DESIGN.md gives, not by taste: **glossary → the metrics the corpus actually uses** (read the intents from `corpus/v2/`, keep those entries whole with their denominators — a glossary entry with its formula cut is worse than one omitted), **table docs → the fact table and the rollups** (the dimensions are legible from the rendered schema), **coverage notes → the window plus the handedness caveat** (the two that change an answer; the rest live in the docs).
3. Keep the full files on disk and trim at assembly time. The glossary is also read by G-4's audit and by every COR-* author, who need the entries the prompt drops — trimming the *file* would break the authoring loop to save prompt tokens.
4. Assert **≤1,700 tok** in a test and add the same assertion as a CI step beside PRM-1's schema budget, printing the breakdown on failure so the next author sees which source grew. Count tokens the same way PRM-1 does and say so; a budget enforced with two different tokenizers is not enforced.
5. Record what was dropped, in the test's docstring and in the commit body: which glossary entries, which tables, which notes. This is a *retreat* and the next person must be able to see its cost — if accuracy drops at GATE-B, the first hypothesis is this trim, and an undocumented trim cannot be tested as a hypothesis.
6. State the alternative that was **not** taken: retrieving the glossary instead of stuffing it would spend an `embed_query` round trip against a ~20/day quota to save tokens already in hand (DESIGN.md §3) — which is why trimming, not retrieving, is the answer.

Acceptance criteria

- The assembled stuffed block measures **≤1,700 tok** for a representative question; the test records the number and the three-way breakdown; the assertion runs in CI.
- Every kept glossary entry is intact — formula, SQL fragment and qualification floor — with no entry half-trimmed.
- The three source files are unmodified; the trim is in the assembler.
- The commit body lists exactly what was dropped and names GATE-B as the place its cost shows up.

Verify: `$PY -m pytest python_backend/tests/test_prompt_context.py -q` · `$PY -m pytest python_backend/tests -q` · `bash -c 'grep -n "prompt_context\|1700\|1,700" .github/workflows/ci.yml | head -3'` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend`
Commit: `refactor(backend): trim the stuffed context to the provider's token budget`

---

**PRM-5 — Assemble the sql_generation prompt and assert its budget**
owner: lead · size: M · depends_on: PRM-1, PRM-2, PRM-3, PRM-4, PRM-7 · wave: 25
files: `python_backend/agents/text_to_sql.py`, `python_backend/tests/test_prompts.py`

Steps

1. Compose: system role + whole schema (981) + **the trimmed stuffed block from PRM-7 (~1,700 tok, not the ~5,340 the three source files hold)** + k=4 pairs (3,088) + the resolved entity hint + the question ≈ **5,800–6,000 tokens**. Against 4,336 today, against ~9,700 for the untrimmed form, and against 81,000 if the pair corpus were stuffed whole — which is why retrieval stays and why the trim is not optional.
2. Everything stuffed goes in the **system** role; the user's question stays a user-role template parameter (LLM-8). The existing brace-robustness tests must keep passing.
3. Add a budget test asserting the assembled prompt is **≤6,000 tokens** for a representative question, and print the component breakdown on failure so the next author knows which part grew. **The ceiling is the provider's, not the content's:** Groq's `openai/gpt-oss-120b` allows ~8,000 tokens/minute, and one question must leave room for a ~2,000-token repair attempt inside the same window (nfr-4b, DESIGN.md §3). A 10,000-token prompt does not merely cost more — it cannot be served at all inside one minute's allowance.
4. Do not add an LLM call **and do not add a token** without deleting one (nfr-4 / nfr-4b). At ~6,000 + 2,000 + ~1,100 prose + ~550 completion ≈ 9,700 tok per question, Groq's ~200K/day is **~20 questions/day** — so prompt size is now the capacity knob, and `RAG_K` and `PROMPT_MAX_ROWS` are capacity settings rather than quality settings.

Acceptance criteria

- The assembled prompt measures **≤6,000 tokens** for the representative question, the test records the number and the per-component breakdown, and the same assertion runs in CI (added by PRM-7, which owns the CI step).
- `{`, `}`, `{{` and `{Virat Kohli}` still construct without raising (existing tests).
- No user text enters the system role.
- The per-question LLM call count is unchanged at this point in the sequence, and the per-question **token** count is recorded beside it.

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `$PY -I -c "import sys; sys.path.insert(0,'.'); print('budget test is the gate; see tests/test_prompts.py')"`
Commit: `feat(backend): stuff schema, glossary, table docs and coverage into the SQL prompt`

---

**PRM-6 — Answer formatting states what is not held**
owner: junior · size: S · depends_on: PRM-4, G-3 · wave: 23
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
owner: lead · size: S · depends_on: PRM-5, PRM-6, EVAL-9 · wave: 26
files: none owned — review only

Steps

1. Review PRM-2, PRM-3, PRM-4 and PRM-6 against the vocabulary section — a wrong denominator in the glossary is as damaging as a wrong flag in the schema, because the model copies it.
2. Produce the two ablation runs **with `eval/run_predictions.py` (EVAL-9)** — glossary on and glossary off — into `eval/results/ablation-glossary.jsonl`, then score that file. **This is the project's first model-in-the-loop number**: everything before it came from `--mode gold`, which executes gold SQL with no model (§5.2). It therefore needs a chat key; if none exists yet, this step is deferred with the gate explicitly left open rather than passed on gold-SQL numbers.
3. Record both numbers. If the trimmed glossary does not move accuracy, that is a finding worth ~1,700 tokens per question — and the first thing to re-examine is **PRM-7's trim list**, which names exactly what was dropped.
4. Confirm **all three** token assertions are in CI and each fails when breached: the schema at ≤1,200 tok (PRM-1), the stuffed block at ≤1,700 tok (PRM-7) and the assembled prompt at ≤6,000 tok (PRM-5).

Acceptance criteria

- Both ablation numbers are recorded in `eval/results/`, each with its per-question token and call counts, **or** the gate records that it is open pending a key.
- The three token assertions are enforced in CI, each proven to fail when breached.
- No glossary denominator contradicts `semantics.py` — including the entries PRM-7 dropped, which are still audited here even though they no longer reach the prompt.

Verify: `$PY eval/run_eval.py --mode predictions --predictions eval/results/ablation-glossary.jsonl --gold eval/gold --out eval/results/ablation-glossary.json` · `$PY -m pytest python_backend/tests -q`
Commit: `chore: close milestone M4 (prompt assembly)`

---

### M5 — Retrieval

*Why this milestone exists.* The index holds exactly one document type — a question paired with the SQL that answers it. Everything else is stuffed or resolved lexically.

| | |
|---|---|
| Entry | G-4 passed for everything that enters the pipeline — **encoded**: RET-2 and RET-4 depend on `G-4`. **Stated exception:** RET-1 (resolver) and RET-3 (FTS5 lexical leg) add modules nothing imports until RET-4 fuses them, so they start after DB-3. **Ordering constraint:** RET-4's metadata pre-filter must take over intent classification before RET-6 deletes table selection, which is currently the only classifier. |
| Exit | Hybrid retrieval returns k=4 distinct documents; the FTS5 fixture test is load-bearing; the authorizer allowlist is unchanged; the per-question budget is a measured 2 chat + 1 embed. |
| Gate | G-5 |
| Tasks | 8 (4×S, 4×M) ≈ 6 h 00 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 21 | RET-1, RET-3 |
| 27 | RET-2, RET-4 |
| 28 | RET-5, RET-6, EVAL-8 |
| 29 | G-5 |


**RET-1 — Lexical entity resolver**
owner: lead · size: M · depends_on: DB-3 · wave: 21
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
owner: junior · size: S · depends_on: RET-1, G-4 · wave: 27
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
owner: lead · size: M · depends_on: DB-3 · wave: 21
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
owner: lead · size: M · depends_on: RET-1, RET-3, G-4 · wave: 27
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
owner: junior · size: S · depends_on: RET-4, DB-2 · wave: 28
files: `python_backend/Dockerfile`

Steps

1. Call the existing `index_store.build_index_cache()` entry point in the builder stage so the first request after a cold start does not rebuild the index on 0.1 CPU.
2. The cache is written under `INDEX_CACHE_DIR` (`/tmp/wicketwise-index` on Render, which is tmpfs and therefore counts against RAM) — copy the pre-warmed dump into the image and let the runtime load it rather than rebuild it.
3. **Pick one credential path explicitly and write down which** (DESIGN.md §Operations names two, and the reason this task exists is that Render's `sync: false` runtime secrets *are not supplied to the build*): (a) **bake the dump in CI** — a workflow step with the embedding key as a CI secret runs `python -m python_backend.index_store` and publishes the dump as an artifact the Docker layer copies in, keeping the key out of the image and the build off the network; or (b) **commit the dump**, keyed by the existing fingerprint `sha256(embedding class ‖ model ‖ dims ‖ every doc id/text/metadata)`, so a stale dump is detected rather than silently served, at ~15 MB per corpus. A build step that assumes a key is present is the one option that is *not* available.
4. **This overlaps 06's LLM-7**, which ships the same prebuilt dump for the same reason from the other direction (`index_store.py`, `Dockerfile`, `render.yaml`). Do not implement it twice: if LLM-7 has landed, this task verifies the property and adds nothing; if it has not, this task is the Dockerfile half and LLM-7 keeps `index_store.py`. Whoever goes second says so in the commit body.
5. Without a key at build time the step is a **no-op with exactly one printed warning**, never a build failure, and the warning records that the cold-start cost is then paid at runtime — which, against a ~20/day embedding quota, is the defect 06 §3 describes, not a slow start.
6. **Sequence after DB-2**, which owns this file.

Acceptance criteria

- A built image contains the index dump, or prints exactly one warning saying why not — **asserted on the CI runner**; locally the Dockerfile text is asserted instead and the image check is recorded as skipped.
- Container start does not embed anything when the dump is present. Provable here without Docker: point `INDEX_CACHE_DIR` at a pre-warmed directory, boot the app with a fake embeddings client, and assert it is never called.
- The chosen credential path is named in the Dockerfile comment *and* in the commit body — (a) CI-baked or (b) committed dump.
- The image size increase is ~15 MB and is recorded, or marked deferred to the first CI image build.

Verify: `bash -c 'grep -n "index_store\|INDEX_CACHE_DIR" python_backend/Dockerfile'` · `$PY -m pytest python_backend/tests -q` · `bash -c 'INDEX_CACHE_DIR=/tmp/wicketwise-spike/index $PY -m pytest python_backend/tests -q -k "index or cache" && echo prewarm-path-covered'`
Commit: `build(backend): pre-warm the retrieval index at image build`

---

**RET-6 — Delete the table-selection stage**
owner: lead · size: S · depends_on: RET-4 · wave: 28
files: `python_backend/agents/dataset_selection.py`, `python_backend/data/table_selection_examples.json`, `python_backend/agents/planner.py`, `python_backend/main.py`, `python_backend/tests/test_pipeline.py`

Steps

1. Delete `agents/dataset_selection.py` and `data/table_selection_examples.json` — **56 documents with `sql: null`, half the index**, which exist only to feed this stage.
2. Remove `DatasetSelectionAgent` from `planner.py`, from the lifespan construction in `main.py` and from every test that builds it.
3. This deletes **one chat call and one embed call per question**, taking the per-question budget from 3–5 chat + 2 embed to 2 chat + 1 embed. **Re-justify it on the arithmetic that actually applies now:** since the provider decision of 2026-12-18 the binding chat limit is *tokens* (~8K/min, ~200K/day on Groq) and the binding retrieval limit is *embedding requests* (~20/day on the new Gemini project), so "it saves a call" is no longer the argument. The argument is (i) the embed call it deletes is one of ~20 in a day, (ii) keeping the stage would leave `sql_generation` at ~8,660 tok — still over the ~8K/min window even after the stuffed-context trim — and (iii) the stage silently omitted tables the question needed, which was always the decisive objection (ADR-0006, DESIGN.md §3). Record all three in the commit body; a reviewer who reads only "one fewer call" is reading a void justification.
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
owner: junior · size: M · depends_on: RET-4, EVAL-7 · wave: 28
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
owner: lead · size: S · depends_on: RET-2, RET-5, RET-6, EVAL-8 · wave: 29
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
| 30 | COR-1 |
| 31 | COR-2 |
| 32 | COR-3 |
| 33 | COR-BAT-2, COR-BAT-3, COR-BAT-4, COR-BAT-5, COR-BOW-1, COR-BOW-2, COR-BOW-3, COR-BOW-4, COR-BOW-5, COR-PHA-1, COR-PHA-2, COR-PHA-3, COR-PHA-4, COR-MAT-1, COR-MAT-2, COR-MAT-3, COR-RES-1, COR-RES-2, COR-RES-3, COR-EDG-1, COR-EDG-2, COR-TOP-1, COR-TOP-2 |
| 34 | COR-4 |
| 35 | G-6 |


**COR-1 — Corpus v2 format, shard loader and the execute-every-example gate**
owner: lead · size: M · depends_on: ETL-3, DB-3, G-4, G-5 · wave: 30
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

Verify: `$PY -m pytest python_backend/tests -q` · `$PY -m ruff check python_backend && $PY -m ruff format --check python_backend` · `$GH run list --limit 3`
Commit: `feat(backend): add the v2 corpus format, shard loader and execute-every-example gate`

---

**COR-2 — Seed the corpus by mechanically translating the 35 distinct legacy bodies**
owner: lead · size: M · depends_on: COR-1 · wave: 31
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
owner: junior · size: M · depends_on: COR-1, COR-2 · wave: 32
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
owner: lead · size: S · depends_on: COR-3, COR-BAT-2, COR-BAT-3, COR-BAT-4, COR-BAT-5, COR-BOW-1, COR-BOW-2, COR-BOW-3, COR-BOW-4, COR-BOW-5, COR-PHA-1, COR-PHA-2, COR-PHA-3, COR-PHA-4, COR-MAT-1, COR-MAT-2, COR-MAT-3, COR-RES-1, COR-RES-2, COR-RES-3, COR-EDG-1, COR-EDG-2, COR-TOP-1, COR-TOP-2 · wave: 34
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
owner: lead · size: M · depends_on: COR-4 · wave: 35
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

Verify: `$PY -m pytest python_backend/tests -q` · `$GH run list --limit 3` · `$PY -I -c "import json,glob; n=sum(len(json.load(open(f))['examples']) for f in glob.glob('python_backend/data/corpus/v2/*.json')); print('pairs:', n)"`
Commit: `chore: close milestone M6 (corpus v2)`

---

#### The 23 authoring instances

Every one of these is **owner: junior · size: M · depends_on: COR-3 · wave: 33**, owns exactly the one shard file named, and follows the COR-* authoring template in §7 verbatim for its steps, acceptance criteria and verify commands. Five pairs each, 115 pairs in total, on top of COR-3's five and the translated seed. The shard files are disjoint, so all 23 can run concurrently.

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

**Commit message for each, with the shard basename in the subject** — `feat(backend): add five
<bucket> pairs to corpus v2 (<shard>)`, e.g. `feat(backend): add five bowling pairs to corpus v2
(bowling-03)`. The seven bucket-level subjects earlier drafts used repeated up to five times in a row,
which made M6's history unreadable; `tasks.json` now carries **23 distinct subjects**, one per shard,
and the shard column in the table above is the authority for which basename belongs to which id.

---

### M7 — The eval gate

*Why this milestone exists.* nfr-1 is the project's definition of done, and a confidently wrong number is *the* defining failure.

| | |
|---|---|
| Entry | G-6 passed **and a chat key exists.** GATE-B is the first and only task that runs the product end to end against a real provider, through EVAL-9's prediction runner. Without `GROQ_API_KEY` in the repository secret the gate cannot run at all — that is an owner action (06 §6), not a task, and it is the single hardest precondition in this plan. |
| Exit | ≥85% result-row exact match at ≥70% coverage, with the confidently-wrong count published as *the observed count plus its exact 95% upper bound* (04 §T3 option (a) — at n=80 a flawless run certifies only ≤4.5%, so "≤2%" is not a claim this sample size supports); P1 no regression; P2 ≥85%; P3 abstention scored correct — or a written finding that the thesis is wrong. |
| Gate | GATE-B |
| Tasks | 1 (0×S, 1×M) ≈ 1 h 00 min of agent work |

Parallel lanes (tasks in the same wave own disjoint files and may run concurrently):

| wave | tasks |
|---:|---|
| 36 | GATE-B |


**GATE-B — The eval gate: ≥85% at ≥70% coverage, confidently-wrong count with its 95% upper bound**
owner: lead · size: M · depends_on: G-6, EVAL-8, EVAL-9 · wave: 36
files: `eval/results/gate-b.json`, `docs/etl/eval-report.md`

Steps

1. Run the full 80-question gold set end to end against the deployed configuration **through `eval/run_predictions.py` (EVAL-9)** — this is the first and only task in the plan that puts a model in the loop — then score the emitted `.jsonl` with `eval/run_eval.py --mode predictions` and report the three partitions separately. Everything before this point was `--mode gold`, which measures the data and the harness, not the product.
2. The gate (nfr-1): **≥85% result-row exact match at ≥70% coverage**, with the confidently-wrong count reported as the observed count **and its exact 95% upper bound** — never as a bare "≤2%" (04 §T3: n=183 would be needed for a flawless run to certify 2%, n=277 to survive one error). P1 must not regress against `baseline-legacy.json` — which is a **data-parity** reference produced with no model in the loop, so a P1 delta is read as parity drift plus model error together, and the report must say which it thinks it is. P2 must reach ≥85% against its 0%-by-construction baseline; P3 must score an explicit 'not held' as correct.
3. Record the ablations beside the headline number: with and without the glossary, hybrid vs dense-only, k ∈ {2,4,6}, and the per-question call count **and token count** for each. Order them by information — glossary on/off and hybrid vs dense-only first, `k` last — and lean on EVAL-9's cache: the full matrix is ~2,304 chat calls (04 §T11) and ~11 M tokens against a ~200K/day cap, i.e. **weeks** of quota if nothing is cached. Running the matrix once and pinning the configuration is the plan; a second full matrix needs a reason.
4. Apply the stop trigger honestly (PROD-10): a plateau below 75% after six focused weeks stops further investment, and the finding is that semantics in the schema did not move accuracy — in which case DESIGN.md says the effort belongs in the corpus alone.
5. Write the report with the before number, the after number and what changed between them. The 43% figure in the git history is not a before number.

Acceptance criteria

- All three partitions scored and recorded with the database and gold-set hashes.
- A pass or fail is stated plainly against each threshold, and every rate carries its 95% interval.
- The ablation table is complete.
- If the gate fails, the report names which partition failed and the cheapest next test — not a plan to retry the same thing.

Verify: `$PY eval/run_eval.py --mode predictions --predictions eval/results/gate-b.jsonl --gold eval/gold --out eval/results/gate-b.json` · `shasum -c eval/gold/MANIFEST.sha256` · `cat docs/etl/eval-report.md`
Commit: `docs(eval): record the accuracy gate result and the ablation table`

---

## 9. Effort roll-up

| milestone | tasks | S | M | lead min | junior min | total |
|---|---:|---:|---:|---:|---:|---:|
| M0 Enforcement: CI, ADR audit, licence | 7 | 4 | 3 | 90 | 210 | 5 h 00 |
| M1 Honest baseline: derived coverage, frozen gold set | 10 | 2 | 8 | 270 | 270 | 9 h 00 |
| M2 ETL and the typed schema | 20 | 4 | 16 | 630 | 450 | 18 h 00 |
| M3 Artifact and cut-over | 8 | 5 | 3 | 210 | 120 | 5 h 30 |
| M4 Prompt assembly | 8 | 3 | 5 | 210 | 180 | 6 h 30 |
| M5 Retrieval | 8 | 4 | 4 | 240 | 120 | 6 h 00 |
| M6 Corpus v2 | 28 | 1 | 27 | 210 | 1440 | 27 h 30 |
| M7 The eval gate | 1 | 0 | 1 | 60 | 0 | 1 h 00 |
| **total** | **90** | **23** | **67** | **1920** | **2790** | **78 h 30** |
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
| D-6 | **Measure Groq's real TPM and the real tokens per question** (this replaces the old "read Gemini's RPM" item, which the 2026-12-18 provider decision closed: Gemini is embeddings + fallback at ~20 requests/day and is no longer the chat budget) | A key. 06's **LLM-6** is the task, on the first deploy. | Both Groq numbers — ~8K tokens/min and ~200K tokens/day — are vendor-doc figures, never measured. If the measured TPM is materially above ~8,000, PRM-7's trim can be relaxed and PRM-5's ceiling raised; if it is below, the stuffed block shrinks again and `RAG_K` drops. Either way the task that moves is PRM-7, not RET-6: deleting table selection is justified by silent omission and by the embedding quota, neither of which a TPM measurement touches. |
| D-7 | **NFR-8's `/health` ping on page load** | Owned by neither plan: `05` owns `src/` and its FE-UX-5 ships staged cold-start copy without prefetching `/health`; this roadmap touches `src/` only in DB-6. | nfr/NFR-8 and DESIGN.md §Operations both require the frontend to ping `/health` on page load so the ~1-minute Render wake overlaps page render. It is a few lines inside `05`'s shell work; this document can only record that nobody owns it. Raise it with `05`'s owner before M3's deploy — that is when the cold start first becomes user-visible. |
| D-8 | A repository-root `data/NOTICE.md` attribution carrier | Owner preference. 02 §9's grep lists `data/NOTICE.md` among the carriers, but no task creates it. | The ODC-By obligation is already met by `README.md` (DOC-4), `data/raw/cricsheet/README.md`, the artifact-side licence text (DB-1) and the UI notice (DB-6). A root `NOTICE.md` is a convenience, not a requirement — decide whether 02 §9's grep should keep listing a file no task owns. |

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
| Groq's measured TPM is materially above ~8,000 | **LLM-6** (06 §5, first deploy) | The stuffed-context trim (PRM-7) can be relaxed and PRM-5's ≤6,000 ceiling raised toward the untrimmed ~9,700. RET-6 does **not** become optional — it rests on silent table omission and on the ~20/day embedding quota, not on the token budget. |
| Measured tokens per question are materially above ~9,700 | **EVAL-9**, then **LLM-6** | Capacity drops below ~20 questions/day. `RAG_K` and `PROMPT_MAX_ROWS` are the levers, in that order, and the demo gets a stated questions/day ceiling rather than a surprise 429. |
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

`docs/planning/tasks.json` carries the same 90 tasks with every field, plus the milestones, gates, CI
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

Invariants a consumer may rely on, each asserted mechanically over `tasks.json` (19 checks, all
passing at the time of writing): task ids are unique · every `depends_on` names an existing task · the
dependency graph is acyclic · every task's `wave` equals its longest dependency path · `size` is `S` or
`M` and nothing else, with no `S` over 30 minutes and no `M` over 60 · no two tasks in the same `wave`
name the same file in `files_owned` · **every one of the eleven multi-task files is transitively
ordered** · every task carries steps, acceptance criteria, verify commands and a distinct
Conventional-Commits subject · every id in this document appears in `tasks.json` and the reverse · each
task's header line here agrees with `tasks.json` on its wave and its `depends_on` · the milestone
`task_ids` partition the task list exactly · no verify command invokes a bare `gh` or `docker`.

**Two ids in this document are deliberately not tasks:** `GATE-A` is an accuracy criterion inside G-3
and `D-1…D-8` are deferred items. Both live in `tasks.json`'s `gates` and `deferred` arrays instead.
