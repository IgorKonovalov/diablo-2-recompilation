#!/usr/bin/env python3
"""ADR-0015 p-code emulation harness and independent Python models for Plan 0078 Phase 2a.

Exercises Game.exe's own unmodified code via tools/ghidra.sh emuboundary:
  - 0x00600E20 (sub_00600E20_DirRemap): 64-facing -> COF direction (1,2,4,8,16,32,64) + fatal guards
  - 0x00600CB0 (sub_00600CB0_DirSnap): 8->4 and 16->8 low-dir facing snap + fatal guards
  - 0x004DB110 (sub_004DB110_CofOrderPtr): direction-major COF layer-order pointer arithmetic
  - 0x00600C20 (ITEMGFX_GetShiftMap): item shift map pointer in g_ItemShiftMapsB (types 3/4 rejected)
  - 0x0062A250 (ITEMGFX_PackShiftCode): packed byte code (type*32 + colour, type 8 wraps to 0)
  - 0x005038D0 (ITEMGFX_ShiftMapFromCode): packed code -> g_ItemShiftMapsA (code>>5==0 -> slot 8, 3/4 rejected)
  - 0x00477530 (sub_00477530_MonPalShiftGet): monster palshift.dat / greenblood / randtransforms.dat selection + fatal guards
  - 0x00477620 (sub_00477620_MonRandTransformPick): boss randtransforms LCG reseed + (lo % 30) + 9

Usage:
  python3 -I tools/cof_palette_emu.py generate --out-dir workspace/logs/r78p2a
  python3 -I tools/cof_palette_emu.py check --out-dir workspace/logs/r78p2a
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import struct
import sys
from pathlib import Path

# Image addresses in pinned Game.exe (base 0x00400000)
FN_DIR_REMAP = 0x00600E20
FN_DIR_SNAP = 0x00600CB0
FN_COF_ORDER_PTR = 0x004DB110
FN_ITEM_GET_SHIFT_MAP = 0x00600C20
FN_ITEM_PACK_SHIFT_CODE = 0x0062A250
FN_ITEM_SHIFT_MAP_FROM_CODE = 0x005038D0
FN_MON_PALSHIFT_GET = 0x00477530
FN_MON_RAND_TRANSFORM_PICK = 0x00477620

OBS_FATAL_ASSERT = 0x00408090

G_DIR_REMAP_TABLE_VA = 0x006E55A0  # 8 x 64 x u32 = 2048 B
G_DIR_SNAP_TABLE_VA = 0x006E5DA0   # 48 B (8+16+8+16)
G_MON_PALSHIFT_JUMPTBL_VA = 0x00477608  # 16 B switch table of 0x00477530
G_ITEM_SHIFT_MAPS_A_VA = 0x00842710
G_ITEM_SHIFT_MAPS_B_VA = 0x008ADBB8
G_LOCAL_BLOOD_FLAG_VA = 0x007A05FC
G_MON_PALSHIFT_INDEX_VA = 0x007B9578
G_RAND_TRANSFORMS_VA = 0x007B9580
G_HAS_RAND_TRANSFORMS_VA = 0x007BB380
G_P_DATATABLES_VA = 0x00744304

# Scratch addresses in unmapped low memory for EmuBoundary
COF_BUF_VA = 0x20001000
UNIT_VA = 0x20002000        # 0x80 bytes
GFXDATA_VA = 0x20002100     # 0x40 bytes
PALSHIFT_IDX_VA = 0x20003000  # 370 * 8 = 0xB90 bytes
PALSHIFT_REC_VA = 0x20004000  # fake loaded palshift.dat record base
DATATABLES_VA = 0x20006000    # +0xA78..+0xAA0
MONSTATS_VA = 0x20010000      # 370 * 0x1A8 = 0x26620 bytes
MONSTATS2_VA = 0x20040000     # 4 * 0x134 = 0x4D0 bytes

NUM_MONSTATS = 370
NUM_MONSTATS2 = 4


# ---------------------------------------------------------------------------
# Independent Python models
# ---------------------------------------------------------------------------

def model_dir_remap(facing: int, num_dirs: int) -> tuple[str, int]:
    """Model of 0x00600E20 (sub_00600E20_DirRemap)."""
    if facing >= 0x40:
        return ("assert", 0x1EC)
    # FUN_00517ABB(num_dirs): 0 if 0 else ctz(num_dirs) + 1
    if num_dirs == 0:
        log2 = 0
    else:
        log2 = (num_dirs & -num_dirs).bit_length()
    if log2 >= 8:
        return ("assert", 0x1ED)
    if bin(num_dirs).count("1") != 1:
        return ("assert", 0x1EE)
    half = 32 // num_dirs
    return ("ret", ((facing + half) * num_dirs // 64) % num_dirs)


SNAP_8_4_0 = [1, 1, 3, 3, 5, 5, 7, 7]
SNAP_8_4_1 = [3, 3, 5, 5, 7, 7, 1, 1]
SNAP_16_8_0 = [0, 0, 2, 2, 4, 4, 6, 6, 8, 8, 10, 10, 12, 12, 14, 14]
SNAP_16_8_1 = [2, 2, 4, 4, 6, 6, 8, 8, 10, 10, 12, 12, 14, 14, 0, 0]


def model_dir_snap(idx: int, from_dirs: int, to_dirs: int, flag: int) -> tuple[str, int]:
    """Model of 0x00600CB0 (sub_00600CB0_DirSnap)."""
    if idx >= from_dirs:
        return ("assert", 0x1A0)
    if from_dirs == 8 and to_dirs == 4:
        return ("ret", SNAP_8_4_1[idx] if flag else SNAP_8_4_0[idx])
    if from_dirs == 16 and to_dirs == 8:
        return ("ret", SNAP_16_8_1[idx] if flag else SNAP_16_8_0[idx])
    return ("ret", 0)


def model_cof_order_ptr(cof_va: int, layers: int, frames: int, direction: int, frame: int) -> int:
    """Model of 0x004DB110 (sub_004DB110_CofOrderPtr)."""
    if cof_va == 0:
        return 0
    return (cof_va + 0x1C + 9 * layers + frames + (direction * frames + frame) * layers) & 0xFFFFFFFF


def model_item_get_shift_map(
    trans_type: int, colour: int, *, allow_3_4: bool = False
) -> int:
    """Model of 0x00600C20 (ITEMGFX_GetShiftMap). Signed comparisons; no <0 guard."""
    if trans_type >= 9 or colour >= 21 or trans_type == 0:
        return 0
    if not allow_3_4 and (trans_type > 2 and trans_type <= 4):
        return 0
    return (G_ITEM_SHIFT_MAPS_B_VA + ((trans_type * 0x69 + colour) << 8)) & 0xFFFFFFFF


def model_item_pack_shift_code(trans_type: int, colour: int) -> int:
    """Model of 0x0062A250 (ITEMGFX_PackShiftCode): returns low byte AL."""
    if not (1 <= trans_type <= 8) or not (0 <= colour <= 20):
        return 0
    return ((trans_type << 5) + (colour & 0x1F)) & 0xFF


def model_item_shift_map_from_code(
    code: int, *, allow_3_4: bool = False, wrap_zero_to_8: bool = True
) -> int:
    """Model of 0x005038D0 (ITEMGFX_ShiftMapFromCode)."""
    colour = code & 0x1F
    # Signed arithmetic shift right on 32-bit code
    s_code = code - 0x100000000 if (code & 0x80000000) else code
    trans_type = s_code >> 5
    if colour >= 21:
        return 0
    if trans_type == 0:
        if wrap_zero_to_8:
            return (G_ITEM_SHIFT_MAPS_A_VA + ((8 * 0x69 + colour) << 8)) & 0xFFFFFFFF
        return 0
    if 0 <= trans_type < 9 and (allow_3_4 or trans_type <= 2 or trans_type > 4):
        return (G_ITEM_SHIFT_MAPS_A_VA + ((trans_type * 0x69 + colour) << 8)) & 0xFFFFFFFF
    return 0


def model_mon_palshift_get(
    unit_va: int,
    unit_type: int,
    class_id: int,
    has_palshift_rec: bool,
    palshift_idx: int,
    has_rand_transforms: int,
    local_blood_flag: int,
    mon_local_blood: int,
    *,
    allow_slots_0_1_all: bool = False,
    ignore_greenblood: bool = False,
) -> tuple[str, int]:
    """Model of 0x00477530 (sub_00477530_MonPalShiftGet)."""
    if unit_va == 0 or unit_type != 1:
        return ("ret", 0)
    if not has_palshift_rec:
        return ("ret", 0)
    s_idx = palshift_idx - 0x100000000 if (palshift_idx & 0x80000000) else palshift_idx
    if s_idx in (0, 1):
        if not allow_slots_0_1_all and not (0x16B <= class_id <= 0x16C):
            return ("ret", 0)
        return ("ret", (PALSHIFT_REC_VA + 4 + s_idx * 0x100) & 0xFFFFFFFF)
    if not (2 <= s_idx <= 7):
        if has_rand_transforms != 0:
            u_off = (palshift_idx - 8) & 0xFFFFFFFF
            if u_off > 0x1D:
                return ("assert", 0x160)
            return ("ret", (G_RAND_TRANSFORMS_VA + u_off * 0x100) & 0xFFFFFFFF)
    # Cases 2..7 (and fallthrough when has_rand_transforms == 0)
    if not ignore_greenblood and local_blood_flag != 0 and mon_local_blood == 2:
        return ("ret", (PALSHIFT_REC_VA + 0x804 + s_idx * 0x100) & 0xFFFFFFFF)
    return ("ret", (PALSHIFT_REC_VA + 4 + s_idx * 0x100) & 0xFFFFFFFF)


def model_mon_rand_transform_pick(
    unit_va: int, class_id: int, name_seed: int, *, plus_8_instead_of_9: bool = False
) -> tuple[int, int, int]:
    """Model of 0x00477620 (sub_00477620_MonRandTransformPick).
    Returns (ret_idx, new_seed_lo, new_seed_hi).
    """
    if unit_va == 0:
        return (9, 0, 0)
    init_lo = ((name_seed & 0xFFFF) + class_id) & 0xFFFFFFFF
    init_hi = 666
    prod = init_lo * 0x6AC690C5 + init_hi
    new_lo = prod & 0xFFFFFFFF
    new_hi = (prod >> 32) & 0xFFFFFFFF
    offset = 8 if plus_8_instead_of_9 else 9
    ret = (new_lo % 30) + offset
    return (ret, new_lo, new_hi)


# ---------------------------------------------------------------------------
# PE helper to extract exact image bytes for const declarations
# ---------------------------------------------------------------------------

def read_exe_va(exe_bytes: bytes, va: int, size: int) -> bytes:
    pe_off = struct.unpack_from("<I", exe_bytes, 0x3C)[0]
    nsec = struct.unpack_from("<H", exe_bytes, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", exe_bytes, pe_off + 20)[0]
    img_base = struct.unpack_from("<I", exe_bytes, pe_off + 24 + 28)[0]
    for i in range(nsec):
        off = pe_off + 24 + opt_sz + i * 40
        vsz, sva, rsz, raw = struct.unpack_from("<4I", exe_bytes, off + 8)
        base = img_base + sva
        if base <= va < base + max(vsz, rsz):
            file_off = raw + (va - base)
            return exe_bytes[file_off : file_off + size]
    raise ValueError(f"VA {va:#x} not in PE image")


# ---------------------------------------------------------------------------
# Case generation
# ---------------------------------------------------------------------------

def generate_cases(exe_path: Path, out_dir: Path, seed: int = 7820) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    exe_bytes = exe_path.read_bytes()
    rng = random.Random(seed)

    # Extract exact .rdata/.text tables for const declaration (no untraced reads)
    dir_remap_bytes = read_exe_va(exe_bytes, G_DIR_REMAP_TABLE_VA, 2048)
    dir_snap_bytes = read_exe_va(exe_bytes, G_DIR_SNAP_TABLE_VA, 48)
    mon_jt_bytes = read_exe_va(exe_bytes, G_MON_PALSHIFT_JUMPTBL_VA, 16)
    (out_dir / "dir_remap.bin").write_bytes(dir_remap_bytes)
    (out_dir / "dir_snap.bin").write_bytes(dir_snap_bytes)
    (out_dir / "mon_palshift_jt.bin").write_bytes(mon_jt_bytes)

    # Build synthetic MonStats / MonStats2 / DataTables / PalShiftIndex images for MonPalShiftGet
    # MonStats2 rows 0..3 have localBlood (+0x11C) = 0, 1, 2, 0
    ms2_buf = bytearray(NUM_MONSTATS2 * 0x134)
    ms2_buf[0 * 0x134 + 0x11C] = 0
    ms2_buf[1 * 0x134 + 0x11C] = 1
    ms2_buf[2 * 0x134 + 0x11C] = 2
    ms2_buf[3 * 0x134 + 0x11C] = 0
    (out_dir / "monstats2.bin").write_bytes(ms2_buf)

    # MonStats rows 0..369: map class_id -> ms2 row:
    #   class 10 -> ms2 0 (localBlood=0)
    #   class 11 -> ms2 1 (localBlood=1)
    #   class 12 -> ms2 2 (localBlood=2)
    #   class 362 (0x16A) -> ms2 0
    #   class 363 (0x16B, necroskeleton) -> ms2 0
    #   class 364 (0x16C, necromage) -> ms2 2 (to test localBlood=2 on skel too if idx>=2)
    #   class 365 (0x16D) -> ms2 0
    ms_buf = bytearray(NUM_MONSTATS * 0x1A8)
    for cid in range(NUM_MONSTATS):
        struct.pack_into("<h", ms_buf, cid * 0x1A8 + 0x18, 0)
    struct.pack_into("<h", ms_buf, 11 * 0x1A8 + 0x18, 1)
    struct.pack_into("<h", ms_buf, 12 * 0x1A8 + 0x18, 2)
    struct.pack_into("<h", ms_buf, 364 * 0x1A8 + 0x18, 2)
    (out_dir / "monstats.bin").write_bytes(ms_buf)

    # PalShiftIndex: 370 * 8 bytes; class 13 has NULL ptr (no palshift.dat), all others have PALSHIFT_REC_VA
    idx_buf = bytearray(NUM_MONSTATS * 8)
    for cid in range(NUM_MONSTATS):
        ptr = 0 if cid == 13 else PALSHIFT_REC_VA
        struct.pack_into("<II", idx_buf, cid * 8, cid, ptr)
    (out_dir / "palshift_idx.bin").write_bytes(idx_buf)

    mem_lines = [
        "# Memory spec for run:2026-12-20-cof-palette-emu (ADR-0015)",
        f"const load {G_DIR_REMAP_TABLE_VA:08x} {out_dir / 'dir_remap.bin'}",
        f"const load {G_DIR_SNAP_TABLE_VA:08x} {out_dir / 'dir_snap.bin'}",
        f"const load {G_MON_PALSHIFT_JUMPTBL_VA:08x} {out_dir / 'mon_palshift_jt.bin'}",
        f"const load {MONSTATS_VA:08x} {out_dir / 'monstats.bin'}",
        f"const load {MONSTATS2_VA:08x} {out_dir / 'monstats2.bin'}",
        f"const load {PALSHIFT_IDX_VA:08x} {out_dir / 'palshift_idx.bin'}",
        f"dword {G_P_DATATABLES_VA:08x} {DATATABLES_VA:08x}",
        f"dword {DATATABLES_VA + 0xA78:08x} {MONSTATS_VA:08x}",
        f"dword {DATATABLES_VA + 0xA80:08x} {NUM_MONSTATS:08x}",
        f"dword {DATATABLES_VA + 0xA90:08x} {MONSTATS2_VA:08x}",
        f"dword {DATATABLES_VA + 0xA98:08x} {NUM_MONSTATS2:08x}",
        f"dword {G_MON_PALSHIFT_INDEX_VA:08x} {PALSHIFT_IDX_VA:08x}",
        f"dword {G_HAS_RAND_TRANSFORMS_VA:08x} 00000001",
        f"dword {G_LOCAL_BLOOD_FLAG_VA:08x} 00000000",
        f"observe {OBS_FATAL_ASSERT:08x}",
    ]
    (out_dir / "mem.spec").write_text("\n".join(mem_lines) + "\n")

    cases_lines: list[str] = []
    meta: list[dict] = []

    def add_case(entry: dict, pre_lines: list[str], call_line: str) -> None:
        entry["idx"] = len(meta) + 1
        meta.append(entry)
        cases_lines.extend(pre_lines)
        cases_lines.append(call_line)

    # 1. sub_00600E20_DirRemap: exhaustive 7 x 64 = 448 valid + 4 assert negative controls
    for nd in (1, 2, 4, 8, 16, 32, 64):
        for facing in range(64):
            add_case(
                {"family": "dir_remap", "facing": facing, "num_dirs": nd},
                [],
                f"call {FN_DIR_REMAP:08x} 0 0 {facing:x} {nd:x}",
            )
    for facing, nd in ((64, 8), (0, 0), (5, 3), (0, 128)):
        add_case(
            {"family": "dir_remap", "facing": facing, "num_dirs": nd, "neg_assert": True},
            [],
            f"call {FN_DIR_REMAP:08x} 0 0 {facing:x} {nd:x}",
        )

    # 2. sub_00600CB0_DirSnap: exhaustive 8->4 (16) + 16->8 (32) + 2 unsupported + 2 assert controls
    for flag in (0, 1):
        for idx in range(8):
            add_case(
                {"family": "dir_snap", "i": idx, "from": 8, "to": 4, "flag": flag},
                [],
                f"call {FN_DIR_SNAP:08x} 0 0 {idx:x} 8 4 {flag:x}",
            )
        for idx in range(16):
            add_case(
                {"family": "dir_snap", "i": idx, "from": 16, "to": 8, "flag": flag},
                [],
                f"call {FN_DIR_SNAP:08x} 0 0 {idx:x} 10 8 {flag:x}",
            )
    for idx, f_d, t_d, fl in ((2, 4, 2, 0), (5, 32, 16, 1)):
        add_case(
            {"family": "dir_snap", "i": idx, "from": f_d, "to": t_d, "flag": fl},
            [],
            f"call {FN_DIR_SNAP:08x} 0 0 {idx:x} {f_d:x} {t_d:x} {fl:x}",
        )
    for idx, f_d, t_d, fl in ((8, 8, 4, 0), (16, 16, 8, 1)):
        add_case(
            {"family": "dir_snap", "i": idx, "from": f_d, "to": t_d, "flag": fl, "neg_assert": True},
            [],
            f"call {FN_DIR_SNAP:08x} 0 0 {idx:x} {f_d:x} {t_d:x} {fl:x}",
        )

    # 3. sub_004DB110_CofOrderPtr: 24 (L, F, dir, frame) + 1 null control
    cof_cases = [
        (1, 1, 0, 0), (1, 16, 0, 15), (4, 5, 0, 0), (4, 5, 7, 4),
        (4, 15, 3, 10), (8, 8, 5, 6), (9, 12, 15, 11), (10, 16, 7, 0),
        (11, 20, 15, 19), (2, 1, 3, 0), (6, 10, 0, 9), (6, 10, 1, 0),
    ]
    for _ in range(12):
        L = rng.randint(1, 11)
        F = rng.randint(1, 32)
        D = rng.choice([1, 4, 8, 16])
        cof_cases.append((L, F, rng.randrange(D), rng.randrange(F)))
    for L, F, d, fr in cof_cases:
        hdr = bytes([L, F, 16, 20])
        add_case(
            {"family": "cof_order", "cof_va": COF_BUF_VA, "L": L, "F": F, "dir": d, "frame": fr},
            [f"w {COF_BUF_VA:08x} {hdr.hex()}"],
            f"call {FN_COF_ORDER_PTR:08x} {COF_BUF_VA:x} {d:x} {fr:x}",
        )
    add_case(
        {"family": "cof_order", "cof_va": 0, "L": 0, "F": 0, "dir": 3, "frame": 2},
        [],
        f"call {FN_COF_ORDER_PTR:08x} 0 3 2",
    )

    # 4. ITEMGFX_GetShiftMap: exhaustive type 0..10 x colour 0..22 = 253 cases
    for t in range(11):
        for c in range(23):
            add_case(
                {"family": "item_get_shift", "type": t, "colour": c},
                [],
                f"call {FN_ITEM_GET_SHIFT_MAP:08x} 0 0 {t:x} {c:x}",
            )

    # 5. ITEMGFX_PackShiftCode: exhaustive type 0..9 x colour 0..22 = 230 cases (EAX=type, ECX=colour)
    for t in range(10):
        for c in range(23):
            add_case(
                {"family": "item_pack_code", "type": t, "colour": c},
                [f"r eax {t:x}"],
                f"call {FN_ITEM_PACK_SHIFT_CODE:08x} {c:x} 0",
            )

    # 6. ITEMGFX_ShiftMapFromCode: exhaustive 0..255 = 256 cases (ECX=code)
    for code in range(256):
        add_case(
            {"family": "item_from_code", "code": code},
            [],
            f"call {FN_ITEM_SHIFT_MAP_FROM_CODE:08x} {code:x} 0",
        )

    # 7. sub_00477530_MonPalShiftGet: null, wrong type, missing palshift, slots 0..1 on skel vs non-skel,
    #    slots 2..7 x localBloodFlag(0,1) x monLocalBlood(0,1,2), slots 8..37 with hasRand=1 and hasRand=0,
    #    plus negative assert controls idx=38 and idx=-1.
    def add_mon_pal_case(
        unit_va: int,
        utype: int,
        cid: int,
        pidx: int,
        has_rand: int = 1,
        lb_flag: int = 0,
        neg_assert: bool = False,
    ) -> None:
        pre: list[str] = []
        if unit_va != 0:
            unit_bytes = bytearray(0x60)
            struct.pack_into("<II", unit_bytes, 0x00, utype, cid)
            struct.pack_into("<I", unit_bytes, 0x54, GFXDATA_VA)
            gfx_bytes = bytearray(0x40)
            struct.pack_into("<I", gfx_bytes, 0x38, pidx & 0xFFFFFFFF)
            pre.append(f"w {UNIT_VA:08x} {unit_bytes.hex()}")
            pre.append(f"w {GFXDATA_VA:08x} {gfx_bytes.hex()}")
        pre.append(f"w {G_HAS_RAND_TRANSFORMS_VA:08x} {struct.pack('<I', has_rand).hex()}")
        pre.append(f"w {G_LOCAL_BLOOD_FLAG_VA:08x} {struct.pack('<I', lb_flag).hex()}")
        mon_lb = {11: 1, 12: 2, 364: 2}.get(cid, 0)
        add_case(
            {
                "family": "mon_palshift",
                "unit_va": unit_va,
                "unit_type": utype,
                "class_id": cid,
                "has_palshift_rec": cid != 13,
                "palshift_idx": pidx & 0xFFFFFFFF,
                "has_rand_transforms": has_rand,
                "local_blood_flag": lb_flag,
                "mon_local_blood": mon_lb,
                "neg_assert": neg_assert,
            },
            pre,
            f"call {FN_MON_PALSHIFT_GET:08x} {unit_va:x} 0",
        )

    # Null & non-monster & missing palshift record
    add_mon_pal_case(0, 1, 10, 2)
    add_mon_pal_case(UNIT_VA, 0, 10, 2)
    add_mon_pal_case(UNIT_VA, 2, 10, 2)
    add_mon_pal_case(UNIT_VA, 1, 13, 2)
    # Slots 0 and 1 across skeleton classes (363, 364) and adjacent non-skeleton classes (10, 362, 365)
    for cid in (10, 362, 363, 364, 365):
        for pidx in (0, 1):
            add_mon_pal_case(UNIT_VA, 1, cid, pidx)
    # Slots 2..7 across localBloodFlag (0,1) x monLocalBlood (class 10=0, 11=1, 12=2)
    for cid in (10, 11, 12):
        for lb in (0, 1):
            for pidx in range(2, 8):
                add_mon_pal_case(UNIT_VA, 1, cid, pidx, has_rand=1, lb_flag=lb)
    # Slots 8..37 (all 30 randtransforms entries) with has_rand=1
    for pidx in range(8, 38):
        add_mon_pal_case(UNIT_VA, 1, 10, pidx, has_rand=1, lb_flag=0)
    # Fallback when has_rand=0 (falls through to palshift + greenblood check)
    add_mon_pal_case(UNIT_VA, 1, 10, 8, has_rand=0, lb_flag=0)
    add_mon_pal_case(UNIT_VA, 1, 12, 9, has_rand=0, lb_flag=1)
    # Negative assert controls: idx=38 and idx=-1 with has_rand=1 -> fatal line 0x160
    add_mon_pal_case(UNIT_VA, 1, 10, 38, has_rand=1, lb_flag=0, neg_assert=True)
    add_mon_pal_case(UNIT_VA, 1, 10, -1, has_rand=1, lb_flag=0, neg_assert=True)

    # 8. sub_00477620_MonRandTransformPick: NULL + 64 (class_id, name_seed) covering all 30 residues
    add_case(
        {"family": "mon_rand_pick", "unit_va": 0, "class_id": 0, "name_seed": 0},
        [],
        f"call {FN_MON_RAND_TRANSFORM_PICK:08x} 0 0",
    )
    # Guarantee all 30 residues 0..29 appear plus high-16-bit masking test (name_seed > 0xFFFF)
    seen_res: set[int] = set()
    pick_inputs: list[tuple[int, int]] = [(0, 0), (156, 0xFFFF), (156, 0xABCD1234), (243, 0x00010000)]
    for cid, ns in pick_inputs:
        r, _, _ = model_mon_rand_transform_pick(UNIT_VA, cid, ns)
        seen_res.add(r - 9)
    trial = 0
    while len(seen_res) < 30 or len(pick_inputs) < 64:
        cid = rng.randint(0, 733)
        ns = rng.randint(0, 0xFFFFFFFF) if (trial % 4 == 0) else rng.randint(0, 0xFFFF)
        trial += 1
        r, _, _ = model_mon_rand_transform_pick(UNIT_VA, cid, ns)
        if len(seen_res) < 30 and (r - 9) in seen_res and len(pick_inputs) >= 40:
            continue
        seen_res.add(r - 9)
        pick_inputs.append((cid, ns))

    for cid, ns in pick_inputs:
        unit_bytes = bytearray(0x28)
        struct.pack_into("<II", unit_bytes, 0x00, 1, cid)
        struct.pack_into("<II", unit_bytes, 0x20, 0xCAFEBABE, 0x11223344)
        add_case(
            {"family": "mon_rand_pick", "unit_va": UNIT_VA, "class_id": cid, "name_seed": ns},
            [
                f"w {UNIT_VA:08x} {unit_bytes.hex()}",
                f"d {UNIT_VA + 0x20:08x} 8",
            ],
            f"call {FN_MON_RAND_TRANSFORM_PICK:08x} {UNIT_VA:x} {ns:x}",
        )

    (out_dir / "cases.txt").write_text("\n".join(cases_lines) + "\n")
    (out_dir / "meta.json").write_text(json.dumps({"seed": seed, "cases": meta}, indent=2) + "\n")
    print(f"Generated {len(meta)} emulation cases into {out_dir}")


# ---------------------------------------------------------------------------
# Checking emulator output + negative mutation controls
# ---------------------------------------------------------------------------

def parse_emu_output(path: Path) -> tuple[dict[int, dict], list[str], list[str]]:
    results: dict[int, dict] = {}
    untraced_r: list[str] = []
    untraced_w: list[str] = []
    last_idx: int | None = None
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = line.split()
        tag = parts[0]
        if tag == "C":
            idx = int(parts[1])
            last_idx = idx
            if parts[3] == "OBS":
                pc = int(parts[4], 16)
                results[idx] = {"status": "OBS", "pc": pc, "dumps": {}}
            elif parts[3] == "STOP":
                results[idx] = {"status": "STOP", "line": line, "dumps": {}}
            else:
                kv = dict(p.split("=", 1) for p in parts[3:])
                results[idx] = {
                    "status": "RET",
                    "eax": int(kv["eax"], 16),
                    "edx": int(kv["edx"], 16),
                    "pop": int(kv["pop"]),
                    "dumps": {},
                }
        elif tag == "A" and last_idx is not None:
            results[last_idx]["stack"] = bytes.fromhex(parts[1])
        elif tag == "D" and last_idx is not None:
            results[last_idx]["dumps"][int(parts[1], 16)] = bytes.fromhex(parts[2])
        elif tag == "R":
            untraced_r.append(line)
        elif tag == "W":
            untraced_w.append(line)
    return results, untraced_r, untraced_w


def score_cases(meta: list[dict], results: dict[int, dict], **mut: bool) -> dict[str, list[int]]:
    mismatches: dict[str, list[int]] = {}
    for entry in meta:
        idx = entry["idx"]
        fam = entry["family"]
        res = results.get(idx)
        ok = False
        if res is None:
            ok = False
        elif fam == "dir_remap":
            kind, val = model_dir_remap(entry["facing"], entry["num_dirs"])
            if mut.get("dir_no_round") and kind == "ret":
                val = (entry["facing"] * entry["num_dirs"]) // 64
            if kind == "assert":
                if res["status"] == "OBS" and res["pc"] == OBS_FATAL_ASSERT:
                    arg0 = struct.unpack_from("<I", res["stack"], 4)[0]
                    ok = arg0 == val
            else:
                ok = res["status"] == "RET" and res["eax"] == val
        elif fam == "dir_snap":
            kind, val = model_dir_snap(entry["i"], entry["from"], entry["to"], entry["flag"])
            if kind == "assert":
                if res["status"] == "OBS" and res["pc"] == OBS_FATAL_ASSERT:
                    arg0 = struct.unpack_from("<I", res["stack"], 4)[0]
                    ok = arg0 == val
            else:
                ok = res["status"] == "RET" and (res["eax"] & 0xFF) == val
        elif fam == "cof_order":
            exp = model_cof_order_ptr(entry["cof_va"], entry["L"], entry["F"], entry["dir"], entry["frame"])
            if mut.get("cof_frame_major") and entry["cof_va"] != 0:
                # Wrong frame-major reading
                exp = (entry["cof_va"] + 0x1C + 9 * entry["L"] + entry["F"] + (entry["frame"] * 16 + entry["dir"]) * entry["L"]) & 0xFFFFFFFF
            ok = res["status"] == "RET" and res["eax"] == exp
        elif fam == "item_get_shift":
            exp = model_item_get_shift_map(
                entry["type"], entry["colour"], allow_3_4=mut.get("item_allow_3_4", False)
            )
            ok = res["status"] == "RET" and res["eax"] == exp
        elif fam == "item_pack_code":
            exp = model_item_pack_shift_code(entry["type"], entry["colour"])
            ok = res["status"] == "RET" and (res["eax"] & 0xFF) == exp
        elif fam == "item_from_code":
            exp = model_item_shift_map_from_code(
                entry["code"],
                allow_3_4=mut.get("item_allow_3_4", False),
                wrap_zero_to_8=not mut.get("item_no_wrap8", False),
            )
            ok = res["status"] == "RET" and res["eax"] == exp
        elif fam == "mon_palshift":
            kind, val = model_mon_palshift_get(
                entry["unit_va"],
                entry["unit_type"],
                entry["class_id"],
                entry["has_palshift_rec"],
                entry["palshift_idx"],
                entry["has_rand_transforms"],
                entry["local_blood_flag"],
                entry["mon_local_blood"],
                allow_slots_0_1_all=mut.get("mon_allow_01", False),
                ignore_greenblood=mut.get("mon_no_greenblood", False),
            )
            if kind == "assert":
                if res["status"] == "OBS" and res["pc"] == OBS_FATAL_ASSERT:
                    arg0 = struct.unpack_from("<I", res["stack"], 4)[0]
                    ok = arg0 == val
            else:
                ok = res["status"] == "RET" and res["eax"] == val
        elif fam == "mon_rand_pick":
            ret, nlo, nhi = model_mon_rand_transform_pick(
                entry["unit_va"],
                entry["class_id"],
                entry["name_seed"],
                plus_8_instead_of_9=mut.get("mon_plus_8", False),
            )
            if entry["unit_va"] == 0:
                ok = res["status"] == "RET" and res["eax"] == ret
            else:
                if res["status"] == "RET" and res["eax"] == ret:
                    dump = res["dumps"].get(UNIT_VA + 0x20, b"")
                    if len(dump) == 8:
                        dlo, dhi = struct.unpack("<II", dump)
                        ok = dlo == nlo and dhi == nhi
        if not ok:
            mismatches.setdefault(fam, []).append(idx)
    return mismatches


def check_run(out_dir: Path) -> int:
    meta_doc = json.loads((out_dir / "meta.json").read_text())
    meta = meta_doc["cases"]
    results, untraced_r, untraced_w = parse_emu_output(out_dir / "emu.out")

    lines: list[str] = []
    fam_counts: dict[str, int] = {}
    neg_assert_counts: dict[str, int] = {}
    for e in meta:
        fam_counts[e["family"]] = fam_counts.get(e["family"], 0) + 1
        if e.get("neg_assert"):
            neg_assert_counts[e["family"]] = neg_assert_counts.get(e["family"], 0) + 1

    mismatches = score_cases(meta, results)
    total_bad = sum(len(v) for v in mismatches.values())
    lines.append(f"total_cases={len(meta)} checked={len(results)} mismatches={total_bad}")
    lines.append(f"untraced_reads={len(untraced_r)} untraced_writes={len(untraced_w)}")
    for r in untraced_r[:10]:
        lines.append(f"  UNTRACED_R: {r}")
    for w in untraced_w[:10]:
        lines.append(f"  UNTRACED_W: {w}")
    for fam, cnt in fam_counts.items():
        bad = len(mismatches.get(fam, []))
        na = neg_assert_counts.get(fam, 0)
        lines.append(f"  family={fam:16s} cases={cnt:4d} neg_assert={na} mismatches={bad}")

    # Additional coverage check: mon_rand_pick hits all 30 residues and 9 clamped (>=30) outcomes
    rand_rets = [
        results[e["idx"]]["eax"]
        for e in meta
        if e["family"] == "mon_rand_pick" and e["unit_va"] != 0 and e["idx"] in results
    ]
    distinct_rets = sorted(set(rand_rets))
    clamped_cnt = sum(1 for r in rand_rets if r >= 30)
    lines.append(
        f"  mon_rand_pick_range=[{min(distinct_rets)}..{max(distinct_rets)}] "
        f"distinct={len(distinct_rets)}/30 outcomes_ge_30={clamped_cnt}/{len(rand_rets)}"
    )

    # Model-mutation negative controls (each single-rule flip must fail)
    mutations = [
        ("dir_no_round", {"dir_no_round": True}),
        ("cof_frame_major", {"cof_frame_major": True}),
        ("item_allow_3_4", {"item_allow_3_4": True}),
        ("item_no_wrap8", {"item_no_wrap8": True}),
        ("mon_allow_01", {"mon_allow_01": True}),
        ("mon_no_greenblood", {"mon_no_greenblood": True}),
        ("mon_plus_8", {"mon_plus_8": True}),
    ]
    mut_ok = True
    lines.append("negative_controls:")
    for name, kw in mutations:
        mm = score_cases(meta, results, **kw)
        nfail = sum(len(v) for v in mm.values())
        lines.append(f"  mutation={name:18s} mismatches={nfail} ({'PASS' if nfail > 0 else 'FAIL'})")
        if nfail == 0:
            mut_ok = False

    report = "\n".join(lines) + "\n"
    (out_dir / "check.txt").write_text(report)
    sys.stdout.write(report)

    # Write manifest.sha256 (one path base: out_dir; excludes itself)
    manifest_files = sorted(
        p.name for p in out_dir.iterdir() if p.is_file() and p.name != "manifest.sha256"
    )
    mlines = []
    for fname in manifest_files:
        h = hashlib.sha256((out_dir / fname).read_bytes()).hexdigest()
        mlines.append(f"{h}  {fname}")
    (out_dir / "manifest.sha256").write_text("\n".join(mlines) + "\n")

    if total_bad != 0 or untraced_r or untraced_w or not mut_ok or len(distinct_rets) != 30:
        return 1
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("--exe", default="workspace/install/app/game.exe")
    g.add_argument("--out-dir", required=True)
    g.add_argument("--seed", type=int, default=7820)
    c = sub.add_parser("check")
    c.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    if args.cmd == "generate":
        generate_cases(Path(args.exe), Path(args.out_dir), args.seed)
        return 0
    return check_run(Path(args.out_dir))


if __name__ == "__main__":
    raise SystemExit(main())
