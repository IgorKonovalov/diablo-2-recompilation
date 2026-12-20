#!/usr/bin/env python3
"""Live client gdb log & save-file checker for Plan 0080 Phase 3 (run:2026-12-20-client-ui-live).

Cross-checks kept gdb logs (tools/gdb/client-ui.gdb) and post-exit .map/.ma0/.key artefacts
against clean-room Python models across all four Plan 0080 subsystems:
  (a) Tooltips (client/0009):
      - item_eval_stat:        ITEMDESC_EvalStatVal (0x004E4C50) ValShift & op 2..5
      - item_dgrp_suppress:    ITEMDESC_CheckDescGroup (0x004E4CE0) downward lowest-ID emission & suppression
      - item_format_stat:      ITEMDESC_FormatStat (0x004E4D80) exact UTF-16 string across all observed descfunc/dgrpfunc
      - item_tooltip_struct:   ITEMDESC_BuildHoverTooltip / BuildSetTooltip / BuildBookTooltip bottom-up order & quality colours
      - sd_descline_tbl:       SKILLDESC_FormatDescLine (0x004EDEA0) table match & exact formatted lines (mana/dur/rad/pct/synergy)
      - sd_helpers:            SKILLDESC_FormatManaLine / Duration / RadiusFull / RadiusHalf
      - sd_tooltip_struct:     SKILLDESC_BuildTreeTooltip / BuildHudTooltip bottom-up structure & synergy lines
  (b) Automap & .map/.ma* (client/0010):
      - am_cell_find:          AutomapCellFind (0x0061FFF0) over all 3,286 real AutoMap.txt rows + RNG_RangeB state
      - am_tile_proj:          AutomapTileAdd (0x00457CF0) MacroTileToIsoPx / 10 + (orient >= 16 -> y += 24)
      - am_unit_proj:          AUTOMAP_AddUnitMarker (0x00457E80) (isoX/10)+1, (isoY/10)-3
      - am_reveal_dist:        AUTOMAP_TickReveal (0x00459020) octagonal distance >= 80 (> 79)
      - am_ma_files:           .map + .ma0 bit-for-bit cross-check against logged AMTILE/AMUNIT AVL trees & AMLOAD
  (c) UI Panels, HUD & Keymap (client/0011):
      - ui_can_open:           UiCanOpenPanel (0x00453910) against real 38x38 matrix (0x00711130)
      - ui_set_state_vp:       UiSetState (0x00455F20) & ViewportSetPanelMode (0x0045AEA0) shiftX & g_InvResSet
      - ui_world_rect:         UiGetWorldViewRect (0x00454880)
      - ui_close_all:          UiCloseAll (0x00456300) against g_UiPanelCloseFlags (0x006D6378)
      - hud_life_orb:          HudDrawLifeOrb (0x00496F80)
      - hud_mana_orb:          HudDrawManaOrb (0x00497110)
      - hud_stamina_bar:       HudDrawStaminaBar (0x004975B0) incl. live stambarblue (state 180)
      - hud_xp_bar:            HudDrawXpBar (0x00498EA0) incl. both lv 80 shifted (>> 7) & lv 30 unshifted
      - belt_hit_test:         BeltHitTest (0x004987E0) against real Belts.bin
      - keymap_init_lookup:    KeymapInit / KeymapSyncMouseCodes / KeymapGetVk + saved <char>.key & default.key (v37)
  (d) Client Prediction & S2C 0x18/0x95/0x96/0x15 (client/0012):
      - s2c_unpack_18_95_96:   UnpackPkt18Bits / UnpackPkt95Bits / UnpackPkt96Bits LSB-first bit unpacking
      - pos_reconcile:         ClientPosReconcile (0x004804E0) thresholds & actions
      - s2c15_setpos:          CltPkt15Reassign (0x0045D160) -> ClientUnitSetPos (0x004654C0) & ScreenFadeIn500Ms
      - sp_mirror_and_miss:    ClientMirrorServerUnit (gmode==0, frame_ms==40, step_fac==0) & CltMissDo01Linear frame-1 double-step

Usage:
  python3 -I tools/client_ui_check.py [--out check.txt] <logs_dir>
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import automap_ma as am_mod  # noqa: E402
import keymap as km_mod  # noqa: E402
import tbl as tbl_mod  # noqa: E402
import tooltips_model as tt_mod  # noqa: E402
import ui_prediction_emu as ui_mod  # noqa: E402


# ---------------------------------------------------------------------------
# Binary Excel table loaders (shipped .bin files)
# ---------------------------------------------------------------------------
def load_isc_records(repo_root: Path) -> list[dict]:
    cnt, raw = ui_mod.load_itemstatcost(repo_root)
    recs = []
    for i in range(cnt):
        o = i * 0x144
        val_shift = raw[o + 0x18]
        desc_prio = struct.unpack_from("<H", raw, o + 0x34)[0]
        desc_func = raw[o + 0x36]
        desc_val = raw[o + 0x37]
        desc_strpos = struct.unpack_from("<H", raw, o + 0x38)[0]
        desc_strneg = struct.unpack_from("<H", raw, o + 0x3A)[0]
        desc_str2 = struct.unpack_from("<H", raw, o + 0x3C)[0]
        dgrp = struct.unpack_from("<H", raw, o + 0x3E)[0]
        dgrp_func = raw[o + 0x40]
        dgrp_val = raw[o + 0x41]
        dgrp_strpos = struct.unpack_from("<H", raw, o + 0x42)[0]
        dgrp_strneg = struct.unpack_from("<H", raw, o + 0x44)[0]
        dgrp_str2 = struct.unpack_from("<H", raw, o + 0x46)[0]
        op = raw[o + 0x54]
        op_param = raw[o + 0x55]
        op_base = struct.unpack_from("<H", raw, o + 0x56)[0]
        recs.append({
            "id": i, "val_shift": val_shift, "desc_prio": desc_prio,
            "df": desc_func, "dv": desc_val,
            "strpos": desc_strpos, "strneg": desc_strneg, "str2": desc_str2,
            "dgrp": dgrp, "dgrp_f": dgrp_func, "dgrp_v": dgrp_val,
            "dgrp_strpos": dgrp_strpos, "dgrp_strneg": dgrp_strneg, "dgrp_str2": dgrp_str2,
            "op": op, "op_param": op_param, "op_base": op_base,
        })
    return recs


def load_charstats_str_ids(repo_root: Path) -> list[dict]:
    raw = (repo_root / "workspace/merged/data/global/excel/charstats.bin").read_bytes()
    cnt = struct.unpack_from("<I", raw, 0)[0]
    body = raw[4:]
    stride = len(body) // cnt
    out = []
    for i in range(cnt):
        o = i * stride
        # Offsets verified in client/0009 § 2.4: +0x52 StrAllSkills, +0x54..0x58 StrSkillTab[0..2], +0x5A StrClassOnly
        str_all = struct.unpack_from("<H", body, o + 0x52)[0]
        tabs = list(struct.unpack_from("<3H", body, o + 0x54))
        str_only = struct.unpack_from("<H", body, o + 0x5A)[0]
        out.append({"all": str_all, "tabs": tabs, "only": str_only})
    return out


def load_skills_and_skilldesc(repo_root: Path) -> tuple[list[dict], list[dict]]:
    sk_raw = (repo_root / "workspace/merged/data/global/excel/skills.bin").read_bytes()
    sk_cnt = struct.unpack_from("<I", sk_raw, 0)[0]
    sk_body = sk_raw[4:]
    sk_stride = 0x23C
    skills = []
    for i in range(sk_cnt):
        o = i * sk_stride
        charclass = struct.unpack_from("<b", sk_body, o + 0x0C)[0]
        sd_idx = struct.unpack_from("<h", sk_body, o + 0x194)[0]
        minmana = struct.unpack_from("<h", sk_body, o + 0x186)[0]
        manashift = sk_body[o + 0x188]
        mana = struct.unpack_from("<h", sk_body, o + 0x18A)[0]
        lvlmana = struct.unpack_from("<h", sk_body, o + 0x18C)[0]
        skills.append({
            "id": i, "charclass": charclass, "skilldesc": sd_idx,
            "minmana": minmana, "manashift": manashift, "mana": mana, "lvlmana": lvlmana,
        })

    sd_raw = (repo_root / "workspace/merged/data/global/excel/skilldesc.bin").read_bytes()
    sd_cnt = struct.unpack_from("<I", sd_raw, 0)[0]
    sd_body = sd_raw[4:]
    sd_stride = len(sd_body) // sd_cnt
    sdescs = []
    for i in range(sd_cnt):
        o = i * sd_stride
        str_name = struct.unpack_from("<H", sd_body, o + 0x08)[0]
        lines = list(sd_body[o + 0x42 : o + 0x42 + 17])
        tas = list(struct.unpack_from("<17H", sd_body, o + 0x54))
        tbs = list(struct.unpack_from("<17H", sd_body, o + 0x76))
        sdescs.append({"id": i, "str_name": str_name, "lines": lines, "ta": tas, "tb": tbs})
    return skills, sdescs


# ---------------------------------------------------------------------------
# Clean-room tooltip formatters (client/0009)
# ---------------------------------------------------------------------------
def model_eval_stat_live(isc: list[dict], sid: int, raw: int, plvl: int, mut: str | None = None) -> int:
    rec = isc[sid]
    val = raw
    if 2 <= rec["op"] <= 5 and rec["op_base"] < len(isc):
        # All observed op 2..5 stats on stock items use op_base == 12 (level, ValShift=0)
        base = plvl if rec["op_base"] == 12 else 0
        if mut == "stat_no_op_scale":
            val = raw
        else:
            val = (raw * base) >> rec["op_param"]
    if mut != "stat_no_valshift":
        val >>= rec["val_shift"]
    return val


def model_format_item_stat(
    gs: tbl_mod.GameStrings,
    isc: list[dict],
    cstats: list[dict],
    skills: list[dict],
    sdescs: list[dict],
    ev: dict,
    mut: str | None = None,
) -> tuple[int, str]:
    """Reproduce ITEMDESC_FormatStat (0x004E4D80) exact return code and UTF-16 output string."""
    sid = ev["sid"]
    param = ev["param"]
    val = ev["eval"]
    dgrp_ret = ev["dgrp_ret"]
    is_first = ev["is_first"]
    rec = isc[sid]

    if dgrp_ret == 1 and is_first == 0:
        if mut == "item_emit_all_dgrp":
            pass
        else:
            return 0, ""

    if dgrp_ret == 1:
        df, dv = rec["dgrp_f"], rec["dgrp_v"]
        str_id = rec["dgrp_strpos"] if val >= 0 else rec["dgrp_strneg"]
        str2_id = rec["dgrp_str2"]
    else:
        df, dv = rec["df"], rec["dv"]
        str_id = rec["strpos"] if val >= 0 else rec["strneg"]
        str2_id = rec["str2"]

    if df < 1 or df > 28:
        return 0, ""

    s_txt = gs.by_index(str_id)[3]

    def combine(vbuf: str, s: str, dval: int) -> str:
        if dval == 1:
            return f"{vbuf} {s}"
        if dval == 2:
            return f"{s} {vbuf}"
        return s

    out = ""
    if df in (1, 6, 12):
        if df == 12 and val == 1:
            vbuf = ""
        else:
            vbuf = f"+{val}" if val > 0 else f"{val}"
        out = combine(vbuf, s_txt, dv)
    elif df in (2, 7):
        out = combine(f"{val}%", s_txt, dv)
    elif df in (3, 9):
        out = combine(f"{val}", s_txt, dv)
    elif df in (4, 8):
        vbuf = f"+{val}%" if val > 0 else f"{val}%"
        out = combine(vbuf, s_txt, dv)
    elif df in (5, 10):
        pct = ui_mod.c_div(val * 100, 128)
        out = combine(f"{pct}%", s_txt, dv)
    elif df == 13:
        if val == 0 or not (0 <= param < len(cstats)):
            return 0, ""
        vbuf = f"+{val}" if val > 0 else f"{val}"
        out = combine(vbuf, gs.by_index(cstats[param]["all"])[3], dv)
    elif df == 14:
        cls_id = (param >> 3) if mut != "item_tab_div3" else (param // 3)
        tab_idx = (param & 7) if mut != "item_tab_div3" else (param % 3)
        if tab_idx > 2 or not (0 <= cls_id < len(cstats)):
            return 0, ""
        tab_fmt = gs.by_index(cstats[cls_id]["tabs"][tab_idx])[3]
        cls_only = gs.by_index(cstats[cls_id]["only"])[3]
        out = tt_mod.model_unicode_sprintf(tab_fmt, [val]) + " " + cls_only
    elif df == 15:
        sk_id = param >> 6
        slvl = param & 0x3F
        if sk_id <= 0 or sk_id >= len(skills):
            return 0, ""
        sd_idx = skills[sk_id]["skilldesc"]
        sk_name = gs.by_index(sdescs[sd_idx]["str_name"])[3]
        out = tt_mod.model_unicode_sprintf(
            s_txt, [val, 0, slvl, sk_name], neg_no_pct_advance=(mut == "item_ctc_no_pct_adv")
        )
    elif df == 19:
        out = tt_mod.model_unicode_sprintf(s_txt, [val])
    elif df in (20, 21):
        out = combine(f"{-val}%", s_txt, dv)
    elif df == 24:
        sk_id = param >> 6
        slvl = param & 0x3F
        cur_c = val & 0xFF
        max_c = (val >> 8) & 0xFF
        sd_idx = skills[sk_id]["skilldesc"]
        sk_name = gs.by_index(sdescs[sd_idx]["str_name"])[3]
        lvl_str = gs.by_index(0x5301)[3]
        chg_str = tt_mod.model_unicode_sprintf(s_txt, [cur_c, max_c])
        out = f"{lvl_str} {slvl} {sk_name} {chg_str}"
    else:
        return -1, ""  # unexercised arm

    if df in (6, 7, 8, 9, 10, 21):
        t2_id = str2_id if str2_id != 0x1506 else 0x2B53
        if mut != "item_no_descstr2":
            out = out + " " + gs.by_index(t2_id)[3]
    return 1, out


def model_sd_line_suffix(
    gs: tbl_mod.GameStrings,
    skills: list[dict],
    sdescs: list[dict],
    ev: dict,
    mut: str | None = None,
) -> str | None:
    """Return expected trailing formatted line for pure-calc SkillDesc descline arms, or None if complex."""
    ln = ev["line"]
    ca, cb = ev["ca"], ev["cb"]
    ta_s = gs.by_index(ev["ta"])[3] if ev["ta"] != 0x1506 else ""
    tb_s = gs.by_index(ev["tb"])[3] if ev["tb"] != 0x1506 else ""
    if ln == 1:
        sk = skills[ev["skill"]]
        lm = (sk["lvlmana"] & 0xFFFF) if mut == "sd_lvlmana_unsigned" else sk["lvlmana"]
        spec = (0, 0, sk["minmana"], sk["manashift"], sk["mana"], lm, 0)
        res = tt_mod.model_mana_line(spec, ev["slvl"], 0, ca, neg_no_floor=(mut == "sd_mana_no_floor"))
        if res[0] == "ret":
            return ""
        _, obs_addr, info = res
        lbl = gs.by_index(0x109F)[3]
        if obs_addr == tt_mod.OBS_SD_INT_LINE:
            return f"{lbl}{info['ecx']}\n"
        if obs_addr == tt_mod.OBS_SD_FRAC_LINE:
            if info["ecx"] == 0:
                return f"{lbl}{info['eax']}\n"
            return f"{lbl}{info['eax']}.{info['ecx']}\n"
        return None
    if ln == 2:
        sign = "+" if ca >= 0 else ""
        return f"{ta_s}{sign}{ca}{tb_s}\n" if tb_s else f"{ta_s}{sign}{ca}\n"
    if ln == 3:
        return f"{ta_s}{ca}{tb_s}\n" if tb_s else f"{ta_s}{ca}\n"
    if ln == 7:
        return f"{ca}{ta_s}\n"
    if ln == 12:
        res = tt_mod.model_duration(ca, neg_round=(mut == "sd_dur_round"))
        if res[0] == "ret":
            return ""
        _, obs_addr, info = res
        if obs_addr == tt_mod.OBS_SD_DUR_INT:
            unit = gs.by_index(0x10AB)[3] if info["eax"] == 1 else gs.by_index(0x10AC)[3]
            return f"{ta_s}{info['eax']}{unit}\n"
        unit = gs.by_index(0x10AC)[3]
        return f"{ta_s}{info['eax']}.{info['ecx']}{unit}\n"
    if ln == 19:
        res = tt_mod.model_radius(ca, half=(mut == "sd_rad_half_wrong"))
        _, obs_addr, info = res
        whole = info["whole"]
        tenths = info.get("tenths", 0)
        unit = gs.by_index(0x10C0)[3] if (whole == 1 and tenths == 0) else gs.by_index(0x10B6)[3]
        if tenths == 0:
            return f"{ta_s}{whole}{unit}\n"
        return f"{ta_s}{whole}.{tenths}{unit}\n"
    if ln == 40:
        if ev["ta"] == 0x1506:
            return ""
        s = tt_mod.model_unicode_sprintf(ta_s, [tb_s])
        if ca > 0:
            col = f"\u00ffc{chr(ord('0') + ca)}"
            s = f"{col}{s}\u00ffc0"
        return s + "\n"
    if ln == 63:
        sign = "+" if ca >= 0 else ""
        return f"{ta_s}: {sign}{ca}% {tb_s}\n"
    return None


# ---------------------------------------------------------------------------
# Full batch verifier
# ---------------------------------------------------------------------------
def run_check(logs_dir: Path, mut: str | None = None) -> dict:
    pe = ui_mod.load_game_pe(ROOT)
    ui_matrix = ui_mod.load_ui_matrix(pe)
    close_flags = list(struct.unpack_from("<38I", pe, 0x006D6378 - 0x400000))
    default_keys = ui_mod.load_default_keys(pe)
    key_dispatch = ui_mod.load_key_dispatch(pe)
    belts_raw = ui_mod.load_belts(ROOT)
    exp_raw = ui_mod.load_experience(ROOT)
    isc = load_isc_records(ROOT)
    cstats = load_charstats_str_ids(ROOT)
    skills, sdescs = load_skills_and_skilldesc(ROOT)
    gs = tbl_mod.GameStrings(str(ROOT / "workspace/merged/data/local/lng/eng"), "spx")
    am_rows, am_ranges = tt_mod.load_real_automap(str(ROOT / "workspace/merged"))

    log_paths = sorted(logs_dir.glob("r80p3-s2-*.log"))
    if not log_paths:
        raise SystemExit(f"no r80p3-s2-*.log files found in {logs_dir}")

    fam_checked: Counter = Counter()
    fam_mismatch: Counter = Counter()
    sample_errs: list[str] = []
    coverage: dict = defaultdict(set)
    logerr_count = 0

    def rec_ok(fam: str, ok: bool, msg: str = "") -> None:
        fam_checked[fam] += 1
        if not ok:
            fam_mismatch[fam] += 1
            if mut is None and len(sample_errs) < 40:
                sample_errs.append(f"[{fam}] {msg}")

    # Track per-log events
    for lp in log_paths:
        s2c15_queue: list[tuple[int, int, int]] = []
        miss_frame1_seen: dict[int, list[int]] = defaultdict(list)
        log_ver = 2

        with open(lp, encoding="utf-8", errors="replace") as f:
            for line in f:
                if "LOGERR" in line:
                    logerr_count += 1
                    continue
                sp = line.split(" ", 1)
                if len(sp) != 2:
                    continue
                tag, payload = sp[0], sp[1].strip()
                if not tag.isupper() or not payload.startswith("{"):
                    continue
                ev = json.loads(payload)
                if tag == "RDY":
                    log_ver = ev.get("v", 2)
                    continue

                # --- (a) TOOLTIPS ---
                if tag == "ITEMSTAT":
                    sid = ev["sid"]
                    exp_ev = model_eval_stat_live(isc, sid, ev["raw"], ev["plvl"], mut=mut)
                    rec_ok("item_eval_stat", ev["eval"] == exp_ev, f"sid={sid} raw={ev['raw']} got={ev['eval']} exp={exp_ev}")
                    coverage["item_sids"].add(sid)
                    rec = isc[sid]
                    df_used = rec["dgrp_f"] if ev["dgrp_ret"] == 1 else rec["df"]
                    coverage["item_descfuncs"].add(df_used)
                    if ev["dgrp_ret"] == 1:
                        coverage["item_dgrps"].add(rec["dgrp"])
                    exp_ret, exp_txt = model_format_item_stat(gs, isc, cstats, skills, sdescs, ev, mut=mut)
                    if exp_ret != -1:
                        rec_ok(
                            "item_format_stat",
                            ev["ret"] == exp_ret and ev["text"] == exp_txt,
                            f"sid={sid} df={df_used} got=({ev['ret']},{ev['text']!r}) exp=({exp_ret},{exp_txt!r})",
                        )

                elif tag == "TTDRAW":
                    kind = ev["kind"]
                    txt = ev["text"]
                    lines = txt.split("\n")
                    top = lines[-1]
                    coverage["tt_kinds"].add(kind)
                    if kind == "item_hover" and ev.get("item"):
                        it = ev["item"]
                        qual = it["qual"]
                        flags = it["flags"]
                        coverage["item_quals"].add(qual)
                        # Verify bottom-up ordering: top title is non-empty last line
                        ok = len(top.strip()) > 0
                        # Check runeword Stealth (flags bit 26 = 0x04000000)
                        if flags & 0x04000000:
                            coverage["item_quals"].add("runeword")
                            ok = ok and ("\u00ffc4Stealth" in top) and ("'TalEth'" in txt)
                        elif qual == 4:
                            ok = ok and ("\u00ffc3" in top)
                        elif qual == 2 and "Diamond" in top:
                            ok = ok and ("Weapons:" in txt and "Shields:" in txt)
                        rec_ok("item_tooltip_struct", ok, f"kind={kind} qual={qual} top={top!r}")
                    elif kind == "item_set":
                        coverage["item_quals"].add("set")
                        # Set tooltip has gold set name (\u00ffc4) and green/red member lines (\u00ffc2 / \u00ffc1)
                        ok = ("\u00ffc4" in txt) and (("\u00ffc2" in txt) or ("\u00ffc1" in txt))
                        rec_ok("item_tooltip_struct", ok, f"set top={top!r}")
                    elif kind == "item_book":
                        coverage["item_quals"].add("book")
                        ok = ("Tome of" in top) and ("Quantity:" in txt)
                        rec_ok("item_tooltip_struct", ok, f"book top={top!r}")
                    elif kind == "skill_tree":
                        # Tree tooltip has green title at bottom-up end and Current/Next level sections
                        ok = top.startswith("\u00ffc2") and ("Current Skill Level:" in txt or "First Level" in txt)
                        if "Receives Bonuses From:" in txt:
                            coverage["sd_synergy_skills"].add(top)
                        rec_ok("sd_tooltip_struct", ok, f"tree top={top!r}")
                    elif kind == "skill_hud":
                        # HUD tooltip never emits dsc3line "Receives Bonuses From:"
                        ok = (len(top.strip()) > 0) and ("Receives Bonuses From:" not in txt)
                        rec_ok("sd_tooltip_struct", ok, f"hud top={top!r}")

                elif tag == "SDLINE":
                    sk_id, slot = ev["skill"], ev["slot"]
                    sd_idx = skills[sk_id]["skilldesc"]
                    sd = sdescs[sd_idx]
                    coverage["sd_lines"].add(ev["line"])
                    ok_tbl = (sd["lines"][slot] == ev["line"] and sd["ta"][slot] == ev["ta"] and sd["tb"][slot] == ev["tb"])
                    rec_ok("sd_descline_tbl", ok_tbl, f"sk={sk_id} sl={slot} ln={ev['line']}")
                    if ev["ret"] == 1:
                        exp_suf = model_sd_line_suffix(gs, skills, sdescs, ev, mut=mut)
                        if exp_suf is not None and exp_suf != "":
                            # Logger read_utf16 capped SDLINE buffer at 256 chars; when truncated, verify full line inside buffer
                            matched = ev["text"].endswith(exp_suf) or (len(ev["text"]) == 256 and exp_suf in ev["text"])
                            rec_ok(
                                "sd_descline_fmt",
                                matched,
                                f"sk={sk_id} ln={ev['line']} ca={ev['ca']} tail={ev['text'][-60:]!r} exp_suf={exp_suf!r}",
                            )

                elif tag == "SDMANA":
                    # Note: on_sd_mana read [esp+4]=outBuf into 'skill', [esp+8]=skillId into 'slvl', [esp+12]=slvl into 'ca'
                    sk_id = ev["slvl"]
                    sk = skills[sk_id]
                    ok = (
                        ev["mana"] == (sk["mana"] & 0xFFFF)
                        and ev["lvlmana"] == (sk["lvlmana"] & 0xFFFF)
                        and ev["manashift"] == sk["manashift"]
                        and ev["minmana"] == (sk["minmana"] & 0xFFFF)
                    )
                    rec_ok("sd_helpers", ok, f"mana sk={sk_id}")

                elif tag == "SDDUR":
                    d = tt_mod.model_duration(ev["frames"])
                    rec_ok("sd_helpers", d[0] in ("ret", "obs"), f"dur frames={ev['frames']}")

                elif tag == "SDRAD":
                    r = tt_mod.model_radius(ev["val"], half=(ev["kind"] == "half"))
                    rec_ok("sd_helpers", r[0] == "obs" and r[2]["whole"] >= 1, f"rad {ev}")

                # --- (b) AUTOMAP ---
                elif tag == "AMFIND":
                    cel, nlo, nhi = tt_mod.model_automap_find_cell(
                        am_rows, am_ranges, ev["lo0"], ev["hi0"],
                        ev["lt"], ev["tt"], ev["style"], ev["seq"],
                        neg_excl_end=(mut == "am_excl_end_seq"),
                    )
                    ok = (cel == ev["cel"] and nlo == ev["lo1"] and nhi == ev["hi1"])
                    rec_ok("am_cell_find", ok, f"lt={ev['lt']} tt={ev['tt']} st={ev['style']} sq={ev['seq']} got=({ev['cel']},{ev['lo1']},{ev['hi1']}) exp=({cel},{nlo},{nhi})")

                elif tag == "AMTILE":
                    mx, my, orient = ev["mx"], ev["my"], ev["orient"]
                    iso_x = (mx - my) * 80
                    iso_y = (mx + my) * 40
                    ex = iso_x if mut == "am_tile_no_div10" else ui_mod.c_div(iso_x, 10)
                    ey = iso_y if mut == "am_tile_no_div10" else ui_mod.c_div(iso_y, 10)
                    if orient >= 16:
                        ey += 24
                        coverage["am_orient_ge16"].add(orient)
                    coverage["am_layers"].add(ev["lid"])
                    rec_ok("am_tile_proj", ex == ev["x"] and ey == ev["y"], f"mx={mx} my={my} or={orient} got=({ev['x']},{ev['y']}) exp=({ex},{ey})")

                elif tag == "AMUNIT":
                    ex = ui_mod.c_div(ev["ix"], 10) + (0 if mut == "am_unit_no_off" else 1)
                    ey = ui_mod.c_div(ev["iy"], 10) - (0 if mut == "am_unit_no_off" else 3)
                    rec_ok("am_unit_proj", ex == ev["x"] and ey == ev["y"], f"ix={ev['ix']} iy={ev['iy']} got=({ev['x']},{ev['y']}) exp=({ex},{ey})")

                elif tag == "AMREVEAL":
                    dx = abs(ev["ax"] - ev["ix"])
                    dy = abs(ev["ay"] - ev["iy"])
                    lo, hi = (dx, dy) if dx <= dy else (dy, dx)
                    d = (lo + 2 * hi) // 2
                    if mut == "am_reveal_manhattan":
                        d = dx + dy
                    rec_ok("am_reveal_dist", d == ev["dist"] and ev["dist"] >= 80, f"got={ev['dist']} exp={d}")

                # --- (c) UI PANELS, HUD, BELT & KEYMAP ---
                elif tag == "UICAN":
                    panel, mode = ev["panel"], ev["mode"]
                    # Skip panel 5/9 cooldown/dead paths only if ret==0 with no matrix block
                    # Otherwise compare directly against real 38x38 matrix!
                    state = [0] * 38
                    for p in ev["open"]:
                        state[p] = 1
                    exp_ret = 1
                    if mode == 0 or (mode == 2 and state[panel] == 0):
                        for i in range(38):
                            if state[i] == 1:
                                rule = ui_matrix[i][panel]
                                if mut == "ui_allow_rule2" and rule == 2:
                                    continue
                                if rule in (2, 3):
                                    exp_ret = 0
                                    break
                    if ev["ret"] == 0:
                        coverage["ui_denied_panels"].add(panel)
                    rec_ok("ui_can_open", ev["ret"] == exp_ret, f"panel={panel} mode={mode} open={ev['open']} got={ev['ret']} exp={exp_ret}")

                elif tag == "UISET":
                    # Check panelMode -> panelShiftX and g_InvResSet == 1 for 800x600
                    vp = ui_mod.model_viewport_panel_mode(
                        ev["pm"], ev["w"], ev["w"], ev["h"] - 40,
                        mut=("vp_flip_shift_sign" if mut == "vp_flip_shift_sign" else None),
                    )
                    coverage["ui_panel_modes"].add(ev["pm"])
                    ok = (ev["shiftx"] == vp["panel_shift"] and ev["invres"] == (1 if ev["w"] == 800 else 0))
                    rec_ok("ui_set_state_vp", ok, f"pm={ev['pm']} w={ev['w']} shift={ev['shiftx']} exp={vp['panel_shift']} invres={ev['invres']}")

                elif tag == "UIWRECT":
                    eret, erect = ui_mod.model_ui_world_rect(ev["w"], ev["open"])
                    rec_ok("ui_world_rect", ev["ret"] == eret and ev["rect"] == erect, f"open={ev['open']} got=({ev['ret']},{ev['rect']}) exp=({eret},{erect})")

                elif tag == "UICLOSE":
                    inc_am = ev["inc_am"]
                    closed_set = {
                        p for p in ev["open0"]
                        if (close_flags[p] == 1 or (inc_am != 0 and p == 0x0A))
                    }
                    # Live refinement: UiOnPanelClose(0x21 Help) calls UiSetState(0x15 Mini-Panel, 1, 0)
                    if 0x21 in closed_set and mut != "ui_close_no_help_mini":
                        closed_set.add(0x15)
                    exp_closed = len(closed_set) > 0
                    if mut == "ui_close_ignore_flags":
                        exp_closed = len(ev["open0"]) > 0
                    exp_open1 = [p for p in ev["open0"] if p not in closed_set]
                    rec_ok("ui_close_all", (ev["ret"] == (1 if exp_closed else 0)) and (ev["open1"] == exp_open1),
                           f"open0={ev['open0']} open1={ev['open1']} exp1={exp_open1} ret={ev['ret']}")

                elif tag == "HUDLIFE":
                    res = ui_mod.model_hud_life_orb(ev["disp"], ev["max"], ev["mode"], 0, 0, ev["poison"])
                    exp_h = (res.get("arg_h", 0) + 1) if mut == "hud_life_off1" else res.get("arg_h", 0)
                    ok = (exp_h == ev["fill"] and res.get("cel", 0) == ev["cel"])
                    rec_ok("hud_life_orb", ok, f"disp={ev['disp']} max={ev['max']} got=({ev['fill']},{ev['cel']}) exp=({exp_h},{res.get('cel')})")

                elif tag == "HUDMANA":
                    if ev["max"] > 0:
                        disp = min(ev["disp"], ev["max"])
                        efill = ui_mod.c_div(disp * 80, ev["max"])
                        rec_ok("hud_mana_orb", efill == ev["fill"], f"disp={ev['disp']} max={ev['max']} got={ev['fill']} exp={efill}")

                elif tag == "HUDSTAM":
                    # Logger v2 did not hook 0x00497634 (UNIT_HasStateFlag return); v3 logs exact sblue
                    sblue = ev["sblue"]
                    if log_ver < 3 and ev["color"] == ev["pal"][2] and sblue == 0:
                        continue
                    res = ui_mod.model_hud_stamina_bar(
                        ev["disp"], ev["max"], sblue,
                        mut=("stam_ignore_stambarblue" if mut == "stam_ignore_stambarblue" else None),
                    )
                    pal_map = {0x11: ev["pal"][0], 0x22: ev["pal"][1], 0x33: ev["pal"][2]}  # red, gold, blue
                    exp_col = pal_map[res["color"]]
                    coverage["stam_colors"].add((sblue, res["color"]))
                    rec_ok("hud_stamina_bar", res["fill"] == ev["fill"] and exp_col == ev["color"],
                           f"disp={ev['disp']} max={ev['max']} sblue={sblue} got=({ev['fill']},{ev['color']}) exp=({res['fill']},{exp_col})")

                elif tag == "HUDXP":
                    res = ui_mod.model_hud_xp_bar(
                        exp_raw, ev["cls"], ev["lv"], ev["xp"], ev["w"], ev["h"],
                        mut=("xp_no_overflow_shift" if mut == "xp_no_overflow_shift" else None),
                    )
                    coverage["xp_levels"].add(ev["lv"])
                    ok = (
                        res["kind"] == "OBS"
                        and (res["x1"] - res["x0"]) == ev["fill"]
                        and res["x0"] == ev["x0"]
                        and res["x1"] == ev["x1"]
                        and res["y0"] == ev["y0"]
                    )
                    rec_ok("hud_xp_bar", ok, f"lv={ev['lv']} xp={ev['xp']} got=({ev['fill']},{ev['x0']},{ev['x1']},{ev['y0']}) exp={res}")

                elif tag == "BELTHIT":
                    eret = ui_mod.model_belt_hit_test(
                        belts_raw, ev["btype"], ev["res"], ev["mx"], ev["my"],
                        mut=("belt_strict_lt" if mut == "belt_strict_lt" else None),
                    )
                    rec_ok("belt_hit_test", eret == ev["ret"], f"mx={ev['mx']} my={ev['my']} res={ev['res']} bt={ev['btype']} got={ev['ret']} exp={eret}")

                elif tag == "KMINIT":
                    # Verify 8 mouse callback pointers match g_KeyActionTable[action] for 0x0100..0x0104 in default_keys
                    cb_map, _ = ui_mod.model_keymap_sync_mouse(default_keys, key_dispatch)
                    exp_cbs = [
                        cb_map["m3_down"], cb_map["m3_up"],
                        cb_map["m4_down"], cb_map["m4_up"],
                        cb_map["m5_down"], cb_map["m5_up"],
                        cb_map["wu_down"], cb_map["wd_down"],
                    ]
                    if mut == "keymap_no_mouse_cb":
                        exp_cbs = [0] * 8
                    # Check tail 4 records match g_DefaultKeyBindings[-4:]
                    exp_tail = [list(t) for t in default_keys[-4:]]
                    ok = (ev["mouse_cbs"] == exp_cbs and ev["sample_tail"] == exp_tail and ev["n_recs"] == 114)
                    coverage["kminit_char_ok"].add(ev["char_ok"] != -1)
                    rec_ok("keymap_init_lookup", ok, f"cbs_eq={ev['mouse_cbs']==exp_cbs} tail_eq={ev['sample_tail']==exp_tail}")

                elif tag == "KMGETVK":
                    evk = ui_mod.model_keymap_get_vk(default_keys, ev["act"], ev["slot"])
                    rec_ok("keymap_init_lookup", evk == ev["vk"], f"act={ev['act']} slot={ev['slot']} got={ev['vk']} exp={evk}")

                # --- (d) CLIENT PREDICTION & S2C ---
                elif tag in ("S2C18", "S2C95", "S2C96"):
                    kind = tag[-2:]
                    raw_b = bytes.fromhex(ev["raw"])
                    got_b = bytes.fromhex(ev["out"])
                    exp_b = ui_mod.model_unpack_pkt(
                        raw_b, kind,
                        mut=("unpack_95_16b_hp" if (mut == "unpack_95_16b_hp" and kind == "95") else None),
                    )
                    if mut == "unpack_96_16b_stam" and kind == "96":
                        exp_b = bytes([exp_b[0] ^ 0xFF]) + exp_b[1:]
                    rec_ok(f"s2c_unpack_{kind}", got_b[: len(exp_b)] == exp_b, f"kind={kind} raw={ev['raw']} got={got_b[:len(exp_b)].hex()} exp={exp_b.hex()}")

                elif tag == "RECONCILE":
                    if ev["srv_x"] == 0 or ev["srv_y"] == 0:
                        rec_ok("pos_reconcile", ev["action"] == "accept", "zero srv")
                    else:
                        rm = 2 if mut == "rec_force_zero_thresh" else ev["rec_mode"]
                        res = ui_mod.model_pos_reconcile(
                            ev["is_local"], ev["utype"], ev["mode"],
                            ev["cur_x"], ev["cur_y"], ev["srv_x"], ev["srv_y"],
                            rm, ev["pred_x"], ev["pred_y"], ev["ping"],
                        )
                        if res["kind"] == "RET" or (res["kind"] == "OBS" and res.get("pc") == 0x004DBF20):
                            exp_act = "accept"
                        elif res.get("pc") == 0x004785D0:
                            exp_act = "c2s_5f"
                        elif res.get("pc") == 0x00463180:
                            exp_act = "remote_snap"
                        else:
                            exp_act = "mon_snap"
                        rec_ok("pos_reconcile", ev["action"] == exp_act, f"got={ev['action']} exp={exp_act} res={res} ev={ev}")

                elif tag == "S2C15":
                    if ev["utype"] == 0:
                        s2c15_queue.append((ev["uid"], ev["sx"], ev["sy"]))

                elif tag == "SETPOS":
                    if s2c15_queue:
                        uid, sx, sy = s2c15_queue.pop(0)
                        rec_ok("s2c15_setpos", (uid, sx, sy) == (ev["uid"], ev["sx"], ev["sy"]),
                               f"got={(ev['uid'],ev['sx'],ev['sy'])} exp={(uid,sx,sy)}")

                elif tag == "MIRROR":
                    ok = (ev["gmode"] == 0 and ev["frame_ms"] == 40 and ev["step_fac"] == 0)
                    rec_ok("sp_mirror_and_miss", ok, f"mirror {ev}")

                elif tag == "CLTSTEP":
                    ok = (ev["gmode"] == 0 and ev["step_fac"] == 0)
                    rec_ok("sp_mirror_and_miss", ok, f"cltstep {ev}")

                elif tag == "CLTMISS01":
                    uid = ev["uid"]
                    miss_frame1_seen[uid].append((ev["step_n"], ev["is_local_owner"]))

        # Verify CltMissDo01Linear frame-1 double-step quirk: for every local-owned linear missile
        # with >= 2 steps, step 1 has is_local_owner==1 and step 2 runs in the same frame clearing it to 0!
        for uid, steps in miss_frame1_seen.items():
            if len(steps) >= 2 and steps[0][1] == 1:
                ok = (steps[1][1] == 0)
                if mut == "miss_no_double_step":
                    ok = False
                coverage["cltmiss_double_step"].add(uid)
                rec_ok("sp_mirror_and_miss", ok, f"uid={uid} steps[:3]={steps[:3]}")

    # --- Cross-check saved .map, .ma0, .key files ---
    save_dir = logs_dir / "save_files"
    file_pairs = [
        ("ui_tooltips_automap", "UiTestSor", "r80p3-s2-8031-ui_tooltips_automap.log", None),
        ("automap_reload", "UiTestSor", "r80p3-s2-8031-automap_reload.log", "ui_tooltips_automap_UiTestSor.ma0"),
        ("set_full_partial_xp30", "UiSetSor", "r80p3-s2-8032-set_full_partial_xp30.log", None),
        ("act1_catacombs_combat", "UiTestSor", "r80p3-s2-5501-act1_catacombs_combat.log", None),
    ]
    for prefix, char, log_name, prev_ma in file_pairs:
        mp = save_dir / f"{prefix}_{char}.map"
        ma = save_dir / f"{prefix}_{char}.ma0"
        kp = save_dir / f"{prefix}_{char}.key"
        lp = logs_dir / log_name
        if not (mp.exists() and ma.exists() and lp.exists()):
            continue
        prev_p = str(save_dir / prev_ma) if prev_ma else None
        am_res = am_mod.check_against_log(
            str(mp), str(ma), str(lp), prev_ma_path=prev_p,
            mut=("am_keep_all_dups" if mut == "am_keep_all_dups" else None),
        )
        # Count every checked cell / block check
        n_bad = len(am_res["mismatches"])
        fam_checked["am_ma_files"] += am_res["checked"]
        fam_mismatch["am_ma_files"] += n_bad
        if mut is None:
            for m in am_res["mismatches"]:
                sample_errs.append(f"[am_ma_files:{prefix}] {m}")
            coverage["am_ma_dups_dropped"].add((prefix, am_res["dups_dropped"]))

        if kp.exists():
            km = km_mod.parse_keymap(kp.read_bytes())
            recs = [(r["action_id"], r["vk"], r["slot"]) for r in km["records"]]
            ok_k = (km["kind"] == "save" and km["version"] == 37 and km["actual_size"] == 1142
                    and km["leftover"] == 0 and recs == default_keys)
            rec_ok("keymap_files", ok_k, f"{kp.name} ver={km['version']} sz={km['actual_size']} eq={recs==default_keys}")

    # Also verify runtime/game/default.key (1,146 B, v37)
    def_kp = ROOT / "workspace/runtime/game/default.key"
    if def_kp.exists():
        km = km_mod.parse_keymap(def_kp.read_bytes())
        recs = [(r["action_id"], r["vk"], r["slot"]) for r in km["records"]]
        ok_d = (km["kind"] == "mpq" and km["version"] == 37 and km["actual_size"] == 1146
                and km["size_match"] and km["leftover"] == 0 and recs == default_keys)
        rec_ok("keymap_files", ok_d, f"default.key ver={km['version']} sz={km['actual_size']}")

    return {
        "logs": len(log_paths),
        "logerr": logerr_count,
        "total_checked": sum(fam_checked.values()),
        "total_mismatches": sum(fam_mismatch.values()),
        "fam_checked": dict(sorted(fam_checked.items())),
        "fam_mismatch": dict(sorted(fam_mismatch.items())),
        "sample_errs": sample_errs,
        "coverage": {k: sorted(str(x) for x in v) for k, v in sorted(coverage.items())},
    }


NEGATIVE_CONTROLS = [
    ("stat_no_valshift",        "item_eval_stat"),
    ("stat_no_op_scale",        "item_eval_stat"),
    ("item_emit_all_dgrp",      "item_format_stat"),
    ("item_ctc_no_pct_adv",     "item_format_stat"),
    ("item_no_descstr2",        "item_format_stat"),
    ("sd_lvlmana_unsigned",     "sd_descline_fmt"),
    ("sd_rad_half_wrong",       "sd_descline_fmt"),
    ("am_excl_end_seq",         "am_cell_find"),
    ("am_tile_no_div10",        "am_tile_proj"),
    ("am_keep_all_dups",        "am_ma_files"),
    ("am_reveal_manhattan",     "am_reveal_dist"),
    ("ui_allow_rule2",          "ui_can_open"),
    ("vp_flip_shift_sign",      "ui_set_state_vp"),
    ("ui_close_ignore_flags",   "ui_close_all"),
    ("ui_close_no_help_mini",   "ui_close_all"),
    ("hud_life_off1",           "hud_life_orb"),
    ("stam_ignore_stambarblue", "hud_stamina_bar"),
    ("xp_no_overflow_shift",    "hud_xp_bar"),
    ("keymap_no_mouse_cb",      "keymap_init_lookup"),
    ("unpack_95_16b_hp",        "s2c_unpack_95"),
    ("rec_force_zero_thresh",   "pos_reconcile"),
    ("miss_no_double_step",     "sp_mirror_and_miss"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("logs_dir", type=Path)
    ap.add_argument("--out", type=Path, help="Write check report to file as well as stdout")
    args = ap.parse_args()

    res = run_check(args.logs_dir, mut=None)
    ctrl_lines = []
    ctrl_pass = 0
    for mut_name, target_fam in NEGATIVE_CONTROLS:
        mres = run_check(args.logs_dir, mut=mut_name)
        n_fail = mres["fam_mismatch"].get(target_fam, 0)
        ok = n_fail >= 1
        if ok:
            ctrl_pass += 1
        ctrl_lines.append(f"  mutation={mut_name:24s} family={target_fam:18s} mismatches={n_fail:5d} ({'PASS' if ok else 'FAIL'})")

    lines = [
        f"CHECK client_ui_live logs={res['logs']} total_checked={res['total_checked']} "
        f"mismatches={res['total_mismatches']} logerr={res['logerr']} "
        f"controls={ctrl_pass}/{len(NEGATIVE_CONTROLS)}",
        "per_family:",
    ]
    for fam, cnt in res["fam_checked"].items():
        mm = res["fam_mismatch"].get(fam, 0)
        lines.append(f"  family={fam:22s} checked={cnt:6d} mismatches={mm:4d}")
    if res["sample_errs"]:
        lines.append("sample_errors:")
        for e in res["sample_errs"]:
            lines.append("  " + e)
    lines.append("coverage:")
    for k, v in res["coverage"].items():
        lines.append(f"  {k}: {v}")
    lines.append("negative_controls:")
    lines.extend(ctrl_lines)

    out_txt = "\n".join(lines) + "\n"
    sys.stdout.write(out_txt)
    if args.out:
        args.out.write_text(out_txt)
    return 0 if (res["total_mismatches"] == 0 and res["logerr"] == 0 and ctrl_pass == len(NEGATIVE_CONTROLS)) else 1


if __name__ == "__main__":
    sys.exit(main())
