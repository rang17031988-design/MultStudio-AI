"""Optional Windows committed-memory guard, scoped to an encoder we launched."""

import os
import ctypes as c
from .project import Problem


# JOBOBJECT_EXTENDED_LIMIT_INFORMATION (jobapi2.h / winnt.h).
# No named job, process lookup by PID, inherited limits or kill-on-close.
class _Basic(c.Structure):
    _fields_ = [
        ("per_process_time", c.c_int64),
        ("per_job_time", c.c_int64),
        ("flags", c.c_uint32),
        ("min_ws", c.c_size_t),
        ("max_ws", c.c_size_t),
        ("active", c.c_uint32),
        ("affinity", c.c_size_t),
        ("priority", c.c_uint32),
        ("schedule", c.c_uint32),
    ]


class _Limits(c.Structure):
    _fields_ = [
        ("basic", _Basic),
        ("io", c.c_uint64 * 6),
        ("process", c.c_size_t),
        ("job", c.c_size_t),
        ("peak_process", c.c_size_t),
        ("peak_job", c.c_size_t),
    ]


def _check(ok):
    if not ok:
        raise c.WinError(c.get_last_error())
    return ok


class EncoderLimit:
    """Fail closed if a selected memory guard cannot be attached to a running encoder."""

    def __init__(self, mib):
        if type(mib) is not int or not 1 <= mib <= 131072 or os.name != "nt":
            raise Problem("Windows encoder memory guard unavailable")
        api = c.WinDLL("kernel32", use_last_error=True)
        handle = c.c_void_p

        def fn(name, result, *args):
            f = getattr(api, name)
            f.argtypes = list(args)
            f.restype = result
            return f

        info = (handle, c.c_int, c.c_void_p, c.c_uint32)
        create = fn("CreateJobObjectW", handle, handle, c.c_wchar_p)
        self._close = fn("CloseHandle", c.c_int, handle)
        self._attach = fn("AssignProcessToJobObject", c.c_int, handle, handle)
        self._get = fn("QueryInformationJobObject", c.c_int, *info, handle)
        set_info = fn("SetInformationJobObject", c.c_int, *info)
        self.handle = _check(create(None, None))
        try:
            limits = _Limits()
            limits.basic.flags = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
            limits.process = mib << 20
            _check(set_info(self.handle, 9, c.byref(limits), c.sizeof(limits)))
            if self.stats().process != limits.process:
                raise Problem("Encoder memory guard mismatch")
        except BaseException:
            self.close()
            raise

    def stats(self):
        state = _Limits()
        _check(self._get(self.handle, 9, c.byref(state), c.sizeof(state), None))
        return state

    def attach(self, proc):
        # Popen retains its own Windows process handle until it is collected.
        try:
            _check(self._attach(self.handle, int(proc._handle)))
        except (OSError, AttributeError) as ex:
            if proc.poll() is None:
                raise Problem("Cannot attach encoder memory guard") from ex
            raise Problem("Encoder exited before memory guard attachment") from ex

    def close(self):
        if self.handle:
            self._close(self.handle)
            self.handle = None


def start_encoder(args, limit_mib, **kwargs):
    """Launch a private encoder, or fail before any file can be published."""
    import subprocess

    guard = None
    proc = None
    try:
        if limit_mib is not None:
            guard = EncoderLimit(limit_mib)
        proc = subprocess.Popen(args, **kwargs)
        if guard:
            guard.attach(proc)
        return proc, guard
    except BaseException:
        if guard:
            guard.close()
        if proc is not None:
            with proc:
                if proc.poll() is None:
                    proc.kill()
        raise
