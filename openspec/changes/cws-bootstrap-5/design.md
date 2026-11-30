# Design

## Context

- Only CWS uses Bootstrap (see proposal.md for why it changes). Its whole surface: the templates in `cms/server/contest/templates/`, `cws_utils.js`, scripts inside the templates, and `cws_style.css` (1346 lines) plus `cws_dark.css` (804 lines) on top of `css/bootstrap.css`.
- The scripts create Bootstrap markup too: notices in `cws_utils.js`, `table` classes and `icon-chevron-*` icons in `task_submissions.html`. Bootstrap 5 has no icon sprites.
- The HTML of the score types (`cms/grading/scoretypes/`) uses CMS class names only. AWS shows the same HTML, so it does not change.
- `theme.js` serves CWS, AWS and, as an identical copy, RWS. It sets `data-theme` on `<html>` only for Light or Dark; for System, CSS media queries decide. Bootstrap 5.3 switches theme only through `data-bs-theme` and has no "system" value.
- Libraries are vendored and no page loads from another host (`vendored_libs_test.py`).

## Goals / Non-Goals

**Goals:** the requirements of the delta specs; delete more style code than is added; keep jQuery 3.7.1.

**Non-Goals:** jQuery 4 (part 2b); any change to AWS or RWS pages; a redesign (new layouts, collapsible menu, new features such as #90); an icon library; rewriting jQuery code that works today.

## Decisions

Chosen by the operator on 2026-11-30: two deliveries (Bootstrap now, jQuery 4 later) instead of one; the standard Bootstrap 5 look instead of a copy of today's look or a redesign; keep the theme switch, delete the dark overlay and use Bootstrap's dark theme.

1. **Library files.** Vendor `bootstrap.min.css` and `bootstrap.bundle.min.js` (includes Popper, needed by the dropdowns) from the npm package of 5.3.9, unchanged. No Sass build: the project has no front-end build step.
2. **One switch in one change.** Bootstrap 2 and 5 reuse class names, so they cannot be loaded together; all pages move on one branch, which merges only when every task group is done. Page-by-page migration was discarded for that reason, and a compatibility stylesheet that keeps the old class names because it would keep the old look.
3. **Theme.** `theme.js` also sets `data-bs-theme="light"|"dark"` on `<html>`: the choice, or for System the value of `matchMedia("(prefers-color-scheme: dark)")`, which it listens to. `data-theme` stays exactly as today for the AWS and RWS styles. The CMS tokens of `cws_style.css` are declared once for light (`:root`) and once for dark (`:root[data-bs-theme="dark"]`), without the media query copy. Alternative discarded: duplicating Bootstrap's dark variables under a media query to keep dark without scripts; it is the overlay again.
4. **Styles.** `cws_style.css` is pruned, not ported: a rule stays only when Bootstrap has no class or default for what it does. Layout, spacing, buttons, forms and navbar come from Bootstrap classes in the templates. Tokens that only recolor Bootstrap (`--dark-*` and the like) go away.
5. **Arrows.** The subtask arrows are drawn in CSS with `currentColor`, so they need no theme-specific rule. Bootstrap Icons was discarded: a new dependency for two arrows.
6. **Behavior.** `data-bs-toggle` and `data-bs-dismiss`; dialogs opened with `bootstrap.Modal.getOrCreateInstance`. Existing jQuery code stays.
7. **jQuery Migrate** goes. Before that, every interaction in the spec is exercised in a browser without it, with no console error.
8. **Layout.** `span3` and `span9` become a `col-lg-3` side menu and a `col-lg-9` content column (the submission tables are too wide for a narrower breakpoint). The side menu is a card with a vertical `nav-pills` list and task headings. The navbar is a fixed-top Bootstrap navbar that follows the theme; it keeps the "logged in as" text and the corner menu. Forms use `form-control` / `form-select`; field errors use `is-invalid` and `invalid-feedback`; `well` and `hero-unit` become cards; `alert-error` becomes `alert-danger`; wide tables are wrapped in `table-responsive`.
9. **Packaging.** Delete `css/bootstrap.css`, `js/bootstrap.js`, the glyphicons sprites and `cws_dark.css`; update `setup.py` globs, `.eslintignore`, `debian/copyright` (whose Bootstrap paths are already stale) and the inventory in `vendored_libs_test.py`, which then has an exact version for both Bootstrap files and loses its `shortcut:` note.
10. **Tests.** Scenarios are pinned by template renders and, where there is script logic, by node harnesses like the existing ones. The repository has no browser test runner, so what only a browser can show (layout, colors, dialogs, menus) is also checked by hand in the installed Chromium (Flatpak, headless; download no browser), in light and dark, wide and 375 px, with screenshots. The tests about the overlay are removed with it.

## Risks / Trade-offs

- [Bootstrap 5 paints table cells with an inset shadow and `--bs-table-bg-*`, which can hide the score colors] → set the colors through those variables and check striped and hovered rows in both themes.
- [A dropdown inside a `table-responsive` wrapper can be clipped] → check the download menu on the last row, wide and narrow.
- [An old class left in a template silently loses its style] → a test that fails when a CWS template or script still has a Bootstrap 2 class or `data-toggle` / `data-dismiss` attribute.
- [Rules pruned from `cws_style.css` that were needed] → compare screenshots of every page before and after.
- [Bootstrap's own colors may fail the AA contrast requirement] → measure the text, link and status colors that CWS uses in both themes and override only those that fail, as tokens with a pair in `theme_contrast_test.py`.
- [Something relies on jQuery Migrate silently] → decision 7.
- [`theme.js` is shared] → AWS and RWS only gain an attribute they do not read; their theme tests keep passing and one page of each is checked in the browser.
- [Contestants meet a new look in a contest] → the operator deploys it with time to try it; rolling back is reverting the merge. No data changes.
