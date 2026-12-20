# 05 — Frontend UX & Navigation

Status: **plan only.** Nothing in `src/` is modified by this document. Every "today" claim is
evidenced in `docs/design/navigation/current-state.md`; every contrast number is either measured
(`docs/planning/assets/ux-audit/ux-audit.json`) or computed from the sRGB relative-luminance formula and stated as a
target.

Branch: `refactor/coding-practices` · Next.js 15.5, React 18.3, Tailwind 3.4, shadcn/ui,
next-themes (`attribute="class"`).

Guideline sources cited inline:

- **WIG** — Web Interface Guidelines,
  `~/.claude/skills/web-design-guidelines/references/command.md` (section names quoted).
- **NAR** — `nextjs-app-router-patterns` skill (`SKILL.md`, `references/details.md`).
- **ADR** — `architecture-decision-records` skill (used for §10's format).
- **WCAG** — success criteria, where the audit cites them.

---

## 1. Summary & recommendation

Two things are wrong with the frontend, and they are different kinds of wrong.

1. **A measured accessibility bug.** Input borders are invisible: **1.24:1 in light, 1.15:1 in
   dark**, against the 3.0:1 WCAG 1.4.11 floor. Every text box in the app — login, Generate
   Summary, both H2H fields, both chat inputs — is a floating placeholder on a flat background.
   This is the "text-box issue" the user saw. The root cause is one line repeated twice in
   `src/app/globals.css`: `--border` and `--input` hold **the same value**, so the token that
   must clear 1.4.11 (control boundaries) is pinned to the token that should stay faint
   (dividers). Fix: split them (§2). Cost: ~15 minutes.
2. **A structural navigation bug.** The dashboard switches eight features with
   `useState<string | null>` (`src/app/dashboard/page.tsx:116`). Nothing is in the URL, so
   nothing is shareable, bookmarkable or reloadable; **Back from a feature panel leaves the
   dashboard for the login page**; `next/link` is imported zero times, so no modifier-click, no
   middle-click, no prefetch; focus is never moved when the panel changes; and the whole
   eight-panel client bundle ships before `/dashboard` paints anything.

**Recommendation: adopt Option A — route-based IA** (`docs/design/navigation/option-routes.md`) as the
navigation spine, and **graft five things from Option B — workspace + palette**
(`docs/design/navigation/option-workspace.md`): the single `nav` registry, the mobile bottom tab bar, the
staged cold-start copy, the 50-item history cap with undo-on-clear, and ⌘K as a *later, additive*
phase. See §4 for the scoring.

Short reason: routes put the fix where the framework already has machinery for it. Eight route
segments buy deep links, Back/Forward, `aria-current`, prefetch, per-segment `loading.tsx` /
`error.tsx`, per-page `<h1>` and `document.title`, and code-splitting — all from one move, with
no new dependency and no bespoke a11y surface. That matters more than usual here because the
work will be executed by **small subagents**: "create one folder containing one `page.tsx` that
renders one island" is a 20-minute task with disjoint file ownership, whereas Option B's command
palette is a hand-rolled combobox — the single highest-a11y-risk component in either plan — and
it sits on the critical path.

**Ship order:** the six quick fixes in §9 Phase 0 (`FE-UX-1…6`) land first and alone, because the
contrast failure is the only bug a user can see today and it must not wait behind an IA
migration.

| Task | Title |
| --- | --- |
| FE-UX-1 | Split `--border` / `--input` tokens and add `color-scheme` |
| FE-UX-2 | Title template and `themeColor` viewport export |
| FE-UX-3 | `prefers-reduced-motion`, `touch-action`, sheet `overscroll-behavior` |
| FE-UX-4 | Extract `ThemeToggle`, make it three-state, mount it on `/` and `error.tsx` |
| FE-UX-5 | Conditional helper text, staged cold-start copy, `…` typography |
| FE-UX-6 | Replace emoji headings with registry-sourced Lucide icons |
| FE-NAV-1 | `src/lib/nav.ts` — the single navigation registry |
| FE-NAV-2 | Server `dashboard/layout.tsx` shell: cookie, skip link, header, `<main>` |
| FE-NAV-3 | `ui/sidebar.tsx` a11y: `inert` when collapsed, `aria-expanded`, ⌘B guard |
| FE-NAV-4 | Request + transcript store keyed by feature, mounted in the layout |
| FE-NAV-5 | **Cut-over:** eight route segments, sidebar becomes `<Link>` |
| FE-NAV-6 | `loading.tsx`, `not-found.tsx`, `global-error.tsx`, per-feature `error.tsx` |
| FE-NAV-7 | Route announcer: focus and announce on pathname change |
| FE-NAV-8 | Per-route metadata, breadcrumb, `robots: noindex` |
| FE-NAV-9 | Search-param prefill and "Copy Link" |
| FE-NAV-10 | History records v2: id, timestamp, provenance, delete, 50-item cap |
| FE-NAV-11 | Logout confirmation with undo instead of a silent wipe |
| FE-NAV-12 | Login route: `?mode=signup`, inline errors, field types |
| FE-NAV-13 | Mobile bottom tab bar |
| FE-NAV-14 | Empty states, example prompts, error next-steps |
| FE-NAV-15 | ⌘K command palette (additive, last) |
| FE-NAV-16 | Verification sweep: contrast re-measure and keyboard matrix |

---

## 2. Light / dark and text-box audit

Method (from `docs/planning/assets/ux-audit/ux-audit.json`): Next dev server on port 9002 in the app browser preview;
computed styles plus WCAG relative-luminance contrast; theme switched with the app's own toggle.
Fields covered: `/` Email/Username, `/` Password, Generate Summary textarea, H2H Player 1 and 2,
Query Answering input, What-If input.

### 2.1 Measured results

| Measurement | Light | Dark | Required | Verdict |
| --- | --- | --- | --- | --- |
| Body text contrast | 19.9:1 | 19.06:1 | 4.5:1 | **pass** |
| Placeholder contrast | 6.51:1 | 7.87:1 | 4.5:1 | **pass** |
| **Input border contrast** | **1.24:1** | **1.15:1** | **3.0:1** | **FAIL** — WCAG 1.4.11 |
| Focus ring | 2 px gray-900 ring + offset, clearly visible | `rgb(212,212,212)`, 13.42:1 | 3.0:1 | **pass** |
| Primary button, dark, enabled | — | bg `rgb(250,250,250)`, label 17.0:1 | 4.5:1 | **pass** |

The theming *mechanism* is sound: `attribute="class"` matches `darkMode: ["class"]`, the toggle
flips `<html class>`, both palettes resolve, and the focus rings are strong in both. The failure
is a single token value, not the strategy.

### 2.2 Root cause

`src/app/globals.css` declares the two tokens identically, in both palettes:

| Token | Light (`:root`, `:28-29`) | Dark (`.dark`, `:60-61`) |
| --- | --- | --- |
| `--border` | `220 13% 91%` → `rgb(229,231,235)` | `220 13% 11%` → `rgb(24,27,32)` |
| `--input` | `220 13% 91%` — **same** | `220 13% 11%` — **same** |

`--border` is correct as-is: `* { @apply border-border }` (`globals.css:74-81`) paints every
divider and card outline with it, and decorative dividers are **exempt** from 1.4.11.
`--input` is not: it is applied explicitly as `border-input` on exactly four controls —
`src/components/ui/input.tsx:11`, `textarea.tsx:10`, `select.tsx:22`, and the `outline`
button variant at `button.tsx:16` — all of which *are* user-interface components whose
boundary 1.4.11 governs. Inheriting the divider value makes every text box a 1.2:1 outline over
`bg-background`.

### 2.3 The fix, with expected numbers

Split the tokens. Patch to `src/app/globals.css`:

```css
@layer base {
  :root {
    color-scheme: light;
    /* Dividers and card outlines. Decorative — exempt from WCAG 1.4.11. */
    --border: 220 13% 88%;
    /* Control boundaries: input, textarea, select trigger, outline button.
       WCAG 1.4.11 requires 3:1 against every adjacent fill. Floor: 220 9% 56%. */
    --input: 220 9% 52%;
  }
  .dark {
    color-scheme: dark;
    --border: 240 4% 22%;
    --input: 220 13% 46%; /* floor: 220 13% 42% */
    --sidebar-border: 240 4% 22%;
  }
}
```

Expected contrast after the change — computed for every surface a `border-input` control can sit
on, not just the page background:

| Token | Colour | vs `--background` | vs `--muted` / `--secondary` | vs `--sidebar-background` |
| --- | --- | --- | --- | --- |
| light `--input` `220 9% 52%` | `rgb(122,129,144)` | **3.91:1** (was 1.24) | **3.55:1** | **3.75:1** |
| dark `--input` `220 13% 46%` | `rgb(102,112,133)` | **4.00:1** (was 1.15) | **3.57:1** | **3.56:1** |
| light `--border` `220 13% 88%` | `rgb(220,223,228)` | 1.34:1 — decorative, intentional | 1.21:1 | — |
| dark `--border` `240 4% 22%` | `rgb(54,54,58)` | 1.65:1 (was 1.15) — lifts the faint card outlines | — | 1.47:1 |

Both `--input` values are chosen with ~0.55 of headroom over 3.0:1 on their *worst* surface, so a
rounding difference in the measurement script cannot flip the result. The stated floors are the
lightest/darkest values that still clear 3.0:1 everywhere (light `220 9% 56%` → 3.10:1 worst;
dark `220 13% 42%` → 3.07:1 worst). Do not go past them.

Blast radius is deliberately small: because `* { @apply border-border }` keeps using `--border`,
only the four explicit `border-input` consumers change. The `outline` button variant darkening
alongside the text boxes is a second 1.4.11 fix, not a regression.

`color-scheme` is set in CSS rather than via Next's `viewport.colorScheme` export, because the
export is static per document while the theme here is a runtime `<html class>` toggle — the CSS
declaration follows the class and fixes native scrollbars, form chrome and autofill in dark mode
(WIG · Dark Mode & Theming: "`color-scheme: dark` on `<html>` for dark themes").

### 2.4 Other audit findings

| # | Finding | Fix | Task |
| --- | --- | --- | --- |
| T-01 | Input borders 1.24:1 / 1.15:1 | §2.3 token split | FE-UX-1 |
| T-02 | No `color-scheme`, no `<meta name="theme-color">` | CSS `color-scheme` + `viewport` export per theme | FE-UX-1, FE-UX-2 |
| T-03 | Toggle is a two-state flip: `defaultTheme="system"` can never be re-selected and the control never names the current mode | Three-state light/dark/system control whose accessible name states the active mode | FE-UX-4 |
| T-04 | No `prefers-reduced-motion` anywhere — sheet slide, dialog/dropdown/select/toast `animate-in`, toast swipe all run at full motion | `@media (prefers-reduced-motion: reduce)` block zeroing durations | FE-UX-3 |
| T-05 | Mobile nav Sheet has no `overscroll-behavior: contain`; scrolling the drawer chains to the page | `overscroll-contain` on the sheet content | FE-UX-3 |
| T-06 | No `touch-action: manipulation`; every nav tap carries the double-tap-zoom delay | base-layer `touch-action` + deliberate tap highlight | FE-UX-3 |
| T-07 | Toast viewport can cover a focused control at the foot of a long panel | Raise the viewport offset; re-check with "Save Summary" focused | FE-NAV-14 |
| T-08 | Avatar has no `width`/`height` and loads from `picsum.photos` with no `preconnect` | Drop the third-party request; render initials | FE-NAV-2 |
| L-03 | **No theme toggle on `/`** — a light-mode user cannot change it before reaching the dashboard | Extract `ThemeToggle`; mount on `/`, dashboard header and `error.tsx` | FE-UX-4 |
| C-04 | Query Answering opens on a 256 px blank transcript, no empty state | Three clickable example questions | FE-NAV-14 |
| C-05 | "Enter at least 3 characters." is rendered unconditionally, so a valid input still reads as an error | Render the hint only below the minimum | FE-UX-5 |
| — | Panel headings glue emoji to text | Already mitigated (`aria-hidden` + trailing space, `AiFeaturePanel.tsx:70`); finish the job by swapping to the same Lucide icons the nav uses, single-sourced | FE-UX-6 |
| — | Dark-mode card outlines very faint | Fixed by the same `--border` lift in §2.3 | FE-UX-1 |

Recorded as working well, and not to be regressed: the friendly "The analysis service is not
configured." message; the question surviving a failed request in the input; labelled fields, a
`nav` landmark and a live region already present.

### 2.5 Screenshots

| | |
| --- | --- |
| ![Dark theme, Generate Summary panel — the textarea boundary is barely perceptible against the card](assets/ux-audit/dark-generate-summary.jpg) | ![Light theme, Generate Summary textarea focused — the focus ring is strong, which is why the resting state reads as "no border at all"](assets/ux-audit/light-generate-summary-focused.jpg) |
| **`dark-generate-summary.jpg`** — dark theme. The textarea is a 1.15:1 outline; the control reads as a placeholder floating on the card. | **`light-generate-summary-focused.jpg`** — light theme, focused. The 2 px ring passes easily; the contrast between focused and resting is exactly the problem. |
| ![Dark theme, Query Answering with a persistent error alert below an empty 256px transcript](assets/ux-audit/dark-query-answering-error.jpg) | ![Dark theme login card with two text boxes whose borders are invisible and no theme toggle](assets/ux-audit/dark-login.jpg) |
| **`dark-query-answering-error.jpg`** — the persistent `role="alert"` works (good), above the 256 px empty transcript with no empty state (C-04). | **`dark-login.jpg`** — the login card: two invisible text boxes, and no theme control anywhere on the route (L-03). |

---

## 3. Current navigation problems

From `docs/design/navigation/current-state.md` §12. Severity: **H** blocks or badly degrades a core path · **M**
clear defect · **L** polish. Only the problems this plan acts on are listed; IDs are preserved so
the two documents stay joinable.

| # | Sev | Problem | Evidence | Guideline |
| --- | --- | --- | --- | --- |
| N-01 | H | Feature selection is React state with no URL. No feature is bookmarkable, shareable, reloadable or openable in a new tab; reload always lands on "Hi User!" | `src/app/dashboard/page.tsx:116`, `:125-128`, `:204` | WIG · Navigation & State — "URL reflects state"; "Deep-link all stateful UI (if uses `useState`, consider URL sync)" |
| N-02 | H | Browser Back from a feature panel **exits the dashboard to the login page**, because selecting a feature pushes no history entry. Forward returns to a reset dashboard | `dashboard/page.tsx:116`; `app/page.tsx:38` | WIG · Navigation & State |
| N-03 | H | Zero `<Link>`/`<a>` navigation — `next/link` is never imported; both transitions are `router.push`. No modifier-click, middle-click or prefetch; the `/dashboard` bundle is fetched only after submit | grep: `useRouter` at `app/page.tsx:4`, `dashboard/page.tsx:4` | WIG · Navigation & State — "Links use `<a>`/`<Link>`"; WIG · Anti-patterns — "Inline `onClick` navigation without `<a>`" |
| N-04 | M | Switching features unmounts the panel, destroying its chat transcript and any in-flight result: the Server Action keeps running for up to 90 s and the answer is silently dropped | `QueryAnswering.tsx:13`, `WhatIfScenarios.tsx:16`, unmounted by `dashboard/page.tsx:204`; timeout `src/lib/backend.ts:29` | WIG · Content Handling — "Handle empty states — don't render broken UI"; NAR · Don'ts — "Don't ignore loading states" |
| N-05 | H | The collapsed desktop sidebar is only translated off-screen (`left: -16rem`) — never hidden, never `inert`. Its 8 nav buttons stay in the tab order, ahead of the header in DOM order, so Tab lands focus on invisible controls | `ui/sidebar.tsx:247-259`, esp. `:251` | WIG · Focus States — "Interactive elements need visible focus"; WCAG 2.4.3 / 2.4.7 |
| N-06 | M | `SidebarTrigger` exposes no `aria-expanded`, no `aria-controls`; its name is a static "Toggle Sidebar". AT can never tell whether navigation is open | `ui/sidebar.tsx:274-298` | WIG · Accessibility — "Use semantic HTML before ARIA"; WCAG 4.1.2 |
| N-07 | M | A `sidebar_state` cookie is written on every toggle and **nothing reads it**: `<SidebarProvider>` gets no `defaultOpen`, so the collapse choice is discarded on reload. The one server component that could read it renders only `children` | write `sidebar.tsx:92`; consumer `dashboard/page.tsx:107`; `dashboard/layout.tsx:21-23` | NAR · Rendering Modes — read request state in a Server Component |
| N-08 | M | `⌘/Ctrl+B` is captured on `window` with unconditional `preventDefault()` regardless of target — it fires while typing in any input and overrides Firefox's bookmarks sidebar. Also undiscoverable: no tooltip, no `kbd`, no `aria-keyshortcuts` | `ui/sidebar.tsx:105-118` | WIG · Accessibility / Touch & Interaction — keyboard alternatives must not conflict |
| N-09 | M | No skip link, and `<main>` has no `id` to skip to. A keyboard user crosses 8 nav buttons + 3 header controls to reach content on every screen | no `skip` match in `src/`; `dashboard/page.tsx:188` | WIG · Accessibility — "include skip link for main content" |
| N-10 | H | No focus management and no announcement on feature switch. Desktop strands focus in the sidebar; mobile returns it to the hamburger. `<main>` is not focusable and has no live region, so the content change is silent | `dashboard/page.tsx:125-128`, `:188` | WIG · Accessibility — "Async updates… need `aria-live="polite"`"; WCAG 2.4.3 |
| N-11 | M | `<h1>WicketWise</h1>` is identical on every screen and `document.title` never changes. No breadcrumb, tab set or title says where you are | `dashboard/page.tsx:183`; static metadata `app/layout.tsx:4-7` | WIG · Accessibility — heading hierarchy; NAR · Metadata |
| N-12 | H | `/dashboard` has no guard. Login sets no session, so the URL is directly reachable and Back after logout returns to a working dashboard | `app/page.tsx:20-46`; `dashboard/page.tsx:130-134`; no `middleware.ts` | NAR · Rendering Modes / Server Actions — auth belongs server-side |
| N-13 | L | History is listed **above** the features that create it, and the welcome screen's `QUICK_START` omits history and support entirely | `dashboard/page.tsx:63-87`, `:97-102` | WIG · Content & Copy |
| N-14 | L | `ListOrdered` is the icon for both "Past Queries" and "Query Answering" — two destinations, one glyph | `dashboard/page.tsx:68`, `:76` | WIG · Accessibility — the icon must identify its action |
| N-15 | L | The same destination is "Head-to-Head Analyzer" in the sidebar and "Head-to-Head" on the quick-start button | `dashboard/page.tsx:75` vs `:198` | WIG · Content & Copy — "Specific button labels" |
| S-01 | H | Logout calls `clearHistory()` — a permanent localStorage wipe — with no confirmation and no undo | `dashboard/page.tsx:130-134`; `dashboard-context.tsx:125-128` | WIG · Navigation & State — "Destructive actions need confirmation modal or undo window — never immediate" |
| S-02 | M | History records carry no timestamp, id or source feature, so entries cannot be sorted, dated, traced, deleted, searched or re-run; the stored `type` is never rendered | `dashboard-context.tsx:5-14`, `:111-117`; `PastInsights.tsx:28-35` | WIG · Content Handling; WIG · Locale & i18n — "Dates/times: use `Intl.DateTimeFormat`" |
| S-03 | M | Query Answering and What-If write to the same `queries` list with no provenance, so Past Queries replays hypothetical answers stripped of the What-If disclaimer | `QueryAnswering.tsx:29`, `WhatIfScenarios.tsx:30`, `:48`; `PastQueries.tsx:25-32` | WIG · Content & Copy |
| S-04 | M | Both history lists `.map()` an unbounded, append-only array with no windowing | `PastInsights.tsx:28-35`, `PastQueries.tsx:25-32` | WIG · Performance — "Large lists (>50 items): virtualize" |
| S-05 | M | The profile dialog promises to "Update the name and email shown in WicketWise on this device", but the values live in component state, vanish on reload, and "Hi User!" never reads them | `dashboard/page.tsx:230`, `:275-276`, `:191` | WIG · Content & Copy — truthful copy |
| S-06 | L | The profile dialog's inputs have no `name`, no `autoComplete`, no wrapping `<form>`, so Enter does not save | `dashboard/page.tsx:278-297` | WIG · Forms |
| L-01 | M | Login ⇄ Sign-up is `useState` with no URL — `/?mode=signup` is unlinkable, the mode is lost on reload | `app/page.tsx:13`, `:131`, `:138` | WIG · Navigation & State |
| L-02 | M | The password-mismatch error is a 5-second toast, not inline beside the field, and focus never moves to the offending input | `app/page.tsx:23-30` | WIG · Forms — "Errors inline next to fields; focus first error on submit" |
| L-04 | L | The field is labelled "Email/Username" but is `type="email"`, so a username fails browser validation; `spellCheck` is not disabled and the inputs have no `name` | `app/page.tsx:80-91` | WIG · Forms |
| C-01…C-06 | L | `...` for `…`; hyphens for em dashes; empty/error copy states the problem without a next step; `<h1>` is a flex child without `min-w-0` | see `current.md` §12 | WIG · Typography; WIG · Content & Copy; WIG · Content Handling |

Three observations shape the design rather than appearing as line items:

- **Nine of the H/M problems are one problem.** N-01, N-02, N-03, N-07, N-10 and N-11 are all
  symptoms of "the URL does not know which feature you are in". Patching them individually
  (`?feature=` plus a manual history shim plus a manual announcer) costs more than adopting the
  mechanism that provides all six.
- **The DOM order is wrong for a keyboard.** The nav precedes the header and main, and the
  collapsed sidebar stays in the tab order (N-05), so collapsing the sidebar to "get it out of
  the way" makes keyboard navigation strictly worse. This has to be fixed in the primitive.
- **The dashboard is one `"use client"` page importing all eight panels**
  (`dashboard/page.tsx:1`, `:20-27`), including `AboutUs.tsx` and `ContactUs.tsx`, which render
  static prose and use no hook (NAR · Do's: "Start with Server Components"). The entire feature
  surface downloads before anything paints.

---

## 4. The two options

Full proposals: `docs/design/navigation/option-routes.md` (**Routes**) and `docs/design/navigation/option-workspace.md`
(**Workspace + ⌘K**). Both put the URL in charge, both split the theme tokens, both fix the
sidebar primitive, both hoist transcripts and in-flight requests into a provider in the layout.
They differ on *where feature identity lives* and *what the primary way to move is*.

- **Routes** — `/dashboard/summary`, `/dashboard/h2h`, `/dashboard/ask`, … Eight segments, the
  sidebar becomes `<Link>`, the dashboard layout becomes a real Server Component, inputs ride in
  search params (`?q=`, `?a=&b=`).
- **Workspace** — `/dashboard?tool=<slug>&q=…`. One page reads `searchParams` on the server and
  renders the chosen panel via `next/dynamic`; a ⌘K command palette becomes the primary mover,
  with sidebar links, a persistent history rail (≥1280 px) and a mobile bottom tab bar as the
  other entry points.

### 4.1 Trade-off table

Scores 1–5, 5 best. Weight reflects this project: a two-person team (lead + junior), a
just-finished refactor to protect, and a planned data/RAG expansion.

| Criterion | W | Routes | Workspace | Why |
| --- | --- | --- | --- | --- |
| **User task success & discoverability** | ×3 | **4** | 5 | Workspace wins on discoverability: ⌘K finds a tool, a recent question *or* an example prompt in one keystroke, and the history rail lets you revisit a result without losing the tool you are in. Routes' history-as-a-page replaces your work. But a palette only helps users who know it exists — and the four features already fit in one unscrolled sidebar group, so the discovery problem is small today |
| **Accessibility** | ×3 | **5** | 3 | Routes get a unique `<h1>`, a changing `document.title`, real `aria-current="page"` from `usePathname()`, and native Back/Forward for free. Workspace matches all of that with `generateMetadata`, but adds a hand-rolled combobox (`role="combobox"` + `aria-expanded` + `aria-controls` + `aria-activedescendant` over a `listbox`, Esc, focus restore, result count in a live region) — correct in the proposal, and the most likely thing in either plan to ship subtly broken |
| **Shareability / deep links** | ×3 | **5** | 4 | Both are shareable. `/dashboard/h2h?a=Kohli&b=Rohit` is readable, typeable and canonical; `?tool=head-to-head&p1=…&p2=…` needs a param allow-list, a malformed-param `redirect()` and a canonical-URL rule. Routes also give per-segment OG/metadata without reading params |
| **Implementation effort (lead + junior, small subagents)** | ×3 | **5** | 2 | Routes: 12 steps, 8×S + 4×M, no new dependency; the repeated unit is "one folder, one `page.tsx`, one island" — mechanical, reviewable, parallel, junior-safe. Workspace: 16 tasks, self-estimated 3–4 focused days, and four genuinely novel components (palette, history rail, tab bar, param parser) plus a `cmdk`-or-hand-roll decision |
| **Risk to the just-finished refactor** | ×2 | **4** | 3 | Routes churn more files but each step is revertible, and steps 1–4 are pure refactors that land *before* any URL changes; only step 5 is a cut-over. Workspace touches fewer files but rewrites `dashboard/page.tsx` into a server component reading `searchParams` on day one, and three nav surfaces can drift out of sync with the registry |
| **Mobile UX** | ×2 | **3** | 5 | Workspace's bottom tab bar is decisively better one-handed than a hamburger. Routes leave the Sheet in place — but **the tab bar is additive and orthogonal to the URL scheme**, so this gap is a graft, not a reason to lose |
| **Evolvability (data/RAG roadmap)** | ×2 | **4** | 4 | New question types over a 2008–2026 dataset are more likely to arrive as *richer parameters on `ask`* (season, venue, format filters) than as new top-level tools — and both schemes carry params. If they do arrive as tools, routes cost one folder each (sprawl, but typed and code-split); workspace costs one registry entry (cheaper, but every tool keeps paying the dynamic-rendering cost of a param-reading page) |
| **Weighted total** | | **4.35** | 3.65 | |

Two correctness notes behind the scores:

- A `page.tsx` that reads `searchParams` is **always dynamically rendered**, and
  `generateMetadata` reading params forces a server round trip on every tool switch. Workspace
  accepts this knowingly ("the workspace is private and `noindex`"), but it means each tool
  switch costs an RSC fetch where routes serve a prefetched segment.
- Workspace's own claim that search params avoid remounting shared chrome is true of routes too:
  **a layout does not remount across sibling segments.** `/dashboard/layout.tsx` hosting the
  header, nav and request store gives exactly the same guarantee. That removes the main technical
  argument for params over segments.

### 4.2 Decision

**Adopt Routes.** The tiebreaker is not elegance, it is the execution model. The work is to be
done by small subagents against disjoint file sets, and routes decompose into independent,
verifiable units that fit in 30–60 minutes each with a clean revert at every step. Workspace's
best ideas are the palette and the rail — both of which are *additions to a working IA*, not
prerequisites for one. Building them first means the a11y-riskiest component blocks the fix for
nine high-severity bugs.

Recorded as the decision; see §10 for the ADR summaries.

### 4.3 What we graft from Workspace

1. **`src/lib/nav.ts` — one registry** (`{ slug, href, label, shortLabel, group, description,
   keywords, icon }`), imported by server and client, with no `"use client"` directive. Replaces
   `NAV_GROUPS`, `PANEL_BY_NAME` and `QUICK_START`, and structurally kills N-14 and N-15 — label
   and icon can no longer disagree because there is one of each. **FE-NAV-1.**
2. **Mobile bottom tab bar** — four primary features plus "More", `env(safe-area-inset-bottom)`,
   ≥44 px targets (WIG · Safe Areas & Layout). Pure addition on top of `<Link>`. **FE-NAV-13.**
3. **Staged cold-start copy** — not one static line but `Asking…` → at 8 s "Waking the analysis
   service…" → at 45 s "Still waking. Your question is safe; the answer will appear here."
   **FE-UX-5.**
4. **History hygiene** — 50-item cap, `v1 → v2` guarded migration, per-item delete, and
   `clearHistory` behind a confirmation *with a 10 s undo toast* rather than a modal alone
   (S-01, S-04). **FE-NAV-10, FE-NAV-11.**
5. **⌘K palette — as Phase 3, built on the registry**, lazy-imported on first open so it costs
   nothing until used, with a visible `<kbd>` and `aria-keyshortcuts`. **FE-NAV-15.**

Explicitly **not** grafted: the persistent history rail as an `<aside>` (a ≥1280 px three-column
layout is a layout project of its own — revisit after FE-NAV-10 proves the record shape), and
`cmdk` as a dependency (decide inside FE-NAV-15, default to hand-rolled on the existing Radix
`Dialog`).

---

## 5. Target information architecture

### 5.1 Sitemap and URL scheme

```
/                              Login / sign-up          ?mode=signup              (L-01)
/dashboard                     Overview — orientation + 4 task cards + recent activity
/dashboard/summary             Generate Summary         ?q=<question>
/dashboard/h2h                 Head-to-Head Analyzer    ?a=<player>&b=<player>
/dashboard/ask                 Query Answering          ?q=<question>
/dashboard/what-if             What-If Scenarios        ?q=<scenario>
/dashboard/history/insights    Past Insights            ?from=<slug>
/dashboard/history/queries     Past Queries             ?from=<slug>
/dashboard/about               About Us                 (server, zero JS)
/dashboard/contact             Contact Us               (server, zero JS)
/_not-found                    404 — new
```

Rules:

- **Slugs are the identity.** Short, stable, lowercase, declared once in `src/lib/nav.ts`. The
  display label stops being a map key (N-15).
- **Search params carry the question, never the answer.** A result is model-written prose behind
  a metered, rate-limited, ~90 s call. A shared link therefore **pre-fills and waits**: the
  question is shown with a primed "Run This Analysis" button. Auto-running on load would let one
  pasted link burn the 10-req/min budget in `src/app/actions/shared.ts` and trigger a cold start
  nobody asked for. Say so in the UI — "Answers are stored on the device that asked" — so a
  recipient is not left wondering where the result went.
- **Params are written with `router.replace` on submit only.** Typing never writes the URL: a
  per-keystroke write means a re-render and a history entry per character.
- `q` is capped at `QUERY_MAX_LENGTH` (`src/lib/input-limits.ts`) on read, not just on submit; an
  over-long or malformed param is clamped and the panel says it was clamped.
- **`robots: { index: false, follow: false }` on the `/dashboard` segment, in the same commit as
  the cut-over.** Routes make a surface behind a simulated login crawlable for the first time —
  this is a risk the migration *introduces* and it must not lag behind it.

### 5.2 Layout and component diagram

```mermaid
graph TD
  RL["app/layout.tsx — server<br/>metadata.title.template · viewport.themeColor"]
  PR["app/providers.tsx — client<br/>ThemeProvider · Toaster"]
  DL["app/dashboard/layout.tsx — SERVER (rewrite)<br/>cookies() → sidebar_state → defaultOpen<br/>maxDuration = 120 · robots: noindex"]

  SK["SkipLink → #main-content"]
  SB["DashboardSidebar — client<br/>&lt;Link&gt; per nav.ts entry<br/>aria-current from usePathname()"]
  HD["SiteHeader — client<br/>ThemeToggle · ProfileMenu"]
  BC["Breadcrumbs — server"]
  MN["main#main-content tabIndex=-1"]
  RA["RouteAnnouncer — client<br/>focus #page-title · aria-live"]
  TB["MobileTabBar — client (&lt;768px)"]

  DP["dashboard/page.tsx — server<br/>Overview"]
  FS["dashboard/{summary,h2h,ask,what-if}/page.tsx — server<br/>metadata · h1 · loading.tsx · error.tsx"]
  FI["Feature islands — client<br/>AiFeaturePanel / ChatPanel"]
  HP["dashboard/history/{insights,queries}/page.tsx — server shell"]
  HL["History lists — client (localStorage)"]
  AP["dashboard/{about,contact}/page.tsx — SERVER, zero JS"]

  DC["DashboardProvider — history, localStorage v2"]
  RS["RequestStoreProvider — in-flight requests + transcripts, keyed by slug"]

  RL --> PR --> DL
  DL --> SK & SB & HD & MN & TB
  HD --> BC
  MN --> RA
  DL -.hosts.-> DC & RS
  MN --> DP & FS & HP & AP
  FS --> FI
  HP --> HL
  FI -.reads/writes.-> RS
  FI -.saves to.-> DC
  HL -.reads.-> DC
```

The load-bearing property: **`dashboard/layout.tsx` does not remount when you move between
sibling segments.** `DashboardProvider` and `RequestStoreProvider` live there, so a 90 s request
started in `/dashboard/ask` survives a trip to `/dashboard/h2h` and back (N-04) — the one thing
routing gives for free that page-level `useState` cannot.

Server/client split (NAR · Rendering Modes): **server** = root layout, dashboard layout, every
`page.tsx`, breadcrumbs, every `loading.tsx`, About, Contact. **Client islands only** = sidebar,
header, route announcer, mobile tab bar, the four feature forms, the two history lists,
providers. Today's single client page ships all eight panels before first paint; after, each
route ships its own island — **routes are the code split**, so no `next/dynamic` is needed.

### 5.3 State model

| State | Home | Why |
| --- | --- | --- |
| Which feature is open | **URL pathname** | Deep links, Back/Forward, prefetch, `aria-current`, per-page metadata — one move, six fixes |
| Submitted inputs (`q`, `a`, `b`) | **URL search params**, written with `replace` on submit | Shareable, survives reload, keeps history clean |
| Draft typing | local `useState` in the island | Per-keystroke URL writes cost a re-render and a history entry each |
| Login/sign-up mode | **`?mode=signup`** | L-01 |
| In-flight request + chat transcript | **`RequestStoreProvider` in the dashboard layout, keyed by slug** | Survives a route change (N-04); layouts do not remount across siblings |
| Saved history | `DashboardProvider` → localStorage `wicketwise:*:v2` | No backend; device-local by design, and said so in the UI |
| Sidebar collapsed | **cookie, read in the server layout** → `defaultOpen` | The cookie is already written and nothing reads it (N-07); a server read avoids a flash |
| Theme | `next-themes`, unchanged | Measured working — do not touch the mechanism, only the tokens |
| Palette / dialogs open | local `useState` | Ephemeral; not worth a history entry |
| Profile name/email | `DashboardProvider` + localStorage, or the copy changes | Today the dialog promises persistence it does not deliver (S-05) — pick one |

No new dependency: `usePathname` + `useSearchParams` + `router.replace` covers it. `nuqs` is a
reasonable later swap; four params do not earn it.

---

## 6. Accessibility & keyboard plan

**Landmarks and DOM order.** `SkipLink` → `<header>` (banner) → `<nav aria-label="Features and
history">` → `<main id="main-content" tabIndex={-1}>` → `<footer>`. Breadcrumbs are
`<nav aria-label="Breadcrumb"><ol>`. `<main>` finally gets an `id` to skip to (N-09).

**Headings.** Each page owns a unique `<h1 id="page-title">`; panels drop their `<h2>` self-title
(the page owns the name now). `metadata.title.template = "%s · WicketWise"` makes
`document.title` change for the first time (N-11). `scroll-margin-top` on heading anchors per
WIG · Accessibility.

**Focus on navigation.** `RouteAnnouncer` watches `usePathname()`. On **change only — never on
first mount**, because stealing focus on page load is its own bug — it focuses `#page-title`
(`tabIndex={-1}`), resets scroll to top, and writes the page name into a persistent
`aria-live="polite"` region (N-10). One component fixes both the desktop case (focus stranded in
the sidebar) and the mobile case (focus bounced back to the hamburger).

**Collapsed sidebar.** The offcanvas panel gets `hidden` + `inert` when collapsed, removing eight
phantom tab stops that currently sit ahead of the header (N-05). `SidebarTrigger` gains
`aria-expanded`, `aria-controls` and `aria-keyshortcuts`, plus a tooltip printing the shortcut
(N-06, N-08).

**Keyboard map** — every shortcut must ignore editable targets (`input`, `textarea`,
`[contenteditable]`, and any element inside one) and must call `preventDefault()` **only when it
actually acts**:

| Keys | Action | Notes |
| --- | --- | --- |
| `Tab` / `Shift+Tab` | Standard traversal | Skip link is the first focusable node |
| `Enter` / `Space` | Activate link / button | Nav items are real `<a>`, so `Enter` navigates and `Space` scrolls — correct semantics, not a bug (N-03) |
| `⌘/Ctrl + click`, middle click | Open a feature in a new tab | Impossible today; works the moment nav items are links |
| `⌘/Ctrl + B` | Toggle sidebar | Target-guarded; conditional `preventDefault()`; discoverable via tooltip + `<kbd>` |
| `⌘/Ctrl + K` | Command palette (Phase 3) | `preventDefault()` only when we open, so Firefox's search bar still works when we do not |
| `Esc` | Close sheet / dialog / dropdown / palette | Radix already provides focus trap and restore |
| `?` | Shortcut sheet (Phase 3) | Only outside editable targets |
| `Alt+←` / Back | Previous feature | Fixed by routing (N-02) |

**Forms** (WIG · Forms). Errors inline beside the field, and focus moves to the first error on
submit (L-02) — not a 5-second toast. `type="text" inputMode="email" spellCheck={false}` on the
"Email/Username" field, since the label admits a username (L-04). `name` + `autoComplete` on the
profile dialog's inputs, wrapped in a `<form>` so Enter saves (S-06). Submit buttons stay enabled
until the request starts.

**Destructive actions.** Logout confirms, names what is lost, defaults to "Keep History", and
offers a 10 s undo (S-01).

**Motion.** `@media (prefers-reduced-motion: reduce)` zeroes `animate-in`, sheet slide, dialog
and toast animations (T-04). `touch-action: manipulation` and a deliberate
`-webkit-tap-highlight-color` in the base layer; `overscroll-behavior: contain` on the sheet
(T-05, T-06).

**Acceptance bar, applied to every task that touches UI:** zero new axe violations in **both**
themes; measured input-border contrast **≥3:1 in both themes**; the keyboard matrix above walked
by hand on desktop and on a 375 px viewport.

---

## 7. Empty, loading, error and cold-start states

**Loading.**

- *Route level:* a `loading.tsx` per feature segment rendering a skeleton shaped like the panel,
  so a navigation paints instantly instead of waiting on its island. The bodies share one
  `<PanelSkeleton>` so eight files stay one component (`skeleton.tsx` finally earns its place —
  it is currently unused outside `SidebarMenuSkeleton`).
- *Request level:* keep what works — `aria-busy` on the inputs, a disabled submit with a changed
  label, the optimistic user bubble.
- *History level:* keep the `hydrated === false` copy, with `…` (C-01).

**Cold start (Render free tier, ~60 s).** This is the app's defining latency and it deserves
staged copy rather than one static line (grafted from Workspace):

| Elapsed | Message |
| --- | --- |
| 0 s | "Asking…" / "Generating…" — plus an indeterminate progress affordance so the wait reads as progress |
| 8 s | "Waking the analysis service — the first request after a quiet spell can take up to a minute." (today's `BACKEND_WAKE_HINT`, `AiFeaturePanel.tsx:11-12`) |
| 45 s | "Still waking. Your question is safe; the answer will appear here." |
| timeout | The error alert, with "Try again" **and** the question still in the input (already works — do not regress it) |

**Empty.**

- `/dashboard` overview: one line of orientation, four task cards built from `nav.ts`
  descriptions, plus recent activity — so history and support are reachable from the first screen
  (N-13).
- `/dashboard/ask`: three clickable example questions in place of the 256 px void (C-04). Each is
  a real `<Link href="/dashboard/ask?q=…">`, so they are shareable and middle-clickable too.
- History: "No saved insights yet." gains the next step — a link to the feature that fills it
  (C-03, WIG · Content & Copy: "Error messages include fix/next step").
- Helper text renders only when the input is actually below the minimum (C-05).

**Error.**

- Per-feature `error.tsx` keeps the shell and the other seven features alive; today one boundary
  covers both routes.
- `not-found.tsx` replaces the unstyled `<p>Feature not found.</p>`; `global-error.tsx` covers a
  root-layout throw, which currently white-screens.
- Both carry a link home **and** the theme toggle — `error.tsx` has no theme control today.
- Keep the persistent `role="alert"` alongside the toast: the toast auto-dismisses in 5 s on a
  request the panel itself warns can take 90 s.
- Keep "The analysis service is not configured." — it was recorded as working well.

---

## 8. Migration plan

Four phases. Each task is independently shippable; the single cut-over is isolated and
revertible.

| Phase | Tasks | Outcome | Revert |
| --- | --- | --- | --- |
| **0 — Quick fixes** | FE-UX-1…6 | The visible bug is gone: input borders ≥3:1 in both themes, `/` has a theme toggle, motion preference honoured, copy cleaned. **No navigation change at all.** | Per-file, trivial |
| **1 — Shell & primitives** | FE-NAV-1…4 | Registry exists; `dashboard/layout.tsx` is a real Server Component with skip link, header, `<main>`, cookie-driven `defaultOpen`; sidebar primitive is keyboard-correct; the request store is mounted. **Still `useState` selection — pure refactor, no URL change** | Per-task; the shell works with the old page |
| **2 — Cut-over** | FE-NAV-5…9 | Eight segments; the sidebar becomes `<Link>`; `PANEL_BY_NAME` is deleted; conventions, announcer, metadata, `noindex` and param prefill land | Revert FE-NAV-5; the Phase 1 shell stays |
| **3 — Additive** | FE-NAV-10…16 | History v2, logout confirm, login route, mobile tab bar, copy pass, ⌘K, verification sweep | Per-task |

Sequencing rules that are not negotiable:

1. **Phase 0 ships alone, first.** It is the only bug a user can see today.
2. **FE-NAV-4 (request store) lands before FE-NAV-5 (cut-over).** If the store is forgotten, the
   cut-over turns N-04 from "switching features drops your answer" into "navigating drops your
   answer" — same bug, now with a URL.
3. **`robots: noindex` ships in the same commit as the cut-over**, not in FE-NAV-8's commit.
4. **FE-NAV-15 (palette) is last and optional.** If the budget runs out, the IA is complete
   without it.
5. **N-12 (`/dashboard` has no auth guard) stays open.** Routes do not make it worse and fixing
   it needs a real session. Note it in the PR; do not scope-creep into auth.

---

## 9. Task breakdown

Conventions for every task below:

- **Verify (all):** `npm run typecheck` · `npm run lint` · `npm run format:check` ·
  `npm run build`. Browser checks use the `wicketwise-dev` preview config (`.claude/launch.json`,
  port 9002).
- **Contrast re-measure** means: for each of the seven audited fields, read the computed
  `border-color` and the computed `background-color` of the element behind it, and compute the
  WCAG ratio — the exact method in `docs/planning/assets/ux-audit/ux-audit.json`. Both themes. Pass is **≥3.0:1**.
- **Keyboard check** means: Tab from the top of the document and record every stop in order; no
  stop may be invisible.
- Commit messages are Conventional Commits with a `frontend` scope, matching the branch's
  history (`fix(frontend): …`, `refactor(frontend): …`).
- Owners: **lead** = shared primitives, the cut-over, anything touching `ui/`, context or
  tokens. **junior** = additive files, copy, conventions, documented single-file edits.

### Phase 0 — quick fixes

---

**FE-UX-1 — Split `--border` / `--input` tokens and add `color-scheme`**
owner: lead · size: S · depends_on: —
files: `src/app/globals.css`

Steps

1. In `:root`: set `--border: 220 13% 88%`, `--input: 220 9% 52%`, add `color-scheme: light`.
2. In `.dark`: set `--border: 240 4% 22%`, `--input: 220 13% 46%`,
   `--sidebar-border: 240 4% 22%`, add `color-scheme: dark`.
3. Add a comment above each pair: what the token is for, the measured before, the target after,
   and the floor value — matching the existing commented tokens in this file
   (`--muted-foreground`, `--destructive`).
4. Change nothing else. Do **not** touch `* { @apply border-border }`.

Acceptance criteria

- Measured input-border contrast **≥3:1 in both themes** on all seven audited fields. Expected:
  light **3.91:1** vs `--background`, 3.55:1 vs `--muted`, 3.75:1 vs `--sidebar-background`; dark
  **4.00:1**, 3.57:1 vs `--secondary`, 3.56:1 vs `--sidebar-background`.
- Text and placeholder contrast unchanged (19.9 / 19.06 and 6.51 / 7.87).
- The `outline` button variant (`button.tsx:16`) and the Select trigger (`select.tsx:22`)
  visibly gain a boundary in both themes.
- Dark-mode scrollbars and native form chrome render dark.
- No layout shift: only `border-color` changes, never border width.

Verify: the four npm commands; preview `/` and `/dashboard/…` in both themes; contrast
re-measure.

Commit: `fix(frontend): split --input from --border so control boundaries meet WCAG 1.4.11`

---

**FE-UX-2 — Title template and `themeColor` viewport export**
owner: junior · size: S · depends_on: —
files: `src/app/layout.tsx`

Steps

1. `metadata.title` becomes `{ default: "WicketWise", template: "%s · WicketWise" }`.
2. Add `export const viewport: Viewport` with `themeColor: [{ media: "(prefers-color-scheme: light)", color: "#ffffff" }, { media: "(prefers-color-scheme: dark)", color: "#09090b" }]`.
3. Do **not** set `viewport.colorScheme` — it is static per document and the theme is a runtime
   class; FE-UX-1 handles it in CSS. Leave a comment saying so.
4. Leave `suppressHydrationWarning` and the existing comment alone.

Acceptance: `<meta name="theme-color">` present with both media variants; `document.title` is
still "WicketWise" on `/` (no page overrides a title yet); mobile browser chrome matches the page
background in dark mode.
Verify: the four npm commands; preview, inspect `<head>`.
Commit: `feat(frontend): add title template and theme-color metadata`

---

**FE-UX-3 — `prefers-reduced-motion`, `touch-action`, sheet `overscroll-behavior`**
owner: junior · size: S · depends_on: FE-UX-1 (same file, serialise)
files: `src/app/globals.css`, `src/components/ui/sheet.tsx`

Steps

1. In `globals.css`, add a base-layer `@media (prefers-reduced-motion: reduce)` block setting
   `animation-duration: 0.01ms !important; animation-iteration-count: 1 !important;
   transition-duration: 0.01ms !important; scroll-behavior: auto !important` for
   `*, *::before, *::after`.
2. Add `touch-action: manipulation` and an intentional `-webkit-tap-highlight-color` to the
   `body` rule.
3. Add `overscroll-contain` to `SheetContent`'s class list.

Acceptance: with "Reduce motion" on in macOS System Settings, the mobile nav sheet, every dialog,
the dropdown, the select and toasts appear without sliding or fading; scrolling the open mobile
nav sheet to its end does not scroll the page behind it; nav taps on a touch device have no
~300 ms delay.
Verify: the four npm commands; preview at 375 px with reduced motion forced.
Commit: `fix(frontend): honour prefers-reduced-motion and contain sheet overscroll`

---

**FE-UX-4 — Extract `ThemeToggle`, make it three-state, mount it on `/` and `error.tsx`**
owner: lead · size: M · depends_on: —
files: `src/components/theme-toggle.tsx` (new), `src/app/page.tsx`,
`src/app/dashboard/page.tsx` (delete the local definition and import instead), `src/app/error.tsx`

Steps

1. Move `ThemeToggle` out of `dashboard/page.tsx:310-329` into its own client component.
2. Make it three-state — Light / Dark / System — as a Radix dropdown with
   `aria-label="Theme"`, a checked item for the active value, and an accessible name that
   **states the current mode** ("Theme: Dark"), not a bare "Toggle dark mode" (T-03). Keep the
   `dark:hidden` / `hidden dark:block` glyph swap so no `mounted` guard or flicker is needed, and
   render the *resolved* glyph for `system`.
3. Mount it in the login page header area (L-03) and in `error.tsx`.
4. Mark the icon `aria-hidden="true"` (WIG · Accessibility).

Acceptance: the control appears on `/`, `/dashboard` and the error boundary; all three states are
reachable and `system` is re-selectable after an explicit choice; the accessible name names the
active mode; no hydration warning; no flash of the wrong theme on reload in either mode.
Verify: the four npm commands; preview `/` → toggle → reload → state persists; macOS appearance
switch while on `system` flips the app.
Commit: `feat(frontend): extract a three-state theme toggle and mount it on every route`

---

**FE-UX-5 — Conditional helper text, staged cold-start copy, `…` typography**
owner: junior · size: M · depends_on: —
files: `src/components/AiFeaturePanel.tsx`, `src/components/ChatPanel.tsx`,
`src/components/GenerateSummary.tsx`, `src/components/HeadToHeadAnalyzer.tsx`,
`src/components/PastInsights.tsx`, `src/components/PastQueries.tsx`,
`src/components/QueryAnswering.tsx`

Steps

1. Render the "Enter at least N characters." hint **only when the current value is below the
   minimum**; keep `aria-describedby` wired when it is shown (C-05).
2. Replace `...` with `…` and hyphens-as-dashes with `—` in all pending/loading/prose copy
   (C-01, C-02): "Generating…", "Comparing…", "Asking…", "Thinking…", "Loading saved insights…",
   `BACKEND_WAKE_HINT`, `truncationNote`.
3. Stage the cold-start message by elapsed time: immediate → 8 s → 45 s per §7. Drive it from one
   small hook or a timestamp in the panel; keep the string constants exported from
   `AiFeaturePanel.tsx` so both panels share them.
4. Do not change the persistent `role="alert"` or the `aria-live="polite"` result region — both
   were recorded as working.

Acceptance: a valid input shows no hint; the hint reappears below the minimum; the cold-start
message advances through all three stages on a real cold request and is announced politely, not
assertively; no `...` remains in user-visible copy (`grep -rn '\.\.\.' src/components`).
Verify: the four npm commands; preview a cold request on Query Answering, watching the copy and a
screen reader.
Commit: `fix(frontend): make input hints conditional and stage cold-start copy`

---

**FE-UX-6 — Replace emoji headings with registry-sourced Lucide icons**
owner: junior · size: S · depends_on: FE-NAV-1, FE-UX-5 (same files)
files: `src/components/AiFeaturePanel.tsx`, `src/components/ChatPanel.tsx`, and the six panel call
sites (`GenerateSummary`, `HeadToHeadAnalyzer`, `QueryAnswering`, `WhatIfScenarios`,
`PastInsights`, `PastQueries`, `AboutUs`, `ContactUs`)

Steps

1. Change the `icon?: string` prop to `icon?: LucideIcon`; render it as
   `<Icon aria-hidden="true" className="…" />` **outside** the heading's text node.
2. Source each icon from `src/lib/nav.ts` so the panel and the nav item cannot disagree (N-14:
   `ListOrdered` is currently used for two different destinations — give Past Queries its own
   glyph in the registry).
3. Delete the emoji strings from the call sites.

Acceptance: a screen reader announces the heading as the plain feature name with no glyph; the
icon beside the heading matches the sidebar icon for the same feature; no two nav entries share
an icon; `grep -rnP '[\x{1F300}-\x{1FAFF}]' src/` returns nothing in component code.
Verify: the four npm commands; preview each panel; VoiceOver rotor heading list.
Commit: `refactor(frontend): source panel heading icons from the nav registry`

### Phase 1 — shell & primitives

---

**FE-NAV-1 — `src/lib/nav.ts`, the single navigation registry**
owner: lead · size: S · depends_on: —
files: `src/lib/nav.ts` (new), `src/lib/nav.test.ts` (new)

Steps

1. Export `NAV_ITEMS`: `{ slug, href, label, shortLabel, group: "features" | "history" |
   "support", description, keywords: string[], icon: LucideIcon }`, ordered
   **Features → History → Support** (N-13 — the two views that are empty for a new user stop
   sitting above the four that fill them).
2. Export `NAV_BY_SLUG` (a `Map`, built once at module load) and helpers `navItem(slug)`,
   `isNavSlug(value)`.
3. No `"use client"` directive — the file must be importable from both sides.
4. Tests: slugs unique; icons unique; `href` always `/dashboard/<slug-path>`; every label is
   Title Case; `shortLabel` ≤ 14 chars (it has to fit the mobile tab bar).

Acceptance: the four features, two history views and two support pages are all present; the file
imports no React component other than icon types; tests pass.
Verify: the four npm commands.
Commit: `refactor(frontend): add a single navigation registry`

---

**FE-NAV-2 — Server `dashboard/layout.tsx` shell**
owner: lead · size: M · depends_on: FE-NAV-1, FE-UX-4
files: `src/app/dashboard/layout.tsx`, `src/components/skip-link.tsx` (new),
`src/components/dashboard/site-header.tsx` (new), `src/components/dashboard/profile-menu.tsx`
(new), `src/app/dashboard/page.tsx` (shrink only — selection still `useState`)

Steps

1. `dashboard/layout.tsx` stays a Server Component and becomes the real shell: `await cookies()`
   → `sidebar_state` → `<SidebarProvider defaultOpen={…}>` (N-07); keep `maxDuration = 120`.
2. First focusable node is `<SkipLink href="#main-content">` (`sr-only focus:not-sr-only`, N-09).
3. Render `<SiteHeader>` (client: `SidebarTrigger`, title, `ThemeToggle`, `ProfileMenu`), then
   `<main id="main-content" tabIndex={-1}>{children}</main>`.
4. After `</main>`, render the **`<footer>` landmark** that §6's landmark list promises — the one
   element in that list no task produced. Keep it empty of content here except the attribution
   slot: data task **DB-6** (`03`) owns the `<Attribution />` component and the ODC-By notice string
   that fills it (`02` §5.2(b)), and every screen showing a derived answer sits under
   `/dashboard/*`, so this one mount discharges ODC-By §4.3 for the whole product. **Whichever of
   the two tasks lands first adds the element; whichever lands second keeps it** and only fills the
   slot — do not delete a `<footer>` DB-6 already added, and do not inline the notice text here.
5. Host `DashboardProvider` here so history does not remount across routes.
6. Move `ProfileDropdown` out of `dashboard/page.tsx:230-305`; drop the `picsum.photos` avatar for
   initials (T-08); wrap the dialog fields in a `<form>` with `name` + `autoComplete` (S-06); and
   either persist name/email or change the copy that promises it (S-05) — pick one and say which
   in the commit body.
7. `<h1>` in the header gets `min-w-0 truncate` (C-06) **until** FE-NAV-8 moves the `<h1>` to the
   page, at which point the header's text becomes a `<p>`/link.
8. `dashboard/page.tsx` keeps rendering today's panels from `useState`. **No URL change in this
   task.**

Acceptance: collapsing the sidebar and reloading preserves the collapsed state with no flash;
Tab from the top of the document hits the skip link first and activating it moves focus into
`<main>`; the document exposes `banner` / `main` / `contentinfo` landmarks (the `<footer>` is
present even while empty, so DB-6 has somewhere to mount); no `picsum.photos` request in the
network panel; the profile dialog saves on Enter; the app behaves identically otherwise.
Verify: the four npm commands; preview; keyboard check; network panel.
Commit: `refactor(frontend): make the dashboard layout a real server shell`

---

**FE-NAV-3 — `ui/sidebar.tsx` accessibility**
owner: lead · size: M · depends_on: —
files: `src/components/ui/sidebar.tsx`

Steps

1. Collapsed `offcanvas` panel gets `hidden` **and** `inert` so its eight buttons leave the tab
   order (N-05). Keep the transform for the animation; add the attributes at the end of it, or
   accept an instant hide under reduced motion.
2. `SidebarTrigger` gains `aria-expanded={open}`, `aria-controls` pointing at the panel's `id`,
   and `aria-keyshortcuts="Meta+B Control+B"`; its accessible name states the action and the
   state.
3. Wrap it in a `Tooltip` printing `⌘ B` (non-breaking space, WIG · Typography) so the shortcut
   is discoverable (N-08).
4. The `window` keydown handler ignores events whose target is an `input`, `textarea`, `select`
   or `[contenteditable]` (or inside one), and calls `preventDefault()` **only when it toggles**.
5. Pass `tooltip={item.label}` to `SidebarMenuButton` so an icon-only collapsed rail still names
   its items.

Acceptance: with the sidebar collapsed, Tab from the top never lands on an invisible control
(record the stop order before and after); a screen reader reports the trigger's expanded state;
typing "b" inside the Generate Summary textarea while holding ⌘ does not toggle the sidebar; in
Firefox, ⌘B still opens bookmarks when focus is in a text field.
Verify: the four npm commands; preview; keyboard check in Chrome and Firefox; VoiceOver.
Commit: `fix(frontend): make the collapsed sidebar inert and expose its trigger state`

---

**FE-NAV-4 — Request and transcript store, keyed by feature**
owner: lead · size: M · depends_on: FE-NAV-2, FE-UX-5
files: `src/contexts/request-store.tsx` (new), `src/hooks/use-ai-feature.ts`,
`src/components/QueryAnswering.tsx`, `src/components/WhatIfScenarios.tsx`,
`src/components/ChatPanel.tsx`

Steps

1. New client provider holding, per slug: the chat transcript, the last result, the last error and
   the in-flight promise/pending flag.
2. Mount it in `dashboard/layout.tsx` (above `children`), **not** in any page.
3. `useAiFeature` reads and writes through it instead of local state, keyed by the caller's slug.
4. Panels render from the store, so an unmount/remount restores the transcript rather than
   dropping it (N-04).
5. Keep the existing error contract exactly: `error` cleared at the start of every run, toast plus
   persistent `role="alert"`.

Acceptance: start a question in Query Answering, switch to Head-to-Head while it is in flight,
switch back — the answer is there (or still pending), and the transcript is intact; a second
submit while one is pending is still blocked; no memory growth across 20 switches.
Verify: the four npm commands; preview against a cold backend; React DevTools to confirm the
provider does not remount.
Commit: `fix(frontend): keep transcripts and in-flight requests across feature switches`

### Phase 2 — cut-over

---

**FE-NAV-5 — Eight route segments; the sidebar becomes `<Link>`**
owner: lead · size: M · depends_on: FE-NAV-1, FE-NAV-2, FE-NAV-3, FE-NAV-4
files: `src/app/dashboard/{summary,h2h,ask,what-if,about,contact}/page.tsx` (new),
`src/app/dashboard/history/{insights,queries}/page.tsx` (new),
`src/components/dashboard/dashboard-sidebar.tsx` (new), `src/app/dashboard/page.tsx` (rewrite as
the server Overview), `src/components/AboutUs.tsx`, `src/components/ContactUs.tsx`

Steps

1. Create one server `page.tsx` per slug; each renders its client island (or, for About/Contact,
   the prose directly).
2. **Drop `"use client"` from `AboutUs.tsx` and `ContactUs.tsx`** — they render static prose and
   use no hook (NAR · Do's).
3. `dashboard-sidebar.tsx` renders `<Link href>` per `NAV_ITEMS`, with
   `aria-current={pathname === href ? "page" : undefined}` from `usePathname()`.
4. Rewrite `dashboard/page.tsx` as a ~40-line **server** Overview: orientation line + four task
   cards from `nav.ts` descriptions + links into history and support (N-13).
5. Delete `NAV_GROUPS`, `PANEL_BY_NAME`, `QUICK_START`, `FeaturePanel`, `selectedFeature` and the
   `<p>Feature not found.</p>` fallback.
6. **In this same commit:** `export const metadata = { robots: { index: false, follow: false } }`
   on the dashboard layout. The dashboard becomes crawlable for the first time in this task; the
   guard ships with it, not after it.

Acceptance: all eight features reachable by URL; reload keeps you on the feature; Back returns to
the **previous feature**, not the login page (N-02); ⌘-click and middle-click open a feature in a
new tab (N-03); `aria-current="page"` is on exactly one nav item; `/dashboard/nope` renders the
404, not "Feature not found."; `curl -s localhost:9002/dashboard/ask | grep -i robots` shows
`noindex`; the `/dashboard` JS payload drops measurably versus `main` (record both numbers from
`npm run build` output).
Verify: the four npm commands; preview every route in both themes; browser Back/Forward; build
output size comparison.
Commit: `refactor(frontend)!: give every dashboard feature its own route`
(body: `BREAKING CHANGE: feature selection moves from React state to the URL; bookmarks to /dashboard now land on the overview.`)

---

**FE-NAV-6 — `loading.tsx`, `not-found.tsx`, `global-error.tsx`, per-feature `error.tsx`**
owner: junior · size: M · depends_on: FE-NAV-5
files: `src/app/dashboard/*/loading.tsx` (new), `src/app/not-found.tsx` (new),
`src/app/global-error.tsx` (new), `src/app/dashboard/{summary,h2h,ask,what-if}/error.tsx` (new),
`src/components/dashboard/panel-skeleton.tsx` (new)

Steps

1. One `<PanelSkeleton>` built from `ui/skeleton.tsx`; each `loading.tsx` is a three-line file
   rendering it.
2. `not-found.tsx`: heading, a sentence saying what happened, and links to the overview and to
   Query Answering (C-03).
3. `global-error.tsx`: must render its own `<html>`/`<body>`; include the theme class, a link home
   and `reset()`.
4. Per-feature `error.tsx` (client) so one failing feature does not take the shell down; include
   `error.digest`, a next step, and both "Try Again" and "Back to Overview".

Acceptance: navigating between features paints a skeleton rather than a blank frame; a thrown
error inside one feature leaves the sidebar, header and other seven features usable; `/x` renders
the 404 with working links in both themes; both new boundaries have a theme toggle.
Verify: the four npm commands; preview; force a throw with a temporary `?boom=1` guard, removed
before commit.
Commit: `feat(frontend): add loading, not-found and per-feature error boundaries`

---

**FE-NAV-7 — Route announcer: focus and announce on pathname change**
owner: lead · size: S · depends_on: FE-NAV-5
files: `src/components/dashboard/route-announcer.tsx` (new), `src/app/dashboard/layout.tsx`

Steps

1. Client component watching `usePathname()`; keep a ref of the previous path.
2. **Skip the first render.** On a change only: focus `#page-title` (`tabIndex={-1}`), reset
   `window.scrollTo(0, 0)`, and write the page name from `nav.ts` into a persistent
   `aria-live="polite" aria-atomic="true"` region that is mounted at all times (a live region
   added together with its content is not announced).
3. Mount inside `<main>` in the layout.

Acceptance: on desktop, clicking a nav item moves focus to the new page heading, so the next Tab
goes into the panel and not back through the nav (N-10); on mobile, the Sheet closes and focus
lands on the heading, not the hamburger; the page name is announced once per navigation; **no
focus is stolen on first load or on a hard reload**; scroll resets to top.
Verify: the four npm commands; preview; VoiceOver on desktop and iOS Safari at 375 px; reload
with JS disabled to confirm nothing breaks.
Commit: `fix(frontend): move focus and announce the page on route change`

---

**FE-NAV-8 — Per-route metadata, breadcrumb, heading hierarchy**
owner: junior · size: M · depends_on: FE-NAV-5, FE-UX-2
files: the eight `page.tsx` files, `src/components/dashboard/breadcrumbs.tsx` (new),
`src/components/dashboard/site-header.tsx`

Steps

1. Each page exports `metadata` with a `title` and `description` from `nav.ts`, so
   `document.title` becomes e.g. "Query Answering · WicketWise" (N-11).
2. Each page renders `<h1 id="page-title">`; panels lose their `<h2>` self-title (the page owns
   the name now) — adjust `AiFeaturePanel`/`ChatPanel` to make the heading optional.
3. Server `Breadcrumbs` component: `<nav aria-label="Breadcrumb"><ol>` → "Dashboard / Query
   Answering", current item marked `aria-current="page"`.
4. The header's "WicketWise" becomes a `<Link href="/dashboard">`, not an `<h1>`.

Acceptance: every route has a distinct `document.title`; exactly one `<h1>` per page; the heading
order is h1 → h2 with no skips (VoiceOver rotor); the breadcrumb's last item is not a link.
Verify: the four npm commands; preview all eight routes; rotor heading list.
Commit: `feat(frontend): give every dashboard route its own title and heading`

---

**FE-NAV-9 — Search-param prefill and "Copy Link"**
owner: lead · size: M · depends_on: FE-NAV-5
files: `src/app/dashboard/{summary,h2h,ask,what-if}/page.tsx`,
`src/components/{GenerateSummary,HeadToHeadAnalyzer,QueryAnswering,WhatIfScenarios}.tsx`,
`src/components/AiFeaturePanel.tsx`

Steps

1. Each feature page `await searchParams`, validates and clamps (`QUERY_MAX_LENGTH` from
   `src/lib/input-limits.ts`), and passes `initialQuery` / `initialA` / `initialB` as props —
   **server-side, as props**, so no island calls `useSearchParams()` and nothing bails out to CSR.
2. On submit, `router.replace` the URL with the submitted values (never on keystroke).
3. A shared link **pre-fills and waits**: show the question with a primed "Run This Analysis"
   button and one line — "Answers are stored on the device that asked." Do not auto-run: one
   pasted link must not spend the 10-req/min budget in `src/app/actions/shared.ts` or trigger a
   cold start nobody asked for.
4. Add "Copy Link" beside "Save Summary", with a polite confirmation toast.

Acceptance: `/dashboard/h2h?a=Kohli&b=Rohit` opens with both fields filled and nothing running;
submitting rewrites the URL without adding a history entry per keystroke; an over-long `q` is
clamped and the panel says so; `/dashboard/ask?q=%00` does not crash; "Copy Link" yields a URL
that reproduces the pre-filled state in a fresh tab.
Verify: the four npm commands; preview the three URL shapes above; build output confirms the
pages are dynamic by design.
Commit: `feat(frontend): prefill feature inputs from the URL and add Copy Link`

### Phase 3 — additive

---

**FE-NAV-10 — History records v2**
owner: lead · size: M · depends_on: FE-NAV-5
files: `src/contexts/dashboard-context.tsx`, `src/components/PastInsights.tsx`,
`src/components/PastQueries.tsx`

Steps

1. Records gain `id` (`crypto.randomUUID()`), `createdAt` (ISO), `feature` (slug) and `inputs`
   (S-02, S-03). Bump keys to `wicketwise:insights:v2` / `wicketwise:queries:v2` with a one-time
   guarded `v1 → v2` migration that **must not throw on hand-edited data** — guard exactly like
   the existing `readStoredArray`.
2. Add `removeInsight` / `removeQuery` and a 50-item cap, dropping the oldest (S-04); add
   `content-visibility: auto` to the list items.
3. Render the date with `Intl.DateTimeFormat` (WIG · Locale & i18n) and the source feature as a
   link back to `/dashboard/<slug>?q=…`, so an entry can be re-run (N-01's real payoff).
4. Show the What-If disclaimer on any entry whose `feature` is `what-if` (S-03).

Acceptance: existing `v1` data survives the upgrade; corrupt or hand-edited storage yields an
empty list and no crash; the 51st save drops the oldest; each entry shows a localised date, its
source feature and a working link that pre-fills the inputs; a What-If entry carries its caveat.
Verify: the four npm commands; preview after seeding `v1` data by hand, then after seeding
garbage; delete an entry and reload.
Commit: `feat(frontend): add ids, timestamps and provenance to saved history`

---

**FE-NAV-11 — Logout confirmation with undo**
owner: junior · size: S · depends_on: FE-NAV-10
files: `src/components/dashboard/profile-menu.tsx`, `src/contexts/dashboard-context.tsx`

Steps

1. Logout opens a confirmation dialog naming exactly what is lost ("12 saved insights and 30 past
   queries on this device"), with the **safe option as the default focus** ("Keep History").
2. On confirm, snapshot the arrays in memory and show a 10 s "History cleared — Undo" toast.
3. Only persist the empty arrays after the undo window closes.

Acceptance: logging out never wipes history without a confirmation (S-01); Esc cancels; Undo
within 10 s restores every entry; the destructive button is not the default focus; counts in the
copy are accurate.
Verify: the four npm commands; preview with seeded history; keyboard-only run.
Commit: `fix(frontend): confirm and allow undo before clearing history at logout`

---

**FE-NAV-12 — Login route: `?mode=signup`, inline errors, field types**
owner: junior · size: M · depends_on: FE-UX-4
files: `src/app/page.tsx`

Steps

1. Mode comes from `?mode=signup`; the switch is a `<Link>`, not a `useState` toggle (L-01).
2. Password mismatch renders **inline beside the field** with `aria-describedby` +
   `aria-invalid`, and focus moves to the first invalid field on submit (L-02). Drop the toast
   for validation; keep toasts for outcomes.
3. "Email/Username" becomes `type="text" inputMode="email" spellCheck={false}` with a meaningful
   `name` (L-04).
4. Keep the `sr-only` labels, the `autoComplete` values and the `<main>` wrapper.

Acceptance: `/?mode=signup` opens the sign-up form directly and survives reload; a mismatch shows
an inline error, moves focus to the field, and is announced; a username no longer fails browser
validation; password managers still fill correctly.
Verify: the four npm commands; preview both modes; keyboard-only submit with a mismatch.
Commit: `fix(frontend): deep-link the sign-up mode and move login errors inline`

---

**FE-NAV-13 — Mobile bottom tab bar**
owner: junior · size: M · depends_on: FE-NAV-5
files: `src/components/dashboard/mobile-tab-bar.tsx` (new), `src/app/dashboard/layout.tsx`

Steps

1. Below 768 px, render a fixed bottom bar: the four features plus "More" (which opens the
   existing Sheet for history and support).
2. `<Link>` per item with `shortLabel` from `nav.ts`, `aria-current="page"` on the active one,
   ≥44 px targets, `padding-bottom: env(safe-area-inset-bottom)` (WIG · Safe Areas & Layout).
3. Add matching bottom padding to `<main>` so the bar never covers the last control or a focused
   element (WIG · Focus States).
4. Render it server-side by CSS breakpoint (`md:hidden`), **not** from `useIsMobile()` — that
   hook returns `false` on the server and on the first client render, so a phone currently gets
   the desktop branch and re-mounts the whole nav subtree (T-09).

Acceptance: at 375 px all four features are one tap away; the active tab is marked; nothing is
hidden behind the home indicator on an iPhone-shaped viewport; a focused control at the foot of a
long panel is never covered; no hydration warning and no nav flash on first paint.
Verify: the four npm commands; preview at 375 px and 768 px; iOS Safari if available.
Commit: `feat(frontend): add a mobile bottom tab bar for the four features`

---

**FE-NAV-14 — Empty states, example prompts, error next-steps**
owner: junior · size: M · depends_on: FE-NAV-5, FE-NAV-9
files: `src/components/ChatPanel.tsx`, `src/components/PastInsights.tsx`,
`src/components/PastQueries.tsx`, `src/app/dashboard/page.tsx`, `src/components/ui/toast.tsx`

Steps

1. Empty transcript: three clickable example questions, each a real
   `<Link href="/dashboard/ask?q=…">` (C-04). Source them from `nav.ts` so each feature can carry
   its own examples.
2. History empty states gain a next step — a link to the feature that fills them (C-03).
3. Overview recent-activity block: the three newest entries, or the examples if there are none.
4. Raise the toast viewport offset so it cannot cover a focused control at the foot of a long
   panel (T-07).

Acceptance: no screen states a problem without a next step; every example prompt navigates and
pre-fills; with "Save Summary" focused at the bottom of a long result, a toast does not cover it.
Verify: the four npm commands; preview each empty state in both themes; keyboard check with a
toast open.
Commit: `feat(frontend): give every empty state a next step`

---

**FE-NAV-15 — ⌘K command palette (additive, last)**
owner: lead · size: M · depends_on: FE-NAV-1, FE-NAV-5
files: `src/components/dashboard/command-palette.tsx` (new),
`src/components/dashboard/palette-trigger.tsx` (new), `src/components/dashboard/site-header.tsx`

Steps

1. Decide `cmdk` (~5 kB gz, correct a11y out of the box) versus a hand-rolled listbox on the
   existing Radix `Dialog` (~150 LOC, no dependency). **Record the choice in the commit body.**
   Default: hand-rolled, since one feature does not earn a dependency.
2. Items: the eight nav destinations, then recent questions from history, then example prompts —
   all from `nav.ts` and `DashboardProvider`, so the three nav surfaces cannot drift.
3. `role="combobox"` + `aria-expanded` + `aria-controls` + `aria-activedescendant` over a
   `listbox`; Esc closes; focus restores to the trigger; the result count goes into a live region.
4. `⌘K` is target-guarded and `preventDefault()`s **only when it opens**, so Firefox's search bar
   still works otherwise.
5. Trigger button shows a visible `<kbd>⌘ K</kbd>` (non-breaking space) and carries
   `aria-keyshortcuts="Meta+K Control+K"`; lazy-import the palette on first open so it costs
   nothing until used.

Acceptance: the palette opens, filters, navigates by ↑/↓ and Enter, and closes on Esc with focus
restored; a screen reader announces the active option and the result count; typing `⌘K` inside a
textarea does not open it; the `/dashboard` initial bundle does not grow (compare `npm run build`
output before and after).
Verify: the four npm commands; preview; VoiceOver; Firefox ⌘K; build size comparison.
Commit: `feat(frontend): add a ⌘K command palette over the nav registry`

---

**FE-NAV-16 — Verification sweep**
owner: lead · size: M · depends_on: all of the above
files: none owned — findings only (report back; do not write a report file)

Steps

1. Re-run the exact `docs/planning/assets/ux-audit/ux-audit.json` method on the same seven fields, both themes; record
   every number.
2. Walk the §6 keyboard matrix on desktop and at 375 px, sidebar expanded and collapsed; record
   the tab-stop order.
3. axe (or Lighthouse accessibility) on `/`, `/dashboard`, `/dashboard/ask`,
   `/dashboard/history/insights`, both themes.
4. Record `npm run build` route sizes against `main`.
5. Check a cold request end-to-end: staged copy, survival across a route change, timeout error
   with the question retained.

Acceptance: **input borders ≥3:1 in both themes on all seven fields**; zero new axe violations in
either theme; no tab stop on an invisible control in any sidebar state; Back/Forward correct
across ten navigations; the `/dashboard` first-load JS is smaller than on `main`.
Verify: the four npm commands; the measurements above.
Commit: `test(frontend): record the post-migration contrast and keyboard audit`
(only if it adds a check script; otherwise no commit)

### Parallelism and file ownership

Disjoint sets, safe to run at the same time:

| Wave | Parallel tasks | Shared files |
| --- | --- | --- |
| 1 | FE-UX-1 · FE-UX-2 · FE-UX-4 · FE-UX-5 · FE-NAV-1 · FE-NAV-3 | none |
| 2 | FE-UX-3 (after FE-UX-1) · FE-UX-6 (after FE-NAV-1 + FE-UX-5) · FE-NAV-2 (after FE-UX-4) | none |
| 3 | FE-NAV-4 · FE-NAV-12 | none |
| 4 | **FE-NAV-5 alone** — the cut-over touches the files every later task reads | — |
| 5 | FE-NAV-6 · FE-NAV-7 · FE-NAV-9 · FE-NAV-10 · FE-NAV-13 | FE-NAV-8 and FE-NAV-9 both touch the eight `page.tsx` files → **serialise 8 after 9** |
| 6 | FE-NAV-11 · FE-NAV-14 · FE-NAV-15 | FE-NAV-14 and FE-NAV-15 both touch `site-header.tsx` → **serialise 15 after 14** |
| 7 | FE-NAV-16 | reads everything |

---

## 10. Decision records to add

Proposed ADR summaries, in the skill's standard format (Context → Decision → Consequences),
status **Proposed**, 1–2 pages each when written out.

**All four are now placed** (2026-12-20) — this section is the summary, [`docs/adr/`](../adr/README.md)
holds the records:

| Summary here | Where it lives now |
|---|---|
| **ADR-A** — route segments carry feature identity | [ADR-0014](../adr/0014-route-based-frontend-navigation.md) |
| **ADR-B** — `--input` split from `--border` (WCAG 1.4.11) | [ADR-0015](../adr/0015-split-input-token-from-border-token.md) — numbered separately because it is independent of routing and lands in Phase 0, ahead of it |
| **ADR-C** — shared links pre-fill, never auto-run | **Inside ADR-0014** (Decision + Risks), not a separate record: it is a property of putting the question in the URL and has no life apart from that decision |
| **ADR-D** — in-flight requests live in the dashboard layout | **Inside ADR-0014** (Decision + Positive consequences), same reason: the layout-hosted store is what makes segment navigation safe |

**ADR-A — Route segments, not search params, carry feature identity** → [ADR-0014](../adr/0014-route-based-frontend-navigation.md)
*Context:* `/dashboard` selects eight features with `useState`, so nothing is deep-linkable, Back
exits the dashboard, and the whole feature surface ships before first paint (N-01…N-03, N-10,
N-11). Two designs were specified in full: route segments and a single workspace page driven by
`?tool=`.
*Decision:* Adopt `/dashboard/<slug>` segments. Slugs are declared once in `src/lib/nav.ts`;
submitted inputs ride in search params; the dashboard layout becomes a Server Component hosting
the header, nav and the request store.
*Consequences:* **+** Deep links, Back/Forward, `aria-current`, prefetch, per-segment
`loading.tsx`/`error.tsx`, per-page `<h1>` and `document.title`, and code splitting, all from one
mechanism with no new dependency. Tasks decompose into independent, junior-sized units. **−**
More files (8 segments × up to 3 convention files); the dashboard becomes crawlable, so
`robots: noindex` must ship in the cut-over commit; a bad URL is now a 404 rather than a silent
no-op. *Alternatives:* workspace + `?tool=` (rejected: a param-reading page is always dynamic,
`generateMetadata` costs a round trip per switch, and the palette is the highest a11y risk in
either plan sitting on the critical path); `?feature=` as a minimal patch (rejected: pays for the
URL without getting the conventions).

**ADR-B — `--input` is split from `--border` to satisfy WCAG 1.4.11** → [ADR-0015](../adr/0015-split-input-token-from-border-token.md)
*Context:* `--border` and `--input` hold identical values in both palettes, so every text box,
select trigger and outline button draws a 1.24:1 (light) / 1.15:1 (dark) boundary against a
required 3.0:1.
*Decision:* Keep `--border` as the decorative divider token (exempt from 1.4.11) and give
`--input` its own value — light `220 9% 52%` (3.91:1), dark `220 13% 46%` (4.00:1) — chosen to
clear 3.0:1 on **every** surface a control can sit on, with stated floors of `220 9% 56%` and
`220 13% 42%`. `color-scheme` is declared in CSS, following the theme class, rather than via
Next's static `viewport.colorScheme`.
*Consequences:* **+** All four `border-input` consumers become perceivable in both themes; dark
card outlines lift from 1.15:1 to 1.65:1; blast radius is four files because
`* { @apply border-border }` still uses `--border`. **−** Forms look heavier than stock shadcn —
a deliberate correctness trade, not taste. *Alternatives:* raising both tokens (rejected: every
divider in the app darkens); a per-component border override (rejected: the token exists for
exactly this).

**ADR-C — Shared links pre-fill the question; they never auto-run the analysis** → recorded inside [ADR-0014](../adr/0014-route-based-frontend-navigation.md)
*Context:* Answers come from a metered, rate-limited LLM call behind a free-tier backend that
sleeps after 15 minutes and takes ~60 s to wake. Putting state in the URL makes a result
shareable for the first time.
*Decision:* Search params carry the **question**, never the answer. Opening a shared link
pre-fills the inputs and shows a primed "Run This Analysis" button plus a line saying answers are
stored on the device that asked.
*Consequences:* **+** One pasted link cannot burn the 10-req/min budget or trigger an unrequested
cold start; the URL stays short and readable. **−** A recipient must click once, and may read the
link as broken unless the copy is explicit. *Alternatives:* auto-run on load (rejected: trivially
abusable); server-side result storage (rejected: no backend persistence, and it is the roadmap's
decision, not this plan's).

**ADR-D — In-flight requests and transcripts live in the dashboard layout, not in pages** → recorded inside [ADR-0014](../adr/0014-route-based-frontend-navigation.md)
*Context:* Panels hold their transcript and request state locally, so switching features unmounts
them and silently discards a running 90 s Server Action (N-04). Routing would turn the same bug
into "navigating loses your answer".
*Decision:* A `RequestStoreProvider`, keyed by slug, mounted in `dashboard/layout.tsx` — which
does not remount across sibling segments. It ships in Phase 1, **before** the cut-over.
*Consequences:* **+** An answer survives a trip to another feature and back; transcripts persist;
one place owns pending/error state. **−** One more context, and per-slug state must be bounded to
avoid unbounded growth across a long session. *Alternatives:* React Query or SWR (rejected: a
dependency for one concern Server Actions already cover); accepting the loss (rejected: it is the
most expensive thing a user can lose here).

---

## 11. Open questions for the project owner

1. **Is the simulated login going to become real?** N-12 — `/dashboard` has no guard of any kind,
   and routes make every feature directly reachable by URL. This plan ships `robots: noindex` and
   leaves the guard open. If real auth is in scope this quarter, `middleware.ts` plus a session
   cookie should be planned now, because it changes where the history store lives.
2. **Is history device-local forever?** Every record is in `localStorage`. The moment a second
   device or a shared link is expected to show the same saved insight, history needs a backend.
   FE-NAV-10's `v2` record shape (`id`, `createdAt`, `feature`, `inputs`) is designed to be
   server-syncable, but the decision is yours.
3. **Do the new RAG question types arrive as new tools or as richer parameters on `ask`?** This
   is the one answer that could change §5's URL scheme. New *tools* → one route folder each. New
   *filters* over a 2008–2026 dataset (season, venue, format, team) → they belong in search params
   on `/dashboard/ask`, and at four-plus params `nuqs` starts earning its place.
4. **Does the profile name/email persist, or does the copy change?** S-05 — the dialog promises
   "on this device" but stores nothing, and "Hi User!" never reads it. FE-NAV-2 must pick one;
   persisting is ~10 extra minutes.
5. **Is the ⌘K palette wanted at all (FE-NAV-15), and if so, is a ~5 kB `cmdk` dependency
   acceptable?** It is the last and most optional task. With four features in one sidebar group,
   it is a power-user affordance, not a fix.
6. **Does the ≥1280 px history rail matter?** Dropped from the Workspace option for scope. It is
   the one genuinely better idea we are not grafting: revisiting a saved result currently replaces
   the tool you are in. Worth revisiting after FE-NAV-10.
7. **Which browsers and assistive tech are in the support matrix?** The acceptance criteria above
   name Chrome, Firefox, VoiceOver and a 375 px viewport. If Windows/NVDA or iOS Safari must pass
   too, say so now — it changes how FE-NAV-3, FE-NAV-7 and FE-NAV-15 are verified, not what they
   build.
8. **Should Phase 0 ship as its own PR?** Recommended: the contrast fix is six small, low-risk
   commits that fix a live WCAG failure, and holding it behind a navigation migration helps
   nobody.
