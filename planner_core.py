"""This file contains the main functions of the study planner.

I acknowledge the use of Claude (Claude Sonnet 5.5, Anthropic,
https://claude.ai) as a GenAI-assisted reviewer. It provided feedback
and suggestions for improving this file. I reviewed the suggestions,
checked the code, and tested it myself.
"""
from __future__ import annotations

import copy
import csv
import heapq
import json
import math
import os
import tempfile
from datetime import date, datetime, timedelta
from collections import deque
from dataclasses import dataclass

PRIORITY_LABELS = {1: "Low", 2: "Medium", 3: "High"}
SORT_KEYS = ("due", "priority", "title", "subject", "remaining")
MAX_TITLE_LEN = 60
MAX_SUBJECT_LEN = 30
MAX_TASK_HOURS = 200.0
MIN_DATE = date(2000, 1, 1)
MAX_DATE = date(2100, 12, 31)
DATE_FORMAT = "%Y-%m-%d"
FILE_VERSION = 1
EPSILON = 0.001
UNDO_LIMIT = 20
STRATEGIES = {"weighted": "Weighted urgency", "edf": "Earliest deadline first"}

class ValidationError(ValueError):
    """Shows an error when the user enters invalid input."""
    pass

class TaskNotFoundError(LookupError):
    """Shows an error when the task id does not exist."""
    pass


class StorageError(OSError):
    """Shows an error when saving or loading a file goes wrong."""
    pass

def parse_date(text) -> date:
    """Change text like 2026-12-10 into a date, or show an error."""
    try:
        parsed = datetime.strptime(str(text).strip(), DATE_FORMAT).date()
    except ValueError:
        raise ValidationError(
            "Date must be a real date in YYYY-MM-DD format, e.g. 2026-12-03."
        ) from None
    if not MIN_DATE <= parsed <= MAX_DATE:
        raise ValidationError(f"Date must be between {MIN_DATE} and {MAX_DATE}.")
    return parsed

def parse_hours(text, maximum: float = MAX_TASK_HOURS) -> float:
    """Change text into hours (more than 0), or show an error."""
    try:
        value = float(str(text).strip())
    except ValueError:
        raise ValidationError("Hours must be a number, e.g. 2.5.") from None
    if not math.isfinite(value) or value <= 0:
        raise ValidationError("Hours must be greater than 0.")
    if value > maximum:
        raise ValidationError(f"Hours must not be more than {maximum:g}.")
    return round(value, 2)

def parse_priority(text) -> int:
    """Check priority is 1, 2 or 3 and return it."""
    try:
        value = int(str(text).strip())
    except ValueError:
        raise ValidationError("Priority must be 1 (Low), 2 (Medium) or 3 (High).") from None
    if value not in PRIORITY_LABELS:
        raise ValidationError("Priority must be 1 (Low), 2 (Medium) or 3 (High).")
    return value

def clean_text(text, field_name: str, max_len: int) -> str:
    """Remove extra spaces and check the text is not empty or too long."""
    value = str(text).strip()
    if not value:
        raise ValidationError(f"{field_name} cannot be empty.")
    if len(value) > max_len:
        raise ValidationError(f"{field_name} must be at most {max_len} characters.")
    return value

@dataclass
class Task:
    """One study task with title, subject, due date, hours and priority."""
    task_id: int
    title: str
    subject: str
    due: date
    est_hours: float
    priority: int
    done_hours: float = 0.0

    @property
    def remaining(self) -> float:
        """Hours still left to study."""

        return round(max(self.est_hours - self.done_hours, 0.0), 2)

    @property
    def is_done(self) -> bool:
        """True if no hours are left."""

        return self.remaining <= EPSILON

    @property
    def percent_done(self) -> float:
        """Shows how much of the task is completed as a percentage."""

        return round(100.0 * min(self.done_hours, self.est_hours) / self.est_hours, 1)

    def to_dict(self) -> dict:
        """Turn the task into a dictionary so it can be saved."""

        return {
            "task_id": self.task_id,
            "title": self.title,
            "subject": self.subject,
            "due": self.due.strftime(DATE_FORMAT),
            "est_hours": self.est_hours,
            "priority": self.priority,
            "done_hours": self.done_hours,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Task":
        """Make a task again from saved data and check it."""


        try:
            task = cls(
                task_id=int(data["task_id"]),
                title=clean_text(data["title"], "Title", MAX_TITLE_LEN),
                subject=clean_text(data["subject"], "Subject", MAX_SUBJECT_LEN),
                due=parse_date(data["due"]),
                est_hours=parse_hours(data["est_hours"]),
                priority=parse_priority(data["priority"]),
                done_hours=float(data.get("done_hours", 0.0)),
            )
        except (KeyError, TypeError) as exc:
            raise ValidationError(f"Saved task is missing or has bad data: {exc}") from None
        if task.done_hours < 0 or not math.isfinite(task.done_hours):
            raise ValidationError("Saved task has invalid done_hours.")
        return task


def due_status(task: Task, today: date) -> str:
    """Show if the task is due today, due later or overdue."""

    if task.is_done:
        return "Done"
    days = (task.due - today).days
    if days < 0:
        return f"OVERDUE by {-days} day(s)"
    if days == 0:
        return "Due today"
    return f"Due in {days} day(s)"



def merge_sort(items: list, key, reverse: bool = False) -> list:
    """Sort the items using merge sort."""


    if len(items) <= 1:
        return list(items)
    mid = len(items) // 2
    left = merge_sort(items[:mid], key, reverse)
    right = merge_sort(items[mid:], key, reverse)
    merged, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        left_key, right_key = key(left[i]), key(right[j])
        take_left = (left_key >= right_key) if reverse else (left_key <= right_key)
        if take_left:
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1
    merged.extend(left[i:])
    merged.extend(right[j:])
    return merged

def urgency(task: Task, remaining: float, day: date) -> float:
    """Calculate how urgent a task is."""


    days_left = max((task.due - day).days + 1, 1)
    return task.priority * remaining / days_left

@dataclass
class PlanResult:
    """Store the result of the study plan."""


    days: dict
    unmet: list
    overdue: list
    daily_hours: float

def queue_key(strategy: str, task: Task, remaining: float, day: date) -> tuple:
    """Choose the order for the tasks."""


    if strategy == "edf":
        return (task.due.toordinal(), -task.priority, task.task_id)
    return (-urgency(task, remaining, day), task.due.toordinal(), task.task_id)

def generate_plan(tasks, start: date, daily_hours: float,
                  session_hours: float = 2.0, strategy: str = "weighted") -> PlanResult:
    """Make a study plan based on the tasks and available hours."""

    if strategy not in STRATEGIES:
        raise ValidationError(f"Algorithm must be one of: {', '.join(STRATEGIES)}.")
    if not 0 < daily_hours <= 24:
        raise ValidationError("Daily study hours must be more than 0 and at most 24.")
    if not 0 < session_hours <= daily_hours:
        raise ValidationError("Session length must be more than 0 and no more than daily hours.")

    overdue = [task for task in tasks if not task.is_done and task.due < start]
    active = [task for task in tasks if not task.is_done and task.due >= start]
    remaining = {task.task_id: task.remaining for task in active}
    by_id = {task.task_id: task for task in active}
    plan: dict = {}

    if active:
        last_day = max(task.due for task in active)
        day = start
        while day <= last_day and any(r > EPSILON for r in remaining.values()):
            capacity = daily_hours
            heap = [(queue_key(strategy, by_id[i], r, day), i)
                    for i, r in remaining.items() if r > EPSILON and by_id[i].due >= day]
            heapq.heapify(heap)
            todays: dict = {}
            while heap and capacity > EPSILON:
                _, tid = heapq.heappop(heap)
                chunk = round(min(session_hours, remaining[tid], capacity), 2)
                todays[tid] = round(todays.get(tid, 0.0) + chunk, 2)
                remaining[tid] = round(remaining[tid] - chunk, 2)
                capacity = round(capacity - chunk, 2)
                if remaining[tid] > EPSILON:
                    key = queue_key(strategy, by_id[tid], remaining[tid], day)
                    heapq.heappush(heap, (key, tid))
            if todays:
                plan[day] = [(by_id[i], h) for i, h in todays.items()]
            day += timedelta(days=1)

    unmet = [(by_id[i], r) for i, r in remaining.items() if r > EPSILON]
    return PlanResult(plan, unmet, overdue, daily_hours)


def plan_summary(result: PlanResult) -> dict:
    """Show a summary of the study plan."""


    return {
        "days_used": len(result.days),
        "hours_planned": round(sum(h for e in result.days.values() for _, h in e), 2),
        "hours_unmet": round(sum(h for _, h in result.unmet), 2),
        "tasks_unmet": len(result.unmet),
        "overdue": len(result.overdue),
    }
def compare_plans(tasks, start: date, daily_hours: float, session_hours: float = 2.0) -> dict:
    """Compare the two study planning methods."""


    return {name: plan_summary(generate_plan(tasks, start, daily_hours, session_hours, name))
            for name in STRATEGIES}

def format_comparison(comparison: dict) -> str:
    """Show the comparison in a readable format."""


    lines = [f"{'Algorithm':<26}{'Days used':>10}{'Hours planned':>15}"
             f"{'Hours unmet':>13}{'Tasks late':>12}", "-" * 76]
    for name, row in comparison.items():
        lines.append(f"{STRATEGIES[name]:<26}{row['days_used']:>10}{row['hours_planned']:>15g}"
                     f"{row['hours_unmet']:>13g}{row['tasks_unmet']:>12}")
    best = min(comparison, key=lambda n: (comparison[n]["hours_unmet"], comparison[n]["days_used"]))
    lines.append("")
    if len({row["hours_unmet"] for row in comparison.values()}) == 1:
        lines.append("Both algorithms fit the same amount of work before the deadlines.")
    else:
        lines.append(f"Fewest missed hours: {STRATEGIES[best]}.")
    return "\n".join(lines)

def _csv_safe(value) -> str:
    """Make text safe to write into a CSV file."""


    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text

def export_plan_csv(result: PlanResult, path: str) -> int:
    """Save the study plan details in a CSV file."""


    rows = 0
    try:
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["Date", "Task ID", "Title", "Subject", "Hours", "Due", "Priority"])
            for day in sorted(result.days):
                for task, hours in result.days[day]:
                    writer.writerow([day.isoformat(), task.task_id, _csv_safe(task.title),
                                     _csv_safe(task.subject), f"{hours:g}", task.due.isoformat(),
                                     PRIORITY_LABELS[task.priority]])
                    rows += 1
    except OSError as exc:
        raise StorageError(f"Could not export to {path}: {exc}") from None
    return rows


def format_plan(result: PlanResult) -> str:
    """Show the study plan in a readable format."""

    lines = []
    if not result.days and not result.overdue:
        return "Nothing to plan - there are no unfinished tasks."
    for day in sorted(result.days):
        entries = result.days[day]
        total = sum(h for _, h in entries)
        lines.append(f"{day.strftime('%a %d %b %Y')}  ({total:g} h)")
        for task, hours in entries:
            lines.append(f"    {hours:g} h  {task.title}  [{task.subject}]  due {task.due}")
    if result.unmet:
        lines.append("")
        lines.append("WARNING - not enough time before the deadline:")
        for task, hours in result.unmet:
            lines.append(f"    {task.title}: {hours:g} h cannot be fitted before {task.due}")
    if result.overdue:
        lines.append("")
        lines.append("Overdue (not scheduled - edit the due date to include them):")
        for task in result.overdue:
            lines.append(f"    {task.title}  was due {task.due}")
    return "\n".join(lines)

class StudyPlanner:
    """Handle the tasks in the study planner."""


    def __init__(self) -> None:
        """Set up an empty task list and undo history."""

        self.tasks: dict[int, Task] = {}
        self._next_id = 1
        self._undo: deque = deque(maxlen=UNDO_LIMIT)
    def _checkpoint(self, label: str) -> None:
        """Save the current tasks before making changes."""

        self._undo.append((label, copy.deepcopy(self.tasks), self._next_id))

    @property
    def undo_label(self):
        """Show the last change that can be undone."""

        return self._undo[-1][0] if self._undo else None

    def undo(self) -> str:
        """Undo the last change made to the tasks."""

        if not self._undo:
            raise ValidationError("Nothing to undo.")
        label, snapshot, next_id = self._undo.pop()
        self.tasks, self._next_id = snapshot, next_id
        return label

    def add_task(self, title, subject, due, est_hours, priority) -> Task:
        """Add a new task to the planner."""

        task = Task(
            task_id=self._next_id,
            title=clean_text(title, "Title", MAX_TITLE_LEN),
            subject=clean_text(subject, "Subject", MAX_SUBJECT_LEN),
            due=parse_date(due),
            est_hours=parse_hours(est_hours),
            priority=parse_priority(priority),
        )
        self._checkpoint(f"add '{task.title}'")
        self.tasks[task.task_id] = task
        self._next_id += 1
        return task

    def get_task(self, task_id) -> Task:
        """Find a task using its ID."""

        try:
            return self.tasks[int(task_id)]
        except (KeyError, ValueError, TypeError):
            raise TaskNotFoundError(f"No task with id {task_id!r}.") from None

    def edit_task(self, task_id, title=None, subject=None, due=None,
                  est_hours=None, priority=None) -> Task:
        """Change the details of an existing task."""

        task = self.get_task(task_id)
        new = {
            "title": task.title if title is None else clean_text(title, "Title", MAX_TITLE_LEN),
            "subject": (task.subject if subject is None
                        else clean_text(subject, "Subject", MAX_SUBJECT_LEN)),
            "due": task.due if due is None else parse_date(due),
            "est_hours": task.est_hours if est_hours is None else parse_hours(est_hours),
            "priority": task.priority if priority is None else parse_priority(priority),
        }
        self._checkpoint(f"edit '{task.title}'")
        for name, value in new.items():
            setattr(task, name, value)
        return task

    def delete_task(self, task_id) -> Task:
        """Remove a task from the planner."""

        task = self.get_task(task_id)
        self._checkpoint(f"delete '{task.title}'")
        del self.tasks[task.task_id]
        return task

    def log_hours(self, task_id, hours) -> Task:
        """Add the hours spent on a task."""

        task = self.get_task(task_id)
        amount = parse_hours(hours)
        self._checkpoint(f"log hours on '{task.title}'")
        task.done_hours = round(min(task.done_hours + amount, task.est_hours), 2)
        return task

    def all_tasks(self) -> list:
        """Get all the tasks from the planner."""

        return list(self.tasks.values())

    def search(self, keyword: str) -> list:
        """Find tasks using their title or subject."""

        needle = str(keyword).strip().lower()
        if not needle:
            raise ValidationError("Search text cannot be empty.")
        return [task for task in self.tasks.values()
                if needle in task.title.lower() or needle in task.subject.lower()]

    @staticmethod
    def sort_tasks(tasks: list, sort_key: str = "due", reverse: bool = False) -> list:
        """Arrange the tasks in the selected order."""

        keys = {
            "due": lambda task: task.due,
            "priority": lambda task: task.priority,
            "title": lambda task: task.title.lower(),
            "subject": lambda task: (task.subject.lower(), task.title.lower()),
            "remaining": lambda task: task.remaining,
        }
        if sort_key not in keys:
            raise ValidationError(f"Sort key must be one of: {', '.join(SORT_KEYS)}.")
        if sort_key == "priority":
            reverse = not reverse
        return merge_sort(tasks, keys[sort_key], reverse)

    def get_subject_summary(self) -> dict:
        """Show task details for each subject."""

        summary: dict = {}
        for task in self.tasks.values():
            row = summary.setdefault(task.subject, {"tasks": 0, "est": 0.0, "done": 0.0})
            row["tasks"] += 1
            row["est"] += task.est_hours
            row["done"] += min(task.done_hours, task.est_hours)
        for row in summary.values():
            row["est"] = round(row["est"], 2)
            row["done"] = round(row["done"], 2)
            row["percent"] = round(100.0 * row["done"] / row["est"], 1)
        return summary

    def get_overall_percent(self) -> float:
        """Calculate the total work completed."""

        est = sum(task.est_hours for task in self.tasks.values())
        done = sum(min(task.done_hours, task.est_hours) for task in self.tasks.values())
        return round(100.0 * done / est, 1) if est else 0.0
    def _plan_inputs(self, daily_hours, start, session_hours):
        """Check the hours and date before making a plan."""

        daily = parse_hours(daily_hours, maximum=24)
        start_day = date.today() if start in (None, "") else parse_date(start)
        session = min(parse_hours(session_hours, maximum=24), daily)
        return start_day, daily, session

    def make_plan(self, daily_hours, start=None, session_hours=2.0,
                  strategy="weighted") -> PlanResult:
        """Create a study plan using the available tasks."""

        start_day, daily, session = self._plan_inputs(daily_hours, start, session_hours)
        return generate_plan(self.all_tasks(), start_day, daily, session, strategy)

    def compare(self, daily_hours, start=None, session_hours=2.0) -> dict:
        """Compare both study planning methods."""

        start_day, daily, session = self._plan_inputs(daily_hours, start, session_hours)
        return compare_plans(self.all_tasks(), start_day, daily, session)

    def export_tasks_csv(self, path: str) -> int:
        """Save all task details in a CSV file."""

        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["ID", "Title", "Subject", "Due", "Priority",
                                 "Estimated hours", "Done hours", "Remaining hours"])
                for task in self.all_tasks():
                    writer.writerow([task.task_id, _csv_safe(task.title), _csv_safe(task.subject),
                                     task.due.isoformat(), PRIORITY_LABELS[task.priority],
                                     f"{task.est_hours:g}", f"{task.done_hours:g}",
                                     f"{task.remaining:g}"])
        except OSError as exc:
            raise StorageError(f"Could not export to {path}: {exc}") from None
        return len(self.tasks)

    def save(self, path: str) -> None:
        """Save the tasks to a file."""

        payload = {"version": FILE_VERSION, "next_id": self._next_id,
                   "tasks": [task.to_dict() for task in self.tasks.values()]}
        directory = os.path.dirname(os.path.abspath(path))
        try:
            temp_fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
            with os.fdopen(temp_fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2)
            os.replace(tmp_path, path)
        except OSError as exc:
            raise StorageError(f"Could not save to {path}: {exc}") from None

    def load(self, path: str) -> int:
        """Load the saved tasks from a file."""
        try:
            with open(path, "r", encoding="utf-8") as handle:
                payload = json.load(handle)
            raw_tasks = payload["tasks"]
            loaded = {}
            for item in raw_tasks:
                task = Task.from_dict(item)
                if task.task_id in loaded:
                    raise ValidationError(f"Duplicate task id {task.task_id} in file.")
                loaded[task.task_id] = task
        except FileNotFoundError:
            raise StorageError(f"File not found: {path}") from None
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValidationError) as exc:
            raise StorageError(f"Could not read {path}: {exc}") from None
        self.tasks = loaded
        self._undo.clear()
        highest = max(loaded, default=0)
        try:
            saved_next = int(payload.get("next_id", 0))
        except (TypeError, ValueError):
            saved_next = 0
        self._next_id = max(highest + 1, saved_next)
        return len(loaded)
