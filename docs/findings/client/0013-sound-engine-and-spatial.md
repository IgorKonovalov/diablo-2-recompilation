# 0013 — Sound engine: MPQ priority, table loader, group pick, channel eviction and 2D spatial math

> **Subsystem:** client/audio
> **Question:** How does 1.14d `Game.exe` resolve `.wav` paths across the ten opened MPQs, allocate and populate `g_SoundsTable` and `SoundEnviron` at runtime, pick group variants on the client player seed, enforce `Defer Inst` / `Stop Inst` / `Compound` / `Priority` / `Block 1..3` / 16-slot channel caps and eviction, compute 2D `Falloff` attenuation and stereo pan, and hand buffers across the ADR-0041 DirectSound boundary?
> **Date:** 2026-12-20   **Plan:** 0081 (Phases 2–3)   **Status:** answered (static + ADR-0015/0021 emulation `run:2026-12-20-audio-emu` + live `--sound` harness corroboration `run:2026-12-20-audio-live`)

## Answer (summary)

- [I] **Audio `.wav` loads share the global Storm priority list, so `d2Xtalk` (`3000`) beats `d2speech` (`1000`) for `ama_act4_free_izual.wav` in expansion installs.** Every cached/async sample load (`fn:sub_00482970_SoundLoadSample@0x00482970` via `0x004068E0` / `fn:FILE_LoadWhole@0x00517079` / async `0x0040A620`) and streamed `.wav` open (`fn:sub_00515D70_SoundBufPlayStream@0x00515D70` via `0x004068E0`) queries Storm's single priority-sorted archive list (`patch_d2` `5000` > `d2Xvideo` / `d2Xtalk` / `d2Xmusic` / `d2exp` `3000` > `d2music` / `d2char` / `d2kfixup` / `d2delta` / `d2speech` / `d2sfx` / `d2data` `1000`, `[C]` startup open order in `run:2026-10-27-sweep-data-load`). In expansion mode (`fn:MPQ_OpenGameArchives@0x004FAEC0` opens `d2Xmusic`, `d2Xtalk`, `d2Xvideo` at `3000`), `data\local\sfx\act4\amazon\ama_act4_free_izual.wav` resolves to `d2Xtalk`'s `79 584 B` copy; only when `d2exp.mpq` is absent or the expansion check callback returns `0` is `d2Xtalk` omitted so `d2speech`'s `106 752 B` copy wins. For `data\global\sfx\item\gem.wav`, `patch_d2` (`5000`) wins over `d2exp` (`3000`) and `d2sfx` (`1000`) (`patch_d2` and `d2sfx` are byte-identical `31 370 B`).
- [C] **`data:g_SoundsTable@0x007BC9A0` (`0x8E` B/row) and `data:g_SoundEnvTable@0x007BC9A8` (`0x58` B/row) are heap-allocated at runtime by parsing `Sounds.txt` and `SoundEnviron.txt` as text; `sounds.bin` is never read.** `fn:sub_00481950_SoundTablesLoad@0x00481950` loads `DATA\GLOBAL\EXCEL\sounds.txt` (`4 699` rows) and `DATA\GLOBAL\EXCEL\soundenviron.txt` (`50` rows) via `fn:FILE_LoadWhole@0x00517079` + `fn:EXCEL_ParseTxt@0x006BD780`, runs a post-pass setting `baseSoundId` (`+0x60`), clamping `Group Size == 0` to `1` (`+0x3D`), counting consecutive non-`-1` `Block 1..3` entries into `numBlocks` (`+0x80`), and allocating `data:g_MusicResumeOffsets@0x007BC99C` across `[4 657, 4 684]`. Verified bit-for-bit against live `Game.exe` RAM across all `4 699` `SoundHdr` rows (SHA-256 `227bc15187d65e85…`), all `50` `SoundEnviron` rows (SHA-256 `2b3743c8a948ed36…`), and all `13` overlapping-group rows (`AUTBL` `2/2`, `run:2026-12-20-audio-live`).
- [C] **`.wav` directory prefix is hardcoded by `Sounds.txt` row index, not probed across archives.** `fn:sub_00482710_SoundBuildPath@0x00482710` (`15/15` emulated cases `run:2026-12-20-audio-emu`, `path_local_off1` fails `1`; `362/362` live calls `run:2026-12-20-audio-live`, `path_no_local` fails `15`, `path_no_music` fails `4`) prefixes rows `2 934..4 656` (`0x0B76..0x1230`) with `DATA\LOCAL\SFX\`, rows `4 657..4 698` (`0x1231..0x125A`) with `DATA\GLOBAL\MUSIC\`, and all other indices with `DATA\GLOBAL\SFX\`, asserting total length `< 80` (`0x50`) before copying `FileName`. (fn:sub_00482710_SoundBuildPath@0x00482710, run:2026-12-20-audio-emu, run:2026-12-20-audio-live)
- [C] **Group variant selection draws on the client player seed with 2-slot repeat avoidance, a `Group Size <= 3` history-shrink roll, and cross-bleed on all 7 overlapping `Sounds.txt` runs.** `fn:sub_00482680_SoundGroupPick@0x00482680` (`72/72` emulated cases including all 7 overlapping runs, `group_no_shrink3` fails `11`, `group_no_hist` fails `20`; `849/849` live calls `run:2026-12-20-audio-live`, `group_no_hist` fails `244`) computes `histLen = min(groupSize - 1, 2)`, decrements `histLen` by `1` when `groupSize <= 3` and `ClientPlayerRange(groupSize + 1) == 0`, then loops `pick = soundId + ClientPlayerRange(groupSize)` until `pick` differs from `lastPlayed[0..histLen-1]` (`+0x64`, `+0x68` on the pre-pick leader row). Because `SoundTablesLoad` leaves `groupSize` untouched when a `Group Size > 0` row sits inside an earlier group's span (verified in live RAM for all `13` overlap rows), all 7 overlapping runs bleed across sound groups (e.g. `ironwolf_death_1` row `1198` `Group Size = 4` can pick `izual_attack_1` row `1201`). (fn:sub_00482680_SoundGroupPick@0x00482680, fn:sub_00481950_SoundTablesLoad@0x00481950, run:2026-12-20-audio-emu, run:2026-12-20-audio-live)
- [C] **16-channel mixer pool (`4` stereo + `12` mono/2D/3D/EAX), priority eviction, and local-player `Priority + 80` unsigned byte wrap.** `fn:sub_004DFAA0_SoundMixerInit@0x004DFAA0` (`AUMIXINIT` `2/2` live `[1,1,1,1,0,...,0]` for `g_SoundMode == 0`; 3D/EAX flags `2`/`6` stay `[I]`) allocates `16` `0x20`-byte slots at `data:g_SoundChannels@0x007C8A78` (slots `0..3` `flags = 1` for `Stereo != 0`; slots `4..15` `flags = 0` for 2D). `fn:sub_004DFB50_SoundChannelAlloc@0x004DFB50` (`8/8` emulated; `655/655` live: `559` free, `36` evict, `60` refused, `alloc_evict_dist` fails `48`) and `fn:sub_004B9DA0_SoundComparePriority@0x004B9DA0` (`10/10` emulated; exercised across live evictions/refusals) scan first for a free non-playing slot with matching `flags`, then pick the worst occupied slot by `(priority asc, distSq desc, startTick asc, nodeAddr asc)`, and evict it only if the incoming node strictly beats the victim on `(priority, nodeAddr)` alone (distance and start time are ignored at the eviction threshold). In `fn:sub_004B9A00_SoundPlay@0x004B9A00` (`0x004B9AED`, `2 126/2 126` live `AUPLAY`), sounds attached to `g_ClientPlayer` execute `add byte [node+0x3C], 0x50` (`+80` mod `256` with **no clamp**), wrapping `Priority = 255` rows down to `79` (`15` live separating wrap cases across `12` speech/voice IDs; `play_no_wrap80` fails `15`). (fn:sub_004DFAA0_SoundMixerInit@0x004DFAA0, fn:sub_004DFB50_SoundChannelAlloc@0x004DFB50, fn:sub_004B9DA0_SoundComparePriority@0x004B9DA0, fn:sub_004B9A00_SoundPlay@0x004B9A00, run:2026-12-20-audio-emu, run:2026-12-20-audio-live)
- [C] **2D distance attenuation (`Falloff` `0..4`), volume ducking, post-`__CIlog`/`__CIpow` 6 dB/doubling rolloff, linear stereo pan, and DirectSound centibel conversion.** `fn:sub_004B98F0_SoundSetPos@0x004B98F0` (`6/6` emulated, `2 126/2 126` live) clamps `(dx, dy)` to `[-2000.0, +2000.0]` and stores `distSq = cx^2 + cy^2`. `fn:sub_004DFC20_SoundChannelUpdateSpatial@0x004DFC20` (`20/20` emulated; `2 400/2 400` live across `music_vol = 80`, all `21` `g_SoundMenuDuck` steps `0..100`, all `16` `g_SoundSoloDuck` steps `70..100`; `spatial_no_falloff` fails `1 459`, `spatial_no_music_vol` fails `312`, `spatial_duck_ui` fails `11`, `spatial_duck_solo` fails `8`) multiplies `node->vol` by `Music Vol` (when flagged), `SFX Vol`, menu ducking (exempting UI `1..15`, ambient `52..71`, music `4657..4698`), `Solo` ducking (exempting `Solo != 0`), and 3D bias (`[C]` emulated, `[I]` live since `g_SoundMode == 0`), linearly attenuates `(maxDist - dist) / (maxDist - minDist)` when `dist > minDist` (`Falloff` `0..4` min/max: `60/400`, `60/700`, `200/1000`, `400/1500`, `2000/2000`), scales by `row->Volume / 255`, and on 2D channels (`flags == 0`) scales `(dx, dy, dz)` by `0.0031250000465661287` into `fn:sub_00516830_Sound3DTo2DPanVol@0x00516830` (`15/15` emulated to `__CIlog`/`__CIpow`; `2 394/2 394` live end-to-end across `248` distinct pan values `[0..255]` and `141` distinct attenuation values `[100..255]`, `d >= 2.0`: `2 374`, `d < 2.0`: `20`; `panvol_3db` fails `2 180`, `panvol_div15` fails `2 007`). `Sound3DTo2DPanVol` caps `d` at `100.0`, applies `6 dB` per doubling for `d >= 2.0` (`atten = clamp((int)(255 / 10^(db/20)), 0, 255)`) and linear stereo pan `pan = clamp((int)(sx * 127.0 / 1.25 + 128.0), 0, 255)` (`dx = ±400` px reaches full L/R), and `fn:sub_005157B0_SoundBufSetVolume@0x005157B0` / `fn:sub_00515890_SoundBufSetPan@0x00515890` / `fn:sub_005165F0_SoundLinearToDb@0x005165F0` (`1 200/1 200` live, `db_1000_coeff` fails `680`) convert to DirectSound centibels (`-10000..0` / `-10000..+10000`; EAX2 hardware occlusion bypass stays `[I]`). (fn:sub_004DFC20_SoundChannelUpdateSpatial@0x004DFC20, fn:sub_00516830_Sound3DTo2DPanVol@0x00516830, fn:sub_005157B0_SoundBufSetVolume@0x005157B0, fn:sub_00515890_SoundBufSetPan@0x00515890, fn:sub_005165F0_SoundLinearToDb@0x005165F0, run:2026-12-20-audio-emu, run:2026-12-20-audio-live)

## Leads used

None. Written from `Game.exe` disassembly/decompilation, `docs/findings/data/0002-mpq-precedence.md`, `docs/findings/archaeology/0003-sound-draws.md`, and `tools/audio_survey.py` (Plan 0081 Phase 1).

## Functions

| Address | Name | Role | Tag |
|---|---|---|---|
| `0x00481720` | `sub_00481720_SoundAsyncFinish` | finalises an async-loaded `.wav`, parses RIFF/WAVE header via `0x004DF630`, sets state `2` | I |
| `0x00481780` | `sub_00481780_SoundGetPlayerLevelId` | returns `RoomGetLevelId(UnitGetRoom(g_ClientPlayer))` or `0` | I |
| `0x004817A0` | `sub_004817A0_SoundGetPlayerSoundEnv` | returns `Levels.SoundEnv` (`+0x21C`) for local player's level | I |
| `0x00481860` | `sub_00481860_SoundGetHdr` | returns `&g_SoundsTable[id]` (`0x8E` stride) or `NULL` | I |
| `0x00481890` | `sub_00481890_SoundGetBaseId` | returns `SoundHdr.baseSoundId` (`+0x60`) | I |
| `0x00481920` | `sub_00481920_SoundEnvGetRow` | returns `&g_SoundEnvTable[envId]` (`0x58` stride) or `NULL` | I |
| `0x00481950` | `sub_00481950_SoundTablesLoad` | parses `sounds.txt` and `soundenviron.txt`, runs group/block post-pass, allocates music resume array (`run:2026-12-20-audio-live`) | C |
| `0x00482260` | `sub_00482260_ClientSoundInit` | opens sound tables, 16-channel mixer, active sound list, music/unit audio state | I |
| `0x004822B0` | `sub_004822B0_SoundGroupPinAdd` | adjusts pin refcount (`+0x8A`) over `[baseSoundId, baseSoundId + groupSize)` | I |
| `0x00482370` | `sub_00482370_SoundGroupPinClear` | zeroes pin refcount (`+0x8A`) over a group | I |
| `0x004823E0` | `sub_004823E0_SoundUnloadSample` | unloads a non-playing cached sample and decrements `g_SoundCacheBytes` | I |
| `0x004824A0` | `sub_004824A0_SoundCacheEvict` | LRU eviction of cached samples (`0x2EE` = 750-tick grace when `respectGrace != 0`) | I |
| `0x004825B0` | `sub_004825B0_SoundGetMinDist` | `Falloff` `0..4` -> min attenuation distance (`60, 60, 200, 400, 2000`; `run:2026-12-20-audio-live`) | C |
| `0x00482610` | `sub_00482610_SoundGetMaxDist` | `Falloff` `0..4` -> max audible distance (`400, 700, 1000, 1500, 2000`; `run:2026-12-20-audio-live`) | C |
| `0x00482680` | `sub_00482680_SoundGroupPick` | picks a variant in `[id, id + groupSize)` avoiding `lastPlayed[0..1]` (`run:2026-12-20-audio-live`) | C |
| `0x00482710` | `sub_00482710_SoundBuildPath` | formats `DATA\{LOCAL,GLOBAL}\{SFX,MUSIC}\<FileName>` (`run:2026-12-20-audio-live`) | C |
| `0x00482970` | `sub_00482970_SoundLoadSample` | sync (`FILE_LoadWhole`) or async (`0x0040A620`) `.wav` loader into cache | I |
| `0x00482B40` | `sub_00482B40_SoundCacheTick` | every `25` ticks polls async loads and prefetches pinned/`Cache=1` rows (indices `1..2933`) | I |
| `0x00482C20` | `sub_00482C20_ClientSoundTick` | per-frame audio driver: env tick -> music tick -> cache tick -> list tick -> finish reap | I |
| `0x004B93F0` | `sub_004B93F0_SoundNodeAlloc` | allocates one `0x59`-byte `SoundNode` from the `200`-slot static pool `0x007C0ED0..0x007C5458` | I |
| `0x004B9690` | `sub_004B9690_SoundFindOldestPlaying` | finds oldest playing `SoundNode` sharing `baseSoundId` (optionally same unit) | I |
| `0x004B9760` | `sub_004B9760_SoundFindCompound` | checks `Compound` (`+0x45`) window for an existing non-stopping `SoundNode` of same `baseSoundId` | I |
| `0x004B97D0` | `sub_004B97D0_SoundComputeDelta` | computes `(dx, 2*dy, 640.0)` screen delta from `g_ClientPlayer` (special river line projection for `0xA27`) | I |
| `0x004B9890` | `sub_004B9890_SoundOcclusionFactor` | returns `0.5` if LOS-blocked (or indoors for thunder `0xCA`), else `0.0` (`0.0` for `Falloff == 4`) | I |
| `0x004B98F0` | `sub_004B98F0_SoundSetPos` | stores `(dx, dy, dz)`, clamps `dx`/`dy` to `[-2000, +2000]`, computes `distSq` (`run:2026-12-20-audio-live`) | C |
| `0x004B9A00` | `sub_004B9A00_SoundPlay` | queues a sound request (`238` call sites), applies local-player `Priority + 80` wrap (`run:2026-12-20-audio-live`) | C |
| `0x004B9DA0` | `sub_004B9DA0_SoundComparePriority` | compares two `SoundNode`s by `(prio, distSq?, startTick?, ptr)` (`run:2026-12-20-audio-live`) | C |
| `0x004B9EF0` | `sub_004B9EF0_SoundFade` | arms linear volume fade (`Fade In` / `Fade Out` / explicit ticks) on a handle | I |
| `0x004BA020` | `sub_004BA020_SoundListTick` | sorts active list, updates `Tracking`/occlusion/fades, enforces `Defer Inst`/`Stop Inst`/`Duration`, starts/stops channels, updates menu & `Solo` duckers | I |
| `0x004DF630` | `sub_004DF630_SoundParseWavHdr` | validates RIFF/WAVE header (`16`-bit, `22 050 Hz`), sets `Stereo` byte from channel count | I |
| `0x004DF7B0` | `sub_004DF7B0_SoundChannelStop` | saves stream position into `node+0x41`, stops DirectSound buffer, detaches node (`state = 2`) | I |
| `0x004DF9D0` | `sub_004DF9D0_SoundFindPlayingChan` | finds oldest playing channel for a concrete `soundId` | I |
| `0x004DFAA0` | `sub_004DFAA0_SoundMixerInit` | creates `16` channel slots (`0..3` stereo `flags=1`, `4..15` mono `flags=0` 2D; `run:2026-12-20-audio-live`) | C |
| `0x004DFB50` | `sub_004DFB50_SoundChannelAlloc` | allocates a free slot or evicts worst occupied slot (`run:2026-12-20-audio-live`) | C |
| `0x004DFC20` | `sub_004DFC20_SoundChannelUpdateSpatial` | computes attenuated volume + 2D pan / 3D pos and submits to buffer (`run:2026-12-20-audio-live`) | C |
| `0x004E01B0` | `sub_004E01B0_SoundChannelStart` | runs `SoundGroupPick`, updates `lastPlayed[0..1]`, loads/streams sample, starts channel (`run:2026-12-20-audio-live`) | C |
| `0x00514530` | `sub_00514530_SoundStart` | initializes DirectSound device (`g_SoundDevice@0x00881768`); skipped under `-ns` | I |
| `0x005155D0` | `sub_005155D0_SoundBufLoadPcm` | copies cached PCM sample bytes into DirectSound buffer (boundary) | I |
| `0x005156A0` | `sub_005156A0_SoundBufPlay` | calls `IDirectSoundBuffer::Play` (boundary) | I |
| `0x005157B0` | `sub_005157B0_SoundBufSetVolume` | scales by `g_MasterVolume`, applies software occlusion, converts to DirectSound centibels (`run:2026-12-20-audio-live`) | C |
| `0x00515890` | `sub_00515890_SoundBufSetPan` | converts `pan ∈ [0..255]` (`128` = center) to DirectSound centibels `[-10000..+10000]` (`run:2026-12-20-audio-live`) | C |
| `0x00515D70` | `sub_00515D70_SoundBufPlayStream` | opens `.wav` via `0x004068E0` and starts Storm streaming playback from `startOffset * 4` (boundary) | I |
| `0x005165F0` | `sub_005165F0_SoundLinearToDb` | maps linear amplitude `[lo, hi]` to `[-10000.0, 0.0]` centibels via `-2000 * log10((hi-lo)/(v-lo))` (`run:2026-12-20-audio-live`) | C |
| `0x00516830` | `sub_00516830_Sound3DTo2DPanVol` | computes 2D 6 dB/doubling rolloff + linear stereo pan from scaled `(x, y, z)` (`run:2026-12-20-audio-live`) | C |

| Address | Name | Role | Tag |
|---|---|---|---|
| `0x007BC9A0` | `g_SoundsTable` | heap pointer to `g_SoundsCount` × `0x8E`-byte `SoundHdr` records (BSS; `run:2026-12-20-audio-live`) | C |
| `0x007BC9A4` | `g_SoundsCount` | number of rows parsed from `Sounds.txt` (`4 699`; `run:2026-12-20-audio-live`) | C |
| `0x007BC9A8` | `g_SoundEnvTable` | heap pointer to `g_SoundEnvCount` × `0x58`-byte `SoundEnviron` records (BSS; `run:2026-12-20-audio-live`) | C |
| `0x007BC9AC` | `g_SoundEnvCount` | number of rows parsed from `SoundEnviron.txt` (`50`; `run:2026-12-20-audio-live`) | C |
| `0x007BC99C` | `g_MusicResumeOffsets` | heap `u32[]` of resume sample offsets indexed by `songId - g_MinSongId` (`run:2026-12-20-audio-live`) | C |
| `0x007BC9BC` | `g_SoundTick` | monotonic audio tick counter incremented once per `ClientSoundTick` | I |
| `0x007BC9CC` | `g_SoundCacheLimit` | sample cache byte budget (observed `0` at `AUTBL` in `run:2026-12-20-audio-live`) | I |
| `0x007BC9D0` | `g_SoundCacheBytes` | current cached `.wav` byte total | I |
| `0x007C5458` | `g_SoundList` | linked list of active/pending `SoundNode*` (allocated from `200`-slot pool `0x007C0ED0`) | I |
| `0x007C545C` | `g_SoundListActive` | `1` when sound list is enabled | I |
| `0x007C8A78` | `g_SoundChannels` | `16 × 0x20`-byte mixer channel slots (`0..3` stereo, `4..15` mono/2D/3D/EAX; `run:2026-12-20-audio-live`) | C |
| `0x007C8C78` | `g_SoundMixer` | `1` while the 16-channel mixer is active (`run:2026-12-20-audio-live`) | C |
| `0x00727564` | `g_SoundMenuDuck` | menu/overlay volume scale `0..100` (steps `±5`/tick; `run:2026-12-20-audio-live`) | C |
| `0x00727568` | `g_SoundSoloDuck` | `Solo` speech ducking scale `70..100` (steps `±2`/tick; `run:2026-12-20-audio-live`) | C |
| `0x0072F9B0` | `g_SoundMasterVol` | global master volume `0..255` (default `255`; `run:2026-12-20-audio-live`) | C |
| `0x00881768` | `g_SoundDevice` | DirectSound device pointer (written by `SoundStart@0x00514530`, `0` under `-ns`) | I |
| `0x008817AC` | `g_SoundMode` | `0` = 2D software, `1` = DirectSound3D, `2` = EAX (`fn:0x00514C90`) | I |
| `0x008817B0` | `g_SoundSfxVol` | user SFX volume slider `0..100` (`fn:0x00514CC0`; `run:2026-12-20-audio-live`) | C |
| `0x008817B4` | `g_SoundMusicVol` | user Music volume slider `0..100` (`fn:0x00514CF0`; `run:2026-12-20-audio-live`) | C |
| `0x008817B8` | `g_Sound3DBias` | 3D/2D balance slider `0..100`, neutral `50` (`0x32`, `fn:0x00514D20`) | I |

## Walkthrough

```mermaid
flowchart TD
  play["SoundPlay (0x004B9A00): Compound merge, SoundNode alloc, local player Priority+80"] --> list["SoundListTick (0x004BA020): sort by priority/dist/tick, Tracking, fades, Defer/Stop Inst"]
  list --> start["SoundChannelStart (0x004E01B0): SoundGroupPick, 2-tick dedup, update lastPlayed[0..1]"]
  start --> load["Cached PCM: SoundLoadSample (0x00482970) or Stream: SoundBufPlayStream (0x00515D70)"]
  load --> alloc["SoundChannelAlloc (0x004DFB50): 4 stereo + 12 mono slots, worst-victim eviction"]
  alloc --> spat["SoundChannelUpdateSpatial (0x004DFC20): vol/ducking, Falloff linear atten, 2D pan/rolloff"]
  spat --> dsb["ADR-0041 Boundary: SetPan (0x00515890), SetVolume (0x005157B0), Play (0x005156A0)"]
```

### 1. Audio MPQ precedence and `.wav` path resolution

- [I] **Global Storm archive list.** All audio file opens go through the same Storm lookup (`fn:STORM_OpenFile@0x00419980` → `fn:STORM_FindFile@0x00417F10`) documented in [data/0002](../data/0002-mpq-precedence.md):
  - Synchronous cached sample loads in `fn:sub_00482970_SoundLoadSample@0x00482970` test existence with `0x004068E0` (`STORM_OpenFile`, archive `0`), size with `0x00406930`, and read with `fn:FILE_LoadWhole@0x00517079`.
  - Asynchronous cached sample loads call `0x0040A620` (Storm async file reader on the same global archive list).
  - Streamed `.wav` files (`Stream == 1`, including music and NPC speech) open via `0x004068E0` inside `fn:sub_00515D70_SoundBufPlayStream@0x00515D70` and hand the handle to Storm streaming (`0x0041B280`).
- [C] **Open order and priority bands** (`fn:MPQ_OpenCoreArchives@0x004FAB90`, `fn:MPQ_OpenGameArchives@0x004FAEC0`, `fn:STORM_LinkArchive@0x0041B6B0`, `run:2026-10-27-sweep-data-load`): `patch_d2` (`5000`) > `d2Xvideo`, `d2Xtalk`, `d2Xmusic`, `d2exp` (`3000`, newer first on tie) > `d2music`, `d2char`, `d2kfixup`, `d2delta`, `d2speech`, `d2sfx`, `d2data` (`1000`, newer first on tie). Loose files on disk win over every archive only under `-direct`.
- [I] **Resolution of the two Phase 1 `.wav` overlap pairs** (`fn:MPQ_OpenGameArchives@0x004FAEC0` lines `0x004FAF1B`–`0x004FAFBD`, `tools/audio_survey.py`):
  1. **`data\local\sfx\act4\amazon\ama_act4_free_izual.wav`** (`d2speech` `106 752 B` vs `d2Xtalk` `79 584 B`): when `sub_00408F20_HasExpansionMpq()` is non-zero and `cfg->expansionCheck()` (`[param_2+0x211]`) is non-zero, `MPQ_OpenGameArchives` opens `d2Xtalk.mpq` at priority `3000`, which strictly outranks `d2speech.mpq` at priority `1000` → **`d2Xtalk`'s `79 584 B` copy wins**. In Classic-only installs without `d2exp.mpq` (or if the callback returns `0`), `d2Xtalk` is not opened (`DAT_007D5618 = 0`) and `d2speech` wins.
  2. **`data\global\sfx\item\gem.wav`** (`patch_d2` `31 370 B` vs `d2exp` vs `d2sfx` `31 370 B`): `patch_d2` (`5000`) wins over both `d2exp` (`3000`) and `d2sfx` (`1000`); its bytes are identical to `d2sfx`'s copy (`tools/audio_survey.py`).
- [C] **Hardcoded index-to-prefix mapping (`fn:sub_00482710_SoundBuildPath@0x00482710`, `15/15` emulated cases, `run:2026-12-20-audio-emu`).** The engine never searches multiple prefixes for a `FileName`. Instead it branches purely on unsigned range checks of `soundId`:
  - `2 934 <= soundId <= 4 656` (`(u32)(soundId - 0x0B76) < 0x06BB`): `DATA\LOCAL\SFX\` + `FileName` (player voices & NPC speech);
  - `4 657 <= soundId <= 4 698` (`(u32)(soundId - 0x1231) < 0x002A`): `DATA\GLOBAL\MUSIC\` + `FileName` (act/level/quest music);
  - all other indices (`0..2 933`): `DATA\GLOBAL\SFX\` + `FileName`.
  - If `strlen(prefix) + strlen(FileName) >= 80` (`0x50`), `SoundBuildPath` triggers a fatal assertion (`0x00408090(0x3AB)` → `0x00681E09(-1)`). Verified on exact boundary `len = 79` (succeeds) vs `len = 80` (hits `observe 0x00408090`).

### 2. Runtime table loader (`fn:sub_00481950_SoundTablesLoad@0x00481950`)

- [C] **Text-only load, heap-allocated into BSS pointers (`run:2026-12-20-audio-live`, `AUTBL` `2/2`).** Called once from `fn:sub_00482260_ClientSoundInit@0x00482260` when `g_SoundDevice != 0` (`0x00513B50`). Both `data:g_SoundsTable@0x007BC9A0` and `data:g_SoundEnvTable@0x007BC9A8` start `NULL` (`AURDY`) and after `fn:sub_00481950_SoundTablesLoad@0x00481950` hold `4 699 × 0x8E` B (`sounds_sha = 227bc15187d65e85…`) and `50 × 0x58` B (`env_sha = 2b3743c8a948ed36…`), matching `Sounds.txt` and `SoundEnviron.txt` bit-for-bit; `sounds.bin` is never read. (`[I]` fatal asserts on non-NULL entry.)
- [C] **`SoundHdr` struct layout (`0x8E` = `142` bytes per row, `4 699` rows, parsed by `fn:sub_00481950_SoundTablesLoad@0x00481950`, verified live in `run:2026-12-20-audio-live`; `[I]` for runtime cache/async fields `+0x6C..+0x7C`, `+0x81..+0x8A`):**

  | Offset | Type | Column / runtime field | Notes |
  |---|---|---|---|
  | `+0x00` | `char[0x3C]` | `Filename` | type `1`, max `0x3B` chars + NUL (note `Sound` and `Index` columns are **not parsed**) |
  | `+0x3C` | `u8` | `Volume` | `0..255`; row with `Volume == 0` is rejected at `SoundPlay` entry (`0x004B9A32`) |
  | `+0x3D` | `u8` | `Group Size` | post-pass overwrites `0` → `1` (rows `1..count-1`; row `0` stays `0`) |
  | `+0x3E` | `u8` | `Loop` | `0`/`1` |
  | `+0x3F` | `u8` | `Fade In` | fade-in duration in sound ticks |
  | `+0x40` | `u8` | `Fade Out` | fade-out duration in sound ticks |
  | `+0x41` | `u8` | `Defer Inst` | `0`/`1`: defer/drop new instance if same `baseSoundId` is playing |
  | `+0x42` | `u8` | `Stop Inst` | `0`/`1`: stop oldest playing instance of same `baseSoundId` |
  | `+0x43` | `s16` | `Duration` | max playback ticks (`0` = unlimited) |
  | `+0x45` | `s16` | `Compound` | `< 0` merge with any active same-group node; `> 0` merge window in ticks; `0` disabled |
  | `+0x47` | `s32` | `Falloff` | `0..4` distance attenuation curve selector |
  | `+0x4B` | `u8` | `Reverb` | `0` → EAX send `0.0`, nonzero → `1.0` (`0x004E02E2`) |
  | `+0x4C` | `u8` | `Cache` | `1` → prefetched & protected on first cache eviction pass |
  | `+0x4D` | `u8` | `Async Only` | `1` → `SoundChannelStart` requests async load (`in_EDX = 0`) instead of blocking sync load |
  | `+0x4E` | `u8` | `Priority` | `0..255` base channel priority |
  | `+0x4F` | `u8` | `Stream` | `1` → streamed from MPQ via `SoundBufPlayStream`; `0` → cached PCM |
  | `+0x50` | `u8` | `Stereo` | `1` → uses stereo slots `0..3` (`flags = 1`); overwritten by RIFF header channel count on PCM parse (`0x004DF696`) |
  | `+0x51` | `u8` | `Tracking` | `1` → `SoundListTick` recomputes position & occlusion from attached unit list every tick |
  | `+0x52` | `u8` | `Solo` | `1` → triggers `g_SoundSoloDuck` (`70..100`) on all `Solo == 0` sounds |
  | `+0x53` | `u8` | `Music Vol` | `1` → multiplies volume by `g_SoundMusicVol / 100` |
  | `+0x54..+0x5F` | `s32[3]` | `Block 1`, `Block 2`, `Block 3` | sample-frame resume points for music (`MusicTick`) or loop-start point (`Block 1 * 2` bytes) for non-streamed sounds with `numBlocks == 1` |
  | `+0x60` | `s32` | `baseSoundId` | runtime: group leader row index (set in post-pass) |
  | `+0x64..+0x6B` | `s32[2]` | `lastPlayed[2]` | runtime: two most recently started variant IDs (updated on pre-pick leader row by `SoundChannelStart`) |
  | `+0x6C` | `void*` | `pWaveData` | runtime: loaded `.wav` file buffer |
  | `+0x70` | `u32` | `waveSize` | runtime: `.wav` byte size |
  | `+0x74` | `void*` | `pPcmData` | runtime: pointer to RIFF `data` chunk payload (`SoundParseWavHdr`) |
  | `+0x78` | `u32` | `pcmSize` | runtime: RIFF `data` chunk byte size |
  | `+0x7C` | `u32` | `lastUseTick` | runtime: `g_SoundTick` of last use (for `750`-tick cache eviction grace) |
  | `+0x80` | `u8` | `numBlocks` | runtime: count (`0..3`) of leading `Block 1..3 != -1` entries |
  | `+0x81` | `u8` | `loadFailed` | runtime: `1` if file missing or invalid WAV (stops retries) |
  | `+0x82` | `void*` | `hAsync` | runtime: pending Storm async handle (`0x0040A620`) |
  | `+0x86` | `s32` | `loadState` | runtime: `0` unloaded, `1` async pending, `2` loaded & parsed |
  | `+0x8A` | `s32` | `pinCount` | runtime: reference count keeping group prefetched (`SoundGroupPinAdd` / `Clear`) |

- [C] **`SoundEnviron` struct layout (`0x58` = `88` bytes per row, `50` rows, parsed by `fn:sub_00481950_SoundTablesLoad@0x00481950`, full `4 400`-byte RAM SHA-256 `2b3743c8a948ed36…` verified in `run:2026-12-20-audio-live`):** `Song` (`+0x00` s32), `Day Ambience` (`+0x04` s32), `Night Ambience` (`+0x08` s32), `Day Event` (`+0x0C` s32), `Night Event` (`+0x10` s32), `Event Delay` (`+0x14` s32), `Indoors` (`+0x18` u8, padded 3 B), `Material 1` (`+0x1C` s32), `Material 2` (`+0x20` s32), and 13 EAX `s32` parameters (`+0x24..+0x54`: `EAX Environ` through `EAX Air Absorb`). `Handle` and `Index` columns are not parsed (rows are indexed directly by row number `0..49`).
- [C] **Post-pass & music resume table (`0x00482120`–`0x0048223A`, verified across all `4 699` rows + `g_MinSongId = 4 657` / `g_MaxSongId = 4 684` / non-null `g_MusicResumeOffsets` in `run:2026-12-20-audio-live`).** For `i = 1 .. g_SoundsCount - 1` (initial `groupStart = 0`, `groupSize = 1`):
  ```c
  // fn:sub_00481950_SoundTablesLoad@0x00481950 (post-pass)
  if (groupStart == 0 || i < groupStart || i >= groupStart + groupSize)
      row[i].baseSoundId = i;
  else
      row[i].baseSoundId = groupStart;

  if (row[i].groupSize == 0)
      row[i].groupSize = 1;
  else {
      groupSize = row[i].groupSize;
      groupStart = i;
  }

  for (nb = 0; nb < 3 && row[i].block[nb] != -1; nb++) {}
  row[i].numBlocks = nb;
  ```
  Afterward, it scans all `50` `SoundEnviron` rows for the minimum and maximum positive `Song` ID (`g_MinSongId@0x007BC9B0`, `g_MaxSongId@0x007BC9B4`) and allocates `g_MusicResumeOffsets@0x007BC99C` with `(maxSongId - minSongId + 1)` zeroed `u32` entries.
- [C] **Effect on the 7 overlapping `Group Size` runs in `Sounds.txt` (`fn:sub_00481950_SoundTablesLoad@0x00481950`, `fn:sub_00482680_SoundGroupPick@0x00482680`, `run:2026-12-20-audio-emu`, `run:2026-12-20-audio-live` `AUTBL` `overlaps`):** Because `baseSoundId` is assigned *before* checking `row[i].groupSize != 0`, and `row[prev].groupSize` is never shortened, every overlapping row `B` inherits `baseSoundId = A` (the earlier group leader) while taking ownership of `B+1..` as `baseSoundId = B`, and calls to `SoundGroupPick(A)` still draw uniformly across `[A, A + groupSize_A)` right into group `B` (verified in live RAM and emulation on all 7 pairs in `Sounds.txt`: `133→134→138`, `986→991`, `1136→1139`, `1198→1201`, `1284→1288`, `2061→2065`):
  - `133 event_kurast_night_1` (`grp=5`) overlaps `134 event_kurast_night_2` (`grp=5`), which overlaps `138 event_lair_1` (`grp=5`);
  - `986 frogdemon_hit_1` (`grp=6`) overlaps `991 frogdemon_death_1` (`grp=5`) — hit sound can play death sound;
  - `1136 guard_death_1` (`grp=4`) overlaps `1139 guardtower_1` (`grp=3`);
  - `1198 ironwolf_death_1` (`grp=4`) overlaps `1201 izual_attack_1` (`grp=4`) — Iron Wolf death can play Izual's attack;
  - `1284 mephisto_attack_1` (`grp=5`) overlaps `1288 mephisto_hit_1` (`grp=4`);
  - `2061 vilemother_death_1` (`grp=5`) overlaps `2065 vilemother_neutral_1` (`grp=5`).

### 3. Group variant picking (`fn:sub_00482680_SoundGroupPick@0x00482680`)

- [C] **Exact RNG draw sequence and repeat avoidance (`72/72` emulated cases, `run:2026-12-20-audio-emu`).** Every RNG call draws from the client player unit seed (`[g_ClientPlayer + 0x20]`) via `fn:sub_004E40A0_ClientPlayerRange@0x004E40A0` (`seed = seed_lo * 0x6AC690C5 + seed_hi`; bitmask `n - 1` if `n` is a power of two, else unsigned `% n`):
  ```c
  // fn:sub_00482680_SoundGroupPick@0x00482680 (ECX = soundId)
  if (g_SoundsTable == NULL) return soundId;
  SoundHdr *hdr = (soundId >= 0 && soundId < g_SoundsCount) ? &g_SoundsTable[soundId] : NULL;
  uint8_t gs = hdr->groupSize;
  if (gs <= 1) return soundId;
  int histLen = min((int)gs - 1, 2);
  if (gs <= 3 && ClientPlayerRange(gs + 1) == 0)   // draw#1 (only when gs in {2, 3})
      histLen--;
  for (;;) {
      int pick = soundId + ClientPlayerRange(gs);  // draw#2+ (rejection loop)
      bool conflict = false;
      for (int i = 0; i < histLen; i++)
          if (pick == hdr->lastPlayed[i]) { conflict = true; break; }
      if (!conflict) return pick;
  }
  ```
- [I] **History update (`fn:sub_004E01B0_SoundChannelStart@0x004E01B0`, `0x004E0213`–`0x004E021C`).** `SoundGroupPick` does not write `lastPlayed`. When `SoundChannelStart` runs (unless `node->flags & 1` suppresses group picking, as used by `SoundVariantPick` callers), it saves `prePickHdr` before calling `SoundGroupPick`, checks 2-tick same-ID dedup (`0x004E01D8`), and then shifts `prePickHdr->lastPlayed[1] = prePickHdr->lastPlayed[0]; prePickHdr->lastPlayed[0] = pickedId;`.

### 4. Queueing, `Compound`, `Defer Inst`, `Stop Inst`, `Duration`, `Tracking`, `Fade` and `Priority`

- [I] **Node pool and `SoundPlay` (`fn:sub_004B9A00_SoundPlay@0x004B9A00`, `fn:sub_004B93F0_SoundNodeAlloc@0x004B93F0`).** Active and pending sound requests live in a static pool of **`200`** `0x59`-byte `SoundNode` structs (`0x007C0ED0..0x007C5458`, `200 × 0x59 = 0x4588`) linked from `g_SoundList@0x007C5458`:
  - Returns `0` immediately if `g_SoundListActive == 0`, `soundId < 1`, or `hdr->Volume == 0`.
  - **`Compound` (`+0x45` s16, `fn:sub_004B9760_SoundFindCompound@0x004B9760`):** if `hdr->Compound != 0`, scans `g_SoundList` for a non-stopping (`node+0x3D == 0`) node whose `baseSoundId` matches and either `Compound < 0` or `(u32)(g_SoundTick - existing->startTick) <= (u32)Compound`. On hit, **reuses the existing node** (attaching `unit` to the node's unit list at `+0x28` and adding `+0x50` to `priority` if `unit == g_ClientPlayer`) instead of allocating a new node.
  - Otherwise allocates a new `SoundNode`, sets `soundId`, `startTick = g_SoundTick + delayTicks`, `vol = 255`, `flags` (`+0x38`: bit `0` = skip `SoundGroupPick`, bit `1` = skip `Fade In`), `startOffset` (`+0x24`, sample frames), `priority = hdr->Priority` (`+0x3C`).
  - **Position & occlusion:** if `unit == NULL`, calls `SoundSetPos(node, {0.0, 0.0, 320.0})`; if `unit != NULL`, computes screen delta via `fn:sub_004B97D0_SoundComputeDelta@0x004B97D0` (`dx = target.x - player.x`, `dy = 2.0 * (target.y - player.y)`, `dz = 640.0`, with a line-projection special case for `soundId == 0xA27` `object_river` using `-2.0` / `-2.5` at `0x004B97F3`–`0x004B9850`), calls `SoundSetPos`, and initializes `node->occlusion` (`+0x20`) via `fn:sub_004B9890_SoundOcclusionFactor@0x004B9890` (`0.0` for `Falloff == 4`; `0.5` if indoors for thunder `baseSoundId == 0xCA`, else `0.5` when LOS check `0x00622AA0(player, unit, 2) != 0`).
  - **[C] Local-player `Priority + 80` wrap quirk (`0x004B9AED`, `run:2026-12-20-audio-live`, `2 126/2 126` `AUPLAY`, `15` live wrap cases across `12` speech/voice IDs, `play_no_wrap80` fails `15`):** if `unit == g_ClientPlayer`, executes `add byte ptr [ebx+0x3c], 0x50` (8-bit unsigned wrap!). Across `Sounds.txt`, `1 790` rows carry `Priority = 255` (`0xFF`, including player numpad phrases and NPC dialogue played attached to `g_ClientPlayer`); `255 + 80 = 335 ≡ 79 (mod 256)` (observed live on rows `3249, 3251, 3253, 3255, 3259, 3261, 3263, 3482, 3500, 4320, 4325, 4336`), lowering them below `Priority = 80 / 100 / 200 / 255` non-player sounds during channel contention.
- [I] **Per-frame list management (`fn:sub_004BA020_SoundListTick@0x004BA020`):**
  1. **Priority sort (`0x004BA090`–`0x004BA0F0`):** bubble-sorts `g_SoundList` in descending order using the exact comparator of `SoundComparePriority(checkDist=1, checkTime=1)`.
  2. **Stop pass (`0x004BA0F5`–`0x004BA140`):** for nodes marked `stopping` (`+0x3D != 0`) without an active fade-to-zero (`fadeActive == 0 || fadeTarget != 0`), transitions `state 0 → 2` or stops playing channels (`state 1 → 2`).
  3. **Main walk (`0x004BA150`–`0x004BA601`):**
     - **`Tracking` (`+0x51`) & smoothed occlusion (`0x004BA22C`–`0x004BA388`):** when `Tracking != 0` and `node->unitList != NULL`, picks the closest attached unit to `g_ClientPlayer` for `(dx, dy, dz)`, averages occlusion across all attached units, and slews `node->occlusion` toward the target by at most `±0.05` per tick.
     - **Linear volume fade (`0x004BA38C`–`0x004BA3DF`):** while `fadeActive` (`+0x45`), linearly interpolates `node->vol` from `fadeStartVol` (`+0x49`) to `fadeTargetVol` (`+0x4D`) over `[fadeStartTick, fadeEndTick]` (`+0x51..+0x55`).
     - **Start gate (`state == 0`, `startTick <= g_SoundTick`, `vol != 0`, `distSq <= maxDist^2`):**
       - **`Defer Inst` (`+0x41`) & `Stop Inst` (`+0x42`) (`0x004BA47D`–`0x004BA503`):** finds the oldest playing `SoundNode` of the same `baseSoundId` via `fn:sub_004B9690_SoundFindOldestPlaying@0x004B9690` (restricted to the same unit when the node has exactly one unit; for local speech `0xB76..0x1230` with a single unit, `fn:sub_004B9700_SoundFindPlayingSpeech@0x004B9700` matches *any* playing speech line). If a conflict exists (and either `Defer Inst == 0` or the node is unit-attached/positioned): when `Stop Inst != 0` the old node is marked `stopping` and dequeued; when `Stop Inst == 0` (`Defer Inst` only) the **new** node is marked `stopping` and dropped.
       - **Resume / `Fade In` (`0x004BA506`–`0x004BA57C`):** if the node was previously evicted and saved a resume offset (`+0x41 != 0`), restores `startOffset` and forces a `3`-tick fade-in from `0`; otherwise, if `hdr->Fade In != 0`, no fade is active, and `(node->flags & 2) == 0`, starts a `hdr->Fade In`-tick fade from `0` to `node->vol`.
       - Calls `fn:sub_004E01B0_SoundChannelStart@0x004E01B0`. If starting fails on a non-looping sound (unless `Async Only == 1` and `loadState == 1`), the node is removed.
     - **Playing check (`state == 1`, `0x004BA58D`–`0x004BA5FA`):** stops the channel if `Duration != 0` and `(u32)(g_SoundTick - startTick) > Duration`, or SFX/Music volume is `0`, or `distSq > maxDist^2`; otherwise updates spatial volume/pan via `SoundChannelUpdateSpatial` and refreshes `hdr->lastUseTick`.
  4. **[C] Global duckers (`0x004BA626`–`0x004BA757`, `run:2026-12-20-audio-live` `AUSPAT`):** once per tick advance, `g_SoundMenuDuck@0x00727564` steps `-5` toward `0` when menu/ESC UI is open (`0x0044DB30`, `0x00453A90`) and `+5` toward `100` otherwise (all `21` values `0..100` observed live); `g_SoundSoloDuck@0x00727568` steps `-2` toward `70` (`0x46`) while any non-fading-out node has `Solo != 0` and `+2` toward `100` otherwise (all `16` values `70..100` observed live).
- [I] **Sample cache & `Cache` / `Async Only` (`fn:sub_00482970_SoundLoadSample@0x00482970`, `fn:sub_004824A0_SoundCacheEvict@0x004824A0`, `fn:sub_00482B40_SoundCacheTick@0x00482B40`).** Every `25` ticks (`0x18 < tick - lastTick`), `SoundCacheTick` walks indices `1..2 933` (`offset < 0x65AE7 = 2934 * 0x8E`) to complete pending async loads (`SoundAsyncFinish`) and prefetch unloaded rows with `pinCount != 0` or `Cache != 0` (capped at `15` concurrent async handles and `250`-tick retry backoff after an eviction failure). `SoundCacheEvict` frees LRU samples when `g_SoundCacheBytes + fileSize > g_SoundCacheLimit`, protecting pinned/`Cache == 1` rows on pass 0 and rows used within `750` (`0x2EE`) ticks when `respectGrace != 0`.

### 5. 16-channel pool, `Block 1..3`, and priority eviction

- [C] **Channel pool (`fn:sub_004DFAA0_SoundMixerInit@0x004DFAA0`, `AUMIXINIT` `2/2` and `AUCHSTART` `595/595` in `run:2026-12-20-audio-live`; 3D/EAX `flags ∈ {2, 6}` remain `[I]`).** Creates `16` slots at `data:g_SoundChannels@0x007C8A78` (stride `0x20`: `+0x00 SoundBuf*`, `+0x04 flags`, `+0x08 SoundNode*`, `+0x0C..+0x14 cachedPos[3]`, `+0x18 cachedVol`, `+0x1C cachedOcclusion`):
  - Slots `0..3` (`4` slots): `flags = 1` (used exclusively by `hdr->Stereo != 0` sounds, e.g. music & stereo ambient loops);
  - Slots `4..15` (`12` slots): `flags = 0` (`g_SoundMode == 0` 2D, verified live), `[I]` (`fn:sub_004DFAA0_SoundMixerInit@0x004DFAA0`) `flags = 2` (`g_SoundMode == 1` 3D) or `flags = 6` (`g_SoundMode == 2` EAX).
- [C] **Channel start stream/PCM routing (`fn:sub_004E01B0_SoundChannelStart@0x004E01B0`, `AUCHSTART` `595/595` including `18` distinct streamed `.wav` paths in `run:2026-12-20-audio-live`).** Routes `Stream == 1` rows through `SoundBuildPath` → `SoundBufPlayStream` and `Stream == 0` rows through `SoundBufPlay` on matching stereo/2D channel slots (`Loop` and `Stereo` flags match `Sounds.txt`). `[I]` 2-tick duplicate suppression (`SoundFindPlayingChan@0x004DF9D0`) and `Block 1 * 2` loop-start for non-streamed `numBlocks == 1` sounds (`0x00515A60`) were not separately exercised live. (Multi-block `Block 1..3` resume offsets for streamed music are verified `[C]` in [client/0014](0014-monsounds-music-and-speech.md).)
- [C] **Comparator and eviction (`fn:sub_004B9DA0_SoundComparePriority@0x004B9DA0`, `fn:sub_004DFB50_SoundChannelAlloc@0x004DFB50`, `10/10` and `8/8` emulated `run:2026-12-20-audio-emu`; `655/655` live `AUALLOC` in `run:2026-12-20-audio-live`: `559` free, `36` evict, `60` refused, `alloc_evict_dist` fails `48`).**
  - `SoundComparePriority(a, b, checkDist, checkTime)` returns `1` iff `a` strictly outranks `b` under lexicographic order: `a.priority > b.priority` (`u8`), then (if `checkDist != 0`) `a.distSq < b.distSq` (`f32`), then (if `checkTime != 0`) `a.startTick > b.startTick` (`u32`, newer wins), then `a_addr > b_addr` (`u32`).
  - `SoundChannelAlloc(wantFlags in EBX, incomingNode)` first scans slots `0..15` for `slot.node == NULL && slot.flags == wantFlags && !SoundBufIsPlaying(slot.buf)`. If none is free, it selects the worst occupied matching slot `victim` (updating `victim = cand` whenever `SoundComparePriority(victim.node, cand.node, 1, 1) != 0`), then tests `SoundComparePriority(incomingNode, victim.node, 0, 0)`. Only if that returns `1` does it save `victim`'s playback offset (`SoundBufGetPos@0x005159B0` → `victim.node+0x41`), stop the buffer (`0x00515EE0`), mark `victim.node->state = 2` / `channel = NULL`, and return `victim`.

### 6. Spatial attenuation, stereo pan and ADR-0041 submission boundary

- [C] **Position clamp (`fn:sub_004B98F0_SoundSetPos@0x004B98F0`, `6/6` emulated cases, `run:2026-12-20-audio-emu`).** Stores raw `(dx, dy, dz)` at `node+0x0C..+0x14`, clamps `cx = clamp(dx, -2000.0f, +2000.0f)` and `cy = clamp(dy, -2000.0f, +2000.0f)`, and stores `node->distSq = cx * cx + cy * cy` at `node+0x18`.
- [C] **Volume pipeline & linear `Falloff` (`fn:sub_004DFC20_SoundChannelUpdateSpatial@0x004DFC20`, `20/20` emulated cases to `observe 0x005157B0` / `0x00687AC0` / `0x00687C10`, `run:2026-12-20-audio-emu`).**
  ```c
  // fn:sub_004DFC20_SoundChannelUpdateSpatial@0x004DFC20 (ECX = SoundChannel*)
  float minDist = SoundGetMinDist(id);  // Falloff: 0->60, 1->60, 2->200, 3->400, 4->2000
  float maxDist = SoundGetMaxDist(id);  // Falloff: 0->400, 1->700, 2->1000, 3->1500, 4->2000
  int vol = node->vol;                  // 0..255 (signed truncating division throughout)
  if (hdr->musicVol) vol = (g_SoundMusicVol * vol) / 100;
  vol = (g_SoundSfxVol * vol) / 100;
  if (g_SoundMenuDuck != 100 && !(1 <= id && id <= 15) && !(52 <= id && id <= 71) && !(4657 <= id && id <= 4698))
      vol = (g_SoundMenuDuck * vol) / 100;
  if (g_SoundSoloDuck != 100 && !hdr->solo)
      vol = (g_SoundSoloDuck * vol) / 100;
  if (g_SoundMixer && (g_SoundMode == 1 || g_SoundMode == 2) && g_Sound3DBias != 50) {
      int b = (g_Sound3DBias * 2 - 100) / 3;
      if (chan->buf && b > 0) vol = ((255 - (b * 255) / 50) * vol) / 255;
      if ((chan->flags & 2) && b < 0) vol = (((b * 255) / 50 + 255) * vol) / 255;
  }
  // Dirty check: skip submission if vol, occlusion, and (dx, dy, dz) all match cached slot values.
  float dist = sqrtf(dx * dx + dy * dy);
  int baseVol = vol;
  if (dist > minDist)
      vol = (int)(((maxDist - dist) * baseVol) / (maxDist - minDist));  // _ftol2 trunc toward 0
  vol = (vol * hdr->volume) / 255;
  // Scale coordinates by 0.0031250000465661287 ((double)(float)(1.0f / 320.0f)):
  float sx = dx * 0.0031250000465661287, sy = dy * 0.0031250000465661287, sz = dz * 0.0031250000465661287;
  ```
- [C] **2D distance scaling, 6 dB/doubling rolloff, linear stereo pan, and centibel submission (`fn:sub_00516830_Sound3DTo2DPanVol@0x00516830`, `fn:sub_005157B0_SoundBufSetVolume@0x005157B0`, `fn:sub_00515890_SoundBufSetPan@0x00515890`, `fn:sub_005165F0_SoundLinearToDb@0x005165F0`, `15/15` emulated `run:2026-12-20-audio-emu` + `2 394/2 394` live `AUPANVOL`, `2 400/2 400` live `AUSPAT`, and `1 200/1 200` live `AUDBVOL`/`AUDBPAN` in `run:2026-12-20-audio-live`; `panvol_3db` fails `2 180`, `panvol_div15` fails `2 007`, `db_1000_coeff` fails `680`):**
  - On 2D channels (`chan->flags == 0`), `Sound3DTo2DPanVol` computes `d = min(sqrtf(sx*sx + sy*sy + sz*sz), 100.0f)`. If `d < 2.0f` (strict `<`: verified by `panvol_le2` at `(0, 0, 2.0)` and `20` live `d < 2.0` calls), `atten_db = 0.0`; if `d >= 2.0f` (`2 374` live calls), `atten_db = (ln(d * 0.5) / 0.6931471824645996) * 6.0`;
  - `atten_vol = clamp((int)(255.0 / pow(10.0, atten_db / 20.0)), 0, 255)` (`141` distinct values `[100..255]` verified live);
  - `pan = clamp((int)(sx * 127.0 / 1.25 + 128.0), 0, 255)` (`248` distinct values `[0..255]` verified live; since `sx = dx / 320`, `sx / 1.25 = dx / 400`, so `dx = 0 → 128`, `dx = +400 → 255`, `dx <= -404 → 0`);
  - `SoundChannelUpdateSpatial` submits `SoundBufSetPan(chan->buf, pan)` (`0x00515890`) and multiplies `vol = (vol * atten_vol) / 255` before `SoundBufSetOcclusion(chan->buf, node->occlusion)` (`0x00515A90`) and `SoundBufSetVolume(chan->buf, vol)` (`0x005157B0`);
  - `SoundBufSetVolume` computes `v = (g_SoundMasterVol * vol) / 255`, applies software occlusion `v = (int)((1.0f - occlusion) * v)` (`[I]` EAX2 hardware occlusion bypass `(buf->flags & 4) && eaxVer == 2` unexercised live), and passes `(0.0f, 255.0f, (float)v)` to `fn:sub_005165F0_SoundLinearToDb@0x005165F0` (`v <= lo + 1e-4 → -10000.0`, `v >= hi - 1e-4 → 0.0`, else `-2000.0 * log10((hi - lo) / (v - lo))`) → `IDirectSoundBuffer::SetVolume`;
  - `SoundBufSetPan` converts `pan == 128 → 0`, `pan > 128 → -SoundLinearToDb(0.0, 127.0, 255 - pan)` (positive centibels, right), `pan < 128 → +SoundLinearToDb(0.0, 127.0, pan)` (negative centibels, left) → `IDirectSoundBuffer::SetPan`.
- [I] **ADR-0041 engine boundary (`fn:sub_00514530_SoundStart@0x00514530`).** `SoundStart` enumerates DirectSound devices (`0x00513A20`), applies legacy VxD workarounds (`EMU10K1.VXD`, `CRLDS3D.VXD`), and retries `0x005140D0` in three capability tiers `(3D=1, EAX=1)` → `(3D=1, EAX=0)` → `(3D=0, EAX=0)`, writing `data:g_SoundDevice@0x00881768` (`0x005140A7`). Under `-ns`, `InitGame` (`0x00405E09`) skips `SoundStart` altogether. Per ADR-0041, DirectSound COM buffer creation/mixing and RIFF PCM/ADPCM decoding below `0x005155D0` / `0x005156A0` / `0x005157B0` / `0x00515890` / `0x00515D70` are out of scope.

## Data touched

- `tbl:Sounds.txt:*` (all `23` parsed columns: `Filename` through `Block 3`; `Sound` and `Index` are not read by `SoundTablesLoad`).
- `tbl:SoundEnviron.txt:*` (all `22` parsed columns: `Song` through `EAX Air Absorb`; `Handle` and `Index` are not read).
- `tbl:Levels.txt:SoundEnv` (`+0x21C`, read by `0x004817A0`).
- Runtime structs recovered in this finding: `SoundHdr` (`0x8E` B), `SoundEnviron` (`0x58` B), `SoundNode` (`0x59` B), `SoundChannel` (`0x20` B), and `ClientPlayer+0x20` (client RNG seed).

## Dead ends

- Assumed `g_SoundsTable` might be statically compiled into `.data` (Phase 1 showed it sits in `.data`'s zero-initialized BSS tail; Phase 2 confirmed `SoundTablesLoad` heap-allocates and parses `Sounds.txt` as text at runtime).
- Initial `Sound3DTo2DPanVol` model wrote `d <= 2.0`; ADR-0015 emulation of `(0, 0, 2.0)` caught that `0x0051688B` uses strict `d < 2.0` (`2.0 <= d` enters `__CIlog(1.0)`).
- Initial negative control for `Solo` ducking used row `2934` (`amazon_cantcarry_1`), which has `Solo = 0`; the failing control caught it and switched the case to row `2961` (`amazon_act1_complete_andariel`, `Solo = 1`).

## Open questions

- Live confirmation of `Sound3DTo2DPanVol` post-`__CIlog`/`__CIpow` rolloff & stereo pan, `SoundPlay` local-player `Priority + 80` wrap, `SoundTablesLoad` live RAM parity, `SoundChannelAlloc` eviction, and `SoundBufSetVolume`/`SetPan`/`LinearToDb` is **answered `[C]`** by `run:2026-12-20-audio-live` (`11 111/11 111`, `0` mismatches, `16/16` controls).
- Exact byte value of `g_SoundCacheLimit` (`0x007BC9CC`) when set by `0x00481840` (`0` observed at `AUTBL` in `run:2026-12-20-audio-live`; caller unfollowed), and live verification of 3D/EAX mode (`g_SoundMode ∈ {1, 2}`), `Compound` / `Defer Inst` / `Stop Inst` / `Duration`, and `ama_act4_free_izual.wav` MPQ overlap remain `[I]`.
