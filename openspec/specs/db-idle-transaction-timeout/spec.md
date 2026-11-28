# db-idle-transaction-timeout Specification

## Purpose

Bounds how long a long-running CMS service may keep a database transaction
idle, so that a hung or cut-off service releases its locks without an operator,
while command line tools keep running as before.

## Requirements

### Requirement: CMS services keep a transaction idle for at most 120 seconds
Every connection that cmsContestWebServer, cmsAdminWebServer,
cmsEvaluationService, cmsScoringService, cmsProxyService, cmsWorker or
cmsTelegramBot opens to PostgreSQL SHALL start with a session
`idle_in_transaction_session_timeout` of 120 seconds. PostgreSQL then ends a
session that keeps a transaction idle longer than that, and releases its locks.

#### Scenario: Every service connection starts with the idle bound
- **WHEN** one of the listed services opens a connection, with no override, through the sync engine, the async engine, a standalone psycopg2 connection, a pooled large-object connection or a green connection
- **THEN** `SHOW idle_in_transaction_session_timeout` on that connection returns `2min`

#### Scenario: An idle transaction is ended and its locks are released
- **GIVEN** a service session with a bound of 1 second holds a lock in an open transaction
- **WHEN** it stays idle longer than the bound
- **THEN** PostgreSQL ends that session
- **AND** another session can take the same lock

### Requirement: Command line tools get no idle bound
CMS SHALL NOT set an idle transaction bound on the connections of any other
program, including the command line tools and the dump export that
AdminWebServer runs in a child process.

#### Scenario: A command line tool gets no idle bound
- **WHEN** a command line tool, such as cmsCleanFiles, cmsImportContest or cmsRemoveContest, opens a connection with no override
- **THEN** CMS adds no `idle_in_transaction_session_timeout` to it

#### Scenario: The dump export of AWS gets no idle bound
- **WHEN** the dump export that AdminWebServer starts as a child process opens a connection
- **THEN** CMS adds no `idle_in_transaction_session_timeout` to it

### Requirement: The idle bound can be overridden and switched off
The `PGOPTIONS` environment variable and then the database URL's `options`
SHALL override the idle bound. The runbook's kill-switch suffix SHALL switch
off the idle bound together with the lock bound, for every program and every
connection path.

#### Scenario: PGOPTIONS and the URL's options beat the idle default
- **GIVEN** a service whose `PGOPTIONS`, and in a second case whose URL `options`, set `idle_in_transaction_session_timeout` to another value
- **WHEN** it opens a connection
- **THEN** the connection has that value, and the URL's value wins over `PGOPTIONS`

#### Scenario: The kill switch turns off both bounds
- **WHEN** the database URL carries the runbook's kill-switch suffix
- **THEN** a service connection reports `0` for both `lock_timeout` and `idle_in_transaction_session_timeout`

### Requirement: A service recovers after PostgreSQL ends an idle session
After PostgreSQL ends a service's session for the idle bound, the statement
that finds the connection gone SHALL be treated as a lost connection, and the
service's next database session SHALL work without a restart.

#### Scenario: The next session of a service works after an idle kill
- **GIVEN** PostgreSQL ended a session for the idle bound
- **WHEN** the same program uses that session again and then opens a new one, on the sync engine and on the async engine
- **THEN** the first use fails with an error that CMS treats as a lost connection
- **AND** the new session runs its statements

### Requirement: A dataset change keeps its score update under the idle bound
When the active dataset of a task changes, ProxyService SHALL still send the
task's scores to the rankings, however long the reinitialization of the
rankings takes.

#### Scenario: A slow ranking reinitialization does not lose the new scores
- **GIVEN** the idle bound is shorter than the time the reinitialization takes
- **WHEN** ProxyService is told that a task's active dataset changed
- **THEN** it queues the scores of that task's scored official submissions
