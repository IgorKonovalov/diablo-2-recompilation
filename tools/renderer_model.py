#!/usr/bin/env python3
"""ADR-0015 p-code emulation harness and independent Python models for Plan 0079 Phase 2.

Exercises Game.exe's own unmodified code via tools/ghidra.sh emuboundary:
  Projection & inverse:
    - 0x00643260 (sub_00643260_SubtileToIsoPx): subtile (sx, sy) -> iso px ((sx-sy)*16, (sx+sy)*8)
    - 0x00643290 (sub_00643290_SubtileToIso): 1/32-subtile (u, v) -> ((u-v)>>1, (u+v)>>2)
    - 0x00643310 (sub_00643310_MacroTileToIsoPx): macro-tile (tx, ty) -> ((tx-ty)*80, ((tx+ty)*80)>>1)
    - 0x00643340 (sub_00643340_IsoPxToMacroTile): iso px -> macro-tile with C trunc-div negative -1
    - 0x006433C0 (sub_006433C0_RoomCornerToIsoPx): macro-tile corner -> ((tx-ty)*80-80, (tx+ty)*40+80)
    - 0x00643470 (sub_00643470_SubtileToIsoOffset): subtile -> ((sx-sy)*16-16, (sx+sy)*8+16)
    - 0x00643510 (sub_00643510_IsoPxToSubtile): inverse iso px -> ((2*py+px)>>5, (2*py-px)>>5)
    - 0x0045AFF0 (sub_0045AFF0_ScreenToWorldPick): screen -> subtile (ortho & perspective inverse warp)
    - 0x006B97D0 (sub_006B97D0_D3dPerspInit) + 0x006B9860 (sub_006B9860_D3dPerspProject): 3D perspective
  Draw-order sort, wall cutaway & DT1 material:
    - 0x0064C0C0 (sub_0064C0C0_RoomUnitsSortByIsoY): stable bubble sort of room->unitList by UnitGetIsoY
    - 0x004DD060 (sub_004DD060_WallCutawayTest): region-based occluding wall cutaway test
    - 0x004CAD60 (sub_004CAD60_FloorTileMaterial): DT1 u16 flags16 material priority (incl. 0x400 snow)
  Subtile light grid & falloff accumulation:
    - 0x00474080 (sub_00474080_LightOctDist): octagonal distance (max*0x3D7 + min*0x197) >> 10
    - 0x004747C0 (sub_004747C0_LightGridAccum): clamped intensity + reciprocal-LUT weighted RGB blend
    - 0x004748D0 (sub_004748D0_LightApplyCircle): full 48x48 circular falloff loop + quality=0 caps
    - 0x00475AA0 (sub_00475AA0_LightGridSample): subtile light grid lookup with 0..47 clamping

Usage:
  python3 -I tools/renderer_model.py generate --out-dir workspace/logs/r79p2
  python3 -I tools/renderer_model.py check --out-dir workspace/logs/r79p2
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import json
import random
import struct
import sys
import zlib
from pathlib import Path

# ---------------------------------------------------------------------------
# Pinned Game.exe (image base 0x00400000) addresses
# ---------------------------------------------------------------------------
FN_SUBTILE_TO_ISO_PX = 0x00643260
FN_SUBTILE_TO_ISO = 0x00643290
FN_MACRO_TO_ISO_PX = 0x00643310
FN_ISO_PX_TO_MACRO = 0x00643340
FN_ROOM_CORNER_TO_ISO = 0x006433C0
FN_SUBTILE_TO_ISO_OFF = 0x00643470
FN_ISO_PX_TO_SUBTILE = 0x00643510
FN_SCREEN_TO_WORLD_PICK = 0x0045AFF0
FN_D3D_PERSP_INIT = 0x006B97D0
FN_D3D_PERSP_PROJECT = 0x006B9860
FN_ROOM_UNITS_SORT = 0x0064C0C0
FN_WALL_CUTAWAY_TEST = 0x004DD060
FN_FLOOR_TILE_MATERIAL = 0x004CAD60
FN_LIGHT_OCT_DIST = 0x00474080
FN_LIGHT_GRID_ACCUM = 0x004747C0
FN_LIGHT_APPLY_CIRCLE = 0x004748D0
FN_LIGHT_GRID_SAMPLE = 0x00475AA0

GUARD_FATAL_ASSERT = 0x00408090
GUARD_ABORT = 0x00681E09

# Image globals touched by the emulated functions
G_SCREEN_WIDTH_VA = 0x0071146C
G_USE_RGB_LIGHT_VA = 0x00712B8C
G_WALL_CUTAWAY_MODE_VA = 0x0072A968
G_PERSP_USER_VA = 0x0072DA48
G_PERSP_LEVEL_VA = 0x0072DA4C
G_CAM_Y_VA = 0x007A5208
G_CAM_X_VA = 0x007A520C
G_PANEL_SHIFT_X_VA = 0x007A5214
G_LOCAL_PLAYER_VA = 0x007A6A70
G_LIGHT_MIN_X_VA = 0x007B0A54
G_LIGHT_MIN_Y_VA = 0x007B0A58
G_LIGHT_MAX_X_VA = 0x007B0A5C
G_LIGHT_MAX_Y_VA = 0x007B0A60
G_LIGHT_RECIP_VA = 0x007B0A68       # 256 * 4 = 0x400 B
G_LIGHT_GRID_VA = 0x007B0E68        # 48 * 48 * 8 = 0x4800 B
G_PLAYER_TILE_X_VA = 0x007C8A08
G_PLAYER_REGION_ID_VA = 0x007C8A0C
G_PLAYER_TILE_Y_VA = 0x007C8A10
G_DRV_SCREEN_W_VA = 0x007C9138
G_DRV_SCREEN_H_VA = 0x007C913C
G_D3D_PERSP_ORIGIN_X_VA = 0x00981740
G_D3D_PERSP_ORIGIN_Y_VA = 0x00981744
G_D3D_PERSP_LUT_VA = 0x00981748     # 8192 * 4 = 0x8000 B
G_D3D_PERSP_SCALE_VA = 0x00989748

# Unmapped scratch addresses for case inputs/outputs
SCRATCH_OUT_VA = 0x20001000         # 0x40 B general output buffer
SCRATCH_ROOM_VA = 0x20002000        # 0x100 B fake Room
SCRATCH_UNITS_VA = 0x20003000       # up to 8 units * 0x100 B
SCRATCH_PATHS_VA = 0x20004000       # up to 8 paths * 0x40 B
SCRATCH_TILE_VA = 0x20005000        # fake RoomTileEntry + LogicRegion + Dt1Tile
SCRATCH_LIGHT_VA = 0x20006000       # fake LightNode (0x34 B)
SCRATCH_PLR_VA = 0x20006100         # fake local player Unit (for quality=0 id compare)

# ---------------------------------------------------------------------------
# Signed 32-bit helpers matching x86 semantics
# ---------------------------------------------------------------------------

def s32(x: int) -> int:
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x & 0x80000000 else x


def u32(x: int) -> int:
    return x & 0xFFFFFFFF


def c_div(a: int, b: int) -> int:
    """C/x86 idiv: truncating signed integer division toward zero."""
    q = abs(a) // abs(b)
    return -q if (a < 0) ^ (b < 0) else q


def sar32(x: int, n: int) -> int:
    return s32(x) >> n


# ---------------------------------------------------------------------------
# Independent Python models
# ---------------------------------------------------------------------------

def model_subtile_to_iso_px(sx: int, sy: int) -> tuple[int, int]:
    """0x00643260: (sx, sy) -> ((sx - sy) * 16, (sx + sy) * 8)."""
    return (s32((sx - sy) << 4), s32((sx + sy) << 3))


def model_subtile_to_iso(u: int, v: int) -> tuple[int, int]:
    """0x00643290: (u, v) -> ((u - v) >> 1, (u + v) >> 2)."""
    return (sar32(s32(u - v), 1), sar32(s32(u + v), 2))


def model_macro_to_iso_px(tx: int, ty: int) -> tuple[int, int]:
    """0x00643310: (tx, ty) -> ((tx - ty) * 80, ((tx + ty) * 80) >> 1)."""
    px = s32(s32(tx - ty) * 80)
    py = sar32(s32(s32(tx + ty) * 80), 1)
    return (px, py)


def model_iso_px_to_macro(px: int, py: int, *, floor_div: bool = False) -> tuple[int, int]:
    """0x00643340: (px, py) -> macro-tile (tx, ty) with negative trunc-div -1 quirk."""
    u = s32(s32(py * 2) + px)
    v = s32(s32(py * 2) - px)
    if floor_div:
        return (u // 160, v // 160)
    tx = c_div(u, 160) - 1 if u < 0 else c_div(u, 160)
    ty = c_div(v, 160) - 1 if v < 0 else c_div(v, 160)
    return (s32(tx), s32(ty))


def model_room_corner_to_iso(tx: int, ty: int) -> tuple[int, int]:
    """0x006433C0: (tx, ty) -> ((tx - ty) * 80 - 80, (tx + ty) * 40 + 80)."""
    return (s32(s32(tx - ty) * 80 - 80), s32(s32(tx + ty) * 40 + 80))


def model_subtile_to_iso_offset(sx: int, sy: int) -> tuple[int, int]:
    """0x00643470: (sx, sy) -> ((sx - sy) * 16 - 16, (sx + sy) * 8 + 16)."""
    return (s32(s32(sx - sy) * 16 - 16), s32(s32(sx + sy) * 8 + 16))


def model_iso_px_to_subtile(px: int, py: int) -> tuple[int, int]:
    """0x00643510: (px, py) -> ((2*py + px) >> 5, (2*py - px) >> 5)."""
    return (sar32(s32(s32(py * 2) + px), 5), sar32(s32(s32(py * 2) - px), 5))


def model_screen_to_world_pick(
    sx: int,
    sy: int,
    cam_x: int,
    cam_y: int,
    panel_shift_x: int,
    screen_w: int,
    persp_user: int,
    persp_level: int,
    *,
    skip_persp: bool = False,
) -> tuple[int, int]:
    """0x0045AFF0: screen pixel -> world subtile (with optional perspective inverse warp)."""
    x, y = s32(sx), s32(sy)
    if not skip_persp and persp_user != 0 and persp_level != 0:
        # imul 0x99999999 (-1717986919); sar 4; add sign -> c_div(y, -40)
        y = s32(y + c_div(y, -40))
        half_w = c_div(screen_w, 2)
        q_y4 = c_div(y, 4)
        x = s32(x + c_div(s32(s32(40 - q_y4) * s32(x - half_w)), half_w))
    y = s32(y + cam_y)
    x = s32(x + s32(cam_x - panel_shift_x))
    return model_iso_px_to_subtile(x, y)


def build_d3d_persp_lut() -> list[int]:
    """0x006B97D0: 8192-entry reciprocal-Z LUT at 0x00981748."""
    lut = []
    for i in range(-0x1000, 0x1000):
        k = -2999 if i < -2998 else (2999 if i > 2998 else i)
        lut.append(s32(c_div(0x2EE000, k - 3000)))
    return lut


D3D_PERSP_LUT = build_d3d_persp_lut()


def model_d3d_persp_project(
    wx_fp: int,
    wy_fp: int,
    z_px: int,
    origin_x_fp: int,
    origin_y_fp: int,
    screen_w: int,
    screen_h: int,
    *,
    wrong_cos: bool = False,
) -> tuple[int, int]:
    """0x006B9860: D3D/Glide fixed-point 3D perspective projection."""
    u = sar32(s32(s32(wx_fp - origin_x_fp) * 24), 16)
    v = sar32(s32(s32(wy_fp - origin_y_fp) * 24), 16)
    s = s32(s32(u + v) * 0x2D4)
    h = s32(z_px * 0x4CC)
    cos_val = 0x370 if wrong_cos else 0x376
    z_idx = (sar32(s32(s32(s * cos_val) + s32(h << 9)), 20) - 0x1000) & 0x1FFF
    recip = D3D_PERSP_LUT[z_idx]
    sx = s32(sar32(s32(s32(s32(v - u) * recip) * 0x2D4), 20) + c_div(screen_w, 2))
    num_y = sar32(s32(s32(h * cos_val) - s32(s << 9)), 10)
    sy = s32(sar32(s32(num_y * recip), 20) + c_div(screen_h, 2) - 32)
    return (sx, sy)


def model_room_units_sort(
    units: list[tuple[int, int]], *, multi_pass: bool = False, unstable_tie: bool = False
) -> list[int]:
    """0x0064C0C0: single-pass stable bubble sort of room->unitList by ascending UnitGetIsoY.

    Quirk (0x0064C149 -> 0x0064C0E2): outer do-while jumps back to test esi (already 0) without
    reloading cur/next from *head, so each call performs at most ONE adjacent-swap pass.
    """
    arr = list(units)
    if len(arr) < 2:
        return [u for u, _ in arr]
    while True:
        swapped = False
        i = 0
        while i + 1 < len(arr):
            cond = (arr[i + 1][1] <= arr[i][1]) if unstable_tie else (arr[i + 1][1] < arr[i][1])
            if cond:
                arr[i], arr[i + 1] = arr[i + 1], arr[i]
                swapped = True
            i += 1
        if not multi_pass or not swapped:
            break
    return [u for u, _ in arr]


def model_wall_cutaway(
    has_region: bool,
    region_id: int,
    region_x: int,
    region_y: int,
    plr_region_id: int,
    plr_tile_x: int,
    plr_tile_y: int,
    *,
    use_le: bool = False,
) -> int:
    """0x004DD060 (g_WallCutawayRegionMode == 1): occluding wall cutaway predicate."""
    if not has_region or region_id == plr_region_id:
        return 0
    if use_le:
        return 1 if (plr_tile_x <= region_x or plr_tile_y <= region_y) else 0
    return 1 if (plr_tile_x < region_x or plr_tile_y < region_y) else 0


def model_floor_tile_material(
    has_tile: bool, flags16: int, *, drop_snow_400: bool = False
) -> int:
    """0x004CAD60: DT1 u16 flags16 -> footstep material code 0..6."""
    if not has_tile:
        return 0
    if flags16 & 0x0020:
        return 1
    if flags16 & 0x0008:
        return 2
    if flags16 & 0x0010:
        return 3
    if flags16 & 0x0040:
        return 4
    if flags16 & 0x0080:
        return 6
    if not drop_snow_400 and (flags16 & 0x0400):
        return 5
    return 0


def model_light_oct_dist(dx: int, dy: int, *, manhattan: bool = False) -> int:
    """0x00474080: octagonal distance (max*0x3D7 + min*0x197) >> 10."""
    ax = abs(s32(dx))
    ay = abs(s32(dy))
    if manhattan:
        return ax + ay
    hi, lo = (ax, ay) if ax >= ay else (ay, ax)
    return u32(hi * 0x3D7 + lo * 0x197) >> 10


LIGHT_RECIP = [0] + [0x10000 // k for k in range(1, 256)]


def model_light_accum_cell(
    old_i: int,
    old_r: int,
    old_g: int,
    old_b: int,
    add_i: int,
    src_r: int,
    src_g: int,
    src_b: int,
    *,
    unweighted_rgb: bool = False,
    no_clamp_i: bool = False,
) -> tuple[int, int, int, int]:
    """0x004747C0: single-cell intensity clamp + reciprocal-LUT intensity-weighted RGB mix."""
    new_i = (old_i + add_i) & 0xFF if no_clamp_i else min(255, old_i + add_i)
    if unweighted_rgb:
        new_r = min(255, (old_r + src_r) >> 1)
        new_g = min(255, (old_g + src_g) >> 1)
        new_b = min(255, (old_b + src_b) >> 1)
        return (new_i, new_r, new_g, new_b)
    inv = LIGHT_RECIP[new_i]
    new_r = min(255, u32(s32(old_r * old_i + src_r * add_i) * inv) >> 16)
    new_g = min(255, u32(s32(old_g * old_i + src_g * add_i) * inv) >> 16)
    new_b = min(255, u32(s32(old_b * old_i + src_b * add_i) * inv) >> 16)
    return (new_i, new_r, new_g, new_b)


def model_light_apply_circle(
    grid: list[tuple[int, int, int, int]],
    min_x: int,
    min_y: int,
    unit_type: int,
    unit_id: int,
    local_plr_id: int,
    lx: int,
    ly: int,
    cur_radius: int,
    intensity: int,
    r: int,
    g: int,
    b: int,
    quality: int,
    *,
    no_q0_cap: bool = False,
) -> list[tuple[int, int, int, int]]:
    """0x004748D0: circular subtile light falloff into 48x48 grid."""
    out = list(grid)
    rad = cur_radius
    if not (1 <= rad <= 255):
        return out
    if quality == 0 and not no_q0_cap:
        if unit_type == 0:
            if unit_id != local_plr_id and rad >= 16:
                rad = 16
        elif unit_type == 1:
            rad = 8
        elif unit_type == 3:
            return out
    max_x = min_x + 48
    max_y = min_y + 48
    start_x = (lx - (lx & 7)) - rad
    start_y = (ly - (ly & 7)) - rad
    span = (rad * 2) >> 3
    if (
        (start_x >> 3) > max_x
        or (start_x >> 3) + 1 + span < min_x
        or (start_y >> 3) > max_y
        or (start_y >> 3) + 1 + span < min_y
        or span < 0
    ):
        return out
    slope = c_div(intensity << 16, rad)
    n = span + 1
    cy = start_y
    for _ in range(n):
        dy = abs(ly - cy)
        cx = start_x
        for _ in range(n):
            dx = abs(lx - cx)
            d = model_light_oct_dist(dx, dy)
            atten = sar32(s32(s32(rad - d) * slope), 16)
            if atten > 0:
                gx = (cx >> 3) - min_x
                gy = (cy >> 3) - min_y
                if 0 <= gx < 48 and 0 <= gy < 48:
                    idx = gy * 48 + gx
                    oi, or_, og, ob = out[idx]
                    out[idx] = model_light_accum_cell(oi, or_, og, ob, atten, r, g, b)
            cx += 8
        cy += 8
    return out


def model_light_grid_sample(
    grid: list[tuple[int, int, int, int]],
    min_x: int,
    min_y: int,
    sx_x8: int,
    sy_x8: int,
) -> tuple[int, int, int, int]:
    """0x00475AA0: subtile light grid lookup with 0..47 clamp."""
    gx = max(0, min(47, (sar32(sx_x8, 3)) - min_x))
    gy = max(0, min(47, (sar32(sy_x8, 3)) - min_y))
    return grid[gy * 48 + gx]


# ---------------------------------------------------------------------------
# Case generation for EmuBoundary.java
# ---------------------------------------------------------------------------

def hex_dwords(*vals: int) -> str:
    return struct.pack(f"<{len(vals)}I", *[u32(v) for v in vals]).hex()


def make_grid_bytes(grid: list[tuple[int, int, int, int]]) -> bytes:
    buf = bytearray(48 * 48 * 8)
    for idx, (li, lr, lg, lb) in enumerate(grid):
        off = idx * 8
        buf[off + 4] = li & 0xFF
        buf[off + 5] = lr & 0xFF
        buf[off + 6] = lg & 0xFF
        buf[off + 7] = lb & 0xFF
    return bytes(buf)


def generate(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(7920)

    # Precompute reciprocal table bin for const load (same as 0x00475B40 writes)
    recip_bin = out_dir / "light_recip.bin"
    recip_bin.write_bytes(struct.pack("<256I", *LIGHT_RECIP))

    # Build mem.spec
    mem_lines = [
        "# Plan 0079 Phase 2 ADR-0015 memory spec (tools/renderer_model.py)",
        f"guard {GUARD_FATAL_ASSERT:08x}",
        f"guard {GUARD_ABORT:08x}",
        f"const load {G_LIGHT_RECIP_VA:08x} {recip_bin}",
        f"dword {G_USE_RGB_LIGHT_VA:08x} 00000001",
        f"dword {G_WALL_CUTAWAY_MODE_VA:08x} 00000001",
        f"dword {G_SCREEN_WIDTH_VA:08x} 00000320",
        f"dword {G_DRV_SCREEN_W_VA:08x} 00000320",
        f"dword {G_DRV_SCREEN_H_VA:08x} 00000258",
        f"dword {G_PERSP_USER_VA:08x} 00000000",
        f"dword {G_PERSP_LEVEL_VA:08x} 00000001",
        f"dword {G_CAM_X_VA:08x} 00000000",
        f"dword {G_CAM_Y_VA:08x} 00000000",
        f"dword {G_PANEL_SHIFT_X_VA:08x} 00000000",
        f"dword {G_LOCAL_PLAYER_VA:08x} {SCRATCH_PLR_VA:08x}",
        f"dword {G_PLAYER_TILE_X_VA:08x} 00000000",
        f"dword {G_PLAYER_REGION_ID_VA:08x} 00000000",
        f"dword {G_PLAYER_TILE_Y_VA:08x} 00000000",
        f"dword {G_LIGHT_MIN_X_VA:08x} 00000000",
        f"dword {G_LIGHT_MIN_Y_VA:08x} 00000000",
        f"dword {G_LIGHT_MAX_X_VA:08x} 00000030",
        f"dword {G_LIGHT_MAX_Y_VA:08x} 00000030",
        f"dword {G_D3D_PERSP_ORIGIN_X_VA:08x} 00000000",
        f"dword {G_D3D_PERSP_ORIGIN_Y_VA:08x} 00000000",
        f"dword {G_D3D_PERSP_SCALE_VA:08x} 00000100",
    ]
    mem_spec_path = out_dir / "mem.spec"
    mem_spec_path.write_text("\n".join(mem_lines) + "\n")

    cases_lines: list[str] = []
    meta: list[dict] = []

    def add_case(entry: dict, block: list[str]) -> None:
        entry["idx"] = len(meta)
        meta.append(entry)
        cases_lines.extend(block)
        cases_lines.append("")

    # ------------------------------------------------------------------
    # Family 1: SubtileToIsoPx (0x00643260) — stdcall(int *x, int *y)
    # ------------------------------------------------------------------
    pairs_1 = [(0, 0), (1, 0), (0, 1), (5, 5), (-5, 3), (3, -5), (-10, -7), (5000, 3200), (12345, 6789)]
    for _ in range(16):
        pairs_1.append((rng.randint(-4000, 12000), rng.randint(-4000, 12000)))
    for sx, sy in pairs_1:
        add_case(
            {"family": "subtile_to_iso_px", "sx": sx, "sy": sy},
            [
                f"w {SCRATCH_OUT_VA:08x} {hex_dwords(sx, sy)}",
                f"d {SCRATCH_OUT_VA:08x} 8",
                f"call {FN_SUBTILE_TO_ISO_PX:08x} 0 0 {SCRATCH_OUT_VA:08x} {SCRATCH_OUT_VA + 4:08x}",
            ],
        )

    # ------------------------------------------------------------------
    # Family 2: SubtileToIso (0x00643290) — stdcall(int *u, int *v)
    # ------------------------------------------------------------------
    pairs_2 = [(0, 0), (1, 0), (0, 1), (-1, 0), (0, -1), (32, 32), (33, 31), (-33, 17), (160000, 120000)]
    for _ in range(16):
        pairs_2.append((rng.randint(-50000, 200000), rng.randint(-50000, 200000)))
    for u, v in pairs_2:
        add_case(
            {"family": "subtile_to_iso", "u": u, "v": v},
            [
                f"w {SCRATCH_OUT_VA:08x} {hex_dwords(u, v)}",
                f"d {SCRATCH_OUT_VA:08x} 8",
                f"call {FN_SUBTILE_TO_ISO:08x} 0 0 {SCRATCH_OUT_VA:08x} {SCRATCH_OUT_VA + 4:08x}",
            ],
        )

    # ------------------------------------------------------------------
    # Family 3: MacroTileToIsoPx (0x00643310)
    # ------------------------------------------------------------------
    pairs_3 = [(0, 0), (1, 0), (0, 1), (-1, 1), (10, 20), (1000, 999), (-50, -30)]
    for _ in range(13):
        pairs_3.append((rng.randint(-500, 2000), rng.randint(-500, 2000)))
    for tx, ty in pairs_3:
        add_case(
            {"family": "macro_to_iso_px", "tx": tx, "ty": ty},
            [
                f"w {SCRATCH_OUT_VA:08x} {hex_dwords(tx, ty)}",
                f"d {SCRATCH_OUT_VA:08x} 8",
                f"call {FN_MACRO_TO_ISO_PX:08x} 0 0 {SCRATCH_OUT_VA:08x} {SCRATCH_OUT_VA + 4:08x}",
            ],
        )

    # ------------------------------------------------------------------
    # Family 4: IsoPxToMacroTile (0x00643340) — includes exact negative multiples of 160!
    # ------------------------------------------------------------------
    pairs_4 = [
        (0, 0), (160, 0), (-160, 0), (-1, 0), (0, -80), (-160, -80), (159, 0), (-161, 0),
        (320, 160), (-320, -160), (80, -40), (-80, 40), (1234, -567), (-1234, 567),
    ]
    for _ in range(26):
        pairs_4.append((rng.randint(-8000, 8000), rng.randint(-8000, 8000)))
    for px, py in pairs_4:
        add_case(
            {"family": "iso_px_to_macro", "px": px, "py": py},
            [
                f"s {SCRATCH_OUT_VA:08x} 8",
                f"d {SCRATCH_OUT_VA:08x} 8",
                f"call {FN_ISO_PX_TO_MACRO:08x} 0 0 {u32(px):08x} {u32(py):08x} {SCRATCH_OUT_VA:08x} {SCRATCH_OUT_VA + 4:08x}",
            ],
        )

    # ------------------------------------------------------------------
    # Family 5: RoomCornerToIsoPx (0x006433C0) & SubtileToIsoOffset (0x00643470)
    # ------------------------------------------------------------------
    for tx, ty in [(0, 0), (1, 0), (0, 1), (-3, 4), (200, 150), (512, 512)]:
        add_case(
            {"family": "room_corner_to_iso", "tx": tx, "ty": ty},
            [
                f"s {SCRATCH_OUT_VA:08x} 8",
                f"d {SCRATCH_OUT_VA:08x} 8",
                f"call {FN_ROOM_CORNER_TO_ISO:08x} 0 0 {u32(tx):08x} {u32(ty):08x} {SCRATCH_OUT_VA:08x} {SCRATCH_OUT_VA + 4:08x}",
            ],
        )
    for sx, sy in [(0, 0), (1, 0), (0, 1), (-3, 4), (500, 300), (1024, 2048)]:
        add_case(
            {"family": "subtile_to_iso_off", "sx": sx, "sy": sy},
            [
                f"s {SCRATCH_OUT_VA:08x} 8",
                f"d {SCRATCH_OUT_VA:08x} 8",
                f"call {FN_SUBTILE_TO_ISO_OFF:08x} 0 0 {u32(sx):08x} {u32(sy):08x} {SCRATCH_OUT_VA:08x} {SCRATCH_OUT_VA + 4:08x}",
            ],
        )

    # ------------------------------------------------------------------
    # Family 6: IsoPxToSubtile (0x00643510)
    # ------------------------------------------------------------------
    pairs_6 = [(0, 0), (16, 8), (-16, 8), (32, 16), (-1, -1), (31, 0), (-32, -16), (4096, 2048)]
    for _ in range(16):
        pairs_6.append((rng.randint(-20000, 20000), rng.randint(-20000, 20000)))
    for px, py in pairs_6:
        add_case(
            {"family": "iso_px_to_subtile", "px": px, "py": py},
            [
                f"w {SCRATCH_OUT_VA:08x} {hex_dwords(px, py)}",
                f"d {SCRATCH_OUT_VA:08x} 8",
                f"call {FN_ISO_PX_TO_SUBTILE:08x} 0 0 {SCRATCH_OUT_VA:08x} {SCRATCH_OUT_VA + 4:08x}",
            ],
        )

    # ------------------------------------------------------------------
    # Family 7: ScreenToWorldPick (0x0045AFF0) — __fastcall(int *sx, int *sy)
    # Covers 640x480 & 800x600, panel shifts {0, -W/4, +W/4}, ortho & perspective
    # ------------------------------------------------------------------
    pick_configs = [
        (640, 0, 0, 1, 1000, 2000),
        (640, -160, 0, 1, 1000, 2000),
        (640, 160, 0, 1, 1000, 2000),
        (800, 0, 0, 1, 5000, 3000),
        (800, -200, 1, 1, 5000, 3000),
        (800, 200, 1, 1, -1200, 400),
        (640, 0, 1, 1, 2000, 2000),
        (800, 0, 1, 0, 2000, 2000),  # NoPer level disables perspective!
    ]
    for w, pshift, pu, pl, cx, cy in pick_configs:
        for sx, sy in [(0, 0), (w // 2, 240), (w - 1, 479), (120, 40), (520, 399), (-20, -40)]:
            add_case(
                {
                    "family": "screen_to_world_pick",
                    "sx": sx, "sy": sy, "cam_x": cx, "cam_y": cy,
                    "panel_shift_x": pshift, "screen_w": w,
                    "persp_user": pu, "persp_level": pl,
                },
                [
                    f"w {G_SCREEN_WIDTH_VA:08x} {hex_dwords(w)}",
                    f"w {G_PERSP_USER_VA:08x} {hex_dwords(pu)}",
                    f"w {G_PERSP_LEVEL_VA:08x} {hex_dwords(pl)}",
                    f"w {G_CAM_Y_VA:08x} {hex_dwords(cy)}",
                    f"w {G_CAM_X_VA:08x} {hex_dwords(cx)}",
                    f"w {G_PANEL_SHIFT_X_VA:08x} {hex_dwords(pshift)}",
                    f"w {SCRATCH_OUT_VA:08x} {hex_dwords(sx, sy)}",
                    f"d {SCRATCH_OUT_VA:08x} 8",
                    f"call {FN_SCREEN_TO_WORLD_PICK:08x} {SCRATCH_OUT_VA:08x} {SCRATCH_OUT_VA + 4:08x}",
                ],
            )

    # ------------------------------------------------------------------
    # Family 8: D3dPerspInit (0x006B97D0) + D3dPerspProject (0x006B9860)
    # First case initializes 0x00981748 (persists in emulator memory!)
    # ------------------------------------------------------------------
    add_case(
        {"family": "d3d_persp_init"},
        [
            f"s {G_D3D_PERSP_LUT_VA:08x} 32768",
            f"d {G_D3D_PERSP_LUT_VA:08x} 16",
            f"d {G_D3D_PERSP_LUT_VA + 0x4000:08x} 16",
            f"d {G_D3D_PERSP_LUT_VA + 0x7FF0:08x} 16",
            f"call {FN_D3D_PERSP_INIT:08x} 0 0",
        ],
    )
    persp_cases = [
        (5000 << 16, 5000 << 16, 0, 5000 << 16, 5000 << 16, 800, 600),
        (5005 << 16, 5000 << 16, 0, 5000 << 16, 5000 << 16, 800, 600),
        (5000 << 16, 5005 << 16, 0, 5000 << 16, 5000 << 16, 800, 600),
        (5005 << 16, 5005 << 16, 80, 5000 << 16, 5000 << 16, 800, 600),
        (4990 << 16, 5010 << 16, 240, 5000 << 16, 5000 << 16, 640, 480),
        (5020 << 16, 4985 << 16, -64, 5000 << 16, 5000 << 16, 640, 480),
        ((5003 << 16) + 0x8000, (4998 << 16) + 0xC000, 128, (5000 << 16) + 0x4000, (5000 << 16) + 0x2000, 800, 600),
    ]
    for _ in range(18):
        ox = rng.randint(1000, 9000) << 16
        oy = rng.randint(1000, 9000) << 16
        wx = ox + rng.randint(-30 << 16, 30 << 16)
        wy = oy + rng.randint(-30 << 16, 30 << 16)
        z = rng.choice([0, 32, 80, 160, 240, -32])
        sw, sh = rng.choice([(640, 480), (800, 600)])
        persp_cases.append((wx, wy, z, ox, oy, sw, sh))
    for wx, wy, z, ox, oy, sw, sh in persp_cases:
        add_case(
            {
                "family": "d3d_persp_project",
                "wx_fp": wx, "wy_fp": wy, "z_px": z,
                "origin_x_fp": ox, "origin_y_fp": oy,
                "screen_w": sw, "screen_h": sh,
            },
            [
                f"s {G_D3D_PERSP_LUT_VA:08x} 32768",
                f"w {G_D3D_PERSP_ORIGIN_X_VA:08x} {hex_dwords(ox, oy)}",
                f"w {G_DRV_SCREEN_W_VA:08x} {hex_dwords(sw, sh)}",
                f"s {SCRATCH_OUT_VA:08x} 8",
                f"d {SCRATCH_OUT_VA:08x} 8",
                f"call {FN_D3D_PERSP_PROJECT:08x} {u32(wx):08x} {u32(wy):08x} {u32(z):08x} {SCRATCH_OUT_VA:08x} {SCRATCH_OUT_VA + 4:08x}",
            ],
        )

    # ------------------------------------------------------------------
    # Family 9: RoomUnitsSortByIsoY (0x0064C0C0) — stdcall(Room *room)
    # Tests dynamic (type 0,1,3: path+0x0C) and static (type 2,4,5: path+0x08)
    # units, ties (stability!), reversed, already-sorted, single, empty, random.
    # ------------------------------------------------------------------
    sort_scenarios = [
        [],
        [(0, 100)],
        [(0, 200), (1, 100)],
        [(0, 100), (1, 100), (2, 100)],              # all tied -> preserve 0,1,2
        [(0, 300), (1, 100), (2, 100), (3, 50)],     # tie + swap -> 3,1,2,0
        [(2, 500), (0, 100), (4, 100), (1, 250), (3, -50), (5, 250)],  # mix of static/dynamic
        [(0, 50), (1, 40), (2, 30), (3, 20), (4, 10), (0, 0)],          # strictly descending
    ]
    for _ in range(18):
        k = rng.randint(2, 7)
        vals = [rng.choice([-100, 0, 50, 50, 120, 120, 240, 500, 999]) for _ in range(k)]
        sort_scenarios.append([(rng.choice([0, 1, 2, 3, 4, 5]), y) for y in vals])

    for scen in sort_scenarios:
        writes = [f"s {SCRATCH_ROOM_VA:08x} 256"]
        head_va = SCRATCH_UNITS_VA if scen else 0
        writes.append(f"w {SCRATCH_ROOM_VA + 0x74:08x} {hex_dwords(head_va)}")
        for i, (utype, iso_y) in enumerate(scen):
            u_va = SCRATCH_UNITS_VA + i * 0x100
            p_va = SCRATCH_PATHS_VA + i * 0x40
            nxt_va = (SCRATCH_UNITS_VA + (i + 1) * 0x100) if i + 1 < len(scen) else 0
            ubuf = bytearray(0xF0)
            struct.pack_into("<I", ubuf, 0x00, utype)
            struct.pack_into("<I", ubuf, 0x2C, p_va)
            struct.pack_into("<I", ubuf, 0xE8, nxt_va)
            pbuf = bytearray(0x18)
            if utype in (2, 4, 5):
                struct.pack_into("<i", pbuf, 0x08, iso_y)
            else:
                struct.pack_into("<i", pbuf, 0x0C, iso_y)
            writes.append(f"w {u_va:08x} {ubuf.hex()}")
            writes.append(f"w {p_va:08x} {pbuf.hex()}")
        # Dump room->unitList head and every unit's +0xE8 next pointer
        writes.append(f"d {SCRATCH_ROOM_VA + 0x74:08x} 4")
        for i in range(len(scen)):
            u_va = SCRATCH_UNITS_VA + i * 0x100
            writes.append(f"d {u_va + 0xE8:08x} 4")
        writes.append(f"call {FN_ROOM_UNITS_SORT:08x} 0 0 {SCRATCH_ROOM_VA:08x}")
        add_case(
            {"family": "room_units_sort", "units": [(i, y) for i, (_, y) in enumerate(scen)], "types": [t for t, _ in scen]},
            writes,
        )

    # ------------------------------------------------------------------
    # Family 10: WallCutawayTest (0x004DD060) — EAX = RoomTileEntry*, stdcall(room)
    # ------------------------------------------------------------------
    cutaway_cases = [
        (False, 0, 0, 0, 1, 10, 10),
        (True, 1, 20, 20, 1, 10, 10),   # same region -> 0
        (True, 2, 10, 10, 1, 10, 10),   # equal coords -> 0 (tests strict < vs <=!)
        (True, 2, 11, 10, 1, 10, 10),   # plrX < regX -> 1
        (True, 2, 10, 11, 1, 10, 10),   # plrY < regY -> 1
        (True, 2, 9, 9, 1, 10, 10),     # both > -> 0
        (True, 2, 9, 15, 1, 10, 10),    # plrY < regY -> 1
        (True, 2, 15, 9, 1, 10, 10),    # plrX < regX -> 1
    ]
    for _ in range(16):
        cutaway_cases.append((
            True,
            rng.randint(1, 3),
            rng.randint(0, 40),
            rng.randint(0, 40),
            rng.randint(1, 3),
            rng.randint(0, 40),
            rng.randint(0, 40),
        ))
    for has_reg, rid, rx, ry, prid, ptx, pty in cutaway_cases:
        reg_va = SCRATCH_TILE_VA + 0x40 if has_reg else 0
        tile_buf = bytearray(0x30)
        struct.pack_into("<I", tile_buf, 0x10, reg_va)
        reg_buf = bytearray(0x30)
        struct.pack_into("<ii", reg_buf, 0x00, rx, ry)
        struct.pack_into("<i", reg_buf, 0x28, rid)
        add_case(
            {
                "family": "wall_cutaway",
                "has_region": has_reg, "region_id": rid, "region_x": rx, "region_y": ry,
                "plr_region_id": prid, "plr_tile_x": ptx, "plr_tile_y": pty,
            },
            [
                f"w {G_PLAYER_TILE_X_VA:08x} {hex_dwords(ptx, prid, pty)}",
                f"w {SCRATCH_TILE_VA:08x} {tile_buf.hex()}",
                f"w {SCRATCH_TILE_VA + 0x40:08x} {reg_buf.hex()}",
                f"r eax {SCRATCH_TILE_VA:08x}",
                f"call {FN_WALL_CUTAWAY_TEST:08x} 0 0 0",
            ],
        )

    # ------------------------------------------------------------------
    # Family 11: FloorTileMaterial (0x004CAD60) — EAX = RoomTileEntry*
    # Exhaustive single bits + priority overlaps + NULL tile + stock snow.dt1 (0x0400)
    # ------------------------------------------------------------------
    mat_cases = [(False, 0)]
    for b in range(16):
        mat_cases.append((True, 1 << b))
    # Priority conflict combinations + stock snow/lava/water combos
    for mask in [0x0000, 0x0001, 0x0005, 0x0021, 0x0081, 0x0011, 0x0028, 0x0018, 0x0050, 0x00C0, 0x0480, 0x0440, 0x0401, 0x0405, 0x0100, 0xFFFF]:
        mat_cases.append((True, mask))
    for has_tile, f16 in mat_cases:
        dt1_va = SCRATCH_TILE_VA + 0x40 if has_tile else 0
        entry_buf = bytearray(0x30)
        struct.pack_into("<I", entry_buf, 0x18, dt1_va)
        dt1_buf = bytearray(0x20)
        struct.pack_into("<H", dt1_buf, 0x06, f16)
        add_case(
            {"family": "floor_tile_material", "has_tile": has_tile, "flags16": f16},
            [
                f"w {SCRATCH_TILE_VA:08x} {entry_buf.hex()}",
                f"w {SCRATCH_TILE_VA + 0x40:08x} {dt1_buf.hex()}",
                f"r eax {SCRATCH_TILE_VA:08x}",
                f"call {FN_FLOOR_TILE_MATERIAL:08x} 0 0",
            ],
        )

    # ------------------------------------------------------------------
    # Family 12: LightOctDist (0x00474080) — __fastcall(int dx, int dy)
    # ------------------------------------------------------------------
    dist_pairs = [(0, 0), (8, 0), (0, 8), (8, 8), (-8, 8), (16, -24), (-40, -40), (144, 0), (144, 144), (1, 1), (7, 13)]
    for _ in range(29):
        dist_pairs.append((rng.randint(-200, 200), rng.randint(-200, 200)))
    for dx, dy in dist_pairs:
        add_case(
            {"family": "light_oct_dist", "dx": dx, "dy": dy},
            [f"call {FN_LIGHT_OCT_DIST:08x} {u32(dx):08x} {u32(dy):08x}"],
        )

    # ------------------------------------------------------------------
    # Family 13: LightGridAccum (0x004747C0) — EAX=x8, ECX=y8, stdcall(addI, R, G, B)
    # ------------------------------------------------------------------
    accum_cases = [
        (0, 0, 0, 0, 128, 255, 128, 64),
        (30, 255, 255, 255, 200, 255, 64, 48),
        (200, 255, 0, 0, 200, 0, 0, 255),      # intensity clamps to 255!
        (255, 255, 255, 255, 100, 0, 0, 0),
        (1, 10, 20, 30, 1, 200, 150, 100),
    ]
    for _ in range(25):
        accum_cases.append((
            rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255),
            rng.randint(1, 255), rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255),
        ))
    for oi, or_, og, ob, addi, sr, sg, sb in accum_cases:
        cell_va = G_LIGHT_GRID_VA + (5 * 48 + 7) * 8
        add_case(
            {
                "family": "light_grid_accum",
                "old": [oi, or_, og, ob], "add": [addi, sr, sg, sb],
            },
            [
                f"w {G_LIGHT_MIN_X_VA:08x} {hex_dwords(100, 200, 148, 248)}",
                f"w {cell_va:08x} {bytes([0, 0, 0, 0, oi, or_, og, ob]).hex()}",
                f"d {cell_va + 4:08x} 4",
                f"r eax {u32((100 + 7) * 8):08x}",
                f"call {FN_LIGHT_GRID_ACCUM:08x} {u32((200 + 5) * 8):08x} 0 {u32(addi):08x} {u32(sr):08x} {u32(sg):08x} {u32(sb):08x}",
            ],
        )

    # ------------------------------------------------------------------
    # Family 14: LightApplyCircle (0x004748D0) — ESI = LightNode*, stdcall(quality)
    # Tests single light, overlapping colored lights, boundary clip, quality=0 caps
    # ------------------------------------------------------------------
    circle_scenarios = [
        # (name, min_x, min_y, ambient_rgba, lights=[(utype, uid, lx, ly, rad, I, R, G, B, qual)])
        ("single_white_r5", 100, 200, (30, 255, 255, 255), [
            (0, 1, 124 * 8 + 4, 224 * 8 + 4, 5 * 8, 255, 255, 255, 255, 1),
        ]),
        ("overlap_red_blue", 100, 200, (20, 255, 255, 255), [
            (2, 10, 120 * 8 + 4, 220 * 8 + 4, 6 * 8, 255, 255, 40, 20, 1),
            (3, 11, 123 * 8 + 4, 222 * 8 + 4, 6 * 8, 220, 30, 80, 255, 1),
        ]),
        ("edge_clip_r7", 100, 200, (0, 0, 0, 0), [
            (0, 1, 101 * 8 + 4, 246 * 8 + 4, 7 * 8, 255, 200, 180, 100, 1),
        ]),
        ("q0_monster_cap_r1", 100, 200, (10, 255, 255, 255), [
            (1, 50, 124 * 8 + 4, 224 * 8 + 4, 7 * 8, 255, 255, 128, 64, 0),
        ]),
        ("q0_missile_skip", 100, 200, (10, 255, 255, 255), [
            (3, 60, 124 * 8 + 4, 224 * 8 + 4, 8 * 8, 255, 255, 0, 0, 0),
        ]),
        ("q0_remote_plr_cap_r2", 100, 200, (10, 255, 255, 255), [
            (0, 99, 124 * 8 + 4, 224 * 8 + 4, 13 * 8, 255, 255, 255, 255, 0),
        ]),
        ("q0_local_plr_uncapped", 100, 200, (10, 255, 255, 255), [
            (0, 1, 124 * 8 + 4, 224 * 8 + 4, 5 * 8, 255, 255, 255, 255, 0),
        ]),
    ]
    for sname, mx, my, amb, lights in circle_scenarios:
        base_grid = [amb] * (48 * 48)
        # Fake local player Unit with id=1 at +0x0C
        plr_buf = bytearray(0x20)
        struct.pack_into("<I", plr_buf, 0x0C, 1)
        cur_grid = list(base_grid)
        for li_idx, (utype, uid, lx, ly, rad, inten, cr, cg, cb, qual) in enumerate(lights):
            lnode = bytearray(0x34)
            struct.pack_into("<ii", lnode, 0x00, utype, uid)
            struct.pack_into("<iiii", lnode, 0x10, lx, ly, rad, rad)
            struct.pack_into("<BBBB", lnode, 0x24, inten, cr, cg, cb)
            block = [
                f"w {G_LIGHT_MIN_X_VA:08x} {hex_dwords(mx, my, mx + 48, my + 48)}",
                f"w {SCRATCH_PLR_VA:08x} {plr_buf.hex()}",
                f"w {SCRATCH_LIGHT_VA:08x} {lnode.hex()}",
                f"s {G_LIGHT_GRID_VA:08x} 18432",
            ]
            if li_idx == 0:
                block.append(f"w {G_LIGHT_GRID_VA:08x} {make_grid_bytes(base_grid).hex()}")
            if li_idx == len(lights) - 1:
                block.append(f"d {G_LIGHT_GRID_VA:08x} 18432")
            block.append(f"r esi {SCRATCH_LIGHT_VA:08x}")
            block.append(f"call {FN_LIGHT_APPLY_CIRCLE:08x} 0 0 {u32(qual):08x}")
            cur_grid = model_light_apply_circle(
                cur_grid, mx, my, utype, uid, 1, lx, ly, rad, inten, cr, cg, cb, qual
            )
            add_case(
                {
                    "family": "light_apply_circle",
                    "scenario": sname,
                    "light_idx": li_idx,
                    "is_final": li_idx == len(lights) - 1,
                    "min_x": mx, "min_y": my, "ambient": list(amb),
                    "lights": [list(t) for t in lights[: li_idx + 1]],
                },
                block,
            )

    # ------------------------------------------------------------------
    # Family 15: LightGridSample (0x00475AA0) — __fastcall(x8, y8), stdcall(&I,&R,&G,&B)
    # ------------------------------------------------------------------
    sample_grid = [((i * 7) & 0xFF, (i * 13) & 0xFF, (i * 29) & 0xFF, (i * 43) & 0xFF) for i in range(48 * 48)]
    sample_grid_hex = make_grid_bytes(sample_grid).hex()
    sample_pts = [
        (100 * 8, 200 * 8),          # (0, 0)
        (147 * 8, 247 * 8),          # (47, 47)
        (95 * 8, 195 * 8),           # clamp low -> (0, 0)
        (160 * 8, 260 * 8),          # clamp high -> (47, 47)
        (124 * 8 + 5, 220 * 8 + 7),  # interior subpixel
        (100 * 8 - 1, 248 * 8),      # negative arithmetic shift -> clamp (0, 47)
    ]
    for s_idx, (sx8, sy8) in enumerate(sample_pts):
        block = [
            f"w {G_LIGHT_MIN_X_VA:08x} {hex_dwords(100, 200, 148, 248)}",
            f"s {G_LIGHT_GRID_VA:08x} 18432",
            f"s {SCRATCH_OUT_VA:08x} 4",
            f"d {SCRATCH_OUT_VA:08x} 4",
        ]
        if s_idx == 0:
            block.append(f"w {G_LIGHT_GRID_VA:08x} {sample_grid_hex}")
        block.append(
            f"call {FN_LIGHT_GRID_SAMPLE:08x} {u32(sx8):08x} {u32(sy8):08x} "
            f"{SCRATCH_OUT_VA:08x} {SCRATCH_OUT_VA + 1:08x} {SCRATCH_OUT_VA + 2:08x} {SCRATCH_OUT_VA + 3:08x}"
        )
        add_case(
            {"family": "light_grid_sample", "sx8": sx8, "sy8": sy8, "min_x": 100, "min_y": 200},
            block,
        )

    (out_dir / "cases.txt").write_text("\n".join(cases_lines) + "\n")
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"Generated {len(meta)} cases into {out_dir}")


# ---------------------------------------------------------------------------
# EmuBoundary.java output parser & checker
# ---------------------------------------------------------------------------

def parse_emu_out(path: Path) -> tuple[list[dict], list[str], list[str]]:
    cases: list[dict] = []
    cur: dict | None = None
    reads: list[str] = []
    writes: list[str] = []
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("C "):
            parts = line.split()
            cidx = int(parts[1])
            fn = int(parts[2], 16)
            kv = {}
            status = "RET"
            for tok in parts[3:]:
                if tok in ("STOP", "OBS"):
                    status = tok
                elif "=" in tok:
                    k, v = tok.split("=", 1)
                    kv[k] = v
            cur = {"idx": cidx, "fn": fn, "status": status, "kv": kv, "dumps": [], "raw": line}
            cases.append(cur)
        elif line.startswith("D ") and cur is not None:
            parts = line.split()
            cur["dumps"].append((int(parts[1], 16), bytes.fromhex(parts[2])))
        elif line.startswith("R "):
            reads.append(line)
        elif line.startswith("W "):
            writes.append(line)
    return cases, reads, writes


def check(out_dir: Path) -> int:
    meta = json.loads((out_dir / "meta.json").read_text())
    cases, reads, writes = parse_emu_out(out_dir / "emu.out")
    assert len(cases) == len(meta), f"case count mismatch: emu={len(cases)} meta={len(meta)}"

    # Allowed static-image outside reads (empty expected!)
    untraced_reads = list(reads)
    untraced_writes = list(writes)

    fam_counts: dict[str, int] = {}
    fam_mismatches: dict[str, int] = {}
    total_mismatches = 0

    # For negative controls: store observed outputs per case
    observed: list[dict] = []

    sample_grid = [((i * 7) & 0xFF, (i * 13) & 0xFF, (i * 29) & 0xFF, (i * 43) & 0xFF) for i in range(48 * 48)]

    for m, c in zip(meta, cases):
        fam = m["family"]
        fam_counts[fam] = fam_counts.get(fam, 0) + 1
        fam_mismatches.setdefault(fam, 0)
        if c["status"] != "RET":
            print(f"FAIL case {m['idx']} ({fam}): status={c['status']} raw={c['raw']}")
            fam_mismatches[fam] += 1
            total_mismatches += 1
            observed.append({})
            continue

        eax = int(c["kv"]["eax"], 16)
        ok = True
        obs_rec: dict = {"eax": eax}

        if fam == "subtile_to_iso_px":
            got = struct.unpack("<ii", c["dumps"][0][1])
            exp = model_subtile_to_iso_px(m["sx"], m["sy"])
            ok = got == exp
            obs_rec["xy"] = got
        elif fam == "subtile_to_iso":
            got = struct.unpack("<ii", c["dumps"][0][1])
            exp = model_subtile_to_iso(m["u"], m["v"])
            ok = got == exp
            obs_rec["xy"] = got
        elif fam == "macro_to_iso_px":
            got = struct.unpack("<ii", c["dumps"][0][1])
            exp = model_macro_to_iso_px(m["tx"], m["ty"])
            ok = got == exp
            obs_rec["xy"] = got
        elif fam == "iso_px_to_macro":
            got = struct.unpack("<ii", c["dumps"][0][1])
            exp = model_iso_px_to_macro(m["px"], m["py"])
            ok = got == exp
            obs_rec["xy"] = got
        elif fam == "room_corner_to_iso":
            got = struct.unpack("<ii", c["dumps"][0][1])
            exp = model_room_corner_to_iso(m["tx"], m["ty"])
            ok = got == exp
            obs_rec["xy"] = got
        elif fam == "subtile_to_iso_off":
            got = struct.unpack("<ii", c["dumps"][0][1])
            exp = model_subtile_to_iso_offset(m["sx"], m["sy"])
            ok = got == exp
            obs_rec["xy"] = got
        elif fam == "iso_px_to_subtile":
            got = struct.unpack("<ii", c["dumps"][0][1])
            exp = model_iso_px_to_subtile(m["px"], m["py"])
            ok = got == exp
            obs_rec["xy"] = got
        elif fam == "screen_to_world_pick":
            got = struct.unpack("<ii", c["dumps"][0][1])
            exp = model_screen_to_world_pick(
                m["sx"], m["sy"], m["cam_x"], m["cam_y"], m["panel_shift_x"],
                m["screen_w"], m["persp_user"], m["persp_level"],
            )
            ok = got == exp
            obs_rec["xy"] = got
        elif fam == "d3d_persp_init":
            g0 = struct.unpack("<4i", c["dumps"][0][1])
            g1 = struct.unpack("<4i", c["dumps"][1][1])
            g2 = struct.unpack("<4i", c["dumps"][2][1])
            ok = (list(g0) == D3D_PERSP_LUT[:4] and list(g1) == D3D_PERSP_LUT[4096:4100] and list(g2) == D3D_PERSP_LUT[-4:])
        elif fam == "d3d_persp_project":
            got = struct.unpack("<ii", c["dumps"][0][1])
            exp = model_d3d_persp_project(
                m["wx_fp"], m["wy_fp"], m["z_px"],
                m["origin_x_fp"], m["origin_y_fp"], m["screen_w"], m["screen_h"],
            )
            ok = got == exp
            obs_rec["xy"] = got
        elif fam == "room_units_sort":
            head = struct.unpack("<I", c["dumps"][0][1])[0]
            nexts = [struct.unpack("<I", d[1])[0] for d in c["dumps"][1:]]
            got_order = []
            cur_va = head
            seen = set()
            while cur_va != 0:
                idx = (cur_va - SCRATCH_UNITS_VA) // 0x100
                assert idx not in seen
                seen.add(idx)
                got_order.append(idx)
                cur_va = nexts[idx]
            exp_order = model_room_units_sort([tuple(x) for x in m["units"]])
            ok = got_order == exp_order
            obs_rec["order"] = got_order
        elif fam == "wall_cutaway":
            got = eax & 0xFF
            exp = model_wall_cutaway(
                m["has_region"], m["region_id"], m["region_x"], m["region_y"],
                m["plr_region_id"], m["plr_tile_x"], m["plr_tile_y"],
            )
            ok = got == exp
            obs_rec["val"] = got
        elif fam == "floor_tile_material":
            got = eax
            exp = model_floor_tile_material(m["has_tile"], m["flags16"])
            ok = got == exp
            obs_rec["val"] = got
        elif fam == "light_oct_dist":
            got = eax
            exp = model_light_oct_dist(m["dx"], m["dy"])
            ok = got == exp
            obs_rec["val"] = got
        elif fam == "light_grid_accum":
            got = tuple(c["dumps"][0][1])
            exp = model_light_accum_cell(*m["old"], *m["add"])
            ok = got == exp
            obs_rec["rgba"] = got
        elif fam == "light_apply_circle":
            if m["is_final"]:
                raw_grid = c["dumps"][0][1]
                got_grid = [
                    (raw_grid[i * 8 + 4], raw_grid[i * 8 + 5], raw_grid[i * 8 + 6], raw_grid[i * 8 + 7])
                    for i in range(48 * 48)
                ]
                exp_grid = [tuple(m["ambient"])] * (48 * 48)
                for l in m["lights"]:
                    exp_grid = model_light_apply_circle(
                        exp_grid, m["min_x"], m["min_y"], l[0], l[1], 1,
                        l[2], l[3], l[4], l[5], l[6], l[7], l[8], l[9],
                    )
                ok = got_grid == exp_grid
                obs_rec["grid"] = got_grid
        elif fam == "light_grid_sample":
            got = tuple(c["dumps"][0][1])
            exp = model_light_grid_sample(sample_grid, m["min_x"], m["min_y"], m["sx8"], m["sy8"])
            ok = got == exp
            obs_rec["rgba"] = got
        else:
            raise ValueError(fam)

        if not ok:
            print(f"MISMATCH case {m['idx']} ({fam}): meta={m} obs={obs_rec}")
            fam_mismatches[fam] += 1
            total_mismatches += 1
        observed.append(obs_rec)

    # ------------------------------------------------------------------
    # Single-rule negative mutation controls
    # ------------------------------------------------------------------
    controls = {
        "iso_macro_floor_div": 0,
        "pick_skip_persp": 0,
        "d3d_wrong_cos": 0,
        "sort_multi_pass": 0,
        "sort_unstable_tie": 0,
        "cutaway_le_instead_lt": 0,
        "material_drop_snow_400": 0,
        "light_manhattan_dist": 0,
        "light_unweighted_rgb": 0,
        "light_no_clamp_i": 0,
        "light_no_q0_cap": 0,
    }
    for m, obs in zip(meta, observed):
        fam = m["family"]
        if fam == "iso_px_to_macro":
            if model_iso_px_to_macro(m["px"], m["py"], floor_div=True) != obs["xy"]:
                controls["iso_macro_floor_div"] += 1
        elif fam == "screen_to_world_pick":
            if model_screen_to_world_pick(
                m["sx"], m["sy"], m["cam_x"], m["cam_y"], m["panel_shift_x"],
                m["screen_w"], m["persp_user"], m["persp_level"], skip_persp=True,
            ) != obs["xy"]:
                controls["pick_skip_persp"] += 1
        elif fam == "d3d_persp_project":
            if model_d3d_persp_project(
                m["wx_fp"], m["wy_fp"], m["z_px"],
                m["origin_x_fp"], m["origin_y_fp"], m["screen_w"], m["screen_h"], wrong_cos=True,
            ) != obs["xy"]:
                controls["d3d_wrong_cos"] += 1
        elif fam == "room_units_sort":
            if model_room_units_sort([tuple(x) for x in m["units"]], multi_pass=True) != obs["order"]:
                controls["sort_multi_pass"] += 1
            if model_room_units_sort([tuple(x) for x in m["units"]], unstable_tie=True) != obs["order"]:
                controls["sort_unstable_tie"] += 1
        elif fam == "wall_cutaway":
            if model_wall_cutaway(
                m["has_region"], m["region_id"], m["region_x"], m["region_y"],
                m["plr_region_id"], m["plr_tile_x"], m["plr_tile_y"], use_le=True,
            ) != obs["val"]:
                controls["cutaway_le_instead_lt"] += 1
        elif fam == "floor_tile_material":
            if model_floor_tile_material(m["has_tile"], m["flags16"], drop_snow_400=True) != obs["val"]:
                controls["material_drop_snow_400"] += 1
        elif fam == "light_oct_dist":
            if model_light_oct_dist(m["dx"], m["dy"], manhattan=True) != obs["val"]:
                controls["light_manhattan_dist"] += 1
        elif fam == "light_grid_accum":
            if model_light_accum_cell(*m["old"], *m["add"], unweighted_rgb=True) != obs["rgba"]:
                controls["light_unweighted_rgb"] += 1
            if model_light_accum_cell(*m["old"], *m["add"], no_clamp_i=True) != obs["rgba"]:
                controls["light_no_clamp_i"] += 1
        elif fam == "light_apply_circle" and m["is_final"]:
            exp_mut = [tuple(m["ambient"])] * (48 * 48)
            for l in m["lights"]:
                exp_mut = model_light_apply_circle(
                    exp_mut, m["min_x"], m["min_y"], l[0], l[1], 1,
                    l[2], l[3], l[4], l[5], l[6], l[7], l[8], l[9], no_q0_cap=True,
                )
            if exp_mut != obs["grid"]:
                controls["light_no_q0_cap"] += 1

    report_lines = [
        f"total_cases={len(meta)} checked={len(cases)} mismatches={total_mismatches}",
        f"untraced_reads={len(untraced_reads)} untraced_writes={len(untraced_writes)}",
    ]
    for fam in sorted(fam_counts):
        report_lines.append(f"  family={fam:22s} cases={fam_counts[fam]:3d} mismatches={fam_mismatches[fam]}")
    report_lines.append("negative_controls:")
    controls_ok = True
    for k, v in controls.items():
        status = "PASS" if v > 0 else "FAIL"
        if v == 0:
            controls_ok = False
        report_lines.append(f"  mutation={k:24s} mismatches={v:3d} ({status})")
    if untraced_reads:
        report_lines.append("UNTRACED READS:")
        report_lines.extend("  " + r for r in untraced_reads[:20])
    if untraced_writes:
        report_lines.append("UNTRACED WRITES:")
        report_lines.extend("  " + w for w in untraced_writes[:20])

    report = "\n".join(report_lines) + "\n"
    (out_dir / "check.txt").write_text(report)
    print(report, end="")
    if total_mismatches != 0 or untraced_reads or untraced_writes or not controls_ok:
        return 1
    return 0


# ---------------------------------------------------------------------------
# Live client gdb log checker (Plan 0079 Phase 3)
# ---------------------------------------------------------------------------

PASS_ORDER = [
    "lower_walls",
    "floors",
    "weather_ground",
    "flat_shadows",
    "walls_units",
    "roofs",
    "weather_tick",
    "fade_overlay",
]
PASS_RANK = {name: i for i, name in enumerate(PASS_ORDER)}
G_GDI_VTABLE_VA = 0x0074C4A8


def load_levels_ambient(levels_txt: Path) -> dict[int, tuple[int, int, int, int]]:
    out: dict[int, tuple[int, int, int, int]] = {}
    if not levels_txt.exists():
        return out
    with levels_txt.open(encoding="latin-1") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            lid_s = row.get("Id", "").strip()
            if not lid_s or not lid_s.lstrip("-").isdigit():
                continue
            lid = int(lid_s)
            out[lid] = (
                int(row.get("Intensity") or 0),
                int(row.get("Red") or 0),
                int(row.get("Green") or 0),
                int(row.get("Blue") or 0),
            )
    return out


def unpack_grid4(z_str: str) -> list[tuple[int, int, int, int]]:
    raw = zlib.decompress(base64.b64decode(z_str))
    assert len(raw) == 48 * 48 * 4
    return [(raw[i], raw[i + 1], raw[i + 2], raw[i + 3]) for i in range(0, len(raw), 4)]


def unpack_grid8(z_str: str) -> list[tuple[int, int, int, int]]:
    raw = zlib.decompress(base64.b64decode(z_str))
    assert len(raw) == 48 * 48 * 8
    return [(raw[i + 4], raw[i + 5], raw[i + 6], raw[i + 7]) for i in range(0, len(raw), 8)]


def expected_panel_layout(pm: int, sw: int, sh: int, *, zero_shift: bool = False) -> tuple[int, list[int], list[int]]:
    vw, vh = sw, sh - 40
    q = 0 if zero_shift else (sw // 4)
    if pm == 0 or pm == 3:
        psx = 0
        vrect = [0, 0, vw, vh]
    elif pm == 1:
        psx = -q
        vrect = [-q, 0, vw - q, vh]
    elif pm == 2:
        psx = q
        vrect = [q, 0, vw + q, vh]
    else:
        raise ValueError(f"unexpected panel_mode={pm}")
    crect = [-80, -80, sw + 80, sh - 47]
    return psx, vrect, crect


def expected_passes(pmask: int) -> list[str]:
    out = []
    if pmask & 1:
        out.append("lower_walls")
    out.append("floors")
    out.append("weather_ground")
    if pmask & 8:
        out.append("flat_shadows")
    out.append("walls_units")
    if pmask & 2:
        out.append("roofs")
    out.append("weather_tick")
    out.append("fade_overlay")
    return out


def check_live(log_paths: list[Path], levels_txt: Path, out_path: Path | None) -> int:
    levels_amb = load_levels_ambient(levels_txt)

    counts: dict[str, int] = {}
    mismatches: dict[str, int] = {}
    details: list[str] = []

    def rec(fam: str, ok: bool, msg: str = "") -> None:
        counts[fam] = counts.get(fam, 0) + 1
        mismatches.setdefault(fam, 0)
        if not ok:
            mismatches[fam] += 1
            if len(details) < 40:
                details.append(f"MISMATCH [{fam}] {msg}")

    # Track summary coverage metrics
    seen_res: set[tuple[int, int]] = set()
    seen_lids: set[int] = set()
    seen_pms: set[int] = set()
    seen_pop_modes: set[int] = set()
    roof_fade_out = 0
    roof_fade_in = 0
    wall_cut_0 = 0
    wall_cut_1 = 0
    wall_snap_cut_on = 0
    wall_snap_cut_off = 0
    wall_snap_pop = 0
    sort_unsorted = 0
    sort_ties = 0
    mat_snow_400 = 0
    amb_clock_checked = 0
    amb_level_checked = 0
    lcircle_cells_checked = 0
    lcircle_q0_monsters = 0
    lcircle_q0_players = 0
    lsample_paired = 0
    lsample_unpaired = 0
    logerr_count = 0

    # Single-rule live negative mutation controls (each flips one exercised live rule)
    neg: dict[str, int] = {
        "live_cam_no_y16": 0,
        "live_panel_zero_shift": 0,
        "live_pick_no_cam": 0,
        "live_grid_no_wall_ty_sub1": 0,
        "live_sort_multi_pass": 0,
        "live_sort_unstable_tie": 0,
        "live_cutaway_le_or_same_reg": 0,
        "live_roof_no_0x400": 0,
        "live_material_drop_snow_400": 0,
        "live_lstat_ignore_stat89": 0,
        "live_amb_ignore_clock": 0,
        "live_light_unweighted_rgb": 0,
        "live_light_manhattan_dist": 0,
    }

    PROJ_DISPATCH = {
        "subtile_to_iso_px": model_subtile_to_iso_px,
        "subtile_to_iso": model_subtile_to_iso,
        "macro_to_iso_px": model_macro_to_iso_px,
        "iso_px_to_macro": model_iso_px_to_macro,
        "room_corner_to_iso": model_room_corner_to_iso,
        "subtile_to_iso_off": model_subtile_to_iso_offset,
        "iso_px_to_subtile": model_iso_px_to_subtile,
    }

    for lp in log_paths:
        frame_light_grid: tuple[int, int, list[tuple[int, int, int, int]]] | None = None
        for raw_line in lp.read_text(errors="replace").splitlines():
            if not raw_line or raw_line.startswith("#"):
                continue
            sp = raw_line.split(" ", 1)
            tag = sp[0]
            if tag == "LOGERR":
                logerr_count += 1
                continue
            if len(sp) < 2:
                continue
            if tag not in (
                "RSTATE", "PANEL", "PM3", "PICK", "PROJ", "FRAME", "SORT",
                "POPSET", "ROOFSNAP", "WALLCUT", "WALLSNAP", "MAT",
                "LSTAT", "LIGHT", "LACCUM", "LCIRCLE", "LSAMPLE",
            ):
                continue
            d = json.loads(sp[1])

            if tag == "RSTATE":
                sw, sh = d["sw"], d["sh"]
                vw, vh = d["vw"], d["vh"]
                pm, psx = d["pm"], d["psx"]
                seen_res.add((sw, sh))
                seen_pms.add(pm)
                plr = d.get("plr") or {}
                if plr.get("lid") is not None:
                    seen_lids.add(plr["lid"])
                exp_psx, exp_vrect, exp_crect = expected_panel_layout(pm, sw, sh)
                ok_be = (d["rmode"] == 1 and d["bid"] == 1 and d["vtbl"] == G_GDI_VTABLE_VA and d["pu"] == 0 and d["pl"] == 0)
                ok_vp = (
                    (sw, sh) in ((640, 480), (800, 600))
                    and vw == sw and vh == sh - 40
                    and pm != 3
                    and psx == exp_psx
                    and d["vrect"] == exp_vrect
                    and d["crect"] == exp_crect
                )
                # Player 16.16 -> iso px & camera centering
                ix_exp, iy_exp = model_subtile_to_iso(u32(plr["x_fp"]) >> 11, u32(plr["y_fp"]) >> 11)
                ok_iso = (plr["iso_x"] == ix_exp and plr["iso_y"] == iy_exp)
                vcam_exp = [
                    plr["iso_x"] - (d["vrect"][2] - d["vrect"][0]) // 2,
                    plr["iso_y"] - (d["vrect"][3] - d["vrect"][1]) // 2,
                ]
                cx_exp = plr["iso_x"] - sw // 2
                cy_exp = plr["iso_y"] - sh // 2 + 16
                ok_cam = (d["vcam"] == vcam_exp and d["cx"] == cx_exp and d["cy"] == cy_exp)
                if d["cy"] != plr["iso_y"] - sh // 2:
                    neg["live_cam_no_y16"] += 1
                # Grid geometry
                goffy_exp = vw // 160 + 11
                gspany_exp = vh // 80 + 12
                gdim_exp = (vw // 160 + 11) + (vh // 80 + 11)
                ctx, cty = model_iso_px_to_macro(d["vcam"][0], d["vcam"][1])
                gorg_exp = [ctx - 3, cty - goffy_exp]
                ok_grid = (d["gdim"] == gdim_exp and d["goffy"] == goffy_exp and d["gspany"] == gspany_exp and d["gorg"] == gorg_exp)
                rec("rstate", ok_be and ok_vp and ok_iso and ok_cam and ok_grid, f"{lp.name} frame={d.get('frame')} be={ok_be} vp={ok_vp} iso={ok_iso} cam={ok_cam} grid={ok_grid} d={d}")

            elif tag == "PANEL":
                pm, sw, sh = d["pm"], d["sw"], d["sh"]
                seen_pms.add(pm)
                seen_res.add((sw, sh))
                exp_psx, exp_vrect, exp_crect = expected_panel_layout(pm, sw, sh)
                ok = (d["vw"] == sw and d["vh"] == sh - 40 and d["psx"] == exp_psx and d["vrect"] == exp_vrect and d["crect"] == exp_crect)
                rec("panel", ok, f"{lp.name} pm={pm} got={(d['psx'], d['vrect'], d['crect'])} exp={(exp_psx, exp_vrect, exp_crect)}")
                mut_psx, mut_vrect, _ = expected_panel_layout(pm, sw, sh, zero_shift=True)
                if d["psx"] != mut_psx or d["vrect"] != mut_vrect:
                    neg["live_panel_zero_shift"] += 1

            elif tag == "PM3":
                seen_pms.add(d["pm"])
                rec("pm3_skip", d["pm"] == 3 and d["eax"] == 3 and d["psx"] == 0, f"{lp.name} {d}")

            elif tag == "PICK":
                exp = list(model_screen_to_world_pick(
                    d["in"][0], d["in"][1], d["cx"], d["cy"], d["psx"], d["sw"], d["pu"], d["pl"],
                ))
                rec("pick", d["out"] == exp, f"{lp.name} in={d['in']} got={d['out']} exp={exp}")
                if list(model_iso_px_to_subtile(d["in"][0], d["in"][1])) != d["out"]:
                    neg["live_pick_no_cam"] += 1

            elif tag == "PROJ":
                fn = d["fn"]
                exp = list(PROJ_DISPATCH[fn](d["in"][0], d["in"][1]))
                rec(f"proj_{fn}", d["out"] == exp, f"{lp.name} {fn} in={d['in']} got={d['out']} exp={exp}")

            elif tag == "FRAME":
                exp_p = expected_passes(d["pmask"])
                rec("frame_passes", d["passes"] == exp_p, f"{lp.name} f={d['frame']} pmask={d['pmask']} got={d['passes']} exp={exp_p}")
                g = d.get("grid")
                if g:
                    gorg_x, gorg_y = g["gorg"]
                    for u in g.get("units", []):
                        lx, ly, tx, ty, ut, uid, ix, iy, wx8, wy8 = u
                        mtx, mty = model_iso_px_to_macro(ix, iy)
                        ok = (tx == mtx and ty == mty and lx == tx - gorg_x and ly == ty - gorg_y)
                        rec("grid_unit_bin", ok, f"{lp.name} unit={u} exp={(mtx, mty)}")
                    for bucket_name, items in (("wall", g.get("walls", [])), ("roof", g.get("roofs", [])), ("lower", g.get("lowers", []))):
                        for t in items:
                            lx, ly, tx, ty, sx, sy = t[:6]
                            mtx, mty = model_iso_px_to_macro(sx, sy)
                            ok = (tx == mtx and ty == mty - 1 and lx == tx - gorg_x and ly == ty - gorg_y)
                            rec("grid_tile_bin", ok, f"{lp.name} {bucket_name}={t[:7]} exp={(mtx, mty - 1)}")
                            if ty != mty:
                                neg["live_grid_no_wall_ty_sub1"] += 1
                blits = d.get("blits") or []
                if blits:
                    # 1) Pass monotonic order across all blits
                    ranks = [PASS_RANK[b[0]] for b in blits]
                    ok_mono = all(ranks[i] <= ranks[i + 1] for i in range(len(ranks) - 1))
                    rec("blit_pass_order", ok_mono, f"{lp.name} f={d['frame']} non-monotonic pass ranks")
                    # 2) Pass 5 walls_units diagonal scan: (ty, tx) monotonic & walls before units in each cell
                    wu = [b for b in blits if b[0] == "walls_units"]
                    ok_diag = True
                    ok_wbu = True
                    prev_cell = None
                    seen_unit_in_cell = False
                    for b in wu:
                        _, kind, tx, ty, _, _, alpha_or_uid = b
                        cell = (ty, tx)
                        if prev_cell is not None and cell < prev_cell:
                            ok_diag = False
                        if cell != prev_cell:
                            prev_cell = cell
                            seen_unit_in_cell = False
                        if kind == "unit":
                            seen_unit_in_cell = True
                        elif kind in ("wall_opq", "wall_alp"):
                            if seen_unit_in_cell:
                                ok_wbu = False
                            if kind == "wall_opq" and alpha_or_uid != 255:
                                ok_wbu = False
                            if kind == "wall_alp" and not (0 < alpha_or_uid < 255):
                                ok_wbu = False
                    if wu:
                        rec("blit_diag_order", ok_diag and ok_wbu, f"{lp.name} f={d['frame']} diag={ok_diag} wbu={ok_wbu} n={len(wu)}")
                frame_light_grid = None

            elif tag == "SORT":
                before = [(u[0], u[2]) for u in d["before"]]
                after_ids = [u[0] for u in d["after"]]
                exp_ids = model_room_units_sort(before)
                rec("room_units_sort", after_ids == exp_ids, f"{lp.name} before={before} got={after_ids} exp={exp_ids}")
                if any(before[i][1] > before[i + 1][1] for i in range(len(before) - 1)):
                    sort_unsorted += 1
                if any(before[i][1] == before[i + 1][1] for i in range(len(before) - 1)):
                    sort_ties += 1
                if model_room_units_sort(before, multi_pass=True) != after_ids:
                    neg["live_sort_multi_pass"] += 1
                if model_room_units_sort(before, unstable_tie=True) != after_ids:
                    neg["live_sort_unstable_tie"] += 1

            elif tag == "POPSET":
                seen_pop_modes.add(d["mode"])
                rec("popset", d["mode"] in (0, 1), f"{lp.name} {d}")

            elif tag == "ROOFSNAP":
                ok_2d = (d["rmode"] <= 3)
                exp_a = d["tgt_a"]
                exp_f = (d["old_f"] | 0x400) if exp_a == 0 else (d["old_f"] & ~0x400)
                exp_st = d["old_st"] & ~2
                ok = ok_2d and d["new_a"] == exp_a and d["new_f"] == exp_f and d["new_st"] == exp_st
                rec("roof_snap_2d", ok, f"{lp.name} {d}")
                if d["old_a"] == 255 and exp_a == 0:
                    roof_fade_out += 1
                    if (d["new_f"] & 0x400) != 0 and (d["old_f"] & 0x400) == 0:
                        neg["live_roof_no_0x400"] += 1
                elif d["old_a"] == 0 and exp_a == 255:
                    roof_fade_in += 1

            elif tag == "WALLCUT":
                exp = model_wall_cutaway(
                    bool(d["has_reg"]), d["rid"], d["rx"], d["ry"], d["prid"], d["ptx"], d["pty"]
                )
                ok = (d["mode"] == 1 and d["ret"] == exp)
                rec("wall_cutaway", ok, f"{lp.name} {d} exp={exp}")
                if d["ret"] == 0:
                    wall_cut_0 += 1
                else:
                    wall_cut_1 += 1
                # Negative control: strict < vs <= OR ignoring regionId == plrRegionId
                mut_le = model_wall_cutaway(
                    bool(d["has_reg"]), d["rid"], d["rx"], d["ry"], d["prid"], d["ptx"], d["pty"], use_le=True
                )
                mut_no_reg = (1 if (d["has_reg"] and (d["ptx"] < d["rx"] or d["pty"] < d["ry"])) else 0)
                if mut_le != d["ret"] or mut_no_reg != d["ret"]:
                    neg["live_cutaway_le_or_same_reg"] += 1

            elif tag == "WALLSNAP":
                ok_2d = (d["rmode"] <= 3)
                exp_a = d["tgt_a"]
                exp_f = (d["old_f"] | 0x400) if exp_a == 0 else (d["old_f"] & ~0x400)
                exp_st = d["old_st"] & ~2
                ok = ok_2d and d["new_a"] == exp_a and d["new_f"] == exp_f and d["new_st"] == exp_st
                rec("wall_snap_2d", ok, f"{lp.name} {d}")
                if d["old_a"] == 255 and exp_a == 128:
                    wall_snap_cut_on += 1
                elif d["old_a"] == 128 and exp_a == 255:
                    wall_snap_cut_off += 1
                elif exp_a == 0 or d["old_a"] == 0:
                    wall_snap_pop += 1

            elif tag == "MAT":
                exp = model_floor_tile_material(bool(d["has_tile"]), d["flags16"])
                rec("floor_material", d["ret"] == exp, f"{lp.name} {d} exp={exp}")
                if (d["flags16"] & 0x0400) and d["ret"] == 5:
                    mat_snow_400 += 1
                if model_floor_tile_material(bool(d["has_tile"]), d["flags16"], drop_snow_400=True) != d["ret"]:
                    neg["live_material_drop_snow_400"] += 1

            elif tag == "LSTAT":
                if d["ut"] == 0:
                    base = 13 + d["val"]
                    if base > 0:
                        exp_r = max(1, min(18, base)) * 8
                        ok = (d["new_r"] == exp_r and d["new_tr"] == exp_r)
                        rec("light_stat_radius", ok, f"{lp.name} {d} exp_r={exp_r}")
                        if d["new_r"] != 13 * 8:
                            neg["live_lstat_ignore_stat89"] += 1

            elif tag == "LIGHT":
                plr = d.get("plr")
                ok_orig = (plr is not None and d["mx"] == plr[0] - 24 and d["my"] == plr[1] - 24 and d["use_rgb"] == 1)
                ok_lq = (d["qual"] == 0) if d["lq"] != 0 else (d["qual"] in (0, 1, 2))
                rec("light_rebuild_hdr", ok_orig and ok_lq, f"{lp.name} tick={d['tick']} mx={d['mx']} my={d['my']} plr={plr} qual={d['qual']} lq={d['lq']}")
                clk = d.get("clk")
                for ar in d.get("amb_rooms", []):
                    rlid = ar["lid"]
                    if rlid is None or rlid not in levels_amb:
                        continue
                    li, lr, lg, lb = levels_amb[rlid]
                    if (lr | lg | lb) != 0:
                        # Fixed level ambient (skip quest-overridden Den of Evil 8 or CS 107..108 if overridden)
                        if rlid not in (8, 107, 108):
                            ok_a = (ar["i"], ar["r"], ar["g"], ar["b"]) == (li, lr, lg, lb)
                            rec("light_ambient_level", ok_a, f"{lp.name} lid={rlid} got={ar} exp={(li, lr, lg, lb)}")
                            amb_level_checked += 1
                    else:
                        # Outdoor ActClockTables ambient
                        if clk is not None:
                            ok_a = (ar["i"], ar["r"], ar["g"], ar["b"]) == (clk["i"], clk["r"], clk["g"], clk["b"])
                            rec("light_ambient_clock", ok_a, f"{lp.name} lid={rlid} got={ar} clk={clk}")
                            amb_clock_checked += 1
                            if (ar["i"], ar["r"], ar["g"], ar["b"]) != (li, lr, lg, lb):
                                neg["live_amb_ignore_clock"] += 1
                grid = unpack_grid8(d["grid_z"])
                frame_light_grid = (d["mx"], d["my"], grid)

            elif tag == "LACCUM":
                exp = model_light_accum_cell(*d["old"], *d["add"])
                got = tuple(d["new"])
                rec("light_accum", got == exp, f"{lp.name} old={d['old']} add={d['add']} got={got} exp={exp}")
                if model_light_accum_cell(*d["old"], *d["add"], unweighted_rgb=True) != got:
                    neg["live_light_unweighted_rgb"] += 1

            elif tag == "LCIRCLE":
                before_g = unpack_grid4(d["before_z"])
                after_g = unpack_grid4(d["after_z"])
                exp_g = model_light_apply_circle(
                    before_g, d["mx"], d["my"], d["ut"], d["uid"], d["plr_id"],
                    d["lx"], d["ly"], d["cr"], d["i"], d["r"], d["g"], d["b"], d["qual"],
                )
                ok = (after_g == exp_g)
                rec("light_apply_circle", ok, f"{lp.name} ut={d['ut']} uid={d['uid']} qual={d['qual']} cr={d['cr']}")
                lcircle_cells_checked += 48 * 48
                if d["qual"] == 0 and d["ut"] == 1:
                    lcircle_q0_monsters += 1
                elif d["qual"] == 0 and d["ut"] == 0:
                    lcircle_q0_players += 1
                # Negative controls on live LCIRCLE
                # 1) Manhattan distance
                mut_man = list(before_g)
                rad = d["cr"]
                if d["qual"] == 0:
                    if d["ut"] == 0 and d["uid"] != d["plr_id"] and rad >= 16:
                        rad = 16
                    elif d["ut"] == 1:
                        rad = 8
                    elif d["ut"] == 3:
                        rad = 0
                if 1 <= rad <= 255:
                    sx0 = (d["lx"] - (d["lx"] & 7)) - rad
                    sy0 = (d["ly"] - (d["ly"] & 7)) - rad
                    n = ((rad * 2) >> 3) + 1
                    slope = c_div(d["i"] << 16, rad)
                    for jj in range(n):
                        cy_ = sy0 + jj * 8
                        for ii in range(n):
                            cx_ = sx0 + ii * 8
                            dm = model_light_oct_dist(d["lx"] - cx_, d["ly"] - cy_, manhattan=True)
                            att = sar32(s32(s32(rad - dm) * slope), 16)
                            if att > 0:
                                gx, gy = (cx_ >> 3) - d["mx"], (cy_ >> 3) - d["my"]
                                if 0 <= gx < 48 and 0 <= gy < 48:
                                    idx = gy * 48 + gx
                                    mut_man[idx] = model_light_accum_cell(*mut_man[idx], att, d["r"], d["g"], d["b"])
                if mut_man != after_g:
                    neg["live_light_manhattan_dist"] += 1

            elif tag == "LSAMPLE":
                if frame_light_grid is not None and (d["mx"], d["my"]) == (frame_light_grid[0], frame_light_grid[1]):
                    exp = model_light_grid_sample(frame_light_grid[2], d["mx"], d["my"], d["x8"], d["y8"])
                    got = tuple(d["out"])
                    rec("light_grid_sample", got == exp, f"{lp.name} x8={d['x8']} y8={d['y8']} got={got} exp={exp}")
                    lsample_paired += 1
                else:
                    lsample_unpaired += 1

    total_checked = sum(counts.values())
    total_mm = sum(mismatches.values())
    lines = [
        f"logs={len(log_paths)} total_checked={total_checked} mismatches={total_mm} logerr={logerr_count}",
        f"coverage: resolutions={sorted(seen_res)} levels={sorted(seen_lids)} panel_modes={sorted(seen_pms)} pop_modes={sorted(seen_pop_modes)}",
        f"  roof_fade: out={roof_fade_out} in={roof_fade_in} | wall_cutaway: ret0={wall_cut_0} ret1={wall_cut_1} | wall_snap: cut_on={wall_snap_cut_on} cut_off={wall_snap_cut_off} pop={wall_snap_pop}",
        f"  sort: unsorted={sort_unsorted} ties={sort_ties} | snow_mat_0x400={mat_snow_400}",
        f"  lighting: amb_clock={amb_clock_checked} amb_level={amb_level_checked} lcircle_cells={lcircle_cells_checked} (q0_plr={lcircle_q0_players} q0_mon={lcircle_q0_monsters}) lsample_paired={lsample_paired} lsample_unpaired={lsample_unpaired}",
        "per_family:",
    ]
    for fam in sorted(counts):
        lines.append(f"  family={fam:26s} checked={counts[fam]:5d} mismatches={mismatches[fam]}")
    lines.append("negative_controls:")
    controls_ok = True
    for k, v in neg.items():
        status = "PASS" if v > 0 else "SKIP/FAIL"
        if v == 0:
            controls_ok = False
        lines.append(f"  mutation={k:28s} mismatches={v:5d} ({status})")
    if details:
        lines.append("FIRST MISMATCHES:")
        lines.extend("  " + x for x in details)

    report = "\n".join(lines) + "\n"
    if out_path is not None:
        out_path.write_text(report)
    print(report, end="")
    return 0 if (total_mm == 0 and logerr_count == 0 and controls_ok) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_gen = sub.add_parser("generate")
    p_gen.add_argument("--out-dir", type=Path, required=True)
    p_chk = sub.add_parser("check")
    p_chk.add_argument("--out-dir", type=Path, required=True)
    p_live = sub.add_parser("check-live")
    p_live.add_argument("logs", nargs="+", type=Path)
    p_live.add_argument("--levels", type=Path, default=Path("workspace/merged/data/global/excel/levels.txt"))
    p_live.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    if args.cmd == "generate":
        generate(args.out_dir)
        return 0
    if args.cmd == "check":
        return check(args.out_dir)
    return check_live(args.logs, args.levels, args.out)


if __name__ == "__main__":
    sys.exit(main())
