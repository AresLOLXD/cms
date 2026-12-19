# RWS Overview Chart in Native SVG Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The ranking's overview chart looks and behaves as today without Raphael.

**Architecture:** `Overview.js` builds the same SVG elements with the DOM and tweens numbers with `requestAnimationFrame`; no library replaces Raphael.

**Tech Stack:** SVG DOM, plain scripts, node test harness (as in `test_i18n_rws.py`), ESLint 10.

**Spec:** `docs/superpowers/specs/2026-12-18-web-libs-81-rest-design.md`, Lane C.

## Global Constraints

- Same geometry, colours, gradients, 1 s tweens with interruption (`stop()` today), 1 s opacity fades, events (score, rank, selection, user update, resize) and marker click.
- Text is set with `textContent`, never as markup.
- `raphael.js` is deleted, with its inventory row, its `debian/copyright` entry and the `Raphael` global in `eslint.config.mjs`.
- `Ranking.html`: add `?v=2` to the script tags of the changed files, because they are cached 12 h under unversioned names and a stale `Overview.js` without Raphael would blank the scoreboard.
- Not included: keyboard access or ARIA for the markers, new visuals or easing, the over-200-users parabola, any change to `DataStore.js` or the user detail charts.
- `npm run lint` passes (prune, never `--suppress-all`).

## Review Focus

1. No users, or no score yet: no `NaN` in any path and no error.
2. Many selected users with equal or close scores, at the top and bottom edges: labels merge and compress as today.
3. A score change while a tween is running: it continues from the current values, no jump, no stuck marker.
4. Window resize and phone width: axis, headers and label texts move together.
5. A browser with a stale cached `Overview.js` or `Ranking.html` after the update: the scoreboard still shows.

---

### Task 1: Rewrite the chart

**Files:**
- Modify: `cmsranking/static/Overview.js`, `cmsranking/static/Ranking.html`, `eslint.config.mjs`, `eslint-suppressions.json` (prune only), `cmstestsuite/unit_tests/server/vendored_libs_test.py` (~53-54), `debian/copyright` (~22-27), `cmsranking/static/Ranking.css` only if a rule is needed
- Delete: `cmsranking/static/lib/raphael.js`
- Create: `cmstestsuite/unit_tests/cmsranking/test_overview_rws.py`

- [ ] **Step 1: Before touching the code, record the current chart**: run the ranking with sample data and, with `~/.claude/scripts/chromium.mjs`, dump every SVG element's `d`, `x`, `y`, `fill`, `stroke`, `opacity` and text for these states: no selection, header hover, 1 and 8 selected, ties, 40 selected, 800 px wide or less, after a resize, dark theme. Take a screenshot of each
- [ ] **Step 2: Node test first**: the histogram path, a marker path, the score-class boundaries, cluster positions (ties, top, bottom, 40 selected) and the zero-user case; values come from the dump of Step 1
- [ ] **Step 3: Rewrite**; the smoothed curve (Raphael's `R`, Catmull-Rom) becomes explicit cubic segments equal to the ones Raphael wrote into the DOM; the fill gradient becomes a `<linearGradient>`
- [ ] **Step 4: Dump the same states again and compare: numbers within 0.5 px; list every difference**; screenshots side by side; marker click scrolls to the row; reload keeps the selection; a live score update; no console error
- [ ] **Step 5: Tests and lint pass; commit** `refactor(rws): draw the overview chart with SVG instead of Raphael (#81)`
