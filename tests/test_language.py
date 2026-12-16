# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""File ▸ Settings ▸ General Settings ▸ Language (user's wish): the windows in English or one of 19 other languages
(Arabic from right to left, its graphs left to right) — the texts translated as they are shown, back to English at
once, the English kept for the code that needs it (saved tool bar layouts, the manual's menu paths), the tables of the
languages complete and well formed."""

from __future__ import annotations

import os
import re
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import shiboken6  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

import yispm  # noqa: E402
from yispm.gui import language, portable, representation, watermark, welcome  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui import manual  # noqa: E402
from yispm.gui.manual import translation as manual_translation  # noqa: E402
from yispm.gui.manual.window import menu_actions  # noqa: E402
from yispm.gui.toolbar_editor import tool_key  # noqa: E402

SPANISH = {"File": "Archivo", "Open": "Abrir", "Settings": "Configuración", "Edit": "Edición",
           "Flooding": "Inundación", "Image & Movie Settings": "Imagen y película", "Rock & roll": "Rock & roll",
           "Family": "Familia", "Language": "Idioma", "Close": "Cerrar", "Flatten": "Aplanar",
           "Global plane": "Plano global", "Equalize": "Ecualizar",
           "If {app} contributes to your published research, please cite the software":
               "Si {app} contribuye a su investigación publicada, cite el software",
           "Please also cite the WSxM software": "Cite también el software WSxM",
           "I accept": "Acepto", "I decline": "No acepto"}


def use(code: str, texts: dict | None = None):
    """The program in ``code`` with the table ``texts`` (instead of the real one)."""
    with mock.patch.object(language, "table", lambda _code: dict(texts or {})):
        language.set_language(code)


class TranslateTests(unittest.TestCase):
    def tearDown(self):
        use("en")

    def test_split_and_translate(self):
        self.assertEqual(language.split("&Open..."), ("Open", "O", "..."))
        self.assertEqual(language.split("Family :"), ("Family", "", " :"))
        self.assertEqual(language.split("Image && Movie Settings"), ("Image & Movie Settings", "", ""))
        self.assertEqual(language.split("Save &As…"), ("Save As", "A", "…"))
        for code, open_text, family in (("es", "&Abrir...", "Familia:"), ("fr", "&Abrir...", "Familia :"),
                                        ("zh_CN", "Abrir(&O)...", "Familia：")):
            self.assertEqual(language.translate("&Open...", code=code, texts=SPANISH), open_text, code)
            self.assertEqual(language.translate("Family :", code=code, texts=SPANISH), family, code)
        self.assertEqual(language.translate("Image && Movie Settings", texts=SPANISH), "Imagen y película")
        self.assertEqual(language.translate("Rock && roll", texts=SPANISH), "Rock && roll")  # ("&" kept literal)
        self.assertIsNone(language.translate("scan.sxm", texts=SPANISH))                   # (data: as it is)
        use("es", SPANISH)
        self.assertEqual(language.translate_title("Flooding — scan.sxm"), "Inundación — scan.sxm")
        self.assertEqual(language.tr("Open"), "Abrir")
        self.assertEqual(language.tr("Nothing like this"), "Nothing like this")

    def test_languages_offered(self):
        self.assertEqual([code for code, _name in language.LANGUAGES],
                         ["en", "es", "zh_CN", "fr", "de", "fi", "hi", "pt_BR", "ja", "ko", "cs", "it", "ru", "pl", "ar",
                          "kk", "te", "vi", "nl", "uk", "el", "th", "ro", "sv", "hu"])
        self.assertEqual(language.DEFAULT, "en")
        self.assertEqual(language.language_name("zh_CN"), "简体中文")
        self.assertEqual(language.language_name("ja"), "日本語")
        self.assertEqual(language.language_name("ru"), "Русский")
        self.assertEqual(language.language_name("ar"), "العربية")
        self.assertEqual(language.language_name("kk"), "Қазақша")
        self.assertEqual(language.language_name("te"), "తెలుగు")
        for code in ("ja", "ko", "hi", "ar", "te"):  # (non-Latin scripts: the accelerator after the name)
            self.assertEqual(language.translate("&Open...", code=code, texts=SPANISH), "Abrir(&O)...", code)
        self.assertEqual(language.translate("Family :", code="ja", texts=SPANISH), "Familia：")
        for code in ("pt_BR", "cs", "it", "ru", "pl", "kk", "vi", "nl", "uk"):  # (Cyrillic too: the word's own letter)
            self.assertEqual(language.translate("&Open...", code=code, texts=SPANISH), "&Abrir...", code)
        self.assertEqual([code for code, _name in language.LANGUAGES if language.right_to_left(code)], ["ar"])

    def test_arabic_right_to_left_but_not_the_graphs(self):
        """Arabic: the windows laid out from right to left (Qt's way), the graphs left to right — x growing to the
        right, the y axis on the left of its graph —, made before or after the language was chosen; back to left to
        right with another language."""
        import pyqtgraph as pg

        rtl, ltr = QtCore.Qt.LayoutDirection.RightToLeft, QtCore.Qt.LayoutDirection.LeftToRight
        before = pg.PlotWidget()
        use("ar", SPANISH)
        self.assertEqual(APP.layoutDirection(), rtl)
        self.assertEqual(language.translate("&Open...", texts=SPANISH), "Abrir(&O)...")
        window = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(window)
        label, after = QtWidgets.QLabel("Family :"), pg.PlotWidget()
        layout.addWidget(label)
        layout.addWidget(after)
        window.resize(500, 300)
        window.show()
        APP.processEvents()
        self.assertGreater(label.x(), after.x())                             # the window: from right to left
        self.assertEqual(label.text(), "Familia:")
        for plot in (before, after):
            plot.resize(400, 300)
            plot.show()
            APP.processEvents()
            item = plot.getPlotItem()
            self.assertEqual((plot.layoutDirection(), item.layoutDirection()), (ltr, ltr))
            axis, box = item.getAxis("left"), item.getViewBox()
            self.assertLess(axis.mapRectToScene(axis.boundingRect()).center().x(),
                            box.mapRectToScene(box.boundingRect()).center().x())  # the y axis on the left
        lines = watermark.watermark_text().splitlines()                      # the citations isolated left to right
        self.assertTrue(lines[0].endswith(f"⁦{yispm.CITATION}⁩"), lines[0])
        self.assertTrue(lines[1].endswith(f"⁦{yispm.WSXM_CITATION}.⁩"), lines[1])
        use("es", SPANISH)
        self.assertEqual(APP.layoutDirection(), ltr)
        self.assertNotIn("⁦", watermark.watermark_text())
        use("en")
        self.assertEqual(APP.layoutDirection(), ltr)
        for widget in (window, before):
            widget.deleteLater()
        APP.processEvents()


class ProgramTests(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow(open_browser=False)
        self.main.show()
        APP.processEvents()

    def tearDown(self):
        use("en")
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()

    def test_live_switch_and_back(self):
        main = self.main
        file_menu = main.file_menu.menuAction()
        keys = {id(action): tool_key(action) for group in main._image_tool_groups for action in group}
        paths = dict((path, action) for path, action in menu_actions(main.menuBar()))
        self.assertIn("File ▸ Open", paths)
        use("es", SPANISH)
        self.assertEqual(file_menu.text(), "&Archivo")
        self.assertEqual(main.act_open.text(), "&Abrir...")
        self.assertEqual(main.act_representation.text(), "&Configuración...")
        self.assertEqual(language.source_text(main.act_open), "&Open...")
        # the code that needs the English still finds it: saved tool bar layouts, the manual's menu paths
        translated = [action for group in main._image_tool_groups for action in group
                      if not isinstance(action, QtWidgets.QWidgetAction) and action.text() != language.source_text(action)]
        self.assertTrue(translated)                                          # (tools shown in Spanish…)
        self.assertEqual({id(action): tool_key(action) for group in main._image_tool_groups for action in group},
                         keys)                                               # (…known by their English names)
        self.assertEqual(dict(menu_actions(main.menuBar())), paths)
        # a window made now: translated as it is shown; a list of choices: never
        dialog = QtWidgets.QDialog(main)
        dialog.setWindowTitle("Flooding — scan.sxm")
        layout = QtWidgets.QVBoxLayout(dialog)
        button, label, combo = QtWidgets.QPushButton("&Close"), QtWidgets.QLabel("Family :"), QtWidgets.QComboBox()
        combo.addItems(["Open", "File"])
        group = QtWidgets.QGroupBox("Settings")
        for widget in (button, label, combo, group):
            layout.addWidget(widget)
        dialog.show()
        APP.processEvents()
        self.assertEqual((button.text(), label.text(), group.title()), ("&Cerrar", "Familia:", "Configuración"))
        self.assertEqual(dialog.windowTitle(), "Inundación — scan.sxm")
        self.assertEqual([combo.itemText(k) for k in range(2)], ["Open", "File"])
        # a text the program sets later: translated too
        main.act_open.setText("&Edit")
        self.assertEqual(main.act_open.text(), "&Edición")
        main.act_open.setText("&Open...")
        # back to English: every text as the program wrote it
        use("en")
        self.assertEqual((file_menu.text(), main.act_open.text(), main.act_representation.text()),
                         ("&File", "&Open...", "&Settings..."))
        self.assertEqual((button.text(), label.text(), group.title(), dialog.windowTitle()),
                         ("&Close", "Family :", "Settings", "Flooding — scan.sxm"))
        if portable.ADAPTED_TEXTS:  # (macOS, Linux: kept in English for the texts of the system — ⌘, Copy Vector...)
            self.assertIsNotNone(language._state["translator"])
        else:
            self.assertIsNone(language._state["translator"])                # (Windows, English: nothing installed)
        dialog.deleteLater()

    def test_setting_saved_and_applied(self):
        main = self.main
        settings = representation.RepresentationSettings(language="fr")
        store = QtCore.QSettings()
        settings.save(store)
        self.assertEqual(representation.RepresentationSettings.load(store).language, "fr")
        self.assertEqual(representation.RepresentationSettings(language="xx").checked().language, "en")
        dialog = representation.RepresentationDialog(representation.current(), ["All Supported Files"], main)
        codes = [dialog.combo_language.itemData(k) for k in range(dialog.combo_language.count())]
        self.assertEqual(codes, [code for code, _name in language.LANGUAGES])
        dialog.combo_language.setCurrentIndex(codes.index("es"))
        chosen = dialog.settings()
        self.assertEqual(chosen.language, "es")
        dialog.deleteLater()
        with mock.patch.object(language, "table", lambda _code: dict(SPANISH)):
            main.apply_representation(chosen)
        self.assertEqual(language.current(), "es")
        self.assertEqual(main.act_open.text(), "&Abrir...")
        self.assertTrue(main.mdi.watermark.startswith(f"Si {yispm.APP_NAME} contribuye"))
        self.assertIn(yispm.CITATION, main.mdi.watermark)                    # (the citations as they are)
        self.assertIn(yispm.WSXM_CITATION, main.mdi.watermark)
        main.apply_representation(representation.RepresentationSettings(language="en"))
        self.assertEqual(main.mdi.watermark, yispm.WATERMARK)
        self.assertEqual(main.act_open.text(), "&Open...")

    def test_user_manual_in_another_language(self):
        """Help ▸ User manual in a language other than English: it opens and its tool bar works (the Back button's
        action was lost on the Python side, "Internal C++ object already deleted"); a language chosen while it is open
        reaches every window (its dict "actions" hid QWidget.actions(): the change stopped half-way, the windows
        left in two languages).  (Spanish: the manual's own words; German: its window in the program's German.)"""
        use("es", {**SPANISH, "Back": "Atrás"})
        self.main.settings.remove("manual/page")  # (the first page: not the one read last by another test)
        window = self.main.show_manual()
        APP.processEvents()
        self.assertTrue(shiboken6.isValid(window.act_back))
        self.assertEqual(window.act_back.text(), manual_translation.load("es").ui["Back"])
        window.show_page("reference.menus")
        window.back()
        self.assertEqual(window.current, manual.HOME)
        with mock.patch.object(language, "table", lambda _code: {"File": "Datei", "Back": "Zurück"}):
            self.main.apply_representation(representation.RepresentationSettings(language="de"))
        self.assertEqual((self.main.file_menu.menuAction().text(), window.act_back.text()), ("&Datei", "Zurück"))
        self.main.apply_representation(representation.RepresentationSettings(language="en"))
        self.assertEqual((self.main.file_menu.menuAction().text(), window.act_back.text()), ("&File", "Back"))
        window.close()

    def test_objects_made_by_qt_stay_usable(self):
        """A tool bar's button and a form's label are made by Qt: translating them must not lose, on the Python side,
        the action or the field the program holds (PySide ties an object a widget returns to the widget's wrapper)."""
        use("es", SPANISH)
        window = QtWidgets.QWidget()
        bar = QtWidgets.QToolBar(window)
        action = bar.addAction("Open")                         # (the action and its button made by Qt)
        spin = QtWidgets.QSpinBox()
        field = spin.findChild(QtWidgets.QLineEdit)            # (a field made by Qt, held by the program)
        form = QtWidgets.QFormLayout()
        form.addRow("Family :", field)                         # (the label made by Qt, its buddy the field)
        layout = QtWidgets.QVBoxLayout(window)
        layout.addWidget(bar)
        layout.addLayout(form)
        window.show()
        APP.processEvents()
        language.translate_all()
        self.assertTrue(shiboken6.isValid(action) and shiboken6.isValid(field))
        self.assertEqual(action.text(), "Abrir")
        self.assertEqual(form.labelForField(field).text(), "Familia:")
        window.deleteLater()

    def test_a_failing_widget_does_not_stop_the_change(self):
        """One widget that cannot be translated is passed over (and reported): the others still change language."""
        use("es", SPANISH)
        odd = QtWidgets.QWidget()
        odd.actions = {}  # (a window keeping something else under the name of QWidget.actions(): Qt's is read)
        odd.addAction("Open")
        broken, button = QtWidgets.QLabel("Close"), QtWidgets.QPushButton("Open")
        real = language.translate_widget

        def translate(widget):
            if widget is broken:
                raise ValueError("cannot be translated")
            real(widget)

        with mock.patch.object(language, "translate_widget", side_effect=translate), \
                mock.patch.object(language.traceback, "print_exc") as report:
            language.translate_all([broken, odd, button])
        report.assert_called_once()
        self.assertEqual((button.text(), QtWidgets.QWidget.actions(odd)[0].text()), ("Abrir", "Abrir"))
        for widget in (odd, broken, button):
            widget.deleteLater()

    def test_window_system_menu_follows_the_language(self):
        """The system menu of a workspace window (Restore, Close...): made by Qt in the language in use, it still
        changes language with every other text, and back to English."""
        use("es", {**SPANISH, "Restore": "Restaurar", "Close": "Cerrar"})
        sub = self.main.mdi.addSubWindow(QtWidgets.QLabel("scan.sxm"))
        sub.show()
        APP.processEvents()
        menu = sub.systemMenu()
        self.assertIn("&Cerrar", [a.text() for a in menu.actions()])
        use("de", {"Close": "Schließen", "Restore": "Wiederherstellen"})
        self.assertTrue({"&Schließen", "&Wiederherstellen"} <= {a.text() for a in menu.actions()})
        use("en")
        self.assertTrue({"&Close", "&Restore"} <= {a.text() for a in menu.actions()})
        sub.close()

    def test_welcome_window_translated(self):
        use("es", SPANISH)
        self.assertEqual(watermark.watermark_text().splitlines()[1],
                         f"Cite también el software WSxM: {yispm.WSXM_CITATION}.")
        dialog = welcome.WelcomeDialog(self.main)
        dialog.show()
        APP.processEvents()
        text = dialog.text.text()
        self.assertIn(f"Si {yispm.APP_NAME} contribuye a su investigación publicada, cite el software:", text)
        self.assertIn(yispm.DOI, text)
        self.assertEqual((dialog.btn_accept.text(), dialog.btn_decline.text()), ("Acepto", "No acepto"))
        self.assertIn("<b>Acepto</b>", text)
        dialog.close()  # (a modal window left open makes the program look busy to the tests that follow)
        dialog.deleteLater()


class TableTests(unittest.TestCase):
    PLACEHOLDER = re.compile(r"\{\w+\}")
    SAME_AS_ENGLISH = {("it", "File"), ("nl", "Help")}  # (the same word in the language: left out of its table)

    def test_tables_complete_and_well_formed(self):
        essential = ("File", "Edit", "View", "Process", "Advanced process", "Window", "Help", "Settings",
                     "General Settings", "Language", "Open", "Data Browser", "I accept", "I decline", "Ready",
                     "Welcome to {app}, a software package for the analysis and processing of scanning probe "
                     "microscopy (SPM) data, inspired by the world-renowned WSxM software ({link}).",
                     "If {app} contributes to your published research, please cite the software",
                     "Please also cite the WSxM software", "Adapted from")
        for code, _name in language.LANGUAGES[1:]:
            with self.subTest(language=code):
                texts = language.table(code)
                self.assertGreater(len(texts), 1000)
                for key in essential:
                    if (code, key) not in self.SAME_AS_ENGLISH:
                        self.assertIn(key, texts)
                for key, value in texts.items():
                    self.assertTrue(value.strip(), key)
                    self.assertEqual(sorted(self.PLACEHOLDER.findall(key)), sorted(self.PLACEHOLDER.findall(value)),
                                     key)
                    self.assertFalse("&" in value and "&" not in key, key)
                    self.assertNotIn("\n", value, key)
                    self.assertIsNone(re.search(r"(\.\.\.|…|[:：])\s*$", value), (key, value))
        self.assertEqual(language.table("en"), {})


if __name__ == "__main__":
    unittest.main()
