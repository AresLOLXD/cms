# CWS Bootstrap 5 Whole-Change Checks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pin that no Bootstrap 2 markup comes back, and check the whole CWS in a browser against the spec.

**Architecture:** One static guard test, then a browser pass with the seeded environment of group 2. OpenSpec task 5.3 needs no change: `git grep` finds no mention of Bootstrap or of the removed files under `docs/` outside `docs/superpowers/`, and the repository has no image there. Task 5.4 (verification) is run by the controller.

**Tech Stack:** `unittest`/pytest, the installed Flatpak Chromium over the DevTools protocol.

**Spec:** `openspec/changes/cws-bootstrap-5/` (`design.md`, `specs/cws-page-behavior/spec.md`, `specs/color-theme/spec.md`); `openspec/specs/color-theme/spec.md`; `openspec/specs/controls-menu/spec.md`.

## Global Constraints

- CWS on Bootstrap 5.3.9, jQuery 3.7.1, no jQuery Migrate, no page loads from another host.
- No change to Python handlers, `cms/grading/`, AWS or RWS templates and styles, or visible texts.

## Review Focus

1. A Bootstrap 2 class added later by a template or a script must fail the suite. Task 1.
2. Bootstrap's own colors below 4.5:1 for text, links or states that CWS shows, in either theme. Task 2.
3. A successful "Join" registration, never run so far. Task 2.
4. An open download menu under a notice. Task 2.
5. AWS and RWS, which share `theme.js`. Task 2.

---

### Task 1: Guard against Bootstrap 2 markup (OpenSpec task 5.1)

**Files:**
- Create: `cmstestsuite/unit_tests/server/contest/no_bootstrap2_cws_test.py`
- Modify: `openspec/changes/cws-bootstrap-5/tasks.md` (tick 5.1 and 5.3)

**Interfaces:**
- Scans `cms/server/contest/templates/**/*.html` and `cms/server/contest/static/{cws_utils.js,cws_style.css}`. Not the vendored files.
- Fails on: `data-toggle=`, `data-dismiss=` (without `bs-`), and as class tokens (in `class="…"`, in `addClass`/`removeClass`/`toggleClass`/`hasClass` strings, in HTML strings built by scripts, and as CSS class selectors for `cws_style.css`): `span1`..`span12`, `row-fluid`, `control-group`, `control-label`, `controls`, `form-horizontal`, `input-xlarge`, `help-block`, `hero-unit`, `well`, `nav-list`, `nav-header`, `navbar-inner`, `navbar-fixed-top`, `brand`, `pull-right`, `pull-left`, `btn-large`, `alert-error`, `alert-block`, `label-warning`, `caret`, `page-header`, `icon-*`, a bare `hide`.
- A class the CMS itself defines and still uses must not trip the test; if one of the names above is such a class, report it instead of weakening the test silently.

**Tests:** `test_no_bootstrap2_markup_is_left` over the files; `test_the_guard_catches_old_markup` feeding the checker one sample of each kind (template attribute, class token, script string, CSS selector) and one allowed look-alike (`controls_menu`, `controls_panel`, `data-bs-toggle`).

- [ ] **Step 1: Write both tests; check `test_no_bootstrap2_markup_is_left` fails when `<div class="span3">` is added to a template, then restore**
- [ ] **Step 2: Run `cmstestsuite/unit_tests/server`: all pass; `uvx -q pyflakes cmstestsuite/unit_tests/server`: only the warning in `contest/authentication_test.py`**
- [ ] **Step 3: Tick 5.1 and 5.3; commit** (`test(cws): fail on Bootstrap 2 markup in CWS (#81)`)

### Task 2: Browser pass over the whole CWS (OpenSpec task 5.2)

**Files:** nothing in the repository except ticking 5.2, and only when everything passes. Findings are reported, not fixed.

- [ ] **Step 1: `up.sh`, then the whole `shots.mjs` capture into `after/`: every page, both themes, 1280 and 375. Look at every screenshot and compare with `before/`: missing content, lost controls, overlaps, clipped or unreadable text**
- [ ] **Step 2: Drive every Scenario of `specs/cws-page-behavior/spec.md`, `specs/color-theme/spec.md` and `openspec/specs/controls-menu/spec.md` that concerns CWS, each with its observed result. Include a successful "Join", an open download menu while a notice is on screen, "CWS without scripts" with the system in dark, a system preference change while a page is open, the Spanish interface, and a middle width (800 px)**
- [ ] **Step 3: Measure contrast from computed styles, in both themes, of the Bootstrap colors CWS shows: body and muted text, links, nav entries and headings, buttons of every variant in use (enabled and disabled), alerts of every kind, badges, table text, form fields, hints and validation messages. List every pair below 4.5:1 (disabled controls apart)**
- [ ] **Step 4: Open the AWS overview and resources pages and one RWS page in both themes: unchanged look, no console error**
- [ ] **Step 5: No console error on any CWS page or interaction, apart from the expected 404 and the known `pattern` message on the registration form. `down.sh`. Report; tick 5.2 and commit only if nothing needs a fix**
