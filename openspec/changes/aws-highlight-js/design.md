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

- A crafted long line can stall the administrator's tab (regular-expression backtracking); the size limit bounds it.
- The diff colouring of multi-line comments is weaker than before.
