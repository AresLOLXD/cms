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

"""Test for the deletion of users on RWS (DataStore.js, Scoreboard.js).

The scripts run under node against stubs of jQuery, the table and
localStorage; nothing here renders in a browser.

"""

import importlib.resources
import json
import shutil
import subprocess
import unittest


STATIC = importlib.resources.files("cmsranking").joinpath("static")

# Runs argv[1] and argv[2] (the scripts) on four users, deletes two of them and
# prints what is left.
HARNESS = r"""
const fs = require("fs");
const vm = require("vm");

const stored = {};
let table = [];
const $ = (row) => ({
    0: row,
    ready() {},
    addClass() {},
    removeClass() {},
    remove() { table = table.filter((key) => key !== row.key); },
});
$.Callbacks = () => {
    const fns = [];
    return { add(fn) { fns.push(fn); },
             fire(...args) { fns.forEach((fn) => fn(...args)); } };
};
const context = {
    $,
    console: { info() {}, log() {} },
    document: { createDocumentFragment: () => ({ appendChild() {} }) },
    localStorage: {
        setItem(key, value) { stored[key] = String(value); },
        removeItem(key) { delete stored[key]; },
    },
};
vm.createContext(context);
for (const script of process.argv.slice(1)) {
    vm.runInContext(fs.readFileSync(script, "utf8"), context);
}
const { DataStore, Scoreboard } = context;

for (const key of ["a", "b", "c", "d"]) {
    DataStore.create_user(key, { team: null, f_name: key, l_name: key });
}
DataStore.set_selected("b", true);

Scoreboard.sort_key = "global";
Scoreboard.tbody_el = { append() {} };
Scoreboard.make_row = (user) => {
    table.push(user.key);
    return { key: user.key };
};
Scoreboard.make_body();
DataStore.user_delete.add(Scoreboard.delete_user);
DataStore.select_events.add(Scoreboard.select_handler);

DataStore.delete_user("b");
DataStore.delete_user("c");
// An unknown user: a repeated event, and the storage event that another tab
// sends when it removes the selection of a user already deleted here.
DataStore.delete_user("b");
DataStore.set_selected("b", false);

console.log(JSON.stringify({
    table,
    list: Scoreboard.user_list.map((u) => [u.key, Number(u.index)]),
    stored: Object.keys(stored),
    colors: DataStore.colors,
    count: DataStore.user_count,
}));
"""


@unittest.skipIf(shutil.which("node") is None, "node is not installed")
class TestDeleteUser(unittest.TestCase):

    def test_two_deletions_one_of_a_selected_user(self):
        result = subprocess.run(
            ["node", "-e", HARNESS, str(STATIC.joinpath("DataStore.js")),
             str(STATIC.joinpath("Scoreboard.js"))],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        out = json.loads(result.stdout)
        self.assertEqual(out["table"], ["a", "d"])
        self.assertEqual(out["list"], [["a", 0], ["d", 1]])
        self.assertEqual(out["stored"], [])
        self.assertEqual(out["colors"], [0] * 8)
        self.assertEqual(out["count"], 2)


if __name__ == "__main__":
    unittest.main()
