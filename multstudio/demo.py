"""A local animation fixture. Everything, including the wind, is procedural."""
import json
import math
from pathlib import Path
import random
import struct
import wave

from .project import read, run
from .render import ff, render

W, H = 640, 360
PALETTES = [
    ("2e375e", "df8190", "ffd490", "ffecbb", "b45b71", "743e64", "382948", "191c34"),
    ("16566e", "65bcbb", "ffe3aa", "fff0ba", "449496", "22646f", "17455a", "112739"),
    ("141836", "554680", "fe9578", "fff1cf", "814975", "463660", "232341", "0e1529"),
]


def frame(scene, t):
    pal = [bytes.fromhex(c) for c in PALETTES[scene]]
    pixels = bytearray()

    def span(y, left, right, color):
        left, right = max(0, int(left)), min(W, int(right))
        if left < right and 0 <= y < H:
            start = (y*W + left)*3
            pixels[start:start+(right-left)*3] = color*(right-left)

    def oval(cx, cy, rx, ry, c):
        for dy in range(-ry, ry+1):
            half = rx*math.sqrt(1-(dy/ry)**2)
            span(int(cy)+dy, cx-half, cx+half+1, c)

    for y in range(H):
        f = min(y/118, 1.999)
        a = int(f)
        pixels.extend(bytes(round(v+(w-v)*(f-a)) for v, w in zip(pal[a], pal[a+1]))*W)
    rnd = random.Random(72)
    if scene != 1:
        for i in range(84):
            span(i % 81, (x := rnd.randrange(W)), x+1+i%2, pal[3])
    sun = (292, 354, 303)[scene]
    oval(sun, (145-65*t, 92, 83+45*t)[scene], 50 if scene != 2 else 32,
         50 if scene != 2 else 32, pal[3])
    for i in range(12):
        x = (rnd.randrange(W)+t*(6+i)) % W
        y = 55 + i*11
        span(y, x, x+30+i*3, pal[2] if scene != 2 else pal[4])
    for layer in range(4):
        # A horizontal sweep across four independent ridgelines.
        for x in range(W):
            p = x + 17*t*(layer+1) + scene*307 + layer*130
            height = int(160+49*layer+24*math.sin(p*.015)+13*math.cos(p*.036)
                         + 6*math.sin(p*.079)+2*math.cos(p*.24))
            if layer >= 2:
                peak = int(p) % 17
                height -= (9-abs(peak-8))*(layer-1)
            count = H-height
            if count > 0:
                for channel in range(3):
                    pixels[(height*W+x)*3+channel::W*3] = pal[4+layer][channel:channel+1]*count
    for i in range(5):
        cx = 352+80*t+i*14
        cy = 98-18*t+11*math.sin(i*1.3)
        for dx in range(-6, 7):
            dy = -int(abs(dx)*(.15+.45*math.sin(13*t+i)))
            span(int(cy)+dy, cx+dx, cx+dx+2, pal[7])
    # Hot-air balloon with alternating fabric gores and a small suspended basket.
    cx, cy = int(252+106*t), int(122-28*t+6*math.sin(5*t))
    for k in range(2):
        for y in range(13):
            x = cx+(1-2*k)*(10-.3*y)
            span(cy+36+y, x, x+1.5, pal[7])
    for y in range(-36, 39):
        r = 34*math.sqrt(1-(y/41)**2)*(1-.009*y)
        if y < -29:
            r *= math.sqrt((y+37)/8)
        for scale, col in [(1,"b8333e"),(.78,"ffb150"),(.55,"f05535"),(.24,"ffe394")]:
            span(cy+y, cx-r*scale, cx+r*scale, bytes.fromhex(col))
    for y in range(8):
        span(cy+49+y, cx-8, cx+8, pal[7])
    return bytes(pixels)


def demo(folder, log=print):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    doc = {"version": 1, "mode": "both", "transition": "fade", "overlap": .5,
           "size": 540, "fit": "cover", "music": "wind.wav", "music_gain": .7,
           "normalize": False, "scenes": []}
    for i, caption in enumerate(["First light", "Above the valley", "Сумерки"]):
        log(caption)
        name = f"sky-{i+1}.mp4"
        doc["scenes"].append({"file": name, "caption": caption})
        raw = folder / f"frames-{i}.rgb"
        with raw.open("xb") as f:
            for n in range(75):
                f.write(frame(i, n/74))
        run(ff()+["-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", f"{W}x{H}",
                  "-framerate", "30", "-i", raw.name, "-c:v", "libx264", "-threads", "2",
                  "-crf", "16", "-pix_fmt", "yuv420p", name], cwd=folder)
        raw.unlink()  # only this invocation's intermediate file
    rng = random.Random(122)
    with wave.open(str(folder/"wind.wav"), "wb") as w:
        w.setparams((1, 2, 24000, 0, "NONE", "NONE"))
        samples, value = bytearray(), 0
        for n in range(72000):
            value = value*.971 + rng.uniform(-1, 1)
            envelope = math.sin(math.pi*n/72000)**2
            samples.extend(struct.pack("<h", int(value*520*envelope)))
        w.writeframes(samples)
    path = folder / "project.json"
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    render(read(path), folder/"exports", log=log)
