# ADR-0010: Keep the retrieval index out of the LLM-facing database; do not widen the SQL guard

**Status**: Proposed
**Date**: 2026-12-18
**Area**: security / retrieval
**Note**: the "do not widen the guard" half restates `SEC-1`, which is already implemented. What is
new is *where the lexical index lives* as a result.

## Context

ADR-0007 adopts hybrid retrieval, which needs a lexical leg. SQLite FTS5 is the obviously better leg
for this deployment: **0.65 MB of index, zero new dependencies, zero resident RAM, 0.07–2.5 ms**, and
it is already compiled into the bundled SQLite 3.53.3.

But the shipped SQL guard **denies `MATCH`**. Measured: the query dies with
`authorizer denied action=19 target='data_version'`, because FTS5 requests `PRAGMA data_version`. And
`SEC-1` records that a PRAGMA-dependent query shape is *blocked by design* and **"that is the intended
trade"**.

The guard is four independent layers: (1) read-only URI on an absolute path, (2) a `set_authorizer`
allowlist permitting only `SQLITE_SELECT` / `SQLITE_READ` / `SQLITE_FUNCTION` and denying `ATTACH`,
`PRAGMA` and `load_extension`, (3) a single-statement `SELECT`/`WITH` prefix check, (4) a row cap, a
per-cell byte cap and a progress-handler watchdog.

## Decision Drivers

- nfr-7: the authorizer allowlist is **not widened**, and no retrieval structure lives in the database
  the generated SQL reads.
- The query text is written by a model that reads user input, so it is hostile input by construction.
- `ATTACH DATABASE` works on a read-only connection — verified during the audit — so `mode=ro` alone
  is **not** sufficient.

## Considered Options

### Option 1: Widen the authorizer to permit `PRAGMA data_version`, put FTS5 in the main database

- **Pros**: one file, one connection.
- **Cons**: reverses a recorded security decision to buy a retrieval convenience, and puts document
  bodies in a database that generated `SELECT`s can read — so a query could return corpus text as
  result rows. Candidate C took this path and it was a reason to reject it.

### Option 2: Drop the lexical leg; dense-only retrieval

- **Cons**: dense alone is measurably weak on this corpus — the discriminating tokens (`death overs`,
  `super over`, `2016`, `at Chinnaswamy`, `vs`) are exactly the ones embeddings blur.

### Option 3: A pure-Python BM25 leg in process

- **Pros**: no SQLite involvement at all.
- **Cons**: another resident structure on a 512 MB box, and code to maintain, to reproduce what FTS5
  already does in 0.65 MB.

### Option 4: FTS5 in a **separate file** behind a **separate connection**

- **Pros**: nfr-7 holds; no recorded decision is reversed; a generated `SELECT` cannot reach the
  document bodies. **A separate connection costs nothing — verified.**
- **Cons**: two database files to ship and keep in step.

## Decision

**FTS5 is adopted for the lexical leg, in a separate file behind a separate connection that the
text-to-SQL authorizer never sees. The SQL guard is not widened anywhere in this design.**

## Rationale

The guard's value is that each layer fails differently: the URI stops writes, the authorizer stops
filesystem reach, the prefix check stops stacked and shaped statements, the cap stops resource
exhaustion. Widening one layer to enable a *retrieval* feature spends a security property on something
that has a free alternative.

And the separation is not only about the authorizer. Keeping retrieval structures out of the
LLM-facing database means a generated query cannot return document bodies as result rows — a
containment property worth having independently of how the guard is configured.

## Consequences

### Positive

- `SEC-1` stands unchanged, so the audit trail stays coherent: nobody has to work out later whether the
  guard was loosened deliberately.
- The retrieval index becomes independently rebuildable and independently versioned.

### Negative

- Two SQLite files ship in the image, and a schema change touches both.
- A future *genuinely needed* query shape that depends on a PRAGMA is still blocked. That remains the
  intended trade: widen the allowlist deliberately, with a test for the new shape — **never by
  loosening the guard**.

### Risks

- **Silent zero recall.** A bare multi-term FTS5 `MATCH` is an implicit AND: measured, `death overs
  economy since 2020` returns **0 hits** conjunctively and 2 with an OR rewrite. A hybrid leg with
  this bug contributes nothing while *looking* like it works. Mitigation: OR-rewrite plus stop-words,
  and a **fixture test asserting non-zero hits on a fixed query set** — mandatory, not optional.
- The per-cell byte cap in layer 4 is **not optional**: without it, one row of
  `hex(zeroblob(120000000))` completes well inside the deadline and allocates more than the container
  has.

## Implementation Notes

- The FTS5 file is derived: rebuild it in the Docker layer alongside the indexes, never commit it.
- Fuse the two legs with **reciprocal rank fusion at `doc_id` level**, not score normalisation —
  cosine scores and BM25 scores are not on comparable scales.

## Related Decisions

- [ADR-0007](0007-index-only-nl-sql-pairs.md) — the hybrid retrieval this enables
- [ADR-0009](0009-committed-gzip-checksum-reproducibility.md) — what ships vs what is rebuilt
- Register: `SEC-1` (four layers), `DATA-2` (read-only, absolute path), `DATA-6` (row cap, watchdog),
  `LLM-8` (untrusted text never enters the system role)

## References

- `docs/design/data-and-rag/DESIGN.md` §Retrieval design and prompt assembly, §Security and licensing
