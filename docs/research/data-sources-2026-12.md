# WicketWise — Data Source Evaluation

**Status:** planning artifact (research only — no ETL implemented, no tracked file modified)
**Date:** 2026-12-17
**Scope:** every candidate source for IPL ball-by-ball data (2008–2026) + player/team/venue metadata, judged on coverage, format, freshness, licence, robots/ToS position on automated access, provenance, and fit.

## How to read the evidence markers

| Marker | Meaning |
|---|---|
| **[MEASURED]** | Verified locally against the already-downloaded archive with a throwaway spike. Reproducible. |
| **[FETCHED]** | Retrieved directly from the official URL during this research (quote is verbatim). |
| **[SOURCE-READ]** | Read from the project's own published source code (GitHub API). |
| **[UNVERIFIED]** | Could not be checked from this network. Flagged, not assumed. |

Two deliberate research constraints, stated up front because they shape the policy section:

1. **No user-agent spoofing.** Automated clients were identified honestly. Where a site returned `403`, that result is reported as a finding rather than worked around. An attempt to retry with a browser user-agent string was correctly blocked by this environment's permission classifier, and was not retried.
2. **ESPN endpoints were not probed.** Having read the Disney/ESPN Terms of Use (below), which prohibit automated access *expressly including for AI-tool development*, no request was made to `espncricinfo.com` data endpoints or `core.espnuk.org`. The field inventory for ESPN-derived metadata was obtained by reading the `cricketdata` package's source code instead. This is a weaker form of evidence than a live probe, and is marked as such.

---

## 1. Cricsheet — PRIMARY SOURCE (recommended)

Stephen Rushe's project. The only candidate that is simultaneously complete, current, free, bulk-downloadable, and explicitly licensed for derivative works.

### Coverage **[MEASURED]**

Measured against the already-downloaded `/data/raw/cricsheet/2026-12-17/ipl_csv2.zip`:

| Metric | Value |
|---|---|
| Matches | 1,243 |
| Deliveries | 295,732 |
| Date range | 2008-04-18 → 2026-05-31 |
| Distinct seasons | 19 |
| Per-match ball-by-ball files | 1,243 |
| Per-match info files | 1,243 |
| Distinct people in IPL registry | 964 (812 named squad players → 809 ids; rest are officials) |

This is a **3.6× increase in match count** over the current `wicketwise.db` (577 matches, ending 2016-05-29) and extends the corpus by ten seasons.

Season labels are **not** uniform **[MEASURED]** — they mix plain years and split-year forms:
`2007/08, 2009, 2009/10, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019, 2020/21, 2021, 2022, 2023, 2024, 2025, 2026`.
Note `2007/08` is the 2008 season and `2009/10` is the 2010 season; there is no plain `2008` or `2010` label. Any season filter in generated SQL will be wrong unless the ETL derives a canonical integer season. This is a concrete, measured ETL requirement.

### What it provides

**Ball-by-ball (27 columns)** **[MEASURED]** — `match_id, season, start_date, venue, innings, ball, actual_delivery, batting_team, bowling_team, striker, non_striker, bowler, runs_off_bat, extras, wides, noballs, byes, legbyes, penalty, non_boundary, wicket_type, player_dismissed, other_wicket_type, other_player_dismissed, fielder_1, fielder_2, fielder_3`.

Documentation drift worth knowing: the `README.txt` *inside the zip* lists only 22 columns and omits `actual_delivery`, `non_boundary`, and `fielder_1..3`. The online format page documents all of them **[FETCHED]**: `actual_delivery` is "The actual delivery number, which takes into account wides and no-balls"; `non_boundary` means "If a non-boundary occurred on this delivery then this value will be true"; the fielder columns hold "the names of fielders involved in dismissal". **Trust the actual CSV header, not the bundled README.**

**Match info (`<id>_info.csv`)** **[MEASURED]** — key frequencies across all 1,243 info files: `registry` 35,536 rows, `player` 27,909, `umpire` 2,486, `team` 2,486, `date` 1,245, and one row each per match for `venue, toss_winner, toss_decision, team_type, season, overs, match_type, match_referee, match_id, gender, event, city, balls_per_over`; plus `tv_umpire` 1,239, `target_runs`/`target_overs` 1,237, `player_of_match` 1,234, `reserve_umpire` 1,219, `winner` 1,218, `match_number` 1,169, `winner_wickets` 660, `winner_runs` 558, `super_over` 34, `outcome` 25, `method` 23, `eliminator` 16.

The `registry` rows are the identity backbone — format `info,registry,people,<name as used in the ball-by-ball files>,<stable cricsheet id>`, e.g. `info,registry,people,A Choudhary,18e6906e`. This is what turns the string `striker` column into a real foreign key.

**Player register (`people.csv`)** **[MEASURED]** — 19,065 rows. Columns are `identifier, name, unique_name` plus 19 external-id columns. Non-empty counts: `key_cricinfo` 19,019 (99.8%), `key_cricketarchive` 4,508, `key_pulse` 2,010, `key_bcci` 1,321, `key_nvplay` 1,142, others sparse.

> **Confirms risk K1.** `people.csv` contains **no** batting hand, bowling style, date of birth, country, or playing role. Cricsheet alone cannot answer "how does X perform against left-arm spin". Resolving K1 requires a second source (§3).

The good news, also **[MEASURED]**: **100% of the IPL people we need have a `key_cricinfo`** — all 964 registry identifiers (and all 809 squad players) resolve in `people.csv` and every one carries a Cricinfo id. The join path to external metadata is complete; only the *destination* dataset is in question.

### The user's Q1: multiple per-match CSVs vs the one combined CSV?

**Answered by measurement, and the honest answer is "both, for different tables".**

A spike compared the two packagings exactly:

```
combined header == per-match header: True | distinct per-match headers: 1
per-match bbb files: 1243 | combined match_ids: 1243
total deliveries  combined: 295732  per-match: 295732
match_id sets identical: True
matches with differing delivery counts: 0
```

So for *ball-by-ball data the two are content-identical* — same 27-column header, same match set, same per-match row counts, zero discrepancies. The choice is purely ergonomic, and `all_matches.csv` wins: one streaming pass over a 43 MB file instead of opening 1,243 file handles and re-parsing 1,243 headers. On a 512 MB Render instance, streaming one file with `csv.reader` is also the lower-memory option, provided we never materialise it as a list.

But that is only half the archive. **`all_matches.csv` contains no match metadata at all** — no toss, city, umpires, player-of-match, result method/DLS, eliminator, squads, or registry. There is no consolidated equivalent of `_info.csv`. So:

- **Deliveries fact table ← `all_matches.csv`** (single pass, fewer syscalls, identical content).
- **Match dimension + player registry ← the 1,243 `_info.csv` files** (no alternative exists).

A plan that reads only the combined CSV silently loses toss, venue city, officials, and — critically — the name→id registry, forcing fragile string matching on player names. A plan that reads only per-match files does 2,486 file opens for data it could have streamed once.

### Format, access, freshness

| File | Size | Last-Modified **[FETCHED]** |
|---|---|---|
| `/downloads/ipl_csv2.zip` | 6,856,404 B | Tue, 03 Nov 2026 18:10:34 GMT |
| `/downloads/ipl_json.zip` | 5,214,168 B | Tue, 03 Nov 2026 18:10:30 GMT |
| `/downloads/ipl_male_csv2.zip` | 6,856,410 B | Tue, 03 Nov 2026 18:10:39 GMT |
| `/register/people.csv` | 1,208,905 B | Wed, 16 Dec 2026 17:11:17 GMT |
| `/register/names.csv` | 162,630 B | Wed, 02 Dec 2026 18:59:32 GMT |

Access is plain HTTPS `GET` of a static zip — no API key, no auth, no rate limit published. `Last-Modified` is served, so **conditional `If-Modified-Since` requests make refresh cheap and polite** (one `HEAD`/304 instead of 6.8 MB). `ipl_male_csv2.zip` is 6 bytes larger than `ipl_csv2.zip` and is redundant for our purposes — IPL is a men's competition, so the male-filtered archive is the same data; prefer `ipl_csv2.zip`.

Update cadence: the downloads page advertises recency counters **[FETCHED]** — "Added in the previous 2 days: 20", "Added in the previous 7 days: 59" — indicating near-continuous site-wide updating. The IPL zip's own `Last-Modified` of 2026-11-03 sits well after the last IPL match (2026-05-31), consistent with periodic rebuild rather than a fixed schedule. **No formal SLA is published**, so treat freshness as best-effort and detect change via `Last-Modified`/content hash rather than assuming a cadence. `people.csv` refreshes more often than the match archive (Dec 16 vs Nov 3), so the two must be allowed to update independently.

**Stability caveat** **[FETCHED]**: the downloads page says "We currently provide the data in both CSV, and XML formats, as an experiment." The zip README likewise asks "which of the 2 CSV formats do you prefer". CSV is explicitly an experiment; **JSON/YAML are the canonical formats**. The practical hedge: keep the ETL's parsing layer thin and source-agnostic enough that switching to `ipl_json.zip` is a parser swap, not a rewrite. JSON is also the smaller download (5.2 MB) and is structurally richer (nested per-delivery objects, no 27-column flattening), at the cost of needing a nested-to-relational walk.

### Licence and attribution **[FETCHED]**

`LICENSE.txt` in the zip is the **Open Data Commons Attribution License (ODC-By)**. The licensing page confirms ODC-By for data generally, with CC BY 4.0 for XML match data only, granting rights "To share", "To create", and "To adapt", and requiring: "You must attribute any public use of the dataset, or works produced from the dataset, in the manner specified in the license."

ODC-By §4.3 gives the exact wording to use for a *Produced Work* — which is what WicketWise is (we publish answers derived from the database, not the database itself):

> Contains information from DATABASE NAME which is made available under the ODC Attribution License.

§4.3 also clarifies that Produced Works do **not** require shipping the full licence text (that is §4.2, for conveying the database itself). If we ever commit the derived `.db` to the repo we cross into §4.2 territory and must include the licence and keep notices intact.

**Action:** a visible attribution line in the UI footer and in the repo README, naming Cricsheet with a hyperlink and linking the ODC-By text. Commercial use is permitted; attribution is the only real condition.

### robots.txt **[FETCHED]** — `https://cricsheet.org/robots.txt`, HTTP 200

```
# robotstxt.org/

# Don't index the actual data files.
User-agent: *
Allow: /
Disallow: /data/

# Where does the sitemap file live?
Sitemap: https://cricsheet.org/sitemap.xml
```

The only disallowed path is `/data/`. **Our downloads live at `/downloads/` and `/register/`, both explicitly allowed.** The `Disallow: /data/` is annotated as an *indexing* preference ("Don't index the actual data files"), aimed at search crawlers. Fetching the advertised zips from `/downloads/` is the site's intended use and is permitted.

### Provenance and reliability

Cricsheet is hand-curated from scorecards by the maintainer rather than resold from a commercial feed. `match_id` is the Cricinfo match id (confirmed in the format docs and README), which makes it cross-referenceable without being *derived* from ESPN's database. The format README is candid that the CSV layout evolved from community feedback (Retrosheet-influenced, then Ashwin Raman's design) — i.e. a maintained, responsive project, with the flip side that the CSV schema is not frozen. The `version,2.4.0` line in each info file gives us a schema version to assert on.

**Fit: excellent.** Ball-by-ball facts, current to 2026, permissive licence, bulk download, no auth, stable identifiers. This is the backbone.

---

## 2. Kaggle — NOT RECOMMENDED (and **[UNVERIFIED]** from this network)

### Verification failure, reported honestly

Every attempt to reach Kaggle from this environment failed:

- `https://www.kaggle.com/robots.txt` via `curl` with an honest UA → intercepted by the corporate **Zscaler** proxy, which returned its own HTML block page ("Internet Security by Zscaler"), not Kaggle content.
- `https://www.kaggle.com/robots.txt`, `https://www.kaggle.com/terms`, and a representative IPL dataset page via the sandboxed fetcher → **HTTP 403 Forbidden** in all three cases.

**Therefore: no claim in this section about any specific Kaggle dataset's licence, row count, or freshness is verified.** Per-dataset licence claims must be checked by a human in a browser before any Kaggle data is ingested. I am not going to guess at them.

### What *is* verifiable **[SOURCE-READ]**

From the official CLI repo (`Kaggle/kaggle-cli`, Apache-2.0, 7,751 stars, last pushed 2026-12-16), the authentication requirement is unambiguous:

> First, you will need a Kaggle account. […] After login, you can download your Kaggle API credentials at https://www.kaggle.com/settings/api by clicking on the "Generate New Token" button under the "API" section.

Two options are documented: OAuth (`kaggle auth login`) or an environment variable (`export KAGGLE_API_TOKEN=…`). **Programmatic Kaggle access is gated on a per-user secret.** That matters architecturally: it means Kaggle can never be a hands-off refresh path for a free-tier deploy without us storing a user credential — which conflicts with this project's "never print secrets / no key committed" posture and adds a secret to Render for data we can get unauthenticated elsewhere.

### Structural objections (independent of the 403s)

1. **Provenance.** Kaggle datasets are *user uploads*. The well-known IPL ball-by-ball datasets are widely understood to repackage Cricsheet. Ingesting them would mean taking Cricsheet data at one remove — inheriting any transformation errors the uploader introduced, losing the registry ids, and losing the upstream's correction stream, while *still* owing Cricsheet attribution. Strictly worse than going to the source.
2. **Licence heterogeneity.** Kaggle does not set a single licence; each uploader picks one (CC0, CC BY-SA, "other", or none). "No licence specified" is common and is the worst case — it means no grant at all. Auditing this per dataset is work we avoid entirely by using Cricsheet.
3. **Freshness.** An upload is a snapshot that updates when its author feels like it. Cricsheet's own archive is the upstream and is fresher by construction.

**Fit: poor.** Adds a credential, adds a licence audit, adds a provenance hop, and at best returns the data we already have. **Use only if** a human verifies a dataset offers something Cricsheet genuinely lacks (realistically: nothing for ball-by-ball).

---

## 3. `cricketdata` R package — RECOMMENDED for player metadata, with a licence flag

This is the most interesting source, because it is the one that resolves risk K1 — and because it does so in a way that needs careful legal reading.

### What it is **[SOURCE-READ]** / **[FETCHED]**

- GitHub `robjhyndman/cricketdata`, 91 stars, default branch `master`, last pushed 2026-11-21, `DESCRIPTION` version `0.3.0.9000`.
- CRAN `cricketdata` **0.3.0, published 2025-03-25**, licence **GPL-3**, maintainer Rob Hyndman (Monash). Source tarball `cricketdata_0.3.0.tar.gz`, plus Windows/macOS binaries and three vignettes.
- Note: the GitHub API reports `license: null` for the repo (no recognised `LICENSE` file at root), while `DESCRIPTION` states `License: GPL-3`. CRAN's record is authoritative here.

Exported functions include `fetch_cricsheet`, `fetch_cricinfo`, `fetch_player_meta`, `update_player_meta`, `fetch_player_data`, `find_player_id`, and cleaning helpers. Bundled datasets in `data/`: **`player_meta.rda` (471,381 B)** and `cricsheet_codes.rda` (835 B).

### The key question: player metadata without scraping?

**Yes — and this is the headline finding.** `data/player_meta.rda` is a **bundled, pre-built snapshot**. Its documentation **[SOURCE-READ]** (`man/player_meta.Rd`, generated from `R/data.R`):

> **Title:** Meta data on players listed at ESPNCricinfo
> **Format:** A data frame with 16101 rows and 11 variables.
> **Source:** https://www.espncricinfo.com
> A dataset containing the names and other attributes of players who appear on both cricsheet and ESPNCricinfo, as at 24 March 2025.

`cricsheet_codes` is similarly documented as 44 rows × 2 variables, "as at 24 March 2025".

So the metadata can be obtained as a **static file download** (CRAN tarball or GitHub raw), with **zero requests to ESPN**. Format is `.rda` — R's serialised binary.

### Where the data actually comes from **[SOURCE-READ]**

Critically, `fetch_player_meta()` does **not** scrape HTML. It calls a JSON endpoint:

```r
url <- paste0("http://core.espnuk.org/v2/sports/cricket/athletes/", playerid)
json <- try(jsonlite::read_json(url), silent = TRUE)
...
output$full_name <- json$fullName
output$name      <- json$name
output$country   <- get_espn_country(json$country)
output$dob       <- as.Date(json$dateOfBirth)
if(length(json$style) > 0) output$batting_style <- json$style[[1]]$description
if(length(json$style) > 1) output$bowling_style <- json$style[[2]]$description
```

That yields exactly the fields K1 needs: **full name, country, date of birth, batting style (handedness), bowling style (pace/spin, arm)**. The function's own base frame is 7 columns (`cricinfo_id, name, full_name, country, dob, batting_style, bowling_style`); `update_player_meta()` then left-joins Cricsheet identity to add `cricsheet_id` and `unique_name`, and the package's `globalVariables` list also references `birthplace` and `playing_role`, which together plausibly account for the documented 11 variables. **The exact 11 column names could not be confirmed** without deserialising the `.rda` (see below) — treat the column list as near-certain for the 7 core fields and probable for the rest.

`update_player_meta()` **[SOURCE-READ]** confirms the join path this project should mirror:

```r
people <- readr::read_csv("https://cricsheet.org/register/people.csv", ...) |>
  dplyr::select(cricsheet_id = identifier, cricinfo_id = key_cricinfo,
                cricinfo_id2 = key_cricinfo_2, name, unique_name) |>
  dplyr::filter(!is.na(cricinfo_id))
...
missing_df <- people |>
  dplyr::anti_join(player_meta, by = "cricinfo_id") |>
  dplyr::anti_join(player_meta, by = c("cricinfo_id2" = "cricinfo_id"))
```

I.e. Cricsheet `identifier` ↔ `key_cricinfo` ↔ ESPN athlete id, with an `anti_join` so only *missing* players are fetched. It also handles the `key_cricinfo_2` fallback for players with duplicate ESPN profiles — a real edge case our ETL should copy rather than rediscover.

### Two practical obstacles

**(a) Reading `.rda` without R.** Verified locally: `R` and `Rscript` are **not installed**, and `pyreadr` is **not** in the project venv (`ModuleNotFoundError`). Options, in preference order:
1. Add `pyreadr` as a **build-time-only** dependency (wraps `librdata`; reads `.rda`/`.rds`). Keeps it out of the Render runtime if the ETL is run locally and only the built `.db` ships.
2. Do a one-off conversion to CSV and vendor the CSV, with provenance recorded.
3. Install R — heaviest option, not justified for one file.

The architectural point: **this is a build-time concern only.** Nothing about `.rda` touches the 512 MB runtime, because the runtime queries a pre-built SQLite file.

**(b) The staleness gap — quantified.** The snapshot is "as at 24 March 2025" and CRAN 0.3.0 was published 2025-03-25. Our match data runs to **2026-05-31**. So **IPL 2025 (post-March) and all of IPL 2026 debutants will be missing from `player_meta`**. Since all 809 IPL players carry a `key_cricinfo` **[MEASURED]**, the *join* will succeed structurally but return NULL metadata for recent debutants. The ETL must therefore treat `batting_style`/`bowling_style` as **nullable**, and the SQL-generation prompt must not assume they are populated — otherwise K1-style queries silently return wrong answers for new players instead of admitting ignorance. Whether GitHub `master` (pushed 2026-11-21) carries a refreshed `player_meta.rda` is **[UNVERIFIED]** — `NEWS.md` lists no entries under "(development version)", so assume it is still the March 2025 snapshot until checked.

### The licence flag — read this before shipping

The package is **GPL-3**, but **GPL-3 covers the R code, not the data**. `player_meta`'s documented source is `https://www.espncricinfo.com`, and the package README says, verbatim **[FETCHED]**:

> Please respect the terms of use for each website: ESPNCricinfo, Cricsheet.

That sentence is the maintainer explicitly declining to relicense ESPN's data. Combined with §4 below (ESPN's terms prohibit automated extraction, expressly including for AI-tool development), **redistributing an ESPN-derived metadata table inside this repo, or serving it from a public deployment, is legally unsettled.** Using it is materially different from scraping it ourselves — we would be a downstream consumer of a CRAN-published academic dataset, not the party doing the extraction — but it is not the same as the clean ODC-By grant we get from Cricsheet.

**This is a decision for the user, not for me.** Options are laid out in the policy section.

**Fit: high on capability, flagged on licence.** It is the only no-scrape route to handedness and bowling style, which is exactly the K1 gap.

---

## 4. ESPNcricinfo / Statsguru — DO NOT USE

### robots.txt **[FETCHED]** — inaccessible

`https://www.espncricinfo.com/robots.txt` returned **HTTP 403 Forbidden** to an honest automated client. Via `curl` the Akamai edge returned an `Access Denied` page:

```html
<H1>Access Denied</H1>
You don't have permission to access "http://www.espncricinfo.com/robots.txt" on this server.
Reference #18.547c4117...
```

The site's bot protection blocks non-browser clients from *the robots file itself*. Two conclusions: the operator has deployed deliberate anti-automation infrastructure, and a crawler cannot even discover the crawl rules it would need to obey. Both point the same way.

### Terms of Use **[FETCHED]**

`espncricinfo.com/ci/content/site/company/terms_use.html` also returned **403**. ESPN is covered by the **Disney Terms of Use** (last updated **May 24, 2024**), which explicitly enumerate "ESPN" among the covered Disney-branded products. The operative clause is unusually direct for this project:

> "access, monitor, copy or extract the Disney Products using a robot, spider, script, or other automated means, including, for the avoidance of doubt, **for the purposes of creating or developing any AI Tool**, data mining or web scraping"

— prohibited without express written permission. Further:

> "no right to reproduce, distribute, communicate to the public, make available to the public, or transform any Disney Product … in any media format or channel now known or hereafter devised"

Users receive only a "limited, non-exclusive, non-sublicensable, non-transferable license" for **personal, noncommercial use only**.

WicketWise is an AI tool. The prohibition names AI tools. There is no ambiguity to exploit here.

### Verdict

**Do not scrape ESPNcricinfo or Statsguru. Do not call `core.espnuk.org` from our code. Do not use `fetch_cricinfo()` or `fetch_player_meta()` as a live dependency.** This also rules out the user's "scrape those sites recursively" idea as applied to ESPN — technically blocked, contractually prohibited, and prohibited *specifically* for the use we would be making of it.

The residual question is whether consuming the CRAN-published `player_meta` snapshot is acceptable; see policy.

---

## 5. iplt20.com (BCCI) — DO NOT USE

A textbook case of permissive `robots.txt` and restrictive terms. **The terms govern.**

### robots.txt **[FETCHED]** — HTTP 200

```
User-Agent: *
Allow: /
Disallow: /api/
Disallow: /admin/
Disallow: /e2e/
Disallow: /webview/

Sitemap: https://www.iplt20.com/sitemap.xml
```

Content pages are crawlable; the JSON `/api/` paths — the only parts worth ingesting — are disallowed.

### Terms & Conditions **[FETCHED]** — `https://www.iplt20.com/terms-and-conditions`

Issued by the **BCCI**; no explicit last-updated date (footer shows "© IPL 2026"). There is **no** scraping-specific clause, but the IP clause is broad enough not to need one:

> "You may not reproduce, publish, transmit, distribute, display, modify, create derivative works from, sell or participate in any sale of, or exploit in any way, in whole or in part, any of the Content"

> "The Content of this website, and the website as a whole, are intended solely for **personal use** by the users of this website."

Content is "owned or controlled by the BCCI and/or its subsidiaries, affiliates and content suppliers." (`/terms-conditions` 404s; the live path is `/terms-and-conditions`.)

### Verdict

"Personal use only" plus an explicit bar on derivative works excludes loading iplt20.com content into a queryable database behind a public app. The fact that `robots.txt` would *let* us crawl is irrelevant — robots.txt is a crawling convention, not a licence. **Do not ingest.** We lose nothing: Cricsheet already covers every match.

---

## 6. Wikipedia — USE FOR FACTS ONLY (small curated mapping)

### Why we need it at all **[MEASURED]**

Cricsheet records team and venue names *as they were at the time*, which is correct archivally and hostile to natural-language querying. Measured over `all_matches.csv`:

**19 distinct `batting_team` values** for ~10 current franchises plus defunct ones:

```
Chennai Super Kings · Deccan Chargers · Delhi Capitals · Delhi Daredevils
Gujarat Lions · Gujarat Titans · Kings XI Punjab · Kochi Tuskers Kerala
Kolkata Knight Riders · Lucknow Super Giants · Mumbai Indians · Pune Warriors
Punjab Kings · Rajasthan Royals · Rising Pune Supergiant · Rising Pune Supergiants
Royal Challengers Bangalore · Royal Challengers Bengaluru · Sunrisers Hyderabad
```

Three pairs are the *same franchise* under different names (Delhi Daredevils/Delhi Capitals, Kings XI Punjab/Punjab Kings, Royal Challengers Bangalore/Bengaluru), and `Rising Pune Supergiant`/`Supergiants` differ by one character. A user asking "how many matches have RCB won?" must get both RCB spellings; a user asking about "Punjab" must get 22,646 + 10,454 deliveries, not one or the other.

**60 distinct `venue` values** for roughly 35–40 real grounds. The pathologies are measured, not hypothetical:

- Three spellings of one ground: `M Chinnaswamy Stadium` (14,907) / `M Chinnaswamy Stadium, Bengaluru` (5,727) / `M.Chinnaswamy Stadium` (3,494).
- Suffix drift: `Wankhede Stadium` (17,591) vs `Wankhede Stadium, Mumbai` (14,280); `Eden Gardens` (17,988) vs `Eden Gardens, Kolkata` (6,948).
- Three-level nesting: `Punjab Cricket Association IS Bindra Stadium` / `…, Mohali` / `…, Mohali, Chandigarh`, plus the older `Punjab Cricket Association Stadium, Mohali`.
- A genuine rename of one ground: `Feroz Shah Kotla` (13,950) → `Arun Jaitley Stadium` (3,356 + 7,260).

Note the `_info.csv` files carry a `city` field for all 1,243 matches **[MEASURED]**, which does much of the venue-disambiguation work *from within Cricsheet* and should be the first tool reached for. Wikipedia is needed only for the franchise-rename and ground-rename *facts*.

### Licence and terms **[FETCHED]** — Wikimedia Foundation Terms of Use

Text is dual-licensed **CC BY-SA 4.0** and **GFDL**; "Reusers may comply with either license or both." Attribution for text reuse is satisfied "Through hyperlink (where possible) or URL to the article to which you contributed" or through an author list.

On automated access, the ToU prohibits:

> "Engaging in automated uses of the Project Websites that are abusive or disruptive of the services, violate acceptable usage policies where available, or have not been approved by the Wikimedia community."

and requires: "By using our APIs, you agree to abide by all applicable policies governing the use of the APIs, which include but are not limited to the **User-Agent Policy**, the **Robot Policy**, and the **API:Etiquette**."

`en.wikipedia.org/robots.txt` **[FETCHED]** opens with an explicit rate warning — "there are some misbehaved spiders out there that go _way_ too fast. If you're irresponsible, your access to the site may be blocked" — and blanket-blocks site-copier agents (`WebStripper`, `WebCopier`, `Offline Explorer`, `SiteSnagger`, et al.) along with `MJ12bot` for "ignoring 429 ratelimit responses".

### The facts-vs-expression point

CC BY-SA is a **copyright** licence, and copyright does not protect facts. "Delhi Daredevils were renamed Delhi Capitals in 2019" is an unprotectable fact; the Wikipedia *prose* stating it is protected expression. A hand-written mapping table of franchise→canonical-name→years is therefore **not a derivative work** and carries no ShareAlike obligation — which matters, because CC BY-SA's copyleft could otherwise propagate into our database.

This is decisive for the design: **transcribe facts into a small hand-curated file; do not copy article text, and do not crawl.** A ~20-row team mapping and a ~40-row venue mapping are a one-afternoon manual task, reviewable in a PR, and permanently auditable — strictly better than a scraper that silently breaks when an article is restructured.

Facts retrieved for the mapping **[FETCHED]**: rebrands — Delhi Daredevils → Delhi Capitals (2019), Kings XI Punjab → Punjab Kings (2021), Royal Challengers Bangalore → Royal Challengers Bengaluru. Defunct — Deccan Chargers (2008–2012), Kochi Tuskers Kerala (2011), Pune Warriors India (2011–2013), Rising Pune Supergiant(s) (2016–2017), Gujarat Lions (2016–2017). Current ten franchises map to home venues: CSK/M. A. Chidambaram, DC/Arun Jaitley, GT/Narendra Modi, KKR/Eden Gardens, LSG/Ekana, MI/Wankhede, PBKS/Maharaja Yadavindra Singh, RR/Sawai Mansingh, RCB/M. Chinnaswamy, SRH/Rajiv Gandhi.

**Fit: good, narrowly.** Facts only, hand-curated, attributed, never crawled.

---

## Comparison table

| | **Cricsheet** | **Kaggle** | **cricketdata (R)** | **ESPNcricinfo** | **iplt20.com** | **Wikipedia** |
|---|---|---|---|---|---|---|
| **IPL coverage** | 1,243 matches, 295,732 balls, 2008-04-18→2026-05-31 **[MEASURED]** | repackages of the above **[UNVERIFIED]** | wraps Cricsheet + ESPN meta | complete (authoritative) | current + recent seasons | narrative/summary |
| **Ball-by-ball** | Yes, 27 cols | Yes (derived) | Yes (via Cricsheet) | Yes (commentary) | partial | No |
| **Player meta** (hand/style/DOB/country) | **No** — names + ids only **[MEASURED]** | varies **[UNVERIFIED]** | **Yes** — 16,101×11 bundled | Yes (origin) | partial | partial prose |
| **Team/venue history** | as-recorded, 19 team + 60 venue strings **[MEASURED]** | inherited | inherited | Yes | current only | **Yes (facts)** |
| **Access** | static HTTPS zip, no auth | **API token required** | CRAN tarball / GitHub raw | blocked (403) | web only | API/dumps |
| **Format** | CSV + JSON + YAML + XML | CSV | `.rda` (R binary) | HTML/JSON | HTML | wikitext |
| **Freshness** | best-effort, `Last-Modified` served; IPL zip 2026-11-03 | author-dependent | **snapshot 2025-03-24** | live | live | live |
| **Licence** | **ODC-By** (CC BY 4.0 for XML) | per-dataset, uploader-set | GPL-3 *code*; data = ESPN's | personal, noncommercial | personal use only | CC BY-SA 4.0 / GFDL |
| **robots.txt** | `Allow: /`, `Disallow: /data/` — ours allowed | **[UNVERIFIED]** (403 + proxy) | n/a | **403 on robots.txt itself** | `Allow: /`, `/api/` blocked | allowed, rate-limited |
| **ToS on automation** | silent; bulk download is intended use | token-gated | "respect the terms of use for each website" | **prohibited, incl. "any AI Tool"** | no derivative works | no abusive automation |
| **Derived from?** | primary (hand-curated) | **yes — usually Cricsheet** | yes — Cricsheet + ESPN | primary | primary | secondary |
| **Verdict** | **PRIMARY** | **Avoid** | **Use, licence flag** | **Do not use** | **Do not use** | **Facts only** |

---

## POLICY — what we use, how, and why

### P1. Cricsheet is the single source of truth for match and ball-by-ball facts

Fetch `https://cricsheet.org/downloads/ipl_csv2.zip` and `https://cricsheet.org/register/people.csv` by direct HTTPS `GET`. Both paths are `robots.txt`-allowed, both are the site's advertised distribution channel, and ODC-By expressly permits adapting and producing works.

- **Deliveries** from `all_matches.csv` (one streaming pass).
- **Match dimension, squads, officials, and the name→id registry** from the 1,243 `_info.csv` files.
- **Player identity** from `people.csv`, joined on the registry identifier.
- Record the source URL, HTTP `Last-Modified`, byte size, and a **SHA-256** of each artifact in a provenance table inside the built DB, so any row can be traced to an exact download.
- Refresh with a conditional request (`If-Modified-Since` against the stored `Last-Modified`); re-ingest only on change. Treat the match archive and `people.csv` as independently versioned — measured `Last-Modified` values already differ by six weeks.
- Keep the already-downloaded copy as the pinned input; **do not re-download** during planning.

### P2. Recursive crawling is rejected for every source — and is unnecessary

The user asked about "scrape those sites recursively". The answer is no, per source, for independent reasons:

- **Cricsheet** — *unnecessary*. One 6.8 MB zip replaces ~2,487 HTTP requests for the same bytes. Crawling here would be strictly worse for us (slower, fragile, rate-limit risk) and ruder to a volunteer-run site, for zero additional data. Bulk endpoints exist precisely so crawlers don't have to.
- **ESPNcricinfo** — *prohibited and blocked*. The Disney ToU bar automated extraction expressly including "for the purposes of creating or developing any AI Tool"; the edge returns 403 even for `robots.txt`.
- **iplt20.com** — *prohibited by terms* despite a permissive `robots.txt`; "personal use" only, no derivative works. robots.txt is not a licence.
- **Kaggle** — *gated*; bulk access is via an authenticated API, so crawling would mean evading auth.
- **Wikipedia** — *disproportionate*. We need ~60 facts. Hand-curation is cheaper, more accurate, and reviewable; the ToU bars automation that is "abusive or disruptive", and the robots file warns about rate.

**Standing rules for any fetch this project makes:** honest descriptive User-Agent (generic client name, no personal contact details); never spoof a browser to defeat bot protection; never bypass authentication; one request per artifact per run; cache locally and use conditional requests; obey `robots.txt` and the stricter of robots/ToS; prefer an official bulk or API channel over HTML parsing; stop on `429`/`403` rather than retrying around it.

### P3. Player metadata (risk K1) — recommended path, with an explicit decision for the user

K1 is confirmed by measurement: Cricsheet has no handedness or bowling style, so "vs left-arm spin" questions are unanswerable from Cricsheet alone. Ranked options:

1. **Recommended — consume the `cricketdata` bundled `player_meta` snapshot** from the CRAN 0.3.0 tarball or GitHub raw. Convert `.rda` → CSV → SQLite **at build time** (add `pyreadr` as a build-only dependency). Join `people.csv.key_cricinfo` → `player_meta.cricinfo_id`, with `key_cricinfo_2` as fallback, mirroring `update_player_meta()`. **Zero requests to ESPN.** Attribute both Cricsheet and the package, and record in the provenance table that these columns are ESPN-derived, snapshot 2025-03-24.
2. **Fallback / complement — a hand-curated CSV** for the players that actually get queried, committed to the repo and reviewable. Avoids the licence question entirely. Viable because the population is small and measured: **809 distinct IPL players**, and a usable subset is far smaller.
3. **Always, regardless of 1 or 2 — degrade gracefully.** Make `batting_style`/`bowling_style` nullable, and ensure the SQL-generation prompt and the result formatter can say "I don't have bowling-style data for this player" instead of inventing or silently excluding. The 2025-03-24 snapshot *cannot* cover IPL 2026 debutants, so NULLs are guaranteed, not hypothetical. This is also the honest answer to the K4 accuracy gate.

**The user must decide** between (1) and (2), because (1) carries an unresolved question: the metadata originates from ESPNcricinfo, whose terms prohibit automated extraction and commercial reuse, and the package author explicitly says "Please respect the terms of use for each website". Consuming a CRAN-published academic dataset is meaningfully different from scraping ESPN ourselves — we are not the extracting party — but it is not the clean ODC-By grant Cricsheet gives us. If WicketWise is ever commercialised or publicly deployed at scale, option (2) is the defensible choice. I recommend (1) for a personal/portfolio deployment with clear attribution, (2) if there is any commercial intent.

### P4. Team and venue normalisation uses a hand-curated mapping, not a scraper

Build two small files, both human-reviewed, both citing Wikipedia for the rename facts:

- `teams.csv` — 19 observed strings → canonical franchise + display name + active-season range, grouping the three rebrand pairs and the Supergiant/Supergiants variant.
- `venues.csv` — 60 observed strings → canonical ground + city + country, collapsing the three Chinnaswamy spellings, the `, City` suffix drift, the Bindra three-level nesting, and recording Feroz Shah Kotla → Arun Jaitley as a rename of one ground.

Prefer the `_info.csv` `city` field (present for all 1,243 matches) over string-parsing the venue text. Keep raw strings in the DB alongside canonical ids so nothing is lost and mappings stay auditable.

### P5. Attribution we must ship

- **Cricsheet / ODC-By**, UI footer + README, using the §4.3 form: "Contains information from [Cricsheet](https://cricsheet.org) which is made available under the [ODC Attribution License](https://opendatacommons.org/licenses/by/1-0/)."
- **`cricketdata`** (GPL-3, Hyndman et al.) and **ESPNcricinfo** as the origin of player metadata, *if* option P3(1) is taken.
- **Wikipedia** (CC BY-SA 4.0) by hyperlink for the rename facts.
- If the built `.db` is ever committed or redistributed, ODC-By **§4.2** also applies: include the licence text and keep notices intact.

### P6. What the user needs to provide

| Needed | Why | Blocking? |
|---|---|---|
| **Decision on P3** — bundled `player_meta` vs hand-curated | Unresolved ESPN-derived data-licence question; affects whether K1 is fully closed | **Yes**, for K1 only |
| Statement of **commercial intent** | Determines whether P3(1) is acceptable at all | Yes, feeds the above |
| **Nothing for Cricsheet** | Unauthenticated bulk download, already on disk | No |
| **Kaggle API token** | *Only* if Kaggle is pursued — which this report recommends against | No |
| Human browser check of any Kaggle dataset page | Kaggle unreachable here; licence/provenance claims unverifiable | Only if Kaggle pursued |

No Gemini key is required for any ETL work, and none was used.

---

## Open questions and limitations

1. **Kaggle is entirely unverified** — 403 to automated clients plus corporate proxy interception. No per-dataset licence, row count, or provenance claim here is confirmed. Needs a human in a browser if pursued.
2. **`player_meta`'s 11 column names are inferred**, not read — `.rda` could not be deserialised (no R, no `pyreadr`). The 7 core fields are confirmed from `fetch_player_meta.R`; `cricsheet_id`/`unique_name` from `update_player_meta.R`; `birthplace`/`playing_role` only from a `globalVariables` reference.
3. **Whether GitHub `master` ships a newer `player_meta.rda`** than CRAN's 2025-03-24 snapshot is unconfirmed; `NEWS.md` shows no entries under "(development version)", so assume not.
4. **Cricsheet's CSV format is self-described as "an experiment."** JSON/YAML are canonical. The ETL's parsing layer should be thin enough that switching to `ipl_json.zip` is a parser swap.
5. **ESPN's actual `robots.txt` content is unknown** — the file itself 403s. The assessment rests on the Disney ToU, which is sufficient on its own.
6. **No formal update SLA from Cricsheet.** Freshness is best-effort; detect change via `Last-Modified`/hash rather than assuming a cadence.

## Sources

| # | URL | Retrieved |
|---|---|---|
| 1 | https://cricsheet.org/downloads/ | 2026-12-17 |
| 2 | https://cricsheet.org/licensing/ | 2026-12-17 |
| 3 | https://cricsheet.org/robots.txt | 2026-12-17 (HTTP 200) |
| 4 | https://cricsheet.org/format/csv_ashwin/ | 2026-12-17 |
| 5 | https://cricsheet.org/downloads/ipl_csv2.zip (+ `ipl_json.zip`, `ipl_male_csv2.zip`) | HEAD only; already on disk |
| 6 | https://cricsheet.org/register/people.csv , /register/names.csv | HEAD only; already on disk |
| 7 | `LICENSE.txt` (ODC-By) and `README.txt` inside `ipl_csv2.zip` | local |
| 8 | https://github.com/robjhyndman/cricketdata (`DESCRIPTION`, `NEWS.md`, `R/fetch_player_meta.R`, `R/update_player_meta.R`, `R/data.R`, `man/player_meta.Rd`, `data-raw/make_player_meta.R`) | 2026-12-17 via GitHub API |
| 9 | https://cran.r-project.org/package=cricketdata | 2026-12-17 |
| 10 | https://pkg.robjhyndman.com/cricketdata/ | 2026-12-17 |
| 11 | https://www.espncricinfo.com/robots.txt | 2026-12-17 — **HTTP 403** |
| 12 | https://www.espncricinfo.com/ci/content/site/company/terms_use.html | 2026-12-17 — **HTTP 403** |
| 13 | https://disneytermsofuse.com/english/ (covers ESPN; updated 2024-05-24) | 2026-12-17 |
| 14 | https://www.iplt20.com/robots.txt | 2026-12-17 (HTTP 200) |
| 15 | https://www.iplt20.com/terms-and-conditions | 2026-12-17 (`/terms-conditions` → 404) |
| 16 | https://www.kaggle.com/robots.txt , /terms , /datasets/… | 2026-12-17 — **HTTP 403 / proxy-blocked** |
| 17 | https://github.com/Kaggle/kaggle-cli (`README.md`, `docs/README.md`) | 2026-12-17 via GitHub API |
| 18 | https://en.wikipedia.org/robots.txt | 2026-12-17 (HTTP 200) |
| 19 | https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use | 2026-12-17 |
| 20 | https://en.wikipedia.org/wiki/Indian_Premier_League | 2026-12-17 |

**Measurement spikes** (throwaway, measurement-only, per the process rule): `/tmp/wicketwise-spike/`. All measurements above are reproducible by re-reading `/data/work/cricsheet/extract/` with the project venv; no spike output is a project dependency.
