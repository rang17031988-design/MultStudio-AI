from pathlib import Path
import tempfile, unittest, subprocess, shutil
from multstudio import edit, filters, brush_map
from multstudio.output import export
from multstudio.project import Problem


class Brush(unittest.TestCase):
    def setUp(self):
        self.mask = dict(
            invert=False,
            reveal=0,
            softness=0,
            paths=[[False, 0.4, [[0.25, 0.25], [0.25, 0.75]]]],
        )
        self.doc = dict(
            edit.new(),
            fps=30,
            width=160,
            height=96,
            clips=[
                edit.clip("blue.png", 0, 2),
                edit.clip("red.png", 0.5, 1.5, track=1, matte=self.mask),
            ],
        )

    def test_paint_erase_invert(self):
        self.mask["paths"].append([True, 0.12, [[0.25, 0.5]]])
        w, h, px = brush_map.raster(self.mask, 160, 96)
        self.assertEqual(len(px), 160 * 96)
        self.assertEqual([px[w * i + 40] for i in [24, 48, 72]], [255, 0, 255])
        self.assertEqual(px[48 * w + 120], 0)
        self.mask["invert"] = True
        self.assertEqual(
            brush_map.raster(self.mask, 160, 96)[2], bytes(255 - p for p in px)
        )

    def test_reject_unsafe_and_invalid(self):
        for v in [
            dict(extra="a"),
            dict(invert=1),
            dict(paths=[[False, 0.2, [[0.5, 1.1]]]]),
            dict(paths=[[False, 0.2, [[0.5, 0.4]] * 4097]]),
            dict(reveal=float("nan")),
            dict(softness="0;movie"),
        ]:
            with self.assertRaises(Problem):
                edit.validate(
                    dict(
                        self.doc,
                        clips=[dict(self.doc["clips"][1], matte=dict(self.mask, **v))],
                    )
                )
        self.assertEqual(
            [],
            filters.sequential(
                dict(self.doc, clips=[dict(self.doc["clips"][1], at=0, track=0)]),
                ["yuv420p"],
            ),
        )

    def test_split_reveal_and_undo(self):
        self.mask.update(reveal=0.5)
        h = edit.History(self.doc)
        with self.assertRaises(Problem):
            h.split(1, 0.7)
        h.split(1, 1.3)
        self.assertNotIn("matte", h.doc["clips"][2])
        h.undo()
        self.assertEqual(h.doc, self.doc)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg")
    def test_mask_and_reveal_rgb_frames(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            for color, pix in [("blue", b"\0\0\xff"), ("red", b"\xff\0\0")]:
                subprocess.run(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-f",
                        "image2pipe",
                        "-c:v",
                        "ppm",
                        "-i",
                        "pipe:0",
                        "-frames:v",
                        "1",
                        "-threads",
                        "1",
                        str(folder / (color + ".png")),
                    ],
                    input=b"P6\n160 96\n255\n" + pix * (160 * 96),
                    check=True,
                    timeout=10,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            for sec in (0, 1.0):
                self.mask.update(reveal=sec, softness=0.02)
                target = folder / f"brush-{sec}.mp4"
                export(folder, self.doc, target, threads=1)
                frames = subprocess.check_output(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-threads",
                        "1",
                        "-i",
                        str(target),
                        "-f",
                        "rawvideo",
                        "-pix_fmt",
                        "rgb24",
                        "pipe:1",
                    ],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    timeout=30,
                )
                self.assertEqual(len(frames), 60 * 160 * 96 * 3)

                def rgb(frame, x):
                    i = ((frame * 96 + 48) * 160 + x) * 3
                    return tuple(frames[i : i + 3])

                self.assertGreater(rgb(10, 40)[2], 200)
                self.assertGreater(rgb(35, 40)[0], 200, rgb(35, 40))
                self.assertGreater(rgb(35, 128)[2], 200, rgb(35, 128))
                self.assertGreater(rgb(56, 128)[0 if sec else 2], 200, rgb(56, 128))
                self.assertGreater(rgb(15, 40)[2 if sec else 0], 200)
