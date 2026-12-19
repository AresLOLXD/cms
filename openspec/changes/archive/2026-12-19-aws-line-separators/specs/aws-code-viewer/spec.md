## ADDED Requirements

### Requirement: Unicode line separators do not end a line in the viewer
The file viewer SHALL show U+2028 and U+2029 as the replacement character U+FFFD, so that neither ends a line or a comment. "Copy" SHALL still give the file's text with the original characters.

#### Scenario: A comment with a line separator
- **WHEN** the administrator opens a source file with U+2028 or U+2029 inside a `//` comment
- **THEN** the whole line is coloured as one comment, U+FFFD is shown in place of the character, the line numbers count only the file's line ends, and "Copy" gives the original characters
