# YiSPM — instructions for Claude Code

Shared through the repository by the authors, who each work on their own computer — on Windows and on macOS — and
share their changes through GitHub.  What every session must know is written here (the memory of one person's Claude
Code is not shared).

## The two documentation files

- `docs/DEVELOPER_GUIDE.md`: how the program works window by window and tool by tool, the supported files, the
  project structure, the design rules and how to extend it.  Read the parts about what you are changing before
  changing it (its *Design rules*, *Extending the program* and *Working together on Windows and macOS* always apply),
  and keep it up to date in the same change: a new or changed tool gets its description there, a new module its line
  in *Project structure*.
- `README.md`: GitHub's front page, for users: overview, screenshots (`docs/images/`), What's new, citation, how
  YiSPM was made.  Change it only for what users must see there (a release, a new kind of data or a major tool in the
  overview); the details go in the guide.  Its links are relative to the project root, the guide's to `docs/`.

## Changelog: every change to the program gets its line

`CHANGELOG.md` (project root, in the repository) records every change to the program, so that it can be announced at
the next release.  Both authors write in it.

- After changing the program (`yispm/`, `main.py`, `requirements.txt`, `palettes/`), add one line per change under
  `## Unreleased`, in its group: **Added** (new tools, windows, options, file formats), **Changed** (behaviour or look
  that differs), **Fixed** (bugs), **Removed**.
- Each line short and precise, written for the users of the program — what they will notice, where (the menu item or
  window, e.g. "*Process ▸ Flatten*: …"), not how the code does it.  Example:
  `- *Help ▸ Feedback and Bug Reports*: the error messages of files that failed to open are offered in the email.`
- Several edits to one feature in a session: one line, kept up to date — not one per edit.
- Nothing users would notice (tests, comments, internal clean-up): no line; update the `Last checked` comment at the
  end of the file instead.
- Both authors' lines are kept when their changes are merged (`.gitattributes`: `merge=union`): after a pull, check
  that the `Unreleased` section still reads well (each line in its group, no line twice).
- A Stop hook (`.claude/hooks/changelog_check.py`, set in `.claude/settings.json`; it runs on Windows with `py` and
  on macOS with `python3`) checks it: when program files with uncommitted changes changed after `CHANGELOG.md`, it
  lists them and asks for the entry before finishing.  What was pulled from the other author is committed: theirs,
  logged by them.  It keeps a copy of the program as it was at the last entry in `.claude/changelog/baseline/` (on each
  computer, not in the repository): compare with it, or see `git diff`, to describe changes made by hand.

## Working on Windows and on macOS

Every change must work on both systems (and on Linux): see the guide's *Working together on Windows and macOS*.

- Start from the latest version (pull), and commit each change with its tests, its `CHANGELOG.md` line and the
  guide's update.
- Paths with `pathlib`: no `\` or `/` written into paths, no drive letter, no folder of one computer (in the code, the
  tests or the settings).  What differs between the systems (keys, menus, fonts, dialogs, files) goes through
  `yispm/gui/portable.py`.
- Text files: always name the encoding (`encoding="utf-8"` for the program's own files; a format's own for instrument
  files) — the systems' defaults differ.
- Line endings: git stores text files with LF and checks them out with each system's own (`.gitattributes`); the
  palettes (`*.lut`) keep their CRLF byte for byte.
- File names that every system accepts: no `< > : " | ? *`, no final dot or space, no names that differ only by case
  (`tests/test_repository.py` checks them).
- Tests: they must pass on both systems — `py -m pytest tests` on Windows, `python3 -m pytest tests` on macOS (Qt
  off screen: `tests/conftest.py`); GitHub runs them on both at every push (`.github/workflows/tests.yml`, the Actions
  tab).  The full run is slow (half an hour): run the files of what changed first, the whole set before pushing.  A test
  that needs the example files of `Real file examples/` (on each author's computer, not in the repository) skips
  without them; a feature of one system only is tested on it alone (`skipUnless(sys.platform == "win32", ...)`).
- Building without Python (`build_exe.py` with `YiSPM.spec`; PyInstaller builds for its own system only): `YiSPM.exe`
  on Windows; `YiSPM.app` and its disk image in `dist/` on a Mac — and by GitHub for each release, Apple silicon and
  Intel (`.github/workflows/build-macos.yml`).  A change to the recipe or the script keeps both branches working (the
  guide's *Building the program without Python*; `tests/test_build_exe.py`).

## At a release (only when the author asks)

1. Move the `Unreleased` lines under a new heading `## x.y — YYYY-MM-DD` (empty groups left out), and leave an empty
   `Unreleased` section above it (its four groups, empty).
2. Update the version: `VERSION` in `yispm/__init__.py`; `version` and `date-released` in `CITATION.cff`; the version
   in the README's citation and BibTeX.
3. README `## What's new`: the new version first, with its most important lines (rewritten for users, at most about
   ten), older versions kept below.
4. Draft the GitHub release notes from the same lines (tag `vx.y`), for the author to paste: the author attaches
   `YiSPM.exe` (built on Windows); publishing the release makes GitHub build and attach the Mac disk images.
