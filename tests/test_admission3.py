import unittest, tempfile
from unittest.mock import patch
from pathlib import Path
from multstudio import generate as g


class Admission(unittest.TestCase):
    @patch("multstudio.admission._MUTEX_NAME",f"Local\\MultStudio_Test_{__import__('os').getpid()}")
    def test_second_video_keeps_physical_device(self):
        with tempfile.TemporaryDirectory() as root:
            f = Path(root)
            e = f / "test.gguf"
            e.touch()
            settings = [e, e, "a", "b"]

            def fake(args, cwd, *a):
                if "--list-devices" in args:
                    return "Vulkan1 NVIDIA"
                if "--video-frames" in args:
                    for i in range(17):
                        (Path(cwd) / f"frame_{i:03}.png").touch()
                else:
                    (Path(cwd) / "scene.mp4").touch()

            with patch.object(g, "invoke", side_effect=fake), patch.object(
                g, "target_info"
            ), patch.object(g, "ff", return_value=["ffmpeg"]), patch.object(
                g, "resolve", return_value=(e, e)
            ), patch.object(
                g, "allocate", return_value=dict(gpu_safe=True, threads=2)
            ), patch.object(
                g, "admission", return_value=False
            ) as gate:
                self.assertEqual(
                    len(
                        g.generate(
                            f,
                            settings,
                            ["one", "two"],
                            video=dict(vae=settings, encoder=settings),
                        )
                    ),
                    2,
                )
                self.assertEqual(
                    [call.kwargs["backend"] for call in gate.call_args_list],
                    ["Vulkan1", "Vulkan1"],
                )
