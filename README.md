# Smart Academic Task Manager

Smart Academic Task Manager is a Python project developed to help students plan their studies and keep track of their academic tasks. It allows users to organise tasks, set deadlines and check their study progress.

The application has two versions: a command-line version and a GUI version developed using Tkinter.

## Main Features

The application includes the following features:

. Add new study tasks and update or delete existing ones.
. Set the subject, deadline, priority and estimated study hours for each task.
. Search for tasks and arrange them in different orders.
. Record the number of hours spent studying.
. Create daily study plans based on task deadlines and priorities.
. Compare two scheduling methods.
. View study progress and completed tasks.
. Undo the most recent changes.
. Save task details and load them again using JSON files.
. Export task information and study plans to CSV files.

## Project Files

The project is organised into separate Python files:

- `cli_app.py` – Contains the command-line version of the application.
- `gui_app.py` – Contains the graphical version built with Tkinter.
- `planner_core.py` – Contains the main functions and shared logic used by both versions.
- `tests/` – Contains the testing and code-checking scripts.

## Requirements

To run this project, you need:

- Python 3.9 or a later version.
- Tkinter for the graphical interface.
- No additional third-party Python packages are required.

## Running the Application

Download or clone the repository and open the project folder in the terminal.

**Command-line version**

Run the following command:

```bash
python cli_app.py
```

**GUI version**

To open the graphical application, run:

```bash
python gui_app.py
```

## Data Storage

Task details are stored in JSON files, so the information can be loaded again when the application is used. The application also allows users to export task details and study plans in CSV format.

## GenAI Acknowledgement

ChatGPT was used to assist with organising this README file. The content was checked and adjusted for the project before being added to the repository.