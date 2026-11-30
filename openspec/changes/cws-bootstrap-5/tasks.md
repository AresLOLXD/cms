# Tasks

All groups ship together: the branch merges only when group 5 is done.

## 1. Theme script

- [x] 1.1 Make `theme.js` set `data-bs-theme` and follow system changes (design decision 3), keeping the RWS copy identical; verify with `static_theme_js_test.py`, covering both color-theme scenarios about the system preference, and with the AWS and RWS theme tests

## 2. Libraries and page frame

- [x] 2.1 Take "before" screenshots of every CWS page, in both themes, wide and 375 px, to compare against in later groups; verify the files exist and show the Bootstrap 2 pages
- [x] 2.2 Vendor Bootstrap 5.3.9, remove Bootstrap 2, its sprites, `cws_dark.css` and jQuery Migrate, and update packaging and license entries; verify with `vendored_libs_test.py` and `git grep` for the removed file names
- [x] 2.3 Move the page frame (base, navbar, side menu, grid, log in page, contest list, error page, corner menu) to Bootstrap 5; verify the scenarios "The current page is marked", "A failed log in" and "A phone" with template tests, and the controls-menu tests
- [x] 2.4 Prune `cws_style.css` to the CMS rules and tokens (decision 4) and replace the overlay tests; verify "CWS without scripts" and the token and contrast tests

## 3. Submissions and testing

- [x] 3.1 Submissions page and macro (score summary, submit forms, list, score colors, download menu, token buttons); verify "A submission with several files" and "Scores in a striped, hovered table"
- [x] 3.2 Detail dialogs and subtask results with CSS arrows; verify the three detail dialog scenarios and "Expanding a subtask"
- [x] 3.3 Testing page (tabs, forms, test list, its download menu and dialog); verify "Changing tab" and "Opening user test details"

## 4. Other pages and notices

- [ ] 4.1 Notices created by the script, with their kinds and close button; verify the "Notices can be dismissed" scenarios with a node test of `cws_utils.js`
- [ ] 4.2 Registration page (choice between the two uses, field errors); verify "Join with an existing user" and "A field the server refuses"
- [ ] 4.3 Overview, communication and documentation pages and the remaining templates; verify with template tests and compare with the screenshots of 2.1

## 5. Whole change

- [ ] 5.1 Add the guard test that fails when a CWS template or script still uses a Bootstrap 2 class or data attribute; verify it passes, and fails when one is added
- [ ] 5.2 Browser pass over every page and every scenario, in light and dark, wide and 375 px, with screenshots and no console error; check the contrast of the Bootstrap colors in use; open one AWS and one RWS page in both themes
- [ ] 5.3 Check the fork manual under `docs/` for statements or screenshots about the old CWS look and fix them, with the translations; verify the docs build or state why nothing changed
- [ ] 5.4 Verify: `openspec validate cws-bootstrap-5 --strict`, both unit test groups, `pyflakes`, eslint on `cms/server/contest/static`, a check that every Scenario has a test, and `graphify update .`

## Workflow follow-up

- Archive the change after verify passes, in its own commit, merged with the code.
