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

"""Tests for the MC-2 visibility guard of RWS group namespaces."""

import hashlib
import hmac
import json
import os
import re
import shutil
import tempfile
import threading
import time
import unittest
from base64 import b64encode
from importlib.resources import files
from unittest.mock import patch

import gevent
from gevent import socket
from gevent.monkey import get_original
from gevent.pywsgi import WSGIServer
from werkzeug.test import Client, create_environ

from cmscommon.crypto import build_password, hash_password
from cmscommon.eventsource import EventSource, Publisher, Subscriber
from cmsranking import visibility as visibility_module
from cmsranking.Config import Config
from cmsranking.RankingWebServer import NamespaceDispatcher, \
    build_ranking_app
from cmsranking.visibility import FROZEN_ROUTES, HIDDEN_SINCE_ALWAYS, \
    STAFF_COOKIE, VISIBILITY_FILE, VisibilityGuard, VisibilitySettings, \
    VisibilityState, parse_settings, public_frozen_banner, \
    staff_cookie_value


USERNAME = "rws"
PASSWORD = "secret"
AUTH = {"Authorization": "Basic " + b64encode(
    ("%s:%s" % (USERNAME, PASSWORD)).encode()).decode()}
CONTEST = {"name": "Day 1", "begin": 0, "end": 10, "score_precision": 0}
STAFF_HASH = build_password("s3cret", "plaintext")

# Every read endpoint of a namespace, including static files.
DATA_PATHS = ["contests/", "contests/c1", "tasks/", "teams/", "users/",
              "submissions/", "subchanges/", "sublist/u1", "scores",
              "history", "events", "config", "logo", "faces/u1",
              "flags/t1", "Ranking.js", "img/favicon.ico"]


class VisibilityTestCase(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.lib_dir = os.path.join(self.tmp, "lib")
        self.config = Config(username=USERNAME, password=PASSWORD,
                             lib_dir=self.lib_dir,
                             log_dir=os.path.join(self.tmp, "log"))
        self.web_dir = str(files("cmsranking") / "static")
        self.client = self.make_client()

    def make_client(self) -> Client:
        def make_app(lib_dir):
            return build_ranking_app(self.config, lib_dir, self.web_dir)
        dispatcher = NamespaceDispatcher(
            make_app(self.lib_dir), os.path.join(self.lib_dir, "groups"),
            make_app, USERNAME, PASSWORD, "Scoreboard")
        # The tests send their cookies explicitly: with a cookie jar the
        # client would replace a Cookie header of its own choosing.
        return Client(dispatcher, use_cookies=False)

    def put_contest(self, prefix: str):
        return self.client.put(
            prefix + "/contests/", data=json.dumps({"c1": CONTEST}),
            content_type="application/json", headers=AUTH)

    def put_visibility(self, group: str, hidden: bool,
                       staff_password: str | None = STAFF_HASH,
                       auth: bool = True):
        return self.client.put(
            "/%s/visibility" % group,
            data=json.dumps({"hidden": hidden,
                             "staff_password": staff_password}),
            content_type="application/json",
            headers=AUTH if auth else {})


class TestVisibilityUpdate(VisibilityTestCase):

    def test_group_without_state_is_public(self):
        self.put_contest("/olim")
        self.assertEqual(self.client.get("/olim/contests/").json,
                         {"c1": CONTEST})

    def test_put_requires_credentials(self):
        self.put_contest("/olim")
        response = self.put_visibility("olim", True, auth=False)
        self.assertEqual(response.status_code, 401)
        self.assertFalse(os.path.exists(os.path.join(
            self.lib_dir, "groups", "olim", VISIBILITY_FILE)))

    def test_put_rejects_bad_bodies(self):
        self.put_contest("/olim")
        for body in ["not json", json.dumps([]),
                     json.dumps({"hidden": "yes", "staff_password": None}),
                     json.dumps({"hidden": True, "staff_password": 3}),
                     json.dumps({"hidden": True,
                                 "staff_password": "no-method"})]:
            response = self.client.put(
                "/olim/visibility", data=body,
                content_type="application/json", headers=AUTH)
            self.assertEqual(response.status_code, 400, msg=body)

    def test_put_rejects_missing_keys(self):
        self.put_contest("/olim")
        for body in [{}, {"hidden": True}, {"staff_password": None}]:
            response = self.client.put(
                "/olim/visibility", data=json.dumps(body),
                content_type="application/json", headers=AUTH)
            self.assertEqual(response.status_code, 400, msg=body)

    def test_put_creates_namespace(self):
        self.assertEqual(self.put_visibility("omips", True).status_code,
                         204)
        self.assertTrue(os.path.isfile(os.path.join(
            self.lib_dir, "groups", "omips", VISIBILITY_FILE)))

    def test_namespace_created_hidden_is_forbidden(self):
        self.put_visibility("omips", True)
        for path in DATA_PATHS:
            response = self.client.get("/omips/" + path)
            self.assertEqual(response.status_code, 403, msg=path)
            self.assertEqual(response.headers["Cache-Control"], "no-store",
                             msg=path)

    def test_only_a_change_is_logged_at_info(self):
        # ProxyService sends the settings of every group at each sweep:
        # the same settings sent again must not fill the log.
        other_hash = build_password("0ther", "plaintext")
        with self.assertLogs("cmsranking.visibility", "DEBUG") as logs:
            self.put_visibility("olim", True)
            self.put_visibility("olim", True)
            self.put_visibility("olim", True, staff_password=other_hash)
            self.put_visibility("olim", False, staff_password=other_hash)
            self.put_visibility("olim", False, staff_password=other_hash)
        levels = [record.levelname for record in logs.records
                  if record.getMessage().startswith("Ranking group olim")]
        self.assertEqual(levels, ["INFO", "DEBUG", "INFO", "INFO", "DEBUG"])

    def test_state_persists_across_restart(self):
        self.put_contest("/olim")
        self.put_visibility("olim", True)
        self.client = self.make_client()
        self.assertEqual(self.client.get("/olim/contests/").status_code,
                         403)


class TestHiddenGroup(VisibilityTestCase):

    def setUp(self):
        super().setUp()
        self.put_contest("/olim")
        self.put_visibility("olim", True)

    def test_root_page_shows_notice(self):
        response = self.client.get("/olim/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "text/html")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        text = response.get_data(as_text=True)
        self.assertIn("Este ranking está oculto por ahora.", text)
        self.assertIn(
            '<title data-en="Hidden ranking">Ranking oculto</title>',
            text)
        self.assertIn('action="staff-login"', text)

    def test_ranking_html_shows_the_notice(self):
        for method in ("GET", "HEAD"):
            with self.subTest(method=method):
                response = self.client.open("/olim/Ranking.html",
                                            method=method)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "text/html")
                self.assertEqual(response.headers["Cache-Control"],
                                 "no-store")
                text = response.get_data(as_text=True)
                if method == "HEAD":
                    self.assertEqual(text, "")
                else:
                    self.assertIn(
                        '<title data-en="Hidden ranking">'
                        'Ranking oculto</title>', text)
                    self.assertIn('action="staff-login"', text)

    def test_notice_comes_back_by_itself(self):
        text = self.client.get("/olim/").get_data(as_text=True)
        self.assertIn('fetch("visibility", {cache: "no-store"})', text)
        self.assertIn("location.reload()", text)
        self.assertNotIn('fetch("config"', text)

    def test_failed_login_page_does_not_poll(self):
        # Reloading the answer to a POST would send the form again.
        with patch("cmsranking.visibility.gevent.sleep"):
            response = self.client.post("/olim/staff-login",
                                        data={"password": "wrong"})
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("fetch(", response.get_data(as_text=True))

    def test_every_data_endpoint_is_forbidden(self):
        for path in DATA_PATHS:
            response = self.client.get("/olim/" + path)
            self.assertEqual(response.status_code, 403, msg=path)
            self.assertEqual(response.headers["Cache-Control"], "no-store",
                             msg=path)

    def test_proxy_writes_still_accepted(self):
        response = self.client.put(
            "/olim/users/", data=json.dumps({}),
            content_type="application/json", headers=AUTH)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.get("/olim/users/").status_code, 403)

    def test_proxy_deletes_still_accepted(self):
        self.assertEqual(
            self.client.delete("/olim/contests/missing",
                               headers=AUTH).status_code, 404)
        self.assertEqual(
            self.client.delete("/olim/contests/c1",
                               headers=AUTH).status_code, 204)

    def test_anonymous_writes_get_a_uniform_401(self):
        # The guard answers before the store handlers, which look the key
        # up before checking the credentials: an anonymous DELETE would
        # tell which keys exist, and a PUT would reach the static files.
        wrong = {"Authorization": "Basic " + b64encode(
            (USERNAME + ":wrong").encode()).decode()}
        for method, path, headers in [
                ("PUT", "contests/c2", {}), ("PUT", "contests/", {}),
                ("PUT", "Ranking.js", {}), ("DELETE", "contests/c1", {}),
                ("DELETE", "contests/missing", {}),
                ("DELETE", "contests/", {}),
                ("DELETE", "contests/missing", wrong)]:
            with self.subTest(method=method, path=path):
                response = self.client.open(
                    "/olim/" + path, method=method, headers=headers,
                    data=json.dumps(CONTEST),
                    content_type="application/json")
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["Cache-Control"],
                                 "no-store")
                self.assertEqual(response.headers["WWW-Authenticate"],
                                 'Basic realm="Scoreboard"')
        existing = self.client.delete("/olim/contests/c1")
        missing = self.client.delete("/olim/contests/missing")
        self.assertEqual(existing.get_data(), missing.get_data())
        # None of them had any effect.
        self.put_visibility("olim", False)
        self.assertEqual(self.client.get("/olim/contests/").json,
                         {"c1": CONTEST})

    def test_anonymous_write_is_logged(self):
        with self.assertLogs("cmsranking.visibility", "WARNING"):
            self.client.delete("/olim/contests/c1")

    def test_proxy_credentials_do_not_open_reads(self):
        for path in DATA_PATHS:
            response = self.client.get("/olim/" + path, headers=AUTH)
            self.assertEqual(response.status_code, 403, msg=path)

    def test_visibility_is_only_special_for_get_and_put(self):
        self.assertEqual(self.client.get("/olim/visibility").status_code,
                         200)
        self.assertEqual(self.client.post("/olim/visibility").status_code,
                         403)
        self.assertEqual(self.client.delete("/olim/visibility").status_code,
                         401)

    def test_visibility_answers_the_public_view(self):
        secret = self.client.application.apps["olim"].state.secret
        staff = {"Cookie": "%s=%s" % (
            STAFF_COOKIE, staff_cookie_value(secret, "olim", STAFF_HASH))}
        for word in ("hidden", "live", "frozen"):
            if word == "live":
                self.put_visibility("olim", False)
            elif word == "frozen":
                self.client.put("/olim/visibility", data=json.dumps({
                    "hide_at": None, "show_at": None, "freeze_at": 1,
                    "unfreeze_at": None, "staff_password": STAFF_HASH}),
                    content_type="application/json", headers=AUTH)
            # Staff get the public view too, not the live one.
            for headers in ({}, staff):
                with self.subTest(word=word, staff=bool(headers)):
                    response = self.client.get("/olim/visibility",
                                               headers=headers)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.mimetype, "text/plain")
                    self.assertEqual(response.headers["Cache-Control"],
                                     "no-store")
                    self.assertEqual(response.get_data(as_text=True), word)

    def test_odd_methods_and_paths_stay_closed(self):
        paths = ["/events", "//events", "/events/", "/events?x=1",
                 "/%65vents"]
        for method in ["HEAD", "OPTIONS", "POST", "PATCH", "PUT", "DELETE"]:
            for path in paths:
                with self.subTest(method=method, path=path):
                    response = self.client.open("/olim" + path,
                                                method=method)
                    self.assertEqual(
                        response.status_code,
                        401 if method in ["PUT", "DELETE"] else 403)
                    self.assertEqual(response.headers["Cache-Control"],
                                     "no-store")

    def test_unhide_restores_public_access(self):
        self.put_visibility("olim", False)
        self.assertEqual(self.client.get("/olim/contests/").json,
                         {"c1": CONTEST})

    def test_root_ranking_and_other_groups_unaffected(self):
        self.put_contest("")
        self.put_contest("/omips")
        self.assertEqual(self.client.get("/contests/").status_code, 200)
        self.assertEqual(self.client.get("/omips/contests/").status_code,
                         200)

    def test_malformed_state_fails_closed(self):
        self.put_contest("/omips")
        path = os.path.join(self.lib_dir, "groups", "omips",
                            VISIBILITY_FILE)
        with open(path, "w") as f:
            f.write("{broken")
        with self.assertLogs("cmsranking.visibility", "ERROR"):
            self.client = self.make_client()
        self.assertEqual(self.client.get("/omips/contests/").status_code,
                         403)


class TestStaffLogin(VisibilityTestCase):

    def setUp(self):
        super().setUp()
        patcher = patch("cmsranking.visibility.gevent.sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)
        self.put_contest("/olim")
        self.put_visibility("olim", True)

    def login(self, password: str, group: str = "olim", **environ):
        return self.client.post(
            "/%s/staff-login" % group, data={"password": password},
            environ_overrides=environ)

    def cookie_from(self, response) -> str:
        header = response.headers["Set-Cookie"]
        return header.split(";", 1)[0].split("=", 1)[1]

    @staticmethod
    def with_cookie(cookie: str) -> dict[str, str]:
        return {"Cookie": "%s=%s" % (STAFF_COOKIE, cookie)}

    def test_login_sets_scoped_cookie_and_relative_redirect(self):
        response = self.login("s3cret", SCRIPT_NAME="/ranking")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "./")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        header = response.headers["Set-Cookie"]
        self.assertTrue(header.startswith(STAFF_COOKIE + "="))
        self.assertIn("HttpOnly", header)
        self.assertIn("SameSite=Lax", header)
        self.assertNotIn("Path=", header)
        self.assertNotIn("Secure", header)

    def test_secure_cookie_over_https(self):
        response = self.client.post(
            "/olim/staff-login", data={"password": "s3cret"},
            headers={"X-Forwarded-Proto": "https"})
        self.assertIn("Secure", response.headers["Set-Cookie"])
        response = self.login("s3cret", **{"wsgi.url_scheme": "https"})
        self.assertIn("Secure", response.headers["Set-Cookie"])

    def test_cookie_is_the_documented_hmac(self):
        # Spelled out here, not computed with staff_cookie_value, so a
        # change to what it signs (the group, the separator) is noticed.
        secret = self.client.application.apps["olim"].state.secret
        expected = hmac.new(bytes.fromhex(secret),
                            b"olim\n" + STAFF_HASH.encode(),
                            hashlib.sha256).hexdigest()
        self.assertEqual(self.cookie_from(self.login("s3cret")), expected)

    def test_staff_responses_of_a_hidden_group_are_not_cacheable(self):
        # A shared cache that ignores cookies must not keep what only the
        # staff may see, whatever the app says about caching it.
        headers = self.with_cookie(self.cookie_from(self.login("s3cret")))
        headers["Accept"] = "application/json"
        for path in DATA_PATHS:
            if path == "events":
                continue
            with self.subTest(path=path):
                response = self.client.get("/olim/" + path, headers=headers)
                self.assertNotEqual(response.status_code, 403)
                self.assertEqual(response.headers["Cache-Control"],
                                 "private, no-store")

    def test_staff_index_of_a_hidden_group_is_private(self):
        headers = self.with_cookie(self.cookie_from(self.login("s3cret")))
        for path in ("", "Ranking.html"):
            with self.subTest(path=path):
                response = self.client.get("/olim/" + path, headers=headers)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["Cache-Control"],
                                 "private, no-store")

    def test_visible_group_keeps_the_caching_of_the_app(self):
        self.put_visibility("olim", False)
        cookie = staff_cookie_value(
            self.client.application.apps["olim"].state.secret, "olim",
            STAFF_HASH)
        for headers in [{}, self.with_cookie(cookie)]:
            response = self.client.get("/olim/Ranking.js", headers=headers)
            self.assertEqual(response.headers["Cache-Control"],
                             "max-age=0, public")

    def test_staff_cookie_grants_access_and_banner(self):
        cookie = self.cookie_from(self.login("s3cret"))
        headers = self.with_cookie(cookie)
        self.assertEqual(
            self.client.get("/olim/contests/", headers=headers).json,
            {"c1": CONTEST})
        page = self.client.get("/olim/", headers=headers)
        self.assertEqual(page.status_code, 200)
        self.assertIn("Vista staff: este ranking está oculto al público",
                      page.get_data(as_text=True))

    def test_staff_get_the_banner_at_ranking_html(self):
        headers = self.with_cookie(self.cookie_from(self.login("s3cret")))
        page = self.client.get("/olim/Ranking.html", headers=headers)
        self.assertIn("Vista staff: este ranking está oculto al público",
                      page.get_data(as_text=True))

    def staff_page(self):
        """Get / as staff, and cut the banner out of it.

        return: the response and the banner.

        """
        with open(os.path.join(self.web_dir, "Ranking.html"), "rb") as f:
            original = f.read()
        after_tag = re.search(rb"<body[^>]*>", original).end()
        cookie = self.cookie_from(self.login("s3cret"))
        response = self.client.get("/olim/", headers=self.with_cookie(cookie))
        page = response.get_data()
        # Only the banner is added, and nothing else changes.
        self.assertTrue(page.startswith(original[:after_tag]))
        self.assertTrue(page.endswith(original[after_tag:]))
        return response, page[after_tag:len(page) - len(original[after_tag:])]

    def test_banner_stays_above_the_scoreboard(self):
        # The upper panel of the scoreboard is positioned at the top of
        # the page, over anything that is in the flow there. The banner
        # must be a bar of its own that no panel covers and that leaves
        # the panel alone.
        with open(os.path.join(self.web_dir, "Ranking.css")) as f:
            highest = max(int(z) for z in
                          re.findall(r"z-index:\s*(\d+)", f.read()))
        banner = self.staff_page()[1].decode("utf-8")
        style = re.search(r'style="([^"]*)"', banner).group(1)
        self.assertRegex(style, r"position:\s*fixed")
        self.assertRegex(style, r"(^|;)\s*bottom:\s*0")
        self.assertNotRegex(style, r"(^|;)\s*top:")
        self.assertGreater(
            int(re.search(r"z-index:\s*(\d+)", style).group(1)), highest)

    def banner_parts(self) -> tuple[str, str]:
        """Get the style rules and the style of the bar of the banner."""
        banner = self.staff_page()[1].decode("utf-8")
        rules = re.search(r"<style>(.*?)</style>", banner, re.DOTALL)
        self.assertIsNotNone(rules, "the banner reserves no room")
        return rules.group(1), re.search(r'<div style="([^"]*)"',
                                         banner).group(1)

    def test_scrolling_areas_leave_room_for_the_banner(self):
        # The scoreboard scrolls in areas that Ranking.css anchors to the
        # bottom of the page, where the fixed banner sits: it would cover
        # the last row, the arrow of the scrollbar and the link of the
        # side panel. Their room comes from the same property as the
        # height of the banner, so that the two always match.
        with open(os.path.join(self.web_dir, "Ranking.css")) as f:
            css = f.read()
        rules, style = self.banner_parts()
        variable = re.search(r"height:\s*var\((--[\w-]+)\)", style).group(1)
        for selector in ["#InnerFrame", "#SidePanel", "#UserDetail_bg"]:
            with self.subTest(selector=selector):
                bottom = re.search(
                    r"%s\s*\{[^}]*?\bbottom:\s*([^;]+);" % selector,
                    css).group(1)
                room = "var(%s)" % variable if bottom == "0" else \
                    "calc(%s + var(%s))" % (bottom, variable)
                self.assertRegex(rules, r"%s[^{}]*\{[^}]*\bbottom:\s*%s\s*[;}]"
                                 % (selector, re.escape(room)))

    def test_banner_lifts_the_search_overlay(self):
        # The team search dims the page with an overlay anchored to its
        # bottom, and its panel stops 48px above that: on a narrow screen
        # the banner is taller than that, and covers the panel's edge.
        public = public_frozen_banner(1_700_000_000).decode("utf-8")
        for who, banner in [("staff", self.banner_parts()[0]),
                            ("public", public)]:
            with self.subTest(banner=who):
                self.assertRegex(
                    banner, r"#TeamSearch_bg[^{}]*\{[^}]*\bbottom:\s*"
                    r"var\(--rws-banner\)\s*[;}]")

    def test_banner_height_fits_its_text(self):
        # One line and its padding, or two lines on a narrow screen.
        rules, style = self.banner_parts()

        def rem(pattern: str, text: str) -> float:
            return float(re.search(pattern + r"([\d.]+)rem", text).group(1))

        line = rem(r"font:[^;]*/", style)
        padding = rem(r"padding:\s*", style)
        wide = rem(r":root\s*\{--[\w-]+:\s*", rules)
        narrow = rem(r"@media[^{]*\{\s*:root\s*\{--[\w-]+:\s*", rules)
        self.assertAlmostEqual(wide, line + 2 * padding)
        self.assertGreaterEqual(narrow, 2 * line + 2 * padding)

    def test_banner_is_inserted_right_after_the_body_tag(self):
        response, banner = self.staff_page()
        page = response.get_data()
        self.assertIn(b"Vista staff", banner)
        self.assertIn(b'href="staff-logout"', banner)
        self.assertEqual(response.headers["Content-Length"], str(len(page)))
        self.assertEqual(response.headers["Cache-Control"],
                         "private, no-store")
        self.assertNotIn("Last-Modified", response.headers)

    def test_wrong_password(self):
        response = self.login("wrong")
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("Set-Cookie", response.headers)
        self.assertIn("Contraseña incorrecta.",
                      response.get_data(as_text=True))
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.sleep.assert_called_once_with(1.0)

    def test_login_is_a_post(self):
        response = self.client.get("/olim/staff-login")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_no_staff_password_means_nobody_logs_in(self):
        self.put_visibility("olim", True, staff_password=None)
        self.assertEqual(self.login("s3cret").status_code, 401)

    def test_empty_password_never_logs_in(self):
        self.put_visibility("olim", True, staff_password=build_password(
            "", "plaintext"))
        self.assertEqual(self.login("").status_code, 401)

    def test_password_change_invalidates_cookie(self):
        cookie = self.cookie_from(self.login("s3cret"))
        self.put_visibility("olim", True,
                            staff_password=build_password("new", "plaintext"))
        response = self.client.get(
            "/olim/contests/", headers=self.with_cookie(cookie))
        self.assertEqual(response.status_code, 403)

    def test_cookie_of_another_group_is_rejected(self):
        self.put_contest("/omips")
        self.put_visibility("omips", True)
        cookie = self.cookie_from(self.login("s3cret"))
        response = self.client.get(
            "/omips/contests/", headers=self.with_cookie(cookie))
        self.assertEqual(response.status_code, 403)

    def test_garbage_cookie_is_not_staff(self):
        # The cookie comes from the client: whatever it holds, the answer
        # is the same as for a request without it, never an error.
        for value in ["", "x" * 64, "caf\xe9", "\xc3\xa9"]:
            with self.subTest(value=value):
                response = self.client.get(
                    "/olim/contests/", headers=self.with_cookie(value))
                self.assertEqual(response.status_code, 403)

    def test_logout_clears_cookie(self):
        response = self.client.get("/olim/staff-logout")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "./")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        header = response.headers["Set-Cookie"]
        self.assertTrue(header.startswith(STAFF_COOKIE + "=;"))
        self.assertIn("Expires=", header)
        self.assertNotIn("Path=", header)

    def test_logout_is_a_get_and_works_for_visible_groups_too(self):
        self.assertEqual(
            self.client.post("/olim/staff-logout").status_code, 403)
        self.put_visibility("olim", False)
        self.assertEqual(
            self.client.get("/olim/staff-logout").status_code, 303)

    def test_non_ascii_password(self):
        self.put_visibility("olim", True, staff_password=build_password(
            "contraseña", "plaintext"))
        self.assertEqual(self.login("contraseña").status_code, 303)

    def test_password_is_read_verbatim(self):
        # AWS stores the password exactly as typed: no stripping.
        self.put_visibility("olim", True, staff_password=build_password(
            " contraseña ", "plaintext"))
        self.assertEqual(self.login("contraseña").status_code, 401)
        self.assertEqual(self.login(" contraseña ").status_code, 303)

    def test_bcrypt_password(self):
        self.put_visibility("olim", True,
                            staff_password=hash_password("s3cret"))
        self.assertEqual(self.login("s3cret").status_code, 303)

    def test_password_is_validated_off_the_hub(self):
        # bcrypt takes a while: run on the hub, it would stop every other
        # request meanwhile, so it has to run in a thread of its own.
        threads = []

        def validate(stored, password):
            threads.append(threading.get_ident())
            return True

        with patch("cmsranking.visibility.validate_password", validate):
            self.assertEqual(self.login("s3cret").status_code, 303)
        self.assertEqual(len(threads), 1)
        self.assertNotEqual(threads[0], threading.get_ident())

    def test_login_does_not_use_the_shared_threadpool(self):
        # Anonymous logins must not be able to fill the pool that the hub
        # shares with everything else, nor wait in a queue behind it.
        allocate_lock = get_original("_thread", "allocate_lock")
        gate = allocate_lock()
        gate.acquire()

        def blocker():
            if gate.acquire(timeout=5):
                gate.release()

        # Released in a chain: each blocker lets the next one go.
        self.addCleanup(gate.release)
        shared_pool = gevent.get_hub().threadpool
        for _ in range(shared_pool.maxsize):
            shared_pool.spawn(blocker)
        with gevent.Timeout(2):
            self.assertEqual(self.login("s3cret").status_code, 303)

    def test_unusable_hash_is_a_failed_login(self):
        for staff_password in ["md5:abc", "bcrypt:not-a-hash"]:
            with self.subTest(staff_password=staff_password):
                self.put_visibility("olim", True,
                                    staff_password=staff_password)
                response = self.login("abc")
                self.assertEqual(response.status_code, 401)
                self.assertNotIn("Set-Cookie", response.headers)

    def test_password_changed_during_validation_grants_nothing(self):
        # The check runs in a thread, so the group can change meanwhile.
        guard = self.client.application.apps["olim"]

        def validate(stored, password):
            guard.state.update(True, build_password("new", "plaintext"))
            return True

        with patch("cmsranking.visibility.validate_password", validate):
            response = self.login("s3cret")
        self.assertEqual(response.status_code, 303)
        response = self.client.get(
            "/olim/contests/",
            headers=self.with_cookie(self.cookie_from(response)))
        self.assertEqual(response.status_code, 403)

    def test_oversized_login_is_refused(self):
        response = self.login("x" * 1_000_000)
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertNotIn("Set-Cookie", response.headers)

    def test_login_body_limit_is_far_below_the_form_default(self):
        # A login form is tiny, so a body of a few kB is already too big.
        self.assertEqual(self.login("x" * 3000).status_code, 401)
        self.assertEqual(self.login("x" * 5000).status_code, 413)

    def test_visible_group_has_no_banner(self):
        self.put_visibility("olim", False)
        cookie = staff_cookie_value(
            self.client.application.apps["olim"].state.secret, "olim",
            STAFF_HASH)
        page = self.client.get("/olim/", headers=self.with_cookie(cookie))
        self.assertEqual(page.status_code, 200)
        self.assertNotIn("Vista staff", page.get_data(as_text=True))


class TestLoginQueueLimit(VisibilityTestCase):
    """Only so many password checks may wait for the login threads."""

    def setUp(self):
        super().setUp()
        # Not left to the code under test: a failing test must not leak
        # a count into the next one.
        patcher = patch.object(visibility_module, "_pending_logins", 0)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.put_contest("/olim")
        self.put_visibility("olim", True)

    def login(self, password: str):
        return self.client.post(
            "/olim/staff-login", data={"password": password})

    def test_logins_past_the_limit_get_a_503(self):
        # A real lock: after patch_all() even the original Event cannot
        # wake the OS thread that runs validate_password.
        gate = get_original("_thread", "allocate_lock")()
        gate.acquire()

        def open_gate():
            try:
                gate.release()
            except RuntimeError:
                pass  # already open

        # A thread left blocked would hang the login of the next tests.
        self.addCleanup(open_gate)
        calls = []

        def blocked(stored, password):
            calls.append(password)
            if gate.acquire(timeout=5):
                gate.release()
            return True

        with patch.object(visibility_module, "LOGIN_MAX_PENDING", 2):
            with patch.object(visibility_module, "validate_password",
                              blocked):
                waiting = [gevent.spawn(self.login, "x") for _ in range(2)]
                self.addCleanup(gevent.killall, waiting)
                with gevent.Timeout(5):
                    while len(calls) < 2:
                        gevent.sleep(0.01)
                with gevent.Timeout(1):
                    response = self.login("x")
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.headers["Retry-After"], "1")
                self.assertEqual(response.headers["Cache-Control"],
                                 "no-store")
                self.assertEqual(response.mimetype, "text/plain")
                self.assertEqual(
                    response.get_data(as_text=True),
                    "Demasiados intentos de acceso. "
                    "Intenta de nuevo en un momento.")
                self.assertEqual(len(calls), 2)
                open_gate()
                gevent.joinall(waiting, timeout=5, raise_error=True)
                self.assertEqual(len(calls), 2)
            # Both slots came back: with a count that stayed at 2 this
            # would be refused too.
            self.assertEqual(self.login("s3cret").status_code, 303)

    def test_a_failing_check_gives_its_slot_back(self):
        def unknown_method(stored, password):
            raise ValueError("unknown authentication method")

        with patch.object(visibility_module, "validate_password",
                          unknown_method), \
                patch("cmsranking.visibility.gevent.sleep"):
            statuses = [
                self.login("x").status_code
                for _ in range(visibility_module.LOGIN_MAX_PENDING + 2)]
        self.assertEqual(statuses, [401] * len(statuses))


class TestIndexPage(VisibilityTestCase):
    """A browser must ask again for the index page of a group.

    A browser may keep a page with a Last-Modified and no Cache-Control
    for a while without asking. A visitor who loaded it while the group
    was visible would then get the scoreboard, and none of the data, from
    its cache once the group is hidden, instead of the notice.

    """

    def setUp(self):
        super().setUp()
        self.put_contest("/olim")
        self.put_visibility("olim", False)

    def staff_cookie(self) -> dict[str, str]:
        secret = self.client.application.apps["olim"].state.secret
        return {"Cookie": "%s=%s" % (
            STAFF_COOKIE, staff_cookie_value(secret, "olim", STAFF_HASH))}

    def test_visible_index_is_revalidated(self):
        for method in ["GET", "HEAD"]:
            for headers in [{}, self.staff_cookie()]:
                with self.subTest(method=method, staff=bool(headers)):
                    response = self.client.open(
                        "/olim/", method=method, headers=headers)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.headers["Cache-Control"],
                                     "no-cache")

    def test_index_by_its_file_name_is_revalidated(self):
        # The same page, that a bookmark can name.
        for method in ["GET", "HEAD"]:
            for headers in [{}, self.staff_cookie()]:
                with self.subTest(method=method, staff=bool(headers)):
                    response = self.client.open(
                        "/olim/Ranking.html", method=method,
                        headers=headers)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.headers["Cache-Control"],
                                     "no-cache")

    def test_visible_index_is_the_page_as_it_is(self):
        with open(os.path.join(self.web_dir, "Ranking.html"), "rb") as f:
            original = f.read()
        for headers in [{}, self.staff_cookie()]:
            with self.subTest(staff=bool(headers)):
                response = self.client.get("/olim/", headers=headers)
                self.assertEqual(response.get_data(), original)

    def test_returning_visitor_gets_the_notice(self):
        response = self.client.get("/olim/")
        self.assertEqual(response.headers["Cache-Control"], "no-cache")
        self.assertNotIn("staff-login", response.get_data(as_text=True))
        self.put_visibility("olim", True)
        response = self.client.get("/olim/")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn('action="staff-login"', response.get_data(as_text=True))

    def test_static_files_are_revalidated(self):
        # A file kept without asking could be older than the page that
        # loads it, after an update.
        for path in ("/Ranking.html", "/Ranking.js", "/olim/Ranking.js"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.headers["Cache-Control"],
                                 "max-age=0, public")
                again = self.client.get(path, headers={
                    "If-None-Match": response.headers["ETag"]})
                self.assertEqual(again.status_code, 304)
                self.assertEqual(again.get_data(), b"")

    def test_index_of_the_root_ranking_is_revalidated(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-cache")
        self.assertIn("Last-Modified", response.headers)


class TestOpenConnections(unittest.TestCase):

    def test_open_stream_is_cut_when_hidden(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        state_holder = {}

        def streaming_app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])

            def body():
                yield b"event 1\n"
                # The group gets hidden while the stream is open.
                state_holder["guard"].state.update(True, None)
                yield b"event 2\n"
            return body()

        guard = VisibilityGuard(streaming_app, tmp, "olim", USERNAME,
                                PASSWORD, "Scoreboard")
        state_holder["guard"] = guard
        response = Client(guard).get("/events")
        self.assertEqual(response.get_data(), b"event 1\n")

    def test_open_stream_is_cut_by_the_clock_alone(self):
        # The group gets hidden by its schedule, with no PUT involved.
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)

        def streaming_app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])

            def body():
                yield b"event 1\n"
                clock.return_value = 100
                yield b"event 2\n"
            return body()

        guard = VisibilityGuard(streaming_app, tmp, "olim", USERNAME,
                                PASSWORD, "Scoreboard")
        guard.state.update_settings(VisibilitySettings(hide_at=100))
        with patch("cmsranking.visibility.time.time",
                   return_value=99) as clock:
            response = Client(guard).get("/events")
            # Read inside the block: after it the real clock is far past
            # 100, and would cut the stream whatever the app did.
            self.assertEqual(response.get_data(), b"event 1\n")

    def test_open_frozen_stream_is_cut_when_hidden(self):
        # A static file that a frozen group passes to the public, being
        # sent when the group gets hidden.
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        state_holder = {}

        def streaming_app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])

            def body():
                yield b"part 1\n"
                state_holder["guard"].state.update(True, None)
                yield b"part 2\n"
            return body()

        guard = VisibilityGuard(streaming_app, tmp, "olim", USERNAME,
                                PASSWORD, "Scoreboard")
        state_holder["guard"] = guard
        guard.state.update_settings(VisibilitySettings(freeze_at=1))
        response = Client(guard).get("/Ranking.js")
        self.assertEqual(response.get_data(), b"part 1\n")

    def get_write_stream(self, guard_class=VisibilityGuard):
        """Get /events from an app that hides its group mid-stream.

        The app sends its data through write(), as the real /events
        handler does, and gives up when write() raises.

        guard_class: the guard to put in front of the app.

        return: the response.

        """
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        state_holder = {}

        def writing_app(environ, start_response):
            write = start_response(
                "200 OK", [("Content-Type", "text/plain")])
            write(b"event 1\n")
            # The group gets hidden while the stream is open.
            state_holder["guard"].state.update(True, None)
            try:
                write(b"event 2\n")
            except Exception:
                pass
            return []

        guard = guard_class(writing_app, tmp, "olim", USERNAME, PASSWORD,
                            "Scoreboard")
        state_holder["guard"] = guard
        return Client(guard).get("/events")

    def test_write_stream_is_cut_when_hidden(self):
        response = self.get_write_stream()
        self.assertEqual(response.get_data(), b"event 1\n")

    def test_write_stream_of_staff_is_cut_when_the_view_changes(self):
        class StaffGuard(VisibilityGuard):
            def _is_staff(self, request):
                return True

        response = self.get_write_stream(StaffGuard)
        self.assertEqual(response.get_data(), b"event 1\n")

    def test_staff_of_a_hidden_group_get_private_no_store(self):
        # The header is set on the way out, so the /events handler must
        # still find the server handler where it looks for it.
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        seen = []

        class Handler:
            headers = None

            def start_response(self, status, headers, exc_info=None):
                self.headers = headers
                return lambda data: None

        class StaffGuard(VisibilityGuard):
            def _is_staff(self, request):
                return True

        def app(environ, start_response):
            seen.append(getattr(start_response, "__self__", None))
            start_response("200 OK", [("Cache-Control", "max-age=60"),
                                      ("X-Other", "kept")])
            return []

        handler = Handler()
        guard = StaffGuard(app, tmp, "olim", USERNAME, PASSWORD,
                           "Scoreboard")
        guard.state.update(True, None)
        guard(create_environ("/config"), handler.start_response)
        self.assertEqual(seen, [handler])
        self.assertEqual(handler.headers, [
            ("X-Other", "kept"), ("Cache-Control", "private, no-store")])

    def test_app_still_finds_the_server_handler(self):
        # The /events handler reads start_response.__self__ to spot the
        # gevent handler, so the guard must not hide it.
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        seen = []

        class Handler:
            def start_response(self, status, headers, exc_info=None):
                return lambda data: None

        def app(environ, start_response):
            seen.append(getattr(start_response, "__self__", None))
            start_response("204 No Content", [])
            return []

        handler = Handler()
        guard = VisibilityGuard(app, tmp, "olim", USERNAME, PASSWORD,
                                "Scoreboard")
        guard(create_environ("/events"), handler.start_response)
        self.assertEqual(seen, [handler])


class TestRealEventStream(VisibilityTestCase):
    """The real /events handler, behind a real gevent server."""

    def connect(self, request: bytes) -> socket.socket:
        """Send a request to the app behind a real server.

        request: the whole HTTP request.

        return: the connection, with nothing read from it yet.

        """
        server = WSGIServer(("127.0.0.1", 0), self.client.application,
                            log=None)
        server.start()
        self.addCleanup(server.stop)
        stream = socket.create_connection(("127.0.0.1", server.server_port),
                                          timeout=3)
        self.addCleanup(stream.close)
        stream.sendall(request)
        return stream

    @staticmethod
    def cookie_line(cookie: str | None) -> bytes:
        """Return the header line of a staff cookie, if there is one."""
        return b"" if cookie is None else \
            b"Cookie: %s=%s\r\n" % (STAFF_COOKIE.encode(), cookie.encode())

    def open_stream(self, cookie: str | None = None) -> socket.socket:
        cookie_line = self.cookie_line(cookie)
        stream = self.connect(b"GET /olim/events HTTP/1.1\r\nHost: rws\r\n"
                              b"Accept: text/event-stream\r\n" + cookie_line
                              + b"\r\n")
        self.assertIn(b"200 OK", stream.recv(65536))
        return stream

    def staff_cookie(self) -> str:
        secret = self.client.application.apps["olim"].state.secret
        return staff_cookie_value(secret, "olim", STAFF_HASH)

    @staticmethod
    def drain(stream: socket.socket) -> tuple[bytes, bool]:
        """Read until the server closes the stream or the timeout expires.

        return: the received bytes and whether the server closed it.

        """
        received = b""
        try:
            while True:
                chunk = stream.recv(65536)
                if not chunk:
                    return received, True
                received += chunk
        except socket.timeout:
            return received, False

    def put_second_contest(self):
        return self.client.put(
            "/olim/contests/c2", data=json.dumps(CONTEST),
            content_type="application/json", headers=AUTH)

    def test_stream_is_closed_without_data_when_group_gets_hidden(self):
        self.put_contest("/olim")
        stream = self.open_stream()
        self.put_visibility("olim", True)
        self.put_second_contest()
        received, closed = self.drain(stream)
        self.assertNotIn(b"c2", received)
        self.assertTrue(closed)

    def test_stream_of_a_visible_group_keeps_delivering(self):
        self.put_contest("/olim")
        stream = self.open_stream()
        self.put_second_contest()
        self.assertIn(b"data:create c2", stream.recv(65536))

    def test_staff_stream_of_a_hidden_group_delivers(self):
        self.put_contest("/olim")
        self.put_visibility("olim", True)
        stream = self.open_stream(cookie=self.staff_cookie())
        self.put_second_contest()
        self.assertIn(b"data:create c2", stream.recv(65536))

    def test_staff_stream_is_closed_when_the_password_changes(self):
        self.put_contest("/olim")
        self.put_visibility("olim", True)
        stream = self.open_stream(cookie=self.staff_cookie())
        self.put_visibility("olim", True,
                            staff_password=build_password("new", "plaintext"))
        self.put_second_contest()
        received, closed = self.drain(stream)
        self.assertNotIn(b"c2", received)
        self.assertTrue(closed)


class TestStreamsAcrossTransitions(TestRealEventStream):
    """Event streams across freezes, changes and restarts."""

    # A reload event and a ping, as the chunks of an event stream.
    RELOAD = b"14\r\nevent:reload\ndata:\n\n\r\n"
    PING = b"2\r\n:\n\r\n"
    # What beta sends to a reconnection that its cache cannot serve: the
    # first ping, then a reinit that browsers do not dispatch.
    BETA_REINIT = b"2\r\n:\n\r\ne\r\nevent:reinit\n\n\r\n"

    def put_freeze(self, freeze_at: int, unfreeze_at: int | None = None,
                   staff_password: str | None = STAFF_HASH):
        """Freeze the group olim from freeze_at to unfreeze_at."""
        self.client.put("/olim/visibility", data=json.dumps({
            "hide_at": None, "show_at": None, "freeze_at": freeze_at,
            "unfreeze_at": unfreeze_at, "staff_password": staff_password}),
            content_type="application/json", headers=AUTH)

    def put_data(self, path: str, data: dict):
        """Send data to a store of olim, as the proxy does."""
        self.client.put("/olim/" + path, data=json.dumps(data),
                        content_type="application/json", headers=AUTH)

    def put_submission(self):
        """Send a task, a user and a submission of theirs to olim."""
        self.put_data("tasks/", {"t": TestFrozenPublicView.TASK})
        self.put_data("users/", {"u": {"f_name": "U", "l_name": "U",
                                       "team": None}})
        self.put_data("submissions/", {"s": {"user": "u", "task": "t",
                                             "time": 100}})

    def put_score(self, key: str = "c", score: float = 40.0):
        """Score the submission of put_submission: a score event only."""
        self.put_data("subchanges/", {key: {"submission": "s", "time": 100,
                                            "score": score}})

    def put_scored_submission(self):
        """Send a task, a user and a submission that scores 40 to olim."""
        self.put_submission()
        self.put_score()

    def short_pings(self, seconds: float):
        """Make the event streams ping after seconds of silence."""
        patcher = patch.object(EventSource, "_PING_TIMEOUT", seconds)
        patcher.start()
        self.addCleanup(patcher.stop)

    def get_events(self, path: str, last_event_id: str,
                   cookie: str | None = None) -> bytes:
        """Reconnect to an event stream and return what it sends at once.

        path: the path of the event stream.
        last_event_id: the ID of the last event the client got.
        cookie: the staff cookie to send, if any.

        return: the response, headers included, as read until the
            stream is idle for half a second.

        """
        stream = self.connect(
            b"GET %s HTTP/1.1\r\nHost: rws\r\nAccept: text/event-stream\r\n"
            b"Last-Event-ID: %s\r\n%s\r\n"
            % (path.encode(), last_event_id.encode(),
               self.cookie_line(cookie)))
        stream.settimeout(0.5)
        received = self.drain(stream)[0]
        # What is asserted absent must not be absent for lack of time.
        self.assertIn(b"200 OK", received)
        return received

    @staticmethod
    def drain_for(stream: socket.socket,
                  seconds: float) -> tuple[bytes, bool]:
        """Read until the server closes the stream, for at most seconds.

        Unlike drain, it ends even if pings keep coming.

        stream: the connection to read from.
        seconds: how long to read for at most.

        return: the received bytes and whether the server closed it.

        """
        received = b""
        deadline = time.monotonic() + seconds
        try:
            while (left := deadline - time.monotonic()) > 0:
                stream.settimeout(left)
                chunk = stream.recv(65536)
                if not chunk:
                    return received, True
                received += chunk
        except socket.timeout:
            pass
        return received, False

    def assert_reloaded_at_once(self, stream: socket.socket,
                                seconds: float = 3):
        """Check that a stream got one reload before any ping, and ended.

        stream: the connection to read from.
        seconds: how long the reload may take.

        """
        received, closed = self.drain_for(stream, seconds)
        self.assertEqual(received.count(b"event:reload"), 1)
        self.assertTrue(closed)

    def test_staff_stream_is_told_to_reload_when_the_group_gets_hidden(self):
        self.put_contest("/olim")
        self.put_visibility("olim", False)
        stream = self.open_stream(cookie=self.staff_cookie())
        self.put_visibility("olim", True)
        self.assert_reloaded_at_once(stream)

    def test_public_stream_reloads_at_once_when_the_group_gets_hidden(self):
        self.put_contest("/olim")
        stream = self.open_stream()
        self.put_visibility("olim", True)
        self.assert_reloaded_at_once(stream)

    def test_public_stream_reloads_at_once_when_the_group_is_unfrozen(self):
        self.put_contest("/olim")
        self.put_freeze(1)
        stream = self.open_stream()
        self.put_freeze(1, unfreeze_at=2)
        self.assert_reloaded_at_once(stream)

    def test_public_stream_reloads_when_a_rounded_up_unfreeze_comes(self):
        # ProxyService rounds unfreeze_at up to the next whole second, so
        # for a click the update comes before the time that it carries.
        self.put_contest("/olim")
        self.put_freeze(1)
        stream = self.open_stream()
        self.put_freeze(1, unfreeze_at=int(time.time()) + 1)
        self.assert_reloaded_at_once(stream, 4)

    def test_staff_stream_reloads_when_a_rounded_up_show_comes(self):
        self.put_contest("/olim")
        self.put_visibility("olim", True)
        stream = self.open_stream(cookie=self.staff_cookie())
        self.client.put("/olim/visibility", data=json.dumps({
            "hide_at": 0, "show_at": int(time.time()) + 1,
            "freeze_at": None, "unfreeze_at": None,
            "staff_password": STAFF_HASH}),
            content_type="application/json", headers=AUTH)
        self.assert_reloaded_at_once(stream, 4)

    def test_a_password_change_alone_sends_no_reload(self):
        self.put_contest("/olim")
        stream = self.open_stream()
        self.put_visibility("olim", False,
                            staff_password=build_password("new", "plaintext"))
        self.put_second_contest()
        # A reload would come before c2.
        received = stream.recv(65536)
        self.assertIn(b"data:create c2", received)
        self.assertNotIn(b"event:reload", received)

    def test_frozen_stream_drops_score_events(self):
        self.put_contest("/olim")
        # Frozen since the epoch, until far in the future.
        self.put_freeze(1)
        stream = self.open_stream()
        self.put_scored_submission()
        stream.settimeout(0.5)
        data, _ = self.drain(stream)
        self.assertNotIn(b"event:score", data)
        self.assertIn(b"event:user", data)

    def test_a_dropped_score_change_sends_nothing_before_the_ping(self):
        # Nothing the client gets may tell when a score changed.
        self.short_pings(2.0)
        self.put_contest("/olim")
        self.put_freeze(1)
        self.put_submission()
        stream = self.open_stream()
        opened = time.monotonic()
        gevent.sleep(1.0)
        self.put_score()
        stream.settimeout(4)
        chunk = stream.recv(65536)
        elapsed = time.monotonic() - opened
        self.assertEqual(chunk, b"2\r\n:\n\r\n")
        # The regular ping, 2 s after the stream opened: not sent at the
        # score change (1 s), nor 2 s after it (3 s).
        self.assertGreaterEqual(elapsed, 1.5)
        self.assertLess(elapsed, 2.9)

    def assert_revoked_staff_stream_is_cut(self, staff_password: str | None):
        """Revoke the staff access of an open stream of a frozen group.

        staff_password: the new staff password; the windows stay.

        """
        self.put_contest("/olim")
        self.put_freeze(1)
        self.put_submission()
        stream = self.open_stream(cookie=self.staff_cookie())
        self.put_freeze(1, staff_password=staff_password)
        self.put_score()
        stream.settimeout(0.5)
        received, closed = self.drain(stream)
        # The page reloads into the public view.
        self.assertEqual(received, self.RELOAD)
        self.assertTrue(closed)

    def test_frozen_staff_stream_is_cut_when_the_password_changes(self):
        self.assert_revoked_staff_stream_is_cut(
            build_password("new", "plaintext"))

    def test_frozen_staff_stream_is_cut_when_the_password_is_removed(self):
        self.assert_revoked_staff_stream_is_cut(None)

    def test_dropped_score_events_do_not_decide_the_reinit(self):
        # With room for two events, two score changes push out of the
        # cache all the events that the client may get.
        self.config.buffer_size = 2
        self.put_contest("/olim")
        self.put_freeze(1)
        self.put_submission()
        last_id = "%x" % int(time.time() * 1_000_000)
        self.put_score("c1", 40.0)
        self.put_score("c2", 90.0)
        data = self.get_events("/olim/events", last_id)
        self.assertNotIn(b"reinit", data)
        self.assertNotIn(b"event:score", data)

    def test_replayed_score_events_are_dropped_while_frozen(self):
        self.put_contest("/olim")
        self.put_freeze(1)
        # The last event the client got came after the freeze started.
        last_id = "%x" % int(time.time() * 1_000_000)
        self.put_scored_submission()
        data = self.get_events("/olim/events", last_id)
        self.assertNotIn(b"event:reload", data)
        self.assertNotIn(b"event:score", data)
        self.assertIn(b"event:user", data)

    def test_reconnect_after_a_change_is_told_to_reload(self):
        self.put_contest("/olim")
        old_id = "%x" % int((time.time() - 60) * 1_000_000)
        self.put_freeze(1)
        response = self.client.get("/olim/events",
                                   headers={"Last-Event-ID": old_id})
        self.assertIn(b"event:reload\ndata:\n\n", response.get_data())

    def test_staff_reconnect_to_a_frozen_group_is_told_to_reload(self):
        self.put_contest("/olim")
        old_id = "%x" % int((time.time() - 60) * 1_000_000)
        self.put_freeze(1)
        data = self.get_events("/olim/events", old_id, self.staff_cookie())
        self.assertIn(b"event:reload\ndata:\n\n", data)

    def test_staff_reconnect_to_a_hidden_group_is_told_to_reload(self):
        self.put_contest("/olim")
        old_id = "%x" % int((time.time() - 60) * 1_000_000)
        self.put_visibility("olim", True)
        data = self.get_events("/olim/events", old_id, self.staff_cookie())
        self.assertIn(b"event:reload\ndata:\n\n", data)

    def test_public_reconnect_to_a_hidden_group_is_told_to_reload(self):
        # A browser does not reconnect after an error, so a 403 would
        # leave the old scoreboard on the page.
        self.put_contest("/olim")
        old_id = "%x" % int((time.time() - 60) * 1_000_000)
        newer_id = "%x" % int((time.time() + 60) * 1_000_000)
        self.put_visibility("olim", True)
        data = self.get_events("/olim/events", old_id)
        self.assertEqual(data.split(b"\r\n\r\n", 1)[1],
                         b"event:reload\ndata:\n\n")
        self.assertNotIn(b"Day 1", data)
        # Only a reconnection that missed the change is told to reload.
        for headers in [{}, {"Last-Event-ID": "not-hex"},
                        {"Last-Event-ID": newer_id}]:
            with self.subTest(headers=headers):
                response = self.client.get("/olim/events", headers=headers)
                self.assertEqual(response.status_code, 403)

    def test_a_first_connection_older_than_a_change_is_told_to_reload(self):
        # The page's first connection sends the ID in the query, and only
        # the browser's reconnections send it in a header.
        self.put_contest("/olim")
        old_id = "%x" % int((time.time() - 60) * 1_000_000)
        self.put_freeze(1)
        response = self.client.get("/olim/events?last_event_id=" + old_id)
        self.assertEqual(response.get_data(), b"event:reload\ndata:\n\n")

    def test_open_stream_is_cut_when_the_freeze_starts(self):
        self.short_pings(0.5)
        self.put_contest("/olim")
        start = time.time()
        self.put_freeze(int(start) + 2)
        stream = self.open_stream()
        # A ping is the first write after freeze_at.
        received, closed = self.drain_for(stream, 5)
        self.assertEqual(received.replace(self.PING, b""), self.RELOAD)
        self.assertTrue(closed)

    def test_open_stream_is_cut_when_the_freeze_ends(self):
        self.short_pings(0.5)
        self.put_contest("/olim")
        self.put_submission()
        start = time.time()
        self.put_freeze(1, int(start) + 2)
        stream = self.open_stream()
        # A ping is the first write after unfreeze_at.
        received, closed = self.drain_for(stream, 5)
        self.assertEqual(received.replace(self.PING, b""), self.RELOAD)
        self.assertTrue(closed)
        # The stream the browser opens then is not filtered.
        stream = self.open_stream()
        self.put_score()
        stream.settimeout(0.5)
        data, _ = self.drain(stream)
        self.assertIn(b"event:score", data)

    def test_frozen_stream_is_cut_when_hidden(self):
        self.put_contest("/olim")
        self.put_freeze(1)
        stream = self.open_stream()
        self.put_visibility("olim", True)
        self.put_second_contest()
        received, closed = self.drain(stream)
        self.assertEqual(received, self.RELOAD)
        self.assertTrue(closed)

    def test_open_page_is_told_to_reload_when_hidden(self):
        # A browser does not retry a stream that got a 403: without the
        # reload, the page would keep showing the scoreboard.
        self.put_contest("/olim")
        stream = self.open_stream()
        self.put_visibility("olim", True)
        self.put_second_contest()
        received, closed = self.drain(stream)
        self.assertEqual(received, self.RELOAD)
        self.assertTrue(closed)

    def test_open_page_is_told_to_reload_when_frozen(self):
        self.put_contest("/olim")
        self.put_submission()
        stream = self.open_stream()
        self.put_freeze(1)
        # The next write: a score change made after the freeze.
        self.put_score()
        received, closed = self.drain(stream)
        self.assertEqual(received, self.RELOAD)
        self.assertTrue(closed)

    @staticmethod
    def body(response: bytes) -> bytes:
        """Return the body of a raw HTTP response, still chunked."""
        return response.split(b"\r\n\r\n", 1)[1]

    def test_the_root_ranking_is_as_on_beta_after_a_restart(self):
        # The root ranking has no guard: this is what the event source
        # itself sends, a reinit that browsers do not dispatch.
        self.put_contest("")
        before = "%x" % int(time.time() * 1_000_000)
        # A restart: the data is read from disk, the event cache is empty.
        self.client = self.make_client()
        after = "%x" % int(time.time() * 1_000_000)
        for last_id in (before, after):
            self.assertEqual(self.body(self.get_events("/events", last_id)),
                             self.BETA_REINIT)

    def test_a_future_window_does_not_cut_open_streams(self):
        self.put_contest("/olim")
        stream = self.open_stream()
        # Scheduling tomorrow's freeze changes nothing that the page shows.
        self.put_freeze(int(time.time()) + 86400)
        self.put_second_contest()
        self.assertIn(b"data:create c2", stream.recv(65536))

    def test_a_group_without_windows_is_as_on_beta_after_a_restart(self):
        self.put_contest("/olim")
        self.put_visibility("olim", False)
        before = "%x" % int(time.time() * 1_000_000)
        self.client = self.make_client()
        # No reload: the reinit of an empty cache, as on beta.
        self.assertEqual(self.body(self.get_events("/olim/events", before)),
                         self.BETA_REINIT)

    def test_a_live_group_with_past_windows_is_as_on_beta_after_a_restart(
            self):
        # Hidden once and shown again: the group keeps both times.
        self.put_contest("/olim")
        self.client.put("/olim/visibility", data=json.dumps({
            "hide_at": 1, "show_at": 2, "freeze_at": None,
            "unfreeze_at": None, "staff_password": STAFF_HASH}),
            content_type="application/json", headers=AUTH)
        before = "%x" % int(time.time() * 1_000_000)
        self.client = self.make_client()
        self.assertEqual(self.body(self.get_events("/olim/events", before)),
                         self.BETA_REINIT)

    def test_a_frozen_group_still_reloads_after_a_restart(self):
        self.put_contest("/olim")
        self.put_freeze(1)
        before = "%x" % int(time.time() * 1_000_000)
        self.client = self.make_client()
        response = self.client.get("/olim/events",
                                   headers={"Last-Event-ID": before})
        self.assertEqual(response.get_data(), b"event:reload\ndata:\n\n")

    def test_staff_stream_of_a_group_without_windows_is_as_on_beta(self):
        # Beta cut a staff stream whose access was revoked only while the
        # group was hidden: on a visible group it shows what the public
        # sees anyway.
        self.put_contest("/olim")
        self.put_visibility("olim", False)
        stream = self.open_stream(cookie=self.staff_cookie())
        self.put_visibility("olim", False,
                            staff_password=build_password("new", "plaintext"))
        self.put_second_contest()
        self.assertIn(b"data:create c2", stream.recv(65536))

    def test_a_group_without_windows_is_as_on_beta_after_an_overflow(self):
        self.config.buffer_size = 2
        self.put_contest("/olim")
        last_id = "%x" % int(time.time() * 1_000_000)
        for user in ("u1", "u2", "u3"):
            self.put_data("users/", {user: {"f_name": "U", "l_name": "U",
                                            "team": None}})
        self.assertEqual(self.body(self.get_events("/olim/events", last_id)),
                         self.BETA_REINIT)

    def test_score_traffic_does_not_change_a_frozen_reinit(self):
        # The public client of a frozen group asks, with the ID of an
        # event it got, whether it missed something: the answer must not
        # tell how many scores changed since.
        self.config.buffer_size = 2
        self.put_contest("/olim")
        self.put_submission()
        self.put_freeze(1)
        stream = self.open_stream()
        for user in ("u1", "u2"):
            self.put_data("users/", {user: {"f_name": "U", "l_name": "U",
                                            "team": None}})
        stream.settimeout(0.5)
        received, _ = self.drain(stream)
        marker = re.findall(rb"id:(\w+)", received)[0].decode()
        before = self.get_events("/olim/events", marker)
        self.put_score("c1", 40.0)
        self.put_score("c2", 90.0)
        after = self.get_events("/olim/events", marker)
        self.assertEqual(b"reinit" in after, b"reinit" in before)
        self.assertNotIn(b"reinit", after)


class TestDroppedEvents(unittest.TestCase):
    """The event cache, for subscribers that must not get some events."""

    SCORES = frozenset({"score"})
    # The reinit that a frozen page dispatches, and beta's, that no page
    # dispatches.
    REINIT = b"event:reinit\ndata:\n\n"
    BETA_REINIT = b"event:reinit\n\n"

    @staticmethod
    def pending(subscriber: Subscriber) -> bytes:
        """Return what the subscriber has to send now, without waiting."""
        with gevent.Timeout(0.01, False):
            return b"".join(subscriber.get())
        return b""

    @staticmethod
    def id_now() -> str:
        """Return an event ID strictly between the events around it."""
        time.sleep(0.001)
        now = "%x" % int(time.time() * 1_000_000)
        time.sleep(0.001)
        return now

    def test_only_dropped_events_send_nothing(self):
        publisher = Publisher(10)
        subscriber = publisher.get_subscriber(dropped=self.SCORES)
        publisher.put("score", "u t 40.0")
        publisher.put("score", "u t 90.0")
        self.assertEqual(self.pending(subscriber), b"")

    def test_dropped_event_between_two_others(self):
        publisher = Publisher(10)
        subscriber = publisher.get_subscriber(dropped=self.SCORES)
        publisher.put("user", "create u1")
        publisher.put("score", "u1 t 40.0")
        publisher.put("user", "create u2")
        data = self.pending(subscriber)
        self.assertEqual(re.findall(rb"data:(.*)", data),
                         [b"create u1", b"create u2"])

    def test_data_that_looks_like_a_dropped_event_is_kept(self):
        publisher = Publisher(10)
        subscriber = publisher.get_subscriber(dropped=self.SCORES)
        publisher.put("user", "event:score")
        self.assertIn(b"data:event:score", self.pending(subscriber))

    def test_replay_skips_dropped_events(self):
        publisher = Publisher(10)
        last_id = self.id_now()
        publisher.put("score", "u t 40.0")
        publisher.put("user", "create u")
        data = self.pending(publisher.get_subscriber(last_id, self.SCORES))
        self.assertEqual(re.findall(rb"data:(.*)", data), [b"create u"])

    def test_evicted_dropped_events_do_not_ask_to_reinit(self):
        publisher = Publisher(2)
        publisher.put("user", "create u")
        last_id = self.id_now()
        for score in ("40.0", "90.0", "100.0"):
            publisher.put("score", "u t " + score)
        self.assertEqual(
            self.pending(publisher.get_subscriber(last_id, self.SCORES)), b"")
        # The same client, when it gets the scores, did miss one.
        self.assertEqual(self.pending(publisher.get_subscriber(last_id)),
                         self.BETA_REINIT)

    def test_score_traffic_does_not_move_the_reinit(self):
        # Markers: the IDs of events that a frozen client got. Whether it
        # is asked to reinit with each must not count the score changes.
        publisher = Publisher(3)
        live = publisher.get_subscriber(dropped=self.SCORES)
        for user in range(5):
            publisher.put("user", "update u%d" % user)
        markers = [m.decode() for m in
                   re.findall(rb"id:(\w+)", self.pending(live))]

        def reinits() -> list[bool]:
            return [self.pending(publisher.get_subscriber(
                marker, self.SCORES)) == self.REINIT for marker in markers]

        before = reinits()
        for score in range(4):
            publisher.put("score", "u0 t %d" % score)
        self.assertEqual(reinits(), before)
        # u0 was evicted, the others are still in the cache.
        self.assertEqual(before, [True, False, False, False, False])

    def test_a_missed_evicted_event_asks_to_reinit(self):
        publisher = Publisher(2)
        before = self.id_now()
        publisher.put("user", "create u1")
        between = self.id_now()
        publisher.put("user", "create u2")
        publisher.put("user", "create u3")
        self.assertEqual(
            self.pending(publisher.get_subscriber(before, self.SCORES)),
            self.REINIT)
        # A client that got u1, the one evicted, missed nothing gone.
        data = self.pending(publisher.get_subscriber(between, self.SCORES))
        self.assertEqual(re.findall(rb"data:(.*)", data),
                         [b"create u2", b"create u3"])

    def test_a_cache_without_room(self):
        publisher = Publisher(0)
        before = self.id_now()
        publisher.put("user", "create u")
        self.assertEqual(
            self.pending(publisher.get_subscriber(before, self.SCORES)),
            self.REINIT)
        self.assertEqual(self.pending(
            publisher.get_subscriber(self.id_now(), self.SCORES)), b"")

    def test_other_subscribers_are_answered_as_on_beta(self):
        # Beta replays if the ID is not older than the oldest event in the
        # cache, and sends its reinit otherwise, even from an empty cache.
        publisher = Publisher(2)
        live = publisher.get_subscriber()
        self.assertEqual(
            self.pending(publisher.get_subscriber(self.id_now())),
            self.BETA_REINIT)
        publisher.put("user", "create u1")
        between = self.id_now()
        publisher.put("user", "create u2")
        publisher.put("user", "create u3")
        u2 = re.findall(rb"id:(\w+)", self.pending(live))[1].decode()
        self.assertEqual(self.pending(publisher.get_subscriber(between)),
                         self.BETA_REINIT)
        data = self.pending(publisher.get_subscriber(u2))
        self.assertEqual(re.findall(rb"data:(.*)", data), [b"create u3"])


class TestLoginBodyLimit(VisibilityTestCase):
    """The login form is tiny: a bigger body is refused, however sent.

    Behind a real gevent server, which streams chunked bodies to the app
    and so leaves it to the app to stop reading them.

    """

    BOUNDARY = b"XXboundaryXX"
    FORM = b"Content-Type: application/x-www-form-urlencoded\r\n"
    MULTIPART = b"Content-Type: multipart/form-data; boundary=%s\r\n" \
        % BOUNDARY

    def setUp(self):
        super().setUp()
        self.put_contest("/olim")
        self.put_visibility("olim", True)
        server = WSGIServer(("127.0.0.1", 0), self.client.application,
                            log=None)
        server.start()
        self.addCleanup(server.stop)
        self.port = server.server_port

    def post(self, content_type: bytes, body: bytes,
             chunked: bool) -> socket.socket:
        """Send a login request, with the body chunked or not."""
        if chunked:
            head = b"Transfer-Encoding: chunked\r\n"
            body = b"".join(
                b"%x\r\n%s\r\n" % (len(body[i:i + 8192]), body[i:i + 8192])
                for i in range(0, len(body), 8192)) + b"0\r\n\r\n"
        else:
            head = b"Content-Length: %d\r\n" % len(body)
        stream = socket.create_connection(("127.0.0.1", self.port),
                                          timeout=3)
        self.addCleanup(stream.close)
        stream.sendall(b"POST /olim/staff-login HTTP/1.1\r\nHost: rws\r\n"
                       + content_type + head + b"\r\n" + body)
        return stream

    def multipart_with_file(self, size: int) -> bytes:
        return (b"--%s\r\nContent-Disposition: form-data; name=\"upload\"; "
                b"filename=\"a.bin\"\r\nContent-Type: "
                b"application/octet-stream\r\n\r\n%s\r\n--%s--\r\n"
                % (self.BOUNDARY, b"x" * size, self.BOUNDARY))

    def assert_refused(self, stream: socket.socket):
        received, closed = TestRealEventStream.drain(stream)
        self.assertTrue(received.startswith(b"HTTP/1.1 413"), received[:60])
        self.assertIn(b"Cache-Control: no-store", received)
        self.assertNotIn(b"Set-Cookie", received)
        # The rest of the body is not read by the app: no keep-alive.
        self.assertTrue(closed)

    def test_urlencoded_body_over_the_limit(self):
        # Both sides of the 500 kB that werkzeug allows a form by default,
        # and only when the length is declared.
        for size in [65536, 1_000_000]:
            for chunked in [False, True]:
                with self.subTest(size=size, chunked=chunked):
                    self.assert_refused(self.post(
                        self.FORM, b"password=" + b"x" * size, chunked))

    def test_multipart_file_part_over_the_limit(self):
        body = self.multipart_with_file(65536)
        for chunked in [False, True]:
            with self.subTest(chunked=chunked):
                self.assert_refused(self.post(self.MULTIPART, body, chunked))

    def test_normal_login_still_works(self):
        for chunked in [False, True]:
            with self.subTest(chunked=chunked):
                stream = self.post(self.FORM, b"password=s3cret", chunked)
                received = stream.recv(65536)
                self.assertTrue(received.startswith(b"HTTP/1.1 303"),
                                received[:60])
                self.assertIn(b"Set-Cookie: " + STAFF_COOKIE.encode(),
                              received)


class TestCutBody(unittest.TestCase):
    """A body cut short must not leave the browser waiting for the rest."""

    def test_connection_is_closed_when_the_body_is_cut(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)

        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain"),
                                      ("Content-Length", "12")])

            def body():
                yield b"first\n"
                # The group gets hidden while the body is being sent.
                guard.state.update(True, None)
                yield b"second"
            return body()

        guard = VisibilityGuard(app, tmp, "olim", USERNAME, PASSWORD,
                                "Scoreboard")
        server = WSGIServer(("127.0.0.1", 0), guard, log=None)
        server.start()
        self.addCleanup(server.stop)
        stream = socket.create_connection(("127.0.0.1", server.server_port),
                                          timeout=3)
        self.addCleanup(stream.close)
        stream.sendall(b"GET /file HTTP/1.1\r\nHost: rws\r\n\r\n")
        received, closed = TestRealEventStream.drain(stream)
        self.assertIn(b"first\n", received)
        self.assertNotIn(b"second", received)
        self.assertTrue(closed)


class TestPublicFrozenBanner(unittest.TestCase):

    def set_time_zone(self, value: str):
        """Make the process live in a time zone, until the test ends.

        value: a POSIX TZ string, e.g. CST6.

        """
        saved = os.environ.get("TZ")

        def restore():
            if saved is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = saved
            time.tzset()

        self.addCleanup(restore)
        os.environ["TZ"] = value
        time.tzset()

    def test_text_and_link(self):
        # 2023-11-14 22:13:20 UTC.
        for zone, expected in [("CST6", "16:13 (CST)"),
                               ("EET-2", "00:13 (EET)")]:
            with self.subTest(zone=zone):
                self.set_time_zone(zone)
                banner = public_frozen_banner(1_700_000_000).decode("utf-8")
                self.assertIn("Ranking congelado desde las %s" % expected,
                              banner)
                self.assertIn('<a style="color:inherit" href="staff-login">'
                              'Acceso staff</a>', banner)


class TestVisibilityState(unittest.TestCase):

    def test_update_is_persisted_with_a_stable_secret(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        state = VisibilityState(tmp)
        state.update(True, STAFF_HASH)
        secret = state.secret
        state.update(False, None)
        reloaded = VisibilityState(tmp)
        self.assertEqual((reloaded.hidden, reloaded.staff_password,
                          reloaded.secret), (False, None, secret))


class TestUnreadableState(unittest.TestCase):
    """A state file that is there but cannot be used hides the group."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        # rmtree cannot enter a directory that has lost its permissions.
        self.addCleanup(os.chmod, self.tmp, 0o700)
        self.path = os.path.join(self.tmp, VISIBILITY_FILE)

    def assert_fails_closed(self):
        with self.assertLogs("cmsranking.visibility", "ERROR"):
            state = VisibilityState(self.tmp)
        self.assertEqual((state.hidden, state.staff_password), (True, None))

    def test_no_file_means_visible(self):
        state = VisibilityState(self.tmp)
        self.assertEqual((state.hidden, state.staff_password),
                         (False, None))

    def test_directory_instead_of_file(self):
        os.mkdir(self.path)
        self.assert_fails_closed()

    def test_link_to_itself(self):
        # os.path.exists() says False for it, although the file is there.
        os.symlink(VISIBILITY_FILE, self.path)
        self.assert_fails_closed()

    @unittest.skipIf(os.geteuid() == 0, "root reads any file")
    def test_file_without_read_permission(self):
        with open(self.path, "w") as f:
            json.dump({"hidden": False, "staff_password": None,
                       "secret": "00"}, f)
        os.chmod(self.path, 0)
        self.assert_fails_closed()

    @unittest.skipIf(os.geteuid() == 0, "root enters any directory")
    def test_directory_without_search_permission(self):
        with open(self.path, "w") as f:
            json.dump({"hidden": False, "staff_password": None,
                       "secret": "00"}, f)
        os.chmod(self.tmp, 0)
        self.assert_fails_closed()

    def test_json_that_is_not_an_object(self):
        # A number or a string has no secret to pop.
        for content in ["3", '"hidden"']:
            with self.subTest(content=content):
                with open(self.path, "w") as f:
                    f.write(content)
                self.assert_fails_closed()

    def test_new_format_with_bad_times(self):
        times = {"hide_at": None, "show_at": None, "freeze_at": None,
                 "unfreeze_at": None, "staff_password": None,
                 "secret": "00"}
        for bad in [{"hide_at": True}, {"hide_at": 20, "show_at": 20}]:
            with self.subTest(bad=bad):
                with open(self.path, "w") as f:
                    json.dump(dict(times, **bad), f)
                self.assert_fails_closed()


class TestVisibilitySettings(unittest.TestCase):

    def test_new_format(self):
        s = parse_settings({"hide_at": 10, "show_at": 20, "freeze_at": None,
                            "unfreeze_at": None, "staff_password": STAFF_HASH})
        self.assertEqual((s.hide_at, s.show_at, s.staff_password),
                         (10, 20, STAFF_HASH))
        self.assertTrue(s.hidden(10))
        self.assertFalse(s.hidden(20))

    def test_old_format(self):
        self.assertEqual(
            parse_settings({"hidden": True, "staff_password": None}),
            HIDDEN_SINCE_ALWAYS)
        self.assertEqual(
            parse_settings({"hidden": False, "staff_password": None}),
            VisibilitySettings())

    def test_hidden_wins_over_frozen(self):
        s = VisibilitySettings(hide_at=10, freeze_at=5)
        self.assertTrue(s.frozen(7))
        self.assertFalse(s.frozen(12))
        self.assertTrue(s.hidden(12))

    def test_rejects(self):
        for body in [
                {"hide_at": True, "show_at": None, "freeze_at": None,
                 "unfreeze_at": None, "staff_password": None},
                {"hide_at": 1.5, "show_at": None, "freeze_at": None,
                 "unfreeze_at": None, "staff_password": None},
                {"hide_at": 20, "show_at": 20, "freeze_at": None,
                 "unfreeze_at": None, "staff_password": None},
                {"hide_at": None, "show_at": None, "freeze_at": 30,
                 "unfreeze_at": 10, "staff_password": None},
                {"hidden": True, "hide_at": 3, "staff_password": None},
                {"hide_at": None, "staff_password": None},
                []]:
            with self.assertRaises(ValueError, msg=body):
                parse_settings(body)

    def test_last_change(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        state = VisibilityState(tmp)
        state.update_settings(VisibilitySettings(freeze_at=100,
                                                 unfreeze_at=200))
        state.changed_at = 50
        self.assertEqual(state.last_change(99), 50)
        self.assertEqual(state.last_change(150), 100)
        self.assertEqual(state.last_change(250), 200)

    def test_only_a_change_of_the_view_now_counts(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        state = VisibilityState(tmp)
        state.changed_at = 50

        def update(now: float, **fields) -> float:
            with patch("cmsranking.visibility.time.time", return_value=now):
                state.update_settings(VisibilitySettings(
                    staff_password=STAFF_HASH, **fields))
            return state.changed_at

        # Only the staff password differs: the public sees the same.
        self.assertEqual(update(60), 50)
        self.assertEqual(update(60), 50)
        # Windows in the future: their times count when they pass.
        self.assertEqual(update(80, hide_at=100), 50)
        self.assertEqual(update(80, freeze_at=90, unfreeze_at=200), 50)
        # Frozen now, as of another time: another snapshot.
        self.assertEqual(update(120, freeze_at=90, unfreeze_at=200), 50)
        self.assertEqual(update(130, freeze_at=110, unfreeze_at=200), 130)
        # Still frozen as of the same time: the same snapshot.
        self.assertEqual(update(140, freeze_at=110, unfreeze_at=300), 130)
        # Hidden now.
        self.assertEqual(update(150, hide_at=150, freeze_at=110), 150)
        # Still hidden: what the frozen view would be does not matter.
        self.assertEqual(update(160, hide_at=150, freeze_at=120), 150)
        # Visible now.
        self.assertEqual(update(170), 170)


class TestScheduledHiding(VisibilityTestCase):

    def put_settings(self, group: str, **times):
        body = {"hide_at": None, "show_at": None, "freeze_at": None,
                "unfreeze_at": None, "staff_password": STAFF_HASH}
        body.update(times)
        return self.client.put("/%s/visibility" % group,
                               data=json.dumps(body),
                               content_type="application/json", headers=AUTH)

    def test_hidden_only_inside_the_window(self):
        self.put_contest("/olim")
        self.assertEqual(self.put_settings("olim", hide_at=100,
                                           show_at=200).status_code, 204)
        with patch("cmsranking.visibility.time.time", return_value=99):
            self.assertEqual(
                self.client.get("/olim/contests/").status_code, 200)
        with patch("cmsranking.visibility.time.time", return_value=100):
            self.assertEqual(
                self.client.get("/olim/contests/").status_code, 403)
        with patch("cmsranking.visibility.time.time", return_value=200):
            self.assertEqual(
                self.client.get("/olim/contests/").status_code, 200)

    def test_settings_survive_a_restart(self):
        self.put_contest("/olim")
        self.put_settings("olim", hide_at=100, show_at=200)
        self.client = self.make_client()
        with patch("cmsranking.visibility.time.time", return_value=150):
            self.assertEqual(
                self.client.get("/olim/contests/").status_code, 403)

    def test_old_file_is_read(self):
        group_dir = os.path.join(self.lib_dir, "groups", "olim")
        os.makedirs(group_dir)
        with open(os.path.join(group_dir, VISIBILITY_FILE), "w") as f:
            json.dump({"hidden": True, "staff_password": None,
                       "secret": "ab" * 32}, f)
        state = VisibilityState(group_dir)
        self.assertEqual(state.settings, HIDDEN_SINCE_ALWAYS)
        # The staff cookies signed with the secret survive the upgrade.
        self.assertEqual(state.secret, "ab" * 32)


class TestFrozenPublicView(VisibilityTestCase):

    TASK = {"name": "T", "short_name": "t", "contest": "c1", "order": 0,
            "max_score": 100.0, "extra_headers": [], "score_precision": 0,
            "score_mode": "max"}
    LIVE = {"early": {"t": 40.0}, "late": {"t": 90.0}}
    # The handlers of the scores, the history and the submissions refuse a
    # client that does not accept JSON, as the scoreboard's ajax calls do.
    JSON = {"Accept": "application/json"}

    def setUp(self):
        super().setUp()
        self.put_contest("/olim")
        for path, data in [
                ("tasks/", {"t": self.TASK}),
                ("users/", {
                    "early": {"f_name": "E", "l_name": "E", "team": None},
                    "late": {"f_name": "L", "l_name": "L", "team": None}}),
                ("submissions/", {
                    "s1": {"user": "early", "task": "t", "time": 100},
                    "s2": {"user": "late", "task": "t", "time": 300}}),
                ("subchanges/", {
                    "c1": {"submission": "s1", "time": 100, "score": 40.0},
                    "c2": {"submission": "s2", "time": 300, "score": 90.0}})]:
            self.assertEqual(self.client.put(
                "/olim/" + path, data=json.dumps(data),
                content_type="application/json",
                headers=AUTH).status_code, 204)
        self.client.put("/olim/visibility", data=json.dumps({
            "hide_at": None, "show_at": None, "freeze_at": 200,
            "unfreeze_at": 400, "staff_password": STAFF_HASH}),
            content_type="application/json", headers=AUTH)

    def at(self, now):
        return patch("cmsranking.visibility.time.time", return_value=now)

    def test_public_scores_are_the_snapshot(self):
        with self.at(350):
            response = self.client.get("/olim/scores", headers=self.JSON)
        self.assertEqual(response.json, {"early": {"t": 40.0}})
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_public_history_and_sublist_are_cut(self):
        with self.at(350):
            history = self.client.get("/olim/history", headers=self.JSON)
            self.assertEqual([h[2] for h in history.json], [100])
            sublist = self.client.get("/olim/sublist/late", headers=self.JSON)
            self.assertEqual(sublist.json, [])

    def test_raw_stores_are_forbidden(self):
        with self.at(350):
            for path in ("submissions/", "subchanges/", "submissions/s2"):
                self.assertEqual(
                    self.client.get("/olim/" + path).status_code, 403, path)

    def test_unknown_paths_are_forbidden(self):
        # The filter is an allow-list: what is not classified is refused.
        with self.at(350):
            for method, path in [("GET", "whatever"),
                                 ("GET", "whatever/deeper"),
                                 ("HEAD", "whatever"), ("POST", "whatever"),
                                 ("GET", "ranking.html"),
                                 ("GET", "Ranking.html.bak")]:
                with self.subTest(method=method, path=path):
                    response = self.client.open("/olim/" + path,
                                                method=method)
                    self.assertEqual(response.status_code, 403)
                    self.assertEqual(response.headers["Cache-Control"],
                                     "no-store")

    def test_static_files_pass(self):
        names = os.listdir(self.web_dir) + ["img/favicon.ico"]
        with self.at(350):
            for name in names:
                if os.path.isdir(os.path.join(self.web_dir, name)):
                    continue
                with self.subTest(name=name):
                    self.assertEqual(
                        self.client.get("/olim/" + name).status_code, 200)

    def test_other_data_passes(self):
        with self.at(350):
            for path in ("contests/", "tasks/", "users/", "config"):
                self.assertEqual(
                    self.client.get("/olim/" + path).status_code, 200, path)

    def test_staff_see_it_live(self):
        secret = self.client.application.apps["olim"].state.secret
        cookie = staff_cookie_value(secret, "olim", STAFF_HASH)
        with self.at(350):
            response = self.client.get("/olim/scores", headers=dict(
                self.JSON, Cookie="%s=%s" % (STAFF_COOKIE, cookie)))
        self.assertEqual(response.json, self.LIVE)

    def test_unfrozen_at_the_exact_end(self):
        with self.at(400):
            self.assertEqual(
                self.client.get("/olim/scores", headers=self.JSON).json,
                self.LIVE)

    def test_banners_and_staff_login_page(self):
        with self.at(350):
            page = self.client.get("/olim/").get_data(as_text=True)
            login = self.client.get("/olim/staff-login")
        self.assertIn("Ranking congelado desde las", page)
        self.assertIn('href="staff-login"', page)
        self.assertEqual(login.status_code, 200)
        self.assertIn('name="password"', login.get_data(as_text=True))
        # The tab must not say that the ranking is hidden.
        self.assertIn('<title data-en="Staff login">Acceso staff</title>',
                      login.get_data(as_text=True))
        self.assertNotIn("Ranking oculto", login.get_data(as_text=True))

    def test_a_conditional_get_still_gets_the_banner(self):
        # A browser that kept the page from when the group was live asks
        # whether it changed: a 304 would show it without the bar.
        live = self.client.get("/olim/Ranking.html")
        for header, value in [
                ("If-None-Match", live.headers["ETag"]),
                ("If-Modified-Since", live.headers["Last-Modified"])]:
            with self.subTest(header=header), self.at(350):
                response = self.client.get("/olim/Ranking.html",
                                           headers={header: value})
                self.assertEqual(response.status_code, 200)
                self.assertIn("Ranking congelado desde las",
                              response.get_data(as_text=True))

    def test_every_index_path_gets_the_banner(self):
        with self.at(350):
            for path in ("", "Ranking.html"):
                with self.subTest(path=path):
                    page = self.client.get("/olim/" + path)
                    self.assertIn("Ranking congelado desde las",
                                  page.get_data(as_text=True))

    def test_staff_login_page_does_not_poll(self):
        # visibility answers "frozen" then: a poll would reload the page
        # every 15 s, and wipe the password being typed.
        with self.at(350):
            page = self.client.get("/olim/staff-login")
        self.assertNotIn("fetch(", page.get_data(as_text=True))

    def test_staff_login_works_while_frozen(self):
        with self.at(350):
            response = self.client.post("/olim/staff-login",
                                        data={"password": "s3cret"})
        self.assertEqual(response.status_code, 303)

    def staff_headers(self) -> dict[str, str]:
        secret = self.client.application.apps["olim"].state.secret
        cookie = staff_cookie_value(secret, "olim", STAFF_HASH)
        return {"Cookie": "%s=%s" % (STAFF_COOKIE, cookie)}

    def test_staff_get_the_frozen_banner(self):
        with self.at(350):
            for path in ("", "Ranking.html"):
                with self.subTest(path=path):
                    page = self.client.get(
                        "/olim/" + path, headers=self.staff_headers()
                    ).get_data(as_text=True)
                    self.assertIn("Vista staff: ranking congelado", page)
                    self.assertNotIn("Ranking congelado desde las", page)

    def test_staff_pages_of_a_frozen_group_are_private(self):
        # A shared cache that ignores cookies must not keep the live view,
        # nor the page with the staff banner.
        with self.at(350):
            for path in ("", "Ranking.html", "config", "scores"):
                with self.subTest(path=path):
                    response = self.client.get(
                        "/olim/" + path, headers=dict(
                            self.JSON, **self.staff_headers()))
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.headers["Cache-Control"],
                                     "private, no-store")

    def test_public_index_of_a_frozen_group_is_revalidated(self):
        with self.at(350):
            for path in ("", "Ranking.html"):
                with self.subTest(path=path):
                    response = self.client.get("/olim/" + path)
                    self.assertEqual(response.headers["Cache-Control"],
                                     "no-cache")

    def test_wrong_password_while_frozen(self):
        with self.at(350), patch("cmsranking.visibility.gevent.sleep"):
            response = self.client.post("/olim/staff-login",
                                        data={"password": "wrong"})
        self.assertEqual(response.status_code, 401)
        text = response.get_data(as_text=True)
        self.assertIn("Acceso del staff al ranking en vivo.", text)
        self.assertIn(
            '<title data-en="Staff login">Acceso staff</title>',
            text)
        self.assertNotIn("Este ranking está oculto", text)
        self.assertNotIn("Ranking oculto", text)

    def test_writes_are_still_authenticated_while_frozen(self):
        # The proxy keeps feeding a frozen group, also the stores that the
        # public may not read: the writes are answered before the freeze
        # is applied.
        data = json.dumps({
            "c1": {"submission": "s1", "time": 100, "score": 40.0}})
        with self.at(350):
            anonymous = self.client.put(
                "/olim/subchanges/", data=data,
                content_type="application/json")
            proxy = self.client.put(
                "/olim/subchanges/", data=data,
                content_type="application/json", headers=AUTH)
        self.assertEqual(anonymous.status_code, 401)
        self.assertEqual(proxy.status_code, 204)

    def test_hidden_wins_over_frozen(self):
        self.client.put("/olim/visibility", data=json.dumps({
            "hide_at": 300, "show_at": None, "freeze_at": 200,
            "unfreeze_at": 400, "staff_password": STAFF_HASH}),
            content_type="application/json", headers=AUTH)
        with self.at(350):
            self.assertEqual(
                self.client.get("/olim/scores",
                                headers=self.JSON).status_code, 403)
            page = self.client.get("/olim/").get_data(as_text=True)
        self.assertIn("Este ranking está oculto por ahora.", page)
        self.assertNotIn("congelado", page)

    def test_every_route_is_classified(self):
        # A new data endpoint must be classified before it can leak.
        app = build_ranking_app(
            self.config, os.path.join(self.tmp, "x"), self.web_dir)
        # SharedDataMiddleware -> DispatcherMiddleware
        dispatcher = app.app
        mounts = {m.strip("/").split("/")[0] for m in dispatcher.mounts}
        routes = {r.rule.strip("/").split("/")[0]
                  for r in dispatcher.app.router.iter_rules()}
        # The static files are served from the top level as well.
        static = set(os.listdir(self.web_dir))
        self.assertLessEqual(mounts | routes | static,
                             set(FROZEN_ROUTES) | {""})


if __name__ == "__main__":
    unittest.main()
