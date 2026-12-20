#!/usr/bin/env python3
"""Unit tests for tools/audio_model.py pure-Python audio models and check-live logic."""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import audio_model as am  # noqa: E402


class TestAudioModel(unittest.TestCase):
    def test_sound_build_path_boundaries(self):
        self.assertEqual(am.sound_build_path(1, "cursor\\pass.wav"), (True, "DATA\\GLOBAL\\SFX\\cursor\\pass.wav"))
        self.assertEqual(am.sound_build_path(2933, "a.wav"), (True, "DATA\\GLOBAL\\SFX\\a.wav"))
        self.assertEqual(am.sound_build_path(2934, "a.wav"), (True, "DATA\\LOCAL\\SFX\\a.wav"))
        self.assertEqual(am.sound_build_path(4656, "a.wav"), (True, "DATA\\LOCAL\\SFX\\a.wav"))
        self.assertEqual(am.sound_build_path(4657, "a.wav"), (True, "DATA\\GLOBAL\\MUSIC\\a.wav"))
        self.assertEqual(am.sound_build_path(4698, "a.wav"), (True, "DATA\\GLOBAL\\MUSIC\\a.wav"))
        self.assertEqual(am.sound_build_path(4657, "x" * 61), (True, "DATA\\GLOBAL\\MUSIC\\" + "x" * 61))
        self.assertEqual(am.sound_build_path(4657, "x" * 62), (False, ""))

    def test_sound_3d_to_2d_pan_vol(self):
        # Center, d < 2.0 -> atten=255, pan=128
        self.assertEqual(am.sound_3d_to_2d_pan_vol(0.0, 0.0, 1.0), (255, 128))
        # Center, d == 2.0 -> 0 dB -> atten=255, pan=128
        self.assertEqual(am.sound_3d_to_2d_pan_vol(0.0, 0.0, 2.0), (255, 128))
        # d == 4.0 -> 6 dB attenuation -> 255 / 10^0.3 = 127
        vol4, pan4 = am.sound_3d_to_2d_pan_vol(0.0, 0.0, 4.0)
        self.assertEqual(vol4, 127)
        self.assertEqual(pan4, 128)
        # Full right (x = 1.25 -> dx = 400 px) and full left (x = -1.3)
        self.assertEqual(am.sound_3d_to_2d_pan_vol(1.25, 0.0, 2.0)[1], 255)
        self.assertEqual(am.sound_3d_to_2d_pan_vol(-1.3, 0.0, 2.0)[1], 0)
        # Negative-control perturbations change output
        self.assertNotEqual(am.sound_3d_to_2d_pan_vol(0.0, 0.0, 4.0, mutate="panvol_3db")[0], vol4)
        self.assertNotEqual(am.sound_3d_to_2d_pan_vol(0.5, 0.0, 2.0, mutate="panvol_div15")[1],
                            am.sound_3d_to_2d_pan_vol(0.5, 0.0, 2.0)[1])

    def test_linear_to_db_vol_and_pan(self):
        self.assertEqual(am.sound_buf_vol_db(255, 255, 0.0, 0), 0)
        self.assertEqual(am.sound_buf_vol_db(0, 255, 0.0, 0), -10000)
        self.assertEqual(am.sound_buf_vol_db(110, 227, 0.0, 1), -839)
        self.assertEqual(am.sound_buf_pan_db(128), 0)
        self.assertEqual(am.sound_buf_pan_db(178), 434)
        self.assertEqual(am.sound_buf_pan_db(64), -595)

    def test_footstep_slot(self):
        self.assertEqual(am.sound_footstep_slot(2720, 1, 0), 2720)
        self.assertEqual(am.sound_footstep_slot(2720, 1, 1), 2744)
        self.assertEqual(am.sound_footstep_slot(2768, 2, 0), 2772)
        self.assertEqual(am.sound_footstep_slot(2768, 3, 0), 2776)
        self.assertEqual(am.sound_footstep_slot(2720, 5, 1), 2760)
        self.assertEqual(am.sound_footstep_slot(2720, 6, 0), 2740)
        self.assertEqual(am.sound_footstep_slot(0, 2, 1), 0)

    def test_music_next_block_offset(self):
        self.assertEqual(am.music_next_block_offset(100, [1530000, 3000000, -1]), 1530000)
        self.assertEqual(am.music_next_block_offset(1530000, [1530000, 3000000, -1]), 3000000)
        self.assertEqual(am.music_next_block_offset(3000000, [1530000, 3000000, -1]), 0)
        self.assertEqual(am.music_next_block_offset(100, [100, 200, 300]), 200)
        self.assertEqual(am.music_next_block_offset(250, [100, 200, 300]), 300)

    def test_env_event_rng(self):
        # Verified against live dev-smoke-r3d log lines
        s = [1164208312, 1280847889]
        delay, last_tick = am.sound_env_event_init(250, 623, s)
        self.assertEqual((delay, last_tick, s), (329, 573, [154145104, 642588404]))
        s2 = [2184012503, 142918893]
        x, y, nd = am.sound_env_event_fire(250, s2)
        self.assertEqual((x, y, nd, s2), (-460, -4, 271, [1738690878, 1062353017]))

    def test_sound_set_pos_clamp(self):
        self.assertEqual(am.sound_set_pos(2500.0, -3000.0, 640.0), 8000000.0)
        self.assertEqual(am.sound_set_pos(300.0, 400.0, 640.0), 250000.0)


if __name__ == "__main__":
    unittest.main()
