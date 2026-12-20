#!/usr/bin/env python3
"""Tests of tools/keymap.py: python3 -I -m unittest tools/test_keymap.py"""
import os
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import keymap as km  # noqa: E402


def make_mpq_key(records, version=36, file_size=None, extra=b""):
    body = b"".join(struct.pack("<IHI", a, vk, slot) for a, vk, slot in records) + extra
    if file_size is None:
        file_size = 6 + len(body)
    return struct.pack("<2sHH", b"WS", version, file_size) + body


def make_save_key(records, version=37, extra=b""):
    body = b"".join(struct.pack("<IHI", a, vk, slot) for a, vk, slot in records) + extra
    return struct.pack("<H", version) + body


class TestKeymap(unittest.TestCase):
    def test_parse_mpq_keymap(self):
        buf = make_mpq_key([
            (0, 0x0041, 1),
            (0, 0x0043, 0),
            (2, 0xFFFF, 0),
        ])
        parsed = km.parse_keymap(buf)
        self.assertEqual(parsed["kind"], "mpq")
        self.assertEqual(parsed["magic"], b"WS")
        self.assertEqual(parsed["version"], 36)
        self.assertEqual(parsed["file_size"], 36)
        self.assertTrue(parsed["size_match"])
        self.assertEqual(parsed["record_count"], 3)
        self.assertEqual(parsed["leftover"], 0)
        self.assertEqual(parsed["records"][0]["action_id"], 0)
        self.assertEqual(parsed["records"][0]["vk"], 0x0041)
        self.assertEqual(parsed["records"][0]["slot"], 1)
        self.assertEqual(parsed["records"][2]["vk"], 0xFFFF)

    def test_parse_save_keymap(self):
        buf = make_save_key([
            (0, 0x0041, 1),
            (56, 0x001B, 1),
        ])
        parsed = km.parse_keymap(buf)
        self.assertEqual(parsed["kind"], "save")
        self.assertIsNone(parsed["magic"])
        self.assertEqual(parsed["version"], 37)
        self.assertTrue(parsed["size_match"])
        self.assertEqual(parsed["record_count"], 2)
        self.assertEqual(parsed["leftover"], 0)
        self.assertEqual(parsed["records"][1]["action_id"], 56)
        self.assertEqual(parsed["records"][1]["vk"], 0x001B)

    def test_size_mismatch_and_leftover(self):
        buf = make_mpq_key([(0, 0x0041, 1)], file_size=99, extra=b"\x00\x00\x00")
        parsed = km.parse_keymap(buf)
        self.assertFalse(parsed["size_match"])
        self.assertEqual(parsed["leftover"], 3)

    def test_too_short_raises(self):
        with self.assertRaises(ValueError):
            km.parse_keymap(b"\x25")
        with self.assertRaises(ValueError):
            km.parse_keymap(b"WS\x24\x00")

    def test_survey_synthetic(self):
        with tempfile.TemporaryDirectory() as tmp:
            eng = os.path.join(tmp, "data", "local", "cmd", "eng")
            os.makedirs(eng)
            recs = [(0, 0x41, 1), (0, 0x43, 0)]
            with open(os.path.join(eng, "default.key"), "wb") as f:
                f.write(make_mpq_key(recs))
            with open(os.path.join(eng, "defaultdebug.key"), "wb") as f:
                f.write(make_mpq_key(recs + [(57, 0xBD, 1)]))
            rc = km.cmd_survey(tmp)
            self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
