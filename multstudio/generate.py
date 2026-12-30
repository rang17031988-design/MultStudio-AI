"""SD.cpp text/reference queue with atomic outputs and per-scene provenance."""

import tempfile, hashlib, time, shutil, re, os
from pathlib import Path
from . import edit as ed
from .inference import invoke, resolve
from .resources import allocate
from .output import unique, Control, target_info
from .project import Problem, source_options
from .render import publish, ff


from .admission import admission, exclusive


@exclusive
def generate(
    folder,
    record,
    prompts,
    *,
    seed=42,
    steps=15,
    size="512x512",
    reference=None,
    strength=0.65,
    policy=None,
    control=None,
    notify=lambda n: None,
    video=None,
):
    if (
        not isinstance(prompts, list)
        or not 1 <= len(prompts) <= 12
        or not all(
            isinstance(s, str)
            and 1 <= len(s.strip()) <= 500
            and not re.search(r"[\0\r\n]|^\s*-", s)
            for s in prompts
        )
    ):
        raise Problem("Use 1–12 prompts, one per line")
    if (
        type(seed) != int
        or not 0 <= seed <= 2147483000
        or type(steps) != int
        or not 1 <= steps <= 60
    ):
        raise Problem("Seed / steps")
    ed.number(strength, 0.1, 1, "strength")
    if size not in (
        "256x256",
        "384x384",
        "384x256",
        "512x320",
        "512x512",
        "640x384",
        "384x640",
        "768x448",
        "448x768",
        "832x480",
    ):
        raise Problem("Dimensions")
    width, height = map(int, size.split("x"))
    control = control or Control()
    control.check()
    folder = Path(folder).resolve(strict=True)
    budget = allocate(policy or {}, ed.new())
    exe, model = resolve(record)
    if model.suffix.lower() not in (".safetensors", ".gguf"):
        raise Problem("Use GGUF / Safetensors")
    ref = ed.local(folder, reference, ed.STILL) if reference else None
    if ref:
        ed.media(ref)
    if video:
        # Distinct experimental path for a standalone video diffusion model, never a camera effect.
        _, vae = resolve(video["vae"])
        _, encoder = resolve(video["encoder"])
        if any(
            p.suffix.lower() not in (".safetensors", ".gguf") for p in (vae, encoder)
        ):
            raise Problem("Unsupported format")
        if ref and "t2v" in model.name.lower():
            raise Problem("Select an image-conditioned (I2V) checkpoint for references")
    # Enumerate this exact executable's backends. Vulkan 0 can be the integrated GPU.
    with tempfile.TemporaryDirectory() as work:
        devices = invoke([exe, "--list-devices"], work, control, 30)
    discrete = re.search(r"(?im)^(Vulkan\d+)\s+.*(?:NVIDIA|Radeon RX)", devices)
    backend = discrete[1] if discrete and budget["gpu_safe"] else "CPU"
    if not discrete and "Vulkan" in devices and budget["gpu_safe"]:
        backend = "Vulkan0"
    if (policy or {}).get("diffusion_cpu"):
        backend = "CPU"
    weights = [
        (p.stat().st_size + 1048575) // 1048576
        for p in ([model, vae, encoder] if video else [model])
    ]
    admission_backend = backend
    disk_stream = admission(
        folder,
        budget,
        width,
        height,
        video=bool(video),
        weights=weights,
        backend=backend,
    )
    # Large temporal VAE kernels can reset a 4 GiB Windows Vulkan device.
    if video and backend.startswith("Vulkan"):
        backend = f"te={backend},diffusion={backend},vae=cpu"
    results = []
    for i, text in enumerate(prompts):
        control.check()
        if i:
            current = allocate(policy or {}, ed.new())
            if (
                admission(
                    folder,
                    current,
                    width,
                    height,
                    video=bool(video),
                    weights=weights,
                    backend=admission_backend,
                )
                != disk_stream
            ):
                raise Problem(
                    "Memory changed. Batch stopped. Completed files retained."
                )
            budget = current
        with tempfile.TemporaryDirectory(dir=folder, prefix=".multstudio-gen-") as raw:
            temp = Path(raw)
            dest = temp / ("scene.mp4" if video else "art.png")
            args = [
                exe,
                "--backend",
                backend,
                "-p",
                text,
                "-s",
                seed + i,
                "--steps",
                steps,
                "-W",
                width,
                "-H",
                height,
                "-t",
                budget["threads"],
                "--vae-tiling",
                "--rng",
                "cpu",
            ]
            if video:
                args += [
                    "-M",
                    "vid_gen",
                    "--diffusion-model",
                    model,
                    "--vae",
                    vae,
                    "--t5xxl",
                    encoder,
                    "--video-frames",
                    17,
                    "--fps",
                    16,
                    "-o",
                    "frame_%03d.png",
                    "--cfg-scale",
                    6,
                    "--flow-shift",
                    3,
                    "--sampling-method",
                    "euler",
                    "-n",
                    "blurry, overexposed, frozen image, subtitles, low resolution, text, distorted, watermark, jitter, motion blur, stripes, jpeg artifacts",
                    "--vae-format",
                    "wan",
                    "--output-begin-idx",
                    0,
                ]
                if disk_stream:
                    args += [
                        "--params-backend",
                        "disk",
                        "--mmap",
                        "--disable-prefetch",
                        "--max-vram",
                        str(min(2.1, round((budget["vram_mib"] - 768) / 1024, 1))),
                    ]
                else:
                    args += ["--offload-to-cpu"]
            else:
                args += ["-m", model, "-o", dest.name]
                if budget["vram_mib"] is not None and budget["vram_mib"] < 2900:
                    args += ["--offload-to-cpu"]
            if ref:
                invoke(
                    ff()
                    + [
                        *source_options(ref),
                        "-i",
                        ref,
                        "-frames:v",
                        1,
                        "-vf",
                        f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}",
                        "ref.png",
                    ],
                    temp,
                    control,
                )
                args += ["-i", "ref.png"]
                if video and "vace" in model.name.lower():
                    args += ["--vace-strength", strength]
                else:
                    args += ["--strength", strength]
            try:
                invoke(args, temp, control, 3600)
            except Problem as ex:
                if (
                    "device lost" in str(ex).lower()
                    or "errordevicelost" in str(ex).lower()
                ):
                    raise Problem(
                        "Vulkan device lost. Batch stopped. Choose smaller dimensions or a CPU build."
                    ) from ex
                raise
            if video:
                if sorted(p.name for p in temp.glob("frame_*.png")) != [
                    f"frame_{j:03}.png" for j in range(17)
                ]:
                    raise Problem("Expected 17 generated frames")
                invoke(
                    ff()
                    + [
                        "-framerate",
                        16,
                        "-i",
                        "frame_%03d.png",
                        "-f",
                        "lavfi",
                        "-i",
                        "anullsrc=r=48000:cl=stereo",
                        "-c:v",
                        "libx264",
                        "-pix_fmt",
                        "yuv420p",
                        "-crf",
                        16,
                        "-threads",
                        budget["threads"],
                        "-c:a",
                        "aac",
                        "-t",
                        17 / 16,
                        dest.name,
                    ],
                    temp,
                    control,
                )
                d = ed.new()
                d.update(
                    fps=16,
                    width=width,
                    height=height,
                    clips=[ed.clip(dest.name, duration=17 / 16)],
                )
                target_info(dest, d, control)
            else:
                info = ed.media(dest)
                if info[3:] != (width, height):
                    raise Problem("Output dimensions")
                invoke(
                    ff()
                    + ["-xerror", *source_options(dest), "-i", dest, "-f", "null", "-"],
                    temp,
                    control,
                )
            control.check()
            out = folder / f"Studio-{time.time_ns()}-{i+1}{dest.suffix}"
            settings = dict(
                backend=backend,
                prompt=text,
                seed=seed + i,
                steps=steps,
                size=size,
                reference=reference,
                strength=strength,
                model_sha256=record[2],
                engine_sha256=record[3],
                type="video" if video else "image",
            )
            if video:
                settings.update(
                    vae=video["vae"][2],
                    encoder=video["encoder"][2],
                    frames=17,
                    fps=16,
                    cfg=6,
                    shift=3,
                    sampler="euler",
                    disk_weights=disk_stream,
                )
            ed.atomic(temp / "recipe.json", settings)
            control.check()
            publish(dest, out)
            publish(temp / "recipe.json", out.with_suffix(".recipe.json"))
            results.append(out.name)
            notify((i + 1) / len(prompts))
    return results
