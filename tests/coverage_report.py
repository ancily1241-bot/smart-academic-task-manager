
"""This file checks how much of the main program code is covered by tests.

Run this file from the project folder using:
python tests/coverage_report.py

Use --json to get the results in JSON format.

I acknowledge the use of Claude as a GenAI-assisted reviewer. It provided feedback
and suggestions for improving this file. I reviewed the suggestions,
checked the code, and tested it myself."""

import dis
import io
import json
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TARGETS = ("planner_core.py", "cli_app.py", "gui_app.py")
executed = {name: set() for name in TARGETS}


def tracer(frame, event, arg):
    """Global trace hook: follow only frames that belong to the target files."""
    path = os.path.abspath(frame.f_code.co_filename)
    name = os.path.basename(path)
    if name not in executed or os.path.dirname(path) != ROOT:
        return None

    def local(frame, event, arg):
        if event == "line":
            executed[name].add(frame.f_lineno)
        return local

    executed[name].add(frame.f_lineno)
    return local


def executable_lines(path):
    """All line numbers that hold executable code, found from the compiled bytecode."""
    with open(path, encoding="utf-8") as handle:
        top = compile(handle.read(), path, "exec")
    lines, stack = set(), [top]
    while stack:
        code = stack.pop()
        lines.update(line for _, line in dis.findlinestarts(code) if line)
        stack.extend(c for c in code.co_consts if hasattr(c, "co_code"))
    return lines


def main() -> dict:
    sys.path.insert(0, ROOT)
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    sys.settrace(tracer)
    try:
        suite = unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests"))
        result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
    finally:
        sys.settrace(None)
    report = {"tests_run": result.testsRun, "tests_ok": result.wasSuccessful(), "files": {}}
    for name in TARGETS:
        wanted = executable_lines(os.path.join(ROOT, name))
        hit = wanted & executed[name]
        report["files"][name] = {
            "statements": len(wanted), "covered": len(hit),
            "percent": round(100.0 * len(hit) / len(wanted), 1),
            "missing": sorted(wanted - hit)}
    return report


if __name__ == "__main__":
    data = main()
    if "--json" in sys.argv:
        print(json.dumps(data))
    else:
        print(f"{data['tests_run']} tests run, all passed: {data['tests_ok']}")
        for file_name, row in data["files"].items():
            print(f"{file_name:<16}{row['covered']:>4}/{row['statements']:<4}{row['percent']:>6}%"
                  f"   missing lines: {row['missing']}")
