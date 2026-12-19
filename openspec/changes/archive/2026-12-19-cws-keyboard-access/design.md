# Design

## Context

The contest pages are Jinja templates with jQuery scripts and Bootstrap 5. A submission row is rewritten by the status poll until its submission is scored.

## Goals / Non-Goals

**Goals:** the three points of #95.

**Non-Goals:** other accessibility work, and any change to the HTML of the score types (`cms/grading/scoretypes`), which AWS shows too.

## Decisions

- Real `<button type="button">` elements styled with `btn btn-link p-0`, not links with a fake `href` or `tabindex` on the old `<a>`: focus, Enter and Space come with the element.
- Bootstrap returns the focus only for its own `data-bs-toggle` triggers, and these dialogs are opened by script: the script does it on `hidden.bs.modal`. It finds the button again by the row, because a poll may have replaced it while the dialog was open.
- The poll puts the focus back on the new button when the old one had it.
- The subtask headings get `role`, `tabindex`, `aria-expanded` and the key handler from the CWS script after the details load.
- The language list gets `aria-label`, not a visible label: the layout does not change.

## Risks / Trade-offs

- A screen reader may announce the button again when a poll replaces it -> only while the submission is being judged, and only when it has the focus.
- The score type classes (`.subtask`, `.subtask-head`) are a contract the script relies on, as it already did for the click.
