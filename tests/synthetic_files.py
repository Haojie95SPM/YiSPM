# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""Writers of small synthetic files following each vendor's documented layout.

They let the test-suite check the readers' parsing logic (offsets, flips,
unit conversions) without shipping real data files.  They are NOT a
substitute for testing with real measurement files.
"""

from __future__ import annotations

import zlib
from pathlib import Path

import numpy as np

# A small "true" image (row 0 = top), used by several tests.
TRUE_IMAGE = np.arange(12, dtype=float).reshape(3, 4)


# ----------------------------------------------------------------- Nanonis
def write_nanonis_sxm(path: Path) -> Path:
    header = (
        ":NANONIS_VERSION:\n2\n"
        ":SCANIT_TYPE:\n              FLOAT            MSBFIRST\n"
        ":REC_DATE:\n15.10.2026\n:REC_TIME:\n12:00:00\n:ACQ_TIME:\n       10.0\n"
        ":SCAN_PIXELS:\n       4       3\n"
        ":SCAN_RANGE:\n           4.000000E-9           3.000000E-9\n"
        ":SCAN_OFFSET:\n             1.000000E-9         2.000000E-9\n"
        ":SCAN_ANGLE:\n            0.000E+0\n:SCAN_DIR:\nup\n:BIAS:\n            5.000E-1\n"
        ":Z-CONTROLLER:\n\tName\ton\tSetpoint\tP-gain\tI-gain\tT-const\n"
        "\tlog Current\t1\t1.000E-10 A\t1.000E-12 m\t3.000E-9 m/s\t3.333E-4 s\n"
        ":COMMENT:\nsynthetic test file\n"
        ":DATA_INFO:\n\tChannel\tName\tUnit\tDirection\tCalibration\tOffset\n"
        "\t14\tZ\tm\tboth\t-1.200E-8\t0.000E+0\n"
        "\t0\tCurrent\tA\tforward\t1.000E-10\t0.000E+0\n\n"
        ":SCANIT_END:\n\n\n"
    )
    stored_fwd = TRUE_IMAGE[::-1, :]          # scan "up": bottom line first
    stored_bwd = TRUE_IMAGE[::-1, ::-1] * 2   # backward lines run right to left
    stored_cur = TRUE_IMAGE[::-1, :] * 1e-12
    data = np.concatenate([stored_fwd.ravel(), stored_bwd.ravel(), stored_cur.ravel()])
    path.write_bytes(header.encode("latin-1") + b"\x1a\x04" + data.astype(">f4").tobytes())
    return path


def write_nanonis_dat(path: Path) -> Path:
    lines = [
        "Experiment\tbias spectroscopy\t",
        "Date\t15.10.2026 12:00:00\t",
        "X (m)\t1.5E-9\t",
        "Y (m)\t-2.5E-9\t",
        "Bias>Bias (V)\t5E-1\t",
        "Z-Controller>Setpoint\t1E-10\t",
        "Z-Controller>Setpoint unit\tA\t",
        "",
        "[DATA]",
        "Bias calc (V)\tCurrent (A)\tCurrent [bwd] (A)\tLI Demod 1 X (A)",
    ]
    for v in np.linspace(-1, 1, 5):
        lines.append(f"{v:.6E}\t{v * 1e-9:.6E}\t{v * 2e-9:.6E}\t{abs(v) * 1e-12:.6E}")
    path.write_text("\r\n".join(lines) + "\r\n", encoding="latin-1")
    return path


def show_current(window) -> None:
    """Tick only the current (forward and backward) in a window of curves of :func:`write_nanonis_dat`'s file: it
    opens on its dI/dV signal (LI Demod 1 X), the tests written for its current choose it."""
    from PySide6 import QtCore
    for k, channel in enumerate(window.dataset.channels):
        window.channel_list.item(k).setCheckState(QtCore.Qt.CheckState.Checked if channel.name == "Current"
                                                  else QtCore.Qt.CheckState.Unchecked)


def write_nanonis_3ds(path: Path) -> tuple[Path, np.ndarray]:
    """3 x 2 grid, 4 points, 2 channels; returns the expected Current cube."""
    nx, ny, npts = 3, 2, 4
    header = (
        'Grid dim="3 x 2"\r\n'
        "Grid settings=0.000000E+0;0.000000E+0;2.000000E-9;1.000000E-9;0.000000E+0\r\n"
        "Filetype=Linear\r\n"
        'Sweep Signal="Bias (V)"\r\n'
        'Fixed parameters="Sweep Start;Sweep End"\r\n'
        'Experiment parameters="X (m);Y (m);Z (m)"\r\n'
        "# Parameters (4 byte)=5\r\n"
        "Experiment size (bytes)=32\r\n"
        "Points=4\r\n"
        'Channels="Current (A);LI Demod 1 X (A)"\r\n'
        'Experiment="Grid Spectroscopy"\r\n'
        ":HEADER_END:\r\n"
    )
    expected = np.full((ny, nx, npts), np.nan)  # display orientation (row 0 = top)
    records = []
    for stored_row in range(ny):          # Nanonis stores the bottom row first here
        y = stored_row * 1e-9
        for col in range(nx):
            x = col * 1e-9
            current = np.arange(npts) + 10 * stored_row + col
            if stored_row == ny - 1 and col == nx - 1:  # last point never measured
                records.append(np.zeros(5 + 2 * npts))
                continue
            records.append(np.concatenate([[-1.0, 1.0, x, y, 1e-10 * (col + 1)],
                                           current * 1e-12, current * 1e-13]))
            expected[ny - 1 - stored_row, col] = current * 1e-12
    data = np.concatenate(records).astype(">f4").tobytes()
    path.write_bytes(header.encode("latin-1") + data)
    return path, expected


# ----------------------------------------------------------------- Createc
CREATEC_KEYS = [
    "Titel / Titel=synthetic",
    "Num.X / Num.X=4",
    "Num.Y / Num.Y=3",
    "Delta X / Delta X [Dac]=16",
    "Delta Y / Delta Y [Dac]=16",
    "GainX / GainX=10",
    "GainY / GainY=10",
    "GainZ / GainZ=10",
    "Xpiezoconst=10.0",
    "YPiezoconst=10.0",
    "ZPiezoconst=20.0",
    "Gainpreamp / GainPre 10^=9",
    "DAC-Type=20bit",
    "BiasVolt.[mV]=500",
    "Current[A]=1E-10",
    "Channels / Channels=2",
    "Channelselectval / Channelselectval=3",
]


def _createc_header(tag: str, keys: list[str]) -> bytes:
    text = (tag + "\r\n" + "\r\n".join(keys) + "\r\n").encode("cp1252")
    return text + b" " * (16384 - 4 - len(text)) + b"DATA"


def write_createc_dat(path: Path) -> Path:
    topo = TRUE_IMAGE * 1000.0
    current = TRUE_IMAGE * 10.0
    payload = b"\x00" * 4 + np.concatenate([topo.ravel(), current.ravel()]).astype("<f4").tobytes()
    path.write_bytes(_createc_header("[Paramco32]", CREATEC_KEYS) + zlib.compress(payload))
    return path


def write_createc_specgrid(path: Path) -> tuple[Path, np.ndarray]:
    """3 x 2 grid of 4-point spectra (Current, Lock-in X), last point not measured.

    No ``.specgrid.dat`` is written: the reader then converts the current with
    the gain stored in the binary header.  Returns the expected raw current.
    """
    nx, ny, points = 3, 2, 4
    header = np.zeros(256, dtype="<i4")
    header[[1, 2, 7, 9, 14, 15, 23, 24, 25, 26, 27, 28]] = [30, 20, points, 9, 2, 3, nx, ny, 10, 10, 15, 10]
    table = np.column_stack([np.linspace(1000, -1000, points), np.zeros(points), np.zeros(points)])
    expected = np.full((ny, nx, points), np.nan)
    spectra = []
    for k in range(nx * ny - 1):
        current = np.arange(points) + 10.0 * k
        expected[k // nx, k % nx] = current
        spectra.append(np.column_stack([current, -current]))
    data = np.concatenate([table.ravel()] + [s.ravel() for s in spectra]).astype("<f4")
    path.write_bytes(header.tobytes() + data.tobytes())
    return path, expected


def write_createc_vert(path: Path) -> Path:
    keys = CREATEC_KEYS[:-2]
    lines = ["", "    5    100    200    3    3    2    2    1.5    2.5"]
    for i, v in enumerate(np.linspace(-1000, 1000, 5)):
        lines.append(f"{i}\t{v:.3f}\t{v / 10:.3f}\t{v * 2:.3f}\t{v * 3:.3f}")
    body = "\r\n".join(lines) + "\r\n"
    path.write_bytes(_createc_header("[ParVERT32]", keys) + body.encode("cp1252"))
    return path


LINE_BIAS_MV = np.array([1000, 1000, 500, 0, -500, -1000, -500, 0, 500, 1000, 1000], dtype=float)
LINE_VPOINTS = ["Vpoint0.t=0", "Vpoint1.t=1", "Vpoint2.t=5", "Vpoint3.t=9", "Vpoint4.t=11", "Vpoint5.t=0",
                "Vpoint0.V=1000", "Vpoint1.V=1000", "Vpoint2.V=-1000", "Vpoint3.V=1000", "Vpoint4.V=1000"]


def write_createc_line(folder: Path, n: int = 4, stop_last_after: int | None = None) -> list[Path]:
    """Createc line spectroscopy ``A261015.120000.L0001.VERT`` ... like real files.

    Each spectrum: 2 points at +1 V, ramp to -1 V (forward), ramp back to +1 V
    (backward), 1 more point at +1 V.  Spectrum k is taken at x = 0.5*k nm.
    Raw values: Current = V[mV] + 100 k; Lock-in X = |V| + 10 k, plus 1 on the
    backward ramp (the turning point excepted).  The last file stops after
    ``stop_last_after`` rows (the rest are zeros, as when a line is stopped).
    """
    paths = []
    for k in range(n):
        v = LINE_BIAS_MV
        backward = np.arange(len(v)) > 5
        rows = np.column_stack([np.arange(len(v)), v, np.zeros(len(v)), v + 100 * k,
                                np.abs(v) + 10 * k + backward])
        if k == n - 1 and stop_last_after is not None:
            rows[stop_last_after:, 1:] = 0.0
        lines = ["", f"    {len(v)}    0    0    3    3    2    2    {0.5 * k:.3f}    0.000"]
        lines += ["\t".join(f"{x:.5E}" if j else f"{int(x)}" for j, x in enumerate(row)) for row in rows]
        path = folder / f"A261015.120000.L{k + 1:04d}.VERT"
        path.write_bytes(_createc_header("[ParVERT33]", CREATEC_KEYS[:-2] + LINE_VPOINTS)
                         + ("\r\n".join(lines) + "\r\n").encode("cp1252"))
        paths.append(path)
    return paths


# -------------------------------------------------------------- WSxM (modern)
def write_wsxm_image(path: Path, extra: str = "", processes: str = "") -> Path:
    """int16 image whose display orientation equals TRUE_IMAGE.  ``extra``: more header sections (text
    with "[Section]" and "    Key: value" lines, e.g. a palette); ``processes``: "Image processes"."""
    sections = (
        "[Control]\r\n\r\n    X Amplitude: 40 nm\r\n    Y Amplitude: 30 nm\r\n"
        "    Topography Bias: 0.5 V\r\n    Set Point: 1 nA\r\n\r\n"
        "[General Info]\r\n\r\n    Acquisition channel: Topography\r\n"
        "    Image Data Type: short\r\n" + (f"    Image processes: {processes}\r\n" if processes else "") +
        "    Number of columns: 4\r\n    Number of rows: 3\r\n"
        "    Z Amplitude: 11 nm\r\n\r\n" + extra.replace("\n", "\r\n").replace("\r\r\n", "\r\n") + "[Header end]\r\n"
    )
    first = "WSxM file copyright UAM\r\nSxM Image file\r\nImage header size: 0000\r\n\r\n"
    header = first + sections
    header = header.replace("0000", f"{len(header):04d}")
    stored = TRUE_IMAGE[::-1, ::-1].astype("<i2")
    path.write_bytes(header.encode("latin-1") + stored.tobytes())
    return path


def write_wsxm_gsi(path: Path, rows: int = 2, cols: int = 3, points: int = 4, angle: float = 0.0) -> tuple[Path, np.ndarray, np.ndarray]:
    """A WSxM spectroscopy imaging file (.gsi) as WSxM writes it: header, topography (in m), then one map
    per ramp point (in pA), all stored rotated by 180°.  Returns (path, topography as displayed in m,
    spectra as displayed (rows, cols, points) in A)."""
    topo = np.arange(rows * cols, dtype=float).reshape(rows, cols) * 1e-10            # displayed, m
    spectra = (np.arange(rows * cols)[:, None] * 10 + np.arange(points)[None, :]).reshape(rows, cols, points) * 1e-12
    ramp = "".join(f"    Image {k:03d}: {4 - k} mV\r\n" for k in range(points))
    header = ("WSxM file copyright UAM\r\nSpectroscopy Imaging Image file\r\nImage header size: 0000\r\n\r\n"
              f"[Control]\r\n\r\n    Angle: {angle:g}\r\n    X Amplitude: 3e-009 m\r\n    X Offset: 1e-009 m\r\n"
              "    Y Amplitude: 2e-009 m\r\n    Y Offset: 0 m\r\n\r\n"
              "[General Info]\r\n\r\n    Acquisition channel: LI Demod 1 X\r\n    Image Data Type: double\r\n"
              f"    Image processes: converted\r\n    Number of columns: {cols}\r\n"
              f"    Number of points per ramp: {points}\r\n    Number of rows: {rows}\r\n    Output channel: Bias\r\n"
              "    Spectroscopy Amplitude: 50 pA\r\n    Z Amplitude: 1e-010 m\r\n\r\n"
              f"[Spectroscopy images ramp value list]\r\n\r\n{ramp}\r\n[Header end]\r\n")
    header = header.replace("0000", f"{len(header):04d}")
    stored_topo = topo[::-1, ::-1] / 1.0                                             # m (unit of Z Amplitude)
    stored_maps = (spectra[::-1, ::-1, :] / 1e-12).transpose(2, 0, 1)                # pA, one map per point
    path.write_bytes(header.encode("latin-1") + np.concatenate([stored_topo.ravel(), stored_maps.ravel()])
                     .astype("<f8").tobytes())
    return path, topo, spectra


def write_wsxm_curve(path: Path) -> Path:
    header = (
        "WSxM file copyright UAM\r\nIV curve file\r\nImage header size: 0\r\n\r\n"
        "[General Info]\r\n\r\n    Number of lines: 2\r\n    Number of points: 3\r\n"
        "    X axis text: Bias [V]\r\n    X axis unit: V\r\n"
        "    Y axis text: Current [nA]\r\n    Y axis unit: nA\r\n\r\n[Header end]\r\n"
    )
    rows = ["-1 -2 -1 -4", "0 0 0 0", "1 2 1 4"]
    path.write_bytes((header + "\r\n".join(rows) + "\r\n").encode("latin-1"))
    return path


# ----------------------------------------------------------------- Bruker
def write_nanoscope_force(path: Path) -> tuple[Path, np.ndarray]:
    """A NanoScope force curve (assumed layout: extend then retract, int16).

    Returns the raw values (extend + retract).
    """
    header_size = 4096
    raw = np.array([0, 10, 20, 30, 30, 20, 10, 0], dtype="<i2")
    lines = [
        "\\*Force file list", "\\Version: 0x09400202", f"\\Data length: {header_size}",
        "\\*Scanner list", "\\@Sens. Zsens: V 20.00000 nm/V",
        "\\*Ciao force list", "\\@4:Ramp size Zsweep: V [Sens. Zsens] (0.006713867 V/LSB) 10.00000 V",
        "\\@4:Ramp offset Zsweep: V [Sens. Zsens] (0.006713867 V/LSB) 0 V",
        "\\@Sens. DeflSens: V 50.00000 nm/V",
        "\\*Ciao force image list", f"\\Data offset: {header_size}", f"\\Data length: {raw.nbytes}",
        "\\Bytes/pixel: 2", "\\Samps/line: 4 4",
        '\\@4:Image Data: S [DeflectionError] "Deflection Error"',
        "\\@4:Z scale: V [Sens. DeflSens] (0.0003750000 V/LSB) 24.57600 V",
        "\\*File list end",
    ]
    text = "\r\n".join(lines).encode("latin-1") + b"\r\n\x1a"
    path.write_bytes(text + b"\x00" * (header_size - len(text)) + raw.tobytes())
    return path, raw.astype(float)


# ----------------------------------------------------------------- Nanosurf
def write_nanosurf_nid(path: Path, blocks: list[dict], info: list[tuple[str, str]] = (),
                       sections: dict[str, dict[str, str]] | None = None) -> Path:
    """A Nanosurf ``.nid`` file (layout in docs/FILE_FORMATS.md).

    ``blocks``: one dict per channel with ``frame`` ("Scan forward", "Spec backward"...), ``raw``
    (lines × points integers, stored as given), and optionally ``dtype`` (default "<i2"),
    ``entries`` (Dim0Min, Dim2Range, LineDim0Points... as strings) and ``sign``/``order``.
    Channels of one frame form a group (numbered from 1, as in real files); the data follow
    "#!" in that order.  ``info``: [DataSet-Info] lines; ``sections``: more sections.
    """
    frames = list(dict.fromkeys(block["frame"] for block in blocks))
    head = ["[DataSet]", "Version=2", f"GroupCount={len(frames)}"]
    for g, frame in enumerate(frames):
        head += [f"Gr{g}-Name={frame}", f"Gr{g}-ID=0", f"Gr{g}-Count=8"]
    ordered, channel_sections = [], []
    for g, frame in enumerate(frames):
        for c, block in enumerate((b for b in blocks if b["frame"] == frame), start=1):
            name = f"DataSet-{g}:{c}"
            head.append(f"Gr{g}-Ch{c}={name}")
            ordered.append(block)
            raw = np.asarray(block["raw"])
            dtype = np.dtype(block.get("dtype", "<i2"))
            entries = {"Version": "3", "Points": str(raw.shape[1]), "Lines": str(raw.shape[0]), "Frame": frame,
                       "CurLine": str(raw.shape[0] - 1), "Dim0Name": "X*", "Dim0Unit": "m", "Dim0Range": "1e-06",
                       "Dim0Min": "0", "Dim1Name": "Y*", "Dim1Unit": "m", "Dim1Range": "1e-06", "Dim1Min": "0",
                       "Dim2Name": "Z-Axis", "Dim2Unit": "m", "Dim2Range": "2e-06", "Dim2Min": "-1e-06",
                       "SaveMode": "Binary", "SaveBits": str(dtype.itemsize * 8),
                       "SaveSign": block.get("sign", "Signed"), "SaveOrder": block.get("order", "Intel")}
            entries.update(block.get("entries", {}))
            channel_sections.append([f"[{name}]"] + [f"{k}={v}" for k, v in entries.items()])
    head += ["SetInfos=DataSet-Info", "InfoSetCount=1", "InfoSet0=DataSetInfos"]
    parts = [head, ["[DataSet-Info]"] + [f"{k}={v}" for k, v in info]]
    parts += [[f"[{name}]"] + [f"{k}={v}" for k, v in entries.items()] for name, entries in (sections or {}).items()]
    parts += channel_sections
    text = "\r\n\r\n".join("\r\n".join(lines) for lines in parts) + "\r\n"
    data = b"".join(np.asarray(b["raw"]).astype(b.get("dtype", "<i2")).tobytes() for b in ordered)
    path.write_bytes(text.encode("utf-8") + b"#!" + data)
    return path
