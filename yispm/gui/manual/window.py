# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Help ▸ User manual: the window of the manual — the index (the chapters and their pages) and a search field on
the left, the page on the right, with Back / Forward, Previous / Next page and the text size.

A window of its own, without a parent (as the lock-in settings): it can stay beside the program or go behind it
while the user tries what a page explains; it closes with the program.  Given the main window, its pages show the
tool bar icon and shortcut of each menu item they explain, and two pages are made from the running program itself:
the list of every menu item (Reference ▸ All menu items) and of every tool bar button (Reference ▸ The tool bars),
so that they always match the program."""

from __future__ import annotations

import html
import re

from PySide6 import QtCore, QtGui, QtWidgets

from ... import APP_NAME, __version__
from .. import language, portable
from ..icons import user_manual_icon
from .content import CHAPTERS, HOME
from .figures import figure
from .markup import STYLE_SHEET, Page, box, plain_text, render_body, walk
from .translation import Texts, localized

SETTINGS_PREFIX = "manual/"


def menu_text(text: str) -> str:
    """A menu item's name as the manual writes it: without its accelerator "&" and its trailing "..."."""
    return re.sub(r"&(&?)", r"\1", text).rstrip(".…").strip()


def menu_actions(menu_bar: QtWidgets.QMenuBar) -> list[tuple[str, QtGui.QAction]]:
    """("File ▸ Open", action) for every item of the menus (not the list of windows of the Window menu).

    The submenus are found by their ``menuAction()``, never by ``QAction.menu()``: in PySide, that call hands the
    menu it returns to Python, which then deletes it — and every item in it — once the result is no longer used."""
    submenus = {menu.menuAction(): menu for menu in menu_bar.findChildren(QtWidgets.QMenu)}
    found: list[tuple[str, QtGui.QAction]] = []

    def english(action: QtGui.QAction) -> str:  # (the manual's paths are in English, whatever the program's language)
        return menu_text(language.source_text(action))

    def visit(menu: QtWidgets.QMenu, path: list[str]) -> None:
        for action in menu.actions():
            if action.isSeparator():
                continue
            if action in submenus:
                visit(submenus[action], path + [english(action)])
            elif not re.match(r"^&\d+ ", action.text()):  # (Window menu: "&1 name of a window")
                found.append((" ▸ ".join(path + [english(action)]), action))

    for top in menu_bar.actions():
        if top in submenus:
            visit(submenus[top], [english(top)])
    return found


def shortcut_text(action: QtGui.QAction) -> str:
    """The action's shortcut as written on a keyboard ("Ctrl+D", "F1"; macOS: "⌘+D", as the program's other texts
    name the keys there: :func:`.portable.key_names`), or ""."""
    # (the portable text, the keys joined by "+" on every system: macOS' own, "⌘D", has none — every ⌘ shortcut was
    # left out there)
    text = action.shortcut().toString(QtGui.QKeySequence.SequenceFormat.PortableText)
    return portable.key_names(text) if "+" in text or re.fullmatch(r"F\d+|Del|Delete|Esc", text) else ""


def tip_text(action: QtGui.QAction) -> str:
    """What the action does, as its status tip (else its tool tip without HTML) says."""
    text = action.statusTip() or re.sub(r"<[^>]+>", " ", action.toolTip())
    text = " ".join(html.unescape(text).split())
    return "" if text == menu_text(action.text()) else text


def icon_tag(action_id: str, size: int) -> str:
    """The <img> of the icon of the window's action ``action_id``, ``size`` pixels square."""
    return f'<img src="act:{action_id}@{size}" width="{size}" height="{size}">'


class ManualBrowser(QtWidgets.QTextBrowser):
    """The page: links handled by the window; pictures "fig:name" (examples, :mod:`.figures`) and "act:n@size" (the
    icon of the window's action n, size pixels square) made on request — with as many pixels as the screen shows, so
    that the page never shrinks them (Qt shrinks pictures without smoothing: thin lines would be lost)."""

    def __init__(self, icon_of, figure_texts=lambda: {}, parent=None):
        super().__init__(parent)
        self._icon_of = icon_of
        self._figure_texts = figure_texts  # (the pictures' labels in the manual's language: :mod:`.translation`)
        self._figures: dict[tuple[str, float, int], QtGui.QImage] = {}
        self.setOpenLinks(False)
        self.setOpenExternalLinks(False)
        self.document().setDefaultStyleSheet(STYLE_SHEET)
        self.document().setDocumentMargin(14)
        # A white page with black text whatever the desktop's colours (the boxes are light)
        palette = self.palette()
        for group in (QtGui.QPalette.ColorGroup.Active, QtGui.QPalette.ColorGroup.Inactive):
            palette.setColor(group, QtGui.QPalette.ColorRole.Base, QtGui.QColor("white"))
            palette.setColor(group, QtGui.QPalette.ColorRole.Text, QtGui.QColor(27, 27, 27))
        self.setPalette(palette)

    def loadResource(self, kind: int, url: QtCore.QUrl):  # noqa: N802 (Qt name)
        ratio = max(1.0, self.devicePixelRatioF())
        if url.scheme() == "fig":
            texts = self._figure_texts()
            key = (url.path(), ratio, id(texts))
            if key not in self._figures:
                self._figures[key] = figure(url.path(), ratio, texts)
            return self._figures[key]
        if url.scheme() == "act":
            number, _, size = url.path().partition("@")
            icon = self._icon_of(number)
            if icon is not None and not icon.isNull():
                side = int(size) if size.isdigit() else 24
                return icon.pixmap(QtCore.QSize(side, side), ratio).toImage()
            return QtGui.QImage()
        return super().loadResource(kind, url)


class UserManualWindow(QtWidgets.QWidget):
    """The manual (see the module's description).  ``main``: the program's main window (its menus and tool bars);
    ``store``: QSettings for the window's place, the page read last and the text size."""

    def __init__(self, main: QtWidgets.QMainWindow | None = None, store: QtCore.QSettings | None = None):
        super().__init__(None, QtCore.Qt.WindowType.Window)
        self.setWindowIcon(user_manual_icon())  # (the icon of Help ▸ User manual: told apart from the program's)
        self.main, self.store = main, store
        # The menu items of the program: their icons and shortcuts on the pages that explain them.  (Not named
        # "actions": that would hide QWidget.actions() — the language of the windows reads it, File ▸ Settings.)
        self.menu_items: dict[str, QtGui.QAction] = dict(menu_actions(main.menuBar())) if main is not None else {}
        self.action_ids = {path: str(n) for n, path in enumerate(self.menu_items)}
        self._by_id = {str(n): action for n, action in enumerate(self.menu_items.values())}
        self.page_of_item: dict[str, str] = {}  # menu item -> the (first) page that explains it
        for p in walk(CHAPTERS):
            for item in p.where:
                self.page_of_item.setdefault(item, p.key)
        self.history: list[str] = []
        self.position = -1
        self.current = ""

        self._load_pages()
        self._build()
        self._set_texts()
        self._restore()

    # ------------------------------------------------------------------ building
    def _load_pages(self) -> None:
        """The pages in the manual's language (:mod:`.translation`: the program's language when the manual is
        written in it, else English), and the words the search looks for."""
        self.lang = Texts()
        self.chapters = localized(CHAPTERS, self.lang.code)
        self.pages: dict[str, Page] = {}
        self.parents: dict[str, str] = {}
        for chapter in self.chapters:
            self._index(chapter, None)
        self.order = [p.key for p in walk(self.chapters)]
        self.titles = {p.key: p.title for p in walk(self.chapters)}
        english = {p.key: p for p in walk(CHAPTERS)}
        self.texts = {}
        for p in walk(self.chapters):
            # (a translated page is found by its English title too: the names the menu search also knows)
            extra = "" if p.title == english[p.key].title else " " + english[p.key].title
            self.texts[p.key] = (plain_text(p) + extra).lower()
            if p.generated:
                self.texts[p.key] += " " + re.sub(r"<[^>]+>", " ", self.generated_html(p)).lower()

    def retranslate(self) -> None:
        """The program's language changed (File ▸ Settings): the manual in its language from now on — the page read
        stays."""
        self._load_pages()
        self.tree.blockSignals(True)
        self.tree.clear()
        self.items = {}
        for chapter in self.chapters:
            self._add_item(chapter, self.tree.invisibleRootItem(), top=True)
        self.tree.blockSignals(False)
        self._set_texts()
        if self.current:
            self.show_page(self.current, record=False)
        self._search_changed()

    def _set_texts(self) -> None:
        """The texts of the window in the manual's language.  In English they are written in English, and the
        program's own translation (:mod:`yispm.gui.language`) shows them in the language of the windows."""
        ui = self.lang.ui
        self.setWindowTitle(f"{APP_NAME} {__version__} — {ui('User Manual')}")
        self.index_label.setText(f"<b>{html.escape(ui('Index'))}</b>")
        self.search.setPlaceholderText(ui("Search the manual (Ctrl+F)"))
        for action, text in ((self.act_back, "Back"), (self.act_forward, "Forward"), (self.act_home, "Contents"),
                             (self.act_previous, "◀ Previous page"), (self.act_next, "Next page ▶")):
            action.setText(ui(text))

    def _index(self, item: Page, parent: str | None) -> None:
        self.pages[item.key] = item
        if parent is not None:
            self.parents[item.key] = parent
        for child in item.children:
            self._index(child, item.key)

    def _build(self) -> None:
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Search the manual (Ctrl+F)")
        self.search.setClearButtonEnabled(True)
        self.search.setToolTip("Pages with every word typed are listed; the words are highlighted on the page.  "
                               "Enter opens the first page found, Esc clears the search.")
        self.search.textChanged.connect(self._search_changed)
        self.search.returnPressed.connect(self._open_first_found)
        self.found = QtWidgets.QLabel()
        self.found.setStyleSheet("color: #666;")
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setIndentation(14)
        self.items: dict[str, QtWidgets.QTreeWidgetItem] = {}
        for chapter in self.chapters:
            self._add_item(chapter, self.tree.invisibleRootItem(), top=True)
        self.tree.currentItemChanged.connect(self._item_chosen)
        left = QtWidgets.QWidget()
        left_layout = QtWidgets.QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        self.index_label = QtWidgets.QLabel("<b>Index</b>")
        left_layout.addWidget(self.index_label)
        left_layout.addWidget(self.search)
        left_layout.addWidget(self.found)
        left_layout.addWidget(self.tree, 1)

        self.browser = ManualBrowser(lambda n: self._by_id[n].icon() if n in self._by_id else None,
                                     lambda: self.lang.figures())
        self.browser.anchorClicked.connect(self._link)
        bar = QtWidgets.QToolBar()
        bar.setIconSize(QtCore.QSize(18, 18))
        bar.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        style = self.style()
        sp = QtWidgets.QStyle.StandardPixmap
        self.act_back = bar.addAction(style.standardIcon(sp.SP_ArrowBack), "Back", self.back)
        self.act_back.setShortcut(QtGui.QKeySequence.StandardKey.Back)
        if portable.MAC and QtGui.QKeySequence("Alt+Left") not in self.act_back.shortcuts():
            # (⌥← too, as the manual and this tooltip say; ⌘[ is the Mac's own)
            self.act_back.setShortcuts([*self.act_back.shortcuts(), QtGui.QKeySequence("Alt+Left")])
        self.act_back.setToolTip("The page shown before (Alt+Left)")
        self.act_forward = bar.addAction(style.standardIcon(sp.SP_ArrowForward), "Forward", self.forward)
        self.act_forward.setShortcut(QtGui.QKeySequence.StandardKey.Forward)
        if portable.MAC and QtGui.QKeySequence("Alt+Right") not in self.act_forward.shortcuts():
            self.act_forward.setShortcuts([*self.act_forward.shortcuts(), QtGui.QKeySequence("Alt+Right")])
        self.act_forward.setToolTip("The page shown after (Alt+Right)")
        self.act_home = bar.addAction(style.standardIcon(sp.SP_DirHomeIcon), "Contents", lambda: self.show_page(HOME))
        self.act_home.setToolTip("The first page: what the manual holds, chapter by chapter")
        bar.addSeparator()
        self.act_previous = bar.addAction("◀ Previous page", lambda: self._step(-1))
        self.act_previous.setShortcut(QtGui.QKeySequence("Ctrl+PgUp"))
        if portable.MAC:  # (a Mac laptop has no Page Up key but fn + up: ⇧⌘[ too, the Mac's "previous")
            self.act_previous.setShortcuts([QtGui.QKeySequence("Ctrl+PgUp"),
                                            QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.PreviousChild)])
        self.act_previous.setToolTip("The page before this one in the index (Ctrl+Page Up)")
        self.act_next = bar.addAction("Next page ▶", lambda: self._step(1))
        self.act_next.setShortcut(QtGui.QKeySequence("Ctrl+PgDown"))
        if portable.MAC:  # (⇧⌘] too)
            self.act_next.setShortcuts([QtGui.QKeySequence("Ctrl+PgDown"),
                                        QtGui.QKeySequence(QtGui.QKeySequence.StandardKey.NextChild)])
        self.act_next.setToolTip("The page after this one in the index, to read the manual as a book "
                                 "(Ctrl+Page Down)")
        bar.addSeparator()
        smaller = bar.addAction("A−", lambda: self.zoom(-1))
        smaller.setShortcut(QtGui.QKeySequence.StandardKey.ZoomOut)
        smaller.setToolTip("Smaller text (Ctrl+−; also Ctrl + mouse wheel)")
        larger = bar.addAction("A+", lambda: self.zoom(1))
        larger.setShortcuts([QtGui.QKeySequence.StandardKey.ZoomIn, QtGui.QKeySequence("Ctrl+=")])
        larger.setToolTip("Larger text (Ctrl++; also Ctrl + mouse wheel)")
        right = QtWidgets.QWidget()
        right_layout = QtWidgets.QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(bar)
        right_layout.addWidget(self.browser, 1)

        self.splitter = QtWidgets.QSplitter()
        self.splitter.addWidget(left)
        self.splitter.addWidget(right)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([300, 820])
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(self.splitter)
        find = QtGui.QShortcut(QtGui.QKeySequence.StandardKey.Find, self)
        find.activated.connect(lambda: (self.search.setFocus(), self.search.selectAll()))
        escape = QtGui.QShortcut(QtGui.QKeySequence(QtCore.Qt.Key.Key_Escape), self.search)
        escape.setContext(QtCore.Qt.ShortcutContext.WidgetShortcut)
        escape.activated.connect(self.search.clear)

    def _add_item(self, item: Page, parent: QtWidgets.QTreeWidgetItem, top: bool = False) -> None:
        tree_item = QtWidgets.QTreeWidgetItem(parent, [item.title])
        tree_item.setData(0, QtCore.Qt.ItemDataRole.UserRole, item.key)
        tree_item.setToolTip(0, item.summary)
        if top:
            font = tree_item.font(0)
            font.setBold(True)
            tree_item.setFont(0, font)
        self.items[item.key] = tree_item
        for child in item.children:
            self._add_item(child, tree_item)

    def _restore(self) -> None:
        store = self.store
        geometry = store.value(SETTINGS_PREFIX + "geometry") if store is not None else None
        if geometry is not None:
            self.restoreGeometry(geometry)
        else:
            screen = (self.main.screen() if self.main is not None else None) or QtGui.QGuiApplication.primaryScreen()
            room = screen.availableGeometry()
            self.resize(min(1180, int(room.width() * 0.85)), min(820, int(room.height() * 0.88)))
            self.move(room.center() - self.rect().center())
        splitter = store.value(SETTINGS_PREFIX + "splitter") if store is not None else None
        if splitter is not None:
            self.splitter.restoreState(splitter)
        size = store.value(SETTINGS_PREFIX + "font_size", 0.0, type=float) if store is not None else 0.0
        if size and size > 4:
            font = self.browser.font()
            font.setPointSizeF(size)
            self.browser.setFont(font)
        last = store.value(SETTINGS_PREFIX + "page", HOME) if store is not None else HOME
        self.show_page(last if last in self.pages else HOME)

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        if self.store is not None:
            self.store.setValue(SETTINGS_PREFIX + "geometry", self.saveGeometry())
            self.store.setValue(SETTINGS_PREFIX + "splitter", self.splitter.saveState())
            self.store.setValue(SETTINGS_PREFIX + "page", self.current)
            self.store.setValue(SETTINGS_PREFIX + "font_size", self.browser.font().pointSizeF())
        super().closeEvent(event)

    # ------------------------------------------------------------------ pages
    def page_html(self, key: str) -> str:
        """The whole page ``key`` as Qt rich text: where it is, its title and summary, the menu items it explains,
        its body, its pages (a chapter), See also, where it is in the code, Previous / Next."""
        p = self.pages[key]
        trail = []
        parent = self.parents.get(key)
        while parent is not None:
            trail.insert(0, f'<a href="page:{parent}">{html.escape(self.titles[parent])}</a>')
            parent = self.parents.get(parent)
        ui = self.lang.ui
        crumb = (" ▸ ".join([f'<a href="page:{HOME}">{html.escape(ui("Manual"))}</a>'] + trail) if key != HOME
                 else html.escape(ui("User manual")))
        icon = next((self.action_ids[w] for w in p.where if w in self.menu_items
                     and not self.menu_items[w].icon().isNull()), None)
        heading = (icon_tag(icon, 30) + "&nbsp;" if icon is not None else "") + p.title
        parts = [f'<p class="crumb">{crumb}</p>', f"<h1>{heading}</h1>", f'<p class="lead">{p.summary}</p>']
        if p.where:
            parts.append(self.where_html(p))
        parts.append(self.generated_html(p) if p.generated else render_body(p.body, self.titles, ui))
        if "<contents/>" in parts[-1]:
            parts[-1] = parts[-1].replace("<contents/>", self.contents_html())
        if p.children:
            rows = "".join(f'<tr><td valign="top" style="padding: 3px 14px 3px 0px;"><a href="page:{c.key}">'
                           f'{html.escape(c.title)}</a></td><td valign="top" style="padding: 3px 0px;">{c.summary}</td>'
                           f'</tr>' for c in p.children)
            parts.append(f"<h3>{html.escape(ui('In this chapter'))}</h3><table cellspacing='0'>{rows}</table>")
        if p.see:
            parts.append(f"<h3>{html.escape(ui('See also'))}</h3><p>" + " · ".join(
                f'<a href="page:{s}">{html.escape(self.titles.get(s, s))}</a>' for s in p.see) + "</p>")
        if p.code:
            parts.append(f'<p class="small"><b>{html.escape(ui("In the code:"))}</b> '
                         + ", ".join(f"<code>{html.escape(c)}</code>" for c in p.code) + "</p>")
        index = self.order.index(key)
        neighbours = []
        if index > 0:
            before = self.order[index - 1]
            neighbours.append(f'<a href="page:{before}">◀ {html.escape(self.titles[before])}</a>')
        if index + 1 < len(self.order):
            after = self.order[index + 1]
            neighbours.append(f'<a href="page:{after}">{html.escape(self.titles[after])} ▶</a>')
        parts.append('<hr><table width="100%"><tr><td>' + (neighbours[0] if index > 0 else "")
                     + '</td><td align="right">' + (neighbours[-1] if index + 1 < len(self.order) else "")
                     + "</td></tr></table>")
        return self.as_shown("\n".join(parts))

    def as_shown(self, text: str, platform: str | None = None) -> str:
        """A page as this system shows the program (:mod:`..portable`): outside Windows the menu items Copy Enhanced
        Metafile (With Scale) are Copy Vector Graphics (SVG there), in the manual's language; on macOS the keys are ⌘
        and ⌥ (Qt's Ctrl and Alt).  Windows: the page as written."""
        platform = platform or portable.system()
        if platform != "win32":
            for old, new in portable.NON_WINDOWS_NAMES:  # (the longest first)
                text = text.replace(old, new)
                shown_old, shown_new = self.lang.menu_path(old), self.lang.menu_path(new)
                if shown_old != old and shown_new != new:
                    text = text.replace(shown_old, shown_new)
        return portable.key_names(text, platform)

    def where_html(self, p: Page) -> str:
        """Where to find what the page explains: each menu item with its tool bar icon and shortcut."""
        rows = []
        for item in p.where:
            action = self.menu_items.get(item)
            icon = icon_tag(self.action_ids[item], 22) if action is not None and not action.icon().isNull() else ""
            keys = shortcut_text(action) if action is not None else ""
            rows.append(f'<tr><td width="28" valign="middle">{icon}</td><td valign="middle">'
                        f'<span class="menu">{html.escape(self.lang.menu_path(item))}</span>'
                        + (f'&nbsp;&nbsp;<span class="key">&nbsp;{html.escape(keys)}&nbsp;</span>' if keys else "")
                        + "</td></tr>")
        icons = any(w in self.menu_items and not self.menu_items[w].icon().isNull() for w in p.where)
        title = self.lang.ui("Where to find it (the icon: its tool bar button)" if icons else "Where to find it")
        return box("tip", f"<table cellspacing='0' cellpadding='1'>{''.join(rows)}</table>", html.escape(title),
                   self.lang.ui)

    def contents_html(self) -> str:
        """Every chapter with its pages (the first page)."""
        out = []
        for chapter in self.chapters:
            if chapter.key == HOME:
                continue
            pages = ", ".join(f'<a href="page:{c.key}">{html.escape(c.title)}</a>' for c in chapter.children)
            out.append(f'<p><b><a href="page:{chapter.key}">{html.escape(chapter.title)}</a></b> — '
                       f'{chapter.summary}<br><span class="small">{pages}</span></p>')
        return "".join(out)

    def generated_html(self, p: Page) -> str:
        """The pages made from the running program: every menu item, every tool bar button."""
        ui = self.lang.ui
        intro = render_body(p.body, self.titles, ui)
        if self.main is None:
            return intro + box("note", html.escape(ui("Open the manual from the program (Help ▸ User manual) to see "
                                                      "this list.")), ui=ui)
        if p.generated == "menus":
            return intro + self._menus_html()
        if p.generated == "toolbars":
            return intro + self._toolbars_html()
        return intro

    def _action_row(self, action: QtGui.QAction, name: str, path: str | None, indent: bool = False) -> str:
        icon = icon_tag(self.action_ids[path], 20) if path in self.action_ids and not action.icon().isNull() else ""
        keys = shortcut_text(action)
        page_key = self.page_of_item.get(path or "")
        link = f'<a href="page:{page_key}">{html.escape(self.titles[page_key])}</a>' if page_key else ""
        label = ("&nbsp;&nbsp;&nbsp;&nbsp;↳ " if indent else "") + f"<b>{html.escape(name)}</b>"
        if keys:
            label += f'<br><span class="key">&nbsp;{html.escape(keys)}&nbsp;</span>'
        return (f'<tr><td valign="top" width="26">{icon}</td><td valign="top">{label}</td>'
                f'<td valign="top">{html.escape(self.lang.tip(tip_text(action)))}</td>'
                f'<td valign="top">{link}</td></tr>')

    def _header(self, first: str) -> str:
        """The header row of a table of actions (fixed widths: the tables of every group line up)."""
        ui = self.lang.ui
        return (f"<tr><th width='3%'></th><th align='left' width='22%'>{html.escape(ui(first))}</th>"
                f"<th align='left' width='53%'>{html.escape(ui('What it does'))}</th>"
                f"<th align='left' width='22%'>{html.escape(ui('Page'))}</th></tr>")

    def _menus_html(self) -> str:
        out = []
        current = None
        rows: list[str] = []
        header = self._header("Item")
        for path, action in self.menu_items.items():
            top, _, rest = path.partition(" ▸ ")
            if top != current:
                if rows:
                    out.append(f"<table cellspacing='0' cellpadding='4' width='100%'>{header}{''.join(rows)}</table>")
                out.append(f"<h2>{html.escape(self.lang.menu_path(top))}</h2>")
                current, rows = top, []
            rows.append(self._action_row(action, self.lang.menu_path(rest), path))
        if rows:
            out.append(f"<table cellspacing='0' cellpadding='4' width='100%'>{header}{''.join(rows)}</table>")
        return "".join(out)

    def _toolbars_html(self) -> str:
        groups_of = getattr(self.main, "tool_bar_groups", None)
        if groups_of is None:
            return ""
        path_of = {id(action): path for path, action in self.menu_items.items()}
        out = []
        header = self._header("Button")
        for title, groups in groups_of().items():
            out.append(f"<h2>{html.escape(self.lang.ui(title))}</h2>")
            for number, group in enumerate(groups, start=1):
                rows = []
                for tool in group:
                    for k, action in enumerate(tool):
                        name = action.iconText() or menu_text(action.text())
                        rows.append(self._action_row(action, name, path_of.get(id(action)), indent=k > 0))
                group_title = f"<b>{html.escape(self.lang.ui('Group {number}', number=number))}</b>"
                if number == 1:
                    group_title += " " + html.escape(self.lang.ui(
                        "(a button with ↳ items below it has a drop-down list: the first tool on the button, the "
                        "others in its list)"))
                out.append(f"<p class='small'>{group_title}</p>")
                out.append(f"<table cellspacing='0' cellpadding='4' width='100%'>{header}{''.join(rows)}</table>")
        return "".join(out)

    def show_page(self, key: str, record: bool = True) -> None:
        if key not in self.pages:
            return
        self.browser.setHtml(self.page_html(key))
        self.browser.verticalScrollBar().setValue(0)
        self.current = key
        if record:
            del self.history[self.position + 1:]
            self.history.append(key)
            self.position = len(self.history) - 1
        item = self.items.get(key)
        if item is not None:
            self.tree.blockSignals(True)
            self.tree.setCurrentItem(item)
            self.tree.scrollToItem(item)
            self.tree.blockSignals(False)
        self._update_buttons()
        self._highlight()

    def _update_buttons(self) -> None:
        self.act_back.setEnabled(self.position > 0)
        self.act_forward.setEnabled(self.position + 1 < len(self.history))
        index = self.order.index(self.current) if self.current in self.order else 0
        self.act_previous.setEnabled(index > 0)
        self.act_next.setEnabled(index + 1 < len(self.order))

    def back(self) -> None:
        if self.position > 0:
            self.position -= 1
            self.show_page(self.history[self.position], record=False)

    def forward(self) -> None:
        if self.position + 1 < len(self.history):
            self.position += 1
            self.show_page(self.history[self.position], record=False)

    def _step(self, step: int) -> None:
        index = self.order.index(self.current) + step
        if 0 <= index < len(self.order):
            self.show_page(self.order[index])

    def zoom(self, step: int) -> None:
        if step > 0:
            self.browser.zoomIn(1)
        elif self.browser.font().pointSizeF() > 6:
            self.browser.zoomOut(1)

    def _item_chosen(self, item: QtWidgets.QTreeWidgetItem | None, _previous=None) -> None:
        if item is not None:
            key = item.data(0, QtCore.Qt.ItemDataRole.UserRole)
            if key != self.current:
                self.show_page(key)

    def _link(self, url: QtCore.QUrl) -> None:
        if url.scheme() == "page":
            target = url.path()
            if target in self.pages:
                self.show_page(target)
        elif url.scheme() in ("http", "https", "mailto"):
            QtGui.QDesktopServices.openUrl(url)
        elif url.hasFragment():
            self.browser.scrollToAnchor(url.fragment())

    # ------------------------------------------------------------------ search
    def words(self) -> list[str]:
        return [w for w in self.search.text().lower().split() if w]

    def matching(self, words: list[str]) -> list[str]:
        """The pages (keys, in reading order) holding every word of ``words``."""
        return [key for key in self.order if all(w in self.texts[key] for w in words)]

    def _search_changed(self, _text: str = "") -> None:
        words = self.words()
        if not words:
            self.found.setText("")
            for item in self.items.values():
                item.setHidden(False)
                item.setExpanded(False)
            current = self.items.get(self.current)
            if current is not None:
                self.tree.scrollToItem(current)
            self._highlight()
            return
        matches = set(self.matching(words))
        shown = set(matches)
        for key in matches:
            parent = self.parents.get(key)
            while parent is not None:
                shown.add(parent)
                parent = self.parents.get(parent)
        for key, item in self.items.items():
            item.setHidden(key not in shown)
            item.setExpanded(key in shown and item.childCount() > 0)
            font = item.font(0)
            font.setItalic(key in shown and key not in matches)
            item.setFont(0, font)
        count = len(matches)
        ui = self.lang.ui
        self.found.setText(ui("No page found") if not count else ui("1 page found") if count == 1
                           else ui("{count} pages found", count=count))
        self._highlight()

    def _open_first_found(self) -> None:
        matches = self.matching(self.words())
        if matches:
            self.show_page(matches[0] if self.current not in matches else self.current)

    def _highlight(self) -> None:
        """The words searched highlighted on the page, the first one scrolled into view."""
        selections = []
        first = None
        document = self.browser.document()
        colour = QtGui.QTextCharFormat()
        colour.setBackground(QtGui.QColor(255, 230, 90))
        for word in self.words():
            cursor = QtGui.QTextCursor(document)
            while True:
                cursor = document.find(word, cursor)
                if cursor.isNull():
                    break
                selection = QtWidgets.QTextEdit.ExtraSelection()
                selection.cursor = cursor
                selection.format = colour
                selections.append(selection)
                if first is None or cursor.selectionStart() < first:
                    first = cursor.selectionStart()
        self.browser.setExtraSelections(selections)
        if first is not None:
            cursor = QtGui.QTextCursor(document)
            cursor.setPosition(first)
            self.browser.setTextCursor(cursor)
            self.browser.ensureCursorVisible()
