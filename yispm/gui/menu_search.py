# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The search box of the menu bar, right after the Help menu (user's wish): type a few letters of a tool's name — or of what it does —
and a list drops down at once with the menu items and the pages of the user manual that match; Enter (or a click) runs
the tool, or opens the page.

* Every item of every menu is found (its name, its menu path, its description): "gauss" finds Process ▸ Gaussian
  Smooth, "drift" the drift compensation, the drift-corrected averaging and their manual pages.  An item not available
  for the active window is listed greyed; choosing it says so in the status bar.
* The pages of the manual are found by their title and summary (the manual opens on the page).
* Every word typed must appear (in any order, whatever the case); the names that start with what was typed come
  first, then the other matches of the name, then those of the menu path or description, the manual pages last.
* Ctrl+F puts the cursor in the box; Esc clears it; ↑ ↓ choose in the list.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6 import QtCore, QtGui, QtWidgets

from . import language

MAX_RESULTS = 40
ENTRY_ROLE = QtCore.Qt.ItemDataRole.UserRole + 1
PATH_SEPARATOR = " ▸ "


@dataclass
class Entry:
    """A menu item (``action``) or a manual page (``page_key``) the search can find."""
    name: str
    path: str        # the menu path ("Process ▸ Plane"), or "User manual ▸ chapter"
    text: str        # what it does (status tip / summary)
    action: QtGui.QAction | None = None
    page_key: str = ""
    english: str = ""  # its name in English, when the program is in another language (found too: as in the manual)

    def rank(self, words: list[str], query: str) -> int | None:
        """How well it matches (lower: better); None: not every word is found."""
        name, rest = self.name.lower(), f"{self.path} {self.text} {self.english}".lower()
        if not all(word in name or word in rest for word in words):
            return None
        score = 0 if name.startswith(query) else 1 if all(word in name for word in words) else 2
        return score + (3 if self.page_key else 0)


def menu_entries(menu_bar: QtWidgets.QMenuBar, skip: Callable[[QtGui.QAction], bool] = lambda _a: False
                 ) -> list[Entry]:
    """Every item of the menus of ``menu_bar`` (submenus too; separators, empty texts and ``skip``-ped items left
    out), with its menu path."""
    entries: list[Entry] = []
    seen: set[int] = set()
    # the submenus by the action that opens them — found as children, never asked of the action (QAction.menu() would
    # give Python a menu it may then delete, with its items)
    submenus = {sub.menuAction(): sub for sub in menu_bar.findChildren(QtWidgets.QMenu)}

    def walk(menu: QtWidgets.QMenu, path: list[str]) -> None:
        if id(menu) in seen:
            return
        seen.add(id(menu))
        for action in menu.actions():
            if action.isSeparator() or not action.isVisible():
                continue
            text = action.text().replace("&", "").strip()
            if not text:
                continue
            if action in submenus:
                walk(submenus[action], [*path, text])
            elif not skip(action):
                english = language.source_text(action).replace("&", "").strip().rstrip(".").rstrip("…")
                name = text.rstrip(".").rstrip("…")
                entries.append(Entry(name=name, path=PATH_SEPARATOR.join(path),
                                     text=action.statusTip() or action.toolTip(), action=action,
                                     english=english if english != name else ""))

    for top in menu_bar.actions():
        if top in submenus:
            walk(submenus[top], [top.text().replace("&", "").strip()])
    return entries


def manual_entries() -> list[Entry]:
    """The pages of the user manual (title, summary, chapter), in the manual's language (Spanish and Chinese: found by
    their English titles too)."""
    from .manual import content, translation  # (here: the manual's pages are read only when needed)

    entries: list[Entry] = []
    texts = translation.Texts()
    manual = texts.ui("User manual")

    def walk(pages, english_pages, chapter: str) -> None:
        for page, english in zip(pages, english_pages):
            entries.append(Entry(name=page.title, path=f"{manual}{PATH_SEPARATOR}{chapter or page.title}",
                                 text=page.summary, page_key=page.key,
                                 english=english.title if english.title != page.title else ""))
            walk(page.children, english.children, chapter or page.title)

    walk(translation.localized(content.CHAPTERS, texts.code), content.CHAPTERS, "")
    return entries


def search(entries: list[Entry], query: str, limit: int = MAX_RESULTS) -> list[Entry]:
    """The entries matching ``query`` (see the module), best first."""
    query = " ".join(query.lower().split())
    if not query:
        return []
    words = query.split()
    ranked = [(rank, index, entry) for index, entry in enumerate(entries)
              if (rank := entry.rank(words, query)) is not None]
    ranked.sort(key=lambda item: (item[0], item[1]))
    return [entry for _rank, _index, entry in ranked[:limit]]


def _alive(action: QtGui.QAction | None) -> bool:
    """The menu item still exists (a menu rebuilt when shown deletes its old items)."""
    try:
        return action is not None and action.text() is not None
    except RuntimeError:
        return False


GAP = 10           # between the Help menu and the box (pixels)
BOX_WIDTH = 300    # the box's width when there is room (narrower down to MIN_WIDTH, hidden below)
MIN_WIDTH = 140


class MenuBarPlacer(QtCore.QObject):
    """Places ``holder`` (the search box) in ``bar`` right after the menu of ``after`` (the Help menu) — a menu bar
    lays out only menus, so the box is placed by hand whenever the bar is resized or laid out again; narrower when the
    bar is short of room (a maximized window's buttons on the right are never covered), hidden when there is none."""

    def __init__(self, bar: QtWidgets.QMenuBar, holder: QtWidgets.QWidget, after: QtGui.QAction, parent=None):
        super().__init__(parent)
        self.bar, self.holder, self.after = bar, holder, after
        self._timer = QtCore.QTimer(self, singleShot=True, interval=0)
        self._timer.timeout.connect(self.place)
        bar.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt name)
        if event.type() in (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.Show, QtCore.QEvent.Type.LayoutRequest,
                            QtCore.QEvent.Type.ChildAdded, QtCore.QEvent.Type.ChildRemoved,
                            QtCore.QEvent.Type.FontChange, QtCore.QEvent.Type.StyleChange):
            self._timer.start()
        return False

    def place(self) -> None:
        try:
            bar = self.bar
            menu = bar.actionGeometry(self.after)
        except RuntimeError:  # (the window is closing)
            return
        if menu.isEmpty():  # (not laid out yet, or the Help menu behind the » button: no room)
            self.holder.hide()
            return
        x = menu.right() + 1 + GAP
        corner = bar.cornerWidget(QtCore.Qt.Corner.TopRightCorner)
        right = corner.geometry().left() - 4 if corner is not None and corner.isVisible() else bar.width() - 6
        width = min(BOX_WIDTH, right - x)
        if width < MIN_WIDTH:
            self.holder.hide()
            return
        height = min(self.holder.sizeHint().height(), bar.height())
        self.holder.setGeometry(x, max(0, (bar.height() - height) // 2), width, height)
        self.holder.show()
        self.holder.raise_()


class MenuSearch(QtWidgets.QLineEdit):
    """The search box (see the module).  ``open_page(key)`` opens a page of the manual; ``tell(text)`` writes in the
    status bar; ``skip(action)``: menu items left out (e.g. the list of open windows)."""

    def __init__(self, menu_bar: QtWidgets.QMenuBar, open_page: Callable[[str], object],
                 tell: Callable[[str], None], skip: Callable[[QtGui.QAction], bool] = lambda _a: False, parent=None):
        super().__init__(parent)
        self.menu_bar, self.open_page, self.tell, self.skip = menu_bar, open_page, tell, skip
        self.setPlaceholderText("Search tools and manual (Ctrl+F)")
        self.setClearButtonEnabled(True)
        self.setToolTip("Type a few letters of a tool's name or of what it does: the menu items and the pages of the "
                        "user manual that match drop down; Enter or a click runs the tool or opens the page")
        self.setMinimumWidth(MIN_WIDTH)  # (its width: set where it is placed, MenuBarPlacer)
        self._manual: list[Entry] | None = None
        self.entries: list[Entry] = []
        self.results: list[Entry] = []
        self.model = QtGui.QStandardItemModel(self)
        self.completer = QtWidgets.QCompleter(self.model, self)
        self.completer.setWidget(self)  # (not setCompleter: the box keeps what was typed while choosing)
        self.completer.setCompletionMode(QtWidgets.QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self.completer.setMaxVisibleItems(14)
        self.completer.activated[QtCore.QModelIndex].connect(self._chosen)
        popup = self.completer.popup()
        popup.setIconSize(QtCore.QSize(18, 18))
        popup.setMinimumWidth(460)
        self.textEdited.connect(self._typed)
        self.returnPressed.connect(self._enter)

    # ---------------------------------------------------------------- results
    def retranslate(self) -> None:
        """The program's language changed: the manual's pages are read again (in its language) when next searched."""
        self._manual = None

    def refresh_index(self) -> None:
        """The menu items as they are now (and the manual's pages, read once)."""
        if self._manual is None:
            try:
                self._manual = manual_entries()
            except Exception:  # (the search still finds the tools)
                self._manual = []
        self.entries = [*menu_entries(self.menu_bar, self.skip), *self._manual]

    def find(self, query: str) -> list[Entry]:
        if not self.entries:
            self.refresh_index()
        return search(self.entries, query)

    def _typed(self, text: str) -> None:
        if not text.strip():
            self.completer.popup().hide()
            self.results = []
            return
        self.refresh_index()  # (menus rebuilt meanwhile — the Window menu — : their items as they are now)
        self.results = [entry for entry in self.find(text) if entry.page_key or _alive(entry.action)]
        self.model.clear()
        style = self.style()
        book = style.standardIcon(QtWidgets.QStyle.StandardPixmap.SP_FileDialogDetailedView)
        for entry in self.results:
            if entry.page_key:
                item = QtGui.QStandardItem(book, f"{entry.name}    — {entry.path}")
            else:
                available = entry.action.isEnabled()
                label = f"{entry.name}    — {entry.path}" + ("" if available else "  (not for this window)")
                item = QtGui.QStandardItem(entry.action.icon(), label)
                if not available:
                    item.setForeground(QtGui.QBrush(QtGui.QColor(150, 150, 150)))
            item.setToolTip(entry.text)
            item.setEditable(False)
            self.model.appendRow(item)
        if not self.results:
            item = QtGui.QStandardItem(f"Nothing found for “{text.strip()}”")
            item.setEnabled(False)
            self.model.appendRow(item)
        self.completer.complete(self.rect())

    def _enter(self) -> None:
        """Enter in the box: the first result (or the one chosen in the list)."""
        popup = self.completer.popup()
        index = popup.currentIndex() if popup.isVisible() and popup.currentIndex().isValid() else self.model.index(0, 0)
        self._chosen(index)

    def _chosen(self, index: QtCore.QModelIndex) -> None:
        if not index.isValid() or index.row() >= len(self.results):
            return
        self.run(self.results[index.row()])

    def run(self, entry: Entry) -> None:
        """Run a menu item (if it is available now), or open a manual page."""
        self.completer.popup().hide()
        self.clear()
        if entry.page_key:
            self.open_page(entry.page_key)
            return
        if not _alive(entry.action):
            return
        if not entry.action.isEnabled():
            self.tell(f"{entry.name} ({entry.path}) is not available for the active window")
            return
        self.tell(f"{entry.path}{PATH_SEPARATOR}{entry.name}")
        entry.action.trigger()

    # -------------------------------------------------------------- keyboard
    def focusInEvent(self, event) -> None:  # noqa: N802 (Qt name)
        self.refresh_index()  # (the menus as they are now: e.g. the tools of the active window)
        super().focusInEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == QtCore.Qt.Key.Key_Escape:
            self.clear()
            self.completer.popup().hide()
            return
        if event.key() in (QtCore.Qt.Key.Key_Down, QtCore.Qt.Key.Key_Up) and self.results:
            if not self.completer.popup().isVisible():
                self.completer.complete(self.rect())
            return
        super().keyPressEvent(event)
