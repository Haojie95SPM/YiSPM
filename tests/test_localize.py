# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of Localize acquisition — where curves, line and grid spectroscopies were measured, drawn on an image of the
sample — and of the places the readers give for it (frames turned counter-clockwise, WSxM acquisition points and
lines, Createc rotation)."""

from __future__ import annotations

import math
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, GridData, ImageData, SpectrumData  # noqa: E402
from yispm.gui import localize as localize_module  # noqa: E402
from yispm.gui import portable  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.localize import AreaBox, LocalizeDialog, PointMarks, linked_image, short_name  # noqa: E402
from yispm.io import load_file  # noqa: E402
from yispm.io.createc.header import CreatecHeader  # noqa: E402
from yispm.io.createc.spectra import vert_position  # noqa: E402
from yispm.io.wsxm.modern import WSxMHeader, acquisition_point, frame_angle, frame_offset  # noqa: E402
from yispm.processing.grid import point_position, to_sample  # noqa: E402
from yispm.processing.localize import (INSIDE, OUTSIDE, PARTLY, acquired_at, acquisition, best_image,  # noqa: E402
                                        coverage, find_on_images, on_image, site_of)

from . import synthetic_files as sf  # noqa: E402

REAL = Path(__file__).resolve().parent.parent / "Real file examples"
NM = 1e-9


def flush_deletes() -> None:
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def image(x_off=0.0, y_off=0.0, size=10 * NM, angle=0.0, name="scan.sxm", folder=Path("data")) -> ImageData:
    """A 20 × 20 px scan of ``size`` about (``x_off``, ``y_off``)."""
    z = np.add.outer(np.arange(20.0), np.arange(20.0)) * 1e-11
    return ImageData(name=name, source_path=folder / name, source_format="test", x_size=size, y_size=size,
                     x_offset=x_off, y_offset=y_off, angle=angle, channels=[Channel(name="Z", unit="m", data=z)])


def spectrum(position=None, frame_position=None, name="spec.dat", channels=None) -> SpectrumData:
    bias = np.linspace(-1.0, 1.0, 11)
    channels = channels or [Channel(name="Current", unit="A", data=bias * 1e-9)]
    return SpectrumData(name=name, source_path=Path("data") / name, source_format="test",
                        x=Axis(name="Bias", unit="V", values=bias), channels=channels, position=position,
                        frame_position=frame_position)


def line(start, end, count=5, name="line.3ds") -> GridData:
    positions = np.linspace(start, end, count)[None]
    cube = np.random.default_rng(0).normal(size=(1, count, 6))
    return GridData(name=name, source_path=Path("data") / name, source_format="test",
                    channels=[Channel(name="Current", unit="A", data=cube)],
                    sweep=Axis(name="Bias", unit="V", values=np.linspace(-1, 1, 6)),
                    x_size=float(np.hypot(*np.subtract(end, start))), positions=positions)


def grid(size=(4 * NM, 2 * NM), centre=(0.0, 0.0), angle=0.0, rows=4, cols=5, name="grid.3ds") -> GridData:
    cube = np.random.default_rng(1).normal(size=(rows, cols, 6))
    return GridData(name=name, source_path=Path("data") / name, source_format="test",
                    channels=[Channel(name="Current", unit="A", data=cube)],
                    sweep=Axis(name="Bias", unit="V", values=np.linspace(-1, 1, 6)), x_size=size[0], y_size=size[1],
                    x_offset=centre[0], y_offset=centre[1], angle=angle)


class PlacesTests(unittest.TestCase):
    """Where an acquisition is on an image (no windows)."""

    def test_a_spectrum_on_images(self):
        acq = acquisition(spectrum(position=(2 * NM, -1 * NM)))
        self.assertEqual((acq.kind, acq.labels), ("points", ["spec.dat"]))
        np.testing.assert_allclose(on_image(acq, image()), [(0.7, 0.4)])      # from the image's left and bottom
        self.assertEqual(coverage(acq, on_image(acq, image())), INSIDE)
        self.assertEqual(coverage(acq, on_image(acq, image(x_off=50 * NM))), OUTSIDE)
        # A scan turned by 90° (counter-clockwise): its X axis points up the sample
        np.testing.assert_allclose(on_image(acquisition(spectrum(position=(0.0, 2 * NM))), image(angle=90.0)),
                                   [(0.7, 0.5)], atol=1e-12)
        self.assertIn("x = 2 nm, y = -1 nm", acq.describe())
        self.assertIsNone(acquisition(spectrum()))                            # the file says nowhere

    def test_a_place_from_the_centre_of_the_scan_frame(self):
        """WSxM curves: from the centre of the frame they were measured in — placed from the image's centre,
        wherever the image is."""
        acq = acquisition(spectrum(frame_position=(1 * NM, 2 * NM)))
        self.assertTrue(acq.relative)
        for scan in (image(), image(x_off=300 * NM, angle=30.0)):
            np.testing.assert_allclose(on_image(acq, scan), [(0.6, 0.7)])
        self.assertIn("centre of the scan frame", acq.describe())

    def test_curves_measured_at_several_places(self):
        channels = [Channel(name="[0, 0]", unit="A", data=np.zeros(11), position=(1 * NM, 1 * NM)),
                    Channel(name="[0, 0]", unit="A", data=np.ones(11), direction="backward", position=(1 * NM, 1 * NM)),
                    Channel(name="[2, 3]", unit="A", data=np.ones(11), position=(-2 * NM, 0.0)),
                    Channel(name="merged", unit="A", data=np.ones(11), meta={"Source file": "C:/d/PS_00006.dat"})]
        acq = acquisition(spectrum(position=(4 * NM, 4 * NM), channels=channels))
        self.assertEqual(acq.places, [(1 * NM, 1 * NM), (-2 * NM, 0.0), (4 * NM, 4 * NM)])  # one per place
        self.assertEqual(acq.labels, ["[0, 0]", "[2, 3]", "PS_00006.dat"])
        self.assertEqual(acq.describe(), "3 points")

    def test_a_line(self):
        acq = acquisition(line((-2 * NM, 0.0), (2 * NM, 1 * NM)))
        self.assertEqual(acq.kind, "line")
        np.testing.assert_allclose(on_image(acq, image()), [(0.3, 0.5), (0.7, 0.6)])
        self.assertEqual(coverage(acq, on_image(acq, image())), INSIDE)
        self.assertEqual(coverage(acq, on_image(acq, image(x_off=6 * NM))), PARTLY)  # one end off the image
        self.assertIn("long", acq.describe())
        frame_only = line((0.0, 0.0), (1 * NM, 0.0))
        frame_only.positions, frame_only.x_size, frame_only.angle = None, 4 * NM, 90.0
        np.testing.assert_allclose(acquisition(frame_only).places, [(0.0, -2 * NM), (0.0, 2 * NM)], atol=1e-20)

    def test_a_turned_grid(self):
        g = grid(centre=(1 * NM, 0.0), angle=30.0)
        acq = acquisition(g)
        self.assertEqual(acq.kind, "grid")
        a = math.radians(30.0)
        for (fx, fy), place in zip(((0, 0), (1, 0), (1, 1), (0, 1)), acq.places):   # counter-clockwise from bottom left
            u, v = (fx - 0.5) * 4 * NM, (fy - 0.5) * 2 * NM
            np.testing.assert_allclose(place, (1 * NM + u * math.cos(a) - v * math.sin(a),
                                               u * math.sin(a) + v * math.cos(a)), atol=1e-20)
        self.assertEqual(coverage(acq, on_image(acq, image())), INSIDE)
        self.assertEqual(coverage(acq, on_image(acq, image(x_off=7 * NM))), PARTLY)
        self.assertIn("turned by 30°", acq.describe())
        np.testing.assert_allclose(point_position(g, 0, 0), to_sample((4 * NM, 2 * NM, 1 * NM, 0.0, 30.0), 0.1, 0.875))
        self.assertIsNone(acquisition(grid(size=(0.0, 0.0))))                 # no frame

    def test_the_image_to_draw_on(self):
        acq = acquisition(spectrum(position=(1 * NM, 1 * NM)))
        images = [image(size=40 * NM, name="large.sxm"), image(name="small.sxm"), image(x_off=90 * NM, name="far.sxm"),
                  image(size=20 * NM, name="near.dat", folder=Path("spectra"))]
        self.assertEqual(best_image(acq, images), 1)                           # the finest view
        self.assertEqual(best_image(acq, images, folder=Path("spectra")), 3)   # from the spectrum's folder
        self.assertEqual(best_image(acq, images, prefer="large.sxm"), 0)       # the one its file names
        self.assertIsNone(best_image(acq, images[2:3]))
        not_a_scan = image()
        not_a_scan.axes = [Axis(name="Distance", unit="m", values=np.arange(20.0)),
                           Axis(name="Bias", unit="V", values=np.arange(20.0))]
        self.assertIsNone(on_image(acq, not_a_scan))


class ReaderTests(unittest.TestCase):
    """The places the readers give: angles counter-clockwise, WSxM acquisition points, Createc rotation."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_nanonis_scan_angle_is_clockwise(self):
        path = sf.write_nanonis_sxm(self.dir / "scan.sxm")
        path.write_bytes(path.read_bytes().replace(b"0.000E+0\n:SCAN_DIR", b"3.000E+1\n:SCAN_DIR"))
        self.assertAlmostEqual(load_file(path)[0].angle, -30.0)

    def test_wsxm_header_places(self):
        def header(text: str) -> WSxMHeader:
            return WSxMHeader(("WSxM file copyright UAM\r\nFZ curve file\r\n" + text + "[Header end]\r\n").encode())
        h = header("[Control]\r\n    Acquisition point: (-46.6994 nm, -88.6974 nm)\r\n"
                   "[Lithography]\r\n    Acquisition point: (60.800600, 18.802600)\r\n")
        np.testing.assert_allclose(acquisition_point(h), (-46.6994e-9, -88.6974e-9))
        self.assertIsNone(acquisition_point(header("[Control]\r\n    Acquisition point: (1.75, 2.9)\r\n")))
        converted = header("[Control]\r\n    Angle: 29.2\r\n[Miscellaneous]\r\n    Comments: Converted\\n:SCAN_OFFSET:"
                           "      -2.855883E-7         2.412451E-7\\n:SCAN_ANGLE:\\n\r\n")
        np.testing.assert_allclose(frame_offset(converted), (-2.855883e-7, 2.412451e-7))  # from the Nanonis header
        self.assertAlmostEqual(frame_angle(converted), -29.2)                            # clockwise in WSxM
        self.assertEqual(frame_offset(header("[Control]\r\n    X Offset: 5 nm\r\n    Y Offset: -2 nm\r\n")),
                         (5e-9, -2e-9))

    def test_createc_places(self):
        """Createc's Y grows down the image and its scan offset is the middle of the image's top edge."""
        def header(rotation: float) -> CreatecHeader:
            text = (f"[ParVERT32]\r\nRotation / Rotation={rotation}\r\nOffsetX[nm]=10\r\nOffsetY[nm]=5\r\n"
                    "Num.X / Num.X=4\r\nNum.Y / Num.Y=4\r\nLength x[A]=40\r\nLength y[A]=40\r\n")
            return CreatecHeader(text.encode("cp1252") + b" " * 100 + b"DATA")
        np.testing.assert_allclose(vert_position(header(0.0), 11 * NM, 7 * NM), (11 * NM, -7 * NM))  # Y up here
        np.testing.assert_allclose(header(0.0).frame_centre_m(), (10 * NM, -7 * NM))  # 2 nm below the offset
        # A turned scan (taken clockwise as shown): its places turn about the offset with it
        np.testing.assert_allclose(vert_position(header(90.0), 11 * NM, 5 * NM), (10 * NM, -6 * NM), atol=1e-20)
        np.testing.assert_allclose(header(90.0).frame_centre_m(), (8 * NM, -5 * NM), atol=1e-20)
        self.assertEqual(header(90.0).scan_angle(), -90.0)

    @unittest.skipUnless((REAL / "CreaTec").exists(), "real Createc files not available")
    def test_createc_spectrum_on_its_aborted_image(self):
        """A spectrum taken after an image stopped after its first 9 lines: on those lines, at the top."""
        scan = load_file(REAL / "CreaTec" / "A260823.204712.dat")[0]
        spec = load_file(REAL / "CreaTec" / "A260823.204832.VERT")[0]
        ((fx, fy),) = on_image(acquisition(spec), scan)
        self.assertTrue(0.0 < fx < 1.0)
        self.assertTrue(1 - 8 / 64 < fy < 1.0)                                 # on the lines scanned (top)
        scanned = np.isfinite(scan.channels[0].data).all(axis=1)
        self.assertEqual(int(np.flatnonzero(scanned)[-1]), 7)                  # (rows 0 … 7 whole: the top ones)

    @unittest.skipUnless((REAL / "Nanonis").exists(), "real Nanonis files not available")
    def test_wsxm_line_where_nanonis_measured_it(self):
        """A line saved both by Nanonis (tip positions recorded) and by WSxM (.gsi: extents and a rounded angle)."""
        nanonis = load_file(REAL / "Nanonis" / "LS_1T-TaSSe_240430_2.1K_005.3ds")[0]
        wsxm = load_file(REAL / "Nanonis" / "Extracted Files" / "LS_1T-TaSSe_240430_2.1K_005_001.gsi")[0]
        np.testing.assert_allclose(wsxm.positions, nanonis.positions, atol=0.01 * NM)
        self.assertAlmostEqual(nanonis.angle, 19.55, places=2)                 # Nanonis' −19.55° is clockwise
        converted = load_file(REAL / "Nanonis" / "Extracted Files" / "1T-TaSSe_240430_340mK_120_001.stp")[0]
        scan = load_file(REAL / "Nanonis" / "1T-TaSSe_240430_340mK_120.sxm")[0]
        self.assertEqual((converted.x_offset, converted.y_offset), (scan.x_offset, scan.y_offset))

    @unittest.skipUnless((REAL / "WSxM").exists(), "real WSxM files not available")
    def test_wsxm_curves_measured_on_their_image(self):
        folder = REAL / "WSxM" / "220606 Pb_Gr_SiC(000-1)_PtTip_5K"
        scan, curve = load_file(folder / "Pb_Gr_SiC(000-1)__9203_Freq. Shift.f.curves")
        np.testing.assert_allclose(curve.frame_position, (3.44555 * NM, 95.9025 * NM))
        np.testing.assert_allclose(curve.position, (scan.x_offset + 3.44555 * NM, scan.y_offset + 95.9025 * NM))
        alone = load_file(folder / "Pb_Gr_SiC(000-1)__9202_Current.fz.cur")[0]    # the same place, only relative
        np.testing.assert_allclose(alone.frame_position, curve.frame_position)
        self.assertIsNone(alone.position)

    @unittest.skipUnless((REAL / "WSxM session files").exists(), "real WSxM sessions not available")
    def test_wsxm_line_on_its_scan(self):
        files = REAL / "WSxM session files" / "Set 1" / "Raw Data_files"
        line_data = load_file(files / "LS_FeSeTe_BLG_SiC(0001)_240515a_001.gsi")[0]
        scan = load_file(files / "FeSeTe_BLG_SiC(0001)_240515a_4 Image Z (m).2K_0063.stp")[0]
        acq = acquisition(line_data)
        self.assertEqual(coverage(acq, on_image(acq, scan)), INSIDE)


class WindowTests(unittest.TestCase):
    """Process ▸ Localize Acquisition in the main window."""

    def setUp(self):
        self.main = main_module.MainWindow()
        self.main.resize(1500, 950)
        self.main.show()
        APP.processEvents()
        self._exec = LocalizeDialog.exec
        self.messages = []
        self._information, self._warning = QtWidgets.QMessageBox.information, QtWidgets.QMessageBox.warning
        QtWidgets.QMessageBox.information = lambda *args: self.messages.append(args[2])
        QtWidgets.QMessageBox.warning = lambda *args: self.messages.append(args[2])

    def tearDown(self):
        LocalizeDialog.exec = self._exec
        QtWidgets.QMessageBox.information, QtWidgets.QMessageBox.warning = self._information, self._warning
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        flush_deletes()

    def open(self, dataset):
        window = self.main.add_data_window(dataset)
        APP.processEvents()
        return window.widget()

    def localize(self, source, choose=None) -> bool:
        """Localize ``source`` (the dialog's choice, or ``choose(dialog)``, accepted)."""
        def run(dialog):
            self.dialog_seen = dialog
            if choose is not None:
                choose(dialog)
            return QtWidgets.QDialog.DialogCode.Accepted
        LocalizeDialog.exec = run
        self.main.mdi.setActiveSubWindow(source.parentWidget())
        APP.processEvents()
        return self.main.localize_acquisition()

    def test_crosses_of_a_spectrum(self):
        main = self.main
        scan = self.open(image())
        other = self.open(image(x_off=90 * NM, name="far.sxm"))
        curves = self.open(spectrum(position=(2 * NM, -1 * NM)))
        self.assertTrue(main.act_localize.isEnabled())
        self.assertIn(main.act_localize, main.curve_toolbar.actions())
        self.assertTrue(self.localize(curves))
        dialog = self.dialog_seen
        self.assertIs(dialog.chosen(), scan)                                  # the image that shows it
        self.assertEqual(dialog.states, [INSIDE, OUTSIDE])
        self.assertFalse(dialog.list.item(1).flags() & QtCore.Qt.ItemFlag.ItemIsEnabled)  # elsewhere: not chosen
        (localization,) = main.localizations.on(scan)
        self.assertIsInstance(localization.marks, PointMarks)
        point = localization.marks.points[0]
        self.assertAlmostEqual(point.x(), 7 * NM)                             # axis units of the image
        self.assertAlmostEqual(point.y(), 4 * NM)
        self.assertIs(main.active_data_window(), scan)                        # shown
        self.assertEqual(main.localizations.on(other), [])
        self.localize(curves)                                                  # again: in place, not twice
        self.assertEqual(len(main.localizations.on(scan)), 1)
        curves.parentWidget().close()                                          # its window closes: the crosses go
        flush_deletes()
        APP.processEvents()
        self.assertEqual(main.localizations.on(scan), [])

    def test_curves_of_grid_points(self):
        main = self.main
        g = grid(size=(10 * NM, 10 * NM), rows=10, cols=10)
        g.positions = np.stack(np.meshgrid(np.arange(10) * NM, np.arange(10)[::-1] * NM), axis=-1) - 4.5 * NM
        grid_window = self.open(g)
        scan = self.open(image())
        curves = self.open(grid_window.points_dataset([(0, 0), (5, 2)]))
        self.assertEqual([c.position for c in curves.dataset.channels],
                         [tuple(g.positions[0, 0]), tuple(g.positions[5, 2])])
        self.assertTrue(self.localize(curves, choose=lambda d: d.list.setCurrentRow(0)))
        marks = main.localizations.on(scan)[0].marks
        np.testing.assert_allclose([(p.x(), p.y()) for p in marks.points], [(0.5 * NM, 9.5 * NM), (2.5 * NM, 4.5 * NM)])
        self.assertEqual([label.toPlainText() for label in marks.labels], ["[0, 0]", "[5, 2]"])

    def test_box_of_a_grid(self):
        main = self.main
        scan = self.open(image())
        grid_window = self.open(grid(centre=(1 * NM, 0.0), angle=30.0))
        self.assertTrue(main.act_localize.isEnabled())
        self.assertIn(main.act_localize, [a for bar in main.image_rows.rows for a in bar.actions()])
        self.assertTrue(self.localize(grid_window))
        localization = main.localizations.on(scan)[0]
        box = localization.marks
        self.assertIsInstance(box, AreaBox)
        state = box.state
        np.testing.assert_allclose((state.cx, state.cy, state.width, state.height, state.angle),
                                   (6 * NM, 5 * NM, 4 * NM, 2 * NM, 30.0), atol=1e-18)
        manager = main.localizations
        start = state.at(0.5, 0.0)                                             # its right edge, moved 1 nm right
        manager.drag((localize_module.Hit(localization, "edge"), start, state), start + QtCore.QPointF(1 * NM, 0))
        self.assertAlmostEqual(box.state.cx, 7 * NM)
        before = box.state
        corner = before.corners()[2]                                           # top right corner, out by (1, 0.5) nm
        manager.drag((localize_module.Hit(localization, "corner", 2), corner, before),
                     before.at(0.5 + 0.25, 0.5 + 0.25))
        np.testing.assert_allclose((box.state.width, box.state.height), (5 * NM, 2.5 * NM))
        np.testing.assert_allclose([box.state.corners()[0].x(), box.state.corners()[0].y()],  # the opposite corner
                                   [before.corners()[0].x(), before.corners()[0].y()], atol=1e-18)  # stays
        before = box.state
        handle = before.rotate_handle()
        centre = QtCore.QPointF(before.cx, before.cy)
        turned = centre + QtCore.QPointF(-(handle - centre).y(), (handle - centre).x())  # a quarter turn on
        manager.drag((localize_module.Hit(localization, "rotate"), handle, before), turned)
        self.assertAlmostEqual(box.state.angle, 120.0)
        menu = manager.menu(localize_module.Hit(localization, "edge"))
        self.assertEqual([a.text() for a in menu.actions()], ["Back to where the grid was measured",
                                                              "Show the measured points (20)", "Remove the box"])
        menu.actions()[0].trigger()                                            # back
        self.assertAlmostEqual(box.state.angle, 30.0)
        self.assertIn("4 nm × 2 nm", manager.box_text(localization))
        menu.actions()[2].trigger()                                            # removed
        self.assertEqual(main.localizations.on(scan), [])

    def test_mouse_on_the_box(self):
        """The mouse: the box's edge drags it (the image does not move); inside the box the mouse is the image's."""
        main = self.main
        scan = self.open(image())
        grid_window = self.open(grid(size=(4 * NM, 4 * NM)))
        self.localize(grid_window)
        box = main.localizations.on(scan)[0].marks
        plot = scan.plot
        view = plot.plot.vb.viewRange()
        manager = main.localizations

        def screen(point):
            return manager.screen_point(plot, point)

        def send(kind, position, buttons):
            button = QtCore.Qt.MouseButton.NoButton if kind == QtCore.QEvent.Type.MouseMove \
                else QtCore.Qt.MouseButton.LeftButton
            QtWidgets.QApplication.sendEvent(plot.viewport(), QtGui.QMouseEvent(
                kind, position, plot.viewport().mapToGlobal(position.toPoint()).toPointF(), button, buttons,
                QtCore.Qt.KeyboardModifier.NoModifier))
            APP.processEvents()
        def image_x(position):  # (the window's size sets how far 20 pixels go on the image)
            return plot.plot.vb.mapSceneToView(plot.mapToScene(position.toPoint())).x()
        left, none = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.NoButton
        edge = screen(box.state.at(-0.5, 0.0))
        self.assertEqual(manager.hit(plot, edge).part, "edge")
        self.assertIsNone(manager.hit(plot, screen(QtCore.QPointF(box.state.cx, box.state.cy))))  # inside: the image's
        start, end = box.state.cx, edge + QtCore.QPointF(20, 0)
        send(QtCore.QEvent.Type.MouseButtonPress, edge, left)
        send(QtCore.QEvent.Type.MouseMove, end, left)
        send(QtCore.QEvent.Type.MouseButtonRelease, end, none)
        self.assertGreater(box.state.cx, start)                                # moved right, with the mouse
        self.assertAlmostEqual(box.state.cx - start, image_x(end) - image_x(edge), delta=0.1 * NM)
        np.testing.assert_allclose(plot.plot.vb.viewRange(), view)             # the image did not
        self.assertEqual(manager.hit(plot, screen(box.state.corners()[1])).part, "corner")
        self.assertEqual(manager.hit(plot, screen(box.state.rotate_handle())).part, "rotate")

    def test_line_as_a_profile(self):
        main = self.main
        scan = self.open(image())
        line_window = self.open(line((-2 * NM, 0.0), (2 * NM, 2 * NM)))
        self.assertTrue(self.localize(line_window))
        localization = main.localizations.find(line_window, scan)
        profile = localization.profile
        self.assertIn(profile, main.profile_manager.profiles)                 # a profile of the image, to edit
        np.testing.assert_allclose([(p.x(), p.y()) for p in profile.points], [(3 * NM, 5 * NM), (7 * NM, 7 * NM)])
        main.profile_manager.set_points(profile, [QtCore.QPointF(1 * NM, 1 * NM), QtCore.QPointF(2 * NM, 2 * NM)])
        self.localize(line_window)                                             # again: the same profile, in place
        self.assertIs(main.localizations.find(line_window, scan).profile, profile)
        np.testing.assert_allclose([(p.x(), p.y()) for p in profile.points], [(3 * NM, 5 * NM), (7 * NM, 7 * NM)])
        self.assertEqual(len(main.profile_manager.profiles_on(scan)), 1)
        line_window.parentWidget().close()                                     # the profile stays (a profile)
        flush_deletes()
        APP.processEvents()
        self.assertIn(profile, main.profile_manager.profiles)

    def test_dashed_box_and_its_measured_points(self):
        main, manager = self.main, self.main.localizations
        scan = self.open(image())
        g = grid(size=(4 * NM, 2 * NM), rows=4, cols=5)
        g.channels[0].data[0, 4] = np.nan                                      # never measured (a grid stopped early)
        grid_window = self.open(g)
        self.localize(grid_window)
        localization = manager.on(scan)[0]
        box = localization.marks
        light, dark = box.light.opts["pen"], box.dark.opts["pen"]
        self.assertEqual(light.style(), QtCore.Qt.PenStyle.CustomDashLine)    # dashed, not solid
        np.testing.assert_allclose(np.multiply(dark.dashPattern(), dark.widthF()),  # the halo dashes with the line
                                   np.multiply(light.dashPattern(), light.widthF()))
        self.assertFalse(box.dots.isVisible())
        menu = manager.menu(localize_module.Hit(localization, "edge"))
        shown = menu.actions()[1]
        self.assertEqual(shown.text(), "Show the measured points (19)")
        self.assertFalse(shown.isChecked())
        shown.trigger()                                                        # a dot at each point measured
        x, y = box.dots.getData()
        self.assertEqual(len(x), 19)
        self.assertAlmostEqual(x[0], 3.4 * NM)                                 # the top left point of the grid
        self.assertAlmostEqual(y[0], 5.75 * NM)
        state = box.state
        manager.drag((localize_module.Hit(localization, "edge"), state.at(0.5, 0.0), state),
                     state.at(0.5, 0.0) + QtCore.QPointF(1 * NM, 0))           # the box moved: the dots follow
        self.assertAlmostEqual(box.dots.getData()[0][0], 4.4 * NM)
        menu = manager.menu(localize_module.Hit(localization, "edge"))
        self.assertTrue(menu.actions()[1].isChecked())
        self.localize(grid_window)                                             # localized again: still shown
        self.assertTrue(manager.on(scan)[0].marks.points_shown)

    def test_dashed_line_and_its_measured_points(self):
        from yispm.gui import profiles

        main = self.main
        scan = self.open(image())
        line_window = self.open(line((-2 * NM, 0.0), (2 * NM, 2 * NM), count=5))
        self.localize(line_window)
        profile = main.localizations.find(line_window, scan).profile
        self.assertEqual(profile.line.light.opts["pen"].style(), QtCore.Qt.PenStyle.CustomDashLine)
        np.testing.assert_allclose(profile.measured, [0.0, 0.25, 0.5, 0.75, 1.0])
        menu = main.profile_manager.menu(profiles.Hit(profile, "line", 0, profile.points[0]))
        action = next(a for a in menu.actions() if a.text().startswith("Show the measured points"))
        self.assertEqual(action.text(), "Show the measured points (5)")
        action.trigger()
        x, y = profile.line.measured.getData()
        np.testing.assert_allclose(x / NM, [3, 4, 5, 6, 7])                   # along the line, where measured
        np.testing.assert_allclose(y / NM, [5, 5.5, 6, 6.5, 7])
        main.profile_manager.set_points(profile, [QtCore.QPointF(1 * NM, 1 * NM), QtCore.QPointF(5 * NM, 1 * NM)])
        np.testing.assert_allclose(profile.line.measured.getData()[0] / NM, [1, 2, 3, 4, 5])  # it follows the line
        other = main.profile_manager.create(scan, [QtCore.QPointF(0, 0), QtCore.QPointF(2 * NM, 2 * NM)])
        self.assertEqual(other.line.light.opts["pen"].style(), QtCore.Qt.PenStyle.SolidLine)  # other profiles: solid
        menu = main.profile_manager.menu(profiles.Hit(other, "line", 0, other.points[0]))
        self.assertFalse(any(a.text().startswith("Show the measured") for a in menu.actions()))

    def test_spectrum_cut_crossed_on_the_line(self):
        """The spectrum cut of the line's window: an "x" in its cursor's colour where that spectrum was measured, on
        the line drawn on the image and on the curve of the profile along it — following the cursor (user's wish)."""
        from yispm.gui import line_window as lw

        main = self.main
        scan = self.open(image())
        window = self.open(line((-2 * NM, 0.0), (2 * NM, 2 * NM), count=5))  # on the image: (3, 5) → (7, 7) nm
        self.localize(window)
        profile = main.localizations.find(window, scan).profile
        crosses = profile.line.cuts
        graph = profile.window.widget()

        def on_image():
            if not crosses.isVisible():
                return []
            x, y = crosses.getData()
            return [(a / NM, b / NM) for a, b in zip(x, y)]

        def colours(item):
            return [brush.color().getRgb()[:3] for brush in item.data["brush"]]

        def on_graph():
            item = profile.cut_marks
            if item is None or not item.isVisible():
                return []
            return list(zip(*item.getData()))

        blue = lw.POSITION_PEN.color().getRgb()[:3]
        np.testing.assert_allclose(on_image(), [(5, 6)])                       # spectrum 2 of 5: the middle
        self.assertEqual(colours(crosses), [blue])                             # the colour of its cursor
        length = math.hypot(4, 2) * NM
        _name, x, y, _unit = graph.plotted_curves(graph.plot)[0]
        (at, value), = on_graph()                                              # on the profile's curve
        self.assertAlmostEqual(at / length, 0.5, places=6)
        self.assertAlmostEqual(value, float(np.interp(at, x, y)))
        self.assertEqual(colours(profile.cut_marks), [blue])
        window.select(i_pos=4)                                                 # the cursor moved: the crosses follow
        np.testing.assert_allclose(on_image(), [(7, 7)])
        self.assertAlmostEqual(on_graph()[0][0] / length, 1.0, places=6)
        window.set_cut_mode("multi_pos")                                       # several cuts: each in its colour
        np.testing.assert_allclose(on_image(), [(7, 7), (6, 6.5)])
        self.assertEqual(colours(crosses), [lw.cut_colour(0).getRgb()[:3], lw.cut_colour(1).getRgb()[:3]])
        self.assertEqual(len(on_graph()), 2)
        window.set_cut_mode("sweep")                                           # no spectrum cut: no cross
        self.assertEqual((on_image(), on_graph()), ([], []))
        window.set_cut_mode("both")
        window.set_cursors_visible(False)                                      # the cursors hidden: the crosses too
        self.assertEqual((on_image(), on_graph()), ([], []))
        plain = scan.plot.map_image(marks=True)
        window.set_cursors_visible(True)
        np.testing.assert_allclose(on_image(), [(7, 7)])
        self.assertNotEqual(scan.plot.map_image(marks=True), plain)           # Edit ▸ Copy: the cross copied too
        main.profile_manager.set_points(profile, [QtCore.QPointF(1 * NM, 1 * NM), QtCore.QPointF(5 * NM, 1 * NM)])
        np.testing.assert_allclose(on_image(), [(5, 1)])                       # the line edited: on it still
        self.assertAlmostEqual(on_graph()[0][0] / (4 * NM), 1.0, places=6)
        window.parentWidget().close()                                          # the line's window closed: the
        flush_deletes()                                                        # profile stays, without crosses
        APP.processEvents()
        self.assertIn(profile, main.profile_manager.profiles)
        self.assertEqual((on_image(), on_graph()), ([], []))

    def test_copied_without_the_names(self):
        """Edit ▸ Copy...: the crosses, lines and boxes are copied with the image, not the names nor the handles."""
        from yispm.gui import clipboard

        main, manager = self.main, self.main.localizations
        scan = self.open(image())
        self.localize(self.open(spectrum(position=(2 * NM, -1 * NM))), choose=lambda d: d.list.setCurrentRow(0))
        self.localize(self.open(grid(size=(4 * NM, 4 * NM), centre=(-2 * NM, 2 * NM))),
                      choose=lambda d: d.list.setCurrentRow(0))
        line_window = self.open(line((-4 * NM, -4 * NM), (4 * NM, -4 * NM)))
        self.localize(line_window, choose=lambda d: d.list.setCurrentRow(0))
        crosses, box = (loc.marks for loc in manager.on(scan)[:2])
        profile_line = manager.find(line_window, scan).profile.line
        hidden = crosses.labels + [box.label, box.handles, profile_line.label, profile_line.handles]
        with manager.copy_look(scan):                                          # the plot as shown (With Scale)
            self.assertFalse(any(item.isVisible() for item in hidden))
            self.assertTrue(crosses.crosses.isVisible() and box.light.isVisible() and profile_line.light.isVisible())
        self.assertTrue(all(item.isVisible() for item in hidden))              # back on the screen
        plain, marked = scan.plot.map_image(), scan.plot.map_image(marks=True)  # the map alone (Copy)
        self.assertEqual((plain.width(), plain.height()), (marked.width(), marked.height()))

        def pixel(picture, x, y):  # (axis units of the image)
            return picture.pixelColor(min(round(x / (10 * NM) * picture.width()), picture.width() - 1),
                                      min(round((1 - y / (10 * NM)) * picture.height()), picture.height() - 1))

        def drawn(start, end) -> bool:  # somewhere from start to end (a dash, not only gaps)
            return any(pixel(plain, *at) != pixel(marked, *at) for at in np.linspace(start, end, 25))
        self.assertNotEqual(pixel(plain, 7 * NM, 4 * NM), pixel(marked, 7 * NM, 4 * NM))  # the cross
        self.assertTrue(drawn((1 * NM, 5.5 * NM), (1 * NM, 8.5 * NM)))       # the box's left side
        self.assertTrue(drawn((2 * NM, 1 * NM), (8 * NM, 1 * NM)))           # the line
        self.assertEqual(pixel(plain, 8 * NM, 7 * NM), pixel(marked, 8 * NM, 7 * NM))  # elsewhere: the map
        parts, _size, bitmap = scan.plot.vector_map(marks=True)                # Copy Enhanced Metafile: vectors
        self.assertIn(b"stroke-dasharray", parts[0][0])
        self.assertNotEqual(pixel(bitmap, 7 * NM, 4 * NM), pixel(plain, 7 * NM, 4 * NM))
        # The commands themselves: what they would put on the clipboard (the clipboard of Windows may be busy).
        copied, seen = [], []

        def copy_vector(view, window, payload=None, *vector):  # (vector: the map alone — parts, size, bitmap)
            copied.append(vector[2] if vector else None)
            seen.append(any(item.isVisible() for item in hidden))
            return "SVG"
        commands = (clipboard.copy_image, clipboard.copy_vector)
        clipboard.copy_image = lambda picture, payload=None: copied.append(picture)
        clipboard.copy_vector = copy_vector
        main.mdi.setActiveSubWindow(scan.parentWidget())
        APP.processEvents()
        try:
            for mode in ("map", "scale", "vector", "vector_scale"):
                with self.subTest(mode=mode):
                    main.copy_active(mode)
        finally:
            clipboard.copy_image, clipboard.copy_vector = commands
        self.assertEqual(self.messages, [])                                    # (no "Could not copy")
        if main.active_data_window() is scan:  # (no active window on some offscreen platforms)
            self.assertEqual(len(copied), 4)
            self.assertNotEqual(pixel(copied[0], 7 * NM, 4 * NM), pixel(plain, 7 * NM, 4 * NM))  # Copy: the cross
            self.assertNotEqual(pixel(copied[2], 7 * NM, 4 * NM), pixel(plain, 7 * NM, 4 * NM))  # Copy EMF: it too
            self.assertEqual(seen, [True, False])  # With Scale: no names, no handles (the map alone: not drawn)
        self.assertTrue(all(item.isVisible() for item in hidden))

    def test_delete_key(self):
        """Delete on the image: the localization under the mouse, else the one drawn or clicked last; a line's
        profile goes with it (its window closes)."""
        from PySide6 import QtTest
        main = self.main
        manager = main.localizations
        scan = self.open(image())
        first = self.open(spectrum(position=(2 * NM, -1 * NM), name="first.dat"))
        grid_window = self.open(grid(size=(2 * NM, 2 * NM), centre=(-3 * NM, 3 * NM)))
        second = self.open(spectrum(position=(-2 * NM, -2 * NM), name="second.dat"))
        for source in (first, grid_window, second):
            self.localize(source, choose=lambda d: d.list.setCurrentRow(0))
        self.assertEqual([loc.name for loc in manager.on(scan)], ["first.dat", "grid.3ds", "second.dat"])
        away = QtCore.QPointF(-50, -50)                                          # (the mouse off the image)
        self.assertEqual(manager.delete(scan, away).name, "second.dat")          # the one drawn last
        cross = manager.screen_point(scan.plot, manager.on(scan)[0].marks.points[0])
        self.assertEqual(manager.delete(scan, cross).name, "first.dat")          # the one under the mouse
        self.localize(first, choose=lambda d: d.list.setCurrentRow(0))
        box = manager.find(grid_window, scan).marks
        manager.touch(scan.plot, manager.screen_point(scan.plot, box.state.corners()[0]))  # a click on the box
        self.assertEqual(manager.delete(scan, away).name, "grid.3ds")            # the one clicked last
        self.assertEqual([loc.name for loc in manager.on(scan)], ["first.dat"])
        # The key itself, on the active image
        main.mdi.setActiveSubWindow(scan.parentWidget())
        scan.plot.setFocus()
        APP.processEvents()
        QtTest.QTest.keyClick(scan.plot, QtCore.Qt.Key.Key_Delete)
        APP.processEvents()
        if manager.on(scan):  # (no active window for the key on some offscreen platforms)
            main._delete_key.activated.emit()
        self.assertEqual(manager.on(scan), [])
        self.assertIsNone(manager.delete(scan, away))                             # nothing left
        self.localize(second, choose=lambda d: d.list.setCurrentRow(0))
        menu = manager.menu(localize_module.Hit(manager.on(scan)[0], "cross"))
        self.assertEqual(menu.actions()[0].shortcut(), portable.delete_keys()[0])  # shown (macOS: ⌫, Backspace)
        line_window = self.open(line((-2 * NM, 0.0), (2 * NM, 2 * NM)))
        self.localize(line_window, choose=lambda d: d.list.setCurrentRow(0))
        profile = manager.find(line_window, scan).profile
        on_line = manager.screen_point(scan.plot, (profile.points[0] + profile.points[1]) / 2)
        self.assertEqual(manager.delete(scan, on_line).kind, "line")             # its profile under the mouse
        flush_deletes()
        APP.processEvents()
        self.assertNotIn(profile, main.profile_manager.profiles)                 # gone, with its window
        self.assertEqual([loc.name for loc in manager.on(scan)], ["second.dat"])

    def test_nothing_to_localize(self):
        main = self.main
        curves = self.open(spectrum())
        self.assertFalse(self.localize(curves))
        self.assertIn("does not say where it was measured", self.messages[-1])
        self.assertTrue(main.act_localize.isEnabled())
        curves = self.open(spectrum(position=(0.0, 0.0)))
        self.assertFalse(self.localize(curves))                                # no image open
        self.assertIn("Open an image", self.messages[-1])
        scan = self.open(image())
        self.assertFalse(main.act_localize.isEnabled())                        # an image: nothing to localize
        far = self.open(spectrum(position=(90 * NM, 0.0)))
        self.assertFalse(self.localize(far))                                   # no image shows it: OK disabled
        self.assertIsNone(self.dialog_seen.chosen())
        self.assertFalse(self.dialog_seen.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).isEnabled())
        self.assertEqual(main.localizations.on(scan), [])


class FirstCurveTests(unittest.TestCase):
    """A window of curves opens on the dI/dV signal when there is one, else on its first channel."""

    def shown(self, *channels) -> list[str]:
        from yispm.gui.data_windows import SpectrumWindow
        window = SpectrumWindow(spectrum(channels=list(channels)))
        try:
            return [c.label for c in window.shown_channels()]
        finally:
            window.deleteLater()
            flush_deletes()

    def test_didv_first(self):
        ramp = np.linspace(-1.0, 1.0, 11)
        current = Channel(name="Current", unit="A", data=ramp * 1e-9)
        self.assertEqual(self.shown(current, Channel(name="Lock-in X", unit="V", data=ramp ** 2)),
                         ["Lock-in X"])                                          # Createc .VERT
        self.assertEqual(self.shown(current, Channel(name="Current", unit="A", data=ramp * 2e-9, direction="backward"),
                                    Channel(name="LI Demod 1 X", unit="A", data=ramp ** 2 * 1e-12),
                                    Channel(name="LI Demod 1 X", unit="A", data=ramp ** 2 * 2e-12,
                                            direction="backward")),
                         ["LI Demod 1 X", "LI Demod 1 X (backward)"])            # Nanonis: both sweeps
        self.assertEqual(self.shown(current, Channel(name="Lock-in X", unit="V", data=np.zeros(11))),
                         ["Current"])                                            # a lock-in without data
        self.assertEqual(self.shown(Channel(name="Z", unit="m", data=ramp), current), ["Z"])  # no dI/dV: the first


class NamesTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(short_name("PS_1T-TaSSe_240430_340mK_00006.dat"), "PS_1T-TaSSe_240430_340mK_00006")
        self.assertEqual(short_name("A260813.171722.VERT"), "A260813.171722")
        self.assertEqual(short_name("[3, 4]"), "[3, 4]")
        vert = spectrum(position=(0.0, 0.0))
        vert.metadata = {"LinkFilename / LinkFilename": "A260823.204712.dat"}
        self.assertEqual(linked_image(vert), "A260823.204712.dat")
        g = grid()
        g.topography = image(name="grid.3ds (Z)")
        self.assertEqual(linked_image(g), "grid.3ds (Z)")


def site(dataset, minute: float):
    """``dataset`` for Find, saved ``minute`` minutes after a start (its file gives no time)."""
    return site_of(dataset, dataset.name, 1.7e9 + 60 * minute)


class FindTests(unittest.TestCase):
    """The data browser's Find: each spectroscopy file on the nearest image that shows it (no windows)."""

    def found(self, sites) -> dict[str, list]:
        """Image name -> [(kind, places rounded, names)]."""
        return {sites[index].name: [(m.kind, [tuple(round(v, 3) for v in p) for p in m.places], m.names) for m in marks]
                for index, marks in find_on_images(sites).items()}

    def test_on_the_image_measured_last_before(self):
        first, second = image(name="a.sxm"), image(name="b.sxm")         # the same frame scanned twice
        sites = [site(first, 0), site(spectrum((1 * NM, 0.0), name="s1.dat"), 5), site(second, 10),
                 site(spectrum((0.0, 2 * NM), name="s2.dat"), 15), site(spectrum((0.0, 0.0), name="early.dat"), -5),
                 site(spectrum((50 * NM, 0.0), name="elsewhere.dat"), 6)]
        self.assertEqual(self.found(sites), {
            "a.sxm": [("points", [(0.6, 0.5)], ["s1.dat"]), ("points", [(0.5, 0.5)], ["early.dat"])],  # none before
            "b.sxm": [("points", [(0.5, 0.7)], ["s2.dat"])]})             # once only; "elsewhere": on no image

    def test_the_image_its_file_names(self):
        vert = spectrum((0.0, 0.0), name="A260823.204832.VERT")
        vert.metadata = {"LinkFilename / LinkFilename": "A260823.204712.dat"}
        sites = [site(image(name="A260823.204712.dat"), 0), site(image(name="A260823.204800.dat"), 1), site(vert, 2)]
        self.assertEqual(list(self.found(sites)), ["A260823.204712.dat"])  # not the one measured last

    def test_only_on_images_showing_all_of_it(self):
        zoom, overview = image(size=10 * NM, name="zoom.sxm"), image(size=100 * NM, name="overview.sxm")
        sites = [site(zoom, 0), site(overview, -10),
                 site(line((-2 * NM, 0.0), (2 * NM, 0.0), name="inside.3ds"), 1),
                 site(line((0.0, 0.0), (8 * NM, 0.0), name="across.3ds"), 2),   # out of the zoom
                 site(grid(name="grid.3ds"), 3), site(grid(size=(20 * NM, 20 * NM), name="big.3ds"), 4),
                 site(grid(size=(400 * NM, 400 * NM), name="huge.3ds"), 5)]    # on no image: left out
        found = self.found(sites)
        self.assertEqual([(kind, names) for kind, _, names in found["zoom.sxm"]],
                         [("line", ["inside.3ds"]), ("grid", ["grid.3ds"])])
        self.assertEqual([(kind, names) for kind, _, names in found["overview.sxm"]],
                         [("line", ["across.3ds"]), ("grid", ["big.3ds"])])
        self.assertEqual(found["zoom.sxm"][1][1], [(0.3, 0.4), (0.7, 0.4), (0.7, 0.6), (0.3, 0.6)])  # its corners

    def test_the_same_place_once(self):
        sites = [site(image(), 0)] + [site(spectrum((x, 0.0), name=f"s{k}.dat"), k + 1)
                                      for k, x in enumerate((1 * NM, 1 * NM + 1e-12, 3 * NM, 1 * NM))]
        self.assertEqual(self.found(sites)["scan.sxm"], [("points", [(0.6, 0.5)], ["s0.dat", "s1.dat", "s3.dat"]),
                                                         ("points", [(0.8, 0.5)], ["s2.dat"])])
        self.assertEqual([m.sources for m in find_on_images(sites)[0]], [[1, 2, 4], [3]])  # (their sites)
        lines = [site(image(), 0)] + [site(line((-2 * NM, 0.0), (2 * NM, 0.0), name=f"l{k}.3ds"), k + 1) for k in range(2)]
        self.assertEqual([names for _, _, names in self.found(lines)["scan.sxm"]], [["l0.3ds", "l1.3ds"]])

    def test_the_topography_of_a_scan_saved_in_several_files(self):
        def channel_file(name, unit, direction=""):
            picture = image(name=name)
            picture.channels[0] = Channel(name=name, unit=unit, data=picture.channels[0].data, direction=direction)
            return picture

        scan = [channel_file("9194.f.ch5", "A"), channel_file("9194.b.top", "m", "backward"),
                channel_file("9194.f.top", "m"), channel_file("9194.f.ch6", "V")]
        sites = [site(picture, k / 600) for k, picture in enumerate(scan)] + [site(spectrum((0.0, 0.0)), 3)]
        self.assertEqual(list(self.found(sites)), ["9194.f.top"])        # not the last file saved

    def test_what_is_left_out(self):
        not_a_scan = image(name="bias_x_line.top")
        not_a_scan.axes = [Axis(name="Bias", unit="V", values=np.arange(20.0)),
                           Axis(name="Line", unit="", values=np.arange(20.0))]
        self.assertIsNone(site(not_a_scan, 0))
        self.assertIsNone(site(spectrum(frame_position=(0.0, 1 * NM), name="curve.cur"), 1))  # scan frame not given
        self.assertIsNone(site(spectrum(name="nowhere.dat"), 1))
        movie = grid(name="movie.mot")                                    # image frames, not spectra
        movie.sweep = Axis(name="Frame", unit="", values=np.arange(1.0, 7.0))
        self.assertIsNone(site(movie, 1))
        sites = [site(image(), 0), site(spectrum((0.0, 0.0)), 1)]
        sites[0].unit = "px"                                              # another unit: no place on it
        self.assertEqual(find_on_images(sites), {})

    def test_times(self):
        def dated(**info):
            data = spectrum((0.0, 0.0))
            data.info.update(info)
            return acquired_at(data)

        self.assertEqual(dated(Date="15.10.2026 12:00:00"), datetime(2026, 10, 15, 12).timestamp())  # Nanonis
        self.assertEqual(dated(Date="06/06/2022, 12:47:46.642"), datetime(2022, 6, 6, 12, 47, 46, 642000).timestamp())
        self.assertEqual(dated(**{"Start time": "18.02.2024 11:15:12", "Date": ""}),     # a Nanonis grid
                         datetime(2024, 2, 18, 11, 15, 12).timestamp())
        self.assertEqual(acquired_at(spectrum(), "A260813.171722.VERT"), datetime(2026, 8, 13, 17, 17, 22).timestamp())
        self.assertIsNone(dated(Date="sometime"))
        self.assertEqual(site(spectrum((0.0, 0.0)), 2).time, 1.7e9 + 120)  # no time in the file: when it was saved


if __name__ == "__main__":
    unittest.main()
