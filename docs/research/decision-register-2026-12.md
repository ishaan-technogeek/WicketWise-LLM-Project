# WicketWise — Decision Register

> ## ⚠ Frozen snapshot — this is **not** the live decision index
>
> This file is a **snapshot taken 2026-12-17** and is not maintained in place. It carries no forward
> references to the ADRs written after that date, and several of its statuses and premises have since
> moved. For anything current, read:
>
> - [`../KNOWLEDGE.md`](../KNOWLEDGE.md) **Part 4** — the live decision index (all 111 decisions, with
>   amendments marked), and Part 5/6 for the reasoning in depth;
> - [`../adr/README.md`](../adr/README.md) — the ADR index and its **Amendments to register decisions**
>   table, which records what each ADR changed about an id below.
>
> Where this file and `KNOWLEDGE.md` Part 4 disagree, **Part 4 is right.** Known movements since the
> freeze, as examples rather than an exhaustive list: `LLM-7`'s premise is reversed (tokens, not
> requests, bind — ADR-0013), `LLM-1`/`LLM-2` now describe a *fallback* and a new Cloud project
> (ADR-0013), `FE-11` is superseded in proposal (ADR-0014), and `DATA-1`'s sizing premise is superseded
> (ADR-0009).
>
> Two **factual corrections** have been applied to this snapshot rather than left to rot, because they
> were wrong about the past rather than out of date about the present: the eight
> `implemented-uncommitted` statuses now name the commit that landed them (the code was committed on
> 2026-12-18, one day after the freeze), and `PROD-12`'s count of its own list is fixed. Nothing else
> has been rewritten, and no entry has been re-argued.

Every engineering and product decision taken on this project up to **17 Dec 2026**, harvested from
`docs/planning/refactor/plan.json` (target_stack, architecture_decisions, work_packages, deferred, risks),
`docs/research/llm-stack-2026-12.md`, `docs/research/free-hosting-2026-12.md`, `docs/product-analysis.md`,
the commit log of branch `refactor/coding-practices` (`git log main..HEAD`), and the decisions taken
live in the current session.

**This file is a record, not a plan.** It exists so the data/RAG re-platforming work can see which
constraints are load-bearing before it proposes anything.

Status vocabulary:

| Status | Meaning |
|---|---|
| `implemented` | Code for it is on branch `refactor/coding-practices` (committed) |
| `implemented-uncommitted` | Code was in the working tree, not yet committed. **No entry carries this status any more** — all eight landed on 2026-12-18 in `c03ab83` (frontend) and `b442e92` (tests), and each now names its commit |
| `accepted` | Decided and binding, code not written yet |
| `proposed` | Chosen direction, still needs confirmation/evidence |
| `deferred` | Explicitly out of scope for now, with a named trigger to revisit |
| `superseded` | Was decided, then replaced by a later decision (kept for the reasoning) |

Finding ids in the `why` column (`sec-1`, `be-13`, `llm-6`, `fe-10`, …) refer to `docs/planning/refactor/audit-findings.json`.

---

## 1. Hosting & deployment (HOST)

### HOST-1 — Backend runs on Render Free
- **Area:** hosting
- **Context:** The backend needs a free, card-free host that can run a Docker image with a 12 MB SQLite file and a LangChain + google-genai working set estimated at 300–700 MB.
- **Decision:** Deploy the FastAPI backend to **Render Free** (512 MB, 0.1 CPU, sleeps after 15 min idle, ~1 min cold wake), via `render.yaml` + `python_backend/Dockerfile`.
- **Why:** User choice this session: no credit card is to be put on file. `research-hosting.md` shows Render Free is one of only two card-free picks (the other, Koyeb, is 0.1 vCPU / 512 MB with a single free instance and EU/US-only regions). Render supports Docker builds on all tiers and a declarative blueprint, so deploys are reproducible from the repo.
- **Alternatives considered:** Google Cloud Run 1 GiB (the original plan pick — best fit technically, **rejected because the free tier still requires a billing account with a card**); Fly.io Free ($5 allowance, also card-gated); Northflank Sandbox (card required "to prevent abuse"); Azure Container Apps (card); Hugging Face Docker Spaces (see HOST-3); PythonAnywhere (see HOST-4); Koyeb (too small, region-limited); Railway (30-day trial, not durable); Oracle Always Free (own the OS/TLS/patching).
- **Trade-offs / costs:** 512 MB sits *at or under* the estimated working set, so **OOM is a live risk** — dropping chromadb (RAG-1) is what makes 512 MB plausible at all. 0.1 CPU makes embedding and SQL work slow. A ~1 minute cold wake is a bad first impression for a demo. 750 instance-hours/workspace and 5 GB bandwidth per month.
- **Status:** `accepted` (render.yaml + Dockerfile `implemented` in f8cb258; no deploy yet)
- **How to revisit:** If Render OOMs on a real request (watch for 502s right after the model/embedding build), the ladder is Fly.io 512 MB → Cloud Run 1 GiB, both of which need a card. Before paying, the cheaper levers are lowering `EMBEDDING_DIMENSIONS` below 768 and shrinking the cached index.

### HOST-2 — Google Cloud Run as primary backend host
- **Area:** hosting
- **Context:** The only genuinely free tier offering 1 GiB + Docker + scale-to-zero (180,000 vCPU-s + 360,000 GiB-s/month), region `asia-south1`, concurrency 10, min-instances 0.
- **Decision (original):** Deploy to Cloud Run 1 GiB / 1 vCPU.
- **Why it was chosen:** It is the only free option that clears the 300–700 MB estimate with headroom; `gcloud run deploy --source` is fully non-interactive; secrets via Secret Manager.
- **Why it was dropped:** Cloud Run's free tier requires a billing account with a card on file. The user declined.
- **Status:** `superseded` by HOST-1
- **How to revisit:** If a card is ever added, this is the first move — it removes the OOM risk, the 0.1 CPU penalty and most of the cold-wake penalty in one step.

### HOST-3 — Hugging Face Spaces disqualified as a backend host
- **Area:** hosting
- **Context:** HF Spaces was an obvious candidate (2 vCPU / 16 GB CPU Basic, 48 h sleep, Docker SDK).
- **Decision:** **Disqualified.** Not usable as a free backend host.
- **Why:** HF's own `hub-docs` state that creating a Space that runs on compute (Gradio or Docker) now requires a paid PRO/Team plan; only static Spaces are free, plus up to 2 ZeroGPU Gradio Spaces. A FastAPI backend needs the Docker SDK.
- **Alternatives considered:** Buying PRO (rejected — the whole constraint is "free").
- **Trade-offs / costs:** Loses the single most generous CPU/RAM free box and the ideal 48 h-sleep demo behaviour.
- **Status:** `accepted`
- **How to revisit:** Confirm PRO pricing in a browser (`huggingface.co/pricing` returns 403 to automated clients). If HF reverses the policy, it beats Render on every axis except cold-wake-on-visit latency.

### HOST-4 — PythonAnywhere disqualified
- **Area:** hosting
- **Decision:** **Disqualified.**
- **Why:** Free-tier outbound networking is whitelist-only, which blocks `generativelanguage.googleapis.com` — i.e. every Gemini call. ASGI support is explicitly beta with undecided long-term pricing. 100 CPU-seconds/day.
- **Status:** `accepted`
- **How to revisit:** Only if they whitelist the Gemini endpoint and leave ASGI GA — neither is likely.

### HOST-5 — Frontend runs on Vercel Hobby
- **Area:** hosting
- **Context:** Next.js 15 App Router with `'use server'` actions that make multi-second LLM round trips.
- **Decision:** **Vercel Hobby**, Git integration from the personal GitHub account.
- **Why:** Native Server Actions on the Node runtime, **300 s max function duration** (comfortably covers an LLM round trip), 100 GB transfer, 1 M invocations, no sleep, **no card required**. Hobby teams cannot connect Git-*organization* repos — the repo is already under a personal account (`ishaan-technogeek`), so this works.
- **Alternatives considered:** Netlify Free (works, but 15 credits per production deploy against a hard 300-credit cap ≈ 20 prod deploys/month — punishes iteration); Cloudflare Workers + OpenNext (128 MB isolate, 10 ms CPU per invocation — SSR will throw "Exceeded CPU limit").
- **Trade-offs / costs:** **Vercel ToS §4 restricts Hobby to personal/non-commercial use.** Fine for a portfolio demo, contractually wrong the moment WicketWise is monetised or used by an employer. 4 CPU-hours of active CPU per month.
- **Status:** `accepted`
- **How to revisit:** Any monetisation (see PROD-5) requires moving to Pro or to Netlify. Record the ToS constraint in the README so nobody discovers it after a launch.

### HOST-6 — Python 3.12 in Docker for build, deploy and all verification
- **Area:** hosting / tooling
- **Context:** Every pinned package requires `>=3.11`; the local machine has only Python 3.14, which is untested across this stack.
- **Decision:** `python:3.12-slim` for both image stages, and **every backend verify command runs inside a container** (`docker run --rm -v "$PWD":/w -w /w python:3.12-slim …`).
- **Why:** 3.12/3.13 are fully in-band for all six runtime pins; 3.14 would *probably* work (langchain-classic lists a 3.14 classifier) but nothing in the stack is tested on it. Running verification in the container also means local Python version drift can never produce a false pass.
- **Alternatives considered:** Local 3.14 with fingers crossed; installing 3.12 via pyenv locally (more machine state, still not the deploy environment).
- **Trade-offs / costs:** Docker Desktop must be running — this was a **verified blocker** at plan time (`docker info` failed). Every verify loop pays image pull + `pip install`.
- **Status:** `implemented` (Dockerfile in f8cb258)
- **How to revisit:** Bump to 3.13 once the pins have 3.13 CI coverage; revisit 3.14 no earlier than mid-2027.

### HOST-7 — Node 24.x LTS, pinned in `.nvmrc` and `engines`
- **Area:** hosting / tooling
- **Context:** Vercel resolves a loose `">=20"` engines range to Node 26; the local toolchain and CI must agree with the deploy runtime.
- **Decision:** Pin **Node 24.x** (`.nvmrc` = `24`, `package.json` `engines.node = "24.x"`).
- **Why:** Node 25 is already EOL (odd-numbered, non-LTS). Node 26 is newer but a larger regression surface for Next 15 than the project can test with no eval net. 24.x is the current LTS and is what Vercel will use when `engines` names it explicitly.
- **Alternatives considered:** `">=20"` (lets Vercel silently pick 26 — the thing we are avoiding); Node 22 (older LTS, no reason).
- **Trade-offs / costs:** Must be bumped by hand when 24.x leaves maintenance.
- **Status:** `implemented` (`c03ab83`, 2026-12-18 — committed the day after this snapshot froze)
- **How to revisit:** When Node 26 reaches LTS and Next's release notes list it as tested.

### HOST-8 — Containerised single uvicorn worker, non-root, `$PORT`-driven
- **Area:** hosting
- **Decision:** `CMD exec uvicorn python_backend.main:app --host 0.0.0.0 --port ${PORT} --workers 1`, running as an unprivileged user, built from the **repo root** as context.
- **Why:** `${PORT}` is injected by Cloud Run, Render and Fly alike, so one Dockerfile serves every candidate host. One worker because each worker carries its own LangChain + index working set — a second worker doubles RAM on a 512 MB box for no throughput (concurrency comes from the threadpool, BE-5). Repo-root context is required because the app is imported as `python_backend.*` (BE-1).
- **Alternatives considered:** Gunicorn + multiple uvicorn workers (RAM); hardcoded port 8000 (breaks on PaaS).
- **Trade-offs / costs:** Repo-root build context means `.dockerignore` must do more work to keep the image small.
- **Status:** `implemented` (f8cb258)
- **How to revisit:** Raise `--workers` only after moving to ≥1 GiB.

### HOST-9 — `/health` endpoint + cold-start warming, no keep-alive cron
- **Area:** hosting / API
- **Decision:** Ship `GET /health` (returns DB status, fails closed with 503 if expected tables are missing) and have the frontend hit it on page load so the first *real* question doesn't pay the cold start.
- **Why:** Render sleeps after 15 min and takes ~1 minute to wake; the wake must not be charged to a user question. A cron keep-alive was explicitly rejected: it burns the 750 instance-hours and defeats scale-to-zero.
- **Alternatives considered:** Cron ping (rejected, above); accepting the cold wake silently (bad demo).
- **Trade-offs / costs:** A health probe that touches the DB adds a tiny per-request cost and one more public endpoint.
- **Status:** `implemented` (f8cb258)
- **How to revisit:** If Render's sleep window changes, or if the host moves to something always-on.

---

## 2. LLM & models (LLM)

### LLM-1 — Chat/SQL model is `gemini-3.5-flash`, deliberately not a newer one
- **Area:** llm
- **Context:** The app hardcoded `gemini-1.5-flash` in ~6 backend files plus `src/ai/ai-instance.ts:12`. That model was retired 2025-09-24 — **every LLM call 404s today.**
- **Decision:** `gemini-3.5-flash`.
- **Why:** `langchain_google_genai` keeps an allowlist `_FIXED_SAMPLING_AND_NO_PREFILL_MODELS` (`chat_models.py:1689-1707`) of models whose `temperature`/`top_p`/`top_k` it **silently strips with a warning** — `3.5-flash-lite`, `3.6/3.7/3.8-flash` and the whole `gemini-4-*` family are all on it. Deterministic SQL generation needs `temperature=0` honoured (LLM-4), so plain `gemini-3.5-flash` is the newest model that still accepts it. Lifecycle: released 2026-05-19, retires ≥2027-05-19.
- **Alternatives considered:** `gemini-4-hydrogen` (the cookbook's free-tier default — but sampling is fixed); `gemini-3.8-flash` (same problem); `gemini-3.5-flash-lite` (cheapest, same problem); `gemini-2.0-flash` (retired 2026-06-01, not a valid migration target).
- **Trade-offs / costs:** Not the newest or cheapest model. Needs a re-check of the allowlist at every bump.
- **Status:** `implemented` (68500e5)
- **How to revisit:** **Before merge**, confirm the exact Developer-API id in AI Studio — `aistudio.google.com` returns 403 to automated fetchers, so this id is research-derived, not verified. Do not "upgrade" it without re-reading the fixed-sampling allowlist.

### LLM-2 — Embeddings are `models/gemini-embedding-001` at 768 dimensions
- **Area:** llm / rag
- **Context:** The code used `models/text-embedding-004`.
- **Decision:** `models/gemini-embedding-001` with `output_dimensionality=768`.
- **Why:** Google's own recommendation and the cookbook's id; `text-embedding-004` still resolves but retires 2027-04-01. 768 dims keep the cached index JSON ≈1 MB for 66 documents, which matters because the cache lives in `/tmp` (tmpfs, charged against container RAM).
- **Alternatives considered:** 3072 dims (4× the index size for a 66-document brute-force scan — pointless); `gemini-embedding-2` (newer, multimodal, less proven).
- **Trade-offs / costs:** Dimension reduction costs some retrieval fidelity; unmeasured here because there is no eval (QA-3).
- **Status:** `implemented` (68500e5)
- **How to revisit:** First memory lever if Render is tight is lowering dimensions further; first *quality* lever if retrieval looks bad is raising them.

### LLM-3 — Model ids and sampling are configuration, not constants
- **Area:** llm / config
- **Context:** Model ids were string literals scattered across seven files, which is exactly why a year-dead model id survived in production.
- **Decision:** `GEMINI_CHAT_MODEL`, `GEMINI_EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS`, `LLM_TIMEOUT_S`, `LLM_MAX_RETRIES` are typed `Settings` fields with research-derived defaults (`gemini-3.5-flash`, `models/gemini-embedding-001`, 768).
- **Why:** Session decision. Model retirement is a *recurring* event on a ~12-month cadence; the fix has to be an env-var change on the host, not a code change across seven files. Also satisfies the product doc's "abstract the model provider" liability item.
- **Alternatives considered:** A single module-level constant (better than literals, still a code change + redeploy).
- **Trade-offs / costs:** A wrong env value now fails at request time rather than at import; mitigated because `/health` and the first smoke query are the gate.
- **Status:** `implemented` (88b8aeb + 68500e5)
- **How to revisit:** Add a startup assertion that the configured chat model is **not** on the fixed-sampling allowlist, so a careless bump cannot silently discard `temperature=0`.

### LLM-4 — `temperature=0` for SQL generation (was 0.7)
- **Area:** llm
- **Decision:** All deterministic calls (dataset selection, text-to-SQL, SQL repair) use `temperature=0.0`; only prose formatting may use a higher value.
- **Why:** SQL generation is not a creative task; sampling variance turns one question into different queries on different days and makes any eval unreproducible.
- **Alternatives considered:** Keeping 0.7 (status quo); 0.2 as a hedge.
- **Trade-offs / costs:** Changes answers in unmeasured ways relative to the undocumented baseline (QA-5).
- **Status:** `implemented` (68500e5)

### LLM-5 — One LLM owner: the Python backend. Delete the Genkit layer outright
- **Area:** llm / frontend
- **Context:** `src/ai/flows/` and the FastAPI backend were two parallel LLM stacks answering the same questions. Worse: the backend's `ResultFormattingAgent` already returns finished Gemini-written prose, and `generate-summary.ts` / `head_to_head_analyzer.ts` fed that prose into a **second** Gemini call as if it were raw statistics — a paraphrase of a paraphrase that can fabricate numbers. `query_answering.ts` and `what_if_scenarios.ts` wrapped a single `fetch` in `defineTool`/`defineFlow` with no model involvement at all.
- **Decision:** Delete `src/ai/` entirely; replace all four flows with plain `'use server'` async functions.
- **Why:** Removes a whole LLM hop, a second API key on the frontend, and `genkit` + `@genkit-ai/googleai` (a package that **no longer exists under that name** — it is now `@genkit-ai/google-genai`) + `@genkit-ai/next` + `genkit-cli` + `tsx` + `firebase` + `@tanstack-query-firebase/react`. The backend owns the database, so it owns the LLM. Fixes fe-3 (non-async export in a `'use server'` file — an SWC build error that `ignoreBuildErrors` cannot suppress), dx-1/fe-8 (`src/ai/dev.ts` phantom imports), llm-14 (missing `promptDir`) and fe-23 (always-true disclaimer tools) for free.
- **Alternatives considered:** Upgrading Genkit (`genkit@^1.45.0` + the renamed plugin) and keeping both stacks; keeping Genkit and deleting the Python backend (rejected — the backend owns the DB).
- **Trade-offs / costs:** **A one-way door for frontend AI.** Any future client-side model call needs a plugin re-added. This should be read as a product decision, not a silent cleanup.
- **Status:** `implemented` (`c03ab83`, 2026-12-18 — `src/ai/` deleted and the Genkit deps pruned in that commit)

### LLM-6 — Explicit timeout and retry budget on every Gemini client
- **Area:** llm / reliability
- **Decision:** Every `ChatGoogleGenerativeAI` is constructed with `timeout=LLM_TIMEOUT_S` and `max_retries=LLM_MAX_RETRIES`, settings-injected.
- **Why:** `/query` makes ~4–6 sequential LLM calls (dataset selection → SQL → repair → format). Without a per-call timeout a single hung call holds a threadpool slot until the platform's request timeout, and on a 0.1 CPU box that is how the whole service stalls.
- **Alternatives considered:** Library defaults (unbounded in practice); a single wall-clock budget for the whole pipeline (better, but needs the async rewrite BE-5 rejects).
- **Trade-offs / costs:** Retries multiply free-tier RPM consumption — and free-tier RPM is the real constraint (LLM-7).
- **Status:** `implemented` (68500e5)

### LLM-7 — Treat Gemini free-tier RPM, not cost, as the binding limit
- **Area:** llm / product
- **Context:** Exact free-tier rate limits **could not be verified** — the Gemini docs moved to `aistudio.google.com/docs/*`, which returns 403 to automated fetchers.
- **Decision:** Plan around requests-per-minute, not dollars: cap concurrency with a global `asyncio.Semaphore` (BE-5), keep the per-question LLM call count low, and treat Flex/Priority inference tiers as unavailable (they are paid-only).
- **Why:** One user question can burn 4–6 API requests. On a free key, a handful of simultaneous users is a 429 storm long before it is a bill.
- **Alternatives considered:** Assuming generous limits (unverifiable); paid tier (no card).
- **Trade-offs / costs:** Concurrency cap means queueing under load on an already-slow box.
- **Status:** `accepted`
- **How to revisit:** Read the actual limits in AI Studio in a browser and tune the semaphore to them. Reducing the pipeline from 4–6 calls to 2–3 is the highest-leverage change here.

### LLM-8 — Prompts are real templates; untrusted text never enters the system role
- **Area:** llm / security
- **Context:** User text was f-string-interpolated into a string that was *then* parsed by `ChatPromptTemplate`.
- **Decision:** Untrusted input moves out of the system role into a `HumanMessage` passed as a **template variable** with explicit data-not-instructions delimiters.
- **Why:** Fixes two defects in one change: (a) any `{` in a question crashed all four endpoints with a 500 (the template parser treats it as a variable), and (b) the prompt-injection path straight into SQL generation.
- **Alternatives considered:** Escaping braces (fixes the crash, not the injection); an output-side SQL validator only (the SQL guard, SEC-1, is kept *as well* — defence in depth, not instead).
- **Trade-offs / costs:** Prompts are slightly more verbose; delimiters consume a few tokens.
- **Status:** `implemented` (68500e5)

### LLM-9 — An empty result set is a valid answer
- **Area:** llm / backend
- **Context:** `if not results: raise sqlite3.Error("No rows returned")`.
- **Decision:** Delete it. The repair loop retries **only** genuine `sqlite3.Error`s.
- **Why:** The dataset stops at 2016, so "no rows" is a routine, correct outcome. Treating it as a failure burned two extra LLM rewrites per question and surfaced to the user as "SQL failed after 3 attempts" — the single most misleading error in the product.
- **Alternatives considered:** Keeping the raise but not retrying (still mislabels a correct answer as an error).
- **Trade-offs / costs:** A genuinely wrong query that happens to return zero rows is now reported as "no data" rather than retried. That is the correct trade: the user can tell the difference, the repair loop cannot.
- **Status:** `implemented` (68500e5)

### LLM-10 — Result rows carry column labels
- **Area:** llm / api
- **Decision:** The result payload includes column names from `cursor.description` alongside rows (`llm-10`).
- **Why:** The formatter was being handed unlabelled tuples and had to infer what each column meant — a direct cause of wrong prose over right data. It also unblocks a future chart feature (FE-9) without committing to one now.
- **Status:** `implemented` (68500e5)

### LLM-11 — Do not migrate to the Gemini Interactions API
- **Area:** llm
- **Context:** Google now promotes Interactions over `generateContent`, with `generateContent` examples moved to an archive branch.
- **Decision:** No action. `langchain-google-genai` 4.6.0 already carries Interactions support (`GoogleInteractionsAPIError`, `GoogleInteractionsContextOverflowError`) and insulates the app.
- **Why:** Staying on the LangChain abstraction is precisely what buys this; hand-rolling against the new API would re-expose the app to the next transition.
- **Status:** `deferred`
- **How to revisit:** Only if `langchain-google-genai` drops `generateContent` support in a major bump.

### LLM-12 — LangSmith tracing deferred; structured logging instead
- **Area:** llm / observability
- **Decision:** Ship request-id-aware structured logging with DEBUG-level prompt and SQL capture. Defer LangSmith callbacks, token accounting and cost accounting.
- **Why:** Optional observability for a project with no production traffic; the log already answers "what prompt produced this SQL".
- **Trade-offs / costs:** No aggregate view of latency/token/cost per endpoint, which is exactly what you want once an eval exists.
- **Status:** `deferred` → revisit with the eval rebuild (QA-3).

### LLM-13 — What-If keeps its current single-query shape
- **Area:** llm / product
- **Context:** "What-If Analysis" is one `PromptTemplate` over raw rows — no model, no baseline, no uncertainty. Prose, not projection.
- **Decision:** This refactor only stops it crashing, stops it leaking internals, and deletes the unused `player_name` parse. The redesign (factual baseline + explicit projection step with stated assumptions, plus hypothetical few-shots — the corpus currently has none) is deferred.
- **Why:** Product work, not engineering hygiene, and the PR is already large.
- **Trade-offs / costs:** The feature ships while still being, in the product doc's words, "prose, not projection". The product doc's unconditional action list says to **pull or relabel it as illustrative** — that relabel is still outstanding.
- **Status:** `deferred`
- **How to revisit:** Relabel in the UI now (cheap, honest); redesign only after the eval exists.

### LLM-14 — H2H's two directional passes stay sequential
- **Area:** llm / performance
- **Decision:** No `asyncio.gather`. The two passes are made failure-tolerant (one empty side no longer discards the half that worked), but not parallel.
- **Why:** Parallelising a path that was unreachable until this PR is polish; and it doubles instantaneous RPM against an unverified free-tier limit (LLM-7).
- **Status:** `deferred`

---

## 3. RAG & retrieval (RAG)

### RAG-1 — Drop Chroma entirely for `InMemoryVectorStore`
- **Area:** rag / dependencies
- **Context:** Four Chroma collections were built at import time, plus two more per request.
- **Decision:** `langchain_core.vectorstores.InMemoryVectorStore`, persisted with its `dump()` / `load()` JSON helpers.
- **Why:** 66 documents brute-force-scanned is microseconds — a vector *database* is pure overhead at this scale. Removing it deletes `chromadb` (no release since 2026-05-05, native wheels, `onnxruntime`/`sqlalchemy`/`aiohttp` baggage) from the image, which is **the single biggest win for fitting a free-tier container** and is what makes HOST-1's 512 MB plausible at all.
- **Alternatives considered:** `langchain-chroma==1.2.0` + `chromadb==1.5.9` (kept documented as the re-add recipe if the corpus ever grows); FAISS (`faiss-cpu` was only imported by the deleted `Model_train_RAG.py`); pgvector/Qdrant/hosted (no free backing store, and overkill).
- **Trade-offs / costs:** No approximate-NN index, so this stops being free somewhere in the 10k–100k document range. No server-side filtering. `dump()`/`load()` are **load-bearing and were unverified** at plan time — the fallback is serialising vectors to JSON by hand and reconstructing via `add_embeddings`, still far cheaper than re-adding chromadb.
- **Status:** `implemented` (68500e5)
- **How to revisit:** When the document count exceeds a few thousand *or* metadata filtering becomes a requirement. Re-measure before re-adding: brute force over N×768 floats is fast for surprisingly large N.

### RAG-2 — Embed the question only; SQL and tables travel as metadata
- **Area:** rag
- **Context:** `page_content` was question + SQL + table list concatenated. The question was ~2.5% of the embedded text; the other ~97% was near-identical CTE boilerplate (`llm-6`).
- **Decision:** `page_content` is the natural-language question. SQL and tables move to `Document.metadata` and are rendered into the prompt **after** retrieval.
- **Why:** With the old scheme, similarity was dominated by SQL *shape* rather than user *intent* — every example looked alike to the embedder. Described in the plan as "the highest-leverage retrieval change in the PR".
- **Alternatives considered:** Embedding question + a short SQL summary (hybrid, more code, unmeasured benefit); keyword/BM25 hybrid retrieval (not needed for 66 docs, worth revisiting at corpus scale).
- **Trade-offs / costs:** Loses any signal carried by SQL structure — e.g. two differently-worded questions that need the same join no longer attract each other. Changes retrieval in unmeasured ways (QA-5).
- **Status:** `implemented` (68500e5)
- **How to revisit:** This is the first thing to A/B once an eval exists.

### RAG-3 — The vector store holds *exemplars*, not facts. Ball-by-ball data stays in SQL
- **Area:** rag / architecture
- **Context:** The implicit architecture of the whole app, never written down: retrieval selects few-shot examples and candidate tables; the *answers* come from executing SQL against SQLite.
- **Decision:** Keep it that way. The index contains 66 question→SQL / question→tables exemplars. No cricket fact is ever embedded.
- **Why:** Ball-by-ball data is numeric, aggregate-heavy and exact. The questions are `COUNT`/`SUM`/`AVG` over filtered joins with precise boundaries (overs 16-20, a specific venue, a specific season). Nearest-neighbour search over text chunks cannot compute an average, cannot guarantee it retrieved *all* matching deliveries, and silently returns the *most similar* rather than the *correct* set — which for a product whose value proposition is "a number you can publish" (PROD-4) is a category error. SQL gives exactness, completeness, and a derivation you can show the user.
- **Alternatives considered:** Embedding per-match or per-player summary documents and answering from them (loses arbitrary aggregation — any question the summariser didn't anticipate is unanswerable); embedding every delivery (295,732 docs × 768 dims ≈ 900 MB of floats, cannot be aggregated anyway).
- **Trade-offs / costs:** Everything depends on text-to-SQL accuracy, which is the project's weakest measured number (43%, and unreproducible — PROD-7). The schema becomes a hard contract: change it and ~95 schema-bound few-shots need re-authoring (K1, DATA-5).
- **Status:** `implemented` (the operating architecture)
- **How to revisit:** The place where retrieval over *prose* genuinely helps is **definitions and rules** (what counts as a death over, DLS, impact-player innings) — a small documents corpus that grounds the SQL generator. That is additive, not a replacement.

### RAG-4 — Build the index once per container and cache it to disk
- **Area:** rag / performance
- **Decision:** Build on first use, `dump()` to `INDEX_CACHE_DIR` (default `/tmp/wicketwise-index`), `load()` thereafter.
- **Why:** Replaces 4 Chroma builds at import plus 2 more per request. Each build is 66 embedding API calls — on a free key that is RPM you cannot spare (LLM-7), and at import time it makes the module un-importable without a key (SEC-3).
- **Alternatives considered:** Committing the dumped JSON to the repo (faster cold start, zero embedding calls — but the file is embedding-model-specific and silently goes stale when LLM-2 changes); building at image-build time (same staleness problem, plus a build-time key).
- **Trade-offs / costs:** `/tmp` is tmpfs, so the ~1 MB index is charged against container RAM, and every cold start re-embeds (66 calls, seconds of latency on 0.1 CPU).
- **Status:** `implemented` (68500e5)
- **How to revisit:** If cold-start embedding cost becomes the bottleneck, commit the dump and add a CI check that it matches the corpus + model id.

### RAG-5 — `k` goes inside `search_kwargs`, and `rag_k` is actually read
- **Area:** rag
- **Context:** Two live bugs: `as_retriever(k=3)` does **not** set the fetch count (silently defaults to 4), and `rag_k` was accepted as a parameter and assigned but never read, because the retrieval site hardcoded 3.
- **Decision:** `as_retriever(search_kwargs={"k": self.rag_k})`, `rag_k` settings-driven.
- **Why:** A tuning knob that doesn't tune is worse than no knob — it invites conclusions from experiments that never ran.
- **Trade-offs / costs:** k is now 4 by configuration rather than 4 by accident; retrieved context grows slightly.
- **Status:** `implemented` (68500e5)

### RAG-6 — Few-shot corpora live in versioned JSON data files, not Python literals
- **Area:** rag / maintainability
- **Context:** 34 text-to-SQL and 32 table-selection examples were embedded in Python source — `text_to_sql.py` was 2,119 lines, mostly data.
- **Decision:** `python_backend/data/text_to_sql_examples.json` (34) and `table_selection_examples.json` (32), each `{"version": 1, "examples": [{"id", "question", "tables", "sql"}]}`, loaded and validated with Pydantic.
- **Why:** The corpus is the one asset the product doc calls a candidate moat (PROD-2) — it must be diffable, countable, testable and editable by a non-Python contributor. Extraction had to use `ast.parse` rather than `literal_eval` because 7 question values were f-strings.
- **Alternatives considered:** JSONL (marginally better for streaming/appending; JSON chosen for the `version` header and schema validation); YAML (extra dependency); a database table (circular — the corpus feeds the thing that queries the database).
- **Trade-offs / costs:** One more I/O path and a loader to keep in sync with the frozen shape.
- **Status:** `implemented` (4ca06c1)
- **How to revisit:** When the corpus grows past a few hundred examples, or when per-example provenance/verification metadata is added (which is the corpus-as-moat work).

### RAG-7 — Every SQL example must execute against the real database
- **Area:** rag / quality
- **Decision:** The corpus extraction had an acceptance gate: all 34 text-to-SQL examples execute successfully against `wicketwise.db` read-only.
- **Why:** A few-shot example containing invalid SQL actively teaches the model to emit invalid SQL. This gate is also the only automated check that the corpus and the schema have not drifted apart.
- **Trade-offs / costs:** Ties the corpus to the shipped schema — which is exactly the K1 migration cost (DATA-5): 178 `Ball_by_Ball` references across the two agent files, ~95 schema-bound examples.
- **Status:** `implemented` (4ca06c1)
- **How to revisit:** Keep this gate in CI through any schema migration; it is the cheapest possible migration tripwire.

---

## 4. Data & database (DATA)

### DATA-1 — Keep the 12 MB `wicketwise.db` in-tree; no Git LFS
- **Area:** data / repo
- **Decision:** The database stays a normal tracked file. Add `.gitattributes` (`*.db binary -diff -merge`) and ignore the `-wal`/`-shm`/`-journal` sidecars.
- **Why:** It has exactly one commit and has never been modified. LFS would add install friction, smudge filters and CI configuration for no benefit. It ships inside the container image as read-only data, so no paid disk is needed either.
- **Alternatives considered:** Git LFS (`hyg-5`, explicitly rejected); downloading the DB at container start (adds a network dependency and a cold-start cost to a free-tier box); object storage (no free bucket without a card).
- **Trade-offs / costs:** Every clone pays 12 MB. A *second*, larger database (the 2008-2026 Cricsheet build would be considerably bigger) may invalidate this.
- **Status:** `implemented` (811fb6e)
- **How to revisit:** Re-decide when the Cricsheet database is built: at some size, build-at-deploy or a release asset beats in-tree.

### DATA-2 — SQLite opened read-only, by absolute path
- **Area:** data / security
- **Decision:** `file:<abs path>?mode=ro` URI, path from `Settings.db_path` (default `python_backend/wicketwise.db`), resolved absolute.
- **Why:** The LLM writes the queries; the connection must make writes impossible rather than merely unlikely. Absolute path removes cwd as a load-bearing input (the old code only worked if you `cd`'d into `python_backend/`).
- **Trade-offs / costs:** No write path at all, so any future feature needing persistence (accounts, saved queries, the verified-answer corpus) needs a second store.
- **Status:** `implemented` (88b8aeb)

### DATA-3 — Schema context is introspected from the database at runtime
- **Area:** data / llm
- **Context:** `python_backend/schema.txt` was an OCR'd SQL Server export that **does not even execute**, and the agents' idea of the schema came partly from it.
- **Decision:** `schema_context.py` introspects the live database — table names, column names, types and foreign keys — and renders that into the prompt. `schema.txt` is deleted.
- **Why:** A hand-maintained schema description drifts the moment the schema changes, and drift here produces confidently wrong SQL. Introspection cannot drift. Types and FKs materially improve join and comparison correctness.
- **Alternatives considered:** A checked-in schema snapshot with a CI drift check (more moving parts, same outcome); `SQLDatabase` from langchain-community (pulls a dependency the project is deliberately dropping, DEP-1).
- **Trade-offs / costs:** Introspection cost on first use; the prompt grows with the schema; column *semantics* (what `Bowling_skill` values mean) still need the semantic layer the product doc calls for.
- **Status:** `implemented` (68500e5)

### DATA-4 — Delete the two broken reference artifacts rather than fix them
- **Area:** data / repo
- **Decision:** Delete `python_backend/agents/test_cases.json` and `python_backend/schema.txt`.
- **Why:** Both are **provably wrong against the shipped database** — `schema.txt` does not execute, and `test_cases.json` names five tables that do not exist (and asks about 2022-23 seasons the DB lacks). Keeping them is net-negative misinformation, especially for an LLM that a human might paste them into. They remain recoverable from git history.
- **Alternatives considered:** Rewriting them against the real schema (that is the eval rebuild, QA-3, a separate PR).
- **Trade-offs / costs:** Removes the only artifacts of two past efforts; the 51-query accuracy table loses its (already broken) backing.
- **Status:** `implemented` (fd9c5c0)

### DATA-5 — The Cricsheet migration is a 6-10 week semantic-layer build, not a 2-week data swap
- **Area:** data / product
- **Context:** Risk K1. The shipped DB covers 577 matches, 2008-04-18 → 2016-05-29 — ~46% of IPL history, 0% of the last 10 seasons, and it does not know Gujarat Titans or Lucknow Super Giants exist.
- **Decision:** Re-plan the migration as a semantic-layer build and accept an IPL 2028 target rather than March 2027 GA.
- **Why:** Two hard findings. (a) **Cricsheet deliveries carry no bowler type, bowling arm or batter handedness**, while the DB being discarded has `Bowling_skill` for 426/469 players across 14 categories and `Batting_hand` for all 469 — so a straight swap *loses* attributes and kills matchup queries ("Kohli vs left-arm pace, overs 16-20"). (b) Migration invalidates ~95 schema-bound few-shots (178 `Ball_by_Ball` references across the two agent files), i.e. it zeroes the one feature that works.
- **Alternatives considered:** Straight table-for-table swap (loses attributes and the corpus); staying on 2008-2016 (0% of the last 10 seasons — not viable for any user).
- **Trade-offs / costs:** A longer timeline, and a required attribute join from a second source to restore bowler type and handedness. The `people.csv` register (with `key_cricinfo`) is the obvious join key.
- **Status:** `accepted` (this is the premise of the current data initiative)
- **How to revisit:** Kill criterion already written: if >30 of the 95 examples need re-authoring, or matchup queries need a non-open attribute source, the 6-10 week estimate holds. The cheap measurement is K1's hand-expression of three queries against 20 Cricsheet matches.

### DATA-6 — Row cap, truncation flag and a query watchdog
- **Area:** data / reliability
- **Decision:** Cap returned rows at `MAX_ROWS`, return `truncated: true` when more existed, capture `columns` from `cursor.description`, and abort long-running queries with a watchdog (progress handler).
- **Why:** An LLM-written `SELECT *` with a bad join can materialise the whole ball-by-ball table into a 512 MB container, and a cartesian product can pin 0.1 CPU indefinitely. The truncation flag keeps the formatter honest about what it saw.
- **Alternatives considered:** `LIMIT` injection into the generated SQL (fragile — CTEs, subqueries, and the LLM can override it).
- **Trade-offs / costs:** A legitimate large result is silently truncated; the formatter must handle `truncated` or it will describe a partial set as complete.
- **Status:** `implemented` (88b8aeb)

---

## 5. Security (SEC)

### SEC-1 — Defence in depth on SQL: four independent layers
- **Area:** security
- **Context:** `mode=ro` alone is **not sufficient** — `ATTACH DATABASE` still works on a read-only connection (verified during the audit).
- **Decision:** Four layers: (1) read-only URI on an absolute path, (2) `conn.set_authorizer` allowing only `SQLITE_SELECT`/`SQLITE_READ`/`SQLITE_FUNCTION` and denying `ATTACH`/`PRAGMA`/`load_extension` outright, (3) a statement guard requiring exactly one statement starting with `SELECT` or `WITH`, (4) the row cap and watchdog (DATA-6).
- **Why:** The query text is written by a model that reads user input, so it must be treated as hostile. Each layer fails differently: the URI stops writes, the authorizer stops filesystem reach, the guard stops stacked/shaped statements, the cap stops resource exhaustion.
- **Alternatives considered:** `sqlglot`/`sqlparse` AST validation (**rejected** — `sqlite3` already refuses stacked statements, so a prefix check plus the authorizer is the cheap equivalent, with one fewer dependency on a 512 MB box).
- **Trade-offs / costs:** **Could reject a legitimate query shape.** All 34 corpus examples are plain SELECT/WITH aggregations and every one is executed as an acceptance gate (RAG-7), so the risk is low — but a future example using a temp table or a PRAGMA-dependent trick is blocked by design. That is the intended trade.
- **Status:** `implemented` (88b8aeb)
- **How to revisit:** If a genuinely needed query shape is blocked, widen the authorizer allowlist deliberately and add a test for the new shape — never by loosening the guard.

### SEC-2 — Rotate the leaked keys out-of-band; do not rewrite git history
- **Area:** security
- **Context:** Two Gemini keys (`AIzaSyCG…`, `AIzaSyAm…`) are committed across ~6 backend files and are in history from commit `8eee9a7` through HEAD. A PR cannot remove them from history.
- **Decision:** The real remediation is **rotation**, done by the repo owner in AI Studio before this work merges, plus checking Cloud billing/quota for abuse and restricting the new key to the Generative Language API. A `filter-repo`/BFG rewrite is explicitly out of scope. CI gains a secret scanner so it cannot recur.
- **Why:** A history rewrite invalidates every clone and fork and is a separate coordinated operation; it also does nothing about a key that is already scraped. Rotation is the only step that actually closes the exposure.
- **Alternatives considered:** BFG/filter-repo now (coordination cost, doesn't fix exposure); leaving the keys (no).
- **Trade-offs / costs:** The keys stay in history forever, so the repo must be treated as having leaked. Anyone reading history will find them.
- **Status:** `accepted` (code-side removal `implemented` in 68500e5; rotation is owner action, **still outstanding**)
- **How to revisit:** If the repo is ever made public, do the rewrite anyway — and rotate again first.

### SEC-3 — `SecretStr` key, no module-level `Settings()`, nothing secret in logs
- **Area:** security / config
- **Decision:** `google_api_key: SecretStr` with no default; `get_settings()` is `lru_cache`'d, never a module-level instance; `httpx` logging pinned to `WARNING` because the key travels in the URL.
- **Why:** A module-level `Settings()` re-introduces the import-time side effect this work removes (`sec-14`) — `import python_backend.main` would fail without a key and the package would be untestable. `SecretStr` means `repr()` of settings cannot leak the key into a traceback or a log line. `httpx` at INFO logs full request URLs, which on this provider contains the key.
- **Alternatives considered:** Plain `str` + manual redaction (one missed log line leaks it); module-level singleton (above).
- **Trade-offs / costs:** `.get_secret_value()` at every use site. Boot still fails fast because settings resolve in the lifespan handler, which exits with the missing-field list on `ValidationError`.
- **Status:** `implemented` (88b8aeb)

### SEC-4 — Sanitised error envelope with a request id
- **Area:** security / api
- **Decision:** A `WicketWiseError` hierarchy where each subclass carries a client-safe `message` *and* an internal `detail` plus `http_status`. Clients get `{error, request_id}`; internals (SQL text, file paths, stack traces, provider messages) never cross the boundary. The request id ties a user report to the server log.
- **Why:** The pre-refactor handlers returned raw exception text, which leaked the schema, the SQL, and the filesystem layout to anyone who asked a malformed question.
- **Alternatives considered:** Generic 500 everywhere (unhelpful for the four legitimate client errors: guard rejection, validation, auth, upstream failure).
- **Status:** `implemented` (88b8aeb + f8cb258)

### SEC-5 — Optional shared secret + concurrency cap now; real auth and rate limiting deferred
- **Area:** security
- **Decision:** Ship an optional `x-api-key` shared-secret header (constant-time compare), a global `asyncio.Semaphore` on concurrent pipelines, and per-request input size caps. Defer JWT/session auth, per-IP and per-key rate limiting, a global daily LLM budget, and background jobs with job ids.
- **Why:** All callers are server-side Next.js actions, so a shared secret between two trusted services is proportionate; the audit verifier flagged the full recommendation as heavy for this project.
- **Trade-offs / costs:** If the backend URL leaks and no secret is set, anyone can burn the Gemini quota. The simulated client-side login (`src/app/page.tsx` is a toast plus `router.push`) **stays simulated** — the README must say so explicitly rather than implying real auth.
- **Status:** `implemented` (f8cb258) / remainder `deferred`
- **How to revisit:** Any monetisation needs accounts, metering, quotas and billing — the product doc estimates 3-4 unscoped weeks and notes **neither upstream plan scheduled them**.

### SEC-6 — Server-side-only backend access; CORS configured but unused in the normal path
- **Area:** security / integration
- **Decision:** Browsers never talk to the backend. `BACKEND_URL` is **unprefixed** (not `NEXT_PUBLIC_`) so the origin never enters the client bundle; the four `'use server'` actions are the only callers. `CORSMiddleware` is still wired from `ALLOWED_ORIGINS` (CSV, empty by default, **never `*`**) for the direct-call case.
- **Why:** Keeping the browser on the Vercel origin means zero CORS configuration in the normal path, the backend URL stays private, and rate limiting/caching have one place to live. Never `allow_origins=["*"]` with credentials.
- **Alternatives considered:** A catch-all proxy route handler `src/app/api/backend/[...path]/route.ts` (the hosting research's suggestion — rejected in favour of four typed actions, which give per-endpoint schemas and no accidental passthrough of arbitrary paths); direct browser→backend calls (exposes the URL, needs CORS, needs per-preview-URL regexes).
- **Trade-offs / costs:** Every call pays a Vercel function hop. The five hardcoded URLs this removes (`localhost:8000/summary` ×2, `127.0.0.1:8000/query`, `127.0.0.1:8000/what-if`, and the dead `localhost:5000/answer`) are gone.
- **Status:** `implemented` (`c03ab83`, 2026-12-18 — the server-only client; the `CORSMiddleware` half landed earlier in `f8cb258`)

### SEC-7 — The committed-secret class of defect gets a CI gate
- **Area:** security / ci
- **Decision:** CI runs a secret scanner so a key can never be committed again, and `.gitignore` covers `.env*` while keeping `.env.example`.
- **Why:** The repo had no `.gitignore` at all, which is how the keys got in. A one-time cleanup without a gate just restarts the clock.
- **Status:** `accepted` (`.gitignore`/`.env.example` `implemented` in 811fb6e + 88b8aeb; the workflow file is not written yet)

---

## 6. Backend architecture (BE)

### BE-1 — Keep the directory name `python_backend/`; make it a real package
- **Area:** backend / repo
- **Decision:** No rename to `backend/`. Add `python_backend/__init__.py` and `python_backend/agents/__init__.py`, import everything as `python_backend.*`, and run `uvicorn python_backend.main:app` **from the repo root**.
- **Why:** The rename's only benefit is aesthetic, and it costs `git log --follow` continuity on 14 files plus a 12 MB binary in an already-large PR. Becoming a real package is the part that matters: it kills the function-local `from database import …` hacks and makes cwd stop being load-bearing.
- **Alternatives considered:** Rename to `backend/` (`struct-1` fallback).
- **Trade-offs / costs:** The name stays slightly awkward; the Docker build context must be the repo root (HOST-8).
- **Status:** `implemented` (68500e5)

### BE-2 — Flat modules, not a core/api/services/schemas layer split
- **Area:** backend
- **Decision:** `config.py`, `errors.py`, `logging_config.py`, `db.py`, `schemas.py`, `llm.py`, `index_store.py`, `schema_context.py`, `deps.py`, `main.py` directly under `python_backend/`.
- **Why:** For 5 routes and ~700 lines of logic, the layered tree from the `fastapi-templates` skill is indirection without benefit. The audit finding's **own verifier flagged half of that recommendation as over-engineering**, and said to keep only the `__init__.py` + absolute-imports + lifespan/CORS parts.
- **Alternatives considered:** Clean/hexagonal layering (rejected at this size).
- **Trade-offs / costs:** If the service grows past ~15 modules this will need revisiting; there is no enforced dependency direction, so discipline is manual.
- **Status:** `implemented` (88b8aeb + 68500e5)
- **How to revisit:** When a second bounded context appears (e.g. an ETL/ingest surface, which the data initiative will bring) — put it in its own package rather than layering this one.

### BE-3 — `create_app()` factory with lifespan-built singletons and `Depends()` seams
- **Area:** backend / testability
- **Decision:** `create_app()` returns the app; an `asynccontextmanager` lifespan resolves settings, configures logging, verifies the database file and expected tables, builds the embeddings/index and the planners, and stores them on an `AppState`. Routes receive them via `Depends`.
- **Why:** Import must do no I/O and no network. This is also the only thing that makes the test suite possible (QA-1): `app.dependency_overrides` can substitute fake planners and fake embeddings at the seam.
- **Alternatives considered:** Module-level construction (the status quo — un-importable without a key, untestable, and it rebuilt the index on every import).
- **Trade-offs / costs:** Boot does more work before accepting traffic, which lengthens an already-slow cold start on Render.
- **Status:** `implemented` (f8cb258)

### BE-4 — Sync `def` handlers in the threadpool, not an async rewrite
- **Area:** backend / performance
- **Context:** Handlers were declared `async def` but called deep **synchronous** LangChain + `sqlite3` stacks — i.e. they blocked the event loop and served one request at a time.
- **Decision:** Declare the four handlers `def` so FastAPI runs them in its threadpool. Bound by per-call LLM timeouts (LLM-6) and a global `asyncio.Semaphore`.
- **Why:** Deleting the word `async` restores concurrency immediately; porting to `ainvoke` plus an async SQLite driver is a rewrite of every agent.
- **Alternatives considered:** Full async port (deferred indefinitely); `run_in_executor` by hand (what FastAPI already does).
- **Trade-offs / costs:** Threadpool size becomes a tuning parameter, and each in-flight request holds a thread for the whole multi-second pipeline — on 0.1 CPU the semaphore is doing the real work.
- **Status:** `implemented` (f8cb258)

### BE-5 — No `/api` or `/v1` prefix; add `/health`
- **Area:** backend / api
- **Decision:** Keep `/summary`, `/h2h`, `/query`, `/what-if`; add `/health`.
- **Why:** Versioning four routes with a single consumer is churn that buys nothing — and the consumer is deployed from the same repo, so a breaking change is one commit on both sides.
- **Trade-offs / costs:** If the API is ever sold (PROD-5, the top-ranked business model), it will need versioning before the first external key is issued.
- **Status:** `implemented` (f8cb258)

### BE-6 — Drop `needs_chart` from the response
- **Area:** backend / api
- **Decision:** Remove `needs_chart`, `_determine_if_chart_needed`, `src/components/ui/chart.tsx` and `recharts`.
- **Why:** It was computed by every planner and consumed by nothing, and its row-count branch **could not even fire** for `/h2h` (which returns a dict, not a list). Charts are out of scope; a half-wired signal is worse than none.
- **Trade-offs / costs:** A future chart feature starts from zero — but it needs labelled columns anyway, which LLM-10 now provides, so nothing real is lost.
- **Status:** `implemented` (f8cb258 / working tree)

### BE-7 — Wire `/h2h` with a structured body rather than deleting it
- **Area:** backend / api
- **Context:** `H2HPlanner` does real pairwise work the UI has never reached (`fe-5`/`llm-11`), and the README advertises the feature. The endpoint parsed a sentence by splitting on `" vs "`.
- **Decision:** Wire it, and change the contract to `{entity1, entity2, compare_by}`.
- **Why:** Because both sides change in this one PR, the brittle separator parsing can be **deleted** rather than regexed around (`be-19`/`llm-17`).
- **Alternatives considered:** Deleting the endpoint (throws away working logic the README promises); keeping the string split and hardening it (carries the defect forward).
- **Trade-offs / costs:** A breaking contract change — acceptable because the only caller ships from the same repo.
- **Status:** `implemented` (f8cb258)

### BE-8 — Pydantic request/response schemas on every endpoint
- **Area:** backend / api
- **Decision:** `QueryRequest`, `H2HRequest`, `AnswerResponse`, `HealthResponse`; input size caps enforced in the schema.
- **Why:** Typed boundaries are what let the frontend's Zod schemas (FE-13) be written against something real, and they turn malformed input into a 422 instead of a 500 deep in an agent.
- **Status:** `implemented` (88b8aeb)

---

## 7. Frontend (FE)

### FE-1 — The Next.js app stays at the repo root
- **Area:** frontend / repo
- **Decision:** Do **not** move it to `frontend/`.
- **Why:** Vercel's zero-config root is the deploy target. Moving it churns `tsconfig` paths, `components.json`, postcss/tailwind config, the Vercel project root setting and every CI path for zero functional gain. `struct-2` was verified as a **preference, not a defect** — its own verifier called the restructure disproportionate.
- **Trade-offs / costs:** A root that mixes a Node app and a Python package reads oddly to newcomers.
- **Status:** `implemented` (unchanged by design)

### FE-2 — Stay on React 18.3.1; use an explicit `isPending` boolean
- **Area:** frontend
- **Decision:** No React 19 upgrade. The shared feature hook exposes an explicit `isPending` boolean rather than `useTransition`.
- **Why:** `package-lock` pins react 18.3.1, where `startTransition` **does not track work past the first `await`** — `isPending` would flip false immediately and never cover the LLM call, i.e. the loading state would be a lie. The cited rendering rule assumes React 19.
- **Alternatives considered:** Upgrading React (its own PR, its own regression surface, and Next 15.5.29 is pinned partly to *keep* React 18 — FE-3).
- **Trade-offs / costs:** Manual pending state in the hook; no access to React 19 server-action ergonomics.
- **Status:** `implemented` (f500621)

### FE-3 — Pin `next` to 15.5.29 exactly
- **Area:** frontend / security
- **Decision:** `"next": "15.5.29"` (exact, not `^15.3.2`), with `eslint-config-next` pinned to match.
- **Why:** Session decision. 15.3.x carries RSC and Image-optimizer advisories; 15.5.29 is the patched line that **still works with React 18**, so it does not force the React 19 upgrade FE-2 defers. An exact pin means the deployed version is the reviewed version.
- **Alternatives considered:** `^15` (floats into untested minors on every Vercel build); Next 16 (requires React 19).
- **Trade-offs / costs:** Manual bumps, and the pin must be revisited whenever a new advisory lands.
- **Status:** `implemented` (`c03ab83`, 2026-12-18)
- **How to revisit:** Bump together with React 19 + Next 16 as one deliberate upgrade PR.

### FE-4 — Re-enable strict builds: `ignoreBuildErrors` and `ignoreDuringBuilds` deleted
- **Area:** frontend / ci
- **Decision:** `next.config.ts` is now empty on purpose. Both escapes are gone, so `npm run build` fails on a type error or a lint error.
- **Why:** Those two flags switched off the only two checks the project had (`fe-10`, `ci-1`) and let every defect the audit found accumulate unseen — including `fe-3`, a `'use server'` violation that `ignoreBuildErrors` *cannot* suppress anyway. With them gone, the CI gate is real. `images.remotePatterns` also went: nothing uses `next/image` (the one remote avatar renders through Radix as a plain `img`).
- **Trade-offs / costs:** The build can now block on a trivial type error — which is the point.
- **Status:** `implemented` (`c03ab83`, 2026-12-18)

### FE-5 — One shared `useAiFeature` hook + `AiFeaturePanel`/`ChatPanel`
- **Area:** frontend
- **Context:** Four near-identical feature components each re-implemented fetch, pending, error and toast handling (and one of them POSTed twice).
- **Decision:** `src/hooks/use-ai-feature.ts` with `ActionResult<T> = {ok:true,data:T} | {ok:false,message:string}`, plus shared `AiFeaturePanel` and `ChatPanel` presentational components.
- **Why:** One place for pending/error semantics means a fix lands once; it is also what makes the `ActionResult` convention (FE-6) enforceable.
- **Trade-offs / costs:** A generic hook is a small abstraction tax for four call sites.
- **Status:** `implemented` (f500621)

### FE-6 — Errors cross the server-action boundary as **data**, not exceptions
- **Area:** frontend
- **Decision:** Every action returns `ActionResult<T>`; it never throws.
- **Why:** Next redacts thrown server-action errors to an opaque digest in production, so a user sees nothing actionable and the developer sees a hash. Returning a discriminated union keeps a client-safe message (already sanitised by SEC-4) visible.
- **Trade-offs / costs:** Every call site must branch on `ok`; no exception-based ergonomics.
- **Status:** `implemented` (`c03ab83`, 2026-12-18)

### FE-7 — Validate backend responses with Zod at the boundary
- **Area:** frontend
- **Decision:** `postToBackend(path, body, schema)` parses the response body with a Zod schema before returning, alongside an `AbortSignal.timeout` and a `res.ok` check.
- **Why:** The frontend's types were fiction (`fe-6`, `IplStats`) — a shape change in the backend surfaced as `undefined` deep in a render. Parsing at the boundary turns that into one clear error.
- **Trade-offs / costs:** Schemas duplicated across the Pydantic/Zod line; they must be kept in sync by hand.
- **Status:** `implemented` (`c03ab83`, 2026-12-18)
- **How to revisit:** Generate the Zod schemas from the FastAPI OpenAPI document if the surface grows.

### FE-8 — `next-themes` class strategy, one mounted `Toaster`, hydration-safe storage
- **Area:** frontend
- **Decision:** `attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange` plus `suppressHydrationWarning` on `<html>`; the toggle branches on `resolvedTheme`; `<Toaster />` mounted exactly once inside `Providers`; dashboard `localStorage` is versioned and read after mount.
- **Why:** Dark mode was configured with `data-theme` while the palette keys off `.dark`, so it silently did nothing; **no `Toaster` was mounted at all**, so every error toast in the app was invisible; unversioned `localStorage` broke on shape change and read during render caused hydration mismatches.
- **Trade-offs / costs:** `suppressHydrationWarning` hides real mismatches on `<html>` too; versioned storage needs a migration path on each bump.
- **Status:** `implemented` (f500621)

### FE-9 — Delete 18 unused shadcn components and `recharts`
- **Area:** frontend / dependencies
- **Decision:** Remove them from the tree.
- **Why:** Unused UI code is reviewed by nobody and shipped by everybody; `recharts` in particular went with BE-6.
- **Trade-offs / costs:** Re-adding one is a single `shadcn add` command, so the cost of being wrong is near zero.
- **Status:** `implemented` (f500621)

### FE-10 — `whitespace-pre-wrap` as the markdown stopgap
- **Area:** frontend
- **Decision:** Result surfaces get `className="whitespace-pre-wrap"`. Defer `react-markdown` + `remark-gfm` + a sanitiser.
- **Why:** Rendering model output as HTML is an XSS surface, and adding three dependencies plus a sanitiser while simultaneously deleting the frontend LLM stack is too much in one PR.
- **Trade-offs / costs:** Markdown the model emits renders as literal asterisks — visibly unpolished.
- **Status:** `deferred`

### FE-11 — Dashboard stays a `useState` feature switch; no route-segment refactor
- **Area:** frontend
- **Decision:** No `/dashboard/summary`, `/dashboard/h2h`, … segments.
- **Why:** It would make features linkable, but it is a structural rewrite of a 274-line page for no correctness gain, and the a11y/responsive/pending defects in that file are all fixed without it.
- **Trade-offs / costs:** Features are not linkable or shareable — which matters for a creator-facing product (PROD-2).
- **Status:** `deferred`

### FE-12 — Skip the micro-optimisations
- **Area:** frontend / performance
- **Decision:** No module-level `Map` for the 8-entry feature lookup, no `next/dynamic` for the panels. The genuinely useful halves (dropping a `useCallback` that returned JSX, and a redundant `mounted` guard) **are** done.
- **Why:** Three `.find` calls over arrays of 4/2/2 in a click handler cost nothing measurable, and code-splitting eight small client components adds loading states and a request waterfall for negligible bytes.
- **Status:** `deferred`

### FE-13 — Accessibility and responsiveness as a first-class acceptance gate
- **Area:** frontend
- **Decision:** Labelled form controls, a correct heading order, live regions for async results, a responsive sidebar, and a route-level error boundary (`src/app/error.tsx`).
- **Why:** These were tracked as real defects (`fe-8`, `fe-9`, `fe-7`, `fe-19`), not polish — an unlabelled input and a result region with no live announcement make the product unusable with a screen reader.
- **Status:** `implemented` (f500621)

---

## 8. Dependencies & tooling (DEP)

### DEP-1 — Six pinned backend runtime dependencies, and a written exclusion list
- **Area:** dependencies
- **Decision:** `fastapi==0.168.1`, `uvicorn[standard]==0.58.0`, `pydantic==2.14.4`, `pydantic-settings==2.16.4`, `langchain-core==1.9.5`, `langchain-google-genai==4.6.0`. **Deliberately excluded:** `langchain` (1.7.0 pulls `langgraph>=1.3.2`; nothing here uses agents or graphs), `langchain-community`/`langchain-classic` (only reachable via the `LLMChain` being deleted; community 0.4.2 is 7 months stale), `langchain-chroma` + `chromadb` (RAG-1), `python-dotenv` (pydantic-settings reads `.env` natively), `faiss-cpu` (only imported by the deleted `Model_train_RAG.py`), and the README's `typing` + `sqlite3` pip line (**`sqlite3` has no PyPI distribution — that one command aborts and installs nothing**; `typing` resolves to the dead pre-3.5 backport).
- **Why:** Dropping those four families removes `langgraph`, `onnxruntime`, `sqlalchemy`, `aiohttp` and a pile of native wheels — image size and RAM, both of which are the binding constraint on HOST-1. Exact pins because there is no eval net to catch a regression from a floating minor.
- **Alternatives considered:** Loose ranges (faster security patches, unreviewable drift); keeping `langchain` for familiarity.
- **Trade-offs / costs:** Manual bumps; LCEL-only means no LangGraph if the pipeline ever needs real branching.
- **Status:** `implemented` (7d37164)

### DEP-2 — LangChain 1.x LCEL replaces every legacy import
- **Area:** dependencies / llm
- **Context:** `langchain` 1.x ships only `agents`, `chat_models`, `embeddings`, `mcp`, `messages`, `rate_limiters`, `tools`. There is **no** `langchain.chains`, `.prompts`, `.schema`, `.vectorstores`, `.llms`, `.utilities`, or `.agents.agent_toolkits` — every one of those imports is a hard `ImportError`, not a warning.
- **Decision:** `prompt | llm | StrOutputParser()` replaces `LLMChain`; `.invoke({...})` replaces `.run(...)`; `langchain_core.prompts` / `.documents` replace `langchain.prompts` / `.schema`; `retriever.invoke(q)` replaces the **removed** `get_relevant_documents`.
- **Why:** The current imports do not merely warn, they fail — the backend cannot start on a current LangChain at all.
- **Trade-offs / costs:** Every agent file was rewritten; `text_to_sql.py` (which already used LCEL correctly) served as the template.
- **Status:** `implemented` (68500e5)

### DEP-3 — Ruff for lint and format; strict mypy deferred
- **Area:** tooling
- **Decision:** `[tool.ruff]` line-length 120, `target-version = "py312"`, `select = ["E","W","F","I","B","C4","UP","SIM"]`, `quote-style = "double"`. No `[tool.mypy] strict = true`.
- **Why:** `UP`/`B`/`SIM` catch the modernisation and bug-shaped issues this codebase actually has. Strict mypy on a codebase with essentially no annotations would emit hundreds of errors and stall the work; type hints are modernised by hand in the files being rewritten anyway.
- **Alternatives considered:** flake8 + black + isort (three tools, slower); mypy now (above).
- **Status:** `implemented` (7d37164) / mypy `deferred`
- **How to revisit:** Layer mypy on per-module with `disallow_untyped_defs` once the rewritten files are stable.

### DEP-4 — ESLint 9 flat config via `FlatCompat`, plus Prettier
- **Area:** tooling
- **Decision:** `eslint.config.mjs` wrapping `eslint-config-next` through `FlatCompat`, covering all JS/TS; `.prettierrc.json` + `.prettierignore` with shadcn `ui/` files and `python_backend/` excluded from formatting.
- **Why:** The repo had no lint or format configuration at all, and `ignoreDuringBuilds` meant nothing would have run it anyway (FE-4). `eslint-config-next` is still eslintrc-shaped, hence `FlatCompat`. Excluding generated shadcn files keeps the diff reviewable.
- **Trade-offs / costs:** `FlatCompat` is a compatibility shim to remove once `eslint-config-next` ships flat config natively.
- **Status:** `implemented` (a32f585)

### DEP-5 — `pyproject.toml` lives inside `python_backend/`
- **Area:** tooling / repo
- **Decision:** Backend tool configuration goes in `python_backend/pyproject.toml` (ruff + pytest), not the repo root.
- **Why:** This is the deferred fallback from `struct-2`: the frontend stays at the root (FE-1), so a root `pyproject.toml` would be confusing. `pythonpath = [".."]` in the pytest config is what lets `pytest python_backend/tests` resolve `python_backend.*` imports.
- **Status:** `implemented` (7d37164)

### DEP-6 — Install npm packages through the user's registry mirror, via env var only
- **Area:** tooling / process
- **Context:** **Verified blocker:** the configured registry is a private JFrog mirror and `npm ping` returns 401 (stale saved credentials); `node_modules/` was empty, so every frontend verify command (typecheck, lint, build) was blocked.
- **Decision:** Resolve by `npm login` against that registry, or run with `npm_config_registry=https://registry.npmjs.org npm ci` **for this project only** — an environment variable, so no repo file and no corporate npm configuration is changed.
- **Why:** The project must not commit a registry override into `.npmrc`; that would leak corporate infrastructure into a personal repo and break on Vercel.
- **Trade-offs / costs:** The override must be remembered on every fresh shell; CI needs the public registry explicitly.
- **Status:** `accepted`

### DEP-7 — `package.json` is touched in three waves; review lockfile diffs separately
- **Area:** process / dependencies
- **Decision:** devDeps land in WP2, nothing in WP5, the dependency prune in WP7 — so `package-lock.json` churns more than once, deliberately.
- **Why:** Pruning early was rejected: removing `genkit` before the code that imports it is deleted leaves the intermediate state unbuildable.
- **Trade-offs / costs:** A noisier lockfile history; mitigated by reviewing each lockfile diff as its own commit.
- **Status:** `implemented` (a32f585, then working tree)

---

## 9. Testing, quality & CI (QA)

### QA-1 — Tests mock the LLM at the DI seam; no key, no network
- **Area:** testing
- **Context:** **No Gemini key exists**, so nothing can be verified end to end.
- **Decision:** pytest covers the SQL guard and row cap directly, and the API through `TestClient` with `app.dependency_overrides` substituting fake planners and a `DeterministicFakeEmbedding`-backed index. The suite runs with `--network none`.
- **Why:** This proves wiring, error mapping, redaction and the SQL guard — the things that are *provable* without a key. It is only possible because construction moved into lifespan + `Depends` (BE-3); that is the concrete payoff of that refactor.
- **Alternatives considered:** Recorded cassettes (VCR) against a real key (no key); skipping tests (the repo had none, which is how it got here).
- **Trade-offs / costs:** It proves **nothing** about answer correctness, that the new model id resolves, or that an embedding call succeeds. The first real request after deployment is the actual integration test.
- **Status:** `implemented` (`b442e92`, 2026-12-18 — 8 test modules in `python_backend/tests/`)
- **How to revisit:** With a key, add a tiny smoke suite (one call per endpoint) gated behind an env var, run manually before each deploy.

### QA-2 — Accept an unmeasured change in retrieval and answer quality
- **Area:** testing / risk
- **Context:** Question-only embedding (RAG-2), `k` actually applying (RAG-5), temperature 0 instead of 0.7 (LLM-4), rewritten prompts with delimited input (LLM-8), and a schema context that now carries types and foreign keys (DATA-3) are **all** quality-affecting, with no regression net.
- **Decision:** Accept it, and keep the changes in **one** PR so a single bisect point exists.
- **Why:** The current behaviour is only "known" through a README table nobody can reproduce (QA-3), so there is no baseline to regress against. Spreading the changes across PRs would create several unmeasurable steps instead of one.
- **Trade-offs / costs:** If quality drops, the only remedy is reverting a large commit. Mitigation is to rebuild the eval next.
- **Status:** `accepted` (eyes open)

### QA-3 — Delete the accuracy claim rather than reproduce it; rebuild the eval as its own PR
- **Area:** testing / product
- **Context:** The README advertised 22/51 (43%) correct. The eval behind it holds **10** cases, references tables that do not exist, asks about seasons the DB lacks, and **no `.py` file reads it**. The orphaned `sql_evaluation.py` exists only as committed bytecode.
- **Decision:** Delete `test_cases.json` and remove the accuracy table from the README. Rebuild a reproducible eval — reporting *(% correct, % refused, % confidently wrong)* at a stated coverage — as a separate, subsequent PR.
- **Why:** The 43% is not reproducible, so every "43% → X%" claim is a delta from an unmeasurable baseline. Decompiling the bytecode is more work than rewriting the metrics. And the eval genuinely *should* follow this work, because this work changes retrieval, temperature and every prompt — any number measured today would be stale tomorrow.
- **Alternatives considered:** Keeping the claim with a caveat (still a number nobody can check); rebuilding the eval inside this PR (blocks it, and the metrics would be measured against a moving target).
- **Trade-offs / costs:** The project temporarily has **no** published accuracy number — which is honest, but removes the one thing the product doc praised ("a self-published unflattering accuracy number").
- **Status:** `deferred` (claim removal `accepted`)
- **How to revisit:** Days 31-60 of the product plan: reproducible eval in CI. Publish the **definitions document first** (death overs, averages, impact-player innings, DLS) — without it the gate has no ground truth.

### QA-4 — CI gate: typecheck, lint, build, pytest, secret scan
- **Area:** ci
- **Decision:** `.github/workflows/ci.yml` runs frontend typecheck/lint/build and backend ruff + pytest on `python:3.12-slim`, plus a secret scanner (SEC-7).
- **Why:** The repo had no CI. Every decision above that depends on a check (FE-4's strict build, RAG-7's corpus execution gate, DEP-3's ruff rules) is only real if something runs it on every push.
- **Status:** `accepted` (not yet written — the workflow file does not exist)

*Cross-reference, not a separate decision:* the corpus-SQL execution gate is **RAG-7**, recorded under retrieval because that is primarily where it bites.

---

## 10. Process & repo hygiene (PROC)

### PROC-1 — Plan before execution; planning artifacts are separate from code
- **Area:** process
- **Decision:** Research and planning land in `.team/` (`plan.json`, `findings.json`, `research-*.md`, `research/`) and `docs/`, **before** any implementation. The current data/RAG initiative produces planning artifacts only — no ETL, no changes to `python_backend/` or `src/`.
- **Why:** User process rule. The audit found 100+ defects across a codebase written without one; the cost of planning is visibly lower than the cost of re-doing.
- **Trade-offs / costs:** Planning artifacts go stale; `.team/` is repo clutter if never pruned.
- **Status:** `accepted` (in force)

### PROC-2 — Small local commits, one per coherent change
- **Area:** process
- **Decision:** Commit locally in small chunks with descriptive bodies, as each work package lands. Pushing can come later; local commits are not optional.
- **Why:** User instruction — so the project is traversable and any lost work is recoverable from a nearby commit rather than reconstructed. The branch log shows this working: 9 commits, each one readable.
- **Trade-offs / costs:** Nothing is backed up off-machine until a push happens.
- **Status:** `implemented` (branch `refactor/coding-practices`, 9 commits)

### PROC-3 — Per-repo personal GitHub credential helper
- **Area:** process / security
- **Decision:** `credential.https://github.com.helper` is set **locally for this repo** to `!env -u GITHUB_TOKEN -u GH_TOKEN GH_CONFIG_DIR=$HOME/.config/gh-personal gh auth git-credential`, with `user.email` set to the personal address.
- **Why:** This is a personal project on a work machine. Unsetting the ambient tokens and pointing `gh` at a separate config directory means a push cannot accidentally authenticate as, or attribute to, the work identity.
- **Alternatives considered:** Global config change (would affect work repos); SSH keys (fine too, but `gh` is already installed and authenticated).
- **Trade-offs / costs:** The helper must exist at `$HOME/.config/gh-personal`; a fresh clone needs it re-configured.
- **Status:** `implemented` (local git config)

### PROC-4 — Repo hygiene baseline: `.gitignore`, `.gitattributes`, `.editorconfig`, junk removal
- **Area:** process / repo
- **Decision:** Add all three. Delete from tracking: 22 `.pyc` files (across cpython-38 **and** cpython-312, including one whose source was never committed), `agents/agents.zip` (a 43 KB stale duplicate of the agents), `python_backend/0.6.18` (an empty file created by an unquoted pip version spec), `agents/Model_train_RAG.py` (2,156 lines, imported by nothing), and `job-sweep.py` (an unrelated job-board scraper).
- **Why:** The repo had no `.gitignore` at all — which is how both the bytecode and the API keys got committed. LF everywhere and `*.db binary` stop the two most common diff accidents.
- **Trade-offs / costs:** `Model_train_RAG.py` contained 62 unused RAG examples; they remain in git history if ever wanted.
- **Status:** `implemented` (811fb6e, fd9c5c0)

### PROC-5 — Eight work packages, three waves, frozen interface contracts
- **Area:** process
- **Decision:** Split the refactor into WP1-WP8 across three dependency waves, each with `files_owned`, `acceptance_criteria`, `verify_commands` and a **frozen `interfaces` block** that downstream packages code against.
- **Why:** Two people share one checkout. `files_owned` sets are disjoint within each wave, so edits cannot collide; the frozen interfaces let WP8's tests be written against `create_app`/`dependency_overrides` before WP6 exists.
- **Trade-offs / costs:** Two packages owned by the same person in one wave run sequentially, so the waves are not true parallelism. If an interface must change mid-flight, the block must be updated **and the other owner notified** before any code moves.
- **Status:** `implemented` (WP1-WP6 committed; WP7/WP8 partly in the working tree; CI/README/LICENSE outstanding)

### PROC-6 — Measurement spikes live outside the repo and are labelled as spikes
- **Area:** process
- **Decision:** Throwaway scripts for measurement go under `/tmp/wicketwise-spike/` (and extraction scripts under `/tmp/extract/`), run with `python3 -I`, never committed.
- **Why:** Keeps exploratory code out of the history, and `-I` plus a separate directory means a planted module inside a downloaded archive cannot be imported by a script that reads it.
- **Status:** `accepted` (in force)

### PROC-7 — Treat downloaded data as untrusted; do not re-download
- **Area:** process / data
- **Decision:** `data/raw/cricsheet/2026-12-17/ipl_csv2.zip` (Cricsheet CSV2, ODC-By 1.0 — 1,243 matches, 295,732 deliveries, last match 2026-05-31) and `data/raw/cricsheet/2026-12-17/people.csv` are already on disk. Do not re-fetch. Keep each archive in its own directory, keep scripts elsewhere, and pass paths as arguments.
- **Why:** Re-downloading wastes bandwidth and can silently change the dataset mid-analysis (Cricsheet updates during a season). The isolation rule is the standard untrusted-archive precaution.
- **Status:** `accepted` (in force)

### PROC-8 — Record every architecture decision with its rejected alternatives
- **Area:** process
- **Decision:** `plan.json.architecture_decisions`, `deferred` and `risks` carry not just the choice but the alternatives and the reason each was rejected — and this file consolidates them.
- **Why:** Several decisions here are *deliberately* the less obvious option (sync handlers, no vector DB, an older Gemini model, no layered architecture). Without the reasoning written down, a future contributor will "fix" them and reintroduce the defect — which is exactly how `gemini-1.5-flash` survived a year past retirement.
- **Status:** `implemented` (this document)

---

## 11. Product & business (PROD)

### PROD-1 — Verdict: a strong portfolio and learning project; not a viable business as built
- **Area:** product
- **Decision:** State it in writing: 8/10 as a portfolio artifact, not a venture.
- **Why:** Three facts close the business as scoped — the core feature shipped free five years ago from the incumbent (AskCricinfo, Sep 2021, now JioStar-owned, on the canonical StatsGuru database with 530M-MAU distribution); general assistants with ~1bn users each absorb casual stat lookup; and the one segment with proven willingness to pay, Indian real-money fantasy, was **legislated out** between Aug 2025 and May 2026. Bottom-up TAM is $35-66M/yr *(est.)*, over half behind data rights sold through 2027.
- **Alternatives considered:** Positioning it as a startup anyway (would require believing a free, authoritative, rights-holder-distributed incumbent plus two ~1bn-user assistants leave a consumer gap).
- **Trade-offs / costs:** Deflating; also liberating — it licenses optimising for learning and craft over growth.
- **Status:** `accepted`
- **How to revisit:** Only if a kill test (PROD-6) comes back surprisingly positive, or if AskCricinfo turns out to be quietly deprecated (no announcements in five years — the one risk that cuts in our favour).

### PROD-2 — Beachhead: content creators and small-media stat desks — provisionally
- **Area:** product
- **Decision:** Target creators and small desks first. Mark it **provisional** because nobody has counted the segment.
- **Why:** It is the only segment with a quantifiable cost of being wrong, the one where historical-only data is least disqualifying, unserved by incumbents at the *workflow* level, and its output is distribution.
- **Alternatives considered (and their verdicts):** product teams at cricket apps (expansion — the only path with scale economics); mid-tier journalists (phase 2); grassroots clubs/academies (phase 3, gated on a CricHeroes partnership); casual fans (**kill**); pro teams/broadcasters/betting operators (**kill** — capability and rights walls); real-money fantasy (**kill** — market legislated away).
- **Trade-offs / costs:** The two internal analyses sized the *same* segment at ~4,500 accounts vs "low hundreds", priced it at $19/mo vs ₹2,999/mo, and put the ceiling at $1-3M ARR vs ₹1-3 crore. **Those disagreements matter more than the agreements.**
- **Status:** `proposed`
- **How to revisit:** K5 — hand-count stats-first English-language creator accounts. Below 400 and the segment cannot fund two people even at 60% share.

### PROD-3 — Position as "the cricket stat you can publish", not "ChatGPT for cricket"
- **Area:** product
- **Decision:** Lead with verifiability: return the SQL, the row count and source-match links. **The agent chain already produces all three and throws them away.**
- **Why:** "Ask in English" is no longer a product. Provenance is the only axis where a two-person project can beat both the incumbent and the assistants, and the engineering to expose it is nearly free.
- **Alternatives considered:** Competing on coverage (rights-gated), on UX (shadcn default), or on price (free incumbent).
- **Trade-offs / costs:** The red team's sharpest point stands: **provenance ≠ publishability.** Citation in media comes from a citable authority ("per ESPNcricinfo"), not an auditable derivation, and a creator cannot read a 40-line CTE — so showing SQL may transfer confidence without transferring the ability to catch an error. Likely real behaviour: *discover with WicketWise, verify on StatsGuru, cite Cricinfo.*
- **Status:** `proposed`
- **How to revisit:** K3 — ask 10 creators what goes in their post as the source line. Fewer than 3 naming WicketWise ⇒ it is a free discovery feature; reprice on export/volume and drop the word "publishable".

### PROD-4 — Strategic noes, written down
- **Area:** product
- **Decision:** No live/in-play data. No betting or stakes adjacency. No consumer fan app. No predictive "what-if" claims without backtests. No multi-sport. No pro-team/scouting product.
- **Why:** Each no pays for the yes: narrow scope → affordable human verification → accuracy as the gate → trust as the value prop → corpus as the moat → publishing users as distribution.
- **Trade-offs / costs:** **One unresolved contradiction:** the strategy sells "before the next ball / my 6pm deadline" while forbidding the live data that makes it possible. The *claim* ("first time since 2013") is historical, but the *trigger* is the match that just ended — and a T+24h corpus cannot serve a T+2h job.
- **Status:** `accepted` (with the contradiction flagged, not resolved)
- **How to revisit:** K2 — median Cricsheet publication lag >12h **and** >60% of creator posts landing within 12h of a match ⇒ the beachhead is unreachable as scoped.

### PROD-5 — Monetisation ranking: usage-based API first, prosumer subscription second, ads rejected
- **Area:** product
- **Decision:** (1) Usage-based API / cricket query layer, $0.01-0.05/query with $99/$499/$1,999 tiers — the genuinely empty slot, and the only path with scale economics. (2) Prosumer subscription for creators, $19-36/mo — cheapest to test, via a concierge MVP that simultaneously manufactures the eval corpus. (3) Embedded/white-label widget. (4) Free-to-play engagement partnership — counsel before pitch deck, since facilitating transactions is a cognizable, non-bailable offence under the Act. (5) **Ads on a free fan app — reject**: needs unreachable scale, inference cost scales with non-paying traffic, and it rewards confident answers, inverting the strategy.
- **Why:** Data vendors sell rows, CricViz sells to broadcasters, and LLM APIs have no cricket semantics — nobody occupies "self-serve, between $0 and contact-sales".
- **Trade-offs / costs:** **No accounts, metering, quotas or billing exist** — `src/app/page.tsx`'s "login" is a toast plus a redirect. Neither upstream plan scheduled them: 3-4 unscoped weeks sit between every model here and any revenue. Test (1) and (2) in parallel, both gated on accuracy.
- **Status:** `proposed`
- **How to revisit:** K6 — 0 of 10 named free-to-play teams confirming an *approved* 2027 line ⇒ no venture-scale path there.

### PROD-6 — Four days of kill tests before any further code
- **Area:** product / process
- **Decision:** Run K1-K5 as cheap tests first, **not** the AskCricinfo bake-off that both upstream docs put first.
- **Why:** The bake-off is blocked (Cricinfo returns 403 to all automated access, verified 17 Dec 2026) and it probes a competitor rather than our own value proposition. The named tests: diff Cricsheet file-added dates against match dates for 20 IPL 2026 matches (K2); hand-count creator accounts (K5); ask 10 creators for their source line (K3); hand-express three queries including "Kohli vs left-arm pace, overs 16-20" against 20 Cricsheet matches, counting surviving few-shots (K1); two annotators × 30 questions for agreement (K4). Plus one cheap **upside** test: run 20 queries using *current* team names against the existing DB and count name-only failures — part of the 33% error rate may be string matching, not reasoning.
- **Trade-offs / costs:** Four days not spent building. Cheap relative to a 6-10 week build on an unvalidated premise.
- **Status:** `accepted` (not yet run)

### PROD-7 — Replace the ≥90% accuracy gate with a coverage-capped metric
- **Area:** product / quality
- **Context:** Risk K4. The proposed gate (≥90% correct, ≤2% confidently wrong) sits **above BIRD's top published execution accuracy** (83.40%; 92.96% human) — on a self-authored eval. Worse, refusals have no denominator, so refusing half the questions still reports 90%+, and refusals cluster on exactly the novel multi-hop questions people would pay for.
- **Decision:** Move to "≥85% correct at ≥70% coverage, ≤2% confidently wrong" and put **refusal rate in the headline**.
- **Why:** A metric that can be gamed by silence is not a trust metric.
- **Trade-offs / costs:** A less impressive headline number, and coverage must now be measured too.
- **Status:** `proposed`
- **How to revisit:** K4's own trigger: inter-annotator agreement below 90% on 30 questions ⇒ switch.

### PROD-8 — Build on open data only; word any SLA as pipeline fidelity
- **Area:** product / legal
- **Context:** Risk K7. Cricsheet licenses its *compilation* (ODC-By 1.0 / CC BY 4.0) and disclaims errors; CC BY itself states it "may not give you all of the permissions necessary".
- **Decision:** Scope to open data (Cricsheet), avoiding BCCI/IPL licensing entirely. Never word an SLA as factual accuracy — always as **pipeline fidelity**.
- **Why:** "Zero licensing cost" may be wrong if the licence does not reach the underlying facts, and an accuracy SLA over data you did not collect is an unbounded liability either way.
- **Trade-offs / costs:** No live data, no official feeds — which is also PROD-4's biggest constraint. Attribution is required on every surface.
- **Status:** `accepted`
- **How to revisit:** Counsel on whether the licence reaches the facts, before any paid tier ships.

### PROD-9 — Resolve the "corpus is the moat" vs "publish the benchmark" contradiction by splitting the asset
- **Area:** product
- **Context:** Two strategy statements cannot both hold for one asset: the verified Q/A corpus is named as the only candidate moat, *and* the benchmark is named as the launch artifact.
- **Decision:** Publish 100 questions and hold the rest — or stop calling it a moat.
- **Why:** Publishing the whole corpus hands a competitor the moat; publishing none forfeits the launch artifact and the credibility it buys.
- **Trade-offs / costs:** A partially-published benchmark is less credible than a fully open one, and inviting "run yours on our 100" invites a loss.
- **Status:** `proposed`

### PROD-10 — North star "Verified Answers Published", with pre-committed stop triggers
- **Area:** product / metrics
- **Decision:** North star = answers a paying user copied, exported or API-served that passed verification and were not later corrected. Inputs: % correct at stated coverage; % confidently wrong (≤2%); % shipped with provenance (100%); activation = first *correct, cited* answer within 3 minutes; Jul-Feb off-season WAU measured **separately** (or seasonality flatters every cohort); annual-plan share >60%. **Pre-committed stops:** accuracy plateaus below 75% after six focused weeks; or frontier assistants clear 85% on our own set; or <400 countable creator accounts **and** 0 of 10 approved API budgets. Any one ⇒ open-source the eval corpus and semantic layer and keep this as a portfolio artifact.
- **Why:** Pre-committing the stop condition is what makes it a decision in Q1 2027 rather than a discovery in Q4.
- **Trade-offs / costs:** The north star is unmeasurable until accounts and verification exist (PROD-5) — so it currently guides rather than reports.
- **Status:** `accepted`

### PROD-11 — Do not plan a March 2027 GA; the honest target is IPL 2028
- **Area:** product / planning
- **Decision:** Drop the March 2027 date.
- **Why:** If K1 lands at 6-10 weeks (DATA-5), March 2027 is already impossible, and the definitions document plus the reproducible eval plus accounts/metering are each weeks more. A 15-month runway to IPL 2028 is the schedule the work actually implies.
- **Trade-offs / costs:** Loses the IPL 2027 season as a launch window — the single best distribution moment of the year.
- **Status:** `accepted`

### PROD-12 — The unconditional liability list, independent of any strategy
- **Area:** product / engineering
- **Decision:** Do these regardless of which path is taken: rotate and revoke the committed keys (SEC-2); add `.gitignore` and `requirements.txt` (PROC-4, DEP-1); abstract the model provider (LLM-3); pull or relabel "What-If" as illustrative (LLM-13).
- **Why:** These are liabilities, not roadmap — they are wrong under every possible future, so they do not need the strategy resolved first.
- **Status:** **2 of 4** `implemented` — `.gitignore` + `requirements.txt` (`PROC-4`, `DEP-1`) and the
  provider abstraction (`LLM-3`). **Key rotation (`SEC-2`) and the What-If relabel (`LLM-13`) are both
  still outstanding**, which is 2 of 4 done, not 3.

---

## Open items that are decisions *waiting to be made*

Not counted below — recorded so the data/RAG initiative knows what is genuinely undecided.

**All five have since been answered** by the data/RAG design run (2026-12-18), which is exactly what
this list was written to trigger. The ADR links are the live record; the wording below is left as it
was so the question each ADR answers is still visible.

1. **Per-match CSVs vs the single `all_matches.csv`** for the Cricsheet ETL — no decision exists yet. → **Resolved by [ADR-0002](../adr/0002-combined-csv-for-deliveries-info-files-for-matches.md)**: deliveries from the combined CSV, the match dimension from the per-match `_info.csv` files (both, for different things).
2. **Target schema for the 2008-2026 database**, including the attribute join that restores bowler type and handedness from `people.csv` + a second source (K1 / DATA-5). → **Resolved by [ADR-0003](../adr/0003-model-first-star-schema-derived-semantic-columns.md)** (model-first star schema, derived columns as the semantic layer) and **[ADR-0005](../adr/0005-integer-surrogate-keys-cricsheet-natural-key.md)** (surrogate keys with the Cricsheet id as natural key); the attribute join is re-scoped by **[ADR-0012](../adr/0012-unknown-lookup-row-for-missing-attributes.md)** to 461 of 812 squad players behind an `'Unknown'` row, and the second source stays an **owner decision**.
3. **Whether a prose/definitions document corpus is added alongside the exemplar index** (the additive case noted in RAG-3). → **Resolved by [ADR-0007](../adr/0007-index-only-nl-sql-pairs.md)**: no — only NL→SQL pairs are indexed; glossary, table docs and coverage notes are **stuffed** (and trimmed to ~1,700 tokens once ADR-0013 made tokens the binding limit).
4. **Pipeline idempotency, validation and refresh cadence** for the ETL. → **Resolved by [ADR-0009](../adr/0009-committed-gzip-checksum-reproducibility.md)**: a committed gzip under a checksum contract, four blocking validation axes, a failed validation leaves the previous artifact published, 1–2 refreshes/year.
5. **Whether the ~95 schema-bound few-shots are re-authored, auto-migrated, or regenerated** (RAG-7's gate is the tripwire; the policy is undecided). → **Resolved by [ADR-0007](../adr/0007-index-only-nl-sql-pairs.md)**: re-authored as a 120–180-pair corpus v2 bucketed by intent, with **[ADR-0011](../adr/0011-parity-harness-is-a-regression-detector.md)** setting how the rebuilt answers are judged (regression detector, not acceptance gate).

---

## Counts by area

| Area | Count |
|---|---|
| Hosting & deployment (HOST) | 9 |
| LLM & models (LLM) | 14 |
| RAG & retrieval (RAG) | 7 |
| Data & database (DATA) | 6 |
| Security (SEC) | 7 |
| Backend architecture (BE) | 8 |
| Frontend (FE) | 13 |
| Dependencies & tooling (DEP) | 7 |
| Testing, quality & CI (QA) | 4 |
| Process & repo hygiene (PROC) | 8 |
| Product & business (PROD) | 12 |
| **Total** | **95** |

Status split (mixed entries counted by their leading status; PROD-12 is itemised rather than single-status):
`implemented` **60** · `accepted` 20 · `deferred` 8 · `proposed` 5 · `superseded` 1 · itemised 1 = **95**.

The split used to read `implemented` 52 · `implemented-uncommitted` 8. Those eight were committed on
2026-12-18 (`c03ab83`, `b442e92`) — one day after this snapshot froze — so the column moved, not the
decisions: `HOST-7`, `LLM-5`, `SEC-6`, `FE-3`, `FE-4`, `FE-6`, `FE-7`, `QA-1`.
