# Read-only gdb Python packet logger for Plan 0061 Phase 2 (net/0001 and net/0002 runtime verification).
# Strictly read-only (ADR-0003, review-fixes rule 17): zero memory or register writes.
# Sourced by tools/gdb/netmsg.gdb after tools/gdb/pilot.py.
#
# Emitted lines (all addresses refer to pinned 1.14d game.exe, image base 0x400000):
#   RDY                           emitted once when breakpoints arm (readiness line, rule 16)
#   CSZ <seq> <avail> <ret> <sz> <hex>
#                                 0x0052B119 / 0x0052B124 inside sub_0052B100_SrvPacketFrame around
#                                 `call 0x0052BC20` (sub_0052BC20_SrvPacketGetSize): input buffer slice
#                                 (ECX=buf, ESI=avail) and sizer output (EAX=ret, [ebp-4]=out_size)
#   C2S <seq> <len> <hex> f=<f> ret=0x<ret> plr=0x<player>
#                                 0x0054D750 sub_0054D750_SrvPacketDispatch entry (before `push ebp`):
#                                 ECX=game, EDX=player, [esp]=ret (0x0053F45E in SrvProcessClientMessage),
#                                 [esp+4]=pkt_buf, [esp+8]=pkt_len, f=s32(game+0xA8)
#   C2SR <seq> 0x<op> rc=<eax> f=<f>
#                                 0x0054D81A inside SrvPacketDispatch right after `call eax`
#                                 (g_SrvPacketTable[ebx].handler): EBX=op, EAX=handler return code
#   S2C <seq> <len> <hex> f=<f> cli=0x<edi> ret=0x<ret0> caller=0x<ret1>
#                                 0x0053B280 sub_0053B280_ClientQueuePacket entry (before `push ebp`)
#                                 when EDI (client) != 0: [esp]=ret0 (immediate builder call site),
#                                 [ebp+4]=ret1 (outer builder caller), [esp+4]=pkt_buf, [esp+8]=pkt_len
#   S2CNULL <seq> <len> f=<f> ret=0x<ret0> caller=0x<ret1>
#                                 0x0053B280 when EDI == 0 (early return without queuing)
#   CLF <seq> <len> <hex> ns_ret=0x<caller>
#                                 0x0052AEB0 sub_0052AEB0_CltLoopbackFrame entry (before `push ebp`):
#                                 ECX=batch_buf, EDX=batch_len, [ebp+4]=NetSendToClient caller
#                                 (0x0052E3BA in ClientFlushPackets, 0x0053B256 in SendDirectExit06, etc.)
#   CPD <seq> <avail> <ret> <sz> <hex>
#                                 0x0045F807 inside sub_0045F7B0_CltPacketDispatch Stage-1 loop right
#                                 after `call 0x0052B920` (sub_0052B920_CltPacketGetSize): EDI=pkt,
#                                 ESI=avail, EAX=ret_ok, [ebp-0x1c]=out_size
#   CDU <seq> <sz> <hex> f2=0x<eax> ut=<ut> uid=<uid> stride=<stride>
#                                 0x0045FAE0 inside sub_0045FA40_CltDeferredUnitDispatch Stage-2 loop
#                                 at `call eax` (g_ClientPktHandlers[op].f2): EAX=f2, ECX=unit, EDX=slot,
#                                 [ebp-4]=out_size, [0x007A5230]=deferred slot stride (26)
#   TO / GBX / TICK / NPC / OBJP / OBJS
#                                 lightweight read-only pilot navigation lines for tools/d2pilot.py npc
import json
import struct
import time

import gdb

MAX_CAPTURE_BYTES = 520

# Town NPC MonStats rows (+0x0D interact bit 1) and waypoint Objects rows for tools/d2pilot.py npc
_NPC_CLASSES = {
    146, 147, 148, 150, 154, 155, 175, 176, 177, 178, 198, 199, 200, 201, 202, 210,
    244, 245, 246, 251, 252, 253, 254, 255, 257, 264, 265, 266, 297, 331, 367, 377,
    378, 405, 406, 408, 511, 512, 513, 514, 515, 520, 521, 527, 537, 538, 539,
}
_WP_CLASSES = {119, 145, 156, 157, 237, 238, 288, 323, 324, 398, 402, 429, 494, 496, 511, 539}


def _netmsg_main():
    inf = gdb.selected_inferior()
    st = {
        "game": 0,
        "csz_seq": 0,
        "c2s_seq": 0,
        "s2c_seq": 0,
        "s2c_null_seq": 0,
        "clf_seq": 0,
        "cpd_seq": 0,
        "cdu_seq": 0,
        "csz_pend": {},
        "c2s_pend": {},
        "t_npc": 0.0,
        "t_obj": 0.0,
        "t_tick": 0.0,
        "wps": set(),
    }

    def mem(addr, n):
        if n <= 0:
            return b""
        return bytes(inf.read_memory(addr, n))

    def u16(addr):
        return struct.unpack("<H", mem(addr, 2))[0]

    def u32(addr):
        return struct.unpack("<I", mem(addr, 4))[0]

    def s32(addr):
        return struct.unpack("<i", mem(addr, 4))[0]

    def reg(name):
        return int(gdb.parse_and_eval("$" + name)) & 0xFFFFFFFF

    def s32_reg(name):
        v = reg(name)
        return v - 0x100000000 if v & 0x80000000 else v

    def th():
        t = gdb.selected_thread()
        return t.num if t else 0

    def cur_frame(game_ptr=0):
        g = game_ptr or st["game"]
        if not g:
            return -1
        try:
            return s32(g + 0xA8)
        except gdb.MemoryError:
            return -1

    def emit_json(tag, obj, flush=False):
        gdb.write("%s %s\n" % (tag, json.dumps(obj, separators=(",", ":"))))
        if flush:
            gdb.flush()

    class Bp(gdb.Breakpoint):
        def __init__(self, addr, fn):
            super().__init__("*0x%08X" % addr, internal=True)
            self.silent = True
            self.fn = fn

        def stop(self):
            try:
                self.fn()
            except Exception as exc:
                gdb.write("LOGERR netmsg %r\n" % (exc,))
                gdb.flush()
            return False

    # --- Game pointer capture -----------------------------------------------------------------
    def on_game_init():
        st["game"] = reg("edi")

    Bp(0x0052C312, on_game_init)

    # --- C2S framing & sizer (SrvPacketFrame 0x0052B119 / 0x0052B124 -> SrvPacketGetSize) -----
    def on_csz_pre():
        st["csz_pend"][th()] = (reg("ecx"), s32_reg("esi"))

    def on_csz_post():
        buf_ptr, avail = st["csz_pend"].pop(th(), (0, 0))
        if not buf_ptr:
            return
        ret_val = s32_reg("eax")
        out_sz = s32(reg("ebp") - 4)
        cap = min(max(avail, 0), MAX_CAPTURE_BYTES)
        raw_hex = mem(buf_ptr, cap).hex()
        st["csz_seq"] += 1
        gdb.write(
            "CSZ %d %d %d %d %s\n"
            % (st["csz_seq"], avail, ret_val, out_sz, raw_hex)
        )

    Bp(0x0052B119, on_csz_pre)
    Bp(0x0052B124, on_csz_post)

    # --- C2S in-game dispatch (SrvPacketDispatch 0x0054D750 / 0x0054D81A) ---------------------
    def on_c2s():
        game = reg("ecx")
        player = reg("edx")
        esp = reg("esp")
        ret = u32(esp)
        pkt_buf = u32(esp + 4)
        pkt_len = u32(esp + 8)
        if game:
            st["game"] = game
        f = cur_frame(game)
        cap = min(pkt_len, MAX_CAPTURE_BYTES)
        raw_hex = mem(pkt_buf, cap).hex() if pkt_buf and cap > 0 else ""
        st["c2s_seq"] += 1
        seq = st["c2s_seq"]
        st["c2s_pend"][th()] = seq
        gdb.write(
            "C2S %d %d %s f=%d ret=0x%08x plr=0x%08x\n"
            % (seq, pkt_len, raw_hex, f, ret, player)
        )

    def on_c2s_ret():
        seq = st["c2s_pend"].pop(th(), 0)
        op = reg("ebx") & 0xFF
        rc = s32_reg("eax")
        gdb.write(
            "C2SR %d 0x%02x rc=%d f=%d\n"
            % (seq, op, rc, cur_frame())
        )

    Bp(0x0054D750, on_c2s)
    Bp(0x0054D81A, on_c2s_ret)

    # --- S2C server batch queue (ClientQueuePacket 0x0053B280) --------------------------------
    def on_s2c():
        cli = reg("edi")
        esp = reg("esp")
        ret0 = u32(esp)
        pkt_buf = u32(esp + 4)
        pkt_len = u32(esp + 8)
        ret1 = 0
        try:
            ebp = reg("ebp")
            if ebp:
                ret1 = u32(ebp + 4)
        except gdb.MemoryError:
            pass
        f = cur_frame()
        if cli == 0:
            st["s2c_null_seq"] += 1
            gdb.write(
                "S2CNULL %d %d f=%d ret=0x%08x caller=0x%08x\n"
                % (st["s2c_null_seq"], pkt_len, f, ret0, ret1)
            )
            return
        cap = min(pkt_len, MAX_CAPTURE_BYTES)
        raw_hex = mem(pkt_buf, cap).hex() if pkt_buf and cap > 0 else ""
        st["s2c_seq"] += 1
        gdb.write(
            "S2C %d %d %s f=%d cli=0x%08x ret=0x%08x caller=0x%08x\n"
            % (st["s2c_seq"], pkt_len, raw_hex, f, cli, ret0, ret1)
        )

    Bp(0x0053B280, on_s2c)

    # --- S2C loopback batch framing (CltLoopbackFrame 0x0052AEB0) -----------------------------
    def on_clf():
        buf_ptr = reg("ecx")
        batch_len = s32_reg("edx")
        ns_caller = 0
        try:
            ebp = reg("ebp")
            if ebp:
                ns_caller = u32(ebp + 4)
        except gdb.MemoryError:
            pass
        cap = min(max(batch_len, 0), MAX_CAPTURE_BYTES)
        raw_hex = mem(buf_ptr, cap).hex() if buf_ptr and cap > 0 else ""
        st["clf_seq"] += 1
        gdb.write(
            "CLF %d %d %s ns_ret=0x%08x\n"
            % (st["clf_seq"], batch_len, raw_hex, ns_caller)
        )

    Bp(0x0052AEB0, on_clf)

    # --- S2C Stage-1 client dispatch (CltPacketDispatch 0x0045F807 after CltPacketGetSize) ----
    def on_cpd():
        ret_ok = s32_reg("eax")
        out_sz = s32(reg("ebp") - 0x1C)
        pkt_ptr = reg("edi")
        avail = s32_reg("esi")
        cap = min(max(avail, 0), MAX_CAPTURE_BYTES)
        raw_hex = mem(pkt_ptr, cap).hex() if pkt_ptr and cap > 0 else ""
        st["cpd_seq"] += 1
        gdb.write(
            "CPD %d %d %d %d %s\n"
            % (st["cpd_seq"], avail, ret_ok, out_sz, raw_hex)
        )

    Bp(0x0045F807, on_cpd)

    # --- S2C Stage-2 per-unit deferred dispatch (CltDeferredUnitDispatch 0x0045FAE0) ----------
    def on_cdu():
        f2_addr = reg("eax")
        unit = reg("ecx")
        slot_ptr = reg("edx")
        out_sz = s32(reg("ebp") - 4)
        stride = u32(0x007A5230)
        utype = u32(unit) if unit else -1
        uguid = u32(unit + 0xC) if unit else 0
        cap = min(max(out_sz, 1), 26)
        raw_hex = mem(slot_ptr, cap).hex() if slot_ptr else ""
        st["cdu_seq"] += 1
        gdb.write(
            "CDU %d %d %s f2=0x%08x ut=%d uid=%u stride=%u\n"
            % (st["cdu_seq"], out_sz, raw_hex, f2_addr, utype, uguid, stride)
        )

    Bp(0x0045FAE0, on_cdu)

    # --- Read-only d2pilot.py npc / waypoint helpers ------------------------------------------
    def on_trade_open():
        esp = reg("esp")
        game = reg("ecx")
        npc = u32(esp + 4)
        if game:
            st["game"] = game
        emit_json(
            "TO",
            {
                "cls": s32(npc + 4) if npc else -1,
                "id": u32(npc + 0xC) if npc else 0,
                "sole": s32(esp + 8),
                "gamble": s32(esp + 12),
            },
            flush=True,
        )

    def on_gamble_done():
        emit_json("GBX", {}, flush=True)

    def on_tick():
        now = time.time()
        if now - st["t_tick"] >= 0.5:
            st["t_tick"] = now
            gdb.write("TICK\n")
            gdb.flush()

    def on_plr_scan():
        now = time.time()
        if now - st["t_npc"] < 0.5 or not st["game"]:
            return
        st["t_npc"] = now
        g = st["game"]
        npcs = []
        heads = struct.unpack("<128I", mem(g + 0x1320, 512))
        for u in heads:
            k = 0
            while u and k < 256:
                k += 1
                try:
                    cls = s32(u + 4)
                    p = u32(u + 0x2C)
                    if cls in _NPC_CLASSES and p:
                        npcs.append([cls, u32(u + 0xC), u32(u + 0x10), u16(p + 2), u16(p + 6)])
                except gdb.MemoryError:
                    pass
                u = u32(u + 0xE4)
        emit_json("NPC", {"n": npcs})
        obj_heads = struct.unpack("<128I", mem(g + 0x1520, 512))
        objs = []
        for u in obj_heads:
            k = 0
            while u and k < 512:
                k += 1
                try:
                    cls = s32(u + 4)
                    sp = u32(u + 0x2C)
                    if sp:
                        objs.append([cls, s32(sp + 0x0C), s32(sp + 0x10)])
                    if cls in _WP_CLASSES and sp:
                        room = u32(sp)
                        lid = (
                            u32(u32(u32(room + 0x10) + 0x58) + 0x1D0)
                            if room and u32(room + 0x10)
                            else None
                        )
                        if (cls, lid) not in st["wps"]:
                            st["wps"].add((cls, lid))
                            emit_json(
                                "OBJP",
                                {
                                    "unit": u,
                                    "cls": cls,
                                    "x": s32(sp + 0x0C),
                                    "y": s32(sp + 0x10),
                                    "mode": u32(u + 0x10),
                                    "lid": lid,
                                },
                            )
                except gdb.MemoryError:
                    pass
                u = u32(u + 0xE4)
        if now - st["t_obj"] >= 2.0:
            st["t_obj"] = now
            emit_json("OBJS", {"o": objs})
        gdb.flush()

    Bp(0x00579430, on_trade_open)
    Bp(0x00578B24, on_gamble_done)
    Bp(0x005380D0, on_tick)
    Bp(0x0064EA90, on_plr_scan)

    gdb.write("RDY\n")
    gdb.flush()


_netmsg_main()
