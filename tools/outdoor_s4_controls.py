"""Plan 0073 Phase 2 (backlog plan-0064-outdoor-unstated-steps): single-branch controls over the kept outdoor logs.

Collects every verified outdoor window from unmodified `tools/drlg.py gen` (572 211 checks on the 11 logs of
run:2026-10-15-drlg-outdoor; 153 567 checks on the 6 logs of run:2026-10-16-sweep-mazes, seed 312 reaching the
BarricadePrisons fallback scan), then replays single-branch counterfactuals on `drlg.Outdoor` to test which branches
the logged windows separate (`tools/drlg.py` itself is not modified).

Usage:
    python3 -I tools/outdoor_s4_controls.py
Evidence: docs/findings/drlg/0008-outdoor.md § Plan 0073 Phase 2: clean-room S4 unstated steps (2026-12-19).
"""
import collections
import copy
import glob
import inspect
import io
import os
import sys
import textwrap
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drlg  # noqa: E402

OD_LOGS = sorted(glob.glob("workspace/logs/outdoor/od-s*.log")) + ["workspace/logs/outdoor/od-k1-3201-hell.log"]
H5E_LOGS = sorted(glob.glob("workspace/logs/sweep-mazes/sweep-mazes-s*.log"))


def collect_windows(logs):
    windows = []
    orig = drlg.GenModel.outdoor_run

    def wrapped(self, path, L):
        diff = self.diff if self.diff is not None else self.diff_hint
        A = copy.deepcopy(self.act_for(drlg.LV[L.id]["act"], diff))
        seed_in = tuple(L.seed)
        orig(self, path, L)
        O = L.od
        windows.append(dict(
            path=os.path.basename(path),
            lid=L.id,
            A=A,
            seed_in=seed_in,
            seed_out=O.seed.fmt(),
            draws=list(O.seed.log),
            defg=[list(r) for r in O.defg],
            g0=[list(r) for r in O.g0],
            cell=[list(r) for r in O.cell],
            items=list(O.items()),
            has_odg=("outdoor/" in path),
        ))

    drlg.GenModel.outdoor_run = wrapped
    try:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = drlg.cmd_gen(logs)
        if rc != 0:
            raise SystemExit(f"baseline drlg.cmd_gen failed:\n{buf.getvalue()[-600:]}")
        gen_line = [ln for ln in buf.getvalue().splitlines() if ln.startswith("gen:")][-1]
        print(f"baseline ({len(logs)} logs, {len(windows)} windows): {gen_line}")
    finally:
        drlg.GenModel.outdoor_run = orig
    return windows


def test_control(label, wins, patch_cls_dict):
    saved = {k: getattr(drlg.Outdoor, k) for k in patch_cls_dict}
    for k, v in patch_cls_dict.items():
        setattr(drlg.Outdoor, k, v)
    diff_seed = diff_draws = diff_grid = diff_items = diff_any = 0
    by_lid = collections.Counter()
    ex = None
    try:
        for w in wins:
            O = drlg.Outdoor(copy.deepcopy(w["A"]), w["lid"], drlg.Seed(*w["seed_in"]))
            O.seed.log = []
            try:
                O.run()
                sout = O.seed.fmt()
                drw = O.seed.log
                its = O.items()
                gr_diff = w["has_odg"] and (O.defg != w["defg"] or O.g0 != w["g0"] or O.cell != w["cell"])
            except drlg.Fatal as exc:
                sout = f"FATAL:{exc}"
                drw = []
                its = []
                gr_diff = True
            s_d = (sout != w["seed_out"])
            d_d = w["has_odg"] and (drw != w["draws"])
            i_d = (its != w["items"])
            if s_d or d_d or gr_diff or i_d:
                diff_any += 1
                diff_seed += s_d
                diff_draws += d_d
                diff_grid += gr_diff
                diff_items += i_d
                by_lid[w["lid"]] += 1
                if ex is None:
                    ex = f"{w['path']} L{w['lid']} draws {len(w['draws'])}->{len(drw)} seed {w['seed_out']}->{sout}"
    finally:
        for k, v in saved.items():
            setattr(drlg.Outdoor, k, v)
    lids = dict(sorted(by_lid.items()))
    print(f"{label:42s}: separated={diff_any:3d}/{len(wins)} "
          f"(seed={diff_seed}, draws={diff_draws}, grid={diff_grid}, items={diff_items}) by_lid={lids}")
    if ex:
        print(f"  first: {ex}")


def make_act5_variant(old_snippet, new_snippet):
    src = textwrap.dedent(inspect.getsource(drlg.Outdoor.act5))
    assert old_snippet in src, f"snippet not found in Outdoor.act5:\n{old_snippet}"
    ns = dict(drlg.__dict__)
    exec(src.replace(old_snippet, new_snippet, 1), ns)
    return ns["act5"]


def main():
    od_win = collect_windows(OD_LOGS)
    h5_win = collect_windows(H5E_LOGS)

    # (i) G4: variant-0 cell with BOTH W&1 and F&2 also tests F&2 instead of else-if
    def fits_both_wf(O, ctx, S, g, GS, px, py):
        for X, Y, W, F in O.bsub_cells(S, g, GS, px, py, 0):
            D = O.defg[Y][X]
            if ctx["act5"]:
                if not O.a5_match(X, Y, D, F, W):
                    return False
            else:
                if W & 1:
                    o = ((W >> 8) & 0xFF) - 1
                    if o != ctx["wild"] and ctx["base"] + o != D:
                        return False
                    if O.cell[Y][X] & 0x400:
                        return False
                if F & 2:
                    if not O.fits(X, Y, 0, 0, 0):
                        return False
        return True

    test_control("(i) G4 both W&1 and F&2 (OD)", od_win, {"bsub_fits": fits_both_wf})

    # (a1) G4: replacement sub-index 63 clears cell instead of no-op
    def stamp_sub63_clears(O, ctx, S, g, GS, px, py, srcx):
        for X, Y, W, F in O.bsub_cells(S, g, GS, px, py, srcx):
            if W & 1:
                o = ((W >> 8) & 0xFF) - 1
                d = O.a5_map((W >> 20) & 0x3F, (W >> 8) & 0xFF) if ctx["act5"] else ctx["base"] + o
                if d != -5 and o != ctx["wild"]:
                    O.place(X, Y, d, 0, 1)
                elif o == ctx["wild"]:
                    O.defg[Y][X] = 0
                    O.cell[Y][X] = 0
            elif F & 2:
                O.defg[Y][X] = 0
                O.cell[Y][X] = 0
            else:
                O.defg[Y][X] = 0
                O.cell[Y][X] = 0x100

    test_control("(a1) G4 sub63 replacement clears (OD)", od_win, {"bsub_stamp": stamp_sub63_clears})

    # (a2) G4: "the others" (!(W&1) and !(F&2)) left untouched instead of covered (0x100)
    def stamp_others_noop(O, ctx, S, g, GS, px, py, srcx):
        for X, Y, W, F in O.bsub_cells(S, g, GS, px, py, srcx):
            if W & 1:
                o = ((W >> 8) & 0xFF) - 1
                d = O.a5_map((W >> 20) & 0x3F, (W >> 8) & 0xFF) if ctx["act5"] else ctx["base"] + o
                if d != -5 and o != ctx["wild"]:
                    O.place(X, Y, d, 0, 1)
            elif F & 2:
                O.defg[Y][X] = 0
                O.cell[Y][X] = 0

    test_control("(a2) G4 others left untouched (OD)", od_win, {"bsub_stamp": stamp_others_noop})

    # (a3) G4: wildcard sub 63 rejects Def 0
    def fits_wild_no_def0(O, ctx, S, g, GS, px, py):
        for X, Y, W, F in O.bsub_cells(S, g, GS, px, py, 0):
            D = O.defg[Y][X]
            if ctx["act5"]:
                if not O.a5_match(X, Y, D, F, W):
                    return False
            elif W & 1:
                o = ((W >> 8) & 0xFF) - 1
                if o == ctx["wild"]:
                    if D == 0:
                        return False
                elif ctx["base"] + o != D:
                    return False
                if O.cell[Y][X] & 0x400:
                    return False
            elif F & 2:
                if not O.fits(X, Y, 0, 0, 0):
                    return False
        return True

    test_control("(a3) G4 wildcard rejects Def 0 (OD)", od_win, {"bsub_fits": fits_wild_no_def0})

    # (a4) G4: wildcard sub 63 skips OutCellNotOpening
    def fits_wild_skips_open(O, ctx, S, g, GS, px, py):
        for X, Y, W, F in O.bsub_cells(S, g, GS, px, py, 0):
            D = O.defg[Y][X]
            if ctx["act5"]:
                if not O.a5_match(X, Y, D, F, W):
                    return False
            elif W & 1:
                o = ((W >> 8) & 0xFF) - 1
                if o == ctx["wild"]:
                    continue
                if ctx["base"] + o != D or (O.cell[Y][X] & 0x400):
                    return False
            elif F & 2:
                if not O.fits(X, Y, 0, 0, 0):
                    return False
        return True

    test_control("(a4) G4 wildcard skips opening test (OD)", od_win, {"bsub_fits": fits_wild_skips_open})

    # (b1) L5: BarricadeSubMatch applies OutCellNotOpening to wildcard -5
    def a5_match_wild_open(O, X, Y, D, F, W):
        m = O.a5_map((W >> 20) & 0x3F, (W >> 8) & 0xFF)
        if m != -5 and m != D:
            return False
        return not (O.cell[Y][X] & 0x400)

    test_control("(b1) L5 opening test on wildcard -5 (OD)", od_win, {"a5_match": a5_match_wild_open})

    # (b2) L5: BarricadeSubMatch skips OutCellNotOpening on non-wildcard cells too
    def a5_match_no_open(O, X, Y, D, F, W):
        m = O.a5_map((W >> 20) & 0x3F, (W >> 8) & 0xFF)
        return m == -5 or m == D

    test_control("(b2) L5 no opening test on non-wild (OD)", od_win, {"a5_match": a5_match_no_open})
    test_control("(b2) L5 no opening test on non-wild (H5E)", h5_win, {"a5_match": a5_match_no_open})

    # (j1) L5: replacement sub 30 (Def 0) covers cell (0x100) instead of no-op OutPresetPlace(Def 0)
    def stamp_sub30_covers(O, ctx, S, g, GS, px, py, srcx):
        for X, Y, W, F in O.bsub_cells(S, g, GS, px, py, srcx):
            if W & 1:
                o = ((W >> 8) & 0xFF) - 1
                d = O.a5_map((W >> 20) & 0x3F, (W >> 8) & 0xFF) if ctx["act5"] else ctx["base"] + o
                if d == 0 and ctx["act5"]:
                    O.defg[Y][X] = 0
                    O.cell[Y][X] = 0x100
                elif d != -5 and o != ctx["wild"]:
                    O.place(X, Y, d, 0, 1)
            elif F & 2:
                O.defg[Y][X] = 0
                O.cell[Y][X] = 0
            else:
                O.defg[Y][X] = 0
                O.cell[Y][X] = 0x100

    test_control("(j1) L5 sub 30 covers 0x100 (OD)", od_win, {"bsub_stamp": stamp_sub30_covers})

    # (j2) L5: replacement sub 31 (-5) covers cell (0x100) instead of no-op
    def stamp_sub31_covers(O, ctx, S, g, GS, px, py, srcx):
        for X, Y, W, F in O.bsub_cells(S, g, GS, px, py, srcx):
            if W & 1:
                o = ((W >> 8) & 0xFF) - 1
                d = O.a5_map((W >> 20) & 0x3F, (W >> 8) & 0xFF) if ctx["act5"] else ctx["base"] + o
                if d == -5 and ctx["act5"]:
                    O.defg[Y][X] = 0
                    O.cell[Y][X] = 0x100
                elif d != -5 and o != ctx["wild"]:
                    O.place(X, Y, d, 0, 1)
            elif F & 2:
                O.defg[Y][X] = 0
                O.cell[Y][X] = 0
            else:
                O.defg[Y][X] = 0
                O.cell[Y][X] = 0x100

    test_control("(j2) L5 sub 31 covers 0x100 (OD)", od_win, {"bsub_stamp": stamp_sub31_covers})

    # (c1) L4: BarricadeGates scans each edge in descending coordinate order instead of ascending
    act5_gates_desc = make_act5_variant(
        """    for x in range(cw):
        if O.cell[0][x] & 0x400: O.place(x, 0, 909, -1); O.hit("A5 gate 909", 1); break
    for x in range(cw):
        if O.cell[ch - 2][x] & 0x400: O.place(x, ch - 2, 908, -1); O.hit("A5 gate 908", 1); break
    for y in range(ch):
        if O.cell[y][0] & 0x400: O.place(0, y, 910, -1); O.hit("A5 gate 910", 1); break
    for y in range(ch):
        if O.cell[y][cw - 2] & 0x400: O.place(cw - 2, y, 907, -1); O.hit("A5 gate 907", 1); break""",
        """    for x in range(cw - 2, -1, -2):
        if O.cell[0][x] & 0x400: O.place(x, 0, 909, -1); O.hit("A5 gate 909", 1); break
    for x in range(cw - 2, -1, -2):
        if O.cell[ch - 2][x] & 0x400: O.place(x, ch - 2, 908, -1); O.hit("A5 gate 908", 1); break
    for y in range(ch - 2, -1, -2):
        if O.cell[y][0] & 0x400: O.place(0, y, 910, -1); O.hit("A5 gate 910", 1); break
    for y in range(ch - 2, -1, -2):
        if O.cell[y][cw - 2] & 0x400: O.place(cw - 2, y, 907, -1); O.hit("A5 gate 907", 1); break""",
    )
    test_control("(c1) L4 gates descending scan (OD)", od_win, {"act5": act5_gates_desc})

    # (c2) L6: BarricadePrisons fallback columns-outer instead of rows-outer on H5E (seed 312)
    act5_prisons_cols = make_act5_variant(
        """        for r in range(ch):
            if n > 2: break
            for c in range(cw):""",
        """        for c in range(cw):
            if n > 2: break
            for r in range(ch):""",
    )
    test_control("(c2) L6 prisons cols-outer fallback (H5E)", h5_win, {"act5": act5_prisons_cols})

    # (d1) J5: OutFillRandom interior-only shuffle (cw-2)*(ch-2) instead of full cw*ch
    def fill_interior(O, lo, hi, mx):
        cells = [(x, y) for y in range(1, O.ch - 1) for x in range(1, O.cw - 1)]
        N = len(cells)
        for _ in range(N):
            a = O.seed.range(N)
            b = O.seed.range(N)
            cells[a], cells[b] = cells[b], cells[a]
        n = 0
        for x, y in cells:
            d = lo + O.seed.range(hi - lo + 1)
            if O.fits(x, y, d, 0, 0xF):
                O.place(x, y, d, -1)
                n += 1
                if mx > 0 and n >= mx:
                    return

    test_control("(d1) J5 fill interior shuffle (OD)", od_win, {"fill": fill_interior})

    # (d2) J5: OutKurastLevel PlaceRandom with pad=1 instead of pad=0
    orig_pr = drlg.Outdoor.place_random

    def pr_kurast_pad1(O, d, idx=-1, pad=0, sides=0xF):
        if O.lid in (79, 80, 81) and d in (0x276, 0x277, 0x287):
            return orig_pr(O, d, idx, 1, 0xF)
        return orig_pr(O, d, idx, pad, sides)

    test_control("(d2) J5 Kurast place_random pad=1 (OD)", od_win, {"place_random": pr_kurast_pad1})

    # (e1) H3: A1BridgePlace without free(x-1, y) or free(x+2, y)
    def bridge_no_free(O, x):
        n = O.ch - 2
        s0 = O.seed.range(n)
        for k in range(max(n, 0)):
            y = drlg.tmod(k + s0, n) + 1
            if (O.cell[y][x] & 0xF0000) != 0x30000 or (O.cell[y][x + 1] & 0xF0000) != 0x30000:
                continue
            O.place(x, y, 28, 1)
            O.place(x + 1, y, 28, 2 + ((O.flags & 4) != 0))
            return

    test_control("(e1) H3 bridge no free beside (OD)", od_win, {"a1_bridge": bridge_no_free})
    test_control("(e1) H3 bridge no free beside (H5E)", h5_win, {"a1_bridge": bridge_no_free})

    # (e2) H3: A1BridgePlace also tests free(x+2, y) when O.flags & 4 (flat-grid wrap into (0, y+1))
    def bridge_always_xplus2_flatwrap(O, x):
        n = O.ch - 2
        s0 = O.seed.range(n)
        for k in range(max(n, 0)):
            y = drlg.tmod(k + s0, n) + 1
            if not O.free(x - 1, y):
                continue
            if x + 2 < O.cw:
                ok2 = O.free(x + 2, y)
            else:
                ok2 = O.free(x + 2 - O.cw, y + 1)
            if not ok2:
                continue
            if (O.cell[y][x] & 0xF0000) != 0x30000 or (O.cell[y][x + 1] & 0xF0000) != 0x30000:
                continue
            O.place(x, y, 28, 1)
            O.place(x + 1, y, 28, 2 + ((O.flags & 4) != 0))
            return

    test_control("(e2) H3 bridge x+2 flat-wrap on flags&4", od_win, {"a1_bridge": bridge_always_xplus2_flatwrap})


if __name__ == "__main__":
    main()
