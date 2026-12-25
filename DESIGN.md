# DESIGN.md — Relay

## Product Snapshot

- **Product**: Relay, a hotel operations and guest-support console (bookings, payments, SLA-bound tickets, diagnostics in lab mode).
- **Primary job**: See what needs attention now — today's stays, payment health and tickets at risk of breaching SLA — then open the record.
- **Audience**: Front-desk and support operators on wide desktop screens, occasionally checking on a phone; synthetic data only.
- **Brand words**: signal, steady, legible, operational, unhurried.

## Archetype & Principles

- **Archetype**: Technical.
- **Principles** (falsifiable):
  1. SLA risk is on the first screen: overview shows open-ticket SLA counts and an urgency-ranked queue above the charts.
  2. Every count is a door: Support desk counts and Tickets chips link to `/tickets?sla=<state>` and use the same totals.
  3. Pine means action; amber and red mean time risk. No blue/indigo/violet, including chart series.
  4. Instruments, not decoration: mono for refs/timestamps/labels, Archivo for headings and values, IBM Plex Sans for body.
  5. Works without JS; JS is limited to charts, dialogs, confirms and evidence pinning.

## Tokens

```css
:root {
  /* surfaces & ink */
  --paper: #edf1ec;         /* page background, cool sage tint */
  --surface: #fbfdfa;       /* panels, inputs */
  --surface-2: #f4f8f3;     /* tinted strips, table heads */
  --ink: #14201b;           /* primary text */
  --ink-2: #33443c;         /* strong secondary text */
  --muted: #55665e;         /* secondary text — 5.3:1 on --paper */
  --line: #d2ddd4;          /* borders, dividers */
  --line-soft: #e3eae3;     /* inner hairlines */

  /* brand */
  --rail: #0e231c;          /* sidebar */
  --rail-2: #16352b;        /* sidebar hover / active */
  --pine: #17594a;          /* THE action/active colour */
  --pine-strong: #0f4438;   /* hover/pressed */
  --pine-soft: #dcefe6;     /* selected tints */

  /* signals */
  --good: #1b6b4c;  --good-bg: #dcefe4;
  --warn: #8a5507;  --warn-bg: #fbeccd;
  --bad: #a32a21;   --bad-bg: #f9e2dd;
  --info: #1f5e6b;  --info-bg: #dcecef;

  /* data */
  --series-booked: #1c7a5e;
  --series-departures: #b9772a;
  --chart-grid: #dfe7df;
  --chart-marker: #8fa69b;
  --slice0: #1c7a5e; --slice1: #7fb8a2; --slice2: #d9a24a; --slice3: #c3cfc5;
  --amber: #efb65e;         /* active-nav tick, focus ring on dark */

  /* type */
  --font-display: "Archivo", "Segoe UI", system-ui, sans-serif;
  --font-body: "IBM Plex Sans", "Segoe UI", system-ui, sans-serif;
  --font-mono: "IBM Plex Mono", "Cascadia Mono", Consolas, monospace;
  --text-micro: 0.6875rem;  /* 11px, mono labels */
  --text-sm: 0.78125rem;    /* 12.5px */
  --text-body: 0.875rem;    /* 14px */
  --text-h2: 1.0625rem;     /* 17px */
  --text-h1: clamp(1.5rem, 1.35rem + 0.7vw, 2rem);
  --text-metric: clamp(1.625rem, 1.3rem + 1.1vw, 2.125rem);

  /* space & shape */
  --gap: 20px;
  --rail-w: 236px;
  --radius: 12px;           /* panels, dialogs */
  --radius-ctl: 8px;        /* controls, nav links, chips */
  --radius-chip: 5px;       /* badges */
  --shadow-1: 0 1px 2px rgb(15 35 28 / 5%);
  --shadow-2: 0 12px 32px rgb(10 28 22 / 16%);
  --dur: 140ms;
  --ease: cubic-bezier(0.2, 0, 0, 1);
}
```

## Typography

- **Pairing**: Archivo (headings, KPI values, brand) + IBM Plex Sans (body, controls) + IBM Plex Mono (references, timestamps, table heads, nav groups, units). Loaded via `<link>` in `desk.html`; system fallbacks everywhere.
- **Line length**: description copy ≤ 70ch; table cells wrap at `min-width: 190px`.
- **Weights used**: Archivo 600/700; IBM Plex Sans 400/500/600; IBM Plex Mono 400/500/600.
- **Numbers**: `font-variant-numeric: tabular-nums` on `body`; KPI values never wrap mid-number.

## Component Conventions

- **Buttons**: primary = `--pine` fill, white text, 8px radius, 38–40px min-height; hover `--pine-strong`; active `translateY(1px)`; `.cancel` = `--bad`; `.escalate` = dark rust `#8f3a2a`; secondary = surface + `--line` border; quiet/text = transparent.
- **Fields**: surface background, 1px `--line` border (darker `#bccbc0` on hover), 8px radius, 40px height; focus-visible = 2px `--pine` outline, 2px offset.
- **Panels**: `--surface`, 1px `--line`, 12px radius, `--shadow-1`. `.bar` headers carry title + optional muted note; `.facts` is a hairline-separated strip of label/value pairs.
- **KPI strip**: one joined panel (`.stats`) divided by hairlines; each cell keeps its label, value, unit and sparkline.
- **Support desk board**: panel header, a hairline-divided strip of five state counts (Open / Breached / At risk / On track / SLA met) that are links, then the urgency-ranked ticket table.
- **SLA filters**: `.sla-strip` inside the Tickets panel — current chip = pine fill + white text; counts are mono figures.
- **SLA tracks**: `.sla-track` 8px tall bar, fill width = percent used, colour by state (`on_track` pine, `at_risk` amber, `breached` red, `met` deep pine).
- **Badges**: 5px radius tinted chips with a 6px status dot; P1 red, P2 rust, P3 teal, P4 neutral; SLA states use good/warn/bad tokens.
- **States**: every interactive element has hover, focus-visible, active and disabled treatments; `aria-current="page"` for active nav, queue tabs, and SLA chips.
- **Icons**: inline 24px SVG sprite in `ui.html`, 1.75 stroke, `currentColor`.

## Motion

- Motion is feedback only: 140ms `cubic-bezier(0.2, 0, 0, 1)` on background, border and colour. No entrance animations. All transitions removed under `prefers-reduced-motion: reduce`.

## Don'ts (this project specifically)

- No blue/indigo/violet primary, links, badges or chart series.
- No gradient text, glow shadows, grain overlays or blurred blobs.
- No pure `#fff`/`#000` surfaces or text; use the tinted tokens.
- No invented metrics or sample copy — every number comes from the database.
- No second accent used decoratively: amber/red are reserved for signals (SLA risk, failures, cancellations).
- No layout that hides the SLA queue behind JS.

---

<!-- Verification: run the skill's slop detector on changed files before done:
     node "C:\Users\Asus\.agents\skills\frontend-taste\scripts\slop-detector.mjs" <changed-files>  -->
