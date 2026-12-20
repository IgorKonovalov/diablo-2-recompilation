#!/usr/bin/env python3
"""Scripted client visuals harness runner on slot 1 (Plan 0078 Phase 3).

Built on tools/harness_runner.py (harness-play.md § Runners and the library).
Every case runs in a fresh process (stage=hr.NO_SHARING) on the caller's slot
(--slot 1 only for lane/r78p3).

Usage:
  python3 -I tools/client_visuals_sessions.py build
  python3 -I tools/client_visuals_sessions.py smoke --slot 1
  python3 -I tools/client_visuals_sessions.py run --slot 1
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import harness_runner as hr  # noqa: E402

EXCEL = ROOT / "workspace/merged/data/global/excel"
BASE_SOR = ROOT / "workspace/samples/d2s-owner/smpsor-l50.d2s"
BASE_BAR = ROOT / "workspace/samples/d2s/smpbar.d2s"
SAVES_DIR = ROOT / "workspace/scratch/r78p3/saves"
LOGS_DIR = ROOT / "workspace/logs/r78p3"
DEV_DIR = LOGS_DIR / "dev"
SCRATCH_DIR = ROOT / "workspace/scratch/r78p3"
GDB_FILE = "tools/gdb/client-visuals.gdb"
STEPS_NORMAL = "tools/gdb/enter-normal.steps"
ASIDE_TAG = "r78p3"

# Inventory grid coordinates in 800x600 window (cell (0,0) center ~ (433, 330), step 29px)
INV_X0, INV_Y0, INV_STEP = 433, 330, 29


def xdrive(slot: int, *cmds: str, out=None) -> int:
    rc = 0
    for c in cmds:
        parts = c.split()
        if parts[0] == "sleep":
            time.sleep(float(parts[1]))
            continue
        cmd = [*hr.PY, "tools/xdrive.py", "--slot", str(slot), "--window", "Diablo II", *parts]
        rc = subprocess.run(cmd, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, timeout=30).returncode
        if rc != 0:
            return rc
    return rc


def pilot(slot: int, *args: str, out=None, timeout: int = 120) -> int:
    cmd = [*hr.PY, "tools/d2pilot.py", "--slot", str(slot), *args]
    return subprocess.run(cmd, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, timeout=timeout).returncode


def cast_right(slot: int, fkey: str, x: int = 480, y: int = 240, hold: float = 0.25, pause: float = 0.5, out=None):
    xdrive(slot, f"key {fkey}", "sleep 0.15", f"rhold {x} {y} {hold}", f"sleep {pause}", out=out)


def build_saves() -> int:
    SAVES_DIR.mkdir(parents=True, exist_ok=True)
    pairs = [
        ("cltvis-sor.json", BASE_SOR, "CltVisSor.d2s"),
        ("cltvis-bar.json", BASE_BAR, "CltVisBar.d2s"),
    ]
    for rec, base, name in pairs:
        rc = subprocess.run(
            [*hr.PY, "tools/d2s.py", "build", str(EXCEL),
             str(ROOT / "tools/d2s_recipes" / rec), str(base), str(SAVES_DIR / name)],
            cwd=ROOT,
        ).returncode
        if rc != 0:
            return rc
    return 0


def drive_sor_a1(slot: int, log: str, out, smoke: bool = False):
    """Act IV town gear/swap/drop -> Act I Cold Plains spells, overlays, Fire Wall flicker, & explore."""
    # 1. Town (Act IV): weapon swap (1hs+shield <-> 2h staff), open inventory (ITEMGFX shifts), drop scroll (itemgleam)
    time.sleep(1.0)
    xdrive(slot, "key w", "sleep 0.8", "key w", "sleep 0.8", out=out)
    sx = INV_X0 + 9 * INV_STEP
    sy = INV_Y0 + 0 * INV_STEP
    xdrive(slot, "key i", "sleep 0.8",
           f"move {INV_X0} {INV_Y0}", "sleep 0.4",
           f"click {sx} {sy}", "sleep 0.4",
           "click 280 280", "sleep 0.6",
           "key Escape", "sleep 0.5", out=out)
    # Linger ~4.5s in town so ground itemgleam (mode 6, LoopWaitTime=4000ms) completes a full wait+play cycle
    if not smoke:
        time.sleep(4.5)

    # 2. Waypoint to Act I Cold Plains (tab 1, row 2)
    pilot(slot, "wp", log, "1", "2", out=out, timeout=45)
    time.sleep(1.5)

    # 3. Cast Sorceress buffs & spells at Cold Plains (overlays + Clt* skill/missile dispatch)
    cast_right(slot, "F2", 450, 260, pause=0.6, out=out)   # Energy Shield (mode 3, Trans=5)
    cast_right(slot, "F3", 450, 260, pause=0.6, out=out)   # Shiver Armor (mode 3, InitR!=R, cltactivefunc=87)
    cast_right(slot, "F4", 450, 260, pause=1.2, out=out)   # Thunder Storm (mode 4 cast -> mode 3 PreDraw=1!)
    cast_right(slot, "F5", 500, 220, pause=1.0, out=out)   # Blizzard (ice_cast_3 tbl=15 vs cel=16, CH19!)
    cast_right(slot, "F6", 520, 240, pause=0.7, out=out)   # Glacial Spike (CH14!)
    cast_right(slot, "F6", 320, 240, pause=0.7, out=out)   # Glacial Spike #2
    cast_right(slot, "F7", 520, 260, pause=0.7, out=out)   # Fire Ball (CH01 hardcoded 0x109!)
    cast_right(slot, "F7", 300, 260, pause=0.7, out=out)   # Fire Ball #2
    cast_right(slot, "F8", 520, 240, pause=1.0, out=out)   # Frozen Orb (do[29], mdo[19], mhit[30]!)
    cast_right(slot, "F1", 450, 260, pause=0.8, out=out)   # Nova (do[25], 64-spoke ring!)
    # Weapon swap -> cast Fire Wall (swap_right: do[26], mdo[6], mdo[5], ClientMissileFlicker Flicker=4!) -> swap back
    xdrive(slot, "key w", "sleep 0.3", "rhold 480 230 0.25", "sleep 3.0", "key w", "sleep 0.4", out=out)

    # 4. Explore Cold Plains to draw Act I monsters & random bosses (MPSG, MRND, MCRP)
    hops = "4" if smoke else "8"
    pilot(slot, "explore", log, "--hops", hops, "--nova", "1", "--nova-key", "F1", out=out, timeout=75)
    cast_right(slot, "F5", 460, 220, pause=1.2, out=out)
    cast_right(slot, "F6", 460, 220, pause=0.8, out=out)
    time.sleep(1.0)


def drive_sor_a5(slot: int, log: str, out):
    """Act IV town -> Act V Frigid Highlands (5,2) -> cmncof_a6.d2 vs loose COFs + Eldritch/expansion monsters."""
    time.sleep(1.0)
    pilot(slot, "wp", log, "5", "2", out=out, timeout=45)
    time.sleep(1.5)
    cast_right(slot, "F2", 450, 260, pause=0.5, out=out)   # Energy Shield
    cast_right(slot, "F3", 450, 260, pause=0.5, out=out)   # Shiver Armor
    pilot(slot, "explore", log, "--hops", "14", "--nova", "1", "--nova-key", "F1", out=out, timeout=95)
    cast_right(slot, "F5", 460, 210, pause=1.5, out=out)   # Blizzard on Act V monsters
    cast_right(slot, "F6", 460, 210, pause=0.8, out=out)   # Glacial Spike
    cast_right(slot, "F7", 460, 210, pause=0.8, out=out)   # Fire Ball
    time.sleep(1.2)


def drive_sor_a3(slot: int, log: str, out):
    """Act IV town -> Act III Travincal (3,7) -> Council SuperUniques (Utrans 36, 37, 38 -> clamp >=30 to 2!)."""
    time.sleep(1.0)
    pilot(slot, "wp", log, "3", "7", out=out, timeout=45)
    time.sleep(1.5)
    cast_right(slot, "F2", 450, 260, pause=0.5, out=out)   # Energy Shield
    cast_right(slot, "F3", 450, 260, pause=0.5, out=out)   # Shiver Armor
    # Explore Travincal towards the Council temple
    pilot(slot, "explore", log, "--hops", "16", "--nova", "1", "--nova-key", "F1", out=out, timeout=100)
    cast_right(slot, "F5", 460, 220, pause=1.2, out=out)
    time.sleep(1.0)


def drive_bar_ov(slot: int, log: str, out):
    """Act IV town (ethereal RH/SH + dual-wield swap) -> Cold Plains (1,2) -> Shout/BO/BC mode-8 rotation + Battle Cry + WW."""
    time.sleep(1.0)
    # Ethereal RH (draw_mode=1) + ethereal SH (draw_mode=2) drawn first, then swap to dual-wield (1ss)
    xdrive(slot, "key w", "sleep 1.0", "key w", "sleep 1.0", out=out)
    pilot(slot, "wp", log, "1", "2", out=out, timeout=45)
    time.sleep(1.5)
    # Mode 9 -> Mode 8 cycling state overlays (states 26 Shout, 32 Battle Orders, 51 Battle Command)
    cast_right(slot, "F1", 450, 260, pause=1.8, out=out)   # Shout (castoverlay shoutstart -> mode 8 shout)
    cast_right(slot, "F2", 450, 260, pause=1.0, out=out)   # Battle Orders (mode 8, castoverlay suppressed!)
    cast_right(slot, "F3", 450, 260, pause=0.5, out=out)   # Battle Command (3rd mode 8 state)
    # Wait ~6 seconds so 50-tick OverlayRotateState cycles multiple times (25 fps -> 2s per rotation)
    time.sleep(6.0)
    cast_right(slot, "F4", 480, 260, pause=0.8, out=out)   # Battle Cry (OV[149] tbl=15 vs cel=20!)
    cast_right(slot, "F6", 480, 260, pause=0.8, out=out)   # War Cry (do[25])
    cast_right(slot, "F5", 530, 260, hold=0.4, pause=1.0, out=out)  # Whirlwind (st[31] + do[45])
    time.sleep(1.0)


def drive_sor_eldritch(slot: int, log: str, out):
    """Act IV town -> Frigid Highlands (5,2) -> hop north to Eldritch (Utrans=21 randtransforms) + Glacial Spike/Blizzard."""
    time.sleep(1.0)
    pilot(slot, "wp", log, "5", "2", out=out, timeout=45)
    time.sleep(1.2)
    cast_right(slot, "F2", 450, 260, pause=0.5, out=out)   # Energy Shield
    cast_right(slot, "F3", 450, 260, pause=0.5, out=out)   # Shiver Armor
    # Eldritch stands ~18-24 subtiles north of Frigid Highlands WP in every expansion map
    pilot(slot, "hop", log, "0", "-10", out=out, timeout=20)
    time.sleep(0.5)
    pilot(slot, "hop", log, "0", "-10", out=out, timeout=20)
    time.sleep(0.8)
    # Aim Glacial Spike (CH14!) and Fire Ball (CH01) and Blizzard (CH19) around Eldritch's pack
    for x, y in ((400, 190), (450, 210), (350, 210), (400, 240)):
        cast_right(slot, "F6", x, y, pause=0.5, out=out)   # Glacial Spike (CltMissHit14FreezingArrow)
    cast_right(slot, "F7", 400, 200, pause=0.6, out=out)   # Fire Ball (CltMissHit01Explode 0x109)
    cast_right(slot, "F5", 400, 200, pause=1.2, out=out)   # Blizzard (CltMissHit19Blizzard)
    cast_right(slot, "F1", 400, 220, pause=0.8, out=out)   # Nova
    time.sleep(1.5)


def run_one(slot: int, out_dir: Path, run_name: str, case: str, seed: int, save_name: str, driver_fn) -> tuple[bool, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    stem = hr.new_stem(str(out_dir), run_name, slot, seed, case)
    log = stem + ".log"
    out_path = SCRATCH_DIR / f"{Path(stem).name}.out"
    save_path = str(SAVES_DIR / save_name)

    with open(out_path, "w") as out:
        hr.install(slot, ASIDE_TAG)
        drv = hr.launch(
            slot, seed, log,
            gdb=GDB_FILE, steps=STEPS_NORMAL, after=600,
            install=(ASIDE_TAG, [save_path]),
            mem_max="4G", out=out, stem=stem,
        )
        r = hr.wait_ready(log, "PLR", 120, proc=drv, tick=lambda: hr.hide_window(slot))
        hr.mark(stem, case, "ready" if r == hr.READY else "fail", log, r)
        if r != hr.READY:
            hr.stop(slot, drv, out=out)
            return False, f"not ready: {r}"
        try:
            hr.mark(stem, case, "start", log)
            driver_fn(slot, log, out)
            hr.mark(stem, case, "end", log)
            ok, note = True, f"lines={hr.line_count(log)}"
        except Exception as e:
            hr.mark(stem, case, "fail", log, repr(e))
            ok, note = False, repr(e)
        finally:
            hr.stop(slot, drv, out=out)
    return ok, note


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("build", "smoke", "smoke-r4", "run", "run-r4"))
    ap.add_argument("--slot", type=int, default=1)
    args = ap.parse_args()

    if args.cmd == "build":
        sys.exit(build_saves())

    if args.slot != 1:
        print("ERROR: lane/r78p3 is strictly assigned to slot 1 only", file=sys.stderr)
        sys.exit(2)

    rc = build_saves()
    if rc != 0:
        sys.exit(rc)

    if args.cmd == "smoke":
        ok, note = run_one(
            args.slot, DEV_DIR, "dev-smoke", "sor", 78001, "CltVisSor.d2s",
            lambda sl, lg, out: drive_sor_a1(sl, lg, out, smoke=True),
        )
        print(f"SMOKE ok={ok} {note}")
        sys.exit(0 if ok else 1)

    if args.cmd == "smoke-r4":
        ok, note = run_one(
            args.slot, DEV_DIR, "dev-smoke-r4", "bar", 78004, "CltVisBar.d2s",
            drive_bar_ov,
        )
        print(f"SMOKE-R4 ok={ok} {note}")
        sys.exit(0 if ok else 1)

    if args.cmd == "run-r4":
        cases = [
            ("bar-ov",       78104, "CltVisBar.d2s", drive_bar_ov),
            ("sor-eldritch", 78105, "CltVisSor.d2s", drive_sor_eldritch),
        ]
        by_name = {c[0]: c for c in cases}

        def _run_r4(cname: str):
            _, seed, sname, fn = by_name[cname]
            return run_one(args.slot, LOGS_DIR, "r78p3", cname, seed, sname, fn)

        res = hr.batch(
            [c[0] for c in cases],
            _run_r4,
            str(LOGS_DIR / "r78p3-r4-s1.status.json"),
            reruns=0,
            pidfile=str(SCRATCH_DIR / "runner.pid"),
            stage=hr.NO_SHARING,
        )
        print(f"BATCH-R4 done={res['done']} kept={res['kept']} failed={res['failed']} wall={res['wall']:.1f}s")
        for c in res["cases"]:
            print(f"  {c['case']}: {c['outcome']} ({c['wall']:.1f}s) {c['note']}")
        sys.exit(0 if res["failed"] == 0 and res["done"] else 1)

    if args.cmd == "run":
        cases = [
            ("sor-a1", 78101, "CltVisSor.d2s", lambda sl, lg, out: drive_sor_a1(sl, lg, out, smoke=False)),
            ("sor-a5", 78102, "CltVisSor.d2s", drive_sor_a5),
            ("sor-a3", 78103, "CltVisSor.d2s", drive_sor_a3),
            ("bar-ov", 78104, "CltVisBar.d2s", drive_bar_ov),
        ]
        by_name = {c[0]: c for c in cases}

        def _run_case(cname: str):
            _, seed, sname, fn = by_name[cname]
            return run_one(args.slot, LOGS_DIR, "r78p3", cname, seed, sname, fn)

        res = hr.batch(
            [c[0] for c in cases],
            _run_case,
            str(LOGS_DIR / "r78p3-s1.status.json"),
            reruns=0,
            pidfile=str(SCRATCH_DIR / "runner.pid"),
            stage=hr.NO_SHARING,
        )
        print(f"BATCH done={res['done']} kept={res['kept']} failed={res['failed']} wall={res['wall']:.1f}s")
        for c in res["cases"]:
            print(f"  {c['case']}: {c['outcome']} ({c['wall']:.1f}s) {c['note']}")
        sys.exit(0 if res["failed"] == 0 and res["done"] else 1)


if __name__ == "__main__":
    main()
