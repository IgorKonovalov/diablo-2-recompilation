---
based_on:
  - docs/specs/client/tooltips.md 2026-12-20
  - docs/specs/client/automap.md 2026-12-20
  - docs/specs/client/ui.md 2026-12-20
  - docs/specs/client/prediction.md 2026-12-20
---

# Client interface: tooltips, automap, UI panels and movement prediction

Everything the player sees and clicks in the Diablo II interface — item and skill hover popups, the explored automap,
HUD orbs and bars, panel windows, key bindings, and local character and missile motion between server updates — runs on
deterministic rules inside the client.

Everything on this page restates four reviewed specifications: [client/tooltips](../specs/client/tooltips.md#purpose),
[client/automap](../specs/client/automap.md#purpose), [client/ui](../specs/client/ui.md#purpose), and
[client/prediction](../specs/client/prediction.md#purpose). Operating-system graphics and windowing drivers and
wall-clock sleep or vsync pacing stay out of scope.

## How sure each statement is

This page marks its evidence using four phrases matching those four reviewed specs
([tooltips](../specs/client/tooltips.md#entry-points), [automap](../specs/client/automap.md#entry-points),
[ui](../specs/client/ui.md#entry-points), [prediction](../specs/client/prediction.md#entry-points); see
[how we know](how-we-know.md) for the general method):

| Phrase on this page | What stands behind it | Where it stops |
|---|---|---|
| **Observed in play** | Observed at read-only runtime breakpoints across four live single-player Normal sessions (`800×600`, `19,338` of `19,338` checks matched with `0` mismatches and `22` of `22` negative controls): live item stat formatting across `10` item formatter IDs, both stat groups (`dgrp`), and `18` full item tooltips (normal, gem, potion, magic, rare, unique, set, book, live-formed `Stealth` runeword); `284` skill description dispatches across `20` line IDs and `17` tree/HUD skill tooltips (including fractional mana and signed negative per-level mana on `Teleport`); `11,051` automap table lookups, `3,026` tile projections, `42` octagonal reveal checks, and `2,291` persisted automap cells matched bit for bit across four `.map`/`.ma0` save files (including multi-layer switch and reload deduplication); `151` panel mutual-exclusion checks, `118` viewport shifts, `42` bulk panel closes, `74` Life orb, `221` Mana orb, `6` Stamina bar (including live blue bar after a Stamina Potion), `4` Experience bar (both shifted level 80 and unshifted level 30), `3` belt hit-tests, `4` belt hotkey clicks, `35` keymap init/lookups and `5` `.key` files; `1,186` position reconciliations, `94` vital/walk packet unpacks, `8` hard-teleport reassignments with `500` ms fade-in, and `12` live Fire Ball frame-1 double-steps. | Covers single-player `800×600` play and the exact formatters, levels, panels and packets those sessions reached. Unreached branches stay read from the code. |
| **Emulated** | The game's own machine instructions run in a p-code emulator on declared inputs (`203` of `203` tooltip/automap cases across `14` families and `320` of `320` UI/prediction cases across `17` families, `0` mismatches, `0` untraced reads/writes, `37` of `37` negative controls): signed `descpriority` sorting, downward `dgrp` scanning, time-of-day unpacking, `%%` argument shifting, skill element/mana/duration/radius math and attack-rating dispatch, all `3,286` rows of `AutoMap.txt`, lower-wall vertical shift, AVL tree rotations and deduplication, modal panel locking and matrix rules `0..4`, world-view clipping, orb/stamina/XP/belt edge math, keymap bindable-key and rebind rules, bit-packed vital/velocity unpacking (`+128` edge), ping-scaled reconciliation thresholds with velocity lookahead, and multiplayer frame-skip caps. | Covers each function's input-to-output map up to its declared boundary, not unexercised caller wiring beyond it. |
| **Read from the code** | Read directly from the binary without live capture or emulation: the `18` item formatter arms not seen live (including unused `10`, `21`, `25`, `26` and the `25`/`26` negation bug, `12` omitting `1`, and `28` same-class `+3` cap), gamble and speed-bar tooltip layouts, the `56` unexercised skill line bodies, character-screen damage handler bodies, static object automap markers (`list2` offset and `act_misc_seed` mismatch skip), `.map` 4-slot eviction and chained multi-block appends, town panorama extras (`list3`), live automap marker drawing and fade, `640×480` resolution switching, HUD orb smoothing, `50`/`200` ms duplicate packet throttling, cursor warp, Classic Skill Hotkey `9`, `ClientCheckStaminaRun` zero-stamina downgrade, neutral unstuck, and off-screen reconciliation fallthrough. | No live session or emulation has cross-checked these paths yet. |
| **Unknown or out of scope** | Listed under [What is not known yet](#what-is-not-known-yet) ([tooltips](../specs/client/tooltips.md#open-questions), [automap](../specs/client/automap.md#open-questions), [ui](../specs/client/ui.md#open-questions), [prediction](../specs/client/prediction.md#open-questions)). | Outside engine-boundary scope or unexercised live. |

## Item and skill tooltips

```mermaid
flowchart LR
  Stats["Item stats + sockets<br/>sorted ascending descpriority"] --> Group["Downward dgrp scan<br/>emit only on lowest stat ID"]
  Group --> Fmt["Format descfunc 1..28<br/>and range-damage merges"]
  Fmt --> Bottom["Append bottom-to-top<br/>price -> stats -> base -> name"]
  Bottom --> Font["Font engine upward newline<br/>(name lands at TOP)"]
```

Because the client's bitmap font engine steps **upward** on every newline character (see [Game data](game-data.md)),
every item and skill tooltip builder assembles its text buffer **from bottom to top**: the first line appended appears
at the bottom of the popup, and the item or skill title appended last renders at the top (observed in play across `18`
item tooltips and `17` skill tooltips)
([client/tooltips § A](../specs/client/tooltips.md#a-bottom-up-item-tooltip-assembly-and-quality-colours)).

- **Item colours and overrides (read from the code; colour-escape helper observed in play):** quality sets the default
  name colour (white or grey for normal/socketed/ethereal, blue for magic, green for set, yellow for rare, gold for
  unique, orange for crafted, dark green for tempered; red when broken; gold on quest items except Wirt's Leg). A
  hardcoded override forces **orange** on all runes, 1.13+ Respec Essences and the Token of Absolution, Uber Organs,
  and Pandemonium Keys.
- **Priority sorting and stat-group merging (emulated and observed in play):** at startup, the client collects all `207`
  displayable `ItemStatCost` rows and sorts them ascending by **signed 16-bit** `descpriority` so emitting index `0` to
  `206` bottom-up places the highest priority at the top ([client/tooltips § B](../specs/client/tooltips.md#b-descpriority-sorting-property-merging-dgrp-scan-and-stat-evaluation)).
  When all members of a `dgrp` group share the same evaluated value (All Attributes or All Resistances), the checker
  scans **downward** from the highest stat ID to `0`, overwriting its "first" flag on each match so only the **lowest**
  stat ID (`strength` for All Attributes, `fireresist` for All Resistances) emits the merged line and higher members are
  suppressed.
- **All `28` item property formatters (`descfunc` `1..28`):** stock tables use `23` IDs in `descfunc` and `2` in
  `dgrpfunc` (`1` and `19`); IDs `10`, `21`, `25` and `26` are unused in both columns yet present in the switch table.
  Ten formatters (`1, 2, 3, 4, 6, 13, 14, 15, 19, 24`) were observed character-for-character in play, and the rest are
  read from the code ([client/tooltips § C](../specs/client/tooltips.md#c-all-28-itemstatcost-descfunc-arms-128)):
  - **Chance-to-cast extra zero argument (emulated and observed in play):** the client's UTF-16 formatter advances its
    argument pointer even when printing literal `%%`, so `descfunc 15` passes an extra dummy `0` between the percent
    chance and the skill level (e.g., `"14% Chance to cast level 5 Charged Bolt when struck"`).
  - **Unused negation bug (read from the code):** unused `descfunc 25` and `26` negate the numeric register without
    re-formatting the text buffer before jumping into `descfunc 1`, so `+5` prints `"5"` without a minus sign and `-5`
    prints `"+-5"`.
  - **Other item traps (read from the code):** `descfunc 12` leaves the numeric value empty when the value is `1`;
    `descfunc 28` (`oskill`) clamps displayed bonuses to `+3` for a viewer of the skill's own class; `descfunc 17`/`18`
    unpack time-of-day bounds (`period`, `min`, `max` biased by `256` — unpacking emulated, post-unpack formatting read
    from the code).
- **Skill tooltips (`SkillDesc`) and character-screen readouts:** skill-tree hover tooltips append synergy lines
  (`dsc3line7..1`), Next/First Level (`descline1..6`), Current Level (`descline1..6`), secondary lines (`dsc2line1..4`),
  and description/name headers bottom-to-top, while HUD skill buttons omit `dsc3line` (observed in play; speed-bar
  layout read from the code) ([client/tooltips § D](../specs/client/tooltips.md#d-skilldesc-tooltip-builders-core-helpers-and-all-75-descline-arms)).
  All `75` `descline` IDs (`62` stock-used in `1..73` plus `13` unused) evaluate `skilldesccode.bin` formulas via the
  calc VM ([Game data](game-data.md)). Mana per level (`lvlmana`) is a **signed** 16-bit integer — `Teleport` has
  `lvlmana = -1`, dropping its cost from `3` at level `22` to `2` at level `23` (observed in play). Duration divides
  frames by `25` with tenths `((frames % 25) * 10) / 25`, and radius helpers compute `(val * 20) / 3` (full) or
  `(val * 10) / 3` (half) tenths of a yard, flooring whole yards at `1` (emulated and observed in play). Character-screen
  damage dispatches `24` handlers (`descdam 1..24`, read from the code) and attack rating dispatches `5` handlers
  (`descatt 1..5`, dispatch emulated, handler bodies read from the code)
  ([client/tooltips § E](../specs/client/tooltips.md#e-character-screen-descdam-124-and-descatt-15-dispatch)).

## The automap and saved map files

```mermaid
flowchart LR
  Tile["Drawn DT1 tile"] --> Scan["Linear scan AutoMap.txt<br/>per levelType (0xFF wildcards)"]
  Scan --> Rng["Dedicated static client RNG<br/>(stepped even if nCels == 1)"]
  Rng --> Proj["IsoPx / 10<br/>(lower walls: y += 24)"]
  Proj --> Avl["Balanced AVL tree by (y, x)<br/>49-pair cel-group dedup"]
  Avl --> Save["Incremental .map + .ma0-.ma3<br/>list0 Floors, list1 Walls, list2 Objects, list3 Town"]
```

- **Tile-to-cel matching and dedicated RNG (emulated and observed in play):** `AutoMap.txt` (`3,286` rows) is indexed by
  level type and linearly scanned for the first row matching level type, tile type, `Style` (`255` wildcard), and
  **inclusive** `[StartSequence, EndSequence]` (`255` wildcard)
  ([client/automap § A](../specs/client/automap.md#a-automaptxt-loading-and-tile-to-cel-matching)). On every match, the
  client steps a dedicated static [seed](../glossary.md) — completely isolated from server and unit randomness — **even
  when a row has only `1` cel** (`11,051` live lookups matched).
- **Projection, AVL tree and cel-group deduplication (emulated and observed in play):** map tiles convert from macro
  tile coordinates to isometric pixels and divide by `10` (truncating toward zero, so floor/wall cells always sit on
  multiples of `8` in `x` and `4` in `y`); lower wall orientations (`>= 16`) add `+24` to `y` (emulated). Static unit
  and object markers shift by `(+1, -3)` after dividing by `10` (read from the code), explaining why saved object cells
  do not lie on `8`/`4` grids. Cells live in balanced AVL trees ordered by `(y, x)`; on an `(x, y)` tie, a `49`-pair
  cel-group table drops duplicates unless both cels belong to different named wall groups, allowing meeting left and right
  walls to coexist while deduplicating variants of the same wall
  ([client/automap § B](../specs/client/automap.md#b-coordinate-projection-avl-cell-tree-and-cel-group-deduplication)).
- **`.map` and `.ma0`–`.ma3` persistence:** single-player characters store a `24`-byte `.map` ring directory
  (`version = 12`, `nextSlot`, four cached map seeds) paired with four `.ma0`–`.ma3` files
  ([client/automap § C](../specs/client/automap.md#c-map-4-slot-directory-and-ma0ma3-chained-incremental-persistence)).
  Each `.ma*` file begins with a `400`-byte table of `100` offsets (one per `Levels.Layer`), followed by `32`-byte
  chained layer headers (`next_block_offset`, `layer_id`, `extra_dc6_id`, `act_misc_seed`, `size0..3`) and four sorted
  lists of `6`-byte cells: `list0` Floors, `list1` Walls, `list2` static Objects/NPCs, and `list3` Town panorama extras.
  Live saves across four sessions (including switching from Act I Town layer `0` to Catacombs Level 2 layer `22`, and
  reloading `754` saved cells marked already-saved so they are not duplicated) matched `2,291` of `2,291` cells bit for
  bit (observed in play). Four-slot eviction, chained multi-block appends, town panorama `list3`, and skipping `list2`
  whenever a new session's `act_misc_seed` differs from the saved header are read from the code.
- **Exploration reveal and overlays:** every tick the client checks the **octagonal** distance
  `(min(dx, dy) + 2 * max(dx, dy)) / 2` from its last reveal anchor and adds newly rendered tiles whenever the distance
  exceeds `79` (i.e., `>= 80`; observed in play across `42` triggers). Dynamic markers (blue player, red hostile, magenta
  corpse, green party, yellow portals), full-screen vs corner mini-map scaling (`10` vs `20`), `±16`-pixel arrow
  scrolling, center-fade thresholds (`< 150 / 100 / 50`), and the top-right status overlay are read from the code
  ([client/automap § D](../specs/client/automap.md#d-exploration-reveal-dynamic-markers-zoom-scroll-fade-and-hud-overlay)).

## UI panels, HUD gauges and key bindings

- **All `38` panels and mutual exclusion (emulated and observed in play):** UI state lives in a `38`-slot open/closed
  array governed by a `38 × 38` rule matrix (`0` coexist, `1` auto-close the open panel, `2` block the new panel, `3`
  block or assert on HUD, `4` cancel NPC interaction) plus a modal lock that only exempts the stat/skill `+` buttons,
  automap, new-quest button, and pet icons
  ([client/ui § A](../specs/client/ui.md#a-all-38-ui-panels-0x000x25-mutual-exclusion-matrix-and-viewport-shift)). Five
  dormant panel slots have zero open callers in the binary yet retain matrix rows and viewport checks (and one dormant
  slot is classified left-side for world clipping yet full-screen for viewport shifting). Opening a right or left side
  panel shifts the camera horizontally by `-W/4` or `+W/4` (`-200` pixels at `800×600`, observed in play). Bulk close
  (`UiCloseAll`) respects each panel's close flag — **except** closing the Help Screen also closes the Mini-Panel as a
  callback side effect even though Mini-Panel's close flag is `0` (`29` of `29` observed in play).
- **HUD gauges and belt/grid hit-testing (emulated and observed in play):**
  - **Life and Mana orbs (`80` px):** living characters keep a minimum `2`-pixel Life sliver whenever the computed fill
    is `1` or `2` (and green cel frame when poisoned); the Mana orb has no minimum floor
    ([client/ui § B](../specs/client/ui.md#b-hud-orbs-stamina-bar-xp-bar-belt-and-skill-speed-bar)). Frame-to-frame
    smoothing (which snaps immediately on Life damage or jumps `>= 1/8` of max) is read from the code.
  - **Stamina bar (`102` px):** turns **blue** via the `stambarblue` state flag (Stamina Shrine and Stamina Potion —
    observed live after drinking a Stamina Potion), **not** state ID `24`, and turns red below `25` pixels or zero
    denominator.
  - **Experience bar (`119` px):** shifts `gained` and `span` right by `7` bits whenever `gained >= 36,092,162`
    (`0xFFFFFFFF / 119`) to avoid 32-bit multiplication overflow — observed live on both a level `80` character (`104`
    px, shifted) and a level `30` character (`62` px, unshifted).
  - **Belt and inventory grids:** a single resolution selector (`0` for `640×480` read from the code; `1` for `800×600`
    observed in play) indexes both `Inventory.bin` (`29 × 29` px grid cells) and `Belts.bin` (inclusive pixel bounds on
    hit-tests). Belt hotkeys `1..4` route through the belt click handler to emit `UseBeltItem` (observed in play).
    Inventory/panel clicks emit the corresponding C2S packets ([In-game messages](messages.md)) through a
    duplicate-packet throttle (`50` ms for skill casts, `200` ms for other opcodes; read from the code)
    ([client/ui § C](../specs/client/ui.md#c-inventory-grid-hit-testing-click-to-c2s-routing-and-50200-ms-throttle)).
    Mouse-wheel skill cycling skips all left-hand hotkeys (read from the code).
- **Why shipped `default.key` is always rejected (emulated and observed in play):** the loader requires version `37`
  (`1,146` bytes) for `default.key`, but the copy shipped inside the MPQ archives remained at version `36` (`1,126`
  bytes). On a fresh character with no `<char>.key`, the client rejects the MPQ file, copies its compiled-in version
  `37` table (`114` records across `57` actions `0..56`, adding `"Retreat!"` on `Num7` and hard-locking `Esc`), and
  saves a `1,142`-byte `<char>.key`
  ([client/ui § D](../specs/client/ui.md#d-keymapinit-v36v37-defaultkey-fallback-mouse-codes-and-57-action-table)).
  Debug actions `57..75` (`defaultdebug.key`) are compiled out. Five synthetic codes represent Mouse 3–5 and Wheel
  Up/Down (wheel codes are stripped from hold actions that have a key-up handler). One quirk read from the code: the
  skill-hotkey dispatcher checks `slot > 8` before testing Expansion mode, so **Skill Hotkey 9 works in Diablo II
  Classic** while Hotkeys `10..16` require Expansion.

## Movement prediction and server reconciliation

```mermaid
flowchart TD
  Srv["Server update (S2C 0x18 / 0x95 / 0x96)"] --> Vel["Unpack vitals &amp; DecodeVel8<br/>(strict &gt; 0x80 so 0x80 -&gt; +128)"]
  Vel --> Rec["ClientPosReconcile"]
  Rec --> Tol{"Within ping-scaled Chebyshev threshold<br/>OR lookahead distSq &lt; 100?"}
  Tol -->|yes| Keep["Accept client position<br/>(NO smooth interpolation)"]
  Tol -->|no| Who{"Which unit?"}
  Who -->|"Local player"| Sync["Send C2S 0x5F (curX, curY)<br/>NO local teleport"]
  Who -->|"Remote player / monster"| Snap["Immediate hard teleport to server pos"]
  Sync --> P15["Server accepts OR sends S2C 0x15<br/>-> unconditional hard teleport (+ 500 ms fade)"]
```

- **`25` Hz cadence and single-player mirror:** the client runs at `40` ms per tick (`25` Hz, observed in play)
  ([client/prediction § A](../specs/client/prediction.md#a-25-hz-tick-loop-single-player-server-mirror-local-stepping-and-missiles)).
  In single-player (`gameMode = 0`), the client directly copies the in-process server unit's `DynamicPath`, waypoints
  and mode every tick (observed in play across `212` frames), so single-player never experiences client movement drift.
  In multiplayer, catch-up ticks are capped by an FPS-and-backlog step formula (emulated). Local movement calls the
  same path-stepping function as the server with step factor `0` (interpreted as `1.0` full tick; observed in play).
  The client does **not** simulate stamina drain locally: Run downgrades to Walk only after server-synced stamina
  reaches `0` (read from the code).
- **Local missile frame-1 double-step (observed in play):** linear missiles owned by the local player execute two
  movement steps on frame `1` (`12` of `12` live Fire Ball casts), putting the visual missile one tick ahead at launch.
- **Vital/walk packets and the `+128` velocity quirk (emulated and observed in play):** `S2C 0x18`, `0x95` and `0x96`
  deliver LSB-first bit-packed life/mana/stamina, server coordinates and 8-bit velocity deltas
  ([client/prediction § B](../specs/client/prediction.md#b-s2c-0x18-0x95-and-0x96-lsb-first-bit-unpacking-and-asymmetric-decodevel8)).
  All three decode velocity using strict `raw > 128` (`0x80`), so byte `128` decodes as **`+128`** instead of `-128`
  (emulated).
- **No smooth position interpolation (emulated and observed in play):** the client never smoothly slides a desynced
  character toward the server's position
  ([client/prediction § C](../specs/client/prediction.md#c-clientposreconcile-and-s2c-0x15-hard-teleport)).
  Instead, `ClientPosReconcile` compares Chebyshev distance against ping-scaled tolerances (`3`, `5` or `7` subtiles
  for local player Neutral, Walk/other or Run, plus `(ping + 50) >> 7`; `15` for remote players; `5`/`7`/`15` for
  monsters; `10` or `0` in forced modes). A miss can still be rescued if `predX > 0`, strict squared distance to the
  server is `< 100` (so distance `10` subtiles fails), and the server's next velocity step moves closer to the client.
  On desync, remote players and monsters snap immediately (emulated), whereas the **local player does not teleport** —
  it transmits `C2S 0x5F` with its own position so the server can either accept it or reply with `S2C 0x15`
  (`ReassignUnit`), which unconditionally hard-teleports the unit and runs a `500` ms fade-from-black when the flash
  byte is non-zero (observed in play on waypoint travel to Catacombs Level 2).

## What is not known yet

Every open question below is carried from the four reviewed specs:

- **Tooltips ([client/tooltips open questions](../specs/client/tooltips.md#open-questions)):** the `18` item
  `descfunc` arms outside the `10` observed live, gamble and speed-bar tooltip layouts, the `56` unexercised
  `SkillDesc` `descline` bodies, and the character-screen `descdam` / `descatt` handler bodies remain read from the
  code.
- **Automap ([client/automap open questions](../specs/client/automap.md#open-questions)):** static unit marker `list2`
  placement, `.map` 4-slot eviction, chained multi-block appends, `act_misc_seed` mismatch `list2` skipping, town
  panorama `list3` extras, and live dynamic marker/fade/HUD drawing remain read from the code.
- **UI and keymap ([client/ui open questions](../specs/client/ui.md#open-questions)):** `HudSmoothStat` floating-point
  smoothing, live `640×480` resolution set `0`, `100` ms ESC/Chat cooldown and dead-player respawn, `50`/`200` ms
  duplicate-packet throttling, side-panel cursor warp, and live key-rebind UI interaction remain read from the code
  (or emulated where noted).
- **Prediction ([client/prediction open questions](../specs/client/prediction.md#open-questions)):** live multiplayer
  desync (`C2S 0x5F` / remote snap / monster snap, corroborated under emulation), off-screen reconciliation fallthrough,
  live lag frame-skip caps, zero-stamina Run-to-Walk downgrade, and neutral unstuck remain unexercised in live play.

## Where to read more

- [Item and `SkillDesc` tooltips specification](../specs/client/tooltips.md)
- [Client automap specification](../specs/client/automap.md)
- [Client UI panels, HUD and keymap specification](../specs/client/ui.md)
- [Client movement prediction and reconciliation specification](../specs/client/prediction.md)
- [Client overview](../specs/client/README.md) — complete Client band map
- [In-game messages](messages.md) — C2S and S2C packet layouts referenced by UI and prediction
- [Game data](game-data.md) — bitmap fonts, string tables and calc bytecode
