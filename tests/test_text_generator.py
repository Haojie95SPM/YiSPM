# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the Text generator (Image and Curve tool bars, Process ▸ Text Generator; user's wish): the metadata fields
of every kind of window, the order of choosing, own labels (subscripts), separators, the text written on a map and on
a graph, the choice kept for the next start and in sessions."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui import text_generator as tg  # noqa: E402
from yispm.gui.image_style import text_html, text_label  # noqa: E402
from yispm.gui.text_format import HTML_ROLE, RichTextDelegate  # noqa: E402
from yispm.io import load_file  # noqa: E402

from . import synthetic_files as sf  # noqa: E402


class FormattingTests(unittest.TestCase):
    def test_numbers_and_plain_text(self):
        self.assertEqual(tg.significant(500.0, 2), "500")           # never 5e+02
        self.assertEqual(tg.significant(1234.0, 2), "1200")
        self.assertEqual(tg.significant(-0.5, 4), "−0.5")            # a minus sign, not a hyphen
        self.assertEqual(tg.quantity(5e-10, "A", 4), "500 pA")
        self.assertEqual(tg.quantity(-1.234e-9, "m", 3), "−1.23 nm")
        self.assertEqual(tg.quantity(float("nan"), "V", 4), "")
        self.assertEqual(tg.number(2.5813e-6, 4), "2.581×10<sup>−6</sup>")
        self.assertEqual(tg.plain_text("V<sub>s</sub> = 1 V"), "Vₛ = 1 V")
        self.assertEqual(tg.plain_text("10<sup>9</sup> V/A"), "10⁹ V/A")
        self.assertEqual(tg.plain_text("V<sub>mod</sub>"), "V_mod")  # (no lowered d: written _mod)
        self.assertEqual(tg.plain_text("E<sub>F</sub>"), "E_F")      # (no lowered F: written _F)
        self.assertEqual(tg.plain_text("<b>B</b>"), "B")

    def test_header_entries_written_with_their_unit(self):
        self.assertEqual(tg.header_text("Bias>Bias (V)", "0.5", 4), "500 mV")
        self.assertEqual(tg.header_text("Z [nm]", "2.5", 4), "2.5 nm")
        self.assertEqual(tg.header_text("Angle (deg)", "30", 4), "30 deg")
        self.assertEqual(tg.header_text("# Parameters (4 byte)", "5", 4), "5")  # (not a unit)
        self.assertEqual(tg.header_text("Comment", "a\nb", 4), "a / b")
        self.assertEqual(tg.info_text((4.3, "K"), 4), "4.3 K")

    def test_map_texts_keep_bold_italic_underline(self):
        """The labels' B, I, U on a map (as X₂ / X²), and a line break kept."""
        html = text_html("<b>V</b><sub>s</sub> &\nI")
        self.assertIn("<b>V</b><sub>s</sub> &amp;", html)
        self.assertIn("white-space:pre", html)
        self.assertEqual(text_label("<i>dI</i>/<u>dV</u>"), "dI/dV")
        document = QtGui.QTextDocument()
        document.setHtml(text_html("one\ntwo"))
        self.assertEqual(document.toPlainText().splitlines(), ["one", "two"])


def _ink_rows(listing: QtWidgets.QListWidget, row: int) -> tuple[int, int]:
    """The first and last lines of pixels of row ``row`` of ``listing`` where its text is drawn (darker than the
    background), from the row's top."""
    image = listing.viewport().grab().toImage()
    rect = listing.visualItemRect(listing.item(row))
    background = image.pixelColor(rect.right() - 2, rect.center().y()).lightness()
    inked = [y for y in range(rect.top(), rect.bottom() + 1)
             if any(abs(image.pixelColor(x, y).lightness() - background) > 60 for x in range(rect.left(), rect.right()))]
    return (inked[0] - rect.top(), inked[-1] - rect.top()) if inked else (-1, -1)


class RichListTests(unittest.TestCase):
    """The user's case: the list of the fields of the text showed "Vₛ = …" and "Iₜ = …" lowered (letters plain text can
    lower) but "V_a.c = …" and "f_mod = …" written with "_" (no lowered a, c, d or "."): each row now drawn as rich
    text (:class:`.text_format.RichTextDelegate`), every label lowered or raised alike."""

    def listing(self, style: str = "Fusion") -> QtWidgets.QListWidget:
        listing = QtWidgets.QListWidget()
        listing.setStyle(QtWidgets.QStyleFactory.create(style))
        listing.setItemDelegate(RichTextDelegate(listing))
        listing.resize(300, 200)
        self.addCleanup(listing.deleteLater)
        return listing

    def test_lowered_letters_are_drawn_lowered(self):
        listing = self.listing()
        for html in ("Vmod = 1 mV", "V<sub>mod</sub> = 1 mV", "V<sub>a.c</sub> = 1 mV"):
            item = QtWidgets.QListWidgetItem(tg.plain_text(html))
            item.setData(HTML_ROLE, html)
            listing.addItem(item)
        listing.show()
        APP.processEvents()
        plain, lowered, lowered_dots = (_ink_rows(listing, row) for row in range(3))
        self.assertGreater(lowered[1], plain[1])                           # (its letters below the line)
        self.assertGreater(lowered_dots[1], plain[1])                      # (also those plain text cannot lower)
        self.assertGreaterEqual(listing.sizeHintForRow(1), listing.sizeHintForRow(0))
        self.assertEqual(listing.item(1).text(), "V_mod = 1 mV")           # (its text: plain, for drags)

    def test_rows_in_the_style_text_colour(self):
        """The text of each row (chosen or not) in the colour the style writes a plain row's text in — whatever the
        style: Fusion writes a chosen row white on its blue, Windows 11 on the desktop keeps it dark on its light grey
        (white would not show there)."""
        def ink(listing: QtWidgets.QListWidget, row: int) -> QtGui.QColor:
            image = listing.viewport().grab().toImage()
            rect = listing.visualItemRect(listing.item(row))
            y = rect.center().y()
            background = image.pixelColor(rect.right() - 3, y)
            return max((image.pixelColor(x, y) for x in range(rect.left(), rect.center().x())),
                       key=lambda c: abs(c.red() - background.red()) + abs(c.green() - background.green())
                       + abs(c.blue() - background.blue()))

        styles = [key for key in QtWidgets.QStyleFactory.keys() if key.lower() in ("fusion", "windows11",
                                                                                 "windowsvista")]
        self.assertIn("fusion", [key.lower() for key in styles])
        for style in styles:
            with self.subTest(style=style):
                plain = QtWidgets.QListWidget()                            # the style's own drawing of a plain row
                plain.setStyle(QtWidgets.QStyleFactory.create(style))
                plain.resize(300, 200)
                self.addCleanup(plain.deleteLater)
                rich = self.listing(style)
                for listing in (plain, rich):
                    for text in ("████", "████"):
                        item = QtWidgets.QListWidgetItem(text)
                        if listing is rich:
                            item.setData(HTML_ROLE, text)
                        listing.addItem(item)
                    listing.show()
                    listing.setFocus()
                    listing.setCurrentRow(1)                               # (row 1 chosen, row 0 not)
                APP.processEvents()
                for row in (0, 1):
                    expected, drawn = ink(plain, row), ink(rich, row)
                    self.assertLess(abs(expected.lightness() - drawn.lightness()), 40,
                                    f"row {row}: {expected.name()} drawn {drawn.name()}")
                if style.lower() == "fusion":                              # (its chosen row: white on blue)
                    self.assertGreater(ink(rich, 1).lightness(), 200)


class _Main(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.main = main_module.MainWindow()
        self.main.resize(1300, 800)
        self.main.show()
        APP.processEvents()
        self.addCleanup(self.main.settings.remove, tg.SETTINGS_KEY)  # (the next tests: the choice at first)

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()
        self.tmp.cleanup()

    def open(self, path) -> QtWidgets.QWidget:
        window = self.main.add_data_window(load_file(path)[0])
        APP.processEvents()
        return window.widget()

    def image(self):
        return self.open(sf.write_nanonis_sxm(self.dir / "a.sxm"))

    def spectrum(self):
        return self.open(sf.write_nanonis_dat(self.dir / "s.dat"))

    def grid(self):
        return self.open(sf.write_nanonis_3ds(self.dir / "g.3ds")[0])


class FieldTests(_Main):
    def test_fields_of_every_kind_of_window(self):
        image, spectrum, grid = self.image(), self.spectrum(), self.grid()
        value = tg.field_value
        for widget in (image, spectrum):
            self.assertEqual(value(widget, "bias"), "500 mV")
            self.assertEqual(value(widget, "current"), "100 pA")
            self.assertEqual(value(widget, "resistance"), "5 GΩ")
            self.assertEqual(value(widget, "date"), "2026-10-15")
            self.assertEqual(value(widget, "time"), "12:00")
        self.assertEqual(value(image, "size"), "4 × 3 nm")
        self.assertEqual(value(image, "pixels"), "4 × 3 px")
        self.assertEqual(value(image, "centre"), "(1 nm, 2 nm)")
        self.assertEqual(value(image, "channel"), "Z (forward)")
        self.assertEqual(value(image, "sweep"), "")                         # (an image has no sweep)
        self.assertEqual(value(spectrum, "sweep"), "−1 V … 1 V")
        self.assertEqual(value(spectrum, "points"), "5 points")
        self.assertEqual(value(spectrum, "position"), "(1.5 nm, −2.5 nm)")
        self.assertEqual(value(spectrum, "size"), "")
        self.assertEqual(value(grid, "spectra"), "3 × 2 spectra")
        self.assertEqual(value(grid, "size"), "2 × 1 nm")
        self.assertEqual(value(grid, "sweep_signal"), "Bias (V)")
        self.assertEqual(value(grid, "bias"), "")                           # (not recorded by this grid)
        image.apply_step("plane")
        self.assertIn("plane", value(image, "processing"))
        # Metadata ▸ General and the file's header: every entry
        groups = {group for group, _key, _value in tg.available(spectrum)}
        self.assertEqual(groups, {"Measurement", "General", "File header"})
        self.assertEqual(value(spectrum, "header:Bias>Bias (V)"), "500 mV")
        self.assertEqual(value(spectrum, "info:Experiment"), "bias spectroscopy")
        self.assertEqual(value(image, "header:Bias>Bias (V)"), "")         # (another file's entry: none)
        self.assertEqual(tg.default_label("header:Bias>Bias (V)"), "Bias")
        self.assertEqual(tg.default_label("bias"), "V<sub>s</sub>")        # (user's wish: Vs, It)
        self.assertEqual(tg.default_label("current"), "I<sub>t</sub>")
        self.assertGreaterEqual(len(tg.FIELDS), 30)

    def test_compose_in_the_order_chosen_with_labels(self):
        spectrum = self.spectrum()
        choice = tg.TextChoice(fields=["date", "bias", "temperature", "current"], separator="; ", joiner=": ")
        choice.set_label("current", "I<sub>set</sub>")
        self.assertEqual(tg.marked_text(spectrum, choice),
                         "2026-10-15; V<sub>s</sub>: 500 mV; I<sub>set</sub>: 100 pA")  # (no temperature: left out)
        choice.separator = "\n"
        self.assertEqual(tg.html_text(spectrum, choice),
                         "2026-10-15<br>V<sub>s</sub>: 500 mV<br>I<sub>set</sub>: 100 pA")
        choice.set_label("current", "I<sub>t</sub>")                       # (as at first: no own label kept)
        self.assertEqual(choice.labels, {})
        choice.set_label("bias", "")                                       # an empty label: the value alone
        self.assertTrue(tg.marked_text(spectrum, choice).splitlines()[1] == "500 mV")
        self.assertEqual(tg.TextChoice.from_dict(choice.to_dict()), choice)
        self.assertEqual(tg.TextChoice.from_dict({"digits": 99, "unknown": 1}).digits, 8)


class DialogTests(_Main):
    def test_order_of_ticking_labels_separators(self):
        image = self.image()
        dialog = tg.TextGeneratorDialog(image, tg.TextChoice(), target="map", parent=self.main)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.windowTitle(), "Text Generator")
        self.assertEqual(dialog.text(), "V<sub>s</sub> = 500 mV, I<sub>t</sub> = 100 pA")  # (at first)
        self.assertEqual(dialog.btn_write.text(), "Write on the map")
        dialog.clear()
        self.assertEqual(dialog.list.count(), 0)
        self.assertFalse(dialog.btn_write.isEnabled())
        for key in ("date", "bias", "size"):                               # the order of ticking (user's wish)
            dialog.set_ticked(key)
        self.assertEqual(dialog.choice().fields, ["date", "bias", "size"])
        self.assertEqual(dialog.text(), "2026-10-15, V<sub>s</sub> = 500 mV, 4 × 3 nm")
        self.assertEqual(dialog._items["bias"].checkState(0), QtCore.Qt.CheckState.Checked)
        dialog.list.setCurrentRow(1)                                      # its own label, lowered letters (X₂)
        dialog.edit_label.setText("Usample")
        dialog.edit_label.setSelection(1, 6)
        dialog.letter_buttons["sub"].click()
        self.assertEqual(dialog.choice().labels, {"bias": "U<sub>sample</sub>"})
        self.assertEqual(dialog.list.item(1).text(), "Uₛₐₘₚₗₑ = 500 mV")         # (the list: lowered letters)
        self.assertIsInstance(dialog.list.itemDelegate(), RichTextDelegate)  # drawn as rich text...
        self.assertEqual(dialog.list.item(1).data(HTML_ROLE), "U<sub>sample</sub> = 500 mV")
        dialog.edit_label.setText("V<sub>a.c</sub>")                       # (no lowered a, ".", c in plain text)
        self.assertEqual(dialog.list.item(1).data(HTML_ROLE), "V<sub>a.c</sub> = 500 mV")  # ...lowered all the same
        dialog.edit_label.setText("U<sub>sample</sub>")
        dialog.move(-1)                                                    # Up
        self.assertEqual(dialog.choice().fields, ["bias", "date", "size"])
        dialog.set_separator("\n")                                         # New line
        self.assertEqual(dialog.text(), "U<sub>sample</sub> = 500 mV\n2026-10-15\n4 × 3 nm")
        self.assertIn("<br>", dialog.html())
        dialog.set_separator(" ~ ")                                        # one's own
        self.assertEqual(dialog.combo_separator.currentText(), tg.OTHER)
        self.assertEqual(dialog.choice().separator, " ~ ")
        dialog.combo_joiner.setCurrentIndex(dialog.combo_joiner.findData(": "))
        self.assertTrue(dialog.text().startswith("U<sub>sample</sub>: 500 mV ~ "))
        dialog.list.setCurrentRow(0)
        dialog.btn_default.click()                                         # the label as at first
        self.assertEqual(dialog.choice().labels, {})
        dialog.set_ticked("date", False)
        self.assertEqual(dialog.choice().fields, ["bias", "size"])
        dialog.set_ticked("temperature")                                   # not in this window: listed, left out
        self.assertIn("not in this window", dialog.list.item(2).text())
        self.assertIn("not in this window", dialog.list.item(2).data(HTML_ROLE))  # (drawn as the other rows)
        self.assertEqual(dialog.text().count("~"), 1)
        dialog.edit_search.setText("scan siz")                             # Search: by name or value
        visible = [key for key, item in dialog._items.items() if not item.isHidden()]
        self.assertEqual(visible, ["size"])
        dialog.spin_digits.setValue(1)                                     # (500 with one digit: 500, not 5e+02)
        self.assertEqual(dialog.text(), "V<sub>s</sub>: 500 mV ~ 4 × 3 nm")
        dialog.copy()
        # (the copy left on the clipboard when Python ends crashed it — PySide6 deletes it twice; the program empties
        # the clipboard when it quits: clipboard.release_clipboard)
        self.addCleanup(QtGui.QGuiApplication.clipboard().clear)
        mime = QtGui.QGuiApplication.clipboard().mimeData()
        self.assertTrue(mime.hasHtml())
        self.assertIn("Vₛ", mime.text())


class WriteTests(_Main):
    def test_written_on_a_map_and_on_a_graph(self):
        main = self.main
        image = self.image()
        plot = main.active_map()
        self.assertIn(main.act_text_generator, main.image_toolbar.actions())  # beside Insert texts (user's wish)
        actions = main.image_toolbar.actions()
        self.assertEqual(actions.index(main.act_text_generator), actions.index(main.act_insert_texts) + 1)
        self.assertTrue(main.act_text_generator.isEnabled())
        self.assertFalse(main.act_text_generator.icon().isNull())
        main.set_text_choice(tg.TextChoice(fields=["bias", "current", "date"], size=11.0))
        before = len(plot.draw_style().texts)
        self.assertTrue(main.write_generated_text(image, plot))
        texts = plot.draw_style().texts
        self.assertEqual(len(texts), before + 1)
        self.assertEqual(texts[-1].text, "V<sub>s</sub> = 500 mV, I<sub>t</sub> = 100 pA, 2026-10-15")
        self.assertEqual(texts[-1].size, 11.0)
        self.assertEqual(len(plot.texts()), before + 1)                        # on the map, movable as any text

        spectrum = self.spectrum()
        graph = main.active_curve_graph()
        self.assertIsNotNone(graph)
        self.assertIn(main.act_text_generator, [a for row in main.curve_rows.used_rows() for a in row.actions()])
        self.assertTrue(main.act_text_generator.isEnabled())
        self.assertTrue(main.write_generated_text(spectrum, graph))
        annotation = graph.curve_style.annotations[-1]
        self.assertEqual((annotation.kind, annotation.text),
                         ("text", "V<sub>s</sub> = 500 mV, I<sub>t</sub> = 100 pA, 2026-10-15"))
        (x0, x1), (y0, y1) = graph.getPlotItem().getViewBox().viewRange()
        self.assertTrue(x0 <= annotation.x <= x0 + 0.1 * (x1 - x0) and y1 - 0.1 * (y1 - y0) <= annotation.y <= y1)
        self.assertEqual(len(graph._annotations), len(graph.curve_style.annotations))
        state = spectrum.view_state()                                          # kept with the window (sessions)
        self.assertIn("V<sub>s</sub>", json.dumps(state, ensure_ascii=False))
        main.set_text_choice(tg.TextChoice(fields=["temperature"]))
        self.assertFalse(main.write_generated_text(spectrum, graph))          # none of the fields: nothing written

    def test_the_tool_bar_button_keeps_the_choice(self):
        main = self.main
        self.spectrum()
        exec_ = main_module.TextGeneratorDialog.exec

        def ticked(dialog):  # (the user ticks Points, then Write on the graph)
            dialog.set_ticked("points")
            return QtWidgets.QDialog.DialogCode.Accepted

        main_module.TextGeneratorDialog.exec = ticked
        try:
            self.assertTrue(main.act_text_generator.isEnabled())
            main.act_text_generator.trigger()
        finally:
            main_module.TextGeneratorDialog.exec = exec_
        graph = main.active_curve_graph()
        self.assertTrue(graph.curve_style.annotations[-1].text.endswith(", 5 points"))
        self.assertEqual(main.text_choice.fields, ["bias", "current", "points"])
        stored = json.loads(main.settings.value(tg.SETTINGS_KEY))             # kept for the next start
        self.assertEqual(stored["fields"], ["bias", "current", "points"])
        again = main_module.MainWindow()
        try:
            self.assertEqual(again.text_choice.fields, ["bias", "current", "points"])
        finally:
            again._quitting = True
            again.close()
            again.deleteLater()

    def test_the_choice_in_sessions(self):
        main = self.main
        self.image()
        main.set_text_choice(tg.TextChoice(fields=["size", "bias"], labels={"bias": "U"}, separator=" | "))
        saved = main.save_session_to(self.dir / "work.yisession")
        document = json.loads(saved.read_text(encoding="utf-8"))
        self.assertEqual(document["settings"][tg.SESSION_KEY]["fields"], ["size", "bias"])
        main.set_text_choice(tg.TextChoice())                                   # another choice meanwhile
        self.assertEqual(main.load_session_from(saved, close_open=True), 1)
        self.assertEqual(main.text_choice.fields, ["size", "bias"])            # the session's back
        self.assertEqual(main.text_choice.labels, {"bias": "U"})
        self.assertEqual(main.text_choice.separator, " | ")
        self.assertEqual(json.loads(main.settings.value(tg.SETTINGS_KEY))["separator"], " | ")


if __name__ == "__main__":
    unittest.main()
