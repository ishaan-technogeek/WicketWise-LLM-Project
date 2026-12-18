# WicketWise data profile — measured numbers

Planning artifact. Nothing in `python_backend/`, `src/` or any tracked file was changed.
Measurement spikes live in `/tmp/wicketwise-spike/` (`scripts/`, `out/`, `db/`) and are throwaway.

- Date of profiling: 2026-12-17
- Python: `/Users/ishaan_gupta@optum.com/WicketWise-LLM-Project/.venv/bin/python` (3.14.6), run with `-I`
- Hardware for timings: Apple M4 Pro / macOS 26.7.3, local SSD. **Render free is 0.1 CPU share, so every
  timing below is a lower bound** — treat wall-clock numbers as ratios between designs, not as production SLOs.
- Sources (not re-downloaded):
  - `/Users/ishaan_gupta@optum.com/WicketWise-LLM-Project/data/raw/cricsheet/2026-12-17/ipl_csv2.zip`
  - `/Users/ishaan_gupta@optum.com/WicketWise-LLM-Project/data/work/cricsheet/extract/` (already unzipped)
  - `/Users/ishaan_gupta@optum.com/WicketWise-LLM-Project/data/raw/cricsheet/2026-12-17/people.csv`
  - `/Users/ishaan_gupta@optum.com/WicketWise-LLM-Project/python_backend/wicketwise.db`

---

## A. Cricsheet CSV2 archive

### A.0 File inventory and sizes

| Item | Value |
|---|---|
| `ipl_csv2.zip` | 6,856,404 B (6.86 MB) |
| Extracted total | 94,982,115 B (94.98 MB) — **13.9x expansion** |
| Entries in `extract/` | 2,489 = 1,243 `<id>.csv` + 1,243 `<id>_info.csv` + `all_matches.csv` + `README.txt` + `LICENSE.txt` |
| `all_matches.csv` | 45,512,585 B (45.51 MB) |
| Sum of 1,243 per-match ball CSVs | 45,864,071 B (45.86 MB) |
| Sum of 1,243 `_info.csv` | 3,476,627 B (3.48 MB) |
| `README.txt` / `LICENSE.txt` | 108,855 B / 19,977 B (ODC-By 1.0) |
| Per-match ball CSV size | min 3,524 B, median 36,921 B, max 51,583 B |
| `people.csv` | 1,208,905 B, 19,065 data rows, 22 columns |

Byte delta between the two delivery representations is **351,486 B = 1,242 x 283** — exactly the 283-byte
header line repeated in each extra file. There is no other content difference.

### A.1 `all_matches.csv` == union of per-match delivery CSVs (confirmed)

| Check | Result |
|---|---|
| Rows in `all_matches.csv` | **295,732** |
| Sum of rows across 1,243 per-match CSVs | **295,732** (delta 0) |
| Distinct `match_id` in each | 1,243 / 1,243; set difference **empty both ways** |
| Matches with a row-count mismatch | **0** |
| Matches whose rows differ in *order* from `all_matches.csv` | **0** |
| Header variants across the 1,243 per-match files | **1**, byte-identical to `all_matches.csv` header (27 columns) |
| SHA-256 over sorted rows, per-match union | `35eccfc36f803bd5cbb78bdab9092c3d251950fd97b8351773ed66c937486397` |
| SHA-256 over sorted rows, `all_matches.csv` | `35eccfc36f803bd5cbb78bdab9092c3d251950fd97b8351773ed66c937486397` — **equal** |
| SHA-256 of `all_matches.csv` in file order | `37cfb11e5d6c11402d59817cbbad85b6407332c9a8da9fd10106b1569fe12c70` |

**Conclusion: `all_matches.csv` is the concatenation of the per-match delivery files, same rows, same order.
There is zero information in the 1,243 per-match ball CSVs that `all_matches.csv` lacks.**
The per-match `_info.csv` files are a different story (section A.2) — they are not optional.

Column set (27), vs the 22 the README documents:

```
match_id, season, start_date, venue, innings, ball, actual_delivery, batting_team, bowling_team,
striker, non_striker, bowler, runs_off_bat, extras, wides, noballs, byes, legbyes, penalty,
non_boundary, wicket_type, player_dismissed, other_wicket_type, other_player_dismissed,
fielder_1, fielder_2, fielder_3
```

`actual_delivery`, `non_boundary`, `fielder_1..3` are **undocumented in README.txt** (the README still describes
the older 22-column layout). Do not rely on the README as the schema contract.

**`ball` vs `actual_delivery` — the two numbering schemes differ on 35,647 rows (12.1%).**
`ball` is `over.sequence_within_over` counting every delivery bowled including re-bowls;
`actual_delivery` is `over.legal_ball_number` (1..6). Worked example, match 1082591 innings 1 over 17:

```
ball=17.1 actual=17.1            runs=6
ball=17.2 actual=17.2            runs=1
ball=17.3 actual=17.3  wide=1    runs=0
ball=17.4 actual=17.3  wide=1    runs=0
ball=17.5 actual=17.3            runs=4
ball=17.6 actual=17.4            runs=1
ball=17.7 actual=17.5            runs=2
ball=17.8 actual=17.6            runs=1
```

Fraction histograms: `ball` reaches .11 (`{1:47790, 2:47667, 3:47549, 4:47422, 5:47259, 6:47103, 7:9028,
8:1581, 9:284, 10:42, 11:7}`); `actual_delivery` is capped at .6 except for 4 anomalous rows
(`{1:49849, 2:49476, 3:49336, 4:49234, 5:49019, 6:48814, 7:4}`).
Only 1,938 of the 35,647 differing rows carry a wide/no-ball themselves — the rest are the *downstream*
deliveries in an over that already had one. A pipeline that stores only one of the two columns cannot
reconstruct the other.

### A.2 Facts that exist ONLY in `<id>_info.csv`

Row counts / match coverage across the 1,243 info files (`version` is `2.4.0` in all 1,243):

| info key | rows | matches covered | notes |
|---|---|---|---|
| `registry,people` | 34,293 | 1,243 | **967 distinct names -> 964 distinct ids** |
| `player` (squad rows) | 27,909 | 1,243 | 22-25 per match; see impact-player signal |
| `team` | 2,486 | 1,243 | gives team1/team2 **in toss order** |
| `umpire` | 2,486 | 1,243 | 2 on-field umpires per match |
| `date` | **1,245** | 1,243 | 2 matches carry 2 dates (reserve day) |
| `balls_per_over`, `team_type`, `gender`, `season`, `event`, `match_id`, `match_type`, `overs`, `venue`, `city`, `toss_winner`, `toss_decision`, `match_referee` | 1,243 each | 1,243 | all constant-ish: `balls_per_over=6`, `team_type=club`, `gender=male`, `event=Indian Premier League`, `match_type=T20`, `overs=20` |
| `registry,venues` | 1,243 | 1,243 | **41 distinct names -> 36 distinct ids** |
| `tv_umpire` | 1,239 | 1,239 | |
| `target_overs`, `target_runs` | 1,237 | 1,237 | DLS/revised target; format is `<innings>,<value>` |
| `player_of_match` | 1,234 | 1,234 | 9 missing == the 9 no-results |
| `reserve_umpire` | 1,219 | 1,219 | |
| `winner` | 1,218 | 1,218 | 25 missing == 16 ties + 9 no-results |
| `match_number` | 1,169 | 1,169 | 74 missing (playoffs/final have no league number) |
| `winner_wickets` | 660 | 660 | 660 + 558 = 1,218 ✓ |
| `winner_runs` | 558 | 558 | |
| `super_over` | **34** | **16** | one row per super-over innings number, e.g. `info,super_over,3` |
| `outcome` | 25 | 25 | `tie` 16, `no result` 9 |
| `method` | 23 | 23 | all `D/L` |
| `eliminator` | 16 | 16 | the team that won the super over |

**Only in info files** (absent from every delivery row): toss winner/decision, winner, margin
(`winner_runs`/`winner_wickets`), `outcome`, `method`, `eliminator`, `player_of_match`, umpires (on-field,
TV, reserve), `match_referee`, `city`, `match_number`, `target_runs`/`target_overs`, `super_over` innings
markers, squads (`player`), and the two **registries** (people ids, venue ids).
**Present in both**: `season`, `start_date`/`date`, `venue`, the two team names.

**There is no team registry.** Team names have no stable identifier anywhere in the archive — the only
entities with ids are people and venues. Team identity must be modelled by the ETL.

### A.3 Delivery-level distributions

| Metric | Value |
|---|---|
| Deliveries | 295,732 |
| Matches | 1,243 |
| Innings rows | 2,514 (max 136 deliveries in one innings) |
| Date range | 2008-04-18 .. **2026-05-31** |
| Total runs (bat + extras) | 401,738 |
| Distinct venue strings in delivery rows | **60** |
| Distinct players in delivery rows | 808 (739 strikers, 578 bowlers) |
| `innings` distribution | 1: 153,254 / 2: 142,303 / 3: 86 / 4: 77 / 5: 8 / 6: 4 |
| `runs_off_bat` | 0: 116,759 / 1: 109,492 / 2: 18,338 / 3: 843 / 4: 34,447 / 5: 74 / 6: 15,779 |
| Over-number histogram | over 0: 15,788 ... over 19: 11,238 (max over number **19**, 0-based) |

Per season (season label is a *string*, not a year — three labels are split-year):

| season | matches | deliveries | first date | last date |
|---|---|---|---|---|
| 2007/08 | 58 | 13,489 | 2008-04-18 | 2008-06-01 |
| 2009 | 57 | 13,606 | 2009-04-18 | 2009-05-24 |
| 2009/10 | 60 | 14,498 | 2010-03-12 | 2010-04-25 |
| 2011 | 73 | 17,013 | 2011-04-08 | 2011-05-28 |
| 2012 | 74 | 17,767 | 2012-04-04 | 2012-05-27 |
| 2013 | 76 | 18,177 | 2013-04-03 | 2013-05-26 |
| 2014 | 60 | 14,300 | 2014-04-16 | 2014-06-01 |
| 2015 | 59 | 13,652 | 2015-04-08 | 2015-05-24 |
| 2016 | 60 | 14,096 | 2016-04-09 | 2016-05-29 |
| 2017 | 59 | 13,862 | 2017-04-05 | 2017-05-21 |
| 2018 | 60 | 14,286 | 2018-04-07 | 2018-05-27 |
| 2019 | 60 | 14,312 | 2019-03-23 | 2019-05-12 |
| 2020/21 | 60 | 14,559 | 2020-09-19 | 2020-11-10 |
| 2021 | 60 | 14,425 | 2021-04-09 | 2021-10-15 |
| 2022 | 74 | 17,912 | 2022-03-26 | 2022-05-29 |
| 2023 | 74 | 17,863 | 2023-03-31 | 2023-05-29 |
| 2024 | 71 | 17,103 | 2024-03-22 | 2024-05-26 |
| 2025 | 74 | 17,285 | 2025-03-22 | 2025-06-03 |
| 2026 | 74 | 17,527 | 2026-03-28 | 2026-05-31 |

Note `2007/08` (not `2008`), `2009/10` (not `2010`), `2020/21` (not `2020`), and the 2021 season
spanning 2021-04-09..2021-10-15 (COVID split). Any `season = 2010` filter silently returns nothing.

### A.4 Edge-case counts

| Edge case | Count | Detail |
|---|---|---|
| Super-over matches | **16** | `innings > 2`. Season spread: 2009 1, 2009/10 1, 2013 2, 2014 1, 2015 1, 2017 1, 2019 2, 2020/21 4, 2021 1, 2025 1, 2026 1 |
| Double super over | **1** | match `1216517`, innings 3/4/5/6 = 6/6/8/4 deliveries |
| No result | 9 | `1178424, 1359519, 1473481, 1473492, 1473495, 1527685, 501265, 829763, 829813` |
| Tie (then super over) | 16 | every tie has an `eliminator` row |
| D/L applied | 23 | `1082648, 1136566, 1136578, 1136592, 1359476, 1370353, 1473493, 1529293, 336022, 336025, 392183, 392186, 392214, 501215, 501245, 501255, 733993, 829743, 829807, 980943, 980989, 980997, 980999` |
| Matches with no `target_runs` | 6 | all a subset of the 9 no-results (3 no-results *do* have a target) |
| `retired hurt` deliveries | 19 | in `wicket_type` |
| `retired out` deliveries | 6 | distinct from retired hurt; both must be excluded from bowler wickets |
| `retired not out` | 0 | label not used in this archive |
| `obstructing the field` | 4 | |
| Penalty-run deliveries | **2** (10 runs) | `335988` inn 2 ball 11.6 (5), `729309` inn 2 ball 4.2 (5) |
| Wide deliveries / wide runs | 9,876 rows / 11,795 runs | |
| No-ball deliveries / no-ball runs | 1,226 rows / 1,261 runs | |
| Bye / leg-bye deliveries | 745 / 4,406 | |
| Deliveries with **>1 extra type** | **28** | e.g. no-ball + byes on the same ball |
| `non_boundary = true` | 29 | all-run 4s/5s, i.e. 4 or 6 **not** off the bat reaching the rope |
| Dismissals total | 14,705 | of which 571 dismiss the **non-striker** (run outs) |
| `other_player_dismissed` rows | **0** | the second-dismissal columns are empty in the whole IPL archive |
| `fielder_1` / `_2` / `_3` populated | 10,721 / 532 / 13 | a dismissal can name up to 3 fielders |
| **Source anomalies: overs with 7 legal deliveries** | **4** | `1136564` (2018 inn2 over 11), `335994` (2007/08 inn2 over 10), `392198` (2009 inn2 over 10), `419155` (2009/10 inn1 over 18) |
| Legal deliveries per over | 6: 47,046 overs; 1-5: 736 overs (truncated/abandoned); 7: 4 | |

Dismissal-type counts: caught 9,321, bowled 2,460, run out 1,194, lbw 883, caught and bowled 410,
stumped 388, hit wicket 20, retired hurt 19, retired out 6, obstructing the field 4.

**Impact-player era (2023+) is unambiguous in the squad rows.** Squad (`player`) rows per match:

| season | 22 | 23 | 24 | 25 |
|---|---|---|---|---|
| 2008-2022 (every season) | all matches | 0 | 0 | 0 |
| 2023 | 0 | 9 | 64 | 1 |
| 2024 | 0 | 6 | 64 | 1 |
| 2025 | 1 | 5 | 67 | 1 |
| 2026 | 1 | 5 | 65 | 3 |

291 matches have >22 squad rows; all 291 are 2023 or later. The info file does **not** mark which listed
player was the impact substitute — only that more than 11 per side appeared. Derived "XI" semantics
therefore cannot be inferred from squad size alone for 2023+.
Cross-check: **0** delivery rows reference a striker/non-striker/bowler absent from that match's squad list.

### A.5 Team-name variants by season

19 distinct team strings. Seasons each name appears in:

| team string | seasons |
|---|---|
| Kolkata Knight Riders | 19 |
| Mumbai Indians | 19 |
| Chennai Super Kings | 17 |
| Rajasthan Royals | 17 |
| Royal Challengers Bangalore | 16 |
| Sunrisers Hyderabad | 14 |
| Kings XI Punjab | 13 |
| Delhi Daredevils | 11 |
| Delhi Capitals | 8 |
| Punjab Kings | 6 |
| Deccan Chargers | 5 |
| Gujarat Titans | 5 |
| Lucknow Super Giants | 5 |
| Pune Warriors | 3 |
| Royal Challengers Bengaluru | 3 |
| Gujarat Lions | 2 |
| Kochi Tuskers Kerala | 1 |
| Rising Pune Supergiants | 1 (2016) |
| Rising Pune Supergiant | 1 (2017) |

Rename boundaries: Delhi Daredevils -> Delhi Capitals at 2019; Kings XI Punjab -> Punjab Kings at 2021;
Royal Challengers Bangalore -> Royal Challengers Bengaluru at 2024; Rising Pune Supergiant**s** ->
Supergiant between 2016 and 2017 (a one-character change, not a real rebrand).
Deccan Chargers (through 2012) and Sunrisers Hyderabad (2013+) are separate franchises in the data.
Teams per season: 8 (2007/08-2010), 10 (2011), 9 (2012-2013), 8 (2014-2021), 10 (2022-2026).

### A.6 Venue-name variants — the delivery CSVs are NOT normalised

| Source | Distinct venue strings |
|---|---|
| `all_matches.csv` / per-match delivery CSVs | **60** |
| `<id>_info.csv` `info,venue` | **41** |
| `info,registry,venues` names | 41 (identical set to the info `venue` values, verified) |
| `info,registry,venues` **ids** | **36** |

**845 of 1,243 matches (68.0%) have a `venue` string in their delivery rows that differs from the `venue`
in their own `_info.csv`.** Example: match 1082595 delivery rows say `M.Chinnaswamy Stadium`, its info file
says `M Chinnaswamy Stadium, Bengaluru`.

17 of the 36 venue ids carry more than one delivery-row name variant. The worst:

| venue id | canonical name(s) in info | delivery-row variants |
|---|---|---|
| `f4fe4119` | `Punjab Cricket Association IS Bindra Stadium, Mohali, Chandigarh`; `Punjab Cricket Association Stadium, Mohali, Chandigarh` | 4 variants |
| `351ac0b1` | `M Chinnaswamy Stadium, Bangalore`; `... Bengaluru` | `M Chinnaswamy Stadium`, `M Chinnaswamy Stadium, Bengaluru`, `M.Chinnaswamy Stadium` |
| `5094a793` | `Rajiv Gandhi International Stadium, Uppal` | 3 variants |
| `6b0a6071` | `MA Chidambaram Stadium` | `MA Chidambaram Stadium`, `..., Chepauk`, `..., Chepauk, Chennai` |
| `eef26f35` | `Arun Jaitley Stadium`; `Feroz Shah Kotla, Delhi` | `Arun Jaitley Stadium`, `Arun Jaitley Stadium, Delhi`, `Feroz Shah Kotla` |
| `6f9052c3` | `Maharashtra Cricket Association Stadium, Pune`; `Subrata Roy Sahara Stadium, Pune` | 3 variants |
| `dea6641b` | `Narendra Modi Stadium, Ahmedabad`; `Sardar Patel Stadium, Motera, Ahmedabad` | 2 variants |
| `12c104c1` | `Sheikh Zayed Stadium, Abu Dhabi` | `Sheikh Zayed Stadium`, `Zayed Cricket Stadium, Abu Dhabi` |
| `98010cd2` | `Maharaja Yadavindra Singh International Cricket Stadium, New Chandigarh` | `..., Mullanpur`, `..., New Chandigarh` |
| `deae8c56` | `Andhra Cricket Association-Visakhapatnam District Cricket Association Stadium, Visakhapatnam` | `Dr. Y.S. Rajasekhara Reddy ACA-VDCA Cricket Stadium` (+ `, Visakhapatnam`) |

Even the canonical name is not a key: 5 of the 36 ids have **2 canonical names** (genuine stadium renames,
e.g. Feroz Shah Kotla -> Arun Jaitley). **`registry,venues` id is the only stable venue key in the archive**
— 36 real venues behind 60 raw strings.

City labels are also inconsistent: 5 venues carry >1 city label
(`M Chinnaswamy Stadium, Bengaluru` -> Bengaluru 39 / Bangalore 23; `Dr DY Patil Sports Academy, Navi Mumbai`
-> Mumbai 28 / Navi Mumbai 9; `Maharaja Yadavindra Singh ...` -> New Chandigarh 8 / Mohali 9), and
**51 matches have an empty `city`** (33 at Dubai International Cricket Stadium, 18 at Sharjah Cricket Stadium).

### A.7 Player naming — clean, if you key on the registry id

| Check | Result |
|---|---|
| Distinct registry **names** across all info files | **967** |
| Distinct registry **ids** | **964** |
| Names mapping to >1 id (same string, different people) | **0** |
| Ids mapping to >1 name (same person, different strings) | **3** |
| Registry ids missing from `people.csv` | **0 / 964** |
| IPL ids with a `key_cricinfo` | **964 / 964 (100%)** |
| IPL names that match neither `people.name` nor `people.unique_name` | **0** |
| `unique_name` collisions among the 964 IPL ids | **0** |
| Distinct names in delivery rows with >1 registry id | **0** |

The 3 ids with two name strings:

| id | names |
|---|---|
| `21d4e29b` | `NA Saini`, `Navdeep Saini` |
| `12314277` | `Arshad Khan`, `Arshad Khan (2)` |
| `d7423da1` | `S Arora`, `Salil Arora` |

`people.csv` context: 19,065 rows (all cricket, not just IPL), 22 columns, 19,019 with `key_cricinfo`,
1,321 with `key_bcci`, 366 rows where `name != unique_name`.

**Implication: `registry,people` id is a safe primary key; the scorecard name string is not (it would
produce 967 player rows for 964 people). Keying on the name is almost safe for this archive but is
not guaranteed to stay so — the `Arshad Khan (2)` disambiguator shows Cricsheet's own collision handling.**

---

## B. Legacy `python_backend/wicketwise.db`

File: 12,791,808 B (3,123 pages x 4,096 B). 22 real tables + `sqlite_sequence`/`sqlite_stat1`/`sqlite_stat4`.
No secondary indexes at all — only the 5 implicit `sqlite_autoindex_*` from composite primary keys.

| Table | Rows |
|---|---|
| `Ball_by_Ball` | 136,590 |
| `Batsman_Scored` | 133,097 |
| `Extra_Runs` | 7,469 |
| `Wicket_Taken` | 6,727 |
| `Player_Match` | 12,694 |
| `Match` | 577 |
| `Player` | 469 |
| `Umpire` | 52 |
| `Venue` | 35 |
| `City` | 29 |
| `Bowling_Style` | 14 |
| `Team` | 13 |
| `Country` | 12 |
| `Out_Type` | 9 |
| `Season` | 9 |
| `Extra_Type` | 5 |
| `Win_By` | 4 |
| `Rolee` | 4 |
| `Outcome` | 3 |
| `Batting_Style` | 2 |
| `Toss_Decision` | 2 |
| `sysdiagrams` | 1 (SQL Server leftover; dead) |

### B.1 Ball-level semantics (what maps to what)

- **`Over_Id` is 1-based, range 1..20.** Cricsheet's over number is **0-based, range 0..19**. Off-by-one.
- **`Ball_Id` is 1-based and counts every delivery including re-bowls, range 1..9.**
  Histogram: 1: 22,137 / 2: 22,085 / 3: 22,021 / 4: 21,969 / 5: 21,897 / 6: 21,825 / 7: 3,943 / 8: 615 / 9: 98.
  This is Cricsheet's **`ball`** column, **not** `actual_delivery`. The legacy DB has no legal-ball counter.
- Rows per over histogram: 6 -> 17,882 overs, 7 -> 3,328, 8 -> 517, 9 -> 98, plus 388 overs of 1-5 rows.
- Overs per innings: 20 -> 878 innings, 19 -> 104, 18 -> 52, ... 1 -> 12.
- **`Innings_No` goes 1..4** (1: 70,750, 2: 65,772, 3: 38, 4: 30). Innings 3/4 are super overs:
  6 matches. `Outcome.Outcome_Type = 'Superover'` flags exactly those 6. Cricsheet has 16 super-over
  matches (including an innings 5/6 double), so the legacy DB under-counts them 6 vs 16 purely because
  its window ends in 2016.
- `Striker_Batting_Position` (1..11) exists here and has **no Cricsheet equivalent** — batting position
  in Cricsheet must be derived from the order strikers first appear in an innings.
- Composite primary key `(Match_Id, Over_Id, Ball_Id, Innings_No)` on `Ball_by_Ball`, `Batsman_Scored`,
  `Extra_Runs` and `Wicket_Taken`. Every ball-level join in the few-shot corpus uses all four columns.

### B.2 Encoding losses in the legacy schema

- **`Batsman_Scored` has no row for 3,493 of the 136,590 `Ball_by_Ball` rows.** All 3,493 are **wide**
  deliveries (100% explained by a single `LEFT JOIN` breakdown). A naive `JOIN Batsman_Scored` therefore
  silently drops wides from balls-faced counts; the corpus does exactly this in 45 examples.
  Reverse orphans: 0. `Extra_Runs`/`Wicket_Taken` orphans: 0.
- **`Extra_Runs` PK can hold only one extra type per delivery.** Real cricket allows no-ball+byes;
  Cricsheet records 28 such deliveries archive-wide (1 inside the 2008-2016 window). The legacy schema
  cannot represent them.
- **`Wicket_Taken` PK allows one dismissal per delivery and `Fielders` is a single integer** — it cannot
  represent Cricsheet's `fielder_1..3` (532 rows with 2 fielders, 13 with 3).
- Extra types lookup: 1 legbyes, 2 wides, 3 byes, 4 noballs, 5 penalty. Row counts: wides 4,153,
  legbyes 2,357, noballs 579, byes 379, penalty 1. Runs: wides 5,161, legbyes 3,056, byes 680,
  noballs 612, penalty 5; total 9,514.
- Dismissal lookup (9 kinds): caught 3,954, bowled 1,251, run out 697, lbw 399, stumped 222,
  caught and bowled 187, retired hurt 8, hit wicket 8, obstructing the field 1. `Fielders` NULL in 1,860 rows.
  **`retired out` does not exist as an `Out_Type`** — Cricsheet has 6 of them (all post-2016).
- Total runs reconstructable: 165,961 (bat) + 9,514 (extras) = **175,475**.

### B.3 Lookup / dimension tables

- `Team` (13 rows): Kolkata Knight Riders, Royal Challengers Bangalore, Chennai Super Kings, Kings XI
  Punjab, Rajasthan Royals, Delhi Daredevils, Mumbai Indians, Deccan Chargers, Kochi Tuskers Kerala,
  Pune Warriors, Sunrisers Hyderabad, Rising Pune Supergiants, Gujarat Lions.
  **All 13 strings appear verbatim in Cricsheet** (this is what makes the match-level join in B.5 exact).
- `Venue` (35 rows) + `City` (29) + `Country` (12). **All 35 legacy venue names appear verbatim among the
  60 raw Cricsheet delivery strings**; Cricsheet adds one more for that window (`Brabourne Stadium, Mumbai`
  alongside `Brabourne Stadium`).
- `Season` (9 rows) carries `Season_Year`, `Man_of_the_Series`, `Orange_Cap`, `Purple_Cap`.
  **These three award columns have no Cricsheet equivalent at all.**
- `Umpire` (52 rows) has **no join table to `Match`** — the legacy DB knows umpire names but not who
  umpired what. Cricsheet has 2,486 umpire rows + reserve + TV + referee.
- `Rolee` (4): Captain, Keeper, Player, CaptainKeeper — **Cricsheet has no captain/keeper flag.**
- `Win_By` (4): runs, wickets, NO Result, Tie. `Outcome` (3): Result, No Result, Superover.
  `Toss_Decision` (2): field, bat.
- `Match` distributions: win type runs 261 / wickets 307 / Tie 6 / NO Result 3; outcome Result 568 /
  Superover 6 / No Result 3; 3 NULL `Match_Winner`, 9 NULL `Win_Margin`, 3 NULL `Man_of_the_Match`.
  Matches with no ball-by-ball rows: 0.

### B.4 `Player` attribute coverage — the only source for K1 risk

| Attribute | Coverage |
|---|---|
| `Player` rows | 469 |
| `DOB` NULL/empty | **0** |
| `Batting_hand` | **469 / 469 (100%)** — Right-hand bat 343, Left-hand bat 126 |
| `Bowling_skill` | 426 / 469 (**43 NULL, 9.2%**), 14 distinct styles |
| `Country_Name` (FK) | 469 / 469 |
| Duplicate `Player_Name` | 0 |
| `Ball_by_Ball` player ids absent from `Player` | 0 |
| `Player_Match` rows | 12,694 = **exactly 22 per match for all 577 matches** (no impact players in that era) |
| `Player_Match.Team_Id` NULL | 0 |

Bowling styles: Right-arm medium 104, Right-arm offbreak 81, Right-arm fast-medium 53, Slow left-arm
orthodox 44, Right-arm medium-fast 38, Legbreak 24, Legbreak googly 21, Right-arm fast 20, Left-arm
fast-medium 13, Left-arm medium 11, Left-arm medium-fast 8, Slow left-arm chinaman 5, Left-arm fast 3,
Right-arm bowler 1.

**This is the K1 risk quantified.** Cricsheet carries no handedness and no bowling type for anyone. The
legacy DB is the project's only holding of those attributes, and it covers **469 players** against
Cricsheet's **808 distinct players in delivery rows** (58.0%) / **964 registry people** (48.7%) —
and only for players active up to 2016.

### B.5 Match-level overlap with Cricsheet, 2008-2016

| Check | Result |
|---|---|
| Legacy matches | 577, 2008-04-18 .. 2016-05-29 |
| Cricsheet matches in the same date window | **577** |
| Matched on (date, exact team-name pair) | **577 / 577 (100%)** |
| Date matched but team names differed | **0** |
| No Cricsheet match on that date | **0** |
| Ambiguous (two Cricsheet matches for one key) | **0** |
| **`legacy.Match_Id - cricsheet.match_id`** | **`+5` for all 577** (offset histogram `{5: 577}`) |
| Legacy `Match_Id` range | 335,987 .. 981,024 |

So the legacy ids are Cricinfo ids shifted by a constant 5. The mapping is deterministic; the date+teams
join is only needed to *verify* it.

| Quantity | Cricsheet (2008-04-18..2016-05-29) | Legacy | Delta |
|---|---|---|---|
| Matches | 577 | 577 | 0 |
| Deliveries | **136,598** | 136,590 | **+8** |
| Wicket rows | **6,727** | 6,727 | **0** |
| Extras rows | **7,469** | 7,469 | **0** |
| Total runs | **175,528** | 175,475 | **+53** |

The 8 missing deliveries are one per match in 8 matches (legacy id / cricsheet id / date):
`336010/336005 2008-05-04`, `336029/336024 2008-05-18`, `419146/419141 2010-04-05`,
`419157/419152 2010-04-13`, `548339/548334 2012-04-22`, `548372/548367 2012-05-14`,
`729302/729297 2014-04-23`, `829742/829737 2015-04-19`.

Coverage summary: the legacy DB covers **46.4% of Cricsheet matches (577/1,243)** and **46.2% of
deliveries (136,598/295,732)**, and is missing all of 2016-06-01 onward (10 seasons, 666 matches,
159,134 deliveries).

### B.6 Player-name join legacy -> Cricsheet is the hard part

| Check | Result |
|---|---|
| Legacy `Player` name strings | 469 (**full names**: `Aakash Chopra`, `Abhishek Jhunjhunwala`) |
| Cricsheet player names in the 2008-2016 window | 467 (**scorecard initials**: `A Chopra`, `AA Jhunjhunwala`) |
| **Exact string overlap** | **61 (13.0%)** |
| Legacy-only strings | 408 |
| Cricsheet-only strings | 406 |

Porting `Batting_hand` / `Bowling_skill` / `DOB` from the legacy DB requires resolving 408 full names to
406 initial-form names. `people.csv` gives the target side a `key_cricinfo` for all 964 ids, so the
reliable route is legacy-name -> Cricinfo id (external lookup or manual table) -> `key_cricinfo` ->
registry id, **not** string similarity.

---

## C. Few-shot corpus dependency map

**Correction to the brief: `python_backend/data/text_to_sql_examples.json` holds 58 examples, not 34.**
After normalising string literals, those 58 collapse to **35 distinct SQL templates** — which is probably
where "34" came from.

| Corpus | Examples | Distinct questions | Indexed documents |
|---|---|---|---|
| `text_to_sql_examples.json` | 58 | 55 | 55 |
| `table_selection_examples.json` | 56 | 56 | 56 |
| Total | 114 | 111 | **111** (matches the `index_store.py` docstring) |

45 questions appear verbatim in both files. `examples.to_documents()` embeds **the question only**
(`gemini-embedding-001`, `embedding_dimensions=768`), `rag_k=4`.

### C.1 Near-duplication

58 examples -> 35 distinct literal-normalised SQL bodies. Four duplicate groups account for the gap:

| Group | n | Example ids |
|---|---|---|
| batsman career summary | 9 | ts-001..ts-009 (~3,040 chars each) |
| bowler career summary | 7 | ts-010..ts-016 (~2,907 chars each) |
| player highlight | 6 | ts-029..ts-034 |
| team-vs-team what-if | 5 | ts-024..ts-028 |

**27 of 58 examples (47%) are the same 4 SQL bodies with a different player/team name substituted.**
With `rag_k=4`, a question like "summary for X as a batsman" can consume all four retrieval slots on
copies of one template.

### C.2 Table usage

| Table | declared | detected in SQL | % of 58 examples |
|---|---|---|---|
| `Ball_by_Ball` | 46 | 46 | 79% |
| `Batsman_Scored` | 45 | 45 | 78% |
| `Player` | 45 | 45 | 78% |
| `Wicket_Taken` | 34 | 34 | 59% |
| `Country` | 22 | 22 | 38% |
| `Extra_Runs` | 18 | 18 | 31% |
| `Player_Match` | 17 | 17 | 29% |
| `Match` | 14 | 14 | 24% |
| `Team` | 13 | 12 | 21% |
| `Bowling_Style` | 11 | 11 | 19% |
| `Batting_Style` | 8 | 8 | 14% |
| `Season` | 7 | 5 | 9% |
| `Venue` | 3 | 2 | 3% |
| `City` | 3 | 2 | 3% |

**Never referenced by any example SQL (7 real tables):** `Extra_Type`, `Out_Type`, `Outcome`, `Rolee`,
`Toss_Decision`, `Umpire`, `Win_By` (plus `sysdiagrams`).
Four examples declare a table their SQL never touches — ts-021 (`Season`), ts-038 (`City`, `Venue`),
ts-052 (`Team`), ts-053 (`Season`); the reverse never happens (0).

Tables-per-example histogram: 2 tables -> 5 examples, 3 -> 3, 4 -> 10, 5 -> 27, 6 -> 4, 7 -> 9.

### C.3 Column usage

**62 of 90 columns are used.** Top references (table.column -> number of examples):

```
Batsman_Scored.Innings_No   45   Ball_by_Ball.Ball_Id      43   Extra_Runs.Match_Id      18
Player.Player_Name          45   Batsman_Scored.Ball_Id    42   Extra_Runs.Innings_No    18
Batsman_Scored.Runs_Scored  45   Wicket_Taken.Over_Id      32   Player_Match.Player_Id   17
Player.Player_Id            45   Wicket_Taken.Match_Id     32   Player_Match.Match_Id    17
Batsman_Scored.Match_Id     45   Wicket_Taken.Ball_Id      32   Extra_Runs.Over_Id       16
Ball_by_Ball.Match_Id       44   Wicket_Taken.Innings_No   32   Wicket_Taken.Kind_Out    15
Ball_by_Ball.Innings_No     44   Wicket_Taken.Player_Out   25   Extra_Runs.Ball_Id       15
Ball_by_Ball.Over_Id        44   Ball_by_Ball.Bowler       24   Match.Team_1 / Team_2    13
Batsman_Scored.Over_Id      43   Ball_by_Ball.Striker      23   Team.Team_Id / Name      12
Country.Country_Id          22   Player.Country_Name       22   Bowling_Style.*          11
Extra_Runs.Extra_Runs       18   Country.Country_Name      22   Batting_Style.*           8
Match.Match_Winner           8   Match.Toss_Winner          6   Match.Toss_Decide         6
Match.Win_Type               5   Season.Season_Year         5
```

**Never used (28 columns):** `Ball_by_Ball.Non_Striker`, `Ball_by_Ball.Striker_Batting_Position`,
`Ball_by_Ball.Team_Bowling`, `City.Country_id`, `Extra_Type.*`, `Match.Man_of_the_Match`,
`Match.Match_Date`, `Match.Win_Margin`, `Out_Type.*`, `Outcome.*`, `Player.DOB`, `Rolee.*`,
`Toss_Decision.*`, `Umpire.*`, `Win_By.*`, `sysdiagrams.*`.

Notably **`Match.Match_Date` is never used** — every date/season filter goes through `Season.Season_Year`
(5 examples). Any new schema must keep a season-year handle, not only a date.

### C.4 SQL shape

| Metric | Value |
|---|---|
| SQL length (chars) | min 337, median 1,580, max 3,044, mean 1,695 |
| Total corpus SQL | 98,313 chars (~27k tokens) |
| Total question+SQL | 103,547 chars (~29k tokens) |
| Question length | total 5,234 chars, mean 90, max 359 |

Feature use across 58 examples: `GROUP BY` 57, `LEFT JOIN` 38, `CASE WHEN` 37, `ROUND` 33, `DISTINCT` 25,
`ORDER BY` 25, subquery-in-`FROM` 22, `WITH`/CTE 21, `HAVING` 9.
**Zero** window functions (`OVER`), **zero** `LIMIT`, **zero** `strftime`, **zero** `LIKE`, **zero** `UNION`.
The corpus teaches no top-N idiom and no fuzzy name matching — both of which a question like
"top 5 run scorers in 2026" needs.

### C.5 Prompt cost of the current schema rendering

`build_schema_context().render()` emits every declared foreign key. The Kaggle schema declares absurd
self-referential FK sets, which dominate the prompt:

| Table | cols | declared FKs | rendered chars |
|---|---|---|---|
| `Wicket_Taken` | 7 | **19** | 1,302 |
| `Extra_Runs` | 6 | **17** | 1,186 |
| `Batsman_Scored` | 5 | **16** | 1,106 |
| `Match` | 13 | 10 | 833 |
| `Ball_by_Ball` | 10 | 6 | 593 |
| `Player` | 6 | 3 | 351 |
| `Player_Match` | 4 | 4 | 325 |
| `Team` | 2 | 0 | 69 |

The 5-table set used by ts-001 (`Ball_by_Ball`, `Batsman_Scored`, `Wicket_Taken`, `Player_Match`, `Player`)
renders **3,402 chars (~945 tokens)**, of which ~1,900 chars are the 35 junk FK lines on the three
ball-level tables. All 8 tables together: 5,765 chars (~1,600 tokens).

---

## D. SPIKE — SQLite capacity (measurement only)

Throwaway databases under `/tmp/wicketwise-spike/db/`, built by
`/tmp/wicketwise-spike/scripts/capacity_spike.py` and `capacity_spike2.py`.
Loads: `pragma journal_mode=off`, `synchronous=off`, `executemany`, then `VACUUM` + `ANALYZE`.

### D.1 Size and load time

**Design A — normalised, integer surrogate keys.**
Tables: `deliveries` 295,732 / `matches` 1,243 / `match_players` 27,909 / `players` 964 / `venues` 36 /
`teams` 19. 27 columns on `deliveries` including both `ball_in_over` and `legal_ball_in_over`.

| Stage | Size | Time |
|---|---|---|
| Loaded, no secondary indexes | **15.0 MB** | 0.73 s |
| + 10 secondary indexes | **35.0 MB** (+20.1 MB, **+134%**) | 0.30 s |
| + 3 rollup tables & their indexes | **36.2 MB** (+1.2 MB) | 0.35 s |
| gzip of the 35.0 MB file | 9.8 MB | |

**Design B — denormalised wide (team/player/venue names inline, i.e. a direct `all_matches.csv` load).**

| Stage | Size | Time |
|---|---|---|
| Loaded, no secondary indexes | **47.7 MB** (3.2x Design A) | 0.61 s |
| + 6 secondary indexes | **78.6 MB** (2.2x Design A with 10 indexes) | 0.37 s |
| gzip | 11.2 MB | |

Per-index cost on Design A, measured incrementally with `VACUUM` between each:

| Index | Delta | Running total |
|---|---|---|
| base (PK only) | — | 15.00 MB |
| `deliveries(match_id, innings, over_no, ball_in_over)` | **+4.76 MB** | 19.76 MB |
| `deliveries(striker_id)` | +3.21 MB | 22.97 MB |
| `deliveries(bowler_id)` | +3.21 MB | 26.18 MB |
| `deliveries(player_dismissed_id)` | +2.67 MB | 28.85 MB |
| `deliveries(batting_team_id)` | +2.92 MB | 31.77 MB |
| `deliveries(bowling_team_id)` | +2.92 MB | 34.68 MB |
| `matches(season_year)` | +0.02 MB | 34.70 MB |
| `matches(venue_id)` | +0.02 MB | 34.72 MB |
| `match_players(player_id)` | +0.28 MB | 35.00 MB |
| `players(name)` | +0.02 MB | 35.02 MB |

Every index on `deliveries` costs 2.7-4.8 MB; everything off `deliveries` is free (<=0.3 MB).

### D.2 Load memory — the Render-relevant number

| Loader style | Peak RSS |
|---|---|
| `list(csv.DictReader(...))` of `all_matches.csv` + all 1,243 info files | **485 MB** |
| Whole materialised spike process (both designs + indexes) | **591 MB** |
| Generator -> `executemany`, nothing materialised | **21.4 MB** (0.79 s for 295,732 rows) |

**A materialising ETL does not fit in Render free's 512 MB. A streaming ETL uses 4% of the box.**

### D.3 Query latency (Design A, warm, M4 Pro — lower bound for 0.1 CPU)

| Query | Time |
|---|---|
| Top-10 run scorers, all time (full `deliveries` scan + join) | 45 ms |
| Top-10 wicket takers (bowler-credited dismissal filter) | 33 ms |
| Strike rate vs one bowler (index seek on `bowler_id`) | **1 ms** |
| Per-season team runs (166 rows, scan + 2 joins) | 102 ms |
| Death-overs economy by bowler (`over_no >= 16`) | 30 ms |
| Cold connection open + top-10 run scorers | 42-45 ms |

Rollup tables (`innings_totals` 2,514 rows, `batting_innings` 18,842, `bowling_innings` 14,734; +1.2 MB)
turn the top-10 run scorers query from **45 ms into 4 ms (11x)**.

### D.4 Reference sizes

| Artifact | Size |
|---|---|
| `ipl_csv2.zip` (source) | 6.9 MB |
| Extracted CSV tree | 95.0 MB |
| Legacy `wicketwise.db` (577 matches, no indexes) | 12.8 MB |
| Design A, 1,243 matches, 10 indexes | 35.0 MB |
| Design A + rollups | 36.2 MB |
| Design B (denormalised) | 78.6 MB |

The new database is **2.7x the legacy file for 2.2x the matches and 2.2x the deliveries**, with 10 real
indexes the legacy file does not have.

---

## Spike hygiene

| Path | Purpose |
|---|---|
| `/tmp/wicketwise-spike/scripts/profile_cricsheet.py` | A.1-A.7 |
| `/tmp/wicketwise-spike/scripts/probe2.py`, `probe3.py` | venue/ball-numbering/target follow-ups |
| `/tmp/wicketwise-spike/scripts/profile_legacy.py`, `probe4.py` | B.1-B.6 |
| `/tmp/wicketwise-spike/scripts/fewshot_map.py` | C |
| `/tmp/wicketwise-spike/scripts/capacity_spike.py`, `capacity_spike2.py` | D |
| `/tmp/wicketwise-spike/db/*.sqlite` | throwaway measurement databases |
| `/tmp/wicketwise-spike/out/*.json` | raw profile dumps |

Scripts live outside the untrusted extract directory, take every path as an argument, and were run with
`python -I`. No secrets printed; no Gemini key exists or was needed.
