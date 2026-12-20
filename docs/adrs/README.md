# ADR index

Next free number: **0043**

| # | Title | Status |
|---|---|---|
| [0001](0001-target-toolchain-evidence-sources.md) | Target, toolchain, evidence rules and sources policy | accepted (sources policy amended by 0007) |
| [0002](0002-scope-creation-paths-and-enablers.md) | Scope: every item and monster creation path, plus the systems the core depends on | accepted (presentation formats amended by 0005; game simulation amended by 0014) |
| [0003](0003-runtime-experiments.md) | How runtime experiments are run: wine, a subreaper launcher that becomes gdb, logged breakpoints | accepted (emulator scope amended by 0015) |
| [0004](0004-boundary-oracles-in-reproduction.md) | Bit-exact reproduction across an out-of-scope callee: logged boundary oracles | accepted |
| [0005](0005-presentation-formats-tools-only.md) | Presentation formats: tile and sprite decoding, tools-only, output stays in `workspace/` | accepted |
| [0006](0006-docs-gate.md) | A mechanical docs gate: strict checks on what can be checked, review for the rest | accepted |
| [0007](0007-fetched-leads-only.md) | A lead is a document read in-session, never a recollection (amends 0001) | accepted |
| [0008](0008-two-client-harness.md) | Two clients in one game: a second prefix and display, a local TCP/IP game, gdb on the host only | accepted 2026-10-16 (owner's condition: port 4000 closed to non-loopback before hosting; two non-zero slots) |
| [0009](0009-public-documentation-site.md) | Public documentation: deferred; a later, heavily redacted export with no tie to the repository | proposed (no site now; what `docs/tables/` holds amended by 0031; hosting and the owner-name tie amended by 0035) |
| [0010](0010-forced-path-runs.md) | Forced-path runs: an edited decision table may drive a rare stock path | superseded by 0013 |
| [0011](0011-harness-slots.md) | Harness slots: several game copies at once, one per display and prefix | accepted |
| [0012](0012-human-wiki.md) | A human wiki: explanatory pages over the reviewed specs, no claims of their own, not published | accepted (local builds: amended by 0034) |
| [0013](0013-forced-path-runs-cell-level.md) | Forced-path runs: "a table the path reads" is decided cell by cell (supersedes 0010's decision) | accepted |
| [0014](0014-scope-game-simulation.md) | Game simulation enters scope, in five phases, with per-event reproduction as its evidence (amends 0002) | accepted (phase 3's gates amended by 0020; phases 4 and 5 swapped by plan, owner 2026-10-20) |
| [0015](0015-emulated-reproduction.md) | Emulated reproduction: the binary's own code under the p-code emulator, with a declared memory image (amends 0003) | accepted (conditions (1) and (3) amended by 0021) |
| [0016](0016-pipelined-simulation-phases.md) | Pipelined simulation phases: a phase's table and static work may start once the previous phase's run is accepted (amends 0014) | accepted 2026-10-16 (phase 3's P2 is plan 0045's, by 0020) |
| [0017](0017-scope-quests-travel-economy.md) | Quest progression, travel and the item economy enter scope, beside the five simulation phases (amends 0002) | accepted 2026-10-16 |
| [0018](0018-backlog-one-file-per-entry.md) | The backlog as one file per entry, with gate checks; `docs/backlog.md` frozen as the archive | accepted 2026-10-17 (closed-entry layout amended by 0019) |
| [0019](0019-backlog-closed-entries-archive.md) | Closed backlog entries move to `docs/backlog/archive/`; `backlog.py archive` sweeps and fixes links after each merge (amends 0018) | accepted 2026-10-20 |
| [0020](0020-skills-phase-in-two-plans.md) | Simulation phase 3 (skills and missiles) in two plans: the machinery, then the function catalogue (amends 0014, 0016) | accepted 2026-10-20 (owner) |
| [0021](0021-observed-boundaries-in-emulation.md) | Observed boundaries in emulated reproduction: a case may end at a declared callee's entry (amends 0015) | accepted 2026-10-20 (owner) |
| [0022](0022-scope-server-frame.md) | After phase (5): the server frame composed, so simulation events chain across units (amends 0014, 0016) | accepted (owner, 2026-10-27) |
| [0023](0023-review-tiers-and-gate-first-fixes.md) | Review tiers: a full review at spec promotion, a diff-scoped Sonnet check for other lanes with a 1-in-5 audit, and gate checks for the mechanical fix categories | accepted (owner, 2026-10-27, as a trial; settled by plan 0053 Phase 4, 2026-10-30; Tier B scope amended by 0024, accepted 2026-10-30) |
| [0024](0024-lane-check-touched-documents-and-routing.md) | The lane check reads the touched documents and the findings they touch, and routes every disagreement (amends 0023) | accepted (owner, 2026-10-30) |
| [0025](0025-scope-item-use-inventory.md) | Item use and inventory enter scope as game rules: the server's outcomes only, stash and ground-item lifetime in, trading out (amends 0002, beside 0017) | accepted (owner, 2026-10-30, with plan 0060; trading amended by 0033) |
| [0026](0026-scope-in-game-message-layer.md) | The in-game message layer enters scope, both directions; transport, compression, encryption, Battle.net, realm and handshake stay out (amends 0002, 0014) | accepted (owner, 2026-10-30, with plan 0061) |
| [0027](0027-archivist-reader-lanes-tier-a.md) | Archivist reader lanes take the full review instead of the lane check (amends 0023) | accepted (owner, 2026-11-03) |
| [0028](0028-case-and-process-in-experiment-records.md) | A case is what an experiment record cites, a process may hold several cases, and the marks and the split are provenance; sharing stays opt-in with a stated reason (amends 0003) | accepted (owner, 2026-11-04) |
| [0029](0029-import-slots-and-import-boundaries-in-emulation.md) | Imports in emulated reproduction: a declared stand-in in an import slot, and a stop at an import's call (amends 0015, 0021) | accepted (owner, 2026-11-04) |
| [0030](0030-verdict-lanes-and-wiki-tier-a.md) | Verdict lanes and wiki lanes take the full review instead of the lane check (amends 0023) | accepted (owner, 2026-11-04; generator text lanes: amended by 0034) |
| [0031](0031-constants-of-the-code-image.md) | Constants of the code image: a short table with its address and reader only where no exact rule gives it; every rule written as a rule and checked by a survey (amends 0009) | accepted (owner, 2026-11-04) |
| [0032](0032-clean-room-implementation-test.md) | A clean-room implementation test of the specs: a lane outside the four skills implements a slice from the specs alone, its code stays in `workspace/`, its gap ledger enters git | accepted (owner, 2026-11-10) |
| [0033](0033-scope-player-trade.md) | Scope: the player-to-player trade, row `items/trade` (amends 0025) | accepted (owner, 2026-11-10) |
| [0034](0034-local-documentation-site.md) | A local-only documentation site, built by the user from their own game files and our scripts, with animated illustrations (amends 0012, 0030) | accepted (owner, 2026-11-16; export illustrations: amended by 0036) |
| [0035](0035-public-export-hosting.md) | The public export's hosting: a separate repository under the owner's GitHub account, a Starlight site on GitHub Pages (amends 0009) | accepted (owner, 2026-11-16, with plan 0070; illustrations in the export: amended by 0036; copying a cut: amended by 0038) |
| [0036](0036-schematic-illustrations-in-the-export.md) | Schematic illustrations in the public export: our own drawings may leave the machine, game art never (amends 0034, 0035) | accepted (owner, 2026-11-16) |
| [0037](0037-scripted-widgets-in-the-export.md) | Scripted widgets in the public export: small scripts of our own, from the specs' rules and hand-written illustrative rows, checked like page text (amends 0035, 0036) | accepted (owner, 2026-11-17) |
| [0038](0038-one-command-publish-of-the-export.md) | One-command publish of the export: a script copies each cut, the owner's run pushes it (amends 0035) | accepted (owner, 2026-11-17) |
| [0039](0039-harness-private-method-public.md) | The agent harness is private in LLM_Skills; the method documents the public tree relies on (evidence rules, pseudocode conventions, templates, runtime harness and play rules) are public in `docs/method/` and `re/method/` | accepted (owner, 2026-12-06) |
| [0040](0040-scope-client-presentation-rendering-ui.md) | Scope: client gameplay visuals, isometric world rendering, UI panels, tooltips, automap and client prediction enter scope at the engine boundary (amends 0002, 0005, 0014, 0025, 0033) | accepted (owner, 2026-12-20, with plans 0078, 0079, 0080) |
| [0041](0041-scope-audio-speech-and-fonts.md) | Scope: audio dispatch, music, NPC speech and bitmap font metrics/text layout enter scope at the engine boundary (amends 0002, 0005, 0014) | accepted (owner, 2026-12-20, with plans 0077, 0081) |
| [0042](0042-scope-lan-wire-framing-and-handshake.md) | Scope: offline LAN TCP/IP wire framing, Huffman stream compression and port-4000 pre-game handshake enter scope; Battle.net, realms and auth stay strictly out (amends 0002, 0014, 0026) | accepted (owner, 2026-12-20, with plan 0076) |
