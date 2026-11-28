# Group 2: The watchdog's lock-wait hold — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** cmsWatchdog's H3 hold applies again under `lock_timeout=30s`.

**Architecture:** One constant, its boundary tests and a test that pins it against the lock bound.

**Spec:** `openspec/changes/db-idle-transaction-timeout/specs/db-lock-timeout/spec.md` and `design.md`.

## Global Constraints

- `LOCK_WAIT_S = 15.0`; `CYCLE_S = 15.0` and `LOCK_TIMEOUT_MS = 30000` stay.
- H3 applies to a statement age strictly greater than `LOCK_WAIT_S`.
- Code and commits in English, Conventional Commits, `(#39)`, no pyflakes warnings.

## Review Focus

- Any other reader of `LOCK_WAIT_S`, or a "30 s" in a watchdog alert, hint or docstring, that would now be wrong.

---

### Task 2.1: Lower the hold age

**Files:**
- Modify: `cms/watchdog/policy.py` (`LOCK_WAIT_S`, about line 95)
- Test: `cmstestsuite/unit_tests/watchdog/policy_liveness_test.py` (H3 tests, about lines 380-480)

- [ ] **Step 1: Write and update the tests.**
  - `# Scenario: A lock wait older than 15 seconds holds the restart`: a tripped program with a waiter of `query_age_s=20.0` is held by H3, and the alert names the waiter and its blocker.
  - `# Scenario: A younger lock wait holds nothing`: `query_age_s=15.0` does not hold (move the existing 30.0 boundary case).
  - `# Scenario: The hold age leaves one cycle before the lock bound`: `self.assertLessEqual(policy.LOCK_WAIT_S + policy.CYCLE_S, LOCK_TIMEOUT_MS / 1000)`, importing `LOCK_TIMEOUT_MS` from `cms.db.connect_options` (follow how the tests already pin `POOL_TIMEOUT_S`).
- [ ] **Step 2: Run** `pytest cmstestsuite/unit_tests/watchdog/`; the new tests fail.
- [ ] **Step 3: Set `LOCK_WAIT_S = 15.0`** with a comment line saying it must stay one cycle under the lock bound.
- [ ] **Step 4: Run the watchdog tests; all pass.** Tick task 2.1 in `tasks.md`. **Commit** `fix(watchdog): hold for lock waits under the 30 s lock bound (#39)`.
