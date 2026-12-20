# 06 — LLM provider: Groq (chat) + new Gemini key (embeddings, fallback)

| | |
|---|---|
| **Status** | **Decision accepted by the project owner on 2026-12-18.** Implementation **not started** — tasks LLM-1…LLM-7 below. |
| **Decision record** | [ADR-0013](../adr/0013-llm-provider-groq-primary-gemini-embeddings.md) — the accepted decision, its alternatives, and what a token-bound provider does to ADR-0006/ADR-0007 |
| **Evidence** | [docs/research/free-llm-providers-2026-12.md](../research/free-llm-providers-2026-12.md), [docs/research/llm-stack-2026-12.md](../research/llm-stack-2026-12.md) |
| **Code today** | Gemini only. Every LLM/embedding client is built in `python_backend/llm.py` (`chat_model()`, `repair_chat_model()`, `embeddings()`); agents receive `BaseChatModel` / `Embeddings` via `main.py:build_planners`, so a provider switch is local to `llm.py` + `config.py`. |

## 1. Context

- The original Gemini keys (`AIzaSyCG…`, `AIzaSyAm…`) were committed to this **public** repo. Google does **not** auto-revoke leaked Gemini keys (GitHub secret scanning has no partner pattern for them), so they must be treated as live until the owner deletes them in Google AI Studio.
- The constraint is **free, no card**. GitHub Models (retired 2026-07-30), Mistral (free mode has no API), SambaNova (retired) and Cerebras (card + expiring credit) are out.
- Gemini's free tier is now ~**20 requests/day per model per Cloud project**. The pipeline **as it ships today** makes ~4–6 LLM calls per question (table selection → SQL → optional repair → formatting; summaries add a name-extraction call), so Gemini alone ≈ 4 questions/day.
- **That call count is not the one to plan against.** [ADR-0006](../adr/0006-delete-table-selection-stuff-whole-schema.md) deletes the table-selection stage, so the designed pipeline is **2–3 chat calls** (text-to-SQL → optional repair → formatting; summaries add a name-extraction call, taking it to 3–4) **plus one `embed_query`** per question. §2 and §3 below are costed against *that* pipeline, not the shipped one.

## 2. Decision

| Role | Provider | Default model (env-overridable) | Why |
|---|---|---|---|
| Deterministic chat: text-to-SQL, SQL repair (**no table-selection stage** — ADR-0006 deletes it) | **Groq** | `openai/gpt-oss-120b` (verify availability in the Groq console) | Free, no card, OpenAI-compatible; ~30 RPM / ~1,000 requests/day / **~8K tokens/min / ~200K tokens/day** |
| Prose formatting / what-if | **Groq** | same, or `llama-3.1-8b-instant` if TPM-bound | The 8B model trades SQL quality for 70K TPM — and its **request cap drops to ~250/day**, so it is a per-minute release valve, not extra daily capacity |
| Embeddings for the few-shot index | **Gemini** (new key) | `models/gemini-embedding-001` | Groq has no embeddings. 114 corpus documents batch into ~2–4 API requests per build (100 texts per request), but the dump lives in `/tmp` on Render, so the build repeats **on every cold start** — not once per deploy (LLM-7 in §5 is the fix; see the consequences below) |
| Query embedding on the hot path | **Gemini** (same key) | same | **One `embed_query` per cold question**, on the *same* ~20 req/day/model/project budget as the index build. That caps the dense retrieval leg at ~20 distinct questions/day, so retrieval **must answer from the lexical leg alone** when the quota or the endpoint is gone (`nfr-4c`, [DESIGN.md](../design/data-and-rag/DESIGN.md) §Retrieval: flagged `retrieval=lexical-only`, never failed). A 512-entry `embed_query` LRU only helps repeats |
| Fallback chat on Groq 429/outage | **Gemini** (new key) | `gemini-3.5-flash` — **this id only** | Keeps the demo alive; only ~20/day, so it is a safety net, not capacity. It is also the newest Gemini id that still honours `temperature=0` |

The new Gemini key must live in a **new** Google Cloud project (quota is per project) and be restricted to the *Generative Language API*.

**What actually binds on Groq: the daily token cap, not the request count.** At 2–3 chat calls and
roughly 5,000–13,000 tokens per question (today's `sql_generation` prompt measures 4,336 tokens; ADR-0006 +
ADR-0007 would take it to 8,500–9,700, before the formatter's up-to-`PROMPT_MAX_ROWS` rows), ~200K
tokens/day works out at **~15–40 questions/day** — the ~1,000 RPD headline is never reached, and
~8K TPM means **well under one question per minute** inside that day. Both limits are
research-derived from vendor docs, not measured ([free-llm-providers-2026-12.md](../research/free-llm-providers-2026-12.md)
§Summary); LLM-6 is the task that replaces them with real numbers.

**Gemini ids barred from the SQL stages.** `langchain_google_genai` keeps an allowlist,
`_FIXED_SAMPLING_AND_NO_PREFILL_MODELS` (`chat_models.py:1689-1707`), whose members have
`temperature`/`top_p`/`top_k` **stripped with only a warning**: every `gemini-4-*` id
(`-hydrogen`, `-neon`, `-carbon`), `gemini-3.6/3.7/3.8-flash` and `gemini-3.5-flash-lite`. Because the
fallback carries the deterministic stages, picking one of those would silently move text-to-SQL and
repair from temperature 0 to default sampling on every Groq 429, with nothing in the response to show
it. Plain `gemini-3.5-flash` is explicitly *not* on the list — which is why it is the
`GEMINI_CHAT_MODEL` default in §4, in `python_backend/config.py:100` and in `render.yaml`
([llm-stack-2026-12.md](../research/llm-stack-2026-12.md) §Recommended IDs).

## 3. Alternatives and trade-offs

| Option | For | Against | Verdict |
|---|---|---|---|
| Gemini only (new key) | No code change | ~4 questions/day; free-tier prompts may be human-reviewed | Rejected as primary |
| **Groq + Gemini** | Volume + embeddings, both free, no card | Two keys; Groq is **token-bound**, not request-bound — ~8K tokens/min *and* ~200K tokens/day on gpt-oss-120b, i.e. ~15–40 questions/day | **Chosen** |
| Cloudflare Workers AI | One account covers chat (qwen2.5-coder-32b) **and** embeddings | Two credentials (account id + token), neuron budgeting is opaque | Good future alternative |
| OpenRouter `:free` | Many models | 50 requests/day account-wide | Rejected |

Consequences to manage:
- **Token budget, not request budget, is the Groq limit — per minute *and* per day.** Keep prompts small. The levers are no longer "describe fewer tables": ADR-0006 stuffs the **whole schema** — **17 tables**, last measured at ~981 tokens over a smaller 14-table list and **due a real-tokenizer re-measurement** (ADR-0006 retired the old 981-vs-983 comparison as inside its own ±15% error bar). What is left to trim is ADR-0007's stuffed context — glossary, table docs and coverage notes cut from ~5,340 to ~**1,700 tokens** — plus `RAG_K` few-shots and `PROMPT_MAX_ROWS` (default 50) rows to the formatter. `RAG_K` and `PROMPT_MAX_ROWS` are therefore capacity knobs, not just quality knobs. A 429 must surface as a friendly "busy — try again in a minute", not a 502. ADR-0013 records what this inversion does to ADR-0006/ADR-0007.
- **Embeddings are the first quota to exhaust, and they fail hard.** `INDEX_CACHE_DIR` is `/tmp/wicketwise-index` (`render.yaml`) — tmpfs on the free instance, which also sleeps after 15 idle minutes — so the index dump does **not** survive a restart or a wake, and a rebuild costs ~2–4 Gemini embedding requests *per cold start* against a ~20/day/model/project budget. When those requests 429, `build_planners()` raises `UpstreamLLMError` (`main.py:558-560`) and the graph is never built, so **every analysis endpoint returns a 500** — not a degraded answer. Two mitigations, in order: (1) **LLM-7** below, ship the dump with the artifact so runtime needs zero embedding calls; (2) LLM-3 maps an embeddings 429 to the same friendly "busy" error rather than a generic upstream failure.
  **The hot path spends embeddings too.** Even with LLM-7 shipped, every *cold* question costs one `embed_query` against the same ~20/day budget — ~20 distinct questions/day for the dense leg, against a capacity target of 300. That is why the degradation rule is part of the design and not a nicety: on an embedding 429, timeout or outage, retrieval runs the **lexical leg alone**, RRF fuses one leg, and the answer is flagged `retrieval=lexical-only` rather than failed (`nfr-4c`). The lexical resolver itself costs zero embedding calls, which under a token-bound provider is also zero tokens.
- **Data use.** Free tiers may log/train on prompts (Gemini's terms allow human review). Public cricket questions are fine; the UI should say "don't enter personal information".
- **Model churn.** Groq's catalogue changes; ids stay in env vars, and `/health` should report the configured provider + model.

## 4. Design sketch (for LLM-1)

New settings (pydantic-settings, all env-overridable):

```
LLM_PROVIDER=groq                 # groq | gemini
GROQ_API_KEY=                     # SecretStr, required when LLM_PROVIDER=groq
GROQ_BASE_URL=https://api.groq.com/openai/v1
GROQ_CHAT_MODEL=openai/gpt-oss-120b
GROQ_PROSE_MODEL=                 # optional; defaults to GROQ_CHAT_MODEL
LLM_FALLBACK_PROVIDER=gemini      # gemini | none
GOOGLE_API_KEY=                   # new key, new project; required for embeddings
GEMINI_CHAT_MODEL=gemini-3.5-flash
GEMINI_EMBEDDING_MODEL=models/gemini-embedding-001
```

`llm.chat_model()` / `repair_chat_model()` dispatch on `LLM_PROVIDER`: Groq via an OpenAI-compatible LangChain chat client (`langchain-openai` `ChatOpenAI(base_url=…)` keeps the door open for Cloudflare/OpenRouter later; `langchain-groq` is the provider-native alternative — pick and pin at implementation time, Python 3.12-compatible). Fallback via LangChain's `.with_fallbacks([...])` on rate-limit/5xx only. `embeddings()` stays Gemini. Temperature 0 stays for deterministic stages — verify the Groq model honours it, and keep `GEMINI_CHAT_MODEL` on an id that is not on the fixed-sampling allowlist (§2), because the fallback inherits those stages.

## 5. Tasks (small; lead reviews junior work; commit after each passes)

These `LLM-n` ids are **task** ids local to this document. The decision register in
`docs/research/decision-register-2026-12.md` also has `LLM-n` ids, which are **decisions** — the two
namespaces overlap and are not the same thing (ADR-0013 flags the clash on `LLM-5`). Rows are in
**dependency order**, so `LLM-7` — added after the embeddings-quota review — sits before the `LLM-6`
smoke test that now depends on it.

| Id | Owner | Size | Depends | Files | Acceptance | Commit |
|---|---|---|---|---|---|---|
| LLM-1 | lead | M | — | `python_backend/config.py`, `python_backend/llm.py`, `python_backend/requirements.txt` | Provider switch + fallback as above; no import-time network; `ruff` clean; existing 546 tests still pass | `feat(backend): pluggable LLM provider with Groq primary and Gemini fallback` |
| LLM-2 | junior | S | LLM-1 | `python_backend/tests/test_llm_provider.py` | Tests: provider selection, missing-key errors, fallback on 429 (fake clients), embeddings stay Gemini, no network | `test(backend): cover LLM provider selection and fallback` |
| LLM-3 | lead | S | LLM-1 | `python_backend/main.py`, `python_backend/errors.py`, `python_backend/schemas.py` | 429 from any provider → typed `UpstreamLLMError` with retry-after-style client message, **including a 429 raised by `embeddings()` inside `build_planners()`** (today that path 500s every endpoint); `/health` reports provider + model | `fix(backend): map provider rate limits to a friendly error` |
| LLM-4 | junior | S | LLM-1 | `.env.example`, `render.yaml` | New env vars documented; secrets `sync: false`; Render defaults `LLM_PROVIDER=groq` | `chore(deploy): document Groq/Gemini settings for Render` |
| LLM-5 | junior | S | — | `src/components/AiFeaturePanel.tsx` (or the shared panel) | One-line notice: "Answers use free AI services — don't enter personal information." | `feat(frontend): add privacy notice to AI feature panels` |
| LLM-7 | lead | M | LLM-1 | `python_backend/index_store.py`, `python_backend/Dockerfile`, `render.yaml` | The few-shot index dump is produced **at image build time** (or committed) under the existing fingerprint key and shipped with the image, so a cold start loads vectors and issues **zero** embedding requests; a fingerprint miss still falls back to building, and the boot log says which path it took | `perf(backend): ship a prebuilt few-shot index so cold starts cost no embeddings` |
| LLM-6 | owner + lead | S | LLM-1..4, LLM-7, keys | — | Live smoke test against Render: one question per endpoint succeeds; **record tokens per question per endpoint** (prompt + completion) and divide into the ~200K/day Groq budget to get the real questions/day figure, which replaces the estimate in §2; confirm `temperature=0` is honoured and that no embedding request is issued on a warm instance | — |

## 6. Owner actions (cannot be done by agents)

1. Delete both old keys in Google AI Studio (they are not auto-revoked).
2. Create a **new Google Cloud project** → Gemini API key → restrict it to *Generative Language API*.
3. Create a Groq account → API key → check which models the free plan lists.
4. Put the keys only in the Render dashboard (`GROQ_API_KEY`, `GOOGLE_API_KEY`) and your local `.env` (gitignored). Never in code, CI or Vercel.
5. Generate one random secret (`openssl rand -hex 32`) and set it as **`API_SHARED_SECRET` on Render** and **`BACKEND_SHARED_SECRET` on Vercel** (same value; the frontend sends it as the `x-api-key` header).
