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

"""Tests for the testing page of CWS: the markup and its script.

Nothing here renders a page in a browser; the tests read the rendered html
and run the script of the page under node against a stub of jQuery.

"""

import inspect
import re
import shutil
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

from cms.db import UserTestResult
from cms.locale import DEFAULT_TRANSLATION
from cms.server.contest.handlers.taskusertest import UserTestStatusHandler
from cmstestsuite.unit_tests.server.admin.aws_catalog import CMS_SPANISH
from cmstestsuite.unit_tests.server.contest.controls_menu_cws_test import \
    XSRF, logged_in_page
from cmstestsuite.unit_tests.server.contest.submissions_cws_test import \
    CPP, RESET, RESET_CALLS, assert_dialog, run_page_script


def make_task(task_id: int, name: str, submission_format: list[str],
              testable: bool = True) -> SimpleNamespace:
    return SimpleNamespace(
        id=task_id, name=name, title=name,
        submission_format=submission_format,
        active_dataset=SimpleNamespace(task_type_object=SimpleNamespace(
            testable=testable, get_user_managers=lambda: [])),
        get_allowed_languages=lambda: [CPP])


def make_user_test(task: SimpleNamespace, age: int, status: int,
                   output: str | None) -> SimpleNamespace:
    result = SimpleNamespace(
        get_status=lambda: status, execution_time=None,
        execution_memory=None, output=output)
    return SimpleNamespace(
        task=task, timestamp=datetime(2026, 1, 1) - timedelta(minutes=age),
        language=CPP,
        files={name: None for name in task.submission_format}, managers={},
        get_result=lambda dataset: result)


def render_testing_page(tasks: list[SimpleNamespace] | None = None,
                 default: int = 0,
                 statuses: tuple[tuple[int, str | None], ...] = (),
                 **params) -> str:
    """Render the testing page.

    statuses: the (status, output) of the tests of every task, newest first.

    """
    params.setdefault("translation", DEFAULT_TRANSLATION)
    if tasks is None:
        tasks = [make_task(1, "sum", ["sum.%l"]),
                 make_task(2, "codec", ["encoder.%l", "decoder.%l"])]
    return logged_in_page(
        template="test_interface.html",
        contest=SimpleNamespace(description="Contest", name="c",
                                languages=[], tasks=tasks,
                                allow_registration=False),
        default_task=tasks[default],
        user_tests={task.id: [make_user_test(task, age, status, output)
                              for age, (status, output)
                              in enumerate(statuses)]
                    for task in tasks},
        user_tests_left={task.id: 3 for task in tasks},
        contest_url=lambda *parts: "/c/" + "/".join(map(str, parts)),
        testing_enabled=True, page="test_interface", **params)


def tabs(html: str) -> list[tuple[str, str, str]]:
    """Return (extra classes, target, aria-selected) of every tab."""
    return re.findall(
        r'<li class="nav-item" role="presentation">\s*'
        r'<button type="button" class="nav-link text-break([^"]*)" '
        r'data-bs-toggle="tab" data-bs-target="#([^"]+)" role="tab" '
        r'aria-controls="[^"]+" aria-selected="(true|false)">', html)


def panes(html: str) -> list[tuple[str, str]]:
    """Return (extra classes, id) of every tab pane."""
    return re.findall(r'<div class="tab-pane([^"]*)" id="([^"]+)" '
                      r'role="tabpanel">', html)


def cell(html: str, name: str) -> list[str]:
    return re.findall(r'(?s)<td class="%s p-1">(.*?)</td>' % name, html)


class TestTabs(unittest.TestCase):

    def assert_current(self, html: str, names: list[str], current: str):
        self.assertEqual(tabs(html), [
            (" active", "test_" + name, "true") if name == current
            else ("", "test_" + name, "false") for name in names])
        self.assertEqual(panes(html), [
            (" active show" if name == current else "", "test_" + name)
            for name in names])

    def test_one_tab_and_one_pane_are_current(self):
        # Scenario: Changing tab
        for default, current in enumerate(["sum", "codec"]):
            html = render_testing_page(default=default)
            self.assertRegex(html, r'<ul class="nav nav-tabs[^"]*" '
                             r'role="tablist">')
            self.assert_current(html, ["sum", "codec"], current)

    def test_a_default_task_that_cannot_be_tested_leaves_one_current(self):
        # Requirement: The testing page shows one task at a time (the first
        # task of the contest is the default, and may not be testable)
        tasks = [make_task(1, "outputs", ["output_0.txt"], testable=False),
                 make_task(2, "sum", ["sum.%l"]),
                 make_task(3, "codec", ["codec.%l"])]

        self.assert_current(render_testing_page(tasks), ["sum", "codec"], "sum")

    def test_every_codename_is_a_valid_tab_target(self):
        # Scenario: Changing tab
        # (a codename is [A-Za-z0-9_-]+, and the "test_" prefix makes all of
        # them usable as an id selector without escaping)
        tasks = [make_task(1, "1", ["a.%l"]), make_task(2, "-a_B-2", ["b.%l"])]

        self.assert_current(render_testing_page(tasks, default=1), ["1", "-a_B-2"],
                            "-a_B-2")


class TestForms(unittest.TestCase):

    def test_the_test_forms_keep_their_fields(self):
        # Requirement: the forms keep their actions, fields and xsrf inputs
        html = render_testing_page([make_task(1, "zip", ["a.txt", "b.txt"])])
        forms = re.findall(
            r'(?s)<form [^>]*enctype="multipart/form-data" '
            r'action="/c/tasks/zip/test" method="POST">(.*?)</form>', html)

        self.assertEqual(len(forms), 2)
        for field_id, name in (("input1_0", "a.txt"), ("input1_1", "b.txt"),
                               ("input_file_1", "input")):
            self.assertRegex(
                forms[0], r'<label class="form-label[^"]*" for="%s">'
                % field_id)
            self.assertRegex(
                forms[0], r'<input type="file" class="form-control"\s+'
                r'id="%s" name="%s"' % (field_id, name))
        # the test input does not filter the languages
        self.assertIn(".not('[name=input]')", forms[0])
        self.assertRegex(forms[0],
                         r'<select class="form-select" name="language"\s+'
                         r'aria-label="Programming language">')
        self.assertRegex(forms[1], r'<input type="file" '
                         r'class="form-control" id="input_zip_1" '
                         r'name="submission"')
        for form in forms:
            self.assertIn(XSRF, form)
            self.assertIn('<button type="submit" class="btn btn-success">',
                          form)
            self.assertIn('<button type="reset" class="btn btn-secondary">',
                          form)


    def test_the_language_list_is_named_in_the_language_of_the_page(self):
        # Scenario: Choosing a language
        html = render_testing_page(translation=CMS_SPANISH,
                                   gettext=CMS_SPANISH.gettext)

        self.assertEqual(
            html.count('aria-label="Lenguaje de programación"'), 2)

    def test_each_label_points_to_the_field_of_its_own_task(self):
        # Requirement: The testing page shows one task at a time (a label of
        # a tab must not reach a field of another tab)
        html = render_testing_page(
            [make_task(1, "zip", ["a.txt", "b.txt"]),
             make_task(2, "other", ["c.txt", "d.txt"]),
             make_task(3, "sum", ["sum.%l"])])

        ids = re.findall(r'\sid="([^"]*)"', html)
        self.assertEqual(sorted(ids), sorted(set(ids)))
        forms = re.findall(r'(?s)<form [^>]*/test" method="POST">(.*?)</form>',
                           html)
        self.assertEqual(len(forms), 5)
        for form in forms:
            self.assertEqual(
                re.findall(r'<label [^>]*for="([^"]*)"', form),
                re.findall(r'<input type="file"[^>]*?\sid="([^"]*)"', form))


class TestList(unittest.TestCase):

    def test_the_list_scrolls_in_a_wrapper_with_or_without_tests(self):
        # Requirement: Pages fit narrow screens
        for statuses in ((), ((UserTestResult.COMPILING, None),)):
            html = render_testing_page(statuses=statuses)
            self.assertEqual(len(re.findall(
                r'<div class="table-responsive">\s*<table class="'
                r'user_test_list table table-bordered table-striped" '
                r'data-task="(?:sum|codec)">', html)), 2)
            self.assertEqual(
                len(re.findall(r'<td colspan="7" class="no_user_tests '
                               r'fst-italic text-center">', html)),
                0 if statuses else 2)

    def test_the_files_menu_lists_each_file(self):
        # Requirement: Several files can be downloaded one by one (a user
        # test; the menu is the one of the submission list)
        html = render_testing_page(
            [make_task(1, "codec", ["encoder.%l", "decoder.%l"])],
            statuses=((UserTestResult.COMPILING, None),))
        files = cell(html, "files")[0]

        self.assertRegex(
            files, r'<button type="button" class="btn btn-secondary '
            r'dropdown-toggle w-100 text-nowrap"\s+data-bs-toggle="dropdown"'
            r'\s+data-bs-popper-config=\'\{"strategy":"fixed"\}\'\s+'
            r'aria-expanded="false">\s*Download\s*</button>\s*'
            r'<ul class="dropdown-menu">')
        self.assertEqual(
            re.findall(r'<li>\s*<a class="dropdown-item text-wrap '
                       r'text-break" href="([^"]*)">\s*(\S+)\s*</a>\s*</li>',
                       files),
            [("/c/tasks/codec/tests/1/files/%s" % name, name)
             for name in ("encoder.cpp", "decoder.cpp")])
        self.assertEqual(files.count("<a "), 2)

    def test_the_input_and_output_buttons(self):
        # Requirement: the standard Bootstrap 5 buttons; a button that
        # cannot be used yet is disabled
        html = render_testing_page(
            [make_task(1, "sum", ["sum.%l"])],
            statuses=((UserTestResult.EVALUATED, "digest"),
                      (UserTestResult.EVALUATED, None),
                      (UserTestResult.EVALUATING, None)))

        for inputs in cell(html, "input"):
            self.assertRegex(inputs, r'^\s*<a class="btn btn-secondary w-100 '
                             r'text-nowrap" href="[^"]*/input">')
        usable, empty, waiting = cell(html, "output")
        self.assertRegex(usable, r'^\s*<a class="btn btn-primary w-100 '
                         r'text-nowrap" href="/c/tasks/sum/tests/3/output">')
        for output, text in ((empty, "N/A"), (waiting, "Wait...")):
            self.assertRegex(
                output, r'^\s*<a class="btn btn-primary w-100 text-nowrap '
                r'disabled" aria-disabled="true">\s*%s\s*</a>\s*$'
                % re.escape(text))
        self.assertRegex(
            cell(html, "files")[0], r'^\s*<a class="btn btn-secondary w-100 '
            r'text-nowrap" href="/c/tasks/sum/tests/3/files/sum.cpp">')


class TestDetails(unittest.TestCase):

    @unittest.skipIf(shutil.which("node") is None, "node is not installed")
    def test_reset_enables_every_language_again(self):
        # Requirement: the forms keep their actions, fields and inputs (after
        # Reset the list of languages is as on a fresh page)
        self.assertEqual(
            run_page_script(render_testing_page(), [RESET])[0],
            RESET_CALLS)

    def test_the_details_of_a_test_are_buttons(self):
        # Scenario: Details with the keyboard
        html = render_testing_page(
            [make_task(1, "sum", ["sum.%l"])],
            statuses=((UserTestResult.COMPILATION_FAILED, None),
                      (UserTestResult.EVALUATED, None)))
        rows = re.search(r'(?s)<table class="user_test_list.*?<tbody>(.*?)'
                         r'</tbody>', html).group(1)

        self.assertEqual(len(re.findall(
            r'<button type="button" class="details btn btn-link p-0">\s*'
            r'details\s*</button>', rows)), 2)
        self.assertNotIn('<a class="details', rows)

    def test_a_polled_test_gets_the_same_button(self):
        # Scenario: Details with the keyboard
        for status, text in (
                (UserTestResult.COMPILATION_FAILED, "Compilation failed"),
                (UserTestResult.EVALUATED, "Executed")):
            handler = MagicMock()
            handler.r_params = {"testing_enabled": True}
            handler._ = lambda message: message
            result = handler.get_user_test.return_value.get_result
            result.return_value.get_status.return_value = status
            result.return_value.execution_time = None
            result.return_value.execution_memory = None

            inspect.unwrap(UserTestStatusHandler.get)(handler, "sum", "1")

            self.assertEqual(
                handler.write.call_args.args[0]["status_text"],
                '%s <button type="button" class="details btn btn-link p-0">'
                'details</button>' % text)

    @unittest.skipIf(shutil.which("node") is None, "node is not installed")
    def test_the_focus_returns_to_the_details_of_the_test(self):
        # Scenario: Details with the keyboard
        click = "document.on(click,.user_test_list tbody tr td.status " \
            ".details)"
        closed = run_page_script(render_testing_page(), [
            [click, "link", {}],
            ["#user_test_detail.one(hidden.bs.modal)", "modal", {}]])[1]

        self.assertEqual(closed, ["link.trigger(focus)"])

    def test_the_test_details_dialog(self):
        # Scenario: Opening user test details
        assert_dialog(self, render_testing_page(), "user_test_detail",
                      "Test details")

    @unittest.skipIf(shutil.which("node") is None, "node is not installed")
    def test_the_test_details_open_and_say_when_they_cannot_load(self):
        # Scenario: Opening user test details
        # Scenario: Details that cannot be loaded
        click = "document.on(click,.user_test_list tbody tr td.status " \
            ".details)"
        # every opening loads into a new element, so a late answer cannot
        # replace the details shown now
        body = "<div></div>.appendTo(#user_test_detail.find(.modal-body)" \
            ".empty())"
        # the task and the number come from the table and the row of the link
        load = body + ".load(tasks/ID/tests/ID/details)"
        opened, loaded, failed = run_page_script(render_testing_page(), [
            [click, "link", {}],
            [load, "body", "", "success"],
            [load, "body", "", "error"]])

        loading = [call for call in opened if call.startswith(body + ".html(")]
        self.assertEqual(len(loading), 1)
        self.assertRegex(loading[0], r'<div class="loading [^"]*">.*'
                         r'loading\.gif.*loading\.\.\.</div>')
        self.assertIn(load, opened)
        self.assertEqual(opened[-1], "show element of #user_test_detail")
        self.assertEqual(loaded, [])
        self.assertEqual(failed, ["body.html(Error loading details, please "
                                  "refresh the page.)"])

    @unittest.skipIf(shutil.which("node") is None, "node is not installed")
    def test_a_polled_row_enables_the_output_button(self):
        # Requirement: a row updated by polling behaves like one rendered by
        # the server
        calls = run_page_script(render_testing_page(), [
            ["update_user_test_row", None, "sum", 1,
             {"status": UserTestResult.EVALUATED, "status_text": "Executed",
              "output": True, "execution_time": None, "memory": None}]])[0]

        button = '.user_test_list[data-task="sum"] tbody ' \
            'tr[data-user-test="1"].children(td.output).children(a.btn)'
        for change in ("text(Download)", "removeClass(disabled)",
                       "removeAttr(aria-disabled)",
                       "attr(href,tasks/sum/tests/1/output)"):
            self.assertIn("%s.%s" % (button, change), calls)


if __name__ == "__main__":
    unittest.main()
