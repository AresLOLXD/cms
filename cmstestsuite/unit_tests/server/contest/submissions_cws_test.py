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

"""Tests for the submissions page of CWS: the markup and the stylesheet.

Nothing here renders a page in a browser; the tests read the rendered html
and the CSS text.

"""

import re
import unittest
from datetime import datetime
from types import SimpleNamespace

from cms import TOKEN_MODE_DISABLED, TOKEN_MODE_INFINITE
from cms.db import SubmissionResult
from cms.locale import DEFAULT_TRANSLATION
from cmstestsuite.unit_tests.server.contest.controls_menu_cws_test import \
    XSRF, logged_in_page
from cmstestsuite.unit_tests.server.themecss import CWS_CSS, CWS_STATIC


CPP = "C++17 / g++"


def make_score_type() -> SimpleNamespace:
    return SimpleNamespace(
        max_score=100, max_public_score=50,
        format_score=lambda score, max_score, *args, **kwargs:
            "%s / %s" % (score, max_score))


class Dataset:
    task_type_object = SimpleNamespace(ALLOW_PARTIAL_SUBMISSION=False)

    def __init__(self, score_type: SimpleNamespace | None):
        self.score_type = score_type

    @property
    def score_type_object(self) -> SimpleNamespace:
        if self.score_type is None:
            raise ValueError("broken score type parameters")
        return self.score_type


def make_task(submission_format: list[str],
              score_type: SimpleNamespace | None) -> SimpleNamespace:
    return SimpleNamespace(
        name="sum", title="Sum", submission_format=submission_format,
        active_dataset=Dataset(score_type), token_mode=TOKEN_MODE_INFINITE,
        get_allowed_languages=lambda: [CPP])


def make_submission(task: SimpleNamespace, opaque_id: str, status: int,
                    filenames: list[str]) -> SimpleNamespace:
    result = SimpleNamespace(
        get_status=lambda: status, public_score=20, score=20,
        public_score_details=None, score_details=None)
    return SimpleNamespace(
        task=task, opaque_id=opaque_id, official=True, token=None,
        timestamp=datetime(2026, 1, 1), language=CPP,
        files={filename: None for filename in filenames},
        get_result=lambda dataset: result)


def submissions_page(submission_format: list[str] = ["sum.%l"],
                     statuses: tuple[tuple[str, int], ...] = (),
                     files: list[str] | None = None,
                     score_type: SimpleNamespace | None = make_score_type(),
                     tokens: str = TOKEN_MODE_INFINITE,
                     partial: bool = False) -> str:
    task = make_task(submission_format, score_type)
    submissions = [
        make_submission(task, opaque_id, status,
                        submission_format if files is None else files)
        for opaque_id, status in statuses]
    return logged_in_page(
        template="task_submissions.html",
        contest=SimpleNamespace(description="Contest", name="c",
                                languages=[], tasks=[task],
                                allow_registration=False),
        translation=DEFAULT_TRANSLATION, task=task, submissions=submissions,
        contest_url=lambda *parts: "/c/" + "/".join(map(str, parts)),
        public_score=20, tokened_score=0, is_score_partial=partial,
        tokens_contest=tokens, tokens_tasks=tokens, tokens_task=tokens,
        tokens_info=(-1, None, None), submissions_left=None,
        submissions_download_allowed=True)


def table_rows(html: str) -> str:
    return re.search(r'(?s)<table class="submission_list.*?<tbody>(.*?)'
                     r'</tbody>', html).group(1)


def files_cell(html: str) -> str:
    return re.search(r'(?s)<td class="files[^"]*">(.*?)</td>', html).group(1)


def css_rules(css: str) -> list[tuple[list[str], dict[str, str]]]:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return [([" ".join(s.split()) for s in selectors.split(",")],
             dict(re.findall(r"([\w-]+):\s*([^;]+);", body)))
            for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]


class TestDownloads(unittest.TestCase):

    def test_a_submission_with_several_files_lists_each_one(self):
        # Scenario: A submission with several files
        cell = files_cell(submissions_page(
            ["encoder.%l", "decoder.%l"],
            (("7", SubmissionResult.SCORED),)))

        # a real button; the fixed strategy lets the menu leave the wrapper
        # that scrolls the table sideways
        self.assertRegex(
            cell, r'<button type="button" class="btn btn-secondary '
            r'dropdown-toggle[^"]*"\s+data-bs-toggle="dropdown"\s+'
            r'data-bs-popper-config=\'\{"strategy":"fixed"\}\'\s+'
            r'aria-expanded="false">\s*Download\s*</button>\s*'
            r'<ul class="dropdown-menu">')
        self.assertEqual(
            re.findall(r'<li>\s*<a class="dropdown-item[^"]*" '
                       r'href="([^"]*)">\s*(\S+)\s*</a>\s*</li>', cell),
            [("/c/tasks/sum/submissions/7/files/%s" % name, name)
             for name in ("encoder.cpp", "decoder.cpp")])
        self.assertEqual(cell.count("<a "), 2)
        self.assertNotIn("caret", cell)

    def test_a_submission_with_one_file_has_a_plain_download_link(self):
        # Requirement: Several files can be downloaded one by one (a single
        # file needs no menu)
        cell = files_cell(submissions_page(
            statuses=(("7", SubmissionResult.SCORED),)))

        self.assertRegex(
            cell, r'^\s*<a class="btn btn-secondary w-100 text-nowrap" '
            r'href="/c/tasks/sum/submissions/7/files/sum.cpp">\s*'
            r'Download\s*</a>\s*$')


class TestScores(unittest.TestCase):

    def test_score_cells_drop_the_table_layers(self):
        # Scenario: Scores in a striped, hovered table
        # Bootstrap paints a striped or hovered cell with an inset shadow of
        # these two variables, over the cell's own background.
        self.assertIn(
            "box-shadow:inset 0 0 0 9999px var(--bs-table-bg-state,"
            "var(--bs-table-bg-type,var(--bs-table-accent-bg)))",
            CWS_STATIC.joinpath("css", "bootstrap.min.css")
            .read_text(encoding="utf-8"))
        rules = css_rules(CWS_CSS.read_text(encoding="utf-8"))
        layers = [selectors for selectors, declarations in rules
                  if declarations.get("--bs-table-bg-state") == "transparent"
                  and declarations.get("--bs-table-bg-type") == "transparent"]
        # "tbody tr td" outweighs Bootstrap's striped row rule,
        # .table-striped>tbody>tr:nth-of-type(odd)>*
        self.assertEqual(layers, [[
            ".submission_list tbody tr td.%s" % name
            for name in ("score_0", "score_0_100", "score_100")]])
        # the score colors stay, for both columns, still and hovered
        colors = {selector: declarations.get("background-color")
                  for selectors, declarations in rules
                  for selector in selectors}
        for column, alpha in (("public_score", "public"),
                              ("total_score", "total")):
            for score, hue in (("score_0", "0"), ("score_0_100", "0-100"),
                               ("score_100", "100")):
                cell = "td.%s.%s" % (column, score)
                self.assertEqual(
                    colors[".submission_list " + cell],
                    "hsla(var(--score-%s), var(--alpha-%s))" % (hue, alpha))
                self.assertEqual(
                    colors[".submission_list tr:hover " + cell],
                    "hsla(var(--score-%s), var(--alpha-%s-hover))"
                    % (hue, alpha))

    def test_a_polled_row_uses_the_markup_of_the_server(self):
        # Requirement: score updates keep working with the new markup
        # (the script that follows a submission writes the same status
        # elements as the template)
        pending = submissions_page(
            statuses=(("1", SubmissionResult.COMPILING),), partial=True)
        done = submissions_page(
            statuses=(("2", SubmissionResult.SCORED),))
        script = pending[:pending.index("</head>")].replace('\\"', '"')

        status_element = r'<(a|img) class="(details[^"]*)"'
        in_rows = set(re.findall(status_element, table_rows(pending))
                      + re.findall(status_element, table_rows(done)))
        self.assertEqual(in_rows, {("a", "details float-end"),
                                   ("img", "details float-end")})
        self.assertEqual(set(re.findall(status_element, script)), in_rows)
        spinner = '<img class="ms-1" src="static/loading.gif"'
        self.assertEqual(pending[pending.index("</head>"):].count(spinner), 2)
        self.assertIn(spinner, script)
        self.assertRegex(table_rows(done),
                         r'<td class="public_score score_0_100">')
        self.assertRegex(table_rows(pending),
                         r'<td class="public_score undefined">')


class TestPage(unittest.TestCase):

    def test_the_score_summary_boxes_are_cards(self):
        # Requirement: the score summary boxes keep their score classes
        html = submissions_page()

        self.assertRegex(
            html, r'<div class="task_score_container row[^"]*">\s*'
            r'<div class="col-sm-6">\s*<div id="task_score_public"\s+'
            r'class="card [^"]*task_score score_0_100">')
        self.assertRegex(
            html, r'<div class="col-sm-6">\s*<div id="task_score_tokened"\s+'
            r'class="card [^"]*task_score score_0">')

    def test_the_submit_forms_keep_their_fields(self):
        # Requirement: the forms keep their actions, fields and xsrf inputs
        def forms(html: str) -> list[str]:
            return re.findall(
                r'(?s)<form [^>]*enctype="multipart/form-data" '
                r'action="/c/tasks/sum/submit" method="POST">(.*?)</form>',
                html)

        with_language = forms(submissions_page(["sum.%l"]))
        self.assertEqual(len(with_language), 1)
        self.assertRegex(with_language[0],
                         r'<label class="form-label[^"]*" for="input0">')
        self.assertRegex(with_language[0],
                         r'<input type="file" class="form-control"\s+'
                         r'id="input0" name="sum.%l"\s+onchange="CMS')
        self.assertRegex(with_language[0],
                         r'<select class="form-select" name="language">\s*'
                         r'<option value="C\+\+17 / g\+\+">')

        two_files = forms(submissions_page(["a.txt", "b.txt"]))
        self.assertEqual(len(two_files), 2)
        for index, name in enumerate(["a.txt", "b.txt"]):
            self.assertRegex(two_files[0],
                             r'<input type="file" class="form-control"\s+'
                             r'id="input%d" name="%s"' % (index, name))
        self.assertRegex(two_files[1], r'<label class="form-label[^"]*" '
                         r'for="input_zip">')
        self.assertRegex(two_files[1], r'<input type="file" '
                         r'class="form-control" id="input_zip" '
                         r'name="submission"')

        for form in with_language + two_files:
            self.assertIn(XSRF, form)
            self.assertIn('<button type="submit" class="btn btn-success">', form)
            self.assertIn('<button type="reset" class="btn btn-secondary">',
                          form)

    def test_the_page_renders_without_submissions_or_tokens(self):
        # Requirement: the page keeps working with no score type, no
        # submissions or tokens disabled
        for score_type in (make_score_type(), None):
            for tokens in (TOKEN_MODE_INFINITE, TOKEN_MODE_DISABLED):
                html = submissions_page(score_type=score_type, tokens=tokens)
                table = re.search(r'(?s)<table class="submission_list table '
                                  r'table-bordered table-striped">(.*?)'
                                  r'</table>', html).group(1)
                self.assertEqual(
                    re.findall(r'<td colspan="(\d+)" class="no_submissions '
                               r'[^"]*">', table),
                    [str(table.count("<th "))])
                self.assertEqual(score_type is not None,
                                 'id="task_score_public"' in html)
                self.assertEqual(tokens != TOKEN_MODE_DISABLED,
                                 '<th class="token">' in table)
        self.assertRegex(html, r'<div class="table-responsive">\s*'
                         r'<table class="submission_list ')

    def test_the_token_cells_use_bootstrap_buttons(self):
        # Requirement: the standard Bootstrap 5 buttons
        html = submissions_page(statuses=(("7", SubmissionResult.SCORED),))

        self.assertRegex(
            html, r'(?s)<td class="token p-1">\s*<form action="/c/tasks/sum/'
            r'submissions/7/token" method="POST">.*?<button type="submit" '
            r'class="btn btn-warning w-100 text-nowrap">')


if __name__ == "__main__":
    unittest.main()
