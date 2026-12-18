# 02 — Data Sources: Evaluation and Acquisition Policy

Status: **plan only.** Nothing is implemented by this document. No tracked file is modified, nothing
is downloaded, and no ETL code is written. It finalises *which sources WicketWise is allowed to
read, through which channel, under which licence, and with which attribution shipped* — the policy
that `docs/design/data-and-rag/DESIGN.md` assumes and that ADR-0001, ADR-0002 and ADR-0009 record.

Branch: `refactor/coding-practices` · Date: 2026-12-18 · Upstream research:
`docs/research/data-sources-2026-12.md`, `docs/research/data-profile-2026-12.md` · Design of record:
`docs/design/data-and-rag/DESIGN.md` · Product risks: `docs/product-analysis.md` (K1, K4, K7).

**Scope.** Source selection, acquisition channel, licence, attribution, provenance, refresh policy,
and the decisions the user owns. **Non-goals** (covered elsewhere, not repeated here): the star
schema and ETL stage mechanics (DESIGN.md §"How exactly does the database get built?" and §Schema),
the retrieval corpus (DESIGN.md §3, ADR-0007/0008), the accuracy gate (DESIGN.md §Evaluation), and
frontend work (`docs/planning/05-frontend-ux-and-navigation.md`).

### Evidence markers

| Marker | Meaning |
|---|---|
| **[M]** | Measured **today, 2026-12-18**, against the already-downloaded archive. Command-reproducible. |
| **[M-prior]** | Measured during research (2026-12-17); reproducible from the same local files. |
| **[FETCHED]** | Retrieved verbatim from the official URL on 2026-12-17. Quotes are exact. |
| **[SOURCE-READ]** | Read from published source code via the GitHub API, not from a live service. |
| **[UNVERIFIED]** | Could not be checked. Flagged, never assumed. |

Two research constraints carried forward into the policy, because they *are* findings: no
user-agent was spoofed (a `403` was reported, not worked around), and **no request was ever made to
an ESPN data endpoint** after its terms were read. The ESPN field inventory was obtained by reading
the `cricketdata` package source instead — weaker evidence than a probe, and marked as such.

---

## 1. The policy in one page

| Source | Channel we are allowed to use | Verdict | Blocking reason |
|---|---|---|---|
| **Cricsheet** | `GET https://cricsheet.org/downloads/ipl_csv2.zip` + `GET /register/people.csv` | **PRIMARY — single source of truth** for match and ball-by-ball facts | None. ODC-By 1.0, `robots.txt`-allowed, no auth |
| **`cricketdata` (R)** | Static `player_meta.rda` from the CRAN 0.3.0 tarball or GitHub raw, read **at build time only** | **Conditionally approved — blocked on one user decision** | Data is ESPN-derived; the package author declines to relicense it |
| **Kaggle** | — | **Not used** for new data | Needs a per-user token, is a repackage of Cricsheet, per-dataset licence unverifiable from here |
| **ESPNcricinfo / Statsguru** | — | **Prohibited** | Terms bar automated extraction *expressly including* for developing an AI tool; edge returns 403 even for `robots.txt` |
| **iplt20.com (BCCI)** | — | **Prohibited** | "personal use" only, no derivative works — despite a permissive `robots.txt` |
| **Wikipedia** | Hand-transcribed **facts** into two reviewed CSVs | **Facts only, never crawled** | ~60 facts; a crawler is disproportionate and the ToU bars abusive automation |

**Three rules that follow and apply to every future change:**

1. **Bulk or official channel, never a recursive crawl.** Not primarily a legal rule — for Cricsheet
   it is simply worse engineering, by a measured **7.20× in bytes and 2,486× in requests** (§4.1).
2. **`robots.txt` is a crawling convention, not a licence.** iplt20.com would *let* us crawl and the
   terms still forbid the use. Where robots and terms disagree, **obey the stricter**.
3. **Attribution is a shipped artifact, not an intention.** §5.2 gives the exact strings; §5.3 gives
   the exact files. ODC-By imposes **two different obligations** depending on whether we publish
   *answers* or *the database* — and this design does both (§5.1).

---

## 2. Comparison table

| | **Cricsheet** | **Kaggle** | **cricketdata (R)** | **ESPNcricinfo** | **iplt20.com** | **Wikipedia** |
|---|---|---|---|---|---|---|
| **IPL coverage** | 1,243 matches · 295,732 deliveries · 2008-04-18 → 2026-05-31 · 19 seasons **[M-prior]** | repackages of the left column **[UNVERIFIED]** | wraps Cricsheet + ESPN metadata | complete (the origin) | current + recent seasons | narrative only |
| **Ball-by-ball** | Yes — 27 columns | Yes (derived) | Yes (via Cricsheet) | Yes (commentary) | Partial | No |
| **Player attributes** (hand / style / DOB / country) | **No** — names + ids only **[M-prior]** | varies **[UNVERIFIED]** | **Yes** — 16,101 × 11, bundled **[SOURCE-READ]** | Yes (the origin) | Partial | Partial prose |
| **Team / venue history** | as-recorded: 19 team strings, 60 venue strings **[M-prior]** | inherited | inherited | Yes | current only | **Yes (facts)** |
| **Access** | static HTTPS zip, no auth | **API token required** **[SOURCE-READ]** | CRAN tarball / GitHub raw | **blocked (403)** | web only | API / dumps |
| **Format** | CSV + JSON + YAML + XML | CSV | `.rda` (R binary) | HTML / JSON | HTML | wikitext |
| **Freshness** | best-effort; `Last-Modified` served; IPL zip 2026-11-03 **[FETCHED]** | author-dependent | **frozen snapshot, 2025-03-24** | live | live | live |
| **Licence** | **ODC-By 1.0** (CC BY 4.0 for XML) | per-dataset, uploader-set | GPL-3 **code**; the *data* is ESPN's | personal, noncommercial | personal use only | CC BY-SA 4.0 / GFDL |
| **robots.txt** | `Allow: /`, `Disallow: /data/` — our paths allowed **[FETCHED]** | **[UNVERIFIED]** (403 + corporate proxy) | n/a | **403 on `robots.txt` itself** **[FETCHED]** | `Allow: /`, `/api/` blocked **[FETCHED]** | allowed, rate-warned **[FETCHED]** |
| **Terms on automation** | silent; bulk download *is* the intended use | token-gated | "respect the terms of use for each website" | **prohibited, incl. "any AI Tool"** | no derivative works | no abusive automation |
| **Derived from?** | primary (hand-curated from scorecards) | **yes — usually Cricsheet** | yes — Cricsheet + ESPN | primary | primary | secondary |
| **Verdict** | **PRIMARY** | **Not used** | **Conditional, user decision** | **Prohibited** | **Prohibited** | **Facts only** |

The table collapses to one sentence: **exactly one source gives complete, current, bulk-downloadable
IPL ball-by-ball data under a licence that permits derivative works, and it is free.** Every other
row is either a worse copy of it, a licence problem, or a 60-row fact lookup.

---

## 3. Source verdicts and the evidence that decides each

### 3.1 Cricsheet — PRIMARY (ADR-0001)

Stephen Rushe's hand-curated archive. It wins on every axis that matters and loses on none.

What the archive on disk actually contains **[M]** — `data/work/cricsheet/extract/`, 2,489 entries:

| Component | Count | Bytes |
|---|---|---|
| `all_matches.csv` (combined deliveries) | 1 file, 295,733 lines = 295,732 deliveries + 1 header | 45,512,585 |
| Per-match ball-by-ball `<id>.csv` | 1,243 | 45,864,071 |
| Per-match `<id>_info.csv` | 1,243 | 3,476,627 |
| `README.txt` | 1 | 108,855 |
| `LICENSE.txt` (ODC-By 1.0, full text) | 1 | 19,977 |
| **Total uncompressed** | **2,489** | **94,982,115** |
| **Downloaded as** | 1 zip | **6,856,404** (13.85×) |

This is **3.6× the match count** of the shipped `python_backend/wicketwise.db` (577 matches, ending
2016-05-29) and adds ten seasons.

**Why it is the source of truth, not a convenience:** `match_id` is the Cricinfo match id, which makes
rows cross-referenceable *without being extracted from* ESPN's database; `registry,people` rows give
a stable id per person, so `striker` stops being a fragile string; and `version,2.4.0` in every info
file gives the ETL a schema version to assert on. The format README is candid that the CSV layout
evolved from community feedback — a maintained project, with the flip side that **CSV is
self-declared "an experiment"** and JSON/YAML are canonical. DESIGN.md absorbs that by keeping the
parser behind one interface so `ipl_json.zip` is a swap, not a rewrite.

**The one thing it does not have** **[M-prior]**: `people.csv` carries 19,065 rows with
`identifier, name, unique_name` + 19 external-id columns and **no batting hand, bowling style, date
of birth, country, or playing role**. That is risk **K1**, confirmed by measurement rather than
assumed. The join path out is nonetheless complete — **all 964 IPL registry identifiers carry a
`key_cricinfo`** (19,019 of 19,065 rows overall, 99.8%). Only the *destination* dataset is in
question, and that is §3.2.

### 3.2 `cricketdata` (R package) — conditionally approved, blocked on a user decision

The only no-scrape route to handedness and bowling style, and therefore the only way K1 closes.

Verified facts **[SOURCE-READ]** / **[FETCHED]**: CRAN `cricketdata` **0.3.0, published 2025-03-25**,
licence **GPL-3**, maintainer Rob Hyndman (Monash); GitHub `robjhyndman/cricketdata` last pushed
2026-11-21. `data/player_meta.rda` (471,381 B) is documented as "A data frame with 16101 rows and 11
variables", source `https://www.espncricinfo.com`, "as at 24 March 2025".

Three properties make it usable and one makes it a decision:

- **It is a static file, not a live call.** Reading the bundled `.rda` costs **zero requests to
  ESPN**. `fetch_player_meta()` *does* call `http://core.espnuk.org/v2/sports/cricket/athletes/<id>`
  — **we never call that function and never call that host.**
- **It is build-time only.** Neither R nor `pyreadr` is installed **[M-prior]**; `pyreadr` would be a
  build-only dependency, or the `.rda` is converted to CSV once and vendored with provenance
  recorded. Nothing about `.rda` touches the 512 MB Render runtime, which only opens a pre-built
  SQLite file.
- **The join path is published and should be copied, not rediscovered** **[SOURCE-READ]**:
  `update_player_meta()` joins Cricsheet `identifier` ↔ `key_cricinfo` ↔ ESPN athlete id, with
  `key_cricinfo_2` as the fallback for players holding two ESPN profiles.
- **It is frozen at 2025-03-24 while our matches run to 2026-05-31.** IPL 2025 (post-March) and all
  IPL 2026 debutants are absent. The join succeeds structurally and returns nothing — which is
  exactly why ADR-0012 makes the attribute an **`'Unknown'` lookup row, never NULL**. Whether GitHub
  `master` ships a refreshed snapshot is **[UNVERIFIED]**; `NEWS.md` lists no development-version
  entries, so assume not.

**The decision.** GPL-3 covers the R *code*, not the data. The package README says, verbatim
**[FETCHED]**:

> Please respect the terms of use for each website: ESPNCricinfo, Cricsheet.

That is the maintainer explicitly declining to relicense ESPN's data. Combined with §3.4, publishing
an ESPN-derived attribute table from a **public** repository is legally unsettled. Consuming a
CRAN-published academic dataset is materially different from scraping ESPN ourselves — we are not
the extracting party — but it is not the clean ODC-By grant Cricsheet gives. **This is the user's
call, not the planner's** (§7, item 1). DESIGN.md scopes the consequence precisely: the legacy port
reaches a ceiling of **461 of 964 players**, leaving batting-hand coverage at **77.9%
delivery-weighted overall — 99.8% pre-2016, 59.1% post-2016**, so **41% of modern deliveries have no
handedness** without this source.

### 3.3 Kaggle — not used, and no token is required

Honest reporting first: **every attempt to reach Kaggle from this network failed.** `robots.txt`,
`/terms` and a representative dataset page returned **HTTP 403** to the sandboxed fetcher, and `curl`
with an honest user-agent was intercepted by the corporate **Zscaler** proxy, which returned its own
block page rather than Kaggle content. **Therefore no claim about any specific Kaggle dataset's
licence, row count or freshness is verified here, and none is asserted.**

What *is* verified **[SOURCE-READ]**, from `Kaggle/kaggle-cli` (Apache-2.0, last pushed 2026-12-16):

> First, you will need a Kaggle account. […] After login, you can download your Kaggle API
> credentials at https://www.kaggle.com/settings/api by clicking on the "Generate New Token" button
> under the "API" section.

So programmatic access is gated on a **per-user secret**. That alone decides the architecture
question: Kaggle can never be a hands-off refresh path without storing a user credential on Render —
for data obtainable unauthenticated elsewhere.

Three objections stand independently of the 403s:

1. **Provenance.** The well-known IPL ball-by-ball datasets repackage Cricsheet. Ingesting them takes
   the same data at one remove — inheriting the uploader's transformation errors, losing the registry
   ids, losing the upstream correction stream, and **still owing Cricsheet attribution**.
2. **Licence heterogeneity.** Kaggle sets no single licence; each uploader picks one, and "no licence
   specified" is common and is the worst case, because it is no grant at all.
3. **Freshness.** An upload updates when its author feels like it. Cricsheet is the upstream.

**Policy: no Kaggle API token is needed and none should be created.** The one residual Kaggle action
the user may still want is a *browser* check of the licence on the dataset the **already-committed**
legacy database came from — see §5.6, which is a pre-existing exposure, not a new one.

### 3.4 ESPNcricinfo / Statsguru — prohibited

`https://www.espncricinfo.com/robots.txt` returned **HTTP 403** to an honest automated client; via
`curl` the Akamai edge returned an `Access Denied` page **[FETCHED]**. Two conclusions, pointing the
same way: deliberate anti-automation infrastructure is deployed, and a crawler **cannot even discover
the crawl rules it would be obliged to obey.**

The terms page also 403s, so the operative text is the **Disney Terms of Use** (last updated
2024-05-24), which enumerate "ESPN" among covered products **[FETCHED]**:

> "access, monitor, copy or extract the Disney Products using a robot, spider, script, or other
> automated means, including, for the avoidance of doubt, **for the purposes of creating or
> developing any AI Tool**, data mining or web scraping"

and

> "no right to reproduce, distribute, communicate to the public, make available to the public, or
> transform any Disney Product … in any media format or channel now known or hereafter devised"

with users receiving only a "limited, non-exclusive, non-sublicensable, non-transferable license" for
**personal, noncommercial use only**.

WicketWise is an AI tool. The prohibition names AI tools. **Do not scrape ESPNcricinfo or Statsguru;
do not call `core.espnuk.org` from our code; do not use `fetch_cricinfo()` or `fetch_player_meta()` as
a live dependency.** This is also the direct answer to the "scrape those sites recursively" idea as
applied to ESPN: technically blocked, contractually prohibited, and prohibited *specifically for the
use we would be making of it*.

### 3.5 iplt20.com (BCCI) — prohibited by terms

The textbook case where robots and terms disagree. `robots.txt` returns HTTP 200 **[FETCHED]**:

```
User-Agent: *
Allow: /
Disallow: /api/
Disallow: /admin/
Disallow: /e2e/
Disallow: /webview/
```

Content pages are crawlable; the JSON `/api/` paths — the only parts worth ingesting — are not. The
Terms & Conditions (BCCI, live path `/terms-and-conditions`; `/terms-conditions` 404s) **[FETCHED]**:

> "You may not reproduce, publish, transmit, distribute, display, modify, create derivative works
> from, sell or participate in any sale of, or exploit in any way, in whole or in part, any of the
> Content"

> "The Content of this website, and the website as a whole, are intended solely for **personal use**
> by the users of this website."

"Personal use only" plus an explicit bar on derivative works excludes loading this content into a
queryable database behind a public app. **The permissive `robots.txt` is irrelevant — it is a
crawling convention, not a licence.** We lose nothing: Cricsheet already covers every match.

### 3.6 Wikipedia — facts only, hand-transcribed, never crawled

**Why it is needed at all** **[M-prior]**. Cricsheet records names *as they were at the time* —
archivally correct, hostile to natural language. Measured over `all_matches.csv`: **19 distinct
`batting_team` strings** for 11 franchises, including three rebrand pairs (Delhi Daredevils/Delhi
Capitals, Kings XI Punjab/Punjab Kings, Royal Challengers Bangalore/Bengaluru) and a one-character
difference (`Rising Pune Supergiant`/`Supergiants`); and **60 distinct `venue` strings** for ~36
grounds, including three spellings of one ground (`M Chinnaswamy Stadium` 14,907 / `…, Bengaluru`
5,727 / `M.Chinnaswamy Stadium` 3,494), suffix drift (`Wankhede Stadium` 17,591 vs `…, Mumbai`
14,280), three-level nesting on the Bindra stadium, and one genuine rename (`Feroz Shah Kotla` →
`Arun Jaitley Stadium`). "How many matches have RCB won?" must return both spellings.

**Terms** **[FETCHED]**. Text is dual-licensed CC BY-SA 4.0 / GFDL; the ToU prohibit "automated uses
of the Project Websites that are abusive or disruptive", bind API users to the User-Agent Policy,
Robot Policy and API:Etiquette, and `en.wikipedia.org/robots.txt` opens with an explicit rate warning
and blanket-blocks site-copier agents.

**The decisive point is facts versus expression.** CC BY-SA is a *copyright* licence, and copyright
does not protect facts. "Delhi Daredevils were renamed Delhi Capitals in 2019" is an unprotectable
fact; the Wikipedia prose stating it is protected expression. A hand-written mapping of
franchise → canonical name → active years is therefore **not a derivative work and carries no
ShareAlike obligation** — which matters, because copyleft would otherwise propagate into our
database. Note also that `_info.csv` carries a `city` field for **all 1,243 matches** **[M-prior]**,
which does most of the venue disambiguation from *inside* Cricsheet; Wikipedia is needed only for the
rename facts.

**Policy:** two reviewed files — `teams.csv` (19 strings → 11 franchises + active-season range) and
`venues.csv` (60 strings → 36 grounds + city) — hand-transcribed, cited by hyperlink, PR-reviewable,
permanently auditable. Raw strings stay in the database beside the canonical ids so nothing is lost.
A ~60-row manual task beats a scraper that breaks silently when an article is restructured.

---

## 4. Acquisition channels: why bulk, never a recursive crawl

The user's question was explicit — "scrape those sites recursively". The answer is **no for every
source, and only one of the five reasons is legal.**

### 4.1 The measured case against crawling Cricsheet

Crawling the per-match files instead of taking the zip would cost, for **byte-identical** content:

| | Recursive crawl of per-match files | The advertised bulk zip | Ratio |
|---|---|---|---|
| HTTP requests | **2,486** (1,243 bbb + 1,243 info) | **1** | 2,486× |
| Bytes transferred | **49,340,698** **[M]** | **6,856,404** **[M]** | **7.20×** |
| Headers re-parsed | 1,243 | 1 | — |
| Failure modes | partial-set, rate-limit, mid-crawl upstream rebuild | one checksum | — |

And the content really is identical, verified exactly **[M-prior]**: same 27-column header (1 distinct
header across all 1,243 files), same 1,243 `match_id` set, same 295,732 delivery total, **zero**
matches with differing delivery counts. The only difference is overhead **[M]**: per-match files
total 45,864,071 B against the combined file's 45,512,585 B, and the entire
**351,486 B gap is 1,242 extra copies of the same 283-byte header** (1,242 × 283 = 351,486 exactly).
The crawl buys literally nothing except repeated column names.

So for Cricsheet, crawling is not *wrong* — it is **strictly worse for us** (slower, more fragile,
rate-limit exposure) **and ruder to a volunteer-run site**, for zero additional data. Bulk endpoints
exist precisely so crawlers do not have to.

### 4.2 Per-source reason, stated separately

| Source | Reason recursive crawling is rejected |
|---|---|
| **Cricsheet** | **Unnecessary.** 7.20× the bytes and 2,486× the requests for identical content (§4.1). |
| **ESPNcricinfo** | **Prohibited and blocked.** Terms bar automated extraction expressly including for developing an AI tool; the edge 403s even on `robots.txt`. |
| **iplt20.com** | **Prohibited by terms** despite a permissive `robots.txt`. Personal use only, no derivative works. |
| **Kaggle** | **Gated.** Bulk access runs through an authenticated API, so crawling would mean evading authentication. |
| **Wikipedia** | **Disproportionate.** ~60 facts. Hand-curation is cheaper, more accurate and reviewable; the ToU bar abusive automation and the robots file warns on rate. |

### 4.3 Standing fetch rules (binding on every future fetch this project makes)

1. Honest, descriptive User-Agent — a **generic client name, with no personal contact details**.
2. **Never** spoof a browser to defeat bot protection; **never** bypass authentication.
3. One request per artifact per run; cache locally; use conditional requests (`If-Modified-Since`).
4. Obey `robots.txt` **and** the terms, taking the **stricter** of the two.
5. Prefer an official bulk or API channel over HTML parsing.
6. **Stop on `403`/`429`** — report it as a finding; do not retry around it.
7. Downloaded archives are **untrusted data**: expand each into its own new empty directory, keep
   parsers in a different directory, pass paths as arguments, and run readers with `python -I`.

Rules 1, 2 and 6 were exercised during the research itself: Kaggle's 403 and ESPN's 403 are reported
above as findings, and an attempt to retry with a browser user-agent was blocked and not retried.

### 4.4 Which Cricsheet files we acquire, and why both (ADR-0002)

The user asked whether to use the many per-match CSVs or the one combined CSV. **The measured answer
is "both, for different tables", and neither alone is sufficient.**

| Target | Source file | Why |
|---|---|---|
| **Deliveries fact table** | `all_matches.csv` | Content-identical to the per-match set (§4.1); one streaming `csv.reader` pass, one header parse, no 1,243 file opens. On a 512 MB box, streaming one file is also the low-memory option — **36 MB peak RSS streamed vs 485 MB materialised** **[M-prior]**, and the materialised form does not fit the container at all. |
| **Match dimension, squads, officials, registry** | the 1,243 `<id>_info.csv` files | **`all_matches.csv` contains no match metadata whatsoever** — no toss, city, umpires, player-of-match, result method/DLS, eliminator, squads, or registry — and **no consolidated equivalent exists.** |
| **Player identity** | `/register/people.csv` | 19,065 rows; joined on the registry identifier from the info files. |

A plan that reads only the combined CSV silently loses the toss, the venue city, the officials and —
critically — the **name → id registry**, forcing fragile string matching on player names. A plan that
reads only the per-match files does 2,486 file opens for data it could have streamed once.

Two files we deliberately do **not** take: `ipl_male_csv2.zip` (6 bytes larger, same data — IPL is a
men's competition **[FETCHED]**), and `ipl_json.zip` (canonical and smaller at 5.2 MB, but needs a
nested-to-relational walk; held as the documented fallback should the CSV "experiment" end).

---

## 5. Licensing and attribution

> **Not legal advice.** This section records what the licence texts say, quoted verbatim from the
> copy shipped inside the archive we hold, and what that implies for the artifacts we publish. A
> commercial launch should be reviewed by counsel — see K7 in `docs/product-analysis.md`.

### 5.1 ODC-By 1.0 imposes two different obligations, and this design triggers both

`LICENSE.txt` inside `ipl_csv2.zip` is the **Open Data Commons Attribution License (ODC-By) 1.0**
(19,977 B, full text). Which obligation applies turns on one defined word — **"Convey"** — quoted
verbatim from that file:

> "Convey" - As a verb, means Using the Database, a Derivative Database, or the Database as part of a
> Collective Database in any way that enables a Person to make or receive copies of the Database or a
> Derivative Database. **Conveying does not include interaction with a user through a computer
> network, or creating and Using a Produced Work, where no transfer of a copy of the Database or a
> Derivative Database occurs.**

That sentence splits our two artifacts cleanly:

| What we publish | Classification | Obligation |
|---|---|---|
| **Answers served by the API/UI** — text derived "via a search or other query" | **Produced Work**; serving over a network is *explicitly not* conveying | **§4.3 only** — a notice beside the Produced Work |
| **`data/wicketwise.db.gz` committed to a public GitHub repo** (ADR-0009) | **Derivative Database**, Publicly Conveyed — a visitor can make a copy | **§4.2 in full** — including §4.2(a) |

§4.3, verbatim, including the example notice:

> 4.3 Notice for using output (Contents). Creating and Using a Produced Work does not require the
> notice in Section 4.2. However, if you Publicly Use a Produced Work, You must include a notice
> associated with the Produced Work reasonably calculated to make any Person that uses, views,
> accesses, interacts with, or is otherwise exposed to the Produced Work aware that Content was
> obtained from the Database … and that it is available under this License.
>
>   a. Example notice. The following text will satisfy notice under Section 4.3:
>
>         Contains information from DATABASE NAME which is made available under the ODC Attribution
>         License.
>
> DATABASE NAME should be replaced with the name of the Database and a hyperlink to the location of
> the Database. "ODC Attribution License" should contain a hyperlink to the URI of the text of this
> License.

§4.2, verbatim — the part the design must not overlook:

> 4.2 Notices. If You Publicly Convey this Database, any Derivative Database, or the Database as part
> of a Collective Database, then You must:
>
>   a. **Do so only under the terms of this License;**
>   b. Include a copy of this License or its Uniform Resource Identifier (URI) with the Database or
>   Derivative Database, **including both in the Database or Derivative Database and in any relevant
>   documentation**;
>   c. Keep intact any copyright or Database Right notices and notices that refer to this License; and
>   d. If it is not possible to put the required notices in a particular file due to its structure,
>   then You must include the notices in a location (such as a relevant directory) where users would
>   be likely to look for it.

**Three consequences, each actionable:**

- **§4.2(a) makes the committed artifact itself ODC-By.** The built `wicketwise.db.gz` must be
  offered under ODC-By 1.0. This does **not** reach the application code — ODC-By governs the
  database, not the program that reads it — so the repository ends up with two licences by design:
  one for code (the user's choice), ODC-By 1.0 for `data/`.
- **§4.2(b) requires the notice in two places: *inside* the database and in the documentation.** The
  literal reading is satisfiable cheaply — see §5.3's `meta` row, which costs one `INSERT`.
- **The obligation follows the artifact, not the repository.** Moving the artifact to a GitHub
  Release (DESIGN.md open question 4) does **not** escape §4.2, because a Release is equally public
  and equally copyable. The only configuration that avoids §4.2 is one where the artifact is never
  distributed — baked into a private container image and served over the network, which is
  "interaction with a user through a computer network" and therefore not conveying.

One limit, recorded rather than papered over: **PROD-8 / K7** — Cricsheet licenses its *compilation*
and disclaims errors, and the licence may not reach the underlying *facts* as distinct from the
compilation. Any SLA must therefore be worded as **pipeline fidelity, never factual accuracy**.

### 5.2 The exact attribution text to ship

Copy these verbatim. The §4.3 example requires the hyperlink on both the database name and the
licence name; both forms below satisfy it.

**(a) README — `## Data sources` section** (Markdown; replaces today's `## Dataset Used`):

```markdown
## Data sources

Ball-by-ball and match data: **[Cricsheet](https://cricsheet.org)** (`ipl_csv2.zip`, downloaded
2026-11-03), and the Cricsheet player register (`people.csv`).

> Contains information from [Cricsheet](https://cricsheet.org) which is made available under the
> [ODC Attribution License](https://opendatacommons.org/licenses/by/1-0/).

The derived database shipped at `data/wicketwise.db.gz` is a Derivative Database and is itself
made available under the [ODC Attribution License 1.0](https://opendatacommons.org/licenses/by/1-0/);
its full text is at `data/LICENSE-ODC-BY-1.0.txt`. Franchise and venue rename facts are
hand-transcribed from [Wikipedia](https://en.wikipedia.org/wiki/Indian_Premier_League) (CC BY-SA 4.0).
```

**(b) UI footer** — one component, `src/components/attribution.tsx`, rendered by the `<footer>`
landmark that `docs/planning/05-frontend-ux-and-navigation.md` task **FE-NAV-2** adds to
`src/app/dashboard/layout.tsx`. Every screen that displays a derived answer sits under
`/dashboard/*`, so that one mount discharges §4.3 for the whole product. One string, one place:

```tsx
<p className="text-xs text-muted-foreground">
  Contains information from{" "}
  <a href="https://cricsheet.org" className="underline underline-offset-2">Cricsheet</a>{" "}
  which is made available under the{" "}
  <a href="https://opendatacommons.org/licenses/by/1-0/" className="underline underline-offset-2">
    ODC Attribution License
  </a>.
</p>
```

**(c) Plain-text form** — for API responses, exports, or anywhere hyperlinks are impossible (§4.3's
own fallback: "If hyperlinks are not possible, You should include the plain text of the required
URI's with the above notice"):

```
Contains information from Cricsheet (https://cricsheet.org) which is made available under the
ODC Attribution License (https://opendatacommons.org/licenses/by/1-0/).
```

**(d) Inside the database** — one row, satisfying §4.2(b)'s "including both in the Database … and in
any relevant documentation":

```
INSERT INTO meta(key, value) VALUES
  ('license', 'ODC-By 1.0 — https://opendatacommons.org/licenses/by/1-0/'),
  ('attribution', 'Contains information from Cricsheet (https://cricsheet.org) which is made '
                  'available under the ODC Attribution License '
                  '(https://opendatacommons.org/licenses/by/1-0/).');
```

### 5.3 Files to add beside the artifact

| Path | Content | Discharges |
|---|---|---|
| `data/LICENSE-ODC-BY-1.0.txt` | Verbatim copy of `LICENSE.txt` from `ipl_csv2.zip` (19,977 B) | §4.2(b), §4.2(c) |
| `data/NOTICE.md` | Source name + URL, `Last-Modified`, byte size, SHA-256, licence, and the statement that the derived database is conveyed under ODC-By 1.0 | §4.2(a), §4.2(d) |
| `meta` table inside the `.db` | The two rows in §5.2(d) | §4.2(b) ("in the Database") |
| `README.md` → `## Data sources` | §5.2(a) | §4.2(b) ("in any relevant documentation"), §4.3 |
| `src/components/attribution.tsx` | §5.2(b) | §4.3 |

`data/NOTICE.md` is also where §4.2(d) is satisfied: a gzip has no room for an in-file notice, so the
notice goes in the directory where a user would look for it.

### 5.4 Conditional attribution — only if the player-metadata decision is "yes"

If §7 item 1 resolves in favour of the `cricketdata` snapshot, **two further credits are owed** and
one provenance fact must be recorded:

```markdown
Player attributes (batting hand, bowling style, date of birth, country) are from the
`player_meta` dataset bundled with the [`cricketdata`](https://cran.r-project.org/package=cricketdata)
R package (GPL-3; Hyndman et al., CRAN 0.3.0), snapshot **2025-03-24**, which derives those
attributes from **ESPNcricinfo**. No request is made to ESPNcricinfo by this project.
```

The snapshot date is not decoration: it is the reason ADR-0012 exists, and it must reach the
provenance table so a user can be told *why* an attribute is `'Unknown'` rather than merely that it
is. If the decision is "no", this block is omitted entirely and the hand-curated CSV is cited
instead — which is the point of option (2): it has no licence question to answer.

### 5.5 Wikipedia

Hyperlink attribution only, in the README line of §5.2(a), satisfying CC BY-SA 4.0's
"Through hyperlink (where possible) or URL to the article to which you contributed". **No article
prose is copied**, so no ShareAlike obligation attaches to the mapping files or to the database
(§3.6). The two CSVs carry a header comment naming the article and the retrieval date.

### 5.6 Two pre-existing repository exposures, verified today

Both predate this plan and neither is fixed by it. They are recorded because the migration is the
natural moment to resolve them.

1. **The repository is public and has no licence at all** **[M]** — `gh repo view` reports
   `"visibility":"PUBLIC"`, `"licenseInfo":null`, and no `LICENSE` file exists at the root. Adding
   a code licence is the user's choice (§7 item 4) and is **not blocking**, but ODC-By §4.2(a) means
   the data artifact's licence cannot simply be "whatever the repo says", because today the repo says
   nothing.
2. **`python_backend/wicketwise.db` is already publicly conveyed under an unverified licence**
   **[M]** — the 12 MB legacy database, derived from the Kaggle "IPL Database" dataset
   (`kaggle.com/datasets/harsha547/ipldatabase`, per `README.md:58`), has been committed since
   `8eee9a7` and sits in a public repository. Kaggle's per-dataset licence **could not be verified
   from this network** (§3.3). ADR-0011 keeps this file in-tree as the parity *regression detector*,
   so the exposure does not expire when the new database lands. **The one action worth the user's
   time on Kaggle is opening that dataset page in a browser and reading its licence field** — not
   generating an API token.

---

## 6. Provenance, pinning and refresh

**Pinned inputs — the exact bytes this plan is written against** **[M]**. Nothing is re-downloaded;
these are the local copies in `data/raw/cricsheet/2026-12-17/`:

| Artifact | Bytes | SHA-256 | Upstream `Last-Modified` **[FETCHED]** |
|---|---|---|---|
| `ipl_csv2.zip` | 6,856,404 | `2c9e5da3d7c64e3e1655a3d30f7667728eadd43f6e6843cdab6fdbd974fb0d23` | Tue, 03 Nov 2026 18:10:34 GMT |
| `people.csv` | 1,208,905 | `3f1b3aebd4de828a6232fcd2766783fb6cbf7c50bb97a01628b572807fd93d84` | Wed, 16 Dec 2026 17:11:17 GMT |

**Provenance table.** For each ingested artifact the build records: source URL, HTTP `Last-Modified`,
byte size, SHA-256, retrieval timestamp, and the Cricsheet `version` string asserted from the info
files (`2.4.0`). Every row in the database is then traceable to an exact download. Where an attribute
comes from a second source, the provenance row carries that source and its snapshot date — this is
what lets the formatter say *"no bowling-style data for this player"* with a reason attached.

**Refresh.** A `HEAD` with `If-Modified-Since` per artifact against the stored `Last-Modified`; a
`304` ends the run in one request. The two artifacts **version independently** — measured six weeks
apart (2026-11-03 vs 2026-12-16) **[FETCHED]** — so each carries its own provenance row and its own
conditional request. There is **no published SLA**: the downloads page advertises only rolling
recency counters ("Added in the previous 2 days: 20", "Added in the previous 7 days: 59")
**[FETCHED]**, and the IPL zip's `Last-Modified` of 2026-11-03 sits months after the last IPL match
(2026-05-31), consistent with periodic rebuild rather than a schedule. **Change is detected by
`Last-Modified` and hash, never by calendar.**

**Season labels are an ETL requirement, not a nicety** **[M-prior]**: the archive's 19 season labels
mix forms — `2007/08, 2009, 2009/10, 2011, …, 2026` — with **no plain `2008` and no plain `2010`**.
Any season filter in generated SQL is wrong unless the ETL derives a canonical integer. DESIGN.md
carries the related trap: the archive ships **two date formats**, and a lexical ISO filter against
info-file dates returns 517 of 577 matches, silently dropping the whole 2016 season.

---

## 7. What the user must provide or decide

| # | Item | Why it matters | Blocking? |
|---|---|---|---|
| 1 | **Decision: `cricketdata` `player_meta` snapshot, or a hand-curated CSV** | The only no-scrape route to handedness and bowling style for the ~503 players the legacy port cannot reach. Recommendation: **the snapshot for a personal/portfolio deployment with clear attribution; the hand-curated CSV if there is any commercial intent** | **Yes — blocks fr-7 (matchup queries) and nothing else** |
| 2 | **Statement of commercial intent** | Decides item 1, and decides how hard K7 (the compilation-vs-facts question) has to be taken | Yes — it is the input to item 1 |
| 3 | **Decision: commit `data/wicketwise.db.gz`, or ship it as a Release asset** | ~9 MB per refresh, ~85 MB of history over five years. Note it does **not** change the licence obligation: both are public conveyance under §4.2 (§5.1) | No — affects repo size, not correctness |
| 4 | **A code licence for the repository** | The repo is public with no `LICENSE` **[M]**; the data artifact is separately ODC-By 1.0 under §4.2(a) | No |
| 5 | **Browser check of the Kaggle dataset licence** for the already-committed legacy database | It is public now and ADR-0011 keeps it in-tree; Kaggle is unreachable from this network (§3.3, §5.6) | No |
| 6 | **Nothing for Cricsheet** | Unauthenticated bulk download, already on disk, licence read | — |
| 7 | **No Kaggle API token** | Explicitly not needed and not wanted — it would add a Render secret for data we get unauthenticated (§3.3) | — |
| 8 | **No Gemini key** | No ETL or data-source work requires one; none was used for any measurement in this document | — |

---

## 8. Open questions and what is not verified

1. **Kaggle is entirely unverified** — 403 to automated clients plus corporate-proxy interception. No
   per-dataset licence, row count or provenance claim is confirmed. Needs a human in a browser.
2. **`player_meta`'s 11 column names are inferred, not read** — the `.rda` could not be deserialised
   (no R, no `pyreadr` **[M-prior]**). The 7 core fields are confirmed from `fetch_player_meta.R`;
   `cricsheet_id`/`unique_name` from `update_player_meta.R`; `birthplace`/`playing_role` only from a
   `globalVariables` reference.
3. **Whether GitHub `master` ships a newer `player_meta.rda`** than CRAN's 2025-03-24 snapshot is
   unconfirmed; `NEWS.md` shows no development-version entries, so assume not.
4. **ESPN's actual `robots.txt` content is unknown** — the file itself 403s. The assessment rests on
   the Disney Terms of Use, which is sufficient on its own.
5. **Cricsheet's CSV format is self-declared "an experiment"**; JSON/YAML are canonical. The parser
   must stay thin enough that `ipl_json.zip` is a swap (§4.4).
6. **No formal Cricsheet update SLA.** Freshness is best-effort; detect change by hash (§6).
7. **The compilation-versus-facts question (K7) is unresolved** and is a counsel question, not a
   planning one. It does not block the build; it blocks a factual-accuracy SLA.

---

## 9. Traceability

| ADR | Title | Established by |
|---|---|---|
| [**ADR-0001**](../adr/0001-cricsheet-single-source-of-truth.md) | Cricsheet is the single source of truth for match and ball-by-ball facts | §1, §2, §3.1 |
| [**ADR-0002**](../adr/0002-combined-csv-for-deliveries-info-files-for-matches.md) | Deliveries from the combined CSV, the match dimension from the per-match info files | §4.1, §4.4 |
| [**ADR-0009**](../adr/0009-committed-gzip-checksum-reproducibility.md) | Ship the database as a committed gzip; reproducibility is a checksum contract | §5.1 (which obligation applies), §6 (pinning) |
| **ADR-0012** | Missing player attributes are an `'Unknown'` lookup row, never NULL | §3.2 (the 2025-03-24 snapshot guarantees gaps) |

The attribution string in §5.2 is byte-identical to the one in ADR-0001's implementation notes; if
either changes, both change. §5.3 is the file-level expansion of ADR-0009's one-line §4.2 obligation.

Risks touched: **K1** confirmed by measurement and re-scoped in §3.2; **K4** depends on the
abstention path that §3.2 and ADR-0012 make possible; **K7** recorded in §5.1 and §8.7.

**Measurement spikes.** Every **[M]** figure in this document is a read of files already on disk at
`data/raw/cricsheet/2026-12-17/` using `ls`, `stat`, `wc`, `shasum` and `gh repo view`, with no network fetch and
no project dependency created. Prior **[M-prior]** figures are reproducible from the same directory
with the project venv; spike scratch space, per the process rule, is `/tmp/wicketwise-spike/`.
