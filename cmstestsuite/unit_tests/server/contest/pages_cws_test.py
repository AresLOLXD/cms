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

"""Tests for the notices, the registration page and the other pages of CWS.

Nothing here renders a page in a browser; the tests read the rendered html
and the CSS text, and run the scripts under node against a stub of jQuery.

"""

import re
import shutil
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace

from cms import TOKEN_MODE_DISABLED, TOKEN_MODE_INFINITE
from cms.locale import DEFAULT_TRANSLATION
from cmstestsuite.unit_tests.server.admin.aws_catalog import CMS_SPANISH
from cmstestsuite.unit_tests.server.contest.controls_menu_cws_test import \
    XSRF, logged_in_page
from cmstestsuite.unit_tests.server.contest.layout_cws_test import \
    handler_with
from cmstestsuite.unit_tests.server.contest.submissions_cws_test import \
    CPP, css_rules, run_page_script
from cmstestsuite.unit_tests.server.contest.theme_cws_test import \
    render_page
from cmstestsuite.unit_tests.server.themecss import CWS_CSS, CWS_STATIC


NOW = datetime(2026, 1, 1, 12)


def contest_url(*parts: object) -> str:
    return "/c/" + "/".join(map(str, parts))


def wrapped_tables(html: str) -> tuple[int, int]:
    """Return how many tables the page has, and how many scroll alone."""
    return (len(re.findall(r"<table[ >]", html)),
            len(re.findall(r'<div class="table-responsive">\s*<table[ >]',
                           html)))


# --- Notices --------------------------------------------------------------

# The element display_notification creates, as the stub of jQuery names it.
NOTICE = ('<div class="alert alert-dismissible shadow-sm notification '
          'text-break"><button type="button" class="btn-close" '
          'data-bs-dismiss="alert"></button>'
          '<h4 class="alert-heading h5"></h4></div>')


def show_notices(*notices: tuple[str, str | None]) -> list[list[str]]:
    """Return the calls of display_notification for each (type, level)."""
    source = CWS_STATIC.joinpath("cws_utils.js").read_text(encoding="utf-8")
    source += """
function show(type, level) {
    CMS.CWSUtils.prototype.display_notification.call(
        {}, type, 0, "The subject", "The <b>text</b>", level, true);
}
"""
    return run_page_script("<script>%s</script>" % source,
                           [["show", None, *notice] for notice in notices])


@unittest.skipIf(shutil.which("node") is None, "node is not installed")
class TestNoticeScript(unittest.TestCase):

    def test_a_new_notice_has_a_close_button(self):
        # Scenario: A notice added while the page is open
        # (Bootstrap removes the .alert of the pressed data-bs-dismiss button,
        # and no other)
        announcement, notification = show_notices(
            ("announcement", None), ("notification", "success"))

        for calls in (announcement, notification):
            self.assertIn(
                NOTICE + ".children(button).attr(aria-label,"
                "#translation_close.text().trim())", calls)
            self.assertIn("#notifications.prepend(%s)" % NOTICE, calls)
        self.assertIn(
            NOTICE + ".children(h4).text("
            "#translation_new_announcement.text())", announcement)
        # the subject stays text and the body stays html, as before
        self.assertIn(NOTICE + ".children(h4).text(The subject)",
                      notification)
        self.assertIn(NOTICE + ".append(<span>The <b>text</b></span>)",
                      notification)

    def test_the_kinds_of_notice_differ(self):
        # Scenario: The kind of a notice is visible
        levels = ("error", "success", "warning", None)
        shown = show_notices(*(("notification", level) for level in levels))

        self.assertEqual(
            [[call[len(NOTICE):] for call in calls
              if call.startswith(NOTICE + ".addClass(")] for calls in shown],
            [[".addClass(alert-%s)" % kind]
             for kind in ("danger", "success", "warning", "warning")])
        css = CWS_STATIC.joinpath("css", "bootstrap.min.css") \
            .read_text(encoding="utf-8")
        for kind in ("danger", "success", "warning"):
            self.assertIn(".alert-%s{" % kind, css)


class TestNoticeArea(unittest.TestCase):

    def test_an_open_download_menu_is_above_the_notices(self):
        # Scenario: A submission with several files
        # (a notice over the open menu takes the click meant for a file; the
        # corner menu and a dialog stay above the download menu)
        bootstrap = CWS_STATIC.joinpath("css", "bootstrap.min.css") \
            .read_text(encoding="utf-8")
        backdrop = int(re.search(
            r"--bs-backdrop-zindex:(\d+)", bootstrap).group(1))
        rules = {selector: declarations for selectors, declarations
                 in css_rules(CWS_CSS.read_text(encoding="utf-8"))
                 for selector in selectors}
        notices = int(rules[".notifications"]["z-index"])
        corner = int(
            rules["#navigation_bar:has(.controls_menu[open])"]["z-index"])

        for table in ("submission_list", "user_test_list"):
            menu = int(rules[".%s .dropdown-menu" % table]["z-index"])
            self.assertGreater(menu, notices)
            self.assertLess(menu, corner)
            self.assertLess(menu, backdrop)

    def test_the_close_label_is_translated(self):
        # Scenario: A notice added while the page is open
        # (the script has no translations: it reads them from the page)
        pattern = (r'<div style="display: none" id="translation_close">\s*'
                   r'%s\s*</div>')
        self.assertRegex(logged_in_page(), pattern % "Close")
        self.assertRegex(logged_in_page(translation=CMS_SPANISH,
                                        gettext=CMS_SPANISH.gettext),
                         pattern % "Cerrar")

    def test_the_notices_are_not_hidden_behind_the_navbar(self):
        # Scenario: A notice added while the page is open
        # (its close button must be reachable: above the navbar's layer and
        # below it on the screen, and under a dialog)
        bootstrap = CWS_STATIC.joinpath("css", "bootstrap.min.css") \
            .read_text(encoding="utf-8")
        navbar = int(re.search(
            r"\.fixed-top\{[^}]*z-index:(\d+)", bootstrap).group(1))
        backdrop = int(re.search(
            r"--bs-backdrop-zindex:(\d+)", bootstrap).group(1))
        rules = {selector: declarations for selectors, declarations
                 in css_rules(CWS_CSS.read_text(encoding="utf-8"))
                 for selector in selectors}
        area = rules[".notifications"]

        self.assertGreater(int(area["z-index"]), navbar)
        self.assertLess(int(area["z-index"]), backdrop)
        # more notices than fit on the screen can all be reached
        self.assertEqual(area["overflow-y"], "auto")
        # the open corner menu of the navbar is not covered by the notices
        menu = rules["#navigation_bar:has(.controls_menu[open])"]
        self.assertGreater(int(menu["z-index"]), int(area["z-index"]))
        self.assertLess(int(menu["z-index"]), backdrop)
        script = logged_in_page()
        script = script[:script.index("</head>")]
        self.assertIn(
            "$('#notifications').css({top: navbarHeight, "
            "maxHeight: 'calc(100% - ' + navbarHeight + 'px)'});", script)


# --- Registration ---------------------------------------------------------

def register_page(teams: list[SimpleNamespace] | None = None,
                  **params) -> str:
    params.setdefault("xsrf_form_html", XSRF)
    return render_page("register.html", MAX_INPUT_LENGTH=50,
                       MIN_PASSWORD_LENGTH=6, teams=teams or [], **params)


def element(html: str, element_id: str) -> str:
    """Return the opening tag of the element with this id."""
    tags = re.findall(r'<\w+[^<>]*\bid="%s"[^<>]*>' % re.escape(element_id),
                      html)
    assert len(tags) == 1, (element_id, tags)
    return tags[0]


READY = ["document.ready()", "document"]
PROFILE_FIELDS = ("first_name", "last_name", "email", "password-confirm")
SUBMIT = ["#signup.submit()", "signup", {}]
POSTED = "$.post(signup.attr(action),signup.serialize())"
FAIL = POSTED + ".done().fail()"


def run_register(steps: list[list], new_user: bool = True,
                 passwords: tuple[str, str] = ("secret1", "secret1"),
                 hidden: str | None = None) -> list[list[str]]:
    """Run steps of the registration script after its ready handler.

    new_user: the pill the page shows as pressed.
    hidden: the value of the new_user input, if it differs from the pill.

    """
    return run_page_script(register_page(), [READY, *steps], {
        "#register-pill.hasClass(active)": new_user,
        "input[name=new_user].val()":
            hidden or ("true" if new_user else "false"),
        "#password.val()": passwords[0],
        "#password-confirm.val()": passwords[1]})[1:]


class TestRegistrationPage(unittest.TestCase):

    def test_the_two_uses_are_buttons_in_pills(self):
        # Scenario: Join with an existing user
        html = register_page()

        pills = re.search(r'(?s)<ul class="nav nav-pills[^"]*">(.*?)</ul>',
                          html).group(1)
        self.assertEqual(
            re.findall(r'<li class="nav-item">\s*<button type="button" '
                       r'class="nav-link( active)?" id="([\w-]+)" '
                       r'aria-pressed="(\w+)">', pills),
            [(" active", "register-pill", "true"),
             ("", "join-pill", "false")])

    def test_the_form_keeps_its_fields(self):
        # Requirement: the forms keep their actions, fields and inputs
        html = register_page(
            teams=[SimpleNamespace(code="a", name="Team A")],
            handler=handler_with(next="/c/tasks"))

        form = re.search(r'(?s)<form id="signup" action="/c/register" '
                         r'method="POST">(.*?)</form>', html).group(1)
        self.assertIn(XSRF, form)
        self.assertIn('<input type="hidden" name="next" value="/c/tasks">',
                      form)
        self.assertIn('<input type="hidden" name="new_user" value="true" />',
                      form)
        for field, name in (("first_name", "first_name"),
                            ("last_name", "last_name"), ("email", "email"),
                            ("username", "username"),
                            ("password", "password"),
                            ("password-confirm", "password-confirm")):
            self.assertRegex(form, r'<label class="form-label" for="%s">'
                             % field)
            tag = element(form, field)
            self.assertIn('class="form-control"', tag)
            self.assertIn('name="%s"' % name, tag)
            self.assertEqual("required" in tag, field != "email", field)
        self.assertIn('<select class="form-select" id="team" name="team">',
                      form)
        # one wrapper per field, which the script can hide
        self.assertEqual(form.count('class="register_field mb-3"'), 7)
        for wrapper in ("username-input", "password-input",
                        "password-confirm-input"):
            self.assertIn('class="register_field mb-3"',
                          element(form, wrapper))
        # without teams there is nothing to represent
        self.assertNotIn('id="team"', register_page())

    def test_the_browser_cannot_send_the_form_by_itself(self):
        # Protects the passwords and personal fields without the script: a
        # form sent by the browser would use GET (all of them in the URL and
        # the access logs) or, with POST, skip the check of the confirmation.
        # A disabled default button blocks the click and the Enter key, and
        # autocomplete="off" keeps Firefox from restoring it as enabled.
        html = register_page()

        tag = element(html, "signup")
        self.assertIn(' method="POST"', tag)
        form = re.search(r'(?s)%s(.*?)</form>' % re.escape(tag),
                         html).group(1)
        # the only thing in the form that can send it
        self.assertEqual(
            re.findall(r'<button\b[^<>]*>|<input\b[^<>]*type="(?:submit|image)"'
                       r'[^<>]*>', form),
            ['<button type="submit" class="btn btn-primary btn-lg" disabled '
             'autocomplete="off">'])

    def test_the_browser_checks_the_user_name_as_the_server_does(self):
        # Issue #92: browsers compile the pattern with the v flag, where a
        # hyphen in a class must be escaped, and ignore an invalid one
        self.assertIn(r' pattern="^[A-Za-z0-9_\-]+$" ',
                      element(register_page(), "username"))

    def test_there_is_a_place_for_the_other_failures(self):
        # Issue #93
        self.assertRegex(
            register_page(),
            r'<div class="alert alert-danger d-none" role="alert" '
            r'id="signup-error">\s*An error occured while the server was '
            r'handling your request.\s*</div>')

    def test_each_field_that_can_be_refused_has_a_place_for_the_message(self):
        # Scenario: A field the server refuses
        # (Bootstrap shows an .invalid-feedback that follows an .is-invalid
        # field of the same parent)
        html = register_page()

        for field in ("username", "password", "password-confirm"):
            self.assertRegex(
                html, r'<input [^<>]*id="%s"[^<>]*>\s*'
                r'<div class="invalid-feedback" id="%s-error"></div>'
                % (field, field))
            self.assertRegex(element(html, field),
                             r'aria-describedby="[^"]*\b%s-error\b' % field)
        # the hint of the password is not the place of its errors
        self.assertRegex(
            html, r'<div class="form-text" id="password-help">\s*'
            r'Must be 6 characters or more.\s*</div>')


@unittest.skipIf(shutil.which("node") is None, "node is not installed")
class TestRegistrationScript(unittest.TestCase):

    def test_the_registration_choice_hides_and_unrequires_the_profile(self):
        # Scenario: Join with an existing user
        joined, back = run_register([
            ["#join-pill.click()", "join-pill", {}],
            ["#register-pill.click()", "register-pill", {}]])

        for calls, pill, disabled, shown, hint in (
                (joined, "join-pill", "true", "hide", "addClass"),
                (back, "register-pill", "false", "show", "removeClass")):
            for field in PROFILE_FIELDS:
                # a disabled field is neither required nor sent
                self.assertIn("#%s.prop(disabled,%s)" % (field, disabled),
                              calls)
                self.assertIn("#%s.closest(.register_field).%s()"
                              % (field, shown), calls)
            self.assertIn("input[name=new_user].val(%s)"
                          % ("false" if disabled == "true" else "true"),
                          calls)
            self.assertIn("#password-help.%s(d-none)" % hint, calls)
            # the pressed button is the current one
            others = "#register-pill, #join-pill.removeClass(active)"
            self.assertIn(others, calls)
            self.assertIn(others + ".attr(aria-pressed,false)", calls)
            self.assertIn("%s.addClass(active)" % pill, calls)
            self.assertIn("%s.addClass(active).attr(aria-pressed,true)"
                          % pill, calls)
            # old errors go
            self.assertIn("#signup .is-invalid.removeClass(is-invalid)",
                          calls)
            self.assertIn("#signup .invalid-feedback.text()", calls)
            # the user name and password stay, and nothing typed is touched
            text = "\n".join(calls)
            self.assertNotRegex(
                text, r"#(username|password)(-input)?\."
                r"(prop|val|hide|show|closest)\(")
            self.assertNotRegex(
                text, r"#(%s)\.val\(" % "|".join(PROFILE_FIELDS))

    def test_the_rules_for_new_users_do_not_apply_to_joining(self):
        # Issue #92: as on the server, the characters of the user name and
        # the length of the password are checked for new users only
        joined, back = run_register([
            ["#join-pill.click()", "join-pill", {}],
            ["#register-pill.click()", "register-pill", {}]])

        self.assertIn("#username.removeAttr(pattern)", joined)
        self.assertIn("#password.removeAttr(minlength)", joined)
        # what the page had, not a copy of it
        self.assertIn("#username.attr(pattern,#username.attr(pattern))", back)
        self.assertIn("#password.attr(minlength,#password.attr(minlength))",
                      back)

    def test_the_script_enables_the_button_after_taking_the_submit(self):
        # Protects the same: if the script dies before it has taken the
        # submit over, the button stays disabled.
        ready = run_page_script(register_page(), [READY])[0]

        enable = "#signup button[type=submit].prop(disabled,false)"
        self.assertIn(enable, ready)
        self.assertLess(ready.index("#signup.submit()"), ready.index(enable))

    def test_the_submit_is_taken_over_before_anything_can_fail(self):
        # If a later line throws, the browser must not send the form without
        # the check of the confirmation.
        for passwords in (("secret1", "secret1"), ("secret1", "secret2")):
            sent = run_register([SUBMIT], passwords=passwords)[0]

            self.assertEqual(sent[0], "preventDefault", passwords)

    def test_the_page_sends_the_choice_it_shows(self):
        # A browser may restore the hidden input on a reload, not the pills.
        sent = run_register([SUBMIT], hidden="false")[0]
        self.assertLess(sent.index("input[name=new_user].val(true)"),
                        sent.index(POSTED))
        # and the confirmation is still checked
        refused = run_register([SUBMIT], hidden="false",
                               passwords=("secret1", "secret2"))[0]
        self.assertIn("#password-confirm.addClass(is-invalid)", refused)
        self.assertNotIn(POSTED, refused)

        joined = run_register([SUBMIT], new_user=False, hidden="true",
                              passwords=("secret1", ""))[0]
        self.assertLess(joined.index("input[name=new_user].val(false)"),
                        joined.index(POSTED))

    def test_one_request_at_a_time(self):
        # Issue #93: a double click sends one request
        sent, finished = run_register(
            [SUBMIT, [FAIL + ".always()", "request"]])

        button = "#signup button[type=submit].prop(disabled,%s)"
        self.assertLess(sent.index(button % "true"), sent.index(POSTED))
        self.assertIn(button % "false", finished)

    def test_any_other_failure_shows_a_message(self):
        # Issue #93. A new user has no password to get wrong, so its 403 is
        # not about the password; 0 is a request that got no answer.
        for new_user, status in ((True, 400), (False, 400), (True, 500),
                                 (True, 0), (True, 403)):
            sent, refused = run_register(
                [SUBMIT, [FAIL, "request", {"status": status}]],
                new_user=new_user)

            # the message of an earlier request goes
            self.assertIn("#signup-error.addClass(d-none)", sent)
            self.assertEqual(
                [call for call in refused if call.startswith("#")],
                ["#signup-error.removeClass(d-none)"], (new_user, status))

    def test_a_refused_field_is_marked(self):
        # Scenario: A field the server refuses
        taken = "This username is already taken, please choose a " \
            "different one."
        for new_user, status, field, message in (
                (True, 409, "username", taken),
                (False, 409, "username",
                 "This user is already registered in the contest."),
                (True, 404, "username", "No such user."),
                (False, 404, "username", "No such user."),
                (False, 403, "password", "The password is not correct.")):
            sent, refused = run_register(
                [SUBMIT, [FAIL, "request", {"status": status}]],
                new_user=new_user)

            self.assertIn(POSTED, sent)
            self.assertEqual(
                [call for call in refused if call.startswith("#")],
                ["#%s.addClass(is-invalid)" % field,
                 "#%s-error.text(%s)" % (field, message),
                 "#%s.focus()" % field], (new_user, status))

    def test_passwords_that_differ_are_not_sent(self):
        # Scenario: A field the server refuses
        # (the page refuses this one itself, in the same way)
        sent = run_register([SUBMIT], passwords=("secret1", "secret2"))[0]

        self.assertIn("#password-confirm.addClass(is-invalid)", sent)
        self.assertIn("#password-confirm-error.text(The passwords do not "
                      "match!)", sent)
        self.assertNotIn("$.post", " ".join(sent))
        # joining has no confirmation to compare
        self.assertIn(POSTED, run_register(
            [SUBMIT], new_user=False, passwords=("secret1", ""))[0])


# --- The other pages ------------------------------------------------------

def overview_page(per_user_time: timedelta | None, actual_phase: int) -> str:
    dataset = SimpleNamespace(
        time_limit=1.0, memory_limit=256 * 1024 * 1024,
        task_type_object=SimpleNamespace(name="Batch"))
    task = SimpleNamespace(
        name="sum", title="Sum", submission_format=["sum.%l"],
        active_dataset=dataset, token_mode=TOKEN_MODE_INFINITE,
        get_allowed_languages=lambda: [CPP])
    group = SimpleNamespace(
        per_user_time=per_user_time, start=NOW, stop=NOW + timedelta(hours=5),
        analysis_enabled=False)
    return logged_in_page(
        template="overview.html", translation=DEFAULT_TRANSLATION,
        contest=SimpleNamespace(
            description="Contest", name="c", languages=[], tasks=[task],
            allow_registration=False, max_submission_number=None,
            max_user_test_number=None),
        participation=SimpleNamespace(
            unrestricted=True, group=group, delay_time=timedelta(),
            extra_time=timedelta(), starting_time=None),
        phase=0, tokens_contest=TOKEN_MODE_INFINITE,
        tokens_tasks=TOKEN_MODE_INFINITE, contest_url=contest_url,
        actual_phase=actual_phase)


class TestOverview(unittest.TestCase):

    def test_the_overview_uses_the_grid_and_wraps_the_task_table(self):
        # Scenario: A phone
        plain = overview_page(None, 0)

        self.assertEqual(wrapped_tables(plain), (1, 1))
        self.assertRegex(plain, r'<h2>General information</h2>\s*'
                         r'<div class="row g-3">\s*<div class="col-12">')
        self.assertNotIn("card per_user_time", plain)

    def test_the_time_frame_box_is_a_card_with_the_start_form(self):
        # Requirement: the forms keep their actions, fields and inputs
        html = overview_page(timedelta(hours=3), -1)

        self.assertIn('<div class="col-md-7">', html)
        self.assertRegex(html, r'<div class="col-md-5">\s*'
                         r'<div class="card per_user_time">\s*'
                         r'<div class="card-body">\s*<p class="card-text">')
        form = re.search(r'(?s)<form class="d-grid" action="/c/start" '
                         r'method="POST">(.*?)</form>', html).group(1)
        self.assertIn(XSRF, form)
        self.assertIn('<input type="hidden" name="next" value="/c/">', form)
        self.assertIn('<button type="submit" class="btn btn-danger btn-lg">',
                      form)


def communication_page() -> str:
    message = SimpleNamespace(subject="Subject", text="Some *text*",
                              timestamp=NOW)
    question = SimpleNamespace(
        subject="", text="Why?", question_timestamp=NOW, reply_timestamp=NOW,
        reply_subject="Because", reply_text="So.")
    unanswered = SimpleNamespace(
        subject="Another", text="And?", question_timestamp=NOW,
        reply_timestamp=None)
    return logged_in_page(
        template="communication.html", page="communication",
        translation=DEFAULT_TRANSLATION,
        contest=SimpleNamespace(
            description="Contest", name="c", languages=[], tasks=[],
            allow_registration=False, announcements=[message]),
        participation=SimpleNamespace(
            unrestricted=False, group=SimpleNamespace(per_user_time=None),
            questions=[unanswered, question], messages=[message]),
        questions_enabled=True, contest_url=contest_url)


class TestCommunication(unittest.TestCase):

    def test_the_question_form_keeps_its_fields(self):
        # Requirement: the forms keep their actions, fields and inputs
        html = communication_page()

        form = re.search(r'(?s)<form action="/c/question" method="POST">'
                         r'(.*?)</form>', html).group(1)
        self.assertIn(XSRF, form)
        for field in ("input_subject", "input_text"):
            self.assertRegex(form, r'<label class="form-label" for="%s">'
                             % field)
            self.assertIn('class="form-control"', element(form, field))
        self.assertIn('name="question_subject"',
                      element(form, "input_subject"))
        self.assertIn('list="task_names_list"',
                      element(form, "input_subject"))
        self.assertIn('name="question_text"', element(form, "input_text"))
        self.assertIn('<button type="submit" class="btn btn-primary">', form)
        self.assertIn('<button type="reset" class="btn btn-secondary">', form)

    def test_long_words_and_wide_markdown_stay_in_their_box(self):
        # Scenario: A phone
        html = communication_page()

        boxes = re.findall(
            r'<div class="(announcement|question|answer|no_answer|message)'
            r' alert alert-info text-break[^"]*">', html)
        self.assertEqual(boxes, ["announcement", "question", "answer",
                                 "question", "no_answer", "message"])
        # a Markdown table is wider than a phone: its box scrolls
        self.assertEqual(
            len(re.findall(r'<div class="body overflow-auto"><p>', html)), 3)
        # which it can only do if its words are not broken as the box's are:
        # else its columns shrink to a letter or two
        rules = {selector: declarations for selectors, declarations
                 in css_rules(CWS_CSS.read_text(encoding="utf-8"))
                 for selector in selectors}
        for box in ("announcement_list", "question_list", "message_list"):
            self.assertEqual(
                rules[".%s .body table" % box],
                {"word-break": "normal", "overflow-wrap": "normal"})
        # a question is plain text, whose line breaks the stylesheet keeps
        self.assertEqual(html.count('<div class="body">Why?</div>'), 1)


def documentation_page() -> str:
    return logged_in_page(
        template="documentation.html", page="documentation",
        translation=DEFAULT_TRANSLATION, language_docs=[("C++", "cpp")],
        COMPILATION_MESSAGES=SimpleNamespace(all=lambda: [SimpleNamespace(
            message="Compilation succeeded", help_text="It worked.")]),
        EVALUATION_MESSAGES=SimpleNamespace(all=lambda: [SimpleNamespace(
            message="Output is correct", help_text="Well done.")]),
        contest_url=contest_url)


class TestDocumentation(unittest.TestCase):

    def test_the_documentation_tables_scroll_by_themselves(self):
        # Scenario: A phone
        self.assertEqual(wrapped_tables(documentation_page()), (2, 2))


def statement_page(languages: tuple[str, ...],
                   attachments: tuple[str, ...] = ()) -> str:
    task_type = SimpleNamespace(
        name="Batch",
        get_compilation_commands=lambda submission_format: {
            CPP: [["g++", "-O2", "sum.cpp"], ["strip", "a.out"]]})
    task = SimpleNamespace(
        name="sum", title="Sum", submission_format=["sum.%l"],
        active_dataset=SimpleNamespace(
            time_limit=1.0, memory_limit=None, task_type_object=task_type),
        statements={code: SimpleNamespace(language=code)
                    for code in languages},
        primary_statements=list(languages[:1]),
        attachments={name: SimpleNamespace(digest="d")
                     for name in attachments},
        get_allowed_languages=lambda: [CPP])
    handler = handler_with()
    handler.application.service.file_cacher.get_size.return_value = 2048
    return logged_in_page(
        template="task_description.html", page="task_description",
        translation=DEFAULT_TRANSLATION, task=task, handler=handler,
        contest=SimpleNamespace(
            description="Contest", name="c", languages=[], tasks=[task],
            allow_registration=False),
        participation=SimpleNamespace(
            unrestricted=False, user=SimpleNamespace(
                preferred_languages=list(languages)),
            group=SimpleNamespace(per_user_time=None)),
        tokens_contest=TOKEN_MODE_DISABLED, tokens_tasks=TOKEN_MODE_DISABLED,
        contest_url=contest_url)


class TestTaskStatement(unittest.TestCase):

    def test_the_title_breaks_and_the_details_table_scrolls_by_itself(self):
        # Scenario: A phone
        html = statement_page(("en",))

        self.assertRegex(html, r'<h1 class="text-break">Sum \(sum\) '
                         r'<small>description</small></h1>')
        self.assertEqual(wrapped_tables(html), (1, 1))
        self.assertNotIn("table-layout", html)
        self.assertEqual(
            html.count('<code class="compilation_command d-block">'), 2)

    def test_the_details_table_is_compact_on_a_phone(self):
        # Scenario: A phone
        # (at the standard size the table is wider than a phone and its text
        # is cut; what still does not fit breaks instead of being hidden)
        phone = re.search(
            r"(?s)@media \(max-width: 575\.98px\) \{(.*?)\n\}",
            CWS_CSS.read_text(encoding="utf-8")).group(1)
        rules = {selector: declarations for selectors, declarations
                 in css_rules(phone) for selector in selectors}

        self.assertEqual(rules[".task_description .table"],
                         {"font-size": "0.875rem"})
        for cell in ("th", "td"):
            self.assertEqual(rules[".task_description .table %s" % cell],
                             {"padding": "0.25rem"})
        self.assertEqual(rules[".compilation_command"],
                         {"overflow-wrap": "anywhere"})

    def test_the_statements_are_bootstrap_buttons(self):
        # Requirement: the standard Bootstrap 5 look
        none = statement_page(())
        self.assertRegex(none, r'<p class="statement no_statements [^"]*">\s*'
                         r'no statement available\s*</p>')

        one = statement_page(("en",))
        self.assertRegex(
            one, r'<div class="statement one_statement text-center mb-3">\s*'
            r'<a href="/c/tasks/sum/statements/en/sum.en.pdf" '
            r'target="_blank" class="btn btn-lg btn-success">')

        many = statement_page(("en", "es"))
        self.assertIn('<div class="statement many_statements row g-3 mb-3">',
                      many)
        self.assertIn('<div class="main_statements col-md-7 text-center">',
                      many)
        self.assertEqual(
            re.findall(r'<a href="[^"]*sum\.(\w+)\.pdf" target="_blank" '
                       r'class="btn btn-lg (btn-\w+) m-1">', many),
            [("en", "btn-success"), ("es", "btn-secondary")])
        self.assertRegex(many, r'<div class="col-md-5">\s*'
                         r'<div class="all_statements card">\s*'
                         r'<ul class="overflow-auto [^"]*">')

    def test_the_attachments_are_a_grid_of_buttons(self):
        # Scenario: A phone
        # (one column on a phone; a long name wraps, so that no part of it is
        # hidden and the page is not widened)
        html = statement_page((), ("sum.cpp", "cases.zip"))

        grid = re.search(r'(?s)<ul class="row row-cols-1 row-cols-sm-2 '
                         r'row-cols-xl-3 g-2 list-unstyled">(.*?)</ul>',
                         html).group(1)
        self.assertEqual(
            re.findall(r'<li class="col">\s*<a href="([^"]*)" '
                       r'class="btn btn-secondary d-flex [^"]*">', grid),
            ["/c/tasks/sum/attachments/%s" % name
             for name in ("cases.zip", "sum.cpp")])
        self.assertEqual(grid.count('class="name fw-bold text-break"'), 2)
        # the size moves below a name that needs the whole line, before the
        # name is broken
        self.assertEqual(len(re.findall(
            r'<span class="d-flex flex-wrap justify-content-between '
            r'column-gap-2">\s*<span class="name ', grid)), 2)
        self.assertNotIn("text-truncate", grid)


class TestContestList(unittest.TestCase):

    def test_a_long_contest_description_does_not_widen_the_list(self):
        # Scenario: A phone
        contest = SimpleNamespace(
            name="c", description="x" * 200,
            main_group=SimpleNamespace(stop=NOW))
        html = render_page("contest_list.html", contest_list={"c": contest},
                           now=NOW)

        self.assertIn('<li class="list-group-item text-break">', html)


if __name__ == "__main__":
    unittest.main()
