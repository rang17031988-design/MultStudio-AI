"""Non-blocking local coordination. No lock file or persistent server."""

import os
from contextlib import contextmanager
from pathlib import Path

from .project import Problem


@contextmanager
def writing(target):
    target = Path(target)
    message = "Job in progress: another writer"
    if os.name == "nt":
        import ctypes as c
        from ctypes import wintypes as wt
        from hashlib import sha256

        # Kernel object disappears automatically when the final handle is closed.
        api = c.WinDLL("kernel32", use_last_error=True)
        create = api.CreateMutexW
        create.argtypes = [wt.LPVOID, wt.BOOL, wt.LPCWSTR]
        create.restype = wt.HANDLE
        close = api.CloseHandle
        close.argtypes = [wt.HANDLE]
        close.restype = wt.BOOL
        name = os.path.normcase(str(target.resolve())).encode("utf-8")
        c.set_last_error(0)
        handle = create(None, False, "Local\\MultStudio_" + sha256(name).hexdigest())
        error = c.get_last_error()
        if not handle:
            raise OSError(error, message)
        try:
            if error == 183:  # ERROR_ALREADY_EXISTS
                raise Problem(message)
            yield
        finally:
            close(handle)
    else:
        import fcntl

        # Conservative per-directory scope on POSIX.
        fd = os.open(target.parent, os.O_RDONLY)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Problem(message) from None
            yield
        finally:
            os.close(fd)
