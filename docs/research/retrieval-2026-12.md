# Retrieval analysis — what "RAG" means in WicketWise, and what it should mean

Planning artifact. Nothing here is implemented; no file under `python_backend/` or `src/` was
touched. Every number marked **[measured]** comes from a throwaway spike under
`/tmp/wicketwise-spike/` (offline, deterministic, no API key, no network). Token figures use
`chars / 4` because no Gemini tokenizer is available offline — treat them as ±15%, good enough to
size a prompt, not good enough to bill against.

Spike scripts (throwaway, not for the repo):

| Script | What it measures |
|---|---|
| `/tmp/wicketwise-spike/spike_prompt_budget.py` | Real rendered prompt sizes per pipeline stage, k-sweep |
| `/tmp/wicketwise-spike/build_universe.py` | The 812-player IPL universe from Cricsheet `*_info.csv` |
| `/tmp/wicketwise-spike/spike_name_resolver.py` | Lexical name resolver accuracy on 40 gold names |
| `/tmp/wicketwise-spike/spike_corpus_counts.py` | Document counts in the Cricsheet corpus |
| `/tmp/wicketwise-spike/spike_index_cost.py` | `InMemoryVectorStore` RSS / dump bytes / query latency vs N |
| `/tmp/wicketwise-spike/spike_numpy_index.py` | float32 matrix alternative, same N |

---

## 1. How retrieval works today, end to end

### 1.1 What is in the index

Two corpora, both JSON under `python_backend/data/`, loaded and validated by
`python_backend/examples.py`:

| Corpus | File | Examples | Documents indexed | Notes |
|---|---|---|---|---|
| Text-to-SQL | `data/text_to_sql_examples.json` | 58 | **55** | 3 verbatim-duplicate questions dropped by `to_documents()` |
| Table selection | `data/table_selection_examples.json` | 56 | **56** | `sql` is `null` throughout; teaches table choice only |

**[measured]** Text-to-SQL corpus: questions mean 90 chars / median 42 / max 359; SQL bodies mean
**1,695 chars**, median 1,579, max 3,044; 4.9 tables per example. Table-selection corpus: questions
mean 92 chars, 5.0 tables per example.

The single most important retrieval decision in the codebase is in
`python_backend/examples.py::to_documents`: `page_content` is **the question only** (mean 93 chars
≈ 23 tokens **[measured]**); `sql` and `tables` move to `Document.metadata` and are rendered into
the prompt *after* retrieval. Before the refactor the embedded text was `f"Q: {q}\nSQL: {sql}"`, so
~97% of every embedded string was near-identical CTE boilerplate and cosine similarity ranked by SQL
shape rather than by what was asked (audit finding `llm-6`). This is correct and should be kept.

### 1.2 The index itself

`python_backend/index_store.py` wraps `langchain_core.vectorstores.InMemoryVectorStore`:

- **Brute-force cosine** over 111 documents total. No ANN, no filter, no reranking, no lexical leg.
- **Built at most once per process**, memoised in `_cache` keyed by `(name, fingerprint)` where the
  fingerprint is `sha256(embedding class name ‖ model id ‖ dimensions ‖ every doc id/text/metadata)`.
  Changing the corpus, the model, the dimension count or swapping in a test fake invalidates the dump
  rather than silently serving stale vectors. This is a genuinely good design and should be extended,
  not replaced.
- **Dumped to disk** at `settings.index_cache_dir` (default `/tmp/wicketwise-index`). On Render that
  is tmpfs, i.e. the dump is charged against the 512 MB — and charged twice while loading (JSON text
  plus parsed Python floats).
- A read or write failure of the dump is logged and skipped. Correct: the index is rebuildable.
- `python -m python_backend.index_store` pre-warms both dumps at image-build time.

Embeddings: `models/gemini-embedding-001`, `output_dimensionality=768` (`config.py`). The client
batches at **100 texts per request** with `task_type` defaulting to `RETRIEVAL_DOCUMENT` for
documents and `RETRIEVAL_QUERY` for queries (verified in the installed `langchain_google_genai`
source — the asymmetric task types matter for recall and are already right). So a cold build of 111
documents is **2 HTTP requests**, not 111.

### 1.3 Retrieval at query time

Both consumers are identical in shape:

- `agents/dataset_selection.py` — `vector_store.as_retriever(search_type="similarity", search_kwargs={"k": k})`, `k = settings.rag_k = 4`.
- `agents/text_to_sql.py` — same, over the text-to-SQL index.

Each `retriever.invoke(query)` costs **one `embed_query` call** (one HTTP round trip) plus a cosine
scan. `_render_examples` in `text_to_sql.py` collapses retrieved examples that share a SQL body, so
`k` slots carry `k` distinct answers. `dataset_selection.py` renders `Question: … / Tables: […]`.

Critically, **the user's question is the only retrieval key**. There is no entity extraction before
retrieval (the `/summary` path extracts an entity, but *after* retrieval and into its own prompt
slot), no metadata filter, no query expansion, no lexical fallback, and no document type other than
few-shot pairs. Schema context is *not* retrieved — `schema_context.py` introspects SQLite with
`PRAGMA table_info` / `pragma_foreign_key_list` for the tables the selection agent chose and renders
them deterministically.

### 1.4 Token budget per call **[measured]**

Rendered with the real templates, the real corpora, a real 5-table schema
(`Ball_by_Ball, Player, Match, Player_Match, Batsman_Scored`) and k=4:

| Stage | Prompt chars | ≈ tokens | Of which |
|---|---:|---:|---|
| `table_selection` | 1,758 | **440** | few-shot block 124 tok |
| `sql_generation` | 17,344 | **4,336** | few-shot block **3,088 tok (71%)**, schema 875 tok |
| `sql_repair` | 4,221 | **1,055** | schema 875 tok |
| `result_formatting` (500 rows) | 43,114 | **10,778** | rows ≈ 10,600 tok |

Schema rendering: 5 typical tables = 875 tok; **all 22 real tables = 2,021 tok** — i.e. the whole
legacy schema fits in a prompt, which is why table selection buys less than it costs (see §6).

k-sweep on `sql_generation` **[measured]**: k=2 → 2,792 tok; k=4 → 4,336; k=6 → 5,880; k=8 → 6,618.
Roughly **+770 tok per extra example**. Stuffing the entire 55-document corpus would be
**23,473 tok** — so retrieval currently saves ~19k input tokens per SQL call. That saving is real but
it is a *cost* argument, not an *accuracy* argument; at k=4 the model sees 7% of the corpus.

### 1.5 LLM calls per question

| Endpoint | Chat calls | Embed calls | Breakdown |
|---|---:|---:|---|
| `/query` | **3–5** | 2 | table selection → SQL gen → (0–2 repair) → formatting |
| `/summary` | **4–6** | 2 | + entity extraction (`summary_planner.py`) |
| `/what-if` | **4–6** | 2 | + hypothetical analysis |
| `/h2h` | **5–9** | **4** | pipeline runs *twice* (both directions) + one formatting |

Sequential, blocking, one shared free-tier key. `sql_repair_attempts=2` and `repair_chat_model()`
sets `max_retries=0` so transport and semantic retries cannot multiply. On a free tier with
unverified RPM (`research-llm.md`: the rate-limit page returns 403 to fetchers), **call count is the
binding constraint on this product**, not token price. Every retrieval design below is judged on
whether it adds LLM calls.

### 1.6 Two couplings the Cricsheet migration will break

1. `text_to_sql.py`'s prompt hard-codes `"The data covers IPL seasons 2008 to 2016 only."` and
   `result_formatting.py` instructs the model to say the same when there are no rows. Both become
   wrong the moment the DB holds 2008–2026.
2. Every one of the 55 SQL bodies is written against the legacy Kaggle schema (`Ball_by_Ball bbb …
   bbb.Striker`, `Batsman_Scored`, `Wicket_Taken`, `Rolee`). A Cricsheet schema invalidates the
   **entire** few-shot corpus — it is the single largest piece of migration work hiding in this
   project, and it is retrieval work, not ETL work.

---

## 2. Inventory of candidate retrieval documents

Counts measured from the Cricsheet IPL extract **[measured]**: 295,732 deliveries, 1,243 matches,
**812 distinct players**, 19 season labels (`2007/08`, `2009`, `2009/10`, `2011`…`2026` — the
slash-form labels need normalisation), 60 distinct venue strings, 19 distinct team strings, **3,343
player-season pairs** (batted or bowled).

Alias pressure, measured rather than assumed: **15 stadium names appear both with and without a city
suffix** (`Arun Jaitley Stadium` vs `Arun Jaitley Stadium, Delhi`; `M Chinnaswamy Stadium`;
`Sawai Mansingh Stadium`; `Dr DY Patil Sports Academy`; `Maharashtra Cricket Association Stadium`),
so 60 strings are ≈ 45 physical venues. The 19 team strings are ≈ 11 franchises (Delhi Daredevils →
Delhi Capitals, Kings XI Punjab → Punjab Kings, Royal Challengers Bangalore → Bengaluru, Rising Pune
Supergiant(s), plus the defunct Deccan Chargers, Kochi Tuskers Kerala, Pune Warriors, Gujarat Lions).

| # | Document type | Count | ≈ tok/doc | ≈ total tok | What it buys | What it costs / risks |
|---|---|---:|---:|---:|---|---|
| D1 | **NL→SQL few-shot pairs** | 55 today → **150–250** target | 450 (question 23 embedded + SQL ~425 rendered) | 25k–110k | The only thing that teaches composite-key joins, phase windows, per-over aggregation and this schema's idioms. Highest accuracy leverage per token. | 3,088 of the 4,336-tok SQL prompt at k=4. Must be rewritten wholesale for the Cricsheet schema. Wrong example ⇒ wrong join, silently. |
| D2 | **Table / column docs** | 8–14 tables, ~90 columns (Cricsheet target) | 80–150 | 1.0k–2.0k | Column semantics `PRAGMA` cannot express: `runs_off_bat` excludes extras, `ball` is `over.delivery` and *not* a legal-ball counter, `wides`/`noballs` are not balls faced, `actual_delivery` vs `ball`. | Tiny. Stuff it; retrieving it is pure overhead. |
| D3 | **Metric / glossary definitions** | 25–40 | 40–120 | 1.0k–5.0k | Pins the *denominator*. Strike rate = runs ÷ **balls faced excluding wides** ×100; economy = runs conceded **including wides and no-balls** ÷ overs; death = overs 16–20, powerplay 1–6, middle 7–15; average needs not-outs; impact player (2023+); super over; DLS. These are where text-to-SQL is confidently wrong. | Tiny. The single cheapest accuracy win available. |
| D4a | **Entity cards — players** | **812** | 40–80 | 33k–65k | Maps "Virat Kohli" → `V Kohli`, "Rohit Sharma" → `RG Sharma`; carries seasons played, teams, role. | The only inventory item that cannot be stuffed. 812 vectors ≈ 23 MB RSS in `InMemoryVectorStore` **[measured]** — and §5 shows a lexical resolver beats vectors here anyway. |
| D4b | **Entity cards — teams / franchise aliases** | 19 strings → **11 franchises** | 50–80 | 0.6k–0.9k | Resolves the rename pairs above; "RCB in 2012" must match `Royal Challengers Bangalore`. | Trivial. Stuff it, or better: a lookup table in SQL. |
| D4c | **Entity cards — venues** | 60 strings → **~45 venues** | 40–70 | 2.0k–3.2k | Collapses the 15 duplicate stadium strings; maps "Chinnaswamy"/"Bengaluru"/"Bangalore" to one venue id. | Small. Belongs in a SQL dimension table, not a vector store. |
| D5 | **Data-coverage notes** | 5–15 | 80–200 | 0.5k–2.0k | The honesty layer: Cricsheet has **no bowler type or batting handedness** (risk K1 in `docs/product-analysis.md`); season labels are inconsistent; impact player only 2023+; coverage ends 2026-05-31; some early matches lack `actual_delivery`. Stops "I don't know" being answered as "0". | Trivial. Always stuff. Also fixes §1.6(1). |
| D6a | **Narrative summaries — per match** | **1,243** | 120–200 | 150k–250k | Reads well for "tell me about the 2019 final". | Derived from facts SQL already computes ⇒ a second source of truth that can disagree with the SQL answer. 1,243 vectors ≈ 35 MB RSS, and generating them costs 1,243 LLM calls on a free tier. |
| D6b | **Narrative summaries — per player-season** | **3,343** | 80–150 | 270k–500k | Same. | Worse: 3,343 vectors ≈ 94 MB RSS **[measured basis]** and 3,343 generation calls. Rebuild needed every time the season refreshes. |
| D7 | **Ball-by-ball deliveries as documents** | **295,732** | ~30 | ~9M | Nothing a `GROUP BY` does not do better. | 295,732 × 768 × 4 B = **908 MB of float32 vectors** — nearly 2× the whole Render instance, before the model, the server or SQLite. See §6.3. |

Priority by (accuracy gained) ÷ (tokens + calls + MB): **D3 > D5 > D2 > D1 > D4b/c > D4a > D6 > D7.**
D3/D5/D2/D4b/D4c together are **5k–13k tokens** — small enough to make the "retrieve vs stuff"
question mostly moot for them.

---

## 3. Chunking strategy per document type

The governing rule for this domain: **a chunk is the unit you want injected whole.** Every candidate
document above is already an atomic record, so recursive character splitting — the default RAG
reflex — is the wrong tool and actively harmful here.

| Type | Chunking | Why |
|---|---|---|
| D1 NL→SQL pairs | **1 pair = 1 chunk, never split.** Embed the question only (≈23 tok); keep SQL (up to 3,044 chars) in metadata. | Half a CTE is worse than no example: it teaches a syntax error. Current code already does this. |
| D2 table docs | **1 table = 1 chunk**, including the full column list and key lines. Never split a table across chunks. | A truncated column list is the direct cause of hallucinated column names. 150 tok max — no reason to split. |
| D3 glossary | **1 metric = 1 chunk**, each carrying its own formula *and* its SQL fragment (`SUM(runs_off_bat + extras) / (COUNT(*) FILTER (WHERE wides = 0 AND noballs = 0) / 6.0)`). | Retrieving "economy" without its denominator is retrieving nothing. Co-locating the SQL fragment makes the glossary double as few-shot material. |
| D4 entity cards | **1 entity = 1 chunk.** Embedded text = canonical name + every alias + the surname/initial variants; ids and stats in metadata. | Aliases in the embedded text are the only way dense search finds "Suryakumar" from "SKY". But see §5 — prefer lexical. |
| D5 coverage notes | **1 claim = 1 chunk.** | They are injected unconditionally; chunking is bookkeeping, not retrieval. |
| D6 narratives (if ever built) | **1 match-innings = 1 chunk** (~1,243 × 2), with `match_id`, `season`, `teams`, `venue` in metadata for filtering. Never split mid-over. | An innings is the smallest self-contained narrative. Overlap is pointless when the boundary is semantic. |

No overlap anywhere. Overlap exists to rescue prose split mid-argument; none of these documents has a
mid-argument. The embedding model's 2,048-token input limit is never approached — the largest
embedded string in the whole plan is an entity card at ~80 tokens.

**Multi-vector option worth noting for D1:** index each pair under 2–4 paraphrases of its question
("most runs in death overs" / "highest run-scorer between overs 16 and 20" / "best finisher by
runs"). Cost is linear in vectors (250 pairs × 3 = 750 vectors ≈ 21 MB RSS) and it directly attacks
the failure mode that dense retrieval exists to fix — user phrasing that shares no token with the
indexed question. Paraphrases can be written by hand or generated once offline; either way they are
*not* generated at request time.

---

## 4. Embedding model, cost, latency, memory

### 4.1 Model choice

Keep `models/gemini-embedding-001` at `output_dimensionality=768`. Reasons: it is already configured
and keyed into the cache fingerprint; the key is already needed for chat; `task_type` asymmetry is
handled; and the alternative recommended by the embedding-strategies skill (`voyage-3-large`) means a
second vendor, a second key, a second failure mode and a second bill for a 250-document corpus. 768
over 3072 costs some recall on a hard corpus; on 23-token cricket questions the loss is almost
certainly below the noise floor of a 60-question eval set. **Do not mix dimensionalities or models
across indexes** — different vector spaces, and the fingerprint would hide it from nobody but you.

Local models (`all-MiniLM-L6-v2`, 384 dims, ~90 MB of weights + torch) are **not** an option on a
512 MB / 0.1 CPU instance: the torch wheel alone exceeds the memory budget.

### 4.2 Index cost vs N **[measured]** — the number that decides the architecture

`InMemoryVectorStore` at 768 dims, `DeterministicFakeEmbedding`, this machine:

| N docs | Peak-RSS delta | JSON dump | `similarity_search(k=4)` |
|---:|---:|---:|---:|
| 111 (today) | **5.6 MB** | **2.3 MB** | 1.4 ms |
| 1,000 | 27.8 MB | 20.7 MB | 11.1 ms |
| 5,000 | 125.8 MB | 103.6 MB | 56.1 ms |
| 20,000 | **471.0 MB** | 414.3 MB | 224.7 ms |

That is ≈ **28 KB of RSS and 21 KB of dump per document**, because `InMemoryVectorStore` stores
vectors as Python `float` lists (8 bytes of payload plus object overhead per dimension) and dumps
them as JSON decimal text. Query cost is linear and pure-Python: **~11 ms per 1,000 documents**, on a
0.1-CPU instance realistically 3–10× worse.

The float32 alternative, same N **[measured]**:

| N docs | float32 matrix (theory = N×768×4) | `.npy` bytes | top-4 cosine via `argpartition` |
|---:|---:|---:|---:|
| 1,000 | 3.1 MB | 3.1 MB | **0.03 ms** |
| 5,000 | 15.4 MB | 15.4 MB | 0.08 ms |
| 20,000 | 61.4 MB | 61.4 MB | 0.41 ms |

**7× smaller and 140–550× faster**, with numpy already installed. The decision rule: stay on
`InMemoryVectorStore` while total vectors ≤ ~1,500 (≈42 MB RSS + 31 MB dump — acceptable); past
~2,000 vectors, swap the storage for a single `float32` `.npy` matrix plus a parallel list of
documents. Both still brute-force; neither needs an ANN library. ANN (hnswlib, faiss) is unjustified
below ~100k vectors and would not fit the memory budget anyway.

### 4.3 Render 512 MB budget

Fixed costs before any index: Python 3.12 + FastAPI + uvicorn + LangChain core + `langchain-google-genai`
+ `google-genai` is on the order of 150–250 MB RSS; SQLite page cache over a Cricsheet DB adds tens of
MB. `settings.index_cache_dir` defaults to `/tmp` which is **tmpfs on Render — the dump occupies RAM,
and during `load()` both the JSON text and the parsed floats are resident at once**, so a 100 MB dump
briefly needs ~250 MB. Practical ceiling: **keep all dumps together under ~40 MB.** With 250 NL→SQL
pairs (≈7 MB RSS / 5 MB dump) there is ample room; with D4a+D6a+D6b (5,398 docs ≈ 150 MB RSS /
112 MB dump) there is not.

### 4.4 Build time, API cost, caching

Cold build of the current 111 documents = **2 batched HTTP requests** (batch size 100), i.e. ~1–2 s
wall, not 111 round trips. A 250-pair + 40-glossary corpus = 3 requests. Even 1,100 documents is 11
requests. Embedding **build** cost is therefore negligible; the cost that matters is the
**per-request `embed_query` round trip** — currently 2 per `/query`, 4 per `/h2h`.

Caching recommendations, all cheap:
- **Keep the fingerprint cache key** as-is. It is the reason a model or corpus change cannot serve
  stale vectors.
- **Split the cache by document type** (`text_to_sql`, `table_selection`, `glossary`, `entities`) so
  adding one glossary entry does not invalidate and re-embed the NL→SQL dump.
- **Pre-warm in the image build** (`python -m python_backend.index_store`) — mandatory, not optional,
  once Render's 15-minute sleep is in play: a cold start that also has to embed is a user-visible
  multi-second stall on top of the container wake.
- **Cache `embed_query` results** in a bounded LRU (say 512 entries) keyed on the normalised question.
  Repeat and near-repeat questions are the common case in a demo product, and this removes a whole
  HTTP round trip from the hot path at a cost of 512 × 768 floats ≈ 1.5 MB as float32 (≈6 MB if kept
  as Python lists).

---

## 5. SPIKE — can a purely lexical resolver map full names to Cricsheet names?

**Why this matters:** entity cards (D4a) are the only inventory item that cannot be stuffed into a
prompt, so they are the usual justification for "we need a vector store". If a deterministic resolver
does the job, 812 vectors (≈23 MB RSS, plus an `embed_query` round trip per question) disappear from
the design.

**Setup.** Universe = the **812 distinct players** appearing in `info,player,<team>,<name>` lines
across all **1,243** `*_info.csv` files in the Cricsheet extract. Every one of the 812 resolves to
exactly one registry identifier, and **no name maps to more than one identifier** **[measured]** —
Cricsheet's own disambiguation (`Arshad Khan (2)`) is already applied, which is a meaningful data
quality finding in itself. Resolver is stdlib-only (`difflib` as the last tier, no rapidfuzz): accent
folding, particle-aware surname parsing (`de`, `du`, `van`, `der`, `bin`, `al`…), initials-block
parsing, then tiered matching. Gold set = 40 hand-labelled full names spanning 2008–2026, chosen to
include the known-hard shapes.

**Universe ambiguity pressure [measured]:** 812 players over 632 surnames; **77 surnames are shared
by more than one player**; **110 (surname, first-initial) pairs collide**. Top surnames: Singh (36),
Sharma (21), Khan (11), Yadav (10), Kumar (9), Patel (7).

### Results [measured]

| Variant | top-1 | gold in candidate set |
|---|---:|---:|
| Exact + initials-equal only | 38/40 = **95%** | 38/40 = 95% |
| + any-initial tier + difflib (variant A) | 39/40 = **98%** | 39/40 = 98% |
| **Variant B** — initials *prefix* tiers + appearance-count prior | **40/40 = 100%** | 40/40 = 100% |
| Variant B without the popularity prior | 39/40 = 98% | 40/40 = **100%** |

The one insight that moved accuracy from 95% to 100%: a user types *first given name + surname*, so
the query yields one initial while Cricsheet carries all of them. Matching must treat the query
initials as a **prefix** of the candidate's (`R` ⊂ `RG Sharma`), not as equal to them — variant A's
equality test actively *excluded* the right answer for Rohit Sharma while admitting two wrong ones.

**Ambiguous cases (correct answer present but not alone) [measured]:**

| Query | Candidates returned | Resolved by |
|---|---|---|
| Rohit Sharma | `RG Sharma`, `R Sharma`, `Raghu Sharma` | appearance count (RG Sharma dominates) |
| Suryakumar Yadav | `SA Yadav`, `AS Yadav` | appearance count; the out-of-order-initial tier pulled in AS Yadav |
| Hardik Pandya | `HH Pandya`, `KH Pandya` | appearance count; `H` appears inside `KH` |
| Dwayne Bravo | `DJ Bravo`, `DM Bravo` | appearance count (Darren Bravo played 1 season) |

**Trade-off made visible:** the loose "query initial appears anywhere in the candidate's initials"
tier is what rescues `Lasith Malinga → SL Malinga` (Separamadu **L**asith) — and it is also what
*creates* three of the four ambiguities above. It buys 1 and costs 3; keep it, but only as a lower
tier whose results rank below prefix matches.

**Shapes the resolver handled with no alias table at all:** full-name Cricsheet forms
(`Shubman Gill`, `Rashid Khan`, `Ishan Kishan`, `Washington Sundar`, `Mohammed Shami`), particles
(`AB de Villiers`, `F du Plessis`), hyphens (`Jake Fraser-McGurk → J Fraser-McGurk`), single-initial
cases (`Bhuvneshwar Kumar → B Kumar`, `Ravichandran Ashwin → R Ashwin`), three-initial cases
(`Yashasvi Jaiswal → YBK Jaiswal`), and a **spelling variant** (`Nitish Kumar Reddy` →
`Nithish Kumar Reddy`, matched because initials+surname agree). No curated alias list was used in any
measured variant — a hand-written list for the ~20 most-asked players would be belt-and-braces, not
the mechanism.

**Honest limits of this spike.** 40 names is a small sample and they are *famous* names, which is
exactly the population a popularity prior helps most. It says nothing about nicknames ("SKY", "Hitman",
"Thala", "Mr 360"), about team-relative phrasing ("the RCB captain"), or about the long tail of
one-season players where the appearance-count prior has no signal. Expect the production number to be
lower on an adversarial set — the claim this spike supports is narrower and sufficient: **for the
names users actually type, lexical + a frequency prior is at or above the accuracy a 768-dim dense
index would give, at zero embedding calls and sub-millisecond latency.** And it fails *legibly*: a
candidate set of 2–3 is a disambiguation question to the user, whereas a cosine score of 0.83 is not.

---

## 6. Recommendation sketch

### 6.1 Target retrieval architecture

```
question
  │
  ├─ (A) lexical entity resolution   players/teams/venues  → SQLite dim tables + §5 resolver, 0 LLM calls
  ├─ (B) always-stuffed context      D2 table docs + D3 glossary + D5 coverage  ≈ 3–6k tok, 0 retrieval
  └─ (C) hybrid retrieval over D1    dense (gemini-embedding-001, 768) ⊕ BM25/trigram over questions
                                      → RRF fusion → metadata filter by intent/table tags → k=4
                                      → rendered into the SQL-generation prompt
```

**(A) Entity resolution — deterministic, no vectors.** §5. Build `player`, `team`, `venue` dimension
tables with canonical ids, every alias and the appearance count, resolve in-process, and pass the
resolved canonical name into the existing `entity_hint` slot of `SQL_GENERATION_PROMPT`. This also
fixes a real correctness bug class: today a misspelled player name reaches the SQL generator unchanged
and produces a syntactically valid query that returns zero rows, which the formatter reports as "the
database holds no matching data".

**(B) Always-stuff the small corpora.** D2 + D3 + D5 ≈ 3–6k tokens. At k=4 the SQL prompt is already
4,336 tok, so this roughly doubles it — and every one of those tokens is schema truth, metric
denominators and coverage caveats, which is a strictly better use of context than a 5th and 6th
few-shot example at ~770 tok each. Retrieval over 40 glossary entries would cost an `embed_query`
round trip to save ~3k tokens; on a free tier bounded by *calls*, that is the wrong trade.

**(C) Hybrid over the NL→SQL pairs — this is where vectors earn their place.** Dense-only is weak
here for a measurable reason: the question corpus has a tiny, highly-overlapping vocabulary ("most
runs", "best economy", "which bowler"), while the *discriminating* tokens are exact and rare —
`death overs`, `powerplay`, `super over`, `2016`, `at Chinnaswamy`, `vs`. Embeddings blur exactly the
tokens that decide which worked example is right. Per the hybrid-search skill: run BM25 (or a
stdlib char-trigram scorer — 250 documents does not need a dependency) alongside dense, fuse with
**RRF** (no weights to tune), fuse at document-id level. Add a metadata pre-filter on the tables the
selection agent chose, so a bowling question cannot retrieve a batting-only example.

**Not recommended:** cross-encoder reranking (no model fits 512 MB), LLM-based reranking (doubles the
call count — the binding constraint), HyDE and multi-query (one extra LLM call *per retrieval*, i.e.
+2 to +4 calls per question), and a managed vector DB (Pinecone/Qdrant/Chroma for 250 documents is
pure operational overhead; `plan.json` already removed Chroma for good reasons).

### 6.2 Where vectors are and are not justified

| Use | Vectors? | Why |
|---|---|---|
| NL→SQL pair lookup (D1) | **Yes**, as one leg of hybrid | The only place where user phrasing genuinely diverges from every indexed token; 250 vectors ≈ 7 MB |
| Glossary / table docs / coverage (D2, D3, D5) | **No** | 3–6k tok total: stuffing is cheaper than one `embed_query` call |
| Player / team / venue resolution (D4) | **No** | §5: 100% top-1 lexically, 0 calls, <1 ms, legible failures; 812 vectors would cost 23 MB and still miss the fame prior |
| Match / player-season narratives (D6) | **No** (for now) | Derived data that can contradict SQL; 4,586 vectors ≈ 129 MB RSS and ~4,600 generation calls on a free tier |
| Ball-by-ball deliveries (D7) | **No** | §6.3 |

### 6.3 Why ball-by-ball facts belong in SQL, not a vector store

1. **Arithmetic, not recall.** "Economy in the death overs since 2020" is `SUM`/`COUNT` over every
   matching delivery. Retrieval returns the top-k *most similar* rows; a correct answer needs
   *all* matching rows. There is no k for which top-k nearest-neighbour equals `GROUP BY`. An
   approximately-retrieved average is not an approximately-correct answer — it is a wrong number
   stated confidently, which is precisely the failure mode the K4 accuracy gate exists to catch.
2. **Memory, measured.** 295,732 deliveries × 768 dims × 4 bytes = **908 MB** of float32 vectors,
   ~1.8× the entire Render instance — and in `InMemoryVectorStore`'s Python-float representation it
   would be ~8 GB with a ~6 GB JSON dump **[measured basis: 28 KB RSS/doc]**. The same facts live in
   a SQLite file of a few tens of MB that is `mmap`ed, not resident.
3. **Latency, measured.** `InMemoryVectorStore`'s brute-force cosine runs at ~11 µs/document
   (225 ms at n=20,000 **[measured]**) → **~3.3 s per query** over 295,732 documents on this laptop,
   and 0.1 CPU makes it far worse. Even the float32 path (0.41 ms at 20k → ~6 ms at 296k) loses to an
   indexed SQL aggregate, and ANN would add a dependency that does not fit the memory budget.
4. **Exactness is the product.** The answer to "how many sixes did Kohli hit in 2016" has one correct
   value. SQL gives it, cites it, and can be re-derived and diffed in an eval. A vector store gives a
   ranked list of plausible neighbours.
5. **Freshness.** A refreshed Cricsheet drop changes rows; SQL re-ingests them. A vector index must be
   re-embedded — cost, lag, and a window where the two disagree. The distributed-search skill's own
   rule applies: a search index is a *derived, eventually-consistent copy*, never the system of record.

**The counter-argument, taken seriously:** vectors would help with genuinely fuzzy, non-aggregate
questions — "find matches like the 2019 final", "which innings felt like a collapse". Those need
narrative documents (D6), not deliveries (D7), and they are a *second* product capability, not a
better implementation of the first. Judgement: ship exact SQL answers over 2008–2026 first; revisit
D6 only after the K4 accuracy gate is passing and only if real user questions demand similarity rather
than arithmetic. If it is revisited, D6a (1,243 match-innings chunks, ~35 MB) is the version that
fits; D6b (3,343 player-seasons) is not worth its memory.

### 6.4 What to measure before and after

The eval baseline is currently unreproducible (`docs/product-analysis.md`). Before changing retrieval:
freeze a **60–80 question eval set** with hand-written gold SQL *and* gold result rows, and score
**result-row exact match**, not SQL string similarity (many correct statements; one correct answer).
Then the retrieval questions become answerable rather than arguable: retrieval recall@k on D1 (is the
right worked example in the k the model saw?), end-to-end accuracy at k ∈ {2,4,6}, accuracy with and
without the glossary stuffed, and accuracy with hybrid vs dense-only. With `temperature=0` already
pinned in `llm.py`, these numbers are reproducible — which is the whole reason the refactor pinned it.
