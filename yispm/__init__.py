# YiSPM — Copyright © 2026 Haojie Guo. Licensed under the GNU GPL v3 or later: see the LICENSE file.
# SPDX-License-Identifier: GPL-3.0-or-later
"""YiSPM: an analyzer of STM, STS and AFM data.

Package layout
--------------
core/   Data model (images, spectra, grids) and unit helpers. No GUI code.
io/     File readers of the supported formats, plus a reader registry.
gui/    The Qt (PySide6) user interface.

Quick use without the GUI::

    from yispm.io import load_file
    datasets = load_file("path/to/file.sxm")
"""

# The version: two numbers, x.y (changed only when the author decides), e.g. "1.0".
VERSION = "1.0"
__version__ = VERSION
APP_NAME = "YiSPM"
# after the name and version in the main window's title
APP_TAGLINE = "A software for SPM data analysis and processing"

# Authorship, copyright, licence and citation: shown in the welcome window, Help ▸ About and the user manual; the full
# terms are in the LICENSE file (the GNU GPL v3, verbatim); the citation request in docs/README.md and CITATION.cff.
# Help ▸ About shows
# the program's "Appropriate Legal Notices" (GPL §0, §5 d: copyright, no warranty, the licence and where to read it),
# which modified versions must keep showing.
AUTHOR = "Haojie Guo"
AUTHOR_AFFILIATION = "University of Jyväskylä"
AUTHOR_EMAIL = "haojie.h.guo@jyu.fi"
YEAR = "2026"  # of the copyright notices and the citation
COPYRIGHT = f"Copyright © {YEAR} {AUTHOR}"
LICENSE_NAME = "GNU General Public License, version 3 or later"
LICENSE_SPDX = "GPL-3.0-or-later"
LICENSE_URL = "https://www.gnu.org/licenses/gpl-3.0.html"
LICENSE_TERMS = (  # what the licence allows and asks, in short (Help ▸ About: after the licence's name)
    "You may use the program for any purpose, study it, modify it and share it, modified or not. If you distribute "
    "it, or a modified version of it, you must do so under the same licence (version 3 or any later version), make "
    "its source code available, keep its copyright and licence notices intact — including those shown here — and "
    "mark modified versions as changed. It is provided \"as is\", without warranty of any kind; to the extent "
    "permitted by law, the author is not liable for any damages arising from its use."
)
LICENSE_NOTICE = f"{APP_NAME} is open-source software, licensed under the {LICENSE_NAME}. {LICENSE_TERMS}"
# The public repository of the source code and the DOI of the release (Zenodo).  The same values are in CITATION.cff
# and docs/README.md: change them there too.
REPOSITORY_URL = "https://github.com/Haojie95SPM/YiSPM"
DOI = "10.5281/zenodo.24692245"
DOI_URL = f"https://doi.org/{DOI}"
CITATION = f"{AUTHOR}, {APP_NAME}: {APP_TAGLINE}, version {__version__} ({YEAR}), DOI: {DOI}."
# YiSPM is inspired by the WSxM software (user's wish: said in the welcome window, the workspace's watermark, Help ▸
# About, the user manual and docs/README.md, with the request to cite WSxM's article too).
WSXM_URL = "https://wsxm.eu/"
WSXM_CITATION = ("I. Horcas, R. Fernández, J. M. Gómez-Rodríguez, J. Colchero, J. Gómez-Herrero and A. M. Baró, "
                 "Rev. Sci. Instrum. 78, 013705 (2007)")
WSXM_DOI = "10.1063/1.2432410"
INSPIRATION = f"{APP_NAME} is inspired by the world-renowned WSxM software ({WSXM_URL})."
CITATION_REQUEST = (
    f"If {APP_NAME} contributes to your published research, please cite the software: {CITATION} "
    f"Please also cite the WSxM software: {WSXM_CITATION}."
)
# The watermark at the bottom left of the workspace (user's wish: always there, in a colour that stands out from the
# workspace's background): the citation request on two lines
WATERMARK = (f"If {APP_NAME} contributes to your published research, please cite the software: {CITATION}\n"
             f"Please also cite the WSxM software: {WSXM_CITATION}.")
# How the program was made, stated openly (the author's wish): Help ▸ About, the user manual (Reference ▸ Licence,
# citation, version and contact), docs/README.md and main.py.
AI_ACKNOWLEDGEMENT = (
    f"The source code of {APP_NAME} was written with Claude Code, the AI coding assistant of Anthropic (model Claude "
    "Opus 5.5), under the direction of the author. The ideas, the design and the logic of the software — what it "
    "does, the scientific methods it implements and how it works — are the author's own."
)
# Names of other programs, instruments and companies identify the file formats read (Help ▸ Supported File Formats,
# docs/THIRD_PARTY_NOTICES.md).
TRADEMARK_NOTICE = (
    "The names of software, instruments and companies in this list are trademarks of their respective owners, used "
    "only to identify the file formats; the formats are read by this program's own code, and no affiliation with, "
    "or endorsement by, their owners is implied."
)
# The files with the full terms, next to the program or in its "docs" folder (Help ▸ License and Third-Party
# Notices): LICENSE at the top, THIRD_PARTY_NOTICES.md in docs/ (with the licence texts in docs/licenses/).
LICENSE_FILES = ("LICENSE", "THIRD_PARTY_NOTICES.md")
__author__ = f"{AUTHOR} ({AUTHOR_AFFILIATION}) <{AUTHOR_EMAIL}>"
__copyright__ = COPYRIGHT
__license__ = LICENSE_SPDX
