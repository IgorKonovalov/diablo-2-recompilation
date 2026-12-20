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
