"""This file contains tests for the text-based version of the study planner.

It uses keyboard input to test the different features of the program.

Run the tests using:
python -m unittest discover -s tests -v

Test IDs follow the numbering used in the technical report.

I acknowledge the use of Claude as a GenAI-assisted reviewer. It provided feedback
and suggestions for improving this file. I reviewed the suggestions,
checked the code, and tested it myself."""

import contextlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import cli_app  # noqa: E402


def run_cli(inputs, data_file):
    """Run cli_app.main with scripted input; return everything it printed."""
    queue = list(inputs)

    def fake_input(prompt=""):
        """Return the next scripted line; raise EOFError like a closed keyboard."""
        if not queue:
            raise EOFError
        return queue.pop(0)

    output = io.StringIO()
    with mock.patch("builtins.input", side_effect=fake_input), \
            contextlib.redirect_stdout(output):
        cli_app.main([data_file])
    return output.getvalue()


class TestCli(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.data = os.path.join(self.dir.name, "data.json")

    def tearDown(self):
        self.dir.cleanup()

    def test_t54_full_session_saves_data(self):
        """T54 Normal: add two tasks, view, search, log hours, plan, progress, save and exit."""
        out = run_cli([
            "1", "Maths", "Maths", "2026-12-10", "6", "3",
            "1", "Essay", "English", "2026-12-05", "4", "2",
            "2", "",                       # view sorted by due (default)
            "3", "eng",                    # search
            "6", "1", "2",                 # log 2 hours on task 1
            "7", "3", "2026-11-21", "1",   # plan, weighted
            "8",                           # progress
            "0", "y"], self.data)
        self.assertIn("Added task 2: Essay", out)
        self.assertIn("Logged. Maths: 2/6 h", out)
        self.assertIn("Overall progress:", out)
        self.assertTrue(os.path.exists(self.data))

    def test_t55_invalid_input_reprompts(self):
        """T55 Invalid: bad date, hours and priority are rejected with a message and asked again."""
        out = run_cli(["1", "Task", "Subj", "31/12/2026", "2026-12-31", "-2", "2", "9", "2",
                       "0", "n"], self.data)
        self.assertIn("Date must be a real date", out)
        self.assertIn("Hours must be greater than 0", out)
        self.assertIn("Priority must be 1 (Low)", out)
        self.assertIn("Added task 1: Task", out)

    def test_t56_bad_menu_choice_and_unknown_id(self):
        """T56 Invalid: a bad menu choice and an unknown task id give messages, not crashes."""
        out = run_cli(["99", "abc", "5", "42", "", "0", "n"], self.data)
        self.assertIn("Please choose a number from the menu.", out)
        self.assertIn("No task with id '42'.", out)

    def test_t57_undo_and_csv_export(self):
        """T57 Normal: undo reverses a delete; the plan and task CSV files are written."""
        plan_csv = os.path.join(self.dir.name, "plan.csv")
        tasks_csv = os.path.join(self.dir.name, "tasks.csv")
        out = run_cli(["1", "A", "S", "2026-12-10", "4", "2",
                       "5", "1", "y", "11",
                       "13", "3", "2026-11-21", "2", plan_csv,
                       "14", tasks_csv, "0", "n"], self.data)
        self.assertIn("Deleted.", out)
        self.assertIn("Undid: delete 'A'.", out)
        self.assertTrue(os.path.getsize(plan_csv) > 0 and os.path.getsize(tasks_csv) > 0)

    def test_t58_compare_algorithms_menu(self):
        """T58 Normal: option 12 prints the algorithm comparison table."""
        out = run_cli(["1", "A", "S", "2026-11-24", "2", "3",
                       "1", "B", "S", "2026-11-22", "2", "1",
                       "12", "1", "2026-11-21", "0", "n"], self.data)
        self.assertIn("Weighted urgency", out)
        self.assertIn("Earliest deadline first", out)

    def test_t59_loads_existing_file_and_handles_eof(self):
        """T59 Boundary: an existing data file loads at start-up; closed input exits cleanly."""
        run_cli(["1", "A", "S", "2026-12-10", "4", "2", "0", "y"], self.data)
        out = run_cli(["2", ""], self.data)   # input then runs out (EOFError)
        self.assertIn("Loaded 1 task(s)", out)
        self.assertIn("Input closed - exiting without saving.", out)

    def test_t70_edit_search_sort_and_cancel_paths(self):
        """T70 Normal: edit one field, bad sort key, empty search, cancelled delete and blank id."""
        out = run_cli(["1", "A", "S", "2026-12-10", "4", "2",
                       "4", "1", "", "", "2026-12-12", "", "3",     # edit date + priority
                       "4", "1", "", "", "bad-date", "", "",        # invalid edit changes nothing
                       "2", "colour", "2", "priority",              # bad sort key then valid
                       "3", " ", "3", "zzz",                        # empty search, no match
                       "5", "1", "n", "5", "",                      # cancelled delete, blank id
                       "6", "1", "-1", "6", "",                     # bad hours, blank id
                       "0", "n"], self.data)
        self.assertIn("Task updated.", out)
        self.assertIn("(no changes were made)", out)
        self.assertIn("Sort key must be one of", out)
        self.assertIn("Search text cannot be empty.", out)
        self.assertIn("No tasks to show.", out)
        self.assertIn("Cancelled.", out)
        self.assertIn("Hours must be greater than 0", out)

    def test_t71_save_load_menu_and_error_messages(self):
        """T71 Invalid: save/load menu options, empty progress, bad algorithm and bad export paths."""
        missing = os.path.join(self.dir.name, "nodir", "x.csv")
        out = run_cli(["8", "9", "10", "11", "7", "3", "", "5",
                       "13", "3", "", "1", missing, "14", missing, "0", "n"], self.data)
        self.assertIn("No tasks yet.", out)
        self.assertIn("Saved to", out)
        self.assertIn("Loaded 0 task(s)", out)
        self.assertIn("Nothing to undo.", out)
        self.assertIn("Please choose one of the algorithm numbers shown.", out)
        self.assertIn("Could not export to", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
