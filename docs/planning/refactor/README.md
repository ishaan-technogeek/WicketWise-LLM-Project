# Refactor plan (lead engineer) — WicketWise coding-practices overhaul

Exported from the team's working plan so anyone can pick the work up. The machine-readable original is [plan.json](plan.json); the 125 adversarially-verified audit findings it addresses are in [audit-findings.md](audit-findings.md). Status column reflects the branch `refactor/coding-practices` as of 2026-12-18.

> Orchestrator overrides applied during execution (not in plan.json): backend host is **Render free** (user choice, not Cloud Run); Docker was unavailable locally, so verification ran in a Python 3.14 venv (deploy target stays 3.12); Next.js was pinned to **15.5.29** (15.3.x advisories); Node **24.x LTS** (engines + .nvmrc); WP2 and WP8 were split into npm/non-npm and tests/CI parts.

## Target stack

- **backend_host**: Google Cloud Run, 1 GiB / 1 vCPU, min-instances 0, concurrency 10, region asia-south1. The only genuinely free tier that gives 1 GiB + Docker + scale-to-zero (180,000 vCPU-s + 360,000 GiB-s/month), which matters because the 512 MB free boxes (Render, Koyeb) sit at or under the LangChain + google-genai working set. Requires a billing account (card on file). Fallback 1: Fly.io Free plan, shared-cpu-1x 512 MB at $3.69/mo inside the $5 allowance, auto_stop_machines for scale-to-zero (also needs a card). Fallback 2 if no card anywhere: Render Free, accepting 512 MB, 0.1 CPU and a ~1 minute cold wake. Hugging Face Spaces is DISQUALIFIED - a Docker SDK Space now requires a paid PRO/Team plan; only static Spaces and 2 ZeroGPU Gradio Spaces are free. PythonAnywhere is DISQUALIFIED - whitelist-only outbound networking blocks generativelanguage.googleapis.com.
- **frontend_backend_integration**: Server-side only, via a single typed client. src/lib/backend.ts exports postToBackend(path, body, schema) which reads process.env.BACKEND_URL (unprefixed, so it never enters the client bundle), sends the optional x-api-key header from BACKEND_SHARED_SECRET, applies an AbortSignal.timeout, checks response.ok, and parses the body with a Zod schema before returning. The four 'use server' actions in src/app/actions/ are the only callers; browsers never talk to the backend directly, so CORS needs no configuration in the normal path. CORSMiddleware is still wired from ALLOWED_ORIGINS (CSV, empty by default, never '*') for the direct-call case. All five hardcoded URLs go away: http://localhost:8000/summary x2, http://127.0.0.1:8000/query, http://127.0.0.1:8000/what-if, and the dead http://localhost:5000/answer (python-ai.ts is deleted).
- **frontend_host**: Vercel Hobby. Native 'use server' Server Actions on the Node runtime, 300 s max function duration (comfortably covers a multi-second LLM round trip), 100 GB transfer, no sleep, no card required. Two caveats to record: Vercel ToS section 4 restricts Hobby to personal/non-commercial use, and Hobby teams cannot connect Git-organization repos - the repo is already under a personal account (ishaan-technogeek), so Git integration works. Fallback: Netlify Free, though its 15-credits-per-production-deploy charge against a hard 300-credit cap punishes iteration. Cloudflare Workers is a poor fit (128 MB isolate, 10 ms CPU per invocation).
- **gemini_chat_model**: gemini-3.5-flash - deliberately NOT the newer gemini-3.8-flash / gemini-4-hydrogen. langchain_google_genai keeps an allowlist (_FIXED_SAMPLING_AND_NO_PREFILL_MODELS) of models whose temperature/top_p/top_k it silently strips with a warning, and 3.5-flash-lite, 3.6/3.7/3.8-flash and the gemini-4-* family are all on it. Deterministic SQL generation needs temperature=0 to be honoured, so plain gemini-3.5-flash is the newest model that still accepts it. The currently hardcoded gemini-1.5-flash has been retired since 2025-09-24 and every call 404s; gemini-2.0-flash is not a valid target either (retired 2026-06-01). CONFIRM the exact Developer-API id in AI Studio before merge - aistudio.google.com returns 403 to automated fetchers.
- **gemini_embedding_model**: models/gemini-embedding-001 with output_dimensionality=768 (replaces models/text-embedding-004, which still resolves but retires 2027-04-01). 768 dims keep the cached index JSON around 1 MB for 66 documents, which matters because it lives in /tmp (tmpfs, counted against container RAM) on Cloud Run.
- **python_version**: 3.12, via Docker python:3.12-slim for both build and deploy. Every pinned package requires >=3.11, and 3.12/3.13 are fully in-band. The local machine has only Python 3.14, which is untested across this stack, so ALL backend verification runs inside a container - `docker run --rm -v "$PWD":/w -w /w python:3.12-slim ...`.
- **python_requirements**:
  - fastapi==0.168.1
  - uvicorn[standard]==0.58.0
  - pydantic==2.14.4
  - pydantic-settings==2.16.4
  - langchain-core==1.9.5
  - langchain-google-genai==4.6.0
  - --- requirements-dev.txt ---
  - pytest==9.0.1 (pin to the latest 9.x resolved at authoring time)
  - httpx (required by starlette.testclient)
  - ruff (latest 0.x at authoring time)
  - --- DELIBERATELY EXCLUDED ---
  - langchain (1.7.0 pulls langgraph>=1.3.2; nothing here uses agents or graphs)
  - langchain-community / langchain-classic (only reachable via the legacy LLMChain being deleted; community 0.4.2 is 7 months stale)
  - langchain-chroma + chromadb (replaced by langchain_core InMemoryVectorStore; chromadb has had no release since 2026-05 and drags onnxruntime/sqlalchemy native wheels)
  - python-dotenv (pydantic-settings reads .env natively via model_config env_file)
  - faiss-cpu (only imported by Model_train_RAG.py, which this PR deletes)
  - typing + sqlite3 from the README's pip line (sqlite3 has NO PyPI distribution - that single command aborts and installs nothing; typing resolves to the dead pre-3.5 backport)
- **repo_layout**: Unchanged at the top level: Next.js stays at the repo root (src/, package.json, next.config.ts, tailwind.config.ts, components.json, tsconfig.json), FastAPI stays at python_backend/. New files: root .gitignore, .gitattributes, .editorconfig, .env.example, eslint.config.mjs, .prettierrc.json, .prettierignore, render.yaml, .github/workflows/ci.yml; python_backend/{__init__.py, config.py, errors.py, logging_config.py, db.py, schemas.py, llm.py, index_store.py, schema_context.py, deps.py, pyproject.toml, requirements.txt, requirements-dev.txt, Dockerfile, .dockerignore}, python_backend/agents/__init__.py, python_backend/data/*.json, python_backend/tests/; src/lib/backend.ts, src/app/actions/, src/hooks/use-ai-feature.ts, src/components/{AiFeaturePanel,ChatPanel}.tsx, src/app/error.tsx. Deleted: job-sweep.py, python_backend/0.6.18, python_backend/agents/agents.zip, python_backend/agents/Model_train_RAG.py (2,156 lines, imported by nothing), python_backend/agents/test_cases.json (references five tables that do not exist in the shipped DB), python_backend/schema.txt (OCR'd SQL Server export that does not even execute), python_backend/database.py (replaced by db.py), all 22 tracked .pyc files, src/services/ (both files), src/ai/ (entire Genkit tree), and ~19 unused shadcn components.

## Architecture decisions

1. REPO LAYOUT - keep the Next.js app at the repo root; do NOT move it to frontend/. Vercel's zero-config root is the deploy target, and moving it churns tsconfig paths, components.json, postcss/tailwind config, the Vercel project root setting and every CI path for zero functional gain. struct-2 was verified as a preference, not a defect (its own verifier called the restructure disproportionate).
2. REPO LAYOUT - keep the directory name python_backend/; do NOT rename to backend/. The only benefit is aesthetic. We are already rewriting every import line (absolute imports, struct-1), so the rename is nearly free in code but costs `git log --follow` continuity on 14 files plus a 12 MB binary, in a PR that is already large. python_backend becomes a real Python package (python_backend/__init__.py + python_backend/agents/__init__.py) imported as `python_backend.*`, and the server runs as `uvicorn python_backend.main:app` from the repo root so cwd stops being load-bearing.
3. BACKEND MODULE LAYOUT - flat modules directly under python_backend/ (config.py, errors.py, logging_config.py, db.py, schemas.py, llm.py, index_store.py, schema_context.py, deps.py, main.py), NOT the core/api/services/schemas layer split from the fastapi-templates skill. For 5 routes and ~700 lines of logic the layered tree is indirection without benefit; be-13's own verifier flagged that half of its recommendation as over-engineering and said to keep only the __init__.py + absolute-imports + lifespan/CORS parts.
4. SETTINGS - one pydantic-settings Settings class exposed via `get_settings()` wrapped in functools.lru_cache, NOT a module-level `settings = Settings()` singleton. A module-level instance re-introduces the import-time side effect this PR is removing (sec-14): it would make `import python_backend.main` fail without a key and keep the package untestable. Settings are resolved once in the lifespan handler, which exits with the missing-field list on ValidationError, so boot still fails fast.
5. DROP CHROMA ENTIRELY - replace Chroma with langchain_core.vectorstores.InMemoryVectorStore, persisted with its dump()/load() JSON helpers. 66 documents brute-force-scanned is microseconds, and this deletes chromadb (stale since May 2026, native wheels, onnxruntime/sqlalchemy baggage) from the image - the single biggest win for fitting a free-tier container. The index is built once per container on first use and cached to INDEX_CACHE_DIR (default /tmp/wicketwise-index, writable on Cloud Run), replacing 4 Chroma builds at import plus 2 more per request.
6. EMBED THE QUESTION ONLY - page_content is the natural-language question; SQL and table list move to Document.metadata and are rendered into the prompt after retrieval. Today the question is ~2.5% of the embedded text and the other 97% is near-identical CTE boilerplate (llm-6), so similarity is dominated by SQL shape rather than intent. This is the highest-leverage retrieval change in the PR.
7. DELETE THE GENKIT LAYER OUTRIGHT (justifying the double-LLM removal) - the backend's ResultFormattingAgent already returns finished Gemini-written prose, and generate-summary.ts / head_to_head_analyzer.ts feed that prose back into a second Gemini call as if it were raw statistics, i.e. a paraphrase of a paraphrase that can fabricate numbers. query_answering.ts and what_if_scenarios.ts wrap a single fetch in defineTool/defineFlow with no model involvement at all. Replacing all four with plain 'use server' async functions removes a whole LLM hop, a second API key on the frontend, and genkit + @genkit-ai/googleai (a package that no longer exists under that name) + @genkit-ai/next + genkit-cli + tsx. It also resolves fe-3 (non-async export in a 'use server' file, an SWC build error ignoreBuildErrors cannot suppress), dx-1/fe-8 (src/ai/dev.ts phantom imports), llm-14 (missing promptDir) and fe-23 (always-true disclaimer tools) for free. One LLM owner: the Python backend, which owns the database.
8. WIRE /h2h RATHER THAN DELETE IT - H2HPlanner does real pairwise work the UI has never reached (fe-5/llm-11), and the README advertises the feature. Because both sides change in this one PR, /h2h takes a structured body {entity1, entity2, compare_by} instead of string-splitting a sentence on " vs ", which deletes the brittle separator parsing (be-19/llm-17) instead of regexing around it.
9. DROP needs_chart FROM THE RESPONSE - it is computed by every planner, consumed by nothing, and its row-count branch cannot even fire for /h2h (dict, not list). Charts are out of scope here, so the half-wired signal, _determine_if_chart_needed, src/components/ui/chart.tsx and recharts all go. A future chart feature needs labelled columns anyway, and this PR adds those (llm-10), so nothing is lost.
10. SYNC ENDPOINTS, NOT ASYNC - declare the four handlers `def` so FastAPI runs them in its threadpool. The planners are deep synchronous LangChain + sqlite3 call stacks; porting them to ainvoke plus an async SQLite driver is a rewrite, while deleting the word `async` restores concurrency immediately. Bounded by an explicit timeout on every Gemini client and a global asyncio.Semaphore cap on concurrent pipelines.
11. DEFENCE IN DEPTH ON SQL - mode=ro URI is necessary but NOT sufficient: ATTACH DATABASE still works on a read-only connection (verified in the audit). So three independent layers: (1) read-only URI on an absolute path, (2) conn.set_authorizer allowing only SQLITE_SELECT/SQLITE_READ/SQLITE_FUNCTION and denying ATTACH/PRAGMA outright, (3) a statement guard that requires exactly one statement starting with SELECT or WITH. No sqlglot/sqlparse dependency - sqlite3 already rejects stacked statements, so a prefix check plus the authorizer is the cheap equivalent.
12. EMPTY RESULT IS A VALID ANSWER - delete `if not results: raise sqlite3.Error("No rows returned")`. The dataset stops at 2016, so 'no rows' is a routine outcome; today it burns two extra LLM rewrites and surfaces as 'SQL failed after 3 attempts'. The repair loop retries only genuine sqlite3.Error.
13. PROMPTS AS REAL TEMPLATES - stop f-string-interpolating user text into a string that is then parsed by ChatPromptTemplate. Untrusted input moves out of the system role into a HumanMessage passed as a template variable with explicit data-not-instructions delimiters. This fixes both the brace crash (any `{` in a question 500s all four endpoints) and the prompt-injection path to SQL generation in one change.
14. KEEP THE 12 MB wicketwise.db IN-TREE - no Git LFS. It has exactly one commit and has never been modified, so LFS would add install friction, smudge filters and CI config for no benefit; it ships inside the container image as read-only data, so no paid disk is needed either. Add .gitattributes (*.db binary -diff -merge) and ignore the -wal/-shm/-journal sidecars.
15. STAY ON REACT 18 - the shared feature hook uses an explicit isPending boolean, not useTransition. package-lock pins react 18.3.1, where startTransition does not track work past the first await, so isPending would flip false immediately and never cover the LLM call. The cited rendering-usetransition-loading rule assumes React 19; upgrading React is not this PR.
16. NO /api OR /v1 PREFIX - keep /summary, /h2h, /query, /what-if and add /health. Versioning four routes with a single consumer is churn that buys nothing.
17. TESTS MOCK THE LLM AT THE DI SEAM - no Gemini key is available, so pytest covers the SQL guard and row cap directly, and the API via TestClient with app.dependency_overrides substituting fake planners and a FakeEmbeddings-backed index. This is only possible because construction moves into lifespan + Depends; it is the concrete payoff of be-3/be-16.

## Work packages

| WP | Owner | Wave | Title | Status |
|---|---|---|---|---|
| WP1 | lead | 1 | Backend core: typed settings, error hierarchy, logging, read-only DB layer with SELECT-only guard, Pydantic schemas | Done — 88b8aeb |
| WP2 | junior | 1 | Repo hygiene: .gitignore, junk removal, pinned requirements, ruff/eslint/prettier configs | Done — 811fb6e, 7d37164, fd9c5c0 (repo/Python side); a32f585 (ESLint/Prettier side) |
| WP3 | junior | 1 | Extract the two RAG few-shot corpora from Python literals into versioned JSON data files | Done — 4ca06c1 |
| WP4 | lead | 2 | Agent layer rewrite: LangChain 1.x LCEL, settings-injected clients, cached in-memory RAG index, prompt-injection and SQL-repair fixes | Done — 68500e5 (+ review fixes 20b46bf) |
| WP5 | junior | 2 | Frontend shell: theme, toasts, storage safety, a11y, responsive sidebar, and the shared feature hook/panels | Done — f500621 (+ review fixes 6aac3aa) |
| WP6 | lead | 3 | API surface: lifespan singletons, DI seam, sanitised error handling, CORS, auth hook, Dockerfile | Done — f8cb258 (+ review fixes 20b46bf, ffe33e1) |
| WP7 | lead | 3 | Frontend data flow: env-driven server-side backend client, Genkit removal, /h2h wiring, strict build re-enabled | Done — c03ab83 (+ review fixes 6aac3aa) |
| WP8 | junior | 3 | Pytest suite with the LLM mocked, GitHub Actions CI, README rewrite and LICENSE | PARTIAL — pytest suite done (b442e92, 546 tests); GitHub Actions CI, README rewrite and LICENSE NOT done (see HANDOFF.md) |

### WP1 — Backend core: typed settings, error hierarchy, logging, read-only DB layer with SELECT-only guard, Pydantic schemas

- **Owner:** lead · **Wave:** 1 · **Depends on:** —
- **Status:** Done — 88b8aeb
- **Findings addressed:** sec-1, sec-3, sec-6, sec-9, sec-10, sec-12, sec-15, sec-16, be-5, be-8, be-14, llm-3, llm-9, llm-22, env-1
- **Files owned:** `python_backend/__init__.py`, `python_backend/config.py`, `python_backend/errors.py`, `python_backend/logging_config.py`, `python_backend/db.py`, `python_backend/schemas.py`, `.env.example`

**Tasks**

- Create python_backend/__init__.py so python_backend becomes a real package (no namespace-package accident).
- Write config.py exactly as frozen in interfaces. Do NOT instantiate Settings at module scope - get_settings() only, lru_cache'd.
- Write errors.py with the WicketWiseError hierarchy, each subclass carrying a client-safe message and an http_status.
- Write logging_config.py exposing configure_logging(level) using logging.config.dictConfig, idempotent on repeated calls, plus a request_id contextvar helper that log records can pick up.
- Write db.py: absolute-path read-only URI connection, set_authorizer allowlist, assert_select_only guard, run_select with the LIMIT wrapper + fetchmany(max_rows+1) + cursor.description column capture + truncation flag, a set_progress_handler watchdog enforcing sql_timeout_ms, and list_tables/table_columns using the parameterised pragma_table_info(?) form with an allowlist check.
- Verify by hand inside the container that ATTACH DATABASE is rejected by the authorizer, since mode=ro alone permits it.
- Write schemas.py with the request/response models and the field constraints frozen in interfaces, including a field_validator that strips whitespace and rejects control characters.
- Write .env.example covering both the backend and frontend variable sets with placeholder values only.
- Leave python_backend/database.py and python_backend/agents/** untouched - WP4 owns their removal/rewrite.

**Interfaces / contracts**

FROZEN CONTRACT - every other package codes against this.

python_backend/config.py:
  class Settings(BaseSettings): model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    google_api_key: SecretStr                      # GOOGLE_API_KEY, no default
    db_path: Path = Path(__file__).resolve().parent / 'wicketwise.db'   # WICKETWISE_DB_PATH
    gemini_chat_model: str = 'gemini-3.5-flash'    # GEMINI_CHAT_MODEL
    gemini_embedding_model: str = 'models/gemini-embedding-001'          # GEMINI_EMBEDDING_MODEL
    embedding_dimensions: int = 768                # EMBEDDING_DIMENSIONS
    llm_timeout_s: float = 30.0                    # LLM_TIMEOUT_S
    llm_max_retries: int = 2                       # LLM_MAX_RETRIES
    sql_max_rows: int = 500                        # SQL_MAX_ROWS
    sql_timeout_ms: int = 2000                     # SQL_TIMEOUT_MS
    sql_repair_attempts: int = 2                   # SQL_REPAIR_ATTEMPTS
    rag_k: int = 4                                 # RAG_K
    index_cache_dir: Path = Path('/tmp/wicketwise-index')   # INDEX_CACHE_DIR
    allowed_origins: str = ''                      # ALLOWED_ORIGINS, CSV; .origin_list property splits
    api_shared_secret: SecretStr | None = None     # API_SHARED_SECRET
    log_level: str = 'INFO'                        # LOG_LEVEL
    debug: bool = False                            # DEBUG
    max_concurrent_pipelines: int = 4              # MAX_CONCURRENT_PIPELINES
  def get_settings() -> Settings   # @lru_cache; NOT called at import

python_backend/errors.py:
  WicketWiseError(message: str, *, code: str, http_status: int)
   -> ConfigError(500), SqlGuardError(400,'sql_guard'), SqlGenerationError(502,'sql_generation'),
      SqlExecutionError(502,'sql_execution'), UpstreamLLMError(502,'upstream_llm'),
      SchemaError(500,'schema'), DatabaseUnavailableError(503,'database_unavailable')
  Every raise inside an except uses `raise X(...) from e`.

python_backend/db.py:
  @dataclass(frozen=True) SelectResult: columns: list[str]; rows: list[tuple]; truncated: bool
  def assert_select_only(sql: str) -> str          # returns normalised sql or raises SqlGuardError
  @contextmanager def read_only_connection() -> Iterator[sqlite3.Connection]
  def run_select(conn, sql: str, *, max_rows: int | None = None) -> SelectResult
  def list_tables(conn) -> list[str]
  def table_columns(conn, table: str) -> list[str]   # parameterised: SELECT name FROM pragma_table_info(?)
                                                      # MUST reject any table not in list_tables(conn)

python_backend/schemas.py (exact JSON wire shape):
  QueryRequest:  {query: str}                       # Field(min_length=3, max_length=500), stripped, control chars rejected
  H2HRequest:    {entity1: str, entity2: str, compare_by: 'player'|'team'}   # each Field(min_length=2, max_length=100)
  AnswerResponse:{summary: str, row_count: int, truncated: bool}
  ErrorResponse: {detail: str, code: str, request_id: str}
  HealthResponse:{status: str, database: str, version: str}
  NOTE: needs_chart is REMOVED from the contract.

.env.example sections: '# --- backend (python_backend) ---' then every var above;
'# --- frontend (Next.js, server-side only) ---' then BACKEND_URL=http://127.0.0.1:8000 and BACKEND_SHARED_SECRET=

**Acceptance criteria**

- `import python_backend.config` performs NO I/O and NO network access and does NOT instantiate Settings; get_settings() is lru_cache'd and raises pydantic ValidationError listing every missing field when GOOGLE_API_KEY is absent.
- get_settings().google_api_key is a SecretStr with no default; repr/str of the Settings object never reveals it (verified by asserting 'AIza' not in repr(s) with a dummy key set).
- db.read_only_connection() opens f'file:{absolute_path}?mode=ro' with uri=True, raises DatabaseUnavailableError (not sqlite3.OperationalError) when the file is missing, and NEVER creates an empty database file.
- A set_authorizer callback denies every action except SQLITE_SELECT, SQLITE_READ and SQLITE_FUNCTION; an ATTACH DATABASE attempt raises sqlite3.DatabaseError rather than creating a file (mode=ro alone does not block ATTACH).
- assert_select_only() accepts a single SELECT and a single WITH...SELECT; rejects DROP/DELETE/UPDATE/INSERT/ALTER/CREATE/PRAGMA/ATTACH, any multi-statement string, and empty/whitespace input, raising SqlGuardError.
- run_select() wraps the validated statement as `SELECT * FROM (<sql>) LIMIT ?`, uses fetchmany(max_rows + 1), returns SelectResult(columns, rows, truncated) with columns taken from cursor.description, and sets truncated=True when more than max_rows rows exist.
- run_select() returns an empty rows list WITHOUT raising for a valid query that legitimately matches nothing.
- A progress-handler watchdog aborts any statement exceeding settings.sql_timeout_ms and raises SqlExecutionError.
- All exceptions inherit from WicketWiseError and carry a client-safe .message plus an .http_status; no exception message interpolates generated SQL or raw sqlite text into the client-facing field.
- configure_logging() installs a dictConfig driven by settings.log_level with no handler duplication on repeated calls.
- .env.example documents every backend AND frontend variable with safe placeholder values and contains no real key material.

**Verify commands** (written for Docker; translate to the `.venv` per HANDOFF.md)

```bash
docker run --rm -v "$PWD":/w -w /w python:3.12-slim bash -lc "pip install -q pydantic pydantic-settings ruff && ruff check --line-length 120 --select E,W,F,I,B,UP,SIM python_backend/config.py python_backend/errors.py python_backend/logging_config.py python_backend/db.py python_backend/schemas.py"
docker run --rm -e GOOGLE_API_KEY=dummy -v "$PWD":/w -w /w python:3.12-slim bash -lc "pip install -q pydantic pydantic-settings && python -c \"import python_backend.config as c, python_backend.db as d, python_backend.errors as e, python_backend.schemas as s; print('import clean'); st=c.get_settings(); assert 'AIza' not in repr(st) and 'dummy' not in repr(st), 'secret leaks in repr'; print('secret masked')\""
docker run --rm -e GOOGLE_API_KEY=dummy -v "$PWD":/w -w /w python:3.12-slim bash -lc "pip install -q pydantic pydantic-settings && python -c \"from python_backend.db import assert_select_only, read_only_connection, run_select; from python_backend.errors import SqlGuardError\nfor bad in ['DROP TABLE Player','DELETE FROM Player','PRAGMA table_info(Player)','ATTACH DATABASE \\'/tmp/x.db\\' AS x','SELECT 1; DROP TABLE Player','','   ']:\n    try: assert_select_only(bad); raise AssertionError('accepted: '+bad)\n    except SqlGuardError: pass\nassert_select_only('SELECT 1'); assert_select_only('WITH a AS (SELECT 1) SELECT * FROM a')\nwith read_only_connection() as c:\n    r=run_select(c, 'SELECT Player_Name FROM Player', max_rows=5); assert len(r.rows)==5 and r.truncated and r.columns==['Player_Name'], r\n    z=run_select(c, \\\"SELECT Player_Name FROM Player WHERE Player_Name='nobody-xyz'\\\"); assert z.rows==[] and not z.truncated\n    try: c.execute(\\\"ATTACH DATABASE '/tmp/evil.db' AS evil\\\"); raise AssertionError('ATTACH allowed')\n    except Exception: pass\nprint('sql guard + row cap + empty-result + attach-deny OK')\""
```

### WP2 — Repo hygiene: .gitignore, junk removal, pinned requirements, ruff/eslint/prettier configs

- **Owner:** junior · **Wave:** 1 · **Depends on:** —
- **Status:** Done — 811fb6e, 7d37164, fd9c5c0 (repo/Python side); a32f585 (ESLint/Prettier side)
- **Findings addressed:** sec-2 (junk removal half only), be-11, be-17, be-20, dep-1, hyg-1, hyg-2, hyg-3, hyg-4, hyg-5, hyg-6, lint-1, doc-3, fe-22 (configs only), dead-1
- **Files owned:** `.gitignore`, `.gitattributes`, `.editorconfig`, `python_backend/pyproject.toml`, `python_backend/requirements.txt`, `python_backend/requirements-dev.txt`, `eslint.config.mjs`, `.prettierrc.json`, `.prettierignore`, `package.json`, `package-lock.json`, `job-sweep.py`, `python_backend/0.6.18`, `python_backend/agents/agents.zip`, `python_backend/agents/Model_train_RAG.py`, `python_backend/agents/test_cases.json`, `python_backend/schema.txt`, `python_backend/__pycache__/`, `python_backend/agents/__pycache__/`

**Tasks**

- Create the root .gitignore with the exact pattern list in interfaces, being careful NOT to ignore *.db.
- git rm -r --cached python_backend/__pycache__ python_backend/agents/__pycache__ (22 tracked .pyc files across cpython-38 and cpython-312, including sql_evaluation.cpython-312.pyc whose source was never committed).
- git rm python_backend/agents/agents.zip (43 KB stale snapshot whose text_to_sql.py is 1,805 bytes against 80,258 on disk), python_backend/0.6.18 (zero-byte shell-redirect artifact), job-sweep.py (unrelated job-board scraper that is currently the HEAD commit).
- git rm python_backend/agents/Model_train_RAG.py - 2,156 lines, zero functions or classes, imported by nothing (the only reference is a commented import at dataset_selection.py:15), builds an LLM client at import from a hardcoded key, and its example corpora are drifted duplicates with one list lacking the 'query' key entirely. Confirm `grep -rn Model_train_RAG` finds no live reference before deleting.
- git rm python_backend/agents/test_cases.json (its reference_sql targets batting_stats/bowling_stats/fielding_stats/matches/partnerships - none exist in wicketwise.db - and six of ten cases filter on 2022/2023 against a 2008-2016 dataset) and python_backend/schema.txt (261-line OCR'd SQL Server export that raises 'no such column: Over Id' when executed and is referenced nowhere).
- Add .gitattributes and .editorconfig; run `git add --renormalize .` once to fix the 8 CRLF files (next-env.d.ts, src/ai/dev.ts, three flow files, src/app/providers.tsx and others).
- Write python_backend/requirements.txt with the six runtime pins and requirements-dev.txt with pytest, httpx and ruff. Add a header comment stating Python 3.12 and listing what was deliberately excluded and why.
- Write python_backend/pyproject.toml with both the [tool.ruff] and [tool.pytest.ini_options] sections from interfaces.
- Add eslint (flat config extending next/core-web-vitals plus @typescript-eslint no-unused-vars), .prettierrc.json and .prettierignore; add eslint/prettier to devDependencies only.
- Update package.json: name wicketwise, engines.node >=18.18, lint script `eslint .`, add `format` and `format:check`. Do not touch runtime dependencies.
- Run `npx prettier --write .` as the LAST commit of this package so the formatting churn is isolated and reviewable separately.

**Interfaces / contracts**

python_backend/pyproject.toml must contain BOTH tool sections up front so WP8 only adds test files:
  [tool.ruff] line-length = 120 ; target-version = "py312"
  [tool.ruff.lint] select = ["E","W","F","I","B","C4","UP","SIM"]
  [tool.ruff.format] quote-style = "double"
  [tool.pytest.ini_options] testpaths = ["tests"] ; pythonpath = [".."] ; addopts = "-q"
(pythonpath = [".."] is what lets `pytest python_backend/tests` import python_backend.* from the repo root.)

.gitignore must cover: __pycache__/, *.py[cod], .venv/, venv/, node_modules/, .next/, out/, .env, .env.*, !.env.example, *.db-wal, *.db-shm, *.db-journal, .DS_Store, *.zip, .ruff_cache/, .pytest_cache/, /tmp-index/
NOTE: do NOT add *.db - wicketwise.db must stay tracked, it is the only copy of the dataset.

.gitattributes: `* text=auto eol=lf` and `*.db binary -diff -merge`

DEPENDENCY REMOVAL IS NOT IN THIS PACKAGE. Only ADD devDependencies: eslint, eslint-config-next, @eslint/eslintrc, prettier. WP7 (wave 3) does the single removal pass.

**Acceptance criteria**

- `git ls-files | grep -c '\.pyc$'` returns 0; agents.zip, 0.6.18, job-sweep.py, Model_train_RAG.py, test_cases.json and schema.txt are all absent from `git ls-files`.
- A fresh `touch python_backend/__pycache__/x.pyc && touch .env && git status --short` shows neither file as untracked.
- `git check-attr -a python_backend/wicketwise.db` reports `binary: set`, and .env.example is NOT ignored while .env IS.
- python_backend/requirements.txt contains exactly the six runtime pins from the target stack - no langchain, langchain-community, langchain-classic, chromadb, langchain-chroma, python-dotenv or faiss-cpu.
- `pip install -r python_backend/requirements.txt` succeeds in a clean python:3.12-slim container.
- ruff runs clean on the files it is pointed at using only python_backend/pyproject.toml for configuration, with line-length 120 and select = [E,W,F,I,B,C4,UP,SIM].
- `npx eslint --print-config src/app/layout.tsx` resolves without error (eslint and eslint-config-next are installed and eslint.config.mjs is valid flat config).
- `npx prettier --check .` either passes or lists only files, never crashes on missing config.
- package.json name is "wicketwise", engines.node is ">=18.18", the lint script is `eslint .` (not the Next-15-deprecated `next lint`), and a `format` script exists.
- No runtime dependency is removed in this package - dependency pruning belongs to WP7 so the lockfile churns once.

**Verify commands** (written for Docker; translate to the `.venv` per HANDOFF.md)

```bash
git ls-files | grep -cE '\.pyc$|agents\.zip|0\.6\.18|job-sweep\.py|Model_train_RAG\.py|test_cases\.json|schema\.txt' | grep -qx 0 && echo 'junk gone' || (echo 'JUNK STILL TRACKED'; exit 1)
git ls-files | grep -qx python_backend/wicketwise.db && echo 'dataset still tracked' || (echo 'DATASET LOST'; exit 1)
mkdir -p python_backend/__pycache__ && touch python_backend/__pycache__/probe.pyc .env && test -z "$(git status --porcelain --ignored=no python_backend/__pycache__ .env)" && echo 'gitignore OK' || (echo 'GITIGNORE MISS'; exit 1); rm -f python_backend/__pycache__/probe.pyc .env
git check-attr binary python_backend/wicketwise.db | grep -q 'binary: set' && echo 'gitattributes OK'
docker run --rm -v "$PWD":/w -w /w python:3.12-slim bash -lc "pip install -q -r python_backend/requirements.txt -r python_backend/requirements-dev.txt && pip check && ruff --version && echo 'requirements resolve'"
npm ci && npx eslint --print-config src/app/layout.tsx > /dev/null && npx prettier --check . ; echo "eslint/prettier configs resolve (exit=$?)"
```

### WP3 — Extract the two RAG few-shot corpora from Python literals into versioned JSON data files

- **Owner:** junior · **Wave:** 1 · **Depends on:** —
- **Status:** Done — 4ca06c1
- **Findings addressed:** be-12, llm-15, be-11 (corpus rescue half)
- **Files owned:** `python_backend/data/text_to_sql_examples.json`, `python_backend/data/table_selection_examples.json`

**Tasks**

- Write a throwaway extraction script OUTSIDE the repo (e.g. /tmp/extract/extract.py, run with `python3 -I`) that uses ast.parse - NOT ast.literal_eval on the whole list, which fails because 7 question values are f-strings.
- For each dict element, read the `query`, `tables` and (where present) `sql` values: handle ast.Constant directly, and for ast.JoinedStr concatenate the .value of its Constant parts (verified: all 7 contain no FormattedValue placeholders, so this is exact).
- Emit the two JSON files in the frozen shape with sequential zero-padded ids in source order.
- Validate: 34 and 32 entries respectively; ids unique; no empty question/sql; tables non-empty list of strings.
- Cross-check every table name against `SELECT name FROM sqlite_master WHERE type='table'` on a read-only connection to python_backend/wicketwise.db and report (do not silently fix) any mismatch.
- Execute every extracted sql against a read-only connection and report any that fail to parse or run - this is the first time the corpus has been checked against the real schema.
- Flag the two duplicate questions ('Give a highlight of Sachin Tendulkars career' in the text_to_sql corpus, and any duplicate in the selection corpus) with a duplicate_of field; do not merge them.
- Do NOT delete the Python literals from text_to_sql.py or dataset_selection.py - WP4 removes them when it rewires the loaders, so this package stays a pure additive extraction.

**Interfaces / contracts**

FROZEN JSON SHAPE - WP4's loader and Pydantic model code against this exactly.

python_backend/data/text_to_sql_examples.json:
  {"version": 1,
   "examples": [{"id": "ts-001", "question": "...", "tables": ["Ball_by_Ball", "Player"], "sql": "..."}]}

python_backend/data/table_selection_examples.json:
  {"version": 1,
   "examples": [{"id": "sel-001", "question": "...", "tables": ["Ball_by_Ball", "Player"]}]}

ids are zero-padded sequential in source order (ts-001..ts-034, sel-001..sel-032).
SOURCE OF TRUTH (read-only; do not edit these files here):
  text_to_sql.py lines 16-2009, list `examples_of_tables_sql`, 34 dicts keyed (query, sql, tables)
  dataset_selection.py lines 72-105, list `example_query_table_extracter`, 32 dicts keyed (query, tables)
In both lists `tables` is already a list[str] (NOT a comma-joined string) - copy it through unchanged.
JSON must be written with indent=2, ensure_ascii=False and a trailing newline.

**Acceptance criteria**

- python_backend/data/text_to_sql_examples.json has exactly 34 entries; python_backend/data/table_selection_examples.json has exactly 32 entries.
- Every entry validates against the frozen JSON shape: unique string id, non-empty question, non-empty tables array of strings, and (text_to_sql only) non-empty sql.
- The 7 f-string (ast.JoinedStr) question values at text_to_sql.py lines 1719, 1773, 1827, 1888, 1918, 1948 and 1978 are extracted as plain strings - all 7 contain only Constant parts, so concatenation is exact and lossless.
- Round-trip check passes: for all 34 entries the extracted question and sql are byte-identical to the values ast produces from the source literal (whitespace preserved, no re-indentation, no escaping damage).
- Every table name appearing in any `tables` array exists in wicketwise.db's sqlite_master (case-sensitive) - this catches corpus rot before it reaches a prompt.
- Every `sql` value parses as a single SELECT/WITH statement and executes successfully against a read-only connection to wicketwise.db (this validates the corpus against the real schema for the first time).
- The two known duplicate questions are preserved as distinct ids, with a `duplicate_of` note in the entry rather than being silently merged - deduplication is a retrieval-quality decision for WP4, not a data-extraction one.
- No Python source file is modified by this package; the extraction script is run from outside the repo and is NOT committed.

**Verify commands** (written for Docker; translate to the `.venv` per HANDOFF.md)

```bash
docker run --rm -v "$PWD":/w -w /w python:3.12-slim python -I -c "import json,sqlite3,sys;
ts=json.load(open('python_backend/data/text_to_sql_examples.json')); sel=json.load(open('python_backend/data/table_selection_examples.json'));
assert len(ts['examples'])==34, len(ts['examples']); assert len(sel['examples'])==32, len(sel['examples']);
assert len({e['id'] for e in ts['examples']})==34 and len({e['id'] for e in sel['examples']})==32, 'dup ids';
for e in ts['examples']: assert e['question'].strip() and e['sql'].strip() and isinstance(e['tables'],list) and e['tables'] and all(isinstance(t,str) for t in e['tables']), e['id'];
for e in sel['examples']: assert e['question'].strip() and isinstance(e['tables'],list) and e['tables'], e['id'];
c=sqlite3.connect('file:python_backend/wicketwise.db?mode=ro',uri=True); real={r[0] for r in c.execute(chr(34)+'SELECT name FROM sqlite_master WHERE type=' +chr(34)+chr(34)+'table'+chr(34)+chr(34)+chr(34))};
print('shape + ids OK')"
docker run --rm -v "$PWD":/w -w /w python:3.12-slim python -I -c "import json,sqlite3;
c=sqlite3.connect('file:python_backend/wicketwise.db?mode=ro',uri=True);
real={r[0] for r in c.execute('SELECT name FROM sqlite_master WHERE type=\"table\"')};
bad=[];
for f in ('text_to_sql_examples','table_selection_examples'):
  for e in json.load(open(f'python_backend/data/{f}.json'))['examples']:
    for t in e['tables']:
      if t not in real: bad.append((e['id'],t));
assert not bad, bad; print('all table names exist in wicketwise.db')"
docker run --rm -v "$PWD":/w -w /w python:3.12-slim python -I -c "import json,sqlite3;
c=sqlite3.connect('file:python_backend/wicketwise.db?mode=ro',uri=True); fails=[];
for e in json.load(open('python_backend/data/text_to_sql_examples.json'))['examples']:
  try: c.execute(e['sql']).fetchmany(1)
  except Exception as ex: fails.append((e['id'], str(ex)[:70]));
print('sql exec failures:', fails); assert not fails, fails"
```

### WP4 — Agent layer rewrite: LangChain 1.x LCEL, settings-injected clients, cached in-memory RAG index, prompt-injection and SQL-repair fixes

- **Owner:** lead · **Wave:** 2 · **Depends on:** WP1, WP3
- **Status:** Done — 68500e5 (+ review fixes 20b46bf)
- **Findings addressed:** sec-2, sec-7, sec-8, sec-11, sec-14, sec-16, sec-17, be-1, be-3, be-4, be-6, be-7, be-9, be-10, be-12, be-13, be-15, be-18, llm-1, llm-2, llm-3, llm-4, llm-5, llm-6, llm-7, llm-8, llm-10, llm-14, llm-16, llm-17, llm-19, llm-20, llm-21, struct-1
- **Files owned:** `python_backend/agents/__init__.py`, `python_backend/agents/planner.py`, `python_backend/agents/dataset_selection.py`, `python_backend/agents/schema_cleaning.py`, `python_backend/agents/text_to_sql.py`, `python_backend/agents/sql_debugging.py`, `python_backend/agents/result_formatting.py`, `python_backend/agents/hypothetical_analysis.py`, `python_backend/agents/summary_planner.py`, `python_backend/agents/query_planner.py`, `python_backend/agents/h2h_planner.py`, `python_backend/agents/what_if_planner.py`, `python_backend/llm.py`, `python_backend/index_store.py`, `python_backend/schema_context.py`, `python_backend/examples.py`, `python_backend/database.py`

**Tasks**

- Delete python_backend/database.py (its replacement, db.py, landed in WP1) and add python_backend/agents/__init__.py exporting the public agent classes with __all__.
- Collapse the four Planner definitions into python_backend/agents/planner.py typed `-> PlanResult`, and convert every import in the package to absolute `python_backend.*` form, including the function-local `from database import ...` hidden inside select_dataset.
- Write llm.py as the single construction point for every Gemini client: model ids from settings, temperature=0 for SQL/table-selection/repair, explicit timeout, and max_retries chosen so the client's own retries do not multiply with the repair loop.
- Write examples.py (Pydantic Example model + loaders + to_documents) and delete the 1,994-line `examples_of_tables_sql` literal from text_to_sql.py and the 34-line `example_query_table_extracter` literal from dataset_selection.py. text_to_sql.py should end up around 120 lines.
- Write index_store.py around langchain_core InMemoryVectorStore.dump/load, keyed on embedding model + dimensions, with a __main__ entry so a build step can pre-warm the cache. VERIFY the dump/load signatures against the installed langchain-core 1.9.5 before relying on them.
- Write schema_context.py as the single schema renderer replacing the four duplicated loops, including column types, primary keys and foreign keys from pragma_foreign_key_list (Ball_by_Ball has a real 4-column composite PK and six declared FKs that the current prompt throws away).
- Migrate every agent to LangChain 1.x: langchain_core.prompts, langchain_core.documents.Document, LCEL `prompt | llm | StrOutputParser()` with .invoke({...}), and retriever.invoke() - text_to_sql.py already shows the target form at its generate_sql.
- Fix retrieval: as_retriever(search_kwargs={'k': settings.rag_k}) at all call sites, and actually read rag_k instead of storing it unused.
- Rewrite DatasetSelectionAgent._build_prompt so instructions stay in the system message and the user query is a template VARIABLE inside a HumanMessage wrapped in explicit data-not-instructions delimiters; delete the dead RAG_select_database and create_prompt_with_examples_tableSelection helpers (the former would KeyError on ex['sql'] and carries its own hardcoded key).
- Validate the LLM's table list against db.list_tables() before any pragma call; drop and log unknown names and tables with empty column lists rather than silently emitting `tablename()`.
- Rewrite the SQL repair prompt to return only the corrected statement, replace _strip_markdown with a capturing _extract_sql regex for the first fenced block, run every candidate through assert_select_only, and keep the original SQL as a fallback.
- Delete the `if not results: raise sqlite3.Error("No rows returned")` line so an empty result is a valid answer; retry only on genuine sqlite3.Error.
- Route all execution through db.run_select so the row cap, truncation flag, column capture and timeout watchdog apply, and pass labelled rows (list of dicts) plus row_count to the formatter instead of bare tuples.
- Fix SummaryPlanner to pass the original query to generate_sql with the extracted entity in its own slot, and delete the duplicated base_messages prompt in text_to_sql.py.
- Rewrite H2HPlanner for the structured H2HRequest, keep the two directional passes but tolerate one empty or failing side instead of aborting the whole request, and drop the .lower() that mangles entity names.
- Delete _determine_if_chart_needed and every needs_chart return; drop the unused player_name extraction in what_if_planner and SchemaCleaningAgent._normalize_name; remove the lowercasing in clean_schema that contradicts the few-shot casing.
- Replace all 13 agent print() calls with module loggers (prompts, retrieved examples and generated SQL at DEBUG only), add `from e` to every re-raise, and add Google-style docstrings plus modern type hints (str | None, builtin generics) to the public classes.
- Remove all 12 hardcoded key occurrences and every dead `if not self.api_key` guard; agents receive fully constructed clients, never a key.

**Interfaces / contracts**

FROZEN - WP5/WP6/WP8 code against these.

python_backend/llm.py:
  def chat_model(*, deterministic: bool = True) -> BaseChatModel
      # ChatGoogleGenerativeAI(model=s.gemini_chat_model, api_key=s.google_api_key.get_secret_value(),
      #   temperature=0.0 if deterministic else 0.4, timeout=s.llm_timeout_s, max_retries=s.llm_max_retries)
  def embeddings() -> Embeddings
      # GoogleGenerativeAIEmbeddings(model=s.gemini_embedding_model, api_key=...,
      #   output_dimensionality=s.embedding_dimensions)

python_backend/examples.py:
  class Example(BaseModel): id: str; question: str; tables: list[str]; sql: str | None = None
  def load_text_to_sql_examples() -> list[Example]      # reads data/text_to_sql_examples.json
  def load_table_selection_examples() -> list[Example]  # reads data/table_selection_examples.json
  def to_documents(examples) -> list[Document]
      # page_content = ex.question   (QUESTION ONLY - llm-6)
      # metadata     = {"id":…, "tables": ex.tables, "sql": ex.sql or ""}

python_backend/index_store.py:
  def load_or_build(name: str, docs: list[Document], emb: Embeddings) -> InMemoryVectorStore
      # cache file = settings.index_cache_dir / f"{name}.json"; load() if present else build + dump()
      # cache key includes embedding model id + dimensions so a model change invalidates it
  def build_index_cache() -> None   # __main__ entry so an image build can pre-warm the cache

python_backend/schema_context.py:
  @dataclass SchemaContext: tables: list[str]; render() -> str
  def build_schema_context(conn, tables: Iterable[str]) -> SchemaContext
      # intersects with db.list_tables(conn); drops unknown and empty-column tables;
      # render() emits table(col TYPE, ...) PK/FK lines from pragma_table_info + pragma_foreign_key_list

Agent constructors - NO api_key parameter anywhere:
  DatasetSelectionAgent(llm, vector_store, k)
  TextToSQLAgent(llm, vector_store, k)
  SQLDebuggingAgent(llm, attempts)
  ResultFormattingAgent(llm)
  HypotheticalAnalysisAgent(llm)
  SchemaCleaningAgent()   # stateless

Planner contract (python_backend/agents/planner.py, the ONE definition):
  class Planner(ABC):
      @abstractmethod
      def plan(self, request: Any, conn: sqlite3.Connection) -> PlanResult: ...
  @dataclass(frozen=True) PlanResult: summary: str; row_count: int; truncated: bool
Planners RAISE WicketWiseError subclasses. They NEVER return {"error": ...}.
H2HPlanner.plan takes H2HRequest (entity1, entity2, compare_by) - no " vs " string splitting.
All agents and planners receive their connection by argument; none calls create_connection itself.

**Acceptance criteria**

- `grep -rn AIzaSy python_backend` returns zero hits; all 12 occurrences across the 7 files are gone, and every agent takes its configuration from get_settings() with no api_key constructor parameter and no `if not self.api_key` dead guard.
- `grep -rn 'from langchain\.' python_backend` and `grep -rn 'LLMChain\|get_relevant_documents\|\.run(' python_backend/agents` return zero hits; `grep -rn chromadb\|langchain_chroma python_backend` returns zero hits.
- `grep -rn 'gemini-1.5-flash\|text-embedding-004' python_backend` returns zero hits.
- Importing any agent module performs NO network call and constructs NO LLM client, vector store or DB connection - verified by importing every module with GOOGLE_API_KEY unset and asserting no exception and no socket use.
- A query containing `{Virat Kohli}` and one containing a lone `{` both flow through prompt construction without raising: user text is passed as a template variable in a HumanMessage, never f-string-interpolated into a template that ChatPromptTemplate then parses.
- The table list returned by the LLM is intersected with list_tables(conn); unknown names are dropped and logged, never passed to table_columns(), and a table whose column list comes back empty is excluded rather than rendered as `tablename()`.
- SQLDebuggingAgent's repair prompt demands the corrected statement only; _extract_sql() pulls the first fenced ```sql block with a capturing regex (not by deleting fence markers), and a canned prose+fence reply yields only the statement - asserted by a unit test fed a recorded reply.
- Every candidate statement from both generation and repair passes through assert_select_only() before execution; the original SQL is retained as a fallback when a repair candidate fails the guard.
- An empty result set returns normally with rows=[] and is never fed back into the repair loop; the loop retries only genuine sqlite3.Error, at most settings.sql_repair_attempts times.
- Results reach the formatter as labelled rows (list of dicts built from SelectResult.columns), not bare tuples, and the prompt receives row_count plus at most settings.sql_max_rows rows with an explicit truncation note.
- Retrieval uses as_retriever(search_kwargs={'k': settings.rag_k}) and retriever.invoke(q); a test asserts len(retrieved) == rag_k, proving the previously-ignored k now applies.
- Document.page_content is the question ONLY; sql and tables live in Document.metadata and are rendered into the prompt after retrieval.
- The index is built at most once per process: a second load_or_build() call for the same name hits the dump/load cache and issues zero embedding calls (asserted with a counting fake embeddings object).
- Exactly one Planner ABC exists (python_backend/agents/planner.py, typed `-> dict[str, Any]`); the three copy-pasted classes in summary_planner, h2h_planner and query_planner are gone and all four planners import it.
- All four planners share ONE schema-context helper and ONE injected connection; the four hand-built `f"{tbl}({cols})"` loops are replaced, schema context includes column types and foreign keys from pragma_foreign_key_list, and SchemaCleaningAgent's lowercasing (which contradicted the few-shot casing) is removed.
- Planners RAISE typed WicketWiseError subclasses and never `return {"error": str(e)}`; no planner returns an HTTP-200-shaped error dict.
- `grep -rn 'print(' python_backend/agents` returns zero hits; prompts, retrieved examples and generated SQL are logged at DEBUG only.
- SummaryPlanner passes the ORIGINAL user query to generate_sql (the extracted entity fills a separate slot), so role/intent signals reach retrieval instead of being discarded.
- Every ChatGoogleGenerativeAI is built by the single llm.chat_model() factory with temperature=0 for SQL/table-selection/repair, an explicit timeout, and max_retries aligned so the client retry and the app repair loop do not multiply.

**Verify commands** (written for Docker; translate to the `.venv` per HANDOFF.md)

```bash
docker run --rm -v "$PWD":/w -w /w python:3.12-slim bash -lc "pip install -q -r python_backend/requirements.txt ruff && ruff check python_backend && ruff format --check python_backend"
bash -c 'for p in AIzaSy "from langchain\." LLMChain get_relevant_documents chromadb langchain_chroma gemini-1.5-flash text-embedding-004 needs_chart "print("; do if grep -rqn "$p" python_backend --include="*.py"; then echo "LEFTOVER: $p"; grep -rn "$p" python_backend --include="*.py" | head -3; exit 1; fi; done; echo "all legacy patterns gone"'
docker run --rm -v "$PWD":/w -w /w python:3.12-slim bash -lc "pip install -q -r python_backend/requirements.txt && python -c \"import socket; socket.socket=lambda *a,**k:(_ for _ in ()).throw(AssertionError('network at import!'))\nimport importlib\nfor m in ['planner','dataset_selection','schema_cleaning','text_to_sql','sql_debugging','result_formatting','hypothetical_analysis','summary_planner','query_planner','h2h_planner','what_if_planner']:\n    importlib.import_module('python_backend.agents.'+m)\nimport python_backend.llm, python_backend.examples, python_backend.index_store, python_backend.schema_context\nprint('imports are side-effect free with no key set')\""
docker run --rm -e GOOGLE_API_KEY=dummy -v "$PWD":/w -w /w python:3.12-slim bash -lc "pip install -q -r python_backend/requirements.txt && python -c \"from python_backend.examples import load_text_to_sql_examples, load_table_selection_examples, to_documents\nts=load_text_to_sql_examples(); sel=load_table_selection_examples()\nassert len(ts)==34 and len(sel)==32\nd=to_documents(ts)[0]\nassert 'SQL:' not in d.page_content and 'sql' in d.metadata and d.metadata['sql'], 'question-only embedding violated'\nprint('corpus loads; question-only page_content OK')\""
docker run --rm -e GOOGLE_API_KEY=dummy -v "$PWD":/w -w /w python:3.12-slim bash -lc "pip install -q -r python_backend/requirements.txt && python -c \"from langchain_core.embeddings import DeterministicFakeEmbedding\nfrom python_backend.examples import load_text_to_sql_examples, to_documents\nfrom python_backend.index_store import load_or_build\nclass Counting(DeterministicFakeEmbedding):\n    calls=0\n    def embed_documents(self, texts):\n        type(self).calls+=1; return super().embed_documents(texts)\ne=Counting(size=8); docs=to_documents(load_text_to_sql_examples())\nload_or_build('probe', docs, e); first=Counting.calls\nload_or_build('probe', docs, e)\nassert Counting.calls==first, 'index rebuilt on second call'\nprint('index cached; embeddings called once:', first)\""
```

### WP5 — Frontend shell: theme, toasts, storage safety, a11y, responsive sidebar, and the shared feature hook/panels

- **Owner:** junior · **Wave:** 2 · **Depends on:** WP2
- **Status:** Done — f500621 (+ review fixes 6aac3aa)
- **Findings addressed:** fe-1 (toaster not mounted), fe-2 (localStorage schema), fe-4 (dark mode), fe-7 (mobile sidebar), fe-8 (accessible names), fe-9 (headings/live regions), fe-11 (profile dialog), fe-12 (dashboard localStorage), fe-13 (PastInsights JSON.parse), fe-14 (context memoisation), fe-15 (logout history), fe-17 (icon prop/isActive), fe-18 (fonts), fe-19 (metadata/boundaries), fe-20 (dispatch nits), fe-21 (unused ui), fe-24 (render nits), cfg-1
- **Files owned:** `src/app/layout.tsx`, `src/app/providers.tsx`, `src/app/page.tsx`, `src/app/error.tsx`, `src/app/globals.css`, `src/app/dashboard/page.tsx`, `src/contexts/dashboard-context.tsx`, `src/components/PastInsights.tsx`, `src/components/PastQueries.tsx`, `src/components/AboutUs.tsx`, `src/components/ContactUs.tsx`, `src/components/AiFeaturePanel.tsx`, `src/components/ChatPanel.tsx`, `src/components/ui/`, `src/hooks/use-ai-feature.ts`, `src/hooks/use-toast.ts`, `src/hooks/use-mobile.tsx`, `src/lib/utils.ts`, `tailwind.config.ts`

**Tasks**

- Pass attribute="class" defaultTheme="system" enableSystem disableTransitionOnChange to ThemeProvider in providers.tsx, add suppressHydrationWarning to <html>, delete the unused ThemeProvider import in layout.tsx, and make the toggle branch on resolvedTheme.
- Mount <Toaster /> once inside Providers, then confirm with the backend stopped that each feature's error toast is actually visible.
- Rewrite DashboardProvider: initialise to [], hydrate in a mount effect, guard every storage call and JSON.parse with try/catch plus an Array.isArray check, version the keys, skip the first write so an empty initial state cannot clobber stored data, wrap addInsight/addQuery in useCallback and the context value in useMemo, and expose clearHistory() for logout.
- Add src/app/error.tsx as a route error boundary with a reset action.
- Restore the metadata export in layout.tsx and delete the dead Metadata import.
- Build use-ai-feature.ts, AiFeaturePanel.tsx and ChatPanel.tsx exactly as frozen in interfaces, with an explicit isPending boolean rather than useTransition.
- Accessibility sweep: give every control an id + <Label htmlFor> (sr-only where needed) across the login form, summary textarea, both chat inputs, both entity inputs and the compare-by Select; make CardTitle able to render a heading element and fix the h1-to-h3 jump; add role="log" aria-live="polite" to transcripts and aria-live to result regions.
- Responsive fix: render <SidebarTrigger className="md:hidden" /> in the header, change the header offset to left-0 md:left-64, drop the hand-written `fixed top-0 left-0 w-64` className on <Sidebar> that fights the component's own positioning (it is destructured away on mobile anyway), and remove the empty SidebarFooter.
- Remove `icon={item.icon}` from all three sidebar loops and add isActive plus aria-current={selected ? 'page' : undefined}.
- Replace the hand-rolled profile overlay with Radix <Dialog>/<DialogContent>/<DialogTitle> and reset tempProfile from profile on open.
- Simplify PastInsights: render insight.result as text with whitespace-pre-wrap for every type and delete the comparison JSON.parse branch plus the unreachable StatCard and its IplStats import (WP7 deletes src/services, so leaving the import would break the build).
- Drop the redundant outer `mounted` guard around ThemeToggle, replace the useCallback-returning-JSX with a small FeaturePanel component, and have logout call clearHistory() before navigating.
- Reconcile fonts (wire the next/font variables into tailwind fontFamily or delete the unused imports and the body Arial override) and either define --chart-* in :root or remove them together with chart.tsx.
- Delete the unused shadcn components listed in the acceptance criteria, keeping separator, sheet, skeleton and tooltip because sidebar.tsx imports them. Change no runtime dependency - WP7 prunes package.json once.

**Interfaces / contracts**

FROZEN - WP7 wires the four feature components onto these.

src/hooks/use-ai-feature.ts:
  export type ActionResult<T> = { ok: true; data: T } | { ok: false; message: string };
  export function useAiFeature<TIn, TOut>(opts: {
    action: (input: TIn) => Promise<ActionResult<TOut>>;
    onSuccess?: (data: TOut, input: TIn) => void;
  }): {
    run: (input: TIn) => Promise<void>;   // never throws; failures land in `error` and a toast
    isPending: boolean;                   // plain useState boolean, NOT useTransition (React 18)
    error: string | null;
    data: TOut | null;
    reset: () => void;
  }
  Behaviour: sets isPending true for the whole await; on ok:false sets error AND fires a destructive
  toast; clears error at the start of each run; resets data before a new run so a stale result can
  never be saved under new inputs.

src/components/AiFeaturePanel.tsx:
  export function AiFeaturePanel(props: { title: string; children: React.ReactNode;
    isPending: boolean; result?: string | null; onSave?: () => void; saveLabel?: string }): JSX.Element
  Renders a Card with a real heading, aria-busy={isPending} on the submit area, the result inside an
  aria-live="polite" region with className="whitespace-pre-wrap", and the Save button only when a
  genuine result (not an error string) is present.

src/components/ChatPanel.tsx:
  export type ChatMessage = { sender: 'user' | 'ai'; text: string };
  export function ChatPanel(props: { title: string; messages: ChatMessage[]; placeholder: string;
    submitLabel: string; isPending: boolean; onSubmit: (text: string) => void;
    footnote?: string }): JSX.Element
  Owns the input state, labels it with an sr-only <Label htmlFor>, carries role="log"
  aria-live="polite", auto-scrolls to a bottom sentinel on messages.length, disables submit while
  pending, and does NOT clear the input when the parent reports failure.

src/lib/utils.ts: export function getErrorMessage(e: unknown): string  // narrowing helper, no `any`

Storage keys owned here: 'wicketwise:insights:v1', 'wicketwise:queries:v1'.

**Acceptance criteria**

- Toggling the theme adds/removes class="dark" on <html> (not data-theme), the .dark palette visibly applies, <html> carries suppressHydrationWarning, and the toggle branches on resolvedTheme so the first click is not a no-op under enableSystem.
- <Toaster /> is mounted exactly once (inside Providers); with the backend stopped, every feature's error toast is visibly rendered - this is currently a total feedback blackout across five callers.
- DashboardProvider initialises state to [] and hydrates from localStorage in a mount effect; every getItem/setItem/JSON.parse is wrapped in try/catch with an Array.isArray shape check falling back to []; keys are versioned (wicketwise:insights:v1, wicketwise:queries:v1); a stored literal `null` or truncated JSON no longer white-screens the dashboard.
- src/app/error.tsx exists and renders a recoverable error UI with a reset action.
- layout.tsx exports `metadata = { title: 'WicketWise', description: ... }` (the export was commented out in BOTH files with a misleading 'moved to page.tsx' note) and the unused Metadata and ThemeProvider imports are gone.
- Every form control has a programmatic accessible name: an id paired with <Label htmlFor> from @/components/ui/label (sr-only where the design wants placeholder-only), covering the four login inputs, the summary textarea, both chat inputs, the two entity inputs and the compare-by Select trigger.
- Panel titles render as real headings (CardTitle accepts a heading element via asChild or an `as` prop), the dashboard header title is an <h1>, and the orphan <h3> under Summary is fixed so heading order no longer jumps h1 to h3.
- Both chat transcripts carry role="log" aria-live="polite", and the result regions are aria-live="polite".
- On a 375px viewport the sidebar is reachable: <SidebarTrigger className="md:hidden" /> is rendered in the header and the header offset is responsive (left-0 md:left-64) instead of a fixed left-64 that leaves ~119px of header on a phone.
- The three sidebar loops no longer pass the unsupported `icon` prop (it was being spread onto the DOM button as a function value) and DO pass isActive plus aria-current for the selected feature.
- The profile modal uses Radix <Dialog> from the already-installed ui/dialog.tsx with proper dialog semantics, focus trap and Esc handling, and tempProfile is reset from profile when it opens so Cancel actually discards.
- useAiFeature and the two shared panels exist and match the frozen contract, using an explicit isPending boolean (NOT useTransition - react is pinned at 18.3.1 where startTransition does not track past the first await).
- The three stale globals.css/tailwind font paths are reconciled: either the next/font variables are wired into tailwind fontFamily or the unused font imports are dropped, so the app no longer downloads three families and renders Arial; --chart-* variables are either defined in :root or removed with chart.tsx.
- Unused shadcn components with no importer outside ui/ are deleted (accordion, alert, alert-dialog, badge, calendar, chart, checkbox, form, menubar, popover, progress, radio-group, scroll-area, slider, switch, table, tabs) while separator, sheet, skeleton and tooltip are KEPT because sidebar.tsx consumes them.
- No file under src/services/, src/ai/ or the four feature components is modified by this package.

**Verify commands** (written for Docker; translate to the `.venv` per HANDOFF.md)

```bash
npm ci && npm run typecheck
npx eslint src/app src/components src/contexts src/hooks src/lib
bash -c 'grep -rqn "<Toaster" src/app && echo "Toaster mounted" || (echo "TOASTER MISSING"; exit 1)'
bash -c 'grep -qn "attribute=\"class\"" src/app/providers.tsx src/app/layout.tsx && grep -qn suppressHydrationWarning src/app/layout.tsx && echo "dark mode wired" || (echo "DARK MODE NOT WIRED"; exit 1)'
bash -c 'if grep -rn "icon={item.icon}" src/app/dashboard/page.tsx; then echo "UNSUPPORTED icon PROP REMAINS"; exit 1; fi; grep -q "SidebarTrigger" src/app/dashboard/page.tsx || { echo "NO MOBILE TRIGGER"; exit 1; }; echo "sidebar fixes present"'
bash -c 'if grep -rn "JSON.parse" src/components/PastInsights.tsx; then echo "PARSE BRANCH REMAINS"; exit 1; fi; grep -rqn "useTransition" src/hooks/use-ai-feature.ts && { echo "useTransition used on React 18"; exit 1; }; echo "hook + PastInsights OK"'
npm run build
```

### WP6 — API surface: lifespan singletons, DI seam, sanitised error handling, CORS, auth hook, Dockerfile

- **Owner:** lead · **Wave:** 3 · **Depends on:** WP1, WP4
- **Status:** Done — f8cb258 (+ review fixes 20b46bf, ffe33e1)
- **Findings addressed:** sec-3, sec-4, sec-5, sec-12, sec-13, sec-14, be-2, be-3, be-8, be-13, be-19, llm-12, fe-4 (server-action exposure)
- **Files owned:** `python_backend/main.py`, `python_backend/deps.py`, `python_backend/Dockerfile`, `python_backend/.dockerignore`, `render.yaml`

**Tasks**

- Write deps.py with the AppState container, the Depends providers, the optional constant-time x-api-key check and the read-only connection dependency - this is the dependency_overrides seam WP8's tests need.
- Rewrite main.py as a create_app() factory with an asynccontextmanager lifespan that resolves settings, calls configure_logging, verifies the database file and expected tables, builds embeddings and BOTH vector stores exactly once through index_store.load_or_build, constructs the agents and the four planners, and stores them on app.state - replacing ten module-scope agent constructions that currently embed ~132 documents before the first request.
- Delete the six unused module-level placeholder agents that no endpoint references and whose only effect was paying two extra startup vector-store builds.
- Exit non-zero with the missing-field list when settings validation fails at startup, so a missing key is a boot failure rather than a mid-request 500.
- Replace `FastAPI(debug=True)` with debug=settings.debug plus title/version, and gate /docs and /openapi.json on debug.
- Convert the four handlers to plain `def`, add response_model=AnswerResponse and a responses={} error map, and wrap each planner call in the concurrency semaphore.
- Add request-id middleware (X-Request-ID response header, contextvar for logging) and register exactly two exception handlers: one for WicketWiseError mapping code/status, one catch-all that logs with logger.exception and returns a generic sanitised body. Confirm no response body can contain generated SQL or str(e).
- Add CORSMiddleware driven by settings.origin_list with allow_credentials=False and explicit methods, defaulting to no origins since the normal path is server-side only.
- Write the Dockerfile per the frozen contract (python:3.12-slim, non-root, ${PORT}, uvicorn python_backend.main:app) and a .dockerignore excluding __pycache__, *.pyc, *.md, .git and .env while KEEPING wicketwise.db in the image as read-only data.
- Add render.yaml as the documented fallback deployment (runtime docker, plan free, dockerfilePath ./python_backend/Dockerfile, healthCheckPath /health, GOOGLE_API_KEY with sync:false so it is never committed).
- Smoke-test the built image with a dummy key and no network to prove nothing calls Gemini at import or startup.

**Interfaces / contracts**

FROZEN - WP7 calls these paths; WP8 tests against this seam.

Routes (unchanged paths, no /api or /v1 prefix):
  GET  /health   -> 200 HealthResponse
  POST /summary  <- QueryRequest -> 200 AnswerResponse
  POST /query    <- QueryRequest -> 200 AnswerResponse
  POST /what-if  <- QueryRequest -> 200 AnswerResponse
  POST /h2h      <- H2HRequest   -> 200 AnswerResponse
  Errors: 400 sql_guard | 401 unauthorized | 422 validation | 502 upstream_llm/sql_generation/
          sql_execution | 503 database_unavailable | 500 internal, body ErrorResponse.
  The legacy GET / is kept returning {"message": "Backend is running"} for compatibility.

python_backend/deps.py (the test seam - WP8 overrides these):
  @dataclass AppState: planners: dict[str, Planner]; semaphore: asyncio.Semaphore
  def get_app_state(request: Request) -> AppState            # reads request.app.state.wicketwise
  def get_planner(name: str) -> Callable[..., Planner]       # Depends factory
  def require_api_key(x_api_key: Annotated[str | None, Header()] = None) -> None
       # no-op when settings.api_shared_secret is None; else constant-time compare, 401 on mismatch
  def get_connection() -> Iterator[sqlite3.Connection]        # wraps db.read_only_connection

python_backend/main.py:
  def create_app() -> FastAPI          # app factory; `app = create_app()` at module scope
  @asynccontextmanager lifespan(app)   # resolves settings, configures logging, verifies the DB and
                                       # expected tables, builds embeddings + both vector stores ONCE
                                       # via index_store.load_or_build, constructs the agents and the
                                       # four planners, stores them on app.state.wicketwise
  Handlers are `def` (threadpool) and acquire the semaphore around planner.plan.

Dockerfile contract: FROM python:3.12-slim, non-root uid 1000, ENV PORT=8080,
  CMD exec uvicorn python_backend.main:app --host 0.0.0.0 --port ${PORT} --workers 1
  Build context is python_backend/ but the app is imported as a package, so COPY must place the
  tree at /app/python_backend (e.g. WORKDIR /app, COPY --chown=user . ./python_backend).
  ${PORT} covers Cloud Run, Render and Fly without per-platform edits.

**Acceptance criteria**

- `python -c "import python_backend.main"` succeeds with GOOGLE_API_KEY set and makes NO network call and NO embedding call - all heavy construction happens in lifespan, not at import.
- `uvicorn python_backend.main:app` starts from the REPO ROOT (cwd is no longer load-bearing); `GET /health` returns {"status":"ok","database":"ok","version":...} and fails closed with 503 if the expected tables are missing.
- Startup with GOOGLE_API_KEY unset exits non-zero with a readable message naming the missing field, instead of surfacing a 500 from the Google SDK mid-request.
- FastAPI is constructed with debug=settings.debug (default False) and a title/version; /docs and /openapi.json are disabled when debug is False.
- All four handlers are plain `def` (threadpool), declare response_model=AnswerResponse and a responses={...} error map, and are wrapped by an asyncio.Semaphore capping concurrent pipelines at settings.max_concurrent_pipelines.
- A single registered exception handler maps WicketWiseError subclasses to their http_status and returns {"detail", "code", "request_id"}; one catch-all handler logs with logger.exception plus the request id and returns a generic 500 body. No response body anywhere contains str(e), generated SQL, a schema fragment or an upstream error body.
- An unhandled error returns the SAME sanitised shape in both debug and non-debug mode, while the traceback appears only in the logs.
- A failed request NEVER returns HTTP 200 - the three planners' old `return {"error": str(e)}` path is gone, so success and failure are distinguishable by status code.
- Each response carries an X-Request-ID header matching the request_id in any error body, and that id appears in the correlated log lines.
- CORSMiddleware is configured from settings.origin_list with allow_credentials=False and explicit methods; allow_origins is never ['*'] and is empty by default.
- When API_SHARED_SECRET is set, requests without a matching x-api-key get 401; when unset, the dependency is a no-op so local development needs no secret.
- A request with query="" or a 5,000-character query is rejected with 422 BEFORE any agent runs or any LLM call is made.
- `docker build -f python_backend/Dockerfile python_backend` succeeds and the resulting image runs as a non-root user, binds 0.0.0.0:${PORT}, includes wicketwise.db, and excludes __pycache__ and *.md per .dockerignore.
- The image starts and answers GET /health with a dummy key and no outbound network access, proving no import-time or startup-time LLM call.

**Verify commands** (written for Docker; translate to the `.venv` per HANDOFF.md)

```bash
docker run --rm -v "$PWD":/w -w /w python:3.12-slim bash -lc "pip install -q -r python_backend/requirements.txt ruff && ruff check python_backend && python -c \"import socket; socket.socket=lambda *a,**k:(_ for _ in ()).throw(AssertionError('network at import'))\nimport python_backend.main as m; assert hasattr(m,'create_app') and hasattr(m,'app'); print('main imports with no network')\""
docker run --rm -v "$PWD":/w -w /w python:3.12-slim bash -lc "pip install -q -r python_backend/requirements.txt && python -c \"import python_backend.main\" 2>&1 | tail -3; echo 'expect a clear missing GOOGLE_API_KEY message only at startup, not import'
docker build -t wicketwise-api -f python_backend/Dockerfile python_backend
bash -c 'id=$(docker run -d --rm -e GOOGLE_API_KEY=dummy -p 8099:8080 wicketwise-api); for i in $(seq 1 30); do sleep 1; curl -fsS http://127.0.0.1:8099/health && break; done; echo; curl -fsS -X POST http://127.0.0.1:8099/query -H "content-type: application/json" -d "{\"query\":\"\"}" -o /tmp/r.json -w "empty-query status=%{http_code}\n"; cat /tmp/r.json; echo; curl -s -X POST http://127.0.0.1:8099/query -H "content-type: application/json" -d "{\"query\":\"who scored most runs\"}" | head -c 400; echo; docker logs $id | tail -20; docker stop $id'
bash -c 'docker run --rm --entrypoint sh wicketwise-api -c "id -u; test -f /app/python_backend/wicketwise.db && echo db-present; find /app -name __pycache__ -o -name \"*.pyc\" | head" '
bash -c 'if grep -rn "str(e)" python_backend/main.py; then echo "RAW EXCEPTION IN RESPONSE"; exit 1; fi; grep -q "debug=" python_backend/main.py && ! grep -q "debug = True" python_backend/main.py && echo "debug from settings"'
```

### WP7 — Frontend data flow: env-driven server-side backend client, Genkit removal, /h2h wiring, strict build re-enabled

- **Owner:** lead · **Wave:** 3 · **Depends on:** WP5, WP6
- **Status:** Done — c03ab83 (+ review fixes 6aac3aa)
- **Findings addressed:** fe-1 (triple LLM pass), fe-2 (duplicate POST), fe-3 (use server non-async export), fe-5 (h2h never called), fe-6 (IplStats fiction), fe-7 (hardcoded URLs), fe-8 (dev.ts phantom imports), fe-10 (ignoreBuildErrors), fe-14 (action error redaction), fe-15 (no pending state), fe-16 (dead python-ai service), fe-17 (unused deps), fe-18 (frontend key), fe-21 (double user message), fe-22 (any in catch), fe-23 (always-true tool), fe-6 (shared hook dedup), fe-19 (GenerateSummary guard), llm-11, be-8 (frontend contract drift), dep-2, dx-1
- **Files owned:** `src/lib/backend.ts`, `src/app/actions/`, `src/components/GenerateSummary.tsx`, `src/components/HeadToHeadAnalyzer.tsx`, `src/components/QueryAnswering.tsx`, `src/components/WhatIfScenarios.tsx`, `src/services/`, `src/ai/`, `next.config.ts`, `package.json`, `package-lock.json`

**Tasks**

- Write src/lib/backend.ts with 'server-only', the env-driven BACKEND_URL, the optional shared-secret header, an AbortSignal timeout, a res.ok check and Zod parsing of the response body.
- Write the four server actions in src/app/actions/ exporting ONLY async functions, each returning ActionResult so error text crosses the boundary as data rather than being redacted to a digest in production.
- Delete src/ai/ entirely (ai-instance.ts, dev.ts and all four flows) and both files in src/services/. This removes the redundant second Gemini pass over prose the backend already wrote, the phantom generate-player-stats/generate-team-stats imports, the non-existent promptDir, both always-true needsDisclaimer tools, the fictional IplStats type and the dead :5000/answer service.
- Rewrite the four feature components onto WP5's hook and panels: inputs plus one useAiFeature call each, no local try/catch/toast, no duplicate request, no stale-result save.
- Point head-to-head at POST /h2h with the structured body so H2HPlanner is finally reachable, replacing two independent /summary calls stitched together by an LLM.
- Fix the single-call invariant in the summary path - the old flow awaited getPlayerStats twice per branch, doubling the slowest pipeline in the app.
- Add the prompt.trim() guard to GenerateSummary and keep errors in a separate state from results so Save cannot persist an error string.
- Fix the duplicate user turn in WhatIfScenarios (line 29 re-appends the message already appended at line 24).
- Replace every `catch (e: any)` with `catch (e: unknown)` plus getErrorMessage from src/lib/utils.ts.
- Remove typescript.ignoreBuildErrors and eslint.ignoreDuringBuilds from next.config.ts, then fix whatever `npm run typecheck`, `npm run lint` and `npm run build` surface until all three pass clean - sequence this AFTER WP5 so the icon-prop and dev.ts errors are already gone.
- Prune package.json in one pass (genkit stack, firebase, both TanStack packages, patch-package, recharts, date-fns, react-day-picker, react-hook-form, @hookform/resolvers) and remove the genkit:dev/genkit:watch scripts; keep zod. Regenerate package-lock.json in the same commit.
- Verify the built client bundle contains no backend URL and that no GOOGLE_API_KEY is needed by the frontend any more.

**Interfaces / contracts**

FROZEN.

src/lib/backend.ts  (server-only; never imported by a client component):
  import 'server-only';
  const BACKEND_URL = process.env.BACKEND_URL ?? 'http://127.0.0.1:8000';   // NOT NEXT_PUBLIC_
  export const answerSchema = z.object({ summary: z.string(), row_count: z.number(), truncated: z.boolean() });
  export type AnswerPayload = z.infer<typeof answerSchema>;
  export async function postToBackend<T>(path: string, body: unknown, schema: z.ZodType<T>): Promise<T>
      // adds x-api-key from BACKEND_SHARED_SECRET when set, AbortSignal.timeout(60_000),
      // checks res.ok, reads {detail, code} from an error body, throws BackendError(message, code, status)

src/app/actions/ ('use server'; ONLY async function exports - no const initialised from a call,
                 which is the SWC error ignoreBuildErrors cannot suppress):
  summary.ts      export async function generateSummary(input: { entityName: string })
  h2h.ts          export async function analyzeHeadToHead(input: { entity1: string; entity2: string; compareBy: 'player' | 'team' })
  query.ts        export async function answerQuery(input: { query: string })
  what-if.ts      export async function analyzeWhatIf(input: { scenario: string })
  Every one returns Promise<ActionResult<{ summary: string }>> (the type from src/hooks/use-ai-feature.ts),
  catching BackendError and returning { ok: false, message } so the text survives production redaction.

Endpoint map:
  generateSummary    -> POST /summary  { query: entityName }
  answerQuery        -> POST /query    { query }
  analyzeWhatIf      -> POST /what-if  { query: scenario }
  analyzeHeadToHead  -> POST /h2h      { entity1, entity2, compare_by: compareBy }

Components consume ONLY useAiFeature + AiFeaturePanel + ChatPanel from WP5 - no component performs
its own fetch, try/catch/toast or pending bookkeeping.

**Acceptance criteria**

- `grep -rn 'localhost:8000\|127.0.0.1:8000\|localhost:5000' src` returns zero hits; every call goes through postToBackend reading process.env.BACKEND_URL.
- BACKEND_URL is read ONLY in server-side modules and is NOT prefixed NEXT_PUBLIC_, so the backend origin never reaches the client bundle - verified by grepping .next/static for the URL after a build.
- src/ai/ (entire Genkit tree, 6 files), src/services/ipl.ts and src/services/python-ai.ts are deleted; `grep -rn 'genkit\|@genkit-ai\|getPlayerStats\|getTeamStats\|answerQueryFromPython' src` returns zero hits.
- The fictional IplStats type is gone; the backend response is parsed at the fetch boundary with a Zod schema matching AnswerResponse, and response.ok is checked so a non-2xx can no longer be silently summarised as if it were data.
- The 2x duplicate POST per summary is gone - each action issues exactly ONE backend request per invocation, asserted by counting requests in the backend log for one click.
- The head-to-head feature calls POST /h2h with {entity1, entity2, compare_by}; H2HPlanner is reachable from the UI for the first time and the old double /summary call is gone.
- Actions return ActionResult<T> discriminated unions and never throw across the server/client boundary, so error text survives Next's production Server Action redaction instead of degrading to an opaque digest.
- All four feature components are reduced to inputs plus useAiFeature/AiFeaturePanel/ChatPanel; their submit buttons disable while pending; a failed request preserves the user's typed input; and the save handler can no longer persist an error string as a genuine insight.
- GenerateSummary guards on prompt.trim() before calling, and errors live in a separate error state from the result so the Save button cannot appear over an error message.
- WhatIfScenarios appends the user turn exactly once (the transcript no longer renders user/user/ai).
- Every `catch (e: any)` is replaced with `catch (e: unknown)` plus getErrorMessage, and `let stats1: any, stats2: any` is gone with the Genkit flow.
- next.config.ts no longer sets typescript.ignoreBuildErrors or eslint.ignoreDuringBuilds, and `npm run typecheck`, `npm run lint` and `npm run build` all pass with those escapes removed - this is the gate that proves the previously-masked errors are genuinely fixed.
- package.json drops genkit, @genkit-ai/googleai, @genkit-ai/next, genkit-cli, tsx, firebase, @tanstack-query-firebase/react, @tanstack/react-query, patch-package, recharts, date-fns, react-day-picker, react-hook-form and @hookform/resolvers; the genkit:dev and genkit:watch scripts are removed; zod is KEPT for boundary parsing; the lockfile is regenerated in a single commit.
- No GOOGLE_API_KEY is required by the frontend any more - the backend is the sole LLM caller.

**Verify commands** (written for Docker; translate to the `.venv` per HANDOFF.md)

```bash
bash -c 'for p in "localhost:8000" "127.0.0.1:8000" "localhost:5000" "@genkit-ai" "from .genkit." getPlayerStats getTeamStats answerQueryFromPython IplStats NEXT_PUBLIC_BACKEND; do if grep -rqn "$p" src; then echo "LEFTOVER: $p"; grep -rn "$p" src | head -3; exit 1; fi; done; test ! -d src/ai && test ! -d src/services && echo "genkit + services removed, no hardcoded URLs"'
bash -c 'if grep -qn "ignoreBuildErrors\|ignoreDuringBuilds" next.config.ts; then echo "BUILD ESCAPES STILL PRESENT"; exit 1; fi; echo "strict build re-enabled"'
npm ci && npm run typecheck && npm run lint && npm run build
bash -c 'if grep -rn "BACKEND_URL" .next/static 2>/dev/null | head -1; then echo "BACKEND URL LEAKED TO CLIENT BUNDLE"; exit 1; fi; echo "backend url is server-only"'
bash -c 'grep -rn "export const .*=.*Flow\|export const .*= ai\." src/app/actions || true; grep -rln "use server" src/app/actions | while read f; do grep -qn "export async function" "$f" || { echo "NON-ASYNC EXPORT IN $f"; exit 1; }; done; echo "use server files export only async functions"'
bash -c 'node -e "const p=require(\"./package.json\");const bad=[\"genkit\",\"@genkit-ai/googleai\",\"@genkit-ai/next\",\"genkit-cli\",\"firebase\",\"@tanstack/react-query\",\"@tanstack-query-firebase/react\",\"patch-package\",\"recharts\",\"date-fns\",\"react-day-picker\",\"react-hook-form\",\"@hookform/resolvers\"].filter(d=>({...p.dependencies,...p.devDependencies})[d]);if(bad.length){console.error(\"STILL PRESENT:\",bad);process.exit(1)}if(!p.dependencies.zod){console.error(\"zod removed but needed\");process.exit(1)}console.log(\"dependency prune OK\")"'
bash -c 'id=$(docker run -d --rm -e GOOGLE_API_KEY=dummy -p 8098:8080 wicketwise-api); sleep 8; BACKEND_URL=http://127.0.0.1:8098 npm run build >/dev/null && echo "frontend builds against containerised backend"; docker logs $id | grep -c "POST /summary" || true; docker stop $id'
```

### WP8 — Pytest suite with the LLM mocked, GitHub Actions CI, README rewrite and LICENSE

- **Owner:** junior · **Wave:** 3 · **Depends on:** WP1, WP2, WP4, WP6, WP7
- **Status:** PARTIAL — pytest suite done (b442e92, 546 tests); GitHub Actions CI, README rewrite and LICENSE NOT done (see HANDOFF.md)
- **Findings addressed:** be-16, be-5 (regression test), be-4 (regression test), be-6 (regression test), sec-11 (regression test), sec-3 (leak test), sec-5 (validation test), be-9 (retrieval test), test-1, ci-1, doc-1, doc-2, doc-4, llm-13 (claim removal)
- **Files owned:** `python_backend/tests/`, `.github/workflows/ci.yml`, `README.md`, `LICENSE`

**Tasks**

- Create python_backend/tests/ with the conftest.py fixtures frozen in interfaces - no test may touch the network or need a real key.
- Write test_sql_guard.py covering every accept/reject case in the acceptance criteria, including that ATTACH is denied by the authorizer on a mode=ro connection (mode=ro alone does not block it).
- Write test_db_limits.py for the row cap, truncation flag, column capture and - most importantly - that a query matching nothing returns rows=[] without raising.
- Write test_sql_repair.py feeding a recorded prose-plus-fenced-block LLM reply through _extract_sql and asserting only the statement survives and passes the guard.
- Write test_prompts.py sending `{`, `}`, `{{` and `{Virat Kohli}` through prompt construction for both the table-selection and text-to-SQL paths, asserting no raise.
- Write test_retrieval.py asserting the retriever returns exactly settings.rag_k documents with a fake embedding.
- Write test_api.py using TestClient plus dependency_overrides: happy path for all four routes, the full status-code mapping for each typed error, the 422 validation cases proving no planner ran, the 401/200 auth cases, and a leak assertion that no error body contains 'AIza', a SELECT/FROM fragment or sqlite text.
- Add .github/workflows/ci.yml with independent python 3.12 and node 20 jobs, a gitleaks secret scan plus an AIzaSy grep guard, and a docker build step for python_backend/Dockerfile.
- Rewrite README.md end to end: fix the clone URL to WicketWise-LLM-Project, close all four unterminated code fences, finish the truncated Steps section, document the two-process dev setup with ports 9002 and 8000, use `pip install -r python_backend/requirements.txt` and `uvicorn python_backend.main:app` from the repo root, and add the `cp .env.example .env` step.
- Document every environment variable in a table, noting that GOOGLE_API_KEY is backend-only now, and add a deployment section covering Cloud Run (with the gcloud run deploy command and --set-secrets) plus the Render and Fly fallbacks.
- Add a LICENSE (MIT) and a short data-license note naming the Kaggle source (harsha547/ipldatabase) and its redistribution terms, since a 12 MB derived database is being redistributed with no stated terms today.
- Replace or delete the three frozen static shields.io badges and remove the 51-query accuracy table, replacing it with an explicit note that the evaluation is not currently reproducible from the repo and that rebuilding the harness is tracked separately.
- Execute every command in the finished README verbatim in a clean container/checkout and fix anything that does not work - the current README's single install command aborts because `pip install sqlite3` has no PyPI distribution.

**Interfaces / contracts**

python_backend/tests/conftest.py provides the shared fixtures every test uses:
  fake_chat_model()   -> a langchain_core FakeListChatModel / GenericFakeChatModel returning scripted replies
  fake_embeddings()   -> DeterministicFakeEmbedding(size=8), zero network
  tmp_db(tmp_path)    -> a small SQLite file with a Player table, used for guard and row-cap tests
  ro_conn(tmp_db)     -> db.read_only_connection pointed at tmp_db via WICKETWISE_DB_PATH monkeypatch
  client(app)         -> starlette TestClient over create_app() with app.dependency_overrides
                         replacing get_planner/get_app_state with fakes, so no lifespan LLM build runs
  env(monkeypatch)    -> sets GOOGLE_API_KEY=dummy and clears the settings lru_cache between tests

Test layout (one file per concern):
  tests/test_sql_guard.py       assert_select_only + authorizer + ATTACH denial
  tests/test_db_limits.py       row cap, truncation flag, columns, empty-result-is-not-an-error
  tests/test_sql_repair.py      _extract_sql over a recorded prose+fence reply
  tests/test_prompts.py         brace-containing queries do not raise
  tests/test_retrieval.py       len(retrieved) == rag_k
  tests/test_api.py             four routes, status-code mapping, 422 validation, 401 auth, leak check

CI jobs: `python` (3.12) and `node` (20) run independently; both must pass. Secret scan and
docker build run in the python job.

**Acceptance criteria**

- `pytest python_backend/tests` passes inside python:3.12-slim with NO Gemini key and NO network access - every LLM and embedding call is mocked.
- SQL-guard tests cover: single SELECT accepted, WITH...SELECT accepted, DROP/DELETE/UPDATE/INSERT/ALTER/CREATE/PRAGMA/ATTACH each rejected, multi-statement rejected, empty/whitespace rejected, and ATTACH blocked by the authorizer even on a mode=ro connection.
- Row-cap tests assert truncated=True with exactly max_rows rows returned when more exist, truncated=False at the boundary, columns populated from cursor.description, and that an empty result returns rows=[] WITHOUT raising (the regression that used to cost two LLM rewrites and a 500).
- A repair-loop test feeds a recorded prose-plus-fenced-block reply through _extract_sql and asserts only the statement comes back and that it then passes assert_select_only.
- A prompt-robustness test sends queries containing `{`, `}`, `{{` and `{Virat Kohli}` through prompt construction and asserts no raise - this is the crash that currently 500s all four endpoints.
- API tests use TestClient with app.dependency_overrides substituting fake planners: each of the four routes returns 200 and an AnswerResponse-shaped body on success; a planner raising SqlGuardError yields 400, UpstreamLLMError 502, DatabaseUnavailableError 503, and an unexpected exception 500 with a generic body.
- A leak test asserts that for every error path the response body contains no 'AIza', no SELECT/FROM fragment and no sqlite error text, and that the body keys are exactly {detail, code, request_id}.
- A validation test asserts query="", query="  " and a 5,000-character query all return 422 and that no planner was invoked (fake planner call count stays 0).
- An auth test asserts 401 without x-api-key when API_SHARED_SECRET is set and 200 when unset.
- A retrieval test asserts len(retrieved) == settings.rag_k using a fake embedding, proving the previously-ignored k now applies.
- CI runs on push and pull_request with two independent jobs: a Python job (pip install -r requirements.txt -r requirements-dev.txt, ruff check, ruff format --check, pytest) on python 3.12, and a Node job (npm ci, typecheck, lint, build) on node 20.
- CI includes a gitleaks (or equivalent) secret-scan step that fails on an AIza-prefixed literal, plus a grep guard failing the build if 'AIzaSy' reappears anywhere in the tree.
- CI includes `docker build -f python_backend/Dockerfile python_backend` so the deployable artifact is proven on every PR.
- The README is rewritten and every command in it is executed verbatim and shown to work: correct clone URL (WicketWise-LLM-Project, not wicketwise), all code fences closed, a complete numbered Steps section, the two-process dev setup with the real ports (frontend 9002, backend 8000), `pip install -r python_backend/requirements.txt`, `uvicorn python_backend.main:app` run from the repo root, and `cp .env.example .env`.
- The README documents every environment variable, states that GOOGLE_API_KEY is required by the BACKEND ONLY, adds a LICENSE plus a note on the Kaggle dataset's redistribution terms, and replaces or removes the three stale static shields.io badges.
- The README no longer publishes the 51-query 22/12/17 accuracy table, since no eval harness exists to reproduce it and this PR changes retrieval, temperature and prompts; it is replaced by an explicit 'evaluation not yet reproducible' note.

**Verify commands** (written for Docker; translate to the `.venv` per HANDOFF.md)

```bash
docker run --rm --network none -v "$PWD":/w -w /w python:3.12-slim bash -lc "pip install -q --no-index --find-links /tmp/wheels -r python_backend/requirements.txt 2>/dev/null || pip install -q -r python_backend/requirements.txt -r python_backend/requirements-dev.txt; pytest python_backend/tests -q"
docker run --rm -v "$PWD":/w -w /w python:3.12-slim bash -lc "pip install -q -r python_backend/requirements.txt -r python_backend/requirements-dev.txt && ruff check python_backend && ruff format --check python_backend && pytest python_backend/tests -q --tb=short"
bash -c 'grep -c "^\`\`\`" README.md | awk "{ if (\$1 % 2 != 0) { print \"UNCLOSED FENCE COUNT: \" \$1; exit 1 } else print \"fences balanced: \" \$1 }"'
bash -c 'grep -qn "WicketWise-LLM-Project" README.md && ! grep -qn "github.com/ishaan-technogeek/wicketwise.git" README.md && ! grep -qn "pip install langchain langchain_google_genai typing fastapi pydantic sqlite3" README.md && echo "README install/clone fixed" || (echo "README STILL WRONG"; exit 1)'
bash -c 'if grep -rn "AIzaSy" . --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.next; then echo "KEY LITERAL PRESENT"; exit 1; fi; echo "no key literals in worktree"'
npm ci && npm run typecheck && npm run lint && npm run build
docker build -t wicketwise-api -f python_backend/Dockerfile python_backend && echo 'deployable image builds'
```

## Deferred (intentionally not in this refactor)

- GIT HISTORY PURGE of the leaked key (sec-2) - the key is in history from commit 8eee9a7 through HEAD, and a PR cannot remove it. The real remediation is ROTATION, which the repo owner must do in Google AI Studio out-of-band before this PR merges; also check Cloud billing/quota for abuse and restrict the new key to the Generative Language API. A filter-repo/BFG rewrite is a separate, coordinated operation (it invalidates every clone and fork) and is explicitly out of scope here. CI gains a secret scanner so it cannot recur.
- FULL AUTH AND RATE LIMITING (sec-4) - this PR ships an optional shared-secret header, a concurrency semaphore, per-request input caps and (added in the frontend review) a 10-per-minute per-client throttle inside requestSummary in src/app/actions/shared.ts. JWT/session auth, per-key rate limiting, a global daily LLM budget and background jobs with job ids are deferred because the verifier flagged the full recommendation as heavy for this project. CORRECTION to the original rationale: 'all callers are server-side Next.js actions' does NOT make the pipeline unreachable - a Server Action IS a public POST endpoint, so anyone who loads the deployed site can replay it, and the frontend holds the backend's shared secret, which makes it an open proxy to the LLM. The in-memory throttle is a speed bump, not auth: it is per instance and keyed on the platform's forwarded-for header. The simulated client-side login at src/app/page.tsx stays simulated and the README must say so explicitly, including that the four analysis endpoints are open.
- EVAL HARNESS REBUILD (llm-13, test-1) - test_cases.json is deleted rather than rewritten, and the README's 51-query 22/12/17 accuracy table is removed rather than reproduced. The orphaned sql_evaluation.py exists only as committed bytecode; decompiling it is more work than rewriting the metrics. Rebuilding an eval against the real schema and re-measuring is its own PR - and it genuinely should follow this one, because this PR changes retrieval (question-only embedding), temperature (0.7 to 0) and every prompt, so any number measured today would be stale.
- WHAT-IF REDESIGN (llm-18) - the counterfactual path keeps its current single-query shape. Decomposing it into a factual baseline plus an explicit projection step with stated assumptions, and adding hypothetical few-shot examples to a corpus that currently contains none, is product work rather than engineering hygiene. This PR only stops it crashing, stops it leaking internals, and deletes the unused player_name parse.
- needs_chart AND THE CHART FEATURE (fe-13, llm-18) - the flag is removed from the response and recharts plus ui/chart.tsx are deleted rather than wired up. Building real charts needs labelled series the UI can plot; this PR adds column labels to the backend result so that work is unblocked, but the chart UI itself is not in scope.
- MARKDOWN RENDERING (fe-12) - result surfaces get className="whitespace-pre-wrap" as the stopgap. Adding react-markdown + remark-gfm + a sanitiser for model output is more dependency and XSS surface than this PR should take on while it is simultaneously deleting the frontend LLM stack.
- ROUTE-SEGMENT REFACTOR OF THE DASHBOARD (fe-19) - feature selection stays a useState rather than becoming /dashboard/summary, /dashboard/h2h etc. It would make features linkable, but it is a structural rewrite of a 274-line page for no correctness gain, and the a11y/responsive/pending defects in that file are all fixed without it.
- MOVING THE FRONTEND TO frontend/ (struct-2) - explicitly rejected, see architecture decisions. The deferred fallback from that finding (pyproject.toml inside the Python tree) IS implemented.
- GIT LFS FOR wicketwise.db (hyg-5) - explicitly rejected. One commit, never modified; LFS would add install friction and CI config for nothing. .gitattributes marks it binary and the sidecar files are ignored.
- STRICT MYPY (be-18) - ruff with UP/B/SIM is enabled; `[tool.mypy] strict = true` on a codebase with essentially no annotations would emit hundreds of errors and stall the PR. Type hints are modernised by hand in the files being rewritten anyway; mypy can be layered on later.
- REACT 19 UPGRADE (fe-5) - staying on the pinned react 18.3.1. The shared hook therefore uses an explicit isPending boolean rather than useTransition, which does not track work past the first await on React 18. Upgrading React (which Next 15.3.2 would prefer) is its own PR with its own regression surface.
- MICRO-OPTIMISATIONS (fe-20, fe-24d) - no module-level Map for the 8-entry feature lookup and no next/dynamic for the panels. Three .find calls over arrays of 4/2/2 on a click handler cost nothing measurable, and code-splitting eight small client components adds loading states and a waterfall for negligible bytes. The genuinely useful halves (dropping the pointless useCallback-returning-JSX and the redundant mounted guard) ARE done in WP5.
- H2H asyncio.gather (llm-17) - the two directional passes stay sequential; they are made failure-tolerant so one empty side no longer discards the half that worked, but parallelising them is polish on a path that was unreachable until this PR.
- LANGSMITH TRACING (llm-20) - structured logging with a request id and DEBUG-level prompt/SQL capture is implemented; wiring LangSmith callbacks plus token and cost accounting is optional observability for a project with no production traffic.
- MIGRATING TO THE GEMINI INTERACTIONS API - Google now promotes Interactions over generateContent, but langchain-google-genai 4.6.0 already insulates the app from that transition, so there is nothing to do here.

## Risks recorded by the lead

- BLOCKER, VERIFIED LOCALLY - `npm ci` cannot run on this machine. The configured registry is a private JFrog mirror (https://centraluhg.jfrog.io/artifactory/api/npm/tdp-bootcamp-npm-vir/) and `npm ping` fails with 401 (saved credentials out of date); node_modules/ is empty. Every frontend verify command (typecheck, lint, build) is blocked until this is resolved by `npm login` against that registry, or by running with `npm_config_registry=https://registry.npmjs.org npm ci` for this project only (an env var, so no repo file and no corporate config is changed). Resolve this BEFORE starting WP2, which is the first package that needs node_modules.
- BLOCKER, VERIFIED LOCALLY - the Docker daemon is not running (CLI 29.6.1 present, `docker info` fails). Since local Python is 3.14 only and the whole stack requires >=3.11 with 3.12 as the tested target, EVERY backend verify command in this plan runs through `docker run python:3.12-slim`. Start Docker Desktop before WP1.
- NO GEMINI KEY IS AVAILABLE, so nothing is verified end to end. The entire test suite mocks the LLM at the DI seam, which proves wiring, error mapping and the SQL guard, but NOT that answers are correct, that the new model id resolves, or that an embedding call succeeds. The first real request after deployment is the actual integration test - mitigate by exercising /health and one query per endpoint against a staging Cloud Run revision before announcing anything.
- MODEL IDS ARE RESEARCH-DERIVED, NOT VERIFIED. gemini-3.5-flash and models/gemini-embedding-001 come from the Vertex lifecycle table and the cookbook; aistudio.google.com returns 403 to automated clients, so the exact Developer-API id could not be confirmed programmatically. Confirm both in AI Studio before merge. The choice of 3.5-flash over the newer 3.8-flash/gemini-4-hydrogen is deliberate (temperature is silently stripped on those), so do not 'upgrade' it without re-checking langchain_google_genai's fixed-sampling allowlist - deterministic SQL depends on temperature=0 being honoured.
- InMemoryVectorStore.dump()/load() IS LOad-BEARING AND UNVERIFIED. The entire decision to drop chromadb rests on these helpers existing with the expected signatures in langchain-core 1.9.5. WP4 must confirm them against the installed package in its first hour; if they differ, the fallback is to serialise the embedding vectors manually to JSON and reconstruct via add_embeddings - still far cheaper than re-adding chromadb.
- RETRIEVAL AND ANSWER QUALITY WILL CHANGE IN UNMEASURED WAYS. Question-only embedding, k actually applying (4 instead of the silently-defaulted 4 but now intentional), temperature 0 instead of 0.7, rewritten prompts with delimited user input, and a schema context that now carries types and foreign keys are all quality-affecting. With no eval harness there is no regression net. This is an accepted trade: the current behaviour is only 'known' through a README table nobody can reproduce. Keep the changes in one PR so a single bisect point exists, and rebuild the eval next.
- DELETING THE GENKIT LAYER IS A ONE-WAY DOOR for frontend AI. If the team later wants client-side model calls they must re-add a plugin - and note @genkit-ai/googleai no longer exists under that name (it is now @genkit-ai/google-genai), so the current pin is already dead. This is the right call now because the backend owns the database and already returns prose, but it should be a conscious product decision, not a silent cleanup.
- CLOUD RUN REQUIRES A BILLING ACCOUNT (card on file) even for the free tier. If the owner will not add a card, fall back to Render Free and accept 512 MB with 0.1 CPU and a ~1 minute cold wake - which is near the estimated 300-700 MB working set, so OOM is a live possibility. Dropping chromadb is what makes 512 MB plausible at all; if Render OOMs, the next option is Fly.io (also card-gated).
- VERCEL HOBBY IS CONTRACTUALLY NON-COMMERCIAL (ToS section 4). Fine for a portfolio demo, not fine if WicketWise is ever monetised or used by an employer. Worth stating in the README so nobody discovers it later.
- SAME-WAVE PACKAGES SHARE ONE CHECKOUT AND THE TEAM IS TWO PEOPLE. files_owned sets are disjoint within each wave, but two packages owned by the same person in one wave will run sequentially, and in wave 3 WP8's tests import the app WP6 is writing. The mitigation is the frozen `interfaces` blocks: WP8 codes against the published create_app/dependency_overrides contract and runs its suite once WP6 lands. If any interface has to change mid-flight, update the interfaces block and notify the other owner before editing code.
- THE PR WILL TOUCH package.json IN THREE WAVES (devDeps in WP2, nothing in WP5, the dependency prune in WP7), so package-lock.json churns more than once. This was chosen over pruning early, because removing genkit before WP7 deletes the code that imports it would leave wave 2 unbuildable. Review the lockfile diffs as separate commits.
- THE READ-ONLY CONNECTION PLUS AUTHORIZER COULD REJECT A LEGITIMATE QUERY SHAPE. All 34 corpus examples are plain SELECT/WITH aggregations and WP3 executes every one of them against the real database as an acceptance gate, so the risk is low - but a future example using a CTE with a temp table or a PRAGMA-dependent trick would be blocked by design. That is the intended trade-off; the guard is the whole point of sec-1.
- DELETING schema.txt AND test_cases.json REMOVES THE ONLY (BROKEN) ARTEFACTS OF TWO PAST EFFORTS. Both are provably wrong against the shipped database - schema.txt does not even execute, and test_cases.json names five tables that do not exist - so keeping them is net-negative misinformation, especially for an LLM a human might paste them into. They remain recoverable from git history if anyone wants them.
- A 12 MB DATABASE INSIDE THE CONTAINER IMAGE plus a ~1 MB index cache in /tmp (tmpfs, charged against container RAM on Cloud Run) are both accounted for in the 1 GiB sizing, but leave less headroom than the raw numbers suggest. If memory becomes tight, the first lever is lowering EMBEDDING_DIMENSIONS below 768.
