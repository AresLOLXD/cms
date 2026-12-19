# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What is CMS

Contest Management System (CMS) is a distributed Python system for running IOI-style programming contests. It evaluates contestant submissions by compiling and running them in sandboxed environments against judge testcases.

## Commands

### Installation

Use Python 3.12 (matches `.python-version` and the Docker image's base) — the
pins in `constraints.txt` are tested against it. Other versions may not build
(e.g. very new Pythons remove APIs some pinned dependencies still rely on).

```bash
uv venv --python 3.12 .venv   # create a 3.12 venv (or use pyenv / your tool of choice)
source .venv/bin/activate
pip install -e ".[devel]"     # editable install with dev dependencies
cmsInitDB                     # initialize the PostgreSQL database
```

### Running services
Each service is a standalone process. The primary ones:
```bash
cmsLogService 0             # start log aggregator (start this first)
cmsResourceService 0        # resource manager
cmsEvaluationService 0      # submission queue and worker dispatch
cmsWorker 0                 # compiles and runs submissions in sandbox
cmsAdminWebServer 0         # admin UI
cmsContestWebServer 0       # contestant-facing UI
cmsScoringService 0         # computes scores from evaluation results
cmsRankingWebServer 0       # public scoreboard
```

### Testing
```bash
pytest cmstestsuite/unit_tests/path/test_x.py  # run a single test file
pytest -k "test_name"                           # run tests matching a name
cmsRunFunctionalTests -v                        # run functional tests (needs a running DB)
```

Do not run a bare `pytest` (or `pytest cmstestsuite/unit_tests`) across the
whole suite in one process: several `cmscontrib/` modules call
`gevent.monkey.patch_all()` at import time, and any test file that imports
one of them — directly (most of `cmstestsuite/unit_tests/cmscontrib/`,
`cmsranking/`, and 2 files in `service/` not yet migrated off gevent) or
transitively (`db/rankinggroup_test.py` imports `cmscontrib.DumpImporter`)
— monkey-patches `threading`/`socket` for the whole process. Any
asyncio-based test collected afterward in that same process then hangs
forever. `service/` itself is a mix of both kinds (most of it was migrated
to asyncio in sub-project 2.4), so it can't be assigned to either group as
a whole directory. `docker/_cms-test-internal.sh` (what CI actually runs)
splits the suite into two separate pytest invocations for exactly this
reason — mirror that split locally when you need to run everything (see
that script for the exact, current file list — it can grow):
```bash
GEVENT_SERVICE_FILES="cmstestsuite/unit_tests/service/twophase_evaluationservice_test.py cmstestsuite/unit_tests/service/twophase_reenqueue_test.py"

pytest cmstestsuite/unit_tests/cmscontrib cmstestsuite/unit_tests/cmsranking \
    cmstestsuite/unit_tests/db/rankinggroup_test.py $GEVENT_SERVICE_FILES

IGNORE_ARGS="--ignore=cmstestsuite/unit_tests/cmscontrib --ignore=cmstestsuite/unit_tests/cmsranking --ignore=cmstestsuite/unit_tests/db/rankinggroup_test.py"
for f in $GEVENT_SERVICE_FILES; do IGNORE_ARGS="$IGNORE_ARGS --ignore=$f"; done
pytest cmstestsuite/unit_tests $IGNORE_ARGS
```

### Linting
```bash
pyflakes cms cmscommon cmscontrib cmsranking cmstaskenv cmstestsuite   # Python linting
npm ci && npm run lint                                                 # JS linting
```

### Database
```bash
cmsDropDB && cmsInitDB      # reset the database
```

## Architecture

CMS is a **service-oriented system** where each component is a long-running process communicating via **JSON-RPC over TCP**. Most services use asyncio (defined in `cms/io/async_rpc.py`), while `Worker`, `cmsranking`, and some `cmscontrib` tools still use gevent (defined in `cms/io/rpc.py`). Services discover each other through `cms.conf` (TOML, default location `~/.config/cms/cms.conf` or `config/cms.sample.toml` for reference).

### Core packages

- **`cms/`** — main package
  - `conf.py` — config loading; `config` singleton is imported everywhere
  - `log.py` — logging setup with per-service log files
  - `db/` — SQLAlchemy models (PostgreSQL only). All models inherit from `Base` in `cms/db/base.py`. Sessions are managed via `cms/db/session.py`.
  - `io/` — service runtime with both gevent (`Service` base class, `rpc.py`, used by `Worker`) and asyncio (`AsyncService`/`AsyncTriggeredService`, `async_rpc.py`, used by most services); RPC client/server, priority queue
  - `service/` — concrete services: `EvaluationService`, `ScoringService`, `Worker`, `Checker`, etc.
  - `server/` — Tornado-based web servers: `admin/` (AdminWebServer) and `contest/` (ContestWebServer)
  - `grading/` — pluggable evaluation engine:
    - `tasktypes/` — how submissions are compiled and run (Batch, Communication, Interactive, OutputOnly, TwoSteps)
    - `scoretypes/` — how scores are computed from test results (Sum, GroupMin, GroupMul, GroupThreshold)
    - `languages/` — compiler/runner definitions per programming language
    - `Sandbox.py` — isolation layer for running contestant code

- **`cmscommon/`** — shared utilities (crypto, archive, config parser, MIME types)

- **`cmscontrib/`** — CLI tools for contest management: importers, exporters, task loaders (`loaders/`), and administrative scripts

- **`cmsranking/`** — standalone ranking web server (independent of main DB, uses its own in-memory store)

- **`cmstasksuite/`** — task format definitions used during import (`cmstaskenv/`)

- **`cmstestsuite/`** — test infrastructure
  - `unit_tests/` — pytest tests, mirroring the structure of the main packages
  - `functionaltestframework.py`, `RunFunctionalTests.py` — end-to-end tests that submit real solutions

### Submission lifecycle

1. Contestant submits via `ContestWebServer` → stored in DB
2. `EvaluationService` picks it up, dispatches jobs to `Worker`(s) via RPC
3. `Worker` compiles the submission (using the language plugin), then runs it on each testcase in a `Sandbox`
4. Results flow back to `EvaluationService`, then to `ScoringService`
5. `ScoringService` applies the task's score type to produce a final score and notifies `RankingWebServer`

### Plugin system

Task types, score types, and languages are all plugins discovered via `cms/plugin.py`. New ones are added by creating a class in the appropriate `cms/grading/{tasktypes,scoretypes,languages}/` directory and registering it in the package's `__init__.py`.

## Code style

- Follow PEP 8; no pyflakes warnings per commit.
- Use PEP 484 type annotations.
- Docstrings use the project's custom format: imperative first line, then args/return/raise sections (see `CONTRIBUTING.md`).
- Python 3.11+ only.
- JS formatting follows `.editorconfig`; checks follow `eslint.config.mjs`.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.

## OpenSpec + Superpowers

OpenSpec owns the what/why. Superpowers owns the how.
OpenSpec commands here: `/opsx:explore`, `/opsx:propose`, `/opsx:apply`,
`/opsx:sync`, `/opsx:archive`, `/opsx:update`. There is no `/opsx:verify`.

1. **When.** A change that alters visible behavior or a contract starts with
   `/opsx:propose`, never with code. Small bugs, internal refactors and
   changes with no behavior impact skip OpenSpec.
2. **Ownership.** OpenSpec: proposal, delta specs, `design.md`, `tasks.md`.
   Superpowers: interactive design, detailed plans, TDD, subagents, code review.
3. **One task list.** `openspec/changes/<change>/tasks.md` is the only master
   list. A `writing-plans` plan is the detail of one task group and is saved
   in `openspec/changes/<change>/plans/YYYY-MM-DD-<group>.md` (overrides the
   `docs/superpowers/plans/` default). The `brainstorming` design is folded
   into `design.md`, not written to `docs/superpowers/specs/`.
   `docs/superpowers/` stays as history.
4. **Flow.** brainstorming or `/opsx:explore` -> `/opsx:propose` and my review
   -> a plan per task group -> implement with TDD and subagents, ticking
   `tasks.md` -> verify -> `finishing-a-development-branch` -> `/opsx:archive`.
5. **Scenario <-> test.** Every Scenario has at least one test, named or
   commented with the Scenario it covers. A test with no Scenario, or a
   Scenario with no test, is reported in verify.
6. **Verify** (no command exists): `openspec validate <change>`, the project
   tests and `pyflakes` (see "Testing" and "Linting"), and the Scenario <-> test
   check above, ending in a short report.
7. **Archive.** Not before tests and verify pass. The archive is its own
   commit, merged to `main` together with the code in the same merge (this
   fork uses no pull requests).
8. **Divergence.** If behavior drifts from the spec during implementation,
   stop and run `/opsx:update` on the delta spec (or ask me) before going on.
