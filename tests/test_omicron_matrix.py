# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the Omicron MATRIX reader: the transfer functions and file names, and the real example files ("Real file
examples/Omicron MATRIX", from the pyMTRX project's test data, see SOURCE.md there)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

import yispm.io.omicron  # noqa: F401  (registers the readers)
from yispm.core import GridData, ImageData, SpectrumData
from yispm.io import ReaderError, detect_reader, load_file
from yispm.io.omicron.matrix import (MAGIC, OmicronMatrixReader, load_experiment, parameter_files, physical,
                                     read_data_file)

REAL = Path(__file__).resolve().parents[1] / "Real file examples" / "Omicron MATRIX"
CU = "2015May26-125631"
NI = "default_2013Jun21-111140_STM-STM_AtomManipulation"


def levelled(z: np.ndarray) -> np.ndarray:
    z = np.array(z, dtype=float)
    x = np.arange(z.shape[1])
    for row in z:
        ok = np.isfinite(row)
        if ok.sum() > 2:
            row -= np.polyval(np.polyfit(x[ok], row[ok], 1), x)
    return z


def best_lag(f: np.ndarray, b: np.ndarray, lag: int = 10) -> float:
    """Highest correlation of two images over horizontal shifts (the backward scan lags behind)."""
    inner = slice(lag, -lag)
    ok = np.isfinite(f).all(axis=1) & np.isfinite(b).all(axis=1)
    return max(np.corrcoef(f[ok][:, inner].ravel(), np.roll(b[ok], s, axis=1)[:, inner].ravel())[0, 1]
               for s in range(-lag, lag + 1))


class MatrixBasicsTests(unittest.TestCase):
    def test_transfer_functions(self):
        raw = np.array([0, 100, -50], dtype=np.int32)
        values, text, ok = physical(raw, ("TFF_Linear1D", {"Offset": 10.0, "Factor": 2.0}))
        np.testing.assert_allclose(values, [-5.0, 45.0, -30.0])
        self.assertTrue(ok)
        self.assertIn("TFF_Linear1D", text)
        values, _, ok = physical(raw, ("TFF_MultiLinear1D", {"Offset": 0.0, "Raw_1": 3.0, "PreOffset": 1.0,
                                                           "NeutralFactor": 2.0, "PreFactor": 4.0}))
        np.testing.assert_allclose(values, raw * 0.25)
        values, _, ok = physical(raw, ("TFF_Unknown", {}))
        self.assertFalse(ok)

    def test_names_and_missing_parameter_file(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / "2020Jan01-120000--3_1.Z_mtrx"
            data.write_bytes(MAGIC + b"TLKB" + bytes(40))
            self.assertIs(detect_reader(data), OmicronMatrixReader)
            self.assertEqual(parameter_files(data), [])
            with self.assertRaises(ReaderError) as error:
                load_file(data)
            self.assertIn("2020Jan01-120000_0001.mtrx", str(error.exception))
            (Path(folder) / "2020Jan01-120000_0001.mtrx").write_bytes(b"")
            self.assertEqual([p.name for p in parameter_files(data)], ["2020Jan01-120000_0001.mtrx"])


@unittest.skipUnless(REAL.exists(), "Omicron MATRIX real files not available")
class RealMatrixFiles(unittest.TestCase):
    def test_image_directions_and_frame(self):
        image = load_file(REAL / f"{CU}--1_1.Z_mtrx")[0]
        self.assertIsInstance(image, ImageData)
        self.assertEqual(image.channel_labels(), ["Z up (forward)", "Z up (backward)", "Z down (forward)",
                                                  "Z down (backward)"])
        self.assertEqual(image.shape, (300, 300))
        self.assertAlmostEqual(image.x_size, 50e-9)
        self.assertEqual(image.channels[0].unit, "m")
        self.assertEqual(image.info["Set point"], (5e-10, "A"))
        self.assertAlmostEqual(image.info["Bias"][0], 0.05)
        forward, backward = (levelled(image.channel("Z up", d).data) for d in ("forward", "backward"))
        self.assertGreater(best_lag(forward, backward), 0.7)               # the backward lines read right to left
        self.assertLess(best_lag(forward, backward[:, ::-1]), 0.4)

    def test_up_and_down_images_overlay(self):
        image = load_file(REAL / f"{NI}--10_1.Z_mtrx")[0]
        up, down = (levelled(image.channel(n, "forward").data) for n in ("Z up", "Z down"))
        self.assertGreater(best_lag(up, down), 0.8)
        self.assertLess(best_lag(up, down[::-1]), 0.6)

    def test_zoom_matches_its_place_in_the_larger_scan(self):
        """The 10 nm scan, 16 nm below the centre of the 50 nm one: found there as read, not upside down."""
        small, big = (load_file(REAL / f"{CU}--{n}.Z_mtrx")[0] for n in ("1_2", "1_1"))
        s, b = (levelled(img.channel("Z up", "forward").data) for img in (small, big))
        n, nb = s.shape[0], b.shape[0]
        factor = small.x_size / big.x_size * nb / n
        m = int(round(n * factor))
        index = (np.arange(m) / factor).astype(int)
        c0 = (small.x_offset - small.x_size / 2 - (big.x_offset - big.x_size / 2)) / big.x_size * nb
        r0 = ((big.y_offset + big.y_size / 2) - (small.y_offset + small.y_size / 2)) / big.y_size * nb

        def best(flip):
            zoom = (s[::-1] if flip else s)[np.ix_(index, index)]
            large = b[::-1] if flip else b
            found = []
            for dr in range(-6, 7):
                for dc in range(-6, 7):
                    r, c = int(round(r0)) + dr, int(round(c0)) + dc
                    found.append(np.corrcoef(zoom.ravel(), large[r:r + m, c:c + m].ravel())[0, 1])
            return max(found)
        self.assertGreater(best(False), 0.28)
        self.assertGreater(best(False), 1.5 * best(True))

    def test_current_image_near_the_set_point(self):
        image = load_file(REAL / f"{CU}--1_1.I_mtrx")[0]
        self.assertEqual(image.channels[0].unit, "A")
        self.assertAlmostEqual(np.median(image.channel("I up", "forward").data) / 5e-10, 1.0, delta=0.15)

    def test_stopped_scan(self):
        image = load_file(REAL / f"{NI}--12_2.Z_mtrx")[0]
        down = image.channel("Z down", "forward").data
        empty = np.isnan(down).all(axis=1)
        self.assertEqual(int(empty.sum()), 279)
        self.assertFalse(empty[:20].any())                                 # the down scan starts at the top
        self.assertFalse(np.isnan(image.channel("Z up", "forward").data).any())
        self.assertIn("incomplete image", image.info["Note"])

    def test_spectroscopy_curves(self):
        curve = load_file(REAL / "2014Sep30-111118--4_1.I(V)_mtrx")[0]
        self.assertIsInstance(curve, SpectrumData)
        self.assertEqual(curve.channel_labels(), ["I (forward)", "I (backward)"])
        self.assertEqual((curve.x.name, curve.x.unit), ("Bias", "V"))
        self.assertAlmostEqual(curve.x.values[0], -10.0, delta=0.01)       # (Device_1_Start: −10.0009 V)
        self.assertAlmostEqual(curve.x.values[-1], 10.0, delta=0.01)
        forward, backward = (curve.channel("I", d).data for d in ("forward", "backward"))
        self.assertGreater(np.corrcoef(forward, backward)[0, 1], 0.99)    # the way back read in the same order
        self.assertIsNotNone(curve.position)
        timed = load_file(REAL / "2014Sep30-111118--2_1.I(t)_mtrx")[0]
        self.assertEqual((timed.x.name, timed.x.unit), ("Time", "s"))
        self.assertIn("incomplete curve", timed.info["Note"])

    def test_grid_spectroscopy_from_the_scanner_settings(self):
        """No real grid spectroscopy file: a real I(V) file of an experiment whose scan was 300 × 300 points with a
        10 × 10 subgrid, X and Y retrace, rewritten to hold the spectra of the 30 × 30 points, each value telling
        where it was measured (which frame, line direction, sweep direction, line, point, step)."""
        source = REAL / "2014Sep30-111118--1_1.I(V)_mtrx"
        raw = source.read_bytes()
        data = read_data_file(source)
        experiment = load_experiment(REAL / "2014Sep30-111118_0001.mtrx")
        signal, (axis,) = experiment.definitions(data.key, experiment.saved(source.name, "I(V)", data.time)).chain(
            data.key)
        nv, n = axis.length // 2, 30
        # the values in the order measured: [up/down, line, forward/backward line, point, sweep there/back, step]
        frame, line, xdir, point, vdir, step = np.meshgrid(*(np.arange(k) for k in (2, n, 2, n, 2, nv)), indexing="ij")
        line = np.where(frame == 1, n - 1 - line, line)  # (the down frame from the top)
        point = np.where(xdir == 1, n - 1 - point, point)  # (the backward lines from the right)
        step = np.where(vdir == 1, nv - 1 - step, step)  # (the sweep back from its end)
        stored = ((frame * 2 + xdir) * 2 + vdir) * 10 ** 7 + line * 10 ** 5 + point * 10 ** 3 + step
        desc = raw.index(b"CSED")  # (the DESC record: key u64, number u32, 8 bytes, intended u32, captured u32)
        counts = desc + 8 + 8 + 4 + 8
        values = stored.ravel().astype("<i4")
        rebuilt = bytearray(raw[:raw.index(b"ATAD")])
        rebuilt[counts:counts + 8] = np.array([values.size, values.size], dtype="<u4").tobytes()
        rebuilt += b"ATAD" + np.array([4 * values.size], dtype="<u4").tobytes() + values.tobytes()
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / source.name).write_bytes(bytes(rebuilt))
            (Path(folder) / "2014Sep30-111118_0001.mtrx").write_bytes((REAL / "2014Sep30-111118_0001.mtrx").read_bytes())
            grid = load_file(Path(folder) / source.name)[0]
        self.assertIsInstance(grid, GridData)
        self.assertEqual(grid.shape, (n, n, nv))
        self.assertEqual(grid.channel_labels(), [f"I {f}{r} ({d})" for f in ("up", "down") for r in ("", " retrace")
                                                 for d in ("forward", "backward")])
        q = physical(np.array([1], dtype=np.int32), signal.transfer)[0][0]

        def code(name, direction):
            return np.rint(grid.channel(name, direction).data / q).astype(np.int64)

        up = code("I up", "forward")
        self.assertEqual(up[n - 1, 0, 0], 0)  # the first spectrum: bottom-left, its first step
        np.testing.assert_array_equal(up[n - 1, 0], np.arange(nv))  # (the sweep in its order)
        np.testing.assert_array_equal(up[0, :, 0], (n - 1) * 10 ** 5 + np.arange(n) * 10 ** 3)  # top row: the last line
        back = code("I up", "backward")
        np.testing.assert_array_equal(back[n - 1, 0], 1 * 10 ** 7 + np.arange(nv))  # the way back, in the forward order
        retrace = code("I up retrace", "forward")
        np.testing.assert_array_equal(retrace[n - 1, :, 0], 2 * 10 ** 7 + np.arange(n) * 10 ** 3)  # left to right
        down = code("I down", "forward")
        np.testing.assert_array_equal(down[:, 0, 0], 4 * 10 ** 7 + np.arange(n)[::-1] * 10 ** 5)  # top row first
        self.assertAlmostEqual(grid.sweep.values[0], -10.0, delta=0.01)
        self.assertIn("every 10 × 10 pixels", grid.info["Grid"])
        pixel = grid.x_size / n / 10  # (the frame of the 300 × 300 scan, a point every 10 pixels)
        self.assertAlmostEqual(grid.positions[n - 1, 1, 0] - grid.positions[n - 1, 0, 0], 10 * pixel)

    def test_parameter_file_explains_itself(self):
        with self.assertRaises(ReaderError) as error:
            load_file(REAL / f"{CU}_0001.mtrx")
        self.assertIn("parameter file", str(error.exception))


if __name__ == "__main__":
    unittest.main()
