# Spec Delta

## MODIFIED Requirements

### Requirement: The theme follows the system unless the user chooses
Each of CWS, AWS and RWS SHALL show its pages in a light or a dark theme. With no saved choice, a page SHALL use the theme the browser reports through the system color-scheme preference; when the browser reports none, it SHALL use the light theme. With scripts disabled, CWS pages SHALL use the light theme.

#### Scenario: System prefers dark
- **WHEN** a person with no saved choice opens a page and the system prefers dark
- **THEN** the page is shown in the dark theme

#### Scenario: System prefers light or nothing
- **WHEN** a person with no saved choice opens a page and the system prefers light or reports no preference
- **THEN** the page is shown in the light theme

#### Scenario: The system preference changes while a page is open
- **WHEN** a person with no saved choice has a page open and the system preference changes
- **THEN** the page changes to that theme without a reload

#### Scenario: CWS without scripts
- **WHEN** a CWS page is opened with scripts disabled and the system prefers dark
- **THEN** the whole page is shown in the light theme, with no mix of light and dark parts
