---
spec: client/prediction
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [anim/movement, anim/timing, path/search, net/messages, client/effects]
consumed_by: [client/renderer]
tags: {C: 36, I: 14, L: 1}
updated: 2026-12-20
---

# Client movement prediction, local missile stepping and server reconciliation

## Purpose

Between server updates, the client advances local player movement, animations and client-local missiles at a fixed
`40` ms (`25` Hz) tick cadence, mirrors the in-process server `DynamicPath` directly in single-player, unpacks
bit-packed vitals and signed velocity deltas from `S2C 0x18`, `0x95` and `0x96`, tests predicted positions against
ping-scaled Chebyshev tolerances with squared-distance velocity lookahead in `fn:sub_004804E0_ClientPosReconcile@0x004804E0`,
and reconciles desyncs without smooth interpolation via `C2S 0x5F` (`PlayerPosSync`) and `S2C 0x15` (`ReassignUnit`)
hard teleports.

Scope is [ADR-0040](../../adrs/0040-scope-client-presentation-rendering-ui.md): wall-clock OS sleep/vsync pacing stays
out of scope while fixed `40` ms tick math, frame-skip caps, packet unpacking and reconciliation rules are specified.

## Entry points

| When | Function | Tag |
|---|---|---|
| Top-level `25` Hz frame loop, SP server lock & MP skip cap | `fn:sub_0044EFA0_ClientMainFrame@0x0044EFA0`, `fn:sub_0044C790_ClientRunTicks@0x0044C790`, `fn:sub_0044CCE0_ClientAdvanceTimer@0x0044CCE0`, `fn:sub_0044CCA0_ClientSkipCapFromFps@0x0044CCA0` | [C] `ClientSkipCapFromFps` (`run:2026-12-20-ui-prediction-emu`), `g_ClientFrameMs = 40` (`run:2026-12-20-client-ui-live`); [I] `ClientMainFrame`, `ClientRunTicks`, `ClientAdvanceTimer` (`0x0044EFA0`, `0x0044C790`, `0x0044CCE0`) |
| Single-player server mirror, local player step, stamina & unstuck | `fn:sub_00465070_ClientMirrorServerUnit@0x00465070`, `fn:sub_00463390_ClientPlayerUpdate@0x00463390`, `fn:sub_004807C0_ClientPlayerStep@0x004807C0`, `fn:sub_00463260_ClientCheckStaminaRun@0x00463260`, `fn:sub_00460F10_ClientPlayerUnstuck@0x00460F10` | [C] `ClientMirrorServerUnit`, `ClientPlayerStep` (`run:2026-12-20-client-ui-live`); [I] `ClientPlayerUpdate`, `ClientCheckStaminaRun`, `ClientPlayerUnstuck` (`0x00463390`, `0x00463260`, `0x00460F10`) |
| Local missile creation & linear frame-1 double-step | `fn:sub_004CD540_ClientMissileCreate@0x004CD540`, `fn:sub_004D2C70_CltMissileDo@0x004D2C70`, `fn:sub_004D30C0_CltMissDo01Linear@0x004D30C0` | [C] `CltMissileDo`, `CltMissDo01Linear` (`run:2026-12-20-client-ui-live`); [I] `ClientMissileCreate` (`0x004CD540`) |
| `S2C 0x18`, `0x95`, `0x96` unpackers & handlers | `fn:sub_0045D900_UnpackPkt18Bits@0x0045D900`, `fn:sub_0045D9B0_CltPkt18LifeManaStam@0x0045D9B0`, `fn:sub_0045DA90_UnpackPkt95Bits@0x0045DA90`, `fn:sub_0045DB20_CltPkt95LifeMana@0x0045DB20`, `fn:sub_0045DBE0_UnpackPkt96Bits@0x0045DBE0`, `fn:sub_0045DC50_CltPkt96WalkVerify@0x0045DC50` | [C] (`run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`) |
| Position reconciliation & `S2C 0x15` hard teleport | `fn:sub_004804E0_ClientPosReconcile@0x004804E0`, `fn:sub_0045D160_CltPkt15Reassign@0x0045D160`, `fn:sub_004654C0_ClientUnitSetPos@0x004654C0`, `fn:sub_004DBFE0_ScreenFadeIn500Ms@0x004DBFE0`, `fn:sub_00463180_RemotePlayerSnap@0x00463180`, `fn:sub_00650C60_PathTeleport@0x00650C60` | [C] `ClientPosReconcile`, `CltPkt15Reassign`, `ClientUnitSetPos`, `ScreenFadeIn500Ms` (`run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`); [I] `RemotePlayerSnap`, `PathTeleport` bodies (`0x00463180`, `0x00650C60`) |

## Inputs

### Tables

| Anchor | Used for |
|---|---|
| `tbl:PlrMode.txt:Token`, `tbl:MonMode.txt:Token` | Player (`0..19`) and monster mode IDs governing movement stepping and Chebyshev tolerance tiers |
| `tbl:Missiles.txt:Vel`, `tbl:Missiles.txt:Range`, `tbl:Missiles.txt:pCltDoFunc` | Client-local missile initial velocity (`× 75 ÷ 100`), range countdown and linear `CltDoFunc = 1` dispatch |

### Runtime state

| State | Type | Source |
|---|---|---|
| `data:g_ClientFrameMs@0x0070EF1C` | `u32` (`40` ms) | Fixed `25` Hz simulation tick period |
| `DAT_007A0610` (`gameMode`) | `u32` | `0` = Single-Player (direct server `DynamicPath` mirror), `1` = Open Host, `>= 2` = Multiplayer client |
| `data:g_CltStepFactor@0x007A04C4` | `i32` (`0`) | Has `0` writers in `Game.exe`; `fn:sub_006502D0_PathVelocityStep@0x006502D0` substitutes `0x400` (`1.0` full step) |
| `data:g_ClientPing@0x007A04A4` | `u32` (ms) | Read by `fn:sub_0044CE60_ClientGetPing@0x0044CE60` to scale local-player reconciliation tolerances |
| `data:g_ClientPlayerModeFlags@0x00711E00` | `{i32 stepFlag, i32 animFlag, i32 endFlag}[20]` | Per-mode flags selecting `ClientPlayerStep` (`Walk 2`, `Run 3`, `TownWalk 6`, `Knockback 19`) and `UNIT_AnimAdvance` |

### Constants

| Name | Value | Anchor | Tag |
|---|---|---|---|
| Client frame period | `40` ms (`25` Hz) | `data:g_ClientFrameMs@0x0070EF1C`, `run:2026-12-20-client-ui-live` | [C] |
| `DecodeVel8` sign pivot | Strict `raw > 0x80` (`0x80 → +128`, NOT `-128`) | `fn:sub_0045DC50_CltPkt96WalkVerify@0x0045DC50`, `run:2026-12-20-ui-prediction-emu` | [C] |
| Local-player Chebyshev base tolerances & ping term | Neutral `3`, Run `7`, other `5`, plus `((g_ClientPing + 50) >> 7)` | `fn:sub_004804E0_ClientPosReconcile@0x004804E0`, `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live` | [C] |
| Velocity-lookahead Euclidean bound | Strict `distSq(cur, srv) < 100` (`< 10` subtiles) and `distSq(cur, pred) < distSq(cur, srv)` | `fn:sub_004804E0_ClientPosReconcile@0x004804E0`, `run:2026-12-20-ui-prediction-emu` | [C] |
| `S2C 0x15` black fade-in duration | `500` ms when `snap_mode != 0` on local player | `fn:sub_0045D160_CltPkt15Reassign@0x0045D160`, `fn:sub_004DBFE0_ScreenFadeIn500Ms@0x004DBFE0`, `run:2026-12-20-client-ui-live` | [C] |

## Algorithm

### A. `25` Hz tick loop, single-player server mirror, local stepping and missiles

```
A1. ClientMainFrame / ClientRunTicks / ClientSkipCapFromFps:
  1. Fixed tick period g_ClientFrameMs = 40 ms (25 Hz, matching anim/timing).             [C] (`data:g_ClientFrameMs@0x0070EF1C`, `run:2026-12-20-client-ui-live`)
  2. Single-Player / Open Host (gameMode ∈ {0, 1}): ClientRunTicks executes one           [I] (fn:sub_0044EFA0_ClientMainFrame@0x0044EFA0, fn:sub_0044C790_ClientRunTicks@0x0044C790)
     in-process ServerGamesFrame(1) (0x0052FC20) per client tick (1:1 locked).
  3. Multiplayer (gameMode >= 2): ClientAdvanceTimer accumulates GetTickCount() deltas    [C] `ClientSkipCapFromFps` (`fn:sub_0044CCA0_ClientSkipCapFromFps@0x0044CCA0`, `run:2026-12-20-ui-prediction-emu`); [I] `ClientAdvanceTimer` (`fn:sub_0044CCE0_ClientAdvanceTimer@0x0044CCE0`)
     in 40 ms steps, capping catch-up ticks per rendered frame via:
       skipCap(n: i32, fps: i32) ← (fps < 7 ? 1 : 0) + (n > 1 ? 1 : 0)
                                 + (n > 9 ? 1 : 0) + (n > 19 ? 1 : 0) + (n > 29 ? 1 : 0)
     (20/20 emulated cases; skip_cap_30 mutation fails 2.)

A2. Single-player direct server mirror and local movement stepping:
  1. When gameMode = 0, ClientMirrorServerUnit walks active server-owned player/monster   [C] live mirror (`fn:sub_00465070_ClientMirrorServerUnit@0x00465070`, `run:2026-12-20-client-ui-live`); [I] MP divergence (`0x00465070`)
     units, resolves the in-process server unit (0x00534650), and directly copies its
     DynamicPath coordinates, waypoints and mode onto the client unit (212 live frames).
     True client-vs-server drift therefore occurs only when gameMode != 0.
  2. ClientPlayerUpdate reads g_ClientPlayerModeFlags[mode]:                              [C] `ClientPlayerStep` & `g_CltStepFactor == 0` (`fn:sub_004807C0_ClientPlayerStep@0x004807C0`, `data:g_CltStepFactor@0x007A04C4`, `run:2026-12-20-client-ui-live`); [I] mode table & anim step (`fn:sub_00463390_ClientPlayerUpdate@0x00463390`, `data:g_ClientPlayerModeFlags@0x00711E00`, `fn:sub_00650840_PathStep@0x00650840`, `fn:UNIT_AnimAdvance@0x00623E00`)
       - If stepFlag != 0 (Walk 2, Run 3, TownWalk 6, Knockback 19): ClientPlayerStep
         calls shared sub_00650840_PathStep(unit, g_CltStepFactor) (anim/movement).
         Because g_CltStepFactor is permanently 0, PathVelocityStep substitutes 0x400
         (1.0 full tick), matching server movement bit-for-bit (209 live steps).
       - If animFlag != 0: advances frame via shared UNIT_AnimAdvance (0x00623E00).
  3. No client stamina drain simulation (ClientCheckStaminaRun):                          [I] (fn:sub_00463260_ClientCheckStaminaRun@0x00463260)
       The client never decrements stat 10 locally; each tick it only checks
       mode == 3 && STATS_GetUnitStat(plr, 10, 0) == 0 and downgrades Run (3) → Walk (2)
       once server-synced stamina hits 0.
  4. Neutral unstuck nudge (ClientPlayerUnstuck):                                         [I] (fn:sub_00460F10_ClientPlayerUnstuck@0x00460F10)
       In Neutral (1) or TownNeutral (5), tests collision mask 0xC01; if blocked, finds
       nearest free subtile (0x0064E7B0) and moves via ClientUnitSetPos.

A3. Local client missile stepping and frame-1 double-step quirk:
  1. ClientMissileCreate scales initial velocity by × 75 ÷ 100 (matching server 3/4).     [I] (fn:sub_004CD540_ClientMissileCreate@0x004CD540)
  2. Each tick CltMissileDo dispatches pCltDoFunc (client/effects), stepping              [C] (fn:sub_004D2C70_CltMissileDo@0x004D2C70, fn:sub_004D30C0_CltMissDo01Linear@0x004D30C0, run:2026-12-20-client-ui-live)
     PathStep(m, 0x400) and decrementing remaining range.
  3. Frame-1 double-step quirk (CltMissDo01Linear): for linear missiles owned by the      [C] (fn:sub_004D30C0_CltMissDo01Linear@0x004D30C0, run:2026-12-20-client-ui-live)
     local player when gameMode ∈ {0, 1, 6, 8}, CltMissDo01Linear executes PathStep
     TWICE on frame 1 (age == 1), placing the visual missile 1 tick ahead at launch
     (12/12 live Fire Ball missiles; miss_no_double_step fails 12).
```

### B. `S2C 0x18`, `0x95` and `0x96` LSB-first bit unpacking and asymmetric `DecodeVel8`

```
B1. LSB-first bit layouts (after the 8-bit opcode byte; net/messages):                    [C] (fn:sub_0045D900_UnpackPkt18Bits@0x0045D900, fn:sub_0045DA90_UnpackPkt95Bits@0x0045DA90, fn:sub_0045DBE0_UnpackPkt96Bits@0x0045DBE0, run:2026-12-20-ui-prediction-emu, run:2026-12-20-client-ui-live)
  - S2C 0x18 (15 B): hp:15, mp:15, stam:15, hpReg:7, mpReg:7, x:16, y:16, vx:8, vy:8
    (8/8 emulated, 2/2 live)
  - S2C 0x95 (13 B): hp:15, mp:15, stam:15, x:16, y:16, vx:8, vy:8
    (8/8 emulated, 86/86 live; unpack_95_16b_hp fails 54 live / 5 emulated)
  - S2C 0x96 (9 B):  stam:15, x:16, y:16, vx:8, vy:8
    (8/8 emulated, 6/6 live)

B2. Asymmetric DecodeVel8 and handoff to ClientPosReconcile:                              [C] (fn:sub_0045DC50_CltPkt96WalkVerify@0x0045DC50, fn:sub_0045D9B0_CltPkt18LifeManaStam@0x0045D9B0, fn:sub_0045DB20_CltPkt95LifeMana@0x0045DB20, run:2026-12-20-ui-prediction-emu, run:2026-12-20-client-ui-live)
  1. Write stat 10 (stamina) ← stam << 8 (and hp << 8, mp << 8 on 0x18/0x95).
  2. Decode signed 8-bit velocity using STRICT > 0x80 (NOT >= 0x80!):
       velX: i32 ← (vx > 0x80) ? (vx - 256) : vx                                          ; raw 0x80 -> +128, NOT -128! (vel8_signed_0x80 fails 2)
       velY: i32 ← (vy > 0x80) ? (vy - 256) : vy
       predX: u16 ← (u16)(srvX + velX)                                                    ; wraps mod 65 536
       predY: u16 ← (u16)(srvY + velY)
  3. Call ClientPosReconcile(localPlr, srvX, srvY, recMode = 0, predX, predY).
```

### C. `ClientPosReconcile` and `S2C 0x15` hard teleport

```mermaid
flowchart TD
  A["ClientPosReconcile(unit, srvX, srvY, recMode, predX, predY)"] --> Z{"srvX == 0 or srvY == 0?"}
  Z -->|yes| NOOP["Return (no-op)"]
  Z -->|no| TH["Compute Chebyshev threshold thresh"]
  TH --> CH{"|srvX - curX| <= thresh AND |srvY - curY| <= thresh?"}
  CH -->|yes| VIS
  CH -->|no| LA{"recMode == 0 AND predX > 0?"}
  LA -->|yes| L2{"distSq(cur, srv) < 100 AND distSq(cur, pred) < distSq(cur, srv)?"}
  L2 -->|yes| VIS["If curX != srvX AND curY != srvY: UnitSpriteOnScreen(cur) || UnitSpriteOnScreen(srv)"]
  L2 -->|no| DESYNC["Desync"]
  LA -->|no| DESYNC
  VIS -->|"Same X or Y, or either on-screen"| ACC["Accept client position (no correction)"]
  VIS -->|"Both X, Y differ AND both off-screen"| DESYNC
  DESYNC --> LOC{"unit == g_ClientPlayer?"}
  LOC -->|yes| C5F["Emit C2S 0x5F (curX, curY) — NO local teleport"]
  LOC -->|"no, type == 0 (remote player)"| RSNAP["RemotePlayerSnap (0x00463180) to (srvX, srvY)"]
  LOC -->|"no, type != 0 (monster)"| MSNAP["PathTeleport (0x00650C60) to (srvX, srvY)"]
```

**No smooth position interpolation exists in `Game.exe`** (`[C]` `fn:sub_004804E0_ClientPosReconcile@0x004804E0`, `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`).

Chebyshev threshold table (`pingTerm: u32 ← (u32)(g_ClientPing + 50) >> 7`, stepping `+1` at ping `78, 206, 334, 462` ms…; `[C]` `run:2026-12-20-ui-prediction-emu`, `44/44` emulated, `1 186/1 186` live `run:2026-12-20-client-ui-live`, `rec_no_ping_term` fails `5`, `rec_force_zero_thresh` fails `8` live):

| Condition | Chebyshev `thresh` (subtiles) | Notes |
|---|---:|---|
| `recMode == 1` (stop / knockback / skill-sync) | `10` | Ignores ping and lookahead |
| `recMode == 2` (forced snap) | `0` | Any non-zero delta desyncs |
| `recMode == 0`, local player, `mode == 1` (`Neutral`) | `3 + pingTerm` | Tightest local tolerance |
| `recMode == 0`, local player, `mode == 3` (`Run`) | `7 + pingTerm` | Widest local tolerance |
| `recMode == 0`, local player, all other modes (`Walk 2`, `TownWalk 6`, …) | `5 + pingTerm` | Default local movement tolerance |
| `recMode == 0`, remote player (`unit != localPlr && type == 0`) | `15` | Fixed, ping-independent |
| `recMode == 0`, monster (`type == 1`), `mode ∈ {3, 4, 5}` | `5` | Attack/cast/hurt |
| `recMode == 0`, monster (`type == 1`), `mode ∈ {6..11}` | `7` | Sequence/run/skill |
| `recMode == 0`, monster (`type == 1`), all other modes | `15` | Neutral/walk/other |

```
C1. ClientPosReconcile(unit, srvX: i32, srvY: i32, recMode: i32, predX: i32, predY: i32):
  1. if srvX = 0 or srvY = 0 then return                                                  [C] (fn:sub_004804E0_ClientPosReconcile@0x004804E0, run:2026-12-20-ui-prediction-emu, run:2026-12-20-client-ui-live)
  2. Compute thresh from table above using pingTerm ← (u32)(ClientGetPing() + 50) >> 7.
  3. dx ← srvX - curX;  dy ← srvY - curY
     ok ← (|dx| ≤ thresh and |dy| ≤ thresh)
  4. Velocity-lookahead rescue (if not ok and recMode = 0 and predX > 0):                 [C] (0x004804E0, run:2026-12-20-ui-prediction-emu)
       dSrvSq: i32 ← dx×dx + dy×dy
       dPredSq: i32 ← (predX - curX)² + (predY - curY)²
       if dSrvSq < 100 and dPredSq < dSrvSq then ok ← true                                ; STRICT < 100 (dSrvSq == 100 fails; rec_lookahead_le_100 fails 2); predX == 0 disables rescue!
  5. Off-screen override: if ok and curX ≠ srvX and curY ≠ srvY then:                     [C] up to OBS `fn:sub_004DBF20_UnitSpriteOnScreen@0x004DBF20` (`run:2026-12-20-ui-prediction-emu`); [I] off-screen fallthrough (`0x004804E0`)
       if not (UnitSpriteOnScreen(curX, curY) or UnitSpriteOnScreen(srvX, srvY)) then
         ok ← false
  6. If ok then return (accept client position; no smooth interpolation).
  7. On desync:                                                                           [C] dispatch (`0x004804E0`, `run:2026-12-20-ui-prediction-emu`); [I] server SrvPkt5FPlayerPos (`fn:sub_0054CD50_SrvPkt5FPlayerPos@0x0054CD50`) & RemotePlayerSnap/PathTeleport bodies (`fn:sub_00463180_RemotePlayerSnap@0x00463180`, `fn:sub_00650C60_PathTeleport@0x00650C60`)
       - Local player: emit C2S 0x5F (PlayerPosSync) with client (curX, curY) via
         SendC2S5WW — DO NOT teleport locally! The server (SrvPkt5FPlayerPos) either
         accepts/walks toward (curX, curY) or replies with S2C 0x15.
       - Remote player (type = 0): immediately call RemotePlayerSnap(unit, srvX, srvY).
       - Monster (type ≠ 0): immediately call PathTeleport(unit, srvX, srvY).

C2. S2C 0x15 (ReassignUnit, CltPkt15Reassign@0x0045D160):                                 [C] (fn:sub_0045D160_CltPkt15Reassign@0x0045D160, fn:sub_004654C0_ClientUnitSetPos@0x004654C0, fn:sub_004DBFE0_ScreenFadeIn500Ms@0x004DBFE0, run:2026-12-20-client-ui-live)
  1. Unconditionally hard-teleports target unit to (srvX, srvY) via ClientUnitSetPos
     (no distance threshold, no smoothing; 8/8 live s2c15_setpos).
  2. When snap_mode != 0 (flash byte in net/messages) and target is the local player,
     invokes ScreenFadeIn500Ms to run a 500 ms fade-from-black transition.
```

## Outputs

- Predicted client unit positions, modes, animation frames, local linear missile positions, outbound `C2S 0x5F` sync
  packets on local desync, and unconditional hard teleports (+ `500` ms black fade-in) on `S2C 0x15` (`[C]` `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`).

## Worked example

From `run:2026-12-20-client-ui-live` (`UiTestSor`, `r80p3-s2-8031-ui_tooltips_automap.log` & `r80p3-s2-5501-act1_catacombs_combat.log`) and `run:2026-12-20-ui-prediction-emu`:

1. **Local player accept within Chebyshev threshold:** While running (`mode = 3`, `ping = 16` ms → `pingTerm = (16 + 50) >> 7 = 0`, `thresh = 7 + 0 = 7`), client is at `(4 873, 4 228)` and server reports `(4 873, 4 227)` (`|dx| = 0, |dy| = 1 ≤ 7`): `ClientPosReconcile` accepts the client position with no correction (`[C]` `run:2026-12-20-client-ui-live`).
2. **`S2C 0x15` hard teleport + `500` ms fade-in:** Taking the Rogue Encampment waypoint to Catacombs Level 2 delivers `15 00 01 00 00 00 f6 57 b7 19 01` (`utype = 0`, `uid = 1`, `sx = 22 518`, `sy = 6 583`, `snap = 1`), calling `ClientUnitSetPos(22 518, 6 583)` and `ScreenFadeIn500Ms` (`[C]` `run:2026-12-20-client-ui-live`).
3. **Fire Ball frame-1 double-step:** Casting Fire Ball (`cls = 62`, `uid = 242`, `is_local_owner = 1`, `gmode = 0`) executes `CltMissDo01Linear` twice on `step_n = 1` (`12/12` live missiles; `miss_no_double_step` fails `12`) (`[C]` `run:2026-12-20-client-ui-live`).
4. **Asymmetric `DecodeVel8` edge (`0x80`):** Emulated `S2C 0x96` with `vx = 0x80` decodes `velX = +128` (`raw > 0x80` is false), giving `predX = (u16)(srvX + 128)` rather than `srvX - 128` (`vel8_signed_0x80` fails `2`) (`[C]` `run:2026-12-20-ui-prediction-emu`).

## Reimplementation notes

- `[C]` **`Game.exe` has no smooth client position interpolation.** `ClientPosReconcile` either accepts the client position verbatim or triggers a desync; `S2C 0x15` always hard-teleports via `ClientUnitSetPos` (`fn:sub_004804E0_ClientPosReconcile@0x004804E0`, `fn:sub_0045D160_CltPkt15Reassign@0x0045D160`, `fn:sub_004654C0_ClientUnitSetPos@0x004654C0`, `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`).
- `[C]` **Local-player desync emits `C2S 0x5F` (`PlayerPosSync`) without teleporting locally.** Only remote players (`RemotePlayerSnap`) and monsters (`PathTeleport`) snap immediately inside `ClientPosReconcile`; the local player waits for the server to accept or reply with `S2C 0x15` (`fn:sub_004804E0_ClientPosReconcile@0x004804E0`, `fn:sub_004785D0_SendC2S5WW@0x004785D0`, `run:2026-12-20-ui-prediction-emu`).
- `[C]` **`DecodeVel8` in `S2C 0x18`, `0x95` and `0x96` maps `0x80` to `+128` (strict `raw > 0x80`).** Standard two's-complement `i8` decoding (`0x80 → -128`) mismatches `CltPkt96WalkVerify` (`fn:sub_0045DC50_CltPkt96WalkVerify@0x0045DC50`, `run:2026-12-20-ui-prediction-emu`).
- `[C]` **Velocity-lookahead rescue requires strict `distSq(cur, srv) < 100` AND `predX > 0`.** Exactly `distSq == 100` fails rescue, and a zero or wrapped `predX == 0` disables lookahead regardless of `predY` (`fn:sub_004804E0_ClientPosReconcile@0x004804E0`, `run:2026-12-20-ui-prediction-emu`).
- `[C]` **Local linear missiles execute two `PathStep` iterations on frame 1 (`age == 1`).** When `gameMode ∈ {0, 1, 6, 8}`, `CltMissDo01Linear` advances local-player missiles 1 extra tick at launch (`fn:sub_004D30C0_CltMissDo01Linear@0x004D30C0`, `run:2026-12-20-client-ui-live`).
- `[C]` **Single-player (`gameMode == 0`) mirrors server `DynamicPath` directly every tick.** Client movement prediction drift never appears in single-player because `ClientMirrorServerUnit` overwrites the client unit from the in-process server unit (`fn:sub_00465070_ClientMirrorServerUnit@0x00465070`, `run:2026-12-20-client-ui-live`).
- `[I]` **The client never simulates stamina drain locally.** `ClientCheckStaminaRun` switches Run (`3`) to Walk (`2`) only after server-synced `stat 10` arrives as `0` (`fn:sub_00463260_ClientCheckStaminaRun@0x00463260`).

## Evidence

- [client/0012](../../findings/client/0012-client-prediction.md) — `25` Hz cadence, SP mirror, `PathStep` / stamina / unstuck, `CltMissDo01Linear` double-step, `S2C 0x18`/`0x95`/`0x96` unpackers & `DecodeVel8`, `ClientPosReconcile` thresholds & lookahead, `S2C 0x15` hard teleport & `500` ms fade-in.
- `run:2026-12-20-ui-prediction-emu` ([experiments.md](../../findings/client/experiments.md#run2026-12-20-ui-prediction-emu)) — `120/120` prediction/unpack/reconcile/skip-cap ADR-0015/ADR-0021 emulation cases across `6` families, `0` mismatches, `6/6` negative controls.
- `run:2026-12-20-client-ui-live` ([experiments.md](../../findings/client/experiments.md#run2026-12-20-client-ui-live)) — live gdb capture (`1 186/1 186` `pos_reconcile`, `8/8` `s2c15_setpos` + `FADEIN500`, `2/2` `s2c_unpack_18`, `86/86` `s2c_unpack_95`, `6/6` `s2c_unpack_96`, `433/433` `sp_mirror_and_miss` incl. `12/12` Fire Ball double-steps, `0` mismatches, `3/3` prediction negative controls).

## Open questions

- [L] **Live multiplayer (`gameMode >= 2`) desync and unexercised single-player edges.** Live multiplayer `C2S 0x5F` desync / remote-player snap / monster snap (corroborated via ADR-0015 emulation in `run:2026-12-20-ui-prediction-emu`), `ClientPosReconcile`'s post-`UnitSpriteOnScreen` off-screen fallthrough, `ClientSkipCapFromFps` under live lag, `ClientCheckStaminaRun` `0`-stamina downgrade, and `ClientPlayerUnstuck` remain unexercised in live sessions.
