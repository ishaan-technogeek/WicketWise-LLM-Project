# Option A — Single workspace + command palette

**Proposal only. No code changed.** Companion to `docs/design/navigation/current-state.md` (problem IDs `N-*`, `S-*`,
`L-*`, `T-*`, `C-*` are cited from there). Guidelines: **WIG** (web-design-guidelines),
**NAR** (nextjs-app-router-patterns), **VRB** (vercel-react-best-practices).

One idea: **`/dashboard` stays the only workspace, but the workspace state lives in the URL, and
`⌘K` becomes the primary way to move.** The sidebar stops being the app's router and becomes one
of three equal entry points (sidebar links, palette, mobile tab bar).

---

## 1. Scope (requirements-scoping pass)

**Functional** — open a tool by URL; switch tools without losing an in-flight 90 s answer; find any
tool, recent question or example prompt in one keystroke; share a result as a link; re-run history;
work one-handed on a phone.
**Non-functional** — Back/Forward correct at every step; keyboard-complete; WCAG 2.1 AA including
1.4.11; first interaction not blocked by the other seven panels' JS; cold start (~60 s) explained,
never silent; at most one new 5 kB dependency.
**Out of scope** — real auth/sessions (`N-12` stays open), server-side history, multi-user sharing,
i18n, per-tool routes/segments, offline.

## 2. Users, goals, journeys

| Journey | Today | Proposed |
| --- | --- | --- |
| First visit | login → "Hi User!" → 4 buttons | login → workspace with a `⌘K` hint, 3 one-click example prompts, each a real link |
| Ask a question | pick tool, type, wait blind-ish | `⌘K` → "ask" → type; or open `?tool=ask&q=…` already filled |
| Compare two players | sidebar → H2H → two selects | `⌘K` → "Kohli vs Rohit" → `?tool=head-to-head&p1=…&p2=…` |
| Revisit history | separate panel, replaces work | history rail stays beside the tool; click = re-run or re-open |
| Share a result | impossible (`N-01`) | "Copy link" → `?tool=…&q=…`; opening re-asks (answers are device-local — say so) |
| Mobile | hamburger → sheet → item | bottom tab bar, 4 tools + More; sheet only for the long tail |

## 3. Sitemap / URL scheme

```
/                  login            ?mode=signup                      (L-01)
/dashboard         workspace        ?tool=<slug>&q=&p1=&p2=&hist=1
  (no ?tool)       welcome + examples
/_not-found        404              new
```

`<slug>` ∈ `summary | head-to-head | ask | what-if | insights | queries | contact | about`.
Malformed params → `redirect("/dashboard")` (a bad query string is not a 404). `q` capped at
`QUERY_MAX_LENGTH` (500, `src/lib/input-limits.ts`); `hist=1` opens the history rail on small
screens. Canonical URL is `/dashboard`; every param is optional and additive.

**Why search params, not `/dashboard/[tool]` segments:** the rail, header and palette are shared
and must not remount per tool; `q`/`p1`/`p2` compose with any tool; and one `page.tsx` can read
`searchParams` on the server and render only the chosen panel. Cost: no per-tool static segment —
acceptable, as the workspace is private and `noindex`.

## 4. Component and file changes

**New**

| Path | Role |
| --- | --- |
| `src/lib/tools.ts` | single registry: `{slug,label,shortLabel,group,description,keywords,icon}` + `parseWorkspaceParams()`, `toolHref()`. No directive — imported by server and client. Replaces `NAV_GROUPS`/`PANEL_BY_NAME`/`QUICK_START` (`dashboard/page.tsx:63-102`), fixes `N-14`/`N-15` by making label and icon single-sourced |
| `src/components/workspace/tool-nav.tsx` | **server** component: `<Link>` per tool, `aria-current="page"` from `searchParams` (`N-01`/`N-03`) |
| `src/components/workspace/command-palette.tsx` | client; Radix `Dialog` + combobox/listbox; tools, recent questions, example prompts |
| `src/components/workspace/palette-trigger.tsx` | client; button with `⌘K` `<kbd>`, `aria-keyshortcuts`, lazy-imports the palette on first open (`bundle-conditional`) |
| `src/components/workspace/history-rail.tsx` | history as a persistent `<aside>` (≥1280 px) / `Sheet` below; absorbs `PastInsights`/`PastQueries` |
| `src/components/workspace/mobile-tab-bar.tsx` | 4 primary tools + More, `safe-area-inset-bottom`, ≥44 px targets |
| `src/components/workspace/tool-focus.tsx` | client; on slug change moves focus to `<main>` and announces (`N-10`) |
| `src/components/skip-link.tsx` | `N-09` |
| `src/components/theme-toggle.tsx`, `src/components/profile-menu.tsx` | lifted out of `dashboard/page.tsx:230-329` so `/` can use the toggle too (`L-03`, `T-03`: three-state light/dark/system) |
| `src/app/dashboard/loading.tsx`, `src/app/not-found.tsx`, `src/app/global-error.tsx` | NAR file conventions |
| `src/lib/analytics.ts` | no-op `trackEvent` |

**Changed** — `src/app/dashboard/page.tsx`: becomes a **server** component; `await searchParams`,
validate, render shell, mount one panel via `next/dynamic`; exports `generateMetadata`.
`src/app/dashboard/layout.tsx`: real shell — `cookies()` → `sidebar_state` → `<SidebarProvider
defaultOpen>` (`N-07`), keeps `maxDuration = 120`.
`src/components/ui/sidebar.tsx`: collapsed panel gets `hidden`/`inert` (`N-05`); `SidebarTrigger`
gets `aria-expanded`/`aria-controls` (`N-06`); `⌘B` listener ignores editable targets and only
`preventDefault()`s when it fires (`N-08`).
`src/contexts/dashboard-context.tsx`: records gain `id`, `createdAt`, `tool`; add `removeEntry`,
50-item cap, `clearHistory` behind a confirm + 10 s undo toast (`S-01`–`S-04`); keys bump to
`:v2` with a one-time `v1` migration. It also becomes the home of per-tool chat transcripts and
the in-flight request map, so switching tools no longer discards a running answer (`N-04`).
`src/app/page.tsx`: `?mode=signup` via `<Link>`, inline field errors + focus (`L-02`), `type="text"`
`inputMode="email"` + `spellCheck={false}` (`L-04`), theme toggle.
`src/app/layout.tsx`: `metadata.title.template`, `viewport` export with `themeColor` (`T-02`).
`src/app/globals.css`: tokens (§7) + `prefers-reduced-motion` block (`T-04`).
`AiFeaturePanel.tsx` / `ChatPanel.tsx`: accept `initialValue` from `q`, conditional hint (`C-05`),
empty state with example links (`C-04`), elapsed-time cold-start copy, "Copy link".
`AboutUs.tsx`, `ContactUs.tsx`: drop `"use client"` → server components, zero JS.

**Removed** — `FeaturePanel`, `PANEL_BY_NAME`, `QUICK_START`, `ThemeToggle`, `ProfileDropdown` from
`dashboard/page.tsx`; `PastInsights.tsx`/`PastQueries.tsx` shrink to presentational lists.

## 5. State management

| State | Home | Why |
| --- | --- | --- |
| `tool`, `q`, `p1`, `p2`, `mode`, `hist` | **URL search params** | shareable, bookmarkable, Back/Forward, modifier-click, prefetch, and the server can pick the panel so 7 of 8 never ship (WIG · Navigation & State) |
| Sidebar open | cookie, **read in layout** | survives reload (`N-07`); server read avoids a flash |
| Theme | `next-themes` | unchanged, measured working |
| History, draft text | `localStorage` via context | device-local by design; versioned (`client-localstorage-schema`) |
| In-flight requests, transcripts | context keyed by slug | must outlive a tool switch (`N-04`) |
| Palette open, dialogs | local `useState` | ephemeral, not worth a history entry |

Typing in an input never writes the URL. On submit: `router.push` with `scroll:false` (one history
entry per asked question — Back is "my previous question"). Example-prompt links are `<Link>`;
nav links are `<Link replace={false}>`.

## 6. Server vs client

Server: `layout.tsx`, `page.tsx`, `tool-nav`, `AboutUs`, `ContactUs`, history list markup.
Client islands: palette, theme toggle, profile menu, the four AI panels, mobile sheet/tab bar,
`tool-focus`. `searchParams` are read on the server and passed **as props**, so no client
`useSearchParams()` and no CSR bail-out (NAR · Rendering Modes; `async-suspense-boundaries`).

## 7. Theming fixes (from `docs/planning/assets/ux-audit/ux-audit.json`)

`--border` (decorative dividers) and `--input` (control boundaries, which 1.4.11 governs) are
split instead of sharing a value.

| Token | Now | Proposed | Contrast vs background |
| --- | --- | --- | --- |
| light `--input` | `220 13% 91%` | **`220 9% 54%`** | 1.24:1 → **3.66:1** (floor `220 9% 58%` = 3.17:1) |
| dark `--input` | `220 13% 11%` | **`220 13% 44%`** | 1.15:1 → **3.72:1** (floor `220 13% 40%` = 3.24:1) |
| light `--border` | `220 13% 91%` | `220 13% 85%` | 1.44:1 (decorative) |
| dark `--border` | `220 13% 11%` | `240 4% 20%` | 1.54:1 — lifts the faint dark card outlines |

The new `--input` also holds on the non-white fills: 3.32:1 on light `--muted`, 3.32:1 on dark
`--secondary`. Blast radius is small — `* { @apply border-border }` means only explicit
`border-input` consumers (`input.tsx:11`, `textarea.tsx:10`, `select.tsx`) move. Also add
`color-scheme: light dark`, `<meta name="theme-color">` per theme, and a reduced-motion block
disabling `animate-in`/sheet slide (`T-02`, `T-04`), plus `overscroll-behavior: contain` on the
sheet (`T-05`).

## 8. Empty / loading / error

Welcome (no `?tool`): one line of orientation, 3 example-prompt links, `⌘K` hint — no dead ends
(`C-03`). `dashboard/loading.tsx` paints shell + skeleton rail first; each dynamic panel gets a
`<Suspense>` skeleton. Cold start is staged, not one static line: `Asking…` → at 8 s `Waking the analysis service — the first request after a quiet spell can
take up to a minute.` → at 45 s `Still waking. Your question is safe; the answer will appear
here.` Errors keep the existing persistent `role="alert"` and gain a next step plus a retry that
re-submits the same `q`. `not-found.tsx`/`global-error.tsx` carry a link home and the theme class.

## 9. Performance, metadata, analytics

Only the active panel's JS ships (`bundle-dynamic-imports`, `bundle-conditional`); two of eight
panels become server-rendered prose; the palette (and `cmdk`, if adopted) loads on first open;
`<Link>` prefetch warms the next tool (`bundle-preload` on hover/focus); history gets
`content-visibility` and a 50-item cap (`S-04`); avatar gets `width`/`height` and moves local
(`T-08`). `generateMetadata` gives each tool its own `document.title` (`N-11`);
`robots: { index: false }` on `/dashboard`; canonical without params. `trackEvent` is a no-op shim
imported after hydration: `tool_opened{slug,source}`, `palette_opened`, `question_submitted{tool,
latency_ms,cold_start}`, `result_saved`, `link_copied`.

## 10. Accessibility

Landmarks: `banner` → `nav` → `main#main-content` (`tabIndex={-1}`) → `complementary` (history) →
`contentinfo`. Skip link first in DOM. On slug change `tool-focus` focuses `<main>` and writes the
tool name into a polite live region (`N-10`); scroll resets to top. Palette: `role="combobox"` +
`aria-expanded`/`aria-controls`/`aria-activedescendant` over a `listbox`, Esc closes, focus
restores to the trigger, results counted in a live region, `aria-keyshortcuts="Meta+K Control+K"`
printed as a visible `<kbd>`. Shortcuts: `⌘K` palette, `⌘B` sidebar (both target-guarded), `?`
shortcut sheet, `Esc` to close. Collapsed nav is `inert`. Nav items get tooltips with the same
accessible name. Reduced motion honoured. Target: zero new axe violations on both themes.

## 11. Migration (small tasks, ≈1–2 h each)

1 `src/lib/tools.ts` + param parser (pure, unit-tested) · 2 tokens + reduced motion + `color-scheme`
(§7, ships alone — it is the only user-visible bug today) · 3 `layout.tsx` shell + cookie
`defaultOpen` · 4 `page.tsx` → server, renders today's panels from `?tool` · 5 sidebar → `<Link>`,
delete `selectedFeature` · 6 skip link + `main` focus + announcer · 7 `sidebar.tsx` `inert` /
`aria-expanded` / `⌘B` guard · 8 `loading.tsx` / `not-found.tsx` / `global-error.tsx` · 9 palette
(tools only) · 10 palette: recents + example prompts · 11 `q`/`p1`/`p2` prefill + "Copy link" ·
12 context: ids, timestamps, provenance, delete, undo-on-clear, `:v2` migration · 13 history rail +
mobile tab bar · 14 `next/dynamic` + server-ify About/Contact · 15 metadata/robots + analytics shim
· 16 axe + contrast re-measure in both themes.
**Estimate: 16 tasks ≈ 3–4 focused days.** Tasks 1–8 are independently shippable and already fix
`N-01/02/03/05/07/09/10`, `T-01/02/04`.

## 12. Risks

- **Param churn remounts panels** — keyed transcripts/requests in context, `scroll:false`, push only
  on submit. Verify a tool switch mid-90 s request.
- **Palette dependency** — `cmdk` (~5 kB gz) is the correct-a11y route; a hand-rolled listbox on the
  existing Radix `Dialog` avoids it for ~150 LOC. Decide before task 9.
- **`⌘K` collides** with Firefox's search bar: `preventDefault()` only when we actually open.
- **localStorage `v1 → v2`** must not throw on hand-edited data; guard like `readStoredArray`.
- **Scope creep into auth** — `/dashboard` stays unguarded; note it in the PR, don't fix it here.
- **Three entry points can drift** — `src/lib/tools.ts` is the single source; a test asserting
  nav ∪ palette ∪ tab bar ⊆ registry keeps them honest.
