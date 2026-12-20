# aws-code-viewer Specification

## Purpose

How AWS shows the source files and the diffs of submissions, user tests and testcases to an administrator.

## Requirements

### Requirement: Source files are highlighted by their extension
The AWS file viewer SHALL highlight a file according to its extension for every contest language: C, C++ (`.cpp`, `.cc`, `.cxx`, `.c++`, `.C`), C#, Haskell, Java, Pascal, PHP, Python and Rust. A file with an unknown extension SHALL be shown as plain text, without guessing its language.

#### Scenario: A Pascal source
- **WHEN** the administrator opens a `.pas` file
- **THEN** its keywords, strings and comments are coloured

#### Scenario: Every contest language
- **WHEN** the administrator opens a source file of any contest language
- **THEN** it is highlighted as that language

#### Scenario: An unknown extension
- **WHEN** the administrator opens a file whose extension is not known
- **THEN** its text is shown without highlighting

### Requirement: Text with a very long word or blank run is shown without highlighting
Text with a run of 100 or more characters without whitespace, or of 1000 or more whitespace characters, SHALL be shown without highlighting, whatever its extension, so that it does not stall the page. In the 100-character rule, whitespace is only space, tab and line ends (a non-breaking space is part of a word); the 1000 rule counts any whitespace. The viewer decides for the whole file; the diff line by line, without the `+`, `-` or space at its start.

#### Scenario: A very long word
- **WHEN** the administrator opens, or compares, a source file with a run of 100 or more characters without whitespace
- **THEN** the viewer shows the whole file without colours, with its text and line numbers unchanged, and the diff leaves only that line uncoloured

#### Scenario: A very long run of blank lines
- **WHEN** the administrator opens a source file with 1000 or more whitespace characters in a row, such as that many blank lines
- **THEN** it is shown without colours, with its text and line numbers unchanged

### Requirement: The viewer numbers the lines and copies only the code
The file viewer SHALL show a number for every line, and "Copy" SHALL put on the clipboard the file's text without the numbers.

#### Scenario: Copying a numbered file
- **WHEN** the administrator presses "Copy" on an open file
- **THEN** the clipboard holds the file's text and no line numbers

### Requirement: File content is shown as text
The file viewer and the diff SHALL show the content of a file as text: markup inside it SHALL NOT become part of the page or run.

#### Scenario: A source that contains HTML
- **WHEN** the administrator opens, or compares, a file that contains HTML tags with an event handler
- **THEN** the tags are visible as text and nothing runs

### Requirement: A diff marks what changed
The diff SHALL mark added and removed lines so that they differ from unchanged ones, keeping the `+`, `-` or space at the start of each line, and SHALL highlight each line's code by the file's language.

#### Scenario: Comparing two submissions
- **WHEN** the administrator compares two submissions that differ in a line
- **THEN** the removed and the added line are each marked, and their code is highlighted

### Requirement: Very large files are offered as a download
A file of more than 100000 characters SHALL NOT be rendered in the viewer; the viewer SHALL offer a download link instead.

#### Scenario: A huge testcase input
- **WHEN** the administrator opens a file longer than 100000 characters
- **THEN** only its name and a download link are shown

### Requirement: Unicode line separators do not end a line in the viewer
The file viewer SHALL show U+2028 and U+2029 as the replacement character U+FFFD, so that neither ends a line or a comment. "Copy" SHALL still give the file's text with the original characters.

#### Scenario: A comment with a line separator
- **WHEN** the administrator opens a source file with U+2028 or U+2029 inside a `//` comment
- **THEN** the whole line is coloured as one comment, U+FFFD is shown in place of the character, the line numbers count only the file's line ends, and "Copy" gives the original characters

### Requirement: Karel sources are coloured by their syntax
The AWS file viewer and diff SHALL colour a `.kj` file as Java and a `.kp` file as Pascal. They SHALL colour a `.kcode` file as Java when its text declares `class program`, and as Pascal otherwise. A diff that does not include the declaration MAY be coloured as Pascal.

#### Scenario: A Karel submission in Java syntax
- **WHEN** the administrator opens a `.kcode` file that declares `class program`
- **THEN** it is highlighted as Java

#### Scenario: A Karel submission in Pascal syntax
- **WHEN** the administrator opens a `.kcode` file without that declaration
- **THEN** it is highlighted as Pascal

#### Scenario: A Karel file that names its syntax
- **WHEN** the administrator opens a `.kj` or a `.kp` file
- **THEN** it is highlighted as Java or as Pascal respectively

#### Scenario: Comparing two Karel submissions
- **WHEN** the administrator compares two `.kcode` submissions that declare `class program`
- **THEN** the lines of the diff are highlighted as Java
