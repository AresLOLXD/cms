# Follow-ups of #81 (#91 to #98 and noted items): consolidated design

Status: approved by the owner, unlimited-spend mode; one push at the end. Sources: two
read-only specialist studies against main f5228e4d. Every item below was
confirmed to still exist.

## Lane 1: ranking data bug (first: it breaks the public scoreboard)
Deleting any user throws in `DataStore.delete_user` (the entry is removed
before the listeners read it). jQuery's callback list stays "firing" after the
throw, so later deletions never reach the scoreboard until a reload. Fix:
deselect while the user still exists, ignore unknown keys, renumber
`user_list` in `Scoreboard.delete_user`, delete the dead listener. Node test
deleting two users. Files: `DataStore.js`, `Scoreboard.js`.

## Lane 2: ranking caching
Every ranking static file, the page included, is cached 12 h without
revalidation, so a new page can run old scripts. Fix: `cache_timeout=0` in
`SharedDataMiddleware` (ETags stay, so the answer is 304) and `no-cache` on
the root page. Hidden and frozen responses keep `no-store`. Cost: about 16
conditional requests per page load. Files: `RankingWebServer.py`,
`visibility.py` (comment), `test_visibility.py`.

## Lane 3: chart markers with the keyboard (#98)
`tabindex`, `role="button"`, Enter and Space, and an `aria-label` with name,
score and rank, updated on changes. No new strings. OpenSpec change. Files:
`Overview.js`, `test_overview_rws.py`.

## Lane 4: CWS registration (#92, #93, and the submit handler)
- The user name pattern is escaped so the browser accepts it, and applies only
  to new users, as on the server. The 6-character minimum of the password also
  applies only to new users (it blocks joining with a shorter password).
- Any other failed request shows the existing string "An error occured while
  the server was handling your request."; one request at a time.
- `preventDefault()` moves to the first line of the submit handler.
Files: `register.html`, `pages_cws_test.py`.

## Lane 5: CWS contest pages (#91, #94, #95, #96), in that order
- #91: storage reads and writes are guarded.
- #94: Reset re-enables the languages (testing and submissions pages); ids get
  the task id.
- #95 (OpenSpec): "details" and subtask headings work with the keyboard; the
  language list gets a label. **One new translatable string**, "Programming
  language" (cms.pot, es, es_CL).
- #96: only the notice layer (no `:has`), the guard test's missing classes and
  the subtask arrow.

## Lane 6: AWS viewer and U+2028
Checked in Chromium: the line numbers do not drift. But highlight.js ends a
`//` comment at U+2028 or U+2029 and colours the rest of the line as code,
which Prism did not. Replace both with U+FFFD in what is shown; Copy keeps the
original. Files: `aws_utils.js`, `code_viewer_test.py`.

## Closed without change
#97 (visual points): the side menu first is what the spec asks, the grey
buttons are standard Bootstrap, the navbar height matters only on phones.

## Order
All lanes touch different files and run in parallel, one worktree and branch
each, private database in `cms-test-pg19`; specialist implementer, fresh
reviewer. Lane 4 and lane 5 share only separate sections of one test file.
Merge into local main; no push without permission.

## Not built
A storage fallback in cookies, per-status error messages, hashed asset names, a
collapsible side menu, hover colour and cosmetic leftovers of #96, marker
ordering by rank.

## Downloads
None: the lint dependencies are already locked and cached. The host image no
longer ships libpq; tests use a copy taken from the `cms-test-pg19` container
in a temporary directory (`LD_LIBRARY_PATH`), nothing is installed.
