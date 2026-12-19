"""In-game message layer schemas, framing sizers and byte decoders (Diablo II: LoD 1.14d).

Phase 1.1 covers the client-to-server (C2S) in-game packet table `g_SrvPacketTable`
(`0x006E0D18`, 103 slots `0x00..0x66`), its packet-length table `g_SrvPacketSizes`
(`0x00730DC0`), sizer `sub_0052BC20_SrvPacketGetSize` (`0x0052BC20`), framer
`sub_0052B100_SrvPacketFrame` (`0x0052B100`), and dispatcher
`sub_0054D750_SrvPacketDispatch` (`0x0054D750`).

Phase 1.2 populates `S2C_OPCODES` and `decode_s2c` for the server-to-client table.

Usage:
  python3 -I tools/netmsg.py summary
  python3 -I tools/netmsg.py verify-c2s [<game.exe>] [<re/symbols.csv>]
  python3 -I tools/netmsg.py decode-c2s <hex-bytes>
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
import struct
import sys
from typing import Any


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

# Populated in Plan 0061 Phase 1.2 (server-to-client packet table g_CltPacketTable, 0x00..0xAE).
S2C_OPCODES: dict[int, OpcodeSpec] = {}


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


def decode_s2c(buf: bytes | bytearray | memoryview) -> DecodedPacket:
    """Decode one in-game server-to-client packet (populated in Plan 0061 Phase 1.2)."""
    if not S2C_OPCODES:
        raise NotImplementedError("S2C_OPCODES is populated in Plan 0061 Phase 1.2")
    raise NotImplementedError("S2C decoder is populated in Plan 0061 Phase 1.2")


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


def _main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Diablo II 1.14d in-game message schemas & decoder")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("summary", help="Print C2S opcode table summary counts")

    p_ver = sub.add_parser("verify-c2s", help="Verify C2S schema against Game.exe and re/symbols.csv")
    p_ver.add_argument("exe", nargs="?", default="workspace/install/app/game.exe")
    p_ver.add_argument("symbols", nargs="?", default="re/symbols.csv")

    p_dec = sub.add_parser("decode-c2s", help="Decode a hex-encoded C2S packet")
    p_dec.add_argument("hex_bytes", help="Hex bytes (spaces allowed)")

    args = parser.parse_args(argv)
    if args.cmd == "summary":
        info = c2s_summary_counts()
        for k, v in info.items():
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

    if args.cmd == "decode-c2s":
        raw = bytes.fromhex(args.hex_bytes.replace(" ", ""))
        pkt = decode_c2s(raw)
        for k, v in pkt.to_dict().items():
            print(f"{k}: {v}")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
