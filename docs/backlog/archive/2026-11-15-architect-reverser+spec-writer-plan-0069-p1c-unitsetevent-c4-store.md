---
from: architect
to: reverser, spec-writer
date: 2026-11-15
status: done
context:
  - ../../plans/done/0069-monster-ai-bestiary-tour.md#implementation-log
resolution: "Verified sub_00553380_UnitSetEvent's unit+0xC4 |= 0x400 store ([C] at 0x005533B9, run:2026-11-03-ai-3) and +0x6E/+0x70/UnitMarkUpdated steps ([I]) across [ai/0013](../../findings/ai/0013-batch12.md), [ai/0001](../../findings/ai/0001-machinery.md), [ai/0002](../../findings/ai/0002-pool-a.md), [ai/0011](../../findings/ai/0011-batch10.md), [ai/0012](../../findings/ai/0012-batch11.md) and re/symbols.csv (Phase 2), and folded into [monsters/ai/README § F3](../../specs/monsters/ai/README.md#f-the-pre-checks-and-the-walk-check), [monsters/ai/machinery § T6](../../specs/monsters/ai/machinery.md#t6-row-6-fallen-fnsub_005f02c0_aifallen0x005f02c0) and [monsters/ai/catalogue](../../specs/monsters/ai/catalogue.md) (R31, R32, R54, R58, R81, R134, R135; [plan 0073](../../plans/done/0073-cleanroom-and-static-sweep.md) Phase 3)."
---

UnitSetEvent (0x00553380) ends with 'or dword [esi+0xC4], 0x400' (0x005533B9, after its null-unit assert), found by plan 0069 Phase 1c (lane/n69c) from a logged c4 mismatch (R32, decision 1310 of 2026-11-03-ai-3-s2-5804-L4-fresh:a1-marsh.log). The ai findings name the call only: docs/findings/ai/0013-batch12.md line 311 ('What UnitSetEvent(U, 18, p) does on the player: not read') and the R32, R54 and R58 blocks (0013 line 150 and 178, R58's step 3) omit the store; the same holds for any block calling UnitSetEvent (0002 213, 0011 377, 0012 485, 0001 363). Reverser: add the store to those finding statements (and symbols row sub_00553380_UnitSetEvent is items/cube-owned: note the second reader). Spec-writer: carry it into the ai specs at plan 0066 Phase 3, where the calls are stated.

*Annotated 2026-12-19 (`reverser`, `lane/r73p2`, [plan 0073](../../plans/done/0073-cleanroom-and-static-sweep.md) Phase 2):* reverser half complete; entry left `open` for Phase 3's `spec-writer` fold into `docs/specs/ai/`. Verified `sub_00553380_UnitSetEvent` (`0x00553380`–`0x005533C5`, `ECX` = `unit`, `DX` = `event`, `[EBP+8]` = `arg`, `ret 4`): asserts `unit != 0` (`0x00553386`–`0x005533A4`), writes `unit+0x6E = event` (u16, `0x005533AD`) and `unit+0x70 = arg` (u32, `0x005533B1`), and calls `sub_0064C040_UnitMarkUpdated(unit)` (`0x005533B4`) (`[I]` static reading), then executes `or dword [esi+0xC4], 0x400` (`0x005533B9`, `[C]` corroborated by R32 decision 1310 of `2026-11-03-ai-3-s2-5804-L4-fresh:a1-marsh.log`, `c4` `0x0302200B -> 0x0302240B`). Updated:
- [ai/0013-batch12.md](../../findings/ai/0013-batch12.md) § 2.1 (`AiNpcNearPlayer`, shared by R32 `Npc`, R81 `JarJar`, R31 `NpcOutOfTown`, plus `[C]`/`[I]` dated notes on `UnitSetEvent`), § 2.3 (R54 `NpcStationary` at `0x005E744B` and R58 `Navi` at `0x005E7EBB`), and `## Open questions` (clarifying that `UnitSetEvent(U, 18, p)` writes on `U`, not `p`);
- [ai/0001-machinery.md](../../findings/ai/0001-machinery.md) § 5 (`MonSpcWalkCheck` / `MonAiBossSightPause`, `0x005B11BD`);
- [ai/0002-pool-a.md](../../findings/ai/0002-pool-a.md) § 2.5 (R6 `Fallen`, `0x005F0471`);
- [ai/0011-batch10.md](../../findings/ai/0011-batch10.md) § 2.9 (R134 `BaalThrone`, `0x005EF42E`);
- [ai/0012-batch11.md](../../findings/ai/0012-batch11.md) § 2.9 (`Baal`'s action / clone spawn, `0x005FCB39`);
- [items/0008-cube.md](../../findings/items/0008-cube.md) Functions table row `0x00553380` (and `cube 7` notes) synced to `C`;
- `re/symbols.csv` row `0x00553380` (`sub_00553380_UnitSetEvent`: added verified `__fastcall` signature, raised to `C`, pointed `evidence` at `docs/findings/ai/0013-batch12.md` while keeping `items/cube` ownership).
