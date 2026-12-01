# CWS Submissions and Testing Pages Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the submissions page, the detail dialogs and the testing page of CWS to Bootstrap 5.

**Architecture:** The templates take Bootstrap 5 markup; their `cws_style.css` rules are pruned with them. Existing jQuery code stays; only what talked to Bootstrap 2 changes.

**Tech Stack:** Jinja2, Bootstrap 5.3.9, jQuery 3.7.1, `unittest`/pytest, node, the installed Flatpak Chromium.

**Spec:** `openspec/changes/cws-bootstrap-5/` (`design.md`, `specs/cws-page-behavior/spec.md`, `specs/color-theme/spec.md`); `openspec/specs/color-theme/spec.md` for contrast and the visible arrows.

## Global Constraints

- Standard Bootstrap 5 look: its classes first; custom CSS only for what it has no class for. Prune each rule of the migrated page that Bootstrap covers, and any token no rule reads any more.
- `data-bs-toggle` / `data-bs-dismiss`; dialogs with `bootstrap.Modal.getOrCreateInstance`. No jQuery rewrite of code that works. No new library.
- No literal color outside tokens. No new or changed translatable string. No change to Python handlers or `cms/grading/` (the score type HTML keeps its class names).
- Element ids, class names that scripts or the score type HTML use (`submission_list`, `user_test_list`, `details`, `data-submission`, `data-status`, `data-user-test`, `score_0*`, `public_score`, `total_score`, `task_score*`), form actions, field names and `xsrf` inputs stay.
- Status polling and score updates (`update_scores`, `update_user_test_row`) keep working with the new markup.
- Each test names the Scenario it covers.

## Review Focus

1. A row updated by polling (compiling → evaluated) must look and behave like one rendered by the server: details link, score colors, download button. Tests in both tasks, and in the browser by changing a seeded result while the page is open.
2. A download menu inside a `table-responsive` wrapper on the last row must not be clipped, wide and at 375 px. Browser.
3. Opening a second submission's details after closing the first shows only the second. Browser.
4. A task with no score type, no submissions, or token play disabled still renders. Template test.
5. Long file names and long compiler output must not widen the page at 375 px. Browser.

---

### Task 1: Submissions page and list (OpenSpec task 3.1)

**Files:**
- Modify: `templates/task_submissions.html` (markup and the parts of its script about the list and scores), `templates/macro/submission.html`, `static/cws_style.css`, `theme_contrast_test.py`
- Test: create `cmstestsuite/unit_tests/server/contest/submissions_cws_test.py` (reuse `render_page` of `theme_cws_test.py`)

**Interfaces:**
- Layout: `row` / `col-*` for the score summary and the two submit forms; score summary boxes are cards that keep the classes `task_score score_*`; forms use `form-label`, `form-control` (file inputs), `form-select`; `btn-success`, and `btn-secondary` for reset.
- Table: `table table-bordered table-striped` inside a wrapper that scrolls sideways when needed without clipping the download menu (Bootstrap's dropdown with `data-bs-popper-config` or `data-bs-boundary`, or a `fixed` Popper strategy; pick one and check it in the browser).
- Download menu: `btn btn-secondary dropdown-toggle` with `data-bs-toggle="dropdown"`, a real `<button type="button">`; entries are `<a class="dropdown-item">`; no `caret` span.
- Score cells: must look the same colored in striped and hovered rows. Bootstrap 5 paints cells with `box-shadow: inset … var(--bs-table-bg-state, var(--bs-table-bg-type, …))`; for the `score_*` cells neutralize that layer through Bootstrap's `--bs-table-*` variables, not with `!important`. The existing public/total and hover alphas stay.
- Because the cells then sit on the page background, delete the `shortcut:` note about striped rows in `theme_contrast_test.py`; if the layer cannot be neutralized, keep it and say why.
- The page is 375 px wide without sideways scroll (today it is not).

**Tests:** `test_a_submission_with_several_files_lists_each_one` (Scenario: A submission with several files: a `data-bs-toggle="dropdown"` button and one `dropdown-item` link per file with its href); `test_a_submission_with_one_file_has_a_plain_download_link`; `test_score_cells_drop_the_table_layers` (Scenario: Scores in a striped, hovered table: the CSS rule for the score cells sets the Bootstrap table layer variables); `test_the_submit_forms_keep_their_fields`; `test_the_page_renders_without_submissions_or_tokens`. A node test is needed only if you change script logic; if you do, add one like the existing node harnesses.

- [ ] **Step 1: Write the tests; see them fail**
- [ ] **Step 2: Migrate the page, the macro and their CSS**
- [ ] **Step 3: Run `cmstestsuite/unit_tests/server`: all pass**
- [ ] **Step 4: Browser: both tasks' submissions pages and the open download menu, both themes and widths, compared with `before/`. Check with the DevTools protocol that the computed background of a score cell is the score color in a striped row and under a hovered pointer, in both themes. No console error (the dialog is Task 2). No sideways scroll at 375**
- [ ] **Step 5: Tick 3.1; commit** (`feat(cws): move the submissions page to Bootstrap 5 (#81)`)

### Task 2: Detail dialogs, subtask results and testing page (OpenSpec tasks 3.2 and 3.3)

**Files:**
- Modify: `templates/task_submissions.html` (dialog and its script), `templates/submission_details.html`, `templates/user_test_details.html`, `templates/test_interface.html`, `templates/user_test_row.html`, `static/cws_style.css`
- Test: create `cmstestsuite/unit_tests/server/contest/testing_cws_test.py`; add to `submissions_cws_test.py`

**Interfaces:**
- Dialog markup: `modal fade` > `modal-dialog modal-lg modal-dialog-scrollable` > `modal-content`, header with `<button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="…existing "Close" string…">`, footer button `btn btn-secondary` with `data-bs-dismiss="modal"`. Ids `submission_detail` and `user_test_detail` stay. Opened with `bootstrap.Modal.getOrCreateInstance(el).show()`. The loading, error and loaded states stay.
- Escape closes it (Bootstrap default; do not disable `keyboard`).
- Subtask arrows: replace the `icon-chevron-*` elements with a CSS-drawn arrow in `currentColor` that points right when closed and down when `.open`; decorative (`aria-hidden="true"` or a pseudo-element). The arrow must be visible on `--subtask-bg` in both themes (color-theme: CWS chevrons).
- `testcase-list` keeps getting `table table-bordered table-striped`; its outcome badges keep the outcome colors; wide tables in the dialog scroll by themselves at 375 px (today columns overlap).
- Testing page: `nav nav-tabs` with `nav-item` / `<button type="button" class="nav-link" data-bs-toggle="tab" data-bs-target="#test_<name>">`; the current one `active`; panes `tab-pane` with `active show` on the current. Task names with characters that are special in a CSS selector must still work (task names are restricted by the model; say if a test shows otherwise). Forms and test table as in Task 1; its download menu as in Task 1; the Download button of the output column must stay readable when its menu is open in dark (today it is not).

**Tests:** `test_the_detail_dialogs_can_be_closed` (Scenario: Opening and closing submission details: markup and `getOrCreateInstance`); `test_details_that_cannot_be_loaded_say_so` (Scenario: Details that cannot be loaded: the error branch of the script still writes the message); `test_subtask_arrows_are_drawn_by_the_stylesheet` (Scenario: Expanding a subtask; CWS chevrons: no `icon-` class in the templates; a rule for the closed and the open state using `currentColor`); `test_one_tab_and_one_pane_are_current` (Scenario: Changing tab, with two testable tasks); `test_the_test_details_dialog` (Scenario: Opening user test details). Run the subtask toggle script under node if you change its logic.

- [ ] **Step 1: Write the tests; see them fail**
- [ ] **Step 2: Migrate the dialogs, the details templates and the testing page, with their CSS**
- [ ] **Step 3: Run `cmstestsuite/unit_tests/server`: all pass**
- [ ] **Step 4: Browser, both themes and widths: submission details with a subtask closed and open, close by button and Escape, open a second one; details that fail to load (block the request through the protocol); testing page, change tab, its download menu and dialog; a row updated by polling (change a seeded result in the database while the page is open). No console error; no sideways scroll at 375**
- [ ] **Step 5: Tick 3.2 and 3.3; commit** (`feat(cws): move the detail dialogs and the testing page to Bootstrap 5 (#81)`)
