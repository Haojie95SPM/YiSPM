# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compact number fields: a spin box without its own buttons and small up / down arrows beside it.

With Windows 11's style a spin box draws large buttons inside its field, which hide the value of a
narrow field; :func:`spin_field` keeps the value fully visible, with small up-down buttons beside the field
(Palette Settings, Gaussian Smooth...).
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets


class SpinArrows(QtWidgets.QWidget):
    """Small up / down arrows beside a spin box, outside its field (the spin box loses its own buttons,
    so its value is never hidden).  A click steps the
    value, holding the mouse button repeats; the keyboard arrows and the wheel still work in the field."""

    WIDTH = 13
    DELAY, INTERVAL = 350, 50  # ms: first repeat, then every

    def __init__(self, spin: QtWidgets.QAbstractSpinBox, parent=None):
        super().__init__(parent)
        self.spin = spin
        spin.setButtonSymbols(QtWidgets.QAbstractSpinBox.ButtonSymbols.NoButtons)
        spin.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self._pressed = 0  # +1: up, -1: down
        self._hover = 0
        self._repeat = QtCore.QTimer(self)
        self._repeat.timeout.connect(self._repeat_step)
        self.setFixedWidth(self.WIDTH)
        self.setMouseTracking(True)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.setToolTip(spin.toolTip())

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802 (Qt name)
        return QtCore.QSize(self.WIDTH, self.spin.sizeHint().height())

    def _part(self, y: float) -> int:
        return 1 if y < self.height() / 2 else -1

    def step(self, direction: int) -> None:
        if self.spin.isEnabled() and not self.spin.isReadOnly():
            self.spin.stepBy(direction)

    def _repeat_step(self) -> None:
        self._repeat.setInterval(self.INTERVAL)
        self.step(self._pressed)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != QtCore.Qt.MouseButton.LeftButton or not self.isEnabled():
            return
        self._pressed = self._part(event.position().y())
        self.step(self._pressed)
        self._repeat.start(self.DELAY)
        self.update()

    def mouseReleaseEvent(self, _event) -> None:  # noqa: N802
        self._pressed = 0
        self._repeat.stop()
        self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        part = self._part(event.position().y())
        if part != self._hover:
            self._hover = part
            self.update()

    def leaveEvent(self, _event) -> None:  # noqa: N802
        self._hover = 0
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QtGui.QPainter(self)
        palette = self.palette()
        enabled = self.isEnabled() and self.spin.isEnabled()
        group = QtGui.QPalette.ColorGroup.Active if enabled else QtGui.QPalette.ColorGroup.Disabled
        half = self.height() / 2
        for direction, rect in ((1, QtCore.QRectF(0.5, 0.5, self.width() - 1, half - 1)),
                                (-1, QtCore.QRectF(0.5, half + 0.5, self.width() - 1, self.height() - half - 1))):
            background = palette.color(group, QtGui.QPalette.ColorRole.Button)
            if enabled and self._pressed == direction:
                background = background.darker(120)
            elif enabled and self._hover == direction:
                background = background.lighter(108)
            painter.setPen(QtGui.QPen(palette.color(group, QtGui.QPalette.ColorRole.Mid), 1))
            painter.setBrush(background)
            painter.drawRect(rect)
            c, w, h = rect.center(), 3.5, 2.0  # a small filled triangle
            tip, base = (c.y() - h, c.y() + h) if direction > 0 else (c.y() + h, c.y() - h)
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(palette.color(group, QtGui.QPalette.ColorRole.ButtonText))
            painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(c.x(), tip), QtCore.QPointF(c.x() - w, base),
                                                 QtCore.QPointF(c.x() + w, base)]))
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, False)


def spin_field(spin: QtWidgets.QAbstractSpinBox, widest: str) -> QtWidgets.QWidget:
    """``spin`` as a field just wide enough for ``widest`` (e.g. "-255") with :class:`SpinArrows`
    beside it, in one widget (its arrows: ``.arrows``)."""
    box = QtWidgets.QWidget()
    row = QtWidgets.QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(1)
    arrows = SpinArrows(spin, box)
    spin.setFixedWidth(spin.fontMetrics().horizontalAdvance(widest) + 22)
    arrows.setFixedHeight(spin.sizeHint().height())
    row.addWidget(spin)
    row.addWidget(arrows)
    box.arrows = arrows
    return box
