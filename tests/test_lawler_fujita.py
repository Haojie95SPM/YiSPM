# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Advanced process ▸ Lawler–Fujita correction: the correction onto the measured and onto an ideal lattice
(Bragg peaks, displacement field, strain, rotation), other channels and other images, the window (its pictures,
Bragg peaks chosen by a click, Create window of each picture — shown with the mouse over it only —, other windows
corrected), the menu — and the pictures of the 2D FFT filter window kept in their true proportions."""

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

from yispm.core.data import Axis, Channel, GridData, ImageData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_windows import ImageWindow, create_data_window  # noqa: E402
from yispm.gui.fft_window import FFTFilterDialog  # noqa: E402
from yispm.gui.lawler_fujita_dialog import FIELD_QUANTITIES, LawlerFujitaDialog  # noqa: E402
from yispm.processing import drift  # noqa: E402
from yispm.processing import lawler_fujita as lf  # noqa: E402

N = 128
PERIOD = 8.0  # pixels


def lattice(stretch: float = 1.0, turn: float = 0.0, creep: float = 0.0, shift=(0.0, 0.0)) -> np.ndarray:
    """A square lattice of ``PERIOD`` pixels seen through a scan stretched along x by ``stretch``, turned by ``turn``
    degrees and with a creep along x of ``creep`` pixels (a sine over the image), moved by ``shift`` (dy, dx)."""
    y, x = np.indices((N, N), dtype=float)
    X, Y = x - shift[1], -(y - shift[0])  # (y upwards)
    X = X + creep * np.sin(2 * np.pi * Y / N)
    t = math.radians(turn)
    Xi, Yi = (math.cos(t) * X - math.sin(t) * Y) / stretch, math.sin(t) * X + math.cos(t) * Y
    image = np.cos(2 * np.pi * Xi / PERIOD) + np.cos(2 * np.pi * Yi / PERIOD)
    for dy, dx in ((30, 40), (80, 90), (100, 25), (50, 105)):  # a few defects (for the alignment)
        image -= 2.0 * np.exp(-((y - shift[0] - dy) ** 2 + (x - shift[1] - dx) ** 2) / 12.0)
    return image


class CorrectionTests(unittest.TestCase):
    def test_measured_lattice_creep_removed(self):
        image = lattice(creep=1.2)
        found = lf.lawler_fujita(image, lf.LFSettings(sigma=6.0))            # the peaks found: the mean lattice
        self.assertEqual(len(found.peaks), 2)
        self.assertEqual(found.ideal, found.peaks)                           # (onto the image's own lattice)
        inner = (slice(16, -16), slice(16, -16))
        qs = [drift.wave_vector(p, (N, N)) for p in found.peaks]
        spread = [float(np.std(drift.lattice_phase(picture, q, 6.0)[inner])) for picture in (image, found.corrected)
                  for q in qs]
        self.assertLess(max(spread[2:]), 0.5 * max(spread[:2]))              # the lattice phase made uniform
        # the peaks of the lattice without the creep: u is the creep put in
        result = lf.lawler_fujita(image, lf.LFSettings(peaks=((0.0, -N / PERIOD), (-N / PERIOD, 0.0)), sigma=6.0))
        y = np.indices((N, N))[0]
        creep = (1.2 * np.sin(2 * np.pi * -y / N))[inner]                    # the lattice measured at r is at r + u
        np.testing.assert_allclose(result.ux[inner] - result.ux[inner].mean(), creep - creep.mean(), atol=0.15)
        straight = lattice()
        before = np.corrcoef(image[inner].ravel(), straight[inner].ravel())[0, 1]
        after = np.corrcoef(np.nan_to_num(result.corrected[inner]).ravel(), straight[inner].ravel())[0, 1]
        self.assertGreater(after, max(0.95, before))
        np.testing.assert_allclose(result.apply(2 * image), 2 * result.corrected, equal_nan=True)  # (other channels)
        self.assertAlmostEqual(result.largest, np.nanmax(np.hypot(result.ux, result.uy)))

    def test_ideal_lattice_stretch_and_turn_corrected(self):
        image = lattice(stretch=1.04, turn=3.0)
        measured = drift.bragg_peaks(image)
        self.assertAlmostEqual(lf.lattice_constant(measured, (N, N), (1.0, 1.0), "square"),  # (the mean of both)
                               PERIOD * 2 / (1 + 1 / 1.04), delta=0.03)
        settings = lf.LFSettings(lattice="square", constant=PERIOD, angle=0.0)
        result = lf.lawler_fujita(image, settings)
        # each measured peak paired with the ideal one nearest in direction: the axes of the ideal lattice
        for peak, ideal in zip(result.peaks, result.ideal):
            self.assertLess(abs(math.remainder(math.radians(lf.peak_angle(peak, (N, N), (1, 1))
                                                            - lf.peak_angle(ideal, (N, N), (1, 1))), 2 * math.pi)), 0.2)
            self.assertAlmostEqual(float(np.hypot(*ideal)), N / PERIOD, delta=1e-9)
        crop = np.nan_to_num(result.corrected[20:-20, 20:-20])                # (88 pixels: 11 periods)
        for peak in drift.bragg_peaks(crop):
            self.assertAlmostEqual(abs(peak[0]) + abs(peak[1]), 88 / PERIOD, delta=0.05)  # on the axes, period 8
            self.assertLess(min(abs(peak[0]), abs(peak[1])), 0.05)
        strain = lf.strain_maps(result.ux, result.uy)
        inner = (slice(20, -20), slice(20, -20))
        self.assertAlmostEqual(float(np.mean(strain["exx"][inner])), 1 / 1.04 - 1, delta=0.005)  # the stretch
        self.assertAlmostEqual(float(np.mean(strain["eyy"][inner])), 0.0, delta=0.005)
        self.assertAlmostEqual(math.degrees(float(np.mean(strain["rotation"][inner]))), 3.0, delta=0.3)
        self.assertIn("ideal square lattice a = 8", lf.settings_text(settings, result, (1.0, 1.0), "px"))

    def test_hexagonal_ideal_peaks_and_physical_units(self):
        step = (0.05, 0.1)  # non-square pixels: physical directions and lengths
        shape = (64, 128)
        peaks = [lf.peak_of(np.array([20.0 * math.cos(t), 20.0 * math.sin(t)]), shape, step)
                 for t in (math.radians(10), math.radians(70))]
        np.testing.assert_allclose(lf.physical_vector(peaks[1], shape, step),
                                   [20 * math.cos(math.radians(70)), 20 * math.sin(math.radians(70))])
        a = lf.lattice_constant(peaks, shape, step, "hexagonal")
        self.assertAlmostEqual(a, 4 * math.pi / (math.sqrt(3) * 20.0))
        ideal = lf.ideal_peaks(peaks, shape, step, "hexagonal", constant=a, angle=0.0)
        angles = [lf.peak_angle(p, shape, step) for p in ideal]
        np.testing.assert_allclose(angles, [0.0, 60.0], atol=1e-9)           # the nearest ideal directions
        self.assertEqual(lf.ideal_peaks(peaks, shape, step, "measured"), [tuple(p) for p in peaks])

    def test_another_image_onto_the_same_lattice(self):
        first = lattice(creep=0.8)
        second = lattice(creep=0.8, shift=(2.6, -3.4))
        reference = lf.lawler_fujita(first, lf.LFSettings(sigma=6.0))
        qs = [drift.wave_vector(p, (N, N)) for p in reference.peaks]
        shift = drift.image_shift(first, second, PERIOD, qs=qs)
        np.testing.assert_allclose(shift, (2.6, -3.4), atol=0.05)
        result = lf.lawler_fujita(second, lf.LFSettings(peaks=tuple(reference.peaks), sigma=6.0),
                                  means=reference.means, shift=shift, ideal=reference.ideal)
        inner = (slice(16, -16), slice(16, -16))
        self.assertGreater(np.corrcoef(np.nan_to_num(result.corrected[inner]).ravel(),
                                       np.nan_to_num(reference.corrected[inner]).ravel())[0, 1], 0.97)

    def test_transform_picture_axes_and_crop(self):
        image = lattice()
        picture = lf.transform_picture(image)
        qx, qy = lf.transform_axes(image.shape, (1.0, 1.0))
        row, col = np.unravel_index(int(np.argmax(np.where(np.abs(qy)[:, None] + np.abs(qx)[None, :] > 0.3,
                                                           picture[::-1], 0))), picture.shape)
        self.assertAlmostEqual(abs(qx[col]) + abs(qy[row]), 2 * math.pi / PERIOD, delta=1e-9)  # a Bragg peak
        self.assertAlmostEqual(qy[N - 1 - N // 2], 0.0)                     # (q = 0: row n // 2 from the top)
        source = ImageData(name="i", source_path=Path("i"), source_format="t", x_size=12.8e-9, y_size=12.8e-9,
                           x_offset=1e-9, channels=[Channel(name="Z", unit="m", data=image)])
        cropped = lf.crop_image(source, [10, 110, 20, 120])
        self.assertEqual(cropped.shape, (100, 100))
        self.assertAlmostEqual(cropped.x_size, 10e-9)
        self.assertAlmostEqual(cropped.x_offset, 1e-9 + (70 / 128 - 0.5) * 12.8e-9)
        with self.assertRaisesRegex(ValueError, "No lattice"):
            lf.lawler_fujita(np.zeros((N, N)))


def hexagonal(creep: float = 0.0, first: float = 10.0, period: float = PERIOD) -> np.ndarray:
    """A hexagonal lattice: three waves of ``period`` pixels at ``first``, +60°, +120° (y upwards), a creep along x of
    ``creep`` pixels, and a few defects."""
    y, x = np.indices((N, N), dtype=float)
    X, Y = x + creep * np.sin(2 * np.pi * -y / N), -y
    image = sum(np.cos(2 * np.pi / period * (X * math.cos(t) + Y * math.sin(t)))
                for t in (math.radians(first + k * 60.0) for k in range(3)))
    for dy, dx in ((30, 40), (80, 90), (100, 25)):
        image -= 2.0 * np.exp(-((y - dy) ** 2 + (x - dx) ** 2) / 12.0)
    return image


class HexagonalTests(unittest.TestCase):
    def test_three_peaks_found_and_used(self):
        image = hexagonal(creep=1.0)
        peaks = drift.lattice_peaks(image)
        self.assertEqual(len(peaks), 3)
        self.assertEqual(drift.lattice_kind(peaks, (N, N)), "hexagonal")
        directions = sorted(lf.peak_angle(p, (N, N), (1, 1)) % 180 for p in peaks)
        np.testing.assert_allclose(directions, [10.0, 70.0, 130.0], atol=1.0)  # the three directions
        for peak in peaks:
            self.assertAlmostEqual(float(np.hypot(*peak)), N / PERIOD, delta=0.3)
        three = lf.lawler_fujita(image, lf.LFSettings(peaks=tuple(peaks), sigma=6.0))
        two = lf.lawler_fujita(image, lf.LFSettings(peaks=tuple(peaks[:2]), sigma=6.0))
        self.assertEqual((len(three.phases), len(two.phases)), (3, 2))
        inner = (slice(16, -16), slice(16, -16))
        corrected = np.nan_to_num(three.corrected)
        for peak in peaks:  # every direction's lattice phase made uniform, the third one included
            before = np.std(drift.lattice_phase(image, drift.wave_vector(peak, (N, N)), 6.0)[inner])
            after = np.std(drift.lattice_phase(corrected, drift.wave_vector(peak, (N, N)), 6.0)[inner])
            self.assertLess(after, 0.3 * before)
        np.testing.assert_allclose(three.ux[inner], two.ux[inner], atol=0.1)  # (a clean lattice: alike)
        ideal = lf.lawler_fujita(image, lf.LFSettings(peaks=tuple(peaks), lattice="hexagonal", angle=10.0))
        self.assertEqual(len(ideal.ideal), 3)
        angles = sorted(lf.peak_angle(p, (N, N), (1, 1)) % 180 for p in ideal.ideal)
        np.testing.assert_allclose(angles, [10.0, 70.0, 130.0], atol=1e-6)    # each paired with its ideal direction

    def test_least_squares_of_three_phases(self):
        qs = [np.array([0.8 * math.cos(t), 0.8 * math.sin(t)]) for t in (0.2, 0.2 + 2 * math.pi / 3,
                                                                           0.2 + 4 * math.pi / 3)]
        ux, uy = np.full((3, 4), 0.7), np.full((3, 4), -0.3)
        phases = [q[0] * ux + q[1] * uy for q in qs]
        for count in (2, 3):
            found = drift.displacement_field(phases[:count], qs[:count])
            np.testing.assert_allclose(found, (ux, uy))
        with self.assertRaisesRegex(ValueError, "one direction"):
            drift.displacement_field(phases[:2], [qs[0], 2 * qs[0]])

    def test_square_lattice_two_peaks_and_kinds(self):
        peaks = drift.lattice_peaks(lattice())
        self.assertEqual(len(peaks), 2)
        self.assertEqual(drift.lattice_kind(peaks, (N, N)), "square")
        self.assertIsNone(drift.third_peak(lattice(), peaks))
        self.assertIsNone(drift.lattice_kind([(16.0, 0.0), (5.0, 21.0)], (N, N)))  # (not one lattice)

    def test_click_on_noise_refused(self):
        image = hexagonal()
        peak = drift.lattice_peaks(image)[0]
        rows, cols = image.shape
        near = drift.peak_at(image, peak[1] + rows // 2 + 3, peak[0] + cols // 2 - 2)  # a few pixels off the spot
        np.testing.assert_allclose(near, peak, atol=0.3)
        self.assertIsNone(drift.peak_at(image, rows // 2 + 40, cols // 2 + 3))   # (nothing there)

    def test_partly_scanned_image(self):
        image = hexagonal(creep=1.0)
        stopped = image.copy()
        stopped[80:] = np.nan                                                # (a scan stopped at row 80)
        self.assertEqual(drift.scanned_area(stopped), [0, 80, 0, N])
        peaks = drift.lattice_peaks(stopped)
        self.assertEqual(len(peaks), 3)
        np.testing.assert_allclose(sorted(np.hypot(*np.array(peaks).T)), [N / PERIOD] * 3, atol=0.6)  # (whole-image)
        result = lf.lawler_fujita(stopped, lf.LFSettings(sigma=6.0))
        self.assertTrue(np.isnan(result.corrected[80:]).all())
        self.assertGreater(np.isfinite(result.corrected[:80]).mean(), 0.9)
        np.testing.assert_allclose(result.apply(2 * stopped)[:80], 2 * result.corrected[:80], equal_nan=True)
        strip = image.copy()
        strip[20:] = np.nan
        with self.assertRaisesRegex(ValueError, "were scanned"):
            lf.lawler_fujita(strip)
        self.assertEqual(drift.lattice_peaks(strip), [])

    def test_scan_stopped_with_its_rest_written_as_zeros(self):
        """Some files write zeros (not "no data") where a stopped scan has none: those lines, each of one value, are
        not scanned either — the lattice is found and corrected in the part scanned."""
        image = hexagonal(creep=1.0)
        padded = image.copy()
        padded[80:] = 0.0
        self.assertEqual(drift.scanned_area(padded), [0, 80, 0, N])
        peaks = drift.lattice_peaks(padded)
        self.assertEqual(len(peaks), 3)
        np.testing.assert_allclose(sorted(np.hypot(*np.array(peaks).T)), [N / PERIOD] * 3, atol=0.6)
        result = lf.lawler_fujita(padded, lf.LFSettings(sigma=6.0))
        self.assertGreater(np.isfinite(result.corrected[:80]).mean(), 0.9)
        self.assertEqual(drift.scanned_area(image), [0, N, 0, N])  # (a whole image: whole)

    def test_image_without_data(self):
        """An image without a lattice — all zeros but a pixel (user's report: its peaks were found at q = 0, and the
        window divided by |q| = 0), all zeros, one value — has no Bragg peak, and no correction."""
        spike = np.zeros((N, N))
        spike[10, 10] = 1.0
        for name, image in (("one pixel", spike), ("zeros", np.zeros((N, N))), ("one value", np.full((N, N), 3.0)),
                            ("no value", np.full((N, N), np.nan))):
            with self.subTest(image=name):
                self.assertEqual(drift.lattice_peaks(image), [])
                self.assertEqual(drift.bragg_peaks(image), [])
                with self.assertRaisesRegex(ValueError, "no data"):
                    lf.lawler_fujita(image)
        self.assertIsNone(drift.peak_at(spike, N // 2 + 20, N // 2 + 20))  # (a click: nothing there either)
        self.assertFalse(drift.beyond_centre((0.0, 0.0)))
        self.assertFalse(drift.beyond_centre((math.nan, 5.0)))
        self.assertTrue(drift.beyond_centre((N / PERIOD, 0.0)))


def image_data(name: str, shift=(0.0, 0.0), stretch: float = 1.0) -> ImageData:
    z = 1e-11 * lattice(stretch=stretch, creep=0.8, shift=shift)
    return ImageData(name=name, source_path=Path(name), source_format="test", info={"Bias": (0.1, "V")},
                     channels=[Channel(name="LI_Demod_1_X", unit="A", data=2e-12 + 1e-13 * z / 1e-11),
                               Channel(name="Z", unit="m", data=z)],
                     x_size=N * 0.1e-9, y_size=N * 0.1e-9)


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1500, 950)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()

    def test_menu_window_and_its_results(self):
        main = self.main
        texts = [a.text() for a in main.advanced_menu.actions() if not a.isSeparator()]
        self.assertEqual(texts.index("&Lawler–Fujita correction...") + 1, texts.index("&QPI data analysis..."))
        first = main.add_data_window(image_data("map_1.sxm")).widget()
        second = main.add_data_window(image_data("map_2.sxm", shift=(2.0, -1.5))).widget()
        main.add_data_window(GridData(name="g", source_path=Path("g"), source_format="t",
                                      channels=[Channel(name="I", unit="A", data=np.zeros((4, 4, 3)))],
                                      sweep=Axis(name="Bias", unit="V", values=np.arange(3.0))))
        main._update_advanced_actions()
        self.assertFalse(main.act_lawler_fujita.isEnabled())                 # (a grid: no)
        self.assertIsNone(main.lawler_fujita_dialog())
        main.mdi.setActiveSubWindow(next(w for w in main.data_windows() if w.widget() is first))
        first.apply_step("plane")
        main._update_advanced_actions()
        self.assertTrue(main.act_lawler_fujita.isEnabled())
        dialog = main.lawler_fujita_dialog()
        self.addCleanup(dialog.close)
        self.assertIsInstance(dialog, LawlerFujitaDialog)
        self.assertEqual(dialog.combo_reference.currentText(), "Z")            # the topography at first
        self.assertEqual(len(dialog.peaks), 2)
        dialog.update_correction()
        self.assertIsNotNone(dialog.result)
        self.assertIn("|u| up to", dialog.label_result.text())
        self.assertEqual(dialog.panel_corrected.plot.data.shape, (N, N))
        self.assertEqual(dialog.panel_before.plot.data.shape, (N, N))

        rows, cols = dialog.shape                                            # a click on FFT before: a peak
        peak = dialog.peaks[1]
        dialog.radio_peak[1].setChecked(True)
        dialog._transform_clicked(int(round(peak[1])) + rows // 2 + 1, int(round(peak[0])) + cols // 2)
        np.testing.assert_allclose(dialog.peaks[1], peak, atol=0.2)           # (set to the lattice's wave vector)
        self.assertFalse(dialog.radio_same.isChecked() and dialog.radio_own.isChecked())  # (two groups)

        before = len(main.data_windows())
        corrected = dialog.create_corrected()
        field = dialog.create_field()
        transform = dialog.create_transform(after=True)
        APP.processEvents()
        self.assertEqual(len(main.data_windows()), before + 3)
        window = next(w.widget() for w in main.data_windows() if w.widget().dataset is corrected)
        self.assertEqual([c.name for c in corrected.channels], ["LI_Demod_1_X", "Z"])  # every channel
        self.assertEqual(window.history, ["plane"])                           # (the processing kept, on top)
        self.assertIn("Lawler–Fujita correction", corrected.info)
        self.assertEqual([c.name for c in field.channels], [FIELD_QUANTITIES[k][0] for k in dialog.field_quantities()])
        self.assertNotIn("phase3", dialog.field_quantities())                # (a square lattice: two peaks)
        self.assertEqual(field.channels[0].unit, "m")
        self.assertEqual([a.name for a in transform.axes], ["qx", "qy"])
        self.assertEqual(transform.axes[0].unit, "1/nm")

        dialog.refresh_others()                                              # (the images of the same size)
        listed = [dialog.list_others.item(k).data(QtCore.Qt.ItemDataRole.UserRole)
                  for k in range(dialog.list_others.count())]
        self.assertIn(second, listed)
        self.assertNotIn(first, listed)
        dialog.list_others.item(listed.index(second)).setCheckState(QtCore.Qt.CheckState.Checked)
        dialog.radio_own.setChecked(True)
        made = dialog.correct_others()
        self.assertEqual(len(made), 1)
        self.assertIn("onto the lattice of map_1.sxm", made[0].info["Lawler–Fujita correction"])
        inner = (slice(16, -16), slice(16, -16))
        z_first = dialog.result.apply(np.asarray(first.dataset.channels[1].data))
        z_second = made[0].channels[1].data
        self.assertGreater(np.corrcoef(np.nan_to_num(z_first[inner]).ravel(),
                                       np.nan_to_num(z_second[inner]).ravel())[0, 1], 0.95)  # (on one another)
        dialog.radio_same.setChecked(True)
        same = dialog.correct_others()[0]
        np.testing.assert_allclose(same.channels[1].data, dialog.result.apply(second.dataset.channels[1].data),
                                   equal_nan=True)
        APP.processEvents()
        # then QPI data analysis: the corrected maps ticked, not their originals as well
        from yispm.gui.qpi_dialog import QPIStackDialog

        stack_dialog = QPIStackDialog(main.image_windows(), [], parent=main)
        self.addCleanup(stack_dialog.deleteLater)
        ticked = {stack_dialog.sources[r].dataset.name for r in stack_dialog.ticked_rows()}
        self.assertIn("map_1.sxm (Lawler–Fujita)", ticked)
        self.assertNotIn("map_1.sxm", ticked)
        self.assertNotIn("map_2.sxm", ticked)
        # the Image panel: the colour scale of the image window (lowest … highest value; heights in relative Z)
        names = [c.name for c in first.dataset.channels]
        for name in ("LI_Demod_1_X", "Z"):
            with self.subTest(reference=name):
                first.combo_channel.setCurrentIndex(names.index(name))
                dialog.combo_reference.setCurrentIndex(names.index(name))
                APP.processEvents()
                np.testing.assert_allclose(dialog.panel_image.plot.colorbar.levels(), first.plot.colorbar.levels(),
                                           rtol=1e-9)
        dialog.update_correction()
        self.assertEqual(dialog.panel_corrected.plot.colorbar.levels()[0], 0.0)  # (relative Z: from its lowest)

    def test_hexagonal_lattice_in_the_window(self):
        z = 1e-11 * hexagonal(creep=0.8)
        self.main.add_data_window(ImageData(name="graphene.dat", source_path=Path("graphene.dat"), source_format="t",
                                            channels=[Channel(name="Topography", unit="m", data=z)],
                                            x_size=N * 0.03e-9, y_size=N * 0.03e-9))
        self.main.mdi.setActiveSubWindow(self.main.data_windows()[-1])
        dialog = self.main.lawler_fujita_dialog()
        self.addCleanup(dialog.close)
        self.assertEqual(len(dialog.peaks), 3)
        self.assertTrue(dialog.check_three.isChecked() and dialog.check_three.isEnabled())
        self.assertEqual(len(dialog.settings().peaks), 3)
        self.assertIn("✓ A hexagonal lattice", dialog.label_check.text())
        self.assertIn("3 directions used", dialog.label_check.text())
        dialog.update_correction()
        self.assertIn("phase3", dialog.field_quantities())
        self.assertEqual(sum(len(m.data) for m in dialog.marks_before), 6)    # (three peaks and their mirrors)
        peaks = list(dialog.peaks)
        dialog._transform_clicked(N // 2 + 40, N // 2 + 3)                   # a click on noise: nothing chosen
        self.assertEqual(dialog.peaks, peaks)
        self.assertIn("No Bragg peak", dialog.label_check.text())
        dialog.combo_lattice.setCurrentIndex(dialog.combo_lattice.findData("square"))
        self.assertFalse(dialog.check_three.isChecked())                     # (a square lattice: two peaks)
        self.assertIn("⚠ A hexagonal lattice", dialog.label_check.text())     # (not the square lattice asked for)
        dialog.combo_lattice.setCurrentIndex(dialog.combo_lattice.findData("hexagonal"))
        self.assertTrue(dialog.check_three.isChecked())
        self.assertAlmostEqual(dialog.spin_constant.value(), 2 * PERIOD * 0.03 / math.sqrt(3), delta=0.003)  # a, nm
        dialog.check_three.setChecked(False)
        self.assertEqual(len(dialog.settings().peaks), 2)

    def test_window_of_an_image_without_data(self):
        """The window opens on an image without a lattice (user's report: ZeroDivisionError): no peak found, a line
        saying so, no correction — and a click on its transform finds nothing either."""
        z = np.zeros((N, N))
        z[10, 10] = 1e-9
        self.main.add_data_window(ImageData(name="empty.sxm", source_path=Path("empty.sxm"), source_format="t",
                                            channels=[Channel(name="Z", unit="m", data=z)],
                                            x_size=N * 0.1e-9, y_size=N * 0.1e-9))
        self.main.mdi.setActiveSubWindow(self.main.data_windows()[-1])
        dialog = self.main.lawler_fujita_dialog()
        self.addCleanup(dialog.close)
        self.assertEqual(dialog.peaks, [])
        self.assertIn("No lattice found", dialog.label_peaks.text())
        dialog.update_correction()                                           # (nothing to correct: no error)
        dialog._transform_clicked(N // 2 + 20, N // 2 + 20)
        self.assertEqual(dialog.peaks, [])
        self.assertIn("No Bragg peak", dialog.label_check.text())

    def test_ideal_lattice_in_the_window(self):
        widget = self.main.add_data_window(image_data("map.sxm", stretch=1.05)).widget()
        self.main.mdi.setActiveSubWindow(self.main.data_windows()[-1])
        dialog = self.main.lawler_fujita_dialog()
        self.addCleanup(dialog.close)
        self.assertFalse(dialog.spin_constant.isEnabled())                   # (as measured: no constant)
        dialog.combo_lattice.setCurrentIndex(dialog.combo_lattice.findData("square"))
        self.assertTrue(dialog.spin_constant.isEnabled())
        self.assertAlmostEqual(dialog.spin_constant.value(), 0.8 * 2 / (1 + 1 / 1.05), delta=0.01)  # nm: measured
        dialog.spin_constant.setValue(0.8)
        dialog.update_correction()
        self.assertIn("after: a = 0.8 nm", dialog.label_result.text())
        self.assertIn("ε_xx -4.", dialog.label_result.text())                # (1/1.05 − 1)
        dialog.check_crop.setChecked(True)
        image = dialog.create_corrected()
        self.assertLessEqual(image.shape[0], N)
        self.assertIsInstance(widget, ImageWindow)

    def test_create_window_on_every_picture(self):
        """Every picture's Create window in its corner, shown with the mouse over it only — no push button always
        shown (user's wish) —, opening that picture's data."""
        self.main.add_data_window(image_data("map.sxm"))
        self.main.mdi.setActiveSubWindow(self.main.data_windows()[-1])
        dialog = self.main.lawler_fujita_dialog()
        self.addCleanup(dialog.close)
        dialog.update_correction()
        self.assertIsNotNone(dialog.result)
        self.assertEqual([b.text() for b in dialog.findChildren(QtWidgets.QPushButton)
                          if b.text().startswith("Create window")], [])
        panels = {"image": dialog.panel_image, "corrected": dialog.panel_corrected, "before": dialog.panel_before,
                  "after": dialog.panel_after, "field": dialog.panel_field}
        for name, panel in panels.items():
            with self.subTest(panel=name):
                button, item = panel.plot.create_button, panel.plot.plot
                self.assertFalse(button.isVisible())
                item.mouseHovering = True
                item.updateButtons()
                self.assertTrue(button.isVisible())
                item.mouseHovering = False
                item.updateButtons()
                self.assertFalse(button.isVisible())
        opened = []
        dialog.open_dataset.connect(lambda dataset, state: opened.append((dataset, state)))
        before = len(self.main.data_windows())
        for panel in panels.values():
            panel.plot.create_button.clicked.emit(panel.plot.create_button)
        APP.processEvents()
        self.assertEqual(len(opened), 5)
        self.assertEqual(len(self.main.data_windows()), before + 5)
        (image, state), (corrected, _), (fft_before, _), (fft_after, _), (field, field_state) = opened
        self.assertTrue(all(isinstance(dataset, ImageData) for dataset, _state in opened))
        self.assertEqual(image.source_format, "Map of a window")            # the image as shown
        self.assertEqual(image.name, "map.sxm (Lawler–Fujita reference: Z)")
        np.testing.assert_array_equal(image.channels[0].data, dialog.panel_image.plot.data)
        self.assertIn("map", state)
        self.assertEqual([c.name for c in corrected.channels], ["LI_Demod_1_X", "Z"])  # every channel corrected
        self.assertIn("FFT before", fft_before.name)
        self.assertIn("FFT after", fft_after.name)
        self.assertEqual([a.name for a in fft_after.axes], ["qx", "qy"])
        self.assertEqual([c.name for c in field.channels], [FIELD_QUANTITIES[k][0] for k in dialog.field_quantities()])
        self.assertEqual(field_state["channel"], dialog.combo_field.currentIndex())  # (the one shown first)


class FFTProportionTests(unittest.TestCase):
    def test_pictures_keep_their_true_proportions(self):
        """The pictures of the 2D FFT window in their true proportions (user's wish: never squared by force): an
        image of 160 points × 64 lines over a square frame square, its transform as its k ranges (1/dx × 1/dy: 2.5 ×
        as wide as high); X and Y different quantities (a line spectroscopy's distance × bias, a 1D FFT's k ×
        position): each data point a square, as the map's own window."""
        windows = []
        rows, cols = 64, 160
        y, x = np.indices((rows, cols))
        image = ImageData(name="r", source_path=Path("r"), source_format="t", x_size=10e-9, y_size=10e-9,
                          channels=[Channel(name="Z", unit="m", data=1e-11 * np.cos(2 * np.pi * x / 7) * (1 + y / 99))])
        bias = np.linspace(-0.3, 0.3, 90)
        line = GridData(name="l", source_path=Path("l"), source_format="t", sweep=Axis(name="Bias", unit="V",
                                                                                         values=bias),
                        channels=[Channel(name="dIdV", unit="S", data=np.random.default_rng(1).normal(size=(1, 40, 90)))],
                        x_size=20e-9, positions=np.stack([np.linspace(0, 20e-9, 40), np.zeros(40)], axis=1)[None])

        def shown(panel) -> float:  # width ÷ height of the picture on screen (the lock: screen px per X ÷ per Y unit)
            return panel.extent.width() * float(panel.box.state["aspectLocked"]) / panel.extent.height()

        def square_points(panel) -> float:
            data_rows, data_cols = panel.values_shape
            return data_cols / data_rows

        try:
            dialogs = []
            for dataset in (image, line):
                window = create_data_window(dataset)
                window.resize(800, 600)
                window.show()
                APP.processEvents()
                dialog = FFTFilterDialog(window, None)
                windows += [dialog, window]
                dialogs.append(dialog)
            of_image, of_line = dialogs
            self.assertAlmostEqual(shown(of_image.panel_image), 1.0, places=9)               # its square frame
            self.assertAlmostEqual(shown(of_image.panel_fft), cols / rows, places=6)          # (10/64) / (10/160)
            for panel in (of_line.panel_image, of_line.panel_fft):                            # nm × V
                self.assertAlmostEqual(shown(panel), square_points(panel), places=6)
            of_image.set_option("type", "rows")                                              # k × nm
            APP.processEvents()
            self.assertAlmostEqual(shown(of_image.panel_fft), square_points(of_image.panel_fft), places=6)
            self.assertAlmostEqual(shown(of_image.panel_image), 1.0, places=9)               # (the image: as it is)
        finally:
            for window in windows:
                window.close()
                window.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
