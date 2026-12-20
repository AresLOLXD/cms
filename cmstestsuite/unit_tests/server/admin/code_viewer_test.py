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
    text_content() {
        return this.inner().replace(/<[^>]*>/g, "").replace(/&lt;/g, "<")
            .replace(/&gt;/g, ">").replace(/&quot;/g, '"')
            .replace(/&#x27;/g, "'").replace(/&amp;/g, "&");
    }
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
const recorded = {selected: null, clipboard: null};
const listeners = {};
const context = {
    console, recorded,
    window: {
        addEventListener: () => {},
        getSelection: () => ({removeAllRanges: () => {}, addRange: () => {}}),
    },
    document: {
        addEventListener: (name, listener) => { listeners[name] = listener; },
        removeEventListener: (name) => { delete listeners[name]; },
        createTextNode: (text) => ({markup: () => escape(text)}),
        createRange: () => ({
            setStartBefore: (node) => { recorded.selected = node; },
            setEndAfter: () => {},
        }),
        // As a browser: the copy event, else the text of the selection,
        // which has no final line end.
        execCommand: (command) => {
            if (command !== "copy") {
                return;
            }
            recorded.clipboard = recorded.selected.text_content()
                .replace(/\n$/, "");
            if (listeners.copy) {
                listeners.copy({
                    clipboardData: {setData: (type, text) => {
                        recorded.clipboard = text;
                    }},
                    preventDefault: () => {},
                });
            }
        },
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
            clipboard: recorded.clipboard,
            listening: Object.keys(listeners).includes("copy")};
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


def compare(name: str, diff: str) -> str:
    files = [{"fname": name, "diff": diff}]
    return run("compare(%s);" % json.dumps(files))


def diff_lines(markup: str) -> list[tuple[str, str]]:
    """Return the class and the content of each line of the only diff."""
    lines = re.findall(r'<span class="(diff-[\w-]+)">(.*?)\n</span>',
                       element(markup, "code"), re.S)
    # Nothing is shown outside the lines.
    assert "".join(shown_text(content) + "\n" for _, content in lines) \
        == shown_text(element(markup, "code"))
    return lines


def numbers(markup: str) -> list[str]:
    gutter = re.search(r'<span class="line-numbers"[^>]*>(.*?)</span>',
                       markup, re.S)
    assert gutter is not None, markup
    return gutter.group(1).split()


PASCAL = "program a;\n{ note }\nbegin\n  writeln('hi');\nend.\n"

# A file that would run if any of it became markup.
PROBE = ('</code></pre><img src=x onerror=alert(1)>\n'
         's = "<img src=x onerror=alert(2)>"; // </pre> &amp;\n')

KAREL_JAVA = "class program {\n    program() {\n        move();\n    }\n}\n"
KAREL_PASCAL = "iniciar-programa\n{ note }\nfinalizar-programa\n"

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
            # An installed plugin is not ours to have a grammar for.
            if not type(language).__module__.startswith("cms."):
                continue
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

    def test_a_karel_submission_in_java_syntax(self):
        # Scenario: A Karel submission in Java syntax
        shown = open_file("a.kcode", KAREL_JAVA)

        self.assertIn('<code class="language-java">', shown)
        self.assertIn('<span class="hljs-keyword">class</span>', shown)

    def test_a_karel_submission_in_pascal_syntax(self):
        # Scenario: A Karel submission in Pascal syntax
        # Words that only contain the declaration's are not the declaration.
        for content in (KAREL_PASCAL, "{ subclass program, class programa }"):
            shown = open_file("a.kcode", content)

            self.assertIn('<code class="language-delphi">', shown)
            self.assertIn('class="hljs-comment"', shown)

    def test_a_karel_file_that_names_its_syntax(self):
        # Scenario: A Karel file that names its syntax
        # The extension decides, whatever the text declares.
        for name, content, language in (
                ("a.kj", KAREL_PASCAL, "java"),
                ("a.kp", KAREL_JAVA, "delphi")):
            shown = open_file(name, content)

            self.assertIn('<code class="language-%s">' % language, shown)

    def test_an_unknown_extension(self):
        # Scenario: An unknown extension
        content = "int x = 1; // <b>\n"
        # No extension, a name that only looks like one, capitals that CMS
        # does not take as Pascal, a property every JavaScript object has.
        # Nor the other two of Karel, which do not say which syntax.
        for name in ("a.xyz", "output", "py", "a.PAS", "a.constructor",
                     "input_sample.01", "kcode", "a.kc", "a.txt"):
            code = element(open_file(name, content), "code")

            self.assertNotIn("<span", code, name)
            self.assertEqual(shown_text(code), content, name)

    def test_copying_a_numbered_file(self):
        # Scenario: Copying a numbered file
        # The file as it is: its line ends and the last one too.
        content = "int a;\r\n\n<b> &amp;\n"
        copied = run("open('a.c', %s); press_copy();" % json.dumps(content))

        self.assertEqual(copied["clipboard"], content)
        # Only the code is selected, and later copies are left alone.
        self.assertTrue(copied["selected"].startswith("<code "))
        self.assertFalse(copied["listening"])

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

    def test_a_very_long_word(self):
        # Scenario: A very long word
        for name, word in (("a.java", "a" * 5000), ("a.cpp", "1e" * 50),
                           ("a.py", "=" * 100)):
            content = "int x = 1;\r\n// %s\nint y = 2;\n" % word
            shown = open_file(name, content)
            code = element(shown, "code")

            self.assertNotIn("<span", code, name)
            self.assertEqual(shown_text(code),
                             content.replace("\r\n", "\n"), name)
            self.assertEqual(numbers(shown), ["1", "2", "3"], name)
        # One character less is still highlighted.
        shown = open_file("a.cpp", "int %s = 1;\n" % ("a" * 99))

        self.assertIn('class="hljs-type"', element(shown, "code"))

    def test_a_very_long_run_of_blank_lines(self):
        # Scenario: A very long run of blank lines
        for blank in ("\n" * 1000, " \n" * 500, "\t" * 1000):
            content = "a = 1%sb = 2\n" % blank
            shown = open_file("a.hs", content)
            code = element(shown, "code")

            self.assertNotIn("<span", code, repr(blank[:2]))
            self.assertEqual(shown_text(code), content)
            self.assertEqual(numbers(shown), [
                str(n + 1) for n in range(content.count("\n"))])
        # One character less is still highlighted.
        shown = open_file("a.hs", "a = 1%sb = 2\n" % ("\n" * 999))

        self.assertIn('class="hljs-number"', element(shown, "code"))

    def test_any_whitespace_lengthens_a_blank_run(self):
        # Scenario: A very long run of blank lines (a form feed does not
        # end it: to the Haskell grammar it is blank too)
        content = "a = 1%sb = 2\n" % (("\n" * 999 + "\f") * 2)
        code = element(open_file("a.hs", content), "code")

        self.assertNotIn("<span", code)
        self.assertEqual(shown_text(code), content)

    def test_other_blank_characters_are_part_of_a_word(self):
        # Scenario: A very long word (a non-breaking space is not a blank:
        # to the PHP grammar it is part of an identifier)
        # The tag: without it the PHP grammar colours nothing anyway.
        content = "<?php " + "a\u00a0" * 60
        code = element(open_file("a.php", content), "code")

        self.assertNotIn("<span", code)
        self.assertEqual(shown_text(code), content)

    def test_a_comment_with_a_line_separator(self):
        # Scenario: A comment with a line separator
        for name in ("a.cpp", "a.pas"):
            for separator in ("\u2028", "\u2029"):
                content = "// a%sint b;\n// c\n" % separator
                shown = open_file(name, content)
                code = element(shown, "code")

                self.assertNotIn("\u2028", code, name)
                self.assertNotIn("\u2029", code, name)
                self.assertIn(
                    '<span class="hljs-comment">// a\ufffdint b;</span>',
                    code, name)
                self.assertEqual(numbers(shown), ["1", "2"], name)
                copied = run("open(%s, %s); press_copy();"
                             % (json.dumps(name), json.dumps(content)))
                self.assertEqual(copied["clipboard"], content, name)

    def test_a_huge_testcase_input(self):
        # Scenario: A huge testcase input
        shown = open_file("input_<b>", "1" * 100001)

        self.assertEqual(shown, '<h1>input_&lt;b&gt;</h1>'
                                '<a href="/aws/file">download</a>')


@unittest.skipIf(shutil.which("node") is None, "node is not installed")
class TestDiff(unittest.TestCase):

    def test_comparing_two_submissions(self):
        # Scenario: Comparing two submissions
        # ("---i;" is the removal of "--i;": the server sends no headers)
        sent = ["@@ -1,3 +1,3 @@", " int main() {", "-return 1;",
                "---i;", "+return 2;", "+", "-", " }"]

        lines = diff_lines(compare("a.cpp", "\n".join(sent)))

        self.assertEqual(
            [kind for kind, _ in lines],
            ["diff-hunk", "diff-context", "diff-removed", "diff-removed",
             "diff-added", "diff-added", "diff-removed", "diff-context"])
        # The "+", "-" or space stays at the start of each line.
        self.assertEqual([shown_text(content) for _, content in lines], sent)
        for number, prefix in ((2, "-"), (4, "+")):
            content = lines[number][1]
            self.assertTrue(content.startswith(
                prefix + '<span class="hljs-keyword">return</span>'), content)
        self.assertNotIn("<span", lines[0][1])

    def test_comparing_two_karel_submissions(self):
        # Scenario: Comparing two Karel submissions
        # The declaration is in a context, removed or added line.
        for prefix in " -+":
            sent = ["@@ -1,2 +1,2 @@", prefix + "class program {",
                    "+    while (true) {}"]

            shown = compare("a.kcode", "\n".join(sent))

            self.assertIn('<code class="language-java">', shown)
            for _, content in diff_lines(shown)[1:]:
                self.assertIn('class="hljs-keyword"', content)

    def test_a_line_with_a_very_long_word(self):
        # Scenario: A very long word (compared)
        sent = ["@@ -1,3 +1,3 @@", " int a;", "-int b = %s;" % ("1" * 100),
                "+int b = %s ;" % ("1" * 99), " int c;"]

        lines = diff_lines(compare("a.cpp", "\n".join(sent)))

        self.assertEqual([shown_text(content) for _, content in lines], sent)
        self.assertEqual(
            ['<span class="hljs-type">int</span>' in content
             for _, content in lines],
            [False, True, False, True, True])
        self.assertNotIn("<span", lines[2][1])
        self.assertEqual(lines[2][0], "diff-removed")

    def test_a_source_that_contains_html(self):
        # Scenario: A source that contains HTML (compared)
        for name in ("a.cpp", "a.php", "submission.txt"):
            sent = ["@@ -1 +1,2 @@ <img src=x onerror=alert(0)>"] \
                + [prefix + line for prefix in " +-"
                   for line in PROBE.splitlines()]

            shown = compare(name, "\n".join(sent))

            self.assertNotIn("<img", shown, name)
            self.assertEqual(shown.count("</code>"), 1, name)
            self.assertEqual(shown.count("</pre>"), 1, name)
            self.assertEqual(
                [shown_text(content) for _, content in diff_lines(shown)],
                sent, name)

    def test_a_file_that_cannot_be_compared_says_why(self):
        # Scenario: Comparing two submissions (a file with no difference)
        shown = run("compare(%s);" % json.dumps(
            [{"fname": "<b>.c", "status": "No <changes>"}]))

        self.assertEqual(shown, "<h2>&lt;b&gt;.c</h2><p>No &lt;changes&gt;</p>")


if __name__ == "__main__":
    unittest.main()
