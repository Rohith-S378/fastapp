---
name: "MAATRA - Premium Patient Experience"
description: "A calm, zero-text, zero-numeral pictographic healthcare design system for elderly and non-literate patients on mobile portrait screens."
---

## Overview

MAATRA is a minimal, elegant, elderly-friendly medication management interface designed for both literate and non-literate patients. Every important label is paired with a clear medical pictogram, consistent color-shape coding, and spoken audio assistance—never relying on reading alone, and never removing helpful text labels.

### Dual-Accessibility Rules (Do's and Don'ts)
- **DO** pair every important action, medication instruction, and status with both a simple, large, readable sans-serif label and a recognizable pictogram plus audio option.
- **DO** maintain one continuous vertically scrollable page with zero navigation bars, tabs, or sidebars.
- **DO** use large touch targets and comfortable typography for elderly users.
- **DON'T** rely on text alone or color alone to communicate medication instructions or status.
- **DON'T** use childish cartoon illustrations, tiny text, or complex medical jargon.

## Colors

The palette pairs a crisp mineral off-white canvas (`#F7F9F8`) and pure white cards (`#FFFFFF`) with deep botanical teal-emerald (`#245C4F`), soft mint-sage (`#DDEBE5` / `#83B7A3`), warm amber (`#E6A23C`), and muted coral-red (`#C65B55`) for clear, calm, accessible hierarchy.

- **Primary (`#245C4F`):** Anchors primary confirmation actions, MAATRA emblem, and active medical icons.
- **Secondary (`#DDEBE5`) & Accent (`#83B7A3`):** Soft botanical containers, active selection highlights, and soothing audio wave states.
- **Warning (`#E6A23C`):** Pending dose highlights, morning/daylight accents, and repeat alerts.
- **Danger (`#C65B55`):** Reserved strictly for safety warnings and stop-hand alerts.
- **Background (`#F7F9F8`) & Card Surface (`#FFFFFF`):** Clean, glare-free healthcare backdrop with crisp white cards.

```yaml
colors:
  portal-bg: "#F7F9F8"
  portal-primary: "#245C4F"
  portal-secondary: "#DDEBE5"
  portal-accent: "#83B7A3"
  portal-warning: "#E6A23C"
  portal-danger: "#C65B55"
  portal-ink: "#24332F"
  sunrise-bg: "#FDF4E7"
  sunrise-accent: "#E6A23C"
  daylight-bg: "#FEF8E6"
  daylight-accent: "#D49B38"
  night-bg: "#232B42"
  night-lavender: "#C6C0E8"
  cool-grey: "#8A9693"
  light:
    primary: "#245C4F"
    on-primary: "#FFFFFF"
    primary-container: "#245C4F"
    on-primary-container: "#DDEBE5"
    secondary: "#4D7C6E"
    on-secondary: "#FFFFFF"
    secondary-container: "#DDEBE5"
    on-secondary-container: "#24332F"
    tertiary: "#8A5A00"
    on-tertiary: "#FFFFFF"
    tertiary-container: "#FDF1DC"
    on-tertiary-container: "#5C3B00"
    error: "#C65B55"
    on-error: "#111111"
    error-container: "#FCE8E6"
    on-error-container: "#7A2824"
    background: "#F7F9F8"
    on-background: "#24332F"
    surface: "#F7F9F8"
    surface-dim: "#E4ECE9"
    surface-bright: "#FFFFFF"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F1F5F3"
    surface-container: "#EBF1EE"
    surface-container-high: "#E2EAE6"
    surface-container-highest: "#D8E2DD"
    on-surface: "#24332F"
    surface-variant: "#DDEBE5"
    on-surface-variant: "#4A5B56"
    outline: "#6D7A76"
    outline-variant: "#C9D6D1"
    inverse-surface: "#24332F"
    inverse-on-surface: "#F7F9F8"
    inverse-primary: "#83B7A3"
  dark:
    primary: "#83B7A3"
    on-primary: "#0E3129"
    primary-container: "#245C4F"
    on-primary-container: "#DDEBE5"
    secondary: "#A6CFC0"
    on-secondary: "#13352C"
    secondary-container: "#24473E"
    on-secondary-container: "#DDEBE5"
    tertiary: "#F3BE68"
    on-tertiary: "#422A00"
    tertiary-container: "#614000"
    on-tertiary-container: "#FDF1DC"
    error: "#F29B96"
    on-error: "#5C1B18"
    error-container: "#8C332E"
    on-error-container: "#FCE8E6"
    background: "#131816"
    on-background: "#E8EEEC"
    surface: "#131816"
    surface-dim: "#131816"
    surface-bright: "#2C3532"
    surface-container-lowest: "#0E1211"
    surface-container-low: "#1A211F"
    surface-container: "#202825"
    surface-container-high: "#2A3330"
    surface-container-highest: "#35403C"
    on-surface: "#E8EEEC"
    surface-variant: "#35403C"
    on-surface-variant: "#B8C7C2"
    outline: "#84948F"
    outline-variant: "#35403C"
    inverse-surface: "#E8EEEC"
    inverse-on-surface: "#24332F"
    inverse-primary: "#245C4F"
```

## Typography

Patient-facing screens contain zero text and zero numerals; all communication is visual and auditory. Typography tokens are defined solely for internal system documentation and component sticker sheets, using **Crimson Pro** for editorial headings, **Lato** for clean humanist body copy, and **Spline Sans Mono** for technical tokens.

```yaml
typography:
  display-lg:
    fontFamily: "Crimson Pro"
    fontSize: 40px
    fontWeight: 600
    lineHeight: 46px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Crimson Pro"
    fontSize: 32px
    fontWeight: 600
    lineHeight: 38px
    letterSpacing: -0.25px
  headline-lg:
    fontFamily: "Crimson Pro"
    fontSize: 28px
    fontWeight: 600
    lineHeight: 34px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Crimson Pro"
    fontSize: 22px
    fontWeight: 500
    lineHeight: 28px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Lato"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Lato"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 21px
    letterSpacing: 0.1px
  label-lg:
    fontFamily: "Lato"
    fontSize: 14px
    fontWeight: 700
    lineHeight: 20px
    letterSpacing: 0.2px
  label-sm:
    fontFamily: "Lato"
    fontSize: 12px
    fontWeight: 700
    lineHeight: 16px
    letterSpacing: 0.3px
  mono-sm:
    fontFamily: "Spline Sans Mono"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

Designed exclusively for mobile portrait viewports (`390x884`), the layout uses a single-column vertical flow with generous outer padding (`24px`) and three clear visual zones:
1. **Top Bar:** Minimal MAATRA emblem, large speaker audio control, and subtle offline status pictogram.
2. **Hero Zone:** A single dominant, generously padded medicine or state card centered in the viewport.
3. **Action & Daily Progress Zone:** Oversized circular confirmation/replay/undo controls anchored above a curved sun-to-moon daily progress arc.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 40px
  page-margin: 24px
```

## Elevation & Depth

Hierarchy relies on **tonal surface layering** (`surface` -> `surface-container-low` -> `surface-container-lowest`) paired with ultra-soft, restrained ambient shadows (`0 12px 32px -8px rgba(28, 28, 25, 0.06)`). Borders are avoided except as subtle 1px tonal hairlines (`outline-variant`) when needed for high-contrast separation on elderly-accessible touch targets.

## Shapes

Every surface, card, and control uses generous, organic corner radii to feel approachable and safe. Primary confirmation and audio controls are pure circles (`full`), while hero cards use deep rounded corners (`xl` / `32px`).

```yaml
rounded:
  sm: 8px
  DEFAULT: 18px
  md: 18px
  lg: 24px
  xl: 28px
  full: 9999px
```

## Motion & Micro-interaction

Motion is unhurried, organic, and reassuring. Touch feedback responds softly within `150ms` with gentle scale compression (`0.96`), while state transitions between cards ease smoothly over `320ms`. Audio wave bars pulse gently only while audio is actively playing, and all motion respects `prefers-reduced-motion`.

```yaml
motion:
  state-change:
    duration: 150ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 320ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 200ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

MAATRA has **no written patient-facing voice**. Every piece of information is conveyed through universal, culturally clear pictograms (sun, moon, bowl/plate for food, pill silhouettes, checkmark, stop hand, pharmacist silhouette, camera, QR pattern) paired with spoken audio prompts triggered by the speaker control.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
