# 0081 — Audio dispatch, `Sounds` / `MonSounds` / `SoundEnviron` tables, act music and NPC speech

> **Status:** done (closed 2026-12-20; Phase 4 Tier A review accept, 0 fixes)
> **Created:** 2026-12-20
> **Owner skill(s):** human (Phase 0, covered by ADR-0041), archivist (Phase 1), reverser (Phases 2 and 3), spec-writer (Phase 4)
> **Related ADRs:** [0001-target-toolchain-evidence-sources](../../adrs/0001-target-toolchain-evidence-sources.md), [0003-runtime-experiments](../../adrs/0003-runtime-experiments.md), [0015-emulated-reproduction](../../adrs/0015-emulated-reproduction.md), [0031-constants-of-the-code-image](../../adrs/0031-constants-of-the-code-image.md), [0041-scope-audio-speech-and-fonts](../../adrs/0041-scope-audio-speech-and-fonts.md)

## TL;DR

How does `Game.exe` load and index its `4 699` sound entries (given `sounds.bin` is only 2 bytes per row while `data:g_SoundsTable@0x007BC9A0` lives in the binary), resolve `.wav` paths across `d2data`/`d2exp`/`patch_d2` and the five audio MPQs (`d2sfx`, `d2speech`, `d2music`, `d2xmusic`, `d2xtalk`), pick group variants on the client sound seed, compute 2D volume attenuation, stereo pan, priority eviction and cooldowns, drive `MonSounds` animation cues and `SoundEnviron` ambient/act music, and pair NPC speech audio with scrolling `.tbl` dialogue? Under [ADR-0041](../../adrs/0041-scope-audio-speech-and-fonts.md), this plan audits the five audio MPQs against `Sounds.txt`, reconciles `g_SoundsTable` with `Sounds.txt` under [ADR-0031](../../adrs/0031-constants-of-the-code-image.md), reads and emulates the client audio/music/speech engine up to the DirectSound buffer boundary, verifies live triggers in a `--sound` harness run, and writes `docs/specs/client/audio.md` (row `client/audio`) plus `docs/wiki/audio.md`.

## Context

- **What already exists:**
  - Five extracted audio MPQs in `workspace/mpq/` ([`mpq.md`](../../formats/mpq.md)): `d2sfx` (`2 328` entries), `d2speech` (`1 565`), `d2music` (`41`), `d2xmusic` (`10`) and `d2xtalk` (`476`), plus `579` `.wav` files in `workspace/merged/data/global/sfx/`.
  - Table docs: [`Sounds.md`](../../tables/Sounds.md) (`4 699` rows, `sounds.bin` `2 B`/row), [`MonSounds.md`](../../tables/MonSounds.md) (`141` rows, `148 B`/row) and [`SoundEnviron.md`](../../tables/SoundEnviron.md) (`50` rows, text-only, no `.bin`).
  - Findings & symbols: [`archaeology/0003-sound-draws.md`](../../findings/archaeology/0003-sound-draws.md) (`run:2026-11-04-sound-pair` `[C]`: `--sound` opens `data:g_SoundDevice@0x00881768` / `data:g_SoundMixer@0x007C8C78` and steps a client-only seed while leaving the server game-seed and unit-seed streams bit-identical to `-ns`; names `fn:sub_00481950_SoundTablesLoad@0x00481950`, `fn:sub_00482260_ClientSoundInit@0x00482260`, `fn:sub_00482680_SoundGroupPick@0x00482680`, `fn:sub_00482C20_ClientSoundTick@0x00482C20`, `fn:sub_004B9A00_SoundPlay@0x004B9A00`, `fn:sub_004BA020_SoundListTick@0x004BA020`, `fn:sub_004E0590_SoundVariantPick@0x004E0590`, `fn:sub_004E42E0_SoundEnvTick@0x004E42E0`, `fn:sub_00514530_SoundStart@0x00514530`), plus [`net/messages`](../../specs/net/messages.md) (`0x2C` `fn:sub_0045E110_CltPkt2CPlaySound@0x0045E110`, `0x3F` `fn:sub_0054C070_Pkt3FSoundPhrase@0x0054C070`).
- **Engine boundary ([ADR-0041](../../adrs/0041-scope-audio-speech-and-fonts.md)):** stops at abstract buffer submission (resolved `.wav` archive path, volume, pan, pitch/frequency, loop flag, channel slot), excluding DirectSound/waveOut mixing and RIFF WAVE PCM/ADPCM codec internals.
- **Research-map row & wiki owner:** adds row `client/audio` under the Client band in [`docs/specs/README.md`](../../specs/README.md); wiki owner is `docs/wiki/audio.md`.
- **Resources & budget:** `0` slots in Phases 1–2 (`≤1` headless Ghidra `-Xmx3G` in Phase 2); `1` harness slot (`slot 1` with `--sound`) in Phase 3.

## Phases

### Phase 1 — Audio MPQ precedence survey and `Sounds` / `MonSounds` / `SoundEnviron` cross-check
- **Owner skill:** archivist (no Ghidra, no slot)
- **What:** write `tools/audio_survey.py` (registered in `tools/gate.py` `SURVEYS`) to verify every `.wav` reference in `Sounds.txt` and `SoundEnviron.txt` against the union of `workspace/merged/` and the five audio MPQs (`d2sfx`, `d2speech`, `d2music`, `d2xmusic`, `d2xtalk`), document any missing/overridden `.wav` paths in [`mpq.md`](../../formats/mpq.md) and [`docs/formats/README.md`](../../formats/README.md), and compare `data:g_SoundsTable@0x007BC9A0` in `Game.exe` cell for cell against `Sounds.txt` under [ADR-0031](../../adrs/0031-constants-of-the-code-image.md) (updating [`Sounds.md`](../../tables/Sounds.md), [`MonSounds.md`](../../tables/MonSounds.md) and [`SoundEnviron.md`](../../tables/SoundEnviron.md)).
- **Outputs:** `docs/formats/mpq.md`, `docs/formats/README.md`, `docs/tables/{Sounds,MonSounds,SoundEnviron}.md`, `tools/audio_survey.py`, `tools/gate.py`, `tools/gate/baselines/audio.txt`.
- **Done when:**
  - `tools/audio_survey.py` accounts for all `4 699` `Sounds.txt` rows against `g_SoundsTable` / `sounds.bin` (recording exact matches and any image-vs-`.txt` discrepancies `[C]` under ADR-0031) and resolves every `.wav` path across all ten opened MPQs;
  - `docs/formats/README.md` updates `.wav` from `out of scope` to `described` (RIFF WAVE container played by client audio spec `client/audio`);
  - `python3 -I tools/gate.py --full=audio` is green.

### Phase 2 — Static reading and emulation: sound loader, attenuation/pan, `MonSounds`, `SoundEnviron` music and NPC speech
- **Owner skill:** reverser (static + p-code emulation under [ADR-0015](../../adrs/0015-emulated-reproduction.md); one `workspace/ghidra-<tag>` `-Xmx3G`, no slot)
- **What:** trace and anchor:
  1. **Sound archive opening & metadata load:** priority order of `d2sfx`, `d2speech`, `d2music`, `d2xmusic`, `d2xtalk` alongside the core MPQs, `fn:sub_00481950_SoundTablesLoad@0x00481950` (`g_SoundsTable`, `sounds.bin` `-txt` override if any, `SoundEnviron.txt` text parser, `MonSounds.bin` link).
  2. **Playback & spatial math:** `fn:sub_00482680_SoundGroupPick@0x00482680` / `fn:sub_004E0590_SoundVariantPick@0x004E0590` group size and client-seed RNG draw, `Defer Inst` / `Compound` / `Priority` channel cap and eviction, 2D Euclidean or Chebyshev distance attenuation (`Falloff`), stereo pan from screen/world delta, and `Vary` volume/pitch jitter.
  3. **Triggers & state machines:** `MonSounds` (`Att1`/`Att2`/`Weapon1`/`Weapon2`/`Hit`/`Death`/`Fidget`/`Neutral` frame-delayed timers and `Fs1..4` animation event sounds), skill/missile/item/UI sound hooks, S2C `0x2C` and C2S `0x3F` (`!`-phrase / numpad speech), `fn:sub_004E42E0_SoundEnvTick@0x004E42E0` (`Levels.SoundEnv` → `SoundEnviron.txt` song, day/night ambient loops, random event timer, indoor/outdoor transitions), NPC greeting/gossip/quest speech audio paired with `.tbl` key lookup, and act-transition `.bik` trigger filenames (boundary note only).
- **Outputs:** `docs/findings/client/0011-sound-engine-and-spatial.md`, `docs/findings/client/0012-monsounds-music-and-speech.md`, `docs/findings/client/experiments.md`, `re/symbols.csv`.
- **Done when:**
  - group variant picking, 2D attenuation, stereo pan and channel-priority eviction are corroborated `[C]` under p-code emulation against `tools/audio_model.py`;
  - `MonSounds` timers, `SoundEnviron` music/ambient state transitions and NPC speech pairing are instruction-anchored in `re/symbols.csv`;
  - `python3 -I tools/gate.py` is green.

### Phase 3 — `--sound` harness verification
- **Owner skill:** reverser (harness, slot 1 with `d2run.py --sound`)
- **What:** run a scripted `--sound` session on slot 1 (town NPC greeting, outdoor walk across `SoundEnviron` boundary, monster melee/death `MonSounds` cues, and numpad phrase `0x3F`) logging `SoundPlay` / `SoundStart` arguments (sound ID, chosen variant, `.wav` path, computed volume, pan, channel action) and `SoundEnvTick` transitions, checking against `tools/audio_model.py`.
- **Outputs:** raises in `docs/findings/client/0011` and `0012`, `docs/findings/client/experiments.md` (`run:...`), `tools/audio_model.py`.
- **Done when:** `tools/audio_model.py` reproduces logged variant picks, volume/pan values and environment/NPC triggers with `0` mismatches (`[C]`), and slot 1 is stopped and saves restored.

### Phase 4 — Spec (`client/audio`), table reader cross-links, quirks and wiki page
- **Owner skill:** spec-writer (no Ghidra, no slot)
- **What:** write `docs/specs/client/audio.md`, update `docs/specs/client/README.md`, `docs/specs/quirks/README.md`, `docs/specs/README.md` and `README.md`, and write `docs/wiki/audio.md` (linked in `docs/wiki/README.md`).
- **Outputs:** `docs/specs/client/audio.md`, `docs/specs/client/README.md`, `docs/specs/quirks/README.md`, `docs/specs/README.md`, `docs/wiki/audio.md`, `docs/wiki/README.md`, `README.md`.
- **Done when:**
  - a reimplementer can resolve every sound ID, group variant, spatial volume/pan, `MonSounds` cue, `SoundEnviron` music/ambient loop and NPC speech line from `client/audio.md` + `Sounds.md` + `MonSounds.md` + `SoundEnviron.md` alone;
  - `tools/quirks.py check` and `tools/gate.py` are green (`0` errors, `W4` `0` warnings), and a **Tier A review** accepts the spec and wiki page.

## Open questions

- Whether `g_SoundsTable` in 1.14d `Game.exe` holds compiled per-row properties for all `4 699` rows while `sounds.bin` holds only the 2-byte `Index` column, or whether `-txt` mode reads additional columns from `Sounds.txt` (settled in Phases 1–2).
- Whether `a1npc.txt`..`a5npc.txt` (`local/docs/eng/`, noted unread in [`data/0006`](../../findings/data/0006-loaded-tables-and-bundles.md)) are completely superseded by `.tbl` keys matching `Sounds.txt` speech row names (verified in Phase 2).

## Implementation log

_(lanes append dated entries as phases land: what was found, the confidence reached, surprises)_

### 2026-12-20 — Phase 1: audio MPQs and Sounds/MonSounds/SoundEnviron survey (lane/a81p1, archivist)

- **Produced:** `tools/audio_survey.py`, `tools/test_audio_survey.py`, `tools/gate.py` (`audio` survey registered), `tools/gate/baselines/audio.txt`, and updated `docs/formats/mpq.md`, `docs/formats/README.md`, `docs/tables/Sounds.md`, `docs/tables/MonSounds.md`, `docs/tables/SoundEnviron.md`.
- **Findings (`[C]`):**
  - **`data:g_SoundsTable@0x007BC9A0` is BSS, not a static image table:** PE section headers of `Game.exe` show `.data` spans `VA 0x00705000..0x00994CA4` (`VirtualSize = 0x28FCA4`) with `SizeOfRawData = 0x048000` (raw end `0x0074D000`). Both `0x007BC9A0` (`+0x6F9A0` past raw end) and `0x007BC9A8` (`+0x6F9A8` past raw end) have `0` initialized bytes on disk, so ADR-0031 static-constant extraction does not apply; `sounds.bin` holds `4 699 × 2 B` (`0..4698` exact). Phase 2 should inspect `fn:sub_00481950_SoundTablesLoad@0x00481950` for its runtime allocation and text parse of `Sounds.txt`.
  - **Audio MPQs + `merged/data/global/sfx/`:** `4 991` `.wav` entries (`merged/sfx` 579, `d2sfx` 2 328, `d2speech` 1 565, `d2music` 33 `.wav` + 8 `.bik`, `d2xmusic` 10, `d2xtalk` 476) resolve to `4 989` unique `.wav` paths with `2` overlap pairs: `data/global/sfx/item/gem.wav` (`merged` vs `d2sfx`, byte-identical) and `data/local/sfx/act4/amazon/ama_act4_free_izual.wav` (`d2speech` 106 752 B vs `d2xtalk` 79 584 B, content differs — Phase 2 to confirm MPQ open priority).
  - **`Sounds.txt` (`4 699` rows):** `4 508` resolve cleanly (`2 777` `data/global/sfx/`, `1 689` `data/local/sfx/`, `42` `data/global/music/`, `0` multi-prefix), `157` are `none.wav`, `34` name missing `.wav` paths; `590` unique `.wav` files in the archives are unreferenced. `698` rows have `Group Size > 0` (range `1..8`, `0` OOB, **7 overlapping runs** — Phase 2 to verify how `SoundGroupPick` handles them). 1.14d `Sounds.txt` has 25 columns (no `Channel` or `Vary` column).
  - **`SoundEnviron.txt` (`50` rows):** all 5 sound-ID columns (`Song` 49 nz, `Day Ambience` 49 nz, `Night Ambience` 49 nz, `Day Event` 44 nz, `Night Event` 44 nz) are `100%` valid `Sounds.txt` indices resolving to existing `.wav` files (`0` OOB, `0` `none.wav`, `0` missing).
  - **`MonSounds.txt` (`141` rows, `monsounds.bin` `141 × 148 B`):** `785` non-blank sound cells (`443` distinct) resolve `100%` to `Sounds.txt` (`0` unknown names): `778` existing `.wav`, `5` `none.wav`, `2` missing `.wav` (`regurgitator.Neutral`, `diabloclone.Taunt`).
- **Verification:** `python3 -I tools/test_audio_survey.py` passes, `python3 -I tools/gate.py` and `python3 -I tools/gate.py --full=audio` are green (`0` errors).

### 2026-12-20 — Phase 2: audio engine, spatial math, `MonSounds`, `SoundEnviron`, NPC speech and ADR-0015 emulation (lane/r81p2, reverser)

- **Produced:** `docs/findings/client/0013-sound-engine-and-spatial.md`, `docs/findings/client/0014-monsounds-music-and-speech.md` (numbered `0013`/`0014` because `docs/findings/client/0001..0012` are allocated to Plans 0077–0080; Phase 3 will raise `0013` and `0014`), `tools/audio_model.py`, `docs/findings/client/experiments.md` (`run:2026-12-20-audio-emu`), and `103` new `I` symbols in `re/symbols.csv`.
- **Emulation (`run:2026-12-20-audio-emu`, ADR-0015/0021):** `180/180` cases matched bit-for-bit across `9` families (`group_pick` 72, `variant_pick` 27, `build_path` 15, `pan_vol_2d` 15, `set_pos` 6, `spatial_vol` 20, `prio_cmp` 10, `chan_alloc` 8, `speech_tbl` 7) with `0` mismatches, `0` untraced reads/writes, `16/16` single-rule negative controls passing, and `14/14` artefacts verified in `workspace/logs/r81p2/manifest.sha256`. Observed ADR-0021 boundaries: DirectSound buffer setters (`0x005157B0`/`0x00515890`/`0x00515950`) and CRT x87 `log2` CALLOTHER (`__CIlog@0x00687AC0` / `__CIpow@0x00687C10`; post-`__CIpow` 2D pan/rolloff tail stays `[I]` until Phase 3 `--sound` harness).
- **Key discoveries and quirks:**
  - **Audio MPQ overlap settled:** `d2Xtalk` (`3000`) beats `d2speech` (`1000`) for `ama_act4_free_izual.wav` in expansion mode (`79 584 B` copy wins); `patch_d2` (`5000`) beats `d2exp`/`d2sfx` for `gem.wav`.
  - **Text-only table load:** `fn:sub_00481950_SoundTablesLoad@0x00481950` parses `Sounds.txt` (`4 699 × 0x8E` B) and `SoundEnviron.txt` (`50 × 0x58` B) into heap pointers at `data:g_SoundsTable@0x007BC9A0` / `data:g_SoundEnvTable@0x007BC9A8`; `sounds.bin` is never read.
  - **7 overlapping `Group Size` runs bleed across groups (`[C]`):** `SoundTablesLoad` leaves `groupSize` intact on an inner group leader inside a prior group's span, so `SoundGroupPick` draws variants from adjacent groups.
  - **Local-player `Priority + 80` unsigned byte wrap (`[I]`):** `SoundPlay@0x004B9A00` adds `0x50` mod `256` with no clamp on `g_ClientPlayer` sounds, wrapping all `1 790` `Priority = 255` rows down to `79`.
  - **2D distance boundary (`[C]`):** `Sound3DTo2DPanVol@0x00516830` skips 6 dB/doubling rolloff only for strict `d < 2.0` (`d = 2.0` takes the `log2` branch), caps `d` at `100.0`, and pan hits full L/R at `dx = ±400` px (`[I]`).
  - **1.14d `MonSounds` & `ItemGetUseSound` quirks (`[I]`):** `MonSounds.txt` has no `Fidget`, `InitDelay`, `HitPrb`, `DeaPrb`, or `Fs1..4` columns; `MonSkillSoundById@0x004F4F40` bypasses SuperUnique/`UMonSound`; `ItemGetUseSound@0x004C17F0` guards `usesound` reads on `dropsound > 0`.
  - **NPC speech & dead `a1npc..a5npc.txt` (`[C]`/`[I]`):** `a1npc.txt`..`a5npc.txt` have `0` references in `Game.exe`; all `864` `.tbl`-to-speech pairings live in `data:g_SpeechTblPairs@0x0072B0E0..0x0072CBE0` (`SpeechSoundFromTblKey@0x004E0650` `[C]`), and all `35` town NPCs map into `29` rows at `data:g_NpcSpeechTable@0x0072AE28..0x0072B0E0` (`SoundVariantPick@0x004E0590` `[C]`).
  - **Unreferenced `d2xmusic` file explained:** `introedit.wav` is track `0` of the Expansion menu/chat playlist `data:g_MenuMusicTableExp@0x0072F8B8`.

### 2026-12-20 — Phase 3: `--sound` live client harness corroboration on slot 1 (lane/r81p3, reverser)

- **Produced:** `tools/gdb/client-audio.gdb`, `tools/gdb/client-audio.py` (`REV = 4`, strictly read-only, zero memory/register writes), `tools/audio_sessions.py` (built on `tools/harness_runner.py`, slot 1 `--sound` routed to silent PipeWire null sink `d2_null`), `tools/d2s_recipes/audio-sor.json`, `tools/audio_model.py` (`check-live` subcommand + `16` single-rule live negative controls), `tools/test_audio_model.py` (`7/7 OK`), `docs/findings/client/experiments.md` (`run:2026-12-20-audio-live`), raises in `docs/findings/client/0013-sound-engine-and-spatial.md` and `docs/findings/client/0014-monsounds-music-and-speech.md`, and `49` symbol promotions `I → C` (`29` functions + `20` data globals) in `re/symbols.csv`.
- **Live verification (`run:2026-12-20-audio-live`, `2` kept `--sound` sessions on slot 1: `act1-bm` + `act45-combat`):**
  - `CHECK audio_live logs=2 total=11111 ok=11111 mismatches=0 logerrs=0 controls=16/16` (`6/6 OK` in `workspace/logs/r81p3/manifest.sha256`).
  - **Post-`__CIlog`/`__CIpow` 2D rolloff & stereo pan tail raised `[I] → [C]`:** `Sound3DTo2DPanVol@0x00516830` matched `2 394/2 394` live calls across `248` distinct pan values `[0..255]` and `141` distinct attenuation values `[100..255]` (`d >= 2.0`: `2 374`, `d < 2.0`: `20`; `panvol_3db` fails `2 180`, `panvol_div15` fails `2 007`). `SoundBufSetVolume` / `SoundBufSetPan` / `SoundLinearToDb` matched `1 200/1 200` (`db_1000_coeff` fails `680`).
  - **Local-player `Priority + 80` u8 wrap confirmed live (`[C]`):** `15` live speech/voice calls on `g_ClientPlayer` wrapped `Priority = 255 → 79` (`play_no_wrap80` fails `15`), within `2 126/2 126` `AUPLAY` checks.
  - **Full live RAM table parity (`[C]`):** `g_SoundsTable` (`4 699 × 0x8E` B, SHA-256 `227bc15187d65e85…`, including all `7` overlapping `Group Size` runs) and `g_SoundEnvTable` (`50 × 0x58` B, SHA-256 `2b3743c8a948ed36…`) matched `load_sounds_txt` / `load_soundenviron_txt` bit-for-bit, and `SoundMixerInit` matched `[1,1,1,1,0,...,0]` (`2/2`).
  - **Channel pool, ducking, `MonSounds`, `SoundEnviron`, `MusicTick` & speech (`[C]`):** `SoundChannelAlloc` `655/655` (`559` free, `36` evict, `60` refused; `alloc_evict_dist` fails `48`); `SoundChannelUpdateSpatial` `2 400/2 400` across `menu_duck` `[0..100]`, `solo_duck` `[70..100]`, `music_vol = 80`; `SoundEnvTick` ambient/pin transitions + `10/10` client-seed event RNG (`2` init + `8` fire); `MusicTick` `4` songs with two exact `75`-tick hysteresis transitions and `54/54` `Block 1..3` resume updates; `MonSounds` `26/26` (`Attack`/`Weapon`/`Hit`/`Death`/`Neutral`) + `400/400` footsteps (materials `1..3`, walk/run `+24`); C2S `0x3F` → S2C `0x2C` → `PlrVoiceEvent` `20/20`, `SoundVariantPick` `3/3` (modes `0`/`1`), `SpeechSoundFromTblKey` `2/2`.
- **Cleanup & verification:** slot 1 stopped (`slots.py stop 1`), saves restored (`saves.py --slot 1 restore r81p3`, `slots.py status` idle / `aside: none`), `d2_null` PipeWire null sink unloaded, `tools/test_audio_model.py` (`7/7`), `tools/audio_model.py check` (`180/180` + `16/16`), and `python3 -I tools/gate.py` green. Ready for Phase 4 (`spec-writer`).

### 2026-12-20 — Phase 4: `client/audio` spec, quirks (`Q625..Q640`) and wiki page (lane/s81p4, spec-writer)

- **Produced:**
  - `docs/specs/client/audio.md` (`status: reviewed`, `tags: {C: 58, I: 39, L: 2}`, `12` reimplementation notes, `3` Mermaid diagrams, `3` live worked examples from `run:2026-12-20-audio-live`, covering audio MPQ precedence, text-only `Sounds.txt`/`SoundEnviron.txt` loading, `SoundBuildPath`, `SoundGroupPick` & `7` overlapping runs, local-player `Priority + 80` wrap, 16-channel mixer/eviction, `Falloff`/2D rolloff/pan/ducking/centibel boundary, `MonSounds` combat & footsteps, `SoundEnviron`/`MusicTick` hysteresis & `Block 1..3`, C2S `0x3F`/S2C `0x2C`, NPC speech `g_NpcSpeechTable`/`g_SpeechTblPairs`, dead `a1npc..a5npc.txt`, and `.bik` boundary).
  - `docs/wiki/audio.md` (`based_on: docs/specs/client/audio.md 2026-12-20`) and `docs/wiki/README.md` (added row 23 and updated coverage paragraph).
  - `docs/specs/client/README.md` (`tags: {C: 10, I: 7, L: 2}`, added `audio.md`, updated Mermaid diagram, bullets and Open questions).
  - `docs/specs/quirks/README.md` (`tags: {C: 484, I: 165, L: 3}`, added `16` entries `Q625..Q640` across `client/audio` notes `n1..n12`, total `640` entries / `66` specs / `610` notes / `578` taken) and refreshed `docs/wiki/quirks.md` class counts (`640` entries, `479` confirmed).
  - `docs/specs/README.md` (marked `client/audio` `reviewed`, updated `client/README.md` and `quirks` tag counts) and `README.md` (`56` reviewed rows, `640` quirks).
- **Verification:** `python3 -I tools/quirks.py check` (`entries=640 specs=66 notes=610 taken=578 errors=0`) and `python3 -I tools/gate.py` (`0` errors, `0` `W1` in `client/audio.md` and `client/README.md`, `0` `W4` warnings). Ready for Architect Tier A review.
