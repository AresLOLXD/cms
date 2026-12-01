# Theme Script for Bootstrap 5 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `theme.js` also tells Bootstrap 5.3 which theme to draw, through `data-bs-theme`.

**Architecture:** One shared script serves CWS and AWS, and RWS has an identical copy. `data-theme` keeps today's behavior; `data-bs-theme` is always `light` or `dark`, resolved from the choice or from the system preference.

**Tech Stack:** plain browser JavaScript, node harness in `unittest`.

**Spec:** `openspec/changes/cws-bootstrap-5/design.md` (decision 3) and `specs/color-theme/spec.md` in the same folder.

## Global Constraints

- `data-theme` behaves exactly as today: set only for `light` and `dark`, absent for System.
- `data-bs-theme` on `<html>` is `light` or `dark`, set before the body is painted.
- `cmsranking/static/theme.js` stays byte-identical to `cms/server/static/theme.js`.
- Storage that throws must not stop the page; neither must a missing `matchMedia` (light).
- The script sends nothing anywhere (no cookie, no request).
- No other file of CWS, AWS or RWS changes in this group.

## Review Focus

1. A person who picks Dark while storage is blocked, then the system preference changes: the page must stay Dark. Test: `test_a_choice_that_cannot_be_saved_survives_a_system_change`.
2. A browser without `matchMedia`: light, no error. Test: `test_without_match_media_system_is_light`.
3. A saved Light or Dark when the system changes: nothing changes. Test: `test_a_choice_ignores_system_changes`.
4. Going back to System after a choice: `data-bs-theme` takes the current system value, not the one at load. Test: `test_system_takes_the_current_preference`.
5. The RWS copy drifting. Existing test: `test_rws_has_an_identical_copy`.

---

### Task 1: `data-bs-theme` in `theme.js` (OpenSpec task 1.1)

**Files:**
- Modify: `cms/server/static/theme.js`, `cmsranking/static/theme.js` (copy), `cmstestsuite/unit_tests/server/static_theme_js_test.py`, `openspec/changes/cws-bootstrap-5/tasks.md` (tick 1.1)

**Interfaces:**
- Produces: `<html data-bs-theme="light|dark">` on every page that loads the script. Later groups style the CMS dark tokens with `:root[data-bs-theme="dark"]`.
- System preference: `window.matchMedia("(prefers-color-scheme: dark)")`, with a `change` listener added once at load. The listener acts only while the current choice is System. The current choice is the one applied in this page, not what storage answers.

- [ ] **Step 1: Write the failing tests**

Extend `HARNESS`: `window.matchMedia(query)` returns one object `{matches, addEventListener(name, fn)}` for the query above (assert the query string); config gains `"system_dark"` (bool), `"no_match_media"` (bool); a step in `"choices"` of the form `"system:dark"` or `"system:light"` sets `matches` and calls the `change` listener. `out` gains `early_bs` and every entry of `after_choices` gains `bs`. Update the existing expected dictionaries.

| Test | Config | Asserts |
|---|---|---|
| `test_bootstrap_theme_is_set_before_the_dom_is_ready` | saved `dark`/`light`/none, `system_dark` both | `early_bs` is the saved choice, else the system value |
| `test_the_page_follows_a_system_change` (Scenario: The system preference changes while a page is open) | no choice; `system:dark`, `system:light` | `bs` dark then light; `theme` stays null |
| `test_a_choice_ignores_system_changes` | `light`, `system:dark` | `bs` stays light |
| `test_system_takes_the_current_preference` | `dark`, `system:dark`, `system:light`, `system` | last `bs` is light |
| `test_a_choice_that_cannot_be_saved_survives_a_system_change` | `write_throws`; `dark`, `system:light` | `bs` stays dark |
| `test_without_match_media_system_is_light` | `no_match_media` | `early_bs` light, the choices still work |

- [ ] **Step 2: Run and see them fail**

Run: `CMS_CONFIG=$CLAUDE_JOB_DIR/tmp/cms-chartjs.toml $CLAUDE_JOB_DIR/tmp/venv/bin/pytest -p no:cacheprovider cmstestsuite/unit_tests/server/static_theme_js_test.py -q` (no database needed). Expected: the new tests fail on the missing `bs` values.

- [ ] **Step 3: Implement in `theme.js`, update its header comment, copy the file to `cmsranking/static/theme.js`**

- [ ] **Step 4: Run the tests**

The command of Step 2, then the same with `cmstestsuite/unit_tests/server` (all pass), and `cmstestsuite/unit_tests/cmsranking` in a separate pytest process (gevent group; all pass). `npx eslint` on both copies if the repo's config runs; say so if it does not.

- [ ] **Step 5: Tick 1.1 in `tasks.md` and commit**

```bash
git add cms/server/static/theme.js cmsranking/static/theme.js cmstestsuite/unit_tests/server/static_theme_js_test.py openspec/changes/cws-bootstrap-5/tasks.md
git commit -m "feat(theme): set data-bs-theme from the choice or the system preference (#81)"
```
