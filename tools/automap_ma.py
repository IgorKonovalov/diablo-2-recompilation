#!/usr/bin/env python3
"""Parser and survey for Diablo II 1.14d saved automap files (.map and .ma0-.ma3).

Usage:
  python3 -I tools/automap_ma.py inspect <file.map|file.ma0..3>
  python3 -I tools/automap_ma.py survey <path> [<path> ...]
  python3 -I tools/automap_ma.py check <file.map> <file.ma0..3> <session.log> [<prev.ma0..3>]

Formats (little-endian, settled in docs/findings/client/0010-automap.md):
  - <char>.map (24 B):
      +0x00 u32 version (== 12)
      +0x04 u32 nextSlot (0..3)
      +0x08 u32[4] seeds (four u32 map seeds corresponding to .ma0-.ma3)
  - <char>.ma0 .. <char>.ma3 (0 B when empty, or >= 400 B):
      +0x000 u32[100] layer_offsets (one per Levels.txt Layer 0..99; 0 = absent)
      For each non-zero offset, a linked chain of incremental layer blocks:
        +0x00 u32 next_block_offset (0 = tail, else file offset of next block for this layer)
        +0x04 u32 layer_id (equals offset-table slot index)
        +0x08 u32 extra_dc6_id (0=MaxiMap, 1=Act2Map, 2=Act4Map, 3=ExTnMap)
        +0x0C u32 act_misc_seed (g_pAutomapSeeds[1]; list2 reloaded iff matching)
        +0x10 u32 size0  (byte length of cell list 0 Floors, multiple of 6)
        +0x14 u32 size1  (byte length of cell list 1 Walls, multiple of 6)
        +0x18 u32 size2  (byte length of cell list 2 Objects/NPCs, multiple of 6)
        +0x1C u32 size3  (byte length of cell list 3 Town extras, multiple of 6)
        +0x20 cell lists 0..3 back-to-back, each cell 6 B:
              (u16 cel, s16 x, s16 y)
"""
import json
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

    for slot, head_off in enumerate(offsets):
        off = head_off
        seen_offs = set()
        chain_idx = 0
        while off != 0:
            if off in seen_offs:
                raise ValueError(f"slot {slot}: cycle in block chain at 0x{off:X}")
            seen_offs.add(off)
            if off < MA_TABLE_SIZE or off + MA_BLOCK_HDR_SIZE > len(data):
                raise ValueError(f"slot {slot}: layer offset 0x{off:X} out of bounds (size {len(data)})")
            next_off, layer_id, extra_dc6, act_misc_seed, s0, s1, s2, s3 = MA_BLOCK_HDR.unpack_from(data, off)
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
                "chain_idx": chain_idx,
                "offset": off,
                "end": end,
                "unk_00": next_off,
                "next_block_offset": next_off,
                "layer_id": layer_id,
                "unk_08": extra_dc6,
                "extra_dc6_id": extra_dc6,
                "signature": act_misc_seed,
                "act_misc_seed": act_misc_seed,
                "sizes": sizes,
                "lists": lists,
                "sorted_yx": sorted_yx,
            })
            off = next_off
            chain_idx += 1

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


G_AUTOMAP_CEL_PAIRS_VA = 0x00711258
G_AUTOMAP_CEL_PAIR_COUNT = 49


def load_cel_groups(game_exe_path: str) -> list[int]:
    """Load the 49-pair cel-group table from Game.exe @ 0x00711258 into the 2048-entry table."""
    cel_grp = [-1] * 2048
    with open(game_exe_path, "rb") as f:
        f.seek(G_AUTOMAP_CEL_PAIRS_VA - 0x400000)
        raw = f.read(G_AUTOMAP_CEL_PAIR_COUNT * 8)
    for i in range(G_AUTOMAP_CEL_PAIR_COUNT):
        cel, grp = struct.unpack_from("<ii", raw, i * 8)
        if 0 <= cel < 2048:
            cel_grp[cel] = grp
    return cel_grp


def simulate_automap_avl(
    events: list[tuple[int, int, int]],
    cel_grp: list[int],
    preloaded: list[tuple[int, int, int]] = (),
    mut: str | None = None,
) -> tuple[list[tuple[int, int, int]], int]:
    """Simulate AUTOMAP_InsertCell (0x00457B00) + AUTOMAP_SerializeUnsaved (0x00458470) in-order output.

    Preloaded cells have fSaved=1 (occupy the AVL tree for dedup, not re-serialized).
    Returns (newly_serialized_cells_in_order, dropped_dup_count).
    """
    tree: dict[tuple[int, int], list[tuple[int, int]]] = {}  # (y, x) -> [(cel, fSaved)]
    for cel, x, y in preloaded:
        tree.setdefault((y, x), []).append((cel, 1))

    dropped = 0
    for cel, x, y in events:
        bucket = tree.setdefault((y, x), [])
        ga = cel_grp[cel] if (0 <= cel < len(cel_grp) and mut != "am_no_cel_group") else -1
        dup = False
        for kc, _ in bucket:
            if mut == "am_keep_all_dups":
                continue
            gb = cel_grp[kc] if (0 <= kc < len(cel_grp) and mut != "am_no_cel_group") else -1
            if ga == -1 or gb == -1 or ga == gb or cel == kc:
                dup = True
                break
        if dup:
            dropped += 1
        else:
            bucket.append((cel, 0))

    out: list[tuple[int, int, int]] = []
    for (y, x) in sorted(tree.keys()):
        for cel, saved in sorted(tree[(y, x)], key=lambda p: p[0]):
            if saved == 0:
                out.append((cel, x, y))
    return out, dropped


def load_level_layers(levels_txt_path: str) -> dict[int, int]:
    """Load Levels.txt Id -> Layer mapping."""
    import csv
    out: dict[int, int] = {}
    if not os.path.isfile(levels_txt_path):
        return out
    with open(levels_txt_path, newline="", encoding="latin1") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            try:
                out[int(row["Id"])] = int(row["Layer"])
            except (KeyError, ValueError):
                pass
    return out


def check_against_log(
    map_path: str,
    ma_path: str,
    log_path: str,
    prev_ma_path: str | None = None,
    game_exe_path: str | None = None,
    mut: str | None = None,
) -> dict:
    """Cross-check a post-exit .map + .ma* pair bit-for-bit against AMTILE/AMUNIT/AMOPEN lines in a gdb log."""
    here = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(here)
    if game_exe_path is None:
        game_exe_path = os.path.join(repo_root, "workspace", "install", "app", "game.exe")
    cel_grp = load_cel_groups(game_exe_path)
    lvl_layers = load_level_layers(os.path.join(repo_root, "workspace", "merged", "data", "global", "excel", "levels.txt"))

    with open(map_path, "rb") as f:
        m = parse_map(f.read())
    with open(ma_path, "rb") as f:
        ma = parse_ma(f.read())

    # Collect logged cells per (layer_id, list_idx) and seeds
    logged: dict[tuple[int, int], list[tuple[int, int, int]]] = {}
    logged_seeds: list[tuple[int, int]] = []
    with open(log_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("AMOPEN ") or line.startswith("AMSAVE ") or line.startswith("AMSHUT "):
                rec = json.loads(line.split(" ", 1)[1])
                s = rec.get("seeds")
                if s and s[0]:
                    logged_seeds.append((s[0], s[1]))
            elif line.startswith("AMTILE ") or line.startswith("AMUNIT "):
                rec = json.loads(line.split(" ", 1)[1])
                lid = rec.get("lid")
                layer = lvl_layers[lid] if (lid in lvl_layers) else rec["layer"]
                key = (layer, rec["list"])
                logged.setdefault(key, []).append((rec["cel"], rec["x"], rec["y"]))

    act_misc_seed = logged_seeds[-1][1] if logged_seeds else None

    prev_blocks: dict[int, int] = {}
    preloaded_cells: dict[tuple[int, int], list[tuple[int, int, int]]] = {}
    if prev_ma_path:
        with open(prev_ma_path, "rb") as f:
            pma = parse_ma(f.read())
        for lay in pma["layers"]:
            slot = lay["slot"]
            prev_blocks[slot] = prev_blocks.get(slot, 0) + 1
            for li in range(4):
                # AUTOMAP_LoadLayerFile loads list2 iff header.act_misc_seed == current act_misc_seed
                if li == 2 and act_misc_seed is not None and lay["act_misc_seed"] != act_misc_seed:
                    continue
                if lay["lists"][li]:
                    preloaded_cells.setdefault((slot, li), []).extend(lay["lists"][li])

    mismatches = []
    checked = 0

    # Check .map header
    checked += 1
    if m["unk_00"] != 12 or m["leftover"] != 0:
        mismatches.append(f".map bad header version={m['unk_00']} leftover={m['leftover']}")
    if logged_seeds:
        map_seed = logged_seeds[-1][0]
        checked += 1
        if map_seed not in m["seeds"]:
            mismatches.append(f".map seeds {m['seeds']} missing logged map_seed {map_seed}")

    # Check .ma* structure
    checked += 1
    if ma["leftover"] != 0 or ma["overlaps"] != 0:
        mismatches.append(f".ma leftover={ma['leftover']} overlaps={ma['overlaps']}")

    # Aggregate newly written blocks per (layer_id, list_idx)
    file_new: dict[tuple[int, int], list[tuple[int, int, int]]] = {}
    chained_blocks = 0
    for lay in ma["layers"]:
        slot = lay["slot"]
        checked += 1
        if lay["layer_id"] != slot:
            mismatches.append(f"slot {slot}: layer_id={lay['layer_id']}")
        if lay["next_block_offset"] != 0:
            chained_blocks += 1
        is_new = lay["chain_idx"] >= prev_blocks.get(slot, 0)
        if is_new and act_misc_seed is not None:
            checked += 1
            if lay["act_misc_seed"] != act_misc_seed:
                mismatches.append(
                    f"slot {slot} blk {lay['chain_idx']}: act_misc_seed=0x{lay['act_misc_seed']:08X} != 0x{act_misc_seed:08X}"
                )
        for li in range(4):
            checked += 1
            if not lay["sorted_yx"][li]:
                mismatches.append(f"slot {slot} blk {lay['chain_idx']} list{li}: not sorted by (y, x)")
            if is_new and lay["lists"][li]:
                file_new.setdefault((slot, li), []).extend(lay["lists"][li])

    # Exact bit-for-bit in-order AVL comparison for lists 0, 1, 2
    total_cells = 0
    total_dups = 0
    all_keys = sorted(set(file_new.keys()) | set(logged.keys()))
    for key in all_keys:
        slot, li = key
        if li == 3:
            continue
        fcells = file_new.get(key, [])
        sim_cells, dups = simulate_automap_avl(
            logged.get(key, []), cel_grp, preloaded_cells.get(key, ()), mut=mut
        )
        total_cells += len(fcells)
        total_dups += dups
        checked += max(len(fcells), len(sim_cells), 1)
        if fcells != sim_cells:
            fset, sset = set(fcells), set(sim_cells)
            mismatches.append(
                f"layer {slot} list{li}: file={len(fcells)} sim={len(sim_cells)} "
                f"only_file={len(fset - sset)} only_sim={len(sset - fset)}"
            )

    return {
        "map_path": map_path,
        "ma_path": ma_path,
        "log_path": log_path,
        "blocks": len(ma["layers"]),
        "chained_blocks": chained_blocks,
        "total_new_cells": total_cells,
        "dups_dropped": total_dups,
        "checked": checked,
        "mismatches": mismatches,
    }


def cmd_check(argv: list[str]) -> int:
    if len(argv) not in (5, 6):
        print("usage: automap_ma.py check <file.map> <file.ma0..3> <session.log> [<prev.ma0..3>]", file=sys.stderr)
        return 2
    prev = argv[5] if len(argv) == 6 else None
    res = check_against_log(argv[2], argv[3], argv[4], prev)
    print(
        f"CHECK automap_ma blocks={res['blocks']} chained={res['chained_blocks']} "
        f"new_cells={res['total_new_cells']} dups_dropped={res['dups_dropped']} "
        f"checked={res['checked']} mismatches={len(res['mismatches'])}"
    )
    for m in res["mismatches"]:
        print(f"  MISMATCH: {m}")
    return 1 if res["mismatches"] else 0


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[1] not in ("inspect", "survey", "check"):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    if argv[1] == "inspect":
        return cmd_inspect(argv[2])
    if argv[1] == "check":
        return cmd_check(argv)
    return cmd_survey(argv[2:])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
