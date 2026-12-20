# WicketWise — Engineering Knowledge

**What this is.** Every engineering, data and product decision taken on WicketWise, with the context
that forced it, the evidence behind it, and the honest trade-off. Rejected alternatives are recorded
wherever a real alternative was weighed — which is most of the load-bearing decisions and roughly half
of the register overall (see `PROC-8`). It exists so an engineer joining this repository can learn
*what was decided, why, and what it cost* without reading the git log or re-deriving the measurements.

**Last updated** 2026-12-20 · branch `refactor/coding-practices` · **111 decisions**, **15** of them
with full ADRs. The arithmetic, so it is checkable: **95** on the source register (frozen 2026-12-17)
\+ **4** taken after it froze (`LLM-15`, `SEC-8`, `HOST-10`, `FE-14`) = 99 ids in Part 4B, **+ 12**
ADR-only decisions (0001–0007, 0009–0012, 0015) = 111. Three ADRs restate a Part 4B id rather than add
one — ADR-0008 ≡ `RAG-3`, ADR-0013 ≡ `LLM-15`, ADR-0014 ≡ `FE-14` — and are counted **once**. (The "107"
this document once claimed double-counted `RAG-3`; the 110 that replaced it predates ADR-0015.)

> **Status warning — read this before trusting any diagram or present tense in this document.**
>
> | Part | What its decisions are |
> |---|---|
> | Part 3 §"System today" | **Implemented.** This is what the repository actually serves. |
> | Part 3 §"System as proposed" | **Not implemented.** No resolver, no hybrid retrieval, no rollups, no star schema and no ETL exist in `python_backend/`. |
> | Part 5A, ADR-0001…0012 | **Proposed planning artifacts** (0008 excepted — it restates implemented `RAG-3`). `python_backend/` and `src/` are untouched by the design run that produced them. |
> | Part 5A, ADR-0013 | **Accepted by the owner on 2026-12-18, not implemented.** Still needs a Groq account and a new Gemini key. |
> | Part 5A, ADR-0014 and ADR-0015 | **Proposed**, awaiting owner approval of `planning/05`. `src/` untouched. |
> | Part 5B, Part 6 | A mix of implemented, accepted, deferred and proposed — the status column says which. |
>
> The app in this branch still serves the **legacy 2008–2016** `python_backend/wicketwise.db` through
> a Gemini-only pipeline. Everything about Cricsheet, Groq and routing is a plan.

---

## Part 1 — How to read this doc

### Routes through it

| You are… | Read |
|---|---|
| New to the project | Part 2 (concepts) → Part 3 **"System today"** → Part 3 "System as proposed" → Part 5A ADR-0003 and ADR-0008 → Part 7 (lessons). Keep the two Part 3 diagrams apart in your head: only the first one exists |
| About to change the data layer or the schema | Part 3 → Part 5A in full → [`design/data-and-rag/DESIGN.md`](design/data-and-rag/DESIGN.md) |
| About to change retrieval or a prompt | **Part 2.8 "The constraint that flipped" first**, then ADR-0006, ADR-0007, ADR-0013, ADR-0008, then `RAG-1` … `RAG-7` in Part 5B |
| About to change `db.py` or anything security-shaped | ADR-0010, then `SEC-1`, `SEC-2` and `SEC-8` in Part 5B / Part 6 |
| About to change navigation or a dashboard page | ADR-0014, then `FE-11` (what it supersedes) and [`planning/05`](planning/05-frontend-ux-and-navigation.md) |
| About to touch a colour token or a form control | ADR-0015 (the `--input` / `--border` split and its floors), then `FE-8` and `05` §2 |
| About to wire an LLM client | ADR-0013, then `LLM-3`, `LLM-6`, `LLM-7` and [`planning/06`](planning/06-llm-provider.md) §4 |
| Wondering "why is this done the weird way?" | Part 4 (index) → find the id → Part 5 or Part 6 |
| Reviewing a PR | Part 7 (lessons learned) — most review findings on this repo are one of those nine |

### Conventions

- **Decision ids.** `AREA-n` (e.g. `RAG-2`, `SEC-1`) are decisions on the record. `ADR-NNNN` are the
  fifteen promoted to full [Architecture Decision Records](adr/README.md). They cross-reference each
  other freely; three decisions exist in both forms and are **counted once** — `RAG-3` (= ADR-0008),
  `LLM-15` (= ADR-0013) and `FE-14` (= ADR-0014).
- **The register is frozen, this index is live.** The 95 register ids come from
  [`research/decision-register-2026-12.md`](research/decision-register-2026-12.md), a snapshot taken
  **2026-12-17** whose reasoning is not re-argued in place (it carries a freeze header saying so; the
  only edits since are two factual corrections — the eight `implemented-uncommitted` statuses now name
  the commit that landed them on 2026-12-18, and `PROD-12`'s own count). Where a status or premise has
  moved since, *this* index and [`adr/README.md`](adr/README.md)'s Amendments table are right and the
  register is stale.
- **Statuses.** `implemented` (code committed; the commit is named where it is load-bearing) ·
  `accepted` (binding, code not written) · `accepted — not implemented` (owner-accepted but still
  waiting on an owner action such as an account or a key) · `proposed` (chosen direction, needs
  confirmation) · `deferred` (out of scope now, with a named trigger) · `amended` (still in force, but
  a premise or a clause has been superseded — the amending id is given) · `superseded`.
- **Numbers.** Every load-bearing number here was measured, not estimated, unless it says otherwise.
  Timings are Apple M4 Pro. **Render Free is a 0.1 CPU share, so read every timing as a ratio and
  assume a 10× penalty — that assumption is itself unverified and it is load-bearing.**
- **"How to revisit"** always states a **trigger**, never "later". A decision with no trigger is a
  belief, not a decision.

### What is deliberately not here

Implementation detail (read the code), the audit's 125 individual defect findings (tracked, at
[`planning/refactor/audit-findings.md`](planning/refactor/audit-findings.md) — full evidence in the
[JSON](planning/refactor/audit-findings.json)), and market analysis (see
[`product-analysis.md`](product-analysis.md)).

---

## Part 2 — Concepts you need

Eight ideas. If these are already familiar, skip to Part 3; if not, the decisions in Part 5 will read
as arbitrary without them.

### 2.1 Text-to-SQL vs RAG — the distinction this whole project turns on

**RAG** (retrieval-augmented generation): embed documents as vectors, find the *k* nearest to the
user's question, paste them into the prompt, let the model answer *from them*. The answer is a
paraphrase of retrieved text.

**Text-to-SQL**: the model writes a SQL query, the database executes it, and the *database* produces
the answer. The model never sees the data, only the schema.

WicketWise is **text-to-SQL with retrieved few-shot exemplars**. Retrieval happens — but what it
retrieves is *example queries*, never cricket facts. The slogan worth memorising:

> **Retrieval teaches the query. SQL computes the answer.**

Why the distinction is not pedantry: top-*k* nearest-neighbour search returns the most *similar*
documents, which for "economy in the death overs since 2020" is not the same as *every matching
delivery*. **There is no k for which nearest-neighbour search equals `GROUP BY`.** An
approximately-retrieved average is not an approximately-correct answer; it is a wrong number stated
confidently. See [ADR-0008](adr/0008-facts-stay-in-sql-never-embedded.md).

### 2.2 LCEL — LangChain 1.x Expression Language

LangChain 1.x deleted most of what LangChain 0.x taught. There is **no** `langchain.chains`,
`.prompts`, `.schema`, `.vectorstores`, `.llms`, `.utilities`, or `.agents.agent_toolkits` — each of
those imports is a hard `ImportError`, not a deprecation warning. The 1.x package ships only `agents`,
`chat_models`, `embeddings`, `mcp`, `messages`, `rate_limiters`, `tools`.

The replacement idiom is the **pipe**:

```python
chain = prompt | llm | StrOutputParser()
result = chain.invoke({"question": q})     # not .run(...)
docs   = retriever.invoke(q)               # get_relevant_documents() was removed
```

Everything in this backend is a plain LCEL chain. There are no agents and no graphs, so `langgraph`
(which `langchain` 1.7's metapackage would pull in) is deliberately excluded — see `DEP-1`, `DEP-2`.
Practical consequence: tutorials written before 2025 will not run, and "just upgrade LangChain" is
never a small change here.

### 2.3 Embeddings and vector stores

An **embedding** turns text into a fixed-length float vector such that similar meanings land near each
other. Similarity is cosine distance. This project uses `models/gemini-embedding-001` at
`output_dimensionality=768`.

A **vector store** holds those vectors and answers "nearest *k*". Two families:

| | How it finds neighbours | When it wins |
|---|---|---|
| **Brute force** (`InMemoryVectorStore`) | Compares the query to every vector | Small N. Measured ~11 µs/document, so ~300 docs is ~3 ms |
| **ANN index** (Chroma, FAISS, Pinecone, pgvector) | Approximate index, sublinear | Large N — the archetype's own anti-gate says *below a few million documents, don't* |

WicketWise has ~720 vectors. Brute force is 1.4 ms, and a vector *database* would be pure overhead —
plus `chromadb` drags in `onnxruntime`, `sqlalchemy`, `aiohttp` and native wheels that do not fit a
512 MB box. Dropping it is what makes the free tier plausible at all (`RAG-1`).

Two sizing rules worth internalising, both measured here:

- **Float32 cost** = N × dims × 4 bytes. 295,732 deliveries × 768 × 4 B = **908 MB** — 1.8× the whole
  instance. That one multiplication closes the "why not embed the data" question.
- **`InMemoryVectorStore` overhead** is ~28 KB/document, because it stores Python floats, not a packed
  array. Above ~1,500 vectors a float32 `.npy` matrix is 7× smaller and 140–550× faster; below it, the
  rewrite is not worth doing.

**What you embed matters more than which model you use.** When this codebase embedded
`question + SQL`, ~97% of every embedded string was near-identical CTE boilerplate, so similarity
ranked by *SQL shape* instead of *user intent*. Embedding the question alone (`RAG-2`) is described in
the plan as the highest-leverage retrieval change in the whole refactor.

### 2.4 Hybrid retrieval — dense plus lexical, fused by rank

**Dense** retrieval (embeddings) generalises: it matches paraphrases. **Lexical** retrieval (BM25,
SQLite FTS5) matches exact tokens.

They fail in opposite directions, and this corpus exposes the dense failure exactly. The questions
share a tiny vocabulary ("most runs", "best economy"), while the *discriminating* tokens are rare and
exact: `death overs`, `super over`, `2016`, `at Chinnaswamy`, `vs`. Embeddings blur precisely the
tokens that decide which worked example is right.

**Fusion** must be by **rank**, not score — cosine similarity and BM25 scores are not on comparable
scales. Reciprocal rank fusion gives each document `Σ 1/(k + rank_i)` across legs; here it is applied
at `doc_id` level so paraphrase vectors pointing at the same pair do not stuff the result list.

Two traps, both measured:

- **A bare multi-term FTS5 `MATCH` is an implicit AND.** `death overs economy since 2020` returns
  **0 hits** conjunctively and 2 with an OR rewrite. A hybrid leg with this bug contributes nothing
  *and looks like it is working* — hence a mandatory fixture test asserting non-zero hits.
- **Entity names do not belong in either leg.** A lexical *resolver* over the player dimension —
  accent folding, particle-aware surname parsing, initials-as-prefix matching (`R` ⊂ `RG Sharma`), an
  appearance-count prior — scored **40/40 top-1** at zero embedding calls, and it fails *legibly*: a
  2–3 candidate set becomes a disambiguation question, where a cosine score of 0.83 does not.

### 2.5 SQL guard — defence in depth

The SQL executed against the database is **written by a model that reads user input**. It is hostile
input by construction. One control is not enough, and the obvious control is not sufficient: `mode=ro`
alone does **not** stop `ATTACH DATABASE` — verified during the audit.

Four independent layers (`SEC-1`), each failing differently:

| Layer | Stops |
|---|---|
| 1. Read-only URI on an absolute path (`file:/abs/path?mode=ro`) | Writes |
| 2. `conn.set_authorizer` allowlisting only `SQLITE_SELECT` / `SQLITE_READ` / `SQLITE_FUNCTION`; denying `ATTACH`, `PRAGMA`, `load_extension` | Filesystem reach |
| 3. Exactly one statement, starting with `SELECT` or `WITH` | Stacked and shaped statements |
| 4. Row cap + **per-cell byte cap** + progress-handler watchdog (`sql_timeout_ms=2000`) | Resource exhaustion |

Layer 4's byte cap is not optional: one row of `hex(zeroblob(120000000))` completes well inside the
deadline and allocates more than the container has.

The guard's cost is real and is accepted: it **blocks legitimate query shapes**. FTS5's `MATCH` dies
with `authorizer denied action=19 target='data_version'` because FTS5 requests `PRAGMA data_version`.
The response is **not** to widen the allowlist — it is to put the lexical index in a separate file
behind a separate connection ([ADR-0010](adr/0010-retrieval-index-outside-llm-facing-database.md)). If
a genuinely needed shape is ever blocked, widen the allowlist *deliberately* and add a test for the
new shape — never loosen the guard.

### 2.6 FastAPI lifespan and dependency injection

Two patterns that look like ceremony and are not.

**Lifespan.** Import must do no I/O and no network. Expensive singletons — settings, the embeddings
client, the vector index, the planners, the database handle — are built inside an
`asynccontextmanager` lifespan and hung on an `AppState`:

```python
@asynccontextmanager
async def lifespan(app):
    settings = get_settings()                 # lru_cache'd, never module-level
    app.state.index = build_index(settings)
    yield

def create_app() -> FastAPI:
    return FastAPI(lifespan=lifespan)
```

Before this, module-level construction made `import python_backend.main` fail without an API key,
rebuilt the vector index **on every import**, and made the package untestable.

**`Depends()` as a test seam.** Routes receive those singletons through `Depends`, so
`app.dependency_overrides` can substitute fake planners and a `DeterministicFakeEmbedding`-backed
index. That is the *only* reason a test suite exists at all on a project with **no Gemini API key**
(`QA-1`) — the refactor in `BE-3` is what paid for it.

**Sync `def`, not `async def`.** The handlers call deep **synchronous** LangChain and `sqlite3` stacks.
Declaring them `async def` meant they blocked the event loop and served one request at a time.
Declaring them plain `def` hands them to FastAPI's threadpool and restores concurrency by deleting one
word (`BE-4`). On 0.1 CPU the real limiter is then a global `asyncio.Semaphore`, not thread count.

### 2.7 Next.js server actions

A `'use server'` async function runs on the server and is callable from a client component as if it
were local. Three consequences this codebase depends on:

1. **The backend URL never reaches the browser.** `BACKEND_URL` is unprefixed (not `NEXT_PUBLIC_`), so
   it is not in the client bundle, and the four server actions are the only callers. That means **zero
   CORS configuration in the normal path** and no per-preview-URL origin regexes (`SEC-6`).
2. **Thrown errors are useless in production.** Next redacts a thrown server-action error to an opaque
   digest; the user sees nothing and the developer sees a hash. So every action returns
   `ActionResult<T> = {ok: true, data: T} | {ok: false, message: string}` and **never throws**
   (`FE-6`).
3. **The boundary is untyped until you type it.** A server action returns `any` as far as the client is
   concerned, so backend responses are parsed with a **Zod schema at the boundary** (`FE-7`). Without
   it, a backend shape change surfaces as `undefined` deep inside a render.

Vercel Hobby gives 300 s of function duration, which comfortably covers a multi-second LLM round trip
— that is why the hop costs nothing operationally (`HOST-5`).

### 2.8 Free-tier constraints — the numbers that decide the architecture

This system is shaped by four hard limits more than by any preference.

| Constraint | Value | What it decides |
|---|---|---|
| **Render Free RAM** | 512 MB | No `chromadb`, no local embedding model (the torch wheel alone exceeds it), no second uvicorn worker, no embedded facts (908 MB), no narrative card corpus (205 MB resident). Budget: steady-state RSS ≤330 MB |
| **Render Free CPU** | 0.1 share | Every timing is a ratio with an assumed **10× penalty**. 458–491 ms locally ≈ 4.6–4.9 s on Render, against a 2,000 ms watchdog. **This penalty is assumed, never measured — the cheapest unknown to close in the whole project** |
| **Render Free sleep** | 15 min idle, ~1 min wake | Frontend pings `/health` on page load; a cron keep-alive is rejected because it burns the 750 instance-hours and defeats scale-to-zero. **The index is *not* effectively pre-warmed**: `INDEX_CACHE_DIR` is `/tmp` tmpfs, so every wake re-embeds (`RAG-4`) — ~2–4 Gemini requests against ~20/day, and a 429 there 500s every endpoint. Task `LLM-7` (ship the dump in the artifact) is the fix |
| **LLM free tier** | **tokens** — ~8K/minute *and* ~200K/day on Groq `openai/gpt-oss-120b`; Gemini ~20 requests/day/model/project | **Tokens are the scarce resource, not calls**, and the day cap binds before the ~1,000-requests/day headline ever does: ~**15–40 questions/day**. See below — this limit changed on 2026-12-18 and it is the one most likely to mislead you |

#### The constraint that flipped — read this before ADR-0006 or ADR-0007

Until 2026-12-18 the provider was Gemini-only and the row above read *"RPM, not cost — **calls** are the
scarce resource, not tokens"*, with the corollary **"spending 5,000 extra prompt tokens to delete one
LLM call is a good trade here."** ADR-0006 and ADR-0007 are both argued from that sentence.

The owner-accepted provider decision ([ADR-0013](adr/0013-llm-provider-groq-primary-gemini-embeddings.md),
`LLM-15`) **reverses it.** Groq is the primary chat/SQL provider at ~1,000 requests/day — generous — but
~**8,000 tokens/minute** and ~**200,000 tokens/day** on `openai/gpt-oss-120b` — not generous. Gemini
survives only for embeddings and fallback, at ~20 requests/day/model/project. **Every figure here is
vendor documentation, not a measurement**; task `LLM-6` in `planning/06` is what replaces them.

The per-question token budget, using this document's own measured prompt sizes:

| | Tokens | Against ~8,000 TPM |
|---|---|---|
| `sql_generation` today | 4,336 | 54% of one minute |
| `sql_generation` under ADR-0006 + ADR-0007 | **8,500–9,700** | **106–121% — one prompt exceeds the whole minute** |
| \+ the formatting call (template + ≤`PROMPT_MAX_ROWS`=50 rows) | unmeasured | — |
| **One question** | **~5,000–13,000** depending on which design is in force | **under one question/minute** |

And the limit nobody expected, which matters more: ~200,000 tokens/day ÷ ~5,000–13,000 =
**~15–40 questions/day.** The ~1,000-requests/day figure that justified choosing Groq **is never
reached** — the token cap binds first, by a factor of 25 or more. Groq is still right (~15–40/day beats
Gemini's ~4), but by a far narrower margin than the request headline implies, and any capacity plan
built on "1,000 requests/day" is wrong.

What this does to the two retrieval ADRs is not symmetric, and the distinction matters:

- **ADR-0006 survives**, on a better argument than the one it was written with — but **not** on the
  number it was written with. The 981-vs-983 comparison (whole schema vs today's 5-table selection) is
  **retired**: both figures are `chars ÷ 4` at **±15%**, a 0.2% gap cannot carry a decision, and they
  are not like-for-like (981 is the *new* Cricsheet schema, 983 the *legacy* selection). The schema now
  specified is **17 tables**, not the 14 the 981 was measured over, so the rendered size must be
  re-measured with a real tokenizer and the CI threshold (provisionally 1,200) set from that. What
  survives the error bar is structural: a stage that silently omits a needed table produces confidently
  wrong SQL, and **a deleted call is a deleted prompt** — the stage spent its own instructions plus its
  exemplars, so deleting it helps the budget that now binds. 56 corpus documents go with it.
  Its *reason* ("calls, not tokens") and its original revisit trigger ("if Gemini's RPM turns out
  generous") are dead.
- **ADR-0007's stuffing strategy is genuinely re-opened.** The 4,336 → 8,500–9,700 growth is almost
  entirely its ~**5,340 stuffed tokens** (glossary ~2,400 + table docs ~1,540 + coverage ~1,400) plus
  `k` exemplars at ~770 each — *not* the schema. ADR-0007 chose stuffing over retrieval because a
  retrieval round trip cost a scarce call; now the tokens that bought the saved call are themselves the
  scarce thing. **The trade has reversed sign**, and the stuffed corpora no longer fit at full size —
  ADR-0007 carries a trim from ~5,340 to ~1,700 tokens so that `sql_generation` plus one repair attempt
  stays inside a minute. Its lexical resolver (40/40 top-1, **zero** embedding calls) is unaffected and
  gets stronger: zero calls is now also zero tokens.
  The caveat that stops this becoming "just retrieve everything": embedding calls are cheap in *count*
  (~2–4 per index build) but sit on the ~20/day Gemini budget and currently recur **per cold start**,
  because `INDEX_CACHE_DIR` is `/tmp` tmpfs on an instance that sleeps every 15 idle minutes. When they
  429, `build_planners()` raises and **every analysis endpoint 500s**. So retrieving the glossary is
  only safe after task `LLM-7` ships a prebuilt index dump. Ordering, again.

nfr-4 therefore needs restating as well: *a design that adds a call must delete one* becomes **a design
that adds tokens to a per-question prompt must delete tokens, or justify the minute it costs.**
Re-arguing ADR-0007 against the token budget is a prerequisite for `DATA-*` and `LLM-1`…`LLM-7`, not a
follow-up to them.

Two things these limits do *not* constrain: concurrency (0.0035 avg / 0.035 peak QPS against ~1,000
QPS from one SQLite node is 28,800× headroom) and bandwidth (a few kB of prose per answer). Nothing in
this design should be justified by scale.

---

## Part 3 — System overview

There are **two** systems in this document and confusing them is the single easiest mistake to make
here. One is committed and serves requests; the other is a design nobody has built.

### System today (implemented — this is what the branch serves)

```
browser → server actions → FastAPI → planner → dataset selection (LLM) → text-to-SQL
                                                        ↓                     ↓
                                     32 table-selection examples      schema (983 tok,
                                     + dense top-k exemplars           5 tables, introspected)
                                                                              ↓
          formatter ← legacy wicketwise.db ← SQL guard (4 layers) ← repair loop
                                                            (sql_repair_attempts, default 2)
```

- **Retrieval is dense-only**, over `InMemoryVectorStore` (~720 vectors, `RAG-1`, `RAG-2`), with
  question-only embeddings from `models/gemini-embedding-001`.
- **Every LLM call is Gemini** (`gemini-3.5-flash`, `python_backend/config.py`). Groq is not wired.
- **The database is the legacy 21-table Kaggle export** — `Ball_by_Ball`, `Batsman_Scored`, `Match`,
  `Player`, … — **577 matches, ending 2016-05-29**.
- There is **no** lexical resolver, no FTS5/BM25 leg, no rank fusion, no rollup table and no ETL: a
  `grep -rE "resolver|rollup|FTS5|BM25" python_backend --include=*.py` returns nothing.

### System as proposed (not implemented — ADR-0001…0012 + ADR-0013)

```
browser → server actions → FastAPI → planner → lexical resolver → hybrid retrieval → text-to-SQL
                                                      ↓                 ↑              ↓
                                            dense + lexical index   schema (17 tables, SQL guard
                                                                     ~981 tok at 14)      ↓
                        formatter ← rollups / fact table ← ────────────────────────── (4 layers)
```

Build path (would never run on Render):

```
cricsheet.org → ETL (extract → stage → transform → load → validate → publish) → artifact
              → (Docker build: gunzip, build indexes, pre-warm index) → database
```

Every box that differs from "System today" — resolver, lexical index, 17-table star schema, rollups,
ETL — exists only in `docs/`. The raw Cricsheet snapshot *is* committed
(`data/raw/cricsheet/2026-12-17/`), but nothing reads it.

**Diagram: [`design/data-and-rag/architecture.html`](design/data-and-rag/architecture.html)** —
self-contained dark-theme HTML + SVG, 16 components, renders offline, PNG/PDF export. It draws the
**proposed** system, not the one above it. For the clickable flows and the component inspector, render
`design/data-and-rag/design.json` through the `system-design` skill and open the `#b` tab.

### Repository map

| Path | What it is |
|---|---|
| `python_backend/` | FastAPI app. Flat modules by design (`BE-2`): `config.py`, `db.py`, `llm.py`, `errors.py`, `deps.py`, `index_store.py`, `schema_context.py`, `schemas.py`, `main.py` |
| `python_backend/agents/` | The pipeline stages: planners → dataset selection → text-to-SQL → repair loop → result formatting |
| `python_backend/data/*.json` | The few-shot corpora, versioned (`RAG-6`) |
| `python_backend/wicketwise.db` | The shipped SQLite database — **legacy, 21 tables, 577 matches, ends 2016-05-29** |
| `python_backend/tests/` | pytest, LLM mocked at the DI seam, `--network none` (`QA-1`) |
| `src/` | Next.js 15 App Router frontend, at the repo root by design (`FE-1`) |
| `data/raw/cricsheet/2026-12-17/` | The committed Cricsheet snapshot (`ipl_csv2.zip`, `people.csv`, `LICENSE.txt`, `SHA256SUMS`). **Immutable raw data; nothing in the app reads it yet** (ADR-0009, `PROC-7`) |
| `data/work/` | **gitignored.** Extracted/derived working files; rebuild from `data/raw/` |
| `docs/adr/` | The fifteen ADRs |
| `docs/design/data-and-rag/` | The recommended data/RAG design: `DESIGN.md`, `design.json`, `architecture.html`. **`design.json` and `design.history/` are skill checkpoints — never hand-edit** |
| `docs/design/navigation/` | Current-state navigation map + the two candidates behind ADR-0014 |
| `docs/planning/` | `00`…`06` plus `tasks.json`; `refactor/` holds the refactor plan and the 125 audit findings. **Tracked** |
| `docs/research/` | Measured research and the 95-entry source register, frozen 2026-12-17. **Tracked** |
| `.team/` | **gitignored** (`.gitignore:43`). Agent scratch. The research, audit and register *originals* lived here; the copies in `docs/research/` and `docs/planning/` are the tracked record |

### Deployment

Backend: Docker (`python:3.12-slim`, single non-root uvicorn worker, `$PORT`-driven) on **Render Free**
— 512 MB, 0.1 CPU, sleeps after 15 min. Frontend: **Vercel Hobby**, Next.js 15 with server actions.
Browsers never talk to the backend.

---

## Part 4 — Decision index

One-line trade-off per decision. Full treatment in Part 5 (in depth) or Part 6 (in brief); the
**Depth** column says which.

### 4A — Decisions with full ADRs

ADR-0001…0012 come from the data/RAG design run; ADR-0013, ADR-0014 and ADR-0015 were taken after it.

| id | Decision | Area | Status | One-line trade-off |
|---|---|---|---|---|
| [ADR-0001](adr/0001-cricsheet-single-source-of-truth.md) | Cricsheet is the single source of truth for match and ball-by-ball facts | data | Accepted (direction) | Coverage 577→1,243 matches, but **loses all handedness and bowling style** and inherits a self-declared "experimental" CSV format |
| [ADR-0002](adr/0002-combined-csv-for-deliveries-info-files-for-matches.md) | Deliveries from the combined CSV, the match dimension from the per-match info files | data / etl | Proposed | One streaming pass (36 MB vs 485 MB) and full metadata, at the cost of two parse paths and a silent **date-format trap** |
| [ADR-0003](adr/0003-model-first-star-schema-derived-semantic-columns.md) | A model-first star schema whose derived columns are the semantic layer | data / llm | Proposed | Makes the 5.6–20.5% metric error **unexpressible** — but re-authoring the corpus becomes the schedule, and one wrong flag reaches every answer |
| [ADR-0004](adr/0004-materialised-rollups-not-views.md) | Materialised rollups, not SQL views | data / perf | Proposed | 0.88 ms vs 116.9 ms, for a few MB and a second place a definition can be wrong |
| [ADR-0005](adr/0005-integer-surrogate-keys-cricsheet-natural-key.md) | Integer surrogate keys, with the Cricsheet registry id as a natural key | data | Proposed | 23% smaller artifact (39.53 vs 49.82 MB); raw rows need a join to be readable |
| [ADR-0006](adr/0006-delete-table-selection-stuff-whole-schema.md) | Delete the table-selection stage, stuff the whole schema into every prompt | llm | Proposed · **reason amended by ADR-0013** | −1 chat call, −1 embed call and −56 corpus documents, and a needed table can no longer be silently missing — but every question now carries all **17** tables (the old 981-vs-983 comparison is retired; re-measure), **and it deletes the only intent classifier**, so ordering matters |
| [ADR-0007](adr/0007-index-only-nl-sql-pairs.md) | Index only NL→SQL pairs; stuff glossary/docs/coverage; resolve entities lexically | rag | Proposed · **premise re-opened by ADR-0013** | ~720 vectors and zero-call entity resolution, at ~5,340 stuffed tokens paid on every question — which under a ~8K-TPM provider is now the expensive half |
| [ADR-0008](adr/0008-facts-stay-in-sql-never-embedded.md) | Ball-by-ball facts stay in SQL and are never embedded | rag | Accepted | Exactness and 0.88 ms, but **everything rides on text-to-SQL accuracy** and fuzzy questions are unanswerable |
| [ADR-0009](adr/0009-committed-gzip-checksum-reproducibility.md) | Ship the database as a committed gzip; reproducibility is a checksum contract | data / build | Proposed | Offline deterministic deploys for ~9 MB of permanent history per refresh; byte-identity explicitly not promised |
| [ADR-0010](adr/0010-retrieval-index-outside-llm-facing-database.md) | Keep the retrieval index out of the LLM-facing database; do not widen the SQL guard | security | Proposed | `SEC-1` stands and a generated `SELECT` can't read document bodies, at the cost of a second SQLite file |
| [ADR-0011](adr/0011-parity-harness-is-a-regression-detector.md) | The legacy parity harness is a regression detector, not an acceptance gate | quality | Proposed | Deliberate corrections can land, but every delta needs a human-written cause |
| [ADR-0012](adr/0012-unknown-lookup-row-for-missing-attributes.md) | Missing player attributes are an `'Unknown'` lookup row, never `NULL` | data | Proposed | No silently deleted rows; `'Unknown'` becomes a groupable pseudo-category, and **461 of the 812 squad players (56.8%)** is the ceiling |
| [ADR-0013](adr/0013-llm-provider-groq-primary-gemini-embeddings.md) (= `LLM-15`) | Groq is the primary chat/SQL provider; a new Gemini key serves embeddings and fallback | llm / provider | Accepted (direction) | ~1,000 req/day instead of ~4 questions/day — but **tokens replace calls as the binding limit**, two vendors to manage, and a Groq outage degrades to a ~20/day cliff |
| [ADR-0014](adr/0014-route-based-frontend-navigation.md) (= `FE-14`) | Route segments, not React state or search params, carry feature identity | frontend / navigation | Proposed | Nine high/medium defects fixed by one mechanism with no new dependency, at 8 segments × up to 3 convention files — and the dashboard becomes crawlable, so `robots: noindex` must ship in the cut-over commit |
| [ADR-0015](adr/0015-split-input-token-from-border-token.md) | `--input` is split from `--border` so control boundaries meet WCAG 1.4.11 | frontend / a11y | Proposed | Input borders go from 1.24:1 / 1.15:1 to 3.91:1 / 4.00:1 for four lines of CSS — but forms look heavier than stock shadcn, and nothing in the build stops the two tokens being re-merged |

### 4B — Decisions on the register (frozen 2026-12-17) and after

**Hosting & deployment**

| id | Decision | Status | Trade-off | Depth |
|---|---|---|---|---|
| HOST-1 | Backend on Render Free | accepted | 512 MB sits at/under the working set — **OOM is live**; 0.1 CPU; ~1 min cold wake | 5B |
| HOST-2 | Google Cloud Run as primary host | **superseded** | Best technical fit; free tier needs a card on file | 6 |
| HOST-3 | Hugging Face Spaces disqualified | accepted | Loses the most generous free CPU/RAM box | 6 |
| HOST-4 | PythonAnywhere disqualified | accepted | Outbound whitelist blocks every Gemini call | 6 |
| HOST-5 | Frontend on Vercel Hobby | accepted | **ToS §4 restricts Hobby to personal/non-commercial use** | 5B |
| HOST-6 | `python:3.12-slim` is the build and deploy runtime | accepted · **verification half amended by `HOST-10`** | Keeps code on 3.12 while the only local interpreter is 3.14 | 6 |
| HOST-7 | Node 24.x LTS pinned in `.nvmrc` and `engines` | implemented (`c03ab83`) | Must be bumped by hand when 24.x leaves maintenance | 6 |
| HOST-8 | Single uvicorn worker, non-root, `$PORT`-driven | implemented | No multi-worker throughput; repo-root build context needs a fuller `.dockerignore` | 6 |
| HOST-9 | `/health` + warm on page load, no keep-alive cron | implemented | A DB-touching probe adds a public endpoint and a tiny per-call cost | 6 |
| HOST-10 | Local verification runs in `.venv` (Python **3.14**); 3.12 parity is enforced by CI, not by Docker | accepted — not implemented | **A local pass is not a 3.12 pass.** Until `QA-4`'s CI exists there is nothing enforcing the parity, so a 3.14-only behaviour can reach a commit | 6 |

**LLM & models**

| id | Decision | Status | Trade-off | Depth |
|---|---|---|---|---|
| LLM-1 | Chat model is `gemini-3.5-flash`, deliberately not newer | implemented · **amended by ADR-0013** — it is now the *fallback* model, not the primary | Not the newest or cheapest; the fixed-sampling allowlist must be re-read at every bump | 5B |
| LLM-2 | Embeddings `models/gemini-embedding-001` @ 768 dims | implemented · **amended by ADR-0013** — same model, but on a new key in a **new Cloud project** | Dimension reduction costs some retrieval fidelity — unmeasured | 6 |
| LLM-3 | Model ids and sampling are configuration, not constants | implemented | A wrong env value fails at request time rather than at import | 5B |
| LLM-4 | `temperature=0` for SQL generation (was 0.7) | implemented | Changes answers in unmeasured ways against an undocumented baseline | 6 |
| LLM-5 | One LLM owner: the Python backend. Delete Genkit outright | implemented (`c03ab83`) | **A one-way door for frontend AI** | 5B |
| LLM-6 | Explicit timeout and retry budget on every LLM client | implemented · **amended by ADR-0013** — retries now multiply **tokens**, not just requests | Retries eat the per-minute token budget, which is the binding limit | 6 |
| LLM-7 | Treat free-tier RPM, not cost, as the binding limit | **amended by ADR-0013 — premise reversed** | Was: calls are the scarce resource, so a concurrency cap means queueing on an already-slow box. Now: the primary provider is **token**-bound — ~8K tokens/**minute** *and* ~200K tokens/**day**, i.e. ~15–40 questions/day — so prompt size, not call count, is what must be budgeted, and the ~1,000 RPD headline is never reached | 5B |
| LLM-8 | Prompts are real templates; untrusted text never enters the system role | implemented | Slightly more verbose prompts; delimiters cost a few tokens | 5B |
| LLM-9 | An empty result set is a valid answer | implemented | A wrong query that returns zero rows is reported as "no data" rather than retried | 6 |
| LLM-10 | Result rows carry column labels | implemented | Marginally larger payload | 6 |
| LLM-11 | Do not migrate to the Gemini Interactions API | deferred | Stays dependent on LangChain's abstraction holding | 6 |
| LLM-12 | Structured logging now; LangSmith tracing deferred | deferred | No aggregate latency/token/cost view — exactly what an eval wants | 6 |
| LLM-13 | What-If keeps its current single-query shape | deferred | Ships as **prose, not projection**; the honest relabel is still outstanding | 6 |
| LLM-14 | H2H's two directional passes stay sequential | deferred | Slower H2H; avoids doubling instantaneous RPM | 6 |
| [LLM-15](adr/0013-llm-provider-groq-primary-gemini-embeddings.md) | **Groq primary for chat/SQL; a new Gemini key for embeddings and fallback** (= ADR-0013) | accepted — not implemented (owner accepted 2026-12-18; needs two accounts) | ~1,000 req/day instead of ~4 questions/day, but **tokens replace calls as the binding limit** and there are now two vendors to manage | 5A |

**RAG & retrieval**

| id | Decision | Status | Trade-off | Depth |
|---|---|---|---|---|
| RAG-1 | Drop Chroma entirely for `InMemoryVectorStore` | implemented | No ANN index — stops being free somewhere in the 10k–100k document range | 5B |
| RAG-2 | Embed the question only; SQL and tables travel as metadata | implemented | Loses any signal carried by SQL structure | 5B |
| RAG-3 | The vector store holds exemplars, not facts | implemented | **Everything rides on text-to-SQL accuracy**; the schema becomes a hard contract | 5B → ADR-0008 |
| RAG-4 | Build the index once per container and cache it to disk | implemented | `/tmp` is tmpfs, so the index is charged against RAM; every cold start re-embeds | 5B |
| RAG-5 | `k` goes inside `search_kwargs`, and `rag_k` is actually read | implemented | Slightly more retrieved context — and now the knob tunes | 6 |
| RAG-6 | Few-shot corpora live in versioned JSON, not Python literals | implemented | One more I/O path and a loader to keep in sync with a frozen shape | 6 |
| RAG-7 | Every SQL example must execute against the real database | implemented | Ties the corpus to the shipped schema — which *is* the migration cost | 5B |

**Data & database**

| id | Decision | Status | Trade-off | Depth |
|---|---|---|---|---|
| DATA-1 | Keep the 12 MB `wicketwise.db` in-tree; no Git LFS | implemented | Every clone pays 12 MB; **a larger database invalidates it** (→ ADR-0009) | 5B |
| DATA-2 | SQLite opened read-only, by absolute path | implemented | No write path at all — any future persistence needs a second store | 6 |
| DATA-3 | Schema context is introspected from the database at runtime | implemented | The prompt grows with the schema; column *semantics* still need a semantic layer | 5B |
| DATA-4 | Delete the two broken reference artifacts rather than fix them | implemented | Removes the only artifacts of two past efforts (recoverable from history) | 6 |
| DATA-5 | The Cricsheet migration is a 6–10 week semantic-layer build | accepted | A longer timeline and an attribute join from a second source | 5B |
| DATA-6 | Row cap, truncation flag and a query watchdog | implemented | A legitimate large result is silently truncated | 6 |

**Security**

| id | Decision | Status | Trade-off | Depth |
|---|---|---|---|---|
| SEC-1 | Defence in depth on SQL: four independent layers | implemented | **Rejects some legitimate query shapes by design** — FTS5 `MATCH` among them | 5B |
| SEC-2 | Rotate the leaked keys out-of-band; do not rewrite git history | accepted | **The keys stay in history forever**; the repo must be treated as having leaked | 5B |
| SEC-3 | `SecretStr` key, no module-level `Settings()`, nothing secret in logs | implemented | `.get_secret_value()` at every use site | 6 |
| SEC-4 | Sanitised error envelope with a request id | implemented | Clients get less detail; correlation goes through server logs | 6 |
| SEC-5 | Shared secret + concurrency cap now; real auth and rate limiting deferred | implemented / deferred | If the backend URL leaks with no secret set, anyone can burn the Gemini quota; the login **stays simulated** | 6 |
| SEC-6 | Server-side-only backend access; CORS wired but unused normally | implemented (`f8cb258`) | Every call pays a Vercel function hop | 6 |
| SEC-7 | The committed-secret class of defect gets a CI gate | accepted | The workflow file does not exist yet | 6 |
| SEC-8 | One shared secret, two env-var names: **`API_SHARED_SECRET` on Render, `BACKEND_SHARED_SECRET` on Vercel**, sent as the `x-api-key` header | accepted — not implemented (owner generates it: `openssl rand -hex 32`) | **Two names for one value is a rotation hazard** — changing it on one side breaks every call silently, and nothing in the repo asserts the two match. The alternative (one name on both) was rejected because each platform's variable describes its own role: Render *is* the API, Vercel *calls* the backend | 6 |

**Backend architecture**

| id | Decision | Status | Trade-off | Depth |
|---|---|---|---|---|
| BE-1 | Keep `python_backend/`; make it a real package | implemented | Awkward name; the Docker build context must be the repo root | 6 |
| BE-2 | Flat modules, not a core/api/services/schemas split | implemented | No enforced dependency direction — discipline is manual | 5B |
| BE-3 | `create_app()` factory with lifespan singletons and `Depends()` seams | implemented | Boot stays thin (settings, logging, database verification), so the **first analysis request after a wake** pays the index build instead — a slow first question rather than a slow, health-check-blocking boot | 5B |
| BE-4 | Sync `def` handlers in the threadpool, not an async rewrite | implemented | Each in-flight request holds a thread for the whole multi-second pipeline | 5B |
| BE-5 | No `/api` or `/v1` prefix; add `/health` | implemented | Versioning will be needed before the first external API key is issued | 6 |
| BE-6 | Drop `needs_chart` from the response | implemented | A future chart feature starts from zero | 6 |
| BE-7 | Wire `/h2h` with a structured body rather than deleting it | implemented | A breaking contract change — acceptable only because both sides ship from one repo | 6 |
| BE-8 | Pydantic request/response schemas on every endpoint | implemented | More code at the boundary; malformed input becomes a 422, not a 500 | 6 |

**Frontend**

| id | Decision | Status | Trade-off | Depth |
|---|---|---|---|---|
| FE-1 | The Next.js app stays at the repo root | implemented | A root mixing a Node app and a Python package reads oddly to newcomers | 6 |
| FE-2 | Stay on React 18.3.1; explicit `isPending` boolean | implemented | Defers the React 19 upgrade and its ecosystem churn | 6 |
| FE-3 | Pin `next` to 15.5.29 exactly | implemented | Future patches need a manual bump; the deployed version is the reviewed version | 6 |
| FE-4 | Re-enable strict builds (`ignoreBuildErrors`/`ignoreDuringBuilds` deleted) | implemented | The build now fails on any type or lint error — which is the point | 6 |
| FE-5 | One shared `useAiFeature` hook + `AiFeaturePanel`/`ChatPanel` | implemented | One abstraction all four features must fit | 6 |
| FE-6 | Errors cross the server-action boundary as **data**, not exceptions | implemented | Every action returns a union the caller must narrow | 5B |
| FE-7 | Validate backend responses with Zod at the boundary | implemented | A second schema to keep in step with the Pydantic one | 6 |
| FE-8 | `next-themes` class strategy, one mounted `Toaster`, hydration-safe storage | implemented | `suppressHydrationWarning` on `<html>`; versioned `localStorage` to maintain | 6 |
| FE-9 | Delete 18 unused shadcn components and `recharts` | implemented | Re-adding one is a generator run away | 6 |
| FE-10 | `whitespace-pre-wrap` as the markdown stopgap | implemented | Model output renders unformatted — but no XSS surface and no sanitiser dependency | 6 |
| FE-11 | Dashboard stays a `useState` feature switch; no route segments | implemented · **revisit trigger fired — superseded in proposal by [ADR-0014](adr/0014-route-based-frontend-navigation.md)** (`planning/05` §4) | Features are not linkable or shareable — which is exactly the requirement the owner then asked for | 6 |
| FE-12 | Skip the micro-optimisations | implemented | A conscious "no" that will be re-proposed by every future reviewer | 6 |
| FE-13 | Accessibility and responsiveness as a first-class acceptance gate | implemented | More review surface per PR | 6 |
| [FE-14](adr/0014-route-based-frontend-navigation.md) | **Route segments, not React state or search params, carry feature identity** (= ADR-0014) | proposed | Nine high/medium navigation defects fixed by one mechanism with no new dependency — but the dashboard becomes crawlable, so `robots: noindex` must ship in the cut-over commit | 5A |

**Dependencies & tooling**

| id | Decision | Status | Trade-off | Depth |
|---|---|---|---|---|
| DEP-1 | Six pinned backend runtime dependencies + a written exclusion list | implemented | Exact pins need manual bumps, with no eval net to catch a regression | 5B |
| DEP-2 | LangChain 1.x LCEL replaces every legacy import | implemented | Every legacy idiom is a hard `ImportError`, so there is no gradual migration path | 5B |
| DEP-3 | Ruff for lint and format; strict mypy deferred | implemented | No type checking on the backend | 6 |
| DEP-4 | ESLint 9 flat config via `FlatCompat`, plus Prettier | implemented | A compat shim; shadcn `ui/` excluded from formatting | 6 |
| DEP-5 | `pyproject.toml` lives inside `python_backend/` | implemented | Backend tool config is not at the root where people look first | 6 |
| DEP-6 | Install npm packages through the user's registry mirror, via env var only | accepted | A fresh machine needs the env var or an `npm login` | 6 |
| DEP-7 | `package.json` is touched in three waves | implemented | The lockfile churns more than once, deliberately | 6 |

**Testing, quality & CI**

| id | Decision | Status | Trade-off | Depth |
|---|---|---|---|---|
| QA-1 | Tests mock the LLM at the DI seam; no key, no network | implemented (`b442e92`) | Proves **nothing** about answer correctness or that the model id resolves | 5B |
| QA-2 | Accept an unmeasured change in retrieval and answer quality | accepted | If quality drops, the only remedy is reverting one large commit | 6 |
| QA-3 | Delete the accuracy claim; rebuild the eval as its own PR | deferred | The project temporarily has **no** published accuracy number | 5B |
| QA-4 | CI gate: typecheck, lint, build, pytest, secret scan | accepted | **Not written. There is no `.github/` at all**, so every dependent gate has nowhere to run | 5B |

**Process & repo hygiene**

| id | Decision | Status | Trade-off | Depth |
|---|---|---|---|---|
| PROC-1 | Plan before execution; planning artifacts separate from code | accepted | Planning artifacts go stale; `.team/` is clutter if never pruned | 6 |
| PROC-2 | Small local commits, one per coherent change | implemented | Nothing is backed up off-machine until a push happens | 6 |
| PROC-3 | Per-repo personal GitHub credential helper | implemented | A fresh clone must reconfigure it | 6 |
| PROC-4 | Repo hygiene baseline + junk removal | implemented | Deleted files are only recoverable from history | 6 |
| PROC-5 | Eight work packages, three waves, frozen interface contracts | implemented | Not true parallelism; a mid-flight interface change needs coordination | 6 |
| PROC-6 | Measurement spikes live outside the repo and are labelled as spikes | accepted | Measurement code is not reviewable or re-runnable later | 6 |
| PROC-7 | Treat downloaded data as untrusted; do not re-download | accepted | The local snapshot ages silently | 6 |
| PROC-8 | Record every decision with its rejected alternatives | implemented · **partially met** | Writing cost. The *originals* lived under gitignored `.team/`; the copies are tracked now. But the rule is not fully kept: **49 of the 95 register entries record no alternatives and 17 record no trade-off**, including `DEP-2`, `FE-11`, `QA-4`, `PROD-7` and `PROC-8` itself | 5B |

**Product & business**

| id | Decision | Status | Trade-off | Depth |
|---|---|---|---|---|
| PROD-1 | Verdict: a strong portfolio project, not a viable business as built | accepted | Deflating — and liberating: it licenses optimising for craft over growth | 6 |
| PROD-2 | Beachhead: content creators and small-media stat desks — provisionally | proposed | Nobody has counted the segment; two internal analyses disagree ~10× on size and price | 6 |
| PROD-3 | Position as "the cricket stat you can publish" | accepted | Narrows the audience deliberately | 6 |
| PROD-4 | Strategic noes, written down | accepted | Forgoes live data, official feeds and the segments with proven willingness to pay | 6 |
| PROD-5 | Monetisation: usage-based API first, prosumer subscription second, ads rejected | proposed | Needs accounts, metering, quotas and billing — 3–4 weeks nobody scheduled | 6 |
| PROD-6 | Four days of kill tests before any further code | accepted | Delays code by four days | 6 |
| PROD-7 | ≥85% correct at ≥70% coverage, ≤2% confidently wrong | proposed | A less impressive headline, and coverage must now be measured too | 5B |
| PROD-8 | Build on open data only; word any SLA as pipeline fidelity | accepted | No live data, no official feeds; attribution required on every surface | 6 |
| PROD-9 | Split the asset: publish 100 questions, hold the rest | proposed | A partially-published benchmark is less credible than a fully open one | 6 |
| PROD-10 | North star "Verified Answers Published", with pre-committed stop triggers | accepted | Unmeasurable until accounts and verification exist — it guides, it does not report | 6 |
| PROD-11 | Do not plan a March 2027 GA; the honest target is IPL 2028 | accepted | Loses the IPL 2027 season, the best distribution moment of the year | 6 |
| PROD-12 | The unconditional liability list, independent of any strategy | 2 of 4 implemented | **Key rotation (`SEC-2`) and the What-If relabel (`LLM-13`) are still outstanding** | 6 |

---

## Part 5 — Decisions in depth

### 5A — The fifteen ADR decisions

Each links to its full ADR. ADR-0001…0012 are what the data/RAG initiative proposes; read ADR-0003
first, because 0004–0007 follow from it. ADR-0013, ADR-0014 and ADR-0015 were taken afterwards — read
**0013 after 0006/0007**, because it reverses the constraint they were argued from.

#### ADR-0001 — Cricsheet is the single source of truth → [full ADR](adr/0001-cricsheet-single-source-of-truth.md)

- **Context.** The shipped database is a legacy Kaggle export: 577 matches, ending 2016-05-29 — 46.4%
  of the matches Cricsheet publishes, **0% of the last ten seasons**, no Gujarat Titans, no Lucknow
  Super Giants. The user named four candidate sources.
- **Decision.** Cricsheet's IPL CSV2 archive plus `people.csv` are the *sole* source of match and
  ball-by-ball facts. No scraping of any site, recursive or otherwise.
- **Why (evidence).** Only Cricsheet satisfies coverage (1,243 matches / 295,732 deliveries / last
  match 2026-05-31), a licence that permits redistributing a derived database (ODC-By 1.0), **stable
  identifiers** (967 registry name strings → 964 registry ids, of which **812 are squad players** and
  151 are officials; 41 venue names → 36 venue ids — a name string is not an identity), and a
  hash-detectable refresh.
- **Alternatives.** Kaggle — auth-gated, licence varies per uploader, no registry, no change feed.
  `cricketdata` R package — ESPN-derived metadata only, author declines to relicense. Scraping —
  ESPNcricinfo's terms bar automated extraction *expressly including for developing an AI tool* and
  the edge 403s even on `robots.txt`; iplt20.com is prohibited by terms despite a permissive
  `robots.txt` (**`robots.txt` is not a licence**); and it is *unnecessary* — one 6.86 MB zip replaces
  ~2,487 requests for the same bytes.
- **Trade-offs.** Loses handedness and bowling style relative to the legacy database. Inherits a CSV
  format Cricsheet calls "an experiment". No SLA — it is volunteer-run.
- **Consequences.** Coverage doubles; refresh becomes mechanical; identity becomes an id, which is what
  makes ADR-0005 and the lexical resolver possible. **ODC-By imposes two obligations**: §4.3
  attribution on published answers *and* §4.2 licence text beside the conveyed artifact.
- **How to revisit.** If Cricsheet stops publishing, or if the user accepts an ESPN-derived attribute
  source to unblock fr-7 (see ADR-0012).

#### ADR-0002 — Deliveries from the combined CSV, matches from the info files → [full ADR](adr/0002-combined-csv-for-deliveries-info-files-for-matches.md)

- **Context.** The archive ships the same deliveries twice — `all_matches.csv` and 1,243 per-match
  files — plus 1,243 `_info.csv` siblings. The register recorded this as **open item 1: no decision
  exists yet**.
- **Decision.** Deliveries from **one streaming pass over `all_matches.csv`**; the match dimension,
  squads and both registries from the **1,243 `_info.csv` files**. The per-match *ball* files are used
  for nothing at all.
- **Why (evidence).** The two delivery packagings are content-identical: 295,732 rows each, same 1,243
  match ids, zero per-match row-count deltas, identical row *order*, and the same SHA-256 over sorted
  rows (`35eccfc3…`); the 351,486-byte difference is *exactly* 1,242 repeated 283-byte header lines.
  But `all_matches.csv` carries **no match metadata whatsoever** — toss, city, officials, result
  method, D/L, eliminator, player-of-match, target, super-over markers, 27,909 squad rows, and the
  archive's only stable identifiers exist *solely* in the info files, with no consolidated equivalent.
- **Alternatives.** Combined only (loses identity, forces string matching). Per-match only (2,486 file
  opens for byte-equivalent rows).
- **Trade-offs.** Two parse paths to keep in sync, and reconciliation rules where sources disagree.
- **Consequences.** 36 MB peak RSS streaming vs **485 MB** materialised — and 485 MB does not fit the
  box, so streaming is the only option, not an optimisation. One reconciliation is already a
  *deletion*: the delivery row's `venue` string disagrees with the match info file in **845 of 1,243
  matches (68%)**, so it is dropped.
  **The trap:** `all_matches.csv` dates are ISO in 295,732/295,732 rows; `info,date` is
  slash-separated in 1,245/1,245 with zero ISO. Since `/` sorts above `-`, a lexical
  `date <= '2016-05-29'` filter against the info form returns **517 matches instead of 577** — losing
  the whole 2016 season, silently.
- **How to revisit.** If Cricsheet publishes a consolidated info file, or if the JSON archive becomes
  primary — then re-measure, do not assume.

#### ADR-0003 — A model-first star schema whose derived columns are the semantic layer → [full ADR](adr/0003-model-first-star-schema-derived-semantic-columns.md)

**This is the load-bearing decision of the entire initiative.**

- **Context.** The measured defect is **wrong cricket, not missing rows**. Executed against the
  *shipped* database — so attributable to the corpus alone, not to any data-source change:

  | Bowler | Corpus economy | Correct | Corpus average | Correct |
  |---|---:|---:|---:|---:|
  | Zaheer Khan | 7.04 | **7.56** (+7.4%) | 22.27 | **26.84** (+20.5%) |
  | Lasith Malinga | 6.00 | **6.67** (+11.2%) | 15.14 | **17.80** (+17.6%) |
  | Harbhajan Singh | 6.63 | **7.00** (+5.6%) | 23.67 | **26.21** (+10.7%) |

  The denominator counts wides and no-balls as balls bowled while the numerator omits the extras the
  bowler is charged for — both errors push economy the same way. Run-outs are credited to the bowler
  (Zaheer: 107 claimed, 92 bowler-credited). **7 of 58 examples carry that body; 27 of 58 are four
  templates with a name substituted**, so at `rag_k=4` this is what retrieval keeps returning.
- **Decision.** A star schema — one `delivery` fact, six dimensions, five materialised rollups, one
  `provenance` table — in which the cricket definitions are **typed `NOT NULL` derived columns**
  computed once in the ETL, with the raw components kept beside them: `is_legal_ball` (the *over*
  denominator), `is_ball_faced` (the *strike-rate* denominator — **not the same thing**),
  `runs_conceded_by_bowler` (bat + wides + no-balls + penalty, **not** byes/leg-byes),
  `is_bowler_wicket`, `phase`, `is_four`/`is_six`/`is_dot`.
- **Why (evidence).** Candidate A's gate ("rebuilt must equal legacy") would *certify 7.04 as
  correct*. A glossary asks the model to prefer prose over a worked example. Only typed columns make
  the error class **unexpressible**: `SUM(is_legal_ball)` cannot accidentally include a wide the way
  `COUNT(*)` can. The schema also renders cheaply enough to stuff whole — ~**981 tok** measured over a
  14-table list, which is what made ADR-0006 thinkable (ADR-0006 has since retired the
  981-vs-983 comparison as inside its own ±15% error bar, and the specified schema is now 17 tables).
- **Alternatives.** Rebuild the legacy schema (preserves the bug; 458–491 ms hot path ≈ 4.6–4.9 s at
  10× against a 2,000 ms watchdog; composite key cannot represent 28 multi-extra deliveries or 545
  multi-fielder dismissals). Glossary only (prose loses to an exemplar). Denormalised wide table
  (78.6 vs 37.9 MB, and it re-imports the 60-venue / 19-team ambiguity into the fact).
- **Trade-offs.** **The corpus is re-authored, not migrated** — 120–180 new pairs, and that, not the
  ETL, is the critical path. **Centralising semantics centralises the blast radius**: one wrong flag
  reaches every answer.
- **Consequences.** Hot path 0.88 ms (227× margin at 10×). Raw components kept beside every flag so
  any flag is recomputable and a mistake is auditable. Four test files and two behavioural sites pin
  the old coverage claim and must change together.
- **How to revisit.** If the accuracy gate does not move — P1 flat and P2 below 85% — the thesis that
  semantics belong in the schema is wrong, and the effort should go to the corpus alone against the
  existing schema.

#### ADR-0004 — Materialised rollups, not SQL views → [full ADR](adr/0004-materialised-rollups-not-views.md)

- **Context.** Most questions are per-innings or per-player-season aggregates over 295,732 rows, on a
  0.1 CPU box with a 2,000 ms watchdog.
- **Decision.** Five rollups materialised by the ETL and shipped in the artifact
  (`agg_batting_innings` 18,842 · `agg_bowling_innings` 14,734 · `agg_innings_total` 2,514 ·
  `agg_batting_player_season` 6,167 · `agg_bowling_player_season` 5,470, both by phase), rebuilt whole
  every build.
- **Why (evidence).** **116.9 ms** for a view against **0.88 ms** for a rollup on the same shape — and
  96.41 ms against the raw fact. A view costs 0 bytes *and* 0 speed, because SQLite inlines it and the
  scan still happens; at 10× that is ~1.2 s of a 2,000 ms budget for one question.
- **Alternatives.** Views (above). Raw-fact scans (the fallback, not the path).
- **Trade-offs.** Extra bytes in a committed artifact, and a second place a definition can be wrong.
- **Consequences.** The watchdog stays at 2,000 ms rather than being raised to 8–10 s. Rollup-vs-fact
  equality becomes a cheap, mechanical CI assertion and therefore a real gate. Indexes stay
  **derived** — each `delivery` index is 2.7–4.8 MB, so the artifact ships index-free and indexes are
  built in the Docker layer in 0.33 s.
- **How to revisit.** If a question shape outside the rollups becomes common and the raw fallback
  approaches the watchdog, add a rollup — the hot-shape CI timings are the detector.

#### ADR-0005 — Integer surrogate keys, Cricsheet id as a natural key → [full ADR](adr/0005-integer-surrogate-keys-cricsheet-natural-key.md)

- **Context.** Five player references per fact row across 295,732 rows, in an artifact committed to
  git. Name strings cannot be keys — 967 strings map to 964 people, and Cricsheet's own
  `Arshad Khan (2)` shows its collision handling.
- **Decision.** Integer surrogate PKs on every dimension, with the Cricsheet registry id kept as a
  `UNIQUE` natural-key column. Surrogates assigned **deterministically** (ordered by natural key),
  never `AUTOINCREMENT`.
- **Why (evidence).** Text ids as fact foreign keys measure **49.82 MB** against **39.53 MB** — 23%
  larger for no gain. Determinism is what makes ADR-0009's checksum contract possible at all.
- **Alternatives.** Text ids throughout (23%). Surrogates with the text id discarded (no refresh
  anchor, no `key_cricinfo` join path).
- **Trade-offs.** Raw rows need a join to be meaningful; the deterministic assignment rule is an
  invariant a contributor can break silently.
- **Consequences.** 39.53 MB raw / 8.91 MB gzip against 12.79 MB legacy at 2.2× fewer matches.
  Dimension renames are expressible without touching the fact: 19 team strings → **15** franchises with
  explicit boundaries (Daredevils → Capitals 2019, Kings XI → Punjab Kings 2021, Bangalore →
  Bengaluru 2024, Rising Pune Supergiant → Supergiants; Deccan Chargers and Sunrisers Hyderabad stay
  **distinct**, which is why it is 15 and not 11), and the **41 info-file venue names → 36 registry
  ids** (plus 42 delivery-row spellings that need a reviewed `venues.csv` and are audit input only).
- **How to revisit.** Only if something external ever stores a `player_id` — it should store
  `cricsheet_id` instead.

#### ADR-0006 — Delete table selection; stuff the whole schema → [full ADR](adr/0006-delete-table-selection-stuff-whole-schema.md)

- **Context.** A dataset-selection LLM call, fed by 32 examples with `sql: null`, picks which tables to
  describe — to keep the prompt small.
- **Decision.** Delete `agents/dataset_selection.py` and `data/table_selection_examples.json`. Render
  the whole schema — **17 tables** (`provenance` excluded; DESIGN.md §Schema enumerates 18) — into every
  `sql_generation` prompt. Add a **CI assertion on the rendered token count**; the 1,200 threshold is
  **provisional**, because it was set against a 981-token measurement taken over a *smaller* 14-table
  list.
- **Why (evidence).** The stage spends two LLM calls (1 chat, 1 embed) and a prompt of its own, and it
  can silently omit a table the question needs — which is the confidently-wrong failure class nfr-1
  exists to catch. `/query` goes from 3–5 chat + 2 embed to **2 chat + 1 embed**, and the index loses 56
  documents. The schema's own cost (~981 tok at 14 tables, `chars ÷ 4`, **±15%**) is cheap enough to
  stuff but is **not** the argument: ADR-0006 retired the 981-vs-983 comparison, because a 0.2% gap
  inside a ±15% error bar between two non-like-for-like schemas decides nothing.
- **The original reason is dead; the decision is not.** The ADR was first argued from "**calls, not
  tokens, are the binding limit**", which
  [ADR-0013](adr/0013-llm-provider-groq-primary-gemini-embeddings.md) reversed on 2026-12-18 — the
  primary provider is now TPM-bound (~8K/min). Read the structural argument instead: the stage can
  silently omit a table, and *a deleted call is a deleted prompt* — it spent instructions and exemplars
  of its own, so deleting it helps the budget that now binds. That is a strictly better argument than
  either the original one or the retired 981-vs-983 number. What does **not** survive is the
  "spending 5,000 extra prompt tokens to delete one call is a good trade" corollary this ADR leaned on
  to let ADR-0007 add stuffed context. See Part 2.8 and ADR-0007 below.
- **Alternatives.** Keep it (two calls, silent-omission failure). Heuristic selection (a second
  semantic layer with the same silent failure — and under a token budget, trimming stuffed context buys
  the same tokens without one).
- **Trade-offs.** Prompt grows from 4,336 to ~8,500–9,700 tokens. Every added token is schema truth, a
  denominator or a coverage caveat — which beats a 5th and 6th exemplar at ~770 tok each. (Stuffing the
  whole pair corpus would be ~81,000 tok, which is why retrieval stays.) Against ~8,000 TPM that growth
  is no longer free: **one question plus a repair attempt is roughly a whole minute's allowance.**
- **Consequences.** One fewer failure mode, one fewer corpus, half the index — but **it also deletes
  the only intent classifier**, which ADR-0007's metadata filter depends on. That is an *ordering
  constraint*: the resolver takes over the filter **before** the stage is deleted.
- **How to revisit.** If the rendered schema exceeds ~1,200 tokens (the CI assertion fires), or if the
  ~8K TPM figure turns out to be materially higher once a real Groq key exists. The ADR's original
  second trigger — "if Gemini's free-tier RPM turns out to be generous" — is **answered and void**: it
  is ~20 requests/day/model/project, and Gemini is no longer the primary provider (ADR-0013).

#### ADR-0007 — Index only NL→SQL pairs; stuff the rest; resolve entities lexically → [full ADR](adr/0007-index-only-nl-sql-pairs.md)

- **Context.** "Make the RAG pipeline genuinely good" invites indexing everything. Each indexed
  document costs embedding calls (RPM), ~28 KB RAM, and ~11 µs/query.
- **Decision.** **Exactly one document type is indexed**: a question paired with the SQL that answers
  it, 120–180 of them. Glossary (~2,400 tok), table docs (~1,540), coverage notes (~1,400) and the
  whole schema (~981 tok measured at 14 tables; 17 now specified) are **stuffed**. Entities are
  resolved **lexically** against SQL dimensions. Narratives are out of scope; deliveries are never
  embedded.
- **Why (evidence).** Question-only embedding, because `question + SQL` made ~97% of each embedded
  string identical CTE boilerplate and similarity ranked by SQL *shape*. Hybrid rather than dense-only,
  because the discriminating tokens (`death overs`, `super over`, `2016`, `at Chinnaswamy`, `vs`) are
  exactly what embeddings blur. Lexical resolution because it scored **40/40 top-1 at zero embedding
  calls** and fails *legibly*. Chunking: *a chunk is the unit you want injected whole* — these are
  atomic records, so no splitting and **no overlap**, because **half a CTE teaches a syntax error**.
- **Alternatives.** Index everything (7,010 narrative docs = 205 MB resident, 826 ms/query at 10×,
  41% of the budget before the model is called). Stuff everything (~81,000 tok).
- **Trade-offs.** ~5,340 stuffed tokens on every question; hand-written paraphrases are authoring work.
- **Premise re-opened (2026-12-18).** "Each indexed document costs embedding calls (RPM)" was the
  reason to stuff rather than retrieve. Under [ADR-0013](adr/0013-llm-provider-groq-primary-gemini-embeddings.md)
  embedding calls are cheap — they run on Gemini's separate ~20/day budget, once per deploy, cached —
  while the ~5,340 stuffed tokens are paid against a ~8,000-token *minute* on every single question.
  **The trade has reversed sign**: the glossary, table docs and coverage notes are now the expensive
  part of this design and the index is the cheap part. This must be re-argued before `DATA-*` starts;
  the lexical resolver and the question-only embedding are unaffected.
- **Consequences.** ~720 vectors = 2.11 MB float32 / 19.7 MB in `InMemoryVectorStore`, under the
  ~1,500-vector rewrite ceiling, so `RAG-1` stands. **Mandatory**: a fixture test asserting non-zero
  FTS5 hits, because a bare multi-term `MATCH` is an implicit AND and returns silent zero recall.
- **How to revisit.** If recall@4 is weak, add paraphrases before adding document types. Ablate
  k ∈ {2,4,6} and hybrid-vs-dense separately so contributions stay distinguishable.

#### ADR-0008 — Ball-by-ball facts stay in SQL, never embedded → [full ADR](adr/0008-facts-stay-in-sql-never-embedded.md)

- **Context.** The project is widely called a "RAG pipeline", which invites embedding the 295,732
  deliveries. The user asked for this to be argued with evidence, or argued against.
- **Decision.** Facts live in SQLite and are never embedded. The index holds exemplars only.
- **Why (evidence).** Five reasons, four numeric: **arithmetic not recall** (there is no k for which
  top-k equals `GROUP BY`); **memory** — 295,732 × 768 × 4 B = **908 MB**, 1.8× the whole instance,
  ~8 GB in `InMemoryVectorStore` form, against 39.53 MB of `mmap`'d SQLite; **latency** — 3.25 s
  locally, **~32.5 s** at 10×, against **0.88 ms**; **exactness is the product**; **freshness** — rows
  re-ingest in 1.2 s, an index must be re-embedded with a window of disagreement. And the sixth, which
  settles it for *this* codebase: the measured failure is a retrieved example whose SQL computes the
  wrong number — **moving facts into the retriever would not have prevented a single observed error.**
- **Alternatives.** Embed deliveries (above). Embed 7,010 summary documents — 205 MB, 826 ms/query, and
  6,642 of them serve a route the research says to build last; it also loses arbitrary aggregation.
- **Trade-offs.** **Everything rides on text-to-SQL accuracy**, the project's weakest number. Fuzzy
  questions ("which innings felt like a collapse") are unanswerable.
- **Consequences.** Every answer is re-derivable, diffable in an eval, and citable. An empty result set
  is a valid answer (`LLM-9`), not a retrieval failure.
- **How to revisit.** **After the accuracy gate passes**, not before — and then over *narrative*
  documents, which is a second product.

#### ADR-0009 — Committed gzip; reproducibility is a checksum contract → [full ADR](adr/0009-committed-gzip-checksum-reproducibility.md)

- **Context.** 39.53 MB raw / 8.91 MB gzip has to reach a 512 MB box with no paid disk that sleeps
  every 15 minutes. And "reproducible" needs a definition precise enough to assert.
- **Decision.** Commit `python_backend/data/wicketwise.db.gz`, index-free; gunzip and build indexes in
  the Docker build stage. **Reproducibility = identical row counts and per-table checksums over
  sorted rows. File bytes explicitly not promised.** Six ETL stages (extract → stage → transform →
  load → validate → publish) in one script the web process never imports.
- **Why (evidence).** Byte-identity would produce **false failures** — SQLite page layout varies by
  library version, so the gate would fail for reasons unrelated to the data. A Release asset
  reintroduces a build-time network dependency for a 9 MB fetch. LFS was already rejected (`DATA-1`).
  Building at container start means rebuilding on 0.1 CPU while a user waits.
- **Alternatives.** Release asset · LFS · runtime download · build-at-image-time · byte-hash gate.
- **Trade-offs.** ~9 MB of permanent history per refresh, ~85 MB over five years at 1–2 refreshes/year.
- **Consequences.** `git clone` + `docker build` reproduces the deployment with no credentials and no
  network. **A failed validation deletes the candidate and leaves the previous artifact published.**
  Four blocking validation axes: completeness (295,732 / 1,243 / 2,514 / 401,738 runs), uniqueness,
  validity (**ISO-8601 dates**, 41→36 venues, 19→15 franchises, every participant in that match's
  squad — measured 0 violations), consistency (rollups = facts, plus the legacy cross-check).
  **Rollback is one env var**: the new database is a new file, nothing is migrated in place.
  ODC-By **§4.2** now applies as well as §4.3, because the database itself is conveyed.
- **How to revisit.** **Stated escalation trigger**: move to a GitHub Release asset when committed
  artifact history exceeds **100 MB**, or when refreshes exceed twice a year.

#### ADR-0010 — Retrieval index outside the LLM-facing database → [full ADR](adr/0010-retrieval-index-outside-llm-facing-database.md)

- **Context.** Hybrid retrieval needs a lexical leg. FTS5 is the obviously right one — 0.65 MB, zero
  new dependencies, zero resident RAM, 0.07–2.5 ms, already compiled into the bundled SQLite 3.53.3.
  But the shipped guard **denies `MATCH`**.
- **Decision.** Adopt FTS5 **in a separate file behind a separate connection** the text-to-SQL
  authorizer never sees. **The guard is not widened anywhere in this design.**
- **Why (evidence).** Measured: the query dies with `authorizer denied action=19
  target='data_version'`, because FTS5 requests `PRAGMA data_version` — and `SEC-1` records that a
  PRAGMA-dependent shape is *blocked by design* and **"that is the intended trade"**. A separate
  connection costs nothing — verified. Beyond the authorizer, separation means a generated `SELECT`
  **cannot return document bodies as result rows**.
- **Alternatives.** Widen the authorizer (reverses a security decision to buy a retrieval
  convenience — Candidate C did this and it counted against it). Dense-only (measurably weak here).
  Pure-Python BM25 (another resident structure to reproduce what FTS5 does in 0.65 MB).
- **Trade-offs.** Two SQLite files to ship and keep in step.
- **Consequences.** `SEC-1` stands unchanged, so the audit trail stays coherent. Fuse legs by
  **reciprocal rank fusion**, not score normalisation — cosine and BM25 are not comparable scales.
- **How to revisit.** If a genuinely needed query shape is blocked, widen the allowlist **deliberately
  and with a test for the new shape** — never by loosening the guard.

#### ADR-0011 — The parity harness is a regression detector, not a gate → [full ADR](adr/0011-parity-harness-is-a-regression-detector.md)

- **Context.** The rebuilt and legacy databases overlap on 2008–2016 — the only before/after
  comparison available. But the compatibility candidate's gate was "rebuilt must equal legacy", and
  legacy-identical includes 7.04 where 7.56 is correct.
- **Decision.** The harness runs every build over the overlap; **every delta needs a written cause**,
  and *"deliberate semantic correction"* is an allowed cause alongside *"Cricsheet has 8 more
  deliveries and 53 more runs"*. **It cannot block a correction.** Acceptance is nfr-1, measured on a
  frozen 80-question gold set with gold SQL *and* gold result rows, scored on **result-row exact
  match**.
- **Why (evidence).** Reference points: 577 matches, 6,727 wicket rows, 7,469 extras rows, deliveries
  within +8, runs within +53. Partitions: **P1** era-invariant (40, no regression) · **P2** newly
  answerable (20, **0% by construction** — the rows do not exist — target ≥85%) · **P3** honesty (20,
  where an explicit *"not held"* scores as **correct**). P2 is the only unarguable before-number the
  project has; P3 is what stops "I don't know" being answered as "0".
- **Alternatives.** Parity as the gate (certifies the bug). Drop the harness (throws away the only
  cross-source check).
- **Trade-offs.** Every delta needs human judgement, so this is not fully automatable; the allowed-cause
  list must stay short or it becomes a rubber stamp.
- **Consequences.** It already earned its keep on something unrelated to economy rates: an
  appearance-count audit of ADR-0012's port found 458 of 461 correct and **3 wrong** — including
  **Ankeet Chavan, 2 legacy appearances against 13 rebuilt**, a false attribution that *collision
  detection cannot catch*, because the other player resolved to nothing rather than colliding.
- **How to revisit.** **There is no CI at all** — no `.github/` exists, though the register records
  `QA-4` and `RAG-7` as implemented. **Code outranks prose: standing up CI is task one**, because
  every gate here otherwise has nowhere to run.

#### ADR-0012 — Missing attributes are an `'Unknown'` row, never `NULL` → [full ADR](adr/0012-unknown-lookup-row-for-missing-attributes.md)

- **Context.** Risk K1: Cricsheet carries **no handedness and no bowling style for anyone**; the legacy
  database has `Batting_hand` for 469 players and `Bowling_skill` for 426. The design candidate's
  claimed 469/469 port was **refuted** — legacy full names match Cricsheet initial-forms on only 61 of
  469 (13%) by the stated method.
- **Decision.** `batting_hand` and `bowling_style` are dimensions containing an explicit `'Unknown'`
  row; player rows point at it rather than carrying `NULL`. Every player carries `attr_source NOT
  NULL` and `appearances NOT NULL`. The port ceiling is **461 of the 812 squad players (56.8%)** behind
  a reviewed override file — the denominator is the squad universe, not the 964 `registry,people` ids.
- **Why (evidence).** With `NULL` and an `INNER JOIN` the row **silently disappears**. Today's exposure
  is tiny — 1 of 331 bowlers, 7 of 136,590 deliveries — but it scales with the gap: at ~351 unknown
  players (812 − 461) it would silently delete **43%** of the population from the answer.
  Delivery-weighted batting-hand coverage is **77.9% overall: 99.8% pre-2016 but only 59.1%
  post-2016**, so 41% of modern deliveries have no handedness. The justification is **prospective, and that is the honest framing.**
- **Alternatives.** `NULL` + `INNER JOIN` (silent deletion). `NULL` + `LEFT JOIN` discipline (relies on
  a *model* choosing `LEFT JOIN` every time — exactly the prompt-space reliance ADR-0003 removes).
- **Trade-offs.** `'Unknown'` is groupable, so "the most common bowling style is Unknown" is now a
  possible answer — mitigated by the stuffed coverage notes.
- **Consequences.** P3 of the gold set can score an explicit "not held" as correct. fr-7 (matchup
  queries) stays a **stretch goal blocked on a user decision**, not an engineering task.
- **How to revisit.** The open question: adopt the `cricketdata` CRAN snapshot (`player_meta`,
  16,101 × 11, as at 2025-03-24, zero requests to ESPN) with full attribution — recommended for a
  portfolio deployment — or hand-curate a CSV for the players actually queried if there is any
  commercial intent. **Never backfill by guessing**; a guessed attribute is a confidently wrong answer
  with extra steps.

#### ADR-0013 — Groq primary; a new Gemini key for embeddings and fallback → [full ADR](adr/0013-llm-provider-groq-primary-gemini-embeddings.md)

*Also `LLM-15`. Accepted by the owner 2026-12-18; nothing implemented — tasks `LLM-1`…`LLM-7` in
[`planning/06-llm-provider.md`](planning/06-llm-provider.md).*

- **Context.** Both original Gemini keys are committed to this **public** repo and Google does not
  auto-revoke them (`SEC-2`). And the free tier moved: ~**20 requests/day per model per Cloud project**
  against ~4–6 calls per question is **~4 questions/day**. The constraint stays *free, no card*, which
  rules out GitHub Models (retired), Mistral (no free API), SambaNova (retired) and Cerebras (card).
- **Decision.** Groq (`openai/gpt-oss-120b`) for all deterministic chat and prose; **Gemini on a new
  key in a new Cloud project** for embeddings (`models/gemini-embedding-001`, which Groq has no product
  for) and as the 429/outage fallback. Ids stay in env vars (`LLM-3`); `/health` reports provider and
  model.
- **Why (evidence, all vendor-documented and *unverified* — there is still no valid key of any kind).**
  ~1,000 req/day vs ~20; an OpenAI-compatible API keeps Cloudflare and OpenRouter reachable without a
  second rewrite; the provider boundary is already one file (`llm.py`) behind `BE-3`'s DI seam.
- **Alternatives.** Gemini-only on a new key (~4 questions/day; rejected as primary, kept as fallback).
  Cloudflare Workers AI (**the only candidate covering chat *and* embeddings from one account** —
  rejected only on opaque "neuron" budgeting; the designated next move). OpenRouter `:free` (50
  req/day account-wide — worse per question than Gemini).
- **Trade-offs.** Two vendors, two dashboards, two failure modes; a Groq outage degrades to a ~20/day
  cliff, not gracefully. Free tiers may log or train on prompts, so the UI needs a "don't enter
  personal information" line.
- **Consequences — the big one.** **Tokens replace calls as the binding constraint**, which re-opens
  ADR-0006's stated reason and ADR-0007's whole stuffing strategy. The arithmetic is in Part 2.8: one
  proposed `sql_generation` prompt (8,500–9,700 tok) exceeds the entire ~8,000-token minute. Re-arguing
  ADR-0007 against a token budget is a **prerequisite** for `DATA-*` and `LLM-1`…`LLM-7`.
- **How to revisit.** Task `LLM-6` records tokens per question on the first live deploy. If one
  question exceeds the per-minute budget: Cloudflare Workers AI first (a config change), then cutting
  stuffed context (a design change) — in that order.

#### ADR-0014 — Route segments carry feature identity → [full ADR](adr/0014-route-based-frontend-navigation.md)

*Also `FE-14`. **Proposed**, awaiting owner approval of
[`planning/05`](planning/05-frontend-ux-and-navigation.md); `src/` untouched.*

- **Context.** `dashboard/page.tsx` selects eight features with `useState` and imports all eight panels
  at the top. **Nine of the high/medium navigation defects are one problem**: nothing is bookmarkable
  (N-01), Back exits the dashboard to the login page (N-02), `next/link` is never imported so there is
  no modifier-click or prefetch (N-03), the `sidebar_state` cookie is written and never read (N-07),
  feature switches are silent to a screen reader (N-10), and `<h1>` plus `document.title` are identical
  on every screen (N-11).
- **Decision.** `/dashboard/<slug>` segments — `summary`, `h2h`, `ask`, `what-if`,
  `history/{insights,queries}`, `about`, `contact` — with slugs declared **once** in `src/lib/nav.ts`,
  submitted inputs in search params, and `dashboard/layout.tsx` as a Server Component hosting the
  header, nav and a slug-keyed request store.
- **Why (evidence).** Weighted scoring (`05` §4.1): **Routes 4.35 vs Workspace 3.65**, decided on the
  execution model rather than elegance — routes decompose into 30–60-minute junior-sized units with a
  clean revert at every step. Two correctness notes earned their keep: a `searchParams`-reading
  `page.tsx` is **always dynamically rendered** and its `generateMetadata` costs a round trip per
  switch; and Workspace's claim that params avoid remounting shared chrome **is equally true of
  routes**, because a layout does not remount across sibling segments — which removed the main
  technical argument for params.
- **Alternatives.** Workspace + ⌘K (best discoverability and mobile UX, but four novel components and a
  hand-rolled combobox — *the most likely thing in either plan to ship subtly broken* — sitting on the
  critical path in front of nine high-severity bugs). `?feature=` as a minimal patch (pays for the URL
  without getting the App Router conventions).
- **Trade-offs.** 8 segments × up to 3 convention files; a bad URL becomes a 404; per-slug store state
  must be bounded.
- **Consequences.** **This supersedes `FE-11` in proposal** — `FE-11`'s own revisit trigger ("if
  shareable deep links become a requirement") fired when the owner asked for shareable results. It also
  makes the dashboard **crawlable for the first time**, so `robots: { index: false, follow: false }`
  must ship in the *same commit* as the cut-over. Shared links **pre-fill and wait**: auto-running
  would let one pasted link burn the rate-limit budget and trigger an unrequested cold start.
- **How to revisit.** If a fifth or sixth top-level feature arrives and the sidebar stops fitting one
  unscrolled group, re-evaluate the palette-first design. Note that **N-12 is untouched**: `/dashboard`
  still has no guard, and routing makes the unguarded surface more reachable, not less (`SEC-5`).

#### ADR-0015 — `--input` split from `--border` for WCAG 1.4.11 → [full ADR](adr/0015-split-input-token-from-border-token.md)

*`05` §10's **ADR-B**, promoted 2026-12-20. **Proposed**, awaiting owner approval of
[`planning/05`](planning/05-frontend-ux-and-navigation.md); `src/` untouched. Implemented by task
`FE-UX-1` (Phase 0), which lands **before** ADR-0014's routing work.*

- **Context.** The owner's "the text boxes look wrong" was measured (`05` §2.1): input border contrast
  **1.24:1 light / 1.15:1 dark against a required 3.0:1** — the only Level AA contrast failure in the
  audit. Root cause: `globals.css` gives `--border` and `--input` identical values in both palettes, so
  the four `border-input` controls (`input`, `textarea`, `select` trigger, `outline` button) inherit a
  **divider** colour. Dividers are exempt from 1.4.11; control boundaries are not.
- **Decision.** Keep `--border` decorative and give `--input` its own value — light `220 9% 52%`
  (**3.91:1**), dark `220 13% 46%` (**4.00:1**) — chosen against the *worst* surface a control can sit
  on (background, `--muted`/`--secondary`, sidebar), with stated floors of `220 9% 56%` and
  `220 13% 42%`. `color-scheme` is declared in CSS, following the theme class, not via Next's static
  `viewport.colorScheme`.
- **Why (evidence).** Measured contrast on every surface, not just `--background`: a token that passes
  at 3.9:1 on the page and fails at 2.8:1 inside a panel is a token that fails. Blast radius is four
  consumers, because `* { @apply border-border }` still uses `--border`.
- **Alternatives.** Raise both tokens (rejected — every divider and card outline in the app darkens to
  fix four controls). Per-component border overrides (rejected — hardcodes a colour the token exists to
  own, and the next control re-introduces the bug).
- **Trade-offs.** Forms look **heavier** than stock shadcn/ui — a deliberate correctness trade, to be
  stated in the commit body so it is not "fixed" later. Two tokens now stay distinct by discipline:
  nothing in the build enforces it, and **there is no CI at all** (no `.github/`, see lesson 4), so the
  comment block above each pair is the only tripwire.
- **How to revisit.** Re-measure on any new surface a control lands on, or if the palette is
  re-authored wholesale; the floors exist to make that check cheap.

### 5B — Load-bearing decisions already on the record

#### HOST-1 — Backend runs on Render Free

- **Context.** The backend needs a free, **card-free** host that can run a Docker image with a LangChain
  + google-genai working set estimated at 300–700 MB.
- **Decision.** Render Free (512 MB, 0.1 CPU, sleeps after 15 min, ~1 min cold wake) via `render.yaml`
  + `python_backend/Dockerfile`.
- **Why.** User choice: no credit card on file. Research shows Render Free is one of only two card-free
  picks; Render supports Docker on all tiers and a declarative blueprint, so deploys are reproducible
  from the repo.
- **Alternatives.** Cloud Run 1 GiB (best technical fit — **rejected: the free tier still requires a
  billing account**), Fly.io (card), Northflank (card), Azure Container Apps (card), HF Spaces
  (`HOST-3`), PythonAnywhere (`HOST-4`), Koyeb (too small, region-limited), Railway (30-day trial),
  Oracle Always Free (you own the OS and TLS).
- **Trade-offs.** 512 MB sits *at or under* the estimated working set, so **OOM is a live risk** —
  dropping `chromadb` (`RAG-1`) is what makes 512 MB plausible at all. 0.1 CPU makes embedding and SQL
  work slow. 750 instance-hours and 5 GB bandwidth per month.
- **Consequences.** Every architectural number in this document is downstream of these two limits.
- **How to revisit.** On a real OOM (watch for 502s right after the model/index build) the ladder is
  Fly.io 512 MB → Cloud Run 1 GiB, both card-gated. Before paying: lower `EMBEDDING_DIMENSIONS` below
  768 and shrink the cached index.

#### HOST-5 — Frontend runs on Vercel Hobby

- **Context.** Next.js 15 App Router with `'use server'` actions making multi-second LLM round trips.
- **Decision.** Vercel Hobby, Git integration from the personal GitHub account.
- **Why.** Native server actions on the Node runtime, **300 s max function duration** (comfortably
  covers an LLM round trip), 100 GB transfer, 1 M invocations, **no sleep, no card**. Hobby teams
  cannot connect Git-*organization* repos — this repo is under a personal account, so it works.
- **Alternatives.** Netlify Free (15 credits per production deploy against a 300-credit cap ≈ 20
  prod deploys/month — punishes iteration); Cloudflare Workers + OpenNext (128 MB isolate, 10 ms CPU
  per invocation — SSR throws "Exceeded CPU limit").
- **Trade-offs.** **Vercel ToS §4 restricts Hobby to personal/non-commercial use** — fine for a
  portfolio demo, contractually wrong the moment this is monetised or used by an employer. 4 CPU-hours
  of active CPU per month.
- **How to revisit.** Any monetisation (`PROD-5`) requires Pro or Netlify. Record the ToS constraint in
  the README so nobody discovers it after a launch.

#### LLM-1 — Chat model is `gemini-3.5-flash`, deliberately not a newer one

- **Context.** The app hardcoded `gemini-1.5-flash` in ~6 backend files plus `src/ai/ai-instance.ts:12`.
  That model retired 2025-09-24 — **every LLM call 404s today.**
- **Decision.** `gemini-3.5-flash`.
- **Why.** `langchain_google_genai` keeps an allowlist `_FIXED_SAMPLING_AND_NO_PREFILL_MODELS`
  (`chat_models.py:1689-1707`) of models whose `temperature`/`top_p`/`top_k` it **silently strips with
  a warning** — `3.5-flash-lite`, `3.6/3.7/3.8-flash` and the whole `gemini-4-*` family are all on it.
  Deterministic SQL generation needs `temperature=0` honoured (`LLM-4`), so plain `gemini-3.5-flash`
  is the newest model that still accepts it.
- **Alternatives.** `gemini-4-hydrogen` (the cookbook's free-tier default — sampling is fixed),
  `gemini-3.8-flash` and `3.5-flash-lite` (same), `gemini-2.0-flash` (retired 2026-06-01).
- **Trade-offs.** Not the newest or cheapest model; the allowlist must be re-read at every bump.
- **How to revisit.** **Before merge**, confirm the exact Developer-API id in AI Studio — the site
  403s automated fetchers, so this id is research-derived, not verified. **Do not "upgrade" it without
  re-reading the fixed-sampling allowlist.** Add a startup assertion that the configured model is not
  on that allowlist.

#### LLM-3 — Model ids and sampling are configuration, not constants

- **Context.** Model ids were string literals scattered across seven files — which is exactly how a
  year-dead model id survived in production.
- **Decision.** `GEMINI_CHAT_MODEL`, `GEMINI_EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS`, `LLM_TIMEOUT_S`,
  `LLM_MAX_RETRIES` are typed `Settings` fields.
- **Why.** Model retirement is a *recurring* event on a ~12-month cadence. The fix has to be an env-var
  change on the host, not a code change across seven files.
- **Alternatives.** One module-level constant (better than literals, still a code change + redeploy).
- **Trade-offs.** A wrong env value now fails at request time rather than at import — mitigated because
  `/health` and the first smoke query are the gate.
- **How to revisit.** Add the startup assertion described in `LLM-1`.

#### LLM-5 — One LLM owner: the Python backend; delete Genkit outright

- **Context.** `src/ai/flows/` and the FastAPI backend were two parallel LLM stacks answering the same
  questions. Worse: the backend's `ResultFormattingAgent` already returns finished Gemini-written
  prose, and `generate-summary.ts` / `head_to_head_analyzer.ts` fed that prose into a **second** Gemini
  call as if it were raw statistics — a paraphrase of a paraphrase that can fabricate numbers.
  `query_answering.ts` and `what_if_scenarios.ts` wrapped a single `fetch` in `defineTool`/`defineFlow`
  with no model involvement at all.
- **Decision.** Delete `src/ai/` entirely; replace all four flows with plain `'use server'` async
  functions.
- **Why.** Removes a whole LLM hop, a second API key on the frontend, and `genkit` +
  `@genkit-ai/googleai` (a package that **no longer exists under that name**) + `@genkit-ai/next` +
  `genkit-cli` + `tsx` + `firebase`. The backend owns the database, so it owns the LLM.
- **Alternatives.** Upgrade Genkit and keep both stacks; delete the Python backend instead (rejected —
  the backend owns the DB).
- **Trade-offs.** **A one-way door for frontend AI.** Any future client-side model call needs a plugin
  re-added. Read this as a product decision, not a silent cleanup.

#### LLM-7 — Treat free-tier rate limits, not cost, as the binding limit

> **Amended 2026-12-18 by [ADR-0013](adr/0013-llm-provider-groq-primary-gemini-embeddings.md)
> (`LLM-15`): the *kind* of rate limit reversed.** The headline — "the free tier, not the bill, is what
> you design against" — stands. The specific claim that **calls** are the scarce resource does not:
> **tokens are**, per minute *and* per day. Read the premise as inverted everywhere below, not merely
> qualified.

- **Context (as recorded).** Exact Gemini free-tier rate limits **could not be verified** — the docs
  moved to `aistudio.google.com/docs/*`, which 403s automated fetchers.
- **Decision (as recorded).** Plan around requests-per-minute: cap concurrency with a global
  `asyncio.Semaphore`, keep the per-question call count low, and treat Flex/Priority inference tiers as
  unavailable (paid-only).
- **Why (as recorded).** One user question can burn 4–6 API requests. On a free key, a handful of
  simultaneous users is a 429 storm long before it is a bill.
- **Trade-offs.** The concurrency cap means queueing under load on an already-slow box.
- **What changed.** The unknown is **closed**: Gemini is ~20 requests/day/model/project, so "cap
  concurrency" was never going to be enough — ~4 questions/day is a dead product. Groq is now the
  primary provider at ~1,000 req/day but ~**8,000 tokens/minute** *and* ~**200,000 tokens/day**, which
  at ~5,000–13,000 tokens per question is **~15–40 questions/day** — the request headline is never
  reached. So the semaphore still earns its place, but the thing it must protect is a **token**
  budget: prompt size, `RAG_K` and `PROMPT_MAX_ROWS` are now capacity knobs, not quality knobs.
- **Consequences.** The corollary this entry gave ADR-0006 — *spending prompt tokens to delete a call
  is a good trade here* — **is void**. ADR-0006 survives on the structural argument instead (a silently
  omitted table is unrepresentable; a deleted call is also a deleted prompt), not on its retired
  981-vs-983 measurement; ADR-0007's stuffing strategy does not survive unexamined. See Part 2.8.
- **How to revisit.** Measure it, do not read it: task `LLM-6` records tokens per question per endpoint
  on the first live deploy. That number is what makes this entry a decision again rather than a belief.

#### LLM-8 — Prompts are real templates; untrusted text never enters the system role

- **Context.** User text was f-string-interpolated into a string that was *then* parsed by
  `ChatPromptTemplate`.
- **Decision.** Untrusted input moves out of the system role into a `HumanMessage` passed as a
  **template variable**, with explicit data-not-instructions delimiters.
- **Why.** Fixes two defects in one change: (a) any `{` in a question crashed all four endpoints with a
  500, because the template parser treats it as a variable; and (b) the prompt-injection path straight
  into SQL generation.
- **Alternatives.** Escaping braces (fixes the crash, not the injection); an output-side SQL validator
  only — the guard (`SEC-1`) is kept **as well**: defence in depth, not instead.
- **Trade-offs.** Slightly more verbose prompts; delimiters cost a few tokens.

#### RAG-1 — Drop Chroma entirely for `InMemoryVectorStore`

- **Context.** Four Chroma collections were built at **import time**, plus two more per request.
- **Decision.** `langchain_core.vectorstores.InMemoryVectorStore`, persisted with `dump()` / `load()`.
- **Why.** 66 documents brute-force-scanned is microseconds — a vector *database* is pure overhead at
  this scale. Removing it deletes `chromadb` (no release since 2026-05-05; native wheels;
  `onnxruntime`/`sqlalchemy`/`aiohttp` baggage) from the image, which is **the single biggest win for
  fitting a free-tier container** and is what makes `HOST-1`'s 512 MB plausible at all.
- **Alternatives.** `langchain-chroma` + `chromadb` (kept documented as the re-add recipe); FAISS (only
  imported by the deleted `Model_train_RAG.py`); pgvector/Qdrant/hosted (no free backing store).
- **Trade-offs.** No approximate-NN index, so this stops being free somewhere in the 10k–100k document
  range. No server-side filtering. `dump()`/`load()` are **load-bearing and were unverified** at plan
  time — the fallback is serialising vectors to JSON by hand and reconstructing via `add_embeddings`.
- **How to revisit.** When document count exceeds a few thousand *or* metadata filtering becomes a
  requirement. **Re-measure before re-adding**: brute force over N×768 floats is fast for surprisingly
  large N. At ~720 vectors (ADR-0007) this decision still holds; the next step up is a float32 `.npy`
  matrix above ~1,500 vectors, not a database.

#### RAG-2 — Embed the question only; SQL and tables travel as metadata

- **Context.** `page_content` was question + SQL + table list concatenated. The question was ~2.5% of
  the embedded text; the other ~97% was near-identical CTE boilerplate.
- **Decision.** `page_content` is the natural-language question. SQL and tables move to
  `Document.metadata` and are rendered into the prompt **after** retrieval.
- **Why.** With the old scheme, similarity was dominated by SQL *shape* rather than user *intent* —
  every example looked alike to the embedder. Described in the plan as "the highest-leverage retrieval
  change in the PR".
- **Alternatives.** Embedding question + a short SQL summary (more code, unmeasured benefit);
  keyword/BM25 hybrid (not needed for 66 docs — **now adopted at corpus scale**, ADR-0007).
- **Trade-offs.** Loses any signal carried by SQL structure: two differently-worded questions needing
  the same join no longer attract each other.
- **How to revisit.** This is the first thing to A/B once an eval exists. ADR-0007 keeps it and adds
  2–3 hand-written paraphrases per pair as extra vectors on the same `doc_id`.

#### RAG-3 — The vector store holds exemplars, not facts → promoted to [ADR-0008](adr/0008-facts-stay-in-sql-never-embedded.md)

- **Context.** The implicit architecture of the whole app, never written down until the audit.
- **Decision.** Keep it that way. No cricket fact is ever embedded.
- **Why.** Ball-by-ball data is numeric, aggregate-heavy and exact; the questions are `COUNT`/`SUM`/
  `AVG` over filtered joins with precise boundaries. Nearest-neighbour search cannot compute an
  average, cannot guarantee it retrieved *all* matching deliveries, and silently returns the *most
  similar* rather than the *correct* set — which for a product whose value proposition is "a number
  you can publish" is a category error.
- **Trade-offs.** Everything depends on text-to-SQL accuracy — the project's weakest measured number
  (43%, and unreproducible). The schema becomes a hard contract: change it and ~95 schema-bound
  few-shots need re-authoring.
- **How to revisit.** The place retrieval over *prose* genuinely helps is **definitions and rules** —
  which ADR-0007 handles by *stuffing* a glossary, because ~2,400 tokens is cheaper than an embedding
  round trip.

#### RAG-4 — Build the index once per container and cache it to disk

- **Context.** Four Chroma builds at import plus two per request; each build is 66 embedding API calls.
- **Decision.** Build on first use, `dump()` to `INDEX_CACHE_DIR` (default `/tmp/wicketwise-index`),
  `load()` thereafter, keyed by a content fingerprint.
- **Why.** On a free key those calls are RPM you cannot spare (`LLM-7`), and at import time it made the
  module un-importable without a key.
- **Alternatives.** Committing the dumped JSON (faster cold start, zero embedding calls — but it is
  embedding-model-specific and goes **silently stale** when `LLM-2` changes); building at image-build
  time (same staleness, plus a build-time key).
- **Trade-offs.** `/tmp` is **tmpfs**, so the index is charged against container RAM — and during load
  it is charged *twice*. Every cold start re-embeds.
- **How to revisit.** ADR-0007 extends this: keep the fingerprint
  `sha256(embedding class ‖ model ‖ dims ‖ every doc id/text/metadata)`, **split the cache per corpus**
  so one new glossary line does not re-embed the pairs, pre-warm at image build, and add a bounded
  512-entry `embed_query` LRU (≈1.5 MB).

#### RAG-7 — Every SQL example must execute against the real database

- **Context.** The corpus extraction needed an acceptance gate.
- **Decision.** All text-to-SQL examples must execute successfully against `wicketwise.db` read-only.
- **Why.** **A few-shot example containing invalid SQL actively teaches the model to emit invalid
  SQL.** This gate is also the only automated check that the corpus and the schema have not drifted
  apart — the cheapest possible migration tripwire.
- **Trade-offs.** Ties the corpus to the shipped schema, which *is* the migration cost (`DATA-5`): 178
  `Ball_by_Ball` references across two agent files, ~95 schema-bound examples.
- **Consequences.** Note what it does **not** catch: an example that executes and returns the *wrong
  number* passes this gate. All seven wrong-economy examples pass it. ADR-0007 therefore adds an
  author-asserted **row count** per pair.
- **How to revisit.** Keep it in CI through any schema migration. **It is recorded as implemented and
  has no runner** — see `QA-4`.

#### DATA-1 — Keep the 12 MB `wicketwise.db` in-tree; no Git LFS → amended by [ADR-0009](adr/0009-committed-gzip-checksum-reproducibility.md)

- **Decision.** The database stays a normal tracked file, with `.gitattributes` (`*.db binary -diff
  -merge`) and the `-wal`/`-shm`/`-journal` sidecars ignored.
- **Why.** It has exactly one commit and has never been modified. LFS would add install friction,
  smudge filters and CI configuration for no benefit. It ships inside the container image as read-only
  data, so no paid disk is needed.
- **Alternatives.** Git LFS (explicitly rejected); download at container start (network dependency +
  cold-start cost); object storage (no free bucket without a card).
- **Trade-offs.** Every clone pays 12 MB. **A second, larger database may invalidate this** — which is
  exactly what happened.
- **How to revisit.** It named its own trigger, and ADR-0009 answers it: commit the 8.91 MB gzip,
  index-free, keeping the no-LFS, no-build-time-network, no-runtime-download properties, with a
  **stated escalation to a Release asset at 100 MB of artifact history**.

#### DATA-3 — Schema context is introspected from the database at runtime

- **Context.** `python_backend/schema.txt` was an OCR'd SQL Server export that **does not even
  execute**, and the agents' idea of the schema came partly from it.
- **Decision.** `schema_context.py` introspects the live database — tables, columns, types, foreign
  keys — and renders that into the prompt. `schema.txt` deleted.
- **Why.** A hand-maintained schema description drifts the moment the schema changes, and drift here
  produces confidently wrong SQL. **Introspection cannot drift.**
- **Alternatives.** A checked-in snapshot with a CI drift check (more parts, same outcome);
  `SQLDatabase` from `langchain-community` (a dependency being deliberately dropped).
- **Trade-offs.** The prompt grows with the schema, and column *semantics* still need a semantic layer.
- **Consequences, learned later.** Introspection is faithful to *bad* declarations too: the renderer
  emitted the legacy schema's **35 junk self-referential foreign keys** — ~1,900 of 3,933 rendered
  characters, paid twice per question, teaching wrong joins. ADR-0003 declares only real FKs; ADR-0006
  turns the token count into a CI assertion.

#### DATA-5 — The Cricsheet migration is a 6–10 week semantic-layer build, not a 2-week data swap

- **Context.** Risk K1. The shipped DB covers 577 matches to 2016-05-29 — ~46% of IPL history, 0% of
  the last ten seasons.
- **Decision.** Re-plan the migration as a semantic-layer build; accept an IPL 2028 target.
- **Why.** Two hard findings. (a) **Cricsheet deliveries carry no bowler type, bowling arm or batter
  handedness**, while the database being discarded has `Bowling_skill` for 426/469 players across 14
  categories and `Batting_hand` for all 469 — so a straight swap *loses* attributes and kills matchup
  queries. (b) Migration invalidates ~95 schema-bound few-shots (178 `Ball_by_Ball` references), i.e.
  it zeroes the one feature that works.
- **Alternatives.** Table-for-table swap (loses attributes and the corpus); staying on 2008–2016 (not
  viable for any user).
- **Trade-offs.** A longer timeline and a required attribute join from a second source.
- **Consequences.** This is the premise of the entire data initiative, and the design run confirmed the
  range: the winning candidate claimed 5–7 weeks, **DATA-5's 6–10 wins**, because the corpus rewrite —
  not the ETL — is the long pole. The attribute port is re-scoped by ADR-0012 to 461 of the 812 squad
  players.
- **How to revisit.** Its own kill criterion: if >30 of the 95 examples need re-authoring, or matchup
  queries need a non-open attribute source, the 6–10 week estimate holds. Both are now **confirmed**.

#### SEC-1 — Defence in depth on SQL: four independent layers

- **Context.** `mode=ro` alone is **not sufficient** — `ATTACH DATABASE` still works on a read-only
  connection (verified during the audit).
- **Decision.** The four layers in §2.5.
- **Why.** The query text is written by a model that reads user input, so it must be treated as
  hostile. Each layer fails differently: the URI stops writes, the authorizer stops filesystem reach,
  the prefix check stops stacked/shaped statements, the cap stops resource exhaustion.
- **Alternatives.** `sqlglot`/`sqlparse` AST validation — **rejected**: `sqlite3` already refuses
  stacked statements, so a prefix check plus the authorizer is the cheap equivalent with one fewer
  dependency on a 512 MB box.
- **Trade-offs.** **Could reject a legitimate query shape** — and does: a future example using a temp
  table or a PRAGMA-dependent trick is blocked by design, and *"that is the intended trade"*.
- **Consequences.** That recorded sentence is what decided ADR-0010: FTS5 goes in a separate file
  rather than the allowlist being widened.
- **How to revisit.** If a genuinely needed shape is blocked, widen the authorizer **deliberately** and
  add a test for the new shape — **never by loosening the guard**.

#### SEC-2 — Rotate the leaked keys out-of-band; do not rewrite git history

- **Context.** Two Gemini keys are committed across ~6 backend files and are in history from commit
  `8eee9a7` through HEAD. **A PR cannot remove them from history.**
- **Decision.** The real remediation is **rotation**, done by the repo owner in AI Studio before this
  work merges, plus checking billing/quota for abuse and restricting the new key to the Generative
  Language API. A `filter-repo`/BFG rewrite is explicitly out of scope. CI gains a secret scanner
  (`SEC-7`).
- **Why.** A history rewrite invalidates every clone and fork, is a separate coordinated operation, and
  **does nothing about a key that has already been scraped**. Rotation is the only step that closes the
  exposure.
- **Trade-offs.** The keys stay in history forever, so **the repository must be treated as having
  leaked**. Anyone reading history will find them.
- **Consequences.** Code-side removal is implemented; **rotation is owner action and is still
  outstanding** (`PROD-12`).
- **How to revisit.** If the repo is ever made public, do the rewrite anyway — and rotate again first.

#### BE-2 — Flat modules, not a core/api/services/schemas layer split

- **Decision.** `config.py`, `errors.py`, `logging_config.py`, `db.py`, `schemas.py`, `llm.py`,
  `index_store.py`, `schema_context.py`, `deps.py`, `main.py` directly under `python_backend/`.
- **Why.** For 5 routes and ~700 lines of logic, a layered tree is indirection without benefit. The
  audit finding's **own verifier flagged half of that recommendation as over-engineering** and said to
  keep only the `__init__.py` + absolute-imports + lifespan/CORS parts.
- **Alternatives.** Clean/hexagonal layering (rejected at this size).
- **Trade-offs.** Past ~15 modules this needs revisiting; there is no enforced dependency direction, so
  discipline is manual.
- **How to revisit.** When a second bounded context appears — **the ETL is exactly that** — put it in
  its own package (`python_backend/etl/`) rather than layering this one. ADR-0009 does.

#### BE-3 — `create_app()` factory with lifespan-built singletons and `Depends()` seams

- **Decision.** `create_app()` returns the app; an `asynccontextmanager` lifespan resolves settings,
  configures logging, verifies the database file and expected tables, and publishes an `AppState`
  holding the semaphore and a **planner factory**. Routes receive it via `Depends`. The agent graph
  itself is **not** built in the lifespan: `build_planners()` runs on the first analysis request
  (`main.py:537-560`, `:657-660`).
- **Why.** **Import must do no I/O and no network.** This is also the only thing that makes the test
  suite possible (`QA-1`): `app.dependency_overrides` can substitute fake planners and fake embeddings
  at the seam.
- **Alternatives.** Module-level construction — the status quo: un-importable without a key,
  untestable, and it rebuilt the index on every import.
- **Trade-offs.** The cost moved rather than disappearing: boot stays thin and `/health` answers fast,
  so the **first analysis request after a wake** pays the whole index build — both corpora, ~2–4
  batched Gemini requests over 114 documents, whenever no dump is cached. Deliberate: paying it in
  the lifespan would block Render's health check behind Gemini round trips on every one of the
  15-minute wakes, and an embeddings 429 there would be a boot failure rather than one failed
  request. It still means a cold
  first question is slow and, today, can 500 (`LLM-7` in `planning/06` is the fix).
- **Consequences.** This is the concrete payoff cited by `QA-1`. It is also what lets `/health` fail
  closed with a 503 when expected tables are missing — which ADR-0009 extends to `schema_version`.

#### BE-4 — Sync `def` handlers in the threadpool, not an async rewrite

- **Context.** Handlers were declared `async def` but called deep **synchronous** LangChain + `sqlite3`
  stacks — i.e. they blocked the event loop and served one request at a time.
- **Decision.** Declare the four handlers `def` so FastAPI runs them in its threadpool, bounded by
  per-call LLM timeouts (`LLM-6`) and a global `asyncio.Semaphore`.
- **Why.** **Deleting the word `async` restores concurrency immediately**; porting to `ainvoke` plus an
  async SQLite driver is a rewrite of every agent.
- **Trade-offs.** Threadpool size becomes a tuning parameter, and each in-flight request holds a thread
  for the whole multi-second pipeline — on 0.1 CPU **the semaphore is doing the real work**.

#### FE-6 — Errors cross the server-action boundary as data, not exceptions

- **Decision.** Every action returns `ActionResult<T> = {ok:true,data:T} | {ok:false,message:string}`;
  it never throws.
- **Why.** **Next redacts thrown server-action errors to an opaque digest in production**, so a user
  sees nothing actionable and the developer sees a hash. A discriminated union keeps a client-safe
  message — already sanitised by `SEC-4` — visible.
- **Trade-offs.** Every caller must narrow the union.
- **Consequences.** Pairs with `FE-7` (Zod at the boundary) and `FE-8` (a `Toaster` that is actually
  mounted — before the refactor, **no `Toaster` was mounted at all**, so every error toast in the app
  was invisible).

#### DEP-1 — Six pinned backend runtime dependencies, and a written exclusion list

- **Decision.** `fastapi==0.168.1`, `uvicorn[standard]==0.58.0`, `pydantic==2.14.4`,
  `pydantic-settings==2.16.4`, `langchain-core==1.9.5`, `langchain-google-genai==4.6.0`. **Deliberately
  excluded**: `langchain` (1.7.0 pulls `langgraph>=1.3.2`; nothing here uses agents or graphs),
  `langchain-community`/`langchain-classic`, `langchain-chroma` + `chromadb` (`RAG-1`),
  `python-dotenv` (pydantic-settings reads `.env` natively), `faiss-cpu`, and the README's
  `typing` + `sqlite3` pip line — **`sqlite3` has no PyPI distribution, so that one command aborts and
  installs nothing**.
- **Why.** Dropping those families removes `langgraph`, `onnxruntime`, `sqlalchemy`, `aiohttp` and a
  pile of native wheels — image size and RAM, both binding on `HOST-1`. Exact pins because **there is
  no eval net** to catch a regression from a floating minor.
- **Trade-offs.** Manual bumps, and an exclusion list that must be re-argued each time someone wants a
  convenience import.

#### DEP-2 — LangChain 1.x LCEL replaces every legacy import

- **Context.** `langchain` 1.x ships only `agents`, `chat_models`, `embeddings`, `mcp`, `messages`,
  `rate_limiters`, `tools`. There is **no** `langchain.chains`, `.prompts`, `.schema`, `.vectorstores`,
  `.llms`, `.utilities`, or `.agents.agent_toolkits` — every one is a hard `ImportError`.
- **Decision.** `prompt | llm | StrOutputParser()` replaces `LLMChain`; `.invoke({...})` replaces
  `.run(...)`; `langchain_core.prompts` / `.documents` replace `langchain.prompts` / `.schema`;
  `retriever.invoke(q)` replaces the **removed** `get_relevant_documents`.
- **Trade-offs.** There is no gradual migration path — the imports fail at import time, so it is all or
  nothing.
- **How to revisit.** Pin majors; read the migration notes before any `langchain-*` major bump.

#### QA-1 — Tests mock the LLM at the DI seam; no key, no network

- **Context.** **No Gemini key exists**, so nothing can be verified end to end.
- **Decision.** pytest covers the SQL guard and row cap directly, and the API through `TestClient` with
  `app.dependency_overrides` substituting fake planners and a `DeterministicFakeEmbedding`-backed
  index. The suite runs with `--network none`.
- **Why.** This proves the things that are *provable* without a key: wiring, error mapping, redaction,
  the SQL guard. It is only possible because construction moved into lifespan + `Depends` (`BE-3`).
- **Alternatives.** Recorded cassettes against a real key (no key); no tests (the repo had none, which
  is how it got here).
- **Trade-offs.** It proves **nothing** about answer correctness, that the new model id resolves, or
  that an embedding call succeeds. **The first real request after deployment is the actual integration
  test.**
- **How to revisit.** With a key, add a tiny smoke suite (one call per endpoint) behind an env var, run
  manually before each deploy.

#### QA-3 — Delete the accuracy claim rather than reproduce it

- **Context.** The README advertised 22/51 (43%) correct. The eval behind it holds **10** cases,
  references tables that do not exist, asks about seasons the DB lacks, and **no `.py` file reads it**.
  The orphaned `sql_evaluation.py` exists only as committed bytecode.
- **Decision.** Delete `test_cases.json`, remove the accuracy table from the README, and rebuild a
  reproducible eval — *(% correct, % refused, % confidently wrong)* at a stated coverage — as a
  separate PR.
- **Why.** **The 43% is not reproducible, so every "43% → X%" claim is a delta from an unmeasurable
  baseline.** Decompiling the bytecode is more work than rewriting the metrics.
- **Trade-offs.** The project temporarily has **no** published accuracy number — honest, but it removes
  the one thing the product analysis praised.
- **Consequences.** ADR-0011 is the rebuild: freeze an 80-question gold set **before anything changes**,
  with gold SQL *and* gold result rows. **Publish the definitions document first** — without it the
  gate has no ground truth, which is exactly what ADR-0003's glossary and vocabulary provide.

#### QA-4 — CI gate: typecheck, lint, build, pytest, secret scan

- **Decision.** `.github/workflows/ci.yml` runs frontend typecheck/lint/build and backend ruff + pytest
  on `python:3.12-slim`, plus a secret scanner.
- **Why.** Every decision that depends on a check — `FE-4`'s strict build, `RAG-7`'s corpus execution
  gate, `DEP-3`'s ruff rules, `SEC-7`'s secret scan — **is only real if something runs it on every
  push.**
- **Status and the finding.** `accepted`, **not written**. The design run verified it: **there is no
  `.github/` directory at all**, while the register records `QA-4` and `RAG-7` as implemented.
  **Code outranks prose.**
- **How to revisit.** **This is task one of the data initiative**, ahead of any ETL work, because every
  gate ADR-0009 and ADR-0011 depend on otherwise has nowhere to run.

#### PROC-8 — Record every architecture decision with its rejected alternatives

- **Decision.** Decisions carry not just the choice but the alternatives and the reason each was
  rejected.
- **Why.** Several decisions here are *deliberately* the less obvious option — sync handlers, no vector
  database, an older Gemini model, no layered architecture. **Without the reasoning written down, a
  future contributor will "fix" them and reintroduce the defect — which is exactly how
  `gemini-1.5-flash` survived a year past retirement.**
- **Trade-offs.** Writing cost, and documents that go stale.
- **Consequences, and the two findings against it.**
  1. **It was invisible.** The register and the audit artifacts were written under `.team/`, which is
     ignored at `.gitignore:43`, and there was no `docs/adr/` at all. **Ninety-five decisions were
     invisible to every clone and every reviewer.** That is fixed: they were copied to
     [`research/decision-register-2026-12.md`](research/decision-register-2026-12.md) in `9aea145` and
     [`planning/refactor/`](planning/refactor/) in `93f1d76`, and this document plus
     [`adr/`](adr/README.md) are tracked. The register copy is **frozen at 2026-12-17** and carries no
     forward references to any ADR, so a reader who lands there sees amended decisions as current —
     Part 4 and `adr/README.md`'s Amendments table are the live view.
  2. **It is not fully kept.** Of the 95 register entries, **49 record no alternatives and 17 record no
     trade-off** — including `DEP-2` (the LangChain 1.x LCEL rewrite), `FE-11` (now contested by
     ADR-0014), `QA-4`, `PROD-7`, and `PROC-8` itself. The Part 6 tables carry no alternatives column
     either, so for those decisions the rejected options are recorded **nowhere**. The claim at the top
     of this document is worded accordingly: alternatives are here *wherever a real alternative was
     weighed*, not everywhere.

#### PROD-7 — Replace the ≥90% accuracy gate with a coverage-capped metric

- **Context.** Risk K4. The proposed gate (≥90% correct, ≤2% confidently wrong) sits **above BIRD's top
  published execution accuracy (83.40%; 92.96% human)** — on a self-authored eval. Worse, **refusals
  have no denominator**, so refusing half the questions still reports 90%+, and refusals cluster on
  exactly the novel multi-hop questions people would pay for.
- **Decision.** "≥85% correct at ≥70% coverage, ≤2% confidently wrong", with **refusal rate in the
  headline**.
- **Why.** **A metric that can be gamed by silence is not a trust metric.**
- **Trade-offs.** A less impressive headline, and coverage must now be measured too.
- **Consequences.** This is nfr-1, and it is what makes ADR-0011's P3 honesty partition scoreable: an
  explicit *"not held"* counts as **correct**, which is also why ADR-0012 exists.
- **How to revisit.** K4's own trigger: inter-annotator agreement below 90% on 30 questions ⇒ switch.

---

## Part 6 — The remaining decisions, in brief

Context, the short reason, and the revisit trigger. Trade-offs are in the Part 4 index.

### Hosting

| id | Why | Revisit when |
|---|---|---|
| HOST-2 | Cloud Run 1 GiB was the best technical fit and the original pick; **dropped because the free tier requires a card** | A card is ever added — this is the first move; it removes the OOM risk, the 0.1 CPU penalty and most of the cold wake in one step |
| HOST-3 | HF's own `hub-docs` state that a Space running compute now requires a paid plan; only static Spaces are free | HF reverses the policy — it then beats Render on every axis except cold-wake-on-visit |
| HOST-4 | Free-tier outbound networking is whitelist-only, which blocks `generativelanguage.googleapis.com` — every Gemini call. ASGI is beta. 100 CPU-s/day | They whitelist the endpoint *and* ASGI goes GA — neither is likely |
| HOST-6 | Every pin requires `>=3.11`; the local machine has only 3.14, untested across this stack, so 3.12 is the build and deploy runtime | The stack publishes 3.14 test coverage |
| HOST-10 | **Amends HOST-6's verification half.** The original rule — *every* backend check runs inside `docker run --rm -v "$PWD":/w …` — is unrunnable: Docker/colima is not running on this machine and installing it is out of scope. Verification therefore runs in `.venv` on **3.14** (`.venv/bin/ruff check python_backend && .venv/bin/ruff format --check python_backend && .venv/bin/python -m pytest python_backend/tests`, 546 tests, ~4 s, no network, no key). **The thing the container bought — local drift cannot produce a false pass — is genuinely lost**, and the only replacement is `QA-4`'s CI running the suite on 3.12. Until that workflow exists, nothing enforces 3.12 parity | Docker becomes available, **or** `QA-4` lands (whichever first) — and `QA-4` is task one regardless |
| HOST-7 | Vercel resolves a loose `">=20"` to Node 26; Node 25 is already EOL. 24.x is current LTS and is what Vercel uses when `engines` names it | Node 26 reaches LTS and Next's release notes list it as tested |
| HOST-8 | `${PORT}` is injected by Cloud Run, Render and Fly alike, so one Dockerfile serves every candidate. **One worker, because each carries its own LangChain + index working set** — a second doubles RAM for no throughput | Raise `--workers` only after moving to ≥1 GiB |
| HOST-9 | Render sleeps after 15 min and takes ~1 min to wake; the wake must not be charged to a user question. A cron keep-alive was rejected — it burns the 750 instance-hours and defeats scale-to-zero | The sleep window changes, or the host becomes always-on |

### LLM

| id | Why | Revisit when |
|---|---|---|
| LLM-2 | Google's own recommendation; `text-embedding-004` retires 2027-04-01. 768 dims keep the cached index ≈1 MB, which matters because the cache lives in **tmpfs** | First memory lever if Render is tight is lowering dims; first *quality* lever if retrieval looks bad is raising them |
| LLM-4 | SQL generation is not creative; sampling variance turns one question into different queries on different days and makes any eval unreproducible | Never, for deterministic calls. Prose formatting may use a higher value |
| LLM-6 | `/query` makes ~4–6 sequential LLM calls. Without a per-call timeout one hung call holds a threadpool slot until the platform timeout — on 0.1 CPU that is how the whole service stalls | A single wall-clock budget for the pipeline would be better, but needs the async rewrite `BE-4` rejects |
| LLM-9 | `if not results: raise sqlite3.Error("No rows returned")` — the dataset stops at 2016, so "no rows" is a routine, **correct** outcome. Treating it as a failure burned two extra LLM rewrites and surfaced as "SQL failed after 3 attempts": the single most misleading error in the product | — |
| LLM-10 | The formatter was handed unlabelled tuples and had to infer what each column meant — a direct cause of wrong prose over right data | — |
| LLM-11 | `langchain-google-genai` 4.6.0 already carries Interactions support and insulates the app; hand-rolling against the new API would re-expose it to the next transition | Only if `langchain-google-genai` drops `generateContent` in a major bump |
| LLM-12 | Optional observability for a project with no production traffic; the log already answers "what prompt produced this SQL" | With the eval rebuild (`QA-3`) — aggregate latency/token/cost per endpoint is exactly what an eval wants |
| LLM-13 | "What-If Analysis" is one `PromptTemplate` over raw rows — no model baseline, no projection step, no uncertainty. **Prose, not projection** | **Relabel in the UI now** (cheap, honest); redesign only after the eval exists. Still outstanding (`PROD-12`) |
| LLM-14 | Parallelising a path that was unreachable until the refactor is polish, and it doubles instantaneous RPM against an unverified limit | When the RPM limit is known |

### RAG

| id | Why | Revisit when |
|---|---|---|
| RAG-5 | Two live bugs: `as_retriever(k=3)` does **not** set the fetch count (it silently defaults to 4), and `rag_k` was assigned but never read because the call site hardcoded 3. **A tuning knob that does not tune is worse than no knob — it invites conclusions from experiments that never ran** | Ablate k ∈ {2,4,6} once the eval exists (ADR-0011) |
| RAG-6 | 34 text-to-SQL and 32 table-selection examples were embedded in Python source — `text_to_sql.py` was 2,119 lines, mostly data. The corpus is the one candidate moat, so it must be diffable, countable, testable and editable by a non-Python contributor. Extraction needed `ast.parse`, not `literal_eval`, because 7 question values were f-strings | When the corpus grows past a few hundred examples, or when per-example provenance/verification metadata is added — **ADR-0007 does both** |

### Data

| id | Why | Revisit when |
|---|---|---|
| DATA-2 | The LLM writes the queries, so the connection must make writes **impossible** rather than unlikely. An absolute path removes cwd as a load-bearing input — the old code only worked if you `cd`'d into `python_backend/` | Any feature needing persistence needs a *second* store; this one stays read-only |
| DATA-4 | `schema.txt` does not execute and `test_cases.json` names five tables that do not exist. **Keeping them is net-negative misinformation, especially for an LLM a human might paste them into.** Both remain in git history | The eval rebuild (`QA-3`) writes the replacement |
| DATA-6 | An LLM-written `SELECT *` with a bad join can materialise the whole ball-by-ball table into a 512 MB container, and a cartesian product can pin 0.1 CPU indefinitely. `LIMIT` injection was rejected as fragile — CTEs, subqueries, and the model can override it | `sql_timeout_ms` **stays 2,000**; ADR-0004 brings the hot path inside it rather than raising it |

### Security

| id | Why | Revisit when |
|---|---|---|
| SEC-3 | A module-level `Settings()` re-introduces the import-time side effect the refactor removes; `SecretStr` means `repr()` cannot leak the key into a traceback; **`httpx` at INFO logs full request URLs, which on this provider contains the key** | — |
| SEC-4 | The pre-refactor handlers returned raw exception text, leaking the schema, the SQL and the filesystem layout to anyone who asked a malformed question. A generic 500 everywhere was rejected as unhelpful for the four legitimate client errors | — |
| SEC-5 | All callers are server-side Next.js actions, so a shared secret between two trusted services is proportionate; the audit verifier flagged the full recommendation as heavy for this project. **The simulated client-side login stays simulated — the README must say so** | Any monetisation needs accounts, metering, quotas and billing: 3–4 unscoped weeks **neither upstream plan scheduled** |
| SEC-6 | Keeping the browser on the Vercel origin means zero CORS in the normal path, the backend URL stays private, and rate limiting/caching have one place to live. Four typed actions were preferred over a catch-all proxy route, which would pass arbitrary paths through | Never `allow_origins=["*"]` with credentials |
| SEC-7 | **The repo had no `.gitignore` at all — which is how the keys got in.** A one-time cleanup without a gate just restarts the clock | Blocked on `QA-4`: the workflow file does not exist |
| SEC-8 | Each platform's variable name describes that platform's role — Render **is** the API (`API_SHARED_SECRET`), Vercel **calls** the backend (`BACKEND_SHARED_SECRET`) — and the value travels as `x-api-key`. The secret is generated by the owner (`openssl rand -hex 32`) and exists **only** in the two dashboards and a local gitignored `.env`: never in code, never in CI, never in Vercel's build output. One name on both sides was the obvious alternative and was rejected for the role-naming clarity; the cost is a rotation hazard with nothing asserting the two match | The first time a rotation breaks the frontend silently — then add a startup assertion or collapse to one name. Also revisit when real auth replaces the simulated login (`SEC-5`) |

### Backend

| id | Why | Revisit when |
|---|---|---|
| BE-1 | A rename to `backend/` buys only aesthetics and costs `git log --follow` continuity on 14 files plus a 12 MB binary in an already-large PR. Becoming a real package is the part that matters: it kills the function-local `from database import …` hacks and makes cwd stop being load-bearing | — |
| BE-5 | Versioning four routes with a single consumer deployed from the same repo is churn; a breaking change is one commit on both sides | **Before the first external API key is issued** (`PROD-5`) |
| BE-6 | `needs_chart` was computed by every planner and consumed by nothing, and its row-count branch **could not even fire** for `/h2h`, which returns a dict. A half-wired signal is worse than none | A chart feature needs labelled columns anyway, which `LLM-10` now provides |
| BE-7 | `H2HPlanner` does real pairwise work the UI never reached, and the README advertises it. The endpoint parsed a sentence by splitting on `" vs "`; because both sides change in one PR, the brittle parsing could be **deleted** rather than regexed around | — |
| BE-8 | Typed boundaries are what let the frontend's Zod schemas be written against something real, and they turn malformed input into a 422 instead of a 500 deep in an agent | — |

### Frontend

| id | Why | Revisit when |
|---|---|---|
| FE-1 | Vercel's zero-config root is the deploy target. Moving the app churns `tsconfig` paths, `components.json`, postcss/tailwind config, the Vercel project root and every CI path for zero functional gain. Verified as **a preference, not a defect** | — |
| FE-2 | React 19 is an ecosystem-wide upgrade with no eval net to catch regressions; an explicit `isPending` boolean gets the same UX | When the React 19 ecosystem is boring |
| FE-3 | 15.3.x carries RSC and Image-optimizer advisories; 15.5.29 is the patched line that **still works with React 18**, so it does not force the React 19 upgrade `FE-2` defers. An exact pin means the deployed version is the reviewed version | Each advisory — bump deliberately |
| FE-4 | `ignoreBuildErrors` and `ignoreDuringBuilds` switched off the only two checks the project had and let every defect the audit found accumulate unseen — including a `'use server'` violation that `ignoreBuildErrors` **cannot** suppress anyway | Never re-add them |
| FE-5 | Four near-identical feature components each re-implemented fetch, pending, error and toast handling — **and one of them POSTed twice** | If a fifth feature does not fit the shape |
| FE-7 | The frontend's types were fiction, so a backend shape change surfaced as `undefined` deep in a render. Parsing at the boundary turns that into one clear error | Keep in step with the Pydantic schemas (`BE-8`) |
| FE-8 | Dark mode was configured with `data-theme` while the palette keys off `.dark`, so it **silently did nothing**; **no `Toaster` was mounted at all**, so every error toast was invisible; unversioned `localStorage` broke on shape change and reading it during render caused hydration mismatches | — |
| FE-9 | Unused UI code is reviewed by nobody and shipped by everybody; `recharts` went with `BE-6` | Re-add from the generator if a chart feature lands |
| FE-10 | Rendering model output as HTML is an XSS surface, and adding three dependencies plus a sanitiser while deleting the frontend LLM stack is too much in one PR | When a sanitiser can be reviewed on its own |
| FE-11 | Route segments would make features linkable but are a structural rewrite of a 274-line page for no correctness gain; the a11y/responsive/pending defects are all fixed without it | **Trigger fired.** The owner asked for shareable results and better navigation; `planning/05` §4 scored the two designs and chose routes. **Superseded in proposal by [ADR-0014](adr/0014-route-based-frontend-navigation.md)** — `FE-11` stands until that plan is approved |
| FE-12 | Three `.find` calls over arrays of 4/2/2 in a click handler cost nothing measurable, and code-splitting eight small client components adds loading states and a request waterfall for negligible bytes. The genuinely useful halves **were** done | Only with a profile showing a cost |
| FE-13 | An unlabelled input and a result region with no live announcement make the product unusable with a screen reader. These were tracked as real defects, not polish | Keep as a gate on every UI PR |

### Dependencies & tooling

| id | Why | Revisit when |
|---|---|---|
| DEP-3 | `UP`/`B`/`SIM` catch the modernisation and bug-shaped issues this codebase actually has. Strict mypy on a codebase with essentially no annotations would emit hundreds of errors and stall the work | When the annotated surface is large enough that mypy finds bugs rather than absences |
| DEP-4 | The repo had no lint or format configuration at all, and `ignoreDuringBuilds` meant nothing would have run it. `eslint-config-next` is still eslintrc-shaped, hence `FlatCompat`; excluding generated shadcn files keeps the diff reviewable | When `eslint-config-next` ships flat-native |
| DEP-5 | The frontend stays at the root (`FE-1`), so a root `pyproject.toml` would be confusing. `pythonpath = [".."]` in the pytest config is what lets `pytest python_backend/tests` resolve `python_backend.*` | — |
| DEP-6 | **Verified blocker**: the configured registry is a private mirror and `npm ping` returns 401, so every frontend verify command was blocked. An env var changes no repo file and no corporate npm configuration | — |
| DEP-7 | Pruning early was rejected: removing `genkit` before the code that imports it is deleted leaves the intermediate state unbuildable | Review lockfile diffs separately from source diffs |

### Testing & quality

| id | Why | Revisit when |
|---|---|---|
| QA-2 | Question-only embedding (`RAG-2`), `k` actually applying (`RAG-5`), temperature 0 instead of 0.7 (`LLM-4`), rewritten prompts with delimited input (`LLM-8`) and a schema context carrying types and FKs (`DATA-3`) are **all** quality-affecting, with no regression net. The current behaviour is only "known" through a README table nobody can reproduce (`QA-3`), so there is no baseline to regress against — spreading the changes across PRs would create several unmeasurable steps instead of one | Keep them in **one** PR so a single bisect point exists. The remedy if quality drops is reverting that commit; the mitigation is rebuilding the eval next (ADR-0011) |

### Process

| id | Why | Revisit when |
|---|---|---|
| PROC-1 | **The audit found 100+ defects across a codebase written without a plan; the cost of planning is visibly lower than the cost of re-doing.** The current data/RAG initiative produces planning artifacts only | Prune `.team/` when its artifacts stop being read |
| PROC-2 | So the project is traversable and lost work is recoverable from a nearby commit rather than reconstructed. The branch log shows it working | Push when the work is ready to leave the machine |
| PROC-3 | This is a personal project on a work machine. Unsetting ambient tokens and pointing `gh` at a separate config directory means a push cannot accidentally authenticate as, or attribute to, the work identity | A fresh clone must reconfigure it |
| PROC-4 | The repo had no `.gitignore` at all — which is how both the bytecode and the API keys got committed. Removed: 22 `.pyc` files across cpython-38 *and* -312, a 43 KB stale `agents.zip`, an empty file named `0.6.18` created by an unquoted pip version spec, a 2,156-line `Model_train_RAG.py` imported by nothing, and an unrelated job-board scraper | — |
| PROC-5 | Two people share one checkout. `files_owned` sets are disjoint within each wave, so edits cannot collide; frozen interfaces let the test package be written against `create_app`/`dependency_overrides` before the app existed | If an interface must change mid-flight, update the block **and notify the other owner** before any code moves |
| PROC-6 | Keeps exploratory code out of history, and `-I` plus a separate directory means a planted module inside a downloaded archive cannot be imported by a script that reads it | — |
| PROC-7 | Re-downloading wastes bandwidth and **can silently change the dataset mid-analysis** — Cricsheet updates during a season | ADR-0009 makes refresh explicit and hash-detected |

### Product

| id | Why | Revisit when |
|---|---|---|
| PROD-1 | Three facts close the business as scoped: the core feature shipped free five years ago from the rights-holder-distributed incumbent (AskCricinfo, Sep 2021, 530M-MAU distribution); general assistants with ~1bn users each absorb casual stat lookup; and the one segment with proven willingness to pay — Indian real-money fantasy — was **legislated out** between Aug 2025 and May 2026. Bottom-up TAM $35–66M/yr *(est.)*, over half behind data rights sold through 2027 | A kill test returns surprisingly positive, or AskCricinfo turns out to be quietly deprecated |
| PROD-2 | The only segment with a quantifiable cost of being wrong, where historical-only data is least disqualifying, unserved at the *workflow* level, and whose output is distribution. **Marked provisional because nobody has counted it** — two internal analyses sized the same segment at ~4,500 accounts vs "low hundreds". *Those disagreements matter more than the agreements* | K5: hand-count stats-first English-language creator accounts. Below 400 the segment cannot fund two people even at 60% share |
| PROD-3 | Positioning follows from ADR-0008: exactness is the product, so "the stat you can publish" is the claim the architecture can actually back | — |
| PROD-4 | Written-down noes stop a roadmap re-litigating settled scope every quarter | — |
| PROD-5 | Usage-based API first because the buyer is a product team with a budget line; ads rejected because the audience is too small to monetise by impression | Needs accounts/metering/billing — 3–4 weeks nobody scheduled |
| PROD-6 | Four days of kill tests is cheaper than four weeks of code against an unvalidated segment | Run them before further product code |
| PROD-8 | Cricsheet licenses its *compilation* and disclaims errors; CC BY itself states it "may not give you all of the permissions necessary". **"Zero licensing cost" may be wrong if the licence does not reach the underlying facts**, and an accuracy SLA over data you did not collect is an unbounded liability either way | Counsel on whether the licence reaches the facts, **before any paid tier ships** |
| PROD-9 | Publishing the whole corpus hands a competitor the named moat; publishing none forfeits the launch artifact and the credibility it buys | Publish 100, hold the rest — or stop calling it a moat |
| PROD-10 | **Pre-committing the stop condition is what makes it a decision in Q1 2027 rather than a discovery in Q4.** Stops: accuracy plateaus below 75% after six focused weeks; or frontier assistants clear 85% on our own set; or <400 countable creator accounts **and** 0 of 10 approved API budgets | Any one ⇒ open-source the eval corpus and semantic layer, keep this as a portfolio artifact |
| PROD-11 | If the migration lands at 6–10 weeks (`DATA-5`), March 2027 is already impossible, and the definitions document plus the reproducible eval plus accounts/metering are each weeks more | Loses the IPL 2027 launch window — accepted |
| PROD-12 | These are liabilities, not roadmap: they are wrong under every possible future, so they do not need the strategy resolved first | **2 of 4 still outstanding: key rotation (`SEC-2`) and the What-If relabel (`LLM-13`)** |

---

## Part 7 — Lessons learned

Nine patterns this project paid for. Most code-review findings on this repository are one of them.

### 1. A secret in git history is permanent; rotation is the only remediation

Two Gemini keys were committed across ~6 files and live in history from `8eee9a7` through HEAD. A PR
cannot remove them. A `filter-repo` rewrite invalidates every clone and fork **and does nothing about
a key that has already been scraped**. The only step that closes the exposure is rotating the key at
the provider.

**The practice:** `.gitignore` before the first commit, a secret scanner in CI from day one, and a
`SecretStr` type so `repr()` cannot leak a key into a traceback. And check what your HTTP client logs:
`httpx` at INFO logs full request URLs, and on this provider the key travels **in the URL**.

### 2. A hardcoded model id is a time bomb with a ~12-month fuse

`gemini-1.5-flash` was hardcoded in ~6 backend files plus one frontend file. It retired 2025-09-24, so
**every LLM call in the shipped app 404s today** — and nobody noticed, because nothing exercised it.

Three compounding causes: the id was a literal in seven places (so changing it is a code change across
seven files), there was no smoke test, and nothing recorded *why* that id was chosen. Model retirement
is a **recurring** event; treat model ids, dimensions, timeouts and retry budgets as typed
configuration with research-derived defaults (`LLM-3`).

And when you do bump it, read the library's fine print: `langchain_google_genai` keeps an allowlist of
models whose `temperature` it **silently strips with a warning**. An "upgrade" to `gemini-4-*` would
quietly discard `temperature=0` and make every eval unreproducible.

### 3. Plan before you build — and keep the plan where a reviewer can see it

The audit found 100+ defects in a codebase written without a plan. The planning cost is visibly lower
than the re-doing cost, which is why `PROC-1` is in force and why this initiative produced planning
artifacts only.

But the corollary was learned the hard way: **95 recorded decisions were written under `.team/`, which
is ignored at `.gitignore:43`.** The design run had to treat them as binding constraints while reading
them from a file no clone, no reviewer and no future contributor would ever have. A decision record
outside the repository is a decision nobody will find.

That is fixed — the register is tracked at
[`research/decision-register-2026-12.md`](research/decision-register-2026-12.md) (`9aea145`) and the
audit and refactor plan at [`planning/refactor/`](planning/refactor/) (`93f1d76`), alongside this file
and [`adr/`](adr/README.md). The **second half** of the lesson is still live, though: a tracked record
is not a current one. The register is frozen at 2026-12-17, has no forward links to any ADR, and still
lists three questions as open that the ADRs decided. Publishing a decision record buys nothing unless
something says which copy is authoritative — here, `KNOWLEDGE.md` Part 4 and `adr/README.md`'s
Amendments table.

### 4. Code outranks prose — verify that a recorded gate exists

The register records `QA-4`'s CI gate and `RAG-7`'s execute-every-example rule as *implemented*. The
repository has **no `.github/` directory at all**. Every gate the new design depends on — the four-axis
ETL validation, the parity harness, the schema-token assertion, the FTS5 non-zero-hits fixture, the
hot-shape timings, eval no-regression — currently has nowhere to run.

**The practice:** when a document says a check exists, run `ls` before you believe it. And order the
work so the runner is standing before the gates are written: **CI is task one.**

### 5. A tuning knob that does not tune is worse than no knob

`as_retriever(k=3)` does not set the fetch count — it silently defaults to 4. `rag_k` was accepted as a
parameter, assigned, and never read, because the call site hardcoded 3. Both bugs are invisible
*because the system still works*. The damage is epistemic: they invite conclusions from experiments
that never ran. Assert that a configured value reaches its use site, or do not expose it.

The same shape appears in `needs_chart` (computed by every planner, consumed by nothing, and its
row-count branch could not even fire for `/h2h`) and in the dark-mode config (`data-theme` while the
palette keys off `.dark`, so it silently did nothing) and in the `Toaster` (never mounted, so every
error toast in the app was invisible).

### 6. A gate that only checks "does it run" certifies bugs

`RAG-7` requires every few-shot example to execute. All 58 do. Seven of them compute economy with the
wrong denominator — **5.6–11.2% low on economy and 10.7–20.5% low on bowling average** — and 27 of 58
are four templates with a name substituted, so at `rag_k=4` that is the group retrieval keeps
returning.

A gate asserting *valid syntax* cannot catch *wrong semantics*. Two fixes, both adopted: assert an
author-stated **row count** per example, and move the denominator out of the SQL into a typed column
the query cannot misapply (ADR-0003).

The generalisation is worth keeping: **"matches the previous implementation" is bug-compatibility, not
correctness.** The compatibility candidate's gate would have certified 7.04 as correct, which is why
the parity harness is a regression *detector* (ADR-0011).

### 7. Measure before you believe a claim — including your own

Three claims in this project's own documents were wrong, and each was caught by one cheap measurement:

| Claim | Reality | How it was caught |
|---|---|---|
| "Table selection keeps the prompt small" | Whole schema **~981 tok** (14-table list) against a 5-table selection at **983** — and then a second lesson on top: the gap is *inside* the ±15% error bar of a `chars ÷ 4` estimate, so ADR-0006 later **retired** the comparison and rests on the silent-omission argument instead | Ran the repo's own renderer |
| "469/469 attribute port" | Ceiling **461 of 812 squad players**; legacy names match Cricsheet initial-forms on only 61/469 (13%) | Ran the match |
| "43% accuracy" | The eval holds 10 cases, references tables that do not exist, and **no `.py` file reads it** | Looked for the reader |

And one measurement caught a defect that a *different* check structurally could not: an
appearance-count audit found **Ankeet Chavan with 2 legacy appearances against 13 rebuilt** — a false
attribution that absorbed another player's rows. Many-to-one collision detection cannot see it,
because the other player resolved to *nothing* rather than colliding. **Choose the check that can fail
in the way you are actually worried about.**

Related: label assumptions as assumptions. The 10× Render CPU penalty is load-bearing for every
latency argument in this document and **was never measured**. It is the cheapest unknown to close.

### 8. Derive facts; never hand-write them twice

The data-coverage window ("2008–2016") is hand-written in **eight** places — two behavioural
(`text_to_sql.py:59`, `result_formatting.py:49`), two documentary (`sql_debugging.py:136`, `db.py:25`),
and **four test files that pin the wrong claim** (`test_api.py:208`, `test_db_limits.py:9`,
`test_sql_repair.py:154`, `test_pipeline.py:260`) — and derived in none. Because the test suite landed
*during* the design run, the **correct** behaviour now fails the tests, so the fix is a coordinated
change across both sides.

One `SELECT MIN(start_date), MAX(start_date) FROM match` replaces all eight. This is still the cheapest
item in the plan and a day-one win. The same principle killed `schema.txt` (a hand-maintained schema
description that did not even execute) in favour of runtime introspection (`DATA-3`).

### 9. The obvious control is often insufficient, and the obvious architecture is often the wrong one

`mode=ro` does not stop `ATTACH DATABASE`. One layer is not defence in depth (`SEC-1`).

Recursive character splitting is the default RAG move and is **actively harmful** here: half a CTE
teaches a syntax error. "Put the data in the vector store" is the default RAG move and costs 908 MB and
~32.5 s/query for an answer that is *approximately* right, which for this product is a category error.
A vector *database* is the default move at any scale and is pure overhead at 720 documents — dropping
`chromadb` is the single biggest win for fitting a 512 MB box.

**Pick the component the numbers justify, not the one the archetype suggests** — and write down why, or
the next contributor will "fix" it back.

---

## Part 8 — What is not established, and what is waiting on you

### Open unknowns

| Unknown | Why it matters | Cost to close |
|---|---|---|
| **Query latency on Render's 0.1 CPU** | The 10× penalty is assumed and is load-bearing for every latency argument here. At ~3×, the compatibility candidate's latency objection mostly dissolves | One deploy and a timing endpoint — **the cheapest unknown in the project** |
| ~~**Gemini free-tier RPM**~~ — **closed 2026-12-18** | It is ~**20 requests/day per model per Cloud project** (`planning/06` §1), i.e. ~4 questions/day. That answer is also what demoted Gemini to fallback-and-embeddings (ADR-0013) and what killed the "calls are the binding limit" premise under `LLM-7`, ADR-0006 and ADR-0007 | — (vendor documentation; still unmeasured against a live key) |
| **Groq's real TPM behaviour on `openai/gpt-oss-120b`** | ADR-0013's whole token budget rests on ~8,000 TPM, and on whether that is counted over input only or input+output. At ~8K a single proposed `sql_generation` prompt exceeds one minute | One deploy with task `LLM-6`'s token logging — the **new** cheapest unknown in the project |
| **Whether `openai/gpt-oss-120b` exists on the free plan** | If not, the primary chat model becomes `llama-3.1-8b-instant` and the quality trade lands on the SQL stage, where it hurts most | Open the Groq console. Owner action §3 in `HANDOFF.md` |
| **Whether Groq honours `temperature=0`** | `LLM-4` and every reproducible eval depend on it, and this project has already been bitten once by a library that silently strips `temperature` (Part 7, lesson 2) | Assert effective sampling parameters in task `LLM-1`'s tests |
| **Cost to author one verified NL→SQL pair** | If it exceeds ~2 hours, 120–180 pairs is a quarter, not a phase, and a staged corpus (40 pairs, then grow) beats a big-bang rewrite | Author five and time them |
| **Whether accuracy moves at all** | If P1 is flat and P2 is below 85%, ADR-0003's thesis is wrong | The frozen gold set, which must be built **before** anything changes |
| **Obsolescence of the six pinned runtime dependencies** | No package-registry lookup has run | One `pip index` pass |
| **Dimension-reduction fidelity (768 vs 3072)** | Unmeasured, because there was no eval | An ablation once the eval exists |

### Questions for the project owner

1. **`player_meta` licence, and commercial intent.** The ESPN-derived CRAN snapshot is the only
   no-scrape route to handedness for the ~351 squad players (812 − 461) the legacy port cannot reach.
   Recommended for a personal/portfolio deployment with clear attribution; a hand-curated CSV if there
   is any commercial intent. **This blocks fr-7 and nothing else.**
2. **Is ≥85% at ≥70% coverage the right gate**, or should coverage be higher and accuracy lower?
3. **Is the narrative capability wanted at all**, or is "a number you can publish" the whole product?
   The answer decides whether the card corpus is deferred or dropped.
4. **May the 8.91 MB artifact be committed**, accepting ~85 MB of history over five years, or should it
   go to a Release asset from day one?
5. **Accept the 6–10 week range**, or ship a narrower first slice — unclamp the coverage range, swap
   the database, keep the existing corpus patched — and defer corpus v2?

### Still outstanding, independent of any of the above

- **Rotate the leaked Gemini keys** (`SEC-2`, `PROD-12`) — owner action, in AI Studio.
- **Relabel "What-If" as illustrative** (`LLM-13`, `PROD-12`) — cheap, honest, and still not done.
- **Stand up CI** (`QA-4`) — task one; every gate in the new design depends on it, and since `HOST-10`
  dropped container verification it is also the only thing that can enforce 3.12 parity.
- **Re-argue ADR-0007's stuffing strategy against a token budget** (ADR-0013, Part 2.8) — a
  prerequisite for `DATA-*` and `LLM-1`…`LLM-7`, not a follow-up. ~5,340 stuffed tokens per question
  was priced against a call budget that no longer exists.

---

## See also

| Document | What it adds |
|---|---|
| [`adr/README.md`](adr/README.md) | The fifteen ADRs, a reading order, and the Amendments table |
| [`HANDOFF.md`](HANDOFF.md) | Where the work stands, what is waiting on the owner, and this machine's environment quirks |
| [`design/data-and-rag/DESIGN.md`](design/data-and-rag/DESIGN.md) | The full recommended design: candidates, capacity numbers, failure modes, ship order |
| [`design/data-and-rag/architecture.html`](design/data-and-rag/architecture.html) | The system diagram — of the **proposed** system, not the one that ships. It and `design.json` are **stale against DESIGN.md** (old entity counts, 14 tables instead of 17) until a `system-design` run regenerates them; do not hand-edit either |
| [`design/navigation/`](design/navigation/) | Current-state navigation map and the two full candidates behind ADR-0014 |
| [`product-analysis.md`](product-analysis.md) | Market, segments, risks K1/K4/K7, and the kill tests |
| [`planning/05-frontend-ux-and-navigation.md`](planning/05-frontend-ux-and-navigation.md) | The frontend UX audit (measured) and the navigation plan → ADR-0014, ADR-0015 |
| [`planning/06-llm-provider.md`](planning/06-llm-provider.md) | The accepted Groq + Gemini decision, env vars and tasks `LLM-1`…`LLM-7` → ADR-0013 |
| [`planning/`](planning/) `00`–`04` | Vision, requirements and capacity, data-source policy, the 86-task roadmap, pre-mortem |
| [`research/decision-register-2026-12.md`](research/decision-register-2026-12.md) | The 95-entry source register — **frozen 2026-12-17**; Part 4 above is the live index |
| [`planning/refactor/`](planning/refactor/) | The refactor plan and the 125 verified audit findings |
