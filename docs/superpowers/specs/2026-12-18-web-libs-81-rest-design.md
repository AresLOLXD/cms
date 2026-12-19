# #81, remaining libraries: consolidated design

Status: approved by the owner with option D1 (highlight.js), unlimited-spend mode. Sources: four
read-only specialist studies (ESLint, jQuery, Raphael, Prism) and an
architecture tie-break, checked against main 63312dcb. Versions confirmed on
the npm registry on 2026-12-18.

## Intent
Current, maintained libraries in the fork, and a lint step that really checks
the project's own scripts. Closes #81.

## Lane A: ESLint 10 (merges first)
- New: `package.json` (private, `eslint` 10.17.0, `@eslint/js` 10.0.1,
  `globals` 17.15.0, script `lint`), `package-lock.json`, `eslint.config.mjs`,
  `eslint-suppressions.json`. Deleted: `.eslintrc.json`, `.eslintignore`.
- Scope: own scripts under `cms/server/**/static` and `cmsranking/static`;
  vendored files ignored; cross-script globals declared in the config.
- Formatting rules dropped (`.editorconfig` covers them).
- Fix only the four missing `var` (DataStore.js, UserDetail.js,
  HistoryStore.js). Baseline the rest with bulk suppressions, once
  (`--suppress-all` only here; later lanes only prune).
- CI: a separate `lint` job in `main.yml` (setup-node 22, `npm ci`,
  `npm run lint`), about 40 s.
- Also: `node_modules/` in `.gitignore` and `.dockerignore`; the lint lines of
  `CLAUDE.md` and `openspec/config.yaml`.
- Verify: lint green; a new `==` turns it red.

## Lane B: jQuery 4.1.0 (full build)
- First commit, still on 3.7.1: `.sort()` on a jQuery object in
  `aws_utils.js` (the rank numbers depend on it), `$.isArray` in the AWS
  overview, `$.now` in `cws_utils.js` and `TimeView.js`, `.delegate` in the
  AWS base template; a node test of the table sort.
- Second commit: swap both vendored copies, rename the shared file, update both
  `base.html` tags, `vendored_libs_test.py`, `theme_cws_test.py`,
  `debian/copyright`.
- Verify: both unit groups; browser pass of AWS, CWS and RWS, no console error.

## Lane C: Raphael to native SVG
- Rewrite `cmsranking/static/Overview.js` keeping geometry, gradient, tweens
  and fades; delete `raphael.js`.
- Add `?v=2` to the changed script tags in `Ranking.html`: `Overview.js` is
  cached 12 h and a stale copy without Raphael would blank the scoreboard.
- Not included: keyboard access to the markers (a new feature; follow-up issue).
- Verify: SVG path data before and after, a node test of the curve conversion,
  screenshots, a live score update.

## Lane D: syntax highlighting (AWS only)
Two options; the owner picks.
- D1, highlight.js 11.13.0 (the Prism study): one vendored file plus Pascal and
  Haskell, our own small stylesheet on the `--code-*` variables, our own line
  number gutter and diff colouring (comment continuation lines lose their
  colour in diffs). Removes a library whose 1.x line only takes security fixes.
- D2, rebuild Prism 1.30.0 with Pascal and map `.pas` (the tie-break): one file
  and one line, no new code, but stays on the frozen line.
- Either way Pascal gets highlighted, a visible change: OpenSpec for D1;
  D2 can skip it if the owner says so.

## Order
A merges first. Then B, C and D in parallel, one worktree and branch each,
private test database in `cms-test-pg19`. Merge order D, B, C (C resolves the
`debian/copyright` hunk by hand). After each merge, prune the suppressions.
Every lane: specialist implementer, fresh reviewer, final review.

## Not built
Formatting with `@stylistic`, linting of inline template scripts, fixing the
old loose equalities, jQuery slim or Migrate, rewriting jQuery to plain DOM,
the Chart.js 4.6.3 patch bump, a code editor (#90 is separate).

## Downloads this needs
npm: `eslint`, `@eslint/js`, `globals` and their dependencies; `jquery@4.1.0`;
`highlight.js@11.13.0` (D1) or `prismjs@1.30.0` (D2). Python: one virtual
environment per worktree with the project's packages (from the uv cache when
they are there).

## Risks
The public ranking rewrite (C) is the riskiest part. The suppressions file can
conflict between lanes. jQuery 4 removals were listed from reading the code;
they are confirmed only by the browser pass. No push in this work.
