"""Parse and survey Diablo II font metric .tbl files, default.map (KAMAP), and companion font files.

Usage:
  python3 -I tools/font_tbl.py inspect <path> [<path> ...]   decode .tbl (Woo! or ASCII), .map, or .txt
  python3 -I tools/font_tbl.py survey <merged_root>          parse all data/local/font/ files, cross-check
                                                             against paired .dc6 atlases, emit SURVEY line

Layouts in docs/formats/font-tbl.md (little-endian). Stdlib only. Read-only.
"""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import dc6  # noqa: E402

WOO_MAGIC = b"Woo!"
WOO_HEADER_SIZE = 12
WOO_RECORD_SIZE = 14
KAMAP_MAGIC = b"KAMAP\n"

# 14 stock font IDs (0..13) in g_FontNames@0x006DC980
FONT_NAMES = (
    "Font8",
    "Font16",
    "Font30",
    "Font42",
    "FontFormal10",
    "FontFormal12",
    "Font6",
    "Font24",
    "FontFormal11",
    "FontExocet10",
    "FontRidiculous",
    "FontExocet8",
    "ReallyTheLastSucker",
    "FontInGameChat",
)

# 13 stock text RGB triples (0..12) from g_TextColors@0x007434D8 / pal.pl2+0x6B600
TEXT_COLORS = (
    (0xFF, 0xFF, 0xFF),  # 0 ('0'): white
    (0xFF, 0x4D, 0x4D),  # 1 ('1'): red
    (0x00, 0xFF, 0x00),  # 2 ('2'): green
    (0x69, 0x69, 0xFF),  # 3 ('3'): blue
    (0xC7, 0xB3, 0x77),  # 4 ('4'): gold
    (0x69, 0x69, 0x69),  # 5 ('5'): grey
    (0x00, 0x00, 0x00),  # 6 ('6'): black
    (0xD0, 0xC2, 0x7D),  # 7 ('7'): tan
    (0xFF, 0xA8, 0x00),  # 8 ('8'): orange
    (0xFF, 0xFF, 0x64),  # 9 ('9'): yellow
    (0x00, 0x80, 0x00),  # 10 (':'): dark green
    (0xAE, 0x00, 0xFF),  # 11 (';'): purple
    (0x00, 0xC8, 0x00),  # 12 ('<'): medium green
)

# 256-bit allowed-character bitmap at 0x006DC9B8 (8 little-endian u32s)
VALID_CHAR_BITMAP = (
    0x00000000,
    0xFFFFFFFF,
    0xFFFFFFFF,
    0x7FFFFFFF,
    0x00060000,
    0xFFFFFFFF,
    0xFFFFFFFF,
    0xFFFFFFFF,
)

# CJK kinsoku characters forbidden at start of wrapped line in UNICODE_IsWordBreak@0x00526D30
CJK_FORBIDDEN_START = frozenset((
    0x2026, 0x3001, 0x3002, 0xFF01, 0xFF0C, 0xFF0E, 0xFF1F, 0xFF61, 0xFF64,
))

_ISSPACE_BYTES = frozenset((0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x20))

_DEFAULT_TBL_RE = re.compile(r"^0x([0-9A-Fa-f]+)\t0x([0-9A-Fa-f]+)\t#")
_FONTER_TBL_RE = re.compile(r"^([0-9A-Fa-f]{4})\s+([0-9A-Fa-f]{2})$")


def parse_font_tbl(data):
    """Parse a binary Woo! font metric .tbl buffer into a dict, or raise ValueError."""
    if len(data) < WOO_HEADER_SIZE:
        raise ValueError("shorter than %d-byte Woo! header (%d B)" % (WOO_HEADER_SIZE, len(data)))
    magic, version, count, height, unk_0b = struct.unpack_from("<4sIHBB", data, 0)
    if magic != WOO_MAGIC:
        raise ValueError("bad magic %r (expected %r)" % (magic, WOO_MAGIC))
    expected = WOO_HEADER_SIZE + count * WOO_RECORD_SIZE
    if len(data) < expected:
        raise ValueError("truncated Woo! table: need %d B for %d glyphs, got %d B" % (expected, count, len(data)))
    glyphs = []
    for i in range(count):
        off = WOO_HEADER_SIZE + i * WOO_RECORD_SIZE
        code, unk_02, width, g_height, unk_05, unk_06, frame, unk_0a = struct.unpack_from("<HBBBBHHI", data, off)
        glyphs.append({
            "index": i,
            "code": code,
            "unk_02": unk_02,
            "width": width,
            "height": g_height,
            "unk_05": unk_05,
            "unk_06": unk_06,
            "frame": frame,
            "unk_0a": unk_0a,
        })
    return {
        "magic": magic,
        "version": version,
        "count": count,
        "height": height,
        "unk_0b": unk_0b,
        "glyphs": glyphs,
        "leftover": len(data) - expected,
    }


def parse_font_map(data):
    """Parse a KAMAP font map (.map) buffer into a dict, or raise ValueError."""
    if len(data) < len(KAMAP_MAGIC) + 1 or not data.startswith(KAMAP_MAGIC):
        raise ValueError("bad KAMAP magic")
    try:
        eom = data.index(0x1A, len(KAMAP_MAGIC))
    except ValueError:
        raise ValueError("missing 0x1A name terminator")
    name = data[len(KAMAP_MAGIC):eom]
    hdr_off = eom + 5
    if len(data) < hdr_off + 3:
        raise ValueError("truncated KAMAP header after 0x1A")
    unk_pad = struct.unpack_from("<I", data, eom + 1)[0]
    count, range_count = struct.unpack_from("<HB", data, hdr_off)
    off = hdr_off + 3
    end_ranges = off + 2 * range_count
    end_pairs = end_ranges + 4 * count
    end_indices = end_pairs + 2 * count
    if len(data) < end_indices:
        raise ValueError("truncated KAMAP tables: need %d B, got %d B" % (end_indices, len(data)))
    ranges = [struct.unpack_from("<BB", data, off + 2 * i) for i in range(range_count)]
    pairs = [struct.unpack_from("<HH", data, end_ranges + 4 * i) for i in range(count)]
    indices = [struct.unpack_from("<H", data, end_pairs + 2 * i)[0] for i in range(count)]
    return {
        "magic": KAMAP_MAGIC,
        "name": name,
        "eom_offset": eom,
        "unk_pad": unk_pad,
        "count": count,
        "range_count": range_count,
        "ranges": ranges,
        "pairs": pairs,
        "indices": indices,
        "leftover": len(data) - end_indices,
    }


def parse_text_tbl(data):
    """Parse an ASCII .tbl companion file (Unicode Consortium default.tbl or hex-pair fonter.tbl)."""
    text = data.decode("ascii")
    lines = text.splitlines()
    if lines and lines[0].startswith("#"):
        rows = []
        for ln in lines:
            if not ln.strip() or ln.startswith("#"):
                continue
            m = _DEFAULT_TBL_RE.match(ln)
            if not m:
                raise ValueError("unrecognized default.tbl line: %r" % (ln,))
            rows.append((int(m.group(1), 16), int(m.group(2), 16)))
        return {"kind": "unicode_map", "lines": len(lines), "rows": rows}
    rows = []
    for ln in lines:
        if not ln.strip():
            continue
        m = _FONTER_TBL_RE.match(ln.strip())
        if not m:
            raise ValueError("unrecognized fonter.tbl line: %r" % (ln,))
        rows.append((int(m.group(1), 16), int(m.group(2), 16)))
    if not rows:
        raise ValueError("empty text .tbl")
    return {"kind": "hex_pairs", "lines": len(lines), "rows": rows}


def parse_width_txt(data):
    """Parse a 512-line <font>.txt (256 alternating height, width integer lines) into [(height, width), ...]."""
    lines = [ln.strip() for ln in data.decode("ascii").splitlines() if ln.strip()]
    if len(lines) % 2 != 0:
        raise ValueError("odd line count %d in width .txt" % len(lines))
    vals = []
    for ln in lines:
        tok = ln[:-1] if ln.endswith(",") else ln
        vals.append(int(tok))
    return [(vals[i], vals[i + 1]) for i in range(0, len(vals), 2)]


def _trunc_div(a, b):
    """C signed integer division truncating toward zero."""
    q = abs(a) // abs(b)
    return -q if (a < 0) ^ (b < 0) else q


def _c_isspace(code):
    return code < 0x100 and code in _ISSPACE_BYTES


def to_utf16_units(text):
    """Convert a Python str or sequence of u16 ints to a list of u16 code units (stops at NUL)."""
    if isinstance(text, str):
        units = [ord(ch) & 0xFFFF for ch in text]
    else:
        units = [int(u) & 0xFFFF for u in text]
    out = []
    for u in units:
        if u == 0:
            break
        out.append(u)
    return out


def lookup_latin(font, code):
    """Model fn:FONT_LookupGlyphLatin@0x00501650: direct index if <= 0xFF else glyph[0]."""
    code &= 0xFFFF
    if code > 0xFF:
        return font["glyphs"][0]
    return font["glyphs"][code]


def lookup_bsearch(font, code):
    """Model fn:FONT_LookupGlyphBSearch@0x00501690: binary search on u16 code, fallback glyph[31]."""
    code &= 0xFFFF
    glyphs = font["glyphs"]
    lo = 0
    hi = font["count"] - 1
    iters = 0
    if hi >= 0:
        while True:
            mid = _trunc_div(lo + hi, 2)
            g = glyphs[mid]
            iters += 1
            if code == g["code"]:
                return g
            if code < g["code"]:
                hi = mid - 1
            else:
                lo = mid + 1
            if iters >= 1001 or lo > hi:
                break
    if len(glyphs) > 31:
        return glyphs[31]
    return {"index": 31, "code": None, "width": 0, "height": font["height"], "frame": 0}


def measure_width_n(font, units, n_chars, lookup_fn=lookup_latin):
    """Model fn:FONT_GetTextWidthN@0x00501730.

    Skips '\\n' (0x000A). Skips 3 units for 'ÿc0'..'ÿc6' ONLY when i + 3 < n_chars.
    """
    units = to_utf16_units(units)
    n = len(units)
    width = 0
    i = 0
    while i < n and i < n_chars:
        u = units[i]
        if u == 0x0A:
            i += 1
            continue
        if (
            i + 3 < n_chars
            and u == 0xFF
            and i + 1 < n and units[i + 1] == 0x63
            and i + 2 < n and 0x30 <= units[i + 2] < 0x37
        ):
            i += 3
            continue
        width += lookup_fn(font, u)["width"]
        i += 1
    return width


def measure_raw_width_n(font, units, n_chars, lookup_fn=lookup_latin):
    """Model fn:FONT_GetRawWidthN@0x005017D0: no escape stripping, skips '\\n'."""
    units = to_utf16_units(units)
    n = len(units)
    width = 0
    i = 0
    while i < n and i < n_chars:
        u = units[i]
        if u != 0x0A:
            width += lookup_fn(font, u)["width"]
        i += 1
    return width


def measure_raw_width(font, units, lookup_fn=lookup_latin):
    """Model fn:FONT_GetRawWidth@0x00501820."""
    units = to_utf16_units(units)
    return measure_raw_width_n(font, units, len(units), lookup_fn=lookup_fn)


def measure_text_width(font, units, lookup_fn=lookup_latin):
    """Model fn:FONT_GetTextWidth@0x00501840: max pixel width across '\\n'-separated lines.

    On 0x00FF: if next unit case-insensitively matches 'm' (0x4D/0x6D), adds width of glyph 'm'
    (0x006D); else adds 0. Always advances by 3 units.
    """
    units = to_utf16_units(units)
    n = len(units)
    best = 0
    cur = 0
    i = 0
    while i < n:
        u = units[i]
        if u == 0:
            break
        if u == 0x0A:
            if cur > best:
                best = cur
            cur = 0
            i += 1
        elif u == 0xFF:
            nxt = units[i + 1] if (i + 1) < n else 0
            if nxt in (0x4D, 0x6D):
                cur += lookup_fn(font, 0x6D)["width"]
            i += 3
        else:
            cur += lookup_fn(font, u)["width"]
            i += 1
    return max(best, cur)


def measure_line_width(font, units, lookup_fn=lookup_latin):
    """Model fn:FONT_GetLineWidth@0x00501910: pixel width up to first '\\n' or NUL."""
    units = to_utf16_units(units)
    n = len(units)
    cur = 0
    i = 0
    while i < n:
        u = units[i]
        if u == 0x0A:
            return cur
        if u == 0xFF:
            nxt = units[i + 1] if (i + 1) < n else 0
            if nxt in (0x4D, 0x6D):
                cur += lookup_fn(font, 0x6D)["width"]
            i += 3
        else:
            cur += lookup_fn(font, u)["width"]
            i += 1
    return cur


def measure_text_height(font, units, line_height_num=16):
    """Model fn:FONT_GetTextHeight@0x005019C0."""
    units = to_utf16_units(units)
    lines = 1 + sum(1 for u in units if u == 0x0A)
    return _trunc_div(font["height"] * line_height_num * lines, 10)


def is_valid_char(byte_val):
    """Model fn:FONT_IsValidChar@0x00502550."""
    b = byte_val & 0xFF
    if b == 0xFF:
        return 0
    return (VALID_CHAR_BITMAP[b >> 5] >> (b & 31)) & 1


def draw_text_steps(font, units, x, y, box_w, color, centered=0, lookup_fn=lookup_latin, line_spacing_num=16):
    """Model fn:FONT_DrawText@0x00501A80: return list of (frame, x, y, color) draw calls."""
    units = to_utf16_units(units)
    n = len(units)
    base_x = x
    if centered != 0:
        lw = measure_line_width(font, units, lookup_fn=lookup_fn)
        x = base_x + ((box_w - lw) >> 1)
    calls = []
    i = 0
    while i < n:
        u = units[i]
        if u == 0xFF:
            nxt = units[i + 1] if (i + 1) < n else 0
            # UNICODE_Strncmp(&p[1], L"c", 1) returns 0 iff nxt == 'c' OR nxt == 0
            if nxt == 0x63 or nxt == 0:
                if i + 2 < n:
                    c = units[i + 2] - 0x30
                    if c >= 13:
                        c = 0
                    color = c
                    i += 3
                else:
                    color = 0
                    i += 2
                continue
            g = lookup_fn(font, u)
            calls.append((g["frame"], x, y, color))
            x += g["width"]
            i += 1
        elif u == 0x0A:
            i += 1
            if centered != 0:
                lw = measure_line_width(font, units[i:], lookup_fn=lookup_fn)
                x = base_x + ((box_w - lw) >> 1)
            else:
                x = base_x
            y += _trunc_div(-(font["height"] * line_spacing_num), 10)
        else:
            g = lookup_fn(font, u)
            calls.append((g["frame"], x, y, color))
            x += g["width"]
            i += 1
    return calls


def is_word_break(units, idx, lang_id=0):
    """Model fn:UNICODE_IsWordBreak@0x00526D30 (units includes trailing NUL if idx == len)."""
    if idx == 0:
        return 1
    u = units[idx] if idx < len(units) else 0
    if lang_id in (6, 8, 9):
        if u in CJK_FORBIDDEN_START:
            return 0
        if (0x61 <= u <= 0x7A) or (0xFF41 <= u <= 0xFF5A):
            return 0
        if (0x41 <= u <= 0x5A) or (0xFF21 <= u <= 0xFF3A):
            return 0
        if (0x30 <= u <= 0x39) or (0xFF10 <= u <= 0xFF19):
            return 0
        return 1
    if _c_isspace(u):
        return 0
    prev = units[idx - 1] if (idx - 1) < len(units) else 0
    if _c_isspace(prev):
        return 1
    return 0


def _wrap_alloc_slice(units, start, count, trim_leading):
    if trim_leading and start < len(units) and _c_isspace(units[start]):
        start += 1
        count -= 1
    return units[start:start + max(0, count)]


def wrap_first_line(font, units, max_width, lang_id=0, lookup_fn=lookup_latin):
    """Model first line decision of fn:FONT_WrapText@0x00502970.

    Returns (mode, slice_units, next_start) where mode is 'single', 'hard', or 'word'.
    """
    units = to_utf16_units(units)
    n = len(units)
    if measure_width_n(font, units, n, lookup_fn=lookup_fn) <= max_width:
        return ("single", list(units), n + 1)
    start = 0
    end = n
    if n > start:
        while end > start:
            w = measure_width_n(font, units[start:], end - start + 1, lookup_fn=lookup_fn)
            if w <= max_width:
                while end > start and end != n and is_word_break(units[start:], end - start + 1, lang_id=lang_id) == 0:
                    end -= 1
                break
            end -= 1
    if end == start:
        end = n
        while end > start and measure_width_n(font, units[start:], end - start + 1, lookup_fn=lookup_fn) > max_width:
            end -= 1
        line = _wrap_alloc_slice(units, start, end - start + 1, trim_leading=True)
        return ("hard", line, end + 1)
    line = _wrap_alloc_slice(units, start, end - start + 1, trim_leading=True)
    return ("word", line, end + 1)


def wrap_text(font, units, max_width, lang_id=0, lookup_fn=lookup_latin):
    """Model full linked-list output of fn:FONT_WrapText@0x00502970."""
    units = to_utf16_units(units)
    n = len(units)
    if measure_width_n(font, units, n, lookup_fn=lookup_fn) <= max_width:
        return [list(units)]
    out = []
    start = 0
    while start <= n:
        end = n
        if n > start:
            while end > start:
                w = measure_width_n(font, units[start:], end - start + 1, lookup_fn=lookup_fn)
                if w <= max_width:
                    while end > start and end != n and is_word_break(units[start:], end - start + 1, lang_id=lang_id) == 0:
                        end -= 1
                    break
                end -= 1
        if end == start:
            end = n
            while end > start and measure_width_n(font, units[start:], end - start + 1, lookup_fn=lookup_fn) > max_width:
                end -= 1
            out.append(_wrap_alloc_slice(units, start, end - start + 1, trim_leading=True))
            start = end + 1
            continue
        out.append(_wrap_alloc_slice(units, start, end - start + 1, trim_leading=True))
        start = end + 1
    return out


def truncate_to_width(font, units, max_width, lookup_fn=lookup_latin):
    """Model fn:TEXTBOX_TruncateToWidth@0x004FBEE0 (in-place NUL at first prefix >= max_width)."""
    units = to_utf16_units(units)
    keep = 0
    for i in range(len(units)):
        if measure_raw_width_n(font, units, i + 1, lookup_fn=lookup_fn) >= max_width:
            break
        keep = i + 1
    return units[:keep]


def truncate_with_ellipsis(font, units, max_width, lookup_fn=lookup_latin):
    """Model fn:FONT_TruncateWithEllipsis@0x00503EC0."""
    units = to_utf16_units(units)
    # 0x00526F70 converts up to 299 chars narrowing to low byte
    narrow = [u & 0xFF for u in units[:299]]
    # stops at first NUL byte in narrow
    if 0 in narrow:
        narrow = narrow[:narrow.index(0)]
    n = len(narrow)
    keep = 0
    truncated = False
    for i in range(n):
        if measure_raw_width_n(font, units, i + 1, lookup_fn=lookup_fn) >= max_width:
            truncated = True
            break
        keep = i + 1
    out = narrow[:keep]
    if truncated:
        out = out + [0x2E, 0x2E, 0x2E]
    return keep, out[:298]


def map_to_unicode(font_map, code):
    """Model fn:UNICODE_MapToUnicode@0x00527A50 using default.map pairs (low bytes) and indices."""
    code &= 0xFFFF
    if code < 0x20:
        return code
    pairs = [(a & 0xFF, b & 0xFF) for a, b in font_map["pairs"]]
    indices = font_map["indices"]
    hi = len(indices) - 1
    if hi < 0:
        return 0xFFFFFFFF
    lo_val = pairs[indices[0]][0]
    hi_val = pairs[indices[hi]][0]
    if code < lo_val or code > hi_val:
        return 0xFFFFFFFF
    if code == hi_val:
        return pairs[indices[hi]][1]
    lo = 0
    mid = hi >> 1
    while hi - lo > 1:
        v = pairs[indices[mid]][0]
        if code < v:
            hi = mid
        else:
            lo = mid
        mid = (hi + lo) >> 1
    if pairs[indices[mid]][0] != code:
        return 0xFFFFFFFF
    return pairs[indices[mid]][1]


def _read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def inspect_file(path):
    data = _read_bytes(path)
    ext = os.path.splitext(path)[1].lower()
    if ext == ".map":
        m = parse_font_map(data)
        rng_s = ", ".join("0x%02X..0x%02X" % r for r in m["ranges"])
        print("%s: KAMAP name=%r unk_pad=%d count=%d ranges=[%s] leftover=%d" % (
            path, m["name"].decode("ascii", "replace"), m["unk_pad"], m["count"], rng_s, m["leftover"]))
        return 0
    if ext == ".tbl":
        if data.startswith(WOO_MAGIC):
            t = parse_font_tbl(data)
            ws = [g["width"] for g in t["glyphs"]]
            hs = sorted(set(g["height"] for g in t["glyphs"]))
            zero_w = [g["index"] for g in t["glyphs"] if g["width"] == 0]
            print("%s: Woo! ver=%d count=%d height=%d unk_0b=%d w=[%d..%d] h=%s zero_w=%s leftover=%d" % (
                path, t["version"], t["count"], t["height"], t["unk_0b"],
                min(ws), max(ws), hs, zero_w, t["leftover"]))
            return 0
        t = parse_text_tbl(data)
        non_id = [(i, a, b) for i, (a, b) in enumerate(t["rows"]) if a != b]
        print("%s: ASCII %s lines=%d rows=%d non_identity=%d" % (
            path, t["kind"], t["lines"], len(t["rows"]), len(non_id)))
        return 0
    if ext == ".txt":
        try:
            pairs = parse_width_txt(data)
            print("%s: width_txt pairs=%d h=%s w=[%d..%d]" % (
                path, len(pairs), sorted(set(h for h, _ in pairs)),
                min(w for _, w in pairs), max(w for _, w in pairs)))
        except ValueError:
            lines = data.decode("ascii", "replace").splitlines()
            print("%s: text lines=%d bytes=%d" % (path, len(lines), len(data)))
        return 0
    print("%s: unsupported extension %r (%d B)" % (path, ext, len(data)), file=sys.stderr)
    return 1


def survey(root):
    font_dir = os.path.join(root, "data", "local", "font")
    if not os.path.isdir(font_dir):
        print("ERROR: missing directory %s" % font_dir, file=sys.stderr)
        return 1

    tbl_paths = []
    map_paths = []
    dc6_paths = {}
    txt_paths = []
    for dp, _dns, fns in os.walk(font_dir):
        for fn in sorted(fns):
            p = os.path.join(dp, fn)
            rel_stem = os.path.splitext(os.path.relpath(p, font_dir))[0].lower()
            ext = os.path.splitext(fn)[1].lower()
            if ext == ".tbl":
                tbl_paths.append((rel_stem, p))
            elif ext == ".map":
                map_paths.append((rel_stem, p))
            elif ext == ".dc6":
                dc6_paths[rel_stem] = p
            elif ext == ".txt":
                txt_paths.append((rel_stem, p))
    tbl_paths.sort()
    map_paths.sort()
    txt_paths.sort()

    woo_files = 0
    text_tbl_files = 0
    glyphs = 0
    leftover_bytes = 0
    unk_anomalies = 0
    height_mismatches = 0
    zero_width = 0
    dc6_files = len(dc6_paths)
    dc6_paired = 0
    dc6_frames = 0
    dc6_oob = 0
    width_gt_dc6 = 0
    map_files = 0
    map_ranges = 0
    map_entries = 0
    map_leftover = 0
    map_eq_default_tbl = 0
    txt_files = len(txt_paths)
    width_txt_files = 0
    width_txt_matches = 0
    width_txt_mismatches = 0
    errors = 0

    woo_by_stem = {}
    default_tbl_rows = None
    map_pairs = None

    # Parse all DC6 atlases under data/local/font/
    dc6_parsed = {}
    for stem, p in sorted(dc6_paths.items()):
        try:
            d = dc6.parse(_read_bytes(p))
            dc6_parsed[stem] = d
            dc6_frames += len(d["frames"])
        except Exception as exc:
            print("ERROR dc6 %s: %s" % (p, exc), file=sys.stderr)
            errors += 1

    # Parse all .tbl files
    for stem, p in tbl_paths:
        raw = _read_bytes(p)
        if raw.startswith(WOO_MAGIC):
            try:
                t = parse_font_tbl(raw)
            except ValueError as exc:
                print("ERROR tbl %s: %s" % (p, exc), file=sys.stderr)
                errors += 1
                continue
            woo_files += 1
            woo_by_stem[stem] = t
            glyphs += t["count"]
            leftover_bytes += t["leftover"]
            if t["leftover"] != 0:
                errors += 1
            for g in t["glyphs"]:
                if g["unk_02"] != 0 or g["unk_05"] != 1 or g["unk_06"] != 0 or g["unk_0a"] != 0:
                    unk_anomalies += 1
                if g["height"] != t["height"]:
                    height_mismatches += 1
                if g["width"] == 0:
                    zero_width += 1
            if stem in dc6_parsed:
                dc6_paired += 1
                frames = dc6_parsed[stem]["frames"]
                n_frames = len(frames)
                for g in t["glyphs"]:
                    if g["frame"] >= n_frames:
                        dc6_oob += 1
                        errors += 1
                    elif g["width"] > frames[g["frame"]]["width"]:
                        width_gt_dc6 += 1
            else:
                print("ERROR missing paired dc6 for %s" % p, file=sys.stderr)
                errors += 1
            ws = [g["width"] for g in t["glyphs"]]
            print("woo %-26s ver=%d n=%d h=%2d unk_0b=%2d w=[%2d..%2d] dc6=%dx%d" % (
                stem, t["version"], t["count"], t["height"], t["unk_0b"],
                min(ws), max(ws),
                dc6_parsed[stem]["frames"][0]["width"] if stem in dc6_parsed else -1,
                dc6_parsed[stem]["frames"][0]["height"] if stem in dc6_parsed else -1))
        else:
            try:
                t = parse_text_tbl(raw)
            except ValueError as exc:
                print("ERROR text tbl %s: %s" % (p, exc), file=sys.stderr)
                errors += 1
                continue
            text_tbl_files += 1
            if t["kind"] == "unicode_map":
                default_tbl_rows = t["rows"]
            print("txt %-26s kind=%s rows=%d" % (stem, t["kind"], len(t["rows"])))

    # Parse all .map files
    for stem, p in map_paths:
        try:
            m = parse_font_map(_read_bytes(p))
        except ValueError as exc:
            print("ERROR map %s: %s" % (p, exc), file=sys.stderr)
            errors += 1
            continue
        map_files += 1
        map_ranges += m["range_count"]
        map_entries += m["count"]
        map_leftover += m["leftover"]
        if m["leftover"] != 0:
            errors += 1
        map_pairs = m["pairs"]
        print("map %-26s name=%r n=%d ranges=%d leftover=%d" % (
            stem, m["name"].decode("ascii", "replace"), m["count"], m["range_count"], m["leftover"]))

    if default_tbl_rows is not None and map_pairs is not None and default_tbl_rows == map_pairs:
        map_eq_default_tbl = 1

    # Check .txt files
    for stem, p in txt_paths:
        raw = _read_bytes(p)
        if stem in woo_by_stem:
            try:
                pairs = parse_width_txt(raw)
            except ValueError as exc:
                print("ERROR width txt %s: %s" % (p, exc), file=sys.stderr)
                errors += 1
                continue
            width_txt_files += 1
            t = woo_by_stem[stem]
            if len(pairs) != len(t["glyphs"]):
                width_txt_mismatches += abs(len(pairs) - len(t["glyphs"]))
                errors += 1
            for (th, tw), g in zip(pairs, t["glyphs"]):
                if th == g["height"] and tw == g["width"]:
                    width_txt_matches += 1
                else:
                    width_txt_mismatches += 1
                    errors += 1

    print(
        "SURVEY font_tbl woo_files=%d text_tbl_files=%d glyphs=%d leftover_bytes=%d "
        "unk_anomalies=%d height_mismatches=%d zero_width=%d dc6_files=%d dc6_paired=%d "
        "dc6_frames=%d dc6_oob=%d width_gt_dc6=%d map_files=%d map_ranges=%d map_entries=%d "
        "map_leftover=%d map_eq_default_tbl=%d txt_files=%d width_txt_files=%d "
        "width_txt_matches=%d width_txt_mismatches=%d errors=%d" % (
            woo_files, text_tbl_files, glyphs, leftover_bytes,
            unk_anomalies, height_mismatches, zero_width, dc6_files, dc6_paired,
            dc6_frames, dc6_oob, width_gt_dc6, map_files, map_ranges, map_entries,
            map_leftover, map_eq_default_tbl, txt_files, width_txt_files,
            width_txt_matches, width_txt_mismatches, errors,
        )
    )
    return 1 if errors else 0


def main(argv):
    if len(argv) >= 3 and argv[1] == "inspect":
        rc = 0
        for p in argv[2:]:
            rc |= inspect_file(p)
        return rc
    if len(argv) == 3 and argv[1] == "survey":
        return survey(argv[2])
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
