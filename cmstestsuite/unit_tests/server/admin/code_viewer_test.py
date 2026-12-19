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

"""Tests for the file viewer and the diff of AWS (spec aws-code-viewer).

aws_utils.js and the vendored highlight.js run under node. jQuery is a
stub that keeps the markup each element would have: what .text() gets is
escaped, what .html() gets is kept as it is, as in a browser.

"""

import html
import importlib.resources
import json
import re
import shutil
import subprocess
import unittest

from cms.grading.languagemanager import LANGUAGES


STATIC = importlib.resources.files("cms.server.admin").joinpath("static")

HARNESS = r"""
const vm = require("vm");
const fs = require("fs");
const [hljsPath, utilsPath, scenario] = process.argv.slice(1);
const escape = (text) => String(text).replace(/&/g, "&amp;")
    .replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;")
    .replace(/'/g, "&#x27;");
const markup = (node) => node.markup();
class Element {
    constructor(tag) {
        this.tag = tag;
        this.classes = [];
        this.attributes = {};
        this.children = [];
        this.handlers = {};
    }
    text(value) { return this.html(escape(value)); }
    html(value) {
        this.children = [{markup: () => value}];
        return this;
    }
    addClass(name) { this.classes.push(name); return this; }
    attr(name, value) { this.attributes[name] = value; return this; }
    prop(name, value) { return this.attr(name, value); }
    on(name, handler) { this.handlers[name] = handler; return this; }
    append(child) { this.children.push(child); return this; }
    prepend(child) { this.children.unshift(child); return this; }
    inner() { return this.children.map(markup).join(""); }
    markup() {
        let open = this.tag;
        if (this.classes.length) {
            open += ` class="${this.classes.join(" ")}"`;
        }
        for (const [name, value] of Object.entries(this.attributes)) {
            open += ` ${name}="${escape(value)}"`;
        }
        return `<${open}>${this.inner()}</${this.tag}>`;
    }
    find(tag) {
        const elements = this.children.filter(c => c instanceof Element);
        return elements.flatMap(
            c => (c.tag === tag ? [c] : []).concat(c.find(tag)));
    }
}
const page = new Element("div");
const recorded = {selected: null, commands: []};
const context = {
    console, recorded,
    window: {
        addEventListener: () => {},
        getSelection: () => ({removeAllRanges: () => {}, addRange: () => {}}),
    },
    document: {
        addEventListener: () => {},
        createTextNode: (text) => ({markup: () => escape(text)}),
        createRange: () => ({
            selectNodeContents: (node) => { recorded.selected = node; },
        }),
        execCommand: (command) => recorded.commands.push(command),
    },
    $: (selector) => {
        const tag = /^<(\w+)>$/.exec(selector);
        if (tag) {
            return new Element(tag[1]);
        }
        if (selector !== "#subpage_content code") {
            throw new Error("unexpected selector " + selector);
        }
        const found = page.find("code");
        found.forEach(code => { code[0] = code; });
        return found[0];
    },
};
vm.createContext(context);
vm.runInContext(fs.readFileSync(hljsPath, "utf8"), context);
vm.runInContext(fs.readFileSync(utilsPath, "utf8"), context);
const utils = {
    file_asked_url: "/aws/file",
    display_subpage: (elements) => { page.children = elements; },
};
context.open = (name, content) => {
    utils.file_asked_name = name;
    context.CMS.AWSUtils.prototype.file_received.call(utils, content, null);
    return page.inner();
};
context.compare = (files) => {
    context.CMS.AWSUtils.prototype.show_diff.call(
        utils, {message: null, files: files}, null);
    return page.inner();
};
context.press_copy = () => {
    const link = page.find("a").find(a => a.handlers.click);
    link.handlers.click({preventDefault: () => {}});
    return {selected: recorded.selected.markup(),
            commands: recorded.commands};
};
process.stdout.write(JSON.stringify(vm.runInContext(scenario, context)));
"""


def run(scenario: str):
    result = subprocess.run(
        ["node", "-e", HARNESS, str(STATIC.joinpath("highlight.min.js")),
         str(STATIC.joinpath("aws_utils.js")), scenario],
        capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def open_file(name: str, content: str) -> str:
    return run("open(%s, %s);" % (json.dumps(name), json.dumps(content)))


def element(markup: str, tag: str) -> str:
    """Return the content of the only element of that tag."""
    found = re.findall(r"<%s(?: [^>]*)?>(.*?)</%s>" % (tag, tag),
                       markup, re.S)
    assert len(found) == 1, markup
    return found[0]


def shown_text(markup: str) -> str:
    """Return the text a browser shows for the markup."""
    return html.unescape(re.sub(r"<[^>]*>", "", markup))


def numbers(markup: str) -> list[str]:
    gutter = re.search(r'<span class="line-numbers"[^>]*>(.*?)</span>',
                       markup, re.S)
    assert gutter is not None, markup
    return gutter.group(1).split()


PASCAL = "program a;\n{ note }\nbegin\n  writeln('hi');\nend.\n"

# A file that would run if any of it became markup.
PROBE = ('</code></pre><img src=x onerror=alert(1)>\n'
         's = "<img src=x onerror=alert(2)>"; // </pre> &amp;\n')

# What each language of CMS is highlighted as.
HIGHLIGHTED_AS = {
    "C11 / gcc": "c",
    "C++11 / g++": "cpp",
    "C++14 / g++": "cpp",
    "C++17 / g++": "cpp",
    "C++20 / g++": "cpp",
    "C# / Mono": "csharp",
    "Haskell / ghc": "haskell",
    "Java / JDK": "java",
    "Pascal / fpc": "delphi",
    "PHP": "php",
    "Python 3 / CPython": "python",
    "Python 3 / PyPy": "python",
    "Rust": "rust",
}


@unittest.skipIf(shutil.which("node") is None, "node is not installed")
class TestFileViewer(unittest.TestCase):

    def test_a_pascal_source(self):
        # Scenario: A Pascal source
        shown = open_file("a.pas", PASCAL)

        for scope in ("keyword", "string", "comment"):
            self.assertIn('class="hljs-%s"' % scope, element(shown, "code"))
        self.assertEqual(shown_text(element(shown, "code")), PASCAL)

    def test_every_contest_language(self):
        # Scenario: Every contest language
        expected = {}
        for language in LANGUAGES:
            for extension in (language.source_extensions
                              + language.header_extensions):
                # A header of C++ is named as one of C.
                expected["a" + extension] = \
                    "c" if extension == ".h" else HIGHLIGHTED_AS[language.name]

        chosen = run("""
            Object.fromEntries(%s.map((name) => {
                const lang = CMS.AWSUtils.filename_to_lang(name);
                return [name, hljs.getLanguage(lang) ? lang : null];
            }));""" % json.dumps(list(expected)))

        self.assertEqual(chosen, expected)
        for name in ("a.cpp", "a.cc", "a.cxx", "a.c++", "a.C", "a.hs"):
            self.assertIn(name, chosen)
        shown = open_file("a.hs", "main :: IO ()\nmain = pure () -- x\n")
        self.assertIn('class="hljs-comment"', shown)

    def test_an_unknown_extension(self):
        # Scenario: An unknown extension
        content = "int x = 1; // <b>\n"
        # No extension, a name that only looks like one, capitals that CMS
        # does not take as Pascal, a property every JavaScript object has.
        for name in ("a.xyz", "output", "py", "a.PAS", "a.constructor",
                     "input_sample.01"):
            code = element(open_file(name, content), "code")

            self.assertNotIn("<span", code, name)
            self.assertEqual(shown_text(code), content, name)

    def test_copying_a_numbered_file(self):
        # Scenario: Copying a numbered file
        content = "int a;\n\nint b;\n"
        copied = run("open('a.c', %s); press_copy();" % json.dumps(content))

        self.assertEqual(copied["commands"], ["copy"])
        self.assertTrue(copied["selected"].startswith("<code "))
        self.assertEqual(shown_text(copied["selected"]), content)

    def test_every_line_has_a_number(self):
        # Scenario: Copying a numbered file (the numbers beside the code)
        for content, count in (("", 0), ("a", 1), ("a\n", 1), ("a\nb", 2),
                               ("a\n\n", 2), ("// a\r\nb\r\n", 2),
                               ("a\rb", 2), ("x\n" * 1000, 1000)):
            shown = open_file("a.c", content)

            self.assertEqual(numbers(shown),
                             [str(n + 1) for n in range(count)],
                             repr(content))
            # The browser would turn CR into LF by itself; a highlight span
            # between CR and LF would make two lines of one.
            self.assertNotIn("\r", element(shown, "code"))

    def test_a_source_that_contains_html(self):
        # Scenario: A source that contains HTML
        for name in ("a.cpp", "a.php", "a.java", "a.xyz", "a.pas"):
            shown = open_file(name, PROBE)

            self.assertNotIn("<img", shown, name)
            self.assertEqual(shown.count("</code>"), 1, name)
            self.assertEqual(shown.count("</pre>"), 1, name)
            self.assertEqual(shown_text(element(shown, "code")), PROBE, name)

    def test_a_huge_testcase_input(self):
        # Scenario: A huge testcase input
        shown = open_file("input_<b>", "1" * 100001)

        self.assertEqual(shown, '<h1>input_&lt;b&gt;</h1>'
                                '<a href="/aws/file">download</a>')


if __name__ == "__main__":
    unittest.main()
