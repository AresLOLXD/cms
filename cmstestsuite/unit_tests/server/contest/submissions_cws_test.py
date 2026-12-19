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
and the CSS text, and run the scripts of the page under node against a stub
of jQuery that records what they do.

"""

import json
import re
import shutil
import subprocess
import unittest
from datetime import datetime
from types import SimpleNamespace

from cms import TOKEN_MODE_DISABLED, TOKEN_MODE_INFINITE
from cms.db import SubmissionResult
from cms.locale import DEFAULT_TRANSLATION
from cmstestsuite.unit_tests.server.admin.aws_catalog import CMS_SPANISH
from cmstestsuite.unit_tests.server.contest.controls_menu_cws_test import \
    XSRF, logged_in_page
from cmstestsuite.unit_tests.server.contest.theme_cws_test import TEMPLATES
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
                     partial: bool = False, **params) -> str:
    task = make_task(submission_format, score_type)
    params.setdefault("translation", DEFAULT_TRANSLATION)
    submissions = [
        make_submission(task, opaque_id, status,
                        submission_format if files is None else files)
        for opaque_id, status in statuses]
    return logged_in_page(
        template="task_submissions.html",
        contest=SimpleNamespace(description="Contest", name="c",
                                languages=[], tasks=[task],
                                allow_registration=False),
        task=task, submissions=submissions,
        contest_url=lambda *parts: "/c/" + "/".join(map(str, parts)),
        public_score=20, tokened_score=0, is_score_partial=partial,
        tokens_contest=tokens, tokens_tasks=tokens, tokens_task=tokens,
        tokens_info=(-1, None, None), submissions_left=None,
        submissions_download_allowed=True, **params)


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


# Runs the inline script of a page (stdin: {"script", "steps"}) with a stub of
# jQuery in which every call returns a new stub named after the whole chain,
# such as "#user_test_detail.find(.modal-body).load(c/tasks/...)". It records
# those names and keeps the functions passed to them. A step runs one of these
# functions ([name, name of "this", arguments...]) or a function the script
# declares as a global ([name, null, arguments...]); the output is, for each
# step, the calls it made. "values" (optional) maps the name of a call to what
# it returns instead of a stub.
HARNESS = r"""
const vm = require("vm");
const page = JSON.parse(require("fs").readFileSync(0, "utf8"));
let calls = [];
const handlers = {};
const stub = (name) => new Proxy({ name }, { get(_, method) {
    if (typeof method === "symbol") return undefined;
    if (method === "name") return name;
    if (method === "0") return "element of " + name;
    return (...args) => {
        const plain = args.filter((a) => typeof a !== "function")
            .map((a) => typeof a === "object" && a.name ? a.name : a);
        const full = `${name}.${method}(${plain.join(",")})`;
        calls.push(full);
        for (const a of args) if (typeof a === "function") handlers[full] = a;
        if (page.values && full in page.values) return page.values[full];
        return stub(full);
    };
} });
const utils = { contest_url: (...parts) => parts.map(
    (p) => typeof p === "object" ? "ID" : p).join("/") };
const context = {
    $: (what) => stub(typeof what === "string" ? what : what.name || "window"),
    document: { name: "document" }, window: {}, utils,
    CMS: { CWSUtils: function () { return utils; } },
    bootstrap: { Modal: { getOrCreateInstance: (element) => ({
        show() { calls.push("show " + element); } }) } },
    setTimeout: () => {}, setInterval: () => {},
};
context.$.post = (...args) => stub("$").post(...args);
vm.createContext(context);
vm.runInContext(page.script, context);
console.log(JSON.stringify(page.steps.map(([name, self, ...args]) => {
    calls = [];
    for (const a of args) {
        // an event handler may stop the default action of its event
        if (a && typeof a === "object") {
            a.preventDefault = () => calls.push("preventDefault");
        }
    }
    if (self === null) {
        context[name](...args);
    } else {
        if (!handlers[name]) throw new Error("no handler: " + name);
        handlers[name].apply({ name: self }, args);
    }
    return calls;
})));
"""


def run_page_script(html: str, steps: list[list],
                    values: dict[str, str] | None = None) -> list[list[str]]:
    """Run steps on the first inline script of a page; see HARNESS."""
    script = re.search(r"(?s)<script>\s*(.*?)</script>", html).group(1)
    result = subprocess.run(
        ["node", "-e", HARNESS], capture_output=True, text=True, check=True,
        input=json.dumps({"script": script, "steps": steps,
                          "values": values}))
    return json.loads(result.stdout)


# The reset of a form, and what it then does: the reset event comes before the
# form is reset, so the list picks its first language as on a fresh page.
RESET = ["document.on(reset,form)", "form", {}]
RESET_CALLS = ["form.find(select[name=language] option)",
               "form.find(select[name=language] option).removeAttr(disabled)"]


def assert_dialog(test: unittest.TestCase, html: str, dialog_id: str,
                  title: str) -> None:
    """Check that a page has one Bootstrap 5 dialog that can be closed.

    The tabindex lets the dialog take the focus: without it the Escape key
    does not reach it.

    """
    test.assertEqual(html.count('id="%s"' % dialog_id), 1)
    test.assertRegex(
        html, r'<div class="modal fade" id="{0}" tabindex="-1" '
        r'aria-labelledby="{0}_title" aria-hidden="true">\s*'
        r'<div class="modal-dialog modal-lg modal-dialog-scrollable">\s*'
        r'<div class="modal-content">\s*<div class="modal-header">\s*'
        r'<h3 class="modal-title fs-5" id="{0}_title">{1}</h3>\s*'
        r'<button type="button" class="btn-close" data-bs-dismiss="modal" '
        r'aria-label="Close"></button>\s*</div>\s*'
        r'<div class="modal-body">\s*</div>\s*<div class="modal-footer">\s*'
        r'<button type="button" class="btn btn-secondary" '
        r'data-bs-dismiss="modal">Close</button>\s*'
        r'(?:</div>\s*){{3}}'.format(dialog_id, title))
    test.assertNotRegex(html, r'data-bs-(keyboard|backdrop)')


# The click on "details" of the submissions page, and what it then loads.
DETAILS_CLICK = ("document.on(click,.submission_list tbody tr td.status "
                 ".details)")
# every opening loads into a new element, the only content of the dialog
DETAILS_BODY = "<div></div>.appendTo(#submission_detail.find(.modal-body)" \
    ".empty())"
DETAILS_LOAD = DETAILS_BODY + ".load(tasks/sum/submissions/ID/details)"
SUBTASK_HEADS = ".score_details .subtask .subtask-head"
# The headings become buttons for the keyboard and assistive technology.
SUBTASK_CLICK = ("body.find(%s).attr(role,button).attr(tabindex,0)"
                 ".attr(aria-expanded,false).on(click)" % SUBTASK_HEADS)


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

    def test_the_status_text_does_not_touch_its_details_link(self):
        # No Scenario: in both lists the two must read as two things. A
        # margin, because a polled row has no space between them.
        rules = {selector: declarations for selectors, declarations
                 in css_rules(CWS_CSS.read_text(encoding="utf-8"))
                 for selector in selectors}

        self.assertEqual(rules["td.status .details"],
                         {"margin-left": "0.5rem"})
        # a button, not the link it was, with the color that was the link's
        self.assertEqual(rules["td.status button.details"], {
            "--bs-btn-%scolor" % state: "var(--details-link)"
            for state in ("", "hover-", "active-")})

    def test_a_polled_row_uses_the_markup_of_the_server(self):
        # Scenario: A submission that is still being judged
        # Requirement: score updates keep working with the new markup
        # (the script that follows a submission writes the same status
        # elements as the template)
        pending = submissions_page(
            statuses=(("1", SubmissionResult.COMPILING),), partial=True)
        done = submissions_page(
            statuses=(("2", SubmissionResult.SCORED),))
        script = pending[:pending.index("</head>")].replace('\\"', '"')

        status_element = (r'(<button type="button" class="details[^"]*"'
                          r'[^>]*>)\s*(<img alt="" src="[^"]*"\s*/?>|details)')

        def elements(html: str) -> set[tuple[str, str]]:
            return {(tag, content.split(" src=")[0])
                    for tag, content in re.findall(status_element, html)}

        button = ('<button type="button" class="details float-end btn '
                  'btn-link p-0"')
        in_rows = elements(table_rows(pending)) | elements(table_rows(done))
        self.assertEqual(in_rows, {
            (button + ">", "details"),
            (button + ' aria-label="details">', '<img alt=""')})
        self.assertEqual(elements(script), in_rows)
        self.assertNotRegex(table_rows(pending) + script, r'<a class="details')
        spinner = '<img class="ms-1" src="static/loading.gif"'
        self.assertEqual(pending[pending.index("</head>"):].count(spinner), 2)
        self.assertIn(spinner, script)
        self.assertRegex(table_rows(done),
                         r'<td class="public_score score_0_100">')
        self.assertRegex(table_rows(pending),
                         r'<td class="public_score undefined">')


@unittest.skipIf(shutil.which("node") is None, "node is not installed")
class TestDetailsScript(unittest.TestCase):

    def open_details(self, status: str, *steps: list) -> list[list[str]]:
        return run_page_script(submissions_page(), [
            [DETAILS_CLICK, "link", {}],
            [DETAILS_LOAD, "body", "", status],
            *steps])

    def test_the_dialog_opens_over_the_list_while_it_loads(self):
        # Scenario: Opening and closing submission details
        opened = self.open_details("success")[0]

        loading = [call for call in opened
                   if call.startswith(DETAILS_BODY + ".html(")]
        self.assertEqual(len(loading), 1)
        self.assertRegex(loading[0], r'<div class="loading [^"]*">.*'
                         r'loading\.gif.*loading\.\.\.</div>')
        self.assertIn(DETAILS_LOAD, opened)
        self.assertEqual(opened[-1], "show element of #submission_detail")

    def test_details_that_cannot_be_loaded_say_so(self):
        # Scenario: Details that cannot be loaded
        failed = self.open_details("error")[1]

        self.assertEqual(failed, ["body.html(Error loading details, please "
                                  "refresh the page.)"])

    def test_an_answer_only_touches_the_details_it_fills(self):
        # Scenario: Opening and closing submission details
        # (with the new element of each opening, a late answer for a
        # submission closed meanwhile cannot change the one shown now)
        opened, loaded = self.open_details("success")

        self.assertIn(DETAILS_BODY, opened)
        self.assertGreater(len(loaded), 0)
        self.assertEqual(
            [call for call in loaded if not call.startswith("body.")], [])

    def test_loaded_subtasks_open_and_close(self):
        # Scenario: Expanding a subtask
        # (the arrow follows the "open" class in the stylesheet)
        is_open = "head.parent().toggleClass(open).hasClass(open)"
        for now_open in (True, False):
            loaded, clicked = run_page_script(submissions_page(), [
                [DETAILS_CLICK, "link", {}],
                [DETAILS_LOAD, "body", "", "success"],
                [SUBTASK_CLICK, "head", {}]], {is_open: now_open})[1:]

            self.assertEqual(clicked, [
                "head.parent()", "head.parent().toggleClass(open)", is_open,
                "head.attr(aria-expanded,%s)" % str(now_open).lower()])
            self.assertNotIn("prepend", " ".join(loaded))

    def test_loaded_subtask_headings_work_with_the_keyboard(self):
        # Scenario: Expanding a subtask with the keyboard
        keydown = SUBTASK_CLICK + ".on(keydown)"
        loaded, enter, space, tab = self.open_details(
            "success", [keydown, "head", {"key": "Enter"}],
            [keydown, "head", {"key": " "}],
            [keydown, "head", {"key": "Tab"}])[1:]

        self.assertIn(SUBTASK_CLICK, loaded)
        # the default is prevented first: Space would scroll the dialog
        self.assertEqual(enter, ["preventDefault", "head.trigger(click)"])
        self.assertEqual(space, ["preventDefault", "head.trigger(click)"])
        self.assertEqual(tab, [])

    def test_loaded_test_case_tables_scroll_by_themselves(self):
        # Requirement: Pages fit narrow screens (a table wider than the
        # screen scrolls by itself)
        loaded = self.open_details("success")[1]

        table = "body.find(.score_details table.testcase-list)"
        classes = table + ".addClass(table table-bordered table-striped)"
        self.assertIn(classes, loaded)
        self.assertIn(classes + '.wrap(<div class="table-responsive"></div>)',
                      loaded)


    def test_the_focus_returns_to_the_details_of_its_row(self):
        # Scenario: Details with the keyboard
        # (the button is found again: a poll may have replaced it)
        row = "link.parent().parent().attr(data-submission)"
        closed = run_page_script(submissions_page(), [
            [DETAILS_CLICK, "link", {}],
            ["#submission_detail.one(hidden.bs.modal)", "modal", {}]],
            {row: "7"})[1]

        button = ('.submission_list tbody tr[data-submission="7"] '
                  'td.status .details')
        self.assertEqual(closed, [button + ".trigger(focus)"])

    def test_an_updated_row_keeps_the_focus(self):
        # Scenario: A row that is updated while it has the focus
        cell = ('.submission_list tbody tr[data-submission="7"]'
                '.children(td.status)')
        data = {"status": SubmissionResult.COMPILING,
                "status_text": "Compiling..."}
        for focused in (True, False):
            calls = run_page_script(submissions_page(), [
                ["update_scores", None, "7", data]],
                {cell + ".find(.details).is()": focused})[0]

            focus = cell + ".find(.details).trigger(focus)"
            self.assertEqual(focus in calls, focused)


class TestDetailsDialog(unittest.TestCase):

    def test_the_detail_dialogs_can_be_closed(self):
        # Scenario: Opening and closing submission details
        # (the test details dialog is in testing_cws_test)
        assert_dialog(self, submissions_page(), "submission_detail",
                      "Submission details")

    def test_subtask_arrows_are_drawn_by_the_stylesheet(self):
        # Scenario: Expanding a subtask
        # Scenario: CWS chevrons and RWS ticks (CWS)
        templates = [t for t in TEMPLATES.rglob("*.html")]
        self.assertGreater(len(templates), 10)
        self.assertEqual(
            [t.name for t in templates
             if "icon-" in t.read_text(encoding="utf-8")], [])
        rules = {selector: declarations for selectors, declarations
                 in css_rules(CWS_CSS.read_text(encoding="utf-8"))
                 for selector in selectors}
        closed = rules["#submission_detail .subtask-head::before"]
        opened = rules["#submission_detail .subtask.open "
                       ".subtask-head::before"]
        # a pseudo-element with no text: nothing for a screen reader; two
        # sides of a square, turned right when closed and down when open
        self.assertEqual(closed["content"], '""')
        self.assertEqual(closed["border-style"], "solid")
        self.assertEqual(closed["border-color"], "currentColor")
        self.assertEqual(closed["border-width"].split()[2:], ["0", "0"])
        self.assertEqual(closed["transform"], "rotate(45deg)")
        # a long heading does not squeeze the arrow on a narrow screen
        self.assertEqual(closed["flex-shrink"], "0")
        self.assertEqual(opened, {"transform": "rotate(135deg)"})
        # a subtask without the "open" class hides its results: they all
        # start closed
        self.assertEqual(
            rules["#submission_detail .subtask:not(.open) .subtask-body"],
            {"display": "none"})


class TestPage(unittest.TestCase):

    @unittest.skipIf(shutil.which("node") is None, "node is not installed")
    def test_reset_enables_every_language_again(self):
        # Requirement: the forms keep their actions, fields and inputs (after
        # Reset the list of languages is as on a fresh page)
        self.assertEqual(run_page_script(submissions_page(), [RESET])[0],
                         RESET_CALLS)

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
                         r'<select class="form-select" name="language"\s+'
                         r'aria-label="Programming language">\s*'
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

    def test_the_language_list_is_named_in_the_language_of_the_page(self):
        # Scenario: Choosing a language
        html = submissions_page(translation=CMS_SPANISH,
                                gettext=CMS_SPANISH.gettext)

        self.assertIn('aria-label="Lenguaje de programación"', html)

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
