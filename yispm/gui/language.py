# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""File ▸ Settings ▸ General Settings ▸ Language (user's wish): the program's windows in English (the default),
Spanish, Simplified Chinese, French, German, Finnish, Hindi, Brazilian Portuguese, Japanese, Korean, Czech, Italian,
Russian, Polish, Arabic, Kazakh, Telugu, Vietnamese, Dutch, Ukrainian, Greek, Thai, Romanian, Swedish or Hungarian —
the GUI: menus, buttons, labels, titles, tabs, group boxes, hints of empty fields, the welcome window and the
workspace's watermark.  The user manual follows in Spanish and Simplified Chinese (:mod:`.manual.translation`), in
English in the other languages.  Not translated: tooltips and status-bar descriptions (long explanations), the data
(file, channel and window names, units, values), and the names and symbols of science (BCS, dI/dV, FFT, QPI, KPFM...).

Arabic is written from right to left: the windows are laid out from right to left too (Qt's way: menus, forms, tool
bars mirrored), but not the pictures and graphs — an image, a curve, an axis keep x growing to the right
(:func:`_plots_left_to_right`).

How it works — no text of the program had to change:

* The texts are translated **as the windows show them**: :class:`Translator` (installed on the application while a
  language other than English is in use) translates each widget as it is polished (shown the first time) or shown
  again, and each action as it is added to a menu or tool bar or changed.  A text is translated when the table of the
  language (``yispm/gui/translations/<code>.py``: English -> translation) holds it, looked up without its accelerator
  "&" and a trailing "...", "…" or ":" (put back after it); other texts (data, numbers) are left as they are.
* Each object translated keeps its English text (a property, :func:`source_text`): another language — or English — is
  put in place at once in every open window (:func:`set_language`), and the code that needs the English (the tool bars'
  saved layouts, the user manual's menu paths) reads it there.
* Qt's own texts (OK, Cancel, Yes, No, Apply, the file and colour dialogs) come from Qt's translations, loaded with the
  language (Qt has none for Hindi, Kazakh, Telugu, Vietnamese, Greek, Thai and Romanian: those stay in English there).
* Lists of choices (drop-down lists) and tables are not translated: the program reads their texts.
* Outside Windows the texts are also shown as that system shows them (:func:`.portable.shown_text`: Copy Vector
  Graphics for Copy Enhanced Metafile; on macOS ⌘ and ⌥ for Ctrl and Alt): the translator then works in English too
  (:func:`needs_translator`), the program's English kept as in every language.
"""

from __future__ import annotations

import re
import traceback
from collections.abc import Iterable

from PySide6 import QtCore, QtGui, QtWidgets

from . import portable

# (code, name of the language in itself) — the list of File ▸ Settings ▸ General Settings ▸ Language
LANGUAGES: tuple[tuple[str, str], ...] = (("en", "English"), ("es", "Español"), ("zh_CN", "简体中文"),
                                          ("fr", "Français"), ("de", "Deutsch"), ("fi", "Suomi"), ("hi", "हिन्दी"),
                                          ("pt_BR", "Português (Brasil)"), ("ja", "日本語"), ("ko", "한국어"),
                                          ("cs", "Čeština"), ("it", "Italiano"), ("ru", "Русский"), ("pl", "Polski"),
                                          ("ar", "العربية"), ("kk", "Қазақша"), ("te", "తెలుగు"),
                                          ("vi", "Tiếng Việt"), ("nl", "Nederlands"), ("uk", "Українська"),
                                          ("el", "Ελληνικά"), ("th", "ไทย"), ("ro", "Română"), ("sv", "Svenska"),
                                          ("hu", "Magyar"))
DEFAULT = "en"
# Languages whose menus write the accelerator after the name, "ファイル(&F)" (the letter of the English name)
SUFFIXED_ACCELERATORS = ("zh", "ja", "ko", "hi", "ar", "te", "th")
FULL_WIDTH_COLON = ("zh", "ja")
RIGHT_TO_LEFT = ("ar",)        # languages written from right to left: the windows laid out from right to left
CODES = tuple(code for code, _name in LANGUAGES)
SOURCE = "yispm_en"            # property: the English text of an object translated
SHOWN = "yispm_tr"             # property: the text put there by the translator (changed since by the program: new text)
ICON_SOURCE, ICON_SHOWN = "yispm_en_icon", "yispm_tr_icon"
TITLE_SOURCE, TITLE_SHOWN = "yispm_en_title", "yispm_tr_title"
PLACEHOLDER_SOURCE, PLACEHOLDER_SHOWN = "yispm_en_hint", "yispm_tr_hint"
TABS_SOURCE, TABS_SHOWN = "yispm_en_tabs", "yispm_tr_tabs"
WATCHED = "yispm_tr_watched"   # property: an action whose changes are followed
KEEP = "yispm_tr_keep"         # property: a widget whose texts are data, never translated (a grid panel's tabs: the
#                                titles of its windows — View ▸ Grid Workspace)
_SUFFIX = re.compile(r"(\s*(?:\.\.\.|…|:))\s*$")
_MNEMONIC = re.compile(r"&(.)")
# Windows whose titles are data (file and window names), not texts of the program
_UNTRANSLATED_TITLES = (QtWidgets.QMdiSubWindow,)
# Texts Qt makes and translates itself only once, when it makes them, never again when the language changes: the
# system menu of the windows of the workspace (Qt's context, its English texts).  Made in another language, their
# English is found back from Qt's translation while it is loaded (:func:`_learn_qt_source`), then they follow the
# language as every other text.
_QT_MADE = (("QMdiSubWindow", ("&Restore", "&Move", "&Size", "Mi&nimize", "Ma&ximize", "Stay on &Top", "&Close")),)

_state: dict = {"code": DEFAULT, "table": {}, "translator": None, "qt": None, "qt_made": {}}


# ----------------------------------------------------------------------------------------------- the tables
def language_name(code: str) -> str:
    return dict(LANGUAGES).get(code, dict(LANGUAGES)[DEFAULT])


def table(code: str) -> dict[str, str]:
    """The texts of a language: English -> translation ({} for English or an unknown language).  (Each table imported
    by name, when chosen: PyInstaller then packs them in the .exe.)"""
    if code == "es":
        from .translations import es as module
    elif code == "zh_CN":
        from .translations import zh_CN as module
    elif code == "fr":
        from .translations import fr as module
    elif code == "de":
        from .translations import de as module
    elif code == "fi":
        from .translations import fi as module
    elif code == "hi":
        from .translations import hi as module
    elif code == "pt_BR":
        from .translations import pt_BR as module
    elif code == "ja":
        from .translations import ja as module
    elif code == "ko":
        from .translations import ko as module
    elif code == "cs":
        from .translations import cs as module
    elif code == "it":
        from .translations import it as module
    elif code == "ru":
        from .translations import ru as module
    elif code == "pl":
        from .translations import pl as module
    elif code == "ar":
        from .translations import ar as module
    elif code == "kk":
        from .translations import kk as module
    elif code == "te":
        from .translations import te as module
    elif code == "vi":
        from .translations import vi as module
    elif code == "nl":
        from .translations import nl as module
    elif code == "uk":
        from .translations import uk as module
    elif code == "el":
        from .translations import el as module
    elif code == "th":
        from .translations import th as module
    elif code == "ro":
        from .translations import ro as module
    elif code == "sv":
        from .translations import sv as module
    elif code == "hu":
        from .translations import hu as module
    else:
        return {}
    return dict(getattr(module, "TEXTS", {}))


def current() -> str:
    """The code of the language in use (:data:`LANGUAGES`: "en", "es", "zh_CN"...)."""
    return _state["code"]


def right_to_left(code: str | None = None) -> bool:
    """Whether the language (the one in use by default) is written from right to left (Arabic)."""
    return (code or _state["code"]).startswith(RIGHT_TO_LEFT)


def split(text: str) -> tuple[str, str, str]:
    """(the text to look up, its accelerator letter — "" if none —, its suffix): "&Open..." -> ("Open", "O", "...");
    "Family :" -> ("Family", "", " :"); "Image && Movie" -> ("Image & Movie", "", "")."""
    letter = ""
    match = _MNEMONIC.search(text)
    while match is not None:  # (the first "&x" that is not "&&")
        if match.group(1) != "&":
            letter = match.group(1)
            break
        match = _MNEMONIC.search(text, match.end())
    plain = re.sub(r"&(&?)", r"\1", text)
    suffix_match = _SUFFIX.search(plain)
    suffix = suffix_match.group(1) if suffix_match else ""
    core = plain[:suffix_match.start()] if suffix_match else plain
    return core.strip(), letter, suffix


def lookup(text: str, texts: dict[str, str] | None = None) -> str | None:
    """The translation of a text of the program (``text`` as the program writes it, without "&" and its suffix), or
    None."""
    texts = _state["table"] if texts is None else texts
    return texts.get(text.strip()) if text and texts else None


def tr(text: str) -> str:
    """``text`` in the language in use (itself if the table does not hold it) — for texts the program builds itself
    (the welcome window, the watermark); the keys named as this system's keyboard does (:func:`.portable.key_names`)."""
    found = lookup(text)
    return portable.key_names(found if found else text)


def needs_translator(code: str | None = None) -> bool:
    """Whether the windows' texts go through the translator: a language other than English, or a system that shows
    some English texts otherwise (:data:`.portable.ADAPTED_TEXTS`: not Windows)."""
    return (code or _state["code"]) != DEFAULT or portable.ADAPTED_TEXTS


def translate(text: str, mnemonics: bool = True, code: str | None = None, texts: dict | None = None) -> str | None:
    """``text`` (a menu item, a button, a label...) in the language in use, its accelerator and suffix kept; None
    when the table does not hold it.  ``mnemonics``: the widget reads "&" as an accelerator (an "&" of the
    translation then written "&&")."""
    if not text:
        return None
    core, letter, suffix = split(text) if mnemonics else (*_plain_split(text),)
    found = lookup(core, texts)
    if not found:
        return None
    code = code or _state["code"]
    if mnemonics:
        found = found.replace("&", "&&")
        if letter:
            found = f"{found}(&{letter.upper()})" if code.startswith(SUFFIXED_ACCELERATORS) else f"&{found}"
    if suffix.strip() == ":":  # (each language's own way: "Taille :", "Größe:", "大小：")
        suffix = "：" if code.startswith(FULL_WIDTH_COLON) else " :" if code == "fr" else ":"
    return found + suffix


def _plain_split(text: str) -> tuple[str, str, str]:
    """(core, "", suffix) of a text without accelerators (a window title, a hint)."""
    match = _SUFFIX.search(text)
    return ((text[:match.start()].strip(), "", match.group(1)) if match else (text.strip(), "", ""))


# ------------------------------------------------------------------------------------- objects translated
def source_text(obj, attribute: str = "text") -> str:
    """The English text of ``obj`` (an action, a button, a label...) — its text as the program wrote it, whatever the
    language shown.  ``attribute``: "text", "iconText", "title" (a group box), "placeholderText"."""
    name = {"text": SOURCE, "iconText": ICON_SOURCE, "title": TITLE_SOURCE,
            "placeholderText": PLACEHOLDER_SOURCE}.get(attribute, SOURCE)
    try:
        value = obj.property(name)
        if value is not None and _current_matches(obj, attribute):
            return str(value)
        getter = getattr(obj, attribute)
        return getter()
    except RuntimeError:  # (deleted)
        return ""


def _qt_stripped(text: str) -> str:
    """The icon text Qt derives from an action's text when none is set: without "..." and the accelerators "&"."""
    return re.sub(r"&(&?)", r"\1", text.replace("...", "")).strip()


def english_icon_text(action: QtGui.QAction) -> str:
    """The icon text of ``action`` in English (as set, or as Qt derives it from the English text), whatever the
    language shown."""
    try:
        icon_source = action.property(ICON_SOURCE)
        if icon_source is not None and _current_matches(action, "iconText"):
            return str(icon_source)
        current_icon = action.iconText()
        if (action.property(SOURCE) is not None and _current_matches(action, "text")
                and current_icon == _qt_stripped(action.text())):  # (derived from the text shown: from the English)
            return _qt_stripped(str(action.property(SOURCE)))
        return current_icon
    except RuntimeError:
        return ""


def _current_matches(obj, attribute: str) -> bool:
    """Whether the object still shows the translator's text (not a new text set by the program since)."""
    shown = {"text": SHOWN, "iconText": ICON_SHOWN, "title": TITLE_SHOWN,
             "placeholderText": PLACEHOLDER_SHOWN}.get(attribute, SHOWN)
    value = obj.property(shown)
    return value is not None and str(value) == getattr(obj, attribute)()


def translate_title(text: str) -> str | None:
    """A window's title in the language in use: the whole title, or — "Flooding — scan.sxm" — the tool's name before
    " — " (the rest, a window's or a file's name, as it is); None when the table holds neither."""
    found = translate(text, mnemonics=False)
    if found is None and " — " in text:
        head, tail = text.split(" — ", 1)
        head_found = translate(head, mnemonics=False)
        found = f"{head_found} — {tail}" if head_found else None
    return found


def _apply(obj, getter: str, setter: str, source_key: str, shown_key: str, mnemonics: bool = True,
           title: bool = False) -> None:
    """One text of ``obj``: its English kept, the text of the language in use shown (the English for English or a
    text the table does not hold).  ``title``: a window's title (:func:`translate_title`)."""
    current = getattr(obj, getter)()
    stored, shown = obj.property(source_key), obj.property(shown_key)
    if stored is not None and shown is not None and current == str(shown):
        source = str(stored)                       # (still the translator's: from its English)
    else:
        source = current                           # (never translated, or a new text set by the program)
    if not source:
        return
    label = portable.platform_label(source)        # (the English as this system shows it: :func:`.portable.shown_text`)
    if not _state["table"]:
        translated = None
    else:
        translated = translate_title(label) if title else translate(label, mnemonics)
    target = portable.key_names(translated or label)
    if stored is None and translated is None and target == source:  # (nothing to do: shown as written, never changed)
        return
    obj.setProperty(source_key, source)
    obj.setProperty(shown_key, target)
    if target != current:
        getattr(obj, setter)(target)


def translate_action(action: QtGui.QAction) -> None:
    """``action``'s text (and its icon text, and the name in bold at the start of its tooltip) in the language in
    use; its later changes followed."""
    try:
        if action.isSeparator() or isinstance(action, QtWidgets.QWidgetAction):
            return
        _learn_qt_source(action)
        before = action.text()
        explicit_icon = bool(action.iconText()) and action.iconText() != _qt_stripped(before)
        explicit_icon = explicit_icon or action.property(ICON_SOURCE) is not None
        _apply(action, "text", "setText", SOURCE, SHOWN)
        if explicit_icon:
            _apply(action, "iconText", "setIconText", ICON_SOURCE, ICON_SHOWN, mnemonics=False)
        _tooltip_name(action, before)
        if action.property(WATCHED) is None:
            action.setProperty(WATCHED, True)
            action.changed.connect(lambda a=action: _action_changed(a))
    except RuntimeError:  # (deleted)
        pass


def _learn_qt_source(action: QtGui.QAction) -> None:
    """An action Qt made and translated itself (:data:`_QT_MADE`), never translated here yet: its English kept, as if
    the translator had put Qt's text there."""
    if not _state["qt_made"] or action.property(SOURCE) is not None:
        return
    text = action.text()
    source = _state["qt_made"].get(text)
    if source is not None:
        action.setProperty(SOURCE, source)
        action.setProperty(SHOWN, text)


def _tooltip_name(action: QtGui.QAction, before: str) -> None:
    """A tooltip "<b>Name</b><br>description" made from the action's name: the name in the language in use."""
    tip = action.toolTip()
    source = action.property(SOURCE)
    if not tip.startswith("<b>") or source is None:
        return
    english = split(str(source))[0]
    shown = split(action.text())[0]
    for name in {english, split(before)[0]}:
        prefix = f"<b>{name}</b>"
        if tip.startswith(prefix) and name != shown:
            action.setToolTip(f"<b>{shown}</b>" + tip[len(prefix):])
            return


def _action_changed(action: QtGui.QAction) -> None:
    try:
        shown = action.property(SHOWN)
        if shown is not None and action.text() != str(shown):  # (a new text set by the program: translated too)
            translate_action(action)
    except RuntimeError:
        pass


def translate_widget(widget: QtWidgets.QWidget) -> None:
    """The texts of ``widget`` (a button, a label, a group box, the tabs, a field's hint, a dialog's title) and of its
    actions in the language in use.

    The widget is asked for no other object (a tool button's default action, a label's buddy) unless needed: PySide
    makes the object returned a child of the widget's Python wrapper, and a widget made by Qt itself (a tool bar's
    button, a form's label) gets a wrapper made just for this call — freed with it, the object returned is lost on
    the Python side although the program still holds it ("Internal C++ object (QAction) already deleted": the Back
    button of Help ▸ User manual, in a language other than English).  Its actions are asked of QWidget itself: a
    window of the program may keep something else under the name ``actions``."""
    try:
        if widget.property(KEEP):  # (its texts are data: :data:`KEEP`)
            return
        actions = QtWidgets.QWidget.actions(widget)
        if isinstance(widget, QtWidgets.QAbstractButton):
            # (a tool button with an action — a tool bar's button — shows the action's text, translated with it)
            if not (isinstance(widget, QtWidgets.QToolButton) and actions):
                _apply(widget, "text", "setText", SOURCE, SHOWN)
        elif isinstance(widget, QtWidgets.QLabel):
            if widget.textFormat() != QtCore.Qt.TextFormat.RichText and not _looks_rich(widget.text()):
                _apply(widget, "text", "setText", SOURCE, SHOWN, mnemonics=_label_mnemonics(widget))
        elif isinstance(widget, QtWidgets.QGroupBox):
            _apply(widget, "title", "setTitle", TITLE_SOURCE, TITLE_SHOWN)
        elif isinstance(widget, QtWidgets.QTabBar):
            _translate_tabs(widget)
        elif isinstance(widget, QtWidgets.QLineEdit):
            _apply(widget, "placeholderText", "setPlaceholderText", PLACEHOLDER_SOURCE, PLACEHOLDER_SHOWN,
                   mnemonics=False)
        if (widget.isWindow() and not isinstance(widget, (*_UNTRANSLATED_TITLES, QtWidgets.QMainWindow))) \
                or isinstance(widget, QtWidgets.QDockWidget):
            _apply(widget, "windowTitle", "setWindowTitle", TITLE_SOURCE + "_window", TITLE_SHOWN + "_window",
                   mnemonics=False, title=True)
        for action in actions:
            translate_action(action)
    except RuntimeError:  # (deleted)
        pass


def _label_mnemonics(label: QtWidgets.QLabel) -> bool:
    """Whether the label reads "&" as an accelerator (it has a buddy).  Its buddy is asked only when its text holds
    an "&" — the only text where it matters (a translation holds "&" only where the English does), see
    :func:`translate_widget`."""
    if "&" not in label.text() and "&" not in str(label.property(SOURCE) or ""):
        return False
    return label.buddy() is not None


def _looks_rich(text: str) -> bool:
    return "<" in text and ">" in text


def _translate_tabs(bar: QtWidgets.QTabBar) -> None:
    sources = list(bar.property(TABS_SOURCE) or [])
    shown = list(bar.property(TABS_SHOWN) or [])
    count = bar.count()
    if not count:
        return
    new_sources, new_shown = [], []
    for index in range(count):
        current = bar.tabText(index)
        source = sources[index] if index < len(sources) and index < len(shown) and shown[index] == current else current
        label = portable.platform_label(source)
        target = portable.key_names((translate(label) if _state["table"] else None) or label)
        if target != current:
            bar.setTabText(index, target)
        new_sources.append(source)
        new_shown.append(target)
    bar.setProperty(TABS_SOURCE, new_sources)
    bar.setProperty(TABS_SHOWN, new_shown)


def translate_all(widgets: Iterable[QtWidgets.QWidget] | None = None) -> None:
    """Every widget (and its actions) in the language in use — those of the open windows when a language is chosen.
    A widget that fails is reported and passed over: the others are still translated (a failure must not stop the
    change half-way, the windows left half in the language before — and choosing the language again would not help:
    it is already the one in use).  The column headers a model gives in the language (the data browser's file list:
    :func:`tr`) are asked again: a header draws them only when it repaints."""
    horizontal = QtCore.Qt.Orientation.Horizontal
    for widget in (QtWidgets.QApplication.allWidgets() if widgets is None else widgets):
        try:
            translate_widget(widget)
            if isinstance(widget, QtWidgets.QHeaderView) and widget.orientation() == horizontal and widget.count():
                widget.headerDataChanged(horizontal, 0, widget.count() - 1)
        except Exception:  # noqa: BLE001 (any error of one widget: the others still translated)
            traceback.print_exc()


class Translator(QtCore.QObject):
    """Translates the widgets as they are polished or shown, and the actions as they are added (installed on the
    application while a language other than English is in use — in English too outside Windows:
    :func:`needs_translator`)."""

    TYPES = (QtCore.QEvent.Type.Polish, QtCore.QEvent.Type.Show, QtCore.QEvent.Type.ActionAdded,
             QtCore.QEvent.Type.ActionChanged)

    def eventFilter(self, watched, event) -> bool:  # noqa: N802 (Qt name)
        kind = event.type()
        if kind in self.TYPES and isinstance(watched, QtWidgets.QWidget):
            if kind in (QtCore.QEvent.Type.ActionAdded, QtCore.QEvent.Type.ActionChanged):
                action = event.action()
                if action is not None:
                    translate_action(action)
            else:
                translate_widget(watched)
        return False


def set_language(code: str) -> bool:
    """The program in the language ``code`` (:data:`LANGUAGES`; another code: English) from now on, the open windows
    too.  True if the language changed."""
    code = code if code in CODES else DEFAULT
    app = QtWidgets.QApplication.instance()
    if code == _state["code"]:
        if app is not None:
            _install_translator(app, code)  # (English outside Windows: the texts as the system shows them)
        return False
    try:
        texts = table(code)
    except ImportError:
        texts, code = {}, DEFAULT
    _state["code"], _state["table"] = code, texts
    if app is not None:
        _install_qt_translations(app, code)
        _set_layout_direction(app, code)
        _install_translator(app, code)
        translate_all()  # (the open windows: in the new language, or back in English)
    return True


def _install_translator(app: QtWidgets.QApplication, code: str) -> None:
    """The :class:`Translator` on the application while it is needed (:func:`needs_translator`), removed otherwise."""
    if not needs_translator(code):
        if _state["translator"] is not None:
            app.removeEventFilter(_state["translator"])
            _state["translator"] = None
    elif _state["translator"] is None:
        _state["translator"] = Translator(app)
        app.installEventFilter(_state["translator"])


def _set_layout_direction(app: QtWidgets.QApplication, code: str) -> None:
    """Arabic: the windows from right to left, the pictures and graphs left to right; another language: left to right.
    (Set in every case: Qt would otherwise turn the windows round by itself when its Arabic translations load.)"""
    if right_to_left(code):
        _plots_left_to_right()
        app.setLayoutDirection(QtCore.Qt.LayoutDirection.RightToLeft)
    else:
        app.setLayoutDirection(QtCore.Qt.LayoutDirection.LeftToRight)


def _plots_left_to_right() -> None:
    """The pictures and graphs (pyqtgraph's views, and its plots, axes, colour bars laid out inside them) left to
    right whatever the windows' direction: x grows to the right, the y axis on the left of its graph.  (Graph items
    take the direction of the application when made: each one made from now on is set left to right, and every view
    open now.)"""
    import pyqtgraph as pg

    left_to_right = QtCore.Qt.LayoutDirection.LeftToRight
    if not _state.get("plots_ltr"):
        _state["plots_ltr"] = True
        for cls in (pg.GraphicsView, pg.GraphicsWidget):
            original = cls.__init__

            def __init__(self, *args, _original=original, **kwargs):  # noqa: N807
                _original(self, *args, **kwargs)
                self.setLayoutDirection(left_to_right)

            cls.__init__ = __init__
    for widget in QtWidgets.QApplication.allWidgets():
        if isinstance(widget, pg.GraphicsView):
            widget.setLayoutDirection(left_to_right)
            scene = widget.scene()
            for item in (scene.items() if scene is not None else ()):
                if isinstance(item, QtWidgets.QGraphicsWidget):
                    item.setLayoutDirection(left_to_right)


def _install_qt_translations(app: QtWidgets.QApplication, code: str) -> None:
    """Qt's own texts (standard buttons, dialogs) in the language: its "qtbase" translations."""
    if _state["qt"] is not None:
        app.removeTranslator(_state["qt"])
        _state["qt"] = None
    _state["qt_made"] = {}
    if code == DEFAULT:
        return
    translator = QtCore.QTranslator(app)
    folder = QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.LibraryPath.TranslationsPath)
    if translator.load(f"qtbase_{code}", folder) or translator.load(f"qtbase_{code.split('_')[0]}", folder):
        app.installTranslator(translator)
        _state["qt"] = translator
        # (Qt's translation -> English, of the texts Qt translates only when it makes them)
        _state["qt_made"] = {shown: source for context, sources in _QT_MADE for source in sources
                             if (shown := QtCore.QCoreApplication.translate(context, source)) != source}
