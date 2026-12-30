"""Tracking dropout, pan bounds and matte confidence, with optional OpenCV."""

import unittest
from unittest.mock import patch
from pathlib import Path
from multstudio import vision, matte
from multstudio.edit import clip, Problem

try:
    cv, np = vision.cv_tools()
except Problem:
    cv = None


class Track3(unittest.TestCase):
    def test_loss_only_between_detections_on_same_shot(self):
        points = [(0.1, 0.6)] * 3 + [(0.7, 0.6)]
        counts = [1, 0, 0, 1]
        fill = vision.bridge_losses(points, counts, [], 2)
        self.assertAlmostEqual(fill[1][0], 0.3)
        self.assertAlmostEqual(fill[2][0], 0.5)
        for cuts, limit in [([1], 2), ([2], 2), ([3], 2), ([], 1)]:
            self.assertEqual(points, vision.bridge_losses(points, counts, cuts, limit))

    def test_path_no_delay_for_even_motion(self):
        anchors = [(0.2 + i * 0.005, 0.5) for i in range(41)]
        path = vision.path_for(anchors, 6, 640, 360, (360, 640))
        ratio = 360 * 360 / 640 / 640
        self.assertAlmostEqual(path[20][1], (0.3 - ratio / 2) / (1 - ratio), places=5)
        self.assertLessEqual(max(abs(x[1] - y[1]) for x, y in zip(path, path[1:])), 0.1)

    @unittest.skipIf(cv is None, "optional OpenCV")
    def test_recover_after_loss_outside_local_window(self):
        rng = np.random.default_rng(10)
        patchdata = rng.integers(30, 245, (40, 40), dtype=np.uint8)
        f = np.full((12, 216, 384), 16, np.uint8)
        for frame, x in enumerate(
            [58, 64, 70, None, None, None, 206, 212, 218, 224, 230, 236]
        ):
            if x:
                f[frame, 88:128, x - 20 : x + 20] = patchdata
        with patch(
            "multstudio.edit.media", return_value=(2, True, False, 384, 216)
        ), patch("multstudio.vision.raw", return_value=f.tobytes()):
            out = vision.track(
                Path("target.mp4"),
                clip("target.mp4", duration=2),
                (360, 640),
                [(58 / 384, 0.5)],
            )
        self.assertEqual(out["seen"], 9)
        self.assertEqual(out["recovered"], [6])
        self.assertGreater(out["focus"][-1][1], 0.6)
        self.assertFalse(any(out["counts"][3:6]))

    @unittest.skipIf(cv is None, "optional OpenCV")
    def test_mask_cuts_and_disocclusions(self):
        gray = np.full((80, 80, 3), 40, np.uint8)
        current = np.full((80, 80), 0.6, np.float32)
        old = matte.motion_mask(gray, current + 0.1, None)
        self.assertGreater(matte.motion_mask(gray, current, old)[1][20, 20], 0.6)
        cut = matte.motion_mask(gray + 80, current, old)
        self.assertTrue(np.array_equal(cut[1], current))
        current[:, :30] = 0
        self.assertEqual(matte.motion_mask(gray, current, old)[1][:, :30].max(), 0)
