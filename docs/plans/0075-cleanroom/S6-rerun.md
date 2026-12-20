# Clean-Room Conformance Ledger — Set v2 Slice `S6` (`ai.`, fresh re-run `S6r`)

- **Sandbox:** `workspace/cleanroom/S6r/`
- **Cases:** `27,601` observed `ai` cases (`16,237` `first`, `11,364` `block`, `334` with skill use; `59` distinct `MonAi` table rows + `4` state rows in `block` mode, `23` distinct `MonAi` rows in `first` mode; all `alt = 0`)
- **Fields compared:** `123,386`

## Score Progression

| Run | Phase | `fields_compared` | `fields_different` | `cases_missing` | `candidate_sha256` | Exit |
|---:|---|---:|---:|---:|---|---:|
| 1 | First pass | 123,386 | 64 | 0 | `fd22f57ba9f9bb5d` | 1 |
| 2 | After `R14` `Ring` stack-slot encoding fix | 123,386 | 28 | 0 | `5ab1267ec13827b2` | 1 |
| 3 | Final (after `R73` `Ovr` 32-bit stack-dword fix) | 123,386 | 0 | 0 | `fcb835cfcab71aa4` | 0 |

## Per-Field Breakdown

| Field | Compared | Run 1 Different | Final (Run 3) Different |
|---|---:|---:|---:|
| `ai.decision.call_count` | 11,364 | 0 | 0 |
| `ai.decision.calls` | 11,364 | 64 | 0 |
| `ai.decision.end_c4` | 11,364 | 0 | 0 |
| `ai.decision.end_ctl` | 11,364 | 0 | 0 |
| `ai.decision.end_seed` | 11,364 | 0 | 0 |
| `ai.decision.skills_used` | 11,364 | 0 | 0 |
| `ai.first.action` | 27,601 | 0 | 0 |
| `ai.first.seed` | 27,601 | 0 | 0 |
| **Total** | **123,386** | **64** | **0** |

## Gap Table

| ID | Found | Class | Affected | Description & Resolution |
|---|---|---|---|---|
| G1 | first pass (pre-Run 1) | Format doc defect (`golden-trace.md` § Case) | `R4`, `R21`, `R37` (`first` mode); `R3`, `R4`, `R11`, `R14`, `R70` (`block` mode) | `docs/formats/golden-trace.md` line 73 describes `inputs.mon_flags` as ``(`MonData+0x16` byte)``, whereas in `cases.jsonl` `mon_flags` holds `MonsterData+0x54` (the byte tested by `AiMonState3or19`: `val in {3, 19}`), confirmed by cross-checking `mon_flags` against `St3or19` oracle returns in `R4`/`R70` (`mon_flags == 3 -> 1`) and values `{3, 19}` in `first` cases. Resolved during first-pass implementation before Run 1; no Run 1 diffs. |
| G2 | Run 1 → Run 2 | Spec/format cross-reference omission + implementer miss | `R14` `QuillRat` step 5 `Ring` (`36` cases in `ai.decision.calls`) | `docs/specs/monsters/ai/catalogue.md` § R14a explicitly notes that `mov byte [ebp+8]` overwrites only the low byte of the target pointer's stack slot so the upper 24 bits of `t` remain in the 32-bit stack word passed to `MonAiWanderRing` (which reads `r & 0xFF`). On first pass we emitted the plain integer `r` (`3`), whereas the golden trace encodes `(t & ~0xFF) | r` as interior target pointer `[-3, r]` (`golden-trace.md` § AI cases does not explicitly mention this `R14` `Ring` encoding). Fixed from spec re-read (`catalogue.md` § R14a) + Run 1 diff confirmation (`[-3, r]`); resolved `36` of `64` diffs in Run 2. |
| G3 | Run 2 → Run 3 | Format/spec omission (dead upper 24 bits of `u8` stack arg) | `R73` `AbyssKnight` step 7 `Ovr(2, 0, byte)` (`28` cases in `ai.decision.calls`) | `docs/specs/monsters/ai/catalogue.md` § R73 step 7 writes `Ovr(2, 0, 6 + (new low & 1))` and § R73a cites `and al,1; add al,6` (8-bit `al` arithmetic leaving `eax[31:8] = seed.low & 0xFFFFFF00` intact when `push eax` passes the `u8` parameter on x86). Neither `catalogue.md` nor `golden-trace.md` states that `ai.decision.calls` records the full signed 32-bit stack dword `s32((seed.low & 0xFFFFFF00) | (6 + (seed.low & 1)))` rather than the `u8` value `6..7` consumed by `MonAiPathOverride`. Fixed from spec re-read (`catalogue.md` § R73a `and al,1; add al,6`) + Run 2 diff confirmation; resolved all remaining `28` diffs in Run 3 (`0` different). |
| G4 | first pass (pre-Run 1) | Spec-reading note (no diff) | `R23` `Vulture` step 3 | `docs/specs/monsters/ai/catalogue.md` § R23 step 3 writes `if fly = 0 and MonsterOwner(U) = 0 and far and Range(100) < 60`: short-circuit evaluation order (`MonsterOwner(U)` before `far`) is exact as written (confirmed on `R23` cases with `far == False` still invoking `MonsterOwner(U)`). No diff. |

## Files Created Inside Sandbox

All created files live strictly under `workspace/cleanroom/S6r/`:

- `workspace/cleanroom/S6r/engine.py` — RNG (`RngSeed` with self-test against `docs/specs/rng/README.md` worked example), `monstats.bin` / `skills.bin` loader (`GameTables`), `0..141` action-code constants, symbolic pointer / tagged-word decoders (including `0x7FFFFFFF` sentinel handling in `out_blocks`), and `BlockCtx` / `FirstCtx` evaluators.
- `workspace/cleanroom/S6r/thinks_block.py` — Clean-room implementations of all `63` distinct `block`-mode thinks (`59` `MonAi` table rows + `4` state rows `S10`, `S11`, `S12`, `S16`).
- `workspace/cleanroom/S6r/thinks_first.py` — Clean-room implementations of all `23` distinct `first`-mode thinks (`R2, R4, R6, R9, R13, R20, R21, R22, R28, R29, R30, R34, R35, R37, R39, R61, R64, R67, R71, R73, R89, R113, R125`).
- `workspace/cleanroom/S6r/eval_s6.py` — Driver with pre-score self-checks (RNG worked example, oracle count, pre/post `ctl` agreement, `skills_used` count) that reads `cases.jsonl` and writes `candidate.jsonl`.
- `workspace/cleanroom/S6r/candidate.jsonl` — Final passing candidate outputs for all `27,601` cases (`sha256` prefix `fcb835cfcab71aa4`).
- `workspace/cleanroom/S6r/score-log.jsonl` — Appended by `./score.sh` across Runs 1–3.
- `workspace/cleanroom/S6r/LEDGER.md` — Source ledger copied here.

## Isolation Confirmation

All file reads, inspections, writes, and command executions were performed strictly inside `workspace/cleanroom/S6r/` (plus invoking `./score.sh` inside the sandbox and standard system Python/CLI tools). No files outside `workspace/cleanroom/S6r/` were read, listed, grepped, or accessed.

## Architect Triage (Phase 5)

Fresh re-run `S6r` passed `cleanroom.py audit: clean` over 79 tool calls and achieved **123,322 / 123,386 (`99.948%`)** on Run 1 with **`0` behavioral simulation diffs** across all `27,601` cases (`ai.first.action`, `ai.first.seed`, `ai.decision.call_count`, `ai.decision.end_c4`, `ai.decision.end_ctl`, `ai.decision.end_seed`, and `ai.decision.skills_used` all scored `0` different on Run 1), reaching **123,386 / 123,386 (`100.000%`, `0` different)** on Run 3. All `64` Run 1 diffs were strictly two compiler stack-slot upper-byte preservation encodings compared verbatim in `ai.decision.calls` (`G2` and `G3`, neither affecting game behavior). No further clean-room re-run is required.

| ID | Classification | Owning file | Fix status |
|---|---|---|---|
| G1 | `spec defect (format)` | [`docs/formats/golden-trace.md`](../../formats/golden-trace.md#case) | Fixed in Phase 5 (`lane/s75p5`): clarified line 73 `inputs.mon_flags` holds `MonsterData+0x54` (tested by `AiMonState3or19`: `{3, 19}`), not `MonData+0x16`. |
| G2 | `spec defect (format)` | [`docs/formats/golden-trace.md`](../../formats/golden-trace.md#ai-cases) | Fixed in Phase 5 (`lane/s75p5`): documented `64 Ring` (`R14`) compiler low-byte overwrite of target pointer stack slot `t` encoding as `[-3, r]` under `Per-callee args tuple schema`. |
| G3 | `spec defect (format)` | [`docs/formats/golden-trace.md`](../../formats/golden-trace.md#ai-cases) | Fixed in Phase 5 (`lane/s75p5`): documented `63 Ovr` (`R73` step 7) dead upper 24 bits of the 32-bit stack dword `s32((seed.low & 0xFFFFFF00) | (6 + (seed.low & 1)))` from `and al, 1; add al, 6` under `Per-callee args tuple schema`. |
| G4 | `spec-reading note` | [`docs/specs/monsters/ai/catalogue.md`](../../specs/monsters/ai/catalogue.md) (§ R23) | No diff; `R23` step 3 short-circuit order is exact as written. |
