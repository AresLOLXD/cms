# Tasks

## 1. The idle bound of the services

- [ ] 1.1 Add the service name set and `-c idle_in_transaction_session_timeout=120000` to the default `options` in `cms/db/connect_options.py`; test every connection path under a service name, a command line tool name and the export child's `argv`, the `PGOPTIONS` and URL overrides, and the set against the database programs that `docker/generate_config.py` starts; verify `connect_options_test.py` passes with each test tagged `# Scenario:`
- [ ] 1.2 Test, with a 1 s bound, that PostgreSQL ends the idle session and frees its lock, and that on the sync and async engines the next use is a disconnect by `is_disconnect` and a new session works; change the rule only if this fails; verify the tests pass on PostgreSQL 19
- [ ] 1.3 Add the `-c idle_in_transaction_session_timeout=0` item to the kill-switch suffix in `KILL_SWITCH` and test that it turns off both bounds; verify the kill-switch tests pass
- [ ] 1.4 Commit the session in `ProxyService._dataset_updated_sync` before `_reinitialize_sync()`, with a test that fails without the commit (short bound, slow reinitialization); verify the ProxyService tests pass

## 2. The watchdog's lock-wait hold

- [ ] 2.1 Set `LOCK_WAIT_S` to 15.0 in `cms/watchdog/policy.py`, update the H3 boundary tests, and add the test that `LOCK_WAIT_S + CYCLE_S <= LOCK_TIMEOUT_MS / 1000`; verify the `cmstestsuite/unit_tests/watchdog/` tests pass

## 3. Docs and version

- [ ] 3.1 Update `docs/contest-day.md` (the H3 row, the new kill-switch suffix, what an idle-in-transaction error means and which programs have the bound, the connection check printing the new value), its Spanish catalog and the `[database]` comment of `config/cms.sample.toml`; verify `docs/check_translations.py` passes and the suffix matches `KILL_SWITCH`
- [ ] 3.2 Bump the version to `1.6.dev0+omi.20`; verify with `grep version pyproject.toml`

## 4. Verify

- [ ] 4.1 Run both pytest groups (separate processes) on PostgreSQL 19, `pyflakes`, `openspec validate db-idle-transaction-timeout --strict` and the Scenario-to-test check; run `graphify update .`
- [ ] 4.2 Run the contest-shaped load test on a `loadtest/<topic>` branch (ask before pushing it), delete the branch afterwards, and record the result against the pass criteria of `design.md`

## Workflow follow-up

- A fresh review of the whole branch (database connections and ProxyService data), then merge and archive the change in the same merge.
- Push `main`, watch `ci` and `docs`, then update and close #39 with a factual comment, "not deployed".
- Deploy only with the user's OK, one step at a time.
