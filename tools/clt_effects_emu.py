#!/usr/bin/env python3
"""ADR-0015 p-code emulation generator & checker for Plan 0078 Phase 2c
(client skill/missile dispatch tables, client-local unit ID & hash isolation,
and representative Clt* skill/missile handlers).

Run with: python3 -I tools/clt_effects_emu.py generate <out_dir>
          python3 -I tools/clt_effects_emu.py check <out_dir>
"""
from __future__ import annotations

import argparse
import json
import random
import struct
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Pinned Game.exe addresses (image base 0x00400000)
# ---------------------------------------------------------------------------

FN_CLIENT_UNIT_CREATE_LOCAL = 0x00466730
FN_CLIENT_UNIT_HASH_INSERT  = 0x00463A50
FN_CLT_SKILL_DO             = 0x004C6680
FN_CLT_MISSILE_DO           = 0x004D2C70
FN_CLT_MISSILE_HIT          = 0x004D2D70
FN_CLT_MISSILE_FLICKER      = 0x004CD1C0
FN_CLT_SKILL_ST07_CLOAK     = 0x004F23E0
FN_CLT_MISS_HIT19_BLIZZARD  = 0x004CFC80
FN_CLT_MISS_HIT14_FREEZING  = 0x004CF640

# Globals / tables in Game.exe
G_P_DATATABLES_VA           = 0x00744304
G_CLIENT_LOCAL_UNIT_ID_SEQ  = 0x00711F30
G_CLIENT_LOCAL_UNIT_HASH    = 0x007A5270  # 6 * 128 * 4 = 0x0C00 bytes
G_CLIENT_SERVER_UNIT_HASH   = 0x007A5E70  # 6 * 128 * 4 = 0x0C00 bytes
G_CLT_SKILL_DO_FUNCS        = 0x00727BA8  # 130 * 4 = 520 bytes
G_CLT_SKILL_DO_COUNT        = 0x00727DB0  # u32 = 130
G_CLT_MISSILE_DO_COUNT      = 0x0072A34C  # u32 = 91
G_CLT_MISSILE_DO_FUNCS      = 0x0072A398  # 91 * 4 = 364 bytes
G_CLT_MISSILE_HIT_COUNT     = 0x0072A504  # u32 = 81
G_CLT_MISSILE_HIT_FUNCS     = 0x0072A508  # 81 * 4 = 324 bytes
G_BITMASK_TABLE_VA          = 0x006CE268  # 32 * 4 = 128 bytes (1 << i)
G_FREEZING_SHARD_TABLES_VA  = 0x006DAFC8  # dx[8], dy[8], patterns[3] (124 bytes)

# Observed boundary callees
OBS_MONSTER_INIT_LOCAL      = 0x00466360  # from ClientUnitCreateLocal (type == 1)
OBS_UNIT_ALLOC              = 0x00620290  # from ClientUnitCreateLocal (type != 1)
OBS_SKILL_DO_01             = 0x004C6030  # g_CltSkillDoFuncs[1]
OBS_SKILL_DO_10_ITEM        = 0x004F2E90  # g_CltSkillDoFuncs[10] (ItemCltEffect Frost Nova/Nova)
OBS_SKILL_DO_96_ITEM        = 0x004E37C0  # g_CltSkillDoFuncs[96] (ItemCltEffect Chain Lightning)
OBS_UNIT_GET_LIGHT_CLEAR    = 0x00643A00  # post-table call in CltSkillDo (when table skipped)
OBS_MISSILE_DESTROY         = 0x004CD390  # from CltMissileDo on invalid/null missile
OBS_ROOM_IS_TOWN            = 0x0061AB00  # from CltMissileDo when Town bit clear
OBS_MISS_DO_01              = 0x004D30C0  # g_CltMissileDoFuncs[1]
OBS_MISS_DO_05              = 0x004D3540  # g_CltMissileDoFuncs[5]
OBS_MISS_HIT_01             = 0x004CF250  # g_CltMissileHitFuncs[1]
OBS_UNIT_REMOVE_LOCAL       = 0x00465F00  # from CltMissileHit (flags & 0x200000 != 0)
OBS_UNIT_REMOVE_SERVER      = 0x00465EE0  # from CltMissileHit (flags & 0x200000 == 0)
OBS_LIGHT_SET_RADIUS        = 0x00474290  # from ClientMissileFlicker
OBS_CLT_MISS_CREATE_SUB     = 0x004CDBA0  # from CltMissHit19 / CltMissHit14
OBS_FATAL_ASSERT            = 0x00408090

# Synthetic memory layout (scratch RAM, disjoint from Game.exe image)
DATATABLES_VA  = 0x20001000
SKILLS_TBL_VA  = 0x20010000  # 16 synthetic Skills.txt rows (16 * 0x23C)
MISSILES_VA    = 0x20020000  # 16 synthetic Missiles.txt rows (16 * 0x1A4)
UNIT_A_VA      = 0x20030000  # primary unit struct (0x100 bytes)
UNIT_B_VA      = 0x20030400  # existing bucket unit for hash-insert tests
UNIT_C_VA      = 0x20030800  # second existing bucket unit
PATH_VA        = 0x20031000  # synthetic Path struct
ROOM_VA        = 0x20031400  # synthetic Room1 struct
LIGHT_VA       = 0x20031800  # synthetic Light struct
MISSDATA_VA    = 0x20031C00  # synthetic MissileData struct (unit+0x14)
STATLIST_VA    = 0x20032000  # synthetic StatListEx struct (unit+0x5C)
STATEBITS_VA   = 0x20032400  # synthetic state bitmask array (8 dwords = 256 states)

NUM_SKILLS   = 16
NUM_MISSILES = 16
NUM_STATES   = 180

# ---------------------------------------------------------------------------
# Pure Python reference models
# ---------------------------------------------------------------------------

def lcg_step(lo: int, hi: int) -> tuple[int, int]:
    prod = (lo & 0xFFFFFFFF) * 0x6AC690C5 + (hi & 0xFFFFFFFF)
    return (prod & 0xFFFFFFFF, (prod >> 32) & 0xFFFFFFFF)


def rng_range_b(lo: int, hi: int, n: int) -> tuple[int, int, int]:
    """Exact model of RNG_RangeB (0x0045C3E0)."""
    if n <= 0:
        return (0, lo, hi)
    lo, hi = lcg_step(lo, hi)
    if (n & (n - 1)) == 0:
        return (lo & (n - 1), lo, hi)
    return (lo % n, lo, hi)


def model_unit_create_local(
    seq_in: int, unit_type: int, *, skip_wrap: bool = False
) -> tuple[int, int, int]:
    """Model of 0x00466730 up to observed child call.
    Returns (obs_pc, assigned_id, seq_out).
    """
    nxt = (seq_in + 1) & 0xFFFFFFFF
    if not skip_wrap and nxt == 0xFFFFFFFF:
        nxt = 0
    obs = OBS_MONSTER_INIT_LOCAL if unit_type == 1 else OBS_UNIT_ALLOC
    return (obs, nxt, nxt)


def model_hash_insert(
    utype: int, guid: int, flags: int, existing_guids: list[int], *, ignore_bit21: bool = False
) -> tuple[int, str, list[int]]:
    """Model of 0x00463A50 (ClientUnitHashInsert).
    Returns (ret_eax, table_name, final_bucket_guids_in_order).
    existing_guids is assumed descending as maintained by the engine.
    """
    use_local = ((flags >> 21) & 1) == 1 if not ignore_bit21 else False
    tname = "local" if use_local else "server"
    if guid in existing_guids:
        return (0, tname, list(existing_guids))
    # Insert in descending GUID order (0x00463B1F: while cur->guid > new->guid)
    out = list(existing_guids)
    pos = 0
    while pos < len(out) and out[pos] > guid:
        pos += 1
    out.insert(pos, guid)
    return (1, tname, out)


def model_clt_skill_do(
    skill_id: int,
    cltdofunc: int,
    item_clt_effect: int,
    is_item_cast: int,
    *,
    allow_item_eq_1: bool = False,
) -> tuple[str, int]:
    """Model of 0x004C6680 with cltmissile = -1.
    Returns ('ret', 0) or ('obs', obs_pc).
    """
    if skill_id < 0 or skill_id >= NUM_SKILLS:
        return ("ret", 0)
    if cltdofunc < 0 or cltdofunc >= 130:
        return ("ret", 0)
    idx = cltdofunc
    if is_item_cast != 0:
        cond = (item_clt_effect >= 1) if allow_item_eq_1 else (item_clt_effect > 1)
        if cond:
            idx = item_clt_effect
    slot_map = {1: OBS_SKILL_DO_01, 10: OBS_SKILL_DO_10_ITEM, 96: OBS_SKILL_DO_96_ITEM}
    if 0 <= idx < 130 and idx in slot_map:
        return ("obs", slot_map[idx])
    return ("obs", OBS_UNIT_GET_LIGHT_CLEAR)


def model_clt_missile_do(
    class_id: int, town_flag: int, pclt_do: int, *, allow_zero_id: bool = False
) -> tuple[str, int]:
    """Model of 0x004D2C70 with Flicker = 0 and valid room.
    Returns ('ret', None) or ('obs', obs_pc).
    """
    if class_id < 0 or class_id >= NUM_MISSILES:
        return ("obs", OBS_MISSILE_DESTROY)
    if (town_flag & 0x04) == 0:
        return ("obs", OBS_ROOM_IS_TOWN)
    ok_lo = (pclt_do >= 0) if allow_zero_id else (pclt_do > 0)
    if ok_lo and pclt_do < 91:
        if pclt_do == 1:
            return ("obs", OBS_MISS_DO_01)
        if pclt_do == 5:
            return ("obs", OBS_MISS_DO_05)
    return ("ret", 0)


def model_clt_missile_hit(
    pclt_hit: int, flags: int, *, treat_hit_unsigned: bool = False
) -> tuple[str, int]:
    """Model of 0x004D2D70 with target=NULL, HitSound=-1, ExplosionMissile=-1,
    TravelSound=-1, light=NULL.
    """
    val = (pclt_hit & 0xFFFF) if treat_hit_unsigned else (
        pclt_hit - 0x10000 if (pclt_hit & 0x8000) else pclt_hit
    )
    if 0 < val < 81:
        if val == 1:
            return ("obs", OBS_MISS_HIT_01)
        # val == 11 is NULL in g_CltMissileHitFuncs -> falls through to destroy!
    if (flags >> 21) & 1:
        return ("obs", OBS_UNIT_REMOVE_LOCAL)
    return ("obs", OBS_UNIT_REMOVE_SERVER)


def model_flicker(
    frame_fp: int, cur_rad_raw: int, light_base: int, flicker: int, lo: int, hi: int,
    *, wrong_frame_mask: bool = False,
) -> tuple[str, int, int, int]:
    """Model of 0x004CD1C0 (ClientMissileFlicker).
    Returns ('ret', 0, lo, hi) or ('obs', new_radius, new_lo, new_hi).
    """
    mask = 0x100 if wrong_frame_mask else 0x300
    if (frame_fp & mask) != 0:
        return ("ret", 0, lo, hi)
    # 0x00474350 returns cur_rad_raw >> 3 (arithmetic)
    cur_rad = cur_rad_raw >> 3
    if cur_rad < light_base:
        return ("ret", 0, lo, hi)
    r, nlo, nhi = rng_range_b(lo, hi, flicker)
    return ("obs", light_base + r, nlo, nhi)


def model_skill_st07(
    skill_id: int, aurastate: int, has_state: bool, *, invert_result: bool = False
) -> int:
    """Model of 0x004F23E0 (CltSkillSt07, Cloak of Shadows)."""
    if skill_id < 0 or skill_id >= NUM_SKILLS:
        return 0
    if aurastate < 0 or aurastate >= NUM_STATES:
        return 0
    res = 0 if has_state else 1
    return (1 - res) if invert_result else res


def model_miss_hit19(
    sub1: int, sub2: int, lo: int, hi: int, *, exclusive_upper: bool = False
) -> tuple[str, int, int, int]:
    """Model of 0x004CFC80 (CltMissHit19, Blizzard shards)."""
    if sub1 < 0:
        return ("ret", 1, lo, hi)
    chosen = sub1
    if sub2 > sub1:
        span = (sub2 - sub1) if exclusive_upper else (sub2 - sub1 + 1)
        r, lo, hi = rng_range_b(lo, hi, span)
        chosen = sub1 + r
    return ("obs", chosen, lo, hi)


def model_miss_hit14(
    sub1: int, sub2: int, lo: int, hi: int, *, skip_second_step: bool = False
) -> tuple[str, int, int, int]:
    """Model of 0x004CF640 (CltMissHit14, Freezing Arrow) when sub1 == -1, sub2 >= 0."""
    if sub2 < 0:
        return ("ret", 1, lo, hi)
    lo1, hi1 = lcg_step(lo, hi)
    if skip_second_step:
        return ("obs", sub2, lo1, hi1)
    lo2, hi2 = lcg_step(lo1, hi1)
    return ("obs", sub2, lo2, hi2)


# ---------------------------------------------------------------------------
# PE helper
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

def generate_cases(exe_path: Path, out_dir: Path, seed: int = 7823) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    exe_bytes = exe_path.read_bytes()
    rng = random.Random(seed)

    # Extract unmodified .rdata / .data tables from Game.exe
    const_blobs = [
        ("clt_skill_do_funcs.bin",   G_CLT_SKILL_DO_FUNCS,      130 * 4),
        ("clt_skill_do_count.bin",   G_CLT_SKILL_DO_COUNT,      4),
        ("clt_missile_do_count.bin", G_CLT_MISSILE_DO_COUNT,    4),
        ("clt_missile_do_funcs.bin", G_CLT_MISSILE_DO_FUNCS,    91 * 4),
        ("clt_missile_hit_count.bin",G_CLT_MISSILE_HIT_COUNT,   4),
        ("clt_missile_hit_funcs.bin",G_CLT_MISSILE_HIT_FUNCS,   81 * 4),
        ("bitmask_table.bin",        G_BITMASK_TABLE_VA,        32 * 4),
        ("freezing_tables.bin",      G_FREEZING_SHARD_TABLES_VA, 124),
    ]
    for fname, va, sz in const_blobs:
        (out_dir / fname).write_bytes(read_exe_va(exe_bytes, va, sz))

    # Zeroed initial hash tables (3072 bytes each)
    (out_dir / "zero_hash.bin").write_bytes(bytes(0x0C00))
    # Zeroed synthetic Skills and Missiles tables
    (out_dir / "zero_skills.bin").write_bytes(bytes(NUM_SKILLS * 0x23C))
    (out_dir / "zero_missiles.bin").write_bytes(bytes(NUM_MISSILES * 0x1A4))

    mem_lines = [
        "# Memory spec for run:2026-12-20-clt-effects-emu (Plan 0078 Phase 2c, ADR-0015)",
    ]
    for fname, va, _ in const_blobs:
        mem_lines.append(f"const load {va:08x} {out_dir / fname}")

    mem_lines.extend([
        f"dword {G_P_DATATABLES_VA:08x} {DATATABLES_VA:08x}",
        f"dword {DATATABLES_VA + 0x0C4:08x} {NUM_STATES:08x}",
        f"dword {DATATABLES_VA + 0xA80:08x} 00000000",
        f"dword {DATATABLES_VA + 0xB64:08x} {MISSILES_VA:08x}",
        f"dword {DATATABLES_VA + 0xB6C:08x} {NUM_MISSILES:08x}",
        f"dword {DATATABLES_VA + 0xB98:08x} {SKILLS_TBL_VA:08x}",
        f"dword {DATATABLES_VA + 0xBA0:08x} {NUM_SKILLS:08x}",
        f"dword 0096c6b4 00000000",
        f"dword {G_CLIENT_LOCAL_UNIT_ID_SEQ:08x} 00000001",
        f"load {G_CLIENT_LOCAL_UNIT_HASH:08x} {out_dir / 'zero_hash.bin'}",
        f"load {G_CLIENT_SERVER_UNIT_HASH:08x} {out_dir / 'zero_hash.bin'}",
        f"load {SKILLS_TBL_VA:08x} {out_dir / 'zero_skills.bin'}",
        f"load {MISSILES_VA:08x} {out_dir / 'zero_missiles.bin'}",
        f"observe {OBS_MONSTER_INIT_LOCAL:08x}",
        f"observe {OBS_UNIT_ALLOC:08x}",
        f"observe {OBS_SKILL_DO_01:08x}",
        f"observe {OBS_SKILL_DO_10_ITEM:08x}",
        f"observe {OBS_SKILL_DO_96_ITEM:08x}",
        f"observe {OBS_UNIT_GET_LIGHT_CLEAR:08x}",
        f"observe {OBS_MISSILE_DESTROY:08x}",
        f"observe {OBS_ROOM_IS_TOWN:08x}",
        f"observe {OBS_MISS_DO_01:08x}",
        f"observe {OBS_MISS_DO_05:08x}",
        f"observe {OBS_MISS_HIT_01:08x}",
        f"observe {OBS_UNIT_REMOVE_LOCAL:08x}",
        f"observe {OBS_UNIT_REMOVE_SERVER:08x}",
        f"observe {OBS_LIGHT_SET_RADIUS:08x}",
        f"observe {OBS_CLT_MISS_CREATE_SUB:08x}",
        f"observe {OBS_FATAL_ASSERT:08x}",
    ])
    (out_dir / "mem.spec").write_text("\n".join(mem_lines) + "\n")

    cases_lines: list[str] = []
    meta: list[dict] = []

    def add_case(entry: dict, pre_lines: list[str], call_line: str, post_lines: list[str] | None = None) -> None:
        entry["idx"] = len(meta) + 1
        meta.append(entry)
        cases_lines.extend(pre_lines)
        if post_lines:
            cases_lines.extend(post_lines)
        cases_lines.append(call_line)

    # ------------------------------------------------------------------
    # Family 1: ClientUnitCreateLocal (0x00466730) — ID seq & wrap
    # ------------------------------------------------------------------
    for seq_in in (0, 1, 0x1234, 0xFFFFFFFD, 0xFFFFFFFE):
        for utype in (1, 3):
            pre = [f"w {G_CLIENT_LOCAL_UNIT_ID_SEQ:08x} {struct.pack('<I', seq_in).hex()}"]
            # __fastcall(ecx=classId, edx=x, stack=[y, unitType, mode])
            call = f"call {FN_CLIENT_UNIT_CREATE_LOCAL:08x} 10 64 c8 {utype:x} 0"
            post = [f"d {G_CLIENT_LOCAL_UNIT_ID_SEQ:08x} 4"]
            add_case(
                {"family": "unit_create_local", "seq_in": seq_in, "unit_type": utype},
                pre, call, post,
            )

    # ------------------------------------------------------------------
    # Family 2: ClientUnitHashInsert (0x00463A50) — bit-21 routing
    # ------------------------------------------------------------------
    # Calling convention: ESI = unit ptr (usercall), returns EAX = 1 inserted / 0 dup
    hash_scenarios = [
        # (utype, guid, flags, existing_guids)
        (3, 0x00000001, 0x00600000, []),                  # local missile into empty bucket
        (3, 0x00000001, 0x00000000, []),                  # server missile into empty bucket
        (1, 0x00000081, 0x00200000, [0x00000101]),        # local monster behind higher GUID
        (1, 0x00000181, 0x00200000, [0x00000101]),        # local monster ahead of lower GUID
        (3, 0x00000081, 0x00600000, [0x00000201, 0x00000001]),  # insert middle descending
        (3, 0x00000081, 0x00600000, [0x00000081]),        # duplicate local GUID -> ret 0
        (0, 0x00000005, 0x00000000, [0x00000085, 0x00000005]),  # duplicate server GUID -> ret 0
        (0, 0x00000105, 0x00000000, [0x00000085]),        # server player ahead of lower GUID
        (4, 0x1234567F, 0x00200000, []),                  # item type bucket 0x7F local
        (4, 0x1234567F, 0x00000000, []),                  # item type bucket 0x7F server
    ]
    for utype, guid, flags, existing in hash_scenarios:
        pre: list[str] = []
        bucket = guid & 0x7F
        local_slot_va = G_CLIENT_LOCAL_UNIT_HASH + utype * 0x200 + bucket * 4
        server_slot_va = G_CLIENT_SERVER_UNIT_HASH + utype * 0x200 + bucket * 4
        # Build unit A (the one being inserted)
        ua = bytearray(0x100)
        struct.pack_into("<I", ua, 0x00, utype)
        struct.pack_into("<I", ua, 0x0C, guid)
        struct.pack_into("<I", ua, 0xC4, flags)
        pre.append(f"w {UNIT_A_VA:08x} {ua.hex()}")
        # Build pre-existing chain in the target table
        target_slot_va = local_slot_va if ((flags >> 21) & 1) else server_slot_va
        existing_vas = [UNIT_B_VA, UNIT_C_VA]
        if existing:
            pre.append(f"w {target_slot_va:08x} {struct.pack('<I', existing_vas[0]).hex()}")
            for idx_e, eg in enumerate(existing):
                ue = bytearray(0x100)
                struct.pack_into("<I", ue, 0x00, utype)
                struct.pack_into("<I", ue, 0x0C, eg)
                struct.pack_into("<I", ue, 0xC4, flags)
                nxt_va = existing_vas[idx_e + 1] if idx_e + 1 < len(existing) else 0
                struct.pack_into("<I", ue, 0xE4, nxt_va)
                pre.append(f"w {existing_vas[idx_e]:08x} {ue.hex()}")
        pre.append(f"r esi {UNIT_A_VA:x}")
        call = f"call {FN_CLIENT_UNIT_HASH_INSERT:08x} 0 0"
        post = [
            f"d {local_slot_va:08x} 4",
            f"d {server_slot_va:08x} 4",
            f"d {UNIT_A_VA + 0xE4:08x} 4",
            f"d {UNIT_B_VA + 0xE4:08x} 4",
            f"d {UNIT_C_VA + 0xE4:08x} 4",
        ]
        add_case(
            {
                "family": "hash_insert",
                "utype": utype,
                "guid": guid,
                "flags": flags,
                "existing": existing,
                "local_slot_va": local_slot_va,
                "server_slot_va": server_slot_va,
            },
            pre, call, post,
        )

    # ------------------------------------------------------------------
    # Family 3: CltSkillDo (0x004C6680) — bounds & ItemCltEffect override
    # ------------------------------------------------------------------
    # __fastcall(ecx=caster, edx=skillId, stack=[level, isItemCast])
    skill_do_scenarios = [
        (-1, 1, 0, 0),       # negative skillId -> ret 0
        (16, 1, 0, 0),       # OOB skillId -> ret 0
        (2, -1, 0, 0),       # negative cltdofunc -> ret 0
        (2, 130, 0, 0),      # OOB cltdofunc (== count 130) -> ret 0
        (2, 1, 10, 0),       # normal cast: ignores ItemCltEffect=10 -> slot 1
        (2, 1, 10, 1),       # item cast: ItemCltEffect=10 (>1) -> slot 10 (Frost Nova/Nova)
        (2, 1, 96, 1),       # item cast: ItemCltEffect=96 (>1) -> slot 96 (Chain Lightning)
        (2, 1, 1, 1),        # item cast: ItemCltEffect=1 (<=1) -> stays slot 1!
        (2, 0, 1, 1),        # item cast: cltdofunc=0, ItemCltEffect=1 (<=1) -> stays slot 0 (proves >1 not >=1)
        (2, 1, 0, 1),        # item cast: ItemCltEffect=0 -> stays slot 1
        (2, 1, 130, 1),      # item cast: ItemCltEffect=130 (OOB) -> skips table -> OBS_UNIT_GET_LIGHT_CLEAR
        (2, 0, 0, 0),        # slot 0 is NULL -> skips table -> OBS_UNIT_GET_LIGHT_CLEAR
        (2, 0, 10, 1),       # slot 0 overridden by ItemCltEffect=10 -> slot 10!
    ]
    for sid, cdo, ice, is_item in skill_do_scenarios:
        pre = []
        ua = bytearray(0x100)
        pre.append(f"w {UNIT_A_VA:08x} {ua.hex()}")
        if 0 <= sid < NUM_SKILLS:
            rec = bytearray(0x23C)
            struct.pack_into("<h", rec, 0xE8, -1)          # cltmissile = -1 (skip missile spawn)
            struct.pack_into("<h", rec, 0xF4, cdo)         # cltdofunc
            struct.pack_into("<h", rec, 0x16C, ice)        # ItemCltEffect
            pre.append(f"w {SKILLS_TBL_VA + sid * 0x23C:08x} {rec.hex()}")
        call = f"call {FN_CLT_SKILL_DO:08x} {UNIT_A_VA:x} {sid & 0xFFFFFFFF:x} 5 {is_item:x}"
        add_case(
            {"family": "clt_skill_do", "skill_id": sid, "cltdofunc": cdo,
             "item_clt_effect": ice, "is_item_cast": is_item},
            pre, call,
        )

    # ------------------------------------------------------------------
    # Family 4: CltMissileDo (0x004D2C70) — bounds & Town gate
    # ------------------------------------------------------------------
    mdo_scenarios = [
        (-1, 0x04, 1),    # invalid classId -> OBS_MISSILE_DESTROY
        (16, 0x04, 1),    # OOB classId -> OBS_MISSILE_DESTROY
        (3, 0x00, 1),     # Town bit clear -> calls OBS_ROOM_IS_TOWN
        (3, 0x04, 1),     # Town bit set, pCltDoFunc=1 -> OBS_MISS_DO_01
        (3, 0x04, 5),     # Town bit set, pCltDoFunc=5 -> OBS_MISS_DO_05
        (3, 0x04, 0),     # pCltDoFunc=0 (<=0) -> ret
        (3, 0x04, -1),    # pCltDoFunc=-1 -> ret
        (3, 0x04, 91),    # pCltDoFunc=91 (>=91) -> ret
    ]
    for cid, flags5, pmdo in mdo_scenarios:
        pre = []
        ua = bytearray(0x100)
        struct.pack_into("<I", ua, 0x00, 3)         # type = missile
        struct.pack_into("<i", ua, 0x04, cid)       # classId
        struct.pack_into("<I", ua, 0x2C, PATH_VA)   # path ptr
        path_b = bytearray(0x40)
        struct.pack_into("<I", path_b, 0x1C, ROOM_VA)
        pre.append(f"w {UNIT_A_VA:08x} {ua.hex()}")
        pre.append(f"w {PATH_VA:08x} {path_b.hex()}")
        if 0 <= cid < NUM_MISSILES:
            mrec = bytearray(0x1A4)
            mrec[0x05] = flags5
            struct.pack_into("<h", mrec, 0x08, pmdo)
            mrec[0x131] = 0  # Flicker = 0
            pre.append(f"w {MISSILES_VA + cid * 0x1A4:08x} {mrec.hex()}")
        call = f"call {FN_CLT_MISSILE_DO:08x} {UNIT_A_VA:x} 0"
        add_case(
            {"family": "clt_missile_do", "class_id": cid, "town_flag": flags5, "pclt_do": pmdo},
            pre, call,
        )

    # ------------------------------------------------------------------
    # Family 5: CltMissileHit (0x004D2D70) — bounds, NULL slot 11, *16, bit-21 remove
    # ------------------------------------------------------------------
    mhit_scenarios = [
        (1, 0x00600000),      # valid pCltHitFunc=1 -> OBS_MISS_HIT_01
        (11, 0x00600000),     # desertfireball NULL slot 11 -> skips -> OBS_UNIT_REMOVE_LOCAL
        (11, 0x00000000),     # NULL slot 11 with server flags -> OBS_UNIT_REMOVE_SERVER
        (0, 0x00600000),      # pCltHitFunc=0 -> skips -> OBS_UNIT_REMOVE_LOCAL
        (81, 0x00600000),     # OOB pCltHitFunc=81 -> skips -> OBS_UNIT_REMOVE_LOCAL
        (64952, 0x00600000),  # row 568 '*16' (-584 as s16) -> rejected -> OBS_UNIT_REMOVE_LOCAL
        (64952, 0x00000000),  # row 568 '*16' server flags -> OBS_UNIT_REMOVE_SERVER
    ]
    for pmhit, uflags in mhit_scenarios:
        pre = []
        ua = bytearray(0x100)
        struct.pack_into("<I", ua, 0x00, 3)         # type = missile
        struct.pack_into("<I", ua, 0x04, 4)         # classId = 4
        struct.pack_into("<I", ua, 0x0C, 0x42)      # guid
        struct.pack_into("<I", ua, 0x64, 0)         # light = NULL
        struct.pack_into("<I", ua, 0xC4, uflags)    # flags
        struct.pack_into("<I", ua, 0xC8, 0)         # flagsEx (bit 10 clear -> FindOwner returns 0)
        mrec = bytearray(0x1A4)
        struct.pack_into("<H", mrec, 0x0A, pmhit & 0xFFFF)  # pCltHitFunc
        struct.pack_into("<h", mrec, 0x12, -1)      # TravelSound = -1
        struct.pack_into("<h", mrec, 0x14, -1)      # HitSound = -1
        struct.pack_into("<h", mrec, 0x16, -1)      # ExplosionMissile = -1
        pre.append(f"w {UNIT_A_VA:08x} {ua.hex()}")
        pre.append(f"w {MISSILES_VA + 4 * 0x1A4:08x} {mrec.hex()}")
        call = f"call {FN_CLT_MISSILE_HIT:08x} {UNIT_A_VA:x} 0"
        add_case(
            {"family": "clt_missile_hit", "pclt_hit": pmhit, "flags": uflags},
            pre, call,
        )

    # ------------------------------------------------------------------
    # Family 6: ClientMissileFlicker (0x004CD1C0) — frame mask & missile+0x20 RNG
    # ------------------------------------------------------------------
    # __usercall(EBX = missile)
    flicker_cases = [
        (0x0000, 8 << 3, 5, 2, 0x12345678, 666),
        (0x0100, 8 << 3, 5, 2, 0x12345678, 666),  # frameFp & 0x300 != 0 -> skip
        (0x0200, 8 << 3, 5, 2, 0x12345678, 666),  # frameFp & 0x300 != 0 -> skip
        (0x0300, 8 << 3, 5, 2, 0x12345678, 666),  # frameFp & 0x300 != 0 -> skip
        (0x0400, 8 << 3, 5, 4, 0xCAFEBABE, 1),    # frameFp & 0x300 == 0 -> fires!
        (0x0400, 4 << 3, 5, 4, 0xCAFEBABE, 1),    # curRad (4) < Light (5) -> skip
        (0x0800, 5 << 3, 5, 3, 0x00000001, 0),    # non-pow2 Flicker=3
        (0x0C00, 10 << 3, 7, 1, 0xDEADBEEF, 42),  # Flicker=1
    ]
    for _ in range(8):
        flicker_cases.append((
            rng.choice([0x0000, 0x0400, 0x0800]),
            rng.randint(6, 15) << 3,
            rng.randint(1, 6),
            rng.choice([1, 2, 3, 4]),
            rng.getrandbits(32),
            rng.getrandbits(32),
        ))
    for frame_fp, cur_rad_raw, lbase, flick, slo, shi in flicker_cases:
        pre = []
        ua = bytearray(0x100)
        struct.pack_into("<I", ua, 0x00, 3)
        struct.pack_into("<I", ua, 0x04, 5)
        struct.pack_into("<II", ua, 0x20, slo, shi)
        struct.pack_into("<I", ua, 0x44, frame_fp)
        struct.pack_into("<I", ua, 0x64, LIGHT_VA)
        lb = bytearray(0x40)
        struct.pack_into("<i", lb, 0x18, cur_rad_raw)
        mrec = bytearray(0x1A4)
        mrec[0x130] = lbase
        mrec[0x131] = flick
        pre.append(f"w {UNIT_A_VA:08x} {ua.hex()}")
        pre.append(f"w {LIGHT_VA:08x} {lb.hex()}")
        pre.append(f"w {MISSILES_VA + 5 * 0x1A4:08x} {mrec.hex()}")
        pre.append(f"r ebx {UNIT_A_VA:x}")
        call = f"call {FN_CLT_MISSILE_FLICKER:08x} 0 0"
        post = [f"d {UNIT_A_VA + 0x20:08x} 8"]
        add_case(
            {
                "family": "flicker",
                "frame_fp": frame_fp,
                "cur_rad_raw": cur_rad_raw,
                "light_base": lbase,
                "flicker": flick,
                "lo": slo,
                "hi": shi,
            },
            pre, call, post,
        )

    # ------------------------------------------------------------------
    # Family 7: CltSkillSt07 (0x004F23E0, Cloak of Shadows) — full to ret
    # ------------------------------------------------------------------
    # __fastcall(ecx=caster, edx=skillId, stack=[level])
    st07_cases = [
        (-1, 153, False),
        (16, 153, False),
        (6, -1, False),
        (6, 180, False),    # aurastate == NUM_STATES -> 0
        (6, 153, False),    # not cloaked -> returns 1
        (6, 153, True),     # already cloaked (state 153 bit set) -> returns 0
        (6, 0, False),      # state 0 clear -> 1
        (6, 0, True),       # state 0 set -> 0
        (6, 31, True),      # word boundary state 31 set -> 0
        (6, 32, False),     # word boundary state 32 clear -> 1
    ]
    for sid, astate, has_st in st07_cases:
        pre = []
        ua = bytearray(0x100)
        struct.pack_into("<I", ua, 0x00, 0)           # type = player
        struct.pack_into("<I", ua, 0x5C, STATLIST_VA)
        sl = bytearray(0x80)
        struct.pack_into("<I", sl, 0x10, 0x80000000)  # extended statlist flag
        struct.pack_into("<I", sl, 0x58, STATEBITS_VA)
        bits = bytearray(32)
        if has_st and 0 <= astate < 256:
            w_idx = astate >> 5
            cur = struct.unpack_from("<I", bits, w_idx * 4)[0]
            struct.pack_into("<I", bits, w_idx * 4, cur | (1 << (astate & 31)))
        pre.append(f"w {UNIT_A_VA:08x} {ua.hex()}")
        pre.append(f"w {STATLIST_VA:08x} {sl.hex()}")
        pre.append(f"w {STATEBITS_VA:08x} {bits.hex()}")
        if 0 <= sid < NUM_SKILLS:
            srec = bytearray(0x23C)
            struct.pack_into("<h", srec, 0x80, astate)
            pre.append(f"w {SKILLS_TBL_VA + sid * 0x23C:08x} {srec.hex()}")
        call = f"call {FN_CLT_SKILL_ST07_CLOAK:08x} {UNIT_A_VA:x} {sid & 0xFFFFFFFF:x} 1"
        add_case(
            {"family": "skill_st07", "skill_id": sid, "aurastate": astate, "has_state": has_st},
            pre, call,
        )

    # ------------------------------------------------------------------
    # Family 8: CltMissHit19 (0x004CFC80, Blizzard) — inclusive RNG_RangeB
    # ------------------------------------------------------------------
    hit19_cases = [
        (-1, -1, 0x11111111, 666),
        (272, -1, 0x11111111, 666),     # sub2 <= sub1 -> deterministic sub1, 0 RNG steps
        (272, 272, 0x11111111, 666),    # sub2 == sub1 -> deterministic sub1, 0 RNG steps
        (272, 274, 0x12345678, 666),    # icebreaksmall..icebreaklarge (3 choices, inclusive!)
        (272, 274, 0x00000001, 0),
        (272, 274, 0xCAFEBABE, 99),
        (272, 275, 0xDEADBEEF, 7),      # power-of-2 span = 4
    ]
    for _ in range(10):
        hit19_cases.append((272, 274, rng.getrandbits(32), rng.getrandbits(32)))
    for sub1, sub2, slo, shi in hit19_cases:
        pre = []
        ua = bytearray(0x100)
        struct.pack_into("<I", ua, 0x00, 3)
        struct.pack_into("<I", ua, 0x04, 7)
        struct.pack_into("<I", ua, 0x14, MISSDATA_VA)
        struct.pack_into("<II", ua, 0x20, slo, shi)
        md = bytearray(0x40)
        struct.pack_into("<hh", md, 0x0A, 12, 59)  # level=12, skill=59 (Blizzard)
        mrec = bytearray(0x1A4)
        struct.pack_into("<hh", mrec, 0x2C, sub1, sub2)
        pre.append(f"w {UNIT_A_VA:08x} {ua.hex()}")
        pre.append(f"w {MISSDATA_VA:08x} {md.hex()}")
        pre.append(f"w {MISSILES_VA + 7 * 0x1A4:08x} {mrec.hex()}")
        call = f"call {FN_CLT_MISS_HIT19_BLIZZARD:08x} {UNIT_A_VA:x} 0"
        post = [f"d {UNIT_A_VA + 0x20:08x} 8"]
        add_case(
            {"family": "miss_hit19", "sub1": sub1, "sub2": sub2, "lo": slo, "hi": shi},
            pre, call, post,
        )

    # ------------------------------------------------------------------
    # Family 9: CltMissHit14 (0x004CF640, Freezing Arrow) — 2-step LCG
    # ------------------------------------------------------------------
    hit14_cases = [
        (-1, -1, 0x12345678, 666),
        (-1, 273, 0x12345678, 666),
        (-1, 273, 0x00000001, 0),
        (-1, 273, 0xCAFEBABE, 13),
        (-1, 273, 0xFFFFFFFF, 0xFFFFFFFF),
    ]
    for _ in range(8):
        hit14_cases.append((-1, 273, rng.getrandbits(32), rng.getrandbits(32)))
    for sub1, sub2, slo, shi in hit14_cases:
        pre = []
        ua = bytearray(0x100)
        struct.pack_into("<I", ua, 0x00, 3)
        struct.pack_into("<I", ua, 0x04, 8)
        struct.pack_into("<I", ua, 0x14, MISSDATA_VA)
        struct.pack_into("<II", ua, 0x20, slo, shi)
        struct.pack_into("<I", ua, 0x2C, 0)  # path=NULL -> x=0, y=0 cleanly
        md = bytearray(0x40)
        struct.pack_into("<hh", md, 0x0A, 10, 31)  # level=10, skill=31 (Freezing Arrow)
        mrec = bytearray(0x1A4)
        struct.pack_into("<hh", mrec, 0x2C, sub1, sub2)
        pre.append(f"w {UNIT_A_VA:08x} {ua.hex()}")
        pre.append(f"w {MISSDATA_VA:08x} {md.hex()}")
        pre.append(f"w {MISSILES_VA + 8 * 0x1A4:08x} {mrec.hex()}")
        call = f"call {FN_CLT_MISS_HIT14_FREEZING:08x} {UNIT_A_VA:x} 0"
        post = [f"d {UNIT_A_VA + 0x20:08x} 8"]
        add_case(
            {"family": "miss_hit14", "sub1": sub1, "sub2": sub2, "lo": slo, "hi": shi},
            pre, call, post,
        )

    (out_dir / "cases.txt").write_text("\n".join(cases_lines) + "\n")
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"Generated {len(meta)} cases in {out_dir}")


# ---------------------------------------------------------------------------
# Trace parsing & checking
# ---------------------------------------------------------------------------

def parse_trace(trace_path: Path) -> tuple[dict[int, dict], list[str], list[str]]:
    cases: dict[int, dict] = {}
    reads: list[str] = []
    writes: list[str] = []
    cur_idx: int | None = None
    for raw in trace_path.read_text().splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("C "):
            toks = line.split()
            idx = int(toks[1])
            cur_idx = idx
            rec: dict = {"raw": line, "dumps": {}}
            if toks[3] == "OBS":
                rec["kind"] = "obs"
                rec["obs_pc"] = int(toks[4], 16)
                regs: dict[str, int] = {}
                for t in toks[5:]:
                    if "=" in t:
                        k, v = t.split("=", 1)
                        regs[k] = int(v, 16) if k != "steps" else int(v)
                rec["regs"] = regs
            elif toks[3] == "STOP":
                rec["kind"] = "stop"
                rec["stop_pc"] = int(toks[4], 16)
                rec["msg"] = " ".join(toks[6:])
            else:
                rec["kind"] = "ret"
                regs = {}
                for t in toks[3:]:
                    if "=" in t:
                        k, v = t.split("=", 1)
                        regs[k] = int(v, 16) if k not in ("pop", "steps") else int(v)
                rec["regs"] = regs
            cases[idx] = rec
        elif line.startswith("A ") and cur_idx is not None:
            cases[cur_idx]["stack"] = bytes.fromhex(line[2:].strip())
        elif line.startswith("D ") and cur_idx is not None:
            _, addr_s, hex_s = line.split(None, 2)
            cases[cur_idx]["dumps"][int(addr_s, 16)] = bytes.fromhex(hex_s)
        elif line.startswith("R "):
            reads.append(line)
        elif line.startswith("W "):
            writes.append(line)
    return cases, reads, writes


def check_cases(out_dir: Path) -> int:
    meta = json.loads((out_dir / "meta.json").read_text())
    traces, reads, writes = parse_trace(out_dir / "trace.out")

    counts: dict[str, list[int]] = {}  # family -> [total, ok]
    mismatches: list[str] = []

    def bump(fam: str, ok: bool, msg: str = "") -> None:
        c = counts.setdefault(fam, [0, 0])
        c[0] += 1
        if ok:
            c[1] += 1
        else:
            mismatches.append(f"[{fam}] {msg}")

    for m in meta:
        idx = m["idx"]
        fam = m["family"]
        tr = traces.get(idx)
        if tr is None:
            bump(fam, False, f"case {idx}: missing trace")
            continue
        if tr["kind"] == "stop":
            bump(fam, False, f"case {idx}: unexpected STOP at {tr['stop_pc']:#x}: {tr['msg']}")
            continue

        if fam == "unit_create_local":
            exp_obs, exp_id, exp_seq = model_unit_create_local(m["seq_in"], m["unit_type"])
            got_seq = struct.unpack("<I", tr["dumps"][G_CLIENT_LOCAL_UNIT_ID_SEQ])[0]
            ok = (tr["kind"] == "obs" and tr["obs_pc"] == exp_obs and got_seq == exp_seq)
            bump(fam, ok, f"case {idx}: got {tr['kind']} {tr.get('obs_pc',0):#x} seq={got_seq:#x} exp {exp_obs:#x} seq={exp_seq:#x}")

        elif fam == "hash_insert":
            exp_ret, exp_tbl, exp_order = model_hash_insert(
                m["utype"], m["guid"], m["flags"], m["existing"]
            )
            got_ret = tr["regs"]["eax"]
            loc_head = struct.unpack("<I", tr["dumps"][m["local_slot_va"]])[0]
            srv_head = struct.unpack("<I", tr["dumps"][m["server_slot_va"]])[0]
            other_head = srv_head if exp_tbl == "local" else loc_head
            active_head = loc_head if exp_tbl == "local" else srv_head
            # Reconstruct GUID chain in active table
            va_to_guid = {UNIT_A_VA: m["guid"]}
            if len(m["existing"]) >= 1:
                va_to_guid[UNIT_B_VA] = m["existing"][0]
            if len(m["existing"]) >= 2:
                va_to_guid[UNIT_C_VA] = m["existing"][1]
            va_to_next = {
                UNIT_A_VA: struct.unpack("<I", tr["dumps"][UNIT_A_VA + 0xE4])[0],
                UNIT_B_VA: struct.unpack("<I", tr["dumps"][UNIT_B_VA + 0xE4])[0],
                UNIT_C_VA: struct.unpack("<I", tr["dumps"][UNIT_C_VA + 0xE4])[0],
            }
            got_order: list[int] = []
            cur = active_head
            while cur != 0 and len(got_order) < 8:
                got_order.append(va_to_guid[cur])
                cur = va_to_next[cur]
            ok = (
                tr["kind"] == "ret"
                and got_ret == exp_ret
                and other_head == 0
                and got_order == exp_order
            )
            bump(fam, ok, f"case {idx}: ret={got_ret}/{exp_ret} other={other_head:#x} order={got_order}/{exp_order}")

        elif fam == "clt_skill_do":
            exp_kind, exp_val = model_clt_skill_do(
                m["skill_id"], m["cltdofunc"], m["item_clt_effect"], m["is_item_cast"]
            )
            if exp_kind == "ret":
                ok = (tr["kind"] == "ret" and tr["regs"]["eax"] == exp_val)
            else:
                ok = (tr["kind"] == "obs" and tr["obs_pc"] == exp_val)
            bump(fam, ok, f"case {idx}: got {tr['kind']} {tr.get('obs_pc', tr['regs'].get('eax',0)):#x} exp {exp_kind} {exp_val:#x}")

        elif fam == "clt_missile_do":
            exp_kind, exp_val = model_clt_missile_do(m["class_id"], m["town_flag"], m["pclt_do"])
            if exp_kind == "ret":
                ok = (tr["kind"] == "ret")
            else:
                ok = (tr["kind"] == "obs" and tr["obs_pc"] == exp_val)
            bump(fam, ok, f"case {idx}: got {tr['kind']} {tr.get('obs_pc',0):#x} exp {exp_kind} {exp_val:#x}")

        elif fam == "clt_missile_hit":
            exp_kind, exp_val = model_clt_missile_hit(m["pclt_hit"], m["flags"])
            ok = (tr["kind"] == "obs" and tr["obs_pc"] == exp_val)
            bump(fam, ok, f"case {idx}: got {tr['kind']} {tr.get('obs_pc',0):#x} exp obs {exp_val:#x}")

        elif fam == "flicker":
            exp_kind, exp_rad, exp_lo, exp_hi = model_flicker(
                m["frame_fp"], m["cur_rad_raw"], m["light_base"], m["flicker"], m["lo"], m["hi"]
            )
            got_lo, got_hi = struct.unpack("<II", tr["dumps"][UNIT_A_VA + 0x20])
            if exp_kind == "ret":
                ok = (tr["kind"] == "ret" and got_lo == exp_lo and got_hi == exp_hi)
            else:
                ok = (
                    tr["kind"] == "obs"
                    and tr["obs_pc"] == OBS_LIGHT_SET_RADIUS
                    and tr["regs"]["edx"] == exp_rad
                    and got_lo == exp_lo
                    and got_hi == exp_hi
                )
            bump(fam, ok, f"case {idx}: got {tr['kind']} rad={tr['regs'].get('edx')} seed=({got_lo:#x},{got_hi:#x}) exp {exp_kind} rad={exp_rad} seed=({exp_lo:#x},{exp_hi:#x})")

        elif fam == "skill_st07":
            exp_ret = model_skill_st07(m["skill_id"], m["aurastate"], m["has_state"])
            ok = (tr["kind"] == "ret" and tr["regs"]["eax"] == exp_ret)
            bump(fam, ok, f"case {idx}: got eax={tr['regs'].get('eax')} exp {exp_ret}")

        elif fam == "miss_hit19":
            exp_kind, exp_val, exp_lo, exp_hi = model_miss_hit19(
                m["sub1"], m["sub2"], m["lo"], m["hi"]
            )
            got_lo, got_hi = struct.unpack("<II", tr["dumps"][UNIT_A_VA + 0x20])
            if exp_kind == "ret":
                ok = (tr["kind"] == "ret" and tr["regs"]["eax"] == exp_val and got_lo == exp_lo and got_hi == exp_hi)
            else:
                ok = (
                    tr["kind"] == "obs"
                    and tr["obs_pc"] == OBS_CLT_MISS_CREATE_SUB
                    and tr["regs"]["edx"] == exp_val
                    and got_lo == exp_lo
                    and got_hi == exp_hi
                )
            bump(fam, ok, f"case {idx}: got {tr['kind']} edx={tr['regs'].get('edx')} seed=({got_lo:#x},{got_hi:#x}) exp {exp_kind} {exp_val} ({exp_lo:#x},{exp_hi:#x})")

        elif fam == "miss_hit14":
            exp_kind, exp_val, exp_lo, exp_hi = model_miss_hit14(
                m["sub1"], m["sub2"], m["lo"], m["hi"]
            )
            got_lo, got_hi = struct.unpack("<II", tr["dumps"][UNIT_A_VA + 0x20])
            if exp_kind == "ret":
                ok = (tr["kind"] == "ret" and tr["regs"]["eax"] == exp_val and got_lo == exp_lo and got_hi == exp_hi)
            else:
                ok = (
                    tr["kind"] == "obs"
                    and tr["obs_pc"] == OBS_CLT_MISS_CREATE_SUB
                    and tr["regs"]["edx"] == exp_val
                    and got_lo == exp_lo
                    and got_hi == exp_hi
                )
            bump(fam, ok, f"case {idx}: got {tr['kind']} edx={tr['regs'].get('edx')} seed=({got_lo:#x},{got_hi:#x}) exp {exp_kind} {exp_val} ({exp_lo:#x},{exp_hi:#x})")

    # ------------------------------------------------------------------
    # Single-branch negative controls (each perturbation MUST fail >= 1 case)
    # ------------------------------------------------------------------
    neg_controls: list[tuple[str, int]] = []

    def run_neg(name: str, check_fn) -> None:
        fails = 0
        for m in meta:
            tr = traces[m["idx"]]
            if not check_fn(m, tr):
                fails += 1
        neg_controls.append((name, fails))

    run_neg("unit_create_local: omit -1->0 wrap", lambda m, tr: (
        True if m["family"] != "unit_create_local" else (
            struct.unpack("<I", tr["dumps"][G_CLIENT_LOCAL_UNIT_ID_SEQ])[0]
            == model_unit_create_local(m["seq_in"], m["unit_type"], skip_wrap=True)[2]
        )
    ))
    run_neg("hash_insert: ignore bit-21 local partition", lambda m, tr: (
        True if m["family"] != "hash_insert" else (
            struct.unpack("<I", tr["dumps"][m["server_slot_va"]])[0] != 0
            if not model_hash_insert(m["utype"], m["guid"], m["flags"], m["existing"], ignore_bit21=True)[1] == "local"
            else True
        )
    ))
    run_neg("clt_skill_do: ItemCltEffect >= 1 instead of > 1", lambda m, tr: (
        True if m["family"] != "clt_skill_do" else (
            (tr["kind"], tr.get("obs_pc", tr["regs"].get("eax", 0)))
            == model_clt_skill_do(m["skill_id"], m["cltdofunc"], m["item_clt_effect"], m["is_item_cast"], allow_item_eq_1=True)
        )
    ))
    run_neg("clt_missile_do: ignore Town bit (+0x05 bit 2)", lambda m, tr: (
        True if m["family"] != "clt_missile_do" else (
            m["town_flag"] != 0 or tr.get("obs_pc") != OBS_ROOM_IS_TOWN
        )
    ))
    run_neg("clt_missile_hit: ignore bit-21 local remove split", lambda m, tr: (
        True if m["family"] != "clt_missile_hit" else (
            tr.get("obs_pc") != OBS_UNIT_REMOVE_LOCAL
        )
    ))
    run_neg("flicker: mask 0x100 instead of 0x300", lambda m, tr: (
        True if m["family"] != "flicker" else (
            tr["kind"] == model_flicker(m["frame_fp"], m["cur_rad_raw"], m["light_base"], m["flicker"], m["lo"], m["hi"], wrong_frame_mask=True)[0]
        )
    ))
    run_neg("skill_st07: invert hasState return", lambda m, tr: (
        True if m["family"] != "skill_st07" else (
            tr["regs"]["eax"] == model_skill_st07(m["skill_id"], m["aurastate"], m["has_state"], invert_result=True)
        )
    ))
    run_neg("miss_hit19: exclusive upper bound (sub2 - sub1)", lambda m, tr: (
        True if m["family"] != "miss_hit19" else (
            tr["kind"] != "obs" or tr["regs"]["edx"] == model_miss_hit19(m["sub1"], m["sub2"], m["lo"], m["hi"], exclusive_upper=True)[1]
        )
    ))
    run_neg("miss_hit14: 1 LCG step instead of 2", lambda m, tr: (
        True if m["family"] != "miss_hit14" else (
            tr["kind"] != "obs" or struct.unpack("<II", tr["dumps"][UNIT_A_VA + 0x20]) == model_miss_hit14(m["sub1"], m["sub2"], m["lo"], m["hi"], skip_second_step=True)[2:]
        )
    ))

    # Print summary report
    total = sum(v[0] for v in counts.values())
    passed = sum(v[1] for v in counts.values())
    lines = [
        f"run:2026-12-20-clt-effects-emu  total={total}  passed={passed}  mismatches={len(mismatches)}",
        f"untraced_reads={len(reads)}  untraced_writes={len(writes)}",
        "",
        "Per-family results:",
    ]
    for fam, (tot, ok) in counts.items():
        lines.append(f"  {fam:<22s} {ok:3d} / {tot:3d}")
    lines.append("")
    lines.append("Negative controls (must fail >= 1 case each):")
    neg_ok = True
    for name, fails in neg_controls:
        status = "OK" if fails > 0 else "BROKEN(0 fails)"
        if fails == 0:
            neg_ok = False
        lines.append(f"  {name:<55s} fails={fails:2d}  [{status}]")
    if reads:
        lines.append("\nUntraced reads:")
        lines.extend("  " + r for r in reads[:20])
    if writes:
        lines.append("\nUntraced writes:")
        lines.extend("  " + w for w in writes[:20])
    if mismatches:
        lines.append("\nMismatches:")
        lines.extend("  " + x for x in mismatches[:20])

    report = "\n".join(lines) + "\n"
    (out_dir / "check.txt").write_text(report)
    print(report, end="")
    return 0 if (len(mismatches) == 0 and len(reads) == 0 and len(writes) == 0 and neg_ok) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["generate", "check"])
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--exe", type=Path, default=Path("workspace/install/app/game.exe"))
    args = ap.parse_args()
    if args.cmd == "generate":
        generate_cases(args.exe, args.out_dir)
        return 0
    return check_cases(args.out_dir)


if __name__ == "__main__":
    sys.exit(main())
