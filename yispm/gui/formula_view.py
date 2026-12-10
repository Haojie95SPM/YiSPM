# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Formulas drawn as printed: LaTeX math typeset by Matplotlib's mathtext in STIX fonts (no TeX installation needed).

:class:`FormulaView` shows the formula of a fit on white, as in a paper — fractions stacked, powers raised,
Greek letters, subscripts —, one line per statement; a formula wider than the view is typeset smaller (down to
:data:`MIN_SCALE`), then scrolled sideways.  Without Matplotlib, or for a formula mathtext cannot typeset, it shows
the formula as written.
"""

from __future__ import annotations

import functools
import html
import io

from PySide6 import QtCore, QtGui, QtWidgets

FONT_SIZE = 15        # points, at 100 dots per inch × the screen's pixel ratio
MIN_SCALE = 0.55      # a wide formula: typeset down to this share of FONT_SIZE to fit, then scrolled
LINE_GAP = 8          # pixels between two lines
MARGIN = 8            # pixels around the formula
MAX_HEIGHT = 260      # the view's height at most (taller: scrolled)
# Typeset larger again only with this much room to spare (pixels): another size changes the height of the view, which
# may show or hide a scroll bar of the page around it — its width given and taken back, the size would go back and
# forth without end.
SLACK = 40


@functools.lru_cache(maxsize=512)
def _png(line: str, size: float, dpi: int) -> bytes:
    """One line typeset (PNG), cropped to the ink drawn plus a margin (mathtext's own measure cuts the top of
    stacked fractions)."""
    from matplotlib.figure import Figure
    from matplotlib.font_manager import FontProperties

    figure = Figure(figsize=(1.0, 1.0))
    figure.text(0.0, 0.5, f"${line}$", fontproperties=FontProperties(size=size, math_fontfamily="stix"))
    buffer = io.BytesIO()
    figure.savefig(buffer, dpi=dpi, format="png", bbox_inches="tight", pad_inches=0.04, facecolor="white")
    return buffer.getvalue()


def formula_image(lines: list[str], size: float = FONT_SIZE, ratio: float = 1.0) -> QtGui.QImage:
    """The lines of LaTeX math typeset one under the other, on white, for a screen of pixel ratio ``ratio``.
    ValueError if one cannot be typeset; ImportError without Matplotlib."""
    images = []
    for line in lines:
        try:
            data = _png(line, size, round(100 * ratio))
        except (ValueError, RuntimeError, KeyError, IndexError, TypeError) as exc:
            raise ValueError(f"cannot be typeset: {line} ({exc})") from None
        image = QtGui.QImage.fromData(data, "PNG")
        if image.isNull():
            raise ValueError(f"cannot be typeset: {line}")
        images.append(image)
    gap = round(LINE_GAP * ratio)
    out = QtGui.QImage(max(i.width() for i in images), sum(i.height() for i in images) + gap * (len(images) - 1),
                       QtGui.QImage.Format.Format_RGB32)
    out.fill(QtGui.QColor("white"))
    painter = QtGui.QPainter(out)
    top = 0
    for image in images:
        painter.drawImage(0, top, image)
        top += image.height() + gap
    painter.end()
    out.setDevicePixelRatio(ratio)
    return out


class FormulaView(QtWidgets.QScrollArea):
    """A formula as printed, on white (see the module's description)."""

    def __init__(self, parent=None, size: float = FONT_SIZE):
        super().__init__(parent)
        self.size = size
        self.label = QtWidgets.QLabel()
        self.label.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.label.setContentsMargins(MARGIN, 6, MARGIN, 6)
        self.label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label.setStyleSheet("QLabel { background: white; }")
        self.setWidget(self.label)
        self.setWidgetResizable(True)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setStyleSheet("QScrollArea { background: white; border: 1px solid #d0d0d0; }")
        self.setToolTip("The formula as printed: check how it reads")
        self.typeset = False  # the formula typeset (else shown as written, or a message)
        self._lines: list[str] = []
        self._width = 0.0     # the formula's width at full size (logical pixels)
        self._scale = 0.0     # the size it is shown at (share of full size)
        self._placing = False  # (a resize while the formula is placed: placed again once done, not within)
        self._again = False

    def set_latex(self, latex: str | list[str], fallback: str = "") -> bool:
        """Show ``latex`` (lines of LaTeX math, or one text with "\\n" between them); if it cannot be typeset,
        ``fallback`` (the formula as written).  True if typeset."""
        lines = [line for line in (latex.split("\n") if isinstance(latex, str) else latex) if line.strip()]
        image, why = None, "The formula as written"
        if lines:
            try:
                image = formula_image(lines, self.size, self.devicePixelRatioF())
            except ImportError:
                why = "The formula as written (Matplotlib, which typesets formulas, is not installed)"
            except ValueError:
                why = "The formula as written (it cannot be typeset)"
        self.typeset = image is not None
        if image is not None:
            self._lines, self._width, self._scale = lines, image.width() / image.devicePixelRatio(), 0.0
            self.label.setText("")
            self.setToolTip("The formula as printed: check how it reads")
            self._place()
            return True
        self._lines = []
        self.label.setPixmap(QtGui.QPixmap())
        self.label.setText(f"<span style='font-family: \"Times New Roman\", serif; font-size: 15pt; "
                           f"font-style: italic'>{html.escape(fallback)}</span>")
        self.setToolTip(why)
        self._fit()
        return False

    def show_message(self, text: str) -> None:
        """A message instead of a formula (e.g. one that cannot be read yet)."""
        self.typeset = False
        self._lines = []
        self.label.setPixmap(QtGui.QPixmap())
        self.label.setText(f"<span style='color:#b00000'>{html.escape(text)}</span>")
        self._fit()

    def _scale_for(self, room: float) -> float:
        """The size (share of full size, by steps of 5 %) at which the formula fits ``room`` pixels."""
        return 1.0 if self._width <= room else max(MIN_SCALE, int(20 * room / self._width) / 20)

    def _place(self) -> None:
        """The formula typeset at the size that fits the width of the view (by steps of 5 %: drawn once each) —
        larger again only with room to spare (:data:`SLACK`); a resize meanwhile (the view's own height changed)
        handled once this one is done, never within it."""
        if not self._lines:
            return
        if self._placing:
            self._again = True
            return
        self._placing = True
        try:
            for _ in range(3):  # (the resizes it caused: at most a few, each with the slack)
                self._again = False
                room = self.width() - 2 * self.frameWidth() - 2 * MARGIN
                scale = self._scale_for(room)
                if self._scale and scale > self._scale:
                    scale = max(self._scale, self._scale_for(room - SLACK))
                if scale != self._scale:
                    self._scale = scale
                    try:
                        image = formula_image(self._lines, self.size * scale, self.devicePixelRatioF())
                    except (ValueError, ImportError):  # (typeset at full size: at this one too)
                        return
                    self.label.setPixmap(QtGui.QPixmap.fromImage(image))
                self._fit()
                if not self._again:
                    break
        finally:
            self._placing = False

    def _fit(self) -> None:
        """The height of the formula (and of the scroll bar when it is wider than the view)."""
        hint = self.label.sizeHint()
        bar = self.horizontalScrollBar().sizeHint().height() \
            if hint.width() > self.width() - 2 * self.frameWidth() else 0
        self.setFixedHeight(min(max(hint.height(), 36) + 2 * self.frameWidth() + bar, MAX_HEIGHT))

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        if self._lines:
            self._place()
        else:
            self._fit()
