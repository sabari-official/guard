# Guardian AI — Design System

**Surface mode:** Operate (keyboard-first desktop control instrument)
**Visual world:** The Watch Ledger. A field instrument for a developer who leaves it running all day.
**Dials:** ENERGY 1 / RHYTHM 2 / MOTION 1

## Direction

Guardian is an instrument, not a chatbot. The interface borrows from precision field equipment and an engineer's ledger: warm graphite surfaces, hairline rules, tabular data, a single signal color reserved for human authority. There are no gradients, glows, glass panels, or decorative pulses. Calm at idle; explicit at the moment a human decision is required.

The three spatial truths of the product map to the interface:

1. **Observe** — what the host reported (evidence, observations, incidents).
2. **Verify** — what the sandbox proved (verification runs, patch diffs).
3. **Approve** — what the human authorizes (hash-bound approval, recovery, versioning).

## Palette

Warm graphite neutrals, one signal accent, three semantic colors.

| Token | Dark (default) | Daylight |
|---|---|---|
| Canvas | `#1a1713` | `#f5f1e8` |
| Rail / chassis | `#16130f` / `#13110e` | `#e9e4da` / `#ede8df` |
| Plate / surface | `#211d18` | `#fbf8f1` |
| Ink primary | `#f5efe4` | `#17130f` |
| Ink secondary | `#c4b9a9` | `#4a4238` |
| Ink muted | `#948878` | `#6b6155` |
| Signal accent | `#ff5a2e` vermilion | `#b83a14` oxide |
| Healthy | `#9ad29a` sage | `#2f6b3a` |
| Caution | `#e8b451` ochre | `#8a5a0a` |
| Danger | `#f07f75` rose | `#a12a22` |
| AI / telemetry | `#79c9c2` petrol | `#1f6f6a` |

The accent belongs to human authority: primary actions, the active workspace, focus, and pending approval. It never becomes a page-wide treatment. Semantic colors are state only.

High contrast is a real third theme: black ground, white ink, yellow accent, 2px structural borders.

## Typography

- **Display:** Newsreader (serif). Page titles and large instrument readouts. Reason: the product is a record and a safety instrument; an editorial serif gives it archival authority and separates it from the generic grotesk developer console.
- **UI:** IBM Plex Sans. Reason: engineered for technical interfaces, humanist enough to read all day, distinct from the default Inter/Geist stack.
- **Data:** IBM Plex Mono. Hashes, ports, timestamps, counts, code. Always tabular numerals.

Scale: page title 30–34px, section title 22px, card title 15px, body 14px, data 12.5px, micro-label 10.5px uppercase with 0.08em tracking.

## Geometry

- Radius: 2px tags, 4px controls, 6px plates, 8px airlock chassis and command palette.
- Borders: 1px hairlines. 2px only in high contrast and focus.
- Spacing scale: 4, 8, 12, 16, 24, 32, 48.
- Workbench: 248px context rail that collapses to a 60px icon rail, plus a fluid main column. Main content max 1400px with 32–36px gutters. Inspector is a 400px right drawer, fixed overlay below 1180px.
- Cards are flat plates separated by hairline rules, not floating rounded boxes. Shadows are reserved for the command palette and the inspector, because they must sit above the workbench.
- Lists are ledger rows with hairline separators, not grids of identical tiles.

## Motion

Hover, focus, and state changes only. 120–180ms, `cubic-bezier(0.2, 0.8, 0.2, 1)`. No endless pulses. The only running animation is a spinner while a job is actively executing. Reduced motion collapses all transitions.

## Voice

Plain, specific, operational. Name the thing and the consequence. No em dashes, no marketing adjectives, no fake numbers. Empty states explain why the space is empty and the one action that fills it. Errors name what failed and what to do next.

## Bans

- No blue-to-purple gradients, neon glows, radial orbs, or mesh backgrounds.
- No glassmorphism. The palette is solid; elevation is a border and a shadow.
- No pill-shaped everything. Radius carries hierarchy.
- No decorative status dots, pulses, or colored left stripes. A stripe is allowed only when it marks real selection or state.
- No eyebrow badges above headings. No emoji in UI copy.
- No invented metrics, testimonials, or trust claims.
- No icon library look for its own sake. Icons are drawn as simple 1.5px geometry relevant to the action.
