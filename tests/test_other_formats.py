# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""The less common formats of :mod:`yispm.io.others`: each one read from a small synthetic file written after the
layout its module describes — detection by content, values, units, frame sizes — and the formats not shown as lines
of Help ▸ Supported File Formats but by their extensions."""

from __future__ import annotations

import base64
import io
import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np

from yispm.core.data import GridData, ImageData, MovieData, SpectrumData
from yispm.io import ReaderError, detect_reader, load_file, registered_readers
from tests.test_asylum import write_ibw

RAW = np.array([[1, 2, 3], [4, 5, 6]], dtype=float)   # 2 lines × 3 points


class OtherFormatsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def load(self, name: str, content: bytes, vendor_word: str, listed: bool = False):
        """The file read; ``listed``: a format of a main vendor's row of Help ▸ Supported File Formats (user's wish:
        .ps-ppt with Park Systems, .ezd and .plt with Nanosurf)."""
        path = self.dir / name
        path.write_bytes(content)
        reader = detect_reader(path)
        self.assertIsNotNone(reader, name)
        self.assertIn(vendor_word, reader.vendor, f"{name} read by {reader.__name__}")
        self.assertEqual(reader.listed, listed)
        return load_file(path)

    # ----------------------------------------------------------------------------------------- simple images
    def test_assing_afm(self):
        raw = np.array([[0, 1], [2, 3]], dtype="<i2")
        content = struct.pack("<Hf", 2, 100.0) + raw.tobytes() + struct.pack("<f", 30.0)
        (image,) = self.load("a.afm", content, "Assing")
        expected = np.rot90(raw.astype(float)) * (30.0 / 3 * 1e-10)
        np.testing.assert_allclose(image.channels[0].data, expected)
        self.assertAlmostEqual(image.x_size, 1e-8)
        self.assertEqual(image.channels[0].unit, "m")

    def test_attocube_asc(self):
        text = ("# Daisy frame view snapshot\n# 2020-01-02T03:04:05\n# x-pixels: 3\n# y-pixels: 2\n"
                "# x-length: 1.5\n# y-length: 1\n# x-unit: um\n# z-unit: nm\n# display: Topo\n"
                "# Start of Data:\n1 2 3\n4 5 6\n")
        (image,) = self.load("a.asc", text.encode(), "Attocube")
        np.testing.assert_allclose(image.channels[0].data, RAW * 1e-9)
        self.assertAlmostEqual(image.x_size, 1.5e-6)
        self.assertEqual(image.channels[0].name, "Topo")

    def test_bcr_integers_and_void_pixels(self):
        header = b"fileformat = bcrstm\nxpixels = 3\nypixels = 2\nxlength = 30\nylength = 20\nbit2nm = 0.5\n"
        data = np.array([[1, 2, 3], [4, 32767, 6]], dtype="<i2")
        (image,) = self.load("a.bcr", header.ljust(2048, b"\0") + data.tobytes(), "Image Metrology")
        z = image.channels[0].data
        self.assertTrue(np.isnan(z[1, 1]))
        self.assertAlmostEqual(z[0, 2], 3 * 0.5e-9)
        self.assertAlmostEqual(image.x_size, 30e-9)

    def test_bcrf_unicode(self):
        header = "fileformat = bcrf_unicode\nxpixels = 3\nypixels = 2\nxlength = 3\nxunit = um\n".encode("utf-16-le")
        content = header.ljust(4096, b"\0") + np.asarray(RAW, "<f4").tobytes()
        (image,) = self.load("a.bcrf", content, "Image Metrology")
        np.testing.assert_allclose(image.channels[0].data, RAW * 1e-9)
        self.assertAlmostEqual(image.x_size, 3e-6)

    def test_nanotop(self):
        header = struct.pack("<4H3f", 0, 3, 0, 2, 2.0, 2.0, 0.1).ljust(512, b"\0")
        (image,) = self.load("n.spm", header + np.asarray(RAW, "<i2").tobytes(), "Nanotop")
        np.testing.assert_allclose(image.channels[0].data, RAW * 0.1e-9)
        self.assertAlmostEqual(image.x_size, 6e-9)

    def test_nanoscope_ii(self):
        header = b"Data_File_Type 7\r\nnum_samp = 2\r\nscan_sz = 100\r\nz_scale = 16384\r\n"
        data = np.array([[1, 2], [3, 4]], dtype="<i2")
        (image,) = self.load("n.001", header.ljust(2048, b"\0") + data.tobytes(), "Nanoscope II")
        np.testing.assert_allclose(image.channels[0].data, data[::-1] * 1e-9)
        self.assertAlmostEqual(image.x_size, 100e-9)

    def test_plt(self):
        text = ("#Channel: Topography\n#Frame  : Scan forward\n#Lines  : 2\n#Points : 3\n#XRange : 1e-6 m\n"
                "#YRange : 5e-7 m\n#ZRange : 1e-9 m\n1e-9 2e-9 3e-9\n4e-9 5e-9 6e-9\n")
        (image,) = self.load("a.plt", text.encode(), "Nanosurf", listed=True)
        np.testing.assert_allclose(image.channels[0].data, RAW * 1e-9)
        self.assertAlmostEqual(image.y_size, 5e-7)
        self.assertEqual(image.channels[0].direction, "forward")  # (#Frame: Scan forward)

    def test_simple_field_gsf(self):
        header = b"Gwyddion Simple Field 1.0\nXRes = 3\nYRes = 2\nXReal = 3e-6\nYReal = 2e-6\nXYUnits = m\n" \
                 b"ZUnits = m\nTitle = Height\nComment = hello\n"
        pad = 4 - len(header) % 4
        content = header + b"\0" * pad + np.asarray(RAW, "<f4").tobytes()
        (image,) = self.load("a.gsf", content, "Gwyddion")
        np.testing.assert_allclose(image.channels[0].data, RAW)
        self.assertEqual(image.channels[0].name, "Height")
        self.assertEqual(image.metadata["Comment"], "hello")

    # -------------------------------------------------------------------------- Burleigh, FemtoScan, Hitachi
    def test_burleigh_bii(self):
        head = bytearray(b"BM6".ljust(0x36, b"\0"))
        struct.pack_into("<ii", head, 0x12, 3, 2)
        tail = bytearray(0xCC + 8)
        struct.pack_into("<dd", tail, 0x74, 30.0, 20.0)
        struct.pack_into("<d", tail, 0xCC, 0.5)
        content = bytes(head) + np.asarray(RAW, "<i2").tobytes() + bytes(tail) + b"Burleigh Instruments"
        (image,) = self.load("a.bii", content, "Burleigh")
        np.testing.assert_allclose(image.channels[0].data, RAW[::-1] * 0.5e-9)

    def test_burleigh_img(self):
        footer = struct.pack("<6I4H2f", 0, 0, 0, 1000, 500, 4095, 1, 2, 1, 1, 0.5, 1.0)
        content = struct.pack("<fHH", 2.1, 3, 2) + np.asarray(RAW, "<i2").tobytes() + footer
        (image,) = self.load("a.img", content, "Burleigh")
        np.testing.assert_allclose(image.channels[0].data, RAW * 1e-10)
        self.assertAlmostEqual(image.x_size, 1000e-10 / 2)

    def test_burleigh_export_text_and_binary(self):
        text = ".Image Data\n.Comment\nX Scale: 1 um\nX Pixel: 3\nY Scale: 1 um\nY Pixel: 2\nZ Scale: 32768 nm\n" \
               "Z Res.(value/digital): 1 nm\n" + "1 2 3\n4 5 6\n" + " " * 100
        (image,) = self.load("e.txt", text.encode(), "exported")
        np.testing.assert_allclose(image.channels[0].data, RAW * 1e-9)
        header = (".Image Data\n.Binary Format, Header Length=200, Integer 16 bits\nX Scale: 1 um\nX Pixel: 3\n"
                  "Y Scale: 1 um\nY Pixel: 2\nZ Scale: 32768 nm\nZ Res.(value/digital): 1 nm\n").encode()
        (image,) = self.load("e.bin", header.ljust(200, b" ") + np.asarray(RAW, "<i2").tobytes(), "exported")
        np.testing.assert_allclose(image.channels[0].data, RAW * 1e-9)

    def test_femtoscan_spm(self):
        header = ("\\*Surface file list\n\\Data length: 400\n\\*Ciao image\n\\Samps/line: 3\n\\Number of lines: 2\n"
                  "\\Scan size: 3 nm\n\\Scan size Y: 2 nm\n\\Data offset: 400\n\\Data length: 12\n"
                  "\\Image data: Height\nstream: x\n\\Z scale: 65536 nm\n").encode()
        content = header.ljust(400, b" ") + np.asarray(RAW, "<i2").tobytes()
        (image,) = self.load("f.spm", content, "FemtoScan")
        np.testing.assert_allclose(image.channels[0].data, RAW[::-1] * 1e-9)
        self.assertEqual(image.channels[0].name, "Height")

    def test_femtoscan_text(self):
        text = "\tX,nm\t0\t1\t2\nY,nm\tZ,nm\n0\t1\t2\t3\n1\t4\t5\t6\n"
        (image,) = self.load("f.txt", text.encode(), "FemtoScan")
        np.testing.assert_allclose(image.channels[0].data, RAW * 1e-9)
        self.assertAlmostEqual(image.x_size, 3e-9)

    def test_hitachi_afm_new_and_old(self):
        head = bytearray(b"AFM/Ver. 1.0".ljust(0x280, b"\0"))
        struct.pack_into("<d", head, 0x16C, 300.0)
        struct.pack_into("<d", head, 0x176, 200.0)
        struct.pack_into("<d", head, 0x184, 2.0 * 65536)
        struct.pack_into("<II", head, 0x1DC, 3, 2)
        (image,) = self.load("h.afm", bytes(head) + np.asarray(RAW, "<u2").tobytes(), "Hitachi")
        np.testing.assert_allclose(image.channels[0].data, RAW[::-1] * 1e-9)
        old = bytearray(0x100)
        old[0:2] = b"\x00\x01"
        struct.pack_into("<3d", old, 0x42, 1e-9, 1e-9, 2e-9)
        struct.pack_into("<3I", old, 0x82, 3, 2, 1)
        struct.pack_into("<HH", old, 0xC2, 3, 2)
        (image,) = self.load("o.afm", bytes(old) + np.asarray(RAW, "<u2").tobytes(), "Hitachi")
        np.testing.assert_allclose(image.channels[0].data, RAW * 2e-9)

    def test_hitachi_sem(self):
        from PIL import Image

        Image.fromarray(np.full((2, 3, 3), 255, dtype=np.uint8)).save(self.dir / "pic.bmp")
        text = "[SemImageFile]\nImageName=pic.bmp\nDataSize=3x2\nPixelSize=10\nSampleName=Gold\n"
        (image,) = self.load("s.txt", text.encode(), "SEM")
        np.testing.assert_allclose(image.channels[0].data, np.ones((2, 3)))
        self.assertAlmostEqual(image.x_size, 30e-9)

    # ------------------------------------------------------------------------------------- header images
    def test_unisoku_header_and_data(self):
        lines = [":STM data", "garbage", "1", "2020/01/01", "12:00", "sample", "remark", "0 5", "3 2", "1 1", "nm",
                 "0 3 0", "nm", "0 2 0 0", "nm", "10 0 1 0 0", "1.0 0.1 10 1", "reserved", "V", "nA", "Topo"]
        (self.dir / "u.dat").write_bytes(np.asarray(RAW, "<i2").tobytes())
        (image,) = self.load("u.hdr", "\r\n".join(lines).encode(), "Unisoku")
        np.testing.assert_allclose(image.channels[0].data, RAW * 0.1e-9)
        self.assertAlmostEqual(image.x_size, 3e-9)
        self.assertEqual(detect_reader(self.dir / "u.dat").vendor, "Unisoku")   # (the data file opens it too)

    def test_nanosystem(self):
        def pascal(text: str) -> bytes:
            return bytes([len(text)]) + text.encode()

        head = b"\xc8\x00" + pascal("c") + pascal("2020-01-02 03:04:05") + pascal("") + pascal("")
        head += struct.pack("<BBIII", 1, 13, 3, 2, 1) + struct.pack("<ff", 1.0, 1.0) + b"\0" * 8 \
            + struct.pack("<f", 1.0) + b"\0" * 4
        flags = np.array([[1, 1, 1], [1, 8, 1]], dtype=np.uint8)
        content = head + np.asarray(RAW, "<f4").tobytes() + flags.tobytes()
        (image,) = self.load("p.spm", content, "NanoSystem")
        z = image.channels[0].data
        self.assertTrue(np.isnan(z[0, 1]))
        self.assertAlmostEqual(z[1, 0], 1e-6)

    def test_shimadzu_binary_and_ascii(self):
        params = "[SCANNING PARAMS]\nPixelsX: 3\nPixelsY: 2\nPixelsZ: 1\nSizeX: 3 nm\nSizeY: 2 nm\nSizeZ: 1 nm\n"
        # (DataType written before any section)
        content = ("Shimadzu SPM File Format Version 2.0\nDataType: short\n" + params).encode()
        content = content.ljust(32768, b"\0") + np.asarray(RAW, "<u2").tobytes()
        (image,) = self.load("s.sph", content, "Shimadzu")
        np.testing.assert_allclose(image.channels[0].data, RAW[::-1] * 1e-9)
        ascii_ = ("ASCII:\nShimadzu SPM File Format Version 4.0\n[SCANNING PARAMS]\nPixelsX: 3\nPixelsY: 2\n"
                  "PixelsZ: 1\nSizeX: 3 nm\nSizeY: 2 nm\nSizeZ: 1 nm\n[DATA Unit(nm)]\n1,2,3\n4,5,6\n").encode()
        (image,) = self.load("s.txt", ascii_.ljust(32800, b" "), "Shimadzu")
        np.testing.assert_allclose(image.channels[0].data, RAW * 1e-9)

    def test_psi_hdf4(self):
        psi = bytearray(202)
        psi[4:4 + 5] = b"Topo\0"
        struct.pack_into("<HH", psi, 4 + 32 + 8 + 4 + 2, 3, 2)
        struct.pack_into("<ff", psi, 66, 3.0, 2.0)            # (x, y scale in µm)
        struct.pack_into("<fff", psi, 106, 1.0, 0.0, 2.0)     # (sample bias, tip bias, Z gain)
        psi[118:120] = b"nm"                                    # (Z gain unit)
        data = np.asarray(RAW, "<i2").tobytes()
        start = 4 + 6 + 2 * 12  # (magic, the block's header, two descriptors)
        dd = struct.pack(">HI", 2, 0) + struct.pack(">HHII", 0x8009, 1, start, len(psi)) \
            + struct.pack(">HHII", 702, 1, start + len(psi), len(data))
        (image,) = self.load("p.hdf", b"\x0e\x03\x13\x01" + dd + bytes(psi) + data, "Psi")
        np.testing.assert_allclose(image.channels[0].data, RAW[::-1] * 2e-9)
        self.assertAlmostEqual(image.x_size, 3e-6)

    def test_ezd(self):
        header = ("[DataSet]\r\nGroupCount=1\r\nGr0-Count=1\r\nGr0-Ch0=Topo\r\n[Topo]\r\nSaveMode=Binary\r\n"
                  "SaveBits=16\r\nSaveSign=Signed\r\nSaveOrder=Intel\r\nFrame=Scan forward\r\nPoints=3\r\nLines=2\r\n"
                  "Dim0Unit=m\r\nDim0Range=3e-9\r\nDim1Unit=m\r\nDim1Range=2e-9\r\nDim2Name=Z-Axis\r\nDim2Unit=m\r\n"
                  "Dim2Min=0\r\nDim2Range=65536e-9\r\n#!").encode()
        raw = np.asarray(RAW - 32768, "<i2")
        (image,) = self.load("t.ezd", header + raw.tobytes(), "Nanosurf", listed=True)  # (the .nid reader's layout)
        np.testing.assert_allclose(image.channels[0].data, RAW[::-1] * 1e-9)
        self.assertEqual(image.channels[0].direction, "forward")
        self.assertEqual(image.source_format, "EZD data")
        (image,) = self.load("u.ezd", header + raw.tobytes() + b"\0" * 7, "Nanosurf", listed=True)
        np.testing.assert_allclose(image.channels[0].data, RAW[::-1] * 1e-9)  # (data right after "#!")
        with self.assertRaises(ReaderError):  # (data saved as text: refused, not misread)
            self.load("v.ezd", header.replace(b"SaveMode=Binary", b"SaveMode=Ascii") + raw.tobytes(), "Nanosurf",
                      listed=True)

    # -------------------------------------------------------------------------------------- native and XYZ
    def test_native_gwy(self):
        def string(text: str) -> bytes:
            return text.encode() + b"\0"

        def obj(name: str, items: list[tuple[str, str, bytes]]) -> bytes:
            body = b"".join(string(k) + t.encode() + v for k, t, v in items)
            return string(name) + struct.pack("<I", len(body)) + body

        def unit(text: str) -> bytes:
            return obj("GwySIUnit", [("unitstr", "s", string(text))])

        def darray(values) -> bytes:
            values = np.asarray(values, "<f8").ravel()
            return struct.pack("<I", values.size) + values.tobytes()

        field = obj("GwyDataField", [("xres", "i", struct.pack("<i", 3)), ("yres", "i", struct.pack("<i", 2)),
                                     ("xreal", "d", struct.pack("<d", 3e-6)), ("yreal", "d", struct.pack("<d", 2e-6)),
                                     ("si_unit_xy", "o", unit("m")), ("si_unit_z", "o", unit("m")),
                                     ("data", "D", darray(RAW))])
        brick = obj("GwyBrick", [("xres", "i", struct.pack("<i", 2)), ("yres", "i", struct.pack("<i", 1)),
                                 ("zres", "i", struct.pack("<i", 3)), ("xreal", "d", struct.pack("<d", 1.0)),
                                 ("yreal", "d", struct.pack("<d", 1.0)), ("zreal", "d", struct.pack("<d", 3.0)),
                                 ("si_unit_z", "o", unit("V")), ("si_unit_w", "o", unit("A")),
                                 ("data", "D", darray(np.arange(6)))])
        curve = obj("GwyGraphCurveModel", [("xdata", "D", darray([0, 1, 2])), ("ydata", "D", darray([5, 6, 7])),
                                           ("description", "s", string("I(V)"))])
        graph = obj("GwyGraphModel", [("curves", "O", struct.pack("<I", 1) + curve), ("title", "s", string("G")),
                                      ("x_unit", "o", unit("V")), ("y_unit", "o", unit("A"))])
        root = obj("GwyContainer", [("/0/data", "o", field), ("/0/data/title", "s", string("Height")),
                                    ("/brick/0", "o", brick), ("/0/graph/graph/1", "o", graph)])
        datasets = self.load("a.gwy", b"GWYP" + root, "Gwyddion")
        image = next(d for d in datasets if isinstance(d, ImageData))
        np.testing.assert_allclose(image.channels[0].data, RAW)
        self.assertEqual(image.channels[0].name, "Height")
        grid = next(d for d in datasets if isinstance(d, GridData))
        self.assertEqual(grid.channels[0].data.shape, (1, 2, 3))
        np.testing.assert_allclose(grid.channels[0].data[0, 1], [1, 3, 5])
        np.testing.assert_allclose(grid.sweep.values, [0, 1, 2])
        spectrum = next(d for d in datasets if isinstance(d, SpectrumData))
        np.testing.assert_allclose(spectrum.channels[0].data, [5, 6, 7])
        self.assertEqual(spectrum.x.unit, "V")

    def test_gxyzf_on_a_grid(self):
        header = b"Gwyddion XYZ Field 1.0\nNChannels = 1\nXYUnits = m\nZUnits = m\nTitle1 = Z\n"
        pad = 8 - len(header) % 8
        points = np.array([[x, y, 10 * y + x] for y in (0.0, 1.0) for x in (0.0, 1.0, 2.0)], "<f8")
        (image,) = self.load("p.gxyzf", header + b"\0" * pad + points.tobytes(), "Gwyddion")
        np.testing.assert_allclose(image.channels[0].data, [[10, 11, 12], [0, 1, 2]])

    # ----------------------------------------------------------------------------------- containers
    def test_netcdf(self):
        def name(text: str) -> bytes:
            raw = text.encode()
            return struct.pack(">I", len(raw)) + raw + b"\0" * ((4 - len(raw) % 4) % 4)

        def attr(key: str, text: str) -> bytes:
            raw = text.encode()
            return name(key) + struct.pack(">II", 2, len(raw)) + raw + b"\0" * ((4 - len(raw) % 4) % 4)

        dims = [("time", 1), ("value", 1), ("dimy", 2), ("dimx", 3)]
        variables = [("H", [0, 1, 2, 3], [attr("long_name", "Topo")], 3, 12),
                     ("rangex", [], [attr("var_unit", "AA")], 5, 4), ("rangey", [], [attr("var_unit", "AA")], 5, 4),
                     ("dz", [], [attr("unit", "AA")], 5, 4), ("rangez", [], [attr("unit", "AA")], 5, 4)]
        head = b"CDF\x01" + struct.pack(">I", 0) + struct.pack(">II", 10, len(dims)) \
            + b"".join(name(n) + struct.pack(">I", l) for n, l in dims) + struct.pack(">II", 0, 0)
        var_part = struct.pack(">II", 11, len(variables))
        size = len(head) + len(var_part) + sum(len(name(v[0])) + 4 + 4 * len(v[1]) + 8 + sum(map(len, v[2])) + 12
                                               for v in variables)
        offset, data_part = size, b""
        values = {"H": np.asarray(RAW, ">i2").tobytes(), "rangex": struct.pack(">f", 30.0),
                  "rangey": struct.pack(">f", 20.0), "dz": struct.pack(">f", 0.5), "rangez": struct.pack(">f", 1.0)}
        for vname, dimids, attrs, kind, vsize in variables:
            var_part += name(vname) + struct.pack(">I", len(dimids)) + b"".join(struct.pack(">I", d) for d in dimids)
            var_part += struct.pack(">II", 12, len(attrs)) + b"".join(attrs) + struct.pack(">III", kind, vsize, offset)
            data_part += values[vname]
            offset += vsize
        (image,) = self.load("g.nc", head + var_part + data_part, "GSXM")
        np.testing.assert_allclose(image.channels[0].data, RAW * 0.5e-10)
        self.assertAlmostEqual(image.x_size, 30e-10)

    def test_nanoscan_xml(self):
        data = base64.b64encode(np.asarray(RAW, "<f4").tobytes()).decode()

        def v(text) -> str:
            return f"<v>{text}</v>"

        xml = (f'<?xml version="1.0"?><scan xmlns="http://www.nanoscan.ch/SPM"><vector><contents>'
               f'<size><contents><fast_axis>{v(3)}</fast_axis><slow_axis>{v(2)}</slow_axis></contents></size>'
               f'<area><contents><unit>{v("nm")}</unit><size><contents><fast_axis>{v(3)}</fast_axis>'
               f'<slow_axis>{v(2)}</slow_axis></contents></size></contents></area>'
               f'<direction><vector><contents><name>{v("forward")}</name><channel><vector><contents>'
               f'<name>{v("Topography")}</name><unit>{v("nm")}</unit><data>{v(data)}</data>'
               f'</contents></vector></channel></contents></vector></direction>'
               f'<instrumental_parameters><contents><z_control><contents>'
               f'<z_feedback_channel>{v("df")}</z_feedback_channel><proportional_z_gain>{v(1.5)}'
               f'</proportional_z_gain><proportional_z_gain_unit>{v("nm/V")}</proportional_z_gain_unit>'
               f'<setpoint>{v(-2)}</setpoint><setpoint_unit>{v("Hz")}</setpoint_unit></contents></z_control>'
               f'<tip_bias>{v(0.5)}</tip_bias><tip_bias_unit>{v("V")}</tip_bias_unit>'
               f'<setpoint>{v(3)}</setpoint></contents></instrumental_parameters></contents></vector></scan>')
        (image,) = self.load("n.xml", xml.encode(), "Nanoscan")
        np.testing.assert_allclose(image.channels[0].data, RAW[::-1] * 1e-9)
        self.assertEqual(image.channels[0].direction, "forward")
        self.assertAlmostEqual(image.x_size, 3e-9)
        # the settings come in groups: one entry per value with its unit after it (not one value per group)
        self.assertEqual(image.metadata, {"Z control: Z feedback channel": "df",
                                          "Z control: Proportional z gain": "1.5 nm/V",
                                          "Z control: Setpoint": "-2 Hz", "Tip bias": "0.5 V", "Setpoint": "3"})

    def test_nanoscan_xml_curves(self):
        """Sweeps against the first axis (its start, then steps of (stop - start) / points): one line gives a curve
        per channel, several lines with a second axis a curve per line named after that axis's value."""
        def v(text) -> str:
            return f"<v>{text}</v>"

        def scan(cols: int, rows: int, values, axes: list[tuple]) -> bytes:
            data = base64.b64encode(np.asarray(values, "<f4").tobytes()).decode()
            axis_part = "".join(f"<contents><name>{v(n)}</name><unit>{v(u)}</unit><start><vector>{v(a)}</vector>"
                                f"</start><stop><vector>{v(b)}</vector></stop></contents>" for n, u, a, b in axes)
            return (f'<?xml version="1.0"?><scan xmlns="http://www.swissprobe.com/SPM"><vector><contents>'
                    f'<size><contents><fast_axis>{v(cols)}</fast_axis><slow_axis>{v(rows)}</slow_axis></contents>'
                    f'</size><axis><vector>{axis_part}</vector></axis>'
                    f'<direction><vector><contents><name>{v("backward")}</name><channel><vector><contents>'
                    f'<name>{v("Deflection")}</name><unit>{v("V")}</unit><data>{v(data)}</data>'
                    f'</contents></vector></channel></contents></vector></direction></contents></vector></scan>'
                    ).encode()

        # one line, stopped after two points
        (curves,) = self.load("one.xml", scan(3, 1, [1, 2], [("Z", "nm", 0, 30)]), "Nanoscan")
        self.assertIsInstance(curves, SpectrumData)
        self.assertEqual((curves.x.name, curves.x.unit), ("Z", "m"))
        np.testing.assert_allclose(curves.x.values, [0, 10e-9, 20e-9])
        np.testing.assert_allclose(curves.channels[0].data, [1, 2, np.nan])
        self.assertEqual(curves.channels[0].direction, "backward")
        # several lines and a second axis: curves, not an image
        (curves,) = self.load("lines.xml", scan(3, 2, RAW, [("Z", "nm", 0, 30), ("Bias", "V", 1, 2)]),
                              "Nanoscan")
        self.assertIsInstance(curves, SpectrumData)
        self.assertEqual([c.name for c in curves.channels], ["Deflection (Bias = 1 V)", "Deflection (Bias = 2 V)"])
        np.testing.assert_allclose([c.data for c in curves.channels], RAW)
        np.testing.assert_allclose(curves.x.values, [0, 10e-9, 20e-9])
        # a sweep without extent: the points numbered
        (curves,) = self.load("flat.xml", scan(3, 1, [1, 2, 3], [("Z", "nm", 5, 5)]), "Nanoscan")
        self.assertEqual(curves.x.name, "Point")
        np.testing.assert_allclose(curves.x.values, [0, 1, 2])

    def test_nanoscantech_zip(self):
        image_item = ("3d\nXCUnit nm 1\nZCUnit nm 1\nPlotsXLimits 0 3\nPlotsYLimits 0 2\nName Height\n[BeginOfItem]\n"
                      "0 0 1\n1 0 2\n2 0 3\n0 1 4\n1 1 5\n2 1 6\n")
        curve_item = "2d\nName Spec\nXCUnit V 0\nYCUnit A 0\n[BeginOfItem]\n0 1\n1 2\n[EndOfItem]\n"
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("0.lsdlsd", image_item)
            archive.writestr("1.lsdlsd", curve_item)
        datasets = self.load("a.nstdat", buffer.getvalue(), "NanoScanTech")
        image = next(d for d in datasets if isinstance(d, ImageData))
        np.testing.assert_allclose(image.channels[0].data, RAW * 1e-9)   # (ZCUnit nm)
        self.assertAlmostEqual(image.x_size, 3e-9)
        self.assertTrue(any(isinstance(d, SpectrumData) for d in datasets))

    def test_nanoobserver_v133(self):
        imaging = ('<Imaging><ImagingParameters>Resolution=3, 2\nSize=3e-6,2e-6\n</ImagingParameters>'
                   '<ChannelList><ChannelData Name="Topography" Unit="m"><Left NaoSubFile="Data\\Streams\\t.dat"/>'
                   '</ChannelData></ChannelList></Imaging>')
        stream = struct.pack("<III", 3, 2, 2)
        for line, row in ((0, RAW[1]), (1, RAW[0])):  # (line numbers from the bottom)
            stream += struct.pack("<I", line) + np.asarray(row, "<f4").tobytes()
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("NAO_v133.txt", "")
            archive.writestr("Data/Imaging.xml", imaging)
            archive.writestr("Data/Streams/t.dat", stream)
        (image,) = self.load("a.nao", buffer.getvalue(), "NanoObserver")
        np.testing.assert_allclose(image.channels[0].data, RAW)
        self.assertEqual(image.channels[0].direction, "forward")

    # ---------------------------------------------------------------------------- movies, maps, packed
    def test_asd_movie(self):
        operator, comment = b"op", b"hi"
        header = struct.pack("<I", 1) + struct.pack("<II", 165 + 4, 32) + struct.pack("<III", 0, 2, 2)
        header += struct.pack("<II", 0x5054, 0x4850) + struct.pack("<II", 2, 2) + struct.pack("<II", 0, 0)
        header += struct.pack("<II", 3, 2) + struct.pack("<II", 300, 200) + struct.pack("<BI", 0, 1)
        header += struct.pack("<6I", 2024, 1, 2, 3, 4, 5) + struct.pack("<II", 0, 0) + struct.pack("<fff", 10, 1, 1)
        header += struct.pack("<i", 0) + b"\0" * 12 + struct.pack("<I", 0) + struct.pack("<II", 2, 12)
        header += struct.pack("<ff", 0, 0) + struct.pack("<4f", 1, 1, 1, 1) + operator + comment
        self.assertEqual(len(header), 169)
        frames = b""
        for channel in range(2):
            for frame in range(2):
                frames += b"\0" * 32 + np.asarray(RAW + 10 * frame + channel, "<i2").tobytes()
        movies = self.load("m.asd", header + frames, "ASD")
        self.assertEqual(len(movies), 2)
        self.assertIsInstance(movies[0], MovieData)
        self.assertEqual(len(movies[0].channels), 2)
        volts = (RAW + 10) / 4096 * 2.5   # (range code 2: 0 … 2.5 V, 12 bits; 1 nm/V, gain 1)
        np.testing.assert_allclose(movies[0].channels[1].data, volts * 1e-9)
        self.assertEqual(movies[0].channels[0].unit, "m")
        self.assertAlmostEqual(movies[0].x_size, 300e-9)

    def test_ps_ppt_curve_map(self):
        def frame(obj) -> bytes:
            return json.dumps(obj).encode()

        def numbers(values) -> str:
            return base64.b64encode(np.asarray(values, "<f4").tobytes()).decode()

        start = frame({"type": "scan.start", "geometry": {"direction": "Forward", "pixelWidth": 2, "pixelHeight": 1,
                                                          "width": 2.0, "height": 1.0}})
        param = frame({"type": "ppt.param", "spring": 1.5})
        rtfd = [frame({"type": "ppt.rtfd", "info": {"channels": [{"id": "Force", "unit": "nN"},
                                                                 {"id": "ZHeight", "unit": "um"}],
                                                    "index": {"fast": k, "slow": 0}, "padding": False},
                       "numbers": [numbers([1, 2, 3]), numbers([4, 5, 6])]}) for k in range(2)]
        stop = frame({"type": "scan.stop"})
        frames = [(0, start), (16, param), (17, rtfd[0]), (17, rtfd[1]), (1, stop)]
        offset = 26 + 8 * len(frames) + 4  # (a few bytes between the table and the first frame)
        table, body = b"", b""
        for kind, content in frames:
            table += struct.pack(">II", kind << 24, offset + len(body))
            body += content
        content = b"PS-PPT/v1\n" + struct.pack(">IIII", len(frames), 0, 0, 0) + table + b"\0" * 4 + body
        (grid,) = self.load("c.ps-ppt", content, "Park Systems", listed=True)
        self.assertEqual([c.name for c in grid.channels], ["ZHeight", "Force"])
        np.testing.assert_allclose(grid.channels[0].data[0, 1], [4e-6, 5e-6, 6e-6], rtol=1e-6)
        np.testing.assert_allclose(grid.channels[1].data[0, 0], [1e-9, 2e-9, 3e-9], rtol=1e-6)
        self.assertAlmostEqual(grid.x_size, 2e-6)

    def test_packed_experiment(self):
        wave = write_ibw(self.dir / "w.ibw", np.arange(4, dtype=float) * 1e-9, steps=(0.5, 1, 1, 1),
                         dim_units=("V", "", "", "")).read_bytes()
        record = struct.pack("<HhI", 3, 0, len(wave)) + wave
        other = struct.pack("<HhI", 1, 0, 4) + b"\0" * 4   # (variables: skipped)
        datasets = self.load("e.pxp", other + record, "WaveMetrics")
        self.assertEqual(len(datasets), 1)
        np.testing.assert_allclose(datasets[0].channels[0].data, np.arange(4) * 1e-9)

    # -------------------------------------------------------------------------------- formats window
    def test_unlisted_formats_have_extensions_and_names_of_data(self):
        others = [r for r in registered_readers() if not r.listed]
        self.assertEqual(len(others), 30)  # (with the LF dI/dV map and topography, the UDS data and workspaces,
        #                                    the generic text data; .ezd, .plt, .ps-ppt now in their vendors' rows)
        for reader in others:
            self.assertTrue(reader.patterns and reader.vendor and reader.name, reader.__name__)


if __name__ == "__main__":
    unittest.main()
