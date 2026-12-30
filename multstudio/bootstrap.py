"""Per-process Windows checks. No registration, updater or system setting changes."""

import errno
import os
from pathlib import Path
import sys

QT_PARTS = ("Core", "Gui", "Widgets", "Network", "Multimedia", "MultimediaWidgets", "Svg")
VC_PARTS = ("msvcp140", "msvcp140_1", "msvcp140_2", "vcruntime140", "vcruntime140_1")


class StartupError(RuntimeError):
    pass


def file_version(path):
    import ctypes as ct

    dll = ct.WinDLL("version.dll", winmode=0x800)
    n = dll.GetFileVersionInfoSizeW(str(path), None)
    if n <= 0 or n > 1024 * 1024:
        raise StartupError(f"Missing file or version / Нет файла или версии: {path.name}")
    buf = ct.create_string_buffer(n)
    ptr = ct.POINTER(ct.c_uint32)()
    size = ct.c_uint32()
    if not (dll.GetFileVersionInfoW(str(path), 0, n, buf)
            and dll.VerQueryValueW(buf, "\\", ct.byref(ptr), ct.byref(size))
            and size.value >= 16 and ptr[0] == 0xFEEF04BD):
        raise StartupError(f"Cannot read version / Версия недоступна: {path.name}")
    return ptr[2] >> 16, ptr[2] & 65535, ptr[3] >> 16


def coherent(versions):
    core = versions["Core"]
    for part in QT_PARTS:
        if versions[part] != core:
            raise StartupError(
                f"Qt6{part}.dll {'.'.join(map(str, versions[part]))} / "
                f"Qt6Core.dll {'.'.join(map(str, core))}. "
                "Mixed Qt build. Restore one matching set of Qt and PySide libraries. "
                "Разные сборки Qt. Установите согласованный комплект Qt и PySide."
            )
    return core


def prepare(root):
    qt = root / "PySide6"
    for name in VC_PARTS:
        if not (Path(os.environ["SystemRoot"]) / "System32" / (name + ".dll")).is_file():
            raise StartupError(
                f"{name}.dll. Install Microsoft Visual C++ x64 Runtime. "
                "Установите Microsoft Visual C++ x64 с сайта Microsoft."
            )
    # Only for a frozen process. A development Qt installation must not supply
    # a plugin to this build. DLLs can be replaced as a compatible local set.
    os.environ.pop("QT_QPA_PLATFORM_PLUGIN_PATH", None)
    os.environ["QT_PLUGIN_PATH"] = str(qt / "plugins")
    os.environ["QT_MEDIA_BACKEND"] = "windows"
    return coherent({part: file_version(qt / f"Qt6{part}.dll") for part in QT_PARTS})


def loaded(name):
    import ctypes as ct
    lib = ct.WinDLL("kernel32.dll", winmode=0x800)
    lib.GetModuleHandleW.restype = ct.c_void_p
    h = lib.GetModuleHandleW(name)
    if not h:
        return None
    buf = ct.create_unicode_buffer(32768)
    n = lib.GetModuleFileNameW(ct.c_void_p(h), buf, len(buf))
    if not 0 < n < len(buf):
        raise StartupError(f"Module path unavailable: {name}")
    return Path(buf.value).resolve()


def audit(root, version):
    from PySide6 import QtCore, __version__ as binding
    import shiboken6
    if tuple(map(int, QtCore.qVersion().split(".")[:3])) != version or binding != shiboken6.__version__:
        raise StartupError("Qt / PySide6 / Shiboken build mismatch. Проверьте комплект библиотек.")
    for name in [f"Qt6{p}.dll" for p in QT_PARTS] + ["pyside6.abi3.dll", "shiboken6.abi3.dll"]:
        p = loaded(name)
        if p and not p.is_relative_to(root):
            raise StartupError("Unexpected library directory / Сторонний каталог: " + name)


def memory_failure(exc):
    # A failed subprocess launch may be wrapped in a project error.
    for cause in (exc, getattr(exc, "__cause__", None)):
        if isinstance(cause, MemoryError) or (
            isinstance(cause, OSError)
            and (cause.errno == errno.ENOMEM or getattr(cause, "winerror", None) in (8, 14, 1455))
        ):
            return True
    return False


def show_error(message):
    if os.name != "nt" or os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        if sys.stderr:
            print(message, file=sys.stderr)
        return
    import ctypes
    ctypes.WinDLL("user32.dll", winmode=0x800).MessageBoxW(
        None, message, "MultStudio AI · Startup / Запуск", 0x10
    )


def run_check(launch, profile):
    """Report a failed non-interactive check without opening an OS dialog."""
    import json
    import tempfile

    try:
        return launch()
    except Exception as exc:
        # Never copy exception messages, user paths or command lines into a report.
        frames = []
        current = exc.__traceback__
        while current is not None:
            code = current.tb_frame.f_code
            frames.append((code.co_name, current.tb_lineno))
            current = current.tb_next
        result = {"status": "FAILED", "type": type(exc).__name__, "frames": frames[-6:]}
        text = "Low RAM" if memory_failure(exc) else str(exc)
        for prefix, reason in (
            ("Low RAM", "insufficient memory"),
            ("RAM", "insufficient memory"),
            ("Missing ffmpeg.exe", "FFmpeg missing"),
            ("Missing ffprobe.exe", "FFprobe missing"),
            ("Audio preview", "audio playback"),
            ("Video preview", "video playback"),
        ):
            if text.startswith(prefix):
                result["reason"] = reason
                break
        if sys.stderr:
            print(json.dumps(result), file=sys.stderr)
        try:
            if profile:
                with tempfile.NamedTemporaryFile(
                    mode="w", prefix="failed-check-", suffix=".json",
                    dir=profile, delete=False, encoding="utf-8"
                ) as stream:
                    json.dump(result, stream)
        except OSError:
            return 43
        return 42


def start():
    try:
        return _start()
    except (MemoryError, OSError) as err:
        if not memory_failure(err):
            raise
        show_error(
            "Not enough memory to start MultStudio AI. Close unused apps and try again.\n"
            "Не хватает оперативной памяти для запуска MultStudio AI. Закройте ненужные приложения и повторите запуск."
        )
        return 41


def _start():
    frozen = sys.platform == "win32" and getattr(sys, "frozen", False)
    try:
        if frozen:
            root = Path(sys._MEIPASS).resolve()
            version = prepare(root)
        from .studio import launch
        if frozen:
            audit(root, version)
    except (ImportError, OSError, StartupError) as err:
        if memory_failure(err):
            raise MemoryError from err
        if not frozen:
            if not isinstance(err, ImportError) or not any(
                name in str(err) for name in ("PySide6", "QtWidgets", "shiboken6")
            ):
                raise
            show_error(
                "Cannot load Qt (PySide6 / QtWidgets). Check the project environment and install matching dependencies.\n"
                "Не удалось загрузить Qt (PySide6 / QtWidgets). Проверьте окружение проекта и установите совместимые зависимости."
            )
            return 41
        show_error(
            f"{type(err).__name__}: {err}\n\n"
            "Extract the complete archive to a new folder. Do not mix DLLs. "
            "Распакуйте архив целиком в новую папку. Не смешивайте файлы разных выпусков."
        )
        return 41
    if frozen and "--self-check" in sys.argv and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return run_check(launch, os.environ.get("MS_HOME"))
    return launch()
