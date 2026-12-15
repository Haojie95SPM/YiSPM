# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The welcome window (each start: I accept opens the program, I decline closes it), the citation watermark of the
workspace (readable on every background), the citation texts and the designs to start from (user's wishes)."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported
# (no QT_QPA_FONTDIR here: set while the tests are imported, it would give every test of the run other fonts — and the
# sizes measured by other tests would change)

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

import yispm  # noqa: E402
from yispm.gui import custom_design, watermark, welcome  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402


def close(main) -> None:
    main._quitting = True
    main.close()
    main.deleteLater()
    APP.processEvents()


class CitationTextTests(unittest.TestCase):
    def test_repository_doi_and_citations(self):
        self.assertEqual(yispm.REPOSITORY_URL, "https://github.com/Haojie95SPM/YiSPM")
        self.assertEqual(yispm.DOI, "10.5281/zenodo.24692245")
        self.assertEqual(yispm.CITATION, "Haojie Guo, YiSPM: A software for SPM data analysis and processing, "
                                         f"version {yispm.VERSION} (2026), DOI: 10.5281/zenodo.24692245.")
        self.assertIn("Rev. Sci. Instrum. 78, 013705 (2007)", yispm.WSXM_CITATION)
        self.assertIn("I. Horcas", yispm.WSXM_CITATION)
        self.assertIn("https://wsxm.eu/", yispm.INSPIRATION)
        for text in (yispm.CITATION_REQUEST, yispm.WATERMARK):
            self.assertIn(yispm.CITATION, text)
            self.assertIn(yispm.WSXM_CITATION, text)
            self.assertIn("published research", text)

    def test_citation_file_matches(self):
        text = (os.path.join(os.path.dirname(__file__), "..", "CITATION.cff"))
        with open(text, encoding="utf-8") as file:
            lines = file.read().splitlines()
        self.assertIn(f'repository-code: "{yispm.REPOSITORY_URL}"', lines)
        self.assertIn(f'doi: "{yispm.DOI}"', lines)
        self.assertIn(f'version: "{yispm.VERSION}"', lines)
        self.assertIn(f'    doi: "{yispm.WSXM_DOI}"', lines)
        # (YAML: the keys of the top level start at the left edge — a key indented by one space is an error)
        for line in lines:
            if line and not line.startswith(("#", " ", "-")):
                self.assertRegex(line, r"^[\w-]+:", line)


class WelcomeTests(unittest.TestCase):
    def test_window_text_and_buttons(self):
        dialog = welcome.WelcomeDialog()
        try:
            text = dialog.text.text()
            for part in ("Welcome to <b>YiSPM</b>", "world-renowned WSxM software", yispm.WSXM_URL,
                         "please cite the software", yispm.DOI, "Please also cite the WSxM software",
                         "Rev. Sci. Instrum. 78, 013705 (2007)", yispm.REPOSITORY_URL):
                self.assertIn(part, text)
            self.assertTrue(dialog.text.openExternalLinks())
            self.assertEqual(dialog.btn_accept.text(), "I accept")
            self.assertEqual(dialog.btn_decline.text(), "I decline")
            self.assertTrue(dialog.btn_accept.isDefault())
            self.assertGreaterEqual(dialog.width(), 600)                       # (large)
            dialog.show()
            QtCore.QTimer.singleShot(0, dialog.btn_decline.click)
            self.assertEqual(dialog.exec(), QtWidgets.QDialog.DialogCode.Rejected)
            QtCore.QTimer.singleShot(0, dialog.btn_accept.click)
            self.assertEqual(dialog.exec(), QtWidgets.QDialog.DialogCode.Accepted)
            # Escape decides nothing (only the buttons, or closing the window)
            dialog.show()
            QtWidgets.QApplication.sendEvent(dialog, QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress,
                                                                     QtCore.Qt.Key.Key_Escape,
                                                                     QtCore.Qt.KeyboardModifier.NoModifier))
            self.assertTrue(dialog.isVisible())
        finally:
            dialog.close()
            dialog.deleteLater()

    def test_start_waits_for_the_welcome_window(self):
        main = main_module.MainWindow(open_browser=False)
        try:
            APP.processEvents()
            self.assertEqual(main.browser_windows, [])                         # (the workspace empty at first)
            with mock.patch.object(welcome.WelcomeDialog, "exec",
                                   return_value=QtWidgets.QDialog.DialogCode.Accepted), \
                    mock.patch.object(main, "start_background_work") as background:
                self.assertTrue(welcome.start_program(main))
            self.assertEqual(len(main.browser_windows), 1)                     # I accept: the data browser opens
            background.assert_called_once()
        finally:
            close(main)

    def test_decline_closes_the_program(self):
        main = main_module.MainWindow(open_browser=False)
        main.show()
        try:
            with mock.patch.object(welcome.WelcomeDialog, "exec",
                                   return_value=QtWidgets.QDialog.DialogCode.Rejected), \
                    mock.patch.object(QtWidgets.QApplication, "quit") as quit_program, \
                    mock.patch.object(main, "start_background_work") as background:
                self.assertFalse(welcome.start_program(main))
            quit_program.assert_called_once()
            background.assert_not_called()
            self.assertFalse(main.isVisible())
            self.assertEqual(main.browser_windows, [])
        finally:
            close(main)

    def test_default_main_window_still_opens_a_browser(self):
        main = main_module.MainWindow()
        try:
            APP.processEvents()
            self.assertEqual(len(main.browser_windows), 1)
        finally:
            close(main)


class WatermarkTests(unittest.TestCase):
    def test_colour_stands_out_from_any_background(self):
        for background in ("#808080", "#ffffff", "#000000", "#9e1c12", "#ffd400", "#26324d", "#b9c8de", "#0055a4"):
            with self.subTest(background=background):
                colour = watermark.watermark_colour(background)
                opaque = QtGui.QColor(colour.red(), colour.green(), colour.blue())
                other = QtGui.QColor("white" if opaque == QtGui.QColor("black") else "black")
                self.assertGreaterEqual(watermark.contrast(opaque, QtGui.QColor(background)),
                                        watermark.contrast(other, QtGui.QColor(background)))
                self.assertGreaterEqual(watermark.contrast(opaque, QtGui.QColor(background)), 4.5)
                self.assertLess(colour.alphaF(), 1.0)                          # (a watermark: a little transparent)
        self.assertEqual(watermark.watermark_colour("#000000").name(), "#ffffff")
        self.assertEqual(watermark.watermark_colour("#ffffff").name(), "#000000")

    def test_workspace_draws_it_at_the_bottom_left_in_the_right_colour(self):
        main = main_module.MainWindow(open_browser=False)
        main.resize(1200, 800)
        main.show()
        try:
            APP.processEvents()
            workspace = main.mdi
            self.assertIsInstance(workspace, watermark.Workspace)
            self.assertEqual(workspace.watermark, yispm.WATERMARK)
            rect = workspace.watermark_rect()
            viewport = workspace.viewport().rect()
            self.assertEqual(rect.left(), watermark.MARGIN)
            self.assertEqual(rect.bottom(), viewport.bottom() - watermark.MARGIN)
            self.assertLessEqual(rect.width(), watermark.MAX_WIDTH)
            self.assertEqual(workspace.backdrop().name(), custom_design.DEFAULT_WORKSPACE)
            # the text is drawn: pixels of its colour at the bottom left of the workspace
            picture = workspace.viewport().grab().toImage()
            text = workspace.text_colour()
            inked = sum(1 for x in range(rect.left(), rect.right(), 2) for y in range(rect.top(), rect.bottom(), 2)
                        if _close(picture.pixelColor(x, y), text, QtGui.QColor(workspace.backdrop())))
            self.assertGreater(inked, 20)
            # a custom design's dark workspace: the text turns white
            design = custom_design.Design(colours=dict(custom_design.PRESETS["Carbon"]), preset="Carbon")
            main.preview_design(design)
            APP.processEvents()
            self.assertEqual(workspace.backdrop().name(), design.colour("workspace_bg"))
            self.assertEqual(workspace.text_colour().name(), "#ffffff")
            for name in ("Finland", "Blossom"):  # light workspaces: black
                design = custom_design.Design(colours=dict(custom_design.PRESETS[name]), preset=name)
                main.preview_design(design)
                self.assertEqual(workspace.text_colour().name(), "#000000", name)
        finally:
            close(main)

    def test_picture_backgrounds_use_their_colour_behind_the_text(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "dark.png")
        image = QtGui.QImage(64, 64, QtGui.QImage.Format.Format_RGB32)
        image.fill(QtGui.QColor("#101020"))
        image.save(path)
        area = watermark.Workspace()
        area.resize(800, 600)
        background = custom_design.WorkspaceBackground(area)
        self.assertTrue(background.set("#ffffff", path, "stretch", 100))
        self.assertLess(QtGui.QColor(area.backdrop()).lightness(), 60)       # (the picture's colour, not white)
        self.assertEqual(area.text_colour().name(), "#ffffff")
        self.assertTrue(area._picture)
        background.set("#ffffff", path, "tile", 100)
        self.assertEqual(area.text_colour().name(), "#ffffff")
        background.set("#ffffff")
        self.assertFalse(area._picture)
        self.assertEqual(area.text_colour().name(), "#000000")
        area.deleteLater()


def _close(colour: QtGui.QColor, text: QtGui.QColor, backdrop: QtGui.QColor) -> bool:
    """A pixel nearer to the text's colour than to the background's."""
    def distance(a, b):
        return sum(abs(x - y) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))
    return distance(colour, text) < distance(colour, backdrop) / 2


class DesignPresetTests(unittest.TestCase):
    def test_groups_of_designs_to_start_from(self):
        groups = dict(custom_design.PRESET_GROUPS)
        self.assertEqual(list(groups), ["Classic", "Soft and pastel", "Bold and dark", "Countries"])
        for country in ("China", "India", "Spain", "Japan", "France", "USA"):
            self.assertIn(country, groups["Countries"])
        self.assertGreaterEqual(len(groups["Soft and pastel"]), 4)
        self.assertGreaterEqual(len(groups["Bold and dark"]), 4)
        names = [name for seeds in groups.values() for name in seeds]
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            with self.subTest(design=name):
                colours = custom_design.PRESETS[name]
                # the texts readable: on the windows, the fields, the bars and the selection
                for background, text in (("window", "window_text"), ("base", "text"), ("menubar_bg", "menubar_text"),
                                         ("toolbar_bg", "toolbar_text"), ("statusbar_bg", "statusbar_text"),
                                         ("highlight", "highlighted_text")):
                    self.assertGreaterEqual(watermark.contrast(QtGui.QColor(colours[background]),
                                                               QtGui.QColor(colours[text])), 3.0,
                                            f"{name}: {text} on {background}")

    def test_list_of_the_dialog(self):
        dialog = custom_design.DesignDialog(custom_design.Design())
        try:
            combo = dialog.combo_preset
            texts = [combo.itemText(i) for i in range(combo.count())]
            for group in ("Soft and pastel", "Bold and dark", "Countries"):
                index = texts.index(group)
                self.assertFalse(combo.model().item(index).isEnabled())        # (a title: not a design)
            self.assertEqual(texts[0], "Light")
            index = combo.findText("Japan")
            combo.setCurrentIndex(index)
            combo.activated.emit(index)
            self.assertEqual(dialog.design().preset, "Japan")
            self.assertEqual(dialog.design().colours, custom_design.PRESETS["Japan"])
            self.assertEqual(custom_design.Design.from_dict({"preset": "India"}).colours, custom_design.PRESETS["India"])
        finally:
            dialog.deleteLater()


class FlattenPlusCreditTests(unittest.TestCase):
    def test_article_credited_in_the_dialog(self):
        import numpy as np

        from yispm.gui.image_tools import FlattenDialog
        from yispm.processing.image import FLATTEN_PLUS_DOI, FLATTEN_PLUS_REFERENCE, flatten_plus_substrate

        self.assertIn("Gimeno", FLATTEN_PLUS_REFERENCE)
        self.assertIn("Bioinformatics 31, 2918–2920 (2015)", FLATTEN_PLUS_REFERENCE)
        self.assertIn(FLATTEN_PLUS_DOI, flatten_plus_substrate.__doc__)       # (and in the source)
        dialog = FlattenDialog(np.random.default_rng(1).normal(size=(16, 16)), "Default", tab=FlattenDialog.PLUS)
        try:
            text = dialog.plus_credit.text()
            self.assertIn("Adapted from:", text)
            self.assertIn("A. Gimeno", text)
            self.assertIn(f"https://doi.org/{FLATTEN_PLUS_DOI}", text)
            self.assertTrue(dialog.plus_credit.openExternalLinks())
            plus_tab = dialog.tabs.widget(FlattenDialog.PLUS)
            self.assertTrue(plus_tab.isAncestorOf(dialog.plus_credit))       # (on the Flatten plus tab only)
        finally:
            dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
