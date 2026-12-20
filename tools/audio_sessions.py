#!/usr/bin/env python3
"""Scripted --sound client audio harness runner on slot 1 (Plan 0081 Phase 3).

Built on tools/harness_runner.py (harness-play.md § Runners and the library).
Strictly assigned to slot 1 (--slot 1 only for lane/r81p3) with --sound enabled.
Routes Wine audio to PipeWire null sink `d2_null` (PULSE_SINK=d2_null) and
defensively mutes any Diablo II / wine-preloader sink-input so the host speakers
remain completely silent while DirectSound stays active inside Wine.
Every case runs in a fresh process (stage=hr.NO_SHARING).

Usage:
  python3 -I tools/audio_sessions.py build
  python3 -I tools/audio_sessions.py smoke --slot 1
  python3 -I tools/audio_sessions.py run --slot 1
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import harness_runner as hr  # noqa: E402
import d2pilot  # noqa: E402

EXCEL = ROOT / "workspace/merged/data/global/excel"
BASE_SOR = ROOT / "workspace/samples/d2s-owner/smpsor-l50.d2s"
SAVES_DIR = ROOT / "workspace/scratch/r81p3/saves"
LOGS_DIR = ROOT / "workspace/logs/r81p3"
DEV_DIR = LOGS_DIR / "dev"
SCRATCH_DIR = ROOT / "workspace/scratch/r81p3"
GDB_FILE = "tools/gdb/client-audio.gdb"
STEPS_NORMAL = "tools/gdb/enter-normal.steps"
ASIDE_TAG = "r81p3"
NULL_SINK = "d2_null"
PREFIX_SLOT1 = ROOT / "workspace/wineprefix-1"


def ensure_null_sink() -> None:
    """Ensure the silent PipeWire null sink `d2_null` exists (leaves default sink untouched)."""
    try:
        out = subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True, timeout=5).stdout
        if NULL_SINK not in out:
            subprocess.run(
                ["pactl", "load-module", "module-null-sink", f"sink_name={NULL_SINK}",
                 "sink_properties=device.description=D2NullSink"],
                capture_output=True, text=True, timeout=5,
            )
    except (OSError, subprocess.TimeoutExpired):
        pass


def mute_d2_sink_inputs() -> None:
    """Defensive mute of any Diablo II / wine-preloader sink-input."""
    try:
        out = subprocess.run(["pactl", "list", "sink-inputs"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return
    cur_id = None
    cur_txt = []
    blocks = []
    for ln in out.splitlines():
        m = re.match(r"Sink Input #(\d+)", ln)
        if m:
            if cur_id is not None:
                blocks.append((cur_id, "\n".join(cur_txt)))
            cur_id = m.group(1)
            cur_txt = [ln]
        elif cur_id is not None:
            cur_txt.append(ln)
    if cur_id is not None:
        blocks.append((cur_id, "\n".join(cur_txt)))
    for sid, txt in blocks:
        low = txt.lower()
        if "diablo ii" in low or "wine-preloader" in low or "game.exe" in low:
            subprocess.run(["pactl", "set-sink-input-mute", sid, "1"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)


def get_slot1_dword(name: str, default: int = 0) -> int:
    reg_path = PREFIX_SLOT1 / "user.reg"
    if not reg_path.exists():
        return default
    txt = reg_path.read_text(encoding="latin1")
    m = re.search(rf'"{re.escape(name)}"=dword:([0-9a-fA-F]{{8}})', txt)
    return int(m.group(1), 16) if m else default


def set_slot1_dword(name: str, val: int) -> None:
    """Set a DWORD under Diablo II in slot 1's user.reg."""
    reg_path = PREFIX_SLOT1 / "user.reg"
    if not reg_path.exists():
        return
    txt = reg_path.read_text(encoding="latin1")
    new_line = f'"{name}"=dword:{val:08x}'
    pat = rf'"{re.escape(name)}"=dword:[0-9a-fA-F]{{8}}'
    if re.search(pat, txt):
        txt2 = re.sub(pat, new_line, txt, count=1)
    else:
        hdr = '[Software\\\\Blizzard Entertainment\\\\Diablo II]'
        idx = txt.find(hdr)
        if idx < 0:
            return
        nl = txt.find('\n', idx)
        nl2 = txt.find('\n', nl + 1) if nl >= 0 else -1
        ins = nl2 + 1 if nl2 >= 0 else len(txt)
        txt2 = txt[:ins] + new_line + '\n' + txt[ins:]
    if txt2 != txt:
        reg_path.write_text(txt2, encoding="latin1")


def send_numpad_phrases(slot: int, log: str, keys: tuple[str, ...], out=None) -> None:
    """Send numpad voice phrase keys, toggling Num_Lock once if Xwayland :8 has NumLock off."""
    if not keys:
        return
    before = len(hr.lines(log, "AUPKT3F"))
    xdrive(slot, f"key {keys[0]}", "sleep 0.9", out=out)
    if len(hr.lines(log, "AUPKT3F")) == before:
        xdrive(slot, "key Num_Lock", "sleep 0.25", f"key {keys[0]}", "sleep 1.8", out=out)
    else:
        time.sleep(1.2)
    for kp in keys[1:]:
        xdrive(slot, f"key {kp}", "sleep 2.0", out=out)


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


def build_saves() -> int:
    SAVES_DIR.mkdir(parents=True, exist_ok=True)
    # Build Act I character (AudioSor.d2s) from audio-sor.json
    rec_a1 = ROOT / "tools/d2s_recipes/audio-sor.json"
    rc = subprocess.run(
        [*hr.PY, "tools/d2s.py", "build", str(EXCEL),
         str(rec_a1), str(BASE_SOR), str(SAVES_DIR / "AudioSor.d2s")],
        cwd=ROOT,
    ).returncode
    if rc != 0:
        return rc
    # Build Act IV character (AudioSorA4.d2s) with same gear/skills, starting at Act IV town waypoint
    d = json.loads(rec_a1.read_text())
    d["name"] = "AudioSorA"
    d["difficulty"] = [131, 131, 131]
    d["seed"] = 81302
    rec_a4 = SCRATCH_DIR / "audio-sor-a4.json"
    rec_a4.parent.mkdir(parents=True, exist_ok=True)
    rec_a4.write_text(json.dumps(d, indent=2) + "\n")
    return subprocess.run(
        [*hr.PY, "tools/d2s.py", "build", str(EXCEL),
         str(rec_a4), str(BASE_SOR), str(SAVES_DIR / "AudioSorA.d2s")],
        cwd=ROOT,
    ).returncode


def walk_to_blood_moor(slot: int, log: str, out) -> bool:
    """Walk from Rogue Encampment across the bridge into Blood Moor (Level 2) using CB collision A*."""
    st = d2pilot.LogState(log)
    st.poll()
    if not st.pos:
        return False
    lvl2_rooms = []
    for ln in hr.lines(log, "RL"):
        try:
            d = json.loads(ln.split(" ", 1)[1])
            if d.get("lid") == 2:
                x, y, w, h = d["rect"]
                lvl2_rooms.append((x * 5 + w * 5 // 2, y * 5 + h * 5 // 2))
        except Exception:
            pass
    if not lvl2_rooms:
        return False

    px0, py0, _ = st.pos[:3]
    lvl2_rooms.sort(key=lambda pt: (pt[0] - px0) ** 2 + (pt[1] - py0) ** 2)
    goal = lvl2_rooms[0]
    if out:
        out.write(f"[audio_sessions] walking from {(px0, py0)} toward Blood Moor room {goal}\n")
        out.flush()

    t0 = time.time()
    prev = None
    stuck = 0
    for step in range(45):
        st.poll()
        if not st.pos:
            time.sleep(0.3)
            continue
        px, py, lid = st.pos[:3]
        if lid == 2:
            if out:
                out.write(f"[audio_sessions] entered Blood Moor at {(px, py)} after {step} steps!\n")
                out.flush()
            return True
        if time.time() - t0 > 45:
            break
        if (px, py) == prev:
            stuck += 1
        else:
            stuck = 0
        prev = (px, py)
        tgt = d2pilot.path_near(st, goal, 10, 8)
        if tgt is None:
            dx, dy = goal[0] - px, goal[1] - py
            ang = math.atan2(dy, dx) + (0.7 if stuck % 2 else -0.7) * min(stuck, 2)
            tgt = (int(px + 8 * math.cos(ang)), int(py + 8 * math.sin(ang)))
        dx, dy = tgt[0] - px, tgt[1] - py
        sx = 400 + 16 * (dx - dy)
        sy = 280 + 8 * (dx + dy)
        cx = int(max(70, min(730, sx)))
        cy = int(max(70, min(470, sy)))
        xdrive(slot, f"click {cx} {cy}", "sleep 0.9", out=out)
    st.poll()
    return bool(st.pos and st.pos[2] == 2)


def drive_act1_bm(slot: int, log: str, out):
    """Act I Rogue Encampment NPC speech, numpad 0x3F -> walk into Blood Moor -> combat & music."""
    # Wait for Act I music to start (AUMUS >= 2) + loading door fully open
    hr.wait_count(log, "AUMUS", 2, 30)
    time.sleep(4.5)

    # 1. Numpad voice phrases (C2S 0x3F -> S2C 0x2C -> PlrVoiceEvent -> SoundPlay Priority 255 -> 79 wrap!)
    send_numpad_phrases(slot, log, ("KP_0", "KP_1", "KP_2", "KP_6", "KP_7"), out=out)

    # 2. Talk to Act I town NPCs (greeting mode 0, gossip SpeechSoundFromTblKey, goodbye mode 2 via cancel!)
    hr.wait_count(log, "NPC", 1, 15)
    for npc_name, action, line in (
        ("warriv", "talk", "1"),
        ("warriv", "cancel", "3"),
        ("akara", "talk", "1"),
        ("akara", "cancel", "3"),
    ):
        try:
            rc = pilot(slot, "npc", log, npc_name, action, "--menu-line", line, "--repeat", "1", "--done-wait", "1.5",
                       out=out, timeout=70)
            if out:
                out.write(f"[audio_sessions] npc {npc_name} {action} rc={rc}\n")
                out.flush()
        except subprocess.TimeoutExpired:
            if out:
                out.write(f"[audio_sessions] npc {npc_name} {action} timed out; continuing\n")
                out.flush()
        time.sleep(0.4)

    # 3. Walk out of Rogue Encampment across the bridge into Blood Moor (Level 1 -> Level 2 SoundEnviron boundary!)
    entered_bm = walk_to_blood_moor(slot, log, out)
    if not entered_bm:
        if out:
            out.write("[audio_sessions] Blood Moor walk did not cross gate; walking to WP -> Cold Plains (1,2)\n")
            out.flush()
        wp = d2pilot.waypoint_at(log, 1)
        try:
            pilot(slot, "npc", log, "waypoint", "talk", "--done-wait", "0.5", out=out, timeout=50)
        except subprocess.TimeoutExpired:
            pass
        if wp:
            pilot(slot, "wp", log, "1", "2", "--wp-at", f"{wp[0]},{wp[1]}", out=out, timeout=45)

    # 4. Walk, buff & linger ~7s in Blood Moor / Wilderness (75-tick Song 4673->4679, 125-tick Block, DayEvt 192!)
    xdrive(slot, "key F2", "sleep 0.2", "rhold 460 250 0.25", "sleep 0.4",
           "key F3", "sleep 0.2", "rhold 460 250 0.25", "sleep 0.4", out=out)
    xdrive(slot, "click 540 220", "sleep 1.2", "click 300 320", "sleep 1.2",
           "click 520 350", "sleep 1.2", out=out)
    time.sleep(5.0)

    # 5. Explore & fight monsters (MonSounds Attack/Weapon/Hit/Death/Neutral + wide 2D pan/vol!)
    pilot(slot, "explore", log, "--hops", "12", "--nova", "1", "--nova-key", "F1", out=out, timeout=90)
    xdrive(slot, "key F4", "sleep 0.2", "rhold 660 240 0.25", "sleep 0.4",
           "rhold 140 240 0.25", "sleep 0.5", out=out)
    time.sleep(3.5)
    xdrive(slot, "key F1", "sleep 0.2", "rhold 400 260 1.2", "sleep 1.5", out=out)


def drive_act45_combat(slot: int, log: str, out, smoke: bool = False):
    """Act IV Town (SoundEnv 31, Song 4676, Amb 62) -> ESC menu duck -> Cold Plains (1,2) & Frigid Highlands (5,2) Eldritch brawl."""
    hr.wait_count(log, "AUMUS", 2, 30)
    time.sleep(3.5)

    # 1. ESC pause menu toggle (g_SoundMenuDuck 100 -> 0 -> 100) + numpad phrases in Act IV
    xdrive(slot, "key Escape", "sleep 1.3", "key Escape", "sleep 0.6", out=out)
    send_numpad_phrases(slot, log, ("KP_0", "KP_6") if smoke else ("KP_0", "KP_3", "KP_5", "KP_6", "KP_7"), out=out)

    # 2. Waypoint from Act IV town directly to Act V Frigid Highlands (5, 2)
    #    Crosses SoundEnv 31 (Amb 62, Song 4676) -> SoundEnv 37 (Amb 70/71, Song 4682, DayEvt 72, Mat2=5 snow)!
    pilot(slot, "wp", log, "5", "2", out=out, timeout=45)
    time.sleep(1.2)
    xdrive(slot, "key F2", "sleep 0.2", "rhold 450 260 0.25", "sleep 0.4",
           "key F3", "sleep 0.2", "rhold 450 260 0.25", "sleep 0.4", out=out)
    # Walk on snow/dirt for footsteps (Mat=5 snow!)
    xdrive(slot, "click 420 180", "sleep 1.1", "click 380 180", "sleep 1.1", out=out)

    # 3. Hop north to Eldritch's dense pack (MonSounds Attack/Weapon/Hit/Death/Neutral + 12-slot channel pressure + wide 2D pan/vol!)
    pilot(slot, "hop", log, "0", "-10", out=out, timeout=20)
    time.sleep(0.5)
    pilot(slot, "hop", log, "0", "-10", out=out, timeout=20)
    # Stand briefly so monsters walk up & swing at us (AUMATK Attack/Weapon + AUMNEU Neutral!)
    time.sleep(2.5)
    # Unleash Nova & Fire Balls left/right (AUMHD Hit/Death + wide stereo pan + 2D rolloff + channel contention!)
    xdrive(slot, "key F1", "sleep 0.15", "rhold 400 220 2.0", "sleep 0.5",
           "key F4", "sleep 0.15", "rhold 660 200 0.25", "sleep 0.2",
           "rhold 140 200 0.25", "sleep 0.2",
           "rhold 660 320 0.25", "sleep 0.2",
           "rhold 140 320 0.25", "sleep 0.2",
           "key F1", "sleep 0.15", "rhold 400 220 2.0", "sleep 3.5", out=out)

    # 4. Explore Frigid Highlands (ensures >= 75-tick Song 4682 switch + 125-tick AUMUSBLK + AUENVEVT DayEvt 72!)
    hops = "4" if smoke else "10"
    pilot(slot, "explore", log, "--hops", hops, "--nova", "1", "--nova-key", "F1", out=out, timeout=80)
    time.sleep(2.0)


def run_one(slot: int, out_dir: Path, run_name: str, case: str, seed: int, save_name: str, driver_fn) -> tuple[bool, str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    ensure_null_sink()
    stem = hr.new_stem(str(out_dir), run_name, slot, seed, case)
    log = stem + ".log"
    out_path = SCRATCH_DIR / f"{Path(stem).name}.out"
    save_path = str(SAVES_DIR / save_name)

    env_silent = dict(os.environ, PULSE_SINK=NULL_SINK)

    def _popen_silent(argv, **kw):
        kw["env"] = env_silent
        return subprocess.Popen(argv, **kw)

    def _tick():
        hr.hide_window(slot)
        mute_d2_sink_inputs()

    old_mvol = get_slot1_dword("Music Volume", 0)
    old_res = get_slot1_dword("Resolution", 0)
    set_slot1_dword("Music Volume", 80)  # non-100 Music Volume (80%) for MusicTick + separating AUSPAT music_vol
    set_slot1_dword("Resolution", 1)     # 800x600 required by d2pilot.py
    try:
        with open(out_path, "w") as out:
            hr.install(slot, ASIDE_TAG)
            drv = hr.launch(
                slot, seed, log,
                gdb=GDB_FILE, steps=STEPS_NORMAL, after=600,
                install=(ASIDE_TAG, [save_path]),
                mem_max="4G", extra=("--sound",), out=out, stem=stem,
                popen=_popen_silent,
            )
            r = hr.wait_ready(log, "PLR", 120, proc=drv, tick=_tick)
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
    finally:
        set_slot1_dword("Music Volume", old_mvol)
        set_slot1_dword("Resolution", old_res)
    return ok, note


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("build", "smoke", "run"))
    ap.add_argument("--slot", type=int, default=1)
    args = ap.parse_args()

    if args.cmd == "build":
        sys.exit(build_saves())

    if args.slot != 1:
        print("ERROR: lane/r81p3 is strictly assigned to slot 1 only", file=sys.stderr)
        sys.exit(2)

    rc = build_saves()
    if rc != 0:
        sys.exit(rc)

    if args.cmd == "smoke":
        ok, note = run_one(
            args.slot, DEV_DIR, "dev-smoke-r4", "a45", 81007, "AudioSorA.d2s",
            lambda sl, lg, out: drive_act45_combat(sl, lg, out, smoke=True),
        )
        print(f"SMOKE-R4 ok={ok} {note}")
        sys.exit(0 if ok else 1)

    if args.cmd == "run":
        cases = [
            ("act1-bm",      81101, "AudioSor.d2s",  drive_act1_bm),
            ("act45-combat", 81102, "AudioSorA.d2s", lambda sl, lg, out: drive_act45_combat(sl, lg, out, smoke=False)),
        ]
        by_name = {c[0]: c for c in cases}

        def _run_case(cname: str):
            _, seed, sname, fn = by_name[cname]
            return run_one(args.slot, LOGS_DIR, "r81p3", cname, seed, sname, fn)

        res = hr.batch(
            [c[0] for c in cases],
            _run_case,
            str(LOGS_DIR / "r81p3-s1.status.json"),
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
