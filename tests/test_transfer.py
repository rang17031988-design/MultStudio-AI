from pathlib import Path
import tempfile
import json
import hashlib
import unittest
import shutil
import subprocess
import stat
import sys
from unittest import mock
from multstudio import edit, transfer, output
from multstudio.project import Problem


class Transfer(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / "source"
        for name in ("Москва", "Kazan"):
            p = self.src / name
            p.mkdir(parents=True)
            (p / "one.mp4").write_bytes(name.encode("utf-8"))
        (self.src / "unused.txt").write_bytes(b"unreferenced")
        (self.src / "grade.cube").write_bytes(b"lut")
        self.d = dict(
            edit.new(),
            clips=[edit.clip("Москва/one.mp4", duration=1, lut="grade.cube")],
            cues=[[0, 1, "Кадр"]],
        )
        self.variant = dict(self.d, clips=[edit.clip("Kazan/one.mp4", duration=1)])

    def test_path_vs_handle_identity(self):
        from types import SimpleNamespace
        attrs = dict(st_ino=4, st_dev=42, st_size=88, st_mtime_ns=20, st_birthtime_ns=12)
        path_stat = SimpleNamespace(st_ctime_ns=12, **attrs)
        handle_stat = SimpleNamespace(st_ctime_ns=17, **attrs)
        with mock.patch.object(transfer.os, "name", "nt"):
            snapshot = transfer._identity(path_stat)
            self.assertEqual(snapshot, transfer._identity(handle_stat))
            handle_stat.st_mtime_ns += 1
            self.assertNotEqual(snapshot, transfer._identity(handle_stat))

    def test_handle_change_is_detected(self):
        with mock.patch.object(transfer, "_opened", side_effect=[12, 17]):
            with self.assertRaises(Problem):
                transfer._hash(self.src / "grade.cube", output.Control(), (0, 0, 3))

    def test_verify_moved_without_qt(self):
        path = transfer.collect(
            self.src, [self.d, self.variant], self.root, output.Control()
        )
        target = self.root / "Телефон"
        path.parent.rename(target)
        self.src.rename(self.root / "offline")
        path = target / "Project.json"
        progress = []
        report = transfer.verify(path, output.Control(), progress.append)
        self.assertEqual(report["files"], 3)
        self.assertEqual(report["bytes"], len("МоскваKazanlut".encode("utf-8")))
        self.assertEqual(report["variants"], 1)
        self.assertEqual(
            report["project_sha256"], hashlib.sha256(path.read_bytes()).hexdigest()
        )
        self.assertEqual(progress, sorted(progress))
        self.assertEqual(progress[-1], 1)
        subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "import sys; sys.modules['PySide6'] = None; "
                "from multstudio import transfer, cutlist, output, edit; "
                "assert transfer.verify(sys.argv[1], output.Control())['files'] == 3; "
                "assert len(edit.read_bundle(sys.argv[1])[1]) == 1",
                str(path),
            ],
            check=True,
            timeout=20,
        )

    def test_verify_detects_content_change_without_size_change(self):
        p = transfer.collect(
            self.src, [self.d, self.variant], self.root, output.Control()
        )
        file = p.parent / "Media/Kazan/one.mp4"
        file.write_bytes(b"abcde")
        with self.assertRaisesRegex(Problem, "Checksum mismatch.*Kazan"):
            transfer.verify(p, output.Control())
        file.write_bytes(b"")
        with self.assertRaisesRegex(Problem, "Size mismatch"):
            transfer.verify(p, output.Control())
        file.unlink()
        with self.assertRaisesRegex(Problem, "Cannot access"):
            transfer.verify(p, output.Control())

    def test_verify_cancel_in_stream_and_detect_mid_read_change(self):
        (self.src / "Москва/one.mp4").write_bytes(b"Z" * (2 * 1024 * 1024 + 19))
        path = transfer.collect(self.src, [self.d], self.root, output.Control())
        ctrl = output.Control()
        progress = []

        def stop(v):
            progress.append(v)
            ctrl.cancel()

        with self.assertRaises(output.Cancelled):
            transfer.verify(path, ctrl, stop)
        self.assertEqual(len(progress), 1)
        self.assertTrue(0 < progress[0] < 0.5)
        self.assertEqual(transfer.verify(path, output.Control())["files"], 2)

        def change(v):
            if v == 1:
                (path.parent / "Media/Москва/one.mp4").write_bytes(b"replaced")

        with self.assertRaisesRegex(Problem, "File changed"):
            transfer.verify(path, output.Control(), change)

    def test_exact_filename_for_case_sensitive_destination(self):
        path = transfer.collect(self.src, [self.d], self.root, output.Control())
        file = path.parent / "Media/Москва/one.mp4"
        intermediate = file.rename(file.with_name("temp.mp4"))
        intermediate.rename(file.with_name("ONE.mp4"))
        with self.assertRaisesRegex(Problem, "Filename mismatch|Cannot access"):
            transfer.verify(path, output.Control())

    def test_verify_rejects_replaced_manifest_while_reading(self):
        path = transfer.collect(self.src, [self.d], self.root, output.Control())
        index = path.parent / "MediaIndex.json"

        def change(v):
            if v == 1:
                index.write_bytes(index.read_bytes() + b"\n")

        with self.assertRaisesRegex(Problem, "File changed: MediaIndex.json"):
            transfer.verify(path, output.Control(), change)

    def test_verify_exact_manifest(self):
        p = transfer.collect(self.src, [self.d], self.root, output.Control())
        index = p.parent / "MediaIndex.json"
        data = json.loads(index.read_text(encoding="utf-8"))
        a, b = data["files"]
        for invalid in (
            dict(data, files=[a]),
            dict(data, files=[a, a, b]),
            dict(data, files=[dict(a, path="../../other.mp4"), b]),
            dict(data, files=[dict(a, bytes=True), b]),
            dict(data, version=True),
            dict(data, project_sha256="0" * 64),
            dict(data, files=[dict(a, sha256="x"), b]),
        ):
            index.write_text(json.dumps(invalid), encoding="utf-8")
            with self.subTest(invalid=invalid), self.assertRaises(Problem):
                transfer.verify(p, output.Control())
        index.write_text('{"files":[],"files":[]}', encoding="utf-8")
        with self.assertRaisesRegex(Problem, "Duplicate JSON"):
            transfer.verify(p, output.Control())
        index.write_text(json.dumps(data), encoding="utf-8")
        p.write_bytes(p.read_bytes() + b"\n")
        with self.assertRaisesRegex(Problem, "Project.json checksum"):
            transfer.verify(p, output.Control())

    def test_verify_rejects_rewritten_paths_even_with_matching_hash(self):
        p = transfer.collect(self.src, [self.d], self.root, output.Control())
        index = p.parent / "MediaIndex.json"
        data = json.loads(index.read_text(encoding="utf-8"))
        doc = edit.read_doc(p)
        for name in (
            "../x.mp4",
            "Media/../x.mp4",
            "Media/d:/x.mp4",
            "//host/x.mp4",
            "Media/x.mp4:stream",
            "Media/NUL.mp4",
            "Media/bad./a.mp4",
            "Media/clip?.mp4",
            "Media/ab\\c.mp4",
            "Media/" + "ё" * 130 + ".mp4",
        ):
            doc["clips"][0]["file"] = data["files"][0]["path"] = name
            p.write_text(json.dumps(doc), encoding="utf-8")
            data["project_sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
            index.write_text(json.dumps(data), encoding="utf-8")
            with self.subTest(name=name), self.assertRaisesRegex(
                Problem, "portable path|too long"
            ):
                transfer.verify(p, output.Control())

    def test_reparse_directory_rejected_before_hash(self):
        p = transfer.collect(self.src, [self.d], self.root, output.Control())
        media = p.parent / "Media"
        inspect = Path.lstat

        def fake_lstat(path):
            if path == media:
                return mock.Mock(st_mode=stat.S_IFDIR, st_file_attributes=1024)
            return inspect(path)

        with mock.patch.object(Path, "lstat", fake_lstat), mock.patch.object(
            transfer, "_hash", side_effect=AssertionError("unexpected media read")
        ):
            with self.assertRaisesRegex(Problem, "Linked path"):
                transfer.verify(p, output.Control())

    def test_portable_collision_before_copy(self):
        for a, b in (
            ("foo/a.mp4", "FOO/b.mp4"),
            ("a.mp4", "a.mp4/b.mp4"),
            ("e\u0301.mp4", "é.mp4"),
        ):
            d = dict(self.d, clips=[edit.clip(a), edit.clip(b)])
            with self.subTest(a=a), self.assertRaisesRegex(Problem, "Ambiguous"):
                transfer.collect(self.src, [d], self.root, output.Control())
        self.assertFalse(list(self.root.glob("MultStudio-*")))

    def test_shared_refs(self):
        src = dict(self.d, clips=self.d["clips"] * 2)
        p = transfer.collect(self.src, [self.d, src], self.root, output.Control())
        a, b, _ = edit.read_bundle(p)
        self.assertEqual(a["clips"] * 2, b[0]["clips"])
        self.assertEqual(
            len(
                json.loads((p.parent / "MediaIndex.json").read_text(encoding="utf8"))[
                    "files"
                ]
            ),
            2,
        )

    def test_move(self):
        path = transfer.collect(
            self.src, [self.d, self.variant], self.root, output.Control()
        )
        target = self.root / "Папка"
        path.parent.rename(target)
        a, b, old = edit.read_bundle(target / "Project.json")
        self.assertFalse(old)
        self.assertEqual(self.d["clips"][0]["file"], "Москва/one.mp4")
        self.assertEqual(b[0]["clips"][0]["file"], "Media/Kazan/one.mp4")
        self.assertEqual(a["clips"][0]["lut"], "Media/grade.cube")
        self.assertEqual(a["cues"], self.d["cues"])
        manifest = json.loads((target / "MediaIndex.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["files"]), 3)
        self.assertFalse(list(target.rglob("unused.txt")))
        for f in manifest["files"]:
            self.assertEqual(
                hashlib.sha256((target / f["path"]).read_bytes()).hexdigest(),
                f["sha256"],
            )

    def test_cancel_and_escape(self):
        ctrl = output.Control()
        with self.assertRaises(output.Cancelled):
            transfer.collect(
                self.src, [self.d], self.root, ctrl, lambda _: ctrl.cancel()
            )
        self.d["clips"][0]["file"] = "../one.mp4"
        (self.root / "one.mp4").write_bytes(b"outside")
        with self.assertRaises(Problem):
            transfer.collect(self.src, [self.d], self.root, output.Control())
        self.assertFalse(list(self.root.glob("MultStudio-*")))
        self.assertFalse(list(self.root.glob(".collect-*")))

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "Needs FFmpeg"
    )
    def test_export_after_relocation(self):
        for name, color in [("A", "red"), ("B", "green")]:
            p = self.src / name
            p.mkdir()
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color={color}:s=160x96:r=30:d=1",
                    "-threads",
                    "1",
                    str(p / "color.mp4"),
                ],
                check=True,
                timeout=20,
            )
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "sine=duration=2:frequency=650",
                str(self.src / "volume.wav"),
            ],
            check=True,
            timeout=20,
        )
        d = dict(
            edit.new(),
            clips=[
                edit.clip("A/color.mp4", 0, 1),
                edit.clip("B/color.mp4", 1, 1),
                edit.clip("volume.wav", 0, 2, -1),
            ],
            width=160,
            height=96,
            cues=[[0, 1, "Привет"], [1, 2, "Bye"]],
            size=16,
        )
        p = transfer.collect(self.src, [d], self.root, output.Control())
        self.src.rename(self.root / "offline")
        self.assertEqual(transfer.verify(p, output.Control())["files"], 3)
        out = self.root / "finished.mp4"
        output.export(p.parent, edit.read_doc(p), out, threads=1)
        raw = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,nb_frames",
                "-of",
                "json",
                str(out),
            ],
            timeout=20,
        )
        streams = {s["codec_type"]: s for s in json.loads(raw)["streams"]}
        self.assertEqual(int(streams["video"]["nb_frames"]), 60)
        self.assertIn("audio", streams)
