"""Compile typed clip fields. No file names or free text inside filter expressions."""

from .edit import length, validate, Problem
from .speech import serialize

PRESETS = {
    "fast": {},
    "balanced": dict(look="auto"),
    "high": dict(look="auto", sharpen=True),
    "maximum": dict(look="auto", denoise=True, sharpen=True, interpolate=True),
    "manual": {},
}


OPAQUE = {
    "yuv420p",
    "yuv422p",
    "yuv444p",
    "nv12",
    "yuv420p10le",
    "yuv422p10le",
    "yuvj420p",
    "yuvj422p",
    "rgb24",
    "bgr24",
}


def sequential(d, pixel_formats):
    if not pixel_formats:
        return []
    f = d["fps"]
    indices = sorted(
        (i for i, c in enumerate(d["clips"]) if c["track"] >= 0),
        key=lambda i: d["clips"][i]["at"],
    )
    edge = 0
    for i in indices:
        c = d["clips"][i]
        if (
            pixel_formats[i] not in OPAQUE
            or round(c["at"] * f) != edge
            or c.get("background", "solid") != "solid"
            or c.get("transition", "cut") != "cut"
            or c.get("matte")
            or c.get("fade_out")
            or c.get("opacity", 1) != 1
            or c.get("scale", 1) != 1
            or c.get("end_scale", 1) != 1
            or c.get("fit") != "cover"
            and any(c.get(k, 0.5) != 0.5 for k in ("x", "y", "end_x", "end_y"))
        ):
            return []
        end = round((c["at"] + c["duration"]) * f)
        if end <= edge:
            return []
        edge = end
    return indices if edge == round(length(d) * f) else []


def repeat_unit(d, pixels, infos, limit_mib):
    """Prove exact repetition before reusing a bounded set of decoded frames."""
    idx = sequential(d, pixels)
    if len(idx) < 2 or limit_mib <= 0:
        return None
    fps = d["fps"]
    signatures = []
    for i in idx:
        c = d["clips"][i]
        if infos[i][2] or c.get("lut") or c.get("loop"):
            return None
        start = c["at"] * fps
        end = (c["at"] + c["duration"]) * fps
        if max(abs(start - round(start)), abs(end - round(end))) > 1e-6:
            return None
        signatures.append(
            {k: v for k, v in c.items() if k not in ("at", "title", "track")}
        )
    for n in range(1, len(idx) // 2 + 1):
        if len(idx) % n or signatures[:n] * (len(idx) // n) != signatures:
            continue
        count = sum(round(d["clips"][i]["duration"] * fps) for i in idx[:n])
        if (
            count * int(d["width"] * d["height"] * 1.68 + 8192) > limit_mib * 2**20
            or count > 16000
        ):
            return None
        return n, count, len(idx) // n
    return None


def picture(c, w, h, fps, index=None, direct=False):
    span = c["duration"]
    first = round(c["at"] * fps)
    last = max(first + 1, round((c["at"] + span) * fps))
    start = c.get("start", 0)
    speed = c.get("speed", 1)
    tr = c.get("transition", "cut")
    s = 0.1 if c.get("freeze") else span * speed
    # First reset timestamps. Limit decoded frames before any temporal filter.
    chain = [
        f"trim=start={start:.7f}:duration={s:.7f}",
        f"setpts=(PTS-STARTPTS)/{speed}",
    ]
    if c.get("freeze"):
        chain += ["trim=end_frame=1", f"tpad=stop_mode=clone:stop_duration={span+.1}"]
    if c.get("reverse"):
        chain += ["reverse", "setpts=PTS-STARTPTS"]
    if c.get("stabilize"):
        chain.append("deshake=rx=16:ry=16:edge=mirror")
    if c.get("interpolate") and not c.get("freeze"):
        chain += [
            "tpad=stop_mode=clone:stop=3",
            f"minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:vsbmc=1",
        ]
    chain += [
        f"fps={fps}",
        f"tpad=stop_mode=clone:stop_duration={span}",
        f"trim=end_frame={last-first}",
        f"settb=1/{fps}",
        "setpts=N",
    ]
    chain += ["scale=trunc(iw*if(gt(sar\\,0)\\,sar\\,1)/2)*2:ih", "setsar=1"]
    if c.get("flip"):
        chain += ["hflip"]
    chain += {
        0: [],
        90: ["transpose=clock"],
        180: ["hflip", "vflip"],
        270: ["transpose=cclock"],
    }[c.get("rotate", 0)]
    if c.get("crop"):
        q = 1 - 2 * c["crop"]
        chain.append(f"crop=trunc(iw*{q}/2)*2:trunc(ih*{q}/2)*2")
    if c.get("denoise"):
        chain += ["hqdn3d=2:1.5:3:2"]
    if c.get("flicker"):
        chain += ["deflicker=size=5"]
    look = c.get("look", "neutral")
    chain += dict(
        neutral=[],
        auto=["normalize=smoothing=8:strength=0.28"],
        warm=["colorbalance=rm=.1:bm=-.08"],
        cool=["colorbalance=bm=.1:rm=-.07"],
        mono=["hue=s=0"],
        cinema=["eq=contrast=1.09:saturation=.83", "colorbalance=bs=.09:rh=.08"],
        restore=["hqdn3d", "deflicker", "normalize=strength=.4"],
    )[look]
    if (
        c.get("brightness", 0)
        or c.get("contrast", 1) != 1
        or c.get("saturation", 1) != 1
    ):
        chain += [
            f"eq=brightness={c.get('brightness',0)}:contrast={c.get('contrast',1)}:saturation={c.get('saturation',1)}"
        ]
    if c.get("warmth"):
        chain += [f"colorbalance=rm={c['warmth']*.25}:bm={-c['warmth']*.25}"]
    if c.get("lut") and index is not None:
        chain += [f"lut3d=file=grade{index}.cube"]
    if c.get("sharpen"):
        chain += ["unsharp=5:5:0.5:5:5:0"]
    if tr == "blur":
        chain += ["gblur=sigma=6:enable=lt(t\\,0.12)"]
    sc = c.get("scale", 1)
    z = c.get("end_scale", sc)
    ww = max(2, round(w * sc / 2) * 2)
    hh = max(2, round(h * sc / 2) * 2)
    x = c.get("x", 0.5)
    y = c.get("y", 0.5)

    def expr(k, v):
        pts = c.get("focus")
        if pts:
            j = 1 if k == "x" else 2
            # Bounded piecewise linear motion. Numeric keys have been validated.
            parts = [f"{pts[0][j]:.9f}"]
            for a, b in zip(pts, pts[1:]):
                parts.append(
                    f"({b[j]-a[j]:.9f})*clip((t/{span}-{a[0]:.9f})/{b[0]-a[0]:.9f},0,1)"
                )
            return "'(" + "+".join(parts) + ")'"
        return f"({v}+({c.get('end_'+k,v)-v})*t/{span})"

    if c.get("fit") == "cover":
        chain += [
            f"scale={ww}:{hh}:force_original_aspect_ratio=increase:force_divisible_by=2",
            f"crop={ww}:{hh}:(iw-ow)*{expr('x',x)}:(ih-oh)*{expr('y',y)}",
        ]
    else:
        chain += [
            f"scale={ww}:{hh}:force_original_aspect_ratio=decrease:force_divisible_by=2"
        ]
    if direct:
        if c.get("fit") != "cover":
            chain += [f"pad={ww}:{hh}:(ow-iw)/2:(oh-ih)/2:color=0x10131c"]
        chain += ["setsar=1", "format=yuv420p"]
        return ",".join(chain), None
    chain += ["setsar=1", "format=yuva420p"]
    if c.get("background") == "green":
        chain += ["chromakey=0x00ff00:.16:.08"]
    if tr == "zoom" or z != sc:
        if c.get("fit") != "cover":
            chain += [f"pad={ww}:{hh}:(ow-iw)/2:(oh-ih)/2:color=black@0"]
        zoom = 1.12 if tr == "zoom" and z == sc else z / sc
        origin, distance = (1, zoom - 1) if zoom >= 1 else (1 / zoom, 1 - 1 / zoom)
        chain += [
            f"zoompan=z='{origin}+({distance})*on/{max(1,round(span*fps)-1)}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={ww}x{hh}:fps={fps}",
            "format=yuva420p",
        ]
    if c.get("opacity", 1) != 1:
        chain += [f"colorchannelmixer=aa={c['opacity']}"]
    fade = c.get("fade", 0)
    if fade and tr != "cut":
        if tr in ("black", "white"):
            chain += [f"fade=t=in:d={fade}:color={tr}"]
        elif tr in ("circleopen", "wipeleft"):
            limit = "hypot(X-W/2,Y-H/2)/hypot(W/2,H/2)" if tr == "circleopen" else "X/W"
            chain += [
                f"geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':a='alpha(X,Y)*lte({limit},T/{fade})'"
            ]
        elif tr not in ("slideleft", "slideright"):
            chain += [f"fade=t=in:d={fade}:alpha=1"]
    if c.get("fade_out"):
        chain += [
            f"fade=t=out:st={max(0,span-c['fade_out'])}:d={c['fade_out']}:alpha=1"
        ]
    at = c["at"]
    chain += [f"settb=1/{fps}", f"setpts=N+{first}"]
    px = f"(W-w)*({x}+({c.get('end_x',x)-x})*(t-{at})/{span})"
    py = f"(H-h)*({y}+({c.get('end_y',y)-y})*(t-{at})/{span})"
    if tr in ("slideleft", "slideright") and fade:
        px += ("+" if tr == "slideleft" else "-") + f"W*max(0,1-(t-{at})/{fade})"
    return (
        ",".join(chain),
        f"overlay=x='{px}':y='{py}':eof_action=pass:repeatlast=0:enable='gte(t,{(first-0.1)/fps})*lt(t,{(last-0.1)/fps})'",
    )


def _tones(spans):
    """Balanced sample-index lookup. Values come only from validated numbers."""

    def tree(lo, hi):
        if hi <= lo:
            return "val(ch)"
        middle = (lo + hi) // 2
        a, b = [round(t * 48000) for t in spans[middle]]
        wave = f"0.16*sin(2*PI*900*(n-{a})/48000)*min(1,min(n-{a},{b-1}-n)/180)"
        return (
            f"if(lt(n,{a}),{tree(lo,middle)},"
            f"if(lt(n,{b}),{wave},{tree(middle+1,hi)}))"
        )

    if not spans:
        return ""
    return f"aeval=exprs='{tree(0,len(spans))}':channel_layout=same"


def audio(c):
    speed = c.get("speed", 1)
    dur = c["duration"]
    a = [
        f"atrim=start={c.get('start',0)}:duration={dur*speed}",
        "asetpts=PTS-STARTPTS",
        "aresample=48000",
        "aformat=sample_fmts=fltp:channel_layouts=stereo",
    ]
    if c.get("reverse"):
        a += ["areverse"]
    if speed != 1:
        a += [f"atempo={speed**.5}", f"atempo={speed**.5}"]
    if c.get("voice"):
        a += [
            "highpass=f=82",
            # At 48 kHz afftdn delays audio by two 600-sample hops. Flush
            # its final partial window before removing the leading latency.
            "apad=pad_len=2400",
            "afftdn=nf=-28",
            f"atrim=start_sample=1200:end_sample={1200+round(dur*48000)}",
            "asetpts=PTS-STARTPTS",
            "acompressor=threshold=.15:ratio=2:attack=10:release=200",
        ]
    a += [f"volume={c.get('gain',1)}"]
    if c.get("fade"):
        a += [f"afade=t=in:d={c['fade']}"]
    if c.get("fade_out"):
        a += [f"afade=t=out:st={max(0,dur-c['fade_out'])}:d={c['fade_out']}"]
    # Audio-only ramps leave transitions and video frames unchanged.
    ramp = min(0.005, dur / 4)
    if c.get("soft_start") and not c.get("fade"):
        a += [f"afade=t=in:d={ramp}"]
    if c.get("soft_end") and not c.get("fade_out"):
        a += [f"afade=t=out:st={dur-ramp}:d={ramp}"]
    a += [f"adelay={round(48000*c['at'])}S:all=1"]
    return ",".join(a)


def compile_graph(
    d,
    infos,
    temp,
    burn=True,
    audio_only=False,
    gif=False,
    pixel_formats=None,
    pieces=None,
    repetitions=None,
):
    validate(d)
    w, h, f = d["width"], d["height"], d["fps"]
    frames = round(length(d) * f)
    sec = frames / f
    if frames < 1:
        raise Problem("Empty timeline")
    parts = []
    alt = d.get("captions_alt", {})
    cues = list(d.get("cues", [])) if alt.get("active_visible", True) else []
    voices = []
    music = []
    cuts = sequential(d, pixel_formats) if not audio_only else []
    extras = {
        i: len(infos) + j
        for j, i in enumerate(i for i in (pieces or {}) if infos[i][2])
    }
    if repetitions:
        cuts = cuts[: repetitions[0]]
    if not audio_only and not cuts:
        parts.append(f"color=c=0x10131c:s={w}x{h}:r={f}:d={sec+.1}[bg]")
    cur = "bg"
    for i in sorted(
        range(len(infos)), key=lambda i: (d["clips"][i]["track"], d["clips"][i]["at"])
    ):
        c = d["clips"][i]
        at = c["at"]
        end = at + c["duration"]
        if c.get("title"):
            cues.append([at, end, c["title"]])
        if cuts and c["track"] >= 0:
            if i not in cuts:
                continue
            if pieces and i in pieces:
                chain = f"settb=1/{f},setpts=N"
            else:
                chain, _ = picture(c, w, h, f, i, True)
            parts.append(f"[{extras.get(i,i)}:v:0]{chain}[cut{i}]")
        elif c["track"] >= 0 and not audio_only:
            src = f"{i}:v:0"
            if c.get("background") == "blur":
                parts += [f"[{src}]split[main{i}][aux{i}]"]
                chain, ov = picture(dict(c, fit="cover", scale=1, end_scale=1), w, h, f)
                parts += [
                    f"[aux{i}]{chain},gblur=sigma=25[soft{i}]",
                    f"[{cur}][soft{i}]{ov}[back{i}]",
                ]
                src = f"main{i}"
                cur = f"back{i}"
            chain, ov = picture(c, w, h, f, i)
            parts.append(f"[{src}]{chain}[a{i}v]")
            if c.get("matte"):
                from .brush_map import compose

                compose(parts, temp, i, c, cur, ov, w, h, f, frames)
            else:
                parts.append(f"[{cur}][a{i}v]{ov}[m{i}]")
            cur = f"m{i}"
        if infos[i][2] and not gif and not c.get("freeze") and c.get("gain", 1) > 0:
            parts.append(f"[{i}:a:0]" + audio(c) + f"[s{i}]")
            (music if c["track"] < 0 and not c.get("voice") else voices).append(
                f"[s{i}]"
            )
    if not audio_only:
        if cuts:
            parts.append(
                "".join(f"[cut{i}]" for i in cuts)
                + f"concat=n={len(cuts)}:v=1:a=0[sequence]"
            )
            cur = "sequence"
            if repetitions:
                _, count, times = repetitions
                parts.append(
                    f"[sequence]settb=1/{f},setpts=N,loop=loop={times-1}:size={count}:start=0[repeated]"
                )
                cur = "repeated"
        vf = [f"trim=end_frame={frames}", f"settb=1/{f}", "setpts=N"]
        if burn and cues:
            (temp / "titles.ass").write_text(
                serialize(cues, "ass", d), encoding="utf-8-sig"
            )
            vf += ["ass=titles.ass"]
        if burn and alt.get("second_visible") and alt.get("cues"):
            # Never include the primary word marks in the secondary ASS track.
            layout = dict(d, cues=alt["cues"], words=alt["words"])
            if cues:
                layout["align"] = 2 if d.get("align", 2) == 8 else 8
            (temp / "alternate.ass").write_text(
                serialize(alt["cues"], "ass", layout), encoding="utf-8-sig"
            )
            vf += ["ass=alternate.ass"]
        vf += ["format=yuv420p"]
        parts.append(f"[{cur}]" + ",".join(vf) + "[picture]")
    if not gif:

        def mix(seq, name):
            parts.append(
                "".join(seq)
                + f"amix=inputs={len(seq)}:normalize=0:duration=longest,apad,atrim=duration={sec}[{name}]"
            )

        if voices and music and d.get("duck"):
            mix(voices, "speech")
            mix(music, "music")
            parts += [
                "[speech]asplit[side][direct]",
                "[music][side]sidechaincompress=threshold=0.025:ratio=7:attack=10:release=300[bed]",
            ]
            mix(["[direct]", "[bed]"], "mix")
        elif voices or music:
            mix(voices + music, "mix")
        else:
            parts += [f"anullsrc=r=48000:cl=stereo:d={sec}[mix]"]
        level = (
            "loudnorm=I=-16:LRA=9:TP=-1.5,"
            if d.get("normalize") and sec >= 3 and (voices or music)
            else "alimiter=limit=0.95:latency=1:level=0,"
        )
        parts += [
            "[mix]"
            + level
            + f"aresample=48000,apad,atrim=end_sample={round(sec*48000)}"
            + ("," + _tones(d["tones"]) if d.get("tones") else "")
            + "[sound]"
        ]
    return ";".join(parts)
