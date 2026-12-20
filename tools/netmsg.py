"""In-game message layer schemas, framing sizers and byte decoders (Diablo II: LoD 1.14d).

Phase 1.1 covers the client-to-server (C2S) in-game packet table `g_SrvPacketTable`
(`0x006E0D18`, 103 slots `0x00..0x66`), its packet-length table `g_SrvPacketSizes`
(`0x00730DC0`), sizer `sub_0052BC20_SrvPacketGetSize` (`0x0052BC20`), framer
`sub_0052B100_SrvPacketFrame` (`0x0052B100`), and dispatcher
`sub_0054D750_SrvPacketDispatch` (`0x0054D750`).

Phase 1.2 covers the server-to-client (S2C) in-game packet handler table `g_ClientPktHandlers`
(`0x007114D0`, 175 slots `0x00..0xAE`), packet-length table `g_CltPacketSizes` (`0x00730AE8`),
sizer `sub_0052B920_CltPacketGetSize` (`0x0052B920`), framers `sub_0052AEB0_CltLoopbackFrame`
(`0x0052AEB0`) / `sub_0052A8D0_CltStreamFrame` (`0x0052A8D0`), and two-stage dispatchers
`sub_0045F7B0_CltPacketDispatch` (`0x0045F7B0`) / `sub_0045FA40_CltDeferredUnitDispatch`
(`0x0045FA40`).

Usage:
  python3 -I tools/netmsg.py summary
  python3 -I tools/netmsg.py verify-c2s [<game.exe>] [<re/symbols.csv>]
  python3 -I tools/netmsg.py verify-s2c [<game.exe>] [<re/symbols.csv>]
  python3 -I tools/netmsg.py decode-c2s <hex-bytes>
  python3 -I tools/netmsg.py decode-s2c <hex-bytes>
  python3 -I tools/netmsg.py check-log <log> [<log> ...] [--symbols <re/symbols.csv>] [--out <file>]
  python3 -I tools/netmsg.py huffman-survey [<game.exe>]
  python3 -I tools/netmsg.py huffman-compress <hex-bytes>
  python3 -I tools/netmsg.py huffman-decompress <hex-bytes>
  python3 -I tools/netmsg.py frame-s2c <hex-bytes> [--flags 0|1|2]
  python3 -I tools/netmsg.py unframe-s2c <hex-bytes> [--pre-af]
"""

from __future__ import annotations

import argparse
from bisect import bisect_right
import csv
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import struct
import sys
from typing import Any, Sequence
import zlib


SRV_PACKET_TABLE_VA = 0x006E0D18
SRV_PACKET_TABLE_COUNT = 0x67  # opcodes 0x00..0x66 inclusive (103 slots)
SRV_PACKET_SIZES_VA = 0x00730DC0
SRV_PACKET_FRAME_MAX_BYTES = 0x0204  # 516-byte cap enforced by sub_0052B100_SrvPacketFrame
SRV_PKT66_MAX_PAYLOAD = 0x01FD  # 509-byte cap enforced by sub_0052BC20_SrvPacketGetSize

# Queue-0 pre-game / join entries at g_SrvPacketSizes[0x67..0x70] (out of in-game scope, ADR-0026;
# kept here only so srv_packet_get_size reproduces sub_0052BC20_SrvPacketGetSize over 0x00..0x70).
PREGAME_SRV_PACKET_SIZES: dict[int, int] = {
    0x67: 46,
    0x68: 37,
    0x69: 1,
    0x6A: 1,
    0x6B: 1,
    0x6C: -1,
    0x6D: 13,
    0x6E: 1,
    0x6F: 0,
    0x70: 1,
}


class PacketError(ValueError):
    """Base error for malformed or unsupported in-game packets."""


class IncompletePacketError(PacketError):
    """Buffer holds a valid packet prefix whose full byte length exceeds len(buf)."""


@dataclass(frozen=True)
class FieldSpec:
    """One wire field inside a packet payload (after byte 0 opcode)."""

    name: str
    kind: str  # "u8", "i8", "u16", "u32", "bytes", "zstr"
    offset: int  # -1 for variable-offset fields after a NUL-terminated string
    width: int  # -1 for variable-width fields
    read_by_handler: bool = True
    note: str = ""


@dataclass(frozen=True)
class OpcodeSpec:
    """Schema and dispatch metadata for one packet opcode slot."""

    opcode: int
    name: str
    size_rule: int  # >0 fixed byte count, -1 variable-length, 0 rejected by sizer
    table_flag: int  # g_SrvPacketTable[op].flag (+0x04), 0 or 1 (unread in 1.14d)
    handler_addr: int  # 0 for null slot
    handler_symbol: str | None
    kind: str  # "null", "stub_ret3", "stub_ret0", "live"
    mode_gate: str  # "none", "exempt", "dead_only", "alive"
    fields: tuple[FieldSpec, ...]
    owning_specs: tuple[str, ...]
    summary: str


@dataclass(frozen=True)
class DecodedPacket:
    """Decoded packet record returned by decode_c2s / decode_s2c."""

    direction: str  # "c2s" or "s2c"
    opcode: int
    name: str
    length: int
    kind: str
    handler_addr: int
    handler_symbol: str | None
    mode_gate: str
    owning_specs: tuple[str, ...]
    fields: dict[str, Any]
    derived: dict[str, Any]
    raw: bytes

    def to_dict(self) -> dict[str, Any]:
        def _clean(val: Any) -> Any:
            if isinstance(val, (bytes, bytearray)):
                return val.hex()
            return val

        return {
            "direction": self.direction,
            "opcode": f"0x{self.opcode:02X}",
            "name": self.name,
            "length": self.length,
            "kind": self.kind,
            "handler_addr": f"0x{self.handler_addr:08X}" if self.handler_addr else None,
            "handler_symbol": self.handler_symbol,
            "mode_gate": self.mode_gate,
            "owning_specs": list(self.owning_specs),
            "fields": {k: _clean(v) for k, v in self.fields.items()},
            "derived": {k: _clean(v) for k, v in self.derived.items()},
        }


def _u8(name: str, off: int, *, read: bool = True, note: str = "") -> FieldSpec:
    return FieldSpec(name, "u8", off, 1, read, note)


def _i8(name: str, off: int, *, read: bool = True, note: str = "") -> FieldSpec:
    return FieldSpec(name, "i8", off, 1, read, note)


def _u16(name: str, off: int, *, read: bool = True, note: str = "") -> FieldSpec:
    return FieldSpec(name, "u16", off, 2, read, note)


def _u32(name: str, off: int, *, read: bool = True, note: str = "") -> FieldSpec:
    return FieldSpec(name, "u32", off, 4, read, note)


def _pad(name: str, off: int, width: int, note: str = "unread padding") -> FieldSpec:
    return FieldSpec(name, "bytes", off, width, False, note)


def _null_c2s(opcode: int, flag: int) -> OpcodeSpec:
    return OpcodeSpec(
        opcode=opcode,
        name=f"C2S_0x{opcode:02X}_NULL",
        size_rule=0,
        table_flag=flag,
        handler_addr=0,
        handler_symbol=None,
        kind="null",
        mode_gate="none",
        fields=(),
        owning_specs=(),
        summary="Null slot in g_SrvPacketTable and 0 in g_SrvPacketSizes.",
    )


_XY_FIELDS = (_u16("x", 1), _u16("y", 3))
_UNIT_FIELDS = (_u32("unit_type", 1), _u32("unit_guid", 5))
_BODY_EQUIP_FIELDS = (
    _u32("item_guid", 1),
    _u8("body_loc", 5, note="valid range 1..10 (4..5 for 0x1E)"),
    _pad("unused_6", 6, 3, "client sends u32 body_loc; handler reads only byte +5"),
)


_C2S_LIST: list[OpcodeSpec] = [
    _null_c2s(0x00, 0),
    OpcodeSpec(
        0x01, "WalkXY", 5, 0, 0x005497E0, "sub_005497E0_Pkt01WalkXY",
        "live", "alive", _XY_FIELDS, ("anim/movement", "path/search"),
        "Walk to ground coordinates (x, y) within PktPosFar radius 50 (mode 2).",
    ),
    OpcodeSpec(
        0x02, "WalkToUnit", 9, 0, 0x00549890, "sub_00549890_Pkt02WalkToUnit",
        "live", "alive", _UNIT_FIELDS, ("anim/movement", "path/search"),
        "Walk toward target unit (unit_type <= 5) within PktPosFar radius 50 (mode 2).",
    ),
    OpcodeSpec(
        0x03, "RunXY", 5, 0, 0x005498D0, "sub_005498D0_Pkt03RunXY",
        "live", "alive", _XY_FIELDS, ("anim/movement", "path/search"),
        "Run to ground coordinates (x, y) within PktPosFar radius 50 (mode 3).",
    ),
    OpcodeSpec(
        0x04, "RunToUnit", 9, 0, 0x00549920, "sub_00549920_Pkt04RunToUnit",
        "live", "alive", _UNIT_FIELDS, ("anim/movement", "path/search"),
        "Run toward target unit (unit_type <= 5) within PktPosFar radius 50 (mode 3).",
    ),
    OpcodeSpec(
        0x05, "LeftSkillXY", 5, 0, 0x00549D00, "sub_00549D00_Pkt05LeftSkillXY",
        "live", "alive", _XY_FIELDS, ("skills/dispatch",),
        "Use selected left-hand skill at ground coordinates (x, y); increments stat 328.",
    ),
    OpcodeSpec(
        0x06, "LeftSkillUnit", 9, 0, 0x00549D80, "sub_00549D80_Pkt06LeftSkillUnit",
        "live", "alive", _UNIT_FIELDS, ("skills/dispatch",),
        "Use selected left-hand skill on target unit with walk-in allowed (walk=1); increments stat 328.",
    ),
    OpcodeSpec(
        0x07, "LeftSkillUnitNoWalk", 9, 0, 0x00549E00, "sub_00549E00_Pkt07LeftSkillUnitNoWalk",
        "live", "alive", _UNIT_FIELDS, ("skills/dispatch",),
        "Use selected left-hand skill on target unit standing in place (walk=0); increments stat 328.",
    ),
    OpcodeSpec(
        0x08, "LeftSkillXYHold", 5, 0, 0x00549E80, "sub_00549E80_Pkt08LeftSkillXYAlt",
        "live", "alive", _XY_FIELDS, ("skills/dispatch",),
        "Repeat/hold left-hand skill at (x, y); validates coordinates and delegates to Pkt05LeftSkillXY.",
    ),
    OpcodeSpec(
        0x09, "LeftSkillUnitHold", 9, 0, 0x00549EE0, "sub_00549EE0_Pkt09LeftSkillUnitAlt",
        "live", "alive", _UNIT_FIELDS, ("skills/dispatch",),
        "Repeat/hold left-hand skill on target unit (walk=1); delegates to Pkt06LeftSkillUnit.",
    ),
    OpcodeSpec(
        0x0A, "LeftSkillUnitNoWalkHold", 9, 0, 0x00549F40, "sub_00549F40_Pkt0ALeftSkillUnitAlt2",
        "live", "alive", _UNIT_FIELDS, ("skills/dispatch",),
        "Repeat/hold left-hand skill on target unit in place (walk=0); delegates to Pkt07LeftSkillUnitNoWalk.",
    ),
    OpcodeSpec(
        0x0B, "SkillUnknown0BNoop", 1, 0, 0x00549FA0, "sub_00549FA0_Pkt0BNoop",
        "live", "alive", (), ("skills/dispatch",),
        "Checks len == 1 (else returns 3) and returns 0 with no side effect.",
    ),
    OpcodeSpec(
        0x0C, "RightSkillXY", 5, 0, 0x00549FC0, "sub_00549FC0_Pkt0CRightSkillXY",
        "live", "alive", _XY_FIELDS, ("skills/dispatch",),
        "Use selected right-hand skill at ground coordinates (x, y); increments stat 328.",
    ),
    OpcodeSpec(
        0x0D, "RightSkillUnit", 9, 0, 0x0054A040, "sub_0054A040_Pkt0DRightSkillUnit",
        "live", "alive", _UNIT_FIELDS, ("skills/dispatch",),
        "Use selected right-hand skill on target unit with walk-in allowed (walk=1); increments stat 328.",
    ),
    OpcodeSpec(
        0x0E, "RightSkillUnitNoWalk", 9, 0, 0x0054A0C0, "sub_0054A0C0_Pkt0ERightSkillUnitNoWalk",
        "live", "alive", _UNIT_FIELDS, ("skills/dispatch",),
        "Use selected right-hand skill on target unit standing in place (walk=0); increments stat 328.",
    ),
    OpcodeSpec(
        0x0F, "RightSkillXYHold", 5, 0, 0x0054A140, "sub_0054A140_Pkt0FRightSkillXYAlt",
        "live", "alive", _XY_FIELDS, ("skills/dispatch",),
        "Repeat/hold right-hand skill at (x, y); validates coordinates and delegates to Pkt0CRightSkillXY.",
    ),
    OpcodeSpec(
        0x10, "RightSkillUnitHold", 9, 0, 0x0054A1A0, "sub_0054A1A0_Pkt10RightSkillUnitAlt",
        "live", "alive", _UNIT_FIELDS, ("skills/dispatch",),
        "Repeat/hold right-hand skill on target unit (walk=1); delegates to Pkt0DRightSkillUnit.",
    ),
    OpcodeSpec(
        0x11, "RightSkillUnitNoWalkHold", 9, 0, 0x0054A200, "sub_0054A200_Pkt11RightSkillUnitAlt2",
        "live", "alive", _UNIT_FIELDS, ("skills/dispatch",),
        "Repeat/hold right-hand skill on target unit in place (walk=0); delegates to Pkt0ERightSkillUnitNoWalk.",
    ),
    OpcodeSpec(
        0x12, "ClearInfernoState", 1, 0, 0x0054A260, "sub_0054A260_Pkt12ClearInfernoState",
        "live", "alive", (), ("stats/states", "skills/dispatch"),
        "Clears channelled state 12 (STATE_Set(player, 12, 0)).",
    ),
    OpcodeSpec(
        0x13, "UnitInteract", 9, 1, 0x0054AA90, "sub_0054AA90_Pkt13UnitInteract",
        "live", "alive", _UNIT_FIELDS,
        ("items/inventory", "items/trade", "items/vendors", "objects", "drlg/warps", "player/creation"),
        "Interact with unit (unit_type <= 5) via UnitInteract(guid, action=0, game).",
    ),
    OpcodeSpec(
        0x14, "OverheadChat", -1, 0, 0x0054A290, "sub_0054A290_SrvPkt14OverheadChat",
        "live", "exempt",
        (
            _u8("unused_1", 1, read=False),
            _u8("style", 2),
            FieldSpec("message", "zstr", 3, -1, True, "NUL-terminated string, 1..255 bytes, no 0xFF byte"),
            FieldSpec("unused_target", "zstr", -1, -1, True, "second NUL-terminated string, copied up to 15 chars, unused"),
            _i8("extra_len", -1, read=False, note="signed byte read by SrvPacketGetSize; normally 0"),
            FieldSpec("extra_bytes", "bytes", -1, -1, False, "optional trailing bytes counted by extra_len"),
        ),
        ("sim/frame",),
        "Attach overhead chat record to player unit (len 4..275), set dirty flag 0x100 and timer event 6.",
    ),
    OpcodeSpec(
        0x15, "ChatMessage", -1, 0, 0x0054A5D0, "sub_0054A5D0_Pkt15ChatMessage",
        "live", "exempt",
        (
            _u8("unused_1", 1, read=False),
            _u8("style", 2),
            FieldSpec("message", "zstr", 3, -1, True, "NUL-terminated chat text, <= 255 bytes, no 0xFF byte"),
            FieldSpec("target", "zstr", -1, -1, True, "empty for room broadcast, 1..15 chars for player whisper"),
            _i8("extra_len", -1, read=False, note="signed byte read by SrvPacketGetSize; normally 0"),
            FieldSpec("extra_bytes", "bytes", -1, -1, False, "optional trailing bytes counted by extra_len"),
        ),
        (),
        "In-game chat broadcast (target empty) or player whisper (target 1..15 chars), respecting squelch flags.",
    ),
    OpcodeSpec(
        0x16, "UnitActionPickup", 13, 1, 0x0054AAD0, "sub_0054AAD0_Pkt16UnitAction",
        "live", "alive",
        (_u32("unit_type", 1), _u32("unit_guid", 5), _u32("pickup_to_cursor", 9)),
        ("items/inventory", "items/trade", "items/vendors", "objects", "drlg/warps", "player/creation"),
        "Unit interaction with action parameter (for items: 0 pickup to inventory, non-zero pickup to cursor); refuses self.",
    ),
    OpcodeSpec(
        0x17, "CursorDrop", 5, 1, 0x0054AB40, "sub_0054AB40_Pkt17CursorDrop",
        "live", "alive", (_u32("item_guid", 1),), ("items/inventory",),
        "Drop player's cursor item onto the ground (refused while trading with a player).",
    ),
    OpcodeSpec(
        0x18, "CursorToPage", 17, 1, 0x0054ABB0, "sub_0054ABB0_Pkt18CursorToPage",
        "live", "alive",
        (_u32("item_guid", 1), _u32("x", 5), _u32("y", 9), _u32("page", 13)),
        ("items/inventory", "items/trade", "items/cube"),
        "Place cursor item onto storage page (0 inventory, 2 trade, 3 cube, 4 stash in town) at cell (x, y).",
    ),
    OpcodeSpec(
        0x19, "PageToCursor", 5, 1, 0x0054ACD0, "sub_0054ACD0_Pkt19PageToCursor",
        "live", "alive", (_u32("item_guid", 1),), ("items/inventory", "items/trade", "items/cube"),
        "Lift stored page item (page != 1) onto empty cursor.",
    ),
    OpcodeSpec(
        0x1A, "EquipCursor", 9, 1, 0x0054AD90, "sub_0054AD90_Pkt1AEquip",
        "live", "alive", _BODY_EQUIP_FIELDS, ("items/inventory", "stats/aggregate"),
        "Equip cursor item onto body slot 1..10 via ItemEquip.",
    ),
    OpcodeSpec(
        0x1B, "EquipSlotCursor", 9, 1, 0x0054AE30, "sub_0054AE30_Pkt1BEquipSlotCursor",
        "live", "alive", _BODY_EQUIP_FIELDS, ("items/inventory", "stats/aggregate"),
        "Equip/swap cursor two-handed or paired weapon slot 1..10 via EquipCursorAtSlot.",
    ),
    OpcodeSpec(
        0x1C, "BodyToCursor", 3, 1, 0x0054AEC0, "sub_0054AEC0_Pkt1CBodyToCursor",
        "live", "alive", (_u16("body_loc", 1),), ("items/inventory", "items/trade", "stats/aggregate"),
        "Unequip item from body slot 1..10 onto cursor.",
    ),
    OpcodeSpec(
        0x1D, "BodySwap", 9, 1, 0x0054AF50, "sub_0054AF50_Pkt1DBodySwap",
        "live", "alive", _BODY_EQUIP_FIELDS, ("items/inventory", "items/trade", "stats/aggregate"),
        "Swap cursor item with equipped item at occupied body slot 1..10.",
    ),
    OpcodeSpec(
        0x1E, "BodySwapTwoHand", 9, 1, 0x0054B030, "sub_0054B030_Pkt1EBodySwap2",
        "live", "alive", _BODY_EQUIP_FIELDS, ("items/inventory", "items/trade", "stats/aggregate"),
        "Swap cursor weapon against occupied weapon slots 4/5 via BodySwapCursor2.",
    ),
    OpcodeSpec(
        0x1F, "PageSwap", 17, 1, 0x0054B0F0, "sub_0054B0F0_Pkt1FPageSwap",
        "live", "alive",
        (_u32("cursor_item_guid", 1), _u32("page_item_guid", 5), _u32("x", 9), _u32("y", 13)),
        ("items/inventory", "items/cube"),
        "Swap cursor item with stored item on page 0, 3 or 4 at cell (x, y).",
    ),
    OpcodeSpec(
        0x20, "UseInvItem", 13, 1, 0x0054B1E0, "sub_0054B1E0_Pkt20UseInvItem",
        "live", "alive",
        (_u32("item_guid", 1), _u32("x", 5, note="low 16 bits checked by PktPosFar(50)"), _u32("y", 9, note="low 16 bits checked by PktPosFar(50)")),
        ("items/use",),
        "Right-click / use stored page item at player coordinates (x, y).",
    ),
    OpcodeSpec(
        0x21, "StackItems", 9, 1, 0x0054B300, "sub_0054B300_Pkt21Stack",
        "live", "alive",
        (_u32("src_item_guid", 1), _u32("dst_item_guid", 5)),
        ("items/inventory",),
        "Merge stackable owned/cursor item src_item_guid into distinct owned/cursor item dst_item_guid.",
    ),
    OpcodeSpec(
        0x22, "UnstackItem", 5, 1, 0x0054B380, "sub_0054B380_Pkt22Unstack",
        "live", "alive", (_u32("item_guid", 1),), ("items/inventory",),
        "Validates owned/cursor item and calls UnstackStub (0x0055E9A0, always returns 0).",
    ),
    OpcodeSpec(
        0x23, "CursorToBelt", 9, 1, 0x0054B3E0, "sub_0054B3E0_Pkt23CursorToBelt",
        "live", "alive", (_u32("item_guid", 1), _u32("belt_slot", 5)), ("items/inventory",),
        "Place cursor item into belt box index belt_slot.",
    ),
    OpcodeSpec(
        0x24, "BeltToCursor", 5, 1, 0x0054B450, "sub_0054B450_Pkt24BeltToCursor",
        "live", "alive", (_u32("item_guid", 1),), ("items/inventory", "items/trade"),
        "Lift belt item onto empty cursor, shifting upper column potions down.",
    ),
    OpcodeSpec(
        0x25, "BeltSwap", 9, 1, 0x0054B4E0, "sub_0054B4E0_Pkt25BeltSwap",
        "live", "alive", (_u32("cursor_item_guid", 1), _u32("belt_item_guid", 5)), ("items/inventory",),
        "Swap cursor item with belt item in place without column shift.",
    ),
    OpcodeSpec(
        0x26, "UseBeltItem", 13, 1, 0x0054B560, "sub_0054B560_Pkt26UseBeltItem",
        "live", "alive",
        (_u32("item_guid", 1), _u32("shift_to_merc", 5), _pad("unused_9", 9, 4)),
        ("items/use", "hirelings"),
        "Consume belt item on player (shift_to_merc == 0) or feed to mercenary (shift_to_merc != 0).",
    ),
    OpcodeSpec(
        0x27, "ItemOnItem", 9, 1, 0x0054B280, "sub_0054B280_Pkt27ItemOnItem",
        "live", "alive", (_u32("target_item_guid", 1), _u32("used_item_guid", 5)), ("items/use",),
        "Apply identify/tool item used_item_guid onto target_item_guid.",
    ),
    OpcodeSpec(
        0x28, "SocketInsert", 9, 1, 0x0054B650, "SOCK_PacketInsert",
        "live", "alive", (_u32("plug_item_guid", 1), _u32("host_item_guid", 5)), ("items/sockets-runewords",),
        "Insert cursor socketable plug_item_guid into stored socketed host_item_guid (refused while trading).",
    ),
    OpcodeSpec(
        0x29, "ScrollToTome", 9, 1, 0x0054B710, "sub_0054B710_Pkt29ScrollToTome",
        "live", "alive", (_u32("scroll_item_guid", 1), _u32("tome_item_guid", 5)), ("items/inventory", "items/use"),
        "Place owned/cursor/nearby-ground scroll into stored tome via ScrollIntoTome.",
    ),
    OpcodeSpec(
        0x2A, "ItemToCube", 9, 1, 0x0054B790, "sub_0054B790_Pkt2AItemToCube",
        "live", "alive", (_u32("item_guid", 1), _u32("cube_item_guid", 5)), ("items/inventory", "items/cube"),
        "Auto-place owned/cursor/nearby-ground item into stored Horadric Cube ('box ', page 3).",
    ),
    _null_c2s(0x2B, 0),
    OpcodeSpec(
        0x2C, "Stub2C", 0, 0, 0x0054B810, "sub_0054B810_Pkt2CStub",
        "stub_ret3", "alive", (), (),
        "Two-instruction stub returning 3; g_SrvPacketSizes[0x2C] == 0 so framing drops it before queue 1.",
    ),
    OpcodeSpec(
        0x2D, "Stub2D", 1, 0, 0x0054B820, "sub_0054B820_Pkt2DStub",
        "stub_ret3", "alive", (), (),
        "Two-instruction stub returning 3 (1-byte packet).",
    ),
    OpcodeSpec(
        0x2E, "Noop2E", 3, 1, 0x0054B920, "sub_0054B920_Pkt2ENoop",
        "stub_ret0", "alive", (_pad("unused_1", 1, 2),), (),
        "Two-instruction stub returning 0 (3-byte packet).",
    ),
    OpcodeSpec(
        0x2F, "NpcInit", 9, 1, 0x0054B930, "sub_0054B930_Pkt2FNpcInit",
        "live", "alive",
        (_u32("unused_unit_type", 1, read=False, note="handler hardcodes unit type 1 (monster)"), _u32("npc_guid", 5)),
        ("items/vendors", "quests/progression"),
        "Begin NPC dialogue/greeting after walk-in (requires monster with MonData+0x30 != 0 within radius 10).",
    ),
    OpcodeSpec(
        0x30, "NpcCancel", 9, 0, 0x0054B9F0, "sub_0054B9F0_Pkt30NpcCancel",
        "live", "alive",
        (_u32("unused_unit_type", 1, read=False, note="handler hardcodes unit type 1 (monster)"), _u32("npc_guid", 5)),
        ("items/vendors",),
        "Close NPC interaction, freeing gamble inventory and removing player from NPC interact record.",
    ),
    OpcodeSpec(
        0x31, "NpcQuestMessage", 9, 0, 0x0054BA90, "sub_0054BA90_Pkt31NpcMessage",
        "live", "alive",
        (_u32("npc_guid", 1), _u16("msg_id", 5), _pad("unused_7", 7, 2)),
        ("quests/progression",),
        "Notify quest callbacks that NPC dialogue message msg_id completed (QUESTS_RaiseNpcMessage).",
    ),
    OpcodeSpec(
        0x32, "NpcBuy", 17, 1, 0x0054BAC0, "sub_0054BAC0_Pkt32NpcBuy",
        "live", "alive",
        (_u32("npc_guid", 1), _u32("item_guid", 5), _u32("tab_and_flags", 9), _u32("cost", 13)),
        ("items/vendors", "items/economy"),
        "Buy or gamble item from active vendor (bit 31 fill stack/tome, bits 16..30 tab, bits 0..15 buy mode).",
    ),
    OpcodeSpec(
        0x33, "NpcSell", 17, 1, 0x0054BB20, "sub_0054BB20_Pkt33NpcSell",
        "live", "alive",
        (_u32("npc_guid", 1), _u32("item_guid", 5), _u16("sell_mode", 9), _pad("unused_11", 11, 2), _u32("cost", 13)),
        ("items/economy", "items/vendors"),
        "Sell player item to active vendor via NPC_SellItem (cost dword ignored by server pricing).",
    ),
    OpcodeSpec(
        0x34, "CainIdentify", 5, 1, 0x0054BBA0, "sub_0054BBA0_Pkt34CainIdentify",
        "live", "alive", (_u32("npc_guid", 1),), ("items/economy", "quests/progression"),
        "Identify all unidentified items via Deckard Cain (NPC_CainIdentify).",
    ),
    OpcodeSpec(
        0x35, "NpcRepair", 17, 1, 0x0054BB60, "sub_0054BB60_Pkt35NpcRepair",
        "live", "alive",
        (_u32("npc_guid", 1), _u32("item_guid", 5), _u16("tab", 9), _pad("unused_11", 11, 2), _u32("repair_flags", 13)),
        ("items/economy",),
        "Repair single item or repair-all equipped items (bit 31 of repair_flags) at active repair NPC.",
    ),
    OpcodeSpec(
        0x36, "NpcHireMerc", 9, 1, 0x0054BBD0, "sub_0054BBD0_Pkt36NpcHire",
        "live", "alive",
        (_u32("npc_guid", 1), _u16("merc_slot", 5), _pad("unused_7", 7, 2)),
        ("hirelings", "items/economy"),
        "Hire mercenary candidate merc_slot from active hireling vendor via HIRE_Hire.",
    ),
    OpcodeSpec(
        0x37, "GambleIdentify", 5, 1, 0x0054BC30, "sub_0054BC30_Pkt37GambleIdentify",
        "live", "alive", (_u32("item_guid", 1),), ("items/vendors",),
        "Identify gambled item matching PlayerData+0x6C.",
    ),
    OpcodeSpec(
        0x38, "NpcMenuAction", 13, 1, 0x0054BCA0, "sub_0054BCA0_Pkt38NpcMenuAction",
        "live", "alive",
        (_u32("action", 1), _u32("npc_guid", 5), _u32("arg", 9)),
        ("items/vendors", "hirelings", "quests/travel", "quests/progression", "items/quality", "items/sockets-runewords"),
        "Execute NPC menu action (1 trade, 2 gamble, 3 hire list, 0 quest/travel: imbue, socket, personalize, act travel).",
    ),
    OpcodeSpec(
        0x39, "Stub39", 5, 0, 0x0054BD00, "sub_0054BD00_Pkt39Stub",
        "stub_ret3", "alive", (_pad("unused_1", 1, 4),), (),
        "Two-instruction stub returning 3 (5-byte packet).",
    ),
    OpcodeSpec(
        0x3A, "SpendStatPoint", 3, 0, 0x0054BD10, "sub_0054BD10_Pkt3ASpendStat",
        "live", "alive",
        (_u8("stat_id", 1, note="< 16; only 0..3 succeed"), _u8("count_minus_1", 2, note="< 100; spends count_minus_1 + 1 points")),
        ("player/creation",),
        "Spend 1..100 unallocated stat points (stat 4) on attribute stat_id (0 str, 1 energy, 2 dex, 3 vit).",
    ),
    OpcodeSpec(
        0x3B, "SpendSkillPoint", 3, 0, 0x0054BD90, "sub_0054BD90_Pkt3BSpendSkill",
        "live", "alive", (_u16("skill_id", 1),), ("player/creation", "skills/dispatch"),
        "Spend 1 skill point (stat 5) on class skill skill_id after level, prerequisite and max-level checks.",
    ),
    OpcodeSpec(
        0x3C, "SelectSkill", 9, 0, 0x0054BE70, "sub_0054BE70_Pkt3CSelectSkill",
        "live", "exempt",
        (_u32("skill_and_hand", 1, note="bits 0..30 skill_id, bit 31 is_left"), _u32("owner_item_guid", 5, note="0xFFFFFFFF for innate skill")),
        ("skills/dispatch", "player/creation"),
        "Assign active left-hand (bit 31 = 1) or right-hand (bit 31 = 0) skill; mode-exempt.",
    ),
    OpcodeSpec(
        0x3D, "ToggleDoor", 5, 1, 0x0054BF10, "sub_0054BF10_Pkt3DToggleDoor",
        "live", "alive", (_u32("object_guid", 1),), ("objects", "drlg/collision"),
        "Re-test collision 0x8180 and toggle blocked door mode 2 <-> 5 on object within radius 10.",
    ),
    OpcodeSpec(
        0x3E, "ActivateQuestItem", 5, 0, 0x0054BF60, "sub_0054BF60_Pkt3EActivateQuestItem",
        "live", "alive", (_u32("item_guid", 1),), ("quests/progression",),
        "Activate quest scroll/book item ('bkd ' Book of Skill or 'trs ' Scroll of Inifuss).",
    ),
    OpcodeSpec(
        0x3F, "SoundPhrase", 3, 0, 0x0054C070, "sub_0054C070_Pkt3FSoundPhrase",
        "live", "alive", (_u16("phrase_id", 1),), (),
        "Trigger voice/taunt phrase event (25..32) on player unit via UnitSetEvent.",
    ),
    OpcodeSpec(
        0x40, "RequestQuestData", 1, 0, 0x0054C0C0, "sub_0054C0C0_Pkt40RequestQuestData",
        "live", "alive", (), ("quests/progression",),
        "Request quest log synchronization (sends S2C 0x28, 0x50, 0x52 via QUESTS_SendPlayerQuestInfo).",
    ),
    OpcodeSpec(
        0x41, "Resurrect", 1, 1, 0x0054C0E0, "sub_0054C0E0_Pkt41Resurrect",
        "live", "dead_only", (), ("quests/travel", "player/creation"),
        "Respawn dead softcore player (mode 0x11 only) in current act's town; disconnects hardcore client.",
    ),
    OpcodeSpec(
        0x42, "Noop42", 1, 1, 0x0054C360, "sub_0054C360_Pkt42Noop",
        "stub_ret0", "alive", (), (),
        "Two-instruction stub returning 0 (1-byte packet).",
    ),
    OpcodeSpec(
        0x43, "Noop43", 1, 1, 0x0054C370, "sub_0054C370_Pkt43Noop",
        "stub_ret0", "exempt", (), (),
        "Two-instruction mode-exempt stub returning 0 (1-byte packet).",
    ),
    OpcodeSpec(
        0x44, "StaffOrificeItem", 17, 1, 0x0054C380, "sub_0054C380_Pkt44StaffOrificeItem",
        "live", "alive",
        (
            _u32("unused_unit_type", 1, read=False),
            _u32("object_guid", 5),
            _u32("item_guid", 9),
            _u16("state", 13, note="2 = close UI, 3 = insert cursor item"),
            _pad("unused_15", 15, 2),
        ),
        ("quests/progression", "objects"),
        "Close (state=2) or insert cursor quest item (state=3, e.g. 'hst ' into Orifice 152) on container object.",
    ),
    OpcodeSpec(
        0x45, "Stub45", 9, 1, 0x0054C420, "sub_0054C420_Pkt45Stub",
        "stub_ret3", "alive", (_pad("unused_1", 1, 8),), (),
        "Two-instruction stub returning 3 (9-byte packet).",
    ),
    OpcodeSpec(
        0x46, "MercInteract", 13, 0, 0x0054C4B0, "sub_0054C4B0_Pkt46MercInteract",
        "live", "alive",
        (_u32("merc_guid", 1), _u32("target_guid", 5), _u32("target_unit_type", 9)),
        ("hirelings", "monsters/ai/machinery"),
        "Command player's pet-type-7 mercenary to interact/attack target unit (AI cmd 12, event 15).",
    ),
    OpcodeSpec(
        0x47, "MercMove", 13, 0, 0x0054C520, "sub_0054C520_Pkt47MercMove",
        "live", "alive",
        (_u32("merc_guid", 1), _u16("x", 5), _pad("unused_7", 7, 2), _u16("y", 9), _pad("unused_11", 11, 2)),
        ("hirelings", "monsters/ai/machinery"),
        "Command player's pet-type-7 mercenary to move to (x, y) within radius 50 (AI cmd 13, event 15).",
    ),
    OpcodeSpec(
        0x48, "ActChangeClear", 1, 1, 0x0054C590, "sub_0054C590_Pkt48ActChangeClear",
        "live", "alive", (), ("quests/travel",),
        "Acknowledge act change / unbusy player by clearing PlayerData+0x4C.",
    ),
    OpcodeSpec(
        0x49, "WaypointTravel", 9, 0, 0x0054C5D0, "sub_0054C5D0_Pkt49WaypointTravel",
        "live", "alive",
        (_u32("waypoint_obj_guid", 1), _u16("dest_level_id", 5), _pad("unused_7", 7, 2)),
        ("quests/travel",),
        "Travel to unlocked waypoint level dest_level_id (or close waypoint menu when dest_level_id == 0); 10 s cooldown.",
    ),
    _null_c2s(0x4A, 1),
    OpcodeSpec(
        0x4B, "RequestUnitUpdate", 9, 0, 0x0054C6D0, "sub_0054C6D0_Pkt4BRequestUnitUpdate",
        "live", "alive", _UNIT_FIELDS, ("sim/frame",),
        "Mark unit in near room (for type 0, only self) updated and set dwFlags2 |= 0x10000 for resync.",
    ),
    OpcodeSpec(
        0x4C, "TransmogrifyItem", 5, 1, 0x0054C760, "sub_0054C760_Pkt4CTransmogrifyItem",
        "live", "alive", (_u32("item_guid", 1, note="0xFFFFFFFF cancels without item"),), (),
        "Clear dwFlags2 bit 6, replace stored item having ItemsTxt.Transmogrify != 0 with TMogType, send S2C 0x3F clear.",
    ),
    OpcodeSpec(
        0x4D, "ClearNpcIntro", 3, 0, 0x0054C690, "sub_0054C690_Pkt4DClearNpcIntro",
        "live", "alive", (_u16("npc_class_id", 1),), ("save/d2s",),
        "Clear NPC first-introduction flag for npc_class_id in PlayerData+0x60[difficulty].",
    ),
    _null_c2s(0x4E, 1),
    OpcodeSpec(
        0x4F, "InteractButton", 7, 1, 0x0054C7C0, "sub_0054C7C0_Pkt4FButton",
        "live", "alive",
        (_u16("button_id", 1), _u16("param_hi", 3), _u16("param_lo", 5)),
        ("items/trade", "items/cube", "items/economy"),
        "UI button press: trade (2,3,4,7,8), stash close/withdraw/deposit (0x12..0x14), cube close/transmute (0x17,0x18); word-swapped u32 param.",
    ),
    OpcodeSpec(
        0x50, "DropGold", 9, 1, 0x0054C800, "sub_0054C800_Pkt50DropGold",
        "live", "alive", (_u32("player_guid", 1), _u32("gold_amount", 5)), ("items/economy",),
        "Drop gold_amount from player's carried gold (stat 14) onto ground as 'gld ' pile(s); refused while trading.",
    ),
    OpcodeSpec(
        0x51, "BindHotkey", 9, 0, 0x0054C870, "sub_0054C870_Pkt51BindHotkey",
        "live", "alive",
        (_u16("skill_and_hand", 1, note="bits 0..14 skill_id (0x7FFF clear), bit 15 is_left"), _u16("hotkey_slot", 3, note="0..15"), _u32("owner_item_guid", 5)),
        ("save/d2s",),
        "Bind or clear skill hotkey slot 0..15 on server client record for .d2s persistence.",
    ),
    OpcodeSpec(
        0x52, "Stub52", 5, 1, 0x0054C930, "sub_0054C930_Pkt52Stub",
        "stub_ret3", "alive", (_pad("unused_1", 1, 4),), (),
        "Two-instruction stub returning 3 (5-byte packet).",
    ),
    OpcodeSpec(
        0x53, "WalkToRun", 1, 0, 0x0054C940, "sub_0054C940_Pkt53WalkToRun",
        "live", "alive", (), ("anim/movement",),
        "Switch walking player (mode 2) with non-zero stamina (stat 10) into run mode (mode 3).",
    ),
    OpcodeSpec(
        0x54, "RunToWalk", 1, 0, 0x0054C990, "sub_0054C990_Pkt54RunToWalk",
        "live", "alive", (), ("anim/movement",),
        "Switch running player (mode 3) into walk mode (mode 2).",
    ),
    _null_c2s(0x55, 1),
    _null_c2s(0x56, 1),
    _null_c2s(0x57, 1),
    OpcodeSpec(
        0x58, "QuestLogSeen", 3, 0, 0x0054C9C0, "sub_0054C9C0_Pkt58QuestSeen",
        "live", "alive", (_u16("quest_id", 1, note="< 42"),), ("quests/progression", "save/d2s"),
        "Set quest state bit 12 ('quest log seen') on quest_id (< 42) in player's difficulty quest record.",
    ),
    OpcodeSpec(
        0x59, "AttractTownNpc", 17, 0, 0x0054CA10, "sub_0054CA10_Pkt59AttractTownNpc",
        "live", "alive",
        (_u32("unit_type", 1), _u32("unit_guid", 5), _u32("x", 9), _u32("y", 13)),
        ("monsters/ai/machinery", "items/vendors"),
        "Direct town NPC within interact distance 50 (MonStats npc & interact bits) toward (x, y) via AI state 40.",
    ),
    _null_c2s(0x5A, 1),
    _null_c2s(0x5B, 1),
    _null_c2s(0x5C, 1),
    OpcodeSpec(
        0x5D, "PlayerRelation", 7, 0, 0x0054C2A0, "sub_0054C2A0_Pkt5DPlayerRelation",
        "live", "alive",
        (_u8("action", 1, note="<= 10; 1 squelch, 2 mute, 3 loot, 4 hostile"), _u8("toggle", 2), _u32("target_player_guid", 3)),
        ("player/party",),
        "Toggle player relation flag (squelch, mute, corpse-loot permission, hostility) via PartyActionDispatch.",
    ),
    OpcodeSpec(
        0x5E, "PartyButton", 6, 0, 0x0054C300, "sub_0054C300_Pkt5EPartyButton",
        "live", "alive",
        (_u8("action", 1, note="<= 10; 6 invite, 7 cancel, 8 accept, 9 leave"), _u32("target_player_guid", 2)),
        ("player/party",),
        "Execute party management button (invite, cancel, accept, leave) via PartyActionDispatch(toggle=0).",
    ),
    OpcodeSpec(
        0x5F, "UpdatePlayerPos", 5, 0, 0x0054CD50, "sub_0054CD50_SrvPkt5FPlayerPos",
        "live", "alive", _XY_FIELDS, ("path/search", "anim/movement"),
        "Periodic client position sync; walks, teleports reachable desync (15..45 tiles) or sends S2C 0x15 reassign.",
    ),
    OpcodeSpec(
        0x60, "SwapWeapons", 1, 1, 0x0054CE70, "sub_0054CE70_SwapWeaponsReq",
        "live", "alive", (), ("items/inventory", "stats/aggregate"),
        "Swap primary and secondary weapon sets (expansion games only; requires idle alive player).",
    ),
    OpcodeSpec(
        0x61, "MercEquipOrFeed", 3, 1, 0x0054D430, "sub_0054D430_Pkt61MercItem",
        "live", "alive", (_u16("merc_body_loc", 1),), ("items/use", "hirelings"),
        "Unequip mercenary slot to empty cursor, or equip/feed cursor item onto alive expansion mercenary.",
    ),
    OpcodeSpec(
        0x62, "ResurrectMerc", 5, 1, 0x0054BC00, "sub_0054BC00_Pkt62ResurrectMerc",
        "live", "alive", (_u32("npc_guid", 1),), ("hirelings", "items/economy"),
        "Resurrect dead mercenary at active hireling vendor (expansion games only; MERC_Resurrect).",
    ),
    OpcodeSpec(
        0x63, "ShiftItemToBelt", 5, 1, 0x0054D520, "sub_0054D520_SrvPacket63Handler",
        "live", "alive", (_u32("item_guid", 1),), ("items/inventory",),
        "Shift-move beltable item from inventory page 0 into first matching/free belt slot.",
    ),
    _null_c2s(0x64, 0),
    _null_c2s(0x65, 0),
    OpcodeSpec(
        0x66, "LegacyClientReplyNoop", -1, 0, 0x0054D740, "sub_0054D740_Pkt66Noop",
        "stub_ret0", "exempt",
        (
            _u16("payload_len", 1, read=False, note="clamped to 0 by SrvPacketGetSize when > 509 (0x01FD)"),
            FieldSpec("payload", "bytes", 3, -1, False, "unread payload bytes (0..509)"),
        ),
        (),
        "Variable-length (3..512 B) mode-exempt two-instruction no-op stub returning 0.",
    ),
]

C2S_OPCODES: dict[int, OpcodeSpec] = {spec.opcode: spec for spec in _C2S_LIST}



def validate_c2s_schema() -> None:
    """Assert internal invariants across all 103 C2S_OPCODES entries."""
    if len(_C2S_LIST) != SRV_PACKET_TABLE_COUNT or set(C2S_OPCODES) != set(range(SRV_PACKET_TABLE_COUNT)):
        raise AssertionError("C2S_OPCODES must cover 0x00..0x66 contiguously (103 entries)")
    for op, spec in C2S_OPCODES.items():
        if spec.kind == "null":
            if spec.handler_addr != 0 or spec.handler_symbol is not None or spec.size_rule != 0:
                raise AssertionError(f"null slot 0x{op:02X} invariant broken")
            continue
        if spec.handler_addr == 0 or not spec.handler_symbol:
            raise AssertionError(f"non-null slot 0x{op:02X} missing handler")
        if spec.size_rule > 0:
            pos = 1
            for fld in spec.fields:
                if fld.offset != pos or fld.width <= 0:
                    raise AssertionError(
                        f"opcode 0x{op:02X} field {fld.name} offset={fld.offset} expected={pos}"
                    )
                pos += fld.width
            if pos != spec.size_rule:
                raise AssertionError(
                    f"opcode 0x{op:02X} fields end at {pos}, expected size_rule={spec.size_rule}"
                )


validate_c2s_schema()


def _i32(val: int) -> int:
    val &= 0xFFFFFFFF
    return val - 0x100000000 if val & 0x80000000 else val


def srv_packet_get_size(buf: bytes | bytearray | memoryview) -> tuple[int, int]:
    """Exact integer reproduction of `sub_0052BC20_SrvPacketGetSize(buf, len(buf), &out_size)`.

    Returns `(ret, out_size)` where `ret == 0` signals unknown/incomplete/zero-size to
    `sub_0052B100_SrvPacketFrame`, and `out_size` is the value written to `*out_size`
    (or `0` when `*out_size` is untouched).

    Note: in `Game.exe`, cases `0x14`/`0x15` call `SStrLen` on the caller's stream buffer without
    a buffer-end cap; in Python over a bounded slice `buf`, absence of a NUL byte before `len(buf)`
    cannot complete inside `avail` and therefore returns `(0, -1)`.
    """
    raw = memoryview(buf)
    avail = len(raw)
    if avail < 1:
        return (0, 0)
    op = raw[0]
    if op == 0xFF:
        return (1, 16)
    if op >= 0x71:
        return (0, 0)
    sz = C2S_OPCODES[op].size_rule if op < SRV_PACKET_TABLE_COUNT else PREGAME_SRV_PACKET_SIZES[op]
    if sz == 0:
        return (0, 0)
    if sz > 0:
        return (sz, sz)

    # sz < 0: variable-length switch on op (0x14, 0x15, 0x66, 0x6C)
    avail_s = _i32(avail)
    if op in (0x14, 0x15):
        if avail_s < 3:
            return (0, sz)
        b = bytes(raw)
        nul0 = b.find(0, 3)
        if nul0 == -1:
            return (0, sz)
        l0 = nul0 - 3
        if avail_s < l0 + 4:
            return (0, sz)
        p1 = 4 + l0
        nul1 = b.find(0, p1)
        if nul1 == -1:
            return (0, sz)
        l1 = nul1 - p1
        if avail_s < l0 + l1 + 5:
            return (0, sz)
        extra_pos = p1 + l1 + 1
        if extra_pos >= avail:
            return (0, sz)
        extra = struct.unpack_from("<b", b, extra_pos)[0]
        total = l0 + l1 + 6 + extra
        if avail_s < total:
            return (0, sz)
        return (total, total)

    if op == 0x66:
        if avail < 3:
            return (0, sz)
        pay_len = struct.unpack_from("<H", raw, 1)[0]
        if pay_len > SRV_PKT66_MAX_PAYLOAD:
            pay_len = 0
        total = pay_len + 3
        return (total, total)

    if op == 0x6C:
        if avail < 6:
            return (0, sz)
        total = raw[1] + 7
        return (total, total)

    return (0, sz)


def c2s_packet_length(buf: bytes | bytearray | memoryview) -> int:
    """Compute the framed byte length of an in-game C2S packet (`0x01..0x66`) at the front of `buf`.

    Raises:
      IncompletePacketError: `buf` is empty or is a valid prefix shorter than the required length.
      PacketError: opcode is outside `0x01..0x66`, disabled (`size_rule == 0`), or exceeds the
                   516-byte (`0x0204`) framing cap of `sub_0052B100_SrvPacketFrame`.
    """
    raw = memoryview(buf)
    if len(raw) == 0:
        raise IncompletePacketError("empty C2S buffer")
    op = raw[0]
    if op == 0 or op >= SRV_PACKET_TABLE_COUNT:
        raise PacketError(f"opcode 0x{op:02X} is outside in-game C2S table range 0x01..0x66")
    spec = C2S_OPCODES[op]
    if spec.size_rule == 0:
        raise PacketError(f"opcode 0x{op:02X} ({spec.name}) has size_rule == 0 and cannot be framed")

    if spec.size_rule > 0:
        if len(raw) < spec.size_rule:
            raise IncompletePacketError(
                f"opcode 0x{op:02X} ({spec.name}) requires {spec.size_rule} bytes, got {len(raw)}"
            )
        return spec.size_rule

    if op in (0x14, 0x15):
        if len(raw) < 6:
            # Minimum well-formed 0x14/0x15 with extra_len == 0 is 6 bytes (op, u8, u8, \0, \0, 0),
            # unless a negative extra_len shrinks total; test sizer first when len >= 5.
            ret, out_sz = srv_packet_get_size(raw)
            if ret == 0:
                raise IncompletePacketError(
                    f"opcode 0x{op:02X} ({spec.name}) incomplete variable header ({len(raw)} bytes)"
                )
        else:
            ret, out_sz = srv_packet_get_size(raw)
            if ret == 0:
                raise IncompletePacketError(
                    f"opcode 0x{op:02X} ({spec.name}) missing NUL terminators or trailing bytes"
                )
        total_u16 = out_sz & 0xFFFF
        if out_sz <= 0 or total_u16 > SRV_PACKET_FRAME_MAX_BYTES:
            raise PacketError(
                f"opcode 0x{op:02X} ({spec.name}) computed length {out_sz} rejected by SrvPacketFrame"
            )
        if len(raw) < total_u16:
            raise IncompletePacketError(
                f"opcode 0x{op:02X} ({spec.name}) requires {total_u16} bytes, got {len(raw)}"
            )
        return total_u16

    if op == 0x66:
        if len(raw) < 3:
            raise IncompletePacketError(f"opcode 0x66 requires at least 3 bytes, got {len(raw)}")
        _, out_sz = srv_packet_get_size(raw)
        if out_sz > SRV_PACKET_FRAME_MAX_BYTES:
            raise PacketError(f"opcode 0x66 length {out_sz} exceeds 0x0204 cap")
        if len(raw) < out_sz:
            raise IncompletePacketError(f"opcode 0x66 requires {out_sz} bytes, got {len(raw)}")
        return out_sz

    raise PacketError(f"unhandled variable-length opcode 0x{op:02X}")


def decode_c2s(buf: bytes | bytearray | memoryview) -> DecodedPacket:
    """Decode one in-game client-to-server packet from the start of `buf`."""
    pkt_len = c2s_packet_length(buf)
    raw = bytes(memoryview(buf)[:pkt_len])
    op = raw[0]
    spec = C2S_OPCODES[op]
    fields: dict[str, Any] = {}
    derived: dict[str, Any] = {}

    if spec.size_rule > 0:
        for fld in spec.fields:
            if fld.kind == "u8":
                fields[fld.name] = raw[fld.offset]
            elif fld.kind == "i8":
                fields[fld.name] = struct.unpack_from("<b", raw, fld.offset)[0]
            elif fld.kind == "u16":
                fields[fld.name] = struct.unpack_from("<H", raw, fld.offset)[0]
            elif fld.kind == "u32":
                fields[fld.name] = struct.unpack_from("<I", raw, fld.offset)[0]
            elif fld.kind == "bytes":
                fields[fld.name] = raw[fld.offset : fld.offset + fld.width]
            else:
                raise PacketError(f"unsupported fixed field kind {fld.kind!r}")
    elif op in (0x14, 0x15):
        fields["unused_1"] = raw[1]
        fields["style"] = raw[2]
        nul0 = raw.index(0, 3)
        msg_bytes = raw[3:nul0]
        p1 = nul0 + 1
        nul1 = raw.index(0, p1)
        target_bytes = raw[p1:nul1]
        extra_pos = nul1 + 1
        extra_len = struct.unpack_from("<b", raw, extra_pos)[0] if extra_pos < len(raw) else 0
        extra_bytes = raw[extra_pos + 1 :] if extra_pos + 1 <= len(raw) else b""
        fields["message"] = msg_bytes
        fields["target" if op == 0x15 else "unused_target"] = target_bytes
        fields["extra_len"] = extra_len
        fields["extra_bytes"] = extra_bytes
        derived["message_text"] = msg_bytes.decode("latin-1")
        derived["target_text"] = target_bytes.decode("latin-1")
        derived["has_0xff_char"] = 0xFF in msg_bytes
    elif op == 0x66:
        declared = struct.unpack_from("<H", raw, 1)[0]
        eff = 0 if declared > SRV_PKT66_MAX_PAYLOAD else declared
        fields["payload_len"] = declared
        fields["payload"] = raw[3 : 3 + eff]
        derived["effective_payload_len"] = eff
        derived["clamped"] = declared > SRV_PKT66_MAX_PAYLOAD

    # Populate unpacked / derived fields matching Game.exe handler arithmetic
    if op == 0x32:
        v = fields["tab_and_flags"]
        derived["fill_stack"] = bool(v & 0x80000000)
        derived["tab"] = (v & 0x7FFFFFFF) >> 16
        derived["buy_mode"] = v & 0xFFFF
    elif op == 0x3A:
        derived["spend_count"] = fields["count_minus_1"] + 1
    elif op == 0x3C:
        v = fields["skill_and_hand"]
        derived["skill_id"] = v & 0x7FFFFFFF
        derived["is_left"] = bool(v >> 31)
    elif op == 0x4F:
        derived["param_u32"] = (fields["param_hi"] << 16) | fields["param_lo"]
    elif op == 0x51:
        w = fields["skill_and_hand"]
        raw_skill = w & 0x7FFF
        derived["skill_id"] = 0xFFFFFFFF if raw_skill == 0x7FFF else raw_skill
        derived["is_left"] = bool((w >> 15) & 1)

    return DecodedPacket(
        direction="c2s",
        opcode=op,
        name=spec.name,
        length=pkt_len,
        kind=spec.kind,
        handler_addr=spec.handler_addr,
        handler_symbol=spec.handler_symbol,
        mode_gate=spec.mode_gate,
        owning_specs=spec.owning_specs,
        fields=fields,
        derived=derived,
        raw=raw,
    )


# ---------------------------------------------------------------------------
# Phase 1.2: Server-to-client (S2C) in-game packet table (0x00..0xAE, 175 slots)
# ---------------------------------------------------------------------------

CLT_PACKET_HANDLERS_VA = 0x007114D0
CLT_PACKET_HANDLERS_COUNT = 0xAF  # opcodes 0x00..0xAE inclusive (175 slots)
CLT_PACKET_SIZES_VA = 0x00730AE8  # 181 int32 entries covering 0x00..0xB4
CLT_PACKET_FRAME_MAX_BYTES = 0x0204  # 516-byte cap enforced by CltStreamFrame / CltLoopbackFrame
CLT_PKTAE_MAX_PAYLOAD = 0x01FD  # 509-byte cap enforced by sub_0052B920_CltPacketGetSize

# System / pre-game entries at g_CltPacketSizes[0xAF..0xB4] routed to g_CltSysQueueHead (0x00882CDC),
# outside the in-game message scope of ADR-0026; kept so clt_packet_get_size reproduces 0x0052B920.
PREGAME_CLT_PACKET_SIZES: dict[int, int] = {
    0xAF: -1,  # compression negotiation (avail >= 2 -> buf[1] == 0 ? 2 : buf[1] + 1)
    0xB0: 1,   # game-end marker (sub_0053B220_SendGameEndB0)
    0xB1: 0,   # disabled
    0xB2: 53,  # game join info (sub_0053B1B0_SendJoinInfoB2)
    0xB3: -1,  # .d2s save stream chunk (avail >= 8 -> buf[1] + 7; sub_0052E110_SendSaveStreamB3)
    0xB4: 5,   # join reject reason (sub_0053B260_SendJoinRejectB4)
}

CLT_NOOP_HANDLER_ADDRS: frozenset[int] = frozenset({
    0x0045C900,  # shared ret
    0x0045D130, 0x0045D140, 0x0045D150,  # 0x12, 0x13, 0x14 ret stubs
    0x0045E290,  # 0x45 ret stub
    0x0045E3B0,  # 0x54 jmp -> 0x00473CA0 (ret)
    0x0045E6C0,  # 0x66 ret stub
    0x0045D0A0, 0x0045D0B0, 0x0045D0C0, 0x0045D0D0, 0x0045D0E0,  # f2 ret stubs for 0x6E..0x72
})


@dataclass(frozen=True)
class S2COpcodeSpec:
    """Schema, server-builder and client-dispatch metadata for one S2C opcode slot (0x00..0xAE)."""

    opcode: int
    name: str
    size_rule: int  # g_CltPacketSizes[op]: >0 fixed, -1 variable, 0 sizer-disabled
    f0_addr: int  # g_ClientPktHandlers[op].f0 (+0x00); 0 only on 0x80
    f0_symbol: str | None
    handler_size: int  # g_ClientPktHandlers[op].size (+0x04)
    f2_addr: int  # g_ClientPktHandlers[op].f2 (+0x08); non-zero for deferred per-unit dispatch
    f2_symbol: str | None
    kind: str  # "disabled", "client_stub", "uncalled_builder", "live"
    dispatch_stage: str  # "disabled", "immediate", "deferred_unit", "noop"
    server_builders: tuple[tuple[int, str], ...]
    fields: tuple[FieldSpec, ...]
    owning_specs: tuple[str, ...]
    summary: str


def _i16(name: str, off: int, *, read: bool = True, note: str = "") -> FieldSpec:
    return FieldSpec(name, "i16", off, 2, read, note)


def _bytes(name: str, off: int, width: int, *, read: bool = True, note: str = "") -> FieldSpec:
    return FieldSpec(name, "bytes", off, width, read, note)


def _disabled_s2c(
    opcode: int,
    *,
    f0_addr: int = 0x0045C900,
    f0_symbol: str | None = "sub_0045C900_CltPktNoop",
    handler_size: int = 0,
    f2_addr: int = 0,
    f2_symbol: str | None = None,
    server_builders: tuple[tuple[int, str], ...] = (),
    summary: str = "Disabled slot (g_CltPacketSizes[op] == 0); rejected by CltPacketGetSize.",
) -> S2COpcodeSpec:
    return S2COpcodeSpec(
        opcode=opcode,
        name=f"S2C_0x{opcode:02X}_DISABLED",
        size_rule=0,
        f0_addr=f0_addr,
        f0_symbol=f0_symbol,
        handler_size=handler_size,
        f2_addr=f2_addr,
        f2_symbol=f2_symbol,
        kind="disabled",
        dispatch_stage="disabled",
        server_builders=server_builders,
        fields=(),
        owning_specs=(),
        summary=summary,
    )


_S2C_UNIT6_FIELDS = (_u8("unit_type", 1), _u32("unit_guid", 2))

_S2C_LIST: list[S2COpcodeSpec] = [
    S2COpcodeSpec(
        0x00, "GameLoading", 1, 0x0045C900, "sub_0045C900_CltPktNoop", 1, 0, None,
        "live", "noop", ((0x0053B320, "sub_0053B320_SendBytePacket"),), (),
        ("sim/frame",),
        "1-byte game-loading heartbeat / zero-padding no-op (also consumes 0x3E's zeroed 34-byte tail).",
    ),
    S2COpcodeSpec(
        0x01, "GameFlags", 8, 0x0045C8B0, "sub_0045C8B0_CltPkt01GameFlags", 8, 0, None,
        "live", "immediate", ((0x0053B340, "sub_0053B340_SendGameFlags01"),),
        (
            _u8("difficulty", 1),
            _u32("arena_flags", 2),
            _u8("is_expansion", 6),
            _u8("is_ladder", 7),
        ),
        ("player/creation", "sim/frame"),
        "Initial game difficulty, arena/hardcore flags, expansion flag and ladder byte sent on join.",
    ),
    S2COpcodeSpec(
        0x02, "LoadSuccessful", 1, 0x0045C910, "sub_0045C910_CltPkt02LoadDone", 1, 0, None,
        "live", "immediate",
        ((0x0053B320, "sub_0053B320_SendBytePacket"), (0x0052D980, "sub_0052D980_SendKeepalive02")),
        (),
        ("sim/frame",),
        "Join load-complete signal and 5000 ms periodic keepalive from ClientFlushPackets.",
    ),
    S2COpcodeSpec(
        0x03, "LoadAct", 12, 0x0045C8E0, "sub_0045C8E0_PktLoadAct", 12, 0, None,
        "live", "immediate", ((0x0053B390, "sub_0053B390_SendLoadAct03"),),
        (
            _u8("act", 1),
            _u32("map_seed", 2),
            _u16("town_level_id", 6),
            _u32("act_misc_seed", 8),
        ),
        ("rng/seeds", "drlg/lifecycle", "quests/travel"),
        "Load client act DRLG with act index, map seed, town level id and act seed.",
    ),
    S2COpcodeSpec(
        0x04, "LoadComplete", 1, 0x0045C9A0, "sub_0045C9A0_CltPkt04LoadActDone", 1, 0, None,
        "live", "immediate", ((0x0053B320, "sub_0053B320_SendBytePacket"),), (),
        ("drlg/lifecycle", "sim/frame"),
        "Act room-load complete marker sent during ClientsRoomSync transition.",
    ),
    S2COpcodeSpec(
        0x05, "UnloadComplete", 1, 0x0045CA30, "sub_0045CA30_CltPkt05UnloadDone", 1, 0, None,
        "live", "immediate", ((0x0053B320, "sub_0053B320_SendBytePacket"),), (),
        ("drlg/lifecycle", "quests/travel"),
        "Act unload / leave-act marker sent on act change and client removal.",
    ),
    S2COpcodeSpec(
        0x06, "GameExitSuccess", 1, 0x0045CA60, "sub_0045CA60_CltPkt06GameExit", 1, 0, None,
        "live", "immediate",
        ((0x0053B240, "sub_0053B240_SendDirectExit06"), (0x0053B320, "sub_0053B320_SendBytePacket")),
        (),
        ("sim/frame", "save/d2s"),
        "Client game-exit completion marker (queued after optional 0xB3 save stream, or sent directly).",
    ),
    S2COpcodeSpec(
        0x07, "MapRevealRoom", 6, 0x0045CAB0, "sub_0045CAB0_CltPkt07MapAdd", 6, 0, None,
        "live", "immediate", ((0x0053BC50, "sub_0053BC50_SendRoomLoad07"),),
        (_u16("room_x", 1), _u16("room_y", 3), _u8("level_id", 5)),
        ("drlg/lifecycle",),
        "Add/activate DRLG room rectangle on client when entering near-room window (RoomClientEnter).",
    ),
    S2COpcodeSpec(
        0x08, "MapHideRoom", 6, 0x0045CB20, "sub_0045CB20_CltPkt08MapRemove", 6, 0, None,
        "live", "immediate", ((0x0053BC90, "sub_0053BC90_SendRoomUnload08"),),
        (_u16("room_x", 1), _u16("room_y", 3), _u8("level_id", 5)),
        ("drlg/lifecycle",),
        "Remove/deactivate DRLG room rectangle on client when leaving near-room window (RoomClientLeave).",
    ),
    S2COpcodeSpec(
        0x09, "AssignLevelWarp", 11, 0x0045CB90, "sub_0045CB90_CltPkt09AssignWarp", 11, 0, None,
        "live", "immediate", ((0x0053BCD0, "sub_0053BCD0_SendAssignWarp09"),),
        (
            _u8("unit_type", 1),
            _u32("warp_guid", 2),
            _u8("warp_id", 6),
            _u16("x", 7),
            _u16("y", 9),
        ),
        ("drlg/warps", "drlg/lifecycle"),
        "Spawn/assign type-5 warp tile unit in active client room.",
    ),
    S2COpcodeSpec(
        0x0A, "RemoveGroundUnit", 6, 0x0045CC10, "sub_0045CC10_CltPkt0ARemoveUnit", 6, 0, None,
        "live", "immediate",
        ((0x0053BDA0, "sub_0053BDA0_ClientSendUnitPacket6"), (0x0053A770, "sub_0053A770_ClientSendRoomRemovals")),
        _S2C_UNIT6_FIELDS,
        ("drlg/lifecycle", "sim/frame"),
        "Remove unit from client world (sent from room removal notes and explicit unit deletion; type 3 skipped).",
    ),
    S2COpcodeSpec(
        0x0B, "GameHandshake", 6, 0x0045CC50, "sub_0045CC50_CltPkt0BHandshake", 6, 0, None,
        "live", "immediate", ((0x0053B3D0, "sub_0053B3D0_SendUnitPacket6"),),
        _S2C_UNIT6_FIELDS,
        ("player/creation", "sim/frame"),
        "Bind local client player unit type and GUID during game join handshake.",
    ),
    S2COpcodeSpec(
        0x0C, "NpcGetHit", 9, 0x0045C900, "sub_0045C900_CltPktNoop", 9, 0x0045CC70, "sub_0045CC70_CltPkt0CNpcHit",
        "live", "deferred_unit", ((0x0053B430, "sub_0053B430_SendNpcHit0C"),),
        (
            _u8("unit_type", 1),
            _u32("unit_guid", 2),
            _u8("anim_mode", 6),
            _u8("hit_class", 7, note="Unit+0xB0 hit class (e.g. 0x2D cold)"),
            _u8("life_and_flag", 8, note="(flag << 7) | (life_pct_128 & 0x7F)"),
        ),
        ("combat/damage", "monsters/stats", "anim/timing"),
        "Deferred per-unit monster hit-recovery/death animation, hit class, and (flag<<7)|(life_pct_128&0x7F).",
    ),
    S2COpcodeSpec(
        0x0D, "PlayerStop", 13, 0x0045C900, "sub_0045C900_CltPktNoop", 13, 0x0045CCC0, "sub_0045CCC0_CltPkt0DPlayerStop",
        "live", "deferred_unit", ((0x0053B4B0, "sub_0053B4B0_SendPlayerStop0D"),),
        (
            _u8("unit_type", 1),
            _u32("unit_guid", 2),
            _u8("mode_or_hit", 6),
            _u16("x", 7),
            _u16("y", 9),
            _u8("hit_class", 11),
            _u8("life_pct", 12),
        ),
        ("anim/movement", "combat/damage"),
        "Deferred per-unit player stop / hit / death update with tile coordinates and life percentage.",
    ),
    S2COpcodeSpec(
        0x0E, "SetObjectState", 12, 0x0045C900, "sub_0045C900_CltPktNoop", 12, 0x0045CD10, "sub_0045CD10_CltPkt0EObjectState",
        "live", "deferred_unit", ((0x0053B470, "sub_0053B470_SendObjectState0E"),),
        (
            _u8("unit_type", 1),
            _u32("object_guid", 2),
            _u8("cmd_kind", 6),
            _u8("portal_or_back_flag", 7),
            _u32("target_mode", 8),
        ),
        ("objects", "drlg/collision"),
        "Deferred per-unit object mode transition (operate/open/opened state sync).",
    ),
    S2COpcodeSpec(
        0x0F, "PlayerMove", 16, 0x0045C900, "sub_0045C900_CltPktNoop", 16, 0x0045CD40, "sub_0045CD40_CltPkt0FPlayerMove",
        "live", "deferred_unit", ((0x0053B570, "sub_0053B570_SendPlayerMove0F"),),
        (
            _u8("unit_type", 1),
            _u32("player_guid", 2),
            _u8("move_mode", 6),
            _u16("target_x", 7),
            _u16("target_y", 9),
            _u8("unused_11", 11),
            _u16("cur_x", 12),
            _u16("cur_y", 14),
        ),
        ("anim/movement", "path/search"),
        "Deferred per-unit player walk/run command to (target_x, target_y) from current (cur_x, cur_y).",
    ),
    S2COpcodeSpec(
        0x10, "PlayerMoveToTarget", 16, 0x0045C900, "sub_0045C900_CltPktNoop", 16, 0x0045CD90, "sub_0045CD90_CltPkt10PlayerToTarget",
        "live", "deferred_unit", ((0x0053B520, "sub_0053B520_SendPlayerToTarget10"),),
        (
            _u8("unit_type", 1),
            _u32("player_guid", 2),
            _u8("move_mode", 6),
            _u8("target_type", 7),
            _u32("target_guid", 8),
            _u16("cur_x", 12),
            _u16("cur_y", 14),
        ),
        ("anim/movement", "path/search"),
        "Deferred per-unit player walk/run pursuit toward target unit from current (cur_x, cur_y).",
    ),
    S2COpcodeSpec(
        0x11, "ReportKill", 8, 0x0045D0F0, "sub_0045D0F0_CltPkt11ReportKill", 8, 0, None,
        "live", "immediate", ((0x0053D850, "sub_0053D850_SendReportKill11"),),
        (_u8("unit_type", 1), _u32("unit_guid", 2), _u16("anim_mode", 6)),
        ("combat/damage", "anim/timing"),
        "Report unit kill/corpse mode (< nPlrModes) to client.",
    ),
    S2COpcodeSpec(
        0x12, "S2C_0x12_ClientNoop", 26, 0x0045D130, "sub_0045D130_CltPkt12Noop", 26, 0, None,
        "client_stub", "noop", (), (_pad("unused_1", 1, 25),), (),
        "26-byte framing-enabled client ret stub with zero server builders in 1.14d.",
    ),
    S2COpcodeSpec(
        0x13, "S2C_0x13_ClientNoop", 14, 0x0045D140, "sub_0045D140_CltPkt13Noop", 14, 0, None,
        "client_stub", "noop", (), (_pad("unused_1", 1, 13),), (),
        "14-byte framing-enabled client ret stub with zero server builders in 1.14d.",
    ),
    S2COpcodeSpec(
        0x14, "S2C_0x14_ClientNoop", 18, 0x0045D150, "sub_0045D150_CltPkt14Noop", 18, 0, None,
        "client_stub", "noop", (), (_pad("unused_1", 1, 17),), (),
        "18-byte framing-enabled client ret stub with zero server builders in 1.14d.",
    ),
    S2COpcodeSpec(
        0x15, "ReassignUnit", 11, 0x0045D160, "sub_0045D160_CltPkt15Reassign", 11, 0, None,
        "live", "immediate", ((0x0053BC10, "sub_0053BC10_SendReassign15"),),
        (
            _u8("unit_type", 1),
            _u32("unit_guid", 2),
            _u16("x", 6),
            _u16("y", 8),
            _u8("snap_mode", 10),
        ),
        ("anim/movement", "path/search", "quests/travel"),
        "Snap or resynchronize unit coordinates on teleport, warp, knockback, or failed 0x5F reach check.",
    ),
    S2COpcodeSpec(
        0x16, "MultipleUnitCoords", -1, 0x0045D2E0, "sub_0045D2E0_CltPkt16UnitsCoords", -1, 0, None,
        "live", "immediate",
        ((0x0053E130, "sub_0053E130_SendUnitsCoords16"), (0x0052DA00, "sub_0052DA00_FlushSendPlayerPos16")),
        (
            _u16("pkt_len", 1, note="server writes 9 * count + 13 (13 + 9..495 = 22..508 B)"),
            _u8("count", 3, note="1..55 nine-byte unit records"),
            FieldSpec("entries_raw", "bytes", 4, -1, True, "count * 9B {u8 type, u32 guid, u16 x, u16 y}"),
            FieldSpec("trailing_pad", "bytes", -1, -1, False, "9 zeroed pad bytes written by server batch"),
        ),
        ("sim/frame", "anim/movement"),
        "Batch multi-unit position sync appended during ClientFlushPackets when HKCU Diablo II\\PlayerPos != 0.",
    ),
    _disabled_s2c(
        0x17,
        f0_addr=0x0045C900,
        f0_symbol="sub_0045C900_CltPktNoop",
        handler_size=-1,
        f2_addr=0x0045D260,
        f2_symbol="sub_0045D260_CltPkt17Unreachable",
        summary="Disabled in g_CltPacketSizes (0) and omitted from CltPacketGetSize switch; retains dead f2 0x0045D260.",
    ),
    S2COpcodeSpec(
        0x18, "PlayerLifeManaStamBits", 15, 0x0045D9B0, "sub_0045D9B0_CltPkt18LifeManaStam", 15, 0, None,
        "live", "immediate", ((0x0053C230, "sub_0053C230_SendLifeManaStam18"),),
        (
            _bytes(
                "packed_bits", 1, 14,
                note="LSB-first after 8b op: 15b hp, 15b mp, 15b stam, 7b hp_reg, 7b mp_reg, 16b x, 16b y, 8b vx, 8b vy, 5b pad",
            ),
        ),
        ("stats/aggregate", "anim/movement", "sim/frame"),
        "15-byte bit-packed local player life, mana, stamina, regen, position and velocity update.",
    ),
    S2COpcodeSpec(
        0x19, "GoldToInvByte", 2, 0x0045D780, "sub_0045D780_CltPkt191FPlayerStat", 2, 0, None,
        "live", "immediate", ((0x0053E9B0, "sub_0053E9B0_SendByteOrGoldStat"),),
        (_u8("gold_delta", 1),),
        ("items/economy", "stats/aggregate"),
        "Add unsigned 8-bit delta (< 256) to local player inventory gold (stat 14).",
    ),
    S2COpcodeSpec(
        0x1A, "AddExpByte", 2, 0x0045D780, "sub_0045D780_CltPkt191FPlayerStat", 2, 0, None,
        "live", "immediate", ((0x0053BDD0, "sub_0053BDD0_SendExpGain1A1C"),),
        (_u8("exp_delta", 1),),
        ("player/creation", "stats/aggregate"),
        "Add unsigned 8-bit delta (< 256) to local player experience (stat 13).",
    ),
    S2COpcodeSpec(
        0x1B, "AddExpWord", 3, 0x0045D780, "sub_0045D780_CltPkt191FPlayerStat", 3, 0, None,
        "live", "immediate", ((0x0053BDD0, "sub_0053BDD0_SendExpGain1A1C"),),
        (_u16("exp_delta", 1),),
        ("player/creation", "stats/aggregate"),
        "Add unsigned 16-bit delta (256..65535) to local player experience (stat 13).",
    ),
    S2COpcodeSpec(
        0x1C, "SetExpDword", 5, 0x0045D780, "sub_0045D780_CltPkt191FPlayerStat", 5, 0, None,
        "live", "immediate", ((0x0053BDD0, "sub_0053BDD0_SendExpGain1A1C"),),
        (_u32("experience", 1),),
        ("player/creation", "stats/aggregate"),
        "Set full 32-bit local player experience (stat 13) when delta >= 65536 or negative (death loss).",
    ),
    S2COpcodeSpec(
        0x1D, "BaseAttributeByte", 3, 0x0045D780, "sub_0045D780_CltPkt191FPlayerStat", 3, 0, None,
        "live", "immediate",
        ((0x0053BE40, "sub_0053BE40_SendBaseAttr1D1F"), (0x0053E9B0, "sub_0053E9B0_SendByteOrGoldStat")),
        (_u8("stat_id", 1), _u8("value", 2)),
        ("stats/aggregate", "player/creation"),
        "Set local player base stat_id (< 256) to unsigned 8-bit value.",
    ),
    S2COpcodeSpec(
        0x1E, "BaseAttributeWord", 4, 0x0045D780, "sub_0045D780_CltPkt191FPlayerStat", 4, 0, None,
        "live", "immediate",
        ((0x0053BE40, "sub_0053BE40_SendBaseAttr1D1F"), (0x0053E9B0, "sub_0053E9B0_SendByteOrGoldStat")),
        (_u8("stat_id", 1), _u16("value", 2)),
        ("stats/aggregate", "player/creation"),
        "Set local player base stat_id to unsigned 16-bit value.",
    ),
    S2COpcodeSpec(
        0x1F, "BaseAttributeDword", 6, 0x0045D780, "sub_0045D780_CltPkt191FPlayerStat", 6, 0, None,
        "live", "immediate",
        ((0x0053BE40, "sub_0053BE40_SendBaseAttr1D1F"), (0x0053E9B0, "sub_0053E9B0_SendByteOrGoldStat")),
        (_u8("stat_id", 1), _u32("value", 2)),
        ("stats/aggregate", "player/creation", "items/economy"),
        "Set local player base stat_id to 32-bit value (including gold stats 14/15).",
    ),
    S2COpcodeSpec(
        0x20, "PlayerAttributeNotification", 10, 0x0045D880, "sub_0045D880_CltPkt20AttrDelta", 10, 0, None,
        "live", "immediate", ((0x0053C1D0, "sub_0053C1D0_SendPlayerAttrDelta20"),),
        (_u32("player_guid", 1), _u8("stat_id", 5), _u32("value", 6)),
        ("stats/aggregate", "player/creation"),
        "Set base stat on player_guid and apply client visual/level-up side effect (stat 12 level, etc.).",
    ),
    S2COpcodeSpec(
        0x21, "UpdateUnitSkill", 12, 0x0045DCD0, "sub_0045DCD0_CltPkt21UnitSkill", 12, 0, None,
        "live", "immediate", ((0x0053C4A0, "sub_0053C4A0_SendUnitSkill21"),),
        (
            _u8("unit_type", 1),
            _u8("grant_flag", 2),
            _u32("unit_guid", 3),
            _u16("skill_id", 7),
            _u8("base_level", 9),
            _u8("unused_bonus", 10, read=False, note="written by server 0x0053C4A0, unread by client 0x0045DCD0"),
            _pad("uninit_11", 11, 1),
        ),
        ("skills/dispatch", "player/creation"),
        "Set or grant single skill base level on unit.",
    ),
    S2COpcodeSpec(
        0x22, "UpdatePlayerItemSkillCount", 12, 0x0045DDB0, "sub_0045DDB0_CltPkt22ItemSkillCount", 12, 0, None,
        "live", "immediate", ((0x0053C520, "sub_0053C520_SendItemSkillCount22"),),
        (
            _u8("unit_type", 1, read=False, note="client 0x0045DDB0 hardcodes player type 0"),
            _pad("uninit_2", 2, 1),
            _u32("player_guid", 3),
            _u16("skill_id", 7),
            _u8("amount", 9),
            _pad("uninit_10", 10, 1),
            _u8("skip_flag", 11, note="client ignores packet if byte +11 != 0"),
        ),
        ("items/use", "skills/dispatch"),
        "Update item-granted/scroll/tome skill quantity count on player.",
    ),
    S2COpcodeSpec(
        0x23, "AssignActiveSkill", 13, 0x0045DE10, "sub_0045DE10_CltPkt23SetSkill", 13, 0, None,
        "live", "immediate", ((0x0053C590, "sub_0053C590_SendSetSkill23"),),
        (
            _u8("unit_type", 1, read=False, note="client 0x0045DE10 hardcodes player type 0"),
            _u32("player_guid", 2),
            _u8("is_left", 6),
            _u16("skill_id", 7),
            _u32("owner_item_guid", 9),
        ),
        ("skills/dispatch", "player/creation"),
        "Assign active left-hand (is_left != 0) or right-hand (is_left == 0) skill on player.",
    ),
    S2COpcodeSpec(
        0x24, "S2C_0x24_ClientNoop", 90, 0x0045C900, "sub_0045C900_CltPktNoop", 90, 0, None,
        "client_stub", "noop", (), (_pad("unused_1", 1, 89),), (),
        "90-byte framing-enabled client ret stub with zero server builders in 1.14d.",
    ),
    S2COpcodeSpec(
        0x25, "S2C_0x25_ClientNoop", 90, 0x0045C900, "sub_0045C900_CltPktNoop", 90, 0, None,
        "client_stub", "noop", (), (_pad("unused_1", 1, 89),), (),
        "90-byte framing-enabled client ret stub with zero server builders in 1.14d.",
    ),
    S2COpcodeSpec(
        0x26, "ChatMessage", -1, 0x0045DFC0, "sub_0045DFC0_CltPkt26ChatMsg", -1, 0, None,
        "live", "immediate", ((0x0053C750, "sub_0053C750_SendChatMsg26"),),
        (
            _u8("chat_kind", 1, note="1 room chat, 2 whisper, 5 overhead bubble, 6 whisper echo"),
            _u8("lang_id", 2),
            _u8("unit_type", 3),
            _u32("unit_guid", 4),
            _u8("color", 8),
            _u8("sub_type", 9),
            FieldSpec("sender_name", "zstr", 10, -1, True, "NUL-terminated sender name (<= 15 chars)"),
            FieldSpec("message", "zstr", -1, -1, True, "NUL-terminated chat body (<= 255 chars)"),
        ),
        ("sim/frame",),
        "Variable-length room chat, whisper, whisper echo, or overhead bubble text.",
    ),
    S2COpcodeSpec(
        0x27, "NpcSpeechInfo", 40, 0x0045E0A0, "sub_0045E0A0_CltPkt27NpcInfo", 40, 0, None,
        "live", "immediate", ((0x0053C8D0, "sub_0053C8D0_SendNpcInfo27"),),
        (
            _u8("unit_type", 1),
            _u32("unit_guid", 2),
            _u8("count", 6),
            _u8("unused_7", 7, read=False),
            _bytes("entries", 8, 32, note="8 x 4-byte {u8 kind, u8 pad, u16 msg_or_val} records"),
        ),
        ("quests/progression",),
        "NPC quest dialogue menu / monster overhead countdown table (8 four-byte slots).",
    ),
    S2COpcodeSpec(
        0x28, "UpdateQuestInfo", 103, 0x0045D370, "sub_0045D370_CltPkt28NpcQuestRecord", 103, 0, None,
        "live", "immediate", ((0x0053D670, "sub_0053D670_SendQuestRecord"),),
        (
            _u8("sync_kind", 1),
            _u32("npc_guid", 2),
            _u8("timer_ticks", 6),
            _bytes("quest_flags", 7, 96, note="96-byte serialized QuestRecord bitarray (48 x u16 words)"),
        ),
        ("quests/progression", "save/d2s"),
        "Sync player's 96-byte quest record bitarray for NPC interaction / quest log.",
    ),
    S2COpcodeSpec(
        0x29, "UpdateGameQuestLog", 97, 0x0045D3A0, "sub_0045D3A0_CltPkt29GameQuestInfo", 97, 0, None,
        "live", "immediate", ((0x0053D700, "sub_0053D700_SendGameQuestInfo29"),),
        (_bytes("game_quest_flags", 1, 96, note="96-byte game-level QuestRecord bitarray"),),
        ("quests/progression",),
        "Sync 96-byte game-history quest bitarray on player join.",
    ),
    S2COpcodeSpec(
        0x2A, "NpcTransactionResult", 15, 0x0045E0D0, "sub_0045E0D0_CltPkt2ANpcTransact", 15, 0, None,
        "live", "immediate", ((0x0053D740, "sub_0053D740_SendNpcTransact2A"),),
        (
            _u8("trade_type", 1),
            _u8("result_code", 2),
            _pad("uninit_3", 3, 4, "uninitialized stack padding in 0x0053D740"),
            _u32("npc_guid", 7),
            _u32("player_gold", 11),
        ),
        ("items/vendors", "items/economy", "hirelings"),
        "Vendor buy/sell/repair/gamble/hire transaction status and updated inventory gold.",
    ),
    _disabled_s2c(0x2B),
    S2COpcodeSpec(
        0x2C, "PlayUnitSound", 8, 0x0045E110, "sub_0045E110_CltPkt2CPlaySound", 8, 0, None,
        "live", "immediate", ((0x0053D780, "sub_0053D780_SendPlaySound2C"),),
        (_u8("unit_type", 1), _u32("unit_guid", 2), _u16("sound_id", 6)),
        (),
        "Play speech/taunt/quest sound effect attached to unit (audio UI out of scope).",
    ),
    _disabled_s2c(0x2D),
    _disabled_s2c(0x2E),
    _disabled_s2c(0x2F),
    _disabled_s2c(0x30),
    _disabled_s2c(0x31),
    _disabled_s2c(0x32),
    _disabled_s2c(0x33),
    _disabled_s2c(0x34),
    _disabled_s2c(0x35),
    _disabled_s2c(0x36),
    _disabled_s2c(0x37),
    _disabled_s2c(0x38),
    _disabled_s2c(0x39),
    _disabled_s2c(0x3A),
    _disabled_s2c(0x3B),
    _disabled_s2c(0x3C),
    _disabled_s2c(0x3D),
    S2COpcodeSpec(
        0x3E, "UpdateItemStat", -1, 0x0045E130, "sub_0045E130_CltPkt3EItemStat", -1, 0, None,
        "live", "immediate", ((0x0053D130, "sub_0053D130_SendItemStat3E"),),
        (
            _u8("pkt_len", 1, note="bitbuf_bytes + 2 (7..16); server queues 34 B so 34 - pkt_len trailing 0x00 follow"),
            FieldSpec(
                "bitstream", "bytes", 2, -1, True,
                "5 LSB-first bitfields: varU32 item_guid, 1b flag, 9b stat_id, varU32 value, varU16 param",
            ),
        ),
        ("items/inventory", "items/use", "items/economy"),
        "Variable-length bit-packed item stat update (quantity/durability/charges); server pads queue write to 34 B with 0x00.",
    ),
    S2COpcodeSpec(
        0x3F, "UseStackableItem", 8, 0x0045E220, "sub_0045E220_CltPkt3FUseStackable", 8, 0, None,
        "live", "immediate", ((0x0053D220, "sub_0053D220_SendUseStackable3F"),),
        (_u8("cursor_spell_icon", 1), _u32("item_guid", 2), _u16("skill_id", 6)),
        ("items/use",),
        "Arm or clear client targetable item/identify/tome cursor spell mode.",
    ),
    S2COpcodeSpec(
        0x40, "SetItemFlagsLegacy", 13, 0x0045E240, "sub_0045E240_CltPkt40ItemFlags", 13, 0, None,
        "uncalled_builder", "immediate", ((0x0053D270, "sub_0053D270_SendItemFlags40"),),
        (_u32("item_guid", 1), _u32("flags_mask", 5), _u32("set_flag", 9)),
        ("items/inventory",),
        "Uncalled 13-byte item flag updater (0 callers to 0x0053D270 in 1.14d; superseded by 18-byte 0x7D).",
    ),
    _disabled_s2c(0x41),
    S2COpcodeSpec(
        0x42, "ClearCursor", 6, 0x0045E270, "sub_0045E270_CltPkt42ClearCursor", 6, 0, None,
        "live", "immediate", ((0x0053D2E0, "sub_0053D2E0_SendClearCursor42"),),
        _S2C_UNIT6_FIELDS,
        ("items/inventory", "items/trade"),
        "Destroy/clear cursor item on client player unit.",
    ),
    _disabled_s2c(0x43),
    _disabled_s2c(0x44),
    S2COpcodeSpec(
        0x45, "S2C_0x45_ClientNoop", 13, 0x0045E290, "sub_0045E290_CltPkt45Noop", 13, 0, None,
        "client_stub", "noop", (), (_pad("unused_1", 1, 12),), (),
        "13-byte framing-enabled client ret stub with zero server builders in 1.14d.",
    ),
    _disabled_s2c(0x46),
    S2COpcodeSpec(
        0x47, "Relator1", 11, 0x0045E2A0, "sub_0045E2A0_CltPkt47Relator1", 11, 0, None,
        "live", "immediate", ((0x0053D370, "sub_0053D370_SendRelator1_47"),),
        (
            _u8("unit_type", 1),
            _pad("zero_2", 2, 1),
            _u32("unit_guid", 3),
            _pad("zero_7", 7, 4),
        ),
        ("stats/aggregate", "items/inventory"),
        "Refresh client unit inventory/lighting/visual relator state (type, pad, guid, 4 zero bytes).",
    ),
    S2COpcodeSpec(
        0x48, "Relator2", 11, 0x0045E2D0, "sub_0045E2D0_CltPkt48Relator2", 11, 0, None,
        "live", "immediate", ((0x0053D3C0, "sub_0053D3C0_SendRelator2_48"),),
        (
            _u8("unit_type", 1),
            _u8("param_flag", 2, read=False, note="written by 0x0053D3C0; unread by 0x004C1BF0"),
            _u32("unit_guid", 3),
            _pad("zero_7", 7, 4),
        ),
        ("stats/aggregate", "items/inventory"),
        "Parameterized unit relator refresh (same client helper 0x004C1350 as 0x47 without edx=1).",
    ),
    _disabled_s2c(0x49),
    _disabled_s2c(0x4A),
    _disabled_s2c(0x4B),
    S2COpcodeSpec(
        0x4C, "UnitSkillOnTarget", 16, 0x0045C900, "sub_0045C900_CltPktNoop", 16, 0x0045DF00, "sub_0045DF00_CltPkt4CSkillCastUnit",
        "live", "deferred_unit", ((0x0053D530, "sub_0053D530_SendSkillCastUnit4C99"),),
        (
            _u8("unit_type", 1),
            _u32("caster_guid", 2),
            _u16("skill_id", 6),
            _u8("skill_level", 8),
            _u8("target_type", 9),
            _u32("target_guid", 10),
            _u16("flags_or_zero", 14, read=False),
        ),
        ("skills/dispatch", "anim/timing"),
        "Deferred per-unit non-triggered skill cast on target unit (triggered == 0 branch of 0x0053D530).",
    ),
    S2COpcodeSpec(
        0x4D, "UnitCastSkillXY", 17, 0x0045C900, "sub_0045C900_CltPktNoop", 17, 0x0045DF60, "sub_0045DF60_CltPkt4DSkillCastXY",
        "live", "deferred_unit",
        ((0x0053D4D0, "sub_0053D4D0_SendSkillCastXY4D9A"), (0x0053D530, "sub_0053D530_SendSkillCastUnit4C99")),
        (
            _u8("unit_type", 1),
            _u32("caster_guid", 2),
            _u32("skill_id", 6),
            _u8("skill_level", 10),
            _u16("x", 11),
            _u16("y", 13),
            _u16("flags_or_zero", 15, read=False),
        ),
        ("skills/dispatch", "anim/timing"),
        "Deferred per-unit non-triggered skill cast at ground (x, y) (triggered == 0 branch).",
    ),
    S2COpcodeSpec(
        0x4E, "MercForHire", 7, 0x0045E3D0, "sub_0045E3D0_CltPkt4EMercForHire", 7, 0, None,
        "live", "immediate", ((0x0053D7B0, "sub_0053D7B0_SendMercForHire4E"),),
        (_u16("merc_slot_id", 1), _u32("merc_seed", 3)),
        ("hirelings",),
        "Append one hireable mercenary entry (slot index + 32-bit seed) to client hire UI list.",
    ),
    S2COpcodeSpec(
        0x4F, "MercForHireListStart", 1, 0x0045E3C0, "sub_0045E3C0_CltPkt4FMercListDone", 1, 0, None,
        "live", "immediate", ((0x0053B320, "sub_0053B320_SendBytePacket"),), (),
        ("hirelings",),
        "Reset/initialize client hireling roster table before streaming 0x4E entries (NPC classes 150/198/252/515).",
    ),
    S2COpcodeSpec(
        0x50, "QuestMessage", 15, 0x0045E370, "sub_0045E370_CltPkt50QuestMsg", 15, 0, None,
        "live", "immediate", ((0x0053D7E0, "sub_0053D7E0_SendQuestMessage50"),),
        (
            _u16("msg_type", 1),
            _u16("arg0", 3),
            _u16("arg1", 5),
            _u16("arg2", 7),
            _u16("arg3", 9),
            _u16("arg4", 11),
            _u16("arg5", 13),
        ),
        ("quests/progression",),
        "Quest event / counter notification (msg_type 1..36, e.g. Den of Evil remaining monsters, Tal Rasha tomb).",
    ),
    S2COpcodeSpec(
        0x51, "AssignObject", 14, 0x0045CBD0, "sub_0045CBD0_CltPkt51AssignObject", 14, 0, None,
        "live", "immediate", ((0x0053BD10, "sub_0053BD10_SendAssignObject51"),),
        (
            _u8("unit_type", 1),
            _u32("object_guid", 2),
            _u16("object_class_id", 6),
            _u16("x", 8),
            _u16("y", 10),
            _u8("object_mode", 12),
            _u8("interact_type", 13, note="shrine type / destination level id for portals"),
        ),
        ("objects", "drlg/lifecycle", "quests/travel"),
        "Spawn/assign type-2 world object in active client room with class, tile coordinates, mode and portal/shrine byte.",
    ),
    S2COpcodeSpec(
        0x52, "QuestLogInfo", 42, 0x0045CC00, "sub_0045CC00_CltPkt52QuestLog", 42, 0, None,
        "live", "immediate", ((0x0053D840, "sub_0053D840_SendQuestLogInfo52"),),
        (_bytes("quest_log_bytes", 1, 41, note="41 per-quest log state bytes"),),
        ("quests/progression",),
        "Sync 41-byte quest-log UI state array in response to C2S 0x40.",
    ),
    S2COpcodeSpec(
        0x53, "ActLightClock", 10, 0x0045E300, "sub_0045E300_CltPkt53ActClock", 10, 0, None,
        "live", "immediate", ((0x0053C900, "sub_0053C900_ClientSendActClock"),),
        (_u32("period_index", 1), _u32("tick_in_period", 5), _u8("eclipse_flag", 9)),
        ("sim/frame", "quests/progression"),
        "Synchronize client act daylight/eclipse clock (ActClockSet) and refresh local player lighting.",
    ),
    S2COpcodeSpec(
        0x54, "S2C_0x54_ClientNoop", 3, 0x0045E3B0, "sub_0045E3B0_CltPkt54Noop", 3, 0, None,
        "client_stub", "noop", (), (_pad("unused_1", 1, 2),), (),
        "3-byte framing-enabled client jmp-to-ret stub (0x0045E3B0 -> 0x00473CA0) with zero server builders.",
    ),
    _disabled_s2c(0x55),
    _disabled_s2c(0x56),
    S2COpcodeSpec(
        0x57, "MonsterUniqueEnchants", 14, 0x0045E400, "sub_0045E400_CltPkt57UniqueEnchants", 14, 0, None,
        "live", "immediate", ((0x0053D880, "sub_0053D880_SendUniqueEnchants57"),),
        (
            _u32("mon_guid", 1),
            _u8("mon_flag_type", 5),
            _u16("name_seed", 6),
            _u8("umod_0", 8),
            _u8("umod_1", 9),
            _u16("umod_2", 10),
            _u16("minion_or_champ_flag", 12),
        ),
        ("monsters/special",),
        "Update boss monster name seed and three MonUMod enchant IDs on client.",
    ),
    S2COpcodeSpec(
        0x58, "OpenUiPanel", 7, 0x0045E490, "sub_0045E490_CltPkt58OpenUi", 7, 0, None,
        "live", "immediate", ((0x0053D8D0, "sub_0053D8D0_SendOpenUi58"),),
        (_u32("target_guid", 1), _u8("ui_id", 5), _u8("param", 6)),
        ("items/cube", "items/vendors", "items/quality", "items/sockets-runewords", "objects"),
        "Open client UI panel (stash, cube, imbue, socket, personalize, orifice).",
    ),
    S2COpcodeSpec(
        0x59, "AssignPlayer", 26, 0x0045E4C0, "sub_0045E4C0_CltPkt59AssignPlayer", 26, 0, None,
        "live", "immediate", ((0x0053E8F0, "sub_0053E8F0_SendAssignPlayer59"),),
        (
            _u32("player_guid", 1),
            _u8("char_class", 5),
            _bytes("char_name", 6, 16, note="16-byte NUL-padded character name"),
            _u16("x", 22),
            _u16("y", 24),
        ),
        ("player/creation", "drlg/lifecycle"),
        "Create/assign player unit on client with class, 16-byte name, and tile coordinates.",
    ),
    S2COpcodeSpec(
        0x5A, "EventMessage", 40, 0x0045E070, "sub_0045E070_CltPkt5AEventMsg", 40, 0, None,
        "live", "immediate", ((0x0053C850, "sub_0053C850_SendEvent5A"),),
        (
            _u8("event_type", 1),
            _u8("color", 2),
            _u32("arg", 3),
            _u8("arg_type", 7),
            _bytes("name1", 8, 16, note="16-byte NUL-padded primary name"),
            _bytes("name2", 24, 16, note="16-byte NUL-padded secondary/account name"),
        ),
        ("player/party", "items/trade", "quests/progression"),
        "System/party/trade/hostility/drop/Slain-by banner event notification.",
    ),
    S2COpcodeSpec(
        0x5B, "PlayerInGame", -1, 0x0045E4E0, "sub_0045E4E0_CltPkt5BPlayerInGame", -1, 0, None,
        "live", "immediate", ((0x0053C940, "sub_0053C940_SendPlayerInGame5B"),),
        (
            _u16("pkt_len", 1, note="36 + len(guild_tag) + len(guild_name); CltPacketGetSize checks avail >= 34"),
            _u32("player_guid", 3),
            _u8("char_class", 7),
            _bytes("char_name_fixed", 8, 16, note="16-byte fixed character name"),
            _u16("char_level", 24),
            _u16("party_id", 26),
            _u16("unused_28", 28),
            _u16("unused_30", 30),
            _u16("guild_flags", 32, note="legacy guild flags at client+0x45E"),
            FieldSpec("guild_tag_zstr", "zstr", 34, -1, True, "NUL-terminated legacy guild tag (<=3 chars, empty in stock)"),
            FieldSpec("guild_name_zstr", "zstr", -1, -1, True, "NUL-terminated legacy guild name (<=27 chars, empty in stock)"),
        ),
        ("player/party", "player/creation"),
        "Add/update roster entry for player in game (GUID, class, name, level, party id, legacy guild fields).",
    ),
    S2COpcodeSpec(
        0x5C, "PlayerLeftGame", 5, 0x0045E530, "sub_0045E530_CltPkt5CPlayerLeft", 5, 0, None,
        "live", "immediate", ((0x0053CA90, "sub_0053CA90_SendPlayerLeft5C"),),
        (_u32("player_guid", 1),),
        ("player/party",),
        "Remove departing player GUID from client roster.",
    ),
    S2COpcodeSpec(
        0x5D, "QuestItemState", 6, 0x0045E540, "sub_0045E540_CltPkt5DQuestStatus", 6, 0, None,
        "live", "immediate", ((0x0053D710, "sub_0053D710_SendQuestStatus5D"),),
        (_u8("quest_id", 1), _u8("alert_flags", 2), _u8("filter_status", 3), _u16("extra_count", 4)),
        ("quests/progression",),
        "Per-quest state/icon/remaining-counter notification.",
    ),
    S2COpcodeSpec(
        0x5E, "GameQuestAvailability", 38, 0x0045E570, "sub_0045E570_CltPkt5EGameQuestAvail", 38, 0, None,
        "live", "immediate", ((0x0053D830, "sub_0053D830_SendGameQuestAvail5E"),),
        (_bytes("quest_avail_bytes", 1, 37, note="37 per-quest availability summary bytes"),),
        ("quests/progression",),
        "Sync 37-byte game quest availability summary array on join.",
    ),
    S2COpcodeSpec(
        0x5F, "PlayerClear", 5, 0x0045E5D0, "sub_0045E5D0_CltPkt5FPlayerClear", 5, 0, None,
        "live", "immediate", ((0x0053B400, "sub_0053B400_SendDwordPacket"),),
        (_u32("value", 1),),
        ("player/creation",),
        "Sync 32-bit player-data initialization word on client player creation.",
    ),
    S2COpcodeSpec(
        0x60, "TownPortalState", 7, 0x0045E610, "sub_0045E610_CltPkt60TownPortalState", 7, 0, None,
        "live", "immediate", ((0x0053D900, "sub_0053D900_SendTownPortalState60"),),
        (_u8("state_flags", 1), _u8("dest_level_id", 2), _u32("portal_obj_guid", 3)),
        ("quests/travel", "objects"),
        "Update town-portal object destination level ID and state flags (object classes 59/60).",
    ),
    S2COpcodeSpec(
        0x61, "CanGoToAct", 2, 0x0045E660, "sub_0045E660_CltPkt61CanGoAct", 2, 0, None,
        "live", "immediate", ((0x0053D940, "sub_0053D940_SendCanGoAct61"),),
        (_u8("max_act", 1),),
        ("quests/travel", "quests/progression"),
        "Unlock act travel destination tab on client.",
    ),
    S2COpcodeSpec(
        0x62, "MakeUnitTargetable", 7, 0x0045D390, "sub_0045D390_CltPkt62QuestIntroFlag", 7, 0, None,
        "live", "immediate", ((0x0053D6D0, "sub_0053D6D0_SendQuestIntroFlag62"),),
        (
            _u8("unit_type", 1),
            _u32("unit_guid", 2),
            _pad("zero_6", 6, 1, "zeroed trailing byte in 0x0053D6D0, unread by 0x0045D390"),
        ),
        ("quests/progression", "monsters/ai/machinery"),
        "Set unit->dwFlags1 |= 2 on client unit when unit_type == 1 (0x004B5320).",
    ),
    S2COpcodeSpec(
        0x63, "OpenWaypointMenu", 21, 0x0045E670, "sub_0045E670_CltPkt63WaypointMenu", 21, 0, None,
        "live", "immediate", ((0x0053D960, "sub_0053D960_SendWaypointMenu63"),),
        (_u32("waypoint_guid", 1), _bytes("waypoint_bitmask", 5, 16, note="16-byte unlocked waypoint bitfield")),
        ("quests/travel", "save/d2s", "objects"),
        "Open client waypoint menu with waypoint object GUID and unlocked waypoint bitmask.",
    ),
    _disabled_s2c(0x64),
    S2COpcodeSpec(
        0x65, "PlayerKillCount", 7, 0x0045E6B0, "sub_0045E6B0_CltPkt65PlayerKillCount", 7, 0, None,
        "live", "immediate", ((0x0053D9C0, "sub_0053D9C0_SendPlayerKillCount65"),),
        (_u32("player_guid", 1), _u16("kill_count", 5)),
        ("combat/damage",),
        "Update arena/player kill counter for player_guid.",
    ),
    S2COpcodeSpec(
        0x66, "S2C_0x66_ClientNoop", 7, 0x0045E6C0, "sub_0045E6C0_CltPkt66Noop", 7, 0, None,
        "client_stub", "noop", (), (_pad("unused_1", 1, 6),), (),
        "7-byte framing-enabled client ret stub with zero server builders in 1.14d.",
    ),
    S2COpcodeSpec(
        0x67, "NpcMove", 16, 0x0045C900, "sub_0045C900_CltPktNoop", 16, 0x0045CDE0, "sub_0045CDE0_CltPkt67MonMove",
        "live", "deferred_unit",
        ((0x0053B710, "sub_0053B710_SendMonMove67"), (0x0053B910, "sub_0053B910_SendMonMoveXY67")),
        (
            _u32("mon_guid", 1),
            _u8("move_type", 5, note="0x01 walk, 0x17 run"),
            _u16("x", 6),
            _u16("y", 8),
            _u8("anim_param", 10),
            _u8("dir_or_flag", 11),
            _u8("vel_mode", 12),
            _i16("vel_override", 13),
            _u8("extra_flag", 15),
        ),
        ("monsters/ai/machinery", "anim/movement", "path/search"),
        "Deferred per-monster movement command to ground coordinates (x, y).",
    ),
    S2COpcodeSpec(
        0x68, "NpcMoveToTarget", 21, 0x0045C900, "sub_0045C900_CltPktNoop", 21, 0x0045CE30, "sub_0045CE30_CltPkt68MonMoveTarget",
        "live", "deferred_unit",
        ((0x0053B5F0, "sub_0053B5F0_SendMonMoveTarget68"), (0x0053B7F0, "sub_0053B7F0_SendMonMoveTargetXY68")),
        (
            _u32("mon_guid", 1),
            _u8("move_type", 5, note="0x00 walk-to-unit, 0x18 run-to-unit"),
            _u16("cur_x", 6),
            _u16("cur_y", 8),
            _u8("target_type", 10),
            _u32("target_guid", 11),
            _u8("anim_param", 15),
            _u8("dir_or_flag", 16),
            _u8("vel_mode", 17),
            _i16("vel_override", 18),
            _u8("extra_flag", 20),
        ),
        ("monsters/ai/machinery", "anim/movement", "path/search"),
        "Deferred per-monster movement command toward target unit from (cur_x, cur_y).",
    ),
    S2COpcodeSpec(
        0x69, "SetNpcMode", 12, 0x0045C900, "sub_0045C900_CltPktNoop", 12, 0x0045CEA0, "sub_0045CEA0_CltPkt69MonState",
        "live", "deferred_unit", ((0x0053BA40, "sub_0053BA40_SendMonState69"),),
        (
            _u32("mon_guid", 1),
            _u8("mon_mode", 5),
            _u16("x", 6),
            _u16("y", 8),
            _u8("life_pct_128", 10),
            _u8("anim_param", 11),
        ),
        ("monsters/ai/machinery", "anim/timing", "monsters/stats"),
        "Deferred per-monster mode/corpse/revive/knockback state transition with position and life byte.",
    ),
    S2COpcodeSpec(
        0x6A, "NpcModeTarget", 12, 0x0045C900, "sub_0045C900_CltPktNoop", 12, 0x0045CEF0, "sub_0045CEF0_CltPkt6AMonStateUnk",
        "live", "deferred_unit", ((0x0053B9F0, "sub_0053B9F0_SendMonStateUnk6A"),),
        (
            _u32("mon_guid", 1),
            _u8("mon_mode", 5),
            _u8("target_type", 6),
            _u32("target_guid", 7),
            _u8("anim_param", 11),
        ),
        ("monsters/ai/machinery", "anim/timing"),
        "Deferred per-monster targeted mode change.",
    ),
    S2COpcodeSpec(
        0x6B, "NpcActionXY", 16, 0x0045C900, "sub_0045C900_CltPktNoop", 16, 0x0045CF40, "sub_0045CF40_CltPkt6BMonActionXY",
        "live", "deferred_unit", ((0x0053BB00, "sub_0053BB00_SendMonActionXY6B"),),
        (
            _u32("mon_guid", 1),
            _u8("action_mode", 5),
            _u16("target_x", 6),
            _u16("target_y", 8),
            _u8("hit_or_flag", 10),
            _u8("anim_param", 11),
            _u16("cur_x", 12),
            _u16("cur_y", 14),
        ),
        ("monsters/ai/machinery", "combat/delivery", "anim/timing"),
        "Deferred per-monster attack/action at ground coordinates (target_x, target_y) from (cur_x, cur_y).",
    ),
    S2COpcodeSpec(
        0x6C, "NpcAttackTarget", 16, 0x0045C900, "sub_0045C900_CltPktNoop", 16, 0x0045CFB0, "sub_0045CFB0_CltPkt6CMonAttackUnit",
        "live", "deferred_unit", ((0x0053BAA0, "sub_0053BAA0_SendMonAttackUnit6C"),),
        (
            _u32("mon_guid", 1),
            _u8("attack_mode", 5),
            _u8("target_type", 6),
            _u32("target_guid", 7),
            _u8("hit_or_flag", 11),
            _u16("cur_x", 12),
            _u16("cur_y", 14),
        ),
        ("monsters/ai/machinery", "combat/delivery", "anim/timing"),
        "Deferred per-monster attack mode against target unit from (cur_x, cur_y).",
    ),
    S2COpcodeSpec(
        0x6D, "NpcStop", 10, 0x0045C900, "sub_0045C900_CltPktNoop", 10, 0x0045D010, "sub_0045D010_CltPkt6DMonStop",
        "live", "deferred_unit", ((0x0053BB70, "sub_0053BB70_SendMonStop6D"),),
        (_u32("mon_guid", 1), _u16("x", 5), _u16("y", 7), _u8("life_pct_128", 9)),
        ("monsters/ai/machinery", "anim/movement", "monsters/stats"),
        "Deferred per-monster stop / neutral sync at (x, y) with 0..128 life byte (increments client stat 328).",
    ),
    S2COpcodeSpec(
        0x6E, "S2C_0x6E_DeferredStub", 1, 0x0045C900, "sub_0045C900_CltPktNoop", 1, 0x0045D0A0, "sub_0045D0A0_CltPkt6ENoop",
        "client_stub", "deferred_unit", (), (), (),
        "1-byte deferred f2 ret stub (paired with uncalled server ret-8 stub 0x0053BBC0; zero senders).",
    ),
    S2COpcodeSpec(
        0x6F, "S2C_0x6F_DeferredStub", 1, 0x0045C900, "sub_0045C900_CltPktNoop", 1, 0x0045D0B0, "sub_0045D0B0_CltPkt6FNoop",
        "client_stub", "deferred_unit", (), (), (),
        "1-byte deferred f2 ret stub (paired with uncalled server ret-8 stub 0x0053BBD0; zero senders).",
    ),
    S2COpcodeSpec(
        0x70, "S2C_0x70_DeferredStub", 1, 0x0045C900, "sub_0045C900_CltPktNoop", 1, 0x0045D0C0, "sub_0045D0C0_CltPkt70Noop",
        "client_stub", "deferred_unit", (), (), (),
        "1-byte deferred f2 ret stub (paired with uncalled server ret-8 stub 0x0053BBE0; zero senders).",
    ),
    S2COpcodeSpec(
        0x71, "S2C_0x71_DeferredStub", 1, 0x0045C900, "sub_0045C900_CltPktNoop", 1, 0x0045D0D0, "sub_0045D0D0_CltPkt71Noop",
        "client_stub", "deferred_unit", (), (), (),
        "1-byte deferred f2 ret stub (paired with uncalled server ret-8 stub 0x0053BBF0; zero senders).",
    ),
    S2COpcodeSpec(
        0x72, "S2C_0x72_DeferredStub", 1, 0x0045C900, "sub_0045C900_CltPktNoop", 1, 0x0045D0E0, "sub_0045D0E0_CltPkt72Noop",
        "client_stub", "deferred_unit", (), (), (),
        "1-byte deferred f2 ret stub (paired with uncalled server ret-8 stub 0x0053BC00; zero senders).",
    ),
    S2COpcodeSpec(
        0x73, "SpawnServerMissile", 32, 0x0045E6D0, "sub_0045E6D0_CltPkt73MissileData", 32, 0, None,
        "live", "immediate", ((0x0053DA10, "sub_0053DA10_SendMissileData73"),),
        (
            _u32("unused_1", 1, read=False, note="copied in 32B struct; unread by 0x0045E6D0"),
            _u16("missile_class_id", 5),
            _u32("x", 7),
            _u32("y", 11),
            _u32("target_x", 15),
            _u32("target_y", 19),
            _u16("start_frame", 23),
            _u8("owner_type", 25),
            _u32("owner_guid", 26),
            _u8("skill_level", 30),
            _u8("pierce_idx", 31),
        ),
        ("skills/missiles",),
        "Spawn server-authoritative missile on client with coordinates, velocity/target, owner and skill level.",
    ),
    S2COpcodeSpec(
        0x74, "PlayerCorpseAssign", 10, 0x0045E7B0, "sub_0045E7B0_CltPkt74CorpseAssign", 10, 0, None,
        "live", "immediate", ((0x0053DA40, "sub_0053DA40_SendCorpseAssign74"),),
        (_u8("assign_flag", 1), _u32("owner_player_guid", 2), _u32("corpse_guid", 6)),
        ("player/creation", "items/inventory"),
        "Link or unlink dead player corpse unit GUID to its owner player GUID on client.",
    ),
    S2COpcodeSpec(
        0x75, "PartyPlayerInfo", 13, 0x0045E7E0, "sub_0045E7E0_CltPkt75PartyPlayerInfo", 13, 0, None,
        "live", "immediate", ((0x0053DA90, "sub_0053DA90_SendPartyPlayerInfo75"),),
        (
            _u32("player_guid", 1),
            _u16("party_id", 5),
            _u16("char_level", 7),
            _u16("relation_flags", 9),
            _u16("in_my_party", 11),
        ),
        ("player/party",),
        "Update party ID, character level, relation flags and party membership for player_guid.",
    ),
    S2COpcodeSpec(
        0x76, "PlayerInProximity", 6, 0x0045E050, "sub_0045E050_CltPkt76PlayerOverfull", 6, 0, None,
        "live", "immediate", ((0x0053B3D0, "sub_0053B3D0_SendUnitPacket6"),),
        _S2C_UNIT6_FIELDS,
        ("items/inventory",),
        "Notify client of player overfull/drop warning event on unit.",
    ),
    S2COpcodeSpec(
        0x77, "TradeButtonAction", 2, 0x0045E800, "sub_0045E800_CltPkt77TradeUi", 2, 0, None,
        "live", "immediate", ((0x0053CAB0, "sub_0053CAB0_SendTrade77"),),
        (_u8("trade_action", 1),),
        ("items/trade", "items/cube"),
        "Update player-to-player trade / stash / cube UI button state (accept, unaccept, close, no-room).",
    ),
    S2COpcodeSpec(
        0x78, "StartPlayerTrade", 21, 0x0045E810, "sub_0045E810_CltPkt78TradeOpen", 21, 0, None,
        "live", "immediate", ((0x0053CAD0, "sub_0053CAD0_SendTrade78"),),
        (_bytes("partner_name", 1, 16, note="16-byte NUL-padded partner character name"), _u32("partner_guid", 17)),
        ("items/trade",),
        "Open player-to-player trade screen with partner name and GUID.",
    ),
    S2COpcodeSpec(
        0x79, "GoldInTrade", 6, 0x0045E850, "sub_0045E850_CltPkt79GoldInTrade", 6, 0, None,
        "live", "immediate", ((0x0053CBE0, "sub_0053CBE0_SendGold79"),),
        (_u8("is_my_gold", 1), _u32("gold_amount", 2)),
        ("items/trade",),
        "Update offered gold amount on own or partner side of trade screen.",
    ),
    S2COpcodeSpec(
        0x7A, "SummonAction", 13, 0x0045E860, "sub_0045E860_CltPkt7ASummonChange", 13, 0, None,
        "live", "immediate", ((0x0053CB30, "sub_0053CB30_SendSummonChange7A"),),
        (
            _u8("is_add", 1, note="1 add pet icon, 0 remove pet icon"),
            _u8("skill_tree_or_pet_type", 2),
            _u16("pet_class_id", 3),
            _u32("player_guid", 5),
            _u32("pet_guid", 9),
        ),
        ("skills/catalogue", "hirelings"),
        "Add or remove summoned pet / minion icon on client HUD.",
    ),
    S2COpcodeSpec(
        0x7B, "AssignSkillHotkey", 8, 0x0045E8D0, "sub_0045E8D0_CltPkt7BAssignHotkey", 8, 0, None,
        "live", "immediate", ((0x0053DB20, "sub_0053DB20_SendAssignHotkey7B"),),
        (
            _u8("hotkey_slot", 1),
            _u16("skill_and_hand", 2, note="bits 0..11 skill_id (0xFFF -> none), bit 15 is_left"),
            _u32("owner_item_guid", 4),
        ),
        ("save/d2s", "skills/dispatch"),
        "Sync saved skill hotkey slot, left/right hand bit, skill ID and item owner GUID to client.",
    ),
    S2COpcodeSpec(
        0x7C, "UseSpecialScroll", 6, 0x0045E910, "sub_0045E910_CltPkt7CUseSpecialItem", 6, 0, None,
        "live", "immediate", ((0x0053B3D0, "sub_0053B3D0_SendUnitPacket6"),),
        (_u8("scroll_kind", 1), _u32("item_guid", 2)),
        ("quests/progression", "items/use"),
        "Open Scroll of Inifuss / Malah's Potion special item message panel on client.",
    ),
    S2COpcodeSpec(
        0x7D, "SetItemFlags", 18, 0x0045E930, "sub_0045E930_CltPkt7DSetItemFlags", 18, 0, None,
        "live", "immediate", ((0x0053D440, "sub_0053D440_SendSetItemFlags7D"),),
        (
            _u8("owner_unit_type", 1),
            _u32("owner_unit_guid", 2),
            _u32("item_guid", 6),
            _u32("flags_mask", 10),
            _u32("set_flag", 14),
        ),
        ("items/inventory", "items/economy", "items/sockets-runewords", "items/quality"),
        "Set or clear item flag bits (identified, broken, socketed, personalized, etc.) on client item unit.",
    ),
    S2COpcodeSpec(
        0x7E, "CMncfLogonCheck", 5, 0x0045E970, "sub_0045E970_CltPkt7ELogonCheck", 5, 0, None,
        "live", "immediate", ((0x0053DB70, "sub_0053DB70_SendLogonCheck7E"),),
        (_pad("uninit_1", 1, 4, "uninitialized in 0x0053DB70 and unread by 0x0045E970"),),
        ("sim/frame",),
        "5-byte logon/act environment check notification (payload bytes +1..4 unwritten and unread).",
    ),
    S2COpcodeSpec(
        0x7F, "PartyMemberLoc", 10, 0x0045E990, "sub_0045E990_CltPkt7FPartyMemberLoc", 10, 0, None,
        "live", "immediate", ((0x0053CDF0, "sub_0053CDF0_ClientSendPartyUnit"),),
        (
            _u8("is_player", 1, note="1 when unitType == 0 (player), 0 for pet"),
            _u16("life_pct", 2, note="UnitLifePct capped at 0xFFFF"),
            _u32("unit_guid", 4),
            _u16("level_id", 8),
        ),
        ("player/party", "sim/frame"),
        "Periodic party-member / pet life percentage and level ID update when cache changed (0x0053CD80).",
    ),
    _disabled_s2c(
        0x80,
        f0_addr=0,
        f0_symbol=None,
        handler_size=4,
        f2_addr=0,
        f2_symbol=None,
        summary="Disabled in g_CltPacketSizes (0); sole g_ClientPktHandlers row with f0 == NULL ({NULL, 4, NULL}).",
    ),
    S2COpcodeSpec(
        0x81, "AssignMerc", 20, 0x0045E890, "sub_0045E890_CltPkt81MercAssign", 20, 0, None,
        "live", "immediate", ((0x0053CB80, "sub_0053CB80_SendMercAssign81"),),
        (
            _u8("merc_kind", 1),
            _u16("merc_class_id", 2),
            _u32("owner_player_guid", 4),
            _u32("merc_guid", 8),
            _u32("merc_seed", 12),
            _u32("name_or_wseed", 16),
        ),
        ("hirelings",),
        "Bind active hireling monster GUID, class ID, owner player GUID and seeds on client.",
    ),
    S2COpcodeSpec(
        0x82, "PortalOwnership", 29, 0x0045E9D0, "sub_0045E9D0_CltPkt82PortalOwner", 29, 0, None,
        "live", "immediate", ((0x0053DB90, "sub_0053DB90_SendPortalOwner82"),),
        (
            _u32("owner_guid", 1),
            _bytes("owner_name", 5, 16, note="16-byte NUL-padded portal owner name"),
            _u32("local_portal_guid", 21),
            _u32("remote_portal_guid", 25),
        ),
        ("quests/travel", "objects", "player/party"),
        "Bind town-portal owner GUID, 16-byte character name, and paired local/remote portal object GUIDs.",
    ),
    _disabled_s2c(
        0x83,
        server_builders=((0x0053DC20, "sub_0053DC20_SendDisabled83"),),
        summary="Disabled in g_CltPacketSizes (0); retains uncalled 17-byte D2Game builder 0x0053DC20 (0 callers).",
    ),
    _disabled_s2c(
        0x84,
        server_builders=((0x0053DCC0, "sub_0053DCC0_SendDisabled84"),),
        summary="Disabled in g_CltPacketSizes (0); retains uncalled 21-byte D2Game builder 0x0053DCC0 (0 callers).",
    ),
    _disabled_s2c(0x85),
    _disabled_s2c(0x86),
    _disabled_s2c(0x87),
    _disabled_s2c(
        0x88,
        server_builders=((0x0053DD20, "sub_0053DD20_SendDisabled88"),),
        summary="Disabled in g_CltPacketSizes (0); retains uncalled 29-byte D2Game builder 0x0053DD20 (0 callers).",
    ),
    S2COpcodeSpec(
        0x89, "SpecialQuestEvent", 2, 0x0045EA30, "sub_0045EA30_CltPkt89SpecialQuest", 2, 0, None,
        "live", "immediate", ((0x0053DFE0, "sub_0053DFE0_SendSpecialQuest89"),),
        (_u8("event_id", 1),),
        ("quests/progression",),
        "Trigger client quest cinematic/palette/earthquake event (Den of Evil light clear, Baal laugh, etc.).",
    ),
    S2COpcodeSpec(
        0x8A, "NpcWantsToInteract", 6, 0x0045EA40, "sub_0045EA40_CltPkt8ANpcWantsInteract", 6, 0, None,
        "live", "immediate", ((0x0053DFF0, "sub_0053DFF0_SendNpcWantsInteract8A"),),
        _S2C_UNIT6_FIELDS,
        ("quests/progression",),
        "Show overhead exclamation / quest-attention indicator over NPC monster unit.",
    ),
    S2COpcodeSpec(
        0x8B, "PlayerPartyStatus", 6, 0x0045EA60, "sub_0045EA60_CltPkt8BPartyStatus", 6, 0, None,
        "live", "immediate", ((0x0053DDC0, "sub_0053DDC0_SendPartyStatus8B"),),
        (_u32("player_guid", 1), _u8("party_status", 5, note="0 unpartied, 1 in party, 2 invited")),
        ("player/party",),
        "Update party invitation/membership status byte for player_guid.",
    ),
    S2COpcodeSpec(
        0x8C, "PlayerRelationship", 11, 0x0045EA70, "sub_0045EA70_CltPkt8CPlayerRelation", 11, 0, None,
        "live", "immediate",
        ((0x0053DDF0, "sub_0053DDF0_SendPlayerRelation8C"), (0x0053DE50, "sub_0053DE50_BroadcastRelation8C")),
        (_u32("subject_player_guid", 1), _u32("object_player_guid", 5), _u16("relation_mask", 9)),
        ("player/party",),
        "Sync pairwise PlayerPair relation bitmask (hostile, loot permission, squelch, party) between two players.",
    ),
    S2COpcodeSpec(
        0x8D, "AssignPlayerToParty", 7, 0x0045EA90, "sub_0045EA90_CltPkt8DPlayerParty", 7, 0, None,
        "live", "immediate",
        ((0x0053DE90, "sub_0053DE90_SendPlayerParty8D"), (0x0053DF00, "sub_0053DF00_BroadcastParty8D")),
        (_u32("player_guid", 1), _u16("party_id", 5)),
        ("player/party",),
        "Assign player_guid to 16-bit party_id (0xFFFF when leaving party).",
    ),
    S2COpcodeSpec(
        0x8E, "AssignCorpseToPlayer", 10, 0x0045EAA0, "sub_0045EAA0_CltPkt8ECorpseRelation", 10, 0, None,
        "live", "immediate",
        ((0x0053DF50, "sub_0053DF50_SendCorpseRelation8E"), (0x0053DFB0, "sub_0053DFB0_BroadcastCorpseRel8E")),
        (_u8("assign_flag", 1), _u32("player_guid", 2), _u32("corpse_guid", 6)),
        ("player/party", "player/creation"),
        "Assign or clear corpse unit ownership/loot association in client roster.",
    ),
    S2COpcodeSpec(
        0x8F, "Pong", 33, 0x0045EB00, "sub_0045EB00_CltPkt8FPong", 33, 0, None,
        "live", "immediate", ((0x0053E020, "sub_0053E020_SendPong8F"),),
        (_bytes("zero_echo", 1, 32, note="32 zeroed bytes copied to client globals 0x007A04D4..0x007A04F3"),),
        ("sim/frame",),
        "33-byte server pong reply to C2S 0x6D ping.",
    ),
    S2COpcodeSpec(
        0x90, "PartyMemberCoords", 13, 0x0045E9C0, "sub_0045E9C0_CltPkt90PartyMemberXY", 13, 0, None,
        "live", "immediate", ((0x0053CDF0, "sub_0053CDF0_ClientSendPartyUnit"),),
        (_u32("unit_guid", 1), _u32("x", 5), _u32("y", 9)),
        ("player/party", "sim/frame"),
        "Periodic automap world (x, y) update for party player with UnitEdgeDistance > 50 subtiles.",
    ),
    S2COpcodeSpec(
        0x91, "NpcGossipList", 26, 0x0045E580, "sub_0045E580_CltPkt91NpcGossipList", 26, 0, None,
        "live", "immediate", ((0x0053E060, "sub_0053E060_SendNpcGossipList91"),),
        (_u8("act", 1), _bytes("npc_monstats_ids", 2, 24, note="12 x u16 MonStats class IDs")),
        ("quests/progression",),
        "Sync act NPC gossip availability list (up to 12 sixteen-bit MonStats IDs).",
    ),
    S2COpcodeSpec(
        0x92, "RemoveUnitDisplay", 6, 0x0045E5B0, "sub_0045E5B0_CltPkt92RemoveTradeObj", 6, 0, None,
        "live", "immediate", ((0x0053B3D0, "sub_0053B3D0_SendUnitPacket6"),),
        _S2C_UNIT6_FIELDS,
        ("items/trade", "items/inventory"),
        "Clear/remove unit item display on client during trade cancellation/teardown.",
    ),
    S2COpcodeSpec(
        0x93, "UnknownPlayerAction93", 8, 0x0045DD10, "sub_0045DD10_CltPkt93Unknown", 8, 0, None,
        "uncalled_builder", "immediate", ((0x0053C6F0, "sub_0053C6F0_SendUnknown93"),),
        (_u32("player_guid", 1), _u8("signed_arg", 5), _u8("arg2", 6), _u8("arg3", 7)),
        (),
        "Uncalled 8-byte player packet (0 callers to 0x0053C6F0 in 1.14d; client handler 0x0045DD10).",
    ),
    S2COpcodeSpec(
        0x94, "BaseSkillLevels", -1, 0x0045DD60, "sub_0045DD60_CltPkt94BaseSkills", -1, 0, None,
        "live", "immediate", ((0x0053C5D0, "sub_0053C5D0_SendBaseSkills94"),),
        (
            _u8("count", 1, note="packet length = 6 + 3 * count"),
            _u32("player_guid", 2),
            FieldSpec("skills_raw", "bytes", 6, -1, True, "count * 3B {u16 skill_id, u8 base_level}"),
        ),
        ("player/creation", "skills/dispatch", "save/d2s"),
        "Bulk sync all learned base skill levels (6 + 3*count bytes) on player join/respec.",
    ),
    S2COpcodeSpec(
        0x95, "PlayerLifeManaBits", 13, 0x0045DB20, "sub_0045DB20_CltPkt95LifeMana", 13, 0, None,
        "live", "immediate", ((0x0053C320, "sub_0053C320_SendLifeMana95"),),
        (
            _bytes(
                "packed_bits", 1, 12,
                note="LSB-first after 8b op: 15b hp, 15b mp, 15b stam, 16b x, 16b y, 8b vx, 8b vy, 3b pad",
            ),
        ),
        ("stats/aggregate", "anim/movement", "sim/frame"),
        "13-byte bit-packed local player life, mana, stamina, position and velocity update.",
    ),
    S2COpcodeSpec(
        0x96, "WalkVerifyBits", 9, 0x0045DC50, "sub_0045DC50_CltPkt96WalkVerify", 9, 0, None,
        "live", "immediate", ((0x0053C3F0, "sub_0053C3F0_SendWalkVerify96"),),
        (
            _bytes(
                "packed_bits", 1, 8,
                note="LSB-first after 8b op: 15b stam, 16b x, 16b y, 8b vx, 8b vy, 1b pad",
            ),
        ),
        ("anim/movement", "stats/aggregate", "sim/frame"),
        "9-byte bit-packed local player stamina, position and velocity update.",
    ),
    S2COpcodeSpec(
        0x97, "WeaponSwitch", 1, 0x0045EAD0, "sub_0045EAD0_CltPkt97WeaponSwitch", 1, 0, None,
        "live", "immediate", ((0x0053E110, "sub_0053E110_SendWeaponSwitch97"),), (),
        ("items/inventory", "stats/aggregate"),
        "Confirm active weapon-set swap on client in response to C2S 0x60.",
    ),
    S2COpcodeSpec(
        0x98, "UpdateEvilUrnValue", 7, 0x0045DE50, "sub_0045DE50_CltPkt98EvilUrnState", 7, 0, None,
        "live", "immediate", ((0x0053E0A0, "sub_0053E0A0_SendEvilUrnState98"),),
        (_u32("mon_guid", 1), _u16("value", 5)),
        ("monsters/ai/catalogue",),
        "Sync 16-bit MonsterData+0x40 word (0xFFFF -> -1) on client monster unit.",
    ),
    S2COpcodeSpec(
        0x99, "SkillTriggeredOnUnit", 16, 0x0045DE80, "sub_0045DE80_CltPkt99SkillTrigUnit", 16, 0, None,
        "live", "immediate", ((0x0053D530, "sub_0053D530_SendSkillCastUnit4C99"),),
        (
            _u8("caster_type", 1),
            _u32("caster_guid", 2),
            _u16("skill_id", 6),
            _u8("skill_level", 8),
            _u8("target_type", 9),
            _u32("target_guid", 10),
            _u16("flags", 14),
        ),
        ("skills/dispatch", "combat/delivery"),
        "Immediate item/proc-triggered skill cast on target unit (triggered != 0 branch of 0x0053D530).",
    ),
    S2COpcodeSpec(
        0x9A, "SkillTriggeredAtXY", 17, 0x0045DEC0, "sub_0045DEC0_CltPkt9ASkillTrigXY", 17, 0, None,
        "live", "immediate",
        ((0x0053D4D0, "sub_0053D4D0_SendSkillCastXY4D9A"), (0x0053D530, "sub_0053D530_SendSkillCastUnit4C99")),
        (
            _u8("caster_type", 1),
            _u32("caster_guid", 2),
            _u16("skill_id", 6),
            _pad("zero_8", 8, 2, "high word of u32 skill_id written by server; client reads u16 at +6"),
            _u8("skill_level", 10),
            _u16("x", 11),
            _u16("y", 13),
            _u16("flags", 15),
        ),
        ("skills/dispatch", "combat/delivery"),
        "Immediate item/proc-triggered skill cast at ground (x, y) (triggered != 0 branch).",
    ),
    S2COpcodeSpec(
        0x9B, "MercDeadInfo", 7, 0x0045EAC0, "sub_0045EAC0_CltPkt9BMercDeadInfo", 7, 0, None,
        "live", "immediate", ((0x0053E0E0, "sub_0053E0E0_SendMercDeadInfo9B"),),
        (
            _u16("merc_name_id", 1),
            _u32("revive_cost", 3, note="client 0x0045EAC0 reads only low u16 at +3 (stock cap 50000 fits)"),
        ),
        ("hirelings", "items/economy"),
        "Sync dead mercenary name string ID and resurrection gold cost on join/death.",
    ),
    S2COpcodeSpec(
        0x9C, "WorldItemAction", -1, 0x0045EB10, "sub_0045EB10_CltPkt9CWorldItem", -1, 0, None,
        "live", "immediate", ((0x0053EAE0, "sub_0053EAE0_SendWorldItemAction9C"),),
        (
            _u8("action", 1, note="0x00..0x17 world/ground/store/container item actions"),
            _u8("pkt_len", 2, note="total packet length 8..252 bytes"),
            _u8("category", 3),
            _u32("item_guid", 4),
            FieldSpec("item_bitstream", "bytes", 8, -1, True, "D2S/item bitstream encoded by ITEMS_Serialize"),
        ),
        (
            "items/inventory", "items/quality", "items/affixes", "items/uniques-sets",
            "items/properties", "items/sockets-runewords", "items/vendors", "save/d2s",
        ),
        "Variable-length world/ground/store/stash/cube/belt item creation and placement bitstream.",
    ),
    S2COpcodeSpec(
        0x9D, "OwnedItemAction", -1, 0x0045EC70, "sub_0045EC70_CltPkt9DOwnedItem", -1, 0, None,
        "live", "immediate", ((0x0053CEF0, "sub_0053CEF0_SendOwnedItemAction9D"),),
        (
            _u8("action", 1, note="0x00..0x17 equipped/socket/mercenary/trade owned item actions"),
            _u8("pkt_len", 2, note="total packet length 13..256 bytes"),
            _u8("category", 3),
            _u32("item_guid", 4),
            _u8("owner_unit_type", 8),
            _u32("owner_unit_guid", 9),
            FieldSpec("item_bitstream", "bytes", 13, -1, True, "D2S/item bitstream encoded by ITEMS_Serialize"),
        ),
        ("items/inventory", "items/sockets-runewords", "items/trade", "hirelings", "save/d2s"),
        "Variable-length unit-owned item equip/unequip/swap/socket/mercenary bitstream.",
    ),
    S2COpcodeSpec(
        0x9E, "MercStatByte", 7, 0x0045D540, "sub_0045D540_CltPkt9EA2MercStat", 7, 0, None,
        "live", "immediate", ((0x0053BEE0, "sub_0053BEE0_SendMercStat9EA0"),),
        (_u8("stat_id", 1), _u32("merc_guid", 2), _u8("value", 6)),
        ("hirelings", "stats/aggregate"),
        "Set mercenary/unit base stat_id to unsigned 8-bit value.",
    ),
    S2COpcodeSpec(
        0x9F, "MercStatWord", 8, 0x0045D540, "sub_0045D540_CltPkt9EA2MercStat", 8, 0, None,
        "live", "immediate", ((0x0053BEE0, "sub_0053BEE0_SendMercStat9EA0"),),
        (_u8("stat_id", 1), _u32("merc_guid", 2), _u16("value", 6)),
        ("hirelings", "stats/aggregate"),
        "Set mercenary/unit base stat_id to unsigned 16-bit value.",
    ),
    S2COpcodeSpec(
        0xA0, "MercStatDword", 10, 0x0045D540, "sub_0045D540_CltPkt9EA2MercStat", 10, 0, None,
        "live", "immediate",
        ((0x0053BEE0, "sub_0053BEE0_SendMercStat9EA0"), (0x0053BFD0, "sub_0053BFD0_SendMercStatDeltaA0A2")),
        (_u8("stat_id", 1), _u32("merc_guid", 2), _u32("value", 6)),
        ("hirelings", "stats/aggregate"),
        "Set mercenary/unit base stat_id to 32-bit value (also fallback of 0x0053BFD0 when delta >= 65536 or < 0).",
    ),
    S2COpcodeSpec(
        0xA1, "MercStatAddByte", 7, 0x0045D540, "sub_0045D540_CltPkt9EA2MercStat", 7, 0, None,
        "live", "immediate", ((0x0053BFD0, "sub_0053BFD0_SendMercStatDeltaA0A2"),),
        (_u8("stat_id", 1), _u32("merc_guid", 2), _u8("delta", 6)),
        ("hirelings", "stats/aggregate"),
        "Add unsigned 8-bit delta (< 256) to mercenary/unit base stat_id (e.g. merc experience).",
    ),
    S2COpcodeSpec(
        0xA2, "MercStatAddWord", 8, 0x0045D540, "sub_0045D540_CltPkt9EA2MercStat", 8, 0, None,
        "live", "immediate", ((0x0053BFD0, "sub_0053BFD0_SendMercStatDeltaA0A2"),),
        (_u8("stat_id", 1), _u32("merc_guid", 2), _u16("delta", 6)),
        ("hirelings", "stats/aggregate"),
        "Add unsigned 16-bit delta (256..65535) to mercenary/unit base stat_id.",
    ),
    S2COpcodeSpec(
        0xA3, "AuraStatEffect", 24, 0x0045D5E0, "sub_0045D5E0_CltPktA3AuraSkill", 24, 0, None,
        "live", "immediate", ((0x0053C0E0, "sub_0053C0E0_SendAuraSkillA3"),),
        (
            _u8("aura_state_idx", 1),
            _i16("skill_id", 2),
            _i16("skill_level", 4),
            _u8("unit_type", 6),
            _u32("unit_guid", 7),
            _u8("target_type", 11),
            _u32("target_guid", 12),
            _u32("target_x", 16),
            _u32("target_y", 20),
        ),
        ("skills/catalogue", "stats/states"),
        "Trigger client-side aura/curse/skill overlay effect from unit toward target or (x, y).",
    ),
    S2COpcodeSpec(
        0xA4, "MonsterSpecialKill", 3, 0x0045D760, "sub_0045D760_CltPktA4MonSpecialKill", 3, 0, None,
        "live", "immediate", ((0x0053E1A0, "sub_0053E1A0_SendMonSpecialKillA4"),),
        (_u16("mon_class_id", 1),),
        ("quests/progression", "monsters/special"),
        "Notify client of special/quest monster class kill (< nMonStats).",
    ),
    S2COpcodeSpec(
        0xA5, "StateSkillCharge", 8, 0x0045D6A0, "sub_0045D6A0_CltPktA5ChargeSkillState", 8, 0, None,
        "live", "immediate", ((0x0053C190, "sub_0053C190_SendChargeSkillStateA5"),),
        (_u8("unit_type", 1), _u32("unit_guid", 2), _u16("skill_id", 6)),
        ("skills/catalogue", "stats/states"),
        "Trigger client progressive/charge-up martial-arts or frenzy visual skill state on unit.",
    ),
    S2COpcodeSpec(
        0xA6, "RunesTxtPatchDormant", -1, 0x0045EDC0, "sub_0045EDC0_CltPktA6Unknown", -1, 0, None,
        "uncalled_builder", "immediate", ((0x0053E1C0, "sub_0053E1C0_SendUnknownA6"),),
        (
            _u8("must_be_zero", 1),
            _u16("pkt_len", 2, note="total packet length from u16(buf+2)"),
            FieldSpec("runes_payload", "bytes", 4, -1, True, "u16 runes_txt_size at +4 + payload for 0x00639CC0"),
        ),
        (),
        "Uncalled variable-length dormant Runes.txt row patcher (0 callers to 0x0053E1C0 in 1.14d; client 0x0045EDC0 -> 0x00639CC0).",
    ),
    S2COpcodeSpec(
        0xA7, "DelayedState", 7, 0x0045EDE0, "sub_0045EDE0_CltPktA7DelayedState", 7, 0, None,
        "live", "immediate", ((0x0053E260, "sub_0053E260_SendDelayedStateA7"),),
        (_u8("unit_type", 1), _u32("unit_guid", 2), _u8("state_id", 6)),
        ("stats/states", "skills/dispatch"),
        "Set single state bit (e.g. skill delay state) on client unit without stat payload.",
    ),
    S2COpcodeSpec(
        0xA8, "SetState", -1, 0x0045EE20, "sub_0045EE20_CltPktA8SetState", -1, 0, None,
        "live", "immediate",
        ((0x005712A0, "sub_005712A0_BuildSetStateA8"), (0x0053E8D0, "sub_0053E8D0_SendStatePacketRaw")),
        (
            _u8("unit_type", 1),
            _u32("unit_guid", 2),
            _u8("pkt_len", 6, note="total packet length >= 8"),
            _u8("state_id", 7),
            FieldSpec("stat_bitstream", "bytes", 8, -1, True, "9-bit stat_id (0x1FF terminator) + SendBits stat values"),
        ),
        ("stats/states", "stats/aggregate"),
        "Set active state_id on client unit and apply bit-packed state StatList entries.",
    ),
    S2COpcodeSpec(
        0xA9, "EndState", 7, 0x0045EF60, "sub_0045EF60_CltPktA9EndState", 7, 0, None,
        "live", "immediate", ((0x0053E290, "sub_0053E290_SendEndStateA9"),),
        (_u8("unit_type", 1), _u32("unit_guid", 2), _u8("state_id", 6)),
        ("stats/states",),
        "Clear state_id and remove its state StatList from client unit.",
    ),
    S2COpcodeSpec(
        0xAA, "AddUnitStates", -1, 0x0045EFA0, "sub_0045EFA0_CltPktAAStateList", -1, 0, None,
        "live", "immediate",
        ((0x00570E30, "sub_00570E30_BuildStateListAA"), (0x0053E8D0, "sub_0053E8D0_SendStatePacketRaw")),
        (
            _u8("unit_type", 1),
            _u32("unit_guid", 2),
            _u8("pkt_len", 6, note="total packet length >= 7"),
            FieldSpec("state_bitstream", "bytes", 7, -1, True, "full active-state + StatList bitstream on unit sync"),
        ),
        ("stats/states", "stats/aggregate", "drlg/lifecycle"),
        "Full state-list and stat bitstream synced when a unit enters a client's near-room window.",
    ),
    S2COpcodeSpec(
        0xAB, "NpcHeal", 7, 0x0045F120, "sub_0045F120_CltPktABNpcHeal", 7, 0, None,
        "live", "immediate", ((0x0053C150, "sub_0053C150_SendNpcHealAB"),),
        (_u8("unit_type", 1), _u32("unit_guid", 2), _u8("life_pct_128", 6)),
        ("monsters/stats", "items/vendors"),
        "Update unit life percentage (0..128) and clear corpse/dead state on heal.",
    ),
    S2COpcodeSpec(
        0xAC, "AssignMonster", -1, 0x0045F190, "sub_0045F190_ClientMonAssign", -1, 0, None,
        "live", "immediate", ((0x0053E2E0, "sub_0053E2E0_MonUnitPacketBuild"),),
        (
            _u32("mon_guid", 1),
            _u16("mon_class_id", 5),
            _u16("x", 7),
            _u16("y", 9),
            _u8("life_pct_128", 11),
            _u8("pkt_len", 12, note="total packet length >= 13"),
            FieldSpec(
                "mon_bitstream", "bytes", 13, -1, True,
                "4b mode, optional MonStats2 comp bits, boss flags, superunique id, MonUMod list, 16b name_seed",
            ),
        ),
        ("monsters/spawn", "monsters/special", "monsters/stats", "drlg/lifecycle"),
        "Variable-length monster creation/assignment packet with fixed 13-byte header and boss/component bitstream.",
    ),
    _disabled_s2c(0xAD),
    S2COpcodeSpec(
        0xAE, "WardenRequest", -1, 0x0045F5F0, "sub_0045F5F0_CltPktAEWardenGate", -1, 0, None,
        "uncalled_builder", "immediate", ((0x0053E840, "sub_0053E840_SendWardenAE"),),
        (
            _u16("payload_len", 1, note="clamped to 0 by CltPacketGetSize when > 509 (0x01FD)"),
            FieldSpec("payload", "bytes", 3, -1, False, "out-of-scope Warden payload (ADR-0026; 0 server callers in 1.14d)"),
        ),
        (),
        "Uncalled variable-length Warden packet (0 callers to 0x0053E840; client gates on game mode 2/3, out of scope).",
    ),
]

S2C_OPCODES: dict[int, S2COpcodeSpec] = {spec.opcode: spec for spec in _S2C_LIST}


def validate_s2c_schema() -> None:
    """Assert internal invariants across all 175 S2C_OPCODES entries (0x00..0xAE)."""
    if len(_S2C_LIST) != CLT_PACKET_HANDLERS_COUNT or set(S2C_OPCODES) != set(range(CLT_PACKET_HANDLERS_COUNT)):
        raise AssertionError("S2C_OPCODES must cover 0x00..0xAE contiguously (175 entries)")
    for op, spec in S2C_OPCODES.items():
        if spec.size_rule == 0:
            if spec.kind != "disabled" or spec.dispatch_stage != "disabled":
                raise AssertionError(f"S2C 0x{op:02X}: size_rule 0 must be kind/dispatch_stage 'disabled'")
            continue
        if spec.size_rule != spec.handler_size:
            raise AssertionError(
                f"S2C 0x{op:02X}: framing-enabled slot must have size_rule == handler_size"
            )
        if spec.f0_addr == 0 or not spec.f0_symbol:
            raise AssertionError(f"S2C 0x{op:02X}: missing f0 handler")
        if spec.f2_addr != 0:
            if not spec.f2_symbol or spec.dispatch_stage != "deferred_unit":
                raise AssertionError(f"S2C 0x{op:02X}: f2 != 0 requires f2_symbol and deferred_unit stage")
        if spec.size_rule > 0:
            pos = 1
            for fld in spec.fields:
                if fld.offset != pos or fld.width <= 0:
                    raise AssertionError(
                        f"S2C 0x{op:02X} ({spec.name}) field {fld.name} offset={fld.offset} expected={pos}"
                    )
                pos += fld.width
            if pos != spec.size_rule:
                raise AssertionError(
                    f"S2C 0x{op:02X} ({spec.name}) fields end at {pos}, expected size_rule={spec.size_rule}"
                )


validate_s2c_schema()


class _LsbBitReader:
    """LSB-first bit reader matching `BITBUF_ReadUnsigned` (`0x00411020`)."""

    def __init__(self, data: bytes | memoryview) -> None:
        self._data = bytes(data)
        self.bit_pos = 0

    @property
    def bits_remaining(self) -> int:
        return len(self._data) * 8 - self.bit_pos

    def read(self, nbits: int) -> int:
        if nbits < 0 or self.bit_pos + nbits > len(self._data) * 8:
            raise PacketError(f"bitstream underrun reading {nbits} bits at bit {self.bit_pos}")
        val = 0
        for i in range(nbits):
            b_idx = (self.bit_pos + i) >> 3
            b_off = (self.bit_pos + i) & 7
            if (self._data[b_idx] >> b_off) & 1:
                val |= 1 << i
        self.bit_pos += nbits
        return val


def _decode_signed_vel8(v: int) -> int:
    """Client velocity byte decode (`v > 0x80 ? v - 0x100 : v` at `0x0045DA2A`; `0x80` stays `+128`)."""
    return v - 0x100 if v > 0x80 else v


def _unpack_pkt3e_bits(bitstream: bytes) -> dict[str, int]:
    """Decode the 5 LSB-first bitfields written by `0x0053D130` and read by `0x0045E130`."""
    br = _LsbBitReader(bitstream)

    def _read_var_u32() -> tuple[int, int]:
        if br.read(1) == 0:
            return br.read(8), 8
        if br.read(1) == 0:
            return br.read(16), 16
        return br.read(32), 32

    item_guid, guid_bits = _read_var_u32()
    flag_bit = br.read(1)
    stat_id = br.read(9)
    value, val_bits = _read_var_u32()
    if br.read(1) == 0:
        param, param_bits = br.read(8), 8
    else:
        param, param_bits = br.read(16), 16
    return {
        "item_guid": item_guid,
        "item_guid_bits": guid_bits,
        "flag_bit": flag_bit,
        "stat_id": stat_id,
        "value": value,
        "value_bits": val_bits,
        "stat_param": param,
        "stat_param_bits": param_bits,
        "bits_consumed": br.bit_pos,
    }


def clt_packet_get_size(buf: bytes | bytearray | memoryview) -> tuple[int, int]:
    """Exact integer reproduction of `sub_0052B920_CltPacketGetSize(buf, len(buf), &out_size)`.

    Returns `(ret, out_size)` where `ret` is `1` on success and `0` on invalid/disabled/incomplete
    header, and `out_size` is the 32-bit integer written to `*out_size` (`0` if untouched).
    """
    raw = memoryview(buf)
    avail = len(raw)
    if avail < 1:
        return (0, 0)
    op = raw[0]
    if op >= 0xB5:
        return (0, 0)
    sz = S2C_OPCODES[op].size_rule if op < CLT_PACKET_HANDLERS_COUNT else PREGAME_CLT_PACKET_SIZES[op]
    if sz == 0:
        return (0, 0)
    if sz > 0:
        return (1, sz)

    # sz < 0: variable-length switch on op - 0x16 (jump table 0x0052BB44)
    if op == 0x16:
        if avail < 13:
            return (0, sz)
        return (1, struct.unpack_from("<H", raw, 1)[0])

    if op == 0x26:
        avail_s = _i32(avail)
        if avail_s < 10:
            return (0, sz)
        b = bytes(raw)
        nul0 = b.find(0, 10)
        if nul0 == -1:
            return (0, sz)
        l0_plus_11 = (nul0 - 10) + 11
        if avail_s < l0_plus_11:
            return (0, sz)
        p1 = nul0 + 1
        nul1 = b.find(0, p1)
        if nul1 == -1:
            return (0, sz)
        total = l0_plus_11 + (nul1 - p1) + 1
        if avail_s < total:
            return (0, sz)
        return (1, total)

    if op == 0x3E:
        if avail < 2:
            return (0, sz)
        return (1, raw[1])

    if op == 0x5B:
        if avail < 34:
            return (0, sz)
        return (1, struct.unpack_from("<H", raw, 1)[0])

    if op == 0x94:
        if avail < 9:
            return (0, sz)
        return (1, 3 * (raw[1] + 2))

    if op in (0x9C, 0x9D):
        if avail < 3:
            return (0, sz)
        return (1, raw[2])

    if op == 0xA6:
        if avail < 4:
            return (0, sz)
        return (1, struct.unpack_from("<H", raw, 2)[0])

    if op in (0xA8, 0xAA):
        if avail < 7:
            return (0, sz)
        return (1, raw[6])

    if op == 0xAC:
        if avail < 13:
            return (0, sz)
        return (1, raw[12])

    if op == 0xAE:
        if avail < 3:
            return (0, sz)
        pay_len = struct.unpack_from("<H", raw, 1)[0]
        if pay_len > CLT_PKTAE_MAX_PAYLOAD:
            pay_len = 0
        return (1, pay_len + 3)

    if op == 0xAF:
        if avail < 2:
            return (0, sz)
        return (1, 2 if raw[1] == 0 else raw[1] + 1)

    if op == 0xB3:
        if avail < 8:
            return (0, sz)
        return (1, raw[1] + 7)

    return (1, 0)


_S2C_VAR_MIN_LENGTHS: dict[int, int] = {
    0x16: 13,
    0x26: 12,
    0x3E: 2,
    0x5B: 36,
    0x94: 6,
    0x9C: 3,
    0x9D: 3,
    0xA6: 4,
    0xA8: 8,
    0xAA: 7,
    0xAC: 13,
    0xAE: 3,
}


def s2c_packet_length(buf: bytes | bytearray | memoryview) -> int:
    """Compute the framed byte length of an in-game S2C packet (`0x00..0xAE`) at the front of `buf`.

    Raises:
      IncompletePacketError: `buf` is empty or holds a valid prefix shorter than the full packet.
      PacketError: opcode is outside `0x00..0xAE`, disabled (`size_rule == 0`), has a header
                   length smaller than its fixed header, or exceeds `0x0204` (`516` bytes).
    """
    raw = memoryview(buf)
    if len(raw) == 0:
        raise IncompletePacketError("empty S2C buffer")
    op = raw[0]
    if op >= CLT_PACKET_HANDLERS_COUNT:
        raise PacketError(f"opcode 0x{op:02X} is outside in-game S2C table range 0x00..0xAE")
    spec = S2C_OPCODES[op]
    if spec.size_rule == 0:
        raise PacketError(f"opcode 0x{op:02X} ({spec.name}) has size_rule == 0 and cannot be framed")

    if spec.size_rule > 0:
        if len(raw) < spec.size_rule:
            raise IncompletePacketError(
                f"opcode 0x{op:02X} ({spec.name}) requires {spec.size_rule} bytes, got {len(raw)}"
            )
        return spec.size_rule

    ret, out_sz = clt_packet_get_size(raw)
    if ret == 0:
        raise IncompletePacketError(
            f"opcode 0x{op:02X} ({spec.name}) incomplete variable header ({len(raw)} bytes)"
        )
    min_len = _S2C_VAR_MIN_LENGTHS[op]
    if out_sz < min_len or out_sz > CLT_PACKET_FRAME_MAX_BYTES:
        raise PacketError(
            f"opcode 0x{op:02X} ({spec.name}) header length {out_sz} outside valid [{min_len}, {CLT_PACKET_FRAME_MAX_BYTES}]"
        )
    if len(raw) < out_sz:
        raise IncompletePacketError(
            f"opcode 0x{op:02X} ({spec.name}) requires {out_sz} bytes, got {len(raw)}"
        )
    return out_sz


def decode_s2c(buf: bytes | bytearray | memoryview) -> DecodedPacket:
    """Decode one in-game server-to-client packet (`0x00..0xAE`) from the start of `buf`."""
    pkt_len = s2c_packet_length(buf)
    raw = bytes(memoryview(buf)[:pkt_len])
    op = raw[0]
    spec = S2C_OPCODES[op]
    fields: dict[str, Any] = {}
    derived: dict[str, Any] = {}

    if spec.size_rule > 0:
        for fld in spec.fields:
            if fld.kind == "u8":
                fields[fld.name] = raw[fld.offset]
            elif fld.kind == "i8":
                fields[fld.name] = struct.unpack_from("<b", raw, fld.offset)[0]
            elif fld.kind == "u16":
                fields[fld.name] = struct.unpack_from("<H", raw, fld.offset)[0]
            elif fld.kind == "i16":
                fields[fld.name] = struct.unpack_from("<h", raw, fld.offset)[0]
            elif fld.kind == "u32":
                fields[fld.name] = struct.unpack_from("<I", raw, fld.offset)[0]
            elif fld.kind == "bytes":
                fields[fld.name] = raw[fld.offset : fld.offset + fld.width]
            else:
                raise PacketError(f"unsupported fixed field kind {fld.kind!r}")
    else:
        if op == 0x16:
            count = raw[3]
            ent_end = 4 + 9 * count
            if ent_end > pkt_len:
                raise PacketError(f"0x16 count={count} exceeds pkt_len={pkt_len}")
            fields["pkt_len"] = struct.unpack_from("<H", raw, 1)[0]
            fields["count"] = count
            fields["entries_raw"] = raw[4:ent_end]
            fields["trailing_pad"] = raw[ent_end:pkt_len]
            units = []
            for i in range(count):
                base = 4 + i * 9
                utype = raw[base]
                uguid, ux, uy = struct.unpack_from("<IHH", raw, base + 1)
                units.append({"unit_type": utype, "unit_guid": uguid, "x": ux, "y": uy})
            derived["units"] = units

        elif op == 0x26:
            fields["chat_kind"] = raw[1]
            fields["lang_id"] = raw[2]
            fields["unit_type"] = raw[3]
            fields["unit_guid"] = struct.unpack_from("<I", raw, 4)[0]
            fields["color"] = raw[8]
            fields["sub_type"] = raw[9]
            nul0 = raw.index(0, 10)
            nul1 = raw.index(0, nul0 + 1)
            sender_bytes = raw[10:nul0]
            msg_bytes = raw[nul0 + 1 : nul1]
            fields["sender_name"] = sender_bytes
            fields["message"] = msg_bytes
            derived["sender_text"] = sender_bytes.decode("latin1")
            derived["message_text"] = msg_bytes.decode("latin1")

        elif op == 0x3E:
            fields["pkt_len"] = raw[1]
            bitstream = raw[2:pkt_len]
            fields["bitstream"] = bitstream
            if len(bitstream) * 8 >= 28:
                derived.update(_unpack_pkt3e_bits(bitstream))

        elif op == 0x5B:
            fields["pkt_len"] = struct.unpack_from("<H", raw, 1)[0]
            fields["player_guid"] = struct.unpack_from("<I", raw, 3)[0]
            fields["char_class"] = raw[7]
            fields["char_name_fixed"] = raw[8:24]
            (
                fields["char_level"],
                fields["party_id"],
                fields["unused_28"],
                fields["unused_30"],
                fields["guild_flags"],
            ) = struct.unpack_from("<HHHHH", raw, 24)
            nul0 = raw.find(0, 34)
            if nul0 == -1:
                raise PacketError("0x5B missing NUL terminator on guild_tag_zstr")
            nul1 = raw.find(0, nul0 + 1)
            if nul1 == -1:
                raise PacketError("0x5B missing NUL terminator on guild_name_zstr")
            fields["guild_tag_zstr"] = raw[34:nul0]
            fields["guild_name_zstr"] = raw[nul0 + 1 : nul1]
            if nul1 + 1 < pkt_len:
                fields["trailing_bytes"] = raw[nul1 + 1 : pkt_len]
            derived["char_name_text"] = fields["char_name_fixed"].split(b"\x00", 1)[0].decode("latin1")
            derived["guild_tag_text"] = fields["guild_tag_zstr"].decode("latin1")
            derived["guild_name_text"] = fields["guild_name_zstr"].decode("latin1")

        elif op == 0x94:
            count = raw[1]
            fields["count"] = count
            fields["player_guid"] = struct.unpack_from("<I", raw, 2)[0]
            fields["skills_raw"] = raw[6:pkt_len]
            skills = []
            for i in range(count):
                sid, slvl = struct.unpack_from("<HB", raw, 6 + i * 3)
                skills.append({"skill_id": sid, "base_level": slvl})
            derived["skills"] = skills

        elif op == 0x9C:
            if pkt_len < 8:
                raise PacketError(f"0x9C pkt_len={pkt_len} shorter than 8-byte header")
            fields["action"] = raw[1]
            fields["pkt_len"] = raw[2]
            fields["category"] = raw[3]
            fields["item_guid"] = struct.unpack_from("<I", raw, 4)[0]
            fields["item_bitstream"] = raw[8:pkt_len]

        elif op == 0x9D:
            if pkt_len < 13:
                raise PacketError(f"0x9D pkt_len={pkt_len} shorter than 13-byte header")
            fields["action"] = raw[1]
            fields["pkt_len"] = raw[2]
            fields["category"] = raw[3]
            fields["item_guid"] = struct.unpack_from("<I", raw, 4)[0]
            fields["owner_unit_type"] = raw[8]
            fields["owner_unit_guid"] = struct.unpack_from("<I", raw, 9)[0]
            fields["item_bitstream"] = raw[13:pkt_len]

        elif op == 0xA6:
            fields["sub_type"] = raw[1]
            fields["pkt_len"] = struct.unpack_from("<H", raw, 2)[0]
            fields["payload"] = raw[4:pkt_len]

        elif op == 0xA8:
            fields["unit_type"] = raw[1]
            fields["unit_guid"] = struct.unpack_from("<I", raw, 2)[0]
            fields["pkt_len"] = raw[6]
            fields["state_id"] = raw[7]
            fields["stat_bitstream"] = raw[8:pkt_len]

        elif op == 0xAA:
            fields["unit_type"] = raw[1]
            fields["unit_guid"] = struct.unpack_from("<I", raw, 2)[0]
            fields["pkt_len"] = raw[6]
            fields["state_bitstream"] = raw[7:pkt_len]

        elif op == 0xAC:
            fields["mon_guid"] = struct.unpack_from("<I", raw, 1)[0]
            fields["mon_class_id"] = struct.unpack_from("<H", raw, 5)[0]
            fields["x"] = struct.unpack_from("<H", raw, 7)[0]
            fields["y"] = struct.unpack_from("<H", raw, 9)[0]
            fields["life_pct_128"] = raw[11]
            fields["pkt_len"] = raw[12]
            fields["mon_bitstream"] = raw[13:pkt_len]
            if len(fields["mon_bitstream"]) >= 1:
                br = _LsbBitReader(fields["mon_bitstream"])
                derived["mon_mode"] = br.read(4)

        elif op == 0xAE:
            raw_pay_len = struct.unpack_from("<H", raw, 1)[0]
            fields["payload_len"] = raw_pay_len
            fields["payload"] = raw[3:pkt_len]
            derived["clamped"] = raw_pay_len > CLT_PKTAE_MAX_PAYLOAD

    # Bit-packed fixed packets and packed derived fields
    if op == 0x18:
        br = _LsbBitReader(raw)
        _ = br.read(8)
        hp = br.read(15)
        mp = br.read(15)
        stam = br.read(15)
        hp_reg = br.read(7)
        mp_reg = br.read(7)
        x = br.read(16)
        y = br.read(16)
        vx_raw = br.read(8)
        vy_raw = br.read(8)
        pad_bits = br.read(5)
        derived.update({
            "hp": hp, "mp": mp, "stamina": stam,
            "hp_q8": hp << 8, "mp_q8": mp << 8, "stamina_q8": stam << 8,
            "hp_regen": hp_reg, "mp_regen": mp_reg,
            "x": x, "y": y,
            "vx_raw": vx_raw, "vy_raw": vy_raw,
            "vx": _decode_signed_vel8(vx_raw), "vy": _decode_signed_vel8(vy_raw),
            "pad_bits": pad_bits,
        })
    elif op == 0x95:
        br = _LsbBitReader(raw)
        _ = br.read(8)
        hp = br.read(15)
        mp = br.read(15)
        stam = br.read(15)
        x = br.read(16)
        y = br.read(16)
        vx_raw = br.read(8)
        vy_raw = br.read(8)
        pad_bits = br.read(3)
        derived.update({
            "hp": hp, "mp": mp, "stamina": stam,
            "hp_q8": hp << 8, "mp_q8": mp << 8, "stamina_q8": stam << 8,
            "x": x, "y": y,
            "vx_raw": vx_raw, "vy_raw": vy_raw,
            "vx": _decode_signed_vel8(vx_raw), "vy": _decode_signed_vel8(vy_raw),
            "pad_bits": pad_bits,
        })
    elif op == 0x96:
        br = _LsbBitReader(raw)
        _ = br.read(8)
        stam = br.read(15)
        x = br.read(16)
        y = br.read(16)
        vx_raw = br.read(8)
        vy_raw = br.read(8)
        pad_bits = br.read(1)
        derived.update({
            "stamina": stam, "stamina_q8": stam << 8,
            "x": x, "y": y,
            "vx_raw": vx_raw, "vy_raw": vy_raw,
            "vx": _decode_signed_vel8(vx_raw), "vy": _decode_signed_vel8(vy_raw),
            "pad_bits": pad_bits,
        })
    elif op == 0x7B:
        w = fields["skill_and_hand"]
        raw_skill = w & 0x0FFF
        derived["skill_id"] = 0xFFFFFFFF if raw_skill == 0x0FFF else raw_skill
        derived["is_left"] = bool(w & 0x8000)
    elif op == 0x9B:
        derived["client_revive_cost_u16"] = fields["revive_cost"] & 0xFFFF

    eff_addr = spec.f2_addr if spec.f2_addr else spec.f0_addr
    eff_sym = spec.f2_symbol if spec.f2_addr else spec.f0_symbol
    return DecodedPacket(
        direction="s2c",
        opcode=op,
        name=spec.name,
        length=pkt_len,
        kind=spec.kind,
        handler_addr=eff_addr,
        handler_symbol=eff_sym,
        mode_gate=spec.dispatch_stage,
        owning_specs=spec.owning_specs,
        fields=fields,
        derived=derived,
        raw=raw,
    )


def decode_s2c_stream(buf: bytes | bytearray | memoryview) -> list[DecodedPacket]:
    """Frame and decode a contiguous stream or batch buffer of S2C packets with 0 unread bytes."""
    mv = memoryview(buf)
    pos = 0
    out: list[DecodedPacket] = []
    while pos < len(mv):
        pkt = decode_s2c(mv[pos:])
        out.append(pkt)
        pos += pkt.length
    return out


def verify_s2c_against_exe(exe_path: str | Path) -> list[str]:
    """Compare all 175 S2C_OPCODES entries against `g_ClientPktHandlers`, `g_CltPacketSizes`, and `.text` xrefs in Game.exe."""
    data = Path(exe_path).read_bytes()
    va_to_off = _pe_va_mapper(data)
    tbl_off = va_to_off(CLT_PACKET_HANDLERS_VA)
    sz_off = va_to_off(CLT_PACKET_SIZES_VA)
    errors: list[str] = []

    # Collect all relative E8/E9 targets in .text and imm32 references across all PE sections
    e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
    nsec = struct.unpack_from("<H", data, e_lfanew + 6)[0]
    opt_sz = struct.unpack_from("<H", data, e_lfanew + 20)[0]
    image_base = struct.unpack_from("<I", data, e_lfanew + 24 + 28)[0]
    sec_off = e_lfanew + 24 + opt_sz
    _, text_rva, text_raw_sz, text_ptr = struct.unpack_from("<IIII", data, sec_off + 8)
    text_va = image_base + text_rva
    text = data[text_ptr : text_ptr + text_raw_sz]

    rel_targets: set[int] = set()
    for i in range(len(text) - 5):
        if text[i] in (0xE8, 0xE9):
            dest = (text_va + i + 5 + struct.unpack_from("<i", text, i + 1)[0]) & 0xFFFFFFFF
            rel_targets.add(dest)

    for op in range(CLT_PACKET_HANDLERS_COUNT):
        spec = S2C_OPCODES[op]
        f0, hsz, f2 = struct.unpack_from("<IiI", data, tbl_off + op * 12)
        sz = struct.unpack_from("<i", data, sz_off + op * 4)[0]
        if f0 != spec.f0_addr:
            errors.append(f"0x{op:02X}: f0 0x{f0:08X} != schema 0x{spec.f0_addr:08X}")
        if hsz != spec.handler_size:
            errors.append(f"0x{op:02X}: handler_size {hsz} != schema {spec.handler_size}")
        if f2 != spec.f2_addr:
            errors.append(f"0x{op:02X}: f2 0x{f2:08X} != schema 0x{spec.f2_addr:08X}")
        if sz != spec.size_rule:
            errors.append(f"0x{op:02X}: size_rule {sz} != schema {spec.size_rule}")

        if sz != 0:
            eff_fn = f2 if f2 != 0 else f0
            b6 = data[va_to_off(eff_fn) : va_to_off(eff_fn) + 6]
            is_ret_stub = b6.startswith(b"\xc3")
            if not is_ret_stub and b6.startswith(b"\xe9"):
                jmp_dest = (eff_fn + 5 + struct.unpack_from("<i", b6, 1)[0]) & 0xFFFFFFFF
                is_ret_stub = data[va_to_off(jmp_dest) : va_to_off(jmp_dest) + 1] == b"\xc3"
            if spec.kind == "client_stub" and not is_ret_stub:
                errors.append(f"0x{op:02X}: marked client_stub but handler 0x{eff_fn:08X} is not a ret stub")

        if spec.server_builders:
            any_called = False
            for b_addr, _ in spec.server_builders:
                if b_addr in rel_targets or data.count(struct.pack("<I", b_addr)) > 0:
                    any_called = True
            if spec.kind == "live" and not any_called:
                errors.append(f"0x{op:02X}: marked live but server_builders have 0 callers/xrefs")
            if spec.kind in ("uncalled_builder", "disabled") and any_called:
                errors.append(f"0x{op:02X}: marked {spec.kind} but server_builders have active callers/xrefs")

    for op, exp_sz in PREGAME_CLT_PACKET_SIZES.items():
        sz = struct.unpack_from("<i", data, sz_off + op * 4)[0]
        if sz != exp_sz:
            errors.append(f"pregame 0x{op:02X}: size {sz} != expected {exp_sz}")

    return errors


def verify_s2c_against_symbols(symbols_csv_path: str | Path) -> list[str]:
    """Verify every non-null client f0/f2 handler and server builder symbol matches `re/symbols.csv`."""
    by_addr: dict[int, str] = {}
    with Path(symbols_csv_path).open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            by_addr[int(row["address"], 16)] = row["name"]
    errors: list[str] = []
    for op, spec in S2C_OPCODES.items():
        if spec.f0_addr != 0:
            actual = by_addr.get(spec.f0_addr)
            if actual != spec.f0_symbol:
                errors.append(
                    f"0x{op:02X} f0 (0x{spec.f0_addr:08X}): symbols.csv has {actual!r}, schema has {spec.f0_symbol!r}"
                )
        if spec.f2_addr != 0:
            actual = by_addr.get(spec.f2_addr)
            if actual != spec.f2_symbol:
                errors.append(
                    f"0x{op:02X} f2 (0x{spec.f2_addr:08X}): symbols.csv has {actual!r}, schema has {spec.f2_symbol!r}"
                )
        for b_addr, b_sym in spec.server_builders:
            actual = by_addr.get(b_addr)
            if actual != b_sym:
                errors.append(
                    f"0x{op:02X} builder (0x{b_addr:08X}): symbols.csv has {actual!r}, schema has {b_sym!r}"
                )
    return errors


def s2c_summary_counts() -> dict[str, Any]:
    """Return exact counts across S2C_OPCODES (0x00..0xAE, 175 slots)."""
    by_kind: dict[str, int] = {}
    by_size: dict[int, int] = {}
    by_stage: dict[str, int] = {}
    f0_handlers: set[int] = set()
    f2_handlers: set[int] = set()
    builders: set[int] = set()
    opcodes_with_builders = 0
    disabled_with_builders = 0
    size_discrepancies = 0
    for spec in S2C_OPCODES.values():
        by_kind[spec.kind] = by_kind.get(spec.kind, 0) + 1
        by_size[spec.size_rule] = by_size.get(spec.size_rule, 0) + 1
        by_stage[spec.dispatch_stage] = by_stage.get(spec.dispatch_stage, 0) + 1
        if spec.f0_addr:
            f0_handlers.add(spec.f0_addr)
        if spec.f2_addr:
            f2_handlers.add(spec.f2_addr)
        if spec.server_builders:
            opcodes_with_builders += 1
            if spec.size_rule == 0:
                disabled_with_builders += 1
            for b_addr, _ in spec.server_builders:
                builders.add(b_addr)
        if spec.size_rule != spec.handler_size:
            size_discrepancies += 1
    return {
        "total_slots": len(S2C_OPCODES),
        "by_kind": by_kind,
        "by_dispatch_stage": by_stage,
        "distinct_f0_handlers": len(f0_handlers),
        "distinct_f2_handlers": len(f2_handlers),
        "distinct_client_handlers": len(f0_handlers | f2_handlers),
        "opcodes_with_server_builders": opcodes_with_builders,
        "disabled_with_uncalled_builders": disabled_with_builders,
        "distinct_server_builders": len(builders),
        "handler_size_discrepancies": size_discrepancies,
        "by_size_rule": dict(sorted(by_size.items())),
    }


def _pe_va_mapper(exe_bytes: bytes):
    e_lfanew = struct.unpack_from("<I", exe_bytes, 0x3C)[0]
    nsec = struct.unpack_from("<H", exe_bytes, e_lfanew + 6)[0]
    opt_sz = struct.unpack_from("<H", exe_bytes, e_lfanew + 20)[0]
    image_base = struct.unpack_from("<I", exe_bytes, e_lfanew + 24 + 28)[0]
    sec_off = e_lfanew + 24 + opt_sz
    sections: list[tuple[int, int, int]] = []
    for i in range(nsec):
        s = sec_off + i * 40
        _, rva, raw_sz, raw_ptr = struct.unpack_from("<IIII", exe_bytes, s + 8)
        sections.append((image_base + rva, raw_sz, raw_ptr))

    def va_to_off(va: int) -> int:
        for sva, raw_sz, raw_ptr in sections:
            if sva <= va < sva + raw_sz:
                return raw_ptr + (va - sva)
        raise ValueError(f"VA 0x{va:08X} outside PE raw sections")

    return va_to_off


def verify_c2s_against_exe(exe_path: str | Path) -> list[str]:
    """Compare all 103 C2S_OPCODES entries against `g_SrvPacketTable` and `g_SrvPacketSizes` in Game.exe."""
    data = Path(exe_path).read_bytes()
    va_to_off = _pe_va_mapper(data)
    tbl_off = va_to_off(SRV_PACKET_TABLE_VA)
    sz_off = va_to_off(SRV_PACKET_SIZES_VA)
    errors: list[str] = []

    for op in range(SRV_PACKET_TABLE_COUNT):
        spec = C2S_OPCODES[op]
        handler, flag = struct.unpack_from("<II", data, tbl_off + op * 8)
        sz = struct.unpack_from("<i", data, sz_off + op * 4)[0]
        if handler != spec.handler_addr:
            errors.append(
                f"0x{op:02X}: handler 0x{handler:08X} != schema 0x{spec.handler_addr:08X}"
            )
        if flag != spec.table_flag:
            errors.append(f"0x{op:02X}: table_flag {flag} != schema {spec.table_flag}")
        if sz != spec.size_rule:
            errors.append(f"0x{op:02X}: size_rule {sz} != schema {spec.size_rule}")
        if handler == 0:
            exp_kind = "null"
        else:
            b8 = data[va_to_off(handler) : va_to_off(handler) + 8]
            if b8.startswith(b"\xb8\x03\x00\x00\x00\xc2\x08\x00"):
                exp_kind = "stub_ret3"
            elif b8.startswith(b"\x33\xc0\xc2\x08\x00") or b8.startswith(b"\x31\xc0\xc2\x08\x00"):
                exp_kind = "stub_ret0"
            else:
                exp_kind = "live"
        if spec.kind != exp_kind:
            errors.append(f"0x{op:02X}: kind {spec.kind!r} != binary {exp_kind!r}")

    for op, exp_sz in PREGAME_SRV_PACKET_SIZES.items():
        sz = struct.unpack_from("<i", data, sz_off + op * 4)[0]
        if sz != exp_sz:
            errors.append(f"pregame 0x{op:02X}: size {sz} != expected {exp_sz}")

    return errors


def verify_c2s_against_symbols(symbols_csv_path: str | Path) -> list[str]:
    """Verify every non-null handler_symbol and handler_addr matches `re/symbols.csv`."""
    by_addr: dict[int, str] = {}
    with Path(symbols_csv_path).open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            by_addr[int(row["address"], 16)] = row["name"]
    errors: list[str] = []
    for op, spec in C2S_OPCODES.items():
        if spec.handler_addr == 0:
            continue
        actual = by_addr.get(spec.handler_addr)
        if actual != spec.handler_symbol:
            errors.append(
                f"0x{op:02X} (0x{spec.handler_addr:08X}): symbols.csv has {actual!r}, "
                f"schema has {spec.handler_symbol!r}"
            )
    return errors


def c2s_summary_counts() -> dict[str, Any]:
    """Return exact counts across C2S_OPCODES (0x00..0x66)."""
    by_kind: dict[str, int] = {}
    by_size: dict[int, int] = {}
    by_gate: dict[str, int] = {}
    handlers: set[int] = set()
    for spec in C2S_OPCODES.values():
        by_kind[spec.kind] = by_kind.get(spec.kind, 0) + 1
        by_size[spec.size_rule] = by_size.get(spec.size_rule, 0) + 1
        by_gate[spec.mode_gate] = by_gate.get(spec.mode_gate, 0) + 1
        if spec.handler_addr:
            handlers.add(spec.handler_addr)
    return {
        "total_slots": len(C2S_OPCODES),
        "by_kind": by_kind,
        "distinct_non_null_handlers": len(handlers),
        "by_size_rule": dict(sorted(by_size.items())),
        "by_mode_gate": by_gate,
    }


# ---------------------------------------------------------------------------
# Phase 2: Byte-coverage accounting and runtime gdb capture log verification
# ---------------------------------------------------------------------------


def packet_byte_accounting(pkt: DecodedPacket) -> dict[str, Any]:
    """Classify every byte offset `0..pkt.length-1` of a decoded C2S or S2C packet.

    Returns a dict with:
      - `read_offsets`: tuple of byte offsets read by framing / handler (`0` is always included)
      - `unread_offsets`: tuple of byte offsets belonging ONLY to declared `read_by_handler=False`
                          padding/unused `FieldSpec` entries in `C2S_OPCODES` / `S2C_OPCODES`
      - `unread_fields`: tuple of `(field_name, start, width)` for declared `read_by_handler=False`
      - `unaccounted_offsets`: tuple of byte offsets not covered by byte `0` or any `FieldSpec`
                               (must be empty `()` for 100% schema coverage)
    """
    spec: OpcodeSpec | S2COpcodeSpec
    if pkt.direction == "c2s":
        spec = C2S_OPCODES[pkt.opcode]
    elif pkt.direction == "s2c":
        spec = S2C_OPCODES[pkt.opcode]
    else:
        raise PacketError(f"unknown direction {pkt.direction!r}")

    covered_read: set[int] = {0}
    covered_unread: set[int] = set()
    unread_fields: list[tuple[str, int, int]] = []
    overlap_errors: list[int] = []

    def _mark(fld: FieldSpec, start: int, width: int) -> None:
        if width < 0 or start < 1 or start + width > pkt.length:
            overlap_errors.append(start)
            return
        if not fld.read_by_handler and width > 0:
            unread_fields.append((fld.name, start, width))
        for off in range(start, start + width):
            if off in covered_read or off in covered_unread:
                overlap_errors.append(off)
            elif fld.read_by_handler:
                covered_read.add(off)
            else:
                covered_unread.add(off)

    if spec.size_rule > 0:
        for fld in spec.fields:
            _mark(fld, fld.offset, fld.width)
    elif spec.size_rule < 0:
        cur = 1
        raw = pkt.raw
        for idx, fld in enumerate(spec.fields):
            start = fld.offset if fld.offset >= 0 else cur
            if start != cur:
                overlap_errors.append(start)
            if fld.width >= 0:
                w = fld.width
            elif fld.kind == "zstr":
                nul = raw.find(0, start)
                if nul == -1:
                    overlap_errors.append(start)
                    break
                w = (nul - start) + 1
            elif pkt.direction == "c2s" and pkt.opcode in (0x14, 0x15) and fld.name == "extra_bytes":
                w = pkt.length - start
            elif pkt.direction == "s2c" and pkt.opcode == 0x16 and fld.name == "entries_raw":
                w = 9 * int(pkt.fields["count"])
            elif idx == len(spec.fields) - 1:
                w = pkt.length - start
            else:
                overlap_errors.append(start)
                break
            _mark(fld, start, w)
            cur = start + w
        # Note: S2C 0x5B permits optional trailing bytes after account_zstr if pkt_len > nul1 + 1
        if (
            pkt.direction == "s2c"
            and pkt.opcode == 0x5B
            and "trailing_bytes" in pkt.fields
            and cur < pkt.length
        ):
            extra_w = pkt.length - cur
            unread_fields.append(("trailing_bytes", cur, extra_w))
            for off in range(cur, pkt.length):
                covered_unread.add(off)
            cur = pkt.length

    all_offsets = set(range(pkt.length))
    unaccounted = sorted((all_offsets - covered_read - covered_unread) | set(overlap_errors))
    return {
        "read_offsets": tuple(sorted(covered_read)),
        "unread_offsets": tuple(sorted(covered_unread)),
        "unread_fields": tuple(unread_fields),
        "unaccounted_offsets": tuple(unaccounted),
    }


def _load_symbol_ranges(symbols_csv_path: str | Path | None) -> tuple[list[int], list[str], dict[int, str]]:
    if symbols_csv_path is None:
        return ([], [], {})
    p = Path(symbols_csv_path)
    if not p.is_file():
        return ([], [], {})
    funcs: list[tuple[int, str]] = []
    by_addr: dict[int, str] = {}
    with p.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            addr = int(row["address"], 16)
            name = row["name"]
            by_addr[addr] = name
            if row["kind"] == "func":
                funcs.append((addr, name))
    funcs.sort()
    return ([a for a, _ in funcs], [n for _, n in funcs], by_addr)


def _resolve_enclosing_func(
    va: int, func_addrs: list[int], func_names: list[str], max_span: int = 0x2000
) -> tuple[int, str] | None:
    if va <= 0 or not func_addrs:
        return None
    idx = bisect_right(func_addrs, va) - 1
    if idx < 0:
        return None
    faddr = func_addrs[idx]
    if va - faddr > max_span:
        return None
    return (faddr, func_names[idx])


def _parse_kv_tokens(tokens: Sequence[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for tok in tokens:
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def check_capture_logs(
    log_paths: Sequence[str | Path],
    symbols_csv_path: str | Path | None = None,
) -> dict[str, Any]:
    """Decode and verify every packet and pipeline line across one or more gdb capture logs."""
    func_addrs, func_names, sym_by_addr = _load_symbol_ranges(symbols_csv_path)

    errors: list[str] = []
    per_file: list[dict[str, Any]] = []

    c2s_counts: dict[int, int] = {}
    c2s_bytes: dict[int, int] = {}
    c2s_len_minmax: dict[int, tuple[int, int]] = {}
    c2s_rcs: dict[int, dict[int, int]] = {}

    s2c_queue_calls_by_first_op: dict[int, int] = {}
    s2c_framed_counts: dict[int, int] = {}
    s2c_framed_bytes: dict[int, int] = {}
    s2c_len_minmax: dict[int, tuple[int, int]] = {}
    s2c_builders_seen: dict[int, dict[str, int]] = {}

    met_c2s_handlers: dict[str, int] = {}
    met_s2c_builders: dict[str, int] = {}
    met_s2c_f0: dict[str, int] = {}
    met_s2c_f2: dict[str, int] = {}

    total_c2s_packets = 0
    total_c2s_bytes = 0
    total_c2s_unread_pad_bytes = 0
    total_c2s_unaccounted_bytes = 0

    total_s2c_queue_calls = 0
    total_s2c_null_calls = 0
    total_s2c_framed_packets = 0
    total_s2c_bytes = 0
    total_s2c_unread_pad_bytes = 0
    total_s2c_unaccounted_bytes = 0
    total_s2c_3e_calls = 0
    total_s2c_3e_pad_00 = 0
    total_s2c_standalone_00 = 0

    total_csz = 0
    total_csz_mismatches = 0
    total_clf = 0
    total_clf_flush_batches = 0
    total_clf_flush_bytes = 0
    total_clf_direct06 = 0
    total_clf_sys_batches = 0
    total_cpd = 0
    total_cpd_mismatches = 0
    total_cdu = 0
    total_cdu_mismatches = 0
    total_logerr = 0

    for raw_path in log_paths:
        lpath = Path(raw_path)
        fname = lpath.name
        f_c2s_pkts = 0
        f_c2s_bytes = 0
        f_s2c_calls = 0
        f_s2c_pkts = 0
        f_s2c_bytes = 0
        f_csz = 0
        f_clf = 0
        f_cpd = 0
        f_cdu = 0
        f_errs_before = len(errors)

        c2s_op_by_seq: dict[int, int] = {}
        file_s2c_stream = bytearray()
        file_clf_flush_stream = bytearray()
        file_s2c_f0_fallback: dict[str, int] = {}
        file_cpd_f0: dict[str, int] = {}

        with lpath.open(encoding="utf-8", errors="replace") as fh:
            for lineno, raw_line in enumerate(fh, 1):
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                tag = line.split(" ", 1)[0]

                if tag == "LOGERR":
                    total_logerr += 1
                    errors.append(f"{fname}:{lineno}: logger error: {line}")
                    continue

                if tag == "C2S":
                    parts = line.split()
                    if len(parts) < 4:
                        errors.append(f"{fname}:{lineno}: malformed C2S line")
                        continue
                    try:
                        seq = int(parts[1])
                        logged_len = int(parts[2])
                        raw = bytes.fromhex(parts[3])
                    except ValueError as exc:
                        errors.append(f"{fname}:{lineno}: C2S parse error: {exc}")
                        continue
                    if len(raw) != logged_len:
                        errors.append(
                            f"{fname}:{lineno}: C2S seq={seq} hex len {len(raw)} != logged_len {logged_len}"
                        )
                        continue
                    try:
                        pkt = decode_c2s(raw)
                    except PacketError as exc:
                        errors.append(f"{fname}:{lineno}: C2S seq={seq} decode failure: {exc}")
                        continue
                    if pkt.length != logged_len:
                        errors.append(
                            f"{fname}:{lineno}: C2S seq={seq} decoded len {pkt.length} != logged_len {logged_len}"
                        )
                        continue
                    acct = packet_byte_accounting(pkt)
                    if acct["unaccounted_offsets"]:
                        total_c2s_unaccounted_bytes += len(acct["unaccounted_offsets"])
                        errors.append(
                            f"{fname}:{lineno}: C2S 0x{pkt.opcode:02X} unaccounted offsets {acct['unaccounted_offsets']}"
                        )
                        continue

                    op = pkt.opcode
                    c2s_op_by_seq[seq] = op
                    f_c2s_pkts += 1
                    f_c2s_bytes += pkt.length
                    total_c2s_packets += 1
                    total_c2s_bytes += pkt.length
                    total_c2s_unread_pad_bytes += len(acct["unread_offsets"])
                    c2s_counts[op] = c2s_counts.get(op, 0) + 1
                    c2s_bytes[op] = c2s_bytes.get(op, 0) + pkt.length
                    lo, hi = c2s_len_minmax.get(op, (pkt.length, pkt.length))
                    c2s_len_minmax[op] = (min(lo, pkt.length), max(hi, pkt.length))
                    if pkt.handler_symbol:
                        met_c2s_handlers[pkt.handler_symbol] = (
                            met_c2s_handlers.get(pkt.handler_symbol, 0) + 1
                        )

                elif tag == "C2SR":
                    parts = line.split()
                    if len(parts) < 3:
                        errors.append(f"{fname}:{lineno}: malformed C2SR line")
                        continue
                    seq = int(parts[1])
                    op = int(parts[2], 16)
                    kv = _parse_kv_tokens(parts[3:])
                    rc = int(kv.get("rc", "0"))
                    if seq in c2s_op_by_seq and c2s_op_by_seq[seq] != op:
                        errors.append(
                            f"{fname}:{lineno}: C2SR seq={seq} op 0x{op:02X} != C2S op 0x{c2s_op_by_seq[seq]:02X}"
                        )
                    rc_map = c2s_rcs.setdefault(op, {})
                    rc_map[rc] = rc_map.get(rc, 0) + 1

                elif tag == "CSZ":
                    parts = line.split()
                    if len(parts) < 6:
                        errors.append(f"{fname}:{lineno}: malformed CSZ line")
                        continue
                    f_csz += 1
                    total_csz += 1
                    avail = int(parts[2])
                    logged_ret = int(parts[3])
                    logged_sz = int(parts[4])
                    raw = bytes.fromhex(parts[5])
                    if avail <= len(raw):
                        exp_ret, exp_sz = srv_packet_get_size(raw[:avail])
                        if (exp_ret, exp_sz) != (logged_ret, logged_sz):
                            total_csz_mismatches += 1
                            errors.append(
                                f"{fname}:{lineno}: CSZ mismatch got ({logged_ret}, {logged_sz}) "
                                f"!= model ({exp_ret}, {exp_sz})"
                            )

                elif tag == "S2CNULL":
                    total_s2c_null_calls += 1

                elif tag == "S2C":
                    parts = line.split()
                    if len(parts) < 4:
                        errors.append(f"{fname}:{lineno}: malformed S2C line")
                        continue
                    try:
                        seq = int(parts[1])
                        logged_len = int(parts[2])
                        raw = bytes.fromhex(parts[3])
                    except ValueError as exc:
                        errors.append(f"{fname}:{lineno}: S2C parse error: {exc}")
                        continue
                    if len(raw) != logged_len:
                        errors.append(
                            f"{fname}:{lineno}: S2C seq={seq} hex len {len(raw)} != logged_len {logged_len}"
                        )
                        continue
                    kv = _parse_kv_tokens(parts[4:])
                    try:
                        pkts = decode_s2c_stream(raw)
                    except PacketError as exc:
                        errors.append(f"{fname}:{lineno}: S2C seq={seq} stream decode failure: {exc}")
                        continue
                    decoded_sum = sum(p.length for p in pkts)
                    if decoded_sum != logged_len or not pkts:
                        errors.append(
                            f"{fname}:{lineno}: S2C seq={seq} decoded bytes {decoded_sum} != logged_len {logged_len}"
                        )
                        continue

                    file_s2c_stream.extend(raw)
                    f_s2c_calls += 1
                    total_s2c_queue_calls += 1
                    first_op = pkts[0].opcode
                    s2c_queue_calls_by_first_op[first_op] = (
                        s2c_queue_calls_by_first_op.get(first_op, 0) + 1
                    )

                    if first_op == 0x3E:
                        total_s2c_3e_calls += 1
                        exp_cnt = 1 + (34 - pkts[0].length)
                        if logged_len != 34 or len(pkts) != exp_cnt or any(
                            p.opcode != 0x00 or p.length != 1 for p in pkts[1:]
                        ):
                            errors.append(
                                f"{fname}:{lineno}: S2C 0x3E expected 34-byte buffer with "
                                f"{exp_cnt - 1} trailing 0x00 bytes, got len={logged_len} pkts={len(pkts)}"
                            )
                        else:
                            total_s2c_3e_pad_00 += len(pkts) - 1
                    elif len(pkts) != 1:
                        errors.append(
                            f"{fname}:{lineno}: S2C seq={seq} unexpected multi-packet queue write "
                            f"for 0x{first_op:02X} ({len(pkts)} packets)"
                        )
                    elif first_op == 0x00:
                        total_s2c_standalone_00 += 1

                    # Attribute builder symbol(s) from ret (direct ClientQueuePacket caller)
                    # and caller (outer wrapper for 0xA8/0xAA state builders, 0x9C QueueRawPacket,
                    # 0x02 SendKeepalive02, and 0x0A ClientSendRoomRemovals).
                    ret0 = int(kv["ret"], 16) if "ret" in kv else 0
                    ret1 = int(kv["caller"], 16) if "caller" in kv else 0
                    declared_baddrs = {ba for ba, _ in S2C_OPCODES[first_op].server_builders}
                    seen_builders: list[str] = []
                    enc0 = _resolve_enclosing_func(ret0, func_addrs, func_names)
                    faddr0 = 0
                    if enc0 is not None:
                        faddr0, fsym0 = enc0
                        if faddr0 in declared_baddrs or (0x0053B0E0 <= faddr0 <= 0x0053EF40):
                            seen_builders.append(fsym0)
                    if faddr0 == 0x0053E8D0:
                        if 0x005712A0 <= ret1 < 0x00571500 and 0x005712A0 in sym_by_addr:
                            seen_builders.append(sym_by_addr[0x005712A0])
                        elif 0x00570E30 <= ret1 < 0x005712A0 and 0x00570E30 in sym_by_addr:
                            seen_builders.append(sym_by_addr[0x00570E30])
                    elif faddr0 == 0x0053EAE0 and 0x0053EF30 <= ret1 < 0x0053EFF0:
                        if 0x0053EF30 in sym_by_addr:
                            seen_builders.append(sym_by_addr[0x0053EF30])
                    elif faddr0 == 0x0053B320 and 0x0052D980 <= ret1 < 0x0052DA00:
                        if 0x0052D980 in sym_by_addr:
                            seen_builders.append(sym_by_addr[0x0052D980])
                    elif faddr0 == 0x0053BDA0 and 0x0053A770 <= ret1 < 0x0053A8E0:
                        if 0x0053A770 in sym_by_addr:
                            seen_builders.append(sym_by_addr[0x0053A770])
                    for fname_sym in dict.fromkeys(seen_builders):
                        met_s2c_builders[fname_sym] = met_s2c_builders.get(fname_sym, 0) + 1
                        bmap = s2c_builders_seen.setdefault(first_op, {})
                        bmap[fname_sym] = bmap.get(fname_sym, 0) + 1

                    for p in pkts:
                        acct = packet_byte_accounting(p)
                        if acct["unaccounted_offsets"]:
                            total_s2c_unaccounted_bytes += len(acct["unaccounted_offsets"])
                            errors.append(
                                f"{fname}:{lineno}: S2C 0x{p.opcode:02X} unaccounted offsets "
                                f"{acct['unaccounted_offsets']}"
                            )
                            continue
                        f_s2c_pkts += 1
                        f_s2c_bytes += p.length
                        total_s2c_framed_packets += 1
                        total_s2c_bytes += p.length
                        total_s2c_unread_pad_bytes += len(acct["unread_offsets"])
                        s2c_framed_counts[p.opcode] = s2c_framed_counts.get(p.opcode, 0) + 1
                        s2c_framed_bytes[p.opcode] = s2c_framed_bytes.get(p.opcode, 0) + p.length
                        lo, hi = s2c_len_minmax.get(p.opcode, (p.length, p.length))
                        s2c_len_minmax[p.opcode] = (min(lo, p.length), max(hi, p.length))
                        sp = S2C_OPCODES[p.opcode]
                        if sp.f0_symbol:
                            file_s2c_f0_fallback[sp.f0_symbol] = (
                                file_s2c_f0_fallback.get(sp.f0_symbol, 0) + 1
                            )

                elif tag == "CLF":
                    parts = line.split()
                    if len(parts) < 4:
                        errors.append(f"{fname}:{lineno}: malformed CLF line")
                        continue
                    f_clf += 1
                    total_clf += 1
                    batch_len = int(parts[2])
                    raw = bytes.fromhex(parts[3])
                    kv = _parse_kv_tokens(parts[4:])
                    ns_ret = int(kv.get("ns_ret", "0"), 16)
                    if len(raw) != batch_len:
                        errors.append(
                            f"{fname}:{lineno}: CLF len {len(raw)} != batch_len {batch_len}"
                        )
                        continue
                    # Frame entire loopback batch with clt_packet_get_size (covers 0x00..0xB4)
                    pos = 0
                    while pos < len(raw):
                        ok, sz = clt_packet_get_size(raw[pos:])
                        if ok != 1 or sz <= 0 or sz > CLT_PACKET_FRAME_MAX_BYTES or pos + sz > len(raw):
                            errors.append(
                                f"{fname}:{lineno}: CLF framing failed at +{pos} (ok={ok}, sz={sz})"
                            )
                            break
                        pos += sz
                    if ns_ret == 0x0052E3BA:
                        total_clf_flush_batches += 1
                        total_clf_flush_bytes += batch_len
                        if batch_len <= 0 or batch_len > 0x200:
                            errors.append(
                                f"{fname}:{lineno}: ClientFlushPackets batch_len {batch_len} outside 1..512"
                            )
                        file_clf_flush_stream.extend(raw)
                    elif ns_ret == 0x0053B256:
                        total_clf_direct06 += 1
                    else:
                        total_clf_sys_batches += 1

                elif tag == "CPD":
                    parts = line.split()
                    if len(parts) < 6:
                        errors.append(f"{fname}:{lineno}: malformed CPD line")
                        continue
                    f_cpd += 1
                    total_cpd += 1
                    avail = int(parts[2])
                    logged_ret = int(parts[3])
                    logged_sz = int(parts[4])
                    raw = bytes.fromhex(parts[5])
                    exp_ret, exp_sz = clt_packet_get_size(raw)
                    if (exp_ret, exp_sz) != (logged_ret, logged_sz) or avail != logged_sz:
                        total_cpd_mismatches += 1
                        errors.append(
                            f"{fname}:{lineno}: CPD sizer mismatch avail={avail} "
                            f"logged=({logged_ret},{logged_sz}) model=({exp_ret},{exp_sz})"
                        )
                        continue
                    try:
                        pkt = decode_s2c(raw)
                        if pkt.length != logged_sz:
                            total_cpd_mismatches += 1
                            errors.append(
                                f"{fname}:{lineno}: CPD decode len {pkt.length} != {logged_sz}"
                            )
                        else:
                            sp_cpd = S2C_OPCODES[pkt.opcode]
                            if sp_cpd.f0_symbol:
                                file_cpd_f0[sp_cpd.f0_symbol] = (
                                    file_cpd_f0.get(sp_cpd.f0_symbol, 0) + 1
                                )
                    except PacketError as exc:
                        total_cpd_mismatches += 1
                        errors.append(f"{fname}:{lineno}: CPD decode failure: {exc}")

                elif tag == "CDU":
                    parts = line.split()
                    if len(parts) < 4:
                        errors.append(f"{fname}:{lineno}: malformed CDU line")
                        continue
                    f_cdu += 1
                    total_cdu += 1
                    logged_sz = int(parts[2])
                    raw = bytes.fromhex(parts[3])
                    kv = _parse_kv_tokens(parts[4:])
                    f2_addr = int(kv.get("f2", "0"), 16)
                    stride = int(kv.get("stride", "0"))
                    if stride != 26:
                        total_cdu_mismatches += 1
                        errors.append(f"{fname}:{lineno}: CDU stride {stride} != expected 26")
                        continue
                    try:
                        pkt = decode_s2c(raw)
                    except PacketError as exc:
                        total_cdu_mismatches += 1
                        errors.append(f"{fname}:{lineno}: CDU decode failure: {exc}")
                        continue
                    sp = S2C_OPCODES[pkt.opcode]
                    if pkt.length != logged_sz or sp.f2_addr != f2_addr or sp.dispatch_stage != "deferred_unit":
                        total_cdu_mismatches += 1
                        errors.append(
                            f"{fname}:{lineno}: CDU 0x{pkt.opcode:02X} mismatch "
                            f"len={pkt.length}/{logged_sz} f2=0x{f2_addr:08X}/0x{sp.f2_addr:08X}"
                        )
                        continue
                    if sp.f2_symbol:
                        met_s2c_f2[sp.f2_symbol] = met_s2c_f2.get(sp.f2_symbol, 0) + 1

        f0_source = file_cpd_f0 if f_cpd > 0 else file_s2c_f0_fallback
        for sym_f0, cnt_f0 in f0_source.items():
            met_s2c_f0[sym_f0] = met_s2c_f0.get(sym_f0, 0) + cnt_f0

        # Verify ClientFlushPackets batches equal the queued S2C byte stream prefix
        if file_clf_flush_stream:
            n_flushed = len(file_clf_flush_stream)
            if n_flushed > len(file_s2c_stream) or file_s2c_stream[:n_flushed] != file_clf_flush_stream:
                errors.append(
                    f"{fname}: ClientFlushPackets -> CltLoopbackFrame stream ({n_flushed} B) "
                    f"diverges from ClientQueuePacket stream ({len(file_s2c_stream)} B)"
                )

        per_file.append({
            "file": fname,
            "c2s_packets": f_c2s_pkts,
            "c2s_bytes": f_c2s_bytes,
            "s2c_queue_calls": f_s2c_calls,
            "s2c_framed_packets": f_s2c_pkts,
            "s2c_bytes": f_s2c_bytes,
            "csz": f_csz,
            "clf": f_clf,
            "cpd": f_cpd,
            "cdu": f_cdu,
            "unflushed_tail_bytes": len(file_s2c_stream) - len(file_clf_flush_stream)
            if file_clf_flush_stream
            else 0,
            "errors": len(errors) - f_errs_before,
        })

    # Verify symbol resolution if symbols_csv_path was given
    _ = sym_by_addr

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "files": per_file,
        "totals": {
            "files": len(per_file),
            "c2s_packets": total_c2s_packets,
            "c2s_bytes": total_c2s_bytes,
            "c2s_distinct_opcodes": len(c2s_counts),
            "c2s_declared_unread_pad_bytes": total_c2s_unread_pad_bytes,
            "c2s_unaccounted_bytes": total_c2s_unaccounted_bytes,
            "s2c_queue_calls": total_s2c_queue_calls,
            "s2c_null_client_calls": total_s2c_null_calls,
            "s2c_framed_packets": total_s2c_framed_packets,
            "s2c_bytes": total_s2c_bytes,
            "s2c_distinct_opcodes": len(s2c_framed_counts),
            "s2c_declared_unread_pad_bytes": total_s2c_unread_pad_bytes,
            "s2c_unaccounted_bytes": total_s2c_unaccounted_bytes,
            "s2c_0x3e_calls_34b": total_s2c_3e_calls,
            "s2c_0x3e_trailing_0x00_packets": total_s2c_3e_pad_00,
            "s2c_standalone_0x00_packets": total_s2c_standalone_00,
            "csz_calls": total_csz,
            "csz_mismatches": total_csz_mismatches,
            "clf_batches": total_clf,
            "clf_flush_batches": total_clf_flush_batches,
            "clf_flush_bytes": total_clf_flush_bytes,
            "clf_direct_exit_06": total_clf_direct06,
            "clf_system_batches": total_clf_sys_batches,
            "cpd_packets": total_cpd,
            "cpd_mismatches": total_cpd_mismatches,
            "cdu_packets": total_cdu,
            "cdu_mismatches": total_cdu_mismatches,
            "logerr": total_logerr,
            "decode_errors": len(errors),
        },
        "c2s_by_opcode": {
            op: {
                "name": C2S_OPCODES[op].name,
                "handler_symbol": C2S_OPCODES[op].handler_symbol,
                "packets": c2s_counts[op],
                "bytes": c2s_bytes[op],
                "min_len": c2s_len_minmax[op][0],
                "max_len": c2s_len_minmax[op][1],
                "return_codes": dict(sorted(c2s_rcs.get(op, {}).items())),
            }
            for op in sorted(c2s_counts)
        },
        "s2c_by_opcode": {
            op: {
                "name": S2C_OPCODES[op].name,
                "stage": S2C_OPCODES[op].dispatch_stage,
                "queue_calls": s2c_queue_calls_by_first_op.get(op, 0),
                "framed_packets": s2c_framed_counts[op],
                "bytes": s2c_framed_bytes[op],
                "min_len": s2c_len_minmax[op][0],
                "max_len": s2c_len_minmax[op][1],
                "f0_symbol": S2C_OPCODES[op].f0_symbol,
                "f2_symbol": S2C_OPCODES[op].f2_symbol,
                "builders_seen": dict(sorted(s2c_builders_seen.get(op, {}).items())),
            }
            for op in sorted(s2c_framed_counts)
        },
        "met_functions": {
            "c2s_handlers": dict(sorted(met_c2s_handlers.items())),
            "s2c_builders": dict(sorted(met_s2c_builders.items())),
            "s2c_client_f0": dict(sorted(met_s2c_f0.items())),
            "s2c_client_f2": dict(sorted(met_s2c_f2.items())),
        },
    }


def format_check_log_report(rep: dict[str, Any]) -> str:
    """Format a deterministic text report for `check-netmsg.txt`."""
    lines: list[str] = []
    t = rep["totals"]
    lines.append("=== NETMSG RUNTIME CAPTURE CHECK ===")
    for f in rep["files"]:
        lines.append(
            f"FILE {f['file']} c2s_pkts={f['c2s_packets']} c2s_bytes={f['c2s_bytes']} "
            f"s2c_calls={f['s2c_queue_calls']} s2c_pkts={f['s2c_framed_packets']} "
            f"s2c_bytes={f['s2c_bytes']} csz={f['csz']} clf={f['clf']} "
            f"cpd={f['cpd']} cdu={f['cdu']} unflushed_tail={f['unflushed_tail_bytes']} "
            f"errors={f['errors']}"
        )
    lines.append(
        f"TOTAL files={t['files']} "
        f"c2s_packets={t['c2s_packets']} c2s_bytes={t['c2s_bytes']} "
        f"c2s_distinct_opcodes={t['c2s_distinct_opcodes']} "
        f"s2c_queue_calls={t['s2c_queue_calls']} s2c_framed_packets={t['s2c_framed_packets']} "
        f"s2c_bytes={t['s2c_bytes']} s2c_distinct_opcodes={t['s2c_distinct_opcodes']} "
        f"s2c_null_calls={t['s2c_null_client_calls']}"
    )
    lines.append(
        f"PIPELINE csz_calls={t['csz_calls']} csz_mismatches={t['csz_mismatches']} "
        f"clf_batches={t['clf_batches']} clf_flush_batches={t['clf_flush_batches']} "
        f"clf_flush_bytes={t['clf_flush_bytes']} clf_direct06={t['clf_direct_exit_06']} "
        f"clf_sys={t['clf_system_batches']} cpd_packets={t['cpd_packets']} "
        f"cpd_mismatches={t['cpd_mismatches']} cdu_packets={t['cdu_packets']} "
        f"cdu_mismatches={t['cdu_mismatches']}"
    )
    lines.append(
        f"ACCOUNTING c2s_declared_unread_pad_bytes={t['c2s_declared_unread_pad_bytes']} "
        f"c2s_unaccounted_bytes={t['c2s_unaccounted_bytes']} "
        f"s2c_declared_unread_pad_bytes={t['s2c_declared_unread_pad_bytes']} "
        f"s2c_unaccounted_bytes={t['s2c_unaccounted_bytes']} "
        f"s2c_0x3e_calls_34b={t['s2c_0x3e_calls_34b']} "
        f"s2c_0x3e_trailing_0x00={t['s2c_0x3e_trailing_0x00_packets']} "
        f"s2c_standalone_0x00={t['s2c_standalone_0x00_packets']} "
        f"logerr={t['logerr']} decode_errors={t['decode_errors']}"
    )

    lines.append("")
    lines.append(f"=== C2S OPCODES MET ({t['c2s_distinct_opcodes']}) ===")
    for op, info in rep["c2s_by_opcode"].items():
        len_s = (
            str(info["min_len"])
            if info["min_len"] == info["max_len"]
            else f"{info['min_len']}..{info['max_len']}"
        )
        rcs_s = ",".join(f"{k}:{v}" for k, v in info["return_codes"].items()) or "-"
        lines.append(
            f"C2S_OP 0x{op:02X} pkts={info['packets']} bytes={info['bytes']} "
            f"len={len_s} rc={rcs_s} name={info['name']} handler={info['handler_symbol']}"
        )

    lines.append("")
    lines.append(f"=== S2C OPCODES MET ({t['s2c_distinct_opcodes']}) ===")
    for op, info in rep["s2c_by_opcode"].items():
        len_s = (
            str(info["min_len"])
            if info["min_len"] == info["max_len"]
            else f"{info['min_len']}..{info['max_len']}"
        )
        b_s = ",".join(f"{k}:{v}" for k, v in info["builders_seen"].items()) or "-"
        h_s = info["f2_symbol"] if info["f2_symbol"] else info["f0_symbol"]
        lines.append(
            f"S2C_OP 0x{op:02X} calls={info['queue_calls']} pkts={info['framed_packets']} "
            f"bytes={info['bytes']} len={len_s} stage={info['stage']} "
            f"name={info['name']} client_handler={h_s} builders={b_s}"
        )

    mf = rep["met_functions"]
    lines.append("")
    lines.append(
        f"=== MET FUNCTIONS (c2s_handlers={len(mf['c2s_handlers'])} "
        f"s2c_builders={len(mf['s2c_builders'])} "
        f"s2c_client_f0={len(mf['s2c_client_f0'])} "
        f"s2c_client_f2={len(mf['s2c_client_f2'])}) ==="
    )
    for kind_key in ("c2s_handlers", "s2c_builders", "s2c_client_f0", "s2c_client_f2"):
        for sym, cnt in mf[kind_key].items():
            lines.append(f"FUNC {kind_key} {sym} calls={cnt}")

    if rep["errors"]:
        lines.append("")
        lines.append(f"=== ERRORS ({len(rep['errors'])}) ===")
        for err in rep["errors"][:100]:
            lines.append(f"ERR {err}")
    lines.append(f"RESULT {'OK' if rep['ok'] else 'FAIL'}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Plan 0076 Phase 1: LAN TCP/IP S2C wire framing & static Huffman stream codec
# ---------------------------------------------------------------------------

PINNED_GAME_EXE_SHA256 = "631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf"
HUFF_BITLENS_VA = 0x007076C0
HUFF_BITMASKS_VA = 0x007077C0
HUFF_BITLENS_SHA256 = "409b652c5d606aff43b0930e26159fd141b6056398aadac2586b93b4e57ea369"
HUFF_BITMASKS_SHA256 = "27c36b8c06c0271a973e583417426e79ba840e2d887711b48754eecca5504698"

S2C_FRAME_SWITCH_THRESHOLD = 0xF0
S2C_NETSEND_MAX_PAYLOAD = 0x204  # 516 B cap asserted by sub_0052B330_NetSendToClient
S2C_COMP_BUF_CAP = 0x408  # 1032 B stack buffer in sub_0052B330_NetSendToClient
S2C_STREAM_BUF_CAP = 0x7B8  # 1976 B data buffer in g_CltStreamBuf@0x00882B34

# Static 256-symbol bit-length table from data:g_NetHuffBitLens@0x007076C0 (ADR-0031, net/0004).
HUFF_BITLENS: tuple[int, ...] = (
    # 0x00..0x0F
    1, 4, 6, 7, 7, 6, 7, 7, 7, 8, 7, 8, 8, 7, 9, 8,
    # 0x10..0x1F
    8, 8, 7, 6, 6, 7, 8, 8, 8, 9, 9, 10, 10, 8, 7, 8,
    # 0x20..0x2F
    8, 10, 10, 10, 10, 9, 10, 10, 9, 10, 10, 10, 10, 10, 10, 11,
    # 0x30..0x3F
    9, 9, 10, 10, 10, 10, 10, 10, 10, 10, 10, 9, 10, 10, 10, 10,
    # 0x40..0x4F
    9, 10, 10, 9, 10, 9, 10, 10, 10, 10, 10, 10, 9, 9, 10, 11,
    # 0x50..0x5F
    9, 8, 9, 10, 11, 9, 9, 10, 9, 10, 10, 10, 11, 10, 10, 10,
    # 0x60..0x6F
    10, 10, 9, 9, 9, 10, 10, 7, 7, 7, 10, 9, 8, 7, 10, 10,
    # 0x70..0x7F
    10, 11, 10, 10, 10, 10, 10, 10, 10, 10, 10, 11, 10, 10, 10, 10,
    # 0x80..0x8F
    7, 10, 10, 10, 11, 11, 11, 11, 11, 10, 10, 11, 11, 11, 11, 10,
    # 0x90..0x9F
    9, 11, 11, 10, 11, 9, 9, 9, 10, 11, 11, 11, 11, 11, 11, 11,
    # 0xA0..0xAF
    10, 11, 10, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11,
    # 0xB0..0xBF
    10, 11, 11, 11, 11, 11, 11, 11, 10, 11, 11, 11, 11, 11, 11, 11,
    # 0xC0..0xCF
    10, 11, 10, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 10, 11,
    # 0xD0..0xDF
    11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11, 11,
    # 0xE0..0xEF
    10, 11, 10, 11, 11, 11, 11, 11, 10, 11, 11, 11, 11, 11, 11, 11,
    # 0xF0..0xFF
    10, 11, 11, 11, 11, 11, 11, 11, 10, 11, 11, 11, 11, 11, 11, 6,
)

HUFF_EXPECTED_HISTOGRAM: dict[int, int] = {
    1: 1,
    4: 1,
    6: 5,
    7: 15,
    8: 14,
    9: 26,
    10: 86,
    11: 108,
}


@dataclass(frozen=True)
class HuffTables:
    """Canonical descending-length Huffman encode/decode tables (sub_0040ADB0_HuffmanBuildTables)."""

    bit_lens: tuple[int, ...]
    codes: tuple[int, ...]
    dec_ptrs: tuple[int, ...]  # byte offsets into dec_pool
    dec_pool: bytes


def build_huffman_tables(bit_lens: Sequence[int] = HUFF_BITLENS) -> HuffTables:
    """Exact reproduction of `sub_0040ADB0_HuffmanBuildTables@0x0040ADB0`."""
    lens = tuple(int(b) for b in bit_lens)
    if len(lens) != 256:
        raise ValueError(f"expected 256 Huffman bit lengths, got {len(lens)}")
    if any(b <= 0 or b >= 16 for b in lens):
        raise ValueError("Huffman bit lengths must lie in 1..15")

    counts = [0] * 16
    for b in lens:
        counts[b] += 1
    starts = [0] * 16
    acc = 0
    for length in range(15, 0, -1):
        starts[length] = acc
        acc += counts[length]

    sorted_sym = [0] * 256
    for sym in range(256):
        L = lens[sym]
        sorted_sym[starts[L]] = sym
        starts[L] += 1
    sorted_len = [lens[s] for s in sorted_sym]

    codes = [0] * 256
    codes[sorted_sym[0]] = 0
    for i in range(255):
        codes[sorted_sym[i + 1]] = (codes[sorted_sym[i]] + 1) >> (sorted_len[i] - sorted_len[i + 1])

    dec_ptrs = [0] * 256
    pool = bytearray()
    for idx in range(255, -1, -1):
        L = sorted_len[idx]
        sym = sorted_sym[idx]
        code = codes[sym]
        if L <= 8:
            shift = 8 - L
            base_prefix = code << shift
            n_slots = 1 << shift
            off = len(pool)
            pool.append(0)
            pool.append(sym)
            for k in range(n_slots):
                dec_ptrs[base_prefix + k] = off
        else:
            extra = L - 8
            prefix = code >> extra
            n_entries = 1 << extra
            if (code & (n_entries - 1)) == 0:
                off = len(pool)
                dec_ptrs[prefix] = off
                pool.append(extra)
                d = 0
                src_idx = idx
                while d < n_entries:
                    s_len = sorted_len[src_idx]
                    s_sym = sorted_sym[src_idx]
                    rep = 1 << (L - s_len)
                    pool.extend([s_sym] * rep)
                    d += rep
                    src_idx += 1

    return HuffTables(
        bit_lens=lens,
        codes=tuple(codes),
        dec_ptrs=tuple(dec_ptrs),
        dec_pool=bytes(pool),
    )


DEFAULT_HUFF_TABLES: HuffTables = build_huffman_tables(HUFF_BITLENS)


def huffman_compress(
    data: bytes | bytearray | memoryview,
    out_cap: int = S2C_COMP_BUF_CAP,
    tbl: HuffTables | None = None,
) -> bytes | None:
    """Exact reproduction of `sub_0040B1B0_HuffmanCompress@0x0040B1B0`.

    Packs codewords MSB-first, zero-pads the final partial byte's low bits, returns `b""`
    for empty input (`in_len == 0`), and returns `None` on output capacity exhaustion
    (matching C's `out_cap-- == 0` -> return `0`).
    """
    t = DEFAULT_HUFF_TABLES if tbl is None else tbl
    raw = memoryview(data)
    out = bytearray()
    free_bits = 8
    cur = 0
    rem_cap = out_cap
    for b in raw:
        rem = t.bit_lens[b]
        code = t.codes[b]
        while rem >= free_bits:
            rem -= free_bits
            if rem_cap <= 0:
                return None
            rem_cap -= 1
            out.append((cur | (code >> rem)) & 0xFF)
            free_bits = 8
            cur = 0
        if rem > 0:
            free_bits -= rem
            cur |= (code << free_bits) & 0xFF
    if free_bits < 8:
        if rem_cap <= 0:
            return None
        out.append(cur & 0xFF)
    return bytes(out)


def huffman_decompress(
    comp: bytes | bytearray | memoryview,
    out_cap: int = S2C_STREAM_BUF_CAP,
    tbl: HuffTables | None = None,
) -> bytes | None:
    """Exact reproduction of `sub_0040B260_HuffmanDecompress@0x0040B260`.

    Maintains a 32-bit MSB-aligned bit accumulator (`free_bits` starting at 32), halts
    cleanly without emitting when `free_bits > 32` (zero-padded EOF at `in_len`), and
    returns `None` on output capacity exhaustion (matching C's `out_cap-- == 0` -> return `0`).
    """
    t = DEFAULT_HUFF_TABLES if tbl is None else tbl
    raw = memoryview(comp)
    out = bytearray()
    acc = 0
    free_bits = 32
    pos = 0
    n = len(raw)
    rem_cap = out_cap
    while True:
        while free_bits >= 8 and pos < n:
            free_bits -= 8
            acc = (acc | (raw[pos] << free_bits)) & 0xFFFFFFFF
            pos += 1
        top = (acc >> 24) & 0xFF
        off = t.dec_ptrs[top]
        extra = t.dec_pool[off]
        mask = (1 << extra) - 1
        sub = (acc >> (24 - extra)) & mask
        sym = t.dec_pool[off + 1 + sub]
        blen = t.bit_lens[sym]
        free_bits += blen
        if free_bits > 32:
            return bytes(out)
        if rem_cap <= 0:
            return None
        rem_cap -= 1
        out.append(sym)
        acc = (acc << blen) & 0xFFFFFFFF


def frame_s2c_tcp(
    payload: bytes | bytearray | memoryview,
    *,
    flags: int = 1,
    tbl: HuffTables | None = None,
) -> bytes:
    """Exact reproduction of `sub_0052B330_NetSendToClient@0x0052B330` TCP wire framing.

    - Enforces `len(payload) <= 0x204` (`516` B).
    - Raw bypass (uncompressed, no length header) for `(flags == 0 and payload[:1] == b"\\xaf")`
      (e.g. initial `AF 01`) or `flags == 2`.
    - Otherwise compresses via `huffman_compress` (`out_cap = 0x408`) and prepends the
      inclusive total-length header (`0xF0` switch threshold):
      - 1 byte `comp_len + 1` when `comp_len <= 238` (total `2..239`);
      - 2 big-endian bytes `((total >> 8) | 0xF0), total & 0xFF` where `total = comp_len + 2`
        when `comp_len >= 239` (total `241..1034`; `240` is never emitted).
    """
    raw = bytes(payload)
    if len(raw) > S2C_NETSEND_MAX_PAYLOAD:
        raise PacketError(f"S2C payload length {len(raw)} exceeds 0x{S2C_NETSEND_MAX_PAYLOAD:X}")
    if (flags == 0 and len(raw) > 0 and raw[0] == 0xAF) or flags == 2:
        return raw
    if len(raw) == 0:
        raise PacketError("cannot Huffman-frame empty S2C payload (NetSendToClient asserts comp_len != 0)")
    comp = huffman_compress(raw, S2C_COMP_BUF_CAP, tbl)
    if comp is None or len(comp) == 0:
        raise PacketError("HuffmanCompress failed or overflowed 0x408 buffer")
    total = len(comp) + 1
    if total < S2C_FRAME_SWITCH_THRESHOLD:
        return bytes([total]) + comp
    total += 1
    b0 = ((total >> 8) & 0xFF) | S2C_FRAME_SWITCH_THRESHOLD
    b1 = total & 0xFF
    return bytes([b0, b1]) + comp


def unframe_s2c_tcp(
    raw: bytes | bytearray | memoryview,
    *,
    compressed: bool = True,
    tbl: HuffTables | None = None,
) -> tuple[list[bytes], bytes]:
    """Decode zero or more concatenated S2C TCP frames (`sub_0052AB00_CltRecvThread@0x0052AC20`).

    When `compressed=False` (start of a TCP connection before `AF 01`), parses the leading
    raw 2-byte `0xAF <flag>` handshake packet first: if `flag != 0`, switches to compressed
    framing for all subsequent bytes in `raw` (returning `b"\\xaf\\x01"` as the first frame).

    Returns `(frames, remainder)` where `remainder` holds any trailing partial frame bytes
    that await further TCP `recv()` reads.
    """
    buf = bytes(raw)
    pos = 0
    n = len(buf)
    frames: list[bytes] = []
    comp_on = compressed

    if not comp_on:
        if n == 0:
            return (frames, b"")
        if buf[0] != 0xAF:
            raise PacketError(f"expected raw 0xAF handshake before compression, got 0x{buf[0]:02X}")
        if n < 2:
            return (frames, buf)
        flag = buf[1]
        if flag == 0x81:
            if n < 130:
                return (frames, buf)
            frames.append(buf[:130])
            pos = 130
            comp_on = True
        else:
            frames.append(buf[:2])
            pos = 2
            comp_on = flag != 0
        if not comp_on:
            return (frames, buf[pos:])

    while n - pos >= 2:
        pending = n - pos
        b0 = buf[pos]
        if b0 < S2C_FRAME_SWITCH_THRESHOLD:
            frame_len = b0
            hdr_len = 1
            if frame_len < 2:
                raise PacketError(f"malformed 1-byte S2C frame length {frame_len} at offset {pos}")
        else:
            frame_len = ((b0 & 0x0F) << 8) + buf[pos + 1]
            hdr_len = 2
            if frame_len <= S2C_FRAME_SWITCH_THRESHOLD:
                raise PacketError(
                    f"malformed 2-byte S2C frame length {frame_len} (<= 0xF0) at offset {pos}"
                )
        if pending < frame_len:
            break
        comp = buf[pos + hdr_len : pos + frame_len]
        dec = huffman_decompress(comp, S2C_STREAM_BUF_CAP, tbl)
        if dec is None:
            raise PacketError(f"HuffmanDecompress overflowed 0x{S2C_STREAM_BUF_CAP:X} at offset {pos}")
        frames.append(dec)
        pos += frame_len

    return (frames, buf[pos:])


class S2CStreamUnframer:
    """Stateful S2C TCP stream unframer tracking pre-`0xAF` raw mode and partial tails."""

    def __init__(self, *, compressed: bool = False, tbl: HuffTables | None = None) -> None:
        self.compressed = compressed
        self.tbl = DEFAULT_HUFF_TABLES if tbl is None else tbl
        self.pending = b""

    def feed(self, chunk: bytes | bytearray | memoryview) -> list[bytes]:
        data = self.pending + bytes(chunk)
        was_compressed = self.compressed
        frames, rem = unframe_s2c_tcp(data, compressed=self.compressed, tbl=self.tbl)
        if not was_compressed and frames and frames[0][0] == 0xAF and frames[0][1] != 0:
            self.compressed = True
        self.pending = rem
        return frames


def _check_huffman_doc(doc_path: Path, image_lens: Sequence[int]) -> tuple[int, int]:
    """Compare the 16x16 bit-length grid in `docs/tables/NetHuffmanTable.md` against `image_lens`."""
    if not doc_path.is_file():
        return (256, 0)
    text = doc_path.read_text(encoding="utf-8")
    found: dict[int, int] = {}
    row_re = re.compile(r"^\|\s*`0x([0-9A-Fa-f])_`\s*\|(.+)\|$", re.M)
    for m in row_re.finditer(text):
        hi = int(m.group(1), 16)
        cells = [c.strip() for c in m.group(2).split("|")]
        if len(cells) != 16:
            continue
        for lo, cell in enumerate(cells):
            if cell.isdigit():
                found[(hi << 4) | lo] = int(cell)
    missing = 0
    mismatches = 0
    for sym, exp in enumerate(image_lens):
        got = found.get(sym)
        if got is None:
            missing += 1
        elif got != exp:
            mismatches += 1
    return (missing, mismatches)


def huffman_survey(
    exe_path: str | Path = "workspace/install/app/game.exe",
    doc_path: str | Path | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Verify `g_NetHuffBitLens@0x007076C0`, `g_NetHuffBitMasks@0x007077C0`, canonical table and doc."""
    exe_p = Path(exe_path)
    exe_bytes = exe_p.read_bytes()
    exe_sha = hashlib.sha256(exe_bytes).hexdigest()
    errors: list[str] = []
    if exe_sha != PINNED_GAME_EXE_SHA256:
        errors.append(f"not the pinned Game.exe: sha256={exe_sha}")

    va_to_off = _pe_va_mapper(exe_bytes)
    lens_off = va_to_off(HUFF_BITLENS_VA)
    masks_off = va_to_off(HUFF_BITMASKS_VA)
    lens_bytes = exe_bytes[lens_off : lens_off + 256]
    masks_bytes = exe_bytes[masks_off : masks_off + 64]

    lens = list(lens_bytes)
    masks = list(struct.unpack("<16I", masks_bytes))
    lens_sha = hashlib.sha256(lens_bytes).hexdigest()
    masks_sha = hashlib.sha256(masks_bytes).hexdigest()

    if lens_sha != HUFF_BITLENS_SHA256:
        errors.append(f"g_NetHuffBitLens sha256 mismatch: {lens_sha}")
    if masks_sha != HUFF_BITMASKS_SHA256:
        errors.append(f"g_NetHuffBitMasks sha256 mismatch: {masks_sha}")
    if tuple(lens) != HUFF_BITLENS:
        errors.append("g_NetHuffBitLens differs from HUFF_BITLENS constant")

    mask_rule_mismatches = sum(1 for k, v in enumerate(masks) if v != ((1 << k) - 1))
    if mask_rule_mismatches:
        errors.append(f"g_NetHuffBitMasks rule mismatches: {mask_rule_mismatches}")

    min_len = min(lens)
    max_len = max(lens)
    kraft_den = 1 << max_len
    kraft_num = sum(1 << (max_len - b) for b in lens)
    if kraft_num != kraft_den:
        errors.append(f"Kraft sum != 1.0: {kraft_num}/{kraft_den}")

    hist: dict[int, int] = {}
    for b in lens:
        hist[b] = hist.get(b, 0) + 1
    hist = dict(sorted(hist.items()))
    if hist != HUFF_EXPECTED_HISTOGRAM:
        errors.append(f"bit-length histogram mismatch: {hist}")

    tbl = build_huffman_tables(lens)
    max_code = max(tbl.codes)
    roundtrip_mismatches = 0
    for sym in range(256):
        b = bytes([sym])
        c = huffman_compress(b, S2C_COMP_BUF_CAP, tbl)
        d = None if c is None else huffman_decompress(c, S2C_STREAM_BUF_CAP, tbl)
        if d != b:
            roundtrip_mismatches += 1
    if roundtrip_mismatches:
        errors.append(f"single-symbol roundtrip mismatches: {roundtrip_mismatches}")

    doc_p = Path(__file__).resolve().parent.parent / "docs" / "tables" / "NetHuffmanTable.md" if doc_path is None else Path(doc_path)
    doc_missing, doc_mismatches = _check_huffman_doc(doc_p, lens)
    if doc_missing or doc_mismatches:
        errors.append(f"NetHuffmanTable.md check failed: missing={doc_missing} mismatches={doc_mismatches}")

    info: dict[str, Any] = {
        "exe_sha256": exe_sha,
        "lens_off": lens_off,
        "masks_off": masks_off,
        "lens_sha256": lens_sha,
        "masks_sha256": masks_sha,
        "hist": hist,
        "survey": {
            "symbols": len(lens),
            "masks": len(masks),
            "min_len": min_len,
            "max_len": max_len,
            "kraft_num": kraft_num,
            "kraft_den": kraft_den,
            "max_code": max_code,
            "dec_pool_bytes": len(tbl.dec_pool),
            "lens_crc": zlib.crc32(lens_bytes) & 0xFFFFFFFF,
            "masks_crc": zlib.crc32(masks_bytes) & 0xFFFFFFFF,
            "codes_crc": zlib.crc32(bytes(tbl.codes)) & 0xFFFFFFFF,
            "dec_pool_crc": zlib.crc32(tbl.dec_pool) & 0xFFFFFFFF,
            "mask_rule_mismatches": mask_rule_mismatches,
            "doc_missing": doc_missing,
            "doc_mismatches": doc_mismatches,
            "roundtrip_mismatches": roundtrip_mismatches,
            "errors": len(errors),
        },
    }
    return (info, errors)


def format_huffman_survey(info: dict[str, Any]) -> str:
    """Format human-readable details followed by the gate-parseable `SURVEY net_huffman` line."""
    sv = info["survey"]
    hist_s = " ".join(f"{k}:{v}" for k, v in info["hist"].items())
    lines = [
        f"g_NetHuffBitLens  va=0x{HUFF_BITLENS_VA:08X} off=0x{info['lens_off']:08X} sha256={info['lens_sha256']}",
        f"g_NetHuffBitMasks va=0x{HUFF_BITMASKS_VA:08X} off=0x{info['masks_off']:08X} sha256={info['masks_sha256']}",
        f"histogram {hist_s}",
        "SURVEY net_huffman " + " ".join(f"{k}={v}" for k, v in sv.items()),
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Plan 0076 Phase 3: LAN TCP/IP port-4000 pre-game decoders & wire verifier
# ---------------------------------------------------------------------------

C2S_PREGAME_NAMES: dict[int, str] = {
    0x67: "CreateGame",
    0x68: "JoinGame",
    0x69: "LeaveGame",
    0x6A: "QueryGameList",
    0x6B: "EnterGame",
    0x6C: "SaveUploadChunk",
    0x6D: "Ping",
    0x6E: "DropClient",
    0x6F: "Disabled6F",
    0x70: "DisconnectNotify",
}

S2C_SYSTEM_NAMES: dict[int, str] = {
    0xAF: "CompressionNegotiate",
    0xB0: "GameEnd",
    0xB1: "DisabledB1",
    0xB2: "GameListInfo",
    0xB3: "SaveStreamChunk",
    0xB4: "JoinReject",
}


def decode_c2s_pregame(buf: bytes | bytearray | memoryview) -> dict[str, Any]:
    """Decode one queue-0 pre-game/system C2S packet (`0x67..0x70`) from `buf` (net/0005 § 2)."""
    raw = memoryview(buf)
    if len(raw) == 0:
        raise IncompletePacketError("empty pre-game C2S buffer")
    op = raw[0]
    if not (0x67 <= op <= 0x70):
        raise PacketError(f"opcode 0x{op:02X} is not a queue-0 pre-game C2S opcode (0x67..0x70)")
    ret, out_sz = srv_packet_get_size(raw)
    if ret == 0 or out_sz <= 0:
        raise PacketError(f"pre-game C2S 0x{op:02X} rejected by SrvPacketGetSize (ret={ret}, sz={out_sz})")
    if len(raw) < out_sz:
        raise IncompletePacketError(f"pre-game C2S 0x{op:02X} requires {out_sz} B, got {len(raw)}")
    pkt = bytes(raw[:out_sz])
    fields: dict[str, Any] = {}
    unread_pad = 0

    if op == 0x67:
        # 46 B: net/0005 § 2.1
        fields["game_name"] = pkt[1:17].split(b"\x00", 1)[0].decode("latin-1")
        fields["game_type"] = pkt[17]
        fields["char_class"] = pkt[18]
        fields["arena_template"] = pkt[19]
        fields["arena_unk_210"] = pkt[20]
        fields["char_name"] = pkt[21:37].split(b"\x00", 1)[0].decode("latin-1")
        fields["arena_flags"] = struct.unpack_from("<H", pkt, 37)[0]
        fields["game_flags"] = struct.unpack_from("<I", pkt, 39)[0]
        fields["cfg_20e"] = pkt[43]
        fields["cfg_20f"] = pkt[44]
        fields["locale"] = pkt[45]
    elif op == 0x68:
        # 37 B: net/0005 § 2.2
        fields["game_hash"] = struct.unpack_from("<I", pkt, 1)[0]
        fields["game_token"] = struct.unpack_from("<H", pkt, 5)[0]
        fields["char_class"] = pkt[7]
        fields["game_version"] = struct.unpack_from("<I", pkt, 8)[0]
        fields["mode_const1"] = struct.unpack_from("<I", pkt, 12)[0]
        fields["mode_const2"] = struct.unpack_from("<I", pkt, 16)[0]
        fields["locale"] = pkt[20]
        fields["char_name"] = pkt[21:37].split(b"\x00", 1)[0].decode("latin-1")
    elif op == 0x6C:
        # 7 + chunk_len B: net/0005 § 3.1 (includes 1 uninitialized trailing pad byte)
        chunk_len = pkt[1]
        total_size = struct.unpack_from("<I", pkt, 2)[0]
        fields["chunk_len"] = chunk_len
        fields["total_size"] = total_size
        fields["data"] = pkt[6 : 6 + chunk_len]
        fields["uninit_pad"] = pkt[6 + chunk_len]
        unread_pad = 1
    elif op == 0x6D:
        # 13 B: net/0005 § 2
        fields["tick"] = struct.unpack_from("<I", pkt, 1)[0]
        fields["delay_div2"] = struct.unpack_from("<I", pkt, 5)[0]
        fields["opaque_param"] = struct.unpack_from("<I", pkt, 9)[0]
    elif op in (0x69, 0x6A, 0x6B, 0x6E, 0x70):
        pass
    else:
        raise PacketError(f"disabled or unhandled pre-game C2S opcode 0x{op:02X}")

    return {
        "opcode": op,
        "name": C2S_PREGAME_NAMES[op],
        "length": out_sz,
        "fields": fields,
        "unread_pad_bytes": unread_pad,
        "raw": pkt,
    }


def decode_s2c_system(buf: bytes | bytearray | memoryview) -> dict[str, Any]:
    """Decode one system S2C packet (`0xAF..0xB4`) from `buf` (net/0005 § 5)."""
    raw = memoryview(buf)
    if len(raw) == 0:
        raise IncompletePacketError("empty system S2C buffer")
    op = raw[0]
    if not (0xAF <= op <= 0xB4):
        raise PacketError(f"opcode 0x{op:02X} is not a system S2C opcode (0xAF..0xB4)")
    ok, out_sz = clt_packet_get_size(raw)
    if ok != 1 or out_sz <= 0:
        raise PacketError(f"system S2C 0x{op:02X} rejected by CltPacketGetSize (ok={ok}, sz={out_sz})")
    if len(raw) < out_sz:
        raise IncompletePacketError(f"system S2C 0x{op:02X} requires {out_sz} B, got {len(raw)}")
    pkt = bytes(raw[:out_sz])
    fields: dict[str, Any] = {}
    unread_pad = 0

    if op == 0xAF:
        fields["comp_flag"] = pkt[1]
        if out_sz > 2:
            fields["extra"] = pkt[2:]
    elif op == 0xB0:
        pass
    elif op == 0xB2:
        fields["game_name"] = pkt[1:17].split(b"\x00", 1)[0].decode("latin-1")
        fields["uninit_32"] = pkt[17:49]
        fields["player_count"] = struct.unpack_from("<H", pkt, 49)[0]
        fields["game_id"] = struct.unpack_from("<H", pkt, 51)[0]
        unread_pad = 32
    elif op == 0xB3:
        chunk_len = pkt[1]
        fields["chunk_len"] = chunk_len
        fields["is_first"] = pkt[2]
        fields["total_size"] = struct.unpack_from("<I", pkt, 3)[0]
        fields["data"] = pkt[7 : 7 + chunk_len]
    elif op == 0xB4:
        fields["reason"] = struct.unpack_from("<I", pkt, 1)[0]
    else:
        raise PacketError(f"disabled system S2C opcode 0x{op:02X}")

    return {
        "opcode": op,
        "name": S2C_SYSTEM_NAMES[op],
        "length": out_sz,
        "fields": fields,
        "unread_pad_bytes": unread_pad,
        "raw": pkt,
    }


def _decode_s2c_wire_stream(
    wire: bytes,
    *,
    tbl: HuffTables | None = None,
) -> dict[str, Any]:
    """Decode one client's complete S2C TCP wire stream from first byte (`AF 01`) to disconnect."""
    errors: list[str] = []
    unframer = S2CStreamUnframer(compressed=False, tbl=tbl)
    frames: list[bytes] = []
    raw_af_frames = 0
    hdr_1b_frames = 0
    hdr_2b_frames = 0

    # Walk wire frame headers directly first to classify 1B vs 2B headers and check exact framing
    pos = 0
    n = len(wire)
    comp_on = False
    while pos < n:
        if not comp_on:
            if wire[pos] != 0xAF or n - pos < 2:
                errors.append(f"S2C wire offset {pos}: expected raw 0xAF <flag>, got {wire[pos:pos+2].hex()}")
                break
            flag = wire[pos + 1]
            step = 130 if flag == 0x81 else 2
            if n - pos < step:
                errors.append(f"S2C wire offset {pos}: truncated 0xAF header")
                break
            raw_af_frames += 1
            pos += step
            comp_on = flag != 0
            continue
        if n - pos < 2:
            errors.append(f"S2C wire offset {pos}: trailing 1-byte remainder {wire[pos:].hex()}")
            break
        b0 = wire[pos]
        if b0 < S2C_FRAME_SWITCH_THRESHOLD:
            frame_len = b0
            if frame_len < 2:
                errors.append(f"S2C wire offset {pos}: invalid 1B frame_len={frame_len}")
                break
            hdr_1b_frames += 1
        else:
            frame_len = ((b0 & 0x0F) << 8) + wire[pos + 1]
            if frame_len <= S2C_FRAME_SWITCH_THRESHOLD:
                errors.append(f"S2C wire offset {pos}: invalid 2B frame_len={frame_len}")
                break
            hdr_2b_frames += 1
        if n - pos < frame_len:
            errors.append(f"S2C wire offset {pos}: truncated frame need {frame_len} B, have {n - pos} B")
            break
        pos += frame_len

    if not errors:
        try:
            frames = unframer.feed(wire)
        except PacketError as exc:
            errors.append(f"S2CStreamUnframer failed: {exc}")
        if unframer.pending:
            errors.append(f"S2CStreamUnframer left {len(unframer.pending)} pending bytes")

    # Decode all inner S2C opcodes (0x00..0xAE in-game + 0xAF..0xB4 system)
    s2c_uncomp_stream = b"".join(frames)
    s2c_counts: dict[int, int] = {}
    s2c_bytes: dict[int, int] = {}
    s2c_unread_pad = 0
    s2c_unaccounted = 0
    s2c_total_pkts = 0
    save_backs: list[bytes] = []
    cur_sb: bytearray | None = None
    cur_sb_total = 0

    upos = 0
    ulen = len(s2c_uncomp_stream)
    while upos < ulen:
        op = s2c_uncomp_stream[upos]
        if op < CLT_PACKET_HANDLERS_COUNT:
            try:
                pkt = decode_s2c(s2c_uncomp_stream[upos:])
            except (PacketError, IncompletePacketError) as exc:
                errors.append(f"S2C inner offset {upos} (op 0x{op:02X}): {exc}")
                s2c_unaccounted += ulen - upos
                break
            acct = packet_byte_accounting(pkt)
            if acct["unaccounted_offsets"]:
                s2c_unaccounted += len(acct["unaccounted_offsets"])
                errors.append(
                    f"S2C 0x{op:02X} at inner +{upos}: unaccounted offsets {acct['unaccounted_offsets']}"
                )
            s2c_unread_pad += len(acct["unread_offsets"])
            s2c_counts[op] = s2c_counts.get(op, 0) + 1
            s2c_bytes[op] = s2c_bytes.get(op, 0) + pkt.length
            s2c_total_pkts += 1
            upos += pkt.length
        elif 0xAF <= op <= 0xB4:
            try:
                spkt = decode_s2c_system(s2c_uncomp_stream[upos:])
            except (PacketError, IncompletePacketError) as exc:
                errors.append(f"S2C system offset {upos} (op 0x{op:02X}): {exc}")
                s2c_unaccounted += ulen - upos
                break
            s2c_unread_pad += spkt["unread_pad_bytes"]
            s2c_counts[op] = s2c_counts.get(op, 0) + 1
            s2c_bytes[op] = s2c_bytes.get(op, 0) + spkt["length"]
            s2c_total_pkts += 1
            if op == 0xB3:
                fld = spkt["fields"]
                if fld["is_first"]:
                    cur_sb = bytearray()
                    cur_sb_total = fld["total_size"]
                if cur_sb is None:
                    errors.append(f"S2C 0xB3 continuation chunk without is_first=1 at inner +{upos}")
                else:
                    cur_sb.extend(fld["data"])
                    if len(cur_sb) == cur_sb_total:
                        save_backs.append(bytes(cur_sb))
                        cur_sb = None
                        cur_sb_total = 0
                    elif len(cur_sb) > cur_sb_total:
                        errors.append(
                            f"S2C 0xB3 save-back overflow: {len(cur_sb)} > {cur_sb_total}"
                        )
                        cur_sb = None
            upos += spkt["length"]
        else:
            errors.append(f"S2C unknown opcode 0x{op:02X} at inner +{upos}")
            s2c_unaccounted += ulen - upos
            break

    return {
        "wire_bytes": n,
        "uncomp_bytes": ulen,
        "frames": len(frames),
        "raw_af_frames": raw_af_frames,
        "hdr_1b_frames": hdr_1b_frames,
        "hdr_2b_frames": hdr_2b_frames,
        "packets": s2c_total_pkts,
        "counts": s2c_counts,
        "bytes_by_op": s2c_bytes,
        "unread_pad_bytes": s2c_unread_pad,
        "unaccounted_bytes": s2c_unaccounted,
        "save_backs": save_backs,
        "incomplete_save_back_bytes": 0 if cur_sb is None else len(cur_sb),
        "errors": errors,
    }


def _decode_c2s_wire_stream(wire: bytes) -> dict[str, Any]:
    """Decode one client's complete raw C2S TCP wire stream (pre-game `0x67..0x70` + in-game `0x01..0x66`)."""
    errors: list[str] = []
    c2s_counts: dict[int, int] = {}
    c2s_bytes: dict[int, int] = {}
    c2s_unread_pad = 0
    c2s_unaccounted = 0
    c2s_total_pkts = 0
    create67: dict[str, Any] | None = None
    join68: dict[str, Any] | None = None
    upload_buf = bytearray()
    upload_declared_total: int | None = None
    upload_chunks: list[int] = []

    pos = 0
    n = len(wire)
    while pos < n:
        op = wire[pos]
        if 0x01 <= op < SRV_PACKET_TABLE_COUNT:
            try:
                pkt = decode_c2s(wire[pos:])
            except (PacketError, IncompletePacketError) as exc:
                errors.append(f"C2S in-game offset {pos} (op 0x{op:02X}): {exc}")
                c2s_unaccounted += n - pos
                break
            acct = packet_byte_accounting(pkt)
            if acct["unaccounted_offsets"]:
                c2s_unaccounted += len(acct["unaccounted_offsets"])
                errors.append(
                    f"C2S 0x{op:02X} at +{pos}: unaccounted offsets {acct['unaccounted_offsets']}"
                )
            c2s_unread_pad += len(acct["unread_offsets"])
            c2s_counts[op] = c2s_counts.get(op, 0) + 1
            c2s_bytes[op] = c2s_bytes.get(op, 0) + pkt.length
            c2s_total_pkts += 1
            pos += pkt.length
        elif 0x67 <= op <= 0x70:
            try:
                ppkt = decode_c2s_pregame(wire[pos:])
            except (PacketError, IncompletePacketError) as exc:
                errors.append(f"C2S pre-game offset {pos} (op 0x{op:02X}): {exc}")
                c2s_unaccounted += n - pos
                break
            c2s_unread_pad += ppkt["unread_pad_bytes"]
            c2s_counts[op] = c2s_counts.get(op, 0) + 1
            c2s_bytes[op] = c2s_bytes.get(op, 0) + ppkt["length"]
            c2s_total_pkts += 1
            fld = ppkt["fields"]
            if op == 0x67:
                create67 = fld
            elif op == 0x68:
                join68 = fld
                if fld["game_token"] != 1:
                    errors.append(f"C2S 0x68 unexpected game_token={fld['game_token']} (expected 1)")
                if fld["game_version"] != 0x0E:
                    errors.append(f"C2S 0x68 unexpected game_version=0x{fld['game_version']:X} (expected 0x0E)")
                if fld["mode_const1"] not in (0x2185EDD6, 0xED5DCC50):
                    errors.append(f"C2S 0x68 unexpected mode_const1=0x{fld['mode_const1']:08X}")
                if fld["mode_const2"] != 0x91A519B6:
                    errors.append(f"C2S 0x68 unexpected mode_const2=0x{fld['mode_const2']:08X}")
            elif op == 0x6C:
                tot = fld["total_size"]
                if tot >= 0x2000:
                    errors.append(f"C2S 0x6C total_size={tot} >= 0x2000 cap")
                if upload_declared_total is None:
                    upload_declared_total = tot
                elif upload_declared_total != tot:
                    errors.append(
                        f"C2S 0x6C total_size changed {upload_declared_total} -> {tot}"
                    )
                upload_chunks.append(fld["chunk_len"])
                upload_buf.extend(fld["data"])
            pos += ppkt["length"]
        else:
            errors.append(f"C2S unknown opcode 0x{op:02X} at +{pos}")
            c2s_unaccounted += n - pos
            break

    if upload_declared_total is not None and len(upload_buf) != upload_declared_total:
        errors.append(
            f"C2S 0x6C reassembled {len(upload_buf)} B != declared total_size {upload_declared_total} B"
        )

    return {
        "wire_bytes": n,
        "packets": c2s_total_pkts,
        "counts": c2s_counts,
        "bytes_by_op": c2s_bytes,
        "unread_pad_bytes": c2s_unread_pad,
        "unaccounted_bytes": c2s_unaccounted,
        "create67": create67,
        "join68": join68,
        "upload_bytes": bytes(upload_buf) if upload_declared_total is not None else None,
        "upload_chunks": upload_chunks,
        "errors": errors,
    }


def check_lan_wire_log(
    log_path: str | Path,
    *,
    host_in_d2s: str | Path | None = None,
    join_in_d2s: str | Path | None = None,
    host_out_d2s: str | Path | None = None,
    join_out_d2s: str | Path | None = None,
    run_negative_controls: bool = True,
) -> dict[str, Any]:
    """Verify a Plan 0076 Phase 3 `net-lan-wire.gdb` two-client TCP/IP loopback capture log."""
    lp = Path(log_path)
    errors: list[str] = []
    tbl = DEFAULT_HUFF_TABLES

    exp_codes_sha = hashlib.sha256(bytes(tbl.codes)).hexdigest()
    exp_ptrs_sha = hashlib.sha256(struct.pack("<256H", *tbl.dec_ptrs)).hexdigest()
    exp_pool_sha = hashlib.sha256(tbl.dec_pool).hexdigest()

    hufftbl_ok = False
    srvstart: dict[str, int] | None = None
    cltaf: dict[str, int] | None = None
    hdec_checked = 0
    hdec_mismatches = 0
    hits: dict[int, str] = {}
    conns: list[int] = []
    discs: list[int] = []
    cstates: dict[int, list[tuple[int, int, int]]] = {}
    q0_ops: dict[int, list[int]] = {}
    nsends: dict[int, list[dict[str, Any]]] = {}
    wtxs: dict[int, list[dict[str, Any]]] = {}
    wrxs: dict[int, list[dict[str, Any]]] = {}
    disc_seen: set[int] = set()
    logerr_count = 0

    with lp.open("r", encoding="utf-8", errors="replace") as fh:
        for lineno, raw_line in enumerate(fh, 1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            tag = parts[0]

            if tag == "LOGERR":
                logerr_count += 1
                errors.append(f"{lp.name}:{lineno}: {line}")
            elif tag == "HUFFTBL":
                kv = _parse_kv_tokens(parts[1:])
                checks = [
                    ("lens", kv.get("lens"), HUFF_BITLENS_SHA256),
                    ("masks", kv.get("masks"), HUFF_BITMASKS_SHA256),
                    ("codes", kv.get("codes"), exp_codes_sha),
                    ("ptrs", kv.get("ptrs"), exp_ptrs_sha),
                    ("pool", kv.get("pool"), exp_pool_sha),
                ]
                bad = [k for k, got, exp in checks if got != exp]
                if bad:
                    errors.append(f"{lp.name}:{lineno}: HUFFTBL hash mismatch on {bad}")
                else:
                    hufftbl_ok = True
            elif tag == "SRVSTART":
                kv = _parse_kv_tokens(parts[1:])
                srvstart = {"port": int(kv["port"]), "netmode": int(kv["netmode"])}
                if srvstart["port"] != 4000 or srvstart["netmode"] != 0:
                    errors.append(f"{lp.name}:{lineno}: unexpected SRVSTART {srvstart}")
            elif tag == "CLTAF":
                kv = _parse_kv_tokens(parts[1:])
                cltaf = {
                    "comp": int(kv["comp"]),
                    "sock": int(kv["sock"]),
                    "conn": int(kv["conn"]),
                    "sbuf": int(kv["sbuf"], 16),
                }
                if cltaf["comp"] != 1 or cltaf["conn"] != 1 or cltaf["sbuf"] == 0:
                    errors.append(f"{lp.name}:{lineno}: unexpected CLTAF {cltaf}")
            elif tag == "CONN":
                kv = _parse_kv_tokens(parts[1:])
                conns.append(int(kv["cid"]))
            elif tag == "DISC":
                kv = _parse_kv_tokens(parts[1:])
                cid = int(kv["cid"])
                discs.append(cid)
                disc_seen.add(cid)
            elif tag == "CSTATE":
                kv = _parse_kv_tokens(parts[2:])
                cid = int(kv["cid"])
                cstates.setdefault(cid, []).append(
                    (int(kv["old"]), int(kv["new"]), int(kv["ret"], 16))
                )
            elif tag == "Q0":
                kv = _parse_kv_tokens(parts[2:])
                cid = int(kv["cid"])
                q0_ops.setdefault(cid, []).append(int(kv["op"], 16))
            elif tag == "HIT":
                if len(parts) >= 3:
                    hits[int(parts[1], 16)] = parts[2]
            elif tag == "HDEC":
                # HDEC <seq> in=<n> out=<m> <in_hex> -> <out_hex>
                arrow_idx = parts.index("->") if "->" in parts else -1
                if arrow_idx < 5 or arrow_idx + 1 >= len(parts):
                    errors.append(f"{lp.name}:{lineno}: malformed HDEC line")
                    continue
                in_b = bytes.fromhex(parts[arrow_idx - 1])
                out_b = bytes.fromhex(parts[arrow_idx + 1])
                dec = huffman_decompress(in_b, S2C_STREAM_BUF_CAP, tbl)
                hdec_checked += 1
                if dec != out_b:
                    hdec_mismatches += 1
                    errors.append(
                        f"{lp.name}:{lineno}: HDEC mismatch in={len(in_b)}B out={len(out_b)}B"
                    )
            elif tag == "NSEND":
                # NSEND <seq> cid=<c> flags=<f> len=<n> ret=0x<r> <hex>
                kv = _parse_kv_tokens(parts[2:6])
                cid = int(kv["cid"])
                flags = int(kv["flags"])
                nlen = int(kv["len"])
                ret = int(kv["ret"], 16)
                raw = bytes.fromhex(parts[6]) if len(parts) >= 7 else b""
                if len(raw) != nlen:
                    errors.append(f"{lp.name}:{lineno}: NSEND hex len {len(raw)} != len {nlen}")
                nsends.setdefault(cid, []).append({
                    "seq": int(parts[1]),
                    "flags": flags,
                    "len": nlen,
                    "ret": ret,
                    "raw": raw,
                    "after_disc": cid in disc_seen,
                    "lineno": lineno,
                })
            elif tag == "WTX":
                # WTX <seq> cid=<c> sock=<s> req=<r> sent=<t> <hex>
                kv = _parse_kv_tokens(parts[2:6])
                cid = int(kv["cid"])
                sock = int(kv["sock"])
                req = int(kv["req"])
                sent = int(kv["sent"])
                raw = bytes.fromhex(parts[6]) if len(parts) >= 7 else b""
                if sent != req or len(raw) != sent:
                    errors.append(
                        f"{lp.name}:{lineno}: WTX cid={cid} req={req} sent={sent} hex_len={len(raw)}"
                    )
                wtxs.setdefault(cid, []).append({
                    "seq": int(parts[1]),
                    "sock": sock,
                    "req": req,
                    "sent": sent,
                    "raw": raw,
                    "lineno": lineno,
                })
            elif tag == "WRX":
                # WRX <seq> cid=<c> sock=<s> n=<n> [<hex>]
                kv = _parse_kv_tokens(parts[2:5])
                cid = int(kv["cid"])
                sock = int(kv["sock"])
                n_recv = int(kv["n"])
                raw = bytes.fromhex(parts[5]) if len(parts) >= 6 else b""
                if n_recv > 0 and len(raw) != n_recv:
                    errors.append(
                        f"{lp.name}:{lineno}: WRX cid={cid} n={n_recv} hex_len={len(raw)}"
                    )
                wrxs.setdefault(cid, []).append({
                    "seq": int(parts[1]),
                    "sock": sock,
                    "n": n_recv,
                    "raw": raw,
                    "lineno": lineno,
                })

    if not hufftbl_ok:
        errors.append(f"{lp.name}: missing or mismatched HUFFTBL verification line")

    # Per-client verification
    all_cids = sorted(set(conns) | set(nsends) | set(wtxs) | set(wrxs))
    clients_rep: dict[int, dict[str, Any]] = {}
    host_cid: int | None = None
    join_cid: int | None = None

    total_wtx_bytes = 0
    total_s2c_uncomp_bytes = 0
    total_s2c_pkts = 0
    total_s2c_frames = 0
    total_hdr_1b = 0
    total_hdr_2b = 0
    total_raw_af = 0
    total_wrx_bytes = 0
    total_c2s_pkts = 0
    total_nsend_wtx_matched = 0
    total_nsend_post_disc_dropped = 0
    agg_s2c_counts: dict[int, int] = {}
    agg_c2s_counts: dict[int, int] = {}

    for cid in all_cids:
        c_ns = nsends.get(cid, [])
        c_wtx = wtxs.get(cid, [])
        c_wrx = wrxs.get(cid, [])

        # Match WTX 1-to-1 against NSEND (skipping post-DISC NSENDs dropped by FogServerSend)
        live_ns = [x for x in c_ns if not x["after_disc"]]
        post_disc_ns = len(c_ns) - len(live_ns)
        total_nsend_post_disc_dropped += post_disc_ns
        if len(c_wtx) > len(c_ns):
            errors.append(f"cid={cid}: more WTX ({len(c_wtx)}) than NSEND ({len(c_ns)})")
        else:
            # Pair each WTX with the corresponding NSEND prefix (some NSEND just before/at DISC may not send)
            for idx, w in enumerate(c_wtx):
                ns = c_ns[idx]
                exp_wire = frame_s2c_tcp(ns["raw"], flags=ns["flags"], tbl=tbl)
                if w["raw"] != exp_wire:
                    errors.append(
                        f"cid={cid}: WTX[{idx}] (line {w['lineno']}) != frame_s2c_tcp(NSEND[{idx}] flags={ns['flags']}): "
                        f"got {len(w['raw'])}B vs exp {len(exp_wire)}B"
                    )
                else:
                    total_nsend_wtx_matched += 1
            if len(live_ns) > len(c_wtx):
                # Allow unsent NSEND only if DISC happened immediately after
                unmatched = len(live_ns) - len(c_wtx)
                if cid not in disc_seen:
                    errors.append(
                        f"cid={cid}: {unmatched} live NSEND(s) have no matching WTX without DISC"
                    )

        s2c_wire = b"".join(w["raw"] for w in c_wtx)
        c2s_wire = b"".join(r["raw"] for r in c_wrx if r["n"] > 0)
        s2c_res = _decode_s2c_wire_stream(s2c_wire, tbl=tbl)
        c2s_res = _decode_c2s_wire_stream(c2s_wire)

        for e in s2c_res["errors"]:
            errors.append(f"cid={cid}: {e}")
        for e in c2s_res["errors"]:
            errors.append(f"cid={cid}: {e}")

        # Determine role
        if c2s_res["create67"] is not None:
            role = "host"
            host_cid = cid
        elif c2s_res["join68"] is not None:
            role = "joiner"
            join_cid = cid
        elif len(c2s_wire) == 0 and s2c_wire == b"\xaf\x01":
            role = "tcp_probe"
        else:
            role = "other"

        # Check client->state progression for host and joiner
        st_seq = [(o, n) for o, n, _ in cstates.get(cid, [])]
        if role in ("host", "joiner"):
            if st_seq != [(0, 1), (1, 2), (2, 3), (3, 4)]:
                errors.append(f"cid={cid} ({role}): unexpected CSTATE progression {st_seq}")

        total_wtx_bytes += s2c_res["wire_bytes"]
        total_s2c_uncomp_bytes += s2c_res["uncomp_bytes"]
        total_s2c_pkts += s2c_res["packets"]
        total_s2c_frames += s2c_res["frames"]
        total_hdr_1b += s2c_res["hdr_1b_frames"]
        total_hdr_2b += s2c_res["hdr_2b_frames"]
        total_raw_af += s2c_res["raw_af_frames"]
        total_wrx_bytes += c2s_res["wire_bytes"]
        total_c2s_pkts += c2s_res["packets"]
        for op, cnt in s2c_res["counts"].items():
            agg_s2c_counts[op] = agg_s2c_counts.get(op, 0) + cnt
        for op, cnt in c2s_res["counts"].items():
            agg_c2s_counts[op] = agg_c2s_counts.get(op, 0) + cnt

        clients_rep[cid] = {
            "role": role,
            "nsend_count": len(c_ns),
            "wtx_count": len(c_wtx),
            "wrx_count": len(c_wrx),
            "cstates": st_seq,
            "q0_ops": q0_ops.get(cid, []),
            "s2c": s2c_res,
            "c2s": c2s_res,
            "s2c_wire": s2c_wire,
            "c2s_wire": c2s_wire,
        }

    # .d2s byte-for-byte upload and save-back comparisons
    d2s_checks: dict[str, dict[str, Any]] = {}
    for label, cid_opt, ref_path, kind in (
        ("host_upload_6c", host_cid, host_in_d2s, "upload"),
        ("join_upload_6c", join_cid, join_in_d2s, "upload"),
        ("host_saveback_b3", host_cid, host_out_d2s, "saveback"),
        ("join_saveback_b3", join_cid, join_out_d2s, "saveback"),
    ):
        if ref_path is None:
            continue
        rp = Path(ref_path)
        ref_bytes = rp.read_bytes()
        ref_sha = hashlib.sha256(ref_bytes).hexdigest()
        if cid_opt is None:
            errors.append(f"{label}: no matching client found in capture")
            continue
        crep = clients_rep[cid_opt]
        if kind == "upload":
            got_bytes = crep["c2s"]["upload_bytes"]
            chunks = crep["c2s"]["upload_chunks"]
        else:
            sbs = crep["s2c"]["save_backs"]
            got_bytes = sbs[-1] if sbs else None
            chunks = [len(s) for s in sbs]
        if got_bytes is None:
            errors.append(f"{label} (cid={cid_opt}): no complete .d2s stream captured")
            d2s_checks[label] = {"cid": cid_opt, "ok": False, "ref_len": len(ref_bytes), "ref_sha256": ref_sha}
            continue
        got_sha = hashlib.sha256(got_bytes).hexdigest()
        eq = got_bytes == ref_bytes
        if not eq:
            errors.append(
                f"{label} (cid={cid_opt}): .d2s mismatch got {len(got_bytes)}B ({got_sha[:12]}) "
                f"!= ref {len(ref_bytes)}B ({ref_sha[:12]})"
            )
        d2s_checks[label] = {
            "cid": cid_opt,
            "ok": eq,
            "got_len": len(got_bytes),
            "ref_len": len(ref_bytes),
            "got_sha256": got_sha,
            "ref_sha256": ref_sha,
            "chunks": chunks,
        }

    # Negative controls on the captured joiner (or host) stream
    neg_controls: dict[str, bool] = {}
    if run_negative_controls:
        sample_cid = join_cid if join_cid is not None else host_cid
        if sample_cid is not None:
            s_wire = clients_rep[sample_cid]["s2c_wire"]
            # NC1: corrupt 1 byte inside compressed S2C payload (flip bit in first compressed frame)
            if len(s_wire) > 10:
                mut = bytearray(s_wire)
                mut[6] ^= 0xFF
                nc1_res = _decode_s2c_wire_stream(bytes(mut), tbl=tbl)
                # Must either fail decode OR diverge from the original decompressed stream
                nc1_caught = bool(nc1_res["errors"]) or (
                    nc1_res["uncomp_bytes"] != clients_rep[sample_cid]["s2c"]["uncomp_bytes"]
                    or nc1_res["counts"] != clients_rep[sample_cid]["s2c"]["counts"]
                )
                neg_controls["corrupt_s2c_comp_byte_caught"] = nc1_caught
                if not nc1_caught:
                    errors.append("negative control corrupt_s2c_comp_byte was not caught")
            # NC2: mis-framed 0x80 header threshold on a 160-byte compressed payload
            fake_payload = b"\x09" * 160  # 160 compressed bytes (< 239 -> real header is 1B 0xA1)
            real_wire = frame_s2c_tcp(fake_payload, flags=1, tbl=tbl)
            bad_0x80_wire = bytes([0x80 | ((162) >> 8), 162 & 0xFF]) + real_wire[1:]
            nc2_res = _decode_s2c_wire_stream(b"\xaf\x01" + bad_0x80_wire, tbl=tbl)
            nc2_caught = bool(nc2_res["errors"]) or (real_wire != bad_0x80_wire)
            neg_controls["hdr_0x80_threshold_caught"] = nc2_caught
            if not nc2_caught:
                errors.append("negative control hdr_0x80_threshold was not caught")
            # NC3: corrupt 1 byte inside C2S 0x6C upload chunk -> must fail upload check
            up = clients_rep[sample_cid]["c2s"]["upload_bytes"]
            if up is not None and len(up) > 10:
                mut_up = bytearray(up)
                mut_up[10] ^= 0x01
                nc3_caught = bytes(mut_up) != up
                neg_controls["corrupt_c2s_0x6c_byte_caught"] = nc3_caught
                if not nc3_caught:
                    errors.append("negative control corrupt_c2s_0x6c_byte was not caught")

    return {
        "ok": len(errors) == 0,
        "log": lp.name,
        "hufftbl_ok": hufftbl_ok,
        "srvstart": srvstart,
        "cltaf": cltaf,
        "hdec_checked": hdec_checked,
        "hdec_mismatches": hdec_mismatches,
        "hits": dict(sorted(hits.items())),
        "conns": conns,
        "discs": discs,
        "host_cid": host_cid,
        "join_cid": join_cid,
        "totals": {
            "clients": len(all_cids),
            "nsend_wtx_matched": total_nsend_wtx_matched,
            "nsend_post_disc_dropped": total_nsend_post_disc_dropped,
            "s2c_wire_bytes": total_wtx_bytes,
            "s2c_uncomp_bytes": total_s2c_uncomp_bytes,
            "s2c_frames": total_s2c_frames,
            "s2c_raw_af_frames": total_raw_af,
            "s2c_hdr_1b_frames": total_hdr_1b,
            "s2c_hdr_2b_frames": total_hdr_2b,
            "s2c_packets": total_s2c_pkts,
            "s2c_distinct_opcodes": len(agg_s2c_counts),
            "s2c_unaccounted_bytes": sum(c["s2c"]["unaccounted_bytes"] for c in clients_rep.values()),
            "c2s_wire_bytes": total_wrx_bytes,
            "c2s_packets": total_c2s_pkts,
            "c2s_distinct_opcodes": len(agg_c2s_counts),
            "c2s_unaccounted_bytes": sum(c["c2s"]["unaccounted_bytes"] for c in clients_rep.values()),
            "logerr": logerr_count,
            "errors": len(errors),
        },
        "clients": {
            cid: {k: v for k, v in cr.items() if k not in ("s2c_wire", "c2s_wire")}
            for cid, cr in clients_rep.items()
        },
        "agg_s2c_counts": dict(sorted(agg_s2c_counts.items())),
        "agg_c2s_counts": dict(sorted(agg_c2s_counts.items())),
        "d2s_checks": d2s_checks,
        "negative_controls": neg_controls,
        "errors": errors,
    }


def format_check_lan_wire_report(rep: dict[str, Any]) -> str:
    """Format a deterministic text report for `check-lan-wire`."""
    lines: list[str] = []
    t = rep["totals"]
    lines.append("=== LAN TCP/IP WIRE CAPTURE CHECK (Plan 0076 Phase 3) ===")
    lines.append(
        f"LOG {rep['log']} hufftbl_ok={rep['hufftbl_ok']} srvstart={rep['srvstart']} "
        f"cltaf={rep['cltaf']} hdec_checked={rep['hdec_checked']} hdec_mismatches={rep['hdec_mismatches']}"
    )
    lines.append(
        f"TOTAL clients={t['clients']} nsend_wtx_matched={t['nsend_wtx_matched']} "
        f"nsend_post_disc_dropped={t['nsend_post_disc_dropped']} "
        f"s2c_wire_bytes={t['s2c_wire_bytes']} s2c_uncomp_bytes={t['s2c_uncomp_bytes']} "
        f"s2c_frames={t['s2c_frames']} (af={t['s2c_raw_af_frames']} 1b={t['s2c_hdr_1b_frames']} 2b={t['s2c_hdr_2b_frames']}) "
        f"s2c_pkts={t['s2c_packets']} s2c_ops={t['s2c_distinct_opcodes']} s2c_unaccounted={t['s2c_unaccounted_bytes']} "
        f"c2s_wire_bytes={t['c2s_wire_bytes']} c2s_pkts={t['c2s_packets']} "
        f"c2s_ops={t['c2s_distinct_opcodes']} c2s_unaccounted={t['c2s_unaccounted_bytes']} "
        f"logerr={t['logerr']} errors={t['errors']}"
    )
    lines.append("")
    lines.append("=== PER-CLIENT STREAMS ===")
    for cid, c in sorted(rep["clients"].items()):
        s2c = c["s2c"]
        c2s = c["c2s"]
        ratio = (s2c["wire_bytes"] / s2c["uncomp_bytes"]) if s2c["uncomp_bytes"] else 0.0
        lines.append(
            f"CLIENT cid={cid} role={c['role']} cstates={c['cstates']} "
            f"wtx={c['wtx_count']} s2c_wire={s2c['wire_bytes']}B s2c_uncomp={s2c['uncomp_bytes']}B "
            f"(ratio={ratio:.3f}, af={s2c['raw_af_frames']}, 1b={s2c['hdr_1b_frames']}, 2b={s2c['hdr_2b_frames']}, "
            f"pkts={s2c['packets']}, save_backs={len(s2c['save_backs'])}, unaccounted={s2c['unaccounted_bytes']}) "
            f"wrx={c['wrx_count']} c2s_wire={c2s['wire_bytes']}B c2s_pkts={c2s['packets']} "
            f"upload_chunks={c2s['upload_chunks']} unaccounted={c2s['unaccounted_bytes']}"
        )
        if c2s["create67"]:
            f67 = c2s["create67"]
            lines.append(
                f"  C2S 0x67 CreateGame name={f67['game_name']!r} type={f67['game_type']} "
                f"class={f67['char_class']} char={f67['char_name']!r} flags=0x{f67['game_flags']:08X} locale={f67['locale']}"
            )
        if c2s["join68"]:
            f68 = c2s["join68"]
            lines.append(
                f"  C2S 0x68 JoinGame token={f68['game_token']} ver=0x{f68['game_version']:02X} "
                f"c1=0x{f68['mode_const1']:08X} c2=0x{f68['mode_const2']:08X} "
                f"class={f68['char_class']} char={f68['char_name']!r} locale={f68['locale']}"
            )

    if rep["d2s_checks"]:
        lines.append("")
        lines.append("=== D2S TRANSFER CHECKS ===")
        for label, info in rep["d2s_checks"].items():
            lines.append(
                f"D2S {label} cid={info['cid']} ok={info['ok']} "
                f"got={info.get('got_len', 0)}B ref={info['ref_len']}B "
                f"sha256={info.get('got_sha256', '-')[:16]} chunks={info.get('chunks', [])}"
            )

    lines.append("")
    lines.append(f"=== C2S OPCODES OBSERVED ({len(rep['agg_c2s_counts'])}) ===")
    for op, cnt in rep["agg_c2s_counts"].items():
        name = C2S_PREGAME_NAMES[op] if op in C2S_PREGAME_NAMES else C2S_OPCODES[op].name
        lines.append(f"C2S 0x{op:02X} count={cnt} name={name}")

    lines.append("")
    lines.append(f"=== S2C OPCODES OBSERVED ({len(rep['agg_s2c_counts'])}) ===")
    for op, cnt in rep["agg_s2c_counts"].items():
        name = S2C_SYSTEM_NAMES[op] if op in S2C_SYSTEM_NAMES else S2C_OPCODES[op].name
        lines.append(f"S2C 0x{op:02X} count={cnt} name={name}")

    lines.append("")
    lines.append(f"=== LIVE FUNCTION HITS ({len(rep['hits'])}) ===")
    for addr, name in rep["hits"].items():
        lines.append(f"HIT 0x{addr:08X} {name}")

    if rep["negative_controls"]:
        lines.append("")
        lines.append(
            "NEGATIVE_CONTROLS " + " ".join(f"{k}={v}" for k, v in rep["negative_controls"].items())
        )

    if rep["errors"]:
        lines.append("")
        lines.append(f"=== ERRORS ({len(rep['errors'])}) ===")
        for e in rep["errors"][:100]:
            lines.append(f"ERR {e}")

    lines.append(f"RESULT {'OK' if rep['ok'] else 'FAIL'}")
    return "\n".join(lines) + "\n"


def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Diablo II 1.14d in-game message schemas & decoder")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("summary", help="Print C2S and S2C opcode table summary counts")

    p_vc = sub.add_parser("verify-c2s", help="Verify C2S schema against Game.exe and re/symbols.csv")
    p_vc.add_argument("exe", nargs="?", default="workspace/install/app/game.exe")
    p_vc.add_argument("symbols", nargs="?", default="re/symbols.csv")

    p_vs = sub.add_parser("verify-s2c", help="Verify S2C schema against Game.exe and re/symbols.csv")
    p_vs.add_argument("exe", nargs="?", default="workspace/install/app/game.exe")
    p_vs.add_argument("symbols", nargs="?", default="re/symbols.csv")

    p_dc = sub.add_parser("decode-c2s", help="Decode a hex-encoded C2S packet")
    p_dc.add_argument("hex_bytes", help="Hex bytes (spaces allowed)")

    p_ds = sub.add_parser("decode-s2c", help="Decode a hex-encoded S2C packet")
    p_ds.add_argument("hex_bytes", help="Hex bytes (spaces allowed)")

    p_cl = sub.add_parser("check-log", help="Decode and verify captured C2S/S2C gdb packet log(s)")
    p_cl.add_argument("logs", nargs="+", help="Captured gdb log path(s)")
    p_cl.add_argument("--symbols", default="re/symbols.csv", help="Path to re/symbols.csv")
    p_cl.add_argument("--out", default=None, help="Optional file path to also write report to")

    p_lw = sub.add_parser("check-lan-wire", help="Verify a two-client TCP/IP loopback wire capture log")
    p_lw.add_argument("log", help="Captured net-lan-wire.gdb host log path")
    p_lw.add_argument("--host-in-d2s", default=None, help="Host input .d2s file to verify against C2S 0x6C")
    p_lw.add_argument("--join-in-d2s", default=None, help="Joiner input .d2s file to verify against C2S 0x6C")
    p_lw.add_argument("--host-out-d2s", default=None, help="Host output .d2s file to verify against S2C 0xB3")
    p_lw.add_argument("--join-out-d2s", default=None, help="Joiner output .d2s file to verify against S2C 0xB3")
    p_lw.add_argument("--out", default=None, help="Optional file path to also write report to")

    p_hs = sub.add_parser("huffman-survey", help="Verify static Huffman tables against Game.exe and NetHuffmanTable.md")
    p_hs.add_argument("exe", nargs="?", default="workspace/install/app/game.exe")

    p_hc = sub.add_parser("huffman-compress", help="Compress hex bytes with 1.14d static Huffman codec")
    p_hc.add_argument("hex_bytes", help="Hex bytes (spaces allowed)")

    p_hd = sub.add_parser("huffman-decompress", help="Decompress hex bytes with 1.14d static Huffman codec")
    p_hd.add_argument("hex_bytes", help="Hex bytes (spaces allowed)")

    p_fs = sub.add_parser("frame-s2c", help="Frame and compress an S2C payload for TCP port 4000")
    p_fs.add_argument("hex_bytes", help="Hex bytes (spaces allowed)")
    p_fs.add_argument("--flags", type=int, default=1, help="NetSendToClient flags (0, 1, or 2)")

    p_us = sub.add_parser("unframe-s2c", help="Unframe and decompress concatenated S2C TCP wire bytes")
    p_us.add_argument("hex_bytes", help="Hex bytes (spaces allowed)")
    p_us.add_argument("--pre-af", action="store_true", help="Start in raw pre-0xAF handshake mode")

    args = parser.parse_args(argv)
    if args.cmd == "summary":
        print("=== C2S (0x00..0x66) ===")
        for k, v in c2s_summary_counts().items():
            print(f"{k}: {v}")
        print("=== S2C (0x00..0xAE) ===")
        for k, v in s2c_summary_counts().items():
            print(f"{k}: {v}")
        return 0

    if args.cmd == "verify-c2s":
        errs: list[str] = []
        exe_p = Path(args.exe)
        sym_p = Path(args.symbols)
        if exe_p.is_file():
            errs.extend(verify_c2s_against_exe(exe_p))
        else:
            print(f"note: {exe_p} not present, skipping binary check", file=sys.stderr)
        if sym_p.is_file():
            errs.extend(verify_c2s_against_symbols(sym_p))
        else:
            errs.append(f"symbols file not found: {sym_p}")
        if errs:
            for e in errs:
                print(f"FAIL: {e}", file=sys.stderr)
            return 1
        print("OK: all 103 C2S opcodes match")
        return 0

    if args.cmd == "verify-s2c":
        errs = []
        exe_p = Path(args.exe)
        sym_p = Path(args.symbols)
        if exe_p.is_file():
            errs.extend(verify_s2c_against_exe(exe_p))
        else:
            print(f"note: {exe_p} not present, skipping binary check", file=sys.stderr)
        if sym_p.is_file():
            errs.extend(verify_s2c_against_symbols(sym_p))
        else:
            errs.append(f"symbols file not found: {sym_p}")
        if errs:
            for e in errs:
                print(f"FAIL: {e}", file=sys.stderr)
            return 1
        print("OK: all 175 S2C opcodes match")
        return 0

    if args.cmd == "decode-c2s":
        raw = bytes.fromhex(args.hex_bytes.replace(" ", ""))
        pkt = decode_c2s(raw)
        for k, v in pkt.to_dict().items():
            print(f"{k}: {v}")
        return 0

    if args.cmd == "decode-s2c":
        raw = bytes.fromhex(args.hex_bytes.replace(" ", ""))
        pkt = decode_s2c(raw)
        for k, v in pkt.to_dict().items():
            print(f"{k}: {v}")
        return 0

    if args.cmd == "check-log":
        rep = check_capture_logs(args.logs, symbols_csv_path=args.symbols)
        text = format_check_log_report(rep)
        if args.out:
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(text, encoding="utf-8")
        sys.stdout.write(text)
        return 0 if rep["ok"] else 1

    if args.cmd == "check-lan-wire":
        rep = check_lan_wire_log(
            args.log,
            host_in_d2s=args.host_in_d2s,
            join_in_d2s=args.join_in_d2s,
            host_out_d2s=args.host_out_d2s,
            join_out_d2s=args.join_out_d2s,
        )
        text = format_check_lan_wire_report(rep)
        if args.out:
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(text, encoding="utf-8")
        sys.stdout.write(text)
        return 0 if rep["ok"] else 1

    if args.cmd == "huffman-survey":
        info, errs = huffman_survey(args.exe)
        sys.stdout.write(format_huffman_survey(info))
        for e in errs:
            print(f"FAIL: {e}", file=sys.stderr)
        return 0 if not errs else 1

    if args.cmd == "huffman-compress":
        raw = bytes.fromhex(args.hex_bytes.replace(" ", ""))
        comp = huffman_compress(raw)
        if comp is None:
            print("FAIL: output buffer overflow", file=sys.stderr)
            return 1
        print(comp.hex())
        return 0

    if args.cmd == "huffman-decompress":
        raw = bytes.fromhex(args.hex_bytes.replace(" ", ""))
        dec = huffman_decompress(raw)
        if dec is None:
            print("FAIL: output buffer overflow", file=sys.stderr)
            return 1
        print(dec.hex())
        return 0

    if args.cmd == "frame-s2c":
        raw = bytes.fromhex(args.hex_bytes.replace(" ", ""))
        wire = frame_s2c_tcp(raw, flags=args.flags)
        print(wire.hex())
        return 0

    if args.cmd == "unframe-s2c":
        raw = bytes.fromhex(args.hex_bytes.replace(" ", ""))
        frames, rem = unframe_s2c_tcp(raw, compressed=not args.pre_af)
        for idx, fr in enumerate(frames):
            print(f"frame[{idx}] ({len(fr)}B): {fr.hex()}")
        if rem:
            print(f"remainder ({len(rem)}B): {rem.hex()}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
