#!/usr/bin/env python3
"""Scripted client renderer verification batch for Plan 0079 Phase 3 (slot 2).

Uses tools/harness_runner.py (one fresh process per case, stage=hr.NO_SHARING) with
tools/gdb/client-renderer.gdb. Covers:
  1. act4_panels:      Act IV Town (800x600), panel modes 0/1/2/3 (PM3 skip), PICK, SORT, WALLCUT, LSTAT
  2. act1_town:        Act I Town (level 1), outdoor Act I daylight clock (ActClockTables), campfire lights
  3. act2_pops:        Act II Town (level 40), enter & exit indoor roofed Pop building (POPSET + ROOFSNAP 0x400)
  4. act1_catacombs_lq: Act I Catacombs Level 2 (level 35, -lq quality=0), dark dungeon + LCIRCLE + doorway cutaway
  5. act5_snow:        Act V Harrogath (level 109), snow floor material (flags16 & 0x400 -> 5) + Act V daylight clock
  6. classic_640:      Classic Sorceress (640x480 forced resolution), panel modes 0/1/2/3 (+/-160 shift), gridDim=31

Usage:
  python3 -I tools/r79p3_sessions.py --slot 2 [--only CASE ...]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_runner as hr

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "workspace" / "logs" / "r79p3"
SCRATCH = ROOT / "workspace" / "scratch" / "r79p3"
GDB = "tools/gdb/client-renderer.gdb"
STEPS = "tools/gdb/enter-normal.steps"
TAG = "r79p3"
RUN = "r79p3"


def xdrive(slot: int, *args: str) -> None:
    cmd = [sys.executable, "-I", "tools/xdrive.py", "--slot", str(slot), "--window", "Diablo II", *args]
    subprocess.run(cmd, cwd=ROOT, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def pilot(slot: int, *args: str, timeout: int = 90) -> int:
    cmd = [sys.executable, "-I", "tools/d2pilot.py", "--slot", str(slot), *args]
    r = subprocess.run(cmd, cwd=ROOT, timeout=timeout, check=False)
    return r.returncode


def wait_for_tag(log: Path, tag: str, min_count: int = 1, timeout: float = 25.0) -> list[dict]:
    t0 = time.time()
    while time.time() - t0 < timeout:
        found = []
        if log.exists():
            for line in log.read_text(errors="replace").splitlines():
                if line.startswith(tag + " "):
                    try:
                        found.append(json.loads(line[len(tag) + 1 :]))
                    except Exception:
                        pass
        if len(found) >= min_count:
            return found
        time.sleep(0.4)
    return []


def latest_plr(log: Path) -> dict | None:
    last = None
    if log.exists():
        for line in log.read_text(errors="replace").splitlines():
            if line.startswith("PLR "):
                try:
                    last = json.loads(line[4:])
                except Exception:
                    pass
    return last


def sweep_panels_and_clicks(slot: int, is_640: bool = False) -> None:
    # Panel modes: 0 -> 1 (i) -> 0 (i) -> 2 (c) -> 3 (i, hold 1.8s for PM3) -> 0 (Escape)
    for key, wait in [("i", 1.2), ("i", 1.0), ("c", 1.2), ("i", 1.8), ("Escape", 1.0)]:
        xdrive(slot, "key", key)
        time.sleep(wait)
    # World clicks to trigger ScreenToWorldPick & walking footsteps (FloorTileMaterial)
    pts = [(280, 200), (360, 260), (310, 190)] if is_640 else [(350, 250), (450, 310), (380, 230)]
    for x, y in pts:
        xdrive(slot, "click", str(x), str(y))
        time.sleep(1.0)


def count_pop_modes(log: Path) -> set[int]:
    modes = set()
    if log.exists():
        for line in log.read_text(errors="replace").splitlines():
            if line.startswith("POPSET "):
                try:
                    modes.add(json.loads(line[7:]).get("mode"))
                except Exception:
                    pass
    return modes


def iso_walk_to(slot: int, log: Path, tx: int, ty: int, stop_fn, max_steps: int = 24) -> bool:
    """Direct isometric click-walker using D2's own ((dx-dy)*16, (dx+dy)*8) projection."""
    last_pos = None
    stuck = 0
    for step in range(max_steps):
        if stop_fn():
            return True
        plr = latest_plr(log)
        if not plr:
            time.sleep(0.5)
            continue
        px, py = plr["x"], plr["y"]
        dx, dy = tx - px, ty - py
        if dx * dx + dy * dy <= 9:
            return True
        if last_pos == (px, py):
            stuck += 1
        else:
            stuck = 0
        last_pos = (px, py)
        sx = (dx - dy) * 16.0
        sy = (dx + dy) * 8.0
        scale = min(1.0, 220.0 / max(1.0, abs(sx)), 150.0 / max(1.0, abs(sy)))
        ox, oy = sx * scale, sy * scale
        if stuck >= 2:
            # Sidestep around doorway pillar/wall
            sign = 1 if (stuck % 2 == 0) else -1
            ox, oy = ox * 0.5 - oy * 0.7 * sign, oy * 0.5 + ox * 0.5 * sign
            ox = max(-240.0, min(240.0, ox))
            oy = max(-160.0, min(160.0, oy))
        cx = int(max(120, min(680, 400 + ox)))
        cy = int(max(90, min(460, 280 + oy)))
        xdrive(slot, "click", str(cx), str(cy))
        time.sleep(1.1)
    return stop_fn()


def walk_to_pop_and_back(slot: int, log: Path, target_lid: int, prefer_main: int | None = None) -> None:
    # Wait for POPRECTS in target town (lid == 40 Act II or lid == 109 Act V)
    recs = wait_for_tag(log, "POPRECTS", min_count=1, timeout=15.0)
    town_rects = []
    for rec in recs:
        if rec.get("lid") == target_lid:
            town_rects.extend(rec.get("rects", []))
    plr = latest_plr(log)
    if not town_rects or not plr:
        print(f"  [pops lid={target_lid}] no pop rects ({len(town_rects)}) or plr ({plr})", flush=True)
        return
    px0, py0 = plr["x"], plr["y"]

    def sort_key(r):
        rx, ry, rw, rh = r["sub_rect"]
        cx, cy = rx + rw // 2, ry + rh // 2
        pref = 0 if (prefer_main is not None and r.get("main") == prefer_main) else 1
        return (pref, (cx - px0) ** 2 + (cy - py0) ** 2)

    # Try Pop rects in priority order until we enter one (POPSET mode=0)
    for target in sorted(town_rects, key=sort_key):
        rx, ry, rw, rh = target["sub_rect"]
        cx, cy = rx + rw // 2, ry + rh // 2
        print(f"  [pops lid={target_lid}] walking from ({px0},{py0}) into main={target.get('main')} {target['sub_rect']} center=({cx},{cy})", flush=True)
        entered = iso_walk_to(slot, log, cx, cy, lambda: 0 in count_pop_modes(log), max_steps=38)
        if entered:
            time.sleep(1.5)
            # Walk back out toward spawn until POPSET mode=1
            print(f"  [pops lid={target_lid}] entered Pop! walking back out toward ({px0},{py0})", flush=True)
            iso_walk_to(slot, log, px0, py0, lambda: 1 in count_pop_modes(log), max_steps=26)
            time.sleep(1.5)
            return


def run_case(slot: int, case: dict, logs_dir: Path) -> tuple[bool, str]:
    name = case["name"]
    seed = case["seed"]
    save = SCRATCH / case["save"]
    game_args = case.get("game_args")
    stem = hr.new_stem(logs_dir, RUN, slot, seed, name)
    log = Path(stem + ".log")
    out = SCRATCH / f"{name}.out"

    hr.install(slot, TAG, [str(save)])
    with open(out, "w") as out_fh:
        drv = hr.launch(
            slot, seed, str(log),
            gdb=GDB, steps=STEPS, after=240,
            game_args=game_args, mem_max="4G",
            out=out_fh, stem=stem,
        )
        try:
            r = hr.wait_ready(str(log), "RSTATE", 120, proc=drv, tick=lambda: hr.hide_window(slot))
            hr.mark(stem, "-", "ready" if r == hr.READY else "fail", str(log), r)
            if r != hr.READY:
                return False, f"not ready: {r}"
            time.sleep(1.5)
            hr.mark(stem, name, "start", str(log))

            if name == "act4_panels":
                sweep_panels_and_clicks(slot, is_640=False)
                time.sleep(1.5)
            elif name == "act1_town":
                # Spawns directly in Act I Rogue Encampment (lid=1)
                for x, y in [(460, 260), (340, 320), (420, 230), (380, 300)]:
                    xdrive(slot, "click", str(x), str(y))
                    time.sleep(1.2)
                time.sleep(1.5)
            elif name == "act2_pops":
                # Spawns directly in Act II Lut Gholein (lid=40): walk into Atma's Tavern (main=8, orientation-15 roofs) and back out
                walk_to_pop_and_back(slot, log, 40, prefer_main=8)
            elif name == "act1_catacombs_lem":
                # Spawns in Act I Town on seed 5501 (waypoint at 4884,5629), takes WP 1,9 -> Catacombs L2 (lid=35) with -lem (quality=0)
                pilot(slot, "wp", str(log), "1", "9", "--wp-at", "4884,5629", timeout=60)
                time.sleep(1.5)
                pilot(slot, "explore", str(log), "--hops", "10", "--nova", "2", "--wait", "0.6", "--stall", "12", timeout=60)
                time.sleep(1.5)
            elif name == "act5_pops":
                # Spawns directly in Act V Harrogath (lid=109, Pop building WALLSNAP 0xFF <-> 0x00 / 0x400 + Act V daylight clock)
                walk_to_pop_and_back(slot, log, 109)
                time.sleep(1.0)
            elif name == "act5_frigid":
                # Spawns in Act I Town on seed 5501 (waypoint at 4884,5629), takes WP 5,2 -> Frigid Highlands (lid=111)
                pilot(slot, "wp", str(log), "5", "2", "--wp-at", "4884,5629", timeout=60)
                time.sleep(1.5)
                for x, y in [(320, 220), (480, 220), (350, 320), (450, 300)]:
                    xdrive(slot, "click", str(x), str(y))
                    time.sleep(1.2)
                time.sleep(1.0)
            elif name == "act5_tundra":
                # Spawns in Act I Town on seed 5501 (waypoint at 4884,5629), takes WP 5,7 -> Frozen Tundra (lid=117, snow.dt1 0x0400 -> mat 5)
                pilot(slot, "wp", str(log), "5", "7", "--wp-at", "4884,5629", timeout=60)
                time.sleep(1.5)
                for x, y in [(300, 200), (500, 200), (320, 340), (480, 320)]:
                    xdrive(slot, "click", str(x), str(y))
                    time.sleep(1.2)
                time.sleep(1.0)

            hr.mark(stem, name, "end", str(log))
            return True, f"log={log.name}"
        finally:
            hr.stop(slot, drv, out=out_fh)


CASES = [
    {"name": "act4_panels",        "seed": 7931, "save": "SpecNova.d2s"},
    {"name": "act1_town",          "seed": 5501, "save": "SpecAct1.d2s"},
    {"name": "act2_pops",          "seed": 7933, "save": "SpecAct2.d2s"},
    {"name": "act1_catacombs_lem", "seed": 5501, "save": "SpecAct1.d2s", "game_args": "-lem"},
    {"name": "act5_pops",          "seed": 7935, "save": "SpecAct5.d2s"},
    {"name": "act5_frigid",        "seed": 5501, "save": "SpecAct1.d2s"},
    {"name": "act5_tundra",        "seed": 5501, "save": "SpecAct1.d2s"},
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", type=int, required=True)
    ap.add_argument("--only", nargs="*", help="Subset of case names to run")
    ap.add_argument("--dev", action="store_true", help="Write logs into workspace/logs/r79p3/dev")
    args = ap.parse_args()
    if args.slot == 0:
        raise SystemExit("refusing slot 0")
    logs_dir = (LOGS / "dev") if args.dev else LOGS
    logs_dir.mkdir(parents=True, exist_ok=True)
    SCRATCH.mkdir(parents=True, exist_ok=True)

    selected = [c for c in CASES if not args.only or c["name"] in args.only]
    status_path = logs_dir / f"{RUN}-s{args.slot}.status.json"
    pidfile = SCRATCH / f"r79p3-s{args.slot}.pid"

    res = hr.batch(
        selected,
        lambda c: run_case(args.slot, c, logs_dir),
        str(status_path),
        reruns=0,
        pidfile=str(pidfile),
        stage=hr.NO_SHARING,
    )
    print(json.dumps(res, indent=2))
    return 0 if res.get("failed", 1) == 0 and res.get("done") else 1


if __name__ == "__main__":
    sys.exit(main())
