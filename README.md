# YiSPM

**YiSPM** is a user-friendly software package for scanning probe microscopy (SPM) data analysis and processing,
written in Python (tested with Python 3.14) and inspired by the world-renowned [WSxM software](https://wsxm.eu/).
If YiSPM contributes to your published research, please cite this software (Haojie Guo, *YiSPM: A software for SPM
data analysis and processing*, version 1.1 (2026), DOI:
[10.5281/zenodo.24692245](https://doi.org/10.5281/zenodo.24692245)) and the WSxM software (I. Horcas *et al.*,
*Rev. Sci. Instrum.* **78**, 013705 (2007), DOI: [10.1063/1.2432410](https://doi.org/10.1063/1.2432410)).

Suggestions, questions and bug reports are very welcome and help to make the software even better: please send them
to [haojie.h.guo@jyu.fi](mailto:haojie.h.guo@jyu.fi) — every message is read.  In the program, *Help ▸ Feedback and
Bug Reports* prepares the email for you (with the version and the details of your computer), or open an
[issue on GitHub](https://github.com/Haojie95SPM/YiSPM/issues).  YiSPM is constantly updated with new features, and
the latest version is available from the GitHub repository
[https://github.com/Haojie95SPM/YiSPM](https://github.com/Haojie95SPM/YiSPM).

Ready-to-use versions of YiSPM that run without installing a Python interpreter are also provided:

* **Windows**: the executable file `YiSPM.exe`, which can be downloaded from Zenodo at the DOI link
  [https://doi.org/10.5281/zenodo.24692245](https://doi.org/10.5281/zenodo.24692245).
* **macOS**: the application `YiSPM.app`, in the disk images attached to each
  [release on GitHub](https://github.com/Haojie95SPM/YiSPM/releases) — `…-macOS-arm64.dmg` for Macs with Apple
  silicon (M1 and later), `…-macOS-x86_64.dmg` for Intel Macs.  Open the disk image and drag YiSPM into Applications.
  If macOS says that it could not verify the application, open *System Settings ▸ Privacy & Security* and click
  *Open Anyway* (needed once).

## What's new

* **Version 1.1** (15 December 2026):
  * **vdW heterostructure edges** (*Advanced process ▸ Miscellaneous*): the AFM images of a van der Waals stack are
    placed automatically on its optical picture — the picture's calibration found from the AFM frames' true sizes —,
    the edges of each material outlined, styled (colour, width, solid or dashed...) and adjusted by hand, and opened
    with a legend as a window of the workspace.
  * **New file formats**: AFMWorkshop force curves, force maps and text images; Omicron flat files (Vernissage);
    Omicron MATRIX grid spectroscopy; Nanosurf Studio `.nhf`; Asylum Research force maps (`.ardf`); Nanosurf `.ezd`
    files read like `.nid`.
  * **Grid Workspace** (*View*): the open windows arranged in a grid of panels, edited by dragging, with *Show only
    the data plots* to compare the data themselves.
  * **Centred Zoom** and **Polygon Zoom** (*Process*): an area typed or dragged around a centre (*Keep square* if
    wanted), or the inside of a circle, an ellipse, a polygon or a star, opened in a new window.
  * **Snap lattice** in the 2D FFT filter: the lattice of the Bragg peaks chosen, drawn over the image with the rows
    of atoms of each peak.
  * **Dark graphs and maps** with the dark theme (their copies stay white), their colours chosen in *View ▸ Theme ▸
    Graph Colours*, and a *Background* colour for maps.
  * *Data browser ▸ Find* marks where the selected files were measured; *Localize Acquisition* follows the spectrum
    cut of a line spectroscopy.
  * *Measure Data* gives the most wanted values first; *Synthetic image* and *Color palette generator* moved to
    *Advanced process ▸ Miscellaneous*.
  * **YiSPM for macOS**: a ready-to-use application for Macs with Apple silicon or Intel, attached to the release.
* **Version 1.0** (10 December 2026): first public release.

## Overview

YiSPM is a desktop application for reading, visualising, processing and analysing data from scanning probe
microscopes: scanning tunnelling microscopy and spectroscopy (STM, STS), atomic force microscopy (AFM) in contact and
dynamic modes, non-contact AFM (ncAFM) with frequency-shift detection, and Kelvin probe force microscopy (KPFM).  It
brings the data of different instruments into one consistent, vendor-independent data model, with physical units and
the full acquisition metadata, so that the same tools apply to every file whatever the instrument that recorded it.

![The YiSPM workspace: a data browser with previews of a folder, a topography image, a 3D view, spectra and a grid
spectroscopy](docs/images/yispm-workspace.png)
*The workspace: a data browser with previews of a whole folder, an atomic-resolution image, a 3D view, dI/dV spectra
and a grid spectroscopy (map at any bias with the spectrum of the point chosen).*

**Data formats.**  YiSPM reads the native file formats of the most widespread SPM control and analysis software:
WSxM, Nanonis, Createc, Anfatec, Omicron (SCALA, MATRIX and flat files), RHK (SM4), Bruker (NanoScope), Park Systems,
Nanosurf, JPK, Asylum Research and AFMWorkshop, together with less common formats, generic text columns, NumPy and
MATLAB arrays and ordinary pictures.  Files of unknown layout can be opened by describing their structure (*Heuristic Open*).  The supported data
include images (topography, tunnelling current, dI/dV maps, amplitude, phase, frequency shift…), single spectra
(I(V), dI/dV(V), Z(V), I(z), frequency shift versus bias and versus distance, force–distance curves), grid and line
spectroscopy (CITS) and image series (movies).

**Browsing and visualisation.**  A data browser shows fast previews of whole folders (optionally levelled, cached on
disk and prepared in the background) and marks where spectra were acquired on the images.  Data windows provide 2D and
3D views, colour palettes, colour scales, scale bars, annotations and text labels, with publication-ready export to
raster and vector formats (PNG, TIFF, JPEG, SVG, PDF, EMF), copying of vector graphics and data to other programs,
batch export, video export of image series and grid maps, and sessions that save and restore the complete workspace.

**Image processing and analysis.**  Background subtraction (global and local planes, polynomial surfaces), line
levelling (simple and robust flattening, and *Flatten plus*, adapted from Gimeno *et al.*, *Bioinformatics* **31**,
2918 (2015)), equalisation, smoothing, derivative, nonlinear and convolution filters, Fourier filtering, removal of
scars, spots and line jumps, masks, zooms, line profiles, rotation, symmetrisation, merging, recalibration and drift
and distortion correction.  Quantitative analysis includes roughness, height histograms, correlation, grains and
islands, terraces and step heights, curvature, lattice determination and peak finding.

![Image processing in YiSPM: a line profile, the 2D FFT filter, the Fourier transform and the filtered image](docs/images/yispm-image-processing.png)
*Image processing: a line profile across an image, the 2D FFT filter (the charge-density-wave spots kept), the
Fourier transform and the filtered image, each in its own window.*

**Spectroscopy.**  Curves can be smoothed, differentiated, normalised, averaged, offset-corrected and calibrated
(lock-in), and fitted with linear, polynomial, nonlinear and user-defined models, superconducting-gap and Kondo-resonance
models and peak/baseline models.  Grid and line spectroscopy are explored as maps at any sweep value together with
the spectrum of any point, cuts and waterfalls, and analysed with spectral, feature, ratio and gap maps, radial averages
and fits of every spectrum of a grid.

![Spectroscopy in YiSPM: a dI/dV grid with its Fourier transform, and a superconducting-gap fit](docs/images/yispm-spectroscopy.png)
*Spectroscopy: a dI/dV grid with the spectrum of a point and the Fourier transform of its map (quasiparticle
interference), and a superconducting-gap fit (Dynes model) with its parameters, errors and residuals.*

**Advanced analysis.**  Gate-dependent STS and imaging, quasiparticle interference (QPI) analysis of dI/dV maps,
Lawler–Fujita drift correction, geometric phase analysis (GPA), three-dimensional iso-surfaces of grids, conversion of
ncAFM frequency-shift curves into tip–sample forces (Sader–Jarvis and related deconvolution methods), KPFM analysis of
frequency shift versus bias parabolas, tools for magnetic force microscopy and nanomechanical force curves, the edges of
the 2D materials of van der Waals heterostructures drawn on their optical picture from AFM images, and synthetic images
(atomic lattices with domain walls and periodic modulations, plane waves, steps, islands) whose answer is known, to test
the tools on.

**Workflow and documentation.**  Processing steps are recorded in a history that can be undone, re-applied and saved
with the data; data books hold numbers in columns on sheets — typed, pasted from a spreadsheet, imported from text
files or computed by column formulas, with their statistics — and plot them as curves with error bars for every curve
tool, with two Y axes, as waterfalls, in panels or as histograms; repetitive tasks can be automated with routines (a
programming interface); and a built-in user manual
explains every tool — how to use it and how it works, with its formulas — in English, Spanish and Simplified Chinese.
The interface is available in English, Spanish, Simplified Chinese, French, German, Finnish, Hindi, Brazilian
Portuguese, Japanese, Korean, Czech, Italian, Russian, Polish, Arabic, Kazakh, Telugu, Vietnamese, Dutch, Ukrainian,
Greek, Thai, Romanian, Swedish and Hungarian, and offers light, dark, scheduled and fully customisable colour themes.

![YiSPM with the dark theme: a line spectroscopy, the routine editor and the built-in user manual](docs/images/yispm-dark-theme-manual.png)
*The dark theme: a line spectroscopy (standing waves near a step edge), the routine editor of the programming
interface and the built-in user manual.*

*The data in these pictures are synthetic (made with YiSPM's own synthetic images and simple models), not
measurements.*

YiSPM is free and open-source software, released under the GNU General Public License, version 3 or later.

## Detailed documentation

**YiSPM** — a software for SPM data analysis and processing — is a
Python GUI program to read, display and analyse
scanning probe microscopy (SPM) data — scanning tunnelling microscopy and spectroscopy (STM, STS) and
atomic force microscopy (AFM) — from
**WSxM**, **Nanonis**, **Createc STMAFM**, **Park Systems**, **Bruker**, **Nanosurf**, **Omicron** (SCALA,
MATRIX and flat files), **RHK** (SM4), **JPK**, **Asylum Research**, **AFMWorkshop** and **Anfatec** (SXM software).
The interface: a
main window with a workspace, a *Data Browser* to pick files, and one window
per loaded dataset.

**Author:** Haojie Guo (University of Jyväskylä) — haojie.h.guo@jyu.fi
Copyright © 2026 Haojie Guo.  YiSPM is **free and open-source software**, licensed under the
[GNU General Public License, version 3 or later](LICENSE): it may be used for any purpose, studied, modified
and shared; copies and modified versions that are distributed must stay under the same licence, with their source
code and with the author's copyright notices intact.  It is provided "as is", without warranty of any kind and
without liability of the author.  **If YiSPM contributes to work that you publish, please cite it** — see
[Citing YiSPM](#citing-yispm).  The open-source software it uses is listed in
[THIRD_PARTY_NOTICES.md](docs/THIRD_PARTY_NOTICES.md) (their licence texts in [licenses/](docs/licenses)); both are shown in
the program under *Help ▸ License and Third-Party Notices*.  The authorship, licence and citation texts are defined
once in `yispm/__init__.py` (shown in Help ▸ About), and every source file starts with the copyright notice and
its SPDX licence identifier (`GPL-3.0-or-later`).

The complete documentation — how to run the program from its source code on Windows, macOS and Linux, every
window and tool, the supported files and how the code is organised — is in
[docs/DEVELOPER_GUIDE.md](docs/DEVELOPER_GUIDE.md); the built-in user manual (*Help ▸ User manual*, F1) explains
every tool too.

## Citing YiSPM

If YiSPM contributes to your published research — an article, a thesis, a report, a presentation — please
acknowledge it by citing the software, with the version you used (*Help ▸ About*):

> Haojie Guo, *YiSPM: A software for SPM data analysis and processing*, version 1.1 (2026),
> DOI: [10.5281/zenodo.24692245](https://doi.org/10.5281/zenodo.24692245).

YiSPM is inspired by the world-renowned WSxM software (https://wsxm.eu/): please also cite it:

> I. Horcas, R. Fernández, J. M. Gómez-Rodríguez, J. Colchero, J. Gómez-Herrero and A. M. Baró,
> *Rev. Sci. Instrum.* **78**, 013705 (2007), DOI: [10.1063/1.2432410](https://doi.org/10.1063/1.2432410).

BibTeX:

```bibtex
@software{guo_yispm,
  author  = {Guo, Haojie},
  title   = {{YiSPM}: A software for {SPM} data analysis and processing},
  year    = {2026},
  version = {1.1},
  doi     = {10.5281/zenodo.24692245},
  url     = {https://github.com/Haojie95SPM/YiSPM},
  license = {GPL-3.0-or-later}
}

@article{horcas_wsxm_2007,
  author  = {Horcas, I. and Fern{\'a}ndez, R. and G{\'o}mez-Rodr{\'i}guez, J. M. and Colchero, J. and
             G{\'o}mez-Herrero, J. and Bar{\'o}, A. M.},
  title   = {{WSXM}: A software for scanning probe microscopy and a tool for nanotechnology},
  journal = {Review of Scientific Instruments},
  volume  = {78},
  pages   = {013705},
  year    = {2007},
  doi     = {10.1063/1.2432410}
}
```

The citation metadata are also in [CITATION.cff](CITATION.cff) (GitHub's *Cite this repository* button, also read
by Zenodo); the repository address and the DOI are defined once for the program in `yispm/__init__.py`
(`REPOSITORY_URL`, `DOI`).  The program shows the citation request in its welcome window (each start: *I accept* opens
the program, *I decline* closes it), as a watermark at the bottom left of the workspace (black or white, whichever
stands out from the workspace's colour or picture), in *Help ▸ About* and in the user manual.  A citation lets other
researchers find the program and supports its development.

## How YiSPM was made

The source code of YiSPM was written with **Claude Code**, the AI coding assistant of Anthropic (model **Claude
Opus 5.5**), under the direction of the author.  The ideas, the design and the logic of the software — what it
does, the scientific methods it implements and how it works — are the author's own.  The same statement is shown
in the program (*Help ▸ About* and the user manual).
