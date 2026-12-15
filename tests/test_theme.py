# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of View ▸ Theme (user's wish): Auto, Light, Dark, Light / Dark Schedule (called Custom before), Custom design
(every part's colour, the workspace's colour or picture) — kept for the next start; the texts coloured for a light
background lightened on a dark one (and back), those on a background of their own unchanged."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.gui import custom_design  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui import theme  # noqa: E402


class StyleSheetTests(unittest.TestCase):
    def test_dark_style_sheets(self):
        self.assertEqual(theme.dark_style_sheet("color:#555;"), "color:#b4b4b4;")
        self.assertEqual(theme.dark_style_sheet("QLabel { color: #b00020 }"), "QLabel { color:#ff6f86 }")
        self.assertEqual(theme.dark_style_sheet("color:#123456;"), "color:#123456;")        # (not a light-page colour)
        note = "background:#fffbe8; color:#555;"                                           # its own background
        self.assertEqual(theme.dark_style_sheet(note), note)
        self.assertEqual(theme.dark_style_sheet("border-color:#555;"), "border-color:#555;")  # (not a text colour)

    def test_the_adapter_follows_the_scheme(self):
        adapter = theme.install(APP)
        label = QtWidgets.QLabel("hint")
        label.setStyleSheet("color:#555;")
        dark = adapter.dark
        try:
            adapter.dark = True
            adapter.adapt(label)
            self.assertEqual(label.styleSheet(), "color:#b4b4b4;")
            adapter.dark = False
            adapter.adapt(label)
            self.assertEqual(label.styleSheet(), "color:#555;")                             # back as written
            adapter.dark = True
            label.setStyleSheet("color:#b00000;")                                           # (another one since)
            adapter.adapt(label)
            self.assertEqual(label.styleSheet(), "color:#ff7070;")
        finally:
            adapter.dark = dark
            label.deleteLater()


class ScheduleTests(unittest.TestCase):
    def test_the_theme_of_the_schedule(self):
        at = QtCore.QTime
        self.assertEqual(theme.scheduled(at(7, 0), at(19, 0), at(12, 0)), "light")
        self.assertEqual(theme.scheduled(at(7, 0), at(19, 0), at(7, 0)), "light")      # from its start
        self.assertEqual(theme.scheduled(at(7, 0), at(19, 0), at(19, 0)), "dark")
        self.assertEqual(theme.scheduled(at(7, 0), at(19, 0), at(2, 30)), "dark")      # over midnight
        self.assertEqual(theme.scheduled(at(22, 0), at(6, 0), at(23, 0)), "light")     # light over midnight
        self.assertEqual(theme.scheduled(at(22, 0), at(6, 0), at(12, 0)), "dark")
        self.assertEqual(theme.scheduled(at(8, 0), at(8, 0), at(12, 0)), "light")      # (no time for the dark)

    def test_schedule_dialog_and_settings(self):
        settings = QtCore.QSettings()
        self.addCleanup(settings.remove, theme.LIGHT_FROM_KEY)
        self.addCleanup(settings.remove, theme.DARK_FROM_KEY)
        light_from, dark_from = theme.schedule(settings)
        self.assertEqual((light_from.toString("HH:mm"), dark_from.toString("HH:mm")), ("07:00", "19:00"))  # at first
        theme.save_schedule(settings, QtCore.QTime(6, 30), QtCore.QTime(20, 15))
        self.assertEqual([t.toString("HH:mm") for t in theme.schedule(settings)], ["06:30", "20:15"])
        settings.setValue(theme.DARK_FROM_KEY, "nonsense")
        self.assertEqual(theme.schedule(settings)[1].toString("HH:mm"), "19:00")
        dialog = theme.ScheduleDialog(QtCore.QTime(6, 30), QtCore.QTime(20, 15))
        ok = dialog.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        self.assertTrue(ok.isEnabled())
        self.assertIn("theme", dialog.label_now.text())
        dialog.edit_dark.setTime(QtCore.QTime(6, 30))                                  # the same times: not allowed
        self.assertFalse(ok.isEnabled())
        dialog.edit_dark.setTime(QtCore.QTime(21, 0))
        self.assertTrue(ok.isEnabled())
        self.assertEqual([t.toString("HH:mm") for t in dialog.times()], ["06:30", "21:00"])
        dialog.deleteLater()


class MenuTests(unittest.TestCase):
    def test_view_theme(self):
        main = main_module.MainWindow()
        main.show()
        APP.processEvents()
        try:
            self.addCleanup(main.settings.remove, theme.SETTINGS_KEY)
            menu = next(m for m in main.menuBar().findChildren(QtWidgets.QMenu) if m.title() == "Theme")
            self.assertEqual([a.text() for a in menu.actions()],
                             ["Auto", "Light", "Dark", "Light / Dark Schedule...", "", "Custom design...", "",
                              "Graph Colours..."])
            self.assertTrue(menu.actions()[4].isSeparator())
            self.assertTrue(main.theme_actions["light"].isChecked())                      # at first: Light (user's
            self.assertEqual(main.settings.value(theme.SETTINGS_KEY), "light")             # wish), kept from then on
            main.theme_actions["dark"].trigger()
            self.assertEqual(main.theme(), "dark")
            self.assertEqual(main.settings.value(theme.SETTINGS_KEY), "dark")
            real = QtGui.QGuiApplication.platformName() != "offscreen"  # (the test platform has no colour schemes)
            if real:
                self.assertEqual(QtGui.QGuiApplication.styleHints().colorScheme(), QtCore.Qt.ColorScheme.Dark)
            again = main_module.MainWindow()                                                # the next start
            try:
                self.assertTrue(again.theme_actions["dark"].isChecked())
            finally:
                again._quitting = True
                again.close()
                again.deleteLater()
            main.set_theme("light")
            if real:
                self.assertEqual(QtGui.QGuiApplication.styleHints().colorScheme(), QtCore.Qt.ColorScheme.Light)
            main.set_theme("auto")
            self.assertTrue(main.theme_actions["auto"].isChecked())
            # Light / Dark Schedule: a schedule asked (the light theme now), followed while the program runs
            self.addCleanup(main.settings.remove, theme.LIGHT_FROM_KEY)
            self.addCleanup(main.settings.remove, theme.DARK_FROM_KEY)
            now = QtCore.QTime.currentTime()

            def answer(dialog):
                dialog.edit_light.setTime(now.addSecs(-3600))
                dialog.edit_dark.setTime(now.addSecs(3600))
                return QtWidgets.QDialog.DialogCode.Accepted

            with mock.patch.object(theme.ScheduleDialog, "exec", answer):
                main.theme_actions["scheduled"].trigger()
            self.assertEqual(main.theme(), "scheduled")
            self.assertEqual(main.settings.value(theme.SETTINGS_KEY), "scheduled")
            self.assertEqual(main.settings.value(theme.DARK_FROM_KEY), now.addSecs(3600).toString("HH:mm"))
            self.assertEqual(main._scheduled_theme, "light")
            self.assertTrue(main._theme_timer.isActive())
            if real:
                self.assertEqual(QtGui.QGuiApplication.styleHints().colorScheme(), QtCore.Qt.ColorScheme.Light)
            theme.save_schedule(main.settings, now.addSecs(3600), now.addSecs(-3600))    # the dark theme's time
            main._follow_theme_schedule()
            self.assertEqual(main._scheduled_theme, "dark")
            if real:
                self.assertEqual(QtGui.QGuiApplication.styleHints().colorScheme(), QtCore.Qt.ColorScheme.Dark)
            with mock.patch.object(theme.ScheduleDialog, "exec", lambda dialog: 0):     # cancelled: as it was
                main.set_theme("light")
                main.theme_actions["scheduled"].trigger()
            self.assertEqual(main.theme(), "light")
            self.assertTrue(main.theme_actions["light"].isChecked())
            self.assertFalse(main._theme_timer.isActive())
            main.settings.setValue(theme.SETTINGS_KEY, "custom")                           # (its name before)
            again = main_module.MainWindow()                                                # the next start
            try:
                self.assertEqual(again.theme(), "scheduled")
                self.assertTrue(again.theme_actions["scheduled"].isChecked())
                self.assertEqual(again._scheduled_theme, "dark")
                self.assertTrue(again._theme_timer.isActive())
            finally:
                again._quitting = True
                again.close()
                again.deleteLater()
            self.assertFalse(again._theme_timer.isActive())                    # (closed: its schedule not followed)
            main.set_theme("auto")
            self.assertFalse(main._theme_timer.isActive())
        finally:
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()


# --------------------------------------------------------------------------------------------- custom design
def picture(path, size=(80, 40)):
    """A picture: red left half, blue right half."""
    image = QtGui.QImage(*size, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor("#ff0000"))
    painter = QtGui.QPainter(image)
    painter.fillRect(size[0] // 2, 0, size[0] - size[0] // 2, size[1], QtGui.QColor("#0000ff"))
    painter.end()
    image.save(str(path))
    return str(path)


class DesignTests(unittest.TestCase):
    def test_presets_give_every_part_a_colour(self):
        self.assertGreaterEqual(len(custom_design.PARTS), 35)                              # (many parts to colour)
        self.assertEqual(len(set(custom_design.PART_KEYS)), len(custom_design.PART_KEYS))
        groups = {group for _key, group, _name, _tip in custom_design.PARTS}
        for group in ("Menu bar", "Menus", "Tool bars", "Status bar", "Table headers", "Tooltips", "Workspace"):
            self.assertIn(group, groups)
        paged = {group for _page, page_groups in custom_design.PAGES for group in page_groups}
        self.assertEqual(groups - paged, {"Workspace"})                                    # (its own page)
        self.assertGreaterEqual(len(custom_design.PRESETS), 8)
        for name, colours in custom_design.PRESETS.items():
            with self.subTest(preset=name):
                self.assertEqual(set(colours), set(custom_design.PART_KEYS))
                self.assertTrue(all(QtGui.QColor(c).isValid() for c in colours.values()))
        self.assertFalse(custom_design.Design.from_dict({"preset": "Light"}).dark())
        self.assertTrue(custom_design.Design.from_dict({"preset": "Midnight"}).dark())
        self.assertEqual(custom_design.readable_on("#ffd400"), "#000000")                 # on yellow: black
        self.assertEqual(custom_design.readable_on("#0067c0"), "#ffffff")
        self.assertEqual(custom_design.mix("#000000", "#ffffff", 0.5), "#808080")
        dark = custom_design.PRESETS["Midnight"]
        self.assertEqual(dark["menubar_text"], "#dfe6f2")                                  # (its bars dark too)
        self.assertEqual(custom_design.PRESETS["High contrast"]["highlighted_text"], "#000000")

    def test_kept_saved_and_loaded(self):
        design = custom_design.Design.from_dict({"preset": "Ocean", "colours": {"menu_bg": "#123456", "text": "bad",
                                                                                 "nonsense": "#ffffff"},
                                                 "image": "C:/pic.png", "image_mode": "tile", "image_opacity": 300,
                                                 "everywhere": True, "fusion": True})   # (an earlier version's)
        self.assertEqual(design.colour("menu_bg"), "#123456")
        self.assertEqual(design.colour("text"), custom_design.PRESETS["Ocean"]["text"])     # (not a colour: Ocean's)
        self.assertNotIn("nonsense", design.to_dict()["colours"])
        self.assertEqual((design.image_mode, design.image_opacity, design.everywhere), ("tile", 100, True))
        self.assertNotIn("fusion", design.to_dict())                                        # (no longer: own style)
        self.assertEqual(custom_design.Design.from_dict({"preset": "?", "image_mode": "?"}).preset, "Light")
        self.assertEqual(custom_design.Design.from_dict("rubbish").colours, custom_design.PRESETS["Light"])
        settings = QtCore.QSettings()
        self.addCleanup(settings.remove, custom_design.SETTINGS_KEY)
        self.assertEqual(custom_design.load(settings).preset, "Light")                      # at first
        custom_design.save(settings, design)
        self.assertEqual(custom_design.load(settings), design)
        settings.setValue(custom_design.SETTINGS_KEY, "{not json")
        self.assertEqual(custom_design.load(settings).preset, "Light")
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "mine.json")
        custom_design.save_file(path, design)
        self.assertEqual(custom_design.load_file(path), design)
        other = os.path.join(folder, "other.json")
        with open(other, "w", encoding="utf-8") as file:
            json.dump({"colours": {}}, file)
        with self.assertRaises(ValueError):
            custom_design.load_file(other)                                                  # (not a design file)
        with self.assertRaises(ValueError):
            custom_design.load_file(os.path.join(folder, "missing.json"))

    def test_palettes(self):
        design = custom_design.Design.from_dict({"preset": "Forest", "colours": {"window": "#102030",
                                                                                  "highlight": "#ff00aa",
                                                                                  "disabled_text": "#777777",
                                                                                  "menu_bg": "#abcdef",
                                                                                  "menu_text": "#010203",
                                                                                  "menu_disabled": "#999999",
                                                                                  "toolbar_hover": "#fedcba"}})
        palette = custom_design.palette(design)
        roles = QtGui.QPalette.ColorRole
        self.assertEqual(palette.color(roles.Window).name(), "#102030")
        self.assertEqual(palette.color(roles.Highlight).name(), "#ff00aa")
        self.assertEqual(palette.color(QtGui.QPalette.ColorGroup.Disabled, roles.Text).name(), "#777777")
        self.assertEqual(palette.color(roles.ToolTipBase).name(), design.colour("tooltip_bg"))
        menu = custom_design.part_palette(design, "menu_bg", "menu_text", ("Window", "Base", "Button"))
        self.assertEqual([menu.color(r).name() for r in (roles.Window, roles.Base, roles.Button)], ["#abcdef"] * 3)
        self.assertEqual(menu.color(roles.WindowText).name(), "#010203")
        self.assertEqual(menu.color(QtGui.QPalette.ColorGroup.Disabled, roles.Text).name(), "#999999")
        self.assertEqual(menu.color(roles.Highlight).name(), "#ff00aa")                     # (the rest: the program's)
        sheet = custom_design.tool_bar_sheet(design)
        self.assertIn("QToolButton:hover { background-color: #fedcba; }", sheet)
        self.assertIn(f"QToolBar {{ background-color: {design.colour('toolbar_bg')}; }}", sheet)
        self.assertNotIn("padding", sheet)                                                  # (no size of its own)

    def test_put_in_use_and_taken_away(self):
        """The program's own style kept (its spacing, sizes, fonts): only colours — the whole program's palette, the bars,
        menus, headers their own; given back as they were."""
        before = APP.palette().color(QtGui.QPalette.ColorRole.Window).name()
        style, font = APP.style().name(), APP.font().toString()
        main = QtWidgets.QMainWindow()
        self.addCleanup(main.deleteLater)
        menu = main.menuBar().addMenu("&File")
        menu.addAction("Open")
        checked = menu.addAction("Checked")
        checked.setCheckable(True)
        tools = main.addToolBar("Tools")
        tools.setStyleSheet("QToolBar { spacing: 3px; }")                                   # (its own sheet)
        for name in ("One", "Two"):
            tools.addAction(name).setCheckable(True)
        main.statusBar().showMessage("status")
        table = QtWidgets.QTableWidget(5, 3)
        main.setCentralWidget(table)
        main.resize(500, 300)
        main.show()
        APP.processEvents()

        def sizes():
            APP.processEvents()
            bar = main.menuBar()
            return ([bar.actionGeometry(a).getRect() for a in bar.actions()], menu.sizeHint().toTuple(),
                    [tools.widgetForAction(a).sizeHint().toTuple() for a in tools.actions()],
                    main.statusBar().sizeHint().toTuple(), table.horizontalHeader().sizeHint().toTuple())

        layout = sizes()
        dark = custom_design.Design.from_dict({"preset": "Midnight", "colours": {"window": "#0a0b0c",
                                                                                   "menubar_bg": "#ff0000",
                                                                                   "menu_bg": "#00ff00",
                                                                                   "toolbar_bg": "#0000ff",
                                                                                   "statusbar_bg": "#ffff00",
                                                                                   "header_bg": "#00ffff"}})
        window = QtGui.QPalette.ColorRole.Window
        try:
            self.assertTrue(theme.apply_theme("design", dark))                              # dark: the hints lightened
            self.assertTrue(custom_design.in_use())
            self.assertEqual(APP.palette().color(window).name(), "#0a0b0c")
            self.assertEqual((APP.styleSheet(), APP.style().name(), APP.font().toString()), ("", style, font))
            self.assertEqual(sizes(), layout)                                               # the same layout
            for widget, colour in ((main.menuBar(), "#ff0000"), (menu, "#00ff00"), (main.statusBar(), "#ffff00"),
                                   (table.horizontalHeader(), "#00ffff")):
                self.assertEqual(widget.palette().color(window).name(), colour, widget)
            self.assertTrue(main.menuBar().autoFillBackground() and main.statusBar().autoFillBackground())
            self.assertIn("QToolBar { background-color: #0000ff; }", tools.styleSheet())    # (the tool bar: its sheet)
            shown = tools.grab().toImage()
            blue = shown.pixelColor(shown.width() - 8, shown.height() // 2)                 # (its background drawn)
            self.assertTrue(blue.red() < 20 and blue.green() < 20 and blue.blue() > 230, blue.name())
            self.assertIn("QToolBar { spacing: 3px; }", tools.styleSheet())                 # (its own kept)
            self.assertIn(dark.colour("toolbar_hover"), tools.styleSheet())
            later = QtWidgets.QMenu("Made later")                                           # dressed when polished
            self.addCleanup(later.deleteLater)
            later.ensurePolished()
            self.assertEqual(later.palette().color(window).name(), "#00ff00")
            light = custom_design.Design.from_dict({"preset": "Sand", "colours": {"menu_bg": "#123456"}})
            self.assertFalse(theme.apply_theme("design", light))                            # another one at once
            self.assertEqual(APP.palette().color(window).name(), light.colour("window"))
            self.assertEqual(menu.palette().color(window).name(), "#123456")
        finally:
            theme.apply_theme("auto")
        self.assertFalse(custom_design.in_use())
        self.assertEqual((APP.styleSheet(), APP.style().name()), ("", style))
        self.assertEqual(APP.palette().color(window).name(), before)
        for widget in (main.menuBar(), menu, main.statusBar(), table.horizontalHeader()):
            self.assertEqual(widget.palette().color(window).name(), before, widget)          # the program's again
            self.assertIsNone(widget.property(custom_design.DRESSED))
        self.assertFalse(main.menuBar().autoFillBackground() or main.statusBar().autoFillBackground())
        self.assertEqual(tools.styleSheet(), "QToolBar { spacing: 3px; }")
        self.assertIsNone(tools.property(custom_design.DRESSED))
        self.assertEqual(sizes(), layout)
        custom_design.clear_design()                                                        # (nothing in use: nothing)
        self.assertEqual(APP.style().name(), style)

    def test_workspace_pictures(self):
        image = QtGui.QImage(picture(os.path.join(tempfile.mkdtemp(), "pic.png")))
        size = QtCore.QSize(200, 50)                                                        # wider than the picture

        def at(out, x, y):
            return out.pixelColor(x, y).name()

        fill = custom_design.background_picture(image, "#00ff00", "fill", 1.0, size)
        self.assertEqual((fill.width(), fill.height()), (200, 50))
        self.assertEqual((at(fill, 2, 2), at(fill, 197, 47)), ("#ff0000", "#0000ff"))     # covered, edges cut
        fit = custom_design.background_picture(image, "#00ff00", "fit", 1.0, size)
        self.assertEqual((at(fit, 2, 25), at(fit, 197, 25)), ("#00ff00", "#00ff00"))       # the colour beside it
        self.assertEqual((at(fit, 60, 25), at(fit, 140, 25)), ("#ff0000", "#0000ff"))
        stretch = custom_design.background_picture(image, "#00ff00", "stretch", 1.0, size)
        self.assertEqual((at(stretch, 2, 25), at(stretch, 197, 25)), ("#ff0000", "#0000ff"))
        centre = custom_design.background_picture(image, "#00ff00", "centre", 1.0, size)
        self.assertEqual((at(centre, 30, 25), at(centre, 70, 25), at(centre, 130, 25)),
                         ("#00ff00", "#ff0000", "#0000ff"))                                # its own size, in the middle
        tile = custom_design.background_picture(image, "#00ff00", "tile", 1.0, size)
        self.assertEqual((tile.width(), tile.height()), (80, 40))                          # one tile
        faint = custom_design.background_picture(image, "#ffffff", "stretch", 0.5, size)
        red = faint.pixelColor(2, 25)
        self.assertEqual(red.red(), 255)
        self.assertAlmostEqual(red.green(), 128, delta=2)                                  # half over the white
        sharp = custom_design.background_picture(image, "#00ff00", "fill", 1.0, size, ratio=2.0)
        self.assertEqual((sharp.width(), sharp.height(), sharp.devicePixelRatio()), (400, 100, 2.0))

    def test_workspace_background(self):
        area = QtWidgets.QMdiArea()
        area.resize(300, 200)
        area.show()
        APP.processEvents()
        try:
            background = custom_design.WorkspaceBackground(area)
            self.assertEqual(area.background().color().name(), custom_design.DEFAULT_WORKSPACE)
            path = picture(os.path.join(tempfile.mkdtemp(), "pic.png"))
            self.assertTrue(background.set("#203040", path, "fit", 80))
            texture = area.background().texture()
            self.assertFalse(texture.isNull())
            self.assertEqual(texture.size(), area.viewport().size() * area.devicePixelRatioF())
            area.resize(400, 260)                                                           # drawn again in its size
            APP.processEvents()
            background.draw()
            self.assertEqual(area.background().texture().size(),
                             area.viewport().size() * area.devicePixelRatioF())
            self.assertTrue(background.set("#203040"))                                      # the colour alone
            self.assertTrue(area.background().texture().isNull())
            self.assertEqual(area.background().color().name(), "#203040")
            self.assertFalse(background.set("#203040", os.path.join(tempfile.mkdtemp(), "none.png")))
            self.assertEqual(area.background().color().name(), "#203040")                   # (unreadable: the colour)
        finally:
            area.deleteLater()

    def test_dialog(self):
        folder = tempfile.mkdtemp()
        design = custom_design.Design.from_dict({"preset": "Rose", "colours": {"menu_bg": "#111111"}})
        shown = []
        dialog = custom_design.DesignDialog(design, preview=shown.append)
        try:
            self.assertEqual(dialog.combo_preset.currentText(), "Rose")
            self.assertEqual(set(dialog.colour_buttons), set(custom_design.PART_KEYS))     # every part a button
            self.assertEqual(dialog.colour_buttons["menu_bg"].colour(), "#111111")
            self.assertEqual(dialog.tabs.count(), 4)
            self.assertEqual(dialog.design(), design)
            dialog.colour_buttons["toolbar_bg"].set_colour("#00ff7f")
            dialog.combo_mode.setCurrentIndex(dialog.combo_mode.findData("centre"))
            dialog.spin_opacity.setValue(40)
            dialog.chk_everywhere.setChecked(True)
            chosen = dialog.design()
            self.assertEqual((chosen.colour("toolbar_bg"), chosen.image_mode, chosen.image_opacity, chosen.everywhere),
                             ("#00ff7f", "centre", 40, True))
            dialog.edit_picture.setText(os.path.join(folder, "none.png"))
            dialog._update_workspace()
            self.assertIn("cannot be read", dialog.label_picture_note.text())
            dialog.edit_picture.setText(picture(os.path.join(folder, "pic.png")))
            dialog._update_workspace()
            self.assertEqual(dialog.label_picture_note.text(), "")
            self.assertFalse(dialog.label_workspace.pixmap().isNull())
            dialog.apply()                                                                  # Apply: shown at once
            self.assertTrue(dialog.previewed)
            self.assertEqual(shown[-1].colour("toolbar_bg"), "#00ff7f")
            index = dialog.combo_preset.findText("Graphite")                                # a design to start from
            dialog.combo_preset.setCurrentIndex(index)
            dialog.combo_preset.activated.emit(index)
            self.assertEqual(dialog.design().colours, custom_design.PRESETS["Graphite"])
            self.assertEqual(dialog.design().preset, "Graphite")
            self.assertEqual(dialog.design().image_opacity, 40)                             # (the picture kept)
            path = os.path.join(folder, "design.json")
            custom_design.save_file(path, design)
            with mock.patch.object(QtWidgets.QFileDialog, "getOpenFileName", return_value=(path, "")):
                dialog.load_from_file()
            self.assertEqual(dialog.design(), design)
            saved = os.path.join(folder, "saved.json")
            with mock.patch.object(QtWidgets.QFileDialog, "getSaveFileName", return_value=(saved, "")):
                dialog.save_to_file()
            self.assertEqual(custom_design.load_file(saved), design)
        finally:
            dialog.deleteLater()


class DesignMenuTests(unittest.TestCase):
    def test_custom_design_theme(self):
        main = main_module.MainWindow()
        main.show()
        APP.processEvents()
        path = picture(os.path.join(tempfile.mkdtemp(), "pic.png"))
        try:
            self.addCleanup(main.settings.remove, theme.SETTINGS_KEY)
            self.addCleanup(main.settings.remove, custom_design.SETTINGS_KEY)
            main.set_theme("light")
            grey = custom_design.DEFAULT_WORKSPACE
            self.assertEqual(main.mdi.background().color().name(), grey)

            def answer(dialog):
                dialog.colour_buttons["window"].set_colour("#101820")
                dialog.colour_buttons["menubar_bg"].set_colour("#ff8000")
                dialog.edit_picture.setText(path)
                return QtWidgets.QDialog.DialogCode.Accepted

            with mock.patch.object(custom_design.DesignDialog, "exec", answer):
                main.theme_actions["design"].trigger()
            self.assertEqual(main.theme(), "design")
            self.assertTrue(main.theme_actions["design"].isChecked())
            self.assertEqual(main.settings.value(theme.SETTINGS_KEY), "design")
            self.assertEqual(custom_design.load(main.settings).colour("menubar_bg"), "#ff8000")
            self.assertEqual(APP.palette().color(QtGui.QPalette.ColorRole.Window).name(), "#101820")
            self.assertEqual(main.menuBar().palette().color(QtGui.QPalette.ColorRole.Window).name(), "#ff8000")
            self.assertEqual(APP.styleSheet(), "")                                          # (its own style kept)
            self.assertFalse(main.mdi.background().texture().isNull())                      # the picture
            self.assertIn("Custom design", main.statusBar().currentMessage())

            def preview_then_cancel(dialog):
                dialog.colour_buttons["window"].set_colour("#fafafa")
                dialog.apply()
                self.assertEqual(APP.palette().color(QtGui.QPalette.ColorRole.Window).name(), "#fafafa")
                return QtWidgets.QDialog.DialogCode.Rejected

            with mock.patch.object(custom_design.DesignDialog, "exec", preview_then_cancel):
                main.theme_actions["design"].trigger()                                      # cancelled: as it was
            self.assertEqual(APP.palette().color(QtGui.QPalette.ColorRole.Window).name(), "#101820")
            self.assertEqual(custom_design.load(main.settings).colour("window"), "#101820")
            again = main_module.MainWindow()                                                # the next start
            try:
                self.assertTrue(again.theme_actions["design"].isChecked())
                self.assertFalse(again.mdi.background().texture().isNull())
            finally:
                again._quitting = True
                again.close()
                again.deleteLater()
            main.set_theme("dark")                                                          # another theme: grey
            self.assertFalse(custom_design.in_use())
            self.assertEqual(APP.styleSheet(), "")
            self.assertTrue(main.mdi.background().texture().isNull())
            self.assertEqual(main.mdi.background().color().name(), grey)
            design = custom_design.load(main.settings)                                      # ... unless kept for all
            design.everywhere = True
            custom_design.save(main.settings, design)
            main.set_theme("light")
            self.assertFalse(main.mdi.background().texture().isNull())
            self.assertFalse(custom_design.in_use())
            with mock.patch.object(custom_design.DesignDialog, "exec", lambda dialog: 0):   # cancelled, not applied
                main.theme_actions["design"].trigger()
            self.assertEqual(main.theme(), "light")
            self.assertTrue(main.theme_actions["light"].isChecked())
            self.assertFalse(custom_design.in_use())
        finally:
            main.set_theme("auto")
            main._quitting = True
            main.close()
            main.deleteLater()
            APP.processEvents()


if __name__ == "__main__":
    unittest.main()
