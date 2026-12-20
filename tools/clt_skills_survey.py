"""Survey of client skill/missile functions and client visual Excel tables (plan 0078 Phase 1).

Usage:
  python3 -I tools/clt_skills_survey.py <excel-dir> [--detail]

Reads skills.txt, missiles.txt, overlay.txt, composit.txt, compcode.txt and monstats2.txt from
<excel-dir> (e.g. workspace/merged/data/global/excel), skipping Expansion marker rows in tables
that carry one (overlay.txt, monstats2.txt).

Enumerates:
  - Skills.txt: every distinct non-zero cltstfunc, cltdofunc, cltprgfunc1..3, plus ItemCltEffect,
    cltcalc1..3, cltmissile / cltmissilea..d and client overlay columns.
  - Missiles.txt: every distinct non-zero pCltDoFunc, pCltHitFunc, plus CltSubMissile1..3,
    CltHitSubMissile1..4, CltCalc1, CHitCalc1, CltParam1..5, cHitPar1..3, ProgOverlay.
  - Overlay.txt (293 rows): PreDraw, 1ofN, Dir, Trans, LoopWaitTime, InitRadius, Radius, LocalBlood.
  - Composit.txt (16 rows) and compcode.txt (115 rows): row counts, distinct codes, token resolution.
  - MonStats2.txt (609 rows): HDv..S8v, HD..S8, BaseW, mDT..mRN, InfernoLen, restore, corpseSel,
    Shadow, noUniqueShift, compositeDeath, localBlood, Bleed, Light, Utrans / Utrans(N) / Utrans(H).

Ends with `SURVEY clt_skills key=value ...` for tools/gate.py --full=clt_skills. Stdlib only. Read-only.
"""
import collections
import os
import sys


def read_tsv(path, skip_expansion=False):
    with open(path, encoding="latin-1") as f:
        lines = [ln for ln in f.read().splitlines() if ln.strip()]
    head = lines[0].split("\t")
    rows = []
    for ln in lines[1:]:
        parts = ln.split("\t")
        if len(parts) < len(head):
            parts.extend([""] * (len(head) - len(parts)))
        if skip_expansion and parts[0] == "Expansion":
            continue
        rows.append(dict(zip(head, parts)))
    return head, rows


def parse_int(val):
    s = val.strip()
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        return None


def group_func_ids(rows, col, name_col):
    """Map non-zero integer function ID -> list of row names."""
    by_id = collections.defaultdict(list)
    for r in rows:
        v = parse_int(r.get(col, ""))
        if v is not None and v != 0:
            by_id[v].append(r[name_col])
    return dict(sorted(by_id.items()))


def count_nonempty(rows, cols):
    return {c: sum(1 for r in rows if r.get(c, "").strip() != "") for c in cols}


def count_nonzero_int(rows, cols):
    out = {}
    for c in cols:
        n = 0
        for r in rows:
            v = parse_int(r.get(c, ""))
            if v is not None and v != 0:
                n += 1
        out[c] = n
    return out


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 2
    excel_dir = argv[0]
    detail = "--detail" in argv[1:]

    _, sk_rows = read_tsv(os.path.join(excel_dir, "skills.txt"))
    _, ms_rows = read_tsv(os.path.join(excel_dir, "missiles.txt"))
    _, ov_rows = read_tsv(os.path.join(excel_dir, "overlay.txt"), skip_expansion=True)
    _, cm_rows = read_tsv(os.path.join(excel_dir, "composit.txt"))
    _, cc_rows = read_tsv(os.path.join(excel_dir, "compcode.txt"))
    _, m2_rows = read_tsv(os.path.join(excel_dir, "monstats2.txt"), skip_expansion=True)

    # --- Skills.txt ---
    sk_st = group_func_ids(sk_rows, "cltstfunc", "skill")
    sk_do = group_func_ids(sk_rows, "cltdofunc", "skill")
    sk_prg1 = group_func_ids(sk_rows, "cltprgfunc1", "skill")
    sk_prg2 = group_func_ids(sk_rows, "cltprgfunc2", "skill")
    sk_prg3 = group_func_ids(sk_rows, "cltprgfunc3", "skill")
    sk_prg_all = collections.defaultdict(list)
    for col_name, mp in (("1", sk_prg1), ("2", sk_prg2), ("3", sk_prg3)):
        for fid, names in mp.items():
            sk_prg_all[fid].extend("%s(p%s)" % (n, col_name) for n in names)
    sk_prg_all = dict(sorted(sk_prg_all.items()))
    sk_do_union = sorted(set(sk_do) | set(sk_prg_all))
    sk_item_clt = group_func_ids(sk_rows, "ItemCltEffect", "skill")
    sk_clt_calcs = count_nonempty(sk_rows, ("cltcalc1", "cltcalc2", "cltcalc3"))
    sk_clt_missiles = count_nonempty(sk_rows, ("cltmissile", "cltmissilea", "cltmissileb", "cltmissilec", "cltmissiled"))
    sk_overlays = count_nonempty(sk_rows, ("castoverlay", "cltoverlaya", "cltoverlayb", "tgtoverlay", "prgoverlay",
                                           "srvoverlay", "sumoverlay", "ItemCastOverlay"))

    # --- Missiles.txt ---
    ms_do = group_func_ids(ms_rows, "pCltDoFunc", "Missile")
    ms_hit = group_func_ids(ms_rows, "pCltHitFunc", "Missile")
    ms_sub = count_nonempty(ms_rows, ("CltSubMissile1", "CltSubMissile2", "CltSubMissile3"))
    ms_hsub = count_nonempty(ms_rows, ("CltHitSubMissile1", "CltHitSubMissile2", "CltHitSubMissile3", "CltHitSubMissile4"))
    ms_calcs = count_nonempty(ms_rows, ("CltCalc1", "CHitCalc1"))
    ms_params = count_nonempty(ms_rows, ("CltParam1", "CltParam2", "CltParam3", "CltParam4", "CltParam5",
                                         "cHitPar1", "cHitPar2", "cHitPar3"))
    ms_prog_ov = sum(1 for r in ms_rows if r.get("ProgOverlay", "").strip() != "")
    ms_clt_town = sum(1 for r in ms_rows if parse_int(r.get("CltSrcTown", "")) not in (None, 0))

    # Resolve missile links against missiles.txt names
    ms_names = {r["Missile"].strip().lower() for r in ms_rows if r["Missile"].strip()}
    ms_clt_link_cols = ("CltSubMissile1", "CltSubMissile2", "CltSubMissile3",
                        "CltHitSubMissile1", "CltHitSubMissile2", "CltHitSubMissile3", "CltHitSubMissile4")
    ms_clt_links_total = 0
    ms_clt_links_unresolved = 0
    for r in ms_rows:
        for c in ms_clt_link_cols:
            v = r.get(c, "").strip()
            if v:
                ms_clt_links_total += 1
                if v.lower() not in ms_names:
                    ms_clt_links_unresolved += 1

    # --- Overlay.txt ---
    ov_nz = count_nonzero_int(ov_rows, ("PreDraw", "Dir", "Open", "Beta", "Trans", "LoopWaitTime",
                                        "InitRadius", "Radius", "LocalBlood"))
    ov_1ofn_gt1 = sum(1 for r in ov_rows if (parse_int(r.get("1ofN", "")) or 0) > 1)
    ov_trans_vals = sorted({parse_int(r.get("Trans", "")) for r in ov_rows if parse_int(r.get("Trans", "")) is not None})
    ov_char_set = sum(1 for r in ov_rows if r.get("Character", "").strip() != "")

    # --- Composit.txt & compcode.txt ---
    comp_codes = {r["code"].strip().lower() for r in cc_rows if r["code"].strip()}
    comp_tokens = [r["Token"].strip() for r in cm_rows]

    # --- MonStats2.txt ---
    m2_vcols = ("HDv", "TRv", "LGv", "Rav", "Lav", "RHv", "LHv", "SHv",
                "S1v", "S2v", "S3v", "S4v", "S5v", "S6v", "S7v", "S8v")
    m2_mcols = ("mDT", "mNU", "mWL", "mGH", "mA1", "mA2", "mBL", "mSC",
                "mS1", "mS2", "mS3", "mS4", "mDD", "mKB", "mSQ", "mRN")
    m2_v_rows = sum(1 for r in m2_rows if any(r.get(c, "").strip() not in ("", "0") for c in m2_vcols))
    m2_v_tokens_bad = 0
    m2_v_cells = 0
    for r in m2_rows:
        for c in m2_vcols:
            raw = r.get(c, "").strip().strip('"')
            if not raw:
                continue
            m2_v_cells += 1
            for tok in raw.split(","):
                t = tok.strip().lower()
                if t and t not in comp_codes:
                    m2_v_tokens_bad += 1
    m2_basew = collections.Counter(r.get("BaseW", "").strip() for r in m2_rows if r.get("BaseW", "").strip())
    m2_m_counts = count_nonzero_int(m2_rows, m2_mcols)
    m2_inferno_gt1 = sum(1 for r in m2_rows if (parse_int(r.get("InfernoLen", "")) or 0) > 1)
    m2_flags = count_nonzero_int(m2_rows, ("restore", "corpseSel", "Shadow",
                                           "noUniqueShift", "compositeDeath", "localBlood", "Bleed", "Light"))
    m2_utrans = count_nonzero_int(m2_rows, ("Utrans", "Utrans(N)", "Utrans(H)"))

    if detail:
        print("=== Skills.txt (%d rows) ===" % len(sk_rows))
        print("cltstfunc (%d distinct, %d rows):" % (len(sk_st), sum(len(v) for v in sk_st.values())))
        for fid, names in sk_st.items():
            print("  %3d (%3d): %s" % (fid, len(names), ", ".join(names[:6]) + (" ..." if len(names) > 6 else "")))
        print("cltdofunc (%d distinct, %d rows):" % (len(sk_do), sum(len(v) for v in sk_do.values())))
        for fid, names in sk_do.items():
            print("  %3d (%3d): %s" % (fid, len(names), ", ".join(names[:6]) + (" ..." if len(names) > 6 else "")))
        print("cltprgfunc1..3 (%d distinct, %d refs):" % (len(sk_prg_all), sum(len(v) for v in sk_prg_all.values())))
        for fid, names in sk_prg_all.items():
            print("  %3d (%3d): %s" % (fid, len(names), ", ".join(names[:6]) + (" ..." if len(names) > 6 else "")))
        print("ItemCltEffect (%d distinct, %d rows): %s" % (
            len(sk_item_clt), sum(len(v) for v in sk_item_clt.values()),
            {k: len(v) for k, v in sk_item_clt.items()}))
        print("cltcalc1..3:", sk_clt_calcs)
        print("cltmissile*:", sk_clt_missiles)
        print("overlays:", sk_overlays)

        print("\n=== Missiles.txt (%d rows) ===" % len(ms_rows))
        print("pCltDoFunc (%d distinct, %d rows):" % (len(ms_do), sum(len(v) for v in ms_do.values())))
        for fid, names in ms_do.items():
            print("  %3d (%3d): %s" % (fid, len(names), ", ".join(names[:6]) + (" ..." if len(names) > 6 else "")))
        print("pCltHitFunc (%d distinct, %d rows):" % (len(ms_hit), sum(len(v) for v in ms_hit.values())))
        for fid, names in ms_hit.items():
            print("  %3d (%3d): %s" % (fid, len(names), ", ".join(names[:6]) + (" ..." if len(names) > 6 else "")))
        print("CltSubMissile1..3:", ms_sub)
        print("CltHitSubMissile1..4:", ms_hsub)
        print("CltCalc1 / CHitCalc1:", ms_calcs, "CltParams:", ms_params, "ProgOverlay:", ms_prog_ov, "CltSrcTown:", ms_clt_town)

        print("\n=== Overlay.txt (%d rows) ===" % len(ov_rows))
        print("nonzero:", ov_nz, "1ofN>1:", ov_1ofn_gt1, "Character set:", ov_char_set, "Trans values:", ov_trans_vals)

        print("\n=== Composit.txt (%d rows) & compcode.txt (%d rows) ===" % (len(cm_rows), len(cc_rows)))
        print("Composit tokens:", comp_tokens)
        print("compcode distinct lower codes:", len(comp_codes))

        print("\n=== MonStats2.txt (%d rows) ===" % len(m2_rows))
        print("HDv..S8v rows with any variant:", m2_v_rows, "cells:", m2_v_cells, "unresolved tokens:", m2_v_tokens_bad)
        print("BaseW counts:", dict(sorted(m2_basew.items())))
        print("mDT..mRN counts:", m2_m_counts)
        print("flags:", m2_flags)
        print("Utrans:", m2_utrans)

    print(
        "SURVEY clt_skills "
        "sk_rows=%d sk_cltst=%d sk_cltst_rows=%d sk_cltdo=%d sk_cltdo_rows=%d "
        "sk_cltprg=%d sk_cltprg_refs=%d sk_do_union=%d sk_itemclt=%d "
        "sk_cltcalc1=%d sk_cltcalc2=%d sk_cltcalc3=%d "
        "ms_rows=%d ms_cltdo=%d ms_cltdo_rows=%d ms_clthit=%d ms_clthit_rows=%d "
        "ms_cltsub=%d ms_clthitsub=%d ms_cltlinks_bad=%d ms_cltcalc1=%d ms_chitcalc1=%d "
        "ov_rows=%d ov_predraw=%d ov_1ofn_gt1=%d ov_dir=%d ov_trans=%d ov_loopwait=%d ov_initrad=%d ov_rad=%d "
        "composit_rows=%d compcode_rows=%d "
        "m2_rows=%d m2_v_rows=%d m2_v_cells=%d m2_v_bad=%d m2_basew_kinds=%d "
        "m2_inferno_gt1=%d m2_restore=%d m2_corpsesel=%d m2_utrans=%d m2_utrans_n=%d m2_utrans_h=%d "
        "errors=%d" % (
            len(sk_rows), len(sk_st), sum(len(v) for v in sk_st.values()),
            len(sk_do), sum(len(v) for v in sk_do.values()),
            len(sk_prg_all), sum(len(v) for v in sk_prg_all.values()),
            len(sk_do_union), len(sk_item_clt),
            sk_clt_calcs["cltcalc1"], sk_clt_calcs["cltcalc2"], sk_clt_calcs["cltcalc3"],
            len(ms_rows), len(ms_do), sum(len(v) for v in ms_do.values()),
            len(ms_hit), sum(len(v) for v in ms_hit.values()),
            sum(ms_sub.values()), sum(ms_hsub.values()), ms_clt_links_unresolved,
            ms_calcs["CltCalc1"], ms_calcs["CHitCalc1"],
            len(ov_rows), ov_nz["PreDraw"], ov_1ofn_gt1, ov_nz["Dir"], ov_nz["Trans"],
            ov_nz["LoopWaitTime"], ov_nz["InitRadius"], ov_nz["Radius"],
            len(cm_rows), len(cc_rows),
            len(m2_rows), m2_v_rows, m2_v_cells, m2_v_tokens_bad, len(m2_basew),
            m2_inferno_gt1, m2_flags["restore"], m2_flags["corpseSel"],
            m2_utrans["Utrans"], m2_utrans["Utrans(N)"], m2_utrans["Utrans(H)"],
            ms_clt_links_unresolved + m2_v_tokens_bad,
        )
    )
    return 1 if (ms_clt_links_unresolved or m2_v_tokens_bad) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
