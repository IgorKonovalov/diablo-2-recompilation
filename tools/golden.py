#!/usr/bin/env python3
"""Golden traces: seeds, world, drops, DRLG windows and simulation events, as conformance cases (plan 0059 Phases 1-4).

    python3 -I tools/golden.py emit --out SET.jsonl [--run NAME] [--excel DIR] [--drops-per-log N] [--no-verify]
                                    [--chain-check] LOG [LOG ...]                        # observed world + drop cases
    python3 -I tools/golden.py emit --drlg --out SET.jsonl [--run NAME] [--excel DIR] LOG [LOG ...]
                                                                               # observed DRLG windows (outdoor, maze)
    python3 -I tools/golden.py emit --combat|--ai|--frame|--events --out SET.jsonl [--run NAME] [--excel DIR]
                                    [--exe EXE] [--per-log N] LOG [LOG ...]    # observed v2 simulation event cases
    python3 -I tools/golden.py emit --out SET.jsonl --predicted --seeds 4802,100-103 [--diffs 0,1,2] [--exps 0,1]
                                    [--levels 1,57,103] [--excel DIR]                   # predicted cases from the model
    python3 -I tools/golden.py check SET.jsonl [CANDIDATE.jsonl | --model] [--fields PREFIX] [--limit N]
    python3 -I tools/golden.py model SET.jsonl --out CANDIDATE.jsonl [--excel DIR] [--exe EXE]
    python3 -I tools/golden.py digest SET.jsonl          # the set's digest (header identity + canonical case lines)
    python3 -I tools/golden.py digest --value            # sha256 of the canonical JSON on stdin (bulky output values)
    python3 -I tools/golden.py coverage SET              # cases per field pattern and kind, distinct levels/rows reached
    python3 -I tools/golden.py fields                    # every field pattern with its spec step
    python3 -I tools/golden.py sample SET --out S.jsonl [--worlds N] [--drops N] [--drlg N]
                                          [--combat N] [--ai N] [--frame N]    # a small spread subset of a set
    python3 -I tools/golden.py merge A.jsonl B.jsonl ... --out M.jsonl             # sets of one header, joined

Format: docs/formats/golden-trace.md (JSON Lines; line 1 the header, then one case per line). Two kinds, never mixed:
`observed` (expected values read from a kept log of the real game, and reproduced by the reviewed models before the
case is written) and `predicted` (the models alone). Nothing here reads game files except through the reviewed
tools (tools/chain.py gen, tools/tc.py); a case holds seeds, indices, codes, counts and digests, never table rows.

emit observed: per log, one `world` case (the seeds of game creation and of the levels the log created, compared with
  `tools/chain.py gen` from the log's -seed) and one `drop` case per TC_ResolveDrops call (TCR .. TCEND, tools/gdb/
  tc-drops.gdb), each replayed through tools/tc.py with the quality roll modelled; a case that does not reproduce is not
  written and is counted (the exit code is 1). --chain-check also runs `tools/chain.py check` on the logs
  (sub-process; slow) and makes a non-zero exit fatal.
check: a candidate file holds one JSON line per case, {"id": ..., "outputs": {field: value}} (a full case line of a set,
  with "expected", is accepted too: a set checks against itself). Every expected field of every case of the set is
  compared; the report is per field pattern and per case, the exit code 0 only when nothing is missing or different.

Stdlib only. Read-only on game files and logs.
"""
import argparse
import collections
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

ROOT = os.path.dirname(HERE)
DEFAULT_EXCEL = os.path.join(ROOT, "workspace", "merged", "data", "global", "excel")
DEFAULT_EXE = os.path.join(ROOT, "workspace", "install", "app", "game.exe")
VERSION = 1
KINDS = ("observed", "predicted")
SCOPE = "world,drops"
SCOPE_WORDS = (
    ("world", "world"),
    ("drop", "drops"),
    ("drlg", "drlg"),
    ("combat", "combat"),
    ("ai", "ai"),
    ("frame", "frame"),
)


def scope_of(cases, base=""):
    """The header's scope: the case types present, in the fixed order world, drops, drlg (plus a base scope's words)."""
    have = {c["type"] for c in cases}
    have_words = {w for t, w in SCOPE_WORDS if t in have} | {w for w in base.split(",") if w}
    return ",".join(w for _t, w in SCOPE_WORDS if w in have_words)

# field pattern -> (spec step, spec section). A trailing `.<n>` in a name is an index (level id, act number): the
# pattern ends in `.N`. docs/formats/golden-trace.md lists the same table.
FIELDS = collections.OrderedDict([
    ("chain.A1.game_seed", ("A1 game seed Init(N)", "chain#algorithm")),
    ("chain.A1.map_seed", ("A1 map seed N", "chain#algorithm")),
    ("chain.A2.monster_regions_seed", ("A2 game draw 1, Init(low)", "chain#algorithm")),
    ("chain.A3.object_region_seed", ("A3 game draw 2, object-region seed O", "chain#algorithm")),
    ("chain.A3.game_seed_after", ("A3 game seed after draw 2", "chain#algorithm")),
    ("chain.A4.store_seed", ("A4 game draw 3", "chain#algorithm")),
    ("chain.A4.quest_seed", ("A4 game draw 4", "chain#algorithm")),
    ("chain.A4.game_seed_after_creation", ("A4 game seed after draw 4", "chain#algorithm")),
    ("chain.B1.level_seed_base.N", ("B1 levelSeedBase of act N", "chain#algorithm")),
    ("chain.B2.level_seed.N", ("B2 create seed of level N, base + id", "chain#algorithm")),
    ("chain.B2.level_seeds_digest", ("B2 digest of {level id: seed} over every level", "chain#algorithm")),
    ("monsters.pool.mlvl.N", ("monster level of level N", "monsters/pool")),
    ("monsters.pool.den.N", ("monster density of level N", "monsters/pool")),
    ("monsters.pool.uniques.N", ("[min, max] unique count of level N", "monsters/pool")),
    ("monsters.pool.region.N", ("region pool (class ids) of level N", "monsters/pool")),
    ("monsters.pool.digest", ("digest of the pools of every level", "monsters/pool")),
    ("chain.G1.nodrop", ("G1 [NoDrop, total] per roll", "items/tc")),
    ("chain.G1.pick", ("G1 [range, roll] per pick", "items/tc")),
    ("chain.G1.select", ("G1 selected entry index per pick", "items/tc")),
    ("chain.G1.subtc", ("G1 sub-treasure-class ids entered, in order", "items/tc")),
    ("chain.G1.quality", ("G1 quality rolled per item", "items/quality")),
    ("chain.G1.item", ("G1 [base item id, quality, unique/set index] per item", "items/quality")),
    ("chain.G1.count", ("G1 items made", "items/tc")),
    ("chain.G1.end_seed", ("G1 the dying unit's seed at TCEND", "items/tc")),
    ("drlg.outdoor.seed_after", ("outdoor window: the level seed after the window (OD1)", "drlg/outdoor")),
    ("drlg.outdoor.presets_digest", ("outdoor window: digest of the preset anchors [def, x, y, file index, grid0 flags], x and y absolute tiles", "drlg/outdoor")),
    ("drlg.outdoor.preset_count", ("outdoor window: preset anchors made", "drlg/outdoor")),
    ("drlg.outdoor.rooms_digest", ("outdoor window: digest of the out rooms [x, y] (absolute tiles: L.rect.x + 8*cx) in creation order", "drlg/outdoor")),
    ("drlg.outdoor.room_count", ("outdoor window: out rooms made", "drlg/outdoor")),
    ("drlg.maze.seed_after", ("maze window: the level seed after the window (MZ1)", "drlg/maze")),
    ("drlg.maze.rooms_digest", ("maze window: digest of the rooms [x, y, w, h, def, index] relative to the bounding box, in list order (newest first, drlg/maze Outputs)", "drlg/maze")),
    ("drlg.maze.room_count", ("maze window: rooms made", "drlg/maze")),
    ("combat.mas.el_applied", ("MonAttackStats: count of El1..El3 slots applied (0..3)", "combat/damage#e-a-monsters-attack-stats-monattackstats")),
    ("combat.mas.end_seed", ("MonAttackStats: the monster's unit seed at MAS1", "combat/damage#e-a-monsters-attack-stats-monattackstats")),
    ("combat.tohit.ar", ("to-hit: base attack rating before the percent bonus (THV)", "combat/to-hit#a-the-chance-to-hit-combat_tohitroll")),
    ("combat.tohit.def", ("to-hit: defender defense rating (UNIT_GetDefense + stat 33)", "combat/to-hit#b-defence-unit_getdefense")),
    ("combat.tohit.chance", ("to-hit: clamped hit chance c in 5..95 (THR)", "combat/to-hit#a-the-chance-to-hit-combat_tohitroll")),
    ("combat.tohit.roll", ("to-hit: Range(100) draw r on the attacker's seed (THR)", "combat/to-hit#c-the-hit-test-and-the-defence-rolls")),
    ("combat.tohit.hit", ("to-hit: 1 when r < c, else 0", "combat/to-hit#c-the-hit-test-and-the-defence-rolls")),
    ("combat.tohit.attacker_seed", ("to-hit: the attacker's unit seed after the hit roll (THR)", "combat/to-hit#c-the-hit-test-and-the-defence-rolls")),
    ("combat.defence.rolls", ("defence: [[code, chance, roll], ...] over block (1), avoid (2), dodge (4), evade (8), weapon block (16)", "combat/to-hit#c-the-hit-test-and-the-defence-rolls")),
    ("combat.defence.outcome", ("defence: avoiding roll code (0 none, 1, 2, 4, 8, 16)", "combat/to-hit#c-the-hit-test-and-the-defence-rolls")),
    ("combat.defence.defender_seed", ("defence: the defender's unit seed after the defence rolls", "combat/to-hit#c-the-hit-test-and-the-defence-rolls")),
    ("combat.build.phys", ("build: physical damage (256ths) at BD1", "combat/damage#b-the-physical-roll-combat_rollphysical")),
    ("combat.build.elem", ("build: [fire, burn, light, magic, cold, poison] (256ths) at BD1", "combat/damage#c-one-element-combat_rollelemstat-combat_rollrange")),
    ("combat.build.packet_digest", ("build: digest of the 28-dword packet at BD1", "combat/damage#a-combat_builddamage-in-order")),
    ("combat.build.attacker_seed", ("build: the attacker's unit seed at BD1", "combat/damage#a-combat_builddamage-in-order")),
    ("combat.reduce.percent", ("reductions: COMBAT_DamagePercent multiplier P (RDP)", "combat/reductions#a-combat_applyreductions")),
    ("combat.reduce.elem", ("reductions: [phys, fire, light, magic, cold, poison] (256ths) at RD1", "combat/reductions#b-the-rows-g_damageresisttable")),
    ("combat.reduce.absorbed", ("reductions: absorbed life (+0x48, 256ths) at RD1", "combat/reductions#b-the-rows-g_damageresisttable")),
    ("combat.reduce.total", ("reductions: total damage (+0x4C, 256ths) at RD1", "combat/reductions#a-combat_applyreductions")),
    ("combat.reduce.packet_digest", ("reductions: digest of the 28-dword packet at RD1", "combat/reductions#a-combat_applyreductions")),
    ("combat.deliver.cb_life", ("delivery: defender life (256ths) after STATEVENT_CrushingBlow", "combat/delivery#e-the-stat-events-crushing-blow-open-wounds-freeze")),
    ("combat.deliver.ow_bleed", ("delivery: stat-74 delta (<= 0) applied by STATEVENT_OpenWounds, 0 on miss", "combat/delivery#e-the-stat-events-crushing-blow-open-wounds-freeze")),
    ("combat.deliver.leech", ("delivery: [attacker_life, attacker_mana] (256ths) after COMBAT_Leech", "combat/delivery#c-leech-combat_leech")),
    ("combat.deliver.defender_hp", ("delivery: defender life (256ths) at AD1", "combat/delivery#b-delivery-combat_applydamage")),
    ("combat.deliver.attacker_seed", ("delivery: the attacker's (or missile owner's) unit seed at AD1", "combat/delivery#b-delivery-combat_applydamage")),
    ("combat.deliver.defender_seed", ("delivery: the defender's unit seed at AD1", "combat/delivery#b-delivery-combat_applydamage")),
    ("combat.missile.end_seed", ("missile hit: the missile's unit seed at MSX after any knockback draw", "skills/missiles#e-the-hit")),
    ("ai.first.action", ("AI think: first boundary helper code (0 direct return)", "monsters/ai/README#g-the-first-boundary")),
    ("ai.first.seed", ("AI think: the monster's unit seed at the first boundary call (or return)", "monsters/ai/README#a-the-event-kinds-and-their-seeds")),
    ("ai.decision.calls", ("AI catalogue block: [[action, args, seed, [v14, v18, v1c]], ...] over the think's boundary calls", "monsters/ai/catalogue#algorithm")),
    ("ai.decision.call_count", ("AI catalogue block: boundary calls made by the think", "monsters/ai/catalogue#algorithm")),
    ("ai.decision.skills_used", ("AI catalogue block: [[mode, skill_id], ...] passed to MonAiUseSkill / MonAiUseSeqSkill", "skills/dispatch#m-monster-skill-use")),
    ("ai.decision.end_ctl", ("AI catalogue block: [v14, v18, v1c] signed 32-bit AiCtl words at return", "monsters/ai/README#e-the-ai-state-on-the-unit")),
    ("ai.decision.end_c4", ("AI catalogue block: Unit+0xC4 u32 flags at return", "monsters/ai/machinery#b-the-command")),
    ("ai.decision.end_seed", ("AI catalogue block: the monster's unit seed at AIX", "monsters/ai/README#a-the-event-kinds-and-their-seeds")),
    ("frame.tick.end_game_seed", ("frame slice: the game seed after the last frame and its drain", "sim/frame#b-gametick")),
    ("frame.tick.ft1_seeds_digest", ("frame slice: digest of the game seed at FT1 of each frame in order", "sim/frame#b-gametick")),
    ("frame.timers.due", ("frame slice: [t20, d12, u11, s1500] periodic-call frame counts", "sim/frame#i-the-periodic-calls")),
    ("frame.order.ue_count", ("frame slice: unit events (UE0) run", "sim/frame#d-the-unit-events-the-control-the-pass-the-runners")),
    ("frame.order.ranks_digest", ("frame slice: digest of [[frame, rank, type, id, kind], ...] for top-level unit events", "sim/frame#d-the-unit-events-the-control-the-pass-the-runners")),
    ("frame.seeds.chained_entries", ("frame slice: top-level event entries whose seeds handed off unchanged", "sim/frame#k-what-the-frame-windows-test")),
    ("frame.seeds.step_counts", ("frame slice: [own, game, pass, touch_kill, touch_room, touch_combat] LCG steps applied", "sim/frame#j-draws-per-pass-and-the-shared-seeds")),
    ("frame.seeds.missile_init_count", ("frame slice: new missiles whose first UE0 seed is Init(post-step game low)", "skills/missiles#c-the-damage-the-missile-carries")),
    ("frame.seeds.missile_inits_digest", ("frame slice: digest of [[missile id, seed], ...] for newly created Init missiles", "skills/missiles#c-the-damage-the-missile-carries")),
    ("frame.seeds.draw_free_runs", ("frame slice: kind-6 and kind-11 unit events executed with 0 own draws", "sim/frame#f-dispatch-the-event-tables-the-freeze-drop-kinds-6-and-11")),
    ("frame.seeds.kd_drops", ("frame slice: [[unit_ctor_steps, item_ctor_steps], ...] per KD drop segment", "sim/frame#k-what-the-frame-windows-test")),
    ("frame.seeds.unit_exits_digest", ("frame slice: digest of {\"type:id\": seed} for chained units alive at the slice's end", "sim/frame#k-what-the-frame-windows-test")),
])
_PAT = [(re.compile("^" + re.escape(p).replace(r"\.N", r"\.\d+") + "$"), p) for p in FIELDS]


def pattern(field):
    for rx, p in _PAT:
        if rx.match(field):
            return p
    return None


# --- canonical form and digests -------------------------------------------------------------------------------------
def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def value_digest(obj):
    return hashlib.sha256(canon(obj).encode()).hexdigest()


def set_digest(header, cases):
    """The identity of a set: header (version, exe, tables, scope) and every case line, ordered by id."""
    h = hashlib.sha256()
    h.update(canon({k: header.get(k) for k in ("golden", "version", "game_exe_sha256", "tables_digest", "scope")}).encode())
    for c in sorted(cases, key=lambda c: c["id"]):
        h.update(b"\n" + canon(c).encode())
    return h.hexdigest()


def fmt(s):
    return "%08x:%08x" % tuple(s)


def pinned_exe_sha():
    try:
        txt = open(os.path.join(ROOT, "docs", "inventory.md"), errors="replace").read(4000)
        m = re.search(r"\|\s*`game\.exe`\s*\|[^|]*\|\s*\*\*`([0-9a-f]{64})`\*\*", txt)
        return m.group(1) if m else None
    except OSError:
        return None


def tables_digest(excel):
    """sha256 over the sorted "name sha256" lines of the excel directory (the table set the cases were built on)."""
    if not os.path.isdir(excel):
        return None
    lines = []
    for n in sorted(os.listdir(excel)):
        p = os.path.join(excel, n)
        if os.path.isfile(p):
            lines.append("%s %s" % (n.lower(), hashlib.sha256(open(p, "rb").read()).hexdigest()))
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def make_header(excel, name):
    return {"golden": "trace", "version": VERSION, "set": name, "scope": SCOPE,
            "game_exe_sha256": pinned_exe_sha(), "tables_digest": tables_digest(excel),
            "case_kinds": list(KINDS)}


# --- world cases ---------------------------------------------------------------------------------------------------
def world_expected(seed, diff, exp, excel, levels):
    """The model's expected fields for one seed. levels: the level ids to give singly (None: none); the digests always
    cover every level."""
    import chain
    import rng
    g, acts, lv = chain.gen(seed, diff, exp, excel, None)
    out = collections.OrderedDict()
    out["chain.A1.game_seed"] = fmt(g["game_seed"])
    out["chain.A1.map_seed"] = g["map_seed"]
    out["chain.A2.monster_regions_seed"] = fmt(g["monster_regions"])
    out["chain.A3.object_region_seed"] = fmt(g["object_region"])
    s = rng.step(*rng.step(*g["game_seed"]))            # game draws 1 and 2 (rng/seeds step 1, note 7a)
    out["chain.A3.game_seed_after"] = fmt(s)
    out["chain.A4.store_seed"] = fmt(g["store"])
    out["chain.A4.quest_seed"] = fmt(g["quest"])
    out["chain.A4.game_seed_after_creation"] = fmt(g["game_seed_after_creation"])
    for a in acts:
        out["chain.B1.level_seed_base.%d" % a["act"]] = a["levelSeedBase"]
    byid = {r["id"]: r for r in lv}
    out["chain.B2.level_seeds_digest"] = value_digest({str(i): fmt(r["seed"]) for i, r in sorted(byid.items()) if r["seed"]})
    out["monsters.pool.digest"] = value_digest({str(i): [r["mlvl"], r["den"], r["umin"], r["umax"], r["pool"]]
                                                for i, r in sorted(byid.items())})
    for i in (levels or []):
        r = byid.get(i)
        if r is None:
            continue
        if r["seed"]:
            out["chain.B2.level_seed.%d" % i] = fmt(r["seed"])
        out["monsters.pool.mlvl.%d" % i] = r["mlvl"]
        out["monsters.pool.den.%d" % i] = r["den"]
        out["monsters.pool.uniques.%d" % i] = [r["umin"], r["umax"]]
        out["monsters.pool.region.%d" % i] = r["pool"]
    return out


def predicted_cases(seeds, diffs, exps, levels, excel):
    for seed in seeds:
        for diff in diffs:
            for exp in exps:
                yield {"id": "world:p:%d:d%d:e%d" % (seed, diff, exp), "kind": "predicted", "type": "world",
                       "source": {"model": "tools/chain.py gen"},
                       "inputs": {"seed": seed, "difficulty": diff, "expansion": exp, "levels": levels},
                       "expected": world_expected(seed, diff, exp, excel, levels), "quirks": []}


# --- observed cases ------------------------------------------------------------------------------------------------
def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def log_seed(path):
    with open(path, errors="replace") as fh:
        for _ in range(8):
            ln = fh.readline()
            if not ln.startswith("#"):
                break
            m = re.match(r"# d2run seed=(-?\d+)", ln)
            if m:
                return int(m.group(1))
    return None


def read_world_lines(path):
    """GAME, OGC and LC0 lines of a log: the seeds the log itself shows."""
    game = ogc = None
    lc0 = {}
    base = None
    for line in open(path, errors="replace"):
        if line.startswith("GAME "):
            m = re.search(r"seed=([0-9a-f]{8}:[0-9a-f]{8})", line)
            if m and game is None:
                game = m.group(1)
        elif line.startswith("OGC {") and ogc is None:
            try:
                ogc = json.loads(line[4:])
            except ValueError:
                pass
        elif line.startswith("LC0 {"):
            try:
                o = json.loads(line[4:])
            except ValueError:
                continue
            lc0.setdefault(o["id"], o["seed"])
            base = o.get("base", base)
    return game, ogc, lc0, base


def first_diff_exp(path):
    for line in open(path, errors="replace"):
        if line.startswith("TCR "):
            m = re.search(r" diff=(\d+) exp=(\d+)", line)
            if m:
                return int(m.group(1)), int(m.group(2))
    return None, None


def observed_world(path, excel, src):
    """One observed world case, or (None, reason). Observed values are the log's; the model must agree first."""
    import chain
    seed = log_seed(path)
    game, ogc, lc0, base = read_world_lines(path)
    if seed is None or game is None or not lc0:
        return None, "no GAME/LC0 lines or no -seed in the header"
    diff, exp = first_diff_exp(path)
    mod = world_expected(seed, diff or 0, 1 if exp is None else exp, excel, sorted(lc0))
    exp_out = collections.OrderedDict()
    exp_out["chain.A1.game_seed"] = game
    exp_out["chain.A1.map_seed"] = seed
    if ogc:
        exp_out["chain.A3.object_region_seed"] = ogc["os"]
        exp_out["chain.A3.game_seed_after"] = ogc["gs"]
    if base is not None:
        for a in {chain.act_of(i) for i in lc0}:
            exp_out["chain.B1.level_seed_base.%d" % a] = base
    for i, s in sorted(lc0.items()):
        exp_out["chain.B2.level_seed.%d" % i] = s
    for k, v in exp_out.items():
        if mod.get(k) != v:
            return None, "model %r != log %r at %s" % (mod.get(k), v, k)
    return {"id": "world:o:%s" % src["log"], "kind": "observed", "type": "world", "source": src,
            "inputs": {"seed": seed, "difficulty": diff, "expansion": exp, "levels": sorted(lc0)},
            "expected": exp_out, "quirks": []}, None


def _i(v):
    return int(v)


def drop_case(call, k, src):
    """A case from one read_calls entry (TCR .. TCEND): inputs from the TCR line, expected from the events after it."""
    events = [(h, kv) for h, kv in call if not h.startswith("_")]
    tcr = events[0][1]
    inp = collections.OrderedDict()
    inp["tc"] = _i(tcr["tc"])
    inp["ilvl"] = _i(tcr["ilvl"])
    inp["unit_seed"] = tcr["seed"]
    if "gseed" in tcr:                      # older drop loggers (before plan 0048) do not log the game seed
        inp["game_seed"] = tcr["gseed"]
    inp["difficulty"] = _i(tcr["diff"])
    inp["expansion"] = _i(tcr["exp"])
    inp["source_type"] = _i(tcr["stype"])
    inp["source_class"] = _i(tcr["sclass"])
    for k2, n in (("mflags", "monster_flags"), ("nonodrop", "nonodrop"), ("max", "max"), ("fq", "fq"),
                  ("suid", "super_unique"), ("ktype", "killer_type"), ("kclass", "killer_class"), ("g6a", "g6a")):
        if k2 in tcr:
            inp[n] = tcr[k2] if k2 == "mflags" else _i(tcr[k2])
    for h, n in (("PLAYERS", "players"), ("PARTY", "party"), ("CAP", "cap")):
        for hh, kv in events:
            if hh == h:
                inp[n] = _i(kv[n])
    # The killer's magic find (items/quality M1-M4): the loggers print QKMF (the killer's stat 80, read unless the killer is
    # none or of type > 1), QOMF (its owner's, read when MonsterOwner is non-zero) and QMF (the sum the roll uses) between a
    # QIN and its QOUT. Every roll of a call has the same killer, so the values must agree across rolls and QMF must equal
    # QKMF + QOMF; a call that breaks either is refused (ValueError). An input is absent when no roll read it.
    mf = {}
    for h, kv in events[1:]:
        for head, key, name in (("QKMF", "kmf", "killer_mf"), ("QOMF", "omf", "owner_mf")):
            if h == head:
                if mf.setdefault(name, _i(kv[key])) != _i(kv[key]):
                    raise ValueError("%s differs between the rolls of one call" % name)
    group = {}
    for h, kv in events[1:] + [("QIN", {})]:
        if h in ("QIN", "QOUT"):
            if "QMF" in group and "QKMF" in group:
                if _i(group["QKMF"]["kmf"]) + (_i(group["QOMF"]["omf"]) if "QOMF" in group else 0) != _i(group["QMF"]["mf"]):
                    raise ValueError("QMF != QKMF + QOMF")
            group = {}
        elif h in ("QKMF", "QOMF", "QMF"):
            group[h] = kv
    inp.update(mf)
    ex = collections.OrderedDict()
    nodrop, pick, sel, sub, qual, items = [], [], [], [], [], []
    end = None
    for h, kv in events[1:]:
        if h == "NDP":
            nodrop.append([_i(kv["ndp"]), _i(kv["total"])])
        elif h == "PICK":
            pick.append([_i(kv["range"]), _i(kv["roll"])])
        elif h == "SEL":
            sel.append(_i(kv["i"]))
        elif h == "SUB":
            sub.append(_i(kv["tc"]))
        elif h == "QOUT":
            qual.append(_i(kv["q"]))
        elif h == "CPRE":
            items.append([_i(kv["item"]), _i(kv["q"]), _i(kv["uidx"])])
        elif h == "TCEND":
            end = kv
    ex["chain.G1.nodrop"] = nodrop
    ex["chain.G1.pick"] = pick
    ex["chain.G1.select"] = sel
    ex["chain.G1.subtc"] = sub
    ex["chain.G1.quality"] = qual
    ex["chain.G1.item"] = items
    ex["chain.G1.count"] = _i(end["count"])
    ex["chain.G1.end_seed"] = end["seed"]
    return {"id": "drop:o:%s:%d" % (src["log"], k), "kind": "observed", "type": "drop", "source": dict(src, call=k),
            "inputs": inp, "expected": ex, "quirks": []}


def observed_drops(path, src, T, q, verify, limit):
    import tc
    calls = tc.read_calls(path)
    n = bad = 0
    cases = []
    for k, (call0, err) in enumerate(calls):
        if err or not call0 or call0[0][0] != "TCR" or call0[-1][0] != "TCEND":
            bad += 1
            continue
        if verify:
            buf = io.StringIO()
            with redirect_stdout(buf):
                res = tc.replay_calls(T, [(call0, None)], q, False)
            if res[1]:
                bad += 1
                continue
        n += 1
        if limit is None or len(cases) < limit:
            try:
                cases.append(drop_case(call0, k, src))
            except ValueError:
                n -= 1
                bad += 1
    return cases, n, bad


# --- DRLG windows (plans 0022 and 0026) ---------------------------------------------------------------------------
_DRLG = {}


def _drlg_mods(excel):
    """Import the outdoor and maze replayers (their module-level argument parsing reads sys.argv) once."""
    if _DRLG:
        return _DRLG
    root = os.path.dirname(os.path.dirname(os.path.dirname(excel.rstrip("/"))))
    exe = os.path.join(ROOT, "workspace", "install", "app", "game.exe")
    saved = sys.argv
    try:
        sys.argv = ["x", root, exe]
        import drlg
        drlg.load_outdoor(root, exe)
        import outdoor_replay
        sys.argv = ["x", excel.rstrip("/")]
        import maze_replay
    finally:
        sys.argv = saved
    _DRLG.update(drlg=drlg, od=outdoor_replay, mz=maze_replay)
    return _DRLG


def _parse_seed(txt):
    lo, hi = txt.split(":")
    return int(lo, 16), int(hi, 16)


def observed_outdoor(path, excel, src, seen):
    """Observed outdoor-window cases of one log (OD0 .. LI1, tools/outdoor_replay.py): (cases, windows, failed)."""
    m = _drlg_mods(excel)
    od, drlg = m["od"], m["drlg"]
    ms, diff = od.log_meta(path)
    wins, _ev = od.log_windows(path)
    acts = {}
    cases, n, bad = [], 0, 0
    for w in wins:
        lid = w["id"]
        key = (ms, diff, lid, w["seed0"])
        if key in seen:
            continue
        seen.add(key)
        n += 1
        a = drlg.LV[lid]["act"]
        if a not in acts:
            A = od.Act(a, ms, diff)
            od.act_links(A)
            acts[a] = A
        ok, why = od.run_window(acts[a], lid, w)
        if not ok:
            bad += 1
            print("%s: outdoor level %d seed %s not reproduced (%s)" % (src["log"], lid, w["seed0"], why[:100]))
            continue
        presets = [list(it[1:]) for it in w["items"] if it[0] == "P"]
        rooms = [list(it[1:]) for it in w["items"] if it[0] == "R"]
        ex = collections.OrderedDict()
        ex["drlg.outdoor.seed_after"] = w["seed1"]
        ex["drlg.outdoor.presets_digest"] = value_digest(presets)
        ex["drlg.outdoor.preset_count"] = len(presets)
        ex["drlg.outdoor.rooms_digest"] = value_digest(rooms)
        ex["drlg.outdoor.room_count"] = len(rooms)
        cases.append({"id": "drlg:o:outdoor:%d:d%d:l%d:%s" % (ms, diff, lid, w["seed0"].replace(":", "-")),
                      "kind": "observed", "type": "drlg", "source": dict(src, window="OD0"),
                      "inputs": {"generator": "outdoor", "map_seed": ms, "difficulty": diff, "level": lid,
                                 "window_seed": w["seed0"]},
                      "expected": ex, "quirks": []})
    return cases, n, bad


def observed_maze(path, excel, src, seen):
    """Observed maze-window cases of one log (MZ0 .. MZ1, tools/maze_replay.py): (cases, windows, failed, skipped)."""
    m = _drlg_mods(excel)
    mz = m["mz"]
    cases, n, bad, skip = [], 0, 0, 0
    for mz0, mz1 in mz.parse(path):
        lid = mz0["id"]
        key = (lid, mz0["seed"])
        lo, hi = _parse_seed(mz0["seed"])
        L = mz.Level(lid, mz.Seed(lo, hi))
        first = mz.first_room_seed(path, mz0)
        first_txt = "%08x:%08x" % (first.lo, first.hi)     # B1's seed, taken before mz.run steps it (growth steps R0.seed)
        try:
            mz.run(L, first)
        except NotImplementedError:
            skip += 1
            continue
        got = [(R.x, R.y, R.w, R.h, R.d, R.idx) for R in L.rooms]
        exp = [tuple(r[2:8]) for r in mz1["rooms"]]

        def norm(lst):
            mx = min(t[0] for t in lst)
            my = min(t[1] for t in lst)
            return [[t[0] - mx, t[1] - my] + list(t[2:]) for t in lst]
        if "%08x:%08x" % (L.seed.lo, L.seed.hi) != mz1["seed"] or norm(got) != norm(exp):
            n += 1
            bad += 1
            print("%s: maze level %d seed %s not reproduced" % (src["log"], lid, mz0["seed"]))
            continue
        if key in seen:
            continue
        seen.add(key)
        n += 1
        ex = collections.OrderedDict()
        ex["drlg.maze.seed_after"] = mz1["seed"]
        ex["drlg.maze.rooms_digest"] = value_digest(norm(exp))
        ex["drlg.maze.room_count"] = len(exp)
        ms = log_seed(path)
        cases.append({"id": "drlg:o:maze:l%d:%s" % (lid, mz0["seed"].replace(":", "-")),
                      "kind": "observed", "type": "drlg", "source": dict(src, window="MZ0"),
                      "inputs": {"generator": "maze", "map_seed": ms, "level": lid, "window_seed": mz0["seed"],
                                 "first_room_seed": first_txt},
                      "expected": ex, "quirks": []})
    return cases, n, bad, skip


# --- v2 simulation events: combat, ai, frame (plan 0059 Phase 4) ---------------------------------------------------
NO_SHIELD_DEFAULT = (
    "p47h-ass-n-plains", "p47h-ass-n-plains2", "p47h-ass-n-plains3", "p47h-asso-n-plains",
    "p47h-dr-n-plains", "p47h-dr-n-darkwood", "p47h-dr-n-travincal", "p47h-amad-n-idle1", "p47h-amad-n-run",
)
COUNTED_FRAME_WINDOWS = {
    "2026-11-04-frame-s1-5501-town.log": {501, 752, 1375},
    "2026-11-04-frame2-s1-5501-pack1.log": {3486},
    "2026-11-04-frame2-s1-5503-maze1.log": {1897, 7942},
    "2026-11-04-frame2-s1-5505-maze1.log": {7942},
    "2026-11-04-frame2-s1-5507-mazeh.log": {2094},
    "2026-11-04-frame3-s1-5511-packd.log": {1539, 2063},
}
R7_KEYS = (
    "speed", "run_bonus", "arrow.region", "AiNearestPlayer", "MonPlayerBonus",
    "MonsterOwnerRef", "R73.aurastate", "R73.md0e", "R118.cmp", "R118.ctl",
    "R118.flag0x20", "R119.cmp", "R119.flag0x20", "R120.hasskill1",
    "R120.hasskill2", "R120.hasskill3", "R48.act", "R48.quest21",
    "owner.mode", "found.mode",
)
R7_TO_ID = {k: str(i) for i, k in enumerate(R7_KEYS, 1)}
ID_TO_R7 = {str(i): k for i, k in enumerate(R7_KEYS, 1)}
SYM_PTRS = {
    -1: 0x10000, -2: 0x20000, -3: 0x30000, -4: 0x40000,
    -5: 0x50000, -6: 0x60000, -7: 0x70000, -8: 0x80000,
}
REV_SYM_PTRS = {v: k for k, v in SYM_PTRS.items()}
_AI_MAP = {}


def infer_run(path):
    """Attribute a kept event log to its run:<id> record when --run is omitted."""
    b = os.path.basename(path)
    prefixes = (
        ("c37", "run:2026-10-16-combat"),
        ("p47h-", "run:2026-10-20-shortfalls"),
        ("p47b-", "run:2026-10-21-shortfalls2"),
        ("2026-11-03-ai-3-", "run:2026-11-03-ai-3"),
        ("2026-11-03-ai-s2-", "run:2026-11-03-ai"),
        ("2026-11-04-ai-r5-", "run:2026-11-04-ai-r5"),
        ("2026-11-15-ai-tour-1", "run:2026-11-15-ai-tour-1"),
        ("2026-11-16-ai-tour-2", "run:2026-11-16-ai-tour-2"),
        ("2026-11-16-ai-tour-3", "run:2026-11-16-ai-tour-3"),
        ("2026-11-04-frame3-", "run:2026-11-04-frame3"),
        ("2026-11-04-frame2-", "run:2026-11-04-frame2"),
        ("2026-11-04-frame-", "run:2026-11-04-frame"),
    )
    for pref, rid in prefixes:
        if b.startswith(pref):
            return rid
    return None


def detect_event_kind(path):
    """Classify an event log into 'combat', 'ai' or 'frame' from its header or first event line."""
    with open(path, errors="replace") as fh:
        for ln in fh:
            if ln.startswith("# ") and "gdb=" in ln:
                if "combat.gdb" in ln:
                    return "combat"
                if "ai.gdb" in ln:
                    return "ai"
                if "frame.gdb" in ln:
                    return "frame"
            if ln.startswith(("COMBATLOG ", "COMBAT logger", "EV0 ", "MS0 ", "MAS0 ")):
                return "combat"
            if ln.startswith(("AI logger ", "AGM ", "AID ", "AIN ")):
                return "ai"
            if ln.startswith(("Frame logger ", 'RDY {"logger":"frame"', "WIN ", "FT0 ")):
                return "frame"
    return None


def model_combat(inp, T):
    """Pure clean-room combat model (tools/combat.py): expected outputs from `inp` + tables `T` only."""
    import combat
    out = collections.OrderedDict()
    ev = inp["event"]
    diff, exp = inp["difficulty"], inp["expansion"]
    g = {"diff": diff, "exp": exp}
    if ev == "mas":
        s = combat.sd_parse(inp["unit_seed"])
        cls, mode = inp["class_id"], inp["mode"]
        n = 0
        for e in range(3):
            el = T.el(cls, e, diff)
            if not el["mode"] or el["mode"] != mode or not el["pct"]:
                continue
            if el["pct"] < 100:
                r, s = combat.rng_range(s, 100)
                if r >= el["pct"]:
                    continue
            n += 1
            if el["type"] == 10:
                _, s = combat.rng_range(s, 5)
        out["combat.mas.el_applied"] = n
        out["combat.mas.end_seed"] = combat.sd_fmt(s)
        return out

    C = combat.Checker(T)
    au, du = inp["attacker"], inp["defender"]
    a = {"u": 1, "t": au["type"], "c": au["class_id"], "m": au["mode"],
         "f": au["flags"], "c4": au["unit_flags"], "st": au["stats"]}
    d = {"u": 2, "t": du["type"], "c": du["class_id"], "m": du["mode"],
         "f": du["flags"], "c4": du["unit_flags"], "st": du["stats"]}
    sa = combat.sd_parse(au["seed"])
    sd = combat.sd_parse(du["seed"])
    is_mis = (ev == "missile")

    if not is_mis:
        res = 0
        if inp.get("auto_hit"):
            hit, res = True, 1
        else:
            arpct = inp.get("ar_pct", 0)
            defense = C.get_defense(d) + combat.stat(d, 33)
            if a["t"] == 0:
                ar = (combat.stat(a, 2) - 7) * 5 + combat.stat(a, 19) + T.tohitfactor(a["c"])
                pct = combat.stat(a, 119) + arpct + inp.get("mastery_ar_pct", 0)
            else:
                ar = combat.stat(a, 19) + arpct + 5 * combat.stat(a, 2)
                pct = combat.stat(a, 119)
            alvl, dlvl = combat.stat(a, 12), combat.stat(d, 12)
            c = combat.tohit_chance(ar, defense, pct, alvl, dlvl)["c"]
            r, sa = combat.rng_range(sa, 100)
            hit = r < c
            res = 1 if hit else 0
            out["combat.tohit.ar"] = ar
            out["combat.tohit.def"] = defense
            out["combat.tohit.chance"] = c
            out["combat.tohit.roll"] = r
            out["combat.tohit.hit"] = 1 if hit else 0
            out["combat.tohit.attacker_seed"] = combat.sd_fmt(sa)
        use_block = 1
    else:
        sm = combat.sd_parse(inp["missile_seed"])
        if T.missile_kb(inp["missile_id"]) > 0:
            _, sm = combat.rng_range(sm, 100)
        out["combat.missile.end_seed"] = combat.sd_fmt(sm)
        hit = True
        res = 0
        use_block = inp.get("use_block", 1 if combat.pget(inp["packet_in"], combat.F_PHYS) != 0 else 0)

    bits = 0
    if hit:
        rolls = []
        if use_block and inp.get("can_block"):
            if d["t"] == 0:
                b = C.block_formula(d, exp)
                if b > 0 and inp.get("is_moving") and d["m"] != 2:
                    b = combat.tdiv(b, 3)
            elif d["t"] == 1:
                b = min(combat.stat(d, 20), 75) if combat.stat(d, 20) > 0 else 0
            else:
                b = 0
            if b > 0:
                r, sd = combat.rng_range(sd, 100)
                rolls.append([1, b, r])
                if r < b:
                    bits = 1
        if not bits:
            m = d["m"]
            evade_only = (d["t"] == 0 and m in (2, 3)) or (d["t"] != 0 and m in (2, 15))
            if evade_only:
                e = combat.stat(d, 340)
                if e > 0:
                    r, sd = combat.rng_range(sd, 100)
                    rolls.append([8, e, r])
                    if r < e:
                        bits = 8
            else:
                wb = inp.get("weapon_block", 0)
                if wb > 0:
                    r, sd = combat.rng_range(sd, 100)
                    rolls.append([16, wb, r])
                    if r < wb:
                        bits = 16
                if not bits:
                    ch = combat.stat(d, 339 if is_mis else 338)
                    if ch > 0:
                        code = 2 if is_mis else 4
                        r, sd = combat.rng_range(sd, 100)
                        rolls.append([code, ch, r])
                        if r < ch:
                            bits = code
        out["combat.defence.rolls"] = rolls
        out["combat.defence.outcome"] = bits
        out["combat.defence.defender_seed"] = combat.sd_fmt(sd)
        if not is_mis:
            if bits & 2:
                res |= 0x100
            if bits & 4:
                res |= 0x80
            if bits & 16:
                res |= 0x8000
            if bits & 1:
                res |= 0x10
            if bits:
                res &= ~1

    if is_mis and a["t"] == 1 and T.crit(a["c"]):
        sa = combat.step(sa)

    p = None
    if not is_mis and "build" in inp:
        bi = inp["build"]
        p = list(bi["packet_in"])
        src = bi["src_dam"] or 128
        combat.pset(p, combat.F_FLAGS, p[0] | 0x20)
        hire = a["t"] == 1 and a["c"] in combat.HIRE
        if (a["t"] == 0 or hire) and d["t"] == 1:
            ed0 = combat.pget(p, combat.F_ED)
            if T.demon(d["c"]) and combat.stat(a, 121) > 0:
                ed0 += combat.stat(a, 121)
            combat.pset(p, combat.F_ED, ed0)
        if not (p[0] & 1):
            w = bi.get("weapon_class")
            if w is not None:
                two = bool(bi.get("two_handed"))
                mn, mx = (combat.stat(a, 23), combat.stat(a, 24)) if two else (combat.stat(a, 21), combat.stat(a, 22))
                mn, mx = combat.s32(mn << 8), combat.s32(mx << 8)
                wr = T.weapon(w)
            else:
                mn, mx = combat.stat(a, 21), combat.stat(a, 22)
                mn = 1 if mn <= 0 else mn
                mx = 2 if mx <= 1 else mx
                mn, mx = combat.s32(mn << 8), combat.s32(mx << 8)
                wr = None
            add = combat.s32(combat.stat(a, 111) << 8)
            mn, mx, _, _ = combat.phys_bounds(mn, mx, add, 0, 0, 0)
            ed = combat.phys_ed(combat.pget(p, combat.F_ED), combat.stat(a, 25), w is not None,
                                combat.stat(a, 0), combat.stat(a, 2),
                                wr["sb"] if wr else 0, wr["db"] if wr else 0,
                                bi.get("mastery_ed", 0) if w is not None else 0)
            _, _, lo, hi = combat.phys_bounds(mn, mx, 0, ed, combat.stat(a, 18), combat.stat(a, 17))
            v = combat.s32(bi.get("base_phys", 0) + lo)
            if hi > lo:
                r, sa = combat.rng_range(sa, combat.s32(hi - lo))
                v = combat.s32(v + r)
            v = max(v, 0)
            if src != 128:
                v = combat.muldiv(v, src, 128)
            combat.pset(p, combat.F_PHYS, v)
            crit = False
            if bi.get("mastery_crit", 0) > 0:
                r, sa = combat.rng_range(sa, 100)
                crit = r < bi["mastery_crit"]
            if not crit and combat.stat(a, 337) > 0:
                r, sa = combat.rng_range(sa, 100)
                crit = r < combat.stat(a, 337)
            if not crit and combat.stat(a, 141) > 0:
                r, sa = combat.rng_range(sa, 100)
                crit = r < combat.stat(a, 141)
            if crit:
                combat.pset(p, combat.F_PHYS, combat.pget(p, combat.F_PHYS) * 2)
                combat.pset(p, combat.F_RES, combat.pget(p, combat.F_RES) | 0x2000)
        for off, smin, smax, smast in ((combat.F_FIRE, 48, 49, 329), (combat.F_LIGHT, 50, 51, 330),
                                       (combat.F_COLD, 54, 55, 331), (combat.F_MAGIC, 52, 53, 357)):
            v, sa = C.roll_elem(a, sa, combat.pget(p, off), smin, smax, smast)
            if src != 128:
                v = combat.sar7(v * src)
            combat.pset(p, off, v)
        if a["t"] == 1 and not hire:
            for off, flag, smin, smax in ((combat.F_LIFE, 4, 60, 61), (combat.F_MANA, 8, 62, 63),
                                          (combat.F_STAM, 0x10, 64, 65)):
                if p[0] & flag:
                    continue
                v, sa = C.roll_elem(a, sa, combat.pget(p, off), smin, smax, -1)
                combat.pset(p, off, combat.pget(p, off) + combat.sar7(v * src))
        elif a["t"] == 0 or hire:
            if not (p[0] & 4):
                combat.pset(p, combat.F_LIFE, combat.pget(p, combat.F_LIFE) + combat.stat(a, 60))
            if not (p[0] & 8):
                combat.pset(p, combat.F_MANA, combat.pget(p, combat.F_MANA) + combat.stat(a, 62))
            for s_id, fl in ((103, 0x100), (104, 0x200), (106, 0x400)):
                if combat.stat(a, s_id):
                    p[0] |= fl
        s57, s58 = combat.stat(a, 57), combat.stat(a, 58)
        m_p = combat.stat(a, 332) if s58 > 0 else 0
        v, sa = C.roll_range(sa, combat.pget(p, combat.F_POIS), s57, s58, m_p, m_p)
        v = combat.sar7(v * src)
        combat.pset(p, combat.F_POIS, v)
        if v:
            if combat.stat(a, 101) > 0:
                combat.pset(p, combat.F_PLEN, combat.pget(p, combat.F_PLEN) + combat.stat(a, 101))
            else:
                combat.pset(p, combat.F_PLEN, combat.pget(p, combat.F_PLEN) + combat.stat(a, 59))
                if combat.stat(a, 326) > 1:
                    combat.pset(p, combat.F_PLEN, combat.tdiv(combat.pget(p, combat.F_PLEN), combat.stat(a, 326)))
        if combat.pget(p, combat.F_COLD) > 0:
            combat.pset(p, combat.F_CLEN, combat.pget(p, combat.F_CLEN) + combat.sar7(combat.stat(a, 56) * src))
        if combat.pget(p, combat.F_STUN) == 0:
            combat.pset(p, combat.F_STUN, combat.pget(p, combat.F_STUN) + combat.sar7(combat.stat(a, 66) * src))
        b_burn = combat.s32(combat.pget(p, combat.F_BURN) * src + 316)
        r, sa = combat.rng_range(sa, 1)
        b_burn = combat.s32(b_burn + r)
        combat.pset(p, combat.F_BURN, combat.pget(p, combat.F_BURN) + combat.tdiv(max(b_burn, 0), 128))
        if combat.pget(p, combat.F_BLEN) != 0:
            combat.pset(p, combat.F_BLEN, combat.pget(p, combat.F_BLEN) + combat.sar7(combat.stat(a, 315) * src))
        if a["t"] == 1 and T.crit(a["c"]):
            t_s = combat.step(sa)
            sa = t_s
            if (t_s[0] % 100) & 0xFF < T.crit(a["c"]):
                for off in (combat.F_PHYS, combat.F_FIRE, combat.F_LIGHT, combat.F_MAGIC, combat.F_COLD, combat.F_POIS):
                    combat.pset(p, off, combat.pget(p, off) * 2)
                if not (combat.pget(p, 0x60) & 0xF0):
                    combat.pset(p, 0x60, combat.pget(p, 0x60) | 0x10)
        out["combat.build.phys"] = combat.pget(p, combat.F_PHYS)
        out["combat.build.elem"] = [combat.pget(p, o) for o in (
            combat.F_FIRE, combat.F_BURN, combat.F_LIGHT, combat.F_MAGIC, combat.F_COLD, combat.F_POIS)]
        out["combat.build.packet_digest"] = value_digest(p)
        out["combat.build.attacker_seed"] = combat.sd_fmt(sa)

    def apply_reductions(pkt):
        dr = combat.s32(combat.stat(d, 34) << 8)
        if dr > 0 and combat.pget(pkt, combat.F_RATE) > 0:
            dr = combat.muldiv(dr, combat.pget(pkt, combat.F_RATE), 1024)
        mdr = combat.s32(combat.stat(d, 35) << 8)
        if mdr > 0 and combat.pget(pkt, combat.F_RATE) > 0:
            mdr = combat.muldiv(mdr, combat.pget(pkt, combat.F_RATE), 1024)
        P = C.percent(a, d, g)
        if P != 100:
            for row in T.rows:
                if row["scaled"] and combat.pget(pkt, row["off"]) > 0:
                    combat.pset(pkt, row["off"], combat.percent_scale(combat.pget(pkt, row["off"]), P))
        if combat.pget(pkt, combat.F_CLEN) > 0 or combat.pget(pkt, combat.F_FLEN) > 0:
            if combat.stat(d, 153):
                combat.pset(pkt, combat.F_CLEN, 0)
                combat.pset(pkt, combat.F_FLEN, 0)
            elif combat.stat(d, 118):
                combat.pset(pkt, combat.F_CLEN, combat.tdiv(combat.pget(pkt, combat.F_CLEN), 2))
                combat.pset(pkt, combat.F_FLEN, combat.tdiv(combat.pget(pkt, combat.F_FLEN), 2))
        flags = pkt[0]
        if d["t"] == 1:
            und, dem = T.undead(d["c"]), T.demon(d["c"])
            bypass = (und and flags & 0x100) or (dem and flags & 0x200) or (not und and not dem and flags & 0x400)
        else:
            bypass = bool(flags & 0x400)
        C.reduce(a, d, pkt, g, bool(bypass), [0, dr, mdr], [])
        a_mon = a["t"] == 1 and a["c"] not in combat.HIRE
        tot = sum(combat.pget(pkt, o) for o in (
            combat.F_PHYS, combat.F_FIRE, combat.F_LIGHT, combat.F_MAGIC, combat.F_COLD, combat.F_POIS))
        if a_mon:
            tot += combat.pget(pkt, combat.F_LIFE)
        combat.pset(pkt, combat.F_TOTAL, tot)
        out["combat.reduce.percent"] = P
        out["combat.reduce.elem"] = [combat.pget(pkt, o) for o in (
            combat.F_PHYS, combat.F_FIRE, combat.F_LIGHT, combat.F_MAGIC, combat.F_COLD, combat.F_POIS)]
        out["combat.reduce.absorbed"] = combat.pget(pkt, combat.F_ABS)
        out["combat.reduce.total"] = combat.pget(pkt, combat.F_TOTAL)
        out["combat.reduce.packet_digest"] = value_digest(pkt)

    if not is_mis and (res & 1) and (p is not None or "packet_in" in inp):
        if p is None:
            p = list(inp["packet_in"])
        apply_reductions(p)
        tot0 = sum(combat.pget(p, o) for o in (
            combat.F_PHYS, combat.F_FIRE, combat.F_LIGHT, combat.F_MAGIC, combat.F_COLD, combat.F_POIS))
        if a["t"] == 1:
            tot0 += combat.pget(p, combat.F_LIFE)
        if (tot0 & ~0xFF) > (combat.stat(d, 6) & ~0xFF):
            p[1] |= 2

    if "deliver" in inp:
        dlv = inp["deliver"]
        la, ld = list(dlv["attacker_life"]), list(dlv["defender_life"])
        if is_mis:
            p = list(inp["packet_in"])
        else:
            p[0] = 0x20
        dead = bool((d["c4"] >> 16) & 1) or d["t"] not in (0, 1) or d["m"] in ((0, 17) if d["t"] == 0 else (0, 12))
        if dead:
            out["combat.deliver.defender_hp"] = ld[0]
            out["combat.deliver.attacker_seed"] = combat.sd_fmt(sa)
            out["combat.deliver.defender_seed"] = combat.sd_fmt(sd)
            return out
        if is_mis:
            apply_reductions(p)
        ev_code = 6 if is_mis else 5
        for h_id in dlv.get("handlers", ()):
            if h_id == 15:
                c = combat.stat(a, 136)
                hp = ld[0]
                if c > 0:
                    r, sa = combat.rng_range(sa, 100)
                    if r < c:
                        if d["t"] == 0 or d["c"] in combat.HIRE:
                            k = 10
                        else:
                            k = 8 if (T.boss(d["c"]) or (d["f"] & 2)) else 4
                            n_pl = max(combat.stat(d, 100), 1)
                            pct = T.hp_pct[n_pl] if n_pl < 9 else (n_pl - 2) * 50
                            if pct:
                                k += combat.muldiv(k, pct, 100)
                        if ev_code == 6:
                            k *= 2
                        cb = combat.tdiv(hp, k)
                        r36 = min(combat.stat(d, 36), 100)
                        if r36 > 0:
                            cb = combat.s32(cb - combat.muldiv(cb, r36, 100))
                        hp = max(hp - cb, 0)
                ld[0] = hp
                out["combat.deliver.cb_life"] = hp
            elif h_id == 16:
                c = combat.stat(a, 135)
                bleed = 0
                if c > 0:
                    r, sa = combat.rng_range(sa, 100)
                    if r < c:
                        L = max(combat.stat(a, 12), 1)
                        t_ow = (9, 18, 27, 36, 45)
                        if L <= 1:
                            band = 0
                        elif L <= 15:
                            band = (L - 1) * t_ow[0]
                        elif L <= 30:
                            band = 14 * t_ow[0] + (L - 15) * t_ow[1]
                        elif L <= 45:
                            band = 14 * t_ow[0] + 15 * t_ow[1] + (L - 30) * t_ow[2]
                        elif L <= 60:
                            band = 14 * t_ow[0] + 15 * (t_ow[1] + t_ow[2]) + (L - 45) * t_ow[3]
                        else:
                            band = 14 * t_ow[0] + 15 * (t_ow[1] + t_ow[2] + t_ow[3]) + (L - 60) * t_ow[4]
                        dmg = band + 40
                        if d["t"] == 0:
                            dmg = combat.tdiv(dmg, 4)
                            if ev_code == 6:
                                dmg = combat.tdiv(dmg, 2)
                        elif d["t"] == 1 and (d["f"] & 0xC):
                            dmg = combat.tdiv(dmg, 2)
                        bleed = -dmg
                out["combat.deliver.ow_bleed"] = bleed
        if combat.pget(p, combat.F_PHYS) >= ld[0]:
            combat.pset(p, combat.F_PHYS, ld[0])
        life, mana = combat.pget(p, combat.F_LIFE), combat.pget(p, combat.F_MANA)
        if life != 0 or mana != 0:
            D = 100 if d["t"] != 1 else T.drain(d["c"], diff)
            if D > 0:
                life, mana = combat.s32(life << 6), combat.s32(mana << 6)
                if a["t"] == 0:
                    ls, ms_d = T.dl32(diff, 0x28), T.dl32(diff, 0x2C)
                    if ls:
                        life = combat.tdiv(life, ls)
                    if ms_d:
                        mana = combat.tdiv(mana, ms_d)
                combat.pset(p, combat.F_LIFE, life)
                combat.pset(p, combat.F_MANA, mana)
                hire = a["t"] == 1 and a["c"] in combat.HIRE
                if a["t"] == 0 or hire:
                    phys = combat.pget(p, combat.F_PHYS)
                    if phys > 0:
                        did_mana = False
                        if mana:
                            m_v = combat.muldiv(phys, mana, 100)
                            if D != 100:
                                m_v = combat.muldiv(m_v, D, 100)
                            m_v = combat.tdiv(m_v, 64)
                            la[2] = min(la[2] + m_v, la[3]) if m_v > 0 else la[2] + m_v
                            did_mana = True
                        if life:
                            l_v = combat.muldiv(phys, life, 100)
                            if D != 100:
                                l_v = combat.muldiv(l_v, D, 100)
                            l_v = combat.tdiv(l_v, 64)
                            la[0] = min(la[0] + l_v, la[1]) if l_v > 0 else la[0] + l_v
                            if did_mana:
                                _, sa = combat.rng_range(sa, 2)
                else:
                    lf, mf_v = combat.tdiv(life, 64), combat.tdiv(mana, 64)
                    combat.pset(p, combat.F_LIFE, lf)
                    combat.pset(p, combat.F_MANA, mf_v)
                    dm, ds = dlv.get("def_mana_stam", [combat.stat(d, 8), combat.stat(d, 10)])
                    gain = min(lf, combat.pget(p, combat.F_PHYS)) + min(mf_v, dm) + min(combat.pget(p, combat.F_STAM), ds)
                    if gain:
                        if D != 100:
                            gain = combat.muldiv(gain, D, 100)
                        room = la[1] - la[0]
                        if gain >= room:
                            gain = room
                        if gain > 0:
                            la[0] += gain
        out["combat.deliver.leech"] = [la[0], la[2]]
        if combat.pget(p, combat.F_ABS) > 0:
            ld[0] = min(ld[0] + combat.pget(p, combat.F_ABS), ld[1]) if ld[0] < ld[1] else ld[0]
        tot = combat.pget(p, combat.F_TOTAL)
        if tot > 0:
            v = ld[0] - tot
            ld[0] = 0 if v < 256 else v
        if combat.pget(p, combat.F_STUN) > 0 and d["t"] == 1 and (d["f"] & 8):
            _, sa = combat.rng_range(sa, 100)
        if combat.pget(p, combat.F_CLEN) > 0:
            ce = T.coldeffect(d["c"], diff) if d["t"] == 1 else -50
            if ce != 0:
                _, sd = combat.rng_range(sd, 100)
        out["combat.deliver.defender_hp"] = ld[0]
        out["combat.deliver.attacker_seed"] = combat.sd_fmt(sa)
        out["combat.deliver.defender_seed"] = combat.sd_fmt(sd)
    return out


def observed_combat(path, src, T, no_shield_logs=NO_SHIELD_DEFAULT, limit=None):
    """Observed combat cases of one log (EV0..AD1/EVX, MS0..AD1/MSX, MAS0..MAS1): (cases, reproduced, failed)."""
    import combat
    base = os.path.basename(path)
    stem = base[:-4] if base.endswith(".log") else base
    no_shield_here = stem in {n[:-4] if n.endswith(".log") else n for n in no_shield_logs}
    C = combat.Checker(T, False, (), no_shield_logs)
    C.run(path)
    if C.mism:
        return [], 0, len(C.mism)

    lines = []
    with open(path, errors="replace") as fh:
        for no, ln in enumerate(fh, 1):
            tag, _, rest = ln.partition(" ")
            if tag in combat.TAGS:
                try:
                    lines.append((tag, json.loads(rest), no))
                except ValueError:
                    pass
    evs = []
    k, n_ln = 0, len(lines)
    while k < n_ln:
        tag = lines[k][0]
        if tag in ("EV0", "MS0"):
            end = "EVX" if tag == "EV0" else "MSX"
            j, body, ok = k + 1, [], False
            while j < n_ln:
                t = lines[j][0]
                if t == end:
                    body.append(lines[j][:2])
                    ok = True
                    break
                if t in ("EV0", "MS0"):
                    break
                if t != "RGN":
                    body.append(lines[j][:2])
                j += 1
            head = lines[k][1]
            inner, rest_ = [], []
            q = 0
            while q < len(body):
                if body[q][0] == "MAS0" and q + 1 < len(body) and body[q + 1][0] == "MAS1":
                    inner.append(("mas", body[q][1], [body[q + 1]], True))
                    if (head.get("a") or {}).get("u") == body[q][1]["u"]["u"]:
                        rest_.append(("MASA", None))
                    q += 2
                    continue
                if body[q][0] not in ("MAS0", "MAS1"):
                    rest_.append(body[q])
                q += 1
            rest_ = C.own_lines(head, rest_)
            evs.append((head["k"], head, rest_, ok))
            evs.extend(inner)
            k = j + 1 if ok else j
            continue
        if tag == "MAS0":
            j = k + 1
            while j < n_ln and lines[j][0] != "MAS1" and j < k + 4:
                j += 1
            if j < n_ln and lines[j][0] == "MAS1":
                evs.append(("mas", lines[k][1], [lines[j][:2]], True))
                k = j + 1
                continue
        k += 1

    cases, n_rep, bad = [], 0, 0
    role_map = {"pa": 0, "ma": 1, "ha": 2, "md": 3, "pm": 4}
    lab_code = {"block": 1, "avoid": 2, "dodge": 4, "evade": 8, "wblock": 16}
    for idx, (kind, head, body, ok) in enumerate(evs):
        if not ok or any(t in ("PRG", "MASA") for t, _ in body):
            continue
        if kind == "mas":
            u = head["u"]
            g = head["g"] or {"diff": 0}
            inp = collections.OrderedDict([
                ("event", "mas"),
                ("frame", g.get("frame", 0)),
                ("difficulty", g.get("diff", 0)),
                ("expansion", g.get("exp", 1)),
                ("class_id", u["c"]),
                ("mode", head["mode"]),
                ("unit_seed", u["s"]),
            ])
            mod_out = model_combat(inp, T)
            if mod_out["combat.mas.end_seed"] != body[-1][1]["s"]:
                bad += 1
                continue
            n_rep += 1
            if limit is None or len(cases) < limit:
                cases.append({"id": "combat:o:%s:%d" % (src["log"], idx), "kind": "observed", "type": "combat",
                              "source": dict(src, event=idx), "inputs": inp, "expected": mod_out, "quirks": []})
            continue

        is_mis = kind in ("md", "pm")
        a = head["o"] if is_mis else head["a"]
        d = head["d"]
        g = head["g"]
        if "c4" not in a or "c4" not in d:
            continue
        if not is_mis:
            exit_line = next((x for t, x in body if t == "EVX"), None)
            if not exit_line or exit_line["fr"] != g["frame"]:
                continue
            if any(t == "AD0" and x["fr"] != g["frame"] for t, x in body):
                continue
            if any(t == "BD0" for t, _ in body) and head.get("ret") not in combat.PLAIN_RETS:
                continue
            if a["t"] == 0 and any(combat.stat(a, s) for s in (115, 116, 120, 123, 124)):
                continue
            if any(k2.startswith("180:") for k2 in (a.get("st") or {})):
                continue
        else:
            exit_line = next((x for t, x in body if t == "MSX"), None)
            if not exit_line:
                continue

        ad0_i = next((i for i, (t, _) in enumerate(body) if t == "AD0"), None)
        ad1_i = next((i for i, (t, _) in enumerate(body) if t == "AD1"), None)
        if (ad0_i is None) != (ad1_i is None):
            continue
        pre_ad = body[:ad0_i] if ad0_i is not None else body
        in_ad = body[ad0_i:ad1_i + 1] if ad0_i is not None else []
        if any(t in ("EVH", "EVR", "MH0") for t, _ in pre_ad) or any(t == "MH0" for t, _ in in_ad):
            continue
        bad_evh = False
        handlers = []
        q = 1
        while q < len(in_ad) - 1:
            t, x = in_ad[q]
            if t == "EVH":
                if x["u"] != a["u"] or x["fn"] not in (combat.FN_CB, combat.FN_OW):
                    bad_evh = True
                    break
                nxt = q + 1
                if nxt < len(in_ad) and in_ad[nxt][0] == "STA" and x["fn"] == combat.FN_OW:
                    nxt += 1
                if nxt >= len(in_ad) or in_ad[nxt][0] != "EVR":
                    bad_evh = True
                    break
                handlers.append(15 if x["fn"] == combat.FN_CB else 16)
                q = nxt + 1
            else:
                q += 1
        if bad_evh:
            continue
        if any(t == "DRR" and is_mis and not any(t2 == "DRB" for t2, _ in pre_ad) and x.get("lab") == "block"
               for t, x in pre_ad):
            continue

        sa_in = head["so"] if is_mis else a["s"]
        sd_in = head["sd"] if is_mis else d["s"]
        inp = collections.OrderedDict([
            ("event", "missile" if is_mis else "melee"),
            ("role", role_map[kind]),
            ("frame", g["frame"]),
            ("difficulty", g["diff"]),
            ("expansion", g["exp"]),
            ("attacker", {
                "type": a["t"], "class_id": a["c"], "mode": a.get("m", 0),
                "flags": a.get("f", 0) or 0, "unit_flags": a["c4"],
                "seed": sa_in, "stats": a.get("st") or {},
            }),
            ("defender", {
                "type": d["t"], "class_id": d["c"], "mode": d["m"],
                "flags": d.get("f", 0) or 0, "unit_flags": d["c4"],
                "seed": sd_in, "stats": d.get("st") or {},
            }),
        ])
        exp_obs = collections.OrderedDict()
        if not is_mis:
            arpct = head.get("arPct", 0)
            if arpct:
                inp["ar_pct"] = arpct
            thr = next((x for t, x in pre_ad if t == "THR"), None)
            thv = next((x for t, x in pre_ad if t == "THV"), None)
            if thr is not None:
                if a["t"] == 0 and thv is not None:
                    m_ar = thv["pct"] - (combat.stat(a, 119) + arpct)
                    if m_ar:
                        inp["mastery_ar_pct"] = m_ar
                exp_obs["combat.tohit.ar"] = thv["ar"]
                exp_obs["combat.tohit.def"] = thv["def"]
                exp_obs["combat.tohit.chance"] = thr["c"]
                exp_obs["combat.tohit.roll"] = thr["r"]
                exp_obs["combat.tohit.hit"] = 1 if thr["r"] < thr["c"] else 0
                exp_obs["combat.tohit.attacker_seed"] = thr["sa"]
            elif d["t"] == 0 and d["m"] == 3 and any(t == "DRB" for t, _ in pre_ad):
                inp["auto_hit"] = 1
            else:
                continue
        else:
            inp["missile_id"] = head["mrec"]
            inp["missile_seed"] = head["sm"]
            p_ms0, _ = combat.pk(head["p"])
            p_ad0 = combat.pk(in_ad[0][1]["p"])[0] if ad0_i is not None else p_ms0
            inp["packet_in"] = p_ad0
            if (combat.pget(p_ms0, combat.F_PHYS) != 0) != (combat.pget(p_ad0, combat.F_PHYS) != 0):
                inp["use_block"] = 1 if combat.pget(p_ms0, combat.F_PHYS) != 0 else 0
            exp_obs["combat.missile.end_seed"] = exit_line["sm"]

        ran_def = is_mis or inp.get("auto_hit") == 1 or (exp_obs.get("combat.tohit.hit") == 1)
        if ran_def:
            drb = next((x for t, x in pre_ad if t == "DRB"), None)
            drm = next((x for t, x in pre_ad if t == "DRM"), None)
            wbc = next((x for t, x in pre_ad if t == "WBC"), None)
            wbs = next((x for t, x in pre_ad if t == "WBS"), None)
            if drb is not None:
                if d["t"] == 0:
                    sh = (0 if drb["sh"] == 0 else 1) if drb.get("sh") is not None else (0 if no_shield_here else 1)
                    if sh:
                        inp["can_block"] = 1
                elif drb["b"] > 0:
                    inp["can_block"] = 1
            if drm is not None and drm["mv"]:
                inp["is_moving"] = 1
            if wbc is not None and wbc["wb"] > 0 and wbs is not None and wbs["v"] == 13:
                inp["weapon_block"] = wbc["wb"]
            drrs = [[lab_code[x["lab"]], x["ch"], x["r"]] for t, x in pre_ad if t == "DRR"]
            out_bit = 0
            for code, ch, r in drrs:
                if r < ch:
                    out_bit = code
                    break
            d_seed_after = next((x["s"] for t, x in reversed(pre_ad) if t == "DRR"), sd_in)
            exp_obs["combat.defence.rolls"] = drrs
            exp_obs["combat.defence.outcome"] = out_bit
            exp_obs["combat.defence.defender_seed"] = d_seed_after

        bd0 = next((x for t, x in pre_ad if t == "BD0"), None)
        bd1 = next((x for t, x in pre_ad if t == "BD1"), None)
        if bd0 is not None and bd1 is not None:
            rpe = next((x for t, x in pre_ad if t == "RPE"), None)
            rpt = next((x for t, x in pre_ad if t == "RPT"), None)
            rpm = next((x for t, x in pre_ad if t == "RPM"), None)
            bdc = next((x for t, x in pre_ad if t == "BDC"), None)
            bp0, _ = combat.pk(bd0["p"])
            if (combat.pget(bp0, 0x64) >> 8) & 0xFF:
                continue
            b_inp = {"packet_in": bp0, "src_dam": bd0["src"] or 128, "no_crit": bd0["crit"]}
            if rpe is not None:
                b_inp["weapon_class"] = rpe["w"]
                b_inp["base_phys"] = rpe["phys"]
                if rpt is not None and rpt["v"] == 2:
                    b_inp["two_handed"] = 1
                if rpm is not None:
                    b_inp["mastery_ed"] = rpm["v"]
            if bdc is not None:
                b_inp["mastery_crit"] = bdc["v"]
            inp["build"] = b_inp
            bp1, _ = combat.pk(bd1["p"])
            exp_obs["combat.build.phys"] = combat.pget(bp1, combat.F_PHYS)
            exp_obs["combat.build.elem"] = [combat.pget(bp1, o) for o in (
                combat.F_FIRE, combat.F_BURN, combat.F_LIGHT, combat.F_MAGIC, combat.F_COLD, combat.F_POIS)]
            exp_obs["combat.build.packet_digest"] = value_digest(bp1)
            exp_obs["combat.build.attacker_seed"] = bd1["sa"]

        rd_src = in_ad if is_mis else pre_ad
        rd0 = next((x for t, x in rd_src if t == "RD0"), None)
        rdp = next((x for t, x in rd_src if t == "RDP"), None)
        rd1 = next((x for t, x in rd_src if t == "RD1"), None)
        if rd0 is not None and rd1 is not None:
            if not is_mis and "build" not in inp:
                inp["packet_in"], _ = combat.pk(rd0["p"])
            rp1, _ = combat.pk(rd1["p"])
            exp_obs["combat.reduce.percent"] = rdp["P"]
            exp_obs["combat.reduce.elem"] = [combat.pget(rp1, o) for o in (
                combat.F_PHYS, combat.F_FIRE, combat.F_LIGHT, combat.F_MAGIC, combat.F_COLD, combat.F_POIS)]
            exp_obs["combat.reduce.absorbed"] = combat.pget(rp1, combat.F_ABS)
            exp_obs["combat.reduce.total"] = combat.pget(rp1, combat.F_TOTAL)
            exp_obs["combat.reduce.packet_digest"] = value_digest(rp1)

        if ad0_i is not None:
            ad0 = in_ad[0][1]
            ad1 = in_ad[-1][1]
            ap0, _ = combat.pk(ad0["p"])
            if combat.pget(ap0, combat.F_FLEN) > 0:
                continue
            deliv = {"attacker_life": list(ad0["la"]), "defender_life": list(ad0["ld"]), "handlers": handlers}
            le1 = next((x for t, x in in_ad if t == "LE1"), None)
            if le1 is not None and "ld" in le1:
                deliv["def_mana_stam"] = [le1["ld"][2], le1["ld"][4]]
            inp["deliver"] = deliv
            q = 1
            while q < len(in_ad) - 1:
                t, x = in_ad[q]
                if t == "EVH" and x["fn"] == combat.FN_CB:
                    exp_obs["combat.deliver.cb_life"] = in_ad[q + 1][1]["lo"][0]
                    q += 2
                elif t == "EVH" and x["fn"] == combat.FN_OW:
                    if in_ad[q + 1][0] == "STA":
                        exp_obs["combat.deliver.ow_bleed"] = in_ad[q + 1][1]["val"]
                        q += 3
                    else:
                        exp_obs["combat.deliver.ow_bleed"] = 0
                        q += 2
                else:
                    q += 1
            dead_obs = bool((d["c4"] >> 16) & 1) or d["t"] not in (0, 1) or d["m"] in (
                (0, 17) if d["t"] == 0 else (0, 12))
            if not dead_obs:
                la_obs = le1["la"] if le1 is not None else ad0["la"]
                exp_obs["combat.deliver.leech"] = [la_obs[0], la_obs[2]]
            exp_obs["combat.deliver.defender_hp"] = ad1["ld"][0]
            exp_obs["combat.deliver.attacker_seed"] = ad1["sa"]
            exp_obs["combat.deliver.defender_seed"] = ad1["sd"]

        mod_out = model_combat(inp, T)
        if canon(mod_out) != canon(exp_obs):
            if a["t"] == 1 and ad0_i is not None and (
                    mod_out.get("combat.deliver.attacker_seed") != exp_obs.get("combat.deliver.attacker_seed")):
                continue  # pre-r6 logger without MH0 for MonOnHitSkill
            bad += 1
            continue
        n_rep += 1
        if limit is None or len(cases) < limit:
            cases.append({"id": "combat:o:%s:%d" % (src["log"], idx), "kind": "observed", "type": "combat",
                          "source": dict(src, event=idx), "inputs": inp, "expected": exp_obs, "quirks": []})
    return cases, n_rep, bad


def ai_action_maps():
    """1-to-1 integer codes for every AI boundary callee in ai_model_check.CONV and ai.py OBSERVE/HAND_OBS."""
    if _AI_MAP:
        return _AI_MAP["to_code"], _AI_MAP["to_addr"]
    import ai
    import ai_model_check as amc
    mods = ai.load_mods()
    addrs = {}
    for nm, tup in amc.CONV.items():
        addrs.setdefault(tup[0], nm)
    for mn in ai.MODS:
        for fn in mods[mn].OBSERVE:
            addrs.setdefault(fn, "fn_%08x" % fn)
    for obs in ai.HAND_OBS.values():
        for fn in obs:
            addrs.setdefault(fn, "fn_%08x" % fn)
    to_code = {}
    to_addr = {0: (0, "return")}
    for idx, addr in enumerate(sorted(addrs), 1):
        to_code[addr] = idx
        to_addr[idx] = (addr, addrs[addr])
    _AI_MAP["to_code"], _AI_MAP["to_addr"] = to_code, to_addr
    return to_code, to_addr


class AiTables:
    def __init__(self, excel=DEFAULT_EXCEL, exe=DEFAULT_EXE):
        import struct
        import ai_model_check as amc
        import drlg
        from excel_bin import find_file, read_bin
        self.ms = read_bin(find_file(excel, "monstats", ".bin"))[0]
        self.ai_tbl = [struct.unpack("<4I", drlg.exe_read(exe, 0x0073CA18 + 16 * i, 16)) for i in range(148)]
        self.st_tbl = [struct.unpack("<4I", drlg.exe_read(exe, 0x0073D358 + 16 * i, 16)) for i in range(18)]
        real_names = [n for n in amc.MODELS if n not in ("R23x", "R78y", "R79x", "NOTES", "S13")]
        self.ths = collections.defaultdict(list)
        for n in real_names:
            self.ths[amc.MODELS[n][0]].append(n)

    def think_addr(self, ai_row, state, alt):
        r = self.st_tbl[state] if state > 0 else self.ai_tbl[ai_row]
        return r[3 if alt else 2]

    def aip_hex(self, cls):
        return self.ms[cls][0x56:0x56 + 48].hex()

    def sk_hex(self, cls):
        return self.ms[cls][0x170:0x170 + 24].hex()

    def ms_count(self):
        return len(self.ms)


def _encode_ptr(val, ptr_map, dyn_map):
    if isinstance(val, int):
        u = val & 0xFFFFFFFF
        if u in ptr_map:
            return [1, ptr_map[u]]
        if u in dyn_map:
            return [2, dyn_map[u]]
        if (0x00200000 <= u <= 0x7FFFFFFF) or u == 0xDEADDEAD:
            k = len(dyn_map) + 1
            dyn_map[u] = k
            return [2, k]
    return [0, val]


def _decode_ptr(enc):
    tag, v = enc
    if tag == 0:
        return v
    if tag == 1:
        return SYM_PTRS[v]
    return 0x90000 + v * 0x200


def _sym_arg(val):
    import ai_model_check as amc
    u = val & 0xFFFFFFFF
    if u in REV_SYM_PTRS:
        return REV_SYM_PTRS[u]
    if 0x90200 <= u < 0x190000 and (u - 0x90000) % 0x200 == 0:
        return -100 - ((u - 0x90000) // 0x200)
    for sym in (-2, -3):
        u_base = SYM_PTRS[sym]
        if u_base < u < u_base + 0x40:
            return [sym, u - u_base]
    return amc.s32(u)


def _obs_arg(val, ptr_map, dyn_map):
    import ai_model_check as amc
    u = val & 0xFFFFFFFF
    if u in ptr_map:
        return ptr_map[u]
    if u in dyn_map:
        return -100 - dyn_map[u]
    for base, sym in ptr_map.items():
        if sym in (-2, -3) and base < u < base + 0x40:
            return [sym, u - base]
    return amc.s32(u)


def model_ai(inp, AT):
    """Pure clean-room AI model (tools/ai.py & tools/ai_model_check.py): expected outputs from `inp` + `AT` only."""
    import ai
    import ai_model_check as amc
    to_code, _ = ai_action_maps()
    out = collections.OrderedDict()
    th = AT.think_addr(inp["ai"], inp["state"], inp.get("alt", 0))
    cls = inp["class_id"]
    ctl = bytearray(0x40)
    ctl[0:4] = (inp["state"] & 0xFFFFFFFF).to_bytes(4, "little")
    ctl[4:8] = (th & 0xFFFFFFFF).to_bytes(4, "little")
    ctl[0x14:0x18] = (inp["v14"] & 0xFFFFFFFF).to_bytes(4, "little")
    ctl[0x18:0x1C] = (inp["v18"] & 0xFFFFFFFF).to_bytes(4, "little")
    ctl[0x1C:0x20] = (inp["v1c"] & 0xFFFFFFFF).to_bytes(4, "little")
    for k_off, enc in (inp.get("ctl_words") or {}).items():
        off = int(k_off)
        ctl[off:off + 4] = (_decode_ptr(enc) & 0xFFFFFFFF).to_bytes(4, "little")
    head_hex = None
    if "param_head" in inp:
        head_hex = b"".join((_decode_ptr(w) & 0xFFFFFFFF).to_bytes(4, "little") for w in inp["param_head"]).hex()
    tgt_ptr = SYM_PTRS[-3] if inp["has_target"] else 0
    t_info = inp["target"] if "target" in inp else ([0, 0, 1, 1, 0, 0, 0] if inp["has_target"] else None)
    aid = {
        "u": SYM_PTRS[-2], "id": 1, "c": cls, "ai": inp["ai"], "st": inp["state"], "th": th,
        "cx": SYM_PTRS[-7], "g": SYM_PTRS[-1], "mdp": SYM_PTRS[-5], "ctlp": SYM_PTRS[-4],
        "hp": SYM_PTRS[-8] if head_hex else 0, "md": inp["mon_flags"], "m": inp["unit_mode"],
        "c4": inp["unit_flags"], "x": inp["pos"][0], "y": inp["pos"][1],
        "s0": inp["entry_seed"], "s": inp["unit_seed"], "fr": inp["frame"], "diff": inp["difficulty"],
        "ms": SYM_PTRS[-6], "ms2": AT.ms_count(),
        "ctx": [SYM_PTRS[-4], 0, tgt_ptr, 0, 0, inp["distance"] & 0xFFFFFFFF, inp["melee"], SYM_PTRS[-6], 0],
        "ctl": bytes(ctl).hex(), "head": head_hex, "aip": AT.aip_hex(cls), "sk": AT.sk_hex(cls),
        "ad": [15, 0], "t": t_info, "pl": [inp["pos"][0], inp["pos"][1]], "n": 1,
    }
    if inp["mode"] == "first":
        mods = ai.load_mods()
        mi = ai.inputs(aid)
        ent = mods["_reg"].get(th)
        if ent:
            mn, fam = ent
            mod = mods[mn]
            mi = dict(mi, fam=fam)
            if getattr(mod, "TARGET", None) is not None and tgt_ptr:
                mi["target"] = getattr(mod, "TARGET")
            res = mod.run_model(mi)
            out["ai.first.action"] = to_code[res[0]]
            out["ai.first.seed"] = "%08x:%08x" % tuple(res[5])
        else:
            _nm, fn = ai.HAND[th]
            res = fn(mi)
            if res is None:
                out["ai.first.action"] = 0
                out["ai.first.seed"] = inp["unit_seed"]
            else:
                out["ai.first.action"] = to_code[res[0]]
                out["ai.first.seed"] = "%08x:%08x" % tuple(res[5])
        return out

    entry_name = None
    for n in AT.ths.get(th, ()):
        if n in amc.SELECT and not amc.SELECT[n](aid):
            continue
        entry_name = n
        break
    if entry_name is None:
        raise ValueError("no catalogue block model for think 0x%08x" % th)
    model_fn = amc.MODELS[entry_name][1]
    dec = {"aid": aid, "aib": [], "air": {}, "msm": [], "pp": [], "aix": None,
           "rev": inp.get("logger_rev", 7), "bmax": 48}
    if "rev_words" in inp:
        r7 = {}
        for kid, rv in inp["rev_words"].items():
            rk = ID_TO_R7[kid]
            if isinstance(rv, list) and rv and isinstance(rv[0], list) and len(rv[0]) == 2:
                r7[rk] = [_decode_ptr(x) for x in rv]
            elif isinstance(rv, list) and len(rv) == 2 and rv[0] in (0, 1, 2):
                r7[rk] = _decode_ptr(rv)
            else:
                r7[rk] = rv
        dec["r7"] = r7

    oracles = inp.get("oracles", [])
    pred_calls = []
    pred_skills = []

    class CleanRun(amc.Run):
        def call(self, label, name, blk=None, **kw):
            fn_addr, ecx_s, edx_s, names = amc.CONV[name]
            if self.i >= len(oracles):
                raise ValueError("extra call %s %s" % (label, name))
            c_args = []
            if ecx_s is not None and (ecx_s not in ("G", "U") or "_ecx" in kw):
                v = kw.get("_ecx" if ecx_s in ("G", "U") else ecx_s, amc.SKIP)
                if v is not amc.SKIP and v is not None:
                    c_args.append(_sym_arg(v))
            if edx_s is not None and (edx_s not in ("G", "U") or "_edx" in kw):
                v = kw.get("_edx" if edx_s in ("G", "U") else edx_s, amc.SKIP)
                if v is not amc.SKIP and v is not None:
                    c_args.append(_sym_arg(v))
            for nm in names:
                if nm == "cb":
                    continue
                v = kw.get(nm, amc.SKIP)
                if v is not amc.SKIP and v is not None:
                    c_args.append(_sym_arg(v))
            if fn_addr == 0x005DEAD0:
                pred_skills.append([amc.s32(kw["mode"]), amc.s32(kw["skill"])])
            elif fn_addr == 0x005DE000:
                pred_skills.append([14, amc.s32(kw["skill"])])
            pred_calls.append([to_code[fn_addr], c_args, "%08x:%08x" % self.seed,
                               [self.v[0x14], self.v[0x18], self.v[0x1C]]])
            orc = oracles[self.i]
            self.i += 1
            eax_val = _decode_ptr(orc[0])
            self.seed = ai.seedval(orc[1])
            for k_i, off in enumerate((0x14, 0x18, 0x1C)):
                self.v[off] = amc.s32(orc[2][k_i])
            self.c4 = orc[3]
            bl_dec = {arg_i: [_decode_ptr(wv) for wv in words] for arg_i, words in (orc[4] or {}).items()}
            self.labels.append((label, 0))
            return amc.Ret(eax_val, bl_dec)

    r = CleanRun(dec)
    model_fn(r)
    if r.i != len(oracles):
        raise ValueError("unused oracles: %d vs %d" % (r.i, len(oracles)))
    end_seed = "%08x:%08x" % r.seed
    if pred_calls:
        out["ai.first.action"] = pred_calls[0][0]
        out["ai.first.seed"] = pred_calls[0][2]
    else:
        out["ai.first.action"] = 0
        out["ai.first.seed"] = end_seed
    out["ai.decision.calls"] = pred_calls
    out["ai.decision.call_count"] = len(pred_calls)
    out["ai.decision.skills_used"] = pred_skills
    out["ai.decision.end_ctl"] = [r.v[0x14], r.v[0x18], r.v[0x1C]]
    out["ai.decision.end_c4"] = amc.u32(r.c4)
    out["ai.decision.end_seed"] = end_seed
    return out


def observed_ai(path, src, AT, limit=None):
    """Observed AI decision cases of one log (tools/ai.py and tools/ai_model_check.py): (cases, reproduced, failed)."""
    import ai
    import ai_model_check as amc
    import ai_resume as air
    to_code, _ = ai_action_maps()
    parsed = ai.parse(path)
    mods = ai.load_mods()
    cases, n_rep, bad = [], 0, 0
    for d in parsed["dec"]:
        if d.get("trunc"):
            continue
        a = d["aid"]
        row_tbl = AT.st_tbl[a["st"]] if a["st"] > 0 else AT.ai_tbl[a["ai"]]
        if a["th"] not in (row_tbl[2], row_tbl[3]):
            bad += 1
            continue
        alt = 1 if a["th"] == row_tbl[3] and a["th"] != row_tbl[2] else 0
        if AT.aip_hex(a["c"]) != a["aip"] or AT.sk_hex(a["c"]) != a["sk"]:
            bad += 1
            continue
        kind, _nm, diffs, outc = ai.check_decision(d)
        if diffs:
            bad += 1
            continue
        amc_match = None
        amc_failed = False
        for n in AT.ths.get(a["th"], ()):
            if n in amc.SELECT and not amc.SELECT[n](a):
                continue
            o = amc.check(amc.MODELS[n][1], d)
            if o.status == "mismatch":
                bad += 1
                amc_failed = True
                break
            if o.status == "ok" and o.forks == 0 and o.run.seed is not None:
                amc_match = (n, o)
                break
        if amc_failed or (amc_match is None and kind not in ("model", "hand")):
            continue

        cb = bytes.fromhex(a["ctl"])
        w32 = lambda off: amc.s32(int.from_bytes(cb[off:off + 4], "little"))
        u32w = lambda off: int.from_bytes(cb[off:off + 4], "little")
        ptr_map = {a["g"]: -1, a["u"]: -2, a["ctlp"]: -4, a["mdp"]: -5, a["ms"]: -6, a["cx"]: -7}
        if a["ctx"][2]:
            ptr_map[a["ctx"][2]] = -3
        if a["hp"]:
            ptr_map[a["hp"]] = -8
        dyn_map = {}

        inp = collections.OrderedDict([
            ("mode", "block" if amc_match is not None else "first"),
            ("ai", a["ai"]), ("state", a["st"]), ("alt", alt), ("class_id", a["c"]),
            ("difficulty", a["diff"]), ("frame", a["fr"]), ("unit_mode", a["m"]),
            ("entry_seed", a["s0"]), ("unit_seed", a["s"]),
            ("v14", w32(0x14)), ("v18", w32(0x18)), ("v1c", w32(0x1C)),
            ("unit_flags", a["c4"]), ("mon_flags", a["md"]),
            ("has_target", 1 if a["ctx"][2] else 0),
            ("distance", ai.s32(a["ctx"][5])), ("melee", a["ctx"][6]),
            ("pos", [a["x"], a["y"]]),
        ])
        if a.get("t"):
            t = list(a["t"]) + [0] * max(0, 7 - len(a["t"]))
            inp["target"] = [0 if x is None else x for x in t[:7]]
        if a.get("head"):
            hb = bytes.fromhex(a["head"])
            inp["param_head"] = [_encode_ptr(int.from_bytes(hb[k:k + 4], "little"), ptr_map, dyn_map)
                                 for k in range(0, 0x1C, 4)]
        ctl_extra = {}
        for off in range(0x08, 0x40, 4):
            if off in (0x14, 0x18, 0x1C):
                continue
            val = u32w(off)
            if val != 0:
                ctl_extra[str(off)] = _encode_ptr(val, ptr_map, dyn_map)
        if ctl_extra:
            inp["ctl_words"] = ctl_extra
        if d.get("rev") is not None:
            inp["logger_rev"] = d["rev"]
        if d.get("r7"):
            r7_enc = {}
            for rk, rv in d["r7"].items():
                if rk not in R7_TO_ID:
                    continue
                kid = R7_TO_ID[rk]
                if isinstance(rv, list):
                    r7_enc[kid] = [_encode_ptr(x, ptr_map, dyn_map) if isinstance(x, int) else x for x in rv]
                elif isinstance(rv, int):
                    r7_enc[kid] = _encode_ptr(rv, ptr_map, dyn_map)
                else:
                    r7_enc[kid] = rv
            if r7_enc:
                inp["rev_words"] = r7_enc

        exp_obs = collections.OrderedDict()
        if amc_match is not None:
            n, o = amc_match
            top_calls = air.top_level(d)
            compared_slots = []
            read_outs = []

            class ProbeRet(amc.Ret):
                def __init__(self, eax, bl, used):
                    super().__init__(eax, bl)
                    self._used = used

                def out(self, arg, word=0):
                    val = super().out(arg, word)
                    self._used.setdefault(str(arg), set()).add(int(word))
                    return val

            class SlotProbe(amc.Run):
                def call(self, label, name, blk=None, **kw):
                    _fn_a, ecx_s, edx_s, names = amc.CONV[name]
                    slots = []
                    if ecx_s is not None and (ecx_s not in ("G", "U") or "_ecx" in kw):
                        v = kw.get("_ecx" if ecx_s in ("G", "U") else ecx_s, amc.SKIP)
                        if v is not amc.SKIP and v is not None:
                            slots.append(("ecx", None))
                    if edx_s is not None and (edx_s not in ("G", "U") or "_edx" in kw):
                        v = kw.get("_edx" if edx_s in ("G", "U") else edx_s, amc.SKIP)
                        if v is not amc.SKIP and v is not None:
                            slots.append(("edx", None))
                    for k_i, nm in enumerate(names):
                        if nm == "cb":
                            continue
                        v = kw.get(nm, amc.SKIP)
                        if v is not amc.SKIP and v is not None:
                            slots.append(("a", k_i))
                    compared_slots.append(slots)
                    used = {}
                    read_outs.append(used)
                    ret = super().call(label, name, blk=blk, **kw)
                    return ProbeRet(ret.eax, ret.bl, used)

            sp = SlotProbe(d)
            amc.MODELS[n][1](sp)
            oracles, obs_calls, obs_skills = [], [], []
            for b, slots, used in zip(top_calls, compared_slots, read_outs):
                r = d["air"][b["n"]]
                b_args = [_obs_arg(b[kind_s] if idx_s is None else b["a"][idx_s], ptr_map, dyn_map)
                          for kind_s, idx_s in slots]
                if b["fn"] == 0x005DEAD0:
                    obs_skills.append([amc.s32(b["a"][0]), amc.s32(b["a"][1])])
                elif b["fn"] == 0x005DE000:
                    obs_skills.append([14, amc.s32(b["a"][0])])
                raw_bl = r.get("bl") or {}
                bl_enc = {}
                for arg_i, w_set in sorted(used.items()):
                    if w_set and arg_i in raw_bl:
                        words = raw_bl[arg_i]
                        mx_w = max(w_set)
                        bl_enc[arg_i] = [_encode_ptr(words[w_i], ptr_map, dyn_map) if w_i in w_set else [0, 0]
                                         for w_i in range(mx_w + 1)]
                oracles.append([_encode_ptr(r["eax"], ptr_map, dyn_map), r["s"],
                                [amc.s32(x) for x in r["c"]], r["c4"], bl_enc])
                obs_calls.append([to_code[b["fn"]], b_args, b["s"], [amc.s32(x) for x in b["c"]]])
            inp["oracles"] = oracles
            if obs_calls:
                exp_obs["ai.first.action"] = obs_calls[0][0]
                exp_obs["ai.first.seed"] = obs_calls[0][2]
            else:
                exp_obs["ai.first.action"] = 0
                exp_obs["ai.first.seed"] = d["aix"]["s"]
            exp_obs["ai.decision.calls"] = obs_calls
            exp_obs["ai.decision.call_count"] = len(obs_calls)
            exp_obs["ai.decision.skills_used"] = obs_skills
            exp_obs["ai.decision.end_ctl"] = [o.run.v[0x14], o.run.v[0x18], o.run.v[0x1C]]
            exp_obs["ai.decision.end_c4"] = amc.u32(o.run.c4)
            exp_obs["ai.decision.end_seed"] = d["aix"]["s"]
        else:
            if outc[0] == "return":
                exp_obs["ai.first.action"] = 0
                exp_obs["ai.first.seed"] = a["s"]
            else:
                ent = mods["_reg"].get(a["th"])
                obs_set = set(mods[ent[0]].OBSERVE) if ent else set(ai.HAND_OBS[a["th"]])
                b0 = ai.first_aib(d, obs_set)
                exp_obs["ai.first.action"] = to_code[b0["fn"]]
                exp_obs["ai.first.seed"] = b0["s"]

        try:
            mod_out = model_ai(inp, AT)
        except Exception:
            bad += 1
            continue
        if canon(mod_out) != canon(exp_obs):
            bad += 1
            continue
        n_rep += 1
        if limit is None or len(cases) < limit:
            cases.append({"id": "ai:o:%s:%d" % (src["log"], a["n"]), "kind": "observed", "type": "ai",
                          "source": dict(src, decision=a["n"]), "inputs": inp, "expected": exp_obs, "quirks": []})
    return cases, n_rep, bad


def _frame_site_kind(loc):
    import frame_window as fw
    if loc == fw.UNIT_SEED_SITE:
        return 1
    if loc == fw.ITEM_SEED_SITE:
        return 2
    if any(fw.row_has(r, loc) and not r.get("client") for r in fw.PASSDRAW):
        return 3
    trig_map = {"kill": 4, "killev": 5, "room": 6, "owner": 7, "defender": 8}
    for r in fw.TOUCH:
        if fw.row_has(r, loc):
            return trig_map[r["trigger"]]
    return 0


def _resolve_applied_xs(lines):
    import frame_window as fw
    in_fr = False
    xs_between = []
    readings = collections.defaultdict(list)
    uptr = {}
    stack = []
    for no, tag, o in lines:
        if tag == "FT0":
            in_fr = True
            readings["G"].append((no, fw.sd(o["gs"]), False))
        elif tag == "FT1":
            in_fr = False
            readings["G"].append((no, fw.sd(o["gs"]), False))
        elif tag in ("FP", "TM", "ACL"):
            if o.get("gs"):
                readings["G"].append((no, fw.sd(o["gs"]), False))
        elif tag == "XS":
            loc = o.get("ra") or o["site"]
            if not in_fr and fw.client_loc(loc):
                continue
            xs_between.append((no, o["low"], loc))
        elif tag in fw.ENTRIES:
            readings["G"].append((no, fw.sd(o["gs"]), False))
            if tag == "UE0":
                uk = ("U", o["ty"], o["id"])
                reset = bool(o.get("u") is not None and uptr.get(uk, o["u"]) != o["u"])
                if o.get("u") is not None:
                    uptr[uk] = o["u"]
                if o.get("us"):
                    readings[uk].append((no, fw.sd(o["us"]), reset))
            elif tag == "MSG0" and o.get("ps") and o.get("id") is not None:
                readings[("U", 0, o["id"])].append((no, fw.sd(o["ps"]), False))
            elif tag == "RU0" and o.get("rs"):
                readings[("R", o["room"])].append((no, fw.sd(o["rs"]), False))
            stack.append((tag, o))
        elif tag in fw.CLOSE:
            if not stack:
                continue
            _otag, eo = stack.pop()
            readings["G"].append((no, fw.sd(o["gs"]), False))
            if tag == "UE1":
                uk = ("U", eo["ty"], eo["id"])
                readings[uk].append((no, fw.sd(o["us"]), False) if o.get("us") else (no, None, True))
            elif tag == "MSG1" and o.get("ps") and eo.get("id") is not None:
                readings[("U", 0, eo["id"])].append((no, fw.sd(o["ps"]), False))
            elif tag == "RU1" and o.get("rs"):
                readings[("R", eo["room"])].append((no, fw.sd(o["rs"]), False))
        elif tag == "RC" and o.get("rs"):
            readings[("R", o["room"])].append((no, fw.sd(o["rs"]), True))
        elif tag == "RR":
            readings[("R", o["room"])].append((no, None, True))

    used_xs = set()
    keys_order = (["G"] if "G" in readings else []) + [k for k in readings if k != "G"]
    for key in keys_order:
        cur = None
        last_no = -1
        for no_b, sd_b, reset in readings[key]:
            if reset or cur is None:
                cur, last_no = sd_b, no_b
                continue
            if sd_b is None:
                cur = None
                continue
            if cur == sd_b:
                last_no = no_b
                continue
            cands = [(xno, xlow) for xno, xlow, _xl in xs_between if last_no < xno < no_b and xno not in used_xs]
            picked, s = [], cur
            for xno, xlow in cands:
                if s == sd_b:
                    break
                if xlow == s[0]:
                    picked.append(xno)
                    s = fw.step(s)
            if s != sd_b:
                def dfs(idx, st):
                    if st == sd_b:
                        return []
                    for j in range(idx, len(cands)):
                        if cands[j][1] == st[0]:
                            r = dfs(j + 1, fw.step(st))
                            if r is not None:
                                return [cands[j][0]] + r
                    return None
                picked = dfs(0, cur)
                if picked is None:
                    raise ValueError("unmatched XS steps for %r" % (key,))
            used_xs.update(picked)
            cur, last_no = sd_b, no_b
    return used_xs


def model_frame(inp):
    """Pure clean-room server-frame model (sim/frame.md, tools/frame_window.py & frame_xs.py): zero game files read."""
    import frame_window as fw
    f0, fn = inp["start_frame"], inp["frame_count"]
    rev = inp["rev"]
    gs = fw.sd(inp["game_seed"])
    seeds = {}
    named = set()
    for kind, ty, idx, s_txt in inp["initial_seeds"]:
        seeds[("U", ty, idx) if kind == 1 else ("R", idx)] = fw.sd(s_txt)

    ft1_seeds, ranks, missile_inits, kd_drops = [], [], [], []
    ue_count = chained = draw_free = 0
    step_counts = [0, 0, 0, 0, 0, 0]
    pend_mis_low = None
    pred_missiles = {}
    slots = collections.defaultdict(list)
    slot_pos = collections.Counter()
    qf_seq = {}
    qf_tick = 0

    for fi, ops in enumerate(inp["frames"]):
        fr = f0 + fi
        in_tick = True
        last_rank = -1
        ef_seen = collections.defaultdict(list)
        stack = []
        for op in ops:
            code = op[0]
            if code == 12:
                if stack:
                    raise ValueError("open pair at FT1")
                in_tick = False
                ft1_seeds.append(fw.fmt(gs))
            elif code == 15:
                _, sk, low = op
                if gs[0] == low and (stack or sk == 3):
                    own_match = None
                    if sk == 0 and stack:
                        top = stack[-1]
                        uk = ("U", top["ty"], top["id"]) if top["tag"] == "UE" else (
                            ("U", 0, top["id"]) if top["tag"] == "MSG" and top["id"] >= 0 else (
                                ("R", top["ri"]) if top["tag"] == "RU" else None))
                        if uk and seeds.get(uk, (None,))[0] == low:
                            own_match = uk
                    key = own_match if (own_match is not None and sk not in (1, 2)) else "G"
                elif gs[0] == low:
                    key = "G"
                else:
                    cands = [k for k, v in seeds.items() if v[0] == low]
                    if len(cands) != 1:
                        raise ValueError("frame %d: XS low %#x matched %r" % (fr, low, cands))
                    key = cands[0]
                if key == "G":
                    gs = fw.step(gs)
                    if sk == 1:
                        pend_mis_low = gs[0]
                    if stack:
                        step_counts[1] += 1
                        for r in stack:
                            if r["tag"] == "UE":
                                r["gsites"].append(sk)
                    else:
                        if sk != 3:
                            raise ValueError("game step outside pair at non-pass site")
                        step_counts[2] += 1
                else:
                    seeds[key] = fw.step(seeds[key])
                    if not stack:
                        if sk != 3:
                            raise ValueError("unit/room step outside pair at non-pass site")
                        step_counts[2] += 1
                    elif any((r["tag"] == "UE" and key == ("U", r["ty"], r["id"])) or
                             (r["tag"] == "MSG" and key == ("U", 0, r["id"])) or
                             (r["tag"] == "RU" and key == ("R", r["ri"])) for r in stack):
                        top_ue = next((r for r in reversed(stack) if r["tag"] == "UE"), None)
                        if top_ue and key == ("U", top_ue["ty"], top_ue["id"]):
                            if top_ue["kind"] in (6, 11):
                                raise ValueError("draw in draw-free kind 6/11")
                            top_ue["own"] += 1
                        step_counts[0] += 1
                    else:
                        if sk not in (4, 5, 6, 7, 8):
                            raise ValueError("touch at non-touch site")
                        if sk == 4:
                            step_counts[3] += 1
                        elif sk == 6:
                            step_counts[4] += 1
                        else:
                            step_counts[5] += 1
            elif code == 1:
                ty, uid, lc, kind = op[1], op[2], op[3], op[4]
                uk = ("U", ty, uid)
                if len(op) > 5:
                    seeds[uk] = fw.sd(op[5])
                    named.discard(uk)
                if uk not in seeds:
                    if ty != 3 or uid not in pred_missiles:
                        raise ValueError("missing initial seed for %r" % (uk,))
                    seeds[uk] = pred_missiles[uid]
                    missile_inits.append([uid, fw.fmt(seeds[uk])])
                chained_g = ("G" in named and not stack)
                named.add("G")
                chained_u = (uk in named)
                named.add(uk)
                if not stack and chained_g and chained_u:
                    chained += 1
                ue_count += 1
                if not stack:
                    rk = fw.RANK[ty][lc]
                    if rk < last_rank:
                        raise ValueError("pass rank %d < %d" % (rk, last_rank))
                    last_rank = rk
                    ranks.append([fr, rk, ty, uid, kind])
                    if lc == 1:
                        sk_q = (ty, fr)
                        q = slots.get(sk_q, [])
                        ev_t = (uid, kind)
                        if ev_t in q[slot_pos[sk_q]:]:
                            slot_pos[sk_q] = q.index(ev_t, slot_pos[sk_q]) + 1
                        elif ev_t in q:
                            raise ValueError("slot FIFO inversion")
                    else:
                        seq = ef_seen[ty]
                        ql = qf_seq.get((ty, uid, kind))
                        if ql is not None and any(pl is not None and pl < ql for pl in seq):
                            raise ValueError("every-frame LIFO inversion")
                        seq.append(ql)
                stack.append({"tag": "UE", "ty": ty, "id": uid, "kind": kind, "own": 0, "gsites": [], "seg": None})
            elif code == 2:
                r = stack.pop()
                uk = ("U", r["ty"], r["id"])
                if rev == 1:
                    for _ in range(op[3]):
                        seeds[uk] = fw.step(seeds[uk])
                        step_counts[0] += 1
                    for _ in range(op[4]):
                        gs = fw.step(gs)
                        step_counts[1] += 1
                if r["kind"] in (6, 11):
                    if r["own"] != 0:
                        raise ValueError("draw in draw-free kind 6/11")
                    draw_free += 1
                if r["seg"] is not None:
                    seg_sites = r["gsites"][r["seg"]:]
                    u_c = sum(1 for x in seg_sites if x == 1)
                    i_c = sum(1 for x in seg_sites if x == 2)
                    if u_c < i_c:
                        raise ValueError("KD item constructor steps > unit constructor steps")
                    kd_drops.append([u_c, i_c])
                if op[2]:
                    seeds.pop(uk, None)
                    named.discard(uk)
            elif code == 3:
                ri = op[1]
                rk = ("R", ri)
                if not stack and "G" in named and rk in named:
                    chained += 1
                named.add("G")
                named.add(rk)
                stack.append({"tag": "RU", "ri": ri})
            elif code == 4:
                r = stack.pop()
                if rev == 1:
                    rk = ("R", r["ri"])
                    for _ in range(op[2]):
                        seeds[rk] = fw.step(seeds[rk])
                    for _ in range(op[3]):
                        gs = fw.step(gs)
            elif code == 5:
                if op[2]:
                    seeds[("R", op[1])] = fw.sd(op[2])
                    named.add(("R", op[1]))
            elif code == 6:
                seeds.pop(("R", op[1]), None)
                named.discard(("R", op[1]))
            elif code == 7:
                slots[(op[1], op[4])].append((op[2], op[3]))
            elif code == 8:
                qf_tick += 1
                qf_seq[(op[1], op[2], op[3])] = qf_tick
                if op[1] == 3 and pend_mis_low is not None:
                    pred_missiles[op[2]] = (pend_mis_low, 0x29A)
                    pend_mis_low = None
            elif code == 9:
                top_ue = next((r for r in reversed(stack) if r["tag"] == "UE"), None)
                if top_ue is not None:
                    if top_ue["seg"] is not None:
                        seg_sites = top_ue["gsites"][top_ue["seg"]:]
                        u_c = sum(1 for x in seg_sites if x == 1)
                        i_c = sum(1 for x in seg_sites if x == 2)
                        if u_c < i_c:
                            raise ValueError("KD item constructor steps > unit constructor steps")
                        kd_drops.append([u_c, i_c])
                    top_ue["seg"] = len(top_ue["gsites"])
            elif code == 10:
                if not stack and "G" in named:
                    chained += 1
                named.add("G")
                stack.append({"tag": "SV"})
            elif code == 11:
                stack.pop()
                if rev == 1 and len(op) > 1:
                    for _ in range(op[1]):
                        gs = fw.step(gs)
            elif code == 13:
                if in_tick:
                    raise ValueError("MSG0 inside tick before FT1")
                uid = op[1]
                uk = ("U", 0, uid) if uid >= 0 else None
                if not stack and "G" in named and (uk is None or uk in named):
                    chained += 1
                named.add("G")
                if uk:
                    named.add(uk)
                stack.append({"tag": "MSG", "id": uid})
            elif code == 14:
                r = stack.pop()
                if rev == 1 and len(op) > 1:
                    if r["id"] >= 0:
                        uk = ("U", 0, r["id"])
                        for _ in range(op[1]):
                            seeds[uk] = fw.step(seeds[uk])
                    for _ in range(op[2]):
                        gs = fw.step(gs)
        if stack:
            raise ValueError("frame %d ended with open pair" % fr)

    frames_range = range(f0, f0 + fn)
    timers_due = [
        sum(1 for f in frames_range if f % 20 == 0),
        sum(1 for f in frames_range if f % 12 == 0),
        sum(1 for f in frames_range if f % 11 == 0),
        sum(1 for f in frames_range if f % 1500 == 0),
    ]
    unit_exits = {"%d:%d" % (k[1], k[2]): fw.fmt(v) for k, v in sorted(seeds.items()) if k[0] == "U"}
    out = collections.OrderedDict()
    out["frame.tick.end_game_seed"] = fw.fmt(gs)
    out["frame.tick.ft1_seeds_digest"] = value_digest(ft1_seeds)
    out["frame.timers.due"] = timers_due
    out["frame.order.ue_count"] = ue_count
    out["frame.order.ranks_digest"] = value_digest(ranks)
    out["frame.seeds.chained_entries"] = chained
    out["frame.seeds.step_counts"] = step_counts
    out["frame.seeds.missile_init_count"] = len(missile_inits)
    out["frame.seeds.missile_inits_digest"] = value_digest(missile_inits)
    out["frame.seeds.draw_free_runs"] = draw_free
    out["frame.seeds.kd_drops"] = kd_drops
    out["frame.seeds.unit_exits_digest"] = value_digest(unit_exits)
    return out


def _build_frame_slice(w, s_start, s_len, lines):
    import frame_window as fw
    import frame_xs as fx
    subw = {
        "path": w["path"], "wid": w["wid"], "scene": w["scene"], "len": s_len, "start": s_start,
        "win": {"id": w["wid"], "scene": w["scene"], "len": s_len, "start": s_start},
        "wend": {"id": w["wid"], "ok": 1, "frames": s_len, "hits": {}, "mono0": 0.0, "mono1": 1.0},
        "lines": [(1, "WIN", {"id": w["wid"], "scene": w["scene"], "len": s_len, "start": s_start})] + lines +
                 [(9999999, "WEND", {"id": w["wid"], "ok": 1, "frames": s_len, "hits": {}, "mono0": 0.0, "mono1": 1.0})],
        "bad": [], "stray": [], "foreign": collections.Counter(), "open": False,
    }
    if fw.check_whole(subw) or fx.check_chain2(subw)["fails"]:
        raise ValueError("sub-window failed check_whole/check_chain2")

    has_xs = any(t == "XS" for _, t, _ in lines)
    rev = 2 if has_xs else 1
    used_xs = _resolve_applied_xs(lines) if has_xs else set()
    room_map = {}

    def r_id(addr):
        if addr not in room_map:
            room_map[addr] = len(room_map)
        return room_map[addr]

    qf_mid_to_low = {}
    if has_xs:
        gs_tmp, pend = None, None
        for no, t, o in lines:
            if t == "FT0" and gs_tmp is None:
                gs_tmp = fw.sd(o["gs"])
            elif t == "XS" and no in used_xs and gs_tmp is not None and o["low"] == gs_tmp[0]:
                loc = o.get("ra") or o["site"]
                gs_tmp = fw.step(gs_tmp)
                if loc == fw.UNIT_SEED_SITE:
                    pend = gs_tmp[0]
            elif t == "QF" and o.get("ut") == 3 and pend is not None:
                qf_mid_to_low[o["id"]] = pend
                pend = None

    init_seeds, ft1_obs, ranks_obs, missile_inits_obs = [], [], [], []
    seen_keys = set()
    uptr = {}
    frames_ops = [[] for _ in range(s_len)]
    end_gs_obs = gs0 = None
    hc0 = ue_count_obs = 0
    stack = []

    for no, tag, o in lines:
        fi = o["fr"] - s_start
        ops = frames_ops[fi]
        if tag == "FT0":
            if o["fr"] == s_start:
                gs0, hc0 = o["gs"], o["hc"]
            end_gs_obs = o["gs"]
        elif tag == "FT1":
            ops.append([12])
            ft1_obs.append(o["gs"])
            end_gs_obs = o["gs"]
        elif tag == "XS":
            if no in used_xs:
                ops.append([15, _frame_site_kind(o.get("ra") or o["site"]), o["low"]])
        elif tag == "UE0":
            uk = ("U", o["ty"], o["id"])
            recreated = 0
            if o.get("u") is not None:
                if uk in uptr and uptr[uk] != o["u"]:
                    recreated = 1
                    seen_keys.discard(uk)
                uptr[uk] = o["u"]
            if o.get("us") and uk not in seen_keys:
                seen_keys.add(uk)
                us_t = fw.sd(o["us"])
                if (rev == 2 and o["ty"] == 3 and o["fr"] > s_start and us_t[1] == 0x29A
                        and qf_mid_to_low.get(o["id"]) == us_t[0]):
                    missile_inits_obs.append([o["id"], o["us"]])
                elif not recreated:
                    init_seeds.append([1, o["ty"], o["id"], o["us"]])
            lc = 0 if o["lst"] == "ef" else 1
            ops.append([1, o["ty"], o["id"], lc, o["kind"], o["us"]] if recreated
                       else [1, o["ty"], o["id"], lc, o["kind"]])
            ue_count_obs += 1
            if not stack:
                ranks_obs.append([o["fr"], fw.RANK[o["ty"]][lc], o["ty"], o["id"], o["kind"]])
            stack.append((tag, o))
        elif tag == "UE1":
            _, eo = stack.pop()
            gone = 0 if o.get("us") else 1
            if rev == 1:
                u_st = fw.steps(fw.sd(eo["us"]), fw.sd(o["us"])) if (eo.get("us") and o.get("us")) else 0
                g_st = fw.steps(fw.sd(eo["gs"]), fw.sd(o["gs"]))
                ops.append([2, eo["id"], gone, u_st, g_st])
            else:
                ops.append([2, eo["id"], gone])
            end_gs_obs = o["gs"]
        elif tag == "RU0":
            ri = r_id(o["room"])
            rk = ("R", ri)
            if o.get("rs") and rk not in seen_keys:
                seen_keys.add(rk)
                init_seeds.append([2, 0, ri, o["rs"]])
            ops.append([3, ri])
            stack.append((tag, o, ri))
        elif tag == "RU1":
            _, eo, ri = stack.pop()
            if rev == 1:
                r_st = fw.steps(fw.sd(eo["rs"]), fw.sd(o["rs"])) if (eo.get("rs") and o.get("rs")) else 0
                g_st = fw.steps(fw.sd(eo["gs"]), fw.sd(o["gs"]))
                ops.append([4, ri, r_st, g_st])
            else:
                ops.append([4, ri])
            end_gs_obs = o["gs"]
        elif tag == "RC":
            ri = r_id(o["room"])
            seen_keys.add(("R", ri))
            ops.append([5, ri, o.get("rs", "")])
        elif tag == "RR":
            ops.append([6, r_id(o["room"])])
        elif tag == "QE" and o.get("ut") is not None:
            ops.append([7, o["ut"], o["id"], o["kind"], o["asked"]])
        elif tag == "QF" and o.get("ut") is not None:
            ops.append([8, o["ut"], o["id"], o["kind"]])
        elif tag == "KD":
            ops.append([9, o["ty"], o["id"]])
        elif tag == "SV0":
            ops.append([10])
            stack.append((tag, o))
        elif tag == "SV1":
            _, eo = stack.pop()
            ops.append([11, fw.steps(fw.sd(eo["gs"]), fw.sd(o["gs"]))] if rev == 1 else [11])
            end_gs_obs = o["gs"]
        elif tag == "MSG0":
            uid = o["id"] if o.get("id") is not None else -1
            if uid >= 0 and o.get("ps") and ("U", 0, uid) not in seen_keys:
                seen_keys.add(("U", 0, uid))
                init_seeds.append([1, 0, uid, o["ps"]])
            ops.append([13, uid, o.get("op", 0)])
            stack.append((tag, o))
        elif tag == "MSG1":
            _, eo = stack.pop()
            if rev == 1:
                p_st = fw.steps(fw.sd(eo["ps"]), fw.sd(o["ps"])) if (eo.get("ps") and o.get("ps")) else 0
                g_st = fw.steps(fw.sd(eo["gs"]), fw.sd(o["gs"]))
                ops.append([14, p_st, g_st])
            else:
                ops.append([14])
            end_gs_obs = o["gs"]

    inp = collections.OrderedDict([
        ("scene", w["scene"]),
        ("rev", rev),
        ("start_frame", s_start),
        ("frame_count", s_len),
        ("game_seed", gs0),
        ("hit_counter", hc0),
        ("initial_seeds", init_seeds),
        ("frames", frames_ops),
    ])
    mod_out = model_frame(inp)
    if (mod_out["frame.tick.end_game_seed"] != end_gs_obs
            or mod_out["frame.tick.ft1_seeds_digest"] != value_digest(ft1_obs)
            or mod_out["frame.order.ue_count"] != ue_count_obs
            or mod_out["frame.order.ranks_digest"] != value_digest(ranks_obs)
            or mod_out["frame.seeds.missile_init_count"] != len(missile_inits_obs)
            or mod_out["frame.seeds.missile_inits_digest"] != value_digest(missile_inits_obs)):
        raise ValueError("observed vs model_frame disagreement")
    return inp, mod_out


def observed_frame(path, src, all_windows=False, limit=None):
    """Observed server-frame slice cases of one frame.gdb log: (cases, reproduced, failed)."""
    import frame_window as fw
    import frame_xs as fx
    ws, _ = fw.parse_log(path)
    base = os.path.basename(path)
    allowed_starts = None if (all_windows or base not in COUNTED_FRAME_WINDOWS) else COUNTED_FRAME_WINDOWS[base]
    cases, n_rep, bad = [], 0, 0
    for w in ws:
        if allowed_starts is not None and w["start"] not in allowed_starts:
            continue
        if fw.check_whole(w) or fx.check_chain2(w)["fails"]:
            bad += 1
            continue
        by_fr = collections.defaultdict(list)
        for no, tag, o in w["lines"]:
            if tag not in fw.BOOKKEEPING:
                by_fr[o["fr"]].append((no, tag, o))
        f0, fn = w["start"], w["start"] + w["len"]
        hot = set()
        for f in range(f0, fn):
            evs = by_fr[f]
            tags = {t for _, t, _ in evs}
            st, moved = [], False
            for _, t, o in evs:
                if t == "UE0":
                    st.append(o)
                elif t == "UE1" and st:
                    e0 = st.pop()
                    if e0.get("gs") != o.get("gs") or e0.get("us") != o.get("us"):
                        moved = True
            if moved or (tags & {"MSG0", "RU0", "KD", "SV0"}) or f % 1500 == 0 or f % 8192 == 0 or f == f0:
                hot.add(f)
                if f + 1 < fn:
                    hot.add(f + 1)
        groups, cur = [], []
        for f in sorted(hot):
            if not cur:
                cur = [f]
            elif f == cur[-1] + 1 and len(cur) < 8:
                cur.append(f)
            else:
                groups.append(cur)
                cur = [f]
        if cur:
            groups.append(cur)
        for g in groups:
            if len(g) == 1 and w["len"] >= 2:
                g = [g[0], g[0] + 1] if g[0] + 1 < fn else [g[0] - 1, g[0]]
            try:
                inp, exp_out = _build_frame_slice(w, g[0], len(g), [ln for fr in g for ln in by_fr[fr]])
            except Exception:
                bad += 1
                continue
            n_rep += 1
            if limit is None or len(cases) < limit:
                end_f = g[0] + len(g) - 1
                cases.append({"id": "frame:o:%s:w%s:f%d-%d" % (src["log"], w["wid"], g[0], end_f),
                              "kind": "observed", "type": "frame",
                              "source": dict(src, window=w["wid"], frames=[g[0], end_f]),
                              "inputs": inp, "expected": exp_out, "quirks": []})
    return cases, n_rep, bad


class ModelContext:
    def __init__(self, excel=DEFAULT_EXCEL, exe=DEFAULT_EXE, combat_tables=None, ai_tables=None):
        self.excel = excel
        self.exe = exe
        self._combat = combat_tables
        self._ai = ai_tables

    def combat_tables(self):
        if self._combat is None:
            import combat
            self._combat = combat.Tables(self.excel, self.exe)
        return self._combat

    def ai_tables(self):
        if self._ai is None:
            self._ai = AiTables(self.excel, self.exe)
        return self._ai


def model_case(case, ctx):
    """Evaluate one golden case purely from case['inputs'] through the reviewed model for its type."""
    t = case["type"]
    i = case["inputs"]
    if t == "combat":
        return model_combat(i, ctx.combat_tables())
    if t == "ai":
        return model_ai(i, ctx.ai_tables())
    if t == "frame":
        return model_frame(i)
    if t == "world":
        return world_expected(i["seed"], i.get("difficulty") or 0,
                              1 if i.get("expansion") is None else i["expansion"], ctx.excel, i.get("levels"))
    raise ValueError("model_case does not support case type %r" % t)


def cmd_emit(ns):
    excel = ns.excel
    cases = []
    rc = 0
    want_combat = getattr(ns, "combat", False)
    want_ai = getattr(ns, "ai", False)
    want_frame = getattr(ns, "frame", False)
    want_events = getattr(ns, "events", False)
    if ns.predicted:
        seeds = []
        for part in ns.seeds.split(","):
            a, _, b = part.partition("-")
            seeds.extend(range(int(a), int(b or a) + 1))
        levels = [int(x) for x in ns.levels.split(",")] if ns.levels else []
        cases = list(predicted_cases(seeds, [int(x) for x in ns.diffs.split(",")],
                                     [int(x) for x in ns.exps.split(",")], levels, excel))
        name = ns.name or "predicted"
    elif want_combat or want_ai or want_frame or want_events:
        exe = getattr(ns, "exe", DEFAULT_EXE)
        per_log = getattr(ns, "per_log", -1)
        limit = None if per_log < 0 else per_log
        no_shield = set(NO_SHIELD_DEFAULT)
        no_shield_raw = getattr(ns, "no_shield_log", None)
        if no_shield_raw:
            no_shield.update(x.strip() for x in no_shield_raw.split(",") if x.strip())
        all_windows = getattr(ns, "all_windows", False)
        multi = want_events or (int(bool(want_combat)) + int(bool(want_ai)) + int(bool(want_frame))) > 1
        default_name = "events" if multi else ("combat" if want_combat else ("ai" if want_ai else "frame"))
        name = ns.name or ns.run or default_name
        ctx = ModelContext(excel, exe)
        tot = collections.Counter()
        for path in ns.logs:
            if multi:
                ek = detect_event_kind(path)
                if ek is None:
                    tot["logs unrecognized"] += 1
                    rc = 1
                    continue
                if not want_events and not ((ek == "combat" and want_combat) or (ek == "ai" and want_ai)
                                            or (ek == "frame" and want_frame)):
                    continue
            else:
                ek = "combat" if want_combat else ("ai" if want_ai else "frame")
            src = {"log": os.path.basename(path), "log_sha256": file_sha(path)[:16]}
            rid = ns.run or infer_run(path)
            if rid:
                src["run"] = rid
            if ek == "combat":
                cs, n, bad = observed_combat(path, src, ctx.combat_tables(), no_shield, limit)
                cases.extend(cs)
                tot["combat logs"] += 1
                tot["combat events reproduced"] += n
                tot["combat cases"] += len(cs)
                tot["combat events failed"] += bad
                if bad:
                    rc = 1
            elif ek == "ai":
                cs, n, bad = observed_ai(path, src, ctx.ai_tables(), limit)
                cases.extend(cs)
                tot["ai logs"] += 1
                tot["ai decisions reproduced"] += n
                tot["ai cases"] += len(cs)
                tot["ai decisions failed"] += bad
                if bad:
                    rc = 1
            elif ek == "frame":
                cs, n, bad = observed_frame(path, src, all_windows, limit)
                cases.extend(cs)
                tot["frame logs"] += 1
                tot["frame slices reproduced"] += n
                tot["frame cases"] += len(cs)
                tot["frame slices failed"] += bad
                if bad:
                    rc = 1
        for k in sorted(tot):
            print("  %-40s %d" % (k, tot[k]))
    elif ns.drlg:
        name = ns.name or ns.run or "drlg"
        tot = collections.Counter()
        seen_o, seen_m = set(), set()
        for path in ns.logs:
            src = {"log": os.path.basename(path), "log_sha256": file_sha(path)[:16]}
            if ns.run:
                src["run"] = ns.run
            ms = log_seed(path)
            if ms is None or not 1 <= ms <= 0x7FFFFFFF:     # -seed 0, negative or past 2^31-1 is not the map seed
                tot["logs skipped (-seed is not the map seed)"] += 1
                continue
            has = open(path, errors="replace").read()
            if "\nOD0 " in has:
                c, n, bad = observed_outdoor(path, excel, src, seen_o)
                cases.extend(c)
                tot["outdoor windows (distinct)"] += n
                tot["outdoor cases"] += len(c)
                tot["outdoor windows failed"] += bad
                rc |= bool(bad)
            if "\nMZ0 " in has:
                c, n, bad, skip = observed_maze(path, excel, src, seen_m)
                cases.extend(c)
                tot["maze windows (distinct)"] += n
                tot["maze cases"] += len(c)
                tot["maze windows failed"] += bad
                tot["maze windows of unmodelled types"] += skip
                rc |= bool(bad)
        for k in sorted(tot):
            print("  %-40s %d" % (k, tot[k]))
    else:
        import quality
        import tc
        T = tc.Tables(excel)
        q = (quality.Tables(excel), 0, False)
        name = ns.name or ns.run or "observed"
        tot = collections.Counter()
        for path in ns.logs:
            src = {"log": os.path.basename(path), "log_sha256": file_sha(path)[:16]}
            if ns.run:
                src["run"] = ns.run
            w, why = observed_world(path, excel, src)
            if w:
                cases.append(w)
                tot["world cases"] += 1
            else:
                tot["logs with no world case"] += 1
                print("%s: no world case (%s)" % (src["log"], why))
                if why and why.startswith("model"):
                    rc = 1
            if ns.drops_per_log != 0:
                dc, n, bad = observed_drops(path, src, T, q, not ns.no_verify,
                                            None if ns.drops_per_log < 0 else ns.drops_per_log)
                cases.extend(dc)
                tot["drop calls reproduced"] += n
                tot["drop calls failed or cut off"] += bad
                if bad:
                    rc = 1
        for k in sorted(tot):
            print("  %-40s %d" % (k, tot[k]))
        if ns.chain_check:
            r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "chain.py"), "check"] + ns.logs +
                               ["--excel", excel], capture_output=True, text=True)
            print("chain.py check: exit %d; %s" % (r.returncode, (r.stdout.strip().splitlines() or [""])[-1]))
            if r.returncode:
                rc = 1
    header = make_header(excel, name)
    header["scope"] = scope_of(cases)
    with open(ns.out, "w") as fh:
        fh.write(canon(header) + "\n")
        for c in cases:
            fh.write(canon(c) + "\n")
    print("%s: %d cases (%s), set digest %s" % (ns.out, len(cases),
          ", ".join("%s %d" % kv for kv in sorted(collections.Counter(c["kind"] + " " + c["type"] for c in cases).items())),
          set_digest(header, cases)))
    return rc


# --- check, model and digest ----------------------------------------------------------------------------------------
def read_set(path):
    with open(path) as fh:
        lines = [json.loads(x) for x in fh if x.strip()]
    if not lines or lines[0].get("golden") != "trace":
        raise SystemExit("%s: no golden-trace header on line 1" % path)
    h = lines[0]
    if h.get("version") != VERSION:
        raise SystemExit("%s: format version %r, this tool reads %d" % (path, h.get("version"), VERSION))
    return h, lines[1:]


def read_candidate(path):
    out = {}
    with open(path) as fh:
        for x in fh:
            if not x.strip():
                continue
            o = json.loads(x)
            if o.get("golden") == "trace":
                continue
            out[o["id"]] = o.get("outputs", o.get("expected", {}))
    return out


def cmd_model(ns):
    _, cases = read_set(ns.set)
    ctx = getattr(ns, "ctx", None) or ModelContext(getattr(ns, "excel", DEFAULT_EXCEL), getattr(ns, "exe", DEFAULT_EXE))
    with open(ns.out, "w") as fh:
        for c in cases:
            fh.write(canon({"id": c["id"], "outputs": model_case(c, ctx)}) + "\n")
    print("%s: %d candidate outputs" % (ns.out, len(cases)))
    return 0


def cmd_check(ns):
    header, cases = read_set(ns.set)
    use_model = getattr(ns, "model", False)
    cand_path = getattr(ns, "candidate", None)
    if use_model and cand_path:
        raise SystemExit("check: give either a candidate file or --model, not both")
    if not use_model and not cand_path:
        raise SystemExit("check: give a candidate file or --model")
    if use_model:
        ctx = getattr(ns, "ctx", None) or ModelContext(getattr(ns, "excel", DEFAULT_EXCEL),
                                                       getattr(ns, "exe", DEFAULT_EXE))
        cand = {}
        for c in cases:
            if ns.fields and not any(f.startswith(ns.fields) for f in c["expected"]):
                cand[c["id"]] = {}
                continue
            cand[c["id"]] = model_case(c, ctx)
    else:
        cand = read_candidate(cand_path)
    per_pat = collections.Counter()
    tot_pat = collections.Counter()
    missing_case = []
    bad_cases = []
    fields_checked = 0
    for c in cases:
        got = cand.get(c["id"])
        if got is None:
            missing_case.append(c["id"])
            continue
        diffs = []
        for f, v in c["expected"].items():
            if ns.fields and not f.startswith(ns.fields):
                continue
            p = pattern(f) or f
            tot_pat[p] += 1
            fields_checked += 1
            if f not in got:
                per_pat[p] += 1
                diffs.append((f, v, "<missing>"))
            elif canon(got[f]) != canon(v):
                per_pat[p] += 1
                diffs.append((f, v, got[f]))
        if diffs:
            bad_cases.append((c, diffs))
    ids = {c["id"] for c in cases}
    extra = [i for i in cand if i not in ids]
    print("%d cases in the set, %d fields compared" % (len(cases), fields_checked))
    for p in sorted(tot_pat):
        print("  %-36s %6d compared %6d different" % (p, tot_pat[p], per_pat[p]))
    for c, diffs in bad_cases[:ns.limit]:
        tag = (" quirks %s" % ",".join(c["quirks"])) if c.get("quirks") else ""
        print("MISMATCH %s [%s]%s" % (c["id"], c["kind"], tag))
        for f, want, got in diffs[:6]:
            print("    %s: expected %s, got %s" % (f, canon(want)[:100], canon(got)[:100] if got != "<missing>" else got))
    if len(bad_cases) > ns.limit:
        print("... %d more cases with differences" % (len(bad_cases) - ns.limit))
    if missing_case:
        print("MISSING %d cases, first %s" % (len(missing_case), ", ".join(missing_case[:3])))
    if extra:
        print("note: %d candidate cases are not in the set" % len(extra))
    ok = not bad_cases and not missing_case
    print("golden: %s" % ("pass" if ok else "FAIL (%d cases differ, %d missing)" % (len(bad_cases), len(missing_case))))
    return 0 if ok else 1


def cmd_digest(ns):
    if ns.value:
        print(value_digest(json.load(sys.stdin)))
        return 0
    header, cases = read_set(ns.set)
    print(set_digest(header, cases))
    return 0


def write_set(path, header, cases):
    with open(path, "w") as fh:
        fh.write(canon(header) + "\n")
        for c in cases:
            fh.write(canon(c) + "\n")


def spread(groups, n):
    """n items taken round-robin over the groups (each group's items in id order, evenly spaced)."""
    picked = []
    keys = sorted(groups)
    idx = {k: 0 for k in keys}
    while len(picked) < n and any(idx[k] < len(groups[k]) for k in keys):
        for k in keys:
            g = groups[k]
            if idx[k] < len(g) and len(picked) < n:
                picked.append(g[(idx[k] * 7919 + len(g) // 3) % len(g)] if idx[k] else g[len(g) // 3])
                idx[k] += 1
    seen, out = set(), []
    for c in picked:
        if c["id"] not in seen:
            seen.add(c["id"])
            out.append(c)
    return out


def spread_split(buckets, targets, total):
    """Spread across sub-buckets by `targets`, spilling any unfilled quota into the remaining sub-buckets."""
    out = []
    for g, n in zip(buckets, targets):
        out.extend(spread(g, n))
    if len(out) < total:
        have = {c["id"] for c in out}
        rem = collections.defaultdict(list)
        for bi, g in enumerate(buckets):
            for k, lst in g.items():
                for c in lst:
                    if c["id"] not in have:
                        rem[(bi, k)].append(c)
        out.extend(spread(rem, total - len(out)))
    return out


def cmd_sample(ns):
    header, cases = read_set(ns.set)
    w = collections.defaultdict(list)
    d = collections.defaultdict(list)
    r = {"outdoor": collections.defaultdict(list), "maze": collections.defaultdict(list)}
    cb = {"mas": collections.defaultdict(list), "melee": collections.defaultdict(list),
          "missile": collections.defaultdict(list)}
    ag = {"block": collections.defaultdict(list), "first": collections.defaultdict(list)}
    fg = collections.defaultdict(list)
    for c in sorted(cases, key=lambda c: c["id"]):
        i = c["inputs"]
        e = c["expected"]
        if c["type"] == "world":
            w[(i.get("difficulty"), i.get("expansion"))].append(c)
        elif c["type"] == "drlg":
            r[i["generator"]][i["level"]].append(c)
        elif c["type"] == "drop":
            d[(i["difficulty"], i["expansion"], e["chain.G1.count"] > 0, len(e["chain.G1.subtc"]) > 1)].append(c)
        elif c["type"] == "combat":
            ev = i["event"]
            if ev == "mas":
                cb["mas"][(int(e["combat.mas.el_applied"] > 0), i["difficulty"])].append(c)
            elif ev == "melee":
                cb["melee"][(1 - int("combat.deliver.cb_life" in e),
                             int(e.get("combat.defence.outcome", 0) > 0))].append(c)
            else:
                cb["missile"][(int("combat.deliver.defender_hp" in e), int(e.get("combat.defence.outcome", 0) > 0),
                               i.get("role", 3))].append(c)
        elif c["type"] == "ai":
            if i["mode"] == "block":
                ag["block"][(int(i["state"] > 0), int(bool(e.get("ai.decision.skills_used"))))].append(c)
            else:
                ag["first"][(int(i["state"] > 0), int(e["ai.first.action"] == 0), i["difficulty"])].append(c)
        elif c["type"] == "frame":
            if len(canon(c)) <= 4500:
                fg[(i["scene"], int(e["frame.seeds.missile_init_count"] > 0),
                    int(len(e["frame.seeds.kd_drops"]) > 0))].append(c)
    if not fg:
        for c in sorted(cases, key=lambda c: c["id"]):
            if c["type"] == "frame":
                i, e = c["inputs"], c["expected"]
                fg[(i["scene"], int(e["frame.seeds.missile_init_count"] > 0),
                    int(len(e["frame.seeds.kd_drops"]) > 0))].append(c)
    n_worlds = getattr(ns, "worlds", 6)
    n_drops = getattr(ns, "drops", 8)
    n_drlg = getattr(ns, "drlg", 0)
    n_combat = getattr(ns, "combat", 0)
    n_mas = n_combat // 3
    n_mis = (n_combat - n_mas) // 2
    n_melee = n_combat - n_mas - n_mis
    n_ai = getattr(ns, "ai", 0)
    n_frame = getattr(ns, "frame", 0)
    out = (spread(w, n_worlds) + spread(d, n_drops)
           + spread_split((r["outdoor"], r["maze"]), ((n_drlg + 1) // 2, n_drlg // 2), n_drlg)
           + spread_split((cb["melee"], cb["missile"], cb["mas"]), (n_melee, n_mis, n_mas), n_combat)
           + spread_split((ag["block"], ag["first"]), ((n_ai + 1) // 2, n_ai // 2), n_ai)
           + spread(fg, n_frame))
    write_set(ns.out, header, out)
    print("%s: %d cases, set digest %s" % (ns.out, len(out), set_digest(header, out)))
    return 0


def cmd_merge(ns):
    header = None
    cases = {}
    for p in ns.sets:
        h, cs = read_set(p)
        if header is None:
            header = h
        for k in ("version", "game_exe_sha256", "tables_digest"):
            if h.get(k) != header.get(k):
                raise SystemExit("%s: header %s differs" % (p, k))
        for c in cs:
            cases[c["id"]] = c
    scope = scope_of(list(cases.values()), ",".join(read_set(p)[0].get("scope", "") for p in ns.sets))
    header = dict(header, set=ns.name or "+".join(os.path.basename(p) for p in ns.sets), scope=scope)
    write_set(ns.out, header, list(cases.values()))
    print("%s: %d cases, set digest %s" % (ns.out, len(cases), set_digest(header, list(cases.values()))))
    return 0


def cmd_fields(ns):
    for p, (step, sec) in FIELDS.items():
        print("%-36s %s  [%s]" % (p, step, sec))
    return 0


def cmd_coverage(ns):
    """Per field pattern: cases and field values by kind, and the distinct indices (levels, acts) an indexed pattern
    reaches; for DRLG and v2 event cases, per-subsystem breakdown."""
    header, cases = read_set(ns.set)
    cnt = collections.defaultdict(collections.Counter)
    idx = collections.defaultdict(set)
    for c in cases:
        for f in c["expected"]:
            p = pattern(f) or f
            cnt[p][c["kind"] + " cases"] += 1
            if p.endswith(".N"):
                idx[p].add(int(f.rsplit(".", 1)[1]))
    print("set %s: %d cases, scope %s" % (header.get("set"), len(cases), header.get("scope")))
    for p in FIELDS:
        c = cnt.get(p, collections.Counter())
        print("%-36s observed %5d  predicted %5d%s" % (p, c["observed cases"], c["predicted cases"],
              ("  indices %d" % len(idx[p])) if idx.get(p) else ""))
    lv = collections.defaultdict(set)
    cb_ev = collections.Counter()
    ai_modes = collections.Counter()
    ai_rows, ai_states = set(), set()
    fr_scenes = collections.Counter()
    fr_frames = fr_mis = 0
    for c in cases:
        t, i, e = c["type"], c["inputs"], c["expected"]
        if t == "drlg":
            lv[i["generator"]].add(i["level"])
        elif t == "combat":
            cb_ev[i["event"]] += 1
        elif t == "ai":
            ai_modes[i["mode"]] += 1
            if i["state"] == 0:
                ai_rows.add(i["ai"])
            else:
                ai_states.add(i["state"])
        elif t == "frame":
            fr_scenes[i["scene"]] += 1
            fr_frames += i["frame_count"]
            fr_mis += e.get("frame.seeds.missile_init_count", 0)
    for g in sorted(lv):
        print("drlg %-8s distinct levels %d: %s" % (g, len(lv[g]), ",".join(map(str, sorted(lv[g])))))
    if cb_ev:
        print("combat events: %s" % ", ".join("%s %d" % kv for kv in sorted(cb_ev.items())))
    if ai_modes:
        print("ai decisions: %s; distinct ai rows %d, state rows %d" % (
            ", ".join("%s %d" % kv for kv in sorted(ai_modes.items())), len(ai_rows), len(ai_states)))
    if fr_scenes:
        print("frame slices: %s; frames %d, predicted missile inits %d" % (
            ", ".join("%s %d" % kv for kv in sorted(fr_scenes.items())), fr_frames, fr_mis))
    return 0


def build_parser():
    ap = argparse.ArgumentParser(prog="golden.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("emit")
    e.add_argument("logs", nargs="*")
    e.add_argument("--out", required=True)
    e.add_argument("--run")
    e.add_argument("--name")
    e.add_argument("--excel", default=DEFAULT_EXCEL)
    e.add_argument("--exe", default=DEFAULT_EXE)
    e.add_argument("--drops-per-log", type=int, default=-1, help="-1 all, 0 none, N the first N reproduced calls")
    e.add_argument("--per-log", type=int, default=-1, help="-1 all, 0 none, N the first N reproduced event cases")
    e.add_argument("--no-verify", action="store_true")
    e.add_argument("--chain-check", action="store_true")
    e.add_argument("--predicted", action="store_true")
    e.add_argument("--drlg", action="store_true", help="observed DRLG window cases (outdoor OD0..OD1, maze MZ0..MZ1)")
    e.add_argument("--combat", action="store_true", help="observed combat event cases (EV0, MS0, MAS0)")
    e.add_argument("--ai", action="store_true", help="observed AI decision cases (first boundary + catalogue block)")
    e.add_argument("--frame", action="store_true", help="observed server-frame slice cases (WIN..WEND)")
    e.add_argument("--events", action="store_true", help="observed v2 event cases (auto-detect combat, ai, frame logs)")
    e.add_argument("--no-shield-log", help="comma-separated combat log stems with no shield equipped")
    e.add_argument("--all-windows", action="store_true", help="emit from every frame window, not only K1 counted windows")
    e.add_argument("--seeds", default="1")
    e.add_argument("--diffs", default="0,1,2")
    e.add_argument("--exps", default="0,1")
    e.add_argument("--levels")
    c = sub.add_parser("check")
    c.add_argument("set")
    c.add_argument("candidate", nargs="?")
    c.add_argument("--model", action="store_true", help="evaluate each case through its reviewed Python model")
    c.add_argument("--excel", default=DEFAULT_EXCEL)
    c.add_argument("--exe", default=DEFAULT_EXE)
    c.add_argument("--fields")
    c.add_argument("--limit", type=int, default=20)
    mo = sub.add_parser("model")
    mo.add_argument("set")
    mo.add_argument("--out", required=True)
    mo.add_argument("--excel", default=DEFAULT_EXCEL)
    mo.add_argument("--exe", default=DEFAULT_EXE)
    d = sub.add_parser("digest")
    d.add_argument("set", nargs="?")
    d.add_argument("--value", action="store_true")
    sub.add_parser("fields")
    co = sub.add_parser("coverage")
    co.add_argument("set")
    sa = sub.add_parser("sample")
    sa.add_argument("set")
    sa.add_argument("--out", required=True)
    sa.add_argument("--worlds", type=int, default=6)
    sa.add_argument("--drops", type=int, default=8)
    sa.add_argument("--drlg", type=int, default=0)
    sa.add_argument("--combat", type=int, default=0)
    sa.add_argument("--ai", type=int, default=0)
    sa.add_argument("--frame", type=int, default=0)
    m = sub.add_parser("merge")
    m.add_argument("sets", nargs="+")
    m.add_argument("--out", required=True)
    m.add_argument("--name")
    return ap


def main(argv):
    ns = build_parser().parse_args(argv[1:])
    if ns.cmd == "emit" and not ns.predicted and not ns.logs:
        raise SystemExit("emit: give logs, or --predicted")
    if ns.cmd == "digest" and not ns.value and not ns.set:
        raise SystemExit("digest: give a set file or --value")
    return {"emit": cmd_emit, "check": cmd_check, "model": cmd_model, "digest": cmd_digest, "fields": cmd_fields,
            "sample": cmd_sample, "merge": cmd_merge, "coverage": cmd_coverage}[ns.cmd](ns)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
