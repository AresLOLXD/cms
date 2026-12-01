# CWS Notices and Remaining Pages Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the notices, the registration page and every remaining CWS page to Bootstrap 5, leaving no Bootstrap 2 markup.

**Architecture:** Same as the earlier groups: Bootstrap 5 markup, prune the matching `cws_style.css` rules, keep the jQuery code and change only what talked to Bootstrap 2.

**Tech Stack:** Jinja2, Bootstrap 5.3.9, jQuery 3.7.1, `unittest`/pytest, node, the installed Flatpak Chromium.

**Spec:** `openspec/changes/cws-bootstrap-5/` (`design.md`, `specs/cws-page-behavior/spec.md`).

## Global Constraints

- Standard Bootstrap 5 look: its classes first; custom CSS only for what it has no class for. Prune the rules Bootstrap covers and tokens nothing reads.
- No new or changed translatable string (reuse an existing msgid; the catalogs under `cms/locale/` do not change). No new library. No change to Python handlers or `cms/grading/`.
- Form actions, field names, `xsrf` and `next` inputs, and the ids that scripts use stay.
- No literal color outside tokens. Each test names the Scenario it covers.

## Review Focus

1. Several notices at once, and one with a long text, at 375 px: all readable and closable, none hidden behind the navbar, no sideways scroll. Browser.
2. A notice while a dialog is open must not block the dialog's close button. Browser.
3. Switching the registration form to "Join" and back keeps what was typed, restores `required`/`disabled` and clears old errors. Node or browser.
4. A server refusal (403, 404, 409) marks the right field in both uses of the form. Test.
5. Admin-written text (task and contest descriptions, announcements) with long words must not widen the page at 375 px. Browser.

---

### Task 1: Notices, registration and the remaining pages (OpenSpec tasks 4.1, 4.2, 4.3)

**Files:**
- Modify: `static/cws_utils.js` (`display_notification`), `templates/contest.html`, `register.html`, `overview.html`, `communication.html`, `documentation.html`, `task_description.html`, any other CWS template still using Bootstrap 2 markup, `static/cws_style.css`
- Test: create `cmstestsuite/unit_tests/server/contest/pages_cws_test.py`

**Interfaces:**
- Notices made by the script: `alert alert-dismissible shadow-sm notification` plus `alert-warning` by default, `alert-danger` for level `error`, `alert-success` for `success`; close button `<button type="button" class="btn-close" data-bs-dismiss="alert">` with an `aria-label` taken from a hidden `#translation_close` element in `contest.html` that renders the existing msgid "Close"; heading as today. Subject and text are inserted exactly as today (do not change what is escaped).
- The notice area (`#notifications`) is above the navbar's layer and starts below the navbar at any navbar height (today it slides behind it); it stays below Bootstrap's dialog layer.
- Registration: a card; `nav nav-pills` of two `<button type="button" class="nav-link">` that keep the ids `register-pill` / `join-pill` on their `li` or on themselves (adjust the script's selectors to match); the click handlers set `active` themselves (no `data-bs-toggle`: there are no panes). Each field sits in a wrapper the script can hide; the ids `username-input`, `password-input`, `password-confirm-input` stay. A refused field gets `is-invalid` on its input and the message in an `invalid-feedback` (or `form-text` for the password hint, which stays visible when there is no error).
- Communication: form with `form-label` / `form-control`; its lists keep their custom classes and rules where Bootstrap has none.
- Overview, documentation, task description: Bootstrap 5 grid, cards, tables inside `table-responsive`, `btn` variants; no sideways scroll at 375 px.

**Tests:** a node harness for `display_notification` (like the existing node tests): `test_a_new_notice_has_a_close_button` and `test_the_kinds_of_notice_differ` (Scenarios: A notice added while the page is open; The kind of a notice is visible); `test_the_registration_choice_hides_and_unrequires_the_profile` (Scenario: Join with an existing user; run the page script under node or assert the markup plus script selectors); `test_a_refused_field_is_marked` (Scenario: A field the server refuses); template tests for the other pages (they render; wide tables are wrapped; forms keep action and field names).

Also add, in `submissions_cws_test.py`, test `test_subtask_arrows_are_drawn_by_the_stylesheet`, one assertion that the rule `#submission_detail .subtask:not(.open) .subtask-body` is `display: none` (Scenario: Expanding a subtask; a review finding from the previous group: nothing pins that subtasks start closed).

- [ ] **Step 1: Write the tests; see them fail** (the added subtask assertion passes at once: check that it fails with the rule removed, then restore)
- [ ] **Step 2: Migrate the notices, the registration page and the remaining templates, with their CSS**
- [ ] **Step 3: List every Bootstrap 2 class or `data-toggle` / `data-dismiss` left in `cms/server/contest/templates` and `static/*.js`; there must be none** (the permanent guard test is OpenSpec task 5.1)
- [ ] **Step 4: Run `cmstestsuite/unit_tests/server`: all pass**
- [ ] **Step 5: Browser, both themes and widths: registration (both uses and a refused user name), overview, communication, documentation, task statement, notices (log in error, and a real announcement added while the page is open, several at once), a notice with a dialog open; run the whole `shots.mjs` capture into `after-group4/`. No console error; no sideways scroll at 375 on any page**
- [ ] **Step 6: Tick 4.1, 4.2, 4.3; commit** (`feat(cws): move the notices and the remaining pages to Bootstrap 5 (#81)`)
