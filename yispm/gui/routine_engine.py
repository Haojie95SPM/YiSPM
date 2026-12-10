# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Routines of the Programming interface (user's wish): blocks (:mod:`.routine_blocks`) joined by wires — a diagram
drawn instead of code — run on one file or many, one after the other.

* :class:`Routine`: its blocks (:class:`Node`: the block, its settings, its place on the diagram) and wires
  (:class:`Wire`: an output to an input).  A wire joins only an output to an input taking its type (*Anything* takes
  and gives every type, checked when the routine runs), never makes a loop, and an input takes one wire (a new one
  replaces it).  Saved as JSON (``*.yiroutine``).  A loop's or a subroutine's diagram is a routine too (``kind``
  "loop" or "sub"), kept in its block's settings.
* :meth:`Routine.problems`: what keeps it from running (a Files block, every input wired, an output block, the
  diagrams of its loops…).
* :func:`run`: for every file of its Files block, every block that leads to an output block (saving, a table, a
  window, a probe, Collect across files), in the order of the wires — dataflow, as a block runs once what it takes is
  there.  The branch of an *If* not taken carries :data:`.routine_blocks.INACTIVE`: its blocks do not run.  A block
  that cannot run sends its error on (:class:`.routine_blocks.Failure`): *Default on error* catches it, an output block
  reaching it reports the file failed, and the next file goes on.  The blocks after *Collect across files* run once,
  when every file is done.  Nothing of the program is changed by a run: the files read are only read.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .routine_blocks import (ANY, BLOCKS, INACTIVE, TYPES, Failure, RunState, SkipFile, StopRun, _files, accepts,
                             kind_of)

EXTENSION = ".yiroutine"
FILE_FILTER = f"YiSPM routines (*{EXTENSION})"
MARK = "yispm_routine"  # (in a routine's file)
VERSION = 2
TERMINALS_IN = ("loop_iteration", "sub_input")
TERMINALS_OUT = ("loop_next", "sub_output")


class RoutineError(ValueError):
    """A wire that cannot be drawn, a routine that cannot run or be read."""


@dataclass
class Node:
    id: int
    block: str
    params: dict[str, Any]
    x: float = 0.0
    y: float = 0.0


@dataclass(frozen=True)
class Wire:
    source: int
    output: str
    target: int
    input: str


def compatible(output_type: str, input_types: tuple[str, ...]) -> bool:
    """Whether an output of ``output_type`` may be wired into an input taking ``input_types`` (Anything: every type,
    checked when the routine runs)."""
    return output_type == ANY or ANY in input_types or output_type in input_types


def body_kind(structure: str) -> str:
    """The kind of the diagram of a loop or a subroutine."""
    return "sub" if structure == "sub" else "loop"


@dataclass
class Routine:
    nodes: dict[int, Node] = field(default_factory=dict)
    wires: list[Wire] = field(default_factory=list)
    name: str = "Untitled routine"
    kind: str = "top"  # "top": a routine; "loop", "sub": the diagram of a loop, of a subroutine

    # ------------------------------------------------------------ editing
    def allows(self, block: str) -> str:
        """Why ``block`` cannot be in this diagram ("": it can)."""
        definition = BLOCKS[block]
        if definition.context and definition.context != self.kind:
            where = {"top": "the routine itself (not in a loop or a subroutine)", "loop": "the diagram of a loop",
                     "sub": "the diagram of a subroutine"}[definition.context]
            return f"{definition.title} belongs in {where}"
        if block == "files" and self.kind != "top":
            return "The Files block belongs in the routine itself: a loop's diagram takes what the loop gives it"
        return ""

    def add(self, block: str, x: float = 0.0, y: float = 0.0, params: dict | None = None) -> Node:
        if block not in BLOCKS:
            raise RoutineError(f"Unknown block “{block}”")
        reason = self.allows(block)
        if reason:
            raise RoutineError(reason)
        node_id = max(self.nodes, default=0) + 1
        values = BLOCKS[block].defaults()
        values.update(copy.deepcopy(params or {}))
        node = Node(node_id, block, BLOCKS[block].checked(values), float(x), float(y))
        self.nodes[node_id] = node
        return node

    def remove(self, node_id: int) -> None:
        self.nodes.pop(node_id, None)
        self.wires = [w for w in self.wires if node_id not in (w.source, w.target)]

    def wire_into(self, target: int, input_name: str) -> Wire | None:
        return next((w for w in self.wires if w.target == target and w.input == input_name), None)

    def leads_to(self, start: int, goal: int) -> bool:
        """Whether a path of wires goes from block ``start`` to block ``goal``."""
        seen, todo = set(), [start]
        while todo:
            current = todo.pop()
            if current == goal:
                return True
            if current in seen:
                continue
            seen.add(current)
            todo += [w.target for w in self.wires if w.source == current]
        return False

    def can_connect(self, source: int, output: str, target: int, input_name: str) -> str:
        """Why output ``output`` of ``source`` cannot be wired into ``input_name`` of ``target`` ("": it can)."""
        if source not in self.nodes or target not in self.nodes:
            return "No such block"
        if source == target:
            return "A block cannot be wired to itself"
        out_port = next((p for p in BLOCKS[self.nodes[source].block].outputs if p.name == output), None)
        in_port = next((p for p in BLOCKS[self.nodes[target].block].inputs if p.name == input_name), None)
        if out_port is None or in_port is None:
            return "No such input or output"
        if not compatible(out_port.types[0], in_port.types):
            return (f"{TYPES[out_port.types[0]]} cannot go into “{input_name}” "
                    f"(it takes {' or '.join(TYPES[t] for t in in_port.types)})")
        if self.leads_to(target, source):
            return "This wire would make a loop (to repeat, use a For loop or a While loop)"
        return ""

    def connect(self, source: int, output: str, target: int, input_name: str) -> Wire:
        """Wire an output into an input (replacing the wire already in that input).  Raises RoutineError."""
        reason = self.can_connect(source, output, target, input_name)
        if reason:
            raise RoutineError(reason)
        self.wires = [w for w in self.wires if not (w.target == target and w.input == input_name)]
        wire = Wire(source, output, target, input_name)
        self.wires.append(wire)
        return wire

    def disconnect(self, wire: Wire) -> None:
        self.wires = [w for w in self.wires if w != wire]

    # ------------------------------------------------------------ the order and the parts of a run
    def order(self) -> list[int]:
        """The blocks in an order where every block comes after those wired into it."""
        incoming = {n: 0 for n in self.nodes}
        for wire in self.wires:
            incoming[wire.target] += 1
        ready = sorted(n for n, count in incoming.items() if count == 0)
        ordered = []
        while ready:
            current = ready.pop(0)
            ordered.append(current)
            for wire in self.wires:
                if wire.source == current:
                    incoming[wire.target] -= 1
                    if incoming[wire.target] == 0:
                        ready.append(wire.target)
            ready.sort()
        if len(ordered) != len(self.nodes):
            raise RoutineError("The wires make a loop")
        return ordered

    def sources(self) -> list[Node]:
        return [n for n in self.nodes.values() if n.block == "files"]

    def _ancestors(self, starts) -> set[int]:
        found, todo = set(), list(starts)
        while todo:
            current = todo.pop()
            if current in found:
                continue
            found.add(current)
            todo += [w.source for w in self.wires if w.target == current]
        return found

    def _descendants(self, starts) -> set[int]:
        found, todo = set(), list(starts)
        while todo:
            current = todo.pop()
            if current in found:
                continue
            found.add(current)
            todo += [w.target for w in self.wires if w.source == current]
        return found

    def needed(self) -> set[int]:
        """The blocks that lead to an output block, a probe, Collect across files or a loop's / subroutine's outputs
        (the others need not run)."""
        ends = [n for n, node in self.nodes.items()
                if BLOCKS[node.block].is_output() or node.block in TERMINALS_OUT]
        return self._ancestors(ends)

    def collects(self) -> list[int]:
        return [n for n, node in self.nodes.items() if node.block == "collect"]

    def final(self) -> set[int]:
        """The blocks after Collect across files (run once, when every file is done)."""
        collects = self.collects()
        return self._descendants(collects) - set(collects)

    def file_dependent(self) -> set[int]:
        """The blocks that depend on the file being processed."""
        return self._descendants([n.id for n in self.sources()])

    # ------------------------------------------------------------ checks
    def problems(self) -> list[str]:
        """What keeps the routine (or this diagram) from running (empty: it can run)."""
        found = []
        if self.kind == "top":
            sources = self.sources()
            if not sources:
                found.append("Add a Files block (Inputs): the files the routine runs on")
            elif len(sources) > 1:
                found.append("Keep one Files block: the routine runs on its files one after the other")
            if not any(BLOCKS[n.block].is_output() for n in self.nodes.values()):
                found.append("Add an output block (Outputs): save a picture, data or text, a table of values, or a "
                             "window")
        else:
            ins = [n for n in self.nodes.values() if n.block in TERMINALS_IN]
            outs = [n for n in self.nodes.values() if n.block in TERMINALS_OUT]
            what = "Loop iteration" if self.kind == "loop" else "Subroutine inputs"
            if len(ins) != 1:
                found.append(f"Keep one {what} block in this diagram")
            if len(outs) > 1:
                found.append(f"Keep one {'Loop next' if self.kind == 'loop' else 'Subroutine outputs'} block")
        for node in self.nodes.values():
            block = BLOCKS[node.block]
            reason = self.allows(node.block)
            if reason:
                found.append(f"{block.title} (block {node.id}): {reason}")
            for port in block.inputs:
                if not port.optional and self.wire_into(node.id, port.name) is None:
                    found.append(f"{block.title} (block {node.id}): its input “{port.name}” is not wired")
            if block.structure:
                try:
                    body = Routine.from_dict(node.params.get("body") or {}, kind=body_kind(block.structure))
                except RoutineError as error:
                    found.append(f"{block.title} (block {node.id}): its diagram cannot be read: {error}")
                else:
                    found += [f"{block.title} (block {node.id}) ▸ {p}" for p in body.problems()]
        try:
            self.order()
        except RoutineError as error:
            found.append(str(error))
            return found
        if self.kind == "top" and self.collects():
            final, collects = self.final(), set(self.collects())
            per_file = self.file_dependent() - final - collects
            for wire in self.wires:
                if wire.target in final and wire.source in per_file:
                    target, source = BLOCKS[self.nodes[wire.target].block], BLOCKS[self.nodes[wire.source].block]
                    found.append(f"{target.title} (block {wire.target}) runs once after every file (it follows Collect "
                                 f"across files) but takes “{wire.input}” from {source.title} (block {wire.source}), "
                                 "which runs for each file: collect that too")
        return found

    # ------------------------------------------------------------ files
    def to_dict(self) -> dict:
        return {MARK: VERSION, "name": self.name, "kind": self.kind,
                "nodes": [{"id": n.id, "block": n.block, "params": n.params, "x": round(n.x, 1), "y": round(n.y, 1)}
                          for n in self.nodes.values()],
                "wires": [{"source": w.source, "output": w.output, "target": w.target, "input": w.input}
                          for w in self.wires]}

    @classmethod
    def from_dict(cls, data, kind: str | None = None) -> Routine:
        if not isinstance(data, dict) or MARK not in data:
            raise RoutineError("Not a routine of this program")
        routine = cls(name=str(data.get("name") or "Untitled routine"),
                      kind=kind or str(data.get("kind") or "top"))
        unknown = []
        for item in data.get("nodes", []):
            block = item.get("block")
            if block not in BLOCKS:
                unknown.append(str(block))
                continue
            node_id = int(item["id"])
            routine.nodes[node_id] = Node(node_id, block, BLOCKS[block].checked(dict(item.get("params") or {})),
                                          float(item.get("x", 0)), float(item.get("y", 0)))
        if unknown:
            raise RoutineError(f"Blocks this version does not know: {', '.join(sorted(set(unknown)))}")
        for item in data.get("wires", []):
            try:
                routine.connect(int(item["source"]), str(item["output"]), int(item["target"]), str(item["input"]))
            except (KeyError, TypeError, ValueError) as error:
                raise RoutineError(f"A wire of the routine cannot be drawn: {error}") from error
        return routine

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=1, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path, kind: str | None = None) -> Routine:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise RoutineError(f"Not a routine file: {error}") from error
        return cls.from_dict(data, kind)


# ---------------------------------------------------------------- running
@dataclass
class Report:
    """What a run did: the files run on, those done, skipped, failed (and why), the files written, the messages."""
    files: list[Path] = field(default_factory=list)
    done: int = 0
    failed: list[tuple[Path, str]] = field(default_factory=list)
    skipped: list[tuple[Path, str]] = field(default_factory=list)
    written: list[Path] = field(default_factory=list)
    tables: dict[int, list[dict]] = field(default_factory=dict)
    messages: list[str] = field(default_factory=list)
    cancelled: bool = False
    stopped: str = ""

    def text(self) -> str:
        line = f"{self.done} of {len(self.files)} file(s) done"
        if self.skipped:
            line += f", {len(self.skipped)} skipped"
        if self.failed:
            line += f", {len(self.failed)} failed"
        if self.cancelled:
            line += ", stopped"
        if self.stopped:
            line += f", stopped by “{self.stopped}”"
        lines = [line]
        lines += [f"✗ {path.name}: {why}" for path, why in self.failed]
        lines += [f"– {path.name}: skipped ({why})" for path, why in self.skipped[:20]]
        if self.written:
            lines.append(f"{len(self.written)} file(s) written, e.g. {self.written[0]}")
        return "\n".join(lines)


def files_of(routine: Routine, selected: Callable[[], list] | None = None) -> list[Path]:
    """The files the routine runs on (its Files block)."""
    sources = routine.sources()
    if not sources:
        return []
    return _files(sources[0].params, selected)


def _block_output(block, node, inputs: dict, state: RunState, failures: list[str]) -> dict:
    """``block`` run on ``inputs`` (see the module): its outputs — {} when it does not run (a branch not taken), the
    error on each output when it fails (an output block: the error kept in ``failures``)."""
    failure = next((v for v in inputs.values() if isinstance(v, Failure)), None)
    if failure is not None and not block.errors_ok:
        if block.is_output():
            failures.append(failure.message)
        return {p.name: failure for p in block.outputs}
    optional = {p.name for p in block.inputs if p.optional}
    if not block.inactive_ok:
        if any(v is INACTIVE for name, v in inputs.items() if name not in optional):
            return {}  # (the branch of an If not taken: this block does not run)
        inputs = {name: v for name, v in inputs.items() if v is not INACTIVE}
    for port in block.inputs:
        value = inputs.get(port.name, INACTIVE)
        if value is INACTIVE or isinstance(value, Failure):
            continue
        if not accepts(port.types, value):
            message = (f"{block.title}: its input “{port.name}” received {TYPES.get(kind_of(value), '?')}, it takes "
                       f"{' or '.join(TYPES[t] for t in port.types)}")
            if block.is_output():
                failures.append(message)
            return {p.name: Failure(message) for p in block.outputs}
    try:
        return block.run(inputs, node.params, state) or {}
    except (SkipFile, StopRun):
        raise
    except Exception as error:  # (any block may fail on a file in its own way: its error flows on)
        message = f"{block.title}: {error}" if str(error) else f"{block.title}: {type(error).__name__}"
        if block.is_output():
            failures.append(message)
            return {}
        return {p.name: Failure(message) for p in block.outputs}


def _evaluate(routine: Routine, state: RunState, order: list[int], outputs: dict, failures: list[str],
              cancel: Callable[[str], bool] | None = None) -> bool:
    """Run the blocks of ``order`` (those already in ``outputs`` given); False when ``cancel(title)`` asked to stop."""
    for node_id in order:
        if node_id in outputs:
            continue
        node = routine.nodes[node_id]
        block = BLOCKS[node.block]
        if block.run is None:  # (a note, the outputs of a loop's diagram: read by the loop)
            outputs[node_id] = {}
            continue
        if cancel is not None and not cancel(block.title):
            return False
        inputs = {}
        for wire in routine.wires:
            if wire.target == node_id:
                source = outputs.get(wire.source)
                inputs[wire.input] = INACTIVE if source is None else source.get(wire.output, INACTIVE)
        state.node_id = node_id
        outputs[node_id] = _block_output(block, node, inputs, state, failures)
    return True


def _body_runner(state: RunState) -> Callable[[dict, dict], dict]:
    """How a loop or a subroutine runs its diagram: its inputs block given ``feeds``, its blocks run, what its outputs
    block receives returned."""
    def run_body(body: dict, feeds: dict) -> dict:
        key = id(body)
        cached = state.cache.get(key)
        if cached is None or cached[0] is not body:
            kinds = {n.get("block") for n in body.get("nodes", [])}
            diagram = Routine.from_dict(body, kind="sub" if "sub_input" in kinds else "loop")
            ordered = [n for n in diagram.order() if n in diagram.needed()]
            terminal_in = next((n for n in diagram.nodes.values() if n.block in TERMINALS_IN), None)
            terminal_out = next((n for n in diagram.nodes.values() if n.block in TERMINALS_OUT), None)
            cached = (body, diagram, ordered, terminal_in, terminal_out)
            state.cache[key] = cached
        _body, diagram, ordered, terminal_in, terminal_out = cached
        outputs: dict[int, dict] = {}
        if terminal_in is not None:
            outputs[terminal_in.id] = dict(feeds)
        failures: list[str] = []
        _evaluate(diagram, state, ordered, outputs, failures)
        if failures:
            raise ValueError(failures[0])
        result = {}
        if terminal_out is not None:
            for wire in diagram.wires:
                if wire.target == terminal_out.id:
                    source = outputs.get(wire.source)
                    result[wire.input] = INACTIVE if source is None else source.get(wire.output, INACTIVE)
        return result
    return run_body


def run(routine: Routine, *, selected: Callable[[], list] | None = None,
        open_window: Callable[[Any], object] | None = None,
        progress: Callable[[int, int, Path, str], bool] | None = None,
        controls: dict[int, Any] | None = None, log: Callable[[str], None] | None = None,
        open_3d: Callable[[Any], object] | None = None, limit: int | None = None) -> Report:
    """Run ``routine`` on its files (see the module).  ``selected``: the files selected in the data browser;
    ``open_window``: shows a dataset in a window; ``progress(index, count, path, block)`` is told of each step and
    returns False to stop; ``controls``: the front panel's values (by block; the others: their own); ``log``: each
    message of a Probe or a Message at once; ``limit``: only so many files (the first: a test).  Raises RoutineError if
    the routine cannot run (:meth:`Routine.problems`) or has no file."""
    problems = routine.problems()
    if problems:
        raise RoutineError("\n".join(problems))
    files = files_of(routine, selected)
    if not files:
        raise RoutineError("No file to run on: select files in the data browser, or list them (or a folder) in the "
                           "Files block")
    if limit is not None:
        files = files[:max(1, int(limit))]
    needed, final = routine.needed(), routine.final()
    ordered = routine.order()
    per_file = [n for n in ordered if n in needed and n not in final]
    collects = set(routine.collects())
    final_needed = routine._ancestors(final) - collects if final else set()
    after = [n for n in ordered if n in final_needed and (n in final or n not in routine.file_dependent())]
    state = RunState(count=len(files), open_window=open_window, controls=dict(controls or {}), log=log,
                     open_3d=open_3d)
    state.run_body = _body_runner(state)
    report = Report(files=list(files))
    source = routine.sources()[0].id
    for index, path in enumerate(files):
        state.begin(path, index)
        outputs: dict[int, dict] = {source: {"File": Path(path)}}
        failures: list[str] = []

        def cancel(title: str, index=index, path=path) -> bool:
            return progress is None or progress(index, len(files), Path(path), title)

        try:
            going = _evaluate(routine, state, per_file, outputs, failures, cancel)
        except SkipFile as reason:
            report.skipped.append((Path(path), str(reason)))
            continue
        except StopRun as reason:
            report.stopped = str(reason)
            going = True
        if not going:
            report.cancelled = True
            break
        if failures:
            report.failed.append((Path(path), failures[0]))
        else:
            report.done += 1
        if report.stopped:
            break
    if after and not report.cancelled:
        outputs = {c: {"List": list(state.collected.get(c, []))} for c in collects}
        failures = []
        state.path = None
        try:
            _evaluate(routine, state, after, outputs, failures)
        except (SkipFile, StopRun) as reason:
            failures.append(str(reason))
        if failures:
            report.failed.append((Path("after every file"), failures[0]))
    for node_id in per_file + after:
        node = routine.nodes[node_id]
        block = BLOCKS[node.block]
        if block.finish is not None:
            try:
                block.finish(node.params, state, node_id)
            except Exception as error:  # (e.g. a table file open in another program)
                report.failed.append((Path(files[0]), f"{block.title}: {error}"))
    report.written = list(state.written)
    report.tables = state.tables
    report.messages = list(state.messages)
    return report


# ---------------------------------------------------------------- examples
def _chain(routine: Routine, steps: list[tuple[str, dict]], x0: float = 0.0, y: float = 0.0) -> list[Node]:
    """Blocks wired one after the other (each block's first output into the next one's first input)."""
    nodes, x = [], x0
    for block, params in steps:
        node = routine.add(block, x, y, params)
        if nodes:
            out = BLOCKS[nodes[-1].block].outputs[0].name
            routine.connect(nodes[-1].id, out, node.id, BLOCKS[block].inputs[0].name)
        nodes.append(node)
        x += 240
    return nodes


def _example_pictures() -> Routine:
    routine = Routine(name="Level and save pictures")
    _chain(routine, [("files", {}), ("read_image", {}), ("plane", {}), ("flatten", {}), ("save_picture", {})])
    return routine


def _example_roughness() -> Routine:
    routine = Routine(name="Roughness table of every image")
    _chain(routine, [("files", {}), ("read_image", {}), ("plane", {}), ("roughness", {}), ("table", {})])
    return routine


def _example_fft() -> Routine:
    routine = Routine(name="2D FFT of every image")
    nodes = _chain(routine, [("files", {}), ("read_image", {}), ("plane", {}), ("fft2d", {}),
                             ("save_picture", {"pattern": "{file}_{channel}_FFT"})])
    picture = routine.add("save_picture", nodes[2].x + 240, 200)
    routine.connect(nodes[2].id, "Image", picture.id, "Image")
    return routine


def _example_grid() -> Routine:
    routine = Routine(name="Average spectrum of every grid")
    _chain(routine, [("files", {}), ("read_grid", {}), ("grid_average", {}), ("curve_smooth", {}),
                     ("save_text", {})])
    return routine


def _example_spectra() -> Routine:
    routine = Routine(name="Smooth and differentiate spectra")
    nodes = _chain(routine, [("files", {}), ("read_curves", {}), ("curve_smooth", {}), ("curve_derivative", {}),
                             ("save_text", {"pattern": "{file}_derivative"})])
    values = routine.add("curve_values", nodes[2].x + 240, 200)
    routine.connect(nodes[2].id, "Curves", values.id, "Curves")
    table = routine.add("table", values.x + 240, 200)
    routine.connect(values.id, "Values", table.id, "Values A")
    return routine


def _example_decision() -> Routine:
    """If: only the images flatter than a roughness limit saved; the others told in the messages."""
    routine = Routine(name="Save only the flat images (If)")
    files, read, plane, rough = _chain(routine, [("files", {}), ("read_image", {}), ("plane", {}), ("roughness", {})])
    rms = routine.add("get_value", rough.x + 240, 0, {"name": "RMS"})
    routine.connect(rough.id, "Values", rms.id, "Values")
    limit = routine.add("compare", rms.x + 240, 0, {"op": "<", "b": 2e-10})
    routine.connect(rms.id, "Number", limit.id, "A")
    choice = routine.add("if", limit.x + 240, 160)
    routine.connect(limit.id, "Result", choice.id, "Condition")
    routine.connect(plane.id, "Image", choice.id, "Data")
    save = routine.add("save_picture", choice.x + 260, 100)
    routine.connect(choice.id, "True", save.id, "Image")
    text = routine.add("format_text", choice.x + 260, 300, {"template": "{file}: too rough (RMS {a:.3g} m)"})
    routine.connect(rms.id, "Number", text.id, "A")
    message = routine.add("message", text.x + 260, 300)
    routine.connect(text.id, "Text", message.id, "Text")
    gate = routine.add("if", text.x, 440)
    routine.connect(limit.id, "Result", gate.id, "Condition")
    routine.connect(text.id, "Text", gate.id, "Data")
    routine.disconnect(routine.wire_into(message.id, "Text"))
    routine.connect(gate.id, "False", message.id, "Text")
    return routine


def _example_average() -> Routine:
    """Collect across files: one picture of the average of all the images."""
    routine = Routine(name="Average of all the images (across files)")
    _chain(routine, [("files", {}), ("read_image", {}), ("plane", {}), ("collect", {})])
    average = routine.add("average_images", 960, 180, {"method": "mean", "align": True})
    routine.connect(4, "List", average.id, "List")
    save = routine.add("save_picture", 1200, 180, {"pattern": "average of {n} images"})
    routine.connect(average.id, "Image", save.id, "Image")
    return routine


def _example_names() -> Routine:
    """Texts, file names and headers (user's wish): every file's temperature read in its name ("…_340mK_…"), its bias
    in its header, written as a line per file of a text file; its Bias and Set point metadata in a table."""
    routine = Routine(name="File names and headers to a text file")
    files = routine.add("files", 0, 0)
    info = routine.add("file_info", 240, 0)
    routine.connect(files.id, "File", info.id, "File")
    temperature = routine.add("number_in_text", 520, 0, {"unit": "K"})
    routine.connect(info.id, "Name", temperature.id, "Text")
    bias = routine.add("header_value", 520, 260, {"key": "Bias"})
    routine.connect(files.id, "File", bias.id, "File")
    line = routine.add("format_text", 800, 100, {"template": "{a}\t{b:.4g}\t{c:.4g}"})
    routine.connect(info.id, "Full name", line.id, "A")
    routine.connect(temperature.id, "Number", line.id, "B")
    routine.connect(bias.id, "Number", line.id, "C")
    written = routine.add("write_text", 1060, 100, {"first": "File\tT (K)\tBias (V)"})
    routine.connect(line.id, "Text", written.id, "Text")
    metadata = routine.add("all_metadata", 240, 440, {"filter": "Bias>Bias; Set point"})
    routine.connect(files.id, "File", metadata.id, "Data")
    table = routine.add("table", 520, 480)
    routine.connect(metadata.id, "Values", table.id, "Values A")
    return routine


def _example_named_pictures() -> Routine:
    """The parts of a file's name and a value of its header name its picture (user's wish): the sample (the name's
    first part at "_"), the temperature written in the name (340mK), the bias in the header — e.g.
    "TaSSe_340mK_900 mV.png"."""
    routine = Routine(name="Pictures named after the file name and its header")
    files = routine.add("files", 0, 160)
    info = routine.add("file_info", 240, 0)
    routine.connect(files.id, "File", info.id, "File")
    sample = routine.add("text_part", 520, -60, {"separator": "_", "index": 0})
    routine.connect(info.id, "Name", sample.id, "Text")
    temperature = routine.add("number_in_text", 520, 120, {"unit": "K"})
    routine.connect(info.id, "Name", temperature.id, "Text")
    bias = routine.add("header_value", 520, 340, {"key": "Bias"})
    routine.connect(files.id, "File", bias.id, "File")
    bias_text = routine.add("number_to_text", 800, 340, {"unit": "V", "digits": 3})
    routine.connect(bias.id, "Number", bias_text.id, "Number")
    name = routine.add("format_text", 1080, 120, {"template": "{a}_{b}_{c}"})
    routine.connect(sample.id, "Part", name.id, "A")
    routine.connect(temperature.id, "Text", name.id, "B")
    routine.connect(bias_text.id, "Text", name.id, "C")
    read, plane = routine.add("read_image", 240, 560), routine.add("plane", 520, 560)
    routine.connect(files.id, "File", read.id, "File")
    routine.connect(read.id, "Image", plane.id, "Image")
    picture = routine.add("save_picture", 1340, 400)
    routine.connect(plane.id, "Image", picture.id, "Image")
    routine.connect(name.id, "Text", picture.id, "Name")
    return routine


def _example_cold_files() -> Routine:
    """A decision by the file's name (user's wish): only the images whose name says a temperature below 1 K
    ("…_340mK_…") levelled and saved; the others — 4.2K, or no temperature in the name — skipped, the report telling
    why.  (The test comes first: a file skipped is not even read.)"""
    routine = Routine(name="Only the files below 1 K (temperature in the name)")
    files = routine.add("files", 0, 0)
    info = routine.add("file_info", 240, 0)
    routine.connect(files.id, "File", info.id, "File")
    temperature = routine.add("number_in_text", 500, 0, {"unit": "K"})
    routine.connect(info.id, "Name", temperature.id, "Text")
    cold = routine.add("compare", 760, 0, {"op": "<", "b": 1.0})
    routine.connect(temperature.id, "Number", cold.id, "A")
    other = routine.add("not", 1000, 0)
    routine.connect(cold.id, "Result", other.id, "A")
    skip = routine.add("skip_if", 1220, 0, {"reason": "not below 1 K (or no temperature in its name)"})
    routine.connect(other.id, "Result", skip.id, "Condition")
    _read, _plane, _saved = _chain(routine, [("read_image", {}), ("plane", {}),
                                             ("save_picture", {"pattern": "{file}_below_1K"})], 240, 240)
    routine.connect(files.id, "File", _read.id, "File")
    return routine


def _example_header_table() -> Routine:
    """Values found in the headers and in the names of the files, in one table (user's wish): the bias and the
    setpoint of each file's header, the temperature written in its name."""
    routine = Routine(name="Header values of every file in a table")
    files = routine.add("files", 0, 160)
    bias = routine.add("header_value", 260, 0, {"key": "Bias"})
    setpoint = routine.add("header_value", 260, 200, {"key": "Setpoint"})
    info = routine.add("file_info", 260, 400)
    for node in (bias, setpoint, info):
        routine.connect(files.id, "File", node.id, "File")
    temperature = routine.add("number_in_text", 540, 400, {"unit": "K"})
    routine.connect(info.id, "Name", temperature.id, "Text")
    values = routine.add("make_values", 820, 160, {"name_a": "Bias", "unit_a": "V", "name_b": "Setpoint",
                                                   "unit_b": "A", "name_c": "Temperature", "unit_c": "K"})
    routine.connect(bias.id, "Number", values.id, "A")
    routine.connect(setpoint.id, "Number", values.id, "B")
    routine.connect(temperature.id, "Number", values.id, "C")
    table = routine.add("table", 1100, 160)
    routine.connect(values.id, "Values", table.id, "Values A")
    return routine


def _example_header_search() -> Routine:
    """A word searched in every file's header lines (user's wish): the files whose header has it written in a text
    file with the line found; the others told in the messages."""
    routine = Routine(name="Find a line in the headers")
    files = routine.add("files", 0, 120)
    lines = routine.add("header_lines", 240, 120)
    routine.connect(files.id, "File", lines.id, "File")
    found = routine.add("find_in_list", 500, 120, {"mode": "contains", "pattern": "Lock-in"})
    routine.connect(lines.id, "Lines", found.id, "List")
    line = routine.add("format_text", 780, 0, {"template": "{file}\t{a}"})
    routine.connect(found.id, "Item", line.id, "A")
    kept = routine.add("if", 1040, 0)
    routine.connect(found.id, "Found", kept.id, "Condition")
    routine.connect(line.id, "Text", kept.id, "Data")
    written = routine.add("write_text", 1300, 0, {"first": "File\tLine of its header"})
    routine.connect(kept.id, "True", written.id, "Text")
    missing = routine.add("format_text", 780, 280, {"template": "{file}: no header line with that word"})
    told = routine.add("if", 1040, 280)
    routine.connect(found.id, "Found", told.id, "Condition")
    routine.connect(missing.id, "Text", told.id, "Data")
    message = routine.add("message", 1300, 300)
    routine.connect(told.id, "False", message.id, "Text")
    return routine


def _example_loop() -> Routine:
    """For loop: an image smoothed three times, a probe telling its range at each iteration."""
    from .routine_logic import default_body

    body = Routine.from_dict(default_body("for"), kind="loop")
    body.disconnect(body.wire_into(2, "Value"))
    smooth = body.add("gaussian", 240, 0, {"x": 1.0, "y": 1.0})
    probe = body.add("probe", 240, 160, {"label": "smoothed"})
    body.connect(1, "Value", smooth.id, "Image")
    body.connect(smooth.id, "Image", probe.id, "Value")
    body.connect(smooth.id, "Image", 2, "Value")
    routine = Routine(name="Smooth three times (For loop)")
    files, read, plane = _chain(routine, [("files", {}), ("read_image", {}), ("plane", {})])
    loop = routine.add("for_loop", 720, 0, {"count": 3, "body": body.to_dict()})
    routine.connect(plane.id, "Image", loop.id, "Start")
    save = routine.add("save_picture", 960, 0, {"pattern": "{file}_smoothed"})
    routine.connect(loop.id, "Last", save.id, "Image")
    return routine


def _example_trend() -> Routine:
    """Collect across files: the roughness of every file against its number, as a curve."""
    routine = Routine(name="Roughness against the file's number")
    files, read, plane, rough = _chain(routine, [("files", {}), ("read_image", {}), ("plane", {}), ("roughness", {})])
    rms = routine.add("get_value", rough.x + 240, 0, {"name": "RMS"})
    routine.connect(rough.id, "Values", rms.id, "Values")
    collect = routine.add("collect", rms.x + 240, 0)
    routine.connect(rms.id, "Number", collect.id, "Item")
    curve = routine.add("list_to_curve", collect.x + 240, 0, {"name": "RMS roughness", "y_unit": "m"})
    routine.connect(collect.id, "List", curve.id, "Y")
    save = routine.add("save_text", curve.x + 240, 0, {"pattern": "roughness against the file"})
    routine.connect(curve.id, "Curves", save.id, "Data")
    show = routine.add("show", curve.x + 240, 180)
    routine.connect(curve.id, "Curves", show.id, "Data")
    return routine


def _example_gap_batch() -> Routine:
    """A batch of superconducting gap fits: every spectrum selected fitted (Dynes, starting values typed), the
    parameters of every file in one table, the fitted curves saved, Δ of every file against its number (collected
    across files), a probe telling each Δ."""
    routine = Routine(name="Superconducting gap fit of every spectrum")
    files = routine.add("files", 0, 0)
    read = routine.add("read_curves", 240, 0, {"channel": ""})
    fit = routine.add("gap_fit", 480, 0, {"model": "dynes", "temperature": 4.2, "starting": "Δ = 1 meV; Γ = 0.05 meV",
                                         "which": "first", "sequence": "converge"})
    table = routine.add("table", 760, -150, {"path": ""})
    curves = routine.add("save_text", 760, 10, {"pattern": "{file}_gap fit"})
    delta = routine.add("get_value", 760, 170, {"name": "Δ"})
    probe = routine.add("probe", 1000, 170, {"label": "Δ"})
    collect = routine.add("collect", 1240, 170)
    trend = routine.add("list_to_curve", 1480, 170, {"name": "Δ", "y_unit": "eV", "x_name": "File"})
    saved = routine.add("save_text", 1720, 100, {"pattern": "gap against the file"})
    show = routine.add("show", 1720, 260, {"most": 1})
    routine.add("note", 0, 170, {"text": "Select the spectra in the data browser, set the model, temperature and "
                                         "starting values of the gap fit (click it), then Run.  The table, the "
                                         "fitted curves and Δ against the file go to a folder “YiSPM results”."})
    for source, output, target, input_name in (
            (files, "File", read, "File"), (read, "Curves", fit, "Curves"), (fit, "Values", table, "Values A"),
            (fit, "Curves", curves, "Data"), (fit, "Values", delta, "Values"), (delta, "Number", probe, "Value"),
            (probe, "Value", collect, "Item"), (collect, "List", trend, "Y"), (trend, "Curves", saved, "Data"),
            (trend, "Curves", show, "Data")):
        routine.connect(source.id, output, target.id, input_name)
    return routine


def _example_gif() -> Routine:
    routine = Routine(name="Maps of a grid as an animated GIF")
    _chain(routine, [("files", {}), ("read_grid", {}), ("grid_maps", {}), ("save_gif", {})])
    return routine


EXAMPLES: dict[str, Callable[[], Routine]] = {
    "Level and save pictures": _example_pictures,
    "Roughness table of every image": _example_roughness,
    "2D FFT of every image": _example_fft,
    "Average spectrum of every grid": _example_grid,
    "Smooth and differentiate spectra": _example_spectra,
    "Save only the flat images (If)": _example_decision,
    "Average of all the images (across files)": _example_average,
    "Smooth three times (For loop)": _example_loop,
    "Roughness against the file's number": _example_trend,
    "Maps of a grid as an animated GIF": _example_gif,
    "Superconducting gap fit of every spectrum": _example_gap_batch,
    "File names and headers to a text file": _example_names,
    "Pictures named after the file name and its header": _example_named_pictures,
    "Only the files below 1 K (temperature in the name)": _example_cold_files,
    "Header values of every file in a table": _example_header_table,
    "Find a line in the headers": _example_header_search,
}
