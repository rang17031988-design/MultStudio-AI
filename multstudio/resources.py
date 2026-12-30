"""Read-only local resource snapshot. No remote hardware lookup."""

import os, shutil, tempfile, platform, ctypes
from pathlib import Path
from .project import binary, run, Problem


def device():
    lines = [platform.machine() + "  ·  " + str(os.cpu_count()) + " logical CPUs"]
    if os.name == "nt":

        class Memory(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint), ("load", ctypes.c_uint)] + [
                (s, ctypes.c_ulonglong)
                for s in "total available paging free virtual leftover extra".split()
            ]

        m = Memory()
        m.size = ctypes.sizeof(Memory)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            lines.append(f"RAM  {m.available/2**30:.1f} / {m.total/2**30:.1f} GiB free")
    try:
        lines.append(
            run(
                [
                    binary("nvidia-smi"),
                    "--query-gpu=name,memory.free,memory.total",
                    "--format=csv,noheader",
                ],
                timeout=5,
            ).strip()
            + "   VRAM free / total"
        )
    except (ValueError, OSError):
        pass
    lines.append(
        f"Disk   {shutil.disk_usage(tempfile.gettempdir()).free/2**30:.1f} GiB free"
    )
    return "\n".join(lines)


def _inventory(config):
    """Check selected files only, sharing digest work across model slots."""
    from .enrollment import local_stamp
    from .model_sizes import MODELS, quantity
    from .speech import token

    cache = {}
    verified = set()

    def digest_for(path):
        stamp = local_stamp(path)
        key = path, stamp
        if key not in cache:
            digest = token(path)
            if local_stamp(path) != stamp:
                raise Problem("Changed during inspection")
            cache[key] = digest
        return cache[key], stamp[2]

    def inspect(path, expected):
        try:
            actual, size = digest_for(path)
        except (ValueError, OSError, OverflowError):
            return False, None
        if actual != expected:
            return False, size
        verified.add(actual)
        return True, size

    status = {}
    for key, model in MODELS.items():
        slot = "matte" if key == "PP-HumanSeg" else key
        if slot not in config:
            status[key] = "Не подключено / Not connected"
            continue
        try:
            row = config[slot]
            esr = key.startswith("RealESRGAN")
            vision = slot in ("matte", "YuNet")
            if (
                not isinstance(row, (tuple, list))
                or len(row) != (2 if vision else 5 if esr else 4)
                or not all(isinstance(s, str) and s for s in row)
            ):
                raise Problem("Invalid record")
            path = Path(row[0 if vision else 1])
            ok, size = inspect(path, row[1 if vision else 2])
            if not vision:
                ok &= inspect(Path(row[0]), row[3])[0]
            if esr:
                ok &= inspect(path.with_suffix(".param"), row[4])[0]
            label = "SHA-256 OK" if ok else "Missing / changed"
            if key.startswith("Piper"):
                # The enrolment record does not bind Piper's adjacent JSON.
                # Compare that file only to the reference, never report it pinned.
                companion = Path(str(path) + ".json")
                try:
                    stamp = local_stamp(companion)
                    if (
                        stamp[2] != model.files[1].size
                        or not inspect(companion, model.files[1].sha)[0]
                    ):
                        label = "Проверьте JSON / JSON differs"
                except (ValueError, OSError):
                    label = "Нет JSON / Missing / changed"
            if ok and model.files[0].sha != row[1 if vision else 2]:
                label += " · Другая модель / Custom model"
            status[key] = label + " · Локальные веса / Local weights " + quantity(size)
        except (ValueError, OSError, TypeError, OverflowError):
            status[key] = "Нет файла или изменён / Missing / changed"
    return status, verified


def catalog_entries(config):
    """Build the full snapshot once. Switching the selected row needs no I/O."""
    from .edit import new
    from .model_sizes import MODELS, describe, missing, quantity

    info = device()
    b = None
    try:
        b = allocate(config.get("policy", {}), new())
        info += f'\nCPU ×{b["threads"]}    ·    {b["ram_mib"]} MiB   ·   {b["preview"]} px   ·   {b["block"]} frames\nASR {b["asr"]}   •   GGUF {b["llm"]}'
    except Problem as ex:
        info += "\n" + str(ex)
    info += (
        "\n\nЭталон Windows x64 / Windows x64 reference · B = байты / bytes"
        "\n↓ Требуется / Missing · ✓ Совпадает по SHA-256 / Digest match"
        "\nУчтены подключённые файлы и EXE. Проверьте библиотеки и драйверы отдельно."
        "\nConnected files and EXEs only. Verify libraries and drivers separately."
        "\nОбщие ZIP и компоненты считайте один раз / Count shared packages once."
        "\nОценка памяти. Совместимость требует запуска / Compatibility requires an inference test."
    )
    status, hashes = _inventory(config)
    outstanding = missing(MODELS, hashes)
    known = sum(f.size for f in outstanding if f.size is not None)
    info += "\nВсе 15 эталонов, осталось / All 15 references, remaining · " + quantity(
        known
    )
    if any(f.size is None for f in outstanding):
        info += " + неизвестные пакеты / unmeasured packages"
    info += "\nPiper RU · CPython 3.11 x64 Windows, пакеты с нуля без Python / clean packages, Python excluded."
    entries = {"": info}
    for key, model in MODELS.items():
        ram, gpu = model.memory
        state = (
            "check"
            if not b or (gpu and b["vram_mib"] is None)
            else (
                "fits estimate"
                if b["ram_mib"] >= ram and (not gpu or b["vram_mib"] >= gpu)
                else "limited"
            )
        )
        entries[key] = (
            f"{key}   ·   {status[key]}\n"
            f"~{ram} MiB RAM · {gpu} MiB VRAM · {state}\n" + describe(key, hashes)
        )
    return entries


def catalog(config):
    return "\n\n".join(catalog_entries(config).values())


MODES = ("economy", "balanced", "speed", "quality", "manual")


def memory_free():
    if os.name == "nt":

        class State(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint), ("load", ctypes.c_uint)] + [
                (s, ctypes.c_ulonglong) for s in "total free a b c d e".split()
            ]

        m = State()
        m.size = ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return m.free // 1048576
    try:
        if Path("/proc/meminfo").is_file():
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // 1048576
    except (ValueError, AttributeError, OSError):
        return None


def video_free():
    try:
        return int(
            run(
                [
                    binary("nvidia-smi"),
                    "--query-gpu=memory.free",
                    "--format=csv,noheader,nounits",
                ],
                timeout=4,
            ).splitlines()[0]
        )
    except (IndexError, OSError, ValueError):
        return None


def render_mib(doc, threads, infos=None, formats=None):
    """Estimate working set, including a separate decoder for every FFmpeg input.

    Budget for codec reference frames, reordering, frame-thread queues, scaler
    and output lookahead. Input pixels can be larger than the timeline canvas.
    This is an admission estimate, not an OS allocation or a hard ceiling.
    """
    clips = doc["clips"]
    side = doc["width"] * doc["height"]
    layers = len({c["track"] for c in clips if c["track"] >= 0})
    video_bytes = side * (64 + 6 * layers + min(threads, 16) * 4)
    base = 152
    for i, clip in enumerate(clips):
        if clip["track"] < 0:
            base += 5
            continue
        base += 9
        size = side
        if infos:
            width, height = infos[i][3:5]
            if width and height:
                size = width * height
        # The same clip opened twice is still two independent input contexts.
        bpp = 40
        if formats and formats[i]:
            fmt = formats[i].lower()
            if any(
                k in fmt for k in ("444", "422", "gbr", "p10", "p12", "p16", "p010")
            ):
                bpp *= 2
        video_bytes += size * bpp
        if clip.get("reverse"):
            frames = max(1, int(clip["duration"] * doc["fps"] + 0.999))
            video_bytes += size * frames * 4
    # Headroom for allocator fragmentation and decoder differences. Keep
    # the system reserve separate from this per-export estimate.
    nominal = base + (video_bytes + 1048575) // 1048576
    return (5 * nominal + 3) // 4


def admit_render(budget, doc, infos, formats):
    required = max(
        budget["estimated_mib"], render_mib(doc, budget["threads"], infos, formats)
    )
    if required > budget["ram_mib"]:
        raise Problem(
            f"Low RAM · ~{required} MiB required, {budget['ram_mib']} MiB available. "
            "Split the timeline or use lower resolution source copies."
        )
    return dict(budget, estimated_mib=required)


def allocate(policy, doc, *, snapshot=None):
    """Conservative admission estimates, not OS-level quotas."""
    name = policy.get("mode", "balanced")
    if name not in MODES:
        raise Problem("Profile")
    cores, mem, vram = (
        snapshot if snapshot else (os.cpu_count() or 2, memory_free(), video_free())
    )
    fraction, preview, block = {
        "economy": (0.2, 360, 4),
        "balanced": (0.4, 640, 12),
        "speed": (0.75, 720, 24),
        "quality": (0.5, 1080, 16),
        "manual": (1, 640, 8),
    }[name]

    def limit(key, default, lo, hi):
        val = policy.get(key, default)
        if type(val) != int or not lo <= val <= hi:
            raise Problem(key)
        return val

    threads = max(1, min(32, round(cores * fraction), limit("threads", 32, 1, 32)))
    available = min(
        limit("ram", 8192, 256, 131072),
        max(0, (mem if mem is not None else 3072) - 384),
    )
    pixels = doc["width"] * doc["height"]
    layers = len({c["track"] for c in doc["clips"] if c["track"] >= 0})
    video = sum(c["track"] >= 0 for c in doc["clips"])
    estimate = (
        140 + int(pixels * (12 + 6 * layers + min(threads, 8) * 2) / 2**20) + video * 12
    )
    if available < estimate:
        raise Problem(
            f"RAM · {available} MiB < ~{estimate} MiB. Close unused apps or split this edit."
        )
    gpu_need = 360 + int(pixels * 55 / 2**20)
    safe = vram is None or vram >= gpu_need + 256
    if name == "manual":
        block = limit("block", block, 1, 48)
        preview = limit("preview", preview, 240, 1920)
    if available < 1400:
        threads = min(threads, 2)
        preview = min(preview, 480)
    return dict(
        threads=threads,
        ram_mib=available,
        estimated_mib=estimate,
        vram_mib=vram,
        encoder="auto" if safe and name != "quality" else "cpu",
        gpu_safe=safe,
        preview=preview,
        block=max(1, min(block, round(available * 2**20 / max(1, pixels * 16)))),
        asr=(
            "tiny"
            if available < 900
            else "base" if available < 3200 or name == "economy" else "small"
        ),
        llm="Q4_K_M" if available < 4096 or name == "economy" else "Q8_0",
    )
