# 0003 — Client `Overlay` lifecycle: struct, attachment, `PreDraw`, `1ofN`, positioning, lights, ticking and triggers

> **Subsystem:** client/overlays
> **Question:** How does the 1.14d client create, attach, position, light, animate, cycle, draw (`PreDraw`, `Trans`, `LocalBlood`) and expire `Overlay.txt` effects from states (`0xA7`–`0xAA`), skills, missiles (`ProgOverlay`), objects and ground items, and which RNG seeds do `1ofN` and jitter rolls step?
> **Date:** 2026-12-20   **Plan:** [0078](../../plans/done/0078-client-visuals-cof-overlays-palettes.md) Phases 2b & 3   **Status:** answered (static reading + Phase 3 live client gdb verification)

Static reading of the pinned `Game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`) plus live slot-1 single-player gdb verification (`run:2026-12-20-client-visuals`, `tools/client_visuals_check.py`: `108/108` `OverlayCreate`, `108/108` `OverlayCelFrames` with `21` separating `Overlay.Frames != celFrames` hits, `6 542/6 542` `OverlayTick`, `4/4` `OverlayRotateState`, `4 696/4 696` `UnitOverlayDraw`, `0` mismatches). Builds on [data/0006 § 3.1](../data/0006-loaded-tables-and-bundles.md#31-overlays-count-on-the-server) (`fn:sub_00664150_OverlayLoad@0x00664150`, `data:g_pOverlay@0x0096C7EC`, `data:g_nOverlay@0x0096C7F0`) and [0002-cof-compositing-and-palettes.md](0002-cof-compositing-and-palettes.md). Recovered struct definitions are in `re/types/client_gfx.h` (`OverlayNode`, `UnitGfxData`, `LightNode`).

## Answer (summary)

- [C] **Unit-attached `0xA8`-byte `OverlayNode` linked list (live verified, `108/108`).** Every active overlay is an `0xA8`-byte `struct:OverlayNode+0x00` allocated by `fn:sub_00470390_OverlayCreate@0x00470390` and prepended to the target unit's `struct:UnitGfxData+0x2C` (`overlayList`, linked via `next` at `+0xA4`), with exact `mode`, `overlayId`, `maxFrameFp`, `animRate`, `xOffset`, `yOffset`, `preDraw`, `loopWaitMs`, and optional `LightNode` (`curR`, `tgtR`, RGB). (run:2026-12-20-client-visuals, fn:sub_00470390_OverlayCreate@0x00470390, fn:sub_00463E10_UnitGetGfxData@0x00463E10) [I] Absence of any standalone world-coordinate overlay list across all client paths remains a static reading.
- [C] **Per-frame ticking, `OverlayCelFrames` vs `Overlay.Frames`, mode-6 `LoopWaitTime`, and mode-8 50-tick rotation (live verified).** `fn:sub_004DBE20_OverlayCelFrames@0x004DBE20` (`108/108` live) returns `celFrames << 8` rather than `Overlay.Frames (+0x44)` — separated live on `21/108` calls across `7` stock rows (`ov_ids = [33, 57, 58, 66, 68, 81, 149]`, `use_tbl_frames` fails `21`). `fn:sub_00470C30_OverlayTick@0x00470C30` (`6 542/6 542` live) advances `frameFp += animRate` modulo `maxFrameFp` for modes `2`, `3`, `4`, `6`, `8`, `9` and enforces mode-6 `LoopWaitTime = 4 000 ms` (`itemgleam`, including same-tick wait-expiry + wrap resetting `param1 = 0` and `waitStartMs = tickMs`). `fn:sub_0046DF40_OverlayRotateState@0x0046DF40` (`4/4` live, `ov_rot_reverse` fails `4`) cycles active mode-8 state overlays (`Shout` `26`, `Battle Orders` `32`, `Battle Command` `51`) every `50` ticks to the next higher `stateId`, wrapping to the lowest. (run:2026-12-20-client-visuals, struct:OverlayNode+0x00, tbl:Overlay.txt:AnimRate, tbl:Overlay.txt:LoopWaitTime) [I] Unexercised modes `0`, `1`, `5`, `7` and the same-ms `GetTickCount()` guard remain static readings.
- [C] **`PreDraw` splits rendering around the unit sprite; `Trans` selects `.pl2` blend mode (`4 696/4 696` live).** `fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0` invokes `fn:sub_0046E300_UnitOverlayDraw@0x0046E300` with `preDraw = 1` before the COF layer walk (`326` live draws, e.g. `thunderstormback`) and `preDraw = 0` after (`1 056` live draws), passing `Overlay.Trans (+0x7C)` directly as `draw_mode` and `shift = NULL` (`0`). (run:2026-12-20-client-visuals, tbl:Overlay.txt:PreDraw, tbl:Overlay.txt:Trans) [I] Non-composite unit overlay pass (`0x004721FC`), Assassin HUD charge-up `States.pgsvoverlay` (`fn:sub_00453470_HudChargeOverlaysDraw@0x00453470`), and the `LocalBlood` dead-result bug (`0x0046E514`–`0x0046E523`, unexercised live because `g_LocalBloodFlag == 0` in the stock English install) remain static readings. (tbl:Overlay.txt:LocalBlood)
- [C] **Mode-6 `itemgleam` RNG seed separation (live verified).** Inside `fn:sub_00470390_OverlayCreate@0x00470390`, mode-6 initial frame (`RNG_RangeB(&localPlr->seed, maxFrameFp)`) and `startJitter = 8` (`RNG_RangeB(&localPlr->seed, 8 << 8)`) step `localPlr + 0x20` bit-for-bit on ground `itemgleam` drops. (run:2026-12-20-client-visuals) [I] `1ofN` (`fn:sub_00664740_OverlayGet1ofN@0x00664740`) rolls on `unit + 0x20` inside `fn:sub_004D9920_StateApplyOverlays@0x004D9920` and `fn:sub_004D9C30_StateRemoveClient@0x004D9C30`, plus optional `rateJitter` on `localPlr + 0x20`, remain static readings (`1ofN > 1` not hit in the kept sessions). (tbl:Overlay.txt:1ofN)
- [C] **Positioning (`Xoffset`/`Yoffset`/`Height1..4`) and dynamic light (`InitRadius`/`Radius`/`Red`/`Green`/`Blue`) (live verified, `108/108`).** `OverlayCreate` sets `xOffset = Overlay.Xoffset`, `yOffset = Overlay.Yoffset + H` (`Height2` for players, `MonStats2.OverlayHeight - 1` for monsters, `Height1` for items/others), and when `Overlay.Radius != 0` attaches a `struct:LightNode+0x00` with `curR = clamp(InitRadius, 1, 18) * 8`, `tgtR = clamp(Radius, 1, 18) * 8`, and `(R, G, B)` (verified live on `shiverarmor` `1→13`, `thunderstormcast` `1→8`, `thunderstormback` `8→8`, `shoutstart`/`shout` `1→6`, `teleport` `1→5`). (run:2026-12-20-client-visuals, tbl:Overlay.txt:Xoffset, tbl:Overlay.txt:InitRadius, tbl:MonStats2.txt:OverlayHeight) [I] `OverlayHeight == 0 → +75` px branch and `LightFree` on deletion remain static readings.
- [I] **Triggers from S2C state packets (`0xA7`–`0xAA`), missiles (`ProgOverlay`), skills, objects and items.** S2C `0xA7` (`fn:sub_0045EDE0_CltPktA7DelayedState@0x0045EDE0`), `0xA8` (`fn:sub_0045EE20_CltPktA8SetState@0x0045EE20`), and `0xAA` (`fn:sub_0045EFA0_CltPktAAStateList@0x0045EFA0`) drive `fn:sub_004D9B20_StateAddClient@0x004D9B20` → `StateApplyOverlays` and `fn:sub_004D9E60_StateRunCltActive@0x004D9E60` (dispatching `Bone Armor`, `Cyclone Armor`, `Maul`/`Feral Rage` multi-overlay handlers over `overlay1..4`); S2C `0xA9` (`fn:sub_0045EF60_CltPktA9EndState@0x0045EF60`) drives `fn:sub_004D9F40_StateRunCltEnd@0x004D9F40` → `StateRemoveClient` (removing `overlay1`/`overlay2` across `0..1ofN-1` and spawning `removerlay`). Client missile hits (`0x004CF3C0`, `0x004CF800`, `0x004D06F0`) spawn mode-`2` `Missiles.ProgOverlay (+0x36)`; ground items (`0x004C1AD0`) spawn mode-`6` `itemgleam` (`LoopWaitTime = 4 000` ms, `start_jitter = 8`). (tbl:States.txt:overlay1, tbl:Missiles.txt:ProgOverlay)

## Leads used

None. All claims derive directly from `Game.exe` disassembly/decompilation and Phase 1's `Overlay.txt` / `States.txt` / `Missiles.txt` table surveys.

## Functions

| Address | Name | Role | Tag |
|---|---|---|---|
| `0x00453470` | `sub_00453470_HudChargeOverlaysDraw` | draws Assassin charge-up `States.pgsvoverlay` icons in HUD corner via `OverlayDrawSingle` | I |
| `0x0046DEF0` | `sub_0046DEF0_OverlayInitStateSlot` | assigns initial `isShowing`/`param1` for a newly added mode-8 state overlay | I |
| `0x0046DF40` | `sub_0046DF40_OverlayRotateState` | rotates active mode-8 state overlay to the next higher `stateId`, wrapping to lowest (`4/4` live, `run:2026-12-20-client-visuals`) | C |
| `0x0046E040` | `sub_0046E040_OverlayDelete` | frees overlay light (`LightFree`), unlinks `OverlayNode`, rotates mode-8 if needed, frees node | I |
| `0x0046E100` | `sub_0046E100_UnitHasOverlayId` | returns `1` if `UnitGfxData.overlayList` already contains a node with `overlayId` | I |
| `0x0046E1B0` | `sub_0046E1B0_OverlayDrawSingle` | draws a specific `overlayId` from `overlayList` at `(x, y)` (both `preDraw` passes, light `0x80`) | I |
| `0x0046E300` | `sub_0046E300_UnitOverlayDraw` | draws all overlays on a unit matching `preDraw` (`0` or `1`); discards `GetGreenBloodMap` return (`4 696/4 696` live, `run:2026-12-20-client-visuals`) | C |
| `0x0046F0C0` | `sub_0046F0C0_UnitRemoveOverlayId` | deletes first node matching `overlayId` (or mode 4/9 pending `param1`/`param2` equal to `overlayId`) | I |
| `0x0046F170` | `sub_0046F170_UnitClearOverlays` | deletes all nodes in `UnitGfxData.overlayList` | I |
| `0x00470390` | `sub_00470390_OverlayCreate` | allocates/initializes `0xA8`-byte `OverlayNode`, height offset, light, rate/frame jitter, and prepends (`108/108` live, `run:2026-12-20-client-visuals`) | C |
| `0x00470C30` | `sub_00470C30_OverlayTick` | per-unit tick advancing `frameFp += animRate` and running modes `0..9` expiry/transitions (`6 542/6 542` live, `run:2026-12-20-client-visuals`) | C |
| `0x00474160` | `sub_00474160_LightCreate` | allocates `0x34`-byte `LightNode` (`radius` clamped `1..18`, stored `× 8`) on global list `0x007B5668` | I |
| `0x00474290` | `sub_00474290_LightSetTargetRadius` | sets `LightNode.targetRadius` (`+0x1C`, clamped `1..18`, `× 8`) for smooth radius transition | I |
| `0x004743D0` | `sub_004743D0_LightFree` | unlinks and frees a `LightNode` from `0x007B5668` | I |
| `0x004D8660` | `sub_004D8660_UnitRemoveOverlayVariants` | removes `overlayId .. overlayId + 1ofN - 1` via `UnitRemoveOverlayId` | I |
| `0x004D8B90` | `sub_004D8B90_StateCltBoneArmor` | `States.cltactivefunc` for Bone Armor (`overlay1..4`, `castoverlay`, `bonearmor`/`bonearmormax`) | I |
| `0x004D8E60` | `sub_004D8E60_StateCltCycloneArmor` | `States.cltactivefunc` for Cyclone Armor (`overlay1..3` tiers by remaining absorb) | I |
| `0x004D9480` | `sub_004D9480_StateCltChargeOverlay` | `States.cltactivefunc` for Maul/Feral Rage (scales `[overlay1..overlay2]` and `[overlay3..overlay4]` by charges) | I |
| `0x004D97F0` | `sub_004D97F0_UnitUpdateStateColor` | scans active states for highest `States.colorpri`, writes `unit+0x6C` (`colorshift`) and player light tint | I |
| `0x004D9920` | `sub_004D9920_StateApplyOverlays` | rolls `1ofN` on `unit+0x20` for `castoverlay`/`overlay1`/`overlay2` and calls `OverlayCreate` | I |
| `0x004D9B20` | `sub_004D9B20_StateAddClient` | sets client state bit, updates colour (`UnitUpdateStateColor`), calls `StateApplyOverlays` | I |
| `0x004D9C30` | `sub_004D9C30_StateRemoveClient` | clears client state bit, rolls `removerlay` `1ofN` on `unit+0x20`, removes `overlay1`/`overlay2` variants | I |
| `0x004D9E60` | `sub_004D9E60_StateRunCltActive` | dispatches `States.cltactivefunc` (`0x0072A690[id]`) after `0xA7`/`0xA8`/`0xAA` | I |
| `0x004D9F40` | `sub_004D9F40_StateRunCltEnd` | dispatches `States.cltendfunc` (`0x0072A710[id]`) on `0xA9` | I |
| `0x004DBE20` | `sub_004DBE20_OverlayCelFrames` | loads overlay DC6/DCC cel header and returns `celFrames << 8` (`108/108` live, `21` separating vs `Overlay.Frames`, `run:2026-12-20-client-visuals`) | C |
| `0x006223A0` | `sub_006223A0_UnitOverlayHeight` | returns overlay height index: `1` player, `MonStats2.OverlayHeight - 1` monster, `0` other | I |
| `0x00664740` | `sub_00664740_OverlayGet1ofN` | bounds-checked reader of `Overlay.1ofN` (`+0x4C`) | I |

## Walkthrough

### 1. Creation, gating, positioning, and light (`fn:sub_00470390_OverlayCreate@0x00470390`)

```c
// fn:sub_00470390_OverlayCreate@0x00470390 (ECX = unit, EDX = overlayId, trimmed)
void OverlayCreate(Unit *u, int overlayId, int mode, int startJitter,
                   int p1, int p2, int p3, int rateJitter) {
    if (overlayId < 0 || overlayId >= g_nOverlay) return;
    OverlayRec *rec = &g_pOverlay[overlayId];                   // 0x84 B record
    if (!HasExpansionMpq() && rec->version >= 100) return;      // +0x42 u16
    if (u) {
        if (u->flags2 & 0x40000) return;                        // hidden/suppressed
        if (u->type == 1 && MonStats2FlagTest(u->classId, 2)) return; // noOvly (+0x004 bit 2)
    }
    if (mode == 8 && UnitHasOverlayId(u, overlayId)) return;    // deduplicate state overlay
    if (!(overlayId >= 0x8C && overlayId <= 0x8E) && overlayId != 0x9E)
        UnitRemoveOverlayId(u, overlayId);                      // replace existing same id (except Bone Armor / Hand of God)

    OverlayNode *n = AllocZero(0xA8);
    n->mode = mode;  n->overlayId = overlayId;
    n->maxFrameFp = OverlayCelFrames(u, n);                     // celFrames << 8 (not Overlay.Frames!)
    if (mode == 2)      n->param1 = 1;
    else if (mode == 6) n->frameFp = RNG_RangeB(&localPlr->seed, n->maxFrameFp);
    else              { n->param1 = p1; n->param2 = p2; n->param3 = p3; }

    n->xOffset = rec->Xoffset;                                  // +0x54
    n->yOffset = rec->Yoffset + HeightAdjust(rec, UnitOverlayHeight(u)); // +0x58 + Height1..4 or +0x4B
    if (rec->Radius != 0) {                                     // +0x74
        n->light = LightCreate(u, lightType, rec->InitRadius, 0xFF, rec->Red, rec->Green, rec->Blue);
        if (rec->Radius != rec->InitRadius)
            LightSetTargetRadius(n->light, rec->Radius);
    }
    n->preDraw = rec->PreDraw;                                  // +0x48 (read as u8)
    n->next = u->gfxData->overlayList;
    u->gfxData->overlayList = n;
    if (mode == 8) { n->stateId = p1; OverlayInitStateSlot(u->gfxData, n); }
    if (startJitter) n->frameFp = RNG_RangeB(&localPlr->seed, startJitter << 8);
    n->animRate = rec->AnimRate << 4;                           // +0x6C
    if (rateJitter)  n->animRate += RNG_RangeB(&localPlr->seed, rateJitter << 4);
    n->loopWaitMs = rec->LoopWaitTime;                          // +0x78
}
```

- [I] **Guards before allocation (`0x004703A0`–`0x00470440`).** Rejects out-of-range `overlayId`, expansion rows (`version >= 100`) when `sub_00408F20_HasExpansionMpq()` is `0`, units with `flags2 & 0x40000`, and monsters with `MonStats2.noOvly` (`+0x004` bit 2, `sub_004638A0_MonStats2FlagTest` flag `2`). For mode `8`, duplicates of the same `overlayId` are ignored (`fn:sub_0046E100_UnitHasOverlayId@0x0046E100`); for all other modes, any existing node with the same `overlayId` is deleted first via `fn:sub_0046F0C0_UnitRemoveOverlayId@0x0046F0C0`, **except** rows `0x8C..0x8E` (`bonearmor_cast`, `bonearmor_front`, `bonearmor_back`) and `0x9E` (`handofgod`), which may stack (`0x00470415`–`0x0047043D`).
- [I] **Height lookup (`0x004704ED`–`0x00470535`).** `fn:sub_006223A0_UnitOverlayHeight@0x006223A0` returns `1` for players, `MonStats2.OverlayHeight (+0x0C) - 1` for monsters (yielding `-1..3` from stock `0..4`), and `0` for all other unit types. `OverlayCreate` adds `Height1 (+0x5C)` for `0`, `Height2 (+0x60)` for `1`, `Height3 (+0x64)` for `2`, `Height4 (+0x68)` for `3`, and `+0x4B` (`+75` px) for `-1` (`OverlayHeight == 0`).
- [C] **Frame count comes from the cel file, not `Overlay.Frames` (`108/108` live, `run:2026-12-20-client-visuals`).** `fn:sub_004DBE20_OverlayCelFrames@0x004DBE20` resolves `DATA\GLOBAL\OVERLAYS\<Filename>.dcc/.dc6` via `sub_004DB7B0_GfxDescFromUnit` (`unitType = 6`, reading `Overlay+0x02` `Filename`, including subdirectories such as `Expansion\PsyHammerOverlay` for row `192`), loads its header (`0x006001F0`), and returns `celFrames << 8` (or `1` on failure). Live sessions separated `celFrames << 8` from `Overlay.Frames << 8` on `21/108` calls across `7` distinct rows (`ov_ids = [33, 57, 58, 66, 68, 81, 149]`, e.g. `ice_cast_3` `16` vs `15`, `fire_hit` `12` vs `8`, `battlecry` `20` vs `15`; `use_tbl_frames` fails `21`). [I] The table column `Overlay.Frames (+0x44)` is only referenced by the dead getter `0x00664560` (0 callers, [data/0006 § 3.1](../data/0006-loaded-tables-and-bundles.md#31-overlays-count-on-the-server)). Likewise `Overlay.Dir (+0x50)`, `Open (+0x51)`, and `Beta (+0x52)` have no reader in `OverlayCreate`, `OverlayTick`, or `UnitOverlayDraw`; `Overlay.NumDirections (+0x80)` is read by `fn:sub_004DAD50_OverlayNumDirs@0x004DAD50` (`0x004DAF70` case `6`).
- [I] **Light source attachment (`0x00470537`–`0x00470565`).** When `Overlay.Radius (+0x74) != 0`, `fn:sub_00474160_LightCreate@0x00474160` allocates a `struct:LightNode+0x00` with `curRadius = targetRadius = clamp(InitRadius, 1, 18) * 8` (returns `NULL` if `InitRadius < 1`) and `(intensity=0xFF, R, G, B)` from `Overlay+0x7D..+0x7F`; if `Radius != InitRadius`, `fn:sub_00474290_LightSetTargetRadius@0x00474290` sets `targetRadius = clamp(Radius, 1, 18) * 8`. Deleting an overlay (`fn:sub_0046E040_OverlayDelete@0x0046E040`) or clearing all overlays (`fn:sub_0046F170_UnitClearOverlays@0x0046F170`) calls `fn:sub_004743D0_LightFree@0x004743D0`.

### 2. Per-frame advance, mode state machine (`0..9`), and mode-8 cycling (`fn:sub_00470C30_OverlayTick@0x00470C30`)

```mermaid
flowchart TD
  T["OverlayTick (per ClientUnitUpdate)"] --> G{"node.lastTickMs == GetTickCount()?"}
  G -- "yes" --> NX["Next node"]
  G -- "no" --> PRE["Pre-advance check by mode (0,1,2,6,8)"]
  PRE -- "expired" --> DEL["OverlayDelete -> restart list walk"]
  PRE -- "mode 6 waiting" --> NX
  PRE -- "active" --> ADV["frameFp += animRate"]
  ADV --> END{"frameFp >= maxFrameFp?"}
  END -- "no" --> NX
  END -- "yes" --> POST["Post-wrap transition (modes 1..9)"]
  POST --> NX
```

- [I] **All 10 modes in `fn:sub_00470C30_OverlayTick@0x00470C30` (`0x00470C95`–`0x00470E90`):**

| Mode | Pre-advance check | On `frameFp >= maxFrameFp` | Typical producer | Tag |
|---:|---|---|---|---|
| `0` | delete if `UnitGfxMode(unit) != param1` | none (stops drawing once `frameFp >> 8 >= maxFrameFp >> 8`) | mode-locked effects | [I] (`0x00470CD7`) |
| `1` | decrement `param1`; delete if old `param1 == 0` | `frameFp -= maxFrameFp` (loop) | timed overlays (`0x00464E50`) | [I] (`0x00470CE8`, `0x00470D67`) |
| `2` | delete if `param1 == 0` | `param1 = 0` (deleted next tick) | one-shot casts, `ProgOverlay`, hit/bleed (`0x00480D20`) | [I] (`0x00470CF9`, `0x00470D71`) |
| `3` | none | `frameFp -= maxFrameFp` (infinite loop) | non-cycling state/object/aura loops | [I] (`0x00470D67`) |
| `4` | none | delete self; spawn mode `3` for `param1` and `param2` (each if `!= -1`) | `castoverlay`→`overlay1`/`2`, `removerlay` (`p1=p2=-1`) | [I] (`0x00470D7A`) |
| `5` | none | `animRate = 0; frameFp = maxFrameFp - 1; param1 = 1` (freeze last frame) | Anya `ice_cage` (`0x20F` → `0xE3`), Duriel death (`0x004AD5F0`) | [I] (`0x00470DCE`) |
| `6` | if `param1 == 0`: wait until `GetTickCount() - waitStartMs >= loopWaitMs`, then `param1 = 1` | `frameFp -= maxFrameFp; param1 = 0; waitStartMs = GetTickCount()` | ground `itemgleam` (`0x004C1AD0`, `4 000` ms) | [I] (`0x00470D04`, `0x00470DE1`) |
| `7` | none | delete self; spawn mode `4` with hardcoded `p1 = 0x8D` (`bonearmor_front`), `p2 = 0x8E` (`bonearmor_back`) | Bone Armor tier spawn (`fn:sub_004D8B90_StateCltBoneArmor@0x004D8B90`) | [I] (`0x00470DF7`) |
| `8` | delete if `!UNIT_HasState(unit, stateId)`; if `isShowing != 0`, increment `param1` up to `50` (`0x32`), then `OverlayRotateState` | `frameFp -= maxFrameFp` (loop) | cycling state auras/curses (`StateApplyOverlays`) | [I] (`0x00470D29`, `0x00470D67`) |
| `9` | none | delete self; if `UNIT_HasState(unit, param3)`, spawn mode `8` with `stateId = param3` for `param1` and `param2` (each if `!= -1`) | cycling state `castoverlay`→`overlay1`/`2` (`StateApplyOverlays`) | [I] (`0x00470E28`) |

- [C] **Mode-8 state-overlay rotation (`fn:sub_0046DF40_OverlayRotateState@0x0046DF40`, `4/4` live, `run:2026-12-20-client-visuals`).** When multiple cycling states (`Shout` `26`, `Battle Orders` `32`, `Battle Command` `51`) are active on one unit, all mode-8 nodes with the same `stateId` share `isShowing` (`+0x3C`) and tick counter `param1` (`+0x08`). Only one `stateId` has `isShowing = 1` at a time. After `50` ticks, `OverlayRotateState` (`EAX` = current `OverlayNode *`, `ECX` = `Unit *`, `[esp+4]` = `UnitGfxData *`) hides the current `stateId` (`param1 = -1`, `isShowing = 0`) and activates the smallest `stateId > current` present in `overlayList`, wrapping to the smallest `stateId` overall (`32 → 51 → 26 → 32`, `ov_rot_reverse` fails `4/4`). [I] `fn:sub_0046DEF0_OverlayInitStateSlot@0x0046DEF0` and rotation on deletion inside `fn:sub_0046E040_OverlayDelete@0x0046E040` remain static readings.

### 3. Rendering (`fn:sub_0046E300_UnitOverlayDraw@0x0046E300`, `fn:sub_0046E1B0_OverlayDrawSingle@0x0046E1B0`)

- [I] **Draw gating and screen anchor.** `UnitOverlayDraw(unit, light, preDraw, overrideX, overrideY, localPlayerPerspectiveFix)` walks `UnitGfxData.overlayList` and skips a node if: (a) `(node->preDraw == 0) == (preDraw != 0)`, (b) `mode == 6 && param1 == 0` (sleeping in `LoopWaitTime`), or (c) `mode == 8 && isShowing == 0` (rotated out). Screen `(x, y)` is computed from the unit's position (or perspective projection `0x004F6760` + `y + 16`), adjusted by client offsets (`0x004DA0B0`/`0x004DA0D0`/`0x004DA0F0`) and `y -= 8` if `localPlayerPerspectiveFix != 0`. Ground items (`type == 4`) draw `itemgleam` at `(overrideX, overrideY)` when provided (`0x0046E3B0`).
- [I] **Blend mode & `LocalBlood` dead-result bug.** For each drawn node whose `frameFp >> 8 < maxFrameFp >> 8`, `UnitOverlayDraw` builds a `GfxCelDesc` (`unitType = 6`, `overlayId = node->overlayId`, `frame = frameFp >> 8`, `direction = UnitGetDirection(unit)`) and calls `fn:sub_004F6480_DrvDrawCel@0x004F6480(&desc, x + node->xOffset, y + node->yOffset, light, rec->Trans, NULL)`. At `0x0046E502`–`0x0046E523`, if `rec->LocalBlood (+0x81) != 0` and `fn:sub_0044DC60_GetLocalBloodFlag@0x0044DC60() != 0`, it calls `fn:sub_00477680_GetGreenBloodMap@0x00477680()` into `EAX`, immediately overwrites `EAX` with `node` (`mov eax, [ebp-0x8]`), and pushes a literal `0` (`push 0`) as the shift-map argument. Thus all `4` stock `LocalBlood = 1` overlay rows (`durieldead_fwd`, `durieldead_rear`, `tentacleheadbloodripple`, `suicide_death`) ignore `greenblood.dat`.
- [I] **HUD charge-up overlays (`States.pgsvoverlay`).** `fn:sub_00453470_HudChargeOverlaysDraw@0x00453470` loops over the progressive-state table (`g_DataTables + 0x16C`, count `+0x170`), and for each active state on the local player with charge stat `1..3` calls `fn:sub_0046E1B0_OverlayDrawSingle@0x0046E1B0` at the bottom-right HUD slot (drawing both `preDraw = 0` and `preDraw = 1` passes with fixed light `0x80` and `shift = NULL`).

### 4. Triggers: S2C state packets (`0xA7`–`0xAA`), states, missiles, skills, objects, items

- [I] **S2C `0xA7` (`DelayedState`), `0xA8` (`SetState`), `0xAA` (`StateList`) → `fn:sub_004D9B20_StateAddClient@0x004D9B20` & `fn:sub_004D9E60_StateRunCltActive@0x004D9E60`.**
  - `0xA7` (`fn:sub_0045EDE0_CltPktA7DelayedState@0x0045EDE0`) calls `StateAddClient` then `StateRunCltActive`.
  - `0xA8` (`fn:sub_0045EE20_CltPktA8SetState@0x0045EE20`) calls `StateAddClient`, decodes the 9-bit stat delta bitstream (`0x004D9D70`), then calls `StateRunCltActive`.
  - `0xAA` (`fn:sub_0045EFA0_CltPktAAStateList@0x0045EFA0`) loops over 8-bit `stateId` entries (`< 0xFF`), calling `StateAddClient`, decoding optional stat bitstreams, and calling `StateRunCltActive` for each state.
  - Inside `StateAddClient`: skips overlay/active work for dead units when `States.hide_dead` (`+0x14` bit 7) is set; sets the state bit; updates `unit+0x6C` (`colorshift`) via `fn:sub_004D97F0_UnitUpdateStateColor@0x004D97F0` if `States.colorshift (+0x21) != 0`; and calls `fn:sub_004D9920_StateApplyOverlays@0x004D9920`.
  - `StateApplyOverlays`: skips if `States+0x14 & 8` (`no_overlay`); reads `castoverlay (+0x0A)`, `overlay1 (+0x02)`, `overlay2 (+0x04)`. For each non-negative id in that exact order (`castoverlay`, then `overlay1`, then `overlay2`), rolls `id += RNG_RangeB(&unit->seed, OverlayGet1ofN(id))` (`fn:sub_00664740_OverlayGet1ofN@0x00664740`). If `state` is cycling (`0x0063A210 != 0`) and another cycling state is already active on `unit`, `castoverlay` is suppressed (`-1`). Then: if `castoverlay != -1`, spawns mode `9` (cycling) or mode `4` (non-cycling) with `(p1 = overlay1, p2 = overlay2, p3 = stateId)`; else spawns mode `8` (cycling) or mode `3` (non-cycling) directly for each of `overlay1`, `overlay2` `!= -1`.
  - `StateRunCltActive` dispatches `States.cltactivefunc (+0x1A)` through `0x0072A690`: this drives `fn:sub_004D8B90_StateCltBoneArmor@0x004D8B90` (tier `1..3` from `bonearmor` / `bonearmormax` stats `132`/`133` using `overlay1..4` and `castoverlay`, spawning modes `7` and `4`), `fn:sub_004D8E60_StateCltCycloneArmor@0x004D8E60` (tiers `1..3` over `overlay1..3` as mode `3`), and `fn:sub_004D9480_StateCltChargeOverlay@0x004D9480` (Maul/Feral Rage charge-scaled ranges `[overlay1..overlay2]` and `[overlay3..overlay4]` as mode `3`).
- [I] **S2C `0xA9` (`EndState`) → `fn:sub_004D9F40_StateRunCltEnd@0x004D9F40` & `fn:sub_004D9C30_StateRemoveClient@0x004D9C30`.** `fn:sub_0045EF60_CltPktA9EndState@0x0045EF60` runs `States.cltendfunc (+0x1C)` (`0x0072A710`), then `StateRemoveClient` clears the state bit, refreshes `unit+0x6C` via `UnitUpdateStateColor`, spawns `removerlay (+0x0C)` as mode `4` with `p1 = p2 = -1` after rolling `1ofN` on `unit->seed` (`0x004D9CE5`–`0x004D9D12`), and removes all `1ofN` variants of `overlay1` and `overlay2` via `fn:sub_004D8660_UnitRemoveOverlayVariants@0x004D8660`.
- [I] **Other triggers (`fn:sub_00470390_OverlayCreate@0x00470390`).**
  - **Missiles (`Missiles.ProgOverlay`, `+0x36`):** client hit handlers (`0x004CF3C0` Holy Bolt ally heal, `0x004CF800` Chain Lightning, `0x004D06F0` hit-with-overlay) attach `ProgOverlay` to the hit unit as mode `2` (`play once`) when `ProgOverlay > 0`.
  - **Skills:** `0x004CA060` spawns `Skills.castoverlay (+0x124)` as mode `2`; `0x004C6680`/`0x004C6930`/`0x004C6AC0` spawn `Skills.tgtoverlay (+0x108)` on target as mode `2`; `0x004E3C50`/`0x004E3D70` spawn `Skills.cltoverlaya (+0x10C)` / `cltoverlayb (+0x110)` as mode `2`.
  - **Objects & ground items:** `0x004BC8D0`/`0x004BCF60` spawn mode-`3` looping overlays on `Objects.IsOverlay (+0x1B5)` shrine/portal/torch classes; `0x004C1AD0` spawns mode-`6` `itemgleam` (`startJitter = 8`) on ground items (`mode 3` or landing `5 → 3`); `0x00480D20` spawns mode-`2` elemental hit overlays on damage/death modes; `0x004656C0` spawns class-specific monster overlays on client creation (e.g., Diablo/Mephisto/Baal effects).

## Data touched

- `tbl:Overlay.txt:Filename`, `tbl:Overlay.txt:version`, `tbl:Overlay.txt:PreDraw`, `tbl:Overlay.txt:1ofN`, `tbl:Overlay.txt:Xoffset`, `tbl:Overlay.txt:Yoffset`, `tbl:Overlay.txt:Height1`, `tbl:Overlay.txt:AnimRate`, `tbl:Overlay.txt:InitRadius`, `tbl:Overlay.txt:Radius`, `tbl:Overlay.txt:LoopWaitTime`, `tbl:Overlay.txt:Trans`, `tbl:Overlay.txt:Red`, `tbl:Overlay.txt:Green`, `tbl:Overlay.txt:Blue`, `tbl:Overlay.txt:NumDirections`, `tbl:Overlay.txt:LocalBlood`
- `tbl:States.txt:overlay1`, `tbl:States.txt:overlay2`, `tbl:States.txt:overlay3`, `tbl:States.txt:overlay4`, `tbl:States.txt:castoverlay`, `tbl:States.txt:removerlay`, `tbl:States.txt:pgsvoverlay`, `tbl:States.txt:colorpri`, `tbl:States.txt:colorshift`, `tbl:States.txt:cltactivefunc`, `tbl:States.txt:cltendfunc`
- `tbl:MonStats2.txt:OverlayHeight`, `tbl:MonStats2.txt:noOvly`
- `tbl:Missiles.txt:ProgOverlay`, `tbl:Skills.txt:castoverlay`, `tbl:Skills.txt:tgtoverlay`, `tbl:Skills.txt:cltoverlaya`, `tbl:Skills.txt:cltoverlayb`
- `struct:OverlayNode+0x00`, `struct:UnitGfxData+0x2C`, `struct:LightNode+0x00`, `struct:GfxCelDesc+0x14`

## Dead ends

- Expected `Overlay.Frames` (`+0x44`) to control animation length; it has only a dead getter (`0x00664560`, 0 callers) while `fn:sub_004DBE20_OverlayCelFrames@0x004DBE20` always takes the frame count from the loaded DC6/DCC cel header.
- Expected `Overlay.LocalBlood` (`+0x81`) to pass `greenblood.dat` into `DrvDrawCel` just as `Missiles.LocalBlood` does; assembly at `0x0046E514`–`0x0046E523` proved the return value in `EAX` is discarded and `0` is pushed unconditionally.

## Open questions

- Live corroboration of `1ofN > 1` state overlay selection (`doubledamage1`/`2`) and the `Overlay.LocalBlood == 1` dead-result path under `Data\Local\Color.txt == '1'` (unexercised in the stock English Phase 3 run where `g_LocalBloodFlag == 0`).
- Exact per-function catalogue of `States.cltactivefunc` (`0x0072A690`, 31 slots) and `States.cltendfunc` (`0x0072A710`, 30 slots) beyond Bone Armor, Cyclone Armor, and Maul/Feral Rage if any additional slot spawns non-table overlays.
