# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Preview area of the data browser: one tile per file.

Only what is around the view is drawn and read, so a folder of a million files shows as quickly as
one of ten.  The area keeps no widget per file: it paints the tiles in view.  It reads the files
around the view only: the tiles in view first, then the next ``AHEAD_SCREENS`` screens in the
direction of scrolling, then ``BEHIND_SCREENS`` behind.  While the view is scrolled the files are
read once it pauses (``SETTLE_MS``), not every file flown past.  The thumbnails are drawn in worker
threads by :func:`.thumbnails.render_thumbnail`, at most ``MAX_JOBS`` files at a time, and kept (up
to ``CACHE_BYTES``; those around the view always), so scrolling back shows them at once.  They are also kept on disk
(:mod:`.preview_cache`, Settings ▸ Preview Cache — user's wish): a folder seen before shows at once,
also after a restart, and the background scanner may have drawn them already.
:meth:`PreviewPanel.stop` stops reading files until Show (or a change of the options or the size).

The thumbnail size (tool bar: Small / Medium / Large / Extra large) is set with
:meth:`PreviewPanel.set_thumbnail_size`: the shown thumbnails are first rescaled (immediate
feedback), then redrawn at the new size in the background.

Find (:meth:`PreviewPanel.set_find`) reads every file shown, in the background (``FIND_JOBS`` at
a time, beside the previews), and marks on the image tiles where the spectra, lines and grids
among them were measured, each on the nearest image that shows it
(:func:`~yispm.processing.localize.find_on_images`): a cross, a line, a box — in magenta, over the others, for the
files selected in the list (user's wish).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from ..io import load_file
from ..processing.localize import Mark, Site, find_on_images, site_of
from . import preview_cache, representation
from .colormaps import lookup_table
from .garbage import collect_in_gui_thread
from .preview_cache import render_and_keep
from .thumbnails import THUMB_SIZE, Thumbnail, curve_colours

TILE_PADDING = 24  # tile width = thumbnail size + this (room for the file name)
SPACING = 8        # between the tiles and around them
MARGIN = 4         # inside a tile, around the thumbnail and its text
LINE_GAP = 2       # above each line of text under the thumbnail
MAX_JOBS = max(1, min(3, QtCore.QThread.idealThreadCount() - 1))  # files read at the same time
AHEAD_SCREENS = 2  # the files this many screens ahead in the scrolling direction are read too
BEHIND_SCREENS = 1  # and those this many screens behind
SETTLE_MS = 40     # scrolling: the files in view are read once it pauses this long
CACHE_BYTES = 256 * 2 ** 20  # thumbnails kept for scrolling back
MAX_SCROLL = 2 ** 31 - 1     # a scroll bar's range is an int
FIND_JOBS = 2                # Find: files read at the same time (beside the previews)
FIND_UPDATE_MS = 1000        # Find: the marks are worked out again at most this often while the files are read
FIND_NAMES = 8               # Find: files named in the tooltip of an image (then "and N more")

THUMB_BACKGROUND, THUMB_BORDER = QtGui.QColor("#d9d9d9"), QtGui.QColor("#b0b0b0")
MESSAGE_COLOR, INFO_COLOR = QtGui.QColor("#777777"), QtGui.QColor("#555555")
SELECTED_BACKGROUND, SELECTED_BORDER = QtGui.QColor("#cce4ff"), QtGui.QColor("#0078d7")
# the same on a dark page (View ▸ Theme: Dark, or Auto with a dark system)
DARK_COLOURS = {"thumb": (QtGui.QColor("#3a3a3a"), QtGui.QColor("#5a5a5a")), "message": QtGui.QColor("#a0a0a0"),
                "info": QtGui.QColor("#b4b4b4"), "selected": (QtGui.QColor("#1f3a5c"), QtGui.QColor("#4ea1ff"))}
MARK_COLOUR, MARK_HALO = QtGui.QColor(0, 230, 255), QtGui.QColor(0, 0, 0)  # as Localize acquisition's marks
MARK_SELECTED = QtGui.QColor(255, 0, 220)  # Find: the marks of the files selected in the list (user's wish)


@dataclass(slots=True, eq=False)
class TilePreview:
    """A file's preview as read so far (kept while it is in the cache)."""
    description: str  # short description shown under the thumbnail
    tooltip: str
    bias: str = ""    # sample bias of an image, e.g. "0.8 V", on a line of its own ("": none)
    pixmap: QtGui.QPixmap | None = None
    rendered_size: int = 0  # size the thumbnail was drawn at (0: none)
    rendered_options: dict | None = None
    rendered_curves: tuple | None = None  # the colours of a spectrum's curves it was drawn with
    failed: bool = False    # the file could not be previewed

    def memory(self) -> int:
        """Bytes taken by the thumbnail."""
        return 0 if self.pixmap is None else self.pixmap.width() * self.pixmap.height() * self.pixmap.depth() // 8


class _JobSignals(QtCore.QObject):
    finished = QtCore.Signal(int, object, int, object, object, object)  # (generation, path, size, options, curves,
    #                                                                      Thumbnail or error)


class _ThumbnailJob(QtCore.QRunnable):
    """Reads one file and draws its thumbnail (runs in a worker thread)."""

    def __init__(self, generation: int, path: Path, options: dict, lut, size: int, signals: _JobSignals,
                 curves=None):
        super().__init__()
        self.generation, self.path, self.options, self.lut = generation, path, options, lut
        self.size, self.signals, self.curves = size, signals, curve_colours(curves)

    def run(self):
        # kept on disk (Settings ▸ Preview Cache, user's wish): found there, else drawn and kept;
        # an unreadable or unsupported file: its message, reported on its tile
        result = render_and_keep(self.path, self.options, self.lut, self.size, preview_cache.active(), self.curves)
        try:
            self.signals.finished.emit(self.generation, self.path, self.size, self.options, self.curves, result)
        except RuntimeError:  # the browser was closed in the meantime
            pass


class _SiteSignals(QtCore.QObject):
    finished = QtCore.Signal(int, object, object)  # (generation, path, Site or None)


class _SiteJob(QtCore.QRunnable):
    """Reads one file for Find: its frame (an image) or where it was measured (runs in a worker thread)."""

    def __init__(self, generation: int, path: Path, signals: _SiteSignals):
        super().__init__()
        self.generation, self.path, self.signals = generation, path, signals

    def run(self):
        try:
            site = site_of(load_file(self.path)[0], self.path.name, os.stat(self.path).st_mtime)
        except Exception:  # not data (a session, a picture...), unreadable: left out
            site = None
        try:
            self.signals.finished.emit(self.generation, self.path, site)
        except RuntimeError:  # the browser was closed in the meantime
            pass


class PreviewPanel(QtWidgets.QAbstractScrollArea):
    """Scrollable grid of preview tiles, drawn and read around the view only (see the module)."""

    tile_clicked = QtCore.Signal(object, object)  # (path, QtCore.Qt.KeyboardModifiers)
    tile_double_clicked = QtCore.Signal(object)
    status = QtCore.Signal(str)  # progress text for the status line

    def __init__(self, parent=None):
        super().__init__(parent)
        collect_in_gui_thread()  # its worker threads run Python: no garbage collection there (see .garbage)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)  # the rows wrap
        self._paths: list[Path] = []
        self._describe: Callable[[Path], str] = lambda _path: ""
        self._previews: dict[Path, TilePreview] = {}  # the least recently drawn first
        self._memory = 0                              # bytes of their thumbnails
        self._is_selected: Callable[[Path], bool] = lambda _path: False
        self._small_font = QtGui.QFont(self.font())
        self._small_font.setPointSize(8)
        self._anchor = 0        # the first tile in view (kept in view when the width or size changes)
        self._scrolled_to = 0   # the scroll bar's last value
        self._backwards = False  # scrolled up last: the files above are read ahead

        # Thumbnails
        self._options: dict[str, bool] = {}
        self._size = THUMB_SIZE
        self._lut = lookup_table(representation.current().palette_name())  # the palette of new windows
        self._curves = representation.current().preview_curves()  # a spectrum's curves (user's wish)
        self._generation = 0    # results of older generations (tiles shown before) are ignored
        self._running: set[Path] = set()
        self._stopped = False
        self._pool = QtCore.QThreadPool(self)
        self._pool.setMaxThreadCount(MAX_JOBS)
        self._signals = _JobSignals(self)
        self._signals.finished.connect(self._on_thumbnail)
        self._settle = QtCore.QTimer(self, singleShot=True, interval=SETTLE_MS)
        self._settle.timeout.connect(self._pump)
        self.verticalScrollBar().valueChanged.connect(self._on_scrolled)

        # Find
        self._find = False
        self._sites: dict[Path, Site | None] = {}  # the files read for it (None: not an image nor located data)
        self._find_next = 0                         # the next file of the list to read
        self._find_running = 0
        self._marks: dict[Path, list[Mark]] = {}    # image -> the data found on it
        self._found_from: list[Path] = []           # the files the marks were found among (Mark.sources: indices)
        self._find_pool = QtCore.QThreadPool(self)
        self._find_pool.setMaxThreadCount(FIND_JOBS)
        self._site_signals = _SiteSignals(self)
        self._site_signals.finished.connect(self._on_site)
        self._find_timer = QtCore.QTimer(self, singleShot=True, interval=FIND_UPDATE_MS)
        self._find_timer.timeout.connect(self._update_marks)
        self._update_scroll_range()

    # ------------------------------------------------------------ public
    def show_files(self, paths: Sequence[Path], options: dict[str, bool],
                   describe: Callable[[Path], str] | None = None) -> None:
        """Replace the tiles by one per file; ``describe(path)``: its text until it is read (e.g. the
        format guessed from the name)."""
        self.clear()
        self._paths = list(paths)
        self._describe = describe or (lambda _path: "")
        self._options = dict(options)
        self._lut = lookup_table(representation.current().palette_name())  # (it may have been changed)
        self._curves = representation.current().preview_curves()
        self._update_scroll_range(keep=0)
        self._pump()

    def set_find(self, on: bool) -> None:
        """Find: mark on the images shown where the spectra, lines and grids shown were measured, each on the nearest
        image that shows it (every file shown is read for it, in the background; see the module)."""
        if on == self._find:
            return
        self._find = on
        if on:
            self._stopped = False
            self._update_marks()  # (the files read before, if any)
            self._pump()
        else:
            self._find_timer.stop()
            self._marks, self._found_from = {}, []
            self.viewport().update()
            self._emit_status()

    def marks(self, path: Path) -> list[Mark]:
        """The data Find placed on the image ``path`` so far."""
        return self._marks.get(path, [])

    def mark_selected(self, mark: Mark) -> bool:
        """One of the files of a Find mark is selected (:meth:`set_selected`): the mark is drawn in
        :data:`MARK_SELECTED` (user's wish)."""
        return any(self._is_selected(self._found_from[k]) for k in mark.sources)

    def set_options(self, options: dict[str, bool]) -> None:
        """Change the thumbnail processing; the thumbnails are redrawn as they are needed."""
        if options == self._options:
            return
        self._options = dict(options)
        self._stopped = False
        self._pump()

    @property
    def curve_colours(self) -> tuple:
        """The colours of a spectrum's curves in the previews: (the curve — forward —, the backward sweep)."""
        return self._curves

    def set_curve_colours(self, curves) -> None:
        """Settings ▸ Curves of the previews (user's wish): the previews drawn in other colours are
        drawn again as they are needed."""
        curves = curve_colours(curves)
        if curves == self._curves:
            return
        self._curves = curves
        self._stopped = False
        self._pump()

    @property
    def thumbnail_size(self) -> int:
        return self._size

    def set_thumbnail_size(self, size: int) -> None:
        """Change the preview size: tiles are rescaled at once, then redrawn at ``size``."""
        if size == self._size:
            return
        anchor = self._anchor
        self._size = size
        self._update_scroll_range(keep=anchor)
        self._stopped = False
        self.viewport().update()
        self._pump()

    def tile_size(self) -> QtCore.QSize:
        """A tile: the thumbnail, then the file name, the description and the bias of an image."""
        text = QtGui.QFontMetrics(self.font()).height() + 2 * QtGui.QFontMetrics(self._small_font).height()
        return QtCore.QSize(self._size + TILE_PADDING, 2 * MARGIN + self._size + 3 * LINE_GAP + text)

    def stop(self) -> None:
        """Stop reading files, for the previews and for Find (those being read still finish), until Show, new
        options, a new size or Find again."""
        self._stopped = True
        self.viewport().update()
        self._emit_status()

    def clear(self) -> None:
        self._generation += 1
        self._pool.clear()  # jobs not started yet; running ones finish and are ignored
        self._find_pool.clear()
        self._running.clear()
        self._paths = []
        self._previews.clear()
        self._memory = 0
        self._sites.clear()
        self._marks, self._found_from = {}, []
        self._find_next = self._find_running = 0
        self._find_timer.stop()
        self._stopped = False
        self._update_scroll_range(keep=0)
        self.viewport().update()

    def set_selected(self, is_selected: Callable[[Path], bool]) -> None:
        """The tiles highlighted, and the Find marks of their files (:meth:`mark_selected`): ``is_selected(path)``,
        asked for the tiles and marks in view only (a selection of 100 000 files is not copied at each click)."""
        self._is_selected = is_selected
        self.viewport().update()

    def tile(self, path: Path) -> TilePreview | None:
        """The preview of ``path`` as read so far (None: not read yet, or no longer kept)."""
        return self._previews.get(path)

    # ---------------------------------------------------------- geometry
    def _columns(self) -> int:
        return max(1, (self.viewport().width() - SPACING) // (self._size + TILE_PADDING + SPACING))

    def _row_count(self) -> int:
        return -(-len(self._paths) // self._columns())

    def _update_scroll_range(self, keep: int | None = None) -> None:
        """The scroll bar for the tiles at this width and size; ``keep``: the tile to bring to the top."""
        pitch, height = self.tile_size().height() + SPACING, self.viewport().height()
        bar = self.verticalScrollBar()
        bar.setRange(0, min(MAX_SCROLL, max(0, SPACING + self._row_count() * pitch - height)))
        bar.setPageStep(max(1, height))
        bar.setSingleStep(max(1, pitch // 3))  # a notch of the mouse wheel (3 steps): a row
        if keep is not None:
            bar.setValue(keep // self._columns() * pitch)

    def _tile_rect(self, index: int) -> QtCore.QRect:
        """Where tile ``index`` is drawn in the viewport."""
        size = self.tile_size()
        row, column = divmod(index, self._columns())
        return QtCore.QRect(SPACING + column * (size.width() + SPACING),
                            SPACING + row * (size.height() + SPACING) - self.verticalScrollBar().value(),
                            size.width(), size.height())

    def _index_at(self, pos: QtCore.QPoint) -> int | None:
        """The tile at ``pos`` in the viewport (None: none, e.g. between two tiles)."""
        size = self.tile_size()
        x, y = pos.x() - SPACING, pos.y() + self.verticalScrollBar().value() - SPACING
        if x < 0 or y < 0:
            return None
        column, dx = divmod(x, size.width() + SPACING)
        row, dy = divmod(y, size.height() + SPACING)
        index = row * self._columns() + column
        if column >= self._columns() or dx >= size.width() or dy >= size.height() or index >= len(self._paths):
            return None
        return index

    def _visible_rows(self) -> range:
        """The rows in view (at least the top one, even when the area is not shown yet)."""
        pitch, top = self.tile_size().height() + SPACING, self.verticalScrollBar().value()
        first = max(0, (top - SPACING) // pitch)
        last = max(first, (top + self.viewport().height() - SPACING - 1) // pitch)
        return range(first, min(last + 1, self._row_count()))

    def _visible_indices(self) -> range:
        rows, columns = self._visible_rows(), self._columns()
        return range(rows.start * columns, min(len(self._paths), rows.stop * columns))

    def _wanted(self) -> list[int]:
        """The tiles to preview, most wanted first: those in view, then the next screens in the direction
        of scrolling, then the screens behind (nearest first)."""
        rows = self._visible_rows()
        screen = len(rows)
        down_screens, up_screens = (BEHIND_SCREENS, AHEAD_SCREENS) if self._backwards else (AHEAD_SCREENS, BEHIND_SCREENS)
        down = range(rows.stop, rows.stop + down_screens * screen)
        up = range(rows.start - 1, max(-1, rows.start - 1 - up_screens * screen), -1)
        order = [*rows, *up, *down] if self._backwards else [*rows, *down, *up]
        columns, count = self._columns(), len(self._paths)
        return [index for row in order for index in range(row * columns, min(count, (row + 1) * columns))]

    # ------------------------------------------------------------ events
    def resizeEvent(self, event):  # noqa: N802 (Qt)
        anchor = self._anchor
        super().resizeEvent(event)
        self._update_scroll_range(keep=anchor)  # the same tiles in view, in more or fewer columns
        self._settle.start()

    def _on_scrolled(self, value: int) -> None:
        self._backwards = value < self._scrolled_to
        self._scrolled_to = value
        self._anchor = self._visible_indices().start
        self._settle.start()

    def scrollContentsBy(self, dx: int, dy: int) -> None:  # noqa: N802 (Qt)
        self.viewport().scroll(dx, dy)  # the tiles still in view moved, only the strip uncovered drawn

    def paintEvent(self, event):  # noqa: N802 (Qt)
        painter = QtGui.QPainter(self.viewport())
        page = self.palette().color(QtGui.QPalette.ColorRole.Base)  # (white, or dark with a dark theme)
        self._dark = page.lightnessF() < 0.5
        painter.fillRect(event.rect(), page)
        info = DARK_COLOURS["info"] if self._dark else INFO_COLOR
        lines = ((self.font(), QtGui.QFontMetrics(self.font()), self.palette().color(QtGui.QPalette.ColorRole.Text),
                  QtCore.Qt.TextElideMode.ElideMiddle),
                 (self._small_font, QtGui.QFontMetrics(self._small_font), info, QtCore.Qt.TextElideMode.ElideRight),
                 (self._small_font, QtGui.QFontMetrics(self._small_font), info, QtCore.Qt.TextElideMode.ElideNone))
        for index in self._visible_indices():
            rect = self._tile_rect(index)
            if rect.intersects(event.rect()):
                self._draw_tile(painter, rect, self._paths[index], lines)
        painter.end()

    def _draw_tile(self, painter: QtGui.QPainter, rect: QtCore.QRect, path: Path, lines) -> None:
        """A tile: the thumbnail (or a message), then the file name, the
        description and the bias of an image; ``lines``: (font, metrics, colour, elision) of these three."""
        preview = self._previews.get(path)
        if preview is not None:
            self._previews[path] = self._previews.pop(path)  # drawn now: kept longest
        dark = getattr(self, "_dark", False)
        if self._is_selected(path):
            background, border = DARK_COLOURS["selected"] if dark else (SELECTED_BACKGROUND, SELECTED_BORDER)
            painter.fillRect(rect, background)
            painter.setPen(border)
            painter.drawRect(rect.adjusted(0, 0, -1, -1))
        box = QtCore.QRect(rect.x() + (rect.width() - self._size) // 2, rect.y() + MARGIN, self._size, self._size)
        thumb, thumb_border = DARK_COLOURS["thumb"] if dark else (THUMB_BACKGROUND, THUMB_BORDER)
        painter.fillRect(box, thumb)
        painter.setPen(thumb_border)
        painter.drawRect(box.adjusted(0, 0, -1, -1))
        if preview is not None and preview.pixmap is not None:
            pixmap, factor = preview.pixmap, self._size / preview.rendered_size  # rescaled until redrawn
            target = QtCore.QRect(0, 0, max(1, round(pixmap.width() * factor)), max(1, round(pixmap.height() * factor)))
            target.moveCenter(box.center())
            painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, factor < 1)  # small: sharp pixels
            painter.drawPixmap(target, pixmap)
            if path in self._marks:
                self._draw_marks(painter, target, self._marks[path])
        else:
            painter.setFont(self._small_font)
            painter.setPen(DARK_COLOURS["message"] if dark else MESSAGE_COLOR)
            painter.drawText(box.adjusted(2, 2, -2, -2),
                             QtCore.Qt.AlignmentFlag.AlignCenter | QtCore.Qt.TextFlag.TextWordWrap,
                             self._message(path, preview))
        width, y = rect.width() - 2 * MARGIN, box.bottom() + 1
        texts = (path.name, preview.description if preview is not None else self._describe(path),
                 preview.bias if preview is not None else "")
        for text, (font, metrics, colour, elide) in zip(texts, lines):
            y += LINE_GAP
            if text:
                painter.setFont(font)
                painter.setPen(colour)
                painter.drawText(QtCore.QRect(rect.x() + MARGIN, y, width, metrics.height()),
                                 QtCore.Qt.AlignmentFlag.AlignHCenter | QtCore.Qt.AlignmentFlag.AlignVCenter,
                                 metrics.elidedText(text, elide, width))
            y += metrics.height()

    def _draw_marks(self, painter: QtGui.QPainter, target: QtCore.QRect, marks: list[Mark]) -> None:
        """Find's marks on the thumbnail drawn in ``target``, as Localize acquisition draws them: a cross where
        curves were measured, the line of a line spectroscopy, the box of a grid; those of the files selected in
        :data:`MARK_SELECTED`, over the others (user's wish)."""
        def at(fx: float, fy: float) -> QtCore.QPointF:
            return QtCore.QPointF(target.x() + fx * target.width(), target.y() + (1 - fy) * target.height())

        arm = max(3.0, self._size / 32)
        chosen = [self.mark_selected(mark) for mark in marks]
        painter.save()
        painter.setClipRect(target)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        for selected, mark_colour in ((False, MARK_COLOUR), (True, MARK_SELECTED)):
            group = [mark for mark, on in zip(marks, chosen) if on == selected]
            for colour, width in ((MARK_HALO, 3.0), (mark_colour, 1.4)):
                painter.setPen(QtGui.QPen(colour, width))
                for mark in group:
                    points = [at(*place) for place in mark.places]
                    if mark.kind == "points":
                        for p in points:
                            painter.drawLine(p - QtCore.QPointF(arm, 0), p + QtCore.QPointF(arm, 0))
                            painter.drawLine(p - QtCore.QPointF(0, arm), p + QtCore.QPointF(0, arm))
                    elif mark.kind == "line":
                        painter.drawLine(points[0], points[1])
                    else:
                        painter.drawPolygon(QtGui.QPolygonF(points))
        painter.restore()

    def _message(self, path: Path, preview: TilePreview | None) -> str:
        """Text shown instead of a thumbnail."""
        if preview is not None and preview.failed:
            return "no preview"
        if path in self._running:
            return "loading..."
        return "stopped" if self._stopped else "waiting..."

    def viewportEvent(self, event):  # noqa: N802 (Qt)
        if event.type() == QtCore.QEvent.Type.ToolTip:
            index = self._index_at(event.pos())
            if index is None:
                QtWidgets.QToolTip.hideText()
                event.ignore()
            else:
                path = self._paths[index]
                preview = self._previews.get(path)
                text = preview.tooltip if preview is not None else f"{path.name}\n{self._describe(path)}"
                names = [name for mark in self._marks.get(path, []) for name in mark.names]
                if names:  # Find
                    text += f"\nMeasured on this image ({len(names)}):\n  " + "\n  ".join(names[:FIND_NAMES])
                    text += f"\n  and {len(names) - FIND_NAMES} more" if len(names) > FIND_NAMES else ""
                QtWidgets.QToolTip.showText(event.globalPos(), text, self.viewport(), self._tile_rect(index))
            return True
        return super().viewportEvent(event)

    def mousePressEvent(self, event):  # noqa: N802 (Qt)
        index = self._index_at(event.position().toPoint())
        if index is not None:
            self.tile_clicked.emit(self._paths[index], event.modifiers())
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):  # noqa: N802 (Qt)
        index = self._index_at(event.position().toPoint())
        if index is not None:
            self.tile_double_clicked.emit(self._paths[index])
        super().mouseDoubleClickEvent(event)

    # -------------------------------------------------------- thumbnails
    def _needs_reading(self, path: Path) -> bool:
        """No thumbnail yet, or one drawn at another size or with other options (a file that could
        not be previewed is not read again)."""
        preview = self._previews.get(path)
        if preview is None:
            return True
        return not preview.failed and (preview.rendered_size != self._size or preview.rendered_options != self._options
                                       or preview.rendered_curves != self._curves)

    def _pump(self) -> None:
        """Start reading the files wanted next (see :meth:`_wanted`), at most ``MAX_JOBS`` at a time."""
        self._pump_find()
        started = False
        if not self._stopped:
            for index in self._wanted():
                if len(self._running) >= MAX_JOBS:
                    break
                path = self._paths[index]
                if path not in self._running and self._needs_reading(path):
                    self._running.add(path)
                    self._pool.start(_ThumbnailJob(self._generation, path, dict(self._options), self._lut,
                                                   self._size, self._signals, self._curves))
                    started = True
        if started:
            self.viewport().update()  # "loading..."
        self._emit_status()

    def _on_thumbnail(self, generation: int, path: Path, size: int, options: dict, curves: tuple, result) -> None:
        if generation != self._generation:
            return
        self._running.discard(path)
        if isinstance(result, Thumbnail):
            preview = TilePreview(result.text, result.tooltip, result.bias, QtGui.QPixmap.fromImage(result.image),
                                  size, options, curves)
        else:
            preview = TilePreview(self._describe(path), f"{path.name}\n{result}", failed=True)
        self._keep(path, preview)
        self.viewport().update()
        self._pump()

    def _keep(self, path: Path, preview: TilePreview) -> None:
        """Store a preview; beyond ``CACHE_BYTES`` the thumbnails drawn longest ago are forgotten (not
        those around the view)."""
        old = self._previews.pop(path, None)
        self._memory += preview.memory() - (old.memory() if old is not None else 0)
        self._previews[path] = preview
        if self._memory <= CACHE_BYTES:
            return
        wanted = {self._paths[index] for index in self._wanted()}
        for other in list(self._previews):
            if self._memory <= CACHE_BYTES:
                break
            if other not in wanted and self._previews[other].pixmap is not None:
                self._memory -= self._previews.pop(other).memory()

    # -------------------------------------------------------------- Find
    def _pump_find(self) -> None:
        """Start reading the next files of the list for Find, ``FIND_JOBS`` at a time."""
        while self._find and not self._stopped and self._find_running < FIND_JOBS and self._find_next < len(self._paths):
            path = self._paths[self._find_next]
            self._find_next += 1
            if path not in self._sites:
                self._find_running += 1
                self._find_pool.start(_SiteJob(self._generation, path, self._site_signals))

    def _on_site(self, generation: int, path: Path, site: Site | None) -> None:
        if generation != self._generation:
            return
        self._find_running -= 1
        self._sites[path] = site
        if self._find_running == 0 and self._find_next >= len(self._paths):  # every file read
            self._find_timer.stop()
            self._update_marks()
        elif self._find and not self._find_timer.isActive():
            self._find_timer.start()  # (the marks of the files read so far, now and then)
        self._pump_find()
        self._emit_status()

    def _update_marks(self) -> None:
        if not self._find:
            return
        paths = [path for path in self._paths if path in self._sites]
        found = find_on_images([self._sites[path] for path in paths])
        self._marks = {paths[index]: marks for index, marks in found.items()}
        self._found_from = paths
        self.viewport().update()
        self._emit_status()

    def _emit_status(self) -> None:
        if not self._paths:
            return
        text = f"Showing {len(self._paths)} file(s)"
        visible = self._visible_indices()
        if visible:
            ready = sum(not self._needs_reading(self._paths[index]) for index in visible)
            text += f": {visible.start + 1}–{visible.stop} in view, previews {ready} of {len(visible)}"
        if self._find:
            located = sum(len(mark.names) for marks in self._marks.values() for mark in marks)
            text += (f"; Find: {len(self._sites)} of {len(self._paths)} files read, {located} located on "
                     f"{len(self._marks)} image(s)")
        if self._stopped:
            text += " (stopped)"
        self.status.emit(text)
