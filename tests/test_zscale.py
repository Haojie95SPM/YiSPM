# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the Z scale control (a click on the colour bar of a map)."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
import pyqtgraph as pg  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Channel, ImageData  # noqa: E402
from yispm.gui import clipboard  # noqa: E402
from yispm.gui.colour_bar import COLOUR_BAR_AXIS_WIDTH, ColourBarStyle, number_text, tick_decimals  # noqa: E402
from yispm.gui.data_windows import ImagePlot, ImageWindow, create_data_window  # noqa: E402
from yispm.gui.image_tools import ZScaleDialog  # noqa: E402
from yispm.io import load_file  # noqa: E402

from . import synthetic_files as sf  # noqa: E402
from .capture import EMR_STRETCHDIBITS, captured_copy, emf_records  # noqa: E402


def tearDownModule():
    # Copy to Clipboard is tested here: no on-demand (Python) clipboard content may be left for Qt
    # while the interpreter shuts down (as the program does when it quits).
    clipboard.release_clipboard()


def ramp() -> np.ndarray:
    """Heights 0 … 110 pm (row 0 at the top)."""
    return np.tile(np.linspace(0.0, 110e-12, 50), (40, 1))


def image(z: np.ndarray) -> ImageData:
    return ImageData(name="ramp", source_path=Path("ramp"), source_format="test", x_size=5e-9, y_size=4e-9,
                     channels=[Channel(name="Z", unit="m", data=z)])


def drag(view: QtWidgets.QGraphicsView, line, dy: float) -> None:
    """Drag an arrow (``line`` of a colour bar shown in ``view``) by ``dy`` pixels with the mouse, and let go."""
    viewport = view.viewport()
    start = QtCore.QPointF(view.mapFromScene(line.mapToScene(line.boundingRect().center())))
    left, none = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.NoButton
    steps = [(QtCore.QEvent.Type.MouseButtonPress, 0, left, left)]
    steps += [(QtCore.QEvent.Type.MouseMove, dy * k / 5, none, left) for k in range(1, 6)]
    steps += [(QtCore.QEvent.Type.MouseButtonRelease, dy, left, none)]
    for kind, offset, button, buttons in steps:
        point = start + QtCore.QPointF(0, offset)
        QtWidgets.QApplication.sendEvent(viewport, QtGui.QMouseEvent(
            kind, point, viewport.mapToGlobal(point.toPoint()).toPointF(), button, buttons,
            QtCore.Qt.KeyboardModifier.NoModifier))
        APP.processEvents()


def numbered_axes(bar) -> list:
    """The axes of a colour bar that write numbers (only its own; an old one was once left over its top)."""
    return [item for item in bar.childItems()
            if isinstance(item, pg.AxisItem) and item.isVisible() and item.style["showValues"]]


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.applied = []
        self.dialog = ZScaleDialog(ramp(), (0.0, 110e-12), (0.0, 110e-12), "Default", quantity=("Z", "m"),
                                   apply=lambda lo, hi: self.applied.append((lo, hi)))
        self.dialog.show()
        APP.processEvents()

    def tearDown(self):
        self.dialog.close()
        self.dialog.deleteLater()

    def test_settings_follow_each_other(self):
        d = self.dialog
        self.assertEqual(d.edit_image_scale.text(), "110")                    # in pm, read only
        self.assertFalse(d.edit_image_scale.isEnabled())
        self.assertEqual((d.spin_scale.value(), d.spin_offset.value()), (110.0, 0.0))
        self.assertEqual((d.spin_top.value(), d.spin_bottom.value()), (110.0, 0.0))
        d.spin_scale.setValue(50)                                             # User Z Scale
        self.assertEqual((d.spin_top.value(), d.spin_bottom.value()), (50.0, 0.0))
        d.spin_offset.setValue(20)                                            # User Z Offset: the range moves up
        self.assertEqual((d.spin_top.value(), d.spin_bottom.value()), (70.0, 20.0))
        np.testing.assert_allclose(d.levels(), (20e-12, 70e-12))
        np.testing.assert_allclose(self.applied[-1], (20e-12, 70e-12))        # the map follows each change
        d.spin_top.setValue(100)                                              # Final Z Scale ends
        self.assertEqual((d.spin_scale.value(), d.spin_offset.value()), (80.0, 20.0))
        d.btn_restore.click()                                                 # Restore Image Z scale
        np.testing.assert_allclose(d.levels(), (0.0, 110e-12))

    def test_arrows_of_the_colour_bar(self):
        """The Final Z Scale is the map's colour bar: its arrows rest at its ends; drag one inwards and
        the colours spread over part of the range; let go and the bar shows the new range end to end."""
        d = self.dialog
        view, bar = d.bar, d.bar.bar
        np.testing.assert_allclose(view.levels(), (0.0, 110e-12))            # the whole colour range on the bar
        self.assertEqual(numbered_axes(bar), [bar.axis])                      # its numbers only, on its right
        self.assertEqual(bar.region.hoverBrush.color().alpha(), 0)            # no red veil over the colours
        drag(view, bar.region.lines[1], 60)                                   # the top arrow down
        self.assertLess(d.spin_top.value(), 100.0)
        self.assertGreater(d.spin_top.value(), 40.0)
        self.assertEqual(d.spin_bottom.value(), 0.0)
        np.testing.assert_allclose(self.applied[-1], d.levels())              # the map follows
        np.testing.assert_allclose(view.levels(), d.levels())                 # let go: the bar shows the new range
        top = d.levels()[1]
        drag(view, bar.region.lines[0], -60)                                  # the bottom arrow up
        self.assertGreater(d.spin_bottom.value(), 5.0)
        self.assertEqual(d.levels()[1], top)                                  # the other end: exactly as it was
        drag(view, bar.region.lines[0], -1000)                                # never above the top one
        self.assertLess(d.spin_bottom.value(), d.spin_top.value())
        self.assertGreater(d.spin_scale.value(), 0.0)
        d.spin_top.setValue(110)                                              # typed: the bar follows
        np.testing.assert_allclose(view.levels(), d.levels())

    def test_units_follow_the_colour_bar_of_the_map(self):
        """A lock-in map of -10 … 380 fA with a spike of 38 pA (as a real grid): the dialog speaks fA as the
        map's colour bar does, starts with the map's own colour range (offset 0) and its colour bar
        shows the same colours as the map's (not squeezed under the spike)."""
        rng = np.random.default_rng(1)
        z = rng.uniform(-10e-15, 380e-15, (40, 40))
        z[5, 7] = 38e-12
        plot = ImagePlot()
        plot.robust = True                                                    # as grid and line maps
        plot.set_labels(("X", "m"), ("Y", "m"), ("LI Demod 1 X", "A"))
        plot.set_image(z, (0.0, 0.0, 1e-8, 1e-8))
        plot.resize(500, 400)
        plot.show()
        APP.processEvents()
        levels = plot.colorbar.levels()
        dialog = ZScaleDialog(plot.data, levels, plot._auto_levels, "Default", quantity=plot.labels["z"],
                              apply=plot.set_levels)
        dialog.show()
        APP.processEvents()
        try:
            unit = plot.colorbar.axis.labelUnitPrefix + "A"
            self.assertEqual(unit, "fA")
            self.assertEqual(dialog.shown, unit)                              # the map's unit, not pA from the spike
            self.assertEqual(dialog.label_scale.text(), "User Z Scale [fA]:")
            self.assertEqual(dialog.label_top_unit.text(), "fA")
            self.assertAlmostEqual(float(dialog.edit_image_scale.text()), (levels[1] - levels[0]) / 1e-15, places=1)
            self.assertAlmostEqual(dialog.spin_scale.value(), float(dialog.edit_image_scale.text()), places=3)
            self.assertEqual(dialog.spin_offset.value(), 0.0)                 # the map's own range: no offset
            self.assertAlmostEqual(dialog.spin_top.value(), levels[1] / 1e-15, places=3)
            self.assertIn("38 pA", dialog.label_values.text())                # the spike is told, not hidden
            np.testing.assert_allclose(dialog.bar.levels(), levels)           # the bar: the same colours as the map's
            self.assertEqual(dialog.bar.bar.axis.labelUnitPrefix + "A", unit)
            self.assertEqual(dialog.bar.bar.axis.labelText, plot.colorbar.axis.labelText)
            for bar in (plot.colorbar, dialog.bar.bar):                       # no left-over "0 … 1" axis on either
                self.assertEqual(numbered_axes(bar), [bar.axis])
            drag(dialog.bar, dialog.bar.bar.region.lines[1], 40)              # the top arrow down: the bottom
            self.assertEqual(dialog.levels()[0], levels[0])                   # end keeps -9.6483 fA (not -9.6)
            self.assertEqual(plot.colorbar.levels()[0], levels[0])
            self.assertLess(dialog.levels()[1], levels[1])
            self.assertEqual(dialog.spin_offset.value(), 0.0)
            dialog.spin_top.setValue(5000)                                    # 5000 fA = 5 pA: both switch to pA
            self.assertEqual(dialog.shown, "pA")
            self.assertAlmostEqual(dialog.spin_top.value(), 5.0)
            self.assertEqual(plot.colorbar.axis.labelUnitPrefix + "A", "pA")
            self.assertEqual(dialog.bar.bar.axis.labelUnitPrefix + "A", "pA")
            dialog.btn_restore.click()                                        # back: fA, offset 0
            self.assertEqual(dialog.shown, "fA")
            self.assertEqual(dialog.spin_offset.value(), 0.0)
            np.testing.assert_allclose(plot.colorbar.levels(), levels)
        finally:
            dialog.reject()
            dialog.deleteLater()
            plot.hide()  # (pyqtgraph's close() of a lone plot tears its scene down under it)
            plot.deleteLater()

    def test_cancel_and_copy(self):
        d = self.dialog
        d.spin_scale.setValue(40)
        copied = captured_copy(d.copy_scale)                                  # the colour scale as vector graphics
        svg = copied["svg"].decode("utf-8")
        self.assertNotIn("<image", svg)
        self.assertIn("40 pm", svg)                                           # the top value: text
        self.assertEqual(svg.count("<linearGradient"), 1)                    # the bar: one shape, a gradient
        if sys.platform == "win32":
            self.assertNotIn(EMR_STRETCHDIBITS, emf_records(copied["emf"]))
        d.btn_cancel.click()                                                  # the colours as before
        self.assertEqual(self.applied[-1], (0.0, 110e-12))

    def test_saturate_and_symmetric(self):
        d = self.dialog
        d.spin_saturate.setValue(10.0)                                        # 10 % of the values at each end
        d.btn_saturate.click()
        np.testing.assert_allclose(d.levels(), (11e-12, 99e-12), atol=3e-12)
        d.spin_saturate.setValue(0.0)                                         # 0 %: lowest to highest
        d.btn_saturate.click()
        np.testing.assert_allclose(d.levels(), (0.0, 110e-12))
        d.spin_bottom.setValue(-20)
        d.spin_top.setValue(60)
        d.btn_symmetric.click()                                               # −m … +m, m the larger end
        np.testing.assert_allclose(d.levels(), (-60e-12, 60e-12))
        np.testing.assert_allclose(self.applied[-1], (-60e-12, 60e-12))


def bar_numbers(bar) -> list[str]:
    """The numbers written on a colour bar (``bar``: a :class:`.ContrastBar`), bottom to top."""
    axis = bar.axis
    lo, hi = axis.range
    (spacing, values), *_ = axis.tickValues(lo, hi, 300)
    return axis.tickStrings(values, axis.autoSIPrefixScale * axis.scale, spacing)


class ColourBarStyleTests(unittest.TestCase):
    """Z scale control ▸ Colour Bar: the numbered ticks, decimals, font size, label and width of the map's bar."""

    def setUp(self):
        self.plot = ImagePlot()
        self.plot.set_labels(("X", "m"), ("Y", "m"), ("Z", "m"))
        self.plot.set_image(ramp(), (0.0, 0.0, 5e-9, 4e-9))
        self.plot.resize(500, 400)
        self.plot.show()
        APP.processEvents()
        self.dialog = self.open_dialog()

    def open_dialog(self) -> ZScaleDialog:
        plot = self.plot
        dialog = ZScaleDialog(plot.data, plot.colorbar.levels(), plot._auto_levels, "Default",
                              quantity=plot.labels["z"], apply=plot.set_levels, style=plot.colorbar_style(),
                              apply_style=plot.set_colorbar_style)
        dialog.show()
        APP.processEvents()
        return dialog

    def tearDown(self):
        self.dialog.close()
        self.dialog.deleteLater()
        self.plot.hide()
        self.plot.deleteLater()

    def test_numbers(self):
        self.assertEqual(tick_decimals([0.0, 27.5, 55.0, 82.5, 110.0]), 1)
        self.assertEqual(tick_decimals([0.0, 0.5, 1.0]), 1)                   # not 0.000, 0.500, 1.000
        self.assertEqual(tick_decimals([-9.648, 88.0, 185.7, 283.3, 381.0]), 1)
        self.assertEqual(tick_decimals([0.0, 100.0, 200.0]), 0)
        self.assertEqual(number_text(-0.001, 1), "0.0")                       # no "-0.0"
        self.assertEqual(number_text(27.5, 2), "27.50")

    def test_ticks_and_decimals(self):
        d, plot = self.dialog, self.plot
        self.assertEqual(d.spin_ticks.text(), "Auto")                         # at first: the bar as before
        self.assertEqual(d.spin_decimals.text(), "Auto")
        self.assertEqual(plot.colorbar_style(), ColourBarStyle())
        self.assertNotIn("colorbar_style", plot.view_state())                # (saved states as before)
        self.assertEqual(plot.colorbar.axis.width(), COLOUR_BAR_AXIS_WIDTH)
        auto = bar_numbers(plot.colorbar)
        self.assertEqual((auto[0], auto[-1]), ("0", "110"))                   # the two ends numbered
        d.spin_ticks.setValue(5)                                              # 5 numbers, evenly spaced
        self.assertEqual(bar_numbers(plot.colorbar), ["0.0", "27.5", "55.0", "82.5", "110.0"])
        self.assertEqual(bar_numbers(d.bar.bar), bar_numbers(plot.colorbar))  # the dialog's bar: the same
        d.spin_decimals.setValue(2)
        self.assertEqual(bar_numbers(plot.colorbar), ["0.00", "27.50", "55.00", "82.50", "110.00"])
        d.spin_ticks.setValue(d.spin_ticks.minimum())                         # Auto ticks, 0 decimals
        d.spin_decimals.setValue(0)
        numbers = bar_numbers(plot.colorbar)
        self.assertEqual((numbers[0], numbers[-1]), ("0", "110"))
        self.assertTrue(all("." not in n for n in numbers))
        d.spin_ticks.setValue(3)
        d.spin_top.setValue(80)                                               # the ticks follow the range
        self.assertEqual(bar_numbers(plot.colorbar), ["0", "40", "80"])
        copied = captured_copy(d.copy_scale)                                  # Copy to Clipboard: the same numbers
        svg = copied["svg"].decode("utf-8")
        for text in ("0 pm", "40 pm", "80 pm"):
            self.assertIn(text, svg)

    def test_font_label_width_kept_and_cancelled(self):
        d, plot = self.dialog, self.plot
        d.spin_font.setValue(14)
        d.spin_width.setValue(30)
        d.edit_label.setText("Height")
        d.edit_label.textEdited.emit("Height")
        for _ in range(3):
            APP.processEvents()
        axis = plot.colorbar.axis
        self.assertEqual(axis.style["tickFont"].pointSizeF(), 14.0)
        self.assertIn("font-size: 14pt", axis.labelString())
        self.assertIsNone(axis.fixedWidth)                                    # as wide as the bigger numbers need
        self.assertEqual(plot.colorbar.layout.columnMaximumWidth(1), 30)
        self.assertEqual(axis.labelText, "Height")
        self.assertIn("(pm)", axis.labelString())                             # the unit follows the numbers
        d.chk_label.setChecked(False)                                         # no label: still in pm
        self.assertFalse(axis.label.isVisible())
        self.assertEqual(axis.labelUnitPrefix, "p")
        self.assertEqual(bar_numbers(plot.colorbar)[-1], "110")
        d.accept()
        style = plot.colorbar_style()
        self.assertEqual((style.font_size, style.width, style.label, style.show_label), (14.0, 30, "Height", False))
        state = plot.view_state()                                             # kept with the window
        other = ImagePlot()
        try:
            other.set_labels(("X", "m"), ("Y", "m"), ("Z", "m"))
            other.set_image(ramp(), (0.0, 0.0, 5e-9, 4e-9))
            other.apply_view_state(state)
            self.assertEqual(other.colorbar_style(), style)
            self.assertFalse(other.colorbar.axis.label.isVisible())
            other.set_labels(("X", "m"), ("Y", "m"), ("Z", "m"))              # a new quantity: still no label
            self.assertFalse(other.colorbar.axis.label.isVisible())
        finally:
            other.deleteLater()
        self.dialog = self.open_dialog()                                     # opens on the bar as it is
        d = self.dialog
        self.assertEqual((d.spin_font.value(), d.spin_width.value()), (14, 30))
        self.assertFalse(d.chk_label.isChecked())
        self.assertEqual(d.edit_label.text(), "Height")
        d.spin_ticks.setValue(4)
        d.btn_style_default.click()                                           # Default: the bar as at first
        for _ in range(3):
            APP.processEvents()
        self.assertEqual(plot.colorbar_style(), ColourBarStyle())
        self.assertEqual(plot.colorbar.axis.width(), COLOUR_BAR_AXIS_WIDTH)
        self.assertEqual(plot.colorbar.axis.labelText, "Z")
        d.btn_cancel.click()                                                  # Cancel: the bar as before
        self.assertEqual(plot.colorbar_style(), style)
        self.assertEqual(plot.colorbar.axis.labelText, "Height")


class MapTests(unittest.TestCase):
    def click(self, plot: ImagePlot, scene_point: QtCore.QPointF, double: bool = True) -> None:
        class Click:  # what pyqtgraph's scene sends (button, position, double click or not)
            def button(self):
                return QtCore.Qt.MouseButton.LeftButton

            def scenePos(self):
                return scene_point

            def double(self):
                return double
        plot._on_mouse_clicked(Click())
        for _ in range(3):
            APP.processEvents()

    def check_map(self, window, plot: ImagePlot) -> None:
        opened = []
        original = ZScaleDialog.exec

        def choose(dialog):  # instead of the user: a narrower range, OK
            opened.append(True)
            # in the unit of the map's colour bar (pm, fA... or a unit without prefixes)
            self.assertEqual(dialog.shown, plot.colorbar.axis.labelUnitPrefix + plot.labels["z"][1])
            np.testing.assert_allclose(dialog.bar.levels(), plot.colorbar.levels())
            dialog.spin_scale.setValue(dialog.spin_scale.value() / 2)
            return QtWidgets.QDialog.DialogCode.Accepted
        ZScaleDialog.exec = choose
        try:
            before = plot.colorbar.levels()
            self.click(plot, plot.plot.vb.sceneBoundingRect().center())      # on the map: not the Z scale
            self.assertEqual(opened, [])
            self.click(plot, plot.colorbar.sceneBoundingRect().center(), double=False)  # a single click: nothing
            self.assertEqual(opened, [])
            self.click(plot, plot.colorbar.sceneBoundingRect().center())     # a double click on the colour bar
            self.assertEqual(opened, [True])
            lo, hi = plot.colorbar.levels()
            self.assertAlmostEqual(hi - lo, (before[1] - before[0]) / 2, delta=(before[1] - before[0]) * 0.01)
        finally:
            ZScaleDialog.exec = original
        ZScaleDialog.exec = lambda d: (d.spin_scale.setValue(1.0), d.reject(), QtWidgets.QDialog.DialogCode.Rejected)[-1]
        try:
            before = plot.colorbar.levels()
            self.click(plot, plot.colorbar.sceneBoundingRect().center())     # Cancel: unchanged
            np.testing.assert_allclose(plot.colorbar.levels(), before)
        finally:
            ZScaleDialog.exec = original

    def test_real_double_click_opens_and_click_or_drag_of_an_arrow_does_not(self):
        """Mouse events on the window: a double click on the colour bar opens the Z scale control (user's wish);
        a single click opens nothing, and dragging the bar's arrow changes the colours and opens nothing."""
        window = ImageWindow(image(ramp()))
        window.resize(600, 480)
        window.show()
        APP.processEvents()
        plot, viewport = window.plot, window.plot.viewport()
        opened = []
        original = ZScaleDialog.exec
        ZScaleDialog.exec = lambda d: (opened.append(True), QtWidgets.QDialog.DialogCode.Rejected)[-1]

        def send(kind, point, button, buttons):
            QtWidgets.QApplication.sendEvent(viewport, QtGui.QMouseEvent(
                kind, point, viewport.mapToGlobal(point.toPoint()).toPointF(), button, buttons,
                QtCore.Qt.KeyboardModifier.NoModifier))
            APP.processEvents()
        left, none = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.NoButton
        press, move, release = (QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseMove,
                                QtCore.QEvent.Type.MouseButtonRelease)
        try:
            centre = QtCore.QPointF(plot.mapFromScene(plot.colorbar.sceneBoundingRect().center()))
            send(press, centre, left, left)
            send(release, centre, left, none)
            for _ in range(3):
                APP.processEvents()
            self.assertEqual(opened, [])                                     # a single click: nothing
            send(QtCore.QEvent.Type.MouseButtonDblClick, centre, left, left)  # (as the system sends a double click:
            send(release, centre, left, none)                                 # press, release, double click, release)
            for _ in range(3):
                APP.processEvents()
            self.assertEqual(opened, [True])
            top = plot.colorbar.region.lines[1]
            handle = QtCore.QPointF(plot.mapFromScene(top.mapToScene(top.boundingRect().center())))
            before = plot.colorbar.levels()
            send(press, handle, left, left)
            for k in range(1, 6):
                send(move, handle + QtCore.QPointF(0, 12 * k), none, left)
            send(release, handle + QtCore.QPointF(0, 60), left, none)
            for _ in range(3):
                APP.processEvents()
            self.assertLess(plot.colorbar.levels()[1], before[1])            # the top colour lower
            self.assertEqual(opened, [True])                                 # no second window
        finally:
            ZScaleDialog.exec = original
            window.close()
            window.deleteLater()

    def test_image_window(self):
        window = ImageWindow(image(ramp()))
        window.resize(600, 480)
        window.show()
        APP.processEvents()
        self.check_map(window, window.plot)
        window.close()
        window.deleteLater()

    def test_grid_map(self):
        tmp = tempfile.TemporaryDirectory()
        path, _cube = sf.write_nanonis_3ds(Path(tmp.name) / "grid.3ds")
        window = create_data_window(load_file(path)[0])
        window.resize(900, 600)
        window.show()
        APP.processEvents()
        self.check_map(window, window.map_plot())
        window.close()
        window.deleteLater()
        tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
