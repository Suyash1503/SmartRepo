"""
repository.py — Clones a GitHub repository locally and walks it to
collect all indexable source files.

Responsibilities:
  - Clone or update a repo with GitPython
  - Walk the file tree, skip noise dirs and binaries
  - Return a list of (path, content) pairs ready for chunking
"""

import logging
import shutil
from pathlib import Path
from typing import Generator
from urllib.parse import urlparse

import git

from config import settings

logger = logging.getLogger(__name__)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _repo_slug(repo_url: str) -> str:
    """
    Derive a safe directory name from a repo URL.
    https://github.com/user/my-repo.git  →  user__my-repo
    """
    parsed = urlparse(repo_url)
    path_parts = parsed.path.strip("/").replace(".git", "")
    return path_parts.replace("/", "__").replace("\\", "__")


def _should_index(path: Path) -> bool:
    """Return True if a file should be read and indexed."""
    # Skip known noisy directories anywhere in the path
    for part in path.parts:
        if part in settings.SKIP_DIRS:
            return False

    # Match by extension or exact filename (e.g. Dockerfile, Makefile)
    if path.suffix in settings.SUPPORTED_EXTENSIONS:
        return True
    if path.name in settings.SUPPORTED_EXTENSIONS:
        return True

    return False


def _read_file(path: Path) -> str | None:
    """
    Try to read a file as UTF-8 text.
    Returns None for binary or unreadable files.
    """
    try:
        return path.read_text(encoding="utf-8", errors="strict")
    except (UnicodeDecodeError, PermissionError, OSError):
        return None


# ─── Public API ───────────────────────────────────────────────────────────────

def clone_or_update(repo_url: str) -> Path:
    """
    Clone the repository to a local directory, or pull the latest
    changes if it has already been cloned.

    Returns the Path to the local clone root.
    Raises git.GitCommandError on clone/fetch failure.
    """
    slug = _repo_slug(repo_url)
    clone_path = settings.CLONE_DIR / slug

    if clone_path.exists():
        logger.info("Repository already cloned at %s — pulling latest.", clone_path)
        try:
            repo = git.Repo(clone_path)
            origin = repo.remotes.origin
            origin.pull()
            logger.info("Pull complete.")
        except git.GitCommandError as exc:
            logger.warning("Pull failed (%s). Re-cloning from scratch.", exc)
            shutil.rmtree(clone_path, ignore_errors=True)
            git.Repo.clone_from(repo_url, clone_path, depth=1)
    else:
        logger.info("Cloning %s → %s", repo_url, clone_path)
        git.Repo.clone_from(repo_url, clone_path, depth=1)
        logger.info("Clone complete.")

    return clone_path


def iter_source_files(clone_path: Path) -> Generator[tuple[Path, str], None, None]:
    """
    Yield (absolute_path, file_content) for every indexable file
    under clone_path.
    """
    for file_path in clone_path.rglob("*"):
        if not file_path.is_file():
            continue
        if not _should_index(file_path):
            continue
        content = _read_file(file_path)
        if content and content.strip():
            yield file_path, content


def collect_files(clone_path: Path) -> list[dict]:
    """
    Return a list of dicts:
        {"path": str, "content": str}
    one per indexable file. Relative paths are stored for readability.
    """
    files = []
    for abs_path, content in iter_source_files(clone_path):
        rel_path = abs_path.relative_to(clone_path)
        files.append({"path": str(rel_path), "content": content})
        logger.debug("Collected: %s (%d chars)", rel_path, len(content))

    logger.info("Collected %d indexable files from %s", len(files), clone_path)
    return files
