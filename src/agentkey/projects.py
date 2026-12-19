"""Recognize explicit local folders and Git's reciprocal linked-worktree records."""
import os
from pathlib import Path
import stat

from . import Problem


def _plain(path):
    return not (path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _identity(path):
    value = path.stat()
    return [value.st_dev, value.st_ino]


def registration(directory):
    path = Path(directory).resolve(strict=True)
    if not path.is_dir() or path == path.parent or path.drive.startswith("\\"):
        raise Problem("Choose a local project directory below the drive root.")
    repo = path / ".git"
    if repo.exists() and (not repo.is_dir() or not _plain(repo)):
        raise Problem("Register the primary Git checkout for linked worktrees.")
    return {"root": str(path), "identity": _identity(path),
            "repository": _identity(repo) if repo.is_dir() else None, "profiles": {}}


def _read(path):
    if not _plain(path) or not path.is_file() or path.stat().st_size > 8192:
        raise ValueError
    return path.read_text(encoding="utf-8").strip()


def _pointer(origin, text):
    # Compare lexical paths before attempting to access anything they might target.
    return Path(os.path.abspath(origin / text))


def _linked(folder, common):
    marker = folder / ".git"
    if not marker.is_file() or not _plain(marker):
        return False
    prefix, sep, location = _read(marker).partition(": ")
    if not sep or prefix != "gitdir":
        return False
    node = _pointer(folder, location)
    if node.parent != common / "worktrees" or not _plain(node.parent) or not _plain(node):
        return False
    return (_pointer(node, _read(node / "commondir")) == common
            and _pointer(node, _read(node / "gitdir")) == marker)


def _matches(project, here):
    root = Path(project["root"])
    if not _plain(root) or root.resolve(strict=True) != root or _identity(root) != project["identity"]:
        return False
    common = root / ".git"
    if project["repository"] is not None:
        if not _plain(common) or _identity(common) != project["repository"]:
            return False
    for parent in (here, *here.parents):
        if parent == root:
            return True
        # Never cross an unregistered nested repository to reach an outer approval.
        if (parent / ".git").exists():
            return project["repository"] is not None and _linked(parent, common)
    return False


def identify(projects):
    here = Path.cwd().resolve(strict=True)
    matches = []
    for code, project in projects.items():
        try:
            if _matches(project, here):
                matches.append(code)
        except (OSError, ValueError, RuntimeError):
            continue
    if len(matches) != 1:
        raise Problem("No unique approved project here. Check the folder in agentkey gui.")
    return matches[0]
