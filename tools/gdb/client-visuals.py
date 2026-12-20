# Read-only gdb Python logger for Plan 0078 Phase 3 (Client visuals corroboration).
# Never writes game memory or registers (ADR-0003).
# Emits one JSON line per event: "TAG {json}".
# Addresses refer to pinned Game.exe (image base 0x00400000).
#
# Event tags:
#   CVRDY   logger armed (rev, local_blood_flag)
#   COFB    CofBundleLoadAct (0x0046F310/4B/54): act, bundle path, g_ClientCofCache & g_CharCofCache stats
#   COFL    UnitCofLoad (0x0046E878/88): unit, cache (char|client), path, src (hit|loose), flags, size, stem, cof_hdr
#   DIRR    DirRemap (0x00600ECB): facing, ndirs, ret (sampled per act)
#   DIRS    DirSnap (0x00600CB0 -> rets): idx, from, to, flag, ret (sampled)
#   CORD    CofOrderPtr (0x004DB110 -> 0x004DB13C): cof, L, F, D, dir, frame, ret, order (sampled per act)
#   CDRAW   CompositeUnitDraw (0x00470EC0..0x0047143A): unit, cof_hdr, dir, frame, order, pre_ov, layers, post_ov
#   PL2A    PALETTE_LoadAct (0x004FB1E0 -> 0x004FB43A): act, sub-table SHA-256s in Game.exe RAM, g_pPl2Tables ptrs
#   ISHF    ITEMGFX_GetShiftMap (0x00600C20 -> rets): tt, col, ptr, map_sha (sampled)
#   ISFC    ITEMGFX_ShiftMapFromCode (0x005038D0 -> rets): code, ptr, map_sha (sampled, char-select UI)
#   ISPK    ITEMGFX_PackShiftCode (0x0062A250 -> rets): tt, col, ret
#   MRND    MonRandTransformPick (0x004665EC -> 0x004665F1): unit, name_seed, seed0, ret, seed1
#   MCRP    ClientMonCreate palshift (0x004666A3 -> 0x004666AD): unit, mflags, suid, name_seed, diff, pre_idx, post_idx
#   MPSG    MonPalShiftGet (0x00477530 -> rets): unit, active_idx, local_blood, ptr, is_rand, map_sha
#   PL2H    Pl2HueShiftGet (0x004FB0C0 -> 0x004FB0CA): idx, ptr, map_sha
#   OVCR    OverlayCreate (0x00470390 -> 0x004705EB): unit, args, plr_seed0, node fields, light, plr_seed1
#   OVCF    OverlayCelFrames (0x004DBE20 -> rets): ov_id, ret
#   OVTK    OverlayTick active node (0x00470C96): unit, node, mode, ov_id, frameFp, maxFrameFp, animRate, p1, st, show, ms
#   OVROT   OverlayRotateState (0x0046DF40 -> 0x0046E030): cur_state, before, after
#   OVDR    UnitOverlayDraw cel call (0x0046E539): unit, preDraw_arg, ov_id, node_preDraw, frame, trans, shift_va
#   CST     CltSkillStart dispatch (0x004C646B): unit, skill_id, cltstfunc, fn_ptr
#   CSDO    CltSkillDo (0x004C6680 / 0x004C67DC): caster (incl. pGame), skill_id, lvl, is_item, cltdofunc, item_clt, fn_ptr
#   CSAT    CltStateCltDoTick dispatch (0x004C73D3): unit, state_id, cltact, skill_id, lvl, fn_ptr
#   CUCL    ClientUnitCreateLocal (0x00466730 -> 0x004667C9): seq0, utype, cls, seq1, unit, flags
#   CUHI    ClientUnitHashInsert (0x00463B3B -> 0x00463B6F/7D): unit, utype, cls, guid, flags, bit21, tbl_va, bkt, before, after
#   CURM    ClientUnitRemoveLocal (0x00465F00) / Server (0x00465EE0): kind, utype, guid
#   CMDO    CltMissileDo dispatch (0x004D2D5D): missile, cls, guid, flags, pGame, cltdo, fn_ptr
#   CMFL    ClientMissileFlicker (0x004CD20F -> 0x004CD22D): missile, cls, guid, frameFp, curR, tbl_L, tbl_F, seed0, newR, seed1
#   CMHT    CltMissileHit dispatch (0x004D2F2A): missile, cls, guid, flags, pGame, target, clthit, fn_ptr
#   CH19    CltMissHit19Blizzard (0x004CFC80 -> 0x004CFCF0): missile, cls, seed0, sub1, sub2, picked, seed1
#   CH14    CltMissHit14FreezingArrow (0x004CF640 -> 0x004CF764): missile, cls, seed0, pat, rot, seed1
#   CH01    CltMissHit01Explode (0x004CF2A2): missile, cls, tbl_sub1, pushed_sub

import hashlib
import json
import os
import struct

import gdb

REV = 4


def _cv_main():
    inf = gdb.selected_inferior()

    G_CLIENT_COF_CACHE = 0x007A78F0
    G_CHAR_COF_CACHE = 0x007A8100
    G_LOCAL_BLOOD_FLAG = 0x007A05FC
    G_CLIENT_PLAYER = 0x007A6A70
    G_RAND_TRANSFORMS = 0x007B9580
    G_RAND_TRANSFORMS_END = 0x007BB380
    G_P_PL2_TABLES = 0x007C9150
    G_CLIENT_LOCAL_SEQ = 0x00711F30
    G_CLIENT_LOCAL_HASH = 0x007A5270
    G_CLIENT_SERVER_HASH = 0x007A5E70
    G_CLIENT_DIFF = 0x007A6A90  # fallback; read via mem below if needed

    # Static .pl2 RAM buffers populated by PALETTE_LoadAct (0x004FB1E0)
    PL2_RAM_REGIONS = (
        ("base_palette",   0x0081E668, 0x0400),
        ("light_levels",   0x0081EA68, 0x2000),
        ("inv_color_vars", 0x00820A68, 0x1000),
        ("selected_shift", 0x00821A68, 0x0100),
        ("alpha75",        0x007EE468, 0x10000),
        ("alpha50",        0x007FE468, 0x10000),
        ("alpha25",        0x0080E468, 0x10000),
        ("additive_blend", 0x007DE468, 0x10000),
        ("mult_blend",     0x00821B68, 0x10000),
        ("hue_vars_block", 0x007D6468, 0x8000),  # 111 hue + 3 rgb + 14 zero = 128 * 256
        ("extra_blend",    0x00831B68, 0x10000),
        ("darkened_shift", 0x0081E468, 0x0100),
        ("text_colors",    0x007D563C, 39),      # 13 * 3
        ("text_shifts",    0x007D5668, 13 * 256),
        ("hover_highlight",0x007D6368, 0x0100),
        ("red_only",       0x0081E568, 0x0100),
    )

    def mem(a, n):
        return bytes(inf.read_memory(a, n))

    def u8(a):
        return mem(a, 1)[0]

    def u16(a):
        return struct.unpack("<H", mem(a, 2))[0]

    def s16(a):
        return struct.unpack("<h", mem(a, 2))[0]

    def u32(a):
        return struct.unpack("<I", mem(a, 4))[0]

    def s32(a):
        return struct.unpack("<i", mem(a, 4))[0]

    def cstr(a, maxlen=260):
        if not a:
            return ""
        b = mem(a, maxlen)
        i = b.find(b"\x00")
        if i >= 0:
            b = b[:i]
        return b.decode("latin-1", errors="replace")

    def tok4(v):
        return struct.pack("<I", v & 0xFFFFFFFF).decode("latin-1", errors="replace").rstrip("\x00")

    def reg(n):
        return int(gdb.parse_and_eval("$" + n)) & 0xFFFFFFFF

    def sha(b):
        return hashlib.sha256(b).hexdigest()[:24]

    def unit_info(u):
        if not u:
            return None
        return {"u": u, "t": u32(u), "c": u32(u + 4), "id": u32(u + 0xC), "m": u32(u + 0x10)}

    def seed_of(u):
        if not u:
            return None
        return [u32(u + 0x20), u32(u + 0x24)]

    st = {
        "n": 0,
        "act": -1,
        "cofb_act": -1,
        "cofb_path": "",
        "pl2_name": "",
        "cofl_pend": {},
        "cord_pend": {},
        "dirs_pend": {},
        "ishf_pend": {},
        "isfc_pend": {},
        "ispk_pend": {},
        "mpsg_pend": {},
        "pl2h_pend": {},
        "mrnd_pend": {},
        "mcrp_pend": {},
        "ovcr_pend": {},
        "ovcf_pend": {},
        "ovrot_pend": {},
        "csdo_pend": {},
        "cucl_pend": {},
        "cuhi_pend": {},
        "cmfl_pend": {},
        "ch19_pend": {},
        "ch14_pend": {},
        "cdraw": None,
        "cdraw_phase": None,
        # Budgets (decremented; BPs disabled when 0, re-armed on phase transitions)
        "b_dirr": 160,
        "b_dirs": 80,
        "b_cord": 160,
        "b_cdraw": 40,
        "b_ishf": 160,
        "b_isfc": 80,
        "b_ispk": 80,
        "b_mpsg": 160,
        "b_pl2h": 40,
        "b_ovtk": 160,
        "b_ovdr": 120,
        "b_cmdo": 120,
        "b_cmfl": 80,
        "b_csat": 40,
        # Total safety caps for low-frequency BPs
        "c_cofl": 3000,
        "c_cucl": 800,
        "c_cuhi": 1000,
        "c_curm": 800,
        "c_cmht": 600,
        "c_ovcr": 600,
        "c_cst": 400,
        "c_csdo": 400,
        # Dedup helpers for high-diversity sampling
        "seen_mpsg": set(),
        "seen_ishf": set(),
        "seen_ispk": set(),
        "seen_cmdo": set(),
        "seen_cdraw": set(),
    }

    bp_groups = {}

    def emit(tag, d):
        st["n"] += 1
        d["seq"] = st["n"]
        gdb.write("%s %s\n" % (tag, json.dumps(d, separators=(",", ":"))))

    def set_group(name, on):
        for bp in bp_groups.get(name, ()):
            bp.enabled = on

    def rearm_act():
        st["b_dirr"] = 120
        st["b_cord"] = 120
        st["b_cdraw"] = 35
        st["b_ishf"] = 120
        st["b_mpsg"] = 120
        st["b_ovdr"] = 80
        st["seen_mpsg"].clear()
        st["seen_cdraw"].clear()
        for g in ("dirr", "cord", "cdraw", "ishf", "mpsg", "ovdr"):
            set_group(g, True)

    def rearm_overlay():
        st["b_ovtk"] = max(st["b_ovtk"], 120)
        st["b_ovdr"] = max(st["b_ovdr"], 80)
        st["b_cdraw"] = max(st["b_cdraw"], 15)
        for g in ("ovtk", "ovdr", "cdraw"):
            set_group(g, True)

    def rearm_skill():
        st["b_cmdo"] = max(st["b_cmdo"], 100)
        st["b_cmfl"] = max(st["b_cmfl"], 60)
        st["b_cdraw"] = max(st["b_cdraw"], 15)
        st["b_csat"] = max(st["b_csat"], 25)
        st["seen_cmdo"].clear()
        for g in ("cmdo", "cmfl", "cdraw", "csat"):
            set_group(g, True)

    class Bp(gdb.Breakpoint):
        def __init__(self, addr, fn, group=None, enabled=True):
            super().__init__("*0x%08X" % addr, internal=True)
            self.silent = True
            self.fn = fn
            self.enabled = enabled
            if group:
                bp_groups.setdefault(group, []).append(self)

        def stop(self):
            try:
                self.fn()
            except Exception as e:
                gdb.write("LOGERR cv 0x%08X %r\n" % (int(self.location[1:], 16), e))
            return False

    # =========================================================================
    # Group A: COF bundle load, cache hit vs loose fallback, DirRemap, CofOrderPtr, CompositeUnitDraw
    # =========================================================================

    def on_cofb_enter():
        st["cofb_act"] = reg("ecx") & 0xFF

    def on_cofb_call():
        st["cofb_path"] = cstr(u32(reg("esp")))

    def on_cofb_ret():
        act = st["cofb_act"]
        st["act"] = act
        emit("COFB", {
            "act": act,
            "path": st["cofb_path"],
            "client_loaded": u32(G_CLIENT_COF_CACHE),
            "client_buf": u32(G_CLIENT_COF_CACHE + 4),
            "client_size": u32(G_CLIENT_COF_CACHE + 8),
            "char_loaded": u32(G_CHAR_COF_CACHE),
            "char_buf": u32(G_CHAR_COF_CACHE + 4),
            "char_size": u32(G_CHAR_COF_CACHE + 8),
        })
        rearm_act()

    def _cof_entry_fields(ep):
        if not ep:
            return {"entry": 0}
        cd = u32(ep + 0x14)
        hdr = list(mem(cd, 3)) if cd else None
        return {
            "entry": ep,
            "flags": u32(ep + 4),
            "size": u32(ep + 8),
            "stem": cstr(ep + 0xC, 8),
            "cof": cd,
            "hdr": hdr,
        }

    def on_cofl_find_ret():
        if st["c_cofl"] <= 0:
            set_group("cofl", False)
            return
        eax = reg("eax")
        ebp = reg("ebp")
        edi = reg("edi")
        ebx = reg("ebx")
        path = cstr(ebp - 0x10C, 260)
        cache = "char" if ebx == G_CHAR_COF_CACHE else ("client" if ebx == G_CLIENT_COF_CACHE else hex(ebx))
        u = unit_info(edi)
        if eax:
            st["c_cofl"] -= 1
            d = {"act": st["act"], "u": u, "cache": cache, "path": path, "src": "hit"}
            d.update(_cof_entry_fields(eax))
            emit("COFL", d)
        else:
            st["cofl_pend"][ebp] = {"act": st["act"], "u": u, "cache": cache, "path": path}

    def on_cofl_loose_ret():
        ebp = reg("ebp")
        p = st["cofl_pend"].pop(ebp, None)
        if p is None:
            return
        st["c_cofl"] -= 1
        eax = reg("eax")
        p["src"] = "loose"
        p.update(_cof_entry_fields(eax))
        emit("COFL", p)

    def on_dirr():
        if st["b_dirr"] <= 0:
            set_group("dirr", False)
            return
        st["b_dirr"] -= 1
        emit("DIRR", {"facing": reg("ebx"), "ndirs": reg("edi"), "ret": reg("eax")})
        if st["b_dirr"] <= 0:
            set_group("dirr", False)

    def on_dirs_enter():
        if st["b_dirs"] <= 0:
            set_group("dirs", False)
            return
        esp = reg("esp")
        st["dirs_pend"][esp] = {
            "idx": u32(esp + 4),
            "from": u32(esp + 8),
            "to": u32(esp + 12),
            "flag": u32(esp + 16),
        }

    def on_dirs_ret():
        esp = reg("esp")
        p = st["dirs_pend"].pop(esp, None)
        if p is None:
            return
        p["ret"] = reg("eax")
        emit("DIRS", p)
        st["b_dirs"] -= 1
        if st["b_dirs"] <= 0:
            st["dirs_pend"].clear()
            set_group("dirs", False)

    def on_cord_enter():
        if st["b_cord"] <= 0:
            set_group("cord", False)
            return
        cof = reg("ecx")
        if not cof:
            return
        esp = reg("esp")
        L, F, D = mem(cof, 3)
        st["cord_pend"][esp] = {
            "cof": cof, "L": L, "F": F, "D": D,
            "dir": reg("edx"), "frame": u32(esp + 4),
        }

    def on_cord_ret():
        esp = reg("esp")
        p = st["cord_pend"].pop(esp, None)
        if p is None:
            return
        ret = reg("eax")
        p["ret"] = ret
        p["order"] = list(mem(ret, p["L"])) if ret and p["L"] <= 16 else []
        emit("CORD", p)
        st["b_cord"] -= 1
        if st["b_cord"] <= 0:
            st["cord_pend"].clear()
            set_group("cord", False)

    # CompositeUnitDraw (0x00470EC0) sampled full draw sequence
    def on_cdraw_enter():
        if st["b_cdraw"] <= 0:
            set_group("cdraw", False)
            return
        if st["cdraw"] is not None:
            return
        u = reg("esi")
        ui = unit_info(u)
        if not ui:
            return
        # Prefer diversity: log player always on changes, monsters once per (t,c,m)
        gfx = u32(u + 0x54)
        has_ov = bool(gfx and u32(gfx + 0x2C))
        key = (ui["t"], ui["c"], ui["m"], has_ov)
        if ui["t"] != 0 and key in st["seen_cdraw"] and len(st["seen_cdraw"]) > 4:
            return
        st["seen_cdraw"].add(key)
        st["cdraw"] = {
            "esp": reg("esp"), "u": ui, "act": st["act"],
            "pre_ov": [], "layers": [], "post_ov": [],
            "order": None, "cof_hdr": None,
        }
        st["cdraw_phase"] = "start"

    def on_cdraw_pre_ov():
        cd = st["cdraw"]
        if cd is not None and reg("ebp") + 4 == cd["esp"]:
            st["cdraw_phase"] = "pre"

    def on_cdraw_post_ov():
        cd = st["cdraw"]
        if cd is not None and reg("ebp") + 4 == cd["esp"]:
            st["cdraw_phase"] = "post"

    def on_cdraw_layer():
        cd = st["cdraw"]
        if cd is None:
            return
        ebp = reg("ebp")
        if ebp + 4 != cd["esp"]:
            return
        st["cdraw_phase"] = "layers"
        esp = reg("esp")
        desc = u32(esp)
        dmode = u32(esp + 0x10)
        shift = u32(esp + 0x14)
        if cd["cof_hdr"] is None:
            cof = u32(ebp - 0x40)
            optr = u32(ebp - 0x54)
            if cof:
                L, F, D = mem(cof, 3)
                cd["cof_hdr"] = [L, F, D]
                if optr and L <= 16:
                    cd["order"] = list(mem(optr, L))
            cd["dir"] = s32(desc + 0x40)
            cd["frame"] = s32(desc + 0x00)
        cd["layers"].append([
            u8(desc + 0x05),                # component
            tok4(u32(desc + 0x20)),         # partToken
            tok4(u32(desc + 0x28)),         # wclassToken
            dmode,
            shift,
        ])

    def on_cdraw_ret():
        cd = st["cdraw"]
        if cd is None or reg("esp") != cd["esp"]:
            return
        st["cdraw"] = None
        st["cdraw_phase"] = None
        if cd["layers"] or cd["pre_ov"] or cd["post_ov"]:
            cd.pop("esp", None)
            emit("CDRAW", cd)
            st["b_cdraw"] -= 1
            if st["b_cdraw"] <= 0:
                set_group("cdraw", False)
                if st["b_ovdr"] <= 0:
                    set_group("ovdr", False)

    # =========================================================================
    # Group B: PALETTE_LoadAct, ITEMGFX shifts, Monster palshift / randtransforms / clamp
    # =========================================================================

    def on_pl2_enter():
        st["pl2_name"] = cstr(u32(reg("esp") + 4), 64)

    def on_pl2_after_push():
        name = st["pl2_name"]
        hashes = {}
        for rname, va, sz in PL2_RAM_REGIONS:
            hashes[rname] = sha(mem(va, sz))
        ptrs = list(struct.unpack("<72I", mem(G_P_PL2_TABLES, 72 * 4)))
        emit("PL2A", {
            "name": name,
            "hashes": hashes,
            "ptrs_key": {
                "alpha75": ptrs[0], "alpha50": ptrs[1], "alpha25": ptrs[2],
                "light0": ptrs[3], "light31": ptrs[34],
                "inv0": ptrs[35], "sel": ptrs[51], "txt0": ptrs[52],
                "add": ptrs[65], "mul": ptrs[66], "extra": ptrs[67],
                "dark": ptrs[68], "tcol": ptrs[69], "hover": ptrs[70], "red": ptrs[71],
            },
        })

    def on_ishf_enter():
        if st["b_ishf"] <= 0:
            set_group("ishf", False)
            return
        esp = reg("esp")
        tt = s32(esp + 4)
        col = s32(esp + 8)
        st["ishf_pend"][esp] = {"tt": tt, "col": col}

    def on_ishf_ret():
        esp = reg("esp")
        p = st["ishf_pend"].pop(esp, None)
        if p is None:
            return
        ptr = reg("eax")
        key = (p["tt"], p["col"], ptr != 0)
        if key in st["seen_ishf"] and st["b_ishf"] < 100:
            return
        st["seen_ishf"].add(key)
        p["ptr"] = ptr
        p["map_sha"] = sha(mem(ptr, 256)) if ptr else None
        emit("ISHF", p)
        st["b_ishf"] -= 1
        if st["b_ishf"] <= 0:
            st["ishf_pend"].clear()
            set_group("ishf", False)

    def on_isfc_enter():
        if st["b_isfc"] <= 0:
            set_group("isfc", False)
            return
        esp = reg("esp")
        st["isfc_pend"][esp] = {"code": reg("ecx")}

    def on_isfc_ret():
        esp = reg("esp")
        p = st["isfc_pend"].pop(esp, None)
        if p is None:
            return
        ptr = reg("eax")
        p["ptr"] = ptr
        p["map_sha"] = sha(mem(ptr, 256)) if ptr else None
        emit("ISFC", p)
        st["b_isfc"] -= 1
        if st["b_isfc"] <= 0:
            st["isfc_pend"].clear()
            set_group("isfc", False)

    def on_ispk_enter():
        if st["b_ispk"] <= 0:
            set_group("ispk", False)
            return
        tt = reg("eax") & 0xFFFFFFFF
        col = reg("ecx") & 0xFFFFFFFF
        if (tt, col) in st["seen_ispk"] and st["b_ispk"] < 40:
            return
        esp = reg("esp")
        st["ispk_pend"][esp] = {"tt": tt, "col": col}

    def on_ispk_ret():
        esp = reg("esp")
        p = st["ispk_pend"].pop(esp, None)
        if p is None:
            return
        st["seen_ispk"].add((p["tt"], p["col"]))
        p["ret"] = reg("eax") & 0xFF
        emit("ISPK", p)
        st["b_ispk"] -= 1
        if st["b_ispk"] <= 0:
            st["ispk_pend"].clear()
            set_group("ispk", False)

    def on_mrnd_call():
        u = reg("ecx")
        ns = reg("edx") & 0xFFFF
        ebp = reg("ebp")
        st["mrnd_pend"][ebp] = {
            "u": unit_info(u),
            "name_seed": ns,
            "seed0": seed_of(u),
        }

    def on_mrnd_ret():
        ebp = reg("ebp")
        p = st["mrnd_pend"].pop(ebp, None)
        if p is None:
            return
        u = reg("esi")
        p["ret"] = reg("eax")
        p["seed1"] = seed_of(u)
        emit("MRND", p)

    def on_mcrp_pre():
        ebp = reg("ebp")
        u = reg("esi")
        mdata = u32(u + 0x14)
        mflags = u8(mdata + 0x16) if mdata else 0
        suid = s16(mdata + 0x26) if mdata else -1
        # Client difficulty byte is returned by sub_0044DCD0_ClientDifficulty;
        # read via g_ClientDifficulty global (verify from 0x0044DCD0, else log None).
        st["mcrp_pend"][ebp] = {
            "act": st["act"],
            "u": unit_info(u),
            "mflags": mflags,
            "suid": suid,
            "name_seed": u32(ebp + 0xC) & 0xFFFF,
            "pre_idx": s32(0) if False else reg("edi"),
        }

    def on_mcrp_post():
        ebp = reg("ebp")
        p = st["mcrp_pend"].pop(ebp, None)
        if p is None:
            return
        p["post_idx"] = reg("edi")
        emit("MCRP", p)

    def on_mpsg_enter():
        if st["b_mpsg"] <= 0:
            set_group("mpsg", False)
            return
        u = reg("ecx")
        if not u or u32(u) != 1:
            return
        cls = u32(u + 4)
        gfx = u32(u + 0x54)
        aidx = s32(gfx + 0x38) if gfx else -999
        key = (cls, aidx)
        if key in st["seen_mpsg"]:
            return
        esp = reg("esp")
        st["mpsg_pend"][esp] = {
            "act": st["act"],
            "u": unit_info(u),
            "active_idx": aidx,
            "local_blood": u32(G_LOCAL_BLOOD_FLAG),
        }

    def on_mpsg_ret():
        esp = reg("esp")
        p = st["mpsg_pend"].pop(esp, None)
        if p is None:
            return
        ptr = reg("eax")
        st["seen_mpsg"].add((p["u"]["c"], p["active_idx"]))
        p["ptr"] = ptr
        p["is_rand"] = bool(G_RAND_TRANSFORMS <= ptr < G_RAND_TRANSFORMS_END)
        p["rand_off"] = (ptr - G_RAND_TRANSFORMS) if p["is_rand"] else -1
        p["map_sha"] = sha(mem(ptr, 256)) if ptr else None
        emit("MPSG", p)
        st["b_mpsg"] -= 1
        if st["b_mpsg"] <= 0:
            st["mpsg_pend"].clear()
            set_group("mpsg", False)

    def on_pl2h_enter():
        if st["b_pl2h"] <= 0:
            set_group("pl2h", False)
            return
        esp = reg("esp")
        st["pl2h_pend"][esp] = {"idx": reg("ecx")}

    def on_pl2h_ret():
        esp = reg("esp")
        p = st["pl2h_pend"].pop(esp, None)
        if p is None:
            return
        ptr = reg("eax")
        p["ptr"] = ptr
        p["map_sha"] = sha(mem(ptr, 256)) if ptr else None
        emit("PL2H", p)
        st["b_pl2h"] -= 1
        if st["b_pl2h"] <= 0:
            st["pl2h_pend"].clear()
            set_group("pl2h", False)

    # =========================================================================
    # Group C: Overlays (OverlayCreate, OverlayCelFrames, OverlayTick, OverlayRotateState, UnitOverlayDraw)
    # =========================================================================

    def _read_overlay_node(n):
        if not n:
            return None
        lt = u32(n + 0x40)
        linfo = None
        if lt:
            linfo = {
                "curR": s32(lt + 0x18),
                "tgtR": s32(lt + 0x1C),
                "rgb": [u8(lt + 0x25), u8(lt + 0x26), u8(lt + 0x27)],
            }
        return {
            "va": n,
            "mode": s32(n + 0x00),
            "ov_id": s32(n + 0x04),
            "p1": s32(n + 0x08),
            "p2": s32(n + 0x0C),
            "p3": s32(n + 0x10),
            "animRate": s32(n + 0x14),
            "frameFp": s32(n + 0x18),
            "maxFrameFp": s32(n + 0x1C),
            "xOff": s32(n + 0x20),
            "yOff": s32(n + 0x24),
            "loopWaitMs": s32(n + 0x28),
            "preDraw": u32(n + 0x34),
            "stateId": s32(n + 0x38),
            "isShowing": s32(n + 0x3C),
            "light": linfo,
        }

    def on_ovcr_enter():
        if st["c_ovcr"] <= 0:
            set_group("ovcr", False)
            return
        esp = reg("esp")
        u = reg("ecx")
        ov_id = reg("edx")
        if ov_id & 0x80000000:
            ov_id -= 0x100000000
        lplr = u32(G_CLIENT_PLAYER)
        gfx0 = u32(u + 0x54) if u else 0
        head0 = u32(gfx0 + 0x2C) if gfx0 else 0
        st["ovcr_pend"][esp] = {
            "u": unit_info(u),
            "u_va": u,
            "head0": head0,
            "ov_id": ov_id,
            "mode": s32(esp + 4),
            "sj": s32(esp + 8),
            "p1": s32(esp + 12),
            "p2": s32(esp + 16),
            "p3": s32(esp + 20),
            "rj": s32(esp + 24),
            "plr_seed0": seed_of(lplr),
        }

    def on_ovcr_created():
        ebp = reg("ebp")
        p = st["ovcr_pend"].pop(ebp + 4, None)
        if p is None:
            return
        st["c_ovcr"] -= 1
        p.pop("u_va", None)
        p.pop("head0", None)
        node_va = reg("esi")
        lplr = u32(G_CLIENT_PLAYER)
        nd = _read_overlay_node(node_va)
        if nd is not None:
            nd["loopWaitMs"] = reg("eax")  # about to be stored at [esi+0x28]
        p["created"] = True
        p["node"] = nd
        p["plr_seed1"] = seed_of(lplr)
        emit("OVCR", p)
        rearm_overlay()

    def on_ovcf_enter():
        esp = reg("esp")
        node = reg("edx")
        st["ovcf_pend"][esp] = {"ov_id": s32(node + 4) if node else -1}

    def on_ovcf_ret():
        esp = reg("esp")
        p = st["ovcf_pend"].pop(esp, None)
        if p is None:
            return
        p["ret"] = reg("eax")
        emit("OVCF", p)

    def on_ovtk():
        if st["b_ovtk"] <= 0:
            set_group("ovtk", False)
            return
        st["b_ovtk"] -= 1
        u = reg("edi")
        n = reg("esi")
        ebp = reg("ebp")
        emit("OVTK", {
            "u": unit_info(u),
            "va": n,
            "mode": s32(n + 0x00),
            "ov_id": s32(n + 0x04),
            "p1": s32(n + 0x08),
            "animRate": s32(n + 0x14),
            "frameFp": s32(n + 0x18),
            "maxFrameFp": s32(n + 0x1C),
            "loopWaitMs": s32(n + 0x28),
            "waitStartMs": u32(n + 0x30),
            "stateId": s32(n + 0x38),
            "isShowing": s32(n + 0x3C),
            "tickMs": u32(ebp - 0xC),
        })
        if st["b_ovtk"] <= 0:
            set_group("ovtk", False)

    def _state_ov_list(gfx):
        out = []
        n = u32(gfx + 0x2C) if gfx else 0
        k = 0
        while n and k < 24:
            if s32(n) == 8:
                out.append([s32(n + 4), s32(n + 0x38), s32(n + 0x3C), s32(n + 8)])
            n = u32(n + 0xA4)
            k += 1
        return out

    def on_ovrot_enter():
        esp = reg("esp")
        node = reg("eax")
        gfx = u32(esp + 4)
        cur_state = s32(node + 0x38) if node else -1
        st["ovrot_pend"][esp] = {
            "gfx": gfx,
            "cur_state": cur_state,
            "before": _state_ov_list(gfx),
        }

    def on_ovrot_ret():
        esp = reg("esp")
        p = st["ovrot_pend"].pop(esp, None)
        if p is None:
            return
        gfx = p.pop("gfx")
        p["after"] = _state_ov_list(gfx)
        emit("OVROT", p)

    def on_ovdr():
        ebp = reg("ebp")
        esp = reg("esp")
        u = u32(ebp + 0x08)
        pre_arg = u32(ebp + 0x10)
        n = u32(ebp - 0x08)
        ov_id = s32(n + 4) if n else -1
        # Also record into active CDRAW sequence if inside CompositeUnitDraw!
        if st["cdraw"] is not None:
            if st["cdraw_phase"] == "pre":
                st["cdraw"]["pre_ov"].append(ov_id)
            elif st["cdraw_phase"] == "post":
                st["cdraw"]["post_ov"].append(ov_id)
        if st["b_ovdr"] <= 0:
            if st["b_cdraw"] <= 0:
                set_group("ovdr", False)
            return
        st["b_ovdr"] -= 1
        desc = u32(esp)
        emit("OVDR", {
            "u": unit_info(u),
            "pre_arg": pre_arg,
            "ov_id": ov_id,
            "node_pre": u32(n + 0x34) if n else -1,
            "frame": s32(desc + 0x00),
            "trans": u32(esp + 0x10),
            "shift": u32(esp + 0x14),
        })
        if st["b_ovdr"] <= 0 and st["b_cdraw"] <= 0:
            set_group("ovdr", False)

    # =========================================================================
    # Group D: Clt* skill/missile dispatch, bit-21 local hash, seed steps
    # =========================================================================

    def on_cst():
        if st["c_cst"] <= 0:
            set_group("cst", False)
            return
        st["c_cst"] -= 1
        u = reg("edi")
        sk = reg("esi")
        fn = reg("eax")
        ebp = reg("ebp")
        # Read cltstfunc from SkillsRec at [ebp-4]
        rec = u32(ebp - 4)
        stf = s16(rec + 0xF2) if rec else -1
        emit("CST", {
            "u": unit_info(u),
            "pGame": u32(u + 0x80) if u else 0,
            "skill_id": sk,
            "cltstfunc": stf,
            "fn": fn,
        })

    def on_csdo_enter():
        if st["c_csdo"] <= 0:
            set_group("csdo", False)
            return
        esp = reg("esp")
        u = reg("ecx")
        sk = reg("edx")
        st["csdo_pend"][esp] = {
            "u": unit_info(u),
            "pGame": u32(u + 0x80) if u else 0,
            "skill_id": sk,
            "lvl": s32(esp + 4),
            "is_item": s32(esp + 8),
        }

    def on_csdo_disp():
        ebp = reg("ebp")
        # Return address / stack frame matching: entry esp = ebp + 4
        p = st["csdo_pend"].pop(ebp + 4, None)
        if p is None:
            u = u32(ebp - 4)
            p = {"u": unit_info(u), "pGame": u32(u + 0x80) if u else 0,
                 "skill_id": u32(ebp - 8), "lvl": s32(ebp + 8), "is_item": s32(ebp + 0xC)}
        st["c_csdo"] -= 1
        rec = reg("esi")
        p["cltdofunc"] = s16(rec + 0xF4) if rec else -1
        p["item_clt"] = s16(rec + 0x16C) if rec else -1
        p["fn"] = reg("edi")
        emit("CSDO", p)
        rearm_skill()

    def on_csat():
        if st["b_csat"] <= 0:
            set_group("csat", False)
            return
        st["b_csat"] -= 1
        ebp = reg("ebp")
        u = reg("ecx")
        srec = u32(ebp - 0xC)
        cltact = s16(srec + 0x34) if srec else -1
        emit("CSAT", {
            "u": unit_info(u),
            "pGame": u32(u + 0x80) if u else 0,
            "cltact": cltact,
            "skill_id": reg("edx"),
            "lvl": reg("ebx"),
            "fn": reg("eax"),
        })
        if st["b_csat"] <= 0:
            set_group("csat", False)

    def on_cucl_enter():
        if st["c_cucl"] <= 0:
            set_group("cucl", False)
            return
        esp = reg("esp")
        st["cucl_pend"][esp] = {
            "seq0": u32(G_CLIENT_LOCAL_SEQ),
            "cls": reg("ecx"),
            "utype": u32(esp + 8),
        }

    def on_cucl_flags():
        ebp = reg("ebp")
        p = st["cucl_pend"].pop(ebp + 4, None)
        if p is None:
            return
        st["c_cucl"] -= 1
        u = reg("eax")
        p["seq1"] = u32(G_CLIENT_LOCAL_SEQ)
        p["unit"] = u
        p["flags"] = u32(u + 0xC4) if u else 0
        emit("CUCL", p)

    def _bucket_guids(head_va, limit=8):
        out = []
        cur = u32(head_va)
        k = 0
        while cur and k < limit:
            out.append(u32(cur + 0xC))
            cur = u32(cur + 0xE4)
            k += 1
        return out

    def on_cuhi_pre():
        if st["c_cuhi"] <= 0:
            set_group("cuhi", False)
            return
        ebp = reg("ebp")
        u = reg("esi")
        tbl_row = reg("eax")
        bkt = reg("edx")
        head_va = tbl_row + bkt * 4
        flags = u32(u + 0xC4)
        st["cuhi_pend"][ebp + 4] = {
            "u": unit_info(u),
            "pGame": u32(u + 0x80),
            "flags": flags,
            "bit21": (flags >> 21) & 1,
            "tbl_row": tbl_row,
            "bkt": bkt,
            "head_va": head_va,
            "before": _bucket_guids(head_va),
        }

    def on_cuhi_ret():
        esp = reg("esp")
        p = st["cuhi_pend"].pop(esp, None)
        if p is None:
            return
        st["c_cuhi"] -= 1
        head_va = p.pop("head_va")
        p["after"] = _bucket_guids(head_va)
        emit("CUHI", p)

    def on_curm_local():
        if st["c_curm"] <= 0:
            set_group("curm", False)
            return
        st["c_curm"] -= 1
        emit("CURM", {"kind": "local", "guid": reg("ecx"), "utype": reg("edx")})

    def on_curm_server():
        if st["c_curm"] <= 0:
            set_group("curm", False)
            return
        st["c_curm"] -= 1
        emit("CURM", {"kind": "server", "guid": reg("ecx"), "utype": reg("edx")})

    def on_cmdo():
        if st["b_cmdo"] <= 0:
            set_group("cmdo", False)
            return
        u = reg("ebx")
        rec = reg("edi")
        cls = u32(u + 4) if u else -1
        do_id = s16(rec + 8) if rec else -1
        key = (cls, do_id)
        if key in st["seen_cmdo"] and st["b_cmdo"] < 60:
            return
        st["seen_cmdo"].add(key)
        st["b_cmdo"] -= 1
        emit("CMDO", {
            "u": unit_info(u),
            "flags": u32(u + 0xC4) if u else 0,
            "pGame": u32(u + 0x80) if u else 0,
            "cltdo": do_id,
            "fn": reg("eax"),
        })
        if st["b_cmdo"] <= 0:
            set_group("cmdo", False)

    def on_cmfl_pre():
        if st["b_cmfl"] <= 0:
            set_group("cmfl", False)
            return
        u = reg("ebx")
        rec = reg("esi")
        st["cmfl_pend"][u] = {
            "u": unit_info(u),
            "frameFp": u32(u + 0x44),
            "curR": reg("eax"),
            "tbl_L": u8(rec + 0x130),
            "tbl_F": u8(rec + 0x131),
            "seed0": seed_of(u),
        }

    def on_cmfl_jmp():
        u = reg("ebx")
        p = st["cmfl_pend"].pop(u, None)
        if p is None:
            return
        p["newR"] = reg("edx")
        p["seed1"] = seed_of(u)
        emit("CMFL", p)
        st["b_cmfl"] -= 1
        if st["b_cmfl"] <= 0:
            st["cmfl_pend"].clear()
            set_group("cmfl", False)

    def on_cmht():
        if st["c_cmht"] <= 0:
            set_group("cmht", False)
            return
        st["c_cmht"] -= 1
        u = reg("esi")
        tgt = reg("ebx")
        ebp = reg("ebp")
        rec = u32(ebp - 4)
        emit("CMHT", {
            "u": unit_info(u),
            "flags": u32(u + 0xC4) if u else 0,
            "pGame": u32(u + 0x80) if u else 0,
            "tgt": unit_info(tgt),
            "clthit": s16(rec + 0xA) if rec else -1,
            "fn": reg("eax"),
        })

    def on_ch19_enter():
        u = reg("ecx")
        if not u:
            return
        st["ch19_pend"][u] = {
            "u": unit_info(u),
            "pGame": u32(u + 0x80),
            "seed0": seed_of(u),
        }

    def on_ch19_call():
        u = reg("ecx")
        p = st["ch19_pend"].pop(u, None)
        if p is None:
            return
        p["picked"] = reg("edx")
        p["seed1"] = seed_of(u)
        emit("CH19", p)

    def on_ch14_enter():
        u = reg("ecx")
        if not u:
            return
        st["ch14_pend"][u] = {
            "u": unit_info(u),
            "pGame": u32(u + 0x80),
            "seed0": seed_of(u),
        }

    def on_ch14_after_lcg():
        u = reg("esi")
        p = st["ch14_pend"].pop(u, None)
        if p is None:
            return
        p["pat"] = reg("ebx") // 20  # ebx = pat * 20 (lea ebx,[ecx+ecx*4]; add; add)
        p["rot"] = reg("eax")        # eax = seed2 & 7
        p["seed1"] = seed_of(u)
        emit("CH14", p)

    def on_ch01_call():
        u = reg("ecx")
        rec = reg("esi")
        esp = reg("esp")
        emit("CH01", {
            "u": unit_info(u),
            "pGame": u32(u + 0x80) if u else 0,
            "tbl_sub1": s16(rec + 0x2C) if rec else -1,
            "pushed_sub": u32(esp),
        })

    # =========================================================================
    # Arm all breakpoints
    # =========================================================================

    # Group A
    Bp(0x0046F310, on_cofb_enter, "cofb")
    Bp(0x0046F34B, on_cofb_call, "cofb")
    Bp(0x0046F354, on_cofb_ret, "cofb")
    Bp(0x0046E878, on_cofl_find_ret, "cofl")
    Bp(0x0046E888, on_cofl_loose_ret, "cofl")
    Bp(0x00600ECB, on_dirr, "dirr")
    Bp(0x00600CB0, on_dirs_enter, "dirs")
    for ra in (0x00600CF5, 0x00600D00, 0x00600D1C, 0x00600D27, 0x00600D2D):
        Bp(ra, on_dirs_ret, "dirs")
    Bp(0x004DB110, on_cord_enter, "cord")
    Bp(0x004DB13C, on_cord_ret, "cord")
    Bp(0x00470EC0, on_cdraw_enter, "cdraw")
    Bp(0x00470FDF, on_cdraw_pre_ov, "cdraw")
    Bp(0x004713EB, on_cdraw_layer, "cdraw")
    Bp(0x0047141C, on_cdraw_post_ov, "cdraw")
    for ra in (0x00470FCA, 0x004710A0, 0x0047143A):
        Bp(ra, on_cdraw_ret, "cdraw")

    # Group B
    Bp(0x004FB1E0, on_pl2_enter, "pl2")
    Bp(0x004FB43A, on_pl2_after_push, "pl2")
    Bp(0x00600C20, on_ishf_enter, "ishf")
    for ra in (0x00600C4F, 0x00600C55):
        Bp(ra, on_ishf_ret, "ishf")
    Bp(0x005038D0, on_isfc_enter, "isfc")
    for ra in (0x005038F3, 0x00503912, 0x00503915):
        Bp(ra, on_isfc_ret, "isfc")
    Bp(0x0062A250, on_ispk_enter, "ispk")
    for ra in (0x0062A265, 0x0062A268):
        Bp(ra, on_ispk_ret, "ispk")
    Bp(0x004665EC, on_mrnd_call, "mrnd")
    Bp(0x004665F1, on_mrnd_ret, "mrnd")
    Bp(0x004666A3, on_mcrp_pre, "mcrp")
    Bp(0x004666AD, on_mcrp_post, "mcrp")
    Bp(0x00477530, on_mpsg_enter, "mpsg")
    for ra in (0x0047755C, 0x0047758D, 0x004775AC, 0x004775F7, 0x00477602, 0x00477606):
        Bp(ra, on_mpsg_ret, "mpsg")
    Bp(0x004FB0C0, on_pl2h_enter, "pl2h")
    Bp(0x004FB0CA, on_pl2h_ret, "pl2h")

    # Group C
    Bp(0x00470390, on_ovcr_enter, "ovcr")
    Bp(0x004705E2, on_ovcr_created, "ovcr")
    Bp(0x004DBE20, on_ovcf_enter, "ovcf")
    for ra in (0x004DBE7E, 0x004DBE99):
        Bp(ra, on_ovcf_ret, "ovcf")
    Bp(0x00470C96, on_ovtk, "ovtk")
    Bp(0x0046DF40, on_ovrot_enter, "ovrot")
    Bp(0x0046E030, on_ovrot_ret, "ovrot")
    Bp(0x0046E539, on_ovdr, "ovdr")

    # Group D
    Bp(0x004C646B, on_cst, "cst")
    Bp(0x004C6680, on_csdo_enter, "csdo")
    Bp(0x004C67DC, on_csdo_disp, "csdo")
    Bp(0x004C73D3, on_csat, "csat")
    Bp(0x00466730, on_cucl_enter, "cucl")
    Bp(0x004667C9, on_cucl_flags, "cucl")
    Bp(0x00463B3B, on_cuhi_pre, "cuhi")
    for ra in (0x00463B6F, 0x00463B7D):
        Bp(ra, on_cuhi_ret, "cuhi")
    Bp(0x00465F00, on_curm_local, "curm")
    Bp(0x00465EE0, on_curm_server, "curm")
    Bp(0x004D2D59, on_cmdo, "cmdo")
    Bp(0x004CD20F, on_cmfl_pre, "cmfl")
    Bp(0x004CD22D, on_cmfl_jmp, "cmfl")
    Bp(0x004D2F2A, on_cmht, "cmht")
    Bp(0x004CFC80, on_ch19_enter, "ch19")
    Bp(0x004CFCF0, on_ch19_call, "ch19")
    Bp(0x004CF640, on_ch14_enter, "ch14")
    Bp(0x004CF764, on_ch14_after_lcg, "ch14")
    Bp(0x004CF2A2, on_ch01_call, "ch01")

    emit("CVRDY", {"rev": REV, "local_blood": u32(G_LOCAL_BLOOD_FLAG)})


_cv_main()
