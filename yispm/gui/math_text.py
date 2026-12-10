# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
r"""LaTeX math in the texts of graphs and maps (user's wish): what is typed between dollar signs — ``$V_\mathrm{bias}$``,
``$\Delta E$``, ``$10^{12}$``, ``$\mu$m``, ``$dI/dV$``, ``$\sqrt{T/T_c}$`` — is drawn as printed, in the rich text the
graphs already draw: letters in italics (numbers, function names and capital Greek letters upright), subscripts and
superscripts, Greek letters and symbols, spaces around relations (=, ≈, ≤) and operators (+, −, ×).  It stays text —
the copies and the pictures saved (PNG, SVG, PDF, Enhanced Metafile) keep it as text, in the font of the graph —,
where a picture of a typeset formula would be a bitmap in another font.

* :func:`tex_html` — one formula (the text between the dollar signs) as HTML;
* :func:`math_html` — an HTML text (an axis title, a legend name, a text on a graph) with each ``$…$`` replaced;
* :func:`math_parts` — a text split into its plain parts and its formulas (texts on maps, written with their own
  marks: :func:`.image_style.marked_html`);
* :func:`install` — pyqtgraph's axis titles, legends and plot titles (``AxisItem``, ``LabelItem``) drawn with them.

``\$`` writes a dollar sign; a dollar sign without its pair stays as typed; a text without a dollar sign is never
changed.  What is understood: ``^`` and ``_`` (a character or a ``{group}``), Greek letters, ``\mathrm``, ``\text``,
``\mathit``, ``\mathbf``, ``\operatorname``, ``\frac{a}{b}`` (written a/b, in brackets when needed), ``\sqrt``, accents
(``\hat``, ``\bar``, ``\tilde``, ``\vec``, ``\dot``, ``\ddot``, ``\overline``), function names (``\sin``, ``\exp``,
``\ln``…), relations, operators, arrows and symbols (``\pm``, ``\times``, ``\approx``, ``\leq``, ``\propto``,
``\infty``, ``\partial``, ``\nabla``, ``\hbar``, ``\AA``, ``\circ``…), spaces (``\,`` ``\;`` ``\quad``) and ``\left``,
``\right``.  An unknown command is written as typed (so that it shows).  Nothing here uses Qt but :func:`install`.
"""

from __future__ import annotations

import html
import re

# ------------------------------------------------------------------------------------------------- the tables
GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ϵ", "varepsilon": "ε", "zeta": "ζ", "eta": "η",
    "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ",
    "pi": "π", "varpi": "ϖ", "rho": "ρ", "varrho": "ϱ", "sigma": "σ", "varsigma": "ς", "tau": "τ", "upsilon": "υ",
    "phi": "ϕ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ", "Upsilon": "Υ",
    "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
}
# Symbols: (character, kind) — "bin" an operator (spaces around it), "rel" a relation (wider spaces), "ord" a symbol,
# "op" a large operator, "open" / "close" brackets, "punct" punctuation
SYMBOLS = {
    "pm": ("±", "bin"), "mp": ("∓", "bin"), "times": ("×", "bin"), "cdot": ("·", "bin"), "div": ("÷", "bin"),
    "ast": ("∗", "bin"), "star": ("⋆", "bin"), "circ": ("∘", "bin"), "bullet": ("•", "bin"), "cap": ("∩", "bin"),
    "cup": ("∪", "bin"), "wedge": ("∧", "bin"), "vee": ("∨", "bin"), "oplus": ("⊕", "bin"), "otimes": ("⊗", "bin"),
    "setminus": ("∖", "bin"),
    "approx": ("≈", "rel"), "simeq": ("≃", "rel"), "sim": ("∼", "rel"), "cong": ("≅", "rel"), "equiv": ("≡", "rel"),
    "neq": ("≠", "rel"), "ne": ("≠", "rel"), "leq": ("≤", "rel"), "le": ("≤", "rel"), "geq": ("≥", "rel"),
    "ge": ("≥", "rel"), "ll": ("≪", "rel"), "gg": ("≫", "rel"), "propto": ("∝", "rel"), "in": ("∈", "rel"),
    "notin": ("∉", "rel"), "ni": ("∋", "rel"), "subset": ("⊂", "rel"), "supset": ("⊃", "rel"),
    "subseteq": ("⊆", "rel"), "supseteq": ("⊇", "rel"), "perp": ("⊥", "rel"), "parallel": ("∥", "rel"),
    "mid": ("∣", "rel"), "to": ("→", "rel"), "rightarrow": ("→", "rel"), "leftarrow": ("←", "rel"),
    "gets": ("←", "rel"), "leftrightarrow": ("↔", "rel"), "Rightarrow": ("⇒", "rel"), "Leftarrow": ("⇐", "rel"),
    "Leftrightarrow": ("⇔", "rel"), "longrightarrow": ("⟶", "rel"), "mapsto": ("↦", "rel"), "uparrow": ("↑", "rel"),
    "downarrow": ("↓", "rel"), "updownarrow": ("↕", "rel"), "rightleftharpoons": ("⇌", "rel"),
    "infty": ("∞", "ord"), "partial": ("∂", "ord"), "nabla": ("∇", "ord"), "hbar": ("ħ", "ord"),
    "hslash": ("ℏ", "ord"), "ell": ("ℓ", "ord"), "Re": ("ℜ", "ord"), "Im": ("ℑ", "ord"), "aleph": ("ℵ", "ord"),
    "emptyset": ("∅", "ord"), "varnothing": ("∅", "ord"), "forall": ("∀", "ord"), "exists": ("∃", "ord"),
    "neg": ("¬", "ord"), "angle": ("∠", "ord"), "triangle": ("△", "ord"), "prime": ("′", "ord"),
    "dagger": ("†", "ord"), "ddagger": ("‡", "ord"), "AA": ("Å", "ord"), "angstrom": ("Å", "ord"),
    "degree": ("°", "ord"), "deg": ("°", "ord"), "ldots": ("…", "ord"), "dots": ("…", "ord"), "cdots": ("⋯", "ord"),
    "vdots": ("⋮", "ord"), "surd": ("√", "ord"), "Box": ("□", "ord"), "square": ("□", "ord"),
    "sum": ("∑", "op"), "prod": ("∏", "op"), "int": ("∫", "op"), "iint": ("∬", "op"), "oint": ("∮", "op"),
    "langle": ("⟨", "open"), "rangle": ("⟩", "close"), "lfloor": ("⌊", "open"), "rfloor": ("⌋", "close"),
    "lceil": ("⌈", "open"), "rceil": ("⌉", "close"), "lbrace": ("{", "open"), "rbrace": ("}", "close"),
    "vert": ("|", "ord"), "Vert": ("‖", "ord"), "|": ("‖", "ord"),
    "{": ("{", "open"), "}": ("}", "close"), "$": ("$", "ord"), "%": ("%", "ord"), "&": ("&", "ord"),
    "#": ("#", "ord"), "_": ("_", "ord"),
}
FUNCTIONS = ("sin", "cos", "tan", "cot", "sec", "csc", "sinh", "cosh", "tanh", "coth", "arcsin", "arccos", "arctan",
             "exp", "ln", "log", "lg", "max", "min", "sup", "inf", "lim", "det", "dim", "arg", "sgn", "Tr", "tr", "erf")
SPACES = {",": "\u2009", ":": "\u2005", ">": "\u2005", ";": "\u2004", " ": " ", "quad": "\u2003",
          "qquad": "\u2003\u2003", "!": "", "enspace": "\u2002", "thinspace": "\u2009"}
FONTS = {"mathrm": "roman", "rm": "roman", "operatorname": "roman", "textrm": "text", "text": "text",
         "mbox": "text", "textup": "text", "mathit": "italic", "textit": "italic", "mathbf": "bold",
         "textbf": "bold", "boldsymbol": "bolditalic", "bm": "bolditalic", "mathsf": "roman", "mathtt": "roman",
         "mathcal": "roman", "mathbb": "roman", "mathnormal": "math"}
ACCENTS = {"hat": "\u0302", "widehat": "\u0302", "bar": "\u0304", "overline": "\u0305", "tilde": "\u0303",
           "widetilde": "\u0303", "vec": "\u20d7", "dot": "\u0307", "ddot": "\u0308", "check": "\u030c",
           "breve": "\u0306", "acute": "\u0301", "grave": "\u0300", "underline": "\u0332"}
SIZES = frozenset({"left", "right", "big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr", "biggl", "biggr",
                   "displaystyle", "textstyle", "scriptstyle", "limits", "nolimits"})
CHARACTERS = {"-": ("−", "bin"), "+": ("+", "bin"), "*": ("∗", "bin"), "=": ("=", "rel"), "<": ("<", "rel"),
              ">": (">", "rel"), ":": (":", "rel"), ",": (",", "punct"), ";": (";", "punct"), "(": ("(", "open"),
              "[": ("[", "open"), ")": (")", "close"), "]": ("]", "close"), "!": ("!", "close"), "/": ("/", "ord"),
              "|": ("|", "ord"), "'": ("′", "ord"), "~": ("\u00a0", "space"), ".": (".", "ord")}
THIN, REL_SPACE = "\u2009", " "
DOLLAR = "&#36;"  # a dollar sign written in HTML (\$, or one without its pair): never read as math by a second look
MATH = re.compile(r"(?<!\\)\$(.+?)(?<!\\)\$", re.S)
_TOKEN = re.compile(r"\\([A-Za-z]+)\s*|\\(.)|(\s+)|(.)", re.S)


# ------------------------------------------------------------------------------------------------- the parser
class _Piece:
    """A part of a formula: its HTML, its kind (for the spaces between parts) and its text without marks."""

    __slots__ = ("html", "kind", "text")

    def __init__(self, html_text: str, kind: str = "ord", text: str = ""):
        self.html, self.kind, self.text = html_text, kind, text


def _styled(text: str, style: str) -> str:
    escaped = html.escape(text, quote=False)
    if style in ("math", "italic"):
        return f"<i>{escaped}</i>"
    if style == "bold":
        return f"<b>{escaped}</b>"
    if style == "bolditalic":
        return f"<b><i>{escaped}</i></b>"
    return escaped


def _combined(html_text: str, mark: str) -> str:
    """``mark`` (a combining accent) after each character of ``html_text`` outside its tags and entities."""
    out, k = [], 0
    while k < len(html_text):
        c = html_text[k]
        if c == "<":
            end = html_text.find(">", k)
            end = len(html_text) - 1 if end < 0 else end
            out.append(html_text[k:end + 1])
            k = end + 1
        elif c == "&":
            end = html_text.find(";", k)
            end = k if end < 0 else end
            out.append(html_text[k:end + 1] + mark)
            k = end + 1
        else:
            out.append(c + (mark if not c.isspace() else ""))
            k += 1
    return "".join(out)


class _Parser:
    def __init__(self, tex: str):
        self.tokens: list[tuple[str, str]] = []  # (kind: "cmd" / "char" / "space", value)
        for m in _TOKEN.finditer(tex):
            if m.group(1) is not None:
                self.tokens.append(("cmd", m.group(1)))
            elif m.group(2) is not None:
                self.tokens.append(("cmd", m.group(2)))
            elif m.group(3) is not None:
                self.tokens.append(("space", m.group(3)))
            else:
                self.tokens.append(("char", m.group(4)))
        self.pos = 0

    def _peek(self) -> tuple[str, str] | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _next(self) -> tuple[str, str] | None:
        token = self._peek()
        self.pos += token is not None
        return token

    def _skip_spaces(self) -> None:
        while (token := self._peek()) is not None and token[0] == "space":
            self.pos += 1

    # -- groups
    def sequence(self, style: str = "math", until_brace: bool = False) -> list[_Piece]:
        pieces: list[_Piece] = []
        while (token := self._peek()) is not None:
            kind, value = token
            if until_brace and kind == "char" and value == "}":
                self.pos += 1
                break
            if kind == "char" and value in "^_":
                self.pos += 1
                argument = self.argument(style)
                tag = "sup" if value == "^" else "sub"
                script = f"<{tag}>{_joined(argument)}</{tag}>"
                if pieces and pieces[-1].kind != "space":
                    pieces[-1].html += script
                    pieces[-1].text += "".join(p.text for p in argument)
                else:
                    pieces.append(_Piece(script, "ord", "".join(p.text for p in argument)))
                continue
            if kind == "char" and value == "'" and pieces:  # a prime on what precedes it
                self.pos += 1
                pieces[-1].html += "′"
                continue
            piece = self.atom(style)
            if piece is not None:
                pieces.append(piece)
        return pieces

    def argument(self, style: str) -> list[_Piece]:
        """The argument of a command or a script: a {group}, else one token."""
        self._skip_spaces()
        token = self._peek()
        if token is None:
            return []
        if token == ("char", "{"):
            self.pos += 1
            return self.sequence(style, until_brace=True)
        if token[0] == "char" and token[1] == "}":
            return []
        piece = self.atom(style)
        return [piece] if piece is not None else []

    def _optional(self) -> list[_Piece] | None:
        """An optional argument [ … ] (the index of a root), or None."""
        self._skip_spaces()
        if self._peek() != ("char", "["):
            return None
        self.pos += 1
        start = self.pos
        depth = 0
        while (token := self._peek()) is not None:
            if token == ("char", "{"):
                depth += 1
            elif token == ("char", "}"):
                depth -= 1
            elif token == ("char", "]") and depth <= 0:
                break
            self.pos += 1
        inner = _Parser("")
        inner.tokens = self.tokens[start:self.pos]
        self.pos += self._peek() is not None  # (the "]")
        return inner.sequence("math")

    # -- one part
    def atom(self, style: str) -> _Piece | None:
        token = self._next()
        if token is None:
            return None
        kind, value = token
        if kind == "space":
            return _Piece(value, "space", value) if style == "text" else None
        if kind == "cmd":
            return self.command(value, style)
        if value == "{":
            pieces = self.sequence(style, until_brace=True)
            return _Piece(_joined(pieces), "ord", "".join(p.text for p in pieces))
        if value == "}":
            return None  # (a brace without its pair: left out)
        if style == "text":
            return _Piece(html.escape(value, quote=False), "ord", value)
        if value.isalpha():
            italic = style if style in ("math", "italic", "bold", "bolditalic") else "roman"
            if italic == "math" and not value.isascii():
                italic = "roman"  # (letters typed as such, e.g. µ, Å: upright)
            return _Piece(_styled(value, italic), "ord", value)
        if value in CHARACTERS:
            char, char_kind = CHARACTERS[value]
            if char_kind == "space":
                return _Piece(char, "space", " ")
            return _Piece(html.escape(char, quote=False), char_kind, char)
        return _Piece(_styled(value, "bold" if style in ("bold", "bolditalic") else "roman"), "ord", value)

    def command(self, name: str, style: str) -> _Piece | None:
        if name in SPACES:
            return _Piece(SPACES[name], "space", " ")
        if name == "\\":
            return _Piece("<br>", "space", "\n")
        if name in SIZES:
            if name in ("left", "right"):
                self._skip_spaces()
                if self._peek() == ("char", "."):  # (\left. : no bracket)
                    self.pos += 1
            return None
        if name in GREEK:
            letter = GREEK[name]
            upright = name[0].isupper() or style in ("roman", "text")
            shown = _styled(letter, "bold" if style == "bold" else "roman" if upright else
                            "bolditalic" if style == "bolditalic" else "math")
            return _Piece(shown, "ord", letter)
        if name in FUNCTIONS:
            return _Piece(html.escape(name, quote=False), "op", name)
        if name in SYMBOLS:
            char, kind = SYMBOLS[name]
            return _Piece(html.escape(char, quote=False), kind, char)
        if name in FONTS:
            pieces = self.argument(FONTS[name])
            return _Piece(_joined(pieces), "ord", "".join(p.text for p in pieces))
        if name in ACCENTS:
            pieces = self.argument(style)
            mark = ACCENTS[name]
            return _Piece(_combined(_joined(pieces), mark), "ord", "".join(p.text for p in pieces))
        if name in ("frac", "dfrac", "tfrac", "cfrac"):
            top, bottom = self.argument(style), self.argument(style)
            text = "".join(p.text for p in top) + "/" + "".join(p.text for p in bottom)
            return _Piece(f"{_bracketed(top)}/{_bracketed(bottom)}", "ord", text)
        if name == "sqrt":
            index = self._optional()
            pieces = self.argument(style)
            root = f"<sup>{_joined(index)}</sup>√" if index else "√"
            inner = _joined(pieces)
            if len(pieces) > 1 or any(p.kind in ("bin", "rel") for p in pieces):
                inner = f"({inner})"
            return _Piece(root + inner, "ord", "√" + "".join(p.text for p in pieces))
        # unknown: written as typed (so that it shows)
        return _Piece(html.escape("\\" + name, quote=False), "ord", "\\" + name)


def _joined(pieces: list[_Piece]) -> str:
    """The pieces' HTML with the spaces of their kinds: around a relation, around an operator between two
    operands (not a sign: −1, x = −1), after punctuation and after a function name followed by an operand."""
    out = []
    for k, piece in enumerate(pieces):
        before = next((p for p in reversed(pieces[:k]) if p.kind != "space"), None)
        after = next((p for p in pieces[k + 1:] if p.kind != "space"), None)
        kind = piece.kind
        if kind == "bin" and (before is None or before.kind in ("bin", "rel", "open", "punct", "op")
                              or after is None):
            kind = "ord"  # (a sign)
        if kind == "rel" and before is not None and after is not None:
            out.append(f"{REL_SPACE}{piece.html}{REL_SPACE}")
        elif kind == "bin":
            out.append(f"{THIN}{piece.html}{THIN}")
        elif kind == "punct" and after is not None:
            out.append(piece.html + THIN)
        elif kind == "op" and after is not None and after.kind not in ("open", "punct", "close", "rel", "bin"):
            out.append(piece.html + THIN)
        else:
            out.append(piece.html)
    return "".join(out)


def _bracketed(pieces: list[_Piece]) -> str:
    """A part of a fraction, in brackets when it holds an operator or a relation (a + b)/c."""
    text = _joined(pieces)
    if any(p.kind in ("bin", "rel") for p in pieces) and len(pieces) > 1:
        return f"({text})"
    return text


# ------------------------------------------------------------------------------------------------- the texts
def tex_html(tex: str) -> str:
    """One formula (the text between the dollar signs, LaTeX math) as HTML (a dollar sign in it written as
    :data:`DOLLAR`)."""
    return _joined(_Parser(tex).sequence("math")).replace("</i><i>", "").replace("$", DOLLAR)


def math_parts(text: str) -> list[tuple[bool, str]]:
    """``text`` as (formula?, part) pairs: the parts between dollar signs (without them) are formulas; in the others
    ``\\$`` is a dollar sign.  A text without a dollar sign: one plain part."""
    if "$" not in text:
        return [(False, text)]
    parts, start = [], 0
    for m in MATH.finditer(text):
        if m.start() > start:
            parts.append((False, text[start:m.start()].replace("\\$", "$")))
        parts.append((True, m.group(1)))
        start = m.end()
    if start < len(text):
        parts.append((False, text[start:].replace("\\$", "$")))
    return parts


def math_html(text: str) -> str:
    """An HTML text with each ``$…$`` replaced by its HTML (:func:`tex_html`); unchanged without a dollar sign.  The
    formulas' characters may be written as HTML entities (``&lt;``): read as such."""
    if not isinstance(text, str) or "$" not in text:
        return text
    return "".join(tex_html(html.unescape(part)) if formula else part.replace("$", DOLLAR)
                   for formula, part in math_parts(text))


def has_math(text: str) -> bool:
    return isinstance(text, str) and any(formula for formula, _part in math_parts(text))


# ------------------------------------------------------------------------------------------------- pyqtgraph
_installed = False


def install() -> None:
    """pyqtgraph's axis titles (``AxisItem``), legend names and plot titles (``LabelItem``) drawn with their formulas
    (:func:`math_html`).  The texts themselves are kept as typed (``labelText``, ``LabelItem.text``)."""
    global _installed
    if _installed:
        return
    import pyqtgraph as pg

    update_label = pg.AxisItem._updateLabel

    def _update_label(self):  # noqa: N802 (pyqtgraph's name)
        update_label(self)
        text = self.labelString()
        if "$" in text:
            self.label.setHtml(math_html(text))
            self._adjustSize()
            self.picture = None
            self.update()

    set_text = pg.LabelItem.setText

    def _set_text(self, text, **args):  # noqa: N802 (pyqtgraph's name)
        set_text(self, math_html(text), **args)
        self.text = text

    pg.AxisItem._updateLabel = _update_label
    pg.LabelItem.setText = _set_text
    _installed = True
