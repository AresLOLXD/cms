# Spec Delta

## ADDED Requirements

### Requirement: cmsWatchdog still sees lock waits under the bound
cmsWatchdog SHALL hold a restart for a database lock wait (H3), and name its
blockers, when a CMS session's statement is older than 15 seconds and waits
for a lock. That age SHALL stay at least one watchdog cycle below the 30 second
lock bound, so that a wait which lasts until the bound is seen by a cycle.

#### Scenario: A lock wait older than 15 seconds holds the restart
- **GIVEN** a CMS program whose checks would make the watchdog restart it
- **WHEN** the database snapshot shows a CMS session whose statement is 20 seconds old and waits for a lock
- **THEN** the watchdog does not restart the program
- **AND** the alert names the waiting session and its blocker

#### Scenario: A younger lock wait holds nothing
- **GIVEN** the same program
- **WHEN** the only lock wait in the snapshot belongs to a statement 15 seconds old or younger
- **THEN** H3 does not apply

#### Scenario: The hold age leaves one cycle before the lock bound
- **WHEN** the watchdog's H3 age, its cycle length and the lock bound are compared
- **THEN** the H3 age plus one cycle is not more than the lock bound
