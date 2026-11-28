# Design

## Context

- `cms/db/connect_options.py`, `with_connection_defaults(url)`, builds the URL
  of every connection path and already merges `options`: the CMS default
  (`lock_timeout`), then `PGOPTIONS`, then the URL's own `options`.
- `PROGRAM_NAME` in that module is computed from `sys.argv` at import, before
  the engines are built: `cmsContestWebServer 2` for a service. For
  `python -m cmscontrib.DumpExporter`, `cms.db` is first imported from the
  module's body, when `argv[0]` is the path of `DumpExporter.py`, so the export
  child never matches a service name.
- The stage-1 design (`docs/superpowers/specs/2026-10-08-db-transport-timeouts-design.md`)
  left the idle bound for stage 2, "for services only, through the per-process
  profile".
- A read-only audit for this change found, by reading the code (nothing was
  run):
  - Command line paths that keep a transaction idle for an unbounded time:
    `cmsCleanFiles` (its file deletes commit on other connections while the
    tombstone updates wait for one final commit), the dump exporter (it copies
    every file inside one session), `cmsImportContest`, and the confirmation
    prompts of `cmsRemoveContest`, `cmsRemoveTask`, `cmsRemoveSubmissions`,
    `ExportSubmissions` and `cmsSetupDB`.
  - Services: one path that matters, `ProxyService._dataset_updated_sync`,
    which keeps its session idle during `_reinitialize_sync()` and then loads
    `task.submissions`. AWS's testcase zip download can also idle, but it runs
    no query afterwards. Large-object transactions are not held while a slow
    client downloads.
- cmsWatchdog runs a cycle every 15 s (`CYCLE_S`). H3 needs a statement older
  than `LOCK_WAIT_S = 30.0` that waits for a lock; PostgreSQL now ends each
  wait at 30 s.

## Goals / Non-Goals

**Goals:**
- A hung or cut-off service releases its locks within about 2 minutes.
- No command line tool changes behavior.
- H3 works again under the lock bound.

**Non-Goals:**
- An idle bound for command line tools, even with exceptions.
- `cmsPrometheusExporter` in the list: it calls RPCs inside a session, and
  Docker does not run it.
- `pool_pre_ping`, server-side keepalives, `client_connection_check_interval`,
  `statement_timeout`.
- Fixing the transaction shape of the command line tools or of the AWS zip
  download.
- Making H3 certain: it samples a snapshot, so a program that trips between two
  lock waits is still not held.

## Decisions

- **A list of service names in `connect_options.py`.** The basename of
  `argv[0]` is looked up in a frozen set of the seven programs of the spec; on a
  match, `-c idle_in_transaction_session_timeout=120000` joins the default
  `options`, before `PGOPTIONS` and the URL's `options`. Alternatives:
  `PGOPTIONS` in the supervisord configuration (covers Docker only, and the
  export child inherits it from AWS, so it would need its own override);
  `ALTER ROLE` or `ALTER DATABASE` (hits the command line tools, which use the
  same role); a flag that each service sets at start (the engines already exist
  by then). Cost: a new database service must be added to the set; a test pins
  the set against the programs that `docker/generate_config.py` starts.
- **120000 ms.** The value of the issue and of the stage-1 panel. The services'
  transactions run statements continuously.
- **ProxyService: commit before `_reinitialize_sync()`.** The next lazy load
  opens a new transaction. No other service path changes.
- **The kill switch gets one more `-c`.** The runbook suffix ends in
  `options=-c%20lock_timeout%3D0%20-c%20idle_in_transaction_session_timeout%3D0`.
- **`LOCK_WAIT_S = 15.0`.** With a 15 s cycle, a wait that reaches the 30 s
  bound spends a whole cycle above the threshold. A test pins
  `LOCK_WAIT_S + CYCLE_S <= LOCK_TIMEOUT_MS / 1000`. Alternatives: 20 s (a wait
  can fall between two cycles); counting any lock wait regardless of age (it
  would hold for ordinary short waits). Cost: on a saturated host a healthy
  15-30 s wait can now hold a restart; a hold only matters when a program has
  already tripped, and a late restart is the safer error.
- **Recovery uses `is_disconnect` as it is, if the test passes.** What each
  driver raises after the server ends an idle session is not verified; the test
  of the recovery scenario runs first, and the rule changes only if it fails.

## Risks / Trade-offs

- [A service path the audit missed keeps a transaction idle for over 120 s] →
  it fails loudly on its next statement and the next session works; the load
  test looks for it; the kill switch removes the bound.
- [The AWS testcase zip download idles over 120 s] → no query follows it; the
  session close logs at most a warning.
- [AWS's "add testcases from a zip" idles while it stores one testcase pair]
  → only a pair that takes over 120 s to store is affected; AWS then says it
  could not add the test.
- [A transaction idles because the event loop or the thread is starved for 120
  s] → the service was already unusable; the transaction is retried or reported
  like any lost connection.
- [A kill switch already in a server's URL does not include the new `-c`] → it
  keeps switching off the lock bound only; the runbook gives the new suffix.
- [The exact error after an idle kill differs between psycopg2, psycopg 3 and
  the green mode] → the recovery scenario tests both engines; the green path is
  covered by the connection-path scenario and the load test.

## Migration Plan

No schema change. The version goes to `1.6.dev0+omi.20`. The deploy is a normal
`./up.sh` rebuild in a quiet hour; `SHOW idle_in_transaction_session_timeout`
from a service connection must print `2min`. The startup parameter `options`
already works on the real database path since omi.19. Rollback: the new
kill-switch suffix and a restart, or the previous `omi-*` tag
(`omi-2026.11.27`).

## Load test

One run of the contest-shaped load test (`loadtest/<topic>` branch, GitHub
Actions) on the finished branch, before the merge. Pass: no `lock timeout` and
no idle-in-transaction error in the CMS and PostgreSQL logs, every submission
ends in a final state, and scored p95, CWS p99 and drain time stay within the
spread of earlier runs.

### Result (2026-11-28 UTC, run 46098939845, `portable` profile)

Four pair runs of the finished branch (`0addffa7`) against upstream. The run is
red because `analyze.py` crashed on one `docker stats` sample with no values
(fixed in this change's branch); the load itself finished, and the numbers of
that run come from re-running the fixed analysis on its artifacts.

| fork run | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| submissions in the database, all scored | 1203 | 948 | 971 | 1076 |
| idle-in-transaction errors | 0 | 0 | 0 | 0 |
| lock timeouts in PostgreSQL | 0 | 1 | 1 | 1 |
| score mismatches (upstream, same runner) | 0 (3) | 13 (24) | 17 (13) | 0 (0) |
| scored p95, s | 629 | 695 | 607 | 703 |
| drain after the stop, s | 717 | 935 | 875 | 798 |

- **The "no lock timeout" criterion was not met.** Each of the three timeouts
  was a CWS activity flush waiting for its advisory lock in the end burst,
  which logs that the next flush retries it; no log line reports dropped
  activity (the stored rows were not compared). The 30 s lock bound comes from
  omi.19 and this change does not touch it. The user accepted the result.
- Scored p95 is within, or below, the fork's runs of 2026-10-07 (628-776 s).
  Drain is above their range (697-871 s) in runs 2 and 3, by 64 s and 4 s.
- On the runners of runs 2 and 3, containers of both fork and upstream failed
  for moments to resolve each other's names. The failed testcases of the
  mismatches there are mostly time limits. Runner load or instability is the
  likely cause; it was not proven.
- No control run of `main` on the same runners was made (the user's choice), so
  a small performance difference cannot be ruled out. CWS p99 per phase was
  only spot-checked.

