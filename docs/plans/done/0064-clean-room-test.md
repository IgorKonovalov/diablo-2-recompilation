# 0064 — Clean-room test: implement the chain from the specs alone and score it on the golden traces

> **Status:** done (closed 2026-11-10 at the Phase 5 review; approved 2026-11-10 by the owner, as recommended: ADR-0032 accepted, S4 in and last)
> **Created:** 2026-11-10
> **Owner skill(s):** human, archivist, none (clean-room implementer, ADR-0032), architect, spec-writer
> **Related ADRs:** 0001-target-toolchain-evidence-sources, 0023-review-tiers-and-gate-first-fixes, 0032-clean-room-implementation-test

## TL;DR

**Question:** can someone who has only `docs/specs/`, `docs/tables/`, `docs/formats/` and the game's own tables
reproduce what the golden traces expect? Where they cannot, which spec sentence failed them? Fresh agents with no
project knowledge implement four slices of the core chain in a sandbox (ADR-0032), and `tools/golden.py check` scores
each one against plan 0059's v1 set. When this plan is done, each slice has a first-pass score (before the
implementer saw any check output) and a final score, and `docs/plans/0064-cleanroom/` holds the gap ledger. Every
ledger row is triaged, and the spec defects among them are fixed in the specs. A second fresh implementer then
reaches 0 mismatches on the fixed fields, or the remainder is named. No code enters git.

## Context

- **Why now.** Every research-map row the slices touch is `reviewed`. Plan 0059 Phases 1 to 3 are accepted: the format
  ([fmt:golden-trace](../../formats/golden-trace.md)), `tools/golden.py` (`emit`, `check`, `digest`), the v1 set of 5 073
  cases and the [conformance page](../../specs/conformance/README.md), which maps every field to the spec section it tests.
- **The slices**, smallest first, each a set of golden field prefixes and the specs that should suffice:

  | Slice | Fields (`--fields`) | Specs the implementer should need |
  |---|---|---|
  | S1 seeds | `chain.A`, `chain.B` | rng, rng/seeds, chain § A–B, data/excel (Levels) |
  | S2 drops | `chain.G1` | items/tc, items/quality, data/excel, rng |
  | S3 pools | `monsters.pool` | monsters/pool, data/excel, rng/seeds |
  | S4 DRLG | `drlg.maze`, `drlg.outdoor` | drlg/overview, drlg/maze, drlg/outdoor, drlg/warps § A–C (the act's links), rng, rng/seeds step 3 (the act seed), drlg/preset, drlg/room-tiles, formats ds1 and dt1, tables Levels, LvlMaze, LvlSub, LvlPrest (row widened at the S4 triage, row 24) |

- **Observed and predicted.** Only observed fields test the specs against the game. Predicted fields (S3, and parts of
  S1) test the specs against the project's own model, so a mismatch there may be the set's fault. The ledger records
  the case kind of each row.
- **Measure.** The first-pass score is the main result: the implementer writes the slice from the specs and runs the
  check once. Afterwards it may iterate, but every change after the first check must cite the spec sentence it now
  reads differently. A change it cannot tie to a sentence is a ledger row ("guessed from the diff"), not a fix.

## Phases

### Phase 0 — Accept ADR-0032
- **Owner skill:** human
- **What:** the owner accepts, amends or rejects ADR-0032 (a clean-room lane outside the four skills; code in
  `workspace/cleanroom/`, gap ledger in git).
- **Done when:** ADR-0032's status is `accepted` (or the plan is abandoned).

### Phase 1 — The sandbox
- **Owner skill:** archivist (no Ghidra, no slot)
- **What:** `tools/cleanroom.py` with these commands:
  - `make SLICE` builds a sparse worktree holding only `docs/specs/`, `docs/tables/`, `docs/formats/` and
    `docs/glossary.md`. It adds `workspace/cleanroom/<slice>/data/` with the extracted excel tables (and, for S4,
    the DS1 and DT1 files the slice needs), and `workspace/cleanroom/<slice>/cases.jsonl` with the slice's cases, inputs
    only (expected fields stripped).
  - `score SLICE CANDIDATE` runs `golden.py check --fields` for the slice's prefixes against the full set.
  - `audit TRANSCRIPT` lists every path the lane read outside its allow-list.
  - Also write the clean-room lane's standing brief (`docs/plans/0064-cleanroom/brief.md`): the rules of ADR-0032,
    the measure above, and the ledger's columns (slice, case kind, field or spec section, what was missing or
    ambiguous, what the implementer guessed, first-pass or later).
- **Outputs:** `tools/cleanroom.py`, its no-game tests, `docs/plans/0064-cleanroom/brief.md`.
- **Done when:**
  - `make S1` builds a tree in which `docs/findings`, `re`, `tools`, `.claude` and `Game.exe` are absent.
  - `cases.jsonl` has no expected field.
  - `score` on the project's own `chain.py gen` output gives 0 mismatches for S1.
  - `audit` flags a planted read of `docs/findings/`.
  - Review: Tier B.

### Phase 2 — Clean-room runs
- **Owner skill:** none (clean-room implementer, ADR-0032); one fresh agent per slice, Opus, briefed by the brief and
  the slice's row only
- **What:** each lane implements its slice in any language inside `workspace/cleanroom/<slice>/`, writes the candidate
  output in the golden format ([fmt:golden-trace](../../formats/golden-trace.md)), runs `score` once (first pass), may
  iterate under the measure's rule, and writes its ledger file `docs/plans/0064-cleanroom/<slice>.md`. Slices S1 and
  S2 run first, in parallel. S3 and S4 follow, so that S1's and S2's triage can fix shared specs (rng, data/excel)
  before them.
- **Outputs:** the four ledger files (in git), the code and candidate outputs (in `workspace/`, never in git).
- **Done when:** each slice has a ledger with its first-pass and final scores per field prefix, and every mismatch and
  guess is a row. `cleanroom.py audit` on the lane's transcript is clean. A lane that fails the audit is void and
  re-run.

### Phase 3 — Triage
- **Owner skill:** architect
- **What:** classify every ledger row into one of four classes:
  - spec defect (missing, ambiguous or wrong sentence);
  - missing finding (the spec states the gap honestly, but nothing fills it);
  - golden-set defect (a wrong or underspecified expected value, or a predicted field the model gets wrong);
  - implementer error (the spec was clear).

  Where a row is disputed between spec defect and implementer error, a second fresh implementer re-reads only that
  spec section and answers the one question. Spec defects go to the spec-writer as one backlog entry per spec, missing
  findings to the reverser, golden-set defects to the archivist.
- **Outputs:** a triage column in each ledger file; the backlog entries.
- **Done when:** every row has a class and, unless it is an implementer error, a backlog entry. The triage is
  delivered as a Tier A review of the Phase 2 ledgers.

### Phase 4 — Spec fixes
- **Owner skill:** spec-writer
- **What:** apply the spec-defect entries. Each fix states what the implementer could not know and cites the existing
  finding that already holds the answer. A fix that would need a new finding waits for the reverser's entry instead.
- **Outputs:** the specs named in the entries, their wiki pages where a restated sentence changed.
- **Done when:** every spec-defect entry is closed or routed. Review: Tier A.

### Phase 5 — Re-run
- **Owner skill:** none (clean-room implementer, ADR-0032)
- **What:** for each slice with fixed specs, a **new** fresh agent (not the Phase 2 one) implements only the fields
  whose rows were spec defects, from the fixed specs, under the same sandbox and measure.
- **Done when:** the fixed fields reach 0 mismatches on the first pass, or every remaining one is a new ledger row
  that Phase 3's rules triage. The plan's review records the per-slice first-pass scores before and after, and the
  plan closes.

## Open questions

- Whether S4 (DRLG) is in this plan or a follow-up. It needs the DS1 and DT1 readers to be built from `docs/formats`,
  which is a large job on its own. Recommended: in, but last, and cut first if S1 and S2 cost more than estimated.
- Whether the simulation events (plan 0059 Phase 4, v2) get a clean-room slice. Not until v2 exists.
- Model for the implementer: Opus by default. A Sonnet re-run of one slice would show whether a weaker reader needs
  more from the specs, but it is not required.

## Implementation log

_(lanes append dated entries as phases land: what was found, the confidence reached, surprises)_

### 2026-11-10 — Phase 1 (lane n64a, archivist)

Done: `tools/cleanroom.py` (`make`, `score`, `audit`, plus `reference` and `slices`), `tools/test_cleanroom.py` (14 no-game
tests), `docs/plans/0064-cleanroom/brief.md`.

- `make S1` builds `workspace/cleanroom/S1/` in 0.3 s: 163 files of docs/specs, tables, formats, glossary; `data/` with the
  184 excel files (copies; the S4 tiles are hard links); `cases.jsonl` (649 world cases, keys `id kind type inputs` only: no `expected`, `source`
  or `quirks`); `score.sh`; `MANIFEST.json`. `docs/findings`, `re`, `tools`, `.claude`, `.git` and any `Game.exe` are absent
  (checked at build). S2 (4 040 cases), S3 (612), S4 (384 cases, 2 539 DS1/DT1 files, 189 MB) build the same way.
- `score S1` on the project's own model (`cleanroom.py reference S1`, which calls `golden.world_expected`, i.e.
  `chain.py gen`): 62 035 fields compared, 0 different; S3 likewise 211 140 fields, 0 different. `audit` flags a planted
  Read of `docs/findings/`, a Bash `cat re/...`, a Grep with no path from a project cwd and a relative `../docs/findings`.
- Judgment calls: (1) the sandbox is a plain directory copied from the tracked files (no git worktree) with an empty git
  repository of its own (without it, `git show HEAD:docs/findings/...` run in the sandbox finds the project's history in
  the checkout above it; the check review found this, and `check_clean` now requires the sandbox to be its own top level),
  so there is no history or ref to read the findings from; the working tree is the source, so Phase 4 fixes show without a commit.
  (2) `docs/formats/golden/` (the committed sample, with expected values) is left out. (3) `score` cuts the full set to
  the slice (case types and field prefixes) before calling `golden.py check`, otherwise the other slices' cases count as
  missing; it logs each run to `<sandbox>/score-log.jsonl`, run 1 being the first pass, and refuses a malformed
  candidate without logging it. (4) `audit` assumed the Claude Code session shape (assistant lines with
  `message.content[].tool_use`, top-level `cwd`; checked on a real subagent transcript, 579 calls) and also reads bare
  `tool_use` lines and a JSON array; no tool calls found is exit 2. Relative Bash words are judged against the line's
  `cwd`, so a lane must use absolute sandbox paths (the brief says so); wild false positives are possible on odd shell
  words, false negatives on paths built by shell expansion or inside scripts the lane wrote and ran (the audit sees the
  command, not the script's own reads). The audit is a check, not enforcement (ADR-0032).
- Left: Phase 2 (clean-room runs). Before S1 and S2 start, `make` them and pass the brief plus the slice row only.
  Review: Tier B.

- **2026-11-10, Phase 2 slice S1 (orchestrator):** one fresh Opus implementer, 124 365 tokens, 19 tool uses. First pass
  62 035 fields, 0 different, 0 missing; final the same; ledger [S1](../0064-cleanroom/S1.md), 6 rows, all `first` (4
  unstated conventions of the golden format guessed right, the broken `score.sh`, dead links). The first `score.sh`
  call failed (path of the removed `lane/n64a` worktree); the orchestrator repointed it, and no check output had been
  seen. `cleanroom.py audit --slice S1` reports VOID with 6 paths, all false: words inside two heredoc bodies (the
  implementer's Python source and its ledger text); with the ledger folder and the harness's tool-results folder
  allowed, a manual read of each flagged call finds no read outside the sandbox. Run ruled valid; tool fixes filed for
  the archivist. Caveat for the triage: the implementer's session loaded the project's `CLAUDE.md` (the harness loads it
  for every subagent), which is a project map, not a finding.

- **2026-11-10, Phase 2 slice S2 (orchestrator):** one fresh Opus implementer on a sandbox rebuilt from `main` at
  `39854e16` (own git repository), 239 684 tokens, 49 tool uses. First pass 32 320 fields, 1 573 different, 0 missing
  (nodrop 1 113, item 136, quality 136, end_seed 127, pick 22, select 18, subtc 12, count 9; all cases observed); final
  (run 6) 0 different, but only after **fitting the killer's magic find from the printed diffs** (472 expansion, 250
  classic): no `drop` case input and no document gives it, and the ledger records it as guessed from the diff. Ledger
  [S2](../0064-cleanroom/S2.md), 16 rows. `cleanroom.py audit --slice S2` reports 4 paths: one shell variable assignment
  and three files the implementer wrote and read back in the shared session scratchpad (its own mismatch lists); a
  manual read of each finds no read of project material outside the sandbox. Run ruled valid. For the triage: the
  magic-find input (golden-set or spec defect) and the `nodrop` list shape (format doc, "per roll") carry 1 249 of the
  1 573 first-pass differences.

### 2026-11-10 — Phase 3 triage, slices S1 and S2 (lane n64t, architect; Tier A review of the Phase 2 ledgers)

**Verdict on the S1 and S2 ledgers: accept, 0 fixes.** Every first-pass difference of S2 is a row (rows 1 and 2 carry
`nodrop` 1 113 and quality 136; `item`, `end_seed`, `count`, `pick`, `select` and `subtc` run on after a wrong quality
roll on the same seed, and all reached 0 with rows 1 to 3 applied); S1 had none. The triage is the new last column of
[S1](../0064-cleanroom/S1.md) and [S2](../0064-cleanroom/S2.md). "Implementer error" is used as the plan defines it, *the
spec was clear*: in all five such rows the guess was right, and no row is a mistake by the implementer.

| Slice | Spec defect | Missing finding | Golden-set defect | Implementer error (no defect) | Rows |
|---|---|---|---|---|---|
| S1 | 0 | 0 | 5 (1 sandbox tool, already fixed; 4 format) | 1 | 6 |
| S2 | 1 | 1 | 10 (3 set, 7 format) | 4 | 16 |

Rulings on the two large S2 rows:

- **Magic find (rows 2 and 3): golden-set defect, to the archivist.** The specs are right: chain § Algorithm row G
  lists the killer's magic find as an input, and items/quality M1–M3 says how it is composed (stat 80, plus the
  owner's for a hireling). The kept logs hold it: `QKMF kmf=472` in every expansion chain2 log checked and
  `kmf=250` in the classic ones (`p2r2-s1-4861-r2-xn1`, `-4891-r2-cn1`, `-4901-r2-cm1`), with `QMF` agreeing, and
  `tools/quality.py` reads those lines, which is why the project's own replay never missed them. `tools/golden.py`
  `drop_case` reads only `TCR`, `PLAYERS`, `PARTY` and `CAP`, so the case drops the input. The implementer's fitted
  472 and 250 are the logged values. The conformance page's "the call's inputs (… source and killer) are given" is a
  wrong sentence until the set carries them (spec-writer entry, dependent on the archivist's).
- **`nodrop` shape (row 1): format defect (golden-set class), to the archivist.** items/tc D4 states correctly that
  `ScaleNoDrop` runs only when `NoDrop ≠ 0`; the field is not that call but the logger's `NDP` line at 0x0055A9D9,
  which every positive pick reaches, so a `NoDrop` 0 pick logs `[0, total]`. The format's "NoDrop scaling per roll",
  linked to items/tc § F, describes the scaling and not the list. Not disputed: the field is the format's to define.

Other rulings: S2 row 11 (the type test) is the one spec defect: items/quality S2 sends the reader to items/tc for
`IsType`, items/tc uses the test in I1 and H8 without defining it, and data/excel G2 likewise; the answer is in the
findings (items/0001 symbol table, archaeology/0002) and in items/affixes' C5c–C5d note. S2 row 14 is a missing
finding, not a spec defect: no finding states which words `TC_ParseItemCell` writes for a unique or set cell
(`tools/tc.py` models "index = the row's base, aux = the row", but a tool comment is not a statement). S1 rows 2 to 5
and S2 rows 4 to 10 are conventions the format leaves to `golden.py`; all were guessed right.

Backlog entries filed (7):

- archivist: [drop-cases-magic-find](../../backlog/archive/2026-11-10-architect-archivist-plan-0064-drop-cases-magic-find.md)
  (S2 rows 2–3: add the inputs, re-emit the set); [golden-trace-field-conventions](../../backlog/archive/2026-11-10-architect-archivist-plan-0064-golden-trace-field-conventions.md)
  (S1 rows 2–5, S2 rows 1 and 4–10, items (a) to (k)). S1 row 1 was already fixed and closed:
  [cleanroom-score-path-and-audit-heredocs](../../backlog/archive/2026-11-10-architect-archivist-cleanroom-score-path-and-audit-heredocs.md).
- spec-writer (one per spec): [items-tc-type-test](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-items-tc-type-test.md),
  [items-quality-type-test-link](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-items-quality-type-test-link.md),
  [data-excel-type-test-link](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-data-excel-type-test-link.md),
  [conformance-drop-inputs](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-conformance-drop-inputs.md)
  (waits for both archivist entries).
- reverser: [parseitemcell-unique-entry-words](../../backlog/archive/2026-11-10-architect-reverser-plan-0064-parseitemcell-unique-entry-words.md)
  (S2 row 14; static only; data/excel G4 and items/tc § A follow).

**Disputed rows, for a second fresh implementer** (the orchestrator runs it; this lane did not spawn one):

- S2 row 12, provisional class implementer error. Give the implementer items/quality § S1 (`cls`) and
  `docs/tables/ItemTypes.md` only, with the sandbox's `ItemTypes.txt` and `PlayerClass.txt`. Question: "For an
  ItemTypes row whose `Class` cell is `ama`, and for one whose `Class` cell is blank, what value does the record's
  `Class` byte hold, and is `Class < 7` true for each? Quote the sentence you used." If the answer needs a guess,
  the row becomes a spec defect for items/quality (name the `playerclass` index space beside S1).

No other row is disputed: rows where the format (an archivist document) is unclear are golden-set defects by the
plan's own class, not spec-versus-implementer questions.

**What S3 and S4 wait for.** None of the spec-writer entries touches a spec S3 or S4 reads: the data/excel change is
in § G (treasure classes), which neither slice uses, and rng and rng/seeds have no defect. So **no spec fix gates
S3 or S4.** They should wait for the archivist's format entry, items **(b)** (which fields a case holds; extra
candidate fields are not compared) and **(c)** (the digest's level set and canonical form): S3's `monsters.pool.*.N`
and `monsters.pool.digest` and S4's `*_digest` fields rest on exactly the conventions S1 had to guess. Rebuild the S3
and S4 sandboxes (`cleanroom.py make`) after that entry lands, and after the magic-find re-emit if it lands first, so
the sandbox's format doc and the full set match what `score` reads.

Left: Phase 4 (spec-writer, the four entries; the conformance one after the archivist's two), the archivist's two
entries, the reverser's one, the row 12 question; then S3 and S4 Phase 2 runs and their own triage. Phase 5 for S2
re-runs the `chain.G1.*` fields after the magic-find re-emit and the format entry, and for S1 the B1/B2 fields after
the format entry.

- **2026-11-10, Phase 3 disputed row S2-12 (orchestrator):** a fresh Opus reader given only items/quality § B,
  `tables/ItemTypes.md`, `itemtypes.txt` and `playerclass.txt` answered `ama` → 0, `< 7` true; blank → 0xFF, `< 7`
  false, but needed two guesses: `ama` = 0 from row order, and the compare's signedness (S1's "signed type,
  bounds-checked" is ambiguous for `Class`). It also found ItemTypes.md's Row identity rule ("a blank reference cell …
  stores 0") contradicting the layout's "blank → 0xFF". Row 12 reclassified **spec defect** (items/quality) plus a
  table-doc defect; entries `plan-0064-items-quality-s1-class-compare` (spec-writer) and
  `plan-0064-itemtypes-blank-class-vs-row-identity` (archivist).

- **2026-11-10 — Phase 3 follow-up: the two archivist entries (archivist, `lane/n64g`).** (1) *Magic find.*
  `tools/golden.py` `drop_case` now reads the `QKMF`, `QOMF` and `QMF` lines between each `QIN` and `QOUT` and writes
  `killer_mf` (the killer's stat 80) and `owner_mf` (its owner's, M3; a mercenary's or summon's own and owner's stay two
  inputs) into the case's inputs; the values must agree across the rolls of a call and `QMF` must equal `QKMF + QOMF`, or
  `emit` writes no case and counts the call failed. Re-emit: chain2 3 784 and items-chain 256 drop calls, 0 failed,
  `chain.py check` exit 0; every case id and expected value is as before (0 differ), 486 cases gain `killer_mf` (472 x 309
  expansion, 250 x 174 and 215 x 3 classic) and none has `owner_mf`. The v1 set joins to 5 073 cases, digest
  `878ea350…c1c0` (was `d73f29f6…9e08`; chain2 `c53820f3…8e03`, items-chain `98e27ab9…4213`, DRLG and predicted parts
  unchanged; the old parts merged still give the old digest, so the change is the inputs alone). The committed sample's
  one affected drop case gained its input. The reference scores 0 different: `cleanroom.py reference` S1 (62 035 fields)
  and S3 (211 140 fields) from `golden.world_expected`; the tool offers a reference for world slices only, so S2 and S4
  were scored with the new set as candidate (0 different, 32 320 and 1 820 fields). `test_golden.py` 16 tests OK
  (`test_drop_case_magic_find`). (2) *Conventions.* `docs/formats/golden-trace.md` § Conventions states items a–k from
  the code: the act number base 1, the acts and levels of observed and predicted worlds, that `check` ignores extra
  candidate fields, the digests' level set (levels 1 to 136) and canonical form, and the drop lists (`nodrop` one entry per
  positive pick, `[0, total]` for NoDrop 0: in all 4 040 calls `len(nodrop) = len(pick)`, 1 113 hold a NoDrop-0 entry; `pick`, `select`, `subtc`, `quality`),
  inputs `tc`, `players`/`party`/`cap`, `killer_mf`/`owner_mf`, context-only inputs and `g6a`. One difference from the
  entry's wording: the `quality` list holds a forced quality (`QOUT` is logged for it, `tools/tc.py`), though no v1 case has one. Both entries closed; the conformance entry
  is annotated, not closed. **Handoff:** the orchestrator rebuilds the S2 sandbox's `cases.jsonl` (`cleanroom.py make S2
  --force`) before the Phase 5 re-run, and rebuilds S1 for the new format text. Review tier B. Note for the reviewer: the
  first `cleanroom.py score` calls of this lane, run without `--out`, each appended a line to the default sandboxes'
  `score-log.jsonl` (S1, S2: the last line; S3, S4: the file did not exist before); see the lane report.

- **2026-11-10, Phase 2 slice S3 (orchestrator):** one fresh Opus implementer on a sandbox rebuilt from `main` at
  `41ef2867`, 111 116 tokens, 22 tool uses. Score log run 1 is lane `n64g`'s reference test (09:21 UTC, kept by
  `make --force`); the implementer's first pass is run 2: 211 140 fields, 0 different, 0 missing (all 612 cases
  predicted); no later run. Ledger [S3](../0064-cleanroom/S3.md), 6 rows, all `first`; the two that matter: the
  conformance page sends `mlvl.N` to monsters/pool § E while the value is § B4's region copy, and step C1's candidate
  counts are load-time bytes (0 in the shipped file). Audit: 1 path, an `ls` of the ledger folder after scoring (file
  names only, none opened); the harness's tool-results Read is allowed by the tool. Run ruled valid.

### 2026-11-10 — Phase 4 spec fixes, slices S1 and S2 (lane n64w, spec-writer)

Four spec-defect entries closed, each with what the implementer could not know and the finding that already held the
answer; no new finding was needed for any of them.

- **items/tc § K, the item-type test** (S2 row 11). The definition sat only in items/affixes C5c–C5d, outside the
  slice. § K now defines the closure, `ITEMS_IsType` (`type` then `type2` through `Equiv1`/`Equiv2`, `[I]`, items/0001
  symbol table, archaeology/0002 § 5) and `ITEMS_UnitIsType` (`[C]`, items/0005 tests (c)–(d) and the `GOLD_TYPE` run),
  and a blank `Equiv` storing record 0 (`[C]`, data/0004), which no test of these specs asks for (`[I]`). I1 and H8 call
  it by name. The walk's form (depth, a cycle, record 0 in the set) is a new `[L]` under *Open questions*, filed to the
  reverser ([entry](../../backlog/archive/2026-11-10-spec-writer-reverser-itemtypes-equiv-walk-form.md)); no stock test depends on it.
- **items/quality S2 and data/excel G2** link § K and name the function; S2 contrasts it with A2–A5 and S1.
- **items/quality S1** (S2 row 12): the `Class` byte is the `playerclass` row index `[C]` (PlayerClass § Row identity);
  it is a u8, so a blank `0xFF` is not `< 7` (reading `[I]`, items/0002 § 2; outcome `[C]`, the 1607 logged rows of
  quality 13), and "signed, bounds-checked" is the test of `rec.type`. The stored values are only 0–6 and `0xFF`, so
  the width and the logged rows decide the compare for every value the game can hold; no reverser entry was routed.
- **Quirks drift** (not a plan 0064 entry, done in the same lane): `quirks.py check` went from 46 errors (the 15 named,
  plus plan 0068 P4's new items/tc n1 and skills/dispatch n9–n10) to 0. Q72, Q175, Q271 and twelve items/tc citations
  re-pointed; Q475–Q527 (53 entries, C 19 / I 34) taken from the eight uncovered specs and the added notes; two notes
  skipped as not a trap. Registering the check in `tools/gate.py` is ready for the architect.

Wiki: items (S1's class key, the auto-TC "of that type"), game-data (the same), quirks (the counts). Research-map rows
of items/tc, items/quality, data/excel and quirks updated for their dates and counts. Tags: items/tc C 123 / I 66 /
L 7, items/quality C 72 / I 41 / L 1, data/excel C 146 / I 59 / L 2, quirks C 374 / I 162 / L 3.

Not done here: [conformance-drop-inputs](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-conformance-drop-inputs.md)
waits for the archivist's golden-set entries (lane n64g). Review: Tier A. Next: Phase 5 re-runs the S2 type-test and
class-key fields from the fixed specs.

### 2026-11-10 — Phase 4 review (architect, Tier A): accept with fixes (2)

Reviewed `lane/n64w` after merging `main` (n64g and plan 0068's close; the two conflicts, this log and S2.md rows 1–11,
kept both sides: main's archived golden-set links, the lane's archived type-test links). Mode 3 in full, with the
promotion re-check of the new `[C]`s: items/tc K1 (data/0004, 2026-10-12), K3 (items/0005 tests (c)–(d), 2026-10-14;
items/0001 tc 11, H2a), items/quality S1's row index (PlayerClass § Row identity) and outcome (items/0002 quality 13,
S2a): each rests on an earlier reviewed statement that says what the sentence says. The new `[L]` (how the walk is
built) sits under *Open questions* and its entry is addressed to the reverser. Anchors spot-checked with r2 on the pinned
`Game.exe`: `ITEMS_IsType` 0x00629A90, `ITEMS_UnitIsType` 0x00629BB0, `ITEMS_IsClassSpecific` 0x00629F70, all as named.

- **S1 signedness, the lane's judgment call: upheld.** 0x00629FCE is `cmp byte [eax + 0x21], 7`, then `sbb eax, eax;
  neg eax`: a carry test, unsigned below, so a blank `0xFF` gives 0; the signed, bounds-checked test is `rec.type`'s
  (`movsx word [rec + 0x11E]`, `jl`, `jge` against the count, 0x00629F9F–0x00629FB6). No reverser entry is needed. Fix
  (omission): the S1 note now names the compare and its address. What the implementer could not know: whether `0xFF`
  is −1 (`< 7`) or 255; items/0002 § 2 holds the reading.
- **Quirks sample**, 17 of the 53 new entries (Q475, Q476, Q477, Q478, Q481, Q488, Q489, Q493, Q497, Q498, Q499, Q503,
  Q508, Q510, Q521, Q525, Q527) against their notes: every tag matches. Fix (overclaim): Q488's "agrees with every live
  search on open ground" restored to the note's count, "all 118 live searches".
- **§ K, a lead for the reverser entry** (not a fix): r2 shows the test reads a precomputed bit matrix, skips a zero
  `type2` and returns 0 for an out-of-range `t`; written into
  [itemtypes-equiv-walk-form](../../backlog/archive/2026-11-10-spec-writer-reverser-itemtypes-equiv-walk-form.md) as a lead.
- **Gate:** `tools/quirks.py check` is clean after the merge (527 entries, 0 errors, about 0.2 s) and is registered as
  fast-tier rule E18 in `tools/gate.py` (each `quirks:` line one error, at its file line); `test_gate.py` passes.

Fix count: overclaim 1, omission 1. The conformance-drop-inputs entry the lane left waiting is unblocked now that n64g is
on `main`. Not merged; plan 0064 stays open for Phase 5.

- **2026-11-10, Phase 2 slice S4 (orchestrator):** one fresh Opus implementer on a sandbox rebuilt from `main` at
  `41ef2867`, 402 305 tokens, 101 tool uses. Score log run 1 is lane `n64g`'s reference test; the first pass is run 2:
  1 820 fields, 381 different, 0 missing (maze rooms_digest 50/50; outdoor preset_count 46, presets_digest 84,
  room_count 47, rooms_digest 84, seed_after 70; all 384 cases observed). Final run 12: 106 different, maze all right,
  22 outdoor cases (Act I levels 4–7) still differ. 12 runs, several fixes guessed or partly guessed from the diff (§ H6d
  road search, § H7 `OneOrTwo`, § H1 `A1CliffMark`). Ledger [S4](../0064-cleanroom/S4.md), 24 rows; notable: maze room
  order ("creation order" in golden-trace vs "newest first" in maze § Outputs), the `first_room_seed` input disagreeing
  with B1 in 45 of 50 cases, and the slice needing warps § A–C and rng/seeds step 3 outside its row. Audit clean.

### 2026-11-10 — Phase 3 triage, slices S3 and S4 (lane n64u, architect; Tier A review of the Phase 2 ledgers)

**Verdict on the S3 and S4 ledgers: accept, 0 fixes.** Every first-pass difference is a row: S3 had none; S4's 50
maze digests are row 1, and its 84 failing outdoor cases (Act I, levels 2–7) rows 13, 14 and 15. The triage is the new
last column of [S3](../0064-cleanroom/S3.md) and [S4](../0064-cleanroom/S4.md); "implementer error" keeps the plan's meaning,
*the spec was clear*.

| Slice | Spec defect | Missing finding | Golden-set defect | Implementer error (no defect) | Rows |
|---|---|---|---|---|---|
| S3 | 4 (1 conformance, 3 monsters/pool) | 0 | 1 (format) | 1 | 6 |
| S4 | 13 (12 outdoor, 1 conformance and plan) | 3 | 6 (2 set, 3 format, 1 sandbox) | 2 | 24 |

Rulings on the rows the orchestrator named:

- **S3 `mlvl.N` (row 1): spec defect, conformance.** monsters/pool is right: § B4 copies the region's `MonLvl`/`MonLvlEx`
  and § E is `MonsterLevel` per class. The conformance row points at § E; it goes into the open
  [conformance entry](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-conformance-drop-inputs.md) as item (3), so
  one spec lane fixes the page. **S3 C1 (row 2): spec defect, monsters/pool.** § Inputs and the notes say the counts are
  computed at load; C1's pseudocode reads them as record bytes, which are 0 in the file.
- **S4 maze room order (row 1): golden-set (format) defect, plus the same words on the conformance page.** maze § Outputs
  ("newest first") is right and the digest is over the logged list; golden-trace § Fields, `golden.py`'s field text and
  conformance row `drlg.maze.rooms_digest` all say "creation order".
- **S4 `first_room_seed` (row 2): golden-set defect, a tool bug.** `tools/golden.py` `observed_maze` hands the `Seed` object
  to `maze_replay.run`, which makes it R0's seed and steps it during growth, then writes it into the case. Recomputed over
  the 50 cases: each input is B1's seed (`Init(window_seed.low)`, one `Step`) stepped k more times, k = 0 in the five
  level-8 cases (no growth) and 1 to 5 in the other 45. The implementer's derivation from B1 is the right one.
- **S4 H6d (row 13): spec defect, carried from a wrong finding statement.** The bytes at 0x006F2854 (read from the pinned
  `Game.exe` through `tools/drlg.py`'s reader) are `01 00 FF 00`: `g_A1SearchDx` is `+1, 0, −1, 0`, dir 0 E, which agrees
  with `g_DirOctant` (verified: the spec's table of it is right). drlg/0008 and the spec both print `−1, 0, +1, 0`. The
  implementer's reading A is the code; it was chosen from the diff but is now anchored.
- **S4 H7 (row 14): spec defect, carried from an ambiguous finding statement.** The `s` step belongs to the else branch
  (the project model `tools/drlg.py` `one_or_two`, and every level-3 case); the spec's draw-sequence step 9 ("plus one
  more when `s` is 1") is wrong for the `(r & 3) = 0` branch.
- **S4 H1 and the 22 cases still failing (rows 15–16): missing finding.** No finding states `A1CliffMark`'s rule
  (0x00680070); drlg/0008 has only the one-line summary the spec copies. Probe (scratch, not in git): the implementer's
  final code with only its `a1_cliff_mark` replaced by a port of `tools/drlg.py`'s scores **0 different of 1 820** (its own
  code unchanged scores 106, as the ledger says). So the cliff mark alone carries the 22 cases. The implementer's H2 scan
  does not swap the bounds as the spec states (an implementer error with no effect on the square levels 4–7), and E2 is
  not involved. The rule is the reverser's to state; the spec follows.
- **S4 slice row (row 24): plan and conformance defect.** The plan's S4 row and the brief's copy are widened here (drlg/warps
  § A–C, rng, rng/seeds step 3, tables Levels, LvlMaze, LvlSub, LvlPrest); the conformance page's DRLG section is item
  (5) of the conformance entry.

Backlog entries filed (5) and annotated (1):

- reverser: [drlg-outdoor-statements](../../backlog/archive/2026-11-10-architect-reverser-plan-0064-drlg-outdoor-statements.md):
  (a) `A1CliffMark`'s rule, (b) `g_A1SearchDx` corrected, (c) `A1PlaceOneOrTwo`'s branches, (d) `LevelBorderAdj`'s `Vis ≠ 0`
  test. Static only. S4 rows 6, 13–16.
- archivist: [drlg-cases-and-pool-conventions](../../backlog/archive/2026-11-10-architect-archivist-plan-0064-drlg-cases-and-pool-conventions.md):
  (a) the `first_room_seed` emission and a re-emit, (b) maze list order, (c) maze `difficulty`, (d) digest frames,
  (e) the pool order, (f) file-name case, (g) tables/MonStats `MonStatsEx` width. S3 row 3 and 4, S4 rows 1–5 and 22.
- spec-writer, one per spec: [drlg-outdoor](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-drlg-outdoor.md) (14
  items; 1–4 wait for the reverser entry), [drlg-warps-border-adj](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-drlg-warps-border-adj.md)
  (waits for (d)), [monsters-pool-inputs](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-monsters-pool-inputs.md)
  (S3 rows 2, 4, 5), and items (3) to (5) added to
  [conformance-drop-inputs](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-conformance-drop-inputs.md).
- No new entry for drlg/maze: every maze row is the set's or the format's.

**Disputed rows, for a second fresh implementer** (the orchestrator runs it; this lane did not spawn one):

- S3 row 5, provisional spec defect. Give monsters/pool § B and § Inputs, data/excel and `tables/Levels.md` only, with
  `levels.bin`. Question: "How many levels does the pool loop of § B3 visit, and where would a reimplementation read that
  number from the data files? Quote the sentence you used." If a quoted sentence answers it, the row is an implementer
  error and item (3) of the monsters/pool entry is dropped.
- S4 row 7, provisional spec defect. Give drlg/outdoor § C only. Question: "A level's adjacency list already holds two
  nodes, on sides 1 and 3. `LevelAdjInsert` adds a node on side 2. Where does it go, and does C2's order hold for every
  insert? Quote the sentence." If the note and C2 answer it without a guess, the row is an implementer error and item (5)
  of the outdoor entry is dropped.
- S4 row 20, provisional implementer error. Give drlg/outdoor § H0 only. Question: "For level 2 with `B.dir[i]` = 0 and
  `B.dir[i + 1]` = 0, is row 6's flag ORed in? What do the `—` cells of `not1` and `not2` hold? Quote the sentence." If the
  answer needs a guess, the row becomes a spec defect (one more item for the outdoor entry: write `none` or the stored value).

**Phase 5 scope, once Phase 4 lands.** A new fresh implementer per slice, the sandbox rebuilt (`cleanroom.py make --force`)
after the entries it depends on close:

- **S1:** `chain.B1.*`, `chain.B2.*` (the digest's conventions; already due from the S1/S2 triage).
- **S2:** `chain.G1.*` (the magic-find inputs and the type test; already due).
- **S3:** `monsters.pool.mlvl.*`, `monsters.pool.region.*`, `monsters.pool.digest`, after the conformance item (3), the
  monsters/pool entry and the archivist's (e). S3's first pass was already 0 different, so its measure is the ledger: the
  run passes when no row needs the worked example's tool output or a guess on C1.
- **S4:** the whole slice, `drlg.maze.*` and `drlg.outdoor.*`, after the reverser entry, then the outdoor and warps entries
  and the archivist's (a)–(d) and re-emit, under the widened slice row. Act I (levels 2–7: H1, H6d, H7) is the test of the
  fixes; Acts III to V re-test the rows guessed right (G4, J5, L4–L6). The maze half re-tests only the format and the
  input. Expect 0 different on the first pass; any residue is a new ledger row.

Left: the five new entries and the three conformance items; the three disputed-row questions; then Phase 4 for S3 and S4
and Phase 5. Review: this entry is the Tier A review of the S3 and S4 ledgers; fix count 0.

- **2026-11-10, Phase 3 disputed rows S3-5, S4-7, S4-20 (orchestrator):** one fresh Opus reader each, given only the
  named spec sections (and, for S3-5, `tables/Levels.md` and `levels.txt`). All three needed at least one guess, so
  all three are **spec defects**: S3-5 (B3's `levelCount` tied to the state row by name only; the address equality
  unstated) added to `plan-0064-monsters-pool-inputs`; S4-7 (insert order past one node, and the one-node quirk's
  placement) and S4-20 (no legend for the "—" cells of `not1`/`not2`) added to `plan-0064-drlg-outdoor`.

- **2026-11-10, `lane/n64h` (archivist): the golden-set and table-doc entries.** Closed `…drlg-cases-and-pool-conventions` (a)–(g) and `…itemtypes-blank-class-vs-row-identity`; annotated (not closed) the spec-writer conformance entry.
  (a) `golden.py observed_maze` now writes `first_room_seed` before `maze_replay.run` steps it. Re-emitted the DRLG part (112 contributing logs, `systemd-run` 4 GB scope; an unchanged-code run first reproduced the old digest) and the v1 join: 45 of the 50 maze cases changed, only in that input; the five level-8 cases (no growth) did not; all 50 now equal B1 (`Init(window_seed.low)`, one `Step`) by script. Id, source and every expected value of all 5 073 cases are unchanged (compared case by case). New digests: DRLG `1467496f…ab660`, v1 `51cf5574…bf369` (the chain2, items-chain and predicted parts did not change); the committed sample's 3 maze cases follow (2 changed, digest `1d983862…93ef`); `tools/test_golden.py` gained a B1 test over the sample (17 tests OK). The local `workspace/golden-drlg.jsonl` and `golden-v1-full.jsonl` were replaced (the old ones are kept in the lane's scratch). Nothing under `workspace/cleanroom/` was touched and no `cleanroom.py` was run.
  (b) maze order: "newest first, in list order" in golden-trace § Fields and `golden.py`. (c) decided: no `difficulty` input on a maze case; the 12 v1 maze levels (8–12, 34–36, 47–49, 65) have equal `Rooms`, `Rooms(N)`, `Rooms(H)` (by script), stated in § Fields. (d) frames: absolute tiles, the preset rect origin of the `PRC` line, the room rect origin of the `RL` line. (e) pool order: kept (`isSpawn`) entries in append order. (f) stated in formats/mpq (paths compare case-insensitively); `cleanroom.py make` unchanged. (g) MonStats `MonStatsEx` is a 16-bit signed index in the doc; no blank row among the 734, so no −1 occurs.
  ItemTypes: byte check over the 103 records: blank `Class` 85 of 85, `StaffMods` 94 of 94 and `StorePage` 28 of 28 store `0xFF`; the six reference columns to `itemtypes` and `bodylocs` store 0. The row-identity rule now says so (the "no empty-key row in the target" reason is `[I]`).
  Judgment calls for the reviewer: (c) chose "state, not add"; the outdoor "creation order" wording was kept. Review: Tier B (no statement taken from a finding). Left: the spec-writer's page text (conformance entry items 1–5).

### 2026-11-10 — Phase 3 follow-up: the three reverser entries (lane n64r, reverser, static)

Static only (r2 and objdump on the pinned `Game.exe`; no slot, no Ghidra run). Three entries closed:

- [drlg-outdoor-statements](../../backlog/archive/2026-11-10-architect-reverser-plan-0064-drlg-outdoor-statements.md) (S4 rows
  6, 13–16), [drlg/0008 § Plan 0064 statements](../../findings/drlg/0008-outdoor.md#plan-0064-statements-2026-11-10):
  (a) `A1CliffMark` (0x00680070) as pseudocode with an address per test, `[C]`: the second source is `tools/drlg.py`'s
  `a1_cliff_mark` and its kept check run:2026-10-15-drlg-outdoor; new `tools/cliff_cover.py` re-scores that check with a
  transcription of the code in place of the model's (572 211 checks, 0 mismatches) and counts the branches (80 walks,
  70 runs, 38 marked; three exits unreached, one of them dead code, `[I]`). (b) `g_A1SearchDx` corrected in place in
  § 16.3 (`01 00 FF 00`, `+1, 0, −1, 0`, dir 0 E). (c) `OneOrTwo`: the `s` step and `Near(49)` are in the else branch
  only, § 8 rewritten. (d) `LevelBorderAdj` tests `Vis ≠ 0` (0x006776D6) before `Warp` −1; a control without the test
  scores 22 600 mismatches, so the logs separate the readings; drlg/0007's table row raised I → C. Experiments addendum
  under run:2026-10-15-drlg-outdoor; outputs and manifest in `workspace/logs/n64r/`.
- [parseitemcell-unique-entry-words](../../backlog/archive/2026-11-10-architect-reverser-plan-0064-parseitemcell-unique-entry-words.md)
  (S2 row 14), [data/0001 § Plan 0064](../../findings/data/0001-excel-loader.md#plan-0064-2026-11-10-the-entry-words-of-a-unique-or-set-cell):
  `index` = the items record of the row's base code (0 on a miss), `aux` = the name-link hit itself (no offset). `[I]`:
  only the edited forced run reaches it (ADR-0010).
- [itemtypes-equiv-walk-form](../../backlog/archive/2026-11-10-spec-writer-reverser-itemtypes-equiv-walk-form.md),
  [items/0001 § Plan 0064](../../findings/items/0001-tc-resolution.md#plan-0064-2026-11-10-the-item-type-test-and-its-equiv-matrix):
  the matrix is built once by `ITEMS_LoadItemTypes` through `sub_00638CD0_ItemTypeIsOf` (depth-first, `Equiv1` ≤ 0
  skips `Equiv2`, depth bound 124, no visited set); bit 0 is set in every row. New `tools/itypes_equiv.py`: on the
  stock table no cycle, longest chain 4, and the matrix equals the closure plus bit 0. Four `re/symbols.csv` rows added
  (`sub_00629B50_ItemTypeMatrixTest`, `sub_00638CD0_ItemTypeIsOf`, `g_ItemTypeEquivStride`, `g_pItemTypeEquivBits`, all I).

Routed to the spec-writer: the existing [drlg-outdoor](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-drlg-outdoor.md)
entry, items 1–4, and [drlg-warps-border-adj](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-drlg-warps-border-adj.md)
(both annotated: the reverser side is done). No spec-writer entry existed for data/excel G4 and items/tc § A or for
items/tc § K1, so one new entry carries both:
[plan-0064-item-cell-words-and-equiv-matrix](../../backlog/archive/2026-11-10-reverser-spec-writer-plan-0064-item-cell-words-and-equiv-matrix.md).
Archivist: [itemtypes-equiv-walk-lead-answered](../../backlog/archive/2026-11-10-reverser-archivist-itemtypes-equiv-walk-lead-answered.md)
(tables/ItemTypes' open `[L]`). The S4 re-run of Phase 5 now waits only on the spec-writer and archivist entries.
`backlog.py close` rewrote one link in `docs/specs/items/tc.md` to the archived entry (mechanical; no spec text changed).
Review: Tier B.

### 2026-11-10 — Review of lane n64r (architect, Tier A; the ADR-0023 audit)

Verdict: **accept with fixes (4)**; no reject-grade problem. Audit of `lane/n64r`: no Tier B check ran on it (this review
stands in), and none of the fixes is reject-grade. Ledger cell: `audit of lane/n64r: overclaim 2, misread 1, wrong anchor 1`.

Checked: `tools/cliff_cover.py` re-run under `systemd-run --user --scope -p MemoryMax=4G` on the 11 logs: 572 211 checks,
0 mismatches, every branch counter equal to the kept `cliff-cover.txt` (only the per-log lines' order differs); the
control output is kept (22 600 mismatches of 513 215, 948 empty-slot nodes) and the manifest passes. r2 on the pinned
`Game.exe`: the bytes at 0x006F2854 (`01 00 FF 00`) and 0x006F2850, the `movsx` reads at 0x00681668/0x0068166F,
`A1PlaceOneOrTwo` 0x006804E0–0x0068056E (the `je 0x0068055B` pair, the `s` test at 0x0068051B, `lea edx, [ebx + 0x31]`),
`LevelBorderAdj`'s `test eax, eax; je` at 0x006776D6 and `cmp …, −1` at 0x006776DA, `A1CliffMark`'s run loop
0x006800E4–0x00680150 and `or [ecx], 0x20` at 0x00680170, `ItemTypeIsOf` 0x00638CD0–0x00638D77 (t ≤ 0 → 1 first,
`cmp ecx, 0x7C; jg` after the pop, `jle` on `Equiv1` before `Equiv2` is read, `0x200`-byte stack, no visited set), the
matrix loop from i = t = 0 (0x0063937B–0x006393C2), and `TC_ParseItemCell`'s stores 0x006545E7/0x006545ED with the
unique branch's `jmp 0x006545E7` at 0x00654598: all as written. Call counts recounted from an objdump listing: 5, 318,
12, and 1 for `ItemTypeIsOf`. The `backlog.py` rewrite in items/tc is the one link to the archived entry, no text
changed; the routing (two spec-writer entries annotated, one new spec-writer and one archivist entry, the earlier
items-tc-type-test entry being closed) is right.

**`OneOrTwo` ruling.** A probability that no call took the branch is not a count of the cases that separate the readings
(reverser review-fixes 10), so it does not carry a `[C]` by itself. The count was cheap: `tools/cliff_cover.py`
revision 2 adds `--count-one-or-two`; 26 of the 100 `s` = 1 calls took `(r & 3) = 0`, so `ODD` separates the readings
at 26 calls and the `[C]` stands on that count (output `workspace/logs/n64r/one-or-two-count.txt`, manifest updated).

Fixes:
1. overclaim: drlg/0008 § Plan 0064 (c) rested its `[C]` on the 3·10⁻¹³ argument; now the kept count of 26.
2. overclaim: drlg/0008 § Plan 0064 (a)'s `[C]` rule stated the left-going and back-at-start exits without scoping them
   to the `[I]` bullet below it (no log takes them); scoped in the sentence.
3. misread: items/0001 § Plan 0064 *Cycles* said any cycle through a two-parent row grows the stack to the bound; only
   one that continues through `Equiv2` (popped first) does; one through `Equiv1` hangs like a one-parent cycle once the
   `Equiv2` branch ends. Rewritten.
4. wrong anchor: `tools/cliff_cover.py`'s docstring cited "drlg/0008 § 8.1", which does not exist; now § Plan 0064 (a),
   (c), (d). The experiments addendum records revision 2's sha256 and the new output.

### 2026-11-10 — Phase 4 spec fixes, slices S3 and S4, part 2 (lane n64x, spec-writer)

Two spec-defect entries closed, one annotated; every fix states what the implementer could not know and cites the finding
or doc that already held it. Where none did, the point went to a new reverser entry, not into the spec.

- **monsters/pool** ([entry, closed](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-monsters-pool-inputs.md); S3
  rows 2, 4, 5 and the row-5 probe). C1: the counts at `+0x033`/`+0x034` are load-time bytes, 0 in `levels.bin`; a file
  reader computes them as the leading non-negative slots (pseudocode comment, diagram, a `[C]` and an `[I]` step note:
  Levels § Fields with no `.txt` column, monsters/0001 § 3). B3: the state table names `levelCount` = `g_nLevels` at
  `0x0096C88C` (`g_pDataTables+0xC5C`), the `levels.bin` u32 count, 137 stock, and a step note ties the loop to it
  (`[I]`, data/0001 § 5, data/excel B1 and C1), with the 136-regions-per-game count `[C]`. D1: "none" is a `MonStatsEx`
  outside `[0, nMonStats2)` read signed, the form of the same lookup inline in `MonSpawnTry` (`[I]`, monsters/0002 § 6);
  unreached on stock data (`[C]`, table survey); the Inputs row now says signed, as tables/MonStats does. The getter's
  own test is a new `[L]`, filed as [monstats2rec-bound-test](../../backlog/archive/2026-11-10-spec-writer-reverser-monstats2rec-bound-test.md).
- **conformance** ([entry, closed](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-conformance-drop-inputs.md);
  S1 rows 4–5, S2 rows 2–3, S3 row 1, S4 rows 1 and 24). § Drops names `killer_mf` and `owner_mf` (items/quality § C,
  absent = 0) and links golden-trace § Drop cases; the B2 digest row and mismatch item 4 link the format's level set, order
  and canonical form; `mlvl.N` points at pool § B, B4; the maze digest row links the format's list order (newest first);
  `first_room_seed` follows from `window_seed` (maze B1); a new paragraph names what an outdoor case needs besides its
  inputs (warps § A–C, rng/seeds step 3, the Levels/LvlPrest/LvlSub columns, formats/ds1).
- **drlg/outdoor** ([entry, annotated](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-drlg-outdoor.md)), items 5
  onward and probe rows 7 and 20. Done: § C (5, row 7: the insert's one-node compare and skipped head `[I]`, C2's full
  order as the reimplementation's rule with S4a's count and the side 1, 3 + 2 example `[I]`, C2's `[C]` scoped to the
  compare and the within-side order the ring reads); J2a (6: `RectGapTest` defined, drlg/0007 § 3, drlg/0006 § 2);
  G4 in part (7: the variant stride `(g.w + 1)·(v + 1)` `[C]`, and "63 means any" = `baseDef + wildcard` `[I]`, drlg/0008
  § 7); H6/H6e (12: no jitter call, so no draw, for a failed search `[I]`, drlg/0008 § 8 and § 16.3); F1 (13: level 3
  falls through to the shuffle `[I]`, drlg/0008 § 6); H0 (row 20: rows 6–14 store `not1` = `not2` = 0, a `[C]` legend).
  Routed to the new [plan-0064-outdoor-unstated-steps](../../backlog/archive/2026-11-10-spec-writer-reverser-plan-0064-outdoor-unstated-steps.md)
  and stated as one `[L]` under *Open questions*: the rest of (7), (8) L5, (9) L4/L6, (10) J5, (11) H3, (14) C5, and
  where the insert puts a node that sorts before the head. **Items 1–4 (H6d, H7, H1, C1) not touched**: they wait for
  lane n64r's [drlg-outdoor-statements](../../backlog/archive/2026-11-10-architect-reverser-plan-0064-drlg-outdoor-statements.md).
  `…drlg-warps-border-adj` not done (it waits for n64r's (d)).

Judgment calls for the reviewer: (a) H0's stored zeros are not printed in drlg/0008 (§ 16.3 shows `—`); I read them
with `tools/drlg.py`'s `_lx_ints(0x6F1258, 90)`, the reader § 16's tables are `[C]` by (the S3/S4 triage read 0x006F2854
the same way), wrote them `[C]`, and asked the reverser to print them (entry item (g)). (b) H6's "failed search draws
nothing" is `[I]` from the finding's "after a found path" wording; the map-seed-45 failure matched under the model, but no
finding says the failed road drew nothing, so I did not raise it. (c) The new pool `[L]` and its entry are low priority:
no stock class reaches the "none" exit.

Wiki: monsters (the load-time counts), levels (the outdoor steps not yet in a finding); both `based_on` dates. Research-map
rows of monsters/pool, drlg/outdoor and conformance rewritten. Tags: monsters/pool C 102 / I 22 / L 4, drlg/outdoor C 184 /
I 23 / L 3, conformance C 22 / I 38 / L 2. No Reimplementation note added or renumbered (quirks unchanged). Review: Tier A.
Next: Phase 4 part 3 (outdoor items 1–4 and warps-border-adj) after n64r; then Phase 5 for S3 and S4.

**2026-11-10, Phase 4 part 2 review (`lane/n64x`, Tier A, architect): accept with fixes (3).** Main had not moved
since the branch point (no merge). Promotion re-check of the new `[C]`s: H0's zeros (r2 `pxw` at 0x006F1258 reads
rows 6–14 as `{2, 0, 0, …}`, and every logged `O.flags` window matched with those values: **ruling (a), `[C]` stands**);
G4's stride (drlg/0008 § 7, `srcX = (g.w + 1)(v + 1)`, every logged stamp reproduced); J2a (`RectGap` read at
0x0066B800–0x0066B840, drlg/0006 § 2 and drlg/0007 § 3); C's within-side order; pool B3's 136 regions, C1's
load-time counts (tables/Levels no-column row, monsters/0001 § 3) and D1's table survey (MonStats `MonStatsEx` 0..603
in 734 rows, `monstats2` 609). Anchors spot-checked with r2: `g_nLevels` = 0x0096BC30 + 0xC5C = 0x0096C88C and the build's
bound at 0x00547A19; `MonSpawnTry`'s inline lookup at 0x005B2A66/0x005B2A72/0x005B2A8B (ruling (c): D1 cites it rightly,
and `MonStats2Rec` itself tests the same two bounds plus the class; the r2 reading is added to the entry as a lead);
`A1Paths`' `je 0x681477` at 0x0068145B skips `A1PathJitter` (0x00681472) on a failed search. Each fix names what the
clean-room implementer could not know and cites its finding. Fixes: (1) under-claim, **ruling (b) overruled**: H6's
"a failed search makes no draw" raised to `[C]`; the map-seed-45 Black Marsh failure (drlg/0008 § H5e) was followed by
the remaining roads' jitter and level 6's waypoint and shrine draws, all matched (0 mismatches over the batch) by a
model that makes no draw for the failed road, so one extra `Step` would have shown; the two bullets merged, drlg/outdoor
C 184 / I 22 / L 3. (2) overclaim: F1's new "no such cell: on to the shuffle" comment sat under F1's `[C]` header with
no case behind it; now marked as read from the code, pointing at its `[I]` step note. (3) misread: H0's "no level has
id 0" (level 0 is *Null*) now says `L` is an Act I `DrlgType` 3 level, never level 0. Noted, no fix: wiki/levels lists
Act I's cliff-marking rule among the steps not yet written, which drlg/outdoor H1 does not yet say; part 3 (items 1–4,
after `lane/n64r`) settles it. Ledger: spec-writer row accept with fixes (Tier A, 3), under-claim 1, overclaim 1,
misread 1. Plan stays open.

### 2026-11-10 — Phase 4 spec fixes, part 3 (lane n64y, spec-writer)

Three spec-defect entries closed from the reverser's findings now on `main` (lane n64r); every fix names what the
clean-room implementer could not know and cites the finding. No new finding was needed and no new `[L]` was written.

- **drlg/outdoor items 1–4** ([entry, closed](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-drlg-outdoor.md);
  S4 rows 6, 13–16), from [drlg/0008 § Plan 0064 statements](../../findings/drlg/0008-outdoor.md#plan-0064-statements-2026-11-10).
  (1) H6d: `g_A1SearchDx` `+1, 0, −1, 0` (bytes `01 00 FF 00`), dir 0 E, 1 S, 2 W, 3 N, with the `movsx` reads; the spec had
  copied § 16.3's flipped table. (2) H7a: `OneOrTwo` as pseudocode, the `s` step and `Near(49)` on the else branch only,
  `[C]` on the 26 separating calls; draw-sequence step 9 rewritten. (3) H1a: `A1CliffMark` as pseudocode in my own
  structure (start tests, run exits, `last`, marking, the `done` flag before the exits, signed compares), `[C]` with the
  branch counts and the clean-room separation; the left-going and back-at-start exits `[I]`. H1's line points to it.
  (4) C1, the § C sentence and the Inputs `Vis`/`Warp` row: `Vis ≠ 0` tested before `Warp` −1, an empty slot makes no
  node, with the control's 948 nodes and 22 600 mismatches `[C]`. Two Reimplementation notes added (n13 the empty slot,
  n14 `OneOrTwo`'s one-branch draw) and taken as quirks Q528 (class 6) and Q529 (class 5).
  Routed items (7)–(11), (14) and the before-head insert stay in
  [plan-0064-outdoor-unstated-steps](../../backlog/archive/2026-11-10-spec-writer-reverser-plan-0064-outdoor-unstated-steps.md)
  (annotated: the reverser files a spec-writer entry when it closes).
- **drlg/warps § A1** ([entry, closed](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-drlg-warps-border-adj.md)):
  the same `Vis ≠ 0` test and empty-slot case, (d)'s anchors and control.
- **data/excel G4, items/tc § A and § K** ([entry, closed](../../backlog/archive/2026-11-10-reverser-spec-writer-plan-0064-item-cell-words-and-equiv-matrix.md)):
  G4's unique and set steps write `index` (the base code's items record, 0 on a miss) and `aux` (the row, no offset),
  `[I]` by ADR-0010 ([data/0001 § Plan 0064](../../findings/data/0001-excel-loader.md#plan-0064-2026-11-10-the-entry-words-of-a-unique-or-set-cell));
  § A's layout glosses and a step note tie `aux + 1` to H4. § K: K1 is the load-time matrix and `TypeIsOf`'s walk
  (`[I]`), with notes on bit 0 in every row, cycles, the stock table's shape (`[C]`) and the closure-plus-bit-0
  equivalence on stock data (`[I]`); K2/K3 give the guards and `type2` tests; the *Open questions* `[L]` struck
  ([items/0001 § Plan 0064](../../findings/items/0001-tc-resolution.md#plan-0064-2026-11-10-the-item-type-test-and-its-equiv-matrix)).

Wiki: levels (the cliff-marking rule no longer listed as unwritten; an Act I cliff-marking sentence; the seam
definition with the empty slot; `based_on` warps 2026-11-10), game-data (a named entry's two words, read from the code),
items (the type test's load-time table, by the code), quirks (529 entries, class 5 144/118, class 6 135/104). Glossary
*Seam* updated. Research-map rows of items/tc, drlg/outdoor, drlg/warps, data/excel and quirks rewritten. Tags:
drlg/outdoor C 191 / I 23 / L 3, drlg/warps C 104 / I 16 / L 1 (unchanged), data/excel C 146 / I 60 / L 2, items/tc
C 125 / I 75 / L 6, quirks C 376 / I 162 / L 3. `quirks.py check`: 529 entries, 0 errors.

Judgment calls for the reviewer: (a) K3's header carries `[C]` for its answers only, the guards and the `type2 > 0`
test inline `[I]`; (b) the H1a pseudocode re-expresses the finding's loop with named booleans (`start`, `seam`), the
same tests and order; (c) the two new notes and quirks were optional; I added them because both are traps the S4
implementer hit. Review: Tier A. Next: Phase 5 re-runs S2's entry-word and type-test fields and S4 from the fixed specs;
the S4 rows routed to the reverser stay out of the re-run until that entry lands.

- **2026-11-10, Phase 5 re-runs S1, S2, S3 (orchestrator):** three new fresh Opus implementers (not the Phase 2 ones),
  each in a sandbox built from `main` after the Phase 4 parts 1–2 and the golden fixes (`workspace/cleanroom/S1r`,
  `S2r`, `S3r`, built with `--out` because `make --force` keeps the old code; `score.sh` patched to log there; entry
  `cleanroom-rerun-sandboxes` to the archivist). Each implemented its whole slice. **First pass = final, 0 different,
  one run each:** S1 62 035 fields (94 103 tokens), S2 32 320 fields (185 344 tokens; before: 1 573 different, and the
  final 0 needed a fitted magic find), S3 211 140 fields with no guess on a scored field (118 810 tokens). Audits clean.
  Ledgers [S1-rerun](../0064-cleanroom/S1-rerun.md) (6 rows), [S2-rerun](../0064-cleanroom/S2-rerun.md) (11 rows),
  [S3-rerun](../0064-cleanroom/S3-rerun.md) (4 rows): only guesses that came out right or paths no case reaches; S2's
  unique-entry base item and Equiv walk are the items part 3 (`lane/n64y`) is writing in. S4's re-run follows part 3.

### 2026-11-10 — Phase 4 part 3 Tier A review (`lane/n64y`, architect): accept with fixes (2)

Mode 3 in full, with the promotion re-check of every `[C]` imported from drlg/0008 § Plan 0064 (a)–(d), data/0001
§ Plan 0064 and items/0001 § Plan 0064 (Tier A reviewed today as the `lane/n64r` audit). The imports are faithful:
H6d's bytes `01 00 FF 00` and the `movsx` reads, H7a's else-only `s` step (100 calls, 26 on the `(r & 3) = 0`
branch), C1 and warps A1's `Vis ≠ 0` before `Warp` −1 (948 nodes, 22 600 of 513 215), K1's stock-table `[C]` (103
records, no cycle, chain 4); G4's and § A's entry words and K1's walk stay `[I]` as the findings hold them. **H1a**
compared line by line with the finding's block: the named booleans keep every test and its order (start tests `A`/`B`
with both seam bits; `done` before the exits; the down, left, `seam(w)`, `seam(n)` exits; the two corner tests with
`seam(n)`; `w ← n` then the back-at-start exit; marking `v` … `last` inclusive and `0x20`; `v ← w.next`, the `done`
return, `prev ← w`, the head return). r2 on the pinned `Game.exe` (`pd` at 0x00680070) agrees: 0x006800AA `jge`,
0x006800B2 `jle`, the `[eax + 0xC]` / `[ecx + 0xC]` bit tests for `A`; 0x006800C4 / 0x006800CC `jle` for `B`;
0x006800F0 `cmp eax, [ebp − 0x14]` then 0x006800F5 `mov [ebp − 0xC], ebx` before the `jl` / `jg` exits
(0x006800FB–0x00680111); the corner pairs at 0x00680115–0x0068013F. Each change states what the implementer could not know (the flipped dx table,
the one-branch draw, the empty slot, the entry words, the load-time matrix). Judgment calls: (a) K3's split is right in
shape, but its `[C]` sentence named the mechanism; (b) the named booleans are accepted; (c) n13/n14 and Q528/Q529 are
accepted (both are traps S4 hit). Fixes: (1) overclaim: K3's "the unit test is the same matrix" under `[C]`; the runs
confirm the closure's answers, and the matrix (equal to closure plus bit 0 on stock data) is K1's `[I]` reading; now
"answers as the closure", the matrix pointed to K1. (2) omission: H1a's `[C]` note gave the branch counts and the
clean-room separation but not its second source; it now states the reference model's 0 mismatches on the run and the
transcription's 572 211 checks, 0 mismatches (drlg/0008 § Plan 0064 (a)). Ledger: spec-writer row accept with fixes
(Tier A, 2), overclaim 1, omission 1. items/tc now C 125 / I 76 / L 6 (fix 1 adds the K1 `[I]` pointer). Plan stays
open: the S4 re-run and the close review follow.

- **2026-11-10, Phase 5 re-run S4 (orchestrator):** a new fresh Opus implementer in `workspace/cleanroom/S4r` (built
  from `main` at `6d363681`, after Phase 4 part 3; `score.sh` patched to `--out`), 374 697 tokens, 74 tool uses. **First
  pass 47 of 1 820 different** (before: 381), maze 0 of 150 (before: 50), outdoor 47, all in 10 of the 30 Barricade
  cases (levels 111–112: one Act V stamp too few). Final, run 2: 0 different, after reading § G's Act V `Type` 12 rule
  as replacing the generic opening test, confirmed by § Worked example 5 but prompted by the diff (ledger row 1, partly
  guessed from the diff). The Act I cases that failed in Phase 2 (the cliff mark, the search table, `OneOrTwo`) all
  passed on the first pass. Ledger [S4-rerun](../0064-cleanroom/S4-rerun.md), 21 rows: row 1 is the § L5 open question
  (already routed in `plan-0064-outdoor-unstated-steps`); rows 4–20 are right guesses on the routed items (G4 stamp
  details, L4, L6, J5, H3). Audit clean.

### 2026-11-10 — Phase 5 close review (lane n64z, architect, Tier A): accept; plan closed

**Verdict on the Phase 5 re-run ledgers: accept, 0 fixes.** Every first-pass difference is a row: S1, S2 and S3 had
none; S4's 47 are all row 1. The triage is the new last column, *Triage (P5 close)*, of
[S1-rerun](../0064-cleanroom/S1-rerun.md), [S2-rerun](../0064-cleanroom/S2-rerun.md), [S3-rerun](../0064-cleanroom/S3-rerun.md)
and [S4-rerun](../0064-cleanroom/S4-rerun.md), under Phase 3's four classes ("implementer error" keeps the plan's
meaning, *the spec was clear*; every such guess came out right).

| Slice | Spec defect | Missing finding | Golden-set defect | Implementer error (no defect) | Rows |
|---|---|---|---|---|---|
| S1 | 0 | 0 | 0 | 6 | 6 |
| S2 | 0 | 2 | 0 | 9 | 11 |
| S3 | 0 | 1 | 0 | 3 | 4 |
| S4 | 1 | 17 | 0 | 3 | 21 |
| **Total** | **1** | **20** | **0** | **21** | **42** |

- **S2's two missing findings, rows 1 and 6,** are the unique-entry words and the `Equiv` walk: the S2r sandbox was built before part 3
  (`lane/n64y`) wrote them into data/excel G4 and items/tc K1, and both guesses agree with what it wrote.
- **S4 row 1**, the only scored residue, is drlg/outdoor § L5's open question, routed as item (b) of
  [plan-0064-outdoor-unstated-steps](../../backlog/archive/2026-11-10-spec-writer-reverser-plan-0064-outdoor-unstated-steps.md).
  § Worked example 5 is a logged window that separates the two readings (2 376 draws with no opening test, 2 361 with
  it), so the reverser has a ready second source; written into the entry as a lead.
- **S3 row 2** is the unreached D1 rule, already routed ([monstats2rec-bound-test](../../backlog/archive/2026-11-10-spec-writer-reverser-monstats2rec-bound-test.md)). **S4's 17 missing findings:** row 1 above; rows 4–8, 11–14 and 16 are right guesses on that entry's items (a), (c), (d), (e) and (f). Rows 2, 9, 15, 17, 18
  and 19 are steps no finding states that the entry did not yet name: they are added to it as items (i) to (m)
  (G4's wall-and-floor precedence, L5's sub 30/31 in a replacement, H6c's scan past `ch`, warps B2's `LinkAnchor`
  `dir` and a second Outer Steppes pick, J2c–J2d's neighbours outside the grid). Item (f)'s lead and the re-run's
  guess differ (successor or earlier vertex); both unreached, noted in the entry.
- **S4 row 20** is the one new spec defect: drlg/maze § F's "9: + Coldcrow; 10: + Next" does not say what "+" adds
  to. Filed: [plan-0064-maze-cave-specials](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-maze-cave-specials.md)
  (the entry also asks the spec-writer to square the row's `[C]` with drlg/0006's `I` for levels 10–12).

**First-pass scores, Phase 2 against Phase 5** (fields different / fields compared; the first `score` run of a fresh
implementer, before it saw any check output):

| Slice | Phase 2, wrong / compared | Phase 5, wrong / compared |
|---|---|---|
| S1 seeds | 0 / 62 035 | 0 / 62 035 |
| S2 drops | 1 573 / 32 320 | 0 / 32 320 |
| S3 pools | 0 / 211 140 | 0 / 211 140 |
| S4 DRLG | 381 / 1 820 | 47 / 1 820 (all drlg/outdoor § L5, already routed) |

Phase 2 finals: S1 0, S2 0 (with a fitted magic find), S3 0, S4 106. Phase 5 finals: 0 in all four; S4's second run
read § L5 as the worked example gives it, prompted by the diff (row 1 says so).

**Measurement caveats.**
- The subagent harness loads the project's `CLAUDE.md` into every implementer, Phase 2 and Phase 5 alike. It is a
  project map, not a finding, and no ledger row cites it, but the implementers were not blind to the project's shape.
- S2's Phase 2 final of 0 was reached by fitting the killer's magic find from the printed diffs (472 and 250), not
  from a document; the first pass, 1 573, is the honest score. The set has carried `killer_mf` since `lane/n64g`.
- S3's and S4's Phase 2 first pass is `score-log.jsonl` run 2, not run 1: run 1 is `lane/n64g`'s reference test,
  appended to the default sandboxes before the implementers started. The Phase 5 sandboxes (`S1r` to `S4r`, built with
  `--out`) have the first pass as run 1.
- The clean-room tool issues are filed: `score.sh` and the audit's heredoc words (closed,
  [cleanroom-score-path-and-audit-heredocs](../../backlog/archive/2026-11-10-architect-archivist-cleanroom-score-path-and-audit-heredocs.md)),
  and `make --force` keeping the old code plus `--out` missing from `score.sh` (open,
  [cleanroom-rerun-sandboxes](../../backlog/archive/2026-11-10-architect-archivist-cleanroom-rerun-sandboxes.md)). Every audit
  was ruled clean by hand after its false flags were read.

**Phase 5's *Done when* is met**: the fixed fields reach 0 mismatches on the first pass in S1, S2 and S3, and S4's 47
are one ledger row that Phase 3's rules triage (missing finding, routed). The plan closes.

**Entries.** The plan's lanes closed 17 entries (all in `docs/backlog/archive/`: the archivist's magic-find, format
conventions, DRLG and pool conventions, ItemTypes blank cells, and score-path entries; the reverser's
drlg-outdoor-statements, parseitemcell and Equiv-walk entries; the spec-writer's items/tc type test, its two links,
items/quality S1, monsters/pool inputs, conformance, drlg/outdoor, drlg/warps border adjacency and item-cell-words
entries). This review filed 1 and annotated 1. Left open, each with its reason:
- [plan-0064-outdoor-unstated-steps](../../backlog/archive/2026-11-10-spec-writer-reverser-plan-0064-outdoor-unstated-steps.md)
  (reverser, static): items (a)–(f), (h) and the new (i)–(m) need code readings; only (b) costs a score, and it has a
  logged separation ready. When it closes, the reverser files the spec-writer entry for drlg/outdoor and drlg/warps.
- [monstats2rec-bound-test](../../backlog/archive/2026-11-10-spec-writer-reverser-monstats2rec-bound-test.md) (reverser): no
  stock class reaches the "none" exit; low priority.
- [plan-0064-maze-cave-specials](../../backlog/archive/2026-11-10-architect-spec-writer-plan-0064-maze-cave-specials.md)
  (spec-writer): wording, filed here.
- [cleanroom-rerun-sandboxes](../../backlog/archive/2026-11-10-architect-archivist-cleanroom-rerun-sandboxes.md) (archivist):
  needed before any further clean-room run, not before this close.
- [itemtypes-equiv-walk-lead-answered](../../backlog/archive/2026-11-10-reverser-archivist-itemtypes-equiv-walk-lead-answered.md)
  (archivist): tables/ItemTypes still carries the answered `[L]`.

**Bookkeeping.** Status `done`; the plan moved to `docs/plans/done/` and its links rewritten. **`docs/plans/0064-cleanroom/`
stays where it is**, as `docs/plans/0038-inventory/` does for plan 0038: the open entries point at the
ledgers there, the brief lives in it, and a later clean-room run (v2) would add to it; the plan's links into it now read `../0064-cleanroom/`.
Inbound links rewritten (ADR-0032 names the plan by slug only; the backlog entries, open and archived; the repo
README). Plans README row closed with the scores; research-map `conformance` row gives the result; the repo README's
plan bullet removed (closed plans are listed in the plans index).

**Ledger promotion pass** (every fifth Tier A review; `tools/metrics.py summary --by lane` and today's rows): promoted
reverser 19 (a `[C]` on a kept separating count) and 20 (grep the copies of a corrected statement), spec-writer 10 (a
`[C]` carries the finding's count), archivist 10 (a `[C]` covers what a count ties) and 11 (grep what restates a
change), architect 17 (a merged research-map row takes the spec's front-matter counts). No rule dropped.

Ledger cells for the orchestrator: `lane/n64z` review, 0064 P5 close, architect-review, verdict "accept (0); plan 0064
closed; re-run triage of 42 rows: spec defect 1, missing finding 20, golden-set 0, implementer error 21; 1 entry filed,
1 annotated", fixes `—`.
