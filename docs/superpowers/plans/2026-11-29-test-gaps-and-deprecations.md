# Test Gaps and Deprecated APIs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close #24 and #25: fix the remaining test gaps and deprecated APIs, and test two-phase grading end to end with a real Worker.

**Architecture:** Independent cleanups first, then a pytest warning filter (after the cleanups, so there are fewer warnings to fix). Last, a functional task whose testcase codenames trigger two-phase gating, with two-phase switched on for the functional phase of one CI entry.

**Tech Stack:** Python 3.12 (CI also 3.13), pytest 9.0.2, SQLAlchemy 2.0.54, Tornado 6.5.10, Docker Compose, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-11-29-test-gaps-and-deprecations-design.md`

## Global Constraints

- No behaviour that a user can see changes.
- Not built: C13, N1-C, the `None` filename guard in `CWSRequests`, the `async_service.py` comment. No new CI job or matrix entry, no push only for CI, no version bump, no deploy.
- `Base`, the date helpers and `fsobject.py` also exist upstream: keep those diffs small.
- Code, comments and commit messages in English. Conventional Commits, ending with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Ponytail: the smallest complete change; reuse before adding; no option or config nobody asked for; one test for new logic; a `shortcut:` comment for a known limit. Touch only what the task needs.
- Branch `chore/test-gaps-and-deprecations`, in the main checkout. Do not push.
- Before searching or reading code, run `graphify query "<question>"`.
- Database: **only** the container `cms-test-pg19` (PostgreSQL 19.0, `127.0.0.1:55440`), with a database of your own ending in `fortesting`. Do not start, stop or remove any other database server or container (Task 7 is the one exception, for the repository's Docker test stack). Never kill processes by pattern.
- One pytest process at a time. Never run all unit tests in one process: use the three groups in `docker/_cms-test-internal.sh`.
- `schema_diff_test` may fail locally because of the host's `pg_dump` version; Task 7 covers it in Docker.

### Test environment (once, before Task 1)

```bash
podman start cms-test-pg19
podman exec cms-test-pg19 createdb -U cmsuser cmscleanupfortesting
uv venv -q --python 3.12 .superpowers/venv
uv pip install -q --python .superpowers/venv/bin/python -c constraints.txt -e ".[devel]"
mkdir -p .superpowers/cleanup
sed 's|cmsuser:your_password_here@localhost:5432/cmsdb"|cmsuser:cmsuser@127.0.0.1:55440/cmscleanupfortesting"|' config/cms.sample.toml > .superpowers/cleanup/cms.toml
export CMS_CONFIG=$PWD/.superpowers/cleanup/cms.toml
.superpowers/venv/bin/python -c "from cms.db import init_db; init_db()"
```

Below, `pytest` means `.superpowers/venv/bin/python -m pytest` with `CMS_CONFIG` exported. Lint with `uvx -q pyflakes <changed files>`.

## Review Focus

1. A warning that appears only on Python 3.13 or with CMS installed in Docker, not in the local venv: both CI entries must pass locally before the push. Pinned by Task 7, Steps 5 and 6.
2. A misspelled CI switch (`TEST_TWO_PHASE=yes`, `True`) must stop the run, not silently test with two-phase off. Pinned by Task 7, Step 3.
3. The two-phase switch must not reach the unit tests. Pinned by Task 7, Step 1 (applied after the last unit group).
4. Without the auth hook, AWS's RPC-over-HTTP must still refuse an unauthorized call. Pinned by Task 3, Step 5.
5. With the new `Base`, a model must still refuse an unknown constructor argument through CMS's own `__init__`. Pinned by Task 4, Step 1.

---

### Task 1: Small test-suite fixes (C9, R-N1, R-N3)

**Files:**
- Modify: `cmstestsuite/unit_tests/log_test.py` (`_release_while_worker_waits`)
- Modify: `cmstestsuite/unit_tests/server/admin/basehandler_schedule_rpc_test.py` (docstring)
- Modify: `cmstestsuite/unit_tests/cws_submit_language_test.py` (`TestFunctionalTestsSubmitPath`)

- [ ] **Step 1: Write the failing test for R-N3** in `TestFunctionalTestsSubmitPath`

```python
    def test_shared_test_objects_are_not_modified(self):
        from cmstestsuite import Tests
        before = [(dict(t.submission_id), dict(t.user_test_id))
                  for t in Tests.ALL_TESTS]
        test = self.language_less_tests()[0]
        test.submit(self.TASK_ID, self.USER_ID, None)
        test.submit_user_test(self.TASK_ID, self.USER_ID, None)
        self.assertEqual(
            [(t.submission_id, t.user_test_id) for t in Tests.ALL_TESTS],
            before)
```

- [ ] **Step 2: Run it.** `pytest cmstestsuite/unit_tests/cws_submit_language_test.py -v`. Expected: the new test FAILS.
- [ ] **Step 3: Make `self.tests` a list of copies.** `copy.copy` each test and give each copy new empty `submission_id` and `user_test_id` dicts (a shallow copy shares them; do not deep-copy `framework`).
- [ ] **Step 4: C9.** In `_release_while_worker_waits`, release the handler lock in a `finally` that covers the asserts made while it is held. The normal path still releases it exactly once, before the method returns.
- [ ] **Step 5: Check C9 by hand.** Temporarily change `assertFalse(finished.wait(0.3), ...)` to `assertTrue`, run `pytest cmstestsuite/unit_tests/log_test.py`: the two lock tests FAIL and the run ends without hanging. Revert.
- [ ] **Step 6: R-N1.** The docstring of `basehandler_schedule_rpc_test.py` names `CommonRequestHandler.schedule_rpc()`.
- [ ] **Step 7: Run** both test files and `basehandler_schedule_rpc_test.py`. Expected: PASS.
- [ ] **Step 8: Commit** `test: fix a lock leak and shared state in two test files (#24)`

### Task 2: Refused requests and commit order of the CWS RPCs (R-M2)

**Files:**
- Modify: `cmstestsuite/unit_tests/server/contest/handlers_schedule_rpc_test.py`

**Interfaces:**
- Consumes: `TestHandlersAwaitTheirRpcs.make_handler(handler_cls)`. The handlers need `notify_error` and `notify_warning` mocked.

The behaviour already exists, so these tests pass at once; Step 3 proves they can fail.

- [ ] **Step 1: Add the refusal tests.** Each uses `patch` on the same names as the happy-path tests, and asserts with `remote.assert_not_called()` (the call is recorded synchronously, so no waiting).

| Test | Setup | Also assert |
|---|---|---|
| `test_refused_submission_sends_no_rpc` | `accept_submission` raises `UnacceptableSubmission("subject", "text")` | `notify_error` called |
| `test_refused_api_submission_sends_no_rpc` | same, in `api` | `handler.json` called with `({"error": "subject", "details": "text"}, 422)` |
| `test_refused_user_test_sends_no_rpc` | `accept_user_test` raises `UnacceptableUserTest("subject", "text")` | `notify_error` called |
| `test_forbidden_user_test_sends_no_rpc` | `accept_user_test` raises `TestingNotAllowed` | `tornado.web.HTTPError` 404 |
| `test_disabled_testing_sends_no_rpc` | `r_params["testing_enabled"] = False` | `tornado.web.HTTPError` 404 |
| `test_refused_token_sends_no_rpc` | `accept_token` raises `UnacceptableToken("subject", "text")` | `notify_error` called |

- [ ] **Step 2: Add one order test per handler** (`SubmitHandler`, `ApiSubmitHandler`, `UserTestHandler`, `UseTokenHandler`), named `test_<handler>_commits_before_the_rpc`. An `AsyncMock` side effect runs only after `post()` returns, so it cannot show the order. Record the **call** instead:

```python
        calls = []

        async def sent():
            pass

        def remote(**kwargs):
            calls.append("rpc")
            return sent()

        handler.sql_session.commit.side_effect = lambda: calls.append("commit")
        ...
        self.assertEqual(calls, ["commit", "rpc"])
```

Wait until the scheduled coroutine has run before the test ends, so that no "never awaited" warning remains.

- [ ] **Step 3: Prove they can fail.** Temporarily move `schedule_rpc(...)` above `sql_session.commit()` in `SubmitHandler`: its order test and its refusal test must FAIL. Revert; `git diff cms/` must be empty.
- [ ] **Step 4: Run** `pytest cmstestsuite/unit_tests/server/contest/handlers_schedule_rpc_test.py -v`. Expected: PASS, no `RuntimeWarning`.
- [ ] **Step 5: Commit** `test(cws): cover refused requests and the commit before the RPC (#24)`

### Task 3: Delete dead code, annotate `schedule_rpc` (B8, C4, R-N2)

**Files:**
- Modify: `cms/io/web_service.py` (docstring and `auth_middleware` lines of `WebService`)
- Modify: `cms/io/web_rpc.py` (the `auth_handler` block of `RPCHandler.post` and its comment)
- Modify: `cms/server/util.py` (`CommonRequestHandler.prepare` and its docstring; `schedule_rpc` signature)
- Modify: `cms/db/fsobject.py` (delete `FSObject.get_all` and `FSObject.delete_all`, and the imports they leave unused)
- Modify: `cmstestsuite/unit_tests/io/web_rpc_test.py`, `server/util_test.py`, `server/admin/server_test.py`, `server/contest/handlers_schedule_rpc_test.py`

**Interfaces:**
- Produces: `def schedule_rpc(self, remote_method: Callable[..., Coroutine[Any, Any, object]], **kwargs: object) -> None`

- [ ] **Step 1: Delete the hook** in the three `cms/` files. `prepare()` keeps `super().prepare()`, the event loop capture and the `Cache-Control` header. Keep the `HTTPError` import (other code uses it).
- [ ] **Step 2: Delete the tests that only cover the hook:** the three `*auth_handler*` tests in `web_rpc_test.py`; `AuthExtensionPointTest` and `AuthHandlerObservesResolvedIpTest` in `util_test.py`. `PrepareResolvesRemoteIpTest` already covers the client IP behind a proxy: keep it, and drop "downstream auth handler" from its docstring. Remove `auth_handler=...` from the remaining mocks. In `server_test.py`, `test_constructs_without_raising` just constructs `AdminWebServer(0)`; update the class docstring so it still says why.
- [ ] **Step 3: C4 and R-N2.** Delete the two methods; add the annotation above.
- [ ] **Step 4: Check nothing is left.** `grep -rn "auth_middleware\|auth_handler\|get_all\b\|delete_all" cms cmscommon cmscontrib cmsranking cmstestsuite`. Expected: no output. `pyflakes` on the changed files: clean.
- [ ] **Step 5: Run** `pytest cmstestsuite/unit_tests/io cmstestsuite/unit_tests/server`. Expected: PASS, including the `rpc_auth` refusal tests of `web_rpc_test.py` and `server/admin/rpc_authorization_test.py`.
- [ ] **Step 6: Run** `pytest cmstestsuite/unit_tests/db` without `rankinggroup_test.py` (`--ignore=cmstestsuite/unit_tests/db/rankinggroup_test.py`). Expected: PASS apart from `schema_diff_test`.
- [ ] **Step 7: Commit** `refactor: drop the unused auth hook and file store helpers (#24, #25)`

### Task 4: `Base` and naive UTC dates (B6a/B6b, C5)

**Files:**
- Modify: `cms/db/base.py` (import and the block that applies the decorator, with its comments)
- Modify: `cmscommon/datetime.py` (`make_datetime`), `cmscontrib/SetupDB.py`, `cmsranking/RankingWebServer.py` (two places), `cmstestsuite/testrunner.py`, `cmstestsuite/unit_tests/server/admin/contest_test.py`
- Test: `cmstestsuite/unit_tests/db/base_test.py`, `cmstestsuite/unit_tests/cmscommon/datetime_test.py` (both exist)

- [ ] **Step 1: Write the `Base` test** (it passes before and after; it pins the constructor)

```python
    def test_unknown_constructor_argument_is_refused_by_set_attrs(self):
        # SQLAlchemy's default constructor also raises TypeError, so the
        # message is what tells that CMS's own __init__ is still in place.
        with self.assertRaisesRegex(TypeError, "set_attrs"):
            Contest(unknown_field=1)
```

- [ ] **Step 2: Write the date test**

```python
    def test_make_datetime_returns_naive_utc_without_warnings(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error", DeprecationWarning)
            now = make_datetime()
            epoch = make_datetime(0)
            then = make_datetime(1_700_000_000.5)
        self.assertIsNone(now.tzinfo)
        self.assertEqual(epoch, datetime(1970, 1, 1))
        self.assertEqual(then, datetime(2023, 11, 14, 22, 13, 20, 500000))
        self.assertAlmostEqual(
            make_timestamp(now), time.time(), delta=5)
```

- [ ] **Step 3: Run both.** Expected: the date test FAILS on Python 3.12 with `DeprecationWarning`; the `Base` test passes.
- [ ] **Step 4: Change `Base`** to `registry(metadata=metadata).as_declarative_base()(Base)` (`from sqlalchemy.orm import registry`). Keep the `TYPE_CHECKING` guard and the restoring of `_original_init`.
- [ ] **Step 5: Replace the date calls.** `make_datetime` uses `datetime.now(timezone.utc)` and `datetime.fromtimestamp(ts, timezone.utc)`, each with `.replace(tzinfo=None)`. `SetupDB.py`, `testrunner.py` and `contest_test.py` call `make_datetime()`. **`cmsranking` must not import `cmscommon.datetime`:** it imports `babel`, which `docker/Dockerfile.ranking` does not install. There, use `datetime.fromtimestamp(..., timezone.utc).replace(tzinfo=None, microsecond=0)`.
- [ ] **Step 6: Check.** `grep -rn "utcnow\|utcfromtimestamp\|ext\.declarative" cms cmscommon cmscontrib cmsranking cmstestsuite`. Expected: no output.
- [ ] **Step 7: Run** the two test files, `pytest cmstestsuite/unit_tests/db --ignore=cmstestsuite/unit_tests/db/rankinggroup_test.py` and, in a second process, `pytest cmstestsuite/unit_tests/cmsranking`. Expected: PASS apart from `schema_diff_test`.
- [ ] **Step 8: Commit** `refactor: replace deprecated declarative and datetime calls (#25)`

### Task 5: Warnings from our code are errors in pytest (D1-C)

**Files:**
- Modify: `pyproject.toml` (`[tool.pytest.ini_options]`)
- Create: `cmstestsuite/unit_tests/warning_filter_test.py`
- Modify: whatever Step 1 finds, within the stop rule

- [ ] **Step 1: Measure.** Run the three groups of `docker/_cms-test-internal.sh` (same file lists, no coverage options), each with output saved under `.superpowers/cleanup/`. From the warnings summaries, list every distinct `DeprecationWarning` or `SAWarning` whose reported file is in `cms`, `cmscommon`, `cmscontrib`, `cmsranking` or `cmstestsuite`: file, line, message, count.

**Stop rule (the spec asks to consult the user):** if there are more than 10 distinct source lines, or any fix would change behaviour or a dependency, change nothing, report BLOCKED with the list.

- [ ] **Step 2: Write the canary test**

```python
class WarningFilterTest(unittest.TestCase):
    """The ini filter must catch warnings attributed to our modules."""

    def test_our_deprecation_warning_is_an_error(self):
        with self.assertRaises(DeprecationWarning):
            warnings.warn("canary", DeprecationWarning)

    def test_our_sqlalchemy_warning_is_an_error(self):
        # sqlalchemy.util.warn attributes the warning to its caller.
        with self.assertRaises(sqlalchemy.exc.SAWarning):
            sqlalchemy.util.warn("canary")

    def test_a_library_warning_stays_a_warning(self):
        warnings.warn_explicit(
            "canary", DeprecationWarning, "x.py", 1, module="some_library")
```

- [ ] **Step 3: Run it.** Expected: the first two FAIL, the third passes.
- [ ] **Step 4: Add `filterwarnings`** with two entries, `error::DeprecationWarning:` and `error::sqlalchemy.exc.SAWarning:`, both followed by the module regex `(cms|cmscommon|cmscontrib|cmsranking|cmstestsuite)(\.|$)` (ini filters are regexes; the ending keeps the `cms_rekarel` plugin out). Add a one-line comment saying so.
- [ ] **Step 5: Fix the warnings of Step 1** at their source. No `ignore` filters and no `warnings.catch_warnings` to hide them.
- [ ] **Step 6: Run** the canary, then the three groups. Expected: PASS apart from `schema_diff_test`.
- [ ] **Step 7: Commit** `test: fail on deprecation and SQLAlchemy warnings from our code (#25)`

### Task 6: Functional task for two-phase screening (C8)

**Files:**
- Modify: `cmstestsuite/functionaltestframework.py` (`add_testcase`), `cmstestsuite/testrunner.py` (the loop over `task_module.test_cases`)
- Modify: `cmstestsuite/web/AWSRequests.py` (`AWSSubmissionViewRequest.get_submission_info`)
- Modify: `cmstestsuite/Test.py`, `cmstestsuite/Tests.py`
- Create: `cmstestsuite/tasks/batch_screening/__init__.py`, `data/1.in` … `data/6.in`, `data/1.out` … `data/6.out`
- Test: `cmstestsuite/unit_tests/functional_screening_test.py`

**Interfaces:**
- Produces: `add_testcase(self, task_id, num, input_file, output_file, public, codename: str | None = None)`; without a codename it sends `"%03d" % num`.
- Produces: a task module may define `testcase_codenames: list[str]`, parallel to `test_cases`.
- Produces: each entry of `get_submission_info()["evaluations"]` gains `"codename"`, taken from the `id="eval_outcome_<codename>"` attribute (`cms/server/admin/templates/submission.html`).
- Produces: `class CheckScreeningEvaluations(Check)` with `__init__(self, expected: dict[str, tuple[float, str]], skipped_with_two_phase: set[str])`. `check(result_info)` reads `FunctionalTestFramework().get_cms_config().get("global", {}).get("two_phase_evaluation", False)`. It raises `TestFailure` unless the codenames are exactly the keys of `expected` and each has the expected outcome (as float) and contains the expected text. With two-phase on, each codename in `skipped_with_two_phase` must instead have outcome `0.0` and the text `Skipped after screening phase failure`.

**The task:** `task_info` as in `tasks/batch_dag` (Batch, `diff`, stdio), with `name` `batchscreening`, its own title, `submission_format` `batchscreening.%l`, `score_type` `GroupMin`, parameters `[[40, 3], [60, 3]]`. The existing `half-correct-stdio` solution answers wrongly only for even inputs. `n.in` holds the input, `n.out` holds `correct <input>`; all testcases are public.

| File | Input | Codename | Two-phase off | Two-phase on |
|---|---|---|---|---|
| 1 | 1 | `s1-00-sample` | 1.0 correct | 1.0 correct |
| 2 | 2 | `s1-01-scr` | 0.0 wrong | 0.0 wrong |
| 3 | 3 | `s1-02-normal` | 1.0 correct | **0.0 skipped** |
| 4 | 5 | `s2-00-sample` | 1.0 correct | 1.0 correct |
| 5 | 7 | `s2-01-scr` | 1.0 correct | 1.0 correct |
| 6 | 9 | `s2-02-normal` | 1.0 correct | 1.0 correct |

"correct" is `Output is correct`, "wrong" is `Output isn't correct`. The score is 60/100 in both modes.

The test in `Tests.py`, next to the DAG tests: `Test('half-correct-screening', task=batch_screening, filenames=['half-correct-stdio.%l'], languages=(LANG_PYTHON3,), checks=[CheckOverallScore(60, 100), CheckScreeningEvaluations(...)])`.

- [ ] **Step 1: Write the unit tests** (skip the module without `bs4`, as `cws_submit_language_test.py` does with `HAVE_BS4`; import `cmstestsuite.Tests` before patching, because its first import resets the framework singleton; patch `FunctionalTestFramework.get_cms_config` to set the mode). Build `result_info` from the check object of the registered test `half-correct-screening`, so the real expectations are under test.

| Test | Assertion |
|---|---|
| `test_two_phase_off_accepts_every_case_evaluated` | the "off" column passes |
| `test_two_phase_on_accepts_the_failed_group_skipped` | the "on" column passes |
| `test_two_phase_on_fails_when_nothing_was_skipped` | "off" rows with two-phase on raise `TestFailure` |
| `test_two_phase_on_fails_when_a_passing_group_was_skipped` | "on" rows with `s2-02-normal` skipped raise `TestFailure` |
| `test_a_missing_testcase_fails` | five rows raise `TestFailure` |
| `test_the_codenames_mark_two_screening_cases_per_group` | `len(testcase_codenames) == len(test_cases)`, and `{c for c in codenames if twophase.is_screening(c)} == {"s1-00-sample", "s1-01-scr", "s2-00-sample", "s2-01-scr"}` |
| `test_submission_info_has_the_codename` | for the HTML `<span id="submission_status">x</span><table><tr><td id="eval_outcome_s1-01-scr">0.0</td><td id="eval_text_s1-01-scr">t</td></tr></table>`, `evaluations == [{"codename": "s1-01-scr", "outcome": "0.0", "text": "t"}]` |
| `test_add_testcase_sends_the_given_codename` | with `admin_req` and `get_task_active_dataset_id` mocked, `args["codename"]` is `"s1-00-sample"` when given, `"003"` for `num=3` without it |

- [ ] **Step 2: Run** `pytest cmstestsuite/unit_tests/functional_screening_test.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the interfaces and the task above. The runner passes `testcase_codenames[num]` when the module has the attribute.
- [ ] **Step 4: Run** the new tests and `cws_submit_language_test.py`; then `.superpowers/venv/bin/cmsRunFunctionalTests -n -v screening`. Expected: PASS; the dry run lists `half-correct-screening in Python 3 / CPython`.
- [ ] **Step 5: Commit** `test: add a functional task for two-phase screening (#24)`

### Task 7: Two-phase in one CI entry, and the local runs

**Files:**
- Modify: `docker/_cms-test-internal.sh`, `docker/docker-compose.test.yml` (`testcms`), `.github/workflows/main.yml`

- [ ] **Step 1: The switch in the script.** Near the top, before any test runs:

```bash
# Two-phase grading for the functional tests only: "true" or "false".
TEST_TWO_PHASE=${TEST_TWO_PHASE:-false}
case "$TEST_TWO_PHASE" in
    true|false) ;;
    *) echo "TEST_TWO_PHASE must be true or false, got '$TEST_TWO_PHASE'" >&2
       exit 1 ;;
esac
```

After the last unit test group and before `cmsRunFunctionalTests`, when it is `true`: write a copy of `$CMS_CONFIG` with `two_phase_evaluation = true` added under `[global]` to `/tmp/cms-two-phase.toml`, export `CMS_CONFIG` to it, and exit 1 unless `grep -qx 'two_phase_evaluation = true'` finds the line in the copy.

- [ ] **Step 2: Wiring.** `testcms.environment` gets `TEST_TWO_PHASE: ${TEST_TWO_PHASE:-false}`. In `main.yml` each matrix entry gets `two_phase`: `"true"` for `ubuntu:noble`, `"false"` for `debian:trixie`; the job `env` gets `TEST_TWO_PHASE: ${{ matrix.two_phase }}`; the comment above `env` says why.

**For the Docker steps:** rootful Docker is `sg docker -c "docker --context default ..."`; put variables inside the quoted command. First check that `docker ps` shows no other CMS test stack (two at once break isolate). Let `DC` stand for `docker --context default compose -p cms-cleanup -f docker/docker-compose.test.yml`. Run `mkdir -p codecov && chmod 777 codecov`. The stack's `testdb` PostgreSQL is the one allowed extra server. Save each run's output under `.superpowers/cleanup/`; a full run takes long, so run it in the background.

- [ ] **Step 3: Build noble and check a bad value.** `DC build --build-arg BASE_IMAGE=ubuntu:noble --build-arg PG_CLIENT_MAJOR=19 testcms`, then `TEST_TWO_PHASE=yes DC run --rm testcms`. Expected: exits 1 at once with the message of Step 1, before any test.
- [ ] **Step 4: Commit** `ci: grade the functional tests of one entry in two phases (#24)`
- [ ] **Step 5: Full run like CI's noble entry:** `TEST_PG_VERSION=19.0 TEST_TWO_PHASE=true DC run --rm testcms`. Expected: exit 0, no failed unit test, no failed functional test, and `half-correct-screening` among the tests run.
- [ ] **Step 6: Full run on the base of CI's other entry, two-phase off:** rebuild with `--build-arg BASE_IMAGE=debian:trixie --build-arg PG_CLIENT_MAJOR=19`, then `TEST_PG_VERSION=19.0 TEST_TWO_PHASE=false DC run --rm testcms`. This covers Python 3.13. CI pairs trixie with PostgreSQL 17; locally only 19 is used. Expected: exit 0, as above. If the build fails with client 19, report it; do not start another PostgreSQL version.
- [ ] **Step 7: Break the gating on purpose.** Make `twophase.group_screening_status` return `{}`, rebuild noble, and run only the screening test with the switch on, without editing tracked scripts:
  `TEST_PG_VERSION=19.0 DC run --rm testcms bash -c "wait-for-it testdb:5432 -- true && createdb --host=testdb --username=postgres cmsdbfortesting && cmsInitDB && sed '/^\[global\]$/a two_phase_evaluation = true' \$CMS_CONFIG > /tmp/two.toml && CMS_CONFIG=/tmp/two.toml cmsRunFunctionalTests -v screening"`
  Expected: `half-correct-screening` FAILS on `s1-02-normal`. Revert; `git diff cms/` is empty. Rebuild and repeat the command: it passes.
- [ ] **Step 8: Clean up.** `DC down -v`; remove only the images this task built (`cms-cleanup-*`); remove `codecov/`; `docker ps -a` shows no `cms-cleanup` container. `podman ps -a` and `ss -ltnp | grep 55` show no new database server.
- [ ] **Step 9: Report** the exit code and test counts of Steps 5 and 6, the failure text of Step 7, and the cleanup check.

---

## After the tasks

1. Verify: the three unit groups and `pyflakes` on the final tree; `graphify update .`.
2. Final whole-branch review by a reviewer that did not implement.
3. Remove what the environment block created: the `cmscleanupfortesting` database and `.superpowers/venv`; leave `cms-test-pg19` stopped.
4. Merge into local `main` (superpowers:finishing-a-development-branch). The user pushes.
5. After the push: watch `ci` and `docs`, then close #24 and #25 with a factual comment that lists what was not built (C13, N1-C, what was already done, the `CWSRequests` guard) and says "not deployed".
