# ADR-0013: Groq is the primary chat/SQL provider; a new Gemini key serves embeddings and fallback

**Status**: Accepted (2026-12-18, by the project owner) — **not implemented**; tasks `LLM-1`…`LLM-7`
**Date**: 2026-12-18
**Area**: llm / provider / capacity
**Amends**: `LLM-1`, `LLM-2`, `LLM-7` · **Re-opens the premise of**: [ADR-0006](0006-delete-table-selection-stuff-whole-schema.md), [ADR-0007](0007-index-only-nl-sql-pairs.md)

## Context

Two forcing problems arrived together.

1. **The keys leaked.** Both original Gemini keys (`AIzaSyCG…`, `AIzaSyAm…`) are committed to this
   **public** repository and live in history from `8eee9a7` through HEAD. GitHub secret scanning has no
   partner pattern for Gemini keys, so Google does **not** auto-revoke them: they must be treated as
   live until the owner deletes them in AI Studio (`SEC-2`, `PROD-12`).
2. **The free tier moved.** Gemini's free tier is now ~**20 requests per day, per model, per Cloud
   project**. The shipped `/query` pipeline makes ~4–6 LLM calls per question (table selection → SQL →
   optional repair → formatting; summaries add a name-extraction call), so **Gemini alone is ~4
   questions per day** — below the threshold at which the demo can be shown to anyone.

The hard constraint is unchanged: **free, and no card on file.** That eliminates GitHub Models
(retired 2026-07-30), Mistral's free mode (no API), SambaNova (retired) and Cerebras (card plus an
expiring credit).

All provider limits in this ADR are **research-derived from vendor documentation, not measured** —
there is still no valid key of any kind on this project, and no end-to-end run with a real LLM has ever
happened (`HANDOFF` §7). Treat every number below as a figure to confirm in the Groq console and AI
Studio, not as an observation.

## Decision Drivers

- `nfr-4`: a design that adds an LLM call must delete one. (This ADR is what forces that driver to be
  restated in tokens — see Rationale.)
- The provider boundary must stay a **one-file change**: every client is built in
  `python_backend/llm.py` (`chat_model()`, `repair_chat_model()`, `embeddings()`), and agents receive
  `BaseChatModel` / `Embeddings` through `main.py:build_planners`.
- Embeddings are required by `RAG-1`/`RAG-2` and by ADR-0007; a chat-only provider cannot serve the
  whole system on its own.
- A rate-limit response must degrade to a friendly "busy — try again in a minute", never a 502
  (`SEC-4`).

## Considered Options

### Option 1: Gemini only, on a new key in a new Cloud project

- **Pros**: zero code change; one credential; embeddings and chat from one vendor.
- **Cons**: ~**4 questions/day** at 4–6 calls per question. Free-tier prompts may be human-reviewed
  under Google's terms. A single curious visitor exhausts the day.
- **Verdict**: rejected as primary, retained as fallback and as the embeddings provider.

### Option 2: Groq primary, Gemini secondary (**chosen**)

- **Pros**: ~**1,000 requests/day** free with no card, an OpenAI-compatible API (so the same client
  code also reaches Cloudflare or OpenRouter later), and Gemini still available where Groq has no
  product (embeddings) and as an outage fallback.
- **Cons**: two credentials to manage. Groq is **TPM-bound** — ~**8K tokens/minute** on
  `openai/gpt-oss-120b` — which is a *different* scarce resource from the one the retrieval ADRs were
  argued against. `temperature=0` support is unconfirmed on that model. The catalogue churns.

### Option 3: Cloudflare Workers AI

- **Pros**: one account covers both chat (`qwen2.5-coder-32b`) **and** embeddings — the only candidate
  that removes the two-vendor split.
- **Cons**: two credential parts (account id + API token), and "neuron" budgeting is opaque enough that
  the free envelope cannot be sized in advance.
- **Verdict**: the best future alternative; revisit if Groq's TPM proves unworkable.

### Option 4: OpenRouter `:free` tier

- **Pros**: many models behind one key.
- **Cons**: 50 requests/day **account-wide**, which is worse than Gemini per question.
- **Verdict**: rejected.

## Decision

| Role | Provider | Default model (env-overridable) | Budget that binds |
|---|---|---|---|
| Deterministic chat: text-to-SQL, SQL repair | **Groq** | `openai/gpt-oss-120b` | ~8K tokens/**minute** *and* ~200K tokens/**day** |
| Prose formatting / what-if | **Groq** | same, or `llama-3.1-8b-instant` when TPM-bound (70K TPM, lower quality, **and its request cap drops to ~250/day**) | ~8K / 70K TPM |
| Embeddings for the few-shot index | **Gemini**, new key | `models/gemini-embedding-001` @ 768 dims | ~20 req/day — ~2–4 requests per index build, and that build recurs **per cold start, not per deploy**, because `INDEX_CACHE_DIR` is tmpfs `/tmp` (see Risks; task `LLM-7` in [`../planning/06-llm-provider.md`](../planning/06-llm-provider.md) §5 is the fix) |
| Query embedding on the hot path | **Gemini**, same key | same | ~20 req/day — **one `embed_query` per cold question** on the same budget, so the dense retrieval leg must degrade to lexical-only when it is gone (`nfr-4c`) |
| Fallback chat on Groq 429 or outage | **Gemini**, new key | `gemini-3.5-flash` — **this id only** | ~20 req/day — a safety net, not capacity |

`gemini-3.5-flash` is not a conservative default, it is the **only** safe one: `langchain_google_genai`
strips `temperature`/`top_p`/`top_k` with a bare warning for every id on
`_FIXED_SAMPLING_AND_NO_PREFILL_MODELS` (`chat_models.py:1689-1707`) — all `gemini-4-*`,
`gemini-3.6/3.7/3.8-flash`, `gemini-3.5-flash-lite`. Because the fallback carries the *deterministic*
stages, any of those would silently move text-to-SQL and repair off temperature 0 on every Groq 429,
with nothing in the response to show it ([`../KNOWLEDGE.md`](../KNOWLEDGE.md) Part 7, lesson 2 — the same trap, a second time).

The new Gemini key must live in a **new Google Cloud project** (quota is per project, so a new key in
the old project inherits nothing) and be restricted to the *Generative Language API*. Model ids stay in
environment variables (`LLM-3`); `/health` reports the configured provider and model.

The design sketch, the env-var set and tasks `LLM-1`…`LLM-7` live in
[`../planning/06-llm-provider.md`](../planning/06-llm-provider.md) §4–§5.

## Rationale

### The part that matters beyond the provider: the binding constraint inverts

`LLM-7` — and with it ADR-0006's central argument and ADR-0007's stuffing strategy — rests on one
sentence: *calls, not tokens, are the binding limit.* That was true of a per-minute-request-capped
Gemini tier. It is **false** of Groq, where the request budget (~1,000/day) is generous and the token
budget (~8K/min) is not.

The arithmetic, using this project's own measured prompt sizes:

| Prompt | Tokens | Source |
|---|---|---|
| `sql_generation` today | **4,336** | measured, ADR-0006 |
| `sql_generation` under ADR-0006 + ADR-0007 | **8,500–9,700** | measured components: whole schema ~981 (14-table rendering; 17 tables now specified, so this is a lower bound) + glossary ~2,400 + table docs ~1,540 + coverage ~1,400 + k exemplars at ~770 each |
| Groq free budget, `openai/gpt-oss-120b` | **~8,000 / minute** and **~200,000 / day** | vendor docs, unverified |

**A single proposed `sql_generation` prompt is larger than the entire per-minute budget.** Add the
formatting call (template plus up to `PROMPT_MAX_ROWS=50` rows — unmeasured) and one question costs
roughly 5,000–13,000 tokens depending on which design is in force. Two consequences, and the daily one
is the one nobody expected:

- **Per minute:** well **under one question per minute**, and the proposed retrieval design is roughly
  **2× more expensive per question** than the one that ships today.
- **Per day:** ~200,000 tokens ÷ ~5,000–13,000 = **~15–40 questions/day.** The ~1,000-requests/day
  headline that justified choosing Groq **is never reached** — the token cap binds first, by a factor
  of 25 or more. Groq is still the right choice (~15–40/day beats Gemini's ~4), but it is the right
  choice by a much narrower margin than the request figure suggests, and anyone planning capacity from
  "1,000 requests/day" will be wrong.

### What survives the inversion, and what does not

This is deliberately split, because the two retrieval ADRs are not equally exposed.

- **ADR-0006 survives, on a different argument.** Deleting the stage removes one chat call **and** one
  embed call, and under a TPM-bound provider a deleted call is a deleted prompt: the stage spent its own
  instructions plus its retrieved exemplars, so the saving is in the budget that now binds. What must be
  struck from ADR-0006 is the sentence "calls, not tokens, are the binding limit" (it is now the
  reverse) and its revisit trigger "if Gemini's free-tier RPM turns out to be generous" (answered: it is
  ~20/day — see the register's `LLM-7`).
  **Correction, 2026-12-20:** this ADR originally rested that bullet on "the whole 14-table schema
  renders at 981 tokens, less than today's 983-token 5-table selection". ADR-0006 has since **retired
  that comparison** — both figures are `chars ÷ 4` at ±15%, a 0.2% gap decides nothing, and they are not
  like-for-like — and the schema it now specifies is **17 tables**, pending a real-tokenizer
  re-measurement. The conclusion is unchanged; the evidence for it is the structural one (a silently
  omitted table is unrepresentable) plus the deleted-prompt saving, not the 981-vs-983 number.
- **ADR-0007's stuffing strategy is genuinely re-opened.** The prompt growth from 4,336 to
  8,500–9,700 tokens is almost entirely ADR-0007's ~**5,340 stuffed tokens** (glossary, table docs,
  coverage notes) plus `k` exemplars, *not* the schema. ADR-0007 chose stuffing over retrieval because
  a retrieval round trip cost a scarce call; now the tokens it saves a call with are themselves the
  scarce thing. **The trade has reversed sign**, and the stuffed corpora no longer fit at full size —
  ADR-0007 now carries a trim from ~5,340 to ~1,700 tokens so that `sql_generation` plus one repair
  attempt stays inside a minute. Its lexical resolver (40/40 top-1 at **zero** embedding calls) is
  unaffected and gets stronger: zero calls is now also zero tokens.
  **With one caveat that stops this from becoming "just retrieve everything":** embedding calls are
  cheap in *count* but sit on the ~20/day budget and currently recur **per cold start** (see Risks), so
  "retrieve the glossary instead of stuffing it" only becomes safe once task `LLM-7` ships a prebuilt
  index dump. Order matters here exactly as it did in ADR-0006.

Nothing in that re-opening is settled here. ADR-0007 is `Proposed` and unimplemented; this ADR records
that **its premise must be re-argued against a token budget before any `DATA-*` or `LLM-1`…`LLM-7`
work starts**, which is the cheap ordering, not a new design.

### Why not simply keep the pipeline small instead

Because the pipeline is already as short as the design allows (2 chat + 1 embed after ADR-0006), and
the remaining levers are all token levers: which context is stuffed vs retrieved, `RAG_K`, and
`PROMPT_MAX_ROWS`. That is exactly the point — the optimisation target changed, so the design knobs
changed with it.

## Consequences

### Positive

- The demo becomes showable: ~1,000 requests/day instead of ~4 questions/day.
- Embeddings keep working: 114 corpus documents batch at 100 texts/request, so an index build is ~2–4
  API requests. That cost is **per cold start, not per deploy** — the dump lives in tmpfs `/tmp` on an
  instance that sleeps after 15 idle minutes — until task `LLM-7` (`06` §5) ships the dump with the
  artifact, which is what turns it into a build-time cost paid once.
- An OpenAI-compatible client leaves the door open to Cloudflare and OpenRouter with no further
  rewrite.
- The provider switch is confined to `python_backend/llm.py` + `config.py`, exactly as `BE-3`'s DI seam
  was built for; the 546 existing tests mock at that seam and are unaffected.

### Negative

- **Two vendors, two failure modes, two dashboards** — and a Groq outage now degrades to a ~20/day
  fallback, which is a capacity cliff rather than a graceful one.
- **Tokens become a design constraint on every prompt**, which re-opens ADR-0007 (above) and makes
  `RAG_K` and `PROMPT_MAX_ROWS` capacity knobs rather than quality knobs.
- Free tiers may log or train on prompts (Gemini's terms permit human review). Cricket questions are
  harmless, but the UI must carry a "don't enter personal information" notice (task `LLM-5` in `06`
  §5 — not the register's `LLM-5`, which is a different decision).
- Retries now multiply *tokens*, not just requests — `LLM-6`'s retry budget needs re-reading in that
  light.

### Risks

- **Embeddings are the first quota to exhaust, and they fail hard.** `INDEX_CACHE_DIR` is
  `/tmp/wicketwise-index` (`render.yaml`) — tmpfs on a free instance that sleeps after 15 idle minutes
  — so the dump survives neither a restart nor a wake, and a rebuild costs ~2–4 Gemini requests **per
  cold start** against ~20/day. When those 429, `build_planners()` raises `UpstreamLLMError`
  (`main.py:558-560`) and the graph is never built, so **every analysis endpoint returns a 500** rather
  than a degraded answer. Mitigations in order: (1) task `LLM-7` — ship the dump with the artifact so
  runtime needs zero embedding calls; (2) task `LLM-3` — map an embeddings 429 to the same friendly
  "busy" error. This is the single most likely way the accepted design fails on day one.
- **`openai/gpt-oss-120b` may not exist on the free plan** under that id. Unverified: nobody has opened
  the Groq console. If it is absent, `llama-3.1-8b-instant` (70K TPM) is the fallback and the quality
  trade moves to the SQL stage, where it matters most.
- **`temperature=0` may not be honoured.** `LLM-4` and every reproducible eval depend on it; the same
  trap already bit this project once, where `langchain_google_genai` silently strips `temperature` for
  allowlisted models ([`../KNOWLEDGE.md`](../KNOWLEDGE.md) Part 7, lesson 2). Assert the effective sampling parameters in LLM-1's tests.
- **Catalogue churn.** Groq retires models faster than Google. `LLM-3` (ids as configuration) is the
  mitigation; the tripwire is `/health` reporting the configured model.
- **Revisit trigger.** If a live token measurement (task LLM-6 records tokens per question) shows one
  question exceeding the per-minute budget, the next move is **Cloudflare Workers AI** (Option 3) or
  cutting stuffed context per ADR-0007's re-opened premise — in that order, because the first is a
  config change and the second is a design change.

## Implementation Notes

- Settings and the dispatch sketch are in `06-llm-provider.md` §4; do not duplicate them here.
- Task `LLM-6` must record **tokens per question, per endpoint**, not just latency. Without that number
  the token budget above stays an estimate and this ADR's revisit trigger cannot fire.
- Fallback via LangChain's `.with_fallbacks([...])`, armed on rate-limit and 5xx **only** — never on a
  malformed-SQL error, which would spend the ~20/day budget on a bug.
- `06-llm-provider.md` §2 **no longer lists "table selection" as a Groq role** (corrected 2026-12-20);
  its §1 now costs the designed pipeline at 2–3 chat calls plus one `embed_query`, with the shipped
  4–6-call figure labelled as today's code. The scheduling constraint stands regardless: `LLM-1` and
  the ADR-0006 work must not be scheduled independently, because whichever lands first changes the
  prompt the other one budgets for.
- The `LLM-n` ids in `06` §5 are **task** ids local to that document and are not the register's `LLM-n`
  decision ids. `LLM-15` is the register id for this decision. In particular the register's `LLM-7` is
  the "RPM is the binding limit" decision this ADR amends, while `06`'s `LLM-7` is the prebuilt-index
  task; where this ADR means the task it says "task `LLM-7`".
- The shared secret is a separate decision (`SEC-8`): one value, named `API_SHARED_SECRET` on Render
  and `BACKEND_SHARED_SECRET` on Vercel, sent as the `x-api-key` header.

## Related Decisions

- [ADR-0006](0006-delete-table-selection-stuff-whole-schema.md) — the call-count argument this ADR
  re-grounds
- [ADR-0007](0007-index-only-nl-sql-pairs.md) — the stuffing strategy this ADR re-opens
- Register: `LLM-1` (chat model), `LLM-2` (embeddings), `LLM-3` (ids as configuration), `LLM-4`
  (`temperature=0`), `LLM-6` (timeout/retry budget), `LLM-7` (RPM as the binding limit — **amended**),
  `SEC-2` (key rotation), `SEC-8` (shared secret), `HOST-1` (Render Free)

## References

- [`../planning/06-llm-provider.md`](../planning/06-llm-provider.md) — the accepted plan, env vars and
  tasks `LLM-1`…`LLM-7`
- [`../research/free-llm-providers-2026-12.md`](../research/free-llm-providers-2026-12.md) — provider
  survey and free-tier figures
- [`../research/llm-stack-2026-12.md`](../research/llm-stack-2026-12.md) — LangChain 1.x client surface
- [`../HANDOFF.md`](../HANDOFF.md) §3, §7 — owner actions and the known-gaps list
