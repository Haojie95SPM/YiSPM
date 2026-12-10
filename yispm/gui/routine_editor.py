# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The Programming interface's editor (user's wish): a routine drawn as a diagram — no code written.

* Left, the blocks (:mod:`.routine_blocks`) by category, with a search box: drag one onto the diagram (or double-click
  it).
* Middle, the diagram: drag from an output (the round port on a block's right) to an input (on another block's left)
  to wire them — the wire takes the colour of what flows along it (a file, an image, curves, a grid, values); an input
  that cannot take it refuses it, with the reason.  Drag a wire's input end away to unwire it.  Blocks are moved with the
  mouse, selected with a click or a rubber band, removed with Delete; the wheel zooms, the middle button pans.
* Right, the settings of the block selected; below, the messages of the checks and runs (and of the probes, as they
  come).
* A loop (For, While, For each) or a subroutine has a diagram of its own: double-click it (or *Edit its diagram…*) — a
  window like this one, its *Loop iteration* / *Loop next* (or *Subroutine inputs* / *outputs*) blocks its ends; loops
  within loops as deep as wanted.  A list is drawn as a double wire.
* Run (F5) asks the values of the front panel's controls (if any), then runs the routine on its files
  (:func:`.routine_engine.run`) with a progress bar and Stop; *Test on the first file* runs it on one file.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from . import portable
from .routine_blocks import BLOCKS, CATEGORIES, CATEGORY_COLOURS, LIST, TYPE_COLOURS, TYPES, Param
from .routine_engine import (EXAMPLES, EXTENSION, FILE_FILTER, Node, Report, Routine, RoutineError, Wire, body_kind,
                             files_of, run)

MIME = "application/x-yispm-block"
WINDOW_TITLE = "Programming interface"


def _rounded(rect: QtCore.QRectF, radius: float) -> QtGui.QPainterPath:
    path = QtGui.QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def wire_path(a: QtCore.QPointF, b: QtCore.QPointF) -> QtGui.QPainterPath:
    """A wire from an output at ``a`` to an input at ``b``: a smooth curve leaving and entering horizontally."""
    dx = max(40.0, abs(b.x() - a.x()) * 0.5)
    path = QtGui.QPainterPath(a)
    path.cubicTo(QtCore.QPointF(a.x() + dx, a.y()), QtCore.QPointF(b.x() - dx, b.y()), b)
    return path


# ---------------------------------------------------------------- diagram items
class PortItem(QtWidgets.QGraphicsEllipseItem):
    """An input (left) or output (right) of a block, in the colour of its type."""

    RADIUS = 6.0

    def __init__(self, node_item: NodeItem, port, output: bool):
        r = self.RADIUS
        super().__init__(-r, -r, 2 * r, 2 * r, node_item)
        self.node_item, self.port, self.output = node_item, port, output
        self.colour = QtGui.QColor(TYPE_COLOURS[port.types[0]] if len(port.types) == 1 else "#95a5a6")
        self.setBrush(self.colour)
        self.setPen(QtGui.QPen(self.colour.darker(170), 1.2))
        self.setAcceptHoverEvents(True)
        self.setCursor(QtCore.Qt.CursorShape.CrossCursor)
        self.setZValue(2)
        kinds = " or ".join(TYPES[t] for t in port.types)
        self.setToolTip(f"{'Output' if output else 'Input'} “{port.name}”: {kinds}"
                        + (" (optional)" if port.optional else "")
                        + ("\nDrag from here to an input to wire it" if output
                           else "\nDrag an output here to wire it (drag its wire away to unwire it)"))

    def highlight(self, on: bool) -> None:
        r = self.RADIUS * (1.5 if on else 1.0)
        self.setRect(-r, -r, 2 * r, 2 * r)

    def hoverEnterEvent(self, event) -> None:  # noqa: N802 (Qt name)
        self.highlight(True)
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:  # noqa: N802
        self.highlight(False)
        super().hoverLeaveEvent(event)


class NodeItem(QtWidgets.QGraphicsItem):
    """A block on the diagram: its title in the colour of its category, its inputs and outputs, a line of its main
    settings."""

    WIDTH, HEADER, ROW, FOOT = 200.0, 24.0, 22.0, 22.0

    def __init__(self, node: Node):
        super().__init__()
        self.node = node
        self.block = BLOCKS[node.block]
        flags = QtWidgets.QGraphicsItem.GraphicsItemFlag
        self.setFlags(flags.ItemIsMovable | flags.ItemIsSelectable | flags.ItemSendsGeometryChanges)
        self.setZValue(1)
        self.setToolTip(f"{self.block.title} — {self.block.description}")
        self.wires: list[WireItem] = []
        self.inputs: dict[str, PortItem] = {}
        self.outputs: dict[str, PortItem] = {}
        rows = max(len(self.block.inputs), len(self.block.outputs), 1)
        self.height = self.HEADER + rows * self.ROW + self.FOOT
        for index, port in enumerate(self.block.inputs):
            item = PortItem(self, port, False)
            item.setPos(0.0, self.HEADER + self.ROW * (index + 0.5) + 2)
            self.inputs[port.name] = item
        for index, port in enumerate(self.block.outputs):
            item = PortItem(self, port, True)
            item.setPos(self.WIDTH, self.HEADER + self.ROW * (index + 0.5) + 2)
            self.outputs[port.name] = item
        self.setPos(node.x, node.y)
        self.refresh()

    def is_note(self) -> bool:
        return self.node.block == "note"

    def refresh(self) -> None:
        """Its settings changed: the line shown (a note: its text, its height)."""
        if self.is_note():
            metrics = QtGui.QFontMetricsF(QtWidgets.QApplication.font())
            text = str(self.node.params.get("text", ""))
            bound = metrics.boundingRect(QtCore.QRectF(0, 0, self.WIDTH + 20 - 16, 2000),
                                         int(QtCore.Qt.TextFlag.TextWordWrap), text)
            self.prepareGeometryChange()
            self.height = max(40.0, bound.height() + 16)
        self.update()

    def width(self) -> float:
        return self.WIDTH + 20 if self.is_note() else self.WIDTH

    def boundingRect(self) -> QtCore.QRectF:  # noqa: N802 (Qt name)
        return QtCore.QRectF(-10, -3, self.width() + 20, self.height + 6)

    def summary(self) -> str:
        try:
            return self.block.summary(self.node.params) if self.block.summary else ""
        except (KeyError, TypeError, ValueError):
            return ""

    def paint(self, painter: QtGui.QPainter, option, widget=None) -> None:
        palette = widget.palette() if widget is not None else QtWidgets.QApplication.palette()
        selected = bool(option.state & QtWidgets.QStyle.StateFlag.State_Selected)
        rect = QtCore.QRectF(0, 0, self.width(), self.height)
        colour = QtGui.QColor(CATEGORY_COLOURS[self.block.category])
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        if self.is_note():
            painter.setPen(QtGui.QPen(palette.color(QtGui.QPalette.ColorRole.Highlight) if selected
                                      else colour.darker(120), 2.0 if selected else 1.0))
            painter.setBrush(QtGui.QColor("#fff4b8"))
            painter.drawPath(_rounded(rect, 4))
            painter.setPen(QtGui.QColor("#3a3200"))
            painter.drawText(rect.adjusted(8, 8, -8, -8), int(QtCore.Qt.TextFlag.TextWordWrap),
                             str(self.node.params.get("text", "")))
            return
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(palette.color(QtGui.QPalette.ColorRole.Base))
        painter.drawPath(_rounded(rect, 6))
        if self.block.structure:  # (a loop / a subroutine: a frame of its own, as a structure)
            painter.setPen(QtGui.QPen(colour, 3.0, QtCore.Qt.PenStyle.DashLine))
            painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            painter.drawPath(_rounded(rect.adjusted(-5, -5, 5, 5), 9))
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
        header = QtGui.QPainterPath()
        header.addRoundedRect(QtCore.QRectF(0, 0, self.width(), self.HEADER + 6), 6, 6)
        clip = QtGui.QPainterPath()
        clip.addRect(QtCore.QRectF(0, 0, self.width(), self.HEADER))
        painter.setBrush(colour)
        painter.drawPath(header.intersected(clip))
        border = palette.color(QtGui.QPalette.ColorRole.Highlight) if selected else colour.darker(125)
        painter.setPen(QtGui.QPen(border, 2.5 if selected else 1.2))
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        painter.drawPath(_rounded(rect, 6))
        font = QtGui.QFont(painter.font())
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QtGui.QColor("#ffffff"))
        title = ("↻ " if self.block.structure in ("for", "while", "foreach") else
                 "▣ " if self.block.structure == "sub" else "") + self.block.title
        if self.node.block == "subroutine" and self.node.params.get("title"):
            title = f"▣ {self.node.params['title']}"
        painter.drawText(QtCore.QRectF(8, 0, self.width() - 40, self.HEADER),
                         int(QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft), title)
        font.setBold(False)
        font.setPointSizeF(max(6.5, font.pointSizeF() * 0.82))
        painter.setFont(font)
        painter.drawText(QtCore.QRectF(0, 0, self.width() - 7, self.HEADER),
                         int(QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignRight),
                         f"#{self.node.id}")
        text = palette.color(QtGui.QPalette.ColorRole.Text)
        painter.setPen(text)
        font = QtGui.QFont(painter.font())
        font.setPointSizeF(max(7.0, QtWidgets.QApplication.font().pointSizeF() * 0.92))  # (the ports' names)
        painter.setFont(font)
        for name, item in self.inputs.items():
            painter.drawText(QtCore.QRectF(11, item.pos().y() - 10, self.width() / 2, 20),
                             int(QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft), name)
        for name, item in self.outputs.items():
            painter.drawText(QtCore.QRectF(self.width() / 2 - 11, item.pos().y() - 10, self.width() / 2, 20),
                             int(QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignRight), name)
        summary = self.summary()
        if summary:
            font.setItalic(True)
            painter.setFont(font)
            painter.setPen(palette.color(QtGui.QPalette.ColorRole.PlaceholderText))
            metrics = QtGui.QFontMetricsF(font)
            painter.drawText(QtCore.QRectF(8, self.height - self.FOOT, self.width() - 16, self.FOOT - 2),
                             int(QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft),
                             metrics.elidedText(summary, QtCore.Qt.TextElideMode.ElideRight, self.width() - 16))

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 (Qt name)
        scene = self.scene()
        if self.block.structure and isinstance(scene, RoutineScene):
            scene.structure_requested.emit(self.node)  # (its diagram opened)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def itemChange(self, change, value):  # noqa: N802 (Qt name)
        if change == QtWidgets.QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.node.x, self.node.y = float(self.pos().x()), float(self.pos().y())
            for wire in self.wires:
                wire.adjust()
            scene = self.scene()
            if isinstance(scene, RoutineScene):
                scene.moved()
        return super().itemChange(change, value)


class WireItem(QtWidgets.QGraphicsPathItem):
    """A wire from an output to an input, in the colour of what flows along it."""

    def __init__(self, wire: Wire, source: PortItem, target: PortItem):
        super().__init__()
        self.wire, self.source, self.target = wire, source, target
        self.setZValue(0)
        self.setFlag(QtWidgets.QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setAcceptHoverEvents(True)
        self._hover = False
        self.setToolTip(f"{TYPES[source.port.types[0]]}: {source.node_item.block.title} “{source.port.name}” → "
                        f"{target.node_item.block.title} “{target.port.name}”")
        source.node_item.wires.append(self)
        target.node_item.wires.append(self)
        self.adjust()

    def adjust(self) -> None:
        self.setPath(wire_path(self.source.scenePos(), self.target.scenePos()))

    def detach(self) -> None:
        for end in (self.source, self.target):
            if self in end.node_item.wires:
                end.node_item.wires.remove(self)

    def shape(self) -> QtGui.QPainterPath:
        stroker = QtGui.QPainterPathStroker()
        stroker.setWidth(10)
        return stroker.createStroke(self.path())

    def paint(self, painter, option, widget=None) -> None:
        selected = bool(option.state & QtWidgets.QStyle.StateFlag.State_Selected)
        width = 4.2 if (selected or self._hover) else 2.4
        colour = self.source.colour.lighter(130) if selected else self.source.colour
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        if self.source.port.types[0] == LIST:  # (a list: a double wire)
            painter.setPen(QtGui.QPen(colour, width + 3.0, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap))
            painter.drawPath(self.path())
            base = (widget.palette() if widget is not None else QtWidgets.QApplication.palette()).color(
                QtGui.QPalette.ColorRole.Base)
            painter.setPen(QtGui.QPen(base, max(1.0, width - 1.2), QtCore.Qt.PenStyle.DashLine if selected
                                      else QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap))
            painter.drawPath(self.path())
            return
        painter.setPen(QtGui.QPen(colour, width, QtCore.Qt.PenStyle.DashLine if selected else QtCore.Qt.PenStyle.SolidLine,
                                  QtCore.Qt.PenCapStyle.RoundCap))
        painter.drawPath(self.path())

    def hoverEnterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()

    def hoverLeaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()


# ---------------------------------------------------------------- the diagram
class RoutineScene(QtWidgets.QGraphicsScene):
    """The diagram of a routine: its blocks and wires, drawn and edited with the mouse."""

    edited = QtCore.Signal()               # (the routine changed)
    node_selected = QtCore.Signal(object)  # (the Node selected, or None)
    message = QtCore.Signal(str)           # (a wire refused, and why)
    structure_requested = QtCore.Signal(object)  # (a loop's or subroutine's Node: its diagram to open)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSceneRect(-3000, -2000, 8000, 5000)
        self.routine = Routine()
        self.node_items: dict[int, NodeItem] = {}
        self.wire_items: list[WireItem] = []
        self._start: PortItem | None = None      # (the port a wire being drawn starts from)
        self._loose: QtWidgets.QGraphicsPathItem | None = None
        self._lit: PortItem | None = None
        self.selectionChanged.connect(self._selection)

    # ------------------------------------------------------------ building
    def set_routine(self, routine: Routine) -> None:
        self.clearSelection()
        for item in list(self.node_items.values()) + list(self.wire_items):
            self.removeItem(item)
        self.node_items.clear()
        self.wire_items.clear()
        self.routine = routine
        for node in routine.nodes.values():
            self._node_item(node)
        for wire in routine.wires:
            self._wire_item(wire)
        self.node_selected.emit(None)

    def _node_item(self, node: Node) -> NodeItem:
        item = NodeItem(node)
        self.addItem(item)
        self.node_items[node.id] = item
        return item

    def _wire_item(self, wire: Wire) -> WireItem:
        source = self.node_items[wire.source].outputs[wire.output]
        target = self.node_items[wire.target].inputs[wire.input]
        item = WireItem(wire, source, target)
        self.addItem(item)
        self.wire_items.append(item)
        return item

    def add_block(self, key: str, pos: QtCore.QPointF, params: dict | None = None) -> NodeItem | None:
        try:
            node = self.routine.add(key, round(pos.x()), round(pos.y()), params)
        except RoutineError as error:  # (e.g. a loop's block outside a loop)
            self.message.emit(str(error))
            return None
        item = self._node_item(node)
        self.clearSelection()
        item.setSelected(True)
        self.edited.emit()
        return item

    def connect_ports(self, a: PortItem, b: PortItem) -> WireItem | None:
        """Wire the output among ``a``, ``b`` into the input (None, and a message, if it cannot be)."""
        source, target = (a, b) if a.output else (b, a)
        if source.output == target.output:
            self.message.emit("Wire an output (right side of a block) to an input (left side of another)")
            return None
        reason = self.routine.can_connect(source.node_item.node.id, source.port.name, target.node_item.node.id,
                                          target.port.name)
        if reason:
            self.message.emit(reason)
            return None
        old = self.routine.wire_into(target.node_item.node.id, target.port.name)
        if old is not None:
            self._remove_wire_item(old)
        wire = self.routine.connect(source.node_item.node.id, source.port.name, target.node_item.node.id,
                                    target.port.name)
        item = self._wire_item(wire)
        self.edited.emit()
        return item

    def _remove_wire_item(self, wire: Wire) -> None:
        for item in list(self.wire_items):
            if item.wire == wire:
                item.detach()
                self.wire_items.remove(item)
                self.removeItem(item)
        self.routine.disconnect(wire)

    def delete_selected(self) -> int:
        """Remove the blocks and wires selected; how many."""
        count = 0
        for item in [i for i in self.selectedItems() if isinstance(i, WireItem)]:
            self._remove_wire_item(item.wire)
            count += 1
        for item in [i for i in self.selectedItems() if isinstance(i, NodeItem)]:
            for wire in list(item.wires):
                self._remove_wire_item(wire.wire)
            self.routine.remove(item.node.id)
            self.node_items.pop(item.node.id, None)
            self.removeItem(item)
            count += 1
        if count:
            self.edited.emit()
            self.node_selected.emit(None)
        return count

    def duplicate_selected(self) -> list[NodeItem]:
        """Copies of the blocks selected (their settings, not their wires), beside them."""
        made = []
        for item in [i for i in self.selectedItems() if isinstance(i, NodeItem)]:
            made.append((item.node.block, dict(item.node.params), item.pos() + QtCore.QPointF(30, 30)))
        if not made:
            return []
        self.clearSelection()
        items = []
        for block, params, pos in made:
            if block in ("loop_iteration", "loop_next", "sub_input", "sub_output", "files"):
                continue  # (one of each in a diagram)
            node = self.routine.add(block, round(pos.x()), round(pos.y()), params)
            item = self._node_item(node)
            item.setSelected(True)
            items.append(item)
        self.edited.emit()
        return items

    def refresh_node(self, node_id: int) -> None:
        if node_id in self.node_items:
            self.node_items[node_id].refresh()

    def moved(self) -> None:
        self.edited.emit()

    def _selection(self) -> None:
        try:
            nodes = [i for i in self.selectedItems() if isinstance(i, NodeItem)]
        except RuntimeError:  # (the scene is being deleted)
            return
        self.node_selected.emit(nodes[0].node if len(nodes) == 1 else None)

    # ------------------------------------------------------------ wiring with the mouse
    def _port_at(self, pos: QtCore.QPointF) -> PortItem | None:
        for item in self.items(pos):
            if isinstance(item, PortItem):
                return item
        return None

    def _fits(self, start: PortItem, other: PortItem | None) -> bool:
        if other is None or other.output == start.output or other.node_item is start.node_item:
            return False
        source, target = (start, other) if start.output else (other, start)
        return not self.routine.can_connect(source.node_item.node.id, source.port.name, target.node_item.node.id,
                                            target.port.name)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt name)
        port = self._port_at(event.scenePos()) if event.button() == QtCore.Qt.MouseButton.LeftButton else None
        if port is None:
            super().mousePressEvent(event)
            return
        start = port
        if not port.output:  # an input: its wire picked up (dragged away: unwired), else a wire drawn from it
            wire = self.routine.wire_into(port.node_item.node.id, port.port.name)
            if wire is not None:
                start = self.node_items[wire.source].outputs[wire.output]
                self._remove_wire_item(wire)
                self.edited.emit()
        self._start = start
        self._loose = QtWidgets.QGraphicsPathItem()
        self._loose.setPen(QtGui.QPen(start.colour, 2.0, QtCore.Qt.PenStyle.DashLine))
        self._loose.setZValue(3)
        self.addItem(self._loose)
        self._draw_loose(event.scenePos())
        event.accept()

    def _draw_loose(self, pos: QtCore.QPointF) -> None:
        if self._start is None or self._loose is None:
            return
        target = self._port_at(pos)
        fits = self._fits(self._start, target)
        if self._lit is not None and self._lit is not target:
            self._lit.highlight(False)
            self._lit = None
        end = pos
        if fits:
            target.highlight(True)
            self._lit = target
            end = target.scenePos()
        a, b = (self._start.scenePos(), end) if self._start.output else (end, self._start.scenePos())
        self._loose.setPath(wire_path(a, b))

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._start is not None:
            self._draw_loose(event.scenePos())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._start is None:
            super().mouseReleaseEvent(event)
            return
        target = self._port_at(event.scenePos())
        start = self._start
        self._start = None
        if self._loose is not None:
            self.removeItem(self._loose)
            self._loose = None
        if self._lit is not None:
            self._lit.highlight(False)
            self._lit = None
        if target is not None and target is not start:
            self.connect_ports(start, target)
        event.accept()

    # ------------------------------------------------------------ blocks dropped from the palette
    def dragEnterEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event) -> None:  # noqa: N802
        if event.mimeData().hasFormat(MIME):
            key = bytes(event.mimeData().data(MIME)).decode("utf-8")
            if key in BLOCKS:
                self.add_block(key, event.scenePos() - QtCore.QPointF(NodeItem.WIDTH / 2, 12))
            event.acceptProposedAction()
        else:
            super().dropEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (QtCore.Qt.Key.Key_Delete, QtCore.Qt.Key.Key_Backspace) and self.focusItem() is None:
            if self.delete_selected():
                event.accept()
                return
        super().keyPressEvent(event)

    def drawBackground(self, painter: QtGui.QPainter, rect: QtCore.QRectF) -> None:  # noqa: N802
        palette = QtWidgets.QApplication.palette()
        base = palette.color(QtGui.QPalette.ColorRole.Base)
        painter.fillRect(rect, base)
        text = palette.color(QtGui.QPalette.ColorRole.Text)
        for step, share in ((20, 0.06), (100, 0.13)):
            colour = QtGui.QColor(base)
            colour.setRedF(base.redF() + (text.redF() - base.redF()) * share)
            colour.setGreenF(base.greenF() + (text.greenF() - base.greenF()) * share)
            colour.setBlueF(base.blueF() + (text.blueF() - base.blueF()) * share)
            painter.setPen(QtGui.QPen(colour, 0))
            left, top = int(rect.left()) - int(rect.left()) % step, int(rect.top()) - int(rect.top()) % step
            lines = [QtCore.QLineF(x, rect.top(), x, rect.bottom()) for x in range(left, int(rect.right()) + 1, step)]
            lines += [QtCore.QLineF(rect.left(), y, rect.right(), y) for y in range(top, int(rect.bottom()) + 1, step)]
            painter.drawLines(lines)


def touchpad_scroll(event: QtGui.QWheelEvent) -> bool:
    """Whether ``event`` comes from two fingers moving on a touchpad (or a Magic Mouse), not from a mouse wheel: macOS
    gives such a scroll its phases (begin, update, end, momentum), Linux its distance in pixels or the touchpad as its
    device.  A wheel's notch has none of these.  Windows: never (its touchpads scroll as a wheel there; the view as
    before)."""
    if portable.WINDOWS:
        return False
    if event.phase() != QtCore.Qt.ScrollPhase.NoScrollPhase:
        return True
    device = event.device()
    if device is not None and device.type() == QtGui.QInputDevice.DeviceType.TouchPad:
        return True
    return not portable.MAC and not event.pixelDelta().isNull()  # (macOS: a wheel has pixels too)


class RoutineView(QtWidgets.QGraphicsView):
    """The diagram's view: the wheel zooms (about the mouse), the middle button pans, a rubber band selects.  On a
    touchpad (no middle button — a Mac's, a laptop's; user's wish: the program runs on macOS and Linux too) two fingers
    pan, a pinch or Ctrl (⌘) with two fingers zooms."""

    def __init__(self, scene: RoutineScene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.TextAntialiasing)
        self.setDragMode(QtWidgets.QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QtWidgets.QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setViewportUpdateMode(QtWidgets.QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setAcceptDrops(True)
        self._pan: QtCore.QPoint | None = None

    def zoom(self, factor: float) -> None:
        scale = self.transform().m11() * factor
        if 0.2 <= scale <= 3.0:
            self.scale(factor, factor)

    def wheelEvent(self, event) -> None:  # noqa: N802
        if touchpad_scroll(event) and not event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier:
            self.pan(event.pixelDelta() if not event.pixelDelta().isNull() else event.angleDelta() / 4)
            event.accept()
            return
        steps = event.angleDelta().y() / 120.0
        if steps:
            self.zoom(1.15 ** steps)
        event.accept()

    def pan(self, delta: QtCore.QPoint) -> None:
        """The diagram moved by ``delta`` pixels (with the fingers or the mouse)."""
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
        self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())

    def viewportEvent(self, event) -> bool:  # noqa: N802
        if (event.type() == QtCore.QEvent.Type.NativeGesture
                and event.gestureType() == QtCore.Qt.NativeGestureType.ZoomNativeGesture):  # a pinch on a touchpad
            self.zoom(1.0 + event.value())
            event.accept()
            return True
        return super().viewportEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == QtCore.Qt.MouseButton.MiddleButton:
            self._pan = event.position().toPoint()
            self.viewport().setCursor(QtCore.Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._pan is not None:
            delta = event.position().toPoint() - self._pan
            self._pan = event.position().toPoint()
            self.pan(delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == QtCore.Qt.MouseButton.MiddleButton and self._pan is not None:
            self._pan = None
            self.viewport().unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def fit(self) -> None:
        """The whole diagram in view (not enlarged beyond its own size)."""
        scene = self.scene()
        items = [i for i in scene.items() if isinstance(i, NodeItem)]
        if not items:
            self.resetTransform()
            self.centerOn(0, 0)
            return
        rect = items[0].sceneBoundingRect()
        for item in items[1:]:
            rect = rect.united(item.sceneBoundingRect())
        rect.adjust(-60, -60, 60, 60)
        area = self.viewport().rect()
        scale = min(area.width() / rect.width(), area.height() / rect.height()) if rect.width() and rect.height() else 1
        self.resetTransform()
        scale = min(1.0, max(0.35, scale))  # (never enlarged; never too small to read)
        self.scale(scale, scale)
        self.centerOn(rect.center())

    def centre(self) -> QtCore.QPointF:
        return self.mapToScene(self.viewport().rect().center())


# ---------------------------------------------------------------- the palette of blocks
class BlockTree(QtWidgets.QTreeWidget):
    """The blocks by category: dragged onto the diagram; Enter on one: :attr:`entered`."""

    entered = QtCore.Signal(object)  # (the item chosen with Enter)

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt name)
        if event.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter) and self.currentItem() is not None:
            self.entered.emit(self.currentItem())
            event.accept()
            return
        super().keyPressEvent(event)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.DragOnly)
        self.setIconSize(QtCore.QSize(12, 12))
        self.categories: dict[str, QtWidgets.QTreeWidgetItem] = {}
        self.kind = "top"
        self._words: list[str] = []
        for category in CATEGORIES:
            top = QtWidgets.QTreeWidgetItem([category])
            font = top.font(0)
            font.setBold(True)
            top.setFont(0, font)
            top.setIcon(0, _swatch(CATEGORY_COLOURS[category]))
            top.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
            self.addTopLevelItem(top)
            self.categories[category] = top
        for block in BLOCKS.values():
            item = QtWidgets.QTreeWidgetItem([block.title])
            item.setData(0, QtCore.Qt.ItemDataRole.UserRole, block.key)
            item.setToolTip(0, block.description)
            item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable
                          | QtCore.Qt.ItemFlag.ItemIsDragEnabled)
            self.categories[block.category].addChild(item)
        self.expandAll()

    def mimeTypes(self) -> list[str]:  # noqa: N802 (Qt name)
        return [MIME]

    def mimeData(self, items) -> QtCore.QMimeData:  # noqa: N802
        data = QtCore.QMimeData()
        keys = [i.data(0, QtCore.Qt.ItemDataRole.UserRole) for i in items if i.data(0, QtCore.Qt.ItemDataRole.UserRole)]
        if keys:
            data.setData(MIME, QtCore.QByteArray(str(keys[0]).encode("utf-8")))
        return data

    def set_kind(self, kind: str) -> None:
        """Only the blocks a diagram of ``kind`` takes ("top": the routine; "loop", "sub": a loop's, a subroutine's)."""
        self.kind = kind
        self.filter(" ".join(self._words))

    def filter(self, text: str) -> None:
        words = text.lower().split()
        self._words = words
        for top in self.categories.values():
            shown = 0
            for index in range(top.childCount()):
                child = top.child(index)
                block = BLOCKS[child.data(0, QtCore.Qt.ItemDataRole.UserRole)]
                haystack = f"{block.title} {block.description} {block.category}".lower()
                allowed = (not block.context or block.context == self.kind) and not (block.key == "files"
                                                                                      and self.kind != "top")
                hide = not allowed or (bool(words) and not all(w in haystack for w in words))
                child.setHidden(hide)
                shown += not hide
            top.setHidden(shown == 0)


def _swatch(colour: str) -> QtGui.QIcon:
    pixmap = QtGui.QPixmap(12, 12)
    pixmap.fill(QtGui.QColor(colour))
    return QtGui.QIcon(pixmap)


class BlockPalette(QtWidgets.QWidget):
    """A search box and the blocks; double-click (or Enter) adds the block to the diagram."""

    add_requested = QtCore.Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        title = QtWidgets.QLabel("<b>Blocks</b> — drag them onto the diagram")
        title.setWordWrap(True)
        layout.addWidget(title)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Find a block")
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)
        self.tree = BlockTree()
        layout.addWidget(self.tree, 1)
        legend = QtWidgets.QLabel("Wires: " + "  ".join(f"<span style='color:{TYPE_COLOURS[k]}'>●</span> {v}"
                                                         for k, v in TYPES.items()))
        legend.setWordWrap(True)
        legend.setToolTip("The colour of a port and of its wires: what flows along them")
        layout.addWidget(legend)
        self.search.textChanged.connect(self.tree.filter)
        # A double-click adds the block once (user's wish: two were added — on Windows a double-click also activates
        # the item, and both were connected); Enter: the tree's own key, not Qt's activation either.
        self.tree.itemDoubleClicked.connect(self._chosen)
        self.tree.entered.connect(self._chosen)

    def _chosen(self, item, _column=0) -> None:
        key = item.data(0, QtCore.Qt.ItemDataRole.UserRole)
        if key:
            self.add_requested.emit(str(key))


# ---------------------------------------------------------------- the settings of a block
class ParamsPanel(QtWidgets.QScrollArea):
    """The settings of the block selected (a change: at once in the routine)."""

    changed = QtCore.Signal(int)  # (the id of the block changed)
    body_requested = QtCore.Signal(object)  # (a loop's or subroutine's Node: its diagram to open)

    PREVIEW_MOST = 500  # files listed at most in the Files block's "Runs on" (a large folder: the first ones)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.node: Node | None = None
        self.widgets: dict[str, QtWidgets.QWidget] = {}
        self.kind = "top"
        # The files selected in the data browser (the routine editor's), shown in the Files block's settings
        self.selected_files: Callable[[], list] | None = None
        self._form: QtWidgets.QFormLayout | None = None
        self._preview: QtWidgets.QListWidget | None = None
        self._preview_note: QtWidgets.QLabel | None = None
        self.show_node(None)

    def show_node(self, node: Node | None) -> None:
        self.node = node
        self.widgets = {}
        self._form = self._preview = self._preview_note = None
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        if node is None:
            hint = QtWidgets.QLabel({
                "top": "Select a block to see its settings.<br><br>Start with a <b>Files</b> block (Inputs), read the "
                       "data, add the tools, end with an output (Outputs); wire each output (right) to the next input "
                       "(left).",
                "loop": "Select a block to see its settings.<br><br>Draw what one iteration does: from <b>Loop "
                        "iteration</b> (its Value, Item, Extra, Index) to <b>Loop next</b> (the next Value, what to "
                        "Collect, Continue).",
                "sub": "Select a block to see its settings.<br><br>Draw what the subroutine does: from <b>Subroutine "
                       "inputs</b> (In 1–3) to <b>Subroutine outputs</b> (Out 1–2)."}.get(self.kind, ""))
            hint.setTextFormat(QtCore.Qt.TextFormat.RichText)
            hint.setWordWrap(True)
            layout.addWidget(hint)
            layout.addStretch(1)
            self.setWidget(page)
            return
        block = BLOCKS[node.block]
        title = QtWidgets.QLabel(f"<b>{block.title}</b> <span style='color:{CATEGORY_COLOURS[block.category]}'>"
                                 f"({block.category})</span> #{node.id}")
        layout.addWidget(title)
        text = QtWidgets.QLabel(block.description)
        text.setWordWrap(True)
        layout.addWidget(text)
        if block.inputs or block.outputs:
            ports = QtWidgets.QLabel("In: " + (", ".join(f"{p.name} ({' or '.join(TYPES[t] for t in p.types)})"
                                                         for p in block.inputs) or "—")
                                     + "<br>Out: " + (", ".join(f"{p.name} ({TYPES[p.types[0]]})"
                                                                for p in block.outputs) or "—"))
            ports.setWordWrap(True)
            ports.setStyleSheet("color:#555;")
            layout.addWidget(ports)
        form = QtWidgets.QFormLayout()
        for param in block.params:
            widget = self._editor(param, node.params.get(param.key, param.default))
            if param.tip:
                widget.setToolTip(param.tip)
            self.widgets[param.key] = widget
            form.addRow(param.label + ":", widget)
        self._form = form
        if node.block == "files":
            self._add_files_preview(form)
        layout.addLayout(form)
        layout.addStretch(1)
        self.setWidget(page)
        if node.block == "files":
            self.refresh_files()

    def _set(self, key: str, value) -> None:
        if self.node is None:
            return
        param = BLOCKS[self.node.block].param(key)
        self.node.params[key] = param.valid(value)
        self.changed.emit(self.node.id)
        if self.node.block == "files":
            self.refresh_files()

    # ------------------------------------------------------------ the Files block: the files it runs on
    def _add_files_preview(self, form: QtWidgets.QFormLayout) -> None:
        """The Files block's settings: under them, the files the routine runs on — those selected in the data browser
        now (as they are selected there), or the folder's files its mask takes (user's wish: the files selected did
        not show, "Files listed" being only for the files listed by hand)."""
        holder = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        self._preview_note = QtWidgets.QLabel()
        self._preview_note.setWordWrap(True)
        self._preview = QtWidgets.QListWidget()
        self._preview.setMaximumHeight(170)
        self._preview.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self._preview.setToolTip("The files the routine runs on, in this order (hold the mouse over one: its folder)")
        column.addWidget(self._preview_note)
        column.addWidget(self._preview)
        form.addRow("Runs on:", holder)

    def refresh_files(self) -> None:
        """The Files block's settings as its source wants them — the files listed by hand (Add files...), or the files
        selected in the data browser now, or those of a folder (its folder, mask and subfolders) — and the files it
        runs on (again when other files are selected in the data browser)."""
        node, form = self.node, self._form
        if node is None or node.block != "files" or form is None or self._preview is None:
            return
        try:
            source = node.params.get("source", "browser")
            for key, wanted in (("files", "list"), ("folder", "folder"), ("mask", "folder"), ("subfolders", "folder")):
                if key in self.widgets:
                    form.setRowVisible(self.widgets[key], source == wanted)
            form.setRowVisible(self._preview.parentWidget(), source != "list")  # (the list itself shows them)
            if source == "list":
                return
            if source == "browser":
                paths = [Path(p) for p in (self.selected_files() if self.selected_files is not None else [])]
                note = (f"<b>{len(paths)} file(s)</b> selected in the data browser now — the files selected when "
                        "Run is pressed are taken" if paths else
                        "<b>No file selected</b> in the data browser: select the files there (click, Ctrl+click, "
                        "Shift+click) — they show here")
            else:
                from .routine_blocks import folder_files

                try:
                    paths, left_out = folder_files(node.params)
                    note = (f"<b>{len(paths)} file(s)</b> of the folder taken by the mask" if paths else
                            "<b>No file</b> of the folder taken by the mask")
                    if left_out:
                        note += (f"; {len(left_out)} of an ignored file type left out (File ▸ Representation "
                                 "Settings ▸ File Types — or name the type in the mask)")
                except ValueError as error:
                    paths, note = [], f"<b>{error}</b>"
            self._preview_note.setText(note + (f" (the first {self.PREVIEW_MOST} listed)"
                                               if len(paths) > self.PREVIEW_MOST else ""))
            self._preview.clear()
            for path in paths[:self.PREVIEW_MOST]:
                item = QtWidgets.QListWidgetItem(path.name)
                item.setToolTip(str(path))
                self._preview.addItem(item)
        except RuntimeError:  # (the panel changed meanwhile: another block shown)
            return

    def _editor(self, param: Param, value) -> QtWidgets.QWidget:
        key = param.key
        if param.kind == "int":
            widget = QtWidgets.QSpinBox()
            widget.setRange(int(max(param.minimum, -2_000_000_000)), int(min(param.maximum, 2_000_000_000)))
            widget.setValue(int(value))
            widget.setSuffix(param.suffix)
            widget.valueChanged.connect(lambda v, k=key: self._set(k, v))
            return widget
        if param.kind == "float":
            widget = QtWidgets.QDoubleSpinBox()
            widget.setDecimals(param.decimals)
            widget.setRange(param.minimum, param.maximum)
            widget.setValue(float(value))
            widget.setSuffix(param.suffix)
            widget.valueChanged.connect(lambda v, k=key: self._set(k, v))
            return widget
        if param.kind == "choice":
            widget = QtWidgets.QComboBox()
            for choice, text in (param.choices or {}).items():
                widget.addItem(text, choice)
            widget.setCurrentIndex(max(0, widget.findData(value)))
            widget.currentIndexChanged.connect(lambda _i, k=key, w=widget: self._set(k, w.currentData()))
            return widget
        if param.kind == "body":
            button = QtWidgets.QPushButton("Edit its diagram...")
            button.setAutoDefault(False)
            button.setToolTip("Draw what it does (or double-click the block)")
            button.clicked.connect(lambda: self.body_requested.emit(self.node))
            return button
        if param.kind == "colormap":
            from .colormaps import colormap_names

            widget = QtWidgets.QComboBox()
            if param.default == "(as set)":  # (the window's own palette)
                widget.addItem("(as set)")
            widget.addItems(colormap_names())
            widget.setCurrentIndex(max(0, widget.findText(str(value))))
            widget.currentTextChanged.connect(lambda t, k=key: self._set(k, t))
            return widget
        if param.kind == "bool":
            widget = QtWidgets.QCheckBox()
            widget.setChecked(bool(value))
            widget.toggled.connect(lambda v, k=key: self._set(k, v))
            return widget
        if param.kind in ("folder", "save_file"):
            holder = QtWidgets.QWidget()
            row = QtWidgets.QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            edit = QtWidgets.QLineEdit(str(value))
            edit.setPlaceholderText("(automatic)" if param.kind == "save_file" else "(next to each file)")
            edit.editingFinished.connect(lambda k=key, e=edit: self._set(k, e.text().strip()))
            browse = QtWidgets.QPushButton("Browse...")
            browse.setAutoDefault(False)  # (Enter in the field: no file dialog)
            browse.clicked.connect(lambda _=False, k=key, e=edit, kind=param.kind: self._browse(k, e, kind))
            row.addWidget(edit, 1)
            row.addWidget(browse)
            holder.edit = edit
            return holder
        if param.kind == "files":
            holder = QtWidgets.QWidget()
            column = QtWidgets.QVBoxLayout(holder)
            column.setContentsMargins(0, 0, 0, 0)
            listing = QtWidgets.QListWidget()
            listing.setMaximumHeight(130)
            listing.addItems([str(v) for v in value])
            buttons = QtWidgets.QHBoxLayout()
            add, remove, clear = (QtWidgets.QPushButton(t) for t in ("Add files...", "Remove", "Clear"))
            for button in (add, remove, clear):
                button.setAutoDefault(False)
                buttons.addWidget(button)
            column.addWidget(listing)
            column.addLayout(buttons)

            def store(k=key, w=listing):
                self._set(k, [w.item(i).text() for i in range(w.count())])

            def add_files():
                from ..io.registry import dialog_patterns, file_patterns

                patterns = " ".join(dialog_patterns(file_patterns()))  # (Linux: also in capitals)
                paths, _f = QtWidgets.QFileDialog.getOpenFileNames(
                    self, "Files of the routine", "", f"Supported files ({patterns});;All files (*)")
                listing.addItems(paths)
                store()

            add.clicked.connect(add_files)
            remove.clicked.connect(lambda: ([listing.takeItem(listing.row(i)) for i in listing.selectedItems()],
                                            store()))
            clear.clicked.connect(lambda: (listing.clear(), store()))
            holder.listing = listing
            return holder
        widget = QtWidgets.QLineEdit(str(value))  # text, quantity
        if param.kind == "quantity":
            widget.setPlaceholderText("e.g. 100 mV, -0.2, 5n")
        widget.editingFinished.connect(lambda k=key, w=widget: self._set(k, w.text()))
        return widget

    def _browse(self, key: str, edit: QtWidgets.QLineEdit, kind: str) -> None:
        if kind == "folder":
            path = QtWidgets.QFileDialog.getExistingDirectory(self, "Folder", edit.text())
        else:
            path, _f = QtWidgets.QFileDialog.getSaveFileName(self, "Table file", edit.text() or "routine table.csv",
                                                             "CSV files (*.csv);;All files (*)")
        if path:
            edit.setText(path)
            self._set(key, path)


# ---------------------------------------------------------------- running with a progress bar
def run_with_progress(parent: QtWidgets.QWidget, routine: Routine, selected=None, open_window=None, controls=None,
                      log=None, open_3d=None, limit: int | None = None) -> Report:
    """Run ``routine`` (its files counted first), a progress dialog with Stop in front.  Raises RoutineError."""
    files = files_of(routine, selected)
    if limit is not None:
        files = files[:max(1, limit)]
    dialog = QtWidgets.QProgressDialog("Starting...", "Stop", 0, max(1, len(files)), parent)
    dialog.setWindowTitle(f"Running “{routine.name}”")
    dialog.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
    dialog.setMinimumDuration(300)
    dialog.setMinimumWidth(420)

    def tell(index: int, count: int, path: Path, title: str) -> bool:
        dialog.setMaximum(max(1, count))
        dialog.setValue(index)
        dialog.setLabelText(f"{path.name}  ({index + 1} of {count})\n{title}")
        QtWidgets.QApplication.processEvents()
        return not dialog.wasCanceled()

    try:
        return run(routine, selected=selected, open_window=open_window, progress=tell, controls=controls, log=log,
                   open_3d=open_3d, limit=limit)
    finally:
        dialog.setValue(dialog.maximum())
        dialog.close()
        dialog.deleteLater()


# ---------------------------------------------------------------- the front panel
class FrontPanelDialog(QtWidgets.QDialog):
    """The values of the routine's controls (Number / Text / Yes-no / Choice / Folder control), asked when it runs."""

    def __init__(self, routine: Routine, parent=None):
        super().__init__(parent)
        from .routine_logic import CONTROLS, choices_of

        self.setWindowTitle(f"Front panel — {routine.name}")
        self.setMinimumWidth(420)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel("The values this run takes:"))
        form = QtWidgets.QFormLayout()
        self.getters: dict[int, callable] = {}
        self.widgets: dict[int, QtWidgets.QWidget] = {}
        for node in sorted((n for n in routine.nodes.values() if n.block in CONTROLS), key=lambda n: (n.y, n.x)):
            value = node.params.get("value")
            if node.block == "number_control":
                widget = QtWidgets.QDoubleSpinBox()
                widget.setDecimals(6)
                widget.setRange(-1e15, 1e15)
                widget.setValue(float(value))
                getter = widget.value
            elif node.block == "boolean_control":
                widget = QtWidgets.QCheckBox()
                widget.setChecked(bool(value))
                getter = widget.isChecked
            elif node.block == "choice_control":
                widget = QtWidgets.QComboBox()
                widget.addItems(choices_of(node.params) or [str(value)])
                widget.setCurrentIndex(max(0, widget.findText(str(value))))
                getter = widget.currentText
            elif node.block == "folder_control":
                widget = QtWidgets.QWidget()
                row = QtWidgets.QHBoxLayout(widget)
                row.setContentsMargins(0, 0, 0, 0)
                edit = QtWidgets.QLineEdit(str(value))
                browse = QtWidgets.QPushButton("Browse...")
                browse.setAutoDefault(False)
                browse.clicked.connect(lambda _=False, e=edit: e.setText(
                    QtWidgets.QFileDialog.getExistingDirectory(self, "Folder", e.text()) or e.text()))
                row.addWidget(edit, 1)
                row.addWidget(browse)
                getter = edit.text
            else:
                widget = QtWidgets.QLineEdit(str(value))
                getter = widget.text
            form.addRow(f"{node.params.get('label') or BLOCKS[node.block].title}:", widget)
            self.getters[node.id] = getter
            self.widgets[node.id] = widget
        layout.addLayout(form)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Run")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> dict:
        return {node_id: getter() for node_id, getter in self.getters.items()}


def controls_of(routine: Routine) -> list[Node]:
    from .routine_logic import CONTROLS

    return [n for n in routine.nodes.values() if n.block in CONTROLS]


# ---------------------------------------------------------------- a diagram with its blocks and settings
class DiagramPanel(QtWidgets.QWidget):
    """The blocks (left), the diagram (middle) and the settings of the block selected (right) — of a routine or of a
    loop's / subroutine's diagram (``kind``).  A loop's diagram opens in a window of its own (:class:`BodyEditor`)."""

    edited = QtCore.Signal()
    message = QtCore.Signal(str)

    def __init__(self, kind: str = "top", parent=None, side: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self.kind = kind
        self.scene = RoutineScene(self)
        self.view = RoutineView(self.scene)
        self.palette_panel = BlockPalette()
        self.palette_panel.tree.set_kind(kind)
        self.params = ParamsPanel()
        self.params.kind = kind
        self.params.show_node(None)
        self._added = 0
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        right = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        right.addWidget(self.params)
        if side is not None:
            right.addWidget(side)
            right.setSizes([480, 240])
        self.splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.palette_panel)
        self.splitter.addWidget(self.view)
        self.splitter.addWidget(right)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([230, 760, 310])
        layout.addWidget(self.splitter)
        self.scene.edited.connect(self.edited)
        self.scene.message.connect(self.message)
        self.scene.node_selected.connect(self.params.show_node)
        self.scene.structure_requested.connect(self.edit_structure)
        self.params.body_requested.connect(self.edit_structure)
        self.params.changed.connect(self._param_changed)
        self.palette_panel.add_requested.connect(self.add_block)

    @property
    def routine(self) -> Routine:
        return self.scene.routine

    def set_routine(self, routine: Routine) -> None:
        routine.kind = self.kind
        self.scene.set_routine(routine)
        self._added = 0
        QtCore.QTimer.singleShot(0, self, self.view.fit)

    def _param_changed(self, node_id: int) -> None:
        self.scene.refresh_node(node_id)
        self.edited.emit()

    def add_block(self, key: str) -> NodeItem | None:
        """``key`` added near the middle of the view (each one a little further: they do not cover each other)."""
        offset = QtCore.QPointF(24 * (self._added % 8), 24 * (self._added % 8))
        self._added += 1
        return self.scene.add_block(key, self.view.centre() - QtCore.QPointF(NodeItem.WIDTH / 2, 30) + offset)

    def edit_structure(self, node: Node | None) -> bool:
        """The diagram of a loop or a subroutine edited in a window of its own; True if changed (OK)."""
        if node is None or not BLOCKS[node.block].structure:
            return False
        editor = BodyEditor(node, self.window())
        accepted = editor.exec() == QtWidgets.QDialog.DialogCode.Accepted
        if accepted:
            node.params["body"] = editor.panel.routine.to_dict()
            self.scene.refresh_node(node.id)
            self.params.show_node(node)
            self.edited.emit()
        editor.deleteLater()
        return accepted


class BodyEditor(QtWidgets.QDialog):
    """The diagram of a loop or a subroutine (its Loop iteration / Loop next blocks — or Subroutine inputs / outputs —
    its ends), edited like the routine; OK keeps it.  A subroutine's diagram can be saved to a file and loaded in
    another routine."""

    def __init__(self, node: Node, parent=None):
        super().__init__(parent)
        block = BLOCKS[node.block]
        self.node = node
        self.kind = body_kind(block.structure)
        name = node.params.get("title") if node.block == "subroutine" else block.title
        self.setWindowTitle(f"{WINDOW_TITLE} — the diagram of {name} (block {node.id})")
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowType.WindowMinMaxButtonsHint)
        self.resize(1200, 720)
        layout = QtWidgets.QVBoxLayout(self)
        hint = QtWidgets.QLabel(
            "<b>Loop iteration</b> gives the value carried from the iteration before (Start the first time), the item "
            "(For each), Extra and the Index; <b>Loop next</b> takes the next value, what to collect (All) and "
            "Continue (false: stop)." if self.kind == "loop" else
            "<b>Subroutine inputs</b> gives In 1–3 (what is wired into the subroutine's block); <b>Subroutine "
            "outputs</b> takes Out 1–2.")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.panel = DiagramPanel(self.kind, self)
        layout.addWidget(self.panel, 1)
        self.status = QtWidgets.QLabel()
        self.status.setStyleSheet("color:#555;")
        layout.addWidget(self.status)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.btn_load = buttons.addButton("Load diagram...", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.btn_save = buttons.addButton("Save diagram...", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        for button in (self.btn_load, self.btn_save):
            button.setAutoDefault(False)
        self.btn_load.clicked.connect(self.load)
        self.btn_save.clicked.connect(self.save)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.panel.edited.connect(self._status)
        self.panel.message.connect(lambda text: self.status.setText(f"Not done: {text}"))
        self.panel.set_routine(Routine.from_dict(node.params.get("body") or {}, kind=self.kind))
        self._status()

    def _status(self) -> None:
        problems = self.panel.routine.problems()
        self.status.setText(f"{len(self.panel.routine.nodes)} block(s) — " + ("ready" if not problems else
                                                                              "; ".join(problems)))

    def load(self) -> None:
        path, _f = QtWidgets.QFileDialog.getOpenFileName(self, "Load a diagram", "", FILE_FILTER)
        if not path:
            return
        try:
            routine = Routine.load(path, kind=self.kind)
        except RoutineError as error:
            QtWidgets.QMessageBox.warning(self, "Load a diagram", str(error))
            return
        self.panel.set_routine(routine)
        self._status()

    def save(self) -> None:
        path, _f = QtWidgets.QFileDialog.getSaveFileName(self, "Save the diagram", f"diagram{EXTENSION}", FILE_FILTER)
        if path:
            if not path.lower().endswith(EXTENSION):
                path += EXTENSION
            self.panel.routine.save(path)


# ---------------------------------------------------------------- the editor
class RoutineEditor(QtWidgets.QDialog):
    """Programming interface ▸ Routine editor (see the module).  ``selected()``: the files selected in the data browser;
    ``open_window(dataset)``: shows data in a window of the workspace; ``open_3d(window)``: its 3D view."""

    def __init__(self, parent=None, selected=None, open_window=None, open_3d=None):
        super().__init__(parent)
        self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowType.WindowMinMaxButtonsHint)
        self.setModal(False)
        self.resize(1300, 800)
        self.selected, self.open_window, self.open_3d = selected, open_window, open_3d
        self.path: Path | None = None
        self.modified = False
        self.last_report: Report | None = None

        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("The checks and runs of the routine, and its probes and messages, are written "
                                    "here")
        side = QtWidgets.QWidget()
        side_layout = QtWidgets.QVBoxLayout(side)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.addWidget(QtWidgets.QLabel("<b>Messages</b>"))
        side_layout.addWidget(self.log)
        self.panel = DiagramPanel("top", self, side)
        self.scene, self.view = self.panel.scene, self.panel.view
        self.palette_panel, self.params = self.panel.palette_panel, self.panel.params
        self.params.selected_files = selected  # (the Files block's settings show them)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        self.toolbar = QtWidgets.QToolBar()
        self.toolbar.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        layout.addWidget(self.toolbar)
        self._actions()
        layout.addWidget(self.panel, 1)
        self.status = QtWidgets.QLabel()
        self.status.setStyleSheet("color:#555;")
        layout.addWidget(self.status)

        self.panel.edited.connect(self._edited)
        self.panel.message.connect(lambda text: self.tell(f"Not done: {text}"))
        self.set_routine(Routine())

    def _actions(self) -> None:
        style = self.style()
        icon = style.standardIcon
        pixmaps = QtWidgets.QStyle.StandardPixmap
        bar = self.toolbar

        def action(text: str, pixmap, slot, shortcut=None, tip: str = "") -> QtGui.QAction:
            act = bar.addAction(icon(pixmap) if pixmap is not None else QtGui.QIcon(), text, slot)
            if shortcut:
                act.setShortcut(QtGui.QKeySequence(shortcut))
                act.setShortcutContext(QtCore.Qt.ShortcutContext.WidgetWithChildrenShortcut)
                self.addAction(act)
            act.setToolTip(f"{tip or text} ({QtGui.QKeySequence(shortcut).toString()})" if shortcut else (tip or text))
            return act

        self.act_new = action("New", pixmaps.SP_FileIcon, self.new_routine, QtGui.QKeySequence.StandardKey.New,
                              "A new, empty routine")
        self.act_open = action("Open...", pixmaps.SP_DialogOpenButton, self.open_routine,
                               QtGui.QKeySequence.StandardKey.Open, "Open a routine saved before")
        self.act_save = action("Save", pixmaps.SP_DialogSaveButton, self.save, QtGui.QKeySequence.StandardKey.Save,
                               "Save the routine")
        self.act_save_as = action("Save As...", None, self.save_as, "Ctrl+Shift+S", "Save the routine in another file")
        examples = QtWidgets.QToolButton()
        examples.setText("Examples")
        examples.setToolTip("Routines to start from")
        examples.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QtWidgets.QMenu(examples)
        for name in EXAMPLES:
            menu.addAction(name, lambda n=name: self.load_example(n))
        examples.setMenu(menu)
        bar.addWidget(examples)
        bar.addSeparator()
        self.act_check = action("Check", pixmaps.SP_DialogApplyButton, self.check, None,
                                "Check that the routine can run (every input wired, a Files block, an output, the "
                                "diagrams of its loops)")
        self.act_test = action("Test on the first file", pixmaps.SP_MediaSeekForward,
                               lambda: self.run_routine(limit=1), "Shift+F5",
                               "Run the routine on its first file only (a test: see the probes and messages)")
        self.act_run = action("Run", pixmaps.SP_MediaPlay, self.run_routine, "F5",
                              "Run the routine on its files, one after the other")
        if portable.MAC:  # (⌘R and ⇧⌘R too: a Mac's F5 needs fn)
            self.act_run.setShortcuts([QtGui.QKeySequence("F5"), QtGui.QKeySequence("Ctrl+R")])
            self.act_test.setShortcuts([QtGui.QKeySequence("Shift+F5"), QtGui.QKeySequence("Ctrl+Shift+R")])
        bar.addSeparator()
        self.act_delete = action("Delete", pixmaps.SP_TrashIcon, self.scene.delete_selected, None,
                                 "Remove the blocks and wires selected (Delete)")
        self.act_duplicate = action("Duplicate", None, self.scene.duplicate_selected, "Ctrl+D",
                                    "Copies of the blocks selected, with their settings")
        self.act_fit = action("Fit", None, self.view.fit, "Ctrl+0", "The whole diagram in view")

    def browser_selection_changed(self) -> None:
        """Other files selected in the data browser: a Files block's settings shown list them at once."""
        self.params.refresh_files()

    def event(self, event) -> bool:  # (back in the editor: the files selected meanwhile shown)
        if event.type() == QtCore.QEvent.Type.WindowActivate:
            self.params.refresh_files()
        return super().event(event)

    # ------------------------------------------------------------ the routine
    def set_routine(self, routine: Routine, path: Path | None = None, modified: bool = False) -> None:
        self.panel.set_routine(routine)
        self.path = Path(path) if path else None
        self.modified = modified
        self._title()
        self._status()

    @property
    def routine(self) -> Routine:
        return self.panel.routine

    def _title(self) -> None:
        name = self.path.stem if self.path else self.routine.name
        self.setWindowTitle(f"{WINDOW_TITLE} — {name}{' *' if self.modified else ''}")

    def _status(self) -> None:
        routine = self.routine
        problems = routine.problems()
        controls = len(controls_of(routine))
        self.status.setText(f"{len(routine.nodes)} block(s), {len(routine.wires)} wire(s)"
                            + (f", {controls} control(s) on the front panel" if controls else "") + " — "
                            + ("ready to run" if not problems else f"{len(problems)} thing(s) to do before running "
                                                                    "(Check)"))

    def _edited(self) -> None:
        if not self.modified:
            self.modified = True
            self._title()
        self._status()

    def add_block(self, key: str) -> NodeItem | None:
        return self.panel.add_block(key)

    def tell(self, text: str) -> None:
        self.log.appendPlainText(f"{time.strftime('%H:%M:%S')}  {text}")
        QtWidgets.QApplication.processEvents()  # (a probe's message seen while the routine runs)

    def ask_to_save(self) -> bool:
        """The routine kept or let go (asked if it changed); False: cancelled."""
        if not self.modified or not self.routine.nodes:
            return True
        answer = QtWidgets.QMessageBox.question(
            self, WINDOW_TITLE, f"Save the changes of “{self.path.stem if self.path else self.routine.name}”?",
            QtWidgets.QMessageBox.StandardButton.Save | QtWidgets.QMessageBox.StandardButton.Discard
            | QtWidgets.QMessageBox.StandardButton.Cancel)
        if answer == QtWidgets.QMessageBox.StandardButton.Save:
            return self.save()
        return answer == QtWidgets.QMessageBox.StandardButton.Discard

    def new_routine(self) -> None:
        if self.ask_to_save():
            self.set_routine(Routine())

    def open_routine(self, path: str | Path | None = None) -> bool:
        if path is None:
            if not self.ask_to_save():
                return False
            path, _f = QtWidgets.QFileDialog.getOpenFileName(self, "Open routine", "", FILE_FILTER)
            if not path:
                return False
        try:
            routine = Routine.load(path, kind="top")
        except RoutineError as error:
            QtWidgets.QMessageBox.warning(self, "Open routine", f"{Path(path).name}:\n{error}")
            return False
        routine.name = Path(path).stem
        self.set_routine(routine, Path(path))
        self.tell(f"Opened {path}")
        return True

    def save(self) -> bool:
        if self.path is None:
            return self.save_as()
        try:
            self.routine.save(self.path)
        except OSError as error:
            QtWidgets.QMessageBox.warning(self, "Save routine", f"The routine could not be saved:\n{error}")
            return False
        self.modified = False
        self._title()
        self.tell(f"Saved {self.path}")
        return True

    def save_as(self) -> bool:
        start = str(self.path) if self.path else f"{self.routine.name}{EXTENSION}"
        path, _f = QtWidgets.QFileDialog.getSaveFileName(self, "Save routine", start, FILE_FILTER)
        if not path:
            return False
        if not path.lower().endswith(EXTENSION):
            path += EXTENSION
        self.path = Path(path)
        self.routine.name = self.path.stem
        return self.save()

    def load_example(self, name: str) -> None:
        if self.ask_to_save():
            self.set_routine(EXAMPLES[name](), None, modified=True)
            self.tell(f"Example “{name}”: set its blocks (click one; double-click a loop for its diagram), then Run")

    # ------------------------------------------------------------ checking and running
    def check(self) -> list[str]:
        problems = self.routine.problems()
        if problems:
            self.tell("Before running: " + "; ".join(problems))
        else:
            try:
                count = len(files_of(self.routine, self.selected))
            except ValueError as error:
                self.tell(f"Ready, but: {error}")
                return [str(error)]
            self.tell(f"Ready to run on {count} file(s)" if count else "Ready to run — but no file chosen yet "
                                                                      "(select files in the data browser, or set the "
                                                                      "Files block)")
        return problems

    def ask_controls(self) -> dict | None:
        """The front panel's values (asked if the routine has controls); None: cancelled."""
        if not controls_of(self.routine):
            return {}
        dialog = FrontPanelDialog(self.routine, self)
        try:
            return dialog.values() if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted else None
        finally:
            dialog.deleteLater()

    def run_routine(self, show_report: bool = True, controls: dict | None = None,
                    limit: int | None = None) -> Report | None:
        """Run the routine on its files (``limit``: only the first ones); the front panel asked first (``controls``:
        its values given), the result written in the messages (and shown, ``show_report``)."""
        if controls is None:
            controls = self.ask_controls()
            if controls is None:
                return None
        self.tell(f"Run{' (test on the first file)' if limit == 1 else ''}: “{self.routine.name}”")
        try:
            report = run_with_progress(self, self.routine, self.selected, self.open_window, controls, self.tell,
                                       self.open_3d, limit)
        except RoutineError as error:
            self.tell(f"Cannot run: {error}")
            if show_report:
                QtWidgets.QMessageBox.warning(self, WINDOW_TITLE, f"The routine cannot run:\n\n{error}")
            return None
        self.last_report = report
        for line in report.text().splitlines():
            self.tell(line)
        for path in report.written[:50]:
            self.tell(f"  written: {path}")
        if show_report:
            box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Information if not report.failed
                                        else QtWidgets.QMessageBox.Icon.Warning, WINDOW_TITLE, report.text(),
                                        parent=self)
            folder = report.written[0].parent if report.written else None
            show = box.addButton("Show the folder", QtWidgets.QMessageBox.ButtonRole.ActionRole) if folder else None
            box.addButton(QtWidgets.QMessageBox.StandardButton.Ok)
            box.exec()
            if show is not None and box.clickedButton() is show:
                QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(folder)))
        return report

    def showEvent(self, event) -> None:  # noqa: N802 (Qt name)
        super().showEvent(event)
        QtCore.QTimer.singleShot(0, self, self.view.fit)  # (its size known now)

    def reject(self) -> None:
        """Escape, or the window closed: the routine kept or let go first (asked if it changed)."""
        if self.ask_to_save():
            super().reject()
