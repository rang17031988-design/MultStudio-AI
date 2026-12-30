"""Two caption layers: project persistence, cuts, actual picture and audio."""

from array import array
import copy
import hashlib
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from multstudio import edit, output, transcript
from multstudio.caption_layers import configure, with_translation
from multstudio.project import Problem


RU, EN = "Русский", "English"


def timeline():
    return dict(
        edit.new(),
        width=320,
        height=180,
        fps=30,
        align=2,
        size=94,
        clips=[edit.clip("source.mp4", duration=0.8)],
        cues=[[0.1, 0.6, "Привет!"]],
        words=[[0.12, 0.56, "Привет!"]],
    )


def bilingual():
    # Edit the translation as the active track, then return to the original.
    translated = configure(timeline(), RU, EN, True, True, swap=True)
    translated.update(cues=[[0.2, 0.7, "Hello!"]], words=[[0.25, 0.64, "Hello!"]])
    return configure(translated, EN, RU, True, True, swap=True)


def tool(*args):
    return subprocess.run(
        output.ff() + list(map(str, args)),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=True,
        timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout


def markers(path):
    # Coherent projection over an integral number of cycles away from AAC padding.
    pcm = array(
        "h", tool("-i", path, "-vn", "-ac", 1, "-ar", 48000, "-f", "s16le", "pipe:1")
    )
    mid = pcm[9600:28800]
    if len(mid) != 19200:
        raise AssertionError("Truncated audio")

    def amplitude(hz):
        step = 2 * math.pi * hz / 48000
        x = sum(v * math.cos(step * i) for i, v in enumerate(mid))
        y = sum(v * math.sin(step * i) for i, v in enumerate(mid))
        return round(2 * math.hypot(x, y) / len(mid), 2)

    return [amplitude(600), amplitude(1200)]


def visible(path):
    video = tool(
        "-threads",
        1,
        "-i",
        path,
        "-an",
        "-threads",
        1,
        "-pix_fmt",
        "gray",
        "-f",
        "rawvideo",
        "pipe:1",
    )
    n = 320 * 180
    if len(video) != 24 * n:
        raise AssertionError("Wrong number or size of frames")
    upper, lower = [], []
    for i in range(24):
        frame = video[n * i : n * (i + 1)]
        for half, indices in [(frame[: n // 2], upper), (frame[n // 2 :], lower)]:
            if max(half) > 155:
                indices.append(i)
    return upper, lower


class CaptionLayers(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_creation_swap_undo_and_independent_changes(self):
        src = timeline()
        original = copy.deepcopy(src)
        history = edit.History(src)
        first = configure(src, RU, EN, True, False)
        self.assertEqual(
            first["captions_alt"],
            dict(
                active_name=RU,
                second_name=EN,
                active_visible=True,
                second_visible=False,
                cues=[],
                words=[],
            ),
        )
        history.set(first)
        history.set(configure(history.doc, RU, EN, True, False, swap=True))
        switched = copy.deepcopy(history.doc)
        alt = switched["captions_alt"]
        self.assertEqual((switched["cues"], switched["words"]), ([], []))
        self.assertEqual((alt["active_name"], alt["second_name"]), (EN, RU))
        self.assertEqual((alt["active_visible"], alt["second_visible"]), (False, True))
        self.assertEqual((alt["cues"], alt["words"]), (src["cues"], src["words"]))
        history.undo()
        self.assertEqual(history.doc, first)
        history.undo()
        self.assertEqual(history.doc, original)
        history.undo(True)
        history.undo(True)
        self.assertEqual(history.doc, switched)
        first["cues"][0][2] = "Изменено"
        first["words"][0][0] = 0.14
        self.assertEqual(src, original)

    def test_reopen_after_editing_both_tracks_and_hiding_one(self):
        src = bilingual()
        before = copy.deepcopy(src)
        file = self.root / "project.json"
        rev = edit.save(file, src)
        edited = configure(src, RU, EN, True, True, swap=True)
        edited.update(cues=[[0.22, 0.72, "Welcome!"]], words=[[0.24, 0.69, "Welcome!"]])
        updated = configure(edited, EN, RU, False, True, swap=True)
        updated.update(
            cues=[[0.11, 0.63, "Здравствуйте!"]], words=[[0.15, 0.59, "Здравствуйте!"]]
        )
        variant = configure(updated, RU, EN, False, True)
        edit.save(file, updated, replace=True, variants=[variant], expected=rev)
        loaded, versions, _ = edit.read_bundle(file)
        self.assertEqual(loaded, updated)
        self.assertEqual(versions, [variant])
        self.assertEqual(loaded["cues"], [[0.11, 0.63, "Здравствуйте!"]])
        self.assertEqual(loaded["words"], [[0.15, 0.59, "Здравствуйте!"]])
        self.assertEqual(
            loaded["captions_alt"],
            dict(
                active_name=RU,
                second_name=EN,
                active_visible=True,
                second_visible=False,
                cues=[[0.22, 0.72, "Welcome!"]],
                words=[[0.24, 0.69, "Welcome!"]],
            ),
        )
        self.assertEqual(edit.read_doc(self.root / "project.json.backup"), before)
        self.assertEqual(src, before)

    def test_splice_retimes_hidden_words_and_omits_middle_phrase(self):
        doc = bilingual()
        doc["clips"][0]["duration"] = 6
        alt = doc["captions_alt"]
        alt["second_visible"] = False
        for track, lines in [
            (doc, ["Раз.", "Два.", "Три."]),
            (alt, ["One.", "Two.", "Three."]),
        ]:
            track["cues"] = [[i, i + 1, line] for i, line in zip((1, 2, 4), lines)]
            track["words"] = [
                [i + 0.1, i + 0.8, line] for i, line in zip((1, 2, 4), lines)
            ]
        saved = copy.deepcopy(doc)
        result = transcript.splice(doc, [(1, 2), (4, 5)])
        self.assertEqual(edit.length(result), 2)
        self.assertFalse(result["captions_alt"]["second_visible"])
        for layer, a, b in [
            (result, "Раз.", "Три."),
            (result["captions_alt"], "One.", "Three."),
        ]:
            self.assertEqual(layer["cues"], [[0, 1, a], [1, 2, b]])
            self.assertEqual(layer["words"], [[0.1, 0.8, a], [1.1, 1.8, b]])
        self.assertEqual(doc, saved)

    def test_translation_keeps_source_and_never_replaces_existing_track(self):
        src = timeline()
        original = copy.deepcopy(src)
        cues = [[0.1, 0.7, "Hello!"]]
        translated = with_translation(src, cues, RU, EN)
        self.assertEqual(translated["cues"], cues)
        self.assertEqual(translated["words"], [])
        self.assertEqual(
            translated["captions_alt"],
            dict(
                active_name=EN,
                second_name=RU,
                active_visible=True,
                second_visible=False,
                cues=src["cues"],
                words=src["words"],
            ),
        )
        cues[0][-1] = "Edited"
        self.assertEqual(translated["cues"][0][-1], "Hello!")
        with self.assertRaises(Problem):
            with_translation(translated, cues, EN, RU)
        self.assertEqual(src, original)

    def test_corrupt_hidden_track_rejected(self):
        for key, value in (
            ("second_visible", "false"),
            ("cues", [[0.6, 0.1, "X"]]),
            ("words", [[0.8, 0.1, "x"]]),
        ):
            with self.subTest(key=key):
                doc = bilingual()
                doc["captions_alt"].update(second_visible=False)
                doc["captions_alt"][key] = value
                with self.assertRaises(Problem):
                    edit.validate(doc)

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg needed"
    )
    def test_real_bilingual_export_single_language_dub_and_clean(self):
        src, dub = self.root / "source.mp4", self.root / "dub.wav"
        tool(
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x180:r=30:d=0.8",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=600:sample_rate=48000:duration=0.8",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-threads",
            1,
            "-ac",
            2,
            "-c:a",
            "aac",
            src,
        )
        tool(
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=1200:sample_rate=48000:duration=0.8",
            "-c:a",
            "pcm_s16le",
            "-ac",
            2,
            dub,
        )

        def hashes():
            return [hashlib.sha256(p.read_bytes()).hexdigest() for p in (src, dub)]

        previous = hashes()
        doc = bilingual()
        saved = copy.deepcopy(doc)
        alt = configure(doc, RU, EN, False, True)
        alt.update(cues=[], words=[])
        meta = edit.inspect_source(src)[1]
        self.assertTrue(
            output.remuxable(dict(timeline(), cues=[], words=[]), meta, "mp4", "h264")
        )
        self.assertFalse(output.remuxable(alt, meta, "mp4", "h264"))
        hidden = configure(doc, RU, EN, False, False)
        dubbed = configure(doc, RU, EN, False, True, swap=True)
        dubbed["clips"] = [
            dict(dubbed["clips"][0], gain=0),
            edit.clip(dub.name, duration=0.8, track=-1),
        ]
        self.metrics = {}
        for name, version in [
            ("both", doc),
            ("dubbed", dubbed),
            ("hidden", hidden),
            ("clean", doc),
            ("alt", alt),
        ]:
            with self.subTest(version=name):
                out = self.root / (name + ".mp4")
                trace = {}
                output.export(
                    self.root,
                    version,
                    out,
                    original=True,
                    clean=name == "clean",
                    threads=1,
                    device="cpu",
                    trace=trace,
                )
                top, bottom = visible(out)
                tones = markers(out)
                self.metrics[name] = dict(
                    top=top, bottom=bottom, signal=tones, route=trace["route"]
                )
                if name in ("both", "dubbed", "alt"):
                    self.assertNotEqual(trace["route"], "remux")
                if name == "both":
                    self.assertEqual(top, list(range(6, 21)))
                    self.assertEqual(bottom, list(range(3, 18)))
                elif name in ("hidden", "clean"):
                    self.assertEqual((top, bottom), ([], []))
                else:
                    self.assertEqual(top + bottom, list(range(6, 21)))
                    self.assertFalse(top and bottom)
                wanted, muted = tones[::-1] if name == "dubbed" else tones
                self.assertGreater(wanted, 1000)
                self.assertLess(muted, wanted * 0.03)
        self.assertEqual(doc, saved)
        self.assertEqual(hashes(), previous)
