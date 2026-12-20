---
based_on:
  - docs/specs/client/README.md 2026-12-20
  - docs/specs/client/compositing.md 2026-12-20
  - docs/specs/client/overlays.md 2026-12-20
  - docs/specs/client/effects.md 2026-12-20
  - docs/specs/client/renderer.md 2026-12-20
---

# Client visuals: layered sprites, colour shifts, overlays, effects and world rendering

When Diablo II draws a frame, the server only sends compact updates — unit positions, modes, equipment, states, cast
triggers and act clock ticks — while the client projects the isometric world, sorts every floor, shadow, wall, roof and
unit into painter's order, fades occluding walls and roofs around the player, rebuilds the subtile light grid and
weather particles, and assembles every layered sprite, colour tint, spell overlay and cosmetic projectile on its own
without ever colliding with server unit IDs or touching server [randomness](randomness.md).

Everything here restates five reviewed specifications: the [client overview](../specs/client/README.md#purpose),
[COF layer compositing and palette shifts](../specs/client/compositing.md#purpose),
[client overlays](../specs/client/overlays.md#purpose),
[client skill and missile effects](../specs/client/effects.md#purpose), and
[isometric world rendering and lighting](../specs/client/renderer.md#purpose). Operating-system graphics wrappers
(Win32, GDI, DirectDraw, Direct3D, Glide), video codecs and wall-clock frame pacing stay out of scope; what the server
does when a skill or missile hits lives on [Skills and missiles](skills.md) and [Stats and states](stats-and-states.md).

## How sure each statement is

This page marks its evidence using four phrases, matching the tags of
[client/compositing](../specs/client/compositing.md#entry-points),
[client/overlays](../specs/client/overlays.md#entry-points),
[client/effects](../specs/client/effects.md#entry-points) and
[client/renderer](../specs/client/renderer.md#entry-points) (see [how we know](how-we-know.md) for the general method):

| Phrase on this page | What stands behind it | Where it stops |
|---|---|---|
| **Observed in play** | Observed at read-only runtime breakpoints across two fresh single-player capture sets: five Normal sessions for sprites, palettes, overlays and client effects (`23,179` of `23,179` events matched with `0` mismatches and `11` of `11` negative controls: `15` act COF bundle loads across Acts I, III, IV and V, `1,338` COF loads, `1,200` direction remaps, `290` low-direction snaps, `1,200` layer-order lookups, `1,444` composite unit draws, `50` `.pl2` loads across `7` palettes, `218` item colour-shift lookups, `211` monster creations including `3` bosses hitting the `>= 30` clamp, `108` overlay creations, `6,542` overlay ticks, `4` mode-8 rotations, `4,696` overlay draws, `1,300` local unit allocations, `1,953` unit hash inserts, `868` local missile removals, `838` client missile ticks and `87` client missile hits); and seven `-w` GDI `800×600` sessions across `7` levels for world rendering and lighting (`12,051` of `12,051` checks matched with `0` mismatches and `13` of `13` negative controls: `63` render-state frames and 8-pass sequences, `26` panel shifts across modes `0..3` including `6` mode-3 skips, `420` orthographic picks, `3,736` tile bins and `1,630` unit bins, `301` room unit sorts, `10` diagonal blit-order traces, `147` floor material checks including Act V snow, `30` Pop triggers, `111` roof snaps, `929` wall cutaway checks, `164` wall snaps, `49` player light-radius updates, `1,032` act-clock and `171` fixed-level ambient checks, `146` light-grid rebuilds, `14` full `48×48` circle stamps covering `32,256` cells, `1,650` RGB accumulations and `575` light-grid samples). | Covers only the `-w` GDI `800×600` path and the acts, levels, gear, states, monsters, overlays and `21` skill/missile handlers those sessions reached. Unreached branches stay read from the code. |
| **Emulated** | The game's own machine instructions run in a p-code emulator on declared inputs and checked bit for bit with `0` mismatches and `0` untraced memory accesses: `1,417` compositing and palette cases (`448` valid direction remaps + `4` fatal asserts, `50` snaps + `2` asserts, `25` COF order pointers, `739` item shift/pack/decode calls, `82` monster shift lookups + `2` asserts, `65` boss tint rolls covering all `30` residues), `104` client-effect cases (local ID wrap, bit-21 hash partition, skill/missile dispatchers, missile flicker, Cloak of Shadows start gate, Blizzard and Freezing Arrow hits), and `386` renderer cases (`7` orthographic projection/inverse helpers, `48` screen picks including perspective, `25` Direct3D 30°-pitch perspective projections and the `8,192`-entry reciprocal-Z LUT, `25` room unit sorts, `33` floor material decodes, `24` wall cutaway checks, `40` octagonal distances, `30` RGB accumulations, `8` light circles including low-quality caps and `6` light samples). | Covers the function's input-to-output map up to each run's declared callee boundary, not caller wiring beyond it. |
| **Read from the code** | Read directly from the binary without live capture or emulation: Act II's COF bundle slot, special layers `S7`/`S8`, COF header boxes and `b1..b4` flags, equipment and `compcode` token selection, `.pl2` draw modes `0..7` and the RLE pixel blitter, state hue shifts, frozen-player and blank unique/set item shift rules, SuperUnique `Utrans >= 30` clamping, `greenblood.dat` and the `Overlay.LocalBlood` dead-result bug, overlay modes `0`, `1`, `5` and `7`, `1ofN > 1` state rolls, the `OverlayHeight = 0` `+75` pixel fallback, the `0`-server call-graph proof, the `243` unexercised skill/missile catalogue bodies, fullscreen Direct3D/Glide backend selection, `640×480` mode, trapezoidal screen shake, room frustum culling and the `3,000`-node pool cap, `DrawGridAdd*` tail-skip insertion, `Levels.DrawEdges`/`FloorFilter`/`LOSDraw`, Pass-0 backgrounds, animated lava stepping, 3D `500 ms` fade ramps, 2D `.pl2` alpha thresholds and uniform-ambient roofs, quest ambient overrides, dynamic/static LOS shadowcasting, and client weather particles (including Level `121` blizzard snow). | No live session or emulation has cross-checked these paths yet. |
| **Unknown or out of scope** | Listed under [What is not known yet](#what-is-not-known-yet) ([compositing](../specs/client/compositing.md#open-questions), [overlays](../specs/client/overlays.md#open-questions), [effects](../specs/client/effects.md#open-questions), [renderer](../specs/client/renderer.md#open-questions)). | Outside engine-boundary scope or unexercised live. |

## How a composite sprite is assembled

Every player, monster and object is drawn from a composite descriptor (`.cof`) naming up to 16 `Composit` body-part
layers (`HD`, `TR`, `LG`, `RA`, `LA`, `RH`, `LH`, `SH`, `S1`–`S8`), paired with per-layer `.dcc` sprite animations
([compositing § A](../specs/client/compositing.md#a-cof-resolution-dual-512-bucket-caches-and-loose-cof-fallback),
[§ C](../specs/client/compositing.md#c-16-layer-composit-draw-priority-walk-cof-layer-bytes-and-compcode-tokens)).

```mermaid
flowchart LR
  Unit["Unit mode, facing,<br/>gear or monster variants"] --> Cache["COF lookup:<br/>player loose cache vs<br/>act bundle + loose fallback"]
  Cache --> Dir["Direction remap<br/>((facing + 32 / D) * D / 64) mod D"]
  Dir --> Pre["Draw PreDraw = 1 overlays"]
  Pre --> Walk["Walk CofOrderPtr back-to-front<br/>(direction-major, layers 0..L-1)"]
  Walk --> Blit["Apply blend mode 0..7<br/>and item / state / monster shift"]
  Blit --> Post["Draw PreDraw = 0 overlays"]
```

### Two COF caches and why Act V falls back to loose files

The client maintains two separate 512-bucket COF hash caches ([compositing § A](../specs/client/compositing.md#a-cof-resolution-dual-512-bucket-caches-and-loose-cof-fallback)):

- **Players** always route to a dedicated character cache that is never populated from a bundle. Although `chars_cof.d2`
  ships in the archives, it is never referenced anywhere in the game; as observed in play (`15` of `15` act loads and
  `59` of `59` player COF loads), every player `.cof` is read as a loose file on first use and cached by its 7-character
  stem.
- **Monsters and objects** route to the act COF cache, populated on act load from `cmncof_a1.d2` through `cmncof_a4.d2`
  and **`cmncof_a6.d2` for Act V** (observed in play across Acts I, III, IV and V; Act II's `cmncof_a2.d2` slot is read
  from the code). Neither `cmncof_a5.d2` nor `cmncof_a7.d2` is ever opened. Because `cmncof_a6.d2` holds only `650`
  records (`64` expansion-monster COFs), every missing expansion monster or object COF falls back cleanly to a loose
  `.cof` read (`1` Act V bundle hit alongside `133` Act V loose-fallback hits observed in play).

Before looking up a COF name, read from the code, the path builder remaps player modes `KK`/`SQ` and monster mode `KB`
to `gh`, forces non-one-handed player weapon classes to `hth` in mode `S1`, and forces monster death/dead modes (`DT`,
`DD`) to `hth` unless `MonStats2.compositeDeath` is set ([compositing § A3](../specs/client/compositing.md#a-cof-resolution-dual-512-bucket-caches-and-loose-cof-fallback)).

### Direction rounding and layer draw order

A unit's 64-step facing (`0..63`) is mapped to a COF direction count `D` (`1, 2, 4, 8, 16, 32` or `64`) by rounding to
the nearest bin rather than truncating: `((facing + 32 / D) * D / 64) mod D`, emulated across all `448` valid pairs and
observed in play across `1,200` calls ([compositing § B](../specs/client/compositing.md#b-direction-index-remap-and-low-direction-snap)).
Low-direction units (`8 → 4` or `16 → 8`) pass through a paired snap table first (`50` emulated cases and `290` live
calls).

To draw a frame, the client indexes the COF's layer-order block **direction-major** — `(dir * F + frame) * L` — and
walks the `L` layers from index `0` (furthest back) to `L − 1` (closest to the camera), emulated (`25` cases) and
observed in play (`1,200` order lookups and `1,444` composite draws across weapon swaps `1hs`, `1ss`, `2hs`, `hth` and
`stf`) ([compositing § C](../specs/client/compositing.md#c-16-layer-composit-draw-priority-walk-cof-layer-bytes-and-compcode-tokens)).
Read from the code:

- **Layer `S7` (index `14`)** draws no sprite of its own; if the unit has an attached missile or a unit carrying the
  `attached` state (such as a Demon Imp mounted on a Siege Tower), it recursively draws the attached unit at that exact
  depth slot.
- **Layer `S8` (index `15`)** clears the unit's monster/state colour shift and substitutes `greenblood.dat` when
  regional green blood is enabled.
- **COF header and layer flags:** header `box0..box3` supply screen-space culling and click-box bounds; per-layer bytes
  `b1..b4` encode `shadow`, `selectable`, `transparent`, and `trans_type` (`0..6`), with `b1` driving the separate
  projected shadow pass.
- **Component tokens:** player armour layers (`TR`, `LG`, `RA`, `LA`, `S1`, `S2`) read the torso armour's six body-part
  weights (`lit`, `med`, `hvy`); weapon layers handle crossbow/bow overrides and Holy Shield's `"hsh "` token on the
  shield layer; monsters resolve their pre-rolled variant bytes through `MonStats2` and `compcode.txt`; objects always
  use `"lit "` and `"hth "`.

## Palette tables, blend modes and colour shifts

Every act loads a `pal.pl2` file containing the 256-colour base palette, 32 darkness/light levels, 16 inventory fade
steps, 111+ state hue shifts, text-colour remaps, and six 256 × 256 blend tables ([compositing § D](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)).
Across `50` live palette loads covering `7` palettes (`act1`, `act3`, `act4`, `act5`, `fechar`, `loading`, `sky`), every
file-backed sub-table in memory matched `pal.pl2` byte for byte — with one surprise observed in play: the loader writes
Win32 `PALETTEENTRY` flags `0x05` onto every fourth byte of `base_palette`, overwriting the file's `0x00` padding bytes.

### Blend modes and the RLE blitter

Read from the code, both 2D software renderers (DirectDraw and GDI) map `draw_mode` `0..7` identically: modes `0`, `1`
and `2` select 25%, 50% and 75% alpha blends (with ethereal right/left-hand weapons using mode `1` and ethereal shields
using mode `2`, observed in play across `179` weapon draws and `159` shield draws), mode `3` selects additive blend
(used by `284` of `293` stock overlays), mode `4` multiplicative, mode `5` normal opaque lighting, mode `6` the
asymmetric extra blend, and mode `7` a runtime-computed `1.70×` hover highlight
([compositing § D2](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)).
Mode `8` (used by one stock overlay, `tentacleheadbloodripple`) falls through to opaque while reading one word past the
8-entry mode-kind table (overwritten before blitting).

Read from the code, the RLE pixel blitter carries two subtle traps
([compositing § D5](../specs/client/compositing.md#d-pl2-sub-table-loading-draw-modes-07-blend-overrides-and-rleblit)):
it has no guard against a literal `0` pixel byte inside a literal run (so any literal `0` is remapped), and while an
opaque shifted sprite applies `shift` before `light`, a sprite carrying **both** a non-null `light` table and a non-null
`blend` table silently drops `shift` altogether.

### Item colour shifts

Item recolouring pairs a base transform file (`Armor`/`Weapons` `Transform` on worn/ground views, `InvTrans` in
inventory) with a `0..20` colour index from `colors.txt` ([compositing § E](../specs/client/compositing.md#e-item-colour-shifts-itemspalettedat-and-item-cel-selection)):

- **Types `3` (`gold`) and `4` (`brown`) are never served.** Although all eight `.dat` files load at startup, both map
  getters return no map for types `3` and `4` (emulated across `739` calls and observed in play across `218` lookups).
- **Type `8` (`invgreybrown`) wraps mod 256.** Packing `(type << 5) + (colour & 31)` into one byte wraps `8 << 5 = 256`
  to top bits `0`, which the decoder maps back to slot `8` (emulated and observed in play across `211` pack calls).
- **Priority and suppression (read from the code):** owner state item-colours win first; unique and set items with a
  blank colour column receive no shift (no fallback to affixes); magic/rare items take the first coloured suffix then
  prefix then automagic; other qualities take the first socketed gem then automagic; and frozen players (`colorshift`
  `108`) suppress worn-item shifts so the cold blue tint dominates.

### Monster colour shifts and the `>= 30` clamp bug

When a monster is created on the client, its colour-shift index cascades through four sources
([compositing § F](../specs/client/compositing.md#f-monster-colour-shifts-palshiftdat-randtransformsdat-greenblooddat)):

1. Base `MonStats.TransLvl + 2` (`2..9`, or `2` if `>= 8`).
2. If the monster has the **boss** flag (`0x08` — plain champions with only `0x04` are not tested here) and does not
   set `noUniqueShift`, the client re-seeds the monster's own client seed with `(nameSeed & 0xFFFF) + classId`, steps it
   once, and rolls `(lo mod 30) + 9`, producing a value in `9..38` (emulated across all `30` outcomes and observed in
   play across `7` boss rolls).
3. Non-zero `MonStats2.Utrans` for the current difficulty overrides it (read from the code: `255` on Necromancer
   skeletons and mages selects slot `0` if hostile or `1` if allied).
4. Non-zero `SuperUniques.Utrans` for the current difficulty overrides it (observed in play on Eldritch `21` and
   Bishibosh `11`).
5. **The `>= 30` clamp:** before storing the index, `ClientMonCreate` replaces any value `>= 30` with **`2`**
   (`palshift.dat` slot `2`) instead of checking against `38`. Observed in play across `211` monster creations, three
   random bosses that rolled `33`, `36` and `38` were all clamped down to `2` — silently discarding the top eight
   entries of `randtransforms.dat` on `9` of every `30` boss rolls. Read from the code, the same clamp also catches all
   `12` of `66` stock SuperUniques whose `Utrans` is `30` or higher (which incidentally stops `Wyand Voidfinger`'s `38`
   from tripping the lookup's `8..37` fatal assertion).

When drawing, `palshift.dat` slots `0` and `1` are restricted strictly to `necroskeleton` and `necromage` (emulated),
slots `2..7` switch to a pre-merged `greenblood.dat` copy when `Data\Local\Color.txt` starts with `'1'` and
`MonStats2.localBlood = 2` (emulated; unread live in the English install), and `8..37` index `randtransforms.dat`
(emulated) ([compositing § F3](../specs/client/compositing.md#f-monster-colour-shifts-palshiftdat-randtransformsdat-greenblooddat)).

## Overlays: attachment, lifecycle modes and state rotation

Every active `Overlay.txt` animation is an `0xA8`-byte node prepended to a unit's own overlay list — read from the code,
there is no standalone world-coordinate overlay list ([overlays § A](../specs/client/overlays.md#a-overlay-creation-gating-positioning-and-dynamic-light)).

```mermaid
flowchart TD
  Create["OverlayCreate on unit"] --> Cel["maxFrameFp = celFrames * 256<br/>(from sprite file, NOT Overlay.Frames)"]
  Cel --> Light["Height offset + optional LightNode<br/>(radius clamped 1..18 * 8)"]
  Light --> Tick["OverlayTick (10 lifecycle modes 0..9)"]
  Tick -->|"mode 6"| Gleam["itemgleam: pause LoopWaitTime ms<br/>between flashes"]
  Tick -->|"mode 8"| Rot["Concurrent states: rotate upward<br/>by stateId every 50 ticks"]
  Tick -->|"mode 4 / 9"| Chain["Cast overlay ends -> spawn<br/>overlay1 / overlay2 loops"]
```

Key behaviours observed in play (`108` creations, `6,542` ticks, `4` rotations, `4,696` draws) and read from the code
([overlays §§ A–D](../specs/client/overlays.md#a-overlay-creation-gating-positioning-and-dynamic-light)):

- **Cel frame counts win over `Overlay.Frames`.** The overlay length always comes from the loaded `.dcc`/`.dc6` file's
  own frame count (`celFrames << 8`), never from `Overlay.txt`'s `Frames` column. Observed in play, `21` of `108`
  creations across `7` stock rows (`ice_cast_3`, `fire_hit`, `battlecry` and four others) differed from `Overlay.Frames`;
  read from the code, `Overlay.Frames`, `Dir`, `Open` and `Beta` have no live runtime reader.
- **Positioning and lights.** Screen `y` adds `Height2` for players, `Height1` for items/others, or
  `Height[OverlayHeight − 1]` for monsters (observed in play; read from the code, `OverlayHeight = 0` adds a hardcoded
  `+75` pixels instead of `Height1`). Rows with a non-zero `Radius` attach a dynamic light node whose radius ramps from
  `InitRadius` to `Radius` (clamped `1..18` and multiplied by `8`; verified live on Shiver Armor, Thunder Storm, Shout
  and Teleport).
- **Ten lifecycle modes (`0..9`).** Observed in play for modes `2` (one-shot), `3` (infinite loop), `4` (cast-to-loop
  chain), `6` (ground `itemgleam`, pausing `4,000` ms between flashes and stepping the local player's client seed twice
  when `startJitter = 8`), `8` (cycling state overlay) and `9` (cycling cast-to-loop chain). Modes `0` (mode-locked),
  `1` (countdown), `5` (freeze last frame, e.g. Anya's ice cage), `7` (hardcoded Bone Armor `0x8D`/`0x8E` transition),
  the same-millisecond `GetTickCount()` double-tick guard, and the four stackable overlay IDs (Bone Armor and Hand of
  God, exempt from same-ID replacement) are read from the code
  ([overlays § B](../specs/client/overlays.md#b-per-frame-ticking-lifecycle-modes-09-and-mode-8-state-rotation)).
- **50-tick state-overlay rotation.** When a unit carries multiple cycling states (such as `Shout`, `Battle Orders` and
  `Battle Command`), only one state ID is shown at a time; every `50` ticks, the client switches to the next higher
  active state ID and wraps to the lowest (`32 → 51 → 26 → 32`, observed in play)
  ([overlays § B2](../specs/client/overlays.md#b-per-frame-ticking-lifecycle-modes-09-and-mode-8-state-rotation)).
- **`PreDraw` passes and the `LocalBlood` bug.** `PreDraw = 1` overlays draw behind the unit (`326` draws observed in
  play, e.g. `thunderstormback`) and `PreDraw = 0` overlays draw in front (`1,056` draws), using `Overlay.Trans` as the
  `.pl2` blend mode. Read from the code, `Overlay.LocalBlood = 1` calls the green-blood getter but immediately overwrites
  the result register and pushes `NULL`, so no overlay ever receives `greenblood.dat`
  ([overlays § C3](../specs/client/overlays.md#c-rendering-predraw-trans-and-hud-charge-icons)).
- **Triggers (read from the code).** Server-to-client state packets `0xA7`, `0xA8` and `0xAA` apply `castoverlay` and
  `overlay1`/`overlay2` (rolling `1ofN` on the unit's client seed) and run custom multi-tier handlers for Bone Armor,
  Cyclone Armor, Maul and Feral Rage; `0xA9` spawns `removerlay` and strips all `1ofN` variants. Missiles attach
  `ProgOverlay`, skills attach cast/target overlays, ground items attach mode-6 `itemgleam`, and Assassin charge-up
  icons (`States.pgsvoverlay`) draw in the HUD corner
  ([overlays § D](../specs/client/overlays.md#d-triggers-s2c-state-packets-0xa70xaa-missiles-skills-objects-and-items)).

## Client skill and missile effects: dispatch and isolation

Five client-side dispatch tables mirror the server's skill and missile catalogues for purely visual work: `70` skill
start slots (`53` non-null, `51` stock IDs), `130` skill do slots (`96` non-null, shared across `74` `cltdofunc`, `12`
`cltprgfunc`, `2` `ItemCltEffect`, and `6` per-frame `States.cltactivefunc`), `2` state-event slots (`1` non-null:
Chilling Armor), `91` client missile do slots (`68` non-null, `65` stock IDs), and `81` client missile hit slots (`47`
non-null, `46` stock IDs) ([effects § Constants](../specs/client/effects.md#constants)). All `264` non-null slots across
the four main tables point to distinct functions (read from the code).

```mermaid
flowchart LR
  S2C["S2C 0x4C/4D, 0x99/9A, 0x73<br/>or anim action frame"] --> Disp["CltSkillStart / CltSkillDo /<br/>CltMissileDo / CltMissileHit"]
  Disp --> Local["ClientUnitCreateLocal:<br/>monotonic ID + flags bits 21-22"]
  Local --> Part{"flags bit 21?"}
  Part -->|"1 (client-local)"| HLoc["g_ClientLocalUnitHash<br/>(isolated cosmetic missiles)"]
  Part -->|"0 (server-synced)"| HSrv["g_ClientServerUnitHash<br/>(S2C players, monsters, items)"]
```

### Bit-21 hash partition and total RNG isolation

Client-only cosmetic missiles never collide with server unit IDs because the client splits unit storage into **two**
identical `6 × 128`-bucket hash tables keyed by `flags` bit 21 (`0x200000`), emulated and observed in play
([effects § B](../specs/client/effects.md#b-client-local-unit-id-allocation-bit-21-hash-partition-and-missile-creation)):

- Every local cosmetic unit increments a dedicated client sequence counter (wrapping `0xFFFFFFFF → 0`, observed in play
  across `1,300` allocations) and sets bits 21 and 22 (`0x600000`), routing it exclusively into the local hash table
  (`1,366` local inserts vs `587` server inserts observed in play) and removing it exclusively through the local remover
  (`868` local missile removals observed in play).
- **Zero server seed coupling:** read from the code, a binary-wide call-graph trace across all `264` table entries and
  `11` dispatchers visits `2,233` functions and reaches `0` functions in the server simulation range; every live
  dispatched unit in play carried a null server game pointer (`pGame = 0`). Client draws step only client unit/room
  seeds or ephemeral stack seeds — for example, client pierce prediction (`0..4` pierces, read from the code) rolls on a
  throwaway stack seed initialized from the caster's base pierce index (forced `0` for remote players)
  ([effects § A1](../specs/client/effects.md#a-client-dispatch-architecture-and-rng-seed-isolation),
  [§ B4](../specs/client/effects.md#b-client-local-unit-id-allocation-bit-21-hash-partition-and-missile-creation)).

### Notable client-effect quirks

Several dispatcher and handler oddities matter for exact visual parity ([effects § C](../specs/client/effects.md#c-skill-and-missile-dispatchers-cltskillstart-cltskilldo-cltmissiledo-cltmissilehit),
[§ D](../specs/client/effects.md#d-emulated-and-live-verified-representative-handlers-st7-mhit1-14-19),
[§ Reimplementation notes](../specs/client/effects.md#reimplementation-notes)):

- **`Baal Corpse Explode` is miswired (read from the code):** stock skill `285` sets `cltstfunc = 82`, which exceeds
  the 70-entry start table and is silently skipped, while slot `82` of the **do** table holds an unreferenced function
  hardcoding skill `285`'s record offset.
- **Unchecked `CltMissileDo` vs safe `CltMissileHit` (emulated and observed in play):** `CltMissileDo` jumps directly
  through its function pointer with no `NULL` check (slots `69..90` are `NULL`), whereas `CltMissileHit` checks for
  `NULL` and cleanly skips both `desertfireball` (`pCltHitFunc = 11`, a `NULL` slot) and `royalstrikechainlightning`
  (commented `*16`, compiled as `-584`).
- **Strict `ItemCltEffect > 1` override and missing `prgstack` bound:** item-proc casts override `cltdofunc` only when
  `ItemCltEffect > 1` (emulated), and read from the code, the Assassin progressive-charge `prgstack` loop omits the
  `< 130` table bound on earlier charges.
- **Hardcoded and cross-wired missile columns:** Fire Ball and Exploding Arrow (`CltMissHit01Explode`) check
  `CltHitSubMissile1 >= 0` only as a gate and always spawn hardcoded missile `0x109` (`fireexplosion2`, observed in play
  on `2` Fire Ball hits); read from the code, `Missiles.CHitCalc1` has zero client readers (`immolationarrow` reads
  server `SHitCalc1` instead), `fistoftheheavensdelay` gates on server `HitSubMissile1`, and `catapultchargedball`
  spawns server `HitSubMissile1` directly.
- **Blizzard, Freezing Arrow and `diabfire`:** Blizzard's hit handler picks an inclusive random range
  `[CltHitSubMissile1, CltHitSubMissile2]` on the client missile seed (`61` live hits and `17` emulated cases),
  Freezing Arrow and Glacial Spike step the client missile seed twice to pick one of three rotated shard patterns (`4`
  live hits and `13` emulated cases), and read from the code, the 64-spoke nova helper toggles the no-light flag
  `0x4000` on every alternate spoke of `diabfire` to halve dynamic light sources.

## Isometric world rendering: projection, camera and the eight draw passes

Every frame, the world renderer turns active rooms of DT1 tiles ([Levels](levels.md)) and positioned units into an
ordered stream of blits sent across the graphics driver table ([renderer § A](../specs/client/renderer.md#a-backend-selection-and-abstract-blit-submission-boundary),
[§ B](../specs/client/renderer.md#b-coordinate-projection-viewport-camera-screen-pick-and-3d-perspective),
[§ C](../specs/client/renderer.md#c-visible-room-frustum-macro-tile-binning-and-8-pass-painters-order)).

### Backend selection, projection and camera

- **Graphics backends:** observed in play under `-w`, the game selects windowed **GDI** (mode `1`) with perspective
  disabled (`63` of `63` logged frames). Read from the code, `-3dfx` selects **Glide** (mode `4`), default fullscreen
  forces **Direct3D** (mode `6`), **OpenGL** (mode `5`) has a null driver table, and **DirectDraw** (mode `3`) is
  unreachable from startup ([renderer § A1](../specs/client/renderer.md#a-backend-selection-and-abstract-blit-submission-boundary)).
- **Orthographic and 3D perspective projection:** each world subtile projects to a `32 × 16`-pixel diamond
  (`160 × 80` pixels per `5 × 5` macro-tile), emulated across all seven orthographic helpers and observed in play on
  player positions, room corners and `420` screen clicks. Converting isometric pixels back to macro-tiles uses
  truncating division by `160` and subtracts `1` whenever the dividend is negative — an off-by-one at exact negative
  multiples (`−160 → −2`, emulated and observed in play). On Glide and Direct3D, perspective mode is active whenever
  both the user toggle is on and `Levels.NoPer` is `0` (read from the code), warping coordinates with a 30°-pitch
  fixed-point projection and an `8,192`-entry reciprocal-depth table (emulated across `25` Direct3D cases and `48`
  screen picks) ([renderer §§ B1–B3](../specs/client/renderer.md#b-coordinate-projection-viewport-camera-screen-pick-and-3d-perspective)).
- **Viewport, panel shift, camera and screen shake:** at `800 × 600` (observed in play; `640 × 480` is read from the
  code), the world viewport is `800 × 560` (`H − 40` above the HUD bar). Opening the right or left side panel shifts
  the viewport horizontally by `−200` or `+200` pixels (`±W / 4`); opening both panels skips world drawing altogether
  (`6` skipped frames observed in play). The camera centers directly on the player every frame with no smoothing lag,
  though the global camera Y used by mouse picking sits `4` pixels above the view context's camera Y (`63` of `63`
  frames). Read from the code, trapezoidal screen shake draws two random offsets on the local player's client seed
  ([renderer § B4](../specs/client/renderer.md#b-coordinate-projection-viewport-camera-screen-pick-and-3d-perspective)).

### Macro-tile binning, eight draw passes and the single-pass sort bug

```mermaid
flowchart TD
  Build["Build N x N DrawGrid<br/>(tiles at tx, ty-1; units at tx, ty)"] --> P0["Pass 0: Arcane stars / Arreat clouds"]
  P0 --> P1["Pass 1: Lower walls (16..19)"]
  P1 --> P2["Pass 2: Floors (layers 1-2, lava, DrawEdges)"]
  P2 --> P3["Pass 3: Ground rain splashes & mud ripples"]
  P3 --> P4["Pass 4: Flat units, DT1 & unit shadows, layer-0 walls"]
  P4 --> P5["Pass 5: Diagonal scan — upper walls (1..14) before standing units"]
  P5 --> P6["Pass 6: Roofs (15, shifted up by roof_height)"]
  P6 --> P7["Pass 7: Falling rain/snow, lightning & fade rect"]
```

Before drawing, the client builds an `N × N` macro-tile `DrawGrid` (`34 × 34` at `800 × 600`, observed in play;
`31 × 31` at `640 × 480`, read from the code), culls rooms against the viewport (read from the code), and executes
eight painter's passes in exact order (`63` frames and `10` full blit traces observed in play)
([renderer §§ C1–C4](../specs/client/renderer.md#c-visible-room-frustum-macro-tile-binning-and-8-pass-painters-order)):

- **Tile vs unit binning:** wall, roof and lower-wall tiles bin at `(tx, ty − 1)` (`3,736` of `3,736` live tiles) to
  compensate for their south-west tile origin, whereas standing units bin at `(tx, ty)` (`1,630` of `1,630` live
  units). In Pass 5's diagonal scan, every cell draws its upper walls strictly before its standing units (`10` of `10`
  live blit traces), so walls sit behind units standing inside that macro-tile.
- **Single-pass bubble-sort bug:** each room's unit list is sorted by ascending isometric Y before binning, keeping
  equal-Y ties in place (`<`), but the loop never resets its cursor back to the head of the list — so every frame runs
  **at most one adjacent-swap pass** (emulated across `25` cases and observed in play across `301` room sorts, with
  `44` rooms showing the single-pass divergence and `61` confirming tie stability). Read from the code, large
  multi-tile bosses (`SizeX = 3`) are binned and sorted solely by their single center anchor with no footprint
  splitting, cell-list insertion skips comparing against the tail node, and nodes past a `3,000`-node pool cap are
  dropped.
- **Floors, animated lava and snow footsteps:** read from the code, `Levels.DrawEdges` draws 3-tile border strips only
  at `800 × 600` with no side panel open, and animated lava (`act4/lava/floor.dt1`, DT1 bit 8) steps `0.3125` frames
  per tick (`10` frames in `32` ticks) while bypassing the light grid for full brightness. DT1 bit 10 (`animated = 4`
  in snow and cliff tiles) is not an animation flag at all: emulated (`33` cases) and observed in play (`147` calls,
  including Act V Frozen Tundra), it selects **snow footstep material `5`**.

## Roofs and occluding walls: Pop fade and cutaway

Indoor roofs and occluding walls fade out through two separate triggers
([renderer §§ D1–D3](../specs/client/renderer.md#d-wall-cutaway-and-indoor-roof-pop-fade)):

- **Indoor roofs (Pop fade):** entering or leaving a preset Pop rectangle — not `Levels.IsInside` — schedules the
  building's orientation-15 roofs and matching walls to fade between fully opaque (`0xFF`) and invisible (`0x00`),
  observed in play across `30` transitions in Lut Gholein and Harrogath.
- **Occluding walls (cutaway):** the cutaway predicate always runs in region-ID mode (its mode flag is statically `1`
  with zero writers in the binary, leaving a legacy 20-subtile orientation switch as dead code). A wall cuts away to
  half alpha (`0x80`) whenever its logic region differs from the player's region and the player's macro-tile satisfies
  strict `playerX < regionX` or `playerY < regionY` (`24` emulated cases and `929` live checks).
- **2D instant snap vs 3D `500 ms` fade:** observed in play under 2D GDI (`111` roof snaps and `164` wall snaps),
  both roofs and walls snap instantaneously to their target alpha and toggle the tile's `0x400` faded bit, with Pass 4
  snapping walls before Pass 5 (`161` Pass-4 snaps vs `3` Pass-5 snaps). Read from the code, 3D backends (Glide and
  Direct3D) interpolate alpha linearly over `500 ms`, while 2D backends bucket alpha into `.pl2` 25%, 50% and 75%
  tables (skipping anything below `0x40`).

## Subtile lighting, ambient tint and weather

Every client tick, the renderer rebuilds a `48 × 48` subtile light grid centered on the local player
(`[plrX − 24 .. plrX + 23] × [plrY − 24 .. plrY + 23]`, `146` rebuilds observed in play)
([renderer §§ E1–E4](../specs/client/renderer.md#e-subtile-light-grid-ambient-tint-hierarchy-and-shading-paths),
[§ F](../specs/client/renderer.md#f-client-weather-particles-rain-mud-lightning-and-snow)):

- **Ambient light hierarchy:** read from the code, quest overrides (Den of Evil clearing brighten, Chaos Sanctuary
  seals and Tainted Sun eclipse) win first when non-black. Otherwise, observed in play across `7` levels, any level
  with non-zero `Levels` RGB uses its fixed `Levels.Intensity` and RGB (`171` checks in Catacombs Level 2 and Act IV
  Town), while outdoor levels with `(0, 0, 0)` fall back to the act daylight clock (`1,032` checks across Acts I, II
  and V).
- **Light sources and weighted RGB accumulation:** player `item_lightradius` clamps `13 + stat` to `1..18` subtiles
  (`49` live checks, including `+1` from `Lidless Wall`; read from the code, setting a radius `<= 0` is silently
  ignored, and champion monsters roll `3` client RNG draws for random RGB light). Each circular light uses an octagonal
  distance approximation and intensity-weighted RGB mixing via an integer `65,536 / I_new` reciprocal table (emulated
  and observed in play across `14` full `48 × 48` grids = `32,256` cells, `1,650` accumulations and `575` samples) —
  which rounds white blended with white down from `255` to `254`. Under low lighting quality (`quality = 0`), remote
  players cap at radius `16`, monsters force radius `8`, and missiles emit no light (emulated).
- **LOS shadows and 2D vs 3D shading (read from the code):** at high quality, dynamic and cached static lights cast
  expanding-ring line-of-sight shadows across collision blockers. On 2D backends, floors and walls use the `.pl2`
  32-level darkness table (ignoring RGB, flattening when `-lq` is set or corner spread `< 10`), and **2D roofs fill
  uniform act-clock ambient instead of sampling the light grid**. On 3D backends, vertices pack RGB × intensity through
  a `256 × 256` lookup table.
- **Weather and the Level `121` blizzard (read from the code):** weather particles check only `Levels.Rain` and
  `Levels.Mud`, **never `Levels.IsInside`**. Acts I and III run a four-phase rain and lightning cycle (plus Act III
  `Mud` ground ripples), while Act V switches directly on level ID — explicitly grouping **Temple Entrance (`121`,
  `IsInside = 1, Rain = 1`)** with Arreat Summit (`120`) for permanent 256-flake blizzard snow. Falling weather
  particles are skipped entirely when `-lq` is active.

## What is not known yet

Every open question below is carried from the owning specifications' *Open questions* sections
([compositing](../specs/client/compositing.md#open-questions), [overlays](../specs/client/overlays.md#open-questions),
[effects](../specs/client/effects.md#open-questions), [renderer](../specs/client/renderer.md#open-questions)):

- **Hardware 3D driver and blend internals:** Win32/GDI, DirectDraw, Direct3D and Glide surface/texture/blend wrappers
  stay out of scope; only software `.pl2` blend modes `0..7` and the world renderer up to its driver vtable boundary
  are specified.
- **Character-select `.d2s` preview colour `+1` offset:** where the character-select preview deserializer subtracts `1`
  from the `+1`-encoded colour byte belongs to the upcoming UI specification.
- **Unexercised live branches:** `1ofN > 1` state overlays, `Overlay.LocalBlood = 1` under `Data\Local\Color.txt == '1'`,
  the remaining state-lifecycle slots in the `31`-entry active and `30`-entry end tables beyond Bone Armor, Cyclone
  Armor and Maul/Feral Rage, live execution of the `243` unexercised client skill/missile catalogue bodies,
  and live fullscreen Direct3D/Glide (`500 ms` fade ramps, live perspective, `6×6` RGB vertex lighting), `640 × 480`,
  screen shake, animated lava, `DrawEdges`/`FloorFilter`/`LOSDraw`, quest ambient overrides, LOS shadowcasting and
  weather particle loops are read from the code (or emulated where noted).

## Where to read more

- [Client overview](../specs/client/README.md) — band map and data flow across fonts, compositing, overlays, effects and world rendering
- [COF compositing and palettes](../specs/client/compositing.md) — dual COF caches, direction rounding, 16-layer walk, `.pl2` blends and item/monster colour shifts
- [Client overlays](../specs/client/overlays.md) — `OverlayNode` lifecycle modes, `PreDraw`, lights and 50-tick state rotation
- [Client skill and missile effects](../specs/client/effects.md) — all five `Clt*` dispatch tables, bit-21 local unit hash and RNG isolation
- [Isometric world renderer and lighting](../specs/client/renderer.md) — projection, 8-pass `WorldDraw`, roof/wall fade, `48×48` light grid and weather
- [Levels](levels.md) — room generation, DT1 tiles and preset Pop maps
- [The server frame](server-frame.md) — the server-side act light clock that feeds outdoor ambient lighting
