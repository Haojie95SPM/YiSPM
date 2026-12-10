# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""View ▸ Customize Tool Bars (user's wish): the order of the tools of the Image and Curve tool bars, as you like it.

The tools are listed in their groups (a separator stands between two groups on the tool bar).  *Move Up* / *Move Down*
move the tool chosen within its group — past the group's end, into the next group —, or a whole group when a group is
chosen; *New Group* starts a group at the tool chosen; unticking a tool hides it from the tool bar (it stays in the
menus); *Default* gives the program's order back.  The layout is kept for the next start (:func:`layout_text`) and laid
out again on the rows of the tool bars.

A tool is known by :func:`tool_key` (its name; a button with a drop-down list: the name of the tool on it), so a layout
saved by one version of the program still fits the next: tools it does not know are left at their default places.
"""

from __future__ import annotations

import json

from PySide6 import QtCore, QtGui, QtWidgets

from . import language

KEY_ROLE = QtCore.Qt.ItemDataRole.UserRole + 1
VIEW_BUTTON = "view_button"  # objectName of the Top view / 3D view button


def _english(action: QtGui.QAction) -> str:
    """The action's name in English, whatever the language shown (File ▸ Settings ▸ Language): a layout saved in one
    language fits every other."""
    return (language.english_icon_text(action) or language.source_text(action)).replace("&", "")


def tool_key(action: QtGui.QAction) -> str:
    """The name a tool is known by in a saved layout: its text (in English); a button with a drop-down list: "list:"
    and the text of the tool on the button."""
    if isinstance(action, QtWidgets.QWidgetAction):
        widget = action.defaultWidget()
        default = widget.defaultAction() if isinstance(widget, QtWidgets.QToolButton) else None
        if default is not None:
            return "list:" + _english(default)
        return "widget:" + (widget.objectName() or widget.toolTip() or type(widget).__name__)
    return _english(action)


def tool_label(action: QtGui.QAction) -> str:
    """The name shown in the window ("…  ▾": a button with a drop-down list of tools)."""
    if isinstance(action, QtWidgets.QWidgetAction):
        widget = action.defaultWidget()
        default = widget.defaultAction() if isinstance(widget, QtWidgets.QToolButton) else None
        if default is not None:
            menu = widget.menu()
            others = [a.iconText() or a.text().replace("&", "") for a in (menu.actions() if menu else [])
                      if a is not default and not a.isSeparator()]
            name = (default.iconText() or default.text()).replace("&", "")
            return f"{name}  ▾  ({', '.join(others)})" if others else name
        if widget.objectName() == VIEW_BUTTON:
            return "Top view / 3D view  ▾"
        return widget.toolTip() or type(widget).__name__
    return (action.iconText() or action.text()).replace("&", "")


def tool_icon(action: QtGui.QAction) -> QtGui.QIcon:
    if isinstance(action, QtWidgets.QWidgetAction):
        widget = action.defaultWidget()
        if isinstance(widget, QtWidgets.QToolButton):
            default = widget.defaultAction()
            return default.icon() if default is not None else widget.icon()
        return QtGui.QIcon()
    return action.icon()


def layout_text(groups: list[list[QtGui.QAction]], hidden: list[QtGui.QAction]) -> str:
    """A layout as saved: the keys of the tools of each group, and of the hidden ones."""
    return json.dumps({"groups": [[tool_key(a) for a in group] for group in groups],
                       "hidden": [tool_key(a) for a in hidden]})


def ordered_groups(default: list[list[QtGui.QAction]], saved: str | None
                   ) -> tuple[list[list[QtGui.QAction]], list[QtGui.QAction]]:
    """The tools ``default`` (the program's groups) in the layout ``saved`` (:func:`layout_text`; None or unreadable:
    the default): (groups shown, hidden tools).  A tool the layout does not know (new in this version) goes at the end
    of its default group's place — the group holding the tool that came before it by default."""
    try:
        layout = json.loads(saved) if saved else None
    except ValueError:
        layout = None
    if not isinstance(layout, dict):
        return [list(group) for group in default], []
    by_key = {tool_key(a): a for group in default for a in group}
    groups: list[list[QtGui.QAction]] = []
    placed: set[str] = set()
    for keys in layout.get("groups", []):
        group = [by_key[k] for k in keys if k in by_key and k not in placed]
        placed.update(tool_key(a) for a in group)
        if group:
            groups.append(group)
    hidden = [by_key[k] for k in layout.get("hidden", []) if k in by_key and k not in placed]
    placed.update(tool_key(a) for a in hidden)
    for group in default:  # (tools new since the layout was saved: after the tool before them)
        previous = None
        for action in group:
            key = tool_key(action)
            if key not in placed:
                target = next((g for g in groups if previous in g), None) if previous is not None else None
                if target is None:
                    groups.append([action])
                else:
                    target.insert(target.index(previous) + 1, action)
                placed.add(key)
            previous = action
    return groups, hidden


class _ToolTree(QtWidgets.QTreeWidget):
    """The groups (top-level rows) and their tools (ticked: shown)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setIconSize(QtCore.QSize(20, 20))
        self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.actions_of: dict[str, QtGui.QAction] = {}

    def fill(self, groups: list[list[QtGui.QAction]], hidden: list[QtGui.QAction]) -> None:
        self.clear()
        self.actions_of = {}
        hidden_keys = {tool_key(a) for a in hidden}
        rows = [list(group) for group in groups]
        if hidden:
            rows.append(list(hidden))  # (hidden tools: in a last group, unticked)
        for group in rows:
            item = self._group_item()
            for action in group:
                key = tool_key(action)
                self.actions_of[key] = action
                child = QtWidgets.QTreeWidgetItem([tool_label(action)])
                child.setIcon(0, tool_icon(action))
                child.setData(0, KEY_ROLE, key)
                child.setFlags(child.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                child.setCheckState(0, QtCore.Qt.CheckState.Unchecked if key in hidden_keys
                                    else QtCore.Qt.CheckState.Checked)
                child.setToolTip(0, action.statusTip() or tool_label(action))
                item.addChild(child)
        self.renumber()
        self.expandAll()

    def _group_item(self, index: int | None = None) -> QtWidgets.QTreeWidgetItem:
        item = QtWidgets.QTreeWidgetItem([""])
        font = item.font(0)
        font.setBold(True)
        item.setFont(0, font)
        item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled | QtCore.Qt.ItemFlag.ItemIsSelectable)
        if index is None:
            self.addTopLevelItem(item)
        else:
            self.insertTopLevelItem(index, item)
        return item

    def renumber(self) -> None:
        """Group 1, 2, …; empty groups removed."""
        for index in reversed(range(self.topLevelItemCount())):
            if self.topLevelItem(index).childCount() == 0:
                self.takeTopLevelItem(index)
        for index in range(self.topLevelItemCount()):
            item = self.topLevelItem(index)
            item.setText(0, f"Group {index + 1}")

    def arrangement(self) -> tuple[list[list[QtGui.QAction]], list[QtGui.QAction]]:
        """(groups of the ticked tools, unticked tools)."""
        groups, hidden = [], []
        for index in range(self.topLevelItemCount()):
            item = self.topLevelItem(index)
            group = []
            for row in range(item.childCount()):
                child = item.child(row)
                action = self.actions_of[child.data(0, KEY_ROLE)]
                (group if child.checkState(0) == QtCore.Qt.CheckState.Checked else hidden).append(action)
            if group:
                groups.append(group)
        return groups, hidden

    # ------------------------------------------------------------- moves
    def move(self, step: int) -> None:
        """The tool chosen one place up (−1) or down (+1) — at the edge of its group, into the neighbouring one; a
        group chosen: the whole group."""
        item = self.currentItem()
        if item is None:
            return
        parent = item.parent()
        if parent is None:  # a group
            index = self.indexOfTopLevelItem(item)
            target = index + step
            if 0 <= target < self.topLevelItemCount():
                expanded = item.isExpanded()
                self.takeTopLevelItem(index)
                self.insertTopLevelItem(target, item)
                item.setExpanded(expanded)
                self.setCurrentItem(item)
            self.renumber()
            return
        row = parent.indexOfChild(item)
        group = self.indexOfTopLevelItem(parent)
        if 0 <= row + step < parent.childCount():
            parent.takeChild(row)
            parent.insertChild(row + step, item)
        else:  # (past the group's edge: into the next / previous group)
            neighbour = group + step
            if not 0 <= neighbour < self.topLevelItemCount():
                return
            parent.takeChild(row)
            other = self.topLevelItem(neighbour)
            other.insertChild(other.childCount() if step < 0 else 0, item)
            other.setExpanded(True)
        self.setCurrentItem(item)
        self.renumber()
        self.setCurrentItem(item)

    def new_group(self) -> None:
        """A new group starting at the tool chosen (it and the tools after it in its group)."""
        item = self.currentItem()
        if item is None or item.parent() is None:
            return
        parent = item.parent()
        row = parent.indexOfChild(item)
        if row == 0:
            return
        moved = [parent.takeChild(row) for _ in range(parent.childCount() - row)]
        group = self._group_item(self.indexOfTopLevelItem(parent) + 1)
        for child in moved:
            group.addChild(child)
        group.setExpanded(True)
        self.renumber()
        self.setCurrentItem(item)


class ToolBarsDialog(QtWidgets.QDialog):
    """View ▸ Customize Tool Bars (see the module): ``bars`` — {name: (default groups, current groups, hidden)}."""

    def __init__(self, bars: dict[str, tuple[list, list, list]], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Customize Tool Bars")
        self.defaults = {name: default for name, (default, _groups, _hidden) in bars.items()}
        self.tabs = QtWidgets.QTabWidget()
        self.trees: dict[str, _ToolTree] = {}
        for name, (_default, groups, hidden) in bars.items():
            tree = _ToolTree()
            tree.fill(groups, hidden)
            self.trees[name] = tree
            self.tabs.addTab(tree, name)
        note = QtWidgets.QLabel("Choose a tool (or a group) and move it; untick a tool to hide it from the tool bar "
                                "(it stays in the menus).  A separator stands between two groups.")
        note.setWordWrap(True)
        self.btn_up, self.btn_down = QtWidgets.QPushButton("Move Up"), QtWidgets.QPushButton("Move Down")
        self.btn_group = QtWidgets.QPushButton("New Group")
        self.btn_default = QtWidgets.QPushButton("Default")
        self.btn_up.setToolTip("The tool chosen one place up (into the group above at the top of its group); a group "
                               "chosen: the whole group")
        self.btn_down.setToolTip("The tool chosen one place down (into the group below at the end of its group)")
        self.btn_group.setToolTip("A new group from the tool chosen to the end of its group")
        self.btn_default.setToolTip("The program's order of this tool bar, every tool shown")
        self.btn_up.clicked.connect(lambda: self.tree().move(-1))
        self.btn_down.clicked.connect(lambda: self.tree().move(1))
        self.btn_group.clicked.connect(lambda: self.tree().new_group())
        self.btn_default.clicked.connect(self.reset)
        side = QtWidgets.QVBoxLayout()
        for button in (self.btn_up, self.btn_down, self.btn_group):
            side.addWidget(button)
        side.addStretch(1)
        side.addWidget(self.btn_default)
        middle = QtWidgets.QHBoxLayout()
        middle.addWidget(self.tabs, 1)
        middle.addLayout(side)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(note)
        layout.addLayout(middle, 1)
        layout.addWidget(buttons)
        self.resize(520, 620)

    def tree(self) -> _ToolTree:
        return self.trees[self.tabs.tabText(self.tabs.currentIndex())]

    def reset(self) -> None:
        name = self.tabs.tabText(self.tabs.currentIndex())
        self.trees[name].fill(self.defaults[name], [])

    def layouts(self) -> dict[str, tuple[list[list[QtGui.QAction]], list[QtGui.QAction]]]:
        """{name: (groups shown, hidden tools)} as arranged."""
        return {name: tree.arrangement() for name, tree in self.trees.items()}
