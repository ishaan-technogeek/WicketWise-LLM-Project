# ADR-0014: Route segments, not React state or search params, carry feature identity

**Status**: Proposed — awaiting owner approval of [`../planning/05-frontend-ux-and-navigation.md`](../planning/05-frontend-ux-and-navigation.md); nothing implemented, `src/` untouched
**Date**: 2026-12-18
**Area**: frontend / navigation / accessibility
**Supersedes (in proposal)**: `FE-11` — "Dashboard stays a `useState` feature switch; no route segments"

## Context

`src/app/dashboard/page.tsx` is one 274-line `"use client"` page that selects between **eight**
features with `useState` (`:116`, `:125-128`, `:204`) and imports all eight panels at the top (`:1`,
`:20-27`). The navigation audit (`docs/design/navigation/current-state.md`, summarised in `05` §3)
found 15 navigation defects, and the observation that forced this ADR is that **nine of the high- and
medium-severity ones are a single problem wearing nine masks**:

| Id | Symptom | Evidence |
|---|---|---|
| N-01 | No feature is bookmarkable, shareable, reloadable or openable in a new tab | `dashboard/page.tsx:116`, `:125-128`, `:204` |
| N-02 | Browser **Back exits the dashboard to the login page**; Forward returns a reset dashboard | `dashboard/page.tsx:116`; `app/page.tsx:38` |
| N-03 | Zero `<Link>`/`<a>` navigation — `next/link` is never imported; no modifier-click, no middle-click, no prefetch | `app/page.tsx:4`, `dashboard/page.tsx:4` |
| N-07 | A `sidebar_state` cookie is written on every toggle and **nothing reads it** | write `ui/sidebar.tsx:92`; `dashboard/layout.tsx:21-23` |
| N-10 | No focus management and no announcement on feature switch; `<main>` is not focusable and has no live region | `dashboard/page.tsx:125-128`, `:188` |
| N-11 | `<h1>WicketWise</h1>` on every screen; `document.title` never changes | `dashboard/page.tsx:183`; `app/layout.tsx:4-7` |

Patching those individually — `?feature=` plus a hand-rolled history shim plus a hand-rolled announcer
— costs more than adopting the one mechanism that provides all six.

`FE-11` decided the opposite in the refactor, and decided it correctly on the facts it had: route
segments are "a structural rewrite of a 274-line page for no correctness gain", and the a11y,
responsive and pending defects on that page were all fixed without them. `FE-11` named its own revisit
trigger: **"if shareable deep links become a requirement."** The owner subsequently asked for better
navigation and shareable results. **The trigger fired.** This ADR exists because of it, not in spite of
it.

## Decision Drivers

- WCAG 2.4.3 (focus order) and 4.1.2 (name/role/value) are violated today, and `FE-13` makes
  accessibility a first-class acceptance gate, not polish.
- The work must decompose into **junior-sized, independently revertible units** for small subagents
  against disjoint file sets (`PROC-5`).
- The just-finished refactor must not be put at risk by a single large cut-over.
- No new runtime dependency (`DEP-1`'s exclusion discipline).

## Considered Options

Both candidates were specified in full before scoring: `docs/design/navigation/option-routes.md` and
`docs/design/navigation/option-workspace.md`. Both put the URL in charge, both split the theme tokens,
both fix the sidebar primitive, both hoist transcripts into a layout provider. They differ only on
*where feature identity lives*.

### Option 1: Route segments — `/dashboard/<slug>`

- **Pros**: a unique `<h1>` and a changing `document.title` per segment; real `aria-current="page"`
  from `usePathname()`; native Back/Forward; prefetch; per-segment `loading.tsx` / `error.tsx`; code
  splitting — **all from one mechanism, with no new dependency**. The repeated unit is "one folder, one
  `page.tsx`, one island": 12 steps, 8×S + 4×M, mechanical and reviewable.
- **Cons**: more files (8 segments × up to 3 convention files). The dashboard becomes **crawlable for
  the first time**, so `robots: { index: false, follow: false }` must ship *in the cut-over commit*. A
  bad URL becomes a 404 rather than a silent no-op. Weaker on mobile than a bottom tab bar, and weaker
  on discoverability than a command palette.

### Option 2: Workspace page — `/dashboard?tool=<slug>`

- **Pros**: best discoverability (⌘K finds a tool, a recent question *or* an example prompt in one
  keystroke) and best mobile UX (bottom tab bar). One registry entry per new tool.
- **Cons**: a `page.tsx` that reads `searchParams` is **always dynamically rendered**, and
  `generateMetadata` reading params forces a server round trip on **every tool switch**. Needs a param
  allow-list, a malformed-param `redirect()` and a canonical-URL rule. Four genuinely novel components
  (palette, history rail, tab bar, param parser), self-estimated at 3–4 focused days, and the
  hand-rolled combobox (`role="combobox"` + `aria-expanded` + `aria-controls` + `aria-activedescendant`
  over a `listbox`, Esc, focus restore, live-region result count) is **the most likely thing in either
  plan to ship subtly broken** — on the critical path, blocking the fix for nine high-severity bugs.

### Option 3: `?feature=<slug>` as a minimal patch

- **Pros**: smallest diff; makes the current page linkable.
- **Cons**: pays the full cost of putting state in the URL without getting any of the App Router
  conventions (`loading`, `error`, metadata, code splitting, `aria-current`) that make it worth paying.
- **Verdict**: rejected.

Scored on seven weighted criteria (`05` §4.1): **Routes 4.35, Workspace 3.65.** Two correctness notes
behind the scores are worth preserving, because both were initially argued the other way:

- Workspace's own claim that search params avoid remounting shared chrome **is equally true of
  routes**: a layout does not remount across sibling segments. `/dashboard/layout.tsx` hosting the
  header, nav and request store gives the identical guarantee — which removes the principal technical
  argument for params over segments.
- The mobile gap is **additive and orthogonal** to the URL scheme. A bottom tab bar can be grafted onto
  `<Link>` navigation, so losing on mobile UX is not a reason to lose the decision.

## Decision

**Adopt route segments.** `/dashboard/summary`, `/dashboard/h2h`, `/dashboard/ask`,
`/dashboard/what-if`, `/dashboard/history/{insights,queries}`, `/dashboard/about`,
`/dashboard/contact`, plus a new `/_not-found`.

- **Slugs are the identity**, declared once in `src/lib/nav.ts` — one registry of
  `{ slug, href, label, shortLabel, group, description, keywords, icon }`, imported by server and
  client with no `"use client"` directive. It replaces `NAV_GROUPS`, `PANEL_BY_NAME` and `QUICK_START`,
  and structurally kills N-14 and N-15: label and icon can no longer disagree, because there is one of
  each.
- **Search params carry the submitted question, never the answer** (`?q=`, `?a=&b=`), written with
  `router.replace` **on submit only** — never per keystroke.
- `/dashboard/layout.tsx` becomes a real Server Component hosting the header, the nav and a
  `RequestStoreProvider` keyed by slug.

The tiebreaker was not elegance, it was the execution model: routes decompose into independent units
that fit in 30–60 minutes each with a clean revert at every step. Workspace's best ideas — the palette
and the history rail — are *additions to a working information architecture*, not prerequisites for
one, and are grafted in Phase 3 (`FE-NAV-15`).

This ADR covers **ADR-A** of `05` §10. Of the three further summaries in that section, **ADR-C**
(shared links pre-fill, never auto-run) and **ADR-D** (in-flight requests and transcripts live in the
dashboard layout) are *recorded here as consequences*, because they are inseparable from the routing
decision and have no life of their own. **ADR-B** (`--input` split from `--border` for WCAG 1.4.11) is
independent of routing and is now [ADR-0015](0015-split-input-token-from-border-token.md).

## Rationale

The argument that settles it is not "URLs are good" but **nine defects, one mechanism**. Every item in
the N-01/02/03/07/10/11 cluster is a direct consequence of feature identity living in a React state
variable. Fixing them one at a time means hand-writing a history shim, a focus manager, a live-region
announcer and a title updater — four bespoke subsystems that the App Router already ships, each a place
for a future regression.

The second argument is sequencing. Steps 1–4 of the migration are **pure refactors that land before any
URL changes**; only step 5 is a cut-over, and it is taken alone because it touches the files every later
task reads. That is what keeps a navigation rewrite from endangering a just-finished refactor.

## Consequences

### Positive

- Deep links, Back/Forward, `aria-current`, prefetch, per-segment `loading.tsx` / `error.tsx`, a
  per-page `<h1>` and `document.title`, and code splitting — one mechanism, no new dependency.
- The eight panels stop downloading before first paint; `about` and `contact` become server-rendered
  with zero JS.
- An in-flight 90 s Server Action **survives a trip to another feature and back** (N-04), because the
  request store sits in the layout, which does not remount across sibling segments.
- Tasks decompose into `FE-NAV-1`…`FE-NAV-16`, independently assignable and individually revertible.

### Negative

- More files: 8 segments × up to 3 convention files each.
- **The dashboard becomes crawlable.** `robots: { index: false, follow: false }` on the `/dashboard`
  segment must ship in the **same commit** as the cut-over — this is a risk the migration *introduces*,
  and it must not lag behind it.
- A bad URL is now a 404 rather than a silent no-op; `/_not-found` has to exist.
- Per-slug request-store state must be bounded, or it grows unboundedly across a long session.
- Form inputs look heavier once `--input` is split from `--border`
  ([ADR-0015](0015-split-input-token-from-border-token.md)) — a deliberate correctness trade, not
  taste.

### Risks

- **Shared links must never auto-run.** An answer is model-written prose behind a metered,
  rate-limited, ~90 s call against a backend that sleeps after 15 minutes. A link that auto-ran on open
  would let one paste burn the 10-req/min budget in `src/app/actions/shared.ts` and trigger a cold start
  nobody asked for. A shared link therefore **pre-fills and waits**, with a primed "Run This Analysis"
  button and a line saying answers are stored on the device that asked.
- **N-12 is not fixed by this ADR.** `/dashboard` has no guard of any kind and login sets no session;
  routing makes the unguarded surface more reachable, not less. The simulated-login decision (`SEC-5`)
  is unchanged and is an open question to the owner (`05` §11).
- **Revisit trigger.** If a fifth or sixth top-level feature arrives and the sidebar stops fitting in
  one unscrolled group, re-evaluate the palette-first (Workspace) design — the discovery problem that
  Workspace solves is small *today* and only today.

## Implementation Notes

- Ship order is non-negotiable: `src/lib/nav.ts` (`FE-NAV-1`) → sidebar primitive and request store
  (Phase 1) → **`FE-NAV-5` cut-over alone** → the per-segment pages → additive palette and tab bar.
  The request store lands *before* the cut-over, so routing cannot turn N-04 into "navigating loses
  your answer".
- `q` is clamped to `QUERY_MAX_LENGTH` (`src/lib/input-limits.ts`) **on read**, not only on submit, and
  the panel says when it was clamped.
- `cmdk` is not a dependency decision made here — default to hand-rolling on the existing Radix
  `Dialog` inside `FE-NAV-15`.
- The persistent history rail is explicitly **not** grafted: a ≥1280 px three-column layout is a layout
  project of its own.

## Related Decisions

- Register: `FE-11` (**superseded in proposal by this ADR** — its revisit trigger fired), `FE-1`
  (app at the repo root), `FE-5` (`useAiFeature` + `AiFeaturePanel` — the shape the segments host),
  `FE-6` (errors as data across the server-action boundary), `FE-8` (`next-themes` class strategy),
  `FE-13` (a11y as an acceptance gate), `SEC-5` (simulated login), `PROC-5` (disjoint file ownership)
- [ADR-0013](0013-llm-provider-groq-primary-gemini-embeddings.md) — why an auto-running shared link is
  expensive: the token, not request, budget is what a stray page load burns
- [ADR-0015](0015-split-input-token-from-border-token.md) — the `--input` / `--border` token split
  (`05` §10's ADR-B), carried here only as a consequence

## References

- [`../planning/05-frontend-ux-and-navigation.md`](../planning/05-frontend-ux-and-navigation.md) §3
  (defects), §4 (the two options and the scoring), §5 (target IA), §9 (tasks), §10 (ADR summaries)
- [`../design/navigation/`](../design/navigation/) — the current-state map and the two full candidate
  proposals
