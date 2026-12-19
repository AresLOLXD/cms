# Proposal

## Why

Parts of the contest pages cannot be used without a pointer: "details" of submissions and user tests are links without `href`, the subtask headings of the submission details only answer a click, and the language lists have no accessible name (#95).

## What Changes

- "details", and the loading image of a submission that is still being judged, are buttons: they can be reached with Tab and activated with Enter or Space.
- Closing a details dialog puts the focus back on the "details" that opened it, and an update of a submission row does not take the focus away.
- The subtask headings can be focused, expand and collapse with Enter and Space, and say whether they are expanded.
- The language lists of the submit and test forms are named "Programming language", a new translatable string (Spanish and Spanish of Chile).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `cws-page-behavior`: keyboard use of details and subtask headings, and the name of the language list.

## Impact

CWS only: `templates/macro/submission.html`, `user_test_row.html`, `task_submissions.html`, `test_interface.html`, `handlers/taskusertest.py` (the status text of a polled user test), `static/cws_style.css`, and the `cms` catalog (`cms.pot`, `es`, `es_CL`; the compiled `.mo` files are not tracked). The HTML of the score types is not changed, since AWS shows it too. No database or API shape change.
