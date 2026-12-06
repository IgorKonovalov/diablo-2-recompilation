# 0072 — The agent harness moves to LLM_Skills; the method documents become public

> **Status:** done
> **Created:** 2026-12-06
> **Owner skill(s):** architect (Phases 1, 2, 5), archivist (Phase 3), human (Phase 4)
> **Related ADRs:** 0001-target-toolchain-evidence-sources, 0006-docs-gate, 0023-review-tiers-and-gate-first-fixes; new 0039 (Phase 1)

## TL;DR

The repository tracks its own Claude Code harness: `CLAUDE.md`, `.claude/settings.json`, six files
under `.claude/hooks/` and 21 under `.claude/skills/` (29 files). The owner keeps every project's
harness in one private repository, `~/Work/LLM_Skills`, linked into each checkout
(`~/Work/LLM_Skills/ADOPTING.md`). This plan moves ours there. Some of the harness is not
harness, though: the public documents cite skill references as the source of the project's rules
and method (the evidence rules, the pseudocode conventions, the table-doc template, the runtime
harness and its play rules). Those files move into the public tree first, under `docs/method/`
and `re/method/`, and the skills point at them. When the plan is done, the repository holds no
`.claude/` content and no `CLAUDE.md`, no public document links into either, a fresh clone passes
the docs gate, and every rule a reader needs to check a tag is still public.

## Context

Measured on `main` at a2912c1b:

- 153 lines outside `.claude/` name `.claude/` or `CLAUDE.md`, and 71 of them are markdown
  links. By target: `reverser/references/harness-play.md` 38, `reverser/references/tooling.md`
  35, `CLAUDE.md` 23, `architect/references/evidence-rules.md` 10,
  `spec-writer/references/pseudocode-conventions.md` 5, `hooks/gate-on-commit.js` 5,
  `architect/references/lane-check.md` 3, the lanes' `review-fixes.md` 6, others 1 or 2 each.
  Most hits are in `docs/plans/` (40 files), `docs/findings/` (14), `docs/adrs/` (9) and
  `docs/backlog/` (6). The public ones that matter most are `docs/wiki/how-we-know.md` (5 links
  to the evidence rules), `README.md:216,252,263,273`, `docs/tables/README.md:4` and
  `docs/formats/experiments.md:8`.
- `LICENSE:5` and `README.md:273` license `.claude/hooks/` as project code.
- Tools: `tools/backlog.py:540` lists `.claude` in `LINK_DIRS`, so it rewrites backlog links inside
  the skills (four `SKILL.md` files and two references link backlog entries). After the move,
  `.claude/skills` is a symlink, which `os.walk` does not follow, so those links would go stale
  without a warning. `tools/gate.py:6` and `tools/harness_runner.py:26` name a rules file in their
  docstrings. `tools/cleanroom.py` and `tools/export_build.py` / `export_check.py` treat the name
  `.claude` as project-internal. That stays true after the move, because the links keep the name.
- The docs gate resolves links on disk. In a linked checkout, a link into `.claude/` still
  resolves through the symlink, so the gate stays green locally while a fresh public clone has
  broken links. Only a check run in an unlinked tree sees that (ADOPTING step 7).
- Lane worktrees are siblings, `../recompilcation-project-<tag>`. They do not sit under the
  checkout, so after the move none of them inherits the harness. An unlinked worktree has no
  skills, no `CLAUDE.md` and **no hooks**, so nothing runs the docs gate on commit and nothing
  blocks a push or a game-data add.
- No lane worktree is open now (`git worktree list` shows only `main` and this plan's). Plan 0070
  is in progress between batches.

The precedent is the owner's site repository: its public `AGENTS.md` stayed in the repository and
the private `CLAUDE.md` imports it.

## Phases

### Phase 1 — ADR-0039: where the harness and the method live
- **Owner skill:** architect
- **What:** record the decision: the harness (lane instructions, hooks, settings, `CLAUDE.md`) is
  private in LLM_Skills; every document that states a rule or a method the public documents rely
  on is public in the repository.
- **Outputs:** `docs/adrs/0039-harness-private-method-public.md`, `docs/adrs/README.md` (next free
  number 0040).
- **Content the ADR fixes:**
  - **Public, `docs/method/`:** `evidence-rules.md` (architect), `pseudocode-conventions.md`
    (spec-writer), `table-doc-template.md` (archivist), `spec-template.md` (spec-writer). The
    clean-room sandbox (`tools/cleanroom.py`) may now give a reimplementer the pseudocode
    conventions. Whether it should is left to plan 0064's owner and noted, not changed.
  - **Public, `re/method/`:** `tooling.md`, `harness-play.md`, `finding-template.md`
    (reverser). They name addresses and the runtime harness, so they belong with `re/`, which the
    clean room and the export already exclude.
  - **Private, LLM_Skills:** every `SKILL.md`, `lane-check.md`, the four `review-fixes.md`,
    `templates/plan.md` and `templates/adr.md`, `d2-landmarks.md`, `d2-data-landscape.md`,
    `extraction.md`, the hooks, `settings.json`, `CLAUDE.md`.
  - **Ownership does not change.** Each moved file keeps its lane owner. The `CLAUDE.md` map
    records that, and it stays the evidence-rules owner's rule that a change to
    `docs/method/evidence-rules.md` is a Tier A review.
  - **`CLAUDE.md` goes private whole.** Its public facts already live in `README.md` and ADR-0001,
    and the Non-negotiables are restated in ADR-0039's text so that a public document carries
    them. (Alternative for the owner: a public `AGENTS.md` that the private `CLAUDE.md` imports,
    as in the site repository. See *Open questions*.)
  - **License:** `.claude/hooks/` leaves the code list in `LICENSE:5` and `README.md:273`.
  - **Historical documents:** in `docs/plans/done/`, findings and archived backlog entries, a link
    into `.claude/` or to `CLAUDE.md` is repointed to the moved file when one exists, and otherwise
    becomes a code span. Plain-text mentions stay as written. The ADRs are append-only, but
    repointing a moved file's link changes no decision, so it is allowed and the ADR says so.
- **Done when:** the ADR is `accepted` by the owner, and the four lists above name all 21 skill
  files (checkable with `find .claude/skills -type f`).

### Phase 2 — Move the method documents and repoint every link
- **Owner skill:** architect (mechanical; content is unchanged, so lane ownership is untouched)
- **What:** `git mv` the seven public files into `docs/method/` and `re/method/`, then repoint
  every reference to them and to every other harness path, in the repository *and* in the skills.
- **Outputs:** `docs/method/` (4 files), `re/method/` (3 files), each with a one-line `README.md`
  naming its owner; link fixes in `README.md`, `docs/wiki/`, `docs/tables/README.md`,
  `docs/formats/experiments.md`, `docs/adrs/`, `docs/plans/`, `docs/findings/`, `docs/backlog/`;
  the skills' links to their old references; `CLAUDE.md`'s map (`docs/method/`, `re/method/`);
  `LICENSE` and `README.md:252-273` (the lanes are described without a path, and the hooks leave
  the license list).
- **Done when:**
  - `git grep -nE '\]\([^)]*(\.claude/|CLAUDE\.md)' -- . ':!.claude' ':!CLAUDE.md'` prints nothing.
  - `git grep -n -e '\.claude/' -e 'CLAUDE\.md' -- . ':!.claude' ':!CLAUDE.md'` prints only plain-text
    historical mentions and the tools listed in Phase 3. The lane lists the rest with a reason
    for each.
  - The gate is green.
  - A Tier A review, because `evidence-rules.md` changes path.

### Phase 3 — Tools and their tests
- **Owner skill:** archivist
- **What:** make the tools correct for a tree in which `.claude/` holds links.
- **Outputs:**
  - `tools/backlog.py`: `.claude` leaves `LINK_DIRS`. The skills cite backlog entries as code spans
    (`docs/backlog/<file>`), not links, and Phase 2 converts the existing six.
    `tools/test_backlog.py:227-252` changes to match.
  - A new gate check (next free W number): a markdown link in `docs/`, `re/` or the root `*.md`
    whose target lies under `.claude/` or is `CLAUDE.md` is red. Documented in
    `docs/method/evidence-rules.md` § Mechanical checks.
  - Docstrings in `tools/gate.py:6` and `tools/harness_runner.py:26` point at the new paths.
  - `tools/cleanroom.py`, `tools/export_build.py` and `tools/export_check.py` keep `.claude` as a
    forbidden or redacted name. The lane confirms their suites still pass, and no logic changes.
- **Done when:** `python3 -I -m unittest` over `tools/test_*.py` passes, the gate is green, and the
  new check turns red on a planted link and green once it is removed (both shown in the log).

### Phase 4 — The move (ADOPTING.md steps 0–10)
- **Owner skill:** human (the orchestrating session, with the owner present)
- **Preconditions:** Phases 1–3 merged into `main`, no lane worktree open, plan 0070 between
  batches, `main` clean.
- **What:** follow `~/Work/LLM_Skills/ADOPTING.md` in order, for project name
  `recompilcation-project` (the directory name, lowercased). Every file is committed in
  LLM_Skills before it is untracked here (step 4 before step 5). Step 1's count is 29 minus the
  seven moved files, plus anything Phases 1–3 add.
- **Outputs:**
  - LLM_Skills: `projects/recompilcation-project/` and its README row.
  - This repository: `git rm --cached` of `.claude` and `CLAUDE.md`, plus `.gitignore` gaining
    `.claude/` and `CLAUDE.md` (and losing narrower `.claude/...` lines).
  - Run `~/Work/LLM_Skills/link.sh`.
- **Done when:**
  - `link.sh --check recompilcation-project <checkout>` exits 0.
  - Every hook answers its deny case (`node --test` on any `*.test.mjs`, and `gate-on-commit`
    denies a commit while the gate is red).
  - A new session lists the four lane skills and loads `CLAUDE.md`.
  - **CI view:** `git worktree add /tmp/d2-ci HEAD`, left unlinked, where
    `python3 -I tools/gate.py` is green and the tool suites pass. Then remove it.
  - Two commits exist, one in each repository, and the owner pushes both.

### Phase 5 — Worktree routine and memory
- **Owner skill:** architect
- **What:** every lane worktree is linked before an agent starts in it.
- **Outputs:**
  - The architect skill, in LLM_Skills: lane start runs `ln -s …/workspace` *and*
    `~/Work/LLM_Skills/link.sh recompilcation-project <worktree>`, followed by `--check`.
  - A worktree whose branch predates the move is linked right after it merges `main`.
  - The orchestrator's memory notes (worktree setup) are updated the same way.
- **Done when:** the next lane worktree opened after Phase 4 passes `link.sh --check` before its
  first agent turn, and its first docs commit is gated by the hook. That lane's log records both.

## Open questions

- **Public `AGENTS.md`?** Phase 1 sends `CLAUDE.md` private whole and restates the
  Non-negotiables in ADR-0039. The site-repository pattern (a public `AGENTS.md` imported by the
  private `CLAUDE.md`) would keep a live public map. The owner chooses when accepting ADR-0039.
- **Pseudocode conventions in the clean room.** Moving them to `docs/method/` makes them available
  to the plan 0064 sandbox. Whether the sandbox should include them is a method question for a
  later clean-room run, and this plan does not change it.
- **Plan 0070 export.** The export redacts path text matching `docs|re|tools|workspace|.claude`.
  The new `docs/method/` and `re/method/` paths fall under the same patterns. Phase 3 confirms
  this through `test_export_*`. Nothing else is expected.

## Implementation log

_(lanes append dated entries as phases land)_

- **2026-12-06 — Phases 2 and 3 (orchestrating session, at the owner's direction).** Seven files moved
  with `git mv` to `docs/method/` (4) and `re/method/` (3), each directory with a `README.md` naming the
  owners. A rewrite script repointed 62 links to the moved files and 20 relative links inside them, and
  turned the 5 public links into private files into code spans (`README.md`'s `CLAUDE.md` link among
  them). Full old paths and `references/<file>` mentions were rewritten in the skills, `CLAUDE.md` (its
  map gains `docs/method/`, `re/method/` and a *The harness* section), `tools/gate.py:6`,
  `tools/harness_runner.py:26` and `re/method/finding-template.md`. Historical plain-text mentions stay,
  as ADR-0039 rules. `LICENSE` and `README.md` drop `.claude/hooks/`, and the README's lanes section
  points at the method directories and ADR-0039. Phase 3: gate E8 now errs on a link into `.claude/` or
  to `CLAUDE.md` even where the file exists. A new overlay, `tools/gate/fixtures/E8-harness`, holds a
  present `CLAUDE.md` and a link to it, and `test_gate` reports it at `docs/formats/harness.md:3`. This
  is the planted-link check. The check is an E8 case, not a new W rule, because it is an error.
  `evidence-rules.md` § Mechanical checks says so. `tools/backlog.py` drops `.claude` from `LINK_DIRS`,
  and `test_backlog` now asserts the harness file is left alone. No skill held a markdown link to a
  backlog entry, so there was nothing to convert. Suites `test_gate` (1 skip, Mermaid), `test_backlog`,
  `test_cleanroom` (20), `test_export_build` (203) and `test_export_check` (202) pass. The gate is GREEN
  with its 74 earlier warnings.

- **2026-12-06 — Tier A review of Phases 2–3 (fresh-context reviewer, Opus): accept with fixes.** The
  rename diffs carry only link and path edits. The 7 + 14 lists equal the 21 skill files, the gate is
  green, and the E8 case has no false positives (`CLAUDE.md.bak` and a nested `docs/CLAUDE.md` pass). Fixes,
  all applied:
  - (1) `docs/tables/README.md:4` and (2) `docs/formats/experiments.md:8` still gave the old paths as
    code spans; both now link the moved files. A plain-text grep restricted to the active files missed
    them.
  - (3) The list Phase 2 asks for, of every mention that remains, is below.
  - (4) `re/method/tooling.md:261` no longer names `.claude/settings.json`.
  - (5) The rewrite script had dropped the trailing slash from two directory links unrelated to the
    move (`docs/plans/README.md` → `0064-cleanroom/`, `docs/specs/data/README.md` → `../../formats/`).
    Both are restored.
  - (6) `CLAUDE.md` § The harness says "not tracked here". That is true once Phase 4 lands, and this
    branch merges right before Phase 4 runs.

  **Remaining mentions of `.claude/` or `CLAUDE.md` outside the harness, with the reason each stays:**
  - Historical plain text (ADR-0039): `docs/plans/done/` (33 lines), `docs/backlog/archive/` (6),
    `docs/backlog.md` (5), `docs/findings/rng/` and `player/` (4).
  - The same in live plans: `docs/plans/metrics.md`, plans 0059 and 0070, and `0064-cleanroom/brief.md`
    and `S3.md`, where they record what was read or excluded at the time. ADRs 0003, 0006, 0008, 0009,
    0019, 0031, 0032 and 0034 hold the plain text of accepted decisions.
  - ADR-0039, this plan, and `docs/method/evidence-rules.md`'s E8 row name the harness on purpose.
  - Tools that keep `.claude` as a forbidden or redacted name (`cleanroom.py`, `export_*`, and their
    tests), `backlog.py`'s `LINK_DIRS` comment and its test fixture, the gate's E8 case and docstring,
    and the `E8-harness` fixture.

- **2026-12-06 — Phase 4 (orchestrating session, owner's direction): the move, ADOPTING.md steps 0–10.**
  - Preconditions: `main` clean at 42c0e457, the only worktree, LLM_Skills current, no
    `projects/recompilcation-project/`.
  - Step 1: 22 tracked files (29 less the 7 moved), none untracked under the harness directories, and
    no secret in `settings.json` or the hooks.
  - Copied by `git ls-files` + rsync. The copy is identical to the source (`diff -r`) and was
    committed in LLM_Skills (`bbf7a78`) before anything was untracked here.
  - Then `git rm --cached` of `.claude` and `CLAUDE.md`, the working copies deleted,
    `link.sh recompilcation-project`, and `.gitignore` gains `.claude/` and `CLAUDE.md`. The project
    commit is `3be01840`, and `link.sh --check` exits 0.
  - Hooks fed their deny cases through the links: broad add, push and forced `workspace/` add each
    denied. The attribution hook denied this session's own test command.
  - `gate-on-commit.test.mjs` failed 15/15 through the link, because it found the repository from
    its own path, which now resolves into LLM_Skills. The same test was already 4/15 before the move:
    it copied only `tools/gate.py` into its throwaway repository, while the gate has since come to
    import `backlog.py`, run `quirks.py` and `site_build.py`, and check links to `README.md` and
    `tools/*.py`. Fixed in LLM_Skills (`92eb9dd`): the repository comes from `$CLAUDE_PROJECT_DIR` or
    the git top level, and the throwaway repository is `git archive HEAD`. Now 15/15.
  - CI view: in an unlinked worktree of `3be01840` with no `.claude/` and no `CLAUDE.md`, the gate is
    GREEN (74 warnings, as in the linked checkout) and `test_backlog`, `test_cleanroom`,
    `test_export_build` and `test_export_check` pass.
  - The LLM_Skills README row is `38ce22d`.
  - Still open from Phase 4's Done when, because it can only be seen from outside this session: a
    *new* Claude Code session in the checkout lists the four lane skills and loads `CLAUDE.md`.
- **2026-12-06 — Phase 5.**
  - The architect skill gains *Lane start* (`845e0d0` in LLM_Skills): workspace link, then
    `link.sh` + `--check`, before any agent turn. `CLAUDE.md` § The harness says the same, and the
    orchestrator's worktree memory is updated.
  - Checked end to end on a throwaway lane worktree (`lane/p72v`, removed): linked, `--check` 0,
    `git status` clean with the links present. A docs commit with a planted link to `CLAUDE.md` was
    denied by the gate-on-commit hook with the new E8 message.
- **Close.** Phases 1–5 done. The new-session check above is left to the owner's next session.
  Both repositories need a push, and that is the owner's.
