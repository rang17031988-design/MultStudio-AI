import unittest, tempfile, shutil
from pathlib import Path
from unittest.mock import patch
from multstudio import resources, edit, admission
from multstudio.project import Problem


class Gates(unittest.TestCase):
    def gate(self, ram=2500, vram=3400, w=256, h=256, backend="Vulkan1"):
        return admission.admission(
            Path(tempfile.gettempdir()),
            {"ram_mib": ram, "vram_mib": vram},
            w,
            h,
            video=True,
            weights=[1283, 241, 2810],
            backend=backend,
        )

    def test_device_presets(self):
        for mode in resources.MODES:
            a = resources.allocate(
                {"mode": mode, "threads": 3}, edit.new(), snapshot=(12, 3100, 3800)
            )
            self.assertLessEqual(a["threads"], 3)
            self.assertGreater(a["block"], 0)
        self.assertEqual(
            resources.allocate({}, edit.new(), snapshot=(8, 2900, 152))["encoder"],
            "cpu",
        )

    def test_gpu_shortage(self):
        for memory in (None, 0, 500, 2599):
            with self.assertRaises(Problem):
                self.gate(vram=memory)
        with self.assertRaises(Problem):
            self.gate(w=832, h=480)
        with self.assertRaises(Problem):
            self.gate(ram=1024)
        self.assertFalse(self.gate(8192, None, backend="CPU"))

    def test_space_before_start(self):
        with patch.object(shutil, "disk_usage") as space:
            space.return_value.free = 10
            with self.assertRaisesRegex(Problem, "Disk"):
                self.gate()
            space.return_value.free = 1024**3
            self.assertTrue(self.gate())

    @patch.object(admission,"_MUTEX_NAME",f"Local\\MultStudio_Test_{__import__('os').getpid()}")
    def test_concurrent_rejected_and_released(self):
        with self.assertRaisesRegex(Problem, "busy"):
            with admission.heavy_job():
                with admission.heavy_job():
                    pass
        with admission.heavy_job():
            pass
