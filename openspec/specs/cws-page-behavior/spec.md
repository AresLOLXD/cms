# cws-page-behavior Specification

## Purpose

What a contestant can do through the interactive parts of the CWS pages, and how those pages fit narrow screens, whatever library draws them.

## Requirements

### Requirement: Notices can be dismissed
Every notice that CWS shows over a page, from the server or added while the page is open, SHALL have a button that removes it.

#### Scenario: A notice added while the page is open
- **WHEN** a new announcement, message, answer or notification arrives and the contestant presses the close button of its notice
- **THEN** that notice disappears and the others stay

#### Scenario: A failed log in
- **WHEN** the log in page shows that the log in failed
- **THEN** the notice has a button that removes it

#### Scenario: The kind of a notice is visible
- **WHEN** a notice reports an error or a success
- **THEN** it looks different from a warning notice and from each other

### Requirement: Several files can be downloaded one by one
Where a submission or a user test has more than one file, CWS SHALL offer a menu that lists every file by name, and each entry SHALL download that file.

#### Scenario: A submission with several files
- **WHEN** the contestant opens the download menu of a submission that has two or more files
- **THEN** the menu lists each file, and choosing one downloads it

### Requirement: Details open in a dialog over the page
The details of a submission and of a user test SHALL open in a dialog over the list, which SHALL say that it is loading, SHALL say so when loading fails, and SHALL close with its close buttons or the Escape key.

#### Scenario: Opening and closing submission details
- **WHEN** the contestant chooses "details" on a submission and then closes the dialog
- **THEN** the dialog shows the details of that submission over the list, and after closing the list is as before

#### Scenario: Opening user test details
- **WHEN** the contestant chooses "details" on a user test
- **THEN** the dialog shows the details of that test

#### Scenario: Details that cannot be loaded
- **WHEN** the request for the details fails
- **THEN** the dialog says that the details could not be loaded

### Requirement: Subtask results expand and collapse
In the submission details, each subtask SHALL start collapsed, SHALL expand and collapse when its heading is chosen, and SHALL show an arrow that tells which of the two it is. Each heading SHALL be focusable, SHALL be chosen with Enter or Space as well as with a click, and SHALL say to assistive technology whether it is expanded.

#### Scenario: Expanding a subtask
- **WHEN** the contestant chooses the heading of a collapsed subtask
- **THEN** its test case results are shown and its arrow changes, and choosing it again hides them

#### Scenario: Expanding a subtask with the keyboard
- **WHEN** the contestant moves to the heading of a collapsed subtask and presses Enter or Space
- **THEN** the subtask expands, its heading says it is expanded, and the same key collapses it

### Requirement: The testing page shows one task at a time
The testing page SHALL show one tab per testable task and the content of exactly one of them.

#### Scenario: Changing tab
- **WHEN** the contestant chooses the tab of another task
- **THEN** that tab is marked as current and only the content of that task is shown

### Requirement: The registration form switches between its two uses
The registration page SHALL let the person choose between creating a new user and joining the contest with an existing one, and SHALL show and require only the fields of the chosen use.

#### Scenario: Join with an existing user
- **WHEN** the person chooses to join the contest
- **THEN** that choice is marked as current, the fields of a new profile are hidden and are not required, and the user name and password stay

#### Scenario: A field the server refuses
- **WHEN** the server refuses the user name or the password
- **THEN** the message is shown next to that field, which is marked as wrong

### Requirement: The side menu shows where the contestant is
The contest pages SHALL have a side menu with the same entries as before this change, grouped by task, with the current page marked.

#### Scenario: The current page is marked
- **WHEN** the contestant opens the submissions page of a task
- **THEN** only the submissions entry of that task is marked as current in the side menu

### Requirement: Score colors stay visible in tables
The cells that show a score SHALL keep the color that tells zero, partial and full score apart, in striped and in hovered rows, in the light and in the dark theme.

#### Scenario: Scores in a striped, hovered table
- **WHEN** the submission list has zero, partial and full scores and the pointer is over a row
- **THEN** each score cell still has its own color

### Requirement: Pages fit narrow screens
CWS pages SHALL be usable on a screen 375 pixels wide: the page as a whole SHALL NOT scroll sideways, and the side menu SHALL come before the page content.

#### Scenario: A phone
- **WHEN** a contest page is shown 375 pixels wide
- **THEN** the page does not scroll sideways, the side menu is above the content, and a table wider than the screen scrolls by itself

### Requirement: Details work with the keyboard
"details", and the loading image of a submission that is still being judged, SHALL be buttons named "details" that can be focused and activated with the keyboard. Closing the dialog SHALL put the focus back on the button that opened it, and updating a row of the list SHALL NOT take the focus away from that button.

#### Scenario: Details with the keyboard
- **WHEN** the contestant moves to "details" with Tab, presses Enter, and then presses Escape
- **THEN** the dialog opens and closes, and the focus is on the same "details" again

#### Scenario: A submission that is still being judged
- **WHEN** a submission shows the loading image
- **THEN** the image is a button named "details" that can be focused and opens the dialog

#### Scenario: A row that is updated while it has the focus
- **WHEN** the status of a submission is updated while its "details" button has the focus
- **THEN** the focus is on the "details" button of the updated row

### Requirement: The language list has a name
The list of programming languages of a submit form and of a test form SHALL have the accessible name "Programming language", translated to the language of the page.

#### Scenario: Choosing a language
- **WHEN** a form with a language list is shown
- **THEN** the list is named "Programming language" in the language of the page
