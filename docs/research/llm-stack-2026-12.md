## WicketWise dependency + Gemini migration research (2026-12-17)

### (a) Gemini models — `gemini-1.5-flash` is dead, and so are its first two successors

Vertex AI model-lifecycle table ([docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/model-versions](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/learn/model-versions)):

| Model ID | Released | Retired | Replacement |
|---|---|---|---|
| `gemini-1.5-flash-001` / `-002` | 2024-05-24 / 09-24 | **2025-05-24 / 2025-09-24** | `gemini-2.5-flash-lite` (itself now retired) |
| `gemini-2.0-flash` / `-lite` | 2025-02 | **2026-06-01** | `gemini-3.5-flash-lite` |
| `gemini-2.5-pro` / `-flash` / `-flash-lite` | 2025 | **2026-10-20** | `gemini-3.8-flash` / `gemini-3.5-flash-lite` |
| `gemini-3.5-flash` | 2026-05-19 | ≥2027-05-19 | — |
| `gemini-3.5-flash-lite` | 2026-07-21 | ≥2027-07-21 | — |
| `gemini-3.8-flash` | 2026-09-02 | ≥2027-09-02 | — |
| `gemini-4-hydrogen` / `-neon` / `-carbon` / `-argon` | 2026 | ≥2027-10 | — |
| `text-embedding-004` / `-005` | 2024 | **2027-04-01** | `gemini-embedding-001` |
| `gemini-embedding-001` | 2025-05-20 | ≥2028-05-20 | — |
| `gemini-embedding-2` | 2026-04-22 | — | — |

**So all three models the app names are broken or expiring**: `gemini-1.5-flash` (6 backend files + `src/ai/ai-instance.ts:12`) has been retired for >1 year — every LLM call 404s. `gemini-2.0-flash` is not a valid migration target either (retired 2026-06-01). `text-embedding-004` still resolves but retires 2027-04-01.

**Recommended IDs:**
- **Chat/SQL: `gemini-3.5-flash`.** Only sensible choice here, because it is the newest cheap model that still honours `temperature`. `langchain_google_genai` hard-codes an allowlist of models that *ignore* custom sampling — `gemini-3.5-flash-lite`, `gemini-3.6-flash`, `gemini-3.7-flash`, `gemini-3.8-flash`, `gemini-4-carbon`, `gemini-4-hydrogen`, `gemini-4-neon` — and strips `temperature`/`top_p`/`top_k` with a warning (`_FIXED_SAMPLING_AND_NO_PREFILL_MODELS`, `libs/genai/langchain_google_genai/chat_models.py:1689-1707`, [langchain-ai/langchain-google](https://github.com/langchain-ai/langchain-google)). Plain `gemini-3.5-flash` is explicitly *not* affected, so `temperature=0` for deterministic SQL still works.
- **Free-tier default: `gemini-4-hydrogen`** — the [cookbook README](https://github.com/google-gemini/cookbook/blob/main/README.md) calls it "the default Gemini 4 model available on both the free and paid tiers", and it is the default across all quickstarts. Use it if you prefer newest-and-free, but **drop `temperature`** (silently ignored).
- **Cheapest: `gemini-3.5-flash-lite`** (also fixed sampling).
- **Embeddings: `models/gemini-embedding-001`** — Google's own recommendation ("for superior embedding quality … our large model designed to provide the highest performance", [get-text-embeddings](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/embeddings/get-text-embeddings)), used as `models/gemini-embedding-001` in [Embeddings_REST.ipynb](https://github.com/google-gemini/cookbook/blob/main/quickstarts/rest/Embeddings_REST.ipynb). Supports `output_dimensionality` (up to 3072) and `task_type`. `gemini-embedding-2` exists (multimodal, long sequences) but is newer/less proven.

**Free-tier rate limits — could not verify exact numbers.** The Gemini API docs were migrated off `ai.google.dev` to `aistudio.google.com/docs/*` (301 redirects), and that host returns **HTTP 403 to automated fetchers**, so `aistudio.google.com/docs/rate-limits` is not machine-readable. What is confirmed: a free tier exists and `gemini-4-hydrogen` is on it; the Flex/Priority inference tiers are **paid-only** ("This notebook won't run with the Free Tier", [Inference_tiers.ipynb](https://github.com/google-gemini/cookbook/blob/main/quickstarts/Inference_tiers.ipynb)); Vertex AI quota docs contain no free-tier info. Check limits in AI Studio directly. Treat free-tier RPM as the real constraint: the current `/query` path makes ~4-6 sequential LLM calls (dataset selection → SQL → debug → format), so one user question can burn several requests.

Also worth noting: Google now promotes an **Interactions API** as "the latest way to interact with Gemini models," with `generateContent` examples moved to an archive branch. `langchain-google-genai` 4.x already carries Interactions support (`GoogleInteractionsAPIError`, `GoogleInteractionsContextOverflowError`), so staying on LangChain insulates the app from that.

### (b) Latest stable versions (PyPI, 2026-12-17) — Python ≥3.11 is the floor

| Package | Latest | requires-python | Released |
|---|---|---|---|
| `langchain` | 1.7.0 | `>=3.11,<4.0` | 2026-12-15 |
| `langchain-core` | 1.9.5 | `>=3.11,<4.0` | 2026-12-14 |
| `langchain-google-genai` | 4.6.0 | `>=3.11,<4.0` | 2026-12-08 |
| `langchain-community` | 0.4.2 | `>=3.10,<4.0` | 2026-05-22 |
| `langchain-classic` | 1.1.0 | `>=3.11,<4.0` | 2026-11-23 |
| `langchain-chroma` | 1.2.0 | `>=3.11,<4.0` | 2026-11-23 |
| `chromadb` | 1.5.9 | `>=3.9` | **2026-05-05** |
| `fastapi` | 0.168.1 | `>=3.11` | 2026-12-14 |
| `pydantic` | 2.14.4 | `>=3.10` | 2026-11-19 |
| `pydantic-settings` | 2.16.4 | `>=3.11` | 2026-12-03 |
| `uvicorn` | 0.58.0 | `>=3.11` | 2026-12-16 |
| `google-genai` | 3.11.1 | `>=3.11` | 2026-12-16 |

Notable: `langchain-google-genai` 4.6.0 now depends on `google-genai>=3.7.0` + `langchain-core>=1.9.2` (the old `google-generativeai` SDK is gone). `langchain` 1.7.0 pulls in `langgraph>=1.3.2` — you don't need it. `langchain-community` 0.4.2 is 7 months stale and now depends on `langchain-classic`; don't install it. `chromadb` has had no release since May 2026.

**Yes, Python 3.12 is the safe deployment target.** Every package above requires ≥3.11 and 3.12/3.13 are fully in-band. 3.14 would probably work (`langchain-classic` lists a 3.14 classifier; `chromadb` ships `cp39-abi3` wheels that import on 3.14), but it is untested across the stack. Since the machine only has 3.14, build/run the backend in Docker from `python:3.12-slim`.

### (c) LangChain 1.x migration — the current imports don't just warn, they fail

`libs/langchain_v1/langchain/` in LangChain 1.x contains only `agents`, `chat_models`, `embeddings`, `mcp`, `messages`, `rate_limiters`, `tools`. There is **no `langchain.chains`, `langchain.prompts`, `langchain.schema`, `langchain.vectorstores`, `langchain.llms`, `langchain.utilities`, or `langchain.agents.agent_toolkits`**. Every one of those imports is a hard `ImportError` on 1.7.0.

| Current (broken) | Replacement |
|---|---|
| `from langchain.chains import LLMChain` | delete; use LCEL `prompt \| llm \| StrOutputParser()` (legacy lives on only as `langchain_classic.chains.llm.LLMChain`, deprecated) |
| `chain.run(a=1, b=2)` | `chain.invoke({"a": 1, "b": 2})` → returns `str` with `StrOutputParser` |
| `from langchain.prompts import PromptTemplate, ChatPromptTemplate` | `from langchain_core.prompts import PromptTemplate, ChatPromptTemplate` |
| `from langchain.schema import Document` | `from langchain_core.documents import Document` |
| `from langchain.vectorstores import Chroma` | `from langchain_chroma import Chroma`, or drop Chroma → `from langchain_core.vectorstores import InMemoryVectorStore` |
| `retriever.get_relevant_documents(q)` | `retriever.invoke(q)` — `get_relevant_documents`/`aget_relevant_documents` are **removed** from `langchain_core/retrievers.py` (only `invoke`/`ainvoke` remain) |
| `from langchain.embeddings import OpenAIEmbeddings`, `langchain.llms.OpenAI` | delete (dead code in `Model_train_RAG.py:10-11`) |
| `from langchain.utilities import SQLDatabase`, `create_sql_agent`, `SQLDatabaseToolkit` | `langchain_community.utilities` / `langchain_classic`, or delete (dead code) |
| `CacheBackedEmbeddings` | `langchain_classic.embeddings.cache` (moved out of `langchain`) |
| `LocalFileStore` | `langchain_classic.storage.file_system` |

**`InMemoryVectorStore` is the right call here — and it solves the re-embedding problem outright.** `langchain_core/vectorstores/in_memory.py` ships `dump(path)` and `load(path, embedding)` classmethods that serialize the store (vectors + documents) to JSON and reload it, so you never re-embed on boot. For ~100 examples (34 in `text_to_sql.py`, 32 in `dataset_selection.py`, 62 in the unused `Model_train_RAG.py`) this is a brute-force cosine scan over ~100 × 768 floats — microseconds. It also supports `max_marginal_relevance_search`, `similarity_search_with_score`, and `as_retriever`. Dropping Chroma removes `chromadb` (a stale, heavy, native-wheel dependency with sqlite/ONNX baggage) from the deployment entirely.

```python
# python_backend/agents/example_store.py  (new, shared by both agents)
from pathlib import Path
from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_google_genai import GoogleGenerativeAIEmbeddings

def load_or_build(cache_path: Path, docs: list[Document], api_key: str) -> InMemoryVectorStore:
    embeddings = GoogleGenerativeAIEmbeddings(
        model="models/gemini-embedding-001",
        api_key=api_key,                 # `google_api_key` still accepted as an alias
        output_dimensionality=768,       # smaller = cheaper to store/scan
    )
    if cache_path.exists():
        return InMemoryVectorStore.load(str(cache_path), embeddings)
    store = InMemoryVectorStore(embeddings)   # embed_documents defaults task_type=RETRIEVAL_DOCUMENT
    store.add_documents(docs)
    store.dump(str(cache_path))               # commit this JSON, or build it once at image-build time
    return store
```

Then in `/Users/ishaan_gupta@optum.com/WicketWise-LLM-Project/python_backend/agents/text_to_sql.py`:

```python
# lines 2039 + 2104-2110 — was Chroma.from_documents + as_retriever(k=3).get_relevant_documents
retriever = self.vector_store.as_retriever(search_kwargs={"k": self.rag_k})
similar_docs = retriever.invoke(user_query)
```

Two live bugs to fix while you're in there: `as_retriever(k=3)` (`text_to_sql.py:2103`, `dataset_selection.py:168`) does **not** set the fetch count — `k` must go inside `search_kwargs`, otherwise you get the default of 4; and `rag_k` is accepted at `text_to_sql.py:2018` and assigned at :2040 but never read, since :2103 hardcodes 3.

**Per-file recipe** (all under `/Users/ishaan_gupta@optum.com/WicketWise-LLM-Project/python_backend/agents/`):

- `result_formatting.py:21-22,53,75`, `sql_debugging.py:14-15,40,136`, `hypothetical_analysis.py:19-20,40,67`, `summary_planner.py:40-42,57` — identical shape: drop `LLMChain`, build `self.chain = prompt | self.llm | StrOutputParser()` in `__init__`, replace `.run(x=…)` with `.invoke({"x": …})`, change `model=` to `"gemini-3.5-flash"`, and read the key from settings instead of the inline `AIzaSyCG…` literal at `result_formatting.py:16`, `sql_debugging.py:11`, `summary_planner.py:21,23`, `hypothetical_analysis.py:14`.
- `text_to_sql.py:2015,2020,2026,2035-2039` — key ×2, model ID, embedding model, Chroma→`InMemoryVectorStore`. It *already* uses LCEL correctly at :2105 (`prompt | self.llm | StrOutputParser()`), so this file is the template for the others.
- `dataset_selection.py:58-62,110,115-116,122,128,168-169,188-192` — key ×2, embedding model ×2, chat model, Chroma ×2, `get_relevant_documents`, `LLMChain`+`.run()`. Note `chain.run(query=…, tables=…)` at :192 passes variables the prompt doesn't declare (they're already f-string-interpolated at :174-196), so the LCEL version is `chain.invoke({})` — or better, make them real template variables.
- `Model_train_RAG.py` (2156 lines) and the inline example blocks — this file is **not imported by anything** (`main.py` imports nine agents; this isn't one of them) and its first 20 lines alone import five removed modules plus OpenAI. Delete it rather than migrate it. Move the surviving example lists out of `.py` into a data file (`examples/text_to_sql.jsonl`) so the 2119-line `text_to_sql.py` collapses to ~120 lines of logic.

### (d) Genkit JS — your plugin was renamed, and your model string is dead

From [firebase/genkit](https://github.com/firebase/genkit) (npm registry is unreachable from this sandbox; versions read from release tags and workspace manifests):

- Latest stable: **`genkit@1.45.0`** (2026-12-08), **`genkit-cli@1.46.0`** (2026-11-30). `main` is on `2.0.0-dev.2` (unreleased), which requires **Node >=22.12** and **zod ^4.2.0** — a breaking jump from your `zod ^3.24.2`.
- **`@genkit-ai/googleai` no longer exists.** At tag `genkit@1.45.0` the plugin directory is `js/plugins/google-genai`, published as **`@genkit-ai/google-genai`** ("Genkit AI framework plugin for Google AI & Vertex APIs"). The `googleai` directory is gone from both the 1.45.0 tag and `main`. Your `package.json` pin of `^1.0.4` resolves to a legacy package.
- **`@genkit-ai/next` is alive**: 1.45.0, peer deps `next: ^15.0.0 || ^16.0.0`, `zod: ^3.24.1` — compatible with your Next 15.3.2 and zod 3.
- `src/ai/ai-instance.ts:12` pins `'googleai/gemini-1.5-flash'`, retired 2025. If the frontend keeps Genkit: bump to `genkit@^1.45.0` + `genkit-cli@^1.46.0`, swap `@genkit-ai/googleai` → `@genkit-ai/google-genai`, and set the model to `googleai/gemini-4-hydrogen` or `googleai/gemini-3.5-flash`.

Worth flagging: the four flows in `src/ai/flows/` and the FastAPI backend are two parallel LLM stacks answering the same questions. Picking one (the Python backend, given it owns the SQLite DB) and deleting the other — along with `firebase`, `@tanstack-query-firebase/react`, `patch-package` — removes the whole Genkit question.

### Recommended `python_backend/requirements.txt`

```
# Python 3.12 (build/deploy in docker: python:3.12-slim)
fastapi==0.168.1
uvicorn[standard]==0.58.0
pydantic==2.14.4
pydantic-settings==2.16.4          # replaces python-dotenv in main.py:15-19; typed GOOGLE_API_KEY
langchain-core==1.9.5              # prompts, Document, StrOutputParser, InMemoryVectorStore
langchain-google-genai==4.6.0      # pulls google-genai>=3.7.0 transitively
```

That is the whole backend. Deliberately **not** included: `langchain` (only needed for agents/LangGraph — nothing here uses them), `langchain-community`/`langchain-classic` (only reachable via legacy `LLMChain`, which you're deleting), and `langchain-chroma` + `chromadb` (replaced by `InMemoryVectorStore`). Dropping those four removes `langgraph`, `onnxruntime`, `sqlalchemy`, `aiohttp`, and a pile of native wheels.

If you decide to keep Chroma for a future larger corpus, add exactly:
```
langchain-chroma==1.2.0
chromadb==1.5.9
```
(`langchain-chroma` requires `chromadb>=1.5.5`; note `chromadb` 1.5.9 is the May 2026 release and has had no updates since.)

Also add a dev set — `pytest`, `ruff`, `mypy` — since there's currently no test, lint, or CI config anywhere in the repo; the 2000-line example lists and the four near-identical planner classes are exactly the kind of thing that silently rots without them.