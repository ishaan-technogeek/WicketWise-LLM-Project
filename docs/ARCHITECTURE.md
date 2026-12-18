# WicketWise — architecture and design patterns

Status: describes the code on `refactor/coding-practices` as of 2026-12-18. Proposed future changes live in `docs/planning/` (navigation: `05`, LLM provider: `06`, data + RAG: `docs/design/data-and-rag/`).

```mermaid
flowchart LR
  B[Browser<br/>React client islands] -->|server action call| SA[Next.js server actions<br/>src/app/actions/*  — BFF]
  SA -->|typed HTTP + x-api-key| GW[src/lib/backend.ts<br/>gateway]
  GW -->|HTTPS| API[FastAPI on Render<br/>python_backend/main.py]
  API --> DI[deps.py<br/>DI + bulkhead]
  DI --> P{Planner strategy<br/>summary · h2h · query · what-if}
  P --> PIPE[SqlPipeline<br/>select tables → schema → text-to-SQL → execute/repair → format]
  PIPE --> LLM[llm.py factory<br/>chat + embeddings clients]
  PIPE --> IDX[index_store.py<br/>few-shot vector index, cache-aside]
  PIPE --> DB[(db.py<br/>read-only SQLite gateway)]
```

## Frontend (Next.js 15 App Router, React 18, Tailwind + shadcn/ui)

| Pattern | Where | Why | Trade-off |
|---|---|---|---|
| **Server Components by default, client islands** | `"use client"` only on interactive components (`src/components/*`, `src/app/dashboard/page.tsx`) | Less JS shipped; secrets and data access stay on the server | Must keep the server/client boundary explicit |
| **Backend-for-Frontend (BFF) via Server Actions** | `src/app/actions/{summary,h2h,query,what-if,shared}.ts` | Browser never talks to FastAPI: no CORS, `BACKEND_URL` / `BACKEND_SHARED_SECRET` never reach the client bundle, one place for rate limits/timeouts | Every request takes an extra hop through Vercel |
| **Gateway / adapter** | `src/lib/backend.ts` | One typed HTTP client: request-time env, timeouts sized for Render cold starts, zod-validated responses, backend error envelope → user-safe message | All backend calls must go through it (by convention + lint/review) |
| **Result type instead of throwing** | `src/lib/action-result.ts` (`{ ok: true, data } \| { ok: false, error }`) | Next.js redacts thrown server-action errors in production, so throwing would show users an opaque digest | Callers must check `ok` |
| **Validate at every boundary** | `src/lib/input-limits.ts` (zod input), response schemas in `backend.ts` | Bad input never reaches the backend; backend drift fails loudly | Schemas must track `python_backend/schemas.py` |
| **Custom hook + presentational components** | `src/hooks/use-ai-feature.ts` + `src/components/{AiFeaturePanel,ChatPanel}.tsx`; the four feature components are thin configs | Replaced four copy-pasted submit/loading/toast/save implementations that behaved four different ways | One abstraction to understand before changing a feature |
| **Context provider for cross-cutting client state** | `src/contexts/dashboard-context.tsx` | Saved insights/queries shared by panels; versioned, hydration-safe `localStorage` | Not shareable across devices (no accounts yet) |
| **Design system: shadcn/ui on Radix + CSS-variable tokens** | `src/components/ui/*`, `src/app/globals.css`, `tailwind.config.ts`; `next-themes` class strategy | Accessible primitives; light/dark via tokens | shadcn files are copied-in code we own; token values must meet contrast (see `05` §2) |
| **Error boundary** | `src/app/error.tsx` | A crash in a panel does not blank the app | — |

Deliberately **not** used: a global state library (Redux/Zustand — not needed at this size), React Query (was installed, never used), any LLM call from the frontend (removed with Genkit).

### Why frontend files were deleted (25 removed, 13 added; `src/` went from 59 → 47 files)

All deletions were deliberate and are traceable to verified audit findings ([docs/planning/refactor/audit-findings.md](planning/refactor/audit-findings.md)):

| Deleted | Count | Reason | Replaced by |
|---|---|---|---|
| `src/ai/**` (Genkit instance, `dev.ts`, 4 flows) | 6 | A **second LLM pass** re-summarised the backend's already-written prose (fe-1); summary flow POSTed `/summary` **twice** (fe-2); `'use server'` files exported non-async values that break `next build` (fe-3); `dev.ts` imported files that do not exist (fe-8/dx-1); required a second Gemini key in the frontend (fe-18); the `@genkit-ai/googleai` package no longer exists under that name | `src/app/actions/*` + `src/lib/backend.ts` (one LLM owner: the backend) |
| `src/services/{ipl,python-ai}.ts` | 2 | Hardcoded `localhost:8000` / a non-existent `:5000/answer`; response types (`IplStats`) did not match what the backend returns (fe-6, fe-7, fe-16) | `src/lib/backend.ts` |
| `src/components/ui/*` (accordion, alert-dialog, alert, badge, calendar, chart, checkbox, form, menubar, popover, progress, radio-group, scroll-area, slider, switch, table, tabs) | 17 | **Zero importers on `main`** (verified with `git grep` for each), plus ~13 npm packages only they needed (Radix primitives, `recharts`, `react-day-picker`, `date-fns`, `react-hook-form`) (fe-21) | Nothing needed. They are generated files — re-add any with `npx shadcn@latest add <name>` when a feature uses it |

Side effect: ~25 npm dependencies removed, including the Genkit/Firebase tree that carried most of the 73 `npm audit` findings. (Commit `f500621`'s message says "18 unused shadcn components"; the actual count is 17.)

## Backend (FastAPI + LangChain 1.x LCEL + SQLite)

| Pattern | Where | Why | Trade-off |
|---|---|---|---|
| **Layered architecture, flat modules** | API: `main.py`, `schemas.py`, `deps.py` → orchestration: `agents/` → infrastructure: `db.py`, `llm.py`, `index_store.py` → cross-cutting: `config.py`, `errors.py`, `logging_config.py` | Clear dependency direction without ceremony | Not full Clean/Hexagonal: the lead chose flat modules over a `core/api/services` tree for 5 routes (refactor plan, decision 3). Revisit if the codebase grows |
| **Application factory + composition root** | `create_app(settings)`, `lifespan()`, `build_planners()` in `main.py` | Planners, index and clients are built **once** at startup, not at import or per request; tests build apps with fakes | Startup does more work (index load) |
| **Dependency injection** | FastAPI `Depends`: `get_planner`, `get_connection`, `require_api_key`, `pipeline_slot` (`deps.py`) | Swappable seams; the 546 tests use `dependency_overrides` and fake LLMs | Indirection when reading a route |
| **Strategy + template method** | `agents/planner.py`: one `Planner` ABC (`plan() -> PlanResult`); `SummaryPlanner`, `H2HPlanner`, `QueryPlanner`, `WhatIfPlanner` | One contract (there used to be four copy-pasted base classes) | — |
| **Pipeline** | `SqlPipeline` in `agents/planner.py`: dataset selection → schema cleaning → text-to-SQL → execute + repair loop → formatting; each stage an LCEL chain `prompt \| llm \| parser` | Shared steps live once; each planner keeps only what is specific to it | A stage change affects all planners |
| **Factory for external clients** | `llm.py`: `chat_model()`, `repair_chat_model()`, `embeddings()` — the only place providers are constructed | Model ids/timeouts/retries in one place; makes the Groq switch (`06`) local | — |
| **Gateway with defence in depth** | `db.py`: read-only URI → SQLite authorizer allowlist → single SELECT/WITH guard → row cap → per-cell byte cap → watchdog timeout | LLM-written SQL is untrusted input; any one layer can fail without data loss | A legitimate exotic query shape may be refused (by design) |
| **Typed configuration (12-factor)** | `config.py`: pydantic-settings `Settings` via `@lru_cache get_settings()`; `SecretStr` keys | No hardcoded config; secrets never in repr/logs | Every new knob needs a field |
| **Exception hierarchy + boundary translation** | `errors.py` (`WicketWiseError` → `SqlGuardError`, `UpstreamLLMError`, …); one handler in `main.py` emits an error envelope with a request id | Clients get safe messages + status codes; internals only in logs | — |
| **Resilience: timeout budget, bounded retries, bulkhead, body limit** | `agents/budget.py` (`Deadline`), `llm.py` retries, `asyncio.Semaphore` (`MAX_CONCURRENT_PIPELINES`), `BodySizeLimitMiddleware` | Fits Render's 512 MB / 0.1 CPU and free LLM quotas | Requests can be refused under load (with a clear error) |
| **Cache-aside index** | `index_store.py`: `InMemoryVectorStore` built once, dumped to disk, fingerprinted | No re-embedding on every boot; dropped `chromadb` (memory, native wheels) | Index must be rebuilt when the example corpus changes (fingerprint handles it) |
| **Schema-first API (DTOs)** | `schemas.py`: request models with `extra="forbid"`, response models | Contract the frontend validates against; OpenAPI generated | Changes must be mirrored in `src/lib/backend.ts` |

Deliberately **not** used: an ORM (all queries are read-only analytical SQL written by the LLM and guarded), async DB/LLM drivers (handlers are sync and run in FastAPI's threadpool — simpler; revisit for scale), microservices.

Skills that informed these choices (installed user-level under `~/.claude/skills/`): `vercel-react-best-practices`, `nextjs-app-router-patterns`, `web-design-guidelines`, `fastapi-templates`, `python-*` (configuration, error handling, project structure, anti-patterns, code style, testing), `langchain-architecture`, `architecture-patterns`.
