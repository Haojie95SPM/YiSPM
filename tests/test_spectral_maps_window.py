# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the windows of Advanced process ▸ Spectroscopic maps: the menu, Fit every spectrum of a grid (with an
open Nonlinear curve fit window), Feature and integral maps, Setpoint-free ratio maps (Z, R) and Radial average around
a point (an image, a grid) — the windows made of them."""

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

from yispm.core.data import Axis, Channel, GridData, ImageData, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.line_window import LineWindow  # noqa: E402
from yispm.gui.nlfit_dialog import NonlinearFitDialog  # noqa: E402
from yispm.gui.qpi_window import QPIWindow  # noqa: E402
from yispm.gui.spectral_maps_dialog import (FeatureMapDialog, GridFitDialog, RadialAverageDialog,  # noqa: E402
                                             RatioMapDialog)

ROWS, COLS = 6, 7
STEP = 0.5e-9  # m per grid point
X = np.linspace(-0.01, 0.01, 101)  # V


def centres() -> np.ndarray:
    row, col = np.indices((ROWS, COLS), dtype=float)
    return 0.004 + 0.0002 * col + 0.0001 * row


def grid_data(name: str = "peaks.3ds") -> GridData:
    """Spectra with a Gaussian peak whose energy changes across the grid, the conductance multiplied by a setpoint
    factor that changes from point to point; a current with it."""
    rng = np.random.default_rng(0)
    factor = 1 + 0.5 * rng.random((ROWS, COLS))
    peak = 2e-9 * np.exp(-(X - centres()[..., None]) ** 2 / (2 * 0.0008 ** 2))
    conductance = factor[..., None] * (1e-9 * (1 + 20 * X) + peak)
    current = np.cumsum(conductance, axis=2) * (X[1] - X[0])
    current -= current[..., [50]]  # (0 at 0 V)
    channels = [Channel(name="dI/dV", unit="S", data=conductance), Channel(name="Current", unit="A", data=current)]
    return GridData(name=name, source_path=Path(name), source_format="t", channels=channels,
                    sweep=Axis(name="Bias", unit="V", values=X.copy()), x_size=COLS * STEP, y_size=ROWS * STEP)


class SpectroscopicMapsTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1500, 950)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        for widget in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(widget, (GridFitDialog, FeatureMapDialog, RatioMapDialog, RadialAverageDialog,
                                   NonlinearFitDialog)):
                widget.close()
        APP.processEvents()
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()

    def activate(self, window) -> None:
        self.main.mdi.setActiveSubWindow(next(w for w in self.main.data_windows() if w.widget() is window))
        APP.processEvents()
        self.main._update_advanced_actions()

    def test_menu_and_fit_every_spectrum(self):
        main = self.main
        self.assertEqual([a.text() for a in main.maps_menu.actions()],
                         ["&Fit every spectrum of a grid...", "Feature and &integral maps of a grid...",
                          "Setpoint-free &ratio maps (Z, R)...", "&Radial average and circle cut around a point...", "&Iso-surface (3D)..."])
        grid = main.add_data_window(grid_data()).widget()
        image = main.add_data_window(ImageData(name="img", source_path=Path("img"), source_format="t", x_size=1e-8,
                                               y_size=1e-8, channels=[Channel(name="Z", unit="m",
                                                                              data=np.zeros((16, 16)))])).widget()
        self.activate(image)
        self.assertFalse(main.act_fit_map.isEnabled() or main.act_feature_map.isEnabled()
                         or main.act_ratio_map.isEnabled())
        self.assertTrue(main.act_radial.isEnabled())                          # (an image too)
        self.assertIsNone(main.fit_map_dialog())
        self.activate(grid)
        self.assertTrue(all(a.isEnabled() for a in main.maps_menu.actions()))

        # no fit window yet: the window says how to make one
        dialog = main.fit_map_dialog()
        self.assertIsInstance(dialog, GridFitDialog)
        self.assertIn("No fit window open", dialog.label_fit.text())
        self.assertFalse(dialog.btn_fit.isEnabled())
        self.assertTrue(dialog.btn_gap.isVisible() or not dialog.isVisible())

        # a Nonlinear curve fit (Gauss) set up on one spectrum of the grid (a window of curves)
        curve = SpectrumData(name="one spectrum", source_path=Path("c"), source_format="t",
                             channels=[Channel(name="dI/dV", unit="S", data=grid.cube()[2, 3].copy())],
                             x=Axis(name="Bias", unit="V", values=X.copy()))
        curve_window = main.add_data_window(curve).widget()
        self.activate(curve_window)
        fit = main.nonlinear_fit_dialog()
        fit.combo_category.setCurrentIndex(max(0, fit.combo_category.findText("Peak Functions")))
        index = fit.combo_function.findText("Gauss")
        if index >= 0:
            fit.combo_function.setCurrentIndex(index)
        self.assertEqual(fit.function.name, "Gauss")
        fit.range.set_values(0.001, 0.01)
        fit.initialize()
        fit.iterate(fit.spin_iterations.value())
        self.assertTrue(fit.fit.converged)

        dialog.refresh_fits()
        self.assertEqual(dialog.combo_fit.count(), 1)
        self.assertIn("Gauss", dialog.label_fit.text())
        self.assertTrue(dialog.btn_fit.isEnabled())
        result = dialog.fit_all()
        self.assertEqual(result.done, ROWS * COLS)
        names = result.names
        np.testing.assert_allclose(result.values[..., names.index("xc")], centres(), atol=2e-5)
        self.assertIn("42 of 42 spectra fitted", dialog.label_done.text())
        keys = [dialog.combo_show.itemData(k) for k in range(dialog.combo_show.count())]
        self.assertEqual(keys[-3:], ["r2", "chi2", "converged"])
        dialog.combo_show.setCurrentIndex(keys.index(f"value:{names.index('xc')}"))
        self.assertIn("xc", dialog.label_statistics.text())
        dialog._clicked(1, 2)
        self.assertIn("xc = ", dialog.view.readout.text())
        self.assertGreater(len(dialog.curve_fit.getData()[0]), 0)            # (the fit drawn on the spectrum)
        dialog.spin_r2.setValue(1.0)                                           # (every fit below: hidden)
        self.assertFalse(np.isfinite(dialog.map_values("r2")).any())
        dialog.spin_r2.setValue(0.0)
        made = dialog.create_window()
        APP.processEvents()
        self.assertEqual(made.shape, (ROWS, COLS))
        self.assertEqual(made.channels[0].name, "y0")
        self.assertIn("R²", [c.name for c in made.channels])
        self.assertIn("Fit", made.info)
        # the spectra averaged 2 × 2
        dialog.combo_binning.setCurrentIndex(dialog.combo_binning.findData(2))
        binned = dialog.fit_all()
        self.assertEqual(binned.r2.shape, (ROWS // 2, COLS // 2))

    def test_feature_and_ratio_maps(self):
        grid = self.main.add_data_window(grid_data()).widget()
        self.activate(grid)
        features = self.main.feature_map_dialog()
        self.assertIsInstance(features, FeatureMapDialog)
        self.assertEqual(len(features.rows), 2)                                # (value at 0, a peak)
        peak = features.rows[1]
        peak.low.setValue(2.0)                                                 # mV
        peak.high.setValue(8.0)
        features.update_maps()
        energy = features.maps[1]["energy"]
        np.testing.assert_allclose(energy, centres(), atol=2e-5)
        np.testing.assert_allclose(features.maps[1]["fwhm"], 2.3548 * 0.0008, rtol=0.05)
        names = [features.combo_show.itemText(k) for k in range(features.combo_show.count())]
        self.assertEqual(names[0], "Value at 0 mV")
        self.assertIn("Peak in 2 … 8 mV: energy", names)
        row = features.add_measure()
        row.kind.setCurrentIndex(row.kind.findData("integral"))
        features.update_maps()
        self.assertEqual(len(features.measures), 3)
        features.remove_measure(row)
        features.update_maps()
        self.assertEqual(len(features.measures), 2)
        features._clicked(2, 3)
        self.assertIn("Peak in 2 … 8 mV", features.view.readout.text())
        features.view.map._arrow(0, -1)                                        # the arrow keys: Down, then Left
        features.view.map._arrow(-1, 0)
        self.assertEqual(features.point, (3, 2))
        made = features.create_window()
        self.assertEqual(len(made.channels), 1 + 5)

        self.activate(grid)
        ratio = self.main.ratio_map_dialog()
        self.assertIsInstance(ratio, RatioMapDialog)
        self.assertTrue(ratio.radio_r.isEnabled())                            # (the grid has a current)
        conductance = grid.cube()
        k = int(np.argmin(np.abs(X - 0.005)))
        j = int(np.argmin(np.abs(X + 0.005)))
        e = int(np.argmin(np.abs(ratio.energies_out - X[k])))
        expected = conductance[:, :, k] / conductance[:, :, j]
        np.testing.assert_allclose(ratio.stack[:, :, e], expected, rtol=1e-9)
        # the setpoint factor (different at every point) is gone: Z the same everywhere where the peak is alike
        self.assertLess(float(np.std(ratio.stack[:, :, 1])), 0.05)
        ratio.radio_r.setChecked(True)
        ratio.update_stack()
        self.assertTrue(np.nanmin(ratio.stack) > 0)                            # (÷ |I(−E)|)
        made = ratio.create_window()
        APP.processEvents()
        window = next(w.widget() for w in self.main.data_windows() if w.widget().dataset is made)
        self.assertIsInstance(window, QPIWindow)                               # (ready for its Fourier transform)
        self.assertTrue(np.all(made.sweep.values > 0))

    def test_create_window_of_each_picture(self):
        """Each picture of the spectroscopic maps windows — the map, the spectrum (a radial average: its profile) — has
        its own Create window, shown with the mouse over it only (user's wish): a window of what it shows."""
        grid = self.main.add_data_window(grid_data()).widget()
        self.activate(grid)
        features = self.main.feature_map_dialog()
        features.rows[1].low.setValue(2.0)
        features.rows[1].high.setValue(8.0)
        features.update_maps()
        features._clicked(2, 3)
        self.activate(grid)
        ratio = self.main.ratio_map_dialog()
        ratio._clicked(2, 3)
        self.activate(grid)
        radial = self.main.radial_average_dialog()
        radial.add_centre(3, 3)
        radial.update_profile()
        self.activate(grid)
        fit = self.main.fit_map_dialog()                                    # (no fit yet: a message instead)
        for dialog in (features, ratio, radial, fit):
            for plot, item, kind in ((dialog.view.map, dialog.view.map.plot, (ImageData, GridData)),
                                     (dialog.view.spectrum, dialog.view.spectrum.getPlotItem(), (SpectrumData,))):
                with self.subTest(dialog=type(dialog).__name__, plot=kind[0].__name__):
                    button = plot.create_button
                    self.assertFalse(button.isVisible())
                    item.mouseHovering = True
                    item.updateButtons()
                    self.assertTrue(button.isVisible())
                    item.mouseHovering = False
                    item.updateButtons()
                    if dialog is fit:
                        continue
                    before = len(self.main.data_windows())
                    button.clicked.emit(button)
                    APP.processEvents()
                    self.assertEqual(len(self.main.data_windows()), before + 1)
                    self.assertIsInstance(self.main.data_windows()[-1].widget().dataset, kind)
                    self.activate(grid)

    def test_radial_average_of_an_image_and_a_grid(self):
        n, step = 120, 0.25e-9
        row, col = np.indices((n, n), dtype=float)
        vortices = [(40.0, 40.0), (85.0, 80.0)]
        z = np.full((n, n), 0.1)
        for r0, c0 in vortices:
            z += 1.0 * (1 - np.tanh(np.hypot(row - r0, col - c0) * 0.25 / 3.0))   # ξ = 3 nm
        image = self.main.add_data_window(ImageData(name="vortices.sxm", source_path=Path("v"), source_format="t",
                                                    x_size=n * step, y_size=n * step,
                                                    channels=[Channel(name="dI/dV", unit="S", data=1e-9 * z)])
                                          ).widget()
        self.activate(image)
        dialog = self.main.radial_average_dialog()
        self.assertIsInstance(dialog, RadialAverageDialog)
        self.assertIn("Click the map", dialog.label_fit.text())
        dialog.spin_radius.setValue(10.0)
        dialog.spin_fit_high.setValue(10.0)
        for r0, c0 in vortices:
            centre = dialog.add_centre(int(r0) + 2, int(c0) - 2)              # (moved to the maximum)
            np.testing.assert_allclose(centre, (r0, c0), atol=0.2)
        dialog.update_profile()
        self.assertAlmostEqual(dialog.core.values[2], 3.0, delta=0.1)
        self.assertRegex(dialog.label_fit.text(), r"ξ = (2\.9\d*|3\.0\d*) ± [0-9.e-]+ nm")  # (one unit for both)
        profile = dialog.create_profile()
        self.assertEqual([c.name for c in profile.channels][-1], "Core fit")
        self.assertEqual(profile.x.unit, "m")
        dialog.remove_centre()
        self.assertEqual(len(dialog.centres), 1)
        dialog.clear_centres()
        self.assertIsNone(dialog.profile)

        energies = np.linspace(-0.002, 0.002, 5)
        cube = np.stack([1 + (1 + abs(e) / 0.002) * (1 - np.tanh(np.hypot(row[:60, :60] - 30, col[:60, :60] - 30)
                                                                  * 0.25 / 2.0)) for e in energies], axis=2)
        grid = self.main.add_data_window(GridData(name="vortex.3ds", source_path=Path("g"), source_format="t",
                                                  channels=[Channel(name="dI/dV", unit="S", data=cube)],
                                                  sweep=Axis(name="Bias", unit="V", values=energies),
                                                  x_size=60 * step, y_size=60 * step)).widget()
        self.activate(grid)
        dialog = self.main.radial_average_dialog()
        dialog.add_centre(30, 30)
        made = dialog.create_map()
        APP.processEvents()
        window = next(w.widget() for w in self.main.data_windows() if w.widget().dataset is made)
        self.assertIsInstance(window, LineWindow)
        self.assertEqual(made.shape[0], 1)
        self.assertEqual(made.shape[2], len(energies))
        self.assertEqual(made.line_axis.name, "Distance from the centre")
        np.testing.assert_allclose(made.channels[0].data[0, 0], 1 + 2 * (1 + np.abs(energies) / 0.002) * 0 +
                                   (1 + np.abs(energies) / 0.002) * (1 - np.tanh(made.line_axis.values[0] * 1e9 / 2.0)),
                                   rtol=0.05)


if __name__ == "__main__":
    unittest.main()
