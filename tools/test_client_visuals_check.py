#!/usr/bin/env python3
"""Unit tests for tools/client_visuals_check.py independent models."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import client_visuals_check as cvc  # noqa: E402


class TestClientVisualsModels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gd = cvc.GameData(ROOT / "workspace/merged", ROOT / "workspace/install/app/game.exe")

    def test_pl2_peflags5_differs_from_raw(self):
        pl2 = self.gd.get_pl2("act1")
        h_on = cvc.model_pl2_hashes(pl2, set_peflags5=True)
        h_off = cvc.model_pl2_hashes(pl2, set_peflags5=False)
        self.assertNotEqual(h_on["base_palette"], h_off["base_palette"])
        self.assertEqual(h_on["light_levels"], h_off["light_levels"])
        self.assertEqual(len(h_on), 14)

    def test_pl2_loading_12_text_rows(self):
        pl2 = self.gd.get_pl2("loading")
        h = cvc.model_pl2_hashes(pl2, set_peflags5=True)
        self.assertEqual(len(h), 12)  # loading has 12 text records, not 13

    def test_mcrp_clamp_ge30(self):
        # SuperUnique Dac Farren (suid 54? check by name) or boss rolling >= 30
        su_idx = next(i for i, r in enumerate(self.gd.superuniques) if r["Superunique"] == "Ismail Vilehand")
        ev = {"u": {"c": 345}, "mflags": 0x0A, "suid": su_idx, "name_seed": 0, "pre_idx": 36}
        pre, post = cvc.model_mcrp(self.gd, ev, diff=0)
        self.assertEqual(pre, 36)
        self.assertEqual(post, 2)
        pre2, post2 = cvc.model_mcrp(self.gd, ev, diff=0, no_clamp_30=True)
        self.assertEqual(post2, 36)

    def test_ov_rot_next_and_wrap(self):
        before = [[160, 51, 0, -1], [76, 26, 0, -1], [155, 32, 1, 50]]
        self.assertEqual(cvc.model_rot_next(before, 32), 51)
        self.assertEqual(cvc.model_rot_next(before, 51), 26)
        self.assertEqual(cvc.model_rot_next(before, 26), 32)
        self.assertEqual(cvc.model_rot_next(before, 32, reverse=True), 26)

    def test_ov_cel_frames_separating_rows(self):
        # OV[33] ice_cast_3: tbl.Frames = 15, cel = 16; OV[192] Expansion\PsyHammerOverlay = 10
        self.assertEqual(self.gd.ov_cel_frames[33], 16)
        self.assertEqual(cvc.to_int(self.gd.overlays[33]["Frames"]), 15)
        self.assertEqual(self.gd.ov_cel_frames[192], 10)


if __name__ == "__main__":
    unittest.main()
