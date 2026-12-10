# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Python's garbage collection kept in the GUI thread.

Python collects reference cycles in whichever thread allocates when a collection is due.  One started in a worker
thread (reading a file for a preview or for the browser's Find, listing a folder) can delete there the Qt widgets of
closed windows left in cycles, and Qt crashes ("Windows fatal exception: access violation").
:func:`collect_in_gui_thread` turns the automatic collection off and collects on a timer in the GUI thread instead
(pyqtgraph's ``GarbageCollector``).
"""

from __future__ import annotations

from PySide6 import QtCore
from pyqtgraph.util.garbage_collector import GarbageCollector

_collector: GarbageCollector | None = None


def collect_in_gui_thread() -> None:
    """From now on, collect garbage in the GUI thread only (once; called from the GUI thread, with the application)."""
    global _collector
    app = QtCore.QCoreApplication.instance()
    if _collector is None and app is not None and QtCore.QThread.currentThread() == app.thread():
        _collector = GarbageCollector(interval=1.0)
