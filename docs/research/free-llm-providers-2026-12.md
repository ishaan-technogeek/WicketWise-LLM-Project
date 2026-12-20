# Free LLM API providers — research snapshot (2026-12-18)

Why this exists: the original Gemini keys were committed to this public repo and must be treated as compromised, so the project needed a replacement key that costs nothing. This is the evidence behind [docs/planning/06-llm-provider.md](../planning/06-llm-provider.md).

**Confidence caveat.** Most vendor docs (Groq, OpenRouter, Hugging Face, and now `ai.google.dev` → `aistudio.google.com`) return HTTP 403 to automated fetchers, so most rows below rest on **secondary sources** (GitHub READMEs, dated issue threads quoting verbatim 429 errors, recent articles). Cloudflare, Cohere, Cerebras, Mistral and GitHub docs were read first-hand. Re-check limits in each provider's console before relying on them; every limit marked *unconfirmed* was not verified.

## Summary

| Provider | Free today? | Card? | Best free chat model + limits | Embeddings on free tier | Data-use caveat | OpenAI-compatible base URL |
|---|---|---|---|---|---|---|
| **Google Gemini (AI Studio)** | Yes | No | `gemini-4-hydrogen` — **~20 requests/day per model per Google Cloud project** (RPM/TPM unconfirmed) | **Yes** — `gemini-embedding-001`, `gemini-embedding-2` | Free ("Unpaid Services") prompts and outputs may be used to improve Google products; **human reviewers may read them**; do not send personal data. Attaching a Cloud Billing account flips data terms to "paid" even inside free quota. | `https://generativelanguage.googleapis.com/v1beta/openai/` |
| **Groq** | Yes | No | `openai/gpt-oss-120b` — ~30 RPM / **~1,000 RPD / ~8K TPM** / 200K TPD; `llama-3.1-8b-instant` — 30 RPM / 250 RPD / 70K TPM | **No** | Unconfirmed (one gateway classifies Groq as "may log") | `https://api.groq.com/openai/v1` |
| **Cloudflare Workers AI** | Yes | No (for the 10k/day allocation) | 10,000 "neurons"/day shared; `qwen2.5-coder-32b-instruct` (code model, good for SQL), `llama-3.3-70b-instruct-fp8-fast`, `gpt-oss-*` | **Yes** — `bge-m3`, `bge-base-en-v1.5`, `embeddinggemma-300m` | Unconfirmed | Needs account id + token; OpenAI-compatible routes exist but verify |
| **OpenRouter `:free`** | Yes | No | **50 free-model requests/day account-wide** (≈1,000/day after a credit purchase; threshold unconfirmed) | Effectively no | Training/logging toggles in account privacy settings | `https://openrouter.ai/api/v1` |
| NVIDIA build.nvidia.com | Yes (credit pool) | Appears no | ~40 req/min account-wide | Yes | Unconfirmed | Yes |
| Hugging Face Inference Providers | Tiny | No | ~$0.10/month router credit | via router | Unconfirmed | `https://router.huggingface.co/v1` |
| Cohere trial | Yes | Unconfirmed | 20 req/min, **1,000 calls/month** | Yes — `embed-v4.0` | Docs silent | Yes |
| GitHub Models | **Retired 2026-07-30** | — | — | — | — | — |
| Mistral | **No API on free mode** (calls return HTTP 402) | — | — | — | — | — |
| Cerebras | Not truly free: $5 credit needs a verified card, expires in 30 days | Yes | — | — | — | — |
| SambaNova | **Free tier retired** (June 2026) | — | — | — | — | — |

## Key notes

- **Gemini free tier is a demo budget.** Verbatim 429s quoted in three independent repos: `GenerateRequestsPerDayPerProjectPerModel-FreeTier`, limit **20**. Quota is per Google Cloud **project** (a new key in the same project does not help) and resets at midnight US Pacific. WicketWise makes ~4–6 LLM calls per question (table selection → SQL → optional repair → formatting), so ~20 RPD ≈ 4 questions/day.
- **Groq's binding limit is tokens, not requests — per minute *and* per day.** `gpt-oss-120b` allows ~1,000 requests/day but only ~**8K tokens/minute** *and* ~**200K tokens/day** (the TPD column in the table above). A prompt with a wide schema context can consume a minute's budget in one or two calls; and at WicketWise's ~5,000–13,000 tokens per question the **daily** cap works out at **~15–40 questions/day**, so the ~1,000-requests/day headline is never reached. Do not quote the per-minute limit on its own — losing the daily cap is what made the request figure look like capacity. `llama-3.1-8b-instant` inverts the trade-off (70K TPM, 250 RPD) at lower SQL quality. Groq's model list changes — one late-2026 registry marks some models as paid-tier; confirm in the console.
- **Leaked Gemini keys are not auto-revoked.** GitHub's secret-scanning pattern table lists `google_gemini_api_key` with no partner notification and no push protection, so a key pushed to a public repo is not reported to Google. Treat it as live until the owner deletes it. Source: <https://docs.github.com/en/code-security/secret-scanning/introduction/supported-secret-scanning-patterns> (fetched 2026-12-18).
- **Current Gemini model ids** (late 2026): `gemini-4-hydrogen` (documented free-tier default), `gemini-4-neon/-carbon/-argon`, `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash(-lite)`, aliases `gemini-flash-latest`. `langchain-google-genai` strips `temperature` for several newer ids (see [llm-stack-2026-12.md](llm-stack-2026-12.md)).

## Sources (secondary unless noted)

- Gemini: [google-gemini/cookbook README](https://github.com/google-gemini/cookbook) (2026-12-16); 429 quotes in NathanZK/tenx-routed-harness#129 (2026-12-12), tech-cosmos/gemini-hack#29 (2026-11-21), happypeepo/innodata#23 (2026-12-01); Gemini API additional terms text mirrored in aboutcode-org/scancode-toolkit.
- Groq: dev.to/lucas_ferreira "Como usar a API Groq grátis" (2026-11-02); tashfeenahmed/freellmapi quotas doc (2026-12-17).
- OpenRouter: NathanZK/tenx-routed-harness#129; RESMP-DEV/ccr-rust evidence file (2026-10-19, live 429 "limit 1000").
- Cloudflare (first-hand): <https://developers.cloudflare.com/workers-ai/platform/pricing/> (modified 2026-12-14), models list.
- Cohere (first-hand): <https://docs.cohere.com/docs/rate-limits>.
- Cerebras (first-hand): <https://inference-docs.cerebras.ai/support/rate-limits>.
- Mistral (first-hand): <https://docs.mistral.ai/deployment/laplateforme/tier/>.
- GitHub Models retirement (first-hand): <https://docs.github.com/en/github-models/use-github-models/prototyping-with-ai-models>.
- NVIDIA / HF / SambaNova: tashfeenahmed/freellmapi supported-platforms table (2026-12-17).
