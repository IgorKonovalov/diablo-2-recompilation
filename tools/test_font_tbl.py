#!/usr/bin/env python3
"""Tests of tools/font_tbl.py: python3 -I -m unittest tools/test_font_tbl.py"""
import os
import struct
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import font_tbl as ft  # noqa: E402


def make_woo(glyphs, version=1, height=10, unk_0b=20, extra=b""):
    """Build a synthetic Woo! font metric .tbl buffer."""
    out = bytearray(struct.pack("<4sIHBB", b"Woo!", version, len(glyphs), height, unk_0b))
    for g in glyphs:
        code, unk_02, width, g_height, unk_05, unk_06, frame, unk_0a = g
        out += struct.pack("<HBBBBHHI", code, unk_02, width, g_height, unk_05, unk_06, frame, unk_0a)
    out += extra
    return bytes(out)


def make_kamap(name=b"ISO\n", unk_pad=0, ranges=((0x20, 0x22),), pairs=None, indices=None, extra=b""):
    """Build a synthetic KAMAP .map buffer."""
    if pairs is None:
        pairs = []
        for lo, hi in ranges:
            for c in range(lo, hi + 1):
                pairs.append((c, c))
    if indices is None:
        indices = list(range(len(pairs)))
    out = bytearray(b"KAMAP\n")
    out += name
    out += b"\x1a"
    out += struct.pack("<IHB", unk_pad, len(pairs), len(ranges))
    for lo, hi in ranges:
        out += struct.pack("<BB", lo, hi)
    for a, b in pairs:
        out += struct.pack("<HH", a, b)
    for idx in indices:
        out += struct.pack("<H", idx)
    out += extra
    return bytes(out)


def make_min_dc6(n_frames, width=8, height=10):
    """Build a minimal valid DC6 with n_frames empty (transparent) frames of width x height."""
    hdr_size = 24 + 4 * n_frames
    # Each frame: 32 B frame header + height B stream (all 0x80 end-of-row) + 3 B terminator
    frame_len = 32 + height + 3
    ptrs = [hdr_size + i * frame_len for i in range(n_frames)]
    out = bytearray(struct.pack("<6i", 6, 1, 0, -0x11111112, 1, n_frames))
    for p in ptrs:
        out += struct.pack("<I", p)
    for i in range(n_frames):
        next_blk = ptrs[i + 1] if i + 1 < n_frames else 0
        out += struct.pack("<8i", 0, width, height, 0, 0, 0, next_blk, height)
        out += b"\x80" * height
        out += b"\xee\xee\xee"
    return bytes(out)


class TestFontTbl(unittest.TestCase):
    def test_parse_woo_ok(self):
        buf = make_woo([
            (0, 0, 6, 10, 1, 0, 0, 0),
            (1, 0, 8, 10, 1, 0, 1, 0),
        ], version=1, height=10, unk_0b=20)
        parsed = ft.parse_font_tbl(buf)
        self.assertEqual(parsed["version"], 1)
        self.assertEqual(parsed["count"], 2)
        self.assertEqual(parsed["height"], 10)
        self.assertEqual(parsed["unk_0b"], 20)
        self.assertEqual(parsed["leftover"], 0)
        self.assertEqual(len(parsed["glyphs"]), 2)
        self.assertEqual(parsed["glyphs"][1]["width"], 8)
        self.assertEqual(parsed["glyphs"][1]["frame"], 1)

    def test_parse_woo_errors_and_leftover(self):
        with self.assertRaises(ValueError):
            ft.parse_font_tbl(b"Woo!")
        with self.assertRaises(ValueError):
            ft.parse_font_tbl(b"NOPE" + b"\x00" * 20)
        buf = make_woo([(0, 0, 6, 10, 1, 0, 0, 0)])
        with self.assertRaises(ValueError):
            ft.parse_font_tbl(buf[:-1])
        parsed = ft.parse_font_tbl(buf + b"\xaa\xbb")
        self.assertEqual(parsed["leftover"], 2)

    def test_parse_kamap_ok(self):
        buf = make_kamap(ranges=((0x20, 0x22), (0xA0, 0xA1)))
        m = ft.parse_font_map(buf)
        self.assertEqual(m["name"], b"ISO\n")
        self.assertEqual(m["unk_pad"], 0)
        self.assertEqual(m["count"], 5)
        self.assertEqual(m["range_count"], 2)
        self.assertEqual(m["ranges"], [(0x20, 0x22), (0xA0, 0xA1)])
        self.assertEqual(m["pairs"], [(0x20, 0x20), (0x21, 0x21), (0x22, 0x22), (0xA0, 0xA0), (0xA1, 0xA1)])
        self.assertEqual(m["indices"], [0, 1, 2, 3, 4])
        self.assertEqual(m["leftover"], 0)

    def test_parse_kamap_errors_and_leftover(self):
        with self.assertRaises(ValueError):
            ft.parse_font_map(b"BAD\n")
        with self.assertRaises(ValueError):
            ft.parse_font_map(b"KAMAP\nISO\n")
        buf = make_kamap(ranges=((0x20, 0x21),))
        with self.assertRaises(ValueError):
            ft.parse_font_map(buf[:-1])
        m = ft.parse_font_map(buf + b"\x00\x01\x02")
        self.assertEqual(m["leftover"], 3)

    def test_parse_text_tbl(self):
        u = ft.parse_text_tbl(b"# comment\r\n0x20\t0x0020\t# SPACE\r\n0x21\t0x0021\t# EXCL\r\n")
        self.assertEqual(u["kind"], "unicode_map")
        self.assertEqual(u["rows"], [(0x20, 0x20), (0x21, 0x21)])
        f = ft.parse_text_tbl(b"0000 00\r\n0001 01\r\n0010 00\r\n")
        self.assertEqual(f["kind"], "hex_pairs")
        self.assertEqual(f["rows"], [(0, 0), (1, 1), (0x10, 0)])
        with self.assertRaises(ValueError):
            ft.parse_text_tbl(b"# comment\nbad line\n")
        with self.assertRaises(ValueError):
            ft.parse_text_tbl(b"not hex\n")

    def test_parse_width_txt(self):
        pairs = ft.parse_width_txt(b"10,\r\n6,\r\n10,\r\n8,\r\n")
        self.assertEqual(pairs, [(10, 6), (10, 8)])
        with self.assertRaises(ValueError):
            ft.parse_width_txt(b"10,\r\n6,\r\n10,\r\n")

    def test_survey_and_inspect_synthetic(self):
        with tempfile.TemporaryDirectory() as tmp:
            lat = os.path.join(tmp, "data", "local", "font", "latin")
            os.makedirs(lat)
            glyphs = [
                (0, 0, 6, 10, 1, 0, 0, 0),
                (1, 0, 9, 10, 1, 0, 1, 0),
                (2, 0, 0, 10, 1, 0, 2, 0),
            ]
            def _w(name, content):
                with open(os.path.join(lat, name), "wb") as f:
                    f.write(content)

            _w("fontx.tbl", make_woo(glyphs, height=10, unk_0b=8))
            _w("fontx.dc6", make_min_dc6(3, width=8, height=10))
            _w("fontx.txt", b"10,\r\n6,\r\n10,\r\n9,\r\n10,\r\n0,\r\n")
            _w("readme.txt", b"note\r\n")
            _w("default.map", make_kamap(ranges=((0x20, 0x21),)))
            _w("default.tbl", b"#\r\n0x20\t0x0020\t# SP\r\n0x21\t0x0021\t# EX\r\n")
            _w("fonter.tbl", b"0000 00\r\n0001 01\r\n")

            self.assertEqual(ft.survey(tmp), 0)
            self.assertEqual(ft.inspect_file(os.path.join(lat, "fontx.tbl")), 0)
            self.assertEqual(ft.inspect_file(os.path.join(lat, "default.map")), 0)
            self.assertEqual(ft.inspect_file(os.path.join(lat, "default.tbl")), 0)
            self.assertEqual(ft.inspect_file(os.path.join(lat, "fonter.tbl")), 0)
            self.assertEqual(ft.inspect_file(os.path.join(lat, "fontx.txt")), 0)
            self.assertEqual(ft.inspect_file(os.path.join(lat, "readme.txt")), 0)

            # Out-of-bounds DC6 frame fails survey
            bad_glyphs = [(0, 0, 6, 10, 1, 0, 99, 0)]
            _w("fontx.tbl", make_woo(bad_glyphs, height=10, unk_0b=8))
            self.assertEqual(ft.survey(tmp), 1)


if __name__ == "__main__":
    unittest.main()
