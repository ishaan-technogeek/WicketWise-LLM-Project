# ADR-0015: `--input` is split from `--border` so control boundaries meet WCAG 1.4.11

**Status**: Proposed — awaiting owner approval of [`../planning/05-frontend-ux-and-navigation.md`](../planning/05-frontend-ux-and-navigation.md); nothing implemented, `src/` untouched
**Date**: 2026-12-20
**Area**: frontend / accessibility / design tokens
**Promotes**: `05` §10 **ADR-B** — the one summary there that is independent of ADR-0014 and therefore needed its own number

## Context

The owner's complaint was "the text boxes look wrong in light mode". The audit measured it
(`05` §2.1, method and raw values in `docs/planning/assets/ux-audit/ux-audit.json`): the *mechanism*
is fine — `attribute="class"` matches `darkMode: ["class"]`, both palettes resolve, body text is
19.9:1 / 19.06:1 and the focus rings pass — but one token value fails outright.

| Measurement | Light | Dark | Required | Verdict |
|---|---|---|---|---|
| **Input border contrast** | **1.24:1** | **1.15:1** | **3.0:1** | **FAIL — WCAG 1.4.11** |

The root cause is that `src/app/globals.css` declares the two boundary tokens **identically** in both
palettes — `--border` and `--input` are both `220 13% 91%` in `:root` and both `220 13% 11%` in
`.dark`. That is harmless for `--border`, which `* { @apply border-border }` paints onto every divider
and card outline: decorative boundaries are **exempt** from 1.4.11. It is not harmless for `--input`,
which is applied explicitly as `border-input` on exactly four *user-interface components* whose
boundary the success criterion governs — `src/components/ui/input.tsx:11`, `textarea.tsx:10`,
`select.tsx:22`, and the `outline` variant at `button.tsx:16`.

So every text box, select trigger and outline button in the product draws a ~1.2:1 outline, in both
themes, because a control token inherited a divider token's value.

## Decision Drivers

- `FE-13` makes accessibility an **acceptance gate**, not polish; 1.4.11 is a Level AA criterion and
  this is a measured, reproducible failure rather than a judgement call.
- The fix must not widen into a re-theme: the just-finished refactor's palette is otherwise sound and
  a global boundary change would touch every surface in the app.
- `05`'s Phase 0 exists to land small, independently revertible corrections **before** the navigation
  work (ADR-0014) starts, so this must be a token change, not a component change.
- Contrast must hold on **every** surface a control can sit on — page background, `--muted` /
  `--secondary` fills, and the sidebar — not just on `--background`.

## Considered Options

### Option 1: Split the tokens — keep `--border` decorative, give `--input` its own value (**chosen**)

- **Pros**: four lines of CSS; the blast radius is exactly the four `border-input` consumers, because
  `* { @apply border-border }` keeps using `--border`; the `outline` button variant darkening alongside
  the text boxes is a *second* 1.4.11 fix, not a regression.
- **Cons**: two tokens that used to be one must now be kept apart by discipline — a future "tidy up the
  palette" commit can silently re-merge them.

### Option 2: Raise both tokens to clear 3.0:1

- **Pros**: one value to reason about; no new discipline to maintain.
- **Cons**: **every divider and card outline in the app darkens**, which is a visual redesign of a
  palette nobody complained about, to fix four controls.
- **Verdict**: rejected.

### Option 3: Override the border per component

- **Pros**: no token churn at all.
- **Cons**: four components (and every future control) carry a hardcoded colour, which is precisely
  what a `--input` token exists to prevent; the next control added would re-introduce the bug.
- **Verdict**: rejected.

## Decision

Keep **`--border`** as the decorative divider token and give **`--input`** its own value:

| Token | Value | vs `--background` | vs `--muted` / `--secondary` | vs `--sidebar-background` |
|---|---|---|---|---|
| light `--input` | `220 9% 52%` | **3.91:1** (was 1.24) | **3.55:1** | **3.75:1** |
| dark `--input` | `220 13% 46%` | **4.00:1** (was 1.15) | **3.57:1** | **3.56:1** |
| light `--border` | `220 13% 88%` | 1.34:1 — decorative, intentional | 1.21:1 | — |
| dark `--border` | `240 4% 22%` | 1.65:1 (was 1.15) — lifts the faint card outlines | — | 1.47:1 |

Both `--input` values are chosen with ~0.55 of headroom over 3.0:1 **on their worst surface**, so a
rounding difference in the measurement script cannot flip the verdict. The stated floors — the
lightest/darkest values that still clear 3.0:1 everywhere — are light `220 9% 56%` (3.10:1 worst) and
dark `220 13% 42%` (3.07:1 worst). **Do not go past them.**

`color-scheme` is declared **in CSS**, following the theme class, rather than through Next's
`viewport.colorScheme` export: the export is static per document while the theme here is a runtime
`<html class>` toggle, and the CSS declaration is what fixes native scrollbars, form chrome and
autofill in dark mode.

The implementing task is **`FE-UX-1`** (`05` §9, Phase 0, owner: lead, size S, `src/app/globals.css`
only) with the numbers above as its acceptance criteria. `FE-UX-3` touches the same file and is
serialised behind it.

## Rationale

The argument is not "darker borders look better" — it is that `--border` and `--input` answer to
**different success criteria**, so one value cannot serve both. 1.4.11 exempts purely decorative
boundaries and governs the boundary of a control that a user must perceive in order to operate it. A
single token conflates an exempt case with a governed case, and the governed case loses.

Picking the value on the *worst* surface rather than on `--background` is the other half of the
decision. A token that passes at 3.9:1 against the page and fails at 2.8:1 inside a `--muted` panel is
a token that fails, because the same control renders in both places; the audit therefore computed all
three surfaces before a value was chosen.

## Consequences

### Positive

- All four `border-input` consumers become perceivable in both themes, which closes the only Level AA
  contrast failure the audit found.
- Dark card outlines lift from 1.15:1 to 1.65:1 as a side effect of the `--border` retune — faint, but
  no longer invisible.
- Blast radius stays at one file and four consumers, so it reverts cleanly and lands before any
  navigation work.

### Negative

- Forms look **heavier** than stock shadcn/ui. This is a deliberate correctness trade, not taste, and
  it should be stated in the commit body so it is not "fixed" later.
- Two tokens must stay distinct by discipline; nothing in the build enforces it.

### Risks

- **Re-merge regression.** The cheapest tripwire is the comment block `FE-UX-1` adds above each pair
  (purpose, measured before, target after, floor), matching the existing commented tokens
  (`--muted-foreground`, `--destructive`). A contrast assertion in CI would be stronger, and there is
  **no CI at all** yet — no `.github/` exists ([`../HANDOFF.md`](../HANDOFF.md) §4, task `INT-1`) — so
  until then the comment is the control.
- **Unmeasured surfaces.** The three surfaces above are the ones that exist today. A new fill colour
  (a future card tint, a banner) is a new surface the token was never checked against; the floors exist
  so the check is cheap to redo.
- **Revisit trigger.** If the palette is ever re-authored wholesale, or a control lands on a surface
  not in the table above, re-measure on *that* surface before trusting these values.

## Related Decisions

- [ADR-0014](0014-route-based-frontend-navigation.md) — carries this split as a consequence ("form
  inputs look heavier"); both are Phase 0/1 of the same plan, but the token decision is independent of
  the routing decision and is not conditional on it
- Register: `FE-8` (`next-themes` with the class strategy — the mechanism this leaves untouched and
  which the audit confirmed sound), `FE-13` (accessibility as an acceptance gate — the reason a
  measured 1.4.11 failure is a defect and not a preference)

## References

- [`../planning/05-frontend-ux-and-navigation.md`](../planning/05-frontend-ux-and-navigation.md) §2
  (the measured audit and the exact CSS patch), §9 `FE-UX-1` (the task), §10 (this ADR's summary)
- `docs/planning/assets/ux-audit/ux-audit.json` — the raw computed-style and contrast measurements
- WCAG 2.2 SC 1.4.11 *Non-text Contrast* — the 3:1 requirement for user-interface components
