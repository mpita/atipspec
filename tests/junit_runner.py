"""Run a directory's unittest suite for real and write a JUnit report (used by end-to-end tests).

    python -m tests.junit_runner TEST_DIR REPORT.xml

The tests execute in a child process; nothing here is mocked. Exit 0 when all pass.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from xml.sax.saxutils import quoteattr


class Recorder(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cases = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.cases.append((test, "passed", ""))

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.cases.append((test, "failure", self._exc_info_to_string(err, test)))

    def addError(self, test, err):
        super().addError(test, err)
        self.cases.append((test, "error", self._exc_info_to_string(err, test)))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.cases.append((test, "skipped", reason))


def main(directory: str, report: str) -> int:
    folder = Path(directory).resolve()
    sys.path.insert(0, str(folder))
    suite = unittest.defaultTestLoader.discover(str(folder))
    from datetime import datetime

    started = datetime.now().astimezone()
    runner = unittest.TextTestRunner(resultclass=Recorder, verbosity=0, stream=sys.stderr)
    result = runner.run(suite)
    # The run's own time, as pytest and most runners write it: it tells a rerun from a reused file.
    stamp = started.isoformat(timespec="microseconds")
    lines = ['<?xml version="1.0" encoding="utf-8"?>',
             f'<testsuite name="{folder.name}" tests="{len(result.cases)}" timestamp="{stamp}">']
    for test, status, detail in result.cases:
        name = test.id().rsplit(".", 1)
        attrs = f"classname={quoteattr(name[0])} name={quoteattr(name[-1])}"
        if status == "passed":
            lines.append(f"  <testcase {attrs}/>")
        else:
            tag = "skipped" if status == "skipped" else status
            lines.append(f"  <testcase {attrs}><{tag} message={quoteattr(detail[:200])}/></testcase>")
    lines.append("</testsuite>")
    Path(report).parent.mkdir(parents=True, exist_ok=True)
    Path(report).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
