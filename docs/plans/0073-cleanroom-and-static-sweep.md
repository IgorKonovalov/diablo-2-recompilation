# 0073 — Clean-room DRLG zero-gap sweep, static doc backlog items, and final public export cut

> **Status:** approved (owner, 2026-12-19: Tier 1 + clean-room zero-gap & static doc sweep, plus final public export cut adding `net/messages` if it passes the ≤ 25 % drop bar and X6 table review)
> **Created:** 2026-12-19
> **Owner skill(s):** archivist (Phase 1), reverser (Phase 2), spec-writer (Phase 3), cleanroom (Phase 4, ADR-0032), architect (Phase 5)
> **Related ADRs:** 0001-target-toolchain-evidence-sources, 0006-docs-gate, 0009-public-documentation-site, 0023-review-tiers-and-gate-first-fixes, 0027-archivist-reader-lanes-tier-a, 0032-clean-room-implementation-test, 0035-public-export-hosting, 0038-one-command-publish-of-the-export

## TL;DR

Can a fresh clean-room implementer rebuild the DRLG slice (`S4`: outdoor, maze, warps) from the specs alone and score `0` different on the golden traces, matching the `0` already achieved on seeds (`S1`), drops (`S2`) and monster pools (`S3`)? [Plan 0064](done/0064-clean-room-test.md)'s Phase 5 re-run left `47` of `1 820` DRLG comparisons different — all tracing to `drlg/outdoor` § L5's unstated seam-opening test — alongside five open clean-room follow-up entries and two static documentation follow-ups (`UnitSetEvent`'s `+0xC4` `0x400` store and `items/inventory` § K's twelve `ItemPlaceOnGround` callers). This plan closes all **seven** static/clean-room backlog entries without touching a harness slot, re-runs clean-room slice `S4` in a fresh sandbox, and prepares the final Tier-A-reviewed public export cut once [plan 0059](0059-golden-traces.md) Phase 4 and [plan 0061](0061-message-catalogue.md) (`net/messages`) land.

## Context

- **Clean-room baseline ([plan 0064](done/0064-clean-room-test.md)):** `S1` (`0 / 62 035`), `S2` (`0 / 32 320`), `S3` (`0 / 211 140`), and `S4` (`47 / 1 820` on `drlg/outdoor` § L5, [S4-rerun](0064-cleanroom/S4-rerun.md)).
- **The seven open backlog entries taken by this plan (recounted):**
  1. [`2026-11-10-architect-archivist-cleanroom-rerun-sandboxes.md`](../backlog/archive/2026-11-10-architect-archivist-cleanroom-rerun-sandboxes.md) (`archivist`): `tools/cleanroom.py` re-run isolation and `score.sh --out` propagation.
  2. [`2026-11-10-reverser-archivist-itemtypes-equiv-walk-lead-answered.md`](../backlog/archive/2026-11-10-reverser-archivist-itemtypes-equiv-walk-lead-answered.md) (`archivist`, Tier A reader lane per ADR-0027): `docs/tables/ItemTypes.md` `Equiv1`/`Equiv2` walk rule and struck open question.
  3. [`2026-11-10-spec-writer-reverser-plan-0064-outdoor-unstated-steps.md`](../backlog/archive/2026-11-10-spec-writer-reverser-plan-0064-outdoor-unstated-steps.md) (`reverser` static → `spec-writer`): 13 static items `(a)`–`(m)` across `drlg/outdoor` and `drlg/warps` § B2.
  4. [`2026-11-10-spec-writer-reverser-monstats2rec-bound-test.md`](../backlog/archive/2026-11-10-spec-writer-reverser-monstats2rec-bound-test.md) (`reverser` static → `spec-writer`): `sub_00451FE0_MonStats2Rec` (`0x00451FE0`) range checks for `monsters/pool` D1.
  5. [`2026-11-15-architect-reverser+spec-writer-plan-0069-p1c-unitsetevent-c4-store.md`](../backlog/2026-11-15-architect-reverser+spec-writer-plan-0069-p1c-unitsetevent-c4-store.md) (`reverser` static → `spec-writer`): `sub_00553380_UnitSetEvent` (`0x005533B9`) `or dword [esi+0xC4], 0x400` store in AI findings, `re/symbols.csv`, and `monsters/ai` specs.
  6. [`2026-11-10-architect-spec-writer-plan-0064-maze-cave-specials.md`](../backlog/2026-11-10-architect-spec-writer-plan-0064-maze-cave-specials.md) (`spec-writer`): `drlg/maze` § F type-3 cave specials written in full per level (`8` to `12`).
  7. [`2026-11-16-architect-spec-writer-items-inventory-ground-placement-callers-follow-li.md`](../backlog/2026-11-16-architect-spec-writer-items-inventory-ground-placement-callers-follow-li.md) (`spec-writer`): `items/inventory` § K and `wiki/inventory` aligned with `drlg/lifecycle` § A's twelve `ItemPlaceOnGround` calls.
- **Deferred out of this plan (by owner decision 2026-12-19, Question 1 answer (a)):** the low-priority harness watches of plan 0068 (`MonItemPercent` read watch, `SkillLevelBonus` term check), the non-blocking `0054` corpse remainders, the parked `1.14d patch_d2.mpq` entry, and the four optional owner-play entries.
- **Resources & budget:** zero harness slots; at most one headless Ghidra (`-Xmx3G`) during Phase 2 (respecting the machine cap of ≤ 2 headless Ghidra and ≤ 2 static reverser lanes across `0061` and `0073`); clean-room and trace scoring under `MemoryMax=4G` where large sets are replayed.

## Phases

### Phase 1 — Clean-room sandbox isolation and `ItemTypes` `Equiv` walk
- **Owner skill:** archivist (no Ghidra, no slot)
- **What:** fix `tools/cleanroom.py` so re-runs never see an earlier implementer's code or write `score.sh` logs to the wrong path, and carry the `Equiv1`/`Equiv2` walk finding into `docs/tables/ItemTypes.md`.
- **Outputs:** `tools/cleanroom.py`, `tools/test_cleanroom.py`, `docs/plans/0064-cleanroom/brief.md` (if the template lives there or in `cleanroom.py`), `docs/tables/ItemTypes.md`; closes backlog entries (1) and (2).
- **Done when:**
  - `cleanroom.py make SLICE --force` refuses when non-sandbox files (implementer code, candidates, score logs) exist in the target directory unless `--keep-code` (or a clean re-run flag) is passed, and the generated brief states that a re-run takes a fresh directory;
  - `cleanroom.py make --out DIR` writes `--out DIR` into the generated `score.sh`, covered by unit tests in `tools/test_cleanroom.py`;
  - `docs/tables/ItemTypes.md` links `items/0001` § Plan 0064 and `items/tc` § K from `Equiv1`/`Equiv2` (depth-first walk at load, `Equiv1 ≤ 0` skipping `Equiv2`, depth bound 124, no visited set, bit 0 set in every row, stock table acyclic with longest chain 4 `[C]`) and strikes its open question;
  - `python3 -I tools/gate.py` is green, and a **Tier A review** (ADR-0027: archivist reader lane) accepts it.

### Phase 2 — Static readings: `drlg/outdoor` & `drlg/warps` (`(a)`–`(m)`), `MonStats2Rec`, and `UnitSetEvent`
- **Owner skill:** reverser (static; one isolated Ghidra project copy `workspace/ghidra-<tag>` with `-Xmx3G`, no slot)
- **What:** read and anchor the 13 unstated outdoor and warps steps `(a)`–`(m)`, `sub_00451FE0_MonStats2Rec`'s range checks, and `sub_00553380_UnitSetEvent`'s `+0xC4` `0x400` store.
- **Outputs:** `docs/findings/drlg/0008-outdoor.md`, `docs/findings/drlg/0007-warps.md`, `docs/findings/monsters/0001-level-pool.md`, `docs/findings/ai/{0001,0002,0011,0012,0013}-*.md` (where `UnitSetEvent` is cited), `re/symbols.csv`; closes backlog entries (3) and (4) and annotates the reverser half of (5).
- **Done when:**
  - all 13 items `(a)`–`(m)` of entry (3) (`BorderSubFits`/`BorderSubStamp` layers, sub-index 63, covered cells, wildcard compare, `N ≤ 0` test, variant-0 wall+floor precedence; `BarricadeSubMatch` no seam-opening test `[C]` separated by level 111 map seed 3101's 2 376 vs 2 361 draws; `BarricadeSubDefMap` main-48 subs 30/31; `BarricadeGates` & `BarricadePrisons` edges and scan order; `OutKurastLevel` / `OutFillRandom` / `PlaceRandom` bounds, width, pad and sides; `A1BridgePlace` beside-cells and `A1BridgeFind` rows past `ch − 1`; `OutVertsToCells` equal-vertex survivor; `g_LinkOutdoorFlags` rows 6–14 zeros printed; `LevelAdjInsert` before-head walk; `LinkAnchor` `dir` and second Outer Steppes pick in `drlg/0007`) carry anchored `[I]`/`[C]` statements;
  - `sub_00451FE0_MonStats2Rec` (`0x00451FE0`) has its signed class and `MonStatsEx` (`+0x18`) range tests and stride return stated `[I]` in `monsters/0001`;
  - `sub_00553380_UnitSetEvent` (`0x005533B9`) `or dword [esi+0xC4], 0x400` is stated in the citing AI findings (`0001`, `0002`, `0011`, `0012`, `0013`) and its second reader is noted in `re/symbols.csv`;
  - `python3 -I tools/gate.py` is green, and a Tier B lane check (or Tier A if an audit falls due) accepts it.

### Phase 3 — Spec and wiki updates
- **Owner skill:** spec-writer (no Ghidra, no slot)
- **What:** fold Phase 2's findings and the two open spec-writer entries (`drlg/maze` § F cave specials and `items/inventory` § K ground-placement callers) into the specs, `quirks`, `docs/specs/README.md`, `docs/wiki/`, and `README.md`.
- **Outputs:** `docs/specs/drlg/outdoor.md`, `docs/specs/drlg/warps.md`, `docs/specs/drlg/maze.md`, `docs/specs/monsters/pool.md`, `docs/specs/monsters/ai/{README,machinery,catalogue}.md` (where `UnitSetEvent` calls are stated), `docs/specs/items/inventory.md`, `docs/specs/quirks/README.md` (if a cited note changes), `docs/specs/README.md`, affected `docs/wiki/*.md` pages (with `based_on:` synced), `README.md`; closes backlog entries (5), (6) and (7).
- **Done when:**
  - every Phase 2 statement reaches its spec section and its corresponding *Open questions* bullet in `drlg/outdoor.md` is struck or narrowed;
  - `drlg/maze.md` § F writes type 3's specials in full and in order for levels `8` to `12`, splitting `[C]` and `[I]` honestly per `drlg/0006` § 6 and the v1 maze logs;
  - `items/inventory.md` § K and `wiki/inventory.md` list all twelve direct `ItemPlaceOnGround` calls in eleven functions (`[C]` by scan, what each drops `[I]`, matching `drlg/lifecycle.md` § A);
  - `python3 -I tools/quirks.py check` and `python3 -I tools/gate.py` are green (`0` errors, `W4` `0` warnings), and a **Tier A review** accepts it.

### Phase 4 — Clean-room slice `S4` re-run
- **Owner skill:** cleanroom (outside the four lane skills per [ADR-0032](../adrs/0032-clean-room-implementation-test.md); orchestrated into a fresh sandbox, no Ghidra, no slot)
- **Prerequisites:** Phase 1 (`cleanroom.py`) and Phase 3 (`drlg/outdoor`, `drlg/warps`, `drlg/maze`) merged; `workspace/golden-v1-full.jsonl` present (or regenerated by `tools/golden.py emit`).
- **What:** generate a fresh `S4` sandbox (`workspace/cleanroom/S4r2`) via `tools/cleanroom.py make S4 --out workspace/cleanroom/S4r2`, run a fresh clean-room agent reading only that sandbox's specs to implement `S4`, score its first pass and any spec-gap diagnosis against the `384` DRLG golden cases (`1 820` fields), and commit the gap ledger in `docs/plans/0064-cleanroom/S4-rerun2.md`.
- **Outputs:** `docs/plans/0064-cleanroom/S4-rerun2.md`, `docs/specs/conformance/README.md` (and `docs/specs/README.md` `conformance` row) updated if the `47 / 1 820` score moves to `0 / 1 820`. (Sandbox code stays in gitignored `workspace/cleanroom/S4r2/` per ADR-0032.)
- **Done when:** the first-pass score and any remaining gap are recorded in `S4-rerun2.md`, `tools/gate.py` is green, and a **Tier A review** accepts any spec/conformance update and the ledger.

### Phase 5 — Final public export cut and project wrap-up
- **Owner skill:** architect (with `spec-writer` only if a new page needs an export-readiness reword; no Ghidra, no slot)
- **Prerequisites:** [plan 0059](0059-golden-traces.md) Phase 4 closed, [plan 0061](0061-message-catalogue.md) (`net/messages` spec + wiki) closed, and Phases 1–4 above merged.
- **What:** trial-cut `net/messages` (spec + wiki) alongside all updated pages (`0065`·P3, `0059`·P4, `0073`·P3–P4) with `tools/export_build.py` and `tools/export_check.py`; if `net/messages` passes the `≤ 25 %` word-drop bar and its opcode tables pass a Tier A X6 table review (`table` lines in `docs/export/manifest.txt`, no raw image addresses or symbol leaks), add the new pages to `docs/export/manifest.txt` and `docs/export/reviewed-pages.txt`, refresh `README.md` to reflect all closed plans and `49 / 49` reviewed specs, and verify a clean dry build ready for the owner's `tools/export_publish.py --push`.
- **Outputs:** `docs/export/manifest.txt`, `docs/export/reviewed-pages.txt`, `README.md`, this plan moved to `docs/plans/done/`.
- **Done when:** `tools/export_build.py` and `tools/export_check.py --repo workspace/export-repo/` report `0` failures, every newly added page or X6 `table` line has passed a **Tier A redaction review**, `python3 -I tools/gate.py --full` is green, and `README.md` shows `49 / 49` reviewed research-map rows and `0` open plans.

## Open questions

- Whether any of `drlg/outdoor`'s 13 static items `(a)`–`(m)` exposes a subtle edge that keeps a handful of `S4` golden fields nonzero on the first clean-room pass: Phase 4 measures it directly and records any remainder in `S4-rerun2.md`.
- Whether `docs/specs/net/messages.md`'s opcode tables require `table` lines in `docs/export/manifest.txt` (rule X6 triggers past 20 body rows) and stay within the `25 %` simplifier drop bar: tested and ruled at Phase 5's Tier A redaction review.

## Implementation log

_(lanes append dated entries as phases land: what was found, the confidence reached, surprises)_

- **2026-12-19 — Drafted and approved (architect, `lane/p73`, owner Q1–Q4 rulings).** Scope set by the owner's four decisions on 2026-12-19: (1) target Tier 1 (`0059`·P4, `0061`·P1–P4) plus this clean-room zero-gap and static doc sweep; (2) `0061` Phase 2 uses single-client slot 1 gdb capture only; (3) Phase 5 adds `net/messages` (wiki + spec) to `docs/export/manifest.txt` if it clears the `≤ 25 %` drop bar and X6 table review, preparing a final Tier-A-reviewed export cut; (4) pruned the 28 merged `lane/*` branches and started execution immediately (`0059`·P4 and `0061`·P1.1 first; `0073`·P1 and P2 slot into free non-Ghidra / single-Ghidra capacity alongside `0061`).

### 2026-12-19 — Phase 1: cleanroom.py isolation and ItemTypes Equiv walk (lane/a73p1, archivist)

- **Clean-room sandbox isolation (`tools/cleanroom.py`, `tools/test_cleanroom.py`, `docs/plans/0064-cleanroom/brief.md`):**
  - `cleanroom.py make` now refuses when the target directory holds any non-sandbox entry (implementer code, candidates, `score-log.jsonl`, unknown subdirectories, or modified git refs/index inside `.git`) unless `--keep-code` is explicitly passed alongside `--force`; a pristine sandbox still rebuilds cleanly under `--force`.
  - When `make --out DIR` targets a directory other than the default `workspace/cleanroom/<SLICE>`, the generated `score.sh` now passes `--out <abs-DIR>` to `cleanroom.py score` so candidate runs score and log inside `DIR`.
  - Updated `docs/plans/0064-cleanroom/brief.md` (and `tools/cleanroom.py` usage notes) to state explicitly that a re-run must use a fresh `--out <DIR>` directory and stop without reading any pre-existing code, candidate or score log.
  - Extended `cleanroom.py audit` to read `tool_calls`-shaped JSONL transcripts (`run_command`, `read_file`, `write_file`, `edit_file`, `grep_search`, `find_by_name`, `list_dir`, both plain and JSON-quoted string args) alongside `tool_use` transcripts, with a strictly scoped step-output leaf read exemption.
  - Added unit tests in `tools/test_cleanroom.py` covering pristine `--force`, dirty `--force` refusal (code, candidates, score logs, subdirectories, sandbox git commits, and pre-populated `--out` directories), `--force --keep-code` preservation, `score.sh --out` propagation, `tool_calls` transcript auditing, and sibling-path leak checks (`22` tests, all green). Closed [`2026-11-10-architect-archivist-cleanroom-rerun-sandboxes.md`](../backlog/archive/2026-11-10-architect-archivist-cleanroom-rerun-sandboxes.md).
- **`ItemTypes` `Equiv1`/`Equiv2` walk (`docs/tables/ItemTypes.md`, `docs/tables/README.md`):**
  - Added [ItemTypes § Equiv1 and Equiv2 — the equivalence matrix](../tables/ItemTypes.md#equiv1-and-equiv2--the-equivalence-matrix-plan-0064) (linked from the `Equiv1`/`Equiv2` column rows, doc status line, and `docs/tables/README.md`), stating the load-time `n × n` bit-matrix builder (`ITEMS_LoadItemTypes`, `sub_00638CD0_ItemTypeIsOf`), `[C]` blank `Equiv` cells storing record `0` (`data/0004`), `[I]` bit `0` set in every row, `[I]` depth-first LIFO walk with `Equiv1 ≤ 0` skipping `Equiv2`, depth bound `124` and no visited set (including both one-parent/`Equiv1` loader-hang and two-parent `Equiv2` depth-bound cycle cases), `[C]` full-table verification over all 103 records of stock `itemtypes.bin` (`0` rows with `Equiv1 ≤ 0` and `Equiv2 ≠ 0`, `0` negative words, acyclic, longest chain `4` edges across six 4-edge paths), and links to [items/0001 § Plan 0064](../findings/items/0001-tc-resolution.md#plan-0064-2026-11-10-the-item-type-test-and-its-equiv-matrix) and [items/tc § K](../specs/items/tc.md#k-the-item-type-test--items_istype-and-items_unitistype).
  - Struck the answered open question in [ItemTypes § Open questions](../tables/ItemTypes.md#open-questions) and verified no other `docs/tables/*.md` doc repeats that open question. Closed [`2026-11-10-reverser-archivist-itemtypes-equiv-walk-lead-answered.md`](../backlog/archive/2026-11-10-reverser-archivist-itemtypes-equiv-walk-lead-answered.md).
- **Surprises:** none.

### 2026-12-19 — Phase 2: outdoor/warps (a)–(m), MonStats2Rec, and UnitSetEvent (lane/r73p2, reverser)

- **`drlg/outdoor` & `drlg/warps` items `(a)`–`(m)`** ([2026-11-10-spec-writer-reverser-plan-0064-outdoor-unstated-steps.md](../backlog/archive/2026-11-10-spec-writer-reverser-plan-0064-outdoor-unstated-steps.md), closed): batch-decompiled (`-Xmx3G` headless Ghidra) and verified in `objdump` / `r2` across [drlg/0008-outdoor.md](../findings/drlg/0008-outdoor.md) (`§ Plan 0073 Phase 2` + `§ 16.3` `0, 0` rows 6–14 + `§ 3` / `§ 10` inline updates) and [drlg/0007-warps.md](../findings/drlg/0007-warps.md) (`§ Plan 0073 Phase 2`), with single-branch separations recorded by `tools/outdoor_s4_controls.py` (`workspace/logs/r73p2/s4-controls.txt`, [drlg/experiments.md](../findings/drlg/experiments.md#run2026-10-15-drlg-outdoor)). Key surprise on `(b)` (`BarricadeSubMatch` `0x0067E080`): it skips `OutCellNotOpening` **only** on wildcard `−5` (`(48, 31)`, returning `1` at `0x0067E09B`–`0x0067E0A8`, `[C]` separated on 10 / 522 windows including level 111 seed 3101 `2 376 → 2 361` draws) and **still calls** `OutCellNotOpening` at `0x0067E0C0` on non-wildcard cells (`[I]`, `0 / 522` and `0 / 91` separated). Key insight on `(e)` (`A1BridgePlace` `0x0067FD20`): `(O.flags & 4) == 0` tests `OutCellFree(x − 1, y)` and `OutCellFree(x + 2, y)` (`[I]`), whereas `(O.flags & 4) ≠ 0` (the east-edge river at `x = cw − 2`, where `x + 2 = cw`) tests `OutCellFree(x − 1, y)` only (`[C]`, separated on 2 / 522 level-6 windows).
- **`sub_00451FE0_MonStats2Rec`** ([2026-11-10-spec-writer-reverser-monstats2rec-bound-test.md](../backlog/archive/2026-11-10-spec-writer-reverser-monstats2rec-bound-test.md), closed): documented in [monsters/0001-level-pool.md](../findings/monsters/0001-level-pool.md) (`§ Plan 0073 Phase 2` & `§ 4`): signed `classId < 0 || classId ≥ [g_pDataTables+0xA80]`, signed `movsx` `MonStatsEx` (`+0x18`) `i2 < 0 || i2 ≥ [g_pDataTables+0xA98]`, and direct `0x134·i2 + [g_pDataTables+0xA90]` return with no post-add null check `[I]` (`MonStatsEx` `0..603` across `734` `monstats.bin` records vs `609` `monstats2.bin` records `[C]`).
- **`sub_00553380_UnitSetEvent` `+0xC4 |= 0x400` store** ([2026-11-15-architect-reverser+spec-writer-plan-0069-p1c-unitsetevent-c4-store.md](../backlog/2026-11-15-architect-reverser+spec-writer-plan-0069-p1c-unitsetevent-c4-store.md), annotated and left `open` for Phase 3 `spec-writer`): verified `or dword [esi+0xC4], 0x400` at `0x005533B9` (`[C]`, corroborated by R32 decision 1310 of `run:2026-11-03-ai-3`, `0x0302200B → 0x0302240B`; null-unit assert, `+0x6E`, `+0x70`, and `UnitMarkUpdated` `[I]`), updated all citing AI findings (`ai/0001` § 5, `ai/0002` § 2.5, `ai/0011` § 2.9, `ai/0012` § 2.9, `ai/0013` § 2.1, § 2.3 R54 & R58, and `## Open questions`), synced `items/0008-cube.md`, and updated `re/symbols.csv` (`0x00553380`).
