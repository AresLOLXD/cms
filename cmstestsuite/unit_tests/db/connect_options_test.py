#!/usr/bin/env python3

# Contest Management System - http://cms-dev.github.io/
# Copyright © 2026 Ares Ulises Juárez Martínez <aresulises8@hotmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""Tests for cms.db.connect_options, the connection defaults (#39)."""

import asyncio
import configparser
import importlib.util
import logging
import os
import socket
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, text
from sqlalchemy.engine.url import URL, make_url
from sqlalchemy.exc import DBAPIError, IntegrityError, InternalError, \
    OperationalError, PendingRollbackError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, \
    create_async_engine
from sqlalchemy.orm import Session, sessionmaker

from cms.conf import config
from cms.db import SessionGen, custom_psycopg2_connection, engine
from cms.db.async_session import _async_database_url, async_engine
from cms.db.connect_options import IDLE_BOUND_PROGRAMS, LIBPQ_DEFAULTS, \
    PROGRAM_NAME, describe_error, is_disconnect, program_name, sqlstate, \
    with_connection_defaults
from cms.db.fsobject import LargeObject


# The suffix of the runbook (docs/contest-day.md, "Switching the
# timeouts off"). Keep the two identical.
KILL_SWITCH = ("?connect_timeout=0&keepalives_idle=7200"
               "&keepalives_interval=75&keepalives_count=9"
               "&tcp_user_timeout=0&options=-c%20lock_timeout%3D0"
               "%20-c%20idle_in_transaction_session_timeout%3D0")

# SO_KEEPALIVE, TCP_KEEPIDLE, TCP_KEEPINTVL, TCP_KEEPCNT and
# TCP_USER_TIMEOUT of a connection's socket.
DEFAULT_SOCKET = (1, 30, 10, 3, 60000)
KILL_SWITCH_SOCKET = (1, 7200, 75, 9, 0)

EXPECTED_DEFAULTS = {
    "connect_timeout": "10",
    "keepalives": "1",
    "keepalives_idle": "30",
    "keepalives_interval": "10",
    "keepalives_count": "3",
    "tcp_user_timeout": "60000",
    "fallback_application_name": PROGRAM_NAME,
    "options": "-c lock_timeout=30000",
}


def with_kill_switch(url: str) -> str:
    """Return url with KILL_SWITCH added, as the runbook says to.

    url: a database URL, with or without a query.

    return: the URL with the suffix, joined with "&" when url already
        has a query.

    """
    if "?" in url:
        return url + "&" + KILL_SWITCH[1:]
    return url + KILL_SWITCH


def _url_that_sets_a_suffix_key() -> str:
    """Return the test database URL with ?keepalives_idle=60, a key
    that KILL_SWITCH sets too.

    """
    return make_url(config.database.url).update_query_dict(
        {"keepalives_idle": "60"}).render_as_string(hide_password=False)


def _without_pgoptions(test: unittest.TestCase) -> None:
    """Unset PGOPTIONS for the rest of test; it is put back after it."""
    patcher = patch.dict(os.environ)
    patcher.start()
    test.addCleanup(patcher.stop)
    os.environ.pop("PGOPTIONS", None)


def _show(connection, *names: str) -> list[str]:
    """Return the values of the settings names on a DB-API connection."""
    cursor = connection.cursor()
    values = []
    for name in names:
        cursor.execute("SHOW " + name)
        values.append(cursor.fetchone()[0])
    cursor.close()
    return values


def _custom_connection_settings(*names: str) -> list[str]:
    """Return settings of a new custom_psycopg2_connection()."""
    connection = custom_psycopg2_connection()
    try:
        return _show(connection, *names)
    finally:
        connection.close()


def _as_program(test: unittest.TestCase, name: str) -> None:
    """Make connect_options see the program name for the rest of test."""
    patcher = patch("cms.db.connect_options.PROGRAM_NAME", name)
    patcher.start()
    test.addCleanup(patcher.stop)


def _run_python(directory: str, *args: str) -> list[str]:
    """Run a new Python in directory, without PGOPTIONS.

    directory: the working directory of the child.
    args: the command line of the child, after the interpreter.

    return: the lines the child printed.

    raise (AssertionError): if the child fails.

    """
    env = {key: value for key, value in os.environ.items()
           if key != "PGOPTIONS"}
    result = subprocess.run(
        [sys.executable, *args], cwd=directory, env=env,
        capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise AssertionError("the child failed:\n" + result.stderr)
    return result.stdout.splitlines()


# What a service prints: the idle bound on every connection path. The
# green connection comes last: green mode cannot be used for large
# objects.
SERVICE_SCRIPT = textwrap.dedent("""\
    import asyncio

    from sqlalchemy import text

    from cms.db import async_engine, custom_psycopg2_connection, engine
    from cms.db.fsobject import LargeObject

    SHOW = "SHOW idle_in_transaction_session_timeout"


    def show(connection):
        cursor = connection.cursor()
        cursor.execute(SHOW)
        print(cursor.fetchone()[0])
        cursor.close()


    async def show_async():
        async with async_engine.connect() as connection:
            print((await connection.execute(text(SHOW))).scalar_one())
        await async_engine.dispose()


    def show_custom():
        connection = custom_psycopg2_connection()
        show(connection)
        connection.close()


    with engine.connect() as connection:
        print(connection.execute(text(SHOW)).scalar_one())
    asyncio.run(show_async())
    show_custom()
    large_object = LargeObject(0, "wb")
    show(large_object._conn)
    large_object.close()
    LargeObject.unlink(large_object.loid)

    from cms.io.PsycoGevent import make_psycopg_green
    make_psycopg_green()
    show_custom()
    """)


# What the dump export prints, run as AWS runs it.
EXPORT_SCRIPT = textwrap.dedent("""\
    from sqlalchemy import text

    from cms.db import engine

    with engine.connect() as connection:
        print(connection.execute(
            text("SHOW idle_in_transaction_session_timeout")).scalar_one())
    """)


def _database_over_tcp() -> bool:
    """Tell whether CMS_CONFIG reaches the test database over TCP."""
    url = make_url(config.database.url)
    host = url.query.get("host", url.host)
    return isinstance(host, str) and not host.startswith("/")


def _socket_options(fileno: int) -> tuple[int, int, int, int, int]:
    """Return the keepalive and user-timeout options of a socket.

    fileno: the socket's file descriptor; it stays open.

    return: SO_KEEPALIVE, TCP_KEEPIDLE, TCP_KEEPINTVL, TCP_KEEPCNT and
        TCP_USER_TIMEOUT.

    """
    sock = socket.socket(fileno=os.dup(fileno))
    try:
        return (sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE),
                sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE),
                sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL),
                sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT),
                sock.getsockopt(socket.IPPROTO_TCP,
                                socket.TCP_USER_TIMEOUT))
    finally:
        sock.close()


def _custom_connection_state() -> tuple[tuple[int, ...], str]:
    """Return the socket options and the application_name of a new
    custom_psycopg2_connection().

    """
    connection = custom_psycopg2_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SHOW application_name")
        return _socket_options(connection.fileno()), cursor.fetchone()[0]
    finally:
        connection.close()


async def _async_engine_state(
    some_engine: AsyncEngine
) -> tuple[tuple[int, ...], str]:
    """Return the socket options and the application_name of a
    connection of an async engine.

    """
    async with some_engine.connect() as connection:
        raw = await connection.get_raw_connection()
        fileno = raw.dbapi_connection.driver_connection.fileno()
        name = (await connection.execute(
            text("SHOW application_name"))).scalar_one()
        return _socket_options(fileno), name


class _DriverError(Exception):
    """A stand-in for a driver error, with or without a SQLSTATE."""

    def __init__(self, message: str = "", pgcode: str | None = None,
                 sqlstate: str | None = None):
        super().__init__(message)
        if pgcode is not None:
            self.pgcode = pgcode
        if sqlstate is not None:
            self.sqlstate = sqlstate


def _sqlalchemy_error(error_class: type, orig: Exception,
                      invalidated: bool = False) -> Exception:
    """Return a SQLAlchemy DBAPIError of error_class wrapping orig."""
    return error_class("SELECT 1", {}, orig,
                       connection_invalidated=invalidated)


class TestWithConnectionDefaults(unittest.TestCase):

    def setUp(self):
        _without_pgoptions(self)

    @staticmethod
    def _query(url: str) -> dict:
        return dict(with_connection_defaults(make_url(url)).query)

    def test_the_defaults_are_added(self):
        self.assertEqual(self._query("postgresql+psycopg2://u:p@h:5432/db"),
                         EXPECTED_DEFAULTS)
        # Milliseconds: "60" would abort connections after 60 ms.
        self.assertEqual(LIBPQ_DEFAULTS["tcp_user_timeout"], "60000")

    def test_a_user_keyword_wins(self):
        query = self._query("postgresql+psycopg2://u@h/db"
                            "?keepalives_idle=5&tcp_user_timeout=0")
        self.assertEqual(query, {**EXPECTED_DEFAULTS,
                                 "keepalives_idle": "5",
                                 "tcp_user_timeout": "0"})

    def test_the_rest_of_the_query_passes_through(self):
        for url, extra in (
                ("postgresql+psycopg2://u@/db?host=/var/run/postgresql",
                 {"host": "/var/run/postgresql"}),
                ("postgresql+psycopg2://u@h/db?sslmode=require",
                 {"sslmode": "require"}),
                ("postgresql+psycopg2://u@/db?host=a&host=b",
                 {"host": ("a", "b")})):
            with self.subTest(url=url):
                self.assertEqual(self._query(url),
                                 {**EXPECTED_DEFAULTS, **extra})

    def test_a_password_with_special_characters_survives(self):
        url = with_connection_defaults(make_url(
            "postgresql+psycopg2://us%40r:p%40ss%3Aw%2Fd%25@h/db"))
        self.assertEqual(url.username, "us@r")
        self.assertEqual(url.password, "p@ss:w/d%")

    def test_pgoptions_and_the_users_options_come_after_the_default(self):
        # Scenario: The URL's options beat PGOPTIONS and the default
        # PostgreSQL applies the -c switches in order: the last one wins.
        os.environ["PGOPTIONS"] = "-c lock_timeout=7s -c geqo=off"
        query = self._query("postgresql+psycopg2://u@h/db"
                            "?options=-c%20lock_timeout%3D5s")
        self.assertEqual(query["options"],
                         "-c lock_timeout=30000 -c lock_timeout=7s "
                         "-c geqo=off -c lock_timeout=5s")

    def test_a_url_with_options_takes_the_kill_switch(self):
        # Scenario: lock_timeout=0 in the URL switches the bound off
        # The suffix adds a second "options" key to such a URL.
        query = self._query(with_kill_switch(
            "postgresql+psycopg2://u@h/db?options=-c%20geqo%3Doff"))
        self.assertEqual(query["options"],
                         "-c lock_timeout=30000 -c geqo=off "
                         "-c lock_timeout=0 "
                         "-c idle_in_transaction_session_timeout=0")

    def test_a_repeated_managed_key_takes_its_last_value(self):
        # Scenario: The kill switch wins over a key the URL already sets
        # As in libpq. SQLAlchemy would pass a tuple on to the driver.
        query = self._query(with_kill_switch(
            "postgresql+psycopg2://u@h/db?connect_timeout=5&keepalives_idle=60"
            "&keepalives_interval=1&keepalives_count=1&tcp_user_timeout=5"
            "&keepalives=0&keepalives=1"
            "&fallback_application_name=a&fallback_application_name=b"))
        self.assertEqual(query, {
            "connect_timeout": "0", "keepalives": "1",
            "keepalives_idle": "7200", "keepalives_interval": "75",
            "keepalives_count": "9", "tcp_user_timeout": "0",
            "fallback_application_name": "b",
            "options": "-c lock_timeout=30000 -c lock_timeout=0 "
                       "-c idle_in_transaction_session_timeout=0"})

    def test_other_repeated_keys_pass_through(self):
        # SQLAlchemy reads repeated host and port keys as several hosts.
        query = self._query("postgresql+psycopg2://u@/db?host=a&host=b"
                            "&port=5432&port=5433&sslmode=allow&sslmode=require")
        self.assertEqual(query, {
            **EXPECTED_DEFAULTS, "host": ("a", "b"),
            "port": ("5432", "5433"), "sslmode": ("allow", "require")})

    def test_a_users_application_name_is_kept(self):
        # libpq uses fallback_application_name only when no
        # application_name is given.
        query = self._query(
            "postgresql+psycopg2://u@h/db?application_name=mine")
        self.assertEqual(query["application_name"], "mine")

    def test_the_kill_switch_merges_into_a_url_with_a_query(self):
        # Scenario: lock_timeout=0 in the URL switches the bound off
        query = self._query(with_kill_switch(
            "postgresql+psycopg2://u@h/db?sslmode=require"))
        self.assertEqual(query, {
            **EXPECTED_DEFAULTS, "sslmode": "require",
            "connect_timeout": "0", "keepalives_idle": "7200",
            "keepalives_interval": "75", "keepalives_count": "9",
            "tcp_user_timeout": "0",
            "options": "-c lock_timeout=30000 -c lock_timeout=0 "
                       "-c idle_in_transaction_session_timeout=0"})


class TestIdleBoundDefault(unittest.TestCase):
    """Which programs get the idle bound in their options (#39)."""

    def setUp(self):
        _without_pgoptions(self)

    @staticmethod
    def _options() -> str:
        return with_connection_defaults(
            make_url("postgresql+psycopg2://u@h/db")).query["options"]

    def test_every_service_gets_the_bound(self):
        # Scenario: Every service connection starts with the idle bound
        for name in ("cmsContestWebServer", "cmsAdminWebServer",
                     "cmsEvaluationService", "cmsScoringService",
                     "cmsProxyService", "cmsWorker", "cmsTelegramBot",
                     "cmsEvaluationService 0"):
            with self.subTest(name=name), \
                    patch("cms.db.connect_options.PROGRAM_NAME", name):
                self.assertEqual(
                    self._options(),
                    "-c lock_timeout=30000 "
                    "-c idle_in_transaction_session_timeout=120000")

    def test_a_command_line_tool_gets_no_idle_bound(self):
        # Scenario: A command line tool gets no idle bound
        for name in ("cmsCleanFiles", "cmsImportContest", "cmsRemoveContest",
                     ""):
            with self.subTest(name=name), \
                    patch("cms.db.connect_options.PROGRAM_NAME", name):
                self.assertEqual(self._options(), "-c lock_timeout=30000")

    def test_the_set_matches_the_services_that_docker_starts(self):
        # Scenario: Every service connection starts with the idle bound
        path = Path(__file__).parents[3] / "docker" / "generate_config.py"
        spec = importlib.util.spec_from_file_location("generate_config", path)
        generate_config = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(generate_config)
        with patch.dict(os.environ, {"CMS_CONTEST_ID": "1",
                                     "CMS_TELEGRAM_BOT_TOKEN": "token",
                                     "CMS_TELEGRAM_CHAT_ID": "chat"},
                        clear=True):
            conf = generate_config.generate_supervisord_conf()
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(conf)
        started = {parser[section]["command"].split()[0]
                   for section in parser.sections()
                   if section.startswith("program:")}
        # These three open no database session that could idle.
        self.assertEqual(
            started - {"cmsLogService", "cmsResourceService", "cmsWatchdog"},
            IDLE_BOUND_PROGRAMS)


class TestIdleBoundInRealPrograms(unittest.TestCase):
    """The name a new process takes at import, and what it connects
    with.

    """

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def test_every_connection_path_of_a_service(self):
        # Scenario: Every service connection starts with the idle bound
        # As supervisord starts it: a path, the shard and the contest.
        script = self.directory / "cmsEvaluationService"
        script.write_text(SERVICE_SCRIPT)
        self.assertEqual(
            _run_python(str(self.directory), str(script), "0", "-c", "1"),
            ["2min"] * 5)

    def test_the_dump_export_of_aws(self):
        # Scenario: The dump export of AWS gets no idle bound
        # As exportjobs.export_argv runs cmscontrib.DumpExporter:
        # "python -m" of a module in a package.
        package = self.directory / "export_package"
        package.mkdir()
        (package / "__init__.py").write_text("")
        (package / "exporter.py").write_text(EXPORT_SCRIPT)
        self.assertEqual(
            _run_python(str(self.directory), "-m", "export_package.exporter",
                        "-c", "1"),
            ["0"])


class TestProgramName(unittest.TestCase):

    def test_a_shard_number_is_kept(self):
        self.assertEqual(program_name(["/x/cmsContestWebServer", "2"]),
                         "cmsContestWebServer 2")

    def test_other_arguments_are_dropped(self):
        self.assertEqual(program_name(["/x/cmsDumpExporter", "-h"]),
                         "cmsDumpExporter")
        self.assertEqual(program_name(["/x/cmsWorker"]), "cmsWorker")

    def test_an_empty_command_line_gives_an_empty_name(self):
        self.assertEqual(program_name([]), "")
        self.assertEqual(program_name([""]), "")
        self.assertEqual(program_name(["-c"]), "-c")

    def test_the_module_value_names_this_process(self):
        self.assertEqual(PROGRAM_NAME, program_name(sys.argv))


class TestDisconnectRule(unittest.TestCase):

    def test_sqlstate_reads_both_drivers(self):
        self.assertEqual(sqlstate(_DriverError(pgcode="40P01")), "40P01")
        self.assertEqual(sqlstate(_DriverError(sqlstate="25P03")), "25P03")
        self.assertIsNone(sqlstate(_DriverError("Connection refused")))
        self.assertIsNone(sqlstate(None))

    def test_an_invalidated_connection_is_a_disconnect(self):
        error = _sqlalchemy_error(
            OperationalError,
            _DriverError("server closed the connection unexpectedly"),
            invalidated=True)
        self.assertTrue(is_disconnect(error))

    def test_a_connection_exception_sqlstate_is_a_disconnect(self):
        for orig in (_DriverError(pgcode="08006"),
                     _DriverError(sqlstate="08001")):
            with self.subTest(code=sqlstate(orig)):
                self.assertTrue(is_disconnect(
                    _sqlalchemy_error(OperationalError, orig)))

    def test_lock_and_transaction_errors_are_not_disconnects(self):
        for code in ("40P01", "40001", "55P03"):
            with self.subTest(code=code):
                self.assertFalse(is_disconnect(_sqlalchemy_error(
                    OperationalError, _DriverError(pgcode=code))))
        self.assertFalse(is_disconnect(_sqlalchemy_error(
            IntegrityError, _DriverError(pgcode="23505"))))

    def test_errors_that_do_not_come_from_the_driver_are_not(self):
        self.assertFalse(is_disconnect(PendingRollbackError("rolled back")))
        self.assertFalse(is_disconnect(ValueError("bad row")))

    def test_describe_error_gives_the_driver_message_on_one_line(self):
        error = _sqlalchemy_error(
            OperationalError,
            _DriverError("server closed the connection unexpectedly\n"
                         "\tThis probably means\n"),
            invalidated=True)
        self.assertEqual(describe_error(error),
                         "server closed the connection unexpectedly "
                         "This probably means")
        self.assertEqual(describe_error(ValueError("bad row")), "bad row")
        self.assertEqual(describe_error(ValueError()), "ValueError")


class TestPsycopg3IdleKill(unittest.IsolatedAsyncioTestCase):
    """psycopg 3 reports an idle kill as InternalError (8g)."""

    async def test_an_idle_kill_is_a_disconnect(self):
        url = with_connection_defaults(_async_database_url()) \
            .update_query_dict(
                {"options": "-c idle_in_transaction_session_timeout=500"})
        idle_engine = create_async_engine(url)
        self.addAsyncCleanup(idle_engine.dispose)
        async with idle_engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
            await asyncio.sleep(1.5)
            with self.assertRaises(InternalError) as caught:
                await connection.execute(text("SELECT 1"))
        self.assertEqual(sqlstate(caught.exception.orig), "25P03")
        self.assertTrue(is_disconnect(caught.exception))


class TestProgramNameOnTheServer(unittest.TestCase):

    def test_an_empty_program_name_still_connects(self):
        connection = custom_psycopg2_connection(fallback_application_name="")
        try:
            cursor = connection.cursor()
            cursor.execute("SELECT 1")
            self.assertEqual(cursor.fetchone(), (1,))
        finally:
            connection.close()


@unittest.skipUnless(_database_over_tcp(),
                     "the test database is reached over a Unix socket")
class TestConnectionPaths(unittest.TestCase):
    """The defaults reach the sockets of the sync paths."""

    def test_the_sync_engine(self):
        with engine.connect() as connection:
            fileno = connection.connection.dbapi_connection.fileno()
            self.assertEqual(_socket_options(fileno), DEFAULT_SOCKET)
            name = connection.execute(
                text("SHOW application_name")).scalar_one()
        self.assertEqual(name, PROGRAM_NAME)

    def test_custom_psycopg2_connection(self):
        self.assertEqual(_custom_connection_state(),
                         (DEFAULT_SOCKET, PROGRAM_NAME))

    def test_the_kill_switch(self):
        # Scenario: lock_timeout=0 in the URL switches the bound off
        self._check_the_kill_switch(config.database.url)

    def test_the_kill_switch_over_a_key_the_url_sets(self):
        # Scenario: The kill switch wins over a key the URL already sets
        self._check_the_kill_switch(_url_that_sets_a_suffix_key())

    def _check_the_kill_switch(self, url: str) -> None:
        switched_url = with_kill_switch(url)
        with patch.object(config.database, "url", switched_url):
            switched = create_engine(
                with_connection_defaults(make_url(config.database.url)))
            custom_state = _custom_connection_state()
            custom_lock_timeout = _custom_connection_settings("lock_timeout")
        self.addCleanup(switched.dispose)
        with switched.connect() as connection:
            fileno = connection.connection.dbapi_connection.fileno()
            self.assertEqual(_socket_options(fileno), KILL_SWITCH_SOCKET)
            self.assertEqual(connection.execute(
                text("SHOW lock_timeout")).scalar_one(), "0")
        self.assertEqual(custom_state[0], KILL_SWITCH_SOCKET)
        self.assertEqual(custom_lock_timeout, ["0"])


@unittest.skipUnless(_database_over_tcp(),
                     "the test database is reached over a Unix socket")
class TestAsyncConnectionPath(unittest.IsolatedAsyncioTestCase):
    """The defaults reach the socket of the async engine."""

    async def asyncTearDown(self):
        await async_engine.dispose()

    async def test_the_async_engine(self):
        self.assertEqual(await _async_engine_state(async_engine),
                         (DEFAULT_SOCKET, PROGRAM_NAME))

    async def test_the_kill_switch(self):
        # Scenario: lock_timeout=0 in the URL switches the bound off
        await self._check_the_kill_switch(config.database.url)

    async def test_the_kill_switch_over_a_key_the_url_sets(self):
        # Scenario: The kill switch wins over a key the URL already sets
        await self._check_the_kill_switch(_url_that_sets_a_suffix_key())

    async def _check_the_kill_switch(self, url: str) -> None:
        switched_url = with_kill_switch(url)
        with patch.object(config.database, "url", switched_url):
            switched = create_async_engine(
                with_connection_defaults(_async_database_url()))
        self.addAsyncCleanup(switched.dispose)
        socket_options, _ = await _async_engine_state(switched)
        self.assertEqual(socket_options, KILL_SWITCH_SOCKET)
        async with switched.connect() as connection:
            self.assertEqual((await connection.execute(
                text("SHOW lock_timeout"))).scalar_one(), "0")


class TestLockTimeoutOnEveryPath(unittest.IsolatedAsyncioTestCase):
    """Every connection path waits at most 30 s for a lock (#39 stage
    2a). The green path is in cmstestsuite/unit_tests/io/psycogevent_test.py.
    The engines were built at import: a PGOPTIONS of the test run that
    sets lock_timeout would fail these.

    """

    async def asyncTearDown(self):
        await async_engine.dispose()

    def test_the_sync_engine(self):
        # Scenario: Every connection path starts with a 30 s lock timeout
        with engine.connect() as connection:
            self.assertEqual(connection.execute(
                text("SHOW lock_timeout")).scalar_one(), "30s")

    async def test_the_async_engine(self):
        # Scenario: Every connection path starts with a 30 s lock timeout
        async with async_engine.connect() as connection:
            self.assertEqual((await connection.execute(
                text("SHOW lock_timeout"))).scalar_one(), "30s")

    def test_custom_psycopg2_connection(self):
        # Scenario: Every connection path starts with a 30 s lock timeout
        _without_pgoptions(self)
        self.assertEqual(_custom_connection_settings("lock_timeout"),
                         ["30s"])

    def test_a_pooled_large_object_connection(self):
        # Scenario: Every connection path starts with a 30 s lock timeout
        large_object = LargeObject(0, "wb")
        try:
            self.assertEqual(_show(large_object._conn, "lock_timeout"),
                             ["30s"])
        finally:
            large_object.close()
            LargeObject.unlink(large_object.loid)


class TestLockTimeoutOverrides(unittest.TestCase):
    """PGOPTIONS and the URL's options reach the server, merged."""

    def setUp(self):
        _without_pgoptions(self)

    def test_pgoptions_is_merged(self):
        # Scenario: PGOPTIONS is merged, not dropped
        os.environ["PGOPTIONS"] = \
            "-c idle_in_transaction_session_timeout=5000"
        self.assertEqual(
            _custom_connection_settings(
                "lock_timeout", "idle_in_transaction_session_timeout"),
            ["30s", "5s"])

    def test_the_urls_options_beat_pgoptions_and_the_default(self):
        # Scenario: The URL's options beat PGOPTIONS and the default
        os.environ["PGOPTIONS"] = "-c lock_timeout=7000"
        url = make_url(config.database.url).update_query_dict(
            {"options": "-c lock_timeout=9000"})
        with patch.object(config.database, "url",
                          url.render_as_string(hide_password=False)):
            self.assertEqual(_custom_connection_settings("lock_timeout"),
                             ["9s"])


class TestIdleTimeoutOverrides(unittest.TestCase):
    """PGOPTIONS and the URL's options win over the idle default."""

    def setUp(self):
        _without_pgoptions(self)
        _as_program(self, "cmsEvaluationService 0")

    def test_pgoptions_and_the_urls_options_beat_the_default(self):
        # Scenario: PGOPTIONS and the URL's options beat the idle default
        os.environ["PGOPTIONS"] = \
            "-c idle_in_transaction_session_timeout=5000"
        self.assertEqual(_custom_connection_settings(
            "idle_in_transaction_session_timeout"), ["5s"])
        url = make_url(config.database.url).update_query_dict(
            {"options": "-c idle_in_transaction_session_timeout=9000"})
        with patch.object(config.database, "url",
                          url.render_as_string(hide_password=False)):
            self.assertEqual(_custom_connection_settings(
                "idle_in_transaction_session_timeout"), ["9s"])

    def test_the_kill_switch_turns_off_both_bounds(self):
        # Scenario: The kill switch turns off both bounds
        names = ("lock_timeout", "idle_in_transaction_session_timeout")
        with patch.object(config.database, "url",
                          with_kill_switch(config.database.url)):
            self.assertEqual(_custom_connection_settings(*names), ["0", "0"])
            switched = create_engine(
                with_connection_defaults(make_url(config.database.url)))
        self.addCleanup(switched.dispose)
        with switched.connect() as connection:
            for name in names:
                with self.subTest(name=name):
                    self.assertEqual(connection.execute(
                        text("SHOW " + name)).scalar_one(), "0")


def _with_a_short_idle_bound(url: URL) -> URL:
    """Return url with the CMS defaults and a 1 s idle bound, which its
    options set over any other.

    """
    return with_connection_defaults(url.update_query_dict(
        {"options": "-c idle_in_transaction_session_timeout=1000"}))


# Longer than the bound of _with_a_short_idle_bound.
IDLE_PAUSE_S = 2

TRY_LOCK = text("SELECT pg_try_advisory_xact_lock(3941)")
TAKE_LOCK = text("SELECT pg_advisory_xact_lock(3941)")


class TestTheIdleBoundFires(unittest.TestCase):
    """What the sync engine does after PostgreSQL ends an idle
    session.

    """

    def setUp(self):
        self.idle_engine = create_engine(
            _with_a_short_idle_bound(make_url(config.database.url)))
        self.addCleanup(self.idle_engine.dispose)

    def _lock_is_free(self) -> bool:
        with engine.connect() as connection:
            return connection.execute(TRY_LOCK).scalar_one()

    def test_the_lock_of_an_idle_transaction_is_released(self):
        # Scenario: An idle transaction is ended and its locks are released
        session = Session(self.idle_engine)
        session.execute(TAKE_LOCK)
        self.assertFalse(self._lock_is_free())
        time.sleep(IDLE_PAUSE_S)
        self.assertTrue(self._lock_is_free())
        # The close sends a rollback, which finds the connection gone.
        with self.assertRaises(DBAPIError):
            session.close()

    def _check_the_next_session_works(self, next_call: str) -> None:
        """Kill an idle session, then use it and a new one.

        next_call: the method that finds the connection gone.

        """
        with Session(self.idle_engine) as session:
            session.execute(text("SELECT 1"))
            time.sleep(IDLE_PAUSE_S)
            with self.assertRaises(DBAPIError) as caught:
                if next_call == "execute":
                    session.execute(text("SELECT 1"))
                else:
                    session.commit()
            self.assertTrue(is_disconnect(caught.exception))
            session.rollback()
            self.assertEqual(
                session.execute(text("SELECT 1")).scalar_one(), 1)
        with Session(self.idle_engine) as new_session:
            self.assertEqual(
                new_session.execute(text("SELECT 1")).scalar_one(), 1)

    def test_the_next_session_works_after_a_statement_found_the_kill(self):
        # Scenario: The next session of a service works after an idle kill
        self._check_the_next_session_works("execute")

    def test_the_next_session_works_after_a_commit_found_the_kill(self):
        # Scenario: The next session of a service works after an idle kill
        self._check_the_next_session_works("commit")

    def test_the_exit_of_session_gen_after_a_kill(self):
        # Scenario: The next session of a service works after an idle kill
        records: list[logging.LogRecord] = []
        handler = logging.Handler(logging.WARNING)
        handler.emit = records.append
        logger = logging.getLogger("cms.db.connect_options")
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        with patch("cms.db.session.Session",
                   sessionmaker(self.idle_engine)):
            with SessionGen() as session:
                session.execute(text("SELECT 1"))
                time.sleep(IDLE_PAUSE_S)
            self.assertLessEqual(len(records), 1)
            with SessionGen() as session:
                self.assertEqual(
                    session.execute(text("SELECT 1")).scalar_one(), 1)


class TestTheIdleBoundFiresOnTheAsyncEngine(unittest.IsolatedAsyncioTestCase):
    """The same on the async engine (psycopg 3)."""

    async def asyncSetUp(self):
        self.idle_engine = create_async_engine(
            _with_a_short_idle_bound(_async_database_url()))
        self.addAsyncCleanup(self.idle_engine.dispose)

    async def _check_the_next_session_works(self, next_call: str) -> None:
        """Kill an idle session, then use it and a new one.

        next_call: the method that finds the connection gone.

        """
        async with AsyncSession(self.idle_engine) as session:
            await session.execute(text("SELECT 1"))
            await asyncio.sleep(IDLE_PAUSE_S)
            with self.assertRaises(DBAPIError) as caught:
                if next_call == "execute":
                    await session.execute(text("SELECT 1"))
                else:
                    await session.commit()
            self.assertTrue(is_disconnect(caught.exception))
            await session.rollback()
            self.assertEqual(
                (await session.execute(text("SELECT 1"))).scalar_one(), 1)
        async with AsyncSession(self.idle_engine) as new_session:
            self.assertEqual(
                (await new_session.execute(text("SELECT 1"))).scalar_one(), 1)

    async def test_the_next_session_works_after_a_statement_found_the_kill(
            self):
        # Scenario: The next session of a service works after an idle kill
        await self._check_the_next_session_works("execute")

    async def test_the_next_session_works_after_a_commit_found_the_kill(self):
        # Scenario: The next session of a service works after an idle kill
        await self._check_the_next_session_works("commit")


class TestTheLockTimeoutFires(unittest.TestCase):

    def test_a_longer_lock_wait_fails_with_55p03(self):
        # Scenario: A lock wait longer than the bound fails with SQLSTATE 55P03
        holder = custom_psycopg2_connection()
        self.addCleanup(holder.close)
        holder.autocommit = True
        holder.cursor().execute("SELECT pg_advisory_lock(3939)")
        url = make_url(config.database.url).update_query_dict(
            {"options": "-c lock_timeout=1000"})
        waiter = create_engine(with_connection_defaults(url))
        self.addCleanup(waiter.dispose)
        with waiter.connect() as connection:
            started = time.monotonic()
            with self.assertRaises(OperationalError) as caught:
                connection.execute(text("SELECT pg_advisory_lock(3939)"))
            elapsed = time.monotonic() - started
        self.assertEqual(sqlstate(caught.exception.orig), "55P03")
        self.assertFalse(is_disconnect(caught.exception))
        self.assertGreaterEqual(elapsed, 1)
        self.assertLess(elapsed, 3)


if __name__ == "__main__":
    unittest.main()
