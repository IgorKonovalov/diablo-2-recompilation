# ADR-0040 — Client gameplay visuals, isometric world rendering, UI panels, tooltips, automap and client prediction enter scope

> **Status:** accepted (owner, 2026-12-20, with the approval of plans 0074–0081)
> **Date:** 2026-12-20
> **Amends:** [ADR-0002](0002-scope-creation-paths-and-enablers.md), [ADR-0005](0005-presentation-formats-tools-only.md), [ADR-0014](0014-scope-game-simulation.md), [ADR-0025](0025-scope-item-use-inventory.md) and [ADR-0033](0033-scope-player-trade.md) (each excluded client rendering, UI, input handling and client-side prediction)
> **Related plan(s):** [0078-client-visuals-cof-overlays-palettes](../plans/done/0078-client-visuals-cof-overlays-palettes.md), [0079-isometric-world-renderer-and-lighting](../plans/done/0079-isometric-world-renderer-and-lighting.md), [0080-client-ui-tooltips-automap-prediction](../plans/done/0080-client-ui-tooltips-automap-prediction.md)

## Context

With all 49 server, creation, simulation and in-game message rows of the original and expanded research map at `reviewed` status, a reimplementer can build a faithful server and verify it against the golden traces, yet still cannot build a compatible playable client from `docs/specs/` alone. ADR-0002, ADR-0005, ADR-0014, ADR-0025 and ADR-0033 kept client presentation, rendering, UI panels, input handling and client movement/animation prediction out of scope so they would not compete with server mechanics while those were unfinished.

The data side is already most of the way there. Under [ADR-0005](0005-presentation-formats-tools-only.md) and [plan 0068](../plans/done/0068-game-files-coverage.md), `tools/` and [`docs/formats/`](../formats/README.md) already decode DT1, DS1, DC6, DCC, COF, COF bundles, palettes and `animdata.d2`, and every client-loaded excel table (`Overlay`, `Composit`, `compcode`, `SkillDesc`, `AutoMap`, `PlrMode`, `MonMode`, `ObjMode`, `colors`) already has a schema doc. What is missing is how `Game.exe` turns those files and the server-to-client messages of [`net/messages`](../specs/net/messages.md) into draw lists, colour transforms, tooltips, automap cells, UI actions and predicted local unit motion.

For example, [`item-palette.md`](../formats/item-palette.md) still carries `[L]` pairings for item colour shifts, [`data/0006`](../findings/data/0006-loaded-tables-and-bundles.md) names `GreenBlood.dat`, `RandTransforms.dat` and the 70 `palshift.dat` files without specifying how the client applies them, and `Skills.txt` / `Missiles.txt` carry client function indices (`CltStFunc`, `CltDoFunc`, `CltPrgFunc`, `CltHitFunc`) whose server counterparts are catalogued while their client bodies are unread.

## Decision

The **client presentation, world rendering, UI and prediction layers** enter scope as a **Client** band of the research map, specified to the **engine boundary** (stopping at Win32 windowing, GDI, DirectDraw, Direct3D and Glide driver calls, which take an already-ordered list of positioned, palette-indexed or shaded sprite/tile blits and raw OS mouse/key events):

1. **Client gameplay visuals** ([plan 0078](../plans/done/0078-client-visuals-cof-overlays-palettes.md), rows `client/compositing`, `client/overlays`, `client/effects`): COF path and bundle resolution (`fn:COMPOSIT_BuildCofName@0x0064F5B0`, `data:g_ClientCofCache@0x007A78F0`), the 16-layer `Composit` draw order per direction and frame, equipment and monster component selection, `.pl2` shade/blend lookups, monster `palshift.dat` / `randtransforms.dat` / `greenblood.dat` and item colour-shift rules, `Overlay` attachment and frame lifecycle (`fn:sub_00664150_OverlayLoad@0x00664150`), and every stock-referenced client skill and missile function (`CltStFunc`, `CltDoFunc`, `CltPrgFunc`, `CltHitFunc`), including proof that client visual RNG draws stay isolated from server seeds.
2. **Isometric world renderer and lighting** ([plan 0079](../plans/done/0079-isometric-world-renderer-and-lighting.md), row `client/renderer`): world subtile/tile to screen pixel projection, camera centering and shake/offset, visible-room walk, painter's-algorithm draw order across floors, shadows, lower/upper walls, roofs, units, missiles, items and overlays, player wall and roof fade (`0x400` and visibility tests), subtile light-radius accumulation and act ambient RGB/intensity tinting, and client weather particles.
3. **Client UI, tooltips, automap and prediction** ([plan 0080](../plans/done/0080-client-ui-tooltips-automap-prediction.md), rows `client/ui`, `client/tooltips`, `client/automap`, `client/prediction`): panel state machines and HUD controls (inventory, belt, stash, cube, vendor, gamble, trade, character, skill tree, quest log, hireling and party screens) and the C2S packets each action emits, item property tooltip formatting (`ItemStatCost` `desc*` and `dgrp*` columns) and `SkillDesc` + `skilldesccode.bin` tooltip assembly, `AutoMap.txt` cel selection and `.ma0`–`.ma3` map persistence, `default.key` input routing, and client-side movement/mode prediction with `0x15` / `0x95` / `0x96` server reconciliation.

The **evidence bar** is unchanged from [ADR-0001](0001-target-toolchain-evidence-sources.md): code reading gives `[I]`; `[C]` requires an independent second source — deterministic file/table byte reproduction, p-code emulation ([ADR-0015](0015-emulated-reproduction.md), [ADR-0021](0021-observed-boundaries-in-emulation.md), [ADR-0029](0029-import-slots-and-import-boundaries-in-emulation.md)), or logged gdb capture at engine boundaries ([ADR-0003](0003-runtime-experiments.md)). Rendered PNGs under `workspace/render/` remain visual sanity checks ([ADR-0005](0005-presentation-formats-tools-only.md)) and never promote a claim to `[C]` on visual inspection alone. Wall-clock OS sleep/vsync pacing and graphics-API rasterizer internals stay out of scope.

## Consequences

### Positive

- Together with the server specs and [`net/messages`](../specs/net/messages.md), `docs/specs/` covers both halves of a playable single-player or LAN reimplementation.
- Every loaded client table (`Overlay`, `Composit`, `SkillDesc`, `AutoMap`) and client colour file (`palshift.dat`, `randtransforms.dat`, `greenblood.dat`, `.pl2`) gets anchored behavioural semantics, retiring the remaining `[L]` colour-shift heuristics in [`item-palette.md`](../formats/item-palette.md).
- Stopping at the engine's abstract blit and input-event boundary keeps specs portable across modern graphics backends while preserving exact draw order, coordinates, palette indices and tooltip strings.

### Negative

- **Large binary surface.** Client UI, tooltip formatting, client skill/missile functions and isometric sorting span hundreds of functions in `0x00440000`–`0x00520000` and `0x00590000`–`0x00660000`; plans must batch static readings and cap headless Ghidra instances to the 30 GB host budget.
- **Client gdb logging in interactive UI flows** requires scripted X11 mouse/key steps (`d2run.py --steps`) or p-code emulation of pure formatters (such as tooltip and projection math) so runs stay reproducible without manual pixel clicking.
- **Public export redaction (`ADR-0009`, `ADR-0035`).** UI and renderer tables over 20 rows (such as `descfunc` formatters or `Clt*` catalogues) will need explicit X6 review before entering any future export cut.

### Neutral

- Existing reviewed server specs do not reopen unless a client reading exposes a shared helper discrepancy (routed via `docs/backlog/` as usual).
- Presentation decoders in `tools/` remain stdlib-only (`python3 -I`) and keep all rendered assets inside gitignored `workspace/`.

## Alternatives considered

**Keep client systems tools-only under ADR-0005.** That sufficed while server mechanics were unfinished, but leaves `Clt*` functions, `SkillDesc`, `AutoMap`, lighting, tooltips and UI interaction completely unspecified once the server spec is done. Rejected because the owner asked to plan the remaining undocumented systems in `Game.exe` and the MPQs.

**Specify down to DirectDraw / Direct3D / Glide vtable calls and Win32 message pumps.** Those wrappers translate the engine's already-sorted blit descriptors and palette tables into legacy Windows APIs a modern reimplementation will not use, adding noise without game-rule or visual fidelity. Rejected in favour of the engine blit/input boundary.

**Accept visual PNG inspection as `[C]` evidence for rendering and UI.** Eye checks miss off-by-one subtile sorts, blend-table indices and edge branches. Rejected so `[C]` keeps one uniform meaning across the repository.
