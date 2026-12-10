# Third-party software used by YiSPM

YiSPM (Copyright © 2026 Haojie Guo; free and open-source software under the GNU General Public License, version 3
or later — see [LICENSE](../LICENSE)) runs on, and is distributed with or for use with, the open-source software
listed below. These components are **not part of YiSPM**: they
remain the property of their authors and are governed exclusively by their own licences, whose full texts are in
the [`licenses`](licenses) folder. YiSPM's licence does not restrict any right those licences grant.

YiSPM uses these components unmodified, as separate libraries loaded at run time.

| Component | Version used | Copyright | Licence | Licence text | Source |
|---|---|---|---|---|---|
| Python | 3.14 | © 2001 Python Software Foundation; all rights reserved | PSF License Agreement | `licenses/Python-LICENSE.txt` | https://www.python.org |
| Qt for Python: PySide6, Shiboken6 | 6.11 | © The Qt Company Ltd. and other contributors | GNU LGPL v3 (also GPL v2 / v3) | `licenses/LGPL-3.0.txt`, `licenses/GPL-3.0.txt` | https://code.qt.io/cgit/pyside/pyside-setup.git, https://download.qt.io/official_releases/QtForPython/ |
| Qt (modules QtCore, QtGui, QtWidgets, QtSvg, shipped inside PySide6) | 6.11 | © The Qt Company Ltd. and other contributors | GNU LGPL v3 | `licenses/LGPL-3.0.txt`, `licenses/GPL-3.0.txt` | https://download.qt.io/official_releases/qt/ |
| pyqtgraph | 0.14 | © 2012 University of North Carolina at Chapel Hill, Luke Campagnola, and the pyqtgraph contributors | MIT | `licenses/pyqtgraph-LICENSE.txt` | https://github.com/pyqtgraph/pyqtgraph |
| NumPy | 2.5 | © 2005–2025 NumPy Developers | BSD 3-Clause (with bundled components under 0BSD, MIT, Zlib, CC0) | `licenses/numpy-LICENSE.txt` | https://numpy.org |
| SciPy | 1.18 | © 2001–2002 Enthought, Inc.; 2003– SciPy Developers | BSD 3-Clause (with bundled components under their licences) | `licenses/scipy-LICENSE.txt` | https://scipy.org |
| Matplotlib | 3.11 | © 2002– John D. Hunter, Michael Droettboom and the Matplotlib Development Team | Matplotlib License (PSF-based, BSD-style) | `licenses/matplotlib-LICENSE.txt` | https://matplotlib.org |
| h5py | 3.16 | © 2008 Andrew Collette and contributors | BSD 3-Clause | `licenses/h5py-LICENSE.txt` | https://www.h5py.org |
| HDF5 library (shipped inside h5py) | 2.0 | © 2006– The HDF Group; © 1998–2006 the Board of Trustees of the University of Illinois | HDF5 licence (BSD-style) | `licenses/h5py-HDF5-LICENSE.txt` | https://www.hdfgroup.org |
| DejaVu and STIX fonts (shipped inside Matplotlib) | — | © Bitstream, Tavmjong Bah; © STIX Fonts project | Bitstream Vera / Arev font licences; SIL Open Font License | `licenses/matplotlib-font-DejaVu-LICENSE.txt`, `licenses/matplotlib-font-STIX-LICENSE.txt` | https://dejavu-fonts.github.io, https://www.stixfonts.org |
| Matplotlib's dependencies: contourpy, cycler, fontTools, kiwisolver, packaging, Pillow, pyparsing, python-dateutil, six | (as installed) | © their respective authors (see each licence text) | BSD 3-Clause, BSD, MIT, BSD, Apache 2.0 / BSD 2-Clause, MIT-CMU (HPND), MIT, Apache 2.0 / BSD, MIT | `licenses/<name>-LICENSE*.txt` | https://pypi.org |

h5py lets YiSPM open HDF5 files (the UDS data files `.uds`, `.apws`, `.scplot`); YiSPM's reader of their layout is its own
code.

## Notes

* **GNU LGPL v3 (Qt for Python and Qt).** YiSPM links dynamically to the unmodified PySide6, Shiboken6 and Qt
  libraries. You may replace them with other versions of those libraries, including versions you modified
  yourself; YiSPM's own source code is open (GNU GPL v3), so it may be studied, modified and debugged
  with such versions. The complete source code of these libraries is available from the links above (the version
  installed with YiSPM: see *Help ▸ About* or `pip show PySide6`); on request, the author of YiSPM will provide
  a copy of the source code of the exact versions distributed with it, for at least three years after the
  distribution.
* **Colour maps.** The colour maps viridis, magma, inferno, plasma and cividis come from Matplotlib (created by
  Stéfan van der Walt, Nathaniel Smith and Jamie Nuñez; CC0 / public domain). Colour maps named after ColorBrewer
  schemes (e.g. RdBu, RdYlBu, Spectral, YlGnBu, PuOr) are derived from ColorBrewer, © Cynthia Brewer, Mark Harrower
  and The Pennsylvania State University, licensed under the Apache License 2.0. pyqtgraph ships the CET colour maps
  of Peter Kovesi under CC BY 4.0 (`licenses/pyqtgraph-CET-colormaps-CC-BY.txt`).
* **File formats.** YiSPM reads the files of other programs and instruments with the author's own
  implementations, written from public descriptions of the formats and checked on example files; no code of other
  programs is included. The names of those programs, instruments and companies are trademarks of their owners and
  are used only to identify the formats; no affiliation with, or endorsement by, their owners is implied.
* **Scientific methods.** The analyses implemented (e.g. the Sader–Jarvis deconvolution, the Lawler–Fujita
  correction, the geometric phase analysis with adaptive references, the BCS / Dynes and Kondo line shapes) follow
  the published literature cited in the program and in its documentation; the implementations are the author's own.
