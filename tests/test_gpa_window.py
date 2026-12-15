# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the windows of Advanced process ▸ Geometric phase analysis: the menu, the window of an image (peaks found
and clicked, a commensurate reference, every map shown, defects, histogram, comparison, new windows), of a stack of
maps (peaks of all the maps, the curves against the energy, the stacks made), and the gap map of a grid (a PDW's gap
modulation compared with its CDW at 2Q); Create window on every picture, shown with the mouse over it only — and the
cyclic palette of the phases."""

from __future__ import annotations

import math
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
from yispm.core.units import format_quantity  # noqa: E402
from yispm.gui import colormaps  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import ImagePlot  # noqa: E402
from yispm.gui.gpa_dialog import CYCLIC_PALETTE, GapMapDialog, GPADialog, nearest_fraction  # noqa: E402
from yispm.processing import gpa  # noqa: E402

STEP = 0.08e-9  # m per pixel
A = 0.35        # nm: the lattice constant


def check_hover_buttons(test: unittest.TestCase, plots: dict) -> None:
    """Each plot's Create window (user's wish): in its corner, hidden until the mouse is over the plot, hidden again
    when it leaves."""
    for name, plot in plots.items():
        with test.subTest(plot=name):
            item = plot.plot if isinstance(plot, ImagePlot) else plot.getPlotItem()
            button = plot.create_button
            test.assertFalse(button.isVisible())
            item.mouseHovering = True
            item.updateButtons()
            test.assertTrue(button.isVisible())
            item.mouseHovering = False
            item.updateButtons()
            test.assertFalse(button.isVisible())


def click_create(dialog, plot) -> tuple:
    """Create window of a plot clicked: the (dataset, state) the dialog asked to open."""
    opened = []
    record = lambda dataset, state: opened.append((dataset, state))  # noqa: E731
    dialog.open_dataset.connect(record)
    try:
        plot.create_button.clicked.emit(plot.create_button)
        APP.processEvents()
    finally:
        dialog.open_dataset.disconnect(record)
    assert len(opened) == 1, opened
    return opened[0]


def push_buttons(dialog) -> list[str]:
    """The texts of the dialog's push buttons that make windows (always shown)."""
    return [b.text() for b in dialog.findChildren(QtWidgets.QPushButton) if b.text().startswith("Create window")]


def coordinates(n: int):
    row, col = np.indices((n, n), dtype=float)
    return col * STEP * 1e9, -row * STEP * 1e9  # nm, y upwards


def lattice_and_cdw(n: int = 256, vortex=(128.0, 128.0)):
    """A hexagonal lattice with a CDW at 2/7·G₁ that has one vortex (+1) at ``vortex`` (row, column), heights in m —
    and the CDW's wave vector (nm⁻¹, y upwards)."""
    x, y = coordinates(n)
    g = 4 * math.pi / (math.sqrt(3) * A)
    vectors = [g * np.array([math.cos(math.radians(30 + 60 * k)), math.sin(math.radians(30 + 60 * k))])
               for k in range(3)]
    q = 2 / 7 * vectors[0]
    x0, y0 = vortex[1] * STEP * 1e9, -vortex[0] * STEP * 1e9
    turn = np.arctan2(y - y0, x - x0)
    noise = 0.15 * np.random.default_rng(3).normal(size=(n, n))  # (as measured: the transform has a floor)
    z = sum(np.cos(v[0] * x + v[1] * y) for v in vectors) + 0.4 * np.cos(q[0] * x + q[1] * y + turn) + noise
    return 1e-11 * z, q


def image_data(name: str, z: np.ndarray, channel: str = "Z", unit: str = "m") -> ImageData:
    n = z.shape[0]
    return ImageData(name=name, source_path=Path(name), source_format="t",
                     channels=[Channel(name=channel, unit=unit, data=z)], x_size=n * STEP, y_size=n * STEP)


class GPAWindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1500, 950)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        for widget in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(widget, (GPADialog, GapMapDialog)):
                widget.close()
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()

    def activate(self, window) -> None:
        self.main.mdi.setActiveSubWindow(next(w for w in self.main.data_windows() if w.widget() is window))
        APP.processEvents()
        self.main._update_advanced_actions()

    def open_gpa(self, stack: bool = False) -> GPADialog:
        dialog = self.main.gpa_dialog(stack=stack)
        self.assertIsInstance(dialog, GPADialog)
        dialog._timer.stop()
        dialog.update_analysis()
        APP.processEvents()
        return dialog

    def test_menu_and_the_window_of_an_image(self):
        main = self.main
        texts = [a.text() for a in main.advanced_menu.actions() if not a.isSeparator()]
        self.assertEqual(texts[texts.index("&QPI data analysis...") + 1], "&Geometric phase analysis (GPA)")
        self.assertEqual([a.text() for a in main.gpa_menu.actions() if not a.isSeparator()],
                         ["&Image (topography, dI/dV map, gap map...)...",
                          "&Maps against the energy (grid, QPI stack)...", "&Gap map of a grid (for a PDW)..."])
        z, q = lattice_and_cdw()
        image = main.add_data_window(image_data("nbse2.sxm", z)).widget()
        grid = main.add_data_window(GridData(name="g", source_path=Path("g"), source_format="t",
                                             channels=[Channel(name="I", unit="A", data=np.ones((16, 16, 3)))],
                                             sweep=Axis(name="Bias", unit="V", values=np.arange(3.0)))).widget()
        self.activate(grid)
        self.assertFalse(main.act_gpa_image.isEnabled())
        self.assertTrue(main.act_gpa_stack.isEnabled() and main.act_gap_map.isEnabled())
        self.assertIsNone(main.gpa_dialog(stack=False))                      # (not an image)
        self.activate(image)
        self.assertTrue(main.act_gpa_image.isEnabled())
        self.assertFalse(main.act_gpa_stack.isEnabled())
        dialog = self.open_gpa()

        # the peaks found: the lattice's three and the CDW; the CDW chosen and shown first
        self.assertEqual([p.kind for p in dialog.peaks].count("lattice"), 3)
        modulations = [k for k, p in enumerate(dialog.peaks) if p.kind == "modulation"]
        self.assertEqual(len(modulations), 1)
        k = modulations[0]
        found = dialog._vectors()[k]
        self.assertLess(min(np.hypot(*(found - q)), np.hypot(*(found + q))), 0.02)
        self.assertIn("✓ A hexagonal lattice, a = 3.5", dialog.label_lattice.text())  # (Å: under 1 nm)
        self.assertIn(" Å", dialog.table.item(0, 3).text())                 # (the lattice's period: in Å)
        self.assertEqual(dialog.combo_item.currentData(), f"wave:{k}")
        self.assertAlmostEqual(dialog.spin_sigma.value(), 2 * 2 * math.pi / float(np.hypot(*q)), delta=0.05)  # nm
        self.assertEqual(dialog.table.rowCount(), 4)

        # every map of every item shows, what it means under the mouse
        self.assertEqual(set(gpa.MEANINGS), set(gpa.QUANTITIES))
        items = [dialog.combo_item.itemData(i) for i in range(dialog.combo_item.count())]
        self.assertIn("lattice", items)
        for i in range(dialog.combo_item.count()):
            dialog.combo_item.setCurrentIndex(i)
            for j in range(dialog.combo_quantity.count()):
                dialog.combo_quantity.setCurrentIndex(j)
                self.assertIsNotNone(dialog.panel_result.plot.data)
                self.assertEqual(dialog.combo_quantity.itemData(j, QtCore.Qt.ItemDataRole.ToolTipRole),
                                 gpa.MEANINGS[dialog.combo_quantity.itemData(j)])
        # the CDW's vortex: one, +1, where it was put; a defect of the CDW itself (not of the lattice)
        dialog.combo_item.setCurrentIndex(items.index(f"wave:{k}"))
        dialog.combo_quantity.setCurrentIndex(dialog.combo_quantity.findData("phase"))
        defects = dialog.result.defects(k)
        self.assertEqual([d.charge for d in defects], [1])
        self.assertAlmostEqual(defects[0].row, 128.0, delta=2.0)
        self.assertIn("defects of the modulation itself", dialog.label_defects.text())
        self.assertEqual(dialog.defect_table.rowCount(), 1)
        marks = dialog.defect_marks[1]                                      # (on the large picture: one red circle)
        self.assertEqual((len(marks[0].data), len(marks[1].data)), (1, 0))
        x, y = marks[0].data[0][0], marks[0].data[0][1]
        self.assertAlmostEqual(x, (128.0 + 0.5) * STEP, delta=2.5 * STEP)
        self.assertAlmostEqual(y, (256 - 128.0 - 0.5) * STEP, delta=2.5 * STEP)
        self.assertEqual(dialog.panel_result.plot.colorbar.levels(), (-math.pi, math.pi))  # (a phase: −π … π)

        # a commensurate reference 2/7·G along the CDW (as Commensurate... suggests): the incommensurability, the
        # histogram's mark
        self.assertEqual(nearest_fraction(0.2854), (2, 7))
        lattice = [p for p in dialog.peaks if p.kind == "lattice"]
        cdw = np.array(dialog.peaks[k].place)
        j = max(range(3), key=lambda i: abs(float(np.dot(cdw, lattice[i].place))) / float(np.hypot(*lattice[i].place)))
        sign = 1 if float(np.dot(cdw, lattice[j].place)) > 0 else -1
        peak = dialog.add_commensurate_peak(2 * sign, 7, j, "Q₁")
        self.assertEqual(peak.name, f"Q₁ ({2 * sign}/7·{lattice[j].name})")
        dialog._timer.stop()
        dialog.update_analysis()
        last = len(dialog.peaks) - 1
        self.assertEqual(dialog.combo_item.currentData(), f"wave:{last}")
        dialog.combo_quantity.setCurrentIndex(dialog.combo_quantity.findData("incommensurability"))
        self.assertIn("dashed line: commensurate", dialog.label_statistics.text())
        inner = dialog.result.inner()
        self.assertLess(abs(float(np.nanmedian(gpa.wave_quantity(dialog.result, last, "incommensurability")[inner]))),
                        2e-3)
        summary = "\n".join(dialog.summary_lines())
        self.assertIn("|q|/|G| = 0.28", summary)
        self.assertIn("1 defects (1 +, 0 −)", summary)
        self.assertIn("Lattice (G₁, G₂, G₃)", summary)

        # a click on the transform: on a peak listed it is chosen, elsewhere a (weak) peak is added
        rows, cols = dialog.shape
        bragg = dialog.peaks[0]
        dialog._transform_clicked(int(round(bragg.ky)) + rows // 2, int(round(bragg.kx)) + cols // 2)
        self.assertEqual(len(dialog.peaks), 5)
        self.assertEqual(dialog.chosen_peak(), 0)
        dialog._transform_clicked(rows // 2 + 20, cols // 2 - 30)
        self.assertEqual(len(dialog.peaks), 6)
        self.assertEqual(dialog.peaks[-1].name, "Q₂")
        self.assertIn("weak", dialog.label_peaks.text())
        dialog.remove_peak()                                                 # (the one chosen: the weak one)
        self.assertEqual(len(dialog.peaks), 5)

        # compare: Q₁ against itself — locked
        dialog._timer.stop()
        dialog.update_analysis()
        dialog.combo_a.setCurrentIndex(dialog.combo_a.findData(k))
        dialog.combo_b.setCurrentIndex(dialog.combo_b.findData("self"))
        self.assertIsNotNone(dialog.comparison)
        self.assertGreater(dialog.comparison.coherence, 0.999)
        self.assertIn("compare", [dialog.combo_item.itemData(i) for i in range(dialog.combo_item.count())])
        self.assertIn("locked", dialog.label_compare.text())

        # new windows: every map of the CDW (the phase in the cyclic palette), the transform, the histogram
        dialog.combo_item.setCurrentIndex(dialog.combo_item.findData(f"wave:{k}"))
        dialog.combo_quantity.setCurrentIndex(dialog.combo_quantity.findData("phase"))
        before = len(main.data_windows())
        maps = dialog.create_maps()
        transform = dialog.create_transform()
        histogram = dialog.create_histogram()
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 3)
        self.assertEqual([c.name for c in maps.channels], [dialog.quantity_name(key)
                                                           for key in gpa.available(dialog.result, k)])
        window = next(w.widget() for w in main.data_windows() if w.widget().dataset is maps)
        self.assertEqual(window.colormap_name, CYCLIC_PALETTE)
        self.assertEqual(window.combo_channel.currentIndex(), gpa.available(dialog.result, k).index("phase"))
        self.assertEqual(maps.channels[0].unit, "m")                         # (the amplitude: of the heights)
        self.assertIn("GPA", maps.info)
        self.assertEqual([a.name for a in transform.axes], ["qx", "qy"])
        self.assertIsInstance(histogram, SpectrumData)
        self.assertAlmostEqual(float(np.sum(histogram.channels[0].data)), 1.0, places=6)  # (a phase: shares)

        # the kind of a peak: a modulation made a Bragg peak — four: the first three are the lattice
        dialog.table.selectRow(k)
        dialog.combo_kind.setCurrentIndex(dialog.combo_kind.findData("lattice"))
        self.assertEqual(dialog.peaks[k].kind, "lattice")
        self.assertIn("first three are used", dialog.label_peaks.text())
        dialog.combo_kind.setCurrentIndex(dialog.combo_kind.findData("modulation"))
        self.assertEqual(dialog.peaks[k].kind, "modulation")
        # adaptive references
        dialog.check_adaptive.setChecked(True)
        dialog._timer.stop()
        dialog.update_analysis()
        self.assertTrue(dialog.result.settings.adaptive)
        self.assertIn("adaptive references", dialog.summary_lines()[0])

    def test_create_window_on_every_picture(self):
        """Every picture of the window has its Create window, shown with the mouse over it only — no push button
        always shown (user's wish) —, and it opens that picture's data."""
        z, _q = lattice_and_cdw(128, vortex=(64.0, 64.0))
        image = self.main.add_data_window(image_data("nbse2.sxm", z)).widget()
        self.activate(image)
        dialog = self.open_gpa()
        self.assertIsNotNone(dialog.result)
        self.assertEqual(push_buttons(dialog), [])
        plots = {"map": dialog.panel_image.plot, "transform": dialog.panel_fft.plot,
                 "maps": dialog.panel_result.plot, "histogram": dialog.histogram}
        check_hover_buttons(self, plots)
        before = len(self.main.data_windows())
        shown, state = click_create(dialog, dialog.panel_image.plot)       # the map analysed, as shown
        self.assertIsInstance(shown, ImageData)
        self.assertEqual(shown.source_format, "Map of a window")
        self.assertIn("(GPA map: Z)", shown.name)
        np.testing.assert_array_equal(shown.channels[0].data, dialog.panel_image.plot.data)
        self.assertAlmostEqual(shown.x_size, 128 * STEP)
        self.assertIn("map", state)                                         # (its contrast and zoom)
        transform, _state = click_create(dialog, dialog.panel_fft.plot)    # the transform: qx, qy
        self.assertIsInstance(transform, ImageData)
        self.assertEqual([a.name for a in transform.axes], ["qx", "qy"])
        item = dialog.combo_item.currentData()                             # every map of the wave shown
        dialog.combo_quantity.setCurrentIndex(dialog.combo_quantity.findData("phase"))
        maps, state = click_create(dialog, dialog.panel_result.plot)
        self.assertIsInstance(maps, ImageData)
        self.assertEqual([c.name for c in maps.channels],
                         [dialog.quantity_name(key) for key in dialog.item_quantities(item)])
        self.assertEqual(state["channel"], dialog.item_quantities(item).index("phase"))  # (the one shown first)
        histogram, _state = click_create(dialog, dialog.histogram)         # the histogram: a curve
        self.assertIsInstance(histogram, SpectrumData)
        self.assertEqual(len(self.main.data_windows()), before + 4)

    def test_the_window_of_a_stack_against_the_energy(self):
        n, count = 128, 9
        x, y = coordinates(n)
        q = 2 * math.pi / 1.0 * np.array([math.cos(0.4), math.sin(0.4)])  # a CDW of 1 nm
        energies = np.linspace(-0.004, 0.004, count)
        maps = []
        for e in energies:
            flip = math.pi if e < 0 else 0.0                                 # its contrast reversed below E_F
            maps.append(1e-9 * (2.0 + (0.2 + 50 * abs(e)) * np.cos(q[0] * x + q[1] * y + 0.3 + flip)))
        cube = np.stack(maps, axis=2)
        stack = GridData(name="maps", source_path=Path("maps"), source_format="t",
                         channels=[Channel(name="dI/dV", unit="S", data=cube)],
                         sweep=Axis(name="Bias", unit="V", values=energies), x_size=n * STEP, y_size=n * STEP)
        window = self.main.add_data_window(stack).widget()
        self.activate(window)
        dialog = self.open_gpa(stack=True)
        self.assertTrue(dialog.all_maps())                                   # (peaks of all the maps)
        self.assertEqual(len(dialog.peaks), 1)
        found = dialog._vectors()[0]
        self.assertLess(min(np.hypot(*(found - q)), np.hypot(*(found + q))), 0.02)
        self.assertIn("Fourier transform</b> of all the maps", dialog.panel_fft.title.text())
        dialog.slider_energy.setValue(count - 1)
        dialog._timer.stop()
        dialog.update_analysis()
        self.assertIn("Bias = 4 mV", dialog.signal_name())
        curves = dialog.compute_energy()
        self.assertEqual(len(curves["stacks"]), 1)
        dialog.combo_energy_reference.setCurrentIndex(dialog.combo_energy_reference.findData("opposite"))
        dialog.combo_energy_curve.setCurrentIndex(dialog.combo_energy_curve.findData("phase"))
        (name, phase), = dialog.energy_curve_values()
        for e in (0, 1, 7, 8):
            self.assertAlmostEqual(abs(phase[e]), math.pi, delta=0.05)       # the contrast reversal: π
        dialog.combo_energy_curve.setCurrentIndex(dialog.combo_energy_curve.findData("amplitude"))
        (_name, amplitude), = dialog.energy_curve_values()
        np.testing.assert_allclose(amplitude, 1e-9 * (0.2 + 50 * np.abs(energies)), rtol=0.03)
        dialog.combo_energy_reference.setCurrentIndex(dialog.combo_energy_reference.findData("map"))
        dialog.combo_energy_curve.setCurrentIndex(dialog.combo_energy_curve.findData("phase"))
        (_name, phase), = dialog.energy_curve_values()
        self.assertAlmostEqual(phase[count - 1], 0.0, delta=0.05)            # (against the map chosen: itself)
        before = len(self.main.data_windows())
        made = dialog.create_stack()
        curves_made = dialog.create_energy_curves()
        APP.processEvents()
        self.assertEqual(len(self.main.data_windows()), before + 2)
        self.assertEqual(made.shape, cube.shape)
        self.assertEqual([c.unit for c in made.channels], ["S", "rad"])
        self.assertIsInstance(curves_made, SpectrumData)
        np.testing.assert_allclose(curves_made.x.values, energies)
        # Create window on every picture, with the mouse over it (user's wish); the stack's window: a push button
        self.assertEqual(push_buttons(dialog), [dialog.btn_stack.text()])
        check_hover_buttons(self, {"map": dialog.panel_image.plot, "transform": dialog.panel_fft.plot,
                                   "maps": dialog.panel_result.plot, "histogram": dialog.histogram,
                                   "against the energy": dialog.energy_plot})
        shown, _state = click_create(dialog, dialog.panel_image.plot)
        self.assertEqual(shown.name, f"maps (GPA map: {dialog.signal_name()})")
        np.testing.assert_allclose(shown.channels[0].data, cube[:, :, count - 1])
        curves, _state = click_create(dialog, dialog.energy_plot)
        self.assertIsInstance(curves, SpectrumData)
        np.testing.assert_allclose(curves.x.values, energies)

    def test_gap_map_and_a_pdw_against_its_cdw(self):
        n, count = 96, 101
        row, col = np.indices((n, n), dtype=float)
        k = 2 * math.pi / 8.0                                                # a PDW of 8 points along x
        slow = 0.6 * np.sin(2 * math.pi * row / n)                           # its phase wanders
        delta = 0.001 * (1 + 0.1 * np.cos(k * col + slow))
        energies = np.linspace(-0.005, 0.005, count)
        e = energies[None, None, :]
        cube = 1.0 + 2.0 * np.exp(-(e - delta[..., None]) ** 2 / 8e-8) + 2.0 * np.exp(-(e + delta[..., None]) ** 2
                                                                                        / 8e-8)
        grid = GridData(name="pdw.3ds", source_path=Path("pdw.3ds"), source_format="t",
                        channels=[Channel(name="dI/dV", unit="a.u.", data=cube)],
                        sweep=Axis(name="Bias", unit="V", values=energies), x_size=n * STEP, y_size=n * STEP)
        cdw = 1e-12 * np.cos(2 * k * col + 2 * slow + 0.5)                   # its CDW at 2Q, locked to it
        window = self.main.add_data_window(grid).widget()
        self.main.add_data_window(image_data("cdw.sxm", cdw))
        self.activate(window)
        gap = self.main.gap_map_dialog()
        self.assertIsInstance(gap, GapMapDialog)
        self.assertEqual(gap.spin_low.suffix(), " mV")
        self.assertEqual([gap.combo_quantity.itemData(i, QtCore.Qt.ItemDataRole.ToolTipRole)
                          for i in range(gap.combo_quantity.count())], list(gpa.GAP_MEANINGS.values()))
        self.assertEqual(list(gpa.GAP_MEANINGS), list(gpa.GAP_QUANTITIES))
        np.testing.assert_allclose(gap.maps["delta"], delta, atol=2e-6)
        self.assertIn("peaks found in 100% of the spectra", gap.label_result.text())
        gap._clicked(10, 20)
        self.assertAlmostEqual(gap.peak_lines[0].value(), delta[10, 20], delta=2e-6)
        gap.map._arrow(0, 1)                                                 # the arrow keys: Up, then Right
        gap.map._arrow(1, 0)
        self.assertEqual(gap.point, (9, 21))
        self.assertAlmostEqual(gap.peak_lines[0].value(), delta[9, 21], delta=2e-6)
        image = gap.create_window()
        APP.processEvents()
        self.assertEqual([c.unit for c in image.channels][:2], ["V", "V"])
        self.assertEqual(image.shape, (n, n))
        self.activate(next(w.widget() for w in self.main.data_windows() if w.widget().dataset is image))
        dialog = self.open_gpa()
        self.assertEqual([p.kind for p in dialog.peaks], ["modulation"])
        dialog.refresh_others()
        index = next(i for i in range(dialog.combo_b.count()) if dialog.combo_b.itemText(i) == "cdw.sxm")
        dialog.spin_n.setValue(2)
        dialog.combo_b.setCurrentIndex(index)
        comparison = dialog.comparison
        self.assertEqual(comparison.n, 2)
        self.assertAlmostEqual(math.remainder(comparison.mean - 0.5, 2 * math.pi), 0.0, delta=0.05)
        self.assertGreater(comparison.coherence, 0.98)
        self.assertIn("ρ_2Q", dialog.label_relation.text())
        self.assertIn("φ_B − 2·φ_A = +2", dialog.label_compare.text())  # (+28.6°)
        # the gap map's pictures: Create window with the mouse over them (user's wish) — its own push button kept
        self.assertEqual(push_buttons(gap), ["Create window"])
        check_hover_buttons(self, {"map": gap.map, "spectrum": gap.spectrum})
        gap.combo_quantity.setCurrentIndex(2)
        maps, state = click_create(gap, gap.map)                             # the maps, the one shown first
        self.assertIsInstance(maps, ImageData)
        self.assertEqual(state["channel"], 2)
        self.assertEqual([c.name for c in maps.channels], [name for name, _kind in gpa.GAP_QUANTITIES.values()])
        spectrum, _state = click_create(gap, gap.spectrum)                   # the spectrum of the point chosen
        self.assertIsInstance(spectrum, SpectrumData)
        self.assertIn("row 9, column 21", spectrum.name)
        np.testing.assert_allclose(spectrum.x.values, energies)
        np.testing.assert_allclose(spectrum.channels[0].data, cube[9, 21, :])
        self.assertIn(f"Δ = {format_quantity(float(gap.maps['delta'][9, 21]), 'V', 4)}", spectrum.info["Gap"])


    def test_moire_and_its_window_closed(self):
        """A moiré pattern of twisted graphene (1.5°, heterostrain 0.2 %): its three peaks are the lattice, Moiré on
        gives the twist angle and heterostrain; the image window closed, the analysis goes on (copies kept)."""
        n, step = 384, 0.25e-9
        g = 4 * math.pi / (math.sqrt(3) * 0.246)
        theta, strain, nu = math.radians(1.5), 0.002, 0.16
        e = np.diag([strain, -nu * strain])
        t = theta * np.array([[0.0, -1.0], [1.0, 0.0]]) - e
        moire = [t @ (g * np.array([math.cos(math.radians(10 + 60 * k)), math.sin(math.radians(10 + 60 * k))]))
                 for k in range(3)]
        row, col = np.indices((n, n), dtype=float)
        x, y = col * step * 1e9, -row * step * 1e9
        z = sum(np.cos(k[0] * x + k[1] * y) for k in moire) + 0.1 * np.random.default_rng(5).normal(size=(n, n))
        image = ImageData(name="tbg.sxm", source_path=Path("tbg.sxm"), source_format="t",
                          channels=[Channel(name="Z", unit="m", data=1e-11 * z)], x_size=n * step, y_size=n * step)
        sub = self.main.add_data_window(image)
        self.activate(sub.widget())
        dialog = self.open_gpa()
        self.assertEqual([p.kind for p in dialog.peaks].count("lattice"), 3)
        self.assertTrue(dialog.check_moire.isEnabled())
        self.assertAlmostEqual(dialog.spin_constant.value(), 0.246)
        dialog.spin_sigma.setValue(10.0)                                     # nm: about one moiré period
        dialog._timer.stop()
        dialog.update_analysis()
        dialog.check_moire.setChecked(True)
        self.assertEqual(dialog.combo_item.findData("moire") >= 0, True)
        dialog.combo_item.setCurrentIndex(dialog.combo_item.findData("moire"))
        dialog.combo_quantity.setCurrentIndex(dialog.combo_quantity.findData("twist"))
        inner = dialog.result.inner()
        self.assertAlmostEqual(float(np.median(dialog.panel_result.plot.data[inner])), 1.5, delta=0.02)
        self.assertIn("Moiré: twist angle 1.5", "\n".join(dialog.summary_lines()))
        hetero = dialog.values("moire", "heterostrain")[0]
        self.assertAlmostEqual(float(np.median(hetero[inner])), 0.2, delta=0.02)
        sub.close()                                                          # the image window closed
        APP.processEvents()
        dialog.spin_sigma.setValue(9.0)
        dialog._timer.stop()
        dialog.update_analysis()
        self.assertIsNotNone(dialog.result)
        made = dialog.create_maps()
        APP.processEvents()
        self.assertEqual([c.name for c in made.channels], [gpa.QUANTITIES[k][0] for k in gpa.MOIRE_QUANTITIES])


class PaletteTests(unittest.TestCase):
    def test_the_cyclic_palette_without_its_file(self):
        """The phases' palette is defined in the program too: a palette folder without twilight.lut still shows
        phases in a cyclic palette (the same colour at −π and π)."""
        folder = Path(tempfile.mkdtemp())
        colormaps.use_palette_folder(folder)
        try:
            self.assertNotIn(CYCLIC_PALETTE, colormaps.folder_names())
            table = colormaps.lookup_table(CYCLIC_PALETTE)
            np.testing.assert_array_equal(table[0], table[-1])
            self.assertGreater(int(np.abs(table[0].astype(int) - table[128].astype(int)).sum()), 300)
        finally:
            colormaps.use_palette_folder(None)
        reference = colormaps.lookup_table(CYCLIC_PALETTE)                   # (the program's file: the same colours)
        built_in = colormaps.Palette.from_stops(CYCLIC_PALETTE, colormaps._CUSTOM[CYCLIC_PALETTE]).table()
        self.assertLessEqual(int(np.abs(reference.astype(int) - built_in.astype(int)).max()), 12)


if __name__ == "__main__":
    unittest.main()
