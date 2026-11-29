"""This file runs the study planner using a graphical interface.

I acknowledge the use of Claude (Claude Sonnet 5.5, Anthropic,
https://claude.ai) as a GenAI-assisted reviewer. It provided feedback
and suggestions for improving this file. I reviewed the suggestions,
checked the code, and tested it myself."""
import sys
from datetime import date
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from planner_core import (PRIORITY_LABELS, SORT_KEYS, STRATEGIES, StorageError,
                          StudyPlanner, TaskNotFoundError, ValidationError, due_status,
                          export_plan_csv, format_comparison, format_plan)

DEFAULT_FILE = "study_data.json"
COLUMNS = ("id", "title", "subject", "due", "priority", "progress", "status")
HEADINGS = {"id": "ID", "title": "Title", "subject": "Subject", "due": "Due",
            "priority": "Priority", "progress": "Done / Est (h)", "status": "Status"}
WIDTHS = {"id": 40, "title": 200, "subject": 110, "due": 90, "priority": 70,
          "progress": 100, "status": 140}

PALETTE = {
    "bg": "#FDF6FA",
    "text": "#4A4458",
    "muted": "#8A8798",
    "lavender": "#E3D7F5",
    "lavender_dark": "#CDB9EC",
    "accent": "#8E7CC3",
    "sky": "#DCEBFA",
    "mint": "#D3F0E0",
    "mint_dark": "#B5E3CB",
    "rose": "#FFD6DE",
    "rose_dark": "#FFBFCB",
    "select": "#CFE0F7",
    "border": "#CDB9EC",
}
ROW_COLOURS = {
    "high": ("#FFD9E0", "#4A4458"),
    "medium": ("#FFF1C9", "#4A4458"),
    "low": ("#D9F2E3", "#4A4458"),
    "done": ("#E6E6EE", "#8A8798"),
    "overdue": ("#FFB8C0", "#7A1F2E"),
}
LEGEND = (("High", "high"), ("Medium", "medium"), ("Low", "low"),
          ("Done", "done"), ("Overdue", "overdue"))


class StudyPlannerApp(tk.Tk):
    """Main window of the Smart Academic Task Manager."""


    def __init__(self, path: str = DEFAULT_FILE) -> None:
        """Set up the window and load the planner."""

        super().__init__()
        self.tree = None
        self.empty_label = None
        self.plan_text = None
        self.summary_tree = None
        self.stats_var = None
        self.overall_var = None
        self.overall_bar = None
        self.title("Smart Academic Task Manager")
        self.geometry("980x700")
        self.configure(bg=PALETTE["bg"])
        self.minsize(820, 560)
        self.planner = StudyPlanner()
        self.path = path
        self.selected_id = None
        self.displayed = None

        self.title_var = tk.StringVar()
        self.subject_var = tk.StringVar()
        self.due_var = tk.StringVar()
        self.hours_var = tk.StringVar()
        self.priority_var = tk.StringVar(value="2")
        self.search_var = tk.StringVar()
        self.sort_var = tk.StringVar(value="due")
        self.log_var = tk.StringVar()
        self.daily_var = tk.StringVar(value="3")
        self.start_var = tk.StringVar(value=date.today().isoformat())
        self.strategy_var = tk.StringVar(value=STRATEGIES["weighted"])
        self.status_var = tk.StringVar(value="Ready.")

        self._build_widgets()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.bind_all("<Control-z>", lambda _e: self.undo())
        self.bind_all("<Control-s>", lambda _e: self.save())
        self._try_autoload()
        self.refresh()

    def _apply_theme(self) -> None:
        """Set the colours and style of the app."""

        pal = PALETTE
        style = ttk.Style(self)
        style.theme_use("clam")
        base = ("Segoe UI", 10)
        style.configure(".", background=pal["bg"], foreground=pal["text"], font=base)
        style.configure("TFrame", background=pal["bg"])
        style.configure("TLabel", background=pal["bg"], foreground=pal["text"])
        style.configure("Title.TLabel", font=("Segoe UI", 22, "bold"), foreground=pal["accent"])
        style.configure("Subtitle.TLabel", font=("Segoe UI", 10, "italic"), foreground=pal["muted"])
        style.configure("Status.TLabel", background=pal["lavender"], padding=(8, 4))
        style.configure("TLabelframe", background=pal["bg"], bordercolor=pal["border"])
        style.configure("TLabelframe.Label", background=pal["bg"], foreground=pal["accent"],
                        font=("Segoe UI", 10, "bold"))
        for name, normal, hover in (("TButton", pal["lavender"], pal["lavender_dark"]),
                                    ("Primary.TButton", pal["mint"], pal["mint_dark"]),
                                    ("Danger.TButton", pal["rose"], pal["rose_dark"])):
            style.configure(name, background=normal, foreground=pal["text"], padding=(10, 5),
                            borderwidth=0, focusthickness=0, relief="flat")
            style.map(name, background=[("pressed", hover), ("active", hover)])
        style.configure("TNotebook", background=pal["bg"], borderwidth=0)
        style.configure("TNotebook.Tab", background=pal["sky"], foreground=pal["text"],
                        padding=(18, 7), font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", pal["lavender"])])
        style.configure("Treeview", background="white", fieldbackground="white",
                        foreground=pal["text"], rowheight=28, borderwidth=0)
        style.map("Treeview", background=[("selected", pal["select"])],
                  foreground=[("selected", pal["text"])])
        style.configure("Treeview.Heading", background=pal["lavender"], foreground=pal["text"],
                        font=("Segoe UI", 10, "bold"), relief="flat", padding=(4, 5))
        style.map("Treeview.Heading", background=[("active", pal["lavender_dark"])])
        style.configure("TEntry", fieldbackground="white", bordercolor=pal["border"])
        style.configure("TCombobox", fieldbackground="white", background=pal["lavender"],
                        bordercolor=pal["border"], arrowcolor=pal["accent"])
        style.configure("Vertical.TScrollbar", background=pal["lavender"],
                        troughcolor=pal["bg"], bordercolor=pal["bg"], arrowcolor=pal["accent"])
        style.configure("Pastel.Horizontal.TProgressbar", troughcolor="#EDE7F6",
                        background="#95D5B2", bordercolor=pal["bg"], thickness=20)

    def _build_widgets(self) -> None:
        """Create the main parts of the window."""

        self._apply_theme()
        header = ttk.Frame(self)
        header.pack(fill="x", padx=14, pady=(10, 0))
        ttk.Label(
            header,
            text="Smart Academic Task Manager",
            style="Title.TLabel"
        ).pack(anchor="w")

        ttk.Label(
            header,
            text="Track assignments, manage deadlines and monitor progress.",
            style="Subtitle.TLabel"
        ).pack(anchor="w")
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=8, pady=(8, 0))
        self.tasks_tab = ttk.Frame(notebook)
        self.plan_tab = ttk.Frame(notebook)
        self.progress_tab = ttk.Frame(notebook)
        notebook.add(self.tasks_tab, text="Tasks")
        notebook.add(self.plan_tab, text="Study Plan")
        notebook.add(self.progress_tab, text="Progress")
        notebook.bind("<<NotebookTabChanged>>", lambda _e: self.refresh_progress())
        self._build_tasks_tab()
        self._build_plan_tab()
        self._build_progress_tab()
        ttk.Label(self, textvariable=self.status_var, style="Status.TLabel",
                  anchor="w").pack(fill="x", side="bottom", padx=8, pady=8)

    def _build_tasks_tab(self) -> None:
        """Create the tab for adding and managing tasks."""

        form = ttk.LabelFrame(self.tasks_tab, text="Task details")
        form.pack(fill="x", padx=6, pady=6)
        fields = (("Title", self.title_var, 30), ("Subject", self.subject_var, 16),
                  ("Due (YYYY-MM-DD)", self.due_var, 12), ("Est. hours", self.hours_var, 8))
        for col, (label, var, width) in enumerate(fields):
            ttk.Label(form, text=label).grid(row=0, column=col, sticky="w", padx=4)
            entry = ttk.Entry(form, textvariable=var, width=width)
            entry.grid(row=1, column=col, padx=4, pady=(0, 4), sticky="w")
            entry.bind("<Return>", lambda _e: self.add_task())  # Enter adds the task
        ttk.Label(form, text="Priority").grid(row=0, column=4, sticky="w", padx=4)
        ttk.Combobox(form, textvariable=self.priority_var, values=("1", "2", "3"),
                     width=4, state="readonly").grid(row=1, column=4, padx=4, pady=(0, 4))

        buttons = ttk.Frame(self.tasks_tab)
        buttons.pack(fill="x", padx=6)
        for text, command, style in (("Add task", self.add_task, "Primary.TButton"),
                                     ("Save changes to selected", self.edit_task, "TButton"),
                                     ("Delete selected", self.delete_task, "Danger.TButton"),
                                     ("Undo (Ctrl+Z)", self.undo, "TButton"),
                                     ("Clear form", self.clear_form, "TButton")):
            ttk.Button(buttons, text=text, command=command, style=style).pack(
                side="left", padx=3, pady=3)

        tools = ttk.Frame(self.tasks_tab)
        tools.pack(fill="x", padx=6, pady=(4, 0))
        ttk.Label(tools, text="Search:").pack(side="left")
        ttk.Entry(tools, textvariable=self.search_var, width=18).pack(side="left", padx=3)
        ttk.Button(tools, text="Search", command=self.search).pack(side="left")
        ttk.Button(tools, text="Show all", command=self.show_all).pack(side="left", padx=3)
        ttk.Label(tools, text="  Sort by:").pack(side="left")
        sorter = ttk.Combobox(tools, textvariable=self.sort_var, values=SORT_KEYS,
                              width=10, state="readonly")
        sorter.pack(side="left", padx=3)
        sorter.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        ttk.Label(tools, text="   Hours studied:").pack(side="left")
        ttk.Entry(tools, textvariable=self.log_var, width=6).pack(side="left", padx=3)
        ttk.Button(tools, text="Log to selected", command=self.log_hours).pack(side="left")

        table_frame = ttk.Frame(self.tasks_tab)
        table_frame.pack(fill="both", expand=True, padx=6, pady=6)
        self.tree = ttk.Treeview(table_frame, columns=COLUMNS, show="headings",
                                 selectmode="browse")
        for col in COLUMNS:
            self.tree.heading(col, text=HEADINGS[col], anchor="w")
            self.tree.column(col, width=WIDTHS[col], anchor="w")
        scroll = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.empty_label = tk.Label(
            self.tree,
            text="No study tasks available.\nCreate your first task to start planning.",
            bg="white",
            fg=PALETTE["muted"],
            font=("Segoe UI", 11, "italic")
        )
        for tag, (background, foreground) in ROW_COLOURS.items():
            self.tree.tag_configure(tag, background=background, foreground=foreground)

        legend = ttk.Frame(self.tasks_tab)
        legend.pack(fill="x", padx=6)
        ttk.Label(legend, text="Row colours:").pack(side="left")
        for text, tag in LEGEND:
            tk.Label(legend, text=text, bg=ROW_COLOURS[tag][0], fg=ROW_COLOURS[tag][1],
                     padx=10, pady=1, font=("Segoe UI", 9)).pack(side="left", padx=3, pady=4)

        filebar = ttk.Frame(self.tasks_tab)
        filebar.pack(fill="x", padx=6, pady=(0, 6))
        ttk.Button(filebar, text="Save", command=self.save).pack(side="left", padx=3)
        ttk.Button(filebar, text="Save as...", command=self.save_as).pack(side="left", padx=3)
        ttk.Button(filebar, text="Load...", command=self.load).pack(side="left", padx=3)
        ttk.Button(filebar, text="Export tasks to CSV...",
                   command=self.export_tasks).pack(side="left", padx=3)

    def _build_plan_tab(self) -> None:
        """Create the tab for making study plans."""

        controls = ttk.Frame(self.plan_tab)
        controls.pack(fill="x", padx=6, pady=8)
        ttk.Label(controls, text="Study hours per day:").pack(side="left")
        ttk.Entry(controls, textvariable=self.daily_var, width=6).pack(side="left", padx=4)
        ttk.Label(controls, text="Start date:").pack(side="left", padx=(12, 0))
        ttk.Entry(controls, textvariable=self.start_var, width=12).pack(side="left", padx=4)
        ttk.Label(controls, text="Algorithm:").pack(side="left", padx=(12, 0))
        ttk.Combobox(controls, textvariable=self.strategy_var, values=list(STRATEGIES.values()),
                     width=22, state="readonly").pack(side="left", padx=4)
        ttk.Button(controls, text="Generate plan", command=self.generate_plan,
                   style="Primary.TButton").pack(side="left", padx=(10, 3))
        extra = ttk.Frame(self.plan_tab)
        extra.pack(fill="x", padx=6)
        ttk.Button(extra, text="Compare algorithms", command=self.compare_algorithms).pack(
            side="left", padx=3)
        ttk.Button(extra, text="Export plan to CSV...", command=self.export_plan).pack(
            side="left", padx=3)
        frame = ttk.Frame(self.plan_tab)
        frame.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.plan_text = tk.Text(frame, wrap="word", state="disabled", font=("Consolas", 11),
                                 bg="white", fg=PALETTE["text"], relief="flat", padx=12,
                                 pady=8, highlightthickness=1,
                                 highlightbackground=PALETTE["border"])
        self.plan_text.tag_configure("day", background=PALETTE["lavender"],
                                     font=("Consolas", 11, "bold"))
        self.plan_text.tag_configure("warn", foreground="#B23A48", font=("Consolas", 11, "bold"))
        self.plan_text.tag_configure("over", foreground="#9A6700", font=("Consolas", 11, "bold"))
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.plan_text.yview)
        self.plan_text.configure(yscrollcommand=scroll.set)
        self.plan_text.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def _build_progress_tab(self) -> None:
        """Create the tab for showing study progress."""
        cols = ("subject", "tasks", "hours", "percent")
        self.summary_tree = ttk.Treeview(self.progress_tab, columns=cols,
                                         show="headings", height=12)
        for col, head, width in (("subject", "Subject", 200), ("tasks", "Tasks", 80),
                                 ("hours", "Done / Est (h)", 140), ("percent", "Progress", 100)):
            self.summary_tree.heading(col, text=head, anchor="w")
            self.summary_tree.column(col, width=width, anchor="w")
        self.summary_tree.pack(fill="both", expand=True, padx=6, pady=8)
        self.stats_var = tk.StringVar()

        ttk.Label(
            self.progress_tab,
            textvariable=self.stats_var,
            font=("Segoe UI", 11, "bold")
        ).pack(anchor="w", padx=8, pady=(4, 4))
        self.overall_var = tk.StringVar()
        ttk.Label(self.progress_tab, textvariable=self.overall_var,
                  font=("Segoe UI", 12, "bold"), foreground=PALETTE["accent"]).pack(
                      anchor="w", padx=8)
        self.overall_bar = ttk.Progressbar(self.progress_tab, maximum=100,
                                           style="Pastel.Horizontal.TProgressbar")
        self.overall_bar.pack(fill="x", padx=8, pady=(4, 10))

    def on_close(self) -> None:
        """Ask to save the tasks before the window closes."""

        answer = messagebox.askyesnocancel(
            "Save tasks", "Save your tasks before closing?", parent=self)
        if answer is None:
            return
        if answer:
            self.save()
        self.destroy()

    def say(self, message: str) -> None:
        """Show a message at the bottom of the window."""

        self.status_var.set(message)

    def error(self, message: str) -> None:
        """Show an error message to the user."""

        self.status_var.set("Error: " + message)
        messagebox.showerror("Problem", message, parent=self)

    def form_values(self) -> dict:
        """Get the values entered in the task form."""

        return {"title": self.title_var.get(), "subject": self.subject_var.get(),
                "due": self.due_var.get(), "est_hours": self.hours_var.get(),
                "priority": self.priority_var.get()}

    def clear_form(self) -> None:
        """Clear the form and remove the selected task."""

        for var in (self.title_var, self.subject_var, self.due_var, self.hours_var):
            var.set("")
        self.priority_var.set("2")
        self.selected_id = None
        self.tree.selection_remove(*self.tree.selection())

    def refresh(self) -> None:
        """Update the task list on the screen."""

        tasks = self.planner.all_tasks() if self.displayed is None else self.displayed
        tasks = [task for task in tasks if task.task_id in self.planner.tasks]
        tasks = self.planner.sort_tasks(tasks, self.sort_var.get())
        self.tree.delete(*self.tree.get_children())
        if tasks:
            self.empty_label.place_forget()
        else:
            self.empty_label.place(relx=0.5, rely=0.5, anchor="center")
        today = date.today()
        for task in tasks:
            if task.is_done:
                tag = "done"
            elif task.due < today:
                tag = "overdue"
            else:
                tag = {3: "high", 2: "medium", 1: "low"}[task.priority]
            self.tree.insert("", "end", iid=str(task.task_id), tags=(tag,), values=(
                task.task_id, task.title, task.subject, task.due, PRIORITY_LABELS[task.priority],
                f"{task.done_hours:g} / {task.est_hours:g}", due_status(task, today)))
        self.refresh_progress()
    def refresh_progress(self) -> None:
        """Update the study progress details."""

        self.summary_tree.delete(*self.summary_tree.get_children())

        summary = self.planner.get_subject_summary()

        for subject in sorted(summary, key=str.lower):
            row = summary[subject]

            self.summary_tree.insert(
                "",
                "end",
                values=(
                    subject,
                    row["tasks"],
                    f"{row['done']:g} / {row['est']:g}",
                    f"{row['percent']:g}%"
                )
            )

        percent = self.planner.get_overall_percent()

        self.overall_var.set(f"Overall progress: {percent:g}%")
        self.overall_bar.configure(value=percent)

    def selected_task_id(self):
        """Get the ID of the selected task."""

        selection = self.tree.selection()
        if not selection:
            raise ValidationError("Select a task in the table first.")
        return int(selection[0])

    def on_select(self, _event=None) -> None:
        """Show the selected task details in the form."""

        selection = self.tree.selection()
        if not selection:
            return
        task = self.planner.tasks.get(int(selection[0]))
        if task is None:
            return
        self.selected_id = task.task_id
        self.title_var.set(task.title)
        self.subject_var.set(task.subject)
        self.due_var.set(task.due.isoformat())
        self.hours_var.set(f"{task.est_hours:g}")
        self.priority_var.set(str(task.priority))

    def add_task(self) -> None:
        """Add a new task using the form details."""

        try:
            task = self.planner.add_task(**self.form_values())
        except ValidationError as exc:
            return self.error(str(exc))
        self.displayed = None
        self.clear_form()
        self.refresh()
        self.say(f"Added task {task.task_id}: {task.title}")
        return None
    def edit_task(self) -> None:
        """Update the details of the selected task."""

        try:
            task_id = self.selected_task_id()
            task = self.planner.edit_task(task_id, **self.form_values())
        except (ValidationError, TaskNotFoundError) as exc:
            return self.error(str(exc))
        self.refresh()
        self.say(f"Updated task {task.task_id}.")
        return None
    def delete_task(self) -> None:
        """Delete the selected task after confirmation."""

        try:
            task = self.planner.get_task(self.selected_task_id())
        except (ValidationError, TaskNotFoundError) as exc:
            return self.error(str(exc))
        if messagebox.askyesno("Delete task", f"Delete '{task.title}'?", parent=self):
            self.planner.delete_task(task.task_id)
            self.clear_form()
            self.refresh()
            self.say("Task deleted.")
            return None
    def log_hours(self) -> None:
        """Add the studied hours to the selected task."""

        try:
            task = self.planner.log_hours(self.selected_task_id(), self.log_var.get())
        except (ValidationError, TaskNotFoundError) as exc:
            return self.error(str(exc))
        self.log_var.set("")
        self.refresh()
        self.say(f"Logged. {task.title}: {task.done_hours:g}/{task.est_hours:g} h "
                 f"({task.percent_done:g}%).")
        return None
    def search(self) -> None:
        """Search for tasks using the search box."""

        try:
            self.displayed = self.planner.search(self.search_var.get())
        except ValidationError as exc:
            return self.error(str(exc))
        self.refresh()
        self.say(f"{len(self.displayed)} task(s) match '{self.search_var.get().strip()}'.")
        return None
    def show_all(self) -> None:
        """Show all tasks in the task list."""

        self.displayed = None
        self.search_var.set("")
        self.refresh()
        self.say("Showing all tasks.")
        return None
    def strategy_key(self) -> str:
        """Get the selected planning method."""

        for key, label in STRATEGIES.items():
            if label == self.strategy_var.get():
                return key
        return "weighted"
    def generate_plan(self) -> None:
        """Create a study plan and show it on the screen."""

        try:
            result = self.planner.make_plan(self.daily_var.get(), self.start_var.get(),
                                            strategy=self.strategy_key())
        except ValidationError as exc:
            return self.error(str(exc))
        self.show_plan_text(format_plan(result))
        self.say(f"Plan generated for {len(result.days)} day(s) "
                 f"using {self.strategy_var.get()}.")
        return None
    def compare_algorithms(self) -> None:
        """Compare the two study planning methods."""

        try:
            comparison = self.planner.compare(self.daily_var.get(), self.start_var.get())
        except ValidationError as exc:
            return self.error(str(exc))
        self.show_plan_text(format_comparison(comparison), highlight=False)
        self.say("Compared the scheduling algorithms.")
        return None
    def show_plan_text(self, text: str, highlight: bool = True) -> None:
        """Display the study plan in the text box."""

        self.plan_text.configure(state="normal")
        self.plan_text.delete("1.0", "end")
        self.plan_text.insert("1.0", text)
        for number, line in enumerate(text.split("\n"), start=1):
            if not highlight:
                break
            if line.startswith("WARNING"):
                tag = "warn"
            elif line.startswith("Overdue"):
                tag = "over"
            elif line and not line.startswith(" "):
                tag = "day"
            else:
                continue
            self.plan_text.tag_add(tag, f"{number}.0", f"{number}.end")
        self.plan_text.configure(state="disabled")
        return None
    def export_plan(self) -> None:
        """Save the study plan as a CSV file."""

        try:
            result = self.planner.make_plan(self.daily_var.get(), self.start_var.get(),
                                            strategy=self.strategy_key())
        except ValidationError as exc:
            return self.error(str(exc))
        chosen = filedialog.asksaveasfilename(
            parent=self, defaultextension=".csv", initialfile="study_plan.csv",
            filetypes=[("CSV files", "*.csv")])
        if not chosen:
            return None
        try:
            rows = export_plan_csv(result, chosen)
        except StorageError as exc:
            return self.error(str(exc))
        self.say(f"Exported {rows} plan row(s) to {chosen}.")
        return None
    def export_tasks(self) -> None:
        """Save all tasks as a CSV file."""

        chosen = filedialog.asksaveasfilename(
            parent=self, defaultextension=".csv", initialfile="tasks.csv",
            filetypes=[("CSV files", "*.csv")])
        if not chosen:
            return None
        try:
            count = self.planner.export_tasks_csv(chosen)
        except StorageError as exc:
            return self.error(str(exc))
        self.say(f"Exported {count} task(s) to {chosen}.")
        return None
    def undo(self) -> None:
        """Undo the last change made to the tasks."""

        try:
            label = self.planner.undo()
        except ValidationError as exc:
            return self.error(str(exc))
        self.displayed = None
        self.clear_form()
        self.refresh()
        self.say(f"Undid: {label}.")
        return None
    def _try_autoload(self) -> None:
        """Load saved tasks when the app starts."""

        try:
            with open(self.path, encoding="utf-8"):
                pass
        except OSError:
            self.say(f"Starting empty (no file '{self.path}' yet).")
            return
        try:
            count = self.planner.load(self.path)
            self.say(f"Loaded {count} task(s) from {self.path}.")
        except StorageError as exc:
            self.say(f"Error: {exc}")
        return None
    def save(self) -> None:
        """Save all tasks to the current file."""

        try:
            self.planner.save(self.path)
        except StorageError as exc:
            return self.error(str(exc))
        self.say(f"Saved to {self.path}.")
        return None
    def save_as(self) -> None:
        """Save the tasks to a new file."""

        chosen = filedialog.asksaveasfilename(
            parent=self, defaultextension=".json", filetypes=[("JSON files", "*.json")])
        if chosen:
            self.path = chosen
            self.save()
        return None
    def load(self) -> None:
        """Load tasks from a file chosen by the user."""

        chosen = filedialog.askopenfilename(
            parent=self, filetypes=[("JSON files", "*.json"), ("All files", "*.*")])
        if not chosen:
            return
        try:
            count = self.planner.load(chosen)
        except StorageError as exc:
            return self.error(str(exc))
        self.path = chosen
        self.displayed = None
        self.clear_form()
        self.refresh()
        self.say(f"Loaded {count} task(s) from {chosen}.")

def main(argv=None) -> None:
    """Start the Smart Academic Task Manager application."""
    argv = sys.argv[1:] if argv is None else argv
    StudyPlannerApp(argv[0] if argv else DEFAULT_FILE).mainloop()


if __name__ == "__main__":
    main()
