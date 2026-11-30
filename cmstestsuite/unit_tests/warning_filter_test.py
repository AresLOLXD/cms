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

"""Tests for the warning filters of the pytest configuration."""

import unittest
import warnings

import sqlalchemy.exc
import sqlalchemy.util


class WarningFilterTest(unittest.TestCase):
    """The ini filter must catch warnings attributed to our modules."""

    def test_our_deprecation_warning_is_an_error(self):
        with self.assertRaises(DeprecationWarning):
            warnings.warn("canary", DeprecationWarning)

    def test_our_sqlalchemy_warning_is_an_error(self):
        # sqlalchemy.util.warn attributes the warning to its caller.
        with self.assertRaises(sqlalchemy.exc.SAWarning):
            sqlalchemy.util.warn("canary")

    def test_a_library_warning_stays_a_warning(self):
        warnings.warn_explicit(
            "canary", DeprecationWarning, "x.py", 1, module="some_library")


if __name__ == "__main__":
    unittest.main()
