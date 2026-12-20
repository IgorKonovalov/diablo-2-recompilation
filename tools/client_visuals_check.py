#!/usr/bin/env python3
"""Independent verifier for Plan 0078 Phase 3 live client visuals gdb logs.

Checks every logged event from tools/gdb/client-visuals.gdb against independent
Python models over workspace/merged data files (COF bundles, loose .cof, .pl2,
items/palette/*.dat, monsters/*/cof/palshift.dat, randtransforms.dat, Excel
tables, DC6/DCC overlay headers) and pinned Game.exe dispatch tables, plus
single-branch negative controls (review rule 10).

Usage:
  python3 -I tools/client_visuals_check.py workspace/logs/r78p3/r78p3-s1-*.log
  python3 -I tools/client_visuals_check.py --merged workspace/merged --exe workspace/install/app/game.exe <log>...
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import cof as cof_mod  # noqa: E402
import cofbundle as cb_mod  # noqa: E402
import palette as pal_mod  # noqa: E402
import cof_palette_emu as cpe  # noqa: E402
import clt_effects_emu as cee  # noqa: E402

ACT_BUNDLES = {
    0: "cmncof_a1.d2",
    1: "cmncof_a2.d2",
    2: "cmncof_a3.d2",
    3: "cmncof_a4.d2",
    4: "cmncof_a6.d2",
}

G_CLIENT_LOCAL_HASH = 0x007A5270
G_CLIENT_SERVER_HASH = 0x007A5E70
G_RAND_TRANSFORMS = 0x007B9580

# Expected static RAM pointers in Pl2TableSet (0x004FB010)
EXPECTED_PL2_PTRS = {
    "alpha75": 0x007EE468,
    "alpha50": 0x007FE468,
    "alpha25": 0x0080E468,
    "light0":  0x0081EA68,
    "light31": 0x0081EA68 + 31 * 0x100,
    "inv0":    0x00820A68,
    "sel":     0x00821A68,
    "txt0":    0x007D5668,
    "add":     0x007DE468,
    "mul":     0x00821B68,
    "extra":   0x00831B68,
    "dark":    0x0081E468,
    "tcol":    0x007D563C,
    "hover":   0x007D6368,
    "red":     0x0081E568,
}

# .pl2 file offsets for every RAM region hashed by PL2A (palette.md)
PL2_FILE_SLICES = (
    ("base_palette",   0x00000, 0x0400),
    ("light_levels",   0x00400, 0x2000),
    ("inv_color_vars", 0x02400, 0x1000),
    ("selected_shift", 0x03400, 0x0100),
    ("alpha75",        0x03500, 0x10000),
    ("alpha50",        0x13500, 0x10000),
    ("alpha25",        0x23500, 0x10000),
    ("additive_blend", 0x33500, 0x10000),
    ("mult_blend",     0x43500, 0x10000),
    ("hue_vars_block", 0x53500, 0x8000),
    ("extra_blend",    0x5B500, 0x10000),
    ("darkened_shift", 0x6B500, 0x0100),
)


def sha24(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:24]


def read_pe_va(pe: bytes, va: int, size: int) -> bytes:
    """Read `size` bytes at virtual address `va` from a 32-bit PE image."""
    pe_off = struct.unpack_from("<I", pe, 0x3C)[0]
    n_sec = struct.unpack_from("<H", pe, pe_off + 6)[0]
    opt_sz = struct.unpack_from("<H", pe, pe_off + 20)[0]
    img_base = struct.unpack_from("<I", pe, pe_off + 24 + 28)[0]
    rva = va - img_base
    sec_off = pe_off + 24 + opt_sz
    for i in range(n_sec):
        o = sec_off + i * 40
        vsz, vaddr, rsz, rptr = struct.unpack_from("<4I", pe, o + 8)
        if vaddr <= rva < vaddr + max(vsz, rsz):
            foff = rptr + (rva - vaddr)
            return pe[foff:foff + size]
    raise ValueError(f"VA 0x{va:08X} not in PE sections")


def read_u32_table(pe: bytes, va: int, count: int) -> list[int]:
    raw = read_pe_va(pe, va, count * 4)
    return list(struct.unpack(f"<{count}I", raw))


def load_tsv(path: Path, skip_expansion: bool = False) -> list[dict[str, str]]:
    with open(path, encoding="latin-1") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if skip_expansion:
        first_col = next(iter(rows[0].keys()))
        rows = [r for r in rows if r.get(first_col) != "Expansion"]
    return rows


def to_int(val: str | None, default: int = 0) -> int:
    if val is None:
        return default
    s = val.strip()
    if not s:
        return default
    try:
        return int(s)
    except ValueError:
        return default


class GameData:
    def __init__(self, merged: Path, exe: Path):
        self.merged = merged
        self.pe = exe.read_bytes()
        excel = merged / "data/global/excel"

        # Dispatch tables from pinned Game.exe
        self.clt_skill_st = read_u32_table(self.pe, 0x00727A90, 70)
        self.clt_skill_do = read_u32_table(self.pe, 0x00727BA8, 130)
        self.clt_miss_do = read_u32_table(self.pe, 0x0072A398, 91)
        self.clt_miss_hit = read_u32_table(self.pe, 0x0072A508, 81)

        # COF bundles (act 0..4)
        self.bundles: dict[int, dict[str, bytes]] = {}
        self.bundle_sizes: dict[int, int] = {}
        for act, fname in ACT_BUNDLES.items():
            p = merged / "data/global" / fname
            data = p.read_bytes()
            self.bundle_sizes[act] = len(data)
            recs, err = cb_mod.records(data)
            assert err is None, f"bundle parse error {fname}: {err}"
            self.bundles[act] = {name.lower(): body for name, body in recs}

        # Loose .cof path index (case-insensitive relative path under merged)
        self.loose_cofs: dict[str, Path] = {}
        for p in cof_mod.cof_files(str(merged)):
            rel = os.path.relpath(p, str(merged)).replace("\\", "/").lower()
            self.loose_cofs[rel] = Path(p)

        # Palettes (.pl2)
        self.pl2_cache: dict[str, bytes] = {}

        # Item shift maps (type 1..8 -> list of 21 256B maps)
        self.item_maps: dict[int, list[bytes]] = {}
        for i, name in enumerate(pal_mod.ITEM_SHIFT_FILES, start=1):
            self.item_maps[i] = pal_mod.item_shift_maps(str(merged), name)

        # Monster randtransforms.dat (30 x 256)
        rt_bytes = (merged / "data/global/monsters/randtransforms.dat").read_bytes()
        self.rand_transforms = [rt_bytes[i * 256:(i + 1) * 256] for i in range(30)]

        # Monster palshift.dat cache by token
        self.palshift_cache: dict[str, list[bytes] | None] = {}

        # Excel tables
        self.monstats = load_tsv(excel / "monstats.txt", skip_expansion=True)
        self.monstats2_rows = load_tsv(excel / "monstats2.txt", skip_expansion=True)
        self.monstats2_by_id = {r["Id"].lower(): r for r in self.monstats2_rows}
        self.superuniques = load_tsv(excel / "superuniques.txt", skip_expansion=True)
        self.overlays = load_tsv(excel / "overlay.txt", skip_expansion=True)
        self.skills = load_tsv(excel / "skills.txt", skip_expansion=True)
        self.missiles = load_tsv(excel / "missiles.txt", skip_expansion=False)
        # Check if missiles has Expansion row
        self.missiles = [r for r in self.missiles if r.get("Missile") != "Expansion"]

        # Overlay cel frame count cache
        self.ov_cel_frames: dict[int, int] = {}
        for i, r in enumerate(self.overlays):
            fn = r.get("Filename", "").strip().replace("\\", "/").lower()
            fpd = 0
            for ext in (".dcc", ".dc6"):
                p = merged / "data/global/overlays" / (fn + ext)
                if p.exists():
                    b = p.read_bytes()
                    fpd = struct.unpack_from("<I", b, 3)[0] if ext == ".dcc" else struct.unpack_from("<I", b, 20)[0]
                    break
            self.ov_cel_frames[i] = fpd

    def get_pl2(self, pal_dir: str) -> bytes:
        k = pal_dir.lower()
        if k not in self.pl2_cache:
            self.pl2_cache[k] = (self.merged / "data/global/palette" / k / "pal.pl2").read_bytes()
        return self.pl2_cache[k]

    def get_mon_palshift(self, cls: int) -> list[bytes] | None:
        if not (0 <= cls < len(self.monstats)):
            return None
        code = self.monstats[cls].get("Code", "").strip().lower()
        if not code:
            return None
        if code not in self.palshift_cache:
            p = self.merged / "data/global/monsters" / code / "cof/palshift.dat"
            if p.exists():
                b = p.read_bytes()
                self.palshift_cache[code] = [b[i * 256:(i + 1) * 256] for i in range(8)]
            else:
                self.palshift_cache[code] = None
        return self.palshift_cache[code]

    def monstats2_for(self, cls: int) -> dict[str, str] | None:
        if not (0 <= cls < len(self.monstats)):
            return None
        ex = self.monstats[cls].get("MonStatsEx", "").strip().lower()
        return self.monstats2_by_id.get(ex)


def model_pl2_hashes(pl2_bytes: bytes, *, set_peflags5: bool = True) -> dict[str, str]:
    out: dict[str, str] = {}
    for name, off, sz in PL2_FILE_SLICES:
        chunk = pl2_bytes[off:off + sz]
        if name == "base_palette" and set_peflags5:
            ba = bytearray(chunk)
            for i in range(3, 1024, 4):
                ba[i] = 5  # PALETTEENTRY.peFlags = PC_RESERVED | PC_NOCOLLAPSE (0x004FB350)
            chunk = bytes(ba)
        out[name] = sha24(chunk)
    # Text colors & text shifts at 0x6B600: loading has 12 records, others 13
    n_txt = (len(pl2_bytes) - 0x6B600) // 259
    tcol_off = 0x6B600
    tcol_len = n_txt * 3
    tshf_off = 0x6B600 + tcol_len
    if n_txt == 13:
        out["text_colors"] = sha24(pl2_bytes[tcol_off:tcol_off + 39])
        out["text_shifts"] = sha24(pl2_bytes[tshf_off:tshf_off + 13 * 256])
    return out


def model_mcrp(gd: GameData, ev: dict, diff: int = 0, *, no_clamp_30: bool = False) -> tuple[int, int]:
    """Independent model of ClientMonCreate palshift selection (0x004665B7..0x004666AD).
    Returns (expected_pre_idx, expected_post_idx).
    """
    cls = ev["u"]["c"]
    ms = gd.monstats[cls]
    tl = to_int(ms.get("TransLvl"), 0)
    idx = (tl + 2) if (0 <= tl < 8) else 2

    ms2 = gd.monstats2_for(cls)
    no_ushift = to_int(ms2.get("noUniqueShift"), 0) if ms2 else 0
    mflags = ev["mflags"]
    if (mflags & 0x08) and not no_ushift:
        ns = ev["name_seed"] & 0xFFFF
        lo, _ = cee.lcg_step((ns + cls) & 0xFFFFFFFF, 666)
        idx = (lo % 30) + 9

    if ms2:
        col = ("Utrans", "Utrans(N)", "Utrans(H)")[diff]
        ut = to_int(ms2.get(col), 0)
        if ut != 0:
            if ut == 255:
                # Pet alliance 0/1; pass through observed pre_idx if pet
                idx = ev["pre_idx"]
            else:
                idx = ut

    if mflags & 0x02:
        suid = ev["suid"]
        if 0 <= suid < len(gd.superuniques):
            col = ("Utrans", "Utrans(N)", "Utrans(H)")[diff]
            sut = to_int(gd.superuniques[suid].get(col), 0)
            if sut != 0:
                idx = sut

    pre = idx
    post = idx if no_clamp_30 else (2 if idx >= 30 else idx)
    return pre, post


def model_ov_height(gd: GameData, utype: int, ucls: int, ov_rec: dict[str, str]) -> int:
    if utype == 0:
        hidx = 1
    elif utype == 1:
        ms2 = gd.monstats2_for(ucls)
        oh = to_int(ms2.get("OverlayHeight"), 0) if ms2 else 0
        hidx = oh - 1
    else:
        hidx = 0
    if hidx == -1:
        return 0x4B
    col = ("Height1", "Height2", "Height3", "Height4")[hidx]
    return to_int(ov_rec.get(col), 0)


def model_rot_next(before: list[list[int]], cur_state: int, *, reverse: bool = False) -> int | None:
    states = sorted({row[1] for row in before})
    if not states:
        return None
    if reverse:
        lower = [s for s in states if s < cur_state]
        return lower[-1] if lower else states[-1]
    higher = [s for s in states if s > cur_state]
    return higher[0] if higher else states[0]


def check_logs(log_paths: list[Path], gd: GameData) -> int:
    events: list[tuple[str, str, dict]] = []
    logerrs = 0
    for lp in log_paths:
        with open(lp, encoding="latin-1") as f:
            for ln in f:
                if ln.startswith("LOGERR"):
                    logerrs += 1
                    continue
                sp = ln.find(" ")
                if sp <= 0:
                    continue
                tag = ln[:sp]
                if not tag.isupper():
                    continue
                if tag in ("PLR", "MON", "RL", "CB", "RRESEED", "WRP", "GPTR", "PILOT"):
                    continue
                try:
                    d = json.loads(ln[sp + 1:])
                except json.JSONDecodeError:
                    continue
                events.append((lp.name, tag, d))

    counts = collections.Counter()
    mismatches = collections.Counter()
    details: list[str] = []

    def rec_check(fam: str, ok: bool, msg: str = ""):
        counts[fam] += 1
        if not ok:
            mismatches[fam] += 1
            if len(details) < 40:
                details.append(f"MISMATCH [{fam}] {msg}")

    # Collect per-family stats for summary & negative controls
    dirr_evs = []
    dirs_evs = []
    cord_evs = []
    cofl_stats = collections.Counter()
    cdraw_stats = collections.Counter()
    ishf_evs = []
    ispk_evs = []
    isfc_evs = []
    mrnd_evs = []
    mcrp_evs = []
    mpsg_evs = []
    ovcf_evs = []
    ovcr_evs = []
    ovrot_evs = []
    cuhi_evs = []
    cmfl_evs = []
    ch19_evs = []
    ch14_evs = []
    ch01_evs = []
    pl2_evs = []
    pl2_names = set()
    acts_seen = set()
    local_missile_guids: dict[str, set[int]] = collections.defaultdict(set)
    curm_local_ok = 0
    curm_local_bad = 0
    last_ovtk: dict[tuple[str, int, int], dict] = {}
    clt_skill_st_seen = set()
    clt_skill_do_seen = set()
    clt_miss_do_seen = set()
    clt_miss_hit_seen = set()

    for fname, tag, d in events:
        if tag == "COFB":
            act = d["act"]
            acts_seen.add(act)
            exp_name = ACT_BUNDLES.get(act, "")
            ok = (
                d["path"].lower().endswith("\\" + exp_name)
                and d["client_loaded"] == 1
                and d["client_size"] == gd.bundle_sizes[act]
                and d["char_loaded"] == 0
                and d["char_buf"] == 0
                and d["char_size"] == 0
            )
            rec_check("cof_bundle", ok, f"{fname} act={act} got={d}")

        elif tag == "COFL":
            utype = d["u"]["t"]
            cache = d["cache"]
            act = d["act"]
            stem = d["stem"].lower()
            src = d["src"]
            flags = d["flags"]
            # Cache routing: player -> char, others -> client
            if utype == 0:
                ok_cache = (cache == "char") and ((flags & 1) == 1)
                cofl_stats[("player", src)] += 1
            else:
                ok_cache = (cache == "client")
                in_bundle = (act in gd.bundles) and (stem in gd.bundles[act])
                if in_bundle:
                    ok_cache = ok_cache and (src == "hit") and ((flags & 1) == 0)
                    cofl_stats[(f"act{act+1}_bundle_hit", src)] += 1
                else:
                    ok_cache = ok_cache and ((flags & 1) == 1)
                    cofl_stats[(f"act{act+1}_loose_fallback", src)] += 1
            # Verify COF header [L, F, D] against tools/cof.py parse()
            cof_bytes = None
            if utype != 0 and act in gd.bundles and stem in gd.bundles[act]:
                cof_bytes = gd.bundles[act][stem]
            else:
                rel = d["path"].replace("\\", "/").lower()
                lp = gd.loose_cofs.get(rel)
                if lp is not None:
                    cof_bytes = lp.read_bytes()
            ok_hdr = True
            if cof_bytes is not None:
                parsed = cof_mod.parse(cof_bytes)
                ok_hdr = (d["hdr"] == [parsed["layers_n"], parsed["frames_per_dir"], parsed["directions"]])
            rec_check("cof_load", ok_cache and ok_hdr, f"{fname} act={act} u={d['u']} cache={cache} src={src} flags={flags} stem={stem}")

        elif tag == "DIRR":
            dirr_evs.append(d)
            kind, exp = cpe.model_dir_remap(d["facing"], d["ndirs"])
            rec_check("dir_remap", kind == "ret" and d["ret"] == exp, f"facing={d['facing']} nd={d['ndirs']} got={d['ret']} exp={exp}")

        elif tag == "DIRS":
            dirs_evs.append(d)
            kind, exp = cpe.model_dir_snap(d["idx"], d["from"], d["to"], d["flag"])
            rec_check("dir_snap", kind == "ret" and d["ret"] == exp, f"{d} exp={exp}")

        elif tag == "CORD":
            cord_evs.append(d)
            exp = cpe.model_cof_order_ptr(d["cof"], d["L"], d["F"], d["dir"], d["frame"])
            rec_check("cof_order", d["ret"] == exp, f"{d} exp={exp}")

        elif tag == "CDRAW":
            ok = True
            # Pre-overlays must all have PreDraw == 1; post-overlays must all have PreDraw == 0
            for oid in d["pre_ov"]:
                if not (0 <= oid < len(gd.overlays) and to_int(gd.overlays[oid].get("PreDraw")) == 1):
                    ok = False
                cdraw_stats["pre_ov"] += 1
            for oid in d["post_ov"]:
                if not (0 <= oid < len(gd.overlays) and to_int(gd.overlays[oid].get("PreDraw")) == 0):
                    ok = False
                cdraw_stats["post_ov"] += 1
            if d["pre_ov"] and d["layers"]:
                cdraw_stats["pre_before_layers"] += 1
            if d["post_ov"] and d["layers"]:
                cdraw_stats["post_after_layers"] += 1
            # Drawn layers must be a back-to-front subsequence of COF order
            order = d.get("order") or []
            drawn_comps = [lay[0] for lay in d["layers"]]
            it = iter(order)
            if drawn_comps and not all(c in it for c in drawn_comps):
                ok = False
            # Track player weapon classes and ethereal draw modes observed
            if d["u"]["t"] == 0:
                for comp, part, wc, dm, sh in d["layers"]:
                    cdraw_stats[f"plr_wc:{wc.strip()}"] += 1
                    if comp in (5, 6) and dm == 1:
                        cdraw_stats["eth_weapon_dm1"] += 1
                    if comp == 7 and dm == 2:
                        cdraw_stats["eth_shield_dm2"] += 1
            rec_check("composite_draw", ok, f"{fname} u={d['u']} order={order} drawn={drawn_comps} pre={d['pre_ov']} post={d['post_ov']}")

        elif tag == "PL2A":
            # Extract palette folder from e.g. DATA\GLOBAL\palette\act1\pal.dat
            parts = d["name"].replace("\\", "/").lower().split("/")
            pal_dir = parts[-2] if len(parts) >= 2 else ""
            pl2_names.add(pal_dir)
            pl2_evs.append((pal_dir, d))
            exp_h = model_pl2_hashes(gd.get_pl2(pal_dir))
            ok_h = all(d["hashes"].get(k) == v for k, v in exp_h.items())
            rec_check("pl2_load", ok_h, f"{fname} pal={pal_dir} ok_h={ok_h}")

        elif tag == "ISHF":
            ishf_evs.append(d)
            exp_ptr = cpe.model_item_get_shift_map(d["tt"], d["col"])
            ok = (d["ptr"] == exp_ptr)
            if ok and exp_ptr != 0:
                exp_sha = sha24(gd.item_maps[d["tt"]][d["col"]])
                ok = (d["map_sha"] == exp_sha)
            rec_check("item_get_shift", ok, f"{d} exp_ptr={exp_ptr}")

        elif tag == "ISFC":
            isfc_evs.append(d)
            exp_ptr = cpe.model_item_shift_map_from_code(d["code"])
            ok = (d["ptr"] == exp_ptr)
            if ok and exp_ptr != 0:
                col = d["code"] & 0x1F
                s_code = d["code"] - 0x100000000 if (d["code"] & 0x80000000) else d["code"]
                tt = s_code >> 5
                tt = 8 if tt == 0 else tt
                exp_sha = sha24(gd.item_maps[tt][col])
                ok = (d["map_sha"] == exp_sha)
            rec_check("item_from_code", ok, f"{d} exp_ptr={exp_ptr}")

        elif tag == "ISPK":
            ispk_evs.append(d)
            exp = cpe.model_item_pack_shift_code(d["tt"], d["col"])
            rec_check("item_pack_code", d["ret"] == exp, f"{d} exp={exp}")

        elif tag == "MRND":
            mrnd_evs.append(d)
            cls = d["u"]["c"]
            ns = d["name_seed"] & 0xFFFF
            lo, hi = cee.lcg_step((ns + cls) & 0xFFFFFFFF, 666)
            exp_ret = (lo % 30) + 9
            ok = (d["ret"] == exp_ret and d["seed1"] == [lo, hi])
            rec_check("mon_rand_pick", ok, f"{d} exp_ret={exp_ret} exp_seed={[lo, hi]}")

        elif tag == "MCRP":
            mcrp_evs.append(d)
            exp_pre, exp_post = model_mcrp(gd, d, diff=0)
            ok = (d["pre_idx"] == exp_pre and d["post_idx"] == exp_post)
            rec_check("mon_create_pal", ok, f"{fname} cls={d['u']['c']} mf={d['mflags']} su={d['suid']} ns={d['name_seed']} got=({d['pre_idx']},{d['post_idx']}) exp=({exp_pre},{exp_post})")

        elif tag == "MPSG":
            mpsg_evs.append(d)
            cls = d["u"]["c"]
            aidx = d["active_idx"]
            ps = gd.get_mon_palshift(cls)
            if ps is None:
                ok = (d["ptr"] == 0)
            elif aidx in (0, 1):
                if cls in (363, 364):
                    ok = (not d["is_rand"]) and (d["map_sha"] == sha24(ps[aidx]))
                else:
                    ok = (d["ptr"] == 0)
            elif 2 <= aidx <= 7:
                ok = (not d["is_rand"]) and (d["map_sha"] == sha24(ps[aidx]))
            elif 8 <= aidx <= 37:
                ok = d["is_rand"] and (d["rand_off"] == (aidx - 8) * 256) and (d["map_sha"] == sha24(gd.rand_transforms[aidx - 8]))
            else:
                ok = False
            rec_check("mon_palshift_get", ok, f"{fname} cls={cls} aidx={aidx} ptr={d['ptr']} rand={d['is_rand']} off={d['rand_off']}")

        elif tag == "OVCF":
            ovcf_evs.append(d)
            oid = d["ov_id"]
            exp = gd.ov_cel_frames.get(oid, 0) << 8
            if exp == 0:
                exp = 1
            rec_check("ov_cel_frames", d["ret"] == exp, f"ov_id={oid} got={d['ret']} exp={exp}")

        elif tag == "OVCR":
            ovcr_evs.append(d)
            oid = d["ov_id"]
            ov_rec = gd.overlays[oid]
            nd = d["node"]
            ok = (nd is not None)
            if ok:
                exp_max = (gd.ov_cel_frames[oid] << 8) or 1
                exp_rate = to_int(ov_rec.get("AnimRate")) << 4
                exp_x = to_int(ov_rec.get("Xoffset"))
                exp_y = to_int(ov_rec.get("Yoffset")) + model_ov_height(gd, d["u"]["t"], d["u"]["c"], ov_rec)
                exp_pre = to_int(ov_rec.get("PreDraw"))
                exp_wait = to_int(ov_rec.get("LoopWaitTime"))
                ok = (
                    nd["mode"] == d["mode"]
                    and nd["ov_id"] == oid
                    and nd["maxFrameFp"] == exp_max
                    and nd["xOff"] == exp_x
                    and nd["yOff"] == exp_y
                    and nd["preDraw"] == exp_pre
                    and nd["loopWaitMs"] == exp_wait
                )
                if d["rj"] == 0:
                    ok = ok and (nd["animRate"] == exp_rate)
                # Light check
                rad = to_int(ov_rec.get("Radius"))
                irad = to_int(ov_rec.get("InitRadius"))
                if rad != 0 and irad >= 1:
                    exp_cur = max(1, min(18, irad)) * 8
                    exp_tgt = max(1, min(18, rad)) * 8
                    exp_rgb = [to_int(ov_rec.get("Red")), to_int(ov_rec.get("Green")), to_int(ov_rec.get("Blue"))]
                    lt = nd["light"]
                    ok = ok and (lt is not None) and (lt["curR"] == exp_cur) and (lt["tgtR"] == exp_tgt) and (lt["rgb"] == exp_rgb)
                else:
                    ok = ok and (nd["light"] is None)
                # Mode 6 + startJitter RNG check on localPlr+0x20
                if d["mode"] == 6 and d["plr_seed0"] and d["plr_seed1"]:
                    lo, hi = d["plr_seed0"]
                    f0, lo, hi = cee.rng_range_b(lo, hi, exp_max)
                    if d["sj"]:
                        f0, lo, hi = cee.rng_range_b(lo, hi, d["sj"] << 8)
                    if d["rj"]:
                        _, lo, hi = cee.rng_range_b(lo, hi, d["rj"] << 4)
                    ok = ok and (nd["frameFp"] == f0) and (d["plr_seed1"] == [lo, hi])
            rec_check("ov_create", ok, f"{fname} ov={oid} mode={d['mode']} nd={nd}")

        elif tag == "OVTK":
            key = (fname, d["va"], d["ov_id"])
            prev = last_ovtk.get(key)
            if prev is not None and d["seq"] - prev["seq"] < 400:
                m = d["mode"]
                # Check frame advance consistency on consecutive ticks (wrap-aware modulo maxFrameFp)
                if m in (2, 3, 4, 8, 9) and prev["animRate"] > 0 and prev["maxFrameFp"] > 0:
                    df = (d["frameFp"] - prev["frameFp"]) % prev["maxFrameFp"]
                    ok = (df == prev["animRate"]) or (df % prev["animRate"] == 0)
                    rec_check("ov_tick", ok, f"{fname} ov={d['ov_id']} mode={m} f0={prev['frameFp']} f1={d['frameFp']} max={prev['maxFrameFp']} rate={prev['animRate']}")
                elif m == 6:
                    # Breakpoint at 0x00470C96 runs before mode-6 wait check updates p1 for the current tick
                    ok = (d["p1"] in (0, 1))
                    prev_dt = (prev["tickMs"] - prev["waitStartMs"]) & 0xFFFFFFFF
                    if prev["p1"] == 0 and prev_dt < prev["loopWaitMs"]:
                        ok = ok and (d["p1"] == 0) and (d["frameFp"] == prev["frameFp"])
                    elif prev["p1"] == 0 and prev_dt >= prev["loopWaitMs"]:
                        nxt_f = prev["frameFp"] + prev["animRate"]
                        if nxt_f >= prev["maxFrameFp"]:
                            # Wait expired and frameFp wrapped on the same tick: resets p1=0 and waitStartMs=prev.tickMs
                            ok = ok and (d["p1"] == 0) and (d["frameFp"] == nxt_f - prev["maxFrameFp"]) and (d["waitStartMs"] == prev["tickMs"])
                        else:
                            ok = ok and (d["p1"] == 1) and (d["frameFp"] == nxt_f)
                    rec_check("ov_tick", ok, f"{fname} mode6 ov={d['ov_id']} prev={prev} cur={d}")
            last_ovtk[key] = d

        elif tag == "OVROT":
            ovrot_evs.append(d)
            exp_next = model_rot_next(d["before"], d["cur_state"])
            showing_after = sorted({row[1] for row in d["after"] if row[2] != 0})
            ok = (exp_next is not None) and (showing_after == [exp_next])
            rec_check("ov_rotate", ok, f"{fname} cur={d['cur_state']} before={d['before']} after={d['after']} exp={exp_next}")

        elif tag == "OVDR":
            oid = d["ov_id"]
            ov_rec = gd.overlays[oid]
            exp_pre = 1 if d["pre_arg"] != 0 else 0
            exp_trans = to_int(ov_rec.get("Trans"))
            ok = (d["node_pre"] == exp_pre) and (d["trans"] == exp_trans) and (d["shift"] == 0)
            rec_check("ov_draw", ok, f"{fname} ov={oid} d={d} exp_pre={exp_pre} exp_trans={exp_trans}")

        elif tag == "CST":
            sk = d["skill_id"]
            exp_stf = to_int(gd.skills[sk].get("cltstfunc"))
            exp_fn = gd.clt_skill_st[exp_stf] if 0 <= exp_stf < 70 else 0
            ok = (d["pGame"] == 0) and (d["cltstfunc"] == exp_stf) and (d["fn"] == exp_fn)
            clt_skill_st_seen.add((sk, exp_stf))
            rec_check("clt_skill_st", ok, f"{fname} {d} exp_stf={exp_stf} exp_fn=0x{exp_fn:08X}")

        elif tag == "CSDO":
            sk = d["skill_id"]
            exp_do = to_int(gd.skills[sk].get("cltdofunc"))
            exp_ic = to_int(gd.skills[sk].get("ItemCltEffect"))
            eff = exp_ic if (d["is_item"] != 0 and exp_ic > 1) else exp_do
            exp_fn = gd.clt_skill_do[eff] if 0 <= eff < 130 else 0
            ok = (d["pGame"] == 0) and (d["cltdofunc"] == exp_do) and (d["item_clt"] == exp_ic) and (d["fn"] == exp_fn)
            clt_skill_do_seen.add((sk, eff))
            rec_check("clt_skill_do", ok, f"{fname} {d} exp_eff={eff} exp_fn=0x{exp_fn:08X}")

        elif tag == "CSAT":
            idx = d["cltact"]
            exp_fn = gd.clt_skill_do[idx] if 0 <= idx < 130 else 0
            ok = (d["pGame"] == 0) and (d["fn"] == exp_fn)
            rec_check("clt_state_act", ok, f"{fname} {d} exp_fn=0x{exp_fn:08X}")

        elif tag == "CUCL":
            nxt = (d["seq0"] + 1) & 0xFFFFFFFF
            if nxt == 0xFFFFFFFF:
                nxt = 0
            ok = (d["seq1"] == nxt) and ((d["flags"] & 0x600000) == 0x600000)
            if d["utype"] == 3:
                local_missile_guids[fname].add(d["seq1"])
            rec_check("unit_create_local", ok, f"{fname} {d} exp_seq1={nxt}")

        elif tag == "CUHI":
            cuhi_evs.append(d)
            ut = d["u"]["t"]
            guid = d["u"]["id"]
            b21 = d["bit21"]
            exp_tbl = (G_CLIENT_LOCAL_HASH if b21 else G_CLIENT_SERVER_HASH) + ut * 0x200
            exp_bkt = guid & 0x7F
            # Verify descending GUID insertion into before -> after (up to first 8)
            exp_chain = list(d["before"])
            pos = 0
            while pos < len(exp_chain) and exp_chain[pos] > guid:
                pos += 1
            exp_chain.insert(pos, guid)
            exp_chain = exp_chain[:8]
            ok = (d["pGame"] == 0) and (d["tbl_row"] == exp_tbl) and (d["bkt"] == exp_bkt) and (d["after"] == exp_chain)
            rec_check("unit_hash_insert", ok, f"{fname} {d} exp_tbl=0x{exp_tbl:08X} exp_after={exp_chain}")

        elif tag == "CURM":
            if d["utype"] == 3 and d["guid"] in local_missile_guids[fname]:
                if d["kind"] == "local":
                    curm_local_ok += 1
                else:
                    curm_local_bad += 1
                rec_check("unit_remove_local", d["kind"] == "local", f"{fname} local missile removed via {d['kind']}")

        elif tag == "CMDO":
            cls = d["u"]["c"]
            exp_do = to_int(gd.missiles[cls].get("pCltDoFunc"))
            exp_fn = gd.clt_miss_do[exp_do] if 0 < exp_do < 91 else 0
            ok = (d["pGame"] == 0) and ((d["flags"] & 0x200000) != 0) and (d["cltdo"] == exp_do) and (d["fn"] == exp_fn)
            clt_miss_do_seen.add((cls, exp_do))
            rec_check("clt_missile_do", ok, f"{fname} {d} exp_do={exp_do} exp_fn=0x{exp_fn:08X}")

        elif tag == "CMFL":
            cmfl_evs.append(d)
            lo, hi = d["seed0"]
            r, lo, hi = cee.rng_range_b(lo, hi, d["tbl_F"])
            exp_r = d["tbl_L"] + r
            ok = ((d["frameFp"] & 0x300) == 0) and (d["curR"] >= d["tbl_L"]) and (d["newR"] == exp_r) and (d["seed1"] == [lo, hi])
            rec_check("clt_missile_flicker", ok, f"{fname} {d} exp_r={exp_r} exp_seed={[lo, hi]}")

        elif tag == "CMHT":
            cls = d["u"]["c"]
            exp_ht = to_int(gd.missiles[cls].get("pCltHitFunc"))
            exp_fn = gd.clt_miss_hit[exp_ht] if 0 < exp_ht < 81 else 0
            ok = (d["pGame"] == 0) and (d["clthit"] == exp_ht) and (d["fn"] == exp_fn)
            clt_miss_hit_seen.add((cls, exp_ht))
            rec_check("clt_missile_hit", ok, f"{fname} {d} exp_ht={exp_ht} exp_fn=0x{exp_fn:08X}")

        elif tag == "CH19":
            ch19_evs.append(d)
            cls = d["u"]["c"]
            mrec = gd.missiles[cls]
            # CltHitSubMissile1/2 are missile names in missiles.txt -> resolve to row indices
            sub1 = next((i for i, r in enumerate(gd.missiles) if r["Missile"] == mrec["CltHitSubMissile1"]), -1)
            sub2 = next((i for i, r in enumerate(gd.missiles) if r["Missile"] == mrec["CltHitSubMissile2"]), -1)
            lo, hi = d["seed0"]
            if sub2 > sub1 >= 0:
                r, lo, hi = cee.rng_range_b(lo, hi, sub2 - sub1 + 1)
                exp_pick = sub1 + r
            else:
                exp_pick = sub1
            ok = (d["pGame"] == 0) and (d["picked"] == exp_pick) and (d["seed1"] == [lo, hi])
            rec_check("clt_hit19_blizz", ok, f"{fname} cls={cls} sub=({sub1},{sub2}) got={d['picked']} exp={exp_pick} s1={d['seed1']} exp_s={[lo, hi]}")

        elif tag == "CH14":
            ch14_evs.append(d)
            lo1, hi1 = cee.lcg_step(d["seed0"][0], d["seed0"][1])
            lo2, hi2 = cee.lcg_step(lo1, hi1)
            exp_pat = lo1 % 3
            exp_rot = lo2 & 7
            ok = (d["pGame"] == 0) and (d["pat"] == exp_pat) and (d["rot"] == exp_rot) and (d["seed1"] == [lo2, hi2])
            rec_check("clt_hit14_freez", ok, f"{fname} {d} exp=({exp_pat},{exp_rot},{[lo2, hi2]})")

        elif tag == "CH01":
            ch01_evs.append(d)
            ok = (d["pGame"] == 0) and (d["tbl_sub1"] >= 0) and (d["pushed_sub"] == 0x109)
            rec_check("clt_hit01_expl", ok, f"{fname} {d}")

    # =========================================================================
    # Single-branch negative controls (review rule 10)
    # =========================================================================
    neg_results: list[tuple[str, int]] = []

    # 1. dir_no_round: truncate instead of +32//D rounding
    n = sum(1 for d in dirr_evs if ((d["facing"] * d["ndirs"]) // 64) % d["ndirs"] != d["ret"])
    neg_results.append(("dir_no_round", n))

    # 2. cof_frame_major: (frame * D + dir) instead of (dir * F + frame)
    n = sum(1 for d in cord_evs if ((d["cof"] + 0x1C + 9 * d["L"] + d["F"] + (d["frame"] * d["D"] + d["dir"]) * d["L"]) & 0xFFFFFFFF) != d["ret"])
    neg_results.append(("cof_frame_major", n))

    # 3. mon_plus_8: (lo % 30) + 8 instead of + 9
    n = sum(1 for d in mrnd_evs if (cee.lcg_step(((d["name_seed"] & 0xFFFF) + d["u"]["c"]) & 0xFFFFFFFF, 666)[0] % 30) + 8 != d["ret"])
    neg_results.append(("mon_plus_8", n))

    # 4. no_clamp_30: omit ClientMonCreate's idx >= 30 -> 2 clamp
    n = sum(1 for d in mcrp_evs if model_mcrp(gd, d, diff=0, no_clamp_30=True)[1] != d["post_idx"])
    neg_results.append(("no_clamp_30", n))

    # 5. use_tbl_frames: Overlay.Frames << 8 instead of celFrames << 8
    n = sum(1 for d in ovcf_evs if (to_int(gd.overlays[d["ov_id"]].get("Frames")) << 8) != d["ret"])
    neg_results.append(("use_tbl_frames", n))

    # 6. ignore_bit21: always route ClientUnitHashInsert to server hash 0x007A5E70
    n = sum(1 for d in cuhi_evs if (G_CLIENT_SERVER_HASH + d["u"]["t"] * 0x200) != d["tbl_row"])
    neg_results.append(("ignore_bit21", n))

    # 7. blizz_excl_upper: sub2 - sub1 instead of sub2 - sub1 + 1
    n = 0
    for d in ch19_evs:
        mrec = gd.missiles[d["u"]["c"]]
        sub1 = next((i for i, r in enumerate(gd.missiles) if r["Missile"] == mrec["CltHitSubMissile1"]), -1)
        sub2 = next((i for i, r in enumerate(gd.missiles) if r["Missile"] == mrec["CltHitSubMissile2"]), -1)
        if sub2 > sub1 >= 0:
            r, _, _ = cee.rng_range_b(d["seed0"][0], d["seed0"][1], sub2 - sub1)
            if sub1 + r != d["picked"]:
                n += 1
    neg_results.append(("blizz_excl_upper", n))

    # 8. freez_1_step: 1 LCG step instead of 2 in CltMissHit14FreezingArrow
    n = 0
    for d in ch14_evs:
        lo1, hi1 = cee.lcg_step(d["seed0"][0], d["seed0"][1])
        if (lo1 & 7) != d["rot"] or [lo1, hi1] != d["seed1"]:
            n += 1
    neg_results.append(("freez_1_step", n))

    # 9. ov_rot_reverse: reverse rotation order in OverlayRotateState
    if ovrot_evs:
        n = sum(1 for d in ovrot_evs if [model_rot_next(d["before"], d["cur_state"], reverse=True)] != sorted({row[1] for row in d["after"] if row[2] != 0}))
        neg_results.append(("ov_rot_reverse", n))

    # 10. rand_off_by_1: (idx - 9) * 256 in MonPalShiftGet
    rand_mpsg = [d for d in mpsg_evs if d["is_rand"]]
    if rand_mpsg:
        n = sum(1 for d in rand_mpsg if (d["active_idx"] - 9) * 256 != d["rand_off"])
        neg_results.append(("rand_off_by_1", n))

    # 11. item_wrong_col: col + 1 map hash in ITEMGFX_GetShiftMap
    n = sum(1 for d in ishf_evs if d["ptr"] != 0 and d["col"] + 1 < 21 and sha24(gd.item_maps[d["tt"]][d["col"] + 1]) != d["map_sha"])
    neg_results.append(("item_wrong_col", n))

    # 12. pl2_no_peflags5: omit Win32 PALETTEENTRY peFlags=5 write on base_palette
    n = sum(1 for pal_dir, d in pl2_evs if model_pl2_hashes(gd.get_pl2(pal_dir), set_peflags5=False)["base_palette"] != d["hashes"]["base_palette"])
    neg_results.append(("pl2_no_peflags5", n))

    # Print structured report
    total = sum(counts.values())
    total_bad = sum(mismatches.values())
    neg_pass = sum(1 for _, k in neg_results if k > 0)
    print(f"CHECK client_visuals logs={len(log_paths)} total={total} ok={total - total_bad} mismatches={total_bad} logerrs={logerrs} controls={neg_pass}/{len(neg_results)}")
    print("Per-family checks:")
    for fam in sorted(counts):
        print(f"  {fam:22s}: {counts[fam]:6d} checked, {mismatches[fam]:4d} mismatches")
    print("Coverage highlights:")
    print(f"  acts_cof_bundles : {sorted(acts_seen)}")
    print(f"  pl2_palettes     : {sorted(pl2_names)}")
    print(f"  cofl_breakdown   : {dict(sorted(cofl_stats.items()))}")
    print(f"  cdraw_highlights : {dict(sorted(cdraw_stats.items()))}")
    clamped = [d for d in mcrp_evs if d["pre_idx"] >= 30]
    su_clamped = [d for d in clamped if d["mflags"] & 0x02]
    boss_clamped = [d for d in clamped if (d["mflags"] & 0x08) and not (d["mflags"] & 0x02)]
    print(f"  mcrp_clamp_ge30  : total={len(clamped)} (boss={len(boss_clamped)}, superunique={len(su_clamped)})")
    print(f"  mpsg_breakdown   : total={len(mpsg_evs)} palshift={sum(1 for d in mpsg_evs if d['ptr'] and not d['is_rand'])} rand={len(rand_mpsg)} null={sum(1 for d in mpsg_evs if not d['ptr'])}")
    print(f"  ovcf_separating  : {sum(1 for d in ovcf_evs if (to_int(gd.overlays[d['ov_id']].get('Frames')) << 8) != d['ret'])}/{len(ovcf_evs)} (ov_ids={sorted({d['ov_id'] for d in ovcf_evs if (to_int(gd.overlays[d['ov_id']].get('Frames')) << 8) != d['ret']})})")
    print(f"  cuhi_partition   : local(bit21=1)={sum(1 for d in cuhi_evs if d['bit21']==1)} server(bit21=0)={sum(1 for d in cuhi_evs if d['bit21']==0)}")
    print(f"  curm_local_miss  : ok={curm_local_ok} bad={curm_local_bad}")
    print(f"  clt_funcs_seen   : st={sorted(clt_skill_st_seen)} do={sorted(clt_skill_do_seen)} mdo={len({x[1] for x in clt_miss_do_seen})} mhit={len({x[1] for x in clt_miss_hit_seen})}")
    print("Negative controls (must fail >= 1 case each):")
    for name, fails in neg_results:
        print(f"  {name:22s}: fails={fails:5d} [{'PASS' if fails > 0 else 'FAIL'}]")
    if details:
        print("First mismatches:")
        for line in details:
            print(" ", line)
    return 0 if (total_bad == 0 and logerrs == 0 and neg_pass == len(neg_results)) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--merged", type=Path, default=ROOT / "workspace/merged")
    ap.add_argument("--exe", type=Path, default=ROOT / "workspace/install/app/game.exe")
    ap.add_argument("logs", nargs="+", type=Path)
    args = ap.parse_args()
    gd = GameData(args.merged, args.exe)
    sys.exit(check_logs(args.logs, gd))


if __name__ == "__main__":
    main()
