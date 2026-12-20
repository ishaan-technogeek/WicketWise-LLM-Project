# HANDOFF — where this work stands and how to pick it up

Last updated: 2026-12-20 · Branch: `refactor/coding-practices` (pushed to `origin`; `main` untouched) · No PR opened yet (owner said "not yet").

## 1. Goals and their status (three original, three added later)

| Goal (owner's request) | Status |
|---|---|
| Improve frontend + backend coding practices (lead + junior team, skills from the web) | **Done and verified** — 8 work packages, 2 independent adversarial reviews, all review issues fixed. Three leftovers: CI workflow, README rewrite, LICENSE (§4 INT-1..3). |
| Deploy + host for free | **Ready, not deployed.** The Render backend config is in the repo (`render.yaml`); the Vercel side is dashboard configuration only (root directory, env vars) plus Node 24 from `engines`/`.nvmrc` and `maxDuration` in `src/app/dashboard/layout.tsx` — there is no `vercel.json`. Blocked on owner accounts + keys (§3). |
| Product-manager analysis of the business | **Done** — [docs/product-analysis.md](product-analysis.md). |
| (Added later) Latest 2008–2026 data + a real RAG pipeline | **Planned, awaiting owner approval** — recommended design: Cricsheet → model-first star schema ([DESIGN.md](design/data-and-rag/DESIGN.md), ADR-0001…0012), 90 tasks (~78 h of agent work) in [03-roadmap-and-tasks.md](planning/03-roadmap-and-tasks.md) / [tasks.json](planning/tasks.json). Reviewed by four scoped critics on 2026-12-20; every issue fixed. Nothing implemented. |
| (Added later) Light/dark + text-box issues, better navigation | **Audited and planned** — [docs/planning/05-frontend-ux-and-navigation.md](planning/05-frontend-ux-and-navigation.md) (22 tasks), recorded as [ADR-0014](adr/0014-route-based-frontend-navigation.md) (route segments) and [ADR-0015](adr/0015-split-input-token-from-border-token.md) (`--input` vs `--border`, WCAG 1.4.11). Awaiting owner approval. Nothing implemented. |
| (Added later) Free LLM key replacement | **Decided: Groq + new Gemini key** — [docs/planning/06-llm-provider.md](planning/06-llm-provider.md) (7 tasks), recorded as [ADR-0013](adr/0013-llm-provider-groq-primary-gemini-embeddings.md). Nothing implemented. |

## 2. Docs map

| Doc | What it is |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Frontend + backend design patterns, and why files were deleted |
| [planning/refactor/README.md](planning/refactor/README.md) | The lead engineer's refactor plan: target stack, architecture decisions, 8 work packages with status + commits, deferred items, risks ([plan.json](planning/refactor/plan.json) is the machine-readable original) |
| [planning/refactor/audit-findings.md](planning/refactor/audit-findings.md) | 125 verified audit findings → which work package addressed each ([JSON with full evidence](planning/refactor/audit-findings.json)) |
| [planning/05-frontend-ux-and-navigation.md](planning/05-frontend-ux-and-navigation.md) | Light/dark audit (measured), navigation design decision, FE-UX-1..6 / FE-NAV-1..16 tasks. Recorded as [ADR-0014](adr/0014-route-based-frontend-navigation.md) (route segments) and [ADR-0015](adr/0015-split-input-token-from-border-token.md) (the `--input` / `--border` split, WCAG 1.4.11) |
| [design/navigation/](design/navigation/) | The current-state map and the two candidate navigation designs behind `05` |
| [planning/06-llm-provider.md](planning/06-llm-provider.md) | Groq + Gemini decision ([ADR-0013](adr/0013-llm-provider-groq-primary-gemini-embeddings.md)), free-tier budget, design sketch, LLM-1..7 tasks, owner actions |
| [research/](research/) | LLM stack + LangChain migration (`llm-stack-2026-12.md`), free hosting (`free-hosting-2026-12.md`), free LLM providers (`free-llm-providers-2026-12.md`) |
| [product-analysis.md](product-analysis.md) | PM analysis: verdict, market, competition, strategy, risks, 30/60/90 |
| [design/data-and-rag/DESIGN.md](design/data-and-rag/DESIGN.md) | Data + RAG system design: answers "per-match vs combined CSV", "how the DB is built", "what the RAG documents are", "why facts stay in SQL"; alternatives in [candidates/](design/data-and-rag/candidates/); diagram `architecture.html`; `design.json` + `design.history/` are the system-design skill's resumable checkpoints (do not hand-edit). **`design.json` and `architecture.html` are stale against DESIGN.md** — they still carry the superseded entity counts (964 players / 11 franchises / 60→36 venues instead of 812 / 15 / 41→36 + 42 curated) and the 14-table figure where DESIGN.md §Schema now specifies 17. DESIGN.md is authoritative until a `system-design` skill run regenerates the other two; **do not hand-patch them** |
| [planning/00-vision.md](planning/00-vision.md) · [01-requirements-and-capacity.md](planning/01-requirements-and-capacity.md) · [02-data-sources.md](planning/02-data-sources.md) · [03-roadmap-and-tasks.md](planning/03-roadmap-and-tasks.md) · [04-pre-mortem.md](planning/04-pre-mortem.md) | Where we're heading, requirements + capacity numbers, data-source policy (no crawling), 90 tasks (M0–M7), risks |
| [KNOWLEDGE.md](KNOWLEDGE.md) · [adr/](adr/) | The engineer's knowledge doc: every decision (**111**), why, alternatives, trade-offs; ADR files for the **15** major ones. Where it and the frozen register disagree, KNOWLEDGE Part 4 is right |
| [research/](research/) (data/RAG) | `data-sources-2026-12.md`, `data-profile-2026-12.md` (measured), `retrieval-2026-12.md` (measured), `decision-register-2026-12.md` (95 decisions) |

## 3. Waiting on the owner (agents cannot do these)

1. **Delete the two leaked Gemini keys** in Google AI Studio — Google does not auto-revoke them.
2. New Google Cloud project → Gemini key restricted to *Generative Language API*; Groq account → API key.
3. Render account → "New Blueprint" from this repo (uses `render.yaml`); set secrets `GOOGLE_API_KEY`, `GROQ_API_KEY` (after LLM-1), `API_SHARED_SECRET`, and `ALLOWED_ORIGINS` (only if the browser calls the backend directly — normally not needed).
4. Vercel account → import repo (root directory = repo root, Node 24 from `engines`/`.nvmrc`); env `BACKEND_URL` = Render URL, `BACKEND_SHARED_SECRET` = same value as Render's `API_SHARED_SECRET` (`openssl rand -hex 32`).
5. Approve (or edit) the navigation plan (`05`), the LLM tasks (`06`) and, when it lands, the data/RAG plan.
6. Choose a LICENSE (MIT suggested) — needed for INT-3. Note the Cricsheet data is **already committed** (`data/raw/cricsheet/2026-12-17/`), so ODC-By attribution is owed **now**, not "if adopted": it is carried by `LICENSE.txt` in that folder plus the notice in [data/raw/cricsheet/README.md](../data/raw/cricsheet/README.md) (`02` §5.1, §5.6). The code licence is the part still missing.

7. **Evaluation owner + second annotator** (blocks EVAL-10 → EVAL-6, see `04` T8): name one person who owns the gold set, and budget roughly ₹4,000–12,000 for a second annotator so annotator agreement can be measured before the gold set is frozen.
8. **`cricketdata` `player_meta` licensing** (gates SPK-1): the batting-hand / bowling-style table is ESPNcricinfo-derived; decide whether to use it given any commercial intent (`02` §3).
9. **Root `data/NOTICE.md`?** (deferred D-8): ODC-By is already satisfied by `data/raw/cricsheet/README.md` + `LICENSE.txt` and the planned README/UI notices; decide whether you also want a repository-root notice (and then drop or keep it in `02` §9's grep).

## 4. Next up (ordered backlog)

| Id | Task | Owner | Notes |
|---|---|---|---|
| INT-1 | GitHub Actions CI: backend `ruff check`, `ruff format --check`, `pytest` on **Python 3.12**; frontend `npm ci`, `typecheck`, `lint`, `format:check`, `build` on Node from `.nvmrc`; no secrets needed (tests mock the LLM); add a secret scanner (e.g. gitleaks) | junior, lead reviews | From refactor WP8 (not done) |
| INT-2 | README rewrite: what it is, architecture link, local setup (venv + npm), env vars, run/test commands, deploy steps, data attribution, simulated-auth disclaimer, Vercel Hobby non-commercial note | junior | From WP8; old README claims (`pip install sqlite3`, 22/51 accuracy table) must go |
| INT-3 | LICENSE + data attribution | junior | Needs owner's licence choice |
| LLM-1..7 | Groq provider + Gemini fallback/embeddings, prebuilt index dump | lead/junior | `06` §5 |
| FE-UX-1..6 | Quick fixes: input border tokens (→ 3.60:1 / 3.47:1), theme toggle on `/`, helper text, emoji headings, reduced motion | junior | `05` Phase 0 |
| FE-NAV-1..16 | Route-based navigation | lead/junior | `05` Phases 1–3 |
| M0–M7: `COR-*`, `ETL-*`, `EVAL-*`, `RET-*`, `DB-*`, `PRM-*`, `DOC-*`, `CI-*`, `COV-*`, `MEAS-*`, `G-*`/`GATE-*` | Cricsheet 2008–2026 data + retrieval upgrade — 90 tasks across eight milestones. **There is no `DATA-*` prefix**; grep the ones above | per `planning/03-roadmap-and-tasks.md` | After owner approves the design |
| D-1..4 | Deploy: Render blueprint → Vercel import → env wiring → smoke test (`/health`, one question per endpoint) → open PR. (These `D-*` are *this file's* deploy ids — `tasks.json` uses `D-1..6` for deferred items and `03` uses `D-*` for open decisions) | owner + lead | Needs §3 |

## 5. How to resume locally (environment quirks on this machine)

- **Python:** only 3.14 is installed; Docker/colima is not running. Use the project venv: `python3 -m venv .venv && .venv/bin/pip install -r python_backend/requirements-dev.txt`. Deploy target is **3.12** (Dockerfile); keep code 3.12-compatible.
  - Checks: `.venv/bin/ruff check python_backend && .venv/bin/ruff format --check python_backend && .venv/bin/python -m pytest python_backend/tests` (546 tests, ~4 s, no network, no key).
  - Run: `GOOGLE_API_KEY=… .venv/bin/uvicorn python_backend.main:app --port 8000` from the repo root.
- **Environment:** `cp .env.example .env` and fill `GOOGLE_API_KEY` — the backend will not boot without it. The same file holds `API_SHARED_SECRET` (backend) and the frontend's server-side `BACKEND_URL` (`http://127.0.0.1:8000`) / `BACKEND_SHARED_SECRET`; neither frontend value ever reaches the browser. Frontend dev server: `npm run dev` on **port 9002**.
- **npm:** `~/.npmrc` points at a corporate JFrog mirror (needs a valid `npm login`); `registry.npmjs.org` is DNS-blocked on this network. Do not edit `~/.npmrc` or add a project `.npmrc`. Checks: `npm ci && npm run typecheck && npm run lint && npm run format:check && npm run build`.
- **Node:** 24 LTS (`.nvmrc`, `engines: "24.x"`); Next pinned to **15.5.29**, React 18.
- **Git identity:** repo-local `user.name ishaan-technogeek` + a credential helper using `GH_CONFIG_DIR=~/.config/gh-personal`. The global gh/`GITHUB_TOKEN` is a work account — never switch it. For gh on this repo: `env -u GITHUB_TOKEN -u GH_TOKEN GH_CONFIG_DIR=$HOME/.config/gh-personal gh …`.
- **Local scratch (gitignored):** `.team/` (agent working files), `.claude/launch.json` (dev-server preview config, port 9002).
- **Raw Cricsheet data is committed** at `data/raw/cricsheet/2026-12-17/` (`ipl_csv2.zip` + `people.csv` + `LICENSE.txt` + `SHA256SUMS`; provenance and attribution in [data/raw/cricsheet/README.md](../data/raw/cricsheet/README.md)). Snapshot: archive last-modified 2026-11-03, 1,243 matches, last match 2026-05-31; licence ODC-By 1.0 — attribution required. Verify and extract into the gitignored work dir before running any data task:
  `(cd data/raw/cricsheet/2026-12-17 && shasum -a 256 -c SHA256SUMS) && mkdir -p data/work/cricsheet && unzip -oq data/raw/cricsheet/2026-12-17/ipl_csv2.zip -d data/work/cricsheet/extract`
  Not yet integrated into the app's database (still the legacy 2008–2016 `python_backend/wicketwise.db`).

## 6. Working agreements (from the owner)

- **Plan before execution:** research → design with alternatives and trade-offs → planning docs → owner review → small tasks for small subagents. No jumping into implementation.
- **Commit in small, logical, coherent chunks** (each commit should build); push only when the owner asks.
- Lead engineer owns security/cross-cutting work and reviews every junior task before it is committed.
- Keep a knowledge record of decisions and trade-offs (`KNOWLEDGE.md` + `adr/`, being written).

## 7. Known gaps and risks

- No end-to-end run with a real LLM yet (no valid key) — first deploy is the real integration test (LLM-6, D-4).
- Model ids are research-derived and env-overridable; confirm in AI Studio / Groq console.
- Free-tier capacity is the binding constraint, and it is **tokens**, not requests: Gemini ≈ 20 requests/day/model/project; Groq's `gpt-oss-120b` ≈ ~8K tokens/**minute** *and* ~200K tokens/**day**, which at ~5–13K tokens per question is **well under one question per minute** and **~15–40 questions/day** — not the ~1,000 requests/day headline (`06` §2, [ADR-0013](adr/0013-llm-provider-groq-primary-gemini-embeddings.md)). Every one of those numbers is from vendor docs, not measured; LLM-6 measures them.
- The few-shot index is re-embedded on **every cold start** (`INDEX_CACHE_DIR` is `/tmp`, i.e. tmpfs on Render, and the instance sleeps after 15 min) — boot itself stays thin, so it is the **first analysis request after a wake** that pays for it — and an embeddings 429 makes `build_planners()` fail, which 500s every analysis endpoint. `06` LLM-7 (ship a prebuilt index dump) is the fix. Separately, the hot path spends **one `embed_query` per cold question** on the same ~20/day Gemini budget, which is why retrieval must degrade to lexical-only rather than fail (`06` §2, DESIGN.md `nfr-4c`).
- Render free sleeps after 15 min (~1 min cold start); the frontend timeout is sized for it.
- The old keys remain in `main`'s git history; rotation (owner action 1) is the real fix.
