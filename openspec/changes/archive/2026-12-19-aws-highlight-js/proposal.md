# Proposal

## Why

AWS highlights code with Prism 1.30.0, whose 1.x line only takes security fixes; the fork replaces libraries that no longer evolve (#81). The vendored build also has no Pascal grammar, so Pascal submissions show as plain text.

## What Changes

- Replace the vendored Prism build with highlight.js 11.13.0 (official build plus the Pascal and Haskell grammars), in AWS only.
- Pascal source, and C++ files named `.cc`, `.cxx`, `.c++` or `.C`, are highlighted.
- The file viewer keeps line numbers and "Copy", and the diff keeps marking added and removed lines; both are drawn by the fork's own code because highlight.js has no plugin for them.
- Inside a diff, the continuation lines of a block comment may be coloured as code.
- Text with a run of 100 or more characters without whitespace, or of 1000 or more whitespace characters, is shown without colours (the whole file in the viewer, only that line in a diff): highlight.js would stall the page on it.
- Colours follow the existing light and dark theme variables; slightly fewer tokens (operators, punctuation) get their own colour.

## Capabilities

### New Capabilities

- `aws-code-viewer`: how AWS shows a source file or a diff to an administrator.

### Modified Capabilities

None.

## Impact

`cms/server/admin/static` (new `highlight.min.js` and `highlight.css`, `aws_utils.js`, `aws_style.css`; `prism.js` and `prism.css` removed), `cms/server/admin/templates/base.html`, `debian/copyright`, the vendored-library, theme and translation tests, and the lint configuration's vendored list. No database, API or contestant-facing change.
