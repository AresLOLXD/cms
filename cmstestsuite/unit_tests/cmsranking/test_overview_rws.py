#!/usr/bin/env python3

# Copyright © 2026 Ares Ulises Juárez Martínez <aresulises8@hotmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""Tests for the overview chart of RWS (Overview.js).

The script runs under node against stubs of the DOM, jQuery, DataStore and
the animation clock; nothing here renders in a browser. The expected paths
and positions were read from the chart that Raphael drew for the same data,
before it was removed.

"""

import importlib.resources
import json
import re
import shutil
import subprocess
import unittest


STATIC = importlib.resources.files("cmsranking").joinpath("static")
OVERVIEW_JS = STATIC.joinpath("Overview.js")

# Runs argv[1] (the script) on the data and steps in argv[2] and prints the
# drawn elements and the attributes of the markers after Overview.init() and
# after every step.
HARNESS = r"""
const fs = require("fs");
const vm = require("vm");
const cfg = JSON.parse(process.argv[2]);

let now = 0, frameId = 0;
const frames = new Map();
const element = (tag) => ({
    tag, attrs: {}, children: [], style: {}, textContent: "", listeners: {},
    parent: null,
    setAttribute(name, value) { this.attrs[name] = String(value); },
    getAttribute(name) { return name in this.attrs ? this.attrs[name] : null; },
    appendChild(child) { child.parent = this; this.children.push(child); },
    remove() {
        this.parent.children.splice(this.parent.children.indexOf(this), 1);
    },
    addEventListener(name, fn) { this.listeners[name] = fn; },
    get firstChild() { return this.children[0]; },
    get lastChild() { return this.children[this.children.length - 1]; },
});
const host = element("div");
let width = cfg.width, height = cfg.height, resize, scrolled = [];
let prevented = 0;
const handlers = {};
const window = {};
const $ = (what) => what === window
    ? { resize(fn) { resize = fn; } }
    : { 0: host, width: () => width, height: () => height,
        mouseenter(fn) { handlers.enter = fn; },
        mouseleave(fn) { handlers.leave = fn; } };
$.each = (object, fn) => Object.keys(object).forEach((k) => fn(k, object[k]));
$.inArray = (value, array) => array.indexOf(value);
const events = () => ({ add(fn) { this.fn = fn; } });
const DataStore = {
    users: cfg.users,
    user_count: Object.keys(cfg.users).length,
    global_max_score: cfg.max_score,
    global_score_precision: 1,
    user_update: events(), score_events: events(), rank_events: events(),
    select_events: events(),
};
const rank = () => {
    const users = Object.values(cfg.users);
    for (const user of users) {
        user.rank = 1 + users.filter((o) => o.global > user.global).length;
    }
};
rank();
const context = {
    $, window, DataStore,
    document: { createElementNS: (ns, tag) => element(tag) },
    I18n: { t: (key) => key },
    Scoreboard: {
        scroll_into_view(key) { scrolled.push(key); },
        full_name: (user) => (user.f_name + " " + user.l_name).trim(),
    },
    performance: { now: () => now },
    requestAnimationFrame(fn) { frames.set(++frameId, fn); return frameId; },
    cancelAnimationFrame(id) { frames.delete(id); },
};
vm.createContext(context);
// The real rounding; the rest of DataStore.js needs more than these stubs.
vm.runInContext(fs.readFileSync(
    process.argv[1].replace(/Overview\.js$/, "DataStore.js"), "utf8",
).match(/^function round_to_str\([\s\S]*?^}/m)[0], context);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
const Overview = context.Overview;

const drawn = () => {
    const out = [];
    const walk = (node, opacity, cursor, click) => {
        opacity *= "opacity" in node.attrs ? Number(node.attrs.opacity) : 1;
        cursor = node.attrs.cursor || cursor;
        click = node.listeners.click || click;
        if (node.tag === "path" || node.tag === "text") {
            out.push({ tag: node.tag, attrs: { ...node.attrs }, opacity, cursor,
                       text: node.textContent });
        }
        node.children.forEach((c) => walk(c, opacity, cursor, click));
    };
    walk(host, 1, "auto", null);
    return out;
};
const clickables = () => host.children[0].children.filter(
    (c) => c.listeners.click);

const step = {
    frame(ms) {
        now += ms;
        const due = [...frames];
        for (const [id, fn] of due) {
            if (frames.delete(id)) fn(now);
        }
    },
    resize(w, h) { width = w; height = h; resize(); },
    hover() { handlers.enter(); },
    leave() { handlers.leave(); },
    score(id, value) {
        const user = cfg.users[id];
        const delta = value - user.global;
        user.global = value;
        const before = Object.entries(cfg.users).map(([k, u]) => [k, u.rank]);
        rank();
        // As in DataStore, the rank events come before the score handlers.
        for (const [k, old] of before) {
            const other = cfg.users[k];
            if (other.rank !== old) {
                DataStore.rank_events.fn(k, other, other.rank - old);
            }
        }
        DataStore.score_events.fn(id, user, "task", {}, delta);
    },
    select(id, color) {
        cfg.users[id].selected = color;
        DataStore.select_events.fn(id, color);
    },
    click(index) { clickables()[index].listeners.click(); },
    key(index, key) {
        clickables()[index].listeners.keydown(
            { key, preventDefault() { prevented += 1; } });
    },
};
const attributes = () => clickables().map((c) => ({ ...c.attrs }));

Overview.init();
const snapshots = [drawn()], buttons = [attributes()];
for (const [name, ...args] of cfg.steps) {
    step[name](...args);
    snapshots.push(drawn());
    buttons.push(attributes());
}
const classes = cfg.classes.map(
    ([score, max]) => Overview.get_score_class(score, max));
console.log(JSON.stringify({ snapshots, buttons, classes, scrolled, prevented,
                             pending: frames.size }));
"""


def users(selected=()):
    """Return the 60 users the chart of Raphael was recorded with."""
    result = {}
    for i in range(60):
        key = "u%02d" % i
        if i < 3:
            score = 300
        elif i < 10:
            score = 250
        elif i < 45:
            score = 240 - (i - 10) * 6
        else:
            score = 0
        result[key] = {
            "key": key, "f_name": "Name%02d" % i, "l_name": "Last%02d" % i,
            "team": "AGU" if i % 3 == 0 else None, "global": score,
            "selected": 0}
    for i, key in enumerate(selected):
        result[key]["selected"] = i % 8 + 1
    return result


EIGHT = ["u00", "u05", "u12", "u20", "u30", "u40", "u50", "u59"]
TIES = ["u%02d" % i for i in (*range(10), 45, 46, 47, 48)]
FORTY = ["u%02d" % i for i in (*range(30), *range(50, 60))]


def run_script(data, steps=(), width=220, height=606, max_score=300,
               classes=()):
    config = {
        "users": data, "steps": list(steps), "width": width,
        "height": height, "max_score": max_score, "classes": list(classes)}
    result = subprocess.run(
        ["node", "-e", HARNESS, str(OVERVIEW_JS), json.dumps(config)],
        capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def path(d):
    """Split path data into commands and numbers, ignoring the spacing."""
    return [t if t.isalpha() else round(float(t), 6)
            for t in re.findall(r"[A-Za-z]|-?\d+(?:\.\d+)?(?:e-?\d+)?", d)]


def paths(snapshot):
    return [e for e in snapshot if e["tag"] == "path"]


def texts(snapshot):
    return [e for e in snapshot if e["tag"] == "text"]


def markers(snapshot):
    """The marker paths: the ones that come after the histogram and axes."""
    return paths(snapshot)[4:]


def label_heights(snapshot):
    """The y of every marker label (the first two texts are the headers)."""
    return sorted(round(float(e["attrs"]["y"]), 6)
                  for e in texts(snapshot)[2:])


# The smoothed histogram of the 60 users, 220 x 606.
HISTOGRAM = (
    "M36.25,596C31.875,590,14.122222222222222,572,10,560C5.877777777777777,"
    "548,10.741666666666667,536,11.516666666666667,524C12.29166666666667,512,"
    "13.858333333333334,500,14.65,488C15.441666666666668,476,"
    "16.266666666666666,464,16.266666666666666,452C16.266666666666666,440,"
    "14.919444444444444,428,14.65,416C14.380555555555558,404,"
    "14.380555555555558,392,14.65,380C14.919444444444444,368,"
    "16.266666666666666,356,16.266666666666666,344C16.266666666666666,332,"
    "14.919444444444444,320,14.65,308C14.380555555555558,296,"
    "14.380555555555558,284,14.65,272C14.919444444444444,260,"
    "16.266666666666666,248,16.266666666666666,236C16.266666666666666,224,"
    "14.919444444444444,212,14.65,200C14.380555555555558,188,"
    "13.247222222222225,176,14.65,164C16.052777777777777,152,"
    "23.84166666666667,140,23.066666666666666,128C22.291666666666668,116,"
    "12.177777777777777,104,10,92C7.822222222222223,80,9.225,68,10,56C10.775,"
    "44,13.875,26,14.65,20")

EIGHT_MARKERS = [
    "M10,17.5C75,17.5,75,11,140,11H190L210,20L190,29H140C75,29,75,22.5,10,"
    "22.5A2.5,2.5,0,0,1,10,17.5Z",
    "M10,113.5C75,113.5,75,40.28813559322034,140,40.28813559322034H190L210,"
    "49.28813559322034L190,58.28813559322034H140C75,58.28813559322034,75,"
    "118.5,10,118.5A2.5,2.5,0,0,1,10,113.5Z",
    "M10,155.74C75,155.74,75,128.15254237288136,140,128.15254237288136H190"
    "L210,137.15254237288136L190,146.15254237288136H140C75,"
    "146.15254237288136,75,160.74,10,160.74A2.5,2.5,0,0,1,10,155.74Z",
    "M10,247.90000000000003C75,247.90000000000003,75,206.25423728813558,140,"
    "206.25423728813558H190L210,215.25423728813558L190,224.25423728813558H140"
    "C75,224.25423728813558,75,252.90000000000003,10,252.90000000000003A2.5,"
    "2.5,0,0,1,10,247.90000000000003Z",
    "M10,363.1C75,363.1,75,303.8813559322034,140,303.8813559322034H190L210,"
    "312.8813559322034L190,321.8813559322034H140C75,321.8813559322034,75,"
    "368.1,10,368.1A2.5,2.5,0,0,1,10,363.1Z",
    "M10,478.3C75,478.3,75,401.50847457627117,140,401.50847457627117H190L210,"
    "410.50847457627117L190,419.50847457627117H140C75,419.50847457627117,75,"
    "483.3,10,483.3A2.5,2.5,0,0,1,10,478.3Z",
    "M10,593.5C75,593.5,75,439.32203389830505,140,439.32203389830505H190L210,"
    "459.32203389830505L190,457.32203389830505H140C75,457.32203389830505,75,"
    "598.5,10,598.5A2.5,2.5,0,0,1,10,593.5Z",
    "M10,593.5C75,593.5,75,461.32203389830505,140,461.32203389830505H190L210,"
    "459.32203389830505L190,479.32203389830505H140C75,479.32203389830505,75,"
    "598.5,10,598.5A2.5,2.5,0,0,1,10,593.5Z",
]

TIES_HEIGHTS = [
    20, 42, 64, 86, 108, 130, 152, 174, 196, 218, 426.32203389830505,
    448.32203389830505, 470.32203389830505, 492.32203389830505]

# Forty labels do not fit: they are compressed from the top to the bottom.
FORTY_HEIGHTS = [20 + i * (595.9999999999998 - 20) / 39 for i in range(40)]


@unittest.skipIf(shutil.which("node") is None, "node is not installed")
class TestOverviewChart(unittest.TestCase):

    def test_histogram_axes_and_headers(self):
        first = run_script(users())["snapshots"][0]
        back, line, score_axis, rank_axis = paths(first)
        self.assertEqual(path(line["attrs"]["d"]), path(HISTOGRAM))
        self.assertEqual(path(back["attrs"]["d"]),
                         path(HISTOGRAM + "L10,20L10,596Z"))
        self.assertRegex(back["attrs"]["fill"], r"^url\(#.+\)$")
        self.assertRegex(rank_axis["attrs"]["stroke"], r"^url\(#.+\)$")
        self.assertEqual(
            path(score_axis["attrs"]["d"]),
            path("M10,20L10,596M6,164L14,164M6,308L14,308M6,452L14,452"))
        self.assertEqual(
            path(rank_axis["attrs"]["d"]),
            path("M210,20L210,596M206,20L214,20M206,596L214,596"))
        self.assertEqual(
            [(e["text"], float(e["attrs"]["x"]), float(e["attrs"]["y"]),
              e["attrs"]["text-anchor"], e["opacity"]) for e in texts(first)],
            [("col.score", 4, 10, "start", 0), ("col.rank", 216, 10, "end", 0)])

    def test_markers(self):
        first = run_script(users(EIGHT))["snapshots"][0]
        self.assertEqual(sorted(path(e["attrs"]["d"]) for e in markers(first)),
                         sorted(path(d) for d in EIGHT_MARKERS))
        for marker in markers(first):
            self.assertEqual(marker["cursor"], "pointer")
        labels = texts(first)[2:]
        self.assertEqual({float(e["attrs"]["x"]) for e in labels}, {186})
        self.assertIn("AGU-NL", [e["text"] for e in labels])
        self.assertIn("NL", [e["text"] for e in labels])

    def test_names_are_text_and_never_markup(self):
        data = users(["u01"])
        data["u01"].update(f_name="<img", l_name="&x")
        first = run_script(data)["snapshots"][0]
        self.assertEqual(texts(first)[2]["text"], "<&")

    def test_a_click_on_a_marker_scrolls_to_the_user(self):
        out = run_script(users(["u12"]), steps=[["click", 0]])
        self.assertEqual(out["scrolled"], ["u12"])

    def test_a_marker_takes_keyboard_focus(self):
        # Scenario: A marker takes keyboard focus
        buttons = run_script(users(EIGHT))["buttons"][0]
        self.assertEqual([(b.get("tabindex"), b.get("role")) for b in buttons],
                         [("0", "button")] * 8)

    def test_enter_activates_a_marker(self):
        # Scenario: Enter activates a marker
        out = run_script(users(["u12"]), steps=[["key", 0, "Enter"]])
        self.assertEqual(out["scrolled"], ["u12"])

    def test_space_activates_a_marker(self):
        # Scenario: Space activates a marker
        out = run_script(users(["u12"]), steps=[["key", 0, " "]])
        self.assertEqual(out["scrolled"], ["u12"])
        self.assertEqual(out["prevented"], 1)

    def test_other_keys_are_left_alone(self):
        # Scenario: Other keys are left alone
        out = run_script(users(["u12"]), steps=[
            ["key", 0, "Tab"], ["key", 0, "a"]])
        self.assertEqual(out["scrolled"], [])
        self.assertEqual(out["prevented"], 0)

    def test_the_name_of_a_marker(self):
        # Scenario: The name says who and where
        buttons = run_script(users(["u12"]))["buttons"][0]
        self.assertEqual(buttons[0].get("aria-label"),
                         "Name12 Last12, col.score 228, col.rank 13")

    def test_the_name_follows_a_score_change(self):
        # Scenario: The name follows a score change
        out = run_script(users(["u12"]), steps=[["score", "u12", 260]])
        self.assertEqual(out["buttons"][-1][0].get("aria-label"),
                         "Name12 Last12, col.score 260, col.rank 4")

    def test_the_name_follows_a_rank_change(self):
        # Scenario: The name follows a rank change
        out = run_script(users(["u12"]), steps=[["score", "u40", 260]])
        self.assertEqual(out["buttons"][-1][0].get("aria-label"),
                         "Name12 Last12, col.score 228, col.rank 14")

    def test_score_classes(self):
        cases = [(-1, 300), (0, 300), (0.5, 300), (19.99, 300), (20, 300),
                 (299, 300), (300, 300), (301, 300), (0, 0), (5, 0)]
        self.assertEqual(run_script(users(), classes=cases)["classes"],
                         [0, 0, 1, 1, 2, 15, 16, 16, 0, 16])

    def test_clusters_of_ties(self):
        first = run_script(users(TIES))["snapshots"][0]
        self.assertEqual(label_heights(first),
                         [round(y, 6) for y in TIES_HEIGHTS])

    def test_forty_labels_are_compressed(self):
        first = run_script(users(FORTY))["snapshots"][0]
        self.assertEqual(label_heights(first),
                         [round(y, 6) for y in FORTY_HEIGHTS])

    def test_no_users_or_no_scores(self):
        nobody = run_script({}, max_score=0,
                            steps=[["resize", 300, 180], ["frame", 16]])
        no_score = {k: dict(v, **{"global": 0})
                    for k, v in users(EIGHT).items()}
        for out in (nobody, run_script(no_score, max_score=0)):
            for snapshot in out["snapshots"]:
                for drawn in snapshot:
                    self.assertNotRegex(json.dumps(drawn), "NaN|Infinity")
                    if drawn["tag"] == "path":
                        self.assertEqual(drawn["attrs"]["d"][0], "M")

    def test_a_score_change_while_a_tween_runs(self):
        out = run_script(users(["u40"]), steps=[
            ["score", "u40", 260], ["frame", 0], ["frame", 500],
            ["score", "u40", 300], ["frame", 0], ["frame", 500],
            ["frame", 500]])
        heights = [float(texts(s)[2]["attrs"]["y"]) for s in out["snapshots"]]
        at_start, _, _, half_way, interrupted, restarted, _, end = heights
        # Half way, the label is between the old and the new position.
        self.assertLess(half_way, at_start)
        # The second change does not move it by itself: the new tween starts
        # from where the first one was.
        self.assertEqual(interrupted, half_way)
        self.assertEqual(restarted, half_way)
        self.assertLess(end, half_way)
        final = run_script(dict(users(["u40"]), u40=dict(
            users(["u40"])["u40"], **{"global": 300})))["snapshots"][0]
        self.assertEqual(path(markers(out["snapshots"][-1])[0]["attrs"]["d"]),
                         path(markers(final)[0]["attrs"]["d"]))
        self.assertEqual(out["pending"], 0)

    def test_fades(self):
        out = run_script(users(["u12"]), steps=[
            ["hover"], ["frame", 500], ["leave"], ["frame", 500],
            ["frame", 500],
            ["select", "u20", 2], ["frame", 500], ["frame", 500],
            ["select", "u12", 0], ["frame", 500], ["frame", 500]])
        snapshots = out["snapshots"]
        header = [texts(s)[0]["opacity"] for s in snapshots]
        # Interrupting a fade starts again from the opacity it had.
        self.assertEqual(header[:6], [0, 0, 0.5, 0.5, 0.25, 0])
        fading_in = [markers(s)[1]["opacity"] for s in snapshots[6:9]]
        self.assertEqual(fading_in, [0, 0.5, 1])
        self.assertEqual([len(markers(s)) for s in snapshots[9:]], [2, 2, 1])
        self.assertEqual(markers(snapshots[10])[0]["opacity"], 0.5)

    def test_resize_moves_the_axis_the_headers_and_the_labels(self):
        out = run_script(users(["u12"]), steps=[
            ["score", "u12", 300], ["frame", 0], ["frame", 500],
            ["resize", 360, 180], ["frame", 16]])
        for snapshot in out["snapshots"][-2:]:
            self.assertIn("M350,20", snapshot[3]["attrs"]["d"].replace(" ", ""))
            self.assertEqual(float(texts(snapshot)[1]["attrs"]["x"]), 356)
            self.assertEqual(float(texts(snapshot)[2]["attrs"]["x"]), 326)
            self.assertEqual(path(markers(snapshot)[0]["attrs"]["d"])[-3:-1],
                             [10, 17.5])
        # The resize ends the running tween instead of being overwritten.
        self.assertEqual(out["pending"], 0)


if __name__ == "__main__":
    unittest.main()
