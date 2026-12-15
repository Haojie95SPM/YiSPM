# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the texts, file names and headers of the Programming interface (user's wish): the text tools (split, part,
scan, match, number in text, subset, replace, change, length), the file's information, its header lines and header
values, all its metadata, Find in list, Write text file, and a routine of them run on files."""

from __future__ import annotations

import csv
import math
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before Qt is imported

from yispm.gui import routine_blocks as blocks  # noqa: E402
from yispm.gui import routine_text as rt  # noqa: E402
from yispm.gui.routine_engine import EXAMPLES, Routine, run  # noqa: E402

from . import synthetic_files as sf  # noqa: E402


def block_run(block_key: str, inputs: dict, state: blocks.RunState | None = None, /, **params) -> dict:
    """One block run on ``inputs`` with its settings (the others: their defaults)."""
    block = blocks.BLOCKS[block_key]
    return block.run(inputs, block.checked({**block.defaults(), **params}), state or blocks.RunState())


class TextTests(unittest.TestCase):
    NAME = "TaSSe_240206_340mK_127"

    def test_split_and_part(self):
        self.assertEqual(rt.split_text(self.NAME, "separator", "_"), ["TaSSe", "240206", "340mK", "127"])
        self.assertEqual(rt.split_text("a\nb\r\n\nc", "lines"), ["a", "b", "", "c"])
        self.assertEqual(rt.split_text("a\nb\r\n\nc", "lines", drop_empty=True), ["a", "b", "c"])
        self.assertEqual(rt.split_text("  one  two ", "spaces"), ["one", "two"])
        self.assertEqual(rt.split_text("a1b22c", "regex", r"\d+"), ["a", "b", "c"])
        out = block_run("split_text", {"Text": self.NAME})
        self.assertEqual((out["List"][2], out["Count"]), ("340mK", 4.0))
        self.assertEqual(block_run("text_part", {"Text": self.NAME}, index=2)["Part"], "340mK")
        self.assertEqual(block_run("text_part", {"Text": self.NAME, "Index": -1.0})["Part"], "127")  # (wired)
        with self.assertRaisesRegex(ValueError, "4 part"):
            block_run("text_part", {"Text": self.NAME}, index=7)

    def test_scan_and_match(self):
        """Scan text: a template read back (Format text's opposite); Match pattern: a regular expression's match,
        groups, before and after — neither fails when the text is not so: Found says it."""
        out = block_run("scan_text", {"Text": self.NAME}, template="{a}_{b}_{c}mK_{d}")
        self.assertEqual([out[k] for k in "ABCD"] + [out["Found"]], ["TaSSe", "240206", "340", "127", True])
        out = block_run("scan_text", {"Text": "1T-TaSSe_240430_340mK_120"}, template="*_{b}_{c}_{d}")
        self.assertEqual((out["A"], out["B"], out["C"], out["D"]), ("", "240430", "340mK", "120"))
        self.assertFalse(block_run("scan_text", {"Text": "other"}, template="{a}_{b}")["Found"])
        with self.assertRaisesRegex(ValueError, "not a field"):
            rt.scan_pattern("{a}_{x}")
        out = block_run("match_pattern", {"Text": self.NAME}, pattern=r"(\d+)mK")
        self.assertEqual((out["Found"], out["Match"], out["Group 1"], out["Before"], out["After"]),
                         (True, "340mK", "340", "TaSSe_240206_", "_127"))
        self.assertFalse(block_run("match_pattern", {"Text": self.NAME}, pattern=r"\d+K")["Found"])
        with self.assertRaisesRegex(ValueError, "regular expression"):
            rt.match_pattern("x", "(")

    def test_numbers_in_text(self):
        """The numbers of a text with their units: of a file's name (the date, 340mK = 0.34 K, the scan's number),
        the one in a unit whatever its place, negative ones only where a minus can be one, none inside a word."""
        numbers = rt.numbers_in_text("1T-TaSSe_240430_340mK_120")
        self.assertEqual([n["token"] for n in numbers], ["1T", "240430", "340mK", "120"])
        self.assertAlmostEqual(numbers[2]["si"], 0.34)
        self.assertEqual(numbers[2]["si_unit"], "K")
        self.assertAlmostEqual(rt.number_in_text("1T-TaSSe_240430_340mK_120", 0, "K")["si"], 0.34)
        self.assertAlmostEqual(rt.number_in_text("PS_TaSSe_240206_4.2K_00038", 0, "K")["si"], 4.2)
        self.assertAlmostEqual(rt.number_in_text("dIdV_bias-500mV_I_100pA", 0, "V")["si"], 0.5)  # (after a letter)
        self.assertAlmostEqual(rt.number_in_text("map_-0.5V_x", 0, "V")["si"], -0.5)
        self.assertEqual([n["si"] for n in rt.numbers_in_text("2024-02-06")], [2024, 2, 6])      # (no minus)
        self.assertEqual(rt.numbers_in_text("Au111_Z2"), [])                                     # (inside words)
        spaced = rt.numbers_in_text("Bias: 500 mV, setpoint 100 pA, 240206 data")
        self.assertEqual([(n["si"], n["si_unit"]) for n in spaced], [(0.5, "V"), (1e-10, "A"), (240206.0, "")])
        self.assertEqual(rt.number_in_text(self.NAME, -1)["value"], 127)
        self.assertIsNone(rt.number_in_text(self.NAME, 0, "Hz"))
        out = block_run("number_in_text", {"Text": self.NAME}, unit="K")
        self.assertEqual((out["Number"], out["Value"], out["Unit"], out["Text"], out["Found"]),
                         (0.34, 340.0, "mK", "340mK", True))
        self.assertEqual(len(out["All"]), 3)
        missing = block_run("number_in_text", {"Text": "no number"})
        self.assertFalse(missing["Found"])
        self.assertTrue(math.isnan(missing["Number"]))

    def test_subset_replace_change_length(self):
        self.assertEqual(block_run("text_subset", {"Text": self.NAME}, start=6, length=6)["Text"], "240206")
        self.assertEqual(block_run("text_subset", {"Text": self.NAME}, start=-3)["Text"], "127")
        out = block_run("replace_text", {"Text": self.NAME}, find="_", replace=" ")
        self.assertEqual((out["Text"], out["Count"]), ("TaSSe 240206 340mK 127", 3.0))
        self.assertEqual(block_run("replace_text", {"Text": self.NAME}, find="_", replace="-", which="first")["Text"],
                         "TaSSe-240206_340mK_127")
        self.assertEqual(block_run("replace_text", {"Text": "a1b22"}, find=r"\d+", replace="#", regex=True)["Text"],
                         "a#b#")
        self.assertEqual(block_run("change_text", {"Text": "  Ab c "}, how="upper")["Text"], "  AB C ")
        self.assertEqual(block_run("change_text", {"Text": "  Ab c "}, how="trim")["Text"], "Ab c")
        self.assertEqual(block_run("change_text", {"Text": "  Ab c "}, how="no_spaces")["Text"], "Abc")
        self.assertEqual(block_run("text_length", {"Text": self.NAME})["Number"], 22.0)

    def test_find_in_list(self):
        lines = ["Experiment\tbias spectroscopy", "Bias>Bias (V)\t0.5", "Z-Controller>Setpoint\t1E-10"]
        out = block_run("find_in_list", {"List": lines}, mode="starts", pattern="bias")
        self.assertEqual((out["Item"], out["Index"], out["Found"]), (lines[1], 1.0, True))
        self.assertEqual(block_run("find_in_list", {"List": lines}, pattern="nothing")["Index"], -1.0)


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.dat = sf.write_nanonis_dat(self.dir / "PS_TaSSe_240206_4.2K_00038.dat")
        self.sxm = sf.write_nanonis_sxm(self.dir / "TaSSe_240206_340mK_127.sxm")

    def tearDown(self):
        self.tmp.cleanup()

    def test_file_information(self):
        """The parts of a file's path: name without and with its extension, the folder and its name alone, the whole
        path, the extension, when it was changed."""
        out = block_run("file_info", {"File": self.sxm})
        self.assertEqual((out["Name"], out["Full name"], out["Extension"]),
                         ("TaSSe_240206_340mK_127", "TaSSe_240206_340mK_127.sxm", "sxm"))
        self.assertEqual((out["Folder"], out["Parent folder"], out["Path"]),
                         (str(self.dir), self.dir.name, str(self.sxm)))
        self.assertRegex(out["Modified"], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")

    def test_header_lines_and_values(self):
        """The header as lines (up to the data: [DATA], :SCANIT_END:, binary data); a value by its name — in the
        name of a line first (a spectrum's “Experiment  bias spectroscopy” is not its Bias), on the next line when the
        name is alone (:BIAS:)."""
        lines = rt.header_lines(self.dat)
        self.assertEqual(lines[0], "Experiment\tbias spectroscopy")
        self.assertFalse(any("[DATA]" in line for line in lines))
        found = rt.header_value(lines, "Bias")
        self.assertEqual((found["line"], found["value"]), ("Bias>Bias (V)\t5E-1", "5E-1"))
        self.assertEqual(rt.header_value(lines, "Setpoint")["value"], "1E-10")
        sxm = rt.header_lines(self.sxm)
        self.assertEqual(sxm[0], ":NANONIS_VERSION:")
        self.assertFalse(any("SCANIT_END" in line for line in sxm))
        self.assertEqual(rt.header_value(sxm, "Bias")["value"], "5.000E-1")
        self.assertFalse(rt.header_value(sxm, "Temperature of the moon")["found"])
        out = block_run("header_value", {"File": self.sxm}, key="bias")
        self.assertEqual((out["Value"], out["Number"], out["Found"]), ("5.000E-1", 0.5, True))
        self.assertEqual(block_run("header_lines", {"File": self.dat}, stop="Date")["Count"], 1.0)  # (up to a text)
        binary = self.dir / "binary.dat"
        binary.write_bytes(b"Name: tip 7\r\nBias = 0.2 V\r\n\x00\x01\x02\x03\xff\xfe binary data")
        self.assertEqual(rt.header_lines(binary), ["Name: tip 7", "Bias = 0.2 V"])
        self.assertEqual(rt.header_value(rt.header_lines(binary), "bias")["value"], "0.2 V")

    def test_metadata_of_a_file(self):
        """Metadata value of a file straight from Files (no Read block); All metadata: every entry or those named,
        the numbers for a table (in SI, their unit not twice in a column's name)."""
        state = blocks.RunState()
        state.begin(self.dat, 0)
        out = block_run("metadata", {"Data": self.dat}, state, key="Setpoint")
        self.assertAlmostEqual(out["Number"], 1e-10)
        out = block_run("all_metadata", {"Data": self.dat}, state)
        self.assertGreater(out["Count"], 5)
        self.assertEqual(len(out["Names"]), len(out["Texts"]))
        self.assertIn("Bias>Bias (V) = 5E-1", out["Text"])
        named = block_run("all_metadata", {"Data": self.dat}, state, filter="Bias>Bias; Setpoint")
        self.assertIn("Bias>Bias", named["Values"])                     # (its unit from its name: not in it twice)
        self.assertEqual(named["Values"]["Bias>Bias"], (0.5, "V"))
        self.assertTrue(all("bias>bias" in n.lower() or "setpoint" in n.lower() for n in named["Names"]))

    def test_routine_of_names_and_headers(self):
        """The example routine: the temperature in each file's name, its bias in its header, a line per file of a text
        file (a first line of its own; added to the end when asked); Bias and Set point in a table."""
        routine = EXAMPLES["File names and headers to a text file"]()
        names, table = self.dir / "names.txt", self.dir / "metadata.csv"
        for node in routine.nodes.values():
            if node.block == "files":
                node.params.update(source="list", files=[str(self.dat), str(self.sxm)])
            elif node.block == "write_text":
                node.params["path"] = str(names)
            elif node.block == "table":
                node.params["path"] = str(table)
        report = run(routine)
        self.assertEqual((report.done, report.failed), (2, []))
        self.assertEqual(names.read_text(encoding="utf-8").splitlines(),
                         ["File\tT (K)\tBias (V)", f"{self.dat.name}\t4.2\t0.5", f"{self.sxm.name}\t0.34\t0.5"])
        with table.open(encoding="utf-8-sig") as handle:
            rows = list(csv.reader(handle))
        self.assertEqual([row[0] for row in rows[1:]], [self.dat.name, self.sxm.name])
        self.assertIn("Bias>Bias (V)", rows[0])
        writer = next(n for n in routine.nodes.values() if n.block == "write_text")
        writer.params["append"] = True                                   # (again, added to its end)
        run(routine)
        self.assertEqual(len(names.read_text(encoding="utf-8").splitlines()), 5)

    def test_header_table_row(self):
        """A name in a row of a table (:Z-CONTROLLER:'s Name / on / Setpoint… and their values below): the value in its
        column."""
        found = rt.header_value(rt.header_lines(self.sxm), "Setpoint")
        self.assertEqual(found["value"], "1.000E-10 A")
        self.assertAlmostEqual(block_run("header_value", {"File": self.sxm}, key="Setpoint")["Number"], 1e-10)

    def example(self, name: str, paths: list[Path], **settings) -> tuple:
        """The example routine ``name`` run on ``paths``, writing into a folder of its own (``settings``: of its blocks,
        by block key)."""
        out = self.dir / name.split()[0]
        routine = EXAMPLES[name]()
        for node in routine.nodes.values():
            if node.block == "files":
                node.params.update(source="list", files=[str(p) for p in paths])
            if "folder" in node.params:
                node.params["folder"] = str(out)
            if node.block in ("table", "write_text"):
                node.params["path"] = str(out / ("table.csv" if node.block == "table" else "lines.txt"))
            node.params.update(settings.get(node.block, {}))
        return run(routine), out

    def test_examples_of_names_and_headers(self):
        """The examples (user's wish): pictures named after the parts of the file's name and its header's bias; only
        the files below 1 K (by the temperature in their names: the others skipped, not even read); the header's values
        and the name's temperature in a table; a word searched in the headers."""
        cold = sf.write_nanonis_sxm(self.dir / "TaSSe_240206_340mK_127.sxm")
        warm = sf.write_nanonis_sxm(self.dir / "Au_4.2K_5.sxm")
        plain = sf.write_nanonis_sxm(self.dir / "plain_1.sxm")
        report, out = self.example("Pictures named after the file name and its header", [cold, warm, plain, self.dat])
        self.assertEqual(sorted(p.name for p in out.glob("*.png")),
                         ["Au_4.2K_500 mV.png", "TaSSe_340mK_500 mV.png", "plain__500 mV.png"])
        self.assertEqual([path.name for path, _why in report.failed], [self.dat.name])      # (curves: no image)

        report, out = self.example("Only the files below 1 K (temperature in the name)", [cold, warm, plain, self.dat])
        self.assertEqual([p.name for p in out.glob("*.png")], ["TaSSe_240206_340mK_127_below_1K.png"])
        self.assertEqual(sorted(path.name for path, _why in report.skipped), sorted([warm.name, plain.name,
                                                                                    self.dat.name]))
        self.assertEqual(report.failed, [])                                 # (the spectrum: skipped before reading)

        report, out = self.example("Header values of every file in a table", [cold, self.dat])
        with (out / "table.csv").open(encoding="utf-8-sig") as handle:
            rows = list(csv.reader(handle))
        self.assertEqual(rows[0], ["File", "Bias (V)", "Setpoint (A)", "Temperature (K)"])
        self.assertEqual([[float(v) for v in row[1:]] for row in rows[1:]], [[0.5, 1e-10, 0.34], [0.5, 1e-10, 4.2]])

        report, out = self.example("Find a line in the headers", [cold, self.dat],
                                   find_in_list={"pattern": "comment"})
        self.assertEqual((out / "lines.txt").read_text(encoding="utf-8").splitlines(),
                         ["File\tLine of its header", f"{cold.stem}\t:COMMENT:"])
        self.assertEqual(report.messages, [f"{self.dat.stem}: no header line with that word"])

    def test_every_new_block_in_the_palette(self):
        for key in ("split_text", "text_part", "scan_text", "match_pattern", "number_in_text", "text_subset",
                    "replace_text", "change_text", "text_length", "header_lines", "header_value", "all_metadata",
                    "find_in_list", "write_text"):
            with self.subTest(block=key):
                block = blocks.BLOCKS[key]
                self.assertIn(block.category, blocks.CATEGORIES)
                self.assertTrue(block.description)
                Routine().add(key)                                       # (it can be put on a diagram)


if __name__ == "__main__":
    unittest.main()
