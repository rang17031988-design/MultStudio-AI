"""Local command runners. Never accept executable or CLI arguments from a project."""

import os, subprocess, tempfile
from pathlib import Path
from .project import Problem
from .speech import checked, token
from .output import Control


def resolve(record):
    exe, m, h, eh = record[:4]
    if Path(exe).suffix.lower() != ".exe":
        raise Problem("Select an executable")
    if len(record) > 4 and token(Path(m).with_suffix(".param")) != record[4]:
        raise Problem("NCNN parameter hash mismatch")
    if (
        not Path(m).is_absolute()
        or not Path(exe).is_absolute()
        or Path(exe).suffix.lower() != ".exe"
    ):
        raise Problem("Select trusted local files")
    checked(exe, m, h)
    if token(exe) != eh:
        raise Problem("Executable changed")
    return Path(exe), Path(m)


def offline_env():
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in (
            "SYSTEMROOT",
            "WINDIR",
            "TEMP",
            "TMP",
            "TMPDIR",
            "LOCALAPPDATA",
            "APPDATA",
            "USERPROFILE",
            "PROGRAMDATA",
            "PROGRAMFILES",
            "LANG",
            "LC_ALL",
            "NUMBER_OF_PROCESSORS",
            "PROCESSOR_ARCHITECTURE",
            "PATH",
        )
    }
    env.update(HF_HUB_OFFLINE="1", NO_COLOR="1")
    return env


def invoke(args, cwd, control=None, timeout=300):
    control = control or Control()
    control.check()
    env = offline_env()
    with tempfile.TemporaryFile(dir=cwd) as err, tempfile.TemporaryFile(dir=cwd) as out:
        with subprocess.Popen(
            list(map(str, args)),
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as p:
            control.child = p
            try:
                control.check()
                p.wait(timeout)
                control.check()
            except subprocess.TimeoutExpired:
                raise Problem("Local model timeout")
            finally:
                if p.poll() is None:
                    p.kill()
                control.child = None
            if p.returncode:
                err.seek(max(0, err.tell() - 500))
                raise Problem(
                    err.read().decode("utf8", "replace") or f"Tool error {p.returncode}"
                )
            out.seek(0)
            return out.read(32768).decode("utf8", "replace").strip()
