## ADDED Requirements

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
