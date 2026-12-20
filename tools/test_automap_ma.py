#!/usr/bin/env python3
"""Tests of tools/automap_ma.py: python3 -I -m unittest tools/test_automap_ma.py"""
import os
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import automap_ma as am  # noqa: E402


def make_map(unk_00=12, unk_04=1, seeds=(1, 0, 0, 0), extra=b""):
    return struct.pack("<II4I", unk_00, unk_04, *seeds) + extra


def make_ma(layer_specs, extra=b""):
    """Build a synthetic .ma0-.ma3 buffer.

    layer_specs: list of (slot, lists_of_cells) where lists_of_cells is a 4-tuple
    of lists of (cel, x, y).
    """
    offsets = [0] * 100
    body = bytearray()
    cur = 400
    for slot, lists in layer_specs:
        offsets[slot] = cur
        blobs = [b"".join(struct.pack("<Hhh", c, x, y) for c, x, y in lst) for lst in lists]
        hdr = struct.pack(
            "<8I",
            0,
            slot,
            0,
            am.MA_SIGNATURE,
            len(blobs[0]),
            len(blobs[1]),
            len(blobs[2]),
            len(blobs[3]),
        )
        blk = hdr + b"".join(blobs)
        body += blk
        cur += len(blk)
    return struct.pack("<100I", *offsets) + bytes(body) + extra


class TestAutomapMa(unittest.TestCase):
    def test_parse_map_ok(self):
        buf = make_map(12, 3, (1, 12345, 777, 0x30805685))
        m = am.parse_map(buf)
        self.assertEqual(m["unk_00"], 12)
        self.assertEqual(m["unk_04"], 3)
        self.assertEqual(m["seeds"], [1, 12345, 777, 0x30805685])
        self.assertEqual(m["leftover"], 0)

    def test_parse_map_short_raises(self):
        with self.assertRaises(ValueError):
            am.parse_map(b"\x00" * 20)

    def test_parse_ma_empty(self):
        ma = am.parse_ma(b"")
        self.assertTrue(ma["empty"])
        self.assertEqual(ma["layers"], [])
        self.assertEqual(ma["leftover"], 0)

    def test_parse_ma_two_layers_signed_coords(self):
        buf = make_ma([
            (0, (
                [(1, -168, 8252), (2, -160, 8256)],
                [(12, 160, 8696)],
                [(314, -259, 8346)],
                [],
            )),
            (22, (
                [],
                [(24, 25512, 23260), (39, 25504, 23264)],
                [(310, 25665, 23384)],
                [],
            )),
        ])
        ma = am.parse_ma(buf)
        self.assertFalse(ma["empty"])
        self.assertEqual(ma["leftover"], 0)
        self.assertEqual(ma["overlaps"], 0)
        self.assertEqual(len(ma["layers"]), 2)
        l0, l22 = ma["layers"]
        self.assertEqual(l0["slot"], 0)
        self.assertEqual(l0["layer_id"], 0)
        self.assertEqual(l0["signature"], am.MA_SIGNATURE)
        self.assertEqual(l0["lists"][0][0], (1, -168, 8252))
        self.assertEqual(l0["lists"][2][0], (314, -259, 8346))
        self.assertEqual(l0["sorted_yx"], [True, True, True, True])
        self.assertEqual(l22["slot"], 22)
        self.assertEqual(len(l22["lists"][1]), 2)

    def test_parse_ma_leftover_and_unsorted(self):
        buf = make_ma([
            (0, (
                [(1, 100, 200), (2, 100, 100)],  # unsorted by y
                [],
                [],
                [],
            )),
        ], extra=b"\xAA\xBB")
        ma = am.parse_ma(buf)
        self.assertEqual(ma["leftover"], 2)
        self.assertEqual(ma["layers"][0]["sorted_yx"][0], False)

    def test_parse_ma_bad_size_raises(self):
        with self.assertRaises(ValueError):
            am.parse_ma(b"\x00" * 100)

    def test_survey_synthetic(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "hero.map"), "wb") as f:
                f.write(make_map(12, 1, (42, 0, 0, 0)))
            with open(os.path.join(tmp, "hero.ma0"), "wb") as f:
                f.write(make_ma([(0, ([(1, 8, 16)], [(12, 16, 20)], [], []))]))
            with open(os.path.join(tmp, "hero.ma1"), "wb") as f:
                f.write(b"")
            rc = am.cmd_survey([tmp])
            self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
