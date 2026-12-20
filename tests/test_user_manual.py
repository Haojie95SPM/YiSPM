# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Help ▸ User manual: the window opens from the Help menu (F1); every menu item of the program is explained by a page
(so that a new tool cannot be added without its page); links, pictures and searches work; no page names other
software; opening the manual leaves the program's menus intact."""

from __future__ import annotations

import collections
import dataclasses
import os
import re
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

import shiboken6  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
SETTINGS_DIR = tempfile.mkdtemp()  # keep the user's settings untouched
QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope, SETTINGS_DIR)

from yispm import CITATION, DOI, INSPIRATION, REPOSITORY_URL, WSXM_CITATION, WSXM_URL  # noqa: E402
from yispm.gui import language, portable, representation  # noqa: E402
from yispm.gui import main_window as main_module  # noqa: E402
from yispm.gui.data_book import PANEL_KINDS  # noqa: E402
from yispm.gui.manual import CHAPTERS, HOME, UserManualWindow, menu_actions, translation  # noqa: E402
from yispm.gui.manual.figures import FIGURES, figure  # noqa: E402
from yispm.gui.manual.window import shortcut_text, tip_text  # noqa: E402
from yispm.gui.menu_search import manual_entries  # noqa: E402
from yispm.gui.manual.markup import CREDIT, figures_of, links_of, plain_text, walk  # noqa: E402
from yispm.processing.book_histograms import HISTOGRAM_KINDS  # noqa: E402
from yispm.processing.image import FLATTEN_PLUS_DOI  # noqa: E402

# Names of other software and companies (as tests/test_vendor_names.py; "nanotec" as a word: journals such as "Nat.
# Nanotechnol." are cited)
VENDORS = re.compile(r"wsxm|nanonis|createc|stmafm|\bnanotec\b|bruker|nanoscope|nanosurf|omicron|\brhk\b|\bjpk\b|"
                     r"asylum|park systems|\bscala\b|\bigor\b|powerpoint|excel\b|inkscape|origin(pro|lab)|gwyddion|"
                     r"anfatec|afm ?workshop|vernissage", re.IGNORECASE)
EXTENSION = re.compile(r"\.[A-Za-z][\w-]*")  # (file extensions such as ".wsxm" name formats, not software)


def pages():
    return list(walk(CHAPTERS))


class ManualTestCase(unittest.TestCase):
    def setUp(self):
        self.main = main_module.MainWindow()

    def tearDown(self):
        self.main._quitting = True
        self.main.close()
        self.main.deleteLater()
        APP.processEvents()


class ManualContentTests(unittest.TestCase):
    def test_keys_are_unique_and_links_lead_to_pages(self):
        keys = [p.key for p in pages()]
        self.assertEqual(len(keys), len(set(keys)), "two pages with one key")
        self.assertIn(HOME, keys)
        for p in pages():
            with self.subTest(page=p.key):
                self.assertTrue(p.title and p.summary)
                for target in links_of(p):
                    self.assertIn(target, keys, f"{p.key} links to a page that does not exist: {target}")
                for name in figures_of(p):
                    self.assertIn(name, FIGURES)

    def test_no_page_names_other_software(self):
        credits = 0
        for p in pages():
            with self.subTest(page=p.key):
                credits += len(CREDIT.findall(p.body))
                # (only a credit — the software that inspired the program, the article a method is adapted from — may
                # name other software: user's wish)
                uncredited = dataclasses.replace(p, body=CREDIT.sub(" ", p.body))
                text = EXTENSION.sub("", plain_text(uncredited) + " " + " ".join(p.code))
                self.assertIsNone(VENDORS.search(text), VENDORS.search(text) and VENDORS.search(text).group(0))
        self.assertGreaterEqual(credits, 4)  # (the welcome page, the licence and citation page, Flatten plus)

    def test_inspiration_and_citations_credited(self):
        texts = {p.key: plain_text(p) for p in pages()}
        for key in ("welcome", "reference.about"):
            self.assertIn(INSPIRATION.split(" (")[0], texts[key])                # (the address is a link)
            self.assertIn(WSXM_URL, texts[key])
        self.assertIn(CITATION, texts["reference.about"])
        self.assertIn(DOI, texts["reference.about"])
        self.assertIn(REPOSITORY_URL, texts["reference.about"])
        self.assertIn(WSXM_CITATION, texts["reference.about"])
        self.assertIn("Flatten plus is adapted from", texts["process.flatten"])
        self.assertIn(FLATTEN_PLUS_DOI, texts["process.flatten"])
        self.assertIn("Bioinformatics 31, 2918–2920 (2015)", texts["process.flatten"])

    def test_example_pictures_are_made_by_the_program(self):
        for name in FIGURES:
            with self.subTest(figure=name):
                image = figure(name)
                self.assertFalse(image.isNull())
                self.assertGreater(image.height(), 200, "the picture could not be made (a note instead)")
        self.assertLess(figure("no such picture").height(), 200)


class ManualWindowTests(ManualTestCase):
    def test_help_menu_opens_the_manual(self):
        help_menu = next(a for a in self.main.menuBar().actions() if a.text().replace("&", "") == "Help")
        submenus = {m.menuAction(): m for m in self.main.menuBar().findChildren(QtWidgets.QMenu)}
        first = submenus[help_menu].actions()[0]
        self.assertIs(first, self.main.act_manual)
        self.assertEqual(self.main.act_manual.shortcut(), QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.HelpContents))
        self.main.settings.remove("manual/page")  # (the first time: the first page)
        self.main.act_manual.trigger()
        window = self.main._manual
        self.assertIsInstance(window, UserManualWindow)
        self.assertTrue(window.isVisible())
        self.assertIsNone(window.parent())  # (a window of its own: it can go behind the program)
        self.assertIs(self.main.show_manual(), window)  # (one at a time)
        self.assertEqual(window.current, HOME)

    def test_every_menu_item_is_explained_by_a_page(self):
        """A new menu item needs its page: add it to the ``where`` of the page that explains it."""
        self.main._update_window_menu()
        declared = {item for p in pages() for item in p.where}
        live = {path for path, _action in menu_actions(self.main.menuBar())}
        self.assertGreater(len(live), 140)
        missing = sorted(live - declared)
        self.assertEqual(missing, [], "menu items without a page in the User manual")
        stale = sorted(declared - live)
        self.assertEqual(stale, [], "pages list menu items that no longer exist")

    def test_every_page_shows(self):
        window = self.main.show_manual()
        for p in pages():
            with self.subTest(page=p.key):
                window.show_page(p.key)
                self.assertEqual(window.current, p.key)
                text = window.browser.toPlainText()
                self.assertIn(p.title, text)
                if p.where:
                    self.assertIn("Where to find it", text)
        for key in ("reference.menus", "reference.toolbars"):  # (made from the running program)
            window.show_page(key)
            text = window.browser.toPlainText()
            self.assertIn("Global plane", text)
            self.assertIn("Curve drawn settings", text)
        window.show_page("reference.menus")
        self.assertIn(portable.key_names("Ctrl+D"), window.browser.toPlainText())  # (macOS: ⌘+D)

    def test_opening_the_manual_leaves_the_menus_intact(self):
        before = menu_actions(self.main.menuBar())
        window = self.main.show_manual()
        for key in ("reference.menus", "reference.toolbars", "process.plane"):
            window.show_page(key)
        APP.processEvents()
        for path, action in before:
            self.assertTrue(shiboken6.isValid(action), path)
        self.assertTrue(all(shiboken6.isValid(a) for a in self.main.process_actions.values()))

    def test_search_navigation_and_text_size(self):
        window = self.main.show_manual()
        window.search.setText("step height")
        self.assertIn("analysis.terraces", window.matching(window.words()))
        self.assertFalse(window.items["analysis.terraces"].isHidden())
        self.assertTrue(window.items["files.heuristic"].isHidden())
        window.show_page("analysis.terraces")
        self.assertTrue(window.browser.extraSelections())  # (the words highlighted)
        window.search.setText("zzqqxx")
        self.assertEqual(window.matching(window.words()), [])
        self.assertIn("No page", window.found.text())
        window.search.clear()
        self.assertFalse(window.items["files.heuristic"].isHidden())

        window.show_page(HOME)
        window.show_page("process.plane")
        window._link(QtCore.QUrl("page:process.flatten"))
        self.assertEqual(window.current, "process.flatten")
        window.back()
        self.assertEqual(window.current, "process.plane")
        window.forward()
        self.assertEqual(window.current, "process.flatten")
        window._step(1)
        self.assertEqual(window.current, window.order[window.order.index("process.flatten") + 1])
        size = window.browser.font().pointSizeF()
        window.zoom(1)
        self.assertGreater(window.browser.font().pointSizeF(), size)

    def test_the_place_page_and_text_size_are_remembered(self):
        window = self.main.show_manual("display.palette")
        window.zoom(1)
        size = window.browser.font().pointSizeF()
        window.close()
        APP.processEvents()
        again = self.main.show_manual()
        self.assertEqual(again.current, "display.palette")
        self.assertAlmostEqual(again.browser.font().pointSizeF(), size)

    def test_tool_bars_are_listed(self):
        groups = self.main.tool_bar_groups()
        self.assertEqual(set(groups), {"Main tool bar", "Image tool bar", "Curve tool bar", "Data book tool bar"})
        main, plots = self.main, self.main.book_plot_actions
        listed = [tool for group in groups["Data book tool bar"] for tool in group]
        self.assertEqual(listed, [[main.act_book_undo], [main.act_book_redo], [main.act_book_import],
                                  [main.act_book_export], list(main.book_sort_actions.values()),
                                  [main.act_book_column_stats], [main.act_book_row_stats], [main.act_book_merge],
                                  list(main.book_border_actions.values()), main.book_fill_actions]
                         + [[action] for action in (main.act_book_plot, main.act_book_scatter,
                                                    main.act_book_line_symbol, main.act_book_columns,
                                                    main.act_book_plot_setup)]
                         + [[plots["double_y"]], [plots[k] for k in ("waterfall", "waterfall_y", "waterfall_z")],
                            [plots["stacked_lines"]], [plots[k] for k in PANEL_KINDS],
                            [plots[k] for k in HISTOGRAM_KINDS]])                # (the plots last, user's wish)
        self.assertEqual(listed[8][0].text(), "All Borders")                  # (on the button: All Borders, user's wish)
        self.assertEqual(sorted(map(id, (a for tool in listed for a in tool))), sorted(map(id, main.book_actions)))
        self.assertIn([self.main.act_load_session], groups["Main tool bar"][0])
        image = [action for group in groups["Image tool bar"] for tool in group for action in tool]
        self.assertIn(self.main.process_actions["plane"], image)
        self.assertIn(self.main.process_actions["local_fit2"], image)  # (in the Plane button's list)
        curve = [action for group in groups["Curve tool bar"] for tool in group for action in tool]
        self.assertIn(self.main.act_multi_recalibrate, curve)

    def test_shortcuts_as_each_keyboard_names_them(self):
        """The reference pages write each item's shortcut: Ctrl+D on Windows and Linux, ⌘+D on macOS (as the program's
        other texts there) — not left out because macOS' own way of writing it (⌘D) has no "+"."""
        action = QtGui.QAction("Duplicate")
        action.setShortcut(QtGui.QKeySequence("Ctrl+D"))
        keys = QtGui.QAction("Rename")
        keys.setShortcut(QtGui.QKeySequence("F2"))
        for system, expected in (("win32", "Ctrl+D"), ("linux", "Ctrl+D"), ("darwin", "⌘+D")):
            with self.subTest(system=system), mock.patch.object(portable, "system", return_value=system):
                self.assertEqual((shortcut_text(action), shortcut_text(keys)), (expected, "F2"))
        self.assertEqual(shortcut_text(QtGui.QAction("Open")), "")

    def test_every_tool_description_translated(self):
        """The reference pages list what each menu item and button does: in Spanish and Chinese too."""
        tips = {tip_text(action) for _path, action in menu_actions(self.main.menuBar())}
        tips |= {tip_text(action) for groups in self.main.tool_bar_groups().values() for group in groups
                 for tool in group for action in tool}
        for code in translation.LANGUAGES:
            with self.subTest(language=code):
                texts = translation.load(code).tips
                self.assertEqual(sorted(tip for tip in tips if tip and not texts.get(tip)), [])

    def test_the_manual_follows_the_language(self):
        """File ▸ Settings ▸ Language: Spanish — the manual in Spanish (pages, index, menu items named as the menus
        show them, window texts, search); French — in English; back to English."""
        main = self.main
        main.settings.remove("manual/page")
        window = main.show_manual()
        spanish = translation.load("es")
        main.apply_representation(representation.RepresentationSettings(language="es"))
        try:
            window.show_page("process.plane")
            text = window.browser.toPlainText()
            self.assertIn(spanish.pages["process.plane"][1], text)
            self.assertIn(translation.Texts("es").menu_path("Process ▸ Plane ▸ Global plane"), text)
            self.assertIn(spanish.ui["Where to find it (the icon: its tool bar button)"], text)
            self.assertTrue(window.windowTitle().endswith(spanish.ui["User Manual"]))
            self.assertEqual(window.items[HOME].text(0), spanish.pages[HOME][1])
            self.assertEqual(window.act_back.text(), spanish.ui["Back"])
            window.search.setText("flatten")  # (the English names find the pages too)
            self.assertIn("process.flatten", window.matching(window.words()))
            window.search.clear()
            entries = {entry.page_key: entry for entry in manual_entries()}
            self.assertEqual(entries["process.plane"].name, spanish.pages["process.plane"][1])
            self.assertFalse(figure("plane", 1.0, spanish.figures).isNull())
            main.apply_representation(representation.RepresentationSettings(language="fr"))  # (no manual in French)
            self.assertIn(next(p.title for p in pages() if p.key == "process.plane"), window.browser.toPlainText())
            self.assertEqual(window.items[HOME].text(0), CHAPTERS[0].title)
        finally:
            main.apply_representation(representation.RepresentationSettings(language="en"))
        self.assertEqual(window.act_back.text(), "Back")


class ManualTranslationTests(unittest.TestCase):
    """The manual in Spanish and Simplified Chinese (yispm/gui/manual/translation.py): every page translated from the
    English as it is now, its structure kept — links, pictures, menu items named as the program's menus show them,
    code, keys, the program's values — and no other software named outside a credit."""

    STRUCTURE = ("p", "ul", "ol", "li", "h2", "h3", "h4", "table", "tr", "td", "th", "tip", "note", "how", "example",
                 "m", "k", "fig", "formula", "credit", "code", "sub", "sup", "a", "contents", "span", "b", "i")
    LINK = re.compile(r"\[\[([\w.\-]+)(?:\|([^\]]+))?\]\]")

    def test_every_page_translated_from_the_current_english(self):
        english = {p.key: p for p in pages()}
        for code in translation.LANGUAGES:
            with self.subTest(language=code):
                outdated = translation.outdated(code, CHAPTERS)
                self.assertEqual(outdated, [], "pages to translate (again) — the fingerprints of their English now: "
                                 + ", ".join(f"{key} {translation.fingerprint(english[key])}" for key in outdated))

    def test_window_texts_and_picture_labels_translated(self):
        labels = []

        class Recorder(dict):
            def get(self, key, default=None):
                labels.append(key)
                return default

        for name in FIGURES:
            figure(name, 1.0, Recorder())
        for code in translation.LANGUAGES:
            with self.subTest(language=code):
                texts = translation.load(code)
                for table, keys in ((texts.ui, translation.UI_TEXTS), (texts.figures, labels)):
                    for key in keys:
                        self.assertTrue(table.get(key), key)
                        self.assertEqual(set(re.findall(r"\{\w+\}", key)), set(re.findall(r"\{\w+\}", table[key])))

    def test_translated_pages_keep_the_structure(self):
        def tags(text):
            return collections.Counter(m.group(1).lower() for m in re.finditer(r"<([A-Za-z]\w*)\b", text)
                                       if m.group(1).lower() in self.STRUCTURE)

        def inner(tag, text):
            return collections.Counter(re.findall(rf"<{tag}(?:\s[^>]*)?>(.*?)</{tag}>", text, flags=re.S))

        for code in translation.LANGUAGES:
            texts, gui = translation.load(code), language.table(code)
            for p in pages():
                translated = translation.translated_page(p, texts)
                with self.subTest(language=code, page=p.key):
                    body = translated.body
                    self.assertEqual(collections.Counter(m.group(1) for m in self.LINK.finditer(body)),
                                     collections.Counter(m.group(1) for m in self.LINK.finditer(p.body)))
                    self.assertEqual(figures_of(translated), figures_of(p))
                    self.assertEqual(tags(body), tags(p.body))
                    self.assertEqual(inner("code", body), inner("code", p.body))
                    self.assertEqual(sorted(re.findall(r"href=['\"]([^'\"]+)", body)),
                                     sorted(re.findall(r"href=['\"]([^'\"]+)", p.body)))
                    self.assertNotIn("{{", body + translated.title + translated.summary)
                    self.assertNotIn("\n", translated.title + translated.summary)
                    plain = EXTENSION.sub("", plain_text(dataclasses.replace(translated, body=CREDIT.sub(" ", body))))
                    self.assertIsNone(VENDORS.search(plain))
                    menus = list(inner("m", body).elements())
                    for menu in inner("m", p.body).elements():  # (each name as the program's menus show it)
                        names = [language.translate(name.strip(), mnemonics=False, code=code, texts=gui)
                                 for name in re.split(r"\s+▸\s+", menu.strip())]
                        pattern = r"\s*▸\s*".join(re.escape(name) if name else ".+?" for name in names)
                        match = next((m for m in menus if re.fullmatch(rf"\s*{pattern}\s*", m, re.S)), None)
                        self.assertIsNotNone(match, f"<m>{menu}</m>")
                        menus.remove(match)


if __name__ == "__main__":
    unittest.main()
