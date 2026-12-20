# Strictly read-only gdb Python logger for Plan 0081 Phase 3 (--sound live corroboration).
# Never writes game memory or registers (ADR-0003).
# Emits one JSON line per event: "TAG {json}".
# Addresses refer to pinned Game.exe (image base 0x00400000).
#
# Event tags:
#   AURDY     logger armed (rev, device/mixer/list/slider globals)
#   AUTBL     g_SoundsTable (4699 x 0x8E) & g_SoundEnvTable (50 x 0x58) RAM hash + overlaps + channels
#   NPC       town NPC positions for d2pilot.py npc (same schema as vendors.py)
#   AUPATH    SoundBuildPath (0x00482710 -> 0x00482851): sid, path
#   AUGRP     SoundGroupPick (0x00482680 -> rets): sid, gs, lp, seed0, ret, seed1
#   AUVAR     SoundVariantPick (0x004E0590 -> rets): cls, mode, tod, prev_lp, seed0, ret, new_lp, seed1
#   AUSPTBL   SpeechSoundFromTblKey (0x004E0650 -> rets): key, en, ret
#   AUPLAY    SoundPlay (0x004B9A00 -> 0x004B9AE1 -> 0x004B9B09): local-player Priority+80 wrap, SoundSetPos
#   AUALLOC   SoundChannelAlloc (0x004DFB50 -> rets): 16-slot snapshot, incoming, ret, kind (free|evict|refused)
#   AUPANVOL  Sound3DTo2DPanVol (0x00516830 -> 0x00516948): float32 hex (x,y,z) -> (atten, pan)
#   AUSPAT    SoundChannelUpdateSpatial (0x004DFEB5 -> 0x004DFFD1): full spatial vol/pan/atten pipeline
#   AUDBVOL   SoundBufSetVolume (0x00515827): vol, master_vol, occl, db
#   AUDBPAN   SoundBufSetPan (0x005158F4/0x00515929/0x0051593F): pan, db
#   AUCHSTART SoundChannelStart (0x004E0325/0x004E0348): sid, stream, loop, stereo, off, chan, path
#   AUENV     SoundEnvTick ambient/pin transitions (0x004E444D, 0x004E45F3)
#   AUENVEVT  SoundEnvTick ambient event RNG init/fire (0x004E4529..0x004E45E3)
#   AUMUS     MusicTick level enter & song switch (0x004DCABF, 0x004DCB47)
#   AUMUSBLK  MusicTick Block 1..3 resume offset update (0x004DCCE7 -> 0x004DCD28)
#   AUMATK    UnitAttackSound monster Attack1/2 & Weapon1/2 (0x004CB7DC, 0x004CB844)
#   AUMHD     UnitHitDeathSound monster Hit/Death (0x004CC51B)
#   AUMNEU    UnitNeutralAndObjTick monster Neutral (0x004CB672)
#   AUFSTEP   UnitFootstepSoundSlot + UnitFloorMaterial (0x004CAF19 -> 0x004CAF46)
#   AUPKT3F   Pkt3FSoundPhrase C2S 0x3F accepted (0x0054C0A2)
#   AUPKT2C   CltPkt2CPlaySound S2C 0x2C received (0x0045E11B)
#   AUVOICE   PlrVoiceEvent numpad 0x19..0x20 lookup (0x004CBA46)

import hashlib
import json
import struct
import time

import gdb

REV = 4


def _au_main():
    inf = gdb.selected_inferior()

    G_CLIENT_PLAYER = 0x007A6A70
    G_CLIENT_ACT = 0x007A0634
    G_SOUNDS_TABLE = 0x007BC9A0
    G_SOUNDS_COUNT = 0x007BC9A4
    G_SOUND_ENV_TABLE = 0x007BC9A8
    G_SOUND_ENV_COUNT = 0x007BC9AC
    G_MIN_SONG_ID = 0x007BC9B0
    G_MAX_SONG_ID = 0x007BC9B4
    G_MUSIC_RESUME = 0x007BC99C
    G_SOUND_TICK = 0x007BC9BC
    G_CACHE_LIMIT = 0x007BC9CC
    G_CACHE_BYTES = 0x007BC9D0
    G_SOUND_LIST_ACTIVE = 0x007C545C
    G_SOUND_CHANNELS = 0x007C8A78
    G_SOUND_MIXER = 0x007C8C78
    G_SOUND_DEVICE = 0x00881768
    G_SOUND_MODE = 0x008817AC
    G_SFX_VOL = 0x008817B0
    G_MUSIC_VOL = 0x008817B4
    G_BIAS_3D = 0x008817B8
    G_MASTER_VOL = 0x0072F9B0
    G_MENU_DUCK = 0x00727564
    G_SOLO_DUCK = 0x00727568
    G_SPEECH_EN = 0x0072AE24
    G_CUR_AMB = 0x007C8C88
    G_CUR_EVT = 0x007C8C90
    G_EVT_DELAY = 0x007C8C94
    G_EVT_LAST = 0x007C8C98
    G_LAST_ENV_LVL = 0x007C8C7C
    G_MUS_ENTER = 0x007C89D0
    G_MUS_SONG = 0x007C89D8
    G_MUS_LVL = 0x007C89DC

    SOUND_HDR_SIZE = 0x8E
    SOUND_ENV_SIZE = 0x58

    OVERLAP_SIDS = (133, 134, 138, 986, 991, 1136, 1139, 1198, 1201, 1284, 1288, 2061, 2065)

    NPC_CLASS_TO_VA = {
        0x092: 0x0072AE88, 0x0F4: 0x0072AE88, 0x0F5: 0x0072AE88, 0x0F6: 0x0072AE88,
        0x109: 0x0072AE88, 0x208: 0x0072AE88,
        0x093: 0x0072AF18, 0x094: 0x0072AE28, 0x096: 0x0072AFC0, 0x09A: 0x0072AEA0,
        0x09B: 0x0072B050, 0x0AF: 0x0072B050, 0x0B0: 0x0072AE70, 0x0B1: 0x0072AEB8,
        0x0B2: 0x0072AEE8, 0x0C6: 0x0072AF30, 0x0C7: 0x0072AED0, 0x0C8: 0x0072AF00,
        0x0C9: 0x0072AFA8, 0x0CA: 0x0072AFD8, 0x0D2: 0x0072AFF0, 0x0FB: 0x0072B038,
        0x209: 0x0072B038, 0x0FC: 0x0072AE58, 0x0FD: 0x0072AF60, 0x0FE: 0x0072AE40,
        0x0FF: 0x0072B020, 0x101: 0x0072AF48, 0x129: 0x0072B008, 0x195: 0x0072AF78,
        0x1FF: 0x0072B0B0, 0x200: 0x0072B068, 0x201: 0x0072B098, 0x202: 0x0072B0C8,
        0x203: 0x0072B080,
    }
    TOWN_NPC_CLASSES = {147, 148, 150, 154, 155, 175, 176, 177, 178, 198, 199, 200, 201,
                        202, 210, 244, 245, 246, 251, 252, 253, 254, 255, 257, 264, 265,
                        297, 405, 511, 512, 513, 514, 515}
    WP_CLASSES = {119, 145, 156, 157, 237, 238, 288, 323, 324, 398, 402, 429, 494, 496, 511, 539}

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

    def cstr(a, maxlen=120):
        if not a:
            return ""
        b = mem(a, maxlen)
        i = b.find(b"\x00")
        if i >= 0:
            b = b[:i]
        return b.decode("latin-1", errors="replace")

    def reg(n):
        return int(gdb.parse_and_eval("$" + n)) & 0xFFFFFFFF

    def sreg(n):
        v = reg(n)
        return v - 0x100000000 if v >= 0x80000000 else v

    def thn():
        t = gdb.selected_thread()
        return t.num if t else 0

    def emit(tag, d):
        gdb.write("%s %s\n" % (tag, json.dumps(d, separators=(",", ":"))))

    def seed_of(u):
        if not u:
            return None
        return [u32(u + 0x20), u32(u + 0x24)]

    st = {
        "game": 0,
        "npc_t": 0.0,
        "tbl_dumped": False,
        "bp_pend": {},
        "gp_pend": {},
        "vp_pend": {},
        "sp_tbl_pend": {},
        "play_pend": {},
        "alloc_pend": {},
        "pv_pend": {},
        "spat_pend": {},
        "ev_init_pend": {},
        "ev_fire_pend": {},
        "mblk_pend": {},
        "fs_pend": {},
        "n_panvol": 0,
        "seen_panvol": set(),
        "n_spat": 0,
        "n_dbvol": 0,
        "n_dbpan": 0,
        "n_fstep": 0,
        "n_grp": 0,
        "n_path": 0,
        "n_alloc": 0,
        "n_mblk": 0,
        "last_mblk_off": {},
        "wps": set(),
    }

    class Bp(gdb.Breakpoint):
        def __init__(self, addr, fn):
            super().__init__("*0x%08X" % addr, internal=True)
            self.silent = True
            self.fn = fn

        def stop(self):
            try:
                self.fn()
            except Exception as e:
                gdb.write("LOGERR audio %r\n" % (e,))
            return False

    def dump_tables(where):
        if st["tbl_dumped"]:
            return
        tbl = u32(G_SOUNDS_TABLE)
        cnt = u32(G_SOUNDS_COUNT)
        etbl = u32(G_SOUND_ENV_TABLE)
        ecnt = u32(G_SOUND_ENV_COUNT)
        if not tbl or not etbl or cnt == 0 or ecnt == 0:
            return
        st["tbl_dumped"] = True
        raw_s = mem(tbl, cnt * SOUND_HDR_SIZE)
        h_s = hashlib.sha256()
        for i in range(cnt):
            base = i * SOUND_HDR_SIZE
            # Static parsed columns + post-pass baseSoundId (+0x60..+0x63) + numBlocks (+0x80).
            # Exclude +0x50 (Stereo) because SoundParseWavHdr can overwrite it from RIFF headers.
            h_s.update(raw_s[base : base + 0x50])
            h_s.update(raw_s[base + 0x51 : base + 0x64])
            h_s.update(raw_s[base + 0x80 : base + 0x81])
        raw_e = mem(etbl, ecnt * SOUND_ENV_SIZE)
        h_e = hashlib.sha256(raw_e).hexdigest()
        overlaps = {}
        for sid in OVERLAP_SIDS:
            if sid < cnt:
                base = sid * SOUND_HDR_SIZE
                gs = raw_s[base + 0x3D]
                bsid = struct.unpack_from("<i", raw_s, base + 0x60)[0]
                nb = raw_s[base + 0x80]
                overlaps[str(sid)] = [gs, bsid, nb]
        chan_flags = [u32(G_SOUND_CHANNELS + i * 0x20 + 4) for i in range(16)]
        emit("AUTBL", {
            "where": where,
            "sounds_count": cnt,
            "env_count": ecnt,
            "min_song": s32(G_MIN_SONG_ID),
            "max_song": s32(G_MAX_SONG_ID),
            "resume_ptr": u32(G_MUSIC_RESUME),
            "cache_limit": u32(G_CACHE_LIMIT),
            "sounds_sha": h_s.hexdigest(),
            "env_sha": h_e,
            "overlaps": overlaps,
            "chan_flags": chan_flags,
        })

    # --- Town NPC scanner for d2pilot.py npc ---
    def on_game_ptr():
        st["game"] = reg("edi")

    def on_plr_npc():
        now = time.time()
        if now - st["npc_t"] < 0.5 or not st["game"]:
            return
        st["npc_t"] = now
        g = st["game"]
        out = []
        heads = struct.unpack("<128I", mem(g + 0x1320, 512))
        for u in heads:
            k = 0
            while u and k < 256:
                k += 1
                try:
                    cls = s32(u + 4)
                    p = u32(u + 0x2C)
                    if cls in TOWN_NPC_CLASSES and p:
                        out.append([cls, u32(u + 0xC), u32(u + 0x10), u16(p + 2), u16(p + 6)])
                except gdb.MemoryError:
                    pass
                u = u32(u + 0xE4)
        if out:
            emit("NPC", {"n": out})
        oheads = struct.unpack("<128I", mem(g + 0x1520, 512))
        for u in oheads:
            k = 0
            while u and k < 512:
                k += 1
                try:
                    cls = s32(u + 4)
                    if cls in WP_CLASSES:
                        sp = u32(u + 0x2C)
                        if sp:
                            room = u32(sp)
                            dr = u32(room + 0x10) if room else 0
                            lid = s32(u32(dr + 0x58) + 0x1D0) if dr else None
                            if (cls, lid) not in st["wps"]:
                                st["wps"].add((cls, lid))
                                emit("OBJP", {"cls": cls, "lid": lid, "x": s32(sp + 0x0C), "y": s32(sp + 0x10)})
                except gdb.MemoryError:
                    pass
                u = u32(u + 0xE4)

    # --- SoundTablesLoad end (0x00482259) & SoundMixerInit end (0x004DFB45) ---
    def on_tbl_load_end():
        dump_tables("SoundTablesLoad")

    def on_mixer_init_end():
        chan_flags = [u32(G_SOUND_CHANNELS + i * 0x20 + 4) for i in range(16)]
        emit("AUMIXINIT", {
            "mixer": u32(G_SOUND_MIXER),
            "mode": s32(G_SOUND_MODE),
            "chan_flags": chan_flags,
        })

    # --- SoundBuildPath (0x00482710 -> 0x00482851) ---
    def on_path_in():
        if st["n_path"] >= 600:
            return
        st["bp_pend"][thn()] = (sreg("ecx"), reg("edx"))

    def on_path_out():
        item = st["bp_pend"].pop(thn(), None)
        if item is None:
            return
        sid, out_buf = item
        st["n_path"] += 1
        emit("AUPATH", {"sid": sid, "path": cstr(out_buf, 96)})

    # --- SoundGroupPick (0x00482680 -> 0x0048268F / 0x004826B6 / 0x00482705) ---
    def on_grp_in():
        if st["n_grp"] >= 1200:
            return
        sid = sreg("ecx")
        tbl = u32(G_SOUNDS_TABLE)
        cnt = u32(G_SOUNDS_COUNT)
        plr = u32(G_CLIENT_PLAYER)
        gs, lp = 0, [0, 0]
        if tbl and 0 <= sid < cnt:
            hdr = tbl + sid * SOUND_HDR_SIZE
            gs = u8(hdr + 0x3D)
            lp = [s32(hdr + 0x64), s32(hdr + 0x68)]
        st["gp_pend"][thn()] = (sid, gs, lp, 1 if tbl else 0, seed_of(plr))

    def on_grp_out():
        item = st["gp_pend"].pop(thn(), None)
        if item is None:
            return
        sid, gs, lp, has_tbl, seed0 = item
        ret = sreg("eax")
        seed1 = seed_of(u32(G_CLIENT_PLAYER))
        st["n_grp"] += 1
        emit("AUGRP", {"sid": sid, "gs": gs, "lp": lp, "tbl": has_tbl, "seed0": seed0, "ret": ret, "seed1": seed1})

    # --- SoundVariantPick (0x004E0590 -> 0x004E05A9 / 0x004E05B6 / 0x004E0641) ---
    def on_var_in():
        npc = reg("ecx")
        mode = sreg("edx")
        cls = u32(npc + 4) if npc else -1
        plr = u32(G_CLIENT_PLAYER)
        act = u32(G_CLIENT_ACT)
        penv = u32(act + 4) if act else 0
        tod = u32(penv) if penv else -1
        eva = NPC_CLASS_TO_VA.get(cls)
        prev_lp = s32(eva + 0x10) if eva else None
        st["vp_pend"][thn()] = (cls, mode, tod, prev_lp, seed_of(plr))

    def on_var_out():
        item = st["vp_pend"].pop(thn(), None)
        if item is None:
            return
        cls, mode, tod, prev_lp, seed0 = item
        ret = sreg("eax")
        eva = NPC_CLASS_TO_VA.get(cls)
        new_lp = s32(eva + 0x10) if eva else None
        seed1 = seed_of(u32(G_CLIENT_PLAYER))
        emit("AUVAR", {
            "cls": cls, "mode": mode, "tod": tod,
            "prev_lp": prev_lp, "seed0": seed0, "ret": ret, "new_lp": new_lp, "seed1": seed1,
        })

    # --- SpeechSoundFromTblKey (0x004E0650 -> 0x004E0672 / 0x004E0675) ---
    def on_sptbl_in():
        st["sp_tbl_pend"][thn()] = (reg("ecx") & 0xFFFF, u32(G_SPEECH_EN))

    def on_sptbl_out():
        item = st["sp_tbl_pend"].pop(thn(), None)
        if item is None:
            return
        key, en = item
        emit("AUSPTBL", {"key": key, "en": en, "ret": sreg("eax")})

    # --- SoundPlay (0x004B9A00 -> 0x004B9AE1 -> 0x004B9B09) ---
    def on_play_in():
        esp = reg("esp")
        st["play_pend"][thn()] = {
            "sid": sreg("ecx"),
            "unit": reg("edx"),
            "caller": u32(esp),
            "delay": s32(esp + 4),
            "flags": u32(esp + 8),
            "off": u32(esp + 12),
        }

    def on_play_pre_add():
        rec = st["play_pend"].get(thn())
        if rec is None:
            return
        node = reg("ebx")
        dx_h, dy_h, dz_h, dsq_h = struct.unpack("<4I", mem(node + 0x0C, 16))
        rec["node"] = node
        rec["node_sid"] = s32(node + 4)
        rec["pre_prio"] = u8(node + 0x3C)
        rec["dx_h"] = dx_h
        rec["dy_h"] = dy_h
        rec["dz_h"] = dz_h
        rec["dsq_h"] = dsq_h

    def on_play_post_add():
        rec = st["play_pend"].pop(thn(), None)
        if rec is None or "node" not in rec:
            return
        node = reg("ebx")
        plr = u32(G_CLIENT_PLAYER)
        u = rec["unit"]
        rec["post_prio"] = u8(node + 0x3C)
        rec["handle"] = u32(node + 0x08)
        rec["is_plr"] = 1 if (u and u == plr) else 0
        rec["utype"] = u32(u) if u else -1
        rec["ucls"] = u32(u + 4) if u else -1
        rec["tick"] = u32(G_SOUND_TICK)
        emit("AUPLAY", rec)

    # --- SoundChannelAlloc (0x004DFB50 -> 0x004DFC0D / 0x004DFC14 / 0x004DFC1C) ---
    def _read_node_prio(va):
        return {
            "addr": va,
            "sid": s32(va + 4),
            "prio": u8(va + 0x3C),
            "dsq_h": u32(va + 0x18),
            "start_tick": u32(va + 0x34),
        }

    def on_alloc_in():
        if st["n_alloc"] >= 900:
            return
        want = reg("ebx")
        inc_va = u32(reg("esp") + 4)
        inc = _read_node_prio(inc_va) if inc_va else None
        raw = mem(G_SOUND_CHANNELS, 16 * 0x20)
        slots = []
        for i in range(16):
            buf_va, flags, node_va = struct.unpack_from("<III", raw, i * 0x20)
            is_play = u32(buf_va + 0x1C) if buf_va else 0
            n_obj = _read_node_prio(node_va) if node_va else None
            slots.append({
                "idx": i, "addr": G_SOUND_CHANNELS + i * 0x20,
                "flags": flags, "is_playing": is_play, "node": n_obj,
            })
        st["alloc_pend"][thn()] = (want, inc, slots)

    def _on_alloc_out(kind):
        item = st["alloc_pend"].pop(thn(), None)
        if item is None:
            return
        want, inc, slots = item
        st["n_alloc"] += 1
        emit("AUALLOC", {"want": want, "inc": inc, "slots": slots, "ret": reg("eax"), "kind": kind})

    # --- Sound3DTo2DPanVol (0x00516830 -> 0x00516948) ---
    def on_panvol_in():
        esp = reg("esp")
        hx, hy, hz = struct.unpack("<3I", mem(esp + 4, 12))
        key = (hx, hy, hz)
        if st["n_panvol"] >= 900 and key in st["seen_panvol"]:
            return
        if st["n_panvol"] >= 1600:
            return
        st["pv_pend"][thn()] = key

    def on_panvol_out():
        key = st["pv_pend"].pop(thn(), None)
        if key is None:
            return
        hx, hy, hz = key
        st["seen_panvol"].add(key)
        st["n_panvol"] += 1
        emit("AUPANVOL", {"x_h": hx, "y_h": hy, "z_h": hz, "atten": sreg("esi"), "pan": sreg("eax")})

    # --- SoundChannelUpdateSpatial (0x004DFEB5 -> 0x004DFFD1) ---
    def on_spat_in():
        if st["n_spat"] >= 1200:
            return
        chan = reg("ebx")
        ebp = reg("ebp")
        node = u32(ebp - 4)
        if not node:
            return
        dx_h, dy_h, dz_h = struct.unpack("<3I", mem(node + 0x0C, 12))
        st["spat_pend"][thn()] = {
            "sid": s32(node + 4),
            "nvol": s32(node + 0x1C),
            "dx_h": dx_h, "dy_h": dy_h, "dz_h": dz_h,
            "occl_h": u32(node + 0x20),
            "sflags": u32(chan + 4),
            "sfx_vol": s32(G_SFX_VOL),
            "music_vol": s32(G_MUSIC_VOL),
            "menu_duck": s32(G_MENU_DUCK),
            "solo_duck": s32(G_SOLO_DUCK),
            "sound_mode": s32(G_SOUND_MODE),
            "bias_3d": s32(G_BIAS_3D),
            "mixer_on": s32(G_SOUND_MIXER),
        }

    def on_spat_out():
        rec = st["spat_pend"].pop(thn(), None)
        if rec is None:
            return
        ebp = reg("ebp")
        rec["final_vol"] = sreg("esi")
        if rec["sflags"] == 0:
            rec["atten"] = s32(ebp - 0x14)
            rec["pan"] = s32(ebp - 0x18)
        else:
            rec["atten"] = None
            rec["pan"] = None
        st["n_spat"] += 1
        emit("AUSPAT", rec)

    # --- SoundBufSetVolume (0x00515827) & SoundBufSetPan (0x005158F4 / 0x00515929 / 0x0051593F) ---
    def on_dbvol():
        if st["n_dbvol"] >= 300:
            return
        buf = reg("esi")
        st["n_dbvol"] += 1
        emit("AUDBVOL", {
            "vol": s32(buf + 0x38),
            "master": s32(G_MASTER_VOL),
            "occl_h": u32(buf + 0x3C),
            "bflags": u32(buf + 0x34),
            "db": sreg("eax"),
        })

    def on_dbpan_r():
        if st["n_dbpan"] >= 300:
            return
        st["n_dbpan"] += 1
        emit("AUDBPAN", {"pan": 255 - s32(reg("ebp") - 4), "db": sreg("eax")})

    def on_dbpan_l():
        if st["n_dbpan"] >= 300:
            return
        st["n_dbpan"] += 1
        emit("AUDBPAN", {"pan": s32(reg("ebp") - 4), "db": sreg("eax")})

    def on_dbpan_c():
        if st["n_dbpan"] >= 300:
            return
        st["n_dbpan"] += 1
        emit("AUDBPAN", {"pan": 128, "db": 0})

    # --- SoundChannelStart play sites (0x004E0325 PCM, 0x004E0348 Stream) ---
    def _on_chstart(is_stream):
        chan = reg("esi")
        hdr = reg("edi")
        node = u32(reg("ebp") - 8)
        emit("AUCHSTART", {
            "sid": s32(node + 4),
            "stream": u8(hdr + 0x4F),
            "loop": u8(hdr + 0x3E),
            "stereo": u8(hdr + 0x50),
            "off": u32(node + 0x24),
            "chan": (chan - G_SOUND_CHANNELS) // 0x20,
            "path": cstr(reg("edx"), 96) if is_stream else "",
        })

    # --- SoundEnvTick transitions ---
    def on_env_amb():
        ebp = reg("ebp")
        emit("AUENV", {
            "kind": "amb",
            "lvl": s32(ebp - 0x14),
            "env": s32(ebp - 0x1C),
            "old_amb": s32(G_CUR_AMB),
            "new_amb": sreg("ebx"),
            "xfade": sreg("esi"),
            "tick": u32(ebp - 0x10),
        })

    def on_env_evt_init_in():
        ebp = reg("ebp")
        edi = reg("edi")
        st["ev_init_pend"][thn()] = (
            sreg("esi"), s32(edi + 0x14), u32(ebp - 0x10), seed_of(u32(G_CLIENT_PLAYER))
        )

    def on_env_evt_init_out():
        item = st["ev_init_pend"].pop(thn(), None)
        if item is None:
            return
        evt, ev_del, tick, seed0 = item
        emit("AUENVEVT", {
            "kind": "init", "evt": evt, "ev_delay": ev_del, "tick": tick,
            "seed0": seed0, "delay": u32(G_EVT_DELAY), "last_tick": u32(G_EVT_LAST),
            "seed1": seed_of(u32(G_CLIENT_PLAYER)),
        })

    def on_env_evt_fire_in():
        ebp = reg("ebp")
        edi = reg("edi")
        st["ev_fire_pend"][thn()] = {
            "evt": s32(G_CUR_EVT), "ev_delay": s32(edi + 0x14),
            "tick": u32(ebp - 0x10), "seed0": seed_of(u32(G_CLIENT_PLAYER)),
        }

    def on_env_evt_fire_pos():
        rec = st["ev_fire_pend"].get(thn())
        if rec is None:
            return
        rec["x"] = sreg("edx")
        rec["y"] = s32(reg("esp"))

    def on_env_evt_fire_out():
        rec = st["ev_fire_pend"].pop(thn(), None)
        if rec is None:
            return
        rec["kind"] = "fire"
        # Breakpoint is at 0x004E45E3 (before `mov [0x7c8c94], eax`), so EAX holds the newly rolled delay.
        rec["next_delay"] = reg("eax")
        rec["seed1"] = seed_of(u32(G_CLIENT_PLAYER))
        emit("AUENVEVT", rec)

    def on_env_pin():
        ebp = reg("ebp")
        edi = reg("edi")
        emit("AUENV", {
            "kind": "pin",
            "old_lvl": s32(G_LAST_ENV_LVL),
            "new_lvl": s32(ebp - 0x14),
            "mat1": s32(edi + 0x1C),
            "mat2": s32(edi + 0x20),
        })

    # --- MusicTick transitions ---
    def on_mus_lvl():
        emit("AUMUS", {
            "kind": "lvl",
            "old_lvl": s32(G_MUS_LVL),
            "new_lvl": sreg("eax"),
            "tick": reg("ebx"),
        })

    def on_mus_song():
        emit("AUMUS", {
            "kind": "song",
            "old_song": s32(G_MUS_SONG),
            "new_song": sreg("esi"),
            "tick": reg("ebx"),
            "enter_tick": u32(G_MUS_ENTER),
            "lvl": s32(G_MUS_LVL),
        })

    def on_mus_blk_in():
        edi = reg("edi")
        b1, b2, b3 = struct.unpack("<3i", mem(edi + 0x54, 12))
        st["mblk_pend"][thn()] = (s32(G_MUS_SONG), sreg("eax"), [b1, b2, b3])

    def on_mus_blk_out():
        item = st["mblk_pend"].pop(thn(), None)
        if item is None:
            return
        song, pos, blocks = item
        new_off = reg("ebx")
        prev_off = st["last_mblk_off"].get(song)
        if st["n_mblk"] < 40 or new_off != prev_off:
            st["n_mblk"] += 1
            st["last_mblk_off"][song] = new_off
            emit("AUMUSBLK", {"song": song, "pos": pos, "blocks": blocks, "new_off": new_off})

    # --- MonSounds & Footsteps & Network ---
    def on_mon_att():
        u = reg("edx")
        emit("AUMATK", {
            "part": "att", "sid": sreg("ecx"),
            "ucls": u32(u + 4) if u else -1,
            "mode": s32(reg("ebp") - 0xC),
            "delay": s32(reg("esp")),
        })

    def on_mon_wea():
        u = reg("edx")
        emit("AUMATK", {
            "part": "wea", "sid": sreg("ecx"),
            "ucls": u32(u + 4) if u else -1,
            "mode": s32(reg("ebp") - 0xC),
            "delay": s32(reg("esp")),
            "vol": sreg("edi"),
            "anim_spd": s16(u + 0x4C) if u else 0,
        })

    def on_mon_hd():
        u = reg("edx")
        ebp = reg("ebp")
        emit("AUMHD", {
            "sid": sreg("ecx"),
            "ucls": u32(u + 4) if u else -1,
            "mode": s32(ebp + 8),
            "delay": s32(reg("esp")),
            "hc": u32(ebp - 0xC),
        })

    def on_mon_neu():
        u = reg("edx")
        emit("AUMNEU", {"sid": sreg("ecx"), "ucls": u32(u + 4) if u else -1})

    def on_fstep_mid():
        if st["n_fstep"] >= 200:
            return
        esi = reg("esi")
        st["fs_pend"][thn()] = (u32(esi), u32(esi + 4), sreg("edi"), sreg("eax"), reg("ebx"))

    def on_fstep_out():
        item = st["fs_pend"].pop(thn(), None)
        if item is None:
            return
        ut, cls, base, mat, run = item
        st["n_fstep"] += 1
        emit("AUFSTEP", {"utype": ut, "ucls": cls, "base": base, "mat": mat, "run": run, "sid": sreg("edi")})

    def on_pkt3f():
        emit("AUPKT3F", {"phrase": reg("edx") & 0xFFFF})

    def on_pkt2c():
        emit("AUPKT2C", {"utype": reg("edx") & 0xFF, "guid": reg("ecx"), "evt": u32(reg("esp")) & 0xFFFF})

    def on_voice():
        edi = sreg("edi")
        if 0x19 <= edi <= 0x20:
            ebx = reg("ebx")
            emit("AUVOICE", {"ucls": u32(ebx + 4) if ebx else -1, "evt": edi, "sid": sreg("esi")})

    # Arm all read-only breakpoints
    Bp(0x0052C312, on_game_ptr)
    Bp(0x0064EA90, on_plr_npc)
    Bp(0x00482259, on_tbl_load_end)
    Bp(0x004DFB45, on_mixer_init_end)

    Bp(0x00482710, on_path_in)
    Bp(0x00482851, on_path_out)

    Bp(0x00482680, on_grp_in)
    Bp(0x0048268F, on_grp_out)
    Bp(0x004826B6, on_grp_out)
    Bp(0x00482705, on_grp_out)

    Bp(0x004E0590, on_var_in)
    Bp(0x004E05A9, on_var_out)
    Bp(0x004E05B6, on_var_out)
    Bp(0x004E0641, on_var_out)

    Bp(0x004E0650, on_sptbl_in)
    Bp(0x004E0672, on_sptbl_out)
    Bp(0x004E0675, on_sptbl_out)

    Bp(0x004B9A00, on_play_in)
    Bp(0x004B9AE1, on_play_pre_add)
    Bp(0x004B9B09, on_play_post_add)

    Bp(0x004DFB50, on_alloc_in)
    Bp(0x004DFC0D, lambda: _on_alloc_out("evict"))
    Bp(0x004DFC14, lambda: _on_alloc_out("free"))
    Bp(0x004DFC1C, lambda: _on_alloc_out("refused"))

    Bp(0x00516830, on_panvol_in)
    Bp(0x00516948, on_panvol_out)

    Bp(0x004DFEB5, on_spat_in)
    Bp(0x004DFFD1, on_spat_out)

    Bp(0x00515827, on_dbvol)
    Bp(0x005158F4, on_dbpan_r)
    Bp(0x00515929, on_dbpan_l)
    Bp(0x0051593F, on_dbpan_c)

    Bp(0x004E0325, lambda: _on_chstart(False))
    Bp(0x004E0348, lambda: _on_chstart(True))

    Bp(0x004E444D, on_env_amb)
    Bp(0x004E4529, on_env_evt_init_in)
    Bp(0x004E4556, on_env_evt_init_out)
    Bp(0x004E4585, on_env_evt_fire_in)
    Bp(0x004E45C1, on_env_evt_fire_pos)
    Bp(0x004E45E3, on_env_evt_fire_out)
    Bp(0x004E45F3, on_env_pin)

    Bp(0x004DCABF, on_mus_lvl)
    Bp(0x004DCB47, on_mus_song)
    Bp(0x004DCCE7, on_mus_blk_in)
    Bp(0x004DCD28, on_mus_blk_out)

    Bp(0x004CB7DC, on_mon_att)
    Bp(0x004CB844, on_mon_wea)
    Bp(0x004CC51B, on_mon_hd)
    Bp(0x004CB672, on_mon_neu)

    Bp(0x004CAF19, on_fstep_mid)
    Bp(0x004CAF46, on_fstep_out)

    Bp(0x0054C0A2, on_pkt3f)
    Bp(0x0045E11B, on_pkt2c)
    Bp(0x004CBA46, on_voice)

    emit("AURDY", {
        "rev": REV,
        "dev": u32(G_SOUND_DEVICE),
        "mixer": u32(G_SOUND_MIXER),
        "list_active": u32(G_SOUND_LIST_ACTIVE),
        "mode": s32(G_SOUND_MODE),
        "sfx_vol": s32(G_SFX_VOL),
        "music_vol": s32(G_MUSIC_VOL),
        "bias_3d": s32(G_BIAS_3D),
        "master_vol": s32(G_MASTER_VOL),
        "cache_limit": u32(G_CACHE_LIMIT),
        "speech_en": u32(G_SPEECH_EN),
        "sounds_tbl": u32(G_SOUNDS_TABLE),
        "sounds_cnt": u32(G_SOUNDS_COUNT),
        "env_tbl": u32(G_SOUND_ENV_TABLE),
        "env_cnt": u32(G_SOUND_ENV_COUNT),
    })
    dump_tables("attach")


_au_main()
