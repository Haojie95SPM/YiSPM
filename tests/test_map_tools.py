# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Image tool bar ▸ Data readout and Measure data on any map (user's wish): an image, a line spectroscopy,
a grid spectroscopy — the cross and the values of the data point under the mouse, two points with their differences,
distance or slope —, and the main window's buttons."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, GridData, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.curve_tools import CurveMeasurement  # noqa: E402
from yispm.gui.data_windows import ImageWindow, create_data_window  # noqa: E402
from yispm.gui.map_tools import MapMeasurement, MapReadout, measure_text  # noqa: E402

SIZE = 10e-9  # 10 nm, 20 × 20 pixels: a pixel 0.5 nm
PIXELS = 20


def image() -> ImageData:
    """A height ramp along X: 1 pm per pixel (first row on top)."""
    data = np.tile(np.arange(PIXELS, dtype=float) * 1e-12, (PIXELS, 1))
    return ImageData(name="ramp.sxm", source_path=Path("ramp.sxm"), source_format="test",
                     channels=[Channel(name="Z", unit="m", data=data, direction="forward")], x_size=SIZE, y_size=SIZE)


def line() -> GridData:
    """A line of 11 spectra (10 nm) of 21 bias points: the signal = place (nm) × 1 nS + bias (V) × 2 nS."""
    places = np.linspace(0, 10e-9, 11)
    bias = np.linspace(-1, 1, 21)
    data = (places[:, None] * 1e9 * 1e-9 + bias[None, :] * 2e-9)[np.newaxis]
    return GridData(name="line.dat", source_path=Path("line.dat"), source_format="test",
                    channels=[Channel(name="dIdV", unit="S", data=data)],
                    sweep=Axis(name="Bias", unit="V", values=bias),
                    line_axis=Axis(name="Distance", unit="m", values=places), x_size=10e-9)


def grid() -> GridData:
    bias = np.linspace(-0.1, 0.1, 5)
    cube = np.tile(np.arange(8, dtype=float)[None, :, None] * 1e-9, (8, 1, 5))
    return GridData(name="cits.3ds", source_path=Path("cits.3ds"), source_format="test",
                    channels=[Channel(name="LI Demod 1 X", unit="A", data=cube)],
                    sweep=Axis(name="Bias", unit="V", values=bias), x_size=4e-9, y_size=4e-9)


class _Windows(unittest.TestCase):
    def setUp(self):
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            window.close()
            window.deleteLater()
        APP.processEvents()

    def window(self, dataset):
        window = create_data_window(dataset)
        window.resize(900, 620)
        window.show()
        APP.processEvents()
        self.windows.append(window)
        return window

    @staticmethod
    def hover(plot, row: int, col: int) -> None:
        plot.hovered.emit((0.0, 0.0, row, col, float(plot.data[row, col])))


class ImageTests(_Windows):
    def test_data_readout_on_an_image(self):
        w = self.window(image())
        self.assertIsInstance(w, ImageWindow)
        self.assertIsNone(w.map_readout)
        w.set_data_readout(True)
        self.assertIsInstance(w.map_readout, MapReadout)
        plot = w.map_plot()
        self.hover(plot, 4, 7)
        text = w.map_readout.text_of(plot)
        self.assertIn("X = 3.75 nm", text)                                  # (the centre of the pixel: 7.5 × 0.5 nm)
        self.assertIn("Y = 7.75 nm", text)                                  # (row 4 from the top of 20)
        self.assertIn("7 pm", text)
        lines, _text = w.map_readout._items[plot]
        self.assertTrue(all(line.isVisible() for line in lines))
        self.assertAlmostEqual(lines[0].value(), 3.75e-9)
        plot.hovered.emit(None)                                              # away from the map: hidden
        self.assertEqual(w.map_readout.text_of(plot), "")
        state = w.view_state()
        self.assertTrue(state["data_readout"])
        other = self.window(image())
        other.apply_view_state(state)
        self.assertIsNotNone(other.map_readout)                             # (kept with the window)
        w.set_data_readout(False)
        self.assertIsNone(w.map_readout)
        self.assertTrue(all(item.scene() is None for item in (*lines, _text)))

    def test_measure_data_on_an_image(self):
        w = self.window(image())
        plot = w.map_plot()
        measurement = MapMeasurement(w, plot)
        self.assertIs(w.measurement, measurement)
        for target, (x, y) in zip(measurement.targets, ((1.1e-9, 1.2e-9), (4.1e-9, 5.2e-9))):
            target.setPos(x, y)
            measurement._snap(target)
        self.assertAlmostEqual(measurement.targets[0].pos().x(), 1.25e-9)    # (held on a pixel centre)
        text = w.readout.text()
        self.assertIn("ΔX = 3 nm", text)
        self.assertIn("ΔY = 4 nm", text)
        self.assertIn("Distance = 5 nm", text)                              # X and Y in one unit: the distance
        self.assertIn("Angle = 53.1°", text)
        self.assertIn("ΔZ = 6 pm", text)                                    # (6 pixels along X: 6 pm)
        self.assertTrue(text.startswith("Distance = 5 nm  Angle = 53.1°  ΔX = 3 nm  ΔY = 4 nm  ΔZ = 6 pm  P1 ("))
        self.assertLess(text.index("P1 ("), text.index("P2 ("))            # (most wanted first, no "Measure:")
        w._on_hover((0.0, 0.0, 1, 1, 0.0))                                   # the read-out line stays the measurement's
        self.assertIn("Distance", w.readout.text())
        measurement.remove()
        self.assertIsNone(w.measurement)
        self.assertEqual(w.readout.text(), " ")

    def test_measure_text_slope_and_units(self):
        def sample(x, y, z):
            return {"x": ("Gate", "V", x), "y": ("Bias", "V", y), "z": ("dIdV", "S", z), "extra": []}

        text = measure_text([sample(0.0, 0.0, 0.0), sample(2.0, 1.0, 1e-9)], slope=("y", "x"))
        self.assertIn("ΔBias/ΔGate = 0.5", text)
        self.assertNotIn("Distance", text)
        text = measure_text([sample(0.0, 0.0, 0.0), sample(0.0, 1.0, 1e-9)], slope=("y", "x"))
        self.assertNotIn("ΔBias/ΔGate", text)                               # (no change along the gate: no slope)


class SpectroscopyTests(_Windows):
    def test_line_map(self):
        w = self.window(line())
        w.set_data_readout(True)
        row, col = w.map.pixel_coordinates(QtCore.QPointF(4e-9, 0.5))
        self.hover(w.map, int(round(row)), int(round(col)))
        text = w.map_readout.text_of(w.map)
        self.assertIn("Distance = 4 nm", text)
        self.assertIn("Bias = 500 mV", text)
        self.assertIn("dIdV = 5 nS", text)                                   # 4 × 1 nS + 0.5 × 2 nS
        measurement = MapMeasurement(w, w.map)
        for target, (x, y) in zip(measurement.targets, ((2e-9, -0.5), (6e-9, 0.5))):
            target.setPos(x, y)
            measurement._snap(target)
        text = w.readout.text()
        self.assertIn("ΔDistance = 4 nm", text)
        self.assertIn("ΔBias = 1 V", text)
        self.assertIn("ΔBias/ΔDistance = 2.5e+08 V/m", text)                # (other units: the slope)

    def test_grid_map(self):
        w = self.window(grid())
        w.set_data_readout(True)
        self.hover(w.map, 2, 5)
        text = w.map_readout.text_of(w.map)
        self.assertIn("X = 2.75 nm", text)
        self.assertIn("5 nA", text)
        measurement = MapMeasurement(w, w.map)
        w.slider.setValue(1)                                                 # another map: the values follow
        self.assertIn("Distance", w.readout.text())
        measurement.remove()


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1300, 850)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()

    def test_buttons_of_the_image_tool_bar(self):
        main = self.main
        readout, measure = main.process_actions["data_readout"], main.process_actions["measure_data"]
        tools = [action for _group, action in main._image_tools()]
        self.assertIn(readout, tools)
        self.assertIn(measure, tools)
        self.assertLess(tools.index(measure), tools.index(main.process_actions["extremes"]))
        for dataset in (image(), line(), grid()):
            with self.subTest(dataset=dataset.name):
                window = main.add_data_window(dataset)
                APP.processEvents()
                main._update_process_actions()
                self.assertTrue(readout.isEnabled() and measure.isEnabled())
                widget = window.widget()
                readout.trigger()
                self.assertIsNotNone(widget.map_readout)
                self.assertTrue(readout.isChecked())
                measure.trigger()
                self.assertIsInstance(widget.measurement, MapMeasurement)
                self.assertTrue(measure.isChecked())
                measure.trigger()
                self.assertIsNone(widget.measurement)
                self.assertFalse(measure.isChecked())
        main.mdi.setActiveSubWindow(main.data_windows()[0])                 # the image: its readout still on
        APP.processEvents()
        main._update_process_actions()
        self.assertTrue(readout.isChecked())
        readout.trigger()
        self.assertFalse(readout.isChecked())
        self.assertIsNone(main.data_windows()[0].widget().map_readout)

    def test_escape_ends_data_readout(self):
        """Esc turns Data readout off (user's wish, as it ends Zoom and Profile): the key in the map, elsewhere in the
        window or on its frame; the button unpressed.  With Zoom on too, Esc ends the zoom first (its own key)."""
        main = self.main
        readout = main.process_actions["data_readout"]
        escape = QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Escape,
                                 QtCore.Qt.KeyboardModifier.NoModifier)
        window = main.add_data_window(image())
        widget = window.widget()
        APP.processEvents()
        for target in (widget.map_plot(), widget.combo_channel, window):
            with self.subTest(target=type(target).__name__):
                readout.trigger()
                self.assertIsNotNone(widget.map_readout)
                self.assertTrue(readout.isChecked())
                QtWidgets.QApplication.sendEvent(target, escape)
                self.assertIsNone(widget.map_readout)
                self.assertFalse(readout.isChecked())
                self.assertIn("Data readout off", main.statusBar().currentMessage())
        readout.trigger()
        main.toggle_image_zoom()                                            # Zoom on as well
        self.assertIsNotNone(main._image_zoom)
        QtTest.QTest.keyClick(widget.map_plot(), QtCore.Qt.Key.Key_Escape)  # (through the shortcuts, as typed)
        self.assertIsNone(main._image_zoom)                                 # the zoom ends first
        self.assertIsNotNone(widget.map_readout)
        QtTest.QTest.keyClick(widget.map_plot(), QtCore.Qt.Key.Key_Escape)
        self.assertIsNone(widget.map_readout)                               # then Data readout
        self.assertFalse(readout.isChecked())
        QtTest.QTest.keyClick(widget.map_plot(), QtCore.Qt.Key.Key_Escape)  # (off: nothing more)
        self.assertIsNone(widget.map_readout)

    def test_curve_tools_and_measure_data_share_the_read_out_line(self):
        main = self.main
        window = main.add_data_window(line())
        widget = window.widget()
        APP.processEvents()
        main.process_actions["measure_data"].trigger()
        self.assertIsInstance(widget.measurement, MapMeasurement)
        widget._clicked_plot = widget.spectrum                               # a graph of curves clicked
        main.toggle_measure()                                                # Measure two points instead
        self.assertIsInstance(widget.measurement, CurveMeasurement)
        self.assertFalse(main.process_actions["measure_data"].isChecked())
        widget._clicked_plot = widget.map
        main.process_actions["measure_data"].trigger()                       # and back
        self.assertIsInstance(widget.measurement, MapMeasurement)
        self.assertFalse(main.act_measure.isChecked())

    def test_data_readout_brings_the_mouse_onto_the_map(self):
        """Data readout turned on (user's wish, as Zoom and Profile): the window active, the mouse pointer on the middle
        of its map — of a grid's map, of an image shown in 3D (back to its top view); turned off: not moved."""
        main = self.main
        readout = main.process_actions["data_readout"]
        moved = []
        original = QtGui.QCursor.setPos
        QtGui.QCursor.setPos = staticmethod(lambda *args: moved.append(args[0]))
        try:
            for dataset in (grid(), image()):
                with self.subTest(dataset=dataset.name):
                    window = main.add_data_window(dataset)
                    other = main.add_data_window(image())                    # (another window active)
                    main.mdi.setActiveSubWindow(window)
                    APP.processEvents()
                    widget = window.widget()
                    if isinstance(widget, ImageWindow):
                        widget.set_view_mode("3d")
                    moved.clear()
                    readout.trigger()
                    self.assertIsNotNone(widget.map_readout)
                    self.assertIs(main.mdi.activeSubWindow(), window)
                    self.assertEqual(getattr(widget, "view_mode", "2d"), "2d")
                    plot = widget.map_plot()
                    # (the part of the map shown: the image inside the plot area — on a screen with other fonts,
                    # macOS', the image may reach beyond it)
                    visible = plot.image.sceneBoundingRect().intersected(plot.plot.vb.sceneBoundingRect())
                    shown = plot.mapFromScene(visible).boundingRect()
                    on_screen = QtCore.QRect(plot.viewport().mapToGlobal(shown.topLeft()), shown.size())
                    self.assertEqual(len(moved), 1)
                    self.assertTrue(on_screen.contains(moved[0]))
                    self.assertLessEqual(abs(moved[0].x() - on_screen.center().x()), 2)
                    moved.clear()
                    readout.trigger()                                        # off
                    self.assertIsNone(widget.map_readout)
                    self.assertEqual(moved, [])
                    other.close()
        finally:
            QtGui.QCursor.setPos = original


if __name__ == "__main__":
    unittest.main()
