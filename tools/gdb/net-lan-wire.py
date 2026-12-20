# Read-only gdb Python wire-capture logger for Plan 0076 Phase 3 (net/0004 & net/0005).
# Strictly read-only (ADR-0003, review-fixes rule 17): zero writes to game memory or registers.
# Attached to the TCP/IP host (slot 1) only; captures 100% of raw outgoing TCP send() bytes
# (WTX) and incoming TCP recv() bytes (WRX) for both host (cid=1) and remote joiner (cid=2),
# alongside uncompressed NetSendToClient payloads (NSEND), client->state transitions (CSTATE),
# queue-0 C2S dispatch (Q0), connect/disconnect callbacks (CONN/DISC), live client-side
# HuffmanDecompress samples (HDEC), and lightweight PLRS steering lines for d2pilot.py join.
#
# All addresses refer to pinned 1.14d Game.exe (image base 0x00400000).
import hashlib
import json
import struct
import time

import gdb


def _lan_wire_main():
    inf = gdb.selected_inferior()
    st = {
        "game": 0,
        "nsend_seq": 0,
        "wtx_seq": 0,
        "wrx_seq": 0,
        "cstate_seq": 0,
        "q0_seq": 0,
        "hdec_seq": 0,
        "send_pend": {},
        "hdec_pend": {},
        "t_plrs": 0.0,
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

    class Bp(gdb.Breakpoint):
        def __init__(self, addr, fn):
            super().__init__("*0x%08X" % addr, internal=True)
            self.silent = True
            self.fn = fn

        def stop(self):
            try:
                self.fn()
            except Exception as exc:
                gdb.write("LOGERR lanwire %r\n" % (exc,))
                gdb.flush()
            return False

    class OnceBp(gdb.Breakpoint):
        """Read-only reachability breakpoint: logs first hit and disables itself in gdb."""

        def __init__(self, addr, name, extra_fn=None):
            super().__init__("*0x%08X" % addr, internal=True)
            self.silent = True
            self.addr = addr
            self.name = name
            self.extra_fn = extra_fn

        def stop(self):
            try:
                extra = ""
                if self.extra_fn is not None:
                    extra = " " + str(self.extra_fn())
                gdb.write("HIT 0x%08x %s%s\n" % (self.addr, self.name, extra))
                gdb.flush()
            except Exception as exc:
                gdb.write("LOGERR lanwire_hit %s %r\n" % (self.name, exc))
                gdb.flush()
            self.enabled = False
            return False

    # --- Verify live Huffman tables in process memory on attach -------------------------------
    try:
        lens_b = mem(0x007076C0, 256)
        masks_b = mem(0x007077C0, 64)
        codes_b = mem(0x0075B6A0, 256)
        ptrs_raw = struct.unpack("<256I", mem(0x0075AFA0, 1024))
        ptrs_offs = struct.pack("<256H", *((p - 0x0075B3A0) & 0xFFFF for p in ptrs_raw))
        pool_b = mem(0x0075B3A0, 342)
        gdb.write(
            "HUFFTBL lens=%s masks=%s codes=%s ptrs=%s pool=%s\n"
            % (
                hashlib.sha256(lens_b).hexdigest(),
                hashlib.sha256(masks_b).hexdigest(),
                hashlib.sha256(codes_b).hexdigest(),
                hashlib.sha256(ptrs_offs).hexdigest(),
                hashlib.sha256(pool_b).hexdigest(),
            )
        )
    except Exception as exc:
        gdb.write("LOGERR hufftbl %r\n" % (exc,))

    # --- Server start / connect / disconnect --------------------------------------------------
    def on_srv_start():
        gdb.write("SRVSTART port=%u netmode=%u\n" % (reg("edx"), u32(0x00882D10)))
        gdb.flush()

    def on_conn():
        gdb.write("CONN cid=%u\n" % (reg("edx"),))
        gdb.flush()

    def on_disc():
        gdb.write("DISC cid=%u\n" % (reg("edx"),))
        gdb.flush()

    Bp(0x006C3B50, on_srv_start)
    Bp(0x0052B720, on_conn)
    Bp(0x0052B750, on_disc)

    # --- S2C uncompressed send: NetSendToClient@0x0052B330 ------------------------------------
    def on_nsend():
        esp = reg("esp")
        ret = u32(esp)
        flags = u32(esp + 4) & 0xFF
        cid = u32(esp + 8)
        buf = u32(esp + 12)
        n = u32(esp + 16)
        raw = mem(buf, min(n, 0x400)) if buf and n > 0 else b""
        st["nsend_seq"] += 1
        gdb.write(
            "NSEND %d cid=%u flags=%u len=%u ret=0x%08x %s\n"
            % (st["nsend_seq"], cid, flags, n, ret, raw.hex())
        )

    Bp(0x0052B330, on_nsend)

    # --- S2C raw TCP wire send: FogSelectSend@0x006C3410 -> post-send 0x006C3426 --------------
    def on_wtx_pre():
        slot = reg("edx")
        esp = reg("esp")
        cid = u32(slot) if slot else 0
        sock = u32(slot + 0x10) if slot else 0
        buf = u32(esp + 4)
        n = u32(esp + 8)
        st["send_pend"][th()] = (cid, sock, buf, n)

    def on_wtx_post():
        cid, sock, buf, n = st["send_pend"].pop(th(), (0, 0, 0, 0))
        sent = s32_reg("eax")
        raw = mem(buf, min(sent, 0x800)) if buf and sent > 0 else b""
        st["wtx_seq"] += 1
        gdb.write(
            "WTX %d cid=%u sock=%u req=%u sent=%d %s\n"
            % (st["wtx_seq"], cid, sock, n, sent, raw.hex())
        )

    Bp(0x006C3410, on_wtx_pre)
    Bp(0x006C3426, on_wtx_post)

    # --- C2S raw TCP wire recv: post-recv 0x006C3A68 inside FogSelectServerThread -------------
    def on_wrx():
        slot = reg("esi")
        cid = u32(slot) if slot else 0
        sock = u32(slot + 0x10) if slot else 0
        prev_pend = u32(slot + 0xA8) if slot else 0
        n_recv = s32_reg("eax")
        raw = mem(slot + 0xB0 + prev_pend, min(n_recv, 0x600)) if slot and n_recv > 0 else b""
        st["wrx_seq"] += 1
        gdb.write(
            "WRX %d cid=%u sock=%u n=%d %s\n"
            % (st["wrx_seq"], cid, sock, n_recv, raw.hex())
        )

    Bp(0x006C3A68, on_wrx)

    # --- client->state transitions: ClientSetState@0x005386D0 ---------------------------------
    def on_cstate():
        cli = reg("ecx")
        new_st = reg("edx")
        ret = u32(reg("esp"))
        cid = u32(cli) if cli else 0
        old_st = u32(cli + 4) if cli else 0
        st["cstate_seq"] += 1
        gdb.write(
            "CSTATE %d cid=%u old=%u new=%u ret=0x%08x\n"
            % (st["cstate_seq"], cid, old_st, new_st, ret)
        )
        gdb.flush()

    Bp(0x005386D0, on_cstate)

    # --- Queue-0 C2S dispatch: SrvClientMsgDispatch@0x0053F100 --------------------------------
    def on_q0():
        msg = reg("ecx")
        cid = u32(msg) if msg else 0
        op = mem(msg + 4, 1)[0] if msg else 0
        st["q0_seq"] += 1
        gdb.write("Q0 %d cid=%u op=0x%02x\n" % (st["q0_seq"], cid, op))
        gdb.flush()

    Bp(0x0053F100, on_q0)

    # --- Client-side AF compression activation inside CltRecvThread@0x0052AD01 ----------------
    def on_cltaf():
        comp = reg("eax")
        sock = u32(0x00730AE0)
        conn = u32(0x00882D04)
        sbuf = u32(0x00882B34)
        gdb.write(
            "CLTAF comp=%u sock=%u conn=%u sbuf=0x%08x\n"
            % (comp, sock, conn, sbuf)
        )
        gdb.flush()

    Bp(0x0052AD01, on_cltaf)

    # --- Live HuffmanDecompress samples on host's TCP client (first 25 frames) ----------------
    hdec_bps = []

    def on_hdec_pre():
        esp = reg("esp")
        out_ptr = reg("ecx")
        in_ptr = u32(esp)
        in_len = u32(esp + 4)
        in_raw = mem(in_ptr, min(in_len, 0x600)) if in_ptr and in_len > 0 else b""
        st["hdec_pend"][th()] = (out_ptr, in_raw)

    def on_hdec_post():
        out_ptr, in_raw = st["hdec_pend"].pop(th(), (0, b""))
        out_len = reg("eax")
        out_raw = mem(out_ptr, min(out_len, 0x800)) if out_ptr and out_len > 0 else b""
        st["hdec_seq"] += 1
        gdb.write(
            "HDEC %d in=%u out=%u %s -> %s\n"
            % (st["hdec_seq"], len(in_raw), out_len, in_raw.hex(), out_raw.hex())
        )
        if st["hdec_seq"] >= 25:
            for b in hdec_bps:
                b.enabled = False

    hdec_bps.append(Bp(0x0052AC79, on_hdec_pre))
    hdec_bps.append(Bp(0x0052AC7E, on_hdec_post))

    # --- One-shot reachability hits for net/framing symbols in slot 1 (host) ------------------
    for addr, name, extra in (
        (0x0040B130, "HuffmanRecordStats", None),
        (0x0040B1B0, "HuffmanCompress", None),
        (0x0040B260, "HuffmanDecompress", None),
        (0x0044BAD0, "CltWaitInitAF", None),
        (0x0044BBB0, "CltPollConnect", None),
        (0x0044BC30, "CltInitNetTransport", None),
        (0x0045C520, "CltWriteSavedD2S", None),
        (0x0045C620, "CltRecvSaveChunkB3", None),
        (0x0045C850, "CltSysPacketDispatch", None),
        (0x00477CA0, "ClientGameCreateMsg", None),
        (0x00477DA0, "CltSendEnterGame6B", None),
        (0x00477DD0, "CltSendPing6D", None),
        (0x00477EE0, "CltSendLeaveGame69", None),
        (0x00478040, "CltReadLocalD2S", None),
        (0x004781D0, "CltSendSaveUpload6C", None),
        (0x0052A680, "CltConnectThread", None),
        (0x0052A750, "NetClientInit", None),
        (0x0052A8D0, "CltStreamFrame", None),
        (0x0052AB00, "CltRecvThread", None),
        (0x0052AE00, "CltTcpSend", None),
        (0x0052AE50, "ClientSendMsg", None),
        (0x0052B050, "CltWaitConnectStartRecv", None),
        (0x0052B7A0, "NetServerInit", None),
        (0x0052B7E0, "NetIsLoopback", lambda: "mode=%u" % u32(0x00882D10)),
        (0x0052C210, "SrvLoadClientAct", None),
        (0x0052C260, "SrvSendInitialJoin0100", None),
        (0x0052C330, "SrvValidateCreate67", None),
        (0x0052C690, "SrvValidateJoin68", None),
        (0x0052DB10, "SrvHandleSaveUpload6C", None),
        (0x0052E110, "SendSaveStreamB3", None),
        (0x0052FA50, "SrvJoinGame68", None),
        (0x005303D0, "SrvLeaveGame69", None),
        (0x00538CE0, "ClientAppendSaveChunk", None),
        (0x0053EFF0, "SrvJoinPreCheck", None),
        (0x006BF760, "FogServerCreate", None),
        (0x006C03A0, "FogServerSend", None),
        (0x006C08A0, "FogServerRecvFrame", None),
        (0x006C3470, "FogSelectServerThread", None),
    ):
        OnceBp(addr, name, extra)

    # --- Lightweight PLRS steering output (for tools/d2pilot.py join) -------------------------
    def on_game_tick():
        g = reg("ecx")
        if g:
            st["game"] = g
        now = time.time()
        if now - st["t_plrs"] < 0.5 or not st["game"]:
            return
        st["t_plrs"] = now
        out = []
        for i in range(128):
            u = u32(st["game"] + 0x1120 + 4 * i)
            n = 0
            while u and n < 16:
                d = {
                    "id": u32(u + 0x0C),
                    "u": u,
                    "cls": u32(u + 0x04),
                    "mode": u32(u + 0x10),
                    "dead": mem(u + 0xC6, 1)[0] & 1,
                    "x": None,
                    "y": None,
                    "room": 0,
                    "lid": None,
                }
                path = u32(u + 0x2C)
                if path:
                    d["x"] = u16(path + 2)
                    d["y"] = u16(path + 6)
                    d["room"] = u32(path + 0x1C)
                    dr = u32(d["room"] + 0x10) if d["room"] else 0
                    d["lid"] = s32(u32(dr + 0x58) + 0x1D0) if dr else None
                out.append(d)
                u = u32(u + 0xE4)
                n += 1
        gdb.write(
            "PLRS %s\n"
            % json.dumps({"t": round(now, 2), "p": out, "pty": []}, separators=(",", ":"))
        )
        gdb.flush()

    Bp(0x0052D870, on_game_tick)

    gdb.write("RDY\n")
    gdb.flush()


_lan_wire_main()
