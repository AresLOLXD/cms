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

"""Guard against Bootstrap 2 markup coming back to CWS.

Bootstrap 5 ignores the old classes and data attributes without any error,
so a template or a script that uses one just looks or behaves wrong.

"""

import importlib.resources
import re
import unittest

from cmstestsuite.unit_tests.server.themecss import CWS_CSS, CWS_STATIC


TEMPLATES = importlib.resources.files("cms.server.contest") \
    .joinpath("templates")

OLD_CLASS = re.compile(
    r"span(?:[1-9]|1[0-2])|row-fluid|control-group|control-label|controls"
    r"|form-horizontal|input-xlarge|help-block|hero-unit|well|nav-list"
    r"|nav-header|navbar-inner|navbar-fixed-top|brand|pull-right|pull-left"
    r"|btn-large|alert-error|alert-block|label-warning|caret|page-header"
    r"|icon-[\w-]*|hide|hidden|close|muted|badge-[\w-]*|offset\d+")

OLD_ATTRIBUTE = re.compile(r"\bdata-(?:toggle|dismiss)=")

# The value of a class attribute, in a page or in an HTML string of a script
# (maybe with escaped quotes). A Jinja tag in it may hold the same quote.
CLASS_ATTRIBUTE = re.compile(
    r"""\bclass\s*=\s*\\?(["'])((?:\{%.*?%\}|\{\{.*?\}\}|(?!\1).)*)\1""",
    re.S)

CLASS_CALL = re.compile(
    r"""\b(?:addClass|removeClass|toggleClass|hasClass)"""
    r"""\(\s*(["'])(.*?)\1""")


def bootstrap2_markup(text, is_css=False):
    """Return the Bootstrap 2 attributes and classes used by a source file.

    text (str): the content of a template, a script or a stylesheet.
    is_css (bool): whether to look at class selectors too.

    return ([str]): what was found, empty if nothing.

    """
    values = [m.group(2) for m in CLASS_ATTRIBUTE.finditer(text)]
    values += [m.group(2) for m in CLASS_CALL.finditer(text)]
    if is_css:
        values += re.findall(r"\.([A-Za-z_][\w-]*)",
                             re.sub(r"/\*.*?\*/", "", text, flags=re.S))
    return OLD_ATTRIBUTE.findall(text) + [
        token for value in values for token in re.findall(r"[\w-]+", value)
        if OLD_CLASS.fullmatch(token)]


class NoBootstrap2Test(unittest.TestCase):

    def test_no_bootstrap2_markup_is_left(self):
        templates = list(TEMPLATES.rglob("*.html"))
        self.assertGreater(len(templates), 10)
        for path in templates + [CWS_STATIC.joinpath("cws_utils.js"), CWS_CSS]:
            with self.subTest(path=path.name):
                self.assertEqual(bootstrap2_markup(
                    path.read_text(encoding="utf-8"),
                    is_css=path.name.endswith(".css")), [])

    def test_the_guard_catches_old_markup(self):
        for text, expected in [
                ('<a data-toggle="tab">', ["data-toggle="]),
                ('<a data-dismiss="alert">', ["data-dismiss="]),
                ('<div class="row span12 icon-ok">', ["span12", "icon-ok"]),
                ('<div class="{{ "well" if x else "" }} hide">',
                 ["well", "hide"]),
                ('x.addClass("alert alert-error");', ["alert-error"]),
                ("$('<div class=\"hero-unit\">')", ["hero-unit"]),
                ('"<i class=\\"caret\\"></i>"', ["caret"]),
                ('<p class="muted hidden"><a class="close">',
                 ["muted", "hidden", "close"]),
                ('<span class="badge badge-important offset2">',
                 ["badge-important", "offset2"])]:
            with self.subTest(text=text):
                self.assertEqual(bootstrap2_markup(text), expected)
        self.assertEqual(
            bootstrap2_markup(".nav .pull-right > a {}", is_css=True),
            ["pull-right"])
        self.assertEqual(bootstrap2_markup(
            '<details class="controls_menu" data-bs-toggle="tab">'
            '<div class="controls_panel navbar-brand">x.hide();'), [])
        self.assertEqual(bootstrap2_markup(
            "/* .well */ .controls_panel {}", is_css=True), [])
        # Bootstrap 5 names that only contain an old one
        self.assertEqual(bootstrap2_markup(
            '<div class="btn-close offset-md-2 overflow-hidden visually-hidden '
            'badge text-muted">'), [])


if __name__ == "__main__":
    unittest.main()
