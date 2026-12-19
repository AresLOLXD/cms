## Context

`CMS.AWSUtils.file_received` and `show_diff` (`aws_utils.js`) put the file text in a `<code>` element with `.text()` and call `Prism.highlightAllUnder`. Line numbers and diff marking come from Prism plugins. Colours come from the `--code-*` variables of `aws_style.css`, in light and dark.

## Goals / Non-Goals

**Goals:** the behaviour of the spec, with a maintained library and as little new code as possible.

**Non-Goals:** a code editor (#90 is separate), highlighting in CWS, language auto-detection, changes to the size limits.

## Decisions

- **highlight.js 11.13.0, one vendored file**: `highlight.min.js` of the official browser build with `delphi.min.js` and `haskell.min.js` appended. Shiki needs a bundler; Ace and CodeMirror are editors; rebuilding Prism was rejected by the owner because 1.x is frozen.
- **Our own `highlight.css`**, mapping `.hljs-*` classes to the existing `--code-*` variables. No stock theme.
- **Language by extension**, through `filename_to_lang`; unknown names map to `plaintext`. Never `highlightAuto`.
- **Line numbers**: a gutter element next to the `<code>`, not inside it, so "Copy" selects only the code.
- **Diff**: each line is highlighted without its `+`, `-` or space, which is added back; added and removed lines are wrapped in a marked span. Known limit: state does not carry across lines.
- **Only escaped HTML is inserted**: the value returned by `hljs.highlight`, or text nodes. File content is never concatenated into markup.

## Risks / Trade-offs

- highlight.js takes time roughly quadratic in the length of one token: 100000 characters in one identifier or number stall the administrator's tab for tens of seconds, where Prism took milliseconds, and the size limit does not bound that enough. `fill_code` shows text with a run of 100 or more characters without whitespace as plain text; with shorter runs the review measured at most 741 ms per 100 KB. An honest file with such a run (a long comment ruler or string) loses its colours too.
- The Haskell grammar also takes quadratic time on a run of whitespace (100000 newlines: 33 s), so `fill_code` applies the same rule to a run of 1000 or more whitespace characters. The word cap counts only space, tab and line ends as blank, because a grammar may take another blank, such as a non-breaking space, as part of a word (PHP does); the blank-run cap counts any whitespace, because a form feed or U+2028 lengthens a run for the Haskell grammar too. Both caps are tied to this library version: time them again on an upgrade.
- The diff colouring of multi-line comments is weaker than before.
