# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""View ▸ Grid Workspace (user's wish): the grid of panels (sizes, panels spanning cells, split / merge / remove, rows
and columns, kept as JSON); On (the windows arranged in the panels and fixed there, a new window in an empty panel or
stacked with tabs, a title bar dragged onto another panel), Off (back where they were); Edit (the lines and windows
dragged on the workspace, the tools, OK / Cancel); kept for the next start and in sessions; its texts in every
language."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import grid_workspace as gw  # noqa: E402
from yispm.gui import language, portable  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.grid_workspace import GridLayout, Panel  # noqa: E402
from yispm.io import load_file  # noqa: E402
from yispm.io.createc import read_vert_line  # noqa: E402
from yispm.processing import qpi  # noqa: E402
from yispm.processing.movie import make_movie  # noqa: E402

from . import synthetic_files as sf  # noqa: E402

FIXED = QtCore.Qt.WindowType.MSWindowsFixedSizeDialogHint
LEFT, NO_BUTTON = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.NoButton
EVENTS = QtCore.QEvent.Type
# The texts of View ▸ Grid Workspace and its Edit window (each language's table holds them)
TEXTS = ("Grid Workspace", "On", "Off", "Layouts", "Panels", "Empty", "Split Side by Side", "Split Top and Bottom",
         "Merge Panels", "Remove Panel", "Even Sizes", "Show only the data plots",
         "Drag a line between panels to resize them, and a window's name onto another panel to move it there; click "
         "a panel to choose it (Ctrl+click: several, right-click: its menu).")


def clear_grid_settings() -> None:
    """No grid kept (the settings are shared by every test of a run: a grid left on would start every later window
    with it)."""
    settings = QtCore.QSettings(QtCore.QSettings.defaultFormat(), QtCore.QSettings.Scope.UserScope,
                                main_module.SETTINGS_ORG, main_module.SETTINGS_APP)
    for key in (gw.ON_KEY, gw.LAYOUT_KEY, gw.PLOTS_ONLY_KEY):
        settings.remove(key)
    settings.sync()


def send_mouse(widget: QtWidgets.QWidget, kind, point: QtCore.QPoint, button=LEFT, buttons=None,
               modifiers=QtCore.Qt.KeyboardModifier.NoModifier) -> None:
    """A mouse event at ``point`` (the widget's pixels) sent to ``widget``."""
    event = QtGui.QMouseEvent(kind, QtCore.QPointF(point), QtCore.QPointF(widget.mapToGlobal(point)), button,
                              button if buttons is None else buttons, modifiers)
    QtWidgets.QApplication.sendEvent(widget, event)


def drag_frame(window: QtWidgets.QMdiSubWindow, start: QtCore.QPoint, end: QtCore.QPoint, steps: int = 8) -> None:
    """Press the window's frame at ``start`` (its pixels: the title bar moves it, an edge would resize it) and drag
    until the mouse is at ``end`` (the workspace's pixels)."""
    first = window.mapToParent(start)
    send_mouse(window, EVENTS.MouseMove, start, NO_BUTTON, NO_BUTTON)  # (over it first: Qt finds what a press takes)
    send_mouse(window, EVENTS.MouseButtonPress, start)
    for k in range(1, steps + 1):
        point = first + (end - first) * (k / steps)
        send_mouse(window, EVENTS.MouseMove, window.mapFromParent(point), NO_BUTTON, LEFT)
        APP.processEvents()
    send_mouse(window, EVENTS.MouseButtonRelease, window.mapFromParent(end), LEFT, NO_BUTTON)
    APP.processEvents()


def title_bar(window: QtWidgets.QMdiSubWindow) -> QtCore.QPoint:
    return QtCore.QPoint(window.width() // 3, 8)


def small_image(name: str, value: float = 0.0, bias: float | None = None, channel: str = "Z") -> ImageData:
    data = 1e-10 * (1.0 + value + 0.2 * np.cos(np.linspace(0, 6, 32)))[None, :].repeat(32, axis=0)
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=20e-9, y_size=20e-9,
                     channels=[Channel(name=channel, unit="A" if bias is not None else "m", data=data)],
                     info={"Bias": (bias, "V")} if bias is not None else {})


def qpi_stack():
    """A small QPI stack: three dI/dV maps against the energy."""
    biases = [-0.1, 0.0, 0.1]
    frames = [small_image(f"map_{b * 1e3:+.0f}mV.sxm", b, b, "LI_Demod_1_X") for b in biases]
    return qpi.map_stack([f.channels[0].data for f in frames], biases, frames, ("LI_Demod_1_X", "A"), "sample",
                         "test (QPI maps)")


def rect_in(target: QtWidgets.QWidget, ancestor: QtWidgets.QWidget) -> QtCore.QRect:
    return QtCore.QRect(target.mapTo(ancestor, QtCore.QPoint(0, 0)), target.size())


class GridLayoutTests(unittest.TestCase):
    def test_regular_grid_and_its_pixels(self):
        layout = GridLayout.regular(2, 3)
        self.assertEqual(len(layout.panels), 6)
        self.assertTrue(layout.is_valid())
        boxes = layout.boxes(600, 400)
        self.assertEqual(boxes[layout.ids()[0]], (0, 0, 200, 200))
        self.assertEqual(boxes[layout.ids()[-1]], (400, 200, 200, 200))
        self.assertEqual(sum(w * h for _x, _y, w, h in boxes.values()), 600 * 400)  # (every pixel in one panel)
        self.assertEqual(layout.panel_at(450, 50, 600, 400).id, layout.ids()[2])
        self.assertIsNone(layout.panel_at(600, 50, 600, 400))
        self.assertEqual([layout.number(i) for i in layout.ids()], [1, 2, 3, 4, 5, 6])  # (reading order)

    def test_first_grid_as_window_tile(self):
        for count, panels in ((0, 2), (1, 2), (2, 2), (3, 3), (4, 4), (5, 5), (10, 10), (40, gw.AUTO_PANELS)):
            layout = GridLayout.for_windows(count)
            self.assertTrue(layout.is_valid())
            self.assertEqual(len(layout.panels), panels, count)
        five = GridLayout.for_windows(5)               # columns of 1, 2, 2 (as Tile Vertically)
        self.assertEqual(len(five.columns), 3)
        self.assertEqual([p.rows for p in five.panels if p.column == 0], [len(five.rows)])
        self.assertEqual(GridLayout.for_windows(4).to_dict()["panels"], GridLayout.regular(2, 2).to_dict()["panels"])
        self.assertIs(main_module.MainWindow.tile_counts, gw.tile_counts)  # (one rule for both)

    def test_split_merge_remove(self):
        layout = GridLayout.regular(2, 2)
        first = layout.ids()[0]
        new = layout.split(first, side_by_side=True)  # a column added through its middle
        self.assertTrue(layout.is_valid())
        self.assertEqual(len(layout.columns), 3)
        self.assertAlmostEqual(layout.columns[0], 0.25)
        self.assertEqual((layout.panel(new).column, layout.panel(new).columns), (1, 1))
        below = layout.at_cell(1, 0)                   # (the panel below now spans both halves)
        self.assertEqual(below.columns, 2)
        layout.split(below.id, side_by_side=False)
        self.assertTrue(layout.is_valid())
        self.assertEqual(len(layout.rows), 3)
        merged, moved = layout.merge([first, new])     # the two halves again: the column line goes
        self.assertEqual((merged, moved), (first, {new: first}))
        self.assertTrue(layout.is_valid())
        self.assertEqual(len(layout.columns), 2)
        layout = GridLayout.regular(1, 3)              # remove: the panel beside it takes its place
        left, middle, right = layout.ids()
        self.assertEqual(layout.removal_target(middle), left)
        self.assertEqual(layout.remove(middle), left)
        self.assertEqual(len(layout.columns), 2)
        self.assertAlmostEqual(layout.columns[0], 2 / 3)
        self.assertEqual(layout.remove(left), right)
        self.assertEqual(layout.ids(), [right])
        self.assertIsNone(layout.remove(right))        # (the last panel stays)

    def test_merge_grows_to_whole_panels_and_a_pinwheel(self):
        layout = GridLayout.regular(3, 3)
        layout.merge([layout.at_cell(0, 0).id, layout.at_cell(0, 1).id])
        _merged, moved = layout.merge([layout.at_cell(1, 1).id, layout.at_cell(2, 2).id])  # 4 cells, 4 panels
        self.assertTrue(layout.is_valid())
        self.assertEqual(len(moved), 3)
        self.assertEqual(len(layout.panels), 5)
        pinwheel = GridLayout([1, 1, 1], [1, 1, 1], [Panel(1, 0, 0, 1, 2), Panel(2, 0, 2, 2, 1), Panel(3, 1, 0, 2, 1),
                                                    Panel(4, 1, 1, 1, 1), Panel(5, 2, 1, 1, 2)])
        self.assertTrue(pinwheel.is_valid())
        self.assertIsNone(pinwheel.removal_target(4))  # (no panel beside the middle one along a whole side)
        self.assertIsNone(pinwheel.remove(4))
        self.assertEqual(len(pinwheel.panels), 5)

    def test_rows_and_columns_added_and_removed(self):
        layout = GridLayout.regular(2, 2)
        layout.merge(layout.ids()[:2])                 # the top row: one panel
        self.assertEqual(layout.set_counts(columns=3), {})
        self.assertEqual(len(layout.columns), 3)
        self.assertTrue(all(abs(f - 1 / 3) < 1e-9 for f in layout.columns))  # (the new column: the mean width)
        self.assertEqual(layout.at_cell(0, 0).columns, 2)                     # (the panels kept)
        new_column = [layout.at_cell(r, 2).id for r in range(2)]
        moved = layout.set_counts(columns=2)           # the last column removed: its windows to the panels left of it
        self.assertEqual(moved, {new_column[0]: layout.at_cell(0, 0).id, new_column[1]: layout.at_cell(1, 1).id})
        layout.set_counts(rows=1)
        self.assertTrue(layout.is_valid())
        self.assertEqual((len(layout.rows), len(layout.columns), len(layout.panels)), (1, 1, 1))  # (lines unused: gone)

    def test_lines_moved_within_bounds_and_even_sizes(self):
        layout = GridLayout.regular(1, 3)
        layout.move_line(True, 1, 0.5)
        self.assertAlmostEqual(layout.columns[0], 0.5)
        self.assertAlmostEqual(layout.columns[1], 1 / 6)
        self.assertAlmostEqual(layout.columns[2], 1 / 3)  # (the others keep their size)
        layout.move_line(True, 1, 0.99, minimum=0.1)      # (the column after it kept at its minimum)
        self.assertAlmostEqual(layout.columns[1], 0.1)
        layout.even()
        self.assertTrue(all(abs(f - 1 / 3) < 1e-9 for f in layout.columns))
        dividers = GridLayout.strips([1, 2]).dividers()
        self.assertIn((True, 1, 0, 2), dividers)       # the column line, the whole height
        self.assertIn((False, 1, 1, 2), dividers)      # the row line, in the right column only

    def test_kept_as_json(self):
        layout = GridLayout.strips([1, 3], sizes=[3, 2])
        again = GridLayout.from_dict(json.loads(json.dumps(layout.to_dict())))
        self.assertEqual(again.to_dict(), layout.to_dict())
        self.assertIsNone(GridLayout.from_dict({"columns": [1], "rows": [1], "panels": []}))
        self.assertIsNone(GridLayout.from_dict({"columns": [1, 1], "rows": [1], "panels": [[1, 0, 0, 1, 1]]}))
        self.assertIsNone(GridLayout.from_dict("nonsense"))
        for _tip, make in gw.PRESETS:
            self.assertTrue(make().is_valid())

    def test_texts_in_every_language_and_tabs_never_translated(self):
        for code, _name in language.LANGUAGES[1:]:
            texts = language.table(code)
            with self.subTest(language=code):
                self.assertEqual([text for text in TEXTS if not texts.get(text)], [])
        bar = QtWidgets.QTabBar()  # (a panel's tabs show window titles: data)
        bar.addTab("Open")
        bar.setProperty(language.KEEP, True)
        try:
            with mock.patch.object(language, "table", lambda _code: {"Open": "Abrir"}):
                language.set_language("es")
            language.translate_widget(bar)
            self.assertEqual(bar.tabText(0), "Open")
        finally:
            language.set_language("en")
            bar.deleteLater()


class _Main(unittest.TestCase):
    def setUp(self):
        clear_grid_settings()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.main = main_module.MainWindow()
        self.main.resize(1200, 800)
        self.main.show()
        APP.processEvents()  # the first data browser opens
        self.grid = self.main.grid_workspace

    def tearDown(self):
        if self.grid.editor is not None:
            self.grid.editor.reject()
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        clear_grid_settings()
        self.tmp.cleanup()

    def spectrum_window(self, name: str) -> QtWidgets.QMdiSubWindow:
        return self.main.add_data_window(load_file(sf.write_nanonis_dat(self.dir / name))[0])

    @staticmethod
    def settle() -> None:
        for _ in range(3):
            APP.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
        APP.processEvents()

    def assert_in_panels(self) -> None:
        rects = self.grid.panel_rects()
        for window in self.grid.windows():
            stacked = self.grid.tabs(self.grid.panel_of(window)) is not None
            if not (window.isMinimized() or window.isMaximized() or stacked):
                self.assertEqual(window.geometry(), rects[self.grid.panel_of(window)], window.windowTitle())


class GridWorkspaceTests(_Main):
    def test_menu_items(self):
        main = self.main
        self.assertIn(main.grid_workspace_menu.menuAction(), main._view_menu.actions())
        self.assertEqual([language.source_text(a) for a in main.grid_workspace_menu.actions() if not a.isSeparator()],
                         ["On", "Off", "Show only the data plots", "Edit..."])
        self.assertTrue(main.act_grid_off.isChecked())
        self.assertFalse(self.grid.active)
        self.assertTrue(main.act_grid_plots_only.isCheckable())
        self.assertFalse(main.act_grid_plots_only.isChecked())
        self.assertTrue(all(a.statusTip() for a in (main.act_grid_on, main.act_grid_off, main.act_grid_plots_only,
                                                    main.act_grid_edit)))

    def test_on_arranges_the_windows_and_off_puts_them_back(self):
        main, grid = self.main, self.grid
        a, _b = self.spectrum_window("a.dat"), self.spectrum_window("b.dat")
        self.settle()
        windows = grid.windows()                       # the browser, a and b
        before = [w.geometry() for w in windows]
        main.act_grid_on.trigger()
        self.settle()
        self.assertTrue(grid.active and main.act_grid_on.isChecked() and not main.act_grid_off.isChecked())
        self.assertEqual(len(grid.grid.panels), 3)    # (3 windows: 3 columns, as Tile Vertically)
        self.assertEqual(sorted(grid.panel_of(w) for w in windows), sorted(grid.grid.ids()))  # one per panel
        self.assert_in_panels()
        self.assertTrue(all(w.windowFlags() & FIXED for w in windows))  # their edges fixed
        area = main.mdi.viewport().rect()
        self.assertTrue(all(area.contains(w.geometry()) for w in windows))
        self.assertEqual(main.mdi.horizontalScrollBarPolicy(), QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        main.resize(1000, 700)                         # the workspace smaller: the panels follow
        self.settle()
        self.assert_in_panels()
        a.setGeometry(5, 5, 300, 200)                  # moved by the program: back to its panel
        self.settle()
        self.assert_in_panels()
        main.act_grid_off.trigger()
        self.settle()
        self.assertFalse(grid.active)
        self.assertTrue(main.act_grid_off.isChecked())
        self.assertEqual([w.geometry() for w in windows], before)  # back where they were
        self.assertFalse(any(w.windowFlags() & FIXED for w in windows))
        self.assertEqual(main.mdi.horizontalScrollBarPolicy(), QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)

    def test_new_windows_fill_empty_panels_then_stack_with_tabs(self):
        main, grid = self.main, self.grid
        main.act_grid_on.trigger()                     # the browser alone: 2 panels side by side
        self.settle()
        self.assertEqual(len(grid.grid.panels), 2)
        a = self.spectrum_window("a.dat")
        self.settle()
        self.assertEqual(grid.panel_of(a), grid.grid.ids()[1])  # the empty panel
        b, c = self.spectrum_window("b.dat"), self.spectrum_window("c.dat")
        self.settle()
        self.assertEqual({grid.panel_of(b), grid.panel_of(c)}, {grid.panel_of(a)})  # with a, not with the browser
        tabs = grid.tabs(grid.panel_of(a))
        self.assertIsNotNone(tabs)
        self.assertEqual([tabs.tabText(k) for k in range(tabs.count())], [w.windowTitle() for w in (a, b, c)])
        self.assertTrue(tabs.property(language.KEEP))  # (window titles: never translated)
        self.assertEqual(tabs.currentIndex(), 2)       # the window used last in front
        self.assertEqual(a.geometry(), c.geometry())
        self.assertEqual(a.geometry().top(), tabs.geometry().bottom() + 1)  # below the tabs
        stacking = main.mdi.subWindowList(QtWidgets.QMdiArea.WindowOrder.StackingOrder)
        self.assertGreater(stacking.index(c), stacking.index(a))
        tabs.tabBarClicked.emit(0)                     # a click on the tab of a: a in front
        self.settle()
        self.assertIs(main.mdi.currentSubWindow(), a)
        stacking = main.mdi.subWindowList(QtWidgets.QMdiArea.WindowOrder.StackingOrder)
        self.assertGreater(stacking.index(a), stacking.index(c))
        self.assertEqual(tabs.currentIndex(), 0)
        tabs.tabCloseRequested.emit(2)                 # its ×: c closed
        b.close()
        self.settle()
        self.assertEqual(grid.windows_in(grid.panel_of(a)), [a])
        self.assertIsNone(grid.tabs(grid.panel_of(a)))  # one window: no tabs
        self.assert_in_panels()

    def test_a_new_window_goes_beside_the_window_used_last(self):
        """No panel empty: a new window goes into the panel of the window used before the last one, so that the window
        used last — the image a profile or a zoom is made from, the file looked at last — stays in view."""
        main, grid = self.main, self.grid
        a, b = self.spectrum_window("a.dat"), self.spectrum_window("b.dat")
        main.act_grid_on.trigger()                     # the browser, a, b: 3 panels, none empty
        self.settle()
        main.mdi.setActiveSubWindow(a)
        main.mdi.setActiveSubWindow(b)                 # b used last, a before it
        self.settle()
        d = self.spectrum_window("d.dat")
        self.settle()
        self.assertEqual(grid.panel_of(d), grid.panel_of(a))  # over a, beside b
        self.assertIs(grid.current(grid.panel_of(b)), b)
        e = self.spectrum_window("e.dat")
        self.settle()
        self.assertEqual(grid.panel_of(e), grid.panel_of(b))  # beside d, used last now
        self.assertIs(grid.current(grid.panel_of(d)), d)

    def test_title_bar_dragged_onto_another_panel(self):
        main, grid = self.main, self.grid
        a, b = self.spectrum_window("a.dat"), self.spectrum_window("b.dat")
        main.act_grid_on.trigger()
        self.settle()
        pa, pb = grid.panel_of(a), grid.panel_of(b)
        drag_frame(a, title_bar(a), grid.panel_rects()[pb].center())
        self.settle()
        self.assertEqual((grid.panel_of(a), grid.panel_of(b)), (pb, pa))  # swapped
        self.assert_in_panels()
        drag_frame(a, title_bar(a), grid.panel_rects()[pb].center() + QtCore.QPoint(30, 40))  # within its own panel
        self.settle()
        self.assertEqual(grid.panel_of(a), pb)         # back in place
        self.assert_in_panels()

    def test_edges_fixed_maximized_and_minimized(self):
        main, grid = self.main, self.grid
        a, b = self.spectrum_window("a.dat"), self.spectrum_window("b.dat")
        main.act_grid_on.trigger()
        self.settle()
        size = a.size()
        edge = QtCore.QPoint(a.width() - 2, a.height() // 2)
        drag_frame(a, edge, a.mapToParent(edge) + QtCore.QPoint(60, 0))  # its right edge: no resize
        self.settle()
        self.assertEqual(a.size(), size)
        self.assert_in_panels()
        a.showMaximized()                              # the whole workspace until restored
        self.settle()
        self.assertTrue(a.isMaximized())
        self.assertEqual(a.geometry(), main.mdi.viewport().rect())
        a.showNormal()
        self.settle()
        self.assert_in_panels()
        b.showMinimized()                              # its panel left to the others of it
        self.settle()
        self.assertIsNone(grid.current(grid.panel_of(b)))
        b.showNormal()
        self.settle()
        self.assertIs(grid.current(grid.panel_of(b)), b)
        self.assert_in_panels()

    def test_cascade_and_tile_turn_the_grid_off(self):
        main, grid = self.main, self.grid
        self.spectrum_window("a.dat")
        for action in (main.act_cascade, main.act_tile_vertical, main.act_tile_horizontal):
            main.act_grid_on.trigger()
            self.settle()
            action.trigger()
            self.settle()
            self.assertFalse(grid.active, action.text())
            self.assertTrue(main.act_grid_off.isChecked())
            self.assertFalse(any(w.windowFlags() & FIXED for w in grid.windows()))

    def test_kept_for_the_next_start(self):
        main, grid = self.main, self.grid
        main.act_grid_on.trigger()
        grid.apply_layout(GridLayout.strips([1, 2], sizes=[3, 2]))
        self.settle()
        layout = grid.grid.to_dict()
        second = main_module.MainWindow(open_browser=False)  # (the same settings)
        try:
            self.assertTrue(second.grid_workspace.active)
            self.assertTrue(second.act_grid_on.isChecked())
            self.assertEqual(second.grid_workspace.grid.to_dict(), layout)
        finally:
            second._quitting = True
            second.close()
            second.deleteLater()
            self.settle()

    def test_sessions_keep_the_grid_and_each_windows_panel(self):
        main, grid = self.main, self.grid
        a, b = self.spectrum_window("a.dat"), self.spectrum_window("b.dat")
        main.act_grid_on.trigger()
        grid.apply_layout(GridLayout.regular(2, 2))
        self.settle()
        grid.move_window(b, grid.grid.ids()[3])       # b alone in the last panel
        self.settle()
        layout = grid.grid.to_dict()
        panels = {w.windowTitle(): grid.panel_of(w) for w in (a, b)}
        path = main.save_session_to(self.dir / "work.yisession")
        main.act_grid_off.trigger()
        main.close_data_windows()
        self.settle()
        self.assertEqual(main.load_session_from(path, close_open=True), 2)
        self.settle()
        self.assertTrue(grid.active)
        self.assertEqual(grid.grid.to_dict(), layout)
        self.assertEqual({w.windowTitle(): grid.panel_of(w) for w in main.data_windows()}, panels)
        self.assert_in_panels()


class EditTests(_Main):
    def test_edit_turns_the_grid_on_and_cancel_puts_it_back(self):
        main, grid = self.main, self.grid
        a = self.spectrum_window("a.dat")
        self.settle()
        before = a.geometry()
        dialog = main.grid_workspace_editor()
        self.settle()
        self.assertTrue(grid.active)
        self.assertIs(main.grid_workspace_editor(), dialog)  # (one at a time)
        viewport = main.mdi.viewport()
        self.assertEqual(dialog.overlay.geometry(), viewport.rect())  # over the whole workspace, in front
        self.assertIs([w for w in viewport.children() if isinstance(w, QtWidgets.QWidget) and w.isVisible()][-1],
                      dialog.overlay)
        self.assertEqual(dialog.overlay.selected, [grid.panel_of(a)])  # the active window's panel chosen
        dialog.split(True)
        self.settle()
        self.assertEqual(len(grid.grid.panels), 3)
        dialog.reject()
        self.settle()
        self.assertFalse(grid.active)                  # (it was off)
        self.assertIsNone(grid.editor)
        self.assertEqual(a.geometry(), before)

    def test_tools_and_ok(self):
        main, grid = self.main, self.grid
        a, b, c = (self.spectrum_window(f"{name}.dat") for name in "abc")
        main.act_grid_on.trigger()                     # 4 windows: 2 × 2
        self.settle()
        self.assertEqual(len(grid.grid.panels), 4)
        dialog = main.grid_workspace_editor()
        overlay = dialog.overlay
        overlay.select([grid.panel_of(a)])
        self.assertFalse(dialog.btn_merge.isEnabled())  # (one panel chosen)
        dialog.btn_split_side.click()                  # a new panel beside a's (empty: a was alone)
        self.settle()
        self.assertEqual(len(grid.grid.panels), 5)
        new = overlay.selected[0]
        self.assertEqual(grid.windows_in(new), [])
        overlay.select([grid.panel_of(a), new])
        self.assertTrue(dialog.btn_merge.isEnabled())
        dialog.btn_merge.click()
        self.settle()
        self.assertEqual(len(grid.grid.panels), 4)
        self.assertEqual(overlay.selected, [grid.panel_of(a)])
        overlay.select([grid.panel_of(b)])
        self.assertTrue(dialog.btn_remove.isEnabled())
        gone = grid.panel_of(b)
        dialog.btn_remove.click()                      # b's panel removed: b to the panel that took its place
        self.settle()
        self.assertEqual(len(grid.grid.panels), 3)
        self.assertIsNone(grid.grid.panel(gone))
        self.assertIn(grid.panel_of(b), grid.grid.ids())
        self.assertIsNotNone(grid.tabs(grid.panel_of(b)))  # (stacked there, with tabs)
        dialog.spin_columns.setValue(len(grid.grid.columns) + 1)  # a column more
        self.settle()
        self.assertEqual(dialog.spin_columns.value(), len(grid.grid.columns))
        self.assertEqual(dialog.spin_rows.value(), len(grid.grid.rows))
        dialog.btn_even.click()
        self.assertTrue(all(abs(f - 1 / len(grid.grid.columns)) < 1e-9 for f in grid.grid.columns))
        dialog.preset_buttons[3].click()               # 2 × 2
        self.settle()
        self.assertEqual(grid.grid.to_dict()["panels"], GridLayout.regular(2, 2).to_dict()["panels"])
        self.assertEqual(sorted(grid.panel_of(w) for w in grid.windows()), grid.grid.ids())  # one window each
        self.assert_in_panels()
        dialog.accept()
        self.settle()
        self.assertTrue(grid.active)
        self.assertIsNone(grid.editor)
        self.assertEqual(json.loads(main.settings.value(gw.LAYOUT_KEY)), grid.grid.to_dict())  # kept

    def test_delete_key_removes_the_panels_chosen(self):
        """Delete (on a Mac the key marked delete too) removes the panels chosen, on the workspace or in Edit's window —
        not the main window's Delete then (texts, profiles on a map)."""
        main, grid = self.main, self.grid
        main.act_grid_on.trigger()                     # the browser alone: 2 panels
        dialog = main.grid_workspace_editor()
        dialog.split(True)                             # 3 panels
        self.settle()
        overlay = dialog.overlay
        removed = []
        with mock.patch.object(main, "delete_on_map", lambda: removed.append("map")):
            overlay.select(grid.grid.ids()[-1:])
            override = QtGui.QKeyEvent(EVENTS.ShortcutOverride, QtCore.Qt.Key.Key_Delete,
                                       QtCore.Qt.KeyboardModifier.NoModifier)
            QtWidgets.QApplication.sendEvent(overlay, override)
            self.assertTrue(override.isAccepted())     # (the key is the grid's while it is edited)
            overlay.setFocus()
            QtWidgets.QApplication.sendEvent(overlay, QtGui.QKeyEvent(
                EVENTS.KeyPress, QtCore.Qt.Key.Key_Delete, QtCore.Qt.KeyboardModifier.NoModifier))
            self.settle()
            self.assertEqual(len(grid.grid.panels), 2)
            self.assertEqual(removed, [])
            self.assertEqual(dialog._delete_key.keys(), portable.delete_keys())  # in Edit's window too
            overlay.select(grid.grid.ids()[-1:])
            dialog._delete_key.activated.emit()
            self.settle()
            self.assertEqual(len(grid.grid.panels), 1)
            mac = portable.delete_keys("darwin")       # a Mac: its delete key (Qt's Backspace)
            with mock.patch.object(portable, "delete_keys", lambda platform=None: mac):
                dialog.split(False)
                overlay.select(grid.grid.ids()[-1:])
                QtWidgets.QApplication.sendEvent(overlay, QtGui.QKeyEvent(
                    EVENTS.KeyPress, QtCore.Qt.Key.Key_Backspace, QtCore.Qt.KeyboardModifier.NoModifier))
                self.settle()
                self.assertEqual(len(grid.grid.panels), 1)
        dialog.accept()

    def test_lines_and_windows_dragged_on_the_workspace(self):
        main, grid = self.main, self.grid
        a, b = self.spectrum_window("a.dat"), self.spectrum_window("b.dat")
        main.act_grid_on.trigger()                     # 3 columns
        self.settle()
        dialog = main.grid_workspace_editor()
        overlay = dialog.overlay
        width = a.width()
        xs = GridLayout.edges(grid.grid.columns, overlay.width())
        middle = overlay.height() // 2
        between = grid.grid.number(grid.panel_of(a))  # (the line after a's column)
        send_mouse(overlay, EVENTS.MouseButtonPress, QtCore.QPoint(xs[between], middle))
        send_mouse(overlay, EVENTS.MouseMove, QtCore.QPoint(xs[between] + 100, middle), NO_BUTTON, LEFT)
        send_mouse(overlay, EVENTS.MouseButtonRelease, QtCore.QPoint(xs[between] + 100, middle), LEFT, NO_BUTTON)
        self.settle()
        self.assertEqual(a.width(), width + 100)       # the windows follow the line
        self.assert_in_panels()
        cards, _more = overlay._cards(grid.panel_of(a), grid.panel_rects()[grid.panel_of(a)])
        card = cards[0][0]
        pa, pb = grid.panel_of(a), grid.panel_of(b)
        send_mouse(overlay, EVENTS.MouseButtonPress, card.center())   # a's card onto b's panel
        target = grid.panel_rects()[pb].center()
        send_mouse(overlay, EVENTS.MouseMove, target, NO_BUTTON, LEFT)
        send_mouse(overlay, EVENTS.MouseButtonRelease, target, LEFT, NO_BUTTON)
        self.settle()
        self.assertEqual((grid.panel_of(a), grid.panel_of(b)), (pb, pa))
        self.assertEqual(overlay.selected, [pb])
        clicked = grid.panel_rects()[pa].center() + QtCore.QPoint(0, 60)
        send_mouse(overlay, EVENTS.MouseButtonPress, clicked, LEFT, LEFT, QtCore.Qt.KeyboardModifier.ControlModifier)
        send_mouse(overlay, EVENTS.MouseButtonRelease, clicked, LEFT, NO_BUTTON)
        self.assertEqual(overlay.selected, [pb, pa])   # Ctrl: a second panel chosen
        overlay.grab()                                 # (it draws)
        dialog.accept()


class PlotsOnlyTests(_Main):
    """Edit ▸ Show only the data plots (user's wish): each data window its data plot alone, filling its panel — the
    window's own settings untouched."""

    def open_windows(self) -> list[QtWidgets.QMdiSubWindow]:
        main = self.main
        grid_path, _cube = sf.write_nanonis_3ds(self.dir / "grid.3ds")
        return [main.add_data_window(load_file(sf.write_nanonis_sxm(self.dir / "topo.sxm"))[0]),
                self.spectrum_window("curve.dat"),
                main.add_data_window(load_file(grid_path)[0]),
                main.add_data_window(read_vert_line(sf.write_createc_line(self.dir, n=5))),
                main.add_data_window(qpi_stack()),
                main.add_data_window(make_movie([small_image("a.sxm"), small_image("b.sxm", 0.5)], "MOVIE_1",
                                                Path("MOVIE_1.mpp")))]

    def assert_alone(self, window: QtWidgets.QMdiSubWindow, plot: QtWidgets.QWidget) -> None:
        self.assertIs(self.grid.plot_shown_alone(window), plot, type(window.widget()).__name__)
        self.assertEqual(rect_in(plot, window), window.contentsRect())  # the plot fills the window's inside
        self.assertEqual(QtWidgets.QWidget.mask(window.widget()), QtGui.QRegion(rect_in(plot, window.widget())))
        self.assertFalse(window.layout().isEnabled())

    def assert_whole(self, window: QtWidgets.QMdiSubWindow) -> None:
        self.assertIsNone(self.grid.plot_shown_alone(window))
        self.assertTrue(window.layout().isEnabled())
        self.assertTrue(QtWidgets.QWidget.mask(window.widget()).isEmpty())
        self.assertEqual(window.widget().geometry(), window.contentsRect())

    def test_each_window_shows_its_data_plot_alone(self):
        main, grid = self.main, self.grid
        windows = self.open_windows()
        image, curve, grid_window, line, qpi_window, movie = windows
        browser = main.browser_windows[0]
        curve.widget().tabs.setCurrentIndex(1)         # (its Info tab: the plot's tab shown meanwhile)
        main.act_grid_on.trigger()                     # 7 windows: 7 panels
        self.settle()
        panel_width = curve.widget().splitter.sizes()[0]
        dialog = main.grid_workspace_editor()
        self.assertFalse(dialog.check_plots_only.isChecked())
        dialog.check_plots_only.setChecked(True)
        self.settle()
        plots = [image.widget().view_stack, curve.widget().plot, grid_window.widget().map, line.widget().map,
                 qpi_window.widget().map, movie.widget().view_stack]
        for window, plot in zip(windows, plots):
            self.assert_alone(window, plot)
        self.assertIsNone(grid.plot_shown_alone(browser))  # (a data browser: as it is)
        self.assertTrue(browser.layout().isEnabled())
        self.assertEqual(curve.widget().tabs.currentIndex(), 0)
        # the parts around a plot out of sight, their sizes and the window's settings untouched
        side = curve.widget().splitter.widget(0)
        self.assertFalse(rect_in(side, curve).intersects(curve.contentsRect()))
        self.assertEqual(curve.widget().splitter.sizes()[0], panel_width)
        self.assertTrue(curve.widget().side_panel_shown())
        self.assertTrue(curve.widget().view_state()["side_panel"])
        self.assertFalse(rect_in(line.widget().cuts, line).intersects(line.contentsRect()))
        dialog.accept()
        self.settle()
        self.assertTrue(main.settings.value(gw.PLOTS_ONLY_KEY, type=bool))  # (kept for the next start)
        main.resize(1000, 700)                         # the panels smaller: each plot fitted again
        self.settle()
        for window, plot in zip(windows, plots):
            self.assert_alone(window, plot)
        main.mdi.setActiveSubWindow(grid_window)       # a grid's expanded mode: its maps side by side, alone
        main.toggle_expanded()
        self.settle()
        self.assert_alone(grid_window, grid_window.widget().stack)
        main.toggle_expanded()
        self.settle()
        self.assert_alone(grid_window, grid_window.widget().map)
        curve.showMaximized()                          # maximized: the whole workspace
        self.settle()
        self.assert_alone(curve, plots[1])
        self.assertEqual(rect_in(plots[1], curve).size(), main.mdi.viewport().size())
        curve.showNormal()
        self.settle()
        self.assert_alone(curve, plots[1])
        main.act_grid_off.trigger()                    # Off: every window whole again
        self.settle()
        for window in windows:
            self.assert_whole(window)
        self.assertEqual(curve.widget().tabs.currentIndex(), 1)
        main.act_grid_on.trigger()                     # On again: the option kept
        self.settle()
        self.assert_alone(curve, plots[1])

    def test_menu_item_follows_and_turns_the_grid_on(self):
        main, grid = self.main, self.grid
        curve = self.spectrum_window("curve.dat")
        self.settle()
        main.act_grid_plots_only.trigger()             # ticked with the grid off: the grid on, the plots alone
        self.settle()
        self.assertTrue(grid.active and grid.plots_only and main.act_grid_plots_only.isChecked())
        self.assert_alone(curve, curve.widget().plot)
        dialog = main.grid_workspace_editor()
        self.assertTrue(dialog.check_plots_only.isChecked())
        main.act_grid_plots_only.trigger()             # unticked in the menu: Edit's tick box follows
        self.settle()
        self.assertFalse(dialog.check_plots_only.isChecked())
        self.assert_whole(curve)
        dialog.check_plots_only.setChecked(True)       # ticked in Edit: the menu follows
        self.assertTrue(main.act_grid_plots_only.isChecked())
        dialog.check_plots_only.setChecked(False)
        dialog.reject()                                # Cancel: as when Edit was opened (ticked)
        self.settle()
        self.assertTrue(main.act_grid_plots_only.isChecked())
        self.assert_alone(curve, curve.widget().plot)
        main.act_grid_off.trigger()
        main.act_grid_plots_only.setChecked(False)
        self.assertFalse(grid.active)

    def test_cancel_and_sessions(self):
        main, grid = self.main, self.grid
        curve = self.spectrum_window("curve.dat")
        main.act_grid_on.trigger()
        self.settle()
        dialog = main.grid_workspace_editor()
        dialog.check_plots_only.setChecked(True)
        self.settle()
        self.assert_alone(curve, curve.widget().plot)
        dialog.reject()                                # Cancel: the windows whole again
        self.settle()
        self.assertFalse(grid.plots_only)
        self.assert_whole(curve)
        grid.set_plots_only(True)
        self.settle()
        path = main.save_session_to(self.dir / "plots.yisession")
        main.act_grid_off.trigger()
        grid.plots_only = False
        main.close_data_windows()
        self.settle()
        self.assertEqual(main.load_session_from(path, close_open=True), 1)
        self.settle()
        self.assertTrue(grid.active and grid.plots_only)
        loaded = main.data_windows()[0]
        self.assert_alone(loaded, loaded.widget().plot)


if __name__ == "__main__":
    unittest.main()
