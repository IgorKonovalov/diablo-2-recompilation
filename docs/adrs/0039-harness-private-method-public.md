# ADR-0039 — The agent harness is private in LLM_Skills; the method documents the public tree relies on are public

> **Status:** accepted (owner, 2026-12-06)
> **Date:** 2026-12-06
> **Related plan(s):** [0072](../plans/done/0072-harness-to-llm-skills.md)

## Context

The repository tracks its own Claude Code harness: `CLAUDE.md`, `.claude/settings.json`, six
hook files and 21 skill files. The owner keeps the harness of every other project in one private
repository, `~/Work/LLM_Skills`. Each checkout links to it, so lane instructions, machine rules and
owner rulings stay out of public history, and an improvement made in one project carries over to
the next. The working repository stays public.

Not everything under `.claude/skills/` is harness, though. Public documents cite skill references
as the source of the project's rules and method: the wiki's *How we know* links the evidence rules
five times, `docs/tables/README.md` names the table-doc template as the shape of every table doc,
and findings and plans cite the runtime harness (`tooling.md`, 35 times) and its play rules
(`harness-play.md`, 38 times) as the method behind their `run:` evidence. A reader who can't open
those files can't check a `[C]`. In all, 71 markdown links outside `.claude/` point into it or at
`CLAUDE.md`.

The links keep a linked checkout green, because the docs gate resolves them through the symlinks.
A fresh clone, which has no links, would have 71 broken ones. And lane worktrees are siblings of
the checkout, not children, so after a move each of them has no hooks until it is linked: no docs
gate on commit, and no guard against a push or a game-data add.

## Decision

The harness (every `SKILL.md`, the lane checks, review-fix lists, plan and ADR templates, lane
background notes, hooks, `settings.json` and `CLAUDE.md`) lives privately in
`~/Work/LLM_Skills/projects/recompilcation-project/` and is linked into each checkout and each lane
worktree before an agent works there. **Every document that states a rule or a method the public
tree relies on is public, in the repository:**

| File (from `.claude/skills/`) | New place | Owner (unchanged) |
|---|---|---|
| `architect/references/evidence-rules.md` | `docs/method/evidence-rules.md` | architect |
| `spec-writer/references/pseudocode-conventions.md` | `docs/method/pseudocode-conventions.md` | spec-writer |
| `spec-writer/references/spec-template.md` | `docs/method/spec-template.md` | spec-writer |
| `archivist/references/table-doc-template.md` | `docs/method/table-doc-template.md` | archivist |
| `reverser/references/tooling.md` | `re/method/tooling.md` | reverser |
| `reverser/references/harness-play.md` | `re/method/harness-play.md` | reverser |
| `reverser/references/finding-template.md` | `re/method/finding-template.md` | reverser |

The reverser's three go under `re/`, because they name addresses and the runtime harness, and the
clean room and the export already exclude `re/`. The other 14 skill files go private: the four
`SKILL.md`, `architect/references/lane-check.md`, the four `review-fixes.md`,
`architect/references/templates/{plan,adr}.md`, `reverser/references/d2-landmarks.md`,
`archivist/references/d2-data-landscape.md` and `archivist/references/extraction.md`.

A moved file keeps its owner and its rules: a change to `docs/method/evidence-rules.md` is a
Tier A review, as before (ADR-0023). No markdown link in the public tree may target `.claude/` or
`CLAUDE.md`, and the docs gate enforces that (plan 0072 Phase 3). In historical documents (done
plans, findings, ADRs, archived backlog entries), such a link is repointed to the moved file where
one exists, and otherwise becomes a code span. Plain-text mentions stay as written. Repointing a
link in an ADR changes no decision, so it does not break the append-only rule. `CLAUDE.md` goes
private whole. So that the public tree still states the project's non-negotiables, this ADR
restates them:

1. Game data never enters git. Constants of the code image follow ADR-0031.
2. Every behavioural claim carries an anchor and a confidence tag (`[C]`, `[I]`, `[L]`, defined in
   ADR-0001 and `docs/method/evidence-rules.md`). A `[L]` appears in a spec only under *Open
   questions*.
3. Diagrams are Mermaid and illustrate only. A diagram carries no claim of its own
   (`docs/method/pseudocode-conventions.md` § Diagrams).
4. Addresses refer to the pinned `Game.exe` (sha256 in `docs/inventory.md`), image base
   `0x400000`, written `0x00XXXXXX`.
5. External decompiled code is off limits. Community documentation may be used as leads and is
   listed in `docs/sources.md` (ADR-0001, ADR-0007).
6. The installers are untrusted: run one only under wine in its own prefix, and run Python that
   parses game files with `-I`.

`.claude/hooks/` leaves the code list of `LICENSE` and `README.md`: the hooks are no longer part
of the repository.

## Consequences

### Positive
- Every rule a reader needs to check a tag, a table doc or a `run:` is public at a stable path
  that no longer depends on how agents are organised.
- Lane instructions, owner rulings recorded in skills, and machine-specific rules leave public
  history going forward, and the harness is versioned with the owner's other projects.
- The method documents fall under the docs gate's link checks like any other doc.

### Negative
- **Unlinked means unguarded.** A checkout or worktree that hasn't been linked runs agents with no
  hooks: no gate on commit, no push guard, no game-data guard. Only the lane-start routine
  (plan 0072 Phase 5) and `link.sh --check` prevent this, and nothing in the repository itself can.
- A change to a skill and a change to the doc it cites now land in two repositories, as two commits.
  Nothing makes them atomic, so a rename in `docs/method/` can leave a stale path in a skill that
  the docs gate never sees.
- The 21 skill files and `CLAUDE.md` stay in public history up to the move. History is never
  rewritten, so this ADR keeps future content private, not past content.
- A public reader loses the map `CLAUDE.md` gave. The README and this ADR carry the parts that
  matter to them, but they can drift from the private map.

### Neutral
- `tools/cleanroom.py` and the export tools keep `.claude` as a forbidden or redacted name. The name
  still exists in every linked checkout.
- The clean-room sandbox (plan 0064) could now be given `docs/method/pseudocode-conventions.md`.
  Whether it should be is left to a later clean-room run.

## Alternatives considered

**Keep the harness tracked here.** This has the fewest moving parts. It lost because the owner keeps
every other project's harness private in one place, and every future owner ruling or machine rule
written into a skill would be published.

**Move everything, rule documents included, and leave the public docs citing private files.** This
is the smallest move. It lost because the evidence rules are what make a public `[C]` checkable:
a public spec whose tag definitions are private can't be verified.

**A public `AGENTS.md` that the private `CLAUDE.md` imports**, as the owner's site repository does.
This keeps a live public map. It was not chosen, because the plan's approval took the default (a
fully private `CLAUDE.md`, with the non-negotiables restated here). A later ADR can add it without
superseding this one.
