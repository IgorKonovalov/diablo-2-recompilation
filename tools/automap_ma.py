#!/usr/bin/env python3
"""Parser and survey for Diablo II 1.14d saved automap files (.map and .ma0-.ma3).

Usage:
  python3 -I tools/automap_ma.py inspect <file.map|file.ma0..3>
  python3 -I tools/automap_ma.py survey <path> [<path> ...]

Formats (little-endian):
  - <char>.map (24 B):
      +0x00 u32 unk_00 (observed: 12)
      +0x04 u32 unk_04 (observed: 1 or 3)
      +0x08 u32[4] seeds (four u32 map seeds corresponding to .ma0-.ma3)
  - <char>.ma0 .. <char>.ma3 (0 B when empty, or >= 400 B):
      +0x000 u32[100] layer_offsets (one per Levels.txt Layer 0..99; 0 = absent)
      For each non-zero offset, a layer block:
        +0x00 u32 unk_00 (observed: 0)
        +0x04 u32 layer_id (equals offset-table slot index)
        +0x08 u32 unk_08 (observed: 0)
        +0x0C u32 signature (0x2F2ED81B)
        +0x10 u32 size0  (byte length of cell list 0, multiple of 6)
        +0x14 u32 size1  (byte length of cell list 1, multiple of 6)
        +0x18 u32 size2  (byte length of cell list 2, multiple of 6)
        +0x1C u32 size3  (byte length of cell list 3, multiple of 6)
        +0x20 cell lists 0..3 back-to-back, each cell 6 B:
              (u16 cel, s16 x, s16 y)
"""
import os
import struct
import sys

MAP_STRUCT = struct.Struct("<II4I")
MAP_SIZE = MAP_STRUCT.size  # 24 bytes

MA_LAYER_SLOTS = 100
MA_TABLE_SIZE = MA_LAYER_SLOTS * 4  # 400 bytes
MA_BLOCK_HDR = struct.Struct("<8I")
MA_BLOCK_HDR_SIZE = MA_BLOCK_HDR.size  # 32 bytes
MA_SIGNATURE = 0x2F2ED81B
CELL_STRUCT = struct.Struct("<Hhh")
CELL_SIZE = CELL_STRUCT.size  # 6 bytes

MA_EXTS = (".ma0", ".ma1", ".ma2", ".ma3")


def parse_map(data: bytes) -> dict:
    """Parse a 24-byte <char>.map index file."""
    if len(data) < MAP_SIZE:
        raise ValueError(f".map file too short: {len(data)} bytes (expected {MAP_SIZE})")
    unk_00, unk_04, s0, s1, s2, s3 = MAP_STRUCT.unpack_from(data, 0)
    return {
        "size": len(data),
        "unk_00": unk_00,
        "unk_04": unk_04,
        "seeds": [s0, s1, s2, s3],
        "leftover": len(data) - MAP_SIZE,
    }


def parse_ma(data: bytes) -> dict:
    """Parse a <char>.ma0-.ma3 explored automap file (empty 0 B or offset-table format)."""
    if len(data) == 0:
        return {
            "size": 0,
            "empty": True,
            "offsets": [],
            "layers": [],
            "leftover": 0,
            "overlaps": 0,
        }
    if len(data) < MA_TABLE_SIZE:
        raise ValueError(f".ma file too short: {len(data)} bytes (expected 0 or >= {MA_TABLE_SIZE})")

    offsets = list(struct.unpack_from(f"<{MA_LAYER_SLOTS}I", data, 0))
    intervals = [(0, MA_TABLE_SIZE)]
    layers = []

    for slot, off in enumerate(offsets):
        if off == 0:
            continue
        if off < MA_TABLE_SIZE or off + MA_BLOCK_HDR_SIZE > len(data):
            raise ValueError(f"slot {slot}: layer offset 0x{off:X} out of bounds (size {len(data)})")
        unk_00, layer_id, unk_08, sig, s0, s1, s2, s3 = MA_BLOCK_HDR.unpack_from(data, off)
        sizes = (s0, s1, s2, s3)
        for li, sz in enumerate(sizes):
            if sz % CELL_SIZE != 0:
                raise ValueError(f"slot {slot} list {li}: size {sz} not a multiple of {CELL_SIZE}")
        total_len = MA_BLOCK_HDR_SIZE + sum(sizes)
        end = off + total_len
        if end > len(data):
            raise ValueError(f"slot {slot}: block 0x{off:X}..0x{end:X} exceeds file size {len(data)}")

        pos = off + MA_BLOCK_HDR_SIZE
        lists = []
        sorted_yx = []
        for sz in sizes:
            count = sz // CELL_SIZE
            cells = [CELL_STRUCT.unpack_from(data, pos + j * CELL_SIZE) for j in range(count)]
            is_sorted = all(
                (cells[k][2], cells[k][1]) <= (cells[k + 1][2], cells[k + 1][1])
                for k in range(count - 1)
            )
            lists.append(cells)
            sorted_yx.append(is_sorted)
            pos += sz

        intervals.append((off, end))
        layers.append({
            "slot": slot,
            "offset": off,
            "end": end,
            "unk_00": unk_00,
            "layer_id": layer_id,
            "unk_08": unk_08,
            "signature": sig,
            "sizes": sizes,
            "lists": lists,
            "sorted_yx": sorted_yx,
        })

    # Compute exact covered bytes and detect any overlapping intervals
    intervals.sort()
    overlaps = 0
    covered = 0
    cur_start, cur_end = intervals[0]
    for start, end in intervals[1:]:
        if start < cur_end:
            overlaps += 1
            cur_end = max(cur_end, end)
        else:
            covered += cur_end - cur_start
            cur_start, cur_end = start, end
    covered += cur_end - cur_start
    leftover = len(data) - covered

    return {
        "size": len(data),
        "empty": False,
        "offsets": offsets,
        "layers": layers,
        "leftover": leftover,
        "overlaps": overlaps,
    }


def cmd_inspect(path: str) -> int:
    with open(path, "rb") as f:
        data = f.read()
    ext = os.path.splitext(path)[1].lower()
    if ext == ".map":
        m = parse_map(data)
        seeds_str = ", ".join(f"0x{s:08X} ({s})" for s in m["seeds"])
        print(f"file: {path} ({m['size']} B, .map)")
        print(f"  unk_00={m['unk_00']} unk_04={m['unk_04']} leftover={m['leftover']}")
        print(f"  seeds=[{seeds_str}]")
        return 0
    if ext in MA_EXTS:
        ma = parse_ma(data)
        print(
            f"file: {path} ({ma['size']} B, empty={ma['empty']}, "
            f"layers={len(ma['layers'])}, leftover={ma['leftover']}, overlaps={ma['overlaps']})"
        )
        for lay in ma["layers"]:
            counts = tuple(len(lst) for lst in lay["lists"])
            print(
                f"  slot={lay['slot']:2d} @ 0x{lay['offset']:04X}..0x{lay['end']:04X} "
                f"layer_id={lay['layer_id']} sig=0x{lay['signature']:08X} "
                f"unk=({lay['unk_00']},{lay['unk_08']}) counts={counts} sorted_yx={lay['sorted_yx']}"
            )
            for li, cells in enumerate(lay["lists"]):
                if not cells:
                    continue
                cels = [c[0] for c in cells]
                xs = [c[1] for c in cells]
                ys = [c[2] for c in cells]
                print(
                    f"    list{li}: n={len(cells)} cel={min(cels)}..{max(cels)} "
                    f"(distinct={len(set(cels))}) x={min(xs)}..{max(xs)} y={min(ys)}..{max(ys)}"
                )
        return 0
    print(f"Unsupported extension: {ext}", file=sys.stderr)
    return 2


def _collect_paths(inputs: list[str]) -> tuple[list[str], list[str]]:
    map_files = []
    ma_files = []
    for p in inputs:
        if os.path.isdir(p):
            for fn in sorted(os.listdir(p)):
                full = os.path.join(p, fn)
                if not os.path.isfile(full):
                    continue
                ext = os.path.splitext(fn)[1].lower()
                if ext == ".map":
                    map_files.append(full)
                elif ext in MA_EXTS:
                    ma_files.append(full)
        elif os.path.isfile(p):
            ext = os.path.splitext(p)[1].lower()
            if ext == ".map":
                map_files.append(p)
            elif ext in MA_EXTS:
                ma_files.append(p)
    return sorted(set(map_files)), sorted(set(ma_files))


def cmd_survey(inputs: list[str]) -> int:
    map_files, ma_files = _collect_paths(inputs)
    errors = 0
    leftover_total = 0
    empty_ma = 0
    total_layers = 0
    list_cells = [0, 0, 0, 0]
    unsorted_lists = 0
    bad_signatures = 0
    bad_layer_ids = 0
    overlaps_total = 0

    for path in map_files:
        try:
            with open(path, "rb") as f:
                m = parse_map(f.read())
            leftover_total += m["leftover"]
            if m["leftover"]:
                errors += 1
            print(
                f"{path}: {m['size']} B (.map) unk_00={m['unk_00']} unk_04={m['unk_04']} "
                f"seeds={[hex(s) for s in m['seeds']]} leftover={m['leftover']}"
            )
        except Exception as exc:
            print(f"ERROR {path}: {exc}", file=sys.stderr)
            errors += 1

    for path in ma_files:
        try:
            with open(path, "rb") as f:
                ma = parse_ma(f.read())
            if ma["empty"]:
                empty_ma += 1
                print(f"{path}: 0 B (empty)")
                continue
            leftover_total += ma["leftover"]
            overlaps_total += ma["overlaps"]
            if ma["leftover"] or ma["overlaps"]:
                errors += 1
            total_layers += len(ma["layers"])
            for lay in ma["layers"]:
                if lay["signature"] != MA_SIGNATURE:
                    bad_signatures += 1
                    errors += 1
                if lay["layer_id"] != lay["slot"]:
                    bad_layer_ids += 1
                    errors += 1
                for li in range(4):
                    list_cells[li] += len(lay["lists"][li])
                    if not lay["sorted_yx"][li]:
                        unsorted_lists += 1
            print(
                f"{path}: {ma['size']} B layers={len(ma['layers'])} "
                f"slots={[l['slot'] for l in ma['layers']]} leftover={ma['leftover']}"
            )
        except Exception as exc:
            print(f"ERROR {path}: {exc}", file=sys.stderr)
            errors += 1

    total_cells = sum(list_cells)
    print(
        f"SURVEY automap_ma map_files={len(map_files)} ma_files={len(ma_files)} "
        f"empty_ma={empty_ma} layers={total_layers} cells={total_cells} "
        f"list0_cells={list_cells[0]} list1_cells={list_cells[1]} "
        f"list2_cells={list_cells[2]} list3_cells={list_cells[3]} "
        f"unsorted_lists={unsorted_lists} bad_signatures={bad_signatures} "
        f"bad_layer_ids={bad_layer_ids} overlaps={overlaps_total} "
        f"leftover_bytes={leftover_total} errors={errors}"
    )
    return 1 if errors else 0


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[1] not in ("inspect", "survey"):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    if argv[1] == "inspect":
        return cmd_inspect(argv[2])
    return cmd_survey(argv[2:])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
