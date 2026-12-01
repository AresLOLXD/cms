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

"""Tests for the page frame of CWS: navbar, side menu, grid, log in page.

Nothing here renders a page in a browser; the tests read the rendered html,
the templates and the script.

"""

import re
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

from cmstestsuite.unit_tests.server.admin.aws_catalog import CMS_SPANISH
from cmstestsuite.unit_tests.server.contest.controls_menu_cws_test import \
    XSRF, logged_in_page
from cmstestsuite.unit_tests.server.contest.theme_cws_test import \
    TEMPLATES, pages, render_page
from cmstestsuite.unit_tests.server.themecss import CWS_STATIC


def contest_with_tasks(*names: str) -> SimpleNamespace:
    return SimpleNamespace(
        description="Contest", name="c", languages=[],
        allow_registration=True, announcements=[],
        tasks=[SimpleNamespace(name=name) for name in names])


def handler_with(**arguments: str) -> MagicMock:
    """Return a request handler whose request has these arguments."""
    handler = MagicMock()
    handler.get_argument.side_effect = \
        lambda name, default=None: arguments.get(name, default)
    return handler


class TestSideMenu(unittest.TestCase):

    def test_only_the_current_entry_is_marked(self):
        # Scenario: The current page is marked
        contest = contest_with_tasks("first", "second")
        html = logged_in_page(contest=contest, page="task_submissions",
                              task=contest.tasks[1], testing_enabled=True)

        active = re.findall(r'<\w+[^>]*class="[^"]*\bactive\b[^"]*"[^>]*>',
                            html)
        self.assertEqual(len(active), 1, active)
        self.assertRegex(active[0], r'^<a class="nav-link active" '
                         r'aria-current="page" '
                         r'href="/c/tasks/second/submissions">$')
        self.assertEqual(html.count("aria-current"), 1)
        # Requirement: the same entries as before, grouped by task
        menu = re.search(r'(?s)<ul class="nav nav-pills flex-column">'
                         r'(.*?)</ul>', html).group(1)
        self.assertEqual(
            re.findall(r'<a class="nav-link[^"]*"[^>]*href="([^"]*)"|'
                       r'<h6[^>]*>\s*(\S+)\s*</h6>|(<hr)', menu),
            [("/c/", "", ""), ("/c/communication", "", ""),
             ("", "first", ""),
             ("/c/tasks/first/description", "", ""),
             ("/c/tasks/first/submissions", "", ""),
             ("", "second", ""),
             ("/c/tasks/second/description", "", ""),
             ("/c/tasks/second/submissions", "", ""),
             ("", "", "<hr"),
             ("/c/documentation", "", ""), ("/c/testing", "", "")])
        # the unread counter stays hidden until the script counts something
        self.assertIn('<span id="unread_count" class="badge text-bg-warning '
                      'float-end no_unread"></span>', menu)

    def test_every_entry_can_be_the_current_one(self):
        # Scenario: The current page is marked
        contest = contest_with_tasks("first")
        for page, href in (
                ("overview", "/c/"),
                ("communication", "/c/communication"),
                ("task_description", "/c/tasks/first/description"),
                ("documentation", "/c/documentation"),
                ("test_interface", "/c/testing")):
            html = logged_in_page(contest=contest, page=page,
                                  task=contest.tasks[0], testing_enabled=True)
            self.assertEqual(
                re.findall(r'<a class="nav-link active" aria-current="page" '
                           r'href="([^"]*)"', html), [href], page)

    def test_the_side_menu_comes_before_the_content_and_stacks(self):
        # Scenario: A phone
        # (below the lg breakpoint both columns take the whole width, in the
        # order of the HTML)
        html = logged_in_page(
            template="communication.html", contest=contest_with_tasks(),
            participation=SimpleNamespace(
                unrestricted=False, messages=[],
                group=SimpleNamespace(per_user_time=None)),
            questions_enabled=False)

        self.assertIn('<meta name="viewport" content="width=device-width, '
                      'initial-scale=1.0">', html)
        main = html[html.index('id="main"'):]
        self.assertRegex(main, r'^id="main" class="container[^"]*">\s*'
                         r'<div class="row">\s*<div class="col-lg-3">')
        self.assertLess(main.index('class="col-lg-3"'),
                        main.index('class="col-lg-9'))
        # every page of a contest puts its content in the other column
        contest_pages = {
            template.name: template.read_text(encoding="utf-8")
            for template in TEMPLATES.iterdir()
            if template.name.endswith(".html")
            and '{% extends "contest.html" %}'
            in template.read_text(encoding="utf-8")}
        self.assertEqual(len(contest_pages), 6, sorted(contest_pages))
        for name, source in contest_pages.items():
            self.assertRegex(source, r'\{% block core %\}\s*'
                             r'<div class="col-lg-9[ "]', name)
        # the task table is wider than a phone: it scrolls by itself
        self.assertRegex(contest_pages["overview.html"],
                         r'<div class="table-responsive">\s*<table ')


class TestLogIn(unittest.TestCase):

    def test_a_failed_log_in_can_be_dismissed(self):
        # Scenario: A failed log in
        html = render_page("contest.html",
                           handler=handler_with(login_error="true"))

        self.assertRegex(
            html,
            r'<div class="alert alert-danger alert-dismissible[^"]*" '
            r'role="alert">\s*(<h4[^>]*>)?\s*Failed to log in\.\s*(</h4>)?\s*'
            r'<button type="button" class="btn-close" '
            r'data-bs-dismiss="alert" aria-label="Close"></button>\s*</div>')
        in_spanish = render_page(
            "contest.html", handler=handler_with(login_error="true"),
            translation=CMS_SPANISH, gettext=CMS_SPANISH.gettext)
        self.assertIn('aria-label="Cerrar"', in_spanish)
        self.assertNotIn('class="alert', render_page("contest.html"))

    def test_the_log_in_form_keeps_its_fields(self):
        html = render_page("contest.html", xsrf_form_html=XSRF,
                           handler=handler_with(next="/c/tasks"))

        forms = re.findall(r'(?s)<form[^>]*action="/c/login"[^>]*'
                           r'method="POST"[^>]*>(.*?)</form>', html)
        self.assertEqual(len(forms), 1)
        self.assertIn(XSRF, forms[0])
        self.assertIn('<input type="hidden" name="next" value="/c/tasks">',
                      forms[0])
        for name, kind in (("username", "text"), ("password", "password")):
            self.assertRegex(forms[0], r'<label class="form-label" '
                             r'for="%s">' % name)
            self.assertRegex(forms[0], r'<input type="%s" '
                             r'class="form-control" name="%s" id="%s"'
                             % (kind, name, name))
        self.assertIn('<button type="submit" class="btn btn-primary btn-lg">',
                      forms[0])
        self.assertIn('<button type="reset" class="btn btn-secondary btn-lg">',
                      forms[0])
        self.assertNotIn('name="next"', render_page("contest.html"))


class TestFrame(unittest.TestCase):

    def test_pages_without_the_contest_frame_have_the_corner_menu(self):
        # Scenario: A CWS page without the contest navbar
        without_frame = {name: html for name, html in pages().items()
                         if not name.startswith("login")}
        self.assertEqual(sorted(without_frame),
                         ["contest list", "error", "register"])
        for name, html in without_frame.items():
            self.assertRegex(html, r'<body>\s*<details class="controls_menu">',
                             name)
            self.assertIn('href="static/css/bootstrap.min.css"', html, name)
            self.assertNotIn('id="navigation_bar"', html, name)

    def test_the_content_is_placed_below_the_fixed_navbar(self):
        # Scenario: A contest page of CWS
        # (the navbar is as tall as its text needs: the script moves #main by
        # that height, which takes effect only on a positioned element)
        for name, html in (("login", render_page("contest.html")),
                           ("contest", logged_in_page())):
            self.assertIn('<div id="navigation_bar" class="navbar fixed-top '
                          'bg-body-tertiary border-bottom">', html, name)
            self.assertRegex(
                html, r'<div id="main" class="container position-relative', name)
            script = html[:html.index("</head>")]
            self.assertIn("$('#main').css('top', "
                          "$('#navigation_bar').outerHeight());", script, name)
            self.assertIn("$(window).on('resize'", script, name)

    def test_the_countdown_is_hidden_with_a_bootstrap_class(self):
        # Requirement: the page keeps working with Bootstrap 5 (there is no
        # "hidden" class)
        script = CWS_STATIC.joinpath("cws_utils.js") \
            .read_text(encoding="utf-8")

        self.assertIn('$("#countdown_box").addClass("d-none");', script)
        self.assertNotIn('addClass("hidden")', script)
        self.assertIn('id="countdown_box"', logged_in_page())


if __name__ == "__main__":
    unittest.main()
