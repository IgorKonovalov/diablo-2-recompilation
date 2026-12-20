#!/usr/bin/env python3
"""ADR-0015 / ADR-0021 p-code emulation harness and independent Python models for Plan 0080 Phase 2c.

Exercises Game.exe's own unmodified code via tools/ghidra.sh emuboundary across 15 families:
  UI Panel State Machine:
    - 0x00454880 (sub_00454880_UiGetWorldViewRect): left/right/full-screen visible world rect
    - 0x00453910 (sub_00453910_UiCanOpenPanel): 38x38 mutual-exclusion matrix + modal lock
    - 0x0045AEA0 (sub_0045AEA0_ViewportSetPanelMode): panelMode 0..3 -> g_PanelShiftX & rect
  HUD Controls & Belt Hit-Testing:
    - 0x00496F80 (sub_00496F80_HudDrawLifeOrb): 80 px life orb, alive 1->2 floor, pot preview, poison
    - 0x004975B0 (sub_004975B0_HudDrawStaminaBar): 102 px stamina bar, <25 red, >max+5 / state 24 blue
    - 0x00498EA0 (sub_00498EA0_HudDrawXpBar): 119 px XP bar, 0x0226B902 >>7 guard, max-level skip
    - 0x004987E0 (sub_004987E0_BeltHitTest): pixel -> belt slot over shipped belts.bin (640x480 & 800x600)
  Keymap (default.key / <char>.key):
    - 0x00469AA0 (sub_00469AA0_KeymapGetVk): (action_id, slot) -> vk lookup in 114-record table
    - 0x00469AE0 (sub_00469AE0_KeymapIsBindableVk): Win32 VK + synthetic 0x0100..0x0104 whitelist
    - 0x00469C20 (sub_00469C20_KeymapRebind): Esc lock, wheel-on-hold, PrtSc, duplicate unbind
    - 0x004694A0 (sub_004694A0_KeymapSyncMouseCodes): 0x0100..0x0104 caching & wheel-hold clear
  S2C Bit-Unpacking & Client Prediction / Reconciliation:
    - 0x0045D900 / 0x0045DA90 / 0x0045DBE0: S2C 0x18 / 0x95 / 0x96 LSB-first bit unpackers
    - 0x0045DC50 (sub_0045DC50_CltPkt96WalkVerify): asymmetric DecodeVel8 (0x80->+128) & predX/predY
    - 0x004804E0 (sub_004804E0_ClientPosReconcile): ping-scaled thresholds, lookahead, C2S 0x5F vs snap
    - 0x0044CCA0 (sub_0044CCA0_ClientSkipCapFromFps): multiplayer frame-skip cap formula

Usage:
  python3 -I tools/ui_prediction_emu.py generate --out-dir workspace/logs/r80p2c
  python3 -I tools/ui_prediction_emu.py check    --out-dir workspace/logs/r80p2c
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import struct
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Pinned Game.exe (image base 0x00400000) addresses
# ---------------------------------------------------------------------------
FN_UI_CAN_OPEN = 0x00453910
FN_UI_WORLD_RECT = 0x00454880
FN_UI_SET_STATE = 0x00455F20
FN_VIEWPORT_SET_PANEL = 0x0045AEA0
FN_VIEW_CTX_SET_RECT = 0x00476000
FN_NPC_CANCEL = 0x004B3C20

FN_HUD_DRAW_LIFE_ORB = 0x00496F80
FN_HUD_DRAW_STAMINA = 0x004975B0
FN_HUD_DRAW_XP_BAR = 0x00498EA0
FN_BELT_HIT_TEST = 0x004987E0
FN_DRV_DRAW_CEL = 0x004F6480
FN_DRV_DRAW_ORB_FILL = 0x004F64E0
FN_DRV_DRAW_LINE = 0x004F6380
FN_HUD_FILL_RECT = 0x0046EFD0

FN_KEYMAP_SYNC_MOUSE = 0x004694A0
FN_KEYMAP_GET_VK = 0x00469AA0
FN_KEYMAP_IS_BINDABLE = 0x00469AE0
FN_KEYMAP_REBIND = 0x00469C20

FN_UNPACK_PKT18 = 0x0045D900
FN_UNPACK_PKT95 = 0x0045DA90
FN_UNPACK_PKT96 = 0x0045DBE0
FN_CLT_PKT96 = 0x0045DC50
FN_POS_RECONCILE = 0x004804E0
FN_SEND_5_WW = 0x004785D0
FN_REMOTE_PLR_SNAP = 0x00463180
FN_PATH_TELEPORT = 0x00650C60
FN_UNIT_SPRITE_ONSCREEN = 0x004DBF20
FN_CLIENT_SKIP_CAP = 0x0044CCA0

GUARD_FATAL_ASSERT = 0x00408090
GUARD_ABORT = 0x00681E09

# Image globals / tables
G_UI_PANEL_COUNT_VA = 0x0070F9CC     # 0x26 (38)
G_UI_MATRIX_ROWS_START = 0x0070FAA0  # .data rows (through 0x00711130)
G_UI_MATRIX_PTRS_VA = 0x00711130     # 38 x u32 pointers
G_UI_PANEL_STATES_VA = 0x007A27C0    # 38 x u32 flags
G_UI_ZERO_ROWS_VA = 0x007A28A0       # 3 x 38 x 4 = 0x1C8 zero bytes (.bss rows 0x00, 0x13, 0x23)
G_UI_MODAL_BOX_VA = 0x007BF0A4
G_NPC_INTERACT_ID_VA = 0x007C0D25
G_NPC_INTERACT_ACTIVE_VA = 0x007C0D29

G_SCREEN_W_VA = 0x0071146C
G_SCREEN_H_VA = 0x00711470
G_PANEL_MODE_VA = 0x007A5210
G_PANEL_SHIFT_X_VA = 0x007A5214
G_INV_RES_SET_VA = 0x007A5218
G_VIEW_H_VA = 0x007A521C
G_VIEW_W_VA = 0x007A5220
G_GFX_PANEL_SHIFT_VA = 0x007C8CC4
G_GFX_BACKEND_ID_VA = 0x007C8CB0

G_CLIENT_FRAME_VA = 0x007A0498
G_CLIENT_PING_VA = 0x007A04A4
G_CLIENT_PLAYER_VA = 0x007A6A70
G_MOUSE_Y_VA = 0x007A6AAC
G_MOUSE_X_VA = 0x007A6AB0
G_DATA_TABLES_PTR_VA = 0x00744304
G_EXPERIENCE_PTR_VA = 0x0096C8A8
G_BELTS_PTR_VA = 0x0096D4F8

# HUD globals
G_HUD_SMOOTH_BASE_VA = 0x007BEF30    # 3 x 0x10 = 0x30 B
G_HUD_ORB_CEL_VA = 0x007BEF68
G_HUD_ORB_COVER_VA = 0x007BEF80
G_HUD_STAM_RED_VA = 0x007BEFBA
G_HUD_STAM_GOLD_VA = 0x007BEFBB
G_HUD_STAM_BLUE_VA = 0x007BEFE4
G_CUR_BELT_TYPE_VA = 0x00722354

# Keymap globals / tables
G_DEFAULT_KEYS_VA = 0x00712220       # 114 x 10 = 0x474 B
G_KEY_DISPATCH_VA = 0x00712698       # 57 x 12 = 0x2AC B
G_KEY_BINDINGS_VA = 0x007A6F90       # 114 x 10 = 0x474 B
G_MOUSE_M3_DOWN_VA = 0x007A6B10
G_MOUSE_M4_UP_VA = 0x007A6B14
G_MOUSE_M5_UP_VA = 0x007A6F8C
G_MOUSE_WU_DOWN_VA = 0x007A7404
G_MOUSE_WD_DOWN_VA = 0x007A7408
G_MOUSE_M3_UP_VA = 0x007A740C
G_MOUSE_M5_DOWN_VA = 0x007A7410
G_MOUSE_M4_DOWN_VA = 0x007A7414

# CRT ctype tables used by _isalpha / _isdigit inside KeymapIsBindableVk
G_PCTYPE_VA = 0x0074AB98
G_CTYPE_TABLE_VA = 0x006F9280        # 0x200 B
G_LOCALE_CHANGED_VA = 0x0096DFE4

G_BITMASK_TABLE_VA = 0x006CE268      # 32 x u32 bitmask table in .rdata (0x80 B)
G_BITSTREAM_TBL_VA = 0x006CE36C      # BitStream mask + shift tables in .rdata (0x28 B)
G_VIEW_CTX_PTR_VA = 0x007A0640       # g_pViewCtx pointer read by ViewportSetPanelMode

# Compiler-emitted read-only switch jump tables inside .text
JT_UI_CAN_OPEN = (0x00453A7C, 0x14)
JT_VIEWPORT_PM = (0x0045AF7C, 0x20)
JT_KEYMAP_SYNC = (0x00469630, 0x14)
JT_KEYMAP_VK = (0x00469B34, 0x10C)
JT_POS_RECONCILE = (0x00480760, 0x18)
JT_STAT_POSTSET = (0x00624EB0, 0x14)

# Scratch memory map (unmapped addresses, never collide with image)
SCR_OUT_VA = 0x20001000              # 0x80 B general output buffer
SCR_UNIT_PLR_VA = 0x20002000         # 0x100 B local player Unit
SCR_UNIT_OTH_VA = 0x20002200         # 0x100 B remote player / monster Unit
SCR_PATH_PLR_VA = 0x20002400         # 0x80 B DynamicPath
SCR_PATH_OTH_VA = 0x20002500         # 0x80 B DynamicPath
SCR_ROOM_VA = 0x20002600             # 0x80 B Room
SCR_STATLIST_VA = 0x20003000         # 0x80 B StatListEx
SCR_STATS_ARR_VA = 0x20003100        # 0x200 B Stat entries (8 B each)
SCR_FULL_STATS_VA = 0x20003300       # 0x200 B Full stat entries (8 B each)
SCR_STATEMASK_VA = 0x20003500        # 0x20 B u32[8] unit state bitmap
SCR_STAM_MASK_VA = 0x20003600        # 0x20 B u32[8] DataTables->pStateMask[0x18] (stambarblue)
SCR_PKT_IN_VA = 0x20004000           # 0x40 B packet bytes
SCR_PKT_OUT_VA = 0x20004100          # 0x40 B unpacked struct
SCR_ERR_VA = 0x20004200              # 0x10 B u16 err output
SCR_DATATABLES_VA = 0x20005000       # 0xC00 B synthetic DataTables header
SCR_ISC_BIN_VA = 0x20010000          # shipped itemstatcost.bin records
SCR_EXP_BIN_VA = 0x20050000          # shipped experience.bin records
SCR_BELTS_BIN_VA = 0x20060000        # shipped belts.bin records


# ---------------------------------------------------------------------------
# Signed / unsigned integer helpers
# ---------------------------------------------------------------------------
def s32(x: int) -> int:
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x & 0x80000000 else x


def u32(x: int) -> int:
    return x & 0xFFFFFFFF


def c_div(a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return -q if (a < 0) ^ (b < 0) else q


def load_game_pe(repo_root: Path) -> bytes:
    return (repo_root / "workspace/install/app/game.exe").read_bytes()


def pe_slice(pe: bytes, va: int, size: int) -> bytes:
    # In pinned game.exe: .text 0x401000, .rdata 0x6cc000, .data 0x705000..0x74d000 all map at file_off = va - 0x400000
    off = va - 0x400000
    assert 0 <= off and off + size <= len(pe), f"VA out of file: {hex(va)}+{size}"
    return pe[off : off + size]


def load_ui_matrix(pe: bytes) -> list[list[int]]:
    ptrs = struct.unpack_from("<38I", pe, G_UI_MATRIX_PTRS_VA - 0x400000)
    rows: list[list[int]] = []
    for p in ptrs:
        if 0x705000 <= p < 0x74D000:
            rows.append(list(struct.unpack_from("<38I", pe, p - 0x400000)))
        else:
            rows.append([0] * 38)
    return rows


def load_default_keys(pe: bytes) -> list[tuple[int, int, int]]:
    raw = pe_slice(pe, G_DEFAULT_KEYS_VA, 114 * 10)
    return [struct.unpack_from("<IHI", raw, i * 10) for i in range(114)]


def load_key_dispatch(pe: bytes) -> list[tuple[int, int, int]]:
    raw = pe_slice(pe, G_KEY_DISPATCH_VA, 57 * 12)
    return [struct.unpack_from("<III", raw, i * 12) for i in range(57)]


def load_belts(repo_root: Path) -> bytes:
    raw = (repo_root / "workspace/merged/data/global/excel/belts.bin").read_bytes()
    cnt = struct.unpack_from("<I", raw, 0)[0]
    assert cnt == 14 and len(raw) == 4 + 14 * 0x108
    return raw[4:]


def load_experience(repo_root: Path) -> bytes:
    raw = (repo_root / "workspace/merged/data/global/excel/experience.bin").read_bytes()
    cnt = struct.unpack_from("<I", raw, 0)[0]
    assert cnt == 101 and len(raw) == 4 + 101 * 0x20
    return raw[4:]


def load_itemstatcost(repo_root: Path) -> tuple[int, bytes]:
    raw = (repo_root / "workspace/merged/data/global/excel/itemstatcost.bin").read_bytes()
    cnt = struct.unpack_from("<I", raw, 0)[0]
    assert cnt == 359 and len(raw) == 4 + 359 * 0x144
    return cnt, raw[4:]


# ---------------------------------------------------------------------------
# Clean-room Python models (+ single-branch negative mutation hooks)
# ---------------------------------------------------------------------------
def model_ui_world_rect(
    w: int, open_panels: list[int], mut: str | None = None
) -> tuple[int, list[int]]:
    s = set(open_panels)
    rect = [0, 0, w, w]
    full_set = {0x0C, 0x17, 0x19, 0x1A, 0x1B, 0x1C}
    left_set = {0x02, 0x0F, 0x14, 0x16, 0x1D, 0x24, 0x25}
    right_set = {0x01, 0x04}
    if mut == "world_rect_drop_1d":
        left_set.discard(0x1D)
    if s & full_set:
        return 0, rect
    if s & left_set:
        rect[0] = c_div(w, 2)
    if s & right_set:
        rect[2] = c_div(w, 2)
    return (1 if rect[0] != rect[2] else 0), rect


def model_ui_can_open(
    matrix: list[list[int]],
    panel_id: int,
    mode: int,
    open_panels: list[int],
    modal_active: int,
    npc_active: int,
    mut: str | None = None,
) -> dict:
    # Returns {"kind": "RET", "ret": 0|1} or {"kind": "OBS", "pc": ..., "args": ...}
    state = [0] * 38
    for p in open_panels:
        state[p] = 1
    if mode == 0 or (mode == 2 and state[panel_id] == 0):
        # Modal box check (excludes panel 5/9 special timer/dead paths; we don't pass 5 or 9 here)
        modal_exempt = {0x06, 0x07, 0x0A, 0x11, 0x13}
        if mut == "can_open_no_modal_exempt":
            modal_exempt = set()
        if modal_active != 0 and panel_id not in modal_exempt:
            return {"kind": "RET", "ret": 0}
        for i in range(38):
            if state[i] == 1:
                rule = matrix[i][panel_id]
                if mut == "can_open_rule3_allow" and rule == 3:
                    continue
                if rule == 0:
                    continue
                elif rule == 1:
                    return {"kind": "OBS", "pc": FN_UI_SET_STATE, "ecx": i, "edx": 1}
                elif rule == 2:
                    return {"kind": "RET", "ret": 0}
                elif rule == 4:
                    if npc_active != 0:
                        return {"kind": "OBS", "pc": FN_NPC_CANCEL}
                else:
                    if panel_id != 0:
                        return {"kind": "RET", "ret": 0}
                    return {"kind": "OBS", "pc": GUARD_FATAL_ASSERT}
    return {"kind": "RET", "ret": 1}


def model_viewport_panel_mode(
    mode: int, w: int, view_w: int, view_h: int, mut: str | None = None
) -> dict:
    q = c_div(w, 4)
    if mode == 0 or mode == 3:
        shift = 0
    elif mode == 1:
        shift = q if mut == "vp_flip_shift_sign" else -q
    elif mode == 2:
        shift = -q if mut == "vp_flip_shift_sign" else q
    else:
        shift = 0
    vq = c_div(view_w, 4)
    if mode == 0 or mode == 3:
        rect_w = view_w
    elif mode == 1:
        rect_w = view_w - vq
    else:
        rect_w = view_w + vq
    return {
        "kind": "OBS",
        "pc": FN_VIEW_CTX_SET_RECT,
        "panel_mode": mode,
        "panel_shift": s32(shift),
        "rect_w": rect_w,
        "rect_h": view_h,
    }


def model_hud_life_orb(
    hp: int, max_hp: int, plr_mode: int, has_pot: int, pot_pct: int, has_poison: int, mut: str | None = None
) -> dict:
    if max_hp == 0:
        return {"kind": "RET"}
    disp = max(0, min(hp, max_hp))
    fill = c_div(disp * 80, max_hp)
    if mut != "orb_no_alive_floor":
        if (u32(fill - 1) < 2) and plr_mode != 0x11:
            fill = 2
    if has_pot:
        prev = c_div(pot_pct * 80, 100)
        if prev > 80:
            prev = 80
        if fill < prev:
            return {"kind": "OBS", "pc": FN_DRV_DRAW_ORB_FILL, "arg_y0": fill, "arg_h": prev - fill, "cel": 0}
    cel = 2 if (has_poison and mut != "orb_ignore_poison") else 0
    if fill != 0:
        return {"kind": "OBS", "pc": FN_DRV_DRAW_ORB_FILL, "arg_y0": 0, "arg_h": fill, "cel": cel}
    return {"kind": "OBS", "pc": FN_DRV_DRAW_CEL}


def model_hud_stamina_bar(
    stam: int, max_stam: int, has_stambarblue: int, mut: str | None = None
) -> dict:
    # We pre-seed red=0x11, gold=0x22, blue=0x33 in memory so 0x004FB180 isn't called.
    RED, GOLD, BLUE = 0x11, 0x22, 0x33
    if max_stam == 0:
        disp = 0
    else:
        disp = max(0, min(stam, max_stam))
    color = GOLD
    denom = max_stam
    if (disp > max_stam + 5) or (has_stambarblue and mut != "stam_ignore_stambarblue"):
        denom = disp
        color = BLUE
    if denom < 1:
        fill = 0
        color = RED
    else:
        fill = c_div(disp * 102, denom)
        thresh = 24 if mut == "stam_red_lt_24" else 25
        if fill < thresh:
            color = RED
    return {"kind": "OBS", "pc": FN_HUD_FILL_RECT, "fill": fill, "color": color}


def model_hud_xp_bar(
    exp_bytes: bytes, cls: int, cur_lv: int, cur_xp: int, screen_w: int, screen_h: int, mut: str | None = None
) -> dict:
    # experience.bin layout: row 0 = MaxLevels (7 x u32), row (lv+1) = threshold for class at offset (lv+1)*32 + cls*4
    max_lv = struct.unpack_from("<I", exp_bytes, cls * 4)[0]
    next_xp = struct.unpack_from("<I", exp_bytes, (cur_lv + 1) * 32 + cls * 4)[0]
    prev_xp = struct.unpack_from("<I", exp_bytes, cur_lv * 32 + cls * 4)[0]
    span = u32(next_xp - prev_xp)
    gained = u32(cur_xp - prev_xp) if cur_xp > prev_xp else 0
    if span == 0:
        return {"kind": "RET"}
    g = gained
    sp = span
    shift_bound = 0x0226B904 if mut == "xp_shift_at_904" else 0x0226B902
    if mut != "xp_no_overflow_shift":
        if g >= shift_bound:
            g >>= 7
            sp >>= 7
    fill = u32(g * 119) // sp
    if fill > 119:
        fill = 0
    lv_ok = (cur_lv <= max_lv) if mut == "xp_max_lv_le" else (cur_lv < max_lv)
    if lv_ok and fill != 0:
        x0 = c_div(screen_w, 2) - 0x90
        return {"kind": "OBS", "pc": FN_DRV_DRAW_LINE, "x0": x0, "y0": screen_h - 0x26, "x1": x0 + fill}
    return {"kind": "RET"}


def model_belt_hit_test(
    belts_bytes: bytes, belt_type: int, res_set: int, mx: int, my: int, mut: str | None = None
) -> int:
    rec_off = (7 * res_set + belt_type) * 0x108
    num_boxes = belts_bytes[rec_off + 4]
    for i in range(num_boxes):
        b_off = rec_off + 8 + i * 16
        left, right, top, bottom = struct.unpack_from("<iiii", belts_bytes, b_off)
        if mut == "belt_strict_lt":
            if left < mx < right and top < my < bottom:
                return i
        else:
            if left <= mx <= right and top <= my <= bottom:
                return i
    return -1


def model_keymap_get_vk(
    keys: list[tuple[int, int, int]], action_id: int, slot: int, mut: str | None = None
) -> int:
    for act, vk, sl in keys:
        if mut == "keymap_ignore_slot":
            if act == action_id:
                return vk
        else:
            if act == action_id and sl == slot:
                return vk
    return 0xFFFF


def model_keymap_is_bindable(vk: int, mut: str | None = None) -> int:
    vk &= 0xFFFF
    if 0x100 <= vk <= 0x104:
        return 0 if mut == "vk_reject_synth" else 1
    if vk <= 0x104:
        reject = {
            1, 2, 3, 4,
            0x15, 0x17, 0x18, 0x19, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F,
            0x25, 0x26, 0x27, 0x28, 0x29, 0x2B,
            0x5B, 0x5C, 0x5D, 0x90,
        }
        allow = (
            {8, 9, 0x0C, 0x0D, 0x10, 0x11, 0x12, 0x13, 0x14, 0x20, 0x21, 0x22, 0x23, 0x24,
             0x2A, 0x2C, 0x2D, 0x2E, 0x2F, 0x91}
            | set(range(0x60, 0x88))
            | set(range(0xBA, 0xC1))
            | set(range(0xDB, 0xDF))
        )
        if vk in reject:
            return 0
        if vk in allow:
            return 1
    # Fallback: C-locale isalpha / isdigit
    if (0x41 <= vk <= 0x5A) or (0x61 <= vk <= 0x7A) or (0x30 <= vk <= 0x39):
        return 1
    return 0


def model_keymap_rebind(
    keys: list[tuple[int, int, int]],
    dispatch: list[tuple[int, int, int]],
    action_id: int,
    slot: int,
    vk: int,
    mut: str | None = None,
) -> tuple[int, int, list[tuple[int, int, int]]]:
    new_keys = list(keys)
    err = 0
    if action_id >= 0x38 and mut != "rebind_allow_esc":
        return 0, 0, new_keys
    if not model_keymap_is_bindable(vk):
        return 0, 0x0F8B, new_keys
    if (0x103 <= vk <= 0x104) and dispatch[action_id][1] != 0:
        if mut != "rebind_allow_wheel_hold":
            return 0, 0x0F8A, new_keys
    if vk == 0x2C and dispatch[action_id][0] != 0:
        return 0, 0x0F8B, new_keys
    cleared_idx = 114
    for i, (a, k, sl) in enumerate(new_keys):
        if k == vk:
            new_keys[i] = (a, 0xFFFF, sl)
            cleared_idx = i
            break
    for i, (a, k, sl) in enumerate(new_keys):
        if a == action_id and sl == slot:
            new_keys[i] = (a, vk, sl)
            return 1, err, new_keys
    if cleared_idx != 114:
        a, _, sl = new_keys[cleared_idx]
        new_keys[cleared_idx] = (a, vk, sl)
    return 0, err, new_keys


def model_keymap_sync_mouse(
    keys: list[tuple[int, int, int]],
    dispatch: list[tuple[int, int, int]],
    mut: str | None = None,
) -> tuple[dict[str, int], list[tuple[int, int, int]]]:
    out = {
        "m3_down": 0, "m3_up": 0,
        "m4_down": 0, "m4_up": 0,
        "m5_down": 0, "m5_up": 0,
        "wu_down": 0, "wd_down": 0,
    }
    new_keys = list(keys)
    for i, (act, vk, sl) in enumerate(new_keys):
        if vk > 0xDF and act < 0x39:
            fn_down, fn_up, _ = dispatch[act]
            if vk == 0x100:
                out["m3_down"] = fn_down
                out["m3_up"] = fn_up
            elif vk == 0x101:
                out["m4_down"] = fn_down
                out["m4_up"] = fn_up
            elif vk == 0x102:
                out["m5_down"] = fn_down
                out["m5_up"] = fn_up
            elif vk == 0x103:
                if fn_up != 0 and mut != "sync_keep_wheel_hold":
                    new_keys[i] = (act, 0xFFFF, sl)
                else:
                    out["wu_down"] = fn_down
            elif vk == 0x104:
                if fn_up != 0 and mut != "sync_keep_wheel_hold":
                    new_keys[i] = (act, 0xFFFF, sl)
                else:
                    out["wd_down"] = fn_down
    return out, new_keys


def read_bits_lsb(data: bytes, bit_pos: int, nbits: int) -> int:
    val = 0
    for i in range(nbits):
        b = (data[(bit_pos + i) >> 3] >> ((bit_pos + i) & 7)) & 1
        val |= b << i
    return val


def model_unpack_pkt(pkt: bytes, kind: str, mut: str | None = None) -> bytes:
    pos = 0
    op = read_bits_lsb(pkt, pos, 8); pos += 8
    if kind == "18":
        hp = read_bits_lsb(pkt, pos, 15); pos += 15
        mp = read_bits_lsb(pkt, pos, 15); pos += 15
        stam = read_bits_lsb(pkt, pos, 15); pos += 15
        hpr = read_bits_lsb(pkt, pos, 7); pos += 7
        mpr = read_bits_lsb(pkt, pos, 7); pos += 7
        x = read_bits_lsb(pkt, pos, 16); pos += 16
        y = read_bits_lsb(pkt, pos, 16); pos += 16
        vx = read_bits_lsb(pkt, pos, 8); pos += 8
        vy = read_bits_lsb(pkt, pos, 8); pos += 8
        return struct.pack("<BHHHBBHHBB", op, hp, mp, stam, hpr, mpr, x, y, vx, vy)
    elif kind == "95":
        hp = read_bits_lsb(pkt, pos, 15); pos += 15
        mp = read_bits_lsb(pkt, pos, 15); pos += 15
        stam = read_bits_lsb(pkt, pos, 15); pos += 15
        x = read_bits_lsb(pkt, pos, 16); pos += 16
        y = read_bits_lsb(pkt, pos, 16); pos += 16
        vx = read_bits_lsb(pkt, pos, 8); pos += 8
        vy = read_bits_lsb(pkt, pos, 8); pos += 8
        if mut == "unpack_95_16b_hp":
            hp = read_bits_lsb(pkt, 8, 16)
        return struct.pack("<BHHHHHBB", op, hp, mp, stam, x, y, vx, vy)
    else:
        stam = read_bits_lsb(pkt, pos, 15); pos += 15
        x = read_bits_lsb(pkt, pos, 16); pos += 16
        y = read_bits_lsb(pkt, pos, 16); pos += 16
        vx = read_bits_lsb(pkt, pos, 8); pos += 8
        vy = read_bits_lsb(pkt, pos, 8); pos += 8
        return struct.pack("<BHHHBB", op, stam, x, y, vx, vy)


def decode_vel8(v: int, mut: str | None = None) -> int:
    if mut == "vel8_signed_0x80":
        return v - 0x100 if v >= 0x80 else v
    return v - 0x100 if v > 0x80 else v


def model_pkt96_handler(pkt: bytes, mut: str | None = None) -> dict:
    u = model_unpack_pkt(pkt, "96")
    _, stam, x, y, vx_raw, vy_raw = struct.unpack("<BHHHBB", u)
    vx = decode_vel8(vx_raw, mut=mut)
    vy = decode_vel8(vy_raw, mut=mut)
    pred_x = (x + vx) & 0xFFFF
    pred_y = (y + vy) & 0xFFFF
    return {
        "kind": "OBS",
        "pc": FN_POS_RECONCILE,
        "srv_x": x,
        "srv_y": y,
        "mode": 0,
        "pred_x": pred_x,
        "pred_y": pred_y,
        "stam_q8": stam << 8,
    }


def model_pos_reconcile(
    is_local: bool,
    unit_type: int,
    unit_mode: int,
    cur_x: int,
    cur_y: int,
    srv_x: int,
    srv_y: int,
    rec_mode: int,
    pred_x: int,
    pred_y: int,
    ping: int,
    mut: str | None = None,
) -> dict:
    # Assumes unit alive and room contains (srv_x, srv_y).
    if srv_x == 0 or srv_y == 0:
        return {"kind": "RET"}
    if rec_mode == 1:
        thresh = 10
    elif rec_mode == 2:
        thresh = 0
    elif is_local:
        ping_term = (u32(ping + 50) >> 7)
        if mut == "rec_no_ping_term":
            ping_term = 0
        if unit_mode == 1:
            thresh = 3 + ping_term
        elif unit_mode == 3:
            thresh = 7 + ping_term
        else:
            thresh = 5 + ping_term
    else:
        thresh = 15
        if unit_type == 1:
            if unit_mode in (3, 4, 5):
                thresh = 5
            elif unit_mode in (6, 7, 8, 9, 10, 11):
                thresh = 7

    dx = abs(srv_x - cur_x)
    dy = abs(srv_y - cur_y)
    within = (dx <= thresh) and (dy <= thresh)
    if not within and rec_mode == 0 and pred_x > 0:
        d_srv = (srv_x - cur_x) ** 2 + (srv_y - cur_y) ** 2
        d_pred = (pred_x - cur_x) ** 2 + (pred_y - cur_y) ** 2
        cap = 101 if mut == "rec_lookahead_le_100" else 100
        if mut != "rec_no_lookahead" and d_srv < cap and d_pred < d_srv:
            within = True

    if within:
        if srv_x == cur_x or srv_y == cur_y:
            return {"kind": "RET"}
        # Both differ -> checks UnitSpriteOnScreen(unit, curIsoX, curIsoY)
        return {"kind": "OBS", "pc": FN_UNIT_SPRITE_ONSCREEN}

    # Desync!
    if is_local:
        return {"kind": "OBS", "pc": FN_SEND_5_WW, "op": 0x5F, "cur_x": cur_x, "cur_y": cur_y}
    elif unit_type == 0:
        return {"kind": "OBS", "pc": FN_REMOTE_PLR_SNAP, "srv_x": srv_x, "srv_y": srv_y}
    else:
        return {"kind": "OBS", "pc": FN_PATH_TELEPORT, "srv_x": srv_x, "srv_y": srv_y}


def model_client_skip_cap(n: int, fps: int, mut: str | None = None) -> int:
    c = 1 if fps < 7 else 0
    if n > 1:
        c += 1
    if n > 9:
        c += 1
    if n > 19:
        c += 1
    if n > (30 if mut == "skip_cap_30" else 29):
        c += 1
    return c


# ---------------------------------------------------------------------------
# Case builder helpers
# ---------------------------------------------------------------------------
def build_statlist_writes(stats: list[tuple[int, int]], states: list[int] = ()) -> list[tuple[int, bytes]]:
    # Build minimal StatListEx at SCR_STATLIST_VA:
    # +0x10 flags = 0x80000000 (STATLIST_EXTENDED, checked by 0x00624F60 & 0x00625B70)
    # +0x24 base StatArray {pStats, wCount, wCap}
    # +0x48 full StatArray {pFullStats, wFullCount, wFullCap}
    # +0x58 pStateMask -> SCR_STATEMASK_VA (u32[8] state bitmap)
    sorted_stats = sorted(stats, key=lambda t: (t[0], 0))
    arr = bytearray()
    for stat_id, val in sorted_stats:
        arr += struct.pack("<HHi", 0, stat_id, val)
    sl = bytearray(0x80)
    struct.pack_into("<I", sl, 0x10, 0x80000000)
    struct.pack_into("<IHH", sl, 0x24, SCR_STATS_ARR_VA, len(sorted_stats), max(16, len(sorted_stats)))
    struct.pack_into("<IHH", sl, 0x48, SCR_FULL_STATS_VA, len(sorted_stats), max(16, len(sorted_stats)))
    struct.pack_into("<I", sl, 0x58, SCR_STATEMASK_VA)
    sm = bytearray(0x20)
    for st in states:
        word_off = (st >> 5) * 4
        cur = struct.unpack_from("<I", sm, word_off)[0]
        struct.pack_into("<I", sm, word_off, cur | (1 << (st & 31)))
    writes = [(SCR_STATLIST_VA, bytes(sl)), (SCR_STATEMASK_VA, bytes(sm))]
    if arr:
        writes.append((SCR_STATS_ARR_VA, bytes(arr)))
        writes.append((SCR_FULL_STATS_VA, bytes(arr)))
    return writes


def build_unit_bytes(
    unit_type: int,
    cls: int,
    mode: int,
    path_va: int,
    statlist_va: int = 0,
    flags1: int = 0,
) -> bytes:
    u = bytearray(0xD0)
    struct.pack_into("<III", u, 0x00, unit_type, cls, 0)
    struct.pack_into("<I", u, 0x0C, 1)  # guid
    struct.pack_into("<I", u, 0x10, mode)
    struct.pack_into("<I", u, 0x2C, path_va)
    struct.pack_into("<I", u, 0x5C, statlist_va)
    struct.pack_into("<I", u, 0xC4, flags1)
    return bytes(u)


def build_path_bytes(sub_x: int, sub_y: int, room_va: int) -> bytes:
    p = bytearray(0x40)
    struct.pack_into("<HH", p, 0x00, 0, sub_x)
    struct.pack_into("<HH", p, 0x04, 0, sub_y)
    iso_x = (sub_x - sub_y) * 16
    iso_y = (sub_x + sub_y) * 8
    struct.pack_into("<ii", p, 0x08, iso_x, iso_y)
    struct.pack_into("<I", p, 0x1C, room_va)
    return bytes(p)


def build_room_bytes(x0: int, y0: int, w: int, h: int) -> bytes:
    r = bytearray(0x80)
    struct.pack_into("<iiii", r, 0x4C, x0, y0, w, h)
    return bytes(r)


def pack_bits_lsb(fields: list[tuple[int, int]], total_bytes: int) -> bytes:
    buf = bytearray(total_bytes)
    pos = 0
    for val, nbits in fields:
        for i in range(nbits):
            if (val >> i) & 1:
                buf[(pos + i) >> 3] |= 1 << ((pos + i) & 7)
        pos += nbits
    return bytes(buf)


# ---------------------------------------------------------------------------
# Generator & Checker
# ---------------------------------------------------------------------------
def generate_all(repo_root: Path, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(8023)
    pe = load_game_pe(repo_root)
    matrix = load_ui_matrix(pe)
    def_keys = load_default_keys(pe)
    dispatch = load_key_dispatch(pe)
    belts_bytes = load_belts(repo_root)
    exp_bytes = load_experience(repo_root)
    isc_cnt, isc_bytes = load_itemstatcost(repo_root)

    # Write static binary blobs loaded by mem.spec
    (out_dir / "ui_matrix_data.bin").write_bytes(
        pe_slice(pe, G_UI_MATRIX_ROWS_START, G_UI_MATRIX_PTRS_VA + 38 * 4 - G_UI_MATRIX_ROWS_START)
    )
    (out_dir / "ui_zero_rows.bin").write_bytes(b"\x00" * (3 * 38 * 4))
    (out_dir / "key_dispatch.bin").write_bytes(pe_slice(pe, G_KEY_DISPATCH_VA, 57 * 12))
    (out_dir / "default_keys.bin").write_bytes(pe_slice(pe, G_DEFAULT_KEYS_VA, 114 * 10))
    (out_dir / "ctype_table.bin").write_bytes(pe_slice(pe, G_CTYPE_TABLE_VA, 0x220))
    (out_dir / "bitmask_table.bin").write_bytes(pe_slice(pe, G_BITMASK_TABLE_VA, 0x80))
    (out_dir / "bitstream_tbl.bin").write_bytes(pe_slice(pe, G_BITSTREAM_TBL_VA, 0x28))
    jt_files: list[tuple[int, str]] = []
    for name, (va, sz) in [
        ("jt_ui_can_open.bin", JT_UI_CAN_OPEN),
        ("jt_viewport_pm.bin", JT_VIEWPORT_PM),
        ("jt_keymap_sync.bin", JT_KEYMAP_SYNC),
        ("jt_keymap_vk.bin", JT_KEYMAP_VK),
        ("jt_pos_reconcile.bin", JT_POS_RECONCILE),
        ("jt_stat_postset.bin", JT_STAT_POSTSET),
    ]:
        (out_dir / name).write_bytes(pe_slice(pe, va, sz))
        jt_files.append((va, name))
    # Build DataTables->pStateMask[0x18] (stambarblue): bits 136 (shrine_stamina) & 180 (staminapot)
    stambar_mask = bytearray(0x20)
    for st in (136, 180):
        off = (st >> 5) * 4
        struct.pack_into("<I", stambar_mask, off, struct.unpack_from("<I", stambar_mask, off)[0] | (1 << (st & 31)))
    (out_dir / "stambarblue_mask.bin").write_bytes(bytes(stambar_mask))
    (out_dir / "isc.bin").write_bytes(isc_bytes)
    (out_dir / "exp.bin").write_bytes(exp_bytes)
    (out_dir / "belts.bin").write_bytes(belts_bytes)

    mem_common = [
        "# Plan 0080 Phase 2c ADR-0015 / ADR-0021 memory spec",
        f"guard {GUARD_FATAL_ASSERT:08x}",
        f"guard {GUARD_ABORT:08x}",
        # Observed boundaries shared across main suite
        f"observe {FN_UI_SET_STATE:08x}",
        f"observe {FN_NPC_CANCEL:08x}",
        f"observe {FN_VIEW_CTX_SET_RECT:08x}",
        f"observe {FN_DRV_DRAW_CEL:08x}",
        f"observe {FN_DRV_DRAW_ORB_FILL:08x}",
        f"observe {FN_DRV_DRAW_LINE:08x}",
        f"observe {FN_HUD_FILL_RECT:08x}",
        f"observe {FN_SEND_5_WW:08x}",
        f"observe {FN_REMOTE_PLR_SNAP:08x}",
        f"observe {FN_PATH_TELEPORT:08x}",
        f"observe {FN_UNIT_SPRITE_ONSCREEN:08x}",
        # Static read-only image constants (verified 0-writer or constant tables)
        f"const dword {G_UI_PANEL_COUNT_VA:08x} 00000026",
        f"const load {G_UI_MATRIX_ROWS_START:08x} {out_dir / 'ui_matrix_data.bin'}",
        f"const load {G_UI_ZERO_ROWS_VA:08x} {out_dir / 'ui_zero_rows.bin'}",
        f"const load {G_KEY_DISPATCH_VA:08x} {out_dir / 'key_dispatch.bin'}",
        f"const load {G_DEFAULT_KEYS_VA:08x} {out_dir / 'default_keys.bin'}",
        f"const load {G_CTYPE_TABLE_VA:08x} {out_dir / 'ctype_table.bin'}",
        f"const load {G_BITMASK_TABLE_VA:08x} {out_dir / 'bitmask_table.bin'}",
        f"const load {G_BITSTREAM_TBL_VA:08x} {out_dir / 'bitstream_tbl.bin'}",
        *[f"const load {va:08x} {out_dir / name}" for va, name in jt_files],
        f"const dword {G_PCTYPE_VA:08x} {G_CTYPE_TABLE_VA:08x}",
        f"const dword {G_LOCALE_CHANGED_VA:08x} 00000000",
        # Shipped Excel table records in scratch memory + exact DataTables pointers
        f"const load {SCR_ISC_BIN_VA:08x} {out_dir / 'isc.bin'}",
        f"const load {SCR_EXP_BIN_VA:08x} {out_dir / 'exp.bin'}",
        f"const load {SCR_BELTS_BIN_VA:08x} {out_dir / 'belts.bin'}",
        f"const load {SCR_STAM_MASK_VA:08x} {out_dir / 'stambarblue_mask.bin'}",
        f"const dword {G_DATA_TABLES_PTR_VA:08x} {SCR_DATATABLES_VA:08x}",
        f"const dword {SCR_DATATABLES_VA + 0xC4:08x} 00000100",
        f"const dword {SCR_DATATABLES_VA + 0x12C:08x} {SCR_STAM_MASK_VA:08x}",
        f"const dword {SCR_DATATABLES_VA + 0xBCC:08x} {SCR_ISC_BIN_VA:08x}",
        f"const dword {SCR_DATATABLES_VA + 0xBD4:08x} {isc_cnt:08x}",
        f"const dword {G_EXPERIENCE_PTR_VA:08x} {SCR_EXP_BIN_VA:08x}",
        f"const dword {G_BELTS_PTR_VA:08x} {SCR_BELTS_BIN_VA:08x}",
        f"const dword {G_VIEW_CTX_PTR_VA:08x} 20009200",
        # Per-case reset defaults for mutable globals
        f"bytes {G_UI_PANEL_STATES_VA:08x} {'00' * (38 * 4)}",
        f"dword {G_UI_MODAL_BOX_VA:08x} 00000000",
        f"dword {G_NPC_INTERACT_ID_VA:08x} 00000000",
        f"dword {G_NPC_INTERACT_ACTIVE_VA:08x} 00000000",
        f"dword {G_SCREEN_W_VA:08x} 00000320",
        f"dword {G_SCREEN_H_VA:08x} 00000258",
        f"dword {G_PANEL_MODE_VA:08x} 00000000",
        f"dword {G_PANEL_SHIFT_X_VA:08x} 00000000",
        f"dword {G_INV_RES_SET_VA:08x} 00000001",
        f"dword {G_VIEW_W_VA:08x} 00000320",
        f"dword {G_VIEW_H_VA:08x} 00000230",
        f"dword {G_GFX_PANEL_SHIFT_VA:08x} 00000000",
        f"dword {G_GFX_BACKEND_ID_VA:08x} 00000001",
        f"dword {G_CLIENT_FRAME_VA:08x} 00000000",
        f"dword {G_CLIENT_PING_VA:08x} 00000000",
        f"dword {G_CLIENT_PLAYER_VA:08x} {SCR_UNIT_PLR_VA:08x}",
        f"dword {G_MOUSE_X_VA:08x} 00000000",
        f"dword {G_MOUSE_Y_VA:08x} 00000000",
        f"bytes {G_HUD_SMOOTH_BASE_VA:08x} {'00' * 0x30}",
        f"dword {G_HUD_ORB_CEL_VA:08x} 20009000",
        f"dword {G_HUD_ORB_COVER_VA:08x} 20009100",
        f"bytes {G_HUD_STAM_RED_VA:08x} 1122",
        f"bytes {G_HUD_STAM_BLUE_VA:08x} 33",
        f"dword {G_CUR_BELT_TYPE_VA:08x} 00000002",
        f"load {G_KEY_BINDINGS_VA:08x} {out_dir / 'default_keys.bin'}",
        f"dword {G_MOUSE_M3_DOWN_VA:08x} 00000000",
        f"dword {G_MOUSE_M4_UP_VA:08x} 00000000",
        f"dword {G_MOUSE_M5_UP_VA:08x} 00000000",
        f"dword {G_MOUSE_WU_DOWN_VA:08x} 00000000",
        f"dword {G_MOUSE_WD_DOWN_VA:08x} 00000000",
        f"dword {G_MOUSE_M3_UP_VA:08x} 00000000",
        f"dword {G_MOUSE_M5_DOWN_VA:08x} 00000000",
        f"dword {G_MOUSE_M4_DOWN_VA:08x} 00000000",
        f"bytes {SCR_OUT_VA:08x} {'00' * 0x80}",
        f"bytes {SCR_ERR_VA:08x} {'00' * 0x10}",
        f"bytes {SCR_PKT_IN_VA:08x} {'00' * 0x40}",
        f"bytes {SCR_PKT_OUT_VA:08x} {'00' * 0x40}",
    ]
    (out_dir / "mem_main.spec").write_text("\n".join(mem_common) + "\n")
    mem_pkt96 = [mem_common[0], f"observe {FN_POS_RECONCILE:08x}"] + mem_common[1:]
    (out_dir / "mem_pkt96.spec").write_text("\n".join(mem_pkt96) + "\n")

    cases_main: list[str] = []
    meta_main: list[dict] = []
    cases_pkt96: list[str] = []
    meta_pkt96: list[dict] = []

    def add_case(
        family: str,
        fn_va: int,
        ecx: int = 0,
        edx: int = 0,
        args: list[int] = (),
        writes: list[tuple[int, bytes]] = (),
        regs: dict[str, int] = None,
        dumps: list[tuple[int, int]] = (),
        payload: dict = None,
        suite: str = "main",
    ) -> None:
        clines = cases_pkt96 if suite == "pkt96" else cases_main
        mlist = meta_pkt96 if suite == "pkt96" else meta_main
        idx = len(mlist) + 1  # EmuBoundary numbers cases 1-based
        for addr, raw in writes:
            clines.append(f"w {addr:08x} {raw.hex()}")
        if regs:
            for rname, rval in regs.items():
                clines.append(f"r {rname} {u32(rval):08x}")
        for addr, nlen in dumps:
            clines.append(f"d {addr:08x} {nlen}")
        arg_str = " ".join(f"{u32(a):08x}" for a in args)
        if arg_str:
            clines.append(f"call {fn_va:08x} {u32(ecx):08x} {u32(edx):08x} {arg_str}")
        else:
            clines.append(f"call {fn_va:08x} {u32(ecx):08x} {u32(edx):08x}")
        mlist.append({"id": idx, "suite": suite, "family": family, "fn": fn_va, "payload": payload or {}})

    # --- 1. ui_world_rect (24 cases) ---
    wr_combos = [
        (640, []), (800, []),
        (640, [0x01]), (800, [0x01]), (800, [0x04]),
        (640, [0x02]), (800, [0x02]), (800, [0x0F]), (800, [0x14]),
        (800, [0x16]), (800, [0x1D]), (800, [0x24]), (800, [0x25]),
        (640, [0x01, 0x02]), (800, [0x04, 0x0F]), (800, [0x01, 0x24]),
        (800, [0x0C]), (800, [0x17]), (800, [0x19]), (800, [0x1A]),
        (800, [0x1B]), (800, [0x1C]),
        (800, [0x0A, 0x15, 0x23]), (640, [0x05, 0x1F]),
    ]
    for w, open_p in wr_combos:
        ws = [(G_SCREEN_W_VA, struct.pack("<I", w))]
        for p in open_p:
            ws.append((G_UI_PANEL_STATES_VA + p * 4, struct.pack("<I", 1)))
        add_case(
            "ui_world_rect", FN_UI_WORLD_RECT, ecx=SCR_OUT_VA,
            writes=ws, dumps=[(SCR_OUT_VA, 16)],
            payload={"w": w, "open": open_p},
        )

    # --- 2. ui_can_open (32 cases) ---
    co_cases = [
        # (panel_id, mode, open_panels, modal, npc)
        (0x01, 0, [], 0, 0),
        (0x02, 0, [0x01], 0, 0),       # rule 0 coexist
        (0x0A, 0, [0x01, 0x02], 0, 0), # rule 0 coexist
        (0x04, 0, [0x01], 0, 0),       # rule 1 auto-close 0x01
        (0x0F, 0, [0x02], 0, 0),       # rule 1 auto-close 0x02
        (0x19, 0, [0x01], 0, 0),       # rule 1 auto-close 0x01
        (0x1A, 0, [0x04], 0, 0),       # rule 1 auto-close 0x04
        (0x24, 0, [0x02], 0, 0),       # rule 1 auto-close 0x02
        (0x01, 0, [0x09], 0, 0),       # rule 2 block by EscMenu
        (0x01, 0, [0x19], 0, 0),       # rule 2 block by Stash
        (0x02, 0, [0x17], 0, 0),       # rule 2 block by Trade
        (0x04, 0, [0x0C], 0, 0),       # rule 2 block by Shop
        (0x01, 0, [0x21], 0, 0),       # rule 2 block by Help
        (0x0C, 0, [0x01], 0, 0),       # rule 3 non-0 block (Shop while Inv open)
        (0x0B, 0, [0x01], 0, 0),       # rule 3 non-0 block (Config while Inv open)
        (0x17, 0, [0x19], 0, 0),       # rule 3 non-0 block (Trade while Stash open)
        (0x08, 0, [0x0F], 0, 1),       # rule 4 NPC cancel (npc=1)
        (0x08, 0, [0x0F], 0, 0),       # rule 4 no-op when npc=0
        (0x08, 0, [0x0E], 0, 1),       # rule 4 NPC cancel from 0x0E
        (0x01, 0, [0x23], 0, 0),       # row 0x23 all-zero (.bss row!)
        (0x14, 0, [0x00, 0x13, 0x23], 0, 0), # all 3 .bss zero rows
        # modal lock
        (0x01, 0, [], 1, 0),
        (0x06, 0, [], 1, 0),
        (0x07, 0, [], 1, 0),
        (0x0A, 0, [], 1, 0),
        (0x11, 0, [], 1, 0),
        (0x13, 0, [], 1, 0),
        (0x04, 0, [], 1, 0),
        # mode=1 (close) and mode=2 (toggle already open) bypass matrix
        (0x01, 1, [0x01, 0x09], 1, 0),
        (0x01, 2, [0x01, 0x09], 1, 0),
        (0x04, 2, [0x01], 0, 0),       # toggle closed 0x04 -> auto-close 0x01
        (0x01, 2, [0x19], 0, 0),       # toggle closed 0x01 -> blocked by Stash
    ]
    for pid, mode, open_p, modal, npc in co_cases:
        ws = [
            (G_UI_MODAL_BOX_VA, struct.pack("<I", modal)),
            (G_NPC_INTERACT_ACTIVE_VA, struct.pack("<I", npc)),
        ]
        for p in open_p:
            ws.append((G_UI_PANEL_STATES_VA + p * 4, struct.pack("<I", 1)))
        add_case(
            "ui_can_open", FN_UI_CAN_OPEN,
            writes=ws, regs={"eax": mode, "edi": pid},
            payload={"panel_id": pid, "mode": mode, "open": open_p, "modal": modal, "npc": npc},
        )

    # --- 3. viewport_panel_mode (8 cases) ---
    for w, vh in [(640, 440), (800, 560)]:
        for pm in range(4):
            ws = [
                (G_SCREEN_W_VA, struct.pack("<I", w)),
                (G_VIEW_W_VA, struct.pack("<I", w)),
                (G_VIEW_H_VA, struct.pack("<I", vh)),
            ]
            add_case(
                "viewport_panel_mode", FN_VIEWPORT_SET_PANEL, ecx=pm,
                writes=ws,
                dumps=[(G_PANEL_MODE_VA, 8)],
                payload={"mode": pm, "w": w, "view_w": w, "view_h": vh},
            )

    # --- 4. hud_life_orb (16 cases) ---
    orb_cases = [
        # (hp_q8, max_hp_q8, plr_mode, has_pot, pot_pct, has_poison)
        (0, 100 << 8, 1, 0, 0, 0),          # 0 -> skip fill, go to cover draw
        (1 << 8, 100 << 8, 1, 0, 0, 0),     # 80/100=0 -> stays 0
        (2 << 8, 100 << 8, 1, 0, 0, 0),     # 160/100=1 -> alive floor bumps to 2!
        (2 << 8, 100 << 8, 0x11, 0, 0, 0),  # dead mode 0x11 -> stays 1!
        (50 << 8, 100 << 8, 1, 0, 0, 0),    # 40 px
        (100 << 8, 100 << 8, 1, 0, 0, 0),   # 80 px
        (120 << 8, 100 << 8, 1, 0, 0, 0),   # clamped to max -> 80 px
        (33 << 8, 100 << 8, 1, 0, 0, 1),    # poisoned -> cel 2
        (10 << 8, 100 << 8, 1, 1, 60, 0),   # pot preview: 8 -> 48 (h=40)
        (10 << 8, 100 << 8, 1, 1, 120, 0),  # pot preview capped at 80 (h=72)
        (70 << 8, 100 << 8, 1, 1, 50, 0),   # pot preview below current -> normal fill
        (25 << 8, 250 << 8, 1, 0, 0, 0),    # 8 px
        (4 << 8, 250 << 8, 1, 0, 0, 0),     # 320/250=1 -> alive floor 2
        (4 << 8, 250 << 8, 0x11, 0, 0, 0),  # dead -> 1
        (1 << 8, 80 << 8, 1, 0, 0, 1),      # 1 px alive -> 2, poison cel 2
        (50 << 8, 0, 1, 0, 0, 0),           # max_hp == 0 -> early return
    ]
    for hp, max_hp, pmode, hpot, ppct, hpois in orb_cases:
        stats = [(6, hp), (7, max_hp)]
        if hpot:
            stats.append((74, ppct))
        states = []
        if hpot:
            states.append(100)
        if hpois:
            states.append(2)
        ws = build_statlist_writes(stats, states)
        ws.append((SCR_UNIT_PLR_VA, build_unit_bytes(0, 1, pmode, SCR_PATH_PLR_VA, SCR_STATLIST_VA)))
        add_case(
            "hud_life_orb", FN_HUD_DRAW_LIFE_ORB,
            writes=ws,
            dumps=[(0x7FEFFC00, 1024)],  # stack area to inspect local_4c[0] cel frame if needed
            payload={"hp": hp, "max_hp": max_hp, "plr_mode": pmode, "has_pot": hpot, "pot_pct": ppct, "has_poison": hpois},
        )

    # --- 5. hud_stamina_bar (14 cases) ---
    stam_cases = [
        # (stam_q8, max_stam_q8, state_id_or_0) -- stambarblue states in States.txt: 136 (shrine_stamina), 180 (staminapot)
        (0, 100 << 8, 0),
        (10 << 8, 100 << 8, 0),     # 10 px (< 25 -> RED)
        (24 << 8, 100 << 8, 0),     # 24 px (< 25 -> RED)
        (25 << 8, 100 << 8, 0),     # 25 px (>= 25 -> GOLD)
        (50 << 8, 100 << 8, 0),     # 51 px -> GOLD
        (100 << 8, 100 << 8, 0),    # 102 px -> GOLD
        (10 << 8, 100 << 8, 180),   # staminapot (180) -> 102 px BLUE!
        (0, 100 << 8, 180),         # staminapot with 0 stam -> denom=0 -> 0 px RED!
        (1 << 8, 100 << 8, 136),    # shrine_stamina (136) with 1 stam -> 102 px BLUE!
        (245, 1000, 0),             # 24990/1000 = 24 -> RED
        (246, 1000, 0),             # 25092/1000 = 25 -> GOLD
        (500 << 8, 500 << 8, 0),
        (100 << 8, 0, 0),           # max_stam=0 -> 0 RED
        (75 << 8, 300 << 8, 0),     # 25 px -> GOLD
    ]
    for st, mst, st_id in stam_cases:
        stats = [(10, st), (11, mst)]
        states = [st_id] if st_id else []
        ws = build_statlist_writes(stats, states)
        ws.append((SCR_UNIT_PLR_VA, build_unit_bytes(0, 1, 1, SCR_PATH_PLR_VA, SCR_STATLIST_VA)))
        add_case(
            "hud_stamina_bar", FN_HUD_DRAW_STAMINA,
            writes=ws,
            payload={"stam": st, "max_stam": mst, "has_stambarblue": 1 if st_id in (136, 180) else 0},
        )

    # --- 6. hud_xp_bar (18 cases) ---
    prev_92 = struct.unpack_from("<I", exp_bytes, 92 * 32 + 4)[0]
    prev_98 = struct.unpack_from("<I", exp_bytes, 98 * 32 + 4)[0]
    xp_cases = [
        # (cls, cur_lv, cur_xp, w, h)
        (1, 1, 0, 800, 600),                # 0 gained -> skip
        (1, 1, 250, 800, 600),              # half of 500 -> 59 px
        (1, 1, 499, 640, 480),              # 118 px at 640x480
        (1, 1, 500, 800, 600),              # exact 119 px
        (1, 1, 505, 800, 600),              # > 119 px -> clamped to 0 -> skip
        (0, 10, 40000, 800, 600),
        (2, 50, 50000000, 800, 600),
        (3, 80, 700000000, 800, 600),
        # Exact 0x0226B901 / 0x0226B902 / 0x0226B903 u32 overflow boundary at lv 92
        (1, 92, prev_92 + 0x0226B901, 800, 600),     # unshifted (0xFFFFFF77)
        (1, 92, prev_92 + 0x0226B902, 800, 600),     # first shifted (>= 0x0226B902)
        (1, 92, prev_92 + 0x0226B903, 800, 600),     # first u32 overflow without shift (0x100000065)!
        (1, 92, prev_92 + 0x05000000, 800, 600),     # large gained -> shifted >> 7
        (1, 98, prev_98 + 150000000, 800, 600),      # lv 98 large span
        (1, 99, 3520485254 + 50_000_000, 800, 600),  # max level 99 with non-zero fill (18 px) -> skip!
        (4, 99, 3520485254, 640, 480),               # max level 99 -> skip
        (5, 30, 4500000, 800, 600),
        (6, 70, 300000000, 640, 480),
        (1, 20, 100, 800, 600),                      # cur_xp < prev_xp -> gained=0 -> skip
    ]
    for cls, lv, xp, w, h in xp_cases:
        stats = [(12, lv), (13, s32(xp))]
        ws = build_statlist_writes(stats)
        ws.append((SCR_UNIT_PLR_VA, build_unit_bytes(0, cls, 1, SCR_PATH_PLR_VA, SCR_STATLIST_VA)))
        ws.append((G_SCREEN_W_VA, struct.pack("<II", w, h)))
        add_case(
            "hud_xp_bar", FN_HUD_DRAW_XP_BAR,
            writes=ws,
            payload={"cls": cls, "cur_lv": lv, "cur_xp": xp, "w": w, "h": h},
        )

    # --- 7. belt_hit_test (28 cases) ---
    belt_cases = []
    for res_set in (0, 1):
        for bt in (0, 1, 2, 3, 6):
            rec_off = (7 * res_set + bt) * 0x108
            nbox = belts_bytes[rec_off + 4]
            # Pick box 0 exact top-left, box 0 interior, last box exact bottom-right, and outside
            b0 = struct.unpack_from("<iiii", belts_bytes, rec_off + 8)
            bl = struct.unpack_from("<iiii", belts_bytes, rec_off + 8 + (nbox - 1) * 16)
            belt_cases.append((bt, res_set, b0[0], b0[2]))                  # exact top-left corner
            belt_cases.append((bt, res_set, (b0[0] + b0[1]) // 2, (b0[2] + b0[3]) // 2))
            belt_cases.append((bt, res_set, bl[1], bl[3]))                  # exact bottom-right corner
        belt_cases.append((3, res_set, 10, 10))                             # miss
        belt_cases.append((2, res_set, 500, 580))                           # miss
    # Limit to 28 clean cases (keep first 28)
    belt_cases = belt_cases[:28]
    for bt, res_set, mx, my in belt_cases:
        ws = [
            (G_CUR_BELT_TYPE_VA, struct.pack("<I", bt)),
            (G_INV_RES_SET_VA, struct.pack("<I", res_set)),
        ]
        add_case(
            "belt_hit_test", FN_BELT_HIT_TEST,
            args=[my], regs={"edi": mx}, writes=ws,
            payload={"belt_type": bt, "res_set": res_set, "mx": mx, "my": my},
        )

    # --- 8. keymap_lookup (20 cases) ---
    kl_cases = [
        (0, 1), (0, 0), (1, 1), (1, 0), (7, 1), (7, 0),
        (14, 1), (21, 1), (22, 1), (23, 1), (34, 1), (35, 0),
        (37, 0), (39, 1), (40, 1), (46, 1), (54, 1), (55, 1), (56, 1), (99, 1),
    ]
    for act, sl in kl_cases:
        add_case("keymap_lookup", FN_KEYMAP_GET_VK, ecx=act, edx=sl, payload={"action_id": act, "slot": sl})

    # --- 9. keymap_valid_vk (30 cases) ---
    vk_cases = [
        0x00, 0x01, 0x02, 0x04, 0x08, 0x09, 0x0D, 0x10, 0x11, 0x12,
        0x1B, 0x20, 0x25, 0x28, 0x2C, 0x30, 0x39, 0x41, 0x5A, 0x5B,
        0x60, 0x70, 0x7B, 0x87, 0x90, 0xC0, 0x100, 0x103, 0x104, 0x105,
    ]
    for vk in vk_cases:
        add_case("keymap_valid_vk", FN_KEYMAP_IS_BINDABLE, ecx=vk, payload={"vk": vk})

    # --- 10. keymap_rebind (18 cases) ---
    rb_cases = [
        (0, 1, 0x4B),     # bind 'K' to Char (act 0)
        (0, 1, 0x49),     # steal 'I' from Inv (act 1)
        (56, 1, 0x4B),    # Esc action 56 locked -> returns 0, err=0
        (57, 1, 0x4B),    # out of range -> returns 0, err=0
        (0, 1, 0x1B),     # VK_ESCAPE unbindable -> returns 0, err=0x0F8B
        (0, 1, 0x25),     # VK_LEFT unbindable -> 0, 0x0F8B
        (0, 1, 0x105),    # >0x104 unbindable -> 0, 0x0F8B
        (34, 1, 0x103),   # WheelUp on hold action 34 (Ctrl-Run) -> 0, 0x0F8A
        (36, 1, 0x104),   # WheelDown on hold action 36 (Shift-Stand) -> 0, 0x0F8A
        (37, 1, 0x103),   # WheelUp on hold action 37 (Alt-ShowItems) -> 0, 0x0F8A
        (42, 1, 0x104),   # WheelDown on keyup-only action 42 (PrtSc) -> 0, 0x0F8A
        (0, 1, 0x103),    # WheelUp on non-hold action 0 (Char) -> OK (steals from act 39!)
        (1, 0, 0x104),    # WheelDown on non-hold action 1 -> OK
        (0, 1, 0x2C),     # PrtSc on action with fn_keydown != NULL -> 0, 0x0F8B
        (42, 0, 0x2C),    # PrtSc on action 42 (fn_keydown == NULL!) -> OK (steals from slot 1)
        (46, 1, 0x47),    # bind 'G' to unbound skill hotkey 9 (act 46) -> OK
        (55, 0, 0x101),   # bind Mouse4 to act 55 slot 0 -> steals from act 37 slot 0!
        (0, 2, 0x4B),     # nonexistent slot 2 -> restores stolen key, returns 0
    ]
    for act, sl, vk in rb_cases:
        add_case(
            "keymap_rebind", FN_KEYMAP_REBIND, ecx=act, edx=sl,
            args=[vk, SCR_ERR_VA],
            dumps=[(SCR_ERR_VA, 2), (G_KEY_BINDINGS_VA, 114 * 10)],
            payload={"action_id": act, "slot": sl, "vk": vk},
        )

    # --- 11. keymap_sync_mouse (8 cases) ---
    sm_cases = [
        [],  # stock defaults (0x100->act7, 0x101->act37, 0x102->act35, 0x103->act39, 0x104->act40)
        [(34, 1, 0x103)],                  # wheel up on hold act 34 -> cleared to 0xFFFF!
        [(36, 1, 0x104)],                  # wheel down on hold act 36 -> cleared to 0xFFFF!
        [(37, 0, 0x103), (42, 1, 0x104)],  # both wheels on hold/keyup -> both cleared!
        [(0, 0, 0x100), (1, 0, 0x101)],    # remap m3->act0, m4->act1
        [(12, 0, 0x102), (13, 0, 0x103), (14, 0, 0x104)],
        [(34, 0, 0x100)],                  # m3 on hold act 34 -> allowed, caches BOTH down & up!
        [(36, 0, 0x102)],                  # m5 on hold act 36 -> allowed, caches BOTH down & up!
    ]
    for overrides in sm_cases:
        tbl = list(def_keys)
        for act, sl, new_vk in overrides:
            for i, (a, k, s) in enumerate(tbl):
                if k == new_vk:
                    tbl[i] = (a, 0xFFFF, s)
            for i, (a, k, s) in enumerate(tbl):
                if a == act and s == sl:
                    tbl[i] = (a, new_vk, s)
        raw = b"".join(struct.pack("<IHI", a, k, s) for a, k, s in tbl)
        add_case(
            "keymap_sync_mouse", FN_KEYMAP_SYNC_MOUSE,
            writes=[(G_KEY_BINDINGS_VA, raw)],
            dumps=[
                (G_MOUSE_M3_DOWN_VA, 8),
                (G_MOUSE_M5_UP_VA, 4),
                (G_MOUSE_WU_DOWN_VA, 20),
                (G_KEY_BINDINGS_VA, 114 * 10),
            ],
            payload={"overrides": overrides},
        )

    # --- 12. unpack_pkt18 / 95 / 96 (24 cases) ---
    # Real S2C 0x95 vector from net/messages.md Example 2:
    real_95 = bytes.fromhex("95a00ffe853301776276027716")
    add_case(
        "unpack_pkt95", FN_UNPACK_PKT95,
        writes=[(SCR_PKT_IN_VA, real_95)],
        regs={"eax": SCR_PKT_IN_VA, "esi": SCR_PKT_OUT_VA},
        dumps=[(SCR_PKT_OUT_VA, 13)],
        payload={"kind": "95", "pkt_hex": real_95.hex()},
    )
    for _ in range(7):
        pkt = pack_bits_lsb([
            (0x95, 8),
            (rng.randint(0, 0x7FFF), 15),
            (rng.randint(0, 0x7FFF), 15),
            (rng.randint(0, 0x7FFF), 15),
            (rng.randint(0, 0xFFFF), 16),
            (rng.randint(0, 0xFFFF), 16),
            (rng.randint(0, 0xFF), 8),
            (rng.randint(0, 0xFF), 8),
        ], 13)
        add_case(
            "unpack_pkt95", FN_UNPACK_PKT95,
            writes=[(SCR_PKT_IN_VA, pkt)],
            regs={"eax": SCR_PKT_IN_VA, "esi": SCR_PKT_OUT_VA},
            dumps=[(SCR_PKT_OUT_VA, 13)],
            payload={"kind": "95", "pkt_hex": pkt.hex()},
        )
    for _ in range(8):
        pkt = pack_bits_lsb([
            (0x18, 8),
            (rng.randint(0, 0x7FFF), 15),
            (rng.randint(0, 0x7FFF), 15),
            (rng.randint(0, 0x7FFF), 15),
            (rng.randint(0, 0x7F), 7),
            (rng.randint(0, 0x7F), 7),
            (rng.randint(0, 0xFFFF), 16),
            (rng.randint(0, 0xFFFF), 16),
            (rng.randint(0, 0xFF), 8),
            (rng.randint(0, 0xFF), 8),
        ], 15)
        add_case(
            "unpack_pkt18", FN_UNPACK_PKT18,
            writes=[(SCR_PKT_IN_VA, pkt)],
            regs={"eax": SCR_PKT_IN_VA, "esi": SCR_PKT_OUT_VA},
            dumps=[(SCR_PKT_OUT_VA, 15)],
            payload={"kind": "18", "pkt_hex": pkt.hex()},
        )
    for _ in range(8):
        pkt = pack_bits_lsb([
            (0x96, 8),
            (rng.randint(0, 0x7FFF), 15),
            (rng.randint(0, 0xFFFF), 16),
            (rng.randint(0, 0xFFFF), 16),
            (rng.randint(0, 0xFF), 8),
            (rng.randint(0, 0xFF), 8),
        ], 9)
        add_case(
            "unpack_pkt96", FN_UNPACK_PKT96,
            writes=[(SCR_PKT_IN_VA, pkt)],
            regs={"eax": SCR_PKT_IN_VA, "esi": SCR_PKT_OUT_VA},
            dumps=[(SCR_PKT_OUT_VA, 9)],
            payload={"kind": "96", "pkt_hex": pkt.hex()},
        )

    # --- 13. pkt96_vel_decode (16 cases) ---
    vel_vecs = [
        (100, 5000, 5000, 0x00, 0x00),
        (250, 5000, 5000, 0x01, 0x7F),
        (500, 5000, 5000, 0x80, 0x80),  # CRITICAL: 0x80 -> +128!
        (500, 5000, 5000, 0x81, 0xFF),  # 0x81 -> -127, 0xFF -> -1
        (0, 10, 10, 0xE0, 0xF0),        # underflow wraps mod 65536!
        (0x7FFF, 0xFFF0, 0xFF80, 0x20, 0x80),  # overflow wraps mod 65536!
        (1234, 5048, 5043, 0xB8, 0x05),
        (999, 5048, 5043, 0x7F, 0x81),
    ]
    for _ in range(8):
        vel_vecs.append((
            rng.randint(0, 0x7FFF), rng.randint(100, 60000), rng.randint(100, 60000),
            rng.randint(0, 0xFF), rng.randint(0, 0xFF),
        ))
    for stam, x, y, vx_r, vy_r in vel_vecs:
        pkt = pack_bits_lsb([(0x96, 8), (stam, 15), (x, 16), (y, 16), (vx_r, 8), (vy_r, 8)], 9)
        ws = build_statlist_writes([(10, 0)])
        ws.append((SCR_UNIT_PLR_VA, build_unit_bytes(0, 1, 2, SCR_PATH_PLR_VA, SCR_STATLIST_VA)))
        ws.append((SCR_PKT_IN_VA, pkt))
        add_case(
            "pkt96_vel_decode", FN_CLT_PKT96, ecx=SCR_PKT_IN_VA,
            writes=ws,
            dumps=[(SCR_STATS_ARR_VA, 8)],
            payload={"pkt_hex": pkt.hex()},
            suite="pkt96",
        )

    # --- 14. pos_reconcile (44 cases) ---
    # (is_local, unit_type, unit_mode, cur_x, cur_y, srv_x, srv_y, rec_mode, pred_x, pred_y, ping)
    rec_cases = [
        # Zero coord early return
        (True, 0, 1, 500, 500, 0, 500, 0, 0, 0, 0),
        (True, 0, 1, 500, 500, 500, 0, 0, 0, 0, 0),
        # Local player neutral (mode 1): thresh = 3 + ((ping + 50) >> 7)
        (True, 0, 1, 500, 500, 503, 500, 0, 0, 0, 0),     # dx=3 <= 3 (RET)
        (True, 0, 1, 500, 500, 504, 500, 0, 0, 0, 0),     # dx=4 > 3 -> C2S 0x5F!
        (True, 0, 1, 500, 500, 504, 500, 0, 0, 0, 77),    # (77+50)>>7=0 -> thresh=3 -> 0x5F!
        (True, 0, 1, 500, 500, 504, 500, 0, 0, 0, 78),    # (78+50)>>7=1 -> thresh=4 -> RET!
        (True, 0, 1, 500, 500, 505, 500, 0, 0, 0, 205),   # (205+50)>>7=1 -> thresh=4 -> 0x5F!
        (True, 0, 1, 500, 500, 505, 500, 0, 0, 0, 206),   # (206+50)>>7=2 -> thresh=5 -> RET!
        (True, 0, 1, 500, 500, 507, 500, 0, 0, 0, 500),   # (500+50)>>7=4 -> thresh=7 -> RET!
        (True, 0, 1, 500, 500, 508, 500, 0, 0, 0, 500),   # dx=8 > 7 -> 0x5F!
        # Local player walk (mode 2) & other (mode 6, 7): thresh = 5 + ping_term
        (True, 0, 2, 500, 500, 505, 500, 0, 0, 0, 0),     # dx=5 <= 5 -> RET
        (True, 0, 2, 500, 500, 506, 500, 0, 0, 0, 0),     # dx=6 > 5 -> 0x5F
        (True, 0, 6, 500, 500, 506, 500, 0, 0, 0, 78),    # thresh=6 -> RET
        (True, 0, 7, 500, 500, 507, 500, 0, 0, 0, 78),    # dx=7 > 6 -> 0x5F
        # Local player run (mode 3): thresh = 7 + ping_term
        (True, 0, 3, 500, 500, 507, 500, 0, 0, 0, 0),     # dx=7 <= 7 -> RET
        (True, 0, 3, 500, 500, 508, 500, 0, 0, 0, 0),     # dx=8 > 7 -> 0x5F
        (True, 0, 3, 500, 500, 508, 500, 0, 0, 0, 78),    # thresh=8 -> RET
        (True, 0, 3, 500, 500, 509, 500, 0, 0, 0, 78),    # dx=9 > 8 -> 0x5F
        # Diagonal within thresh -> calls UnitSpriteOnScreen (OBS 0x004DBF20)!
        (True, 0, 3, 500, 500, 503, 503, 0, 0, 0, 0),
        (True, 0, 1, 500, 500, 498, 502, 0, 0, 0, 0),
        # Explicit rec_mode=1 (thresh=10) and rec_mode=2 (thresh=0)
        (True, 0, 1, 500, 500, 510, 500, 1, 0, 0, 0),     # dx=10 <= 10 -> RET
        (True, 0, 1, 500, 500, 511, 500, 1, 0, 0, 0),     # dx=11 > 10 -> 0x5F
        (True, 0, 3, 500, 500, 501, 500, 2, 0, 0, 500),   # mode=2 thresh=0 -> 0x5F!
        (True, 0, 3, 500, 500, 500, 500, 2, 0, 0, 500),   # exact match -> RET
        # Velocity lookahead rescue (mode=0, predX>0, distSq(cur,srv)<100, distSq(cur,pred)<distSq(cur,srv))
        (True, 0, 1, 500, 500, 509, 500, 0, 508, 500, 0), # d_srv=81<100, d_pred=64<81 -> rescued! (RET)
        (True, 0, 1, 500, 500, 510, 500, 0, 508, 500, 0), # d_srv=100 NOT < 100 -> 0x5F!
        (True, 0, 1, 500, 500, 507, 507, 0, 506, 506, 0), # d_srv=98<100, d_pred=72<98 -> rescued -> OBS onscreen!
        (True, 0, 1, 500, 500, 508, 506, 0, 507, 505, 0), # d_srv=100 NOT < 100 -> 0x5F!
        (True, 0, 1, 500, 500, 509, 500, 0, 510, 500, 0), # d_pred=100 >= d_srv=81 -> NOT rescued -> 0x5F!
        (True, 0, 1, 500, 500, 509, 500, 0, 0, 500, 0),   # predX=0 -> lookahead disabled -> 0x5F!
        (True, 0, 1, 500, 500, 509, 500, 1, 508, 500, 0), # rec_mode=1 -> dx=9<=10 -> RET
        (True, 0, 1, 500, 500, 509, 500, 2, 508, 500, 0), # rec_mode=2 -> lookahead disabled -> 0x5F!
        # Remote player (unit != localPlr, type=0): thresh=15, desync -> OBS 0x00463180
        (False, 0, 1, 500, 500, 515, 500, 0, 0, 0, 0),    # dx=15 <= 15 -> RET
        (False, 0, 1, 500, 500, 516, 500, 0, 0, 0, 0),    # dx=16 > 15 -> OBS RemotePlrSnap
        (False, 0, 3, 500, 500, 501, 500, 2, 0, 0, 0),    # mode=2 -> OBS RemotePlrSnap
        # Monster (type=1): mode 3..5 -> thresh=5; mode 6..11 -> thresh=7; other -> 15; desync -> OBS 0x00650C60
        (False, 1, 3, 500, 500, 505, 500, 0, 0, 0, 0),    # thresh=5 -> RET
        (False, 1, 4, 500, 500, 506, 500, 0, 0, 0, 0),    # thresh=5 -> OBS PathTeleport
        (False, 1, 5, 500, 500, 506, 500, 0, 0, 0, 0),    # thresh=5 -> OBS PathTeleport
        (False, 1, 6, 500, 500, 507, 500, 0, 0, 0, 0),    # thresh=7 -> RET
        (False, 1, 8, 500, 500, 508, 500, 0, 0, 0, 0),    # thresh=7 -> OBS PathTeleport
        (False, 1, 11, 500, 500, 507, 500, 0, 0, 0, 0),   # thresh=7 -> RET
        (False, 1, 1, 500, 500, 515, 500, 0, 0, 0, 0),    # thresh=15 -> RET
        (False, 1, 2, 500, 500, 516, 500, 0, 0, 0, 0),    # thresh=15 -> OBS PathTeleport
        (False, 1, 15, 500, 500, 516, 500, 0, 0, 0, 0),   # thresh=15 -> OBS PathTeleport
    ]
    room_bytes = build_room_bytes(400, 400, 200, 200)
    for is_loc, utype, umode, cx, cy, sx, sy, rmode, px, py, ping in rec_cases:
        u_va = SCR_UNIT_PLR_VA if is_loc else SCR_UNIT_OTH_VA
        p_va = SCR_PATH_PLR_VA if is_loc else SCR_PATH_OTH_VA
        ws = [
            (G_CLIENT_PING_VA, struct.pack("<I", ping)),
            (SCR_ROOM_VA, room_bytes),
            (p_va, build_path_bytes(cx, cy, SCR_ROOM_VA)),
            (u_va, build_unit_bytes(utype, 1, umode, p_va)),
        ]
        add_case(
            "pos_reconcile", FN_POS_RECONCILE,
            ecx=u_va, edx=sx,
            args=[sy, rmode, px, py],
            writes=ws,
            payload={
                "is_local": is_loc, "unit_type": utype, "unit_mode": umode,
                "cur_x": cx, "cur_y": cy, "srv_x": sx, "srv_y": sy,
                "rec_mode": rmode, "pred_x": px, "pred_y": py, "ping": ping,
            },
        )

    # --- 15. client_fps_skip (20 cases) ---
    for n in (0, 1, 2, 9, 10, 19, 20, 29, 30, 50):
        for fps in (6, 7):
            add_case(
                "client_fps_skip", FN_CLIENT_SKIP_CAP, ecx=n, args=[fps],
                payload={"n": n, "fps": fps},
            )

    (out_dir / "cases_main.txt").write_text("\n".join(cases_main) + "\n")
    (out_dir / "meta_main.json").write_text(json.dumps(meta_main, indent=2) + "\n")
    (out_dir / "cases_pkt96.txt").write_text("\n".join(cases_pkt96) + "\n")
    (out_dir / "meta_pkt96.json").write_text(json.dumps(meta_pkt96, indent=2) + "\n")
    all_fams = set(m["family"] for m in meta_main) | set(m["family"] for m in meta_pkt96)
    print(f"Generated {len(meta_main)} main + {len(meta_pkt96)} pkt96 = {len(meta_main) + len(meta_pkt96)} cases across {len(all_fams)} families in {out_dir}")


# ---------------------------------------------------------------------------
# EmuBoundary output parser & checker
# ---------------------------------------------------------------------------
def parse_emu_out(path: Path) -> tuple[dict[int, dict], list[str], list[str]]:
    cases: dict[int, dict] = {}
    reads: list[str] = []
    writes: list[str] = []
    cur: dict | None = None
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("C "):
            parts = line.split()
            cid = int(parts[1])
            cur = {"id": cid, "fn": int(parts[2], 16), "status": "RET", "regs": {}, "dumps": {}, "stack": b""}
            if len(parts) > 3 and parts[3] in ("OBS", "STOP"):
                cur["status"] = parts[3]
                cur["pc"] = int(parts[4], 16)
                for kv in parts[5:]:
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        try:
                            cur["regs"][k] = int(v, 16) if k != "steps" else int(v)
                        except ValueError:
                            cur["regs"][k] = v
            else:
                for kv in parts[3:]:
                    if "=" in kv:
                        k, v = kv.split("=", 1)
                        cur["regs"][k] = int(v, 16) if k not in ("pop", "steps") else int(v)
            cases[cid] = cur
        elif line.startswith("A ") and cur is not None:
            cur["stack"] = bytes.fromhex(line[2:].strip())
        elif line.startswith("D ") and cur is not None:
            _, addr_s, hex_s = line.split(None, 2)
            cur["dumps"][int(addr_s, 16)] = bytes.fromhex(hex_s.strip())
        elif line.startswith("R "):
            reads.append(line)
        elif line.startswith("W "):
            writes.append(line)
    return cases, reads, writes


def eval_case(
    m: dict,
    res: dict,
    matrix: list[list[int]],
    def_keys: list[tuple[int, int, int]],
    dispatch: list[tuple[int, int, int]],
    belts_bytes: bytes,
    exp_bytes: bytes,
    mut: str | None = None,
) -> bool:
    fam = m["family"]
    p = m["payload"]
    st = res["status"]

    if fam == "ui_world_rect":
        if st != "RET":
            return False
        exp_ret, exp_rect = model_ui_world_rect(p["w"], p["open"], mut=mut)
        got_ret = res["regs"]["eax"] & 0xFF
        got_rect = list(struct.unpack("<4i", res["dumps"][SCR_OUT_VA]))
        return got_ret == exp_ret and got_rect == exp_rect

    if fam == "ui_can_open":
        exp = model_ui_can_open(matrix, p["panel_id"], p["mode"], p["open"], p["modal"], p["npc"], mut=mut)
        if exp["kind"] == "RET":
            return st == "RET" and res["regs"]["eax"] == exp["ret"]
        if st != "OBS" or res["pc"] != exp["pc"]:
            return False
        if exp["pc"] == FN_UI_SET_STATE:
            return res["regs"]["ecx"] == exp["ecx"] and res["regs"]["edx"] == exp["edx"]
        return True

    if fam == "viewport_panel_mode":
        exp = model_viewport_panel_mode(p["mode"], p["w"], p["view_w"], p["view_h"], mut=mut)
        if st != "OBS" or res["pc"] != FN_VIEW_CTX_SET_RECT:
            return False
        pm, pshift = struct.unpack("<Ii", res["dumps"][G_PANEL_MODE_VA])
        _, a1, a2, a3 = struct.unpack_from("<IIII", res["stack"], 0)
        return pm == exp["panel_mode"] and pshift == exp["panel_shift"] and a2 == exp["rect_w"] and a3 == exp["rect_h"]

    if fam == "hud_life_orb":
        exp = model_hud_life_orb(p["hp"], p["max_hp"], p["plr_mode"], p["has_pot"], p["pot_pct"], p["has_poison"], mut=mut)
        if exp["kind"] == "RET":
            return st == "RET"
        if st != "OBS" or res["pc"] != exp["pc"]:
            return False
        if exp["pc"] == FN_DRV_DRAW_ORB_FILL:
            # stdcall/cdecl args: (pCelDesc, x, y, y0, h, mode)
            _, p_desc, _, _, y0, h, _ = struct.unpack_from("<7I", res["stack"], 0)
            # Read cel frame from stack dump
            stk_dump = res["dumps"][0x7FEFFC00]
            cel_off = p_desc - 0x7FEFFC00
            cel = struct.unpack_from("<I", stk_dump, cel_off)[0] if 0 <= cel_off <= len(stk_dump) - 4 else -1
            return y0 == exp["arg_y0"] and h == exp["arg_h"] and cel == exp["cel"]
        return True

    if fam == "hud_stamina_bar":
        exp = model_hud_stamina_bar(p["stam"], p["max_stam"], p["has_stambarblue"], mut=mut)
        if st != "OBS" or res["pc"] != FN_HUD_FILL_RECT:
            return False
        _, fill, h, color, mode = struct.unpack_from("<5I", res["stack"], 0)
        return fill == exp["fill"] and (color & 0xFF) == exp["color"]

    if fam == "hud_xp_bar":
        exp = model_hud_xp_bar(exp_bytes, p["cls"], p["cur_lv"], p["cur_xp"], p["w"], p["h"], mut=mut)
        if exp["kind"] == "RET":
            return st == "RET"
        if st != "OBS" or res["pc"] != FN_DRV_DRAW_LINE:
            return False
        _, x0, y0, x1, y1, _, _ = struct.unpack_from("<7I", res["stack"], 0)
        return s32(x0) == exp["x0"] and s32(y0) == exp["y0"] and s32(x1) == exp["x1"]

    if fam == "belt_hit_test":
        if st != "RET":
            return False
        exp_slot = model_belt_hit_test(belts_bytes, p["belt_type"], p["res_set"], p["mx"], p["my"], mut=mut)
        return s32(res["regs"]["eax"]) == exp_slot

    if fam == "keymap_lookup":
        if st != "RET":
            return False
        exp_vk = model_keymap_get_vk(def_keys, p["action_id"], p["slot"], mut=mut)
        return (res["regs"]["eax"] & 0xFFFF) == exp_vk

    if fam == "keymap_valid_vk":
        if st != "RET":
            return False
        return res["regs"]["eax"] == model_keymap_is_bindable(p["vk"], mut=mut)

    if fam == "keymap_rebind":
        if st != "RET":
            return False
        exp_ret, exp_err, exp_keys = model_keymap_rebind(def_keys, dispatch, p["action_id"], p["slot"], p["vk"], mut=mut)
        got_err = struct.unpack("<H", res["dumps"][SCR_ERR_VA])[0]
        got_keys = [struct.unpack_from("<IHI", res["dumps"][G_KEY_BINDINGS_VA], i * 10) for i in range(114)]
        return res["regs"]["eax"] == exp_ret and got_err == exp_err and got_keys == exp_keys

    if fam == "keymap_sync_mouse":
        if st != "RET":
            return False
        tbl = list(def_keys)
        for act, sl, new_vk in p["overrides"]:
            for i, (a, k, s) in enumerate(tbl):
                if k == new_vk:
                    tbl[i] = (a, 0xFFFF, s)
            for i, (a, k, s) in enumerate(tbl):
                if a == act and s == sl:
                    tbl[i] = (a, new_vk, s)
        exp_out, exp_keys = model_keymap_sync_mouse(tbl, dispatch, mut=mut)
        m3_d, m4_u = struct.unpack("<II", res["dumps"][G_MOUSE_M3_DOWN_VA])
        m5_u, = struct.unpack("<I", res["dumps"][G_MOUSE_M5_UP_VA])
        wu_d, wd_d, m3_u, m5_d, m4_d = struct.unpack("<5I", res["dumps"][G_MOUSE_WU_DOWN_VA])
        got_out = {
            "m3_down": m3_d, "m3_up": m3_u, "m4_down": m4_d, "m4_up": m4_u,
            "m5_down": m5_d, "m5_up": m5_u, "wu_down": wu_d, "wd_down": wd_d,
        }
        got_keys = [struct.unpack_from("<IHI", res["dumps"][G_KEY_BINDINGS_VA], i * 10) for i in range(114)]
        return got_out == exp_out and got_keys == exp_keys

    if fam in ("unpack_pkt18", "unpack_pkt95", "unpack_pkt96"):
        if st != "RET":
            return False
        pkt = bytes.fromhex(p["pkt_hex"])
        exp_b = model_unpack_pkt(pkt, p["kind"], mut=mut)
        return res["dumps"][SCR_PKT_OUT_VA][: len(exp_b)] == exp_b

    if fam == "pkt96_vel_decode":
        exp = model_pkt96_handler(bytes.fromhex(p["pkt_hex"]), mut=mut)
        if st != "OBS" or res["pc"] != FN_POS_RECONCILE:
            return False
        _, srv_y, mode, pred_x, pred_y = struct.unpack_from("<5I", res["stack"], 0)
        got_stam = struct.unpack_from("<HHi", res["dumps"][SCR_STATS_ARR_VA], 0)[2]
        return (
            (res["regs"]["edx"] & 0xFFFF) == exp["srv_x"]
            and (srv_y & 0xFFFF) == exp["srv_y"]
            and mode == exp["mode"]
            and (pred_x & 0xFFFF) == exp["pred_x"]
            and (pred_y & 0xFFFF) == exp["pred_y"]
            and got_stam == exp["stam_q8"]
        )

    if fam == "pos_reconcile":
        exp = model_pos_reconcile(
            p["is_local"], p["unit_type"], p["unit_mode"],
            p["cur_x"], p["cur_y"], p["srv_x"], p["srv_y"],
            p["rec_mode"], p["pred_x"], p["pred_y"], p["ping"],
            mut=mut,
        )
        if exp["kind"] == "RET":
            return st == "RET"
        if st != "OBS" or res["pc"] != exp["pc"]:
            return False
        if exp["pc"] == FN_SEND_5_WW:
            _, arg_y = struct.unpack_from("<II", res["stack"], 0)
            return (
                (res["regs"]["ecx"] & 0xFF) == exp["op"]
                and (res["regs"]["edx"] & 0xFFFF) == exp["cur_x"]
                and (arg_y & 0xFFFF) == exp["cur_y"]
            )
        if exp["pc"] == FN_REMOTE_PLR_SNAP:
            _, sx, sy = struct.unpack_from("<3I", res["stack"], 0)
            return sx == exp["srv_x"] and sy == exp["srv_y"]
        if exp["pc"] == FN_PATH_TELEPORT:
            _, _, _, _, sx, sy = struct.unpack_from("<6I", res["stack"], 0)
            return sx == exp["srv_x"] and sy == exp["srv_y"]
        return True

    if fam == "client_fps_skip":
        if st != "RET":
            return False
        return (res["regs"]["eax"] & 0xFF) == model_client_skip_cap(p["n"], p["fps"], mut=mut)

    raise ValueError(f"Unknown family {fam}")


MUTATIONS = [
    ("ui_world_rect", "world_rect_drop_1d"),
    ("ui_can_open", "can_open_no_modal_exempt"),
    ("ui_can_open", "can_open_rule3_allow"),
    ("viewport_panel_mode", "vp_flip_shift_sign"),
    ("hud_life_orb", "orb_no_alive_floor"),
    ("hud_life_orb", "orb_ignore_poison"),
    ("hud_stamina_bar", "stam_red_lt_24"),
    ("hud_stamina_bar", "stam_ignore_stambarblue"),
    ("hud_xp_bar", "xp_no_overflow_shift"),
    ("hud_xp_bar", "xp_shift_at_904"),
    ("hud_xp_bar", "xp_max_lv_le"),
    ("belt_hit_test", "belt_strict_lt"),
    ("keymap_lookup", "keymap_ignore_slot"),
    ("keymap_valid_vk", "vk_reject_synth"),
    ("keymap_rebind", "rebind_allow_esc"),
    ("keymap_rebind", "rebind_allow_wheel_hold"),
    ("keymap_sync_mouse", "sync_keep_wheel_hold"),
    ("unpack_pkt95", "unpack_95_16b_hp"),
    ("pkt96_vel_decode", "vel8_signed_0x80"),
    ("pos_reconcile", "rec_no_ping_term"),
    ("pos_reconcile", "rec_no_lookahead"),
    ("pos_reconcile", "rec_lookahead_le_100"),
    ("client_fps_skip", "skip_cap_30"),
]


def check_all(repo_root: Path, out_dir: Path) -> int:
    pe = load_game_pe(repo_root)
    matrix = load_ui_matrix(pe)
    def_keys = load_default_keys(pe)
    dispatch = load_key_dispatch(pe)
    belts_bytes = load_belts(repo_root)
    exp_bytes = load_experience(repo_root)

    meta_main = json.loads((out_dir / "meta_main.json").read_text())
    meta_pkt96 = json.loads((out_dir / "meta_pkt96.json").read_text())
    emu_main, reads_m, writes_m = parse_emu_out(out_dir / "emu_main.out")
    emu_pkt96, reads_p, writes_p = parse_emu_out(out_dir / "emu_pkt96.out")
    reads = reads_m + reads_p
    writes = writes_m + writes_p

    paired: list[tuple[dict, dict | None]] = []
    for m in meta_main:
        paired.append((m, emu_main.get(m["id"])))
    for m in meta_pkt96:
        paired.append((m, emu_pkt96.get(m["id"])))

    fam_totals: dict[str, int] = {}
    fam_mm: dict[str, int] = {}
    total_mm = 0
    for m, res in paired:
        fam = m["family"]
        fam_totals[fam] = fam_totals.get(fam, 0) + 1
        fam_mm.setdefault(fam, 0)
        if res is None or not eval_case(m, res, matrix, def_keys, dispatch, belts_bytes, exp_bytes):
            fam_mm[fam] += 1
            total_mm += 1
            print(f"MISMATCH suite={m['suite']} id={m['id']} family={fam} payload={m['payload']} res={res}")

    print(f"total_cases={len(paired)} checked={len(emu_main) + len(emu_pkt96)} mismatches={total_mm}")
    print(f"untraced_reads={len(reads)} untraced_writes={len(writes)}")
    if reads:
        for r in reads[:30]:
            print(f"  UNTRACED_READ  {r}")
    if writes:
        for w in writes[:30]:
            print(f"  UNTRACED_WRITE {w}")

    for fam in sorted(fam_totals):
        print(f"  family={fam:<20s} cases={fam_totals[fam]:3d} mismatches={fam_mm[fam]}")

    print("negative_controls:")
    ctrl_fail = 0
    for target_fam, mut in MUTATIONS:
        mm = 0
        for m, res in paired:
            if m["family"] != target_fam:
                continue
            if res is None or not eval_case(m, res, matrix, def_keys, dispatch, belts_bytes, exp_bytes, mut=mut):
                mm += 1
        ok = mm >= 1
        if not ok:
            ctrl_fail += 1
        print(f"  mutation={mut:<26s} mismatches={mm:3d} ({'PASS' if ok else 'FAIL'})")

    return 0 if (total_mm == 0 and len(reads) == 0 and len(writes) == 0 and ctrl_fail == 0) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("generate", "check"))
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    repo_root = Path(__file__).resolve().parent.parent
    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = repo_root / out_dir
    if args.cmd == "generate":
        generate_all(repo_root, out_dir)
        return 0
    return check_all(repo_root, out_dir)


if __name__ == "__main__":
    sys.exit(main())
