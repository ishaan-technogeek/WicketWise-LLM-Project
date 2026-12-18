# Option A — Route-based information architecture

**Proposal, not a change.** Nothing in `src/` is touched by this document. Evidence for every
"today" claim is in `docs/design/navigation/current-state.md`; measurements are from `docs/planning/assets/ux-audit/ux-audit.json`.

**Thesis.** Make the URL the single source of truth for *which feature you are in*. Eight
`useState` strings become eight route segments under `/dashboard`, the sidebar becomes
`next/link`, and the dashboard layout becomes a real Server Component. Most high-severity
problems in `current.md` (N-01…N-03, N-07, N-10, N-11) are symptoms of the missing URL; routes
fix them structurally rather than one patch at a time.

---

## 1. Goals and journeys

Core (design lives or dies by these): **ask a question**, **compare two players**,
**revisit a result**. Everything else is support.

| Journey | Today | After |
| --- | --- | --- |
| First visit | Login → "Hi User!" → hunt the sidebar | Login → `/dashboard` overview; 4 task cards + "what this does" copy |
| Ask a question | Click nav, type, wait 90 s blind | `/dashboard/ask`, titled page, cold-start copy, transcript survives a nav away |
| Compare two players | Nav click, no URL | `/dashboard/h2h?a=Kohli&b=Rohit` — form pre-filled from the link |
| Revisit history | Flat `<ul>`, no provenance | `/dashboard/history/insights`, each row links back to its feature with inputs |
| Share a result | Impossible | Copy the URL: recipient gets the **question**, pre-filled, one click from running it |
| Mobile | Sheet closes, focus returns to hamburger | Sheet closes, focus lands on the new `<h1>`, announced |
| Back button | **Leaves the dashboard to login** (N-02) | Returns to the previous feature |

**Out of scope:** real auth/sessions, server-side history, auto-running a shared link,
virtualised history lists. Named so the boundary is visible, not accidental.

---

## 2. Sitemap and URL scheme

```
/                                 login card           ?mode=signup        (fixes L-01)
/dashboard                        overview / quick start
/dashboard/summary                Generate Summary     ?q=
/dashboard/h2h                    Head-to-Head         ?a=&b=
/dashboard/ask                    Query Answering      ?q=
/dashboard/what-if                What-If Scenarios    ?q=
/dashboard/history/insights       Past Insights
/dashboard/history/queries        Past Queries
/dashboard/about  /dashboard/contact
```

Slugs are short, stable, lowercase; the display label ("Head-to-Head Analyzer") stops being the
identity, which also kills N-15 — one `NAV` table owns `{ slug, href, label, icon, description }`.

**Search params carry the question, never the answer.** A result is model-written prose behind a
metered, rate-limited, ~90 s call, so a shared link *pre-fills and waits*: the question is shown
with a primed "Run this analysis" button. Auto-running on load would let one pasted link burn
the 10-req/min budget in `actions/shared.ts` and fire a cold start nobody asked for. `?q=` is
written with `router.replace` **on submit only**, so typing does not spam history.

---

## 3. File changes

**Added**

| Path | Kind | Purpose |
| --- | --- | --- |
| `src/app/dashboard/layout.tsx` | **server** (rewrite) | Reads `cookies()` → `sidebar_state` → `<SidebarProvider defaultOpen>` (N-07); skip link; `<DashboardHeader>`; `<main id="main-content" tabIndex={-1}>`; keeps `maxDuration = 120`; hosts `DashboardProvider` + `RequestStoreProvider` so neither remounts across routes |
| `src/app/dashboard/{summary,h2h,ask,what-if,about,contact}/page.tsx` | server | `metadata`, `<h1 id="page-title">`, breadcrumb, renders the client island |
| `src/app/dashboard/history/{insights,queries}/page.tsx` | server shell + client list | Same shape; list stays client (localStorage) |
| `src/app/dashboard/*/loading.tsx` | server | Skeletons shaped like the panel (`skeleton.tsx` finally earns its place) |
| `src/app/dashboard/{ask,what-if,summary,h2h}/error.tsx` | client | Per-feature recovery; other features stay reachable |
| `src/app/not-found.tsx`, `src/app/global-error.tsx` | — | Missing conventions |
| `src/components/nav/nav-items.ts` | — | The single `NAV` table |
| `src/components/nav/dashboard-sidebar.tsx` | client | `<Link>` items, `aria-current` from `usePathname()` |
| `src/components/nav/breadcrumbs.tsx` | server | `<nav aria-label="Breadcrumb"><ol>` |
| `src/components/nav/route-announcer.tsx` | client | Focus + announce on pathname change |
| `src/components/site-header.tsx` | client | Shared header, so `/` gets the theme toggle (L-03) |
| `src/lib/analytics.ts` | — | One `track(event, props)` no-op |

**Changed**

- `src/app/dashboard/page.tsx` — 330-line shell → ~40-line **server** overview. `NAV_GROUPS`,
  `PANEL_BY_NAME`, `QUICK_START`, `FeaturePanel`, `ThemeToggle`, `ProfileDropdown` move out.
- `{GenerateSummary,HeadToHeadAnalyzer,QueryAnswering,WhatIfScenarios}.tsx` — accept
  `initialQuery` / `initialA`,`initialB`; `router.replace` on submit; drop their `<h2>`
  (the page owns `<h1>`).
- `{AboutUs,ContactUs}.tsx` — **drop `"use client"`**. Pure prose, zero JS.
- `ui/sidebar.tsx` — collapsed offcanvas panel gets `inert` + `hidden` (N-05); `SidebarTrigger`
  gets `aria-expanded`/`aria-controls`/`aria-keyshortcuts` + a `kbd` tooltip (N-06, N-08); the
  `window` keydown handler gets a text-input target guard.
- `globals.css` — token split (§6) + `prefers-reduced-motion` block (T-04).
- `app/layout.tsx` — `title: { default, template: "%s · WicketWise" }`, `viewport` export with
  `themeColor` + `colorScheme` (T-02).
- `contexts/dashboard-context.tsx` — add `id`, `savedAt`, `feature`, `inputs` under bumped keys
  `…:v2`; add `removeInsight`/`removeQuery` so logout can **confirm** instead of wiping
  (S-01, S-02).
- `app/page.tsx` — `?mode=signup` via `useSearchParams`; inline field error + focus (L-02).

**Removed:** `PANEL_BY_NAME`, `FeaturePanel`, `QUICK_START`, `"Feature not found."` — a bad URL
is now `not-found.tsx`.

---

## 4. State management

| State | Home | Why |
| --- | --- | --- |
| Which feature | **URL pathname** | Deep link, Back/Forward, prefetch, `aria-current`, metadata — one move buys all of it |
| Submitted inputs | **URL search params** | Shareable; survives reload; `replace` on submit keeps history clean |
| Draft typing | local `useState` | Per-keystroke URL writes cause re-renders and history churn |
| In-flight request + chat transcript | **client provider in the dashboard layout**, keyed by feature | Fixes N-04: a route change no longer unmounts a 90 s request. Layouts do not remount across sibling segments — this is the one thing routing gives for free that `useState` in a page cannot |
| Saved history | localStorage via `DashboardProvider` in the layout | Offline, no backend, survives navigation |
| Sidebar collapse | cookie → read in the server layout | The cookie is already written; nothing reads it |
| Theme | next-themes, unchanged | Measured working |

No new dependency: `useSearchParams` + `usePathname` + `router.replace` is enough. `nuqs` is a
reasonable later swap but is not earned by four params.

---

## 5. Server vs client

Server: root layout, dashboard layout, every `page.tsx`, breadcrumbs, `loading.tsx`,
About/Contact. Client islands only: sidebar, header, route announcer, the four feature forms,
the two history lists, providers.

Today one `"use client"` page statically imports all eight panels, so `/dashboard` ships the
whole feature surface before painting. After: each route ships its own island. No `next/dynamic`
needed — routes *are* the code split, which is the cheaper mechanism
(`bundle-conditional`).

---

## 6. Light/dark fixes (measured targets)

Root cause is that `--border` and `--input` are the **same value**, so the one that must clear
WCAG 1.4.11 (control boundaries) is pinned to the one that should stay faint (dividers).
Split them.

| Token | Today | Proposed | Contrast vs its background |
| --- | --- | --- | --- |
| light `--input` | `220 13% 91%` | `220 13% 55%` → rgb(125,135,155) | **3.60:1** vs `#fff` (was 1.24:1, needs 3.0) |
| dark `--input` | `220 13% 11%` | `220 13% 42%` → rgb(93,102,121) | **3.47:1** vs rgb(9,9,11) (was 1.15:1) |
| light `--border` | `220 13% 91%` | unchanged | decorative divider, exempt |
| dark `--border` | `220 13% 11%` | `240 4% 22%` | ~1.65:1 — lifts the "very faint card outlines" finding |
| `--sidebar-border` dark | `240 3.7% 15.9%` | `240 4% 22%` | matches |

Safe because `* { @apply border-border }` (`globals.css:74-81`) keeps using `--border`, while
`border-input` is applied explicitly on `input.tsx:11`, `textarea.tsx:10` and the Select trigger.
Verify by re-running the audit method on the same seven fields; accept at ≥3.0:1 in both themes.

Also: `color-scheme` + `theme-color` (T-02); a three-state light/dark/system control naming the
current mode (T-03); `overscroll-behavior: contain` on the Sheet (T-05).

---

## 7. Accessibility

- **Landmarks:** server layout emits `<header>`, `<nav aria-label="Features and history">`,
  `<main id="main-content">`, breadcrumb `<nav aria-label="Breadcrumb">`.
- **Skip link:** first focusable node in the layout, `sr-only focus:not-sr-only`, targets
  `#main-content` (N-09).
- **Focus on navigation:** `RouteAnnouncer` watches `usePathname()`, and on *change only*
  (never first mount — stealing focus on load is its own bug) focuses `#page-title`
  (`tabIndex={-1}`), resets scroll, and writes "Generate Summary" into a persistent
  `aria-live="polite"` region (N-10). Fixes both desktop (focus stranded in sidebar) and mobile
  (focus returned to hamburger).
- **Keyboard:** nav items are real links → modifier- and middle-click work (N-03); collapsed
  sidebar `inert` removes 8 phantom tab stops (N-05).
- **Headings:** each page owns a unique `<h1>`, panels drop to `<h2>`, `document.title` finally
  changes (N-11).
- **Reduced motion:** `@media (prefers-reduced-motion: reduce)` zeroing `animate-in`/sheet/toast
  durations (T-04).
- **Destructive:** logout confirms, naming what is lost, defaulting to "Keep history" (S-01).

---

## 8. Empty / loading / error

- **Route loading:** per-segment `loading.tsx` with a skeleton matching the panel, so a
  navigation paints instantly instead of waiting on the island.
- **Render cold start:** the existing `BACKEND_WAKE_HINT` keeps working, but is promoted to a
  two-stage message — immediate "Analysing…", then at 8 s "Waking the analysis service — the
  first request after a quiet spell can take up to a minute", with an indeterminate progress
  affordance so the wait reads as progress. Copy already lives in `AiFeaturePanel.tsx:11-12`.
- **Empty:** `/dashboard/ask` gets three clickable example questions instead of a 256 px void
  (C-04); history empty states link to the feature that fills them (C-03).
- **Error:** per-feature `error.tsx` keeps the shell and the other seven features alive;
  `not-found.tsx` replaces `"Feature not found."`; `global-error.tsx` covers a root-layout throw.
- Hint text becomes conditional, not a standing pseudo-error (C-05); `…` for `...` (C-01).

---

## 9. Performance, SEO, analytics

`<Link>` gives viewport/hover prefetch for the dashboard bundle — today nothing is prefetched
and `next/link` is imported zero times. About/Contact move to zero JS. Avatar gets explicit
`width`/`height` (T-08) or, better, drops the `picsum.photos` round trip for initials.

Metadata: root `template: "%s · WicketWise"`; per-route `title` + `description`;
`robots: { index: false, follow: false }` on the dashboard segment — it is a private surface
behind a simulated login, and routes make it crawlable for the first time. **This is a new
risk routes introduce; it must ship in the same task.**

Analytics: one `src/lib/analytics.ts` exporting a `track(event, props)` that is a no-op today,
called from the route announcer (`nav_view`) and each submit (`feature_run`). No vendor, one
file to swap.

---

## 10. Migration (each step independently shippable)

1. **S** Token split + reduced motion + `color-scheme`/`themeColor`; re-measure contrast.
2. **S** `nav-items.ts` — one table, still consumed by today's `useState` shell.
3. **M** Server `dashboard/layout.tsx`: cookie → `defaultOpen`, skip link, `<main>`, header
   extracted; page still renders panels. *No URL change yet — pure refactor, easy to revert.*
4. **S** `sidebar.tsx` fixes: `inert`, `aria-expanded`/`aria-controls`, shortcut guard + hint.
5. **M** Create the 8 route segments; sidebar switches to `<Link>`; delete `PANEL_BY_NAME`.
   **This is the cut-over.**
6. **S** `loading.tsx` × 8 + `not-found.tsx` + `global-error.tsx` + per-feature `error.tsx`.
7. **S** Route announcer + focus management.
8. **M** Search-param pre-fill for the four features (`replace` on submit).
9. **S** Metadata, titles, breadcrumbs, `robots: noindex`.
10. **M** History `v2` records (id, timestamp, feature, inputs) + deep link back to the feature
    + per-item delete; logout confirm.
11. **S** `/` — `?mode=signup`, inline error with focus, shared header with theme toggle.
12. **S** Copy pass: empty states, cold-start staging, conditional hints, `…`.

Roughly **8 S + 4 M**; steps 1–4 land safely before the cut-over, and step 5 is the only one
needing a rollback plan (revert the segments, keep the layout).

---

## 11. Risks

| Risk | Mitigation |
| --- | --- |
| **Dashboard becomes crawlable** behind a simulated login | `robots: noindex` in step 9, same PR as step 5; real guard tracked as N-12 |
| In-flight request lost at cut-over if the request store is forgotten | Step 3 places the provider in the *layout*, before routes exist — the fix lands first |
| Route announcer steals focus on first paint | Skip the mount render explicitly; test with VoiceOver and with JS-disabled reload |
| Raising `--input` to 3.6:1 makes forms look heavier | It is a correctness fix, not taste; keep `--border` faint so only controls darken |
| 8 segments × 3 convention files = file sprawl | `loading.tsx` bodies share one `<PanelSkeleton>`; `error.tsx` share one component |
| Shared `?q=` link looks broken because it does not auto-run | Primed "Run this analysis" button + the question shown; deliberate, documented above |
