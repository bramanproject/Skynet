"""Private offline project files for a trusted Linux controller.

The controller authenticates actors, supplies a fresh grant snapshot on policy
changes and provisions a dedicated absolute root and one 0700 directory per
project. Only this service account may manage the tree. Requires a local,
case-sensitive filesystem with O_TMPFILE and /proc/self/fd. No user code,
untrusted mounts or hostile processes under that account are in scope.
"""
from concurrent.futures import CancelledError
from contextlib import contextmanager
import os
from pathlib import Path
import re
import stat
from threading import Event, Lock


MAX_BYTES = 4 * 1024 * 1024
_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,126}")


def _valid_id(value):
    return type(value) is str and _ID.fullmatch(value)


def _private(fd, mode):
    info = os.fstat(fd)
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != mode:
        raise PermissionError("Private service-owned storage required")
    return info


@contextmanager
def _directory(root, project):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for part in root.parts[1:]:
            parent, fd = fd, os.open(part, flags, dir_fd=fd)
            os.close(parent)
        root_info = _private(fd, 0o700)
        parent, fd = fd, os.open(project, flags, dir_fd=fd)
        os.close(parent)
        if _private(fd, 0o700).st_dev != root_info.st_dev:
            raise PermissionError("Project on another filesystem")
        yield fd
    finally:
        os.close(fd)


def _read(folder, name):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY
    with os.fdopen(os.open(name, flags, dir_fd=folder), "rb") as stream:
        info = _private(stream.fileno(), 0o600)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_dev != os.fstat(folder).st_dev):
            raise PermissionError("Single private regular file required")
        data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES or len(data) != info.st_size:
            raise ValueError("Oversize or changed project file")
        return data


class ProjectFiles:
    """One policy generation in a single trusted process.

    Grants map (actor, project) to allowed actions. Construct once at startup,
    then rotate through replace_grants. Independently constructed stores and
    other processes do not share revocations.
    """

    def __init__(self, root, grants):
        self._root = Path(root)
        if not self._root.is_absolute() or ".." in self._root.parts or not self._root.name:
            raise ValueError("Dedicated absolute root required")
        self._gate = Lock()
        self._retired = Event()
        self._grants = {}
        for key, actions in grants.items():
            if (type(key) is not tuple or len(key) != 2 or not all(map(_valid_id, key))
                    or type(actions) not in (set, frozenset)
                    or not actions <= {"read", "create"}):
                raise ValueError("Invalid project grant")
            self._grants[key] = frozenset(actions)

    def _current(self):
        if self._retired.is_set():
            raise PermissionError("Retired project grants")

    def replace_grants(self, grants):
        """Controller only. Retire this handle and return its sole successor.

        An invalid replacement leaves the current policy intact. Pass {} to
        revoke everything. Returning identical rights never revives old jobs.
        """
        self._current()
        successor = ProjectFiles(self._root, grants)
        with self._gate:
            self._current()
            self._retired.set()
            return successor

    def _authorize(self, actor, project, name, action):
        self._current()
        if (not _valid_id(actor) or not _valid_id(project)
                or action not in self._grants.get((actor, project), ())):
            raise PermissionError("No project grant")
        if type(name) is not str or not _NAME.fullmatch(name):
            raise ValueError("Expected one file name")

    @contextmanager
    def hold_read(self, actor, project, name):
        """Pin a read grant for a short trusted commit after verifying the bytes.

        This checks policy only. Do not call back into the store, start other
        jobs or wait on user decisions while holding this non-reentrant lock.
        """
        with self._gate:
            self._authorize(actor, project, name, "read")
            yield

    def read(self, actor, project, name):
        self._authorize(actor, project, name, "read")
        with _directory(self._root, project) as folder:
            data = _read(folder, name)
        with self.hold_read(actor, project, name):
            return data

    def create(self, actor, project, name, data, *, cancelled=lambda: False):
        """Return True on publication, False on an exact authorized retry.

        Publication is the commit point. On an uncertain result, retry with
        the same bytes and read access. Create-only actors always get a
        conflict on an existing name, so they cannot test guessed contents.
        """
        self._authorize(actor, project, name, "create")
        if type(data) is not bytes or len(data) > MAX_BYTES:
            raise ValueError("Bounded bytes required")
        if cancelled() is not False:
            raise CancelledError()
        self._current()
        with _directory(self._root, project) as folder:
            # An unnamed inode disappears on failure, cancellation or process
            # exit. linkat publishes it in one step without replacing a winner.
            fd = os.open(".", os.O_RDWR | os.O_TMPFILE, 0o600, dir_fd=folder)
            with os.fdopen(fd, "w+b") as tmp:
                _private(fd, 0o600)
                tmp.write(data)
                tmp.flush()
                os.fsync(fd)
                tmp.seek(0)
                if tmp.read(MAX_BYTES + 1) != data:
                    raise OSError("Project file verification failed")
                if cancelled() is not False:
                    raise CancelledError()
                # Rotation and publication have a single order. Neither the
                # cancellation probe nor slow preparation runs under the gate.
                with self._gate:
                    self._current()
                    try:
                        os.link(f"/proc/self/fd/{fd}", name, dst_dir_fd=folder,
                                follow_symlinks=True)
                    except FileExistsError:
                        if "read" not in self._grants[actor, project] or _read(folder, name) != data:
                            raise
                        created = False
                    else:
                        created = True
                os.fsync(folder)
                return created
