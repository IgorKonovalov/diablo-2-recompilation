#!/usr/bin/env python3
"""Survey of client UI, tooltip, automap and inventory Excel tables (Plan 0080 Phase 1).

Usage:
  python3 -I tools/ui_tables_survey.py <excel-dir>

Surveys ItemStatCost.txt, SkillDesc.txt, AutoMap.txt and Inventory.txt and ends
with a deterministic `SURVEY ui_tables ... errors=0` line for tools/gate.py.
"""
import collections
import csv
import os
import sys


def _find_txt(excel_dir: str, name: str) -> str:
    low = name.lower()
    for fn in sorted(os.listdir(excel_dir)):
        if fn.lower() == low:
            return os.path.join(excel_dir, fn)
    raise FileNotFoundError(f"{name} not found in {excel_dir}")


def survey_itemstatcost(excel_dir: str) -> dict:
    path = _find_txt(excel_dir, "itemstatcost.txt")
    with open(path, newline="", encoding="latin-1") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))

    descfunc = collections.Counter()
    descval = collections.Counter()
    descprio = []
    descstr2 = 0
    dgrp = collections.defaultdict(list)
    for r in rows:
        df_s = r["descfunc"].strip()
        dv_s = r["descval"].strip()
        dp_s = r["descpriority"].strip()
        dg_s = r["dgrp"].strip()
        df = int(df_s) if df_s else 0
        dv = int(dv_s) if dv_s else 0
        descfunc[df] += 1
        descval[dv] += 1
        if dp_s:
            descprio.append(int(dp_s))
        if r["descstr2"].strip():
            descstr2 += 1
        if dg_s and int(dg_s) != 0:
            dgrp[int(dg_s)].append((int(r["ID"]), r["Stat"], r["dgrpfunc"].strip(), r["dgrpval"].strip()))

    nz_df = {k: v for k, v in sorted(descfunc.items()) if k != 0}
    print(f"ItemStatCost: rows={len(rows)} descfunc_rows={sum(nz_df.values())} distinct={len(nz_df)}")
    print("  descfunc:", " ".join(f"{k}:{v}" for k, v in nz_df.items()))
    print(
        f"  descval: 0={descval[0]} 1={descval[1]} 2={descval[2]} | "
        f"descpriority: n={len(descprio)} range={min(descprio)}..{max(descprio)} distinct={len(set(descprio))} | "
        f"descstr2={descstr2}"
    )
    for g, items in sorted(dgrp.items()):
        print(f"  dgrp={g} ({len(items)} rows): {[x[1] for x in items]} func={items[0][2]} val={items[0][3] or '0'}")

    return {
        "isc_rows": len(rows),
        "isc_descfunc_rows": sum(nz_df.values()),
        "isc_descfunc_distinct": len(nz_df),
        "isc_descval_0": descval[0],
        "isc_descval_1": descval[1],
        "isc_descval_2": descval[2],
        "isc_descprio_rows": len(descprio),
        "isc_descprio_min": min(descprio),
        "isc_descprio_max": max(descprio),
        "isc_descstr2_rows": descstr2,
        "isc_dgrp_groups": len(dgrp),
        "isc_dgrp_rows": sum(len(v) for v in dgrp.values()),
    }


def survey_skilldesc(excel_dir: str) -> dict:
    path = _find_txt(excel_dir, "skilldesc.txt")
    with open(path, newline="", encoding="latin-1") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))

    dl1 = collections.Counter()
    dl2 = collections.Counter()
    dl3 = collections.Counter()
    all_dl = collections.Counter()
    descdam = 0
    descatt = 0
    pages = set()
    srows = set()
    scols = set()
    icons = []

    for r in rows:
        for i in range(1, 7):
            v = r[f"descline{i}"].strip()
            if v:
                dl1[int(v)] += 1
                all_dl[int(v)] += 1
        for i in range(1, 5):
            v = r[f"dsc2line{i}"].strip()
            if v:
                dl2[int(v)] += 1
                all_dl[int(v)] += 1
        for i in range(1, 8):
            v = r[f"dsc3line{i}"].strip()
            if v:
                dl3[int(v)] += 1
                all_dl[int(v)] += 1
        if r["descdam"].strip():
            descdam += 1
        if r["descatt"].strip():
            descatt += 1
        pages.add(int(r["SkillPage"].strip()))
        srows.add(int(r["SkillRow"].strip()))
        scols.add(int(r["SkillColumn"].strip()))
        icons.append(int(r["IconCel"].strip()))

    print(
        f"SkillDesc: rows={len(rows)} descline={sum(dl1.values())} ({len(dl1)} distinct) "
        f"dsc2={sum(dl2.values())} ({len(dl2)} distinct) dsc3={sum(dl3.values())} ({len(dl3)} distinct) "
        f"all={sum(all_dl.values())} ({len(all_dl)} distinct, {min(all_dl)}..{max(all_dl)})"
    )
    print(
        f"  SkillPage={min(pages)}..{max(pages)} SkillRow={min(srows)}..{max(srows)} "
        f"SkillColumn={min(scols)}..{max(scols)} IconCel={min(icons)}..{max(icons)} "
        f"descdam={descdam} descatt={descatt}"
    )

    return {
        "sd_rows": len(rows),
        "sd_descline_cells": sum(dl1.values()),
        "sd_descline_distinct": len(dl1),
        "sd_dsc2_cells": sum(dl2.values()),
        "sd_dsc2_distinct": len(dl2),
        "sd_dsc3_cells": sum(dl3.values()),
        "sd_dsc3_distinct": len(dl3),
        "sd_all_line_cells": sum(all_dl.values()),
        "sd_all_line_distinct": len(all_dl),
        "sd_descdam_rows": descdam,
        "sd_descatt_rows": descatt,
    }


def survey_automap(excel_dir: str) -> dict:
    path = _find_txt(excel_dir, "automap.txt")
    with open(path, newline="", encoding="latin-1") as f:
        reader = csv.reader(f, delimiter="\t")
        next(reader)
        rows = [r for r in reader if r and r[0] != "Expansion"]

    levels = collections.Counter(r[0] for r in rows)
    tiles = collections.Counter(r[1] for r in rows)
    styles = {int(r[2]) for r in rows}
    start_neg1 = sum(1 for r in rows if int(r[3]) == -1)
    end_neg1 = sum(1 for r in rows if int(r[4]) == -1)

    cel_counts = []
    all_cels = []
    for cc in (6, 8, 10, 12):
        vals = [int(r[cc]) for r in rows if int(r[cc]) != -1]
        cel_counts.append(len(vals))
        all_cels.extend(vals)

    print(
        f"AutoMap: rows={len(rows)} levels={len(levels)} tilenames={len(tiles)} "
        f"styles={len(styles)} ({min(styles)}..{max(styles)}) "
        f"start_neg1={start_neg1} end_neg1={end_neg1} "
        f"cel_nonneg={cel_counts} total={len(all_cels)} distinct={len(set(all_cels))} "
        f"range={min(all_cels)}..{max(all_cels)}"
    )

    return {
        "am_rows": len(rows),
        "am_levels": len(levels),
        "am_tilenames": len(tiles),
        "am_styles": len(styles),
        "am_start_neg1": start_neg1,
        "am_end_neg1": end_neg1,
        "am_cel1": cel_counts[0],
        "am_cel2": cel_counts[1],
        "am_cel3": cel_counts[2],
        "am_cel4": cel_counts[3],
        "am_cel_total": len(all_cels),
        "am_cel_distinct": len(set(all_cels)),
        "am_cel_max": max(all_cels),
    }


def survey_inventory(excel_dir: str) -> dict:
    path = _find_txt(excel_dir, "inventory.txt")
    with open(path, newline="", encoding="latin-1") as f:
        rows = [r for r in csv.DictReader(f, delimiter="\t") if r["class"] != "Expansion"]

    slots = ["rArm", "torso", "lArm", "head", "neck", "rHand", "lHand", "belt", "feet", "gloves"]
    shift_mismatches = 0
    for i in range(16):
        r0, r1 = rows[i], rows[i + 16]
        for p in ["inv", "grid"] + slots:
            rect0 = tuple(int(r0[p + s]) for s in ("Left", "Right", "Top", "Bottom"))
            rect1 = tuple(int(r1[p + s]) for s in ("Left", "Right", "Top", "Bottom"))
            if rect0[0] == -1:
                if rect1 != (-1, -1, -1, -1):
                    shift_mismatches += 1
            else:
                expected = (rect0[0] + 80, rect0[1] + 80, rect0[2] + 60, rect0[3] + 60)
                if rect1 != expected:
                    shift_mismatches += 1

    cols = [k for k in rows[0].keys() if k != "class"]
    cls0 = [0, 1, 2, 3, 4, 14, 15]
    cls_eq = int(
        all(all(rows[c][k] == rows[0][k] for k in cols) for c in cls0)
        and all(all(rows[c + 16][k] == rows[16][k] for k in cols) for c in cls0)
    )

    print(
        f"Inventory: rows={len(rows)} pairs=16 shift_80_60_mismatches={shift_mismatches} "
        f"class_rows_equal={cls_eq}"
    )

    return {
        "inv_rows": len(rows),
        "inv_pairs": len(rows) // 2,
        "inv_shift_80_60_mismatches": shift_mismatches,
        "inv_class_rows_equal": cls_eq,
    }


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    excel_dir = argv[1]
    errors = 0
    counts = {}
    for fn in (survey_itemstatcost, survey_skilldesc, survey_automap, survey_inventory):
        try:
            counts.update(fn(excel_dir))
        except Exception as exc:
            print(f"ERROR {fn.__name__}: {exc}", file=sys.stderr)
            errors += 1

    if counts.get("inv_shift_80_60_mismatches", 0) != 0:
        errors += 1

    kv = " ".join(f"{k}={v}" for k, v in counts.items())
    print(f"SURVEY ui_tables {kv} errors={errors}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
