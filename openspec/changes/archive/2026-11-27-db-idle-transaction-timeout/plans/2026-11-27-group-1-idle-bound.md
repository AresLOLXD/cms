# Group 1: The idle bound of the services — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** The long-running CMS services start every PostgreSQL connection with `idle_in_transaction_session_timeout=120s`; no other program does.

**Architecture:** `with_connection_defaults()` already builds one `options` string for every connection path. It adds a second `-c` switch when the program name's first word is in a frozen set of service names. One ProxyService path commits before a long idle stretch.

**Tech Stack:** Python 3.12, SQLAlchemy 2.0, psycopg2 and psycopg 3, pytest, PostgreSQL 19.

**Spec:** `openspec/changes/db-idle-transaction-timeout/specs/db-idle-transaction-timeout/spec.md` and `design.md` next to it. Read both.

## Global Constraints

- Value: `idle_in_transaction_session_timeout=120000` (milliseconds); `SHOW` prints `2min`.
- Service names, exactly: `cmsContestWebServer`, `cmsAdminWebServer`, `cmsEvaluationService`, `cmsScoringService`, `cmsProxyService`, `cmsWorker`, `cmsTelegramBot`.
- Merge order of `options`: CMS defaults, then `PGOPTIONS`, then the URL's `options`; the last one wins.
- No new config key, environment variable or `pool_pre_ping`.
- Code, comments and commit messages in English; Conventional Commits; reference `(#39)`; docstrings in the project format; no pyflakes warnings.
- Every spec scenario has a test with a `# Scenario: <name>` comment, copied exactly.

## Review Focus

- A service started by an absolute path with a shard and `-c 1` (as supervisord and ResourceService do) must still match: the match is on the basename of `argv[0]`.
- `python -m cmscontrib.DumpExporter` started by AWS must not match, although its parent is cmsAdminWebServer.
- A URL that already sets `options` must keep the idle bound unless it sets that parameter.
- A `Session` whose transaction PostgreSQL ended must be usable again after `rollback()`: ES and ScoringService reuse patterns must not stay broken.
- ProxyService: the commit must not skip the "not sent to any ranking" early return or reorder the log line.

---

### Task 1.1: The service set and the default option

**Files:**
- Modify: `cms/db/connect_options.py`
- Test: `cmstestsuite/unit_tests/db/connect_options_test.py`

**Interfaces:**
- Produces: `IDLE_IN_TRANSACTION_TIMEOUT_MS: int = 120000` and `IDLE_BOUND_PROGRAMS: frozenset[str]` in `cms.db.connect_options`. `with_connection_defaults(url: URL) -> URL` keeps its signature and reads the module's `PROGRAM_NAME` at call time.

- [ ] **Step 1: Write the failing tests.**
  - Unit (no server): patch `cms.db.connect_options.PROGRAM_NAME` to `"cmsEvaluationService 0"` and to each name of the set: the `options` of `with_connection_defaults(url)` equal `"-c lock_timeout=30000 -c idle_in_transaction_session_timeout=120000"` (no `PGOPTIONS`).
  - `# Scenario: A command line tool gets no idle bound`: for `cmsCleanFiles`, `cmsImportContest`, `cmsRemoveContest`, `""`, `options == "-c lock_timeout=30000"`.
  - `# Scenario: Every service connection starts with the idle bound`: run a subprocess whose script file is named `cmsEvaluationService` in a temporary directory (so the real import-time name is used, with arguments `0 -c 1`), same interpreter and `CMS_CONFIG`, `PGOPTIONS` unset. It prints `SHOW idle_in_transaction_session_timeout` for the sync engine, the async engine, `custom_psycopg2_connection()`, a `LargeObject` connection (unlink it) and, after `cms.io.PsycoGevent.make_psycopg_green()`, a new green connection. Every line is `2min`.
  - `# Scenario: The dump export of AWS gets no idle bound`: run a subprocess with `python -m <temporary module>` (as `exportjobs._build_argv` runs `cmscontrib.DumpExporter`) that imports `cms.db` and prints the setting; it is `0` (the server default of the test database).
  - `# Scenario: PGOPTIONS and the URL's options beat the idle default`: under a patched service name, `PGOPTIONS="-c idle_in_transaction_session_timeout=5000"` gives `5s` on `custom_psycopg2_connection()`; adding URL `options=-c idle_in_transaction_session_timeout=9000` gives `9s`.
  - Pin test: load `docker/generate_config.py` with `importlib.util.spec_from_file_location`, generate the supervisord configuration with the Telegram variables and the other required variables set (see `docker/test_generate_config.py`), take the first word of every `command=`, and assert that this set minus `{"cmsLogService", "cmsResourceService", "cmsWatchdog"}` equals `IDLE_BOUND_PROGRAMS`.
- [ ] **Step 2: Run the file; the new tests fail** (`ImportError` on the new names).
- [ ] **Step 3: Implement.** Match `PROGRAM_NAME.split(" ", 1)[0]` (empty name: no match). Update the module docstring and the one of `with_connection_defaults`. The existing tests (`EXPECTED_DEFAULTS`, `PGOPTIONS is merged`) run under pytest's name and must pass unchanged.
- [ ] **Step 4: Run the file; all pass.**
- [ ] **Step 5: Commit** `feat(db): bound idle transactions of the services (#39)`.

### Task 1.2: The bound fires and the service recovers

**Files:**
- Test: `cmstestsuite/unit_tests/db/connect_options_test.py`
- Modify only if a test fails: `cms/db/connect_options.py` (`is_disconnect`)

**Interfaces:**
- Consumes: `with_connection_defaults`, `is_disconnect`.

- [ ] **Step 1: Write the tests**, with a URL whose `options` set `idle_in_transaction_session_timeout=1000`, so the engine is the test's own (`create_engine(with_connection_defaults(url))`, disposed in cleanup).
  - `# Scenario: An idle transaction is ended and its locks are released`: a `Session` runs `SELECT pg_advisory_xact_lock(3941)`, then the test sleeps about 2 s; another connection gets `True` from `pg_try_advisory_xact_lock(3941)`.
  - `# Scenario: The next session of a service works after an idle kill`: the first session's next `execute` raises, and `is_disconnect(error)` is true; after `rollback()` the same `Session` runs `SELECT 1`, and so does a new one. Also cover the case where the next call after the kill is `commit()`. Repeat with `create_async_engine(with_connection_defaults(...))` and `AsyncSession` (build the async URL as `cms.db.async_session` does).
  - Same scenario: `SessionGen`'s exit rollback after a kill, with a block that succeeds, logs at most one WARNING and does not raise (use a short-bound engine, or `log_rollback_error` with the real error).
- [ ] **Step 2: Run.** Expected: PASS on the current `is_disconnect`. If an assertion on `is_disconnect` fails, print the driver error, SQLSTATE and `connection_invalidated`, and extend the rule as narrowly as possible (SQLSTATE `25P03` only). Report what you observed for each driver either way.
- [ ] **Step 3: Commit** `test(db): the idle bound frees locks and the next session works (#39)`.

### Task 1.3: The kill switch

**Files:**
- Modify: `cmstestsuite/unit_tests/db/connect_options_test.py` (`KILL_SWITCH`)
- Modify: the comment or docstring text in `cms/db/connect_options.py` that quotes the suffix

- [ ] **Step 1: Test.** `# Scenario: The kill switch turns off both bounds`: under a patched service name, with `with_kill_switch(url)`, `SHOW lock_timeout` and `SHOW idle_in_transaction_session_timeout` are both `0` on `custom_psycopg2_connection()` and on a sync engine built from `with_connection_defaults`. It fails while `KILL_SWITCH` lacks the new item.
- [ ] **Step 2:** `KILL_SWITCH` ends in `&options=-c%20lock_timeout%3D0%20-c%20idle_in_transaction_session_timeout%3D0`. Update the existing tests that pin the old string. Do not edit `docs/` (group 3 does).
- [ ] **Step 3: Run the file; all pass. Commit** `test(db): the kill switch turns off the idle bound too (#39)`.

### Task 1.4: ProxyService does not idle across a reinitialization

**Files:**
- Modify: `cms/service/ProxyService.py`, `_dataset_updated_sync` (about line 2107)
- Test: `cmstestsuite/unit_tests/service/proxyservice_groups_test.py` (or a new `proxyservice_dataset_idle_test.py` beside it, if its harness does not fit)

- [ ] **Step 1: Write the failing test.** `# Scenario: A slow ranking reinitialization does not lose the new scores`: a task with one scored, official submission of a visible participation; the session that `_dataset_updated_sync` opens has `idle_in_transaction_session_timeout` of 1 s; `_reinitialize_sync` is replaced by a 2 s sleep. Assert that the submission's score operations are enqueued. It must fail without the fix.
- [ ] **Step 2: Run it; it fails** with the lost-connection error.
- [ ] **Step 3: Implement:** `session.commit()` right before `self._reinitialize_sync()`, with a one-line comment saying why.
- [ ] **Step 4: Run the ProxyService tests; all pass. Commit** `fix(proxy): end the transaction before reinitializing the rankings (#39)`.

Tick tasks 1.1-1.4 in `openspec/changes/db-idle-transaction-timeout/tasks.md` as each one is done, in the same commit.
