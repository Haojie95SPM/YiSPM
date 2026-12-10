# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Texts, file names and headers in the Programming interface (user's wish: the parts of a file's name, its header
lines and metadata, as a graphical programming language's string and file tools give them).

* **Text** — *Split text* (at a separator, into lines or words, or at a regular expression), *Part of a text* (e.g.
  part 2 of a name split at "_"), *Scan text* (a template {a}_{b}_{c}mK_{d} read back: the opposite of Format text),
  *Match pattern* (a regular expression: the match, its groups, what is before and after), *Number in text* (the
  numbers written in a text, with their units: "340mK" → 0.34 K — the k-th one, or the one in a unit), *Text subset*,
  *Replace text*, *Change text* (upper / lower case, spaces), *Text length*.
* **Information** — *Header lines* (the text at the start of a file, line by line: its header), *Header value* (the
  line of a header that has a name, and the value after it — on the same line or the next one), *All metadata* (every
  entry of a file's header and information: names, values as texts, the numbers as values for a table, all as a text).
  File information and Metadata value (:mod:`.routine_logic`) give the parts of a file's path and one metadata value.
* **Lists** — *Find in list* (the first item that contains, starts with… a pattern: e.g. a line of a header).
* **Outputs** — *Write text file* (a line per file — e.g. the file's name and values taken from its name and header —
  written when every file is done).

Nothing here fails for what it does not find (a pattern, a number, a header line): *Found* says so, for an *If*.
"""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import TYPE_CHECKING

from ..core.units import BASE_UNITS, parse_quantity, parse_unit

if TYPE_CHECKING:
    from .routine_blocks import Block, RunState
# (the blocks' own module and the logic's are imported where they are used: routine_blocks gathers this module's
# blocks when it is imported, so this module must not need it to be imported first)

HEADER_BYTES = 4_000_000  # the start of a file read for its header, at most
# Where a header ends (the data after it: binary or columns of numbers) in the common formats
HEADER_ENDS = (b":SCANIT_END:", b":HEADER_END:", b"[DATA]", b"[Header end]", b"[Data]")
FIELDS = "abcd"  # the fields of Scan text


# ---------------------------------------------------------------------------------------------------------- texts
def split_text(text: str, how: str, separator: str = "_", drop_empty: bool = False) -> list[str]:
    """``text`` cut: at ``separator`` ("separator"), into lines ("lines"), words ("spaces") or at a regular expression
    ("regex"); ``drop_empty``: no empty part."""
    text = str(text)
    if how == "lines":
        parts = text.splitlines()
    elif how == "spaces":
        parts = text.split()
    elif how == "regex":
        try:
            parts = re.split(separator, text) if separator else [text]
        except re.error as error:
            raise ValueError(f"The regular expression “{separator}”: {error}") from error
        parts = [part for part in parts if part is not None]
    else:
        parts = text.split(separator) if separator else list(text)
    return [part for part in parts if part.strip()] if drop_empty else parts


def text_part(text: str, separator: str, index: int) -> tuple[str, int]:
    """Part ``index`` (0 the first, −1 the last) of ``text`` cut at ``separator``, and how many parts there are."""
    parts = split_text(text, "separator", separator)
    if not -len(parts) <= index < len(parts):
        raise ValueError(f"No part {index} in “{text}” cut at “{separator}”: {len(parts)} part(s) (0: the first, "
                         "−1: the last)")
    return parts[index], len(parts)


def scan_pattern(template: str, case: bool = False) -> re.Pattern:
    """A template of Scan text — fields {a} {b} {c} {d} (any text, as short as can be), * (anything, left out), the
    rest as written — as a regular expression of the whole text."""
    pieces, used = [], set()
    for token in re.split(r"(\{[^{}]*\}|\*)", str(template)):
        if token == "*":
            pieces.append(".*?")
        elif token.startswith("{") and token.endswith("}"):
            name = token[1:-1].strip().lower()
            if name not in FIELDS:
                raise ValueError(f"“{token}” is not a field of the template: use {{a}} {{b}} {{c}} {{d}}, and * for "
                                 "a part to leave out")
            if name in used:
                raise ValueError(f"{token} is twice in the template")
            used.add(name)
            pieces.append(f"(?P<{name}>.*?)")
        else:
            pieces.append(re.escape(token))
    return re.compile("^" + "".join(pieces) + "$", re.DOTALL | (0 if case else re.IGNORECASE))


def scan_text(text: str, template: str, case: bool = False) -> dict[str, str] | None:
    """The fields of ``template`` read in ``text`` ({a}: its text…); None: the text is not written so."""
    match = scan_pattern(template, case).match(str(text))
    if match is None:
        return None
    return {name: match.groupdict().get(name) or "" for name in FIELDS}


def match_pattern(text: str, pattern: str, case: bool = False) -> dict:
    """The first match of the regular expression ``pattern`` in ``text``: "found", "match", "groups" (three: the
    first groups, "" when none), "before", "after"."""
    text = str(text)
    try:
        found = re.search(pattern, text, 0 if case else re.IGNORECASE)
    except re.error as error:
        raise ValueError(f"The regular expression “{pattern}”: {error}") from error
    if found is None:
        return {"found": False, "match": "", "groups": ["", "", ""], "before": text, "after": ""}
    groups = [g if g is not None else "" for g in found.groups()[:3]]
    return {"found": True, "match": found.group(0), "groups": groups + [""] * (3 - len(groups)),
            "before": text[:found.start()], "after": text[found.end():]}


_NUMBER = re.compile(r"\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?")
_UNIT = re.compile(r"[A-Za-zµμΩ°%]{1,5}")


def _si(unit: str) -> bool:
    """A unit of the SI with a prefix or not (mV, pA, nm, K, Hz…)."""
    return parse_unit(unit)[1] in BASE_UNITS


def numbers_in_text(text: str) -> list[dict]:
    """The numbers written in ``text``, in order, each with its unit: "token" ("340mK"), "value" (340, as written),
    "unit" ("mK"), "si" (0.34: in SI), "si_unit" ("K").  The unit: the letters right after the number (not the start
    of a word: 1Tantalum has none), or after one space a unit of the SI (500 mV; not "240206 data").  A number inside a
    word (Au111, Z2) is not one; a minus counts only before a number that does not follow a letter or a digit
    (2024-02-06: three numbers, none negative)."""
    text = str(text)
    found = []
    for match in _NUMBER.finditer(text):
        start, end = match.span()
        before = text[start - 1] if start else ""
        if before.isalnum() or before == ".":  # (a part of a word or of another number)
            continue
        sign = ""
        if before and before in "-+−":
            ahead = text[start - 2] if start >= 2 else ""
            if not ahead.isalnum():
                sign = "-" if before in "-−" else ""
        unit = ""
        spaced = text[end:end + 1] == " "
        unit_match = _UNIT.match(text, end + 1 if spaced else end)
        if unit_match is not None:
            word = unit_match.group(0)
            ends_word = not text[unit_match.end():unit_match.end() + 1].isalpha()  # (5nm_; not 1Tantalum)
            if ends_word and (not spaced or _si(word)):
                unit = word
        value = float(sign + match.group(0))
        factor, si_unit = parse_unit(unit) if unit else (1.0, "")
        found.append({"token": sign + match.group(0) + (" " if spaced and unit else "") + unit, "value": value,
                      "unit": unit, "si": value * factor, "si_unit": si_unit})
    return found


def number_in_text(text: str, index: int = 0, unit: str = "") -> dict | None:
    """The number ``index`` (0 the first, −1 the last) of :func:`numbers_in_text` — of those in ``unit`` (any prefix:
    "K" finds 340mK and 4.2K; "V" finds 500mV) when one is given; None: none there."""
    numbers = numbers_in_text(text)
    wanted = str(unit).strip()
    if wanted:
        base = parse_unit(wanted)[1]
        numbers = [n for n in numbers if n["unit"] and (n["unit"] == wanted or n["si_unit"] == base)]
    if not -len(numbers) <= index < len(numbers) or not numbers:
        return None
    return numbers[index]


CHANGES = {"upper": "UPPER CASE", "lower": "lower case", "capitalise": "Capitalised Words",
           "trim": "Spaces at the ends removed", "no_spaces": "Every space removed"}


def change_text(text: str, how: str) -> str:
    text = str(text)
    return {"upper": text.upper, "lower": text.lower, "capitalise": text.title, "trim": text.strip,
            "no_spaces": lambda: re.sub(r"\s+", "", text)}.get(how, lambda: text)()


def replace_text(text: str, find: str, replace: str, every: bool = True, regex: bool = False,
                 case: bool = True) -> tuple[str, int]:
    """``text`` with ``find`` replaced by ``replace`` (every time, or the first), and how many times."""
    if not find:
        return str(text), 0
    pattern = find if regex else re.escape(find)
    try:
        compiled = re.compile(pattern, 0 if case else re.IGNORECASE)
        return compiled.subn(replace if regex else replace.replace("\\", "\\\\"), str(text), count=0 if every else 1)
    except re.error as error:
        raise ValueError(f"The regular expression “{find}”: {error}") from error


# ---------------------------------------------------------------------------------------------------------- headers
def header_lines(path: Path, most: int = 1000, stop: str = "") -> list[str]:
    """The lines of text at the start of ``path`` — its header: up to ``stop`` (a text; empty: where the data begin —
    the end of the header of the common formats, binary data, a NUL byte), ``most`` lines at most."""
    with open(path, "rb") as handle:
        raw = handle.read(HEADER_BYTES)
    ends = [raw.find(stop.encode("utf-8"))] if stop else [raw.find(marker) for marker in HEADER_ENDS]
    ends = [end for end in ends if end >= 0] + [raw.find(b"\0") if b"\0" in raw else len(raw)]
    raw = raw[:min(ends)]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    lines = []
    for line in text.splitlines():
        if line and sum(1 for c in line if ord(c) < 32 and c != "\t") > 0.1 * len(line):
            break  # (binary data: not text any more)
        lines.append(line.rstrip())
        if len(lines) >= most:
            break
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


_NAME_END = re.compile(r"\t|=|:\s")  # (where the name of a header line ends: "Name\tvalue", "Name = value", "Name: value")


def header_value(lines: list[str], key: str) -> dict:
    """The line of ``lines`` with ``key`` (case not minded) in its name — the part before its first tab, "=" or ": "
    ("Bias>Bias (V)\\t0.9", "Bias: -2 V", ":BIAS:") —, else anywhere in it: "found", "line", "value" — what follows
    the name on its line, else (the name alone on its line: ":BIAS:") the next line that is not empty; a name in a row
    of a table (tab-separated names, their values in the same columns of the next row): the value in its column."""
    wanted = str(key).strip().lower()
    if not wanted:
        raise ValueError("Type the name to look for in the header (e.g. Bias, Setpoint, Date)")

    def below(k: int) -> str:
        return next((later.strip() for later in lines[k + 1:] if later.strip()), "")

    for k, line in enumerate(lines):  # (the name of a line first: "Experiment\tbias spectroscopy" is not Bias)
        end = _NAME_END.search(line)
        name = line[:end.start()] if end else line
        if wanted in name.lower():
            value = line[end.end():].strip() if end else ""
            return {"found": True, "line": line, "value": value or below(k)}
    for k, line in enumerate(lines):
        position = line.lower().find(wanted)
        if position < 0:
            continue
        cells = line.split("\t")
        column = next((c for c, cell in enumerate(cells) if wanted in cell.lower()), None)
        following = next((later for later in lines[k + 1:] if later.strip()), "")
        if column is not None and len(cells) > 2 and len(following.split("\t")) == len(cells):
            # (a table: names on a line, their values in the same columns of the next — :Z-CONTROLLER:'s Setpoint)
            return {"found": True, "line": line, "value": following.split("\t")[column].strip()}
        value = re.sub(r"^[\s=:,;>|\t]+", "", line[position + len(wanted):]).strip()
        return {"found": True, "line": line, "value": value or below(k)}
    return {"found": False, "line": "", "value": ""}


_UNIT_IN_NAME = re.compile(r"[(\[]([^()\[\]]+)[)\]]\s*$")  # "Bias (V)", "Z [nm]"


def metadata_entries(datasets) -> list[tuple[str, object]]:
    """Every entry of the information and of the header of ``datasets`` (the first of a name kept), as (name,
    value): the information's names, the header's as "Module>Name"."""
    from .name_fields import _header_items  # (here: it needs the program's windows' modules)

    entries, seen = [], set()
    for dataset in datasets:
        for name, value in list((getattr(dataset, "info", {}) or {}).items()) + list(
                _header_items(getattr(dataset, "metadata", {}) or {})):
            if str(name) not in seen:
                seen.add(str(name))
                entries.append((str(name), value))
    return entries


def entry_text(value) -> str:
    if isinstance(value, (tuple, list)) and len(value) == 2 and isinstance(value[0], (int, float)) \
            and isinstance(value[1], str):
        return f"{value[0]:g} {value[1]}".strip()
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value)
    return str(value)


def entry_number(name: str, value) -> tuple[float, str] | None:
    """An entry as a number in SI with its unit — (value, unit) of the information; a header's number with the unit
    its name gives ("Bias (V)", "Z [nm]") — None: not a number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (tuple, list)) and len(value) == 2 and isinstance(value[0], (int, float)) \
            and isinstance(value[1], str):
        return float(value[0]), value[1]
    if isinstance(value, (int, float)):
        number = float(value)
    elif isinstance(value, str) and re.fullmatch(r"\s*[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?\s*", value):
        number = float(value)
    else:
        return None
    unit = _UNIT_IN_NAME.search(name)
    if unit:
        factor, si = parse_unit(unit.group(1).strip())  # (a unit of its own, e.g. "deg": as written)
        return number * factor, si
    return (number, "") if math.isfinite(number) else None


def _wanted(name: str, filter_text: str) -> bool:
    words = [w.strip().lower() for w in str(filter_text).split(";") if w.strip()]
    return not words or any(word in name.lower() for word in words)


# ---------------------------------------------------------------------------------------------------------- blocks
def _datasets(value, state: RunState) -> list:
    """The datasets of a wire: a file's (read once), or the data itself."""
    if isinstance(value, Path):
        return list(state.load(value))
    return [value]


def _split(inputs, p, state):
    parts = split_text(inputs["Text"], p["how"], p["separator"], bool(p["drop_empty"]))
    return {"List": parts, "Count": float(len(parts))}


def _part(inputs, p, state):
    from .routine_logic import _num_or

    part, count = text_part(inputs["Text"], p["separator"], int(_num_or(inputs, "Index", p["index"])))
    return {"Part": part, "Count": float(count)}


def _scan(inputs, p, state):
    found = scan_text(inputs["Text"], p["template"], bool(p["case"]))
    fields = found or {name: "" for name in FIELDS}
    return {"A": fields["a"], "B": fields["b"], "C": fields["c"], "D": fields["d"], "Found": found is not None}


def _match(inputs, p, state):
    found = match_pattern(inputs["Text"], p["pattern"], bool(p["case"]))
    return {"Found": found["found"], "Match": found["match"], "Group 1": found["groups"][0],
            "Group 2": found["groups"][1], "Group 3": found["groups"][2], "Before": found["before"],
            "After": found["after"]}


def _number_in(inputs, p, state):
    numbers = numbers_in_text(inputs["Text"])
    found = number_in_text(inputs["Text"], int(p["index"]), p["unit"])
    every = [n["si"] for n in numbers]
    if found is None:
        return {"Number": math.nan, "Value": math.nan, "Unit": "", "Text": "", "Found": False, "All": every}
    return {"Number": found["si"], "Value": found["value"], "Unit": found["unit"], "Text": found["token"],
            "Found": True, "All": every}


def _subset(inputs, p, state):
    text, start, length = str(inputs["Text"]), int(p["start"]), int(p["length"])
    begin = start if start >= 0 else max(0, len(text) + start)
    return {"Text": text[begin:begin + length] if length > 0 else text[begin:]}


def _replace(inputs, p, state):
    text, count = replace_text(inputs["Text"], p["find"], p["replace"], p["which"] == "all", bool(p["regex"]),
                               bool(p["case"]))
    return {"Text": text, "Count": float(count)}


def _header_lines(inputs, p, state):
    lines = header_lines(Path(inputs["File"]), int(p["most"]), p["stop"])
    return {"Lines": lines, "Text": "\n".join(lines), "Count": float(len(lines))}


def _header_value(inputs, p, state):
    key = ("header lines", str(inputs["File"]))
    lines = state._loaded.get(key)
    if lines is None:  # (read once per file, whatever the number of Header value blocks; forgotten at the next file)
        lines = header_lines(Path(inputs["File"]))
        state._loaded[key] = lines
    found = header_value(lines, p["key"])
    number = parse_quantity(found["value"])[0] if found["found"] else math.nan
    return {"Value": found["value"], "Number": number if math.isfinite(number) else math.nan,
            "Line": found["line"], "Found": found["found"]}


def _all_metadata(inputs, p, state):
    entries = [(name, value) for name, value in metadata_entries(_datasets(inputs["Data"], state))
               if _wanted(name, p["filter"])]
    texts = [entry_text(value) for _name, value in entries]
    numbers = {}
    for name, value in entries:
        number = entry_number(name, value)
        if number is not None:  # (its unit taken from its name: not twice in a table, "Bias>Bias (V) (V)")
            plain = _UNIT_IN_NAME.sub("", name).strip() if _UNIT_IN_NAME.search(name) else name
            numbers[plain if plain and plain not in numbers else name] = number
    return {"Names": [name for name, _value in entries], "Texts": texts, "Values": numbers,
            "Text": "\n".join(f"{name} = {text}" for (name, _value), text in zip(entries, texts)),
            "Count": float(len(entries))}


def _find_in_list(inputs, p, state):
    from .routine_logic import text_matches

    for index, item in enumerate(list(inputs["List"])):
        if text_matches(str(item), p["pattern"], p["mode"], bool(p["case"])):
            return {"Item": item, "Index": float(index), "Found": True}
    return {"Item": "", "Index": -1.0, "Found": False}


def text_file_path(p: dict, state: RunState) -> Path:
    from .routine_blocks import RESULTS_FOLDER

    if p.get("path"):
        return Path(p["path"])
    return (state.first_folder or Path.cwd()) / RESULTS_FOLDER / "routine text.txt"


def _write_text(inputs, p, state):
    value = inputs["Text"]
    lines = [str(v) for v in value] if isinstance(value, (list, tuple)) else str(value).splitlines() or [""]
    state.texts.setdefault(state.node_id, []).extend(lines)
    return {}


def _finish_text(p: dict, state: RunState, node_id: int) -> None:
    lines = state.texts.get(node_id, [])
    if not lines:
        return
    path = text_file_path(p, state)
    path.parent.mkdir(parents=True, exist_ok=True)
    keep = bool(p.get("append")) and path.exists()
    with path.open("a" if keep else "w", encoding="utf-8") as handle:
        if p.get("first") and not keep:
            handle.write(f"{p['first']}\n")
        handle.write("\n".join(lines) + "\n")
    state.written.append(path)


SPLITS = {"separator": "At a separator", "lines": "Into lines", "spaces": "Into words (at spaces)",
          "regex": "At a regular expression"}


def catalogue() -> list[Block]:
    from .routine_blocks import (ANY, BOOL, DATA, FILE, LIST, NUMBER, RESULTS_FOLDER, TEXT, VALUES, Block, Param,
                                 Port)
    from .routine_logic import MATCHES

    TEXT_IN, FOUND = Port("Text", (TEXT,)), Port("Found", BOOL)  # noqa: N806 (as the other catalogues' constants)
    return [
        # ------------------------------------------------------------ text
        Block("split_text", "Split text", "Text",
              "A text cut into a list of texts: at a separator (e.g. the parts of a file name at “_”), into lines (a "
              "header), into words, or at a regular expression.",
              (TEXT_IN,), (Port("List", LIST), Port("Count", NUMBER)),
              (Param("how", "Cut", "choice", "separator", SPLITS),
               Param("separator", "Separator", "text", "_", tip="The separator (cut at a separator), or the regular "
                                                                "expression"),
               Param("drop_empty", "Leave out empty parts", "bool", False)),
              _split, summary=lambda p: f"at “{p.get('separator')}”" if p.get("how") == "separator"
              else SPLITS.get(p.get("how"), "")),
        Block("text_part", "Part of a text", "Text",
              "One part of a text cut at a separator (0 the first, −1 the last): e.g. part 2 of “TaSSe_240206_340mK_127” "
              "at “_” is “340mK”.",
              (TEXT_IN, Port("Index", (NUMBER,), optional=True)), (Port("Part", TEXT), Port("Count", NUMBER)),
              (Param("separator", "Separator", "text", "_"),
               Param("index", "Part (not wired)", "int", 0, minimum=-100000, maximum=100000,
                     tip="0: the first part, 1: the second… −1: the last")),
              _part, summary=lambda p: f"part {p.get('index')} at “{p.get('separator')}”"),
        Block("scan_text", "Scan text", "Text",
              "A text read with a template (the opposite of Format text): {a} {b} {c} {d} take what is there, * leaves "
              "a part out, the rest must be as written — e.g. {a}_{b}_{c}mK_{d} on “TaSSe_240206_340mK_127”: a = TaSSe, "
              "b = 240206, c = 340, d = 127.  Found: written so.",
              (TEXT_IN,), (Port("A", TEXT), Port("B", TEXT), Port("C", TEXT), Port("D", TEXT), FOUND),
              (Param("template", "Template", "text", "{a}_{b}_{c}"),
               Param("case", "Case matters", "bool", False)),
              _scan, summary=lambda p: p.get("template", "")),
        Block("match_pattern", "Match pattern", "Text",
              "The first match of a regular expression in a text: the match, its groups ( … ), what is before and "
              "after; Found: there is one (e.g. (\\d+)mK finds 340mK, group 1: 340).",
              (TEXT_IN,), (FOUND, Port("Match", TEXT), Port("Group 1", TEXT), Port("Group 2", TEXT),
                           Port("Group 3", TEXT), Port("Before", TEXT), Port("After", TEXT)),
              (Param("pattern", "Regular expression", "text", r"(\d+)"),
               Param("case", "Case matters", "bool", False)),
              _match, summary=lambda p: p.get("pattern", "")),
        Block("number_in_text", "Number in text", "Text",
              "A number written in a text, with its unit and prefix: the first (0), the second (1)… the last (−1), or "
              "the one in a unit — “K” finds 340mK (0.34 K), “V” finds 500mV; Number in SI, Value as written; Found: "
              "there is one; All: every number of the text (SI).",
              (TEXT_IN,), (Port("Number", NUMBER), Port("Value", NUMBER), Port("Unit", TEXT), Port("Text", TEXT),
                           FOUND, Port("All", LIST)),
              (Param("index", "Which", "int", 0, minimum=-1000, maximum=1000,
                     tip="0: the first number, 1: the second… −1: the last (of those in the unit, if one is typed)"),
               Param("unit", "In the unit", "text", "", tip="E.g. K, V, A, m, Hz (any prefix: mK, mV, pA, nm); "
                                                            "empty: any number")),
              _number_in, summary=lambda p: f"#{p.get('index')}" + (f" in {p.get('unit')}" if p.get("unit") else "")),
        Block("text_subset", "Text subset", "Text",
              "Part of a text by place: from a character (0 the first; −3: three from the end), so many characters "
              "(0: to the end).",
              (TEXT_IN,), (Port("Text", TEXT),),
              (Param("start", "From", "int", 0, minimum=-100000, maximum=100000),
               Param("length", "Characters", "int", 0, minimum=0, maximum=100000, tip="0: to the end")),
              _subset, summary=lambda p: f"[{p.get('start')}: +{p.get('length') or 'end'}]"),
        Block("replace_text", "Replace text", "Text",
              "A text with a part replaced by another (every time or the first): e.g. “_” by a space, “.sxm” by "
              "nothing; with a regular expression if chosen.  Count: how many times.",
              (TEXT_IN,), (Port("Text", TEXT), Port("Count", NUMBER)),
              (Param("find", "Find", "text", "_"), Param("replace", "Replace by", "text", " "),
               Param("which", "Replace", "choice", "all", {"all": "Every time", "first": "The first time"}),
               Param("regex", "Regular expression", "bool", False), Param("case", "Case matters", "bool", True)),
              _replace, summary=lambda p: f"“{p.get('find')}” → “{p.get('replace')}”"),
        Block("change_text", "Change text", "Text", "A text in upper or lower case, capitalised, its spaces removed "
                                                    "at its ends or everywhere.",
              (TEXT_IN,), (Port("Text", TEXT),), (Param("how", "Change", "choice", "trim", CHANGES),),
              lambda i, p, s: {"Text": change_text(i["Text"], p["how"])},
              summary=lambda p: CHANGES.get(p.get("how"), "")),
        Block("text_length", "Text length", "Text", "How many characters a text has.",
              (TEXT_IN,), (Port("Number", NUMBER),), (), lambda i, p, s: {"Number": float(len(str(i["Text"])))}),
        # ------------------------------------------------------------ information
        Block("header_lines", "Header lines", "Information",
              "The text at the start of a file — its header — line by line: up to where its data begin (the end of "
              "the header of the common formats, binary data), or up to a text of your own.",
              (Port("File", (FILE,)),), (Port("Lines", LIST), Port("Text", TEXT), Port("Count", NUMBER)),
              (Param("most", "Lines at most", "int", 1000, minimum=1, maximum=1_000_000),
               Param("stop", "Up to", "text", "", tip="A text where the header ends (e.g. [DATA]); empty: found by "
                                                      "the program")),
              _header_lines, summary=lambda p: f"up to “{p['stop']}”" if p.get("stop") else ""),
        Block("header_value", "Header value", "Information",
              "The value of a name in a file's header lines (e.g. Bias, Scan>speed, :Z-CONTROLLER:): what follows the "
              "name on its line, or the next line when the name is alone on its own; as a text and as a number (with "
              "its unit if written).  Found: the name is there.",
              (Port("File", (FILE,)),), (Port("Value", TEXT), Port("Number", NUMBER), Port("Line", TEXT), FOUND),
              (Param("key", "Name", "text", "Bias", tip="As written in the header (or part of it; case not minded)"),),
              _header_value, summary=lambda p: p.get("key", "")),
        Block("all_metadata", "All metadata", "Information",
              "Every entry of a file's header and information (or only those whose name has one of the words typed, "
              "a; b): their names and values as lists of texts, the numbers among them as values (for a Table of "
              "values), and all as a text (name = value, a line each).",
              (Port("Data", DATA + (FILE,)),),
              (Port("Names", LIST), Port("Texts", LIST), Port("Values", VALUES), Port("Text", TEXT),
               Port("Count", NUMBER)),
              (Param("filter", "Names with", "text", "", tip="Words of the names (a; b: either); empty: every entry"),),
              _all_metadata, summary=lambda p: p.get("filter", "") or "every entry"),
        # ------------------------------------------------------------ lists
        Block("find_in_list", "Find in list", "Lists",
              "The first item of a list that contains, starts with… a pattern (e.g. the line of a header with “Bias”), "
              "and its index; Found: there is one (else index −1).",
              (Port("List", (LIST,)),), (Port("Item", ANY), Port("Index", NUMBER), FOUND),
              (Param("mode", "Test", "choice", "contains", MATCHES), Param("pattern", "Pattern", "text", ""),
               Param("case", "Case matters", "bool", False)),
              _find_in_list, summary=lambda p: f"{MATCHES.get(p.get('mode'), '')} “{p.get('pattern')}”"),
        # ------------------------------------------------------------ outputs
        Block("write_text", "Write text file", "Outputs",
              "Texts written in a text file, a line per file (a list: a line per item) — e.g. a file's name and the "
              "values read from its name and header (Format text) —, when every file is done.",
              (Port("Text", (ANY,)),), (),
              (Param("path", "Text file", "save_file", "",
                     tip=f"Empty: “routine text.txt” in a folder “{RESULTS_FOLDER}” next to the first file"),
               Param("first", "First line", "text", "", tip="E.g. the names of the columns (empty: none)"),
               Param("append", "Add to the end of the file", "bool", False,
                     tip="Keep what the file has (else it is written anew at each run)")),
              _write_text, finish=_finish_text,
              summary=lambda p: Path(p.get("path") or "routine text.txt").name),
    ]
