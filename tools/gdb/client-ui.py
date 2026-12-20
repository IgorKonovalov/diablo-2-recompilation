# Read-only gdb Python logger for Plan 0080 Phase 3
# (item & SkillDesc tooltips, AutoMap & .map/.ma*, UI panels/HUD/keymap, client prediction & S2C 0x18/0x95/0x96/0x15).
# Sourced by tools/gdb/client-ui.gdb after tools/gdb/pilot.py.
# Strictly read-only: NEVER mutates game memory or registers (ADR-0003).
# Addresses refer to pinned Game.exe (image base 0x00400000).
import json
import struct

import gdb


def _client_ui_main():
    inf = gdb.selected_inferior()

    # Global addresses (docs/findings/client/0009..0012; re/symbols.csv)
    G_SCREEN_W = 0x0071146C
    G_SCREEN_H = 0x00711470
    G_CUR_BELT_TYPE = 0x00722354
    G_CLIENT_FRAME_MS = 0x0070EF1C
    G_UI_PANEL_COUNT = 0x0070F9CC
    G_AUTOMAP_SCALE_DIV = 0x00711254
    G_PDATATABLES = 0x00744304
    G_AM_PSEED = 0x00744504
    G_CLIENT_PING = 0x007A04A4
    G_CLT_STEP_FACTOR = 0x007A04C4
    G_GAME_MODE = 0x007A0610
    G_CLIENT_ACT = 0x007A0634
    G_AUTOMAP_SEEDS = 0x007A0638  # pointer or inline? Let's read safely: at 0x004584D8 mov edx, [0x007A0638]
    G_UI_PANEL_STATES = 0x007A27C0
    G_AM_ACTIVE_LAYER = 0x007A5164
    G_AM_ANCHOR_Y = 0x007A51F4
    G_AM_ANCHOR_X = 0x007A51FC
    G_PANEL_MODE = 0x007A5210
    G_PANEL_SHIFT_X = 0x007A5214
    G_INV_RES_SET = 0x007A5218
    G_LOCAL_PLR = 0x007A6A70
    G_KEY_BINDINGS = 0x007A6F90
    G_MOUSE_CB_ADDRS = [
        0x007A6B10, 0x007A740C, 0x007A7414, 0x007A6B14,
        0x007A7410, 0x007A6F8C, 0x007A7404, 0x007A7408,
    ]
    G_HOVER_ITEM = 0x007BCBF4
    G_HUD_SMOOTH_RECS = 0x007BEF30
    G_STAM_RED_COLOR = 0x007BEFBA
    G_UI_MODAL_BOX = 0x007BF0A4
    G_NPC_ACTIVE = 0x007C0D29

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

    def reg(n):
        return int(gdb.parse_and_eval("$" + n)) & 0xFFFFFFFF

    def sreg(n):
        v = reg(n)
        return v - 0x100000000 if (v & 0x80000000) else v

    def read_utf16(ptr, max_chars=1024):
        if not ptr:
            return ""
        raw = mem(ptr, max_chars * 2)
        end = len(raw)
        for i in range(0, len(raw), 2):
            if raw[i] == 0 and raw[i + 1] == 0:
                end = i
                break
        return raw[:end].decode("utf-16le", errors="replace")

    def read_cstr(ptr, max_len=128):
        if not ptr:
            return ""
        raw = mem(ptr, max_len)
        z = raw.find(b"\x00")
        if z >= 0:
            raw = raw[:z]
        return raw.decode("latin1", errors="replace")

    def emit(tag, d):
        gdb.write("%s %s\n" % (tag, json.dumps(d, separators=(",", ":"))))

    def open_panels_list():
        raw = mem(G_UI_PANEL_STATES, 38 * 4)
        vals = struct.unpack("<38I", raw)
        return [i for i, v in enumerate(vals) if v != 0]

    def unit_info(u):
        if not u:
            return None
        ut = u32(u)
        cls = s32(u + 0x04)
        uid = u32(u + 0x0C)
        mode = s32(u + 0x10)
        p = u32(u + 0x2C)
        x_fp = y_fp = sx = sy = ix = iy = 0
        if p:
            if ut in (2, 4, 5):
                ix, iy = s32(p + 0x04), s32(p + 0x08)
                sx, sy = s32(p + 0x0C), s32(p + 0x10)
                x_fp, y_fp = sx << 16, sy << 16
            else:
                x_fp, y_fp = s32(p + 0x00), s32(p + 0x04)
                sx, sy = (x_fp >> 16) & 0xFFFF, (y_fp >> 16) & 0xFFFF
                ix, iy = s32(p + 0x08), s32(p + 0x0C)
        return {
            "type": ut, "cls": cls, "id": uid, "mode": mode,
            "x_fp": x_fp, "y_fp": y_fp, "sx": sx, "sy": sy, "ix": ix, "iy": iy,
        }

    def item_summary(it):
        if not it or u32(it) != 4:
            return None
        uid = u32(it + 0x0C)
        txt = s32(it + 0x04)
        idata = u32(it + 0x14)
        qual = flags = ilvl = file_idx = 0
        if idata:
            qual = u32(idata + 0x00)
            flags = u32(idata + 0x18)
            ilvl = u32(idata + 0x2C)
            file_idx = s32(idata + 0x34)
        code = ""
        dt = u32(G_PDATATABLES)
        if dt and 0 <= txt < s32(dt + 0xCD8):
            base = u32(dt + 0xCD0)
            if base:
                rec = base + txt * 0x1A8
                code = mem(rec + 0x80, 4).decode("latin1", errors="replace").strip("\x00 ")
        return {
            "id": uid, "txt": txt, "code": code, "qual": qual,
            "flags": flags, "ilvl": ilvl, "fidx": file_idx,
        }

    def get_unit_stat_simple(u, sid, layer=0):
        """Read base or full stat list entry for quick HUD/tooltip context (best-effort)."""
        if not u:
            return 0
        sl = u32(u + 0x5C)
        if not sl:
            return 0
        # Full statlist on unit +0x5C: if flags & 0x80000000, full array is at +0x48/+0x4C, else base at +0x24/+0x28
        fl = u32(sl + 0x1C)
        if fl & 0x80000000:
            arr, n = u32(sl + 0x48), s16(sl + 0x4C)
        else:
            arr, n = u32(sl + 0x24), s16(sl + 0x28)
        if not arr or n <= 0 or n > 1024:
            return 0
        b = mem(arr, 8 * n)
        key = (sid << 16) | (layer & 0xFFFF)
        for i in range(n):
            k, v = struct.unpack_from("<Ii", b, 8 * i)
            if k == key:
                return v
        return 0

    def has_state(u, state_id):
        if not u:
            return 0
        sl = u32(u + 0x5C)
        if not sl:
            return 0
        # State bitmask on StatListEx +0x3C (6 x u32 = 192 states)
        word_idx = state_id >> 5
        if word_idx < 0 or word_idx >= 6:
            return 0
        return 1 if (u32(sl + 0x3C + word_idx * 4) & (1 << (state_id & 31))) else 0

    def automap_seeds():
        ptr = u32(G_AUTOMAP_SEEDS)
        if not ptr:
            return [0, 0]
        return list(struct.unpack("<2I", mem(ptr, 8)))

    class Bp(gdb.Breakpoint):
        def __init__(self, addr, fn, enabled=True):
            super().__init__("*0x%08X" % addr, internal=True)
            self.silent = True
            self.enabled = enabled
            self.fn = fn

        def stop(self):
            try:
                self.fn()
            except Exception as e:
                gdb.write("LOGERR client-ui 0x%08X %r\n" % (self.addr_val, e))
            return False

    def mk_bp(addr, fn, enabled=True):
        bp = Bp(addr, fn, enabled=enabled)
        bp.addr_val = addr
        return bp

    # State & dedup trackers
    seen_tt = set()
    seen_istat = set()
    seen_sdline = set()
    seen_sdhelper = set()
    seen_sddar = set()
    seen_kmvk = set()
    seen_wrect = set()
    seen_belthit = set()
    seen_invgrid = set()
    seen_amhud = {"n": 0}

    pend_istat = {}      # esp_frame -> dict
    pend_sdline = {}     # thread -> dict
    pend_amfind = {}     # thread -> dict
    pend_amtile = {}     # thread -> dict
    pend_amunit = {}     # thread -> dict
    pend_uican = {}      # thread -> dict
    pend_uiset = {}      # thread -> dict
    pend_uiclose = {}    # thread -> dict
    pend_belthit = {}    # thread -> dict
    pend_kmvk = {}       # thread -> dict
    pend_c2s = {}        # thread -> dict
    pend_s2c18 = {}      # thread -> bytes
    pend_s2c95 = {}      # thread -> bytes
    pend_s2c96 = {}      # thread -> bytes
    pend_reconcile = {}  # thread -> dict
    pend_smooth = {}     # thread -> dict
    pend_kminit = {}     # thread -> dict
    miss_steps = {}      # (uid, age) -> count

    counters = {
        "hud_orb": 0, "hud_stam": 0, "hud_xp": 0,
        "mirror": 0, "clt_step": 0, "c2s": 0, "smooth": 0,
    }
    last_hud_vals = {}

    def tid():
        t = gdb.selected_thread()
        return t.num if t else 0

    # =========================================================================
    # (a) TOOLTIPS (0009)
    # =========================================================================
    def on_ttdraw():
        caller = u32(reg("esp"))
        txt = read_utf16(reg("ecx"), 1024)
        if not txt:
            return
        if 0x0048DD90 <= caller <= 0x0048ED80:
            kind = "item_hover"
        elif 0x0048D1D0 <= caller <= 0x0048DB75:
            kind = "item_set"
        elif 0x0048CFF0 <= caller <= 0x0048D1C8:
            kind = "item_book"
        elif 0x004EEF00 <= caller <= 0x004EF408:
            kind = "skill_tree"
        elif 0x004EF410 <= caller <= 0x004EF98C:
            kind = "skill_speedbar"
        elif 0x004EF990 <= caller <= 0x004EFC15:
            kind = "skill_hud"
        elif 0x00498EA0 <= caller <= 0x00499040:
            kind = "hud_xp"
        else:
            kind = "other"
        key = (kind, caller, txt)
        if key in seen_tt:
            return
        seen_tt.add(key)
        d = {"kind": kind, "caller": "0x%08X" % caller, "text": txt}
        if kind.startswith("item_"):
            d["item"] = item_summary(u32(G_HOVER_ITEM))
        emit("TTDRAW", d)

    def on_istat_enter():
        sp = reg("esp")
        item_p = u32(sp + 0x04)
        sl_p = u32(sp + 0x08)
        sid = s32(sp + 0x0C)
        param = s32(sp + 0x10)
        raw_val = s32(sp + 0x14)
        out_p = reg("esi")
        it_sum = item_summary(item_p)
        key = (it_sum["code"] if it_sum else "", it_sum["qual"] if it_sum else 0, sid, param, raw_val)
        if key in seen_istat:
            return
        plr = u32(G_LOCAL_PLR)
        pend_istat[tid()] = {
            "key": key, "item": it_sum, "sid": sid, "param": param,
            "raw": raw_val, "out_p": out_p,
            "pcls": s32(plr + 0x04) if plr else -1,
            "plvl": get_unit_stat_simple(plr, 12, 0) if plr else 0,
            "eval": None, "dgrp_ret": None, "is_first": None,
        }

    def on_istat_mid():
        rec = pend_istat.get(tid())
        if not rec:
            return
        ebp = reg("ebp")
        rec["eval"] = sreg("edi")
        rec["dgrp_ret"] = sreg("eax")
        rec["is_first"] = s32(ebp + 0x18)

    def on_istat_ret():
        rec = pend_istat.pop(tid(), None)
        if not rec:
            return
        ret = sreg("eax")
        text = read_utf16(rec["out_p"], 256) if ret else ""
        seen_istat.add(rec["key"])
        emit("ITEMSTAT", {
            "item": rec["item"], "sid": rec["sid"], "param": rec["param"],
            "raw": rec["raw"], "eval": rec["eval"], "dgrp_ret": rec["dgrp_ret"],
            "is_first": rec["is_first"], "pcls": rec["pcls"], "plvl": rec["plvl"],
            "ret": ret, "text": text,
        })

    def on_sdline_mid():
        ebp = reg("ebp")
        sd_ptr = u32(ebp - 0x10)
        slot = s32(ebp + 0x18)
        skill_id = s32(ebp + 0x0C)
        slvl = s32(ebp + 0x10)
        out_p = u32(ebp - 0x14)
        calca = s32(ebp - 0x04)
        calcb = s32(ebp - 0x08)
        line_id = u8(sd_ptr + 0x42 + slot) if sd_ptr else 0
        ta = u16(sd_ptr + 0x54 + slot * 2) if sd_ptr else 0
        tb = u16(sd_ptr + 0x76 + slot * 2) if sd_ptr else 0
        key = (skill_id, slvl, slot, line_id, calca, calcb)
        if key in seen_sdline:
            return
        pend_sdline[tid()] = {
            "key": key, "skill": skill_id, "slvl": slvl, "slot": slot,
            "line": line_id, "ca": calca, "cb": calcb, "ta": ta, "tb": tb,
            "out_p": out_p,
        }

    def on_sdline_post():
        rec = pend_sdline.pop(tid(), None)
        if not rec:
            return
        ret = sreg("eax")
        text = read_utf16(rec["out_p"], 256) if ret else ""
        seen_sdline.add(rec["key"])
        emit("SDLINE", {
            "skill": rec["skill"], "slvl": rec["slvl"], "slot": rec["slot"],
            "line": rec["line"], "ca": rec["ca"], "cb": rec["cb"],
            "ta": rec["ta"], "tb": rec["tb"], "ret": ret, "text": text,
        })

    def on_sd_mana():
        sk_rec = reg("ecx")
        sp = reg("esp")
        skill_id = s32(sp + 0x04)
        slvl = s32(sp + 0x08)
        ca = s32(sp + 0x0C)
        key = ("mana", skill_id, slvl, ca)
        if key in seen_sdhelper:
            return
        seen_sdhelper.add(key)
        mana = u16(sk_rec + 0x18A) if sk_rec else 0
        lvlmana = u16(sk_rec + 0x18C) if sk_rec else 0
        manashift = u8(sk_rec + 0x188) if sk_rec else 0
        minmana = u16(sk_rec + 0x186) if sk_rec else 0
        emit("SDMANA", {
            "skill": skill_id, "slvl": slvl, "ca": ca,
            "mana": mana, "lvlmana": lvlmana, "manashift": manashift, "minmana": minmana,
        })

    def on_sd_dur():
        frames = sreg("ecx")
        str_id = sreg("edx")
        sp = reg("esp")
        bplus = s32(sp + 0x04)
        key = ("dur", frames, str_id, bplus)
        if key in seen_sdhelper:
            return
        seen_sdhelper.add(key)
        emit("SDDUR", {"frames": frames, "str_id": str_id, "bplus": bplus})

    def on_sd_rad_full():
        val = sreg("ecx")
        str_id = sreg("edx")
        key = ("rad_full", val, str_id)
        if key in seen_sdhelper:
            return
        seen_sdhelper.add(key)
        emit("SDRAD", {"kind": "full", "val": val, "str_id": str_id})

    def on_sd_rad_half():
        val = sreg("ecx")
        str_id = sreg("edx")
        key = ("rad_half", val, str_id)
        if key in seen_sdhelper:
            return
        seen_sdhelper.add(key)
        emit("SDRAD", {"kind": "half", "val": val, "str_id": str_id})

    def on_sd_char_dmg():
        plr = reg("ecx")
        sk = reg("edx")
        sk_id = s32(u32(sk) + 0x00) if sk and u32(sk) else -1
        key = ("dmg", sk_id)
        if key in seen_sddar:
            return
        seen_sddar.add(key)
        emit("SDDAM", {"plr": u32(plr + 0x0C) if plr else 0, "skill_ptr": sk})

    def on_sd_char_ar():
        plr = reg("ecx")
        is_left = sreg("edx")
        key = ("ar", is_left)
        if key in seen_sddar:
            return
        seen_sddar.add(key)
        emit("SDAR", {"plr": u32(plr + 0x0C) if plr else 0, "is_left": is_left})

    # =========================================================================
    # (b) AUTOMAP & .map / .ma* (0010)
    # =========================================================================
    def on_amfind_enter():
        lt = sreg("ecx")
        tt = sreg("edx")
        sp = reg("esp")
        style = s32(sp + 0x04)
        seq = s32(sp + 0x08)
        pseed = u32(G_AM_PSEED)
        lo, hi = struct.unpack("<2I", mem(pseed, 8)) if pseed else (0, 0)
        pend_amfind[tid()] = {"lt": lt, "tt": tt, "style": style, "seq": seq, "lo0": lo, "hi0": hi}

    def on_amfind_ret():
        rec = pend_amfind.pop(tid(), None)
        if not rec:
            return
        cel = sreg("eax")
        pseed = u32(G_AM_PSEED)
        lo1, hi1 = struct.unpack("<2I", mem(pseed, 8)) if pseed else (0, 0)
        rec["cel"] = cel
        rec["lo1"] = lo1
        rec["hi1"] = hi1
        emit("AMFIND", rec)

    def on_amtile_pre():
        node = reg("ecx")
        list_ptr = reg("edx")
        tile = reg("esi")
        room = reg("edi")
        lay = u32(G_AM_ACTIVE_LAYER)
        layer_id = s32(lay + 0x04) if lay else -1
        list_idx = -1
        if lay:
            for li, off in enumerate((0x08, 0x0C, 0x10, 0x14)):
                if list_ptr == lay + off:
                    list_idx = li
                    break
        mx = s32(room + 0x34) + s32(tile + 0x08) if (room and tile) else 0
        my = s32(room + 0x38) + s32(tile + 0x0C) if (room and tile) else 0
        orient = s32(tile + 0x1C) if tile else 0
        lvl_p = u32(room + 0x58) if room else 0
        lid = s32(lvl_p + 0x1D0) if lvl_p else -1
        cel = u16(node + 0x04) if node else 0
        cx = s16(node + 0x06) if node else 0
        cy = s16(node + 0x08) if node else 0
        pend_amtile[tid()] = {
            "lid": lid, "layer": layer_id, "list": list_idx,
            "mx": mx, "my": my, "orient": orient,
            "cel": cel, "x": cx, "y": cy,
        }

    def on_amtile_post():
        rec = pend_amtile.pop(tid(), None)
        if not rec:
            return
        rec["ins"] = sreg("eax")
        emit("AMTILE", rec)

    def on_amunit_pre():
        node = reg("ecx")
        list_ptr = reg("edx")
        unit = reg("ebx")
        lay = u32(G_AM_ACTIVE_LAYER)
        layer_id = s32(lay + 0x04) if lay else -1
        uinfo = unit_info(unit)
        cel = u16(node + 0x04) if node else 0
        cx = s16(node + 0x06) if node else 0
        cy = s16(node + 0x08) if node else 0
        pend_amunit[tid()] = {
            "layer": layer_id, "list": 2,
            "utype": uinfo["type"] if uinfo else -1,
            "ucls": uinfo["cls"] if uinfo else -1,
            "ix": uinfo["ix"] if uinfo else 0,
            "iy": uinfo["iy"] if uinfo else 0,
            "cel": cel, "x": cx, "y": cy,
        }

    def on_amunit_post():
        rec = pend_amunit.pop(tid(), None)
        if not rec:
            return
        rec["ins"] = sreg("eax")
        emit("AMUNIT", rec)

    def on_amreveal_trigger():
        # At 0x004590B5: eax = oct_dist >= 80; edi = cur_ix, esi = cur_iy; old anchor still in globals!
        lay = u32(G_AM_ACTIVE_LAYER)
        emit("AMREVEAL", {
            "layer": s32(lay + 0x04) if lay else -1,
            "ax": s32(G_AM_ANCHOR_X), "ay": s32(G_AM_ANCHOR_Y),
            "ix": sreg("edi"), "iy": sreg("esi"), "dist": sreg("eax"),
        })

    def on_am_open():
        emit("AMOPEN", {"seeds": automap_seeds()})

    def on_am_save():
        lay = u32(G_AM_ACTIVE_LAYER)
        emit("AMSAVE", {
            "layer": s32(lay + 0x04) if lay else -1,
            "seeds": automap_seeds(),
        })

    def on_am_load_hdr():
        ebp = reg("ebp")
        emit("AMLOAD", {
            "next_off": u32(ebp - 0x20),
            "layer": u32(ebp - 0x4C),
            "extra_dc6": u32(ebp - 0x48),
            "act_misc_seed": u32(ebp - 0x44),
            "sizes": [u32(ebp - 0x40), u32(ebp - 0x3C), u32(ebp - 0x38), u32(ebp - 0x34)],
            "cur_seeds": automap_seeds(),
        })

    def on_am_switch():
        lay = u32(G_AM_ACTIVE_LAYER)
        emit("AMSWITCH", {
            "from_layer": s32(lay + 0x04) if lay else -1,
            "to_layer": sreg("edi"),
        })

    def on_am_shutdown():
        lay = u32(G_AM_ACTIVE_LAYER)
        emit("AMSHUT", {
            "layer": s32(lay + 0x04) if lay else -1,
            "seeds": automap_seeds(),
        })

    def on_am_hud():
        if seen_amhud["n"] >= 3:
            return
        seen_amhud["n"] += 1
        emit("AMHUD", {"scale_div": s32(G_AUTOMAP_SCALE_DIV)})

    # =========================================================================
    # (c) UI PANELS, HUD, BELT, INVENTORY & KEYMAP (0011)
    # =========================================================================
    def on_kminit_enter():
        pend_kminit[tid()] = {"char_ok": None, "def_ok": None, "saved_def": False}

    def on_kminit_char_ret():
        rec = pend_kminit.get(tid())
        if rec is not None:
            rec["char_ok"] = sreg("eax")

    def on_kminit_def_ret():
        rec = pend_kminit.get(tid())
        if rec is not None:
            rec["def_ok"] = sreg("eax")

    def on_kminit_savedef():
        rec = pend_kminit.get(tid())
        if rec is not None:
            rec["saved_def"] = True

    def on_kminit_sync():
        rec = pend_kminit.pop(tid(), {"char_ok": None, "def_ok": None, "saved_def": False})
        cbs = [u32(a) for a in G_MOUSE_CB_ADDRS]
        # Snapshot first 6 + last 4 key bindings to verify table content
        raw = mem(G_KEY_BINDINGS, 114 * 10)
        recs = [list(struct.unpack_from("<IHI", raw, i * 10)) for i in range(114)]
        emit("KMINIT", {
            "char_ok": rec["char_ok"], "def_ok": rec["def_ok"],
            "saved_def": rec["saved_def"], "mouse_cbs": cbs,
            "n_recs": len(recs), "sample_tail": recs[-4:],
        })

    def on_kmvk_enter():
        act = sreg("ecx")
        slot = sreg("edx")
        key = (act, slot)
        if key in seen_kmvk:
            return
        pend_kmvk[tid()] = {"key": key, "act": act, "slot": slot}

    def on_kmvk_ret():
        rec = pend_kmvk.pop(tid(), None)
        if not rec:
            return
        vk = reg("eax") & 0xFFFF
        seen_kmvk.add(rec["key"])
        emit("KMGETVK", {"act": rec["act"], "slot": rec["slot"], "vk": vk})

    def on_km_keydown():
        msg_p = u32(reg("esp") + 0x04)
        if not msg_p:
            return
        vk = u32(msg_p + 0x08)
        lparam = u32(msg_p + 0x0C)
        if lparam & 0x40000000:
            return
        emit("KMKEY", {"vk": vk, "lparam": lparam})

    def on_uican_enter():
        panel = sreg("edi")
        mode = sreg("eax")
        pend_uican[tid()] = {
            "panel": panel, "mode": mode,
            "open": open_panels_list(),
            "modal": u32(G_UI_MODAL_BOX),
            "npc": u8(G_NPC_ACTIVE),
        }

    def on_uican_ret():
        rec = pend_uican.pop(tid(), None)
        if not rec:
            return
        rec["ret"] = sreg("eax")
        emit("UICAN", rec)

    def on_uiset_enter():
        panel = sreg("ecx")
        mode = sreg("edx")
        move_mouse = s32(reg("esp") + 0x04)
        pend_uiset.setdefault(tid(), []).append({
            "panel": panel, "mode": mode, "mm": move_mouse,
            "open0": open_panels_list(),
        })

    def on_uiset_ret():
        stk = pend_uiset.get(tid())
        if not stk:
            return
        rec = stk.pop()
        rec["open1"] = open_panels_list()
        rec["pm"] = s32(G_PANEL_MODE)
        rec["shiftx"] = s32(G_PANEL_SHIFT_X)
        rec["invres"] = s32(G_INV_RES_SET)
        rec["w"] = s32(G_SCREEN_W)
        rec["h"] = s32(G_SCREEN_H)
        rec["ret"] = sreg("eax")
        emit("UISET", rec)

    def on_uiclose_enter():
        pend_uiclose[tid()] = {
            "inc_am": sreg("ecx"), "mm": sreg("edx"),
            "open0": open_panels_list(),
        }

    def on_uiclose_ret():
        rec = pend_uiclose.pop(tid(), None)
        if not rec:
            return
        rec["open1"] = open_panels_list()
        rec["ret"] = sreg("eax")
        emit("UICLOSE", rec)

    def on_uiwrect():
        op = tuple(open_panels_list())
        w = s32(G_SCREEN_W)
        key = (w, op)
        if key in seen_wrect:
            return
        seen_wrect.add(key)
        # We read inputs now; check directly in model + we can read ret on next instruction if needed,
        # OR log the actual rect from a ret bp. Let's capture entry+ret!
        out_p = reg("ecx")
        pend_wrect[tid()] = {"w": w, "open": list(op), "out_p": out_p}

    pend_wrect = {}

    def on_uiwrect_ret():
        rec = pend_wrect.pop(tid(), None)
        if not rec:
            return
        r = list(struct.unpack("<4i", mem(rec["out_p"], 16)))
        emit("UIWRECT", {"w": rec["w"], "open": rec["open"], "ret": sreg("eax"), "rect": r})

    # HUD gauges: capture exact disp & max right after HudSmoothStat + GetMax*, then emit at draw call on value change
    hud_cur = {"life": None, "mana": None, "stam": None}

    def on_hud_life_mid():
        hud_cur["life"] = (sreg("esi"), sreg("eax"))

    def on_hud_life():
        # At 0x004970CE: call 0x4F64E0(gfxData=[esp], x=[esp+4], y=[esp+8], 0, fill=[esp+16], 5)
        sp = reg("esp")
        gfx_p = u32(sp)
        fill = s32(sp + 16)
        cel = s32(gfx_p + 0x08) if gfx_p else -1
        plr = u32(G_LOCAL_PLR)
        if not plr or not hud_cur["life"]:
            return
        disp_hp, max_hp = hud_cur["life"]
        cur_hp = get_unit_stat_simple(plr, 6, 0)
        poison = has_state(plr, 2)
        hpot = has_state(plr, 100)
        pmode = s32(plr + 0x10)
        # Emit on fill/state change (and first 12 smoothing steps) so later potion drinks are always captured
        key = (fill, cel, poison, hpot, pmode)
        skey = (disp_hp, max_hp, fill, cel, poison, hpot, pmode)
        if last_hud_vals.get("life_s") == skey:
            return
        if last_hud_vals.get("life") == key and counters["hud_orb"] >= 15:
            return
        last_hud_vals["life"] = key
        last_hud_vals["life_s"] = skey
        counters["hud_orb"] += 1
        emit("HUDLIFE", {
            "disp": disp_hp, "cur": cur_hp, "max": max_hp,
            "fill": fill, "cel": cel, "poison": poison, "hpot": hpot, "mode": pmode,
        })

    def on_hud_mana_mid():
        hud_cur["mana"] = (sreg("esi"), sreg("eax"))

    def on_hud_mana():
        # At 0x00497212: call 0x4F64E0(..., fill=[esp+16], 5)
        sp = reg("esp")
        fill = s32(sp + 16)
        plr = u32(G_LOCAL_PLR)
        if not plr or not hud_cur["mana"]:
            return
        disp_mp, max_mp = hud_cur["mana"]
        cur_mp = get_unit_stat_simple(plr, 8, 0)
        mpot = has_state(plr, 106)
        key = (fill, mpot)
        skey = (disp_mp, max_mp, fill, mpot)
        if last_hud_vals.get("mana_s") == skey:
            return
        if last_hud_vals.get("mana") == key and counters["hud_orb"] >= 30:
            return
        last_hud_vals["mana"] = key
        last_hud_vals["mana_s"] = skey
        counters["hud_orb"] += 1
        emit("HUDMANA", {
            "disp": disp_mp, "cur": cur_mp, "max": max_mp, "fill": fill, "mpot": mpot,
        })

    def on_hud_stam_mid():
        hud_cur["stam"] = [s32(reg("ebp") - 4), sreg("eax"), 0]

    def on_hud_stam_blue():
        if hud_cur["stam"] is not None:
            hud_cur["stam"][2] = 1 if sreg("eax") else 0

    def on_hud_stam():
        # At 0x0049767F: call 0x46EFD0; stack: [esp]=fill, [esp+4]=18, [esp+8]=color, [esp+12]=2
        sp = reg("esp")
        fill = s32(sp)
        color = u32(sp + 8)
        plr = u32(G_LOCAL_PLR)
        if not plr or not hud_cur["stam"]:
            return
        disp_st, max_st, sblue = hud_cur["stam"]
        cur_st = get_unit_stat_simple(plr, 10, 0)
        pal = [u8(0x007BEFBA), u8(0x007BEFBB), u8(0x007BEFE4)]  # [red, gold, blue]
        key = (disp_st, max_st, fill, color, sblue)
        if last_hud_vals.get("stam") == key or counters["hud_stam"] >= 40:
            return
        last_hud_vals["stam"] = key
        counters["hud_stam"] += 1
        emit("HUDSTAM", {
            "disp": disp_st, "cur": cur_st, "max": max_st, "sblue": sblue,
            "fill": fill, "color": color, "pal": pal,
        })

    def on_hud_xp():
        # At 0x00499019: call DrvDrawLine(x0=[esp], y0=[esp+4], x1=[esp+8], y1=[esp+12], 0xff, 0xff)
        sp = reg("esp")
        x0, y0, x1, y1 = struct.unpack("<4i", mem(sp, 16))
        plr = u32(G_LOCAL_PLR)
        if not plr:
            return
        cls = s32(plr + 0x04)
        cur_lv = get_unit_stat_simple(plr, 12, 0)
        cur_xp = get_unit_stat_simple(plr, 13, 0) & 0xFFFFFFFF
        key = (cls, cur_lv, cur_xp, x0, x1)
        if last_hud_vals.get("xp") == key or counters["hud_xp"] >= 10:
            return
        last_hud_vals["xp"] = key
        counters["hud_xp"] += 1
        emit("HUDXP", {
            "cls": cls, "lv": cur_lv, "xp": cur_xp,
            "x0": x0, "y0": y0, "x1": x1, "y1": y1, "fill": x1 - x0,
            "w": s32(G_SCREEN_W), "h": s32(G_SCREEN_H),
        })

    def on_belthit_enter():
        mx = sreg("edi")
        my = s32(reg("esp") + 0x04)
        res = s32(G_INV_RES_SET)
        btype = s32(G_CUR_BELT_TYPE)
        key = (mx, my, res, btype)
        if key in seen_belthit or len(seen_belthit) >= 30:
            return
        pend_belthit[tid()] = {"key": key, "mx": mx, "my": my, "res": res, "btype": btype}

    def on_belthit_ret():
        rec = pend_belthit.pop(tid(), None)
        if not rec:
            return
        seen_belthit.add(rec["key"])
        emit("BELTHIT", {
            "mx": rec["mx"], "my": rec["my"], "res": rec["res"],
            "btype": rec["btype"], "ret": sreg("eax"),
        })

    def on_belt_use():
        emit("BELTUSE", {"slot_arg": sreg("eax"), "ecx": reg("ecx")})

    def on_spdbar_sel():
        emit("SPDBAR", {"slot": sreg("ecx")})

    def on_c2s_enter():
        ln = sreg("edi")
        buf = u32(reg("esp") + 0x04)
        if ln <= 0 or ln > 256 or not buf:
            return
        raw = mem(buf, ln)
        pend_c2s[tid()] = {"len": ln, "op": raw[0], "hex": raw.hex()}

    def on_c2s_sent():
        rec = pend_c2s.pop(tid(), None)
        if not rec or counters["c2s"] >= 200:
            return
        counters["c2s"] += 1
        rec["sent"] = 1
        emit("C2S", rec)

    def on_c2s_ret():
        rec = pend_c2s.pop(tid(), None)
        if not rec or counters["c2s"] >= 200:
            return
        counters["c2s"] += 1
        rec["sent"] = 0
        emit("C2S", rec)

    # =========================================================================
    # (d) CLIENT PREDICTION & S2C 0x18 / 0x95 / 0x96 / 0x15 (0012)
    # =========================================================================
    def on_mirror():
        u = reg("ecx")
        plr = u32(G_LOCAL_PLR)
        if not u or u != plr:
            return
        if counters["mirror"] >= 60:
            return
        uinfo = unit_info(u)
        if uinfo["mode"] in (2, 3, 6) or counters["mirror"] < 5:
            counters["mirror"] += 1
            emit("MIRROR", {
                "gmode": s32(G_GAME_MODE), "frame_ms": s32(G_CLIENT_FRAME_MS),
                "step_fac": s32(G_CLT_STEP_FACTOR),
                "plr": uinfo,
            })

    def on_clt_step():
        u = reg("ecx")
        plr = u32(G_LOCAL_PLR)
        if not u or u != plr or counters["clt_step"] >= 60:
            return
        counters["clt_step"] += 1
        emit("CLTSTEP", {
            "gmode": s32(G_GAME_MODE), "step_fac": s32(G_CLT_STEP_FACTOR),
            "plr": unit_info(u),
        })

    def on_cltmiss01_step():
        # At 0x004D31C0: call 0x00650840 (PathStep(esi=missile, eax=stepFactor))
        m = reg("esi")
        if not m:
            return
        uid = u32(m + 0x0C)
        cls = s32(m + 0x04)
        # Missile age/remaining frames: let's read path +0x00/0x04 and missile data +0x14 -> +0x1C?
        # Even better: at 0x4d3142 call 0x64a380 reads remaining frames from unit+0x54 (or path)!
        # Let's read unit+0x54 (s32) or just count hits per client frame using G_TICK/frame!
        mdata = u32(m + 0x14)
        p = u32(m + 0x2C)
        x_fp, y_fp = (s32(p), s32(p + 4)) if p else (0, 0)
        # Track step count within same CltMissDo01Linear call (stack frame ebp)!
        ebp = reg("ebp")
        key = (uid, ebp)
        miss_steps[key] = miss_steps.get(key, 0) + 1
        if len(miss_steps) <= 60:
            emit("CLTMISS01", {
                "uid": uid, "cls": cls, "gmode": s32(G_GAME_MODE),
                "step_n": miss_steps[key], "x_fp": x_fp, "y_fp": y_fp,
                "is_local_owner": s32(ebp - 0x08),
            })

    def on_s2c18_enter():
        buf = reg("ecx")
        if buf:
            pend_s2c18[tid()] = mem(buf, 15)

    def on_s2c18_unpacked():
        raw = pend_s2c18.pop(tid(), None)
        if raw is None:
            return
        ebp = reg("ebp")
        out = mem(ebp - 0x10, 16)
        emit("S2C18", {"raw": raw.hex(), "out": out.hex()})

    def on_s2c95_enter():
        buf = reg("ecx")
        if buf:
            pend_s2c95[tid()] = mem(buf, 13)

    def on_s2c95_unpacked():
        raw = pend_s2c95.pop(tid(), None)
        if raw is None:
            return
        ebp = reg("ebp")
        out = mem(ebp - 0x10, 16)
        emit("S2C95", {"raw": raw.hex(), "out": out.hex()})

    def on_s2c96_enter():
        buf = reg("ecx")
        if buf:
            pend_s2c96[tid()] = mem(buf, 9)

    def on_s2c96_unpacked():
        raw = pend_s2c96.pop(tid(), None)
        if raw is None:
            return
        ebp = reg("ebp")
        out = mem(ebp - 0x0C, 12)
        emit("S2C96", {"raw": raw.hex(), "out": out.hex()})

    def on_reconcile_enter():
        u = reg("ecx")
        srv_x = reg("edx") & 0xFFFF
        sp = reg("esp")
        srv_y = u16(sp + 0x04)
        rec_mode = s32(sp + 0x08)
        pred_x = s32(sp + 0x0C)
        pred_y = s32(sp + 0x10)
        plr = u32(G_LOCAL_PLR)
        uinfo = unit_info(u)
        pend_reconcile[tid()] = {
            "is_local": 1 if (u and u == plr) else 0,
            "utype": uinfo["type"] if uinfo else -1,
            "uid": uinfo["id"] if uinfo else 0,
            "mode": uinfo["mode"] if uinfo else -1,
            "cur_x": uinfo["sx"] if uinfo else 0,
            "cur_y": uinfo["sy"] if uinfo else 0,
            "srv_x": srv_x, "srv_y": srv_y,
            "rec_mode": rec_mode, "pred_x": pred_x, "pred_y": pred_y,
            "ping": s32(G_CLIENT_PING), "action": "accept",
        }

    def on_reconcile_c5f():
        rec = pend_reconcile.get(tid())
        if rec:
            rec["action"] = "c2s_5f"

    def on_reconcile_rsnap():
        rec = pend_reconcile.get(tid())
        if rec:
            rec["action"] = "remote_snap"

    def on_reconcile_msnap():
        rec = pend_reconcile.get(tid())
        if rec:
            rec["action"] = "mon_snap"

    def on_reconcile_ret():
        rec = pend_reconcile.pop(tid(), None)
        if not rec:
            return
        emit("RECONCILE", rec)

    def on_s2c15():
        buf = reg("ecx")
        if not buf:
            return
        raw = mem(buf, 11)
        ut = raw[1]
        uid, sx, sy, snap = struct.unpack_from("<IHHB", raw, 2)
        emit("S2C15", {
            "raw": raw.hex(), "utype": ut, "uid": uid,
            "sx": sx, "sy": sy, "snap": snap,
        })

    def on_setpos():
        u = reg("ecx")
        sx = reg("edx") & 0xFFFF
        sp = reg("esp")
        sy = u16(sp + 0x04)
        snap = u32(sp + 0x08)
        plr = u32(G_LOCAL_PLR)
        if u and u == plr:
            emit("SETPOS", {"uid": u32(u + 0x0C), "sx": sx, "sy": sy, "snap": snap})

    def on_fadein():
        emit("FADEIN500", {"plr": u32(G_LOCAL_PLR)})

    # =========================================================================
    # Arm all breakpoints
    # =========================================================================
    # (a) Tooltips
    mk_bp(0x00502280, on_ttdraw)
    mk_bp(0x004E4D80, on_istat_enter)
    mk_bp(0x004E4DED, on_istat_mid)
    for r in (0x004E4DB7, 0x004E5967, 0x004E5993, 0x004E599D):
        mk_bp(r, on_istat_ret)
    mk_bp(0x004EDF22, on_sdline_mid)
    for r in (0x004EF041, 0x004EF09B, 0x004EF12D, 0x004EF20B,
              0x004EF52B, 0x004EF587, 0x004EF67D, 0x004EFA5D):
        mk_bp(r, on_sdline_post)
    mk_bp(0x004E85C0, on_sd_mana)
    mk_bp(0x004EDB30, on_sd_dur)
    mk_bp(0x004E82A0, on_sd_rad_full)
    mk_bp(0x004E83E0, on_sd_rad_half)
    mk_bp(0x004ED570, on_sd_char_dmg)
    mk_bp(0x004EDA80, on_sd_char_ar)

    # (b) Automap
    mk_bp(0x0061FFF0, on_amfind_enter)
    for r in (0x00620005, 0x0062009D, 0x006200C7):
        mk_bp(r, on_amfind_ret)
    mk_bp(0x00457E00, on_amtile_pre)
    mk_bp(0x00457E05, on_amtile_post)
    mk_bp(0x00457F00, on_amunit_pre)
    mk_bp(0x00457F05, on_amunit_post)
    mk_bp(0x004590B5, on_amreveal_trigger)
    mk_bp(0x00457F40, on_am_open)
    mk_bp(0x004584C0, on_am_save)
    mk_bp(0x004588B0, on_am_load_hdr)
    mk_bp(0x00458D40, on_am_switch)
    mk_bp(0x0045A5C0, on_am_shutdown)
    mk_bp(0x0045AD60, on_am_hud)

    # (c) UI Panels, HUD & Keymap
    mk_bp(0x0046AAE0, on_kminit_enter)
    mk_bp(0x0046AAFA, on_kminit_char_ret)
    mk_bp(0x0046AC33, on_kminit_def_ret)
    mk_bp(0x0046AC65, on_kminit_savedef)
    mk_bp(0x0046962F, on_kminit_sync)
    mk_bp(0x00469AA0, on_kmvk_enter)
    for r in (0x00469AC3, 0x00469AD0):
        mk_bp(r, on_kmvk_ret)
    mk_bp(0x0046A840, on_km_keydown)
    mk_bp(0x00453910, on_uican_enter)
    mk_bp(0x004539DE, on_uican_ret)
    mk_bp(0x00453A68, on_uican_ret)
    mk_bp(0x00455F20, on_uiset_enter)
    for r in (0x004560A1, 0x004560BD, 0x004560D6, 0x0045617E, 0x004561C9,
              0x004561E5, 0x00456247, 0x0045628A, 0x004562AB, 0x004562B6):
        mk_bp(r, on_uiset_ret)
    mk_bp(0x00456300, on_uiclose_enter)
    mk_bp(0x004564E6, on_uiclose_ret)
    mk_bp(0x00454880, on_uiwrect)
    mk_bp(0x0045495E, on_uiwrect_ret)
    mk_bp(0x00454961, on_uiwrect_ret)
    mk_bp(0x00496FA1, on_hud_life_mid)
    mk_bp(0x004970CE, on_hud_life)
    mk_bp(0x00497131, on_hud_mana_mid)
    mk_bp(0x00497212, on_hud_mana)
    mk_bp(0x004975D6, on_hud_stam_mid)
    mk_bp(0x00497634, on_hud_stam_blue)
    mk_bp(0x0049767F, on_hud_stam)
    mk_bp(0x00499019, on_hud_xp)
    mk_bp(0x004987E0, on_belthit_enter)
    mk_bp(0x00498857, on_belthit_ret)
    mk_bp(0x00498861, on_belthit_ret)
    mk_bp(0x00498A90, on_belt_use)
    mk_bp(0x004AA030, on_spdbar_sel)
    mk_bp(0x00478350, on_c2s_enter)
    mk_bp(0x00478525, on_c2s_sent)
    mk_bp(0x00478540, on_c2s_ret)

    # (d) Prediction & S2C
    mk_bp(0x00465070, on_mirror)
    mk_bp(0x004807C0, on_clt_step)
    mk_bp(0x004D31C0, on_cltmiss01_step)
    mk_bp(0x0045D9B0, on_s2c18_enter)
    mk_bp(0x0045D9C1, on_s2c18_unpacked)
    mk_bp(0x0045DB20, on_s2c95_enter)
    mk_bp(0x0045DB31, on_s2c95_unpacked)
    mk_bp(0x0045DC50, on_s2c96_enter)
    mk_bp(0x0045DC61, on_s2c96_unpacked)
    mk_bp(0x004804E0, on_reconcile_enter)
    mk_bp(0x0048071D, on_reconcile_c5f)
    mk_bp(0x00480739, on_reconcile_rsnap)
    mk_bp(0x00480751, on_reconcile_msnap)
    for r in (0x00480728, 0x00480744, 0x0048075C):
        mk_bp(r, on_reconcile_ret)
    mk_bp(0x0045D160, on_s2c15)
    mk_bp(0x004654C0, on_setpos)
    mk_bp(0x004DBFE0, on_fadein)

    emit("RDY", {"logger": "client-ui", "v": 3})


_client_ui_main()
