"""Build a filter graph from validated values and publish verified outputs."""
from pathlib import Path
import os
import re
import shutil
import tempfile

from .project import FPS, STILL, ENGINES, Problem, binary, run, probe, source_options

CODECS = {"cpu": "libx264", "nvenc": "h264_nvenc", "qsv": "h264_qsv",
          "amf": "h264_amf", "videotoolbox": "h264_videotoolbox"}


def ff():
    return [binary("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-n"]


def encoder(choice):
    if choice not in ENGINES:
        raise Problem("Unknown encoder")
    if choice == "cpu":
        return "cpu"
    candidates = list(CODECS)[1:] if choice == "auto" else [choice]
    for key in candidates:
        try:
            run(ff() + ["-f", "lavfi", "-i", "color=s=640x360", "-frames:v", "1",
                        "-c:v", CODECS[key], "-f", "null", "-"], timeout=12)
            return key
        except Problem:
            continue
    if choice != "auto":
        raise Problem(f"{choice} unavailable. Choose CPU or auto")
    return "cpu"


def stamp(n):
    ms = round(1000 * n / FPS)
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def captions(plan):
    if plan.srt:
        if plan.srt.stat().st_size > 2000000:
            raise Problem("SRT exceeds 2 MB")
        raw = plan.srt.read_text(encoding="utf-8-sig").strip()
        if not re.search(r"(?m)^\d{2}:\d\d:\d\d,\d{3} --> \d{2}:\d\d:\d\d,\d{3}", raw):
            raise Problem("Invalid SubRip timecodes")
        return raw + "\n"
    cues, cursor = [], 0
    for i, shot in enumerate(plan.shots):
        a = cursor + (plan.overlap // 2 if i else 0)
        b = cursor + shot.length - (plan.overlap - plan.overlap // 2
                                    if i + 1 < len(plan.shots) else 0)
        if shot.caption.strip():
            line = " ".join(shot.caption.split()).translate(str.maketrans("<>{}\\", "‹›()／"))
            cues.append(f"{len(cues)+1}\n{stamp(a)} --> {stamp(b)}\n{line}\n")
        cursor += shot.length - plan.overlap
    return "\n".join(cues)


def graph(plan, w, h, burn):
    chains = []
    for i, s in enumerate(plan.shots):
        if plan.fit == "cover":
            place = (f"scale={w}:{h}:force_original_aspect_ratio=increase:"
                     f"force_divisible_by=2,crop={w}:{h}:(iw-ow)*{s.x}:(ih-oh)*{s.y}")
        else:
            place = (f"scale={w}:{h}:force_original_aspect_ratio=decrease:"
                     f"force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=0x101822")
        # Square pixels first, then an exact CFR clock for the transition filter.
        chains.append(f"[{i}:v:0]fps={FPS},trim=start_frame={s.start},setpts=PTS-STARTPTS,"
                      f"scale=trunc(iw*if(gt(sar\\,0)\\,sar\\,1)/2)*2:ih,setsar=1,{place},setsar=1,format=yuv420p,"
                      f"tpad=stop_mode=clone:stop_duration={s.length/FPS:.7f},"
                      f"trim=end_frame={s.length},settb=1/{FPS},setpts=N,fps={FPS}[v{i}]")
        audio = (f"[{i}:a:0]aresample=48000,atrim=start_sample={s.start*1600},"
                 f"asetpts=PTS-STARTPTS,volume={s.gain},apad" if s.sound and s.gain
                 else "anullsrc=r=48000:cl=stereo")
        chains.append(f"{audio},aformat=sample_fmts=fltp:sample_rates=48000:"
                      f"channel_layouts=stereo,atrim=end_sample={s.length*1600},"
                      f"asetpts=N/SR/TB[a{i}]")
    v, a, end = "v0", "a0", plan.shots[0].length
    for i, s in enumerate(plan.shots[1:], 1):
        if plan.overlap:
            seconds = plan.overlap / FPS
            offset = (end - plan.overlap) / FPS
            chains += [f"[{v}][v{i}]xfade=transition={plan.effect}:duration={seconds:.7f}:"
                       f"offset={offset:.7f},settb=1/{FPS},setpts=N,fps={FPS}[j{i}]",
                       f"[{a}][a{i}]acrossfade=ns={plan.overlap*1600}[b{i}]"]
        else:
            chains += [f"[{v}][v{i}]concat=n=2:v=1:a=0[j{i}]",
                       f"[{a}][a{i}]concat=n=2:v=0:a=1[b{i}]"]
        v, a = f"j{i}", f"b{i}"
        end += s.length - plan.overlap
    if plan.music:
        chains += [f"[{len(plan.shots)}:a:0]aresample=48000,volume={plan.bed},"
                   f"atrim=end_sample={end*1600},afade=t=out:st={max(0,end/FPS-.6):.6f}:d=0.6[bed]",
                   f"[{a}][bed]amix=inputs=2:duration=first:normalize=0[mix]"]
        a = "mix"
    level = ""
    if plan.normalize and (plan.music or any(s.sound and s.gain for s in plan.shots)):
        # Very short or fully silent audio cannot sustain a loudness window.
        level = ("loudnorm=I=-16:LRA=9:TP=-1.5,"
                 "aeval='if(isnan(val(ch))+isinf(val(ch)),0,val(ch))':c=same,"
                 if end >= 3*FPS else "alimiter=limit=0.84:level=0:latency=1,")
    chains.append(f"[{a}]{level}aresample=48000,apad,atrim=end_sample={end*1600}[sound]")
    sub = ""
    if burn:
        sub = (",subtitles=filename=caption.srt:force_style='FontSize=17,Outline=1,"
               "Shadow=0,MarginV=24,Alignment=2,OutlineColour=&H30101010'")
    chains.append(f"[{v}]settb=1/{FPS},setpts=N,tpad=stop_mode=clone:stop=1,"
                  f"trim=end_frame={end}{sub}[picture]")
    return ";".join(chains)


def publish(source, target):
    """Exclusive creation also protects files added after preflight."""
    try:
        os.link(source, target)
    except FileExistsError:
        raise
    except OSError:
        with target.open("xb") as dst, source.open("rb") as src:
            shutil.copyfileobj(src, dst)


def verify(file, dims, frames):
    info = probe(file, refresh=True)
    streams = info.get("streams", [])
    v = next((x for x in streams if x["codec_type"] == "video"), {})
    a = next((x for x in streams if x["codec_type"] == "audio"), {})
    if ((v.get("width"), v.get("height")) != dims or int(v.get("nb_frames", 0)) != frames
            or abs(float(a.get("duration", 0)) - frames/FPS) > .08):
        raise Problem("Export failed frame count, size or audio duration check")


def render(plan, folder, device="cpu", clean=False, log=print):
    folder = Path(folder).resolve()
    sub = captions(plan)
    outputs = {}
    if sub:
        outputs["caption.srt"] = None
    for mode, dims in plan.dimensions().items():
        outputs[mode+".mp4"] = (dims, bool(sub))
        if sub and clean:
            outputs[mode+"-clean.mp4"] = (dims, False)
    folder.mkdir(exist_ok=True, parents=True)
    for name in outputs:
        if os.path.lexists(folder / name):
            raise Problem(f"Output already exists: {name}. Choose a new folder")
    selected = encoder(device)
    args = ff() + ["-filter_complex_threads", "2"]
    for s in plan.shots:
        args += ["-threads", "2", *source_options(s.file)]
        if s.file.suffix.lower() in STILL:
            args += ["-loop", "1", "-framerate", str(FPS)]
        args += ["-i", str(s.file)]
    if plan.music:
        args += ["-stream_loop", "-1", *source_options(plan.music), "-i", str(plan.music)]
    # Keep user paths and text outside filter expressions, including on Windows.
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        tmp = Path(temp)
        if sub:
            (tmp / "caption.srt").write_text(sub, encoding="utf-8")
        for name, spec in outputs.items():
            if not spec:
                continue
            dims, burn = spec
            command = args + ["-filter_complex", graph(plan, *dims, burn),
                              "-map", "[picture]", "-map", "[sound]", "-map_metadata", "-1",
                              "-map_chapters", "-1", "-pix_fmt", "yuv420p", "-r", str(FPS),
                              "-c:a", "aac", "-b:a", "160k", "-ac", "2", "-movflags", "+faststart"]
            log(f"{name} · {dims[0]}×{dims[1]} · {plan.frames/FPS:.2f}s · {selected}")
            opts = ["-preset", "veryfast", "-crf", "19", "-threads", "4"] if selected == "cpu" else ["-b:v", "8M"]
            run(command + ["-c:v", CODECS[selected], *opts, name], cwd=temp)
            verify(tmp / name, dims, plan.frames)
        for name in outputs:
            publish(tmp / name, folder / name)
    return [folder / x for x in outputs]
