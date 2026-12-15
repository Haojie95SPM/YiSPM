# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""HDF5 / NeXus files (user's wish): an option of File ▸ Save As, Batch Export and the routines' Save data beside the
program's own format (which stays the default, the only one keeping a window's look): the NeXus layout (NXentry,
NXdata with signal / axes, units, errors, NXprocess, the header), images, curves, grids, lines and gate maps with uneven
axes, movies written and read back as they were, files of other programs read, the reader found by File ▸ Open."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import h5py  # noqa: E402
import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm import __version__  # noqa: E402
from yispm.core.data import Axis, Channel, GridData, ImageData, MovieData, SpectrumData  # noqa: E402
from yispm.gui import export  # noqa: E402
from yispm.io import detect_reader, load_file  # noqa: E402
from yispm.io.nexus import NexusReader, read_nexus, write_nexus  # noqa: E402
from yispm.processing import subtract_plane  # noqa: E402

NM = 1e-9


def image(rows: int = 30, cols: int = 40) -> ImageData:
    rng = np.random.default_rng(2)
    z = rng.normal(0, 1e-10, (rows, cols))
    z[0, :] = 5e-10          # (the top row: told apart from the bottom one)
    z[3, 4] = np.nan
    return ImageData(name="rough.sxm", source_path=Path("C:/data/rough.sxm"), source_format="Scan image",
                     channels=[Channel(name="Z", unit="m", data=z, direction="forward", meta={"Processing": "plane"}),
                               Channel(name="Z", unit="m", data=-z, direction="backward"),
                               Channel(name="Current", unit="A", data=np.full((rows, cols), 1e-10))],
                     metadata={"Scan": {"Bias": "0.5 V", "Comment": "x" * 20000}, "Points": [1, 2, 3]},
                     info={"Bias": (0.5, "V"), "Date": "2026-12-04"},
                     x_size=20 * NM, y_size=15 * NM, x_offset=3 * NM, y_offset=-2 * NM, angle=12.5,
                     origin=(1 * NM, 2 * NM))


def grid(line: bool = False) -> GridData:
    ny, nx = (1, 7) if line else (5, 6)
    bias = np.array([-0.2, -0.1, 0.0, 0.05, 0.1, 0.3])  # (uneven steps)
    rng = np.random.default_rng(3)
    data = rng.random((ny, nx, len(bias)))
    data[-1, 0, :] = 9.0  # (the bottom row: told apart)
    positions = np.stack(np.meshgrid(np.arange(nx) * NM, np.arange(ny) * NM), axis=-1)
    topography = None if line else ImageData(name="topo", source_path=Path("g.3ds"), source_format="t",
                                             channels=[Channel(name="Z", unit="m", data=rng.random((ny, nx)) * NM)],
                                             x_size=6 * NM, y_size=5 * NM)
    return GridData(name="grid.3ds", source_path=Path("g.3ds"), source_format="Grid spectroscopy",
                    channels=[Channel(name="LI Demod 1 X", unit="A", data=data),
                              Channel(name="Current", unit="A", data=data * 2, direction="backward")],
                    sweep=Axis(name="Bias", unit="V", values=bias), x_size=6 * NM, y_size=5 * NM, angle=-30.0,
                    parameters=[Channel(name="Z", unit="m", data=rng.random((ny, nx)))], topography=topography,
                    positions=positions,
                    line_axis=Axis(name="Gate", unit="V", values=np.array([-40, -20, -5, 0, 5, 30, 60.0]))
                    if line else None)


class WriteTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def test_nexus_layout(self):
        path = write_nexus(self.dir / "a.nxs", image(), ["global plane subtracted", "Gaussian smooth"])
        with h5py.File(path, "r") as f:
            self.assertEqual((f.attrs["NX_class"], f.attrs["default"]), ("NXroot", "entry"))
            self.assertEqual(f.attrs["creator"], f"YiSPM {__version__}")
            entry = f["entry"]
            self.assertEqual((entry.attrs["NX_class"], entry.attrs["default"]), ("NXentry", "data"))
            self.assertEqual(entry["title"][()].decode(), "rough.sxm")
            self.assertEqual(entry["source_file"][()].decode(), str(Path("C:/data/rough.sxm")))
            data = entry["data"]
            self.assertEqual(data.attrs["NX_class"], "NXdata")
            self.assertEqual(data.attrs["signal"], "Z_forward")
            self.assertEqual(list(data.attrs["auxiliary_signals"]), ["Z_backward", "Current"])
            self.assertEqual(list(data.attrs["axes"]), ["y", "x"])
            self.assertEqual((data.attrs["y_indices"], data.attrs["x_indices"]), (0, 1))
            self.assertEqual((data["Z_forward"].attrs["units"], data["Z_forward"].attrs["long_name"]),
                             ("m", "Z (forward)"))
            np.testing.assert_allclose(data["Z_forward"][-1], 5e-10)            # (the top row: last, y rising)
            np.testing.assert_allclose(data["x"][:2], [1.25 * NM, 1.75 * NM])  # (pixel centres from the left edge)
            np.testing.assert_allclose(data["y"][:2], [2.25 * NM, 2.75 * NM])
            self.assertEqual(data["x"].attrs["units"], "m")
            self.assertEqual(data.attrs["angle"], 12.5)
            self.assertEqual(data["Z_forward"].compression, "gzip") if data["Z_forward"].size > 4096 else None
            process = entry["process"]
            self.assertEqual(process.attrs["NX_class"], "NXprocess")
            self.assertEqual(process["notes/data"][()].decode(), "global plane subtracted\nGaussian smooth")
            self.assertEqual(entry["info"].attrs["Date"], "2026-12-04")
            header = entry["original_header"]
            self.assertEqual(header["Scan"].attrs["Bias"], "0.5 V")
            self.assertLess(len(header["Scan"].attrs["Comment"]), 20000)        # (an attribute: shortened...)
            self.assertEqual(json.loads(header["header_json"][()])["Scan"]["Comment"], "x" * 20000)  # (...all here)

    def test_errors_as_nexus_uncertainties(self):
        values = np.ones((4, 5))
        maps = ImageData(name="fit", source_path=Path("fit"), source_format="Fit maps", x_size=NM, y_size=NM,
                         channels=[Channel(name="Δ", unit="V", data=values), Channel(name="σ(Δ)", unit="V", data=values / 10),
                                   Channel(name="R²", unit="", data=values),
                                   Channel(name="V_CPD", unit="V", data=values),
                                   Channel(name="V_CPD error", unit="V", data=values / 5)])
        path = write_nexus(self.dir / "fit.h5", maps)
        with h5py.File(path, "r") as f:
            data = f["entry/data"]
            self.assertEqual(list(data.attrs["auxiliary_signals"]), ["R2", "V_CPD"])  # (R²: letters and digits)
            self.assertIn("Delta_errors", data)
            self.assertIn("V_CPD_errors", data)
            self.assertEqual(data.attrs["signal"], "Delta")
        back = read_nexus(path)[0]
        self.assertEqual([c.name for c in back.channels], ["Δ", "σ(Δ)", "R²", "V_CPD", "V_CPD error"])
        np.testing.assert_allclose(back.channels[1].data, values / 10)


class RoundTripTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def round_trip(self, dataset, name="a.nxs"):
        path = write_nexus(self.dir / name, dataset, ["step one"])
        back = load_file(path)[0]  # (as File ▸ Open reads it)
        self.assertIs(type(back), type(dataset))
        self.assertEqual(len(back.channels), len(dataset.channels))
        for a, b in zip(dataset.channels, back.channels):
            self.assertEqual((a.name, a.unit, a.direction), (b.name, b.unit, b.direction))
            np.testing.assert_allclose(b.data, a.data, equal_nan=True)
        self.assertEqual(back.name, dataset.name)
        self.assertEqual(back.source_path, path)
        return back

    def test_image(self):
        source = image()
        back = self.round_trip(source)
        for key in ("x_size", "y_size", "x_offset", "y_offset", "angle", "origin", "xy_unit", "source_format"):
            self.assertEqual(getattr(back, key), getattr(source, key), key)
        self.assertEqual(back.metadata["Scan"]["Bias"], "0.5 V")
        self.assertEqual(back.info["Bias"], [0.5, "V"])
        self.assertEqual(back.channels[0].meta["Processing"], "plane")

    def test_image_on_axes_of_its_own(self):
        values = np.arange(12.0).reshape(3, 4)
        source = ImageData(name="bias map", source_path=Path("m"), source_format="Image to curve", x_size=0.0,
                           y_size=0.0, channels=[Channel(name="dI/dV", unit="S", data=values)],
                           axes=[Axis(name="Bias", unit="V", values=np.array([-1, 0, 0.5, 2.0])),
                                 Axis(name="Line", unit="", values=np.array([0, 1, 3.0]))])
        back = self.round_trip(source)
        np.testing.assert_allclose(back.axes[0].values, [-1, 0, 0.5, 2])
        np.testing.assert_allclose(back.axes[1].values, [0, 1, 3])
        self.assertEqual((back.axes[0].name, back.axes[1].name), ("Bias", "Line"))

    def test_curves(self):
        bias = np.linspace(-1, 1, 11)
        source = SpectrumData(name="iv.dat", source_path=Path("iv.dat"), source_format="Spectrum",
                              channels=[Channel(name="Current", unit="A", data=bias * 1e-9),
                                        Channel(name="Current", unit="A", data=bias * 2e-9, direction="backward"),
                                        Channel(name="Z", unit="m", data=bias[:6], x=np.linspace(0, 1, 6),
                                                position=(1e-9, 2e-9))],
                              x=Axis(name="Bias", unit="V", values=bias), position=(3e-9, 4e-9))
        back = self.round_trip(source)
        np.testing.assert_allclose(back.x.values, bias)
        np.testing.assert_allclose(back.channels[2].x, np.linspace(0, 1, 6))
        self.assertEqual(back.channels[2].position, (1e-9, 2e-9))
        self.assertEqual(back.position, (3e-9, 4e-9))
        with h5py.File(self.dir / "a.nxs", "r") as f:
            self.assertIn("data_2", f["entry"])                                 # (a sweep of its own)
            self.assertEqual(list(f["entry/data"].attrs["axes"]), ["Bias"])

    def test_grid(self):
        source = grid()
        back = self.round_trip(source)
        np.testing.assert_allclose(back.sweep.values, source.sweep.values)
        np.testing.assert_allclose(back.positions, source.positions)
        np.testing.assert_allclose(back.parameters[0].data, source.parameters[0].data)
        np.testing.assert_allclose(back.topography.channels[0].data, source.topography.channels[0].data)
        self.assertEqual((back.angle, back.x_size), (-30.0, 6 * NM))
        with h5py.File(self.dir / "a.nxs", "r") as f:
            data = f["entry/data"]
            self.assertEqual(list(data.attrs["axes"]), ["y", "x", "Bias"])
            self.assertEqual(data["LI_Demod_1_X"].shape, (5, 6, 6))
            np.testing.assert_allclose(data["LI_Demod_1_X"][0, 0], 9.0)        # (the bottom row first)
            np.testing.assert_allclose(data["Bias"][()], source.sweep.values)
            self.assertEqual(f["entry/topography"].attrs["NX_class"], "NXdata")
            self.assertEqual(f["entry/positions"].attrs["units"], "m")

    def test_gate_map_with_uneven_gate_voltages(self):
        source = grid(line=True)
        back = self.round_trip(source)
        self.assertTrue(back.is_line)
        np.testing.assert_allclose(back.line_axis.values, [-40, -20, -5, 0, 5, 30, 60])
        with h5py.File(self.dir / "a.nxs", "r") as f:
            data = f["entry/data"]
            self.assertEqual(list(data.attrs["axes"]), ["Gate", "Bias"])            # (a 2D map: [gate, bias])
            self.assertEqual(data["LI_Demod_1_X"].shape, (7, 6))
            np.testing.assert_allclose(data["Gate"][()], [-40, -20, -5, 0, 5, 30, 60])

    def test_movie(self):
        frames = [Channel(name="Z", unit="m", data=np.full((4, 5), k * NM), meta={"Frame": f"scan {k}"})
                  for k in range(3)]
        source = MovieData(name="movie", source_path=Path("m.mpp"), source_format="Movie", channels=frames,
                           x_size=NM, y_size=NM, frame_delay=0.4)
        back = self.round_trip(source)
        self.assertEqual(back.frame_delay, 0.4)
        self.assertEqual(back.frame_name(2), "scan 2")
        with h5py.File(self.dir / "a.nxs", "r") as f:
            self.assertEqual(f["entry/data/frames"].shape, (3, 4, 5))
            self.assertEqual([n.decode() for n in f["entry/data/frame_names"][()]], ["scan 0", "scan 1", "scan 2"])

    def test_real_files(self):
        examples = Path(__file__).resolve().parents[1] / "Real file examples" / "Nanonis"
        names = ("PS_TaSSe_240206_4.2K_00038.dat", "GS_TaSSe_240206_340mK_001.3ds", "LS_1T-TaSSe_240430_2.1K_005.3ds")
        if not all((examples / name).is_file() for name in names):  # (kept on the authors' computers only)
            self.skipTest("the example files (Real file examples/Nanonis) are not on this computer")
        for name in names:
            with self.subTest(file=name):
                self.round_trip(load_file(examples / name)[0], name + ".nxs")


class ForeignFileTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def nexus(self, name: str, signal: str, data, axes: dict, aux: dict | None = None, old_style=False) -> Path:
        path = self.dir / name
        with h5py.File(path, "w") as f:
            entry = f.create_group("scan_1")
            entry.attrs["NX_class"] = "NXentry"
            entry["title"] = "measured elsewhere"
            group = entry.create_group("plot")
            group.attrs["NX_class"] = "NXdata"
            dataset = group.create_dataset(signal, data=data)
            dataset.attrs["units"] = "a.u."
            if old_style:
                dataset.attrs["signal"] = 1
            else:
                group.attrs["signal"] = signal
                group.attrs["axes"] = list(axes)
            for key, (values, unit) in axes.items():
                group.create_dataset(key, data=values).attrs["units"] = unit
            if aux:
                group.attrs["auxiliary_signals"] = list(aux)
                for key, values in aux.items():
                    group.create_dataset(key, data=values)
        return path

    def test_curves_images_and_grids(self):
        e = np.linspace(-1, 1, 9)
        curves = load_file(self.nexus("c.nxs", "counts", e ** 2, {"energy": (e, "eV")}, {"background": e * 0}))[0]
        self.assertIsInstance(curves, SpectrumData)
        self.assertEqual((curves.x.name, curves.x.unit, len(curves.channels)), ("energy", "eV", 2))
        y, x = np.linspace(0, 4, 5), np.linspace(0, 9, 10)
        values = np.arange(50.0).reshape(5, 10)
        scan = load_file(self.nexus("i.h5", "height", values, {"y": (y, "nm"), "x": (x, "nm")}))[0]
        self.assertIsInstance(scan, ImageData)
        self.assertAlmostEqual(scan.x_size, 10 * NM)
        self.assertAlmostEqual(scan.y_size, 5 * NM)
        np.testing.assert_allclose(scan.channels[0].data[0], values[-1])         # (row 0 on top)
        other = load_file(self.nexus("t.nxs", "map", values, {"temperature": (y, "K"), "field": (x, "T")}))[0]
        self.assertEqual([a.name for a in other.axes], ["field", "temperature"])
        cube = load_file(self.nexus("g.nxs", "didv", np.zeros((3, 4, 6)),
                                    {"y": (np.arange(3.0), "nm"), "x": (np.arange(4.0), "nm"),
                                     "bias": (np.linspace(-1, 1, 6), "V")}))[0]
        self.assertIsInstance(cube, GridData)
        self.assertEqual((cube.shape, cube.sweep.name), ((3, 4, 6), "bias"))
        old = load_file(self.nexus("o.nxs", "intensity", e, {}, old_style=True))[0]
        self.assertIsInstance(old, SpectrumData)
        self.assertEqual(old.name, "measured elsewhere")

    def test_reader_found_by_name_and_content(self):
        path = write_nexus(self.dir / "x.h5", image())
        self.assertIs(detect_reader(path), NexusReader)
        self.assertIs(detect_reader(write_nexus(self.dir / "y.nxs", image())), NexusReader)
        plain = self.dir / "z.nxs"
        plain.write_text("not HDF5")
        self.assertIsNot(detect_reader(plain), NexusReader)
        with h5py.File(self.dir / "empty.h5", "w") as f:
            f.create_group("nothing")
        with self.assertRaises(Exception):
            load_file(self.dir / "empty.h5")


class SaveTests(unittest.TestCase):
    """Through the program: File ▸ Save As, Batch Export, the routines."""

    def setUp(self):
        from yispm.gui.main_window import MainWindow

        self.dir = Path(tempfile.mkdtemp())
        self.main = MainWindow()
        self.main.resize(1100, 800)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()

    def test_an_option_beside_the_programs_own_format(self):
        image_formats = export.formats_for(True)
        self.assertLess(image_formats.index(export.PROCESSED), image_formats.index(export.NEXUS))
        self.assertEqual(export.NEXUS.filter, "HDF5 / NeXus (*.nxs *.h5 *.hdf5 *.nx5)")
        self.assertEqual(export.choose_format(Path("a.h5"), export.PNG.filter, image_formats),
                         (Path("a.h5"), export.NEXUS))
        self.assertEqual(export.choose_format(Path("a"), export.PROCESSED.filter, image_formats)[1], export.PROCESSED)

    def test_save_as_the_processed_data_without_the_look(self):
        source = image()
        self.main.add_data_window(source, {"plane": True})
        APP.processEvents()
        window = self.main.active_data_window()
        window.set_colormap("viridis")
        path = self.dir / "flat.nxs"
        self.assertTrue(self.main.save_active_as(path, export.NEXUS))
        self.assertIn("HDF5 / NeXus", self.main.statusBar().currentMessage())
        with h5py.File(path, "r") as f:
            self.assertIn("plane", f["entry/process/notes/data"][()].decode())
        self.main.open_paths([path])
        APP.processEvents()
        reopened = self.main.active_data_window()
        self.assertIsNot(reopened, window)
        np.testing.assert_allclose(reopened.dataset.channels[0].data, subtract_plane(source.channels[0].data),
                                   equal_nan=True)
        self.assertNotEqual(reopened.colormap_name, "viridis")                   # (the look: .yidata only)
        self.assertIn("plane", reopened.dataset.info.get("Processing", ""))

    def test_batch_export_and_routines(self):
        from yispm.gui.batch_export import BatchExportDialog
        from yispm.gui.routine_blocks import BLOCKS, RunState

        self.main.add_data_window(image())
        self.main.add_data_window(grid())
        APP.processEvents()
        dialog = BatchExportDialog(self.main.batch_export_windows(), self.main.settings, self.main,
                                   ask=lambda _count: QtWidgets.QMessageBox.StandardButton.Yes)
        try:
            self.assertIn(export.NEXUS, dialog.formats)
            dialog.combo_format.setCurrentIndex(dialog.combo_format.findData(export.NEXUS.key))
            dialog.edit_folder.setText(str(self.dir))
            dialog.accept()
            written = self.main.run_batch_export(dialog.jobs(), dialog.format(), dialog.options())
        finally:
            dialog.deleteLater()
        self.assertEqual(sorted(p.suffix for p in written), [".nxs", ".nxs"])
        self.assertTrue(all(isinstance(load_file(p)[0], (ImageData, GridData)) for p in written))
        block = BLOCKS["save_data"]
        self.assertIn("format", [param.key for param in block.params])
        state = RunState()
        state.path = self.dir / "scan.sxm"
        params = {param.key: param.default for param in block.params}
        params.update(folder=str(self.dir), format="nexus", pattern="routine_{channel}")
        block.run({"Data": image()}, params, state)
        self.assertEqual(state.written[-1].suffix, ".nxs")
        params["format"] = "yidata"
        block.run({"Data": image()}, params, state)
        self.assertEqual(state.written[-1].suffix, ".yidata")                     # (the default stays)


if __name__ == "__main__":
    unittest.main()
