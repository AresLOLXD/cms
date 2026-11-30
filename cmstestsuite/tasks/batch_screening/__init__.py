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

task_info = {
    "name": "batchscreening",
    "title": "Test Batch Task with two-phase screening",
    "official_language": "",
    "submission_format_choice": "other",
    "submission_format": "batchscreening.%l",
    "time_limit_{{dataset_id}}": "0.5",
    "memory_limit_{{dataset_id}}": "128",
    "task_type_{{dataset_id}}": "Batch",
    "TaskTypeOptions_{{dataset_id}}_Batch_compilation": "alone",
    "TaskTypeOptions_{{dataset_id}}_Batch_io_0_inputfile": "",
    "TaskTypeOptions_{{dataset_id}}_Batch_io_1_outputfile": "",
    "TaskTypeOptions_{{dataset_id}}_Batch_output_eval": "diff",
    "score_type_{{dataset_id}}": "GroupMin",
    # Two subtasks of 3 testcases each, taken in codename order.
    # half-correct fails only even inputs: 2, in a screening testcase of
    # subtask 1, which is thus worth 0; 60 from subtask 2.
    "score_type_parameters_{{dataset_id}}": '[[40, 3], [60, 3]]',
}

test_cases = [
    ("1.in", "1.out", True),
    ("2.in", "2.out", True),
    ("3.in", "3.out", True),
    ("4.in", "4.out", True),
    ("5.in", "5.out", True),
    ("6.in", "6.out", True),
]

# Parallel to test_cases. The "sample" and "scr" tags mark the screening
# testcases of two-phase evaluation (see cms/grading/twophase.py).
testcase_codenames = [
    "s1-00-sample",
    "s1-01-scr",
    "s1-02-normal",
    "s2-00-sample",
    "s2-01-scr",
    "s2-02-normal",
]
