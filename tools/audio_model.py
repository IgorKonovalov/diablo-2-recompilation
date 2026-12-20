#!/usr/bin/env python3
"""Clean-room model and ADR-0015 Ghidra p-code emulation harness for Diablo II 1.14d client audio.

Covers (Plan 0081 Phase 2, docs/findings/client/0013-sound-engine-and-spatial.md,
0014-monsounds-music-and-speech.md):
  - SoundTablesLoad post-pass (0x00481950): baseSoundId, Group Size, numBlocks
  - SoundBuildPath (0x00482710): DATA\\GLOBAL\\SFX, DATA\\LOCAL\\SFX, DATA\\GLOBAL\\MUSIC
  - SoundGroupPick (0x00482680): client-seed LCG, history avoidance, Group Size <= 3 shrink
  - SoundVariantPick (0x004E0590): NPC greeting/goodbye/time-of-day picker + 20-try retry
  - SoundGetMinDist / SoundGetMaxDist (0x004825B0 / 0x00482610): Falloff 0..4
  - Sound3DTo2DPanVol (0x00516830): 3D-to-2D 6 dB/doubling rolloff + stereo pan
  - SoundChannelUpdateSpatial (0x004DFC20): volume multipliers, ducking, Falloff linear atten
  - SoundComparePriority (0x004B9DA0) & SoundChannelAlloc (0x004DFB50): 16-slot eviction
  - SpeechSoundFromTblKey (0x004E0650): 864-entry .tbl key -> Sounds.txt ID map

Usage:
  python3 -I tools/audio_model.py generate --out-dir workspace/logs/r81p2
  GHIDRA_HEADLESS_MAXMEM=3G GHIDRA_PROJ_DIR=workspace/ghidra-r81p2 \\
    tools/ghidra.sh emuboundary workspace/logs/r81p2/cases.txt workspace/logs/r81p2/mem.spec \\
    > workspace/logs/r81p2/emu.out
  python3 -I tools/audio_model.py check --out-dir workspace/logs/r81p2
  python3 -I tools/audio_model.py check-live workspace/logs/r81p3/r81p3-s1-*.log
"""

from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import math
import os
import random
import struct
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Constants of Game.exe (pinned 1.14d, image base 0x00400000)
# ---------------------------------------------------------------------------
LCG_MULT = 0x6AC690C5
SCALE_INV_320 = struct.unpack("<d", struct.pack("<d", 0.0031250000465661287))[0]
LN2_F32_AS_F64 = struct.unpack("<d", struct.pack("<f", math.log(2.0)) + b"\x00\x00\x00\x00")[0] if False else float(struct.unpack("<f", struct.pack("<f", math.log(2.0)))[0])

# Image addresses for emulation
VA_G_CLIENT_PLAYER = 0x007A6A70
VA_G_CLIENT_FRAME = 0x007A0498
VA_G_CLIENT_ACT = 0x007A0634
VA_G_SOUNDS_TABLE = 0x007BC9A0
VA_G_SOUNDS_COUNT = 0x007BC9A4
VA_G_SOUND_MIXER = 0x007C8C78
VA_G_CHANNELS = 0x007C8A78  # 16 * 0x20 = 0x200 bytes (to 0x007C8C78)
VA_G_MENU_DUCK = 0x00727564
VA_G_SOLO_DUCK = 0x00727568
VA_G_SOUND_MODE = 0x008817AC
VA_G_SFX_VOL = 0x008817B0
VA_G_MUSIC_VOL = 0x008817B4
VA_G_SOUND_3D_BIAS = 0x008817B8
VA_G_SPEECH_ENABLED = 0x0072AE24
VA_NPC_TABLE_LO = 0x0072AE28
VA_NPC_TABLE_HI = 0x0072B0E0
VA_SPEECH_PAIRS_LO = 0x0072B0E0
VA_SPEECH_PAIRS_HI = 0x0072CBE8  # 864 * 8 + 8 terminator

# Synthetic scratch regions (non-overlapping, well below stack 0x7FE00000)
VA_SOUNDS_BUF = 0x10000000   # 4699 * 0x8E = 667,258 bytes (0xA2E6A)
VA_PLAYER_UNIT = 0x10100000  # 0x100 bytes (seed at +0x20..+0x27)
VA_ACT_STRUCT = 0x10100200   # 0x20 bytes (pEnv at +0x04 -> VA_ENV_STRUCT)
VA_ENV_STRUCT = 0x10100240   # 0x20 bytes (todPhase at +0x00)
VA_NPC_UNIT = 0x10100300     # 0x40 bytes (classId at +0x04)
VA_PATH_OUT = 0x10100400     # 0x80 bytes
VA_PANVOL_OUT = 0x10100500   # 0x10 bytes (u32 vol at +0, u32 pan at +4)
VA_NODE_POOL = 0x10101000    # 20 * 0x60 bytes (sound nodes for prio/alloc/spatial)
VA_CHAN_LOCAL = 0x10102000   # 0x20 bytes (single channel struct for spatial_vol)
VA_DUMMY_BUFS = 0x10103000   # 16 * 0x60 bytes (SoundBuf structs, +0x1C = isPlaying)

# Observed / guarded boundaries
VA_FATAL_LINE = 0x00408090
VA_OBS_SET_PAN = 0x00515890
VA_OBS_SET_VOL = 0x005157B0
VA_OBS_SET_3DPOS = 0x00515950
VA_OBS_SET_OCCL = 0x00515A90
VA_OBS_BUF_GETPOS = 0x005159B0
VA_OBS_BUF_STOP = 0x00515EE0
VA_OBS_CILOG = 0x00687AC0    # MSVC __CIlog (uses fyl2x -> unimplemented pcodeop log2)
VA_OBS_CIPOW = 0x00687C10    # MSVC __CIpow (uses fyl2x -> unimplemented pcodeop log2)

# Function entry points
FN_GROUP_PICK = 0x00482680
FN_BUILD_PATH = 0x00482710
FN_SET_POS = 0x004B98F0
FN_PRIO_CMP = 0x004B9DA0
FN_CHAN_ALLOC = 0x004DFB50
FN_SPATIAL_UPD = 0x004DFC20
FN_VARIANT_PICK = 0x004E0590
FN_SPEECH_KEY = 0x004E0650
FN_PAN_VOL_2D = 0x00516830

SOUND_HDR_SIZE = 0x8E
SOUND_NODE_SIZE = 0x59

# NPC class -> entry VA in 0x0072AE28..0x0072B0E0 (fn:0x004E0370)
NPC_CLASS_TO_VA = {
    0x092: 0x0072AE88, 0x0F4: 0x0072AE88, 0x0F5: 0x0072AE88, 0x0F6: 0x0072AE88,
    0x109: 0x0072AE88, 0x208: 0x0072AE88,
    0x093: 0x0072AF18,
    0x094: 0x0072AE28,
    0x096: 0x0072AFC0,
    0x09A: 0x0072AEA0,
    0x09B: 0x0072B050, 0x0AF: 0x0072B050,
    0x0B0: 0x0072AE70,
    0x0B1: 0x0072AEB8,
    0x0B2: 0x0072AEE8,
    0x0C6: 0x0072AF30,
    0x0C7: 0x0072AED0,
    0x0C8: 0x0072AF00,
    0x0C9: 0x0072AFA8,
    0x0CA: 0x0072AFD8,
    0x0D2: 0x0072AFF0,
    0x0FB: 0x0072B038, 0x209: 0x0072B038,
    0x0FC: 0x0072AE58,
    0x0FD: 0x0072AF60,
    0x0FE: 0x0072AE40,
    0x0FF: 0x0072B020,
    0x101: 0x0072AF48,
    0x129: 0x0072B008,
    0x195: 0x0072AF78,
    0x1FF: 0x0072B0B0,
    0x200: 0x0072B068,
    0x201: 0x0072B098,
    0x202: 0x0072B0C8,
    0x203: 0x0072B080,
}


# ---------------------------------------------------------------------------
# Pure-Python clean-room audio model
# ---------------------------------------------------------------------------
def f32(x: float) -> float:
    return struct.unpack("<f", struct.pack("<f", x))[0]


def c_div_trunc(a: int, b: int) -> int:
    """C signed integer division truncating toward zero."""
    q = abs(a) // abs(b)
    return -q if (a < 0) ^ (b < 0) else q


def client_player_range(seed: list[int], n: int) -> int:
    """fn:sub_004E40A0_ClientPlayerRange@0x004E40A0."""
    if n < 1:
        return 0
    prod = (seed[0] * LCG_MULT + seed[1]) & 0xFFFFFFFFFFFFFFFF
    seed[0] = prod & 0xFFFFFFFF
    seed[1] = (prod >> 32) & 0xFFFFFFFF
    if (n & (n - 1)) == 0:
        return seed[0] & (n - 1)
    return seed[0] % n


def client_player_range_lo_hi(seed: list[int], lo: int, hi: int) -> int:
    """fn:sub_004E4100_ClientPlayerRangeLoHi@0x004E4100."""
    return lo + client_player_range(seed, hi - lo + 1)


def client_player_range_sym(seed: list[int], n: int) -> int:
    """fn:sub_004E4120_ClientPlayerRangeSym@0x004E4120."""
    return client_player_range(seed, 2 * n + 1) - n


SOUND_ENV_SIZE = 0x58
SOUND_ENV_COLS_BEFORE = ["Song", "Day Ambience", "Night Ambience", "Day Event", "Night Event", "Event Delay"]
SOUND_ENV_COLS_AFTER = [
    "Material 1", "Material 2",
    "EAX Environ", "EAX Env Size", "EAX Env Diff", "EAX Room Vol", "EAX Room HF",
    "EAX Decay Time", "EAX Decay HF", "EAX Reflect", "EAX Reflect Delay",
    "EAX Reverb", "EAX Rev Delay", "EAX Room Roll", "EAX Air Absorb",
]
EPS_DB_F64 = 9.999999747378752e-05  # (double)(float)1e-4 at 0x006DEB28
VA_PLAYER_VOICE_TABLE = 0x0072A008


def load_soundenviron_txt(path: Path) -> list[dict]:
    """Load SoundEnviron.txt into 50 row dicts matching SoundTablesLoad@0x00481950."""
    with path.open("r", encoding="latin1", newline="") as f:
        raw_rows = list(csv.DictReader(f, delimiter="\t"))
    out = []
    for i, r in enumerate(raw_rows):
        def gi(c: str) -> int:
            v = r.get(c, "").strip()
            return int(v) if v else 0
        rec = {"index": i, "handle": r.get("Handle", ""), "indoors": gi("Indoors") & 0xFF}
        for c in SOUND_ENV_COLS_BEFORE + SOUND_ENV_COLS_AFTER:
            rec[c] = gi(c)
        out.append(rec)
    return out


def pack_soundenv_table(rows: list[dict]) -> bytes:
    """Pack SoundEnviron rows into exact 0x58-byte records."""
    buf = bytearray(len(rows) * SOUND_ENV_SIZE)
    for i, r in enumerate(rows):
        base = i * SOUND_ENV_SIZE
        for j, c in enumerate(SOUND_ENV_COLS_BEFORE):
            struct.pack_into("<i", buf, base + j * 4, r[c])
        buf[base + 0x18] = r["indoors"] & 0xFF
        for j, c in enumerate(SOUND_ENV_COLS_AFTER):
            struct.pack_into("<i", buf, base + 0x1C + j * 4, r[c])
    return bytes(buf)


def load_levels_soundenv(path: Path) -> dict[int, int]:
    """Map Levels.txt Id -> SoundEnv."""
    out: dict[int, int] = {}
    with path.open("r", encoding="latin1", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            sid = r.get("Id", "").strip()
            se = r.get("SoundEnv", "").strip()
            if sid and se:
                try:
                    out[int(sid)] = int(se)
                except ValueError:
                    pass
    return out


def load_monsounds_lookup(excel_dir: Path, sounds_rows: list[dict]) -> tuple[dict[str, dict], dict[int, set[str]]]:
    """Load MonSounds.txt (with sound-name -> Sounds.txt index) and MonStats/SuperUniques class -> MonSound names."""
    name_to_sid = {r["sound"]: r["index"] for r in sounds_rows if r["sound"]}
    ms_by_id: dict[str, dict] = {}
    with (excel_dir / "monsounds.txt").open("r", encoding="latin1", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            mid = r.get("Id", "").strip()
            if not mid:
                continue
            def gs(c: str) -> int:
                v = r.get(c, "").strip()
                return name_to_sid.get(v, 0) if v else 0
            def gi(c: str, d: int = 0) -> int:
                v = r.get(c, "").strip()
                return int(v) if v else d
            ms_by_id[mid] = {
                "Attack1": gs("Attack1"), "Att1Del": gi("Att1Del"), "Att1Prb": gi("Att1Prb"),
                "Weapon1": gs("Weapon1"), "Wea1Del": gi("Wea1Del"), "Wea1Vol": gi("Wea1Vol"),
                "Attack2": gs("Attack2"), "Att2Del": gi("Att2Del"), "Att2Prb": gi("Att2Prb"),
                "Weapon2": gs("Weapon2"), "Wea2Del": gi("Wea2Del"), "Wea2Vol": gi("Wea2Vol"),
                "HitSound": gs("HitSound"), "HitDelay": gi("HitDelay"),
                "DeathSound": gs("DeathSound"), "DeaDelay": gi("DeaDelay"),
                "Neutral": gs("Neutral"), "Footstep": gs("Footstep"),
            }
    cls_to_ms: dict[int, set[str]] = {}
    id_to_cls: dict[str, int] = {}
    with (excel_dir / "monstats.txt").open("r", encoding="latin1", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            hc = r.get("hcIdx", "").strip()
            if not hc:
                continue
            cls = int(hc)
            mid_str = r.get("Id", "").strip()
            if mid_str:
                id_to_cls[mid_str] = cls
            s = cls_to_ms.setdefault(cls, set())
            for col in ("MonSound", "UMonSound"):
                v = r.get(col, "").strip()
                if v and v in ms_by_id:
                    s.add(v)
    su_path = excel_dir / "superuniques.txt"
    if su_path.exists():
        with su_path.open("r", encoding="latin1", newline="") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                cname = r.get("Class", "").strip()
                ms = r.get("MonSound", "").strip()
                if cname in id_to_cls and ms in ms_by_id:
                    cls_to_ms.setdefault(id_to_cls[cname], set()).add(ms)
    return ms_by_id, cls_to_ms


def sound_linear_to_db(lo: float, hi: float, v: float, *, mutate: str | None = None) -> float:
    """fn:sub_005165F0_SoundLinearToDb@0x005165F0."""
    vf, lof, hif = f32(v), f32(lo), f32(hi)
    if vf <= lof + EPS_DB_F64:
        return -10000.0
    if vf >= hif - EPS_DB_F64:
        return 0.0
    coeff = -1000.0 if mutate == "db_1000_coeff" else -2000.0
    # 0x00516640..0x0051665C: log10((hi - lo) / (v - lo)) * (-2000.0), stored to f32
    return f32(math.log10((hif - lof) / (vf - lof)) * coeff)


def sound_buf_vol_db(vol: int, master: int, occl: float, bflags: int, *, mutate: str | None = None) -> int:
    """fn:sub_005157B0_SoundBufSetVolume@0x005157B0 (2D / software occlusion path)."""
    v = c_div_trunc(master * vol, 255)
    if (bflags & 4) == 0:
        v = int((1.0 - f32(occl)) * v)
    return int(sound_linear_to_db(0.0, 255.0, float(v), mutate=mutate))


def sound_buf_pan_db(pan: int, *, mutate: str | None = None) -> int:
    """fn:sub_00515890_SoundBufSetPan@0x00515890."""
    if pan == 128:
        return 0
    if pan > 128:
        return int(-sound_linear_to_db(0.0, 127.0, float(255 - pan), mutate=mutate))
    return int(sound_linear_to_db(0.0, 127.0, float(pan), mutate=mutate))


def sound_footstep_slot(base: int, mat: int, run: int, *, mutate: str | None = None) -> int:
    """fn:sub_004CAEB0_UnitFootstepSoundSlot@0x004CAEB0."""
    if base == 0:
        return 0
    sid = base
    if 2 <= mat <= 6:
        sid += 4 * (mat - 1)
    if run != 0 and mutate != "fstep_no_run24":
        sid += 24
    return sid


def music_next_block_offset(pos: int, blocks: list[int], *, mutate: str | None = None) -> int:
    """fn:sub_004DCAA0_MusicTick@0x004DCAA0 Block 1..3 resume offset selection."""
    b1, b2, b3 = blocks
    off = 0
    if mutate == "mus_blk_drop_b1":
        b1 = -1
    if 0 <= pos < b1:
        off = b1
    if b1 <= pos < b2:
        off = b2
    if b2 <= pos < b3:
        off = b3
    return off


def sound_env_event_init(ev_delay: int, tick: int, seed: list[int], *, mutate: str | None = None) -> tuple[int, int]:
    """fn:sub_004E42E0_SoundEnvTick@0x004E4529..0x004E4556 (2 client-seed draws)."""
    span = ev_delay // (4 if mutate == "env_evt_div4" else 3)
    delay = (ev_delay + client_player_range_sym(seed, span)) & 0xFFFFFFFF
    last_tick = (tick - client_player_range(seed, delay)) & 0xFFFFFFFF
    return delay, last_tick


def sound_env_event_fire(ev_delay: int, seed: list[int], *, mutate: str | None = None) -> tuple[int, int, int]:
    """fn:sub_004E42E0_SoundEnvTick@0x004E4585..0x004E45E3 (4 client-seed draws)."""
    sign = 1 if client_player_range(seed, 2) != 0 else -1
    lo = 400 if mutate == "env_evt_wrong_lo" else 450
    x = sign * client_player_range_lo_hi(seed, lo, 750)
    y = client_player_range_sym(seed, 100)
    next_delay = (ev_delay + client_player_range_sym(seed, ev_delay // 3)) & 0xFFFFFFFF
    return x, y, next_delay


def load_sounds_txt(path: Path) -> list[dict]:
    """Load Sounds.txt and run SoundTablesLoad@0x00481950 post-pass."""
    with path.open("r", encoding="latin1", newline="") as f:
        raw_rows = list(csv.DictReader(f, delimiter="\t"))
    rows = []
    for i, r in enumerate(raw_rows):
        def gi(col: str, default: int = 0) -> int:
            v = r.get(col, "").strip()
            return int(v) if v else default
        rows.append({
            "index": i,
            "sound": r.get("Sound", ""),
            "filename": r.get("FileName", ""),
            "volume": gi("Volume") & 0xFF,
            "group_size": gi("Group Size") & 0xFF,
            "loop": gi("Loop") & 0xFF,
            "fade_in": gi("Fade In") & 0xFF,
            "fade_out": gi("Fade Out") & 0xFF,
            "defer_inst": gi("Defer Inst") & 0xFF,
            "stop_inst": gi("Stop Inst") & 0xFF,
            "duration": gi("Duration"),
            "compound": gi("Compound"),
            "falloff": gi("Falloff"),
            "reverb": gi("Reverb") & 0xFF,
            "cache": gi("Cache") & 0xFF,
            "async_only": gi("Async Only") & 0xFF,
            "priority": gi("Priority") & 0xFF,
            "stream": gi("Stream") & 0xFF,
            "stereo": gi("Stereo") & 0xFF,
            "tracking": gi("Tracking") & 0xFF,
            "solo": gi("Solo") & 0xFF,
            "music_vol": gi("Music Vol") & 0xFF,
            "block1": gi("Block 1", -1),
            "block2": gi("Block 2", -1),
            "block3": gi("Block 3", -1),
            "base_sound_id": 0,
            "last_played": [0, 0],
            "num_blocks": 0,
        })
    # SoundTablesLoad@0x00482120..0x004821AE post-pass (rows 1..count-1)
    group_start = 0
    group_size = 1
    for i in range(1, len(rows)):
        row = rows[i]
        if group_start == 0 or i < group_start or i >= group_start + group_size:
            row["base_sound_id"] = i
        else:
            row["base_sound_id"] = group_start
        if row["group_size"] == 0:
            row["group_size"] = 1
        else:
            group_size = row["group_size"]
            group_start = i
        nb = 0
        for blk in (row["block1"], row["block2"], row["block3"]):
            if blk == -1:
                break
            nb += 1
        row["num_blocks"] = nb
    return rows


def pack_sounds_table(rows: list[dict]) -> bytes:
    """Pack rows into exact 0x8E-byte SoundHdr records."""
    buf = bytearray(len(rows) * SOUND_HDR_SIZE)
    for i, r in enumerate(rows):
        base = i * SOUND_HDR_SIZE
        fn_b = r["filename"].encode("latin1")[:0x3B]
        buf[base : base + len(fn_b)] = fn_b
        buf[base + 0x3C] = r["volume"] & 0xFF
        buf[base + 0x3D] = r["group_size"] & 0xFF
        buf[base + 0x3E] = r["loop"] & 0xFF
        buf[base + 0x3F] = r["fade_in"] & 0xFF
        buf[base + 0x40] = r["fade_out"] & 0xFF
        buf[base + 0x41] = r["defer_inst"] & 0xFF
        buf[base + 0x42] = r["stop_inst"] & 0xFF
        struct.pack_into("<h", buf, base + 0x43, r["duration"])
        struct.pack_into("<h", buf, base + 0x45, r["compound"])
        struct.pack_into("<i", buf, base + 0x47, r["falloff"])
        buf[base + 0x4B] = r["reverb"] & 0xFF
        buf[base + 0x4C] = r["cache"] & 0xFF
        buf[base + 0x4D] = r["async_only"] & 0xFF
        buf[base + 0x4E] = r["priority"] & 0xFF
        buf[base + 0x4F] = r["stream"] & 0xFF
        buf[base + 0x50] = r["stereo"] & 0xFF
        buf[base + 0x51] = r["tracking"] & 0xFF
        buf[base + 0x52] = r["solo"] & 0xFF
        buf[base + 0x53] = r["music_vol"] & 0xFF
        struct.pack_into("<iii", buf, base + 0x54, r["block1"], r["block2"], r["block3"])
        struct.pack_into("<i", buf, base + 0x60, r["base_sound_id"])
        struct.pack_into("<ii", buf, base + 0x64, r["last_played"][0], r["last_played"][1])
        buf[base + 0x80] = r["num_blocks"] & 0xFF
    return bytes(buf)


def sound_build_path(sound_id: int, filename: str, *, mutate: str | None = None) -> tuple[bool, str]:
    """fn:sub_00482710_SoundBuildPath@0x00482710. Returns (ok, path_or_empty)."""
    u_local = (sound_id - 0xB76) & 0xFFFFFFFF
    local_lim = 0x6BA if mutate == "path_local_off1" else (0 if mutate == "path_no_local" else 0x6BB)
    root = "DATA\\LOCAL" if u_local < local_lim else "DATA\\GLOBAL"
    u_music = (sound_id - 0x1231) & 0xFFFFFFFF
    sub = "\\MUSIC\\" if (u_music < 0x2A and mutate != "path_no_music") else "\\SFX\\"
    prefix = root + sub
    if len(prefix) + len(filename) < 0x50:
        return True, prefix + filename
    return False, ""


def sound_group_pick(
    sound_id: int,
    rows: list[dict],
    seed: list[int],
    *,
    table_null: bool = False,
    last_played_override: tuple[int, int] | None = None,
    mutate: str | None = None,
) -> int:
    """fn:sub_00482680_SoundGroupPick@0x00482680."""
    if table_null:
        return sound_id
    row = rows[sound_id]
    gs = row["group_size"]
    if gs <= 1:
        return sound_id
    hist_len = gs - 1
    if hist_len >= 2:
        hist_len = 2
    if mutate != "group_no_shrink3" and gs <= 3:
        if client_player_range(seed, gs + 1) == 0:
            hist_len -= 1
    lp = list(last_played_override) if last_played_override is not None else list(row["last_played"])
    while True:
        pick = sound_id + client_player_range(seed, gs)
        if mutate == "group_no_hist" or hist_len <= 0:
            return pick
        conflict = False
        for k in range(hist_len):
            if pick == lp[k]:
                conflict = True
                break
        if not conflict:
            return pick


def sound_variant_pick(
    npc_class: int,
    mode: int,
    tod_phase: int,
    npc_entry: list[int] | None,
    rows: list[dict],
    seed: list[int],
    *,
    mutate: str | None = None,
) -> tuple[int, int]:
    """fn:sub_004E0590_SoundVariantPick@0x004E0590. Returns (picked_id, new_last_picked)."""
    if npc_entry is None:
        return 0, 0
    if mode == 2:
        return npc_entry[3], npc_entry[4]
    last_picked = npc_entry[4]
    max_tries = 1 if mutate == "var_no_retry" else 20
    tries = 0
    picked = 0
    while True:
        sid = npc_entry[0]
        if mode == 0 and npc_entry[1] != 0:
            if client_player_range(seed, 2) == 0:
                sid = npc_entry[1]
        if npc_entry[2] != 0:
            if sid == 0 or client_player_range(seed, 3) == 0:
                if tod_phase == 1:
                    sid = npc_entry[2]
                elif tod_phase in (2, 3):
                    sid = npc_entry[2] + (2 if mutate == "var_tod_swap" else 1)
                else:
                    sid = npc_entry[2] + (1 if mutate == "var_tod_swap" else 2)
        picked = sound_group_pick(sid, rows, seed)
        if picked != last_picked:
            break
        tries += 1
        if tries >= max_tries:
            break
    return picked, picked


def sound_min_dist(falloff: int) -> float:
    """fn:sub_004825B0_SoundGetMinDist@0x004825B0."""
    return {2: 200.0, 3: 400.0, 4: 2000.0}.get(falloff, 60.0)


def sound_max_dist(falloff: int) -> float:
    """fn:sub_00482610_SoundGetMaxDist@0x00482610."""
    return {0: 400.0, 2: 1000.0, 3: 1500.0, 4: 2000.0}.get(falloff, 700.0)


def sound_set_pos(dx: float, dy: float, dz: float, *, mutate: str | None = None) -> float:
    """fn:sub_004B98F0_SoundSetPos@0x004B98F0. Clamps dx, dy to [-2000, +2000] and returns dist_sq."""
    lim = 1500.0 if mutate == "setpos_clamp1500" else 2000.0
    cx = max(-lim, min(lim, f32(dx)))
    cy = max(-lim, min(lim, f32(dy)))
    return f32(f32(cx * cx) + f32(cy * cy))


def sound_3d_to_2d_boundary(x: float, y: float, z: float, *, mutate: str | None = None) -> tuple[int, float]:
    """Prefix of fn:sub_00516830_Sound3DTo2DPanVol@0x00516830 up to __CIlog / __CIpow boundary.

    Returns (obs_pc, f32_arg_at_ebp_plus_c):
      - d < 2.0:  (VA_OBS_CIPOW, 0.0)
      - d >= 2.0: (VA_OBS_CILOG, f32(min(d, 100.0) * 0.5))
    """
    xf, yf, zf = f32(x), f32(y), f32(z)
    d = f32(math.sqrt(f32(xf * xf + yf * yf + zf * zf)))
    cap = 50.0 if mutate == "panvol_cap50" else 100.0
    if d > cap:
        d = f32(cap)
    thr = 1.0 if mutate == "panvol_thr1" else 2.0
    if (d <= thr) if mutate == "panvol_le2" else (d < thr):
        return VA_OBS_CIPOW, f32(0.0)
    return VA_OBS_CILOG, f32(d * 0.5)


def sound_3d_to_2d_pan_vol(x: float, y: float, z: float, *, mutate: str | None = None) -> tuple[int, int]:
    """fn:sub_00516830_Sound3DTo2DPanVol@0x00516830. Returns (atten_vol, pan)."""
    xf, yf, zf = f32(x), f32(y), f32(z)
    d = f32(math.sqrt(f32(xf * xf + yf * yf + zf * zf)))
    if d > 100.0:
        d = f32(100.0)
    if d < 2.0:
        db = 0.0
    else:
        ln_val = f32(math.log(d * 0.5))
        div_val = f32(ln_val / LN2_F32_AS_F64)
        db = f32(div_val * (3.0 if mutate == "panvol_3db" else 6.0))
    exp_arg = f32(db / 20.0)
    pw = f32(math.pow(10.0, exp_arg))
    vol = int(255.0 / pw)  # trunc toward 0 (_ftol2)
    if vol <= 0:
        vol = 0
    elif vol >= 0xFF:
        vol = 0xFF
    pan_div = 1.5 if mutate == "panvol_div15" else 1.25
    pan_f = f32(xf * 127.0 / pan_div + 128.0)
    pan = int(pan_f)  # trunc toward 0
    if pan <= 0:
        pan = 0
    elif pan >= 0xFF:
        pan = 0xFF
    return vol, pan


def sound_channel_update_spatial(
    *,
    sound_id: int,
    row: dict,
    node_vol: int,
    dx: float,
    dy: float,
    dz: float,
    slot_flags: int,
    sfx_vol: int,
    music_vol: int,
    menu_duck: int,
    solo_duck: int,
    sound_mode: int,
    bias_3d: int,
    mixer_on: int = 1,
    mutate: str | None = None,
) -> tuple[int, int | None]:
    """fn:sub_004DFC20_SoundChannelUpdateSpatial@0x004DFC20.

    Returns:
      - If slot_flags == 0 (2D): (pre_atten_vol_after_row_vol, pan) at observe 0x00515890,
        plus atten_vol from sound_3d_to_2d_pan_vol.
      - If slot_flags == 1 (stereo): (final_vol, None) at observe 0x005157B0.
    """
    min_d = f32(sound_min_dist(row["falloff"]))
    max_d = f32(sound_max_dist(row["falloff"]))
    vol = node_vol
    if row["music_vol"] != 0 and mutate != "spatial_no_music_vol":
        vol = c_div_trunc(music_vol * vol, 100)
    vol = c_div_trunc(sfx_vol * vol, 100)
    if menu_duck != 100:
        is_music = 0x1231 <= sound_id <= 0x125A
        is_amb = 0x34 <= sound_id <= 0x47
        is_ui = 1 <= sound_id <= 0x0F
        exempt = is_music or is_amb or (False if mutate == "spatial_duck_ui" else is_ui)
        if not exempt:
            vol = c_div_trunc(menu_duck * vol, 100)
    if solo_duck != 100 and (row["solo"] == 0 or mutate == "spatial_duck_solo"):
        vol = c_div_trunc(solo_duck * vol, 100)
    if mixer_on != 0 and sound_mode in (1, 2) and bias_3d != 0x32:
        b = c_div_trunc(bias_3d * 2 - 100, 3)
        if b > 0:
            # *in_ECX != 0 always in our live slots
            vol = c_div_trunc((0xFF - c_div_trunc(b * 0xFF, 0x32)) * vol, 0xFF)
        if (slot_flags & 2) != 0 and b < 0:
            vol = c_div_trunc((c_div_trunc(b * 0xFF, 0x32) + 0xFF) * vol, 0xFF)
    base_vol = vol
    dxf, dyf, dzf = f32(dx), f32(dy), f32(dz)
    dist = f32(math.sqrt(f32(dxf * dxf + dyf * dyf)))
    if dist > min_d and mutate != "spatial_no_falloff":
        # ((max_d - dist) * base_vol) / (max_d - min_d)
        num = f32(max_d - dist) * base_vol
        den = f32(max_d - min_d)
        vol = int(num / den)
    vol = c_div_trunc(vol * row["volume"], 0xFF)
    if slot_flags == 0:
        sx = f32(dxf * SCALE_INV_320)
        sy = f32(dyf * SCALE_INV_320)
        sz = f32(dzf * SCALE_INV_320)
        atten, pan = sound_3d_to_2d_pan_vol(sx, sy, sz)
        return vol, pan
    return vol, None


def sound_compare_priority(
    a: dict,
    b: dict,
    check_dist: int,
    check_time: int,
    *,
    mutate: str | None = None,
) -> int:
    """fn:sub_004B9DA0_SoundComparePriority@0x004B9DA0. Returns 1 if a beats b, else 0."""
    if b["prio"] < a["prio"]:
        return 1
    if a["prio"] < b["prio"]:
        return 0
    if check_dist != 0 and mutate != "prio_no_dist":
        if a["dist_sq"] < b["dist_sq"]:
            return 1
        if b["dist_sq"] < a["dist_sq"]:
            return 0
    if check_time != 0 and mutate != "prio_no_time":
        if a["start_tick"] > b["start_tick"]:
            return 1
        if a["start_tick"] < b["start_tick"]:
            return 0
    return 1 if b["addr"] < a["addr"] else 0


def sound_channel_alloc(
    channels: list[dict],
    want_flags: int,
    incoming: dict,
    *,
    mutate: str | None = None,
) -> tuple[int, int | None]:
    """fn:sub_004DFB50_SoundChannelAlloc@0x004DFB50.

    Returns (slot_addr_or_0, evicted_idx_or_None).
    """
    # Pass 1: free slot
    for ch in channels:
        if ch["node"] is None and ch["flags"] == want_flags and ch["is_playing"] == 0:
            return ch["addr"], None
    # Pass 2: find worst occupied slot with matching flags
    victim = None
    for ch in channels:
        if ch["flags"] == want_flags and ch["node"] is not None:
            if victim is None:
                victim = ch
            else:
                if sound_compare_priority(victim["node"], ch["node"], 1, 1) != 0:
                    victim = ch
    if victim is not None:
        thresh_dist = 1 if mutate == "alloc_evict_dist" else 0
        if sound_compare_priority(incoming, victim["node"], thresh_dist, 0) != 0:
            return victim["addr"], victim["idx"]
    return 0, None


def speech_sound_from_tbl_key(
    tbl_key_u16: int,
    pairs: list[tuple[int, int]],
    enabled: int,
    *,
    mutate: str | None = None,
) -> int:
    """fn:sub_004E0650_SpeechSoundFromTblKey@0x004E0650."""
    if enabled == 0 and mutate != "speech_ignore_en":
        return 0
    if mutate == "speech_key_off1":
        tbl_key_u16 = (tbl_key_u16 + 1) & 0xFFFF
    key_s16 = struct.unpack("<h", struct.pack("<H", tbl_key_u16 & 0xFFFF))[0]
    for snd_id, k in pairs:
        if struct.unpack("<h", struct.pack("<H", k & 0xFFFF))[0] == key_s16:
            return snd_id
    return 0


# ---------------------------------------------------------------------------
# PE helper to extract immutable static tables from Game.exe
# ---------------------------------------------------------------------------
class PEImage:
    def __init__(self, path: Path):
        self.raw = path.read_bytes()
        pe = struct.unpack_from("<I", self.raw, 0x3C)[0]
        nsec = struct.unpack_from("<H", self.raw, pe + 6)[0]
        opthdr = struct.unpack_from("<H", self.raw, pe + 20)[0]
        off = pe + 24 + opthdr
        self.secs = []
        for i in range(nsec):
            name, vsz, rva, rsz, roff = struct.unpack_from("<8sIIII", self.raw, off + i * 40)
            self.secs.append((0x400000 + rva, 0x400000 + rva + rsz, roff, name.rstrip(b"\0").decode()))

    def read(self, va: int, size: int) -> bytes:
        for lo, hi, roff, _ in self.secs:
            if lo <= va and va + size <= hi:
                o = roff + (va - lo)
                return self.raw[o : o + size]
        raise ValueError(f"VA range 0x{va:08X}+0x{size:X} not in raw PE sections")


def pack_node(node: dict) -> bytes:
    """Pack a 0x59-byte SoundNode struct."""
    b = bytearray(SOUND_NODE_SIZE)
    struct.pack_into("<I", b, 0x00, 1)
    struct.pack_into("<i", b, 0x04, node["sound_id"])
    struct.pack_into("<I", b, 0x08, node.get("handle", 1))
    struct.pack_into("<fff", b, 0x0C, node.get("dx", 0.0), node.get("dy", 0.0), node.get("dz", 0.0))
    struct.pack_into("<f", b, 0x18, node.get("dist_sq", 0.0))
    struct.pack_into("<i", b, 0x1C, node.get("vol", 255))
    struct.pack_into("<f", b, 0x20, node.get("occlusion", 0.0))
    struct.pack_into("<I", b, 0x2C, node.get("channel", 0))
    struct.pack_into("<I", b, 0x30, node.get("state", 1))
    struct.pack_into("<I", b, 0x34, node.get("start_tick", 0))
    b[0x3C] = node.get("prio", 0) & 0xFF
    return bytes(b)


# ---------------------------------------------------------------------------
# Generate cases + mem.spec for EmuBoundary.java
# ---------------------------------------------------------------------------
def cmd_generate(args: argparse.Namespace) -> None:
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    exe = Path(args.game_exe)
    sounds_txt = Path(args.sounds_txt)
    pe = PEImage(exe)
    rows = load_sounds_txt(sounds_txt)
    rng = random.Random(8102)

    # Write binary blobs loaded by mem.spec
    sounds_bin_path = out_dir / "sounds_table.bin"
    sounds_bin_path.write_bytes(pack_sounds_table(rows))

    # Static image tables read by emulated code (declared const in mem.spec)
    const_blobs = [
        ("mindist_jt.bin", 0x004825FC, 0x00482610 - 0x004825FC),
        ("maxdist_jt.bin", 0x00482664, 0x00482678 - 0x00482664),
        ("npc_jt.bin", 0x004E0468, 0x004E0590 - 0x004E0468),
        ("npc_table.bin", VA_NPC_TABLE_LO, VA_NPC_TABLE_HI - VA_NPC_TABLE_LO),
        ("speech_pairs.bin", VA_SPEECH_PAIRS_LO, VA_SPEECH_PAIRS_HI - VA_SPEECH_PAIRS_LO),
        ("fp_falloff_const.bin", 0x006CE000, 0x006DF000 - 0x006CE000),  # .rdata FP/strings
        ("rdata_6cc.bin", 0x006CC000, 0x006CE000 - 0x006CC000),        # .rdata FP constants (0x6CD038, 0x6CD040)
        ("crt_fp_const.bin", 0x006FB000, 0x00704000 - 0x006FB000),     # MSVC CRT FP tables if read
    ]
    for fname, va, sz in const_blobs:
        (out_dir / fname).write_bytes(pe.read(va, sz))

    # Parse NPC table and speech pairs from PE for Python model
    npc_raw = pe.read(VA_NPC_TABLE_LO, VA_NPC_TABLE_HI - VA_NPC_TABLE_LO)
    npc_entries: dict[int, list[int]] = {}
    for cls, va in NPC_CLASS_TO_VA.items():
        off = va - VA_NPC_TABLE_LO
        npc_entries[cls] = list(struct.unpack_from("<6i", npc_raw, off))

    sp_raw = pe.read(VA_SPEECH_PAIRS_LO, VA_SPEECH_PAIRS_HI - VA_SPEECH_PAIRS_LO)
    speech_pairs: list[tuple[int, int]] = []
    for off in range(0, len(sp_raw) - 8, 8):
        sid, key = struct.unpack_from("<ii", sp_raw, off)
        if sid == 0:
            break
        speech_pairs.append((sid, key))

    # Build mem.spec
    mem_lines = [
        "# ADR-0015 / ADR-0021 memory spec for run:2026-12-20-audio-emu",
        f"const load {0x004825FC:08x} { (out_dir / 'mindist_jt.bin').resolve() }",
        f"const load {0x00482664:08x} { (out_dir / 'maxdist_jt.bin').resolve() }",
        f"const load {0x004E0468:08x} { (out_dir / 'npc_jt.bin').resolve() }",
        f"const load {VA_SPEECH_PAIRS_LO:08x} { (out_dir / 'speech_pairs.bin').resolve() }",
        f"const load {0x006CC000:08x} { (out_dir / 'rdata_6cc.bin').resolve() }",
        f"const load {0x006CE000:08x} { (out_dir / 'fp_falloff_const.bin').resolve() }",
        f"const load {0x006FB000:08x} { (out_dir / 'crt_fp_const.bin').resolve() }",
        # CRT SSE2 feature flags (.bss = 0 in unmodified image)
        "const dword 00994c88 00000000",
        "const dword 0096d6c4 00000000",
        # Writable tables refreshed per case
        f"load {VA_SOUNDS_BUF:08x} { sounds_bin_path.resolve() }",
        f"load {VA_NPC_TABLE_LO:08x} { (out_dir / 'npc_table.bin').resolve() }",
        f"dword {VA_G_SOUNDS_TABLE:08x} {VA_SOUNDS_BUF:08x}",
        f"dword {VA_G_SOUNDS_COUNT:08x} {len(rows):08x}",
        f"dword {VA_G_CLIENT_PLAYER:08x} {VA_PLAYER_UNIT:08x}",
        f"dword {VA_G_CLIENT_FRAME:08x} 00001000",
        f"dword {VA_G_CLIENT_ACT:08x} {VA_ACT_STRUCT:08x}",
        f"dword {VA_ACT_STRUCT + 4:08x} {VA_ENV_STRUCT:08x}",
        f"dword {VA_ENV_STRUCT:08x} 00000001",
        f"dword {VA_G_SOUND_MIXER:08x} 00000001",
        f"dword {VA_G_MENU_DUCK:08x} 00000064",
        f"dword {VA_G_SOLO_DUCK:08x} 00000064",
        f"dword {VA_G_SOUND_MODE:08x} 00000000",
        f"dword {VA_G_SFX_VOL:08x} 00000064",
        f"dword {VA_G_MUSIC_VOL:08x} 00000064",
        f"dword {VA_G_SOUND_3D_BIAS:08x} 00000032",
        f"dword {VA_G_SPEECH_ENABLED:08x} 00000001",
        f"bytes {VA_PLAYER_UNIT:08x} {'00' * 0x40}",
        f"bytes {VA_NPC_UNIT:08x} {'00' * 0x20}",
        f"bytes {VA_PATH_OUT:08x} {'00' * 0x80}",
        f"bytes {VA_PANVOL_OUT:08x} {'00' * 0x10}",
        f"bytes {VA_G_CHANNELS:08x} {'00' * 0x200}",
        f"bytes {VA_NODE_POOL:08x} {'00' * (20 * 0x60)}",
        f"bytes {VA_CHAN_LOCAL:08x} {'00' * 0x20}",
        f"bytes {VA_DUMMY_BUFS:08x} {'00' * (16 * 0x60)}",
        # Observed boundaries (DirectSound API + fatal assert + x87 log2 CRT helpers)
        f"observe {VA_FATAL_LINE:08x}",
        f"observe {VA_OBS_SET_PAN:08x}",
        f"observe {VA_OBS_SET_VOL:08x}",
        f"observe {VA_OBS_SET_3DPOS:08x}",
        f"observe {VA_OBS_BUF_GETPOS:08x}",
        f"observe {VA_OBS_BUF_STOP:08x}",
        f"observe {VA_OBS_CILOG:08x}",
        f"observe {VA_OBS_CIPOW:08x}",
    ]
    (out_dir / "mem.spec").write_text("\n".join(mem_lines) + "\n")

    case_blocks: list[str] = []
    meta_cases: list[dict] = []

    def add_case(family: str, spec_lines: list[str], meta: dict) -> None:
        meta["case_idx"] = len(meta_cases) + 1
        meta["family"] = family
        meta_cases.append(meta)
        case_blocks.append("\n".join(spec_lines))

    # ------------------------------------------------------------------
    # Family 1: SoundGroupPick (0x00482680)
    # ------------------------------------------------------------------
    # Pick representative rows for every group size 1..8 + ALL 7 overlapping runs
    by_gs: dict[int, list[int]] = {}
    for i in range(1, len(rows)):
        by_gs.setdefault(rows[i]["group_size"], []).append(i)
    overlap_leaders = [133, 134, 138, 986, 991, 1136, 1139, 1198, 1201, 1284, 1288, 2061, 2065]
    gp_sids = []
    for gs in range(1, 9):
        gp_sids.extend(by_gs[gs][:3])
    gp_sids.extend(overlap_leaders)

    for sid in gp_sids:
        gs = rows[sid]["group_size"]
        # 2 cases per sid: clean history + colliding history (lastPlayed = [sid, sid+1])
        hist_variants = [(0, 0)]
        if gs >= 2:
            hist_variants.append((sid, sid + 1 if gs >= 3 else sid))
        for lp in hist_variants:
            s_lo = rng.getrandbits(32)
            s_hi = rng.getrandbits(32)
            lines = [
                f"w {VA_PLAYER_UNIT + 0x20:08x} {struct.pack('<II', s_lo, s_hi).hex()}",
            ]
            if lp != (0, 0):
                row_va = VA_SOUNDS_BUF + sid * SOUND_HDR_SIZE
                lines.append(f"w {row_va + 0x64:08x} {struct.pack('<ii', lp[0], lp[1]).hex()}")
            lines.append(f"d {VA_PLAYER_UNIT + 0x20:08x} 8")
            lines.append(f"call {FN_GROUP_PICK:08x} {sid:08x} 00000000")
            add_case("group_pick", lines, {
                "sound_id": sid, "seed": [s_lo, s_hi], "last_played": list(lp), "table_null": False
            })
    # Null table guard case
    add_case("group_pick", [
        f"w {VA_G_SOUNDS_TABLE:08x} 00000000",
        f"w {VA_PLAYER_UNIT + 0x20:08x} 1122334455667788",
        f"d {VA_PLAYER_UNIT + 0x20:08x} 8",
        f"call {FN_GROUP_PICK:08x} {986:08x} 00000000",
    ], {"sound_id": 986, "seed": [0x44332211, 0x88776655], "last_played": [0, 0], "table_null": True})

    # ------------------------------------------------------------------
    # Family 2: SoundVariantPick (0x004E0590)
    # ------------------------------------------------------------------
    # NPC classes covering: normal greet1+greet2+tod (0x94 Akara), greet1==0 (0x9B Cain/0x200 Malah),
    # tod==0 (0x101 Jamella, 0x195 Halbu), unknown (0x999)
    vp_tests = [
        (0x094, 0, 1, 0), (0x094, 0, 2, 0), (0x094, 0, 3, 0), (0x094, 0, 0, 0),
        (0x094, 1, 1, 0), (0x094, 1, 2, 0), (0x094, 1, 4, 0), (0x094, 2, 1, 0),
        (0x094, 0, 1, 3480), (0x094, 0, 2, 3482),
        (0x09B, 0, 1, 0), (0x09B, 0, 2, 0), (0x09B, 0, 0, 0), (0x09B, 1, 3, 0), (0x09B, 2, 0, 0),
        (0x200, 0, 1, 0), (0x200, 0, 0, 4388), (0x200, 2, 1, 0),
        (0x101, 0, 1, 0), (0x101, 0, 1, 3989), (0x101, 1, 1, 3989),  # saturation: single option repeats 20x!
        (0x195, 0, 2, 0), (0x195, 2, 2, 0),
        (0x0FB, 0, 3, 0), (0x0FC, 0, 0, 0), (0x203, 0, 2, 0),
        (0x999, 0, 1, 0),  # unknown NPC -> 0
    ]
    for cls, mode, tod, prev_pick in vp_tests:
        s_lo = rng.getrandbits(32)
        s_hi = rng.getrandbits(32)
        lines = [
            f"w {VA_NPC_UNIT + 4:08x} {struct.pack('<I', cls).hex()}",
            f"w {VA_ENV_STRUCT:08x} {struct.pack('<I', tod).hex()}",
            f"w {VA_PLAYER_UNIT + 0x20:08x} {struct.pack('<II', s_lo, s_hi).hex()}",
        ]
        if cls in NPC_CLASS_TO_VA and prev_pick != 0:
            eva = NPC_CLASS_TO_VA[cls]
            lines.append(f"w {eva + 0x10:08x} {struct.pack('<i', prev_pick).hex()}")
        lines.append(f"d {VA_PLAYER_UNIT + 0x20:08x} 8")
        if cls in NPC_CLASS_TO_VA:
            lines.append(f"d {NPC_CLASS_TO_VA[cls] + 0x10:08x} 8")
        lines.append(f"call {FN_VARIANT_PICK:08x} {VA_NPC_UNIT:08x} {mode:08x}")
        add_case("variant_pick", lines, {
            "npc_class": cls, "mode": mode, "tod": tod,
            "prev_pick": prev_pick, "seed": [s_lo, s_hi]
        })

    # ------------------------------------------------------------------
    # Family 3: SoundBuildPath (0x00482710)
    # ------------------------------------------------------------------
    bp_sids = [0, 1, 52, 202, 986, 2599, 2933, 2934, 3480, 4656, 4657, 4675, 4698]
    for sid in bp_sids:
        lines = [
            f"d {VA_PATH_OUT:08x} 80",
            f"call {FN_BUILD_PATH:08x} {sid:08x} {VA_PATH_OUT:08x}",
        ]
        add_case("build_path", lines, {"sound_id": sid, "override_fn": None})
    # Overlong filename -> hits observe VA_FATAL_LINE (len("DATA\\GLOBAL\\SFX\\")=16 + 64 = 80 >= 80)
    long_fn = "a" * 64 + "\x00"
    add_case("build_path", [
        f"w {VA_SOUNDS_BUF + 1 * SOUND_HDR_SIZE:08x} {long_fn.encode('latin1')[:0x3C].hex()}",
        f"call {FN_BUILD_PATH:08x} {1:08x} {VA_PATH_OUT:08x}",
    ], {"sound_id": 1, "override_fn": "a" * 60})
    # Wait: SoundHdr filename buffer is 0x3C bytes, so 59 chars + 16 = 75 (< 80); to hit >= 80 we need
    # 64 chars (possible only if non-null through +0x3C, or with DATA\GLOBAL\MUSIC\ = 18 + 62 = 80).
    # Let's test exact len 79 (ok) and len 80 (fatal) cleanly on row 4657 (prefix len 18: "DATA\\GLOBAL\\MUSIC\\")
    # Actually 0x3C is volume! Writing past +0x3B overwrites volume, which SoundBuildPath doesn't read!
    # So write 62 'x' + '\0' at row 4657 (+0x00..+0x3E) -> len = 18 + 62 = 80 -> fatal!
    meta_cases.pop()
    case_blocks.pop()
    fn_79 = ("x" * 61 + "\x00").encode("latin1")
    fn_80 = ("x" * 62 + "\x00").encode("latin1")
    add_case("build_path", [
        f"w {VA_SOUNDS_BUF + 4657 * SOUND_HDR_SIZE:08x} {fn_79.hex()}",
        f"d {VA_PATH_OUT:08x} 80",
        f"call {FN_BUILD_PATH:08x} {4657:08x} {VA_PATH_OUT:08x}",
    ], {"sound_id": 4657, "override_fn": "x" * 61})
    add_case("build_path", [
        f"w {VA_SOUNDS_BUF + 4657 * SOUND_HDR_SIZE:08x} {fn_80.hex()}",
        f"call {FN_BUILD_PATH:08x} {4657:08x} {VA_PATH_OUT:08x}",
    ], {"sound_id": 4657, "override_fn": "x" * 62})

    # ------------------------------------------------------------------
    # Family 4: Sound3DTo2DPanVol (0x00516830, up to __CIlog/__CIpow ADR-0021 boundary)
    # ------------------------------------------------------------------
    pv_cases = [
        (0.0, 0.0, 1.0),
        (0.0, 0.0, 2.0),
        (0.5, 0.0, 2.0),
        (-0.5, 0.0, 2.0),
        (1.25, 0.0, 2.0),
        (-1.25, 0.0, 2.0),
        (0.0, 4.0, 2.0),
        (1.0, 3.0, 2.0),
        (-0.8, -5.0, 2.0),
        (2.0, 6.0, 2.0),
        (10.0, 20.0, 2.0),
        (80.0, 90.0, 2.0),   # d > 100 clamp!
        (-120.0, 0.0, 2.0),  # d > 100 clamp!
        (0.0, 0.0, 0.0),
        (1.0, 1.0, 1.0),     # d = sqrt(3) < 2.0
    ]
    for x, y, z in pv_cases:
        hx = struct.unpack("<I", struct.pack("<f", x))[0]
        hy = struct.unpack("<I", struct.pack("<f", y))[0]
        hz = struct.unpack("<I", struct.pack("<f", z))[0]
        lines = [
            f"call {FN_PAN_VOL_2D:08x} {VA_PANVOL_OUT:08x} {VA_PANVOL_OUT + 4:08x} {hx:08x} {hy:08x} {hz:08x}",
        ]
        add_case("pan_vol_2d", lines, {"x": x, "y": y, "z": z})

    # ------------------------------------------------------------------
    # Family 4b: SoundSetPos (0x004B98F0: ESI=vec3, EDI=node -> clamp [-2000,+2000], dist_sq)
    # ------------------------------------------------------------------
    sp_pos_cases = [
        (0.0, 0.0, 320.0),
        (300.0, -400.0, 640.0),
        (2500.0, 0.0, 640.0),    # clamp +2000
        (-2500.0, 100.0, 640.0), # clamp -2000
        (1800.0, -2200.0, 640.0),
        (-3000.0, -3000.0, 640.0),
    ]
    for dx, dy, dz in sp_pos_cases:
        vec_va = VA_PANVOL_OUT
        node_va = VA_NODE_POOL
        lines = [
            f"w {vec_va:08x} {struct.pack('<fff', dx, dy, dz).hex()}",
            f"r esi {vec_va:08x}",
            f"r edi {node_va:08x}",
            f"d {node_va + 0x0C:08x} 16",
            f"call {FN_SET_POS:08x} 00000000 00000000",
        ]
        add_case("set_pos", lines, {"dx": dx, "dy": dy, "dz": dz})

    # ------------------------------------------------------------------
    # Family 5: SoundChannelUpdateSpatial (0x004DFC20)
    # ------------------------------------------------------------------
    # Pick real rows for every Falloff 0..4, Music Vol, Solo, UI, ambient
    falloff_sids = {
        0: 4657,  # music_caves (Falloff=0, MusicVol=1, Vol=110)
        1: 1,     # cursor_pass (Falloff=1, Vol=255, UI 1..15)
        2: 72,    # event_arcane_1 (Falloff=2, Vol=255)
        3: 202,   # event_thunder_1 (Falloff=3, Vol=180)
        4: 2934,  # amazon_cantcarry_1 (Falloff=4, Solo=1, Vol=255)
    }
    # Add a normal non-UI Falloff=1 row (e.g. 2720 light_walk_dirt_1) and ambient row (52)
    spatial_scenarios = [
        # (sound_id, node_vol, dx, dy, dz, slot_flags, sfx_vol, music_vol, menu_duck, solo_duck, sound_mode, bias_3d)
        # Stereo/non-2D (flags=1 -> skips 516830/515890, observes 5157B0 with final vol in EDX!)
        (4657, 255, 0.0, 0.0, 320.0, 1, 100, 100, 100, 100, 0, 50),
        (4657, 255, 200.0, 0.0, 640.0, 1, 80, 60, 50, 70, 0, 50),    # music: exempt from menu_duck, ducked by solo_duck!
        (4657, 255, 350.0, 0.0, 640.0, 1, 100, 100, 100, 100, 0, 50),
        (1,    255, 0.0, 0.0, 320.0, 1, 100, 100, 40, 100, 0, 50),   # UI 1..15: exempt from menu_duck!
        (52,   255, 0.0, 0.0, 320.0, 1, 100, 100, 40, 100, 0, 50),   # ambient 52..71: exempt from menu_duck!
        (2720, 255, 30.0, 40.0, 640.0, 1, 100, 100, 100, 100, 0, 50),  # dist=50 <= minDist=60
        (2720, 255, 200.0, 150.0, 640.0, 1, 100, 100, 100, 100, 0, 50), # dist=250 in (60, 700)
        (2720, 255, 300.0, 400.0, 640.0, 1, 80, 100, 50, 70, 0, 50),    # dist=500 + menu_duck + solo_duck
        (72,   255, 100.0, 100.0, 640.0, 1, 100, 100, 100, 100, 0, 50), # Falloff=2, dist=141 <= 200
        (72,   255, 400.0, 300.0, 640.0, 1, 100, 100, 100, 100, 0, 50), # Falloff=2, dist=500 in (200, 1000)
        (202,  255, 200.0, 200.0, 640.0, 1, 100, 100, 100, 100, 0, 50), # Falloff=3, dist=282 <= 400
        (202,  255, 800.0, 600.0, 640.0, 1, 100, 100, 100, 100, 0, 50), # Falloff=3, dist=1000 in (400, 1500)
        (2961, 255, 1200.0, 900.0, 640.0, 1, 100, 100, 50, 70, 0, 50),  # Falloff=4, Solo=1 (exempt from solo_duck!), dist=1500 <= 2000
        (2720, 200, 100.0, 0.0, 640.0, 1, 100, 100, 100, 100, 1, 80),   # 3D bias > 50
        (2720, 200, 100.0, 0.0, 640.0, 2, 100, 100, 100, 100, 1, 20),   # 3D flags=2, bias < 50 -> hits obs 0x515950
        # 2D channels (flags=0 -> runs 516830, observes 515890 with pan in EDX and pre-atten vol in ESI!)
        (2720, 255, 0.0, 0.0, 640.0, 0, 100, 100, 100, 100, 0, 50),
        (2720, 255, 200.0, 0.0, 640.0, 0, 100, 100, 100, 100, 0, 50),
        (2720, 255, -200.0, 0.0, 640.0, 0, 100, 100, 100, 100, 0, 50),
        (2720, 255, 400.0, 100.0, 640.0, 0, 90, 100, 60, 80, 0, 50),
        (202,  255, -500.0, 300.0, 640.0, 0, 100, 100, 100, 100, 0, 50),
        (72,   180, 320.0, -320.0, 640.0, 0, 100, 100, 100, 100, 0, 50),
    ]
    for (sid, nvol, dx, dy, dz, sflags, sfxv, musv, mduck, sduck, smode, b3d) in spatial_scenarios:
        if sflags == 2:
            continue  # 3D channel hits 0x515950 before SetVolume; keep clean 2D + stereo separation
        node_va = VA_NODE_POOL
        node = {
            "sound_id": sid, "vol": nvol, "dx": dx, "dy": dy, "dz": dz,
            "dist_sq": dx * dx + dy * dy, "occlusion": 0.0,
        }
        chan_bytes = struct.pack(
            "<IIIIIIII",
            VA_DUMMY_BUFS, sflags, node_va,
            0, 0, 0, 0xFFFFFFFF, 0,  # cached vol = -1 so dirty check passes
        )
        lines = [
            f"w {node_va:08x} {pack_node(node).hex()}",
            f"w {VA_CHAN_LOCAL:08x} {chan_bytes.hex()}",
            f"w {VA_G_SFX_VOL:08x} {struct.pack('<i', sfxv).hex()}",
            f"w {VA_G_MUSIC_VOL:08x} {struct.pack('<i', musv).hex()}",
            f"w {VA_G_MENU_DUCK:08x} {struct.pack('<i', mduck).hex()}",
            f"w {VA_G_SOLO_DUCK:08x} {struct.pack('<i', sduck).hex()}",
            f"w {VA_G_SOUND_MODE:08x} {struct.pack('<i', smode).hex()}",
            f"w {VA_G_SOUND_3D_BIAS:08x} {struct.pack('<i', b3d).hex()}",
            f"call {FN_SPATIAL_UPD:08x} {VA_CHAN_LOCAL:08x} 00000000",
        ]
        add_case("spatial_vol", lines, {
            "sound_id": sid, "node_vol": nvol, "dx": dx, "dy": dy, "dz": dz,
            "slot_flags": sflags, "sfx_vol": sfxv, "music_vol": musv,
            "menu_duck": mduck, "solo_duck": sduck, "sound_mode": smode, "bias_3d": b3d,
        })

    # ------------------------------------------------------------------
    # Family 6: SoundComparePriority (0x004B9DA0)
    # ------------------------------------------------------------------
    va_a = VA_NODE_POOL
    va_b = VA_NODE_POOL + 0x60
    prio_tests = [
        # (a_prio, a_dist, a_tick, b_prio, b_dist, b_tick, check_dist, check_time, swap_addr)
        (100, 500.0, 10, 50, 10.0, 99, 1, 1, False),
        (50, 10.0, 99, 100, 500.0, 10, 1, 1, False),
        (80, 100.0, 10, 80, 200.0, 99, 1, 1, False),
        (80, 200.0, 99, 80, 100.0, 10, 1, 1, False),
        (80, 100.0, 10, 80, 200.0, 99, 0, 1, False),  # dist ignored -> time decides
        (80, 100.0, 50, 80, 100.0, 40, 1, 1, False),  # newer tick wins
        (80, 100.0, 40, 80, 100.0, 50, 1, 1, False),
        (80, 100.0, 50, 80, 100.0, 40, 1, 0, False),  # time ignored -> addr decides (va_a < va_b -> 0)
        (80, 100.0, 50, 80, 100.0, 40, 1, 0, True),   # swapped addr (va_b > va_a -> 1)
        (255, 0.0, 1, 79, 0.0, 1, 0, 0, False),       # demonstrates wrapped priority 79 loses to 255!
    ]
    for ap, ad, at, bp, bd, bt, cd, ct, sw in prio_tests:
        na_va, nb_va = (va_b, va_a) if sw else (va_a, va_b)
        na = {"sound_id": 1, "prio": ap, "dist_sq": ad, "start_tick": at, "addr": na_va}
        nb = {"sound_id": 1, "prio": bp, "dist_sq": bd, "start_tick": bt, "addr": nb_va}
        lines = [
            f"w {na_va:08x} {pack_node(na).hex()}",
            f"w {nb_va:08x} {pack_node(nb).hex()}",
            f"call {FN_PRIO_CMP:08x} {na_va:08x} {nb_va:08x} {cd:08x} {ct:08x}",
        ]
        add_case("prio_cmp", lines, {
            "a": na, "b": nb, "check_dist": cd, "check_time": ct
        })

    # ------------------------------------------------------------------
    # Family 7: SoundChannelAlloc (0x004DFB50)
    # ------------------------------------------------------------------
    def build_alloc_case(name: str, want_flags: int, slots_spec: list[dict], incoming_spec: dict) -> None:
        # Layout: 16 slots at VA_G_CHANNELS (0..3 flags=1 stereo, 4..15 flags=0 2D)
        # Note: for eviction cases, set slot.buf = 0 so 0x004DFB50 returns cleanly after updating
        # victim.state = 2, victim.channel = 0, slot.node = 0 without touching DirectSound COM!
        # For free-slot cases, slot.buf = VA_DUMMY_BUFS + i*0x60 with *buf != 0 and buf[7] (isPlaying) set!
        lines = []
        ch_meta = []
        inc_va = VA_NODE_POOL + 17 * 0x60
        inc = dict(incoming_spec, addr=inc_va, sound_id=1)
        lines.append(f"w {inc_va:08x} {pack_node(inc).hex()}")
        for i in range(16):
            s = slots_spec[i]
            ch_va = VA_G_CHANNELS + i * 0x20
            buf_va = VA_DUMMY_BUFS + i * 0x60
            node_va = 0
            node_obj = None
            if s["occupied"]:
                node_va = VA_NODE_POOL + i * 0x60
                node_obj = {
                    "sound_id": 1, "prio": s["prio"], "dist_sq": s["dist_sq"],
                    "start_tick": s["start_tick"], "addr": node_va,
                    "channel": ch_va, "state": 1,
                }
                lines.append(f"w {node_va:08x} {pack_node(node_obj).hex()}")
                # Set buf pointer to 0 on occupied slots so eviction completes cleanly without COM!
                use_buf_va = 0
            else:
                use_buf_va = buf_va
                # SoundBuf: +0x00 = non-zero DirectSound ptr sentinel, +0x1C = isPlaying
                b_bytes = bytearray(0x24)
                struct.pack_into("<I", b_bytes, 0x00, 0xCAFEBABE)
                struct.pack_into("<I", b_bytes, 0x1C, s.get("is_playing", 0))
                lines.append(f"w {buf_va:08x} {b_bytes.hex()}")
            ch_bytes = struct.pack("<IIIIIIII", use_buf_va, s["flags"], node_va, 0, 0, 0, 0, 0)
            lines.append(f"w {ch_va:08x} {ch_bytes.hex()}")
            ch_meta.append({
                "idx": i, "addr": ch_va, "flags": s["flags"],
                "node": node_obj, "is_playing": s.get("is_playing", 0),
            })
        lines.append(f"r ebx {want_flags:08x}")
        lines.append(f"call {FN_CHAN_ALLOC:08x} 00000000 00000000 {inc_va:08x}")
        add_case("chan_alloc", lines, {
            "name": name, "want_flags": want_flags, "channels": ch_meta, "incoming": inc
        })

    def make_pool(mode_flags: int = 0) -> list[dict]:
        pool = []
        for i in range(16):
            pool.append({
                "flags": 1 if i < 4 else mode_flags,
                "occupied": True,
                "prio": 100, "dist_sq": 100.0, "start_tick": 50 + i, "is_playing": 0,
            })
        return pool

    # Case A: free slot in stereo band (slot 2 free, slots 0,1 occupied, slot 3 busy isPlaying=1)
    p = make_pool(0)
    p[2]["occupied"] = False
    p[3]["occupied"] = False
    p[3]["is_playing"] = 1
    build_alloc_case("free_stereo", 1, p, {"prio": 20, "dist_sq": 0.0, "start_tick": 200})

    # Case B: free slot in 2D band skipped because isPlaying=1, picks next free slot 7
    p = make_pool(0)
    p[5]["occupied"] = False
    p[5]["is_playing"] = 1
    p[7]["occupied"] = False
    build_alloc_case("free_2d_skip_playing", 0, p, {"prio": 20, "dist_sq": 0.0, "start_tick": 200})

    # Case C: full 2D pool, evicts lowest-priority victim (slot 9 prio 50)
    p = make_pool(0)
    p[9]["prio"] = 50
    build_alloc_case("evict_lowest_prio", 0, p, {"prio": 80, "dist_sq": 999.0, "start_tick": 1})

    # Case D: full 2D pool, all prio 80, victim selected by farthest distance (slot 11 dist 900)
    p = make_pool(0)
    for i in range(4, 16):
        p[i]["prio"] = 80
    p[11]["dist_sq"] = 900.0
    build_alloc_case("evict_farthest_dist", 0, p, {"prio": 100, "dist_sq": 999.0, "start_tick": 1})

    # Case E: full 2D pool, all prio 80 same dist, victim selected by oldest startTick (slot 14 tick 5)
    p = make_pool(0)
    for i in range(4, 16):
        p[i]["prio"] = 80
        p[i]["dist_sq"] = 100.0
    p[14]["start_tick"] = 5
    build_alloc_case("evict_oldest_tick", 0, p, {"prio": 100, "dist_sq": 999.0, "start_tick": 1})

    # Case F: full 2D pool, incoming same prio=80 as worst victim (slot 11 dist=900),
    # incoming has HIGHER addr (VA_NODE_POOL + 17*0x60 > slot 11) so threshold (checkDist=0, checkTime=0) SUCCEEDS!
    p = make_pool(0)
    for i in range(4, 16):
        p[i]["prio"] = 80
    p[11]["dist_sq"] = 900.0
    build_alloc_case("evict_equal_prio_addr_tie", 0, p, {"prio": 80, "dist_sq": 5000.0, "start_tick": 1})

    # Case G: full 2D pool, incoming lower prio (50 < 80) -> refused (returns 0)!
    p = make_pool(0)
    for i in range(4, 16):
        p[i]["prio"] = 80
    build_alloc_case("evict_refused_low_prio", 0, p, {"prio": 50, "dist_sq": 0.0, "start_tick": 9999})

    # Case H: full stereo pool (slots 0..3), incoming prio 255 evicts slot 1 (prio 80)
    p = make_pool(0)
    p[1]["prio"] = 80
    build_alloc_case("evict_stereo", 1, p, {"prio": 255, "dist_sq": 0.0, "start_tick": 200})

    # ------------------------------------------------------------------
    # Family 8: SpeechSoundFromTblKey (0x004E0650)
    # ------------------------------------------------------------------
    sp_keys = [
        (speech_pairs[0][1], 1),       # first entry
        (speech_pairs[100][1], 1),     # mid entry
        (speech_pairs[432][1], 1),     # mid entry
        (speech_pairs[-1][1], 1),      # last entry (#863)
        (0x7FFF, 1),                   # miss
        (0, 1),                        # miss
        (speech_pairs[0][1], 0),       # disabled -> 0
    ]
    for key, en in sp_keys:
        lines = [
            f"w {VA_G_SPEECH_ENABLED:08x} {struct.pack('<I', en).hex()}",
            f"call {FN_SPEECH_KEY:08x} {key & 0xFFFF:08x} 00000000",
        ]
        add_case("speech_tbl", lines, {"tbl_key": key, "enabled": en})

    (out_dir / "cases.txt").write_text("\n\n".join(case_blocks) + "\n")
    meta = {
        "seed": 8102,
        "sounds_count": len(rows),
        "speech_pairs_count": len(speech_pairs),
        "npc_entries": {str(k): v for k, v in npc_entries.items()},
        "speech_pairs": speech_pairs,
        "cases": meta_cases,
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"GENERATED {len(meta_cases)} cases into {out_dir}")


# ---------------------------------------------------------------------------
# Parse EmuBoundary.java output and check against Python model + controls
# ---------------------------------------------------------------------------
def parse_emu_out(path: Path) -> tuple[dict[int, dict], list[str], list[str]]:
    cases: dict[int, dict] = {}
    reads: list[str] = []
    writes: list[str] = []
    cur: dict | None = None
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = line.split()
        tag = parts[0]
        if tag == "C":
            idx = int(parts[1])
            fn = int(parts[2], 16)
            cur = {"idx": idx, "fn": fn, "dumps": {}, "kind": "RET"}
            if parts[3] in ("OBS", "STOP"):
                cur["kind"] = parts[3]
                cur["pc"] = int(parts[4], 16)
                for p in parts[5:]:
                    if "=" in p:
                        k, v = p.split("=", 1)
                        cur[k] = int(v, 16) if k != "steps" else int(v)
            else:
                for p in parts[3:]:
                    if "=" in p:
                        k, v = p.split("=", 1)
                        cur[k] = int(v, 16) if k in ("eax", "edx") else int(v)
            cases[idx] = cur
        elif tag == "A" and cur is not None:
            cur["stack"] = bytes.fromhex(parts[1])
        elif tag == "D" and cur is not None:
            addr = int(parts[1], 16)
            cur["dumps"][addr] = bytes.fromhex(parts[2])
        elif tag == "R":
            reads.append(line)
        elif tag == "W":
            writes.append(line)
    return cases, reads, writes


def eval_cases(
    meta: dict,
    rows: list[dict],
    emu: dict[int, dict],
    *,
    mutate: str | None = None,
) -> tuple[dict[str, dict], int]:
    npc_entries = {int(k): v for k, v in meta["npc_entries"].items()}
    speech_pairs = [tuple(p) for p in meta["speech_pairs"]]
    stats: dict[str, dict] = {}
    total_bad = 0
    for c in meta["cases"]:
        fam = c["family"]
        st = stats.setdefault(fam, {"cases": 0, "ok": 0, "bad": 0, "first_err": None})
        st["cases"] += 1
        rec = emu.get(c["case_idx"])
        if rec is None:
            st["bad"] += 1
            total_bad += 1
            st["first_err"] = st["first_err"] or f"missing case {c['case_idx']}"
            continue
        ok = False
        err = ""
        if fam == "group_pick":
            seed = list(c["seed"])
            got_pick = rec.get("eax")
            got_seed = list(struct.unpack("<II", rec["dumps"][VA_PLAYER_UNIT + 0x20]))
            exp_pick = sound_group_pick(
                c["sound_id"], rows, seed,
                table_null=c["table_null"],
                last_played_override=tuple(c["last_played"]),
                mutate=mutate,
            )
            ok = rec["kind"] == "RET" and got_pick == exp_pick and got_seed == seed
            if not ok:
                err = f"case {c['case_idx']} sid={c['sound_id']}: got=({got_pick},{got_seed}) exp=({exp_pick},{seed})"
        elif fam == "variant_pick":
            seed = list(c["seed"])
            cls = c["npc_class"]
            entry = list(npc_entries[cls]) if cls in npc_entries else None
            if entry is not None and c["prev_pick"] != 0:
                entry[4] = c["prev_pick"]
            exp_pick, exp_last = sound_variant_pick(cls, c["mode"], c["tod"], entry, rows, seed, mutate=mutate)
            got_pick = rec.get("eax")
            got_seed = list(struct.unpack("<II", rec["dumps"][VA_PLAYER_UNIT + 0x20]))
            ok = rec["kind"] == "RET" and got_pick == exp_pick and got_seed == seed
            if ok and cls in npc_entries and c["mode"] != 2:
                got_lp, got_tk = struct.unpack("<ii", rec["dumps"][NPC_CLASS_TO_VA[cls] + 0x10])
                ok = (got_lp == exp_last and got_tk == 0x1000)
            if not ok:
                err = f"case {c['case_idx']} cls=0x{cls:X} mode={c['mode']}: got={got_pick} exp={exp_pick}"
        elif fam == "build_path":
            sid = c["sound_id"]
            fn = c["override_fn"] if c["override_fn"] is not None else rows[sid]["filename"]
            exp_ok, exp_path = sound_build_path(sid, fn, mutate=mutate)
            if not exp_ok:
                ok = rec["kind"] == "OBS" and rec["pc"] == VA_FATAL_LINE
                if not ok:
                    err = f"case {c['case_idx']} expected fatal OBS, got {rec['kind']} @ {rec.get('pc')}"
            else:
                raw_out = rec["dumps"][VA_PATH_OUT]
                got_path = raw_out.split(b"\x00", 1)[0].decode("latin1")
                ok = rec["kind"] == "RET" and got_path == exp_path
                if not ok:
                    err = f"case {c['case_idx']} sid={sid}: got={got_path!r} exp={exp_path!r}"
        elif fam == "pan_vol_2d":
            exp_pc, exp_arg = sound_3d_to_2d_boundary(c["x"], c["y"], c["z"], mutate=mutate)
            # In 0x00516830, stack at OBS __CIlog/__CIpow: [esp+0]=retaddr, [esp+4]=edi, [esp+8]=esi, [esp+12]=ebx, [esp+16]=saved_ebp, [esp+20]=ret2, [esp+24]=x, [esp+28]=[ebp+0xC]
            stk = rec.get("stack", b"")
            got_arg = struct.unpack_from("<f", stk, 28)[0] if len(stk) >= 32 else float("nan")
            ok = rec["kind"] == "OBS" and rec["pc"] == exp_pc and got_arg == exp_arg
            if not ok:
                err = f"case {c['case_idx']} ({c['x']},{c['y']},{c['z']}): got=(pc=0x{rec.get('pc',0):08X}, arg={got_arg}) exp=(pc=0x{exp_pc:08X}, arg={exp_arg})"
        elif fam == "set_pos":
            exp_dsq = sound_set_pos(c["dx"], c["dy"], c["dz"], mutate=mutate)
            raw_d = rec["dumps"][VA_NODE_POOL + 0x0C]
            gx, gy, gz, gdsq = struct.unpack("<ffff", raw_d)
            ok = rec["kind"] == "RET" and gx == f32(c["dx"]) and gy == f32(c["dy"]) and gz == f32(c["dz"]) and gdsq == exp_dsq
            if not ok:
                err = f"case {c['case_idx']}: got_dsq={gdsq} exp_dsq={exp_dsq}"
        elif fam == "spatial_vol":
            exp_vol, _ = sound_channel_update_spatial(
                sound_id=c["sound_id"], row=rows[c["sound_id"]],
                node_vol=c["node_vol"], dx=c["dx"], dy=c["dy"], dz=c["dz"],
                slot_flags=c["slot_flags"], sfx_vol=c["sfx_vol"], music_vol=c["music_vol"],
                menu_duck=c["menu_duck"], solo_duck=c["solo_duck"],
                sound_mode=c["sound_mode"], bias_3d=c["bias_3d"],
                mutate=mutate,
            )
            if c["slot_flags"] == 0:
                sx = f32(f32(c["dx"]) * SCALE_INV_320)
                sy = f32(f32(c["dy"]) * SCALE_INV_320)
                sz = f32(f32(c["dz"]) * SCALE_INV_320)
                exp_pc, exp_arg = sound_3d_to_2d_boundary(sx, sy, sz)
                stk = rec.get("stack", b"")
                got_x = struct.unpack_from("<f", stk, 24)[0] if len(stk) >= 32 else float("nan")
                got_arg = struct.unpack_from("<f", stk, 28)[0] if len(stk) >= 32 else float("nan")
                # ESI is still pre_atten_vol (0x00516830 saves ESI before modifying it after __CIpow)
                ok = (
                    rec["kind"] == "OBS"
                    and rec["pc"] == exp_pc
                    and rec["esi"] == (exp_vol & 0xFFFFFFFF)
                    and got_x == sx
                    and got_arg == exp_arg
                )
                if not ok:
                    err = f"case {c['case_idx']} 2D sid={c['sound_id']}: got=(pc={hex(rec.get('pc',0))}, vol={rec.get('esi')}, x={got_x}, arg={got_arg}) exp=({hex(exp_pc)},{exp_vol},{sx},{exp_arg})"
            else:
                ok = (
                    rec["kind"] == "OBS"
                    and rec["pc"] == VA_OBS_SET_VOL
                    and rec["edx"] == (exp_vol & 0xFFFFFFFF)
                )
                if not ok:
                    err = f"case {c['case_idx']} stereo sid={c['sound_id']}: got=(pc={hex(rec.get('pc',0))}, vol={rec.get('edx')}) exp={exp_vol}"
        elif fam == "prio_cmp":
            exp = sound_compare_priority(c["a"], c["b"], c["check_dist"], c["check_time"], mutate=mutate)
            got = rec.get("eax")
            ok = rec["kind"] == "RET" and got == exp
            if not ok:
                err = f"case {c['case_idx']}: got={got} exp={exp}"
        elif fam == "chan_alloc":
            exp_addr, _ = sound_channel_alloc(c["channels"], c["want_flags"], c["incoming"], mutate=mutate)
            got_addr = rec.get("eax")
            ok = rec["kind"] == "RET" and got_addr == exp_addr
            if not ok:
                err = f"case {c['case_idx']} {c['name']}: got=0x{got_addr:08X} exp=0x{exp_addr:08X}"
        elif fam == "speech_tbl":
            exp = speech_sound_from_tbl_key(c["tbl_key"], speech_pairs, c["enabled"], mutate=mutate)
            got = rec.get("eax")
            ok = rec["kind"] == "RET" and got == exp
            if not ok:
                err = f"case {c['case_idx']} key={c['tbl_key']} en={c['enabled']}: got={got} exp={exp}"

        if ok:
            st["ok"] += 1
        else:
            st["bad"] += 1
            total_bad += 1
            if st["first_err"] is None:
                st["first_err"] = err
    return stats, total_bad


def cmd_check(args: argparse.Namespace) -> None:
    out_dir = Path(args.out_dir)
    meta = json.loads((out_dir / "meta.json").read_text())
    rows = load_sounds_txt(Path(args.sounds_txt))
    emu, reads, writes = parse_emu_out(out_dir / "emu.out")

    stats, bad = eval_cases(meta, rows, emu, mutate=None)
    total = sum(s["cases"] for s in stats.values())
    ok = sum(s["ok"] for s in stats.values())

    print(f"CHECK audio_emu total={total} ok={ok} mismatches={bad} untraced_reads={len(reads)} untraced_writes={len(writes)}")
    for fam, st in stats.items():
        extra = f"  FIRST_ERR={st['first_err']}" if st["first_err"] else ""
        print(f"  family={fam:14s} cases={st['cases']:3d} ok={st['ok']:3d} mismatches={st['bad']:3d}{extra}")
    if reads:
        print("UNTRACED READS:")
        for r in reads[:20]:
            print(" ", r)
    if writes:
        print("UNTRACED WRITES:")
        for w in writes[:20]:
            print(" ", w)

    # Single-branch negative controls
    controls = [
        ("group_no_shrink3", "group_pick"),
        ("group_no_hist", "group_pick"),
        ("var_no_retry", "variant_pick"),
        ("var_tod_swap", "variant_pick"),
        ("path_local_off1", "build_path"),
        ("panvol_cap50", "pan_vol_2d"),
        ("panvol_thr1", "pan_vol_2d"),
        ("panvol_le2", "pan_vol_2d"),
        ("setpos_clamp1500", "set_pos"),
        ("spatial_no_falloff", "spatial_vol"),
        ("spatial_duck_ui", "spatial_vol"),
        ("spatial_duck_solo", "spatial_vol"),
        ("prio_no_dist", "prio_cmp"),
        ("prio_no_time", "prio_cmp"),
        ("alloc_evict_dist", "chan_alloc"),
        ("speech_ignore_en", "speech_tbl"),
    ]
    print("negative_controls:")
    ctrl_ok = 0
    for mut, target_fam in controls:
        mst, mbad = eval_cases(meta, rows, emu, mutate=mut)
        fam_bad = mst[target_fam]["bad"]
        passed = fam_bad > 0
        if passed:
            ctrl_ok += 1
        print(f"  mutation={mut:20s} family={target_fam:14s} mismatches={fam_bad:3d} ({'PASS' if passed else 'FAIL'})")
    print(f"controls_passed={ctrl_ok}/{len(controls)}")
    if bad != 0 or len(reads) != 0 or len(writes) != 0 or ctrl_ok != len(controls):
        sys.exit(1)


# ---------------------------------------------------------------------------
# Live --sound harness log checker (Plan 0081 Phase 3)
# ---------------------------------------------------------------------------
def _u32_to_f32(u: int) -> float:
    return struct.unpack("<f", struct.pack("<I", u & 0xFFFFFFFF))[0]


def _sounds_static_sha(rows: list[dict]) -> str:
    packed = pack_sounds_table(rows)
    h = hashlib.sha256()
    for i in range(len(rows)):
        b = i * SOUND_HDR_SIZE
        h.update(packed[b : b + 0x50])
        h.update(packed[b + 0x51 : b + 0x64])
        h.update(packed[b + 0x80 : b + 0x81])
    return h.hexdigest()


def parse_live_logs(log_paths: list[Path]) -> tuple[list[tuple[str, str, dict]], int]:
    """Parse AU* JSON event lines and count LOGERR lines across live logs."""
    events: list[tuple[str, str, dict]] = []
    logerrs = 0
    for lp in log_paths:
        with lp.open("r", encoding="latin1", errors="replace") as f:
            for ln in f:
                if " " not in ln:
                    continue
                tag, rest = ln.split(" ", 1)
                if tag == "LOGERR":
                    logerrs += 1
                elif tag.startswith("AU"):
                    try:
                        events.append((lp.name, tag, json.loads(rest)))
                    except json.JSONDecodeError:
                        logerrs += 1
    return events, logerrs


def eval_live_events(
    events: list[tuple[str, str, dict]],
    *,
    rows: list[dict],
    env_rows: list[dict],
    lvl_env: dict[int, int],
    ms_by_id: dict[str, dict],
    cls_to_ms: dict[int, set[str]],
    npc_entries: dict[int, list[int]],
    speech_pairs: list[tuple[int, int]],
    plr_numpad_base: dict[int, int],
    mutate: str | None = None,
) -> tuple[dict[str, dict], dict]:
    """Check every logged live audio event against the clean-room Python models."""
    exp_sounds_sha = _sounds_static_sha(rows)
    exp_env_sha = hashlib.sha256(pack_soundenv_table(env_rows)).hexdigest()
    pos_songs = [r["Song"] for r in env_rows if r["Song"] > 0]
    exp_min_song, exp_max_song = min(pos_songs), max(pos_songs)

    stats: dict[str, dict] = {}
    cov: dict = {
        "wrap80_cases": 0,
        "wrap80_sids": set(),
        "alloc_kinds": collections.Counter(),
        "pan_vals": set(),
        "atten_vals": set(),
        "d_ge2_cases": 0,
        "d_lt2_cases": 0,
        "mducks": set(),
        "sducks": set(),
        "music_vols": set(),
        "songs_seen": set(),
        "hysteresis_deltas": [],
        "amb_switches": [],
        "evt_init_cnt": 0,
        "evt_fire_cnt": 0,
        "fstep_mats": set(),
        "mon_att": 0,
        "mon_wea": 0,
        "mon_hit": 0,
        "mon_death": 0,
        "mon_neu": 0,
        "var_modes": collections.Counter(),
        "speech_keys": [],
        "pkt3f_phrases": [],
        "stream_paths": set(),
    }

    def rec(fam: str, ok: bool, err: str = "") -> None:
        st = stats.setdefault(fam, {"checked": 0, "ok": 0, "bad": 0, "first_err": None})
        st["checked"] += 1
        if ok:
            st["ok"] += 1
        else:
            st["bad"] += 1
            if st["first_err"] is None:
                st["first_err"] = err

    for fname, tag, d in events:
        if tag == "AUTBL":
            ov_ok = True
            for k, v in d["overlaps"].items():
                r = rows[int(k)]
                if v != [r["group_size"], r["base_sound_id"], r["num_blocks"]]:
                    ov_ok = False
            ok = (
                d["sounds_count"] == len(rows)
                and d["env_count"] == len(env_rows)
                and d["min_song"] == exp_min_song
                and d["max_song"] == exp_max_song
                and d["resume_ptr"] != 0
                and d["sounds_sha"] == exp_sounds_sha
                and d["env_sha"] == exp_env_sha
                and ov_ok
            )
            rec("table_load", ok, f"{fname}: AUTBL mismatch cnt={d['sounds_count']}/{d['env_count']}")
        elif tag == "AUMIXINIT":
            exp_cf = [1, 1, 1, 1] + [0 if d["mode"] == 0 else (2 if d["mode"] == 1 else 6)] * 12
            rec("mixer_init", d["mixer"] == 1 and d["chan_flags"] == exp_cf, f"{fname}: chan_flags={d['chan_flags']}")
        elif tag == "AUPATH":
            sid = d["sid"]
            eok, ep = sound_build_path(sid, rows[sid]["filename"], mutate=mutate)
            rec("build_path", eok and ep == d["path"], f"{fname}: sid={sid} got={d['path']!r} exp={ep!r}")
        elif tag == "AUGRP":
            if d["seed0"] is None or d["seed1"] is None:
                continue
            seed = list(d["seed0"])
            ep = sound_group_pick(
                d["sid"], rows, seed,
                table_null=(d["tbl"] == 0),
                last_played_override=tuple(d["lp"]),
                mutate=mutate,
            )
            rec("group_pick", ep == d["ret"] and seed == d["seed1"],
                f"{fname}: sid={d['sid']} gs={d['gs']} got=({d['ret']},{d['seed1']}) exp=({ep},{seed})")
        elif tag == "AUVAR":
            if d["seed0"] is None or d["seed1"] is None:
                continue
            seed = list(d["seed0"])
            cls = d["cls"]
            ent = list(npc_entries[cls]) if cls in npc_entries else None
            if ent is not None and d["prev_lp"] is not None:
                ent[4] = d["prev_lp"]
            ep, elp = sound_variant_pick(cls, d["mode"], d["tod"], ent, rows, seed, mutate=mutate)
            ok = (ep == d["ret"] and seed == d["seed1"] and (ent is None or elp == d["new_lp"]))
            cov["var_modes"][d["mode"]] += 1
            rec("variant_pick", ok, f"{fname}: cls={cls} mode={d['mode']} got={d['ret']} exp={ep}")
        elif tag == "AUSPTBL":
            er = speech_sound_from_tbl_key(d["key"], speech_pairs, d["en"], mutate=mutate)
            cov["speech_keys"].append((d["key"], d["ret"]))
            rec("speech_tbl", er == d["ret"], f"{fname}: key={d['key']} got={d['ret']} exp={er}")
        elif tag == "AUPLAY":
            dx, dy, dz = _u32_to_f32(d["dx_h"]), _u32_to_f32(d["dy_h"]), _u32_to_f32(d["dz_h"])
            got_dsq = _u32_to_f32(d["dsq_h"])
            exp_dsq = sound_set_pos(dx, dy, dz, mutate=mutate)
            if d["is_plr"] == 1:
                if mutate == "play_no_wrap80":
                    exp_post = min(d["pre_prio"] + 0x50, 255)
                else:
                    exp_post = (d["pre_prio"] + 0x50) & 0xFF
                if d["pre_prio"] + 0x50 >= 256:
                    cov["wrap80_cases"] += 1
                    cov["wrap80_sids"].add(d["sid"])
            else:
                exp_post = d["pre_prio"]
            ok = (got_dsq == exp_dsq and d["post_prio"] == exp_post)
            rec("play_prio_pos", ok,
                f"{fname}: sid={d['sid']} is_plr={d['is_plr']} prio={d['pre_prio']}->{d['post_prio']} exp={exp_post} dsq={got_dsq}/{exp_dsq}")
        elif tag == "AUALLOC":
            slots = []
            for s in d["slots"]:
                n = s["node"]
                n2 = None if n is None else {
                    "addr": n["addr"], "prio": n["prio"], "start_tick": n["start_tick"],
                    "dist_sq": _u32_to_f32(n["dsq_h"]),
                }
                slots.append({
                    "idx": s["idx"], "addr": s["addr"], "flags": s["flags"],
                    "is_playing": s["is_playing"], "node": n2,
                })
            inc = d["inc"]
            inc2 = {
                "addr": inc["addr"], "prio": inc["prio"], "start_tick": inc["start_tick"],
                "dist_sq": _u32_to_f32(inc["dsq_h"]),
            }
            ea, _ = sound_channel_alloc(slots, d["want"], inc2, mutate=mutate)
            cov["alloc_kinds"][d["kind"]] += 1
            rec("chan_alloc", ea == d["ret"], f"{fname}: kind={d['kind']} got=0x{d['ret']:08X} exp=0x{ea:08X}")
        elif tag == "AUPANVOL":
            x, y, z = _u32_to_f32(d["x_h"]), _u32_to_f32(d["y_h"]), _u32_to_f32(d["z_h"])
            dist = f32(math.sqrt(f32(x * x + y * y + z * z)))
            if dist >= 2.0:
                cov["d_ge2_cases"] += 1
            else:
                cov["d_lt2_cases"] += 1
            cov["pan_vals"].add(d["pan"])
            cov["atten_vals"].add(d["atten"])
            ev, ep = sound_3d_to_2d_pan_vol(x, y, z, mutate=mutate)
            rec("pan_vol_2d", (ev, ep) == (d["atten"], d["pan"]),
                f"{fname}: ({x},{y},{z}) got=({d['atten']},{d['pan']}) exp=({ev},{ep})")
        elif tag == "AUSPAT":
            dx, dy, dz = _u32_to_f32(d["dx_h"]), _u32_to_f32(d["dy_h"]), _u32_to_f32(d["dz_h"])
            cov["mducks"].add(d["menu_duck"])
            cov["sducks"].add(d["solo_duck"])
            cov["music_vols"].add(d["music_vol"])
            ev, _ = sound_channel_update_spatial(
                sound_id=d["sid"], row=rows[d["sid"]], node_vol=d["nvol"],
                dx=dx, dy=dy, dz=dz, slot_flags=d["sflags"],
                sfx_vol=d["sfx_vol"], music_vol=d["music_vol"],
                menu_duck=d["menu_duck"], solo_duck=d["solo_duck"],
                sound_mode=d["sound_mode"], bias_3d=d["bias_3d"], mixer_on=d["mixer_on"],
                mutate=mutate,
            )
            if d["sflags"] == 0:
                sx = f32(dx * SCALE_INV_320)
                sy = f32(dy * SCALE_INV_320)
                sz = f32(dz * SCALE_INV_320)
                ea, ep = sound_3d_to_2d_pan_vol(sx, sy, sz, mutate=mutate)
                efv = c_div_trunc(ev * ea, 255)
                ok = (efv == d["final_vol"] and ea == d["atten"] and ep == d["pan"])
                err = f"{fname}: 2D sid={d['sid']} got=({d['final_vol']},{d['atten']},{d['pan']}) exp=({efv},{ea},{ep})"
            else:
                ok = (ev == d["final_vol"] and d["pan"] is None)
                err = f"{fname}: stereo sid={d['sid']} got={d['final_vol']} exp={ev}"
            rec("spatial_vol", ok, err)
        elif tag == "AUDBVOL":
            occl = _u32_to_f32(d["occl_h"])
            edb = sound_buf_vol_db(d["vol"], d["master"], occl, d["bflags"], mutate=mutate)
            rec("linear_to_db", edb == d["db"], f"{fname}: vol={d['vol']} master={d['master']} got={d['db']} exp={edb}")
        elif tag == "AUDBPAN":
            edb = sound_buf_pan_db(d["pan"], mutate=mutate)
            rec("linear_to_db", edb == d["db"], f"{fname}: pan={d['pan']} got={d['db']} exp={edb}")
        elif tag == "AUCHSTART":
            r = rows[d["sid"]]
            band_ok = (d["chan"] < 4) if d["stereo"] != 0 else (4 <= d["chan"] < 16)
            ok = (d["stream"] == r["stream"] and d["loop"] == r["loop"] and band_ok)
            if d["stream"] != 0:
                eok, ep = sound_build_path(d["sid"], r["filename"], mutate=mutate)
                ok = ok and eok and d["path"] == ep
                cov["stream_paths"].add(d["path"])
            rec("chan_start", ok, f"{fname}: sid={d['sid']} chan={d['chan']} path={d['path']!r}")
        elif tag == "AUENV":
            if d["kind"] == "amb":
                se = lvl_env.get(d["lvl"])
                er = env_rows[d["env"]] if 0 <= d["env"] < len(env_rows) else None
                ok = (se == d["env"] and er is not None and d["new_amb"] in (er["Day Ambience"], er["Night Ambience"]))
                cov["amb_switches"].append((d["lvl"], d["old_amb"], d["new_amb"]))
                rec("env_music", ok, f"{fname}: amb lvl={d['lvl']} env={d['env']} new={d['new_amb']}")
            elif d["kind"] == "pin":
                se = lvl_env.get(d["new_lvl"])
                er = env_rows[se] if se is not None else None
                ok = (er is not None and d["mat1"] == er["Material 1"] and d["mat2"] == er["Material 2"])
                rec("env_music", ok, f"{fname}: pin lvl={d['new_lvl']} mat={d['mat1']},{d['mat2']}")
        elif tag == "AUENVEVT":
            if d["seed0"] is None or d["seed1"] is None:
                continue
            seed = list(d["seed0"])
            if d["kind"] == "init":
                ed, el = sound_env_event_init(d["ev_delay"], d["tick"], seed, mutate=mutate)
                cov["evt_init_cnt"] += 1
                ok = (ed == d["delay"] and el == d["last_tick"] and seed == d["seed1"])
                rec("env_event_rng", ok, f"{fname}: evt_init got=({d['delay']},{d['last_tick']}) exp=({ed},{el})")
            elif d["kind"] == "fire":
                ex, ey, endel = sound_env_event_fire(d["ev_delay"], seed, mutate=mutate)
                cov["evt_fire_cnt"] += 1
                ok = (ex == d["x"] and ey == d["y"] and endel == d["next_delay"] and seed == d["seed1"])
                rec("env_event_rng", ok, f"{fname}: evt_fire got=({d['x']},{d['y']},{d['next_delay']}) exp=({ex},{ey},{endel})")
        elif tag == "AUMUS":
            if d["kind"] == "song":
                se = lvl_env.get(d["lvl"])
                er = env_rows[se] if se is not None else None
                hyst_ok = True
                if d["old_song"] != 0:
                    delta = (d["tick"] - d["enter_tick"]) & 0xFFFFFFFF
                    cov["hysteresis_deltas"].append(delta)
                    hyst_ok = (delta >= 75)
                ok = (er is not None and d["new_song"] == er["Song"] and hyst_ok)
                cov["songs_seen"].add(d["new_song"])
                rec("env_music", ok, f"{fname}: song lvl={d['lvl']} old={d['old_song']} new={d['new_song']} dt={d['tick']-d['enter_tick']}")
        elif tag == "AUMUSBLK":
            r = rows[d["song"]]
            exp_blks = [r["block1"], r["block2"], r["block3"]]
            exp_off = music_next_block_offset(d["pos"], exp_blks, mutate=mutate)
            ok = (d["blocks"] == exp_blks and d["new_off"] == exp_off)
            rec("music_blocks", ok, f"{fname}: song={d['song']} pos={d['pos']} got={d['new_off']} exp={exp_off}")
        elif tag == "AUMATK":
            ms_names = cls_to_ms.get(d["ucls"], set())
            ok = False
            if d["part"] == "att":
                cov["mon_att"] += 1
                for mn in ms_names:
                    m = ms_by_id[mn]
                    k_sid = "Attack1" if d["mode"] == 4 else "Attack2"
                    k_del = "Att1Del" if d["mode"] == 4 else "Att2Del"
                    if m[k_sid] == d["sid"] and d["delay"] in (0, m[k_del]):
                        ok = True
                        break
            else:
                cov["mon_wea"] += 1
                spd = max(d["anim_spd"], 1) if d["anim_spd"] != 0 else 1
                for mn in ms_names:
                    m = ms_by_id[mn]
                    k_sid = "Weapon1" if d["mode"] == 4 else "Weapon2"
                    k_del = "Wea1Del" if d["mode"] == 4 else "Wea2Del"
                    k_vol = "Wea1Vol" if d["mode"] == 4 else "Wea2Vol"
                    exp_del = ((m[k_del] << 8) + 128) // spd
                    if m[k_sid] == d["sid"] and m[k_vol] == d["vol"] and d["delay"] == exp_del:
                        ok = True
                        break
            rec("monsounds", ok, f"{fname}: AUMATK {d}")
        elif tag == "AUMHD":
            ms_names = cls_to_ms.get(d["ucls"], set())
            is_hit = d["mode"] in (3, 13)
            if is_hit:
                cov["mon_hit"] += 1
            else:
                cov["mon_death"] += 1
            ok = False
            for mn in ms_names:
                m = ms_by_id[mn]
                if is_hit and m["HitSound"] == d["sid"] and d["delay"] == m["HitDelay"]:
                    ok = True
                    break
                if (not is_hit) and m["DeathSound"] == d["sid"] and d["delay"] == m["DeaDelay"]:
                    ok = True
                    break
            rec("monsounds", ok, f"{fname}: AUMHD {d}")
        elif tag == "AUMNEU":
            cov["mon_neu"] += 1
            ms_names = cls_to_ms.get(d["ucls"], set())
            ok = any(ms_by_id[mn]["Neutral"] == d["sid"] for mn in ms_names)
            rec("monsounds", ok, f"{fname}: AUMNEU {d}")
        elif tag == "AUFSTEP":
            cov["fstep_mats"].add((d["utype"], d["mat"], d["run"]))
            esid = sound_footstep_slot(d["base"], d["mat"], d["run"], mutate=mutate)
            rec("footstep_slot", esid == d["sid"], f"{fname}: fstep {d} exp={esid}")
        elif tag == "AUPKT3F":
            cov["pkt3f_phrases"].append(d["phrase"])
            rec("net_voice", 0x19 <= d["phrase"] <= 0x20, f"{fname}: pkt3f {d}")
        elif tag == "AUVOICE":
            base = plr_numpad_base.get(d["ucls"])
            esid = base + 2 * (d["evt"] - 0x19) if base is not None else -1
            rec("net_voice", esid == d["sid"], f"{fname}: voice {d} exp={esid}")

    return stats, cov


def cmd_check_live(args: argparse.Namespace) -> None:
    excel_dir = Path(args.excel_dir)
    rows = load_sounds_txt(excel_dir / "sounds.txt")
    env_rows = load_soundenviron_txt(excel_dir / "soundenviron.txt")
    lvl_env = load_levels_soundenv(excel_dir / "levels.txt")
    ms_by_id, cls_to_ms = load_monsounds_lookup(excel_dir, rows)

    pe = PEImage(Path(args.game_exe))
    npc_raw = pe.read(VA_NPC_TABLE_LO, VA_NPC_TABLE_HI - VA_NPC_TABLE_LO)
    npc_entries = {cls: list(struct.unpack_from("<6i", npc_raw, va - VA_NPC_TABLE_LO))
                   for cls, va in NPC_CLASS_TO_VA.items()}
    sp_raw = pe.read(VA_SPEECH_PAIRS_LO, VA_SPEECH_PAIRS_HI - VA_SPEECH_PAIRS_LO)
    speech_pairs: list[tuple[int, int]] = []
    for off in range(0, len(sp_raw) - 8, 8):
        sid, key = struct.unpack_from("<ii", sp_raw, off)
        if sid == 0:
            break
        speech_pairs.append((sid, key))
    pvp = struct.unpack("<7I", pe.read(VA_PLAYER_VOICE_TABLE, 28))
    plr_numpad_base = {cls: struct.unpack("<I", pe.read(va + 0x20, 4))[0] for cls, va in enumerate(pvp)}

    log_paths = [Path(p) for p in args.logs]
    events, logerrs = parse_live_logs(log_paths)
    common_kw = dict(
        rows=rows, env_rows=env_rows, lvl_env=lvl_env, ms_by_id=ms_by_id,
        cls_to_ms=cls_to_ms, npc_entries=npc_entries, speech_pairs=speech_pairs,
        plr_numpad_base=plr_numpad_base,
    )
    stats, cov = eval_live_events(events, mutate=None, **common_kw)
    total = sum(s["checked"] for s in stats.values())
    ok = sum(s["ok"] for s in stats.values())
    bad = sum(s["bad"] for s in stats.values())

    # Single-rule negative controls (each must fail >= 1 live event in its target family)
    live_controls = [
        ("panvol_3db",           "pan_vol_2d"),
        ("panvol_div15",         "pan_vol_2d"),
        ("play_no_wrap80",       "play_prio_pos"),
        ("spatial_no_falloff",   "spatial_vol"),
        ("spatial_no_music_vol", "spatial_vol"),
        ("spatial_duck_ui",      "spatial_vol"),
        ("spatial_duck_solo",    "spatial_vol"),
        ("group_no_hist",        "group_pick"),
        ("path_no_local",        "build_path"),
        ("path_no_music",        "build_path"),
        ("alloc_evict_dist",     "chan_alloc"),
        ("db_1000_coeff",        "linear_to_db"),
        ("fstep_no_run24",       "footstep_slot"),
        ("env_evt_wrong_lo",     "env_event_rng"),
        ("mus_blk_drop_b1",      "music_blocks"),
        ("speech_key_off1",      "speech_tbl"),
    ]
    ctrl_rows = []
    ctrl_ok = 0
    for mut, fam in live_controls:
        mst, _ = eval_live_events(events, mutate=mut, **common_kw)
        fbad = mst.get(fam, {}).get("bad", 0)
        passed = fbad > 0
        if passed:
            ctrl_ok += 1
        ctrl_rows.append((mut, fam, fbad, passed))

    print(f"CHECK audio_live logs={len(log_paths)} total={total} ok={ok} mismatches={bad} logerrs={logerrs} controls={ctrl_ok}/{len(live_controls)}")
    print("Per-family checks:")
    for fam in sorted(stats):
        st = stats[fam]
        extra = f"  FIRST_ERR={st['first_err']}" if st["first_err"] else ""
        print(f"  {fam:16s} : {st['checked']:5d} checked, {st['bad']:4d} mismatches{extra}")
    print("Coverage highlights:")
    print(f"  wrap80_cases     : {cov['wrap80_cases']} (sids={sorted(cov['wrap80_sids'])})")
    print(f"  alloc_kinds      : {dict(cov['alloc_kinds'])}")
    pmin = min(cov["pan_vals"]) if cov["pan_vals"] else None
    pmax = max(cov["pan_vals"]) if cov["pan_vals"] else None
    amin = min(cov["atten_vals"]) if cov["atten_vals"] else None
    amax = max(cov["atten_vals"]) if cov["atten_vals"] else None
    print(f"  pan_vol_2d       : pan=[{pmin}..{pmax}] ({len(cov['pan_vals'])} distinct), atten=[{amin}..{amax}] ({len(cov['atten_vals'])} distinct), d>=2={cov['d_ge2_cases']}, d<2={cov['d_lt2_cases']}")
    print(f"  ducking          : menu_duck={len(cov['mducks'])} vals ([{min(cov['mducks']) if cov['mducks'] else None}..{max(cov['mducks']) if cov['mducks'] else None}]), solo_duck={len(cov['sducks'])} vals ([{min(cov['sducks']) if cov['sducks'] else None}..{max(cov['sducks']) if cov['sducks'] else None}]), music_vols={sorted(cov['music_vols'])}")
    print(f"  env_music        : songs={sorted(cov['songs_seen'])}, hyst_deltas={cov['hysteresis_deltas']}, amb_switches={cov['amb_switches']}, evt_init={cov['evt_init_cnt']}, evt_fire={cov['evt_fire_cnt']}")
    print(f"  monsounds        : att={cov['mon_att']}, wea={cov['mon_wea']}, hit={cov['mon_hit']}, death={cov['mon_death']}, neu={cov['mon_neu']}")
    print(f"  footstep_mats    : {sorted(cov['fstep_mats'])}")
    print(f"  npc_and_voice    : var_modes={dict(cov['var_modes'])}, speech_keys={cov['speech_keys']}, pkt3f={cov['pkt3f_phrases']}")
    print(f"  stream_paths     : {sorted(cov['stream_paths'])}")
    print("Negative controls (must fail >= 1 event each):")
    for mut, fam, fbad, passed in ctrl_rows:
        print(f"  {mut:22s} ({fam:14s}) : fails={fbad:5d} [{'PASS' if passed else 'FAIL'}]")

    if bad != 0 or logerrs != 0 or ctrl_ok != len(live_controls):
        sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description="Diablo II 1.14d audio model, ADR-0015 emulation & live log checker")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("generate", "check"):
        p = sub.add_parser(name)
        p.add_argument("--out-dir", default="workspace/logs/r81p2")
        p.add_argument("--game-exe", default="workspace/install/app/game.exe")
        p.add_argument("--sounds-txt", default="workspace/merged/data/global/excel/sounds.txt")
    pl = sub.add_parser("check-live")
    pl.add_argument("logs", nargs="+")
    pl.add_argument("--game-exe", default="workspace/install/app/game.exe")
    pl.add_argument("--excel-dir", default="workspace/merged/data/global/excel")
    args = ap.parse_args()
    if args.cmd == "generate":
        cmd_generate(args)
    elif args.cmd == "check":
        cmd_check(args)
    else:
        cmd_check_live(args)


if __name__ == "__main__":
    main()
