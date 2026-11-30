#!/usr/bin/env python3

# Contest Management System - http://cms-dev.github.io/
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

"""The harness side of the two-phase screening functional test.

The functional test itself needs the isolate sandbox. Here we check, without
it, that the check of "half-correct-screening" accepts the results of both
modes and nothing else, and the codenames it depends on: the ones the harness
sends to AWS and the ones it reads back.

"""

import importlib.util
import unittest
from unittest import mock

from cms.grading import twophase


# The harness imports bs4 (through AWSRequests), a "devel" extra.
HAVE_BS4 = importlib.util.find_spec("bs4") is not None

CORRECT = "Output is correct"
WRONG = "Output isn't correct"
SKIPPED = "Skipped after screening phase failure"

# What the submission page shows for each testcase, in each mode.
TWO_PHASE_OFF = {
    "s1-00-sample": ("1.0", CORRECT),
    "s1-01-scr": ("0.0", WRONG),
    "s1-02-normal": ("1.0", CORRECT),
    "s2-00-sample": ("1.0", CORRECT),
    "s2-01-scr": ("1.0", CORRECT),
    "s2-02-normal": ("1.0", CORRECT),
}
TWO_PHASE_ON = {**TWO_PHASE_OFF, "s1-02-normal": ("0.0", SKIPPED)}


@unittest.skipUnless(HAVE_BS4, "the functional test harness needs bs4")
class TestScreeningFunctionalHarness(unittest.TestCase):

    def setUp(self):
        super().setUp()
        # Imported here: they need bs4. The first import of Tests resets the
        # FunctionalTestFramework singleton (each Test() re-initializes it),
        # so it has to happen before the singleton is patched.
        from cmstestsuite import Test, Tests
        from cmstestsuite.functionaltestframework import \
            FunctionalTestFramework

        self.test_failure = Test.TestFailure
        self.framework_class = FunctionalTestFramework
        self.functional_test = next(
            t for t in Tests.ALL_TESTS if t.name == "half-correct-screening")
        self.screening_check = next(
            c for c in self.functional_test.checks
            if isinstance(c, Test.CheckScreeningEvaluations))

    def check(self, rows, two_phase):
        """Run the registered check on rows, with two-phase on or off."""
        result_info = {"evaluations": [
            {"codename": codename, "outcome": outcome, "text": text}
            for codename, (outcome, text) in rows.items()]}
        config = {"global": {"two_phase_evaluation": two_phase}}
        with mock.patch.object(self.framework_class, "get_cms_config",
                               return_value=config):
            self.screening_check.check(result_info)

    def test_two_phase_off_accepts_every_case_evaluated(self):
        self.check(TWO_PHASE_OFF, two_phase=False)

    def test_two_phase_on_accepts_the_failed_group_skipped(self):
        self.check(TWO_PHASE_ON, two_phase=True)

    def test_two_phase_on_fails_when_nothing_was_skipped(self):
        with self.assertRaises(self.test_failure):
            self.check(TWO_PHASE_OFF, two_phase=True)

    def test_two_phase_on_fails_when_a_passing_group_was_skipped(self):
        rows = {**TWO_PHASE_ON, "s2-02-normal": ("0.0", SKIPPED)}
        with self.assertRaises(self.test_failure):
            self.check(rows, two_phase=True)

    def test_a_missing_testcase_fails(self):
        rows = dict(TWO_PHASE_OFF)
        del rows["s2-02-normal"]
        with self.assertRaises(self.test_failure):
            self.check(rows, two_phase=False)

    def test_the_check_keeps_the_state_of_the_framework(self):
        # It runs in the middle of a functional run, and calling the
        # singleton's constructor again would empty it.
        framework = self.framework_class()
        with mock.patch.dict(framework.created_tasks, {99: {}}):
            self.check(TWO_PHASE_OFF, two_phase=False)
            self.assertIn(99, framework.created_tasks)

    def test_the_codenames_mark_two_screening_cases_per_group(self):
        task = self.functional_test.task_module
        codenames = task.testcase_codenames
        self.assertEqual(len(codenames), len(task.test_cases))
        self.assertEqual(
            {c for c in codenames if twophase.is_screening(c)},
            {"s1-00-sample", "s1-01-scr", "s2-00-sample", "s2-01-scr"})

    def test_submission_info_has_the_codename(self):
        from cmstestsuite.web.AWSRequests import AWSSubmissionViewRequest
        request = AWSSubmissionViewRequest(mock.MagicMock(), 1, base_url="")
        request.res_data = (
            '<span id="submission_status">x</span><table><tr>'
            '<td id="eval_outcome_s1-01-scr">0.0</td>'
            '<td id="eval_text_s1-01-scr">t</td></tr></table>')
        self.assertEqual(
            request.get_submission_info()["evaluations"],
            [{"codename": "s1-01-scr", "outcome": "0.0", "text": "t"}])

    def test_submission_info_has_the_compilation_output(self):
        from cmstestsuite.web.AWSRequests import AWSSubmissionViewRequest
        request = AWSSubmissionViewRequest(mock.MagicMock(), 1, base_url="")
        request.res_data = (
            '<span id="submission_status">x</span>'
            '<div id="compilation"><pre> a </pre><pre>b</pre></div>')
        self.assertEqual(
            request.get_submission_info()["compile_output"], "a\nb")

    def test_user_test_info_has_the_status_and_compilation_output(self):
        from cmstestsuite.web.AWSRequests import AWSUserTestViewRequest
        request = AWSUserTestViewRequest(mock.MagicMock(), 1, base_url="")
        request.res_data = (
            '<span id="user_test_status"> x </span>'
            '<div id="compilation"><pre> a </pre></div>')
        self.assertEqual(request.get_user_test_info(),
                         {"status": "x", "compile_output": "a"})

    def test_add_testcase_sends_the_given_codename(self):
        framework = self.framework_class()
        with mock.patch.object(self.framework_class, "admin_req") as req, \
                mock.patch.object(self.framework_class,
                                  "get_task_active_dataset_id",
                                  return_value=5):
            framework.add_testcase(1, 0, "in", "out", True, "s1-00-sample")
            self.assertEqual(
                req.call_args.kwargs["args"]["codename"], "s1-00-sample")
            framework.add_testcase(1, 3, "in", "out", True)
            self.assertEqual(req.call_args.kwargs["args"]["codename"], "003")


if __name__ == "__main__":
    unittest.main()
