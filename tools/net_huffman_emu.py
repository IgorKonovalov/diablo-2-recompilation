#!/usr/bin/env python3
"""ADR-0015 p-code emulation harness and independent reference codec for 1.14d LAN framing & Huffman.

Exercises Game.exe's own unmodified code via tools/ghidra.sh emuboundary:
  - 0x0040B0C0 (Huffman_Init -> 0x0040ADB0 Huffman_BuildTables)
  - 0x0040B1B0 (Huffman_Compress)
  - 0x0040B260 (Huffman_Decompress)
  - 0x0052B330 (NetSendToClient: loopback bypass, raw 0xAF/flags=2 bypass, 1-/2-byte framing)
  - 0x0052AC20 (CltRecvThread framing+decompress loop: 1-/2-byte header, multi-packet stream, partial tail)

Usage:
  python3 -I tools/net_huffman_emu.py generate --out-dir workspace/logs/r76p2
  python3 -I tools/net_huffman_emu.py check --out-dir workspace/logs/r76p2
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import random
import struct
import sys

# Image addresses in pinned Game.exe (base 0x00400000, .data VA 0x00705000 @ file 0x00305000)
DATA_VA = 0x00705000
DATA_OFF = 0x00305000
HUFF_BITLENS_VA = 0x007076C0
HUFF_BITMASKS_VA = 0x007077C0
HUFF_DECPTRS_VA = 0x0075AFA0
HUFF_DECPOOL_VA = 0x0075B3A0
HUFF_CODES_VA = 0x0075B6A0
HUFF_STATS_VA = 0x0075B7A0

G_NET_CTX_VA = 0x00882D08
G_NET_MODE_VA = 0x00882D10
G_CLT_STREAM_BUF_VA = 0x00882B34
G_SECURITY_COOKIE_VA = 0x00749DE0

FN_HUFF_INIT = 0x0040B0C0
FN_HUFF_COMPRESS = 0x0040B1B0
FN_HUFF_DECOMPRESS = 0x0040B260
FN_NET_SEND_TO_CLIENT = 0x0052B330
ADDR_CLT_RECV_LOOP = 0x0052AC20

OBS_FOG_SERVER_SEND = 0x006C03A0
OBS_CLT_LOOPBACK_FRAME = 0x0052AEB0
OBS_CLT_STREAM_FRAME = 0x0052A8D0
OBS_CLT_RECV_LOOP_DONE = 0x0052ACA9
GUARD_FATAL_ASSERT = 0x00408090

# Scratch addresses in unmapped low memory for EmuBoundary
IN_BUF_VA = 0x20000000
OUT_BUF_VA = 0x20002000
STREAM_BUF_VA = 0x20004000  # 0x7BC bytes: data[0x7B8] + u32 used at +0x7B8

# EmuBoundary stack constants
EMU_STACK = 0x7FF00000
EMU_EBP_DEFAULT = 0x7FF00800
# For NetSendToClient(flags, cid, buf, len): EmuBoundary sets ESP = 0x7FF00000 (return sentinel at [ESP],
# args at [ESP+4..]); push ebp; mov ebp, esp -> EBP = 0x7FEFFFFC.
NETSEND_EBP = EMU_STACK - 4  # 0x7FEFFFFC
NETSEND_WIRE_BASE = NETSEND_EBP - 0x410  # [ebp - 0x410] = 0x7FEFFBEC

# For CltRecvThread loop at 0x0052AC20 with r ebp = 0x7FF00B00 (above ESP = 0x7FF00000 so callee stack frames
# grow downward below 0x7FF00000 and stay disjoint from raw_buf[0..0x9BF] at [ebp-0x9C4..ebp-4]):
RECV_EBP = 0x7FF00B00
RECV_RAW_BASE = RECV_EBP - 0x9C4  # 0x7FF0013C
RECV_PENDING_VA = RECV_EBP - 0x9C8  # 0x7FF00138


def read_image_huff_tables(exe_path: Path) -> tuple[list[int], list[int]]:
    with exe_path.open("rb") as f:
        f.seek(DATA_OFF + (HUFF_BITLENS_VA - DATA_VA))
        lens = list(f.read(256))
        masks = list(struct.unpack("<16I", f.read(64)))
    return lens, masks


@dataclass
class HuffTables:
    bit_lens: list[int]
    codes: list[int]
    dec_ptrs: list[int]  # offsets relative to HUFF_DECPOOL_VA
    dec_pool: bytes


def build_huffman_tables(bit_lens: list[int]) -> HuffTables:
    """Reference implementation of 0x0040ADB0 (Huffman_BuildTables)."""
    assert len(bit_lens) == 256
    assert all(1 <= b <= 15 for b in bit_lens)
    counts = [0] * 16
    for b in bit_lens:
        counts[b] += 1
    starts = [0] * 16
    acc = 0
    for length in range(15, 0, -1):
        starts[length] = acc
        acc += counts[length]
    sorted_sym = [0] * 256
    for sym in range(256):
        L = bit_lens[sym]
        sorted_sym[starts[L]] = sym
        starts[L] += 1
    sorted_len = [bit_lens[s] for s in sorted_sym]

    codes = [0] * 256
    codes[sorted_sym[0]] = 0
    for i in range(255):
        codes[sorted_sym[i + 1]] = (codes[sorted_sym[i]] + 1) >> (sorted_len[i] - sorted_len[i + 1])

    dec_ptrs = [0] * 256
    pool = bytearray()
    for idx in range(255, -1, -1):
        L = sorted_len[idx]
        sym = sorted_sym[idx]
        code = codes[sym]
        if L <= 8:
            shift = 8 - L
            base_prefix = code << shift
            n_slots = 1 << shift
            off = len(pool)
            pool.append(0)
            pool.append(sym)
            for k in range(n_slots):
                dec_ptrs[base_prefix + k] = off
        else:
            extra = L - 8
            prefix = code >> extra
            n_entries = 1 << extra
            if (code & (n_entries - 1)) == 0:
                off = len(pool)
                dec_ptrs[prefix] = off
                pool.append(extra)
                d = 0
                src_idx = idx
                while d < n_entries:
                    s_len = sorted_len[src_idx]
                    s_sym = sorted_sym[src_idx]
                    rep = 1 << (L - s_len)
                    pool.extend([s_sym] * rep)
                    d += rep
                    src_idx += 1
    return HuffTables(bit_lens=list(bit_lens), codes=codes, dec_ptrs=dec_ptrs, dec_pool=bytes(pool))


def huffman_compress(data: bytes, out_cap: int, tbl: HuffTables, *, lsb_first: bool = False) -> bytes | None:
    """Reference implementation of 0x0040B1B0 (Huffman_Compress). Returns None on capacity failure (eax=0)."""
    out = bytearray()
    free_bits = 8
    cur = 0
    rem_cap = out_cap
    for b in data:
        rem = tbl.bit_lens[b]
        code = tbl.codes[b]
        if lsb_first:
            # Perturbed negative-control mode: reverse bit order of codeword
            rev = 0
            for k in range(rem):
                if (code >> k) & 1:
                    rev |= 1 << (rem - 1 - k)
            code = rev
        while rem >= free_bits:
            rem -= free_bits
            if rem_cap == 0:
                return None
            rem_cap -= 1
            out.append((cur | (code >> rem)) & 0xFF)
            free_bits = 8
            cur = 0
        if rem > 0:
            free_bits -= rem
            cur |= (code << free_bits) & 0xFF
    if free_bits < 8:
        if rem_cap == 0:
            return None
        out.append(cur & 0xFF)
    return bytes(out)


def huffman_decompress(comp: bytes, out_cap: int, tbl: HuffTables) -> bytes | None:
    """Reference implementation of 0x0040B260 (Huffman_Decompress). Returns None on capacity failure (eax=0)."""
    out = bytearray()
    acc = 0
    free_bits = 32
    pos = 0
    n = len(comp)
    rem_cap = out_cap
    while True:
        while free_bits >= 8 and pos < n:
            free_bits -= 8
            acc = (acc | (comp[pos] << free_bits)) & 0xFFFFFFFF
            pos += 1
        top = (acc >> 24) & 0xFF
        off = tbl.dec_ptrs[top]
        extra = tbl.dec_pool[off]
        mask = (1 << extra) - 1
        sub = (acc >> (24 - extra)) & mask
        sym = tbl.dec_pool[off + 1 + sub]
        blen = tbl.bit_lens[sym]
        free_bits += blen
        if free_bits > 32:
            return bytes(out)
        if rem_cap == 0:
            return None
        rem_cap -= 1
        out.append(sym)
        acc = (acc << blen) & 0xFFFFFFFF


def frame_encode(
    payload: bytes,
    flags: int,
    tbl: HuffTables,
    *,
    switch_threshold: int = 0xF0,
    lsb_first: bool = False,
) -> bytes:
    """Reference implementation of 0x0052B330 (NetSendToClient) TCP wire encoding."""
    assert len(payload) <= 0x204
    if (flags == 0 and len(payload) > 0 and payload[0] == 0xAF) or flags == 2:
        return payload
    comp = huffman_compress(payload, 0x408, tbl, lsb_first=lsb_first)
    assert comp is not None and len(comp) > 0
    total = len(comp) + 1
    if total < switch_threshold:
        return bytes([total]) + comp
    total += 1
    b0 = ((total >> 8) & 0xFF) | 0xF0
    b1 = total & 0xFF
    return bytes([b0, b1]) + comp


def frame_decode_step(raw: bytes, pos: int, pending: int, tbl: HuffTables) -> tuple[str, int, int, bytes]:
    """One iteration of CltRecvThread's framing+decompress loop at 0x0052AC20."""
    if pending < 2:
        return ("done", pos, pending, b"")
    b0 = raw[pos]
    if b0 < 0xF0:
        frame_len = b0
    else:
        frame_len = ((b0 & 0x0F) << 8) + raw[pos + 1]
    if pending < frame_len:
        return ("wait", pos, pending, b"")
    hdr_len = 1 if frame_len < 0xF0 else 2
    comp = raw[pos + hdr_len : pos + frame_len]
    dec = huffman_decompress(comp, 0x7B8, tbl)
    assert dec is not None
    return ("frame", pos + frame_len, pending - frame_len, dec)


def build_payload_of_comp_len(target_comp_len: int, tbl: HuffTables) -> bytes:
    """Construct a deterministic payload whose compressed length equals target_comp_len bytes."""
    # Byte 0x09 has bit_len == 8 (exactly 1 compressed byte per input byte).
    assert tbl.bit_lens[0x09] == 8
    return bytes([0x09] * target_comp_len)


def generate_cases(exe_path: Path, out_dir: Path, seed: int = 7602) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    lens, masks = read_image_huff_tables(exe_path)
    tbl = build_huffman_tables(lens)
    rng = random.Random(seed)

    mem_lines = [
        "# Memory spec for run:2026-12-20-net-huffman-emu (ADR-0015)",
        f"dword {G_SECURITY_COOKIE_VA:08x} 12345678",
        f"dword {G_NET_CTX_VA:08x} 30000000",
        f"dword {G_NET_MODE_VA:08x} 00000003",
        f"dword {G_CLT_STREAM_BUF_VA:08x} {STREAM_BUF_VA:08x}",
        f"guard {GUARD_FATAL_ASSERT:08x}",
        f"observe {OBS_FOG_SERVER_SEND:08x}",
        f"observe {OBS_CLT_LOOPBACK_FRAME:08x}",
        f"observe {OBS_CLT_STREAM_FRAME:08x}",
        f"observe {OBS_CLT_RECV_LOOP_DONE:08x}",
    ]
    (out_dir / "mem.spec").write_text("\n".join(mem_lines) + "\n")

    cases_lines: list[str] = []
    meta: list[dict] = []

    def add_case(entry: dict, pre_lines: list[str], call_line: str) -> None:
        entry["idx"] = len(meta) + 1  # EmuBoundary prints 1-based case numbers
        meta.append(entry)
        cases_lines.extend(pre_lines)
        cases_lines.append(call_line)

    # Case 0: Huffman_Init() builds g_HuffCodes, g_HuffDecPtrs, g_HuffDecPool from image g_HuffBitLens
    add_case(
        {"kind": "init", "name": "huff_init"},
        [
            f"d {HUFF_CODES_VA:08x} 256",
            f"d {HUFF_DECPTRS_VA:08x} 1024",
            f"d {HUFF_DECPOOL_VA:08x} {len(tbl.dec_pool)}",
        ],
        f"call {FN_HUFF_INIT:08x} 0 0",
    )

    # Direct Huffman_Compress + Huffman_Decompress test vectors
    vectors: list[tuple[str, bytes]] = [
        ("len_0_empty", b""),
        ("len_1_sym00_1bit", b"\x00"),
        ("len_1_sym01_4bit", b"\x01"),
        ("len_1_sym02_6bit_5c", b"\x02"),
        ("len_1_sym03_7bit", b"\x03"),
        ("len_1_sym09_8bit", b"\x09"),
        ("len_1_sym0e_9bit", b"\x0e"),
        ("len_1_sym1b_10bit", b"\x1b"),
        ("len_1_sym2f_11bit_allzero", b"\x2f"),
        ("len_1_symff_6bit", b"\xff"),
        ("align_mod0_8x00", b"\x00" * 8),
        ("align_mod1_1x00", b"\x00" * 1),
        ("align_mod2_2x00", b"\x00" * 2),
        ("align_mod3_3x00", b"\x00" * 3),
        ("align_mod4_4x00", b"\x00" * 4),
        ("align_mod5_5x00", b"\x00" * 5),
        ("align_mod6_6x00", b"\x00" * 6),
        ("align_mod7_7x00", b"\x00" * 7),
        ("all_256_asc", bytes(range(256))),
        ("all_256_desc", bytes(range(255, -1, -1))),
        ("boundary_comp_126", build_payload_of_comp_len(126, tbl)),
        ("boundary_comp_127", build_payload_of_comp_len(127, tbl)),
        ("boundary_comp_128", build_payload_of_comp_len(128, tbl)),
        ("boundary_comp_238_1b_max", build_payload_of_comp_len(238, tbl)),
        ("boundary_comp_239_2b_min", build_payload_of_comp_len(239, tbl)),
        ("boundary_comp_240_2b", build_payload_of_comp_len(240, tbl)),
        ("batch_512_allzero", b"\x00" * 0x200),
        ("batch_512_worst_0x2f", b"\x2f" * 0x200),
        ("batch_512_rand", bytes(rng.randrange(256) for _ in range(0x200))),
        ("batch_516_maxcap_worst", b"\x2f" * 0x204),
        ("batch_516_maxcap_rand", bytes(rng.randrange(256) for _ in range(0x204))),
    ]

    for name, payload in vectors:
        exp_comp = huffman_compress(payload, 0x408, tbl)
        assert exp_comp is not None
        pre = [f"s {OUT_BUF_VA:08x} 1032"]
        if payload:
            pre.append(f"w {IN_BUF_VA:08x} {payload.hex()}")
        else:
            pre.append(f"s {IN_BUF_VA:08x} 4")
        if exp_comp:
            pre.append(f"d {OUT_BUF_VA:08x} {len(exp_comp)}")
        add_case(
            {
                "kind": "compress",
                "name": name,
                "in_hex": payload.hex(),
                "out_cap": 0x408,
                "exp_hex": exp_comp.hex(),
                "exp_ret": len(exp_comp),
            },
            pre,
            f"call {FN_HUFF_COMPRESS:08x} {OUT_BUF_VA:08x} 00000408 {IN_BUF_VA:08x} {len(payload):08x}",
        )

        # Round-trip decompress
        pre_d = [f"s {OUT_BUF_VA:08x} 1032"]
        if exp_comp:
            pre_d.append(f"w {IN_BUF_VA:08x} {exp_comp.hex()}")
        else:
            pre_d.append(f"s {IN_BUF_VA:08x} 4")
        if payload:
            pre_d.append(f"d {OUT_BUF_VA:08x} {len(payload)}")
        add_case(
            {
                "kind": "decompress",
                "name": f"rt_{name}",
                "in_hex": exp_comp.hex(),
                "out_cap": 0x7B8,
                "exp_hex": payload.hex(),
                "exp_ret": len(payload),
            },
            pre_d,
            f"call {FN_HUFF_DECOMPRESS:08x} {OUT_BUF_VA:08x} 000007b8 {IN_BUF_VA:08x} {len(exp_comp):08x}",
        )

    # Overflow / truncation guards + corrupted non-zero trailing pad bit
    # 1) Compress out_cap = 0 on 1-byte input
    add_case(
        {"kind": "compress_ovf", "name": "comp_ovf_cap0", "in_hex": "00", "out_cap": 0, "exp_ret": 0},
        [f"w {IN_BUF_VA:08x} 00", f"s {OUT_BUF_VA:08x} 16"],
        f"call {FN_HUFF_COMPRESS:08x} {OUT_BUF_VA:08x} 00000000 {IN_BUF_VA:08x} 00000001",
    )
    # 2) Compress out_cap = 1 on 2-byte 11-bit input (fails on full-byte emit loop)
    add_case(
        {"kind": "compress_ovf", "name": "comp_ovf_midbyte", "in_hex": "2f2f", "out_cap": 1, "exp_ret": 0},
        [f"w {IN_BUF_VA:08x} 2f2f", f"s {OUT_BUF_VA:08x} 16"],
        f"call {FN_HUFF_COMPRESS:08x} {OUT_BUF_VA:08x} 00000001 {IN_BUF_VA:08x} 00000002",
    )
    # 3) Compress out_cap = 1 on 11-bit symbol 0x2F (1 full byte fits, final partial byte overflows!)
    add_case(
        {"kind": "compress_ovf", "name": "comp_ovf_tailbyte", "in_hex": "2f", "out_cap": 1, "exp_ret": 0},
        [f"w {IN_BUF_VA:08x} 2f", f"s {OUT_BUF_VA:08x} 16"],
        f"call {FN_HUFF_COMPRESS:08x} {OUT_BUF_VA:08x} 00000001 {IN_BUF_VA:08x} 00000001",
    )
    # 4) Decompress out_cap = 0 on 1-byte compressed 0x80 (-> 0x00)
    add_case(
        {"kind": "decompress_ovf", "name": "dec_ovf_cap0", "in_hex": "80", "out_cap": 0, "exp_ret": 0},
        [f"w {IN_BUF_VA:08x} 80", f"s {OUT_BUF_VA:08x} 16"],
        f"call {FN_HUFF_DECOMPRESS:08x} {OUT_BUF_VA:08x} 00000000 {IN_BUF_VA:08x} 00000001",
    )
    # 5) Decompress out_cap = 2 on 3-byte output (0xE0 -> 0x00, 0x00, 0x00)
    add_case(
        {"kind": "decompress_ovf", "name": "dec_ovf_short", "in_hex": "e0", "out_cap": 2, "exp_ret": 0},
        [f"w {IN_BUF_VA:08x} e0", f"s {OUT_BUF_VA:08x} 16"],
        f"call {FN_HUFF_DECOMPRESS:08x} {OUT_BUF_VA:08x} 00000002 {IN_BUF_VA:08x} 00000001",
    )
    # 6) Non-zero trailing padding bit: 0x02 encodes to 010111_00 (0x5C); setting bit 1 -> 0x5E decodes as 0x02, 0x00!
    add_case(
        {
            "kind": "decompress",
            "name": "corrupt_trailing_1bit",
            "in_hex": "5e",
            "out_cap": 16,
            "exp_hex": "0200",
            "exp_ret": 2,
        },
        [f"w {IN_BUF_VA:08x} 5e", f"s {OUT_BUF_VA:08x} 16", f"d {OUT_BUF_VA:08x} 2"],
        f"call {FN_HUFF_DECOMPRESS:08x} {OUT_BUF_VA:08x} 00000010 {IN_BUF_VA:08x} 00000001",
    )

    # NetSendToClient boundary-emulated cases (header framing + loopback bypass + raw bypass)
    netsend_cases: list[tuple[str, int, int, bytes]] = [
        ("loopback_mode1", 1, 1, b"\x02\x00\x01\x02\x03"),
        ("loopback_mode2", 2, 1, b"\xaf\x00"),
        ("tcp_raw_0xaf_flags0", 3, 0, b"\xaf\x01"),
        ("tcp_raw_flags2_0xfb", 3, 2, b"\xfb" + b"\x00" * 15),
        ("tcp_comp_1b_0x02_is_025c", 3, 1, b"\x02"),
        ("tcp_comp_1b_127", 3, 1, build_payload_of_comp_len(127, tbl)),
        ("tcp_comp_1b_128", 3, 1, build_payload_of_comp_len(128, tbl)),
        ("tcp_comp_1b_max_238_wire239", 3, 1, build_payload_of_comp_len(238, tbl)),
        ("tcp_comp_2b_min_239_wire241", 3, 1, build_payload_of_comp_len(239, tbl)),
        ("tcp_comp_2b_240_wire242", 3, 1, build_payload_of_comp_len(240, tbl)),
        ("tcp_comp_flags0_nonaf_b3", 3, 0, b"\xb3\x04\x01\x00\x00\x00\x00\x55\xaa\x55\xaa"),
        ("tcp_comp_max512_rand", 3, 1, bytes(rng.randrange(256) for _ in range(0x200))),
        ("tcp_comp_max516_worst", 3, 1, b"\x2f" * 0x204),
    ]
    for name, net_mode, flags, payload in netsend_cases:
        pre = [
            f"w {G_NET_MODE_VA:08x} {struct.pack('<I', net_mode).hex()}",
            f"w {IN_BUF_VA:08x} {payload.hex()}",
        ]
        if net_mode in (1, 2):
            add_case(
                {
                    "kind": "netsend_loopback",
                    "name": name,
                    "net_mode": net_mode,
                    "flags": flags,
                    "in_hex": payload.hex(),
                    "exp_obs": OBS_CLT_LOOPBACK_FRAME,
                },
                pre,
                f"call {FN_NET_SEND_TO_CLIENT:08x} 0 0 {flags:08x} 00000007 {IN_BUF_VA:08x} {len(payload):08x}",
            )
        else:
            exp_wire = frame_encode(payload, flags, tbl)
            if (flags == 0 and payload[0] == 0xAF) or flags == 2:
                # Raw send passes IN_BUF_VA directly
                pre.append(f"d {IN_BUF_VA:08x} {len(exp_wire)}")
                wire_dump_va = IN_BUF_VA
            else:
                # Compressed send writes at [ebp-0x40f] (1-byte hdr) or [ebp-0x410] (2-byte hdr)
                hdr_off = 1 if len(exp_wire) < 0xF0 else 0
                wire_dump_va = NETSEND_WIRE_BASE + hdr_off
                pre.append(f"d {wire_dump_va:08x} {len(exp_wire)}")
            add_case(
                {
                    "kind": "netsend_tcp",
                    "name": name,
                    "net_mode": net_mode,
                    "flags": flags,
                    "in_hex": payload.hex(),
                    "exp_obs": OBS_FOG_SERVER_SEND,
                    "exp_wire_hex": exp_wire.hex(),
                    "exp_wire_va": wire_dump_va,
                },
                pre,
                f"call {FN_NET_SEND_TO_CLIENT:08x} 0 0 {flags:08x} 00000007 {IN_BUF_VA:08x} {len(payload):08x}",
            )

    # CltRecvThread header-decoder + decompressor loop (0x0052AC20):
    # Test multi-packet concatenated stream (3 frames: 1-byte max 239B, 2-byte min 241B, 1-byte 0x02, + partial 4th frame)
    p1 = build_payload_of_comp_len(238, tbl)  # wire 239 (0xEF)
    p2 = build_payload_of_comp_len(239, tbl)  # wire 241 (0xF0 0xF1)
    p3 = b"\x02\x00\x01\xff"
    p4 = b"\x2f" * 40  # wire > 50 bytes, we'll append only first 10 bytes as partial tail!
    f1 = frame_encode(p1, 1, tbl)
    f2 = frame_encode(p2, 1, tbl)
    f3 = frame_encode(p3, 1, tbl)
    f4_partial = frame_encode(p4, 1, tbl)[:10]
    concat_stream = f1 + f2 + f3 + f4_partial

    pos = 0
    pending = len(concat_stream)
    for step_idx, (step_name, exp_kind, exp_dec) in enumerate([
        ("concat_frame1_1b_239", "frame", p1),
        ("concat_frame2_2b_241", "frame", p2),
        ("concat_frame3_1b_short", "frame", p3),
        ("concat_frame4_partial_wait", "wait", b""),
    ]):
        pre = [
            f"w {RECV_RAW_BASE:08x} {concat_stream.hex()}",
            f"w {RECV_PENDING_VA:08x} {struct.pack('<I', pending).hex()}",
            f"w {STREAM_BUF_VA:08x} {'00' * 4}",
            f"s {STREAM_BUF_VA:08x} {0x7BC}",
            f"w {STREAM_BUF_VA + 0x7B8:08x} 00000000",
            f"r ebp {RECV_EBP:08x}",
            f"r ebx {pos:08x}",
            f"d {RECV_PENDING_VA:08x} 4",
            f"d {STREAM_BUF_VA + 0x7B8:08x} 4",
        ]
        if exp_dec:
            pre.append(f"d {STREAM_BUF_VA:08x} {len(exp_dec)}")
        kind_out, next_pos, next_pending, ref_dec = frame_decode_step(concat_stream, pos, pending, tbl)
        assert kind_out == exp_kind and ref_dec == exp_dec
        add_case(
            {
                "kind": "recv_loop",
                "name": step_name,
                "start_pos": pos,
                "start_pending": pending,
                "exp_obs": OBS_CLT_STREAM_FRAME if exp_kind == "frame" else OBS_CLT_RECV_LOOP_DONE,
                "exp_next_pos": next_pos,
                "exp_next_pending": next_pending,
                "exp_dec_hex": exp_dec.hex(),
            },
            pre,
            f"call {ADDR_CLT_RECV_LOOP:08x} 0 0",
        )
        pos, pending = next_pos, next_pending

    # Also test max 0x204 worst-case frame decode in CltRecvThread loop
    p_max = b"\x2f" * 0x204
    f_max = frame_encode(p_max, 1, tbl)
    add_case(
        {
            "kind": "recv_loop",
            "name": "recv_max516_worst",
            "start_pos": 0,
            "start_pending": len(f_max),
            "exp_obs": OBS_CLT_STREAM_FRAME,
            "exp_next_pos": len(f_max),
            "exp_next_pending": 0,
            "exp_dec_hex": p_max.hex(),
        },
        [
            f"w {RECV_RAW_BASE:08x} {f_max.hex()}",
            f"w {RECV_PENDING_VA:08x} {struct.pack('<I', len(f_max)).hex()}",
            f"s {STREAM_BUF_VA:08x} {0x7BC}",
            f"w {STREAM_BUF_VA + 0x7B8:08x} 00000000",
            f"r ebp {RECV_EBP:08x}",
            f"r ebx 00000000",
            f"d {RECV_PENDING_VA:08x} 4",
            f"d {STREAM_BUF_VA + 0x7B8:08x} 4",
            f"d {STREAM_BUF_VA:08x} {len(p_max)}",
        ],
        f"call {ADDR_CLT_RECV_LOOP:08x} 0 0",
    )

    (out_dir / "cases.txt").write_text("\n".join(cases_lines) + "\n")
    (out_dir / "cases.meta.json").write_text(json.dumps({"seed": seed, "cases": meta}, indent=2) + "\n")
    print(f"Generated {len(meta)} cases into {out_dir} (dec_pool={len(tbl.dec_pool)} bytes)")


def parse_emuboundary_out(path: Path) -> tuple[dict[int, dict], list[str], list[str]]:
    cases: dict[int, dict] = {}
    reads: list[str] = []
    writes: list[str] = []
    cur: dict | None = None
    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("C "):
            parts = line.split()
            idx = int(parts[1])
            cur = {"idx": idx, "line": line, "parts": parts, "args_hex": "", "dumps": {}}
            cases[idx] = cur
        elif line.startswith("A ") and cur is not None:
            cur["args_hex"] = line[2:].strip()
        elif line.startswith("D ") and cur is not None:
            _, addr_s, hex_s = line.split(None, 2)
            cur["dumps"][int(addr_s, 16)] = bytes.fromhex(hex_s)
        elif line.startswith("R "):
            reads.append(line)
        elif line.startswith("W "):
            writes.append(line)
    return cases, reads, writes


def parse_kv(parts: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for p in parts:
        if "=" in p:
            k, v = p.split("=", 1)
            if k in ("pop", "steps"):
                out[k] = int(v)
            else:
                out[k] = int(v, 16)
    return out


def check_cases(exe_path: Path, out_dir: Path) -> int:
    lens, masks = read_image_huff_tables(exe_path)
    tbl = build_huffman_tables(lens)
    meta_doc = json.loads((out_dir / "cases.meta.json").read_text())
    meta = meta_doc["cases"]
    emu_cases, reads, writes = parse_emuboundary_out(out_dir / "emu-out.txt")

    errors: list[str] = []
    summary_lines: list[str] = []
    counts = {"init": 0, "compress": 0, "decompress": 0, "compress_ovf": 0, "decompress_ovf": 0, "netsend_loopback": 0, "netsend_tcp": 0, "recv_loop": 0}

    for m in meta:
        idx = m["idx"]
        kind = m["kind"]
        name = m["name"]
        counts[kind] += 1
        ec = emu_cases.get(idx)
        if ec is None:
            errors.append(f"Case {idx} ({name}): missing from emu-out.txt")
            continue
        parts = ec["parts"]
        kv = parse_kv(parts)

        if kind == "init":
            if "STOP" in parts or "OBS" in parts:
                errors.append(f"Case {idx} ({name}): did not return cleanly: {ec['line']}")
                continue
            got_codes = list(ec["dumps"][HUFF_CODES_VA])
            got_ptrs = list(struct.unpack("<256I", ec["dumps"][HUFF_DECPTRS_VA]))
            got_pool = ec["dumps"][HUFF_DECPOOL_VA]
            exp_ptrs = [HUFF_DECPOOL_VA + off for off in tbl.dec_ptrs]
            if got_codes != tbl.codes:
                errors.append(f"Case {idx} ({name}): g_HuffCodes mismatch")
            if got_ptrs != exp_ptrs:
                errors.append(f"Case {idx} ({name}): g_HuffDecPtrs mismatch")
            if got_pool != tbl.dec_pool:
                errors.append(f"Case {idx} ({name}): g_HuffDecPool mismatch")
            summary_lines.append(
                f"INIT eax=0x{kv['eax']:x} pop={kv['pop']} codes=256/256 dec_ptrs=256/256 dec_pool={len(got_pool)}/{len(tbl.dec_pool)}B OK"
            )
        elif kind in ("compress", "decompress"):
            if "STOP" in parts or "OBS" in parts:
                errors.append(f"Case {idx} ({name}): abnormal exit: {ec['line']}")
                continue
            if kv["eax"] != m["exp_ret"] or kv["pop"] != 8:
                errors.append(f"Case {idx} ({name}): eax={kv['eax']} exp={m['exp_ret']} pop={kv['pop']}")
            exp_bytes = bytes.fromhex(m["exp_hex"])
            if exp_bytes:
                got_bytes = ec["dumps"].get(OUT_BUF_VA, b"")
                if got_bytes != exp_bytes:
                    errors.append(f"Case {idx} ({name}): output bytes mismatch (got {got_bytes[:16].hex()} exp {exp_bytes[:16].hex()})")
        elif kind in ("compress_ovf", "decompress_ovf"):
            if "STOP" in parts or "OBS" in parts:
                errors.append(f"Case {idx} ({name}): abnormal exit: {ec['line']}")
                continue
            if kv["eax"] != 0 or kv["pop"] != 8:
                errors.append(f"Case {idx} ({name}): expected eax=0 pop=8, got {ec['line']}")
        elif kind == "netsend_loopback":
            if len(parts) < 5 or parts[3] != "OBS" or int(parts[4], 16) != m["exp_obs"]:
                errors.append(f"Case {idx} ({name}): expected OBS {m['exp_obs']:08x}, got {ec['line']}")
                continue
            in_len = len(bytes.fromhex(m["in_hex"]))
            if kv["ecx"] != IN_BUF_VA or kv["edx"] != in_len:
                errors.append(f"Case {idx} ({name}): loopback args ecx={kv['ecx']:08x} edx={kv['edx']:x}")
        elif kind == "netsend_tcp":
            if len(parts) < 5 or parts[3] != "OBS" or int(parts[4], 16) != m["exp_obs"]:
                errors.append(f"Case {idx} ({name}): expected OBS {m['exp_obs']:08x}, got {ec['line']}")
                continue
            stk = struct.unpack("<5I", bytes.fromhex(ec["args_hex"])[:20])
            # stk = (ret, net_ctx, cid, wire_ptr, wire_len)
            exp_wire = bytes.fromhex(m["exp_wire_hex"])
            if stk[1] != 0x30000000 or stk[2] != 7 or stk[3] != m["exp_wire_va"] or stk[4] != len(exp_wire):
                errors.append(
                    f"Case {idx} ({name}): Fog_ServerSend args mismatch stk={[hex(x) for x in stk]} exp_va={m['exp_wire_va']:08x} exp_len={len(exp_wire)}"
                )
            got_wire = ec["dumps"].get(m["exp_wire_va"], b"")
            if got_wire != exp_wire:
                errors.append(f"Case {idx} ({name}): wire bytes mismatch")
        elif kind == "recv_loop":
            if len(parts) < 5 or parts[3] != "OBS" or int(parts[4], 16) != m["exp_obs"]:
                errors.append(f"Case {idx} ({name}): expected OBS {m['exp_obs']:08x}, got {ec['line']}")
                continue
            got_pending = struct.unpack("<I", ec["dumps"][RECV_PENDING_VA])[0]
            got_used = struct.unpack("<I", ec["dumps"][STREAM_BUF_VA + 0x7B8])[0]
            exp_dec = bytes.fromhex(m["exp_dec_hex"])
            if kv["ebx"] != m["exp_next_pos"] or got_pending != m["exp_next_pending"] or got_used != len(exp_dec):
                errors.append(
                    f"Case {idx} ({name}): ebx={kv['ebx']}({m['exp_next_pos']}) pending={got_pending}({m['exp_next_pending']}) used={got_used}({len(exp_dec)})"
                )
            if exp_dec and ec["dumps"].get(STREAM_BUF_VA, b"") != exp_dec:
                errors.append(f"Case {idx} ({name}): decompressed stream bytes mismatch")

    # Verify traced reads/writes (ADR-0015 condition 2)
    # Allowed image/bss addresses:
    # - 0x007076C0..0x007077BF (g_HuffBitLens, .data)
    # - 0x007077C0..0x007077FF (g_HuffBitMasks, .data)
    # - 0x0075AFA0..0x0075B79F (g_HuffDecPtrs, g_HuffDecPool, g_HuffCodes, .bss)
    # - 0x0075B7A0..0x0075BFB7 (Huffman stats counters written by 0x0040B0C0 and 0x0040B130, .bss)
    def allowed_addr(addr: int, size: int) -> bool:
        lo, hi = addr, addr + size
        ranges = [
            (0x007076C0, 0x007077C0),
            (0x007077C0, 0x00707800),
            (0x0075AFA0, 0x0075B3A0),
            (0x0075B3A0, 0x0075B6A0),
            (0x0075B6A0, 0x0075B7A0),
            (0x0075B7A0, 0x0075BFB8),
        ]
        return any(lo >= a and hi <= b for a, b in ranges)

    unaccounted_r = []
    unaccounted_w = []
    for rline in reads:
        _, pc_s, addr_s, sz_s, _ = rline.split()
        if not allowed_addr(int(addr_s, 16), int(sz_s)):
            unaccounted_r.append(rline)
    for wline in writes:
        _, pc_s, addr_s, sz_s, _ = wline.split()
        if not allowed_addr(int(addr_s, 16), int(sz_s)):
            unaccounted_w.append(wline)
    if unaccounted_r:
        errors.append(f"Unaccounted reads: {unaccounted_r[:5]}")
    if unaccounted_w:
        errors.append(f"Unaccounted writes: {unaccounted_w[:5]}")

    # Negative controls (ADR-0015 condition 4)
    neg_lsb_fails = 0
    neg_hdr_fails = 0
    neg_tbl_fails = 0
    bad_lens = list(lens)
    bad_lens[0x00], bad_lens[0x01] = bad_lens[0x01], bad_lens[0x00]
    bad_tbl = build_huffman_tables(bad_lens)
    for m in meta:
        if m["kind"] == "compress" and m["in_hex"]:
            inp = bytes.fromhex(m["in_hex"])
            exp = bytes.fromhex(m["exp_hex"])
            if huffman_compress(inp, 0x408, tbl, lsb_first=True) != exp:
                neg_lsb_fails += 1
            if huffman_compress(inp, 0x408, bad_tbl) != exp:
                neg_tbl_fails += 1
        if m["kind"] == "netsend_tcp" and m["flags"] == 1:
            inp = bytes.fromhex(m["in_hex"])
            exp = bytes.fromhex(m["exp_wire_hex"])
            if frame_encode(inp, 1, tbl, switch_threshold=0x80) != exp:
                neg_hdr_fails += 1
    if neg_lsb_fails == 0 or neg_hdr_fails == 0 or neg_tbl_fails == 0:
        errors.append(f"Negative controls failed to separate: lsb={neg_lsb_fails} hdr={neg_hdr_fails} tbl={neg_tbl_fails}")

    report = [
        "=== NET HUFFMAN & FRAMING ADR-0015 EMULATION CHECK ===",
        f"SEED {meta_doc['seed']} TOTAL_CASES {len(meta)} COUNTS {counts}",
        *summary_lines,
        f"TRACED_ACCESSES reads={len(reads)} writes={len(writes)} unaccounted_reads={len(unaccounted_r)} unaccounted_writes={len(unaccounted_w)}",
        f"NEGATIVE_CONTROLS lsb_first_mismatches={neg_lsb_fails} hdr_0x80_switch_mismatches={neg_hdr_fails} swapped_bitlen_mismatches={neg_tbl_fails}",
        f"ERRORS {len(errors)}",
        *errors,
        "RESULT OK" if not errors else "RESULT FAIL",
    ]
    report_text = "\n".join(report) + "\n"
    (out_dir / "check-huffman-emu.txt").write_text(report_text)
    print(report_text, end="")
    return 0 if not errors else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["generate", "check"])
    ap.add_argument("--exe", type=Path, default=Path("workspace/install/app/game.exe"))
    ap.add_argument("--out-dir", type=Path, default=Path("workspace/logs/r76p2"))
    ap.add_argument("--seed", type=int, default=7602)
    args = ap.parse_args()
    if args.cmd == "generate":
        generate_cases(args.exe, args.out_dir, args.seed)
        return 0
    return check_cases(args.exe, args.out_dir)


if __name__ == "__main__":
    sys.exit(main())
