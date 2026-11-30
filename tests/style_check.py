
"""This file checks the coding style of the project files.

It checks line length, tabs, extra spaces, unused imports and missing
docstrings.

Run this file from the project folder using:
python tests/style_check.py

I acknowledge the use of Claude as a GenAI-assisted reviewer. It provided feedback
and suggestions for improving this file. I reviewed the suggestions,
checked the code, and tested it myself."""


import ast
import glob
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MAX_LINE = 100        # application code
MAX_LINE_TESTS = 115  # test files (long descriptive docstrings)


def check_file(path: str) -> list:
    """Return a list of 'file:line: message' problems for one Python file."""
    problems = []
    name = os.path.relpath(path, ROOT)
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    is_test = name.startswith("tests")
    limit = MAX_LINE_TESTS if is_test else MAX_LINE
    for number, line in enumerate(text.split("\n"), start=1):
        if len(line) > limit:
            problems.append(f"{name}:{number}: line is {len(line)} characters (max {limit})")
        if line != line.rstrip():
            problems.append(f"{name}:{number}: trailing whitespace")
        if "\t" in line:
            problems.append(f"{name}:{number}: tab character")
    tree = ast.parse(text)
    if not ast.get_docstring(tree):
        problems.append(f"{name}:1: missing module docstring")
    imported = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported[(alias.asname or alias.name).split(".")[0]] = node.lineno
        elif isinstance(node, ast.ImportFrom) and node.module != "__future__":
            for alias in node.names:
                imported[alias.asname or alias.name] = node.lineno
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            if (not is_test and not ast.get_docstring(node)
                    and not node.name.startswith(("_", "__"))):
                problems.append(f"{name}:{node.lineno}: '{node.name}' has no docstring")
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    used |= {n.value.id for n in ast.walk(tree)
             if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
    for symbol, line in imported.items():
        if symbol not in used:
            problems.append(f"{name}:{line}: '{symbol}' imported but unused")
    return problems


def main() -> dict:
    """Check every .py file in the project and return the results."""
    files = sorted(glob.glob(os.path.join(ROOT, "*.py")) + glob.glob(os.path.join(ROOT, "tests", "*.py")))
    problems = [p for path in files for p in check_file(path)]
    return {"files_checked": len(files), "problems": problems}


if __name__ == "__main__":
    result = main()
    if "--json" in sys.argv:
        print(json.dumps(result))
    else:
        print(f"{result['files_checked']} files checked, {len(result['problems'])} problem(s)")
        print("\n".join(result["problems"]))
