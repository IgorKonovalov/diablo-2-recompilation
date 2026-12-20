#!/usr/bin/env python3
"""Unit tests for tools/audio_survey.py."""
import os
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audio_survey


def _write(path: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def _make_fixture(root: str) -> tuple[str, str]:
    merged = os.path.join(root, "merged")
    mpq = os.path.join(root, "mpq")
    excel = os.path.join(merged, "data", "global", "excel")

    # Audio trees
    _write(os.path.join(merged, "data", "global", "sfx", "item", "gem.wav"), b"SAME")
    _write(os.path.join(merged, "data", "global", "sfx", "unused_m.wav"), b"UM")
    _write(os.path.join(mpq, "d2sfx", "data", "global", "sfx", "item", "gem.wav"), b"SAME")
    _write(os.path.join(mpq, "d2sfx", "data", "global", "sfx", "cursor", "pass.wav"), b"PASS")
    _write(os.path.join(mpq, "d2speech", "data", "local", "sfx", "act4", "a.wav"), b"OLD")
    _write(os.path.join(mpq, "d2xtalk", "data", "local", "sfx", "act4", "a.wav"), b"NEW1")
    _write(os.path.join(mpq, "d2music", "data", "global", "music", "town1.wav"), b"MUS")
    _write(os.path.join(mpq, "d2music", "data", "local", "video", "logo.bik"), b"BIK")
    _write(os.path.join(mpq, "d2xmusic", "data", "global", "music", "act5.wav"), b"XMUS")

    # Sounds.txt (5 rows: 0 none.wav, 1 pass, 2 gem, 3 speech overlap, 4 music, 5 missing)
    sounds_hdr = "Sound\tIndex\tFileName\tGroup Size\n"
    sounds_rows = [
        "\t0\tnone.wav\t0\n",
        "cursor_pass\t1\tcursor\\pass.wav\t2\n",
        "item_gem\t2\titem\\gem.wav\t0\n",
        "npc_a\t3\tact4\\a.wav\t0\n",
        "music_town1\t4\ttown1.wav\t0\n",
        "missing_one\t5\tmissing\\x.wav\t0\n",
    ]
    _write(os.path.join(excel, "sounds.txt"), (sounds_hdr + "".join(sounds_rows)).encode("latin-1"))
    _write(
        os.path.join(excel, "sounds.bin"),
        struct.pack("<I6H", 6, 0, 1, 2, 3, 4, 5),
    )

    # SoundEnviron.txt (2 rows)
    se_hdr = "Handle\tIndex\tSong\tDay Ambience\tNight Ambience\tDay Event\tNight Event\n"
    se_rows = [
        "NONE\t0\t0\t0\t0\t0\t0\n",
        "TOWN1\t1\t4\t1\t1\t2\t0\n",
    ]
    _write(os.path.join(excel, "soundenviron.txt"), (se_hdr + "".join(se_rows)).encode("latin-1"))

    # MonSounds.txt (2 rows)
    ms_cols = ["Id"] + list(audio_survey.MONSOUNDS_SOUND_COLS)
    ms_hdr = "\t".join(ms_cols) + "\n"
    r0 = [""] * len(ms_cols)
    r1 = ["testmon"] + [""] * len(audio_survey.MONSOUNDS_SOUND_COLS)
    r1[1] = "cursor_pass"   # Attack1 -> ok
    r1[13] = "missing_one"  # Neutral -> missing
    _write(
        os.path.join(excel, "monsounds.txt"),
        (ms_hdr + "\t".join(r0) + "\n" + "\t".join(r1) + "\n").encode("latin-1"),
    )
    _write(
        os.path.join(excel, "monsounds.bin"),
        struct.pack("<I", 2) + b"\x00" * (2 * 148),
    )
    return merged, mpq


def _make_fake_pe(path: str) -> None:
    buf = bytearray(0x400)
    pe_off = 0x80
    struct.pack_into("<I", buf, 0x3C, pe_off)
    buf[pe_off:pe_off + 4] = b"PE\x00\x00"
    struct.pack_into("<H", buf, pe_off + 6, 1)      # 1 section
    struct.pack_into("<H", buf, pe_off + 20, 0xE0)  # opt header size
    struct.pack_into("<I", buf, pe_off + 24 + 28, 0x00400000)  # ImageBase
    sec_off = pe_off + 24 + 0xE0
    buf[sec_off:sec_off + 8] = b".data\x00\x00\x00"
    # VirtualSize=0x28FCA4, VirtualAddress=0x305000, SizeOfRawData=0x48000, PointerToRawData=0x305000
    struct.pack_into("<IIII", buf, sec_off + 8, 0x28FCA4, 0x305000, 0x48000, 0x305000)
    _write(path, bytes(buf))


class AudioSurveyTests(unittest.TestCase):
    def test_clean_fixture(self):
        with tempfile.TemporaryDirectory() as td:
            merged, mpq = _make_fixture(td)
            res = audio_survey.survey_audio(merged, mpq)
            c = res["counts"]
            self.assertEqual(c["errors"], 0, res["errors"])
            self.assertEqual(c["merged_sfx_wav"], 2)
            self.assertEqual(c["d2sfx_wav"], 2)
            self.assertEqual(c["d2music_bik"], 1)
            self.assertEqual(c["overlap_pairs"], 2)
            self.assertEqual(c["overlap_same"], 1)
            self.assertEqual(c["overlap_diff"], 1)
            self.assertEqual(c["unique_wav"], 6)
            self.assertEqual(c["sounds_resolved"], 4)
            self.assertEqual(c["sounds_none_wav"], 1)
            self.assertEqual(c["sounds_missing_wav"], 1)
            self.assertEqual(c["sounds_hit_d2sfx_merged"], 1)
            self.assertEqual(c["sounds_hit_d2speech_d2xtalk"], 1)
            self.assertEqual(c["unused_wav"], 2)  # unused_m.wav + act5.wav
            self.assertEqual(c["soundenv_fk_bad"], 0)
            self.assertEqual(c["monsounds_refs"], 2)
            self.assertEqual(c["monsounds_refs_wav_ok"], 1)
            self.assertEqual(c["monsounds_refs_missing_wav"], 1)
            self.assertEqual(c["monsounds_fk_bad"], 0)
            self.assertTrue(audio_survey.format_survey_line(c).startswith("SURVEY audio "))

    def test_detects_bad_fk_and_oob_group(self):
        with tempfile.TemporaryDirectory() as td:
            merged, mpq = _make_fixture(td)
            excel = os.path.join(merged, "data", "global", "excel")
            # Break SoundEnviron Song to point to OOB 99
            se_path = os.path.join(excel, "soundenviron.txt")
            with open(se_path, "r", encoding="latin-1") as f:
                txt = f.read().replace("TOWN1\t1\t4\t", "TOWN1\t1\t99\t")
            with open(se_path, "w", encoding="latin-1") as f:
                f.write(txt)
            # Break MonSounds Attack1 to unknown name
            ms_path = os.path.join(excel, "monsounds.txt")
            with open(ms_path, "r", encoding="latin-1") as f:
                txt = f.read().replace("cursor_pass", "no_such_sound")
            with open(ms_path, "w", encoding="latin-1") as f:
                f.write(txt)
            res = audio_survey.survey_audio(merged, mpq)
            self.assertEqual(res["counts"]["soundenv_fk_bad"], 1)
            self.assertEqual(res["counts"]["monsounds_fk_bad"], 1)
            self.assertGreaterEqual(res["counts"]["errors"], 2)

    def test_pe_bss_tail_classification(self):
        with tempfile.TemporaryDirectory() as td:
            pe = os.path.join(td, "fake.exe")
            _make_fake_pe(pe)
            bss = audio_survey.check_pe_symbol_section(pe, 0x007BC9A0)
            self.assertEqual(bss["section"], ".data")
            self.assertFalse(bss["in_initialized_raw"])
            self.assertEqual(bss["offset_past_raw_end"], 0x6F9A0)
            init = audio_survey.check_pe_symbol_section(pe, 0x00705004)
            self.assertEqual(init["section"], ".data")
            self.assertTrue(init["in_initialized_raw"])


if __name__ == "__main__":
    unittest.main()
