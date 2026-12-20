#!/usr/bin/env python3
"""ADR-0015 p-code emulation harness & checker for Plan 0077 Phase 2 (run:2026-12-20-fonts-emu).

Emulates Game.exe's font lookup, width measurement, height measurement, allowed-char bitmap,
ÿc colour parser (observed at DrawFont 0x004F64B0), word-break predicate, word wrapper
(observed at FOG_Alloc 0x0040B380), truncation helpers, and default.map lookup via
EmuBoundary.java against the independent Python model in tools/font_tbl.py, plus single-branch
negative controls.

Usage:
  python3 -I tools/fonts_emu.py build <merged_root> <out_dir>
  python3 -I tools/fonts_emu.py check <merged_root> <out_dir> <emu_out>
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import font_tbl as ft  # noqa: E402

# Scratch memory layout (outside image .text/.rdata/.data and stack 0x7FE00000..0x7FF01000)
ADDR_FONT16 = 0x10000000
ADDR_FONTEX8 = 0x10002000
ADDR_FONT8 = 0x10004000
ADDR_FONT42 = 0x10006000
ADDR_FONT6 = 0x10008000
ADDR_SYNTH_BSEARCH = 0x1000A000
ADDR_SYNTH_EMPTY = 0x1000C000
ADDR_MAP_PAIRS = 0x10010000
ADDR_MAP_INDICES = 0x10011000
ADDR_FAKE_DC6 = 0x10020000
ADDR_STR = 0x10030000
ADDR_OUT_INT = 0x10032000

# Game.exe addresses
FN_LOOKUP_LATIN = 0x00501650
FN_LOOKUP_BSEARCH = 0x00501690
FN_WIDTH_N = 0x00501730
FN_RAW_WIDTH_N = 0x005017D0
FN_RAW_WIDTH = 0x00501820
FN_TEXT_WIDTH = 0x00501840
FN_LINE_WIDTH = 0x00501910
FN_TEXT_HEIGHT = 0x005019C0
FN_FONT_HEIGHT = 0x00501A40
FN_DRAW_TEXT = 0x00501A80
FN_IS_VALID_CHAR = 0x00502550
FN_WRAP_TEXT = 0x00502970
FN_TRUNC_WIDTH = 0x004FBEE0
FN_TRUNC_ELLIPSIS = 0x00503EC0
FN_IS_WORD_BREAK = 0x00526D30
FN_MAP_TO_UNICODE = 0x00527A50

OBS_DRAW_FONT = 0x004F64B0
OBS_FOG_ALLOC = 0x0040B380
GUARD_EXIT = 0x00681E09

# Globals in Game.exe
G_CURRENT_FONT = 0x0072DFFC
G_LINE_SPACING_NUM = 0x0072E000
G_LINE_HEIGHT_NUM = 0x0072E004
G_PCUR_FONT = 0x00841D88
G_PFN_LOOKUP = 0x00841DA0
G_FONTS = 0x00841DA8  # 14 * 0x14 B
G_WSZ_M = 0x008426DC
G_WSZ_C = 0x008426E0
G_LANG_ID = 0x008829EC
G_LANG_LOADED = 0x008829F0
G_FONTMAP_COUNT = 0x00882B20
G_FONTMAP_PAIRS = 0x00882B24
G_FONTMAP_INDICES = 0x00882B2C


def _u16_hex(units):
    return "".join(struct.pack("<H", u & 0xFFFF).hex() for u in units) + "0000"


def _le32_hex(val):
    return struct.pack("<I", val & 0xFFFFFFFF).hex()


def make_synth_bsearch_tbl():
    """Synthetic 40-glyph Woo! table with distinct glyph[0] (w=5) and glyph[31] (w=19) plus high Unicode."""
    # First 32 records: codes 0x0000..0x001F with distinct widths (glyph[0]=5, glyph[31]=19)
    glyphs = []
    for i in range(32):
        w = 5 if i == 0 else (19 if i == 31 else 7 + (i % 5))
        glyphs.append((i, 0, w, 14, 1, 0, i, 0))
    # 8 sorted high/sparse entries
    extras = [
        (0x0020, 4, 32),
        (0x0041, 11, 33),
        (0x0057, 17, 34),
        (0x006D, 13, 35),
        (0x0410, 12, 36),  # Cyrillic A
        (0x3042, 16, 37),  # Hiragana a
        (0xAC00, 18, 38),  # Hangul ga
        (0xFFFE, 21, 39),  # near-max u16
    ]
    for code, w, frame in extras:
        glyphs.append((code, 0, w, 14, 1, 0, frame, 0))
    out = bytearray(struct.pack("<4sIHBB", b"Woo!", 1, len(glyphs), 14, 0))
    for g in glyphs:
        out += struct.pack("<HBBBBHHI", *g)
    return bytes(out)


def make_synth_empty_tbl():
    """Synthetic Woo! table with count=0, padded with 32 glyph slots so +0x1B2 fallback is in-bounds."""
    out = bytearray(struct.pack("<4sIHBB", b"Woo!", 1, 0, 12, 0))
    for i in range(32):
        w = 23 if i == 31 else 4
        out += struct.pack("<HBBBBHHI", i, 0, w, 12, 1, 0, i, 0)
    return bytes(out)


def load_fonts(merged_root):
    lat = os.path.join(merged_root, "data", "local", "font", "latin")
    files = {
        "font16": (1, ADDR_FONT16, os.path.join(lat, "font16.tbl")),
        "fontexocet8": (11, ADDR_FONTEX8, os.path.join(lat, "fontexocet8.tbl")),
        "font8": (0, ADDR_FONT8, os.path.join(lat, "font8.tbl")),
        "font42": (3, ADDR_FONT42, os.path.join(lat, "font42.tbl")),
        "font6": (6, ADDR_FONT6, os.path.join(lat, "font6.tbl")),
    }
    fonts = {}
    for key, (fid, addr, path) in files.items():
        raw = open(path, "rb").read()
        fonts[key] = {"id": fid, "addr": addr, "path": path, "raw": raw, "parsed": ft.parse_font_tbl(raw)}
    sb_raw = make_synth_bsearch_tbl()
    fonts["synth_bsearch"] = {"id": 12, "addr": ADDR_SYNTH_BSEARCH, "raw": sb_raw, "parsed": ft.parse_font_tbl(sb_raw)}
    se_raw = make_synth_empty_tbl()
    fonts["synth_empty"] = {"id": 13, "addr": ADDR_SYNTH_EMPTY, "raw": se_raw, "parsed": ft.parse_font_tbl(se_raw)}
    fmap_path = os.path.join(lat, "default.map")
    fmap = ft.parse_font_map(open(fmap_path, "rb").read())
    return fonts, fmap


def build_cases(merged_root, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    fonts, fmap = load_fonts(merged_root)

    # Write synthetic tables and parsed map arrays for mem.spec
    sb_path = os.path.join(out_dir, "synth_bsearch.tbl")
    se_path = os.path.join(out_dir, "synth_empty.tbl")
    mp_path = os.path.join(out_dir, "map_pairs.bin")
    mi_path = os.path.join(out_dir, "map_indices.bin")
    with open(sb_path, "wb") as f:
        f.write(fonts["synth_bsearch"]["raw"])
    with open(se_path, "wb") as f:
        f.write(fonts["synth_empty"]["raw"])
    with open(mp_path, "wb") as f:
        for a, b in fmap["pairs"]:
            f.write(struct.pack("<HH", a & 0xFF, b & 0xFF))
    with open(mi_path, "wb") as f:
        for idx in fmap["indices"]:
            f.write(struct.pack("<H", idx))

    mem_lines = [
        "# Plan 0077 Phase 2 (run:2026-12-20-fonts-emu) memory spec",
        f"observe {OBS_DRAW_FONT:08x}",
        f"observe {OBS_FOG_ALLOC:08x}",
        f"guard {GUARD_EXIT:08x}",
        f"const load {ADDR_FONT16:08x} {os.path.abspath(fonts['font16']['path'])}",
        f"const load {ADDR_FONTEX8:08x} {os.path.abspath(fonts['fontexocet8']['path'])}",
        f"const load {ADDR_FONT8:08x} {os.path.abspath(fonts['font8']['path'])}",
        f"const load {ADDR_FONT42:08x} {os.path.abspath(fonts['font42']['path'])}",
        f"const load {ADDR_FONT6:08x} {os.path.abspath(fonts['font6']['path'])}",
        f"const load {ADDR_SYNTH_BSEARCH:08x} {os.path.abspath(sb_path)}",
        f"const load {ADDR_SYNTH_EMPTY:08x} {os.path.abspath(se_path)}",
        f"const load {ADDR_MAP_PAIRS:08x} {os.path.abspath(mp_path)}",
        f"const load {ADDR_MAP_INDICES:08x} {os.path.abspath(mi_path)}",
        # Fake non-zero DC6 handle value
        f"const dword {ADDR_FAKE_DC6:08x} 11223344",
        # g_wszM = L"m", g_wszC = L"c"
        f"const bytes {G_WSZ_M:08x} 6d000000",
        f"const bytes {G_WSZ_C:08x} 63000000",
        # Cached language loaded = 1, default lang = 0 (ENG)
        f"const dword {G_LANG_LOADED:08x} 00000001",
        f"dword {G_LANG_ID:08x} 00000000",
        # default.map globals
        f"const bytes {G_FONTMAP_COUNT:08x} {struct.pack('<H', fmap['count']).hex()}",
        f"const dword {G_FONTMAP_PAIRS:08x} {ADDR_MAP_PAIRS:08x}",
        f"const dword {G_FONTMAP_INDICES:08x} {ADDR_MAP_INDICES:08x}",
        # Default font state (overridden per-case when needed)
        f"dword {G_CURRENT_FONT:08x} 00000001",
        f"dword {G_LINE_SPACING_NUM:08x} 00000010",
        f"dword {G_LINE_HEIGHT_NUM:08x} 00000010",
        f"dword {G_PCUR_FONT:08x} {G_FONTS + 1 * 0x14:08x}",
        f"dword {G_PFN_LOOKUP:08x} {FN_LOOKUP_LATIN:08x}",
    ]
    # Populate g_Fonts[id] for each loaded font
    for key, info in fonts.items():
        base = G_FONTS + info["id"] * 0x14
        mem_lines.append(f"const dword {base + 0x00:08x} {ADDR_FAKE_DC6:08x}")
        mem_lines.append(f"const dword {base + 0x04:08x} {info['addr']:08x}")
        mem_lines.append(f"const dword {base + 0x08:08x} {info['addr']:08x}")
        mem_lines.append(f"const dword {base + 0x0C:08x} {info['addr'] + 0x0C:08x}")
        mem_lines.append(f"const dword {base + 0x10:08x} 00000000")

    cases_lines = []
    meta = []

    def _font_pre(font_key, lookup_kind="latin", line_h_num=16, line_sp_num=16, lang_id=0):
        info = fonts[font_key]
        pfn = FN_LOOKUP_LATIN if lookup_kind == "latin" else FN_LOOKUP_BSEARCH
        lines = [
            f"w {G_CURRENT_FONT:08x} {_le32_hex(info['id'])}",
            f"w {G_PCUR_FONT:08x} {_le32_hex(G_FONTS + info['id'] * 0x14)}",
            f"w {G_PFN_LOOKUP:08x} {_le32_hex(pfn)}",
        ]
        if line_h_num != 16:
            lines.append(f"w {G_LINE_HEIGHT_NUM:08x} {_le32_hex(line_h_num)}")
        if line_sp_num != 16:
            lines.append(f"w {G_LINE_SPACING_NUM:08x} {_le32_hex(line_sp_num)}")
        if lang_id != 0:
            lines.append(f"w {G_LANG_ID:08x} {_le32_hex(lang_id)}")
        return lines

    def add_case(family, desc, pre_lines, call_line, extra_meta, dumps=()):
        cid = len(meta) + 1
        cases_lines.append(f"# case {cid}: {family} {desc}")
        cases_lines.extend(pre_lines)
        for da, dl in dumps:
            cases_lines.append(f"d {da:08x} {dl}")
        cases_lines.append(call_line)
        rec = {"id": cid, "family": family, "desc": desc}
        rec.update(extra_meta)
        meta.append(rec)

    # 1. lookup_latin (0x00501650)
    for fk, codes in [
        ("font16", [0x00, 0x20, 0x41, 0x57, 0x6D, 0xFF, 0x0100, 0x0410, 0xFFFF]),
        ("fontexocet8", [0xAA, 0xAC, 0xB1, 0xBA, 0xF7, 0x41, 0x0200]),
    ]:
        for c in codes:
            add_case(
                "lookup_latin", f"{fk} code=0x{c:04X}",
                _font_pre(fk, "latin"),
                f"call {FN_LOOKUP_LATIN:08x} {c:08x} 00000000",
                {"font": fk, "code": c},
            )

    # 2. lookup_bsearch (0x00501690)
    for fk, codes in [
        ("font16", [0x00, 0x20, 0x57, 0x7F, 0xFF, 0x0100, 0xFFFF]),
        ("synth_bsearch", [0x00, 0x1F, 0x20, 0x40, 0x41, 0x57, 0x040F, 0x0410, 0x3042, 0xAC00, 0xFFFE, 0xFFFF]),
        ("synth_empty", [0x00, 0x41, 0x1234]),
    ]:
        for c in codes:
            add_case(
                "lookup_bsearch", f"{fk} code=0x{c:04X}",
                _font_pre(fk, "bsearch"),
                f"call {FN_LOOKUP_BSEARCH:08x} {c:08x} 00000000",
                {"font": fk, "code": c},
            )

    # 3. width_n (0x00501730)
    width_n_cases = [
        ("font16", "latin", "", 0),
        ("font16", "latin", "Hello", 5),
        ("font16", "latin", "Hello", 3),
        ("font16", "latin", "Hello", 99),
        ("font16", "latin", "W", 1),
        ("font16", "latin", "A\nB", 3),
        ("font16", "latin", "\xffc0A", 4),
        ("font16", "latin", "\xffc6A", 4),
        ("font16", "latin", "\xffc0A", 3),      # i+3 == nChars -> NOT skipped!
        ("font16", "latin", "\xffc7A", 4),      # '7' >= 0x37 -> NOT skipped!
        ("font16", "latin", "\xffc<A", 4),      # '<' >= 0x37 -> NOT skipped!
        ("font16", "latin", "\xffc/A", 4),      # '/' < 0x30 -> NOT skipped!
        ("font16", "latin", "\xffC0A", 4),      # uppercase 'C' -> NOT skipped!
        ("font16", "latin", "\xffm0A", 4),      # 'm' -> NOT skipped!
        ("font16", "latin", "A\xffc3B\xffc6C", 9),
        ("font16", "latin", "A\xffc3B\xffc6", 8),  # trailing ÿc6 at i+3 == nChars -> NOT skipped!
        ("font16", "latin", "A\u0410B", 3),        # high Unicode fallback -> glyph[0]
        ("fontexocet8", "latin", "\xaa\xacA\xb1\xba\xf7", 6),  # zero-width glyphs
        ("synth_bsearch", "bsearch", "\u0410\u3042\u040f\ufffe", 4),  # bsearch hit + glyph[31] miss
    ]
    for fk, lk, s, nc in width_n_cases:
        units = ft.to_utf16_units(s)
        pre = _font_pre(fk, lk) + [f"w {ADDR_STR:08x} {_u16_hex(units)}"]
        add_case(
            "width_n", f"{fk}/{lk} n={nc} {s!r}",
            pre, f"call {FN_WIDTH_N:08x} {ADDR_STR:08x} {nc:08x}",
            {"font": fk, "lookup": lk, "units": units, "n_chars": nc},
        )

    # 4. raw_width_n (0x005017D0) & raw_width (0x00501820)
    raw_cases = [
        ("font16", "latin", "", 0),
        ("font16", "latin", "WW", 2),
        ("font16", "latin", "A\nB", 3),
        ("font16", "latin", "\xffc1A", 4),      # NO stripping!
        ("font16", "latin", "\xffc1A", 2),
        ("fontexocet8", "latin", "\xaaA\xf7", 3),
        ("synth_bsearch", "bsearch", "A\u040fW", 3),
    ]
    for fk, lk, s, nc in raw_cases:
        units = ft.to_utf16_units(s)
        pre = _font_pre(fk, lk) + [f"w {ADDR_STR:08x} {_u16_hex(units)}"]
        add_case(
            "raw_width_n", f"{fk}/{lk} n={nc} {s!r}",
            pre, f"call {FN_RAW_WIDTH_N:08x} {ADDR_STR:08x} {nc:08x}",
            {"font": fk, "lookup": lk, "units": units, "n_chars": nc},
        )
        add_case(
            "raw_width", f"{fk}/{lk} {s!r}",
            pre, f"call {FN_RAW_WIDTH:08x} {ADDR_STR:08x} 00000000",
            {"font": fk, "lookup": lk, "units": units},
        )

    # 5. text_width (0x00501840, EAX=str) & line_width (0x00501910, EAX=str)
    tw_cases = [
        ("font16", "latin", ""),
        ("font16", "latin", "W"),
        ("font16", "latin", "Short\nVeryLongLine\nMid"),
        ("font16", "latin", "FirstLineIsLongest\nAb"),
        ("font16", "latin", "Ab\nLastLineIsLongest"),
        ("font16", "latin", "\n\nA\n"),
        ("font16", "latin", "\xffc0A\xffc9B\xffc<C"),
        ("font16", "latin", "\xffc/A"),
        ("font16", "latin", "\xffm0A"),         # adds width('m') + width('A')!
        ("font16", "latin", "\xffM9A"),         # uppercase M -> ALSO adds width('m')!
        ("font16", "latin", "\xffx9A"),         # non-m -> 0 width, skips 3!
        ("font16", "latin", "A\xff"),           # trailing 0xFF at end of string
        ("font16", "latin", "A\xffc"),          # trailing ÿc at end of string
        ("font16", "latin", "A\xffm"),          # trailing ÿm at end of string
        ("font16", "latin", "A\u0100B"),        # high Unicode fallback
        ("fontexocet8", "latin", "\xaa\xacW\xb1"),
        ("synth_bsearch", "bsearch", "\xffm0\u0410\u040f"),
    ]
    for fk, lk, s in tw_cases:
        units = ft.to_utf16_units(s)
        pre = _font_pre(fk, lk) + [f"w {ADDR_STR:08x} {_u16_hex(units)}", f"r eax {ADDR_STR:08x}"]
        add_case(
            "text_width", f"{fk}/{lk} {s!r}",
            pre, f"call {FN_TEXT_WIDTH:08x} 00000000 00000000",
            {"font": fk, "lookup": lk, "units": units},
        )
        add_case(
            "line_width", f"{fk}/{lk} {s!r}",
            pre, f"call {FN_LINE_WIDTH:08x} 00000000 00000000",
            {"font": fk, "lookup": lk, "units": units},
        )

    # 6. text_height (0x005019C0, ESI=str) & font_height (0x00501A40)
    for fk, num, s in [
        ("font16", 16, ""),
        ("font16", 16, "One"),
        ("font16", 16, "One\nTwo"),
        ("font16", 16, "A\nB\nC\nD"),
        ("font8", 16, "A\nB"),
        ("font42", 16, "A\nB\nC"),
        ("font6", 16, "A\nB"),
        ("font16", 17, "A\nB"),
        ("font8", 15, "A\nB\nC"),
        ("font42", 14, "A\nB"),
        ("font6", 13, "A\nB\nC"),
    ]:
        units = ft.to_utf16_units(s)
        pre = _font_pre(fk, "latin", line_h_num=num) + [f"w {ADDR_STR:08x} {_u16_hex(units)}", f"r esi {ADDR_STR:08x}"]
        add_case(
            "text_height", f"{fk} num={num} {s!r}",
            pre, f"call {FN_TEXT_HEIGHT:08x} 00000000 00000000",
            {"font": fk, "line_h_num": num, "units": units},
        )
    for fk in ["font16", "font8", "font42", "font6", "fontexocet8"]:
        add_case(
            "font_height", f"{fk}",
            _font_pre(fk, "latin"),
            f"call {FN_FONT_HEIGHT:08x} 00000000 00000000",
            {"font": fk},
        )

    # 7. is_valid_char (0x00502550, CL=byte): all 256 byte values!
    for b in range(256):
        add_case(
            "valid_char", f"0x{b:02X}",
            [], f"call {FN_IS_VALID_CHAR:08x} {b:08x} 00000000",
            {"byte": b},
        )

    # 8. draw_color (0x00501A80, observed at 0x004F64B0)
    # Calling convention of 0x00501A80:
    #   EAX = x, ECX = str, stack: [y, boxW, color, centered]
    draw_cases = []
    # All 13 valid colour codes '0'..'<' (0..12)
    for code_idx in range(13):
        ch = chr(0x30 + code_idx)
        draw_cases.append(("font16", "latin", f"\xffc{ch}A", 100, 200, 300, 5, 0, 16))
    # Overflow >= 13 -> clamped to 0
    for ch in ["=", "?", "A", "z", "\u0100"]:
        draw_cases.append(("font16", "latin", f"\xffc{ch}A", 100, 200, 300, 5, 0, 16))
    # Negative (< '0') -> signed jl 0xD lets negative index pass through!
    for ch in ["/", "-", " ", "\x01"]:
        draw_cases.append(("font16", "latin", f"\xffc{ch}A", 100, 200, 300, 5, 0, 16))
    # Chained escapes, non-'c', uppercase 'C', truncated escapes, centering, newline Y-step, 'W'
    draw_cases.extend([
        ("font16", "latin", "\xffc4\xffc9W", 50, 150, 200, 0, 0, 16),
        ("font16", "latin", "\xffxA", 50, 150, 200, 7, 0, 16),       # draws 0xFF with initial color 7
        ("font16", "latin", "\xffCA", 50, 150, 200, 7, 0, 16),       # uppercase 'C' -> draws 0xFF with color 7
        ("font16", "latin", "\xffc4\xff", 50, 150, 200, 3, 0, 16),   # truncated 0xFF -> returns without drawing
        ("font16", "latin", "\xffc4\xffc", 50, 150, 200, 3, 0, 16),  # truncated ÿc -> returns without drawing
        ("font16", "latin", "\xffc2A", 100, 200, 300, 0, 1, 16),     # centered line 1
        ("font16", "latin", "\xffc4\nA", 100, 200, 300, 0, 0, 16),   # newline Y-step (-16), color persists
        ("font16", "latin", "\xffc8\nW", 100, 200, 300, 0, 1, 16),   # centered after newline
        ("font8", "latin", "\xffc3\nA", 100, 200, 300, 0, 0, 14),    # font8 h=14, spacing=14 -> -19
        ("synth_bsearch", "bsearch", "\xffc2\u3042", 40, 80, 100, 0, 0, 16),
    ])
    for fk, lk, s, x, y, bw, col, ctr, sp_num in draw_cases:
        units = ft.to_utf16_units(s)
        pre = _font_pre(fk, lk, line_sp_num=sp_num) + [
            f"w {ADDR_STR:08x} {_u16_hex(units)}",
            f"r eax {x & 0xFFFFFFFF:08x}",
        ]
        call = (
            f"call {FN_DRAW_TEXT:08x} {ADDR_STR:08x} 00000000 "
            f"{y & 0xFFFFFFFF:08x} {bw & 0xFFFFFFFF:08x} {col & 0xFFFFFFFF:08x} {ctr & 0xFFFFFFFF:08x}"
        )
        add_case(
            "draw_color", f"{fk} x={x} y={y} bw={bw} c={col} ctr={ctr} {s!r}",
            pre, call,
            {"font": fk, "lookup": lk, "units": units, "x": x, "y": y, "box_w": bw, "color": col, "centered": ctr, "sp_num": sp_num},
        )

    # 9. word_break (0x00526D30, ECX=str, EDX=idx)
    wb_cases = [
        (0, "ab cd", 0),
        (0, "ab cd", 1),
        (0, "ab cd", 2),
        (0, "ab cd", 3),
        (0, "a  b", 2),
        (0, "a\tb", 2),
        (0, "a\nb", 2),
        (0, "ab\u0410", 2),
        # CJK (lang=6 JPN, 8 SIN, 9 CHI)
        (6, "\u3042\u3044", 1),        # kana -> break ok (1)
        (6, "\u3042a", 1),             # ASCII 'a' -> forbidden (0)
        (6, "\u3042Z", 1),             # ASCII 'Z' -> forbidden (0)
        (6, "\u30425", 1),             # ASCII '5' -> forbidden (0)
        (6, "\u3042\uff41", 1),        # fullwidth 'a' -> forbidden (0)
        (6, "\u3042\uff21", 1),        # fullwidth 'A' -> forbidden (0)
        (6, "\u3042\uff10", 1),        # fullwidth '0' -> forbidden (0)
        (8, "\u3042\u3001", 1),        # kinsoku 、 -> 0
        (9, "\u3042\u3002", 1),        # kinsoku 。 -> 0
        (6, "\u3042\u2026", 1),        # kinsoku … -> 0
        (6, "\u3042\uff01", 1),        # kinsoku ！ -> 0
        (6, "\u3042\uff0c", 1),        # kinsoku ， -> 0
        (6, "\u3042\uff0e", 1),        # kinsoku ． -> 0
        (6, "\u3042\uff1f", 1),        # kinsoku ？ -> 0
        (6, "\u3042\uff61", 1),        # kinsoku ｡ -> 0
        (6, "\u3042\uff64", 1),        # kinsoku ､ -> 0
        (7, "\u3042\u3044", 1),        # KOR (7) uses Latin space rule -> 0!
    ]
    for lang_id, s, idx in wb_cases:
        units = ft.to_utf16_units(s)
        pre = [f"w {G_LANG_ID:08x} {_le32_hex(lang_id)}", f"w {ADDR_STR:08x} {_u16_hex(units)}"]
        add_case(
            "word_break", f"lang={lang_id} idx={idx} {s!r}",
            pre, f"call {FN_IS_WORD_BREAK:08x} {ADDR_STR:08x} {idx:08x}",
            {"lang_id": lang_id, "units": units, "idx": idx},
        )

    # 10. wrap_text (0x00502970, ECX=str, EDX=&outLines, stack=[maxWidth], observed at 0x0040B380)
    wrap_cases = [
        ("font16", "latin", 0, "Hello", 100),                     # single line
        ("font16", "latin", 0, "Hello world again", 80),          # word break
        ("font16", "latin", 0, " world again", 80),               # leading space on line 2
        ("font16", "latin", 0, "Supercalifragilistic", 60),       # hard break (unbroken token)
        ("font16", "latin", 0, "WW WW WW", 35),                   # 'W' width 16 (> dc6 14)
        ("font16", "latin", 0, "\xffc1Red \xffc2Green", 50),      # ÿc1..ÿc6 stripped in width_n
        ("font16", "latin", 0, "\xffc8Orange \xffc9Yellow", 65),  # ÿc8/ÿc9 NOT stripped in width_n!
        ("font16", "latin", 0, "A B C", 20),                      # multi-step
        ("font16", "latin", 0, "ab", 5),                          # narrower than 1 char -> 1-char hard break
        ("synth_bsearch", "bsearch", 6, "\u3042\u3042\u3042", 34),  # JPN breaks between kana
    ]
    for fk, lk, lang_id, s, mw in wrap_cases:
        units = ft.to_utf16_units(s)
        pre = _font_pre(fk, lk, lang_id=lang_id) + [
            f"w {ADDR_STR:08x} {_u16_hex(units)}",
            f"w {ADDR_OUT_INT:08x} 00000000",
        ]
        add_case(
            "wrap_text", f"{fk} lang={lang_id} mw={mw} {s!r}",
            pre, f"call {FN_WRAP_TEXT:08x} {ADDR_STR:08x} {ADDR_OUT_INT:08x} {mw & 0xFFFFFFFF:08x}",
            {"font": fk, "lookup": lk, "lang_id": lang_id, "units": units, "max_width": mw},
            dumps=[(ADDR_OUT_INT, 4)],
        )

    # 11. truncate_to_width (0x004FBEE0, EBX=buf, stack=[maxWidth]) & truncate_with_ellipsis (0x00503EC0, stack=[buf, maxWidth])
    trunc_cases = [
        ("font16", "latin", "", 50),
        ("font16", "latin", "Hello", 100),
        ("font16", "latin", "Hello", 40),
        ("font16", "latin", "W", 16),          # exact width == maxWidth -> truncated!
        ("font16", "latin", "W", 17),          # width < maxWidth -> kept!
        ("font16", "latin", "Hello world", 0),
        ("font16", "latin", "\xffc1Hello", 35),  # raw width (no ÿc strip!)
    ]
    for fk, lk, s, mw in trunc_cases:
        units = ft.to_utf16_units(s)
        buf_len = (len(units) + 5) * 2
        pre = _font_pre(fk, lk) + [
            f"w {ADDR_STR:08x} {_u16_hex(units)}",
            f"r ebx {ADDR_STR:08x}",
        ]
        add_case(
            "trunc_width", f"{fk} mw={mw} {s!r}",
            pre, f"call {FN_TRUNC_WIDTH:08x} 00000000 00000000 {mw & 0xFFFFFFFF:08x}",
            {"font": fk, "lookup": lk, "units": units, "max_width": mw},
            dumps=[(ADDR_STR, buf_len)],
        )
        pre2 = _font_pre(fk, lk) + [
            f"w {ADDR_STR:08x} {_u16_hex(units)}",
            f"s {ADDR_STR:08x} 600",
        ]
        add_case(
            "trunc_ellipsis", f"{fk} mw={mw} {s!r}",
            pre2, f"call {FN_TRUNC_ELLIPSIS:08x} 00000000 00000000 {ADDR_STR:08x} {mw & 0xFFFFFFFF:08x}",
            {"font": fk, "lookup": lk, "units": units, "max_width": mw},
            dumps=[(ADDR_STR, (len(units) + 5) * 2)],
        )

    # 12. map_to_unicode (0x00527A50, DX=code)
    for c in [0x00, 0x0A, 0x1F, 0x20, 0x41, 0x7E, 0x7F, 0x80, 0x9F, 0xA0, 0xC0, 0xFF, 0x0100, 0xFFFF]:
        add_case(
            "map_to_unicode", f"0x{c:04X}",
            [], f"call {FN_MAP_TO_UNICODE:08x} 00000000 {c:08x}",
            {"code": c},
        )

    mem_path = os.path.join(out_dir, "mem.spec")
    cases_path = os.path.join(out_dir, "cases.txt")
    meta_path = os.path.join(out_dir, "meta.json")
    with open(mem_path, "w") as f:
        f.write("\n".join(mem_lines) + "\n")
    with open(cases_path, "w") as f:
        f.write("\n".join(cases_lines) + "\n")
    with open(meta_path, "w") as f:
        json.dump(meta, f, indent=1)
    print(f"BUILT cases={len(meta)} mem={mem_path} cases={cases_path}")
    return 0


def parse_emu_out(path):
    results = {}
    reads = []
    writes = []
    cur = None
    with open(path, "r") as f:
        for raw in f:
            ln = raw.strip()
            if not ln:
                continue
            parts = ln.split()
            tag = parts[0]
            if tag == "C":
                cid = int(parts[1])
                fn = int(parts[2], 16)
                if parts[3] == "OBS":
                    obs_pc = int(parts[4], 16)
                    kv = {}
                    for tok in parts[5:]:
                        if "=" in tok:
                            k, v = tok.split("=", 1)
                            kv[k] = int(v, 16) if k != "steps" else int(v)
                    cur = {"id": cid, "fn": fn, "kind": "OBS", "obs_pc": obs_pc, "regs": kv, "stack": b"", "dumps": {}}
                elif parts[3] == "STOP":
                    cur = {"id": cid, "fn": fn, "kind": "STOP", "msg": " ".join(parts[4:]), "dumps": {}}
                else:
                    kv = {}
                    for tok in parts[3:]:
                        k, v = tok.split("=", 1)
                        kv[k] = int(v, 16) if k in ("eax", "edx") else int(v)
                    cur = {"id": cid, "fn": fn, "kind": "RET", "regs": kv, "dumps": {}}
                results[cid] = cur
            elif tag == "A" and cur is not None:
                cur["stack"] = bytes.fromhex(parts[1])
            elif tag == "D" and cur is not None:
                cur["dumps"][int(parts[1], 16)] = bytes.fromhex(parts[2])
            elif tag == "R":
                reads.append((int(parts[1], 16), int(parts[2], 16), int(parts[3]), int(parts[4])))
            elif tag == "W":
                writes.append((int(parts[1], 16), int(parts[2], 16), int(parts[3]), int(parts[4])))
    return results, reads, writes


def _read_u16_zstr(b):
    out = []
    for i in range(0, len(b) - 1, 2):
        u = struct.unpack_from("<H", b, i)[0]
        if u == 0:
            break
        out.append(u)
    return out


def check_cases(merged_root, out_dir, emu_out_path):
    fonts, fmap = load_fonts(merged_root)
    with open(os.path.join(out_dir, "meta.json")) as f:
        meta = json.load(f)
    results, reads, writes = parse_emu_out(emu_out_path)

    if len(results) != len(meta):
        print(f"ERROR: result count {len(results)} != meta count {len(meta)}", file=sys.stderr)
        return 1

    fam_counts = {}
    fam_ok = {}
    mismatches = []

    def eval_case(m, res, perturb=None):
        fam = m["family"]
        if res["kind"] == "STOP":
            return False, f"STOP: {res['msg']}"

        if fam in ("lookup_latin", "lookup_bsearch"):
            fk = m["font"]
            info = fonts[fk]
            if fam == "lookup_latin":
                g = ft.lookup_latin(info["parsed"], m["code"])
            else:
                if perturb == "bsearch_fallback0":
                    # Perturbed: return glyph[0] on miss instead of glyph[31]
                    g = ft.lookup_bsearch(info["parsed"], m["code"])
                    if g["code"] != m["code"]:
                        g = info["parsed"]["glyphs"][0] if info["parsed"]["glyphs"] else {"index": 0}
                else:
                    g = ft.lookup_bsearch(info["parsed"], m["code"])
            exp_ptr = info["addr"] + 0x0C + g["index"] * 14
            got_ptr = res["regs"]["eax"]
            return (got_ptr == exp_ptr), f"ptr exp=0x{exp_ptr:08X} got=0x{got_ptr:08X}"

        if fam == "width_n":
            info = fonts[m["font"]]["parsed"]
            lfn = ft.lookup_latin if m["lookup"] == "latin" else ft.lookup_bsearch
            if perturb == "width_n_no_bound":
                # Drop i + 3 < n_chars check
                units = m["units"]
                w = 0
                i = 0
                while i < len(units) and i < m["n_chars"]:
                    u = units[i]
                    if u == 0x0A:
                        i += 1
                    elif u == 0xFF and i + 1 < len(units) and units[i + 1] == 0x63 and i + 2 < len(units) and 0x30 <= units[i + 2] < 0x37:
                        i += 3
                    else:
                        w += lfn(info, u)["width"]
                        i += 1
                exp = w
            elif perturb == "width_n_all_colors":
                # Skip ÿc0..ÿc< instead of ÿc0..ÿc6
                units = m["units"]
                w = 0
                i = 0
                while i < len(units) and i < m["n_chars"]:
                    u = units[i]
                    if u == 0x0A:
                        i += 1
                    elif i + 3 < m["n_chars"] and u == 0xFF and i + 1 < len(units) and units[i + 1] == 0x63 and i + 2 < len(units) and 0x30 <= units[i + 2] <= 0x3C:
                        i += 3
                    else:
                        w += lfn(info, u)["width"]
                        i += 1
                exp = w
            elif perturb == "width_dc6_W":
                # Perturbed: cap font16 'W' at dc6.width=14 instead of tbl.width=16
                def lfn_cap(f, c):
                    g = lfn(f, c)
                    if m["font"] == "font16" and c == 0x57:
                        return {"width": 14}
                    return g
                exp = ft.measure_width_n(info, m["units"], m["n_chars"], lookup_fn=lfn_cap)
            else:
                exp = ft.measure_width_n(info, m["units"], m["n_chars"], lookup_fn=lfn)
            got = res["regs"]["eax"]
            return (got == exp), f"exp={exp} got={got}"

        if fam == "raw_width_n":
            info = fonts[m["font"]]["parsed"]
            lfn = ft.lookup_latin if m["lookup"] == "latin" else ft.lookup_bsearch
            exp = ft.measure_raw_width_n(info, m["units"], m["n_chars"], lookup_fn=lfn)
            return (res["regs"]["eax"] == exp), f"exp={exp} got={res['regs']['eax']}"

        if fam == "raw_width":
            info = fonts[m["font"]]["parsed"]
            lfn = ft.lookup_latin if m["lookup"] == "latin" else ft.lookup_bsearch
            exp = ft.measure_raw_width(info, m["units"], lookup_fn=lfn)
            return (res["regs"]["eax"] == exp), f"exp={exp} got={res['regs']['eax']}"

        if fam in ("text_width", "line_width"):
            info = fonts[m["font"]]["parsed"]
            lfn = ft.lookup_latin if m["lookup"] == "latin" else ft.lookup_bsearch
            if perturb == "ignore_m_escape":
                # Perturbed: treat ÿm as 0 px instead of width('m')
                units = m["units"]
                best = 0
                cur = 0
                i = 0
                while i < len(units):
                    u = units[i]
                    if u == 0x0A:
                        if fam == "line_width":
                            break
                        best = max(best, cur)
                        cur = 0
                        i += 1
                    elif u == 0xFF:
                        i += 3
                    else:
                        cur += lfn(info, u)["width"]
                        i += 1
                exp = cur if fam == "line_width" else max(best, cur)
            elif fam == "text_width":
                exp = ft.measure_text_width(info, m["units"], lookup_fn=lfn)
            else:
                exp = ft.measure_line_width(info, m["units"], lookup_fn=lfn)
            return (res["regs"]["eax"] == exp), f"exp={exp} got={res['regs']['eax']}"

        if fam == "text_height":
            info = fonts[m["font"]]["parsed"]
            exp = ft.measure_text_height(info, m["units"], line_height_num=m["line_h_num"])
            return (res["regs"]["eax"] == exp), f"exp={exp} got={res['regs']['eax']}"

        if fam == "font_height":
            exp = fonts[m["font"]]["parsed"]["height"]
            return (res["regs"]["eax"] == exp), f"exp={exp} got={res['regs']['eax']}"

        if fam == "valid_char":
            exp = ft.is_valid_char(m["byte"])
            return (res["regs"]["eax"] == exp), f"exp={exp} got={res['regs']['eax']}"

        if fam == "draw_color":
            info = fonts[m["font"]]["parsed"]
            lfn = ft.lookup_latin if m["lookup"] == "latin" else ft.lookup_bsearch
            steps = ft.draw_text_steps(
                info, m["units"], m["x"], m["y"], m["box_w"], m["color"],
                centered=m["centered"], lookup_fn=lfn, line_spacing_num=m["sp_num"],
            )
            if perturb == "unsigned_color_clamp" and steps:
                # Perturbed: clamp negative color to 0 (as if unsigned < 13)
                fr, gx, gy, gc = steps[0]
                if gc < 0:
                    steps = [(fr, gx, gy, 0)]
            if not steps:
                return (res["kind"] == "RET"), f"exp=RET(no draw) got={res['kind']}"
            if res["kind"] != "OBS" or res["obs_pc"] != OBS_DRAW_FONT:
                return False, f"exp=OBS@DrawFont got={res['kind']}"
            # Stack at entry of 0x004F64B0: [ret, pCellCtx, x, y, -1, 5, color]
            _ret, _ctx_ptr, got_x, got_y, got_a4, got_a5, got_col = struct.unpack_from("<Iiiiiii", res["stack"], 0)
            # CellCtx.nFrame is at [EBP-0x5C] — wait: we can verify (x, y, -1, 5, color)!
            _fr, exp_x, exp_y, exp_col = steps[0]
            ok = (got_x == exp_x and got_y == exp_y and got_a4 == -1 and got_a5 == 5 and got_col == exp_col)
            return ok, f"exp=({exp_x},{exp_y},{exp_col}) got=({got_x},{got_y},{got_col})"

        if fam == "word_break":
            if perturb == "wb_latin_only":
                exp = ft.is_word_break(m["units"], m["idx"], lang_id=0)
            else:
                exp = ft.is_word_break(m["units"], m["idx"], lang_id=m["lang_id"])
            return (res["regs"]["eax"] == exp), f"exp={exp} got={res['regs']['eax']}"

        if fam == "wrap_text":
            info = fonts[m["font"]]["parsed"]
            lfn = ft.lookup_latin if m["lookup"] == "latin" else ft.lookup_bsearch
            mode, _line, next_start = ft.wrap_first_line(
                info, m["units"], m["max_width"], lang_id=m["lang_id"], lookup_fn=lfn
            )
            if res["kind"] != "OBS" or res["obs_pc"] != OBS_FOG_ALLOC:
                return False, f"exp=OBS@FOG_Alloc got={res['kind']}"
            ret_pc = struct.unpack_from("<I", res["stack"], 0)[0]
            if mode == "single":
                out_cnt = struct.unpack_from("<I", res["dumps"][ADDR_OUT_INT], 0)[0]
                ok = (ret_pc == 0x005029C1 and out_cnt == 1)
                return ok, f"single ret=0x{ret_pc:08X} out_cnt={out_cnt}"
            if mode == "hard":
                # Hard break calls FOG_Alloc at 0x00502ABF -> ret 0x00502AC4; EDI = end = next_start - 1
                got_end = res["regs"]["edi"]
                exp_end = next_start - 1
                ok = (ret_pc == 0x00502AC4 and got_end == exp_end)
                return ok, f"hard ret=0x{ret_pc:08X} end exp={exp_end} got={got_end}"
            # Word break calls 0x005028E0(ptr, count, 1), which calls FOG_Alloc at 0x005028FA -> ret 0x005028FF;
            # EBX = param_1 (ADDR_STR), EBP+0x0C -> stack frame of 0x005028E0:
            # Wait: at 0x005028FA, 0x005028E0 has already loaded EBX=[ebp+8]=ptr, and [ebp+0xC]=count!
            # Inside 0x005028FA's call stack: [esp+0]=ret(0x5028FF), [esp+4]=0x588, [esp+8]=0, [esp+12]=edi_saved,
            # [esp+16]=esi_saved, [esp+20]=ebx_saved, [esp+24]=ebp_saved, [esp+28]=ret_to_0x502c07,
            # [esp+32]=param_1(ptr), [esp+36]=param_2(count), [esp+40]=param_3(trim=1)
            got_ptr, got_cnt, got_trim = struct.unpack_from("<III", res["stack"], 32)
            exp_cnt = next_start  # (end - 0) + 1 = next_start
            ok = (ret_pc == 0x005028FF and got_ptr == ADDR_STR and got_cnt == exp_cnt and got_trim == 1)
            return ok, f"word ret=0x{ret_pc:08X} ptr=0x{got_ptr:08X} cnt exp={exp_cnt} got={got_cnt} trim={got_trim}"

        if fam == "trunc_width":
            info = fonts[m["font"]]["parsed"]
            lfn = ft.lookup_latin if m["lookup"] == "latin" else ft.lookup_bsearch
            if perturb == "trunc_gt":
                keep = 0
                for i in range(len(m["units"])):
                    if ft.measure_raw_width_n(info, m["units"], i + 1, lookup_fn=lfn) > m["max_width"]:
                        break
                    keep = i + 1
                exp_u = m["units"][:keep]
            else:
                exp_u = ft.truncate_to_width(info, m["units"], m["max_width"], lookup_fn=lfn)
            got_u = _read_u16_zstr(res["dumps"][ADDR_STR])
            got_ret = res["regs"]["eax"]
            ok = (got_u == exp_u and got_ret == len(exp_u))
            return ok, f"exp={exp_u} got={got_u} ret={got_ret}"

        if fam == "trunc_ellipsis":
            info = fonts[m["font"]]["parsed"]
            lfn = ft.lookup_latin if m["lookup"] == "latin" else ft.lookup_bsearch
            exp_keep, exp_u = ft.truncate_with_ellipsis(info, m["units"], m["max_width"], lookup_fn=lfn)
            got_u = _read_u16_zstr(res["dumps"][ADDR_STR])
            got_ret = res["regs"]["eax"]
            ok = (got_u == exp_u and got_ret == exp_keep)
            return ok, f"exp=({exp_keep},{exp_u}) got=({got_ret},{got_u})"

        if fam == "map_to_unicode":
            exp = ft.map_to_unicode(fmap, m["code"])
            got = res["regs"]["eax"]
            return (got == exp), f"exp=0x{exp:08X} got=0x{got:08X}"

        raise ValueError(f"unknown family {fam}")

    for m in meta:
        fam = m["family"]
        fam_counts[fam] = fam_counts.get(fam, 0) + 1
        ok, detail = eval_case(m, results[m["id"]])
        if ok:
            fam_ok[fam] = fam_ok.get(fam, 0) + 1
        else:
            mismatches.append((m["id"], fam, m["desc"], detail))

    # Print per-family summary
    total = len(meta)
    total_ok = sum(fam_ok.values())
    print("=== PER-FAMILY SUMMARY ===")
    for fam in sorted(fam_counts):
        print(f"  {fam:18s}: {fam_ok.get(fam, 0):3d}/{fam_counts[fam]:3d}")
    print(f"TOTAL: {total_ok}/{total} mismatches={len(mismatches)}")
    for mm in mismatches[:20]:
        print("  MISMATCH:", mm)

    # Single-branch negative controls (ADR-0015 condition 4, review-fixes rule 10)
    print("\n=== NEGATIVE CONTROLS (single-branch perturbations) ===")
    controls = [
        ("bsearch_fallback0", "lookup_bsearch"),
        ("width_n_no_bound", "width_n"),
        ("width_n_all_colors", "width_n"),
        ("width_dc6_W", "width_n"),
        ("ignore_m_escape", "text_width"),
        ("unsigned_color_clamp", "draw_color"),
        ("wb_latin_only", "word_break"),
        ("trunc_gt", "trunc_width"),
    ]
    ctrl_failed_ok = 0
    for cname, target_fam in controls:
        fail_n = 0
        for m in meta:
            if m["family"] != target_fam:
                continue
            ok, _ = eval_case(m, results[m["id"]], perturb=cname)
            if not ok:
                fail_n += 1
        status = "CAUGHT" if fail_n > 0 else "MISSED"
        if fail_n > 0:
            ctrl_failed_ok += 1
        print(f"  {cname:22s} ({target_fam:14s}): {fail_n:2d} cases diverged [{status}]")

    # Traced read/write set (ADR-0015 condition 2)
    print(f"\n=== TRACED OUTSIDE ACCESSES: reads={len(reads)} writes={len(writes)} ===")
    # Group reads by target address range
    addr_set = sorted(set((a, sz) for _pc, a, sz, _c in reads))
    for pc, a, sz, cnt in reads[:30]:
        print(f"  R pc=0x{pc:08X} addr=0x{a:08X} sz={sz} cnt={cnt}")
    if len(reads) > 30:
        print(f"  ... ({len(reads) - 30} more read sites; unique addr range 0x{min(a for a,_ in addr_set):08X}..0x{max(a for a,_ in addr_set):08X})")
    for pc, a, sz, cnt in writes[:20]:
        print(f"  W pc=0x{pc:08X} addr=0x{a:08X} sz={sz} cnt={cnt}")

    print(
        f"CHECK fonts_emu total={total} ok={total_ok} mismatches={len(mismatches)} "
        f"controls={ctrl_failed_ok}/{len(controls)} outside_reads={len(reads)} outside_writes={len(writes)}"
    )
    return 0 if (len(mismatches) == 0 and ctrl_failed_ok == len(controls) and len(writes) == 0) else 1


def main(argv):
    if len(argv) == 4 and argv[1] == "build":
        return build_cases(argv[2], argv[3])
    if len(argv) == 5 and argv[1] == "check":
        return check_cases(argv[2], argv[3], argv[4])
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
