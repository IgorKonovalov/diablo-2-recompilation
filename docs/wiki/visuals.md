---
based_on:
  - docs/specs/client/README.md 2026-12-20
  - docs/specs/client/compositing.md 2026-12-20
  - docs/specs/client/overlays.md 2026-12-20
  - docs/specs/client/effects.md 2026-12-20
---

# Client visuals: layered sprites, colour shifts, overlays and client effects

When Diablo II draws a player, monster, object or spell on screen, the server only sends compact updates — unit
positions, modes, equipment, states and cast triggers — while the client assembles every visible sprite layer, colour
tint, spell overlay and cosmetic projectile on its own. This page explains how the client resolves composite animation
descriptors (`.cof`), maps facing to sprite directions, blends and recolours pixels through `.pl2` and `.dat` palette
tables, attaches and cycles `Overlay.txt` animations, and runs the client-side skill and missile effect functions without
ever colliding with server unit IDs or touching server [randomness](randomness.md).

Everything here restates four reviewed specifications: the [client overview](../specs/client/README.md#purpose),
[COF layer compositing and palette shifts](../specs/client/compositing.md#purpose),
[client overlays](../specs/client/overlays.md#purpose), and
[client skill and missile effects](../specs/client/effects.md#purpose). Operating-system graphics wrappers (Win32,
DirectDraw, Direct3D, Glide), video codecs and wall-clock frame pacing stay out of scope; what the server does when a
skill or missile hits lives on [Skills and missiles](skills.md) and [Stats and states](stats-and-states.md).

## How sure each statement is

This page marks its evidence using four phrases, matching the tags of
[client/compositing](../specs/client/compositing.md#entry-points),
[client/overlays](../specs/client/overlays.md#entry-points) and
[client/effects](../specs/client/effects.md#entry-points) (see [how we know](how-we-know.md) for the general method):

| Phrase on this page | What stands behind it | Where it stops |
|---|---|---|
| **Observed in play** | Read-only debugger logging across five fresh single-player Normal sessions (`23,179` of `23,179` logged events matched by independent models with `0` mismatches and `11` of `11` single-branch negative controls): `15` act COF bundle loads across Acts I, III, IV and V, `1,338` COF loads, `1,200` direction remaps, `290` low-direction snaps, `1,200` layer-order lookups, `1,444` composite unit draws, `50` `.pl2` loads across `7` palettes, `218` item colour-shift lookups, `211` monster creations (including `3` random bosses hitting the `>= 30` clamp), `108` overlay creations, `6,542` overlay ticks, `4` mode-8 state rotations, `4,696` overlay draws, `1,300` local unit allocations, `1,953` unit hash inserts, `868` local missile removals, `838` client missile ticks and `87` client missile hits. | Covers only the acts, gear, states, monsters, overlays and `21` skill/missile handlers those sessions reached. Unreached branches stay read from the code. |
| **Emulated** | The game's own machine instructions run in a p-code emulator on declared inputs and checked bit for bit with `0` mismatches and `0` untraced memory accesses: `1,417` compositing and palette cases (`448` valid direction remaps + `4` fatal asserts, `50` snaps + `2` asserts, `25` COF order pointers, `739` item shift/pack/decode calls, `82` monster shift lookups + `2` asserts, `65` boss tint rolls covering all `30` residues) and `104` client-effect cases (local ID wrap, bit-21 hash partition, skill/missile dispatchers, missile flicker, Cloak of Shadows start gate, Blizzard and Freezing Arrow hits). | Covers the function's input-to-output map up to each run's declared callee boundary, not caller wiring beyond it. |
| **Read from the code** | Read directly from the binary without live capture or emulation: Act II's bundle slot, special layers `S7`/`S8`, COF header boxes and `b1..b4` flags, equipment and `compcode` token selection, `.pl2` draw modes `0..7` and the RLE pixel blitter, state hue shifts, frozen-player and blank unique/set item shift rules, SuperUnique `Utrans >= 30` clamping, `greenblood.dat` and the `Overlay.LocalBlood` dead-result bug, overlay modes `0`, `1`, `5` and `7`, `1ofN > 1` state rolls, the `OverlayHeight = 0` `+75` pixel fallback, the `0`-D2Game call-graph proof, and the `243` unexercised skill/missile catalogue bodies. | No live session or emulation has cross-checked these paths yet. |
| **Unknown or out of scope** | Listed under [What is not known yet](#what-is-not-known-yet) ([compositing](../specs/client/compositing.md#open-questions), [overlays](../specs/client/overlays.md#open-questions), [effects](../specs/client/effects.md#open-questions)). | Outside engine-boundary scope or unexercised live. |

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
  Disp --> Local["ClientUnitCreateLocal:<br/>monotonic ID + flags |= 0x600000"]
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

## What is not known yet

Every open question below is carried from the owning specifications' *Open questions* sections
([compositing](../specs/client/compositing.md#open-questions), [overlays](../specs/client/overlays.md#open-questions),
[effects](../specs/client/effects.md#open-questions)):

- **Hardware 3D blend parity:** Direct3D and Glide hardware blend wrappers stay out of scope; only software
  DirectDraw/GDI `.pl2` blend modes `0..7` are specified.
- **Character-select `.d2s` preview colour `+1` offset:** where the character-select preview deserializer subtracts `1`
  from the `+1`-encoded colour byte belongs to the upcoming UI specification.
- **Unexercised live branches:** `1ofN > 1` state overlays, `Overlay.LocalBlood = 1` under `Data\Local\Color.txt == '1'`,
  the remaining state-lifecycle slots in the `31`-entry active and `30`-entry end tables beyond Bone Armor, Cyclone
  Armor and Maul/Feral Rage, and live harness execution of the `243` unexercised client skill/missile catalogue bodies
  are read from the code only.
