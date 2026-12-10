# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The main window's workspace, with the citation watermark at its bottom left (user's wish: always there, and always
readable whatever the workspace's background).

* :class:`Workspace`: the workspace (a :class:`QtWidgets.QMdiArea`) drawing :data:`yispm.WATERMARK` over its
  background, under the data windows — like the background, the windows cover it and it shows wherever they leave the
  workspace free.
* The text is black or white, whichever stands out more from what lies behind it (:func:`watermark_colour`, the
  contrast ratio of the WCAG): the workspace's colour, or — with a picture as the background — the mean colour of the
  picture where the text stands (given by :class:`.custom_design.WorkspaceBackground` through
  :meth:`Workspace.set_backdrop`; a faint plate of that colour then also smooths a busy picture behind the text).
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from .. import APP_NAME, CITATION, WATERMARK, WSXM_CITATION
from . import language

MARGIN = 10          # px between the text and the workspace's edges
MAX_WIDTH = 720      # px: the lines wrap at this width (or narrower, in a narrow workspace)
OPACITY = 0.82       # of the text (a watermark: a little transparent)
PLATE_OPACITY = 0.6  # of the plate behind the text, over a picture
FONT_SCALE = 0.9     # of the program's font size
MIN_POINT_SIZE = 7.5
DEFAULT_BACKDROP = "#808080"  # the workspace's grey without a design (custom_design.DEFAULT_WORKSPACE)


def watermark_text() -> str:
    """The watermark in the language in use (File ▸ Settings ▸ Language): the requests translated, the citations as
    they are."""
    if language.current() == language.DEFAULT:
        return WATERMARK
    request = language.tr("If {app} contributes to your published research, please cite the software")
    also = language.tr("Please also cite the WSxM software")
    code = language.current()
    colon = "：" if code.startswith(language.FULL_WIDTH_COLON) else " :" if code == "fr" else ":"
    citation, wsxm = CITATION, f"{WSXM_CITATION}."
    if language.right_to_left(code):  # (Arabic: each citation kept left to right in the line, its full stop at its end)
        citation, wsxm = f"⁦{citation}⁩", f"⁦{wsxm}⁩"
    return f"{request.format(app=APP_NAME)}{colon} {citation}\n{also}{colon} {wsxm}"


def _luminance(colour: QtGui.QColor) -> float:
    """The relative luminance of ``colour`` (0 black … 1 white; sRGB)."""
    def linear(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (linear(c) for c in colour.getRgbF()[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(first: QtGui.QColor, second: QtGui.QColor) -> float:
    """The contrast ratio of two colours (1 … 21; WCAG 2)."""
    a, b = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def watermark_colour(backdrop) -> QtGui.QColor:
    """The watermark's colour on ``backdrop``: black or white, whichever has the higher contrast with it, a little
    transparent."""
    backdrop = QtGui.QColor(backdrop)
    black, white = QtGui.QColor(0, 0, 0), QtGui.QColor(255, 255, 255)
    colour = white if contrast(white, backdrop) > contrast(black, backdrop) else black
    colour.setAlphaF(OPACITY)
    return colour


def mean_colour(image: QtGui.QImage, rect: QtCore.QRect | None = None) -> QtGui.QColor:
    """The mean colour of ``image`` (within ``rect``, in the image's pixels)."""
    if image.isNull():
        return QtGui.QColor(DEFAULT_BACKDROP)
    part = image.copy(rect.intersected(image.rect())) if rect is not None else image
    if part.isNull() or part.width() < 1 or part.height() < 1:
        part = image
    small = part.convertToFormat(QtGui.QImage.Format.Format_RGB32).scaled(
        1, 1, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation)
    return small.pixelColor(0, 0)


class Workspace(QtWidgets.QMdiArea):
    """The workspace of the main window with the citation watermark at its bottom left (see the module)."""

    def __init__(self, parent=None, text: str | None = None):
        super().__init__(parent)
        self.watermark = watermark_text() if text is None else text
        self._backdrop = QtGui.QColor(DEFAULT_BACKDROP)  # what lies behind the text
        self._picture = False                            # a picture as the background: the text on a faint plate

    def set_watermark(self, text: str) -> None:
        """Another text (the watermark in another language)."""
        self.watermark = text
        self.viewport().update()

    def set_backdrop(self, colour, picture: bool = False) -> None:
        """What lies behind the watermark: the workspace's colour, or the mean colour of its picture there
        (``picture`` True)."""
        self._backdrop = QtGui.QColor(colour)
        self._picture = bool(picture)
        self.viewport().update()

    def backdrop(self) -> QtGui.QColor:
        return QtGui.QColor(self._backdrop)

    def text_colour(self) -> QtGui.QColor:
        return watermark_colour(self._backdrop)

    def watermark_font(self) -> QtGui.QFont:
        font = QtGui.QFont(self.font())
        size = font.pointSizeF() if font.pointSizeF() > 0 else 9.0
        font.setPointSizeF(max(size * FONT_SCALE, MIN_POINT_SIZE))
        return font

    def watermark_rect(self) -> QtCore.QRect:
        """Where the text stands (the viewport's pixels): at the bottom left, its lines wrapped at
        :data:`MAX_WIDTH`."""
        area = self.viewport().rect()
        width = max(min(MAX_WIDTH, area.width() - 2 * MARGIN), 40)
        metrics = QtGui.QFontMetrics(self.watermark_font())
        flags = int(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.TextFlag.TextWordWrap)
        needed = metrics.boundingRect(QtCore.QRect(0, 0, width, 10_000), flags, self.watermark)
        return QtCore.QRect(area.left() + MARGIN, area.bottom() - MARGIN - needed.height() + 1, needed.width(),
                            needed.height())

    # ------------------------------------------------------------------- drawing
    def paintEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().paintEvent(event)  # (the background: colour or picture)
        if not self.watermark:
            return
        rect = self.watermark_rect()
        if not rect.intersects(event.rect()):
            return
        painter = QtGui.QPainter(self.viewport())
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing)
        if self._picture:  # (a busy picture: a faint plate of its colour behind the text)
            plate = QtGui.QColor(self._backdrop)
            plate.setAlphaF(PLATE_OPACITY)
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(plate)
            painter.drawRoundedRect(QtCore.QRectF(rect).adjusted(-5, -3, 5, 3), 4, 4)
        painter.setFont(self.watermark_font())
        painter.setPen(self.text_colour())
        painter.drawText(rect, int(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.TextFlag.TextWordWrap),
                         self.watermark)
        painter.end()

    def scrollContentsBy(self, dx: int, dy: int) -> None:  # noqa: N802 (Qt name)
        super().scrollContentsBy(dx, dy)
        self.viewport().update()  # (the watermark stays at the bottom left: not scrolled with the windows)

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        self.viewport().update()  # (it follows the bottom edge)
