# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Centred zoom (Process ▸ Centred Zoom, in the Zoom button's list): an area of the size typed about a centre
— the image's, typed or clicked on the image —, symmetric or each side its own, opened in a new window as Zoom does,
on images and on the maps of grids and lines."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, GridData, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.centred_zoom import CentredZoomDialog, area_rect, fit_sides, snapped_region  # noqa: E402
from yispm.gui.data_windows import GridWindow, ImageWindow  # noqa: E402
from yispm.gui.line_window import LineWindow  # noqa: E402

from .test_zoom import at, image, send, surface  # noqa: E402  (a 60 × 40 px image of 0.1 nm pixels)

PX = 1e-10  # a pixel of the image
PRESS, MOVE, RELEASE = (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseMove,
                        QtCore.QEvent.Type.MouseButtonRelease)


def flush_deletes() -> None:
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


class RegionTests(unittest.TestCase):
    """The pixels an area takes: its edges on the nearest pixel edges, cut at the image's."""

    def setUp(self):
        self.window = ImageWindow(image(surface()))
        self.window.resize(640, 520)
        self.window.show()
        APP.processEvents()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()

    def test_a_size_of_n_pixels_takes_n_pixels(self):
        plot = self.window.plot
        for n in (2, 3, 7, 10):                                            # (odd too: not n + 1 for a rounding)
            with self.subTest(pixels=n):
                half = n * PX / 2
                region, cut = snapped_region(plot, area_rect(3e-9, 2e-9, half, half, half, half))
                self.assertEqual((region[1] - region[0], region[3] - region[2]), (n, n))
                self.assertFalse(cut)
        self.assertEqual(snapped_region(plot, area_rect(3e-9, 2e-9, 1e-9, 1e-9, 0.5e-9, 0.5e-9)),
                         ([15, 25, 20, 40], False))                         # about the image's centre

    def test_each_side_its_own(self):
        """−X 0, +X 1 nm; −Y 0.2 nm, +Y 0.8 nm (upwards: the rows nearer the top)."""
        region, cut = snapped_region(self.window.plot, area_rect(*at(30, 20), 0.0, 1e-9, 0.2e-9, 0.8e-9))
        self.assertEqual(region, [12, 22, 30, 40])
        self.assertFalse(cut)

    def test_cut_at_the_edges_of_the_image(self):
        plot = self.window.plot
        self.assertEqual(snapped_region(plot, area_rect(0.5e-9, 2e-9, 1e-9, 1e-9, 1e-9, 1e-9)), ([10, 30, 0, 15], True))
        region, cut = snapped_region(plot, area_rect(-5e-9, 2e-9, 1e-9, 1e-9, 1e-9, 1e-9))  # elsewhere: no pixel
        self.assertIsNone(region)
        self.assertTrue(cut)

    def test_whole_pixels_for_a_square(self):
        """Keep square: along each axis the whole number of pixels nearest to the size, about the area's middle — as
        many along X and Y wherever the square is (each edge to its nearest pixel edge could take one more along
        one axis)."""
        plot = self.window.plot
        half = 10.4 * PX / 2                                               # 10.4 pixels: 10
        region, _cut = snapped_region(plot, area_rect(30 * PX, 20.3 * PX, half, half, half, half))
        self.assertEqual((region[1] - region[0], region[3] - region[2]), (11, 10))
        for cx, cy in ((30, 20.3), (30.3, 20.5), (29.5, 19.75), (12.25, 30.6)):
            with self.subTest(centre=(cx, cy)):
                region, cut = snapped_region(plot, area_rect(cx * PX, cy * PX, half, half, half, half), whole=True)
                self.assertEqual((region[1] - region[0], region[3] - region[2]), (10, 10))
                self.assertFalse(cut)
        self.assertEqual(snapped_region(plot, area_rect(3e-9, 2e-9, 1e-9, 1e-9, 0.5e-9, 0.5e-9), whole=True),
                         ([15, 25, 20, 40], False))                         # (a whole number of pixels: the same)

    def test_fit_sides(self):
        """Keep square, Set each side: an axis' sides made to reach a size."""
        self.assertEqual(fit_sides(1.0, 3.0, 8.0, 10.0), (2.0, 6.0))            # in proportion
        self.assertEqual(fit_sides(0.0, 0.0, 4.0, 10.0), (2.0, 2.0))            # (none yet: halves)
        self.assertEqual(fit_sides(1.0, 3.0, 8.0, 10.0, keep="plus"), (5.0, 3.0))  # a corner: the side kept
        self.assertEqual(fit_sides(1.0, 3.0, 8.0, 5.0), (3.0, 5.0))             # each at most the image's length
        self.assertEqual(fit_sides(1.0, 3.0, 30.0, 5.0), (5.0, 5.0))            # (so twice that in all)


def line_data() -> GridData:
    """30 spectra along 5 nm, 50 bias points from −50 to 50 mV."""
    cube = np.random.default_rng(0).normal(size=(1, 30, 50))
    return GridData(name="line.3ds", source_path=Path("line.3ds"), source_format="test",
                    channels=[Channel(name="Current", unit="A", data=cube)],
                    sweep=Axis(name="Bias", unit="V", values=np.linspace(-0.05, 0.05, 50)), x_size=5e-9,
                    positions=np.linspace((0.0, 0.0), (5e-9, 0.0), 30)[None])


def grid_data() -> GridData:
    cube = np.random.default_rng(1).normal(size=(8, 10, 6))
    return GridData(name="grid.3ds", source_path=Path("grid.3ds"), source_format="test",
                    channels=[Channel(name="Current", unit="A", data=cube)],
                    sweep=Axis(name="Bias", unit="V", values=np.linspace(-1, 1, 6)), x_size=4e-9, y_size=3.2e-9)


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
        flush_deletes()

    def open(self, dataset):
        window = self.main.add_data_window(dataset)
        self.main.mdi.setActiveSubWindow(window)
        APP.processEvents()
        return window.widget()

    def test_centred_zoom_of_an_image(self):
        main = self.main
        widget = self.open(image(surface()))
        widget.apply_step("plane")
        action = main.process_actions["centred_zoom"]
        self.assertIs(main.centred_zoom_button.defaultAction(), action)   # its own button, right of Zoom (user's
        self.assertNotIn(action, main.zoom_button.menu().actions())       # wish), on it
        self.assertIs(main.zoom_button.defaultAction(), main.process_actions["zoom"])  # (Zoom still first)
        self.assertFalse(action.icon().isNull())
        action.trigger()
        dialog = main._centred_zoom
        self.assertIsInstance(dialog, CentredZoomDialog)
        self.assertTrue(dialog.isVisible())
        self.assertIs(dialog.window, widget)
        # at first: half the image about its centre, symmetric, in nm
        self.assertTrue(dialog.symmetric())
        self.assertEqual(dialog.size[0].suffix(), " nm")
        self.assertAlmostEqual(dialog.size[0].value(), 3.0)
        self.assertAlmostEqual(dialog.centre[1].value(), 2.0)
        self.assertEqual(dialog.region(), ([10, 30, 15, 45], False))
        vertical, horizontal, dark, light = items = dialog._items          # the area shown on the image
        self.assertTrue(light.isVisible() and vertical.isVisible())
        rect = light.rect()
        np.testing.assert_allclose([rect.x(), rect.y(), rect.width(), rect.height()], [1.5e-9, 1e-9, 3e-9, 2e-9])
        self.assertAlmostEqual(vertical.value(), 3e-9)
        self.assertAlmostEqual(horizontal.value(), 2e-9)
        # a rectangle about another centre: Apply opens it and keeps the window
        dialog.set_size(2e-9, 1e-9)
        dialog.set_centre(QtCore.QPointF(*at(20, 10)))
        before = len(main.data_windows())
        self.assertEqual(dialog.apply(), [5, 15, 10, 30])
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 1)
        new = main.data_windows()[-1].widget()
        self.assertEqual(new.dataset.name, "lattice (zoom)")
        np.testing.assert_allclose(new.processed_data(), widget.processed_data()[5:15, 10:30])
        self.assertIs(main._centred_zoom, dialog)
        self.assertTrue(dialog.isVisible())
        # Set each side: from the halves at first, the size their sum
        dialog.set_symmetric(False)
        np.testing.assert_allclose([s.value() for s in (*dialog.minus, *dialog.plus)], [1.0, 0.5, 1.0, 0.5])
        dialog.set_sides(0.0, 1e-9, 0.5e-9, 0.0)                           # +X 1 nm, −Y 0.5 nm
        self.assertEqual(dialog.region(), ([10, 15, 20, 30], False))
        self.assertAlmostEqual(dialog.size[0].value(), 1.0)
        dialog.set_symmetric(True)                                 # back: the same size (1 × 0.5 nm), centred
        self.assertEqual(dialog.region()[0], [7, 12, 15, 25])
        dialog.set_symmetric(False)
        dialog.set_sides(0.0, 1e-9, 0.5e-9, 0.0)
        # OK: opens it, the window closes, its marks leave the image
        dialog.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).click()
        APP.processEvents()
        np.testing.assert_allclose(main.data_windows()[-1].widget().processed_data(),
                                   widget.processed_data()[10:15, 20:30])
        self.assertIsNone(main._centred_zoom)
        self.assertFalse(any(item in widget.plot.plot.vb.addedItems for item in items))
        self.assertEqual(widget.history, ["plane"])                         # the image is not changed

    def test_too_small_or_beyond_the_image(self):
        main = self.main
        self.open(image(surface()))
        main.process_actions["centred_zoom"].trigger()
        dialog = main._centred_zoom
        ok = dialog.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        self.assertTrue(dialog.warning.isHidden())
        dialog.set_centre(QtCore.QPointF(0.0, 0.0))                         # a corner: a quarter of the area left
        self.assertEqual(dialog.region(), ([30, 40, 0, 15], True))
        self.assertFalse(dialog.warning.isHidden())                         # said in the window
        self.assertTrue(ok.isEnabled())
        dialog.set_size(PX, PX)                                             # a pixel: too small to zoom
        self.assertFalse(ok.isEnabled())
        self.assertIsNone(dialog.apply())

    def test_centre_clicked_on_the_image(self):
        main = self.main
        widget = self.open(image(surface()))
        main.process_actions["centred_zoom"].trigger()
        dialog = main._centred_zoom
        plot = widget.plot
        self.assertFalse(dialog.picking())                                  # (the image's centre at first)
        dialog.btn_pick.click()
        self.assertTrue(dialog.picking(plot))
        self.assertTrue(main._mouse_tool_on(plot))                          # (profile lines, marks: leave it the clicks)
        self.assertEqual(plot.viewport().cursor().shape(), QtCore.Qt.CursorShape.CrossCursor)
        send(plot, PRESS, *at(10, 30))
        send(plot, RELEASE, *at(10, 30))
        self.assertAlmostEqual(dialog.centre[0].value(), 1.0, places=1)    # (nm: where clicked)
        self.assertAlmostEqual(dialog.centre[1].value(), 1.0, places=1)
        send(plot, PRESS, *at(30, 20))                                      # dragged: it follows
        send(plot, MOVE, *at(32, 20))
        send(plot, RELEASE, *at(32, 20))
        self.assertAlmostEqual(dialog.centre[0].value(), 3.2, places=1)
        send(plot, PRESS, *at(30, 20), button=QtCore.Qt.MouseButton.RightButton)  # a right click ends
        self.assertFalse(dialog.picking())
        self.assertNotEqual(plot.viewport().cursor().shape(), QtCore.Qt.CursorShape.CrossCursor)
        send(plot, PRESS, *at(5, 5))                                        # then the clicks are the image's
        send(plot, RELEASE, *at(5, 5))
        self.assertAlmostEqual(dialog.centre[0].value(), 3.2, places=1)

    def test_area_dragged_on_the_image(self):
        """While the window is open, the dashed area is dragged on the image (user's wish): its centre and the window's
        numbers follow; elsewhere the mouse is the image's; dragged beyond the image, the centre stays on it."""
        main = self.main
        widget = self.open(image(surface()))
        main.process_actions["centred_zoom"].trigger()
        dialog = main._centred_zoom
        plot = widget.plot
        dialog.set_size(2e-9, 1e-9)                                         # 20 × 10 px about (3, 2) nm
        area = dialog.area_on_image()
        np.testing.assert_allclose([area.center().x(), area.center().y()], [3e-9, 2e-9], atol=1e-15)
        send(plot, MOVE, *at(30, 20), button=QtCore.Qt.MouseButton.NoButton)  # over it: the four arrows
        self.assertEqual(plot.viewport().cursor().shape(), QtCore.Qt.CursorShape.SizeAllCursor)
        view = plot.plot.vb.viewRange()
        send(plot, PRESS, *at(30, 20))
        send(plot, MOVE, *at(40, 25))                                       # 1 nm right, 0.5 nm down
        send(plot, RELEASE, *at(40, 25))
        self.assertAlmostEqual(dialog.centre[0].value(), 4.0, places=1)    # (nm) the numbers follow
        self.assertAlmostEqual(dialog.centre[1].value(), 1.5, places=1)
        self.assertEqual(dialog.region(), ([20, 30, 30, 50], False))       # the pixels it takes now
        self.assertEqual(plot.plot.vb.viewRange(), view)                    # the image did not move
        send(plot, PRESS, *at(5, 5))                                        # elsewhere: the image's own
        send(plot, RELEASE, *at(5, 5))
        self.assertAlmostEqual(dialog.centre[0].value(), 4.0, places=1)
        send(plot, PRESS, *at(40, 25))                                      # beyond the image: kept on it
        send(plot, MOVE, *at(90, 25))
        send(plot, RELEASE, *at(90, 25))
        self.assertAlmostEqual(dialog.centre[0].value(), 6.0, places=1)    # (its right edge)
        self.assertTrue(dialog.region()[1])                                 # cut there, and said
        dialog.close()
        APP.processEvents()
        self.assertNotEqual(plot.viewport().cursor().shape(), QtCore.Qt.CursorShape.SizeAllCursor)

    def test_sides_dragged_on_the_image(self):
        """A side of the area dragged (user's wish): that side alone reaches as far from the centre as the mouse — Set
        each side chosen —, Shift both sides of its axis together; a corner both its sides; never across the centre."""
        main = self.main
        widget = self.open(image(surface()))
        main.process_actions["centred_zoom"].trigger()
        dialog = main._centred_zoom
        plot = widget.plot
        shapes = QtCore.Qt.CursorShape
        dialog.set_size(2e-9, 1e-9)                                         # x 2 … 4 nm, y 1.5 … 2.5 nm

        def hover(col, row):
            send(plot, MOVE, *at(col, row), button=QtCore.Qt.MouseButton.NoButton)
            return plot.viewport().cursor().shape()

        def drag(start, end, shift=False):
            modifiers = QtCore.Qt.KeyboardModifier.ShiftModifier if shift else QtCore.Qt.KeyboardModifier.NoModifier
            send(plot, PRESS, *at(*start), modifiers=modifiers)
            send(plot, MOVE, *at(*end), modifiers=modifiers)
            send(plot, RELEASE, *at(*end), modifiers=modifiers)

        def sides():
            return [round(spin.value(), 3) for spin in (dialog.minus[0], dialog.plus[0], dialog.minus[1], dialog.plus[1])]

        self.assertEqual(hover(40, 20), shapes.SizeHorCursor)               # the right side (+X)
        self.assertEqual(hover(30, 15), shapes.SizeVerCursor)               # the top one (+Y)
        self.assertIn(hover(20, 25), (shapes.SizeFDiagCursor, shapes.SizeBDiagCursor))  # a corner
        self.assertEqual(hover(30, 20), shapes.SizeAllCursor)               # inside: the whole area
        self.assertTrue(dialog.symmetric())
        drag((40, 20), (45, 20))                                            # +X alone, to 1.5 nm
        self.assertFalse(dialog.symmetric())                                # (each side its own now)
        self.assertEqual(sides(), [1.0, 1.5, 0.5, 0.5])
        self.assertAlmostEqual(dialog.centre[0].value(), 3.0)               # the centre stays
        drag((30, 15), (30, 12))                                            # +Y to 0.8 nm
        self.assertEqual(sides(), [1.0, 1.5, 0.5, 0.8])
        drag((20, 20), (22, 20), shift=True)                                # Shift: −X and +X together, 0.8 nm
        self.assertEqual(sides(), [0.8, 0.8, 0.5, 0.8])
        drag((22, 25), (15, 30))                                            # the corner −X −Y: both sides
        self.assertEqual(sides(), [1.5, 0.8, 1.0, 0.8])
        self.assertEqual(dialog.region(), ([12, 30, 15, 38], False))       # the pixels it takes
        drag((38, 20), (10, 20))                                            # +X dragged past the centre: stops there
        self.assertEqual(sides()[1], 0.0)
        dialog.set_symmetric(True)
        drag((30 + 7.5, 20), (36, 20), shift=True)                          # symmetric, Shift: the size follows
        self.assertTrue(dialog.symmetric())
        self.assertAlmostEqual(dialog.size[0].value(), 1.2, places=2)

    def test_keep_square(self):
        """Keep square (user's wish): off at first; on, the size along Y follows the size along X and back — typed, a
        side typed (Set each side: the other axis' sides in proportion), a side or a corner dragged on the image (the
        opposite corner stays) —, and the area takes as many pixels along each; off, each its own again."""
        main = self.main
        widget = self.open(image(surface()))                                 # 6 × 4 nm, 60 × 40 px of 0.1 nm
        main.process_actions["centred_zoom"].trigger()
        dialog = main._centred_zoom
        plot = widget.plot

        def drag(start, end, shift=False):
            modifiers = QtCore.Qt.KeyboardModifier.ShiftModifier if shift else QtCore.Qt.KeyboardModifier.NoModifier
            send(plot, PRESS, *at(*start), modifiers=modifiers)
            send(plot, MOVE, *at(*end), modifiers=modifiers)
            send(plot, RELEASE, *at(*end), modifiers=modifiers)

        def sides():
            return [round(spin.value(), 3) for spin in (dialog.minus[0], dialog.plus[0], dialog.minus[1], dialog.plus[1])]

        self.assertTrue(dialog.check_square.isEnabled())
        self.assertFalse(dialog.square())                                   # off at first: half the image, 3 × 2 nm
        dialog.set_square(True)                                             # on: the size along X for both
        self.assertAlmostEqual(dialog.size[1].value(), 3.0)
        self.assertEqual(dialog.region(), ([5, 35, 15, 45], False))
        self.assertAlmostEqual(dialog.size[0].maximum(), 8.0)              # (at most twice the image's height)
        dialog.size[1].setValue(1.5)                                        # Y typed: X follows
        self.assertAlmostEqual(dialog.size[0].value(), 1.5)
        dialog.size[0].setValue(1.04)                                       # 10.4 px about (3, 2.03) nm: 10 × 10 px
        dialog.set_centre(QtCore.QPointF(3e-9, 2.03e-9))                    # (each edge to its nearest: 11 rows)
        region, _cut = dialog.region()
        self.assertEqual((region[1] - region[0], region[3] - region[2]), (10, 10))
        self.assertIn("(10 × 10 px)", dialog.result.text())
        # Set each side
        dialog.set_centre(QtCore.QPointF(3e-9, 2e-9))
        dialog.set_symmetric(False)
        dialog.set_sides(1e-9, 1e-9, 1e-9, 1e-9)                            # x 2 … 4 nm, y 1 … 3 nm
        dialog.minus[0].setValue(1.5)                                       # −X typed: Y's sides in proportion
        self.assertEqual(sides(), [1.5, 1.0, 1.25, 1.25])
        dialog.set_sides(1e-9, 1e-9, 1e-9, 1e-9)
        drag((40, 20), (45, 20))                                            # +X dragged to 1.5 nm: Y's sides too
        self.assertEqual(sides(), [1.0, 1.5, 1.25, 1.25])
        drag((20, 32), (15, 35))                                            # the corner −X −Y to (1.5, 0.5) nm:
        self.assertEqual(sides(), [1.5, 1.5, 1.75, 1.25])                   # X the farther, +X and +Y stay
        self.assertEqual(dialog.region(), ([7, 37, 15, 45], False))         # 30 × 30 px
        dialog.set_symmetric(True)                                          # 3 × 3 nm about the centre
        drag((45, 20), (40, 20), shift=True)                                # symmetric, Shift: both follow
        self.assertAlmostEqual(dialog.size[0].value(), 2.0)
        self.assertAlmostEqual(dialog.size[1].value(), 2.0)
        # off: each its own again
        dialog.set_square(False)
        self.assertAlmostEqual(dialog.size[0].maximum(), 12.0)
        dialog.set_size(2e-9, 1e-9)
        self.assertEqual(dialog.region(), ([15, 25, 20, 40], False))

    def test_one_window_at_a_time(self):
        main = self.main
        self.open(image(surface(), "first"))
        main.process_actions["centred_zoom"].trigger()
        dialog = main._centred_zoom
        main.process_actions["centred_zoom"].trigger()                      # again on the same image: the same
        self.assertIs(main._centred_zoom, dialog)
        second = self.open(image(surface(1), "second"))
        main.process_actions["centred_zoom"].trigger()                      # another image: its own window
        self.assertIsNot(main._centred_zoom, dialog)
        self.assertIs(main._centred_zoom.window, second)
        second.parentWidget().close()                                       # its image closed: it closes
        flush_deletes()
        APP.processEvents()
        self.assertIsNone(main._centred_zoom)

    def test_grids_and_lines(self):
        """The maps of grids and lines (QPI and gate imaging maps are grids, gate STS and dispersion maps lines): the
        area's spectra as a new grid or line, in the units of the map's axes."""
        main = self.main
        action = main.process_actions["centred_zoom"]
        self.open(SpectrumData(name="curve", source_path=Path("curve"), source_format="test",
                                        x=Axis(name="Bias", unit="V", values=np.linspace(-1, 1, 5)),
                                        channels=[Channel(name="Current", unit="A", data=np.zeros(5))]))
        self.assertFalse(action.isEnabled())                                # (curves: no map)
        self.open(grid_data())
        self.assertTrue(action.isEnabled())
        action.trigger()
        dialog = main._centred_zoom
        self.assertEqual([axis[0] for axis in dialog.axes], ["X", "Y"])
        self.assertTrue(dialog.check_square.isEnabled())                    # (X and Y lengths: Keep square)
        dialog.set_size(2e-9, 1.2e-9)                                       # 5 × 3 of the 10 × 8 points
        dialog.apply(close=True)
        APP.processEvents()
        new = main.data_windows()[-1].widget()
        self.assertIsInstance(new, GridWindow)
        self.assertEqual(new.dataset.shape[:2], (3, 5))
        self.open(line_data())
        self.assertTrue(action.isEnabled())
        action.trigger()
        dialog = main._centred_zoom
        self.assertEqual([(name, unit) for name, _factor, unit in dialog.axes], [("Distance", "nm"), ("Bias", "mV")])
        self.assertEqual(dialog.size[1].suffix(), " mV")
        self.assertFalse(dialog.check_square.isEnabled())                   # (distance and bias: no square)
        dialog.set_square(True)
        self.assertFalse(dialog.square())
        dialog.set_symmetric(False)
        dialog.set_centre(QtCore.QPointF(2.5e-9, 0.0))
        dialog.set_sides(1e-9, 1e-9, 0.0, 0.02)                             # ±1 nm, from 0 to +20 mV
        region, cut = dialog.region()
        self.assertFalse(cut)
        dialog.apply(close=True)
        APP.processEvents()
        new = main.data_windows()[-1].widget()
        self.assertIsInstance(new, LineWindow)
        self.assertEqual(new.dataset.shape[1], region[3] - region[2])       # its spectra
        self.assertEqual(len(new.dataset.sweep.values), region[1] - region[0])  # its bias points
        self.assertTrue(np.all(new.dataset.sweep.values >= -0.002))         # (from about 0 up)


if __name__ == "__main__":
    unittest.main()
