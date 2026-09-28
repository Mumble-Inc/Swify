# Swify UI implementation plan — Space-derived design system

**Status:** Planning only (no application code changed in this document).  
**Visual reference:** https://spacefs.com (principles only; not a clone).  
**Canonical spec:** [DESIGN_SYSTEM.md](./DESIGN_SYSTEM.md) — must be the filled, validated specification before implementation begins.

---

## Prerequisite (blocking)

**OBSERVED (repo):** [DESIGN_SYSTEM.md](./DESIGN_SYSTEM.md) is currently a **placeholder** (“not extracted”).  
**Required:** Restore or merge the completed reverse-engineering spec (13 sections + validated tokens from the 2026-09-28 pass) into `DESIGN_SYSTEM.md` **before** Phase 1 token work. Implementation follows the spec, not this plan, if they diverge.

---

## 1. Existing architecture

### Stack

| Layer | Technology | Notes |
|-------|------------|--------|
| Desktop shell | Tauri 2 | Two windows: `overlay`, `command` ([`frontend/src-tauri/tauri.conf.json`](frontend/src-tauri/tauri.conf.json)) |
| UI | React 19 + TypeScript | Vite 8 build ([`frontend/package.json`](frontend/package.json)) |
| Routing | **None** (query param) | [`frontend/src/main.tsx`](frontend/src/main.tsx): `?window=overlay` \| `?window=command`; browser dev mounts both in `.dev-shell` |
| Styling | **Global CSS variables** + co-located `.css` | [`frontend/src/styles/tokens.css`](frontend/src/styles/tokens.css) imported once from `main.tsx` |
| Animation | **Motion** (`motion/react`) | Used in `CommandWindow`, `InstructionCard`, `TargetHighlight`, `SwifyMark` — springs and `AnimatePresence` |
| Marketing site | **Static** `website/` | Plain HTML/CSS/JS, dark ink palette ([`website/styles.css`](website/styles.css)) — separate from Vite bundle |

### Component map (reuse first)

| Area | Existing components | Role |
|------|---------------------|------|
| Command UI | [`CommandWindow`](frontend/src/windows/CommandWindow.tsx) + CSS | Goal input, status, permissions |
| Overlay | [`OverlayWindow`](frontend/src/windows/OverlayWindow.tsx) | Backend session, highlight + card placement |
| Guidance | [`TargetHighlight`](frontend/src/components/TargetHighlight.tsx), [`InstructionCard`](frontend/src/components/InstructionCard.tsx) | Screen-anchored teaching (not marketing layout) |
| Brand | [`SwifyMark`](frontend/src/components/SwifyMark.tsx) | State-driven mark; keep glow semantics |
| API | [`frontend/src/api/`](frontend/src/api/) | REST + WebSocket — **no UI styling** |
| Legacy / dev | [`App.tsx`](frontend/src/App.tsx), [`GuideOverlay`](frontend/src/components/GuideOverlay.tsx) | Older demo path; not primary Tauri entry |

### Current design tokens ([`tokens.css`](frontend/src/styles/tokens.css))

- **Theme:** Dark ink + electric blue (`--ink-*`, `--blue-*`, `--text*`, `--line*`).
- **Surfaces:** Opaque `color-mix` panels — **no** glass blur stack today.
- **Depth:** `--shadow-sm/md/lg` + hairline borders; **`--glow-blue`** reserved for mark/highlight.
- **Spacing:** `--space-1` … `--space-7` (4–40px); different numbering than Space spec (`28px` = `--space-6` here).
- **Radii:** 8–22px + `--radius-full` — not Space’s **28px card** / pill system.
- **Motion:** `--duration-*`, `--ease-out` / `--ease-in-out`; reduced-motion override present.

### Cursor rules (constraints)

- [cursor-rules/design-implementation.mdc](cursor-rules/design-implementation.mdc): `DESIGN_SYSTEM.md` is source of truth; semantic tokens; no random one-offs; avoid gratuitous glass/neumorphism.
- [cursor-rules/design-reverse-engineering.mdc](cursor-rules/design-reverse-engineering.mdc): OBSERVED vs INFERRED; depth evidence before labels.
- [cursor-rules/frontend-design-motion.mdc](cursor-rules/frontend-design-motion.mdc): Motion for meaningful UX; integrate with existing stack; no dependency churn for its own sake.

### Architectural intent (do not replace)

- **Dual-window** desktop: transparent overlay + floating command bar.
- **Overlay** is presentation-only; coordinates from backend; no marketing page layout inside overlay.
- **Command bar** is keyboard-first, compact, always-on-top.

---

## 2. Proposed architecture

### Two UI surfaces, one design language

Spacefs reference is a **light marketing** site. Swify today is **dark transparent desktop chrome** + **dark static download page**. Adopt Space **mechanics** (glass, elevation, type scale, motion discipline), not Space **colors** or copy.

```mermaid
flowchart TB
  subgraph spec [DESIGN_SYSTEM.md]
    SpaceMechanics[Glass_depth_type_motion]
    SwifyBrand[Swify_semantic_mapping]
  end
  subgraph product [Desktop_product]
    TokensProduct[frontend/src/styles/tokens.css]
    Command[CommandWindow]
    Overlay[OverlayWindow]
  end
  subgraph marketing [Marketing_optional]
    TokensWeb[website or future marketing tokens]
    Landing[Download_hero_pricing_FAQ]
  end
  spec --> TokensProduct
  spec --> TokensWeb
  TokensProduct --> Command
  TokensProduct --> Overlay
  TokensWeb --> Landing
```

| Surface | Theme lane | Space principles applied |
|---------|------------|---------------------------|
| **Command bar** | Dark translucent (keep ink identity) | Glass **mechanism**: translucent fill, 1px border, inset highlight, soft shadow; pill controls where appropriate |
| **Overlay chrome** | Minimal (highlight + card) | Motion timing from spec; **do not** turn overlay into landing page |
| **Instruction card / highlight** | Existing blue/cyan glow | Keep functional ring; align radii/spacing to token scale where safe |
| **Marketing (`website/` or future)** | **Light page** (`#F7F8FA` canvas) per DESIGN_SYSTEM | Full header, hero, sections, pricing, FAQ patterns — Swify content |

**Do not** merge overlay and marketing into one React tree without a product decision. **Do not** replace `main.tsx` window routing with React Router unless a future feature requires it.

### Styling approach (incremental)

1. **Extend** [`tokens.css`](frontend/src/styles/tokens.css) with **semantic aliases** mapped from DESIGN_SYSTEM (Section 13), plus a **`@media` or `[data-theme="marketing"]`** block for light marketing tokens if/when `website/` adopts the spec.
2. **Introduce** a small set of **CSS utility classes** or **React primitives** (see §4) that compose tokens — not Tailwind, not a full component library.
3. **Refactor** window/component CSS to consume primitives gradually (command bar first — highest visibility).

---

## 3. Design-token implementation

Map DESIGN_SYSTEM.md Section 13 into CSS variables. Use **semantic names** (Swify-owned), values from **OBSERVED** rows in the spec.

### 3.1 File strategy

| File | Purpose |
|------|---------|
| [`frontend/src/styles/tokens.css`](frontend/src/styles/tokens.css) | **Product tokens** (command + overlay + shared components) |
| `frontend/src/styles/tokens-marketing.css` (new, optional) | Light marketing lane — import only from `website/` build or a future marketing entry |
| [`website/styles.css`](website/styles.css) | Either import shared marketing tokens or duplicate minimal subset (prefer single source when marketing is migrated) |

### 3.2 Color tokens (marketing lane — from spec)

Implement when building landing/download marketing UI:

| Token | Typical value (from validated spec) |
|-------|-------------------------------------|
| `--color-page` | `#f7f8fa` |
| `--color-ink` | `#0e0f12` |
| `--color-ink-on-primary` | `#f7f8fa` |
| `--color-muted` | `#686d78` (marketing copy; distinct from stylesheet `--muted-foreground` triplet) |
| `--color-glass-fill` | `rgba(255,255,255,0.66)` |
| `--color-glass-fill-hover` | `rgba(255,255,255,0.898)` |
| `--color-glass-border` | `rgba(15,23,42,0.09)` |
| `--color-glass-border-hover` | `rgba(15,23,42,0.14)` |
| `--color-card-border` | `rgba(15,23,42,0.08)` |
| `--color-focus-ring` | `rgb(59,130,246)` |

### 3.3 Color tokens (product lane — Swify-owned, Space-mechanics)

Keep `--ink-*`, `--blue-*`, `--text*` for brand. Add **parallel depth tokens** (do not overwrite glow semantics):

| Token | Purpose |
|-------|---------|
| `--surface-glass-fill` | Dark analogue: e.g. `color-mix(in srgb, var(--ink-750) 88%, transparent)` — **INFERRED**; tune against desktop wallpaper |
| `--surface-glass-border` | Map to `--line` / `--line-strong` |
| `--shadow-control` / `--shadow-primary` | Reuse spec **structure** (inset + outer) with **dark** rgba values |

### 3.4 Typography tokens

| Token | Marketing (spec) | Product (existing + alignment) |
|-------|------------------|--------------------------------|
| `--font-sans` | Google Sans or licensed substitute | Keep `--font`; optional webfont for marketing only |
| Display / H1–H3 | `--text-display-min/max`, `--text-h2-*`, `--text-h3` | Command input ~18px stays; marketing gets clamp scale |
| `--leading-*`, `--tracking-display` | From spec | Apply to marketing; command uses existing tight tracking |

### 3.5 Spacing tokens

**Reconcile numbering:** Space spec uses `--space-7: 28px`, `--space-8: 32px`, `--space-10: 40px`. Swify uses `--space-6: 28px`, `--space-7: 40px`.

**Proposal:** Add **semantic spacing** aliases to avoid breaking existing CSS:

```css
/* example — names only; values from DESIGN_SYSTEM when spec is filled */
--space-section-y: var(--space-8);   /* 32px — pricing card padding */
--space-header-x: var(--space-10); /* 40px @ lg */
--space-inline-sm: var(--space-4); /* 16px @ mobile section */
```

Do **not** renumber existing `--space-1`…`7` in one shot; migrate call sites deliberately.

### 3.6 Radius tokens

| Token | Value | Use |
|-------|-------|-----|
| `--radius-pill` | `9999px` | Nav, CTAs, chips |
| `--radius-card` | `28px` | Cards, strong glass panels |
| Keep `--radius-sm`…`xl` | 8–22px | Command bar (`20px` today) — map to closest token or add `--radius-bar: 20px` as Swify-specific |

### 3.7 Shadow tokens (no neumorphism)

Port **composite variables** from DESIGN_SYSTEM Section 13:

- `--shadow-control` (inset highlight + outer)
- `--shadow-primary` (inverted CTA)
- `--shadow-card` (pricing tier)
- `--shadow-strong` (large glass frame)

Product lane: same **layer roles**, different rgba targets.

### 3.8 Glass tokens

| Token | Marketing OBSERVED | Implementation |
|-------|-------------------|----------------|
| `--blur-glass-control` | `20px` | `backdrop-filter: blur(var(--blur-glass-control)) saturate(var(--saturate-glass-control))` |
| `--blur-glass-card` | `28px` | Pricing / strong panels |
| `--saturate-glass-control` | `1.5` | |
| `--saturate-glass-card` | `1.6` | |

**Risk:** Tauri/WebView2 backdrop-filter support on Windows — verify on target OS; fallback: higher opacity fill + border without blur (document in §11).

### 3.9 Motion tokens

From spec (OBSERVED):

- `--duration-enter-hero: 1.1s`, `--ease-enter-hero: cubic-bezier(0.22, 1, 0.36, 1)`
- `--delay-enter-hero-chip: 0.05s`, `--delay-enter-hero-h1: 0.16s`
- `--duration-ui: 200ms`, `--opacity-primary-hover: 0.86`
- Glass: `background-color` / `border-color` 200ms

Align existing `--duration-base: 200ms` with `--duration-ui`. Keep [`prefers-reduced-motion`](frontend/src/styles/tokens.css) override.

### 3.10 Responsive tokens

Anchor breakpoints to **OBSERVED** behavior, not invented grids:

| Token / rule | OBSERVED |
|--------------|----------|
| `--breakpoint-sm` | Tailwind `sm:` on reference H1 (~640px) — **confirm in spec** |
| `--layout-header-height` | `80px` |
| `--layout-pricing-grid-max` | `1152px` (3× ~373px, 16px gap) @ 1440px |
| `--layout-section-px-mobile` | `16px` @ 390px |
| `--layout-section-px-lg` | `40px` header inner @ lg |

Use **`clamp()`** for display type per spec; do not add 768/1024 behavior without measurement.

---

## 4. Component hierarchy

Build **small primitives**; compose in windows/website. Avoid a “design system framework.”

```
primitives/          (new — optional folder under src/components)
  GlassSurface.tsx   → glass fill, border, blur, shadow stacks
  GlassButton.tsx    → ghost/glass pill
  PrimaryButton.tsx  → inverted CTA stack
  BadgeChip.tsx      → eyebrow / status chip
  Section.tsx        → vertical rhythm + optional id
  SectionHeading.tsx → H2/H3 styles from tokens
  Container.tsx      → max-width + horizontal padding (responsive)
  Card.tsx           → radius-card + shadow-card + padding

windows/             (existing — consume primitives)
  CommandWindow      → GlassSurface shell, PrimaryButton for actions
  OverlayWindow      → keep TargetHighlight + InstructionCard; token alignment only

website/             (static — or migrate to Vite page later)
  compose sections from same CSS classes or duplicated HTML patterns
```

### Primitive specs (visual only)

| Primitive | Props / behavior | Based on spec |
|-----------|------------------|-------------|
| **Page shell** | `theme="marketing" \| "product"`; sets background | Page `#F7F8FA` vs transparent |
| **Header** | fixed, 80px, horizontal padding responsive | §9.1 |
| **Navigation** | slot for links; mobile menu slot | Desktop vs 390px visibility rules |
| **Glass surface** | `strength: control \| strong \| card` | §8 stacks + blur tables |
| **Glass button** | hover fill/border transition | OBSERVED hover alphas |
| **Primary button** | height 40px header / 52px hero row | §5 spacing note |
| **Section** | padding-y token | INFERRED section gaps — measure when building |
| **Section heading** | level 2/3, size from token | 60/54/34px scale |
| **Card** | padding 32px, radius 28px | Pricing tier |
| **Badge/chip** | 13px, h-9, glass-control | Hero eyebrow |
| **Feature item** | index + title + body | §9.5 |
| **CTA** | primary + optional glass secondary | Hero |
| **Container** | `max-width` + `px` responsive | 480px lead, 1152px pricing grid wrapper |

**Not needed (yet):** Data table, modal system, toast library, icon pack abstraction.

### Reuse vs replace

| Existing | Action |
|----------|--------|
| `CommandWindow` layout grid | **Keep** structure; swap colors/shadows to glass depth tokens |
| `InstructionCard` | **Keep** motion + placement; tune border/radius to token scale |
| `TargetHighlight` | **Keep** glow ring — product signature; avoid Space orange |
| `SwifyMark` | **Keep** state colors |
| `GuideOverlay` / `App.tsx` | **Defer** unless demo path revived |

---

## 5. Page structure

### A. Marketing / download (Space-inspired, Swify content)

Target: [`website/`](website/) or future dedicated marketing route — **not** the overlay window.

Suggested section order (structure only):

1. Fixed header (logo, demo link, download CTA)
2. Hero (chip, H1 clamp, lead max 480px, dual CTA)
3. Product proof / feature list (01–05)
4. Capability vignettes (static images or simplified mock — no proprietary Space assets)
5. Use-case bands
6. Pricing (3-column → 1-column)
7. FAQ (button rows, 24px vertical padding)
8. Footer CTA

### B. Desktop product (unchanged information architecture)

1. **Command window:** input → status → permissions → examples  
2. **Overlay window:** highlight rect + instruction card; no full-page sections  

Do **not** impose marketing section layout on overlay.

---

## 6. Responsive strategy

### Anchors (OBSERVED)

| Viewport | Validate |
|----------|----------|
| **1440×900** | H1 76px; 3-col pricing; header Download visible; 40px header padding |
| **390×844** | H1 40px; pricing 1 col; Menu + Book a call; 16px section px |

### Safe interpolation

- Display `clamp()` between 40px and 76px with `sm:` breakpoint — **OBSERVED** class pattern on reference.
- Pricing grid: CSS `grid-template-columns: 1fr` below measured threshold; `repeat(3, 1fr)` at lg — threshold **requires confirmation** (likely between 390 and 1440).

### Requires product/design decision

- Command bar width (720px fixed window) vs responsive marketing — **separate concerns**.
- Whether marketing lives in `website/` static or inside Vite — affects token sharing.
- Nav link set for Swify (Space has Book a demo / Book a call / Download) — map to Swify actions.

---

## 7. Motion strategy

### Principles

- **CSS transitions** for hover/focus on buttons and glass (200ms colors; opacity 0.2s on primary CTA) — matches OBSERVED reference.
- **Motion (React)** for existing product UX: instruction card enter/exit, command bar state panels, mark states — **keep** current springs; optionally align durations to `--duration-ui` / `--duration-slow`.
- **Hero entrance** (`hero-rise` equivalent): CSS `@keyframes` + `animation` on marketing hero only — use OBSERVED 1.1s cubic-bezier and staggered delays (0.05s chip, 0.16s H1).
- **GSAP / ScrollTrigger:** **Do not add** unless a later marketing page needs scroll-linked reveals and CSS/intersection observer is insufficient. Reference scroll behavior was **INFERRED**, not fully measured.

### Reduced motion

Extend existing [`prefers-reduced-motion`](frontend/src/styles/tokens.css) to marketing hero (disable hero-rise; keep opacity state changes).

---

## 8. Depth system implementation (5 levels)

Implement exactly as DESIGN_SYSTEM — **no generic neumorphic dual shadows**.

| Level | Marketing | Product (command bar) |
|-------|-----------|------------------------|
| **1. Page surface** | `#F7F8FA` | Transparent (desktop shows through) |
| **2. Glass surface** | fill 0.66, blur 20px, border 0.09, `--shadow-control` | Dark glass fill + `--line` border + adapted inset/outer |
| **3. Elevated glass** | `--shadow-strong`, blur 28px on cards | `--shadow-lg` + inset top highlight (existing `::before` gradient may align with “rim light”) |
| **4. Primary CTA** | Ink fill + `--shadow-primary` | Swify blue or ink fill — **decision**: match Space inverted pill vs existing blue CTA |
| **5. Pressed / interactive** | OBSERVED: Download hover `opacity: 0.86`; glass hover fill/border | Map to `:active` slight opacity; focus `--color-focus-ring` |

---

## 9. File changes required (future implementation)

**This plan does not apply these changes now.**

| Path | Change type |
|------|-------------|
| [DESIGN_SYSTEM.md](./DESIGN_SYSTEM.md) | **Fill** with validated spec (blocking) |
| [frontend/src/styles/tokens.css](frontend/src/styles/tokens.css) | Extend semantic + shadow/glass/motion tokens |
| `frontend/src/styles/tokens-marketing.css` | Optional light theme block |
| `frontend/src/styles/depth.css` or sections in tokens | Composite shadow utilities `.surface-glass`, `.surface-card` |
| `frontend/src/components/primitives/*` | New small set (§4) |
| [frontend/src/windows/CommandWindow.css](frontend/src/windows/CommandWindow.css) | Consume glass/depth tokens |
| [frontend/src/components/InstructionCard.css](frontend/src/components/InstructionCard.css) | Token alignment |
| [website/styles.css](website/styles.css) | Marketing lane rollout |
| [frontend/index.html](frontend/index.html) | Font links for marketing if added to Vite |
| Docs | [frontend/README.md](frontend/README.md) pointer to DESIGN_SYSTEM + tokens — when implementing |

**Explicitly out of scope for styling pass:** `backend/`, overlay coordinate logic, API clients, Tauri Rust except window chrome if blur requires platform flags.

---

## 10. Implementation order

1. **Unblock spec** — Populate `DESIGN_SYSTEM.md` from validated extraction.  
2. **Token layer** — Add semantic variables to `tokens.css` (product); add marketing block or `tokens-marketing.css`.  
3. **Depth utilities** — CSS classes for glass control, card, primary CTA shadows (no components yet).  
4. **Command bar** — Refactor `CommandWindow.css` to depth system; verify Windows/macOS WebView blur.  
5. **Overlay polish** — Instruction card + highlight radii/spacing only; no layout redesign.  
6. **Marketing MVP** — `website/` hero + header + download CTA using light tokens.  
7. **Marketing sections** — Pricing grid responsive, FAQ, footer (priority by product need).  
8. **Primitives extraction** — Factor repeated patterns into React primitives only where duplication hurts.  
9. **Visual verification pass** — Side-by-side with reference principles (§11).  
10. **Cleanup** — Remove or align legacy `App.tsx` / `GuideOverlay` demo styles if unused.

---

## 11. Visual verification strategy

| Check | Method |
|-------|--------|
| Colors | Sample computed styles @ 1440 and 390 against DESIGN_SYSTEM tables |
| Typography | H1 clamp, H2 54/60, lead 17px/480px max-width |
| Depth | Inspect inset highlight + outer shadow layers; confirm **no** paired gray neumorphic shadows |
| Glass | Confirm blur + saturate + border on controls; hover fill/border shift |
| Motion | Hero stagger; CTA opacity hover; reduced-motion path |
| Product | Command bar readable on light and dark wallpapers; overlay highlight unchanged function |
| Regression | Existing Vitest coordinate/placement tests still pass; manual ⌘⇧Space flow |

Capture screenshots: reference site vs Swify marketing @ 1440/390; command bar before/after.

---

## 12. Risks / decisions requiring confirmation

| ID | Risk / decision | Notes |
|----|-----------------|-------|
| R1 | **DESIGN_SYSTEM.md empty** | Implementation blocked until spec is filled. |
| R2 | **Two visual lanes** | Light marketing vs dark product — confirm both are in scope or marketing-only first. |
| R3 | **Primary CTA color** | Space uses ink `#0E0F12`; Swify uses `--blue-500` — pick one for marketing vs keep blue for brand. |
| R4 | **Backdrop-filter on Tauri Windows** | May need fallback without blur; test on WebView2. |
| R5 | **Spacing token renumbering** | Renaming `--space-6/7` breaks existing CSS — prefer semantic aliases. |
| R6 | **website/ vs Vite marketing** | Single token source requires build integration or shared CSS file. |
| R7 | **Font licensing** | Google Sans vs system stack for marketing. |
| R8 | **Mid breakpoints** | Nav visibility between 390 and 1440 not fully observed — test during implementation. |
| R9 | **Scroll animations** | INFERRED on reference — defer GSAP unless explicitly required. |
| R10 | **Scope creep** | Do not rebuild Space product mockups (Finder, NLE) — Swify-specific visuals only. |

---

## 13. Alignment with “not cloning Spacefs”

- Use **tokens and depth mechanics** from DESIGN_SYSTEM.md.  
- Write **Swify-specific** copy, iconography (`SwifyMark`), and teaching UI (highlight + card).  
- Keep **overlay** as a transparent tutor layer, not a marketing page.  
- Treat Space as **reference for polish**, not as a template HTML/CSS port.

---

*End of implementation plan.*
