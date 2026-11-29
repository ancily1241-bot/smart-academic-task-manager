
"""This file contains tests for the main functions of the study planner.

Run the tests using:
python -m unittest discover -s tests -v

Each test has an ID (T01...) and a category such as Normal,
Boundary or Invalid. These are also used in the technical report.

I acknowledge the use of Claude as a GenAI-assisted reviewer. It provided feedback
and suggestions for improving this file. I reviewed the suggestions,
checked the code, and tested it myself."""

import csv
import json
import os
import random
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from planner_core import (UNDO_LIMIT, StorageError, StudyPlanner,  # noqa: E402
                          TaskNotFoundError, ValidationError, compare_plans, due_status,
                          export_plan_csv, format_comparison, merge_sort, parse_date,
                          parse_hours, parse_priority)

TODAY = date(2026, 11, 21)


def make_planner() -> StudyPlanner:
    planner = StudyPlanner()
    planner.add_task("Maths revision", "Maths", "2026-12-10", "6", "3")
    planner.add_task("Essay draft", "English", "2026-12-05", "4", "2")
    planner.add_task("Lab report", "Physics", "2026-12-01", "3", "1")
    return planner


class TestValidation(unittest.TestCase):
    def test_t01_valid_date(self):
        """T01 Normal: a valid date '2026-12-03' is accepted."""
        self.assertEqual(parse_date("2026-12-03"), date(2026, 12, 3))

    def test_t02_date_wrong_format(self):
        """T02 Invalid: date '03/12/2026' is rejected."""
        with self.assertRaises(ValidationError):
            parse_date("03/12/2026")

    def test_t03_date_impossible(self):
        """T03 Invalid: impossible date '2026-02-30' is rejected."""
        with self.assertRaises(ValidationError):
            parse_date("2026-02-30")

    def test_t04_date_boundaries(self):
        """T04 Boundary: dates 2000-01-01 and 2100-12-31 accepted, 1999-12-31 and 2101-01-01 rejected."""
        parse_date("2000-01-01")
        parse_date("2100-12-31")
        for bad in ("1999-12-31", "2101-01-01"):
            with self.assertRaises(ValidationError):
                parse_date(bad)

    def test_t05_hours_valid(self):
        """T05 Normal: hours '2.5' is accepted as 2.5."""
        self.assertEqual(parse_hours("2.5"), 2.5)

    def test_t06_hours_boundaries(self):
        """T06 Boundary: 200 hours accepted; 0, 200.01 and -1 rejected."""
        self.assertEqual(parse_hours("200"), 200.0)
        for bad in ("0", "200.01", "-1"):
            with self.assertRaises(ValidationError):
                parse_hours(bad)

    def test_t07_hours_non_numeric(self):
        """T07 Invalid: hours 'abc', 'nan', 'inf' and '' are rejected."""
        for bad in ("abc", "nan", "inf", ""):
            with self.assertRaises(ValidationError):
                parse_hours(bad)

    def test_t08_priority(self):
        """T08 Boundary: priority 1 and 3 accepted; 0, 4 and 'high' rejected."""
        self.assertEqual(parse_priority("1"), 1)
        self.assertEqual(parse_priority("3"), 3)
        for bad in ("0", "4", "high"):
            with self.assertRaises(ValidationError):
                parse_priority(bad)

    def test_t09_title_rules(self):
        """T09 Boundary: title of 60 characters accepted; empty, spaces-only and 61 characters rejected."""
        planner = StudyPlanner()
        planner.add_task("x" * 60, "Maths", "2026-12-01", "1", "1")
        for bad in ("", "   ", "x" * 61):
            with self.assertRaises(ValidationError):
                planner.add_task(bad, "Maths", "2026-12-01", "1", "1")
        self.assertEqual(len(planner.tasks), 1)


class TestTaskOperations(unittest.TestCase):
    def test_t10_add_assigns_unique_ids(self):
        """T10 Normal: adding three tasks gives ids 1, 2, 3."""
        self.assertEqual(sorted(make_planner().tasks), [1, 2, 3])

    def test_t11_edit_changes_only_given_fields(self):
        """T11 Normal: editing the title leaves other fields unchanged."""
        planner = make_planner()
        planner.edit_task(1, title="Maths mock exam")
        task = planner.get_task(1)
        self.assertEqual((task.title, task.subject, task.est_hours), ("Maths mock exam", "Maths", 6.0))

    def test_t12_edit_invalid_changes_nothing(self):
        """T12 Invalid: an edit with one valid and one invalid field changes nothing."""
        planner = make_planner()
        with self.assertRaises(ValidationError):
            planner.edit_task(1, title="New title", priority="9")
        self.assertEqual(planner.get_task(1).title, "Maths revision")

    def test_t13_delete(self):
        """T13 Normal: deleting a task removes it; deleting it again raises an error."""
        planner = make_planner()
        planner.delete_task(2)
        self.assertNotIn(2, planner.tasks)
        with self.assertRaises(TaskNotFoundError):
            planner.delete_task(2)

    def test_t14_unknown_id(self):
        """T14 Invalid: ids 99, 'abc' and None raise TaskNotFoundError."""
        planner = make_planner()
        for bad in (99, "abc", None):
            with self.assertRaises(TaskNotFoundError):
                planner.get_task(bad)

    def test_t15_log_hours_and_cap(self):
        """T15 Boundary: logging 2 then 10 hours on a 4 h task caps progress at 4 h (100%, done)."""
        planner = make_planner()
        planner.log_hours(2, "2")
        self.assertEqual(planner.get_task(2).remaining, 2.0)
        planner.log_hours(2, "10")
        task = planner.get_task(2)
        self.assertEqual((task.done_hours, task.percent_done, task.is_done), (4.0, 100.0, True))

    def test_t16_log_hours_invalid(self):
        """T16 Invalid: logging '0' or 'x' hours is rejected and progress is unchanged."""
        planner = make_planner()
        for bad in ("0", "x"):
            with self.assertRaises(ValidationError):
                planner.log_hours(1, bad)
        self.assertEqual(planner.get_task(1).done_hours, 0.0)

    def test_t17_due_status(self):
        """T17 Normal: status text is 'Due today', 'Due in 3 day(s)', 'OVERDUE by 2 day(s)' or 'Done'."""
        planner = StudyPlanner()
        a = planner.add_task("a", "s", "2026-11-21", "1", "1")
        b = planner.add_task("b", "s", "2026-11-24", "1", "1")
        c = planner.add_task("c", "s", "2026-11-19", "1", "1")
        self.assertEqual(due_status(a, TODAY), "Due today")
        self.assertEqual(due_status(b, TODAY), "Due in 3 day(s)")
        self.assertEqual(due_status(c, TODAY), "OVERDUE by 2 day(s)")
        planner.log_hours(1, "1")
        self.assertEqual(due_status(a, TODAY), "Done")


class TestSearchSort(unittest.TestCase):
    def test_t18_search(self):
        """T18 Normal: searching 'MATH' (any case) finds the Maths task by title/subject."""
        self.assertEqual([t.task_id for t in make_planner().search("MATH")], [1])

    def test_t19_search_none_and_empty(self):
        """T19 Boundary: a search with no matches returns []; an empty search is rejected."""
        planner = make_planner()
        self.assertEqual(planner.search("zzz"), [])
        with self.assertRaises(ValidationError):
            planner.search("   ")

    def test_t20_merge_sort_general(self):
        """T20 Normal: merge_sort sorts [5,2,9,1,5,6], handles [] and a single item, and reverse=True."""
        self.assertEqual(merge_sort([5, 2, 9, 1, 5, 6], lambda x: x), [1, 2, 5, 5, 6, 9])
        self.assertEqual(merge_sort([], lambda x: x), [])
        self.assertEqual(merge_sort([7], lambda x: x), [7])
        self.assertEqual(merge_sort([3, 1, 2], lambda x: x, reverse=True), [3, 2, 1])

    def test_t21_merge_sort_stable(self):
        """T21 Boundary: merge_sort is stable (equal keys keep their original order)."""
        data = [("a", 1), ("b", 1), ("c", 0), ("d", 1)]
        self.assertEqual([x[0] for x in merge_sort(data, lambda x: x[1])], ["c", "a", "b", "d"])

    def test_t22_sort_tasks(self):
        """T22 Normal: tasks sort by due date, by priority (High first) and by title."""
        planner = make_planner()
        ids = lambda key: [t.task_id for t in planner.sort_tasks(planner.all_tasks(), key)]
        self.assertEqual(ids("due"), [3, 2, 1])
        self.assertEqual(ids("priority"), [1, 2, 3])
        self.assertEqual(ids("title"), [2, 3, 1])

    def test_t23_sort_invalid_key(self):
        """T23 Invalid: sorting by an unknown key is rejected."""
        planner = make_planner()
        with self.assertRaises(ValidationError):
            planner.sort_tasks(planner.all_tasks(), "colour")


class TestPlanner(unittest.TestCase):
    def test_t24_plan_respects_capacity_and_total(self):
        """T24 Normal: no day exceeds daily hours and every task's planned hours equal its remaining hours."""
        planner = make_planner()
        result = planner.make_plan("3", "2026-11-21")
        for entries in result.days.values():
            self.assertLessEqual(sum(h for _, h in entries), 3.0 + 1e-9)
        planned = {}
        for entries in result.days.values():
            for task, hours in entries:
                planned[task.task_id] = planned.get(task.task_id, 0) + hours
        self.assertEqual({k: round(v, 2) for k, v in planned.items()}, {1: 6.0, 2: 4.0, 3: 3.0})
        self.assertEqual(result.unmet, [])

    def test_t25_plan_never_after_due(self):
        """T25 Normal: no work is scheduled after a task's due date."""
        result = make_planner().make_plan("2", "2026-11-21")
        for day, entries in result.days.items():
            for task, _ in entries:
                self.assertLessEqual(day, task.due)

    def test_t26_plan_prefers_urgent(self):
        """T26 Normal: with 1 h/day, the task due tomorrow is scheduled before a low-priority far-off task."""
        planner = StudyPlanner()
        planner.add_task("Far", "A", "2026-12-30", "5", "1")
        planner.add_task("Near", "B", "2026-11-22", "1", "3")
        result = planner.make_plan("1", "2026-11-21", session_hours=1)
        first_day = sorted(result.days)[0]
        self.assertEqual(result.days[first_day][0][0].title, "Near")

    def test_t27_plan_unmet_warning(self):
        """T27 Boundary: 10 h of work due in 2 days at 2 h/day leaves 6 h unmet and is reported."""
        planner = StudyPlanner()
        planner.add_task("Big", "A", "2026-11-22", "10", "3")
        result = planner.make_plan("2", "2026-11-21")
        self.assertEqual([(t.title, h) for t, h in result.unmet], [("Big", 6.0)])

    def test_t28_plan_overdue_and_done_skipped(self):
        """T28 Boundary: overdue tasks are reported not scheduled; finished tasks are ignored."""
        planner = StudyPlanner()
        planner.add_task("Late", "A", "2026-11-01", "2", "3")
        planner.add_task("Finished", "A", "2026-12-01", "1", "3")
        planner.log_hours(2, "1")
        result = planner.make_plan("2", "2026-11-21")
        self.assertEqual(result.days, {})
        self.assertEqual([t.title for t in result.overdue], ["Late"])

    def test_t29_plan_empty_and_invalid_hours(self):
        """T29 Invalid: empty planner gives an empty plan; daily hours 0, 25 and 'x' are rejected."""
        planner = StudyPlanner()
        self.assertEqual(planner.make_plan("3", "2026-11-21").days, {})
        for bad in ("0", "25", "x"):
            with self.assertRaises(ValidationError):
                planner.make_plan(bad, "2026-11-21")

    def test_t30_plan_daily_boundary(self):
        """T30 Boundary: daily hours of exactly 24 are accepted and session length is capped to the daily limit."""
        planner = StudyPlanner()
        planner.add_task("A", "A", "2026-11-25", "5", "2")
        result = planner.make_plan("24", "2026-11-21", session_hours="24")
        self.assertEqual(sum(h for e in result.days.values() for _, h in e), 5.0)

    def test_t31_subject_summary(self):
        """T31 Normal: subject summary and overall progress are calculated correctly."""
        planner = make_planner()
        planner.log_hours(1, "3")
        summary = planner.get_subject_summary()
        self.assertEqual(summary["Maths"]["percent"], 50.0)
        self.assertEqual(planner.get_overall_percent(), round(100 * 3 / 13, 1))
        self.assertEqual(StudyPlanner().get_overall_percent(), 0.0)


class TestStorage(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "data.json")

    def tearDown(self):
        self.dir.cleanup()

    def test_t32_save_load_round_trip(self):
        """T32 Normal: saving then loading restores all tasks and keeps id numbering going."""
        planner = make_planner()
        planner.log_hours(1, "2")
        planner.save(self.path)
        other = StudyPlanner()
        self.assertEqual(other.load(self.path), 3)
        self.assertEqual(other.get_task(1).done_hours, 2.0)
        self.assertEqual(other.add_task("New", "S", "2026-12-01", "1", "1").task_id, 4)

    def test_t33_load_missing_file(self):
        """T33 Invalid: loading a file that does not exist raises StorageError."""
        with self.assertRaises(StorageError):
            StudyPlanner().load(os.path.join(self.dir.name, "nope.json"))

    def test_t34_load_corrupt_file_keeps_data(self):
        """T34 Invalid: a corrupt JSON file raises StorageError and existing data is kept."""
        with open(self.path, "w") as handle:
            handle.write("{not json")
        planner = make_planner()
        with self.assertRaises(StorageError):
            planner.load(self.path)
        self.assertEqual(len(planner.tasks), 3)

    def test_t35_load_bad_task_data(self):
        """T35 Invalid: a file with an invalid task (priority 9) or duplicate ids is rejected whole."""
        good = {"task_id": 1, "title": "t", "subject": "s", "due": "2026-12-01",
                "est_hours": 1, "priority": 1, "done_hours": 0}
        for tasks in ([dict(good, priority=9)], [good, good], [{"task_id": 1}]):
            with open(self.path, "w") as handle:
                json.dump({"version": 1, "next_id": 2, "tasks": tasks}, handle)
            planner = make_planner()
            with self.assertRaises(StorageError):
                planner.load(self.path)
            self.assertEqual(len(planner.tasks), 3)

    def test_t36_save_to_bad_folder(self):
        """T36 Invalid: saving into a folder that does not exist raises StorageError."""
        with self.assertRaises(StorageError):
            make_planner().save(os.path.join(self.dir.name, "missing", "x.json"))

    def test_t37_empty_planner_round_trip(self):
        """T37 Boundary: an empty planner can be saved and loaded (0 tasks)."""
        StudyPlanner().save(self.path)
        self.assertEqual(StudyPlanner().load(self.path), 0)


def edf_counterexample() -> StudyPlanner:
    """A case where weighted urgency misses a deadline that EDF can meet."""
    planner = StudyPlanner()
    planner.add_task("A high far", "X", "2026-11-24", "2", "3")
    planner.add_task("B low near", "X", "2026-11-22", "2", "1")
    return planner


class TestAlgorithmChoice(unittest.TestCase):
    def test_t38_edf_meets_deadline_weighted_misses(self):
        """T38 Normal: on a tight case EDF fits all 4 h but weighted urgency leaves 1 h unmet."""
        planner = edf_counterexample()
        weighted = planner.make_plan("1", "2026-11-21", session_hours="1", strategy="weighted")
        edf = planner.make_plan("1", "2026-11-21", session_hours="1", strategy="edf")
        self.assertEqual([(t.title, h) for t, h in weighted.unmet], [("B low near", 1.0)])
        self.assertEqual(edf.unmet, [])

    def test_t39_invalid_strategy(self):
        """T39 Invalid: an unknown algorithm name is rejected."""
        with self.assertRaises(ValidationError):
            make_planner().make_plan("3", "2026-11-21", strategy="random")

    def test_t40_edf_invariants(self):
        """T40 Normal: EDF plans also respect daily capacity and never schedule after a due date."""
        result = make_planner().make_plan("3", "2026-11-21", strategy="edf")
        for day, entries in result.days.items():
            self.assertLessEqual(sum(h for _, h in entries), 3.0 + 1e-9)
            for task, _ in entries:
                self.assertLessEqual(day, task.due)

    def test_t41_edf_orders_by_deadline(self):
        """T41 Normal: EDF schedules the earliest deadline first even when its priority is lower."""
        result = edf_counterexample().make_plan("1", "2026-11-21", session_hours="1", strategy="edf")
        self.assertEqual(result.days[date(2026, 11, 21)][0][0].title, "B low near")

    def test_t42_compare_plans(self):
        """T42 Normal: compare_plans reports both algorithms and the text names the better one."""
        planner = edf_counterexample()
        comparison = planner.compare("1", "2026-11-21", session_hours="1")
        self.assertEqual(set(comparison), {"weighted", "edf"})
        self.assertEqual(comparison["weighted"]["hours_unmet"], 1.0)
        self.assertEqual(comparison["edf"]["hours_unmet"], 0.0)
        self.assertIn("Fewest missed hours: Earliest deadline first", format_comparison(comparison))

    def test_t43_compare_empty(self):
        """T43 Boundary: comparing with no tasks gives zero everywhere and a 'same amount' message."""
        comparison = compare_plans([], date(2026, 11, 21), 3.0)
        self.assertEqual(comparison["edf"]["hours_planned"], 0.0)
        self.assertIn("same amount", format_comparison(comparison))


class TestUndo(unittest.TestCase):
    def test_t44_undo_add_edit_delete_log(self):
        """T44 Normal: undo reverses add, edit, delete and log-hours in last-in-first-out order."""
        planner = make_planner()
        planner.log_hours(1, "2")
        planner.edit_task(1, title="Changed")
        planner.delete_task(2)
        self.assertEqual(planner.undo_label, "delete 'Essay draft'")
        planner.undo()
        self.assertIn(2, planner.tasks)
        planner.undo()
        self.assertEqual(planner.get_task(1).title, "Maths revision")
        planner.undo()
        self.assertEqual(planner.get_task(1).done_hours, 0.0)
        planner.undo()
        self.assertEqual(len(planner.tasks), 2)

    def test_t45_undo_empty(self):
        """T45 Invalid: undo with nothing to undo raises a clear error."""
        with self.assertRaises(ValidationError):
            StudyPlanner().undo()

    def test_t46_failed_operation_not_recorded(self):
        """T46 Invalid: a rejected add does not create an undo step."""
        planner = StudyPlanner()
        with self.assertRaises(ValidationError):
            planner.add_task("", "s", "2026-12-01", "1", "1")
        self.assertIsNone(planner.undo_label)

    def test_t47_undo_limit(self):
        """T47 Boundary: only the most recent 20 changes can be undone."""
        planner = StudyPlanner()
        for i in range(UNDO_LIMIT + 5):
            planner.add_task(f"t{i}", "s", "2026-12-01", "1", "1")
        undone = 0
        while planner.undo_label:
            planner.undo()
            undone += 1
        self.assertEqual((undone, len(planner.tasks)), (UNDO_LIMIT, 5))

    def test_t48_undo_restores_id_counter_and_load_clears_stack(self):
        """T48 Normal: undoing an add re-uses its id; loading a file clears the undo stack."""
        planner = make_planner()
        planner.add_task("Extra", "s", "2026-12-01", "1", "1")
        planner.undo()
        self.assertEqual(planner.add_task("Again", "s", "2026-12-01", "1", "1").task_id, 4)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "d.json")
            planner.save(path)
            planner.load(path)
        self.assertIsNone(planner.undo_label)


class TestCsvExport(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "out.csv")

    def tearDown(self):
        self.dir.cleanup()

    def read(self):
        with open(self.path, newline="", encoding="utf-8") as handle:
            return list(csv.reader(handle))

    def test_t49_export_plan(self):
        """T49 Normal: the plan CSV has a header and one row per task per day with correct total hours."""
        result = make_planner().make_plan("3", "2026-11-21")
        rows = export_plan_csv(result, self.path)
        data = self.read()
        self.assertEqual(data[0], ["Date", "Task ID", "Title", "Subject", "Hours", "Due", "Priority"])
        self.assertEqual(len(data) - 1, rows)
        self.assertEqual(sum(float(r[4]) for r in data[1:]), 13.0)

    def test_t50_export_tasks(self):
        """T50 Normal: the tasks CSV lists every task with remaining hours."""
        planner = make_planner()
        planner.log_hours(1, "2")
        self.assertEqual(planner.export_tasks_csv(self.path), 3)
        data = self.read()
        self.assertEqual(data[1][1:], ["Maths revision", "Maths", "2026-12-10", "High", "6", "2", "4"])

    def test_t51_export_empty_plan(self):
        """T51 Boundary: exporting an empty plan writes only the header row."""
        self.assertEqual(export_plan_csv(StudyPlanner().make_plan("3", "2026-11-21"), self.path), 0)
        self.assertEqual(len(self.read()), 1)

    def test_t52_formula_injection_blocked(self):
        """T52 Invalid: titles starting with = + - or @ are neutralised in CSV files."""
        planner = StudyPlanner()
        planner.add_task("=HYPERLINK(1)", "@sum", "2026-12-01", "1", "1")
        planner.export_tasks_csv(self.path)
        row = self.read()[1]
        self.assertEqual((row[1], row[2]), ("'=HYPERLINK(1)", "'@sum"))

    def test_t53_export_bad_folder(self):
        """T53 Invalid: exporting into a folder that does not exist raises StorageError."""
        bad = os.path.join(self.dir.name, "missing", "x.csv")
        with self.assertRaises(StorageError):
            make_planner().export_tasks_csv(bad)
        with self.assertRaises(StorageError):
            export_plan_csv(make_planner().make_plan("3", "2026-11-21"), bad)


class TestRandomised(unittest.TestCase):
    def test_t69_random_plans_obey_rules(self):
        """T69 Normal: 300 random task sets x 2 algorithms always respect capacity, deadlines and hours."""
        rng = random.Random(44102)
        for _ in range(300):
            planner = StudyPlanner()
            for i in range(rng.randint(0, 8)):
                planner.add_task(f"t{i}", f"s{i % 3}", f"2026-{rng.randint(11, 12)}-{rng.randint(1, 28):02d}",
                                 str(rng.randint(1, 12)), str(rng.randint(1, 3)))
            daily = rng.choice([1, 2, 3, 5])
            for strategy in ("weighted", "edf"):
                result = planner.make_plan(str(daily), "2026-11-21", session_hours="1",
                                           strategy=strategy)
                total = {}
                for day, entries in result.days.items():
                    self.assertLessEqual(sum(h for _, h in entries), daily + 1e-9)
                    for task, hours in entries:
                        self.assertLessEqual(day, task.due)
                        total[task.task_id] = round(total.get(task.task_id, 0) + hours, 2)
                for task in planner.all_tasks():
                    if task.due >= date(2026, 11, 21):
                        unmet = dict((t.task_id, h) for t, h in result.unmet).get(task.task_id, 0)
                        self.assertAlmostEqual(total.get(task.task_id, 0) + unmet, task.remaining, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
