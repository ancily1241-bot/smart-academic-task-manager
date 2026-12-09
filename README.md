# Smart Academic Task Manager

Smart Academic Task Manager is a Python-based application designed to help students organise their academic work, plan study sessions and monitor their progress. It allows users to manage tasks, set deadlines, assign priorities and keep track of the time spent studying.

The application has two versions:
- A command-line interface (CLI).
- A graphical user interface (GUI) developed using Tkinter.

## Main Features

The application provides the following features:

- Add new study tasks and update or delete existing ones.
- Set subjects, deadlines, priorities and estimated study hours.
- Search for tasks and sort them in different orders.
- Record the number of hours spent studying.
- Generate daily study plans based on task deadlines and priorities.
- Compare two scheduling methods.
- Monitor study progress and completed tasks.
- Undo recent changes.
- Save and load task information using JSON files.
- Export task details and study plans to CSV files.

## Project Structure

The project is organised into the following files and folders:

| File/Folder | Description |
|---|---|
| `cli_app.py` | Command-line version of the application. |
| `gui_app.py` | Graphical interface developed using Tkinter. |
| `planner_core.py` | Shared application logic, including task management, validation, sorting and scheduling. |
| `tests/` | Contains unit tests and code-checking scripts. |
| `.gitignore` | Specifies files and folders that should not be tracked by Git. |

## Requirements

The application requires:

- Python 3.9 or later.
- Tkinter for the graphical interface.
- No additional third-party Python packages are required.

## Installation and Setup

1. Download or clone the repository.
2. Open the project folder in a terminal.
3. Check that Python is installed by running:

```bash
python --version
```

## Running the Application

### Command-Line Version

```bash
python cli_app.py
```

### Graphical User Interface

```bash
python gui_app.py
```

## Data Storage

Task information is stored in JSON files, allowing users to save and load their study tasks. The application also supports exporting task information and study plans into CSV files.

## Testing

The project includes a `tests/` folder containing unit tests and code-checking scripts. These are used to check the main application functionality and maintain code quality.

## GenAI Acknowledgement

-  I acknowledge the use of Claude (Anthropic) as a GenAI-assisted reviewer during the development of this project to provide feedback and suggestions for improvement. All core application code, design decisions, and final content were reviewed, written, and verified by me in line with the assessment guidelines.
- I acknowledge the use of ChatGPT (OpenAI) for GenAI co-creation and assistance with Git and GitHub workflow tasks while setting up and maintaining this repository. All repository changes and commits were reviewed and verified by me.
