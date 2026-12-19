# Proposal

## Why

The markers of the ranking's overview chart (one per selected contestant) only react to the mouse and have no accessible name, so they cannot be used with the keyboard or understood with a screen reader (#98).

## What Changes

- Each marker takes keyboard focus and is announced as a button.
- Enter and Space on a focused marker do what a click does: scroll the scoreboard to that contestant.
- Each marker has an accessible name with the contestant, the score and the rank, kept current when they change.

## Capabilities

### New Capabilities

- `ranking-overview-chart`: how the markers of the overview chart of the ranking are used.

### Modified Capabilities

None.

## Impact

`cmsranking/static/Overview.js` and its node tests, one rule in `Ranking.css`. No new texts, no server, API or data change.
