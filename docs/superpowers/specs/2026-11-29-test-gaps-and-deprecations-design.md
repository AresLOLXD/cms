# Test gaps and deprecated APIs (#24, #25)

## Intent

Close #24 and #25: do what is still worth doing, and say what is not built.
No behaviour that a user can see changes, so there is no OpenSpec change.
Both issues were checked against `main` a8c10974.

## Goals

- Two-phase grading, which production uses, is tested end to end with a real
  Worker, locally and in CI.
- The small test gaps and deprecated APIs that are left are fixed.
- A new deprecation or SQLAlchemy warning from our code fails the unit tests.

## Non-goals (not built)

- **C13**, the functional suite strategy (per-PR subset, nightly full run,
  accept-only mode). The fork uses no pull requests, and a nightly run costs
  CI that the project avoids.
- **N1-C**, "tests for the AWS handlers listed in S4": no list is in the
  repository, and many AWS tests were added since.
- **N6-C** and the **ES `contest_id` filter tests**: already done
  (`ScoringServiceTest` waits for the executor; the sweeper and finalizer
  tests cover the filter).
- **A12**, the shutdown comment in `async_service.py`: it is gone.
- **B13a**, the `None` filename guard in `CWSRequests`: it cannot happen
  today, because the only caller always passes a language.
- No new CI job, matrix entry or push only for CI. No version bump and no
  deploy.

## Constraints

- `Base`, the date helpers and `fsobject.py` also exist upstream. Keep those
  diffs small, to limit conflicts in later upstream syncs.
- The local unit tests use only the `cms-test-pg19` database.
- The local functional run uses the repository's Docker test stack on rootful
  Docker. It starts a temporary PostgreSQL; remove it afterwards and check
  that it is gone. Never run two of these stacks at once.

## Approaches for C8

- **A (chosen): a new functional task.** Task modules may give testcase
  codenames; without them the suite keeps `000`, `001`, ... No existing test
  changes. Cost: one more task and a little CI time.
- **B: reuse `batch_dag`.** It would test two-phase and subtask dependencies
  together, but each of its subtasks has one testcase, so it needs new cases
  and new parameters, and a failure is harder to diagnose.
- Dropped: the load harness as a CI test. It is too heavy.

The user chose A on 2026-11-29.

## Design

### C8: two-phase end to end (L2 and L3 of the backlog register)

- A new task with two `GroupMin` groups and testcase codenames in the
  `<group>-<nn>-<tag>` form (`cms/grading/twophase.py`). One solution fails a
  screening case of one group and passes the screening of the other.
- The test checks the same score with two-phase on and off. With it on, it
  also checks that the other cases of the failed group were skipped, and that
  those of the passing group were evaluated. The score alone proves nothing.
- CI turns two-phase on for the **functional phase only** of one matrix entry:
  `ubuntu:noble` with PostgreSQL 19.0, the closest to production. The unit
  tests and the other entry run as today. The switch is off by default, so a
  local run turns it on explicitly.

### #24, the small items

- **C9:** `_release_while_worker_waits` in `log_test.py` releases the handler
  lock even when an assert fails.
- **C4:** delete `FSObject.get_all` and `FSObject.delete_all`. They have no
  callers, and one deletes every stored file.
- **R-M2:** `handlers_schedule_rpc_test.py` also covers the refused cases
  (`UnacceptableSubmission`, user test, token: no RPC is sent) and that the
  commit comes before the RPC.
- **R-N1:** the docstring of `basehandler_schedule_rpc_test.py` names
  `CommonRequestHandler`.
- **R-N3:** `cws_submit_language_test.py` works on copies of the shared
  `Tests.ALL_TESTS` objects.

### #25

- **B6a/B6b:** build `Base` without
  `sqlalchemy.ext.declarative.as_declarative`, keeping the custom `__init__`.
  The mappings and the schema do not change.
- **C5:** replace every `utcnow` and `utcfromtimestamp` (`cmscommon/datetime.py`,
  `SetupDB.py`, `RankingWebServer.py`, `testrunner.py`, `contest_test.py`).
  The results stay naive UTC.
- **B8:** delete the `auth_middleware`/`auth_handler` hook in
  `web_service.py`, `web_rpc.py` and `cms/server/util.py`, with the tests
  that only cover it. The test that uses the hook to observe the client IP
  behind a proxy keeps that coverage another way.
- **R-N2:** annotate `CommonRequestHandler.schedule_rpc`.
- **D1-C:** a targeted pytest filter turns `DeprecationWarning` and SQLAlchemy
  `SAWarning` caused by our code into errors; warnings from libraries stay
  warnings. A temporary canary (or a test) must show that the filter catches
  both kinds, because the module a warning is attributed to is not always the
  caller. First measure how many such warnings the three unit test groups
  print today. **If fixing them is much more than a few small edits, stop and
  ask the user.**

## Done when

- The three unit test groups pass locally on PostgreSQL 19, apart from known
  local-only failures, and `pyflakes` is clean.
- The functional suite passes locally with two-phase off and on.
- With two-phase on and its gating broken on purpose, the new test fails.
- After the push, both CI entries and the docs build are green. Then #24 and
  #25 are closed with a comment that lists what was not built.

## Left to the builder

The task's name, data and language, how a task module declares codenames, the
name of the CI switch and how it reaches the test configuration, the exact
form of the new `Base` and of the warning filter.
