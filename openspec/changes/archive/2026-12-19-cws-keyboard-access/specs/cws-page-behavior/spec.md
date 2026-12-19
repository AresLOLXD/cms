# cws-page-behavior

## MODIFIED Requirements

### Requirement: Subtask results expand and collapse
In the submission details, each subtask SHALL start collapsed, SHALL expand and collapse when its heading is chosen, and SHALL show an arrow that tells which of the two it is. Each heading SHALL be focusable, SHALL be chosen with Enter or Space as well as with a click, and SHALL say to assistive technology whether it is expanded.

#### Scenario: Expanding a subtask
- **WHEN** the contestant chooses the heading of a collapsed subtask
- **THEN** its test case results are shown and its arrow changes, and choosing it again hides them

#### Scenario: Expanding a subtask with the keyboard
- **WHEN** the contestant moves to the heading of a collapsed subtask and presses Enter or Space
- **THEN** the subtask expands, its heading says it is expanded, and the same key collapses it

## ADDED Requirements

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
