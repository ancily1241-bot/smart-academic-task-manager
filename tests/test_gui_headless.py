"""This file contains tests for the GUI event handlers.

Tkinter windows cannot be displayed on a computer without a screen.
So, these tests use a small replacement for tkinter to test the GUI
functions without opening a window.

They check how the program handles tasks, errors, tables, undo and
export. The appearance of the window is checked separately using
the manual checklist in the report.

I acknowledge the use of Claude as a GenAI-assisted reviewer. It provided feedback
and suggestions for improving this file. I reviewed the suggestions,
checked the code, and tested it myself."""

import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


class Var:
    """Stand-in for tk.StringVar."""

    def __init__(self, value=""):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class Widget:
    """Stand-in widget: remembers table rows/text; every other call is a no-op."""

    def __init__(self, *args, **kwargs):
        self.rows, self.selected, self.text = {}, (), ""

    def __getattr__(self, name):
        return lambda *args, **kwargs: None

    def get_children(self):
        return tuple(self.rows)

    def delete(self, *args):
        if args and args[0] == "1.0":
            self.text = ""
        else:
            for item in args:
                self.rows.pop(item, None)

    def insert(self, parent, index=None, iid=None, values=None, **kwargs):
        if parent == "1.0":
            self.text = index
        else:
            self.rows[iid or str(len(self.rows))] = values

    def selection(self):
        return self.selected


def fake_modules(errors, answers):
    tk = types.ModuleType("tkinter")
    ttk = types.ModuleType("tkinter.ttk")
    box = types.ModuleType("tkinter.messagebox")
    files = types.ModuleType("tkinter.filedialog")
    tk.Tk = tk.Text = tk.Label = Widget
    tk.StringVar = Var
    for name in ("Style", "Progressbar", "Notebook", "Frame", "LabelFrame", "Label", "Entry",
                 "Combobox", "Button", "Treeview", "Scrollbar"):
        setattr(ttk, name, Widget)
    box.showerror = lambda title, message, parent=None: errors.append(message)
    box.askyesno = lambda *args, **kwargs: answers["yes"]
    files.asksaveasfilename = lambda **kwargs: answers["path"]
    files.askopenfilename = lambda **kwargs: answers["path"]
    tk.ttk, tk.messagebox, tk.filedialog = ttk, box, files
    return {"tkinter": tk, "tkinter.ttk": ttk, "tkinter.messagebox": box,
            "tkinter.filedialog": files}


class TestGui(unittest.TestCase):
    def setUp(self):
        self.errors, self.answers = [], {"yes": True, "path": ""}
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(sys.modules, fake_modules(self.errors, self.answers))
        patcher.start()
        self.addCleanup(patcher.stop)
        sys.modules.pop("gui_app", None)
        import gui_app
        self.addCleanup(sys.modules.pop, "gui_app", None)
        self.app = gui_app.StudyPlannerApp(os.path.join(self.dir.name, "none.json"))

    def tearDown(self):
        self.dir.cleanup()

    def fill(self, title, subject, due, hours, priority):
        app = self.app
        app.title_var.set(title)
        app.subject_var.set(subject)
        app.due_var.set(due)
        app.hours_var.set(hours)
        app.priority_var.set(priority)

    def add(self, *values):
        self.fill(*values)
        self.app.add_task()

    def test_t60_add_valid_task_updates_table(self):
        """T60 Normal: adding a valid task shows it in the table and clears the form."""
        self.add("Essay", "English", "2026-12-05", "4", "2")
        self.assertEqual(len(self.app.tree.rows), 1)
        self.assertEqual(self.app.tree.rows["1"][1], "Essay")
        self.assertEqual(self.app.title_var.get(), "")
        self.assertIn("Added task 1", self.app.status_var.get())

    def test_t61_invalid_task_shows_error_and_adds_nothing(self):
        """T61 Invalid: a bad date shows an error message box and the table stays empty."""
        self.add("Essay", "English", "31/12/2026", "4", "2")
        self.assertEqual(len(self.app.tree.rows), 0)
        self.assertIn("YYYY-MM-DD", self.errors[-1])

    def test_t62_edit_log_search_sort_delete(self):
        """T62 Normal: edit, log hours, search, change sort order and delete via the handlers."""
        self.add("Essay", "English", "2026-12-05", "4", "2")
        self.add("Maths", "Maths", "2026-12-10", "6", "3")
        app = self.app
        app.tree.selected = ("1",)
        app.on_select()
        app.title_var.set("Essay v2")
        app.edit_task()
        self.assertEqual(app.planner.get_task(1).title, "Essay v2")
        app.log_var.set("1.5")
        app.log_hours()
        self.assertEqual(app.planner.get_task(1).done_hours, 1.5)
        app.search_var.set("math")
        app.search()
        self.assertEqual(list(app.tree.rows), ["2"])
        app.show_all()
        app.sort_var.set("priority")
        app.refresh()
        self.assertEqual(list(app.tree.rows), ["2", "1"])
        app.tree.selected = ("2",)
        app.delete_task()
        self.assertNotIn(2, app.planner.tasks)

    def test_t63_delete_cancelled_and_nothing_selected(self):
        """T63 Boundary: answering No keeps the task; deleting with no selection shows an error."""
        self.add("Essay", "English", "2026-12-05", "4", "2")
        self.app.tree.selected = ("1",)
        self.answers["yes"] = False
        self.app.delete_task()
        self.assertIn(1, self.app.planner.tasks)
        self.app.tree.selected = ()
        self.app.delete_task()
        self.assertIn("Select a task", self.errors[-1])

    def test_t64_plan_algorithms_and_compare(self):
        """T64 Normal: Generate plan, choosing EDF, and Compare algorithms fill the plan box."""
        self.add("A high far", "X", "2026-11-24", "2", "3")
        self.add("B low near", "X", "2026-11-22", "2", "1")
        app = self.app
        app.daily_var.set("1")
        app.start_var.set("2026-11-21")
        app.strategy_var.set("Earliest deadline first")
        app.generate_plan()
        self.assertIn("B low near", app.plan_text.text)
        self.assertNotIn("WARNING", app.plan_text.text)
        app.compare_algorithms()
        self.assertIn("Weighted urgency", app.plan_text.text)

    def test_t65_plan_invalid_hours(self):
        """T65 Invalid: daily hours of 0 shows an error and does not change the plan box."""
        self.app.daily_var.set("0")
        self.app.generate_plan()
        self.assertTrue(self.errors)
        self.assertEqual(self.app.plan_text.text, "")

    def test_t66_undo_and_empty_undo(self):
        """T66 Normal: Undo removes the last added task; undo with nothing to undo shows an error."""
        self.add("Essay", "English", "2026-12-05", "4", "2")
        self.app.undo()
        self.assertEqual(len(self.app.tree.rows), 0)
        self.app.undo()
        self.assertIn("Nothing to undo", self.errors[-1])

    def test_t67_save_load_and_export(self):
        """T67 Normal: Save, Load and both CSV exports use the chosen file names."""
        self.add("Essay", "English", "2026-12-05", "4", "2")
        app = self.app
        app.path = os.path.join(self.dir.name, "saved.json")
        app.save()
        self.assertTrue(os.path.exists(app.path))
        self.answers["path"] = app.path
        app.planner.tasks.clear()
        app.load()
        self.assertEqual(len(app.planner.tasks), 1)
        self.answers["path"] = os.path.join(self.dir.name, "tasks.csv")
        app.export_tasks()
        self.assertTrue(os.path.exists(self.answers["path"]))
        app.daily_var.set("3")
        app.start_var.set("2026-11-21")
        self.answers["path"] = os.path.join(self.dir.name, "plan.csv")
        app.export_plan()
        self.assertTrue(os.path.exists(self.answers["path"]))

    def test_t68_row_colour_tags(self):
        """T68 Normal: rows are colour-tagged done / overdue / by priority."""
        self.add("Old", "S", "2000-01-02", "2", "3")
        self.add("Hi", "S", "2099-01-01", "2", "3")
        self.add("Lo", "S", "2099-01-01", "2", "1")
        self.add("Fin", "S", "2099-01-01", "1", "2")
        self.app.tree.selected = ("4",)
        self.app.log_var.set("1")
        self.app.log_hours()
        original_insert = self.app.tree.insert

        def record(parent, index=None, iid=None, values=None, tags=None, **kw):
            seen[iid] = tags
            return original_insert(parent, index, iid=iid, values=values)

        seen = {}
        self.app.tree.insert = record
        self.app.refresh()
        self.assertEqual({k: v[0] for k, v in seen.items()},
                         {"1": "overdue", "2": "high", "3": "low", "4": "done"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
