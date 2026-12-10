# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rich text typed in a one-line field — axis titles of graphs and maps, legend names, texts on graphs: a row of
small buttons beside or under the field, **B**, **I**, **U**, **X₂**, **X²** for the letters chosen (bold, italic,
underlined, lowered, raised: written as the HTML tags <b>, <i>, <u>, <sub>, <sup>, which the graphs draw), or, nothing
chosen, for what is typed next, **Ω**: a table of Greek letters and symbols put at the cursor, and **$x$**: the letters
chosen between dollar signs — LaTeX math, drawn as printed (:mod:`.math_text`) — (:func:`letter_buttons`).  Such texts shown in a list as they are drawn — lowered, raised, bold… —: a
:class:`RichTextDelegate`."""

from __future__ import annotations

import math
import unicodedata

from PySide6 import QtCore, QtGui, QtWidgets

from .math_text import math_html

#: The role of a list's rows holding their text as HTML (:class:`RichTextDelegate`); the text itself stays plain
HTML_ROLE = QtCore.Qt.ItemDataRole.UserRole + 40

# The letters chosen bold, italic, underlined, lowered or raised: (the button's text, its tip)
TEXT_TAGS = {"b": ("B", "Bold: the letters chosen, e.g. <b>V</b> (written &lt;b&gt;V&lt;/b&gt;); nothing chosen: for "
                        "what is typed next"),
             "i": ("I", "Italic: the letters chosen, e.g. <i>dI</i>/<i>dV</i> (written &lt;i&gt;dI&lt;/i&gt;); "
                        "nothing chosen: for what is typed next"),
             "u": ("U", "Underline: the letters chosen, e.g. <u>V</u> (written &lt;u&gt;V&lt;/u&gt;); nothing chosen: "
                        "for what is typed next"),
             "sub": ("X₂", "Subscript: the letters chosen lowered, e.g. V<sub>g</sub> (written V&lt;sub&gt;g&lt;/sub&gt;"
                           "); nothing chosen: for what is typed next"),
             "sup": ("X²", "Superscript: the letters chosen raised, e.g. 10<sup>12</sup> (written "
                           "10&lt;sup&gt;12&lt;/sup&gt;); nothing chosen: for what is typed next")}
# Greek letters and symbols (the Ω button): put at the cursor
SYMBOLS = ("αβγδεζηθκλμνξπρστφχψω"
           "ΓΔΘΛΞΠΣΦΨΩ"
           "°±×·÷→←↔↑↓≈≠≡≤≥∞∝∂∇√∫Åħℏµ′″")
SYMBOL_COLUMNS = 12
# LaTeX math (the $x$ button): the letters chosen between dollar signs, drawn as printed (:mod:`.math_text`)
MATH_BUTTON = "$x$"
MATH_TIP = ("LaTeX math: the letters chosen between dollar signs, drawn as printed — e.g. $V_\\mathrm{bias}$, "
            "$\\Delta E$, $10^{12}$, $dI/dV$, $\\sqrt{T/T_c}$, $\\mu$m, $k_\\mathrm{B}T$ (subscripts _, superscripts ^, "
            "Greek letters, \\frac, \\sqrt, \\hbar, \\AA, \\pm, \\approx…); \\$ writes a dollar sign.  Nothing chosen: "
            "for what is typed next")


def text_tag(edit: QtWidgets.QLineEdit, tag: str) -> None:
    """B / I / U / X₂ / X²: the letters chosen in ``edit`` between <``tag``> and </``tag``> (bold, italic, underline,
    subscript, superscript); none chosen: the two put at the cursor, for what is typed next."""
    chosen = edit.selectedText()
    edit.insert(f"<{tag}>{chosen}</{tag}>")  # (in place of the letters chosen; Ctrl+Z undoes it)
    if not chosen:
        edit.setCursorPosition(edit.cursorPosition() - len(f"</{tag}>"))
    edit.setFocus()


def math_tag(edit: QtWidgets.QLineEdit) -> None:
    """$x$: the letters chosen in ``edit`` between dollar signs (LaTeX math, :mod:`.math_text`); none chosen: the two
    put at the cursor, for what is typed next."""
    chosen = edit.selectedText()
    edit.insert(f"${chosen}$")
    if not chosen:
        edit.setCursorPosition(edit.cursorPosition() - 1)
    edit.setFocus()


def insert_symbol(edit: QtWidgets.QLineEdit, symbol: str) -> None:
    """A Greek letter or a symbol put at the cursor of ``edit`` (in place of the letters chosen)."""
    edit.insert(symbol)
    edit.setFocus()


def letter_buttons(edit: QtWidgets.QLineEdit, hint: bool = True,
                   parent: QtWidgets.QWidget | None = None) -> tuple[QtWidgets.QWidget, dict[str, QtWidgets.QToolButton]]:
    """The row of buttons of the text field ``edit``: B, I, U, X₂, X² for the letters chosen in it and Ω, a table of
    Greek letters and symbols; ``hint``: "the letters chosen" after them (the row under the field; beside it: none);
    (the row, its buttons by tag — "symbols" the last).  The buttons take no focus: the letters chosen stay chosen."""
    row = QtWidgets.QWidget(parent)
    letters = QtWidgets.QHBoxLayout(row)
    letters.setContentsMargins(0, 0, 0, 0)
    letters.setSpacing(2)
    buttons: dict[str, QtWidgets.QToolButton] = {}
    for tag, (text, tip) in TEXT_TAGS.items():
        button = QtWidgets.QToolButton()
        button.setText(text)
        if tag in ("b", "i", "u"):
            font = button.font()
            font.setBold(tag == "b")
            font.setItalic(tag == "i")
            font.setUnderline(tag == "u")
            button.setFont(font)
        button.setToolTip(tip)
        button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        button.clicked.connect(lambda _checked=False, tag=tag: text_tag(edit, tag))
        letters.addWidget(button)
        buttons[tag] = button
    symbols = QtWidgets.QToolButton()
    symbols.setText("Ω")
    symbols.setToolTip("Greek letters and symbols (Δ, μ, °, ±, Å, ħ…): put at the cursor")
    symbols.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
    symbols.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
    menu = QtWidgets.QMenu(symbols)
    table = QtWidgets.QWidget()
    grid = QtWidgets.QGridLayout(table)
    grid.setContentsMargins(4, 4, 4, 4)
    grid.setSpacing(1)
    for k, symbol in enumerate(SYMBOLS):
        cell = QtWidgets.QToolButton()
        cell.setText(symbol)
        cell.setToolTip(unicodedata.name(symbol, symbol).capitalize())  # (μ: Greek letter, µ: micro sign)
        cell.setAutoRaise(True)
        cell.setFixedSize(26, 24)
        cell.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        cell.clicked.connect(lambda _checked=False, symbol=symbol: (menu.close(), insert_symbol(edit, symbol)))
        grid.addWidget(cell, k // SYMBOL_COLUMNS, k % SYMBOL_COLUMNS)
    holder = QtWidgets.QWidgetAction(menu)
    holder.setDefaultWidget(table)
    menu.addAction(holder)
    symbols.setMenu(menu)
    letters.addWidget(symbols)
    buttons["symbols"] = symbols
    math = QtWidgets.QToolButton()
    math.setText(MATH_BUTTON)
    math.setToolTip(MATH_TIP)
    math.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
    math.clicked.connect(lambda _checked=False: math_tag(edit))
    letters.addWidget(math)
    buttons["math"] = math
    if hint:
        note = QtWidgets.QLabel("the letters chosen")
        note.setStyleSheet("color:#666;")
        letters.addWidget(note)
        letters.addStretch(1)
    return row, buttons


class RichTextDelegate(QtWidgets.QStyledItemDelegate):
    """The rows of a list drawn as rich text — their HTML (:data:`HTML_ROLE`): every letter lowered or raised as such
    (V<sub>mod</sub>, V<sub>a.c</sub>, 10<sup>9</sup>), bold, italic… —, the row's background, selection and focus as
    the style draws them; a row without HTML as usual.  (Plain text can lower only a few letters — ₛ, ₜ, but no d, c,
    F or "." —, so a list showed "Vₛ" beside "V_mod".)  The text is in the colour the style gives a row's text in its
    state (Windows 11 keeps a chosen row's text dark, Fusion writes it white): asked of the style once per look."""

    def __init__(self, parent: QtCore.QObject | None = None):
        super().__init__(parent)
        self._colours: dict[tuple, QtGui.QColor] = {}

    def _document(self, html: str, option: QtWidgets.QStyleOptionViewItem) -> QtGui.QTextDocument:
        document = QtGui.QTextDocument()
        document.setDocumentMargin(0)
        document.setDefaultFont(option.font)
        document.setHtml(f'<span style="white-space:pre">{math_html(html)}</span>')
        return document

    def _text_colour(self, option: QtWidgets.QStyleOptionViewItem, style: QtWidgets.QStyle) -> QtGui.QColor:
        """The colour ``style`` writes a row's text in (its state: chosen, greyed…): a block drawn as its text."""
        key = (style.name(), int(option.state.value) if hasattr(option.state, "value") else int(option.state),
               option.palette.cacheKey(), option.font.key())
        colour = self._colours.get(key)
        if colour is None:
            feature = QtWidgets.QStyleOptionViewItem.ViewItemFeature
            probe = QtWidgets.QStyleOptionViewItem(option)
            probe.text = "█"  # (a block: its middle all in the text's colour)
            probe.features = (probe.features | feature.HasDisplay) & ~(feature.HasDecoration | feature.HasCheckIndicator)
            probe.icon = QtGui.QIcon()
            probe.displayAlignment = QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter
            probe.rect = QtCore.QRect(0, 0, 120, max(option.rect.height(), QtGui.QFontMetrics(probe.font).height() + 4))
            image = QtGui.QImage(probe.rect.size(), QtGui.QImage.Format.Format_ARGB32)
            image.fill(QtGui.QColor(127, 127, 127))
            painter = QtGui.QPainter(image)
            style.drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, probe, painter, option.widget)
            painter.end()
            text = style.subElementRect(QtWidgets.QStyle.SubElement.SE_ItemViewItemText, probe, option.widget)
            y = min(max(text.center().y(), 0), image.height() - 1)
            background = image.pixelColor(image.width() - 3, y)  # (beyond the block: the row's own background)

            def distance(c: QtGui.QColor) -> int:
                return abs(c.red() - background.red()) + abs(c.green() - background.green()) \
                    + abs(c.blue() - background.blue())

            colour = max((image.pixelColor(x, y) for x in range(max(0, text.left()), image.width() // 2)),
                         key=distance, default=option.palette.color(QtGui.QPalette.ColorRole.Text))
            self._colours[key] = colour
        return colour

    def paint(self, painter: QtGui.QPainter, option: QtWidgets.QStyleOptionViewItem,
              index: QtCore.QModelIndex) -> None:
        html = index.data(HTML_ROLE)
        if not html:
            super().paint(painter, option, index)
            return
        item = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(item, index)
        widget = item.widget
        style = widget.style() if widget is not None else QtWidgets.QApplication.style()
        text_rect = style.subElementRect(QtWidgets.QStyle.SubElement.SE_ItemViewItemText, item, widget)
        colour = self._text_colour(item, style)
        item.text = ""
        style.drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, item, painter, widget)  # (its background…)
        margin = style.pixelMetric(QtWidgets.QStyle.PixelMetric.PM_FocusFrameHMargin, None, widget) + 1
        area = QtCore.QRectF(text_rect.adjusted(margin, 0, -margin, 0))
        document = self._document(html, item)
        context = QtGui.QAbstractTextDocumentLayout.PaintContext()
        context.palette.setColor(QtGui.QPalette.ColorRole.Text, colour)
        context.clip = QtCore.QRectF(0, 0, area.width(), area.height())
        painter.save()
        painter.translate(area.left(), area.top() + (area.height() - document.size().height()) / 2)
        painter.setClipRect(context.clip)
        document.documentLayout().draw(painter, context)
        painter.restore()

    def sizeHint(self, option: QtWidgets.QStyleOptionViewItem, index: QtCore.QModelIndex) -> QtCore.QSize:  # noqa: N802
        size = super().sizeHint(option, index)
        html = index.data(HTML_ROLE)
        if not html:
            return size
        item = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(item, index)
        document = self._document(html, item)
        return QtCore.QSize(max(size.width(), math.ceil(document.idealWidth()) + 8),
                            max(size.height(), math.ceil(document.size().height()) + 4))
