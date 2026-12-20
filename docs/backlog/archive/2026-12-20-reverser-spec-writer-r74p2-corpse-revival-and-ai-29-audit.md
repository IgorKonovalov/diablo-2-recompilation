---
from: reverser
to: spec-writer
date: 2026-12-20
status: done
context:
  - ../../specs/drlg/collision.md
  - ../../specs/monsters/ai/catalogue.md
  - ../../findings/path/0008-corpse-remainders.md
  - ../../findings/ai/0011-batch10.md
  - ../../findings/ai/0012-batch11.md
  - ../../findings/ai/0013-batch12.md
  - ../../plans/done/0074-static-gaps-and-ai-instruction-audit.md
resolution: "Folded into [drlg/collision § F5](../../specs/drlg/collision.md#f5-corpse-marks-by-copy-of-the-grid), [monsters/ai/catalogue](../../specs/monsters/ai/catalogue.md), and [wiki/pathing](../../wiki/pathing.md#corpses) under Plan 0074 Phase 3 (lane/s74p3)."
---

From Plan 0074 Phase 2 (lane/r74p2, reverser). Fold two sets of static findings into specs under Phase 3:

1. drlg/collision.md (§ F5 and Open questions; also closes 2026-11-04-architect-reverser-scol-review-corpse-remainders.md items (1)–(5)):
   - Correction to § F5 item 4 ('nothing clears the 3×3'): across all 23 direct callers of COLL_PatternUnmark (0x0064EC10), exactly 2 server sites push 0x8000 — sub_005C07A0_SkillReviveDo (0x005C0857, queued by STATEVENT_Reanimate 0x005C09E0) and sub_005C5430_Do58TargetOp (0x005C54A5, called by sub_005C56C0_SkillDo58Revive, Necromancer Revive). Because COLL_PatternUnmark switches on the corpse's retained path+0x48 pattern, on a deadCol = 0 server corpse those two routes clear the full 3×3 of 0x8000 (plus 0x1000/0x2000 in the plus) for pattern 2/4 (size 3), clear the 5-cell plus of 0x8000 (leaving the 4 diagonal corners set) for pattern 1/3 (size 1/2) or 5 (re-created/relocated dead), and clear nothing for pattern 0.
   - Routes that do NOT call COLL_PatternUnmark(..., 0x8000): sub_005CC960_MonReviveInPlace (0x005CCBF5 SkillDo97Resurrect, 0x005D1C04 SkillSt61SelfResurrect — leaves 3×3 on mask 0x100; unmarks pattern-5 plus via PATH_SetMarkMask on mask 0x8000), MERC_Resurrect/sub_00579AA0_MercRevive (0x00579C00/0x00579AA0 -> sub_00574CC0_PetMoveWithOwner -> PATH_SetMarkMask(0x100) at 0x00574D80), and sub_0054C0E0_Pkt41Resurrect (player resurrection, 0x0054C107).
   - MonSetMode (0x005A7C20) is confirmed not a dead-to-alive re-mark route (UnitIsDead at 0x005A7CA7 precedes the mode-start handler call eax at 0x005A7D67). Previously unfollowed callees (0x00573780, 0x00547E90, 0x00643290, 0x00545CD0, 0x005F99A0, 0x005C3350) touch no collision marks.
   - Item (5) tools/path.py COR record pattern/mask check: workspace/logs/r74p2/path-2-check.txt confirms 0 mismatches over 20 671 plans and prints all 4 981 COR lines by site/pattern/mask (client 0x004B05E3: 1 505 pat 5/0x8000; client 0x004B0A05: 1 914 pat 5/0x8000; server 0x005A65D9: 1 103 pat 1, 423 pat 2, 1 pat 3 all 0x100; server 0x005CAF8E: 35 pat 1/0x100).

2. monsters/ai/catalogue.md (uncollapsed objdump audit of all 29 batch 10–12 blocks; workspace/logs/r74p2/ai-29-audit-table.md):
   - Update line 83 census: 0 of the 148 rows and 18 state rows remain unread against uncollapsed instructions (all 29 blocks of batches 10–12 audited: 20 full rows, 2 boss thinks R51 & R135, 7 state rows S2/S8/S9/S10/S11/S14/S17).
   - R127 (NpcBarb, 0x005EDC50): change all three WalkPt(...) calls (lines 3602, 3605, 3607) to WalkPtStop(...) — calls at 0x005EDE0A, 0x005EDEB9, 0x005EDF4A target sub_005DEE50_MonAiWalkToPointOrStop (not sub_005DED90_MonAiWalkToPoint).
   - R135 (BaalCrab, BaalCloneSpawn 0x005FC860, line 4089): replace 'MonSetOwner both ways; MonGroupAddMember' with the exact sequence: MonSetOwner(G, U, U.id, U.type, 1, 0) (0x005FCAA1), MonGroupAddMember(G, U, c) (0x005FCAAB), MonSetOwner(G, c, U.id, U.type, 1, 0) (0x005FCACB), set stats 7/6/74 (0x005FCAEC/0x005FCB11/0x005FCB1D), then UnitSetOwner(c, U) (0x005FCB24) and UnitSetOwner(U, c) (0x005FCB2B) (0x00621CE0).
   - Minor wording cleanups: R129 step 2 SetMode(0) -> SetMode(0, 0, 0) (0x005E620B); R133 ancientbarb3 add explicit m, e line for InMeleeRange (0x005EF068) / UnitEdgeDistance (0x005EF072); S11 step 1 add trailing '; return' (returns at 0x005E81AC).
