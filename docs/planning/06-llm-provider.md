# 06 — LLM provider: Groq (chat) + new Gemini key (embeddings, fallback)

| | |
|---|---|
| **Status** | **Decision accepted by the project owner on 2026-12-18.** Implementation **not started** — tasks LLM-1…LLM-6 below. |
| **Evidence** | [docs/research/free-llm-providers-2026-12.md](../research/free-llm-providers-2026-12.md), [docs/research/llm-stack-2026-12.md](../research/llm-stack-2026-12.md) |
| **Code today** | Gemini only. Every LLM/embedding client is built in `python_backend/llm.py` (`chat_model()`, `repair_chat_model()`, `embeddings()`); agents receive `BaseChatModel` / `Embeddings` via `main.py:build_planners`, so a provider switch is local to `llm.py` + `config.py`. |

## 1. Context

- The original Gemini keys (`AIzaSyCG…`, `AIzaSyAm…`) were committed to this **public** repo. Google does **not** auto-revoke leaked Gemini keys (GitHub secret scanning has no partner pattern for them), so they must be treated as live until the owner deletes them in Google AI Studio.
- The constraint is **free, no card**. GitHub Models (retired 2026-07-30), Mistral (free mode has no API), SambaNova (retired) and Cerebras (card + expiring credit) are out.
- Gemini's free tier is now ~**20 requests/day per model per Cloud project**. WicketWise makes ~4–6 LLM calls per question (table selection → SQL → optional repair → formatting; summaries add a name-extraction call), so Gemini alone ≈ 4 questions/day.

## 2. Decision

| Role | Provider | Default model (env-overridable) | Why |
|---|---|---|---|
| Deterministic chat: table selection, text-to-SQL, SQL repair | **Groq** | `openai/gpt-oss-120b` (verify availability in the Groq console) | ~1,000 requests/day free, no card, OpenAI-compatible |
| Prose formatting / what-if | **Groq** | same, or `llama-3.1-8b-instant` if TPM-bound | Same budget; the 8B model trades quality for 70K TPM |
| Embeddings for the few-shot index | **Gemini** (new key) | `models/gemini-embedding-001` | Groq has no embeddings; index is built once and cached, so it costs a handful of calls per deploy |
| Fallback chat on Groq 429/outage | **Gemini** (new key) | `gemini-4-hydrogen` or `gemini-3.5-flash` | Keeps the demo alive; only ~20/day, so it is a safety net, not capacity |

The new Gemini key must live in a **new** Google Cloud project (quota is per project) and be restricted to the *Generative Language API*.

## 3. Alternatives and trade-offs

| Option | For | Against | Verdict |
|---|---|---|---|
| Gemini only (new key) | No code change | ~4 questions/day; free-tier prompts may be human-reviewed | Rejected as primary |
| **Groq + Gemini** | Volume + embeddings, both free, no card | Two keys; Groq is **TPM-bound** (~8K tokens/min on gpt-oss-120b) | **Chosen** |
| Cloudflare Workers AI | One account covers chat (qwen2.5-coder-32b) **and** embeddings | Two credentials (account id + token), neuron budgeting is opaque | Good future alternative |
| OpenRouter `:free` | Many models | 50 requests/day account-wide | Rejected |

Consequences to manage:
- **Token budget, not request budget, is the Groq limit.** Keep prompts small: schema context only for selected tables, `RAG_K` few-shots, `PROMPT_MAX_ROWS` (default 50) rows to the formatter. A 429 must surface as a friendly "busy — try again in a minute", not a 502.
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

`llm.chat_model()` / `repair_chat_model()` dispatch on `LLM_PROVIDER`: Groq via an OpenAI-compatible LangChain chat client (`langchain-openai` `ChatOpenAI(base_url=…)` keeps the door open for Cloudflare/OpenRouter later; `langchain-groq` is the provider-native alternative — pick and pin at implementation time, Python 3.12-compatible). Fallback via LangChain's `.with_fallbacks([...])` on rate-limit/5xx only. `embeddings()` stays Gemini. Temperature 0 stays for deterministic stages (verify the Groq model honours it).

## 5. Tasks (small; lead reviews junior work; commit after each passes)

| Id | Owner | Size | Depends | Files | Acceptance | Commit |
|---|---|---|---|---|---|---|
| LLM-1 | lead | M | — | `python_backend/config.py`, `python_backend/llm.py`, `python_backend/requirements.txt` | Provider switch + fallback as above; no import-time network; `ruff` clean; existing 546 tests still pass | `feat(backend): pluggable LLM provider with Groq primary and Gemini fallback` |
| LLM-2 | junior | S | LLM-1 | `python_backend/tests/test_llm_provider.py` | Tests: provider selection, missing-key errors, fallback on 429 (fake clients), embeddings stay Gemini, no network | `test(backend): cover LLM provider selection and fallback` |
| LLM-3 | lead | S | LLM-1 | `python_backend/main.py`, `python_backend/errors.py`, `python_backend/schemas.py` | 429 from any provider → typed `UpstreamLLMError` with retry-after-style client message; `/health` reports provider + model | `fix(backend): map provider rate limits to a friendly error` |
| LLM-4 | junior | S | LLM-1 | `.env.example`, `render.yaml` | New env vars documented; secrets `sync: false`; Render defaults `LLM_PROVIDER=groq` | `chore(deploy): document Groq/Gemini settings for Render` |
| LLM-5 | junior | S | — | `src/components/AiFeaturePanel.tsx` (or the shared panel) | One-line notice: "Answers use free AI services — don't enter personal information." | `feat(frontend): add privacy notice to AI feature panels` |
| LLM-6 | owner + lead | S | LLM-1..4, keys | — | Live smoke test against Render: one question per endpoint succeeds; record token usage per question | — |

## 6. Owner actions (cannot be done by agents)

1. Delete both old keys in Google AI Studio (they are not auto-revoked).
2. Create a **new Google Cloud project** → Gemini API key → restrict it to *Generative Language API*.
3. Create a Groq account → API key → check which models the free plan lists.
4. Put the keys only in the Render dashboard (`GROQ_API_KEY`, `GOOGLE_API_KEY`) and your local `.env` (gitignored). Never in code, CI or Vercel.
5. Generate one random secret (`openssl rand -hex 32`) and set it as **`API_SHARED_SECRET` on Render** and **`BACKEND_SHARED_SECRET` on Vercel** (same value; the frontend sends it as the `x-api-key` header).
