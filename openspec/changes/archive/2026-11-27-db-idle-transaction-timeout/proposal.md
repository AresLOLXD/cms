# Proposal

## Why

A CMS service that hangs, or whose network path to PostgreSQL is cut, can leave
a transaction open with its locks. `lock_timeout` (`1.6.dev0+omi.19`) only
makes the sessions that wait fail after 30 s: the holder stays, so they fail
again until an operator ends it by hand, which after a network cut can be about
2 hours of manual work waiting to happen. The same bound also made the watchdog
hold for lock waits (H3) practically unreachable: H3 needs a wait older than
30 s, and PostgreSQL now ends each wait at 30 s. This closes the rest of issue
#39.

## What Changes

- The long-running CMS services set `idle_in_transaction_session_timeout` to
  120 s on their database connections. PostgreSQL then ends a transaction that
  stays idle that long, and releases its locks.
- Command line tools do not get it, and neither does the dump export that
  AdminWebServer runs in a child process: several of them legitimately keep a
  transaction idle (long file copies, confirmation prompts), and
  `cmsCleanFiles -t` could delete files and then lose the database change that
  goes with them.
- `PGOPTIONS` and the database URL's `options` override the value, and the
  runbook's kill-switch suffix switches it off.
- ProxyService ends its transaction before it reinitializes the rankings after
  a dataset change, so the new bound cannot drop the scores it has to send.
- cmsWatchdog counts a lock wait for H3 after 15 s instead of 30 s.
- Docs: the runbook (`docs/contest-day.md`, English and Spanish) and the
  sample configuration.

Not included: an idle bound for command line tools, `pool_pre_ping`,
server-side TCP keepalives and `statement_timeout`.

## Capabilities

### New Capabilities

- `db-idle-transaction-timeout`: how long a CMS service may keep a database
  transaction idle, which programs the bound applies to, how to override or
  switch it off, and how a service recovers when PostgreSQL ends its session.

### Modified Capabilities

- `db-lock-timeout`: adds that cmsWatchdog still reports and holds for a lock
  wait under the 30 s bound.

## Impact

- Code: `cms/db/connect_options.py`, `cms/service/ProxyService.py`,
  `cms/watchdog/policy.py` and their tests.
- Docs: `docs/contest-day.md` and its Spanish catalog, `config/cms.sample.toml`.
- Operations: applies after a restart of the services; no schema change. A
  contest-shaped load test on GitHub Actions runs before the change is closed.
