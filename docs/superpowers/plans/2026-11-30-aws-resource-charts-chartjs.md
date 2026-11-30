# AWS Resource Charts on Chart.js Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace jqPlot with Chart.js 4.6.2 on the AWS resources page and turn the swap chart into a check.

**Architecture:** Vendor the UMD build in `cms/server/admin/static/`, load it only from `resources.html` through a new `libraries` block of `base.html`, and build three `Chart` objects per machine in the page script. The script is already tested under `node` against stubs.

**Tech Stack:** Jinja2, Chart.js 4.6.2, jQuery 3.7.1, Babel catalogs, `unittest`/pytest, node.

**Spec:** `docs/superpowers/specs/2026-11-30-aws-resource-charts-chartjs-design.md`

## Global Constraints

- Chart.js exactly 4.6.2, MIT, vendored; no CDN and no other new dependency (no date adapter).
- Stacked filled areas, no point markers, no animation, no tooltips, legend on the right that hides a series on click.
- Window: the last 10 minutes, `HH:MM` in the browser's local time; update every 10 s (unchanged).
- Same y ranges and tick steps as today, except the swap top, which is `swap_total`.
- `swap_total` 0: no swap chart, the text "No active swap" (es: "Sin swap activa").
- The chart panel stays light in both themes; each panel stays 500px by 9.75em.
- No jqPlot file or reference is left outside `docs/superpowers/` and `openspec/changes/archive/`.
- The services table and its JavaScript do not change.
- Never `uv run` in the repo root and do not create `.venv` there. Use only the `cms-test-pg19` container (127.0.0.1:55440) with a database of your own, dropped at the end; start no other database server. Connect to no remote server of the operator.

## Review Focus

1. The second poll must update the three charts, not build new ones (Chart.js throws "Canvas is already in use"). Test: `test_a_second_poll_updates_the_same_charts`.
2. A first poll that fails or returns no samples, then a good one: the charts appear. Test: `test_charts_appear_after_a_failed_first_poll`.
3. A page left open for hours must not keep old points. Test: `test_points_older_than_the_window_are_dropped`.
4. A machine with less than 100 MB of swap still gets an axis from 0 to its total. Test: `test_a_small_swap_still_has_a_scale`.
5. Collapsing a machine section and opening it again, and hiding a series: the stacked areas stay right. Manual, in the browser step.

---

### Task 1: Chart.js on the resources page

**Files:**
- Create: `cms/server/admin/static/chart.umd.min.js`
- Create: `cmstestsuite/unit_tests/server/admin/resources_charts_test.py` (new file header with the copyright line of the other fork tests)
- Modify: `cms/server/admin/templates/resources.html`, `cms/server/admin/templates/base.html:13-16`, `cms/server/admin/static/aws_style.css` (chart comment near line 968, "HACKS" block near line 1020)
- Modify: `cms/locale/aws.pot`, `cms/locale/es/LC_MESSAGES/aws.po`
- Modify: `cmstestsuite/unit_tests/server/vendored_libs_test.py`, `cmstestsuite/unit_tests/server/admin/translated_system_test.py` (HARNESS, `RESOURCES_SCENARIO`, `TestSystemPages`)
- Delete: the four jqPlot files in `cms/server/admin/static/jq/`

**Interfaces:**
- `base.html`: an empty `{% block libraries %}{% endblock libraries %}` in `<head>` where the jqPlot tags are, before the inline script. `resources.html` fills it with `static_url("static", "chart.umd.min.js")`.
- `resources.html` markup: each of `cpu_{{ i }}`, `memory_{{ i }}`, `swap_{{ i }}` stays `<div id="..." class="chart_panel" ...>` (attribute order unchanged, `theme_aws_test.py` matches it), now `position: relative` with one `<canvas>` child. After the swap div: `<p id="no_swap_{{ i }}" hidden>{% trans %}No active swap{% endtrans %}</p>`.
- Script: `getter.cpu_graph`, `getter.memory_graph`, `getter.swap_graph` are `Chart` instances made with `new Chart(canvas, config)`, once; `swap_graph` is `null` when `swap_total` is 0. Data is `chart.data.datasets[k] = {label, data: [{x: ms, y}]}`; redraw with `chart.update()`. `format_chart_time(ms) -> "HH:MM"` is a top-level function. Swap visibility: `$("#swap_" + shard).prop("hidden", none)` and `$("#no_swap_" + shard).prop("hidden", !none)`, where `none = swap_total == 0`, set on the first good response.
- Chart config values: `type: "line"`; every dataset `fill: "stack"`; `scales.y.stacked: true`, `min: 0`, `max`, and `afterBuildTicks(axis)` that sets `axis.ticks` to `[{value}, ...]`; `scales.x.type: "linear"`, `min`/`max` in ms, updated on every poll, with today's tick positions (window start, each full minute, last sample) and `format_chart_time` as label; `elements.point.radius: 0`; `animation: false`; `plugins.tooltip.enabled: false`; `plugins.legend.position: "right"`; `responsive: true`, `maintainAspectRatio: false`. Leave the colors to the built-in plugin of Chart.js.
- On every poll, remove from each dataset the points with `x < min`.
- Delete the unused `tmp` loop at `resources.html:123-125` (it only builds jqPlot data).

- [ ] **Step 1: Prepare the environment**

```bash
V=$CLAUDE_JOB_DIR/tmp/venv
uv venv -q --python 3.12 $V
uv pip install -q --python $V/bin/python -c constraints.txt -e ".[devel]"
```

`CMS_CONFIG` is a copy of `config/cms.sample.toml` in `$CLAUDE_JOB_DIR/tmp` whose database URL points at your own database in `cms-test-pg19`. `git status` must show no new untracked file from the install.

- [ ] **Step 2: Write the failing tests**

In `translated_system_test.py`, replace the `jqplot` stub in `HARNESS` with a recording `Chart` stub, and give `box` a `prop`:

```js
Chart: class {
    constructor(canvas, config) {
        Object.assign(this, config);
        this.updates = 0;
        this.number = ++recorded.charts;
    }
    update() { this.updates++; }
},
// recorded starts as {charts: 0}
prop: (name, value) => { recorded[key + "." + name] = value; },
```

`RESOURCES_SCENARIO` reads labels from `getter.<name>_graph.data.datasets`. `TestSystemPages` also expects `"Sin swap activa"` in the Spanish resources page.

In `resources_charts_test.py`, reuse `run_page` (skip without node). Samples use `num_cpu` 2 and `ram_total` 1000 at `t` seconds. Tests and their assertions:

| Test | Input | Asserts |
|---|---|---|
| `test_the_axes_keep_their_ranges_and_steps` | `swap_total` 500, `t`=1000 | cpu max 200, ticks 0..200 step 25; memory max 1000, ticks `[0,128,256,384,512,640,768,896,1000]`; swap max 500, ticks `[0,64,128,192,256,320,384,500]`; x min 400000, max 1000000 |
| `test_the_areas_are_stacked_and_static` | same | the Chart config values of Interfaces: `fill`, `stacked`, point radius, `animation`, tooltip, legend position |
| `test_the_times_are_local_hours_and_minutes` | `format_chart_time(ms)` | equals the zero-padded `getHours():getMinutes()` of `new Date(ms)` for one `ms` with single-digit minutes |
| `test_without_swap_a_text_replaces_the_chart` | `swap_total` 0 | `swap_graph` null, `charts` 2, `#swap_0.hidden` true, `#no_swap_0.hidden` false |
| `test_with_swap_the_chart_is_shown` | `swap_total` 500 | `charts` 3, `#swap_0.hidden` false, `#no_swap_0.hidden` true |
| `test_a_second_poll_updates_the_same_charts` | two polls, `t`=1000 then 1005 | `charts` 3, each `number` unchanged, each `updates` 2, two points per dataset |
| `test_charts_appear_after_a_failed_first_poll` | `{status: "fail"}`, then `{status: "ok", data: []}`, then a sample | `charts` 3 |
| `test_points_older_than_the_window_are_dropped` | `t`=1000 then 2000 | one point per dataset, with `x` 2000000 |
| `test_a_small_swap_still_has_a_scale` | `swap_total` 50 | swap min 0, max 50, ticks `[50]` (as today) |

Each docstring or comment names the design goal it covers.

In `vendored_libs_test.py`, replace the three jqPlot entries with `"cms/server/admin/static/chart.umd.min.js": ("4.6.2", "MIT", "Chart.js v4.6.2")` and remove jqPlot from the `shortcut:` comment (the Bootstrap half stays).

- [ ] **Step 3: Run the tests and see them fail**

Run: `CMS_CONFIG=... $V/bin/pytest cmstestsuite/unit_tests/server/vendored_libs_test.py cmstestsuite/unit_tests/server/admin -q`
Expected: FAIL in the new tests, in `test_versions` (file missing) and in the resources tests of `translated_system_test.py`; no import error.

- [ ] **Step 4: Vendor Chart.js**

Download `https://registry.npmjs.org/chart.js/-/chart.js-4.6.2.tgz` into a new empty directory under `$CLAUDE_JOB_DIR/tmp`, check it against `dist.integrity` of `https://registry.npmjs.org/chart.js/4.6.2`, extract only `package/dist/chart.umd.min.js` and copy it unchanged. Its header reads `Chart.js v4.6.2`. `setup.py` already packages `admin/static/*.*`.

- [ ] **Step 5: Port the page**

Apply Interfaces to `resources.html` and `base.html`, delete the jqPlot files, the CSS hack, and the mention of jqPlot in the `.chart_panel` comment.

- [ ] **Step 6: Update the catalogs**

```bash
$V/bin/python setup.py extract_messages -F babel_mapping_aws.cfg -o cms/locale/aws.pot
$V/bin/python setup.py update_catalog -D aws -i cms/locale/aws.pot -l es --no-fuzzy-matching --ignore-obsolete=1
```

Set the `msgstr` of "No active swap" to "Sin swap activa". The diff of both catalogs holds only this message and the header lines the tool rewrites.

- [ ] **Step 7: Run the tests and the checks**

Run the command of Step 3: all pass. `uvx -q pyflakes cmstestsuite/unit_tests/server`: no output. `git grep -in jqplot -- ':!docs/superpowers' ':!openspec/changes/archive' ':!graphify-out'`: no output. Then both unit test groups exactly as `docker/_cms-test-internal.sh` splits them, one pytest process at a time: pass (`schema_diff_test` is known to fail locally on the `pg_dump` version).

- [ ] **Step 8: Commit**

```bash
git add -A cms cmstestsuite
git commit -m "feat(aws): draw the resource charts with Chart.js and show when swap is off (#81)"
```

- [ ] **Step 9: Browser smoke test**

With your own database, run LogService, ResourceService and AdminWebServer locally, create an admin with `cmsAddAdmin`, and open the resources page with Playwright's Chromium and `puppeteer-core` (the chrome-devtools MCP finds no browser here). Take screenshots in light and dark and look at them.

Expected: charts draw and keep updating over at least two polls; no console error (a missing source map notice is fine); clicking a legend entry hides the series and the stack stays right; collapsing and reopening the machine keeps the charts; the Spanish and English texts fit. See both swap cases: whatever the machine has, plus the other one by intercepting the RPC response in the browser and changing `swap_total` and `swap_used`. Stop the services and drop your database.

- [ ] **Step 10: Update the graph and commit**

Run: `graphify update .`; commit `graphify-out/` if it changed (`chore: update the knowledge graph`). Any fix from Step 9 gets its own commit with its test.
