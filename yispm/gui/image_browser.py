# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Data browser sub-window.

Left: preview options + Load/Stop/Show buttons, file mask, file type, folder
tree and file list.  Right: preview tiles.

* Show  -> fills the preview area (see :func:`files_to_show`): all listed
  files if none is selected, the selected file and all the files after it if
  one is selected, only the selected files if several are.
* Load  -> asks the main window to open the selected files in the workspace.
* Stop  -> stops reading previews.
* Find  -> marks on the image previews where the spectroscopy data shown were
  measured, each on the nearest image that shows it (:meth:`.PreviewPanel.set_find`); the marks of the files
  selected in the list in magenta (user's wish).
* File Mask (user's wish): as soon as its text differs from the mask in use, the field turns yellow — not applied
  yet —; Enter applies it (the files listed filtered by it) and the field turns back.  Until then the list keeps the
  mask in use, whatever else changes (folder, file type).

Previews are drawn in background threads, only for the files around the view
(:mod:`.preview`); the Plane, Flatten, ... options apply to them and redraw
them when changed.

The folder tree and the file list scroll sideways (long folder names, hidden
columns) only when the user moves the horizontal scroll bar: clicking or
selecting items never shifts them horizontally.

*Include subfolders* (user's wish) lists the files of the folder and of all its subfolders (hidden ones left out),
each named by its path below the folder ("2026-11\\scan001.sxm"), up to :data:`SUBFOLDER_MAX_FILES` files or
:data:`SUBFOLDER_MAX_SECONDS` seconds of listing.  *Favourites* (user's wish): root folders kept between sessions — the
list jumps to one; + adds the folder shown, − removes the one chosen.

The file list only looks at file names (no file is opened while browsing), so
browsing OneDrive folders does not download cloud-only files.  It keeps one
tuple per file (:class:`FileListModel`) and sorts in Python, so folders of
hundreds of thousands of files list and sort in a moment.  It opens sorted by
date, the oldest first (the order of the measurements; :data:`DEFAULT_SORT`).
"""

from __future__ import annotations

import fnmatch
import functools
import os
import re
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from ..core.session import SESSION_EXTENSION
from ..io import file_patterns, format_patterns, registered_readers
from ..io.wsxm.session import SESSION_EXTENSION as WSXM_SESSION_EXTENSION
from . import language, portable
from .folder_model import FolderModel
from .preview import PreviewPanel

# Selected rows in blue, also when the list does not have the keyboard focus
# (e.g. after clicking "Show"); the default inactive selection is light grey.
# (the page and its texts in the palette's colours: light or dark as View ▸ Theme says)
SELECTION_STYLE = """
QTreeView { background: palette(base); color: palette(text); }
QTreeView::item:selected, QTreeView::item:selected:!active { background: #0078d7; color: white; }
QTreeView::item:hover:!selected { background: rgba(0, 120, 215, 45); }
"""


DEFAULT_SORT = (2, QtCore.Qt.SortOrder.AscendingOrder)  # the file list at first: by date, the oldest first
MASK_PENDING_STYLE = "QLineEdit { background: #fff176; color: black; }"  # File Mask typed, Enter not pressed yet
SUBFOLDER_MAX_FILES = 200_000   # Include subfolders: the listing stops after this many files...
SUBFOLDER_MAX_SECONDS = 20.0    # ...or this long (e.g. a whole drive chosen)
FAVOURITES_KEY = "browser/favourites"  # QSettings: the favourite folders, one per line
FAVOURITES_PROMPT = "Go to a favourite folder..."


def hidden_entry(entry: os.DirEntry) -> bool:
    """A hidden folder or file (a name starting with ".", or Windows' hidden attribute)."""
    if entry.name.startswith("."):
        return True
    try:
        return bool(getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0) & 0x2)
    except OSError:
        return True


# this program's sessions and .wsxm ones
SESSION_PATTERNS = [f"*{SESSION_EXTENSION}", f"*{WSXM_SESSION_EXTENSION}"]
SESSION_FORMATS = {SESSION_EXTENSION: "Session", WSXM_SESSION_EXTENSION: f"Session ({WSXM_SESSION_EXTENSION})"}


def file_type_choices() -> list[tuple[str, list[str]]]:
    """Entries of the "File Type" box: (label, file-name patterns; empty = every file) — without the file types
    ignored (File ▸ Settings ▸ File Types): only "All Files (*.*)" lists them."""
    choices = [("All Supported Files", file_patterns() + SESSION_PATTERNS), ("All Files (*.*)", [])]
    for name, patterns in format_patterns():
        choices.append((f"{name} ({';'.join(patterns)})", patterns))
    choices.append((f"Sessions ({';'.join(SESSION_PATTERNS)})", list(SESSION_PATTERNS)))
    return choices


def _type_name(label: str) -> str:
    """A File Type entry without its patterns ("Picture (*.png;*.jpg)" → "Picture")."""
    return label.rsplit(" (", 1)[0] if label.endswith(")") else label


def _type_patterns(label: str) -> list[str]:
    """The patterns of a File Type entry ("Picture (*.png;*.jpg)" → ["*.png", "*.jpg"]; none: [])."""
    if not label.endswith(")") or " (" not in label:
        return []
    return [p for p in label.rsplit(" (", 1)[1][:-1].split(";") if p]


def file_type_index(labels: list[str], label: str) -> int:
    """Where the File Type entry ``label`` (as saved) is among ``labels``: the same text, else the same format whose
    patterns changed (other file types ignored) if it still has the first of them, else the format of that first file
    type now (a format renamed: the *.3ds files of Grid spectroscopy are now Line/Grid spectroscopy), else the same
    format; -1: not there."""
    if label in labels:
        return labels.index(label)
    name, first = _type_name(label), _type_patterns(label)[:1]
    same = [k for k, other in enumerate(labels) if _type_name(other) == name]
    if same and (not first or any(first[0] in _type_patterns(labels[k]) for k in same)):
        return same[0]
    moved = [k for k, other in enumerate(labels) if first and first[0] in _type_patterns(other)
             and first[0] != "*.*"]
    return moved[0] if moved else same[0] if same else -1


def name_matcher(patterns: list[str]) -> Callable[[str], object] | None:
    """``match(lower-case name)`` for file-name patterns ("*.sxm"...), in one regular expression (the
    case ignored, as ``fnmatch`` on Windows); None without patterns."""
    if not patterns:
        return None
    return re.compile("|".join(fnmatch.translate(p.lower()) for p in patterns)).match


@functools.lru_cache(maxsize=8)
def _format_matchers(readers: tuple) -> list[tuple[str, Callable[[str], object]]]:
    """(format name, match) of the readers with file-name patterns, in the registry's order."""
    return [(reader.name, name_matcher(list(reader.patterns))) for reader in readers if reader.patterns]


def guess_format(name: str) -> str:
    """Possible format(s) of a file from its name only (no file access)."""
    lower = name.lower()
    session = SESSION_FORMATS.get(os.path.splitext(lower)[1])
    if session:
        return session
    matches = []
    for format_name, match in _format_matchers(tuple(registered_readers())):
        if format_name not in matches and match(lower):
            matches.append(format_name)
    return " / ".join(matches)


def _format_size(size: int) -> str:
    return f"{size / 1024:,.0f} KB" if size >= 1024 else f"{size} B"


def _runs(rows: list[int]) -> list[tuple[int, int]]:
    """(first, last) of each run of consecutive numbers in the sorted ``rows``."""
    runs: list[tuple[int, int]] = []
    for row in rows:
        if runs and runs[-1][1] == row - 1:
            runs[-1] = (runs[-1][0], row)
        else:
            runs.append((row, row))
    return runs


class FileListModel(QtCore.QAbstractTableModel):
    """The files of the folder listed: name, size, date and format.

    One tuple per file, sorted in Python with a key: the view asks only for the rows it draws.  (A
    ``QTreeWidget`` made an item per file, and sorting called a Python ``__lt__`` per comparison,
    whose fallback to the base class's recursed until the stack overflowed.)  The format, guessed
    from the name, is worked out for the rows drawn only, or for all when sorting by format.
    """

    HEADERS = ("File Name", "File Size", "Date & Time", "Format")
    _LAYOUT_SIGNAL = ("QList<QPersistentModelIndex>", "QAbstractItemModel::LayoutChangeHint")

    def __init__(self, parent=None):
        super().__init__(parent)
        self._folder = Path()
        self._rows: list[tuple[str, int, float]] = []  # (name, size in bytes, modification time)
        self._formats: dict[str, str] = {}             # guess_format() of the names needed so far
        self._row_of: dict[str, int] | None = None     # row of each name, made when first needed
        self._sort_by = DEFAULT_SORT  # the rows are always in this order

    # ------------------------------------------------------------ Qt model
    def rowCount(self, parent: QtCore.QModelIndex = QtCore.QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QtCore.QModelIndex = QtCore.QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.HEADERS)

    def headerData(self, section: int, orientation, role: int = QtCore.Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if role == QtCore.Qt.ItemDataRole.DisplayRole and orientation == QtCore.Qt.Orientation.Horizontal:
            return language.tr(self.HEADERS[section])  # (in the language of the windows: File ▸ Settings)
        return None

    def data(self, index: QtCore.QModelIndex, role: int = QtCore.Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        column = index.column()
        if role == QtCore.Qt.ItemDataRole.DisplayRole:
            name, size, modified = self._rows[index.row()]
            if column == 0:
                return name
            if column == 1:
                return _format_size(size)
            if column == 2:
                return datetime.fromtimestamp(modified).strftime("%d/%m/%Y %H:%M")
            return self.format_of(name)
        if role == QtCore.Qt.ItemDataRole.TextAlignmentRole and column == 1:
            return QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter
        return None

    def sort(self, column: int, order: QtCore.Qt.SortOrder = QtCore.Qt.SortOrder.AscendingOrder) -> None:
        """A click on a column header: the rows in the new order, the selection and the current file
        moved with their files."""
        if column < 0 or (column, order) == self._sort_by:  # (Qt asks twice for each header click)
            return
        self._sort_by = (column, order)
        hint = QtCore.QAbstractItemModel.LayoutChangeHint.VerticalSortHint
        self.layoutAboutToBeChanged[self._LAYOUT_SIGNAL].emit([], hint)
        keys = [self._sort_key(row) for row in self._rows]
        moved = sorted(range(len(keys)), key=keys.__getitem__, reverse=order == QtCore.Qt.SortOrder.DescendingOrder)
        self._rows = [self._rows[old] for old in moved]
        self._row_of = None
        persistent = self.persistentIndexList()
        if persistent:
            new_row = [0] * len(moved)
            for new, old in enumerate(moved):
                new_row[old] = new
            self.changePersistentIndexList(persistent, [self.index(new_row[i.row()], i.column()) for i in persistent])
        self.layoutChanged[self._LAYOUT_SIGNAL].emit([], hint)

    # ------------------------------------------------------------- files
    def set_files(self, folder: Path, rows: list[tuple[str, int, float]]) -> None:
        """List ``rows`` (name, size in bytes, modification time) of ``folder``, in the current order."""
        self.beginResetModel()
        self._folder = folder
        self._formats.clear()
        self._row_of = None
        rows.sort(key=self._sort_key, reverse=self._sort_by[1] == QtCore.Qt.SortOrder.DescendingOrder)
        self._rows = rows
        self.endResetModel()

    def _sort_key(self, row: tuple[str, int, float]):
        """By name, else by size, date or format, then name (e.g. files saved in the same second)."""
        column = self._sort_by[0]
        if column in (1, 2):  # size, date
            return row[column], row[0].lower()
        if column == 3:
            return self.format_of(row[0]), row[0].lower()
        return row[0].lower()

    def format_of(self, name: str) -> str:
        if name not in self._formats:
            self._formats[name] = guess_format(name)
        return self._formats[name]

    def name(self, row: int) -> str:
        return self._rows[row][0]

    def names(self) -> list[str]:
        """The names in the displayed order."""
        return [row[0] for row in self._rows]

    def path(self, row: int) -> Path:
        return self._folder / self._rows[row][0]

    def paths(self) -> list[Path]:
        """The files in the displayed order."""
        return [self._folder / row[0] for row in self._rows]

    def row_of(self, name: str) -> int | None:
        if self._row_of is None:
            self._row_of = {row[0]: k for k, row in enumerate(self._rows)}
        return self._row_of.get(name)


def files_to_show(listed: list[Path], selected: list[Path]) -> list[Path]:
    """Files previewed by "Show".

    No selection: all listed files.  One selected file: that file and all the
    files after it in the list.  Several selected files: only those.
    """
    if not selected:
        return list(listed)
    if len(selected) == 1:
        return listed[listed.index(selected[0]):]
    return list(selected)


class _MouseOnlyHorizontalScroll:
    """Item-view mixin: the horizontal scroll bar moves only when the user moves it.

    Qt scrolls item views sideways by itself, e.g. back to the left edge when
    an item is clicked or reached with the arrow keys; here that position is
    restored.  Dragging the scroll bar or tilting the mouse wheel still works.
    """

    def scrollTo(self, index, hint=QtWidgets.QAbstractItemView.ScrollHint.EnsureVisible):
        bar = self.horizontalScrollBar()
        position = bar.value()
        super().scrollTo(index, hint)
        bar.setValue(position)

    def keyPressEvent(self, event):
        bar = self.horizontalScrollBar()
        position = bar.value()
        super().keyPressEvent(event)
        bar.setValue(position)


class _FolderTree(_MouseOnlyHorizontalScroll, QtWidgets.QTreeView):
    pass


class _FileList(_MouseOnlyHorizontalScroll, QtWidgets.QTreeView):
    pass


class ImageBrowser(QtWidgets.QWidget):
    load_requested = QtCore.Signal(list)           # list[Path] (.vert line series are combined)
    load_separately_requested = QtCore.Signal(list)  # list[Path], one window per file
    load_line_requested = QtCore.Signal(list)      # list[Path] -> combine into a line spectroscopy
    load_gate_requested = QtCore.Signal(list)      # list[Path] -> a gate dependent STS map (one file per gate)
    heuristic_requested = QtCore.Signal(object)    # Path -> File ▸ Heuristic Open with this file
    folder_changed = QtCore.Signal(str)
    selection_changed = QtCore.Signal()            # other files selected (selected_paths())

    def __init__(self, start_folder: str | None = None, parent=None, settings: QtCore.QSettings | None = None):
        super().__init__(parent)
        self._settings = settings if settings is not None else QtCore.QSettings()  # (the favourite folders)
        self.folder: Path | None = None
        self._listed_folder: Path | None = None  # folder shown in the file list
        # The folder model loads lazily and inserts rows above the chosen folder for a while (the
        # parents' other folders): the tree follows the folder until the user scrolls or clicks it.
        self._scroll_pending = False
        self._shown_once = False
        self._centre_timer = QtCore.QTimer(self, singleShot=True, interval=0)  # one centring per burst
        self._centre_timer.timeout.connect(self._centre_tree)
        self._follow_timer = QtCore.QTimer(self, singleShot=True, interval=5000)  # stop following anyway
        self._follow_timer.timeout.connect(self._stop_following)
        self._build_ui()
        self._fill_file_types()
        self.set_folder(start_folder or str(Path.home()))

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        options = QtWidgets.QWidget()
        grid = QtWidgets.QGridLayout(options)
        grid.setContentsMargins(4, 4, 4, 4)
        grid.setVerticalSpacing(2)
        # Processing of the preview thumbnails (images and maps).
        self.chk_plane = QtWidgets.QCheckBox("Plane")
        self.chk_flatten = QtWidgets.QCheckBox("Flatten")
        self.chk_equalize = QtWidgets.QCheckBox("Equalize")
        self.chk_derivative = QtWidgets.QCheckBox("Derivative")
        self.chk_reverse = QtWidgets.QCheckBox("Reverse")
        self.chk_plane.setChecked(True)
        for chk, tip in ((self.chk_plane, "Subtract the best plane"),
                         (self.chk_flatten, "Subtract the parabola fitted to each scan line"),
                         (self.chk_equalize, "Default equalize: heights clipped to their mean ± 2.25 standard "
                                             "deviations (more contrast)"),
                         (self.chk_derivative, "Show the derivative along the scan lines"),
                         (self.chk_reverse, "Reverse the colours")):
            chk.setToolTip(f"Previews: {tip}")
            chk.toggled.connect(lambda _=False: self.preview.set_options(self.preview_options()))
        self.chk_find = QtWidgets.QCheckBox("Find")
        self.chk_find.setToolTip("Previews: where the spectra, line and grid spectroscopies shown were measured, marked\n"
                                 "on the nearest image that shows them (the image their file names, else the one\n"
                                 "measured last before them, else the first after) — a cross, a line, a box; each\n"
                                 "only once, the same place measured again once.  Data that no image shows are left out.\n"
                                 "The marks of the files selected in the list are magenta.\n"
                                 "Every file shown is read for it, in the background (OneDrive downloads the files\n"
                                 "kept online only).")
        self.chk_find.toggled.connect(lambda on: self.preview.set_find(on))
        self.btn_load = QtWidgets.QPushButton("Load")
        self.btn_stop = QtWidgets.QPushButton("Stop")
        self.btn_show = QtWidgets.QPushButton("Show")
        self.btn_load.setToolTip("Open the selected files in the workspace (Enter / double-click).\n"
                                 "Line spectra of the same line (*.L0001.VERT ...) are\n"
                                 "combined into one line spectroscopy (map + linecuts).")
        self.btn_show.setToolTip("Show previews:\n"
                                 "- nothing selected: all listed files\n"
                                 "- one file selected: that file and all the files after it\n"
                                 "- several files selected: only those files")
        self.btn_stop.setToolTip("Stop generating previews")
        grid.addWidget(self.chk_plane, 0, 0)
        grid.addWidget(self.chk_flatten, 1, 0)
        grid.addWidget(self.chk_equalize, 2, 0)
        grid.addWidget(self.chk_derivative, 0, 1)
        grid.addWidget(self.chk_reverse, 1, 1)
        grid.addWidget(self.chk_find, 2, 1)
        grid.addWidget(self.btn_load, 0, 2)
        grid.addWidget(self.btn_stop, 0, 3)
        grid.addWidget(self.btn_show, 1, 2)

        self.edit_mask = QtWidgets.QLineEdit()
        self.edit_mask.setPlaceholderText("e.g. *2026* or A26*;*.sxm")
        self.edit_mask.setToolTip("Only list files whose names match these patterns (separated by ';').\n"
                                  "Text without wildcards matches anywhere in the name.\n"
                                  "Press Enter to apply it (yellow: typed, not applied yet).")
        self._mask = ""  # the mask in use (the text of the field when Enter was pressed)
        self.combo_type = QtWidgets.QComboBox()
        form = QtWidgets.QFormLayout()
        form.setContentsMargins(0, 4, 0, 0)
        form.addRow("File Mask:", self.edit_mask)
        form.addRow("File Type:", self.combo_type)
        # Include subfolders and Favourites (user's wish): see the module's description
        self.chk_subfolders = QtWidgets.QCheckBox("Include subfolders")
        self.chk_subfolders.setToolTip("List the files of the folder and of all its subfolders too, each named by its "
                                       "path below the folder (hidden folders left out)")
        form.addRow("", self.chk_subfolders)
        self.combo_favourites = QtWidgets.QComboBox()
        self.combo_favourites.setToolTip("Your favourite folders (root folders of your data): choose one to go there")
        self.btn_add_favourite = QtWidgets.QToolButton()
        self.btn_add_favourite.setText("+")
        self.btn_add_favourite.setToolTip("Add the folder shown to the favourites")
        self.btn_remove_favourite = QtWidgets.QToolButton()
        self.btn_remove_favourite.setText("−")
        self.btn_remove_favourite.setToolTip("Remove the favourite chosen in the list (the folder itself stays)")
        favourites = QtWidgets.QHBoxLayout()
        favourites.setContentsMargins(0, 0, 0, 0)
        favourites.addWidget(self.combo_favourites, 1)
        favourites.addWidget(self.btn_add_favourite)
        favourites.addWidget(self.btn_remove_favourite)
        form.addRow("Favourites:", favourites)
        grid.addLayout(form, 3, 0, 1, 4)

        # Folder tree (directories only, read in the background; see folder_model).
        self.dir_model = FolderModel(self)
        self.tree = _FolderTree()
        self.tree.setModel(self.dir_model)
        for column in range(1, self.dir_model.columnCount()):
            self.tree.hideColumn(column)
        self.tree.setHeaderHidden(True)
        self.tree.setAnimated(False)
        # The name column grows with the longest visible folder name, so long
        # names get a horizontal scroll bar instead of being cut.
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)

        # File list.
        self.file_model = FileListModel(self)
        self.files = _FileList()
        self.files.setModel(self.file_model)
        self.files.setRootIsDecorated(False)
        self.files.setSortingEnabled(True)
        self.files.sortByColumn(*DEFAULT_SORT)
        self.files.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.files.setUniformRowHeights(True)
        self.files.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        header = self.files.header()
        header.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        for view in (self.tree, self.files):
            view.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            view.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
            view.setAutoScroll(False)  # no automatic scrolling while dragging the mouse
            view.setStyleSheet(SELECTION_STYLE)

        left_split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        left_split.addWidget(self.tree)
        left_split.addWidget(self.files)
        left_split.setSizes([200, 300])
        left = QtWidgets.QWidget()
        left_layout = QtWidgets.QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(options)
        left_layout.addWidget(left_split, 1)

        self.preview = PreviewPanel()
        self.status = QtWidgets.QLabel()
        right = QtWidgets.QWidget()
        right_layout = QtWidgets.QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.preview, 1)
        right_layout.addWidget(self.status)

        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        split.addWidget(left)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([330, 700])
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.addWidget(split)

        # Connections
        self.tree.selectionModel().currentChanged.connect(self._on_tree_changed)
        self.dir_model.directoryLoaded.connect(self._scroll_tree_to_current)
        self.dir_model.rowsInserted.connect(self._follow_folder)
        self.tree.verticalScrollBar().actionTriggered.connect(self._stop_following)  # the user scrolls
        self.tree.pressed.connect(self._stop_following)                               # or clicks a folder
        self.combo_type.currentIndexChanged.connect(self.refresh)
        self.edit_mask.textEdited.connect(lambda *_: self._show_mask_pending(self.mask_pending()))  # (yellow)
        self.edit_mask.returnPressed.connect(self.apply_mask)                                       # (Enter)
        self.chk_subfolders.toggled.connect(lambda *_: self.refresh())
        self._fill_favourites()
        self.combo_favourites.activated.connect(self._favourite_chosen)
        self.btn_add_favourite.clicked.connect(lambda: self.add_favourite())
        self.btn_remove_favourite.clicked.connect(lambda: self.remove_favourite())
        self.btn_load.clicked.connect(self.load_selected)
        self.btn_show.clicked.connect(self.show_previews)
        self.btn_stop.clicked.connect(self.preview.stop)
        self.files.doubleClicked.connect(lambda *_: self.load_selected())
        self.files.selectionModel().selectionChanged.connect(lambda *_: self._sync_tile_selection())
        self.files.selectionModel().selectionChanged.connect(lambda *_: self.selection_changed.emit())
        self.files.customContextMenuRequested.connect(self._file_context_menu)
        self.preview.tile_clicked.connect(self._on_tile_clicked)
        self.preview.tile_double_clicked.connect(lambda path: self.load_requested.emit([path]))
        self.preview.status.connect(self.status.setText)
        enter = QtGui.QShortcut(QtGui.QKeySequence("Return"), self.files)
        enter.setContext(QtCore.Qt.ShortcutContext.WidgetShortcut)
        enter.activated.connect(self.load_selected)
        refresh = QtGui.QShortcut(QtGui.QKeySequence("F5"), self)
        if portable.MAC:  # (⌘R too: a Mac's F5 needs fn)
            refresh.setKeys([QtGui.QKeySequence("F5"), QtGui.QKeySequence("Ctrl+R")])
        refresh.setContext(QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut)
        refresh.activated.connect(self.refresh_folders)
        refresh.activated.connect(self.refresh)

    def refresh_folders(self) -> None:
        """F5: the folders of the tree read again (new ones appear, removed ones go); the open folders
        stay open, the current folder, its files and previews stay (a removed folder: its parent)."""
        self.dir_model.refresh()
        if self.folder is not None and not self.folder.is_dir():
            self.set_folder(str(next((p for p in self.folder.parents if p.is_dir()), Path.home())))

    # ------------------------------------------------------------ favourites (user's wish)
    def favourites(self) -> list[str]:
        """The favourite folders, in the order added."""
        value = self._settings.value(FAVOURITES_KEY, "")
        items = value if isinstance(value, (list, tuple)) else str(value or "").split("\n")
        return [str(item) for item in items if str(item)]

    def _save_favourites(self, folders: list[str]) -> None:
        self._settings.setValue(FAVOURITES_KEY, "\n".join(folders))
        self._fill_favourites()

    def _fill_favourites(self) -> None:
        self.combo_favourites.blockSignals(True)
        self.combo_favourites.clear()
        self.combo_favourites.addItem(FAVOURITES_PROMPT, "")
        for folder in self.favourites():
            self.combo_favourites.addItem(folder, folder)
            self.combo_favourites.setItemData(self.combo_favourites.count() - 1, folder,
                                              QtCore.Qt.ItemDataRole.ToolTipRole)
        self.combo_favourites.setCurrentIndex(0)
        self.combo_favourites.blockSignals(False)
        self.btn_remove_favourite.setEnabled(self.combo_favourites.count() > 1)

    def add_favourite(self, folder: str | None = None) -> None:
        """Add ``folder`` (default: the folder shown) to the favourites."""
        folder = str(folder or self.folder or "")
        if not folder:
            return
        folders = self.favourites()
        if all(os.path.normcase(f) != os.path.normcase(folder) for f in folders):
            self._save_favourites([*folders, folder])
        self.status.setText(f"Favourite folder: {folder}")

    def remove_favourite(self, folder: str | None = None) -> None:
        """Remove ``folder`` (default: the favourite chosen in the list, else the folder shown) from the favourites."""
        folder = folder or self.combo_favourites.currentData() or str(self.folder or "")
        folders = [f for f in self.favourites() if os.path.normcase(f) != os.path.normcase(str(folder))]
        self._save_favourites(folders)

    def _favourite_chosen(self, index: int) -> None:
        folder = self.combo_favourites.itemData(index)
        if folder:
            if Path(folder).is_dir():
                self.set_folder(folder)
            else:
                self.status.setText(f"The favourite folder cannot be reached: {folder}")
        self.combo_favourites.blockSignals(True)
        self.combo_favourites.setCurrentIndex(0)
        self.combo_favourites.blockSignals(False)

    def _fill_file_types(self) -> None:
        for label, patterns in file_type_choices():
            self.combo_type.addItem(label, patterns)

    def apply_settings(self, file_type: str, filters: dict[str, bool], curves=None) -> None:
        """File ▸ Settings: the File Type, the preview filters (Plane...) and the colours of the
        spectra's curves in the previews (``curves``; None: unchanged) — the File Type entries again when other file
        types are ignored (Settings ▸ File Types), the files listed again."""
        combo = self.combo_type
        before = (combo.currentText(), combo.currentData())
        choices = file_type_choices()
        labels = [label for label, _ in choices]
        combo.blockSignals(True)
        if labels != [combo.itemText(k) for k in range(combo.count())] or any(
                patterns != combo.itemData(k) for k, (_, patterns) in enumerate(choices)):
            combo.clear()
            for label, patterns in choices:
                combo.addItem(label, patterns)
            combo.setCurrentIndex(max(file_type_index(labels, before[0]), 0))
        index = file_type_index(labels, file_type)
        if index >= 0:
            combo.setCurrentIndex(index)
        combo.blockSignals(False)
        if (combo.currentText(), combo.currentData()) != before:
            self.refresh()
        for key, box in (("plane", self.chk_plane), ("flatten", self.chk_flatten),
                         ("equalize", self.chk_equalize), ("derivative", self.chk_derivative),
                         ("reverse", self.chk_reverse)):
            box.setChecked(bool(filters.get(key, False)))
        if curves is not None:
            self.preview.set_curve_colours(curves)

    # ------------------------------------------------------------ folders
    def set_folder(self, folder: str) -> None:
        path = Path(folder)
        if not path.is_dir():
            path = Path.home()
        self._show_in_tree(path)
        self._set_folder(path)

    def _show_in_tree(self, path: Path) -> None:
        """The tree at ``path``: current, opened, kept in view while the model loads its parents."""
        self._scroll_pending = True
        self._follow_timer.start()
        index = self.dir_model.index(str(path))
        self.tree.setCurrentIndex(index)
        self.tree.scrollTo(index, QtWidgets.QAbstractItemView.ScrollHint.PositionAtCenter)
        self.tree.expand(index)

    def _scroll_tree_to_current(self, loaded_dir: str) -> None:
        """The model loads folders lazily: centre the tree when the folder or a parent is loaded."""
        if not self._scroll_pending or self.folder is None:
            return
        loaded = Path(loaded_dir)
        if loaded == self.folder or loaded in self.folder.parents:
            self._centre_timer.start()

    def _follow_folder(self, *_args) -> None:
        """Rows were inserted in the tree (the model still loading): keep the folder in view."""
        if self._scroll_pending:
            self._centre_timer.start()

    def _stop_following(self, *_args) -> None:
        self._scroll_pending = False

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._shown_once:
            # A folder the model already knows (e.g. in a second browser) is loaded before the tree
            # has its size, and scrolling it then does nothing: centre it once it is laid out.
            self._shown_once = True
            QtCore.QTimer.singleShot(0, self, self._centre_tree)  # (self as context: cancelled if it is deleted)

    def _centre_tree(self) -> None:
        if self.folder is not None:
            self.tree.scrollTo(self.dir_model.index(str(self.folder)),
                               QtWidgets.QAbstractItemView.ScrollHint.PositionAtCenter)

    def _on_tree_changed(self, current: QtCore.QModelIndex, _previous) -> None:
        if current.isValid():
            self._set_folder(Path(self.dir_model.filePath(current)))

    def _set_folder(self, path: Path) -> None:
        if path == self.folder:
            return
        self.folder = path
        self.preview.clear()
        self.refresh()
        self.folder_changed.emit(str(path))

    # --------------------------------------------------------------- File Mask (user's wish)
    def mask_pending(self) -> bool:
        """The File Mask field holds a text not applied yet (typed since the last Enter)."""
        return self.edit_mask.text().strip() != self._mask

    def _show_mask_pending(self, pending: bool) -> None:
        """Yellow while the text typed waits for Enter (dark text: readable in every theme)."""
        self.edit_mask.setStyleSheet(MASK_PENDING_STYLE if pending else "")

    def apply_mask(self) -> None:
        """Enter in File Mask: the text becomes the mask in use, the files listed are filtered by it."""
        self._mask = self.edit_mask.text().strip()
        self._show_mask_pending(False)
        self.refresh()

    # --------------------------------------------------------------- files
    def _name_filters(self) -> tuple[list[str], list[str]]:
        type_patterns = self.combo_type.currentData() or []
        mask = [m.strip().lower() for m in self._mask.split(";") if m.strip()]  # (the mask in use: applied by Enter)
        mask = [m if any(c in m for c in "*?[") else f"*{m}*" for m in mask]
        return type_patterns, mask

    def refresh(self) -> None:
        """Re-list the files of the current folder (F5 / right-click ▸ Refresh File List).

        When the folder is the same as before (e.g. new data were saved by the
        acquisition software), the selection, current file and scroll
        positions are kept and the new files are counted in the status line.
        """
        same_folder = self._listed_folder == self.folder
        model = self.file_model
        previous = set(model.names()) if same_folder else set()
        selected = {model.name(row) for row in self._selected_rows()} if same_folder else set()
        current = self.files.currentIndex()
        current = model.name(current.row()) if same_folder and current.isValid() else None
        scroll = (self.files.verticalScrollBar().value(), self.files.horizontalScrollBar().value())
        self._fill_file_list()
        self._listed_folder = self.folder
        if same_folder and self.folder is not None:
            self._select_rows(sorted(row for row in map(model.row_of, selected) if row is not None))
            row = model.row_of(current) if current is not None else None
            if row is not None:
                self.files.selectionModel().setCurrentIndex(model.index(row, 0),
                                                            QtCore.QItemSelectionModel.SelectionFlag.NoUpdate)
            self.files.doItemsLayout()  # the scroll bars' new ranges
            self.files.verticalScrollBar().setValue(scroll[0])
            self.files.horizontalScrollBar().setValue(scroll[1])
            new = len(set(model.names()) - previous)
            if previous and new:
                self.status.setText(f"{self.status.text()} ({new} new)")
        self._sync_tile_selection()

    def _fill_file_list(self) -> None:
        if self.folder is None:
            self.file_model.set_files(Path(), [])
            return
        type_patterns, mask = self._name_filters()
        of_type, in_mask = name_matcher(type_patterns), name_matcher(mask)
        rows = []
        stopped = ""
        subfolders = self.chk_subfolders.isChecked()
        pending, prefixes = [self.folder], {self.folder: ""}
        started = time.monotonic()
        if subfolders:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            while pending:
                folder = pending.pop(0)
                prefix = prefixes.pop(folder)
                try:
                    with os.scandir(folder) as entries:
                        for entry in entries:
                            try:
                                if entry.is_dir():
                                    if subfolders and not hidden_entry(entry):
                                        sub = Path(entry.path)
                                        pending.append(sub)
                                        prefixes[sub] = prefix + entry.name + os.sep
                                    continue
                                if not entry.is_file():
                                    continue
                                stat = entry.stat()
                            except OSError:
                                continue
                            lower = entry.name.lower()
                            if (of_type and not of_type(lower)) or (in_mask and not in_mask(lower)):
                                continue
                            rows.append((prefix + entry.name, stat.st_size, stat.st_mtime))
                except OSError as exc:
                    if folder == self.folder:
                        self.file_model.set_files(self.folder, [])
                        self.status.setText(f"Cannot read folder: {exc}")
                        return
                    continue  # (a subfolder that cannot be read: left out)
                if subfolders and (len(rows) >= SUBFOLDER_MAX_FILES
                                   or time.monotonic() - started > SUBFOLDER_MAX_SECONDS):
                    stopped = f" (listing stopped after {len(rows):,} files: choose a smaller folder)"
                    break
        finally:
            if subfolders:
                QtWidgets.QApplication.restoreOverrideCursor()
        self.file_model.set_files(self.folder, rows)
        for column in range(self.file_model.columnCount()):  # full names; scroll sideways for the rest
            self.files.resizeColumnToContents(column)
        where = f"{self.folder} and its subfolders" if subfolders else str(self.folder)
        self.status.setText(f"{len(rows)} file(s) in {where}{stopped}")

    def _name_of(self, path: Path) -> str | None:
        """The name a file has in the list: its name, or (Include subfolders) its path below the folder; None: not
        a file of the folder listed."""
        if self.folder is None:
            return None
        path = Path(path)
        if path.parent == self.folder:
            return path.name
        if not self.chk_subfolders.isChecked():
            return None
        try:
            return str(path.relative_to(self.folder))
        except ValueError:
            return None

    def _selected_rows(self) -> list[int]:
        rows: set[int] = set()
        for selected in self.files.selectionModel().selection():
            rows.update(range(selected.top(), selected.bottom() + 1))
        return sorted(rows)

    def _select_rows(self, rows: list[int]) -> None:
        """Select these rows (sorted) instead of the selected ones, in as few ranges as possible."""
        model, selection = self.file_model, QtCore.QItemSelection()
        for first, last in _runs(rows):
            selection.select(model.index(first, 0), model.index(last, model.columnCount() - 1))
        flags = QtCore.QItemSelectionModel.SelectionFlag
        self.files.selectionModel().select(selection, flags.ClearAndSelect | flags.Rows)

    def selected_paths(self) -> list[Path]:
        """Selected files in list order (top to bottom as displayed)."""
        return [self.file_model.path(row) for row in self._selected_rows()]

    def select_paths(self, paths: list[Path]) -> None:
        """Select these files of the list instead of the selected ones (files of other folders: left out)."""
        rows = [self.file_model.row_of(name) for name in map(self._name_of, paths) if name is not None]
        self._select_rows(sorted(row for row in rows if row is not None))
        self._sync_tile_selection()

    def listed_paths(self) -> list[Path]:
        """All listed files in the displayed order (sorted by name, size, date or format)."""
        return self.file_model.paths()

    def load_selected(self) -> None:
        paths = self.selected_paths()
        if paths:
            self.load_requested.emit(paths)

    def show_previews(self) -> None:
        """The "Show" button: see :func:`files_to_show`."""
        self._show(files_to_show(self.listed_paths(), self.selected_paths()))

    def show_from_selected(self) -> None:
        """Preview the first selected file and every file after it in the list."""
        listed, selected = self.listed_paths(), self.selected_paths()
        self._show(files_to_show(listed, selected[:1]))

    def show_selected_previews(self) -> None:
        """Preview only the selected files."""
        self._show(self.selected_paths())

    def _show(self, paths: list[Path]) -> None:
        self.preview.show_files(paths, self.preview_options(), self._describe)
        self._sync_tile_selection()

    def _describe(self, path: Path) -> str:
        """A preview's text until its file is read: the format guessed from the name (as listed)."""
        return self.file_model.format_of(path.name) or "unknown format"

    def set_preview_size(self, size: int) -> None:
        """Thumbnail size in pixels (tool bar: Small / Medium / Large / Extra large)."""
        self.preview.set_thumbnail_size(size)

    def preview_options(self) -> dict[str, bool]:
        """Processing applied to the preview thumbnails."""
        return {"plane": self.chk_plane.isChecked(), "flatten": self.chk_flatten.isChecked(),
                "equalize": self.chk_equalize.isChecked(), "derivative": self.chk_derivative.isChecked(),
                "reverse": self.chk_reverse.isChecked()}

    # ---------------------------------------------------- selection syncing
    def _sync_tile_selection(self) -> None:
        self.preview.set_selected(self._is_selected)

    def _is_selected(self, path: Path) -> bool:
        name = self._name_of(path)
        row = self.file_model.row_of(name) if name is not None else None
        return row is not None and self.files.selectionModel().isRowSelected(row)

    def _on_tile_clicked(self, path: Path, modifiers) -> None:
        additive = bool(modifiers & QtCore.Qt.KeyboardModifier.ControlModifier)
        name = self._name_of(path)
        row = self.file_model.row_of(name) if name is not None else None
        if row is None:
            if not additive:
                self.files.clearSelection()
            return
        index, flags = self.file_model.index(row, 0), QtCore.QItemSelectionModel.SelectionFlag
        selection = self.files.selectionModel()
        selection.select(index, (flags.Toggle if additive else flags.ClearAndSelect) | flags.Rows)
        selection.setCurrentIndex(index, flags.NoUpdate)  # (Shift+click in the list goes on from it)
        self.files.scrollTo(index)

    def _file_context_menu(self, pos: QtCore.QPoint) -> None:
        menu = self.file_menu()
        menu.exec(self.files.viewport().mapToGlobal(pos))
        menu.deleteLater()

    def file_menu(self) -> QtWidgets.QMenu:
        """Right-click menu of the file list (actions for the selected files + refresh)."""
        paths = self.selected_paths()
        menu = QtWidgets.QMenu(self)
        menu.setToolTipsVisible(True)
        load = menu.addAction("Load", lambda: self.load_requested.emit(paths))
        load.setToolTip("Line spectroscopy files (*.L0001.VERT ...) of the same line\n"
                        "are combined into one line spectroscopy")
        load.setEnabled(bool(paths))
        separate = menu.addAction("Load as separate spectra", lambda: self.load_separately_requested.emit(paths))
        separate.setEnabled(len(paths) > 1)
        action = menu.addAction("Load as line spectroscopy",
                                lambda: self.load_line_requested.emit(paths))
        action.setEnabled(len(paths) > 1)
        action.setToolTip("Combine single spectra (e.g. .dat files) into one line")
        gate = menu.addAction("Load as gate dependent STS...", lambda: self.load_gate_requested.emit(paths))
        gate.setEnabled(bool(paths))
        gate.setToolTip("Spectra measured at several gate voltages (one file each): their map against bias and gate\n"
                        "(Advanced process ▸ Gate dependent STS analysis)")
        heuristic = menu.addAction("Heuristic Open...", lambda: self.heuristic_requested.emit(paths[0]))
        heuristic.setToolTip("Open the file by describing its layout (any binary or text file)")
        heuristic.setEnabled(len(paths) == 1)
        menu.addSeparator()
        for text, slot in (("Show previews from here to the end", self.show_from_selected),
                           ("Show previews of the selected files only", self.show_selected_previews)):
            menu.addAction(text, slot).setEnabled(bool(paths))
        menu.addSeparator()
        refresh = menu.addAction("Refresh File List", self.refresh)
        refresh.setShortcut(QtGui.QKeySequence("Ctrl+R" if portable.MAC else "F5"))  # shown in the menu; the
        # keys themselves are set in _build_ui
        refresh.setShortcutVisibleInContextMenu(True)
        refresh.setToolTip("List the files of this folder again, e.g. to see newly acquired data")
        return menu
