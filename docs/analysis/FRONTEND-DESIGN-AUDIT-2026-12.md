# Frontend design audit — 2026-12

Audit of `frontend/src` against the **Frontend design rules** in [AGENTS.md](../../AGENTS.md), followed by a rework plan.

**Method.** A static scan of all 9 CSS files (1,834 declarations, parsed per declaration, so one-line rule blocks count too) and all `.tsx` files, plus WCAG contrast ratios computed from the theme tokens. The app was **not** run, so the rules that need eyes on a rendered screen (proximity, alignment-edge count, optical alignment, accent coverage) are marked *not checked*. Phase 6 of the plan covers them.

**Verdict.** Rework is needed. The current UI is a deliberate **neumorphic** design: one background colour for every surface, elevation shown by paired light and dark shadows, Solarized colours in the dark theme, and animated gradient ribbons behind the app. Several hard rules conflict with that style itself, not with individual mistakes. The biggest problems are:

1. Dark-theme text contrast fails, including body text.
2. About two-thirds of spacing values are off the 4px grid.
3. There are 39 font sizes and 23 border radii.
4. Elevation and button feedback rely on animated `box-shadow`.

---

## Findings

Status: ✅ passes · ⚠️ partial · ❌ fails · — not checked

### Spacing & layout

| Rule | Status | Evidence |
|---|---|---|
| 4px grid | ❌ | 256 of 384 spacing declarations are off-grid once rem is converted to px (for example `.35rem` = 5.6px, `.85rem` = 13.6px). Per file: index.css 128/176, files.css 38/44, review.css 35/47, progress.css 19/32, pomodoro.css 11/19, learn.css 11/18, grammar.css 10/16, paper-tools.css 2/9, paper-workspace.css 2/3. |
| Between-group gap ≥ 2× inside gap | — | Needs a rendered review. Gaps like `0.25rem`/`0.3rem`/`0.35rem`/`0.6rem` sit close together, which suggests weak grouping. |
| ≤ 3 left alignment edges per panel | — | Needs a rendered review. |
| No decoration to fill space | ❌ | `FlowField`: three SVG ribbons that drift forever (16–22s loops) plus two radial-gradient blobs on `body` (`index.css:117-122`, `:154-180`). |
| Don't box every group | ⚠️ | `.surface` and `.well` (shadowed panels) are the default container everywhere. Needs a rendered review to judge how far nesting goes. |

### Typography

| Rule | Status | Evidence |
|---|---|---|
| Line height 1.1 / 1.3 / 1.6 by role | ❌ | 8 distinct values (`1.5`×7, `1.35`×4, `1.45`×3, `1.4`, `1.55`, `1.3`, `1`, `1.6`). `h1`/`h2` set no line height. |
| `text-balance` / `text-pretty` | ❌ | Used 0 times. |
| Middle truncation for paths/IDs/files | ❌ | `.files-filename` wraps anywhere (`files/files.css:171`), with no `title` and no copy. Only one `text-overflow: ellipsis` in the whole app. |
| `tabular-nums` on number columns | ✅ | Used in files.css, progress.css and pomodoro.css. Review score cards still need checking in Phase 3. |
| ≤ 2 font families, ≤ 4 sizes per screen | ⚠️ / ❌ | Families: 1 ✅. Sizes: **39 distinct values** app-wide (`0.58rem` to `3.25rem`, plus px values), so most screens almost certainly use more than 4. |

### Detail craft

| Rule | Status | Evidence |
|---|---|---|
| Nested radius = outer − border − padding | ❌ | 23 distinct radii (`0.15rem` to `30px`, `9px`, `7px`, `5px 5px 0 0` …). No scale, so nothing is derived from a parent. |
| Optical alignment | — | Needs a rendered review. One emoji is used as an icon (below). |
| No hover dead zones | ❌ | `.workspace-tabs` uses `gap: 0.25rem` between tab buttons (`index.css:962`). |
| Hit areas ≥ 40×40 | ❌ | `.board-string-cut` is 14×14 (`index.css:879`). `.progress-bars button` is min-width 9px. `.nav-btn` is about 29px tall (`0.35rem` padding). |
| All interactive states incl. focus-visible | ⚠️ | A global `:focus-visible` outline exists ✅ and button classes have hover, active and disabled ✅. Disabled and loading styles outside the shared button classes still need checking. |
| Dark elevation by lightness | ⚠️ | Base `#002b36` is darker than surface `#073642` ✅, but there is no separate raised level: modals and popovers use the same `--soft-bg` and rely on dark shadows (`--soft-shadow: #001e26`) that don't show on dark backgrounds. |
| No layout shift | ❌ | Research figures (`ResearchView.tsx:1131`, `:1152`) have no width, height or `aspect-ratio`. |

### Colour

| Rule | Status | Evidence |
|---|---|---|
| Tokens only | ⚠️ | 10 raw colours outside token definitions (`rgba(209,217,230,.6)` ×4, `#fff` ×2, `rgba(0,0,0,.45)`, `#b42318` fallbacks ×2). Hard-coded series palette in `review/SimilarityCard.tsx:5`. |
| One accent hue (OKLCH) | ❌ | Hex tokens, not OKLCH. Light accent `#2563eb` (hue ≈ 264) and dark accent `#268bd2` (hue ≈ 245) are different hues. Teal `--tag-fg #2aa198` and orange `--tag-edge` add more accent-like hues. |
| Neutral surfaces | ⚠️ | Light surfaces are blue-tinted (`#f0f4f8`). Dark surfaces are Solarized teal-blue, not neutral. |
| Contrast ≥ 4.5 body / ≥ 3 UI | ❌ (dark) / ⚠️ (light) | **Dark:** body text `--soft-text` on surface **4.11** ❌, muted **2.42–2.79** ❌, accent text on surface **3.53** ❌, orange **2.82** ❌, danger **2.81** ❌, text on accent buttons **4.08** ❌. **Light:** all text passes (muted 6.84, accent 4.68, green 4.54, orange 4.69), but input/button borders are **1.29** against the background ❌ (inputs are recognisable only by their inset shadow). |
| No AI-default looks | ⚠️ | No purple gradients, blur or gradient text ✅. Fails: animated ambient gradient ribbons and an emoji used as an icon (`📄`, `BoardNoteNode.tsx:141`). Neumorphism is not on the banned list but is the same kind of trend styling. |

### Motion

| Rule | Status | Evidence |
|---|---|---|
| 150–300ms durations | ✅ | Button and input transitions are 250ms. |
| Easing tokens; ease-out in, ease-in out | ❌ | Generic `ease` everywhere. No `--ease-out` / `--ease-in` tokens. |
| Animate transform/opacity only | ❌ | Buttons and inputs animate `box-shadow` (`index.css:222`, `:366`). |
| Press feedback `scale(0.97)` | ❌ | Press is an inset-shadow swap, and hover lifts `translateY(-1px)`. |
| Popovers scale from trigger | — | Needs a rendered review (BoardSwitcher, menus). |
| Reduced motion | ✅ | A global `prefers-reduced-motion` reset exists (`index.css:99`). |
| No ambient or decorative motion | ❌ | The FlowField ribbons animate forever. The `review-spin` spinner using `linear` is acceptable, because it is continuous rotation, not movement. |

---

## Rework plan

Ship each phase as its own `refactor/` or `fix/` PR into `staging`, one theme of change per PR so it's easy to review. Each phase ends with `corepack pnpm build` and a visual check of both themes.

### Phase 0 — Decisions (blocking)

1. **Neumorphism: keep or drop?** The rules expect flat neutral surfaces, elevation by lightness, borders that pass 3:1 and transform-only motion. Keeping neumorphism would mean adding exceptions to AGENTS.md. **Recommendation: drop it** and move to bg → surface → raised tokens with 1px borders and light shadows only in the light theme.
2. **Solarized dark: keep or drop?** **Recommendation: replace it with the neutral dark ramp from §0 of the rules**, keeping one accent hue in both themes. If Solarized is part of the product's identity, keep it but raise the text and muted values to pass contrast.
3. **Tailwind: adopt?** **Recommendation: no.** Put the §0 tokens into the existing CSS custom properties. Adopting Tailwind is a separate decision for later.

### Phase 1 — Tokens foundation (`index.css` `:root` / `[data-theme]`) · M

- Colour: `--bg`, `--surface`, `--raised`, `--border`, `--text`, `--muted` in OKLCH, plus `--accent-50…700` on one hue, plus `--danger`, `--success`. Keep the old `--soft-*` names as aliases so screens don't break before the sweep.
- Check every text/background pair is ≥ 4.5 and every border/icon is ≥ 3, in both themes. Fixes all contrast failures above.
- Scales: `--space-1…16` (4px steps), `--text-xs/sm/base/lg/xl` (5 steps, no more than 4 used per screen), `--leading-tight/snug/body` (1.1/1.3/1.6), `--radius-sm/md/lg/full`, `--ease-out`, `--ease-in`, `--dur-fast/base/slow` (150/200/300ms).
- Replace the 10 raw colours and the SimilarityCard palette with tokens. The chart series palette gets its own validated token set.

### Phase 2 — Primitives (buttons, inputs, pills, tabs, string-cut) · M

- Buttons: flat surface plus border; `:active { transform: scale(.97) }`; transition `transform, opacity` with `--ease-out`; drop the hover lift and the shadow animation.
- Inputs: a 1px `--border` that passes 3:1, an accent focus ring, no inset shadow.
- Hit areas ≥ 40px: `.nav-btn` (taller padding), `.board-string-cut` (keep the 14px dot, add a 40px `::before` hit area), `.progress-bars button`.
- `.workspace-tabs`: remove the gap and let padding cover it.
- Dark raised level for modals and popovers (`--raised`), so elevation is shown by lightness.

### Phase 3 — Typography · M

- Map all 39 sizes onto the type scale and all 8 line heights onto 1.1/1.3/1.6.
- Global `h1–h3 { text-wrap: balance }`, `p { text-wrap: pretty }`.
- Add a `middleTruncate` helper in `src/` and use it for filenames, paths and IDs in `FileTable`, `FolderList`, `ChunkPreviewPanel` and research file lists, with `title` and copy-on-click.
- Check that `tabular-nums` covers review score cards and the pomodoro timer.

### Phase 4 — Spacing & radii sweep · L (split per file)

- Replace every off-grid value with `--space-*`, one PR per area: `index.css` (topbar/board, research, dialogs), `files.css`, `review.css`, `progress.css`, `pomodoro.css`, `grammar.css`, `learn.css`, `paper-*.css`.
- Apply the proximity rule while doing it: inside-group gap 4–8px, between groups 16–24px, between sections 32–48px.
- Reduce radii to the scale and compute nested radii (outer − border − padding, ≥ half the outer).

### Phase 5 — Decoration & stability · S

- Remove `FlowField` and the `body` gradient blobs (or replace them with a static, flat `--bg`).
- Replace the `📄` emoji with an SVG icon.
- Give research figures `aspect-ratio` or intrinsic width and height.

### Phase 6 — Visual pass & sign-off · M

- Run the app and screenshot every workspace (board, research, files, review, grammar, learn, progress, pomodoro) in light and dark.
- Check the rules that need a rendered screen: alignment edges ≤ 3 per panel, proximity, optical alignment of icons and chevrons, accent coverage ≤ ~10%, popover origin.
- Run the full Audit checklist from AGENTS.md and record any accepted exceptions in this file.

### Optional — keep it fixed

Add the static scan used for this audit as `frontend/scripts/design-lint` (off-grid spacing, raw colours, font-size and radius counts, `box-shadow` transitions). Making it a required CI check changes repository checks, so it would also need an update to `docs/governance/CI-CD-GUIDE.md`.

---

## Phase 6 results — 2026-12-21

All seven workspaces (board, research, files, review, grammar, learn, progress) were built, run with `pnpm preview` and screenshotted at 1440×900 in light and dark, with the focus timer visible on each. The static scan was re-run on the Phase 6 branch.

### Audit checklist

| Area | Item | Result |
|---|---|---|
| Spacing | All spacing on the 4px grid | ✅ 0 off-grid declarations |
| Spacing | Between-group gaps ≥ 2× inside-group gaps | ✅ after fixing board note points (wrapped lines took the list item's taller line height) |
| Spacing | ≤ 3 left edges per panel | ✅ 2 per panel in every workspace; research tab rows keep the panel edge |
| Spacing | Nothing added to fill space | ✅ decorative background removed in Phase 5 |
| Typography | Line heights by role | ✅ 3 tokens (1.1 / 1.3 / 1.6) |
| Typography | Balance and pretty wrapping | ✅ global on headings and paragraphs |
| Typography | Middle truncation for file names | ✅ file table, Ask sources, review, research; ⚠️ see exception 5 |
| Typography | `tabular-nums` on number columns | ✅ research table, review scores, timer |
| Typography | ≤ 2 families, ≤ 4 sizes per screen | ✅ sans plus Georgia for quoted passages |
| Detail | Nested radii | ✅ progress range switcher, research callout buttons |
| Detail | Optical alignment | ✅ checked on paper chip icon and disclosure markers |
| Detail | No hover dead zones | ✅ workspace tabs (Phase 2), research tab rows and timer nav (Phase 6) |
| Detail | Hit areas ≥ 40px, all states | ✅ on coarse pointers; ⚠️ see exception 1 |
| Detail | Dark elevation by lightness | ✅ bg < surface < raised |
| Detail | No layout shift | ✅ figures framed (Phase 5); ⚠️ see exception 4 |
| Colour | Tokens only, one accent hue | ✅ 0 raw colours outside token definitions |
| Colour | Accent ≤ ~10% of screen | ✅ largest use is the selected progress card |
| Colour | Contrast in both themes | ✅ text ≥ 4.5:1, borders ≥ 3:1 |
| Colour | No banned looks | ✅ emoji icon and gradient blobs removed |
| Motion | Durations, easing, transform/opacity only | ✅ thinking shimmer now an opacity pulse; ⚠️ see exception 3 |
| Motion | Popover origin, press feedback | ✅ popovers open instantly (no motion to orient); buttons scale to .97 |
| Motion | Reduced motion | ✅ global and per-control overrides |

### Accepted exceptions

1. **Progress chart bars** are narrower than 40px when 30 days are shown. Each bar's button spans its full column height, and the 7-day view is wider. Widening them would drop days from the chart.
2. **Progress bar heights** use an inline style, because the height is the data value.
3. **Review spinner** rotates with `linear` easing. Constant-speed rotation is the intended behaviour for an indeterminate spinner; the rule targets UI movement.
4. **Research figures** sit in a fixed 4:3 frame with `object-fit: contain`, so wide or tall figures show empty space. The API sends no dimensions. Removing the frame needs the follow-up below.
5. **"From:" lines in board notes** are part of the note text, not a file-name field, so the file name wraps instead of truncating in the middle.
6. **1px and 2px values** remain for borders, underlines and the paper chip's vertical padding (optical nudges, not spacing).
7. **Hit areas** reach 40px only under `pointer: coarse`. Desktop controls keep their compact size.

### Not checked

- The timer's expanded panels (history, settings) and the board's Ask and shortcut popovers need interaction to open, so they were checked in CSS only.
- Keyboard focus order across workspaces.

### Follow-ups

- **Figure dimensions:** store each figure's width and height in `backend/app/paper_figures.py`, send them with the study, and set `width`/`height` on the image so the 4:3 frame can go. Existing figures need their sizes backfilled.
- **Legacy aliases:** 44 `--soft-*` and other alias references remain in `index.css`; replace them with the base tokens and delete the aliases.
- **Design lint:** the optional `frontend/scripts/design-lint` check from the plan.
