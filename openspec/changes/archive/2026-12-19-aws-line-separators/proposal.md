# Proposal

## Why

highlight.js ends a `//` comment at U+2028 (line separator) or U+2029 (paragraph separator) and colours the rest of the line as code. C++ and Pascal do not treat them as line ends, so the AWS file viewer can show part of a comment as if it were compiled (#81 follow-up).

## What Changes

- The file viewer shows U+2028 and U+2029 as U+FFFD, the replacement character.
- "Copy" and the download keep the original file.
- The diff is unchanged: the server already splits lines at both characters.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `aws-code-viewer`: how Unicode line separators are shown.

## Impact

`cms/server/admin/static/aws_utils.js` and its tests. No database, API or contestant-facing change.
