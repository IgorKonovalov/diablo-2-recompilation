"""Unit tests for tools/netmsg.py (Plan 0061 Phase 1.1: C2S packet table & decoder)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import netmsg  # noqa: E402


class TestNetMsgC2S(unittest.TestCase):
    def test_schema_invariants_and_counts(self) -> None:
        netmsg.validate_c2s_schema()
        counts = netmsg.c2s_summary_counts()
        self.assertEqual(counts["total_slots"], 103)
        self.assertEqual(
            counts["by_kind"],
            {"null": 12, "live": 82, "stub_ret3": 5, "stub_ret0": 4},
        )
        self.assertEqual(counts["distinct_non_null_handlers"], 91)
        self.assertEqual(
            counts["by_size_rule"],
            {-1: 3, 0: 13, 1: 11, 3: 8, 5: 20, 6: 1, 7: 2, 9: 32, 13: 6, 17: 7},
        )
        self.assertEqual(
            counts["by_mode_gate"],
            {"none": 12, "alive": 85, "exempt": 5, "dead_only": 1},
        )
        flags = Counter(spec.table_flag for spec in netmsg.C2S_OPCODES.values())
        self.assertEqual(dict(flags), {0: 49, 1: 54})

    def test_symbols_csv_matches_all_handlers(self) -> None:
        errs = netmsg.verify_c2s_against_symbols(ROOT / "re" / "symbols.csv")
        self.assertEqual(errs, [])

    def test_binary_table_matches_game_exe(self) -> None:
        exe_path = ROOT / "workspace" / "install" / "app" / "game.exe"
        if not exe_path.is_file():
            self.skipTest("workspace/install/app/game.exe not present")
        errs = netmsg.verify_c2s_against_exe(exe_path)
        self.assertEqual(errs, [])

    def test_null_and_disabled_opcodes(self) -> None:
        self.assertEqual(netmsg.srv_packet_get_size(b""), (0, 0))
        for op in (0x00, 0x2B, 0x2C, 0x4A, 0x4E, 0x55, 0x5A, 0x64, 0x65):
            buf = bytes([op]) + b"\x00" * 16
            self.assertEqual(netmsg.srv_packet_get_size(buf), (0, 0))
            with self.assertRaises(netmsg.PacketError):
                netmsg.c2s_packet_length(buf)
        # Out-of-range in-game C2S opcodes (queue 0 / 0xFF / >= 0x71)
        for op in (0x67, 0x70, 0x71, 0xFE, 0xFF):
            with self.assertRaises(netmsg.PacketError):
                netmsg.c2s_packet_length(bytes([op]) + b"\x00" * 48)
        self.assertEqual(netmsg.srv_packet_get_size(b"\xff" + b"\x00" * 15), (1, 16))
        self.assertEqual(netmsg.srv_packet_get_size(b"\x67" + b"\x00" * 45), (46, 46))
        self.assertEqual(netmsg.srv_packet_get_size(b"\x6c\x05\x00\x00\x00\x00"), (12, 12))

    def test_fixed_size_decoding_and_slicing(self) -> None:
        # 1B: 0x60 SwapWeapons with trailing stream bytes
        pkt60 = netmsg.decode_c2s(b"\x60\xde\xad")
        self.assertEqual(pkt60.opcode, 0x60)
        self.assertEqual(pkt60.length, 1)
        self.assertEqual(pkt60.fields, {})
        self.assertEqual(pkt60.raw, b"\x60")

        # 5B: 0x03 RunXY
        raw03 = struct.pack("<BHH", 0x03, 5120, 5044)
        pkt03 = netmsg.decode_c2s(raw03 + b"\x99")
        self.assertEqual(pkt03.length, 5)
        self.assertEqual(pkt03.fields, {"x": 5120, "y": 5044})

        # 6B: 0x5E PartyButton
        raw5e = struct.pack("<BBI", 0x5E, 8, 0x12345678)
        pkt5e = netmsg.decode_c2s(raw5e)
        self.assertEqual(pkt5e.length, 6)
        self.assertEqual(pkt5e.fields, {"action": 8, "target_player_guid": 0x12345678})

        # 9B: 0x1A EquipCursor (only byte +5 read for body_loc; +6..8 unread)
        raw1a = struct.pack("<BIB3s", 0x1A, 42, 4, b"\xaa\xbb\xcc")
        pkt1a = netmsg.decode_c2s(raw1a)
        self.assertEqual(pkt1a.length, 9)
        self.assertEqual(pkt1a.fields["item_guid"], 42)
        self.assertEqual(pkt1a.fields["body_loc"], 4)
        self.assertEqual(pkt1a.fields["unused_6"], b"\xaa\xbb\xcc")

        # 13B: 0x47 MercMove (u16 x at +5, u16 y at +9, unread +7..8 and +11..12)
        raw47 = struct.pack("<BI2s2s2s2s", 0x47, 99, b"\x10\x20", b"\xff\xff", b"\x30\x40", b"\xee\xee")
        pkt47 = netmsg.decode_c2s(raw47)
        self.assertEqual(pkt47.fields["merc_guid"], 99)
        self.assertEqual(pkt47.fields["x"], 0x2010)
        self.assertEqual(pkt47.fields["y"], 0x4030)

        # 17B: 0x18 CursorToPage
        raw18 = struct.pack("<BIIII", 0x18, 77, 3, 2, 4)
        pkt18 = netmsg.decode_c2s(raw18)
        self.assertEqual(pkt18.length, 17)
        self.assertEqual(pkt18.fields, {"item_guid": 77, "x": 3, "y": 2, "page": 4})

    def test_derived_bitfields_and_word_swap(self) -> None:
        # 0x4F InteractButton word-swaps [pkt+3..4] (high word) and [pkt+5..6] (low word)
        raw4f = struct.pack("<BHHH", 0x4F, 0x0008, 0x0012, 0x3456)
        pkt4f = netmsg.decode_c2s(raw4f)
        self.assertEqual(pkt4f.fields["button_id"], 8)
        self.assertEqual(pkt4f.derived["param_u32"], 0x00123456)

        # 0x32 NpcBuy: bit 31 fill_stack, bits 16..30 tab, bits 0..15 buy_mode
        raw32 = struct.pack("<BIIII", 0x32, 10, 20, 0x80020001, 500)
        pkt32 = netmsg.decode_c2s(raw32)
        self.assertEqual(
            pkt32.derived,
            {"fill_stack": True, "tab": 2, "buy_mode": 1},
        )

        # 0x3A SpendStatPoint: count = count_minus_1 + 1
        pkt3a = netmsg.decode_c2s(bytes([0x3A, 0x03, 0x04]))
        self.assertEqual(pkt3a.fields, {"stat_id": 3, "count_minus_1": 4})
        self.assertEqual(pkt3a.derived["spend_count"], 5)

        # 0x3C SelectSkill: bit 31 is_left
        raw3c = struct.pack("<BII", 0x3C, 0x80000036, 0xFFFFFFFF)
        pkt3c = netmsg.decode_c2s(raw3c)
        self.assertEqual(pkt3c.derived, {"skill_id": 0x36, "is_left": True})

        # 0x51 BindHotkey: 0x7FFF -> clear sentinel 0xFFFFFFFF, bit 15 is_left
        raw51_set = struct.pack("<BHHI", 0x51, 0x802A, 5, 0xFFFFFFFF)
        pkt51_set = netmsg.decode_c2s(raw51_set)
        self.assertEqual(pkt51_set.derived, {"skill_id": 0x2A, "is_left": True})
        raw51_clr = struct.pack("<BHHI", 0x51, 0x7FFF, 5, 0xFFFFFFFF)
        pkt51_clr = netmsg.decode_c2s(raw51_clr)
        self.assertEqual(pkt51_clr.derived, {"skill_id": 0xFFFFFFFF, "is_left": False})

    def test_variable_chat_0x14_and_0x15(self) -> None:
        # Standard 0x15 whisper: op, unused_1, style, "hello\0", "Akara\0", extra_len=0
        raw15 = b"\x15\x01\x00hello\x00Akara\x00\x00TRAILING"
        self.assertEqual(netmsg.c2s_packet_length(raw15), 6 + 5 + 5)
        pkt15 = netmsg.decode_c2s(raw15)
        self.assertEqual(pkt15.length, 16)
        self.assertEqual(pkt15.derived["message_text"], "hello")
        self.assertEqual(pkt15.derived["target_text"], "Akara")
        self.assertFalse(pkt15.derived["has_0xff_char"])
        self.assertEqual(pkt15.fields["extra_len"], 0)
        self.assertEqual(pkt15.fields["extra_bytes"], b"")

        # Positive extra_len adds trailing bytes to SrvPacketGetSize total
        raw14_extra = b"\x14\x00\x02hi\x00\x00\x03ABC"
        self.assertEqual(netmsg.c2s_packet_length(raw14_extra), 6 + 2 + 0 + 3)
        pkt14 = netmsg.decode_c2s(raw14_extra)
        self.assertEqual(pkt14.fields["extra_len"], 3)
        self.assertEqual(pkt14.fields["extra_bytes"], b"ABC")

        # Incomplete 0x15 (missing trailing extra_len byte or NUL)
        with self.assertRaises(netmsg.IncompletePacketError):
            netmsg.c2s_packet_length(b"\x15\x01\x00hello\x00Akara\x00")
        with self.assertRaises(netmsg.IncompletePacketError):
            netmsg.c2s_packet_length(b"\x15\x01\x00hello")

        # Overlong > 0x0204 (516 B) rejected by SrvPacketFrame cap
        overlong = b"\x15\x01\x00" + (b"A" * 515) + b"\x00\x00\x00"
        with self.assertRaises(netmsg.PacketError):
            netmsg.c2s_packet_length(overlong)

    def test_variable_0x66_length_and_clamp(self) -> None:
        # 0-byte payload -> 3 bytes
        pkt0 = netmsg.decode_c2s(b"\x66\x00\x00EXTRA")
        self.assertEqual(pkt0.length, 3)
        self.assertEqual(pkt0.fields["payload"], b"")
        self.assertFalse(pkt0.derived["clamped"])

        # Max 509-byte payload (0x01FD) -> 512 bytes
        raw509 = struct.pack("<BH", 0x66, 509) + (b"\x42" * 509)
        pkt509 = netmsg.decode_c2s(raw509)
        self.assertEqual(pkt509.length, 512)
        self.assertEqual(len(pkt509.fields["payload"]), 509)
        self.assertFalse(pkt509.derived["clamped"])

        # > 509 (0x01FE = 510) clamped to 0 -> 3 bytes!
        raw510 = struct.pack("<BH", 0x66, 510) + (b"\x42" * 10)
        pkt510 = netmsg.decode_c2s(raw510)
        self.assertEqual(pkt510.length, 3)
        self.assertEqual(pkt510.fields["payload"], b"")
        self.assertTrue(pkt510.derived["clamped"])

        # Incomplete 0x66
        with self.assertRaises(netmsg.IncompletePacketError):
            netmsg.c2s_packet_length(b"\x66\x04")
        with self.assertRaises(netmsg.IncompletePacketError):
            netmsg.c2s_packet_length(b"\x66\x04\x00\x01\x02")

    def test_short_fixed_buffers_and_s2c_placeholder(self) -> None:
        with self.assertRaises(netmsg.IncompletePacketError):
            netmsg.c2s_packet_length(b"")
        with self.assertRaises(netmsg.IncompletePacketError):
            netmsg.c2s_packet_length(b"\x18\x01\x02\x03")
        self.assertEqual(netmsg.S2C_OPCODES, {})
        with self.assertRaises(NotImplementedError):
            netmsg.decode_s2c(b"\x01")


if __name__ == "__main__":
    unittest.main()
