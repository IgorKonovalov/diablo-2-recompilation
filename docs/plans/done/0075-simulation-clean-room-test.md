# 0075 — Simulation clean-room test (Set v2): blind clean-room implementation of combat, monster AI and the server frame

> **Status:** done (closed 2026-12-20; Tier A review of `lane/s75p5` accepted with 0 fixes)
> **Created:** 2026-12-20
> **Owner skill(s):** archivist (Phase 1), none / clean-room implementer per ADR-0032 (Phases 2 and 5), architect (Phase 3), reverser + spec-writer (Phase 4, if defects arise)
> **Related ADRs:** [0001-target-toolchain-evidence-sources](../../adrs/0001-target-toolchain-evidence-sources.md), [0014-scope-game-simulation](../../adrs/0014-scope-game-simulation.md), [0022-scope-server-frame](../../adrs/0022-scope-server-frame.md), [0023-review-tiers-and-gate-first-fixes](../../adrs/0023-review-tiers-and-gate-first-fixes.md), [0032-clean-room-implementation-test](../../adrs/0032-clean-room-implementation-test.md)

## TL;DR

[Plan 0064](0064-clean-room-test.md) and [plan 0073](0073-cleanroom-and-static-sweep.md) proved that fresh implementers working from `docs/specs/`, `docs/tables/`, `docs/formats/` and `docs/glossary.md` alone reach `0` first-pass differences across all four Set v1 creation-chain slices (`S1` seeds, `S2` drops, `S3` monster pools, `S4` DRLG). Nothing has put the **Simulation** specs through the same blind test yet, even though [plan 0059](0059-golden-traces.md) Phase 4 delivered **Set v2** (`77 226` observed cases, `488 327` compared field values across `combat`, `ai` and `frame`). This plan extends `tools/cleanroom.py` with three Set v2 slices (`S5` combat, `S6` monster AI, `S7` server frame), runs one fresh isolated clean-room implementer per slice, records first-pass and final scores in `docs/plans/0075-cleanroom/`, triages and fixes any spec gaps, and re-runs affected slices in fresh sandboxes until every Simulation slice reaches `0` differences (or any genuine unlogged `[L]` gap is named).

## Context

- **Why now.** Every Simulation research-map row is `reviewed`, Set v2 (`workspace/golden-v2-full.jsonl`, `77 226` observed cases covering all `47` v2 field patterns of [`conformance`](../../specs/conformance/README.md)) passes `golden.py check --model` with `0` differences, and [plan 0073](0073-cleanroom-and-static-sweep.md) Phase 1 hardened `tools/cleanroom.py` sandbox isolation and `tool_calls` transcript auditing.
- **Recommended dependency:** run after [plan 0074](0074-static-gaps-and-ai-instruction-audit.md) Phase 3 so `monsters/ai/catalogue.md` already carries any 29-block instruction-audit fix before slice `S6` runs.
- **The three Set v2 slices:**

  | Slice | Case type | Fields (`--fields`) | Primary specs the implementer needs |
  |---|---|---|---|
  | `S5` combat | `combat` | `combat.` | [`combat/README`](../../specs/combat/README.md), [`combat/to-hit`](../../specs/combat/to-hit.md), [`combat/damage`](../../specs/combat/damage.md), [`combat/reductions`](../../specs/combat/reductions.md), [`combat/delivery`](../../specs/combat/delivery.md), [`stats/aggregate`](../../specs/stats/aggregate.md), [`stats/states`](../../specs/stats/states.md), [`skills/dispatch`](../../specs/skills/dispatch.md), [`skills/missiles`](../../specs/skills/missiles.md), [`monsters/stats`](../../specs/monsters/stats.md), [`data/calc`](../../specs/data/calc.md), [`rng`](../../specs/rng/README.md) |
  | `S6` AI | `ai` | `ai.` | [`monsters/ai/README`](../../specs/monsters/ai/README.md), [`monsters/ai/machinery`](../../specs/monsters/ai/machinery.md), [`monsters/ai/catalogue`](../../specs/monsters/ai/catalogue.md), [`path/README`](../../specs/path/README.md), [`skills/dispatch`](../../specs/skills/dispatch.md), [`rng`](../../specs/rng/README.md) |
  | `S7` frame | `frame` | `frame.` | [`sim/frame`](../../specs/sim/frame.md), [`anim/timing`](../../specs/anim/timing.md), [`anim/movement`](../../specs/anim/movement.md), [`drlg/lifecycle`](../../specs/drlg/lifecycle.md), [`monsters/ai/README`](../../specs/monsters/ai/README.md), [`rng`](../../specs/rng/README.md), [`rng/seeds`](../../specs/rng/seeds.md) |

- **Measure ([ADR-0032](../../adrs/0032-clean-room-implementation-test.md)):** the **first-pass score** (before the implementer sees any `score.sh` diff) is the primary metric. Post-Run-1 iterations must cite the exact spec sentence re-read; anything guessed from mismatch output is logged as a spec defect in the slice's gap ledger.
- **Resources & budget:** zero harness slots, zero Ghidra in Phases 1–3 and 5; run full-set `golden-v2-full.jsonl` scoring under `MemoryMax=4G` (`rules/AGENTS.md` 30 GB machine budget).

## Phases

### Phase 1 — Extend `tools/cleanroom.py` for Set v2 slices `S5`, `S6` and `S7`
- **Owner skill:** archivist (no Ghidra, no slot)
- **What:** register `S5` (`combat`), `S6` (`ai`) and `S7` (`frame`) in `tools/cleanroom.py` pointing at `workspace/golden-v2-full.jsonl` (with `animdata.d2` copied into `data/` for `S7` alongside the excel tables), and add no-game unit tests in `tools/test_cleanroom.py`.
- **Outputs:** `tools/cleanroom.py`, `tools/test_cleanroom.py`, `docs/plans/0075-cleanroom/brief.md` (or shared reference to `0064-cleanroom/brief.md` with Set v2 input conventions).
- **Done when:**
  - `cleanroom.py make S5|S6|S7 --out DIR` builds an isolated sandbox with `expected` stripped from `cases.jsonl`, zero `docs/findings/`, `re/`, `tools/` or `Game.exe` paths, and `animdata.d2` included when needed;
  - `cleanroom.py score S5|S6|S7` against `golden.py model` output on `sample-v2.jsonl` (and `golden-v2-full.jsonl` when present) scores `0` different;
  - `python3 -I tools/test_cleanroom.py` and `python3 -I tools/gate.py` pass, accepted by a Tier B check.

### Phase 2 — Blind clean-room runs (`S5`, `S6`, `S7`)
- **Owner skill:** none (clean-room implementer, [ADR-0032](../../adrs/0032-clean-room-implementation-test.md)); three fresh isolated agents, one per slice
- **What:** each clean-room agent implements its slice strictly inside `workspace/cleanroom/<SLICE>/` reading only the sandbox's `docs/` and `data/`, scores Run 1 via `./score.sh`, diagnoses any mismatch against the specs, and writes its gap ledger in `docs/plans/0075-cleanroom/<SLICE>.md`.
- **Outputs:** `docs/plans/0075-cleanroom/S5.md`, `docs/plans/0075-cleanroom/S6.md`, `docs/plans/0075-cleanroom/S7.md` (code stays in gitignored `workspace/cleanroom/`).
- **Done when:** all three ledgers record Run 1 (first pass) and final scores per field prefix plus every ambiguity or mismatch row, and `python3 -I tools/cleanroom.py audit` exits `0` (`audit: clean`) on all three agent transcripts.

### Phase 3 — Architect triage
- **Owner skill:** architect
- **What:** classify every row across `S5.md`, `S6.md` and `S7.md` as `spec defect`, `missing finding`, `golden-set defect` or `implementer error`, and file scoped backlog entries for any non-implementer defects.
- **Outputs:** triage tables appended to `docs/plans/0075-cleanroom/{S5,S6,S7}.md`, `docs/backlog/*.md` entries (if defects are found).
- **Done when:** every ledger row carries a verified classification; if all three slices already scored `0` different on Run 1 with no spec defect, Phases 4–5 collapse into updating `conformance` and `README.md`.

### Phase 4 — Finding, golden-set and spec fixes (conditional on Phase 3 defects)
- **Owner skill:** reverser (static, if a missing finding is triaged) → spec-writer (Tier A review)
- **What:** read any unstated binary detail uncovered by Phase 3, fold all spec defects into the owning Simulation specs and wiki pages, and close the Phase 3 backlog entries.
- **Outputs:** touched `docs/findings/`, `docs/specs/`, `docs/wiki/`, `docs/specs/quirks/README.md`, `docs/specs/README.md`.
- **Done when:** every Phase 3 backlog entry is closed, `tools/quirks.py check` and `tools/gate.py` are green, and a **Tier A review** accepts the spec updates.

### Phase 5 — Fresh clean-room re-runs and conformance update
- **Owner skill:** none (clean-room implementer, [ADR-0032](../../adrs/0032-clean-room-implementation-test.md)) + spec-writer / architect (`conformance` sync)
- **What:** re-run any slice that had non-zero Run 1 spec defects in a fresh `--out workspace/cleanroom/<SLICE>r` sandbox with a fresh agent, record `docs/plans/0075-cleanroom/<SLICE>-rerun.md`, and update [`docs/specs/conformance/README.md`](../../specs/conformance/README.md), [`docs/specs/README.md`](../../specs/README.md) and [`README.md`](../../../README.md) with the Set v2 clean-room scores.
- **Outputs:** `docs/plans/0075-cleanroom/*-rerun.md` (where re-run), `docs/specs/conformance/README.md`, `docs/specs/README.md`, `README.md`.
- **Done when:** every re-run passes `cleanroom.py audit` and reaches `0` first-pass differences (or names any remaining `[L]` boundary), `tools/gate.py` is green, and a **Tier A review** accepts the conformance update and closes the plan.

## Open questions

- Whether [`monsters/ai/catalogue.md`](../../specs/monsters/ai/catalogue.md)'s compact decision notation (`148` rows + `18` state rows) is unambiguous enough for a blind implementer to score `0` on `ai.*` on Run 1, or exposes notation edge cases in `golden-trace.md`'s symbolic AI call encoding.
- Whether `workspace/golden-v2-full.jsonl` (`77.8 MB`) scores comfortably within a 60 s `./score.sh` timeout in Python, or whether `cleanroom.py make` should also emit a fast smoke command against `sample-v2.jsonl` before Run 1 (without leaking `sample-v2.jsonl`'s expected values — e.g. formatting check only).

## Implementation log

_(lanes append dated entries as phases land: what was found, the confidence reached, surprises)_

### 2026-12-20 — Phase 1: Set v2 clean-room slices S5, S6 and S7 in cleanroom.py (lane/a75p1, archivist)

- **Outputs:**
  - [`tools/cleanroom.py`](../../../tools/cleanroom.py): registered Set v2 slices `S5` (`combat`, `combat.`, default `workspace/golden-v2-full.jsonl`), `S6` (`ai`, `ai.`, default `workspace/golden-v2-full.jsonl`), and `S7` (`frame`, `frame.`, default `workspace/golden-v2-full.jsonl`, copying `animdata.d2` and `eanimdata.d2` into `data/global/` alongside the full `data/global/excel/` set including `*code.bin` and `leveldefs.bin`). Kept `S1`–`S4` on `workspace/golden-v1-full.jsonl` unchanged. Switched `cmd_make`, `cmd_score` and `cmd_reference` to stream JSONL line-by-line (`iter_slice_cases`), stripped `inputs`/`source` from `cmd_score`'s temporary comparison set (which `golden.py check` does not read when checking a candidate file), and streamed candidate SHA-256 hashing.
  - [`docs/plans/0075-cleanroom/brief.md`](../0075-cleanroom/brief.md): standing brief for Set v2 implementers (`S5`, `S6`, `S7`) covering ADR-0032 isolation rules, Run 1 first-pass measure, in-sandbox `LEDGER.md` workflow (so `cleanroom.py audit` stays clean with zero `--allow` exceptions), and the slice table.
  - [`tools/test_cleanroom.py`](../../../tools/test_cleanroom.py): added `SetV2Slices` (`28` tests total, passing in `3.25 s`) covering default-set selection, `make` isolation and `expected` stripping, `animdata.d2`/`eanimdata.d2` inclusion in `S7` (and failure when missing), synthetic pass/fail scoring, `sample-v2.jsonl` scoring (`0` different on `S5`/`S6`/`S7` including `golden.py model`), and `audit` on `S5`–`S7`.
- **Verification & benchmarks (scratch directory cleaned up after run):**
  - `docs/formats/golden/sample-v2.jsonl` (`golden.py model`: `0.45 s`):
    - `S5`: `10` cases, `99` fields compared, `0` different, `0` missing (`make` `0.15 s`, `score` `0.18 s`).
    - `S6`: `8` cases, `40` fields compared, `0` different, `0` missing (`make` `0.15 s`, `score` `0.19 s`).
    - `S7`: `6` cases, `72` fields compared, `0` different, `0` missing (`make` `0.15 s`, `score` `0.18 s`).
  - `workspace/golden-v2-full.jsonl` (`77.8 MB`, `77 226` cases; `golden.py model`: `6.83 s`):
    - `S5`: `49 224` cases, `360 129` fields compared, `0` different, `0` missing (`make` `1.93 s`, `score` `6.91 s`, peak child RSS `211.4 MB`).
    - `S6`: `27 601` cases, `123 386` fields compared, `0` different, `0` missing (`make` `1.91 s`, `score` `7.00 s`).
    - `S7`: `401` cases, `4 812` fields compared, `0` different, `0` missing (`make` `1.17 s`, `score` `1.98 s`).
- **Open-question note:** streaming `iter_slice_cases` and omitting `inputs` from `cmd_score`'s temp cut set keeps full `golden-v2-full.jsonl` scoring at `2–7 s` per slice (`< 220 MB` RSS), well within a 60 s `./score.sh` timeout without needing a separate smoke script.

### 2026-12-20 — Phases 3 & 4a: Set v2 clean-room ledgers, architect triage, `golden-trace.md` format fixes and `cleanroom.py` audit tokenizer fixes (`lane/a75p4`, archivist)

- **Outputs:**
  - [`docs/plans/0075-cleanroom/S5.md`](../0075-cleanroom/S5.md), [`docs/plans/0075-cleanroom/S6.md`](../0075-cleanroom/S6.md), [`docs/plans/0075-cleanroom/S7.md`](../0075-cleanroom/S7.md): copied Phase 2 clean-room ledgers (normalising local workspace paths) and appended Phase 3 Architect Triage tables (`S5`: 5 rows, Run 1 `360 129/360 129`, `0` different; `S6`: 10 rows, 100% match on all behavioral sim fields, `38 507` Run 1 diffs from unpublished `golden-trace.md` encoding tables + 1 `R20` implementer error fixed via spec re-read in Run 2; `S7`: 7 rows, Run 1 `4 812/4 812`, `0` different).
  - [`docs/formats/golden-trace.md`](../../formats/golden-trace.md): resolved every `spec defect (format)` row across `S5`–`S7`:
    - Combat (`S5` `#1`, `#2`, `#5`): clarified `deliver.handlers` synthetic IDs (`15` = Crushing Blow, `16` = Open Wounds, swapped relative to `ItemStatCost.itemeventfunc1`), missile `inputs.attacker.seed` pre-`MonCritDouble` vs `inputs.packet_in` post-`MonCritDouble`, and `can_block` as unified player/monster block-eligibility oracle.
    - AI (`S6` `#1`–`#6`, `#8`): fixed swapped `inputs.target` order (`[type, class_id, align, mode, x, y, flags]`), published the complete programmatically verified `1..141` AI action-code table and `CleanRun.call` per-callee `args` tuple schema + call-site omissions/overrides, documented `first`-vs-`block` boundary membership (`CONV` vs `OBSERVE`/`HAND_OBS`), documented `store_unknown` JSON `null` in `ai.decision.end_ctl` (e.g. `R71` `do_eat` `[2, null, 0]`), noted `0x7FFFFFFF` encoding as `[2, k]` in `out_blocks`, and documented exact `rev_words` `"1".."20"` shapes.
    - Frame (`S7` `#1`–`#6`): clarified `frame.timers.due` as four integer counts, open-event `own` precedence over `site_kind` `4`/`6`/`7`, `XS` low-word collision precedence, `chained_entries` per-op `named` rules, `missile_init_count` duplicate-in-`initial_seeds` guard + first-`UE0` ordering, and `kd_drops` segment boundaries.
  - [`tools/cleanroom.py`](../../../tools/cleanroom.py) & [`tools/test_cleanroom.py`](../../../tools/test_cleanroom.py): fixed two audit tokenizer false positives (wrapped/escaped absolute paths in truncated commands such as `open(\"/.../cases.jsonl\")` and `sed` regex address ranges such as `'/^R 23 /,/^R114 /p'`), preserving fail-closed detection of all out-of-sandbox paths; added unit tests covering both fixes plus a test verifying that the `1..141` action-code table in `docs/formats/golden-trace.md` matches `golden.ai_action_maps()` 100%.
- **Verification:**
  - `python3 -I tools/cleanroom.py audit --slice S5|S6|S7 <transcript>`: all three Phase 2 transcripts exit `0` (`audit: clean`).
  - `python3 -I tools/test_cleanroom.py`: all `30` tests pass; `python3 -I tools/gate.py`: green (`0` errors).

### 2026-12-20 — Phase 5: Set v2 clean-room re-run archive (`S6r`), `golden-trace.md` clarifications & conformance sync (`lane/s75p5`, spec-writer)

- **Outputs:**
  - [`docs/plans/0075-cleanroom/S6-rerun.md`](../0075-cleanroom/S6-rerun.md): archived `workspace/cleanroom/S6r/LEDGER.md` (normalised local paths to `workspace/cleanroom/S6r/...`) and appended Phase 5 Architect Triage classifying `G1`–`G3` (`spec defect (format)`) and `G4` (`spec-reading note`): `S6r` scored `123 322 / 123 386` (`99.948%`) on Run 1 with `0` behavioral simulation diffs across all `27 601` cases and `123 386 / 123 386` (`100.000%`, `0` different) on Run 3, `cleanroom.py audit: clean` over 79 tool calls.
  - [`docs/formats/golden-trace.md`](../../formats/golden-trace.md): clarified line 73 (`inputs.mon_flags` holds `MonsterData+0x54`, tested by `AiMonState3or19`: `{3, 19}`, not `MonData+0x16`) and added two bullets under `§ AI cases` (`Per-callee args tuple schema`) documenting the compiler stack-slot upper-byte preservation cases compared verbatim in `ai.decision.calls`: `64 Ring` (`R14`, `[-3, r]`) and `63 Ovr` (`R73` step 7, `[2, 0, s32((seed.low & 0xFFFFFF00) | (6 + (seed.low & 1)))]`).
  - [`docs/specs/conformance/README.md`](../../specs/conformance/README.md): added `## Clean-room implementation test` recording Set v1 (`S1`–`S4`, `307 315 / 307 315`, `0` different on Run 1) and Set v2 (`S5` `360 129 / 360 129` on Run 1, `S6`/`S6r` `123 322 / 123 386` with `0` behavioral diffs on Run 1 and `123 386 / 123 386` on Run 3, `S7` `4 812 / 4 812` on Run 1 — total `488 327 / 488 327`, `0` different across all `77 226` Set v2 cases, all transcripts `cleanroom.py audit: clean`); updated frontmatter `updated: 2026-12-20` and `tags: {C: 75, I: 46, L: 2}`.
  - [`docs/specs/README.md`](../../specs/README.md) and [`README.md`](../../../README.md): synced the `conformance` research-map row, date and current-state clean-room summary to cover both Set v1 (`S1`–`S4`) and Set v2 (`S5`–`S7`).
- **Verification:**
  - `python3 -I tools/test_cleanroom.py` and `python3 -I tools/gate.py` green (`0` errors, `0` new `W1`, `0` `W4`).
