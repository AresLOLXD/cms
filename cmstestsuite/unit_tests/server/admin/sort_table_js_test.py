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

"""Tests for the table sorting of AWS (the ranking page).

The script runs under node against stubs of jQuery; no browser is
involved.

"""

import importlib.resources
import json
import shutil
import subprocess
import unittest


AWS_UTILS_JS = importlib.resources.files("cms.server.admin").joinpath(
    "static", "aws_utils.js")

# Sorts, by the total, a table with the columns "#", "name" and "total".
# The collections of the stub have no .sort(), as in jQuery 4.
HARNESS = r"""
const fs = require("fs");
const vm = require("vm");
const body = [["", "alice", "10"], ["", "carol", "30"], ["", "bob", "20"]];
const rows = (list) => ({
    toArray: () => list.slice(),
    each: (fn) => list.forEach((row, i) => fn(i, row)),
});
const $ = (x) => Array.isArray(x[0]) ? rows(x) : {
    children: () => ({
        eq: (i) => ({ text: () => x[i] }),
        first: () => ({ text: (value) => { x[0] = value; } }),
    }),
};
const arrow = { html: () => {} };
const header = (i) => ({
    attr: () => "numeric",
    index: () => i,
    find: () => arrow,
});
const table = {
    data: (key) => ({ initial_sort_column_idx: 2, ranks_column: true })[key],
    find: () => arrow,
    children: (tag) => tag === "thead"
        ? { children: () => ({ children: () => ({ eq: header }) }) }
        : {
            children: () => rows(body.slice()),
            append: (row) => {
                body.splice(body.indexOf(row), 1);
                body.push(row);
            },
        },
};
const listener = { addEventListener: () => {} };
const context = { $, window: listener, document: listener, table };
vm.createContext(context);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
vm.runInContext("CMS.AWSUtils.sort_table(table, 1, true)", context);
console.log(JSON.stringify(body));
"""


@unittest.skipIf(shutil.which("node") is None, "node is not installed")
class TestSortTable(unittest.TestCase):

    def test_the_ranks_number_the_rows_in_their_new_order(self):
        result = subprocess.run(
            ["node", "-e", HARNESS, str(AWS_UTILS_JS)],
            capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)

        self.assertEqual(json.loads(result.stdout), [
            [1, "carol", "30"], [2, "bob", "20"], [3, "alice", "10"]])


if __name__ == "__main__":
    unittest.main()
