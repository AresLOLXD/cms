# Replace jqPlot with Chart.js on the AWS resources page (#81, part 1)

## Intent

jqPlot has had no release since 2016. The operator wants the web libraries of
#81 to be current and maintained. jqPlot also calls `jQuery.isArray` and
`jQuery.isFunction`, which jQuery 4 removes, so it blocks part 2.

## Order of the remaining work of #81

Decided on 2026-11-30. Each part is designed, tested and merged before the next
one starts.

1. jqPlot -> Chart.js (this document).
2. jQuery 4.1.0 and Bootstrap 5.3.9 in CWS: standard Bootstrap 5 look; keep the
   System/Light/Dark switch; delete `cws_dark.css` and use Bootstrap's dark
   mode; remove jQuery Migrate.
3. Replace Raphael (the RWS overview chart).
4. Replace Prism; compare the options when this part starts.

## Goals

- The three charts of each machine (CPU, memory, swap) do what they do today:
  stacked filled areas without point markers; the last 10 minutes with `HH:MM`
  labels in the browser's local time; the same y ranges and tick steps; a legend
  on the right that hides a series on click; an update every 10 seconds; a light
  chart panel in both themes (`openspec/specs/color-theme`).
- Swap is a check, because Workers should run without it (isolate cannot
  bound a program that swaps, see `docs/Troubleshooting.rst`). With
  `swap_total` 0 the chart is replaced by the text "No active swap"
  (Spanish: "Sin swap activa"). With swap, the chart is drawn and its top is
  `swap_total`; today it is `ram_total`.
- No jqPlot file or reference is left.

## Non-goals

- A new layout for the page, or dark charts.
- Changes to the services table or its JavaScript.
- The jQuery upgrade (part 2).
- Pixel-identical charts: Chart.js defaults for colors and fonts are fine.

## Constraints

- Libraries are vendored; no page loads from another host
  (`vendored_libs_test.py`).
- No other new dependency, so no Chart.js date adapter.

## Approaches

| | Chart.js 4.6.2 (chosen) | uPlot 1.6.32 |
|---|---|---|
| Last release | 2026-11-23 | 2025-03 |
| Size | 212 KB | 51 KB + 2 KB CSS |
| Stacked areas | built in | cumulative sums and bands in our code |
| Right legend with hiding | built in | needs CSS, and sums redone on hide |
| Time axis | linear axis with an `HH:MM` formatter | built in |

Chart.js was chosen: it is the more recently released one and needs less code of
ours. Its size matters little on an admin-only page. Hand-written SVG was
discarded: axes, legend and stacking would be our code to maintain. Both
libraries are MIT.

## Decisions

Chosen by the operator: Chart.js; the swap chart as a check.

My calls (veto any of them):

- Vendor the minified UMD build of 4.6.2 from the npm package.
- Load it only from `resources.html`; today `base.html` loads jqPlot on every
  AWS page.
- Linear x axis over epoch milliseconds with a short `HH:MM` formatter.
- No animation and no tooltips, which matches today's static charts.
- Drop points that are older than the 10-minute window. Today they pile up for
  as long as the page stays open.
- Remove the jqPlot legend CSS hack in `aws_style.css`.
- The new text is a `_()` message like the others of the page, added to the
  admin translation catalogs.

## Verification

- `vendored_libs_test.py`: the three jqPlot entries are replaced by the Chart.js
  entry, and its `shortcut:` comment no longer mentions jqPlot.
- Browser smoke test of the resources page against a running ResourceService, in
  light and dark: the three charts draw and keep updating, the legend hides a
  series, no console error. For swap, both cases (stubbed data where the
  machine has only one): with 0, the text and no chart; with swap, an axis
  that ends at the swap total.
- `pyflakes`, the unit tests of both groups, `graphify update .`.

## Left to the builder

File names and place of the vendored file, how the tick steps are expressed in
Chart.js, and how the canvas keeps today's panel size.
