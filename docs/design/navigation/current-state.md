# WicketWise — current navigation & interaction model

Status: **observation only.** This document records what the frontend does today, with
`file:line` evidence, so a later plan can change it. No code was modified to produce it.

Scope: `src/app/**`, `src/components/**`, `src/contexts/**`, `src/hooks/**` on branch
`refactor/coding-practices`. Next.js 15.5.29, React 18.3.1, Tailwind 3.4, shadcn/ui,
next-themes 0.2 (`attribute="class"`).

Guideline sources cited below:

- **WIG** — Web Interface Guidelines, bundled at
  `/Users/ishaan_gupta@optum.com/.claude/skills/web-design-guidelines/references/command.md`
  (sections quoted by name, e.g. _WIG · Navigation & State_).
- **NAR** — `nextjs-app-router-patterns` skill
  (`/Users/ishaan_gupta@optum.com/.claude/skills/nextjs-app-router-patterns/SKILL.md`,
  `references/details.md`).
- **WCAG** — success criteria, where the measured audit cites them.

---

## 1. Route tree

```
src/app/
├── layout.tsx            RootLayout — server component; <html lang="en" suppressHydrationWarning>
│                         static metadata { title: "WicketWise", description: … }  (layout.tsx:4-7)
├── providers.tsx         "use client" — ThemeProvider(attribute="class", defaultTheme="system",
│                         enableSystem, disableTransitionOnChange) + <Toaster/>   (providers.tsx:13-18)
├── globals.css           the whole design-token surface (:root / .dark)          (globals.css:6-71)
├── error.tsx             "use client" route error boundary for the whole app      (error.tsx:12-45)
├── page.tsx              "/"  — "use client" simulated login/sign-up card
├── dashboard/
│   ├── layout.tsx        server component; exports `maxDuration = 120` only       (layout.tsx:19-23)
│   └── page.tsx          "/dashboard" — "use client"; the entire app shell + 8 panels
└── actions/              "use server" — summary.ts, h2h.ts, query.ts, what-if.ts, shared.ts
```

**Two routes exist: `/` and `/dashboard`.** Nothing else.

Absent App Router conventions (NAR · File Conventions): no `loading.tsx`, no `not-found.tsx`,
no `template.tsx`, no `global-error.tsx`, no `route.ts`, no `middleware.ts`, no parallel or
intercepting routes, no per-feature segments, no `generateMetadata`.

### Server/client split

`src/app/dashboard/page.tsx:1` is `"use client"`, and it statically imports all eight panels
(`:20-27`). Every panel is itself `"use client"` — including `AboutUs.tsx:1` and
`ContactUs.tsx:1`, which render static prose and use no hook, state or browser API. The result:
**the whole feature surface is one client bundle downloaded before `/dashboard` paints
anything**, with no `next/dynamic`, no Suspense boundary and no streaming
(NAR · Do's: "Start with Server Components… Use Suspense boundaries"; NAR · Don'ts: "Don't
ignore loading states").

`src/app/dashboard/layout.tsx` exists purely to host `maxDuration = 120` (a route-segment config
export is illegal in the `"use client"` page) — it renders `<>{children}</>` and contributes no
shell, no nav, no metadata.

---

## 2. Where feature-selection state lives

| State | Owner | Line |
| --- | --- | --- |
| Which feature is on screen | `useState<string \| null>` in `DashboardShell` | `src/app/dashboard/page.tsx:116` |
| Saved insights / queries | `DashboardProvider` (React context + localStorage) | `src/contexts/dashboard-context.tsx:82-136` |
| Sidebar open (desktop) / openMobile | `SidebarProvider` (context + cookie) | `src/components/ui/sidebar.tsx:76-95` |
| Theme | `next-themes` (`<html class>` + localStorage) | `src/app/providers.tsx:13` |
| Profile name/email | local `useState` in `ProfileDropdown` | `src/app/dashboard/page.tsx:230` |
| Chat transcripts | local `useState` inside each chat panel | `src/components/QueryAnswering.tsx:13`, `WhatIfScenarios.tsx:16` |
| Per-request pending/error/data | `useAiFeature` | `src/hooks/use-ai-feature.ts:42-44` |

Selection is a **string keyed against a module-level map**:

- `NAV_GROUPS` declares three groups × items, each `{ name, component, icon }` —
  `src/app/dashboard/page.tsx:63-87`.
- `PANEL_BY_NAME` flattens that to `Map<string, ComponentType>` at module load —
  `:91-95`.
- `FeaturePanel` resolves `PANEL_BY_NAME.get(name)` and falls back to a bare
  `<p>Feature not found.</p>` — `:214-226`.
- `selectFeature(name)` sets the state and closes the mobile sheet — `:125-128`.

So the feature identity is a **display string** (`"Head-to-Head Analyzer"`), used
simultaneously as map key, button label, `aria-current` target and history grouping. There is
no slug, no enum, no route.

---

## 3. Sidebar

Consumer: `src/app/dashboard/page.tsx:138-168`. Primitive: `src/components/ui/sidebar.tsx`
(stock shadcn, unmodified except the Radix title/description patch at `:214-220`).

- `<SidebarProvider>` is mounted at `page.tsx:107` **with no props** — notably no `defaultOpen`.
- `<Sidebar>` uses the defaults `side="left" variant="sidebar" collapsible="offcanvas"`.
- Content is a real landmark: `<nav aria-label="Features and history">` wrapping three
  `SidebarGroup`s (`page.tsx:143-166`).
- Items render as `SidebarMenuButton` (a `<button>`) with `isActive` →
  `data-active` styling and `aria-current={isActive ? "page" : undefined}` (`page.tsx:152-156`).
- No `tooltip` prop is passed to any `SidebarMenuButton`, and `SidebarHeader`, `SidebarFooter`,
  `SidebarRail` (`sidebar.tsx:300-327`) and `SidebarInset` (`:329-345`) are all exported but
  unused — the content column is hand-rolled at `page.tsx:170`.

Group order is **History → Features → Support** (`page.tsx:63-87`): the two views that are
empty for a new user sit above the four that fill them.

### Desktop collapse mechanics

Expanded: a spacer div reserves `--sidebar-width` (16rem) in flow (`sidebar.tsx:237-246`) while
the visual panel is `fixed inset-y-0 z-10` (`:247-259`). Collapsed (`offcanvas`): the spacer
goes to `w-0` and the panel is translated off-screen with
`group-data-[collapsible=offcanvas]:left-[calc(var(--sidebar-width)*-1)]` (`:251`).

It is moved, **not hidden** — no `hidden`, `inert`, `aria-hidden`, `visibility` or
`display:none` is applied in the collapsed state. See problem N-05.

### Mobile

`useIsMobile()` (`src/hooks/use-mobile.tsx:5-19`, breakpoint 768px) swaps the whole sidebar for
a Radix Dialog-based `Sheet` (`sidebar.tsx:200-225`):

- `open={openMobile} onOpenChange={setOpenMobile}`, width `18rem`, `side="left"`.
- `sr-only` `SheetTitle` "Navigation" + `SheetDescription` (`:217-220`) so the drawer is
  announced.
- `[&>button]:hidden` (`:206`) suppresses Radix's own close ✕ — dismissal is Esc, overlay tap,
  or picking an item.
- `selectFeature` calls `setOpenMobile(false)` so the chosen panel is not left behind a modal
  overlay with `<main>` inert (`page.tsx:125-128`).

`useIsMobile` starts `undefined` and returns `!!isMobile` → **false** on the server and on the
first client render (`use-mobile.tsx:6,18`), so a phone is served the desktop branch
(`hidden md:block`) and re-mounts the whole nav subtree as a Sheet after the mount effect.

---

## 4. Header

`src/app/dashboard/page.tsx:175-186` — `sticky top-0 z-10 … border-b bg-background p-4`,
left-to-right:

1. `<SidebarTrigger />` (`:180`) — visible at every breakpoint on purpose.
2. `<h1 className="flex-1 text-center text-2xl font-semibold">WicketWise</h1>` (`:183`) —
   the product name, static on every screen; panels self-title with `<h2>`.
3. `<ThemeToggle />` (`:184`).
4. `<ProfileDropdown onLogout={handleLogout} />` (`:185`) — Radix dropdown with
   "View/Edit Profile" → Radix `Dialog`, and "Logout".

There is no breadcrumb, no section label, no tab bar, no "you are here" beyond the sidebar's
`data-active` styling, and `document.title` never changes (static `metadata`, `layout.tsx:4-7`).

Avatar: `<AvatarImage src="https://picsum.photos/id/11/50/50" alt="" />` (`page.tsx:253`) — a
third-party request on every dashboard load, no `width`/`height`, no `preconnect`.

---

## 5. Theme toggle

`ThemeToggle` is defined and mounted only inside the dashboard header
(`src/app/dashboard/page.tsx:310-329`). It reads `resolvedTheme` and flips
`setTheme(resolvedTheme === "dark" ? "light" : "dark")` (`:322`), swapping two Lucide glyphs with
`dark:hidden` / `hidden dark:block` so no `mounted` guard or flicker is needed. Accessible name
is a static `<span className="sr-only">Toggle dark mode</span>` (`:326`).

Consequences: `/` and the `error.tsx` boundary have **no** theme control; once clicked, the
`defaultTheme="system"` setting (`providers.tsx:13`) can never be re-selected from the UI; and
the control never states which mode is currently active.

---

## 6. Keyboard support

Present:

- `Cmd/Ctrl + B` toggles the sidebar — a `window` `keydown` listener in `SidebarProvider`
  (`sidebar.tsx:105-118`), with unconditional `preventDefault()`.
- Radix supplies Esc-to-close, focus trap and focus restore for the mobile Sheet, the profile
  Dialog (`page.tsx:270-305`), the dropdown (`:249-266`) and the H2H `Select`
  (`HeadToHeadAnalyzer.tsx:77-95`).
- The chat transcript is `tabIndex={0}` with `role="log"`, an `aria-label` and its own
  focus ring so a keyboard user can scroll it (`ChatPanel.tsx:128-135`).
- `ChatPanel` wraps its input in a `<form onSubmit>` (`:151`), so Enter submits.
- Everything interactive is a real `<button>`/`<a>`; no `<div onClick>` anywhere.
- Focus rings: `focus-visible:ring-2` on `Button` (`button.tsx:8`), `Input` (`input.tsx:11`),
  `Textarea` (`textarea.tsx:10`), `SidebarMenuButton` (`sidebar.tsx:527`). Measured visible in
  both themes (audit).

Absent:

- No skip link anywhere (`grep -i skip src/` finds only a comment at `app/page.tsx:50`), and
  `<main>` (`page.tsx:188`) has no `id` to target.
- No roving tabindex / arrow-key traversal in the nav menu — 8 sequential tab stops.
- The `Cmd/Ctrl+B` shortcut is undiscoverable: `SidebarTrigger` carries no tooltip, no `kbd`
  hint, no `aria-keyshortcuts`.
- The profile Dialog's two fields are not in a `<form>` (`page.tsx:278-297`), so Enter does not
  save.

---

## 7. Focus management on feature switch

**None.** `selectFeature` (`page.tsx:125-128`) only mutates state; nothing moves focus, nothing
announces the swap, nothing resets scroll.

- Desktop: focus stays on the sidebar button. The user must tab back across the remaining nav
  items and the header to reach the new panel.
- Mobile: the Sheet closes, and Radix restores focus to whatever opened it — the header's
  `SidebarTrigger`. The new panel is never announced and focus is two landmarks away from it.
- `<main>` is not focusable, carries no `aria-live`, and the panel `<h2>` is not focused or
  scrolled into view.

---

## 8. Back / forward, deep-linkability

| Interaction | History effect |
| --- | --- |
| Login submit (`app/page.tsx:38`) | `router.push("/dashboard")` — one entry |
| Login ⇄ Sign-up mode toggle (`app/page.tsx:131,138`) | none (local `useState`) |
| Pick any of the 8 features | **none** |
| Open/close sidebar, open profile dialog, open dropdown | none |
| Logout (`page.tsx:133`) | `router.push("/")` — Back returns to `/dashboard` |

So **Back from a feature panel leaves `/dashboard` for the login page**, and Forward returns to a
dashboard whose `selectedFeature` has reset to `null`. On Android, the hardware Back button
behaves the same way once the Sheet is closed.

Nothing is deep-linkable: no `/dashboard/summary`, no `?feature=`, no `useSearchParams` anywhere
in `src/` (grep: only `useRouter`, in the two pages). `next/link` is imported **zero** times —
every navigation in the app is an imperative `router.push`, so no Cmd/Ctrl-click, no
middle-click, no new tab, no prefetch of the `/dashboard` bundle.

`/dashboard` has no auth guard of any kind (no `middleware.ts`, no session, no cookie check), so
the URL is directly reachable and a reload keeps the user "logged in" because there is nothing to
check.

---

## 9. History: how Past Insights / Past Queries are stored and navigated

Store: `src/contexts/dashboard-context.tsx`.

- Two localStorage keys, versioned: `wicketwise:insights:v1`, `wicketwise:queries:v1`
  (`:30-31`).
- State starts empty on both server and client; a mount effect reads and validates storage and
  flips `hydrated` (`:89-93`). Reads are fully guarded (`readStoredArray`, `:58-72`) and
  per-item type-checked (`isInsight`/`isQuery`, `:33-51`); writes are best-effort (`:74-80`).
- Mutations are **append-only**: `addInsight`, `addQuery` (`:111-117`).
- `clearHistory` (`:125-128`) empties both arrays; the write effects then persist `"[]"`.

Who writes:

- `GenerateSummary.tsx:46` → `addInsight({ type: "summary", query: resultFor, result })`,
  behind an explicit "Save Summary" button.
- `HeadToHeadAnalyzer.tsx:58` → `addInsight({ type: "comparison", … })`, same.
- `QueryAnswering.tsx:29` → `addQuery(…)` **automatically** on every successful answer.
- `WhatIfScenarios.tsx:30` → `addQuery(…)` automatically too, into the same list.

Who reads: `PastInsights.tsx:7` and `PastQueries.tsx:7` — each renders a flat `<ul>` in insertion
order (`PastInsights.tsx:28-35`, `PastQueries.tsx:25-32`), keyed by array index, with
`query` bolded above `result`.

Records carry **no timestamp, no id, no feature provenance**, and the stored `type` is never
displayed. There is no delete, no per-item clear, no sort, no search, no filter, no pagination,
no link from an entry back to the feature that produced it, and no re-run.

---

## 10. Loading / error / empty states

**Loading**

- Route level: nothing. No `loading.tsx`, no Suspense → `/` → `/dashboard` shows the old page
  until the client bundle is parsed.
- Request level: `useAiFeature.isPending` (`use-ai-feature.ts:42`) drives
  `aria-busy` on the inputs (`AiFeaturePanel.tsx:76`), a disabled submit with changed label
  ("Generating..." `GenerateSummary.tsx:81`, "Comparing..." `HeadToHeadAnalyzer.tsx:133`,
  "Asking..." `ChatPanel.tsx:166`), a cold-start hint (`BACKEND_WAKE_HINT`,
  `AiFeaturePanel.tsx:11-12`, rendered at `:80` and `ChatPanel.tsx:176`), and an optimistic
  user bubble + "Thinking..." bubble in chat (`ChatPanel.tsx:142-147`).
- History level: `hydrated === false` renders "Loading saved insights..." /
  "Loading past queries..." (`PastInsights.tsx:23-24`, `PastQueries.tsx:20-21`).
- No skeletons anywhere (`skeleton.tsx` is unused outside `SidebarMenuSkeleton`).

**Error**

- `src/app/error.tsx` is the only boundary (covers both routes). It prints `error.message` and
  `error.digest` and offers a single `Try again` button (`:41`) — no link home, no theme
  control, no escape if `reset()` re-throws. No `global-error.tsx`, so a root-layout throw
  white-screens.
- Per request: `useAiFeature` never throws; failures land in `error` plus a destructive toast
  (`use-ai-feature.ts:66-73`), and each panel also renders a persistent `role="alert"` box
  (`AiFeaturePanel.tsx:85-92`, `ChatPanel.tsx:181-188`) because the toast auto-dismisses in 5s
  while the request can take 90s.
- `FeaturePanel` unknown key → `<p>Feature not found.</p>` (`page.tsx:218`), unstyled and
  unreachable today.

**Empty**

- Dashboard with `selectedFeature === null`: "Hi User!" + subtitle + 4 quick-start buttons
  (`page.tsx:189-205`). `QUICK_START` lists only the four Features (`:97-102`) — no route into
  history or support.
- Chat transcript: a fixed `h-64` region rendering nothing (`ChatPanel.tsx:128-149`).
- History: plain sentences "No saved insights yet." / "No past queries yet."
  (`PastInsights.tsx:26`, `PastQueries.tsx:23`) with no next step.

---

## 11. Login → dashboard flow

`src/app/page.tsx` is a single client component holding `isLogin`, `email`, `password`,
`fullName`, `confirmPassword` (`:13-17`).

1. One `<form onSubmit={handleSubmit}>` renders 2 fields in login mode, 4 in sign-up (`:62-126`).
   Each `Input` has an `id` + `sr-only <Label htmlFor>` and a correct `autoComplete`
   (`:71,86,100,116`); the design is placeholder-only.
2. Submit (`:20-46`): sign-up with mismatched passwords → destructive **toast** and return
   (`:23-30`); sign-up success → success toast + `setIsLogin(true)` (same URL); login → success
   toast naming the email + `router.push("/dashboard")` (`:38`).
3. **No credential check, no session, no persistence, no server action.** Any non-empty
   `type="email"` value logs in.
4. Logout (`page.tsx:130-134`): `clearHistory()` then `router.push("/")`.

The page is wrapped in `<main>` (`:51`) so its content sits in a landmark, and `CardTitle asChild`
makes the title a real `<h1>` (`:54-56`). The mode switch is a `Button variant="link"` inside a
sentence (`:131,138`).

---

## 12. Problems

Severity: **H** = blocks or badly degrades a core path · **M** = clear defect · **L** = polish.

### Navigation model

| # | Sev | Problem | Evidence | Guideline |
| --- | --- | --- | --- | --- |
| N-01 | H | Feature selection is React state with no URL. No feature is bookmarkable, shareable, reloadable or openable in a new tab; reload always lands on the "Hi User!" screen. | `src/app/dashboard/page.tsx:116`, `:125-128`, `:204` | WIG · Navigation & State — "URL reflects state… Deep-link all stateful UI (if uses `useState`, consider URL sync)"; NAR · File Conventions (no route segments) |
| N-02 | H | Browser Back from a feature panel exits `/dashboard` to the login page, because selecting a feature pushes no history entry. Forward returns to a reset dashboard. | `src/app/dashboard/page.tsx:116` (no router), `app/page.tsx:38` | WIG · Navigation & State |
| N-03 | H | Zero `<Link>`/`<a>` navigation in the app — `next/link` is never imported; both transitions are `router.push`. No modifier-click, middle-click or prefetch; the `/dashboard` bundle is fetched only after submit. | grep: `useRouter` at `app/page.tsx:4`, `dashboard/page.tsx:4`; no `next/link` in `src/` | WIG · Navigation & State — "Links use `<a>`/`<Link>`"; WIG · Anti-patterns — "Inline `onClick` navigation without `<a>`" |
| N-04 | M | Switching features unmounts the panel, destroying its chat transcript and any in-flight request's result: the Server Action keeps running for up to 90 s and the answer is silently dropped. | `src/components/QueryAnswering.tsx:13`, `WhatIfScenarios.tsx:16`, unmounted by `dashboard/page.tsx:204`; timeout `src/lib/backend.ts:29` | WIG · Content Handling — "Handle empty states — don't render broken UI"; NAR · Don'ts — "Don't ignore loading states" |
| N-05 | H | The collapsed desktop sidebar is only translated off-screen (`left: -16rem`), never hidden or `inert`. Its 8 nav buttons stay in the tab order, ahead of the header in DOM order, so Tab lands focus on invisible controls. | `src/components/ui/sidebar.tsx:247-259`, esp. `:251` | WIG · Focus States — "Interactive elements need visible focus"; WCAG 2.4.3 / 2.4.7 |
| N-06 | M | `SidebarTrigger` exposes no `aria-expanded` and no `aria-controls`; its name is a static "Toggle Sidebar". Assistive tech can never tell whether navigation is open. | `src/components/ui/sidebar.tsx:274-298` | WIG · Accessibility — "Use semantic HTML before ARIA" (state must still be exposed); WCAG 4.1.2 |
| N-07 | M | The sidebar writes a `sidebar_state` cookie on every toggle but nothing ever reads it: `<SidebarProvider>` gets no `defaultOpen`, so the collapse choice is discarded on every reload. The one server component that could read the cookie (`dashboard/layout.tsx`) renders only `children`. | write `sidebar.tsx:92`; consumer `dashboard/page.tsx:107`; `dashboard/layout.tsx:21-23` | NAR · Rendering Modes (read request state in a Server Component) |
| N-08 | M | `Cmd/Ctrl+B` is captured on `window` with unconditional `preventDefault()`, regardless of event target — it fires while typing in any input and overrides Firefox's bookmarks-sidebar shortcut. It is also undiscoverable: no tooltip, no `kbd`, no `aria-keyshortcuts`. | `src/components/ui/sidebar.tsx:105-118` | WIG · Accessibility / Touch & Interaction (keyboard alternatives must not conflict) |
| N-09 | M | No skip link, and `<main>` has no `id` to skip to. A keyboard user crosses 8 nav buttons + 3 header controls to reach content on every screen. | no match for `skip` in `src/`; `dashboard/page.tsx:188` | WIG · Accessibility — "include skip link for main content" |
| N-10 | H | No focus management or announcement on feature switch. Desktop leaves focus in the sidebar; mobile returns it to the hamburger. `<main>` is not focusable and has no live region, so the content change is silent. | `src/app/dashboard/page.tsx:125-128`, `:188` | WIG · Accessibility — "Async updates… need `aria-live="polite"`"; WCAG 2.4.3 |
| N-11 | M | `<h1>WicketWise</h1>` is identical on every screen and `document.title` never changes — there is no breadcrumb, tab set or title to say where you are. | `dashboard/page.tsx:183`; static metadata `app/layout.tsx:4-7` | WIG · Accessibility — heading hierarchy; NAR · Pattern 8 (Metadata) |
| N-12 | M | `/dashboard` has no guard. Login sets no session, so the URL is directly reachable and Back after logout returns to a fully working dashboard. | `app/page.tsx:20-46`; `dashboard/page.tsx:130-134`; no `middleware.ts` | NAR · Rendering Modes / Server Actions (auth belongs server-side) |
| N-13 | L | History is listed **above** the features that create it, and the welcome screen's `QUICK_START` omits history and support entirely. | `dashboard/page.tsx:63-87`, `:97-102` | WIG · Content & Copy (specific, ordered affordances) |
| N-14 | L | `ListOrdered` is the icon for both "Past Queries" and "Query Answering" — two different destinations, one glyph. | `dashboard/page.tsx:68` and `:76` | WIG · Accessibility (icon must identify its action) |
| N-15 | L | The same destination is labelled "Head-to-Head Analyzer" in the sidebar and "Head-to-Head" on the quick-start button. | `dashboard/page.tsx:75` vs `:198` | WIG · Content & Copy — "Specific button labels" |

### State, history and data

| # | Sev | Problem | Evidence | Guideline |
| --- | --- | --- | --- | --- |
| S-01 | H | Logout calls `clearHistory()` — a permanent localStorage wipe — with no confirmation and no undo. | `dashboard/page.tsx:130-134`; `dashboard-context.tsx:125-128` | WIG · Navigation & State — "Destructive actions need confirmation modal or undo window — never immediate" |
| S-02 | M | History records carry no timestamp, id or source feature, so Past Insights/Queries cannot be sorted, dated or traced; the stored `type` is never rendered. There is no delete, search, filter or re-run. | `dashboard-context.tsx:5-14`, `:111-117`; `PastInsights.tsx:28-35`; `PastQueries.tsx:25-32` | WIG · Locale & i18n — "Dates/times: use `Intl.DateTimeFormat`" (nothing to format today); WIG · Content Handling |
| S-03 | M | Query Answering and What-If both write to the same `queries` list with no provenance, so Past Queries replays hypothetical answers stripped of the What-If disclaimer. | `QueryAnswering.tsx:29`, `WhatIfScenarios.tsx:30` and `:48`; reader `PastQueries.tsx:25-32` | WIG · Content & Copy (answer must carry its caveat) |
| S-04 | M | Both history lists `.map()` an unbounded array with no virtualization or windowing — the store is append-only and will pass 50 items. | `PastInsights.tsx:28-35`, `PastQueries.tsx:25-32` | WIG · Performance — "Large lists (>50 items): virtualize"; WIG · Anti-patterns |
| S-05 | M | The profile dialog's copy promises "Update the name and email shown in WicketWise on this device", but the values live in component state, vanish on reload, and the greeting "Hi User!" is hardcoded and never reads them. | `dashboard/page.tsx:230`, `:275-276`, `:191` | WIG · Content & Copy — active, truthful copy |
| S-06 | L | The profile dialog's inputs have no `name`, no `autoComplete`, and no wrapping `<form>`, so Enter does not save. | `dashboard/page.tsx:278-297` | WIG · Forms — "Inputs need `autocomplete` and meaningful `name`" |

### Login route

| # | Sev | Problem | Evidence | Guideline |
| --- | --- | --- | --- | --- |
| L-01 | M | Login ⇄ Sign-up is `useState` with no URL — `/?mode=signup` is unlinkable and the mode is lost on reload. | `app/page.tsx:13`, `:131`, `:138` | WIG · Navigation & State — "Deep-link all stateful UI" |
| L-02 | M | The password-mismatch error is delivered as a 5-second toast, not inline beside the field, and focus is never moved to the offending input. | `app/page.tsx:23-30` | WIG · Forms — "Errors inline next to fields; focus first error on submit" |
| L-03 | M | No theme toggle on `/` (measured). A user who prefers light cannot change it before reaching the dashboard. | `ThemeToggle` defined only at `dashboard/page.tsx:310-329`; audit `other_findings[0]` | WIG · Dark Mode & Theming |
| L-04 | L | The field is labelled "Email/Username" but is `type="email"`, so a username fails browser validation; `spellCheck` is not disabled and the inputs have no `name`. | `app/page.tsx:80-91` | WIG · Forms — correct `type`; "Disable spellcheck on emails, codes, usernames" |

### Theming, motion, platform

| # | Sev | Problem | Evidence | Guideline |
| --- | --- | --- | --- | --- |
| T-01 | H | **Input borders fail non-text contrast in both themes** — measured 1.24:1 light, 1.15:1 dark against a required 3.0:1. Root cause: `--input`/`--border` tokens; inputs render `border-input` over `bg-background`. | `globals.css:28-29` (light), `:60-61` (dark); consumers `input.tsx:11`, `textarea.tsx:10`; audit `results.input_border_contrast` | WCAG 1.4.11 Non-text Contrast; WIG · Hover & Interactive States |
| T-02 | M | No `color-scheme` on `<html>` and no `<meta name="theme-color">`, so native scrollbars, form chrome and the mobile browser bar stay light under the dark theme. | `app/layout.tsx:17-18`; no `viewport`/`themeColor` export in `src/` | WIG · Dark Mode & Theming — "`color-scheme: dark` on `<html>`… `<meta name="theme-color">` matches page background" |
| T-03 | M | The theme toggle is a two-state flip: `defaultTheme="system"` can never be re-selected, and the control's name ("Toggle dark mode") never states the current mode. | `dashboard/page.tsx:313`, `:322`, `:326`; `providers.tsx:13` | WIG · Dark Mode & Theming; WCAG 4.1.2 |
| T-04 | M | No `prefers-reduced-motion` handling anywhere: the sheet slide, dialog/dropdown/select/toast `animate-in` and the toast swipe all run at full motion, and `globals.css` has no reduced-motion block. | `sheet.tsx:33-44`, `toast.tsx:28`, `globals.css:1-81` | WIG · Animation — "Honor `prefers-reduced-motion`" |
| T-05 | M | The mobile nav Sheet has no `overscroll-behavior: contain`, so scrolling the drawer chains to the page behind it. | `sheet.tsx:33-50`, consumed at `sidebar.tsx:203-213` | WIG · Touch & Interaction — "`overscroll-behavior: contain` in modals/drawers/sheets" |
| T-06 | L | No `touch-action: manipulation` and no deliberate `-webkit-tap-highlight-color`; every nav tap carries the double-tap-zoom delay. | `button.tsx:8`, `sidebar.tsx:527`, `globals.css:74-81` | WIG · Touch & Interaction |
| T-07 | L | The toast viewport is `fixed z-[100]` bottom-right and can cover a focused control at the foot of a long panel (e.g. "Save Summary"). | `toast.tsx:12-25`; consumer `AiFeaturePanel.tsx:103-107` | WIG · Focus States — "Sticky headers/footers/overlays must not cover the focused element" |
| T-08 | L | The avatar `<img>` has no `width`/`height` and is loaded from `picsum.photos` with no `preconnect` — layout shift plus a third-party request on every dashboard load. | `dashboard/page.tsx:253` | WIG · Images — "`<img>` needs explicit `width` and `height`"; WIG · Performance |
| T-09 | L | On a phone the server and first client render emit the desktop sidebar branch, because `useIsMobile()` returns `false` until its effect runs; the nav subtree then re-mounts as a Sheet. | `use-mobile.tsx:6`, `:18`; branch `sidebar.tsx:200` | NAR · Rendering Modes; WIG · Hydration Safety |

### Copy and typography

| # | Sev | Problem | Evidence | Guideline |
| --- | --- | --- | --- | --- |
| C-01 | L | Loading and pending copy uses `...` instead of `…` throughout. | `GenerateSummary.tsx:81`, `HeadToHeadAnalyzer.tsx:133`, `ChatPanel.tsx:145`, `:166`, `PastInsights.tsx:24`, `PastQueries.tsx:21`, placeholder `QueryAnswering.tsx:38` | WIG · Typography — "`…` not `...`"; "Loading states end with `…`" |
| C-02 | L | Hyphens stand in for em dashes in prose copy. | `AiFeaturePanel.tsx:12`, `:29`; `dashboard/page.tsx:194` | WIG · Typography |
| C-03 | L | Empty-state and error copy states the problem without a next step: "No saved insights yet.", "Feature not found.", and the error boundary's lone "Try again". | `PastInsights.tsx:26`, `PastQueries.tsx:23`, `dashboard/page.tsx:218`, `error.tsx:41` | WIG · Content & Copy — "Error messages include fix/next step"; WIG · Content Handling — "Handle empty states" |
| C-04 | L | Query Answering opens on a 256 px-tall blank transcript with no empty state or example questions (measured). | `ChatPanel.tsx:128-149`; audit `other_findings[1]` | WIG · Content Handling — "Handle empty states" |
| C-05 | L | The character-minimum hint is rendered unconditionally, including when the input is already valid (measured). | `GenerateSummary.tsx:70-72`, `HeadToHeadAnalyzer.tsx:121-123`, `ChatPanel.tsx:170-174`; audit `other_findings[2]` | WIG · Forms — "Errors inline next to fields" (hints should not read as a standing error) |
| C-06 | L | `<h1>` in the header is a flex child without `min-w-0`/`truncate`. | `dashboard/page.tsx:183` | WIG · Content Handling — "Flex children need `min-w-0`" |

---

## 13. Measured audit findings (`docs/planning/assets/ux-audit/ux-audit.json`)

Method: Next dev server on port 9002 in the app browser preview; computed styles plus WCAG
relative-luminance contrast; theme switched with the app's own toggle (the next-themes class
strategy works). Fields covered: `/` Email/Username, `/` Password, Generate Summary textarea,
H2H Player 1 and 2, Query Answering input, What-If input.

| Measurement | Light | Dark | Verdict |
| --- | --- | --- | --- |
| Body text contrast | 19.9:1 | 19.06:1 | pass |
| Placeholder contrast | 6.51:1 | 7.87:1 | pass |
| **Input border contrast** | **1.24:1** | **1.15:1** | **fail** — 3.0:1 required, WCAG 1.4.11 |
| Focus ring | 2 px gray-900 ring + offset, clearly visible | `rgb(212,212,212)`, 13.42:1 | pass |
| Primary button, dark, enabled | — | bg `rgb(250,250,250)`, text 17.0:1 | pass |

Root cause, as recorded: dark `--border`/`--input` = `220 13% 11%` (~1.15:1 against the
`240 10% 3.9%` background); light `--input` = gray-200 `rgb(229,231,235)` (~1.24:1). Inputs draw
`border-input` over a transparent/background fill. → `globals.css:28-29`, `:60-61`.

Other findings carried into §12: no theme toggle on `/` (**L-03**); empty chat area with no empty
state (**C-04**); static "Enter at least 3 characters." hint (**C-05**); emoji glued to panel
headings — now mitigated, each is wrapped `aria-hidden` with a trailing space
(`AiFeaturePanel.tsx:70`, `ChatPanel.tsx:117`, `PastInsights.tsx:14`, `PastQueries.tsx:14`,
`AboutUs.tsx:11`, `ContactUs.tsx:11`); faint dark-mode card outlines, decorative, shares root
cause with **T-01**; and features switched via React state with no per-feature URL, no deep
links, no Back support — the deferred `fe-19` item, here as **N-01/N-02/N-03**.

Recorded as working well: the friendly "The analysis service is not configured." message, the
question surviving a failed request in the input, and labelled fields with a `nav` landmark and a
live region present.

Screenshots: `docs/planning/assets/ux-audit/dark-generate-summary.jpg`,
`light-generate-summary-focused.jpg`, `dark-query-answering-error.jpg`, `dark-login.jpg`.

---

## 14. Summary of the model in one paragraph

WicketWise is a two-route app whose dashboard is a single `"use client"` page holding one
`useState<string | null>` that selects among eight statically-imported panels. The sidebar is
stock shadcn (`offcanvas` on desktop, a Radix Sheet under 768 px) driving that state through
buttons, not links; the header carries a fixed `<h1>`, a two-state theme toggle and a profile
dropdown. Nothing is reflected in the URL, so there are no deep links, no Back/Forward within
the dashboard, no prefetching and no per-feature metadata; focus is never moved when the panel
changes; history lives append-only in localStorage with no timestamps, provenance or deletion,
and is wiped without confirmation at logout. Theming works (the class strategy and the focus
rings are measured good), but the `--input`/`--border` tokens fail WCAG 1.4.11 in both themes,
`color-scheme`/`theme-color` are unset, and no motion preference is honoured.
