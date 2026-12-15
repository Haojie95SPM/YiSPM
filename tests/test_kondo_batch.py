# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Kondo resonance ▸ Multiple curve fit (user's wish, as the Superconducting gap's): several
spectra fitted by the same sequence as a Kondo fit window."""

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
from yispm.gui.gap_batch import MultipleCurveFitDialog  # noqa: E402
from yispm.gui.kondo_dialog import KondoFitDialog  # noqa: E402
from yispm.processing import gap as G  # noqa: E402
from yispm.processing import kondo as K  # noqa: E402

BIAS = np.linspace(-15e-3, 15e-3, 601)
WIDTHS = {0.0: 2.0e-3, 2.0: 2.6e-3, 4.0: 3.4e-3}  # field (T) -> Γ (HWHM) of a Fano resonance: a series


def spectrum(width: float, seed: int = 0) -> np.ndarray:
    """A Fano resonance (E_K 0.5 mV, Γ ``width``, q 0.6, A 1) at 1.5 K on a linear background, with noise."""
    setup = K.KondoSetup(model="fano", temperature=1.5)
    function = K.kondo_function(setup, BIAS, np.ones_like(BIAS))
    clean = function.evaluate(BIAS, [0.5e-3, width, 0.6, 1.0, 1.5, 2.0, 30.0])
    return clean + 0.003 * np.ptp(clean) * np.random.default_rng(seed).standard_normal(BIAS.size)


def series() -> list[tuple[str, np.ndarray, np.ndarray]]:
    return [(f"kondo_{b:g}T_{k:03d}.dat: dIdV", BIAS, spectrum(w, k)) for k, (b, w) in enumerate(WIDTHS.items())]


def recipe(**changes) -> K.KondoRecipe:
    """Fano, the temperature fixed at 1.5 K, a linear background, the range ±12 mV."""
    setup = K.KondoSetup(model="fano", temperature=1.5, background="linear")
    base = K.KondoRecipe(setup, -12e-3, 12e-3, values={"E_K": 0.0, "Γ": 2.5e-3, "q": 1.0, "A": 1.0, "T": 1.5},
                         fixed={"T": 1.5}, half_widths=(5.0,), whole=True, starts=2, choose_background=False)
    return dataclasses.replace(base, **changes)


class FitCurvesTests(unittest.TestCase):
    def test_the_recipe_is_a_kondo_fit(self):
        self.assertIs(type(recipe()).fitting, K.KONDO_KIND)
        self.assertIs(G.GapRecipe.fitting, G.GAP_KIND)                        # (the gap's: as before)

    def test_every_start_range_and_sequence(self):
        for start in G.STARTS:
            for ranges in ("recipe", "gap"):                                  # "gap": ± k·HWHM about the resonance
                with self.subTest(start=start, ranges=ranges):
                    results = G.fit_curves(recipe(), series(), start=start, ranges=ranges, k=5.0)
                    self.assertEqual(len(results), 3)
                    for result, width in zip(results, WIDTHS.values()):
                        self.assertTrue(result.fit.converged, result.message)
                        names = result.fit.function.names
                        self.assertAlmostEqual(result.fit.values[names.index("Γ")], width, delta=0.06 * width)
                        if ranges == "gap":  # (about E_K ± 5·HWHM, within the curve)
                            self.assertLess(result.high - result.low, 2 * 5 * width * 1.3)
        best = G.fit_curves(recipe(), series()[:2], sequence="best")
        self.assertTrue(all(r.fit is not None for r in best))
        self.assertTrue(all(r.low < 0.5e-3 < r.high for r in best))
        with self.assertRaises(ValueError):                                   # another curve: the window's own
            G.fit_curves(recipe(setup=K.KondoSetup(background="curve", substrate_curve=(BIAS, BIAS))), series())


def curve_window_dataset(field: float, width: float, seed: int) -> SpectrumData:
    name = f"kondo_{field:g}T_{seed:03d}.dat"
    return SpectrumData(name=name, source_path=Path(name), source_format="test",
                        x=Axis(name="Bias", unit="V", values=BIAS),
                        channels=[Channel(name="dIdV", unit="S", data=spectrum(width, seed))])


class DialogTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1400, 900)
        self.main.show()
        APP.processEvents()
        self.subs = [self.main.add_data_window(curve_window_dataset(b, w, k))
                     for k, (b, w) in enumerate(WIDTHS.items())]
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        for dialog in self.main.findChildren(QtWidgets.QDialog):
            dialog.close()
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()

    def test_menu_and_its_own_window(self):
        main = self.main
        main._update_advanced_actions()
        self.assertIn(main.act_kondo_batch, main.kondo_menu.actions())        # Kondo resonance ▸ Multiple curve fit
        self.assertTrue(main.act_kondo_batch.isEnabled())
        dialog = main.kondo_batch_dialog()
        self.assertIsInstance(dialog, MultipleCurveFitDialog)
        self.assertEqual(dialog.kind.key, "kondo")
        self.assertIs(main.kondo_batch_dialog(), dialog)                      # shown again, not a second one
        gap = main.gap_batch_dialog()                                         # the gap's: another window
        self.assertIsNot(gap, dialog)
        self.assertEqual(gap.kind.key, "gap")
        self.assertIn("Kondo", dialog.windowTitle())
        self.assertIn("Kondo fit window", dialog.label_recipe.text())         # none open yet
        self.assertEqual(dialog.spin_k.suffix(), " HWHM")
        self.assertIn("HWHM", dialog.combo_range.itemText(1))
        self.assertEqual(len(dialog.checked()), 3)

    def test_fit_the_curves_of_the_workspace(self):
        main = self.main
        dialog = main.kondo_batch_dialog()
        shown = []
        original = batch_module.QtWidgets.QMessageBox.information
        batch_module.QtWidgets.QMessageBox.information = lambda *args: shown.append(args[2])
        try:
            self.assertIsNone(dialog.run())                                   # no fit window: said so
        finally:
            batch_module.QtWidgets.QMessageBox.information = original
        self.assertIn("Kondo fit window", shown[0])
        template = dialog.set_up_template()                                   # on the first curve ticked
        self.assertIsInstance(template, KondoFitDialog)
        self.assertIs(dialog.current_template(), template)
        self.assertEqual(main._kondo_fit_windows(), [template])
        self.assertEqual(main.gap_batch_dialog().templates, [])               # (not a gap fit window)
        template.combo_model.setCurrentIndex(template.combo_model.findData("fano"))
        template.spin_temperature.setValue(1.5)
        template.range.set_values(-12e-3, 12e-3)
        dialog._refresh_templates()
        self.assertIn("Fano", dialog.label_recipe.text())
        self.assertIn("1.5 K, fixed", dialog.label_recipe.text())
        self.assertIn("HWHM", dialog.label_recipe.text())
        results = dialog.run()
        self.assertEqual(len(results), 3)
        for result, width in zip(results, WIDTHS.values()):
            self.assertTrue(result.fit.converged, result.message)
            names = result.fit.function.names
            self.assertAlmostEqual(result.fit.values[names.index("Γ")], width, delta=0.06 * width)
        header = [dialog.table.horizontalHeaderItem(c).text() for c in range(dialog.table.columnCount())]
        self.assertEqual(header[:3], ["Curve", "E_K", "σ(E_K)"])
        self.assertIn("Γ", header)
        self.assertIn("T_K (kB·T_K = HWHM)", header)                        # the derived parameters too
        self.assertIn("σ(T_K (kB·T_K = HWHM))", header)
        self.assertIn("Fano", dialog.label_summary.text())
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append(dataset))
        dataset = dialog.create_window("name")                                # Γ against the field
        np.testing.assert_allclose(dataset.x.values, list(WIDTHS))
        widths = next(c for c in dataset.channels if c.name == "Γ")
        np.testing.assert_allclose(widths.data, list(WIDTHS.values()), rtol=0.06)
        self.assertIn("Fano", dataset.name)
        kondo_t = next(c for c in dataset.channels if c.name == "T_K (kB·T_K = HWHM)")   # T_K against the field
        self.assertEqual(kondo_t.unit, "K")
        np.testing.assert_allclose(kondo_t.data, np.array(list(WIDTHS.values())) / K.K_B, rtol=0.06)
        self.assertIs(opened[0], dataset)
        dialog.close()


def write_dat(path: Path, width: float, seed: int) -> Path:
    """A Nanonis bias spectroscopy file: the Kondo spectrum of ``width`` as its LI Demod 1 X."""
    lines = ["Experiment\tbias spectroscopy\t", "Date\t26.11.2026 12:00:00\t", "", "[DATA]",
             "Bias calc (V)\tCurrent (A)\tLI Demod 1 X (A)"]
    for v, g in zip(BIAS, spectrum(width, seed)):
        lines.append(f"{v:.8E}\t{v * 1e-9:.8E}\t{g:.8E}")
    path.write_text("\r\n".join(lines) + "\r\n", encoding="latin-1")
    return path


class BrowserTests(unittest.TestCase):
    """(user's wish) The files selected in the data browser are listed too, and followed."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.files = [write_dat(self.folder / f"kondo_{b:g}T_{k:03d}.dat", w, k)
                      for k, (b, w) in enumerate(list(WIDTHS.items()) + [(6.0, 4.2e-3)])]
        self.main = main_module.MainWindow()
        self.main.resize(1400, 900)
        self.main.show()
        APP.processEvents()
        self.main.settings.remove("kondobatch/file_channel")                   # (the channel chosen last: none)
        self.main.open_paths([self.files[0]])                                  # one of them open in a window
        self.browser = self.main.open_browser(str(self.folder)).widget()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        for dialog in self.main.findChildren(QtWidgets.QDialog):
            dialog.close()
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()

    def browser_entries(self, dialog) -> list[str]:
        return [e.label for e in dialog.entries if e.window is None]

    def test_files_of_the_browser_listed_and_followed(self):
        main, browser = self.main, self.browser
        browser.select_paths(self.files[:3])                                  # the open one and two more
        APP.processEvents()
        main._update_advanced_actions()
        self.assertTrue(main.act_kondo_batch.isEnabled())
        dialog = main.kondo_batch_dialog()
        self.assertEqual(dialog.combo_file_channel.currentText(), "LI Demod 1 X")   # the one the window plots
        self.assertEqual(self.browser_entries(dialog), ["kondo_2T_001.dat: LI Demod 1 X",   # (not the open one twice)
                                                        "kondo_4T_002.dat: LI Demod 1 X"])
        self.assertEqual(len(dialog.checked()), 3)                            # the window's curve and the two files
        group = dialog.tree.topLevelItem(dialog.tree.topLevelItemCount() - 1)
        self.assertEqual(group.text(0), batch_module.BROWSER_GROUP)
        group.child(0).setCheckState(0, QtCore.Qt.CheckState.Unchecked)       # one left out by the user...
        browser.select_paths(self.files)                                      # ...then one more file selected
        APP.processEvents()
        self.assertEqual(len(self.browser_entries(dialog)), 3)                # followed: added
        ticked = [e.label for e in dialog.checked() if e.window is None]
        self.assertEqual(ticked, ["kondo_4T_002.dat: LI Demod 1 X", "kondo_6T_003.dat: LI Demod 1 X"])  # the new
        # one ticked, the one left out still left out
        dialog.check_browser.setChecked(False)                                # the browser's files: not listed
        self.assertEqual(self.browser_entries(dialog), [])
        dialog.check_browser.setChecked(True)
        dialog.combo_file_channel.setCurrentIndex(dialog.combo_file_channel.findText("Current"))
        dialog._channel_chosen()                                              # another channel of the files
        self.assertTrue(all(label.endswith(": Current") for label in self.browser_entries(dialog)))

    def test_fit_with_the_files_of_the_browser(self):
        main = self.main
        self.main.data_windows()[0].close()                                   # no window: the browser's files only
        APP.processEvents()
        self.browser.select_paths(self.files[:3])
        APP.processEvents()
        dialog = main.kondo_batch_dialog()
        self.assertEqual(len(self.browser_entries(dialog)), 3)
        template = dialog.set_up_template()                                   # the first file opened for it
        self.assertIsInstance(template, KondoFitDialog)
        self.assertEqual(template._curve()[0], "LI Demod 1 X")
        self.assertEqual(len(self.browser_entries(dialog)), 2)                # (it is a window's curve now)
        template.combo_model.setCurrentIndex(template.combo_model.findData("fano"))
        template.spin_temperature.setValue(1.5)
        template.range.set_values(-12e-3, 12e-3)
        dialog._refresh_templates()
        dialog.set_checked([e.label for e in dialog.entries if e.name == "LI Demod 1 X"])
        results = dialog.run()
        self.assertEqual(len(results), 3)
        for result, width in zip(results, WIDTHS.values()):
            self.assertTrue(result.fit.converged, result.message)
            names = result.fit.function.names
            self.assertAlmostEqual(result.fit.values[names.index("Γ")], width, delta=0.06 * width)
        self.assertEqual(len(dialog._overlay), 1)                             # drawn on the one window's graph
        dataset = dialog.create_window("name")
        np.testing.assert_allclose(dataset.x.values, list(WIDTHS))


if __name__ == "__main__":
    unittest.main()
