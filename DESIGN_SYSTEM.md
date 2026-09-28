# Design System — Spacefs.com Reference

## Reference & Methodology

| Field | Value |
|-------|--------|
| **Reference URL** | https://spacefs.com |
| **Inspection date** | 2026-09-28 |
| **Validation pass** | 2026-09-28 — computed styles rechecked at 1440×900 and 390×844; hover sampled on header Download and `.glass-control` |
| **Inspection method** | Live page load; DOM query; computed styles via browser automation; CSS custom-property extraction; desktop and mobile viewport comparison |
| **Desktop viewport** | 1440×900 |
| **Mobile viewport** | 390×844 |

**Observed vs inferred:** Values labeled **OBSERVED** were read from computed styles, class names, or stylesheet rules at inspection time. Values labeled **INFERRED** were not directly measured, or explain intent rather than a pixel value. Do not treat inferred values as facts.

**Disclaimer:** This is a reverse-engineered design specification for our implementation. It is not Space’s official brand kit. Do not copy Space marketing copy or proprietary assets.

**Depth conclusion (validated):** Spacefs marketing UI is a **hybrid of glass and soft elevation**. It is **not** traditional neumorphism. See Section 8.

---

## 1. Design Philosophy

### OBSERVED

- Marketing canvas is light cool gray `#F7F8FA` with near-black ink `#0E0F12`.
- Hierarchy uses large display type and muted secondary copy, not heavy hero weights. Hero H1 is weight `400`.
- Primary conversion control is a filled dark pill. Secondary actions are frosted glass pills.
- Product UI vignettes sit inside the page as illustrations and use a separate dark chrome (`#1e1e1e`, accent `#0a84ff`).

### INFERRED

- The page reads as restrained infrastructure marketing: few colors, soft depth, complexity concentrated in mockups rather than chrome.

---

## 2. Visual Language

### OBSERVED

- **Two themes coexist:**
  1. **Marketing (light):** `#F7F8FA` page, `#0E0F12` ink, `#686D78` muted copy, glass controls.
  2. **Product chrome (dark, inside mockups):** window `#1e1e1e`, translucent white labels, accent `#0a84ff`.
- **Shapes:** pills (`border-radius: 9999px`) for controls; `28px` rectangles for cards and strong glass panels.
- **Depth:** top-edge inset highlight, soft downward outer shadow, `backdrop-filter` blur and saturate on glass. Not flat, not drop-shadow-only.
- Class names present on the reference: `glass-control`, `glass-strong`, `focus-ring`, `hero-rise`.

### INFERRED

- Motion is short and ease-out for UI, with one longer hero entrance. Scroll-linked section motion was not fully measured (Section 11).

### Depth classification

- **OBSERVED:** Marketing UI is glass plus soft elevation on a light field.
- **OBSERVED:** Embedded product UI is conventional dark chrome, not gray-on-gray dual shadows.
- **Conclusion:** Not traditional neumorphism. Full comparison in Section 8.

---

## 3. Color System

### Marketing surface

| Semantic token | OBSERVED value | Usage |
|----------------|----------------|--------|
| Page canvas | `#F7F8FA` / `rgb(247, 248, 250)` | `body` background |
| Ink primary | `#0E0F12` / `rgb(14, 15, 18)` | Headlines, primary button fill, default control text |
| Ink on inverted CTA | `#F7F8FA` / `rgb(247, 248, 250)` | Text on Download-style button |
| Muted (marketing copy) | `rgb(104, 109, 120)` / `#686D78` | Hero lead and supporting paragraphs on the light page |
| Muted (stylesheet token) | `150 156 168` (`--muted-foreground`) | Present in `:root`. **Not** the same computed color as hero lead. Do not conflate. |
| Glass fill | `rgba(255, 255, 255, 0.66)` | `.glass-control` default |
| Glass fill (hover) | `rgba(255, 255, 255, 0.898)` | `.glass-control` hover (computed) |
| Glass border (control) | `1px solid rgba(15, 23, 42, 0.09)` | `.glass-control` default |
| Glass border (control hover) | `1px solid rgba(15, 23, 42, 0.14)` | `.glass-control` hover (computed) |
| Card border | `1px solid rgba(15, 23, 42, 0.08)` | Pricing tier rim |
| Focus ring color | `rgb(59, 130, 246)` | `--ring` triplet `59 130 246`. Ring width and offset were not measured. |

### Product chrome (embedded mockups only)

| Semantic token | OBSERVED value | Usage |
|----------------|----------------|--------|
| Window background | `#1e1e1e` | `--launcher-window` |
| Accent | `#0a84ff` | `--launcher-accent` |
| Destructive | `#d94545` | `--launcher-destructive` |
| Label primary | `hsla(0, 0%, 100%, 0.85)` | `--launcher-label` |
| Label secondary | `hsla(0, 0%, 100%, 0.55)` | `--launcher-secondary` |
| Tile fill | `hsla(0, 0%, 100%, 0.07)` | `--launcher-tile` |

### Stylesheet primitives (OBSERVED)

These triplets appear in `:root`. The marketing `body` still computes to the light canvas above.

| Reference variable | OBSERVED value |
|--------------------|----------------|
| `--background` | `12 13 16` |
| `--foreground` | `246 247 249` |
| `--muted` | `26 28 32` |
| `--muted-foreground` | `150 156 168` |
| `--border` | `40 43 49` |
| `--ring` | `59 130 246` |

**INFERRED:** Map these to semantic tokens in Section 13. Do not copy `--launcher-*` names unless rebuilding product mockups.

---

## 4. Typography

### Font families (OBSERVED)

| Role | Stack |
|------|--------|
| Sans | `"Google Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif` (weights 400–700 loaded) |
| Mono | `"Google Sans Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace` (weights 400–600 loaded) |

**INFERRED:** Substitute a licensed geometric sans if Google Sans is unavailable. Preserve size and weight relationships, not the font name.

### Type scale (OBSERVED computed sizes at 1440×900 unless noted)

| Element | Size | Weight | Line height | Letter spacing |
|---------|------|--------|-------------|----------------|
| Display H1 desktop | `76px` | `400` | `77.52px` (~1.02) | `-2.66px` (~`-0.035em`) |
| Display H1 at 390px | `40px` | `400` | not remeasured in validation | `-1.4px` |
| Section H2 | `60px` or `54px` (section-dependent) | `400` or `500` | `62.4px` at 60px / `56.16px` at 54px | not uniformly measured |
| Feature H3 | `34px` | `500` | `42.5px` (~1.25) | normal |
| Body | `16px` | `400` | `24px` | normal |
| Hero lead | `17px` | `400` | `27.625px` (~1.625) | normal |
| Eyebrow chip | `13px` | `400` | `19.5px` | normal |
| Header Download | `14px` | `500` | `20px` | normal |
| Menu chip | `14px` | `500` | not isolated | normal |
| FAQ question row | `16px` | `400` | `24px` | normal |

H2 samples at 1440px: some sections `60px` / `400`, others `54px` / `500` (including “Simple pricing” and “Common questions” at `54px` / `500`).

### H1 responsive rule (OBSERVED class pattern)

- Base: `text-[clamp(40px,10vw,48px)]`, `leading-[1.02]`, `tracking-[-0.035em]`.
- From `sm:`: `sm:text-[clamp(48px,5.6vw,76px)]`.

**INFERRED:** Do not use one fixed H1 size. The measured anchors are **40px at 390px** and **76px at 1440px**. Widths between those viewports were not fully sampled.

---

## 5. Spacing

### OBSERVED

| Context | Value | Evidence |
|---------|-------|----------|
| Hero lead top margin | `28px` | `mt-7`; computed `margin: 28px 0 0` |
| Eyebrow bottom margin | `36px` | `mb-9` |
| Hero glass row height | `52px` | `h-13` on hero download row |
| Header Download height | `40px` | computed at 1440px; distinct from the 52px hero row |
| Header height | `80px` | `h-20` |
| Header horizontal padding at large width | `40px` | `lg:px-10` on header row |
| Section horizontal padding at 390px | `16px` | `px-4` pattern, computed `padding-left` |
| Pricing card padding | `32px` | computed at 1440px |
| Pricing grid gap | `16px` | desktop and mobile |
| FAQ row padding | `24px 0` | computed on question buttons |
| Header Download padding | `0 16px` | computed |
| Menu chip padding | `6px 12px` | computed |
| Eyebrow chip padding | `0 16px` | computed |

### What is a recurring token vs a one-off

**Recurring (safe as tokens):** `4px` Tailwind base; `16px` (gap, mobile pad, chip/button inline pad); `28px` (hero lead gap); `32px` (pricing card pad); `40px` (header height of the Download control and large header inset); `80px` (header height).

**Measured once, not proven as a full scale:** `36px` eyebrow margin, `52px` hero row height, `24px` FAQ vertical pad, `6px 12px` menu chip. Keep them as component specs, not as a claim that every 4px step is used.

**INFERRED:** Section vertical padding between major blocks was not measured. Do not invent an 80–120px section gap as a token.

---

## 6. Layout

### OBSERVED

- Header is `position: fixed`, height `80px`.
- Hero wrapper uses `text-center`, `items-center`, `mx-auto`. Headline, lead, and CTAs are **center-aligned**.
- Hero lead `max-width: 480px` (`max-w-[30rem]`).
- Pricing grid at 1440px: **3 columns** of about `373px`, gap `16px`, grid width `1152px`.
- Pricing grid at 390px: **1 column**, track `340px`, gap `16px`.
- A separate feature grid uses `grid-cols-2` and `sm:grid-cols-4` with gap `40px 64px` at desktop on the sampled node. That is not the pricing grid.
- Page narrative order: hero, feature blocks with embedded visuals, capability content, pricing, FAQ, footer CTA.

### INFERRED

- A single max-width for every section was not extracted. Only the hero lead (`480px`) and pricing grid (`1152px`) were measured.
- Product mockups are not constrained to the `480px` text column. Exact mockup widths were not recorded.

---

## 7. Radius System

| Token | OBSERVED value | Use |
|-------|----------------|-----|
| `--radius-pill` | `9999px` | Buttons, chips, menu control, glass pills |
| `--radius-card` | `28px` | Pricing tiers, strong glass wrappers (`rounded-[28px]`) |

Menu icon ticks are `1.6px` tall bars with pill radius. FAQ rows have `border-radius: 0`.

**INFERRED:** Marketing controls are pills or `28px`. That does not mean the product mockups never use other radii; those were not catalogued.

---

## 8. Shadow / Depth System

### Light model

**OBSERVED:** Controls repeat a **1px inset highlight** on the top edge plus a **downward** outer shadow (positive Y). Glass also uses `backdrop-filter`.

**INFERRED:** The light reads as coming from above. Surfaces look slightly raised or glass-covered, not pressed into the page.

### Why this is not traditional neumorphism

| Topic | Explanation |
|-------|-------------|
| Why not neumorphic | Neumorphism uses dual inset and outset shadows on one mid-gray field so a control looks extruded from the same material. This page uses a light gray page, white glass fills, a dark solid CTA, and bordered `28px` cards. |
| What can look similar | Soft outer shadows and rounded pills can read as “soft UI.” A white inset highlight can resemble a top light without a paired dark inset. |
| Glass / soft elevation vs neumorphism | Depth here is translucent fill + measured blur/saturate + 1px border + inset rim + soft outer shadow. Neumorphism is same-tone background plus two opposing shadows, without this glass stack. |
| How to reproduce it | Use the stacks below. Do not add symmetric gray inset/outset shadows on `#F7F8FA`. |

**OBSERVED blur (do not substitute a generic 24px):**

- `.glass-control`: `backdrop-filter: blur(20px) saturate(1.5)`
- Pricing tier card: `backdrop-filter: blur(28px) saturate(1.6)`

A Tailwind utility `--tw-backdrop-blur: blur(24px)` exists in the stylesheet. It is **not** the computed filter on the sampled glass control or pricing card.

### Primary inverted CTA (header Download)

```css
background-color: rgb(14, 15, 18);
color: rgb(247, 248, 250);
border-radius: 9999px;
box-shadow:
  rgba(255, 255, 255, 0.16) 0px 1px 0px 0px inset,
  rgba(15, 23, 42, 0.5) 0px 8px 20px -10px;
```

| Layer | Role |
|-------|------|
| Inset white 16%, 1px top | Top-edge catch light on the dark button |
| Outer `0 8px 20px -10px` at 50% | Soft lift under the control |

Hover does **not** change this shadow. See Section 10.

### Glass control

```css
background-color: rgba(255, 255, 255, 0.66);
border: 1px solid rgba(15, 23, 42, 0.09);
backdrop-filter: blur(20px) saturate(1.5);
box-shadow:
  rgba(255, 255, 255, 0.9) 0px 1px 0px 0px inset,
  rgba(15, 23, 42, 0.05) 0px 1px 2px 0px;
border-radius: 9999px;
```

| Layer | Role |
|-------|------|
| Inset white 90%, 1px | Glass rim |
| Outer 5%, `0 1px 2px` | Slight separation from the page |
| Blur 20px + saturate 1.5 | Frosted fill |

### Strong glass panel

Computed shadow was truncated in the first pass and **not fully re-sampled** in validation. Recorded layers:

```css
box-shadow:
  rgb(255, 255, 255) 0px 1px 0px 0px inset,
  rgba(30, 45, 80, 0.4) 0px 32px 80px -32px,
  rgba(15, 23, 42, 0.06) 0px 2px 6px 0px;
border-radius: 28px;
```

Treat the third layer as observed but possibly incomplete if the live rule has more stops.

### Pricing card

```css
border: 1px solid rgba(15, 23, 42, 0.08);
border-radius: 28px;
padding: 32px;
backdrop-filter: blur(28px) saturate(1.6);
box-shadow:
  rgba(255, 255, 255, 0.95) 0px 1px 0px 0px inset,
  rgba(15, 23, 42, 0.28) 0px 24px 60px -28px,
  rgba(15, 23, 42, 0.04) 0px 2px 4px 0px;
```

| Layer | Role |
|-------|------|
| 1px border at 8% | Edge on the light page |
| Inset white 95% | Top highlight |
| `0 24px 60px -28px` at 28% | Card lift |
| `0 2px 4px` at 4% | Near contact shadow |
| Blur 28px + saturate 1.6 | Frosted card fill |

---

## 9. Components

Visual specification only. No marketing copy.

### 9.1 Global navigation

| Property | OBSERVED |
|----------|----------|
| Position | `fixed`; height `80px` |
| Desktop 1440px | Logo link, “Book a demo”, header Download (`display: flex`) |
| Header Download | `14px` / `500`, height `40px`, padding `0 16px`, fill `#0E0F12`, primary shadow; transition `opacity 0.2s` |
| Mobile 390px | Menu button visible (`6px 12px`, `14px` / `500`); “Book a demo” `display: none`; “Book a call” visible; header Download `display: none` |

**INFERRED:** Breakpoints between 390px and 1440px were not mapped. Expect show/hide of demo, call, and download rather than a measured intermediate layout.

### 9.2 Hero

| Property | OBSERVED |
|----------|----------|
| Alignment | Centered |
| Eyebrow | Glass chip, `13px` / `400`, padding `0 16px`, margin-bottom `36px`, `hero-rise` delay `0.05s` |
| H1 | Section 4 scale; `hero-rise` delay `0.16s` |
| Lead | `17px`, `#686D78`, max-width `480px`, margin-top `28px` |
| CTA row | Glass control at `52px` height plus inverted Download pill |

### 9.3 Glass control

| Property | OBSERVED |
|----------|----------|
| Fill | `rgba(255,255,255,0.66)`; hover ~`0.898` |
| Border | `1px` at `0.09`; hover ~`0.14` |
| Backdrop | `blur(20px) saturate(1.5)` |
| Shadow | Section 8 glass stack |
| Radius | `9999px` on pills; `28px` when used as a panel |
| Transition | `background-color 0.2s, border-color 0.2s` |

### 9.4 Strong glass wrapper

`28px` radius and the strong shadow stack in Section 8. Used to frame large mockups. Blur on this specific class was not re-measured in the validation pass.

### 9.5 Numbered feature list

**OBSERVED:** Feature titles use H3 at `34px` / `500`. A two-digit index appears beside titles in the DOM.

**INFERRED:** Desktop row vs mobile stack for the 01–05 list was not measured as a grid. Do not assume column counts.

### 9.6 Product vignettes

Dark window chrome: background `#1e1e1e`, accent `#0a84ff`. Mono font appears in code/file rows. Exact type sizes inside mockups were not catalogued. Not required to clone for a marketing shell.

### 9.7 Use-case sections

**INFERRED:** Full-width visuals with captions. Vertical gaps between industry blocks were not measured.

### 9.8 Pricing

| Property | OBSERVED |
|----------|----------|
| Grid 1440px | 3 columns, ~`373px`, gap `16px`, width `1152px` |
| Grid 390px | 1 column, track `340px`, gap `16px` |
| Card | radius `28px`, padding `32px`, Section 8 card shadow, `1px` border at `0.08`, `blur(28px) saturate(1.6)` |
| Section H2 | `54px` / `500` at 1440px |
| Toggle | Monthly / Annual control is present. Segment metrics were not isolated. |
| Price numeral size | Not isolated |

### 9.9 FAQ

| Property | OBSERVED |
|----------|----------|
| Pattern | Expandable buttons (`aria-expanded`) under an H2 |
| Question row | `16px` / `400`, padding `24px 0`, radius `0` |
| Section H2 | `54px` / `500` at 1440px |

**INFERRED:** Expanded answer typography was not measured.

### 9.10 Footer CTA

**INFERRED:** Repeated display headline and a primary Download pill on the same `#F7F8FA` canvas. Footer padding and type size were not measured in the validation pass.

---

## 10. Interaction States

### OBSERVED

| State | Behavior |
|-------|----------|
| Header Download default | Section 8 primary shadow; `transform: none`; `opacity: 1` |
| Header Download hover | `opacity: 0.86`; shadow unchanged; transition `opacity 0.2s` |
| Glass default | Fill `0.66`, border alpha `0.09` |
| Glass hover | Fill ~`0.898`, border alpha ~`0.14`; transition `background-color` and `border-color` over `0.2s` |
| Focus color | `rgb(59, 130, 246)` via `--ring` |

### INFERRED / not measured

| State | Status |
|-------|--------|
| `:active` press | No large scale-down was seen on the sampled controls. Press offset was not measured. |
| Disabled | Not inspected |
| Focus ring geometry | Color only. Width and offset unknown. |

---

## 11. Motion

### OBSERVED

| Name | Duration | Easing | Delay |
|------|----------|--------|-------|
| `hero-rise` on eyebrow | `1.1s` | `cubic-bezier(0.22, 1, 0.36, 1)` | `0.05s`, fill mode `both` |
| `hero-rise` on H1 | `1.1s` | `cubic-bezier(0.22, 1, 0.36, 1)` | `0.16s`, fill mode `both` |
| Glass color | `0.2s` | not separately named beyond the property list | — |
| Header Download opacity | `0.2s` | not separately named | — |

Utility classes elsewhere use `150ms`–`500ms` and `ease-out` on opacity/transform. Those durations were read from class names, not from every animated node’s computed `transition`.

```css
/* eyebrow */
animation: 1.1s cubic-bezier(0.22, 1, 0.36, 1) 0.05s both hero-rise;
/* H1 */
animation: 1.1s cubic-bezier(0.22, 1, 0.36, 1) 0.16s both hero-rise;
```

Keyframe contents of `hero-rise` (from/to transform) were **not** extracted.

### INFERRED

- Section scroll reveals are suggested by animation class names. Triggers, offsets, and stagger lists were **not** observed reliably. Do not invent a scroll system from this spec.
- Prefer the measured hero timing for the hero only. Do not apply `1.1s` to every control.

---

## 12. Responsive Behavior

### OBSERVED (1440×900 vs 390×844)

| Element | Desktop 1440px | Mobile 390px |
|---------|----------------|--------------|
| H1 | `76px`, tracking `-2.66px` | `40px`, tracking `-1.4px` |
| Header | Space logo, Book a demo, Download visible | Menu + Book a call visible; Book a demo and header Download `display: none` |
| Header inset | `40px` (`lg:px-10`) | not remeasured on the header row; section sample `16px` |
| Pricing | 3 columns, `1152px` grid, `16px` gap | 1 column, `340px` track, `16px` gap |
| Hero alignment | Centered | Centered (class unchanged; not re-screenshotted) |

### Breakpoints

**OBSERVED:** H1 uses a `sm:` clamp. Feature icon grid uses `sm:grid-cols-4` and `lg:` gap utilities.

**Not observed:** Exact pixel widths for `sm` and `lg` were not read from the built CSS in the validation pass. Do not assume `768px` or `1024px` as facts. Tailwind defaults are a hypothesis only.

### Interpolation

**Safe:** H1 size between the measured `40px` and `76px` anchors using the documented clamp.

**Not safe without a decision:** Nav item visibility between `390px` and `1440px`. Pricing column count between those widths (only the two anchors were measured).

---

## 13. Design Tokens

Use these names in implementation. Values below are **OBSERVED** unless the comment says otherwise. Do not add neumorphic dual shadows.

```css
:root {
  /* Color — marketing */
  --color-page: #f7f8fa;
  --color-ink: #0e0f12;
  --color-ink-on-primary: #f7f8fa;
  --color-muted: #686d78;
  --color-glass-fill: rgba(255, 255, 255, 0.66);
  --color-glass-fill-hover: rgba(255, 255, 255, 0.898);
  --color-glass-border: rgba(15, 23, 42, 0.09);
  --color-glass-border-hover: rgba(15, 23, 42, 0.14);
  --color-card-border: rgba(15, 23, 42, 0.08);
  --color-focus-ring: rgb(59, 130, 246);

  /* Color — product chrome (mockups only) */
  --color-chrome-window: #1e1e1e;
  --color-chrome-accent: #0a84ff;
  --color-chrome-destructive: #d94545;

  /* Typography */
  --font-sans: "Google Sans", -apple-system, BlinkMacSystemFont, "Segoe UI",
    Roboto, Helvetica, Arial, sans-serif;
  --font-mono: "Google Sans Code", ui-monospace, SFMono-Regular, Menlo,
    Consolas, monospace;

  --text-display-max: 76px;
  --text-display-min: 40px;
  --text-h2-lg: 60px;
  --text-h2-md: 54px;
  --text-h3: 34px;
  --text-body: 16px;
  --text-body-lead: 17px;
  --text-control: 14px;
  --text-chip: 13px;

  --leading-display: 1.02;
  --leading-h3: 1.25;
  --leading-body: 1.5;
  --leading-lead: 1.625;

  --tracking-display: -0.035em;

  /* Spacing — recurring measured values */
  --space-4: 16px;
  --space-7: 28px;
  --space-8: 32px;
  --space-10: 40px;
  --space-header: 80px;

  /* Component spacing — measured, not a full scale */
  --space-faq-block: 24px;
  --space-chip-block: 36px;
  --size-control-header: 40px;
  --size-control-hero: 52px;

  --content-max-lead: 30rem;
  --content-pricing-grid: 1152px;

  /* Layout */
  --header-height: 80px;
  --layout-pad-mobile: 16px;
  --layout-pad-header-lg: 40px;
  --layout-pricing-gap: 16px;

  /* Radius */
  --radius-pill: 9999px;
  --radius-card: 28px;

  /* Shadows */
  --shadow-control:
    rgba(255, 255, 255, 0.9) 0px 1px 0px 0px inset,
    rgba(15, 23, 42, 0.05) 0px 1px 2px 0px;

  --shadow-primary:
    rgba(255, 255, 255, 0.16) 0px 1px 0px 0px inset,
    rgba(15, 23, 42, 0.5) 0px 8px 20px -10px;

  --shadow-card:
    rgba(255, 255, 255, 0.95) 0px 1px 0px 0px inset,
    rgba(15, 23, 42, 0.28) 0px 24px 60px -28px,
    rgba(15, 23, 42, 0.04) 0px 2px 4px 0px;

  --shadow-strong:
    rgb(255, 255, 255) 0px 1px 0px 0px inset,
    rgba(30, 45, 80, 0.4) 0px 32px 80px -32px,
    rgba(15, 23, 42, 0.06) 0px 2px 6px 0px;

  /* Glass */
  --blur-glass-control: 20px;
  --blur-glass-card: 28px;
  --saturate-glass-control: 1.5;
  --saturate-glass-card: 1.6;
  --border-width-hairline: 1px;

  /* Motion */
  --duration-enter-hero: 1.1s;
  --ease-enter-hero: cubic-bezier(0.22, 1, 0.36, 1);
  --delay-enter-hero-chip: 0.05s;
  --delay-enter-hero-h1: 0.16s;
  --duration-ui: 200ms;
  --opacity-primary-hover: 0.86;
}
```

### Usage

- `--shadow-control` + `--blur-glass-control` + `--color-glass-fill`: pills and secondary glass.
- `--shadow-primary`: inverted Download CTA only. Hover changes opacity, not the shadow.
- `--shadow-card` + `--blur-glass-card` + `--color-card-border`: pricing tiers. Padding `--space-8` (`32px`).
- `--shadow-strong`: large mockup frames. Re-measure if implementing; the stack may be incomplete.
- `--color-muted` is marketing copy. Do not substitute the `150 156 168` triplet for it on the light page.

---

## Confidence and remaining uncertainties

| Area | Confidence | Why |
|------|------------|-----|
| Colors | High | Body, ink, muted, glass, CTA, and hover fills were computed. |
| Typography | High | Families and H1/H2/H3/lead sizes were computed. Nav label line-heights are partial. |
| Spacing | Medium–high | Recurring values above were computed. A full spacing scale was not proven. |
| Layout | Medium | Hero, header, and pricing grid were measured. Global section max-width and vertical padding were not. |
| Depth | High | Control and pricing blur, borders, and shadows were computed. Strong-glass shadow may be truncated. |
| Components | Medium–high | Nav, hero, glass, pricing, and FAQ rows were measured. Mockup internals and footer metrics were not. |
| Motion | Medium | Hero delays and CTA/glass transitions were computed. Keyframe bodies and scroll behavior were not. |
| Responsive | Medium–high | 390px and 1440px anchors were measured. Widths between them were not. |

### Still uncertain (do not invent)

- `hero-rise` keyframe from/to values.
- Scroll-linked section animation triggers and offsets.
- FAQ answer type when expanded.
- Nav and pricing layout between 390px and 1440px.
- Exact `sm` / `lg` pixel breakpoints in the built CSS.
- Section vertical padding.
- Focus ring width and offset.
- Price numeral font size.
- Footer padding and footer headline size.
- Strong-glass `backdrop-filter` (not re-sampled).
- Use-case section gaps.

---

## Consistency

This file is the visual source of truth for Space-derived UI. New colors, radii, and shadows must map to Section 13 or be added here as new observed tokens. Do not introduce neumorphic dual shadows.
