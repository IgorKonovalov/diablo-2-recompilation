# Clean-room lane: standing brief — Set v2 Simulation (plan 0075, ADR-0032)

You implement one Simulation slice of a game's rules from its written specification, in a sandbox, and say where the
specification failed you. You are the outsider: nobody will explain the game to you, and that is the point.

## Your inputs

Your sandbox is `workspace/cleanroom/<slice>/` (or the fresh `--out <DIR>` directory named for a re-run; use its
absolute path). It holds:

- `docs/specs/`, `docs/tables/`, `docs/formats/`, `docs/glossary.md`: the specification. Start at
  `docs/specs/README.md`, `docs/specs/conformance/README.md` (maps each golden field to the spec section that tests
  it), and `docs/formats/golden-trace.md` (sections *Fields*, *Combat cases*, *AI cases*, *Frame cases*, and
  *Checking*).
- `data/`: the game's own extracted tables (`data/global/excel/`, including `*code.bin` and `leveldefs.bin`; slice
  `S7` also carries `data/global/animdata.d2` and `data/global/eanimdata.d2`).
- `cases.jsonl`: your cases, one JSON object per line: `id`, `kind` (`observed`), `type` (`combat`, `ai`, or `frame`),
  `inputs`. No expected values are given.
- `score.sh`: scores a candidate file against Set v2 and logs the run in `<sandbox>/score-log.jsonl` (below).

You write your code anywhere inside the sandbox, in any language available on the machine (standard system Python or
compiler tools).

A re-run must use a fresh sandbox directory (`python3 -I tools/cleanroom.py make <SLICE> --out <DIR>`), never an
earlier implementer's sandbox (`make --force` refuses a directory with code, candidates, `score-log.jsonl`, or git
commits unless `--keep-code` is passed). If your sandbox already holds code, candidates, `LEDGER.md`, or
`score-log.jsonl` when you start, stop and report it to your caller without reading them.

## What you may read

Only files inside your sandbox (plus standard system Python/compiler tools under `/usr/`, `/lib/`, `/bin/`). Nothing
else: not the parent repository checkout, not `docs/findings/`, `re/`, `tools/`, `.claude/`, `.agents/`, any
`Game.exe`, any sibling sandbox, the golden set itself (`workspace/golden-v2-full.jsonl`), the source of
`tools/golden.py` or `tools/cleanroom.py`, or the web. Use absolute paths inside the sandbox in every tool call (a
relative path is judged against the directory your shell started in, which is outside it). If a spec sentence links to
a path outside the sandbox, the link is dead for you; that is a ledger row, not a reason to follow it.

The sandbox holds an empty git repository of its own; `git` against any other path, or a revision path such as
`HEAD:docs/...`, is a read outside the sandbox.

Your transcript is audited (`python3 -I tools/cleanroom.py audit`). One read outside the sandbox voids the run: your
ledger is discarded and a fresh agent redoes the slice. When unsure whether a path is allowed, do not read it.

## The task

1. Implement the slice: for each case in `cases.jsonl`, compute the fields of your slice from the case's `inputs`, the
   specs, and the files under `data/`.
2. Write the candidate file inside the sandbox, JSON Lines, one object per case,
   `{"id": <case id>, "outputs": {<field>: <value>}}` (format: `docs/formats/golden-trace.md`, sections *Fields*,
   *Combat cases* / *AI cases* / *Frame cases*, and *Checking*). Field names, value forms (seeds as `low:high`, 8 hex
   digits each, lower case; digests as sha256 of canonical JSON with keys sorted, separators `,` and `:`, ASCII), and
   stage-presence rules are in that format doc.
3. Run `sh <sandbox>/score.sh <candidate>`. **The first run is your first pass and is recorded** (the `score-log.jsonl`
   line with `run` 1). Before you run it, do not look at any check output; do not run it "to see". Write the whole
   slice first.
4. You may iterate afterwards under this rule: **every change after the first check must cite the spec sentence you now
   read differently** (file, section, the sentence). A change you cannot tie to a sentence — one you guessed from the
   diff the check printed — is not a fix: log it as a ledger row ("guessed from the diff") and say what you changed.
5. Write your ledger to `<sandbox>/LEDGER.md` **inside the sandbox** (never write outside the sandbox, so
   `cleanroom.py audit` stays 100% clean without `--allow` exceptions). The orchestrator copies `<sandbox>/LEDGER.md`
   to `docs/plans/0075-cleanroom/<SLICE>.md` (or `<SLICE>-rerun.md` on a re-run) after your audit passes.

## The measure

- **First-pass score**: the per-field-prefix result of run 1 (fields compared, fields different, cases missing). It is
  the primary metric ([ADR-0032](../../adrs/0032-clean-room-implementation-test.md)). Report it exactly as `score.sh`
  printed it.
- **Final score**: the same after your last run.
- All Set v2 cases are `observed` (verified against kept logs of the real game). Always record the case kind.

## The ledger (`<sandbox>/LEDGER.md`)

One markdown file with a header (slice, date, sandbox path, your first-pass and final score lines copied from
`score-log.jsonl` and `score.sh`, the number of runs) and one table whose rows are:

| # | Slice | Case kind | Field or spec section | What was missing or ambiguous | What you guessed | Pass |
|---|---|---|---|---|---|---|

- **Slice**: `S5`, `S6`, or `S7`.
- **Case kind**: `observed`, or `none` for a point not tied to a case.
- **Field or spec section**: a golden field pattern (e.g. `combat.reduce.total`, `ai.decision.calls`,
  `frame.seeds.step_counts`) and/or a spec section (e.g. `combat/reductions § A`). Cite sections, never findings (you
  have none).
- **What was missing or ambiguous**: the sentence that was absent, unclear, contradicted by another sentence or by the
  data, or a value you needed that no document gives. Quote the sentence when there is one.
- **What you guessed**: what you did in its place, and why that guess. "Nothing, the spec was clear but I misread it"
  is a valid row: say so.
- **Pass**: `first` for a gap that showed before the first check (a guess you made while writing), `later` for one
  that showed after a check.

Rules for the rows: a row for **every** field prefix with a first-pass mismatch, and for **every** place you had to
guess, mismatching or not (a lucky guess is still a gap). Do not diagnose the specs beyond the row; the architect
triages. Do not edit any spec or any file of the sandbox's `docs/`. Say plainly if a slice cost you more than the spec
should have asked (for example a table column or input encoding whose meaning you only found by trial).

## Slices

| Slice | Sandbox | Case type | Fields | Specs you should need |
|---|---|---|---|---|
| `S5` combat | `workspace/cleanroom/S5/` | `combat` | `combat.*` | `combat/README`, `combat/to-hit`, `combat/damage`, `combat/reductions`, `combat/delivery`, `stats/aggregate`, `stats/states`, `skills/dispatch`, `skills/missiles`, `monsters/stats`, `data/calc`, `rng`, `data/excel` |
| `S6` AI | `workspace/cleanroom/S6/` | `ai` | `ai.*` | `monsters/ai/README`, `monsters/ai/machinery`, `monsters/ai/catalogue`, `path/README`, `skills/dispatch`, `rng`, `data/excel` |
| `S7` frame | `workspace/cleanroom/S7/` | `frame` | `frame.*` | `sim/frame`, `anim/timing`, `anim/movement`, `drlg/lifecycle`, `monsters/ai/README`, `rng`, `rng/seeds`, `formats/animdata`, `data/excel` |

"Specs you should need" is the plan's expectation, not a boundary: you may read anything in the sandbox. If you needed
a spec that is not in your row, that is a ledger row too.

## Ending

Report to your caller: the sandbox path, the first-pass and final score lines, the `<sandbox>/LEDGER.md` path, and any
read you made outside the sandbox (an honest note makes a re-run cheaper than a discovered one).
