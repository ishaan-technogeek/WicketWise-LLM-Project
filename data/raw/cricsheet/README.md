# Cricsheet IPL snapshot — raw, immutable

**Attribution (required by the licence):** Contains information from [Cricsheet](https://cricsheet.org) which is made available under the [ODC Attribution License](https://opendatacommons.org/licenses/by/1-0/). The full licence text (ODC-By 1.0) ships alongside the data as `LICENSE.txt`.

That notice sentence is the project's **one canonical wording** — reproduced verbatim from [docs/planning/02-data-sources.md](../../../docs/planning/02-data-sources.md) §5.2(a). Do not reword it here: §9 of that document greps every carrier for this exact string.

This folder holds the **unmodified** files downloaded from Cricsheet, committed so every build of the WicketWise database is reproducible from git alone. Nothing here is edited by hand; a refresh adds a **new dated folder** next to this one.

## Snapshot `2026-12-17/`

| File | Source URL | Upstream `Last-Modified` | Size | SHA-256 |
|---|---|---|---|---|
| `ipl_csv2.zip` | <https://cricsheet.org/downloads/ipl_csv2.zip> | Tue, 03 Nov 2026 18:10:34 GMT | 6,856,404 B | `2c9e5da3d7c64e3e1655a3d30f7667728eadd43f6e6843cdab6fdbd974fb0d23` |
| `people.csv` | <https://cricsheet.org/register/people.csv> | Wed, 16 Dec 2026 17:11:17 GMT | 1,208,905 B | `3f1b3aebd4de828a6232fcd2766783fb6cbf7c50bb97a01628b572807fd93d84` |
| `LICENSE.txt` | extracted from `ipl_csv2.zip` | — | — | — |
| `SHA256SUMS` | checksums of the two data files | — | — | — |

Downloaded 2026-12-17; re-checked against upstream 2026-12-18 (same `Last-Modified` and size, so still current).

**What's inside `ipl_csv2.zip`** (Cricsheet "CSV2" format, 2,489 files, 94,982,115 B unzipped):
- `all_matches.csv` — every delivery of every match: **1,243 matches, 295,732 deliveries, 2008-04-18 → 2026-05-31**.
- `<match_id>.csv` — the same deliveries split per match (content-identical to `all_matches.csv`; verified by SHA-256 in [docs/research/data-profile-2026-12.md](../../../docs/research/data-profile-2026-12.md)).
- `<match_id>_info.csv` — per-match metadata that exists **only** here: toss, result and method, margins, player of the match, umpires, squads, and the player registry ids.
- `README.txt` — Cricsheet's column reference; `LICENSE.txt` — ODC-By.

**`people.csv`** — Cricsheet's player register: a stable `identifier` per person, display names, and cross-reference keys to other sources (e.g. `key_cricinfo`). It has **no** batting hand / bowling style / DOB / country (see risk K1 in [docs/product-analysis.md](../../../docs/product-analysis.md) and [docs/planning/02-data-sources.md](../../../docs/planning/02-data-sources.md)).

## Using it

Extract into the gitignored working folder (the 95 MB unzipped copy is deliberately **not** committed — it is byte-for-byte reproducible from the zip):

```bash
(cd data/raw/cricsheet/2026-12-17 && shasum -a 256 -c SHA256SUMS)   # verify the snapshot
mkdir -p data/work/cricsheet && unzip -oq data/raw/cricsheet/2026-12-17/ipl_csv2.zip -d data/work/cricsheet/extract
```

How this becomes the app's database is designed in [docs/design/data-and-rag/DESIGN.md](../../../docs/design/data-and-rag/DESIGN.md) and planned as tasks in [docs/planning/03-roadmap-and-tasks.md](../../../docs/planning/03-roadmap-and-tasks.md). **Status: not yet integrated** — the running app still uses the legacy 2008–2016 `python_backend/wicketwise.db` until those tasks are approved and built.

## Refreshing (new snapshot)

1. Download both URLs into `data/raw/cricsheet/<YYYY-MM-DD>/`, extract `LICENSE.txt`, write `SHA256SUMS`, add a row to the table above with the upstream `Last-Modified`.
2. Never overwrite an existing snapshot folder; the database build records which snapshot (and checksum) it was built from.
3. Fetch only these bulk files — Cricsheet's `robots.txt` allows `/downloads/` and `/register/`; crawling individual pages is unnecessary and is not part of this project's acquisition policy ([02-data-sources.md](../../../docs/planning/02-data-sources.md)).
