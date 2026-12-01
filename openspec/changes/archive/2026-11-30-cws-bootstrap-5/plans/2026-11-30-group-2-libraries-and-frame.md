# CWS Libraries and Page Frame Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Take "before" screenshots, replace Bootstrap 2 with Bootstrap 5.3.9, and move the CWS page frame to it.

**Architecture:** Bootstrap 2 and 5 cannot coexist, so Task 2 swaps the libraries and theme styles at once and Task 3 moves the frame. Pages of groups 3 and 4 look broken in between; the branch merges only after group 5.

**Tech Stack:** Jinja2, Bootstrap 5.3.9, jQuery 3.7.1, `unittest`/pytest, node, the installed Flatpak Chromium.

**Spec:** `openspec/changes/cws-bootstrap-5/` (`design.md`, `specs/cws-page-behavior/spec.md`, `specs/color-theme/spec.md`).

## Global Constraints

- Bootstrap exactly 5.3.9: `bootstrap.min.css` and `bootstrap.bundle.min.js`, unchanged from the npm package, MIT; no other new dependency, no Sass, no icon library, no CDN.
- Standard Bootstrap 5 look: use its classes; custom CSS only for what Bootstrap has no class or default for.
- jQuery stays 3.7.1; jQuery Migrate is removed. No jQuery rewrite of code that works.
- No change to Python handlers, `cms/grading/`, AWS or RWS templates and styles, or visible texts (no new or changed translatable strings unless a task says so).
- No literal color in `cws_style.css` outside tokens, nor in templates.
- Tokens: light in `:root`, dark in `:root[data-bs-theme="dark"]`, declared once each; no `prefers-color-scheme` block in the CWS styles.
- Tests that checked the dark overlay are replaced, not just deleted, where their Scenario still exists. Each test names the Scenario it covers.

## Review Focus

1. A page that does not extend `contest.html` (contest list, error, register) must still get the Bootstrap theme and the corner menu. Test in Task 3.
2. The fixed navbar must not cover the top of the content, also when its text wraps on a phone or a long contest name. Task 3, browser.
3. The `#main` offset script in `contest.html` and the countdown `hidden` class must keep working with Bootstrap 5 class names. Test in Task 3.
4. `xsrf` and `next` hidden fields and form actions of the log in form survive the markup change. Test in Task 3.
5. A file removed in Task 2 but still referenced by a template, `setup.py` or a test. `git grep` in Task 2.

---

### Task 1: Browser environment and "before" screenshots (OpenSpec task 2.1)

**Files:** nothing in the repository except ticking 2.1 in `tasks.md`. Everything else lives in `$CLAUDE_JOB_DIR/tmp/cwsshots/`.

**Interfaces (later tasks and groups rely on them):**
- `$CLAUDE_JOB_DIR/tmp/cwsshots/up.sh`: starts `cms-test-pg19`, creates and seeds a database of its own, starts the services CWS needs (and AWS), prints the URLs. `down.sh`: stops only what `up.sh` started and drops that database.
- `shots.mjs <outdir>`: for every page below, in light and dark, 1280 px and 375 px wide, writes `<page>-<theme>-<width>.png` and a `console.log` with console errors and failed requests per page.
- `README.md` there: seed contents, logins, how to run.

**Seed:** a running contest with registration allowed and testing enabled, tokens allowed, two languages of interface; two tasks, one with subtasks and statements in two languages and attachments, one with two submission files; submissions in every status (compiling, compilation failed, evaluating, scored with zero, partial and full score, with a public score lower than the total), user tests including one with several files; an announcement, a message and an answered question. Results are inserted straight into the database: no Worker, no sandbox.

**Pages:** contest list (multi-contest), log in, failed log in, registration, overview, communication, documentation, task statement, submissions of both tasks, submission details dialog with a subtask open, download menu open, testing page, user test details dialog, an error page (404), the corner menu open.

**Browser:** see the dispatch. Dark is emulated with `Emulation.setEmulatedMedia` (`prefers-color-scheme: dark`); width with `Emulation.setDeviceMetricsOverride`.

- [ ] **Step 1: Write `up.sh`, the seed and `down.sh`; check every page answers 200 (404 for the error page)**
- [ ] **Step 2: Write `shots.mjs`; run it into `before/`**
- [ ] **Step 3: Read a sample of the PNGs of each page; confirm they show the seeded states in Bootstrap 2**
- [ ] **Step 4: Run `down.sh`; check the database is gone and the container stopped. Tick 2.1; commit `tasks.md` alone** (`docs(openspec): tick the before screenshots of cws-bootstrap-5 (#81)`)

### Task 2: Library swap and theme styles (OpenSpec tasks 2.2 and 2.4)

**Files:**
- Create: `cms/server/contest/static/css/bootstrap.min.css`, `cms/server/contest/static/js/bootstrap.bundle.min.js`
- Delete: `css/bootstrap.css`, `js/bootstrap.js`, `img/glyphicons-halflings*.png`, `cws_dark.css`, `cms/server/static/jq/jquery-migrate-3.3.2.min.js`
- Modify: `templates/base.html`, `static/cws_style.css`, `setup.py`, `.eslintignore`, `debian/copyright`
- Test: `vendored_libs_test.py`, `contest/theme_cws_test.py`, `theme_contrast_test.py`, `themecss.py`

**Interfaces:**
- `base.html` loads, in order: `theme.js` (blocking, first), `controls_menu.js`, `css/bootstrap.min.css`, `cws_style.css`, jQuery, `js/bootstrap.bundle.min.js`, `cws_utils.js`. No `data-theme` or `data-bs-theme` in the HTML the server sends.
- `VENDORED`: `("5.3.9", "MIT", "Bootstrap  v5.3.9")` for both files, with the marker copied exactly from each file header; no jQuery Migrate entry; the `shortcut:` comment about `bootstrap.js` goes.
- `themecss.py`: a CWS dark selector `CWS_DARK = ':root[data-bs-theme="dark"]'`; `DARK_MEDIA` and `DARK_ATTRIBUTE` stay for AWS and RWS.
- `cws_style.css` in this task: tokens reorganized (decision 3); tokens that only recolored Bootstrap 2 and their dark pairs removed (`--dark-*`, and others no CMS rule reads); general and frame rules that Bootstrap 5 covers removed. Rules of the submissions, testing, registration, notices and other pages stay until their group, with their tokens. `color-scheme` follows the Bootstrap theme: `light` in `:root`, `dark` in `CWS_DARK`.
- `CWS_PAIRS` keeps one pair per remaining text token; pairs of removed tokens go.

**Tests that change:** the overlay tests (`test_overlay_*`, `test_the_dark_overlay_*`, `test_chevrons_are_inverted_in_dark`) go. Replacements: `test_the_stylesheets_load_after_bootstrap` (order above); `test_the_tokens_are_declared_once_per_theme`; `test_cws_styles_do_not_use_the_system_media_query` (Scenario: CWS without scripts); `test_cws_serves_the_script_and_the_library` (static URLs of `theme.js`, both Bootstrap files). The chevron scenario moves to group 3 with the CSS arrows: leave a note in the report, not a skipped test. The focus ring and surface coverage tests have no replacement (Bootstrap's own).

- [ ] **Step 1: Write the replacement tests and the new `VENDORED` entries; run them and see them fail**
- [ ] **Step 2: Vendor from `https://registry.npmjs.org/bootstrap/-/bootstrap-5.3.9.tgz` into a new empty directory under `$CLAUDE_JOB_DIR/tmp`, checked against `dist.integrity`; copy the two files unchanged**
- [ ] **Step 3: Update `base.html`, delete the old files, update packaging and license entries, reorganize `cws_style.css`**
- [ ] **Step 4: `git grep -nE 'bootstrap\.css|bootstrap\.js|cws_dark|jquery-migrate|glyphicons' -- ':!docs/superpowers' ':!openspec' ':!graphify-out'` prints nothing, except lines of tests that assert the absence; run `cmstestsuite/unit_tests/server`: all pass**
- [ ] **Step 5: Tick 2.2 and 2.4; commit** (`feat(cws)!: replace Bootstrap 2.0.4 with Bootstrap 5.3.9 (#81)` with a `BREAKING CHANGE:` footer about pages without scripts being light)

### Task 3: Page frame (OpenSpec task 2.3)

**Files:**
- Modify: `templates/base.html`, `contest.html`, `contest_list.html`, `error.html`, `macro/controls_menu.html`, `macro/theme_switch.html`, `static/cws_style.css`, the `#countdown_box` line of `static/cws_utils.js`
- Test: create `cmstestsuite/unit_tests/server/contest/layout_cws_test.py` (reuse `render_page` of `theme_cws_test.py`); `controls_menu_cws_test.py`

**Interfaces:**
- Contest pages: `navbar fixed-top` that follows the theme (`bg-body-tertiary` and a bottom border), keeping contest name link, "Logged in as" and the corner menu (id `navigation_bar` stays, the offset script reads it).
- `#main` is a `container` with a `row`; side menu column `col-lg-3`, and every page's content column (changed in its own group) is `col-lg-9`. The side menu comes first in the HTML. In this task also change the outer `span9` of every contest page to `col-lg-9`.
- Side menu: a card with a `nav nav-pills flex-column`; same entries and order; task names as headings; the divider stays; the current entry's link has `active` and `aria-current="page"`.
- Unread counter: a `badge text-bg-warning`, still hidden by `no_unread`.
- Log in and contest list: `card` instead of `hero-unit`/`well`; forms with `form-label`, `form-control`; the failed log in notice is `alert alert-danger alert-dismissible` with `<button type="button" class="btn-close" data-bs-dismiss="alert">` and an `aria-label` using the existing translated "Close" string if the template catalog has it.
- Buttons: `btn` alone becomes `btn btn-secondary`; `btn-large` becomes `btn-lg`.
- The countdown uses `d-none` instead of `hidden`.
- Controls menu: same behavior (controls-menu spec); `form-select` for its selects.

**Tests (in `layout_cws_test.py`):** `test_only_the_current_entry_is_marked` (Scenario: The current page is marked: render the submissions page frame with two tasks, exactly one link has `active`, it is that task's submissions link); `test_the_side_menu_comes_before_the_content_and_stacks` (Scenario: A phone: `col-lg-3` before the content, viewport meta present); `test_a_failed_log_in_can_be_dismissed` (Scenario: A failed log in); `test_the_log_in_form_keeps_its_fields` (action, xsrf, `next`, names `username`, `password`); `test_pages_without_the_contest_frame_have_the_corner_menu`.

- [ ] **Step 1: Write the tests; run them and see them fail**
- [ ] **Step 2: Move the frame templates and their `cws_style.css` rules**
- [ ] **Step 3: Run `cmstestsuite/unit_tests/server`: all pass**
- [ ] **Step 4: Browser: with `up.sh` and `shots.mjs` (Task 1) into `after-group2/`, look at log in, failed log in, contest list, error, overview and corner menu in both themes and widths; compare with `before/`. No console error on those pages; no sideways scroll at 375 px on them; the navbar covers nothing. Pages of later groups are expected to look unfinished. Run `down.sh`**
- [ ] **Step 5: Tick 2.3; commit** (`feat(cws): move the page frame to Bootstrap 5 (#81)`)
