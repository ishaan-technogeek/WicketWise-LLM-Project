# 04 — Pre-Mortem: the Cricsheet data + RAG rebuild

Status: **planning artifact only.** No tracked file is modified by this document; `python_backend/`
and `src/` are untouched. Date: **18 Dec 2026.** Branch: `refactor/coding-practices`.

**What this reviews:** `docs/design/data-and-rag/DESIGN.md` — Candidate B, the model-first star schema
with four grafts — and its twelve ADRs. This document does not re-argue the design. It assumes the
design is adopted and asks what still kills it.

**Companion documents** (written in the same planning run, consistent with the same design of record):
`00-vision.md` · `01-requirements-and-capacity.md` (the `fr-`/`nfr-` contract this document attacks) ·
`02-data-sources.md` (licence, attribution and acquisition policy — T7 defers to its §5) ·
`05-frontend-ux-and-navigation.md` (owns the empty/error states E6 needs) · `docs/adr/0001`–`0012`.

**Method.** Two skills, applied in sequence and kept distinct:

- **pre-mortem** (`~/.claude/skills/pre-mortem/SKILL.md`) — assume the launch failed; sort what went
  wrong into **Tigers** (real, evidenced), **Paper Tigers** (plausible but defused by measurement) and
  **Elephants** (not discussed enough to know); classify every Tiger **launch-blocking / fast-follow /
  track** with a mitigation, an owner and a date.
- **strategy-red-team** (`~/.claude/skills/strategy-red-team/SKILL.md`) — attack the *steelman* of each
  load-bearing claim, rank by impact × likelihood × cheapness-to-test, and give each surviving
  assumption a kill criterion and the cheapest test. §8 is the ranked list; §10 states plainly what
  holds up, because a red-team that manufactures doubt is as useless as one that rubber-stamps.

**Evidence markers.** **[M]** = measured in this run by a throwaway spike under
`/tmp/wicketwise-spike/premortem/` (labelled as spikes; nothing was installed, nothing re-downloaded,
no Gemini call was made — no key exists). **[M-design]** = measured in the design run and carried
forward. **[R]** = read from `docs/research/`, `docs/planning/refactor/plan.json`, `docs/planning/refactor/audit-findings.json` or
`docs/product-analysis.md`. **[C]** = read from the working tree at `f977f47`.

**The tree has moved since those reads, and two [C] facts changed with it.** `HEAD` is now `26d71ab`,
13 commits on: the **twelve ADRs are committed** (`8554a6f`), which is why 03's DOC-1 audits them rather
than authoring them, and the **raw Cricsheet snapshot is committed** (`2bd5989`,
`data/raw/cricsheet/2026-12-17/` with `LICENSE.txt`, `SHA256SUMS` and `people.csv`). The second one
changes T7's clock: the ODC-By obligation on the *raw snapshot* is live **now**, not at the moment the
derived artifact lands. Everything else re-checked: still no `.github/`, still no root `LICENSE`, still
546 tests / 271 test functions green, repository still PUBLIC.

---

## 1. What "launch" means here, and the failure we are imagining

The design's own definition of done is `nfr-1`, so **launch = the day the Cricsheet database serves
`/query` in production *with an accuracy number published against the frozen gold set*.** Swapping the
database alone is step 5 of a nine-step ship order and is not the launch; publishing a number is,
because "the cricket stat you can publish" is the whole position **[R]**.

Assume it is **1 March 2027** and that launch failed. Working backward, the three most likely
obituaries — each one is a Tiger below, not a mood:

1. **"We shipped and could not say whether it was better."** The gold set was frozen late, 20 of its 80
   questions had no non-circular source of truth, and the headline gate — ≤2% confidently wrong —
   turned out to be unmeasurable at n=80. The published number was a number somebody remembered
   running, from a laptop, with a key, and the one thing the project sells is trust in numbers.
2. **"The correct schema still produced a wrong denominator."** `phase` was authored as a fixed
   1–6 / 7–15 / 16–20 split. It is wrong for 34 reduced-overs innings in exactly the way the bowler
   economy template was wrong, and nothing in the four-axis gate looks at it. The design was built to
   make that bug class unexpressible and left one instance expressible.
3. **"The schedule was the corpus, and we knew that, and we did it anyway."** 150 pairs at one hour
   each is 3.8 weeks of one person; at two hours it is 7.5 weeks. Two people hold four roles. Nobody
   timed a single pair before committing to the range.

The failures that did **not** happen, and that the team spent the first week on anyway, are in §9.

---

## 2. Owners

The design assigns no owners. The team is **two people sharing one checkout** **[R]**, plus the
**repo owner** for account-level actions. This document uses four role labels — and the fact that two
people hold four of them is itself Tiger **T9**.

| Label | Scope | Who, realistically |
|---|---|---|
| **ETL** | `etl/`, schema, validation gate, provenance | Engineer 1 |
| **RET** | corpus v2, prompts, resolver, lexical leg, index | Engineer 2 |
| **EVAL** | gold set, scoring, ablations, the published number | **unassigned — T9** |
| **OWNER** | API keys, billing, hosting, licence, repo visibility | the repo owner (nobody else *can*) |

**Role labels cannot be dispatched, so every launch-blocking mitigation in §7 also names a task id**
from `docs/planning/03-roadmap-and-tasks.md` / `tasks.json` (or says plainly that it is an owner action
with no task). 03 §5.4 carries the same table from the other side, so neither document can quietly drop
a mitigation. Where a risk needed work the plan did not contain, the work is now a task: **T5** added
`innings.is_reduced` and the balls/overs columns to **ETL-3** and a fifth axis to **ETL-12**; **T8**
became **EVAL-10**, which **EVAL-6**'s freeze depends on; **T3** became interval reporting in
**EVAL-1** and a restated gate in **GATE-B**; **T11**'s cache became **EVAL-9**.

Dates below are anchored to **T0 = Mon 22 Dec 2026** (work starts) and a **1 Mar 2027 launch target**
— the design's 10-week upper bound with one week absorbed by the holidays. The product doc's standing
advice holds: *do not plan a March 2027 GA*; IPL 2028 is the honest external target **[R]**.

---

## 3. Scoreboard

Twenty-four risks. Severity is argued in §4–§6; this table is the one screen a reviewer reads.

| # | Risk | Class | Category | Urgency | Owner | Due |
|---|---|---|---|---|---|---|
| **T1** | Every gate has nowhere to run *and* nothing to run with — no CI, no key | Tiger | eval validity | **launch-blocking** | OWNER+ETL | 2 Jan |
| **T2** | Leaked keys sit in a **public** repo's history, rotation still outstanding, endpoint unrate-limited | Tiger | free-tier capacity | **launch-blocking** | OWNER | **23 Dec** |
| **T3** | ≤2% confidently wrong is **unmeasurable** at n=80; 85% and the 75% stop trigger share one CI | Tiger | eval validity | **launch-blocking** | EVAL | 9 Jan |
| **T4** | P2's 20 gold rows cannot exist before the ETL, so they are unfrozen or circular | Tiger | eval validity | **launch-blocking** | EVAL | 16 Jan |
| **T5** | `phase` is wrong for 34 reduced-overs innings — the bug class the design exists to kill | Tiger | data correctness | **launch-blocking** | ETL | 23 Jan |
| **T6** | Corpus v2 is the schedule; 100% of today's 58 examples die with the schema | Tiger | team capacity | **launch-blocking** | RET | **29 Dec** (timing) |
| **T7** | ODC-By §4.2 fully specified in `02`, entirely undone, repo already public | Tiger | licensing | **launch-blocking** | OWNER | 16 Jan |
| **T8** | Nobody owns the eval, and P3 needs a *judge*, not a script | Tiger | team capacity | **launch-blocking** | OWNER | **22 Dec** |
| **T9** | The attribute port spends a third of the error budget before the model is called | Tiger | data correctness | fast-follow | ETL+RET | 6 Feb |
| **T10** | Two unbuilt deployment steps: `buildFilter` redeploys prod on every ETL commit; no gunzip layer | Tiger | free-tier capacity | fast-follow | ETL | 6 Feb |
| **T11** | One full ablation matrix is 2,304 chat calls / **~9.3 M tokens against a ~200K-token day** — ~47 days of quota | Tiger | free-tier capacity | track | EVAL | — |
| **P1** | "Cold-start embedding spend will burn the quota" | Paper **in size**, real **in timing** — 8 requests is 40% of the decided ~20/day quota, and the dump lives in tmpfs on a box that sleeps every 15 min | free-tier capacity | fast-follow (RET-5 / `06` LLM-7) | RET | 6 Feb |
| **P2** | "0.1 CPU will kill the hot path" | Paper | performance | — | — | — |
| **P3** | "Committing the database will bloat the repo" | Paper | ops | — | — | — |
| **P4** | "Phase boundaries differ by season or balls-per-over" | Paper | data correctness | — | — | — |
| **P5** | "The Cricsheet registry won't cover every player" | Paper | data correctness | — | — | — |
| **P6** | "We need a managed vector DB or ANN" | Paper | architecture | — | — | — |
| **P7** | "Scraping would get us better data" | Paper | licensing / ToS | — | — | — |
| **E1** | **Nothing has ever been measured on Render.** Not once | Elephant | free-tier capacity | investigate | OWNER | **24 Dec** |
| **E2** | The plan of record says Cloud Run; the committed blueprint says Render | Elephant | ops | investigate | OWNER | 2 Jan |
| **E3** | Who verifies the *cricket*? The same two people who wrote the definitions | Elephant | data correctness | investigate | OWNER | 9 Jan |
| **E4** | `schema_version` "refuse to serve" has no runbook on a box that sleeps every 15 min | Elephant | ops | investigate | ETL | 23 Jan |
| **E5** | Nothing defines what makes an eval run *official* | Elephant | eval validity | investigate | EVAL | 9 Jan |
| **E6** | "Correct or silent" has no product surface — abstention is prose | Elephant | eval validity | investigate | RET | 16 Jan |
| **E7** | ADR-0012's `'Unknown'`-not-NULL rule is scoped to the *wrong table* | Elephant | data correctness | investigate | ETL | 23 Jan |

Counts by category: data correctness 6 · eval validity 6 · free-tier capacity 5 · team capacity 2 ·
licensing/ToS 2 · ops 3.

---

## 4. Tigers

### T1 — Every gate has nowhere to run, and nothing to run with · launch-blocking

**Steelman.** The design already names this as blocking debt and puts "stand up CI" as ship-order step
one, so it is handled.

**The attack.** It is handled as *half* a problem. There are two independent blockers, and the design
only names the first.

| Blocker | Evidence | Consequence |
|---|---|---|
| No runner | No `.github/` directory exists **[C]** | The ETL validation gate (four axes as designed, five after T5), RAG-7's execute-every-example rule, the parity harness, the schema-token assertion, the FTS5 non-zero-hits fixture, the hot-shape timings and eval-no-regression all have nowhere to execute |
| No key | `plan.json` risk 3: *"NO GEMINI KEY IS AVAILABLE, so nothing is verified end to end"* **[R]**. All **271** test functions across 11 files mock the LLM at the DI seam **[C]** | The *eval* gate — the one that defines launch — cannot run at all, in CI or anywhere |

The register records QA-4's CI gate and RAG-7's rule as **implemented** **[R]** while neither exists;
`DESIGN.md` calls this out and resolves it *"code outranks prose"*. Correct. But the plan then layers
seven new CI gates onto a runner that does not exist and an eval that needs a credential nobody holds,
and schedules the whole thing as "task one" with no estimate.

**Failure scenario.** Week 6. The ETL is done, the gate script is written, and it has been run by hand
three times on one laptop. Someone edits `transform.py` on a Friday, the rollup/fact consistency check
is not re-run, and a wrong `is_ball_faced` reaches the artifact. It is caught in week 9 by a gold
question, after 90 corpus pairs were authored against the bad flag's behaviour.

**Mitigation.** Two workflows, not one — the split is the whole point:

| Workflow | Trigger | Needs a key? | Contents |
|---|---|---|---|
| `ci.yml` | every push | **no** | ruff · mypy · pytest (**546 tests / 271 test functions across 11 files** — the same suite counted two ways; 03 §3 uses 546) · the **five**-axis ETL gate on a committed fixture subset · RAG-7 execute-every-example · schema-token assertion (fail above 1,200 tok) · FTS5 non-zero-hits fixture · hot-shape timing floor · the T7 attribution gate · **secret scanner** (SEC-2 names it and it does not exist) |
| `eval.yml` | `workflow_dispatch` only | **yes**, as a repo secret | the 80-question gold run, one configuration, result-row exact match, posts the run URL |

Splitting them means the key-gated job is never on the critical path of a push, and a contributor
without a key still gets every structural gate. `eval.yml` runs manually because at 192 chat calls a
run (T11) it must not fire on every commit.

**Owner:** OWNER (the secret) + ETL (the workflows). **Due:** `ci.yml` green on 2 Jan 2027 —
*before* the ETL lands, not after.

**Kill criterion.** If `ci.yml` is not green by 9 Jan, stop adding gates and ship with a documented
manual checklist instead; seven unenforced gates are worse than three enforced ones, because they
create the belief that checking happened.

---

### T2 — Leaked keys in a public repo, rotation outstanding, endpoint unrate-limited · launch-blocking

**Steelman.** SEC-2 reasoned this correctly: rotation, not history rewrite, is the remediation, and the
code-side removal shipped in `68500e5`. The working tree is clean — a scan for `AIzaSy` across the
tree returns only the two truncated references inside `docs/product-analysis.md` **[M]**.

**The attack.** SEC-2's status line reads *"rotation is owner action, **still outstanding**"* **[R]**,
and `gh repo view` reports the repository is **`"visibility": "PUBLIC"`** with 28 commits of history
**[M]**. Two Gemini keys are therefore readable by anyone, today, in a public history, and have been
since `8eee9a7`.

This is not filed under security here. It is filed under **free-tier capacity**, because the design's
single most consequential decision — ADR-0006, *delete the table-selection stage because calls, not
tokens, are the binding limit* — assumes the free-tier quota belongs to us. A scraped key shares it.
`nfr-4` ("a design that adds a call must delete one") is accounting against a balance of unknown size
that a third party may already be drawing on.

Compounding it, from the committed blueprint's own comment **[C]**: a blank `API_SHARED_SECRET` *"means
auth disabled — which on a public Render URL leaves every endpoint reachable with no credential, each
POST spending ~111 embedding calls plus several Gemini calls on your key. There is no rate limiting in
front of it."* Render accepts a blank `sync: false` value. The boot log warns; nothing refuses.

**Failure scenario.** Week 7. The eval has been failing intermittently with 429s for three days and two
engineers spend them tuning retry backoff and arguing about `rag_k`, because a rate-limit error does
not say *who* consumed the quota.

**Mitigation.**

1. Rotate both keys in AI Studio; restrict the new key to the Generative Language API; check
   billing/quota for prior abuse — all four steps are SEC-2's own text, none has been done.
2. Set a usage alert so "someone else is spending my quota" is an email, not a three-day debug.
3. Promote the blank-`API_SHARED_SECRET` boot *warning* to a hard refusal when `DEBUG=false`. The
   blueprint already calls a blank value *"a deployment defect"*; make the code agree.
4. Add a per-IP limit in front of `/query` before the URL is shared with anyone.
5. Add the secret scanner to `ci.yml` (T1) so it cannot recur.

**Owner:** OWNER — nobody else can do steps 1–2. **Due:** **23 Dec 2026**, before any eval run spends
a call. Cost: about one hour.

**Kill criterion.** None. This is an hour's work gating a 10-week plan; there is no version of the
schedule where it is not done first.

---

### T3 — ≤2% confidently wrong is unmeasurable at n=80 · launch-blocking

**Steelman.** `nfr-1` is a careful gate. It already absorbed K4's red-team correction — the original
"≥90% correct" became "≥85% correct at ≥70% coverage, ≤2% confidently wrong" precisely because
refusals had no denominator **[R]**. Scoring on result-row exact match rather than SQL similarity is
right. Freezing the set before anything changes is right.

**The attack.** The gate is now *well-specified* and still *unmeasurable at the stated sample size* —
and the sample size has since been restated unchanged, without an interval, as the contract in
`01-requirements-and-capacity.md` (`nfr-1`, *"on a frozen **80-question** gold set"*), so it is
hardening rather than being questioned. Exact Clopper-Pearson two-sided 95% intervals **[M]**:

| Observation | Point estimate | 95% CI | Certifies ≤2%? |
|---|---:|---|---|
| **0 wrong of 80** | 0.00% | **[0.00%, 4.51%]** | **no** |
| 1 wrong of 80 | 1.25% | [0.03%, 6.77%] | no |
| 2 wrong of 80 | 2.50% | [0.30%, 8.74%] | no |
| 0 wrong of 200 | 0.00% | [0.00%, 1.83%] | yes |
| 1 wrong of 400 | 0.25% | [0.01%, 1.38%] | yes |

**The smallest gold set on which a flawless run certifies ≤2% is n = 183; surviving a single error
needs n = 277** **[M]**. At n=80, a perfect sweep leaves an upper bound of 4.51% — **2.3× the gate**.
Publishing "≤2% confidently wrong" off 80 questions is the same species of error the design was built
to eliminate: a number stated more precisely than its denominator supports.

The accuracy half is worse than it looks, because of what it collides with:

| n | 85% observed | 95% CI | Half-width |
|---:|---|---|---:|
| 80 | 68/80 | **[75.3%, 92.0%]** | ±8.4 pp |
| 56 (the ≥70%-coverage subset) | 48/56 | [73.8%, 93.6%] | ±9.9 pp |
| 20 (partition P2) | 17/20 | [62.1%, 96.8%] | ±17.3 pp |

**An 85% result on n=80 is statistically indistinguishable from 75% — and 75% is PROD-10's own
pre-committed stop trigger** (*"accuracy plateaus below 75% after six focused weeks"* **[R]**). The
launch gate and the kill criterion sit inside one confidence interval. Whichever way the coin lands,
the project can argue itself into either decision, which means the gate decides nothing.

**Failure scenario.** Week 10. The run returns 69/80 = 86.3%. It is published as "≥85%, gate passed."
A reader with a statistics background computes [76.7%, 92.8%], notes it contains the project's own
abandonment threshold, and the one asset the project has — a self-published, unflattering, *credible*
accuracy number — is spent.

**Mitigation — pick one of three, and say which in the README.**

| Option | What changes | Cost |
|---|---|---|
| **(a) Re-state the gate honestly** *(recommended)* | Keep n=80. Publish **"0 confidently-wrong observations on 80 questions; 95% upper bound 4.5%"**. Stop quoting 2% as if measured. | zero |
| **(b) Decouple the denominators** | You do not need 183 *accuracy* questions, you need 183 *wrongness judgements*. Keep 80 scored for accuracy; draw a separate 183-question confidently-wrong audit from cheaper sources (paraphrases, held-back questions) where the only label is wrong / not-wrong. | ~103 extra judgements; at ₹50–150 each **[R]**, ₹5,150–15,450 |
| **(c) Sequential stop** | Run until the posterior upper bound clears 2% or the budget ends; report the stopping rule. | statistical care, no extra authoring |

Whichever is chosen, **report the interval next to every headline number**, and state coverage and
refusal rate in the headline, which K4's correction already demanded.

**Where it lands.** Option (a) is the one the plan now carries: **EVAL-1** prints an exact
Clopper-Pearson 95% interval beside every rate and its README states that n=80 cannot certify 2%;
**EVAL-6** repeats it where the baseline is described; **GATE-B** and M7's exit criterion state the gate
as *observed count + 95% upper bound*; and `01` §4 nfr-1 and `00` KR1 were rewritten to match, so the
bare "≤2%" no longer appears as a target in any of the five planning documents. If option (b) is chosen
instead, the extra judgements are authoring work that does **not** exist as a task yet — say so before
EVAL-6 freezes the manifest.

**Owner:** EVAL. **Due:** 9 Jan 2027 — the form of the gate must be settled *before* the set is
frozen, because option (b) changes what gets authored.

**Kill criterion.** If option (b) is chosen and the extra 103 judgements are not budgeted by 23 Jan,
fall back to (a) rather than quietly keeping the 2% claim on 80 questions.

---

### T4 — P2's gold rows cannot exist before the ETL · launch-blocking

**Steelman.** "Freeze the gold set before anything changes" is exactly right, and the design is honest
that the 43% baseline is unreproducible, so this is the first real number the project will have.

**The attack.** Ship-order step 3 says *"freeze the 80-question gold set **against the current
database**."* Partition P2 is *"20 newly answerable (2017–2026) · legacy baseline **0% by
construction — the rows do not exist**."* Both statements are in the same document. Twenty of the
eighty questions have **no source of truth in the thing the set is frozen against**.

There are only three places P2's gold *result rows* can come from, and two are unacceptable:

| Source | Problem |
|---|---|
| The new ETL's output | **Circular.** The eval then validates the pipeline against itself; a wrong `is_bowler_wicket` flag produces a gold row that agrees with the bug. This is the design's own blast-radius risk — *"one wrong flag reaches every answer"* — with the detector wired to the same flag |
| An external site (StatsGuru, iplt20) | **Prohibited.** ESPNcricinfo's terms bar automated extraction expressly including for developing an AI tool, and the edge 403s even on `robots.txt`; iplt20.com is barred by terms despite a permissive `robots.txt` **[M-design]** |
| An **independent reader** over the raw archive | Acceptable — and unscheduled |

**Failure scenario.** Week 9. P2 scores 19/20. The number is celebrated. In week 14 a user asks for
death-overs economy and gets a figure 7% off, because both the pipeline and its gold answers charge
the bowler for leg-byes.

**Mitigation.** Compute P2's twenty gold answers with a **deliberately independent reader**:

- A standalone script over `all_matches.csv` using nothing from `python_backend/` — no shared
  transform module, no shared constants. It must not be able to inherit the bug.
- **Written by the engineer who does not own the ETL.** Independence is organisational before it is
  technical; two implementations by one author share one misreading.
- Gold rows frozen as **literal values** in the gold file — numbers, not a query to re-run — with the
  derivation recorded beside each.
- Any disagreement between the independent reader and the ETL is a **blocking** investigation with a
  written cause, on exactly the model of the legacy parity harness (ADR-0011). The parity harness
  covers 2008–2016; this is the same instrument for 2017–2026, where no legacy database exists.
- Same treatment for the three P3 questions whose correct answer is a *count* rather than a refusal.

Three P2 answers hand-computed this way, this week, also tests whether the whole approach is
affordable before twenty are promised (§8, rank 5).

**Owner:** EVAL + the non-ETL engineer. **Due:** 16 Jan 2027.

**Kill criterion.** If an independent P2 answer takes more than ~90 minutes, cut P2 to 10 questions
and widen P1 — ten non-circular answers are worth more than twenty circular ones.

---

### T5 — `phase` is wrong for reduced-overs innings · launch-blocking

**Steelman.** `phase TEXT NOT NULL` is the design's flagship move: a derived column the model cannot
misapply, with powerplay / middle / death matching exactly what users mean. All 1,243 matches are
scheduled at 20 overs with 6 balls per over — I measured `info,overs = 20` in **1,243 of 1,243** and
`info,balls_per_over = 6` in **1,243 of 1,243** **[M]** — so the boundary is uniform. There is no
100-ball match and no scheduled 5-over match in the archive. That is a real result and it defuses the
version of this worry most reviewers would raise (P4).

**The attack.** Uniform *scheduled* overs is not uniform *played* overs, and `phase` is computed from
the delivery, not the schedule. Measured over the archive **[M]**:

| Observation | Value |
|---|---:|
| Matches with `info,method = D/L` | **23** |
| D/L innings bowled at fewer than 20 overs | **34 of 46** |
| Deliveries in those innings | **2,653 of 295,732 (0.90%)** |
| D/L innings of 5–6 overs, where overs 1–6 are **100%** of the innings | **6** |
| Share of the innings labelled "powerplay", across D/L innings | **30% → 100%** |
| Innings in the whole archive that never reach over 16 | **158 of 2,514 (6.3%)** |

Concretely: match `392183` innings 2 is **5 overs, 32 deliveries**, all of them labelled
`phase='powerplay'`, with **zero** `middle` and **zero** `death` rows. Match `733993` innings 2 and
`980989` innings 2 are the same shape. Under the playing conditions a 5-over innings has roughly a
1.2-over fielding restriction, not six.

This is *the same bug the design exists to eliminate*, in the design's own semantic layer: a
denominator that looks principled, is typed `NOT NULL`, and quietly answers a different question from
the one asked. The four-axis validation gate — completeness, uniqueness, validity, consistency — does
not look at it, because every row has a valid `phase` value.

And the second-order effect is larger than 0.90%: `agg_batting_player_season` and
`agg_bowling_player_season` are rolled up **by phase** [design §Schema], so these rows are baked into
precomputed aggregates that the hot path reads instead of the facts.

**Failure scenario.** A gold question asks for powerplay economy in a rain-affected match. The answer
is confidently wrong, the SQL is shown and is *correct against the schema*, and the provenance feature
— the product's differentiator — actively certifies the error.

**Mitigation.** Keep `phase` as **absolute over position** (that is what "death overs" means in
cricket conversation) and make its limits visible instead of hiding them:

1. Add `innings.balls_bowled`, `innings.overs_bowled` and `innings.is_reduced` (derived: any innings
   whose last over is below 19 and whose match has a `method`, an early chase completion or an
   all-out). The 2,653 deliveries become *filterable*, not *invisible*.
2. Add a fifth validation check: **every innings either has ≥1 row in each phase, or is flagged
   `is_reduced`.** Expected: 34 flagged D/L innings, 158 innings with no over-16 rows.
3. State the convention verbatim in the stuffed glossary: *"`phase` is absolute over position, not the
   playing conditions' proportional powerplay. In a reduced innings the powerplay was shorter than
   overs 1–6."* It is stuffed into every prompt, so it costs tokens once and reaches every answer.
4. One P3 gold question on a D/L match, where the correct answer names the reduction.

**Two more verified ETL traps, same gate, found while measuring this one** **[M]** — small, cheap and
easy to lose:

| Trap | Measurement | Check to add |
|---|---|---|
| `info,date` is **not** 1:1 with a match | 1,245 date rows across 1,243 matches. `1082648` = `2017/05/17` + `2017/05/18`; `734043` = `2014/05/27` + `2014/05/28`. A dict-overwrite parser assigns the **reserve day** as `start_date` | Assert exactly one date row, or take `MIN` and record the span |
| `version,2.4.0` is the **first row** of the file, not an `info,version` key | First row is `('version','2.4.0')` in **1,243 of 1,243** | Assert on the file's first row; a parser keyed on `info,version` matches 0 of 1,243 and an assertion written that way passes vacuously or fails universally |

The date-format trap the design already found (`info,date` slash-separated in **1,245 of 1,245** rows
with **zero** ISO, against `all_matches.csv` ISO in 295,732 of 295,732) reproduced exactly **[M]**.

**Where it lands.** `innings.balls_bowled`, `innings.overs_bowled` and `innings.is_reduced` are
**ETL-3** step 7, explicitly **before ETL-11** builds the rollups (they aggregate by phase); the fifth
validation axis — *every innings has ≥1 row in each phase or is flagged `is_reduced`*, expected 34
flagged D/L innings and 158 innings with no over-16 rows — is **ETL-12** step 7 and reaches CI through
**CI-3**; the glossary wording is **PRM-2**; the D/L gold question is **COR-EDG-1**. Before this pass
the strings `is_reduced` and "reduced overs" appeared nowhere in 03 or `tasks.json`, so the
launch-blocking mitigation had no task to land in.

**Owner:** ETL. **Due:** 23 Jan 2027, with the validation gate.

**Kill criterion.** If `is_reduced` cannot be derived unambiguously, ship `phase` with a hard
restriction — `NULL` for innings under 20 overs, surfaced as "not held" — rather than a plausible
wrong label. Refusing is in the product's values; guessing is not.

---

### T6 — Corpus v2 is the schedule, and nobody has timed a pair · launch-blocking

**Steelman.** The design says this itself — *"What breaks first: the **corpus**"* — takes DATA-5's
6–10 weeks over the candidate's 5–7, and already names the overturn trigger (*"if one verified pair
takes more than ~2 hours, 120–180 pairs is a quarter, not a phase"*). This is not an unseen risk.

**The attack.** It is seen and not **sized**, and the inputs make it worse than the design's range
suggests. Measured over the shipped corpus **[M]**:

| Measurement | Value |
|---|---:|
| Examples referencing at least one legacy table | **58 of 58 (100%)** |
| Legacy table tokens across the corpus | **354** (`Ball_by_Ball` 46, `Player` 45, `Wicket_Taken` 34, `Country` 22, `Extra_Runs` 18) |
| Distinct SQL bodies after stripping substituted literals | **35** |
| Examples covered by the 4 most frequent bodies | **27 of 58** |
| Examples teaching `LIMIT` | **0** |
| Examples teaching a window function | **0** |
| Examples teaching `LIKE` | **0** |
| Examples teaching `strftime` | **0** |

So corpus v2 is not an edit — **every example dies with the schema**, and the four shapes that
retrieval returns most often are 27 of the 58 that die. K1's own kill criterion was *">30 of 95
examples need re-authoring → re-plan as a 6–10 week semantic-layer build"* **[R]**: the plan is
already past that line by construction, which is fine and deliberate, but it should be said out loud
rather than rediscovered in week 5.

The arithmetic nobody has done **[M]**:

| Pairs | @ 0.5 h | @ 1 h | @ 2 h |
|---:|---|---|---|
| 120 | 60 h ≈ 1.5 wk | 120 h ≈ 3.0 wk | 240 h ≈ **6.0 wk** |
| 150 | 75 h ≈ 1.9 wk | 150 h ≈ **3.8 wk** | 300 h ≈ **7.5 wk** |
| 180 | 90 h ≈ 2.2 wk | 180 h ≈ 4.5 wk | 360 h ≈ **9.0 wk** |

"Weeks" = 40 focused hours of **one** person. Add the gold set — 80 questions needing gold SQL *and*
gold result rows, 1–2 weeks at the same rates — and at the 2-hour end **the authoring alone exceeds
the entire 10-week upper bound**, before the ETL, the prompts, the resolver, the lexical leg, CI, or
any of the nine ship-order steps.

An hour per pair is not pessimistic. Each pair needs: a question written in a user's voice, SQL
authored against a brand-new schema, execution (RAG-7), an author-asserted row count, a cricket
sanity check, intent tags, 2–3 hand-written paraphrases for the dense leg, and a stated qualification
floor for any rate metric. The paraphrase requirement alone is a per-pair multiplier the range does
not visibly include.

**Failure scenario.** Week 8. Fifty pairs exist. The deadline is held by dropping the paraphrases,
then the row-count assertions, then execution — and the project arrives at corpus v2 with the same
property that made corpus v1 wrong: nobody ran it.

**Mitigation.**

1. **Time ten pairs before committing to a number.** Pick two from each intent bucket, author them
   end to end under the full checklist, and publish the hours. This is the single cheapest
   high-impact test in the plan (§8, rank 1) and it is a day.
2. **Stage the corpus.** Ship **40 pairs** covering the top intents, measure accuracy, then grow. The
   design's own overturn list already recommends this; promote it from contingency to plan.
3. **Mechanically translate the 35 distinct bodies first** (the design's seeding idea), which converts
   authoring into review for the shapes that already exist, and *separately* hand-author the four
   missing idioms (`LIMIT`, window functions, `LIKE`, `strftime`) — those have no ancestor to copy and
   are where the hours actually go.
4. **Do not author pairs until the schema is frozen.** A pair authored against a column that then
   changes is authored twice; the design's own "what breaks first" note says so.

**Owner:** RET. **Due:** ten timed pairs by **29 Dec 2026**; the staged-vs-big-bang decision by
9 Jan 2027.

**Kill criterion.** If the ten-pair sample averages **> 1.5 h**, cut corpus v2 to 40 pairs and defer
the rest past launch. If it averages **> 2.5 h**, the design's own trigger fires: stop, and spend the
time on the corpus against the *existing* schema instead.

---

### T7 — ODC-By §4.2 is specified but not done, and the repo is already public · launch-blocking

**Steelman.** This is the best-handled risk in the plan. The design found the obligation most readers
miss — publishing *answers* is a Produced Work under §4.3 and needs only the attribution notice, but
**committing the derived database conveys the database itself under §4.2** — and
`02-data-sources.md` §5 then quotes §4.2 verbatim, works out that §4.2(a) makes the committed artifact
itself ODC-By, that §4.2(b) requires the notice in **two** places (inside the database *and* in the
documentation), that a GitHub Release does not escape §4.2, and specifies four delivery points
including `data/LICENSE-ODC-BY-1.0.txt`, `src/components/attribution.tsx` and a row inside the
database. Nothing about the *analysis* needs attacking.

**The attack.** It is fully specified and **entirely undone**, in a repository that is **already
public** — and the sequencing is the risk, not the reasoning:

- There is **no `LICENSE` file anywhere in the repository root** today — `ls LICENSE*` returns nothing
  **[M]**.
- `gh repo view` reports **`"visibility": "PUBLIC"`** **[M]**. So the §4.2 obligation attaches **at the
  moment of the commit**, with no grace period and no staging environment in which to notice.
- Four delivery points across three subsystems (a file beside the artifact, a README line, a React
  component, a database row) means four chances for one to land in a later commit than the artifact.
- `ipl_csv2.zip` already ships the full ODC-By text as `LICENSE.txt`, 19,977 bytes **[M]** — the
  obligation is satisfiable by copying a file that is already on disk, which is precisely why it is
  likely to be left for last.
- **Since `2bd5989` the clock is already running.** The raw snapshot is committed to the public
  repository at `data/raw/cricsheet/2026-12-17/`, so a conveyance has *already happened*; it is covered,
  for now, by the `LICENSE.txt` shipped beside it and the notice in `data/raw/cricsheet/README.md`
  (`02` §5.1, §5.6). What remains missing is the **code** licence (03's DOC-3, still outstanding — `ls
  LICENSE*` returns nothing) and the four carriers for the *derived* artifact. The mitigation below is
  unchanged; its due date is no longer in the future.
- PROD-8 separately records that the licence may not reach the underlying *facts* as distinct from the
  compilation, so any SLA wording must be **pipeline fidelity, never factual accuracy** **[R]**.

**Failure scenario.** Not a lawsuit — a credibility one. Week 6: the artifact is committed to get the
Docker build working, the attribution component is "a frontend task", and for eleven days a project
whose entire position is "cite the source" publicly redistributes an open-data compilation with the
attribution missing. The first reviewer who notices has a free shot at the only thing the project
sells.

**Mitigation** — about half a day, all of it mechanical, and the *sequencing* is the mitigation:

1. **One commit, four files.** `data/wicketwise.db.gz`, `data/LICENSE-ODC-BY-1.0.txt`, the README
   attribution line and the in-database provenance/notice row land **together or not at all**. The
   component in `02-data-sources.md` §5.2(b) may follow; the other three may not.
2. **Make it a CI gate, not a discipline.** `ci.yml` (T1) asserts: if `data/wicketwise.db.gz` exists,
   then the licence file exists, the README contains the notice string, and the database contains the
   notice row. This is three greps and the only reason T7 cannot silently regress.
3. The `provenance` row already carries `url`, `last_modified`, `sha256` and `fetched_at` — expose the
   attribution string in the `/health` payload so it is machine-checkable from outside.
4. If `cricketdata`'s `player_meta` is ever adopted, attribute the package (GPL-3, Hyndman et al.)
   **and** ESPNcricinfo as the metadata's origin, and record the 2025-03-24 snapshot date.

**Owner:** OWNER. **Due:** in the same commit as the artifact; no later than 16 Jan 2027.

---

### T8 — Nobody owns the eval, and P3 needs a judge · launch-blocking

**Steelman.** The ship order implies an ETL owner and a retrieval owner, and with two engineers the
assignment is obvious enough not to need writing down.

**The attack.** Both implied owners are fully loaded on the critical path, and the eval is neither of
their jobs — so it becomes whoever has time, in a week when neither does. Three specific gaps:

1. **No named owner.** The gate that defines launch is the only major workstream with no assignee.
2. **P3 needs a human judge, not a script.** *"An explicit 'not held' scores as **correct**"* is a
   judgement about prose. Who decides whether "I don't have bowling style for this player" is
   abstention and "I couldn't find relevant data" is not? (See E6: it is currently prose, not a
   field.)
3. **K4's own kill criterion requires two annotators.** *"Inter-annotator agreement <90% on 30
   questions → switch to a coverage-capped metric"* **[R]**. The project already adopted the
   coverage-capped metric but **never ran the agreement test**, and a single annotator cannot. The
   product doc budgets *"a part-time statistician"* who does not exist **[R]**.

**Failure scenario.** Week 10. One engineer scores all 80 questions in an afternoon, alone, having
authored 60 of the corpus pairs the system retrieves from. The number is real work and is
unverifiable, and "self-published unflattering accuracy number" — the thing the product doc scores
8/10 as a portfolio artifact — becomes self-published and unaudited.

**Mitigation.**

1. **Name one EVAL owner on 22 Dec.** One line in `plan.json`. Not a role — a person.
2. **Buy the second annotator rather than conscripting the other engineer.** 80 items at the product
   doc's ₹50–150 per golden answer is **₹4,000–12,000** **[M]**; the 183-question variant from T3
   option (b) is ₹9,150–27,450. For the project's single defining metric this is the cheapest money in
   the plan, and the product doc already identifies human verification as *"the right place for the
   money"* **[R]**.
3. **Run K4's agreement test on 30 questions** before scoring the full 80. If agreement is below 90%,
   the scoring rubric is the problem, not the pipeline — and that is far cheaper to learn on 30
   questions than on 80.
4. **The eval owner does not author corpus pairs.** If capacity forbids that, record the conflict in
   the published number's footnote.

**Where it lands.** Item 3 is now a task: **EVAL-10** draws the stratified 30, records both label
sets, raw agreement and Cohen's κ, and fixes any disagreement *before* **EVAL-6** freezes the manifest —
which depends on it, so wave order enforces the ordering this risk asks for. Items 1, 2 and 4 are
**owner actions with no task** (naming a person, releasing ₹4,000–12,000, and protecting that person's
time) and belong in HANDOFF §3's owner list, which this document cannot edit. If the money is refused,
EVAL-10's deliverable is a dated waiver naming G-1's single-lead re-derivation as the substitute: a
recorded trade-off, not a silent one.

**Owner:** OWNER (the assignment). **Due:** **22 Dec 2026** — day one, and it costs nothing.

---

### T9 — The attribute port spends a third of the error budget before the model is called · fast-follow

**Steelman.** The design handled this better than the candidate did: it **refuted** the 469/469 claim
(legacy full names match Cricsheet initial-forms on only 61 of 469), re-scoped to a 461/964 ceiling,
and — most importantly — found by appearance-count audit that **3 of 461 ported rows are wrong**,
including Ankeet Chavan at 2 legacy appearances against 13 rebuilt, which many-to-one collision
detection cannot catch. It then changed the gate to appearance-count comparison. That is the audit
working.

**The attack.** The numbers that survive are still load-bearing against the gate:

| Measurement | Value | Against |
|---|---:|---|
| Ported rows known wrong | **3 of 461 = 0.65%** | a **≤2%** confidently-wrong budget |
| Players with any attribute | **461 of 964 = 47.8%** | fr-7 |
| Delivery-weighted batting-hand coverage, post-2016 | **59.1%** | 41% of modern deliveries |
| Delivery-weighted overall | 77.9% (99.8% pre-2016) | — |

**The identity port alone consumes about a third of the entire error budget before a single LLM call
is made** — and these are the errors we *found*; the audit establishes a floor, not a ceiling, and the
instrument that found them (diffing against the legacy database) **does not exist for 2017–2026**,
which is exactly where coverage is worst.

A wrong handedness is the nastiest error shape in the product: the SQL is right, the row count is
right, the provenance is right, and the answer is wrong, with nothing in the output a user could
inspect. It is the economy bug all over again, one dimension table along.

**Mitigation.**

1. Keep the appearance-count gate (the design's). Add: no ported row for a player whose legacy name
   resolved to a Cricsheet id **already claimed** by a higher-appearance legacy name — this is the
   Ankeet Chavan shape, and 6 known collisions already match it.
2. `attr_source NOT NULL` is already in the schema. **Use it in the answer path**: any matchup result
   that depends on a `legacy-ported` attribute carries that provenance into the formatter.
3. **fr-7 refuses by default.** If the hand or style is `'Unknown'`, say so — do not drop the row and
   do not average over the known subset. ADR-0012's `'Unknown'` row makes this expressible; the
   formatter must actually express it.
4. One P3 gold question on a post-2016 debutant's bowling style, where refusal is the correct answer.

**Why fast-follow and not launch-blocking:** fr-7 is a stretch goal blocked on a user decision
(`player_meta`'s licence, open question 1), so the *coverage* gap does not block launch. The
**refusal behaviour** does, and it is folded into T5's and E6's launch-blocking work.

**Owner:** ETL (the gate) + RET (the refusal). **Due:** 6 Feb 2027.

---

### T10 — Two unbuilt deployment steps · fast-follow

Both are small, both are invisible until the first deploy, and neither appears in the ship order.

**(a) Every ETL commit rebuilds and redeploys production.** `render.yaml`'s `buildFilter` triggers on
`python_backend/**` **[C]**, and the design puts the ETL at `python_backend/etl/build_db.py`. So every
ETL iteration triggers a full Docker rebuild of a LangChain image and a production redeploy, on a free
plan with **500 build minutes/month** and a **~1 minute** wake **[R]**. During the ETL phase that is
dozens of production redeploys for code the web process never imports — which is the design's own
stated property.

*Mitigation:* keep the ETL out of the build trigger — either locate it outside `python_backend/`, or
exclude it via `buildFilter`'s ignore list. Ten minutes. The same argument applies to
`python_backend/tests/**`, which `.dockerignore` already prunes from the *image* but which still
triggers a *rebuild*.

**(b) There is no gunzip step, and the obvious one doubles the data in the image.** The Dockerfile
today does `COPY python_backend /app/python_backend` and nothing else **[C]**; `.dockerignore`'s
allowlist (`*` then `!python_backend`) already admits a new `data/wicketwise.db.gz` without edits
**[C]**, so the artifact arrives — compressed, unusable, with no indexes. A later `RUN gunzip` leaves
the **8.91 MB** gz in the earlier layer beside the **39.53 MB** file, and each `delivery` index adds
2.7–4.8 MB.

*Mitigation:* one `RUN` layer that gunzips, builds the indexes (0.33 s **[M-design]**) and deletes the
gz — the `python:3.12-slim` base has the `sqlite3` module, so no new package is needed. Then extend
the existing `/health` table check to assert the **uncompressed** database exists, so a missing step
fails the Render health check instead of the first user's query.

*Also check:* `db.py:25`'s documented path and the design's `python_backend/data/wicketwise.db.gz`
disagree with today's `python_backend/wicketwise.db`. `WICKETWISE_DB_PATH` covers the runtime; the
*docs* and `/health` must agree too, or rollback (ADR-0009's one-env-var story) silently points at
nothing.

**Owner:** ETL. **Due:** 6 Feb 2027, before the first artifact commit.

---

### T11 — The ablation matrix against a ~200K-token day · track

The design specifies ablations: recall@4, entity-resolution top-1, accuracy with and without the
glossary, hybrid vs dense-only, and k ∈ {2,4,6}. That is **12 configurations**. Measured budget
**[M]**:

| | Chat calls |
|---|---:|
| One eval run (80 q × 2 calls + 20% repair) | **192** |
| Full 12-configuration matrix | **2,304** |

**The 2026-12-18 provider decision makes this worse, and changes its units.** The binding quantity is
no longer requests — it is **tokens**. At the budgeted ~9,700 tokens per question (`01` §6.6):

| Quantity | Value |
|---|---:|
| One eval run, 80 questions | **192 chat calls · ~776K tokens** |
| Full 12-configuration matrix | **2,304 calls · ~9.3 M tokens** |
| Groq's published daily budget | **~200K tokens/day** |
| Days of quota for one run, nothing else running | **~3.9 days** |
| Days of quota for the full matrix | **~47 days** |
| Groq's published per-minute budget | ~8K tokens ⇒ **<1 question/minute**, so one run is ≥80 minutes of wall clock at the floor even with quota to spare |

The old table — "1.54 days at 1,500 requests/day, 9.2 days at 250" — was sensitivity analysis over
Gemini's *request* count, which no longer governs anything. The honest number is worse by an order of
magnitude: **a single eval run is about four days of the token budget**, and the full matrix is a
quarter. Combined with T2 (a leaked key sharing the project) and T1 (no CI, so runs are manual),
"re-run the eval" is not a command and not a half-day — it is a **multi-week** budget line.

**Mitigation, and where each part lands:** (1) cache predictions per `(config, question, corpus
fingerprint)` so a re-run pays only for what changed — with `temperature=0` pinned a cached prediction is
as valid as a fresh one — which is **EVAL-9**, now a task, with a test asserting a second identical run
makes **zero** provider calls; (2) run the full matrix **once** and pin the configuration (**GATE-B**);
(3) order the ablations by expected information — **glossary on/off** and **hybrid vs dense-only** first,
k ∈ {2,4,6} last (**GATE-B** step 3); (4) replace the old "read Gemini's RPM by hand" item with
**measuring Groq's real TPM and the real tokens per question** on the first deploy (`06` LLM-6, and
EVAL-9's own counters) — none of the six provider numbers in `01` §6.8 has ever been measured.

**Why track, not blocking:** one configuration is still affordable if it is *paced* — ~4 days of budget,
or one day if the measured tokens per question come in lower. Only the full matrix is out of reach, and
the matrix is an optimisation. What *is* newly blocking is the pacing itself: without EVAL-9's resume
and cache, a 429 at question 60 of 80 costs the whole run.

---

## 5. Paper Tigers

Each is a concern a reviewer would reasonably raise, with the measurement that defuses it. Documented
so they are not re-litigated and not resourced.

### P1 — "Cold-start embedding spend will burn the free tier" · *partly re-classified*

**Defused, and a repo claim is wrong.** `GoogleGenerativeAIEmbeddings.embed_documents` batches at
`_DEFAULT_BATCH_SIZE = 100` **[M]**. Actual request counts for a cold index build **[M]**:

| Corpus | Documents | Embedding **requests** |
|---|---:|---:|
| `text_to_sql_examples.json` | 58 | **1** |
| `table_selection_examples.json` | 56 | **1** |
| Corpus v2 at 180 pairs | 180 | 2 |
| Corpus v2 at 720 vectors (180 × 4 paraphrases) | 720 | **8** |

So a cold start costs **2 requests today and 8 after corpus v2** — not the *"~111 embedding calls"*
repeated in five places in the tree (`deps.py:12`, `index_store.py:189`, `main.py:546`, `main.py:648`,
`test_api.py:402`) and in `render.yaml`'s security comment **[C]**. The repo is conflating *documents*
with *requests* by a factor of ~55. Fix the comment.

**Re-classified on 2026-12-18 — the arithmetic is unchanged and the denominator collapsed.** This was
filed as a Paper Tiger against an unknown Gemini quota. The decided quota is **~20 requests/day per
model per Cloud project**, so:

| | |
|---|---:|
| Cold-start rebuild after corpus v2 | **8 requests = 40% of a day's quota** |
| Cold starts before the quota is gone | **2 and a half** |
| What triggers a cold start | a 15-minute idle sleep **and** every Render redeploy matching `buildFilter` (T10) |
| Where the dump lives | `INDEX_CACHE_DIR=/tmp/wicketwise-index` — **tmpfs**, so it does not survive the sleep |

Two and a half wakes a day is a *normal* day for a demo, and when the quota is gone an embeddings 429
inside `build_planners()` raises `UpstreamLLMError` and **every analysis endpoint returns 500** — not a
degraded answer (`06` §3, `main.py:558-560`). So the correct reading is split, and both halves are now
scheduled:

- **Still a Paper Tiger:** the *size* of the build. 8 requests is not 111, nobody needs a different
  architecture, and ADR-0007's question-only embedding is what keeps it at 8.
- **No longer paper:** *when* the build runs and what happens when it cannot. Shipping the dump with the
  image so a cold start issues **zero** embedding requests is **mandatory** (**RET-5** here, **LLM-7** in
  `06`), the build-time credential path must be chosen explicitly (Render's `sync: false` secrets are not
  supplied to the build), and the 429 must degrade to the lexical leg rather than 500 (**LLM-3**).

One measured aside that strengthens ADR-0007: if `page_content` were reverted to question+SQL, the same
58 documents would take **7 requests** instead of 1 — because the token-cap path splits on the 3,089-char
SQL bodies **[M]**. Question-only embedding is a 7× cold-start saving as well as a retrieval-quality
decision.

### P2 — "0.1 CPU will kill the hot path"

**Defused for the recommendation; still open for the rejection.** The rollup hot path is **0.88 ms**
against a **2,000 ms** watchdog **[M-design]** — a 227× margin at the assumed 10× penalty, which
survives a **~2,270× penalty**. No plausible value of the unknown threatens Candidate B.

The sharp point: the unmeasured 10× penalty is load-bearing **only for rejecting Candidate A**.
A's most-retrieved shape is 458–491 ms; at 3× that is ~1.4 s (inside the watchdog), at 10× it is
4.6–4.9 s (outside). So closing this unknown can **re-open a rejected alternative but cannot
invalidate the winner**. The design calls it *"the cheapest unknown to close"* — true, but its upside
is limited to revisiting a decision already made on four other grounds. Spend the week on T6's timing
sample instead. (Measuring Render's *memory* is a different question and is Elephant E1.)

### P3 — "Committing the database will bloat the repo"

**Defused with the actual baseline.** GitHub reports `diskUsage` of **9,683 KB ≈ 9.68 MB** across 28
commits **[M]**. One 8.91 MB refresh roughly **doubles** the repository — which sounds alarming and is
not, because the absolute numbers are small:

| Horizon | Repo size | Against |
|---|---:|---|
| Today | 9.68 MB | — |
| After 1 refresh | ~18.6 MB | — |
| 5 years @ 1–2/yr | **~95 MB** | ~10% of GitHub's 1 GB advisory |
| Per file | 8.91 MB | GitHub warns at 50 MB, blocks at 100 MB |

The design's own escalation trigger (move to a Release asset above 100 MB of artifact history) fires
around year 6. ADR-0009 stands; no action.

### P4 — "Phase boundaries differ by season or balls-per-over"

**Defused by direct measurement:** `info,overs = 20` in **1,243 of 1,243** matches and
`info,balls_per_over = 6` in **1,243 of 1,243** **[M]**. No 100-ball games, no scheduled 5-over games,
no per-season variation in the archive. The *scheduled* boundary is genuinely uniform. The *played*
one is not — that is T5, and it is a different risk from this one.

### P5 — "The Cricsheet registry won't cover every player, so the natural key will have holes"

**Defused.** Measured across all 1,243 info files **[M]**:

| Check | Result |
|---|---|
| Distinct registry ids used by a match | **964** |
| Registry ids absent from `people.csv` | **0** |
| Info files with no registry block | **0** |
| `people.csv` rows | 19,065, of which **19,019** carry `key_cricinfo` |
| Distinct registry *name strings* | 967 (→ 964 people, Cricsheet's own collision handling) |
| Squad rows (`info,player`) | 27,909, 22–25 per match |

ADR-0005's natural key is sound and `people.csv` is a superset. **All** the identity risk is on the
*legacy* side (the 461/964 port, T9), not the Cricsheet side. Worth stating because "the external id
will have gaps" is the default worry about any registry key, and here it is measurably zero.

### P6 — "We need a managed vector DB, ANN, or a reranker"

**Defused and already settled** — ~300 documents, brute force at 1.4 ms, the archetype's own anti-gate
firing below a few million documents, and no wheel that fits 512 MB **[M-design]**. Restated here only
so a reviewer meeting the design for the first time does not re-open it. The one thing to keep is the
*trigger*: the design's own ~1,500-vector ceiling, above which a float32 `.npy` matrix (7× smaller,
140–550× faster) earns its rewrite. Corpus v2 at 720 vectors sits at 48% of it — a second paraphrase
pass would cross it.

### P7 — "Scraping would get us better data"

**Defused, and worth answering explicitly** because recursive scraping was named in the initiative.

| Source | Verdict | Reason |
|---|---|---|
| Cricsheet | **unnecessary** | One 6.86 MB zip replaces ~2,487 requests for the same bytes. Measured: the combined and per-match delivery files are content-identical — same sorted SHA-256, 295,732 rows each **[M-design]** |
| ESPNcricinfo | **prohibited and blocked** | Terms bar automated extraction expressly including for developing an AI tool; the edge 403s even on `robots.txt` **[M-design]** |
| iplt20.com | **prohibited by terms** | Permissive `robots.txt` notwithstanding — robots.txt is not a licence |
| Kaggle | **gated** | Crawling means evading auth |
| Wikipedia | **disproportionate** | ~60 rename facts, hand-curated and reviewable |

The *only* thing scraping would buy is handedness and bowling style — T9 — and a no-scrape route
exists (`cricketdata`'s `player_meta`, 16,101 × 11, snapshot 2025-03-24, zero requests to ESPN),
blocked on a licence decision rather than on capability. Scraping would not make the data better; it
would make the licence worse.

---

## 6. Elephants

Not known to be problems. Not discussed enough to know. Each gets an investigation, not a mitigation.

### E1 — Nothing has ever been measured on Render. Not once.

The design states this in its own "not established" section, and it deserves to be the loudest item
here rather than a footnote. **No deployment exists.** Every memory number in `nfr-3` — the
189–310 MB range, the 20 MB index, the 15–30 MB tmpfs dump charged twice while loading — is modelled,
and the research note says plainly that *"LangChain + google-genai import alone is usually
250–400 MB"* **[R]**, which is the whole box before any WicketWise code runs.

**Why it is an elephant and not a tiger:** it may be entirely fine. Nobody knows, and the plan's
structure means nobody finds out until week 5, when the artifact triples in size.

**Investigation — one hour, today.** Deploy `HEAD` unchanged to Render free; hit `/health`; run one
query path; read the dashboard's memory graph. That gives a *real* baseline with the current 12.79 MB
database and the 114-document index, against which the design's deltas (+26.7 MB database, +720
vectors, +indexes) can be added with arithmetic instead of estimates.

**What it decides.** If steady-state RSS with today's artifacts already exceeds ~330 MB, Candidate B
does not fit the host, and the platform question (E2) becomes launch-blocking rather than tidy. The
first lever the plan names is lowering `embedding_dimensions` below 768 **[R]** — which changes
retrieval quality, so it is an eval decision, not a config tweak, and it needs to be known *before*
the gold set is frozen.

### E2 — The plan of record says Cloud Run; the thing that exists says Render

`plan.json` names **Google Cloud Run (1 GiB) primary, Fly.io fallback**, and says Render is a
*"fallback; **OOM risk** at 512 MB"* **[R]**. The committed `render.yaml` says Render free, deliberately
**[C]**. `DESIGN.md` reasons entirely about 512 MB / 0.1 CPU. The host changed and nobody wrote down
that it changed, why, or who decided.

The likely reason is in plan.json risk 8: *"Cloud Run requires a billing account (card on file) even
for the free tier"* **[R]** — a genuine constraint and a reasonable decision. But it is an undocumented
one, and it silently converted "OOM risk, accepted as a fallback" into "the production architecture."

**Investigation:** one ADR — *"Render free is the host; 512 MB and 0.1 CPU are accepted constraints;
the escalation trigger is X"* — written by whoever actually decided, with the card question answered
explicitly. Fifteen minutes, and it makes E1's result actionable instead of merely interesting.

### E3 — Who verifies the cricket?

The design's founding evidence is that the corpus got **cricket** wrong — not SQL, not schema:
economy understated 5.6–11.2%, bowling average 10.7–20.5%, run-outs credited to the bowler. The fix is
a typed semantic layer whose definitions are authored by the same two engineers, reviewed by the same
two engineers, and tested against a gold set written by the same two engineers.

The three wrong attribute rows were caught **only because a legacy database happened to exist to diff
against**. For 2017–2026 — 666 matches, 54% of the archive — there is no such instrument. The product
doc budgets a part-time statistician; no such person is in the plan **[R]**.

**Investigation:** find **one** cricket-domain reviewer for the ~30-entry glossary — the metric
definitions, denominators and qualification floors — for roughly a day of their time, **before** 150
pairs are authored against it. The glossary is the smallest, highest-leverage artifact in the plan:
~2,400 tokens, stuffed into every prompt, and every pair and every gold answer inherits it. Getting a
denominator reviewed at the glossary stage costs a day; discovering it at the gold-set stage costs the
corpus.

### E4 — `schema_version` "refuse to serve" has no runbook

Two design properties interact and nobody has traced the interaction. The process *"refuses to serve a
database whose expected tables are absent or whose version disagrees with the corpus"*, and the corpus
carries a `schema_version` a rolled-back binary refuses. Both are correct. But the host **sleeps every
15 minutes and wakes in ~1 minute**, so a version mismatch means the container wakes, refuses, and
fails its health check — and the remedy (an env var plus a redeploy) is slower than the failure.

The rollback story (ADR-0009, one env var) is genuinely good: nothing is migrated in place, no user
writes either file, so the rollback that usually fails cannot happen here. The gap is **detection and
sequencing**, not capability.

**Investigation:** write the three-line runbook (symptom → the two versions `/health` reports → the env
var to set), and a test asserting the refusal message **names both versions it compared**. A refusal
that says "schema version mismatch" without the two numbers costs a deploy cycle to diagnose on a box
that takes a minute to wake.

### E5 — Nothing defines what makes an eval run *official*

With no CI (T1), one key (T2), no named owner (T8) and a gate whose form is unsettled (T3), the
published accuracy number will be produced by a person, on a laptop, once. There is no stated rule
about which run counts, what configuration it used, or where its output lives.

**Investigation — decide now, in one line:** the official number comes from the `workflow_dispatch`
run of `eval.yml`, at a recorded commit, with the run URL in the README beside the number. That is the
difference between "self-published unflattering accuracy number" (the project's best asset, 8/10 as a
portfolio artifact **[R]**) and "a number somebody remembers running."

### E6 — "Correct or silent" has no product surface

`fr-4` requires the system to state when an attribute is not held. P3 scores an explicit "not held" as
**correct**. The stated values are *"correct or silent"*. But `result_formatting.py` emits **prose**,
and there is no abstention field anywhere in `schemas.py` or the frontend **[C]**.

So abstention is currently a *sentence*, which means: a human scorer must judge whether prose counts
(T8), the frontend renders a refusal as an ordinary answer, and 20 of 80 gold questions are scored on
a string.

**Investigation:** define the abstention contract as **structure, not prose** — a field (e.g.
`answer_kind: answered | not_held | no_rows`, with the reason) — **before** P3's 20 questions are
written. Otherwise P3 scores prose, inter-annotator agreement (K4) will be poor for a reason that has
nothing to do with the pipeline, and the frontend cannot distinguish "no data" from "no answer". This
likely has a frontend component too; `docs/planning/05-frontend-ux-and-navigation.md` owns the empty
and error states that would render it.

### E7 — ADR-0012's `'Unknown'`-not-NULL rule is scoped to the wrong table

ADR-0012 — *"missing player attributes are an 'Unknown' lookup row, never NULL"* — is well-argued, with
a measured prospective case (at 503 unknown players an `INNER JOIN` would silently delete half the
population). But it is scoped to **`player`**, and the **`match`** dimension is sparser. Measured key
frequencies across the 1,243 info files **[M]**:

| `info` key | Present | Absent | What absence means |
|---|---:|---:|---|
| `winner` | 1,218 | **25** | no result / tie decided by other means (`outcome` appears in exactly 25) |
| `match_number` | 1,169 | **74** | playoffs are named, not numbered |
| `player_of_match` | 1,234 | 9 | abandoned matches |
| `target_runs` / `target_overs` | 1,237 | 6 | — |
| `winner_wickets` / `winner_runs` | 660 / 558 | — | sum to exactly 1,218 — consistent with `winner` |
| `method` (D/L) | 23 | 1,220 | → T5 |
| `super_over` | 34 | — | — |
| `eliminator` | 16 | — | — |

The design's own `match` DDL already marks `winner_id` `/*NULLABLE*/`. So the exact failure ADR-0012
exists to prevent — *"attribute gaps answered as 0"* — is live in the match dimension for 25 no-result
matches and 74 unnumbered ones, and "how many matches did team X lose" has a 25-match answer gap that
no coverage note mentions.

**Investigation:** decide whether ADR-0012 generalises. Either extend the `'Unknown'` row convention to
`result_kind` / `win_by` / `match_number`, or write down explicitly why `match` is different and add a
coverage note (*"25 matches have no result"*) to the stuffed coverage block, which costs a handful of
tokens and reaches every prompt. Whichever — decide it before the rollups are built, because
`agg_innings_total` aggregates over these rows.

---

## 7. Action plan — launch-blocking Tigers

Every row names the **task id** that lands the mitigation, or says *owner action* where no task can.
03 §5.4 holds the same mapping, generated from the same task list.

| # | Risk, in one line | Mitigation | Lands in (task id) | Owner | Due |
|---|---|---|---|---|---|
| **T8** | Nobody owns the eval | Name one EVAL owner; budget ₹4,000–12,000 for a second annotator; run K4's 30-question agreement test | **EVAL-10** (the test; `EVAL-6` depends on it) · **owner action** (the name, the money, the protected time) | OWNER | **22 Dec** |
| **T2** | Leaked keys, public repo, open endpoint | Rotate · restrict to the Generative Language API · usage alert · blank-secret becomes a hard refusal · per-IP limit · secret scanner in CI | **owner action** (rotation, restriction, alert) · **CI-1** (the `AIzaSy` guard) | OWNER | **23 Dec** |
| **T6** | Corpus v2 is the schedule | Author and **time** 10 pairs end to end; publish the hours; decide staged (40) vs big-bang (120–180) | **COR-3** (five pairs + the measured cost per pair, with a lead go/no-go before the other 23 shards) | RET | **29 Dec** (timing) · 9 Jan (decision) |
| **T1** | Gates have nowhere to run, eval has no key | `ci.yml` (no key, 8 gates) + `eval.yml` (`workflow_dispatch`, key-gated) | **CI-1** · **CI-2** · **CI-3** · **EVAL-9** (the key-gated runner `eval.yml` invokes) · **G-0** (the owner's first push) | OWNER + ETL | **2 Jan** |
| **T3** | ≤2% is unmeasurable at n=80 | Option (a): publish the observed count with its exact 95% upper bound; print CIs beside every number | **EVAL-1** (the scorer) · **EVAL-6** (README) · **GATE-B** + M7's exit criterion · mirrored in `01` nfr-1 and `00` KR1 | EVAL | **9 Jan** |
| **T7** | ODC-By §4.2 specified, undone, repo public | Artifact + licence text + README notice + in-DB row in **one commit**; a grep asserts every carrier; `/health` exposes the notice | **DB-1** (licence text + provenance row) · **DOC-4** (README notice + the 02 §9 grep) · **DB-6** (the UI notice and its `<footer>`) · **G-3** (the four-carrier check once every carrier exists) | OWNER | **16 Jan** |
| **T4** | P2's gold rows are unfrozen or circular | Independent reader over `all_matches.csv`, written by the non-ETL engineer; literal gold values; blocking diff | **EVAL-5** (authored behind the frozen DDL) · **EVAL-7** (fills the rows post-swap) · **G-1** (the lead's independent re-derivation) | EVAL | **16 Jan** |
| **T5** | `phase` wrong for reduced-overs innings | `innings.is_reduced` + balls/overs bowled · fifth validation check · glossary wording · D/L gold question · the two extra ETL traps | **ETL-3** (the columns, before ETL-11's rollups) · **ETL-12** (the fifth axis) · **CI-3** (it reaches CI) · **PRM-2** (glossary wording) · **COR-EDG-1** (the D/L gold question) | ETL | **23 Jan** |

Fast-follow (within 30 days of launch): **T9** attribute error budget and refusal behaviour
(**ETL-9**, **PRM-4**, **PRM-6**) · **T10** build trigger and gunzip layer (**DB-2**, **DB-4**) ·
**P1**'s timing half, the prebuilt index dump (**RET-5**, `06` **LLM-7**). Track: **T11** ablation
budget (**EVAL-9**'s cache, **GATE-B**'s ordering).

**Three mitigations have no task and cannot get one here**, and they are named rather than implied: key
rotation and restriction (T2), naming and funding the eval annotator (T8), and the `/health` ping on page
load that NFR-8 requires (03 §10 D-7 — `05` owns `src/`). The first two are HANDOFF §3 owner actions; the
third needs `05`'s owner to accept it.

**Sequencing note.** Six of the eight land in the first three weeks and five of them cost under a day
each. The expensive ones — T5 and T6 — are expensive because they are *the work*, not because they are
hard to decide. T8, T2, T1 and T3 are all cheap and all gate everything downstream, which is why they
are first.

**Dependencies the ship order does not state:**

- T3 **before** T4 (option (b) changes what gets authored) **before** the gold set freeze.
- E6 **before** P3's questions are written (abstention must be a field before it is scored).
- E3 **before** T6's pairs are authored (the glossary is reviewed before 150 pairs inherit it).
- E1 **before** `embedding_dimensions` is treated as a free lever.
- T5's schema additions **before** the rollups are built (they roll up by phase) — encoded as
  ETL-3 → ETL-11 in the task graph.
- T8's agreement test **before** the gold-set freeze — encoded as EVAL-10 → EVAL-6.
- EVAL-9 (the prediction runner) **before** G-4 and GATE-B, which score the file it writes.

---

## 8. Red-team ranking — what to test this week

Ranked by (impact if wrong) × (likelihood wrong) × (cheapness to test). The top of this list is the
whole point of the exercise.

| Rank | Test | Cost | Fails if | Kill criterion |
|---:|---|---|---|---|
| **1** | **Author and time 10 corpus pairs end to end**, full checklist including paraphrases and row-count assertions | **1 day** | the mean is above ~1.5 h | >1.5 h → stage at 40 pairs. >2.5 h → the design's own trigger fires: corpus against the existing schema instead |
| **2** | **Rotate the keys; close the open endpoint** | **1 h** | — (no uncertainty; it is undone work) | none — it is an hour gating ten weeks |
| **3** | **Deploy `HEAD` unchanged to Render and read the memory graph** | **1 h** | steady-state RSS exceeds ~330 MB *with today's* 12.79 MB database | >330 MB today → the host, not the schema, is the binding constraint; re-open E2 before week 2 |
| **4** | **Restate the accuracy gate in a measurable form** | **1 h** (the statistics are in §T3) | — (already established) | if the 2% claim is kept on n=80, the published number is not defensible |
| **5** | **Hand-compute 3 P2 gold answers with an independent reader** | **½ day** | one answer takes >90 min | >90 min → cut P2 to 10 questions and widen P1 |
| 6 | **Measure Groq's real TPM and the real tokens per question** on the first deploy (`06` LLM-6 + EVAL-9's counters). *The old row here — "read the Gemini RPM/RPD from the AI Studio console by hand" — is struck: the 2026-12-18 decision moved chat to Groq, so that number no longer governs anything, and the one that does cannot be read from a console* | **1 deploy** | measured tokens/question materially above ~9,700, or TPM materially below ~8,000 | below budget → the stuffed block shrinks again (PRM-7), `RAG_K` drops, and the published questions/day ceiling falls; the ablation matrix becomes a one-configuration run either way |
| 7 | Recruit one cricket reviewer for the glossary (E3) | ½ day of theirs | nobody is available | ship the glossary with every denominator shown in the UI, so users can audit what we could not |

Notice what is **not** on this list: measuring the 0.1-CPU penalty. The design calls it *"the cheapest
unknown to close"*, and it is — but closing it can only re-open a rejected alternative (P2). Rank 3
measures Render's **memory**, which can invalidate the winner. Those are different experiments on the
same box, and only one of them is on the critical path.

---

## 9. The failures that did not happen

Stated because teams spend real weeks on these, and this plan should not.

- Retrieval quality collapsing. The measured defect was never a retrieval miss — it was a *retrieved
  example whose SQL computes the wrong number*. Moving facts into the retriever would not have
  prevented a single observed error.
- Running out of SQL performance. 0.88 ms against 2,000 ms.
- Concurrency. 0.0035 avg / 0.035 peak QPS against ~1,000 QPS from one SQLite node: 28,800× headroom.
- Needing a vector database, an ANN index, a reranker, HyDE or multi-query at ~300 documents.
- The Cricsheet registry having gaps: **0 of 964** ids missing from `people.csv` **[M]**.
- Repository bloat: ~95 MB over five years against a 1 GB advisory.
- Cold-start embedding spend: **2 requests**, not 111 **[M]**.

---

## 10. What is well-reasoned

A red-team that manufactures doubt is worthless. Stated plainly: **the core thesis is supported by the
only measured defect in the project.** Seven of 58 examples carry a bowler template that understates
economy by 5.6–11.2% and bowling average by 10.7–20.5%, executed against the *shipped* database so the
error is attributable to the corpus alone; 27 of 58 are four templates; `rag_k=4` keeps returning that
group **[M-design]**. Putting each denominator into a typed `NOT NULL` column makes that class
unexpressible. That argument is sound, it is evidenced rather than asserted, and nothing in this
document attacks it.

Specifically holding up:

- **The combined-CSV / per-match-info split** (ADR-0002). Settled by measurement, not taste: identical
  sorted SHA-256 for deliveries; `all_matches.csv` carries no metadata and there is no consolidated
  equivalent; the 964 ids and 36 venues exist only in the info files. I re-verified the registry side
  independently and it holds exactly **[M]**.
- **Question-only embedding** (ADR-0007). The reasoning (97% of each embedded string was near-identical
  CTE boilerplate, so cosine ranked by SQL shape) is the sharpest retrieval insight in the codebase,
  and it turns out to be a 7× cold-start cost saving as well **[M]**.
- **Deliveries never embedded** (ADR-0008). *"There is no k for which nearest-neighbour search equals
  `GROUP BY`"* is the right frame, and the 908 MB / ~32.5 s numbers make it unarguable.
- **Materialised rollups over views** (ADR-0004). 116.9 ms vs 0.88 ms. A view costs 0 bytes and 0 speed
  and breaches the watchdog at 10×.
- **Not widening the SQL guard** (ADR-0010), with FTS5 in a separate file behind a separate
  connection. Refusing to loosen a security boundary for a retrieval convenience is the right instinct,
  and the finding that a bare multi-term `MATCH` is an implicit AND returning **silent zero recall**
  is the kind of defect that normally ships.
- **Parity as a regression detector, not an acceptance gate** (ADR-0011). The accepted-conflicts
  section resolving compatibility-vs-accuracy in favour of accuracy — *"ts-010's 7.04 economy is
  legacy-identical and 7.4% wrong"* — is the single best-reasoned paragraph in the design.
- **Refuting its own winner's 469/469 claim** and re-scoping to 461/964 with a *new validation rule*
  derived from the false attribution that collision detection could not catch. A design run that
  publishes its own failed checks is doing the job.
- **The whole-schema measurement.** 981 tok for 14 tables against 983 tok for today's 5-table selection
  is a genuinely counter-intuitive result that overturns a stage, measured through the repo's own
  renderer rather than estimated.

---

## 11. What I could not assess

- **Anything about Render's real behaviour** — memory, CPU penalty, wake time, build minutes. No
  deployment exists (E1). The 10× penalty is an assumption and the design says so.
- **Every published provider limit, on both providers.** Groq's ~8K tokens/min, ~200K tokens/day and
  ~1,000 requests/day, and Gemini's ~20 requests/day/model/project, are **vendor-doc figures carried from
  the provider research — not one of them has been measured here**, because no valid key exists. Every
  token-budget number in §T11, in `01` §6.6 and §6.8, and in PRM-5's CI ceiling inherits that caveat.
  (The old form of this bullet — "the Gemini rate-limit page 403s automated clients" — is closed by the
  2026-12-18 decision rather than by measurement: Gemini is no longer the chat budget. What replaced it
  is not readable from a console at all; it needs one deploy, `06` LLM-6.)
- **Whether the economy/average error generalises past the three bowlers measured.** Three is enough to
  establish it is systematic, not enough to size it.
- **The accuracy *outcome*.** No key exists, so no end-to-end answer has ever been produced by this
  codebase. The 43% baseline is unreproducible; the first honest number could be worse, and PROD-10's
  stop trigger (plateau below 75% after six focused weeks) may fire.
- **Whether 120–180 pairs is the right size at all.** Nobody has measured the accuracy/pairs curve;
  §8 rank 1 measures the *cost* per pair, not the *value*.
- **`player_meta`'s licence** (the design's open question 1) — a user decision, blocking fr-7 and
  nothing else.
- **Legal exposure.** Everything in §T7 is the licence text as read, not legal advice. PROD-8's note
  that the licence may not reach the underlying *facts* as distinct from the compilation is unresolved
  and unresolvable here.

---

## 12. Revisit

Per the pre-mortem skill: revisit **2–3 weeks before launch** — **w/c 8 Feb 2027** on the 1 Mar target
— and check only that the eight launch-blocking mitigations in §7 actually landed, re-running §8's
cheap tests rather than re-arguing the classifications.

Two interim checkpoints, because both are reversals rather than slips:

| Date | Check | If it fails |
|---|---|---|
| **5 Jan** | T6's ten-pair timing is published, and the staged-vs-big-bang decision is made | Treat the 10-week estimate as void and re-plan from the measured rate |
| **26 Jan** | `ci.yml` green, keys rotated, gate restated, P2's independence proven on 3 answers | The eval is not going to be credible; descope to a published *methodology* plus P1-only numbers rather than a headline accuracy claim |

**One elephant to raise out loud at the revisit**, since elephants only surface when people can raise
them without their name attached: *is the honest answer to open question 5 "ship the narrow slice"?*
Unclamp the coverage window, swap the database, patch the existing corpus, publish P2's unarguable
0% → N% — and defer corpus v2 entirely. That is two of the nine ship-order steps, it carries almost
none of §4's launch-blocking risk, and it delivers the thing the initiative actually asked for:
**2008–2026 ball-by-ball data, answerable.** Corpus v2 is what makes the answers *good*; the database
swap is what makes them *exist*. Nothing in the plan requires them to ship together, and §T6's
arithmetic is the reason to ask whether they should.

---

## Appendix — spikes behind the [M] numbers

Throwaway, measurement-only, under `/tmp/wicketwise-spike/premortem/`. Labelled as spikes; nothing
installed, nothing re-downloaded, no network call, no Gemini call (no key exists), no tracked file
touched. All read the already-extracted archive **by path** and run under `python -I`.

| Spike | Establishes |
|---|---|
| `spike_embed_batches.py` | Cold-build embedding **requests**: 1 + 1 today, 8 at 720 vectors; 7 if question+SQL were embedded (P1) |
| `spike_eval_power.py` | Clopper-Pearson intervals; n=183 / n=277 thresholds; the 85%/75% CI overlap; the 2,304-call ablation budget (T3, T11) |
| `spike_corpus_rewrite.py` | 58/58 legacy-bound, 354 table tokens, 35 distinct bodies, 27 in the top 4, zero `LIMIT`/window/`LIKE`/`strftime`; authoring-hours table (T6) |
| `spike_registry_gap.py` | 964 ids, 0 missing from `people.csv`, 0 files without a registry block, 27,909 squad rows, 1,245 slash-dates / 0 ISO, 19 season labels, 74 matches in 2026 (P5) |
| `spike_date_version.py` | 2 matches with two `date` rows; `version,2.4.0` is the file's first row; 31 distinct `info` keys with frequencies (T5, E7) |
| `spike_phase_validity.py` | `overs=20` and `balls_per_over=6` in 1,243/1,243; 158 of 2,514 innings never reach over 16 (P4, T5) |
| `spike_dl_phase.py` | 23 D/L matches, 34 of 46 innings under 20 overs, 2,653 deliveries (0.90%), six innings where overs 1–6 are 100% of the innings (T5) |

Repository facts read directly from the working tree at `f977f47`: no `.github/`; no root `LICENSE*`;
`sql_timeout_ms=2000`, `rag_k=4`, `embedding_dimensions=768`; 58 + 56 corpus examples; 271 test
functions in 11 files, all mocking the LLM at the DI seam; `render.yaml` free plan, Singapore,
`MAX_CONCURRENT_PIPELINES=2`, `INDEX_CACHE_DIR=/tmp/wicketwise-index`; `.dockerignore` allowlist
(`*` then `!python_backend`); `python_backend/wicketwise.db` = 12,791,808 bytes. GitHub reports the
repository **PUBLIC** with `diskUsage` 9,683 KB across 28 commits.
