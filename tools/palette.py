"""Decode Diablo II palettes (pal.dat, pal.pl2) and colour-shift .dat tables (items, monsters).

Usage:
  python3 -I tools/palette.py survey <root>        check every palette/<name>/pal.dat, pal.pl2 sub-table
                                                   partition, and all 72 monster colour .dat files
                                                   (last line: SURVEY palette ... errors=N)
  python3 -I tools/palette.py swatch <root> <out>  write one 16x16-swatch PNG per palette into <out>
  python3 -I tools/palette.py itempal <root>       check every items/palette/*.dat against colors.txt
                                                   (last line: SURVEY itempal files=N maps=N ... errors=N)
  python3 -I tools/palette.py itemswatch <root> <out> [--palette P]
                                                   one PNG per .dat: 21 rows (one per map) of 256 swatches

<root> is a merged data tree (e.g. workspace/merged). Layouts in docs/formats/palette.md and
docs/formats/item-palette.md.
Item colour shifts: items/palette/<name>.dat is 21 maps of 256 palette indices; shift_rgb() turns a
palette plus one map into a shifted palette (index i shows the colour of map[i], index 0 kept, since 0
is transparent in DC6/DCC renders). Which file and which map the game uses for an item follows
items/0003 [I] (ITEM_SHIFT_FILES, item_art.shift_map), see the format doc.
Monster colour shifts: monsters/*/cof/palshift.dat (70 files x 8 x 256 B), monsters/randtransforms.dat
(30 x 256 B), monsters/greenblood.dat (1 x 256 B).
pal.dat is 256 entries of 3 bytes stored B, G, R; load() returns R, G, B (768 bytes) ready for
tools/png.py. Which palette the game uses for an asset is code behaviour and not decided here;
palette_for_tiles() is a documented renderer heuristic. Stdlib only. Read-only except swatch.
"""
import glob
import hashlib
import os
import sys

PALETTE_DIR = os.path.join("data", "global", "palette")
PL2_PREFIX = 1024
PL2_FIXED_SIZE = 0x6B600  # 439 808 B: everything before the text-colour triples + shift tail
PL2_TEXT_RECORD_SIZE = 3 + 256  # 1 RGB triple (3 B) + 1 remap (256 B) = 259 B per text colour
# Fixed .pl2 sub-table partition up to 0x6B600: (offset, size, name)
PL2_FIXED_SECTIONS = (
    (0x00000, 1024, "base_palette"),       # 256 x 4 (R, G, B, 0)
    (0x00400, 8192, "light_levels"),       # 32 x 256
    (0x02400, 4096, "inv_color_vars"),     # 16 x 256 (brightening steps to white)
    (0x03400, 256, "selected_shift"),      # 1 x 256
    (0x03500, 196608, "alpha_blends"),     # 3 x 256 x 256 (25%, 50%, 75%)
    (0x33500, 65536, "additive_blend"),    # 256 x 256 (symmetric)
    (0x43500, 65536, "mult_blend"),        # 256 x 256 (symmetric)
    (0x53500, 28416, "hue_vars"),          # 111 x 256 (row 98 all-zero)
    (0x5A400, 256, "red_tones"),           # 1 x 256
    (0x5A500, 256, "green_tones"),         # 1 x 256
    (0x5A600, 256, "blue_tones"),          # 1 x 256
    (0x5A700, 3584, "zero_pad_14"),        # 14 x 256 (all zero in all 16 files)
    (0x5B500, 65536, "extra_blend"),       # 256 x 256 (asymmetric)
    (0x6B500, 256, "darkened_shift"),      # 1 x 256
)
ITEM_PALETTE_DIR = os.path.join("data", "global", "items", "palette")
MONSTER_DIR = os.path.join("data", "global", "monsters")
ITEM_MAP_SIZE = 256
PALSHIFT_MAPS = 8
RANDTRANSFORMS_MAPS = 30
GREENBLOOD_MAPS = 1
# [I] transform type n (1..8) -> ITEM_SHIFT_FILES[n - 1], map c = bytes c*256 (c < 21): the loaders
# 0x00505550 / 0x00600B80 and getter 0x00600C20 (docs/findings/items/0003-item-graphics.md). Types 3
# and 4 (gold, brown) are loaded but never served, and a blank colour gives no shift; see
# item_art.shift_map and docs/formats/item-palette.md.
ITEM_SHIFT_FILES = ("grey", "grey2", "gold", "brown", "greybrown", "invgrey", "invgrey2", "invgreybrown")


class PaletteError(ValueError):
    pass


def decode_dat(data):
    """pal.dat bytes -> 768 bytes R,G,B (the file stores B,G,R)."""
    if len(data) != 768:
        raise PaletteError("pal.dat is %d bytes, not 768" % len(data))
    out = bytearray(768)
    for i in range(256):
        b, g, r = data[3 * i:3 * i + 3]
        out[3 * i:3 * i + 3] = bytes((r, g, b))
    return bytes(out)


def load(root, name):
    with open(os.path.join(root, PALETTE_DIR, name, "pal.dat"), "rb") as f:
        return decode_dat(f.read())


def colour_codes(root):
    """colors.txt Code column in row order (row index = colour index stored by the item tables)."""
    path = os.path.join(root, "data", "global", "excel", "colors.txt")
    with open(path, encoding="latin-1") as f:
        lines = f.read().splitlines()
    head = lines[0].split("\t")
    k = head.index("Code")
    return [ln.split("\t")[k] for ln in lines[1:] if ln.strip()]


def item_shift_maps(root, name):
    """items/palette/<name>.dat -> list of 256-byte maps (21 in stock data)."""
    with open(os.path.join(root, ITEM_PALETTE_DIR, name + ".dat"), "rb") as f:
        data = f.read()
    if len(data) == 0 or len(data) % ITEM_MAP_SIZE:
        raise PaletteError("%s.dat is %d bytes, not a multiple of 256" % (name, len(data)))
    return [data[i:i + ITEM_MAP_SIZE] for i in range(0, len(data), ITEM_MAP_SIZE)]


def shift_rgb(rgb, remap):
    """Palette (768 B R,G,B) + one 256-byte map -> palette where index i shows rgb[remap[i]].
    Index 0 keeps its colour: it is the transparent index of our DC6/DCC renders (renderer choice)."""
    out = bytearray(rgb)
    for i in range(1, 256):
        j = remap[i]
        out[3 * i:3 * i + 3] = rgb[3 * j:3 * j + 3]
    return bytes(out)


def parse_shift(root, spec):
    """'<file>:<code-or-index>' (e.g. 'invgreybrown:cred', 'grey:9') -> (file, index, map bytes)."""
    if ":" not in spec:
        raise PaletteError("shift %r is not <file>:<code-or-index>" % spec)
    name, sel = spec.split(":", 1)
    maps = item_shift_maps(root, name)
    if sel.isdigit():
        idx = int(sel)
    else:
        codes = colour_codes(root)
        if sel not in codes:
            raise PaletteError("colour code %r not in colors.txt" % sel)
        idx = codes.index(sel)
    if not 0 <= idx < len(maps):
        raise PaletteError("map %d out of range 0..%d" % (idx, len(maps) - 1))
    return name, idx, maps[idx]


def _hue_name(dr, dg, db):
    """Coarse colour family of the mean target colour of a map's changed entries (luminance removed).
    A data heuristic for the itempal check, not game behaviour."""
    m = (dr + dg + db) / 3.0
    r, g, b = dr - m, dg - m, db - m
    if max(abs(r), abs(g), abs(b)) < 4:
        return "grey"
    if r > 0 and b < 0 and g > -0.25 * r:
        return "yellow"   # yellow, gold, orange: red and green up, blue down
    if r > 0 and b > 0 and g < 0:
        return "purple"
    if r == max(r, g, b):
        return "red"
    if g == max(r, g, b):
        return "green"
    return "blue"


# colours.txt code -> expected family of its map's mean colour (from the code names; a heuristic)
CODE_FAMILY = {"whit": "grey", "lgry": "grey", "dgry": "grey", "blac": "grey", "bwht": "grey",
               "lblu": "blue", "dblu": "blue", "cblu": "blue", "lred": "red", "dred": "red",
               "cred": "red", "lgrn": "green", "dgrn": "green", "cgrn": "green", "lyel": "yellow",
               "dyel": "yellow", "lgld": "yellow", "dgld": "yellow", "lpur": "purple",
               "dpur": "purple", "oran": "yellow"}


def itempal(root, verbose=True):
    """Account for every items/palette/*.dat byte; check the 21 x 256 split against colors.txt."""
    import hashlib
    base = os.path.join(root, ITEM_PALETTE_DIR)
    codes = colour_codes(root)
    units = load(root, "units")
    names = sorted(n[:-4] for n in os.listdir(base) if n.lower().endswith(".dat"))
    files = maps = errors = identity = changed = maps_moved = family_ok = family_bad = 0
    nonid_hi_lo = [0, 0]   # changed entries whose source index is < 32 or >= 160 / elsewhere
    hashes = {}
    for name in names:
        try:
            ms = item_shift_maps(root, name)
        except (OSError, PaletteError) as e:
            errors += 1
            print("FAIL %s: %s" % (name, e))
            continue
        files += 1
        raw = b"".join(ms)
        if verbose:
            per = {w: sum(1 for k in range(len(raw)) if raw[k] == k % w) for w in (128, 192, 224, 256, 384, 768)}
            print("%-13s bytes equal to (offset mod W): %s" % (name, ", ".join(
                "W=%d %.1f%%" % (w, 100.0 * c / len(raw)) for w, c in per.items())))
            nm = len(raw) // 256
            tr = sum(1 for i in range(256) for n in range(nm) if raw[i * nm + n] == i)
            print("%-13s transposed (256 x %d, index-major) identity: %.1f%%" % (name, nm, 100.0 * tr / len(raw)))
        hashes.setdefault(hashlib.sha256(raw).hexdigest(), []).append(name)
        if len(ms) != len(codes):
            errors += 1
            print("FAIL %s: %d maps, colors.txt has %d rows" % (name, len(ms), len(codes)))
        fam_line = []
        for n, m in enumerate(ms):
            maps += 1
            ch = [j for j in range(256) if m[j] != j]
            identity += 256 - len(ch)
            changed += len(ch)
            if ch:
                maps_moved += 1
            for j in ch:
                nonid_hi_lo[0 if (j < 40 or j >= 160) else 1] += 1
            inner = [j for j in ch if 0 < j < 255]
            k = max(1, len(inner))
            d = [sum(units[3 * m[j] + c] for j in inner) / k for c in range(3)]
            fam = _hue_name(*d)
            code = codes[n] if n < len(codes) else "?"
            ok = CODE_FAMILY.get(code) == fam
            family_ok += ok
            family_bad += not ok
            fam_line.append("%s%s" % (code, "" if ok else "!=" + fam))
        if verbose:
            print("%-13s %d B = %d x 256; identity %d/%d entries; families %s" % (
                name, len(raw), len(ms), sum(1 for m in ms for j in range(256) if m[j] == j),
                256 * len(ms), " ".join(fam_line)))
    groups = sorted(sorted(v) for v in hashes.values())
    if verbose:
        print("byte-identical groups: %s" % "; ".join("+".join(g) for g in groups))
        print("changed entries by source index: outside 40..159 %d, inside %d" % tuple(nonid_hi_lo))
    print("SURVEY itempal files=%d maps=%d codes=%d identity=%d changed=%d distinct_files=%d "
          "family_ok=%d family_bad=%d errors=%d" % (files, maps, len(codes), identity, changed,
                                                     len(groups), family_ok, family_bad, errors))
    return 1 if errors else 0


def itemswatch(root, out, palette_name="units"):
    """One PNG per .dat: row n = map n applied to the 256 palette entries (8x8 px swatches)."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import png
    rgb = load(root, palette_name)
    base = os.path.join(root, ITEM_PALETTE_DIR)
    for name in sorted(n[:-4] for n in os.listdir(base) if n.lower().endswith(".dat")):
        ms = [bytes(range(256))] + item_shift_maps(root, name)   # row 0: unshifted reference
        w, h = 256 * 4, len(ms) * 8
        px = bytearray(w * h)
        for row, m in enumerate(ms):
            for y in range(row * 8, row * 8 + 8):
                for x in range(w):
                    px[y * w + x] = m[x // 4]
        png.write_indexed(os.path.join(out, name + ".png"), w, h, px, rgb, transparent=())
    return 0


def palette_for_tiles(rel):
    """Heuristic palette for a DT1/DS1 path relative to data/global/tiles (docs/formats/palette.md)."""
    top = rel.replace("\\", "/").lower().split("/", 1)[0]
    return {"act1": "act1", "act2": "act2", "act3": "act3", "act4": "act4",
            "expansion": "act5"}.get(top, "act1")


def parse_pl2(data):
    """Partition a pal.pl2 buffer into its named sub-tables, accounting for every byte.

    Returns dict mapping section name -> bytes, plus 'text_colors' (list of (r, g, b) triples)
    and 'text_shifts' (list of 256-byte remaps). Raises PaletteError on unexpected size.
    """
    if len(data) < PL2_FIXED_SIZE:
        raise PaletteError("pal.pl2 is %d bytes (< fixed %d)" % (len(data), PL2_FIXED_SIZE))
    tail = len(data) - PL2_FIXED_SIZE
    if tail % PL2_TEXT_RECORD_SIZE != 0:
        raise PaletteError("pal.pl2 tail %d bytes is not a multiple of %d" % (tail, PL2_TEXT_RECORD_SIZE))
    n_txt = tail // PL2_TEXT_RECORD_SIZE
    out = {}
    cursor = 0
    for off, size, name in PL2_FIXED_SECTIONS:
        if off != cursor:
            raise PaletteError("internal section table gap at 0x%x != 0x%x" % (off, cursor))
        out[name] = data[off:off + size]
        cursor += size
    if cursor != PL2_FIXED_SIZE:
        raise PaletteError("internal fixed size mismatch 0x%x != 0x%x" % (cursor, PL2_FIXED_SIZE))
    triples_end = PL2_FIXED_SIZE + 3 * n_txt
    out["text_colors"] = [
        (data[PL2_FIXED_SIZE + 3 * i], data[PL2_FIXED_SIZE + 3 * i + 1], data[PL2_FIXED_SIZE + 3 * i + 2])
        for i in range(n_txt)
    ]
    out["text_shifts"] = [
        data[triples_end + 256 * i:triples_end + 256 * (i + 1)]
        for i in range(n_txt)
    ]
    if triples_end + 256 * n_txt != len(data):
        raise PaletteError("pal.pl2 length mismatch")
    return out


def decode_remap_table(data, expected_maps=None, label="remap"):
    """Split a raw N x 256 colour-remap .dat file into a list of 256-byte maps."""
    if len(data) == 0 or len(data) % ITEM_MAP_SIZE != 0:
        raise PaletteError("%s is %d bytes, not a non-empty multiple of 256" % (label, len(data)))
    n = len(data) // ITEM_MAP_SIZE
    if expected_maps is not None and n != expected_maps:
        raise PaletteError("%s has %d maps (%d B), expected %d" % (label, n, len(data), expected_maps))
    return [data[i:i + ITEM_MAP_SIZE] for i in range(0, len(data), ITEM_MAP_SIZE)]


def monster_palshift_maps(root, token):
    """data/global/monsters/<token>/cof/palshift.dat -> list of 8 256-byte maps."""
    path = os.path.join(root, MONSTER_DIR, token, "cof", "palshift.dat")
    with open(path, "rb") as f:
        return decode_remap_table(f.read(), PALSHIFT_MAPS, label="%s/cof/palshift.dat" % token)


def randtransform_maps(root):
    """data/global/monsters/randtransforms.dat -> list of 30 256-byte maps."""
    path = os.path.join(root, MONSTER_DIR, "randtransforms.dat")
    with open(path, "rb") as f:
        return decode_remap_table(f.read(), RANDTRANSFORMS_MAPS, label="randtransforms.dat")


def greenblood_map(root):
    """data/global/monsters/greenblood.dat -> single 256-byte map."""
    path = os.path.join(root, MONSTER_DIR, "greenblood.dat")
    with open(path, "rb") as f:
        return decode_remap_table(f.read(), GREENBLOOD_MAPS, label="greenblood.dat")[0]


def _is_symmetric_256(tbl):
    for a in range(256):
        row = a * 256
        for b in range(a + 1, 256):
            if tbl[row + b] != tbl[b * 256 + a]:
                return False
    return True


def survey(root):
    base = os.path.join(root, PALETTE_DIR)
    errors = 0
    pal_dat_count = 0
    pl2_count = 0
    pl2_bytes = 0
    pl2_text_13 = 0
    pl2_text_12 = 0
    pl2_sym_ok = 0
    pl2_zero_pad_ok = 0
    ref_text_colors = None
    names = sorted(os.listdir(base))
    for name in names:
        try:
            with open(os.path.join(base, name, "pal.dat"), "rb") as f:
                dat = f.read()
            rgb = decode_dat(dat)
            pal_dat_count += 1
        except (OSError, PaletteError) as e:
            errors += 1
            print("FAIL %s: %s" % (name, e))
            continue
        if rgb[:3] != b"\x00\x00\x00" or rgb[765:] != b"\xff\xff\xff":
            errors += 1
        line = "%-10s pal.dat 768 B, index0 rgb=%s index255 rgb=%s" % (name, rgb[:3].hex(), rgb[765:].hex())
        p = os.path.join(base, name, "pal.pl2")
        if os.path.exists(p):
            try:
                with open(p, "rb") as f:
                    q = f.read()
                sec = parse_pl2(q)
                pl2_count += 1
                pl2_bytes += len(q)
            except (OSError, PaletteError) as e:
                errors += 1
                print("FAIL %s pal.pl2: %s" % (name, e))
                continue
            pre = sec["base_palette"]
            same = all(pre[4 * i:4 * i + 3] == rgb[3 * i:3 * i + 3] for i in range(256))
            pad = {pre[4 * i + 3] for i in range(256)}
            n_txt = len(sec["text_colors"])
            if n_txt == 13:
                pl2_text_13 += 1
                if ref_text_colors is None:
                    ref_text_colors = sec["text_colors"]
            elif n_txt == 12:
                pl2_text_12 += 1
            else:
                errors += 1
            if ref_text_colors is not None and sec["text_colors"] != ref_text_colors[:n_txt]:
                errors += 1
            zero_pad = all(b == 0 for b in sec["zero_pad_14"])
            if zero_pad:
                pl2_zero_pad_ok += 1
            else:
                errors += 1
            sym_ok = _is_symmetric_256(sec["additive_blend"]) and _is_symmetric_256(sec["mult_blend"])
            if sym_ok:
                pl2_sym_ok += 1
            else:
                errors += 1
            line += "; pal.pl2 %d B, text=%d, base_ok=%s, zero_pad=%s, sym=%s" % (
                len(q), n_txt, same and pad == {0}, zero_pad, sym_ok)
            if not same or pad != {0}:
                errors += 1
        else:
            line += "; no pal.pl2"
        print(line)

    # Monster colour .dat files: 70 palshift.dat + 1 randtransforms.dat + 1 greenblood.dat = 72 files
    mon_base = os.path.join(root, MONSTER_DIR)
    palshift_paths = sorted(glob.glob(os.path.join(mon_base, "*", "cof", "palshift.dat")))
    palshift_files = 0
    palshift_maps = 0
    palshift_id = 0
    palshift_nonid = 0
    palshift_hashes = set()
    for p in palshift_paths:
        try:
            with open(p, "rb") as f:
                raw = f.read()
            ms = decode_remap_table(raw, PALSHIFT_MAPS, label=p)
        except (OSError, PaletteError) as e:
            errors += 1
            print("FAIL %s: %s" % (p, e))
            continue
        palshift_files += 1
        palshift_hashes.add(hashlib.sha256(raw).hexdigest())
        for m in ms:
            palshift_maps += 1
            if all(m[i] == i for i in range(256)):
                palshift_id += 1
            else:
                palshift_nonid += 1
            if m[0] != 0 or m[255] != 255:
                errors += 1

    rand_maps = 0
    rand_nonid = 0
    try:
        rms = randtransform_maps(root)
        rand_maps = len(rms)
        for m in rms:
            if any(m[i] != i for i in range(256)):
                rand_nonid += 1
            if m[0] != 0 or m[255] != 255:
                errors += 1
    except (OSError, PaletteError) as e:
        errors += 1
        print("FAIL randtransforms.dat: %s" % e)

    green_changed = 0
    try:
        gm = greenblood_map(root)
        green_changed = sum(1 for i in range(256) if gm[i] != i)
        if gm[0] != 0 or gm[255] != 255:
            errors += 1
    except (OSError, PaletteError) as e:
        errors += 1
        print("FAIL greenblood.dat: %s" % e)

    mon_dat_total = palshift_files + (1 if rand_maps else 0) + (1 if green_changed else 0)
    print("monster colour .dat: %d files (palshift=%d distinct=%d maps=%d id=%d nonid=%d; "
          "randtransforms=%d nonid=%d; greenblood_changed=%d)" % (
              mon_dat_total, palshift_files, len(palshift_hashes), palshift_maps, palshift_id,
              palshift_nonid, rand_maps, rand_nonid, green_changed))
    print("SURVEY palette pal_dat=%d pl2=%d pl2_bytes=%d pl2_text13=%d pl2_text12=%d "
          "pl2_sym_ok=%d pl2_zero_pad_ok=%d mon_dat=%d palshift_files=%d palshift_distinct=%d "
          "palshift_maps=%d palshift_id=%d palshift_nonid=%d rand_maps=%d rand_nonid=%d "
          "greenblood_changed=%d errors=%d" % (
              pal_dat_count, pl2_count, pl2_bytes, pl2_text_13, pl2_text_12,
              pl2_sym_ok, pl2_zero_pad_ok, mon_dat_total, palshift_files, len(palshift_hashes),
              palshift_maps, palshift_id, palshift_nonid, rand_maps, rand_nonid,
              green_changed, errors))
    return 1 if errors else 0


def swatch(root, out):
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import png
    base = os.path.join(root, PALETTE_DIR)
    for name in sorted(os.listdir(base)):
        rgb = load(root, name)
        px = bytearray(256 * 256)
        for y in range(256):
            for x in range(256):
                px[y * 256 + x] = (y // 16) * 16 + x // 16
        png.write_indexed(os.path.join(out, name + ".png"), 256, 256, px, rgb, transparent=())
    return 0


def main(argv):
    if len(argv) >= 2 and argv[0] == "survey":
        return survey(argv[1])
    if len(argv) >= 3 and argv[0] == "swatch":
        return swatch(argv[1], argv[2])
    if len(argv) >= 2 and argv[0] == "itempal":
        return itempal(argv[1])
    if len(argv) >= 3 and argv[0] == "itemswatch":
        p = argv[argv.index("--palette") + 1] if "--palette" in argv else "units"
        return itemswatch(argv[1], argv[2], p)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
