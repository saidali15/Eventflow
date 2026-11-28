# Frontend design system

The console uses a near-black canvas and surfaces, thin borders, violet interaction accents and high-contrast semantic status indicators. Theme tokens live in `frontend/src/style.css`. Geist Variable handles interface typography and monospace type identifies JSON, credentials and identifiers. Metric figures use tabular numerals.

Reusable panels, dialogs, buttons, status indicators, JSON views and asynchronous states live in `ui.tsx`. TanStack Table provides aligned explorer tables. ECharts uses selective imports and a shared theme with responsive sizing and explicit disposal. Time-series tooltips, zoom and CSV export complement expandable exact counts. Heatmaps and route visualizations offer textual inspection. React Flow diagrams have node selection, pan, zoom, fit and a keyboard-accessible node selector.

The persistent shell collapses on desktop and uses an overlay sidebar on smaller screens. Tables scroll horizontally within their panels. Grid layouts collapse on narrow screens, and CSS respects reduced motion. Capability values come from the API. Demo routes load deterministic data from a separate module and expose no operational mutations.
