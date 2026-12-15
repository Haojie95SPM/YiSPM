# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""What every test run shares (pytest), on Windows and on macOS alike.

* Qt draws off screen (``QT_QPA_PLATFORM=offscreen``, unless set otherwise): no window opens, and the tests run the same
  without a display (an automatic check on a server).
* Every mouse move a test sends reaches the plots: pyqtgraph lets through at most 100 moves a second (its
  ``mouseRateLimit``: a real mouse sends more than the plots need) and drops the others — but a test's moves come a few
  microseconds apart, so on a quick computer a whole drag could be dropped (it then counts as a click), and a test
  pass on one computer and fail on another.  The program itself keeps pyqtgraph's limit.
* The run ends at once after its summary, with pytest's own exit status: when Python tears the program down after many
  windows were made, Qt's objects may be destroyed in an order that crashes the interpreter — after every test has
  passed, but with an exit status that says otherwise.  ``YISPM_TESTS_NORMAL_EXIT=1`` keeps Python's normal ending.
* On GitHub (``GITHUB_ACTIONS``), each failure is also written as an annotation of the run (where it failed and why):
  shown on the run's page and readable by anyone through GitHub's API — the run's log can be downloaded by the
  repository's administrators only.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # (before any test imports Qt)

import pyqtgraph  # noqa: E402 (after the platform is chosen)

pyqtgraph.setConfigOption("mouseRateLimit", 0)  # (every move of a test's drags delivered)

_EXIT: dict[str, int] = {}
_CONFIG: list = []  # (on GitHub: the run's configuration, for its terminal reporter)
MAX_ANNOTATION = 4000  # characters of a failure's message: the end of its traceback (where it failed and why)


def _escaped(text: str, prop: bool = False) -> str:
    """Text for a GitHub workflow command (its message; a property — ``prop`` — escapes ':' and ',' too)."""
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if prop else text


def annotation(report) -> str:
    """The GitHub workflow command that makes a failed test's report an annotation of the run."""
    path, line, _name = report.location
    message = report.longreprtext[-MAX_ANNOTATION:]
    title = f"{report.nodeid} ({report.when})"
    return (f"::error file={_escaped(Path(path).as_posix(), True)},line={(line or 0) + 1},"
            f"title={_escaped(title, True)}::{_escaped(message)}")


def pytest_configure(config) -> None:
    if os.environ.get("GITHUB_ACTIONS") == "true":
        _CONFIG.append(config)


def pytest_runtest_logreport(report) -> None:
    if report.failed and _CONFIG:
        reporter = _CONFIG[0].pluginmanager.getplugin("terminalreporter")  # (registered after this file's configure)
        if reporter is not None:
            reporter.write("\n")  # (GitHub reads a command at the start of a line: not after the progress marks)
            reporter.write_line(annotation(report))


def pytest_sessionfinish(session, exitstatus) -> None:
    _EXIT["status"] = int(exitstatus)


@pytest.hookimpl(trylast=True)
def pytest_unconfigure(config) -> None:
    if "status" in _EXIT and os.environ.get("YISPM_TESTS_NORMAL_EXIT") != "1":
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(_EXIT["status"])
