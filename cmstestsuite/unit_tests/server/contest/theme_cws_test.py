#!/usr/bin/env python3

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

"""Tests for the color theme of CWS: the pages and the stylesheets.

Nothing here renders a page in a browser; the tests read the templates and
the CSS text.

"""

import importlib.resources
import re
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from cms.io.web_service import StaticFileHasher
from cms.server.contest.jinja2_toolbox import CWS_ENVIRONMENT
from cms.server.contest.server import ContestWebServer
from cmstestsuite.unit_tests.server.themecss import CWS_CSS, CWS_DARK, \
    CWS_STATIC, LITERAL_COLOR, light_set, read_block


TEMPLATES = importlib.resources.files("cms.server.contest") \
    .joinpath("templates")


def render_page(template: str, languages: int = 1, **params) -> str:
    handler = MagicMock()
    handler.get_argument.side_effect = lambda name, default=None: default
    translation = SimpleNamespace(identifier="en", name="English")
    params.setdefault("static_url", lambda *parts: "/".join(parts))
    params.setdefault("url", lambda *parts: "/" + "/".join(map(str, parts)))
    params.setdefault("contest_url",
                      lambda *parts: "/c/" + "/".join(parts))
    params.setdefault("xsrf_form_html", "")
    params.setdefault("handler", handler)
    params.setdefault("translation", translation)
    params.setdefault("contest", SimpleNamespace(
        description="Contest", name="c", languages=[],
        allow_registration=True))
    params.setdefault("available_translations", {
        "l%d" % i: SimpleNamespace(name="Language %d" % i)
        for i in range(languages)})
    params.setdefault("cookie_translation", None)
    params.setdefault("automatic_translation", translation)
    params.setdefault("gettext", lambda text: text)
    params.setdefault("ngettext", lambda one, many, n: one if n == 1 else many)
    return CWS_ENVIRONMENT.get_template(template).render(**params)


def contest_list_page() -> str:
    now = datetime(2026, 1, 1)
    group = lambda stop: SimpleNamespace(stop=stop)  # noqa: E731
    contests = {name: SimpleNamespace(name=name, description=name,
                                      main_group=group(stop))
                for name, stop in (("open", now + timedelta(days=1)),
                                   ("ended", now - timedelta(days=1)))}
    return render_page("contest_list.html", contest_list=contests, now=now)


def pages() -> dict[str, str]:
    """Return the html of the pages that extend base.html directly, and of
    the login page (contest.html, which has the contest navbar)."""
    return {
        "login": render_page("contest.html"),
        "login with languages": render_page("contest.html", languages=2),
        "contest list": contest_list_page(),
        "error": render_page("error.html", status_code=500,
                             invalid_body=False),
        "register": render_page("register.html", MAX_INPUT_LENGTH=100, MIN_PASSWORD_LENGTH=6,
                                 teams=[]),
    }


class TestCwsPages(unittest.TestCase):

    def test_the_switch_is_on_every_page(self):
        # Scenario: The switch is on every page
        for name, html in pages().items():
            select = re.findall(r'<select id="theme"[^>]*>(.*?)</select>',
                                html, re.S)
            self.assertEqual(len(select), 1, name)
            self.assertEqual(
                re.findall(r'<option value="(\w+)">(\w+)</option>',
                           select[0]),
                [("system", "Sistema"), ("light", "Claro"),
                 ("dark", "Oscuro")], name)

    def test_the_switch_is_present_with_a_single_language(self):
        # Scenario: CWS with a single language
        # (the language select only renders with several languages)
        pages_by_name = pages()
        self.assertNotIn('id="lang"', pages_by_name["login"])
        self.assertIn('id="theme"', pages_by_name["login"])
        self.assertIn('id="lang"', pages_by_name["login with languages"])
        self.assertIn('id="theme"', pages_by_name["login with languages"])

    def test_the_script_loads_in_head_before_the_stylesheets(self):
        # Scenario: A saved dark choice with a light system
        # (a blocking script in <head> before any stylesheet runs before the
        # body is painted)
        for name, html in pages().items():
            head = html[:html.index("</head>")]
            script = head.index('src="static/theme.js"')
            self.assertNotRegex(head[script:script + 40], r"defer|async")
            self.assertLess(script, head.index('<link rel="stylesheet"'),
                            name)
            self.assertNotIn("data-theme", html, name)
            self.assertNotIn("data-bs-theme", html, name)

    def test_the_stylesheets_load_after_bootstrap(self):
        # Scenario: Choosing Dark or Light
        # (cws_style.css comes after Bootstrap, so its rules win; theme.js
        # first; these are all the files a page loads, in this order)
        for name, html in pages().items():
            head = html[:html.index("</head>")]
            self.assertEqual(
                re.findall(r'(?:src|href)="(static/[^"]+\.(?:js|css))"', head),
                ["static/theme.js", "static/controls_menu.js",
                 "static/css/bootstrap.min.css", "static/cws_style.css",
                 "static/jq/jquery-4.1.0.min.js",
                 "static/js/bootstrap.bundle.min.js",
                 "static/cws_utils.js"], name)

    def test_cws_serves_the_script_and_the_library(self):
        # The templates refer to static_url("static", ...): CWS must search
        # cms/server/static (theme.js) and cms/server/contest/static.
        class Stop(Exception):
            pass

        config = MagicMock()
        config.web_server.secret_key = "00"
        with patch("cms.server.contest.server.config", config), \
                patch("cms.server.contest.server.WebService.__init__",
                      side_effect=Stop) as web_service_init:
            with self.assertRaises(Stop):
                ContestWebServer(0)
        static_files = web_service_init.call_args.args[2]["static_files"]
        make_url = StaticFileHasher(static_files).make(
            lambda *parts: "/".join(parts))
        for parts in (("theme.js",), ("css", "bootstrap.min.css"),
                      ("js", "bootstrap.bundle.min.js")):
            self.assertRegex(make_url("static", *parts),
                             r"^static/%s\?h=" % re.escape("/".join(parts)))

    def test_ended_contest_link_uses_a_class_not_a_literal_color(self):
        # Scenario: Contrast in every theme (the ended-contest link)
        html = contest_list_page()
        self.assertEqual(
            len(re.findall(r'class="[^"]*\bended\b[^"]*"', html)), 1)
        found = []
        for template in TEMPLATES.rglob("*.html"):
            source = template.read_text(encoding="utf-8")
            styles = re.findall(r'style="([^"]*)"', source) \
                + re.findall(r"<style>(.*?)</style>", source, re.S)
            for style in styles:
                found += [(template.name, c)
                          for c in LITERAL_COLOR.findall(style)]
        self.assertEqual(found, [])


class TestCwsStylesheets(unittest.TestCase):

    def setUp(self):
        self.css = CWS_CSS.read_text(encoding="utf-8")

    def test_the_tokens_are_declared_once_per_theme(self):
        # Scenario: System prefers dark
        # Scenario: Choosing Dark or Light
        # (theme.js puts either one in data-bs-theme: one dark block serves
        # both)
        light = light_set(self.css)
        dark = read_block(self.css, CWS_DARK)
        self.assertEqual(set(light), set(dark))
        self.assertNotEqual(light, dark)
        for name in light:
            declarations = re.findall(
                r"^\s*--%s:" % re.escape(name), self.css, re.M)
            self.assertEqual(len(declarations), 2, name)

    def test_cws_styles_do_not_use_the_system_media_query(self):
        # Scenario: CWS without scripts
        # (without theme.js there is no data-bs-theme; a stylesheet that
        # followed the system on its own would mix light and dark parts)
        for sheet in (("cws_style.css",), ("css", "bootstrap.min.css")):
            self.assertFalse(
                "prefers-color-scheme" in CWS_STATIC.joinpath(*sheet)
                .read_text(encoding="utf-8"), sheet)

    def test_native_controls_follow_the_theme(self):
        # Scenario: Dark native controls
        self.assertRegex(self.css, r"(?m)^:root \{\s*color-scheme: light;")
        self.assertRegex(
            self.css,
            r"(?m)^%s \{\s*color-scheme: dark;" % re.escape(CWS_DARK))
        self.assertEqual(self.css.count("color-scheme:"), 2)

    def test_no_literal_color_is_left_outside_the_tokens(self):
        # Scenario: The three servers cover their pages (CWS)
        # (a color that is not a token would not change with the theme;
        # hsla(var(...)) takes its hue and opacity from tokens)
        css = re.sub(r"/\*.*?\*/", "", self.css, flags=re.S)
        css = re.sub(r"^\s*--[\w-]+:.*$", "", css, flags=re.M)
        css = css.replace("hsla(var(", "")
        self.assertEqual(LITERAL_COLOR.findall(css), [])

    def test_every_token_is_declared_and_read(self):
        # Scenario: The three servers cover their pages (CWS)
        # (a rule reading a missing token has no color; a token no rule reads
        # is a leftover whose contrast check proves nothing)
        read = set(re.findall(r"var\(--(?!bs-)([\w-]+)\)", self.css))
        self.assertEqual(read, set(read_block(self.css, CWS_DARK)))


if __name__ == "__main__":
    unittest.main()
