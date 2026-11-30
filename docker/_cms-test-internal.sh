#!/usr/bin/env bash

# codecov/ is bind-mounted from the host, which has to make it writable
# (see main.yml and cms-test.sh): cmsuser's sudo is limited to isolate, so
# nothing in here can chown it.

# Two-phase grading for the functional tests only: "true" or "false".
TEST_TWO_PHASE=${TEST_TWO_PHASE:-false}
case "$TEST_TWO_PHASE" in
    true|false) ;;
    *) echo "TEST_TWO_PHASE must be true or false, got '$TEST_TWO_PHASE'" >&2
       exit 1 ;;
esac

# The exact server and client builds, so that a CI log says what was tested.
psql --host=testdb --username=postgres --no-psqlrc --tuples-only \
    --command='select version()'
pg_dump --version
python -c 'import psycopg2; print("psycopg2", psycopg2.__version__, "libpq", psycopg2.__libpq_version__)'

dropdb --if-exists --host=testdb --username=postgres cmsdbfortesting
createdb --host=testdb --username=postgres cmsdbfortesting
cmsInitDB

# Split into two pytest processes. Several cmscontrib/ modules call
# gevent.monkey.patch_all() at import time; any test file that imports one
# of them (directly, or transitively like db/rankinggroup_test.py ->
# cmscontrib.DumpImporter) monkey-patches threading/socket for the whole
# process. Any asyncio-based test collected afterward in that same process
# then hangs forever: the asyncio event-loop thread ends up trapped inside
# gevent's own hub instead of running asyncio. Keeping the two kinds of
# tests in separate processes avoids the collision entirely.
#
# cmstestsuite/unit_tests/service/ contains a mix of both kinds itself (the
# 2 files listed below still call gevent.monkey.patch_all(); the rest were
# migrated to asyncio in sub-project 2.4 -- including ScoringServiceTest.py,
# write_results_creates_result_test.py, twophase_write_results_test.py,
# ProxyServiceTest.py and proxyexecutor_test.py, which used to call it but
# no longer do), so it can't be assigned to either group as a whole
# directory -- list its gevent-touching files individually and --ignore
# just those from the asyncio group.
GEVENT_SERVICE_FILES="cmstestsuite/unit_tests/service/twophase_evaluationservice_test.py cmstestsuite/unit_tests/service/twophase_reenqueue_test.py"
GEVENT_TEST_PATHS="cmstestsuite/unit_tests/cmscontrib cmstestsuite/unit_tests/cmsranking cmstestsuite/unit_tests/db/rankinggroup_test.py $GEVENT_SERVICE_FILES"

# A hung test would otherwise block the job until the CI runner's own
# limit. Abort each group after UNIT_TIMEOUT seconds instead: SIGABRT
# makes pytest's faulthandler dump every thread's traceback first.
# --foreground keeps pytest in the terminal's process group, so Ctrl-C
# still reaches it when the script runs interactively with a TTY.
#
# The functional tests get FUNC_TIMEOUT seconds and SIGINT instead: the
# harness then shuts its services down rather than leaving them running
# (it is SIGKILLed 60 s later if it still hasn't exited).
# Override either limit with `docker compose run -e UNIT_TIMEOUT=...`.
# ulimit -c 0 keeps the SIGABRTs from leaving core dumps behind.
UNIT_TIMEOUT=${UNIT_TIMEOUT:-1200}
FUNC_TIMEOUT=${FUNC_TIMEOUT:-1800}
ulimit -c 0

timeout --foreground --signal=ABRT $UNIT_TIMEOUT \
    pytest --cov . --cov-report= --junitxml=codecov/junit-gevent.xml -o junit_family=legacy $GEVENT_TEST_PATHS
UNIT_GEVENT=$?

# docker/generate_config.py builds the production configs from environment
# variables. Its tests, and those of status.sh, backup.sh, verify-backup.sh and
# _backup_lib.sh (with a fake docker), are plain Python (no gevent, no cms
# import), so they need neither group; running them on their own (given a
# path, pytest ignores testpaths) gives them a junit file and exit code of
# their own. This comes before the asyncio group because that one writes the
# final coverage report.
timeout --foreground --signal=ABRT $UNIT_TIMEOUT \
    pytest --cov . --cov-append --cov-report= \
    --junitxml=codecov/junit-docker.xml -o junit_family=legacy \
    docker/test_generate_config.py docker/test_status_sh.py \
    docker/test_backup_lib.py docker/test_backup_sh.py \
    docker/test_verify_backup_sh.py
UNIT_DOCKER=$?
# docker/_lib.sh (up.sh, restart.sh) has a plain bash test of its own.
bash docker/test_lib.sh || UNIT_DOCKER=1

IGNORE_ARGS="--ignore=cmstestsuite/unit_tests/cmscontrib --ignore=cmstestsuite/unit_tests/cmsranking --ignore=cmstestsuite/unit_tests/db/rankinggroup_test.py"
for f in $GEVENT_SERVICE_FILES; do
    IGNORE_ARGS="$IGNORE_ARGS --ignore=$f"
done

timeout --foreground --signal=ABRT $UNIT_TIMEOUT \
    pytest --cov . --cov-append --cov-report xml:codecov/unittests.xml \
    --junitxml=codecov/junit-asyncio.xml -o junit_family=legacy $IGNORE_ARGS
UNIT_ASYNCIO=$?

dropdb --host=testdb --username=postgres cmsdbfortesting
createdb --host=testdb --username=postgres cmsdbfortesting
cmsInitDB

# The services and the test harness both read $CMS_CONFIG. The grep stops the
# run if [global] was not found: it would pass in one phase and prove nothing.
if [ "$TEST_TWO_PHASE" = true ]; then
    sed '/^\[global\]$/a two_phase_evaluation = true' "$CMS_CONFIG" \
        >/tmp/cms-two-phase.toml
    export CMS_CONFIG=/tmp/cms-two-phase.toml
    grep -qx 'two_phase_evaluation = true' "$CMS_CONFIG" || exit 1
fi

timeout --foreground --signal=INT --kill-after=60 "$FUNC_TIMEOUT" \
    cmsRunFunctionalTests -v --coverage codecov/functionaltests.xml
FUNC=$?

# This check is needed because otherwise failing unit tests aren't reported in
# the CI as long as the functional tests are passing. Ideally we should get rid
# of `cmsRunFunctionalTests` and make those tests work with pytest so they can
# be auto-discovered and run in a single command.
if [ $UNIT_GEVENT -ne 0 ] || [ $UNIT_DOCKER -ne 0 ] || [ $UNIT_ASYNCIO -ne 0 ] || [ $FUNC -ne 0 ]
then
    exit 1
else
    exit 0
fi
