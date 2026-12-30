"""Resume a batch at file boundaries, without overwriting existing files."""

import hashlib, json, os, re
from pathlib import Path
from .output import unique, export, Control, FORMATS, target_info
from .edit import validate, MEDIA, local, Problem, atomic


def digest(path, control=None):
    with open(path, "rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            if control:
                control.check()
            h.update(block)
        return h.hexdigest()


PAIRS = {
    "1280x720 + 720x1280": ((1280, 720), (720, 1280)),
    "1920x1080 + 1080x1920": ((1920, 1080), (1080, 1920)),
}


def plan_outputs(docs, size, ranges="", formats=("mp4",)):
    return list(iter_outputs(docs, size, ranges, formats))


class ExportPlan:
    """Hold only offsets in RAM when an export list expands many timelines."""

    def __init__(self, docs, size, ranges, formats, control, folder):
        from tempfile import SpooledTemporaryFile
        from shutil import disk_usage

        self.stream = SpooledTemporaryFile(max_size=4_000_000, dir=folder)
        self.index = []
        try:
            budget = disk_usage(folder).free - (256 << 20)
            for doc in iter_outputs(docs, size, ranges, formats, control=control):
                control.check()
                pos = self.stream.tell()
                record = json.dumps(
                    doc, ensure_ascii=False, allow_nan=False, separators=(",", ":")
                ).encode("utf-8")
                if pos + len(record) + 1 > budget:
                    raise Problem(
                        "Недостаточно места для списка / Not enough disk space for cut list"
                    )
                self.index.append(pos)
                self.stream.write(record + b"\n")
        except Exception:
            self.close()
            raise

    def close(self):
        self.stream.close()

    def __len__(self):
        return len(self.index)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(len(self)))]
        self.stream.seek(self.index[index])
        return json.loads(self.stream.readline())


def iter_outputs(docs, size, ranges="", formats=("mp4",), *, control=None):
    """Expand source order × user range order × canvas order. No timeline writes."""
    import math
    from .transcript import splice
    from .edit import length

    if isinstance(ranges, Path):
        from .cutlist import read_marks

        for idx, a, b, line in read_marks(ranges, docs, control):
            try:
                yield from iter_outputs(
                    [docs[idx]], size, f"{a:.10f}-{b:.10f}", formats
                )
            except ValueError as exc:
                raise Problem(f"CSV · {line} · {exc}") from exc
        return
    pieces = ranges.strip().split(";") if ranges.strip() else [None]
    sizes = PAIRS.get(size)
    if sizes and any(fmt in ("wav", "mp3") for fmt in formats):
        raise Problem("Use video formats for paired sizes")
    if not sizes:
        if size == "Canvas":
            sizes = (None,)
        elif re.fullmatch(r"[0-9]{2,4}x[0-9]{2,4}", size):
            sizes = (tuple(map(int, size.split("x"))),)
        else:
            raise Problem("Invalid batch size")
    if not docs:
        raise Problem("Batch output limit")
    for index, doc in enumerate(docs, 1):
        seen = set()
        for segment in pieces:
            part = doc
            if segment is not None:
                try:
                    first, last = [
                        float(t.replace(",", ".")) for t in segment.split("-")
                    ]
                except ValueError:
                    raise Problem("Invalid clip range") from None
                if not (
                    math.isfinite(first)
                    and math.isfinite(last)
                    and 0 <= first < last <= length(doc) + 1e-6
                ):
                    raise Problem(
                        f"Invalid clip range · #{index} · {length(doc):.3f} s · {segment[:40]}"
                    )
                frames = round(first * doc["fps"]), round(last * doc["fps"])
                if frames[0] == frames[1] or frames in seen:
                    raise Problem("Invalid clip range")
                seen.add(frames)
                part = splice(doc, [(first, last)])
                if round(length(part) * doc["fps"]) != frames[1] - frames[0]:
                    raise Problem("Invalid clip range")
            for dims in sizes:
                out = dict(part, width=dims[0], height=dims[1]) if dims else part
                yield validate(out)


def render_queue(
    base,
    docs,
    folder,
    formats,
    clean=False,
    control=None,
    progress=lambda n: None,
    cache=None,
    stage=None,
    parallel=False,
    **opts,
):
    base = Path(base).resolve()
    folder = Path(folder).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    control = control or Control()
    formats = list(dict.fromkeys(formats))
    if isinstance(docs, ExportPlan) and len(docs) <= 20:
        docs = docs[:]
    if len(docs) > 20:
        # Keep each resumable journal small. A partial page is a separate job.
        paths = []
        from .free_tools import preflight

        preflight(base, docs, formats, opts.get("codec", "auto"), control)
        for start in range(0, len(docs), 20):
            control.check()
            group = docs[start : start + 20]
            paths.extend(
                render_queue(
                    base,
                    group,
                    folder,
                    formats,
                    clean,
                    control,
                    lambda n: progress((start + n * len(group)) / len(docs)),
                    cache,
                    stage,
                    parallel=parallel,
                    _page_offset=start,
                    **opts,
                )
            )
        return paths
    offset = opts.pop("_page_offset", 0)
    inputs = {}
    stamps = {}
    if not docs or not formats or any(f not in FORMATS for f in formats):
        raise Problem("Empty or invalid queue")
    if stage:
        stage("check", 0, len(docs))
    from .free_tools import preflight

    preflight(base, docs, formats, opts.get("codec", "auto"), control)
    for di, d in enumerate(docs, 1):
        if stage:
            stage("hash", di, len(docs))
        for c in validate(d)["clips"]:
            control.check()
            for name, allowed in ((c["file"], MEDIA), (c.get("lut"), {".cube"})):
                if not name or name in inputs:
                    continue
                path = local(base, name, allowed)
                stamps[name] = _fingerprint(path)
                inputs[name] = digest(path, control)
                if _fingerprint(base / name) != stamps[name]:
                    raise Problem(
                        f"Исходник изменился / Source changed: {Path(name).name}"
                    )
    identity_opts = dict(opts)
    identity_opts.pop("fallback_cpu", None)
    if isinstance(opts.get("policy"), dict):
        identity_opts["policy"] = dict(opts["policy"])
        identity_opts["policy"].pop("limit_encoder", None)
    identity = json.dumps(
        [docs, formats, clean, identity_opts, inputs], sort_keys=True, allow_nan=False
    ).encode()
    if offset:
        identity += str(offset).encode("ascii")
    key = hashlib.sha256(identity).hexdigest()[:20]
    log = folder / (".multstudio-" + key + ".json")
    from .exclusive import writing

    with writing(folder / ".multstudio-exports"):
        return _drain(
            log,
            base,
            docs,
            folder,
            formats,
            clean,
            control,
            progress,
            cache,
            opts,
            inputs,
            stage,
            offset,
            stamps,
            parallel,
        )


def _fingerprint(path):
    stat = path.stat()
    return (
        path.resolve(),
        stat.st_dev,
        stat.st_ino,
        stat.st_size,
        stat.st_mtime_ns,
        stat.st_ctime_ns,
    )


def _pair_options(base, doc, formats, opts, folder):
    """Split an existing CPU allowance. Do not promise two GPU sessions."""
    from .resources import allocate, memory_free, render_mib
    from .edit import inspect_source
    from .output import estimate
    from shutil import disk_usage

    if opts.get("device", "cpu") != "cpu" or opts.get("trace") is not None:
        return
    policy = opts.get("policy")
    free = memory_free()
    if free is None or policy and policy.get("mode") == "economy":
        return
    effective = (
        policy
        if policy is not None
        else {"mode": "manual", "threads": opts.get("threads", 4)}
    )
    try:
        budget = allocate(effective, doc, snapshot=(os.cpu_count() or 1, free, None))
    except Problem:
        # Even under memory pressure, completed outputs may need only a probe.
        return
    allowance = (budget["ram_mib"] - 256) // 2
    if allowance < 256:
        return
    threads = budget["threads"] // 2
    if not threads:
        return
    need = sum(estimate(doc, opts.get("mbps", 8), f) for f in formats)
    if disk_usage(folder).free < need * 1.3 + (256 << 20):
        return
    infos, pixels = [], []
    for c in doc["clips"]:
        info, meta = inspect_source(local(base, c["file"], MEDIA))
        infos.append(info)
        pixels.append(
            next(
                (
                    s.get("pix_fmt")
                    for s in meta["streams"]
                    if s.get("codec_type") == "video"
                ),
                None,
            )
        )
    if (
        2 * max(budget["estimated_mib"], render_mib(doc, threads, infos, pixels)) + 256
        > budget["ram_mib"]
    ):
        return
    return dict(
        opts,
        threads=threads,
        policy=dict(effective, threads=threads, ram=allowance),
    )


def _drain(
    log,
    base,
    docs,
    folder,
    formats,
    clean,
    control,
    progress,
    cache,
    opts,
    inputs,
    stage,
    offset,
    stamps,
    parallel,
):
    import threading
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from .render import publish

    def unchanged(doc):
        for c in doc["clips"]:
            for name in (c["file"], c.get("lut")):
                if name and _fingerprint(base / name) != stamps[name]:
                    raise Problem(
                        f"Исходник изменился / Source changed: {Path(name).name}"
                    )

    if log.is_symlink() or (log.exists() and log.stat().st_size > 200000):
        raise Problem("Invalid job receipt")
    try:
        receipts = json.loads(log.read_text(encoding="utf8")) if log.exists() else {}
    except (ValueError, RecursionError):
        raise Problem("Invalid job receipt") from None
    if not isinstance(receipts, dict):
        raise Problem("Invalid job receipt")

    def identity(file):
        st = file.stat()
        return (st.st_dev, st.st_ino) if st.st_ino else file.resolve()

    occupied = {identity(local(base, name, MEDIA | {".cube"})) for name in inputs}
    work = [
        (i, d, f, v)
        for i, d in enumerate(docs, 1)
        for f in formats
        for v in ([False, True] if clean and f not in ("mp3", "wav") else [False])
    ]
    total = len(work)
    paths = [None] * total
    done = [0.0] * total
    lock = threading.RLock()

    def tick(n, p):
        with lock:
            done[n] = max(done[n], p)
            progress(sum(done) / total)

    def notify(name, n):
        if stage:
            with lock:
                stage(name, n + 1, total)

    def run_one(n, settings):
        i, d, f, v = work[n]
        control.check()
        unchanged(d)
        notify("file", n)
        tag = str(n)
        stem = f"MultStudio-{i+offset:02}" + ("-clean" if v else "")
        snapshot = None
        row = receipts.get(tag)
        path = None
        if isinstance(row, dict):
            name = row.get("name")
            if isinstance(name, str) and re.fullmatch(
                re.escape(stem) + r"(?:-\d{2,4})?\." + re.escape(f), name
            ):
                candidate = folder / name
                try:
                    # An access error is not proof of corruption. Fail closed.
                    snapshot = _fingerprint(candidate)
                    fid = identity(candidate)
                    with lock:
                        valid = fid not in occupied
                    if (
                        valid
                        and not candidate.is_symlink()
                        and candidate.resolve().parent == folder
                        and digest(candidate, control) == row.get("sha256")
                    ):
                        path = candidate
                except FileNotFoundError:
                    pass
                if snapshot is not None and _fingerprint(candidate) != snapshot:
                    raise Problem("Результат изменился / Output changed")
                if path is not None:
                    # Matching bytes + failed probe: preserve the output, surface
                    # the diagnostic and let the next run resume verification.
                    notify("probe", n)
                    target_info(path, d, control)
        if path is None:
            snapshot = None
            path = unique(folder, stem, f)
            published = False
            switches = []

            def fallback(code):
                switches.append(code)
                notify("cpu", n)

            def deliver(temp, requested):
                nonlocal path, published
                notify("verify", n)
                checksum = digest(temp, control)
                notify("commit", n)
                with lock:
                    for _ in range(100):
                        control.check()
                        unchanged(d)
                        path = unique(folder, stem, f)
                        # Write-ahead. A missing output never passes recovery, an
                        # already committed one must still match bytes and streams.
                        receipts[tag] = {"name": path.name, "sha256": checksum}
                        if switches:
                            receipts[tag]["fallback"] = switches[-1]
                        atomic(log, receipts)
                        try:
                            publish(temp, path)
                        except FileExistsError:
                            continue
                        published = True
                        return
                    raise Problem("Output name conflict")

            export(
                base,
                d,
                path,
                clean=v,
                control=control,
                cache=cache,
                deliver=deliver,
                on_fallback=fallback,
                on_inspect=lambda: notify("probe", n),
                # Final progress also requires rechecking the sources and result identity.
                progress=lambda p: tick(n, min(0.995, p)),
                **settings,
            )
            if not published:
                # A custom exporter may commit its own output.
                with lock:
                    unchanged(d)
                    receipts[tag] = {"name": path.name, "sha256": digest(path)}
                    atomic(log, receipts)
        unchanged(d)
        with lock:
            if snapshot is not None and snapshot != _fingerprint(path):
                raise Problem("Результат изменился / Output changed")
            occupied.add(identity(path))
            paths[n] = path
            tick(n, 1.0)

    n = 0
    while n < total:
        control.check()
        pair = None
        if (
            parallel
            and cache is None
            and n + 1 < total
            and work[n][0] == work[n + 1][0]
            and work[n][2] != work[n + 1][2]
        ):
            pair = _pair_options(
                base, work[n][1], (work[n][2], work[n + 1][2]), opts, folder
            )
        if not pair:
            run_one(n, opts)
            n += 1
            continue
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="ms-export") as pool:
            futures = [pool.submit(run_one, k, pair) for k in (n, n + 1)]
            for future in as_completed(futures):
                try:
                    future.result()
                except BaseException:
                    control.cancel()
                    raise
        n += 2
    return paths
