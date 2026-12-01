# Proposal

## Why

ContestWebServer (CWS) runs on Bootstrap 2.0.4 (2012), which has four published XSS advisories and no support. The operator wants the web to be on current, maintained libraries. This is part 2a of #81.

## What Changes

- CWS uses Bootstrap 5.3.9 (vendored) with the **standard Bootstrap 5 look**: its navbar, buttons, forms, tables, alerts, dialogs and responsive grid. This is a visible change on every CWS page.
- Dark mode comes from Bootstrap's own dark theme. `cws_dark.css` is deleted. The System/Light/Dark switch stays and behaves as today.
- On narrow screens the side menu goes above the page content.
- **BREAKING** (only with scripts disabled): CWS pages are light, even when the system prefers dark. AWS and RWS do not change.
- `cws_style.css` keeps only what is specific to CMS (score colors, subtask results, attachments, announcements, the corner menu, the countdown).
- jQuery Migrate and the Bootstrap 2 icon sprites are removed. The subtask arrows are drawn in CSS.
- jQuery stays at 3.7.1. jQuery 4.1.0 is the next change (part 2b).

## Capabilities

### New Capabilities

- `cws-page-behavior`: what a contestant can do on CWS pages through their interactive parts (notices, download menus, detail dialogs, tabs, subtask results, registration form) and on narrow screens.

### Modified Capabilities

- `color-theme`: on CWS without scripts the pages are light; a change of the system preference while a page is open keeps applying.

## Impact

- `cms/server/contest/templates/` (all pages), `cms/server/contest/static/` (styles, script, library files, sprites), `cms/server/static/theme.js` and its identical copy in `cmsranking/static/`.
- `setup.py`, `.eslintignore`, `debian/copyright`.
- Tests: `theme_cws_test.py`, `theme_contrast_test.py`, `static_theme_js_test.py`, `vendored_libs_test.py`, `controls_menu_cws_test.py`.
- No change to Python handlers, the database, the HTML of the score types, translations of visible texts, AWS or the ranking pages.
- Contestants see a different look: they should hear about it before a contest.
