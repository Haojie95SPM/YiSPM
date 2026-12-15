# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Superconducting gap ▸ Multiple curve fit: several curves fitted by the same sequence
(the recipe of a fit window), numbers found in the names, and the window on the curves of the workspace."""

from __future__ import annotations

import dataclasses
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

from yispm.core.data import Axis, Channel, SpectrumData  # noqa: E402
from yispm.gui import gap_batch as batch_module  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.gap_batch import MultipleGapFitDialog, numbers_in_names  # noqa: E402
from yispm.gui.gap_dialog import GapFitDialog  # noqa: E402
from yispm.processing import gap as G  # noqa: E402

BIAS = np.linspace(-5e-3, 5e-3, 401)
GAPS = {1.5: 1.30e-3, 3.0: 1.22e-3, 4.5: 1.05e-3}  # temperature (K) -> Δ: a gap closing as T rises


def spectrum(delta: float, temperature: float, seed: int = 0, x=BIAS) -> np.ndarray:
    setup = G.GapSetup(model="dynes", temperature=temperature, background="linear")
    function = G.gap_function(setup, x, np.ones_like(x))
    clean = function.evaluate(x, [delta, 5e-5, temperature, 0.0, 2e-9, 3e-8])
    return clean * (1 + 0.003 * np.random.default_rng(seed).standard_normal(x.size))


def recipe(**changes) -> G.GapRecipe:
    """Dynes, the temperature fitted (each curve its own), a linear background, the range ±4.5 mV."""
    setup = G.GapSetup(model="dynes", temperature=2.0, fit_temperature=True, background="linear")
    base = G.GapRecipe(setup, -4.5e-3, 4.5e-3, values={"Δ": 1.2e-3, "Γ": 5e-5, "T": 2.0, "V0": 0.0},
                       fixed={"V0": 0.0}, half_widths=(3.0,), whole=True, starts=2)
    return dataclasses.replace(base, **changes)


def series() -> list[tuple[str, np.ndarray, np.ndarray]]:
    return [(f"gap_{t:g}K_{k:03d}.dat: dIdV", BIAS, spectrum(delta, t, k)) for k, (t, delta) in enumerate(GAPS.items())]


class FitCurvesTests(unittest.TestCase):
    def test_every_start_and_range(self):
        for start in G.STARTS:
            with self.subTest(start=start):
                results = G.fit_curves(recipe(), series(), start=start)
                self.assertEqual(len(results), 3)
                for result, (t, delta) in zip(results, GAPS.items()):
                    self.assertTrue(result.fit.converged, result.message)
                    self.assertAlmostEqual(result.fit.values[0], delta, delta=2e-5)
                    self.assertAlmostEqual(result.fit.values[2], t, delta=0.35)   # T fitted, each its own
                    self.assertEqual((result.low, result.high), (-4.5e-3, 4.5e-3))
                    self.assertGreater(result.noise_ratio, 0.5)
        results = G.fit_curves(recipe(), series(), ranges="gap", k=3.0)   # ± 3Δ about each curve's gap
        for result, delta in zip(results, GAPS.values()):
            self.assertAlmostEqual(result.high - result.low, 6 * delta, delta=0.25 * 6 * delta)
            self.assertAlmostEqual(result.fit.values[0], delta, delta=3e-5)

    def test_best_fit_failures_and_stop(self):
        results = G.fit_curves(recipe(choose_background=False), series()[:2], sequence="best")
        for result, delta in zip(results, GAPS.values()):
            self.assertAlmostEqual(result.fit.values[0], delta, delta=3e-5)
            self.assertEqual(result.background, "linear")
        curves = [("short", BIAS[:3], np.ones(3))] + series()[:1]             # a bad curve: the others go on
        results = G.fit_curves(recipe(), curves)
        self.assertIsNone(results[0].fit)
        self.assertIn("Too few points", results[0].message)
        self.assertTrue(results[1].fit.converged)
        calls = []
        stopped = G.fit_curves(recipe(), series(), progress=lambda done, total, name: calls.append(done) or done < 1)
        self.assertEqual(len(stopped), 1)                                    # stopped before the second
        with self.assertRaises(ValueError):                                  # a curve background: of one window
            G.fit_curves(recipe(setup=G.GapSetup(background="curve", normal_curve=(BIAS, BIAS))), series())

    def test_numbers_in_names(self):
        np.testing.assert_allclose(numbers_in_names(["gap_1.5K_001.dat", "gap_2.0K_002.dat", "gap_3.25K_003.dat"]),
                                   [1.5, 2.0, 3.25])
        np.testing.assert_allclose(numbers_in_names(["STS_Vg-10V_000.dat", "STS_Vg+0V_001.dat"]), [-10, 0])
        self.assertIsNone(numbers_in_names(["a.dat", "a.dat"]))
        self.assertIsNone(numbers_in_names(["only.dat"]))
        np.testing.assert_allclose(numbers_in_names(["gap_1.5K_001.dat", "gap_1.5K_002.dat", "gap_3K_003.dat"]),
                                   [1.5, 1.5, 3.0])                         # a temperature repeated, not the counter


def curve_window_dataset(temperature: float, delta: float, seed: int) -> SpectrumData:
    name = f"gap_{temperature:g}K_{seed:03d}.dat"
    return SpectrumData(name=name, source_path=Path(name), source_format="test",
                        x=Axis(name="Bias", unit="V", values=BIAS),
                        channels=[Channel(name="dIdV", unit="S", data=spectrum(delta, temperature, seed))])


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1400, 900)
        self.main.show()
        APP.processEvents()
        self.subs = [self.main.add_data_window(curve_window_dataset(t, d, k))
                     for k, (t, d) in enumerate(GAPS.items())]
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        for dialog in self.main.findChildren(QtWidgets.QDialog):
            dialog.close()
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()

    def test_menu_and_one_window_at_a_time(self):
        main = self.main
        main._update_advanced_actions()
        self.assertTrue(main.act_gap_batch.isEnabled())
        dialog = main.gap_batch_dialog()
        self.assertIsInstance(dialog, MultipleGapFitDialog)
        self.assertIs(main.gap_batch_dialog(), dialog)                      # shown again, not a second one
        self.assertEqual(dialog.tree.topLevelItemCount(), 3)
        self.assertEqual(len(dialog.checked()), 3)                          # every curve ticked at first
        self.assertEqual(dialog.label_recipe.text()[:2], "No")              # no fit window open yet

    def test_fit_the_curves_of_the_workspace(self):
        main = self.main
        dialog = main.gap_batch_dialog()
        shown = []
        original = batch_module.QtWidgets.QMessageBox.information
        batch_module.QtWidgets.QMessageBox.information = lambda *args: shown.append(args[2])
        try:
            self.assertIsNone(dialog.run())                                 # no fit window: said so
        finally:
            batch_module.QtWidgets.QMessageBox.information = original
        self.assertIn("Superconducting gap fit window", shown[0])
        template = dialog.set_up_template()                                 # on the first curve ticked
        self.assertIsInstance(template, GapFitDialog)
        self.assertIs(dialog.current_template(), template)
        template.check_fit_temperature.setChecked(True)
        template.range.set_values(-4.5e-3, 4.5e-3)
        dialog._refresh_templates()
        self.assertIn("Dynes", dialog.label_recipe.text())
        self.assertIn("fitted", dialog.label_recipe.text())
        dialog.combo_start.setCurrentIndex(dialog.combo_start.findData("previous"))
        results = dialog.run()
        self.assertEqual(len(results), 3)
        for result, delta in zip(results, GAPS.values()):
            self.assertTrue(result.fit.converged, result.message)
            self.assertAlmostEqual(result.fit.values[0], delta, delta=3e-5)
        self.assertEqual(dialog.table.rowCount(), 3)
        header = [dialog.table.horizontalHeaderItem(c).text() for c in range(dialog.table.columnCount())]
        self.assertEqual(header[:3], ["Curve", "Δ", "σ(Δ)"])
        self.assertIn("χ²/σ²", header)
        self.assertTrue(dialog.table_text().startswith("Curve\tΔ"))
        overlay = [item for _plot, item in dialog._overlay]
        self.assertEqual(len(overlay), 3)                                   # each fit on its window's graph
        self.assertTrue(all(item.scene() is not None for item in overlay))
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        dataset = dialog.create_window("name")                              # Δ against the temperature
        self.assertEqual(dataset.x.name, "Number in the name")
        np.testing.assert_allclose(dataset.x.values, list(GAPS))
        np.testing.assert_allclose(dataset.channels[0].data, list(GAPS.values()), atol=3e-5)
        self.assertEqual(dataset.channels[0].unit, "eV")
        self.assertIs(opened[0], dataset)
        dialog.check_draw.setChecked(False)
        self.assertTrue(all(item.scene() is None for item in overlay))
        dialog.set_checked([dialog.entries[0].label])                       # one curve only
        self.assertEqual(len(dialog.run()), 1)
        template.close()                                                    # the fit window closed
        APP.processEvents()
        APP.processEvents()
        self.assertIsNone(dialog.current_template())
        dialog.close()

    def test_a_gate_map_and_a_closed_window(self):
        from tests.test_gap_fit import gate_map

        main = self.main
        gate = main.add_data_window(gate_map())
        APP.processEvents()
        dialog = main.gap_batch_dialog()
        labels = [entry.label for entry in dialog.entries]
        self.assertIn("gate.dat: At Gate = 0 V", labels)                    # the cut, named by its graph's title
        template = main.gap_fit_dialog(gate.widget())
        template.combo_background.setCurrentIndex(template.combo_background.findData("constant"))
        template.spin_temperature.setValue(1.0)
        dialog._refresh_templates()
        self.subs[1].close()                                                # a window closed: skipped
        APP.processEvents()
        results = dialog.run()
        self.assertEqual(len(results), 3)
        self.assertIn("not found", dialog.label_summary.text())
        gate.widget().select(i_pos=0)                                       # the cursor moved: its spectrum, named
        APP.processEvents()
        dialog.set_checked(["gate.dat: At Gate = 0 V"])
        results = dialog.run()
        self.assertEqual(results[0].name, "gate.dat: At Gate = -20 V")
        self.assertAlmostEqual(results[0].fit.values[0], 1.2e-3 - 20e-5, delta=3e-5)
        dialog.refresh()                                                    # still ticked
        self.assertEqual(len(dialog.checked()), 1)

    def test_curves_of_one_window(self):
        three = SpectrumData(name="three.dat", source_path=Path("three.dat"), source_format="test",
                             x=Axis(name="Bias", unit="V", values=BIAS),
                             channels=[Channel(name=n, unit="S", data=spectrum(d, 1.5, k))
                                       for k, (n, d) in enumerate((("A", 1.0e-3), ("B", 1.3e-3), ("C", 1.6e-3)))])
        window = self.main.add_data_window(three).widget()
        for k in range(3):
            window.channel_list.item(k).setCheckState(QtCore.Qt.CheckState.Checked)
        APP.processEvents()
        dialog = self.main.gap_batch_dialog()
        dialog.set_checked(["three.dat: C"])
        template = dialog.set_up_template()                                 # on the curve ticked
        self.assertEqual(template._curve()[0], "C")
        template.spin_temperature.setValue(1.5)
        template.range.set_values(-4.5e-3, 4.5e-3)
        template.set_fixed(1, 5e-5)                                         # a setting of the user's
        self.assertIs(dialog.set_up_template(), template)                   # kept, not replaced
        self.assertIn(1, template.fixed())
        window.channel_list.item(1).setCheckState(QtCore.Qt.CheckState.Unchecked)  # B no longer plotted
        APP.processEvents()
        dialog.set_checked(["three.dat: A", "three.dat: B", "three.dat: C"])
        results = dialog.run()
        self.assertEqual([r.name for r in results], ["three.dat: A", "three.dat: C"])  # never C's data as B's
        np.testing.assert_allclose([r.fit.values[0] for r in results], [1.0e-3, 1.6e-3], atol=3e-5)
        self.assertIn("three.dat: B", dialog.label_summary.text())


if __name__ == "__main__":
    unittest.main()
