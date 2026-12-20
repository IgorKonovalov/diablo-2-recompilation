---
based_on:
  - docs/specs/client/audio.md 2026-12-20
---

# Client audio: sound engine, spatial mixer, music and NPC speech

When Diablo II plays a sound effect, a monster growl, an act soundtrack or a town NPC's voice line, the client resolves
every `.wav` path from its text tables and [MPQ](../glossary.md) archives, picks group variants on a client-local
[seed](../glossary.md) that never touches server [randomness](randomness.md), mixes up to 16 simultaneous channels
with priority eviction, attenuates and pans 2D sounds across the screen, switches zone ambience and music with hysteresis
and block resume offsets, and pairs scrolling dialogue text with speech audio.

Everything on this page restates the reviewed [client audio specification](../specs/client/audio.md#purpose).
Operating-system audio driver backends (DirectSound COM mixing, waveOut, hardware 3D/EAX APIs), RIFF WAVE waveform
codecs, and Bink/Smacker video decoders stay out of scope.

## How sure each statement is

This page marks its evidence using four phrases, matching [client/audio](../specs/client/audio.md#entry-points) (see
[how we know](how-we-know.md) for the general method):

| Phrase on this page | What stands behind it | Where it stops |
|---|---|---|
| **Observed in play** | Observed at read-only runtime breakpoints across two live `--sound` single-player Normal sessions (Act I town/wilderness and Act IV town → Act V combat; `11,111` of `11,111` checks matched with `0` mismatches across `18` families and `16` of `16` negative controls): bit-for-bit live RAM parity of all `4,699` `Sounds.txt` and `50` `SoundEnviron.txt` rows, 16-channel 2D mixer init, `362` path builds, `849` group picks, `2,126` queued sound plays (including `15` local-player `Priority + 80` wraps), `655` channel allocations (`559` free, `36` evictions, `60` refusals), `2,400` spatial volume updates across `21` menu-duck and `16` solo-duck steps, `2,394` 2D rolloff/pan evaluations (`248` distinct pan values, `141` distinct attenuation values), `1,200` DirectSound centibel conversions, `595` channel starts, `11` ambient/music transitions with two exact `75`-tick hysteresis switches, `54` music `Block 1..3` resume updates, `10` ambient-event RNG checks, `26` `MonSounds` combat/neutral cues, `400` footsteps across materials `1..3`, `20` numpad voice round-trips, `3` NPC greeting/ambient picks and `2` `.tbl` speech lookups. | Covers 2D software audio mode and the levels, monsters, materials `1..3` and voice events those two sessions reached. Unreached branches stay read from the code. |
| **Emulated** | The game's own machine instructions run in a p-code emulator on declared inputs (`180` of `180` cases across `9` families with `0` mismatches, `0` untraced reads/writes and `16` of `16` negative controls): group variant picking (including all `7` overlapping runs), town NPC greeting/ambient/goodbye picking, `.wav` path building (including the `len = 80` fatal assertion), 2D rolloff/pan up to the CRT `log`/`pow` boundary, position clamping, spatial volume (including 3D/2D bias), priority comparison, channel allocation/eviction, and `.tbl`-to-speech lookup (including the disabled-speech gate). | Covers each function's input-to-output map up to its declared boundary, not caller wiring beyond it. |
| **Read from the code** | Read directly from the binary without live capture or emulation: DirectSound device capability fallback, sample cache eviction and async prefetching, `Compound` merging, `Defer Inst` / `Stop Inst` / `Duration` / `Tracking` occlusion slewing, 3D and EAX hardware modes, `Block 1` loop-start for cached PCM, 2-tick same-ID dedup, `d2Xtalk` vs `d2speech` overlap selection on `ama_act4_free_izual.wav`, `MonSounds` SuperUnique/`UMonSound` precedence and `MonSkillSoundById` bypass, `CvtMo`/`CvtTgt` rules, `Skill1..4`, `SQ` cancellation, `Init`/`Taunt`/`Flee`, `hitClass` impact SFX, `FootstepLayer` and materials `4..6`, skill/missile/item/state hooks (including the `ItemGetUseSound` `dropsound > 0` guard), `250`-tick day↔night crossfades, rain loop volume slewing, quest/boss stingers, area-entry hero voice lines, Classic/Expansion title playlists (`introedit.wav`), CJK voice captions, dead `a1npc.txt`..`a5npc.txt`, and act-transition `.bik` filename dispatch. | No live session or emulation has cross-checked these paths yet. |
| **Unknown or out of scope** | Listed under [What is not known yet](#what-is-not-known-yet) ([client/audio open questions](../specs/client/audio.md#open-questions)). | Outside engine-boundary scope or unexercised live. |

## Archives, tables and `.wav` paths

```mermaid
flowchart LR
  MPQ["MPQ archives<br/>patch_d2 &gt; d2Xtalk / d2Xmusic / d2exp &gt; d2music / d2speech / d2sfx / d2data"] --> Load["Text-only table load<br/>Sounds.txt (4,699 rows)<br/>SoundEnviron.txt (50 rows)"]
  Load --> Path["Hardcoded index prefix<br/>0..2,933 global/sfx<br/>2,934..4,656 local/sfx<br/>4,657..4,698 global/music"]
  Path --> Play["Cached PCM or<br/>streamed .wav playback"]
```

Unlike most excel tables, the client's sound metadata is **never read from `sounds.bin`**
([client/audio § A](../specs/client/audio.md#a-audio-mpq-precedence-text-only-table-load-and-wav-path-resolution)):

- **Text-only runtime load (observed in play):** when sound is enabled (not `-ns`), the client parses `Sounds.txt`
  (`4,699` rows, `23` playback columns; `Sound` and `Index` unread) and `SoundEnviron.txt` (`50` rows; `Handle` and
  `Index` unread) directly as text into heap memory. Live RAM dumps matched both parsed tables bit for bit. The 2-byte
  `sounds.bin` file is only compiled under `-txt` and is never loaded at runtime.
- **Hardcoded directory prefixes (emulated and observed in play):** the engine never searches multiple directories for a
  `.wav` filename. Instead it chooses the prefix strictly from the `Sounds.txt` row index: rows `2,934..4,656` use
  `DATA\LOCAL\SFX\` (player voices and NPC speech), rows `4,657..4,698` use `DATA\GLOBAL\MUSIC\` (act and zone music),
  and rows `0..2,933` use `DATA\GLOBAL\SFX\`. If the combined prefix and filename length reaches `80` characters, the
  game triggers a fatal assertion (emulated at lengths `79` vs `80`). Across `Sounds.txt`, `4,508` rows resolve to
  shipped `.wav` files, `157` hold placeholder `none.wav`, and `34` name missing files.
- **MPQ overlap precedence (read from the code):** all audio opens share Storm's single priority-sorted archive list
  (`patch_d2` at `5,000` > expansion archives `d2Xtalk`/`d2Xmusic`/`d2exp` at `3,000` > classic archives
  `d2music`/`d2speech`/`d2sfx`/`d2data` at `1,000`). On the two overlapping `.wav` files in the archives, `d2Xtalk`
  overrides `d2speech` for `ama_act4_free_izual.wav` in expansion mode (`79,584` B vs `106,752` B), and `patch_d2`
  overrides `d2exp` and `d2sfx` for `gem.wav` (byte-identical to `d2sfx`).

## Group variants, local-player priority wrap and the 16-channel mixer

Every random draw in the audio engine — group variants, NPC greetings, monster attack/neutral voice rolls and ambient
event timers — steps the local player's client-side seed and never touches any server seed (observed in play)
([client/audio § B](../specs/client/audio.md#b-client-seed-rng-group-variant-picking-and-active-sound-lifecycle),
[§ C](../specs/client/audio.md#c-16-channel-mixer-priority-eviction-2d-spatial-math-and-directsound-boundary)):

- **Repeat-avoiding group picks (emulated and observed in play):** for a sound row with `Group Size > 1`, the engine
  remembers up to `histLen = min(Group Size - 1, 2)` recently played variants on the group leader row. When `Group Size`
  is `2` or `3`, a `1 / (Group Size + 1)` roll shrinks `histLen` by `1` so repeats happen occasionally. It then draws
  variants uniformly until one differs from the remembered history.
- **Seven overlapping `Group Size` runs bleed across groups (emulated and observed in play):** during table loading, the
  post-pass assigns each row's group leader before checking whether that row starts a new group, and never shortens the
  earlier leader's `Group Size`. As a result, all `7` overlapping runs in `Sounds.txt` can play variants from the next
  group — for example, `ironwolf_death_1` (`Group Size = 4`) can play `izual_attack_1`, and `frogdemon_hit_1` can play
  `frogdemon_death_1`.
- **Local-player `Priority + 80` wrap (observed in play):** when a sound is queued on the local player, the engine adds
  `80` to its 1-byte priority **mod 256 without clamping**. Across `Sounds.txt`, `1,790` rows have `Priority = 255`
  (including player numpad phrases and NPC dialogue played on the local player). Adding `80` wraps `255` down to **`79`**
  (`15` live wraps observed across `12` voice/speech IDs — e.g. Sorceress numpad `"Help"` row `3,249` and Warriv's Act I
  intro row `4,336`), making those voice lines lose channel contention against priority `80`, `100` or `200` sounds.
- **16-channel pool and eviction (emulated and observed in play):** the mixer allocates `16` channel slots: `4` stereo
  slots (`0..3`, for music and stereo ambient loops) and `12` mono/2D slots (`4..15`; 3D and EAX slot flags are read
  from the code). When no matching slot is free, the allocator picks the worst occupied slot by priority (lowest),
  distance (furthest), start tick (oldest) and node address — but then decides whether the incoming sound can evict that
  victim by comparing **priority and node address only**, ignoring distance and age (`655` live allocations: `559` free,
  `36` evictions, `60` refusals).
- **Lifecycle controls (read from the code):** a `200`-slot request pool handles `Compound` merging of nearby identical
  sounds, `Defer Inst` / `Stop Inst` duplicate policies, `Duration` caps, `Tracking` position/occlusion slewing
  (`±0.05`/tick), linear `Fade In` / `Fade Out` ramps, 2-tick same-ID deduplication, and `25`-tick sample-cache
  prefetching and LRU eviction.

## 2D spatial attenuation, stereo pan and ducking

Before submitting a 2D channel to the audio buffer, the mixer computes volume, distance rolloff and stereo pan in a
fixed integer-and-float pipeline (emulated and observed in play across `2,400` spatial updates, `2,394` 2D pan/rolloff
calls and `1,200` centibel conversions)
([client/audio § C](../specs/client/audio.md#c-16-channel-mixer-priority-eviction-2d-spatial-math-and-directsound-boundary)):

1. **Sliders and duckers:** the sound's volume (`0..255`) is multiplied by the Music slider (if flagged), the SFX
   slider, the menu ducker (`0..100`, stepping `±5`/tick when ESC or a menu is open, exempting hardcoded sound ID ranges
   `1..15` UI, `52..71` ambience and `4,657..4,698` music), and the `Solo` speech ducker (`70..100`, stepping `±2`/tick
   whenever any `Solo` sound is active, attenuating every non-solo sound down to `70%`). The 3D/2D bias slider applies
   in 3D/EAX modes (emulated; unexercised live).
2. **Linear `Falloff` curve:** five `Falloff` curves (`0..4`) define `(minDist, maxDist)` pairs: `(60, 400)`,
   `(60, 700)`, `(200, 1000)`, `(400, 1500)` and `(2000, 2000)` pixels. Beyond `minDist`, volume falls linearly toward
   `0` at `maxDist` and is scaled by `Sounds.txt` `Volume / 255`.
3. **2D `6 dB`/doubling rolloff and stereo pan:** coordinates are scaled by `1 / 320` (as a 32-bit float promoted to
   double) and distance `d` is capped at `100.0`. For strict `d < 2.0`, rolloff is `0 dB`; at `d >= 2.0` (including
   exact `d = 2.0`, caught by emulation), attenuation drops `6 dB` per doubling of distance. Stereo pan maps
   `sx * 127 / 1.25 + 128` clamped to `0..255`, reaching full left/right at `dx = ±400` pixels.
4. **DirectSound centibels:** volume (`0..255`, scaled by master volume and software occlusion) and pan (`0..255`,
   centered at `128`) convert via `-2000 * log10` into DirectSound centibels (`-10,000..0` for volume,
   `-10,000..+10,000` for pan). For example, in live Act V combat, scaled delta `(-0.65, -0.5, 2.0)` gave `d = 2.1616`,
   attenuation `235/255`, pan `61` (`-636` cB left), and volume `110` at master `227` converted to `-839` cB.

## Monster cues, footsteps and gameplay triggers

- **`MonSounds` combat and ambient cues:** in 1.14d, `MonSounds.txt` (`141` rows) has no `Fidget`, `InitDelay`,
  `HitPrb`, `DeaPrb` or `Fs1..4` columns. Live combat verified monster `Attack1/2`, `Weapon1/2` (with animation-speed
  adjusted delay and `WeaVol`), `HitSound`/`DeathSound` and `Neutral` cues (`26` of `26` checks)
  ([client/audio § D](../specs/client/audio.md#d-monsounds-animationcombat-cues-and-gameplay-hooks)). Read from the
  code: `UnitGetMonSounds` checks [SuperUnique](../glossary.md) `MonSound` → [Champion](../glossary.md)/[Unique](../glossary.md)
  `UMonSound` → base `MonSound`, **except** `MonSkillSoundById`, which bypasses SuperUnique and `UMonSound` and reads
  base `MonSound` directly; mode-convert rules (`CvtMo`/`CvtTgt`) fire only when `CvtSk < 0`; and `hitClass` decodes
  separate physical and elemental impact sounds.
- **Footsteps (observed in play for materials `1..3` and walk/run):** floor material starts from `SoundEnviron.Material 1`
  and is overridden by the DT1 tile's material flags (`1` dirt, `2` wood, `3` stone, `4` water, `5` snow, `6` mud). The
  sound slot adds `4 * (material - 1)` for materials `2..6` and `+24` when running (`400` of `400` live checks across
  materials `1..3`; materials `4..6` and `FootstepLayer` cadence are read from the code).
- **Skills, missiles, items, states and UI (read from the code):** skills play `stsound` (or `ItemCastSound`),
  `stsoundclass`, `dosound` and `tgtsound`; missiles play `TravelSound` on creation and stop it on `HitSound`; states
  play `onsound`/`offsound`; ground item drops play `item_flippy` plus delayed `dropsound` at volume `180`. One quirk
  read from the code: **`ItemGetUseSound` checks `dropsound > 0` before reading `usesound`** at every tier (base,
  Unique, Set), so an item with `dropsound <= 0` plays no use sound even if `usesound` is set.

## Zone ambience, music hysteresis and NPC speech

```mermaid
stateDiagram-v2
  [*] --> Enter: "Enter new level"
  Enter --> Wait: "Start 75-tick timer"
  Wait --> Song: "75 ticks elapsed (or muted / no song)"
  Song --> Song: "Every 125 ticks: advance Block 1..3 resume point"
  Song --> Stinger: "Quest / boss stinger"
  Stinger --> Song: "Resume at saved Block offset"
  Song --> Enter: "Level changes"
```

- **`SoundEnviron` ambience and random events (observed in play):** the client maps the player's level to its
  `SoundEnviron` row, selects day or night ambience and events from the act clock, re-pins footstep materials on level
  changes, and schedules random ambient one-shots at `x = ±[450..750]`, `y ∈ [-100..+100]` using `4` client-seed RNG
  draws (`2` draws on event change; `10` of `10` live checks)
  ([client/audio § E](../specs/client/audio.md#e-soundenviron-ambience-musictick-hysteresis-and-menu-playlists)).
  Same-zone `250`-tick day↔night crossfades, rain loop volume slewing (`±6`/tick) and EAX reverb submission are read
  from the code.
- **Music `75`-tick hysteresis and `Block 1..3` resume (observed in play):** entering a new level does not switch music
  immediately; the engine waits **`75` ticks (`3.0` seconds)** before changing songs (unless volume is muted or no song
  is playing), verified live on Rogue Encampment → Blood Moor (`4,673 → 4,679` at tick `7,279` after entering at
  `7,204`) and Act IV Town → Frigid Highlands (`4,676 → 4,682`, both exact `75`-tick deltas). Every `125` ticks while a
  song plays, the engine records the next `Block 1..3` sample frame so returning to that zone resumes at a clean musical
  section (`54` of `54` live checks). Read from the code: `11` quest/boss milestones interrupt music with a stinger,
  area-entry hero voice lines fire after `62` ticks, and title/chat music plays from two static `8`-track playlists
  (where the Expansion playlist explains the otherwise unreferenced `introedit.wav` in `d2xmusic.mpq`).
- **Numpad voice phrases and NPC speech (emulated and observed in play):** pressing numpad `0..7` sends C2S `0x3F`
  (`0x19..0x20`), which the server validates and broadcasts back via S2C `0x2C` to play the class's `Group Size = 2`
  voice phrase (`20` of `20` live checks)
  ([client/audio § F](../specs/client/audio.md#f-network-voice-0x3f--0x2c-npc-speech-and-bik-cinematic-boundary)). Town
  NPC greetings, ambient chatter and goodbyes come from a static `29`-row table covering `35` NPCs, selecting
  time-of-day variants with up to `20` retries to avoid repeating the last line (`27` emulated cases across modes
  `0..2`; `3` live checks on modes `0`/`1`). Scrolling gossip and quest dialogue looks up the `.tbl` string index in a
  static **`864`-entry pairing table** (`7` emulated cases; `2` live checks for Warriv and Akara) and queues the speech
  on the local player with a `5`-tick delay. The shipped `a1npc.txt`..`a5npc.txt` files have zero references in the
  binary (read from the code). Act-transition `.bik` cinematic filenames are dispatched from an `8`-entry static table
  to the out-of-scope Bink player (read from the code).

## What is not known yet

Every open question below is carried from [client/audio open questions](../specs/client/audio.md#open-questions):

- **OS audio drivers and media codecs:** DirectSound COM mixing, waveOut, hardware 3D/EAX APIs, RIFF WAVE PCM/ADPCM
  decoding, and Bink/Smacker video decoding (`d2video.mpq`, `d2xvideo.mpq`) stay out of scope.
- **Unexercised live branches:** the caller that sets the sample-cache byte budget (observed as `0` in live RAM), async
  cache eviction, 3D/EAX modes and live 3D/2D bias, `Compound` / `Defer Inst` / `Stop Inst` / `Duration` / `Tracking`
  occlusion slewing, cached PCM `Block 1` loop-start, 2-tick dedup, live `ama_act4_free_izual.wav` overlap resolution,
  unexercised `MonSounds` branches (SuperUnique vs `UMonSound`, `CvtMo`, `Skill1..4`, `SQ`, `Init`, `Taunt`, `Flee`,
  `hitClass`, `FootstepLayer`, footstep materials `4..6`, object sound table), `250`-tick day↔night crossfades, rain
  loop slewing, quest/boss stingers, area-entry voice lines, menu playlists, live NPC goodbye mode `2`, quest-log speech
  replay, CJK captions, player refusal/quest voice ranges, skill/missile/item/state sound hooks, and `.bik` cinematic
  dispatch remain read from the code (or emulated where noted).

## Where to read more

- [Client audio specification](../specs/client/audio.md) — full pseudocode, struct layouts, constants, worked examples and anchors
- [Client overview](../specs/client/README.md) — band map across fonts, compositing, overlays, effects, world rendering and audio
- [In-game messages](messages.md) — C2S `0x3F` and S2C `0x2C` packet formats
- [Client visuals](visuals.md) — DT1 floor tile material flags shared with footsteps
- [Randomness](randomness.md) — the 64-bit LCG stepped on the client-local player seed
