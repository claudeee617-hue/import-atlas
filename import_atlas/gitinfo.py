"""Optional Git facts: change hotspots and commit/branch diffs.

Everything here is best effort. When Git is missing, or the folder is not a
repository, the functions return None / empty data and the map is still built.
"""

from __future__ import annotations

import io
import os
import subprocess
import tarfile
import tempfile


def _git(root: str, *args, text: bool = True, timeout: int = 90):
    # core.quotepath=false keeps non-ASCII file names as plain UTF-8
    cmd = ["git", "-c", "core.quotepath=false", "-C", root, *args]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.decode("utf-8", "replace") if text else proc.stdout


def is_repo(root: str) -> bool:
    out = _git(root, "rev-parse", "--is-inside-work-tree")
    return bool(out) and out.strip() == "true"


def rev_parse(root: str, ref: str):
    out = _git(root, "rev-parse", "--verify", "--quiet", ref + "^{commit}")
    return out.strip() if out else None


def short_ref(root: str, ref: str) -> str:
    out = _git(root, "rev-parse", "--short", "--verify", "--quiet", ref + "^{commit}")
    return out.strip() if out else ref


def hotspots(root: str, since: str | None = None, limit: int = 500) -> dict:
    """Count how many commits touched each file. Returns {path: commits}."""
    # --relative keeps names relative to `root`, even when it is a subfolder of a repo
    args = ["log", f"-n{max(1, limit)}", "--relative", "--name-only", "--pretty=format:"]
    if since:
        args.insert(1, f"--since={since}")
    out = _git(root, *args)
    if out is None:
        return {}
    counts: dict[str, int] = {}
    for line in out.splitlines():
        line = line.strip()
        if line:
            counts[line] = counts.get(line, 0) + 1
    return counts


def changed_paths(root: str, base: str, head: str = "HEAD"):
    """Return [(status, path)] for the diff base..head, or None."""
    out = _git(root, "diff", "--name-status", "--no-renames", "--relative", base, head)
    if out is None:
        return None
    rows = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            rows.append((parts[0][:1], parts[-1]))
    return rows


class ExtractedTree:
    """A commit (or branch) checked out into a temporary folder via `git archive`."""

    def __init__(self, path: str):
        self.path = path

    def close(self):
        import shutil
        shutil.rmtree(self.path, ignore_errors=True)

    def __enter__(self):
        return self.path

    def __exit__(self, *exc):
        self.close()
        return False


def extract_ref(root: str, ref: str, timeout: int = 120):
    """Write the tree of `ref` into a temporary folder, or return None."""
    commit = rev_parse(root, ref)
    if not commit:
        return None
    data = _git(root, "archive", "--format=tar", commit, text=False, timeout=timeout)
    if not data:
        return None
    folder = tempfile.mkdtemp(prefix="import-atlas-")
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
            members = []
            for member in tar.getmembers():
                # never allow paths to escape the folder
                target = os.path.normpath(os.path.join(folder, member.name))
                try:
                    if os.path.commonpath([folder, target]) != folder:
                        continue
                except ValueError:  # Windows: different drives
                    continue
                if not (member.isfile() or member.isdir()):
                    continue
                members.append(member)
            if hasattr(tarfile, "data_filter"):
                tar.extractall(folder, members=members, filter="data")
            else:  # pragma: no cover - Python 3.10 / 3.11
                tar.extractall(folder, members=members)
    except (tarfile.TarError, OSError):
        import shutil
        shutil.rmtree(folder, ignore_errors=True)
        return None
    return ExtractedTree(folder)
