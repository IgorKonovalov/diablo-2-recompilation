# Read-only gdb Python logger for Plan 0079 Phase 3 (isometric renderer, draw order, wall/roof fade, lighting).
# Sourced by tools/gdb/client-renderer.gdb after tools/gdb/pilot.py.
# Never mutates game memory or registers (ADR-0003); toggles only GDB's own breakpoint .enabled flags to keep
# full-speed gameplay between burst-captured frames.
# Addresses refer to pinned Game.exe (image base 0x00400000).
import base64
import json
import struct
import zlib

import gdb


def _renderer_main():
    inf = gdb.selected_inferior()

    # Global data addresses (docs/findings/client/0007, 0008; re/symbols.csv)
    G_SCREEN_W = 0x0071146C
    G_SCREEN_H = 0x00711470
    G_USE_RGB_LIGHT = 0x00712B8C
    G_RENDER_MODE = 0x00712CCC
    G_WALL_CUTAWAY_MODE = 0x0072A968
    G_PERSP_USER = 0x0072DA48
    G_PERSP_LEVEL = 0x0072DA4C
    G_LOW_QUALITY = 0x0072DA50
    G_CLIENT_ACT = 0x007A0634
    G_VIEW_CTX_PTR = 0x007A0640
    G_CAM_Y = 0x007A5208
    G_CAM_X = 0x007A520C
    G_PANEL_MODE = 0x007A5210
    G_PANEL_SHIFT_X = 0x007A5214
    G_VIEW_H = 0x007A521C
    G_VIEW_W = 0x007A5220
    G_LOCAL_PLR = 0x007A6A70
    G_LIGHT_MIN_X = 0x007B0A54
    G_LIGHT_MIN_Y = 0x007B0A58
    G_LIGHT_GRID = 0x007B0E68
    G_LIGHT_LIST_HEAD = 0x007B5668
    G_PLAYER_TILE_X = 0x007C8A08
    G_PLAYER_REGION_ID = 0x007C8A0C
    G_PLAYER_TILE_Y = 0x007C8A10
    G_GFX_BACKEND_ID = 0x007C8CB0
    G_GFX_VTABLE = 0x007C8CC0

    def mem(a, n):
        return bytes(inf.read_memory(a, n))

    def u8(a):
        return mem(a, 1)[0]

    def u16(a):
        return struct.unpack("<H", mem(a, 2))[0]

    def u32(a):
        return struct.unpack("<I", mem(a, 4))[0]

    def s32(a):
        return struct.unpack("<i", mem(a, 4))[0]

    def reg(n):
        return int(gdb.parse_and_eval("$" + n)) & 0xFFFFFFFF

    def sreg(n):
        v = reg(n)
        return v - 0x100000000 if (v & 0x80000000) else v

    def emit(tag, d):
        gdb.write("%s %s\n" % (tag, json.dumps(d, separators=(",", ":"))))

    def zb64(raw):
        return base64.b64encode(zlib.compress(raw, 6)).decode("ascii")

    def level_of_room(room):
        if not room:
            return None
        dr = u32(room + 0x10)
        if not dr:
            return None
        lv = u32(dr + 0x58)
        return s32(lv + 0x1D0) if lv else None

    def unit_pos_and_iso(u):
        utype = u32(u)
        uid = u32(u + 0x0C)
        p = u32(u + 0x2C)
        if not p:
            return utype, uid, 0, 0, 0, 0, 0, 0, 0
        if utype in (2, 4, 5):
            sx, sy = s32(p + 0x0C), s32(p + 0x10)
            x_fp, y_fp = sx << 16, sy << 16
            ix, iy = s32(p + 0x04), s32(p + 0x08)
            room = u32(p + 0x00)
        else:
            x_fp, y_fp = s32(p + 0x00), s32(p + 0x04)
            sx, sy = (x_fp >> 16) & 0xFFFF, (y_fp >> 16) & 0xFFFF
            ix, iy = s32(p + 0x08), s32(p + 0x0C)
            room = u32(p + 0x1C)
        return utype, uid, x_fp, y_fp, sx, sy, ix, iy, room

    def read_plr_summary():
        plr = u32(G_LOCAL_PLR)
        if not plr:
            return None
        utype, uid, x_fp, y_fp, sx, sy, ix, iy, room = unit_pos_and_iso(plr)
        return {
            "id": uid,
            "x_fp": x_fp,
            "y_fp": y_fp,
            "sx": sx,
            "sy": sy,
            "iso_x": ix,
            "iso_y": iy,
            "lid": level_of_room(room),
            "ptx": s32(G_PLAYER_TILE_X),
            "pty": s32(G_PLAYER_TILE_Y),
            "preg": s32(G_PLAYER_REGION_ID),
        }

    def read_rstate(vc=0):
        if not vc:
            vc = u32(G_VIEW_CTX_PTR)
        d = {
            "rmode": s32(G_RENDER_MODE),
            "bid": s32(G_GFX_BACKEND_ID),
            "vtbl": u32(G_GFX_VTABLE),
            "pu": s32(G_PERSP_USER),
            "pl": s32(G_PERSP_LEVEL),
            "lq": s32(G_LOW_QUALITY),
            "sw": s32(G_SCREEN_W),
            "sh": s32(G_SCREEN_H),
            "vw": s32(G_VIEW_W),
            "vh": s32(G_VIEW_H),
            "pm": s32(G_PANEL_MODE),
            "psx": s32(G_PANEL_SHIFT_X),
            "cx": s32(G_CAM_X),
            "cy": s32(G_CAM_Y),
            "plr": read_plr_summary(),
        }
        if vc:
            d["vrect"] = list(struct.unpack("<4i", mem(vc + 0x04, 16)))
            d["crect"] = list(struct.unpack("<4i", mem(vc + 0x14, 16)))
            d["vcam"] = list(struct.unpack("<2i", mem(vc + 0x24, 8)))
            d["pmask"] = u32(vc + 0x38)
            d["ncnt"] = u32(vc + 0xEA9C)
            d["gorg"] = list(struct.unpack("<2i", mem(vc + 0xEAA0, 8)))
            d["gdim"] = s32(vc + 0xEAB0)
            d["goffy"] = s32(vc + 0xEAB4)
            d["gspany"] = s32(vc + 0xEAB8)
        return d

    def read_unit_list(room):
        head = u32(room + 0x74)
        out = []
        cur = head
        seen = set()
        while cur and len(out) < 64 and cur not in seen:
            seen.add(cur)
            utype = u32(cur)
            uid = u32(cur + 0x0C)
            p = u32(cur + 0x2C)
            if p:
                iy = s32(p + 0x08) if utype in (2, 4, 5) else s32(p + 0x0C)
            else:
                iy = 0
            out.append([uid, utype, iy])
            cur = u32(cur + 0xE8)
        return out

    def read_lights():
        out = []
        cur = u32(G_LIGHT_LIST_HEAD)
        seen = set()
        while cur and len(out) < 128 and cur not in seen:
            seen.add(cur)
            raw = mem(cur, 0x34)
            utype, uid = struct.unpack_from("<ii", raw, 0x00)
            clt_only = raw[0x08]
            ltype, lx, ly, cur_r, tgt_r, dead = struct.unpack_from("<iiiiii", raw, 0x0C)
            li, lr, lg, lb = raw[0x24], raw[0x25], raw[0x26], raw[0x27]
            nxt, los_valid, extra = struct.unpack_from("<III", raw, 0x28)
            out.append({
                "ut": utype, "uid": uid, "clt": clt_only, "lt": ltype,
                "x8": lx, "y8": ly, "cr": cur_r, "tr": tgt_r, "dead": dead,
                "i": li, "r": lr, "g": lg, "b": lb, "lv": los_valid, "ex": 1 if extra else 0,
            })
            cur = nxt
        return out

    def read_act_clock():
        act = u32(G_CLIENT_ACT)
        if not act:
            return None
        env = u32(act + 0x04)
        if not env:
            return None
        ai = u32(env + 0x0C)
        ar, ag, ab = mem(env + 0x18, 3)
        return {"i": ai, "r": ar, "g": ag, "b": ab}

    class Bp(gdb.Breakpoint):
        def __init__(self, addr, fn, enabled=True):
            super().__init__("*0x%08X" % addr, internal=True)
            self.silent = True
            self.fn = fn
            self.enabled = enabled

        def stop(self):
            try:
                self.fn()
            except Exception as e:
                gdb.write("LOGERR renderer %r\n" % (e,))
            return False

    st = {
        "frame_no": 0,
        "last_key": None,
        "burst_frame": False,
        "burst_blits": False,
        "burst_count": 0,
        "burst_by_lid": {},
        "last_burst_frame": -999,
        "last_burst_pos": None,
        "force_burst": False,
        "cur_pass": None,
        "passes": [],
        "blits": [],
        "pm3_logged": 0,
        "pick_logged": 0,
        "pick_pend": None,
        "sort_logged": 0,
        "sort_pend": None,
        "proj_counts": {},
        "proj_pend": {},
        "wcut_count": 0,
        "wcut_pend": None,
        "seen_pops": set(),
        "roof_snap_pend": None,
        "roof_snap_logged": 0,
        "wall_snap_pend": None,
        "wall_snap_logged": 0,
        "mat_pend": None,
        "mat_seen": set(),
        "mat_logged": 0,
        "lstat_pend": None,
        "light_ticks": 0,
        "light_snaps": 0,
        "light_last_pos": None,
        "light_last_lid": None,
        "light_active": False,
        "light_amb_rooms": [],
        "light_amb_pend": None,
        "light_amb_grid": None,
        "light_qual": None,
        "laccum_count": 0,
        "laccum_total": 0,
        "laccum_pend": None,
        "lcircle_count": 0,
        "lcircle_pend": None,
        "lsample_count": 0,
        "lsample_total": 0,
        "lsample_pend": None,
    }

    burst_bps = []
    pass_bps = []
    blit_bps = []
    light_detail_bps = []

    def set_group(bps, flag):
        for bp in bps:
            bp.enabled = flag

    # --- Panel mode & PM3 skip ---
    def on_panel_ret():
        vc = u32(G_VIEW_CTX_PTR)
        emit("PANEL", {
            "pm": s32(G_PANEL_MODE),
            "sw": s32(G_SCREEN_W),
            "sh": s32(G_SCREEN_H),
            "vw": s32(G_VIEW_W),
            "vh": s32(G_VIEW_H),
            "psx": s32(G_PANEL_SHIFT_X),
            "vrect": list(struct.unpack("<4i", mem(vc + 0x04, 16))) if vc else None,
            "crect": list(struct.unpack("<4i", mem(vc + 0x14, 16))) if vc else None,
        })
        st["force_burst"] = True

    for addr in (0x0045AF29, 0x0045AF43, 0x0045AF5B, 0x0045AF74):
        Bp(addr, on_panel_ret)

    def on_crf_panel_check():
        pm = s32(G_PANEL_MODE)
        if pm == 3 and st["pm3_logged"] < 6:
            st["pm3_logged"] += 1
            emit("PM3", {"frame": st["frame_no"], "pm": pm, "eax": reg("eax"), "psx": s32(G_PANEL_SHIFT_X)})

    Bp(0x0044CAED, on_crf_panel_check)

    # --- ScreenToWorldPick ---
    def on_pick_in():
        if st["pick_logged"] >= 60:
            bp_pick_in.enabled = False
            bp_pick_ret.enabled = False
            return
        px_ptr, py_ptr = reg("ecx"), reg("edx")
        st["pick_pend"] = {
            "px_ptr": px_ptr, "py_ptr": py_ptr,
            "in": [s32(px_ptr), s32(py_ptr)],
            "cx": s32(G_CAM_X), "cy": s32(G_CAM_Y),
            "psx": s32(G_PANEL_SHIFT_X), "sw": s32(G_SCREEN_W),
            "pu": s32(G_PERSP_USER), "pl": s32(G_PERSP_LEVEL),
        }

    def on_pick_ret():
        p = st["pick_pend"]
        if not p:
            return
        st["pick_pend"] = None
        p["out"] = [s32(p["px_ptr"]), s32(p["py_ptr"])]
        del p["px_ptr"], p["py_ptr"]
        st["pick_logged"] += 1
        emit("PICK", p)
        if st["pick_logged"] >= 60:
            bp_pick_in.enabled = False
            bp_pick_ret.enabled = False

    bp_pick_in = Bp(0x0045AFF0, on_pick_in)
    bp_pick_ret = Bp(0x0045B086, on_pick_ret)

    # --- Projection helpers (enabled during burst frames; self-disable on cap) ---
    proj_bp_groups = {}

    def make_inout_pair(name, entry_addr, ret_addrs, kind):
        grp = []

        def on_in():
            if st["proj_counts"].get(name, 0) >= 6:
                set_group(grp, False)
                return
            esp = reg("esp")
            if kind == "ptr2":
                p1, p2 = u32(esp + 4), u32(esp + 8)
                st["proj_pend"][name] = (p1, p2, [s32(p1), s32(p2)])
            else:
                v1, v2, p1, p2 = s32(esp + 4), s32(esp + 8), u32(esp + 12), u32(esp + 16)
                st["proj_pend"][name] = (p1, p2, [v1, v2])

        def on_ret():
            rec = st["proj_pend"].pop(name, None)
            if not rec:
                return
            p1, p2, inp = rec
            st["proj_counts"][name] = st["proj_counts"].get(name, 0) + 1
            emit("PROJ", {"fn": name, "in": inp, "out": [s32(p1), s32(p2)]})
            if st["proj_counts"][name] >= 6:
                set_group(grp, False)

        grp.append(Bp(entry_addr, on_in, enabled=False))
        for ra in ret_addrs:
            grp.append(Bp(ra, on_ret, enabled=False))
        proj_bp_groups[name] = grp
        burst_bps.extend(grp)

    make_inout_pair("subtile_to_iso_px", 0x00643260, (0x00643285,), "ptr2")
    make_inout_pair("subtile_to_iso", 0x00643290, (0x006432B1,), "ptr2")
    make_inout_pair("macro_to_iso_px", 0x00643310, (0x0064333B,), "ptr2")
    make_inout_pair("iso_px_to_macro", 0x00643340, (0x006433A3, 0x006433B1), "val2_ptr2")
    make_inout_pair("room_corner_to_iso", 0x006433C0, (0x006433F1,), "val2_ptr2")
    make_inout_pair("subtile_to_iso_off", 0x00643470, (0x0064349B,), "val2_ptr2")
    make_inout_pair("iso_px_to_subtile", 0x00643510, (0x00643533,), "ptr2")

    # --- RoomUnitsSortByIsoY (burst frames + unsorted catches) ---
    def on_sort_in():
        if st["sort_logged"] >= 120:
            return
        room = u32(reg("esp") + 4)
        if not room:
            return
        before = read_unit_list(room)
        if len(before) < 2:
            return
        st["sort_pend"] = (room, before)

    def on_sort_ret():
        pend = st["sort_pend"]
        if not pend:
            return
        st["sort_pend"] = None
        room, before = pend
        after = read_unit_list(room)
        st["sort_logged"] += 1
        emit("SORT", {"room": room, "before": before, "after": after})

    burst_bps.append(Bp(0x0064C0C0, on_sort_in, enabled=False))
    burst_bps.append(Bp(0x0064C151, on_sort_ret, enabled=False))

    # --- WallCutawayTest (enabled during burst frames; self-disables at cap) ---
    wcut_bps = []

    def on_wcut_in():
        if st["wcut_count"] >= 25:
            set_group(wcut_bps, False)
            return
        entry = reg("eax")
        if not entry:
            return
        reg_ptr = u32(entry + 0x10)
        if reg_ptr:
            rx, ry = s32(reg_ptr + 0x00), s32(reg_ptr + 0x04)
            rid = s32(reg_ptr + 0x28)
        else:
            rx, ry, rid = 0, 0, 0
        st["wcut_pend"] = {
            "mode": s32(G_WALL_CUTAWAY_MODE),
            "entry": entry,
            "orient": s32(entry + 0x1C),
            "has_reg": 1 if reg_ptr else 0,
            "rid": rid, "rx": rx, "ry": ry,
            "prid": s32(G_PLAYER_REGION_ID),
            "ptx": s32(G_PLAYER_TILE_X),
            "pty": s32(G_PLAYER_TILE_Y),
        }

    def on_wcut_ret():
        p = st["wcut_pend"]
        if not p:
            return
        st["wcut_pend"] = None
        p["ret"] = reg("eax") & 0xFF
        st["wcut_count"] += 1
        emit("WALLCUT", p)
        if st["wcut_count"] >= 25:
            set_group(wcut_bps, False)

    wcut_bps.append(Bp(0x004DD060, on_wcut_in, enabled=False))
    for ra in (0x004DD07F, 0x004DD0A0, 0x004DD0B5):
        wcut_bps.append(Bp(ra, on_wcut_ret, enabled=False))
    burst_bps.extend(wcut_bps)

    # --- Preset Pop rects discovery & transitions (always on, low frequency) ---
    def scan_drlg_room_pops(drlg_room):
        if not drlg_room or u32(drlg_room + 0x48) != 2:
            return
        p20 = u32(drlg_room + 0x20)
        if not p20:
            return
        preset = u32(p20 + 0x08)
        if not preset or preset in st["seen_pops"]:
            return
        npops = s32(preset + 0x40)
        if npops <= 0 or npops > 64:
            return
        st["seen_pops"].add(preset)
        p_def = s32(preset + 0x00)
        p_idx = u32(preset + 0x44)
        p_main = u32(preset + 0x48)
        p_rect = u32(preset + 0x50)
        rects = []
        for i in range(npops):
            rx, ry, rw, rh = struct.unpack("<4i", mem(p_rect + i * 16, 16))
            rects.append({
                "i": i,
                "idx": s32(p_idx + i * 4) if p_idx else 0,
                "main": s32(p_main + i * 4) if p_main else 0,
                "tile_rect": [rx, ry, rw, rh],
                "sub_rect": [rx * 5, ry * 5, rw * 5, rh * 5],
            })
        emit("POPRECTS", {"preset": preset, "def": p_def, "lid": s32(u32(drlg_room + 0x58) + 0x1D0), "rects": rects})

    def scan_near_room_pops():
        plr = u32(G_LOCAL_PLR)
        if not plr:
            return
        _, _, _, _, _, _, _, _, room = unit_pos_and_iso(plr)
        if not room:
            return
        n_near = s32(room + 0x24)
        pp_near = u32(room + 0x00)
        if not pp_near or n_near <= 0 or n_near > 64:
            return
        for i in range(n_near):
            nr = u32(pp_near + i * 4)
            if nr:
                dr = u32(nr + 0x10)
                if dr:
                    scan_drlg_room_pops(dr)

    def on_pops_update():
        scan_drlg_room_pops(reg("ecx"))

    Bp(0x006671E0, on_pops_update)

    def on_pop_set():
        esp = reg("esp")
        rc_ptr = reg("ecx")
        rect = list(struct.unpack("<4i", mem(rc_ptr, 16))) if rc_ptr else None
        emit("POPSET", {
            "room": reg("ebx"),
            "rect": rect,
            "main": s32(esp + 4),
            "mode": s32(esp + 8),
            "end_ms": reg("edi"),
            "plr": read_plr_summary(),
        })
        st["force_burst"] = True

    Bp(0x00667060, on_pop_set)

    # --- Roof & Wall 2D instant alpha snap + 0x400 flag transition (zero overhead on steady frames) ---
    def on_roof_snap():
        if st["roof_snap_logged"] >= 200:
            return
        esi = reg("esi")
        st["roof_snap_pend"] = {
            "entry": esi,
            "rmode": s32(G_RENDER_MODE),
            "orient": s32(esi + 0x1C),
            "old_a": u8(esi + 0x28),
            "start_a": u8(esi + 0x29),
            "tgt_a": u8(esi + 0x2A),
            "old_f": u32(esi + 0x14),
            "old_st": u32(esi + 0x24),
        }
        bp_roof_post.enabled = True

    def on_roof_post():
        bp_roof_post.enabled = False
        p = st["roof_snap_pend"]
        if not p:
            return
        st["roof_snap_pend"] = None
        esi = p["entry"]
        p["new_a"] = u8(esi + 0x28)
        p["new_f"] = u32(esi + 0x14)
        p["new_st"] = u32(esi + 0x24)
        st["roof_snap_logged"] += 1
        emit("ROOFSNAP", p)

    Bp(0x004DEB73, on_roof_snap)
    bp_roof_post = Bp(0x004DEB96, on_roof_post, enabled=False)

    def on_wall_snap_site(site, post_bp):
        def _snap():
            if st["wall_snap_logged"] >= 200:
                return
            esi = reg("esi")
            st["wall_snap_pend"] = {
                "site": site,
                "entry": esi,
                "rmode": s32(G_RENDER_MODE),
                "orient": s32(esi + 0x1C),
                "old_a": u8(esi + 0x28),
                "start_a": u8(esi + 0x29),
                "tgt_a": u8(esi + 0x2A),
                "old_f": u32(esi + 0x14),
                "old_st": u32(esi + 0x24),
            }
            post_bp.enabled = True
        return _snap

    def on_wall_post_site(post_bp):
        def _post():
            post_bp.enabled = False
            p = st["wall_snap_pend"]
            if not p:
                return
            st["wall_snap_pend"] = None
            esi = p["entry"]
            p["new_a"] = u8(esi + 0x28)
            p["new_f"] = u32(esi + 0x14)
            p["new_st"] = u32(esi + 0x24)
            st["wall_snap_logged"] += 1
            emit("WALLSNAP", p)
        return _post

    bp_wall_post_p5 = Bp(0x004DF2B8, lambda: None, enabled=False)
    bp_wall_post_p5.fn = on_wall_post_site(bp_wall_post_p5)
    Bp(0x004DF296, on_wall_snap_site("pass5", bp_wall_post_p5))

    bp_wall_post_p4 = Bp(0x004DF06A, lambda: None, enabled=False)
    bp_wall_post_p4.fn = on_wall_post_site(bp_wall_post_p4)
    Bp(0x004DF048, on_wall_snap_site("pass4", bp_wall_post_p4))

    # --- FloorTileMaterial (footstep material including Act V snow 0x0400 -> 5) ---
    def on_mat_in():
        if st["mat_logged"] >= 200:
            return
        entry = reg("eax")
        if not entry:
            st["mat_pend"] = (0, 0)
            return
        dt1 = u32(entry + 0x18)
        if not dt1:
            st["mat_pend"] = (0, 0)
        else:
            st["mat_pend"] = (1, u16(dt1 + 0x06))

    def on_mat_ret():
        p = st["mat_pend"]
        if p is None:
            return
        st["mat_pend"] = None
        has_t, f16 = p
        ret = reg("eax")
        plr = read_plr_summary()
        lid = plr["lid"] if plr else None
        key = (lid, has_t, f16, ret)
        if key not in st["mat_seen"] or st["mat_logged"] < 20:
            st["mat_seen"].add(key)
            st["mat_logged"] += 1
            emit("MAT", {"lid": lid, "has_tile": has_t, "flags16": f16, "ret": ret})

    Bp(0x004CAD60, on_mat_in)
    for ra in (0x004CAD74, 0x004CAD7E, 0x004CAD88, 0x004CAD92, 0x004CAD9C, 0x004CADA9, 0x004CADAC):
        Bp(ra, on_mat_ret)

    # --- UnitStatLightRadius ---
    def on_lstat_in():
        u = reg("ecx")
        val = sreg("edx")
        if not u:
            return
        ut = u32(u)
        uid = u32(u + 0x0C)
        ln = u32(u + 0x64)
        st["lstat_pend"] = {"ut": ut, "uid": uid, "val": val, "ln": ln, "old_r": s32(ln + 0x18) if ln else 0}

    def on_lstat_ret():
        p = st["lstat_pend"]
        if not p:
            return
        st["lstat_pend"] = None
        ln = p["ln"]
        p["new_r"] = s32(ln + 0x18) if ln else 0
        p["new_tr"] = s32(ln + 0x1C) if ln else 0
        emit("LSTAT", p)

    Bp(0x00460930, on_lstat_in)
    Bp(0x00460997, on_lstat_ret)

    # --- WorldDraw & per-pass / per-blit / DrawGrid capture ---
    def dump_draw_grid(vc):
        grid = u32(vc + 0xEAA8)
        gdim = s32(vc + 0xEAB0)
        gorg_x, gorg_y = s32(vc + 0xEAA0), s32(vc + 0xEAA4)
        if not grid or gdim <= 0 or gdim > 64:
            return None
        raw = mem(grid, gdim * gdim * 0x24)
        units = []
        walls = []
        roofs = []
        lowers = []
        for idx in range(gdim * gdim):
            off = idx * 0x24
            tx, ty, flat_p, wall_p, unit_p, roof_p, low_p = struct.unpack_from("<iiIIIII", raw, off + 0x08)
            lx = idx % gdim
            ly = idx // gdim
            cur = unit_p
            n = 0
            while cur and n < 32 and len(units) < 80:
                kind, wx8, wy8, obj, nxt = struct.unpack("<IiiII", mem(cur, 20))
                if obj:
                    ut, uid, _, _, _, _, ix, iy, _ = unit_pos_and_iso(obj)
                    units.append([lx, ly, tx, ty, ut, uid, ix, iy, wx8, wy8])
                cur = nxt
                n += 1
            cur = wall_p
            n = 0
            while cur and n < 16 and len(walls) < 80:
                kind, wx8, wy8, obj, nxt = struct.unpack("<IiiII", mem(cur, 20))
                if obj:
                    sx, sy = s32(obj + 0x00), s32(obj + 0x04)
                    fl, orient = u32(obj + 0x14), s32(obj + 0x1C)
                    ca = u8(obj + 0x28)
                    walls.append([lx, ly, tx, ty, sx, sy, orient, fl, ca])
                cur = nxt
                n += 1
            cur = roof_p
            n = 0
            while cur and n < 16 and len(roofs) < 60:
                kind, wx8, wy8, obj, nxt = struct.unpack("<IiiII", mem(cur, 20))
                if obj:
                    sx, sy = s32(obj + 0x00), s32(obj + 0x04)
                    fl, orient = u32(obj + 0x14), s32(obj + 0x1C)
                    ca = u8(obj + 0x28)
                    dt1 = u32(obj + 0x18)
                    rh = u16(dt1 + 0x04) if dt1 else 0
                    roofs.append([lx, ly, tx, ty, sx, sy, orient, fl, ca, rh])
                cur = nxt
                n += 1
            cur = low_p
            n = 0
            while cur and n < 16 and len(lowers) < 40:
                kind, wx8, wy8, obj, nxt = struct.unpack("<IiiII", mem(cur, 20))
                if obj:
                    sx, sy = s32(obj + 0x00), s32(obj + 0x04)
                    fl, orient = u32(obj + 0x14), s32(obj + 0x1C)
                    lowers.append([lx, ly, tx, ty, sx, sy, orient, fl])
                cur = nxt
                n += 1
        return {
            "gorg": [gorg_x, gorg_y], "gdim": gdim,
            "units": units, "walls": walls, "roofs": roofs, "lowers": lowers,
        }

    def on_draw_list_build_in():
        # Decide before WorldDrawListBuild if this frame should be a burst frame
        plr = read_plr_summary()
        lid = plr["lid"] if plr else None
        pos = (plr["sx"], plr["sy"]) if plr else None
        moved_far = (
            pos is not None
            and st["last_burst_pos"] is not None
            and (abs(pos[0] - st["last_burst_pos"][0]) >= 18 or abs(pos[1] - st["last_burst_pos"][1]) >= 18)
        )
        key = (lid, s32(G_PANEL_MODE), s32(G_SCREEN_W), s32(G_SCREEN_H), s32(G_RENDER_MODE), s32(G_LOW_QUALITY))
        need_burst = False
        if key != st["last_key"]:
            st["last_key"] = key
            need_burst = True
        elif st["force_burst"] or moved_far:
            st["force_burst"] = False
            need_burst = True
        elif st["burst_by_lid"].get(lid, 0) < 3 and (st["frame_no"] - st["last_burst_frame"]) >= 25:
            need_burst = True
        if need_burst and st["burst_count"] < 40:
            st["burst_frame"] = True
            # Blit-level trace only on the 2nd burst per level (after frame-1 LOS shadow flags settle)
            st["burst_blits"] = (st["burst_by_lid"].get(lid, 0) == 1)
            st["burst_count"] += 1
            st["burst_by_lid"][lid] = st["burst_by_lid"].get(lid, 0) + 1
            st["last_burst_frame"] = st["frame_no"]
            st["last_burst_pos"] = pos
            st["passes"] = []
            st["blits"] = []
            st["proj_counts"] = {}
            st["wcut_count"] = 0
            st["lsample_count"] = 0
            set_group(burst_bps, True)
            set_group(pass_bps, True)
            if st["burst_blits"]:
                set_group(blit_bps, True)

    Bp(0x00476140, on_draw_list_build_in)

    def make_pass_bp(pname, addr):
        def on_pass():
            st["cur_pass"] = pname
            st["passes"].append(pname)
        pass_bps.append(Bp(addr, on_pass, enabled=False))

    make_pass_bp("lower_walls", 0x004DF480)
    make_pass_bp("floors", 0x004DE730)
    make_pass_bp("weather_ground", 0x00473C00)
    make_pass_bp("flat_shadows", 0x004DF510)
    make_pass_bp("walls_units", 0x004DF1C0)
    make_pass_bp("roofs", 0x004DEA70)
    make_pass_bp("weather_tick", 0x00473910)
    make_pass_bp("fade_overlay", 0x004DC000)

    def on_blit_wall_opaque():
        if len(st["blits"]) >= 400:
            return
        esp = reg("esp")
        sx, sy = s32(esp + 8), s32(esp + 12)
        tx = ty = None
        if st["cur_pass"] == "walls_units":
            ebp = reg("ebp")
            cell_p14 = u32(ebp - 0x1C)
            if cell_p14:
                tx, ty = s32(cell_p14 - 0x14 + 0x08), s32(cell_p14 - 0x14 + 0x0C)
        st["blits"].append([st["cur_pass"], "wall_opq", tx, ty, sx, sy, 255])

    def on_blit_wall_alpha():
        if len(st["blits"]) >= 400:
            return
        esp = reg("esp")
        sx, sy = s32(esp + 8), s32(esp + 12)
        alpha = u32(esp + 24) & 0xFF
        tx = ty = None
        if st["cur_pass"] == "walls_units":
            ebp = reg("ebp")
            cell_p14 = u32(ebp - 0x1C)
            if cell_p14:
                tx, ty = s32(cell_p14 - 0x14 + 0x08), s32(cell_p14 - 0x14 + 0x0C)
        st["blits"].append([st["cur_pass"], "wall_alp", tx, ty, sx, sy, alpha])

    def on_blit_floor_roof():
        if len(st["blits"]) >= 400:
            return
        esp = reg("esp")
        sx, sy = s32(esp + 8), s32(esp + 12)
        st["blits"].append([st["cur_pass"], "floor_roof", None, None, sx, sy, 255])

    def on_blit_shadow_tile():
        if len(st["blits"]) >= 400:
            return
        esp = reg("esp")
        sx, sy = s32(esp + 8), s32(esp + 12)
        st["blits"].append([st["cur_pass"], "shadow_tile", None, None, sx, sy, 192])

    def on_blit_unit():
        if len(st["blits"]) >= 400:
            return
        u = reg("ecx")
        if not u:
            return
        ut, uid, _, _, _, _, ix, iy, _ = unit_pos_and_iso(u)
        tx = ty = None
        if st["cur_pass"] == "walls_units":
            ebp = reg("ebp")
            cell_p14 = u32(ebp - 0x1C)
            if cell_p14:
                tx, ty = s32(cell_p14 - 0x14 + 0x08), s32(cell_p14 - 0x14 + 0x0C)
        st["blits"].append([st["cur_pass"], "unit", tx, ty, ix, iy, uid])

    blit_bps.append(Bp(0x004F6920, on_blit_wall_opaque, enabled=False))
    blit_bps.append(Bp(0x004F6950, on_blit_wall_alpha, enabled=False))
    blit_bps.append(Bp(0x004F68E0, on_blit_floor_roof, enabled=False))
    blit_bps.append(Bp(0x004F6980, on_blit_shadow_tile, enabled=False))
    blit_bps.append(Bp(0x004DC7B0, on_blit_unit, enabled=False))

    def on_world_draw_in():
        st["frame_no"] += 1
        st["cur_pass"] = None

    def on_world_draw_ret():
        if not st["burst_frame"]:
            return
        scan_near_room_pops()
        vc = u32(G_VIEW_CTX_PTR)
        rs = read_rstate(vc)
        emit("RSTATE", {"frame": st["frame_no"], **rs})
        gdump = dump_draw_grid(vc) if vc else None
        emit("FRAME", {
            "frame": st["frame_no"],
            "lid": rs["plr"]["lid"] if rs["plr"] else None,
            "pmask": rs.get("pmask", 0),
            "passes": st["passes"],
            "grid": gdump,
            "blits": st["blits"] if st["burst_blits"] else [],
        })
        st["burst_frame"] = False
        st["burst_blits"] = False
        st["cur_pass"] = None
        set_group(burst_bps, False)
        set_group(pass_bps, False)
        set_group(blit_bps, False)

    Bp(0x00476BC0, on_world_draw_in)
    Bp(0x00476D31, on_world_draw_ret)

    # --- LightGridSample (enabled during burst frames; self-disables at cap) ---
    lsample_bps = []

    def on_lsample_in():
        if st["lsample_count"] >= 25 or st["lsample_total"] >= 300:
            set_group(lsample_bps, False)
            return
        esp = reg("esp")
        st["lsample_pend"] = (
            sreg("ecx"), sreg("edx"),
            u32(esp + 4), u32(esp + 8), u32(esp + 12), u32(esp + 16),
            s32(G_LIGHT_MIN_X), s32(G_LIGHT_MIN_Y),
        )

    def on_lsample_ret():
        p = st["lsample_pend"]
        if not p:
            return
        st["lsample_pend"] = None
        x8, y8, pi, pr, pg, pb, mx, my = p
        st["lsample_count"] += 1
        st["lsample_total"] += 1
        emit("LSAMPLE", {
            "x8": x8, "y8": y8, "mx": mx, "my": my,
            "out": [u8(pi), u8(pr), u8(pg), u8(pb)],
        })
        if st["lsample_count"] >= 25 or st["lsample_total"] >= 300:
            set_group(lsample_bps, False)

    lsample_bps.append(Bp(0x00475AA0, on_lsample_in, enabled=False))
    lsample_bps.append(Bp(0x00475B18, on_lsample_ret, enabled=False))
    burst_bps.extend(lsample_bps)

    # --- LightGridRebuild + RoomGetAmbientLight + LightGridAccum + LightApplyCircle ---
    def on_light_rebuild_in():
        st["light_ticks"] += 1
        if st["light_snaps"] >= 60:
            return
        plr = read_plr_summary()
        if not plr:
            return
        pos = (plr["sx"], plr["sy"])
        lid = plr["lid"]
        moved = (
            st["light_last_pos"] is None
            or abs(pos[0] - st["light_last_pos"][0]) >= 5
            or abs(pos[1] - st["light_last_pos"][1]) >= 5
        )
        if lid != st["light_last_lid"] or moved or (st["light_ticks"] % 50 == 1):
            st["light_last_pos"] = pos
            st["light_last_lid"] = lid
            st["light_active"] = True
            st["light_amb_rooms"] = []
            st["light_amb_grid"] = None
            st["light_qual"] = None
            st["laccum_count"] = 0
            set_group(light_detail_bps, True)

    def on_light_after_ambient():
        if not st["light_active"]:
            return
        raw = mem(G_LIGHT_GRID, 48 * 48 * 8)
        amb4 = bytearray(48 * 48 * 4)
        for i in range(48 * 48):
            amb4[i * 4 : i * 4 + 4] = raw[i * 8 + 4 : i * 8 + 8]
        st["light_amb_grid"] = zb64(bytes(amb4))

    def on_light_after_quality():
        if not st["light_active"]:
            return
        st["light_qual"] = sreg("edi")

    def on_light_rebuild_ret():
        if not st["light_active"]:
            return
        st["light_active"] = False
        set_group(light_detail_bps, False)
        st["light_snaps"] += 1
        plr = read_plr_summary()
        raw = mem(G_LIGHT_GRID, 48 * 48 * 8)
        emit("LIGHT", {
            "tick": st["light_ticks"],
            "lid": plr["lid"] if plr else None,
            "plr": [plr["sx"], plr["sy"]] if plr else None,
            "mx": s32(G_LIGHT_MIN_X),
            "my": s32(G_LIGHT_MIN_Y),
            "qual": st["light_qual"],
            "lq": s32(G_LOW_QUALITY),
            "use_rgb": s32(G_USE_RGB_LIGHT),
            "clk": read_act_clock(),
            "amb_rooms": st["light_amb_rooms"],
            "lights": read_lights(),
            "amb_z": st["light_amb_grid"],
            "grid_z": zb64(raw),
        })

    def on_amb_in():
        esp = reg("esp")
        room = reg("ecx")
        pi = reg("edx")
        pr, pg, pb = u32(esp + 4), u32(esp + 8), u32(esp + 12)
        qflag = s32(esp + 16)
        st["light_amb_pend"] = (room, level_of_room(room), qflag, pi, pr, pg, pb)

    def on_amb_ret():
        p = st["light_amb_pend"]
        if not p:
            return
        st["light_amb_pend"] = None
        room, lid, qflag, pi, pr, pg, pb = p
        if len(st["light_amb_rooms"]) < 24:
            st["light_amb_rooms"].append({
                "room": room, "lid": lid, "qf": qflag,
                "i": s32(pi), "r": u8(pr), "g": u8(pg), "b": u8(pb),
            })

    laccum_bps = []

    def on_laccum_in():
        if st["laccum_count"] >= 25 or st["laccum_total"] >= 250:
            set_group(laccum_bps, False)
            return
        x8, y8 = sreg("eax"), sreg("ecx")
        esp = reg("esp")
        addi, sr, sg, sb = s32(esp + 4), u32(esp + 8) & 0xFF, u32(esp + 12) & 0xFF, u32(esp + 16) & 0xFF
        mx, my = s32(G_LIGHT_MIN_X), s32(G_LIGHT_MIN_Y)
        gx, gy = (x8 >> 3) - mx, (y8 >> 3) - my
        if not (0 <= gx < 48 and 0 <= gy < 48):
            return
        cell_va = G_LIGHT_GRID + (gy * 48 + gx) * 8
        old = list(mem(cell_va + 4, 4))
        st["laccum_pend"] = (cell_va, old, [addi, sr, sg, sb])

    def on_laccum_ret():
        p = st["laccum_pend"]
        if not p:
            return
        st["laccum_pend"] = None
        cell_va, old, add = p
        new = list(mem(cell_va + 4, 4))
        st["laccum_count"] += 1
        st["laccum_total"] += 1
        emit("LACCUM", {"old": old, "add": add, "new": new})
        if st["laccum_count"] >= 25 or st["laccum_total"] >= 250:
            set_group(laccum_bps, False)

    def on_lcircle_in():
        if st["lcircle_count"] >= 20:
            return
        esi = reg("esi")
        qual = s32(reg("esp") + 4)
        if not esi:
            return
        raw_ln = mem(esi, 0x34)
        ut, uid = struct.unpack_from("<ii", raw_ln, 0x00)
        lx, ly, cr = struct.unpack_from("<iii", raw_ln, 0x10)
        li, lr, lg, lb = raw_ln[0x24], raw_ln[0x25], raw_ln[0x26], raw_ln[0x27]
        plr = u32(G_LOCAL_PLR)
        plr_id = u32(plr + 0x0C) if plr else 0
        raw_before = mem(G_LIGHT_GRID, 48 * 48 * 8)
        b4 = bytearray(48 * 48 * 4)
        for i in range(48 * 48):
            b4[i * 4 : i * 4 + 4] = raw_before[i * 8 + 4 : i * 8 + 8]
        st["lcircle_pend"] = {
            "mx": s32(G_LIGHT_MIN_X), "my": s32(G_LIGHT_MIN_Y),
            "ut": ut, "uid": uid, "plr_id": plr_id,
            "lx": lx, "ly": ly, "cr": cr, "i": li, "r": lr, "g": lg, "b": lb,
            "qual": qual, "before_z": zb64(bytes(b4)),
        }

    def on_lcircle_ret():
        p = st["lcircle_pend"]
        if not p:
            return
        st["lcircle_pend"] = None
        raw_after = mem(G_LIGHT_GRID, 48 * 48 * 8)
        a4 = bytearray(48 * 48 * 4)
        for i in range(48 * 48):
            a4[i * 4 : i * 4 + 4] = raw_after[i * 8 + 4 : i * 8 + 8]
        p["after_z"] = zb64(bytes(a4))
        st["lcircle_count"] += 1
        emit("LCIRCLE", p)

    Bp(0x00475800, on_light_rebuild_in)
    light_detail_bps.append(Bp(0x00475888, on_light_after_ambient, enabled=False))
    light_detail_bps.append(Bp(0x00475894, on_light_after_quality, enabled=False))
    light_detail_bps.append(Bp(0x004758C6, on_light_rebuild_ret, enabled=False))
    light_detail_bps.append(Bp(0x00474550, on_amb_in, enabled=False))
    light_detail_bps.append(Bp(0x004745FE, on_amb_ret, enabled=False))
    laccum_bps.append(Bp(0x004747C0, on_laccum_in, enabled=False))
    laccum_bps.append(Bp(0x004748B0, on_laccum_ret, enabled=False))
    laccum_bps.append(Bp(0x004748C4, on_laccum_ret, enabled=False))
    light_detail_bps.extend(laccum_bps)
    light_detail_bps.append(Bp(0x004748D0, on_lcircle_in, enabled=False))
    light_detail_bps.append(Bp(0x00474A28, on_lcircle_ret, enabled=False))

    emit("RDY", {"logger": "client-renderer", "version": 1})


_renderer_main()
