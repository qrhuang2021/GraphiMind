# GraphiMind UI Design Guide

This is the only design-system document for GraphiMind. Read it before changing frontend UI.

## Product Feel

- GraphiMind is a local research/demo workbench for creating infographic design workspaces.
- The first screen should be the usable tool itself, not a landing page, onboarding splash, or marketing hero.
- The interface should feel calm, compact, editable, and work-focused.
- Favor desktop-app clarity: visible regions, predictable controls, restrained surfaces, and dense but readable information.

## Visual Direction

- Use a light, quiet palette anchored in slate, white, and low-saturation sky/blue.
- Prefer pale fills, fine borders, compact spacing, and subtle shadows only when separation is needed.
- Keep the visual weight low so generated content, chat output, and canvas work remain the focus.
- Avoid dark mode, neon, glassmorphism, decorative gradients, bokeh/orb backgrounds, oversized illustrations, and marketing-style composition.
- Avoid one-note purple/indigo themes and saturated blue/orange CTA fills.

## Layout

- Build the app as a stable work surface, not a content page.
- Use explicit grid or flex tracks so panels, toolbars, status bars, and canvas areas do not jump when content changes.
- Keep common workbench regions visible together on desktop where possible.
- Use compact gaps such as `gap-1.5`, `gap-2`, `gap-2.5`, and `gap-3`.
- Use `min-w-0`, `truncate`, fixed icon-button sizes, and stable panel heights to prevent overflow.
- Do not put UI cards inside other cards. Use panels for persistent regions and small cards only for repeated items or compact result blocks.

## Color

- Page/background: `bg-slate-100`.
- Panels and surfaces: `bg-white`, `bg-slate-50`, `border-slate-200`.
- Primary quiet action: `border border-sky-200 bg-sky-100 text-sky-800 hover:bg-sky-200`.
- Secondary action: `border border-slate-200 bg-white text-slate-700 hover:bg-slate-50`.
- Selected state: `border-sky-200 bg-sky-50 text-slate-800 ring-1 ring-sky-100`.
- Success: `border-emerald-200 bg-emerald-50 text-emerald-700`.
- Warning: `border-amber-200 bg-amber-50 text-amber-700`.
- Error: `border-rose-200 bg-rose-50 text-rose-700`.
- Use Tailwind utilities directly unless the codebase later adopts a token layer.

## Typography

- Use the existing Inter/system stack; do not add web font imports by default.
- Use small, stable app typography: `text-xs`, `text-sm`, and `text-base`.
- Panel titles: `text-sm font-semibold text-slate-800`.
- Body text: `text-slate-600` or `text-slate-700`.
- Metadata: `text-slate-400` or `text-slate-500`.
- Keep letter spacing at `0`; do not scale font size with viewport width.
- Avoid hero-scale headings inside the workbench.

## Controls

- Use Lucide icons for tool-like commands; do not use emoji as UI icons.
- Icon buttons should have fixed dimensions, usually `h-8 w-8` or `h-10 w-10`.
- All clickable controls need `cursor-pointer`, hover feedback, disabled states, and visible focus rings.
- Use segmented controls or selects for exclusive modes.
- Use sliders, steppers, or number inputs for numeric values.
- Use `tabular-nums` for counters, timers, dimensions, and status numbers.
- Use dashed borders for empty drop zones and inactive placeholders.
- Keep badges sparse, pale, and readable.

## Interaction

- Keep loading, saving, and submitting states inline and lightweight.
- Do not block the whole interface unless the user truly cannot continue.
- Errors should be visible near the relevant workflow and should not cover the composer or main controls.
- Hover effects may enhance affordance but must not be required to understand or operate the UI.
- Transitions should be quick and calm, roughly 150-300ms.

## Canvas And Generated Content

- The canvas should read as the central editable work surface.
- Keep the document area visually distinct from surrounding panels with a pale slate environment and a white page.
- Canvas object controls should not resize the app shell or move persistent headers.
- Generated information should appear in compact, scannable blocks with a clear action to insert or apply it.
- Generated content should never crowd out the canvas, composer, or workspace controls.

## Accessibility

- Every input, select, and textarea needs a real label or `aria-label`.
- Dynamic error/status areas should use `aria-live` when content changes after user action.
- Focus styles must remain visible, for example `focus:outline-none focus:ring-2 focus:ring-sky-200`.
- Color must not be the only indicator for destructive, disabled, selected, or error states.
- Text must fit inside buttons, badges, panels, cards, empty states, and status labels.

## Pre-Delivery Check

- No emoji icons or mixed icon libraries.
- No marketing sections, decorative gradients, glass panels, or saturated CTA buttons.
- No horizontal scroll at common desktop widths.
- No text overflow in controls or compact result blocks.
- Canvas/rendered work area is nonblank and framed correctly.
- Clickable elements have hover, focus, disabled, and cursor states.
