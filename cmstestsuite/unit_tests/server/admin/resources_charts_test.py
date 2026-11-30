#!/usr/bin/env python3

# Contest Management System - http://cms-dev.github.io/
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

"""Tests for the charts of the resources page of AWS.

The script of the page runs under node against the stubs of
translated_system_test; the Chart stub keeps the configuration the page
gives to Chart.js. Nothing here draws a chart.

"""

import shutil
import unittest

from cmstestsuite.unit_tests.server.admin.translated_system_test import \
    run_page


# What every scenario starts with: a getter of the shard 0, a way to give
# it a response and the values an axis puts its ticks at.
PRELUDE = r"""
var getter = new RSgetter("0");
function sample(t, swap_total) {
    return [t, {
        cpu: {num_cpu: 2, user: 1, system: 2, iowait: 3},
        memory: {ram_total: 1000, swap_total: swap_total, ram_used: 4,
                 ram_buffers: 5, ram_cached: 6, swap_used: 7},
        services: {}}];
}
function poll(t, swap_total) {
    getter.update_resources_cb(
        {status: "ok", data: [sample(t, swap_total)]});
}
function graphs() {
    return [getter.cpu_graph, getter.memory_graph, getter.swap_graph];
}
function tick_values(scale) {
    var axis = {};
    scale.afterBuildTicks(axis);
    return axis.ticks.map(tick => tick.value);
}
function axis_of(scale) {
    return {min: scale.min, max: scale.max, ticks: tick_values(scale)};
}
function swap_state() {
    return {swap_graph: getter.swap_graph === null ? null : "chart",
            charts: recorded.charts,
            panel_hidden: recorded["#swap_0.hidden"],
            text_hidden: recorded["#no_swap_0.hidden"]};
}
"""


def run(scenario: str):
    return run_page("resources.html", PRELUDE + scenario)


@unittest.skipIf(shutil.which("node") is None, "node is not installed")
class TestResourceCharts(unittest.TestCase):

    def test_the_axes_keep_their_ranges_and_steps(self):
        # Goal: the same y ranges and tick steps, with the top of the
        # swap at swap_total, over the last 10 minutes.
        shown = run(r"""
        poll(1000, 500);
        ({y: graphs().map(g => axis_of(g.options.scales.y)),
          x: graphs().map(g => axis_of(g.options.scales.x))});
        """)

        self.assertEqual(shown["y"], [
            {"min": 0, "max": 200, "ticks": list(range(0, 201, 25))},
            {"min": 0, "max": 1000,
             "ticks": [0, 128, 256, 384, 512, 640, 768, 896, 1000]},
            {"min": 0, "max": 500,
             "ticks": [0, 64, 128, 192, 256, 320, 384, 500]}])
        # The window start, then every second full minute, then the last
        # sample.
        self.assertEqual(shown["x"], 3 * [
            {"min": 400000, "max": 1000000,
             "ticks": [400000, 480000, 600000, 720000, 840000, 1000000]}])

    def test_every_step_of_the_y_axes_is_drawn(self):
        # Goal: the same tick steps, as whole numbers. Chart.js drops the
        # labels it finds too close unless told not to, and the panels are
        # low.
        shown = run(r"""
        poll(1000, 500);
        graphs().map(g => g.options.scales.y.ticks);
        """)

        self.assertEqual(shown, 3 * [{
            "autoSkip": False, "font": {"size": 9},
            "format": {"minimumFractionDigits": 0,
                       "maximumFractionDigits": 0}}])

    def test_the_areas_are_stacked_and_static(self):
        # Goal: stacked filled areas without point markers, a legend on
        # the right, listed top to bottom like the stack; no animation and
        # no tooltips.
        shown = run(r"""
        poll(1000, 500);
        graphs().map(g => ({
            type: g.type,
            fills: g.data.datasets.map(s => s.fill),
            data: g.data.datasets.map(s => s.data),
            stacked: g.options.scales.y.stacked,
            x_type: g.options.scales.x.type,
            radius: g.options.elements.point.radius,
            animation: g.options.animation,
            tooltip: g.options.plugins.tooltip.enabled,
            legend: g.options.plugins.legend.position,
            legend_reversed: g.options.plugins.legend.reverse,
            responsive: g.options.responsive,
            keeps_ratio: g.options.maintainAspectRatio}));
        """)

        self.assertEqual(
            [[series[0]["y"] for series in graph["data"]] for graph in shown],
            [[1, 2, 3], [4, 5, 6], [7]])
        for graph, series in zip(shown, (3, 3, 1)):
            del graph["data"]
            self.assertEqual(graph, {
                "type": "line", "fills": ["stack"] * series, "stacked": True,
                "x_type": "linear", "radius": 0, "animation": False,
                "tooltip": False, "legend": "right",
                "legend_reversed": True, "responsive": True,
                "keeps_ratio": False})

    def test_the_times_are_local_hours_and_minutes(self):
        # Goal: HH:MM labels in the local time of the browser.
        shown = run(r"""
        poll(1000, 500);
        ({text: format_chart_time(new Date(2026, 0, 2, 7, 5, 9).getTime()),
          labels: graphs().map(
              g => g.options.scales.x.ticks.callback === format_chart_time)});
        """)

        self.assertEqual(shown, {"text": "07:05", "labels": [True] * 3})

    def test_without_swap_a_text_replaces_the_chart(self):
        # Goal: with swap_total 0 there is a text and no chart.
        shown = run("poll(1000, 0); poll(1005, 0); swap_state();")

        self.assertEqual(shown, {
            "swap_graph": None, "charts": 2, "panel_hidden": True,
            "text_hidden": False})

    def test_with_swap_the_chart_is_shown(self):
        # Goal: with swap the chart is drawn.
        shown = run("poll(1000, 500); swap_state();")

        self.assertEqual(shown, {
            "swap_graph": "chart", "charts": 3, "panel_hidden": False,
            "text_hidden": True})

    def test_a_second_poll_updates_the_same_charts(self):
        # Goal: an update every 10 seconds on the same charts.
        shown = run(r"""
        poll(1000, 500);
        var first = graphs();
        var numbers = first.map(g => g.number);
        poll(1005, 500);
        ({charts: recorded.charts,
          same: graphs().every((g, i) => g === first[i]
                                         && g.number === numbers[i]),
          updates: graphs().map(g => g.updates),
          windows: graphs().map(g => [g.options.scales.x.min,
                                      g.options.scales.x.max]),
          points: graphs().map(g => g.data.datasets.map(
              s => s.data.length))});
        """)

        self.assertEqual(shown, {
            "charts": 3, "same": True, "updates": [2, 2, 2],
            "windows": 3 * [[405000, 1005000]],
            "points": [[2, 2, 2], [2, 2, 2], [2]]})

    def test_charts_appear_after_a_failed_first_poll(self):
        # Goal: the charts do not depend on the first poll.
        shown = run(r"""
        getter.update_resources_cb({status: "fail"});
        getter.update_resources_cb({status: "ok", data: []});
        poll(1000, 500);
        recorded.charts;
        """)

        self.assertEqual(shown, 3)

    def test_points_older_than_the_window_are_dropped(self):
        # Goal: the page keeps the last 10 minutes only.
        shown = run(r"""
        poll(1000, 500);
        poll(2000, 500);
        graphs().flatMap(g => g.data.datasets.map(
            s => s.data.map(point => point.x)));
        """)

        self.assertEqual(shown, [[2000000]] * 7)

    def test_a_small_swap_still_has_a_scale(self):
        # Goal: the same tick steps, also below the first step.
        shown = run(r"""
        poll(1000, 50);
        axis_of(getter.swap_graph.options.scales.y);
        """)

        self.assertEqual(shown, {"min": 0, "max": 50, "ticks": [50]})


if __name__ == "__main__":
    unittest.main()
