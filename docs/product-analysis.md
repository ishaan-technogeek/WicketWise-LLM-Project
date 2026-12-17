# WicketWise — Product & Business Analysis

**Head of Product decision document · 17 Dec 2026**
Synthesises the market, strategy and red-team inputs. Figures marked *(est.)* are estimates, not sourced facts.

---

## 1. Verdict

**A strong portfolio and learning project; at best a niche tool. Not a viable business as built — and the pivot the team proposes is not yet backed by a single customer interview or a single headcount.**

Three facts close the business as scoped: the core feature shipped free five years ago from the incumbent (AskCricinfo, Sep 2021, now JioStar-owned); general assistants with ~1bn users each absorb casual stat lookup; and the one segment with proven willingness to pay — Indian real-money fantasy — was legislated out between Aug 2025 and May 2026.

| Dimension | Score | Reason |
|---|---|---|
| Problem severity | **4/10** | Real but mild. Only publish-on-deadline users have a quantifiable cost of being wrong; everyone else is served free. |
| Market size | **3/10** | Bottom-up TAM ~$35-66M/yr *(est.)*; over half sits behind data rights sold through 2027. |
| Differentiation | **3/10** (5 if provenance validates) | Four features are a strict subset of a free incumbent's, on 46% of one league's history. |
| Defensibility | **2/10** | Free data, rented model, default shadcn UI. The one candidate moat — a verified Q/A corpus — does not exist. |
| Monetization | **3/10** | No accounts, metering or billing exist. Our own two estimates of this segment differ 10x in size and 2x in price, with zero interviews behind either. |
| Feasibility | **5/10** | Architecture is sound and ships end-to-end; accuracy is 43% from an **unreproducible** baseline, and the "2-week" data fix is a 6-10 week semantic-layer build. |

**As a portfolio artifact: 8/10.** A planner → dataset-selection → text-to-SQL → debug → formatter chain on a real DB behind FastAPI/Next.js, with a self-published unflattering accuracy number, shows better engineering judgement than most student projects.

**Next action: four days of kill tests, before any code** — not the AskCricinfo bake-off both upstream docs put first. That test is blocked (Cricinfo 403s all automated access, verified today) and probes a competitor rather than our value proposition.

---

## 2. What the product is today, honestly

| Claim | Verified reality |
|---|---|
| "Historical IPL data" | 577 matches, **2008-04-18 → 2016-05-29**, 469 players, 136,590 balls (`wicketwise.db`, queried directly) |
| Coverage | **~46% of IPL history, 0% of the last 10 seasons**; Cricsheet has 1,243 IPL matches |
| Teams known | 13, all pre-2017 (*Kings XI Punjab*, *Delhi Daredevils*, *Gujarat Lions*). Gujarat Titans and Lucknow Super Giants are absent entirely |
| Accuracy | 22/51 fully correct (43%), 17 wrong (33%); Query Answering **9/26 = 35%** |
| The eval behind it | `agents/test_cases.json` holds **10 cases**, not 51, references tables that do not exist, asks about 2022-23 seasons the DB lacks, and no `.py` reads it. **The 43% is not reproducible** — every "43% → X%" claim is a delta from an unmeasurable baseline |
| "What-If Analysis" | One `PromptTemplate` over raw rows — no model, no baseline, no uncertainty. Prose, not projection |
| Auth / accounts | `src/app/page.tsx` "login" is a toast plus `router.push('/dashboard')`. **No monetisation surface exists** |
| Operability | Hardcoded keys ("AIzaSyCG…"/"AIzaSyAm…") in ~6 files; no `.gitignore`, `requirements.txt`, tests or CI; `ignoreBuildErrors` on; a frontend service pointed at a non-existent `:5000/answer` |

The four endpoints are the right four jobs. The inventory and the trust layer are not there.

---

## 3. Market & segments

TAM is spend on **cricket statistics and insight tooling** — not media rights, streaming or betting handle. Vendor sports-analytics forecasts for 2030 span $2.6bn-$15.5bn, a 6x spread, so the bottom-up number governs.

| | Value | Basis |
|---|---|---|
| **TAM** | **$35-66M/yr** *(est.)*, carry $55M | Bottom-up from sourced anchors (1bn fans, ~200 pro franchises, 50M CricHeroes users, APIs from $5.99/mo, JioHotstar ₹79-499/mo) |
| **SAM (as built)** | **~$0** | Nine seasons, one league, 33% wrong, no accounts |
| **SAM (post data + accuracy fix)** | **$18-25M/yr** *(est.)* | Minus rights-gated live demand (−55%), non-English (−15%), video/tracking use cases |
| **SOM (3 yr)** | **$150k-600k ARR** *(est.)*; Year 1 $0-50k | 1-3% of SAM for 1-2 people with no funding, brand or distribution |

Two structural facts the TAM hides: **over half of it requires official real-time licensed data** (Stats Perform is ICC Official Data Partner to 2027; Sportradar holds ICC data/streaming rights) — closed, not weak; and **the consumer slice is ~$10M/yr globally**, because cricket fandom monetises through streaming and free ad-supported scores, not paid stats tools.

Unwinnable segments are capped rather than averaged — a segment you cannot take 60% of is worth zero regardless of its cheque size:

| Segment | Verdict |
|---|---|
| Content creators / small-media stat desks | **Beachhead — provisionally** |
| Product teams at cricket apps (API) | Expansion; the only path with scale economics |
| Mid-tier journalists | Phase 2 — same job, institutional budget, free StatsGuru already |
| Grassroots clubs / academies | Phase 3, gated on a CricHeroes partnership |
| Casual fans (B2C app) | **Kill** — AskCricinfo and the assistants are free |
| Pro teams, broadcasters, betting operators | **Kill** — capability and rights walls, not product gaps |
| Real-money fantasy players and platforms | **Kill — market legislated away** |

**Beachhead: content creators and small-media stat desks** — the only segment with a quantifiable cost of being wrong, the one where historical-only data is least disqualifying, unserved by incumbents at the *workflow* level, and whose output is distribution. **Provisional, because nobody counted it.** Our two analyses sized the same segment at ~4,500 accounts and "low hundreds", priced it at $19/mo and ₹2,999/mo, and put its ceiling at $1-3M ARR and ₹1-3 crore. Those disagreements matter more than the agreements.

---

## 4. Competition & where WicketWise could win

| Competitor | Threat | Why |
|---|---|---|
| **AskCricinfo** (JioStar) | Existential | Natural-language cricket stats, free, since Sep 2021, on the canonical StatsGuru database, owned by the IPL rights-holder with 530M-MAU distribution |
| **ChatGPT / Gemini / Perplexity** | Existential | ~1bn users each; "ask in English" is no longer a product |
| **CricViz, Stats Perform, Sportradar** | High | Own every broadcaster/board relationship and the official live layer; enterprise-only by design |
| **Cricbuzz, Dream11 (free-to-play)** | Rising | Mass distribution, now competing purely on engagement features |
| **CricHeroes** | Partner, not rival | 50M+ cricketers, 20M+ matches — data no incumbent has and no rights-holder controls |

Real openings, ranked: **verifiable answers** (return the SQL, row count and source-match links — the agent chain already produces this and throws it away); **stat-to-story output** (cards, charts, captions, which data companies have no incentive to build); **self-serve pricing between $0 and "contact sales"**, structurally unoccupied; and an **LLM-native cricket API** — the same backend with a key on it.

**Position as "the cricket stat you can publish," not "ChatGPT for cricket."** The red team's sharpest point stands against this: *provenance ≠ publishability*. Citation in media comes from a citable authority ("per ESPNcricinfo"), not an auditable derivation; a creator cannot read a 40-line CTE, so showing SQL may transfer confidence without transferring the ability to catch an error. The likely real behaviour is **discover with WicketWise, verify on StatsGuru, cite Cricinfo** — a free discovery tool, not a ₹2,999/mo system of record. Test it before building it.

---

## 5. Strategy canvas + lean canvas (condensed)

**Vision:** any cricket question, answered correctly, with its working shown. **Values:** correct or silent; show the working; cite the source.

**Trade-offs — the noes that pay for the yes:** no live/in-play data; no betting or stakes adjacency; no consumer fan app; no predictive "what-if" claims without backtests; no multi-sport; no pro-team/scouting product.

**Lean canvas.** *Problem:* cricket numbers are either hard to get (StatsGuru assumes you know the filter) or unsafe to publish (assistants answer unsourced); non-standard splits need SQL; app teams have rows but no query layer. *Solution:* a cricket semantic layer (metric definitions, entity resolution, phase/matchup/venue, rule eras), provenance by default with an explicit refusal path, a published accuracy benchmark. *UVP:* publishable numbers in one sentence, with the query and the source attached. *Unfair advantage:* **none today**; candidate is a human-verified Q/A corpus that compounds each season. *Channels:* founder-led outreach to named creators, attribution watermark on exports, developer SEO, one open artifact weekly during IPL 2027. *Costs:* 1-2 engineers plus a part-time statistician; human verification (~₹50-150 per golden answer) is the dominant early cost — the right place for the money.

**Coherence:** narrow scope → affordable verification spend → accuracy as the gate → trust as the value prop → corpus as the moat → publishing users as distribution. Two contradictions survive and must be resolved, not papered over. **(a)** The strategy sells "before the next ball / my 6pm deadline" while forbidding the live data that makes it possible — the *claim* ("first time since 2013") is historical, but the *trigger* is the match that just ended, and a T+24h corpus cannot serve a T+2h job. **(b)** "The corpus is the moat" and "publish the benchmark as the launch artifact" cannot both hold for one asset: publish 100 questions and hold the rest, or stop calling it a moat.

---

## 6. Business model options, ranked

| # | Model | Price | Why here |
|---|---|---|---|
| **1** | **Usage-based API / cricket query layer** | $0.01-0.05/query; $99/$499/$1,999 tiers | The genuinely empty slot — data vendors sell rows, CricViz sells to broadcasters, LLM APIs have no cricket semantics. Only path with scale economics. Caveats: post-ban buyers may be financially impaired, and build-vs-buy favours build for anyone with in-house data teams |
| **2** | **Prosumer subscription (creators)** | $19-36/mo per seat | Cheapest to test, via a concierge MVP that simultaneously manufactures the eval corpus. Small ceiling by construction |
| **3** | **Embedded / white-label widget** | ₹25k-2L/mo per property | No productised competitor, but 3-6 month enterprise cycles two people cannot run mid-rebuild, and our errors land on their brand |
| **4** | **Free-to-play engagement partnership** | ₹5-25L/season | Clever timing, but 2-4 possible customers worldwide and a cognizable, non-bailable *facilitation* offence in the Act. Counsel before pitch deck |
| **5** | **Ads on a free fan app** | — | **Reject.** Needs unreachable scale, inference cost scales with non-paying traffic, and it rewards confident answers — inverted from the strategy |

Test 1 and 2 in parallel, both gated on accuracy. **Neither upstream plan scheduled accounts, metering, quotas or billing** — 3-4 unscoped weeks sit between every model here and any revenue.

---

## 7. Top risks & kill criteria

| # | Assumption | Status | Kill criterion |
|---|---|---|---|
| K1 | Cricsheet migration is the cheap 2-week data fix | **Partly disproven.** Cricsheet deliveries carry no bowler type, bowling arm or batter handedness; the DB being discarded has bowling style for 426/469 players and batting hand for all 469. Migration also invalidates ~95 schema-bound few-shots (178 `Ball_by_Ball` references across the two agent files), zeroing the one feature that works | >30 of 95 examples need re-authoring, or matchup queries need a non-open attribute source → re-plan as a 6-10 week semantic-layer build and accept IPL 2028 |
| K2 | Historical-only data serves a deadline-shaped pain | Unverified; internally contradictory (§5a) | Median Cricsheet lag >12h **and** >60% of creator posts land within 12h of the match → beachhead unreachable as scoped |
| K3 | Provenance creates publishability | Unverified; the whole positioning rests on it | <3 of 10 creators would name WicketWise as the source line → it is a free discovery feature; reprice on export/volume, drop "publishable" |
| K4 | ≥90% correct / ≤2% confidently wrong is the right gate | Suspect. **Above** BIRD's top published score (83.40%; 92.96% human), on a self-authored eval; refusals have no denominator, so refusing half the questions still reports 90%+ — and refusals cluster on the novel multi-hop questions people would pay for | Inter-annotator agreement <90% on 30 questions → switch to a coverage-capped metric ("≥85% correct at ≥70% coverage, ≤2% confidently wrong") and put refusal rate in the headline |
| K5 | The creator segment is big enough and pays | Uncounted by anyone | <400 countable English-language stats-first accounts → cannot fund two people even at 60% share. Also: a stat angle is a creator's competitive weapon, so the watermark loop selects the users who won't pay |
| K6 | Free-to-play platforms are the budgeted expansion | Doubtful — a buyer defined by having lost 95% of revenue | 0 of 10 named teams confirm an *approved* 2027 line → no venture-scale path |
| K7 | The open licence covers reselling derived answers under an accuracy SLA | Medium. Cricsheet licenses its *compilation* and disclaims errors; CC BY states it "may not give you all of the permissions necessary" | Counsel says the licence does not reach the underlying facts → "zero licensing cost" is wrong. Either way, word any SLA as **pipeline fidelity**, never factual accuracy |

Unresolved: `gemini-1.5-flash` retirement status; Indian "hot news"/database-right exposure if near-live enters scope; AskCricinfo's real capability — including the opposite risk that a 2021 tool with no announcements in five years is quietly deprecated, which would move the read in our favour.

**Unconditional, this week:** rotate and revoke the committed keys; add `.gitignore` and `requirements.txt`; abstract the model provider; pull or relabel "What-If" as illustrative. Liabilities, not roadmap.

---

## 8. Three strategic paths

**A — B2C fan assistant. Do not take it.** Would require that a free, authoritative, JioStar-distributed incumbent plus two ~1bn-user assistants leave a consumer gap, and that fans pay more than JioHotstar's own ₹79-499/mo for the league they watch. Listed only to close it in writing.

**B — B2B "stats copilot" API for media, creator tools and app teams.** Highest ceiling. Must be true: ≥3 of 10 named teams confirm an *approved* budget line (not interest); accuracy clears a coverage-capped gate the buyer accepts; the SLA can be written as pipeline fidelity without licence exposure (K7); build-vs-buy genuinely favours buy for teams already holding licensed feeds. Watch concentration — at these ACVs five customers are the company.

**C — verifiable stat tooling for creators and small desks.** Cheapest path to first revenue, and the one that manufactures the corpus. Must be true: ≥400 countable accounts (K5); they would name the tool as a source (K3); the freshness window is servable without live rights (K2); and ~₹65 lakh at full global share still beats the cost base — it is a ceiling, not a beachhead, unless B follows it.

Run C's concierge MVP and B's fake-door in parallel, both gated on accuracy. **If K2 or K3 fails, C collapses and B must be tested first, not in parallel.**

---

## 9. 30/60/90 and metrics

**Days 1-4 — kill tests, before any code.** K2: diff Cricsheet file-added dates against match dates for the last 20 IPL 2026 matches, and timestamp 30 creator posts. K5: hand-count stats-first creator accounts. K3: ask 10 creators what goes in their post as the source line. K1: hand-express three queries including "Kohli vs left-arm pace, overs 16-20" against 20 Cricsheet JSONs, counting surviving few-shots. K4: two annotators, 30 questions, measure agreement. Plus the one cheap *upside* test — run 20 queries using *current* team names against the existing DB and count name-only failures, since part of the 33% error may be string matching, not reasoning. Finally, read the gazette notification and delete every Wikipedia-sourced legal date.

**Days 5-30.** Key rotation and repo hygiene; provider abstraction; pull/relabel What-If; design the target schema *as the semantic layer*, including the attribute join that restores bowler type and handedness; publish a definitions document (death overs, averages, impact-player innings, DLS) **before** writing eval questions — otherwise the gate has no ground truth.

**Days 31-60.** Build the reproducible eval in CI reporting *(% correct, % refused, % confidently wrong)* at a stated coverage; run the concierge MVP, which yields golden answers and willingness-to-pay evidence from the same work; 10 API discovery calls opening with "who owns the approved 2027 budget?"

**Days 61-90.** Publish the benchmark — ours, ChatGPT's and Gemini's on the same questions, 100 released and the rest held back; onboard 20 hand-picked creators for a credit line; decide. **Do not plan a March 2027 GA**; if K1 lands at 6-10 weeks the honest target is IPL 2028 on a 15-month runway.

**North star:** Verified Answers Published — answers a paying user copied, exported or API-served that passed verification and were not later corrected. **Inputs:** % correct at stated coverage; % confidently wrong (≤2%); % answers shipped with provenance (100%); activation = first *correct, cited* answer within 3 minutes; Jul-Feb off-season WAU measured separately, or seasonality flatters every cohort; annual-plan share >60%.

**Pre-committed stop triggers:** accuracy plateaus below 75% after six focused weeks; or frontier assistants clear 85% on our own set; or <400 countable creator accounts **and** 0 of 10 approved API budgets. Any one → open-source the eval corpus and semantic layer and keep this as a portfolio-grade artifact. A legitimate outcome decided cheaply in Q1 2027, not a failure discovered expensively in Q4.

---

## 10. Sources

**Verified first-hand.** `wicketwise.db`: 577 matches, 2008-04-18 → 2016-05-29, 469 players, 136,590 balls, 13 pre-2017 teams; `Player.Bowling_skill` populated for 426/469 across 14 `Bowling_Style` categories, `Player.Batting_hand` for all 469. `agents/test_cases.json`: 10 cases, unreferenced by any `.py`. `Ball_by_Ball`: 78 references in `text_to_sql.py`, 100 in `Model_train_RAG.py`. `src/app/page.tsx`: simulated auth. `README.md`: 22/51 evaluation.

**Web.** [cricsheet.org/licensing](https://cricsheet.org/licensing/) — ODC-BY (most data) / CC BY 4.0 (XML), commercial use with attribution; [downloads](https://cricsheet.org/downloads/) — 1,243 IPL matches; [format/json](https://cricsheet.org/format/json/) — no bowler type, bowling arm or batter handedness, and `replacements` covers concussion/covid/injury, not impact player. [PRS India](https://prsindia.org/billtrack/the-promotion-and-regulation-of-online-gaming-bill-2025) — "online money game" defined by stakes "irrespective of whether the game is based on skill, chance, or both"; offering 3yr/₹1cr, advertising 2yr/₹50L, facilitating transactions 3yr/₹1cr. [bird-bench.github.io](https://bird-bench.github.io/) — 83.40% top execution accuracy vs 92.96% human. [cricviz.com](https://www.cricviz.com/) client list; [cricheroes.com](https://www.cricheroes.com/) 50M+ cricketers.

**From team inputs** (primary citations in their source lists): AskCricinfo Sep 2021 launch and JioStar ownership; IPL media rights US$6.4bn 2023-27; JioHotstar 530M MAU peak (Variety/Storyboard18, Jul 2026); IPL 2026 reach ~1.1-1.2bn (Economic Times, May 2026); ChatGPT/Gemini ~1bn users each (The Verge, TechCrunch, Aug 2026); Dream11 paid contests halted 21 Aug 2025, >90% of revenue (Business Standard, Aug 2025); Indian gaming ~$6bn → ~$1bn (Fortune India, May 2026); Supreme Court upheld 28% GST and held betting is gambling (Live Law, 27 May 2026) and consolidated all challenges to the Act on 8 Sep 2026 — **status unresolved**; Stats Perform ICC Official Data Partner to 2027; Sportradar ICC data/streaming rights; anchors CricketData.org from $5.99/mo, Sportmonks €29-249/mo, JioHotstar ₹79-499/mo.

**Could not verify.** AskCricinfo's current capability — Cricinfo returns HTTP 403 to all automated access (17 Dec 2026), so the bake-off needs a human in a browser and automated competitor monitoring is impossible. `gemini-1.5-flash` retirement status (Google model docs 403). BCCI/IPL licensing posture (avoided by scoping to open data).

**Not relied on.** Vendor sports-analytics forecasts (2030 estimates span $2.6bn-$15.5bn) and Wikipedia-sourced dates for the Online Gaming Act (the page carries a suspected-AI-content flag and contradicts both upstream docs).
