## 1. Details buttons

- [x] 1.1 "details" and the pending image are buttons in the templates, the status poll, the user test status handler and the stylesheet; tests for the markup of the rows and of a polled row
- [x] 1.2 Focus returns to the button when the dialog closes and stays on it when the row is updated; script tests

## 2. Subtask headings and language list

- [x] 2.1 Headings get button semantics, `aria-expanded` and Enter/Space after the details load; script test
- [x] 2.2 Language lists get the "Programming language" name; `cms.pot`, `es` and `es_CL` catalogs; tests

## 3. Verify

- [x] 3.1 `openspec validate cws-keyboard-access --strict`, the CWS and locale tests, `npm run lint`, the Scenario to test check, and a keyboard pass in the browser
