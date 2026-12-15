"""Claude Code Stop hook: no change to the program without its line in CHANGELOG.md (the author's wish, 2026-12-09).

When Claude is about to finish, this looks at the program's files (yispm/, main.py, requirements.txt, palettes/) that
changed since the last changelog entry and are newer than CHANGELOG.md: Claude is then asked to add the entry first
(the files listed, how to see what changed).  Once CHANGELOG.md is newer than every changed file, the change counts as
logged.

Shared by the authors through the repository (it runs on Windows and on macOS: it is started by .claude/settings.json
with ``py`` or ``python3``, uses only the standard library and paths built with pathlib).  Only one's own work in
progress counts: in a git working copy, the files with uncommitted changes (``git status``) — what was pulled from the
other author is committed, and was logged by them.  A copy of the program as it was at the last entry is kept in
.claude/changelog/baseline/ (on each computer, not in the repository) to tell changes already logged from new ones, and
to compare with for edits made by hand.

Prints a Stop hook decision (JSON) on stdout; never fails the session (any error: let Claude finish)."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHANGELOG = ROOT / "CHANGELOG.md"
STORE = ROOT / ".claude" / "changelog"
BASELINE = STORE / "baseline"
MANIFEST = STORE / "manifest.json"
FOLDERS = {"yispm": (".py", ".svg", ".ico", ".png"), "palettes": (".lut",)}
FILES = ("main.py", "requirements.txt")
SHOWN = 15  # files named in the request at most


def is_program_file(name: str) -> bool:
    """A path relative to the project (with /) that belongs to the program."""
    if name in FILES:
        return True
    parts = name.split("/")
    suffixes = FOLDERS.get(parts[0])
    return bool(suffixes) and len(parts) > 1 and "__pycache__" not in parts and name.lower().endswith(suffixes)


def program_files() -> dict[str, Path]:
    found = {name: ROOT / name for name in FILES if (ROOT / name).is_file()}
    for folder in FOLDERS:
        for path in (ROOT / folder).rglob("*"):
            name = path.relative_to(ROOT).as_posix()
            if path.is_file() and is_program_file(name):
                found[name] = path
    return found


def uncommitted() -> set[str] | None:
    """The program's files with uncommitted changes (modified, new, removed), or None outside a git working copy."""
    try:
        result = subprocess.run(["git", "-c", "core.quotepath=off", "status", "--porcelain=v1", "-z",
                                 "--untracked-files=all", "--", *FILES, *FOLDERS],
                                cwd=ROOT, capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    names, entries = set(), result.stdout.decode("utf-8", "replace").split("\0")
    k = 0
    while k < len(entries):
        entry = entries[k]
        k += 1
        if len(entry) < 4:
            continue
        status, name = entry[:2], entry[3:]
        if "R" in status or "C" in status:  # (renamed or copied: the old name follows)
            if k < len(entries) and is_program_file(entries[k]):
                names.add(entries[k])
            k += 1
        if is_program_file(name):
            names.add(name)
    return names


def digest(path: Path) -> str:
    return hashlib.sha1(path.read_bytes()).hexdigest()


def keep(files: dict[str, Path], names, manifest: dict[str, str]) -> None:
    """The copy of ``names`` brought up to date (removed files: removed from it too)."""
    for name in names:
        target = BASELINE / name
        if name in files:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(files[name], target)
            manifest[name] = digest(files[name])
        else:
            target.unlink(missing_ok=True)
            manifest.pop(name, None)
    STORE.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest, indent=0, sort_keys=True), encoding="utf-8")


def main() -> int:
    try:
        event = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        event = {}
    if event.get("stop_hook_active"):  # (asked once already in this turn: never a loop)
        return 0
    files = program_files()
    if not MANIFEST.is_file():  # (the first time: the program as it is now is the starting point)
        keep(files, files, {})
        return 0
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    changed = sorted(name for name in set(files) | set(manifest)
                     if name not in files or name not in manifest or digest(files[name]) != manifest[name])
    if not changed:
        return 0
    pending = uncommitted()
    if pending is not None:
        settled = [name for name in changed if name not in pending]  # (committed: pulled, or logged when committed)
        if settled:
            keep(files, settled, manifest)
        changed = [name for name in changed if name in pending]
        if not changed:
            return 0
    logged = CHANGELOG.stat().st_mtime if CHANGELOG.is_file() else 0.0
    newest = max((files[name].stat().st_mtime for name in changed if name in files), default=0.0)
    if any(name not in files for name in changed):  # (a file removed: since the copy was last brought up to date)
        newest = max(newest, MANIFEST.stat().st_mtime + 0.001)
    if logged >= newest:  # (the entry written after the last change: accepted, the copy follows)
        keep(files, changed, manifest)
        return 0
    listed = "\n".join(f"  - {name}{'  (removed)' if name not in files else '  (new)' if name not in manifest else ''}"
                       for name in changed[:SHOWN])
    more = f"\n  ... and {len(changed) - SHOWN} more" if len(changed) > SHOWN else ""
    reason = (
        "The program changed since the last CHANGELOG.md entry:\n" + listed + more + "\n"
        "Before finishing, add a short, precise line for each change users will notice under '## Unreleased' in "
        "CHANGELOG.md (Added / Changed / Fixed / Removed), as .claude/CLAUDE.md says.  For changes you did not make in "
        "this session (edits made by hand), compare each file with its copy in .claude/changelog/baseline/ (or see "
        "'git diff' of it) to see what changed.  If nothing deserves an entry (tests, comments, internal changes only), "
        "update the 'Last checked' line at the end of CHANGELOG.md instead.")
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # (a broken check must never keep Claude from finishing)
        sys.exit(0)
