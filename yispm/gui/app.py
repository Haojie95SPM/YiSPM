# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Application start-up."""

from __future__ import annotations

import sys

from PySide6 import QtCore, QtGui, QtWidgets

from .. import APP_NAME
from . import launch, portable
from .window_icon import ICON_SIZES, LOGO_FILE, program_logo  # noqa: F401 (ICON_SIZES, LOGO_FILE: also read here)


def app_icon() -> QtGui.QIcon:
    """The program's logo (:func:`.window_icon.program_logo`): on the main window only (user's wish)."""
    return program_logo()


def run(argv: list[str] | None = None) -> int:
    """Start the program; ``argv``: the command line (``sys.argv``) — the files and folders named in it are opened
    (Open with ▸ YiSPM, a double click on a file associated with the program: :mod:`.launch`)."""
    argv = list(sys.argv if argv is None else argv)
    if sys.platform == "win32":  # its own task bar button with the logo (else Python's, started as python main.py)
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_NAME)
        except (AttributeError, OSError):
            pass
    if portable.MAC:  # "YiSPM" in the menu bar, not "Python" (started from its source; before the application)
        from . import gl_surface, macos

        macos.name_in_menu(APP_NAME)
        gl_surface.use_core_profile_by_default()  # (the 3D view on the graphics card; before the application)
    app = QtWidgets.QApplication.instance() or launch.Application(argv)
    app.setApplicationName(APP_NAME)
    # One program for all (user's wish): the files this copy was started for go to the copy already running, if
    # there is one — it opens them, this one closes at once (the program's modules are loaded only after: :mod:`.launch`);
    # else this copy takes the files of the next ones
    files = launch.paths_in_arguments(argv)
    server = launch.FileServer(app)
    if server.start(files):
        return 0

    import pyqtgraph as pg

    from . import welcome
    from .garbage import collect_in_gui_thread
    from .main_window import SETTINGS_ORG, MainWindow

    pg.setConfigOptions(imageAxisOrder="row-major", antialias=True,
                        background="w", foreground="k")
    # The settings kept with QSettings() (Set as default for new graphs / maps, the scale bar's design...) in the main
    # window's settings: without an organization they had none on Windows (nothing kept) and a file of their own
    # elsewhere
    app.setOrganizationName(SETTINGS_ORG)
    if sys.platform == "darwin":  # (the Dock's icon there — no title bar shows an icon on macOS)
        app.setWindowIcon(app_icon())
    portable.install(app)  # (macOS: the keys named ⌘ and ⌥, the menu items kept in their menus)
    # Elsewhere the logo is the main window's alone (user's wish: MainWindow sets it; the dialogs show none —
    # .window_icon), not the application's: every window would show it
    collect_in_gui_thread()  # (worker threads read files: a collection there could delete widgets and crash Qt)
    # The main window first, its workspace empty, then the welcome window in its middle (user's wish): I accept opens
    # a data browser and starts the background work (Preview Cache: the previews kept on disk, the background
    # scanner); I decline closes the program.
    window = MainWindow(open_browser=False)
    # The files from outside, opened once the welcome window is accepted (MainWindow.incoming): those named in the
    # command line, those the next copies hand over, and on macOS those the Finder sends
    window.file_server = server
    server.deliver_to(window.incoming.add)  # (with those handed over while the window was being made)
    if isinstance(app, launch.Application):
        app.files_opened.connect(window.incoming.add)
        window.incoming.add(app.take_early_files())
    window.incoming.add(files)
    window.show()
    QtCore.QTimer.singleShot(0, window, lambda: welcome.start_program(window))  # (once the main window is drawn)
    return app.exec()
