"""Unit tests for tools/netmsg.py (Plan 0061 Phases 1.1 & 1.2: C2S and S2C packet tables & decoders)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import struct
import sys
import tempfile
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

    def test_short_fixed_buffers(self) -> None:
        with self.assertRaises(netmsg.IncompletePacketError):
            netmsg.c2s_packet_length(b"")
        with self.assertRaises(netmsg.IncompletePacketError):
            netmsg.c2s_packet_length(b"\x18\x01\x02\x03")


def _pack_lsb_bits(fields: list[tuple[int, int]], total_bytes: int) -> bytes:
    acc = 0
    bit_pos = 0
    for val, nbits in fields:
        mask = (1 << nbits) - 1
        acc |= (val & mask) << bit_pos
        bit_pos += nbits
    if bit_pos > total_bytes * 8:
        raise ValueError("bit overflow")
    return acc.to_bytes(total_bytes, "little")


class TestNetMsgS2C(unittest.TestCase):
    def test_schema_invariants_and_counts(self) -> None:
        netmsg.validate_s2c_schema()
        counts = netmsg.s2c_summary_counts()
        self.assertEqual(counts["total_slots"], 175)
        self.assertEqual(
            counts["by_kind"],
            {"live": 121, "client_stub": 13, "disabled": 37, "uncalled_builder": 4},
        )
        self.assertEqual(
            counts["by_dispatch_stage"],
            {"noop": 9, "immediate": 110, "deferred_unit": 19, "disabled": 37},
        )
        self.assertEqual(counts["distinct_f0_handlers"], 107)
        self.assertEqual(counts["distinct_f2_handlers"], 20)
        self.assertEqual(counts["distinct_client_handlers"], 127)
        self.assertEqual(counts["opcodes_with_server_builders"], 128)
        self.assertEqual(counts["disabled_with_uncalled_builders"], 3)
        self.assertEqual(counts["distinct_server_builders"], 120)
        self.assertEqual(counts["handler_size_discrepancies"], 2)
        self.assertEqual(
            counts["by_size_rule"],
            {
                -1: 12, 0: 37, 1: 12, 2: 5, 3: 4, 4: 1, 5: 4, 6: 13, 7: 14, 8: 9,
                9: 2, 10: 7, 11: 5, 12: 6, 13: 8, 14: 3, 15: 3, 16: 7, 17: 2, 18: 2,
                20: 1, 21: 3, 24: 1, 26: 3, 29: 1, 32: 1, 33: 1, 38: 1, 40: 2, 42: 1,
                90: 2, 97: 1, 103: 1,
            },
        )

    def test_symbols_csv_matches_all_s2c_handlers_and_builders(self) -> None:
        errs = netmsg.verify_s2c_against_symbols(ROOT / "re" / "symbols.csv")
        self.assertEqual(errs, [])

    def test_binary_tables_and_xrefs_match_game_exe(self) -> None:
        exe_path = ROOT / "workspace" / "install" / "app" / "game.exe"
        if not exe_path.is_file():
            self.skipTest("workspace/install/app/game.exe not present")
        errs = netmsg.verify_s2c_against_exe(exe_path)
        self.assertEqual(errs, [])

    def test_disabled_discrepancy_and_pregame_opcodes(self) -> None:
        self.assertEqual(netmsg.clt_packet_get_size(b""), (0, 0))
        # 0x17 ({0x0045C900, -1, 0x0045D260}) and 0x80 ({NULL, 4, NULL}) are 0 in g_CltPacketSizes
        self.assertEqual(netmsg.S2C_OPCODES[0x17].handler_size, -1)
        self.assertEqual(netmsg.S2C_OPCODES[0x17].f2_addr, 0x0045D260)
        self.assertEqual(netmsg.S2C_OPCODES[0x80].handler_size, 4)
        self.assertEqual(netmsg.S2C_OPCODES[0x80].f0_addr, 0)
        for op in (0x17, 0x2B, 0x30, 0x80, 0x83, 0x84, 0x88, 0xAD):
            buf = bytes([op]) + b"\x00" * 24
            self.assertEqual(netmsg.clt_packet_get_size(buf), (0, 0))
            with self.assertRaises(netmsg.PacketError):
                netmsg.s2c_packet_length(buf)

        # Pre-game/system S2C opcodes 0xAF..0xB4 work in clt_packet_get_size but are rejected by s2c_packet_length
        self.assertEqual(netmsg.clt_packet_get_size(b"\xaf\x00"), (1, 2))
        self.assertEqual(netmsg.clt_packet_get_size(b"\xaf\x05\x11\x22"), (1, 6))
        self.assertEqual(netmsg.clt_packet_get_size(b"\xb0"), (1, 1))
        self.assertEqual(netmsg.clt_packet_get_size(b"\xb1\x00"), (0, 0))
        self.assertEqual(netmsg.clt_packet_get_size(b"\xb2"), (1, 53))
        self.assertEqual(netmsg.clt_packet_get_size(b"\xb3\x10" + b"\x00" * 6), (1, 23))
        self.assertEqual(netmsg.clt_packet_get_size(b"\xb4"), (1, 5))
        self.assertEqual(netmsg.clt_packet_get_size(b"\xb5"), (0, 0))
        for op in (0xAF, 0xB0, 0xB2, 0xB3, 0xB4, 0xB5, 0xFF):
            with self.assertRaises(netmsg.PacketError):
                netmsg.s2c_packet_length(bytes([op]) + b"\x05" + b"\x00" * 60)

    def test_fixed_s2c_immediate_and_deferred_decoding(self) -> None:
        # 0x00 GameLoading (1B valid in-game S2C no-op)
        pkt00 = netmsg.decode_s2c(b"\x00\x97")
        self.assertEqual(pkt00.opcode, 0x00)
        self.assertEqual(pkt00.length, 1)
        self.assertEqual(pkt00.mode_gate, "noop")

        # 0x03 LoadAct (12B)
        raw03 = struct.pack("<BBIBHI", 0x03, 2, 0xCAFEBABE, 0, 0, 0)[:1] + struct.pack(
            "<BIHI", 2, 0xCAFEBABE, 40, 0x13572468
        )
        pkt03 = netmsg.decode_s2c(raw03)
        self.assertEqual(pkt03.length, 12)
        self.assertEqual(
            pkt03.fields,
            {"act": 2, "map_seed": 0xCAFEBABE, "town_level_id": 40, "act_misc_seed": 0x13572468},
        )

        # 0x67 NpcMove (16B, deferred_unit f2 handler, signed i16 vel_override)
        raw67 = struct.pack("<BIBHHBBBhB", 0x67, 0x10203040, 0x17, 5100, 5200, 1, 3, 2, -120, 0)
        pkt67 = netmsg.decode_s2c(raw67)
        self.assertEqual(pkt67.mode_gate, "deferred_unit")
        self.assertEqual(pkt67.handler_addr, 0x0045CDE0)
        self.assertEqual(pkt67.fields["vel_override"], -120)
        self.assertEqual(pkt67.fields["move_type"], 0x17)

        # 0x7B AssignSkillHotkey (8B) and 0x9B MercDeadInfo (7B)
        pkt7b = netmsg.decode_s2c(struct.pack("<BHI", 0x7B, 0, 0)[:1] + struct.pack("<BHI", 3, 0x8036, 0xFFFFFFFF))
        self.assertEqual(pkt7b.derived, {"skill_id": 0x36, "is_left": True})
        pkt7b_clr = netmsg.decode_s2c(struct.pack("<BBHI", 0x7B, 3, 0x0FFF, 0xFFFFFFFF))
        self.assertEqual(pkt7b_clr.derived, {"skill_id": 0xFFFFFFFF, "is_left": False})

        pkt9b = netmsg.decode_s2c(struct.pack("<BHI", 0x9B, 1234, 50000))
        self.assertEqual(pkt9b.fields, {"merc_name_id": 1234, "revive_cost": 50000})
        self.assertEqual(pkt9b.derived["client_revive_cost_u16"], 50000)

    def test_bitpacked_0x18_0x95_and_0x96(self) -> None:
        # 0x18 (15B = 120b): 8b op, 15b hp, 15b mp, 15b stam, 7b hpreg, 7b mpreg, 16b x, 16b y, 8b vx, 8b vy, 5b pad
        raw18 = _pack_lsb_bits(
            [
                (0x18, 8),
                (450, 15),
                (210, 15),
                (800, 15),
                (12, 7),
                (34, 7),
                (5123, 16),
                (5089, 16),
                (0x80, 8),  # 0x80 stays +128 per cmp eax, 0x80; jle
                (0x81, 8),  # 0x81 becomes -127
                (0, 5),
            ],
            15,
        )
        pkt18 = netmsg.decode_s2c(raw18)
        self.assertEqual(pkt18.length, 15)
        self.assertEqual(pkt18.derived["hp"], 450)
        self.assertEqual(pkt18.derived["mp"], 210)
        self.assertEqual(pkt18.derived["stamina"], 800)
        self.assertEqual(pkt18.derived["hp_regen"], 12)
        self.assertEqual(pkt18.derived["mp_regen"], 34)
        self.assertEqual((pkt18.derived["x"], pkt18.derived["y"]), (5123, 5089))
        self.assertEqual((pkt18.derived["vx"], pkt18.derived["vy"]), (128, -127))

        # 0x95 (13B = 104b)
        raw95 = _pack_lsb_bits(
            [(0x95, 8), (100, 15), (200, 15), (300, 15), (4000, 16), (4100, 16), (0xFF, 8), (5, 8), (0, 3)],
            13,
        )
        pkt95 = netmsg.decode_s2c(raw95)
        self.assertEqual((pkt95.derived["hp"], pkt95.derived["vx"], pkt95.derived["vy"]), (100, -1, 5))

        # 0x96 (9B = 72b)
        raw96 = _pack_lsb_bits([(0x96, 8), (777, 15), (6000, 16), (6100, 16), (10, 8), (0xFE, 8), (0, 1)], 9)
        pkt96 = netmsg.decode_s2c(raw96)
        self.assertEqual((pkt96.derived["stamina"], pkt96.derived["vx"], pkt96.derived["vy"]), (777, 10, -2))

    def test_pkt3e_5field_bitstream_and_34byte_server_queue_tail(self) -> None:
        # Encode 5-field 0x3E bitstream:
        # 1) item_guid = 0x1234 (1b=1, 1b=0, 16b=0x1234)
        # 2) flag_bit = 1 (1b=1)
        # 3) stat_id = 70 (quantity, 9b=70)
        # 4) value = 25 (1b=0, 8b=25)
        # 5) stat_param = 0x0201 (1b=1, 16b=0x0201) -> total 18+1+9+9+17 = 54 bits -> 7 bytes -> pkt_len = 9
        bs = _pack_lsb_bits(
            [
                (1, 1), (0, 1), (0x1234, 16),
                (1, 1),
                (70, 9),
                (0, 1), (25, 8),
                (1, 1), (0x0201, 16),
            ],
            7,
        )
        pkt3e_bytes = bytes([0x3E, 9]) + bs
        # Server sub_0053D130_SendItemStat3E queues a 34-byte zeroed stack buffer!
        queued_34 = pkt3e_bytes + b"\x00" * (34 - len(pkt3e_bytes))
        self.assertEqual(len(queued_34), 34)

        stream_pkts = netmsg.decode_s2c_stream(queued_34)
        self.assertEqual(len(stream_pkts), 1 + (34 - 9))
        p0 = stream_pkts[0]
        self.assertEqual(p0.opcode, 0x3E)
        self.assertEqual(p0.length, 9)
        self.assertEqual(p0.derived["item_guid"], 0x1234)
        self.assertEqual(p0.derived["flag_bit"], 1)
        self.assertEqual(p0.derived["stat_id"], 70)
        self.assertEqual(p0.derived["value"], 25)
        self.assertEqual(p0.derived["stat_param"], 0x0201)
        self.assertTrue(all(p.opcode == 0x00 and p.length == 1 for p in stream_pkts[1:]))

    def test_all_remaining_variable_length_s2c_opcodes(self) -> None:
        # 0x16 MultipleUnitCoords: server writes pkt_len = 9 * count + 13 (9 trailing zero pad bytes)
        ent0 = struct.pack("<BIHH", 0, 101, 5000, 5010)
        ent1 = struct.pack("<BIHH", 1, 202, 5020, 5030)
        raw16 = struct.pack("<BHB", 0x16, 9 * 2 + 13, 2) + ent0 + ent1 + (b"\x00" * 9)
        pkt16 = netmsg.decode_s2c(raw16)
        self.assertEqual(pkt16.length, 31)
        self.assertEqual(len(pkt16.derived["units"]), 2)
        self.assertEqual(pkt16.derived["units"][1], {"unit_type": 1, "unit_guid": 202, "x": 5020, "y": 5030})
        self.assertEqual(len(pkt16.fields["trailing_pad"]), 9)

        # 0x26 ChatMessage
        raw26 = struct.pack("<BBBBIBB", 0x26, 1, 0, 0, 77, 4, 0) + b"Cain\x00Stay awhile\x00EXTRA"
        pkt26 = netmsg.decode_s2c(raw26)
        self.assertEqual(pkt26.length, 10 + 5 + 12)
        self.assertEqual(pkt26.derived["sender_text"], "Cain")
        self.assertEqual(pkt26.derived["message_text"], "Stay awhile")

        # 0x5B PlayerInGame: 36 + len(guild_tag) + len(guild_name)
        cname_fixed = b"Sorceress\x00" + b"\x00" * 6
        tail = b"TAG\x00GuildName\x00"
        raw5b = struct.pack("<BHIB16sHHHHH", 0x5B, 34 + len(tail), 1, 1, cname_fixed, 85, 0xFFFF, 0, 0, 4) + tail
        pkt5b = netmsg.decode_s2c(raw5b)
        self.assertEqual(pkt5b.length, 48)
        self.assertEqual(
            pkt5b.derived,
            {"char_name_text": "Sorceress", "guild_tag_text": "TAG", "guild_name_text": "GuildName"},
        )

        # 0x94 BaseSkillLevels: 6 + 3 * count
        raw94 = struct.pack("<BBIHBHB", 0x94, 2, 0x11112222, 36, 1, 54, 20)
        pkt94 = netmsg.decode_s2c(raw94)
        self.assertEqual(pkt94.length, 12)
        self.assertEqual(
            pkt94.derived["skills"],
            [{"skill_id": 36, "base_level": 1}, {"skill_id": 54, "base_level": 20}],
        )

        # 0x9C WorldItemAction & 0x9D OwnedItemAction
        raw9c = struct.pack("<BBBBI", 0x9C, 0, 12, 4, 0xAABBCCDD) + b"\x11\x22\x33\x44"
        pkt9c = netmsg.decode_s2c(raw9c)
        self.assertEqual(pkt9c.length, 12)
        self.assertEqual(pkt9c.fields["item_guid"], 0xAABBCCDD)
        self.assertEqual(pkt9c.fields["item_bitstream"], b"\x11\x22\x33\x44")

        raw9d = struct.pack("<BBBBIBI", 0x9D, 6, 15, 1, 0x1234, 0, 1) + b"\xaa\xbb"
        pkt9d = netmsg.decode_s2c(raw9d)
        self.assertEqual(pkt9d.length, 15)
        self.assertEqual(pkt9d.fields["owner_unit_guid"], 1)

        # 0xA6 UnknownPacketA6 (u16 at +2)
        raw_a6 = struct.pack("<BBHH", 0xA6, 1, 6, 0x4321)
        pkt_a6 = netmsg.decode_s2c(raw_a6)
        self.assertEqual(pkt_a6.length, 6)
        self.assertEqual(pkt_a6.fields["payload"], b"\x21\x43")

        # 0xA8 SetState & 0xAA AddUnitStates
        pkt_a8 = netmsg.decode_s2c(struct.pack("<BBIBB", 0xA8, 0, 1, 10, 32) + b"\xff\x01")
        self.assertEqual(pkt_a8.length, 10)
        self.assertEqual(pkt_a8.fields["state_id"], 32)
        pkt_aa = netmsg.decode_s2c(struct.pack("<BBIB", 0xAA, 1, 99, 9) + b"\x80\x00")
        self.assertEqual(pkt_aa.length, 9)

        # 0xAC AssignMonster
        raw_ac = struct.pack("<BIHHHBB", 0xAC, 500, 365, 5100, 5120, 128, 15) + b"\x01\x00"
        pkt_ac = netmsg.decode_s2c(raw_ac)
        self.assertEqual(pkt_ac.length, 15)
        self.assertEqual(pkt_ac.fields["mon_class_id"], 365)
        self.assertEqual(pkt_ac.derived["mon_mode"], 1)

        # 0xAE WardenRequest (<= 509 and > 509 clamp to 0 -> 3 B)
        pkt_ae = netmsg.decode_s2c(struct.pack("<BH", 0xAE, 4) + b"ABCD" + b"TAIL")
        self.assertEqual(pkt_ae.length, 7)
        self.assertFalse(pkt_ae.derived["clamped"])
        pkt_ae_clamp = netmsg.decode_s2c(struct.pack("<BH", 0xAE, 510) + b"ABCD")
        self.assertEqual(pkt_ae_clamp.length, 3)
        self.assertTrue(pkt_ae_clamp.derived["clamped"])

    def test_s2c_truncation_and_malformed_bounds(self) -> None:
        with self.assertRaises(netmsg.IncompletePacketError):
            netmsg.s2c_packet_length(b"")
        with self.assertRaises(netmsg.IncompletePacketError):
            netmsg.s2c_packet_length(b"\x03\x01\x02")
        with self.assertRaises(netmsg.IncompletePacketError):
            netmsg.s2c_packet_length(b"\x26" + b"\x00" * 9 + b"NoSecondNul\x00")
        with self.assertRaises(netmsg.IncompletePacketError):
            netmsg.s2c_packet_length(b"\xac" + b"\x00" * 11 + b"\x14\x00")
        # Header length smaller than fixed header or > 0x0204 rejected
        with self.assertRaises(netmsg.PacketError):
            netmsg.s2c_packet_length(b"\xac" + b"\x00" * 11 + b"\x08")
        with self.assertRaises(netmsg.PacketError):
            netmsg.decode_s2c(b"\x9c\x00\x05\x00\x00")
        with self.assertRaises(netmsg.PacketError):
            netmsg.s2c_packet_length(struct.pack("<BHB", 0x16, 0x0205, 1) + b"\x00" * 20)


class TestNetMsgCheckLog(unittest.TestCase):
    def test_byte_accounting_covers_every_fixed_and_variable_opcode(self) -> None:
        # Every fixed-size C2S opcode (size_rule > 0) has 0 unaccounted offsets
        for op, spec in netmsg.C2S_OPCODES.items():
            if spec.size_rule > 0:
                pkt = netmsg.decode_c2s(bytes([op]) + b"\x00" * (spec.size_rule - 1))
                acct = netmsg.packet_byte_accounting(pkt)
                self.assertEqual(acct["unaccounted_offsets"], (), f"C2S 0x{op:02X}")
                self.assertEqual(
                    len(acct["read_offsets"]) + len(acct["unread_offsets"]),
                    spec.size_rule,
                )
        # Variable C2S opcodes (0x14, 0x15, 0x66)
        pkt15 = netmsg.decode_c2s(b"\x15\x01\x00hello\x00Akara\x00\x02XY")
        acct15 = netmsg.packet_byte_accounting(pkt15)
        self.assertEqual(acct15["unaccounted_offsets"], ())
        self.assertIn(1, acct15["unread_offsets"])  # +1 unused_1

        pkt1a = netmsg.decode_c2s(struct.pack("<BIB3s", 0x1A, 42, 4, b"\xaa\xbb\xcc"))
        acct1a = netmsg.packet_byte_accounting(pkt1a)
        self.assertEqual(acct1a["unaccounted_offsets"], ())
        self.assertEqual(acct1a["unread_offsets"], (6, 7, 8))

        pkt66 = netmsg.decode_c2s(struct.pack("<BH", 0x66, 3) + b"abc")
        acct66 = netmsg.packet_byte_accounting(pkt66)
        self.assertEqual(acct66["unaccounted_offsets"], ())

        # Every fixed-size S2C opcode (size_rule > 0) has 0 unaccounted offsets
        for op, sspec in netmsg.S2C_OPCODES.items():
            if sspec.size_rule > 0:
                pkt = netmsg.decode_s2c(bytes([op]) + b"\x00" * (sspec.size_rule - 1))
                acct = netmsg.packet_byte_accounting(pkt)
                self.assertEqual(acct["unaccounted_offsets"], (), f"S2C 0x{op:02X}")
                self.assertEqual(
                    len(acct["read_offsets"]) + len(acct["unread_offsets"]),
                    sspec.size_rule,
                )
        # Variable S2C opcodes (0x16, 0x26, 0x3E, 0x5B, 0x94, 0x9C, 0x9D, 0xA8, 0xAA, 0xAC)
        raw16 = struct.pack("<BHBBIHH", 0x16, 22, 1, 0, 101, 5000, 5010) + (b"\x00" * 9)
        acct16 = netmsg.packet_byte_accounting(netmsg.decode_s2c(raw16))
        self.assertEqual(acct16["unaccounted_offsets"], ())
        self.assertEqual(len(acct16["unread_offsets"]), 9)

        raw26 = struct.pack("<BBBBIBB", 0x26, 1, 0, 0, 77, 4, 0) + b"Cain\x00Hi\x00"
        self.assertEqual(
            netmsg.packet_byte_accounting(netmsg.decode_s2c(raw26))["unaccounted_offsets"], ()
        )

    def test_check_capture_logs_valid_and_34byte_0x3e_stream(self) -> None:
        raw_c2s_03 = struct.pack("<BHH", 0x03, 5100, 5040)
        raw_c2s_1a = struct.pack("<BIB3s", 0x1A, 77, 4, b"\x00\x00\x00")
        raw_s2c_03 = struct.pack("<BBIHI", 0x03, 3, 0x12345678, 103, 0x87654321)
        raw_s2c_67 = struct.pack("<BIBHHBBBhB", 0x67, 1001, 0x17, 5100, 5040, 1, 2, 0, 0, 0)
        bs_3e = _pack_lsb_bits(
            [(1, 1), (0, 1), (0x1234, 16), (1, 1), (70, 9), (0, 1), (19, 8), (0, 1), (0, 8)],
            6,
        )
        pkt3e_8 = bytes([0x3E, 8]) + bs_3e
        queued_34 = pkt3e_8 + (b"\x00" * 26)
        batch_bytes = raw_s2c_03 + raw_s2c_67 + queued_34

        lines = [
            "# d2run seed=6101",
            "RDY",
            f"CSZ 1 5 5 5 {raw_c2s_03.hex()}",
            f"C2S 1 5 {raw_c2s_03.hex()} f=10 ret=0x0053f45e plr=0x04001000",
            "C2SR 1 0x03 rc=0 f=10",
            f"CSZ 2 9 9 9 {raw_c2s_1a.hex()}",
            f"C2S 2 9 {raw_c2s_1a.hex()} f=12 ret=0x0053f45e plr=0x04001000",
            "C2SR 2 0x1a rc=0 f=12",
            f"S2C 1 12 {raw_s2c_03.hex()} f=10 cli=0x05000000 ret=0x0053b3b5 caller=0x0053ac27",
            f"S2C 2 16 {raw_s2c_67.hex()} f=11 cli=0x05000000 ret=0x0053b770 caller=0x005a1000",
            f"S2C 3 34 {queued_34.hex()} f=12 cli=0x05000000 ret=0x0053d205 caller=0x0055f000",
            f"CLF 1 {len(batch_bytes)} {batch_bytes.hex()} ns_ret=0x0052e3ba",
            f"CPD 1 12 1 12 {raw_s2c_03.hex()}",
            f"CPD 2 16 1 16 {raw_s2c_67.hex()}",
            f"CPD 3 8 1 8 {pkt3e_8.hex()}",
            *(f"CPD {4 + i} 1 1 1 00" for i in range(26)),
            f"CDU 1 16 {raw_s2c_67.hex()} f2=0x0045cde0 ut=1 uid=1001 stride=26",
        ]
        with tempfile.TemporaryDirectory() as td:
            lp = Path(td) / "test.log"
            lp.write_text("\n".join(lines) + "\n", encoding="utf-8")
            rep = netmsg.check_capture_logs([lp], symbols_csv_path=ROOT / "re" / "symbols.csv")
            self.assertTrue(rep["ok"], rep["errors"])
            t = rep["totals"]
            self.assertEqual(t["c2s_packets"], 2)
            self.assertEqual(t["c2s_bytes"], 14)
            self.assertEqual(t["c2s_declared_unread_pad_bytes"], 3)
            self.assertEqual(t["c2s_unaccounted_bytes"], 0)
            self.assertEqual(t["s2c_queue_calls"], 3)
            self.assertEqual(t["s2c_framed_packets"], 2 + 1 + 26)
            self.assertEqual(t["s2c_bytes"], 12 + 16 + 34)
            self.assertEqual(t["s2c_0x3e_calls_34b"], 1)
            self.assertEqual(t["s2c_0x3e_trailing_0x00_packets"], 26)
            self.assertEqual(t["decode_errors"], 0)
            txt = netmsg.format_check_log_report(rep)
            self.assertIn("RESULT OK", txt)
            self.assertIn("sub_0053D130_SendItemStat3E", txt)

    def test_check_capture_logs_rejects_trailing_bytes_and_errors(self) -> None:
        bad_lines = [
            "C2S 1 6 03ec13b01399 f=10 ret=0x0053f45e",  # 0x03 is 5B, logged_len 6B -> unconsumed byte!
            "LOGERR netmsg RuntimeError('boom')",
        ]
        with tempfile.TemporaryDirectory() as td:
            lp = Path(td) / "bad.log"
            lp.write_text("\n".join(bad_lines) + "\n", encoding="utf-8")
            rep = netmsg.check_capture_logs([lp])
            self.assertFalse(rep["ok"])
            self.assertEqual(len(rep["errors"]), 2)


class TestNetMsgHuffmanAndFraming(unittest.TestCase):
    def test_canonical_table_build_and_prefix_free_invariants(self) -> None:
        tbl = netmsg.build_huffman_tables(netmsg.HUFF_BITLENS)
        self.assertEqual(len(tbl.bit_lens), 256)
        self.assertEqual(min(tbl.bit_lens), 1)
        self.assertEqual(max(tbl.bit_lens), 11)
        self.assertEqual(dict(sorted(Counter(tbl.bit_lens).items())), netmsg.HUFF_EXPECTED_HISTOGRAM)
        # Exact Kraft sum == 1.0 (2048 / 2048)
        self.assertEqual(sum(1 << (11 - b) for b in tbl.bit_lens), 2048)
        self.assertEqual(max(tbl.codes), 0x8B)
        self.assertEqual(len(tbl.dec_ptrs), 256)
        self.assertEqual(len(tbl.dec_pool), 342)
        # Key canonical codewords verified in run:2026-12-20-net-huffman-emu
        self.assertEqual((tbl.bit_lens[0x2F], tbl.codes[0x2F]), (11, 0x00))
        self.assertEqual((tbl.bit_lens[0xF8], tbl.codes[0xF8]), (10, 0x8B))
        self.assertEqual((tbl.bit_lens[0x09], tbl.codes[0x09]), (8, 0x30))
        self.assertEqual((tbl.bit_lens[0x02], tbl.codes[0x02]), (6, 0x17))
        self.assertEqual((tbl.bit_lens[0xFF], tbl.codes[0xFF]), (6, 0x1B))
        self.assertEqual((tbl.bit_lens[0x01], tbl.codes[0x01]), (4, 0x07))
        self.assertEqual((tbl.bit_lens[0x00], tbl.codes[0x00]), (1, 0x01))
        # Verify prefix-free uniqueness across all 256 MSB-first bit strings
        bit_strings = [f"{tbl.codes[s]:0{tbl.bit_lens[s]}b}" for s in range(256)]
        self.assertEqual(len(set(bit_strings)), 256)
        sorted_bs = sorted(bit_strings)
        for a, b in zip(sorted_bs, sorted_bs[1:]):
            self.assertFalse(b.startswith(a), f"prefix collision: {a} vs {b}")
        # Validation errors
        with self.assertRaises(ValueError):
            netmsg.build_huffman_tables([8] * 255)
        with self.assertRaises(ValueError):
            netmsg.build_huffman_tables([0] + [8] * 255)
        with self.assertRaises(ValueError):
            netmsg.build_huffman_tables([16] + [8] * 255)

    def test_huffman_roundtrip_all_256_bytes_and_edge_lengths(self) -> None:
        # Every single byte 0x00..0xFF
        for sym in range(256):
            raw = bytes([sym])
            comp = netmsg.huffman_compress(raw)
            self.assertIsNotNone(comp)
            assert comp is not None
            self.assertEqual(netmsg.huffman_decompress(comp), raw)

        # Length 0, 1, all 8 bit-alignment residues, all 256 asc/desc, and lengths 238/239/240/516/520
        vectors = [
            b"",
            b"\x00",
            b"\x02",
            b"\x2f",
            b"\xff",
            *(b"\x00" * k for k in range(1, 9)),
            bytes(range(256)),
            bytes(range(255, -1, -1)),
            bytes([0x09] * 238),
            bytes([0x09] * 239),
            bytes([0x09] * 240),
            bytes([0x2F] * 516),
            bytes([(i * 37 + 13) & 0xFF for i in range(516)]),
            bytes([(i * 53 + 7) & 0xFF for i in range(520)]),
        ]
        for payload in vectors:
            comp = netmsg.huffman_compress(payload, out_cap=2048)
            self.assertIsNotNone(comp)
            assert comp is not None
            dec = netmsg.huffman_decompress(comp, out_cap=2048)
            self.assertEqual(dec, payload)

    def test_trailing_zero_padding_and_corrupt_trailing_one_bit(self) -> None:
        # S2C 0x02 encodes to 6-bit 010111 + 00 pad = 0x5C
        self.assertEqual(netmsg.huffman_compress(b"\x02"), b"\x5c")
        self.assertEqual(netmsg.huffman_decompress(b"\x5c"), b"\x02")
        # Setting trailing pad bit 1 -> 0x5E decodes extra 0x00 (1-bit codeword 1_2), matching emu case
        self.assertEqual(netmsg.huffman_decompress(b"\x5e"), b"\x02\x00")
        # Single 11-bit all-zero symbol 0x2F -> two zero bytes (11 bits + 5 zero pad bits)
        self.assertEqual(netmsg.huffman_compress(b"\x2f"), b"\x00\x00")
        self.assertEqual(netmsg.huffman_decompress(b"\x00\x00"), b"\x2f")
        # Trailing 1..7 zero bits alone never emit a symbol (0x2F is 11 > 7 bits)
        self.assertEqual(netmsg.huffman_decompress(b""), b"")
        self.assertEqual(netmsg.huffman_decompress(b"\x00"), b"")

    def test_overflow_guards(self) -> None:
        self.assertIsNone(netmsg.huffman_compress(b"\x00", out_cap=0))
        self.assertIsNone(netmsg.huffman_compress(b"\x00", out_cap=-1))
        self.assertIsNone(netmsg.huffman_compress(b"\x2f\x2f", out_cap=1))  # mid-byte overflow
        self.assertIsNone(netmsg.huffman_compress(b"\x2f", out_cap=1))  # tail-byte overflow
        self.assertEqual(netmsg.huffman_compress(b"", out_cap=0), b"")

        self.assertIsNone(netmsg.huffman_decompress(b"\x80", out_cap=0))
        self.assertIsNone(netmsg.huffman_decompress(b"\x80", out_cap=-1))
        self.assertIsNone(netmsg.huffman_decompress(b"\xe0", out_cap=2))  # 3x 0x00 into cap 2
        self.assertEqual(netmsg.huffman_decompress(b"\xe0", out_cap=3), b"\x00\x00\x00")

    def test_s2c_tcp_framing_0xf0_threshold_and_raw_bypasses(self) -> None:
        # Raw bypasses: AF 01 (flags=0, b0=0xAF) and flags=2
        self.assertEqual(netmsg.frame_s2c_tcp(b"\xaf\x01", flags=0), b"\xaf\x01")
        self.assertEqual(netmsg.frame_s2c_tcp(b"\xfb\x00\x01", flags=2), b"\xfb\x00\x01")
        # S2C 0x02 -> wire 02 5C
        self.assertEqual(netmsg.frame_s2c_tcp(b"\x02", flags=1), b"\x02\x5c")

        # 0xF0 threshold using 8-bit symbol 0x09 (1 compressed byte per input byte)
        f_238 = netmsg.frame_s2c_tcp(b"\x09" * 238, flags=1)
        self.assertEqual(len(f_238), 239)
        self.assertEqual(f_238[0], 0xEF)

        f_239 = netmsg.frame_s2c_tcp(b"\x09" * 239, flags=1)
        self.assertEqual(len(f_239), 241)
        self.assertEqual(f_239[:2], bytes([0xF0, 0xF1]))

        f_240 = netmsg.frame_s2c_tcp(b"\x09" * 240, flags=1)
        self.assertEqual(len(f_240), 242)
        self.assertEqual(f_240[:2], bytes([0xF0, 0xF2]))

        # Worst-case 516 B payload (all 11-bit 0x2F) -> 710 comp + 2 hdr = 712 (0x2C8 -> F2 C8)
        f_516 = netmsg.frame_s2c_tcp(b"\x2f" * 516, flags=1)
        self.assertEqual(len(f_516), 712)
        self.assertEqual(f_516[:2], bytes([0xF2, 0xC8]))

        # Bounds enforcement
        with self.assertRaises(netmsg.PacketError):
            netmsg.frame_s2c_tcp(b"", flags=1)
        with self.assertRaises(netmsg.PacketError):
            netmsg.frame_s2c_tcp(b"\x00" * 517, flags=1)

    def test_unframe_concatenated_streams_partial_tails_and_pre_af(self) -> None:
        p1 = b"\x09" * 238  # 1-byte header max (239 B wire)
        p2 = b"\x09" * 239  # 2-byte header min (241 B wire)
        p3 = b"\x02\x00\x01\xff"
        p4 = b"\x2f" * 40
        f0 = netmsg.frame_s2c_tcp(b"\xaf\x01", flags=0)
        f1 = netmsg.frame_s2c_tcp(p1, flags=1)
        f2 = netmsg.frame_s2c_tcp(p2, flags=1)
        f3 = netmsg.frame_s2c_tcp(p3, flags=1)
        f4 = netmsg.frame_s2c_tcp(p4, flags=1)

        # Single-call unframe starting at raw AF 01 + 3 complete frames + 10-byte partial tail
        stream = f0 + f1 + f2 + f3 + f4[:10]
        frames, rem = netmsg.unframe_s2c_tcp(stream, compressed=False)
        self.assertEqual(frames, [b"\xaf\x01", p1, p2, p3])
        self.assertEqual(rem, f4[:10])

        # Finish partial frame with remaining bytes
        frames2, rem2 = netmsg.unframe_s2c_tcp(rem + f4[10:], compressed=True)
        self.assertEqual(frames2, [p4])
        self.assertEqual(rem2, b"")

        # Incremental 1-byte trickle across raw AF 01 and all 4 frames
        unframer = netmsg.S2CStreamUnframer(compressed=False)
        got: list[bytes] = []
        full_wire = f0 + f1 + f2 + f3 + f4
        for i in range(len(full_wire)):
            got.extend(unframer.feed(full_wire[i : i + 1]))
        self.assertTrue(unframer.compressed)
        self.assertEqual(unframer.pending, b"")
        self.assertEqual(got, [b"\xaf\x01", p1, p2, p3, p4])

        # Malformed headers rejected
        for bad in (b"\x00\x00", b"\x01\x00", b"\xf0\xf0\x00"):
            with self.assertRaises(netmsg.PacketError):
                netmsg.unframe_s2c_tcp(bad, compressed=True)
        with self.assertRaises(netmsg.PacketError):
            netmsg.unframe_s2c_tcp(b"\x02\x5c", compressed=False)

    def test_huffman_doc_grid_matches_constant_without_game_exe(self) -> None:
        doc_path = ROOT / "docs" / "tables" / "NetHuffmanTable.md"
        missing, mismatches = netmsg._check_huffman_doc(doc_path, netmsg.HUFF_BITLENS)
        self.assertEqual((missing, mismatches), (0, 0))

    def test_huffman_survey_matches_game_exe(self) -> None:
        exe_path = ROOT / "workspace" / "install" / "app" / "game.exe"
        if not exe_path.is_file():
            self.skipTest("workspace/install/app/game.exe not present")
        info, errs = netmsg.huffman_survey(exe_path)
        self.assertEqual(errs, [])
        self.assertEqual(info["survey"]["errors"], 0)
        self.assertEqual(info["survey"]["mask_rule_mismatches"], 0)
        self.assertEqual(info["survey"]["doc_missing"], 0)
        self.assertEqual(info["survey"]["doc_mismatches"], 0)


class TestNetMsgLanWire(unittest.TestCase):
    def _build_synthetic_lan_log(self, td: Path) -> tuple[Path, Path, Path, Path]:
        import hashlib

        tbl = netmsg.DEFAULT_HUFF_TABLES
        codes_sha = hashlib.sha256(bytes(tbl.codes)).hexdigest()
        ptrs_sha = hashlib.sha256(struct.pack("<256H", *tbl.dec_ptrs)).hexdigest()
        pool_sha = hashlib.sha256(tbl.dec_pool).hexdigest()

        fake_d2s = b"\x55\xaa\x55\xaa" + bytes((i * 19 + 7) & 0xFF for i in range(520))  # 524B = 255 + 255 + 14
        out_d2s = b"\x55\xaa\x55\xaa" + bytes((i * 23 + 3) & 0xFF for i in range(520))
        in_p = td / "in-join.d2s"
        out_p = td / "out-join.d2s"
        in_p.write_bytes(fake_d2s)
        out_p.write_bytes(out_d2s)

        # Build C2S join stream: 0x68 + 3x 0x6C chunks + 0x6B + 0x6D + 0x03 RunXY + 0x69 LeaveGame
        c_name = b"JoinHero\x00" + b"\x00" * 7
        pkt68 = struct.pack("<BIHBIIIB16s", 0x68, 0, 1, 1, 0x0E, 0xED5DCC50, 0x91A519B6, 0, c_name)
        chunks_6c = []
        for off in range(0, len(fake_d2s), 255):
            ch = fake_d2s[off : off + 255]
            chunks_6c.append(struct.pack("<BBI", 0x6C, len(ch), len(fake_d2s)) + ch + b"\xba")
        pkt6b = b"\x6b"
        pkt6d = struct.pack("<BIII", 0x6D, 12345, 10, 0)
        pkt03 = struct.pack("<BHH", 0x03, 5100, 5040)
        pkt69 = b"\x69"

        # Build S2C stream: raw AF 01, then compressed 0x01+0x00+0x02, large 2B-header batch (>=239 comp B),
        # save-back 0xB3 chunks, 0x05+0x06, 0xB0
        s_af = (0, b"\xaf\x01")
        s_join = (1, struct.pack("<BBIBB", 0x01, 0, 0x00100004, 1, 0) + b"\x00\x02")
        # 2B-header batch: 10x S2C 0x27 NpcSpeechInfo (40B each = 400B -> >239B compressed with high-entropy bytes)
        big_entries = bytes((i * 73 + 11) & 0xFF for i in range(32))
        s_big_raw = b"".join(struct.pack("<BBIBB32s", 0x27, 1, 100 + k, 1, 0, big_entries) for k in range(10))
        s_big = (1, s_big_raw)
        s_b3s = []
        for idx, off in enumerate(range(0, len(out_d2s), 255)):
            ch = out_d2s[off : off + 255]
            s_b3s.append((0, struct.pack("<BBBI", 0xB3, len(ch), 1 if idx == 0 else 0, len(out_d2s)) + ch))
        s_exit = (1, b"\x05\x06")
        s_b0 = (0, b"\xb0")

        s2c_seq = [s_af, s_join, s_big, *s_b3s, s_exit, s_b0]
        lines = [
            f"HUFFTBL lens={netmsg.HUFF_BITLENS_SHA256} masks={netmsg.HUFF_BITMASKS_SHA256} "
            f"codes={codes_sha} ptrs={ptrs_sha} pool={pool_sha}",
            "RDY",
            "SRVSTART port=4000 netmode=0",
            "CLTAF comp=1 sock=100 conn=1 sbuf=0x03000000",
            "CONN cid=2",
            "NSEND 1 cid=2 flags=0 len=2 ret=0x0052b73a af01",
            "WTX 1 cid=2 sock=200 req=2 sent=2 af01",
            "WRX 1 cid=2 sock=200 n=0 ",
            "DISC cid=2",
            "CONN cid=3",
        ]
        nseq = 1
        for flags, pay in s2c_seq:
            nseq += 1
            wire = netmsg.frame_s2c_tcp(pay, flags=flags, tbl=tbl)
            lines.append(f"NSEND {nseq} cid=3 flags={flags} len={len(pay)} ret=0x0052e3ba {pay.hex()}")
            lines.append(f"WTX {nseq} cid=3 sock=201 req={len(wire)} sent={len(wire)} {wire.hex()}")
        # One live HDEC sample
        c_sample = netmsg.huffman_compress(s_join[1], tbl=tbl)
        assert c_sample is not None
        lines.append(f"HDEC 1 in={len(c_sample)} out={len(s_join[1])} {c_sample.hex()} -> {s_join[1].hex()}")
        # C2S WRX lines
        c2s_seq = [pkt68, *chunks_6c, pkt6b, pkt6d, pkt03, pkt69]
        for idx, cp in enumerate(c2s_seq, 2):
            lines.append(f"WRX {idx} cid=3 sock=201 n={len(cp)} {cp.hex()}")
        lines.extend([
            "CSTATE 1 cid=3 old=0 new=1 ret=0x0052fb90",
            "CSTATE 2 cid=3 old=1 new=2 ret=0x00530224",
            "CSTATE 3 cid=3 old=2 new=3 ret=0x00530248",
            "CSTATE 4 cid=3 old=3 new=4 ret=0x0052d5b3",
            "DISC cid=3",
        ])
        lp = td / "lan.log"
        lp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return lp, in_p, out_p, td / "bad.log"

    def test_check_lan_wire_valid_and_d2s_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tds:
            td = Path(tds)
            lp, in_p, out_p, _ = self._build_synthetic_lan_log(td)
            rep = netmsg.check_lan_wire_log(lp, join_in_d2s=in_p, join_out_d2s=out_p)
            self.assertTrue(rep["ok"], rep["errors"])
            self.assertEqual(rep["totals"]["s2c_unaccounted_bytes"], 0)
            self.assertEqual(rep["totals"]["c2s_unaccounted_bytes"], 0)
            self.assertGreaterEqual(rep["totals"]["s2c_hdr_2b_frames"], 1)
            self.assertTrue(rep["d2s_checks"]["join_upload_6c"]["ok"])
            self.assertTrue(rep["d2s_checks"]["join_saveback_b3"]["ok"])
            self.assertTrue(all(rep["negative_controls"].values()))
            txt = netmsg.format_check_lan_wire_report(rep)
            self.assertIn("RESULT OK", txt)

    def test_check_lan_wire_rejects_corrupted_wire_and_bad_d2s(self) -> None:
        with tempfile.TemporaryDirectory() as tds:
            td = Path(tds)
            lp, in_p, out_p, bad_lp = self._build_synthetic_lan_log(td)
            # Corrupt one WTX compressed byte -> must fail
            txt = lp.read_text(encoding="utf-8")
            bad_lines = []
            corrupted = False
            for line in txt.splitlines():
                if not corrupted and line.startswith("WTX 3 cid=3 "):
                    parts = line.split()
                    raw = bytearray(bytes.fromhex(parts[6]))
                    raw[-1] ^= 0xFF
                    parts[6] = raw.hex()
                    line = " ".join(parts)
                    corrupted = True
                bad_lines.append(line)
            bad_lp.write_text("\n".join(bad_lines) + "\n", encoding="utf-8")
            rep_bad = netmsg.check_lan_wire_log(bad_lp, join_in_d2s=in_p, join_out_d2s=out_p)
            self.assertFalse(rep_bad["ok"])
            self.assertGreaterEqual(len(rep_bad["errors"]), 1)

            # Corrupt join_in_d2s reference -> must fail d2s equality check
            wrong_d2s = td / "wrong.d2s"
            wrong_d2s.write_bytes(b"\x00" * 524)
            rep_d2s = netmsg.check_lan_wire_log(lp, join_in_d2s=wrong_d2s)
            self.assertFalse(rep_d2s["ok"])
            self.assertFalse(rep_d2s["d2s_checks"]["join_upload_6c"]["ok"])


if __name__ == "__main__":
    unittest.main()
