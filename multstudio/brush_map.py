"""Canvas-space brush paths, independent of Qt and filesystem input."""

import math
from .project import Problem, number

MAX_POINTS = 4096
MAX_STROKES = 128


def validate(data):
    def require(ok):
        if not ok:
            raise Problem("Некорректная маска / Invalid painted matte")

    require(
        isinstance(data, dict)
        and set(data) == {"invert", "reveal", "softness", "paths"}
    )
    require(type(data["invert"]) is bool)
    number(data["reveal"], 0, 10, "Reveal duration")
    number(data["softness"], 0, 0.12, "Mask feather")
    paths = data["paths"]
    require(isinstance(paths, list) and 1 <= len(paths) <= MAX_STROKES)
    count = 0
    for stroke in paths:
        require(isinstance(stroke, list) and len(stroke) == 3)
        erase, diameter, points = stroke
        require(type(erase) is bool)
        number(diameter, 0.005, 1, "Brush size")
        require(isinstance(points, list) and len(points) > 0)
        count += len(points)
        require(count <= MAX_POINTS)
        for xy in points:
            require(isinstance(xy, list) and len(xy) == 2)
            for v in xy:
                number(v, 0, 1, "Brush point")
    return data


def raster(data, width, height):
    """Scan-convert round ended strokes to a bounded 8-bit coverage/order map."""
    validate(data)
    scale = min(1.0, 768 / max(width, height))
    w, h = max(2, round(width * scale)), max(2, round(height * scale))
    pix = bytearray(w * h)
    animate = data["reveal"] > 0
    total = sum(not erase for erase, _, points in data["paths"])
    pos = 0
    for erase, diam, points in data["paths"]:
        r = max(0.7, diam * min(w, h) / 2)
        x, y = points[0][0] * (w - 1), points[0][1] * (h - 1)
        # A soft horizontal sweep within each stroke keeps the reveal
        # independent of mouse sampling frequency.
        ramp = (
            bytes(
                255 - round(200 * (pos + xpos / w) / max(1, total)) for xpos in range(w)
            )
            if animate and not erase
            else None
        )
        if not erase:
            pos += 1
        for u, v in points:
            x2, y2 = u * (w - 1), v * (h - 1)
            # Later strokes reveal later. Unpainted areas are the last to open.
            color = bytes([0 if erase else 255])
            dx, dy = x2 - x, y2 - y
            # At any scan row, the capsule spans the two end caps and
            # intersections with its parallel side segments.
            off = math.hypot(dx, dy) * r
            for row in range(
                max(0, math.ceil(min(y, y2) - r)),
                min(h, math.floor(max(y, y2) + r) + 1),
            ):
                xs = []
                for a, b in ((x, y), (x2, y2)):
                    sq = r * r - (row - b) ** 2
                    if sq >= 0:
                        z = math.sqrt(sq)
                        xs.extend((a - z, a + z))
                if abs(dy) > 1e-8:
                    for side in (-off, off):
                        px = x + (dx * (row - y) + side) / dy
                        if (
                            -1e-6
                            <= (px - x) * dx + (row - y) * dy
                            <= dx * dx + dy * dy + 1e-6
                        ):
                            xs.append(px)
                if xs:
                    left = max(0, math.ceil(min(xs)))
                    right = min(w, 1 + math.floor(max(xs)))
                    if right > left:
                        pix[row * w + left : row * w + right] = (
                            ramp[left:right] if ramp else color * (right - left)
                        )
            x, y = x2, y2
    if data["invert"]:
        pix = pix.translate(bytes(range(255, -1, -1)))
    return w, h, bytes(pix)


def compose(parts, folder, i, clip, cur, overlay, width, height, fps, frames):
    """Use only internally generated, fixed names. No user-supplied FFmpeg expressions."""
    data = clip["matte"]
    w, h, pix = raster(data, width, height)
    name = f"brush{i}.pgm"
    (folder / name).write_bytes(f"P5\n{w} {h}\n255\n".encode("ascii") + pix)
    chain = [f"movie={name}:dec_threads=1", "format=gray"]
    if data["softness"]:
        chain.append(f"gblur=sigma={max(.1,min(w,h)*data['softness']):.5f}")
    # Only the reveal needs time-varying mask frames. Hold first/last
    # coverage around it so a clip beginning later cannot shift frame zero.
    first = round(clip["at"] * fps)
    reveal = min(round(data["reveal"] * fps), round(clip["duration"] * fps))
    if data["reveal"] and reveal < 2:
        chain.append("lut=y=255")
    if reveal >= 2:
        chain.extend(
            (
                f"tpad=stop_mode=clone:stop={reveal-1}",
                f"geq=lum='255*clip(1.12*N/{reveal-1}-(1-lum(X,Y)/255),0,0.12)/0.12':interpolation=nearest",
                f"tpad=start_mode=clone:start={first}:stop_mode=clone:stop={max(0,frames-first-reveal)}",
            )
        )
    else:
        chain.append(f"tpad=stop_mode=clone:stop={frames-1}")
    chain.extend(
        (
            f"settb=1/{fps}",
            "setpts=N",
            f"scale={width}:{height}:flags=bilinear",
            "format=gray",
            "split",
        )
    )
    parts.extend(
        (
            f"[{cur}]split[old{i}][bottom{i}]",
            f"[bottom{i}][a{i}v]{overlay},format=yuv420p[new{i}]",
            ",".join(chain) + f"[y{i}][uv{i}]",
            f"[uv{i}]scale={width//2}:{height//2}:flags=area,format=gray,split[u{i}][v{i}]",
            f"[y{i}][u{i}][v{i}]mergeplanes=format=yuv420p:map1s=1:map2s=2[weight{i}]",
            f"[old{i}][new{i}][weight{i}]maskedmerge[m{i}]",
        )
    )
