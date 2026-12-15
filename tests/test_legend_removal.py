# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the legend removed from a graph of curves with the Delete key and brought back with its *Show legend*
button (beside the grid lines button): a click chooses the legend (a dashed frame, left out of copies), Delete or
Backspace hides it — its entries still follow the curves drawn —, the button shows it again as it is then."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, SpectrumData  # noqa: E402
from yispm.gui import clipboard  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.curve_style import (LEGEND_BIG_STEP, CurveStyle, LegendStyle, apply_style, chosen_legend,  # noqa: E402
                                    legend_place, legend_removed, legend_restorable, remove_legend, restore_legend,
                                    set_legend_place)
from yispm.gui.data_windows import create_data_window  # noqa: E402
from yispm.io import load_file  # noqa: E402

from . import synthetic_files as sf  # noqa: E402
from .test_line_tools import line  # noqa: E402

CHECKED, UNCHECKED = QtCore.Qt.CheckState.Checked, QtCore.Qt.CheckState.Unchecked


def click(plot, scene_point: QtCore.QPointF) -> None:
    """A left click on ``plot`` at ``scene_point`` (press and release on its viewport, as the mouse)."""
    point = QtCore.QPointF(plot.mapFromScene(scene_point))
    left, none = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.NoButton
    for kind in (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease):
        QtWidgets.QApplication.sendEvent(plot.viewport(), QtGui.QMouseEvent(
            kind, point, plot.viewport().mapToGlobal(point.toPoint()).toPointF(), left,
            left if kind == QtCore.QEvent.Type.MouseButtonPress else none, QtCore.Qt.KeyboardModifier.NoModifier))
        QtCore.QThread.msleep(30)
        APP.processEvents()


def click_label(plot, legend, row: int = 0) -> None:
    """A click on the name of entry ``row`` of the legend (not its line: that hides the curve)."""
    _sample, label = legend.items[row]
    click(plot, label.sceneBoundingRect().center())


def hover(plot, inside: bool) -> None:
    """The mouse over the graph (``inside``) or not, as pyqtgraph tells the graph."""
    item = plot.getPlotItem()
    item.mouseHovering = inside
    item.updateButtons()


def names(legend) -> list[str]:
    return [label.text for _sample, label in legend.items]


class _Windows(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        APP.processEvents()
        self.tmp.cleanup()

    def window(self, dataset=None, size=(640, 480)):
        window = create_data_window(dataset or load_file(sf.write_nanonis_dat(self.dir / "spec.dat"))[0])
        window.resize(*size)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window


class CurveWindowTests(_Windows):
    def test_delete_hides_the_legend_and_its_button_brings_it_back(self):
        """A click on the legend chooses it (dashed frame, not in copies); Delete hides it and Show legend — right of
        the grid lines button, with the mouse over the graph only, not in copies — shows it again, listing the curves
        drawn meanwhile."""
        w = self.window()
        plot, item = w.plot, w.plot.getPlotItem()
        legend, button, grid = item.legend, w.plot.legend_button, w.plot.grid_button
        self.assertEqual(button.text, "Show legend")
        self.assertIs(button.parentItem(), item)                                # inside the graph...
        self.assertGreater(button.pos().x(), grid.pos().x() + grid.boundingRect().width())  # ...right of the grid
        self.assertAlmostEqual(button.pos().y() + button.boundingRect().height(),
                               grid.pos().y() + grid.boundingRect().height(), delta=1.0)  # (bottoms aligned)
        self.assertEqual(names(legend), ["LI Demod 1 X"])
        hover(plot, True)
        self.assertFalse(button.isVisible())                                   # nothing to bring back
        self.assertFalse(chosen_legend(plot))
        click_label(plot, legend)
        self.assertTrue(chosen_legend(plot))
        frame = legend._choice
        self.assertTrue(frame.isVisible())
        self.assertEqual(frame.pen().style(), QtCore.Qt.PenStyle.DashLine)
        self.assertTrue(frame.rect().contains(legend.boundingRect()))         # around the whole legend
        with clipboard.export_look(plot):
            self.assertFalse(frame.isVisible())                                 # not in copies
        self.assertTrue(frame.isVisible())
        self.assertTrue(all(c.isVisible() for c in item.listDataItems()))     # (a click on a name: the curve stays)

        QTest.keyClick(plot, QtCore.Qt.Key.Key_Delete)
        APP.processEvents()
        self.assertFalse(legend.isVisible())
        self.assertTrue(legend_removed(plot))
        self.assertIs(item.legend, legend)                                      # hidden, not deleted
        self.assertFalse(chosen_legend(plot))
        self.assertTrue(button.isVisible())                                    # the mouse over the graph
        with clipboard.export_look(plot):
            self.assertFalse(button.isVisible())                                # not in copies
        hover(plot, False)
        self.assertFalse(button.isVisible())
        hover(plot, True)
        self.assertTrue(button.isVisible())

        # The curves change meanwhile: the legend follows them, still hidden
        sf.show_current(w)                                                     # (forward and backward)
        APP.processEvents()
        currents = [c.label for c in w.dataset.channels if c.name == "Current"]
        self.assertEqual(len(currents), 2)
        self.assertFalse(legend.isVisible())
        self.assertEqual(names(legend), currents)
        self.assertTrue(button.isVisible())

        button.clicked.emit(button)
        APP.processEvents()
        self.assertTrue(legend.isVisible())
        self.assertFalse(legend_removed(plot))
        self.assertFalse(button.isVisible())
        self.assertEqual(names(legend), currents)                              # as it is now
        widest = max(label.boundingRect().width() for _sample, label in legend.items)
        self.assertGreaterEqual(legend.boundingRect().width(), widest)        # (its size from its names now)
        legend_rect, box = legend.sceneBoundingRect(), item.vb.sceneBoundingRect()
        self.assertAlmostEqual(legend_rect.right(), box.right() - 10, delta=1.0)  # in its corner, as before
        self.assertAlmostEqual(legend_rect.top(), box.top() + 10, delta=1.0)

    def test_only_the_legend_chosen_goes(self):
        """Delete with the legend not chosen (a click beside it) leaves it; Backspace also removes it; a legend not
        shown (or a removed one) is not removed again, and restore_legend does nothing to a legend that is there."""
        w = self.window()
        plot, legend = w.plot, w.plot.getPlotItem().legend
        click_label(plot, legend)
        self.assertTrue(chosen_legend(plot))
        click(plot, plot.getPlotItem().vb.sceneBoundingRect().center())       # beside it, on the graph
        self.assertFalse(chosen_legend(plot))
        self.assertFalse(legend._choice.isVisible())
        QTest.keyClick(plot, QtCore.Qt.Key.Key_Delete)
        APP.processEvents()
        self.assertTrue(legend.isVisible())                                    # nothing chosen: nothing goes
        self.assertFalse(restore_legend(plot))
        click_label(plot, legend)
        QTest.keyClick(plot, QtCore.Qt.Key.Key_Backspace)
        APP.processEvents()
        self.assertFalse(legend.isVisible())
        self.assertFalse(remove_legend(plot))                                  # (already)
        self.assertTrue(restore_legend(plot))
        self.assertTrue(legend.isVisible())

    def test_drawn_settings_keep_it_removed(self):
        """Curve drawn settings applied (or the curves drawn again) while the legend is removed: still hidden; brought
        back, it has their look (here: a frame)."""
        w = self.window()
        plot, legend = w.plot, w.plot.getPlotItem().legend
        self.assertTrue(remove_legend(plot))
        apply_style(plot, CurveStyle(legend=LegendStyle(show=True, frame=True)))
        APP.processEvents()
        self.assertFalse(legend.isVisible())
        w.update_plot()
        self.assertFalse(legend.isVisible())
        self.assertTrue(restore_legend(plot))
        self.assertTrue(legend.isVisible())
        self.assertIsNotNone(legend.opts["pen"])
        apply_style(plot, CurveStyle(legend=LegendStyle(show=False)))         # the settings hide it: hidden
        self.assertFalse(legend.isVisible())
        self.assertTrue(remove_legend(plot) is False)                          # (not shown: nothing to remove)

    def test_many_curves_no_button(self):
        """More curves than a window's legend lists: no legend, so nothing to bring back — the button shows again
        when fewer curves are drawn (the legend still removed); brought back, it lists them."""
        x = np.linspace(-1.0, 1.0, 11)
        channels = [Channel(name=f"Curve {k}", unit="A", data=(k + 1) * x * 1e-9) for k in range(20)]
        dataset = SpectrumData(name="many.dat", source_path=Path("many.dat"), source_format="test", channels=channels,
                               x=Axis(name="Bias", unit="V", values=x))
        w = self.window(dataset)
        plot, legend, button = w.plot, w.plot.getPlotItem().legend, w.plot.legend_button
        for k in range(2):
            w.channel_list.item(k).setCheckState(CHECKED)
        self.assertTrue(legend.isVisible())
        self.assertTrue(remove_legend(plot))
        hover(plot, True)
        self.assertTrue(button.isVisible())
        for k in range(w.channel_list.count()):                                # 20 curves: no legend
            w.channel_list.item(k).setCheckState(CHECKED)
        hover(plot, True)
        self.assertFalse(legend_restorable(plot))
        self.assertFalse(button.isVisible())
        for k in range(3, w.channel_list.count()):                             # 3 curves again
            w.channel_list.item(k).setCheckState(UNCHECKED)
        hover(plot, True)
        self.assertTrue(button.isVisible())
        self.assertFalse(legend.isVisible())                                   # (still removed)
        button.clicked.emit(button)
        self.assertTrue(legend.isVisible())
        self.assertEqual(len(legend.items), 3)


def settle() -> None:
    """The graphs laid out (their axes take their width over a few rounds of events)."""
    for _ in range(10):
        APP.processEvents()


def legend_offsets(plot) -> tuple[float, float]:
    """Where the legend of ``plot`` is: its left and top edges from the curves' area's (pixels)."""
    item = plot.getPlotItem()
    legend, box = item.legend.sceneBoundingRect(), item.vb.sceneBoundingRect()
    return legend.left() - box.left(), legend.top() - box.top()


def drag_legend(legend, dx: float, dy: float) -> None:
    """The mouse dragging ``legend`` by (``dx``, ``dy``) pixels and letting it go (pyqtgraph's drag event)."""

    class Drag:
        def button(self):
            return QtCore.Qt.MouseButton.LeftButton

        def accept(self):
            pass

        def pos(self):
            return QtCore.QPointF(dx, dy)

        def lastPos(self):  # noqa: N802 (pyqtgraph)
            return QtCore.QPointF(0.0, 0.0)

        def isFinish(self):  # noqa: N802 (pyqtgraph)
            return True

    legend.mouseDragEvent(Drag())


class LegendPlaceTests(_Windows):
    def test_arrow_keys_move_the_legend_chosen(self):
        """The user's wish: the legend chosen (clicked) moves a pixel with each arrow key, ten with Shift, kept inside
        the curves' area; not chosen, the arrow keys leave it.  Then where it was put when the curves are drawn again or
        the drawn settings are applied with the same Place — another Place takes it there."""
        w = self.window()
        plot = w.plot
        legend = plot.getPlotItem().legend
        settle()
        x0, y0 = legend_offsets(plot)
        QTest.keyClick(plot, QtCore.Qt.Key.Key_Left)                            # not chosen: not moved
        APP.processEvents()
        self.assertEqual(legend_offsets(plot), (x0, y0))
        self.assertIsNone(legend_place(plot))
        click_label(plot, legend)
        self.assertTrue(chosen_legend(plot))
        for key in (QtCore.Qt.Key.Key_Left, QtCore.Qt.Key.Key_Left, QtCore.Qt.Key.Key_Down):
            QTest.keyClick(plot, key)
        APP.processEvents()
        x, y = legend_offsets(plot)
        self.assertAlmostEqual(x, x0 - 2, delta=0.01)
        self.assertAlmostEqual(y, y0 + 1, delta=0.01)
        QTest.keyClick(plot, QtCore.Qt.Key.Key_Down, QtCore.Qt.KeyboardModifier.ShiftModifier)
        APP.processEvents()
        self.assertAlmostEqual(legend_offsets(plot)[1], y0 + 1 + LEGEND_BIG_STEP, delta=0.01)
        self.assertTrue(chosen_legend(plot))                                    # still chosen
        self.assertTrue(legend._choice.isVisible())
        self.assertTrue(legend._choice.sceneBoundingRect().contains(legend.sceneBoundingRect()))  # (its frame along)
        for _ in range(60):                                                     # up to the top: no further
            QTest.keyClick(plot, QtCore.Qt.Key.Key_Up, QtCore.Qt.KeyboardModifier.ShiftModifier)
        APP.processEvents()
        self.assertAlmostEqual(legend_offsets(plot)[1], 0.0, delta=0.01)
        moved, place = legend_offsets(plot), legend_place(plot)
        w.update_plot()                                                         # drawn again: where it was put
        APP.processEvents()
        self.assertEqual(legend_offsets(plot), moved)
        # first drawn settings, top right: still where it was put (its anchor in the curves' area, whose size the
        # settings change a little)
        apply_style(plot, CurveStyle(legend=LegendStyle(show=True, frame=True)))
        settle()
        self.assertEqual({k: v for k, v in legend_place(plot).items() if k != "place"},
                         {k: v for k, v in place.items() if k != "place"})
        self.assertAlmostEqual(legend_offsets(plot)[1], 0.0, delta=0.01)       # (at the top still)
        self.assertGreater(plot.getPlotItem().vb.sceneBoundingRect().right() - legend.sceneBoundingRect().right(),
                           11.0)                                                # (not back in its corner: 10 px in)
        apply_style(plot, CurveStyle(legend=LegendStyle(show=True, position="bottom left")))
        APP.processEvents()
        self.assertAlmostEqual(legend_offsets(plot)[0], 10.0, delta=1.0)       # another Place: there
        self.assertIsNone(legend_place(plot))

    def test_a_copy_of_the_window_keeps_the_legend_where_it_was_put(self):
        """The window's settings (sessions, Edit ▸ Copy / Paste) hold where the legend was put — dragged or moved with
        the keys, with or without drawn settings —; a window opened with them shows it there, also at another size
        (the same place in its curves' area), and keeps it there when drawn again."""
        for styled in (False, True):
            with self.subTest(styled=styled):
                w = self.window()
                plot = w.plot
                if styled:
                    apply_style(plot, CurveStyle(legend=LegendStyle(show=True, position="bottom right")))
                settle()
                drag_legend(plot.getPlotItem().legend, -30.0, -40.0 if styled else 120.0)
                APP.processEvents()
                state = w.view_state()
                self.assertIn("legend_places", state)
                moved = legend_offsets(plot)

                copy = self.window(load_file(sf.write_nanonis_dat(self.dir / "copy.dat"))[0])
                settle()
                self.assertNotAlmostEqual(legend_offsets(copy.plot)[1], moved[1], delta=5.0)  # (at first: top right)
                copy.apply_view_state(state)
                settle()
                x, y = legend_offsets(copy.plot)
                self.assertAlmostEqual(x, moved[0], delta=1.0)
                self.assertAlmostEqual(y, moved[1], delta=1.0)
                copy.update_plot()
                APP.processEvents()
                self.assertAlmostEqual(legend_offsets(copy.plot)[0], x, delta=0.5)
                if styled:  # (its drawn settings again, the same Place: still where it was put)
                    apply_style(copy.plot, copy.plot.curve_style)
                    APP.processEvents()
                    self.assertAlmostEqual(legend_offsets(copy.plot)[0], x, delta=0.5)
                self.assertEqual(legend_place(copy.plot), state["legend_places"]["0"])  # (saved again the same)
                area = copy.plot.getPlotItem().vb.sceneBoundingRect()
                copy.resize(900, 640)                                           # larger: inside it still
                settle()
                bigger = copy.plot.getPlotItem().vb.sceneBoundingRect()
                self.assertGreater(bigger.width(), area.width() + 100)
                self.assertTrue(bigger.contains(copy.plot.getPlotItem().legend.sceneBoundingRect()))
                self.assertEqual(legend_place(copy.plot), state["legend_places"]["0"])

    def test_a_legend_at_its_place_is_not_saved(self):
        """A legend not moved: nothing saved (it is at its own place); settings saved without it still open."""
        w = self.window()
        self.assertNotIn("legend_places", w.view_state())
        w.apply_view_state({**w.view_state(), "legend_places": {"0": {"item": "bad"}, "x": {}, "7": {}}})
        APP.processEvents()
        self.assertIsNone(legend_place(w.plot))


class LineWindowTests(_Windows):
    def test_cut_legend_and_create_window_button(self):
        """Multiple cuts of a line window: their legend removed with Delete; Create window then right of Show legend
        (both right of the grid lines button), back beside the grid button once the legend is brought back.  One cut a
        graph again: no legend to bring back (no button); several cuts again: still removed, the button again."""
        w = self.window(line(), size=(1100, 640))
        w.set_cut_mode("multi_pos")
        APP.processEvents()
        plot = w.spectrum
        item, legend = plot.getPlotItem(), plot.getPlotItem().legend
        grid, show, create = plot.grid_button, plot.legend_button, plot.create_button
        self.assertTrue(legend.isVisible())
        hover(plot, True)
        beside_grid = create.pos().x()
        self.assertGreater(beside_grid, grid.pos().x() + grid.boundingRect().width())
        click_label(plot, legend)
        self.assertTrue(chosen_legend(plot))
        QTest.keyClick(plot, QtCore.Qt.Key.Key_Delete)
        APP.processEvents()
        self.assertFalse(legend.isVisible())
        self.assertTrue(show.isVisible() and create.isVisible())
        self.assertGreater(show.pos().x(), grid.pos().x() + grid.boundingRect().width())   # Show legend: by the grid
        self.assertGreaterEqual(create.pos().x(), show.pos().x() + show.boundingRect().width())  # then Create window
        w.set_cut_mode("both")                                                 # one cut a graph: no legend
        hover(plot, True)
        self.assertFalse(show.isVisible())
        self.assertAlmostEqual(create.pos().x(), beside_grid)
        w.set_cut_mode("multi_pos")
        hover(plot, True)
        self.assertFalse(legend.isVisible())                                   # still removed
        self.assertTrue(show.isVisible())
        show.clicked.emit(show)
        self.assertTrue(legend.isVisible())
        self.assertEqual(len(legend.items), len(item.listDataItems()))
        self.assertFalse(show.isVisible())
        self.assertAlmostEqual(create.pos().x(), beside_grid)

    def test_a_legend_made_later_goes_where_it_was_put(self):
        """Settings restored on a graph whose legend is not made yet (one cut a graph): the legend goes where it was
        put once it is made (Multiple line cuts)."""
        w = self.window(line(), size=(1100, 640))
        w.set_cut_mode("multi_pos")
        APP.processEvents()
        drag_legend(w.spectrum.getPlotItem().legend, -120.0, 90.0)
        APP.processEvents()
        place, moved = legend_place(w.spectrum), legend_offsets(w.spectrum)
        self.assertIsNotNone(place)
        other = self.window(line(), size=(1100, 640))
        self.assertIsNone(other.spectrum.getPlotItem().legend)                # one cut: no legend yet
        self.assertTrue(set_legend_place(other.spectrum, place))
        other.set_cut_mode("multi_pos")
        APP.processEvents()
        x, y = legend_offsets(other.spectrum)
        self.assertAlmostEqual(x, moved[0], delta=1.0)
        self.assertAlmostEqual(y, moved[1], delta=1.0)
        self.assertEqual(legend_place(other.spectrum), place)


class MainWindowTests(unittest.TestCase):
    def test_delete_key_in_the_main_window(self):
        """In the program: the legend clicked on a curve window's graph, then the Delete key (also the main window's
        key, for profiles and localizations): the legend goes, its button brings it back.  The main window's Delete
        (:meth:`delete_on_map`) also takes the legend chosen; with none chosen, nothing."""
        tmp = tempfile.TemporaryDirectory()
        main = main_module.MainWindow()
        main.resize(1100, 700)
        main.show()
        APP.processEvents()
        try:
            window = main.add_data_window(load_file(sf.write_nanonis_dat(Path(tmp.name) / "a.dat"))[0])
            APP.processEvents()
            plot = window.widget().plot
            legend = plot.getPlotItem().legend
            main.activateWindow()                                                     # (the user's program)
            QTest.qWaitForWindowActive(main, 2000)
            click_label(plot, legend)
            self.assertTrue(chosen_legend(plot) and legend._choice.isVisible())
            QTest.keyClick(APP.focusWidget() or plot, QtCore.Qt.Key.Key_Delete)
            APP.processEvents()
            self.assertFalse(legend.isVisible())
            self.assertTrue(legend_removed(plot))
            plot.legend_button.clicked.emit(plot.legend_button)
            self.assertTrue(legend.isVisible())
            self.assertFalse(main.delete_on_map())                                   # none chosen: nothing
            self.assertTrue(legend.isVisible())
            click_label(plot, legend)
            self.assertTrue(main.delete_on_map())
            self.assertFalse(legend.isVisible())
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()
            tmp.cleanup()

    def test_session_keeps_the_legend_where_it_was_put(self):
        """The user's case: a legend moved (clicked, then the arrow keys) in a curve window and in the cut of a line
        window with Multiple line cuts, the session saved and loaded: each legend where it was put, not back at the
        top right."""
        tmp = tempfile.TemporaryDirectory()
        main = main_module.MainWindow()
        main.resize(1400, 900)
        main.show()
        APP.processEvents()
        try:
            curves_window = main.add_data_window(load_file(sf.write_nanonis_dat(Path(tmp.name) / "a.dat"))[0])
            cuts_window = main.add_data_window(line())
            curves, cuts = curves_window.widget(), cuts_window.widget()
            cuts.set_cut_mode("multi_pos")
            APP.processEvents()
            moved = []
            for window, plot in ((curves_window, curves.plot), (cuts_window, cuts.spectrum)):
                legend = plot.getPlotItem().legend
                main.mdi.setActiveSubWindow(window)
                APP.processEvents()
                click_label(plot, legend)
                self.assertTrue(chosen_legend(plot))
                for key in (QtCore.Qt.Key.Key_Left, QtCore.Qt.Key.Key_Down):
                    for _ in range(4):
                        QTest.keyClick(plot, key, QtCore.Qt.KeyboardModifier.ShiftModifier)
                APP.processEvents()
                moved.append(legend_offsets(plot))
            self.assertGreater(moved[0][1], 30.0)                                       # (moved down from the top)
            saved = main.save_session_to(Path(tmp.name) / "work.yisession")
            self.assertEqual(main.load_session_from(saved, close_open=True), 2)
            APP.processEvents()
            widgets = [w.widget() for w in main.data_windows()]
            restored = [next(w for w in widgets if type(w) is type(curves)).plot,
                        next(w for w in widgets if type(w) is type(cuts)).spectrum]
            for plot, (x, y) in zip(restored, moved):
                self.assertTrue(plot.getPlotItem().legend.isVisible())
                rx, ry = legend_offsets(plot)
                self.assertAlmostEqual(rx, x, delta=1.5)
                self.assertAlmostEqual(ry, y, delta=1.5)
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
