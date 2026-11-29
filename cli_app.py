"""This file runs the study planner using a text-based interface.

I acknowledge the use of Claude as a GenAI-assisted reviewer. It provided feedback
and suggestions for improving this file. I reviewed the suggestions,
checked the code, and tested it myself."""
import sys
from datetime import date

from planner_core import (PRIORITY_LABELS, SORT_KEYS, STRATEGIES, StorageError,
                          StudyPlanner, TaskNotFoundError, ValidationError, due_status,
                          export_plan_csv, format_comparison, format_plan)

DEFAULT_FILE = "study_data.json"

MENU = """
===== Smart Academic Task Manager =====
 1. Add task               8. Progress summary
 2. View tasks             9. Save
 3. Search tasks          10. Load
 4. Edit task             11. Undo last change
 5. Delete task           12. Compare plan algorithms
 6. Log study hours       13. Export plan to CSV
 7. Generate study plan   14. Export tasks to CSV
 0. Exit
"""


def ask(prompt: str, parser=None, allow_blank: bool = False):
    """Ask the user for input and check it."""


    while True:
        text = input(prompt).strip()
        if not text and allow_blank:
            return None
        try:
            return parser(text) if parser else text
        except ValidationError as exc:
            print(f"  ! {exc}")


def print_tasks(tasks) -> None:
    """Show the list of tasks."""

    if not tasks:
        print("No tasks to show.")
        return
    today = date.today()
    print(f"{'ID':>3}  {'Title':<24} {'Subject':<14} {'Due':<10} {'Pri':<6} "
          f"{'Done/Est':>10}  Status")
    print("-" * 96)
    for task in tasks:
        title = task.title if len(task.title) <= 24 else task.title[:21] + "..."
        subject = task.subject if len(task.subject) <= 14 else task.subject[:11] + "..."
        progress = f"{task.done_hours:g}/{task.est_hours:g}h"
        print(f"{task.task_id:>3}  {title:<24} {subject:<14} {task.due!s:<10} "
              f"{PRIORITY_LABELS[task.priority]:<6} {progress:>10}  {due_status(task, today)}")


def check_valid(parser):
    """Check the input and return it if it is correct."""

    def inner(text):
        """Check the text using the given parser."""

        parser(text)
        return text
    return inner


def add_task(planner: StudyPlanner) -> None:
    """Add a new task by asking the user for details."""

    from planner_core import (MAX_SUBJECT_LEN, MAX_TITLE_LEN, clean_text, parse_date,
                              parse_hours, parse_priority)
    title = ask("Title: ", lambda s: clean_text(s, "Title", MAX_TITLE_LEN))
    subject = ask("Subject: ", lambda s: clean_text(s, "Subject", MAX_SUBJECT_LEN))
    due = ask("Due date (YYYY-MM-DD): ", check_valid(parse_date))
    hours = ask("Estimated hours: ", check_valid(parse_hours))
    priority = ask("Priority (1=Low, 2=Medium, 3=High): ", check_valid(parse_priority))
    task = planner.add_task(title, subject, due, hours, priority)
    print(f"Added task {task.task_id}: {task.title}")


def view_tasks(planner: StudyPlanner) -> None:
    """Show all tasks in the selected order."""

    print(f"Sort by ({', '.join(SORT_KEYS)}) [default: due]: ", end="")
    key = input().strip().lower() or "due"
    try:
        print_tasks(planner.sort_tasks(planner.all_tasks(), key))
    except ValidationError as exc:
        print(f"  ! {exc}")


def search_tasks(planner: StudyPlanner) -> None:
    """Search for a task using its title or subject."""

    try:
        print_tasks(planner.search(input("Search for: ")))
    except ValidationError as exc:
        print(f"  ! {exc}")


def pick_task_id(planner: StudyPlanner):
    """Ask the user to enter a task ID."""

    while True:
        text = input("Task id (blank to cancel): ").strip()
        if not text:
            return None
        try:
            return planner.get_task(text).task_id
        except TaskNotFoundError as exc:
            print(f"  ! {exc}")


def edit_task(planner: StudyPlanner) -> None:
    """Let the user change the task details."""

    task_id = pick_task_id(planner)
    if task_id is None:
        return
    print("Press Enter to keep the current value.")
    task = planner.get_task(task_id)
    fields = {}
    for name, label, current in (
            ("title", "Title", task.title), ("subject", "Subject", task.subject),
            ("due", "Due date", task.due), ("est_hours", "Estimated hours", task.est_hours),
            ("priority", "Priority 1-3", task.priority),
    ):
        text = input(f"{label} [{current}]: ").strip()
        if text:
            fields[name] = text
    try:
        planner.edit_task(task_id, **fields)
        print("Task updated.")
    except ValidationError as exc:
        print(f"  ! {exc} (no changes were made)")


def delete_task(planner: StudyPlanner) -> None:
    """Delete a task after asking the user."""

    task_id = pick_task_id(planner)
    if task_id is None:
        return
    task = planner.get_task(task_id)
    if input(f"Delete '{task.title}'? (y/n): ").strip().lower() == "y":
        planner.delete_task(task_id)
        print("Deleted.")
    else:
        print("Cancelled.")


def log_hours(planner: StudyPlanner) -> None:
    """Save the study hours for a task."""
    task_id = pick_task_id(planner)
    if task_id is None:
        return
    try:
        task = planner.log_hours(task_id, input("Hours studied: "))
        print(f"Logged. {task.title}: {task.done_hours:g}/{task.est_hours:g} h "
              f"({task.percent_done:g}%).")
    except ValidationError as exc:
        print(f"  ! {exc}")


def ask_plan_settings(with_strategy: bool = True) -> tuple:
    """Ask for the details needed to make a study plan."""

    daily = input("Study hours available per day [3]: ").strip() or "3"
    start = input("Start date YYYY-MM-DD [today]: ").strip()
    strategy = "weighted"
    if with_strategy:
        keys = list(STRATEGIES)
        for number, key in enumerate(keys, start=1):
            print(f"  {number}. {STRATEGIES[key]}")
        choice = input("Algorithm [1]: ").strip() or "1"
        if choice not in [str(n) for n in range(1, len(keys) + 1)]:
            raise ValidationError("Please choose one of the algorithm numbers shown.")
        strategy = keys[int(choice) - 1]
    return daily, start, strategy


def show_plan(planner: StudyPlanner) -> None:
    """Create and show the study plan."""

    try:
        daily, start, strategy = ask_plan_settings()
        print()
        print(format_plan(planner.make_plan(daily, start, strategy=strategy)))
    except ValidationError as exc:
        print(f"  ! {exc}")


def compare_algorithms(planner: StudyPlanner) -> None:
    """Compare the two planning methods."""

    try:
        daily, start, _ = ask_plan_settings(with_strategy=False)
        print()
        print(format_comparison(planner.compare(daily, start)))
    except ValidationError as exc:
        print(f"  ! {exc}")


def export_plan(planner: StudyPlanner) -> None:
    """Export the study plan to a CSV file."""

    try:
        daily, start, strategy = ask_plan_settings()
        path = input("CSV file name [study_plan.csv]: ").strip() or "study_plan.csv"
        rows = export_plan_csv(planner.make_plan(daily, start, strategy=strategy), path)
        print(f"Exported {rows} plan row(s) to {path}.")
    except (ValidationError, StorageError) as exc:
        print(f"  ! {exc}")


def export_tasks(planner: StudyPlanner) -> None:
    """Export all tasks to a CSV file."""

    path = input("CSV file name [tasks.csv]: ").strip() or "tasks.csv"
    try:
        print(f"Exported {planner.export_tasks_csv(path)} task(s) to {path}.")
    except StorageError as exc:
        print(f"  ! {exc}")


def undo_change(planner: StudyPlanner) -> None:
    """Undo the last change made by the user."""

    try:
        print(f"Undid: {planner.undo()}.")
    except ValidationError as exc:
        print(f"  ! {exc}")


def show_progress(planner: StudyPlanner) -> None:
    """Show how much study work is completed."""

    summary = planner.get_subject_summary()
    if not summary:
        print("No tasks yet.")
        return
    print(f"{'Subject':<16} {'Tasks':>5} {'Done/Est (h)':>14} {'Progress':>9}")
    print("-" * 48)
    for subject in sorted(summary, key=str.lower):
        row = summary[subject]
        print(f"{subject:<16} {row['tasks']:>5} {row['done']:>6g}/{row['est']:<7g} "
              f"{row['percent']:>8g}%")
    print(f"\nOverall progress: {planner.get_overall_percent():g}%")


def save_data(planner: StudyPlanner, path: str) -> None:
    """Save the planner data to a file."""

    try:
        planner.save(path)
        print(f"Saved to {path}.")
    except StorageError as exc:
        print(f"  ! {exc}")


def load_data(planner: StudyPlanner, path: str) -> None:
    """Load the planner data from a file."""

    try:
        print(f"Loaded {planner.load(path)} task(s) from {path}.")
    except StorageError as exc:
        print(f"  ! {exc}")


def main(argv=None) -> None:
    """Run the Smart Academic Task Manager program."""
    argv = sys.argv[1:] if argv is None else argv
    path = argv[0] if argv else DEFAULT_FILE
    planner = StudyPlanner()
    try:
        with open(path, encoding="utf-8"):
            pass
        load_data(planner, path)
    except OSError:
        print(f"Starting with an empty planner (no file '{path}' yet).")

    actions = {
        "1": add_task, "2": view_tasks, "3": search_tasks, "4": edit_task,
        "5": delete_task, "6": log_hours, "7": show_plan, "8": show_progress,
        "11": undo_change, "12": compare_algorithms, "13": export_plan,
        "14": export_tasks,
    }
    try:
        while True:
            print(MENU)
            choice = input("Choose an option: ").strip()
            if choice in actions:
                actions[choice](planner)
            elif choice == "9":
                save_data(planner, path)
            elif choice == "10":
                load_data(planner, path)
            elif choice == "0":
                if input("Save before exiting? (y/n): ").strip().lower() == "y":
                    save_data(planner, path)
                print("Goodbye - happy studying!")
                return
            else:
                print("  ! Please choose a number from the menu.")
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed - exiting without saving.")


if __name__ == "__main__":
    main()
