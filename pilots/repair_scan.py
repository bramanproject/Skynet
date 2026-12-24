"""Inspect one trusted local Git change offline. Print suggestions, never apply them."""
from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from .repair_transfer import propose


def _git(root, *args, data=None):
    # No ref substitution, checkout, filter, hooks or on-demand object fetch.
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(["git", "--no-replace-objects", *args], input=data,
                            cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=30)
    if result.returncode:
        raise ValueError("Need both complete local Git snapshots")
    return result.stdout


def _index(root, revision):
    entries = _git(root, "ls-tree", "-rlz", revision, "--", "pilots", "skynet_runtime", "tests")
    files = {}
    total = 0
    for item in entries.split(b"\0"):
        if not item.endswith(b".py"):
            continue
        meta, raw = item.split(b"\t", 1)
        mode, kind, oid, length = meta.split()
        if mode not in (b"100644", b"100755") or kind != b"blob":
            raise ValueError("Expected ordinary Python files")
        total += int(length)
        if len(files) >= 1024 or total > 16_000_000:
            raise ValueError("Review a smaller project")
        files[raw.decode()] = oid
    return files


def _load(root, index):
    lines = b"".join(oid + b"\n" for oid in index.values())
    data = _git(root, "cat-file", "--batch", data=lines)
    result, offset = {}, 0
    for path, oid in index.items():
        eol = data.index(b"\n", offset)
        key, kind, length = data[offset:eol].split()
        start = eol + 1
        offset = start + int(length) + 1
        if key != oid or kind != b"blob" or data[offset-1:offset] != b"\n":
            raise ValueError("Incomplete source")
        result[path] = data[start:offset-1].decode()
    return result


def scan(root, revision, *, cancelled=lambda: False):
    """Find a single changed example, then discover targets and affected tests."""
    if (type(revision) is not str or not re.fullmatch("[0-9a-f]{40}", revision)
            or not (Path(root) / ".git").is_dir()):
        raise ValueError("Expected an isolated local repository and full SHA")
    if _git(root, "cat-file", "-t", revision) != b"commit\n":
        raise ValueError("Expected a commit")
    header = _git(root, "cat-file", "commit", revision).split(b"\n\n", 1)[0]
    parents = re.findall(rb"^parent ([a-f0-9]{40})$", header, re.M)
    if len(parents) != 1:
        raise ValueError("Need one parent for comparison")
    parent = parents[0].decode()
    old, new = _index(root, parent), _index(root, revision)
    changed = [p for p in old.keys() | new.keys()
               if p.startswith("pilots/") and old.get(p) != new.get(p)]
    if len(changed) != 1 or changed[0] not in old or changed[0] not in new:
        raise ValueError("Choose one edited pilot as a precedent")
    source, = changed
    previous = _load(root, {source: old[source]})[source]
    files = _load(root, new)
    items = propose(revision, source, previous, files, cancelled=cancelled)
    return dict(parent=parent, revision=revision, source=source, files=len(files),
                proposals=[asdict(item) for item in items])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -B -m pilots.repair_scan FULL_COMMIT_SHA")
    print(json.dumps(scan(Path.cwd(), sys.argv[1]), ensure_ascii=True, indent=2))
