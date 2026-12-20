"""Unit tests for tools/palette.py (pal.dat, pal.pl2 partition, monster/item remap tables). Stdlib only."""
import unittest
import palette


class PaletteTests(unittest.TestCase):
    def test_decode_dat_reverses_bgr(self):
        raw = bytes([0, 0, 0] + [10, 20, 30] * 254 + [255, 255, 255])
        rgb = palette.decode_dat(raw)
        self.assertEqual(len(rgb), 768)
        self.assertEqual(rgb[0:3], b"\x00\x00\x00")
        self.assertEqual(rgb[3:6], b"\x1e\x14\x0a")
        self.assertEqual(rgb[765:768], b"\xff\xff\xff")

    def test_decode_dat_bad_size(self):
        with self.assertRaises(palette.PaletteError):
            palette.decode_dat(b"\x00" * 767)

    def test_parse_pl2_13_and_12_text_entries(self):
        for n_txt in (12, 13):
            buf = bytearray(palette.PL2_FIXED_SIZE + n_txt * palette.PL2_TEXT_RECORD_SIZE)
            buf[palette.PL2_FIXED_SIZE:palette.PL2_FIXED_SIZE + 3] = b"\xff\x4d\x4d"
            sec = palette.parse_pl2(bytes(buf))
            self.assertEqual(len(sec["base_palette"]), 1024)
            self.assertEqual(len(sec["light_levels"]), 32 * 256)
            self.assertEqual(len(sec["inv_color_vars"]), 16 * 256)
            self.assertEqual(len(sec["alpha_blends"]), 3 * 65536)
            self.assertEqual(len(sec["zero_pad_14"]), 14 * 256)
            self.assertEqual(len(sec["text_colors"]), n_txt)
            self.assertEqual(len(sec["text_shifts"]), n_txt)
            self.assertEqual(sec["text_colors"][0], (255, 77, 77))

    def test_parse_pl2_rejects_bad_tail(self):
        with self.assertRaises(palette.PaletteError):
            palette.parse_pl2(b"\x00" * (palette.PL2_FIXED_SIZE + 10))
        with self.assertRaises(palette.PaletteError):
            palette.parse_pl2(b"\x00" * 100)

    def test_decode_remap_table(self):
        data = bytes(range(256)) * 8
        maps = palette.decode_remap_table(data, expected_maps=8)
        self.assertEqual(len(maps), 8)
        self.assertEqual(maps[0][42], 42)
        with self.assertRaises(palette.PaletteError):
            palette.decode_remap_table(data, expected_maps=30)
        with self.assertRaises(palette.PaletteError):
            palette.decode_remap_table(b"\x00" * 255)


if __name__ == "__main__":
    unittest.main()
