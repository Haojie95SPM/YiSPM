# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Zoom and Multiple zoom on images (an area drawn with the mouse opens in a new window)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import ImageWindow  # noqa: E402
from yispm.gui.image_tools import ZoomSelection, zoom_mapping  # noqa: E402
from yispm.processing import LOCAL_POLY_FIT, subtract_plane  # noqa: E402

ROWS, COLS = 40, 60  # 0.1 nm pixels: 6 nm × 4 nm


def surface(seed: int = 0) -> np.ndarray:
    rows, cols = np.indices((ROWS, COLS), dtype=float)
    return 1e-11 * (cols + 0.5 * rows) + 1e-12 * np.random.default_rng(seed).normal(size=(ROWS, COLS))


def image(z: np.ndarray, name: str = "lattice", size: float = COLS * 1e-10) -> ImageData:
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=size,
                     y_size=size * ROWS / COLS, channels=[Channel(name="Z", unit="m", data=z),
                                                          Channel(name="Current", unit="A", data=2 * z)])


def send(plot, kind, x: float, y: float, button=QtCore.Qt.MouseButton.LeftButton,
         modifiers=QtCore.Qt.KeyboardModifier.NoModifier) -> None:
    """A mouse event at axis coordinates (x, y) of ``plot``."""
    scene = plot.plot.vb.mapViewToScene(QtCore.QPointF(x, y))
    point = QtCore.QPointF(plot.mapFromScene(scene))
    buttons = QtCore.Qt.MouseButton.NoButton if kind == QtCore.QEvent.Type.MouseButtonRelease else button
    pressed = button if kind != QtCore.QEvent.Type.MouseMove else QtCore.Qt.MouseButton.NoButton
    QtWidgets.QApplication.sendEvent(plot.viewport(), QtGui.QMouseEvent(
        kind, point, plot.viewport().mapToGlobal(point.toPoint()).toPointF(), pressed, buttons, modifiers))


def drag(plot, start, end, modifiers=QtCore.Qt.KeyboardModifier.NoModifier) -> None:
    send(plot, QtCore.QEvent.Type.MouseButtonPress, *start)
    send(plot, QtCore.QEvent.Type.MouseMove, *end, modifiers=modifiers)
    send(plot, QtCore.QEvent.Type.MouseButtonRelease, *end)


def at(col: float, row_from_top: float) -> tuple[float, float]:
    """Axis coordinates (m) of a position in pixels (row 0 at the top)."""
    return col * 1e-10, (ROWS - row_from_top) * 1e-10


class ZoomDatasetTests(unittest.TestCase):
    def setUp(self):
        self.window = ImageWindow(image(surface()))
        self.window.resize(640, 520)
        self.window.show()
        APP.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()

    def test_the_area_as_displayed_in_a_new_image(self):
        w = self.window
        w.apply_step("plane")
        zoom = w.zoom_dataset([10, 30, 5, 45])                       # rows 10…29, columns 5…44
        self.assertEqual(zoom.name, "lattice (zoom)")
        self.assertEqual(zoom.shape, (20, 40))
        np.testing.assert_allclose(zoom.channels[0].data, subtract_plane(surface())[10:30, 5:45])  # processed
        np.testing.assert_allclose(zoom.channels[1].data, subtract_plane(2 * surface())[10:30, 5:45])
        self.assertAlmostEqual(zoom.x_size, 40e-10)
        self.assertAlmostEqual(zoom.y_size, 20e-10)
        self.assertAlmostEqual(zoom.x_offset, (25 - 30) * 1e-10)       # its centre: column 25 of 60
        self.assertAlmostEqual(zoom.y_offset, (20 - 20) * 1e-10)       # row 20 of 40 (upwards)
        self.assertIn("global plane subtracted", zoom.channels[0].meta["Processing"])
        self.assertIn("zoom 40×20 px", zoom.channels[0].meta["Processing"])
        self.assertEqual(w.dataset.shape, (ROWS, COLS))                 # the image itself is not changed
        zoom.channels[0].data[0, 0] = 1.0
        self.assertNotEqual(w.processed_data()[10, 5], 1.0)             # nothing shared

    def test_zoom_window_tells_the_earlier_processing(self):
        self.window.apply_step("derivative")
        zoomed = ImageWindow(self.window.zoom_dataset([0, 20, 0, 20]))
        self.assertIn("Processed before:", zoomed.processing_label.text())
        self.assertIn("derivative along x", zoomed.processing_label.text())
        self.assertFalse(zoomed.relative_z())                           # a derivative stays as it is
        zoomed.deleteLater()

    def test_images_with_their_own_axes(self):
        z = np.arange(20, dtype=float).reshape(4, 5)
        ds = ImageData(name="curves", source_path=Path("c"), source_format="test", x_size=0, y_size=0,
                       channels=[Channel(name="dI/dV", unit="S", data=z)],
                       axes=[Axis(name="Bias", unit="V", values=np.linspace(-1, 1, 5)),
                             Axis(name="Line", unit="", values=np.arange(4.0))])
        window = ImageWindow(ds)
        zoom = window.zoom_dataset([1, 3, 2, 5])                         # rows 1-2 from the top, columns 2-4
        np.testing.assert_allclose(zoom.axes[0].values, [0.0, 0.5, 1.0])
        np.testing.assert_allclose(zoom.axes[1].values, [1.0, 2.0])     # (rows of the axis go upwards)
        np.testing.assert_allclose(zoom.channels[0].data, z[1:3, 2:5])
        window.deleteLater()


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.windows = []
        for size in (COLS * 1e-10, COLS * 1e-10):
            window = ImageWindow(image(surface(), size=size))
            window.resize(640, 520)
            window.show()
            self.windows.append(window)
        for _ in range(3):  # (the layout settled: the axes and the image where they will stay)
            APP.processEvents()
        self.plot = self.windows[0].plot

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()

    def test_drawing_the_area(self):
        selection = ZoomSelection(self.plot)
        finished, hints = [], []
        selection.finished.connect(finished.append)
        selection.hint.connect(hints.append)
        before = self.plot.plot.vb.viewRange()
        send(self.plot, QtCore.QEvent.Type.MouseMove, *at(20, 10))
        vertical, horizontal = selection._items[self.plot][:2]
        self.assertTrue(vertical.isVisible())                            # the blue cross follows the mouse
        self.assertAlmostEqual(vertical.value(), at(20, 10)[0])
        drag(self.plot, at(10.2, 10.2), at(10.8, 10.8))                  # too small: try again
        self.assertEqual(finished, [])
        self.assertIn("at least 2 × 2 pixels", hints[-1])
        drag(self.plot, at(5.2, 10.2), at(44.8, 29.8))
        self.assertEqual(self.plot.plot.vb.viewRange(), before)          # the image did not move
        self.assertEqual(finished, [[(self.plot, [10, 30, 5, 45])]])
        self.assertFalse(selection._active)                              # one zoom, then the mouse is free

    def test_shift_draws_a_square_and_escape_cancels(self):
        selection = ZoomSelection(self.plot)
        finished = []
        selection.finished.connect(finished.append)
        # (inside the pixels, not on their edges: a mouse is at whole screen pixels, a little to either side of an
        # edge — the pixels touched would then depend on the screen's layout)
        drag(self.plot, at(5.2, 5.2), at(24.8, 12), modifiers=QtCore.Qt.KeyboardModifier.ShiftModifier)
        row0, row1, col0, col1 = finished[0][0][1]
        self.assertEqual((row1 - row0, col1 - col0), (20, 20))            # a square of 20 × 20 pixels
        again = ZoomSelection(self.plot)
        cancelled = []
        again.cancelled.connect(lambda: cancelled.append(True))
        send(self.plot, QtCore.QEvent.Type.MouseButtonPress, *at(5, 5), button=QtCore.Qt.MouseButton.RightButton)
        self.assertEqual(cancelled, [True])

    def test_size_of_the_area_while_dragging(self):
        """The size of the area (lengths, pixels: as the zoomed image will be) beside the corner under the
        mouse — outside the area, inside it at the edge of the image — and in the status bar."""
        selection = ZoomSelection(self.plot)
        hints = []
        selection.hint.connect(hints.append)
        label = selection._size_label
        send(self.plot, QtCore.QEvent.Type.MouseMove, *at(20, 10))
        self.assertFalse(label.isVisible())                              # not before dragging
        send(self.plot, QtCore.QEvent.Type.MouseButtonPress, *at(5.2, 5.2))
        send(self.plot, QtCore.QEvent.Type.MouseMove, *at(30.8, 20.8))
        self.assertTrue(label.isVisible())
        self.assertEqual(label.textItem.toPlainText(), "2.6 nm × 1.6 nm\n26 × 16 px")  # columns 5…30, rows 5…20
        self.assertIn("2.6 nm × 1.6 nm — 26 × 16 px", hints[-1])
        corner = at(30.8, 20.8)
        self.assertGreater(label.pos().x(), corner[0])                    # right of the corner and below it
        self.assertLess(label.pos().y(), corner[1])
        send(self.plot, QtCore.QEvent.Type.MouseMove, *at(59.9, 39.9))    # at the image's corner: inside the area
        self.assertLess(label.pos().x(), at(59.9, 39.9)[0])
        self.assertGreater(label.pos().y(), at(59.9, 39.9)[1])
        send(self.plot, QtCore.QEvent.Type.MouseButtonRelease, *at(59.9, 39.9))
        self.assertIsNone(label.scene())                                  # zoomed: gone with the tool

    def test_shift_holds_the_mouse_on_the_corner_of_the_square(self):
        selection = ZoomSelection(self.plot)
        finished = []
        selection.finished.connect(finished.append)
        vertical, horizontal = selection._items[self.plot][:2]
        shift = QtCore.Qt.KeyboardModifier.ShiftModifier
        send(self.plot, QtCore.QEvent.Type.MouseButtonPress, *at(5.2, 5.2))  # (inside the pixels: see above)
        send(self.plot, QtCore.QEvent.Type.MouseMove, *at(24.8, 12), modifiers=shift)  # 19.6 right, 6.8 down
        pixel = 1e-10
        self.assertAlmostEqual(vertical.value() / pixel, at(24.8, 24.8)[0] / pixel, delta=0.25)  # the blue cross:
        self.assertAlmostEqual(horizontal.value() / pixel, at(24.8, 24.8)[1] / pixel, delta=0.25)  # the corner
        viewport = self.plot.viewport()
        self.assertEqual(viewport.cursor().shape(), QtCore.Qt.CursorShape.BlankCursor)  # (the cross is the mouse)
        self.assertEqual(selection._size_label.textItem.toPlainText(), "2 nm × 2 nm\n20 × 20 px")
        send(self.plot, QtCore.QEvent.Type.MouseMove, *at(24.8, 12))      # Shift let go: the rectangle again
        self.assertAlmostEqual(horizontal.value() / pixel, at(24.8, 12)[1] / pixel, delta=0.25)
        self.assertEqual(viewport.cursor().shape(), QtCore.Qt.CursorShape.CrossCursor)
        send(self.plot, QtCore.QEvent.Type.MouseButtonRelease, *at(24.8, 12))
        # Near the image's edge the square stays inside it: 17.8 right, 1.8 down, but only 9.8 rows left below
        again = ZoomSelection(self.plot)
        again.finished.connect(finished.append)
        send(self.plot, QtCore.QEvent.Type.MouseButtonPress, *at(40.2, 30.2))
        send(self.plot, QtCore.QEvent.Type.MouseMove, *at(58, 32), modifiers=shift)
        rect = again._rect
        self.assertAlmostEqual(rect.width(), rect.height(), delta=1e-13)   # a square...
        self.assertAlmostEqual(rect.top(), 0.0, delta=0.05e-10)            # ...down to the image's bottom edge
        # (the room left below the press: within a screen pixel — the press is at whole screen pixels, up to half of
        # one beside the place aimed at, which in pixels of the image depends on the screen's layout)
        _screen_x, screen_y = self.plot.plot.vb.viewPixelSize()
        self.assertAlmostEqual(rect.width(), 9.8e-10, delta=screen_y)
        send(self.plot, QtCore.QEvent.Type.MouseButtonRelease, *at(58, 32))
        self.assertEqual(finished[-1][0][1][:2], [30, 40])                 # rows 30…39
        self.assertNotEqual(viewport.cursor().shape(), QtCore.Qt.CursorShape.BlankCursor)

    def test_followers_show_and_get_the_same_area(self):
        other = self.windows[1]
        mapping = zoom_mapping(*self.windows[0].frame(), *other.frame())
        selection = ZoomSelection(self.plot, [(other.plot, mapping)])
        finished = []
        selection.finished.connect(finished.append)
        send(self.plot, QtCore.QEvent.Type.MouseButtonPress, *at(5.2, 10.2))
        send(self.plot, QtCore.QEvent.Type.MouseMove, *at(29.8, 24.8))
        vertical, horizontal, dark, light = selection._items[other.plot]
        self.assertTrue(light.isVisible() and vertical.isVisible())       # replicated on the other image
        self.assertAlmostEqual(vertical.value(), at(29.8, 24.8)[0])
        send(self.plot, QtCore.QEvent.Type.MouseButtonRelease, *at(29.8, 24.8))
        self.assertEqual([region for _, region in finished[0]], [[10, 25, 5, 30], [10, 25, 5, 30]])

    def test_mapping_between_images(self):
        source = QtCore.QRectF(0, 0, 6e-9, 4e-9)
        same = zoom_mapping(source, "m", QtCore.QRectF(0, 0, 3e-9, 2e-9), "m")    # the same nanometres
        self.assertEqual(same(QtCore.QRectF(1e-9, 1e-9, 1e-9, 1e-9)), QtCore.QRectF(1e-9, 1e-9, 1e-9, 1e-9))
        pixels = zoom_mapping(source, "m", QtCore.QRectF(0, 0, 60, 40), "px")      # else: the same place
        mapped = pixels(QtCore.QRectF(3e-9, 2e-9, 1.5e-9, 1e-9))
        for value, expected in zip((mapped.x(), mapped.y(), mapped.width(), mapped.height()), (30, 20, 15, 10)):
            self.assertAlmostEqual(value, expected)


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1300, 900)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()

    def test_zoom_button(self):
        main = self.main
        source = main.add_data_window(image(surface()))
        widget = source.widget()
        widget.apply_step("plane")
        widget.set_colormap("Gray")
        APP.processEvents()
        action = main.process_actions["zoom"]
        self.assertIs(main.zoom_button.defaultAction(), action)            # the drop-down button: Zoom first
        self.assertFalse(action.icon().isNull())
        main.zoom_button.click()
        self.assertTrue(action.isChecked())
        self.assertIsNotNone(main._image_zoom)
        before = len(main.data_windows())
        drag(widget.plot, at(5.2, 10.2), at(44.8, 29.8))
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 1)
        zoom = main.data_windows()[-1].widget()
        self.assertEqual(zoom.dataset.name, "lattice (zoom)")
        np.testing.assert_allclose(zoom.processed_data(), widget.processed_data()[10:30, 5:45])
        self.assertEqual(zoom.colormap_name, "Gray")
        self.assertEqual(zoom.history, [])                                 # (applied before the zoom)
        lo, hi = zoom.plot.colorbar.levels()
        self.assertAlmostEqual(lo, 0.0)                                    # its own colours: rescaled
        self.assertAlmostEqual(hi, float(np.ptp(widget.processed_data()[10:30, 5:45])), delta=1e-15)
        self.assertIsNone(main._image_zoom)
        self.assertFalse(action.isChecked())
        self.assertEqual(widget.history, ["plane"])                        # the image is not changed
        action.trigger()                                                   # twice: cancelled
        action.trigger()
        self.assertIsNone(main._image_zoom)

    def test_tools_bring_the_mouse_onto_the_image(self):
        """Zoom, Multiple zoom, Profile, Multiple profile, Find Maximum and Minimum, Data readout, and (user's wish)
        Local plane, Fit 2nd (local), Polynomial fit (local): the image's window active, the mouse pointer on the
        image."""
        main = self.main
        source = main.add_data_window(image(surface()))
        other = main.add_data_window(image(surface(1), "other"))
        widget = source.widget()
        main.mdi.setActiveSubWindow(source)
        APP.processEvents()
        moved = []
        original = QtGui.QCursor.setPos
        QtGui.QCursor.setPos = staticmethod(lambda *args: moved.append(args[0]))
        try:
            for name in ("zoom", "profile", "extremes", "data_readout", "local_plane", "local_fit2", LOCAL_POLY_FIT):
                with self.subTest(tool=name):
                    moved.clear()
                    main.process_actions[name].trigger()
                    self.assertIs(main.mdi.activeSubWindow(), source)
                    plot = widget.plot
                    shown = plot.mapFromScene(plot.image.sceneBoundingRect()).boundingRect()
                    image_on_screen = QtCore.QRect(plot.viewport().mapToGlobal(shown.topLeft()), shown.size())
                    self.assertEqual(len(moved), 1)
                    self.assertTrue(image_on_screen.contains(moved[0]))       # the middle of the image
                    self.assertTrue(abs(moved[0].x() - image_on_screen.center().x()) <= 2)
                    main.process_actions[name].trigger()                     # (ended)
        finally:
            QtGui.QCursor.setPos = original
        self.assertIsNotNone(other)

    def test_multiple_zoom(self):
        main = self.main
        windows = [main.add_data_window(image(surface(k), f"image {k}")) for k in range(3)]
        main.mdi.setActiveSubWindow(windows[1])
        APP.processEvents()
        active = windows[1].widget()
        offered = []

        def choose(dialog):
            offered.append([w.dataset.name for w in dialog.windows])
            self.assertEqual(dialog.selected_windows(), [active])          # the active image, at first
            dialog.tile(0).setSelected(True)                               # and image 0 (not image 2)

        original = main_module.CurveSelectionDialog.exec
        main_module.CurveSelectionDialog.exec = lambda d: (choose(d), QtWidgets.QDialog.DialogCode.Accepted)[-1]
        try:
            main.zoom_button.menu().actions()[1].trigger()                 # Multiple zoom, from the list
        finally:
            main_module.CurveSelectionDialog.exec = original
        self.assertIs(main.zoom_button.defaultAction(), main.process_actions["zoom"])  # Zoom always first
        self.assertEqual(offered, [["image 0", "image 1", "image 2"]])
        widget, selection, kind = main._image_zoom
        self.assertIs(widget, active)
        self.assertEqual(kind, "multiple_zoom")
        self.assertEqual([plot for plot, _ in selection.followers], [windows[0].widget().plot])
        before = len(main.data_windows())
        drag(active.plot, at(5.2, 10.2), at(44.8, 29.8))
        APP.processEvents()
        new = main.data_windows()[before:]
        self.assertEqual([w.widget().dataset.name for w in new], ["image 1 (zoom)", "image 0 (zoom)"])
        for window, source in zip(new, (windows[1], windows[0])):
            np.testing.assert_allclose(window.widget().processed_data(), source.widget().processed_data()[10:30, 5:45])


if __name__ == "__main__":
    unittest.main()
