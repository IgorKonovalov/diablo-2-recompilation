# Plan 0073 Phase 4 clean-room re-run: S4 (DRLG)

- **Slice:** S4, DRLG: `drlg.maze.*` and `drlg.outdoor.*` (384 observed cases: 50 maze, 334 outdoor)
- **Date:** 2026-12-19
- **Sandbox:** `workspace/cleanroom/S4r2/` (fresh sandbox built after plan 0073 Phases 1–3; implementation in `impl/`, Python)
- **Transcript isolation audit:** `cleanroom.py audit` read `55` tool calls against allow-list `workspace/cleanroom/S4r2` (`0` `--allow` exceptions): **`audit: clean`**
- **Runs of `score.sh`:** 1
- **First pass (run 1 = final):** `cleanroom: slice S4 run 1 (first pass): 1820 fields compared, 0 different, 0 cases missing`

  ```text
  384 cases in the set, 1820 fields compared
    drlg.maze.room_count                     50 compared      0 different
    drlg.maze.rooms_digest                   50 compared      0 different
    drlg.maze.seed_after                     50 compared      0 different
    drlg.outdoor.preset_count               334 compared      0 different
    drlg.outdoor.presets_digest             334 compared      0 different
    drlg.outdoor.room_count                 334 compared      0 different
    drlg.outdoor.rooms_digest               334 compared      0 different
    drlg.outdoor.seed_after                 334 compared      0 different
  golden: pass
  cleanroom: slice S4 run 1 (first pass): 1820 fields compared, 0 different, 0 cases missing
  ```

- **Verbatim `score-log.jsonl`:**

  ```json
  {"candidate_sha256": "db1487850d31b147", "cases_missing": 0, "exit": 0, "fields_compared": 1820, "fields_different": 0, "run": 1, "time": "2026-12-19T22:21:52Z"}
  ```

Across the four chain slices of [ADR-0032](../../adrs/0032-clean-room-implementation-test.md), fresh clean-room implementers working from the specs alone now score **`0` different on the first pass** on every slice: `S1` seeds (`0 / 62 035`), `S2` drops (`0 / 32 320`), `S3` monster pools (`0 / 211 140`), and `S4` DRLG (`0 / 1 820`, down from `381` in [S4](S4.md) and `47` in [S4-rerun](S4-rerun.md)).

Nothing required blind guessing and no post-Run-1 iteration was performed. All plan 0073 Phases 2–3 outdoor, warps, and maze additions (border-stamp layer 0, wall-over-floor `else if` precedence, wildcard `Def 0` + `OutCellNotOpening`, replacement `sub 63` no-op and `OutCellCover`, Act V `BarricadeSubMatch` wildcard `−5` skipping `OutCellNotOpening` and `(48, 30)` / `(48, 31)` preservation, gate ascending scans, prison fallback draws, Kurast `cw · ch` shuffle and `pad = 0`, `A1BridgePlace` `(O.flags & 4)` skip, `LinkAnchor` keeping `dir = −1`, `g_LinkOutdoorFlags` zero `not1`/`not2`, and type-3 cave specials `8`–`12` in full) were read directly from the specs. The five rows below record minor wording friction resolved before Run 1 from the specs' own cross-references and worked examples:

| # | Slice | Case kind | Field or spec section | What was missing or ambiguous | What you guessed | Pass | Triage (0073 P4 close) |
|---|---|---|---|---|---|---|---|
| 1 | S4 | observed drlg outdoor | `drlg/outdoor.md` § E2 (`OutBorderBuild`, seam mid-cell `len`) | `E2` writes `m ← min(v, n) + (len · \|d\|) ÷ 2 ; the segment's mid cell` without defining inline whether `len` is the coordinate span `\|n.x − v.x\| + \|n.y − v.y\|` or the inclusive cell count `\|n − v\| + 1` of the segment `v … n` (which differ on even-cell edges). | Resolved before Run 1 via Worked example 2 (level 45, 4 × 4 cells, W seam `(0, 3) → (0, 0)` placing `373` at `(0, 1)` and `372` at `(0, 2)`), which pins `len = \|n.x − v.x\| + \|n.y − v.y\|`. | pass 1 (`0` diff) | no defect: Worked example 2 in the same spec pins `len` to the vertex coordinate span; no entry |
| 2 | S4 | observed drlg outdoor | `formats/golden-trace.md` § Case vs § Fields (`drlg.outdoor.seed_after`) | `golden-trace.md` § Case (`drlg`) says `"an outdoor window is the generator from OD0 to the end of OutdoorRoomsCreate"`, while § Fields defines `drlg.outdoor.seed_after` as `"the level seed after the outdoor window (OD1)"` and `OutdoorRoomsCreate` advances `L.seed` when creating preset instances and rooms. | Resolved before Run 1 via `conformance/README.md` (`drlg/outdoor § A, the window`) and `drlg/outdoor.md` § A1 + Worked example 5 (levels 82 and 110 having `0` draws and `Seed out == Seed in`), confirming `seed_after` is taken at `OD1` while `presets_digest` and `rooms_digest` reflect `OutdoorRoomsCreate`. | pass 1 (`0` diff) | no defect: `golden-trace.md` § Fields and `conformance/README.md` both tie `seed_after` explicitly to `OD1` (`drlg/outdoor § A`); no entry |
| 3 | S4 | observed drlg outdoor | `drlg/outdoor.md` § H3 (`A1RiverColumnClear`) | `H3` states `"A1RiverColumnClear(x): no cliff bit (bit 1) in columns x and x + 1"`, using 0-based bit numbering (`bit 1`) whereas the rest of `drlg/outdoor.md` refers to cell flags by hex mask (`0x1`, `0x2`, `0x80`, `0x100`, `0x200`, `0x400`). | Cross-referenced `drlg/outdoor.md` § B (`0x2 \| typed (cliff) seam or border \| Act I river test`), confirming bit 1 means mask `0x2` (`1 << 1`), not `0x1`. | pass 1 (`0` diff) | no defect: 0-based bit 1 is `0x2`, matching § B's `0x2` cliff row ("Act I river test"); no entry |
| 4 | S4 | observed drlg outdoor | `drlg/outdoor.md` § H6d (`A1PathSearch` / `Backtrack`) | (a) When `root` (`row = 0`, `ptr = 3`, `tried = 2`) backtracks after its fourth try, `Backtrack` increments `root.ptr` to `4` and indexes `g_A1SearchTurns[0][4]` before `if n = root: return none`; in a bounds-checked nested `4 × 4` array `[0][4]` is out-of-bounds even though `root.dir` is unused after return. (b) `H6d` writes the trivial path (`\|s − t\| ≤ 1`) as `return [s, t]` while non-trivial paths return `node, …, root ; head = target end` (`[t, …, s]`). | (a) Flattened `g_A1SearchTurns` to `u8[16]` (`4 · row + ptr`, matching C's flat `u8[4][4]` layout noted by `"The root's ptr reaches 4 only after its last try"`). (b) Returned target-first `[(tx, ty), (sx, sy)]` to match `H6e`; for `S4` outputs both orders mark the same `0x80` cells and make `1` jitter draw. | pass 1 (`0` diff) | no defect: § H6d explicitly notes `"The root's ptr reaches 4 only after its last try"`, and both trivial-path orders give identical `S4` outputs; no entry |
| 5 | S4 | observed drlg outdoor | `drlg/outdoor.md` § K1 (`MesaFills`) | `K1` writes `PlaceRandom(a); PlaceRandom(a + 1) ×2; (a + 2) ×2; (a + 3) ×2; if L.id = 105: PlaceRandom(822); (a + 4) ×4` on one semicolon-separated line, where a quick skim must check whether `; (a + 4) ×4` is inside or after `if L.id = 105:`. | Resolved before Run 1 from the contiguous `Def` block stride (`g_A4MesaBase = 812, 817, 823` → `a + 4 = 816, 821, 827`) and Worked example 5 (level 104, `3 953` draws): `(a + 4) ×4` is unconditional on levels 104–106. | pass 1 (`0` diff) | no defect: one-line `if C: stmt` binds to the single clause before `;` (`pseudocode-conventions.md`), corroborated by `g_A4MesaBase` and Worked example 5; no entry |
