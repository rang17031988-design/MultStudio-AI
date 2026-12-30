"""Resource gates for the local diffusion and upscaling backends."""

from contextlib import contextmanager
from functools import wraps
from threading import Lock
import ctypes
import os
import shutil
from .project import Problem

_lock = Lock()
_MUTEX_NAME = r"Local\MultStudio_Diffusion_2"


@contextmanager
def heavy_job():
    """Never queue or retry a high-memory job behind another editor."""
    message = (
        "Уже работает нейросеть. Завершите задачу перед новым запуском. / Model busy."
    )
    if not _lock.acquire(False):
        raise Problem(message)
    handle = None
    try:
        if os.name == "nt":
            k = ctypes.WinDLL("kernel32", use_last_error=True)
            create = k.CreateMutexW
            create.restype = ctypes.c_void_p
            create.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
            ctypes.set_last_error(0)
            handle = create(None, 0, _MUTEX_NAME)
            if not handle or ctypes.get_last_error() == 183:
                raise Problem(message)
        yield
    finally:
        if handle:
            k.CloseHandle(ctypes.c_void_p(handle))
        _lock.release()


def exclusive(fn):
    @wraps(fn)
    def run(*a, **kw):
        with heavy_job():
            return fn(*a, **kw)

    return run


def admission(folder, budget, width, height, *, video, weights, backend):
    """Minimum estimates for these CLI configurations. Never auto-retry a GPU fault."""
    v = budget.get("vram_mib")
    ram = budget["ram_mib"]
    pixels = width * height
    gpu = backend.startswith("Vulkan")
    streaming = False
    if video:
        streaming = bool(
            gpu
            and v is not None
            and v >= 2688
            and max(width, height) <= 512
            and pixels <= 512 * 320
            and weights[0] <= 1450
        )
        if gpu and not streaming and (v is None or v < 6144):
            raise Problem(
                "Видео остановлено до запуска. Выберите 384×256, ≥2688 MiB свободной VRAM или CPU. / Insufficient verified GPU headroom."
            )
        minimum = (
            (1920 + pixels // 512) if streaming else 2048 + sum(weights) + pixels // 256
        )
        if not streaming and not gpu and max(width, height) > 512:
            minimum += 2048
        stage = 512 + pixels * 17 * 6 // 1048576
    else:
        minimum = (
            max(1220, weights[0] // 2 + 640)
            if gpu and v and v >= 2900
            else 768 + weights[0]
        )
        if gpu and v is not None and v < max(1000, 768 + pixels // 450):
            raise Problem(
                "Мало видеопамяти. Выберите CPU или меньший размер. / Low VRAM."
            )
        stage = 128
    if ram < minimum:
        raise Problem(
            f"RAM {ram} < {minimum} MiB. Уменьшите размер или отложите генерацию. / Reduce size or try later."
        )
    if shutil.disk_usage(folder).free < stage * 1048576:
        raise Problem(f"Нужно {stage} MiB свободного места. / Disk space.")
    return streaming
