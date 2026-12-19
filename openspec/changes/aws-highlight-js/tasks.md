## 1. Library and viewer

- [x] 1.1 Vendor highlight.js 11.13.0 with Pascal and Haskell, its license in `debian/copyright`, and its stylesheet on the theme variables; update the vendored-library, theme and translation tests
- [x] 1.2 File viewer: highlight by extension, line numbers, copy, plain text for unknown extensions; tests for those scenarios
- [x] 1.3 Diff view: highlighted lines with added and removed marks; tests for the diff and the HTML-as-text scenarios
- [x] 1.4 Remove Prism and its references, including the lint configuration's vendored list

## 2. Verify

- [ ] 2.1 `openspec validate aws-highlight-js --strict`, both unit test groups, `pyflakes`, `npm run lint`, the Scenario to test check, and a browser pass of the viewer and the diff in light and dark
