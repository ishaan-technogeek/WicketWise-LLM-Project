# data/

| Folder | In git? | What |
|---|---|---|
| `raw/` | **Yes** | Immutable, dated snapshots of third-party source data exactly as downloaded, with licence, checksums and provenance. Never edited; refreshes add a new dated folder. |
| `raw/cricsheet/` | Yes | Cricsheet IPL ball-by-ball archive + player register — see [raw/cricsheet/README.md](raw/cricsheet/README.md) (ODC-By: attribution required). |
| `work/` | **No** (gitignored) | Scratch for extracted/derived files (e.g. the 95 MB unzipped Cricsheet CSVs). Always rebuildable from `raw/`. |

The database the app actually serves is still `python_backend/wicketwise.db` (legacy Kaggle data, 2008–2016). Building the new 2008–2026 database from `raw/` is planned, not done — see [docs/HANDOFF.md](../docs/HANDOFF.md).
