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

"""Tests for what the CWS script keeps in local storage.

The script runs under node against stubs of jQuery and localStorage.

"""

import json
import shutil
import subprocess
import unittest

from cmstestsuite.unit_tests.server.themecss import CWS_STATIC


# Runs argv[1] (cws_utils.js), builds the object of contest "c", polls two
# messages and prints what it did. argv[2]: "blocked" or "works". A blocked
# storage throws as soon as it is named, as browsers do.
HARNESS = r"""
const fs = require("fs");
const vm = require("vm");
const store = { c_unread_count: "3", c_last_notification: "10" };
const texts = [];
const polls = [];
const $ = (selector) => ({
    text(value) {
        if (value === undefined) return "%d unread";
        texts.push(value);
    },
    toggleClass() {},
});
$.get = (url, data, success) => {
    polls.push(data);
    success([{ type: "message", timestamp: 20 },
             { type: "message", timestamp: 30 }]);
    return { fail() {} };
};
const context = { $, window: {} };
Object.defineProperty(context, "localStorage", { get() {
    if (process.argv[2] === "blocked") throw new Error("SecurityError");
    return {
        getItem: (key) => key in store ? store[key] : null,
        setItem: (key, value) => { store[key] = String(value); },
    };
} });
vm.createContext(context);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
const utils = new context.CMS.CWSUtils("/", "/c", "c", 0, 0, 0, 0, 0);
utils.display_notification = () => {};
utils.update_notifications(true);
utils.update_notifications(true);
console.log(JSON.stringify({ texts, polls, store }));
"""


@unittest.skipIf(shutil.which("node") is None, "node is not installed")
class TestStorage(unittest.TestCase):

    def run_script(self, storage: str) -> dict:
        result = subprocess.run(
            ["node", "-e", HARNESS, str(CWS_STATIC.joinpath("cws_utils.js")),
             storage], capture_output=True, text=True, check=True)
        return json.loads(result.stdout)

    def test_blocked_storage_does_not_stop_the_notices(self):
        # Scenario: Local storage is unavailable (color-theme: no error stops
        # the contest page)
        out = self.run_script("blocked")

        # what the page remembers itself still works, from zero
        self.assertEqual(out["texts"], ["1 unread", "2 unread",
                                        "3 unread", "4 unread"])
        self.assertEqual(out["polls"], [{}, {"last_notification": 30}])

    def test_the_count_and_the_last_notice_are_kept(self):
        # Requirement: the page keeps working when storage is available
        out = self.run_script("works")

        self.assertEqual(out["polls"], [{"last_notification": 10},
                                        {"last_notification": 30}])
        self.assertEqual(out["store"], {"c_unread_count": "7",
                                        "c_last_notification": "30"})


if __name__ == "__main__":
    unittest.main()
