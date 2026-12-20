# ADR-0001: Cricsheet is the single source of truth for match and ball-by-ball facts

**Status**: Accepted (direction) — **not implemented.** The owner has accepted Cricsheet as the source,
but the app still serves the legacy 2008–2016 `python_backend/wicketwise.db`, and the data/RAG plan this
ADR belongs to is **awaiting owner approval** (`HANDOFF` §1). Plain `Accepted` would claim this ADR is
either implemented or restates something that is — neither is true — and would make it immutable, which
would foreclose the very source question the plan asks the owner to review. ADR-0008 is the only ADR in
this set that earns plain `Accepted`.
**Date**: 2026-12-18
**Area**: data
**Supersedes**: the implicit "whatever Kaggle export shipped" source of the legacy `wicketwise.db`

## Context

The shipped database is a legacy Kaggle "IPL Database" export: **577 matches, 2008-04-18 →
2016-05-29**. Against what Cricsheet publishes today that is 46.4% of the matches, 46.2% of the
deliveries, **0% of the last ten seasons**, and a schema that does not know Gujarat Titans or Lucknow
Super Giants exist.

The user named four candidate sources: Cricsheet, Kaggle, the `cricketdata` R package, and "scrape
those sites recursively". A source choice here is close to irreversible — the few-shot corpus, the
schema and every eval question bind to it.

## Decision Drivers

- **Coverage** through the 2026 season, at ball granularity.
- **A licence that permits redistributing a derived database**, because ADR-0009 commits one.
- **Stable identifiers** — a name string is not an identity (967 name strings map to 964 registry ids).
  Note that the registry is **not** a player registry: 148 of those ids are umpires and match referees,
  so the `player` dimension is the 812-name squad universe (DESIGN.md §Identity, ADR-0005).
- **A refresh that is detectable and reproducible**, not a manual re-download.
- **No scraping**, no credit card, no auth-gated download in CI.

## Considered Options

### Option 1: Cricsheet CSV2 archive + `people.csv`

- **Pros**: 1,243 matches / 295,732 deliveries, last match **2026-05-31**; ODC-By 1.0, which
  explicitly contemplates redistribution of a derived database; a `registry,people` id per player and
  a venue registry id — **the archive's only stable identifiers**; `people.csv` carries external ids
  including `key_cricinfo`; one 6.86 MB zip per refresh with `Last-Modified` and a SHA-256 to diff
  against.
- **Cons**: carries **no batter handedness and no bowling style for anyone** (risk K1); the CSV
  packaging is self-declared by Cricsheet as *"an experiment"*; volunteer-run, so no SLA.

### Option 2: Kaggle

- **Pros**: convenient one-off downloads; the legacy database came from there.
- **Cons**: auth-gated, so automated refresh means handling credentials in CI; licence varies per
  uploader and is often unstated; no player registry and no stable ids; no change feed. Crawling it
  would mean evading authentication.

### Option 3: `cricketdata` R package

- **Pros**: `player_meta` is 16,101 × 11 and is the only no-scrape route to handedness and bowling
  style; the snapshot is dated 2025-03-24 and costs **zero requests to ESPN**.
- **Cons**: the data is ESPNcricinfo-derived and the package author **explicitly declines to
  relicense it**; it is metadata only — no deliveries. It cannot be a primary source.

### Option 4: Recursive scraping (ESPNcricinfo, iplt20.com, Wikipedia)

- **Cons**: ESPNcricinfo's terms bar automated extraction *expressly including for developing an AI
  tool*, and the edge returns 403 even on `robots.txt`. iplt20.com is prohibited by its terms despite
  a permissive `robots.txt` — **`robots.txt` is not a licence**. And it is *unnecessary*: one 6.86 MB
  zip replaces roughly 2,487 requests for the same bytes, so crawling is slower, more fragile and
  ruder to a volunteer site for zero extra data.

## Decision

**Cricsheet's IPL CSV2 archive plus `people.csv` are the sole source of match and ball-by-ball
facts.** Every other source is either an enrichment behind its own decision (ADR-0012) or out of
scope. No scraping of any site, recursive or otherwise.

## Rationale

Only Cricsheet satisfies all five drivers at once. The decisive pair is *stable identifiers* and *a
licence that survives redistribution*: without registry ids the pipeline is forced back onto string
matching, and without ODC-By the committed artifact of ADR-0009 is not shippable. Kaggle fails both.
Scraping fails on terms, and would still fail on identity.

The handedness gap is real and is **not** solved by changing primary source — the legacy database has
`Batting_hand` for 469 players and `Bowling_skill` for 426, which is why ADR-0012 ports what it can
and marks the rest `'Unknown'`.

## Consequences

### Positive

- Coverage jumps from 577 to 1,243 matches and from 2016 to 2026 in one swap.
- Refresh becomes a conditional `GET` plus a hash comparison; no human decides when data is stale.
- Identity becomes an id, which is what makes ADR-0005 and the lexical resolver possible.

### Negative

- Batter handedness and bowling style are **lost relative to the legacy database** unless ported;
  measured ceiling is 461 of the 812 squad players (ADR-0012), leaving 41% of post-2016 deliveries with no
  handedness. The matchup feature (fr-7) stays a stretch goal.
- ODC-By imposes **two** obligations, not one: §4.3 attribution on published answers, and §4.2 —
  because we convey the database itself — the licence text and intact notices beside the artifact.

### Risks

- **Format change.** CSV2 is "an experiment"; JSON is Cricsheet's canonical form. Mitigation: the
  parser sits behind one interface, `version,2.4.0` is asserted in every info file, and swapping to
  `ipl_json.zip` is a parser swap rather than a rewrite.
- **Upstream revision of a published match.** Mitigation: per-artifact SHA-256 in `provenance`;
  changed ids are delete-and-reinsert inside one transaction.

## Implementation Notes

- Treat the archive as untrusted data: expand into its own new, empty directory, keep parsers
  elsewhere, pass paths as arguments, run readers with `python -I` (PROC-6, PROC-7).
- Fetch etiquette as a standing rule: honest descriptive User-Agent with **no personal contact
  details**, one request per artifact per run, conditional requests, obey the stricter of robots and
  ToS, stop on 403/429 rather than retrying around it.
- Attribution string (required on answers and beside the artifact):
  > Contains information from [Cricsheet](https://cricsheet.org) which is made available under the
  > [ODC Attribution License](https://opendatacommons.org/licenses/by/1-0/).

## Related Decisions

- [ADR-0002](0002-combined-csv-for-deliveries-info-files-for-matches.md) — which files inside the archive
- [ADR-0009](0009-committed-gzip-checksum-reproducibility.md) — redistributing the derived database
- [ADR-0012](0012-unknown-lookup-row-for-missing-attributes.md) — the handedness gap
- Register: `DATA-5` (the migration is a semantic-layer build), `PROD-8` (open data only, SLA worded
  as pipeline fidelity), `PROC-7` (downloaded data is untrusted)

## References

- `docs/design/data-and-rag/DESIGN.md` §Context, §Security and licensing
- `docs/research/data-sources-2026-12.md`
