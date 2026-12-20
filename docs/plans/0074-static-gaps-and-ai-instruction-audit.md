# 0074 — Static gaps, corpse-collision remainders, `inventory.bin` diff, AI catalogue instruction audit, and spec `W1` cleanup

> **Status:** in-progress (approved by owner, 2026-12-20)
> **Created:** 2026-12-20
> **Owner skill(s):** archivist (Phase 1), reverser (Phase 2), spec-writer (Phase 3)
> **Related ADRs:** [0001-target-toolchain-evidence-sources](../adrs/0001-target-toolchain-evidence-sources.md), [0006-docs-gate](../adrs/0006-docs-gate.md), [0023-review-tiers-and-gate-first-fixes](../adrs/0023-review-tiers-and-gate-first-fixes.md), [0027-archivist-reader-lanes-tier-a](../adrs/0027-archivist-reader-lanes-tier-a.md)

## TL;DR

Can we close every remaining static documentation gap in the reviewed specs and table docs without touching a harness slot? Four static items remain across the reviewed tree: (1) [`inventory`](../tables/Inventory.md) is the last of the five mixed-archive excel tables in [`docs/tables/README.md`](../tables/README.md) whose `d2exp` `.bin` (32 records × 240 B) has not yet been diffed cell for cell against its `patch_d2` `.txt`; (2) [`drlg/collision`](../specs/drlg/collision.md) § F5 still leaves four static server corpse/revival collision questions open in [`2026-11-04-architect-reverser-scol-review-corpse-remainders.md`](../backlog/2026-11-04-architect-reverser-scol-review-corpse-remainders.md) (plus `tools/path.py`'s COR pattern/mask printout); (3) [`monsters/ai/catalogue`](../specs/monsters/ai/catalogue.md) still has **29 blocks from batches 10 to 12** whose spec blocks were never verified line by line against uncollapsed `objdump` instructions; and (4) `tools/gate.py` reports **9 `W1` missing-anchor warnings** inside `docs/specs/` (`5` in [`anim/movement.md`](../specs/anim/movement.md) and `4` in [`anim/timing.md`](../specs/anim/timing.md)). When this plan closes, all four static gaps are resolved, `docs/specs/` has `0` `W1` warnings, and the `scol` backlog entry is closed.

## Context

- **Mixed-archive excel tables ([`docs/tables/README.md`](../tables/README.md)):** `automagic`, `RarePrefix`, `RareSuffix` and `PlrMode` are already decoded and diffed cell by cell (`0` compiled-cell mismatches in the first three; `PlrMode.txt` adds only uncompiled `Code`). Only `inventory` (`patch_d2` `.txt`, 33 data rows minus 1 `Expansion` marker = 32; `d2exp` `.bin`, 32 records × 240 B) still carries the warning *"inventory is not yet diffed; until it is, decode the .bin and diff it against the .txt before citing either."*
- **Corpse collision remainders ([`2026-11-04-architect-reverser-scol-review-corpse-remainders.md`](../backlog/2026-11-04-architect-reverser-scol-review-corpse-remainders.md), from [plan 0054](done/0054-path-search.md)):** five sub-items `(1)`–`(5)`, none requiring a game launch:
  1. `fn:sub_00554A30_UnitRelocate@0x00554A30`'s death-mode arm (`0x00554B68`–`0x00554B8E`): whether it tests `deadCol`, and what a `deadCol = 1` monster relocated dead marks.
  2. `fn:UNIT_CollUnmark@0x00649560`'s second argument (`1` in corpse, `UnitRelocate` and `SUnitCreate` calls; `0` in `PathPlan`'s two calls): what it does per unit type (including the object test at `0x0064961A`).
  3. `fn:sub_00649F70_UnitCorpseColl@0x00649F70`'s final callee `0x00650590` (`0x00649FAA` and `0x00649FDE`): name it and state what it does to path position, room and collision marks.
  4. Server-side monster revival vs `fn:sub_00649FF0_UnitReviveColl@0x00649FF0` (client-only at mask `0x8000`): how a revived monster on the server regains its live collision mark and what happens to its `3×3` `0x100` corpse mask.
  5. Print the record's pattern and mask per `COR` site in `tools/path.py` (`COR` lines already log both fields).
- **The 29 uncollapsed-instruction AI catalogue blocks ([`monsters/ai/catalogue`](../specs/monsters/ai/catalogue.md)):** at [plan 0052](done/0052-monster-ai.md) close, 94 blocks of batches 1–9 were re-read line by line against uncollapsed `objdump` (catching 1 branch/command argument error on row 59 and 3 omitted arguments on rows 102, 104, 107), while **29 blocks of batches 10 to 12** remained unread against uncollapsed instructions at the spec layer:
  - **20 full rows:** `41, 42, 60, 62, 88, 100, 126, 127, 128, 129, 130, 132, 133, 136, 138, 139, 140, 141, 145, 147`;
  - **2 think bodies** (whose constant tables were already read): `51` (`Diablo`) and `135` (`BaalCrab`);
  - **7 state rows:** `2, 8, 9, 10, 11, 14, 17`.
- **The 9 spec `W1` warnings:** fenced pseudocode lines carrying `[I]` without an inline anchor on that line (`5` in [`anim/movement.md`](../specs/anim/movement.md) lines `92, 93, 206, 283, 310`; `4` in [`anim/timing.md`](../specs/anim/timing.md) lines `741, 747, 756, 761`).
- **Resources & budget:** zero harness slots; at most one headless Ghidra (`-Xmx3G`) in Phase 2 (`objdump`/`r2` suffices for most of Phase 2).

## Phases

### Phase 1 — Mixed-archive `inventory.bin` vs `inventory.txt` cell-by-cell diff
- **Owner skill:** archivist (no Ghidra, no slot)
- **What:** verify the 240-byte `inventory.bin` (`d2exp`) record layout in `tools/excel_layouts.py`, diff all 32 records cell by cell against `inventory.txt` (`patch_d2`), and record every exact match or difference in [`docs/tables/Inventory.md`](../tables/Inventory.md) and [`docs/tables/README.md`](../tables/README.md).
- **Outputs:** `docs/tables/Inventory.md`, `docs/tables/README.md`, `tools/excel_layouts.py` and `tools/gate/baselines/excel_layout.txt` (only if `inventory` was not yet in `excel_layout` or a column width needed refinement).
- **Done when:**
  - `python3 -I tools/excel_bin.py diff workspace/merged/data/global/excel inventory` accounts for all 240 bytes × 32 records and lists the exact cell-by-cell comparison between `d2exp` `inventory.bin` and `patch_d2` `inventory.txt`;
  - `docs/tables/README.md` replaces the *"inventory is not yet diffed"* paragraph with the `[C]` cell count and mismatch verdict (stating which values a stock `.bin` run loads vs `-direct -txt`);
  - `python3 -I tools/gate.py` (and `--full=excel_layout`) is green; Tier B check (or Tier A if a finding-derived statement is added under ADR-0027).

### Phase 2 — Corpse-collision remainders `(1)`–`(5)` and uncollapsed `objdump` audit of the 29 AI blocks
- **Owner skill:** reverser (static; `objdump`/`r2` plus at most one isolated `workspace/ghidra-<tag>` with `-Xmx3G`, no slot)
- **What:** answer items `(1)`–`(5)` of the `scol` corpse-collision backlog entry in [`docs/findings/path/0008-corpse-remainders.md`](../findings/path/0008-corpse-remainders.md) (and `tools/path.py`), and audit all 29 batch 10–12 blocks of [`monsters/ai/catalogue`](../specs/monsters/ai/catalogue.md) line by line against uncollapsed `objdump` of `Game.exe`.
- **Outputs:** `docs/findings/path/0008-corpse-remainders.md`, `tools/path.py` (with unit/regression check on kept path logs), `docs/findings/ai/{0011-batch10,0012-batch11,0013-batch12}.md` (recording the 29-block uncollapsed `objdump` audit manifest and any argument/branch corrections), `re/symbols.csv` (naming `0x00650590` and any unnamed server revival helper).
- **Done when:**
  - items `(1)`–`(4)` of [`2026-11-04-architect-reverser-scol-review-corpse-remainders.md`](../backlog/2026-11-04-architect-reverser-scol-review-corpse-remainders.md) carry instruction-anchored `[I]`/`[C]` statements, and item `(5)` prints `COR` pattern/mask in `tools/path.py` with `0` regressions on kept logs;
  - all **29** AI blocks (`20` rows + `2` boss thinks + `7` state rows) are checked instruction by instruction against uncollapsed `objdump` (register writes inside inline RNG steps included), with a kept audit table in `workspace/logs/<tag>/` and every discrepancy against `catalogue.md` recorded;
  - `python3 -I tools/gate.py` is green.

### Phase 3 — Spec fold (`drlg/collision`, `monsters/ai/catalogue`) and `0`-`W1` spec cleanup
- **Owner skill:** spec-writer (no Ghidra, no slot)
- **What:** fold Phase 2's corpse-collision answers and 29-block AI audit results into [`drlg/collision.md`](../specs/drlg/collision.md) and [`monsters/ai/catalogue.md`](../specs/monsters/ai/catalogue.md), add inline anchors to the 9 `[I]` pseudocode lines in [`anim/movement.md`](../specs/anim/movement.md) and [`anim/timing.md`](../specs/anim/timing.md), sync affected wiki pages and close [`2026-11-04-architect-reverser-scol-review-corpse-remainders.md`](../backlog/2026-11-04-architect-reverser-scol-review-corpse-remainders.md).
- **Outputs:** `docs/specs/drlg/collision.md`, `docs/specs/monsters/ai/catalogue.md`, `docs/specs/monsters/ai/README.md`, `docs/specs/anim/movement.md`, `docs/specs/anim/timing.md`, `docs/specs/quirks/README.md` (if any cited note changes), `docs/specs/README.md`, `docs/wiki/{levels,monster-ai,animation}.md` (`based_on:` dates and any affected prose), `README.md`.
- **Done when:**
  - `drlg/collision.md` § F5 states items `(1)`–`(4)` and strikes or narrows the corresponding *Open questions* bullets, closing [`2026-11-04-architect-reverser-scol-review-corpse-remainders.md`](../backlog/2026-11-04-architect-reverser-scol-review-corpse-remainders.md);
  - `monsters/ai/catalogue.md` updates its instruction-audit census (`0` of the 148 rows and 18 state rows left unread against uncollapsed instructions) and applies any argument/branch fixes found in Phase 2;
  - `python3 -I tools/gate.py` reports **`0` errors and `0` `W1` warnings across all files under `docs/specs/`** (`W4` `0` warnings, `tools/quirks.py check` `0` errors), and a **Tier A review** accepts it.

## Open questions

- Whether `patch_d2`'s `inventory.txt` differs in any cell from `d2exp`'s `inventory.bin`, or matches 100 % like `PlrMode`, `automagic`, `RarePrefix` and `RareSuffix` (settled in Phase 1).
- Whether any of the 29 batch 10–12 blocks in `monsters/ai/catalogue.md` holds an omitted or zeroed register argument (at the batches 1–9 rate of `4 / 94`, an estimate of ~1 block may need a fix; settled in Phase 2).

## Implementation log

_(lanes append dated entries as phases land: what was found, the confidence reached, surprises)_

### 2026-12-20 — Phase 1: mixed-archive inventory.bin vs inventory.txt diff (lane/a74p1, archivist)

- **Produced:** updated [`docs/tables/Inventory.md`](../tables/Inventory.md#mixed-archive-diff-d2exp-bin-vs-patch_d2-txt) (full 240-byte accounting across all 12 two-byte alignment gaps and a dedicated mixed-archive diff subsection comparing `d2exp` `inventory.bin`, `d2exp` `inventory.txt`, and `patch_d2` `inventory.txt`) and [`docs/tables/README.md`](../tables/README.md#source-and-shape) (replaced the stale *"inventory is not yet diffed"* notice with the `[C]` diff result). No change needed in `tools/excel_layouts.py` or `tools/gate/baselines/excel_layout.txt`: `LAYOUTS["inventory"]` (added in plan 0060 Phase 0) already maps all 72 compiled fields of the 240-byte record.
- **Findings (`[C]`):**
  - `python3 -I tools/excel_bin.py diff workspace/merged/data/global/excel inventory` (gate survey `excel_layout`): **32 records × 72 mapped fields = 2 304 cells, 0 unexplained mismatches, 0 explained mismatches** (`class` is the sole uncompiled `.txt` column).
  - `python3 -I tools/excel_bin.py unknown workspace/merged/data/global/excel inventory`: **12 two-byte alignment gaps** (`+0x012..+0x013`, `+0x026..+0x027`, and the ten slot tails `+0x03A..+0x03B` … `+0x0EE..+0x0EF`, 24 B total) are `0x00` in all 32 records, accounting for all 216 + 24 = 240 B × 32 records + 4 B count = 7 684 B.
  - `diff -u` between `d2exp/data/global/excel/inventory.txt` (8 849 B, sha256 `47fea576…fe67`) and `patch_d2/data/global/excel/inventory.txt` (8 843 B, sha256 `45e9e491…524c`): the **only** difference is two header names on line 1 (`gridRows` → `gridX`, `gridCols` → `gridY`, −6 B). All 33 data rows (32 records + 1 `Expansion` marker row, all 73 columns) are byte-identical.
  - Stock runs load `d2exp`'s `.bin` while `-direct -txt` compiles `patch_d2`'s `.txt` (`[I]`, `data/0001` & `data/0002`), and `run:2026-10-15-cube-saves` already confirmed the `-direct -txt` compile writes a byte-identical `inventory.bin` (`[C]`). All five mixed-archive tables in `docs/tables/README.md` are now diffed with `0` compiled-cell mismatches.
- **Confidence & surprises:** `[C]` for every data comparison; `[I]` for stock vs `-direct -txt` load paths. Surprise: `inventory` was already laid out and passing `excel_layout` since plan 0060 Phase 0, and `patch_d2` touched only the two header column names (`gridRows`/`gridCols` → `gridX`/`gridY`) without changing a single data cell; only `docs/tables/README.md` still carried the pre-0060 *"not yet diffed"* notice and `docs/tables/Inventory.md` had omitted the first two 2-byte pad gaps (`+0x012`, `+0x026`) and the `d2exp` vs `patch_d2` `.txt` comparison.
- **Gate:** `python3 -I tools/gate.py`, `python3 -I tools/gate.py --full=excel_layout`, and `python3 -I tools/gate.py --full=excel` all green (`0` errors).
