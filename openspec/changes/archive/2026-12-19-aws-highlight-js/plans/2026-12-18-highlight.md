# highlight.js in AWS Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** AWS shows files and diffs with highlight.js 11.13.0 instead of Prism, as `specs/aws-code-viewer/spec.md` says.

**Architecture:** One vendored highlight.js file and a small stylesheet on the theme variables; line numbers and diff marking are a few functions in `aws_utils.js`.

**Tech Stack:** highlight.js 11.13.0, plain scripts, jQuery, node test harness, ESLint 10.

**Spec:** `openspec/changes/aws-highlight-js/` (`specs/aws-code-viewer/spec.md`, `design.md`, `tasks.md`).

## Global Constraints

- The browser files come from the project's official npm package `@highlightjs/cdn-assets@11.13.0` (`npm pack` into a new empty directory): `highlight.min.js` with `languages/delphi.min.js` and `languages/haskell.min.js` appended (and any other contest language not in the default build), saved as `cms/server/admin/static/highlight.min.js`. No stock theme.
- Never `highlightAuto`; unknown extensions are `plaintext`. File content enters the page only through `.text()`/text nodes or the value returned by `hljs.highlight`.
- AWS only. No shared wrapper, theme picker or editor.
- Each test names the Scenario it covers. `npm run lint` passes (prune, never `--suppress-all`).

## Review Focus

1. A file or diff line containing `<img src=x onerror=...>`, `</code>` or `</pre>`: visible as text, nothing runs.
2. A file with no trailing newline, an empty file, CRLF line ends: the number of line numbers matches the lines.
3. Long lines and many lines: the gutter stays aligned with the code, including horizontal scrolling and when "Copy" is pressed.
4. A diff header line (`@@`, `---`, `+++`) and a line that is only `+` or `-`: no error, sensible marking.
5. An extension in capitals (`.C`, `.PAS`) or a file without extension.

---

### Task 1: Library, stylesheet and file viewer (tasks.md 1.1, 1.2)

**Files:** create `highlight.min.js`, `highlight.css` under `cms/server/admin/static/`; modify `aws_utils.js` (`filename_to_lang`, `file_received`), `admin/templates/base.html` (~14-15), `aws_style.css`, `debian/copyright` (stanza and BSD-3-Clause text), `vendored_libs_test.py` (~49-52), `theme_aws_test.py` (~39, ~167-171), `aws_i18n_guard_test.py` (~268), `translated_chrome_test.py` (~615), `aws_i18n_lint.py` (~61 comment), `eslint.config.mjs` (vendored list and the `Prism` global -> `hljs`)

**Interfaces (Produces):** `CMS.AWSUtils.filename_to_lang(file_name) -> string` returning a registered highlight.js language or `plaintext` (mapping at least `c h cpp cc cxx c++ C cs hs java pas php py rs`); a helper that fills a `<code>` element with the highlighted text, used by Task 2.

- [ ] Tests first for the scenarios "A Pascal source", "Every contest language", "An unknown extension", "Copying a numbered file", "A source that contains HTML" (viewer), "A huge testcase input"; see them fail
- [ ] Implement; tests and lint pass
- [ ] Commit `feat(aws): highlight files with highlight.js (#81)`

### Task 2: Diff view, removal of Prism, browser check (tasks.md 1.3, 1.4, 2.1)

**Files:** modify `aws_utils.js` (`show_diff`), `highlight.css`; delete `prism.js`, `prism.css`

- [ ] Tests first for "Comparing two submissions" and "A source that contains HTML" (diff); see them fail
- [ ] Implement: highlight each line without its first character, keep the `+`, `-` or space, wrap added and removed lines in a marked element; comment that state does not carry across lines (`shortcut:`)
- [ ] Remove Prism and every reference; `git grep -i prism` finds only history folders and release notes
- [ ] Browser check on localhost, light and dark: viewer for Pascal, C++, Python; diff; the HTML probe; no console error
- [ ] Tick `tasks.md` 1.1-1.4; commit `feat(aws): show diffs with highlight.js and remove Prism (#81)`
