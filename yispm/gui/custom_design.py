# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""View ▸ Theme ▸ Custom design (user's wish): the colour of every part of the program chosen one by one — the windows
and dialogs, their fields, buttons and edges, the selection and links, the menu bar, the menus, the tool bars, the
status bar, the table headers, the tooltips — and the workspace's background: a colour, or a picture of the user's own
(filling, fitting, stretched, centred or tiled; as faint as wished).

The program keeps its own look — the system's style, its spacing, sizes and fonts, as with the Light and Dark themes —
only its colours change (user's wish): the design is Qt's palette (the whole program), the menu bar, menus, status
bar, headers and tooltips each given its own palette, the tool bars a style sheet of their own (their background, text,
pointed and chosen buttons — a widget with a style sheet takes no palette of its own; measured: every size stays the
same).  The parts the system's style draws in colours of its own (tabs, scroll bars,
the item pointed in a menu) follow the windows' colours.

* :class:`Design`: the colours of the parts (:data:`PARTS`), the workspace's picture — kept in the settings (JSON,
  :data:`SETTINGS_KEY`), saved to / loaded from a file (to take it to another computer).
* :data:`PRESETS`: designs to start from, each made from a few colours (:func:`derive`); every part then changeable.
* :func:`palette`, :func:`part_palette`, :func:`tool_bar_sheet`: the design as Qt sees it; :func:`apply_design` /
  :func:`clear_design` put it in use and take it away (called by :func:`.theme.apply_theme`), :func:`dress` gives a
  widget made later its colours (:class:`.theme.ThemeAdapter`, as each widget is polished).
* :class:`WorkspaceBackground`: the workspace's colour, or its picture drawn again in the workspace's size.
* :class:`DesignDialog`: the dialog (Apply shows the design in the whole program at once; Cancel goes back).

The graphs and maps keep their own colours (as copied and printed).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from . import watermark

SETTINGS_KEY = "view/custom_design"
FILE_MARK = "yispm_design"           # (in a design saved to a file)
DESIGN_FILTER = "YiSPM designs (*.json)"
PICTURE_FILTER = "Pictures (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp);;All files (*)"
DEFAULT_WORKSPACE = "#808080"        # the workspace's grey without a design
MAX_PICTURE_SIDE = 4096              # (a larger picture is reduced once when read: drawing it again stays quick)
BUTTON_WIDTH = 120                   # the colour buttons of the dialog

# The parts and their colours: (key, group, name, what it colours)
PARTS: tuple[tuple[str, str, str, str], ...] = (
    ("window", "Windows and dialogs", "Background", "The background of the windows, panels and dialogs"),
    ("window_text", "Windows and dialogs", "Text", "Their texts and labels (and the names of the tabs)"),
    ("base", "Windows and dialogs", "Fields, lists and tables",
     "The background of the input fields, lists, tables and the data browser"),
    ("alternate_base", "Windows and dialogs", "Alternate rows", "Every other row of the lists and tables that alternate"),
    ("text", "Windows and dialogs", "Text of fields and lists", "The text typed or listed in them"),
    ("placeholder", "Windows and dialogs", "Hints in empty fields",
     "The grey hint of an empty field (e.g. the search box's “Search tools and manual”)"),
    ("button", "Windows and dialogs", "Buttons", "Push buttons, drop-down lists and the arrows of the number fields"),
    ("button_text", "Windows and dialogs", "Button text", "The text of the buttons and drop-down lists"),
    ("disabled_text", "Windows and dialogs", "Unavailable text", "The greyed text of what cannot be used now"),
    ("bright_text", "Windows and dialogs", "Bright text", "Text that must stand out on a dark part (some controls)"),
    ("highlight", "Selection and links", "Selection", "Selected items, rows and text"),
    ("highlighted_text", "Selection and links", "Selected text", "The text of what is selected"),
    ("accent", "Selection and links", "Accent",
     "Ticked boxes, chosen radio buttons, sliders, progress bars, the default button"),
    ("link", "Selection and links", "Links", "The links of the texts (e.g. in the user manual's side panel)"),
    ("link_visited", "Selection and links", "Visited links", "The links already followed"),
    ("light", "Edges and frames", "Light edges", "The lit edges of raised frames (the controls that draw them)"),
    ("mid", "Edges and frames", "Frames", "Frame lines (the controls that draw them)"),
    ("dark", "Edges and frames", "Dark edges", "The shaded edges of frames (the controls that draw them)"),
    ("shadow", "Edges and frames", "Shadows", "The darkest edges (the controls that draw them)"),
    ("menubar_bg", "Menu bar", "Background", "The bar of the menus (File, Edit, View...)"),
    ("menubar_text", "Menu bar", "Text", "The names of the menus"),
    ("menu_bg", "Menus", "Background", "The lists that drop down from the menu bar, and the context menus"),
    ("menu_text", "Menus", "Text", "The names of the menu items"),
    ("menu_disabled", "Menus", "Unavailable items", "Items that cannot be used for the active window"),
    ("toolbar_bg", "Tool bars", "Background", "The main, Image and Curve tool bars"),
    ("toolbar_text", "Tool bars", "Text", "Their labels (e.g. “Image:”) and the tools shown as text"),
    ("toolbar_hover", "Tool bars", "Pointed button", "The tool button under the mouse"),
    ("toolbar_checked", "Tool bars", "Chosen / pressed button", "The tool in use, or a tool button pressed"),
    ("statusbar_bg", "Status bar", "Background", "The bar at the bottom of the program"),
    ("statusbar_text", "Status bar", "Text", "Its messages"),
    ("header_bg", "Table headers", "Background", "The headers of the columns and rows of tables and lists"),
    ("header_text", "Table headers", "Text", "Their text"),
    ("tooltip_bg", "Tooltips", "Background", "The notes shown when the mouse rests on a button or field"),
    ("tooltip_text", "Tooltips", "Text", "Their text"),
    ("workspace_bg", "Workspace", "Background colour",
     "The workspace behind the data windows (around or under its picture, if one is chosen)"),
)
PART_KEYS = tuple(key for key, *_rest in PARTS)
# The parts in the program's palette
PALETTE_ROLES = {"window": "Window", "window_text": "WindowText", "base": "Base", "alternate_base": "AlternateBase",
                 "text": "Text", "placeholder": "PlaceholderText", "button": "Button", "button_text": "ButtonText",
                 "bright_text": "BrightText", "highlight": "Highlight", "highlighted_text": "HighlightedText",
                 "accent": "Accent", "link": "Link", "link_visited": "LinkVisited", "light": "Light", "mid": "Mid",
                 "dark": "Dark", "shadow": "Shadow", "tooltip_bg": "ToolTipBase", "tooltip_text": "ToolTipText"}
# The widgets given a palette of their own: (class, background part, text part, background filled, roles coloured)
_BACK = ("Window", "Button")
WIDGET_PARTS = (("QMenuBar", "menubar_bg", "menubar_text", True, _BACK),
                ("QMenu", "menu_bg", "menu_text", False, ("Window", "Base", "Button")),
                ("QToolBar", "toolbar_bg", "toolbar_text", False, ()),  # (its style sheet: tool_bar_sheet)
                ("QStatusBar", "statusbar_bg", "statusbar_text", True, _BACK),
                ("QHeaderView", "header_bg", "header_text", False, ("Window", "Base", "Button")),
                ("QTipLabel", "tooltip_bg", "tooltip_text", False, ("Window", "ToolTipBase")))
DRESSED = "yispm_design_fill"         # (a widget given its colours: its own "background filled" kept, given back)
OWN_SHEET = "yispm_design_own_sheet"  # (a tool bar's own style sheet, given back)
# The pages of the dialog: their groups of parts
PAGES = (("Windows and controls", ("Windows and dialogs", "Selection and links", "Edges and frames")),
         ("Menus and bars", ("Menu bar", "Menus", "Tool bars", "Status bar")),
         ("Headers and tips", ("Table headers", "Tooltips")))
IMAGE_MODES = {"fill": ("Fill", "The whole workspace covered, the picture's proportions kept (its edges may be cut)"),
               "fit": ("Fit", "The whole picture shown, its proportions kept (the background colour around it)"),
               "stretch": ("Stretch", "The picture stretched to the workspace (its proportions not kept)"),
               "centre": ("Centre", "The picture at its own size, in the middle"),
               "tile": ("Tile", "The picture repeated at its own size")}


# ------------------------------------------------------------------- colours
def _colour(value, default: str = "#000000") -> str:
    colour = QtGui.QColor(str(value)) if value else QtGui.QColor()
    return colour.name() if colour.isValid() else default


def mix(a: str, b: str, t: float) -> str:
    """The colour ``t`` of the way from ``a`` to ``b`` (0: ``a``, 1: ``b``)."""
    first, second = QtGui.QColor(a), QtGui.QColor(b)
    channels = [x + (y - x) * t for x, y in zip(first.getRgbF()[:3], second.getRgbF()[:3])]
    return QtGui.QColor.fromRgbF(*(min(max(c, 0.0), 1.0) for c in channels)).name()


def luminance(colour: str) -> float:
    """The relative luminance of ``colour`` (0 black … 1 white; sRGB)."""
    def linear(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (linear(c) for c in QtGui.QColor(colour).getRgbF()[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def is_dark_colour(colour: str) -> bool:
    return luminance(colour) < 0.2


def readable_on(colour: str) -> str:
    """Black or white: the text colour for ``colour`` (white unless it is light: white on a mid blue, as usual)."""
    return "#000000" if luminance(colour) > 0.28 else "#ffffff"


def derive(window: str, text: str, base: str, highlight: str, bars: str | None = None,
           workspace: str | None = None) -> dict[str, str]:
    """Every part's colour from a few: the windows' background and text, the fields' background, the selection, the
    bars' background (menu, tool and status bars; the windows' when None), the workspace's (a grey of the windows' when
    None)."""
    dark = is_dark_colour(window)
    bars = bars or window
    bar_text = text if is_dark_colour(bars) == dark else readable_on(bars)
    selected_text = readable_on(highlight)
    menu = mix(window, base, 0.6)
    link = mix(highlight, text, 0.15)
    return {
        "window": window, "window_text": text, "base": base, "alternate_base": mix(base, text, 0.045), "text": text,
        "placeholder": mix(base, text, 0.5), "button": mix(window, text, 0.07), "button_text": text,
        "disabled_text": mix(window, text, 0.42), "bright_text": "#ffffff",
        "highlight": highlight, "highlighted_text": selected_text, "accent": highlight, "link": link,
        "link_visited": mix(link, "#9b30c8", 0.55),
        "light": mix(window, "#ffffff", 0.12 if dark else 0.6), "mid": mix(window, text, 0.28),
        "dark": mix(window, "#000000", 0.45 if dark else 0.38), "shadow": mix(window, "#000000", 0.7),
        "menubar_bg": bars, "menubar_text": bar_text,
        "menu_bg": menu, "menu_text": text, "menu_disabled": mix(menu, text, 0.42),
        "toolbar_bg": bars, "toolbar_text": bar_text, "toolbar_hover": mix(bars, highlight, 0.22),
        "toolbar_checked": mix(bars, highlight, 0.42),
        "statusbar_bg": bars, "statusbar_text": bar_text,
        "header_bg": mix(window, text, 0.06), "header_text": text,
        "tooltip_bg": mix(base, highlight, 0.1), "tooltip_text": text,
        "workspace_bg": workspace or mix(window, DEFAULT_WORKSPACE, 0.75),
    }


# The designs to start from, in groups (the list of the dialog: each group under its title) — (windows, text, fields,
# selection, bars, workspace).  User's wish: soft and pastel styles, bold and dark ones, and styles in the colours of
# countries' flags.
PRESET_GROUPS: tuple[tuple[str, dict[str, tuple]], ...] = (
    ("Classic", {
        "Light": ("#f0f0f0", "#000000", "#ffffff", "#0067c0", None, DEFAULT_WORKSPACE),
        "Dark": ("#2d2d2d", "#e8e8e8", "#1e1e1e", "#2f78d0", None, "#3a3a3a"),
        "Midnight": ("#1b2333", "#dfe6f2", "#131a27", "#4c7fd9", "#141b29", "#0e1420"),
        "Graphite": ("#3a3d42", "#ececec", "#2c2f33", "#e08a2e", "#2f3236", "#25272b"),
        "Ocean": ("#e8f1f7", "#0d2233", "#ffffff", "#0a7bb5", "#cfe3f0", "#5b7f99"),
        "Forest": ("#e9efe6", "#1a2a17", "#fbfdf9", "#3f8a3a", "#d3e2cc", "#5e7356"),
        "Sand": ("#f3ece0", "#2e2416", "#fffcf6", "#b5711c", "#e6d8bf", "#8f7d62"),
        "Rose": ("#f6eaee", "#33141f", "#fffafc", "#c2416b", "#ecd3dc", "#94707c"),
        "Lavender": ("#efedf7", "#1f1a33", "#ffffff", "#6a4fc4", "#ddd8f0", "#77708f"),
        "High contrast": ("#000000", "#ffffff", "#000000", "#ffd400", "#000000", "#000000"),
    }),
    ("Soft and pastel", {
        "Blossom": ("#fcedf3", "#3d1626", "#fffafc", "#d6477f", "#f7cfe0", "#c78ba4"),
        "Candy": ("#fdf0f7", "#331a2b", "#ffffff", "#ef4f97", "#cde7fa", "#b39cc8"),
        "Peach": ("#fff0e6", "#3a2116", "#fffaf6", "#e2703f", "#ffd9c2", "#c79a86"),
        "Mint": ("#e9f7f1", "#12332a", "#fbfffd", "#1f9a73", "#c9ecde", "#78a898"),
        "Baby blue": ("#eef6fd", "#10263b", "#ffffff", "#3d8fdc", "#d4e9fb", "#8fb0cc"),
    }),
    ("Bold and dark", {
        "Steel": ("#2b3138", "#e6eaee", "#20252b", "#5b9bd5", "#1d2227", "#161a1e"),
        "Carbon": ("#1f1f1f", "#e4e4e4", "#151515", "#d9472b", "#111111", "#0a0a0a"),
        "Navy": ("#e8ecf2", "#0f1c2e", "#ffffff", "#1f4e8c", "#1b2f4d", "#34465f"),
        "Olive": ("#e7e8dc", "#22251a", "#f8f8f0", "#5f7a2e", "#3f4a2a", "#56603f"),
        "Leather": ("#efe6dc", "#2a1d14", "#fbf7f2", "#8b5a2b", "#4a3324", "#6b5444"),
    }),
    ("Countries", {
        "China": ("#fbf1ea", "#2b0b06", "#fffaf5", "#e0b000", "#de2910", "#9e1c12"),
        "India": ("#fdf6ec", "#1f1a10", "#ffffff", "#138808", "#ff9933", "#1c2370"),
        "Spain": ("#fff8e6", "#2a0c0d", "#fffdf5", "#aa151b", "#f1bf00", "#8c1d22"),
        "Japan": ("#f7f5f2", "#1b1b1b", "#ffffff", "#bc002d", "#ffffff", "#26324d"),
        "France": ("#f2f5fa", "#0b1730", "#ffffff", "#ef4135", "#0055a4", "#2b4a7d"),
        "USA": ("#f3f4f8", "#10142b", "#ffffff", "#b22234", "#3c3b6e", "#2a2a55"),
        "United Kingdom": ("#f3f5fa", "#0a1330", "#ffffff", "#c8102e", "#012169", "#1f3366"),
        "Germany": ("#f5f3ee", "#111111", "#ffffff", "#dd0000", "#1a1a1a", "#6b5a00"),
        "Italy": ("#f4f8f4", "#102015", "#ffffff", "#ce2b37", "#009246", "#4f6f57"),
        "Finland": ("#f3f6fb", "#0b1a33", "#ffffff", "#003580", "#003580", "#b9c8de"),
        "Brazil": ("#f2faf3", "#0e2414", "#ffffff", "#002776", "#009c3b", "#0d5a2c"),
        "South Korea": ("#f7f7f7", "#111111", "#ffffff", "#0047a0", "#ffffff", "#cd2e3a"),
    }),
)
PRESET_SEEDS = {name: seeds for _group, seeds_of in PRESET_GROUPS for name, seeds in seeds_of.items()}
PRESETS = {name: derive(*seeds) for name, seeds in PRESET_SEEDS.items()}
DEFAULT_PRESET = "Light"


@dataclass
class Design:
    """A custom design: every part's colour (:data:`PARTS`), the workspace's picture."""
    colours: dict[str, str] = field(default_factory=lambda: dict(PRESETS[DEFAULT_PRESET]))
    preset: str = DEFAULT_PRESET   # the design it was started from (the colours of the parts not given)
    image: str = ""                # the workspace's picture (a file; "": none)
    image_mode: str = "fill"       # :data:`IMAGE_MODES`
    image_opacity: int = 100       # percent (less: the picture fainter over the background colour)
    everywhere: bool = False       # the workspace's background (colour and picture) with the other themes too

    def colour(self, key: str) -> str:
        return self.colours.get(key) or PRESETS[self.preset if self.preset in PRESETS else DEFAULT_PRESET][key]

    def dark(self) -> bool:
        """Whether its windows are dark (the texts coloured for a light page are then lightened)."""
        return is_dark_colour(self.colour("window"))

    def to_dict(self) -> dict:
        return {"preset": self.preset, "colours": {key: self.colour(key) for key in PART_KEYS}, "image": self.image,
                "image_mode": self.image_mode, "image_opacity": self.image_opacity, "everywhere": self.everywhere}

    @classmethod
    def from_dict(cls, data) -> Design:
        data = data if isinstance(data, dict) else {}
        preset = data.get("preset") if data.get("preset") in PRESETS else DEFAULT_PRESET
        colours = dict(PRESETS[preset])
        given = data.get("colours") if isinstance(data.get("colours"), dict) else {}
        for key in PART_KEYS:
            if QtGui.QColor(str(given.get(key, ""))).isValid():
                colours[key] = _colour(given[key])
        try:
            opacity = min(max(int(data.get("image_opacity", 100)), 5), 100)
        except (TypeError, ValueError):
            opacity = 100
        return cls(colours=colours, preset=preset, image=str(data.get("image") or ""),
                   image_mode=data.get("image_mode") if data.get("image_mode") in IMAGE_MODES else "fill",
                   image_opacity=opacity, everywhere=bool(data.get("everywhere", False)))
        # (a "fusion" of a design kept by an earlier version: no longer read — the program keeps its own style)


def load(settings: QtCore.QSettings) -> Design:
    """The design kept in ``settings`` (the Light preset at first)."""
    try:
        return Design.from_dict(json.loads(str(settings.value(SETTINGS_KEY, "") or "{}")))
    except (TypeError, ValueError):
        return Design()


def save(settings: QtCore.QSettings, design: Design) -> None:
    settings.setValue(SETTINGS_KEY, json.dumps(design.to_dict()))


def save_file(path, design: Design) -> None:
    """``design`` in a file (JSON), to take to another computer."""
    Path(path).write_text(json.dumps({FILE_MARK: 1, **design.to_dict()}, indent=1), encoding="utf-8")


def load_file(path) -> Design:
    """A design saved by :func:`save_file`; ValueError if the file is not one."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Not a design file: {error}") from error
    if not isinstance(data, dict) or FILE_MARK not in data:
        raise ValueError("Not a design file of this program")
    return Design.from_dict(data)


# ------------------------------------------------------------- Qt's palette
def palette(design: Design) -> QtGui.QPalette:
    """The design's colours as Qt's palette (the same for active and inactive windows; the unavailable texts in their
    own colour)."""
    result = QtGui.QPalette()
    roles = QtGui.QPalette.ColorRole
    for key, role_name in PALETTE_ROLES.items():
        role = getattr(roles, role_name, None)  # (Accent: Qt 6.6 and later)
        if role is not None:
            result.setColor(role, QtGui.QColor(design.colour(key)))
    result.setColor(roles.Midlight, QtGui.QColor(mix(design.colour("light"), design.colour("button"), 0.5)))
    disabled = QtGui.QColor(design.colour("disabled_text"))
    for role in (roles.WindowText, roles.Text, roles.ButtonText):
        result.setColor(QtGui.QPalette.ColorGroup.Disabled, role, disabled)
    result.setColor(QtGui.QPalette.ColorGroup.Disabled, roles.Highlight,
                    QtGui.QColor(mix(design.colour("highlight"), design.colour("window"), 0.5)))
    return result


def part_palette(design: Design, background: str, text: str, roles: tuple[str, ...]) -> QtGui.QPalette:
    """The palette of a part (the menu bar, a menu, a tool bar...): the program's, its ``roles`` in the part's
    ``background`` colour, its texts in its ``text`` colour (the unavailable ones the menus' own)."""
    result = palette(design)
    role = QtGui.QPalette.ColorRole
    for name in roles:
        result.setColor(getattr(role, name), QtGui.QColor(design.colour(background)))
    for name in ("WindowText", "Text", "ButtonText", "ToolTipText"):
        result.setColor(getattr(role, name), QtGui.QColor(design.colour(text)))
    if background == "menu_bg":
        for name in ("WindowText", "Text", "ButtonText"):
            result.setColor(QtGui.QPalette.ColorGroup.Disabled, getattr(role, name),
                            QtGui.QColor(design.colour("menu_disabled")))
    return result


def tool_bar_sheet(design: Design) -> str:
    """A tool bar's colours — its background, its labels' and text tools' text, its buttons under the mouse and chosen —
    as its style sheet (colours alone: the sizes unchanged, measured with the system's style)."""
    return (f"QToolBar {{ background-color: {design.colour('toolbar_bg')}; }}\n"
            f"QToolBar QLabel, QToolBar QToolButton {{ color: {design.colour('toolbar_text')}; }}\n"
            f"QToolButton:hover {{ background-color: {design.colour('toolbar_hover')}; }}\n"
            f"QToolButton:checked, QToolButton:pressed {{ background-color: {design.colour('toolbar_checked')}; }}")


_state: dict = {"design": None}  # (the design in use, None: none)


def in_use() -> bool:
    return _state["design"] is not None


def _part(widget) -> tuple | None:
    for entry in WIDGET_PARTS:
        if widget.inherits(entry[0]):
            return entry
    return None


def dress(widget) -> None:
    """``widget`` in the colours of the design in use, if it is a part with colours of its own (the menu bar, a menu,
    a tool bar, the status bar, a table header, a tooltip)."""
    design = _state["design"]
    try:
        entry = design is not None and widget.isWidgetType() and _part(widget)
        if not entry:
            return
        name, background, text, filled, roles = entry
        if widget.property(DRESSED) is None:  # (its own settings, given back when the design is taken away)
            widget.setProperty(DRESSED, bool(widget.autoFillBackground()))
            if name == "QToolBar":
                widget.setProperty(OWN_SHEET, widget.styleSheet())
        if name == "QToolBar":  # (all by its style sheet: a widget with one takes no palette of its own)
            own = widget.property(OWN_SHEET) or ""
            widget.setStyleSheet(f"{own}\n{tool_bar_sheet(design)}" if own else tool_bar_sheet(design))
            return
        widget.setPalette(part_palette(design, background, text, roles))
        if filled:
            widget.setAutoFillBackground(True)
    except RuntimeError:  # (a widget being deleted)
        pass


def undress(widget) -> None:
    """``widget`` as it was before the design (its natural palette, its own background filling and style sheet)."""
    try:
        filled = widget.property(DRESSED)
        if filled is None:
            return
        widget.setPalette(QtGui.QPalette())  # (no colour of its own: the program's, as the theme gives it)
        widget.setAutoFillBackground(bool(filled))
        if widget.inherits("QToolBar"):
            widget.setStyleSheet(widget.property(OWN_SHEET) or "")
            widget.setProperty(OWN_SHEET, None)
        widget.setProperty(DRESSED, None)
    except RuntimeError:
        pass


def apply_design(design: Design) -> None:
    """``design`` for the whole program (the scheme light or dark as its windows), its own style kept."""
    app = QtWidgets.QApplication.instance()
    hints = QtGui.QGuiApplication.styleHints()
    hints.setColorScheme(QtCore.Qt.ColorScheme.Dark if design.dark() else QtCore.Qt.ColorScheme.Light)
    QtWidgets.QApplication.processEvents()
    app.setPalette(palette(design))
    _state["design"] = design
    for widget in QtWidgets.QApplication.allWidgets():
        dress(widget)


def clear_design() -> None:
    """The program's own colours again — nothing done when no design is in use."""
    if _state["design"] is None:
        return
    _state["design"] = None
    QtWidgets.QApplication.instance().setPalette(QtGui.QPalette())  # (no colour of its own: the system's, following it)
    for widget in QtWidgets.QApplication.allWidgets():
        undress(widget)


# ------------------------------------------------------------ the workspace
def read_picture(path: str) -> QtGui.QImage:
    """The picture of ``path`` turned as taken (a null image if it cannot be read), at most
    :data:`MAX_PICTURE_SIDE` pixels on its longer side."""
    reader = QtGui.QImageReader(str(path))
    reader.setAutoTransform(True)
    image = reader.read()
    if not image.isNull() and max(image.width(), image.height()) > MAX_PICTURE_SIDE:
        image = image.scaled(MAX_PICTURE_SIDE, MAX_PICTURE_SIDE, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                             QtCore.Qt.TransformationMode.SmoothTransformation)
    return image


def background_picture(image: QtGui.QImage, colour: str, mode: str, opacity: float, size: QtCore.QSize,
                       ratio: float = 1.0) -> QtGui.QImage:
    """The workspace's background of ``size`` (pixels of the screen: ``ratio`` device pixels each): ``image`` drawn
    as ``mode`` (:data:`IMAGE_MODES`) over ``colour``, ``opacity`` 0–1; for "tile", a single tile."""
    fmt = QtGui.QImage.Format.Format_ARGB32_Premultiplied
    if mode == "tile":
        out = QtGui.QImage(image.size(), fmt)
        out.fill(QtGui.QColor(colour))
        painter = QtGui.QPainter(out)
        painter.setOpacity(opacity)
        painter.drawImage(0, 0, image)
        painter.end()
        out.setDevicePixelRatio(ratio)  # (its own pixels on the screen)
        return out
    width, height = max(1, size.width()), max(1, size.height())
    out = QtGui.QImage(max(1, round(width * ratio)), max(1, round(height * ratio)), fmt)
    out.setDevicePixelRatio(ratio)
    out.fill(QtGui.QColor(colour))
    w, h = image.width(), image.height()
    if w and h:
        if mode == "stretch":
            target = QtCore.QRectF(0, 0, width, height)
        elif mode in ("fit", "fill"):
            scale = (min if mode == "fit" else max)(width / w, height / h)
            target = QtCore.QRectF((width - w * scale) / 2, (height - h * scale) / 2, w * scale, h * scale)
        else:  # centre: its own pixels
            target = QtCore.QRectF((width - w / ratio) / 2, (height - h / ratio) / 2, w / ratio, h / ratio)
        painter = QtGui.QPainter(out)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        painter.setOpacity(opacity)
        painter.drawImage(target, image, QtCore.QRectF(image.rect()))
        painter.end()
    return out


class WorkspaceBackground(QtCore.QObject):
    """The background of ``area`` (the workspace): a colour, or a picture over it — drawn again when the workspace is
    resized (shortly after: a window dragged larger stays smooth)."""

    def __init__(self, area: QtWidgets.QMdiArea):
        super().__init__(area)
        self.area = area
        self.colour = DEFAULT_WORKSPACE
        self.path = ""
        self.image = QtGui.QImage()
        self.mode = "fill"
        self.opacity = 1.0
        self._timer = QtCore.QTimer(self, singleShot=True, interval=40)
        self._timer.timeout.connect(self.draw)
        area.viewport().installEventFilter(self)
        self.draw()

    def set(self, colour: str = DEFAULT_WORKSPACE, image: str = "", mode: str = "fill", opacity: int = 100) -> bool:
        """The background: ``colour``, and the picture of the file ``image`` ("": none) as ``mode``, ``opacity`` in
        percent.  False if the picture cannot be read (the colour alone then)."""
        self.colour = _colour(colour, DEFAULT_WORKSPACE)
        self.mode = mode if mode in IMAGE_MODES else "fill"
        self.opacity = min(max(int(opacity), 0), 100) / 100
        if image != self.path:
            self.path = image
            self.image = read_picture(image) if image else QtGui.QImage()
        self.draw()
        return not image or not self.image.isNull()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt name)
        if event.type() == QtCore.QEvent.Type.Resize and not self.image.isNull() and self.mode != "tile":
            self._timer.start()
        return False

    def draw(self) -> None:
        try:
            area, viewport = self.area, self.area.viewport()
        except RuntimeError:  # (the window is closing)
            return
        if self.image.isNull():
            area.setBackground(QtGui.QBrush(QtGui.QColor(self.colour)))
            self._backdrop(QtGui.QColor(self.colour), False)
            return
        ratio = area.devicePixelRatioF()
        picture = background_picture(self.image, self.colour, self.mode, self.opacity, viewport.size(), ratio)
        area.setBackground(QtGui.QBrush(QtGui.QPixmap.fromImage(picture)))
        if self.mode == "tile":  # (a single tile, repeated)
            self._backdrop(watermark.mean_colour(picture), True)
        else:  # the picture where the watermark stands: at the bottom left
            width = round(min(watermark.MAX_WIDTH + 2 * watermark.MARGIN, viewport.width()) * ratio)
            height = round(min(90, viewport.height()) * ratio)
            self._backdrop(watermark.mean_colour(picture, QtCore.QRect(0, picture.height() - height, width,
                                                                       height)), True)

    def _backdrop(self, colour: QtGui.QColor, picture: bool) -> None:
        """What lies behind the workspace's watermark (:class:`.watermark.Workspace`), so that it stays readable."""
        set_backdrop = getattr(self.area, "set_backdrop", None)
        if set_backdrop is not None:
            set_backdrop(colour, picture)


# ---------------------------------------------------------------- dialog
def swatch(colours: list[str], width: int = 36, height: int = 16) -> QtGui.QIcon:
    """An icon of ``colours`` side by side, framed."""
    pixmap = QtGui.QPixmap(width, height)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    step = (width - 2) / max(1, len(colours))
    for index, colour in enumerate(colours):
        painter.fillRect(QtCore.QRectF(1 + index * step, 1, step + 0.5, height - 2), QtGui.QColor(colour))
    painter.setPen(QtGui.QColor(110, 110, 110))
    painter.drawRect(0, 0, width - 1, height - 1)
    painter.end()
    return QtGui.QIcon(pixmap)


class ColourButton(QtWidgets.QPushButton):
    """A button showing a colour (and its #rrggbb); a click asks another one."""

    changed = QtCore.Signal(str)

    def __init__(self, colour: str, title: str, tip: str = "", parent=None):
        super().__init__(parent)
        self.title, self.tip = title, tip
        self._colour = _colour(colour)
        self.setFixedWidth(BUTTON_WIDTH)
        self.setIconSize(QtCore.QSize(28, 14))
        self.clicked.connect(self.choose)
        self._show()

    def colour(self) -> str:
        return self._colour

    def set_colour(self, colour: str, emit: bool = True) -> None:
        colour = _colour(colour, self._colour)
        if colour == self._colour:
            return
        self._colour = colour
        self._show()
        if emit:
            self.changed.emit(colour)

    def _show(self) -> None:
        self.setIcon(swatch([self._colour], 28, 14))
        self.setText(self._colour)
        self.setToolTip(f"{self.tip}\n{self._colour} — click to choose another colour" if self.tip else self._colour)

    def choose(self) -> None:
        colour = QtWidgets.QColorDialog.getColor(QtGui.QColor(self._colour), self, self.title)
        if colour.isValid():
            self.set_colour(colour.name())


class DesignDialog(QtWidgets.QDialog):
    """View ▸ Theme ▸ Custom design (user's wish): a design to start from, then the colour of each part, the workspace's
    background (a colour or a picture).  Apply shows the design in the whole program (``preview``, called
    with the design); OK keeps it, Cancel goes back to the theme as it was."""

    def __init__(self, design: Design, preview: Callable[[Design], object] | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Custom design")
        self.preview = preview
        self.previewed = False  # (Apply pressed: the program shows a design to undo on Cancel)
        self._picture: tuple[str, QtGui.QImage] = ("", QtGui.QImage())  # (the picture read last: not read again)
        self._preset = design.preset
        layout = QtWidgets.QVBoxLayout(self)

        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel("Start from:"))
        self.combo_preset = QtWidgets.QComboBox()
        self.combo_preset.setIconSize(QtCore.QSize(48, 16))
        self.combo_preset.setMaxVisibleItems(24)
        for number, (group, seeds) in enumerate(PRESET_GROUPS):
            if number:  # (the classic designs first, then each group under its title: a title cannot be chosen)
                self.combo_preset.insertSeparator(self.combo_preset.count())
                self.combo_preset.addItem(group)
                title = self.combo_preset.model().item(self.combo_preset.count() - 1)
                title.setEnabled(False)
                title.setSelectable(False)
                font = title.font()
                font.setBold(True)
                title.setFont(font)
            for name in seeds:
                colours = PRESETS[name]
                self.combo_preset.addItem(swatch([colours[k] for k in ("menubar_bg", "window", "base", "highlight",
                                                                        "workspace_bg")], 48, 16), name)
        self.combo_preset.setToolTip("A design to start from: every colour below is set from it (then change any) — "
                                     "classic designs, soft and pastel ones, bold and dark ones, and designs in the "
                                     "colours of countries' flags")
        self.combo_preset.activated.connect(self._preset_chosen)  # (also when the same one is chosen again)
        top.addWidget(self.combo_preset)
        top.addStretch(1)
        layout.addLayout(top)
        intro = QtWidgets.QLabel("Click a colour to change it.  Apply shows the design in the whole program at once; "
                                 "the program keeps its look and layout, only its colours change (the graphs and maps "
                                 "keep theirs).")
        intro.setWordWrap(True)
        intro.setStyleSheet("color:#555;")
        layout.addWidget(intro)

        self.tabs = QtWidgets.QTabWidget()
        self.colour_buttons: dict[str, ColourButton] = {}
        parts = {key: (group, name, tip) for key, group, name, tip in PARTS}
        for page_name, groups in PAGES:
            page = QtWidgets.QWidget()
            page_layout = QtWidgets.QVBoxLayout(page)
            for group in groups:
                box = QtWidgets.QGroupBox(group)
                grid = QtWidgets.QGridLayout(box)
                grid.setHorizontalSpacing(10)
                keys = [key for key in PART_KEYS if parts[key][0] == group]
                for index, key in enumerate(keys):
                    row, column = divmod(index, 2)
                    _group, name, tip = parts[key]
                    button = self._colour_button(key, f"{group}: {name}", tip, design)
                    label = QtWidgets.QLabel(name + ":")
                    label.setToolTip(tip)
                    grid.addWidget(label, row, column * 2)
                    grid.addWidget(button, row, column * 2 + 1)
                grid.setColumnStretch(0, 1)  # (the buttons at the same place in every group)
                grid.setColumnStretch(2, 1)
                page_layout.addWidget(box)
            page_layout.addStretch(1)
            self.tabs.addTab(page, page_name)
        self.tabs.addTab(self._workspace_page(design), "Workspace")
        layout.addWidget(self.tabs)

        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                                  | QtWidgets.QDialogButtonBox.StandardButton.Apply)
        self.btn_save = self.buttons.addButton("Save design...", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.btn_save.setToolTip("Save this design to a file (e.g. to take it to another computer)")
        self.btn_save.clicked.connect(self.save_to_file)
        self.btn_load = self.buttons.addButton("Load design...", QtWidgets.QDialogButtonBox.ButtonRole.ActionRole)
        self.btn_load.setToolTip("Take a design saved to a file")
        self.btn_load.clicked.connect(self.load_from_file)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Apply).clicked.connect(self.apply)
        layout.addWidget(self.buttons)
        self._show(design)

    def _colour_button(self, key: str, title: str, tip: str, design: Design) -> ColourButton:
        button = ColourButton(design.colour(key), title, tip)
        self.colour_buttons[key] = button
        return button

    def _workspace_page(self, design: Design) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(page)
        _key, _group, name, tip = next(part for part in PARTS if part[0] == "workspace_bg")
        button = self._colour_button("workspace_bg", f"Workspace: {name}", tip, design)
        button.changed.connect(self._update_workspace)
        form.addRow(name + ":", button)
        picture = QtWidgets.QHBoxLayout()
        self.edit_picture = QtWidgets.QLineEdit()
        self.edit_picture.setPlaceholderText("No picture: the background colour alone")
        self.edit_picture.setToolTip("A picture of your own behind the data windows (PNG, JPEG, BMP, GIF, TIFF, WebP)")
        self.edit_picture.editingFinished.connect(self._update_workspace)
        picture.addWidget(self.edit_picture, 1)
        browse = QtWidgets.QPushButton("Browse...")
        browse.clicked.connect(self.choose_picture)
        picture.addWidget(browse)
        clear = QtWidgets.QPushButton("No picture")
        clear.clicked.connect(lambda: (self.edit_picture.clear(), self._update_workspace()))
        picture.addWidget(clear)
        form.addRow("Picture:", picture)
        self.combo_mode = QtWidgets.QComboBox()
        for key, (text, mode_tip) in IMAGE_MODES.items():
            self.combo_mode.addItem(text, key)
            self.combo_mode.setItemData(self.combo_mode.count() - 1, mode_tip, QtCore.Qt.ItemDataRole.ToolTipRole)
        self.combo_mode.currentIndexChanged.connect(self._update_workspace)
        form.addRow("Picture shown:", self.combo_mode)
        self.spin_opacity = QtWidgets.QSpinBox()
        self.spin_opacity.setRange(5, 100)
        self.spin_opacity.setSuffix(" %")
        self.spin_opacity.setToolTip("Less: the picture fainter over the background colour (easier on the eye behind "
                                     "the windows)")
        self.spin_opacity.valueChanged.connect(self._update_workspace)
        form.addRow("Picture's opacity:", self.spin_opacity)
        self.chk_everywhere = QtWidgets.QCheckBox("Keep this workspace background with the other themes too")
        self.chk_everywhere.setToolTip("The workspace's colour and picture also with Auto, Light, Dark and the "
                                       "schedule (else only with Custom design)")
        form.addRow(self.chk_everywhere)
        self.label_workspace = QtWidgets.QLabel()
        self.label_workspace.setFixedSize(256, 160)
        self.label_workspace.setFrameShape(QtWidgets.QFrame.Shape.Box)
        self.label_workspace.setToolTip("The workspace as it will look (smaller)")
        form.addRow("Preview:", self.label_workspace)
        self.label_picture_note = QtWidgets.QLabel()
        self.label_picture_note.setStyleSheet("color:#b00000;")
        form.addRow(self.label_picture_note)
        return page

    # ------------------------------------------------------------ the design
    def _show(self, design: Design) -> None:
        """The widgets showing ``design``."""
        self._preset = design.preset
        index = self.combo_preset.findText(design.preset)
        self.combo_preset.setCurrentIndex(max(0, index))
        for key, button in self.colour_buttons.items():
            button.set_colour(design.colour(key), emit=False)
        self.edit_picture.setText(design.image)
        self.combo_mode.blockSignals(True)
        self.combo_mode.setCurrentIndex(max(0, self.combo_mode.findData(design.image_mode)))
        self.combo_mode.blockSignals(False)
        self.spin_opacity.blockSignals(True)
        self.spin_opacity.setValue(design.image_opacity)
        self.spin_opacity.blockSignals(False)
        self.chk_everywhere.setChecked(design.everywhere)
        self._update_workspace()

    def design(self) -> Design:
        """The design as chosen in the dialog."""
        return Design(colours={key: button.colour() for key, button in self.colour_buttons.items()},
                      preset=self._preset, image=self.edit_picture.text().strip(),
                      image_mode=self.combo_mode.currentData() or "fill", image_opacity=self.spin_opacity.value(),
                      everywhere=self.chk_everywhere.isChecked())

    def _preset_chosen(self, index: int) -> None:
        """A design to start from: every colour from it (the workspace's picture kept)."""
        name = self.combo_preset.itemText(index)
        if name not in PRESETS:
            return
        self._preset = name
        for key, button in self.colour_buttons.items():
            button.set_colour(PRESETS[name][key], emit=False)
        self._update_workspace()

    def _update_workspace(self, *_args) -> None:
        """The workspace's preview (and a note if the picture cannot be read)."""
        path = self.edit_picture.text().strip()
        if path != self._picture[0]:
            self._picture = (path, read_picture(path) if path else QtGui.QImage())
        image = self._picture[1]
        self.label_picture_note.setText("This picture cannot be read." if path and image.isNull() else "")
        size = self.label_workspace.size()
        colour = self.colour_buttons["workspace_bg"].colour()
        if image.isNull():
            picture = QtGui.QImage(size, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
            picture.fill(QtGui.QColor(colour))
        else:
            big = QtCore.QSize(size.width() * 6, size.height() * 6)  # (the workspace of a large screen, made small)
            picture = background_picture(image, colour, self.combo_mode.currentData() or "fill",
                                         self.spin_opacity.value() / 100, big)
            if (self.combo_mode.currentData() or "fill") == "tile":
                tile = picture
                picture = QtGui.QImage(big, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
                painter = QtGui.QPainter(picture)
                painter.fillRect(picture.rect(), QtGui.QBrush(tile))
                painter.end()
            picture = picture.scaled(size, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                                     QtCore.Qt.TransformationMode.SmoothTransformation)
        self.label_workspace.setPixmap(QtGui.QPixmap.fromImage(picture))

    def choose_picture(self) -> None:
        start = self.edit_picture.text().strip() or QtCore.QStandardPaths.writableLocation(
            QtCore.QStandardPaths.StandardLocation.PicturesLocation)
        path, _filter = QtWidgets.QFileDialog.getOpenFileName(self, "Workspace picture", start, PICTURE_FILTER)
        if path:
            self.edit_picture.setText(path)
            self._update_workspace()

    def apply(self) -> None:
        """The design in the whole program now (kept only with OK)."""
        if self.preview is not None:
            self.previewed = True
            self.preview(self.design())

    def save_to_file(self) -> None:
        path, _filter = QtWidgets.QFileDialog.getSaveFileName(self, "Save design", "design.json", DESIGN_FILTER)
        if not path:
            return
        try:
            save_file(path, self.design())
        except OSError as error:
            QtWidgets.QMessageBox.warning(self, "Save design", f"The design could not be saved:\n{error}")

    def load_from_file(self) -> None:
        path, _filter = QtWidgets.QFileDialog.getOpenFileName(self, "Load design", "", DESIGN_FILTER)
        if not path:
            return
        try:
            self._show(load_file(path))
        except ValueError as error:
            QtWidgets.QMessageBox.warning(self, "Load design", str(error))
