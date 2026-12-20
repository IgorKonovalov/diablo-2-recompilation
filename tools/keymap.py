#!/usr/bin/env python3
"""Parser and survey for Diablo II 1.14d .key key-binding files.

Usage:
  python3 -I tools/keymap.py inspect <file.key>
  python3 -I tools/keymap.py survey <merged-root>

Formats (little-endian):
  - MPQ default keymap (default.key, defaultdebug.key):
      6 B header: magic="WS" (2 B), version (u16), file_size (u16)
      followed by N x 10 B records: (u32 action_id, u16 vk, u32 slot)
  - Per-character saved keymap (<char>.key):
      2 B header: version (u16)
      followed by N x 10 B records: (u32 action_id, u16 vk, u32 slot)
"""
import os
import struct
import sys

MAGIC_WS = b"WS"
RECORD_STRUCT = struct.Struct("<IHI")
RECORD_SIZE = RECORD_STRUCT.size  # 10 bytes
UNBOUND_VK = 0xFFFF


def parse_keymap(data: bytes) -> dict:
    """Parse a binary .key buffer (MPQ 'WS' header or saved character header)."""
    if len(data) < 2:
        raise ValueError(f"keymap too short: {len(data)} bytes")

    if data[:2] == MAGIC_WS:
        if len(data) < 6:
            raise ValueError(f"WS keymap header truncated: {len(data)} bytes")
        magic, version, file_size = struct.unpack_from("<2sHH", data, 0)
        kind = "mpq"
        hdr_len = 6
        size_match = (file_size == len(data))
    else:
        magic = None
        (version,) = struct.unpack_from("<H", data, 0)
        file_size = None
        kind = "save"
        hdr_len = 2
        size_match = True

    rem = len(data) - hdr_len
    n_records, leftover = divmod(rem, RECORD_SIZE)
    records = []
    for i in range(n_records):
        action_id, vk, slot = RECORD_STRUCT.unpack_from(data, hdr_len + i * RECORD_SIZE)
        records.append({
            "index": i,
            "action_id": action_id,
            "vk": vk,
            "slot": slot,
        })

    return {
        "kind": kind,
        "magic": magic,
        "version": version,
        "file_size": file_size,
        "actual_size": len(data),
        "size_match": size_match,
        "header_size": hdr_len,
        "record_count": n_records,
        "leftover": leftover,
        "records": records,
    }


def _vk_label(vk: int) -> str:
    if vk == UNBOUND_VK:
        return "UNBOUND"
    if 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        return f"'{chr(vk)}'"
    if 0x60 <= vk <= 0x69:
        return f"NUMPAD{vk - 0x60}"
    if 0x70 <= vk <= 0x7B:
        return f"F{vk - 0x6F}"
    special = {
        0x09: "TAB",
        0x0D: "RETURN",
        0x10: "SHIFT",
        0x11: "CONTROL",
        0x12: "MENU",
        0x1B: "ESCAPE",
        0x20: "SPACE",
        0x2C: "SNAPSHOT",
        0xBA: "OEM_1",
        0xBB: "OEM_PLUS",
        0xBC: "OEM_COMMA",
        0xBD: "OEM_MINUS",
        0xBE: "OEM_PERIOD",
        0xBF: "OEM_2",
        0xC0: "OEM_3",
        0xDB: "OEM_4",
        0xDC: "OEM_5",
        0xDD: "OEM_6",
        0xDE: "OEM_7",
    }
    return special.get(vk, f"0x{vk:04X}")


def cmd_inspect(path: str) -> int:
    with open(path, "rb") as f:
        data = f.read()
    km = parse_keymap(data)
    acts = sorted({r["action_id"] for r in km["records"]})
    slots = sorted({r["slot"] for r in km["records"]})
    unbound = sum(1 for r in km["records"] if r["vk"] == UNBOUND_VK)
    print(f"file: {path} ({km['actual_size']} B, kind={km['kind']})")
    print(
        f"  magic={km['magic']!r} version={km['version']} (0x{km['version']:04X}) "
        f"file_size={km['file_size']} size_match={km['size_match']} "
        f"records={km['record_count']} leftover={km['leftover']}"
    )
    print(
        f"  distinct_actions={len(acts)} range={min(acts)}..{max(acts)} "
        f"slots={slots} unbound={unbound}"
    )
    for r in km["records"]:
        print(
            f"  [{r['index']:3d}] action=0x{r['action_id']:02X} ({r['action_id']:2d}) "
            f"vk=0x{r['vk']:04X} ({_vk_label(r['vk']):10s}) slot={r['slot']}"
        )
    return 0


def cmd_survey(root: str) -> int:
    cmd_dir = os.path.join(root, "data", "local", "cmd")
    key_paths = []
    if os.path.isdir(cmd_dir):
        for dirpath, _, filenames in os.walk(cmd_dir):
            for fn in sorted(filenames):
                if fn.lower().endswith(".key"):
                    key_paths.append(os.path.join(dirpath, fn))
    key_paths.sort()

    errors = 0
    total_records = 0
    mpq_files = 0
    unbound_total = 0
    leftover_total = 0
    size_mismatches = 0
    bad_slots = 0
    by_name = {}

    for path in key_paths:
        rel = os.path.relpath(path, root)
        try:
            with open(path, "rb") as f:
                km = parse_keymap(f.read())
        except Exception as exc:
            print(f"ERROR {rel}: {exc}", file=sys.stderr)
            errors += 1
            continue

        bn = os.path.basename(path).lower()
        by_name[bn] = km
        if km["kind"] == "mpq":
            mpq_files += 1
        if not km["size_match"]:
            size_mismatches += 1
            errors += 1
        leftover_total += km["leftover"]
        if km["leftover"]:
            errors += 1
        total_records += km["record_count"]
        for r in km["records"]:
            if r["vk"] == UNBOUND_VK:
                unbound_total += 1
            if r["slot"] not in (0, 1):
                bad_slots += 1
                errors += 1

        acts = {r["action_id"] for r in km["records"]}
        print(
            f"{rel}: {km['actual_size']} B kind={km['kind']} ver={km['version']} "
            f"records={km['record_count']} actions={len(acts)} leftover={km['leftover']}"
        )

    def_km = by_name.get("default.key")
    dbg_km = by_name.get("defaultdebug.key")
    default_records = def_km["record_count"] if def_km else 0
    debug_records = dbg_km["record_count"] if dbg_km else 0
    default_actions = len({r["action_id"] for r in def_km["records"]}) if def_km else 0
    debug_actions = len({r["action_id"] for r in dbg_km["records"]}) if dbg_km else 0
    prefix_eq = 0
    if def_km and dbg_km:
        def_tuples = [(r["action_id"], r["vk"], r["slot"]) for r in def_km["records"]]
        dbg_tuples = [(r["action_id"], r["vk"], r["slot"]) for r in dbg_km["records"]]
        prefix_eq = int(dbg_tuples[:len(def_tuples)] == def_tuples)

    print(
        f"SURVEY keymap files={len(key_paths)} mpq_files={mpq_files} "
        f"records={total_records} default_records={default_records} "
        f"debug_records={debug_records} default_actions={default_actions} "
        f"debug_actions={debug_actions} debug_prefix_eq_default={prefix_eq} "
        f"unbound={unbound_total} leftover_bytes={leftover_total} "
        f"size_mismatches={size_mismatches} bad_slots={bad_slots} errors={errors}"
    )
    return 1 if errors else 0


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[1] not in ("inspect", "survey"):
        print(__doc__.strip(), file=sys.stderr)
        return 2
    if argv[1] == "inspect":
        return cmd_inspect(argv[2])
    return cmd_survey(argv[2])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
