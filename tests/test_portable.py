# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of what differs between Windows, macOS and Linux (user's wish: the source runs on the three; yispm.gui.portable):
the settings of QSettings() in the main window's, the figures' text sizes (macOS: 72 dots per inch, simulated with
QT_FONT_DPI), the keys named ⌘ / ⌥ and the delete key (⌫) on macOS, Copy Vector Graphics outside Windows (translated,
the English kept), the wheel's steps on touchpads, the data browser's places on macOS / Linux, the Light / Dark colours
on Linux desktops that do not follow the program, the application data folder, MP4, lists wide enough for their names.
On Windows, the program as before."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.gui import clipboard, curve_style, folder_model, language, palettes, portable, theme, video  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class SettingsTests(unittest.TestCase):
    def test_bare_settings_are_the_main_windows(self):
        """app.run gives the application the main window's organization: QSettings() (Set as default for new graphs,
        the scale bar's design...) then reads and writes the main window's settings — without it they were kept
        nowhere on Windows (the registry needs an organization)."""
        source = (ROOT / "yispm" / "gui" / "app.py").read_text(encoding="utf-8")
        self.assertIn("app.setOrganizationName(SETTINGS_ORG)", source)
        names = (APP.organizationName(), APP.applicationName())
        self.addCleanup(lambda: (APP.setOrganizationName(names[0]), APP.setApplicationName(names[1])))
        APP.setOrganizationName(main_module.SETTINGS_ORG)
        APP.setApplicationName(main_module.SETTINGS_APP)
        main = QtCore.QSettings(QtCore.QSettings.defaultFormat(), QtCore.QSettings.Scope.UserScope,
                                main_module.SETTINGS_ORG, main_module.SETTINGS_APP)
        self.assertEqual(QtCore.QSettings().fileName(), main.fileName())
        style = curve_style.CurveStyle()
        style.text_size = 13
        curve_style.save_default(style)
        try:
            main.sync()
            self.assertTrue(main.value(curve_style.DEFAULT_KEY, ""))               # in the main window's settings
            self.assertEqual(curve_style.saved_default().text_size, 13)
        finally:
            curve_style.save_default(None)


class FigureTextTests(unittest.TestCase):
    def test_points_are_four_thirds_of_a_pixel_everywhere(self):
        self.assertEqual(portable.font_dpi(), 96.0)                     # (this screen, as Windows' and Linux's)
        self.assertIs(portable.figure_pt(9), 9)                         # the same number: Windows unchanged
        self.assertEqual(f"{portable.figure_pt(9)}pt", "9pt")
        with mock.patch.object(portable, "font_dpi", return_value=72.0):  # macOS
            self.assertAlmostEqual(portable.figure_pt(9), 12.0)
            self.assertAlmostEqual(portable.figure_pt(7.5), 10.0)

    def test_svg_size_as_figures_have_it(self):
        svg = (b'<?xml version="1.0"?>\n<svg width="141.111mm" height="105.833mm"\n viewBox="0 0 400 300">'
               b"</svg>")
        self.assertIs(clipboard.physical_size(svg, 400, 300, 96), svg)  # 96 dots per inch: as written
        fixed = clipboard.physical_size(svg, 400, 300, 72)
        self.assertIn(b'<svg width="105.833mm" height="79.375mm"', fixed)  # 400 px at 96 per inch
        self.assertIn(b'viewBox="0 0 400 300"', fixed)

    def test_macos_resolution_gives_the_same_figures(self):
        """A run with the screen of macOS (72 logical dots per inch: QT_FONT_DPI) writes the same figure as one at 96:
        a 9 pt text 12 px high, the same size in mm, the same PDF page."""
        script = textwrap.dedent("""
            import json, re, sys, tempfile
            from pathlib import Path
            from PySide6 import QtCore, QtGui, QtWidgets
            app = QtWidgets.QApplication([])
            import pyqtgraph as pg
            from yispm.gui import clipboard, export, image_style, portable
            font = image_style.font("Arial", 9.0)
            def paint(painter):
                painter.setFont(font)
                painter.drawText(10, 40, "Bias (V)")
            svg = clipboard.drawing_svg(paint, 400, 300).decode()
            plot = pg.PlotWidget()
            plot.resize(480, 360)
            plot.setLabel("bottom", "Bias", units="V", **{"font-size": f"{portable.figure_pt(10)}pt"})
            plot.show()
            app.processEvents()
            pdf = Path(tempfile.mkdtemp()) / "plot.pdf"
            export.write_pdf(pdf, plot, map_only=False)
            box = re.search(rb"/MediaBox \\[([^\\]]+)\\]", pdf.read_bytes()).group(1).decode()
            print(json.dumps({"dpi": portable.font_dpi(), "pixels": QtGui.QFontMetricsF(font).height(),
                              "font_sizes": re.findall(r'font-size="([^"]+)"', svg),
                              "size": re.search(r'<svg width="([^"]+)" height="([^"]+)"', svg).groups(),
                              "box": [round(float(v), 2) for v in box.split()]}))
        """)
        results = []
        for dpi in (None, "72"):
            env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(ROOT)}
            env.pop("QT_FONT_DPI", None)
            if dpi:
                env["QT_FONT_DPI"] = dpi
            done = subprocess.run([sys.executable, "-c", script], cwd=ROOT, env=env, capture_output=True, text=True,
                                  timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr)
            import json
            results.append(json.loads(done.stdout.strip().splitlines()[-1]))
        windows, mac = results
        self.assertEqual((windows["dpi"], mac["dpi"]), (96.0, 72.0))
        self.assertAlmostEqual(mac["pixels"], windows["pixels"])      # 9 pt: as high at 72 dpi as at 96 (¾ before)
        if sys.platform == "win32":
            self.assertEqual(windows["pixels"], 12.0)                 # (9 pt = 12 px: Arial's height on Windows)
        self.assertEqual(mac["font_sizes"], windows["font_sizes"])
        self.assertEqual(mac["size"], windows["size"])                # the same size in mm
        self.assertEqual(mac["box"], windows["box"])                  # the same PDF page


class KeyTests(unittest.TestCase):
    def test_delete_keys(self):
        self.assertEqual([k.toString() for k in portable.delete_keys("win32")], ["Del"])
        self.assertEqual([k.toString() for k in portable.delete_keys("linux")], ["Del"])
        self.assertEqual([k.toString() for k in portable.delete_keys("darwin")], ["Backspace", "Del"])  # ⌫ first

    def test_key_names(self):
        text = "Undo: Ctrl+Z; Ctrl / Shift + click; Alt + arrow keys; Controls, Altitude"
        self.assertEqual(portable.key_names(text, "win32"), text)
        self.assertEqual(portable.key_names(text, "linux"), text)
        self.assertEqual(portable.key_names(text, "darwin"),
                         "Undo: ⌘+Z; ⌘ / Shift + click; ⌥ + arrow keys; Controls, Altitude")

    def test_platform_labels(self):
        self.assertEqual(portable.platform_label("Copy Enhanced &Metafile", "win32"), "Copy Enhanced &Metafile")
        self.assertEqual(portable.platform_label("Copy Enhanced &Metafile", "linux"), "Copy &Vector Graphics")
        self.assertEqual(portable.shown_text("Copy Enhanced Metafile &With Scale", "darwin"),
                         "Copy Vector Graphics &With Scale")
        self.assertEqual(portable.platform_label("&Copy", "linux"), "&Copy")

    def test_main_window_delete_key(self):
        window = main_module.MainWindow(open_browser=False)
        self.addCleanup(window.deleteLater)
        self.assertEqual([k.toString() for k in window._delete_key.keys()],
                         [k.toString() for k in portable.delete_keys()])
        if portable.ADAPTED_TEXTS:  # (macOS, Linux: shown with the system's name, the English kept for the program)
            self.assertEqual(window.act_copy_vector.text(), "Copy &Vector Graphics")
        else:
            self.assertEqual(window.act_copy_vector.text(), "Copy Enhanced &Metafile")   # Windows: as before
            self.assertIn("(Enhanced Metafile)", window.act_copy_vector.statusTip())
            self.assertEqual(window.act_representation.menuRole(), QtGui.QAction.MenuRole.TextHeuristicRole)


class ShownTextTests(unittest.TestCase):
    """Outside Windows the translator shows the system's texts, in English too, the English kept for the program."""

    def setUp(self):
        self.patches = [mock.patch.object(portable, "ADAPTED_TEXTS", True),
                        mock.patch.object(portable, "platform_label",
                                          lambda text, platform=None: portable.NON_WINDOWS_LABELS.get(text, text)),
                        mock.patch.object(portable, "key_names",
                                          lambda text, platform=None: portable._KEY_NAMES[0][0].sub("⌘", text))]
        for patch in self.patches:
            patch.start()
        language._install_translator(APP, language.current())

    def tearDown(self):
        for patch in self.patches:
            patch.stop()
        language.set_language("en")
        language._install_translator(APP, "en")

    def test_vector_copy_and_keys(self):
        self.assertTrue(language.needs_translator("en"))
        self.assertIsNotNone(language._state["translator"])
        menu = QtWidgets.QMenu()
        self.addCleanup(menu.deleteLater)
        action = menu.addAction("Copy Enhanced &Metafile")
        APP.processEvents()
        language.translate_action(action)
        self.assertEqual(action.text(), "Copy &Vector Graphics")
        self.assertEqual(language.source_text(action), "Copy Enhanced &Metafile")     # (the manual finds it so)
        label = QtWidgets.QLabel("Ctrl+click: one more")
        self.addCleanup(label.deleteLater)
        language.translate_widget(label)
        self.assertEqual(label.text(), "⌘+click: one more")
        self.assertEqual(language.source_text(label), "Ctrl+click: one more")
        plain = QtWidgets.QLabel("Bias")
        self.addCleanup(plain.deleteLater)
        language.translate_widget(plain)
        self.assertIsNone(plain.property(language.SOURCE))                              # (nothing to change)
        language.set_language("es")
        language.translate_action(action)
        self.assertEqual(action.text(), "&Copiar gráficos vectoriales")                 # (its letter: V's place)
        self.assertEqual(language.source_text(action), "Copy Enhanced &Metafile")

    def test_every_language_has_the_new_texts(self):
        for code, _name in language.LANGUAGES[1:]:
            texts = language.table(code)
            for key in ("Copy Vector Graphics", "Copy Vector Graphics With Scale", portable.FONT_NOTE):
                with self.subTest(language=code, key=key):
                    self.assertTrue(texts.get(key, "").strip())


class MacAdapterTests(unittest.TestCase):
    def test_tooltips_status_tips_rich_labels_and_menus(self):
        adapter = portable.MacAdapter()
        window = QtWidgets.QMainWindow()
        self.addCleanup(window.deleteLater)
        child = QtWidgets.QWidget()
        window.setCentralWidget(child)
        child.installEventFilter(adapter)
        bar = window.statusBar()  # (a main window shows status tips in its status bar once it has one)
        QtCore.QCoreApplication.sendEvent(child, QtGui.QStatusTipEvent("Undo: Ctrl+Z"))
        self.assertEqual(bar.currentMessage(), "Undo: ⌘+Z")
        label = QtWidgets.QLabel("<b>OK</b> (Ctrl+Z undoes)")
        self.addCleanup(label.deleteLater)
        label.installEventFilter(adapter)
        label.show()
        self.assertEqual(label.text(), "<b>OK</b> (⌘+Z undoes)")
        menu = QtWidgets.QMenu()
        self.addCleanup(menu.deleteLater)
        menu.installEventFilter(adapter)
        settings = menu.addAction("Settings...")                                    # (Qt would move it on macOS)
        quit_action = QtGui.QAction("Quit", menu)
        quit_action.setMenuRole(QtGui.QAction.MenuRole.QuitRole)
        menu.addAction(quit_action)
        self.assertEqual(settings.menuRole(), QtGui.QAction.MenuRole.NoRole)
        self.assertEqual(quit_action.menuRole(), QtGui.QAction.MenuRole.QuitRole)   # (one given on purpose: kept)
        bar = portable.MacStatusBar()
        self.addCleanup(bar.deleteLater)
        bar.showMessage("Ctrl / Shift + click to add more", 5000)
        self.assertEqual(bar.currentMessage(), "⌘ / Shift + click to add more")
        self.assertIsNone(portable.install(APP, platform="win32"))                  # (Windows: nothing installed)


class WheelTests(unittest.TestCase):
    def test_notches_and_touchpads(self):
        wheel = portable.WheelSteps()
        self.assertEqual([wheel.steps(120), wheel.steps(-120), wheel.steps(240)], [1, -1, 2])  # a mouse: as before
        self.assertEqual([wheel.steps(15) for _ in range(8)], [0, 0, 0, 0, 0, 0, 0, 1])       # a touchpad: adds up
        self.assertEqual([wheel.steps(100), wheel.steps(-30)], [0, 0])     # (turned back: the rest forgotten)
        self.assertEqual(wheel.steps(-90), -1)
        self.assertEqual(wheel.steps(0), 0)
        self.assertAlmostEqual(portable.wheel_factor(120, 1.1), 1.1)
        self.assertAlmostEqual(portable.wheel_factor(-120, 1.1), 1 / 1.1)
        self.assertAlmostEqual(portable.wheel_factor(12, 1.1), 1.1 ** 0.1)


def wheel(pixels=(0, 0), angle=(0, 0), phase=QtCore.Qt.ScrollPhase.NoScrollPhase,
          modifiers=QtCore.Qt.KeyboardModifier.NoModifier) -> QtGui.QWheelEvent:
    middle = QtCore.QPointF(150, 100)
    return QtGui.QWheelEvent(middle, middle, QtCore.QPoint(*pixels), QtCore.QPoint(*angle),
                             QtCore.Qt.MouseButton.NoButton, modifiers, phase, False)


class RoutineCanvasTests(unittest.TestCase):
    """The diagram of the routine editor on a touchpad (no middle button to pan: a Mac's, a laptop's): two fingers pan,
    a pinch or Ctrl (⌘) with two fingers zooms; a mouse's wheel zooms, as before — and on Windows all as before."""

    def setUp(self):
        from yispm.gui import routine_editor

        self.scene = routine_editor.RoutineScene()
        self.scene.setSceneRect(-3000, -3000, 6000, 6000)
        self.view = routine_editor.RoutineView(self.scene)
        self.view.resize(300, 200)
        self.view.show()
        self.view.centerOn(0, 0)
        self.addCleanup(self.view.deleteLater)

    def system(self, name: str):
        return mock.patch.multiple(portable, WINDOWS=name == "win32", MAC=name == "darwin",
                                   LINUX=name == "linux")

    def place(self) -> tuple[int, int]:
        return self.view.horizontalScrollBar().value(), self.view.verticalScrollBar().value()

    def test_fingers_pan_a_wheel_zooms(self):
        swipe = dict(pixels=(-12, 30), angle=(-24, 60))
        for name, fingers in (("darwin", wheel(**swipe, phase=QtCore.Qt.ScrollPhase.ScrollUpdate)),
                              ("darwin", wheel(**swipe, phase=QtCore.Qt.ScrollPhase.ScrollMomentum)),
                              ("linux", wheel(**swipe))):
            with self.subTest(name), self.system(name):
                self.view.resetTransform()
                x, y = self.place()
                self.view.wheelEvent(fingers)
                self.assertEqual(self.place(), (x + 12, y - 30))                 # the diagram follows the fingers
                self.assertEqual(self.view.transform().m11(), 1.0)
        for name, notch in (("darwin", wheel(pixels=(0, 24), angle=(0, 120))),  # (a Mac's wheel has pixels too)
                            ("linux", wheel(angle=(0, 120))),
                            ("win32", wheel(**swipe, phase=QtCore.Qt.ScrollPhase.ScrollUpdate)),  # (as before)
                            ("darwin", wheel(**swipe, phase=QtCore.Qt.ScrollPhase.ScrollUpdate,
                                             modifiers=QtCore.Qt.KeyboardModifier.ControlModifier))):  # ⌘ + fingers
            with self.subTest(name), self.system(name):
                self.view.resetTransform()
                self.view.wheelEvent(notch)
                self.assertGreater(self.view.transform().m11(), 1.0)

    def test_pinch_zooms(self):
        self.view.resetTransform()
        here = QtCore.QPointF(150, 100)
        pinch = QtGui.QNativeGestureEvent(QtCore.Qt.NativeGestureType.ZoomNativeGesture,
                                          QtGui.QPointingDevice.primaryPointingDevice(), 2, here, here,
                                          self.view.viewport().mapToGlobal(here), 0.25, QtCore.QPointF())
        QtWidgets.QApplication.sendEvent(self.view.viewport(), pinch)
        self.assertAlmostEqual(self.view.transform().m11(), 1.25)


class PlacesTests(unittest.TestCase):
    def test_home_and_mounted_drives(self):
        base = Path(tempfile.mkdtemp())
        home = base / "home" / "ana"
        media, mnt = base / "media" / "ana", base / "mnt"
        for folder in (home, media / "USB STICK", media / "Data 10", media / "Data 2", media / ".hidden", mnt / "nas"):
            folder.mkdir(parents=True)
        (media / "file.txt").write_text("not a drive")
        mounts = {str(media).replace("\\", "/"): "removable", str(mnt).replace("\\", "/"): "drive",
                  str(base / "missing").replace("\\", "/"): "network"}
        self.assertEqual(folder_model.places("win32"), [])
        found = folder_model.places("linux", home=str(home), mounts=mounts)
        self.assertEqual([(name, kind) for _path, name, kind in found],
                         [("ana (~)", "home"), ("Data 2", "removable"), ("Data 10", "removable"),
                          ("USB STICK", "removable"), ("nas", "drive")])
        self.assertTrue(all("\\" not in path for path, _name, _kind in found))
        self.assertTrue(found[1][0].endswith("/media/ana/Data 2"))

    @unittest.skipUnless(sys.platform == "win32", "the drives of Windows")
    def test_folder_model_on_windows_unchanged(self):
        model = folder_model.FolderModel()
        self.addCleanup(model.deleteLater)
        kinds = {model._node(model.index(k, 0)).kind for k in range(model.rowCount())}
        self.assertNotIn("home", kinds)                                   # (drives only, as before)


class ThemeTests(unittest.TestCase):
    def test_linux_stand_in_colours(self):
        """A Linux desktop that does not follow the program's Light / Dark: the presets' colours stand in."""
        self.addCleanup(theme.apply_theme, "auto")
        with mock.patch.object(portable, "LINUX", True), mock.patch.object(theme, "_windows_are", return_value=False):
            self.assertTrue(theme.apply_theme("dark"))
            self.assertEqual(theme._stand["scheme"], "dark")
            self.assertLess(APP.palette().color(QtGui.QPalette.ColorRole.Window).lightnessF(), 0.4)
            self.assertTrue(theme.is_dark())
            self.assertFalse(theme.apply_theme("light"))
            self.assertEqual(theme._stand["scheme"], "light")
        theme.apply_theme("auto")
        self.assertIsNone(theme._stand["scheme"])                       # the system's colours again

    def test_windows_never_stands_in(self):
        self.addCleanup(theme.apply_theme, "auto")
        with mock.patch.object(portable, "LINUX", False), mock.patch.object(theme, "_windows_are", return_value=False):
            theme.apply_theme("dark")
            self.assertIsNone(theme._stand["scheme"])


class FolderAndVideoTests(unittest.TestCase):
    def test_user_data_folder(self):
        with mock.patch.dict(os.environ, {"APPDATA": r"C:\Users\ana\AppData\Roaming", "XDG_DATA_HOME": ""}):
            self.assertEqual(palettes.user_data_folder("win32"), Path(r"C:\Users\ana\AppData\Roaming") / "YiSPM")
            self.assertEqual(palettes.user_data_folder("darwin"),
                             Path.home() / "Library" / "Application Support" / "YiSPM")
            self.assertEqual(palettes.user_data_folder("linux"), Path.home() / ".local" / "share" / "YiSPM")

    def test_mp4(self):
        self.assertTrue(video.mp4_available("win32"))
        self.assertIsInstance(video.mp4_available("linux"), bool)        # (as Qt Multimedia answers here)


class WidgetSizeTests(unittest.TestCase):
    def test_lists_wide_enough_for_their_names(self):
        short = QtWidgets.QListWidget()
        self.addCleanup(short.deleteLater)
        short.addItems(["Data", "Fit"])
        portable.list_width(short, 118)
        short.show()
        self.assertEqual(short.width(), 118)                              # (the names fit: as laid out)
        long_names = QtWidgets.QListWidget()
        self.addCleanup(long_names.deleteLater)
        long_names.addItems(["A rather long name of a page that does not fit"])
        portable.list_width(long_names, 60)
        portable.list_width(long_names, 70)                               # (given again: one keeper, the last)
        long_names.show()
        self.assertGreater(long_names.width(), 70)
        self.assertGreaterEqual(long_names.width(), portable.needed_list_width(long_names))
        self.assertEqual(len(long_names.findChildren(portable._ListWidth)), 1)

    def test_fonts(self):
        self.assertTrue(portable.installed(""))
        font = portable.named_font("Arial")
        self.assertEqual(font.family(), "Arial")
        if sys.platform == "win32":
            self.assertEqual(font, QtGui.QFont("Arial"))                  # Windows: QFont(name), as before
        self.assertEqual(portable.font_note(QtGui.QFontInfo(QtGui.QFont()).family()), "")
        note = portable.font_note("No Such Font Family 123")
        if QtGui.QFontDatabase.families():  # (the off-screen platform knows no font: nothing to tell)
            self.assertTrue(note.startswith("No Such Font Family 123: not installed on this computer, drawn with "))
        else:
            self.assertEqual(note, "")
        portable._installed.clear()
        with mock.patch.object(QtGui.QFontDatabase, "hasFamily", return_value=False), \
                mock.patch.object(QtGui.QFontDatabase, "families", return_value=["Some Font"]):
            self.assertTrue(portable.font_note("Arial").startswith("Arial: not installed on this computer, drawn with "))
        portable._installed.clear()


class ManualTests(unittest.TestCase):
    def test_pages_as_the_system_shows_the_program(self):
        from types import SimpleNamespace

        from yispm.gui.manual.window import UserManualWindow

        english = SimpleNamespace(lang=SimpleNamespace(menu_path=lambda path: path))
        page = "Paste with Copy Enhanced Metafile (With Scale); Edit ▸ Copy Enhanced Metafile With Scale; Ctrl+Z"
        self.assertEqual(UserManualWindow.as_shown(english, page, "win32"), page)
        self.assertEqual(UserManualWindow.as_shown(english, page, "linux"),
                         "Paste with Copy Vector Graphics (With Scale); Edit ▸ Copy Vector Graphics With Scale; Ctrl+Z")
        self.assertTrue(UserManualWindow.as_shown(english, page, "darwin").endswith("; ⌘+Z"))
        texts = language.table("es")                                       # a page in Spanish: its menu names
        spanish = SimpleNamespace(lang=SimpleNamespace(
            menu_path=lambda path: language.translate(path, mnemonics=False, code="es", texts=texts) or path))
        page = "<m>Edición ▸ Copiar metarchivo mejorado con escala</m>, <m>Copiar metarchivo mejorado</m>"
        self.assertEqual(UserManualWindow.as_shown(spanish, page, "win32"), page)
        self.assertEqual(UserManualWindow.as_shown(spanish, page, "linux"),
                         "<m>Edición ▸ Copiar gráficos vectoriales con escala</m>, <m>Copiar gráficos vectoriales</m>")


if __name__ == "__main__":
    unittest.main()
