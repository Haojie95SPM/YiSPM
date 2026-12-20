# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the Window menu (Cascade, Tile Horizontally / Vertically) and of several data browsers."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.image_browser import ImageBrowser  # noqa: E402
from yispm.gui.thumbnails import PREVIEW_SIZES  # noqa: E402
from yispm.io import load_file  # noqa: E402

from . import synthetic_files as sf  # noqa: E402


class _Main(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.main = main_module.MainWindow()
        self.main.resize(1200, 800)
        self.main.show()
        APP.processEvents()  # the first data browser opens

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()
        self.tmp.cleanup()

    def spectrum_window(self, name: str) -> QtWidgets.QMdiSubWindow:
        return self.main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / name))[0])


class WindowMenuTests(_Main):
    def test_arrangement_is_in_the_window_menu_not_the_tool_bar(self):
        main = self.main
        toolbar = main.findChild(QtWidgets.QToolBar, "main_toolbar")
        arrangement = (main.act_cascade, main.act_tile_horizontal, main.act_tile_vertical)
        self.assertFalse(any(action in toolbar.actions() for action in arrangement))
        self.assertIn(main.act_browser, toolbar.actions())
        main.window_menu.aboutToShow.emit()
        texts = [a.text().replace("&", "") for a in main.window_menu.actions()]
        # (Open Data Book first, user's wish, then the arrangement)
        self.assertEqual(texts[:5], ["Open Data Book...", "", "Cascade", "Tile Horizontally", "Tile Vertically"])
        self.assertTrue(all(not a.icon().isNull() for a in arrangement))

    def test_file_buttons_of_the_main_tool_bar(self):
        """The user's wish: after Heuristic Open, Save As, Load session and Save session — the actions of the File menu
        (Session: its submenu), each with an icon —; Batch Export and Export Video have icons in the File menu."""
        main = self.main
        actions = main.findChild(QtWidgets.QToolBar, "main_toolbar").actions()
        start = actions.index(main.act_heuristic)
        self.assertEqual(actions[start:start + 5], [main.act_heuristic, main.act_save_as, main.act_load_session,
                                                    main.act_save_session, main.act_browser])
        session_menu = main.session_menu
        self.assertIn(session_menu.menuAction(), main.file_menu.actions())
        self.assertEqual(session_menu.actions(), [main.act_load_session, main.act_save_session])
        for action in (main.act_load_session, main.act_save_session, main.act_batch_export, main.act_export_video):
            self.assertFalse(action.icon().isNull(), action.text())
            self.assertIn(action, main.file_menu.actions() + session_menu.actions())
        self.assertTrue(main.act_load_session.toolTip().startswith("Load session"))  # (the button's tip says what)
        self.assertTrue(main.act_save_session.toolTip().startswith("Save session"))
        called = []
        main.load_session_dialog = lambda: called.append("load")                     # (no file dialog in a test)
        main.save_session_dialog = lambda: called.append("save")
        main.act_load_session.trigger()
        main.act_save_session.trigger()
        self.assertEqual(called, ["load", "save"])

    def test_tile_counts(self):
        counts = main_module.MainWindow.tile_counts
        self.assertEqual(counts(0), [])
        self.assertEqual(counts(1), [1])
        self.assertEqual(counts(2), [1, 1])        # side by side / one above the other
        self.assertEqual(counts(3), [1, 1, 1])
        self.assertEqual(counts(4), [2, 2])        # 2 × 2
        self.assertEqual(counts(5), [1, 2, 2])     # the last strips take one more
        self.assertEqual(counts(6), [2, 2, 2])
        self.assertEqual(counts(10), [2, 2, 3, 3])
        self.assertTrue(all(sum(counts(n)) == n for n in range(1, 40)))

    def _geometries(self) -> list[QtCore.QRect]:
        return [w.geometry() for w in self.main.mdi.subWindowList(QtWidgets.QMdiArea.WindowOrder.CreationOrder)
                if w.isVisible() and not w.isMinimized()]

    def test_tile_vertically_and_horizontally(self):
        main = self.main
        self.spectrum_window("a.dat")
        self.spectrum_window("b.dat")             # with the browser: 3 windows
        APP.processEvents()
        main.tile_windows(vertical=True)
        APP.processEvents()
        # (the workspace once tiled: before, a window taller than it — the browser, below two rows of curve tools —
        # gave it a scroll bar)
        area = main.mdi.viewport().rect()
        rects = self._geometries()
        self.assertEqual(len(rects), 3)
        self.assertTrue(all(r.top() == 0 and r.height() == area.height() for r in rects))  # full height
        self.assertEqual([r.left() for r in rects], sorted(r.left() for r in rects))       # side by side
        self.assertEqual(sum(r.width() for r in rects), area.width())
        self.assertLessEqual(max(r.width() for r in rects) - min(r.width() for r in rects), 1)

        main.tile_windows(vertical=False)
        APP.processEvents()
        rects = self._geometries()
        self.assertTrue(all(r.left() == 0 and r.width() == area.width() for r in rects))   # full width
        self.assertEqual([r.top() for r in rects], sorted(r.top() for r in rects))         # one above the other
        self.assertEqual(sum(r.height() for r in rects), area.height())

    def test_tile_many_windows_and_minimized_ones(self):
        main = self.main
        windows = [self.spectrum_window(f"s{k}.dat") for k in range(5)]  # + the browser: 6
        windows[0].showMinimized()                                        # stays minimized, left out
        windows[1].showMaximized()                                        # back to normal size, tiled
        APP.processEvents()
        main.act_tile_vertical.trigger()
        APP.processEvents()
        self.assertTrue(windows[0].isMinimized())
        self.assertFalse(windows[1].isMaximized())
        rects = self._geometries()
        self.assertEqual(len(rects), 5)                                   # columns of 1, 2, 2 windows
        self.assertEqual(sorted({r.left() for r in rects}).__len__(), 3)
        area = main.mdi.viewport().rect()
        self.assertEqual(sum(r.width() * r.height() for r in rects), area.width() * area.height())  # no gap
        main.act_cascade.trigger()                                        # Qt's cascade still works
        APP.processEvents()


class SeveralBrowsersTests(_Main):
    def test_next_browsers_seen_in_a_small_workspace(self):
        """A new browser a little lower and to the right of the last one, inside the workspace — in a small main window
        too (it then covered the last one exactly)."""
        main = self.main
        main.resize(900, 640)
        APP.processEvents()
        area = main.mdi.viewport().size()
        main.act_browser.trigger()
        main.act_browser.trigger()
        APP.processEvents()
        second, third = main.browser_windows[1:3]
        self.assertEqual((second.pos(), third.pos()), (QtCore.QPoint(28, 28), QtCore.QPoint(56, 56)))
        for window in (second, third):
            self.assertLessEqual(window.geometry().right(), area.width())
            self.assertLessEqual(window.geometry().bottom(), area.height())

    def test_several_browsers_each_in_its_folder(self):
        main = self.main
        self.assertEqual(len(main.browser_windows), 1)                    # opened at start
        first_dir, second_dir = self.dir / "first", self.dir / "second"
        first_dir.mkdir()
        second_dir.mkdir()
        first_file = sf.write_nanonis_dat(first_dir / "one.dat")
        second_file = sf.write_nanonis_dat(second_dir / "two.dat")
        main.browser_windows[0].widget().set_folder(str(first_dir))
        main.act_browser.trigger()                                        # a second browser, not the same one
        APP.processEvents()
        self.assertEqual(len(main.browser_windows), 2)
        first, second = main.browser_windows
        self.assertIsNot(first, second)
        self.assertEqual(second.widget().folder, first_dir)              # starts where the last one was
        second.widget().set_folder(str(second_dir))
        APP.processEvents()
        self.assertEqual(first.widget().folder, first_dir)               # each keeps its own folder
        self.assertEqual(first.windowTitle(), f"Data Browser - first ({first_dir})")  # the name first
        self.assertEqual(second.windowTitle(), f"Data Browser - second ({second_dir})")
        self.assertNotEqual(first.pos(), second.pos())                    # not exactly on top of the other

        first.widget().load_requested.emit([first_file])                  # load from each, no folder change
        second.widget().load_requested.emit([second_file])
        APP.processEvents()
        self.assertEqual([w.widget().dataset.name for w in main.data_windows()], ["one.dat", "two.dat"])

        main.mdi.setActiveSubWindow(first)                                # the browser used last
        self.assertIs(main.browser_window, first)
        main.set_preview_size("Small")                                    # tool bar: every browser
        self.assertTrue(all(w.widget().preview.thumbnail_size == PREVIEW_SIZES["Small"]
                            for w in main.browser_windows))
        main.close_data_windows()                                         # the browsers stay
        APP.processEvents()
        self.assertEqual(len([w for w in main.mdi.subWindowList() if isinstance(w.widget(), ImageBrowser)
                              and w.isVisible()]), 2)
        first.close()
        APP.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        self.assertEqual(main.browser_windows, [second])
        self.assertIs(main.browser_window, second)

    def test_a_new_browser_shows_its_folder_in_the_tree(self):
        """The folder model inserts rows above the chosen folder while it loads (the parents' other
        folders): the tree of a new browser was left showing other folders instead of its own."""
        main = self.main
        folder = Path("Real file examples").resolve() / "CreaTec"  # deep below C:\, many siblings above
        if not folder.is_dir():
            folder = self.dir / "a" / "b" / "c" / "d"
            folder.mkdir(parents=True)
        main.browser_windows[0].widget().set_folder(str(folder))
        browser = main.open_browser(str(folder)).widget()
        deadline = QtCore.QDeadlineTimer(3000)
        while not deadline.hasExpired():                                  # the model loads in a thread
            APP.processEvents()
            QtCore.QThread.msleep(20)
        index = browser.tree.currentIndex()
        self.assertEqual(Path(browser.dir_model.filePath(index)), folder)
        self.assertTrue(browser.tree.visualRect(index).intersects(browser.tree.viewport().rect()))
        browser.tree.verticalScrollBar().triggerAction(QtWidgets.QAbstractSlider.SliderAction.SliderToMinimum)
        self.assertFalse(browser._scroll_pending)                        # the user scrolled: no more following


if __name__ == "__main__":
    unittest.main()
