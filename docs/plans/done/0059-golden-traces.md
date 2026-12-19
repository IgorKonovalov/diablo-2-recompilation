# 0059 — Golden traces: seeds and their expected world, drops and events, as conformance tests for reimplementers

> **Status:** done (closed 2026-12-19; P1–P4 accepted; approved 2026-10-30, drafted 2026-10-30 by architect, `lane/plans57`)
> **Created:** 2026-10-30
> **Owner skill(s):** archivist (phases 1, 2, 4), spec-writer (phase 3)
> **Related ADRs:** 0001-target-toolchain-evidence-sources, 0003-runtime-experiments, 0004-boundary-oracles-in-reproduction, 0015-emulated-reproduction, 0022-scope-server-frame

## TL;DR

How does a reimplementer know they got it right without the binary? By running a published set of cases, each a seed
and its inputs, and comparing their output field by field with the expected values. The project already has the
pieces: `tools/chain.py gen` reproduces from `-seed N` alone the game seed, the act and level seeds, a populated level
and a drop ([chain § Worked example](../../specs/chain/README.md#worked-example) says its rows "double as test vectors"),
`tools/chain.py check` replays 37 kept logs of run:2026-10-21-chain2 with 0 mismatches, every reviewed spec has a
worked example, and `tools/frame_corpus.py` (plan 0055 Phase 0) reads the frame-stamped logs of plans 0037–0052 as one
event stream per session. What is missing is a **format**, a **tool** that emits and checks it, a **set** a third
party can run, and a **page** that says which spec step each field tests. When this plan is done, those four exist,
for the chain (world and drops) first and the simulation events after plans 0052 and 0055 land.

## Context

- **Two kinds of case, never mixed:** *observed* (the expected values come from a kept log of the real game: the
  strongest form, `[C]` per case) and *predicted* (from the reviewed model alone, for seeds no run kept: as good as the
  spec, labelled so). The format carries the kind per case.
- **Game data never enters git** (CLAUDE.md). A trace holds seeds, indices, codes, coordinates, counts and digests,
  the way a worked example does, never table rows or file bytes. Whether the full set is committed or regenerated is
  owner question 1.
- **Dependencies:** chain reviewed (C 89 / I 7 / L 6); 0055·P0 merged (the frame corpus). The event traces (Phase 4)
  wait for 0052·P3a's and 0055·P3's reviews, so their expected fields have a reviewed spec to cite.

## Phases

### Phase 1 — The format and the tool
- **Owner skill:** archivist (no Ghidra, no slot)
- **What:** a versioned trace format (one JSON Lines file per case set: a header with the format version, the pinned
  `Game.exe` sha256 and the table set's digest; one line per case with its kind, its inputs (seed, difficulty,
  expansion, players, level, character), and its expected outputs, each field named by the spec step it tests, e.g.
  `chain.B3.level_seed`); and `tools/golden.py` with `emit` (from `chain.py gen` and from kept logs through
  `chain.py check` and `frame_corpus.py`), `check` (compare a candidate's output file with a set and report per field)
  and `digest` (canonical JSON, sha256, for bulky outputs such as a room grid).
- **Outputs:** `docs/formats/golden-trace.md`; `tools/golden.py`; `tools/test_golden.py`; gate survey `golden` if the
  gate's survey pattern fits.
- **Done when:** the tests pass with `python3 -I`, `golden.py emit` on run:2026-10-21-chain2's kept logs reproduces
  `chain.py check`'s 0 mismatches as a set that `golden.py check` passes against itself and fails on one altered field,
  and the format doc names every field with its spec step.

### Phase 2 — The v1 set: world and drops
- **Owner skill:** archivist
- **What:** the observed cases from the kept chain, items-chain and DRLG run logs that `chain.py check` and the
  replayers reproduce (run:2026-10-21-chain2, run:2026-10-15-items-chain, the DRLG replays of plans 0022 and 0026),
  plus a predicted grid (seeds × the three difficulties × classic and expansion) over the levels the chain covers.
- **Outputs:** the v1 set under the location question 1 settles; `docs/inventory.md` block (counts, digests); a
  section of `docs/formats/golden-trace.md` listing the set's coverage per spec step.
- **Done when:** every observed case comes from a named kept log and passes `golden.py check` against the model;
  coverage per spec step is counted; no field holds a table row or file bytes.

### Phase 3 — The conformance page
- **Owner skill:** spec-writer (Sonnet suffices)
- **What:** `docs/specs/conformance/README.md` (row `conformance`): what a reimplementer runs, the order (RNG → seeds
  → DRLG → population → drops), which spec section each field tests, how to read a mismatch, and what the two case
  kinds mean.
- **Done when:** every field of the format links a spec section, the gate is green, and a Tier A review accepts it.

### Phase 4 — v2: simulation events (after 0052·P3a and 0055·P3)
- **Owner skill:** archivist
- **What:** observed event cases from the frame corpus (AI decisions, skill and missile events, combat outcomes,
  frame windows): each an entry state, the frames, and the expected events with their seeds.
- **Done when:** each event case cites its kept log and a reviewed spec section, and `golden.py check` passes them
  against the models of `tools/ai.py`, `tools/combat.py` and the frame model.

## Resources and limits

- No harness slot, no Ghidra: everything comes from kept logs and the reviewed models. Replays of many logs run under
  `systemd-run --user --scope -p MemoryMax=4G`. The archivist is mostly free on 2026-10-30.
- **Estimate:** P1 one archivist run; P2 one; P3 one short spec-writer run; P4 one run after its gates.

## Owner questions (recommendations)

1. **What goes into git?** *Recommendation: the format, the tool and a small sample set* (about 20 cases, like the
   worked examples); the full set is regenerated locally by `golden.py emit` from the reader's own game files and our
   kept logs, with its digest committed so two people can check they have the same set.
2. **v1 scope.** *Recommendation: the chain (world and drops) only*; events wait for 0052 and 0055 (Phase 4).
3. **Predicted cases at all?** *Recommendation: yes, labelled `predicted`*, because they reach seeds and levels no run
   kept; an observed case always wins a disagreement and reopens the spec.
4. **Format.** *Recommendation: JSON Lines with a version header*; no binary format.
5. **Is a quirk a case?** *Recommendation: yes, where a quirk of plan 0057 changes an output*, tag the case with the
   quirk's index id so a failing reimplementation sees which trap it hit.

## Open questions

- _Closed at the Phase 1 review:_ no 852-site call-count field (tied to the binary's inlining; it tests the build, not a
  behaviour a reimplementation can match).

## Implementation log

_(lanes append dated entries as phases land: what was found, the confidence reached, surprises)_

- **2026-10-30 — Drafted (architect, `lane/plans57`).** Status `draft`; rank 3 (high value to reimplementers, no slot,
  the archivist free); five owner questions.
- **2026-10-30 — Approved (owner; recorded by the architect, `lane/appr2`).** "Approve all of them": all five questions as recommended: the format, the tool and a sample set of about 20 cases in git, the full set regenerated locally with its digest committed; v1 the chain (world and drops) only; predicted cases in, labelled `predicted`, an observed case winning a disagreement; JSON Lines with a version header; a quirk that changes an output is a case tagged with its index id. **P1 starts now** (`lane/a59`, archivist). Status `approved`.
- **2026-10-30 — Phase 1 landed (archivist, `lane/a59`).** `docs/formats/golden-trace.md` (JSON Lines, version header,
  `observed`/`predicted` per case, reserved `quirks` list), `tools/golden.py` (`emit`, `check`, `digest`, `fields`,
  `sample`, `merge`), `tools/test_golden.py` (10 tests) and the 22-case sample `docs/formats/golden/sample-v1.jsonl`.
  `emit --chain-check` on run:2026-10-21-chain2's 37 kept logs: 37 observed world cases and 3 784 observed drop cases,
  0 failed, `chain.py check` exit 0; the set checks against itself. Full-set digest (local table set)
  `210523526edd1af5d56516ff46fb14bd78b655a96efbe0e972ef1a29a5288c85`. No survey added to the gate (no input files to
  survey; the tests cover it). Not in v1 fields: item seeds after the drop, room populations (chain § D–E); the
  852-site call-count field is left to the review.
- **2026-10-30 — Phase 1 check (architect, Tier B, `lane/a59`): accept with fixes (2, overclaim).** Rulings: (1) no
  call-count field, ever; (2) item seeds (G2/G3) and room populations go into a later set version, after Phase 2 (the
  format takes new fields without a version bump of the header; unknown fields in `expected` are the set's, so a
  candidate that omits them is a missing field, as `check` already reports); (3) no gate survey, agreed; (4) `quirks`
  stays reserved and empty until plan 0057 assigns ids, and `check` treats ids as opaque strings. Sample content: 6
  observed and 8 predicted world cases and 8 observed drop cases of derived values only (seeds, ids, counts, region
  pool class ids, digests); no strings except two `monster_flags` bytes, no table rows or file bytes, so it is not
  game data under the CLAUDE.md rule. Test run 10 OK; the sample checks against itself (22 cases, 0 different).
- **2026-10-30 — Phase 2 landed (archivist, `lane/a59b`).** The v1 set, local under `workspace/golden-v1-full.jsonl`
  (5 073 cases, scope `world,drops,drlg`, digest `d73f2385…09e08`; parts and digests in the inventory block). Observed:
  chain2 37 `world` + 3 784 `drop` (the P1 digest reproduces), items-chain 256 `drop` (the 8 stock logs with a drop;
  `tc_sweep`'s 256 reproduced), 334 outdoor and 50 maze `drlg` windows from 112 kept logs, each written only after
  `tools/drlg.py` (outdoor) or `tools/maze_replay.py` reproduced the seed after the window and the room lists; 0
  failed. Predicted: 612 `world` (102 seeds x 3 x 2, 86 levels). `tools/golden.py` gained `emit --drlg`, `coverage`,
  a scope that follows the case types, `sample --drlg`, an optional drop `game_seed` (the 2026-10-15 loggers do not
  log it); `tools/outdoor_replay.py` got a `__main__` guard so the module imports; `tools/test_golden.py` 15 tests; the
  sample is 28 cases (6 `drlg` added). Coverage per spec step: `docs/formats/golden-trace.md` § Set v1. Gaps: A2, A4,
  B2 digest and the monster pools are predicted only (no kept log shows them); forced-variant items-chain logs
  (23) are not cases; maze types other than 3, 10 and 13 are not modelled by the replayer; no predicted DRLG;
  item seeds and populations wait for a later set version (P1 ruling 2). Surprises: the `sweep-roomk` s9/s10 logs
  carry a `-seed` the game does not use as the map seed (0 and clamp), so their windows are skipped.
- **2026-10-30 — Phase 2 lane check (architect, `lane/a59b`, Tier B): accept with fixes (2).** Rulings. (1) The `drlg`
  case type is in scope: the approved Phase 2 *What* names "the DRLG replays of plans 0022 and 0026" and Phase 3's order
  runs RNG, seeds, DRLG, population, drops; owner question 2 ("the chain, world and drops, only") separates the chain from
  the simulation events of Phase 4 and is not narrowed by it. Observed windows only, no new claim; no owner decision
  changes, so no Tier A. (2) `difficulty` from the log's name stays `[I]`, now tagged in the format doc with the 67
  default-Normal outdoor cases named. (3) Skips accepted: `-seed` not the map seed (2 logs), unmodelled maze types
  (184 windows), forced-variant items-chain logs (23), A2/A4/pool fields predicted-only. Fixes: the sample held no
  outdoor case (its 6 `drlg` were all maze; `sample` now takes outdoor and maze half and half, 3 + 3, test extended),
  and the `difficulty` tag. Checks: 15 tests OK; sample against the full set 28 cases, 0 different, 0 missing; full-set
  digest `d73f29f6…09e08` reproduces; sample audit: every `drlg` string is a seed, a sha256 or `outdoor`/`maze`.
- **2026-10-30 — Phase 3 landed (spec-writer, `lane/s59`).** `docs/specs/conformance/README.md` (draft; C 18 / I 39 / L 2;
  research-map row `conformance` rewritten): what a reimplementer runs (the sample or the v1 set, `golden.py check`,
  `--fields` by stage), the order RNG, seeds, DRLG, population, drops (flow diagram), every one of the 32 fields of
  `golden.py fields` linked to its spec section with its observed and predicted counts, reading a mismatch, the two
  case kinds, the reserved `quirks` field with the catalogue entries to read per stage, and what v1 leaves out. Tags: the
  format rules are `[I]` pointing at the tool's tests; a field is `[C]` only where observed cases hold it. Two `[L]`
  under Open questions (extension or version 2 for item seeds and populations; who fills `quirks`). Awaiting the
  Tier A review.
- **2026-10-30 — Phase 3 review (architect, `lane/s59`, Tier A): accept with fixes (15).** Checks: the 32 fields of
  `golden.py fields` all have a row (11 world, 5 pool, 8 drop, 8 DRLG) and every `#fragment` resolves; the observed and
  predicted counts match `docs/formats/golden-trace.md` § Set v1 (A1 and A3 37 / 612, B1 63 / 3 060, B2 624 / 52 632,
  A2, A4, B2 digest and pools 0 / 612, drops 4 040, outdoor 334, maze 50; 5 073 cases in all); a field is `[C]` only with
  observed cases; the 22 quirk ids cited exist in the catalogue and fit their stages; the two `[L]` sit under Open
  questions; anchors spot-checked in `re/symbols.csv` (`GAME_InitSeeds`, `DRLG_ActCreate`, `DRLG_LevelCreate`,
  `TC_ResolveDrops`, `MonRegionsInit`). Fixes, written into the page: *misread 5*: the order diagram drew the pools
  after the DRLG and an edge from the pools to the drops, neither in the text (the region pools are built at game
  creation on the A2 seed; the drop and DRLG cases take their seeds as inputs), now each edge is a stated bullet; the
  RNG bullet's "a wrong `Step` breaks `chain.A1.game_seed` first" (A1 is `Init` only) and "the first field that takes a
  draw" (the seed fields take raw steps; `Range` first appears in the pools, windows and drops); mismatch rule 1's "the
  B seeds derive from the game and map seeds" (B1 starts from the map seed alone); rule 3's "a wrong `seed_after`
  means a draw was reordered" (a seed after k steps does not depend on their order, so `seed_after` tests the step
  count only); rule 5's "`nodrop` ... come before `quality`" (a pick's quality roll follows that pick on the same seed).
  *Wrong anchor 5*: 41 `fmt:golden-trace` anchors without a resolvable section, now `fmt:golden-trace#<heading>`; the
  order statement's `[C]` anchored to a run named twice and to "header tags", now the chain's A, B, D and G functions
  and runs; the outdoor `presets_digest` and `rooms_digest` rows linked to §§ B–E and D, while the rooms and presets
  are `OutdoorRoomsCreate`'s, now drlg/outdoor § Outputs and drlg/overview step 8 (maze rows gain § Outputs), and the
  five DRLG `[C]` rows gained the generator function and the spec's run beside the set; the `predicted` row anchored to
  the observed runs; "every field is a row" anchored to § Checking, not § Fields. *Under-claim 3*: step 4, the
  self-check paragraph and the mismatch report's form raised to `[C]`, as golden-trace § Checking states them by its
  tests. *Overclaim 1*: the quirks table called "the entries the catalogue lists" for those specs; it is a selection.
  *Omission 1*: `chain.G1.end_seed` without items/quality's draw order. Rulings. (1) **The `fmt:golden-trace` anchor
  is accepted** for the page's statements about the format and its tool: the claims are about a project format with no
  game-side evidence, the format doc owns them, and E4 resolves the anchor to it; the anchor takes the evidence rules'
  `fmt:<name>#<field>` form, here the heading slug, and test names stay plain citations beside it. Such a statement takes
  the format doc's tag (`[C]` where § Checking or § File layout states it by the tests, else `[I]`); a field row's `[C]`
  may rest on `fmt:golden-trace#set-v1-coverage-per-spec-step` (the observed cases, counted `[C]` by script) only beside
  the spec's own game anchor. (2) The page states no game mechanic of its own: its one new `[C]` (the pools at A2)
  restates chain A and monsters/pool §§ A–B with their anchors. (3) No wiki page: the page is itself a reader's guide;
  the wiki may link it when plan 0059 closes. No promotion re-check applies (the page imports no finding `[C]`).
  Tags after the fixes: C 22 / I 35 / L 2; status reviewed; research-map row rewritten; Phase 3 done; Phase 4 waits on
  0052·P3a and 0055·P3.

### 2026-12-19 — Phase 4: v2 simulation events (lane/a59p4, archivist)

Extended `tools/golden.py` (`emit --combat|--ai|--frame|--events`, `check --model`, `model`, `sample --combat --ai --frame`, `coverage`, `fields`), added 47 v2 field patterns (`79` total in `FIELDS`, format `version` kept at `1` per P1 ruling 2, scope order `world,drops,drlg,combat,ai,frame`), updated [docs/formats/golden-trace.md](../../formats/golden-trace.md) (§ Case, § Fields, § Conventions, § Checking, § Making a set, § Evidence, § Set v2), committed the 24-case derived-values-only sample [docs/formats/golden/sample-v2.jsonl](../../formats/golden/sample-v2.jsonl), and expanded `tools/test_golden.py` from 17 to **22** unit tests (no game file read; `sample-v1.jsonl` and `sample-v2.jsonl` audits, synthetic `combat`/`ai`/`frame` logs, `check --model` and `model`). Left `docs/specs/conformance/README.md` untouched (owned by `spec-writer`).

- **Counts & digests (`workspace/golden-v2-full.jsonl`, local, gitignored, ~75 MB):**
  - **Full v2 set (`scope: "combat,ai,frame"`, `set: "v2"`):** **77 226** observed cases (`0` failed on emit), sha256 set digest `d1faa322246c67485fe4d6de6213d2d8d2fed1337e7784b5a5a18c6d4196e6bb`.
  - **Model & self verification:** `golden.py check workspace/golden-v2-full.jsonl workspace/golden-v2-full.jsonl` and `golden.py check workspace/golden-v2-full.jsonl --model` both pass with **77 226 cases, 488 327 fields compared, 0 different, 0 missing**.
  - **Part 1 — `combat`:** **49 224** observed cases (`19 780` `mas`, `22 870` `melee` [`5 913` `pa`, `16 508` `ma`, `449` `ha`], `6 574` `missile` [`2 165` `md`, `4 409` `pm`]) across 74 kept logs (`0` mismatches in `tools/combat.py`; 72 wrote single-frame cases): run:2026-10-16-combat (39 logs, 31 520), run:2026-10-20-shortfalls (30 logs, 15 741), run:2026-10-21-shortfalls2 (3 logs, 1 963). Part digest: `9ad7562c48a921b725abdb0705c6035be3162b467e8b89ba0857dae47deabfab`.
  - **Part 2 — `ai`:** **27 601** observed cases (`16 237` `first`, `11 364` `block`, `334` decisions invoking `MonAiUseSkill` / `MonAiUseSeqSkill`; 77 distinct `MonAi` rows + 4 state rows; all 18 tier AIs and 63 catalogue entries covered; zero table bytes, zero `Game.exe` mapped-image, Win32 stack/heap or `0xDEADDEAD` addresses, and only model-read `out_blocks` words retained) across 80 kept logs (`0` mismatches in `tools/ai.py` and `tools/ai_model_check.py`): run:2026-11-03-ai-3 (18 logs, 5 682), run:2026-11-04-ai-r5 (17 logs, 5 603), run:2026-11-15-ai-tour-1 (12 logs, 4 612), run:2026-11-16-ai-tour-2 (17 logs, 5 955), run:2026-11-16-ai-tour-3 (16 logs, 5 749). Part digest: `6d2cbd57aef8e87ca7197a9f56ede5615ace070ad32ce87b8b59baee175cc4db`.
  - **Part 3 — `frame`:** **401** observed multi-frame slices (`39` `town`, `218` `pack`, `144` `maze`; 1 134 frames, 19 848 `UE0` events, 2 177 newly created `Init(post.low)` missiles predicted without initial seeds, 54 `KD` drop segments, 40 draw-free kind-6/11 runs; evaluated reading zero game files) across the 6 kept logs and all 10 counted windows of [sim/frame § K1](../../specs/sim/frame.md#k-what-the-frame-windows-test): run:2026-11-04-frame (1 log, 39), run:2026-11-04-frame2 (4 logs, 213), run:2026-11-04-frame3 (1 log, 149). Part digest: `5be19598d6b0c73ae33def5aac7824bc5898ff1ab38d8b94ee7b5240baee87d3`.
  - **Committed sample (`docs/formats/golden/sample-v2.jsonl`):** **24** observed cases (`10` `combat` [`4` melee, `3` missile, `3` `mas`], `8` `ai` [`4` `block`, `4` `first`], `6` `frame`), exercising **all 47 of 47** v2 field patterns (`211` fields compared, `0` different against both `--model` and `workspace/golden-v2-full.jsonl`), audited in `test_sample_v2_fields_audit_and_check` (with negative controls) for zero game strings/bytes, zero `Game.exe` mapped-image addresses (`0x00400000..0x009B9FFF`), and zero `[0, val]` Win32 stack/heap (`0x00200000..0x7FFFFFFF`) or `0xDEADDEAD` words. Sample digest: `13077a46213c5eb10565d2e4a8c8c8a81751974d0f2fc722ab48d7820b1d29e1`.

- **Field-to-spec-section mapping for `docs/specs/conformance/README.md` (47 v2 fields, all `[C]` observed):**

| Field | Spec section it tests | Observed cases | Anchors for `conformance/README.md` |
|---|---|---|---|
| `combat.mas.el_applied` | [combat/damage § E](../../specs/combat/damage.md#e-a-monsters-attack-stats-monattackstats) | 19 780 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005A4F50_MonAttackStats@0x005A4F50, run:2026-10-16-combat |
| `combat.mas.end_seed` | [combat/damage § E](../../specs/combat/damage.md#e-a-monsters-attack-stats-monattackstats) | 19 780 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005A4F50_MonAttackStats@0x005A4F50, run:2026-10-16-combat |
| `combat.tohit.ar` | [combat/to-hit § A](../../specs/combat/to-hit.md#a-the-chance-to-hit-combat_tohitroll) | 22 819 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ToHitRoll@0x0057D9B0, run:2026-10-16-combat |
| `combat.tohit.def` | [combat/to-hit § B](../../specs/combat/to-hit.md#b-defence-unit_getdefense) | 22 819 | fmt:golden-trace#set-v2-simulation-events, fn:UNIT_GetDefense@0x006223F0, run:2026-10-16-combat |
| `combat.tohit.chance` | [combat/to-hit § A](../../specs/combat/to-hit.md#a-the-chance-to-hit-combat_tohitroll) | 22 819 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ToHitRoll@0x0057D9B0, run:2026-10-16-combat |
| `combat.tohit.roll` | [combat/to-hit § C](../../specs/combat/to-hit.md#c-the-hit-test-and-the-defence-rolls) | 22 819 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ToHitRoll@0x0057D9B0, run:2026-10-16-combat |
| `combat.tohit.hit` | [combat/to-hit § C](../../specs/combat/to-hit.md#c-the-hit-test-and-the-defence-rolls) | 22 819 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ToHitRoll@0x0057D9B0, run:2026-10-16-combat |
| `combat.tohit.attacker_seed` | [combat/to-hit § C](../../specs/combat/to-hit.md#c-the-hit-test-and-the-defence-rolls) | 22 819 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ToHitRoll@0x0057D9B0, run:2026-10-16-combat |
| `combat.defence.rolls` | [combat/to-hit § C](../../specs/combat/to-hit.md#c-the-hit-test-and-the-defence-rolls) | 17 549 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_DefenceRoll@0x0057DFB0, run:2026-10-16-combat, run:2026-10-20-shortfalls |
| `combat.defence.outcome` | [combat/to-hit § C](../../specs/combat/to-hit.md#c-the-hit-test-and-the-defence-rolls) | 17 549 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_DefenceRoll@0x0057DFB0, run:2026-10-16-combat, run:2026-10-20-shortfalls |
| `combat.defence.defender_seed` | [combat/to-hit § C](../../specs/combat/to-hit.md#c-the-hit-test-and-the-defence-rolls) | 17 549 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_DefenceRoll@0x0057DFB0, run:2026-10-16-combat, run:2026-10-20-shortfalls |
| `combat.build.phys` | [combat/damage § B](../../specs/combat/damage.md#b-the-physical-roll-combat_rollphysical) | 6 251 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_RollPhysical@0x0057B420, run:2026-10-16-combat |
| `combat.build.elem` | [combat/damage § C](../../specs/combat/damage.md#c-one-element-combat_rollelemstat-combat_rollrange) | 6 251 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_RollElemStat@0x0057A8E0, fn:COMBAT_RollRange@0x0057A880, run:2026-10-16-combat |
| `combat.build.packet_digest` | [combat/damage § A](../../specs/combat/damage.md#a-combat_builddamage-in-order) | 6 251 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_BuildDamage@0x0057B7D0, run:2026-10-16-combat |
| `combat.build.attacker_seed` | [combat/damage § A](../../specs/combat/damage.md#a-combat_builddamage-in-order) | 6 251 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_BuildDamage@0x0057B7D0, run:2026-10-16-combat |
| `combat.reduce.percent` | [combat/reductions § A](../../specs/combat/reductions.md#a-combat_applyreductions) | 10 019 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_DamagePercent@0x0057C060, run:2026-10-16-combat |
| `combat.reduce.elem` | [combat/reductions § B](../../specs/combat/reductions.md#b-the-rows-g_damageresisttable) | 10 019 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyReductions@0x0057C1E0, run:2026-10-16-combat |
| `combat.reduce.absorbed` | [combat/reductions § B](../../specs/combat/reductions.md#b-the-rows-g_damageresisttable) | 10 019 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyReductions@0x0057C1E0, run:2026-10-20-shortfalls |
| `combat.reduce.total` | [combat/reductions § A](../../specs/combat/reductions.md#a-combat_applyreductions) | 10 019 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyReductions@0x0057C1E0, run:2026-10-16-combat |
| `combat.reduce.packet_digest` | [combat/reductions § A](../../specs/combat/reductions.md#a-combat_applyreductions) | 10 019 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyReductions@0x0057C1E0, run:2026-10-16-combat |
| `combat.deliver.cb_life` | [combat/delivery § E](../../specs/combat/delivery.md#e-the-stat-events-crushing-blow-open-wounds-freeze) | 4 810 | fmt:golden-trace#set-v2-simulation-events, fn:STATEVENT_CrushingBlow@0x005BFFC0, run:2026-10-16-combat, run:2026-10-20-shortfalls |
| `combat.deliver.ow_bleed` | [combat/delivery § E](../../specs/combat/delivery.md#e-the-stat-events-crushing-blow-open-wounds-freeze) | 4 810 | fmt:golden-trace#set-v2-simulation-events, fn:STATEVENT_OpenWounds@0x005BFE60, run:2026-10-16-combat, run:2026-10-20-shortfalls |
| `combat.deliver.leech` | [combat/delivery § C](../../specs/combat/delivery.md#c-leech-combat_leech) | 9 658 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_Leech@0x0057C420, run:2026-10-16-combat, run:2026-10-21-shortfalls2 |
| `combat.deliver.defender_hp` | [combat/delivery § B](../../specs/combat/delivery.md#b-delivery-combat_applydamage) | 10 019 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyDamage@0x0057C6C0, run:2026-10-16-combat |
| `combat.deliver.attacker_seed` | [combat/delivery § B](../../specs/combat/delivery.md#b-delivery-combat_applydamage) | 10 019 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyDamage@0x0057C6C0, run:2026-10-16-combat |
| `combat.deliver.defender_seed` | [combat/delivery § B](../../specs/combat/delivery.md#b-delivery-combat_applydamage) | 10 019 | fmt:golden-trace#set-v2-simulation-events, fn:COMBAT_ApplyDamage@0x0057C6C0, run:2026-10-16-combat |
| `combat.missile.end_seed` | [skills/missiles § E](../../specs/skills/missiles.md#e-the-hit) | 6 574 | fmt:golden-trace#set-v2-simulation-events, fn:MISSILE_ApplyDamage@0x005AD730, run:2026-10-16-combat |
| `ai.first.action` | [monsters/ai/overview § G](../../specs/monsters/ai/README.md#g-the-first-boundary) | 27 601 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-03-ai-3, run:2026-11-04-ai-r5 |
| `ai.first.seed` | [monsters/ai/overview § A](../../specs/monsters/ai/README.md#a-the-event-kinds-and-their-seeds) | 27 601 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-03-ai-3, run:2026-11-04-ai-r5 |
| `ai.decision.calls` | [monsters/ai/catalogue § Algorithm](../../specs/monsters/ai/catalogue.md#algorithm) | 11 364 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-15-ai-tour-1, run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3 |
| `ai.decision.call_count` | [monsters/ai/catalogue § Algorithm](../../specs/monsters/ai/catalogue.md#algorithm) | 11 364 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-15-ai-tour-1, run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3 |
| `ai.decision.skills_used` | [skills/dispatch § M](../../specs/skills/dispatch.md#m-monster-skill-use) | 11 364 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005DEAD0_MonAiUseSkill@0x005DEAD0, fn:sub_005DE000_MonAiUseSeqSkill@0x005DE000, run:2026-11-15-ai-tour-1, run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3 |
| `ai.decision.end_ctl` | [monsters/ai/overview § E](../../specs/monsters/ai/README.md#e-the-ai-state-on-the-unit) | 11 364 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-15-ai-tour-1, run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3 |
| `ai.decision.end_c4` | [monsters/ai/machinery § B](../../specs/monsters/ai/machinery.md#b-the-command) | 11 364 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-15-ai-tour-1, run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3 |
| `ai.decision.end_seed` | [monsters/ai/overview § A](../../specs/monsters/ai/README.md#a-the-event-kinds-and-their-seeds) | 11 364 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005B1740_MonAiEvent@0x005B1740, run:2026-11-15-ai-tour-1, run:2026-11-16-ai-tour-2, run:2026-11-16-ai-tour-3 |
| `frame.tick.end_game_seed` | [sim/frame § B](../../specs/sim/frame.md#b-gametick) | 401 | fmt:golden-trace#set-v2-simulation-events, fn:sub_0052D870_GameTick@0x0052D870, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3 |
| `frame.tick.ft1_seeds_digest` | [sim/frame § B](../../specs/sim/frame.md#b-gametick) | 401 | fmt:golden-trace#set-v2-simulation-events, fn:sub_0052D870_GameTick@0x0052D870, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3 |
| `frame.timers.due` | [sim/frame § I](../../specs/sim/frame.md#i-the-periodic-calls) | 401 | fmt:golden-trace#set-v2-simulation-events, fn:sub_0052D870_GameTick@0x0052D870, run:2026-11-04-frame, run:2026-11-04-frame2 |
| `frame.order.ue_count` | [sim/frame § D](../../specs/sim/frame.md#d-the-unit-events-the-control-the-pass-the-runners) | 401 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005414D0_GameRunUnitEvents@0x005414D0, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3 |
| `frame.order.ranks_digest` | [sim/frame § D](../../specs/sim/frame.md#d-the-unit-events-the-control-the-pass-the-runners) | 401 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005414D0_GameRunUnitEvents@0x005414D0, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3 |
| `frame.seeds.chained_entries` | [sim/frame § K](../../specs/sim/frame.md#k-what-the-frame-windows-test) | 401 | fmt:golden-trace#set-v2-simulation-events, fn:sub_0052D870_GameTick@0x0052D870, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3 |
| `frame.seeds.step_counts` | [sim/frame § J](../../specs/sim/frame.md#j-draws-per-pass-and-the-shared-seeds) | 401 | fmt:golden-trace#set-v2-simulation-events, fn:RNG_Step@0x0045C370, run:2026-11-04-frame2, run:2026-11-04-frame3 |
| `frame.seeds.missile_init_count` | [skills/missiles § C](../../specs/skills/missiles.md#c-the-damage-the-missile-carries) | 401 | fmt:golden-trace#set-v2-simulation-events, fn:sub_00555230_SUnitCreate@0x00555230, run:2026-11-04-frame2, run:2026-11-04-frame3 |
| `frame.seeds.missile_inits_digest` | [skills/missiles § C](../../specs/skills/missiles.md#c-the-damage-the-missile-carries) | 401 | fmt:golden-trace#set-v2-simulation-events, fn:sub_00555230_SUnitCreate@0x00555230, run:2026-11-04-frame2, run:2026-11-04-frame3 |
| `frame.seeds.draw_free_runs` | [sim/frame § F](../../specs/sim/frame.md#f-dispatch-the-event-tables-the-freeze-drop-kinds-6-and-11) | 401 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005414D0_GameRunUnitEvents@0x005414D0, run:2026-11-04-frame2, run:2026-11-04-frame3 |
| `frame.seeds.kd_drops` | [sim/frame § K](../../specs/sim/frame.md#k-what-the-frame-windows-test) | 401 | fmt:golden-trace#set-v2-simulation-events, fn:TC_ResolveDrops@0x0055A6D0, run:2026-11-04-frame2, run:2026-11-04-frame3 |
| `frame.seeds.unit_exits_digest` | [sim/frame § K](../../specs/sim/frame.md#k-what-the-frame-windows-test) | 401 | fmt:golden-trace#set-v2-simulation-events, fn:sub_005414D0_GameRunUnitEvents@0x005414D0, run:2026-11-04-frame, run:2026-11-04-frame2, run:2026-11-04-frame3 |

### 2026-12-19 — Phase 4 conformance spec sync (lane/s59c, spec-writer)

Updated [docs/specs/conformance/README.md](../../specs/conformance/README.md) (`updated: 2026-12-19`, `tags: {C: 73, I: 45, L: 2}`, `2` open questions; `depends_on` extended with `combat/to-hit`, `combat/damage`, `combat/reductions`, `combat/delivery`, `skills/dispatch`, `skills/missiles`, `monsters/ai/overview`, `monsters/ai/machinery`, `monsters/ai/catalogue` and `sim/frame`) to cover Set v2 (`combat,ai,frame`) alongside Set v1 (`world,drops,drlg`):

- **Purpose, What you run and The order:** added `golden/sample-v2.jsonl` (24 observed cases covering all 47 v2 fields), `workspace/golden-v2-full.jsonl` (77 226 observed cases, 488 327 compared fields, 0 different), `golden.py check SET --model` and `golden.py model` (scoped to `combat`, `ai`, `frame` and `world` cases), and expanded the stage diagram and bullets to eight stages showing that stages 4 to 8 (`drlg`, `drop`, `combat`, `ai`, `frame`) take their entry seeds, snapshots and boundary `oracles` as inputs and do not require world seeds.
- **Which spec section each field tests:** added `Combat events` (27 fields across 49 224 cases), `Monster AI decisions` (8 fields across 27 601 cases, documenting `first` vs `block` mode, ADR-0004 boundary `oracles`, and zero raw table bytes or image/stack/heap/`0xDEADDEAD` addresses), and `Server-frame slices` (12 fields across 401 slices / 1 134 frames, documenting predicted `Init(post.low)` missile seeds and zero game files read), and spelled out the 6 abbreviated v1 field names so all **79 of 79** `golden.py fields` patterns appear verbatim.
- **Mismatches, `quirks`, boundaries and Open questions:** added `combat`, `ai` and `frame` mismatch rules; added Combat, Monster AI and Server frame rows to the `quirks` stage table (every cited `Q<n>` verified against [docs/specs/quirks/README.md](../../specs/quirks/README.md)); removed the stale simulation-events gap under *What Sets v1 and v2 do not cover* while documenting Set v2's single-frame combat, AI boundary-oracle and frame-stream boundaries; and narrowed the first `[L]` open question to item-seed (G2/G3) and room-population (§ D–E) fields.
- **Research map and README sync:** rewrote the `conformance` row whole in [docs/specs/README.md](../../specs/README.md) (`updated 2026-12-19`, `C 73 / I 45 / L 2`, preserving the plan 0064 clean-room clause) and updated [README.md](../../../README.md) (`Scope`, `conformance` row date `2026-12-19`, and `0059` open-plan bullet).

### 2026-12-19 — Phase 4 review and plan close (architect)

- **`lane/a59p4` (Tier A review, `accept with fixes`, 4 fixes landed in `8691fe73`):** Set v2 simulation-event golden traces (`combat` 49 224, `ai` 27 601, `frame` 401: **77 226 observed cases**, **488 327 compared fields, 0 different** under `golden.py check --model`, 0 pointer leaks across all 27 601 AI cases, 24-case committed sample `docs/formats/golden/sample-v2.jsonl`, 22 unit tests OK).
- **`lane/s59c` (Tier A review, `accept`, 0 fixes):** `docs/specs/conformance/README.md` (`C 73 / I 45 / L 2`, all 79 `golden.py fields` patterns mapped, all cited `Q<n>` entries verified against `quirks`, `gate.py` GREEN).
- **Plan closed:** all four phases (format + tool, Set v1 `world,drops,drlg` of 5 073 cases, `conformance` spec, Set v2 `combat,ai,frame` of 77 226 observed cases + conformance sync) complete.
