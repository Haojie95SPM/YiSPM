# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the user's wishes of this round: the image tools on grids (Gaussian smooth, Rotate), transparent PNG / TIFF,
the Data Browser's subfolders and favourites, the Data Table and Rename Window, Customize Tool Bars, the search box of
the menu bar, and the UDS data files."""

from __future__ import annotations

import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.core.data import Axis, Channel, GridData, ImageData, SpectrumData  # noqa: E402
from yispm.gui import export  # noqa: E402
from yispm.gui.data_table import DataTableDialog  # noqa: E402
from yispm.gui.data_windows import ImageWindow, create_data_window  # noqa: E402
from yispm.gui.image_browser import ImageBrowser  # noqa: E402
from yispm.gui.menu_search import Entry, search  # noqa: E402
from yispm.gui.toolbar_editor import layout_text, ordered_groups, tool_key  # noqa: E402
from yispm.io import ReaderError, detect_reader, load_file  # noqa: E402
from yispm.io.others.uds_files import HDF5_MAGIC, uds_datasets  # noqa: E402
from yispm.processing import geometry  # noqa: E402
from yispm.processing.grid import rotate_grid  # noqa: E402
from yispm.processing.image import EDIT_VALUES  # noqa: E402

from . import synthetic_files as sf  # noqa: E402

HAS_H5PY = importlib.util.find_spec("h5py") is not None


def flush_deletes() -> None:
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)


def wait(ms: int = 50) -> None:
    deadline = QtCore.QDeadlineTimer(ms)
    while not deadline.hasExpired():
        APP.processEvents()
        QtCore.QThread.msleep(5)


def image(z: np.ndarray, name: str = "image", pixel: float = 1e-10) -> ImageData:
    rows, cols = z.shape
    return ImageData(name=name, source_path=Path(name), source_format="test", x_size=cols * pixel,
                     y_size=rows * pixel, channels=[Channel(name="Z", unit="m", data=z)])


def small_grid(rows: int = 12, cols: int = 16, points: int = 4) -> tuple[GridData, np.ndarray]:
    yy, xx = np.indices((rows, cols), dtype=float)
    cube = np.stack([xx + 10 * yy + 100 * k for k in range(points)], axis=2)
    positions = np.stack([xx * 1e-9, -yy * 1e-9], axis=2)
    return GridData(name="grid", source_path=Path("grid"), source_format="test",
                    channels=[Channel(name="dIdV", unit="S", data=cube)],
                    sweep=Axis(name="Bias", unit="V", values=np.linspace(-1, 1, points)),
                    x_size=cols * 1e-9, y_size=rows * 1e-9, positions=positions), cube


class _MainBase(unittest.TestCase):
    def setUp(self):
        from yispm.gui.main_window import MainWindow

        self.main = MainWindow()
        self.main.resize(1300, 850)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        flush_deletes()


# ----------------------------------------------------------------------------- grid tools
class GridToolTests(_MainBase):
    def test_rotate_a_grid(self):
        grid, cube = small_grid()
        turned = rotate_grid(grid, 90)
        np.testing.assert_array_equal(turned.channels[0].data, np.rot90(cube, 1, axes=(0, 1)))  # every map, exactly
        self.assertEqual((turned.x_size, turned.y_size), (grid.y_size, grid.x_size))
        self.assertEqual(turned.angle, -90.0)
        np.testing.assert_array_equal(turned.positions[:, :, 0], np.rot90(grid.positions[:, :, 0]))
        tilted = rotate_grid(grid, 30, expand=True, fill="none")
        self.assertEqual(tilted.shape[:2], geometry.rotated_shape(cube.shape[:2], 30, (1e-9, 1e-9)))
        self.assertTrue(np.isnan(tilted.channels[0].data[0, 0]).all())               # empty corners...
        filled = rotate_grid(grid, 30, expand=True, fill="nearest")
        self.assertTrue(np.isfinite(filled.channels[0].data).all())                   # ...or filled
        for k in range(cube.shape[2]):                                                # each map turned as an image
            np.testing.assert_allclose(tilted.channels[0].data[:, :, k],
                                       geometry.rotate(cube[:, :, k], 30, (1e-9, 1e-9), True), equal_nan=True)
        self.assertIn("rotated by 30°", tilted.info["Rotation"])

    def test_grid_windows_have_gaussian_smooth_matrix_convolution_and_rotate(self):
        from yispm.processing.image import GAUSSIAN_SMOOTH

        main = self.main
        grid, cube = small_grid()
        main.add_data_window(grid)
        APP.processEvents()
        for key in ("gaussian_smooth", "matrix_convolution", "rotate_90", "rotate_-90", "rotate_180", "rotate_angle"):
            self.assertTrue(main.process_actions[key].isEnabled(), key)
        window = main.active_data_window()
        window.apply_step({"step": GAUSSIAN_SMOOTH, "x": 1.0, "y": 1.0})             # every map smoothed
        self.assertEqual(window.history[-1]["step"], GAUSSIAN_SMOOTH)
        new = main.rotate_image(-90)
        self.assertEqual(new.widget().dataset.shape, (16, 12, 4))
        self.assertIn("rotated", new.widget().dataset.name)


# ---------------------------------------------------------------------- transparent pictures
class TransparentPictureTests(unittest.TestCase):
    def test_png_and_tiff_with_a_transparent_background(self):
        window = ImageWindow(image(np.random.default_rng(1).normal(size=(32, 32)) * 1e-10, "scan"))
        window.resize(500, 450)
        window.show()
        APP.processEvents()
        try:
            folder = Path(tempfile.mkdtemp())
            for fmt in (export.PNG, export.TIFF):
                with self.subTest(fmt=fmt.key):
                    path = folder / f"plot.{fmt.extensions[0].lstrip('.')}"
                    message = export.save(path, fmt, window, window.plot, map_only=False, dpi=96, transparent=True)
                    self.assertIn("transparent", message)
                    picture = QtGui.QImage(str(path))
                    self.assertEqual(picture.pixelColor(1, 1).alpha(), 0)                # no white around the plot
                    export.save(path, fmt, window, window.plot, map_only=False, dpi=96)
                    self.assertEqual(QtGui.QImage(str(path)).pixelColor(1, 1).alpha(), 255)  # white, as before
            jpeg = folder / "plot.jpg"
            self.assertNotIn("transparent", export.save(jpeg, export.JPEG, window, window.plot, map_only=False,
                                                         dpi=96, transparent=True))    # (JPEG: none)
            dialog = export.PictureOptionsDialog(export.PNG, window.plot, map_only=True, transparent=True)
            self.assertFalse(dialog.chk_transparent.isEnabled())                        # (a map alone: no background)
            dialog.radio_plot.setChecked(True)
            self.assertTrue(dialog.chk_transparent.isEnabled())
            self.assertTrue(dialog.options()["transparent"])
            self.assertNotIn("transparent", export.PictureOptionsDialog(export.JPEG, window.plot).options())
            dialog.deleteLater()
        finally:
            window.close()
            window.deleteLater()
            flush_deletes()


# ------------------------------------------------------------------------ the data browser
class BrowserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "day1" / "deeper").mkdir(parents=True)
        (self.root / ".hidden").mkdir()
        self.top = sf.write_nanonis_sxm(self.root / "top.sxm")
        self.inner = sf.write_nanonis_sxm(self.root / "day1" / "inner.sxm")
        self.deep = sf.write_nanonis_dat(self.root / "day1" / "deeper" / "curve.dat")
        sf.write_nanonis_sxm(self.root / ".hidden" / "skip.sxm")
        self.settings = QtCore.QSettings(str(self.root / "settings.ini"), QtCore.QSettings.Format.IniFormat)
        self.browser = ImageBrowser(str(self.root), settings=self.settings)
        self.browser.resize(900, 600)
        self.browser.show()
        APP.processEvents()

    def tearDown(self):
        self.browser.preview.clear()
        self.browser.close()
        self.browser.deleteLater()
        flush_deletes()
        self.tmp.cleanup()

    def test_include_subfolders(self):
        b = self.browser
        self.assertEqual(b.file_model.names(), ["top.sxm"])
        b.chk_subfolders.setChecked(True)                                                # every file below the folder
        names = sorted(b.file_model.names())
        self.assertEqual(names, sorted(["top.sxm", os.path.join("day1", "inner.sxm"),
                                        os.path.join("day1", "deeper", "curve.dat")]))  # (no hidden folder)
        self.assertEqual(sorted(b.listed_paths()), sorted([self.top, self.inner, self.deep]))
        self.assertIn("and its subfolders", b.status.text())
        b.select_paths([self.deep])
        self.assertEqual(b.selected_paths(), [self.deep])
        self.assertTrue(b._is_selected(self.deep))
        b.chk_subfolders.setChecked(False)
        self.assertEqual(b.file_model.names(), ["top.sxm"])

    def test_favourite_folders(self):
        b = self.browser
        self.assertEqual(b.favourites(), [])
        b.add_favourite()                                                                # the folder shown
        b.add_favourite(str(self.root / "day1"))
        b.add_favourite(str(self.root))                                                  # (not twice)
        self.assertEqual(b.favourites(), [str(self.root), str(self.root / "day1")])
        self.assertEqual(b.combo_favourites.count(), 3)                                  # (the prompt, then them)
        b._favourite_chosen(2)                                                           # go there
        self.assertEqual(b.folder, self.root / "day1")
        self.assertEqual(b.combo_favourites.currentIndex(), 0)
        again = ImageBrowser(str(self.root), settings=self.settings)                    # kept for next time
        self.assertEqual(again.favourites(), b.favourites())
        again.deleteLater()
        b.remove_favourite(str(self.root))
        self.assertEqual(b.favourites(), [str(self.root / "day1")])


# ---------------------------------------------------------------- data table, rename window
class DataTableTests(_MainBase):
    def test_typed_values_on_an_image_are_a_processing_step(self):
        main = self.main
        z = np.arange(20, dtype=float).reshape(4, 5) * 1e-10
        main.add_data_window(image(z, "numbers"))
        APP.processEvents()
        window = main.active_data_window()
        dialog = DataTableDialog(window)
        model = dialog.model
        self.assertEqual(dialog.kind, "image")
        self.assertEqual(dialog.unit, "nm")                                            # (readable: 0 … 1.9 nm)
        self.assertEqual(model.data(model.index(0, 1)), "0.1")
        self.assertIn("150 pm", model.headerData(1, QtCore.Qt.Orientation.Horizontal))  # the X of the column
        self.assertFalse(dialog.btn_apply.isEnabled())
        self.assertTrue(model.setData(model.index(1, 2), "5"))                           # typed in nm
        self.assertTrue(model.setData(model.index(3, 4), ""))                            # empty: no data
        self.assertFalse(model.setData(model.index(0, 0), "abc"))
        self.assertTrue(dialog.btn_apply.isEnabled())
        step = dialog.step()
        self.assertEqual(step, {"step": EDIT_VALUES, "shape": [4, 5], "values": [[1, 2, 5e-9], [3, 4, None]]})
        self.assertIn("0.1\t0.2", dialog.copy())                                         # tab-separated text
        dialog.deleteLater()
        QtCore.QTimer.singleShot(0, lambda: (main._last_data_table.model.setData(
            main._last_data_table.model.index(1, 2), "5"), main._last_data_table.accept()))
        main.data_table_dialog()
        data = window.processed_data()
        self.assertAlmostEqual(data[1, 2], 5e-9)
        self.assertIn("values edited by hand (1 point)", window.processing_text())
        window.undo_step()
        self.assertAlmostEqual(window.processed_data()[1, 2], z[1, 2])                  # undone

    def test_curves_and_read_only_maps(self):
        main = self.main
        x = np.linspace(0, 1, 6)
        main.add_data_window(SpectrumData(name="curve", source_path=Path("curve"), source_format="test",
                                          x=Axis(name="Bias", unit="V", values=x),
                                          channels=[Channel(name="Current", unit="A", data=x * 1e-9)]))
        APP.processEvents()
        window = main.active_data_window()
        dialog = DataTableDialog(window)
        self.assertEqual(dialog.kind, "curves")
        self.assertFalse(dialog.model.flags(dialog.model.index(0, 0)) & QtCore.Qt.ItemFlag.ItemIsEditable)  # (X)
        self.assertTrue(dialog.model.setData(dialog.model.index(2, 1), "7"))
        edited = dialog.edited_dataset()
        self.assertEqual(edited.name, "curve (edited)")
        self.assertAlmostEqual(edited.channels[0].data[2] / dialog.model.factors[1], 7.0)
        dialog.deleteLater()
        grid, _cube = small_grid()
        main.add_data_window(grid)
        APP.processEvents()
        table = DataTableDialog(main.active_data_window())
        self.assertEqual(table.kind, "map")
        self.assertFalse(table.model.flags(table.model.index(0, 0)) & QtCore.Qt.ItemFlag.ItemIsEditable)
        self.assertFalse(table.btn_apply.isVisible())
        table.deleteLater()

    def test_rename_window(self):
        main = self.main
        main.add_data_window(image(np.zeros((4, 4)), "old name"))
        APP.processEvents()
        window = main.active_data_window()
        self.assertTrue(main.rename_window("new name"))
        self.assertEqual(window.dataset.name, "new name")
        self.assertTrue(window.windowTitle().startswith("new name"))
        self.assertFalse(main.rename_window("  "))                                       # (nothing)
        self.assertEqual(main.act_rename_window.shortcut(), QtGui.QKeySequence("F2"))
        self.assertIn(main.act_rename_window, main.window_menu.actions())
        self.assertIn(main.act_data_table, main.edit_menu.actions())


# -------------------------------------------------------------------------- tool bars
class ToolBarTests(_MainBase):
    def tearDown(self):
        for key in self.main.TOOL_LAYOUT_KEYS.values():
            self.main.settings.remove(key)
        super().tearDown()

    def test_saved_layouts(self):
        default = self.main._image_tool_groups
        groups, hidden = ordered_groups(default, None)
        self.assertEqual(groups, [list(g) for g in default])
        self.assertEqual(hidden, [])
        first = [tool_key(a) for a in default[0]]
        layout = json.dumps({"groups": [[first[1], first[0], "a tool of another version"]], "hidden": [first[2]]})
        groups, hidden = ordered_groups(default, layout)
        self.assertEqual([tool_key(a) for a in groups[0]][:2], [first[1], first[0]])     # reordered
        self.assertEqual([tool_key(a) for a in hidden], [first[2]])
        shown = {tool_key(a) for group in groups for a in group}
        everything = {tool_key(a) for group in default for a in group}
        self.assertEqual(shown | {first[2]}, everything)                                  # (unknown ones: as default)
        self.assertEqual(ordered_groups(default, "not json")[0], [list(g) for g in default])
        self.assertEqual(json.loads(layout_text(groups, hidden))["hidden"], [first[2]])

    def test_customize_dialog(self):
        main = self.main
        first = [tool_key(a) for a in main._image_tool_groups[0]]

        def arrange():
            dialog = main._last_toolbars_dialog
            tree = dialog.trees["Image tool bar"]
            group = tree.topLevelItem(0)
            tree.setCurrentItem(group.child(1))
            tree.move(-1)                                                                # 2nd tool first
            group.child(2).setCheckState(0, QtCore.Qt.CheckState.Unchecked)              # 3rd hidden
            tree.setCurrentItem(group.child(3))
            tree.new_group()                                                             # a group from the 4th
            dialog.accept()

        QtCore.QTimer.singleShot(0, arrange)
        main.customize_toolbars_dialog()
        rows = main.image_rows
        self.assertEqual([tool_key(a) for a in rows.groups[0]], [first[1], first[0]])
        self.assertEqual([tool_key(a) for a in rows.groups[1]], first[3:])
        self.assertNotIn(first[2], {tool_key(a) for _g, a in rows.tools})
        self.assertTrue(main.settings.value(main.TOOL_LAYOUT_KEYS["Image tool bar"]))
        QtCore.QTimer.singleShot(0, lambda: (main._last_toolbars_dialog.reset(), main._last_toolbars_dialog.accept()))
        main.customize_toolbars_dialog()                                                 # Default: as the program's
        self.assertEqual([tool_key(a) for a in rows.groups[0]], first)
        self.assertFalse(main.settings.contains(main.TOOL_LAYOUT_KEYS["Image tool bar"]))
        self.assertIn(main.act_customize_toolbars, main._view_menu.actions())

    def test_customize_the_main_tool_bar(self):
        """The user's wish: the buttons of the main tool bar (Open … Data Browser, the preview sizes) in Customize Tool
        Bars, a tab after the Image and Curve ones (it still opens on the Image tools), to rearrange as the others:
        moved, hidden (still in the menus), in other groups — kept for the next start; Default (on its tab) gives the
        program's order back."""
        main = self.main
        toolbar = main.main_toolbar

        def shown() -> list[str]:
            return [tool_key(a) for a in toolbar.actions() if not a.isSeparator()]

        def separators() -> int:
            return sum(a.isSeparator() for a in toolbar.actions())

        default = shown()
        self.assertEqual(default[:6], ["Open", "Heuristic Open", "Save As", "Load session", "Save session",
                                       "Data Browser"])
        self.assertEqual(separators(), 1)                                                # (files ‖ preview sizes)

        def arrange():
            dialog = main._last_toolbars_dialog
            tabs = [dialog.tabs.tabText(k) for k in range(dialog.tabs.count())]
            self.assertEqual(tabs, ["Image tool bar", "Curve tool bar", "Data book tool bar", "Main tool bar"])
            self.assertEqual(dialog.tabs.currentIndex(), 0)                              # (opens on the Image tools)
            tree = dialog.trees["Main tool bar"]
            files = tree.topLevelItem(0)
            self.assertEqual([files.child(k).text(0) for k in range(files.childCount())], default[:6])
            self.assertFalse(files.child(3).icon(0).isNull())                           # (Load session: its icon)
            tree.setCurrentItem(files.child(4))
            tree.move(-1)                                                                # Save session before Load
            files.child(1).setCheckState(0, QtCore.Qt.CheckState.Unchecked)              # Heuristic Open hidden
            tree.setCurrentItem(files.child(5))
            tree.new_group()                                                             # Data Browser: its own group
            dialog.accept()

        QtCore.QTimer.singleShot(0, arrange)
        main.customize_toolbars_dialog()
        self.assertEqual(shown()[:5], ["Open", "Save As", "Save session", "Load session", "Data Browser"])
        self.assertNotIn(main.act_heuristic, toolbar.actions())
        self.assertIn(main.act_heuristic, main.file_menu.actions())                      # (still in the menu)
        self.assertEqual(separators(), 2)
        saved = main.settings.value(main.TOOL_LAYOUT_KEYS["Main tool bar"])
        self.assertTrue(saved)
        main._apply_tool_layouts()                                                       # (as at the next start)
        self.assertEqual(shown()[:5], ["Open", "Save As", "Save session", "Load session", "Data Browser"])
        def default_on_the_main_tab():
            dialog = main._last_toolbars_dialog
            dialog.tabs.setCurrentWidget(dialog.trees["Main tool bar"])
            dialog.reset()
            dialog.accept()

        QtCore.QTimer.singleShot(0, default_on_the_main_tab)
        main.customize_toolbars_dialog()
        self.assertEqual(shown(), default)
        self.assertEqual(separators(), 1)
        self.assertFalse(main.settings.contains(main.TOOL_LAYOUT_KEYS["Main tool bar"]))


# --------------------------------------------------------------------------- menu search
class MenuSearchTests(_MainBase):
    def test_ranking(self):
        entries = [Entry("Gaussian Smooth", "Process", "smooth with a Gaussian"), Entry("Smooth", "Process", "3 × 3"),
                   Entry("Curve smooth settings", "Process ▸ Curves", ""),
                   Entry("Smooth and Gaussian smooth", "User manual", "", page_key="process.smooth"),
                   Entry("Flatten", "Process", "lines")]
        self.assertEqual([e.name for e in search(entries, "smooth")],
                         ["Smooth", "Gaussian Smooth", "Curve smooth settings", "Smooth and Gaussian smooth"])
        self.assertEqual([e.name for e in search(entries, "gauss smooth")][:1], ["Gaussian Smooth"])
        self.assertEqual([e.name for e in search(entries, "lines")], ["Flatten"])       # (the description too)
        self.assertEqual(search(entries, "  "), [])

    def test_the_box_in_the_menu_bar(self):
        main = self.main
        box = main.menu_search
        bar = main.menuBar()
        wait()
        help_menu = bar.actions()[-1]
        self.assertEqual(help_menu.text().replace("&", ""), "Help")
        holder = main._search_holder
        self.assertTrue(holder.isVisible())
        gap = holder.geometry().left() - bar.actionGeometry(help_menu).right()
        self.assertTrue(0 < gap <= 20, gap)                                              # right after Help
        self.assertLessEqual(holder.geometry().bottom(), bar.height())                    # inside the bar
        box.refresh_index()
        names = {(e.name, e.path) for e in box.entries}
        self.assertIn(("Gaussian Smooth", "Process"), names)
        self.assertIn(("Rename Window", "Window"), names)
        self.assertTrue(any(e.page_key == "process.fft" for e in box.entries))           # the manual's pages
        box.setText("cascade")
        box._typed("cascade")
        self.assertEqual(box.results[0].action, main.act_cascade)
        with mock.patch.object(main.act_cascade, "trigger") as triggered:
            box.run(box.results[0])
            triggered.assert_called_once()
        with mock.patch.object(box, "open_page") as opened:
            box.run(next(e for e in box.entries if e.page_key == "process.fft"))
            opened.assert_called_once_with("process.fft")
        told = []
        box.tell = told.append
        disabled = next(e for e in box.entries if e.action is main.process_actions["plane"])  # (no image open)
        self.assertFalse(disabled.action.isEnabled())
        box.run(disabled)
        self.assertIn("not available", told[-1])
        # a maximized window puts its buttons in the right corner of the menu bar: the box stays after Help, clear of them
        main.add_data_window(image(np.zeros((8, 8)), "max"))
        APP.processEvents()
        frame = main.mdi.activeSubWindow()
        frame.showMaximized()
        wait()
        self.assertTrue(box.isVisible())
        corner = bar.cornerWidget(QtCore.Qt.Corner.TopRightCorner)
        if corner is not None and corner.isVisible():
            self.assertLess(holder.geometry().right(), corner.geometry().left())
        frame.showNormal()
        wait()
        self.assertTrue(box.isVisible())
        main.resize(420, 600)                                                             # no room: hidden
        wait()
        self.assertFalse(holder.isVisible())
        main.resize(1300, 850)
        wait()
        self.assertTrue(holder.isVisible())


# ---------------------------------------------------------------------------- UDS data files
def legacy_uds(path: Path, name: str, data: np.ndarray, axis_names: list[str], axis_values: list[np.ndarray],
               info: dict | None = None) -> Path:
    header = [name, "Shape=" + ",".join(str(n) for n in data.shape), f"DataType={data.dtype.str}",
              "Axis Name=" + ",".join(axis_names),
              "Axis Value=" + ";".join(",".join(repr(float(v)) for v in values) for values in axis_values)]
    header += [f"{k}={v}" for k, v in (info or {}).items()] + [":INFO_END:", "loaded", ":PROC_HISTORY_END:",
                                                               ":HEADER_END:"]
    path.write_bytes(("\n".join(header) + "\n").encode("utf-8") + np.ascontiguousarray(data).tobytes())
    return path


class UdsFileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_older_binary_uds(self):
        maps = np.arange(60, dtype="<f8").reshape(3, 4, 5)                # (bias, rows from the bottom, columns)
        path = legacy_uds(self.dir / "map.uds", "dIdV map", maps, ["Bias (mV)", "Y (m)", "X (m)"],
                          [np.array([-10.0, 0.0, 10.0]), np.arange(4) * 1e-9, np.arange(5) * 1e-9],
                          {"Setpoint": "100 pA"})
        self.assertEqual(detect_reader(path).__name__, "UdsReader")
        self.assertFalse(detect_reader(path).listed)                              # (only its extension listed)
        grid = load_file(path)[0]
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape, (4, 5, 3))
        np.testing.assert_allclose(grid.sweep.values, [-0.01, 0.0, 0.01])          # mV → V
        self.assertEqual(grid.sweep.unit, "V")
        np.testing.assert_allclose(grid.channels[0].data[:, :, 2], maps[2][::-1])  # first row on top here
        self.assertAlmostEqual(grid.x_size, 5e-9)
        self.assertEqual(grid.metadata["Setpoint"], "100 pA")
        one = legacy_uds(self.dir / "topo.uds", "topo", maps[:1] * 1e-10, ["Bias (V)", "Y (m)", "X (m)"],
                         [np.array([0.5]), np.arange(4) * 1e-9, np.arange(5) * 1e-9])
        topo = load_file(one)[0]
        self.assertIsInstance(topo, ImageData)
        self.assertEqual(topo.shape, (4, 5))
        curves = np.vstack([np.linspace(0, 1, 7), np.linspace(1, 0, 7)])
        spectra = load_file(legacy_uds(self.dir / "curves.uds", "line cut", curves, ["Distance (nm)", "Bias (V)"],
                                       [np.array([0.0, 2.0]), np.linspace(-1, 1, 7)]))[0]
        self.assertIsInstance(spectra, SpectrumData)
        self.assertEqual([c.name for c in spectra.channels], ["Distance 0 nm", "Distance 2 nm"])
        broken = self.dir / "short.uds"
        broken.write_bytes(path.read_bytes()[:-40])
        with self.assertRaises(ReaderError):
            load_file(broken)

    def test_uds_kinds(self):
        values = np.exp(1j * np.linspace(0, 1, 5))
        out = uds_datasets(self.dir / "f.uds", "fft", values, [(np.arange(5.0), "q (1/m)", "")], {})
        self.assertEqual([c.name for c in out[0].channels], ["fft (real)", "fft (imaginary)"])
        with self.assertRaises(ReaderError):
            uds_datasets(self.dir / "f.uds", "4d", np.zeros((2, 2, 2, 2)), [], {})

    @unittest.skipIf(HAS_H5PY, "h5py is installed: the HDF5 files are read")
    def test_hdf5_needs_h5py(self):
        path = self.dir / "new.uds"
        path.write_bytes(HDF5_MAGIC + b"\0" * 64)
        with self.assertRaises(ReaderError) as caught:
            load_file(path)
        self.assertIn("h5py", str(caught.exception))

    @unittest.skipUnless(HAS_H5PY, "needs h5py")
    def test_hdf5_files(self):
        import h5py

        def write_uds(group, name, data, axes):  # (as the program writes them: compressed array, JSON attributes)
            group.attrs["name"] = name
            group.attrs["version"] = 2
            group.create_dataset("raw_data", data=data, compression="gzip")
            for k, (values, label, units) in enumerate(axes):
                axis = group.create_group(f"axes/{k}")
                axis.create_dataset("values", data=values)
                axis.attrs["label"], axis.attrs["units"] = label, units
                axis.attrs["ticks"] = "{}"
            group.attrs["info"] = json.dumps({"bias": 0.5})
            group.attrs["proc_history"] = json.dumps([{"step": "loaded", "params": {}}])
            group.attrs["landmarks"] = "{}"

        maps = np.random.default_rng(2).normal(size=(2, 6, 7))
        axes = [(np.array([0.1, 0.2]), "Bias (V)", "V"), (np.arange(6) * 1e-9, "Y (m)", "m"),
                (np.arange(7) * 1e-9, "X (m)", "m")]
        uds = self.dir / "new.uds"
        with h5py.File(uds, "w") as handle:
            handle.attrs["type_id"] = "uds"
            write_uds(handle, "map", maps, axes)
        grid = load_file(uds)[0]
        np.testing.assert_allclose(grid.channels[0].data[:, :, 1], maps[1][::-1])
        self.assertEqual(grid.metadata["bias"], 0.5)
        self.assertEqual(grid.sweep.name, "Bias")
        self.assertAlmostEqual(grid.x_size, 7e-9)
        archive = self.dir / "work.apws"
        with h5py.File(archive, "w") as handle:
            handle.attrs["type_id"] = "workspace_archive"
            items = handle.create_group("items", track_order=True)
            for k, name in enumerate(("first", "second")):
                item = items.create_group(f"{k:08d}")
                item.attrs["name"], item.attrs["type_id"] = name, "uds"
                item.attrs["alias"] = "renamed" if k == 0 else ""
                write_uds(item.create_group("payload"), name, maps * (k + 1), axes)
            plot = items.create_group("00000002")                     # a plot in the workspace: its curves
            plot.attrs["name"], plot.attrs["type_id"] = "plot", "scene_plot"
            payload = plot.create_group("payload")
            payload.attrs["payload"] = "{}"
            write_uds(payload.create_group("arrays/axes_0/artist_0"), "curve", np.linspace(0, 1, 9)[None, :],
                      [(np.array([0.0]), "Curve", ""), (np.linspace(-1, 1, 9), "Bias (V)", "V")])
        loaded = load_file(archive)
        self.assertEqual([d.name for d in loaded], ["renamed", "second", "plot (curve)"])   # (the alias shown)
        np.testing.assert_allclose(loaded[1].channels[0].data[:, :, 0], (2 * maps[0])[::-1])
        self.assertIsInstance(loaded[2], SpectrumData)
        scene = self.dir / "plot.scplot"
        with h5py.File(scene, "w") as handle:
            handle.attrs["type_id"] = "scene_plot"
            handle.attrs["payload"] = "{}"
            write_uds(handle.create_group("arrays/axes_0/artist_0"), "curve", np.linspace(0, 1, 9)[None, :],
                      [(np.array([0.0]), "Curve", ""), (np.linspace(-1, 1, 9), "Bias (V)", "V")])
        self.assertIsInstance(load_file(scene)[0], SpectrumData)


if __name__ == "__main__":
    unittest.main()
