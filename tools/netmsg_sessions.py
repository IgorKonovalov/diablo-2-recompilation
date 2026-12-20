"""Scripted single-client harness sessions for Plan 0061 Phase 2 (in-game C2S/S2C packet capture
and runtime verification), built on tools/harness_runner.py.

Runs strictly on Slot 1 (Owner Q2 single-client ruling, 2026-12-19), one fresh game process per
session (`stage=hr.NO_SHARING`, harness-play.md § Fresh process rule 1), logged by read-only
`tools/gdb/netmsg.gdb` and verified by `python3 -I tools/netmsg.py check-log`.

Usage:
  python3 -I tools/netmsg_sessions.py list
  python3 -I tools/netmsg_sessions.py build
  python3 -I tools/netmsg_sessions.py run --slot 1 --tag r61p2 --run 2026-12-20-netmsg [--dev] SESSION [SESSION ...]
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import economy_sessions as eco  # noqa: E402
import harness_runner as hr  # noqa: E402
import slots as slots_mod  # noqa: E402
import xdrive  # noqa: E402

LOGS_KEPT = os.path.join(ROOT, "workspace", "logs", "r61p2")
LOGS_DEV = os.path.join(LOGS_KEPT, "dev")
EXCEL = os.path.join("workspace", "merged", "data", "global", "excel")
BASE = os.path.join("workspace", "samples", "d2s-owner", "smpsor-l50.d2s")
RECIPE = os.path.join("tools", "d2s_recipes", "netmsg-sor.json")
SAVES = os.path.join(ROOT, "workspace", "samples", "r61p2")
CHAR = "NetMsgSor"
GDB = "tools/gdb/netmsg.gdb"
STEPS = "tools/gdb/enter-normal.steps"

INV0 = (418, 316)
CELL = 29
EQ = {
    "head": (562, 92),
    "tors": (562, 177),
    "rarm": (447, 163),
    "larm": (678, 163),
    "neck": (620, 104),
    "glov": (447, 266),
    "belt": (562, 252),
    "feet": (678, 266),
    "rrin": (505, 252),
    "lrin": (620, 252),
}
MERC_PORTRAIT = (38, 40)
# 800x600 bottom HUD belt column 1..4 centres (measured from dev smoke screenshot)
BELT_HUD = [(438, 581), (470, 581), (501, 581), (532, 581)]


def inv_xy(c: int, r: int, w: int = 1, h: int = 1) -> tuple[int, int]:
    """Screen centre of inventory footprint (c, r, w, h) on 800x600 window."""
    return (INV0[0] + int(CELL * (c + 0.5 * w)), INV0[1] + int(CELL * (r + 0.5 * h)))


SESSIONS: dict[str, tuple[int, list[tuple]]] = {
    # Short dev smoke session: verifies RDY, PLR, keepalive 0x02, walk/run + Control_L toggles,
    # panel screenshots (HUD/char/skills/inv/speedbar), stack & scroll-to-tome 0x3E 34B padding.
    "smoke": (
        6100,
        [
            ("wait", 6.2),
            ("shot", "town"),
            # Toggle Run->Walk ('r'), walk and toggle Control_L mid-stride for C2S 0x01/0x53/0x54/0x03
            ("keys", ["r"], 0.4),
            ("walk_ctrl_toggle", 180, 420),
            ("keys", ["r"], 0.4),
            ("click", 580, 200, 1.2),
            # Panels for coordinate verification
            ("keys", ["c"], 0.8),
            ("shot", "char"),
            ("keys", ["c"], 0.4),
            ("keys", ["t"], 0.8),
            ("shot", "skills"),
            ("keys", ["t"], 0.4),
            ("keys", ["s"], 0.8),
            ("shot", "speedbar"),
            ("keys", ["s"], 0.4),
            ("keys", ["i"], 0.8),
            ("shot", "inv"),
            # Scroll tsc (2,0) -> Tome tbk (0,2,1,2): C2S 0x19, C2S 0x29, S2C 0x3E (34B) + 0x42
            ("click", *inv_xy(2, 0), 0.5),
            ("click", *inv_xy(0, 2, 1, 2), 0.8),
            # Stack key (5,2) -> key (5,3): C2S 0x19, C2S 0x21, S2C 0x3E (34B)
            ("click", *inv_xy(5, 2), 0.5),
            ("click", *inv_xy(5, 3), 0.8),
            ("keys", ["i"], 0.5),
            ("wait", 1.0),
        ],
    ),
    # Kept session 1: join + >=5s idle keepalive + walk/run/mid-stride toggles + overhead chat +
    # sound phrase + quest log + stat/skill spend + skill select & hotkey bind + weapon swap +
    # belt use/merc-feed/shift-move/lift/swap + inventory use/stack/scroll-to-tome/item-to-cube/
    # socket-insert/equip-swap/merc-give/drop-pickup/gold-drop + Horadric Cube open & transmute.
    "town_inv": (
        6101,
        [
            # 6.2 s town idle triggers 5000 ms S2C 0x02 keepalive (SendKeepalive02)
            ("wait", 6.2),
            # Walk/run + mid-stride Control_L hold/release across open north-west floor (C2S 0x01, 0x53, 0x54, 0x03; S2C 0x0F, 0x96)
            ("keys", ["r"], 0.4),
            ("walk_ctrl_toggle", 230, 120),
            ("keys", ["r"], 0.4),
            ("click", 560, 130, 1.8),
            # Overhead chat "!hi" (C2S 0x14 -> S2C 0x26) & voice taunt KP_0 (C2S 0x3F)
            ("keys", ["Return"], 0.4),
            ("type", "!hi", 0.3),
            ("keys", ["Return"], 0.6),
            ("keys", ["KP_0"], 0.5),
            # Quest log open & close (C2S 0x40 -> S2C 0x28, 0x50, 0x52)
            ("keys", ["q"], 0.8),
            ("keys", ["q"], 0.4),
            # Character stat spend: open 'c', click Strength '+' button (223, 145) -> C2S 0x3A
            ("keys", ["c"], 0.7),
            ("click", 223, 145, 0.7),
            ("keys", ["c"], 0.4),
            # Skill point spend: open 't' (Fire Spells tab), click Fire Bolt (515, 97) -> C2S 0x3B, S2C 0x21
            ("keys", ["t"], 0.7),
            ("click", 515, 97, 0.7),
            ("keys", ["t"], 0.4),
            # Skill select via hotkeys (C2S 0x3C -> S2C 0x23) & speedbar hotkey bind (C2S 0x51)
            ("keys", ["F2", "F3", "F1"], 0.4),
            ("keys", ["s"], 0.6),
            ("hover_key", 520, 398, "F8", 0.6),
            ("keys", ["s"], 0.4),
            # Weapon swap twice (C2S 0x60 -> S2C 0x97, 0x47, 0x48, 0x23)
            ("keys", ["w"], 0.8),
            ("keys", ["w"], 0.8),
            # Belt potion drink ('1') & Shift+belt merc feed ('2') -> C2S 0x26
            ("keys", ["1"], 0.7),
            ("shiftkey", "2", 0.8),
            # Open inventory for belt & item operations
            ("keys", ["i"], 0.8),
            # Shift-click belt column 3 (500, 580) -> C2S 0x63 (belt to inventory)
            ("shiftclick", BELT_HUD[2][0], BELT_HUD[2][1], 0.7),
            # Lift belt column 4 (531, 580) -> C2S 0x24; put back into belt col 3 -> C2S 0x23
            ("click", BELT_HUD[3][0], BELT_HUD[3][1], 0.6),
            ("click", BELT_HUD[2][0], BELT_HUD[2][1], 0.7),
            # Lift inv rvs (4,2) -> C2S 0x19; swap onto occupied belt col 3 -> C2S 0x25; place cursor in (6,0) -> C2S 0x18
            ("click", *inv_xy(4, 2), 0.5),
            ("click", BELT_HUD[2][0], BELT_HUD[2][1], 0.6),
            ("click", *inv_xy(6, 0), 0.6),
            # Right-click use inv hp1 (3,0) -> C2S 0x20
            ("rclick", *inv_xy(3, 0), 0.7),
            # Scroll tsc (2,0) -> Tome tbk (0,2,1,2) -> C2S 0x19, C2S 0x29, S2C 0x3E (34B), S2C 0x42
            ("click", *inv_xy(2, 0), 0.5),
            ("click", *inv_xy(0, 2, 1, 2), 0.7),
            # Stack key (5,2) -> key (5,3) -> C2S 0x19, C2S 0x21, S2C 0x3E (34B)
            ("click", *inv_xy(5, 2), 0.5),
            ("click", *inv_xy(5, 3), 0.7),
            # Direct item-to-cube: gcv (2,2) -> Cube (0,0,2,2) -> C2S 0x19, C2S 0x2A
            ("click", *inv_xy(2, 2), 0.5),
            ("click", *inv_xy(0, 0, 2, 2), 0.7),
            # Socket insertion: gcg (2,3) -> 2-socket cap (4,0,2,2) -> C2S 0x19, C2S 0x28, S2C 0x9D, S2C 0x7D
            ("click", *inv_xy(2, 3), 0.5),
            ("click", *inv_xy(4, 0, 2, 2), 0.8),
            # Body swap & unequip/equip: magic ring (3,2) <-> rrin -> C2S 0x19, 0x1D, 0x18; unequip rrin -> 0x1C, equip -> 0x1A
            ("click", *inv_xy(3, 2), 0.5),
            ("click", EQ["rrin"][0], EQ["rrin"][1], 0.6),
            ("click", *inv_xy(3, 2), 0.6),
            ("click", EQ["rrin"][0], EQ["rrin"][1], 0.5),
            ("click", EQ["rrin"][0], EQ["rrin"][1], 0.6),
            # Inventory page swap: ring (3,2) <-> amulet (3,3) -> C2S 0x19, 0x1F, 0x18
            ("click", *inv_xy(3, 2), 0.5),
            ("click", *inv_xy(3, 3), 0.6),
            ("click", *inv_xy(3, 2), 0.6),
            # Mercenary feed via portrait: hp2 (4,3) -> portrait (38, 40) -> C2S 0x19, 0x61
            ("click", *inv_xy(4, 3), 0.5),
            ("click", MERC_PORTRAIT[0], MERC_PORTRAIT[1], 1.0),
            # Drop mp1 (3,1) on open ground at (260, 220) -> C2S 0x19, 0x17; drop 10 gold (494, 462) -> C2S 0x50
            ("click", *inv_xy(3, 1), 0.5),
            ("click", 260, 220, 0.8),
            ("click", 494, 462, 0.5),
            ("type", "10", 0.3),
            ("keys", ["Return"], 0.7),
            ("keys", ["i"], 0.5),
            # Hold Alt_L and click ground label near player feet to pick up dropped item/gold -> C2S 0x16
            ("alt_pickup", 400, 285, 1.0),
            # Open Horadric Cube (inv 0,0,2,2): first remove gcv we placed inside or transmute?
            # Wait: we put gcv into cube above, so move gcv out from cube (0,1) first, then Transmute 3x gcy!
            ("keys", ["i"], 0.6),
            ("rclick", *inv_xy(0, 0, 2, 2), 0.8),
            # Move gcv at cube (0,1) = (198+14, 199+29+14) = (212, 242) back to inv (7,0)
            ("click", 212, 242, 0.5),
            ("click", *inv_xy(7, 0), 0.6),
            # Click Transmute (240, 340) -> C2S 0x4F button 0x18 (3x gcy -> 1x gfy!)
            ("click", 240, 340, 1.0),
            # Close Cube + Inventory via Escape -> C2S 0x4F button 0x17
            ("keys", ["Escape"], 0.7),
            ("shot", "town_inv_end"),
        ],
    ),
    # Kept session 2: Town NPC interact/init/trade/buy/sell/gamble/cancel + waypoint open & cross-act travel.
    "npc_wp": (
        6102,
        [
            ("wait", 2.0),
            # Jamella trade: C2S 0x59, 0x13, 0x2F, 0x38 (action 1); S2C 0x27, 0x28, 0x9C
            ("pilot", ["npc", "jamella", "trade", "--stay"], 120),
            # Buy item on tab 4 (0,0) -> C2S 0x32, S2C 0x2A, 0x1F; sell inv (3,2) -> C2S 0x33, S2C 0x2A
            ("eco", ["buy:4:0,0", "sleep:0.6", "sell:3,2", "sleep:0.6"]),
            ("keys", ["Escape"], 0.8),
            # Jamella gamble -> C2S 0x38 (action 2), buy gamble cell (0,0) -> C2S 0x32/0x37, Escape -> C2S 0x30
            ("pilot", ["npc", "jamella", "gamble", "--stay"], 120),
            ("eco", ["rclick:110,138", "sleep:0.8"]),
            ("keys", ["Escape"], 0.8),
            # Cross-act waypoint travel: Act IV town (103) -> Act I town (1) -> Act V town (109)
            # Exercises C2S 0x13, 0x49, 0x48 and S2C 0x63, 0x05, 0x03, 0x04, 0x07, 0x08, 0x0A, 0x15, 0x51, 0x53, 0x91
            ("pilot", ["npc", "waypoint", "walk"], 90),
            ("pilot", ["wpchain", "--chain", "1,1"], 40),
            ("wait", 1.5),
            ("pilot", ["wpchain", "--chain", "5,1"], 40),
            ("wait", 1.5),
            ("shot", "npc_wp_end"),
        ],
    ),
    # Kept session 3: Cross-act waypoint to Act V Frigid Highlands (5,2), buff & channelled Inferno
    # cast/cancel, Teleport & Nova combat/kills/drops on Eldritch's pack, Town Portal tome cast,
    # return to Act IV Halbu for repairall, and clean Save & Exit (S2C 0x05, 0x06).
    "combat_exit": (
        6103,
        [
            ("wait", 1.5),
            # Buff skills in town? No, cast buffs + Inferno right after arriving in Frigid Highlands!
            # Farm Eldritch at WP 5,2 for 22 s (Teleport + Nova + Energy Shield -> combat, kills, drops!)
            (
                "pilot",
                [
                    "farm",
                    "--wp",
                    "5,2",
                    "--players",
                    "1",
                    "--time",
                    "22",
                    "--nova-key",
                    "F1",
                    "--es-key",
                    "F2",
                    "--es",
                    "15",
                    "--mana-col",
                    "2",
                    "--mana-drink",
                    "0.4",
                ],
                120,
            ),
            # Cast Thunder Storm (F3), Frozen Armor (F4), and channelled Inferno (F6 -> C2S 0x0C/0x0F + C2S 0x12 ClearInfernoState -> S2C 0xA9)
            ("keys", ["F3"], 0.3),
            ("rclick", 430, 280, 0.7),
            ("keys", ["F4"], 0.3),
            ("rclick", 430, 280, 0.7),
            ("keys", ["F6"], 0.3),
            ("rhold", 450, 280, 0.9),
            ("keys", ["F1"], 0.3),
            # Cast Town Portal from Tome of Town Portal at inv (0,2,1,2) -> C2S 0x20, S2C 0x3E (34B), 0x22, 0x51, 0x60, 0x82
            ("keys", ["i"], 0.6),
            ("rclick", *inv_xy(0, 2, 1, 2), 1.2),
            ("keys", ["i"], 0.5),
            # Enter our Town Portal (object class 59) back to Act V Harrogath, then repairall at Larzuk!
            (
                "pilot",
                ["objop", "--obj-cls", "59", "--times", "1", "--no-nova", "--done", "RRESEED", "--time", "25"],
                45,
            ),
            ("wait", 1.5),
            ("pilot", ["npc", "larzuk", "trade", "--stay"], 120),
            ("eco", ["repairall", "sleep:0.7"]),
            ("keys", ["Escape"], 0.8),
            ("shot", "combat_before_exit"),
            # Clean Save and Exit -> queue-0 0x69 -> S2C 0x05 (UnloadDone), S2C 0x06 (GameExit), S2C 0xB0
            ("savexit",),
        ],
    ),
}


def cmd_build() -> int:
    os.makedirs(SAVES, exist_ok=True)
    return subprocess.run(
        [*hr.PY, "tools/d2s.py", "build", EXCEL, RECIPE, BASE, os.path.join(SAVES, CHAR + ".d2s")],
        cwd=ROOT,
    ).returncode


def run_sessions(slot: int, tag: str, run_id: str, names: list[str], dev: bool = False) -> int:
    if slot != 1:
        print("Owner Q2 ruling: Plan 0061 Phase 2 runs on slot 1 only", file=sys.stderr)
        return 2
    save_file = os.path.join(SAVES, CHAR + ".d2s")
    if not os.path.isfile(save_file):
        rc = cmd_build()
        if rc != 0:
            return rc

    log_dir = LOGS_DEV if dev else LOGS_KEPT
    os.makedirs(log_dir, exist_ok=True)
    runname = ("dev-" if dev else "") + run_id
    out = open(os.path.join(log_dir, "%s-s%d.pilot.txt" % (runname, slot)), "a")
    shots = os.path.join("workspace", "logs", "r61p2", "dev") if dev else os.path.join("workspace", "logs", "r61p2")
    os.makedirs(os.path.join(ROOT, shots), exist_ok=True)
    py = [*hr.PY, os.path.join(HERE, "d2pilot.py")]
    status = os.path.join(log_dir, "%s-s%d.status.json" % (runname, slot))
    disp_name = slots_mod.display(slot)
    shot_suffix = slots_mod.suffix(slot)

    def run_case(name: str):
        seed, steps = SESSIONS[name]
        stem = hr.new_stem(log_dir, runname, slot, seed, name)
        log = stem + ".log"
        hr.stop(slot, None, out=out)
        hr.install(slot, tag, out=out)
        drv = hr.launch(
            slot,
            seed,
            log,
            gdb=GDB,
            steps=STEPS,
            after=1800,
            install=(tag, [save_file]),
            out=out,
            stem=stem,
        )
        hr.mark(stem, name, "start", log, "launch seed=%d" % seed)
        r = hr.wait_ready(log, "RDY", 120, proc=drv, tick=lambda: hr.hide_window(slot))
        ok = r == hr.READY and hr.wait_count(log, "PLR", 1, 180, drv)
        hr.mark(stem, name, "ready" if ok else "fail", log, r)
        try:
            if not ok:
                return ("failed", "no PLR (%s)" % r)
            time.sleep(1.5)
            dpy = xdrive.Display(disp_name)
            ox, oy = dpy.origin("Diablo II")
            for step in steps:
                k = step[0]
                if k == "wait":
                    time.sleep(step[1])
                elif k == "keys":
                    for key in step[1]:
                        dpy.key(key)
                        time.sleep(step[2])
                elif k == "type":
                    dpy.type(step[1])
                    time.sleep(step[2])
                elif k == "click":
                    dpy.click(ox + step[1], oy + step[2], button=1, hold=0.15)
                    time.sleep(step[3])
                elif k == "rclick":
                    dpy.click(ox + step[1], oy + step[2], button=3, hold=0.15)
                    time.sleep(step[3])
                elif k == "rhold":
                    dpy.click(ox + step[1], oy + step[2], button=3, hold=float(step[3]))
                    time.sleep(0.4)
                elif k == "shiftkey":
                    dpy.keystate("Shift_L", True)
                    time.sleep(0.08)
                    dpy.key(step[1])
                    time.sleep(0.08)
                    dpy.keystate("Shift_L", False)
                    time.sleep(step[2])
                elif k == "shiftclick":
                    dpy.keystate("Shift_L", True)
                    time.sleep(0.08)
                    dpy.click(ox + step[1], oy + step[2], button=1, hold=0.15)
                    time.sleep(0.08)
                    dpy.keystate("Shift_L", False)
                    time.sleep(step[3])
                elif k == "hover_key":
                    dpy.move(ox + step[1], oy + step[2])
                    time.sleep(0.25)
                    dpy.key(step[3])
                    time.sleep(step[4])
                elif k == "walk_ctrl_toggle":
                    # Click distant walk target, then press & release Control_L mid-stride for C2S 0x53 and 0x54
                    dpy.click(ox + step[1], oy + step[2], button=1, hold=0.12)
                    time.sleep(0.30)
                    dpy.keystate("Control_L", True)
                    time.sleep(0.45)
                    dpy.keystate("Control_L", False)
                    time.sleep(1.2)
                elif k == "alt_pickup":
                    dpy.keystate("Alt_L", True)
                    time.sleep(0.25)
                    dpy.click(ox + step[1], oy + step[2], button=1, hold=0.15)
                    time.sleep(0.15)
                    dpy.keystate("Alt_L", False)
                    time.sleep(step[3])
                elif k == "eco":
                    edrv = eco.Drv(disp_name, 0.25)
                    eco.run(edrv, step[1])
                elif k == "shot":
                    spath = os.path.join(
                        ROOT, shots, "%s-s%d-%s-%s%s.png" % (runname, slot, name, step[1], shot_suffix)
                    )
                    dpy.shot(spath, ox, oy, xdrive.GAME_W, xdrive.GAME_H)
                elif k == "pilot":
                    hr.sh(
                        py + [step[1][0], log, "--slot", str(slot)] + step[1][1:] + ["--shots", shots],
                        step[2],
                        out,
                    )
                elif k == "savexit":
                    dpy.key("Escape")
                    time.sleep(0.7)
                    dpy.click(ox + 400, oy + 262, button=1, hold=0.15)
                    time.sleep(2.5)
                else:
                    raise ValueError(f"unknown step {step!r}")
            hr.mark(stem, name, "end", log, "steps done")
            return ("kept", "log %s" % os.path.basename(log))
        finally:
            hr.stop(slot, drv, out=out)

    try:
        st = hr.batch(names, run_case, status, reruns=0, stage=hr.NO_SHARING)
    finally:
        out.close()
    print(hr.summary(st))
    return 0 if st["done"] and not st["failed"] else 1


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd", choices=["list", "build", "run"])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--slot", type=int, default=1)
    ap.add_argument("--tag", default="r61p2")
    ap.add_argument("--run", default="2026-12-20-netmsg")
    ap.add_argument("--dev", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "list":
        for n, (seed, steps) in SESSIONS.items():
            print(f"{n:12s} seed={seed} steps={len(steps)}")
        return 0
    if a.cmd == "build":
        return cmd_build()
    if not a.names:
        print("specify at least one session name", file=sys.stderr)
        return 2
    return run_sessions(a.slot, a.tag, a.run, a.names, dev=a.dev)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
