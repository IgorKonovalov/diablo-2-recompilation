#!/usr/bin/env python3
"""ADR-0015 p-code emulation model, generator & checker for Plan 0080 Phase 2a & 2b
(run:2026-12-20-tooltips-automap-emu).

Covers 14 families across Item tooltips, SkillDesc tooltips, and AutoMap/.ma*:
  1. descpriority_cmp      (0x006379D0 -> ret): signed s16 ascending qsort comparator
  2. stat_eval_val         (0x004E4C50 -> ret / obs): ValShift arithmetic shift, op 2..5, blunt undead
  3. dgrp_check            (0x004E4CE0 -> ret): downward scan & lowest-ID isFirst gate
  4. item_format_stat_pre  (0x004E4D80 -> ret / obs 0x00413A40): bounds, dgrp suppression, dgrp/desc/sign/str lookup
  5. unicode_sprintf       (0x005269D0 -> ret): %d, %s, %% va_list-advance quirk (descfunc 11/14/15/16/19/24)
  6. stat_tod_unpack       (0x0065CA30 -> ret): time-of-day bitfield unpack & 360-deg triangle wave (descfunc 17/18)
  7. sd_elem_tables        (0x004E6F60, 0x004E6FB0 -> ret): element string ID & colour switches
  8. sd_mana_line          (0x004E85C0 -> ret / obs): mana formula, minmana floor, charges, fractional threshold
  9. sd_duration_radius    (0x004EDB30, 0x004E82A0, 0x004E83E0 -> ret / obs): duration & full/half radius math
 10. sd_descline_dispatch  (0x004EDEA0 -> ret / obs): real SkillDescCalcEval (0x00646D00->CALC_Eval) + descline switch
 11. sd_descatt_dispatch   (0x004EDA80 -> ret / obs): left/right skill -> g_DescattFuncs[1..5]
 12. am_name_parsers       (0x0061FC10, 0x0061FC80 -> ret / obs): all 36 LevelNames + all 20 TileNames + assert
 13. am_cell_find          (0x0061FFF0 -> ret): all 3,286 real AutoMap.txt rows + dedicated RNG_RangeB
 14. am_avl_and_tile       (0x00457B00, 0x00458440, 0x00458470, 0x00457CF0 -> ret): AVL LL/RR/LR/RL, cel-group
                           dedup vs tiebreak, 6-byte .ma* serialization, end-to-end tile reveal + y+=24 shift

Usage:
  python3 -I tools/tooltips_model.py build <merged_root> <game_exe> <out_dir>
  python3 -I tools/tooltips_model.py check <merged_root> <out_dir> <emu_out>
"""
import csv
import json
import os
import struct
import sys

# ---------------------------------------------------------------------------
# Game.exe addresses (image base 0x00400000)
# ---------------------------------------------------------------------------
FN_DESCPRIO_CMP = 0x006379D0
FN_EVAL_STAT_VAL = 0x004E4C50
FN_CHECK_DGRP = 0x004E4CE0
FN_FORMAT_STAT = 0x004E4D80
FN_UNICODE_SPRINTF = 0x005269D0
FN_STAT_TOD_UNPACK = 0x0065CA30

FN_SD_ELEM_STR = 0x004E6F60
FN_SD_ELEM_COLOR = 0x004E6FB0
FN_SD_MANA_LINE = 0x004E85C0
FN_SD_DURATION = 0x004EDB30
FN_SD_RADIUS_FULL = 0x004E82A0
FN_SD_RADIUS_HALF = 0x004E83E0
FN_SD_DESCLINE = 0x004EDEA0
FN_SD_DESCATT = 0x004EDA80

FN_AM_LEVEL_NAME = 0x0061FC10
FN_AM_TILE_NAME = 0x0061FC80
FN_AM_FIND_CELL = 0x0061FFF0
FN_AM_INSERT_CELL = 0x00457B00
FN_AM_ADD_TILE = 0x00457CF0
FN_AM_MEASURE_UNSAVED = 0x00458440
FN_AM_SERIALIZE_UNSAVED = 0x00458470

# Observe boundaries (ADR-0021)
OBS_VSNPRINTF = 0x00413A40           # from ITEMDESC_FormatStat before CRT _vsnprintf -> GetLastError
OBS_GET_UNIT_STAT = 0x00625480       # from ITEMDESC_EvalStatVal op 2..5 valid base
OBS_ITEM_IS_TYPE = 0x00629BB0        # from ITEMDESC_EvalStatVal stat 0x7A item
OBS_FOG_ASSERT = 0x00408090          # from AUTOMAP_ParseLevelName/TileName invalid name
OBS_SD_CHARGES = 0x004E84F0          # from SKILLDESC_FormatManaLine charges != 0
OBS_SD_INT_LINE = 0x004E79E0         # from SKILLDESC_FormatManaLine / descline 4,5
OBS_SD_FRAC_LINE = 0x004E7B90        # from SKILLDESC_FormatManaLine
OBS_SD_FIXED_LINE = 0x004E7A90       # from SKILLDESC_FormatManaLine / descline 60,61
OBS_SD_VAL_STR = 0x004E7C30          # from descline 6,7
OBS_SD_PCT_LINE = 0x004E7E70         # from descline 2,3
OBS_SD_DUR_INT = 0x004E73E0          # from SKILLDESC_FormatDuration tenths == 0
OBS_SD_DUR_FRAC = 0x004E7430         # from SKILLDESC_FormatDuration tenths != 0
OBS_SD_RAD_FULL_FRAC = 0x004E8321    # call [wsprintfA] "%d.%d" in 0x004E82A0
OBS_SD_RAD_FULL_INT = 0x004E8340     # call [wsprintfA] "%d" in 0x004E82A0
OBS_SD_RAD_HALF_FRAC = 0x004E845F    # call [wsprintfA] "%d.%d" in 0x004E83E0
OBS_SD_RAD_HALF_INT = 0x004E847E     # call [wsprintfA] "%d" in 0x004E83E0
OBS_DESCATT_1 = 0x004E9000
OBS_DESCATT_2 = 0x004E9510
OBS_DESCATT_3 = 0x004E9590
OBS_DESCATT_4 = 0x004E95C0
OBS_DESCATT_5 = 0x004E9040

GUARD_EXIT = 0x00681E09

# Globals in Game.exe
G_PDATATABLES = 0x00744304
G_PCLIENT_PLAYER = 0x007A6A70
G_PCLIENT_ACT = 0x007A0634
G_PSTRING_TBL = 0x008829B4
G_PSTRING_PTRS = 0x008829B8
G_PPATCH_PTRS = 0x008829BC
G_PEXP_PTRS = 0x008829C0
G_PPATCH_TBL = 0x008829D0
G_PEXP_TBL = 0x008829D4

G_AM_LEVEL_DEF = 0x0096C890
G_MAX_SLVL_TBL = 0x0096C8A8
G_AM_RANGES = 0x0096C8D0
G_AM_ROWS = 0x0096CA28
G_AM_ROW_COUNT = 0x0096CA2C
G_AM_PSEED = 0x00744504              # POINTER to {u32 lo, u32 hi}!
G_AM_CEL_GROUP = 0x007A3150
G_AM_SAVE_CURSOR = 0x007A5154
G_AM_SLAB_HEAD = 0x007A5158
G_AM_ALLOC_COUNT = 0x007A515C

# Read-only image slices declared as const (so jump tables & static data reads are traced cleanly)
IMAGE_CONST_SLICES = [
    ("jt_elem_str", 0x004E6F94, 24),
    ("jt_elem_col", 0x004E6FDC, 20),
    ("jt_descline", 0x004EEDC8, 300),
    ("jt_usprintf", 0x00526C6C, 160),
    ("jt_calc_eval", 0x006C1160, 128),
    ("g_exp_flag", 0x006CE270, 4),
    ("am_lvl_names", 0x006E7D50, 36 * 16),
    ("am_tile_names", 0x006E7F90, 20 * 8),
    ("g_descatt_tbl", 0x0072D7F8, 36 * 4),
    ("g_utf8_tbl", 0x007309B8, 24),
    ("g_calc_nfuncs", 0x007457AC, 4),
    ("g_sec_cookie", 0x00749DE0, 4),
]

# ---------------------------------------------------------------------------
# Scratch memory layout (outside image 0x00400000..0x00A00000 and stack)
# ---------------------------------------------------------------------------
ADDR_DATATABLES = 0x10000000
ADDR_ISC_TABLE = 0x10002000
ADDR_SKILLS = 0x1000A000
ADDR_SKILLDESC = 0x1000D000
ADDR_LEVELDEF = 0x10013000
ADDR_MAX_SLVL = 0x10014000
ADDR_SD_CODE = 0x10015000

ADDR_TBL_BASE = 0x10020000
ADDR_TBL_BASE_PTRS = 0x10028000
ADDR_TBL_PATCH = 0x10030000
ADDR_TBL_PATCH_PTRS = 0x10038000
ADDR_TBL_EXP = 0x10040000
ADDR_TBL_EXP_PTRS = 0x10048000
ADDR_WSTR_POOL = 0x10050000

ADDR_AM_ROWS = 0x10080000

# Per-case scratch buffers
ADDR_OUT_WBUF = 0x10100000
ADDR_CASE_A = 0x10101000
ADDR_CASE_B = 0x10102000
ADDR_CASE_C = 0x10103000
ADDR_CASE_D = 0x10104000
ADDR_CASE_E = 0x10105000
ADDR_AM_SEED = 0x10106000
ADDR_AM_SLAB = 0x10110000
ADDR_AM_SER_OUT = 0x10120000

# ---------------------------------------------------------------------------
# Static tables mirrored from Game.exe
# ---------------------------------------------------------------------------
AM_LEVEL_NAMES = [
    "None", "1 Town", "1 Wilderness", "1 Cave", "1 Crypt", "1 Monestary",
    "1 Courtyard", "1 Barracks", "1 Jail", "1 Cathedral", "1 Catacombs",
    "1 Tristram", "2 Town", "2 Sewer", "2 Harem", "2 Basement", "2 Desert",
    "2 Tomb", "2 Lair", "2 Arcane", "3 Town", "3 Jungle", "3 Kurast",
    "3 Spider", "3 Dungeon", "3 Sewer", "4 Town", "4 Mesa", "4 Lava",
    "5 Town", "5 Siege", "5 Barricade", "5 Temple", "5 Ice", "5 Baal",
    "5 Lava",
]
AM_TILE_NAMES = [
    "fl", "wl", "wr", "wtlr", "wtll", "wtr", "wbl", "wbr", "wld", "wrd",
    "wle", "wre", "co", "sh", "tr", "rf", "ld", "rd", "fd", "fi",
]
AM_CEL_GROUP_PAIRS = [
    (0, 0), (1, 0), (2, 0), (3, 0), (6, 1), (7, 1), (8, 1), (11, 2), (12, 2),
    (13, 3), (14, 3), (20, 4), (38, 4), (21, 5), (39, 5), (46, 6), (47, 6),
    (48, 6), (49, 6), (51, 7), (52, 7), (53, 7), (54, 7), (60, 8), (70, 8),
    (61, 9), (71, 9), (120, 10), (169, 10), (171, 10), (121, 11), (170, 11),
    (172, 11), (257, 12), (258, 12), (259, 12), (266, 13), (267, 13),
    (337, 14), (338, 14), (472, 15), (473, 15), (474, 15), (475, 15),
    (520, 16), (521, 16), (522, 16), (533, 17), (534, 17),
]

ELEM_STR_IDS = {1: 0x10A1, 2: 0x10A3, 3: 0x10C3, 4: 0x10A2, 5: 0x10A4, 6: 0x0DC4}
ELEM_COLORS = {1: 1, 2: 9, 3: 3, 4: 3, 5: 2}

SYNTH_STRINGS = {
    0x0F9B: " ",
    0x0F9E: "\n",
    0x0FA1: "%",
    0x0FA2: "+",
    0x1506: "",
    100: "to Strength",
    101: "Penalty Strength",
    102: "All Attributes",
    103: "All Resistances +%d",
    104: "Enhanced Damage",
    105: "Defense",
    108: "Fire Resist",
    113: "Life",
    114: "Mana",
    136: "Fire Bolt",
    137: "Teleport",
    138: "Fanaticism",
    141: "Mana Cost: ",
    142: "Duration: ",
    143: "Radius: ",
}


def _s32(x):
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x & 0x80000000 else x


def _s16(x):
    x &= 0xFFFF
    return x - 0x10000 if x & 0x8000 else x


def _c_div(a, b):
    q = abs(a) // abs(b)
    return -q if (a < 0) ^ (b < 0) else q


def _c_mod(a, b):
    return a - _c_div(a, b) * b


def _rng_range_b(lo, hi, n):
    if n < 1:
        return 0, lo, hi
    prod = (lo & 0xFFFFFFFF) * 0x6AC690C5 + (hi & 0xFFFFFFFF)
    new_lo = prod & 0xFFFFFFFF
    new_hi = (prod >> 32) & 0xFFFFFFFF
    if (n & (n - 1)) == 0:
        return (n - 1) & new_lo, new_lo, new_hi
    return new_lo % n, new_lo, new_hi


def _read_utf16z(raw_bytes):
    chars = []
    for i in range(0, len(raw_bytes) - 1, 2):
        u = struct.unpack_from("<H", raw_bytes, i)[0]
        if u == 0:
            break
        chars.append(chr(u))
    return "".join(chars)


def _pe_extract_va(exe_bytes, va, size):
    pe = struct.unpack_from("<I", exe_bytes, 0x3C)[0]
    nsec = struct.unpack_from("<H", exe_bytes, pe + 6)[0]
    opt = struct.unpack_from("<H", exe_bytes, pe + 20)[0]
    off = pe + 24 + opt
    for i in range(nsec):
        _, _, rva, rsz, rptr = struct.unpack_from("<8sIIII", exe_bytes, off + i * 40)
        sva = 0x400000 + rva
        if sva <= va and va + size <= sva + rsz:
            fo = rptr + (va - sva)
            return exe_bytes[fo:fo + size]
    raise ValueError(f"VA {va:#x}+{size} not inside any PE section")


# ---------------------------------------------------------------------------
# Real AutoMap.txt loader (mirrors 0x0061FCF0)
# ---------------------------------------------------------------------------
def load_real_automap(merged_root):
    excel_dir = os.path.join(merged_root, "data", "global", "excel")
    path = None
    for fn in os.listdir(excel_dir):
        if fn.lower() == "automap.txt":
            path = os.path.join(excel_dir, fn)
            break
    if not path:
        raise FileNotFoundError(f"AutoMap.txt not found under {excel_dir}")
    lvl_map = {name: i for i, name in enumerate(AM_LEVEL_NAMES)}
    tile_map = {name: i for i, name in enumerate(AM_TILE_NAMES)}

    rows = []
    ranges = [[-1, -1] for _ in range(36)]
    with open(path, newline="", encoding="latin-1") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            ln = r["LevelName"].strip()
            if ln == "Expansion":
                continue
            idx = len(rows)
            tn = r["TileName"].strip()
            lt = 0 if (not ln or ln == "0") else lvl_map[ln]
            tt = 0 if (not tn or tn == "0") else tile_map[tn]
            style = int(r["Style"]) if r["Style"].strip() else 0
            sseq = int(r["StartSequence"]) if r["StartSequence"].strip() else 0
            eseq = int(r["EndSequence"]) if r["EndSequence"].strip() else 0
            cels = [int(r[f"Cel{k}"]) if r[f"Cel{k}"].strip() else -1 for k in range(1, 5)]
            ncels = 0
            for c in cels:
                if c == -1:
                    break
                ncels += 1
            rows.append((lt, tt, style & 0xFF, sseq & 0xFF, eseq & 0xFF, cels, ncels))
            if lt < 36:
                if ranges[lt][0] == -1:
                    ranges[lt][0] = idx
                ranges[lt][1] = idx + 1
    return rows, ranges


def model_automap_find_cell(rows, ranges, seed_lo, seed_hi, level_type, tile_type, style, seq,
                            neg_excl_end=False):
    if level_type == 0:
        return -1, seed_lo, seed_hi
    start, end = ranges[level_type]
    if start == -1:
        return -1, seed_lo, seed_hi
    for i in range(start, end):
        lt, tt, rstyle, rsseq, reseq, cels, ncels = rows[i]
        if lt != level_type or tt != tile_type:
            continue
        if rstyle != 0xFF and rstyle != (style & 0xFF):
            continue
        if rsseq != 0xFF:
            if neg_excl_end:
                if not (rsseq <= (seq & 0xFF) < reseq):
                    continue
            else:
                if not (rsseq <= (seq & 0xFF) <= reseq):
                    continue
        pick, seed_lo, seed_hi = _rng_range_b(seed_lo, seed_hi, ncels)
        return cels[pick], seed_lo, seed_hi
    return -1, seed_lo, seed_hi


# ---------------------------------------------------------------------------
# Synthetic tables
# ---------------------------------------------------------------------------
def build_synth_tbls():
    wstr_pool = bytearray()
    wstr_addrs = {}

    def intern(s):
        if s not in wstr_addrs:
            wstr_addrs[s] = ADDR_WSTR_POOL + len(wstr_pool)
            wstr_pool.extend(s.encode("utf-16-le") + b"\x00\x00")
        return wstr_addrs[s]

    def make_one(n_idx, entries):
        slots = ["?"]
        idx_to_slot = [0] * n_idx
        for rel_idx, text in sorted(entries.items()):
            if 0 <= rel_idx < n_idx:
                idx_to_slot[rel_idx] = len(slots)
                slots.append(text)
        n_nodes = len(slots)
        file_size = 21 + 2 * n_idx + 17 * n_nodes
        hdr = bytearray(21)
        struct.pack_into("<H", hdr, 2, n_idx)
        struct.pack_into("<I", hdr, 4, n_nodes)
        struct.pack_into("<I", hdr, 17, file_size)
        idx_bytes = b"".join(struct.pack("<H", s) for s in idx_to_slot)
        nodes = bytearray()
        ptrs = bytearray()
        for text in slots:
            node = bytearray(17)
            node[0] = 1
            nodes.extend(node)
            ptrs.extend(struct.pack("<I", intern(text)))
        return bytes(hdr) + idx_bytes + bytes(nodes), bytes(ptrs)

    base_e = {k: v for k, v in SYNTH_STRINGS.items() if k < 10000}
    patch_e = {k - 10000: v for k, v in SYNTH_STRINGS.items() if 10000 <= k < 20000}
    exp_e = {k - 20000: v for k, v in SYNTH_STRINGS.items() if k >= 20000}

    t_base, p_base = make_one(6000, base_e)
    t_patch, p_patch = make_one(2000, patch_e)
    t_exp, p_exp = make_one(2000, exp_e)
    return t_base, p_base, t_patch, p_patch, t_exp, p_exp, bytes(wstr_pool), wstr_addrs


def build_synth_isc_table():
    rows = [dict(valshift=0, descfunc=0, descval=0, descstrpos=0x1506, descstrneg=0x1506,
                 descstr2=0x1506, dgrp=0, dgrpfunc=0, dgrpval=0, dgrpstrpos=0x1506,
                 dgrpstrneg=0x1506, dgrpstr2=0x1506, op=0, op_param=0, op_base=0xFFFF)
            for _ in range(64)]
    for sid in (0, 1, 2, 3):
        rows[sid].update(descfunc=1, descval=1, descstrpos=100, descstrneg=101,
                         dgrp=1, dgrpfunc=1, dgrpval=1, dgrpstrpos=102, dgrpstrneg=101)
    for sid in (39, 41, 43, 45):
        rows[sid].update(descfunc=4, descval=2, descstrpos=108, descstrneg=108,
                         dgrp=2, dgrpfunc=19, dgrpval=0, dgrpstrpos=103, dgrpstrneg=103)
    rows[10].update(descfunc=1, descval=1, descstrpos=100, descstrneg=101)
    rows[59].update(valshift=8, descfunc=1, descval=1, descstrpos=113, descstrneg=113)
    rows[60].update(valshift=1, op=2, op_param=3, op_base=0xFFFF, descfunc=1, descval=1, descstrpos=100)
    rows[61].update(valshift=0, op=2, op_param=3, op_base=10, descfunc=1, descval=1, descstrpos=100)

    buf = bytearray(len(rows) * 0x144)
    for sid, r in enumerate(rows):
        base = sid * 0x144
        buf[base + 0x18] = r["valshift"]
        buf[base + 0x36] = r["descfunc"]
        buf[base + 0x37] = r["descval"]
        struct.pack_into("<HHH", buf, base + 0x38, r["descstrpos"], r["descstrneg"], r["descstr2"])
        struct.pack_into("<HBBHHH", buf, base + 0x3E,
                         r["dgrp"], r["dgrpfunc"], r["dgrpval"],
                         r["dgrpstrpos"], r["dgrpstrneg"], r["dgrpstr2"])
        struct.pack_into("<BBH", buf, base + 0x54, r["op"], r["op_param"], r["op_base"])
    return bytes(buf), rows


def build_synth_support_tables():
    sd_consts = [0, 1, 5, 6, 10, 12, 25, 37, 42, 75, 128, 384]
    sd_code = bytearray()
    sd_code_off = {}
    for val in sd_consts:
        sd_code_off[val] = len(sd_code)
        sd_code.extend(struct.pack("<BiB", 0x09, val, 0x00))

    skills = bytearray(12 * 0x23C)
    skill_specs = [
        (0, 1, 1, 8, 5, 1, 0),    # Fire Bolt
        (1, 1, 1, 8, 24, -1, 1),  # Teleport (minmana floor)
        (2, 3, 0, 8, 0, 0, 2),    # Fanaticism (0 mana)
        (3, 0, 4, 6, 8, 2, 3),    # Fractional mana (manashift=6, minmana=4)
        (4, 1, 0, 8, 10, 2, 4),   # descatt 1
        (5, 1, 0, 8, 10, 2, 5),   # descatt 2
        (6, 1, 0, 8, 10, 2, 6),   # descatt 3
        (7, 1, 0, 8, 10, 2, 7),   # descatt 4
        (8, 1, 0, 8, 10, 2, 8),   # descatt 5
        (9, 1, 0, 8, 10, 2, 9),   # descatt 0
        (10, 1, 0, 8, 10, 2, 10), # descatt 6 (null)
        (11, 1, 0, 8, 10, 2, 11), # descline harness
    ]
    for sid, cc, minm, msh, m, lm, sd in skill_specs:
        b = sid * 0x23C
        struct.pack_into("<h", skills, b + 0x00, sid)
        struct.pack_into("<b", skills, b + 0x0C, cc)
        struct.pack_into("<hhhh", skills, b + 0x186, minm, msh, m, lm)
        struct.pack_into("<h", skills, b + 0x194, sd)

    sdesc = bytearray(12 * 0x120)
    for idx in range(12):
        b = idx * 0x120
        struct.pack_into("<H", sdesc, b + 0x08, 136)
        struct.pack_into("<H", sdesc, b + 0x10, 141)
    for idx, da in [(4, 1), (5, 2), (6, 3), (7, 4), (8, 5), (9, 0), (10, 6)]:
        struct.pack_into("<H", sdesc, idx * 0x120 + 0x14, da)

    # Row 11: 17 descline slots covering stock-used + unused + OOB arms
    dl_slots = [
        (0, 1, 141, 0x1506, 5, 0),      # 1: mana
        (1, 2, 104, 105, 42, 0),        # 2: +N%
        (2, 3, 104, 105, 42, 0),        # 3: N%
        (3, 4, 100, 0x1506, 42, 0),     # 4: +N
        (4, 5, 100, 0x1506, 42, 0),     # 5: N
        (5, 6, 100, 105, 42, 0),        # 6: +N textb
        (6, 7, 100, 105, 42, 0),        # 7: N textb
        (7, 12, 142, 0x1506, 37, 0),    # 12: duration unsigned (37 frames -> 1.4s)
        (8, 19, 143, 0x1506, 6, 0),     # 19: full radius (6 -> 4)
        (9, 37, 143, 0x1506, 5, 0),     # 37: half radius (5 -> 1.6)
        (10, 57, 142, 0x1506, 25, 0),   # 57: duration signed (25 frames -> 1s)
        (11, 60, 113, 105, 384, 0),     # 60: UNUSED fixed-point 256th (signed)
        (12, 61, 113, 105, 384, 0),     # 61: fixed-point 256th (unsigned)
        (13, 73, 114, 105, 128, 0),     # 73: calcb==0 guard -> returns 0
        (14, 0, 100, 0x1506, 1, 0),     # 0: OOB -> ret 0
        (15, 76, 100, 0x1506, 1, 0),    # 76: OOB -> ret 0
        (16, 255, 100, 0x1506, 1, 0),   # 255: OOB -> ret 0
    ]
    b11 = 11 * 0x120
    for slot, dl, ta, tb, ca, cb in dl_slots:
        sdesc[b11 + 0x42 + slot] = dl
        struct.pack_into("<H", sdesc, b11 + 0x54 + slot * 2, ta)
        struct.pack_into("<H", sdesc, b11 + 0x76 + slot * 2, tb)
        struct.pack_into("<I", sdesc, b11 + 0x98 + slot * 4, sd_code_off[ca])
        struct.pack_into("<I", sdesc, b11 + 0xDC + slot * 4, sd_code_off[cb])

    lvldef = bytearray(16 * 0x9C)
    for lid, lt in [(1, 1), (2, 2), (3, 3), (4, 12), (5, 29)]:
        struct.pack_into("<I", lvldef, lid * 0x9C + 0x34, lt)
    max_slvl = struct.pack("<7I", 99, 99, 99, 99, 99, 99, 99)

    dt = bytearray(0x1000)
    struct.pack_into("<II", dt, 0x4C, ADDR_SD_CODE, len(sd_code))
    struct.pack_into("<I", dt, 0xB8C, ADDR_SKILLDESC)
    struct.pack_into("<I", dt, 0xB94, 12)
    struct.pack_into("<I", dt, 0xB98, ADDR_SKILLS)
    struct.pack_into("<I", dt, 0xBA0, 12)
    struct.pack_into("<I", dt, 0xBCC, ADDR_ISC_TABLE)
    struct.pack_into("<I", dt, 0xBD4, 64)
    struct.pack_into("<I", dt, 0xC5C, 16)
    struct.pack_into("<II", dt, 0xC6C, 6, 0x3F)

    return {
        "datatables": bytes(dt),
        "skills": bytes(skills),
        "skilldesc": bytes(sdesc),
        "leveldef": bytes(lvldef),
        "max_slvl": max_slvl,
        "sd_code": bytes(sd_code),
        "dl_slots": dl_slots,
        "skill_specs": skill_specs,
    }


# ---------------------------------------------------------------------------
# Independent Python Models
# ---------------------------------------------------------------------------
def model_descprio_cmp(prio_a, prio_b, neg_unsigned=False):
    if neg_unsigned:
        a, b = prio_a & 0xFFFF, prio_b & 0xFFFF
    else:
        a, b = _s16(prio_a), _s16(prio_b)
    if a < b:
        return 0xFFFFFFFF
    return 1 if a != b else 0


def model_eval_stat_val(isc_rows, stat_id, raw_val, item_type, neg_lshift=False):
    r = isc_rows[stat_id]
    op = r["op"]
    if 2 <= op <= 5:
        base = r["op_base"]
        if base >= len(isc_rows):
            return ("ret", 0)
        return ("obs", OBS_GET_UNIT_STAT, base)
    vs = r["valshift"]
    if neg_lshift:
        val = (raw_val & 0xFFFFFFFF) >> vs
    else:
        val = _s32(raw_val) >> vs
    if stat_id == 0x7A and item_type == 4:
        return ("obs", OBS_ITEM_IS_TYPE, 0x39)
    return ("ret", val & 0xFFFFFFFF)


def model_dgrp_check(isc_rows, stat_vals, stat_id, eval_val, neg_upward=False):
    rec = isc_rows[stat_id]
    dgrp = rec["dgrp"]
    if dgrp == 0:
        return 0, None
    is_first = 1
    order = range(len(isc_rows)) if neg_upward else range(len(isc_rows) - 1, -1, -1)
    for i in order:
        if isc_rows[i]["dgrp"] != dgrp:
            continue
        is_first = 1 if i == stat_id else 0
        raw = stat_vals.get(i, 0)
        v = _s32(raw) >> isc_rows[i]["valshift"]
        if v != _s32(eval_val):
            return 0, is_first
    return 1, is_first


def model_unicode_sprintf(fmt, args, neg_no_pct_advance=False):
    """Exact model of UNICODE_Sprintf@0x005269D0, including %% advancing va_list."""
    out = []
    i = 0
    ai = 0
    while i < len(fmt):
        if fmt[i] == "%" and i + 1 < len(fmt):
            c = fmt[i + 1]
            if c == "%":
                out.append("%")
                if not neg_no_pct_advance:
                    ai += 1
            elif c == "d":
                out.append(str(_s32(args[ai])))
                ai += 1
            elif c == "u":
                out.append(str(args[ai] & 0xFFFFFFFF))
                ai += 1
            elif c == "s":
                out.append(str(args[ai]))
                ai += 1
            else:
                out.append("%" + c)
            i += 2
        else:
            out.append(fmt[i])
            i += 1
    return "".join(out)


def model_stat_tod_unpack(packed_val, cur_time, neg_no_bias=False):
    """Exact model of 0x0065CA30 (time-of-day stat bitfield unpacker for descfunc 17/18)."""
    period = packed_val & 3
    bias = 0 if neg_no_bias else 256
    vmin = ((packed_val >> 2) & 0x3FF) - bias
    vmax = ((packed_val >> 12) & 0x3FF) - bias
    diff = abs(cur_time - period * 90)
    step = _c_div(diff + 7, 15) * 15
    deg = max(0, step)
    if deg >= 359:
        deg = 360 - 359
    elif deg > 180:
        deg = 360 - deg
    # eax = vmax - ((vmax - vmin) * deg) / 180
    delta = _c_div((vmax - vmin) * deg, 180)
    cur_val = vmax - delta
    return cur_val, period, vmin, vmax


def model_mana_line(skill_spec, slvl, charges, calca, neg_no_floor=False):
    _, _, minmana, manashift, mana, lvlmana, _ = skill_spec
    if mana == 0 and lvlmana == 0:
        return ("ret", 0)
    if charges != 0:
        return ("obs", OBS_SD_CHARGES, {"charges": charges})
    cost = ((slvl - 1) * lvlmana + mana) << manashift
    floor_v = minmana << 8
    if not neg_no_floor and floor_v > cost:
        cost = floor_v
    if manashift != 8 and (lvlmana << manashift) <= 256 and cost <= 6400:
        if calca <= 10:
            rem = _c_mod(cost, 256)
            tenths = _c_div(rem * 10, 256)
            whole = _c_div(cost, 256)
            return ("obs", OBS_SD_FRAC_LINE, {"eax": whole, "ecx": tenths})
        return ("obs", OBS_SD_FIXED_LINE, {"eax": 141, "arg_scale": calca})
    return ("obs", OBS_SD_INT_LINE, {"ecx": cost >> 8})


def model_duration(frames, neg_round=False):
    secs = _c_div(frames, 25)
    rem = frames - secs * 25
    tenths = _c_div(rem * 10 + 12, 25) if neg_round else _c_div(rem * 10, 25)
    if secs == 0 and tenths == 0:
        return ("ret", 0)
    if tenths != 0:
        return ("obs", OBS_SD_DUR_FRAC, {"eax": secs, "ecx": tenths})
    return ("obs", OBS_SD_DUR_INT, {"eax": secs})


def model_radius(val, half=False):
    mul = 10 if half else 20
    q = _c_div(val * mul, 3)
    whole = _c_div(q, 10)
    tenths = q - whole * 10
    if whole < 1:
        whole = 1
    if half:
        if tenths != 0:
            return ("obs", OBS_SD_RAD_HALF_FRAC, {"whole": whole, "tenths": tenths})
        return ("obs", OBS_SD_RAD_HALF_INT, {"whole": whole})
    if tenths != 0:
        return ("obs", OBS_SD_RAD_FULL_FRAC, {"whole": whole, "tenths": tenths})
    return ("obs", OBS_SD_RAD_FULL_INT, {"whole": whole})


# ---------------------------------------------------------------------------
# Case generation
# ---------------------------------------------------------------------------
def build_all(merged_root, game_exe, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with open(game_exe, "rb") as f:
        exe_bytes = f.read()

    am_rows, am_ranges = load_real_automap(merged_root)
    t_base, p_base, t_patch, p_patch, t_exp, p_exp, wstr_pool, wstr_addrs = build_synth_tbls()
    isc_bytes, isc_rows = build_synth_isc_table()
    sup = build_synth_support_tables()

    am_rows_bin = bytearray()
    for lt, tt, st, ss, es, cels, nc in am_rows:
        am_rows_bin.extend(struct.pack("<iiBBBBiiiii", lt, tt, st, ss, es, 0,
                                       cels[0], cels[1], cels[2], cels[3], nc))
    am_ranges_bin = b"".join(struct.pack("<ii", lo, hi) for lo, hi in am_ranges)
    cel_groups = [-1] * 2048
    for c, g in AM_CEL_GROUP_PAIRS:
        cel_groups[c] = g
    am_cg_bin = struct.pack("<2048i", *cel_groups)

    blobs = {
        "datatables.bin": sup["datatables"],
        "isc_table.bin": isc_bytes,
        "skills.bin": sup["skills"],
        "skilldesc.bin": sup["skilldesc"],
        "leveldef.bin": sup["leveldef"],
        "max_slvl.bin": sup["max_slvl"],
        "sd_code.bin": sup["sd_code"],
        "tbl_base.bin": t_base,
        "tbl_base_ptrs.bin": p_base,
        "tbl_patch.bin": t_patch,
        "tbl_patch_ptrs.bin": p_patch,
        "tbl_exp.bin": t_exp,
        "tbl_exp_ptrs.bin": p_exp,
        "wstr_pool.bin": wstr_pool,
        "am_rows.bin": bytes(am_rows_bin),
        "am_ranges.bin": am_ranges_bin,
        "am_cel_groups.bin": am_cg_bin,
    }
    for name, va, sz in IMAGE_CONST_SLICES:
        blobs[f"img_{name}.bin"] = _pe_extract_va(exe_bytes, va, sz)

    for fn, data in blobs.items():
        with open(os.path.join(out_dir, fn), "wb") as f:
            f.write(data)

    def p(fn):
        return os.path.abspath(os.path.join(out_dir, fn))

    spec_lines = [
        "# Plan 0080 Phase 2a & 2b emulation memory specification",
        f"const load {ADDR_DATATABLES:08x} {p('datatables.bin')}",
        f"const load {ADDR_ISC_TABLE:08x} {p('isc_table.bin')}",
        f"const load {ADDR_SKILLS:08x} {p('skills.bin')}",
        f"const load {ADDR_SKILLDESC:08x} {p('skilldesc.bin')}",
        f"const load {ADDR_LEVELDEF:08x} {p('leveldef.bin')}",
        f"const load {ADDR_MAX_SLVL:08x} {p('max_slvl.bin')}",
        f"const load {ADDR_SD_CODE:08x} {p('sd_code.bin')}",
        f"const load {ADDR_TBL_BASE:08x} {p('tbl_base.bin')}",
        f"const load {ADDR_TBL_BASE_PTRS:08x} {p('tbl_base_ptrs.bin')}",
        f"const load {ADDR_TBL_PATCH:08x} {p('tbl_patch.bin')}",
        f"const load {ADDR_TBL_PATCH_PTRS:08x} {p('tbl_patch_ptrs.bin')}",
        f"const load {ADDR_TBL_EXP:08x} {p('tbl_exp.bin')}",
        f"const load {ADDR_TBL_EXP_PTRS:08x} {p('tbl_exp_ptrs.bin')}",
        f"const load {ADDR_WSTR_POOL:08x} {p('wstr_pool.bin')}",
        f"const load {ADDR_AM_ROWS:08x} {p('am_rows.bin')}",
        f"const load {G_AM_RANGES:08x} {p('am_ranges.bin')}",
        f"const load {G_AM_CEL_GROUP:08x} {p('am_cel_groups.bin')}",
    ]
    for name, va, _ in IMAGE_CONST_SLICES:
        spec_lines.append(f"const load {va:08x} {p(f'img_{name}.bin')}")
    spec_lines.extend([
        f"const dword {G_PDATATABLES:08x} {ADDR_DATATABLES:08x}",
        f"const dword {G_PCLIENT_ACT:08x} 00000000",
        f"const dword {G_PSTRING_TBL:08x} {ADDR_TBL_BASE:08x}",
        f"const dword {G_PSTRING_PTRS:08x} {ADDR_TBL_BASE_PTRS:08x}",
        f"const dword {G_PPATCH_TBL:08x} {ADDR_TBL_PATCH:08x}",
        f"const dword {G_PPATCH_PTRS:08x} {ADDR_TBL_PATCH_PTRS:08x}",
        f"const dword {G_PEXP_TBL:08x} {ADDR_TBL_EXP:08x}",
        f"const dword {G_PEXP_PTRS:08x} {ADDR_TBL_EXP_PTRS:08x}",
        f"const dword {G_AM_LEVEL_DEF:08x} {ADDR_LEVELDEF:08x}",
        f"const dword {G_MAX_SLVL_TBL:08x} {ADDR_MAX_SLVL:08x}",
        f"const dword {G_AM_ROWS:08x} {ADDR_AM_ROWS:08x}",
        f"const dword {G_AM_ROW_COUNT:08x} {len(am_rows):08x}",
        f"const dword {G_AM_PSEED:08x} {ADDR_AM_SEED:08x}",
        # Mutable globals reset every case
        f"dword {G_PCLIENT_PLAYER:08x} 00000000",
        f"bytes {ADDR_AM_SEED:08x} 0000000000000000",
        f"dword {G_AM_SAVE_CURSOR:08x} {ADDR_AM_SER_OUT:08x}",
        f"dword {G_AM_SLAB_HEAD:08x} {ADDR_AM_SLAB:08x}",
        f"dword {G_AM_ALLOC_COUNT:08x} 00000000",
        f"guard {GUARD_EXIT:08x}",
    ])
    for obs in [
        OBS_VSNPRINTF, OBS_GET_UNIT_STAT, OBS_ITEM_IS_TYPE, OBS_FOG_ASSERT,
        OBS_SD_CHARGES, OBS_SD_INT_LINE, OBS_SD_FRAC_LINE, OBS_SD_FIXED_LINE,
        OBS_SD_VAL_STR, OBS_SD_PCT_LINE, OBS_SD_DUR_INT, OBS_SD_DUR_FRAC,
        OBS_SD_RAD_FULL_FRAC, OBS_SD_RAD_FULL_INT, OBS_SD_RAD_HALF_FRAC, OBS_SD_RAD_HALF_INT,
        OBS_DESCATT_1, OBS_DESCATT_2, OBS_DESCATT_3, OBS_DESCATT_4, OBS_DESCATT_5,
    ]:
        spec_lines.append(f"observe {obs:08x}")

    with open(os.path.join(out_dir, "mem.spec"), "w") as f:
        f.write("\n".join(spec_lines) + "\n")

    cases_txt = []
    meta = []

    def add_case(family, tag, pre_lines, call_line, info):
        cid = len(meta) + 1
        cases_txt.append(f"# {cid}: {family}:{tag}")
        cases_txt.extend(pre_lines)
        cases_txt.append(call_line)
        meta.append({"id": cid, "family": family, "tag": tag, "info": info})

    def make_statlist_writes(stat_vals, list_addr=ADDR_CASE_B, arr_addr=ADDR_CASE_C):
        entries = sorted((sid, 0, val) for sid, val in stat_vals.items())
        arr = bytearray()
        for sid, prm, val in entries:
            arr.extend(struct.pack("<HHi", prm, sid, _s32(val)))
        sl = bytearray(0x48)
        struct.pack_into("<IHH", sl, 0x24, arr_addr, len(entries), len(entries))
        lines = [f"w {list_addr:08x} {sl.hex()}"]
        if arr:
            lines.append(f"w {arr_addr:08x} {arr.hex()}")
        return lines

    # --- 1. descpriority_cmp (0x006379D0) ---
    for a, b in [(10, 20), (20, 10), (15, 15), (-5, 5), (5, -5), (-32768, 32767), (0, -1), (-100, -100)]:
        add_case("descpriority_cmp", f"{a}_vs_{b}",
                 [f"w {ADDR_CASE_A:08x} {struct.pack('<hh', 1, a).hex()}",
                  f"w {ADDR_CASE_B:08x} {struct.pack('<hh', 2, b).hex()}"],
                 f"call {FN_DESCPRIO_CMP:08x} 0 0 {ADDR_CASE_A:08x} {ADDR_CASE_B:08x}",
                 {"a": a, "b": b})

    # --- 2. stat_eval_val (0x004E4C50) ---
    for tag, rec_id, raw_val, utype in [
        ("vs0_pos", 10, 25, 0), ("vs0_neg", 10, -17, 0),
        ("vs8_pos", 59, 5120, 0), ("vs8_neg", 59, -513, 0),
        ("op_invalid_base", 60, 100, 0), ("op_valid_base", 61, 100, 0),
        ("undead_nonitem", 10, 40, 0), ("undead_item", 10, 40, 4),
    ]:
        stat_arg = 0x7A if tag.startswith("undead") else rec_id
        rec_addr = ADDR_ISC_TABLE + rec_id * 0x144
        pre = [
            f"w {ADDR_CASE_A:08x} {struct.pack('<II', utype, 0).hex()}",
            f"w {G_PCLIENT_PLAYER:08x} {struct.pack('<I', ADDR_CASE_A).hex()}",
            f"r eax {raw_val & 0xFFFFFFFF:08x}",
            f"r edi {rec_addr:08x}",
        ]
        add_case("stat_eval_val", tag, pre,
                 f"call {FN_EVAL_STAT_VAL:08x} 0 0 {ADDR_CASE_A:08x} {stat_arg:08x}",
                 {"rec_id": rec_id, "stat_arg": stat_arg, "raw_val": raw_val, "utype": utype})

    # --- 3. dgrp_check (0x004E4CE0) ---
    for tag, sid, svals, eval_v in [
        ("no_dgrp", 10, {10: 5}, 5),
        ("dgrp1_all_eq_id0", 0, {0: 12, 1: 12, 2: 12, 3: 12}, 12),
        ("dgrp1_all_eq_id1", 1, {0: 12, 1: 12, 2: 12, 3: 12}, 12),
        ("dgrp1_all_eq_id3", 3, {0: 12, 1: 12, 2: 12, 3: 12}, 12),
        ("dgrp1_mismatch", 0, {0: 12, 1: 12, 2: 10, 3: 12}, 12),
        ("dgrp2_all_eq_id39", 39, {39: 20, 41: 20, 43: 20, 45: 20}, 20),
        ("dgrp2_all_eq_id45", 45, {39: 20, 41: 20, 43: 20, 45: 20}, 20),
    ]:
        rec_addr = ADDR_ISC_TABLE + sid * 0x144
        pre = [
            f"w {ADDR_CASE_A:08x} {struct.pack('<II', 4, 0).hex()}",
            *make_statlist_writes(svals, ADDR_CASE_B, ADDR_CASE_C),
            f"w {ADDR_CASE_D:08x} {struct.pack('<I', 1).hex()}",
            f"d {ADDR_CASE_D:08x} 4",
        ]
        add_case("dgrp_check", tag, pre,
                 f"call {FN_CHECK_DGRP:08x} 0 0 {ADDR_CASE_A:08x} {ADDR_CASE_B:08x} {sid:08x} {eval_v & 0xFFFFFFFF:08x} {rec_addr:08x} {ADDR_CASE_D:08x}",
                 {"stat_id": sid, "stat_vals": svals, "eval_val": eval_v})

    # --- 4. item_format_stat_pre (0x004E4D80 -> ret / obs 0x00413A40) ---
    for tag, sid, raw_v, svals, exp_kind, exp_val, exp_str in [
        ("oob_neg", -1, 5, {}, "ret", 0, None),
        ("oob_hi", 64, 5, {}, "ret", 0, None),
        ("pos_stat", 10, 15, {}, "obs", 15, "to Strength"),
        ("neg_stat", 10, -4, {}, "obs", -4, "Penalty Strength"),
        ("valshift8", 59, 5120, {}, "obs", 20, "Life"),
        ("dgrp1_emit_id0", 0, 10, {0: 10, 1: 10, 2: 10, 3: 10}, "obs", 10, "All Attributes"),
        ("dgrp1_suppress_id1", 1, 10, {0: 10, 1: 10, 2: 10, 3: 10}, "ret", 0, None),
        ("dgrp2_emit_id39", 39, 25, {39: 25, 41: 25, 43: 25, 45: 25}, "obs", 25, "All Resistances +%d"),
        ("dgrp2_suppress_id41", 41, 25, {39: 25, 41: 25, 43: 25, 45: 25}, "ret", 0, None),
    ]:
        pre = [
            f"w {ADDR_OUT_WBUF:08x} {'00' * 32}",
            f"w {ADDR_CASE_A:08x} {struct.pack('<II', 4, 0).hex()}",
            *make_statlist_writes(svals, ADDR_CASE_B, ADDR_CASE_C),
            f"r esi {ADDR_OUT_WBUF:08x}",
        ]
        add_case("item_format_stat_pre", tag, pre,
                 f"call {FN_FORMAT_STAT:08x} 0 0 {ADDR_CASE_A:08x} {ADDR_CASE_B:08x} {sid & 0xFFFFFFFF:08x} 0 {raw_v & 0xFFFFFFFF:08x}",
                 {"exp_kind": exp_kind, "exp_val": exp_val,
                  "exp_str_addr": wstr_addrs[exp_str] if exp_str is not None else 0})

    # --- 5. unicode_sprintf (0x005269D0 -> ret) ---
    sprintf_cases = [
        ("df11_repair_s", "Repairs %d durability in %d seconds", [1, 33]),
        ("df14_tab", "+%d to Cold Spells", [2]),
        ("df15_ctc_pct_quirk", "%d%% Chance to cast level %d %s on attack", [10, 0, 5, "Teleport"]),
        ("df16_aura", "Level %d %s Aura When Equipped", [12, "Fanaticism"]),
        ("df19_allres", "All Resistances +%d", [25]),
        ("df24_charges", "(%d/%d Charges)", [12, 25]),
        ("neg_int", "Penalty %d", [-17]),
        ("uint_fmt", "Count %u", [3000000000]),
    ]
    for tag, fmt, args in sprintf_cases:
        fmt_addr = ADDR_CASE_A
        str_cursor = ADDR_CASE_B
        pre = [
            f"w {ADDR_OUT_WBUF:08x} {'00' * 256}",
            f"w {fmt_addr:08x} {(fmt.encode('utf-16-le') + b'\\x00\\x00').hex()}",
            f"d {ADDR_OUT_WBUF:08x} 256",
        ]
        # Wait: Python raw bytes above had literal \\x00, use real NUL bytes!
        pre[1] = f"w {fmt_addr:08x} {(fmt.encode('utf-16-le') + b'\x00\x00').hex()}"
        call_args = [f"{128:08x}", f"{ADDR_OUT_WBUF:08x}", f"{fmt_addr:08x}"]
        for a in args:
            if isinstance(a, str):
                b = a.encode("utf-16-le") + b"\x00\x00"
                pre.append(f"w {str_cursor:08x} {b.hex()}")
                call_args.append(f"{str_cursor:08x}")
                str_cursor += len(b) + 4
            else:
                call_args.append(f"{a & 0xFFFFFFFF:08x}")
        add_case("unicode_sprintf", tag, pre,
                 f"call {FN_UNICODE_SPRINTF:08x} 0 0 " + " ".join(call_args),
                 {"fmt": fmt, "args": args})

    # --- 6. stat_tod_unpack (0x0065CA30 -> ret) ---
    for tag, period, vmin, vmax, cur_time in [
        ("day_peak", 0, 10, 40, 0),
        ("day_mid", 0, 10, 40, 90),
        ("day_trough", 0, 10, 40, 180),
        ("dusk_peak", 1, -10, 50, 90),
        ("night_peak", 2, 5, 35, 180),
        ("dawn_wrap", 3, 0, 60, 359),
    ]:
        packed = (period & 3) | (((vmin + 256) & 0x3FF) << 2) | (((vmax + 256) & 0x3FF) << 12)
        pre = [
            f"w {ADDR_CASE_A:08x} {'00' * 12}",
            f"d {ADDR_CASE_A:08x} 12",
        ]
        add_case("stat_tod_unpack", tag, pre,
                 f"call {FN_STAT_TOD_UNPACK:08x} 0 0 {packed:08x} 0 {cur_time:08x} {ADDR_CASE_A:08x} {ADDR_CASE_A+4:08x} {ADDR_CASE_A+8:08x}",
                 {"packed": packed, "cur_time": cur_time})

    # --- 7. sd_elem_tables (0x004E6F60, 0x004E6FB0) ---
    for et in range(8):
        add_case("sd_elem_tables", f"str_{et}", [f"r eax {et:08x}"],
                 f"call {FN_SD_ELEM_STR:08x} 0 0", {"kind": "str", "et": et})
    for et in range(7):
        add_case("sd_elem_tables", f"col_{et}", [f"r eax {et:08x}"],
                 f"call {FN_SD_ELEM_COLOR:08x} 0 0", {"kind": "col", "et": et})

    # --- 8. sd_mana_line (0x004E85C0) ---
    for tag, sid, slvl, charges, calca in [
        ("zero_mana", 2, 1, 0, 0),
        ("charges_override", 0, 5, 12, 0),
        ("int_slvl1", 0, 1, 0, 0),
        ("int_slvl10", 0, 10, 0, 0),
        ("minmana_floor", 1, 30, 0, 0),
        ("frac_floor", 3, 1, 0, 10),
        ("frac_tenths_s2", 3, 5, 0, 10),   # (4*2+8)<<6 = 1024 -> 4.0; s6: (5*2+8)<<6 = 1152 -> 4.5!
        ("frac_tenths_s6", 3, 6, 0, 10),
        ("frac_scale_gt10", 3, 6, 0, 100),
    ]:
        sk_addr = ADDR_SKILLS + sid * 0x23C
        pre = [f"w {ADDR_OUT_WBUF:08x} {'00' * 128}", f"r eax {charges:08x}"]
        add_case("sd_mana_line", tag, pre,
                 f"call {FN_SD_MANA_LINE:08x} {sk_addr:08x} 0 {ADDR_OUT_WBUF:08x} {sid:08x} {slvl:08x} {calca:08x}",
                 {"sid": sid, "slvl": slvl, "charges": charges, "calca": calca, "spec": sup["skill_specs"][sid]})

    # --- 9. sd_duration_radius (0x004EDB30, 0x004E82A0, 0x004E83E0) ---
    for fr in (0, 2, 3, 12, 25, 37, 50, 63, 75, 100):
        pre = [f"w {ADDR_OUT_WBUF:08x} {'00' * 128}", f"r ebx {ADDR_OUT_WBUF:08x}"]
        add_case("sd_duration_radius", f"dur_{fr}", pre,
                 f"call {FN_SD_DURATION:08x} {fr:08x} 0 {142:08x} 0",
                 {"kind": "dur", "frames": fr})
    for val in (0, 1, 2, 3, 4, 6, 9):
        pre = [f"w {ADDR_OUT_WBUF:08x} {'00' * 128}", f"r edi {ADDR_OUT_WBUF:08x}"]
        add_case("sd_duration_radius", f"rad_full_{val}", pre,
                 f"call {FN_SD_RADIUS_FULL:08x} {val:08x} 0 {143:08x}",
                 {"kind": "rad_full", "val": val})
        add_case("sd_duration_radius", f"rad_half_{val}", pre,
                 f"call {FN_SD_RADIUS_HALF:08x} {val:08x} 0 {143:08x}",
                 {"kind": "rad_half", "val": val})

    # --- 10. sd_descline_dispatch (0x004EDEA0 with real CALC_Eval) ---
    sk11_addr = ADDR_SKILLS + 11 * 0x23C
    for slot, dl, ta, tb, ca, cb in sup["dl_slots"]:
        pre = [
            f"w {ADDR_OUT_WBUF:08x} {'00' * 128}",
            f"w {ADDR_CASE_A:08x} {struct.pack('<II', 0, 1).hex()}",
        ]
        add_case("sd_descline_dispatch", f"slot{slot}_dl{dl}", pre,
                 f"call {FN_SD_DESCLINE:08x} {ADDR_CASE_A:08x} {ADDR_OUT_WBUF:08x} {sk11_addr:08x} {11:08x} {5:08x} 0 {slot:08x} 0",
                 {"slot": slot, "dl": dl, "ta": ta, "tb": tb, "ca": ca, "cb": cb})

    # --- 11. sd_descatt_dispatch (0x004EDA80) ---
    for tag, sid, b_left, slvl, exp_obs in [
        ("null_unit", 0, 1, 0, 0),
        ("left_da1", 4, 1, 7, OBS_DESCATT_1),
        ("right_da2", 5, 0, 12, OBS_DESCATT_2),
        ("left_da3", 6, 1, 15, OBS_DESCATT_3),
        ("right_da4", 7, 0, 20, OBS_DESCATT_4),
        ("left_da5", 8, 1, 3, OBS_DESCATT_5),
        ("left_da0_none", 9, 1, 5, 0),
        ("left_da6_null", 10, 1, 5, 0),
    ]:
        if tag == "null_unit":
            add_case("sd_descatt_dispatch", tag, [], f"call {FN_SD_DESCATT:08x} 0 1", {"exp_obs": 0, "slvl": 0})
            continue
        unit_buf = bytearray(0xB0)
        struct.pack_into("<I", unit_buf, 0xA8, ADDR_CASE_B)
        sklist = bytearray(0x10)
        struct.pack_into("<I", sklist, 0x08 if b_left else 0x0C, ADDR_CASE_C)
        skill_obj = bytearray(0x40)
        struct.pack_into("<I", skill_obj, 0x00, ADDR_SKILLS + sid * 0x23C)
        struct.pack_into("<I", skill_obj, 0x28, slvl)
        struct.pack_into("<I", skill_obj, 0x34, 0)
        pre = [
            f"w {ADDR_CASE_A:08x} {unit_buf.hex()}",
            f"w {ADDR_CASE_B:08x} {sklist.hex()}",
            f"w {ADDR_CASE_C:08x} {skill_obj.hex()}",
        ]
        add_case("sd_descatt_dispatch", tag, pre,
                 f"call {FN_SD_DESCATT:08x} {ADDR_CASE_A:08x} {b_left:08x}",
                 {"exp_obs": exp_obs, "slvl": slvl, "sid": sid})

    # --- 12. am_name_parsers (0x0061FC10, 0x0061FC80) ---
    for i, name in enumerate(AM_LEVEL_NAMES):
        b = (name + "\x00").encode("latin-1").hex()
        add_case("am_name_parsers", f"lvl_{i}", [f"w {ADDR_CASE_A:08x} {b}", f"r edi {ADDR_CASE_A:08x}"],
                 f"call {FN_AM_LEVEL_NAME:08x} 0 0", {"kind": "lvl", "name": name, "exp": i})
    add_case("am_name_parsers", "lvl_zero", [f"w {ADDR_CASE_A:08x} 3000", f"r edi {ADDR_CASE_A:08x}"],
             f"call {FN_AM_LEVEL_NAME:08x} 0 0", {"kind": "lvl", "name": "0", "exp": 0})
    add_case("am_name_parsers", "lvl_bad", [f"w {ADDR_CASE_A:08x} {b'BadLvl\x00'.hex()}", f"r edi {ADDR_CASE_A:08x}"],
             f"call {FN_AM_LEVEL_NAME:08x} 0 0", {"kind": "lvl_bad", "name": "BadLvl", "exp": OBS_FOG_ASSERT})
    for i, name in enumerate(AM_TILE_NAMES):
        b = (name + "\x00").encode("latin-1").hex()
        add_case("am_name_parsers", f"tile_{i}", [f"w {ADDR_CASE_A:08x} {b}", f"r edi {ADDR_CASE_A:08x}"],
                 f"call {FN_AM_TILE_NAME:08x} 0 0", {"kind": "tile", "name": name, "exp": i})
    add_case("am_name_parsers", "tile_zero", [f"w {ADDR_CASE_A:08x} 3000", f"r edi {ADDR_CASE_A:08x}"],
             f"call {FN_AM_TILE_NAME:08x} 0 0", {"kind": "tile", "name": "0", "exp": 0})
    add_case("am_name_parsers", "tile_bad", [f"w {ADDR_CASE_A:08x} {b'zz\x00'.hex()}", f"r edi {ADDR_CASE_A:08x}"],
             f"call {FN_AM_TILE_NAME:08x} 0 0", {"kind": "tile_bad", "name": "zz", "exp": OBS_FOG_ASSERT})

    # --- 13. am_cell_find (0x0061FFF0 over ALL 3,286 real rows) ---
    find_queries = [
        ("lt0_none", 0, 0, 0, 0, 0x12345678, 666),
        ("miss_style", 1, 0, 99, 99, 0x12345678, 666),
    ]
    picked_tags = set()
    for lt, tt, st, ss, es, cels, nc in am_rows:
        if lt == 0:
            continue
        q_st = 7 if st == 0xFF else st
        q_sq = 5 if ss == 0xFF else ss
        if nc == 1 and st != 0xFF and ss != 0xFF and ss == es and "exact_1" not in picked_tags:
            picked_tags.add("exact_1")
            find_queries.append(("exact_1", lt, tt, q_st, q_sq, 0x12345678, 666))
        if nc == 2 and "ncels_2" not in picked_tags:
            picked_tags.add("ncels_2")
            find_queries.append(("ncels_2_a", lt, tt, q_st, q_sq, 0x12345678, 666))
            find_queries.append(("ncels_2_b", lt, tt, q_st, q_sq, 0xCAFEBABE, 1))
        if nc == 3 and "ncels_3" not in picked_tags:
            picked_tags.add("ncels_3")
            find_queries.append(("ncels_3_a", lt, tt, q_st, q_sq, 0x11111111, 2222))
            find_queries.append(("ncels_3_b", lt, tt, q_st, q_sq, 0x22222222, 3333))
        if nc == 4 and "ncels_4" not in picked_tags:
            picked_tags.add("ncels_4")
            find_queries.append(("ncels_4_a", lt, tt, q_st, q_sq, 0xDEADBEEF, 7))
            find_queries.append(("ncels_4_b", lt, tt, q_st, q_sq, 0x01020304, 9))
        if st == 0xFF and "wild_style" not in picked_tags:
            picked_tags.add("wild_style")
            find_queries.append(("wild_style", lt, tt, 42, q_sq, 0x55555555, 666))
        if ss == 0xFF and "wild_seq" not in picked_tags:
            picked_tags.add("wild_seq")
            find_queries.append(("wild_seq", lt, tt, q_st, 77, 0x77777777, 666))
        if ss != 0xFF and es > ss and "range_end" not in picked_tags:
            picked_tags.add("range_end")
            find_queries.append(("range_start", lt, tt, q_st, ss, 0x99999999, 666))
            find_queries.append(("range_end", lt, tt, q_st, es, 0x99999999, 666))
    for tag, lt, tt, st, sq, slo, shi in find_queries:
        pre = [
            f"w {ADDR_AM_SEED:08x} {struct.pack('<II', slo, shi).hex()}",
            f"d {ADDR_AM_SEED:08x} 8",
        ]
        add_case("am_cell_find", tag, pre,
                 f"call {FN_AM_FIND_CELL:08x} {lt:08x} {tt:08x} {st:08x} {sq:08x}",
                 {"lt": lt, "tt": tt, "st": st, "sq": sq, "slo": slo, "shi": shi})

    # --- 14. am_avl_and_tile ---
    def pack_node(fs, cel, x, y, bal, left, right):
        return struct.pack("<IhhhhII", fs, cel, x, y, bal, left, right)

    N0, N1, N2 = ADDR_CASE_B, ADDR_CASE_B + 0x20, ADDR_CASE_B + 0x40
    add_case("am_avl_and_tile", "avl_empty",
             [f"w {ADDR_CASE_A:08x} 00000000",
              f"w {N0:08x} {pack_node(0, 100, 16, 20, 0, 0, 0).hex()}",
              f"d {ADDR_CASE_A:08x} 4"],
             f"call {FN_AM_INSERT_CELL:08x} {N0:08x} {ADDR_CASE_A:08x}",
             {"kind": "avl_insert", "exp_ret": 1, "exp_root": N0})
    add_case("am_avl_and_tile", "avl_rot_LL",
             [f"w {ADDR_CASE_A:08x} {struct.pack('<I', N0).hex()}",
              f"w {N0:08x} {pack_node(0, 10, 0, 30, -1, N1, 0).hex()}",
              f"w {N1:08x} {pack_node(0, 10, 0, 20, 0, 0, 0).hex()}",
              f"w {N2:08x} {pack_node(0, 10, 0, 10, 0, 0, 0).hex()}",
              f"d {ADDR_CASE_A:08x} 4", f"d {N1:08x} 20"],
             f"call {FN_AM_INSERT_CELL:08x} {N2:08x} {ADDR_CASE_A:08x}",
             {"kind": "avl_rot", "exp_ret": 0, "exp_root": N1, "exp_left": N2, "exp_right": N0, "exp_bal": 0})
    add_case("am_avl_and_tile", "avl_rot_RR",
             [f"w {ADDR_CASE_A:08x} {struct.pack('<I', N0).hex()}",
              f"w {N0:08x} {pack_node(0, 10, 0, 10, 1, 0, N1).hex()}",
              f"w {N1:08x} {pack_node(0, 10, 0, 20, 0, 0, 0).hex()}",
              f"w {N2:08x} {pack_node(0, 10, 0, 30, 0, 0, 0).hex()}",
              f"d {ADDR_CASE_A:08x} 4", f"d {N1:08x} 20"],
             f"call {FN_AM_INSERT_CELL:08x} {N2:08x} {ADDR_CASE_A:08x}",
             {"kind": "avl_rot", "exp_ret": 0, "exp_root": N1, "exp_left": N0, "exp_right": N2, "exp_bal": 0})
    add_case("am_avl_and_tile", "avl_rot_LR",
             [f"w {ADDR_CASE_A:08x} {struct.pack('<I', N0).hex()}",
              f"w {N0:08x} {pack_node(0, 10, 0, 30, -1, N1, 0).hex()}",
              f"w {N1:08x} {pack_node(0, 10, 0, 10, 0, 0, 0).hex()}",
              f"w {N2:08x} {pack_node(0, 10, 0, 20, 0, 0, 0).hex()}",
              f"d {ADDR_CASE_A:08x} 4", f"d {N2:08x} 20"],
             f"call {FN_AM_INSERT_CELL:08x} {N2:08x} {ADDR_CASE_A:08x}",
             {"kind": "avl_rot", "exp_ret": 0, "exp_root": N2, "exp_left": N1, "exp_right": N0, "exp_bal": 0})
    add_case("am_avl_and_tile", "avl_rot_RL",
             [f"w {ADDR_CASE_A:08x} {struct.pack('<I', N0).hex()}",
              f"w {N0:08x} {pack_node(0, 10, 0, 10, 1, 0, N1).hex()}",
              f"w {N1:08x} {pack_node(0, 10, 0, 30, 0, 0, 0).hex()}",
              f"w {N2:08x} {pack_node(0, 10, 0, 20, 0, 0, 0).hex()}",
              f"d {ADDR_CASE_A:08x} 4", f"d {N2:08x} 20"],
             f"call {FN_AM_INSERT_CELL:08x} {N2:08x} {ADDR_CASE_A:08x}",
             {"kind": "avl_rot", "exp_ret": 0, "exp_root": N2, "exp_left": N0, "exp_right": N1, "exp_bal": 0})
    add_case("am_avl_and_tile", "avl_dedup_same_grp",
             [f"w {ADDR_CASE_A:08x} {struct.pack('<I', N0).hex()}",
              f"w {N0:08x} {pack_node(0, 0, 16, 20, 0, 0, 0).hex()}",
              f"w {N1:08x} {pack_node(0, 1, 16, 20, 0, 0, 0).hex()}",
              f"d {N0:08x} 20"],
             f"call {FN_AM_INSERT_CELL:08x} {N1:08x} {ADDR_CASE_A:08x}",
             {"kind": "avl_dup", "exp_ret": 0, "exp_left": 0, "exp_right": 0})
    add_case("am_avl_and_tile", "avl_tiebreak_diff_grp",
             [f"w {ADDR_CASE_A:08x} {struct.pack('<I', N0).hex()}",
              f"w {N0:08x} {pack_node(0, 0, 16, 20, 0, 0, 0).hex()}",
              f"w {N1:08x} {pack_node(0, 6, 16, 20, 0, 0, 0).hex()}",
              f"d {N0:08x} 20"],
             f"call {FN_AM_INSERT_CELL:08x} {N1:08x} {ADDR_CASE_A:08x}",
             {"kind": "avl_dup", "exp_ret": 1, "exp_left": 0, "exp_right": N1})

    M0, M1, M2, M3, M4 = [ADDR_CASE_B + i * 0x20 for i in range(5)]
    tree_writes = [
        f"w {M2:08x} {pack_node(0, 44, 16, 12, -1, M0, M4).hex()}",
        f"w {M0:08x} {pack_node(1, 22, 0, 8, 0, M1, M3).hex()}",
        f"w {M1:08x} {pack_node(0, 11, -8, 4, 0, 0, 0).hex()}",
        f"w {M3:08x} {pack_node(0, 33, 8, 8, 0, 0, 0).hex()}",
        f"w {M4:08x} {pack_node(1, 55, 24, 16, 0, 0, 0).hex()}",
    ]
    add_case("am_avl_and_tile", "measure_unsaved",
             [*tree_writes, f"w {ADDR_CASE_A:08x} 00000000", f"d {ADDR_CASE_A:08x} 4"],
             f"call {FN_AM_MEASURE_UNSAVED:08x} {M2:08x} {ADDR_CASE_A:08x}",
             {"kind": "measure", "exp_bytes": 18})
    add_case("am_avl_and_tile", "serialize_unsaved",
             [*tree_writes, f"w {ADDR_AM_SER_OUT:08x} {'00' * 32}",
              f"d {ADDR_AM_SER_OUT:08x} 18", f"d {G_AM_SAVE_CURSOR:08x} 4"],
             f"call {FN_AM_SERIALIZE_UNSAVED:08x} {M2:08x} 0",
             {"kind": "serialize", "exp_records": [(11, -8, 4), (33, 8, 8), (44, 16, 12)]})

    town_fl = next(r for r in am_rows if r[0] == 1 and r[1] == 0)
    town_wl = next(r for r in am_rows if r[0] == 1 and r[1] > 0)
    for tag, lid, row, rx, ry, tx, ty, orient, init_flags in [
        ("addtile_floor_low_orient", 1, town_fl, 10, 4, 2, 3, 0, 0),
        ("addtile_wall_orient16_y24", 1, town_wl, 10, 4, 2, 3, 16, 0),
        ("addtile_already_marked", 1, town_fl, 10, 4, 2, 3, 0, 0x40000),
    ]:
        lt, tt, st, ss, es, cels, nc = row
        q_st = 0 if st == 0xFF else st
        q_sq = 0 if ss == 0xFF else ss
        room2 = bytearray(0x1E0)
        struct.pack_into("<I", room2, 0x1D0, lid)
        room1 = bytearray(0x60)
        struct.pack_into("<II", room1, 0x34, rx, ry)
        struct.pack_into("<I", room1, 0x58, ADDR_CASE_D)
        dt1 = bytearray(0x20)
        struct.pack_into("<III", dt1, 0x14, tt, q_st, q_sq)
        tinst = bytearray(0x20)
        struct.pack_into("<II", tinst, 0x08, tx, ty)
        struct.pack_into("<III", tinst, 0x14, init_flags, ADDR_CASE_E, orient)
        pre = [
            f"w {ADDR_CASE_A:08x} 00000000",
            f"w {ADDR_CASE_B:08x} {tinst.hex()}",
            f"w {ADDR_CASE_C:08x} {room1.hex()}",
            f"w {ADDR_CASE_D:08x} {room2.hex()}",
            f"w {ADDR_CASE_E:08x} {dt1.hex()}",
            f"w {ADDR_AM_SLAB:08x} {'00' * 64}",
            f"w {ADDR_AM_SEED:08x} {struct.pack('<II', 0x12345678, 666).hex()}",
            f"r esi {ADDR_CASE_B:08x}",
            f"r edi {ADDR_CASE_C:08x}",
            f"d {ADDR_CASE_A:08x} 4",
            f"d {ADDR_CASE_B:08x} 32",
            f"d {ADDR_AM_SLAB:08x} 20",
        ]
        add_case("am_avl_and_tile", tag, pre,
                 f"call {FN_AM_ADD_TILE:08x} 0 0 {ADDR_CASE_A:08x}",
                 {"kind": "addtile", "lt": lt, "tt": tt, "st": q_st, "sq": q_sq,
                  "rx": rx, "ry": ry, "tx": tx, "ty": ty, "orient": orient,
                  "init_flags": init_flags, "slo": 0x12345678, "shi": 666})

    with open(os.path.join(out_dir, "cases.txt"), "w") as f:
        f.write("\n".join(cases_txt) + "\n")
    with open(os.path.join(out_dir, "meta.json"), "w") as f:
        json.dump({"cases": meta, "am_row_count": len(am_rows)}, f, indent=2)

    print(f"BUILT {len(meta)} cases across 14 families into {out_dir}")


# ---------------------------------------------------------------------------
# EmuBoundary output parser & verifier
# ---------------------------------------------------------------------------
def parse_emu_out(path):
    cases = {}
    untraced_r = []
    untraced_w = []
    cur = None
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            tag = parts[0]
            if tag == "C":
                cid = int(parts[1])
                rec = {"id": cid, "fn": int(parts[2], 16), "dumps": {}, "stack": b""}
                if parts[3] == "OBS":
                    rec["kind"] = "OBS"
                    rec["pc"] = int(parts[4], 16)
                    rec["regs"] = {}
                    for kv in parts[6:]:
                        k, v = kv.split("=")
                        rec["regs"][k] = int(v, 16)
                elif parts[3] == "STOP":
                    rec["kind"] = "STOP"
                    rec["pc"] = int(parts[4], 16)
                    rec["msg"] = " ".join(parts[6:])
                else:
                    rec["kind"] = "RET"
                    for kv in parts[3:]:
                        k, v = kv.split("=")
                        rec[k] = int(v, 16) if k in ("eax", "edx") else int(v)
                cases[cid] = rec
                cur = rec
            elif tag == "A" and cur is not None:
                cur["stack"] = bytes.fromhex(parts[1])
            elif tag == "D" and cur is not None:
                cur["dumps"][int(parts[1], 16)] = bytes.fromhex(parts[2])
            elif tag == "R":
                untraced_r.append(line)
            elif tag == "W":
                untraced_w.append(line)
    return cases, untraced_r, untraced_w


def verify_all(merged_root, out_dir, emu_out):
    am_rows, am_ranges = load_real_automap(merged_root)
    _, isc_rows = build_synth_isc_table()
    with open(os.path.join(out_dir, "meta.json")) as f:
        meta = json.load(f)["cases"]
    emu, ur, uw = parse_emu_out(emu_out)

    def check_case(c, r, neg=None):
        fam = c["family"]
        info = c["info"]
        if r["kind"] == "STOP":
            return f"unexpected STOP at {r['pc']:08x}: {r['msg']}"

        if fam == "descpriority_cmp":
            exp = model_descprio_cmp(info["a"], info["b"], neg_unsigned=(neg == "descpriority_cmp"))
            if r["kind"] != "RET" or r["eax"] != exp:
                return f"got {r.get('eax')}, exp {exp:#x}"
            return None

        if fam == "stat_eval_val":
            exp = model_eval_stat_val(isc_rows, info["rec_id"], info["raw_val"],
                                      info["utype"], neg_lshift=(neg == "stat_eval_val"))
            if info["stat_arg"] == 0x7A and info["utype"] == 4:
                exp = ("obs", OBS_ITEM_IS_TYPE, 0x39)
            if exp[0] == "ret":
                if r["kind"] != "RET" or r["eax"] != exp[1]:
                    return f"got {r}, exp ret {exp[1]:#x}"
            else:
                if r["kind"] != "OBS" or r["pc"] != exp[1]:
                    return f"got {r}, exp OBS {exp[1]:#x}"
            return None

        if fam == "dgrp_check":
            svals = {int(k): v for k, v in info["stat_vals"].items()}
            exp_ret, exp_first = model_dgrp_check(isc_rows, svals, info["stat_id"],
                                                  info["eval_val"], neg_upward=(neg == "dgrp_check"))
            if r["kind"] != "RET" or r["eax"] != exp_ret:
                return f"ret got {r.get('eax')}, exp {exp_ret}"
            if exp_first is not None:
                got_first = struct.unpack("<I", r["dumps"][ADDR_CASE_D])[0]
                if got_first != exp_first:
                    return f"isFirst got {got_first}, exp {exp_first}"
            return None

        if fam == "item_format_stat_pre":
            exp_kind = info["exp_kind"]
            exp_val = info["exp_val"]
            exp_str_addr = info["exp_str_addr"]
            if neg == "item_format_stat_pre" and c["tag"] == "dgrp1_suppress_id1":
                exp_kind = "obs"
            if exp_kind == "ret":
                if r["kind"] != "RET" or r["eax"] != exp_val:
                    return f"got {r}, exp ret {exp_val}"
            else:
                if r["kind"] != "OBS" or r["pc"] != OBS_VSNPRINTF:
                    return f"got {r}, exp OBS {OBS_VSNPRINTF:#x}"
                # stack at 0x00413A40: [0]=ret, [4]=buf, [8]=10, [12]=fmt, [16]=val; eax=resolved descstr ptr
                got_val = struct.unpack_from("<i", r["stack"], 16)[0]
                got_str = r["regs"]["eax"]
                if got_val != exp_val or got_str != exp_str_addr:
                    return f"val={got_val} str={got_str:#x}, exp val={exp_val} str={exp_str_addr:#x}"
            return None

        if fam == "unicode_sprintf":
            exp_str = model_unicode_sprintf(info["fmt"], info["args"],
                                            neg_no_pct_advance=(neg == "unicode_sprintf"))
            if r["kind"] != "RET":
                return f"got {r}, exp RET"
            got_str = _read_utf16z(r["dumps"][ADDR_OUT_WBUF])
            if got_str != exp_str:
                return f"got {got_str!r}, exp {exp_str!r}"
            return None

        if fam == "stat_tod_unpack":
            exp_cur, exp_p, exp_min, exp_max = model_stat_tod_unpack(
                info["packed"], info["cur_time"], neg_no_bias=(neg == "stat_tod_unpack"))
            if r["kind"] != "RET" or _s32(r["eax"]) != exp_cur:
                return f"eax got {_s32(r.get('eax', 0))}, exp {exp_cur}"
            gp, gmin, gmax = struct.unpack("<iii", r["dumps"][ADDR_CASE_A])
            if (gp, gmin, gmax) != (exp_p, exp_min, exp_max):
                return f"out got {(gp, gmin, gmax)}, exp {(exp_p, exp_min, exp_max)}"
            return None

        if fam == "sd_elem_tables":
            et = info["et"]
            if neg == "sd_elem_tables" and et == 2:
                et = 3
            if info["kind"] == "str":
                exp = ELEM_STR_IDS.get(et, 0)
                got = r["eax"] & 0xFFFF
            else:
                exp = ELEM_COLORS.get(et, 0)
                got = r["eax"]
            if r["kind"] != "RET" or got != exp:
                return f"got {got:#x}, exp {exp:#x}"
            return None

        if fam == "sd_mana_line":
            exp = model_mana_line(info["spec"], info["slvl"], info["charges"],
                                  info["calca"], neg_no_floor=(neg == "sd_mana_line"))
            if exp[0] == "ret":
                if r["kind"] != "RET" or r["eax"] != exp[1]:
                    return f"got {r}, exp ret {exp[1]}"
            else:
                if r["kind"] != "OBS" or r["pc"] != exp[1]:
                    return f"got {r}, exp OBS {exp[1]:#x}"
                for k, v in exp[2].items():
                    if k == "charges":
                        arg = struct.unpack_from("<I", r["stack"], 4)[0]
                        if arg != v:
                            return f"charges arg got {arg}, exp {v}"
                    elif k == "arg_scale":
                        arg = struct.unpack_from("<I", r["stack"], 12)[0]
                        if arg != v:
                            return f"scale arg got {arg}, exp {v}"
                    else:
                        if _s32(r["regs"][k]) != v:
                            return f"reg {k} got {_s32(r['regs'][k])}, exp {v}"
            return None

        if fam == "sd_duration_radius":
            if info["kind"] == "dur":
                exp = model_duration(info["frames"], neg_round=(neg == "sd_duration_radius"))
                if exp[0] == "ret":
                    if r["kind"] != "RET" or r["eax"] != exp[1]:
                        return f"got {r}, exp ret {exp[1]}"
                else:
                    if r["kind"] != "OBS" or r["pc"] != exp[1]:
                        return f"got {r}, exp OBS {exp[1]:#x}"
                    for k, v in exp[2].items():
                        if _s32(r["regs"][k]) != v:
                            return f"reg {k} got {_s32(r['regs'][k])}, exp {v}"
            else:
                exp = model_radius(info["val"], half=(info["kind"] == "rad_half"))
                if r["kind"] != "OBS" or r["pc"] != exp[1]:
                    return f"got {r}, exp OBS {exp[1]:#x}"
                got_w = struct.unpack_from("<i", r["stack"], 8)[0]
                if got_w != exp[2]["whole"]:
                    return f"whole got {got_w}, exp {exp[2]['whole']}"
                if "tenths" in exp[2]:
                    got_t = struct.unpack_from("<i", r["stack"], 12)[0]
                    if got_t != exp[2]["tenths"]:
                        return f"tenths got {got_t}, exp {exp[2]['tenths']}"
            return None

        if fam == "sd_descline_dispatch":
            dl = info["dl"]
            if neg == "sd_descline_dispatch" and dl == 4:
                dl = 5
            ca, cb = info["ca"], info["cb"]
            if dl < 1 or dl > 75 or (dl == 73 and (ca == 0 or cb <= 0)):
                if r["kind"] != "RET" or r["eax"] != 0:
                    return f"dl={dl} got {r}, exp ret 0"
                return None
            exp_obs_map = {
                1: OBS_SD_INT_LINE,
                2: OBS_SD_PCT_LINE,
                3: OBS_SD_PCT_LINE,
                4: OBS_SD_INT_LINE,
                5: OBS_SD_INT_LINE,
                6: OBS_SD_VAL_STR,
                7: OBS_SD_VAL_STR,
                12: OBS_SD_DUR_FRAC,
                19: OBS_SD_RAD_FULL_INT,
                37: OBS_SD_RAD_HALF_FRAC,
                57: OBS_SD_DUR_INT,
                60: OBS_SD_FIXED_LINE,
                61: OBS_SD_FIXED_LINE,
            }
            exp_pc = exp_obs_map[dl]
            if r["kind"] != "OBS" or r["pc"] != exp_pc:
                return f"dl={dl} got {r}, exp OBS {exp_pc:#x}"
            if dl in (2, 3, 4, 5, 6, 7):
                if _s32(r["regs"]["ecx"]) != ca:
                    return f"dl={dl} calca ecx got {_s32(r['regs']['ecx'])}, exp {ca}"
                b_plus = struct.unpack_from("<I", r["stack"], 12 if dl in (2, 3) else 8)[0]
                exp_plus = 1 if dl in (2, 4, 6) else 0
                if b_plus != exp_plus:
                    return f"dl={dl} bPlus got {b_plus}, exp {exp_plus}"
            return None

        if fam == "sd_descatt_dispatch":
            exp_obs = info["exp_obs"]
            if neg == "sd_descatt_dispatch" and exp_obs == OBS_DESCATT_1:
                exp_obs = OBS_DESCATT_5
            if exp_obs == 0:
                if r["kind"] != "RET" or r["eax"] != 0:
                    return f"got {r}, exp ret 0"
            else:
                if r["kind"] != "OBS" or r["pc"] != exp_obs:
                    return f"got {r}, exp OBS {exp_obs:#x}"
                got_slvl = struct.unpack_from("<I", r["stack"], 8)[0]
                if got_slvl != info["slvl"]:
                    return f"slvl got {got_slvl}, exp {info['slvl']}"
            return None

        if fam == "am_name_parsers":
            exp = info["exp"]
            if neg == "am_name_parsers" and info["kind"] == "lvl" and exp == 5:
                exp = 6
            if info["kind"].endswith("_bad"):
                if r["kind"] != "OBS" or r["pc"] != exp:
                    return f"got {r}, exp OBS {exp:#x}"
            else:
                if r["kind"] != "RET" or r["eax"] != exp:
                    return f"got {r}, exp ret {exp}"
            return None

        if fam == "am_cell_find":
            exp_cel, exp_lo, exp_hi = model_automap_find_cell(
                am_rows, am_ranges, info["slo"], info["shi"],
                info["lt"], info["tt"], info["st"], info["sq"],
                neg_excl_end=(neg == "am_cell_find"),
            )
            if r["kind"] != "RET" or _s32(r["eax"]) != exp_cel:
                return f"cel got {_s32(r.get('eax', 0))}, exp {exp_cel}"
            got_lo, got_hi = struct.unpack("<II", r["dumps"][ADDR_AM_SEED])
            if (got_lo, got_hi) != (exp_lo, exp_hi):
                return f"seed got ({got_lo:#x},{got_hi:#x}), exp ({exp_lo:#x},{exp_hi:#x})"
            return None

        if fam == "am_avl_and_tile":
            kind = info["kind"]
            if r["kind"] != "RET":
                return f"got {r}, exp RET"
            if kind == "avl_insert":
                got_root = struct.unpack("<I", r["dumps"][ADDR_CASE_A])[0]
                if r["eax"] != info["exp_ret"] or got_root != info["exp_root"]:
                    return f"ret={r['eax']} root={got_root:#x}, exp {info['exp_ret']} {info['exp_root']:#x}"
            elif kind == "avl_rot":
                got_root = struct.unpack("<I", r["dumps"][ADDR_CASE_A])[0]
                _, _, _, _, bal, lft, rgt = struct.unpack("<IhhhhII", r["dumps"][info["exp_root"]])
                if (r["eax"], got_root, lft, rgt, bal) != (
                        info["exp_ret"], info["exp_root"], info["exp_left"], info["exp_right"], info["exp_bal"]):
                    return f"rot got {(r['eax'], hex(got_root), hex(lft), hex(rgt), bal)}"
            elif kind == "avl_dup":
                _, _, _, _, _, lft, rgt = struct.unpack("<IhhhhII", r["dumps"][ADDR_CASE_B])
                if (r["eax"], lft, rgt) != (info["exp_ret"], info["exp_left"], info["exp_right"]):
                    return f"dup got {(r['eax'], hex(lft), hex(rgt))}"
            elif kind == "measure":
                got = struct.unpack("<I", r["dumps"][ADDR_CASE_A])[0]
                if got != info["exp_bytes"]:
                    return f"measure got {got}, exp {info['exp_bytes']}"
            elif kind == "serialize":
                raw = r["dumps"][ADDR_AM_SER_OUT]
                recs = [struct.unpack_from("<Hhh", raw, i * 6) for i in range(len(raw) // 6)]
                exp_recs = [tuple(x) for x in info["exp_records"]]
                cur = struct.unpack("<I", r["dumps"][G_AM_SAVE_CURSOR])[0]
                if recs != exp_recs or cur != ADDR_AM_SER_OUT + len(exp_recs) * 6:
                    return f"ser got {recs} cur={cur:#x}, exp {exp_recs}"
            elif kind == "addtile":
                root = struct.unpack("<I", r["dumps"][ADDR_CASE_A])[0]
                flags = struct.unpack_from("<I", r["dumps"][ADDR_CASE_B], 0x14)[0]
                if info["init_flags"] & 0x40000:
                    if root != 0 or flags != info["init_flags"]:
                        return f"idempotent failed: root={root:#x} flags={flags:#x}"
                else:
                    exp_cel, _, _ = model_automap_find_cell(
                        am_rows, am_ranges, info["slo"], info["shi"],
                        info["lt"], info["tt"], info["st"], info["sq"],
                    )
                    mx, my = info["rx"] + info["tx"], info["ry"] + info["ty"]
                    iso_x = (mx - my) * 80
                    iso_y = (mx + my) * 40
                    cx = _c_div(iso_x, 10)
                    cy = _c_div(iso_y, 10)
                    if info["orient"] >= 16 and neg != "am_avl_and_tile":
                        cy += 24
                    _, g_cel, g_x, g_y, _, _, _ = struct.unpack("<IhhhhII", r["dumps"][ADDR_AM_SLAB])
                    if root != ADDR_AM_SLAB or (flags & 0x40000) == 0 or (g_cel, g_x, g_y) != (exp_cel, cx, cy):
                        return f"addtile got root={root:#x} cell={(g_cel,g_x,g_y)}, exp {(exp_cel,cx,cy)}"
            return None

        return f"unknown family {fam}"

    per_fam = {}
    mismatches = []
    for c in meta:
        fam = c["family"]
        per_fam[fam] = per_fam.get(fam, 0) + 1
        err = check_case(c, emu[c["id"]])
        if err:
            mismatches.append((c["id"], fam, c["tag"], err))

    neg_names = [
        "descpriority_cmp", "stat_eval_val", "dgrp_check", "item_format_stat_pre",
        "unicode_sprintf", "stat_tod_unpack", "sd_elem_tables", "sd_mana_line",
        "sd_duration_radius", "sd_descline_dispatch", "sd_descatt_dispatch",
        "am_name_parsers", "am_cell_find", "am_avl_and_tile",
    ]
    neg_results = {neg: sum(1 for c in meta if check_case(c, emu[c["id"]], neg=neg) is not None)
                   for neg in neg_names}

    print(f"CHECK total={len(meta)} families={len(per_fam)} mismatches={len(mismatches)} "
          f"untraced_reads={len(ur)} untraced_writes={len(uw)}")
    for fam, cnt in per_fam.items():
        print(f"  family {fam}: {cnt} cases")
    if mismatches:
        print("MISMATCHES:")
        for m in mismatches[:30]:
            print(" ", m)
    if ur:
        print("UNTRACED READS:")
        for x in ur[:20]:
            print(" ", x)
    if uw:
        print("UNTRACED WRITES:")
        for x in uw[:20]:
            print(" ", x)
    neg_ok = all(v > 0 for v in neg_results.values())
    print(f"NEGATIVE_CONTROLS ({len(neg_results)}): {'PASS' if neg_ok else 'FAIL'}")
    for k, v in neg_results.items():
        print(f"  neg {k}: {v} caught")

    if mismatches or ur or uw or not neg_ok:
        sys.exit(1)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(2)
    cmd = sys.argv[1]
    if cmd == "build" and len(sys.argv) == 5:
        build_all(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == "check" and len(sys.argv) == 5:
        verify_all(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main()
