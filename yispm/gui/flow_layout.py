# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rows of controls that wrap onto the next line when their window is narrower than them, as the words of a paragraph:
the window can be made as narrow as wanted and no control is hidden (the gate dependent STS window's, user's wish).

* :class:`FlowLayout` — the items left to right, a line begun when the next one does not fit (or on purpose);
* :func:`flow_rows` — rows of controls (horizontal box layouts) of a window put in one :class:`FlowLayout` in their place,
  each label kept with the control after it ("Channel:" and its box).
"""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets

SPACING = 12       # pixels between the controls of a line
LINE_SPACING = 4   # pixels between the lines
PAIR_SPACING = 4   # pixels between a label and its control


class FlowLayout(QtWidgets.QLayout):
    """Items left to right at their preferred size, each line as high as its highest item (the others centred in it);
    an item that does not fit in the width left goes to the next line.  ``add_widget(widget, new_line=True)`` begins a
    line on purpose (a row of controls), even with room left.  Hidden widgets take no room."""

    def __init__(self, parent=None, spacing: int = SPACING, line_spacing: int = LINE_SPACING):
        super().__init__(parent)
        self._items: list[list] = []  # [QLayoutItem, begins a line]
        self._spacing, self._line_spacing = int(spacing), int(line_spacing)
        self.setContentsMargins(0, 0, 0, 0)

    def add_widget(self, widget: QtWidgets.QWidget, new_line: bool = False) -> None:
        """``widget`` after the others; ``new_line``: on a new line, even when it would fit after them."""
        self.addWidget(widget)
        if new_line and self._items:
            self._items[-1][1] = True

    def breaks(self) -> list[int]:
        """The indices of the items that begin a line on purpose."""
        return [k for k, (_item, new_line) in enumerate(self._items) if new_line]

    # -- QLayout --------------------------------------------------------------
    def addItem(self, item) -> None:  # noqa: N802 (Qt's name)
        self._items.append([item, False])

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802 (Qt's name)
        return self._items[index][0] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):  # noqa: N802 (Qt's name)
        if 0 <= index < len(self._items):
            item, new_line = self._items.pop(index)
            if new_line and index < len(self._items):  # (the next item begins the line instead)
                self._items[index][1] = True
            return item
        return None

    def expandingDirections(self) -> QtCore.Qt.Orientation:  # noqa: N802 (Qt's name)
        return QtCore.Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt's name)
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 (Qt's name)
        return self._place(QtCore.QRect(0, 0, int(width), 0), move=False)

    def setGeometry(self, rect: QtCore.QRect) -> None:  # noqa: N802 (Qt's name)
        super().setGeometry(rect)
        self._place(rect, move=True)

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 (Qt's name)
        """Each row on one line (the lines begun on purpose only)."""
        lines = self.lines(None)
        margins = self.contentsMargins()
        width = max((self._line_width(line) for line in lines), default=0)
        return QtCore.QSize(width + margins.left() + margins.right(),
                            self._height(lines) + margins.top() + margins.bottom())

    def minimumSize(self) -> QtCore.QSize:  # noqa: N802 (Qt's name)
        """As wide as the widest item (each on a line of its own), one line high (the height for a width:
        :meth:`heightForWidth`)."""
        shown = self._shown()
        margins = self.contentsMargins()
        width = max((item.sizeHint().width() for item in shown), default=0)
        height = max((item.sizeHint().height() for item in shown), default=0)
        return QtCore.QSize(width + margins.left() + margins.right(), height + margins.top() + margins.bottom())

    # -- the lines -----------------------------------------------------------
    def _shown(self) -> list:
        return [item for item, _new_line in self._items if not item.isEmpty()]

    def lines(self, width: int | None) -> list[list]:
        """The items shown, line by line, in ``width`` pixels (None: as wide as wanted — the lines begun on purpose
        only)."""
        lines, line, used, begin = [], [], 0, False
        for item, new_line in self._items:
            begin = begin or new_line  # (a hidden item's line begun: the next one shown begins it)
            if item.isEmpty():
                continue
            size = item.sizeHint().width()
            if line and (begin or (width is not None and used + self._spacing + size > width)):
                lines.append(line)
                line, used = [], 0
            begin = False
            used += (self._spacing if line else 0) + size
            line.append(item)
        if line:
            lines.append(line)
        return lines

    def _line_width(self, line: list) -> int:
        return sum(item.sizeHint().width() for item in line) + self._spacing * (len(line) - 1)

    def _height(self, lines: list[list]) -> int:
        return (sum(max(item.sizeHint().height() for item in line) for line in lines)
                + self._line_spacing * max(len(lines) - 1, 0))

    def _place(self, rect: QtCore.QRect, move: bool) -> int:
        """The items in ``rect`` (``move``: put there, else only measured); the height they take."""
        margins = self.contentsMargins()
        inner = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        lines = self.lines(max(inner.width(), 0))
        y = inner.y()
        for line in lines:
            height = max(item.sizeHint().height() for item in line)
            x = inner.x()
            for item in line:
                size = item.sizeHint()
                if move:
                    item.setGeometry(QtCore.QRect(x, y + (height - size.height()) // 2, size.width(), size.height()))
                x += size.width() + self._spacing
            y += height + self._line_spacing
        return self._height(lines) + margins.top() + margins.bottom()


def flow_rows(layout: QtWidgets.QBoxLayout, rows: int = 1, index: int = 0) -> FlowLayout:
    """The ``rows`` rows of controls (horizontal box layouts) of ``layout`` from its item ``index`` on, put in one
    :class:`FlowLayout` in their place: each row begun on a line of its own and wrapped when the window is narrower than
    it; a label kept with the control after it (e.g. "Channel:" and its box: one item); the rows' spacings and
    stretches dropped."""
    parent = layout.parentWidget()
    items: list[tuple[QtWidgets.QWidget, bool]] = []  # (the widget or the pair, begins a line)
    for _row in range(rows):
        row = layout.itemAt(index).layout()
        layout.removeItem(row)
        widgets = []
        while row.count():
            item = row.takeAt(0)
            if item.widget() is not None:
                widgets.append(item.widget())
        row.deleteLater()
        k, first = 0, True
        while k < len(widgets):
            widget = widgets[k]
            if isinstance(widget, QtWidgets.QLabel) and k + 1 < len(widgets):  # a label and its control: together
                pair = QtWidgets.QWidget(parent)
                box = QtWidgets.QHBoxLayout(pair)
                box.setContentsMargins(0, 0, 0, 0)
                box.setSpacing(PAIR_SPACING)
                box.addWidget(widget)
                box.addWidget(widgets[k + 1])
                widget = pair
                k += 1
            items.append((widget, first))
            first = False
            k += 1
    flow = FlowLayout()
    layout.insertLayout(index, flow)  # (first: the widgets added stay in the window)
    for widget, new_line in items:
        flow.add_widget(widget, new_line)
    return flow
