# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""What every test run shares (pytest), on Windows and on macOS alike.

* Qt draws off screen (``QT_QPA_PLATFORM=offscreen``, unless set otherwise): no window opens, and the tests run the same
  without a display (an automatic check on a server).
* The run ends at once after its summary, with pytest's own exit status: when Python tears the program down after many
  windows were made, Qt's objects may be destroyed in an order that crashes the interpreter — after every test has
  passed, but with an exit status that says otherwise.  ``YISPM_TESTS_NORMAL_EXIT=1`` keeps Python's normal ending.
"""

from __future__ import annotations

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # (before any test imports Qt)

_EXIT: dict[str, int] = {}


def pytest_sessionfinish(session, exitstatus) -> None:
    _EXIT["status"] = int(exitstatus)


@pytest.hookimpl(trylast=True)
def pytest_unconfigure(config) -> None:
    if "status" in _EXIT and os.environ.get("YISPM_TESTS_NORMAL_EXIT") != "1":
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(_EXIT["status"])
