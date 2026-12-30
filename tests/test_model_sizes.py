"""Reference download sizes are independent of network and local user filenames."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from multstudio import model_sizes as sizes, resources, speech


class Downloads(unittest.TestCase):
    def test_reference_totals(self):
        expected = {
            "Whisper": 151_783_897,
            "Whisper small": 193_917_919,
            "Piper": 86_013_587,
            "Piper RU": 125_897_338,
            "LLM": 1_145_140_510,
            "LLM Lite": 519_219_806,
            "SD": 1_590_768_333,
            "RealESRGAN": 45_474_481,
            "RealESRGAN 4x": 45_474_481,
            "Video UNet": 4_001_886_211,
            "Video Ref": 4_482_618_947,
            "Video VAE": 277_815_235,
            "Video T5": 2_882_489_613,
            "YuNet": 232_589,
            "PP-HumanSeg": 6_163_938,
        }
        self.assertEqual(expected.keys(), sizes.MODELS.keys())
        for key, amount in expected.items():
            with self.subTest(key=key):
                self.assertEqual(sizes.total(sizes.missing([key], set())), amount)
        for key, model in sizes.MODELS.items():
            for asset in model.files + model.runtime:
                self.assertRegex(
                    asset.source, r"^https://(huggingface\.co|github\.com|pypi\.org)/"
                )
                self.assertGreater(asset.size, 0)
                self.assertRegex(asset.sha, r"^[0-9a-f]{64}$")
        self.assertEqual(sizes.total(sizes.MODELS["Piper RU"].files), 63_228_180)
        self.assertEqual(sizes.total(sizes.packages(sizes.MODELS)), 9_157_160_502)
        self.assertEqual(len(sizes.PIPER_RU), 7)
        self.assertEqual(sizes.total(sizes.PIPER_RU), 62_669_158)
        self.assertIsNone(sizes.total([sizes.File("unknown", None, None, "")]))

    def test_shared_downloads(self):
        pair = ["Video UNet", "Video Ref"]
        self.assertEqual(sizes.total(sizes.packages(pair)), 5_348_200_227)
        hashes = set(sizes.SD.installed)
        hashes.add(sizes.MODELS["Video T5"].files[0].sha)
        hashes.add(sizes.MODELS["Video VAE"].files[0].sha)
        self.assertEqual(
            sizes.total(sizes.missing(pair, hashes)), 865_581_280 + 1_346_314_016
        )
        hashes.add(sizes.MODELS["Video Ref"].files[0].sha)
        self.assertEqual(sizes.missing(["Video Ref"], hashes), ())

    def test_archive_not_double_counted(self):
        pair = ["RealESRGAN", "RealESRGAN 4x"]
        self.assertEqual(sizes.missing(pair, set()), (sizes.ESR,))
        hashes = set(sizes.ESR.installed)
        hashes.update(f.sha for f in sizes.MODELS[pair[0]].files)
        self.assertEqual(sizes.missing(pair[:1], hashes), ())
        self.assertEqual(sizes.missing(pair, hashes), (sizes.ESR,))
        self.assertIn("ZIP › realesrgan-x4plus.param", sizes.describe(pair[1], hashes))


class Snapshot(unittest.TestCase):
    def setUp(self):
        for target, result in [
            ("multstudio.resources.device", "CPU"),
            ("multstudio.resources.memory_free", 4096),
            ("multstudio.resources.video_free", None),
        ]:
            p = patch(target, return_value=result)
            p.start()
            self.addCleanup(p.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.weights = Path(tmp.name) / "private-model.bin"
        self.exe = self.weights.with_suffix(".exe")
        self.weights.write_bytes(b"abc")
        self.exe.write_bytes(b"dummy")
        self.row = [
            str(self.exe),
            str(self.weights),
            speech.token(self.weights),
            speech.token(self.exe),
        ]

    def test_no_network_and_all_missing(self):
        with patch("socket.socket", side_effect=AssertionError), patch(
            "multstudio.speech.token", side_effect=AssertionError
        ):
            entries = resources.catalog_entries({})
        self.assertEqual(len(entries), 16)
        self.assertIn("9 157 160 502 B", entries[""])
        self.assertIn("Compatibility requires an inference test", entries[""])
        self.assertIn("63 228 180 B", entries["Piper RU"])
        self.assertIn("125 897 338 B", entries["Piper RU"])
        self.assertIn("CPython 3.11", entries["Piper RU"])
        self.assertIn("Video", entries["Video Ref"])
        self.assertIn("wan_2.1_vae.safetensors", entries["Video Ref"])
        self.assertIn("umt5-xxl-encoder-Q3_K_S.gguf", entries["Video Ref"])
        self.assertIn("6163", entries["PP-HumanSeg"].replace(" ", ""))
        self.assertIn("check", entries["SD"])

    def test_no_repeat_hash_or_private_identifiers(self):
        with patch("multstudio.speech.token", wraps=speech.token) as h:
            text = resources.catalog({"Whisper": self.row, "Whisper small": self.row})
        self.assertEqual(h.call_count, 2)
        self.assertEqual(text.count("SHA-256 OK"), 2)
        self.assertIn("Custom model", text)
        self.assertIn("151 783 897 B", text)
        for value in self.row + [self.weights.name]:
            self.assertNotIn(value, text)

    def test_modified_missing_malformed(self):
        self.weights.write_bytes(b"xyz")
        entries = resources.catalog_entries(
            {"Whisper": self.row, "SD": True, "Piper RU": [], "YuNet": None}
        )
        for key in ("Whisper", "SD", "Piper RU", "YuNet"):
            self.assertIn("Missing / changed", entries[key])
        self.assertIn(
            "Missing / changed", resources.catalog_entries({"Piper": self.row})["Piper"]
        )
        self.assertIn(
            "Missing / changed",
            resources.catalog_entries({"RealESRGAN": self.row + ["param"]})[
                "RealESRGAN"
            ],
        )

    def test_exact_pins_remove_only_present_files(self):
        voice, sidecar = sizes.MODELS["Piper"].files
        cfg = {"Piper": [*self.row[:2], voice.sha, sizes.PIPER.installed[0]]}
        with patch("multstudio.speech.token", side_effect=cfg["Piper"][2:]):
            status = resources.catalog_entries(cfg)["Piper"]
        self.assertIn("Missing   4 972 B", status)
        self.assertNotIn("SHA-256 OK", status)
        Path(str(self.weights) + ".json").write_bytes(b"x" * sidecar.size)
        with patch(
            "multstudio.speech.token", side_effect=[*cfg["Piper"][2:], sidecar.sha]
        ):
            status = resources.catalog_entries(cfg)["Piper"]
        self.assertIn("Missing   0 B", status)
        self.assertIn("SHA-256 OK", status)

    def test_missing_model_still_detects_shared_engine(self):
        missing = str(self.weights.with_name("absent.bin"))
        engine = sizes.WHISPER.installed[0]
        cfg = {"Whisper": [str(self.exe), missing, "ignored", engine]}
        with patch("multstudio.speech.token", return_value=engine) as h:
            entries = resources.catalog_entries(cfg)
        h.assert_called_once_with(self.exe)
        self.assertIn("Missing   147 951 465 B", entries["Whisper"])
        self.assertIn("Missing   190 085 487 B", entries["Whisper small"])
