# Repository contribution instructions

- Follow [CONTRIBUTING.md](CONTRIBUTING.md) and the governance documents in `docs/governance/`.
- Start ordinary work from `staging` on a named `feat/`, `fix/`, `refactor/`, `docs/`, `test/`, `chore/`, or `hotfix/` branch.
- Open pull requests to `staging`; only release pull requests from `staging` target `main`. Follow the documented emergency-hotfix exception.
- Use Conventional Commit subjects, such as `feat(client): add application form`.
- Install the local hooks with `git config core.hooksPath .githooks`. Hooks are safeguards; GitHub branch protection and required checks are authoritative.
- When write-capable collaborators change, update the repository variable `GOVERNANCE_WRITE_COLLABORATORS` with their GitHub logins as a JSON array.
- Run `cd frontend && corepack pnpm install --frozen-lockfile && corepack pnpm build` for frontend changes and `cd backend && python -m pytest -q` for backend changes.
- Never commit `.env`, credentials, local databases, generated data, or model artifacts. Do not copy secret values into logs, tests, or pull requests.
- Update the relevant governance docs when changing branch policy, checks, release flow, or deployment infrastructure.

---

## Frontend design rules

Rules for any coding agent (Claude Code, Codex, Cursor, Copilot) that builds or edits UI in this project.
Stack: **Tailwind CSS v4** (`@theme` tokens). Grid: **4px**. Default look: **neutral greys + one accent**. Themes: **light + dark**. Motion: **subtle and functional**.

> **Current state of `frontend/`:** Tailwind is not installed yet. Styling is plain CSS with custom properties in `frontend/src/index.css` (plus per-component `.css` files), and themes switch on `html[data-theme="light" | "dark"]`, not a `.dark` class. Until Tailwind is adopted, apply these rules through the existing CSS variables; read the Tailwind classes below as the target values (for example `gap-4` = 16px). Do not install Tailwind, replace the existing tokens, or migrate the theme selector unless the user asks.

How to read this section:
- **MUST / NEVER** are hard rules. Do not break them unless the user asks.
- Every UI task ends with the **Audit** at the bottom. Run it before saying you are done, and report anything you could not fix.

Sources: rules distilled from Charles Liu's design videos (@charles.unemployed) and the designers he credits — Josh Puckett (Interface Craft), Emil Kowalski (UI animation), Diego Haz, Dan Liu, Rabin Dhungel.

### 0. Tokens (set these up first)

If the project has no tokens yet, add this to the main CSS file before writing components. Use tokens, never raw hex values, in components.

```css
@import "tailwindcss";

@custom-variant dark (&:where(.dark, .dark *));

@theme {
  /* Neutral surfaces: chroma ~0, light theme */
  --color-bg:        oklch(0.99 0 0);
  --color-surface:   oklch(1 0 0);       /* cards */
  --color-raised:    oklch(1 0 0);       /* modals, sheets, popovers (use shadow in light) */
  --color-border:    oklch(0.92 0 0);
  --color-text:      oklch(0.21 0 0);
  --color-muted:     oklch(0.50 0 0);

  /* ONE accent hue. Change only L and C between shades, keep H fixed. */
  --color-accent-50:  oklch(0.97 0.02 250);
  --color-accent-100: oklch(0.93 0.04 250);
  --color-accent-300: oklch(0.80 0.10 250);
  --color-accent-500: oklch(0.60 0.15 250);
  --color-accent-600: oklch(0.53 0.15 250);
  --color-accent-700: oklch(0.46 0.13 250);

  /* Semantic */
  --color-danger:  oklch(0.58 0.20 27);
  --color-success: oklch(0.60 0.14 150);

  --font-sans: "Inter", "Geist", ui-sans-serif, system-ui, sans-serif;

  --ease-out: cubic-bezier(0.23, 1, 0.32, 1);
  --ease-in:  cubic-bezier(0.55, 0, 1, 0.45);
}

/* Dark theme: closer = LIGHTER */
.dark {
  --color-bg:      oklch(0.16 0 0);
  --color-surface: oklch(0.20 0 0);
  --color-raised:  oklch(0.25 0 0);
  --color-border:  oklch(0.30 0 0);
  --color-text:    oklch(0.96 0 0);
  --color-muted:   oklch(0.70 0 0);
}
```

### 1. Spacing & layout

**4px grid.** Every margin, padding, gap, width and height is a multiple of 4. Tailwind's default scale already is (`1` = 4px), so use `p-1 p-2 p-3 p-4 p-5 p-6 p-8 p-10 p-12 p-16`.

- **NEVER** use arbitrary spacing that is off-grid (`p-[13px]`, `mt-[7px]`, `gap-[18px]`).
- **MUST — proximity.** Equal gaps everywhere make the screen read as one block. Group related things tightly, and separate groups with at least twice the inner gap.
  | Relationship | Gap | Tailwind |
  |---|---|---|
  | Inside a group (label + field, date + time, icon + text) | 4–8px | `gap-1` – `gap-2` |
  | Between groups (field + next field, card sections) | 16–24px | `gap-4` – `gap-6` |
  | Between sections | 32–48px | `gap-8` – `gap-12` |
  Rule of thumb: **between-group gap ≥ 2 × inside-group gap.**
  ```tsx
  // WRONG: everything gap-4, reads as one blob
  <form className="flex flex-col gap-4"><label/><input/><label/><input/></form>

  // RIGHT: tight inside, loose between
  <form className="flex flex-col gap-6">
    <div className="flex flex-col gap-1.5"><label/><input/></div>
    <div className="flex flex-col gap-1.5"><label/><input/></div>
  </form>
  ```
- **MUST — count alignment lines.** Before finishing a sidebar, navbar, settings page, form or card, count the distinct vertical edges that content starts on. Fewer is calmer. Reduce them by moving elements onto lines that already exist (shared left padding, icons in one column, text in one column) rather than adding dividers or boxes. Target ≤ 3 left edges per panel.
- **MUST — negative space before decoration.** If a screen or hero looks empty, first hide everything except its main element. If that element gets stronger, the fix is removal, not addition. Do not add badges, glows, illustrations or extra cards to "fill" space.
- **NEVER** wrap every group in its own bordered card. Use spacing to group first; add a border or background only when spacing alone cannot separate things.

### 2. Typography

- **MUST — line height shrinks as size grows.**
  | Role | Line height | Tailwind |
  |---|---|---|
  | Headlines / display | 110% | `leading-[1.1]` |
  | Subheadings | 130% | `leading-[1.3]` |
  | Body, UI text | 160% | `leading-[1.6]` |
- **MUST — fix lone last words.** Headings get `text-balance`; paragraphs get `text-pretty`. Do not hand-insert `<br>` on the web because line breaks change with screen width.
  ```tsx
  <h1 className="text-4xl font-semibold leading-[1.1] text-balance">…</h1>
  <p className="leading-[1.6] text-pretty">…</p>
  ```
- **MUST — truncate by content type.**
  - Titles, descriptions, names of people: cut at the **end** (`truncate` or `line-clamp-2`).
  - File names, paths, URLs, IDs, hashes: cut in the **middle**, so the distinguishing end stays visible (`report-final-v2.pdf` → `report-fi…l-v2.pdf`). Always put the full value in `title` and make it copyable.
  ```tsx
  function middleTruncate(s: string, max = 28) {
    if (s.length <= max) return s;
    const keep = max - 1, head = Math.ceil(keep / 2), tail = Math.floor(keep / 2);
    return s.slice(0, head) + "…" + s.slice(s.length - tail);
  }
  <span title={path} className="font-mono">{middleTruncate(path)}</span>
  ```
- **MUST** use `tabular-nums` on numbers that line up in columns (tables, prices, counters, timers).
- **NEVER** use more than 2 font families or more than 4 font sizes on one screen.

### 3. Detail craft

- **MUST — nested border radius.** An element inside a rounded container gets:
  `inner radius = outer radius − border width − padding`
  Example: card `rounded-[12px] border p-1` → inner button `rounded-[7px]` (12 − 1 − 4 = 7).
  With large padding, **never go below half the outer radius** (card 16, padding 12 → use 8, not 3). If padding ≥ outer radius, the inner element may be square-ish; do not match the outer radius.
- **MUST — optical alignment.** Mathematically centred is not always visually centred. Nudge by eye:
  - Play ▶ icons: shift right ~1–2px inside circular buttons.
  - Chevrons / dropdown arrows: shift down ~1px next to text.
  - Icons next to text: align to the text's cap height, not the line box.
- **MUST — no dead zones between hover targets.** In sidebars, tab rows and menus, the hover/click area must cover the gap between items, otherwise the highlight blinks off while moving the mouse. Give each gap to the item on its right (or below), using padding instead of margin/gap between items.
  ```tsx
  // WRONG: gap-2 leaves 8px where nothing is hovered
  <nav className="flex gap-2">{tabs.map(t => <a className="px-3 py-2 hover:bg-…">…</a>)}</nav>

  // RIGHT: no gap, padding absorbs it
  <nav className="flex">{tabs.map(t => <a className="px-4 py-2 hover:bg-…">…</a>)}</nav>
  ```
- **MUST — hit areas ≥ 40×40px** for anything clickable on touch (use padding or a pseudo-element; the visible icon can stay smaller).
- **MUST — every interactive element has all states:** default, hover, active/pressed, focus-visible (`focus-visible:ring-2 ring-accent-500 ring-offset-2`), disabled, and loading where relevant.
- **MUST — dark mode is not inverted light mode.** In dark mode, elevation is shown by **lightness**: base `bg` < card `surface` < modal/sheet/popover `raised`. Shadows barely show on dark backgrounds, so do not rely on them there. Use `bg-surface` / `bg-raised` tokens; never `dark:bg-black` on raised elements.
- **NEVER** cause layout shift: reserve space for images (`aspect-*` or width/height), loading states and error messages.

### 4. Colour

- **MUST — OKLCH, one hue family.** All shades of the accent share the same hue (H); only lightness (L) and chroma (C) change. If two blues look fine alone but wrong together, their hues differ, so fix H.
- **MUST — neutral + one accent by default.** Surfaces and text use the near-zero-chroma greys from §0. The accent is reserved for primary actions, links, focus rings, selection and active nav. Semantic colours (danger, success) appear only for status.
- **MUST — accent covers ≤ ~10% of the screen.** If it is everywhere, it stops meaning "act here".
- **MUST — contrast:** body text ≥ 4.5:1, large text and UI borders/icons ≥ 3:1, in both themes.
- **NEVER — AI-default looks**, unless the user asks for them:
  - Indigo/purple/violet gradients (the Tailwind-UI and Material "baseline purple" default).
  - Glows, neon shadows, glassy blur on everything.
  - The cream background + serif + terracotta "AI tasteful" look.
  - Emoji as icons or labels.
  - Gradient text on headings.
- **Gradients (only if asked):** the darkest colour anchors the blend, the lightest fades out softly, and add a grain/noise overlay so it never bands.

### 5. Motion (subtle & functional)

Motion explains a change, then gets out of the way.

- **MUST — durations:** 150–250ms for UI (menus, popovers, toggles, toasts); up to 300ms for modals/sheets. Never > 400ms for anything the user waits on.
- **MUST — easing:** entering = `ease-out` (`var(--ease-out)`), leaving = `ease-in`, moving on screen = `ease-in-out`. **NEVER** `linear` for UI movement.
- **MUST — animate only `transform` and `opacity`.** Never animate `width`, `height`, `top`, `left`, `margin`, or `box-shadow` on large areas.
- **MUST — origin-aware:** popovers and dropdowns scale from their trigger (`origin-top-left` etc.), not from the centre. Start from `scale-95 opacity-0`, never `scale-0`.
- **MUST — press feedback:** buttons get `active:scale-[0.97] transition-transform duration-150`.
- **MUST — respect reduced motion:** wrap non-essential motion in `motion-safe:` or remove it under `motion-reduce:`.
- **NEVER** animate things used many times a minute (keyboard-opened command menus, list re-sorts during typing, tab switches in dense tools). Instant is better there.
- **NEVER** add scroll-reveal, parallax, shaders, text scramble or page-turn effects unless the user names the effect.

### Audit (run before finishing every UI task)

Go through each item on the screens you touched. Fix what fails; list anything left unfixed in your final message with the reason.

**Spacing & layout**
- [ ] All spacing on the 4px grid; no off-grid arbitrary values.
- [ ] Between-group gaps ≥ 2× inside-group gaps.
- [ ] Counted left alignment edges per panel; ≤ 3, or explained why not.
- [ ] Nothing added just to fill empty space.

**Typography**
- [ ] Line heights 1.1 / 1.3 / 1.6 by role.
- [ ] `text-balance` on headings, `text-pretty` on paragraphs.
- [ ] Paths/IDs/file names truncate in the middle with full value in `title`.
- [ ] Number columns use `tabular-nums`.

**Detail craft**
- [ ] Every nested radius computed (outer − border − padding, ≥ half outer).
- [ ] Play/chevron/inline icons optically aligned.
- [ ] No hover dead zones between nav items or tabs.
- [ ] Hit areas ≥ 40×40px; all states present including `focus-visible`.
- [ ] Dark mode: raised surfaces are lighter than the base; checked both themes.
- [ ] No layout shift from images, loading or errors.

**Colour**
- [ ] Only tokens used; accent shades share one hue.
- [ ] Accent limited to actions/focus/active; ≤ ~10% of screen.
- [ ] Contrast passes in light and dark.
- [ ] None of the banned AI-default looks.

**Motion**
- [ ] Durations 150–300ms, correct easing, transform/opacity only.
- [ ] Popovers scale from their trigger; buttons have press feedback.
- [ ] `motion-reduce` handled; no motion on high-frequency actions.
