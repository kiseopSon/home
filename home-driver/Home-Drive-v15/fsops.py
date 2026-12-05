"""Cross-platform filesystem helpers for storage, publish, and tool I/O."""
import contextlib
import ctypes
import errno
import os
import re
import shutil
import stat
from pathlib import Path

WINDOWS = os.name == "nt"
HAS_PROC_FD = not WINDOWS and Path("/proc/self/fd").is_dir()


def default_state_dir():
    if WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "home-drive"
    return Path.home() / ".local" / "state" / "home-drive"


def mkdir(path, mode=0o700, *, parents=False, exist_ok=False):
    path.mkdir(mode=mode, parents=parents, exist_ok=exist_ok)


def private_open(path, flags):
    if WINDOWS:
        return os.open(path, flags)
    return os.open(path, flags, 0o600)


def apply_umask():
    if not WINDOWS:
        os.umask(0o027)


def resolve_under(root, parts):
    root = root.resolve()
    current = root
    for part in parts:
        current = current / part
        if current.is_symlink():
            raise OSError(errno.ELOOP, "Symbolic link not allowed", str(current))
    if current != root:
        resolved = current.parent.resolve() / current.name
        if not resolved.is_relative_to(root) or resolved.is_symlink():
            raise OSError(errno.ELOOP, "Path escapes storage root", str(current))
        return resolved
    return current


@contextlib.contextmanager
def directory(root, parts):
    path = resolve_under(root, parts)
    if path.is_symlink() or not path.is_dir():
        raise NotADirectoryError(errno.ENOTDIR, "Not a directory", str(path))
    yield path


@contextlib.contextmanager
def open_file(root, parts):
    if not parts:
        raise ValueError
    path = resolve_under(root, parts)
    info = path.lstat()
    if path.is_symlink() or not stat.S_ISREG(info.st_mode):
        raise FileNotFoundError(errno.ENOENT, "Not a regular file", str(path))
    with path.open("rb") as stream:
        opened = stream.stat()
        if not stat.S_ISREG(opened.st_mode):
            raise FileNotFoundError(errno.ENOENT, "Not a regular file", str(path))
        yield stream, opened.st_size


def walk(root, start=None, root_path="", indexable=None):
    base = Path(start) if start is not None else Path(root)
    base = base.resolve()
    storage = Path(root).resolve()
    for current, directories, filenames in os.walk(base, topdown=True, followlinks=False):
        folder = Path(current)
        if folder.is_symlink() or not folder.resolve().is_relative_to(storage):
            directories.clear()
            continue
        relative = folder.relative_to(base).as_posix()
        if relative == ".":
            relative = ""
        parent = "/".join(part for part in (root_path, relative) if part)
        kept = []
        for name in directories:
            child = folder / name
            if indexable and not indexable(name):
                continue
            if child.is_symlink():
                continue
            kept.append(name)
        directories[:] = kept
        for name in (*directories, *filenames):
            if indexable and not indexable(name):
                continue
            child = folder / name
            try:
                info = child.lstat()
            except FileNotFoundError:
                continue
            if child.is_symlink():
                continue
            if stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode):
                yield parent, name, info


def publish_folder(source_dir, source_name, target_dir, target_name):
    source_dir = Path(source_dir)
    target_dir = Path(target_dir)
    source = source_dir / source_name
    target = target_dir / target_name
    if not WINDOWS:
        rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
        if rename is not None:
            rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
            rename.restype = ctypes.c_int
            source_fd = os.open(source_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                target_fd = os.open(target_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    if rename(source_fd, os.fsencode(source_name), target_fd, os.fsencode(target_name), 1) == 0:
                        return
                    code = ctypes.get_errno()
                    if code in (errno.ENOSYS, errno.EINVAL, errno.EOPNOTSUPP):
                        pass
                    elif code == errno.EEXIST:
                        raise FileExistsError(code, os.strerror(code), str(target))
                    else:
                        raise OSError(code, os.strerror(code), str(target))
                finally:
                    os.close(target_fd)
            finally:
                os.close(source_fd)
    if target.exists() or target.is_symlink():
        raise FileExistsError(errno.EEXIST, "File exists", str(target))
    os.rename(source, target)


def has_mount(path):
    if WINDOWS or not Path("/proc/self/mountinfo").is_file():
        return False
    real_path = os.path.realpath(os.fsencode(path))
    child_prefix = real_path.rstrip(b"/") + b"/"
    with open("/proc/self/mountinfo", "rb") as table:
        for line in table:
            mount_path = re.sub(
                rb"\\([0-7]{3})", lambda match: bytes([int(match[1], 8)]), line.split()[4]
            )
            if mount_path == real_path or mount_path.startswith(child_prefix):
                return True
    return False


def disk_free(path):
    usage = shutil.disk_usage(path)
    return usage.free

