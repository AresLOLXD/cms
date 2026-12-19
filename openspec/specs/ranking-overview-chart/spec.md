# ranking-overview-chart Specification

## Purpose

TBD - created by archiving change rws-marker-keys. Update Purpose after archive.

## Requirements

### Requirement: The overview chart markers work with the keyboard
Each marker of the overview chart SHALL take keyboard focus and be exposed as a button. Enter and Space on a focused marker SHALL do what a click on it does: scroll the scoreboard to its contestant. Other keys SHALL keep their usual behavior.

#### Scenario: A marker takes keyboard focus
- **WHEN** contestants are selected and the chart shows their markers
- **THEN** each marker is in the tab order of the page with the role of a button

#### Scenario: Enter activates a marker
- **WHEN** a person presses Enter on a focused marker
- **THEN** the scoreboard scrolls to that contestant

#### Scenario: Space activates a marker
- **WHEN** a person presses Space on a focused marker
- **THEN** the scoreboard scrolls to that contestant and the key does not scroll the page

#### Scenario: Other keys are left alone
- **WHEN** a person presses another key, such as Tab, on a focused marker
- **THEN** nothing is activated and the key does what it usually does

### Requirement: Each marker has an accessible name
The accessible name of a marker SHALL give the contestant's full name, global score and rank, as the scoreboard shows them, with the score and rank words in the page language. It SHALL follow changes of the score and of the rank.

#### Scenario: The name says who and where
- **WHEN** a marker is shown
- **THEN** its accessible name has the contestant's full name, score and rank

#### Scenario: The name follows a score change
- **WHEN** the score of a selected contestant changes
- **THEN** the accessible name of the marker has the new score and rank

#### Scenario: The name follows a rank change
- **WHEN** another contestant's score moves a selected contestant to another rank
- **THEN** the accessible name of the marker has the new rank
