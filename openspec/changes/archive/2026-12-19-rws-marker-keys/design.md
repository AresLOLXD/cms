# Design

## Context

A marker is an SVG `<g>` built by `create_marker` in `Overview.js`, with a click listener. `update_marker` redraws it, and is reached on every score and rank change of a selected contestant (and on resize).

## Decisions

- `tabindex="0"`, `role="button"` and a `keydown` listener on the `<g>`: an SVG element cannot be a native `<button>`. Enter and Space call the same function as the click, after `preventDefault()`.
- `aria-label` is set in `update_marker`, so the name follows the data with no new hook. Its text is `<full name>, <col.score> <score>, <col.rank> <rank>`: the existing catalog keys, no new strings.
- The browser's default focus ring is kept for the keyboard. Chromium also draws it on a mouse click on a focusable SVG element, which a click on a marker did not do before, so one CSS rule removes it when the focus is not `:focus-visible`.

## Risks / Trade-offs

- The tab order is the order in which the markers were created, not their height on the chart. Reordering the elements would move the focus and the drawing order; not done.
- A contestant renamed while the page is open keeps the old accessible name until the next score or rank change.
