"""Local, bounded SQLite snapshots. No automatic overwrite or offsite transfer."""
import os
import re
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path
from datetime import datetime, timezone

MAX_SNAPSHOT_BYTES = 32 * 1024 * 1024
MIN_FREE_BYTES = 32 * 1024 * 1024
DAILY_NAME = re.compile(r"skynet-\d{4}-\d{2}-\d{2}\.sqlite3")
PRE_NAME = re.compile(r"skynet-pre-v\d+-\d{4}-\d{2}-\d{2}T\d{6}Z\.sqlite3")


def verify_database(db):
    if [r[0] for r in db.execute("PRAGMA integrity_check")] != ["ok"]:
        raise RuntimeError("SQLite integrity check failed")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise RuntimeError("SQLite foreign key check failed")


def _readonly(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)


def _copy_verified(source, target):
    target = Path(target)
    if target.exists() or target.is_symlink():
        raise FileExistsError("Snapshot destination already exists")
    size = source.execute("PRAGMA page_count").fetchone()[0] * source.execute("PRAGMA page_size").fetchone()[0]
    if size > MAX_SNAPSHOT_BYTES or shutil.disk_usage(target.parent).free < size + MIN_FREE_BYTES:
        raise RuntimeError("Snapshot exceeds local storage safety limit")
    fd, name = tempfile.mkstemp(prefix=".skynet-snapshot-", dir=target.parent)
    os.close(fd)
    temp = Path(name)
    deadline = time.monotonic() + 20
    def progress(status, remaining, total):
        if time.monotonic() > deadline:
            raise TimeoutError("SQLite snapshot deadline exceeded")
        if total * source_page_size > MAX_SNAPSHOT_BYTES:
            raise RuntimeError("SQLite snapshot grew beyond safety limit")
    source_page_size = source.execute("PRAGMA page_size").fetchone()[0]
    try:
        with sqlite3.connect(temp, timeout=5) as dest:
            source.backup(dest, pages=128, progress=progress, sleep=0.05)
            dest.execute("PRAGMA journal_mode=DELETE")
            verify_database(dest)
        # sqlite connection context manager does not close; close before publishing.
        dest.close()
        with temp.open("rb") as f:
            os.fsync(f.fileno())
        os.link(temp, target)  # exclusive publication, never overwrite
        directory_fd = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        return target
    finally:
        if 'dest' in locals():
            dest.close()
        for suffix in ("", "-wal", "-shm", "-journal"):
            Path(str(temp) + suffix).unlink(missing_ok=True)


def snapshot(source, db_path, *, pre_migration=False, now=None):
    """Called under the Store lock, outside a write transaction."""
    now = now or datetime.now(timezone.utc)
    root = Path(db_path).parent / "backups"
    if root.is_symlink():
        raise RuntimeError("Refusing symlink backup directory")
    root.mkdir(mode=0o700, exist_ok=True)
    if not root.is_dir():
        raise RuntimeError("Backup destination is not a directory")
    os.chmod(root, 0o700)
    name = (f"skynet-pre-v{int(pre_migration)}-" + now.strftime("%Y-%m-%dT%H%M%SZ") if pre_migration
            else "skynet-" + now.strftime("%Y-%m-%d")) + ".sqlite3"
    target = root / name
    if target.is_symlink():
        raise RuntimeError("Refusing symlink snapshot")
    if target.exists():
        if pre_migration:
            raise FileExistsError("Pre-migration snapshot already exists")
        db = _readonly(target)
        try:
            verify_database(db)
        finally:
            db.close()
        return target
    # Prune only known regular snapshot files. Keep latest two daily + new,
    # and retain the latest pre-migration copy; never prune before successful copy.
    result = _copy_verified(source, target)
    for pattern, keep in ((DAILY_NAME, 3), (PRE_NAME, 1)):
        candidates = sorted((p for p in root.iterdir() if pattern.fullmatch(p.name)
                             and p.is_file() and not p.is_symlink()), reverse=True)
        for old in candidates[keep:]:
            old.unlink()
    return result


def restore_to_new_file(snapshot_path, destination):
    """Offline recovery drill: never replaces an existing database."""
    snapshot_path, destination = Path(snapshot_path), Path(destination)
    if snapshot_path.is_symlink() or not snapshot_path.is_file():
        raise ValueError("Snapshot must be a regular file")
    if any(Path(str(destination)+suffix).exists() or Path(str(destination)+suffix).is_symlink()
           for suffix in ("", "-wal", "-shm", "-journal")):
        raise FileExistsError("Restore destination or sidecar exists")
    db = _readonly(snapshot_path)
    try:
        verify_database(db)
        return _copy_verified(db, destination)
    finally:
        db.close()
