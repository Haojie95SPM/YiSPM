# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the tools added from the audit (user's wish): iso-contours (contour lines on maps, level crossings of
curves, iso-surfaces of grids), the circle cut, the spread of averages, the 1D Fourier transform's windows and
components, and File ▸ Export Video (GIF and AVI written here, MP4 by Qt Multimedia)."""

from __future__ import annotations

import math
import os
import struct
import tempfile
import unittest
from pathlib import Path

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, SpectrumData  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui import video  # noqa: E402
from yispm.gui.curve_tools import FindPeaksDialog, FourierDialog  # noqa: E402
from yispm.gui.image_style import ContourLook, ImageDrawStyle  # noqa: E402
from yispm.io import load_file  # noqa: E402
from yispm.processing import contours as ct  # noqa: E402
from yispm.processing import fourier_transform, spread, window_function  # noqa: E402
from yispm.processing import spectral_maps as sm  # noqa: E402

from . import synthetic_files as sf  # noqa: E402


class ContourTests(unittest.TestCase):
    def test_contour_lines_of_a_cone(self):
        n = 101
        rows, cols = np.indices((n, n), dtype=float)
        z = np.hypot(rows - 50, cols - 50)
        segments = ct.contour_segments(z, 20.0)
        self.assertAlmostEqual(ct.segment_length(segments) / (2 * math.pi * 20), 1.0, delta=0.002)
        lines = ct.contour_lines(z, 20.0)                     # (pixels exactly on the level: no branching)
        self.assertEqual(len(lines), 1)
        self.assertTrue(np.allclose(lines[0][0], lines[0][-1]))  # closed
        self.assertLess(np.max(np.abs(np.hypot(lines[0][:, 0] - 50, lines[0][:, 1] - 50) - 20)), 0.01)
        z[40:60, :5] = np.nan                                 # (cells with a missing value left out)
        self.assertGreater(len(ct.contour_segments(z, 20.0)), 0)
        self.assertEqual(len(ct.contour_levels(z, "count", 3)), 3)
        self.assertEqual(ct.contour_levels(z, "step", start=0.0, step=25.0), [0.0, 25.0, 50.0])
        self.assertEqual(ct.contour_levels(z, "list", given=[5.0, 1.0]), [1.0, 5.0])
        self.assertEqual(len(ct.contour_segments(np.zeros((5, 5)), 1.0)), 0)

    def test_saddle_and_crossings(self):
        z = np.array([[1.0, 0.0], [0.0, 1.0]])               # a saddle: decided by the centre (0.5)
        self.assertEqual(len(ct.contour_segments(z, 0.4)), 2)
        self.assertEqual(len(ct.contour_segments(z, 0.6)), 2)
        x = np.linspace(0, 4 * np.pi, 400)
        crossings = ct.level_crossings(x, np.sin(x), 0.5)
        self.assertEqual([c[1] for c in crossings], [1, -1, 1, -1])
        self.assertAlmostEqual(crossings[0][0], math.asin(0.5), places=3)
        self.assertAlmostEqual(crossings[0][2], math.cos(math.asin(0.5)), places=2)  # the slope there

    def test_isosurface_of_a_sphere(self):
        m = 40
        g = np.indices((m, m, m), dtype=float)
        distance = np.sqrt(((g - 20) ** 2).sum(axis=0))
        vertices, faces = ct.isosurface(distance, 12.0)
        self.assertLess(np.max(np.abs(np.linalg.norm(vertices - 20, axis=1) - 12)), 0.05)
        p = vertices[faces]
        area = 0.5 * np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum()
        self.assertAlmostEqual(area / (4 * math.pi * 144), 1.0, delta=0.01)
        normals = ct.face_normals(vertices, faces)          # every triangle turned the same way
        self.assertTrue(np.all(np.sum(normals * (p.mean(axis=1) - 20), axis=1) < 0))

    def test_circle_cut(self):
        rows, cols, step = 201, 101, (0.2, 0.1)              # (rectangular pixels)
        r, c = np.indices((rows, cols), dtype=float)
        x, y = (c - 50) * step[1], -(r - 100) * step[0]
        image = np.cos(3 * np.arctan2(y, x))
        angles, mean, spread_, number = sm.circle_cut(image, [(100.0, 50.0)], step, 3.0)
        self.assertLess(np.max(np.abs(mean - np.cos(3 * np.radians(angles)))), 0.01)  # 0° along +X, CCW
        angles, mean, _s, number = sm.circle_cut(image, [(5.0, 5.0)], step, 3.0, count=72)
        self.assertTrue(np.isnan(mean).any())                # (outside the map: left out)
        cube = np.stack([image, 2 * image], axis=2)
        _a, profiles = sm.circle_stack(cube, [(100.0, 50.0)], step, 3.0, count=60)
        self.assertEqual(profiles.shape, (60, 2))
        self.assertTrue(np.allclose(profiles[:, 1], 2 * profiles[:, 0]))


class SpreadAndFourierTests(unittest.TestCase):
    def test_spread(self):
        stack = np.array([[1.0, 2.0], [3.0, np.nan], [5.0, 4.0]])
        standard, error, count = spread(stack)
        self.assertTrue(np.allclose(standard, [2.0, math.sqrt(2)]))
        self.assertTrue(np.allclose(error, [2.0 / math.sqrt(3), 1.0]))
        self.assertEqual(list(count), [3, 2])

    def test_windows_keep_amplitudes(self):
        x = np.linspace(0, 10, 1001)
        y = 3.0 + 2.0 * np.sin(2 * np.pi * x / 0.5 + 0.7)
        for name in ("none", "hann", "hamming", "tukey", "blackman", "blackman_harris", "flattop"):
            for padding in (1, 4):
                transform = fourier_transform(x, y, name, "mean", padding)
                amplitude = np.abs(transform.spectrum)
                self.assertAlmostEqual(float(amplitude.max()), 2.0, delta=0.01, msg=(name, padding))
                self.assertAlmostEqual(float(np.sum(transform.psd) * (transform.k[1] - transform.k[0])), 2.0,
                                       delta=0.02, msg=(name, padding))  # (the mean square of the sine)
        x2 = np.linspace(0, 10, 1000)
        off = fourier_transform(x2, 2 * np.sin(2 * np.pi * x2 / 0.537), "flattop")  # between two k steps
        self.assertAlmostEqual(float(np.abs(off.spectrum).max()), 2.0, delta=0.01)
        self.assertEqual(window_function("tukey", 5, 0.0).tolist(), [1.0] * 5)
        line = fourier_transform(x, 5 * x, "none", "line")
        self.assertLess(float(np.abs(line.spectrum).max()), 1e-9)  # (a straight line removed)


class _Main(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.main = main_module.MainWindow()
        self.main.resize(1300, 800)
        self.main.show()
        APP.processEvents()
        for group in ("find_peaks", "curves/fourier", "video", "isosurface"):  # (the next tests: as at first)
            self.addCleanup(self.main.settings.remove, group)

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()
        self.tmp.cleanup()

    def add(self, dataset):
        window = self.main.add_data_window(dataset)
        APP.processEvents()
        return window.widget()


class WindowTests(_Main):
    def test_contour_lines_on_a_map(self):
        main = self.main
        widget = self.add(load_file(sf.write_nanonis_sxm(self.dir / "a.sxm"))[0])
        plot = main.active_map()
        self.assertIn(main.act_contours, [a for bar in main.image_rows.rows for a in bar.actions()])
        self.assertTrue(main.act_contours.isEnabled())
        before = plot.map_image(scale_bar=True)
        style = plot.draw_style()
        style.contours = ContourLook(show=True, count=3, colour=(255, 0, 0), width=2.0)
        plot.set_draw_style(style)
        self.assertEqual(len(plot.contour_lines()), 3)
        self.assertNotEqual(plot.map_image(scale_bar=True), before)  # (drawn in the copies)
        kept = ImageDrawStyle.from_dict(plot.draw_style().to_dict())  # (kept with the window: sessions)
        self.assertEqual((kept.contours.show, kept.contours.count, kept.contours.colour), (True, 3, (255, 0, 0)))
        state = widget.view_state()
        self.assertTrue(state["map"]["draw_style"]["contours"]["show"])

        def cancel(dialog):  # (the dialog's changes shown, then Cancel: as before)
            dialog.spin_count.setValue(7)
            self.assertEqual(len(plot.contour_lines()), 7)
            dialog.reject()
            return QtWidgets.QDialog.DialogCode.Rejected

        original = main_module.ContourLinesDialog.exec
        main_module.ContourLinesDialog.exec = cancel
        try:
            self.assertFalse(main.contour_lines_dialog())
        finally:
            main_module.ContourLinesDialog.exec = original
        self.assertEqual(len(plot.contour_lines()), 3)

    def test_level_crossings_in_find_peaks(self):
        x = np.linspace(-1.0, 1.0, 201)
        dataset = SpectrumData(name="sine.dat", source_path=self.dir / "sine.dat", source_format="test",
                               channels=[Channel(name="Current", unit="A", data=1e-12 * np.sin(2 * np.pi * x))],
                               x=Axis(name="Bias", unit="V", values=x))
        widget = self.add(dataset)
        dialog = FindPeaksDialog(widget, widget.plot, self.main, store=self.main.settings)
        self.addCleanup(dialog.deleteLater)
        dialog.combo_kind.setCurrentIndex(dialog.combo_kind.findData("crossings"))
        dialog.edit_level.setText("0.5")                    # (pA: the unit shown)
        dialog.compute()
        self.assertEqual(len(dialog.crossings), 4)
        self.assertEqual(dialog.table.columnCount(), 4)
        self.assertEqual(dialog.table.item(0, 2).text(), "rising")
        self.assertIn("Level crossings of", dialog.text())
        dialog.done(0)
        self.assertEqual(self.main.settings.value("find_peaks/kind"), "crossings")

    def test_fourier_dialog_options(self):
        x = np.linspace(0, 10, 1001)
        dataset = SpectrumData(name="sine.dat", source_path=self.dir / "s.dat", source_format="test",
                               channels=[Channel(name="Current", unit="A", data=1e-12 * (3 + 2 * np.sin(4 * np.pi * x))),
                                         Channel(name="Other", unit="A", data=1e-12 * np.cos(4 * np.pi * x))],
                               x=Axis(name="Bias", unit="V", values=x))
        widget = self.main.open_window_with_state(dataset, {"shown": [True, True]}).widget()
        APP.processEvents()
        dialog = FourierDialog(widget, widget.plot, self.main, store=self.main.settings)
        self.addCleanup(dialog.deleteLater)
        dialog.combo_window.setCurrentIndex(dialog.combo_window.findData("hann"))
        dialog.combo_detrend.setCurrentIndex(dialog.combo_detrend.findData("mean"))
        dialog.combo_component.setCurrentIndex(dialog.combo_component.findData("psd"))
        for key in ("amplitude", "phase"):
            dialog.component_checks[key].setChecked(True)
        dialog.chk_all.setChecked(True)
        made = dialog.dataset()
        self.assertEqual([c.name for c in made.channels],
                         ["Amplitude of Current", "Phase of Current", "Amplitude of Other", "Phase of Other"])
        self.assertEqual(made.channels[1].unit, "rad")
        self.assertAlmostEqual(float(np.max(made.channels[0].data)), 2e-12, delta=2e-14)
        self.assertEqual(made.info["Window"], "Hann")
        dialog.done(0)
        again = FourierDialog(widget, widget.plot, self.main, store=self.main.settings)  # the settings kept
        self.addCleanup(again.deleteLater)
        self.assertEqual(again.combo_window.currentData(), "hann")
        self.assertEqual(again.components(), ("amplitude", "phase"))

    def test_average_spectrum_with_its_spread(self):
        grid = self.add(load_file(sf.write_nanonis_3ds(self.dir / "g.3ds")[0])[0])
        average = self.main.open_average_spectrum().widget()
        spectra, _label, _unit = grid.displayed_spectra()
        measured = spectra[np.isfinite(spectra).any(axis=1)]
        names = [c.name for c in average.dataset.channels]
        self.assertEqual(names[1:], ["Standard deviation", "Standard error"])
        self.assertTrue(np.allclose(average.dataset.channels[1].data, np.std(measured, axis=0, ddof=1),
                                    equal_nan=True))
        line = average.plot.curve_style.lines[0]
        self.assertEqual((line.errors, line.error_curve), ("curve", 1))  # error bars: ± the standard deviation
        self.assertFalse(average.plot.curve_style.lines[1].show)

    def test_circle_cut_and_isosurface_of_a_grid(self):
        main = self.main
        self.add(load_file(sf.write_nanonis_3ds(self.dir / "g.3ds")[0])[0])
        opened = []
        main._open_from_fft = lambda dataset, state: opened.append(dataset)
        dialog = main.radial_average_dialog()
        dialog.combo_mode.setCurrentIndex(dialog.combo_mode.findData("circle"))
        dialog.spin_radius.setValue(0.4 * dialog.spin_radius.maximum())
        dialog.add_centre(1, 1)
        self.assertIn("points along the circle", dialog.label_fit.text())
        dialog.create_profile()
        self.assertEqual((opened[-1].x.name, opened[-1].x.unit), ("Angle", "°"))
        dialog.create_map()
        self.assertEqual(opened[-1].line_axis.unit, "°")
        dialog.close()
        main._update_advanced_actions()
        self.assertTrue(main.act_isosurface.isEnabled())
        iso = main.isosurface_dialog()
        self.assertIsNotNone(iso)
        iso.update_surface()
        self.assertGreater(len(iso.view.faces), 0)
        self.assertFalse(iso.view.picture(300, 240).isNull())
        iso.close()


class VideoTests(_Main):
    def frames(self, count=6):
        out = []
        for k in range(count):
            image = QtGui.QImage(101, 61, QtGui.QImage.Format.Format_RGB32)
            image.fill(QtGui.QColor("white"))
            painter = QtGui.QPainter(image)
            painter.fillRect(QtCore.QRect(10 * k, 10, 20, 20), QtGui.QColor.fromHsv(40 * k, 220, 230))
            painter.end()
            out.append(image)
        return out

    def test_gif_and_avi_written_here(self):
        frames = self.frames()
        path = video.write_gif(self.dir / "t.gif", frames, 5.0)
        reader = QtGui.QImageReader(str(path))                 # read back by Qt's own reader
        self.assertEqual(reader.imageCount(), len(frames))
        for k in range(len(frames)):
            self.assertTrue(np.array_equal(video._rgb(reader.read()), video._rgb(frames[k])), k)
        self.assertEqual(video.lzw_compress(b""), video.lzw_compress(b""))  # (an empty picture: still valid)
        path = video.write_avi(self.dir / "t.avi", frames, 5.0, quality=90)
        data = path.read_bytes()
        self.assertEqual((data[:4], data[8:12]), (b"RIFF", b"AVI "))
        self.assertEqual(struct.unpack("<I", data[4:8])[0], len(data) - 8)
        first = data.index(b"00dc")
        size = struct.unpack("<I", data[first + 4:first + 8])[0]
        self.assertFalse(QtGui.QImage.fromData(data[first + 8:first + 8 + size], "JPG").isNull())
        self.assertEqual(data.count(b"00dc"), 2 * len(frames))  # (each frame and its index entry)

    def test_mp4_by_qt(self):
        try:
            path = video.write_mp4(self.dir / "t.mp4", self.frames(), 5.0, timeout=30.0)
        except ValueError as exc:
            self.skipTest(f"no MP4 encoder here: {exc}")
        self.assertGreater(path.stat().st_size, 100)

    def test_export_the_maps_of_a_grid(self):
        main = self.main
        grid = self.add(load_file(sf.write_nanonis_3ds(self.dir / "g.3ds")[0])[0])
        main._update_edit_actions()
        self.assertTrue(main.act_export_video.isEnabled())
        dialog = video.ExportVideoDialog(grid, main, store=main.settings)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.count, len(grid.v))
        dialog.combo_format.setCurrentIndex(dialog.combo_format.findData("gif"))
        dialog.spin_width.setValue(120)
        before = grid.slider.value()
        path = dialog.export(self.dir / "maps.gif")
        self.assertEqual(QtGui.QImageReader(str(path)).imageCount(), len(grid.v))
        self.assertEqual(grid.slider.value(), before)          # (the window shows its map again)
        self.assertEqual(main.settings.value("video/format"), "gif")
        curves = self.add(load_file(sf.write_nanonis_dat(self.dir / "s.dat"))[0])
        self.assertIsNone(video.frame_source(curves))           # (no frames: refused)
        main._update_edit_actions()
        self.assertFalse(main.act_export_video.isEnabled())


if __name__ == "__main__":
    unittest.main()
