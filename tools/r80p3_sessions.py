#!/usr/bin/env python3
"""Scripted client UI, tooltips, automap, keymap & prediction verification batch for Plan 0080 Phase 3 (slot 2).

Uses tools/harness_runner.py (one fresh process per case, stage=hr.NO_SHARING) with
tools/gdb/client-ui.gdb. Covers:
  1. ui_tooltips_automap:  UiTestSor (lv 80, XP shifted >= 0x0226B902), full item/set/book/rune/gem/potion/magic/
                           rare/unique/runeword(Stealth live socket insert) hover tooltips, SkillDesc tree/speedbar/
                           HUD tooltips & char-screen damage/AR, UI panel mutual exclusion & world view rect,
                           HUD orbs/stamina(stambarblue)/XP/belt hit-test & belt keys, keymap v36->v37 fallback,
                           automap Tab + Act I Town & Catacombs L2 reveals, Fire Ball (CltMissDo01Linear frame-1
                           double-step), Teleport (S2C 0x15), S2C 0x95/0x96 & ClientPosReconcile, Save & Exit
                           writing .map/.ma0/.key.
  2. automap_reload:       Re-enters UiTestSor (same seed 8031) with case 1's .map/.ma0/.key in Save dir, verifying
                           KeymapLoadCharFile v37 load, AUTOMAP_OpenSlotFile cache hit, AUTOMAP_LoadLayerFile
                           reloading saved blocks (act_misc_seed list2 gate), incremental walk + Save & Exit
                           producing chained next_block_offset in .ma0.
  3. set_full_partial_xp30: UiSetSor (lv 30, XP unshifted < 0x0226B902), wearing full 3-piece Civerb's Vestments +
                           partial 2-of-3 Hsarus' Defense, hovering all 5 set items (partial + full set bonuses +
                           green/red member lists), Character screen, Run/Walk toggle, Save & Exit.

Usage:
  python3 -I tools/r80p3_sessions.py --slot 2 [--only CASE ...] [--dev]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_runner as hr
import slots

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "workspace" / "logs" / "r80p3"
SCRATCH = ROOT / "workspace" / "scratch" / "r80p3"
GDB = "tools/gdb/client-ui.gdb"
STEPS = "tools/gdb/enter-normal.steps"
TAG = "r80p3"
RUN = "r80p3"


def xdrive(slot: int, *args: str) -> None:
    cmd = [sys.executable, "-I", "tools/xdrive.py", "--slot", str(slot), "--window", "Diablo II", *args]
    subprocess.run(cmd, cwd=ROOT, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def xdrive_steps(slot: int, lines: list[str], tag: str) -> None:
    p = SCRATCH / f"steps-{tag}.txt"
    p.write_text("\n".join(lines) + "\n")
    xdrive(slot, "run", str(p))


def pilot(slot: int, *args: str, timeout: int = 90) -> int:
    cmd = [sys.executable, "-I", "tools/d2pilot.py", "--slot", str(slot), *args]
    r = subprocess.run(cmd, cwd=ROOT, timeout=timeout, check=False)
    return r.returncode


def wait_for_tag(log: Path, tag: str, min_count: int = 1, timeout: float = 20.0) -> int:
    t0 = time.time()
    while time.time() - t0 < timeout:
        if log.exists():
            n = sum(1 for line in log.read_text(errors="replace").splitlines() if line.startswith(tag + " "))
            if n >= min_count:
                return n
        time.sleep(0.4)
    return 0


def reset_slot_saves(slot: int) -> None:
    """Restore then re-aside slot saves so each case starts with an empty Save directory."""
    status = subprocess.run(
        [sys.executable, "-I", "tools/saves.py", "--slot", str(slot), "status"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    if f"saves-aside-{TAG}" in status.stdout:
        subprocess.run(
            [sys.executable, "-I", "tools/saves.py", "--slot", str(slot), "restore", TAG],
            cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
        )
    subprocess.run(
        [sys.executable, "-I", "tools/saves.py", "--slot", str(slot), "aside", TAG],
        cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
    )


def save_and_exit(slot: int, log: Path) -> None:
    """Close any open panels, open Esc menu, click Save and Exit, and wait for AMSHUT."""
    # Ensure all panels are closed first (Escape closes panels; second Escape opens Esc menu)
    xdrive(slot, "key", "Space")
    time.sleep(0.5)
    xdrive(slot, "key", "Escape")
    time.sleep(1.0)
    xdrive(slot, "click", "400", "268")
    wait_for_tag(log, "AMSHUT", min_count=1, timeout=12.0)
    time.sleep(2.5)


def collect_save_artefacts(slot: int, dest_dir: Path, prefix: str) -> list[str]:
    """Copy .map, .ma0..3, .key files from slot's Save directory into dest_dir."""
    sdir = Path(slots.saves_dir(slot, str(ROOT / "workspace")))
    dest_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    if sdir.is_dir():
        for p in sorted(sdir.iterdir()):
            if p.is_file() and p.suffix.lower() in (".map", ".ma0", ".ma1", ".ma2", ".ma3", ".key"):
                dst = dest_dir / f"{prefix}_{p.name}"
                shutil.copy2(p, dst)
                copied.append(dst.name)
    return copied


def do_ui_tooltips_automap(slot: int, log: Path, logs_dir: Path) -> None:
    # 1. Open Inventory (0x01) -> hover all inventory items + form Stealth runeword live + hover equipped uniques
    inv_x = lambda c: 432 + c * 29
    inv_y = lambda r: 330 + r * 29
    steps_inv = [
        "key i", "sleep 0.8",
        # Socketed qui (0,0) before runeword
        f"move {inv_x(0)} {inv_y(0)}", "sleep 0.5",
        # r05 Eth rune (2,0) -> orange override 8 + Gems.txt slot lines
        f"move {inv_x(2)} {inv_y(0)}", "sleep 0.5",
        # Pick up r05 (C2S 0x19) and insert into qui at (0,0) (C2S 0x28) -> forms Stealth runeword live!
        f"click {inv_x(2)} {inv_y(0)}", "sleep 0.5",
        f"click {inv_x(0)} {inv_y(0)}", "sleep 0.8",
        # Hover newly formed Stealth runeword at (0,0)
        f"move {inv_x(0)} {inv_y(0)}", "sleep 0.6",
        # Hover Magic cm2 (2,1) descfunc 14, Rare rin (3,0), Magic cap (4,0) descfunc 15,
        # Book tbk (6,0), Ethereal axe (6,2), Gem gpw (7,0), Set Sigon's Visor (8,0), Potion vps (3,1)
        f"move {inv_x(2)} {inv_y(1)}", "sleep 0.45",
        f"move {inv_x(3)} {inv_y(0)}", "sleep 0.45",
        f"move {inv_x(4)} {inv_y(0)}", "sleep 0.45",
        f"move {inv_x(6)} {inv_y(0)}", "sleep 0.45",
        f"move {inv_x(6)} {inv_y(2)}", "sleep 0.45",
        f"move {inv_x(7)} {inv_y(0)}", "sleep 0.45",
        f"move {inv_x(8)} {inv_y(0)}", "sleep 0.45",
        f"move {inv_x(3)} {inv_y(1)}", "sleep 0.45",
        # Hover equipped Uniques in 800x600 paperdoll
        "move 560 95",  "sleep 0.45",   # head: Harlequin Crest (descfunc 1, 2, 6)
        "move 625 130", "sleep 0.45",   # neck: Mara's Kaleidoscope (dgrp 1, dgrp 2)
        "move 560 175", "sleep 0.45",   # tors: Skin of the Vipermagi (dgrp 2, MDR, FCR)
        "move 455 160", "sleep 0.45",   # rarm: Eschuta's temper (descfunc 13)
        "move 665 160", "sleep 0.45",   # larm: Lidless Wall (block, def)
        "move 560 260", "sleep 0.45",   # belt: Arachnid Mesh (descfunc 24 charges!)
        "move 455 255", "sleep 0.45",   # glov: Magefist
        "move 665 255", "sleep 0.45",   # feet: Wartraveler
        "move 510 255", "sleep 0.45",   # rrin: The Stone of Jordan
    ]
    xdrive_steps(slot, steps_inv, "inv")

    # 2. Panel mutual exclusion & SkillDesc tree/speedbar/HUD tooltips
    steps_ui = [
        # Inventory (0x01) is open -> open Character (0x02, left -> coexists rule 0, panelMode=3)
        "key c", "sleep 0.8",
        # Open Skill Tree (0x04, right -> auto-closes Inventory rule 1!)
        "key t", "sleep 0.8",
        # Tab 1 (Fire): Fire Bolt, Warmth, Fire Ball, Fire Wall, Meteor
        "click 675 430", "sleep 0.4",
        "move 508 97",  "sleep 0.45",
        "move 576 97",  "sleep 0.45",
        "move 508 235", "sleep 0.45",
        "move 440 304", "sleep 0.45",
        "move 508 373", "sleep 0.45",
        # Tab 2 (Lightning): Static Field, Nova, Chain Lightning, Teleport, Energy Shield
        "click 675 325", "sleep 0.4",
        "move 440 166", "sleep 0.45",
        "move 440 235", "sleep 0.45",
        "move 508 304", "sleep 0.45",
        "move 576 304", "sleep 0.45",
        "move 576 373", "sleep 0.45",
        # Tab 3 (Cold): Blizzard, Frozen Orb
        "click 675 215", "sleep 0.4",
        "move 440 373", "sleep 0.45",
        "move 440 442", "sleep 0.45",
        # Quest Log (0x0F, left -> auto-closes Character rule 1!)
        "key q", "sleep 0.6",
        # Help Screen (0x21) -> press i while Help open (blocked rule 2!)
        "key h", "sleep 0.6",
        "key i", "sleep 0.5",
        # Escape -> UiCloseAll closes panels
        "key Escape", "sleep 0.6",
        # Skill speedbar popup (0x03) -> hover icon -> close
        "key s", "sleep 0.5",
        "move 580 490", "sleep 0.5",
        "move 630 490", "sleep 0.5",
        "key s", "sleep 0.4",
        # Hover HUD left/right skill buttons (SKILLDESC_BuildHudTooltip) & XP bar & Belt slots
        "move 138 565", "sleep 0.5",
        "move 662 565", "sleep 0.5",
        "move 315 562", "sleep 0.5",
        "move 435 575", "sleep 0.4",
        "move 465 575", "sleep 0.4",
        "move 495 575", "sleep 0.4",
        # Belt hotkeys 1 (hp5 -> HEALTHPOT), 2 (mp5 -> MANAPOT), 3 (vps -> stambarblue!)
        "key 1", "sleep 0.5",
        "key 2", "sleep 0.5",
        "key 3", "sleep 0.5",
        # Weapon swap w -> w back (C2S 0x60)
        "key w", "sleep 0.5",
        "key w", "sleep 0.5",
        # Skill hotkeys F1 (Nova), F3 (Fire Ball), F5 (Teleport) -> C2S 0x3C
        "key F1", "sleep 0.4",
        "key F3", "sleep 0.4",
        "key F5", "sleep 0.4",
    ]
    xdrive_steps(slot, steps_ui, "ui")

    # 3. Automap Tab + Walk around Act I Town (revealing layer 1 tiles + units) + Toggle Run/Walk
    steps_walk = [
        "key Tab", "sleep 0.5",
        "click 520 260", "sleep 1.4",
        "click 560 320", "sleep 1.4",
        "key r", "sleep 0.3",  # toggle Walk
        "click 300 320", "sleep 1.4",
        "key r", "sleep 0.3",  # toggle Run
        "click 280 220", "sleep 1.4",
        "click 480 210", "sleep 1.4",
    ]
    xdrive_steps(slot, steps_walk, "walk1")

    # 4. Take WP 1,2 (Cold Plains outdoor) or 1,9 (Catacombs L2 dungeon, distinct layer!)
    # Let's go to Catacombs Level 2 (1, 9) so we trigger AUTOMAP_SwitchLayer + dungeon reveal + Teleport + Fire Ball!
    rc = pilot(slot, "wp", str(log), "1", "9", timeout=60)
    print(f"  [ui_tooltips_automap] wp 1,9 rc={rc}", flush=True)
    time.sleep(1.0)
    # Cast Fire Ball (F3 + Shift right-click/left-click -> CltMissDo01Linear double-step!) & Teleport (F5 -> S2C 0x15!)
    steps_cata = [
        "key F3", "sleep 0.3",
        "keydown Shift_L", "click 520 260", "sleep 0.5", "click 300 300", "sleep 0.5", "keyup Shift_L",
        "sleep 0.5",
        "key F5", "sleep 0.3",
        "rclick 560 220", "sleep 0.7",
        "rclick 260 340", "sleep 0.7",
        "rclick 500 360", "sleep 0.7",
        "click 480 260", "sleep 1.3",
        "click 320 240", "sleep 1.3",
    ]
    xdrive_steps(slot, steps_cata, "cata")

    # 5. Save and Exit -> flushes .map, .ma0, .key!
    save_and_exit(slot, log)


def do_automap_reload(slot: int, log: Path) -> None:
    # Already loaded with case 1's .map/.ma0/.key -> walk a bit in town with Tab automap open, then Save and Exit
    steps = [
        "key Tab", "sleep 0.6",
        "click 240 260", "sleep 1.5",
        "click 240 360", "sleep 1.5",
        "click 560 360", "sleep 1.5",
        "click 560 240", "sleep 1.5",
    ]
    xdrive_steps(slot, steps, "reload")
    save_and_exit(slot, log)


def do_set_full_partial(slot: int, log: Path) -> None:
    steps = [
        "key i", "sleep 0.8",
        # Full 3-piece Civerb's Vestments: rarm (455,160), larm (665,160), neck (625,130)
        "move 455 160", "sleep 0.6",
        "move 665 160", "sleep 0.6",
        "move 625 130", "sleep 0.6",
        # Partial 2-of-3 Hsarus' Defense: belt (560,260), feet (665,255)
        "move 560 260", "sleep 0.6",
        "move 665 255", "sleep 0.6",
        "key c", "sleep 0.6",
        "key Escape", "sleep 0.6",
        # Hover XP bar (unshifted lv 30) & walk
        "move 315 562", "sleep 0.5",
        "key Tab", "sleep 0.5",
        "click 520 260", "sleep 1.3",
        "click 320 300", "sleep 1.3",
    ]
    xdrive_steps(slot, steps, "set30")
    save_and_exit(slot, log)


def do_act1_catacombs_combat(slot: int, log: Path) -> None:
    # Hover Mara's Kaleidoscope (neck, dgrp=1+dgrp=2) + r05 Eth rune (orange override 8) + Ethereal axe first,
    # then drink vps (3) for live stambarblue, take WP 1,9 (--wp-at 4884,5629 on seed 5501) -> Catacombs L2,
    # cast Fire Ball (CltMissDo01Linear double-step), Teleport (S2C 0x15), walk to reveal dungeon + AMUNIT, Save & Exit!
    steps_pre = [
        "key i", "sleep 0.7",
        "move 614 132", "sleep 0.5",   # Mara's Kaleidoscope (neck)
        "move 490 330", "sleep 0.5",   # r05 Eth Rune (2,0) -> orange override 8 + Gems.txt
        "move 606 388", "sleep 0.5",   # Ethereal axe (6,2)
        "key i", "sleep 0.5",
        "key 3", "sleep 0.6",          # drink vps -> stambarblue state 180 live!
        "key Tab", "sleep 0.5",
    ]
    xdrive_steps(slot, steps_pre, "cata_pre")
    rc = pilot(slot, "wp", str(log), "1", "9", "--wp-at", "4884,5629", timeout=60)
    print(f"  [act1_catacombs_combat] wp 1,9 rc={rc}", flush=True)
    time.sleep(1.0)
    # Cast Fire Ball (F3 + Shift-click -> CltMissDo01Linear frame-1 double-step!), Teleport (F5 -> S2C 0x15), walk
    steps_cata = [
        "key F3", "sleep 0.3",
        "keydown Shift_L", "click 520 260", "sleep 0.4", "click 280 300", "sleep 0.4",
        "click 460 180", "sleep 0.4", "keyup Shift_L",
        "sleep 0.5",
        "key F5", "sleep 0.3",
        "rclick 560 220", "sleep 0.6",
        "rclick 260 340", "sleep 0.6",
        "rclick 500 360", "sleep 0.6",
        "click 520 260", "sleep 1.4",
        "click 300 220", "sleep 1.4",
    ]
    xdrive_steps(slot, steps_cata, "cata_combat")
    pilot(slot, "explore", str(log), "--hops", "6", "--nova", "1", "--wait", "0.6", "--stall", "10", timeout=45)
    time.sleep(1.0)
    save_and_exit(slot, log)


def run_case(slot: int, case: dict, logs_dir: Path) -> tuple[bool, str]:
    name = case["name"]
    seed = case["seed"]
    save = SCRATCH / case["save"]
    stem = hr.new_stem(logs_dir, RUN, slot, seed, name)
    log = Path(stem + ".log")
    out = SCRATCH / f"{name}.out"
    files_dir = logs_dir / "save_files"

    reset_slot_saves(slot)
    hr.install(slot, TAG, [str(save)])

    # For automap_reload, pre-populate slot 2's Save directory with case 1's .map/.ma0/.key
    if case.get("preload_from"):
        src_prefix = case["preload_from"]
        sdir = Path(slots.saves_dir(slot, str(ROOT / "workspace")))
        for p in sorted(files_dir.glob(f"{src_prefix}_*")):
            orig = p.name[len(src_prefix) + 1 :]
            shutil.copy2(p, sdir / orig)

    with open(out, "w") as out_fh:
        drv = hr.launch(
            slot, seed, str(log),
            gdb=GDB, steps=STEPS, after=240,
            mem_max="4G", out=out_fh, stem=stem,
        )
        try:
            r = hr.wait_ready(str(log), "PLR", 120, proc=drv, tick=lambda: hr.hide_window(slot))
            hr.mark(stem, "-", "ready" if r == hr.READY else "fail", str(log), r)
            if r != hr.READY:
                return False, f"not ready: {r}"
            time.sleep(1.2)
            hr.mark(stem, name, "start", str(log))

            if name == "ui_tooltips_automap":
                do_ui_tooltips_automap(slot, log, logs_dir)
            elif name == "automap_reload":
                do_automap_reload(slot, log)
            elif name == "set_full_partial_xp30":
                do_set_full_partial(slot, log)
            elif name == "act1_catacombs_combat":
                do_act1_catacombs_combat(slot, log)

            hr.mark(stem, name, "end", str(log))
        finally:
            hr.stop(slot, drv, out=out_fh)

    copied = collect_save_artefacts(slot, files_dir, name)
    print(f"  [{name}] collected save artefacts: {copied}", flush=True)
    return True, f"log={log.name} files={len(copied)}"


CASES = [
    {"name": "ui_tooltips_automap",   "seed": 8031, "save": "UiTestSor.d2s"},
    {"name": "automap_reload",        "seed": 8031, "save": "UiTestSor.d2s", "preload_from": "ui_tooltips_automap"},
    {"name": "set_full_partial_xp30", "seed": 8032, "save": "UiSetSor.d2s"},
    {"name": "act1_catacombs_combat", "seed": 5501, "save": "UiTestSor.d2s"},
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", type=int, required=True)
    ap.add_argument("--only", nargs="*", help="Subset of case names to run")
    ap.add_argument("--dev", action="store_true", help="Write logs into workspace/logs/r80p3/dev")
    args = ap.parse_args()
    if args.slot != 2:
        raise SystemExit("Plan 0080 Phase 3 is pinned to slot 2")
    logs_dir = (LOGS / "dev") if args.dev else LOGS
    logs_dir.mkdir(parents=True, exist_ok=True)
    SCRATCH.mkdir(parents=True, exist_ok=True)

    selected = [c for c in CASES if not args.only or c["name"] in args.only]
    status_path = logs_dir / f"{RUN}-s{args.slot}.status.json"
    pidfile = SCRATCH / f"r80p3-s{args.slot}.pid"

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
