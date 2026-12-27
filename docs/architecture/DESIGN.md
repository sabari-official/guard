# Guardian AI — Design System Specification ("Machined Airlock")

> **Superseded (2026-12-14).** The shipped visual system is "The Watch Ledger", documented in the
> repository root `DESIGN.md` and implemented in `apps/desktop/src/styles/global.css`. Token names,
> substrate values, and accent semantics below no longer match the app; keep this file only as
> historical context for the original metaphor.

**Version:** 1.0.0  
**Surface Mode:** `Operate` (Keyboard-first solo developer control plane)  
**Metaphor:** Precision Aviation Flight-Data Recorder & Safety Airlock

---

## 1. Visual Philosophy & Atmosphere

Guardian AI is not a chatbox or a generic SaaS monitoring wall. Its primary truth is **cryptographically verified isolation before host mutation**:

1. **Left / Probe:** Unverified host observations and telemetry.
2. **Center / Airlock:** Isolated Docker sandbox verification and rule-bounded AI triage.
3. **Right / Hash Gate:** Explicit human approval bound to an exact SHA-256 diff hash and Git recovery point.

The interface stays **calm at idle** (no continuous pulsing/bouncing indicators) and directs human focus solely through restrained **Signal Amber (`#E89B3C`)** punctuation when a repair awaits approval or a safety guard engages.

---

## 2. Theme Modes (3 Cohesive Substrates)

### 2.1 Obsidian Airlock (Default Dark — `data-theme="dark"`)
- `--bg-chassis: #0b0d11` — Titlebar, status bar, recessed diff & code trays.
- `--bg-rail: #101318` — Left mode navigation rail & project switcher.
- `--bg-canvas: #14161b` — Primary workbench ground (never pure `#000000`).
- `--bg-plate: #191d24` — Elevated action surfaces & Airlock plates.
- `--bg-overlay: #20252e` — Command Palette (`Ctrl+K`) and inspector drawers.
- `--border-hairline: #282e3a` — 1px structural matrix dividers.
- `--border-control: #646d80` — Interactive control edges (**3.48:1** contrast vs `#14161b`, WCAG 1.4.11 compliant).
- `--text-primary: #f0eee9` (**16.04:1** AAA), `--text-secondary: #a8aebc` (**7.91:1** AAA), `--text-muted: #7f8696` (**4.96:1** AA).
- `--accent: #e89b3c` (**8.13:1** on dark; `#110e09` ink **8.42:1**) — **Human authority only**: primary CTAs, active nav, `awaiting_approval`, `:focus-visible`.
- `--mint-fg: #4fd1a5` on `#0e1c17` (**9.19:1**) — Verified sandbox proof, healthy engine, `₹0` free guard.
- `--iris-fg: #c4a8ff` on `#1b1729` (**8.65:1**) — AI-derived hypothesis & orchestration telemetry.
- `--danger-fg: #f47068` on `#241314` (**6.25:1**) — Blocked protected files, failed tests, rollback actions.

### 2.2 Daylight Blueprint (`data-theme="daylight"`)
- `--bg-canvas: #f3f2ee` (matte drafting paper), `--bg-plate: #ffffff`, `--bg-chassis: #eae8e2`, `--bg-rail: #e4e2db`.
- `--text-primary: #14161b` (**16.16:1** AAA), `--text-secondary: #4b5260` (**7.85:1** AAA), `--accent: #9c4a0e` (**6.18:1** on `#ffffff`, `#ffffff` ink).

### 2.3 High Contrast WCAG AAA (`data-theme="high-contrast"`, `Alt+T` cycler)
- `#000000` background, `#ffffff` primary text/2px borders, `#ffff00` focus/warning, `#9bff9b` ok, `#ff9999` danger.

---

## 3. Offline Self-Hosted Typography (`default-src 'self'` CSP Safe)

Bundled offline via `@fontsource/*` (zero CDN network requests, consistent across Windows 10 and 11):

- **Display / View Titles (`--font-display`):** `Archivo` (`600`, `700`; tracking `-0.025em`; leading `1.18`).
- **UI Body & Controls (`--font-sans`):** `Geist Sans` (`400`, `500`, `600`; `13.5px` base; `1.48` leading; `65ch–72ch` prose cap).
- **Telemetry, Code, Diffs & Keycaps (`--font-mono`):** `JetBrains Mono` with mandatory `font-variant-numeric: tabular-nums zero;`.
- **Fixed Desktop Scale (`1.15` ratio):** View `h1/h2` `24px`, Section `16px`, Body `13.5px`, Diff/Code `12.5px`, Micro labels `11px`.

---

## 4. Surface Geometry & Hardware Rules

- **Hairline Structural Matrix:** Lists and operational grids use crisp `1px` dividers (`gap: 1px` or hairline borders) instead of wrapping every row in nested bordered cards.
- **Double-Bezel Chassis (Reserved Exclusively for High-Stakes Surfaces):** Only the **Hash-Bound Approval Airlock**, **5-Node Flight Recorder**, and **Command Palette** use a recessed outer tray (`#0b0d11`) + `4px` gap + machined inner plate (`#191d24`, specular top edge `inset 0 1px 0 rgba(255,255,255,0.06)`).
- **Radius Scale:** `2px` pips/keycaps · `6px` buttons/inputs/tabs · `10px` execution blocks · `14px` Airlock chassis & palette.
- **Browser Surfaces:** Custom themed `::selection`, `caret-color`, thin dark/light scrollbars, and visible `2px` `:focus-visible` outlines.

---

## 5. Motion & Interaction Guardrails

- **Curves:** `--ease-snap: cubic-bezier(0.2, 0.8, 0.2, 1)` (`140ms`), `--ease-drawer: cubic-bezier(0.32, 0.72, 0, 1)` (`220ms`), `--ease-tactile: cubic-bezier(0.34, 1.56, 0.64, 1)` (`240ms`).
- **GPU-Only:** Animate strictly `transform` and `opacity` (e.g., `MeterBar` uses `transform: scaleX(...)`, never `width`).
- **State-Truth Only:** Zero infinite idle pulses/bounces; vector trace animation runs *only* while an AI or Docker job is actively executing.
- **Reduced Motion (`Alt+M` / OS preference):** Collapses all transitions/animations cleanly without breaking state clarity.

---

## 6. Explicit Anti-Patterns (Banned)

- No `border-left` / `border-right` stripes `> 1px` on cards, callouts, or `<pre>` blocks.
- No kicker/eyebrow labels parked above section headings.
- No `feTurbulence` SVG noise filters or generic AI purple/cyan glows.
- No `backdrop-filter` blur on scrollable containers.
- No emoji or decorative icons inside labels/badges; use uniform 1.5px stroke SVG geometry.
