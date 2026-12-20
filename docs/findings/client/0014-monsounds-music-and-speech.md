# 0014 — `MonSounds` triggers, `SoundEnviron` music/ambience, network/gameplay hooks and NPC speech

> **Subsystem:** client/audio
> **Question:** How does 1.14d `Game.exe` resolve and trigger `MonSounds` animation/mode/footstep cues, drive the `SoundEnviron` ambient/rain/music/stinger state machine (including `Block 1..3` resume points and menu playlists), dispatch S2C `0x2C` / C2S `0x3F` / skill / missile / item / state / UI sounds, pair NPC speech `.wav` files with scrolling `.tbl` dialogue (and are `a1npc.txt`..`a5npc.txt` read?), and dispatch act-transition `.bik` cinematic filenames?
> **Date:** 2026-12-20   **Plan:** 0081 (Phases 2–3)   **Status:** answered (static + ADR-0015 emulation `run:2026-12-20-audio-emu` + live `--sound` harness corroboration `run:2026-12-20-audio-live`)

## Answer (summary)

- [C] **`MonSounds` (`monsounds.bin`, `141 × 0x94` B) has no `Fidget`, `InitDelay`, `HitPrb`, `DeaPrb`, or `Fs1..4` columns in 1.14d; live attack/weapon/hit/death/neutral cues and footstep slots match `MonSounds.txt` (`run:2026-12-20-audio-live`).** In live combat (`26/26` `monsounds` checks), `fn:sub_004CB6A0_UnitAttackSound@0x004CB6A0` fires `Attack1/2` (`5`) and `Weapon1/2` (`5`) with animation-rate-adjusted delay `((WeaDel << 8) + 128) // max(animSpeed, 1)` and `WeaVol`; `fn:sub_004CC410_UnitHitDeathSound@0x004CC410` fires `HitSound`/`HitDelay` (`1`) and `DeathSound`/`DeaDelay` (`4`); `fn:sub_004CB460_UnitNeutralAndObjTick@0x004CB460` fires `Neutral` (`11`); and `fn:sub_004CAEB0_UnitFootstepSoundSlot@0x004CAEB0` (`400/400`, `fstep_no_run24` fails `69`) computes `base + 4*(mat-1) + 24*(running)` across materials `1..3` (materials `4..6` stay `[I]`). `[I]` Unexercised `MonSounds` branches: `UnitGetMonSounds@0x004CA410` SuperUnique vs `UMonSound` precedence separation, `CvtMo`/`CvtSk`/`CvtTgt` (`CvtSk < 0`), `Skill1..4`, `SQ` cancellation, `Init`, `Taunt`/`Flee`, `hitClass` impact SFX, `FootstepLayer`/`FsPrb` cadence, and object table `0x007295F8`. (fn:sub_004CB6A0_UnitAttackSound@0x004CB6A0, fn:sub_004CC410_UnitHitDeathSound@0x004CC410, fn:sub_004CAEB0_UnitFootstepSoundSlot@0x004CAEB0, run:2026-12-20-audio-live)
- [C] **`SoundEnviron` ambient switches, footstep material pinning, random ambient-event RNG, and `MusicTick` `75`-tick hysteresis + `Block 1..3` resume offsets verified live (`run:2026-12-20-audio-live`).** `fn:sub_004E42E0_SoundEnvTick@0x004E42E0` (`11/11` `env_music`, `10/10` `env_event_rng`, `env_evt_wrong_lo` fails `8`) maps `Levels.SoundEnv` (`+0x21C`) to ambient loops (verified on Act I `0→70`, Act IV `0→62`, Act V `62→70`), re-pins `Material 1..2` on level changes, and rolls ambient event timers (`2` init draws) and positions (`4` fire draws: `x = ±[450..750]`, `y ∈ [-100..+100]`, `next_delay`) on the client player seed via `fn:sub_004E40A0_ClientPlayerRange@0x004E40A0` / `fn:sub_004E4100_ClientPlayerRangeLoHi@0x004E4100` / `fn:sub_004E4120_ClientPlayerRangeSym@0x004E4120`. `fn:sub_004DCAA0_MusicTick@0x004DCAA0` enforces the exact `75`-tick (`0x4B`) zone-switch hysteresis (`hyst_deltas = [75, 75]` across `4673→4679` and `4676→4682`) and updates `g_MusicResumeOffsets` to the next `Block 1..3` sample frame (`54/54` `music_blocks`, `mus_blk_drop_b1` fails `54`). `[I]` Unexercised branches: `250`-tick same-zone day↔night crossfade, rain loop `64` (`±6`/tick), EAX (`g_SoundMode == 2`), quest/boss stingers (`MusicStingerStart@0x004DCD40`), `AreaEnterVoiceCheck@0x004CC270` (`62` ticks), and menu playlists (`g_MenuMusicTable` / `g_MenuMusicTableExp`). (fn:sub_004E42E0_SoundEnvTick@0x004E42E0, fn:sub_004DCAA0_MusicTick@0x004DCAA0, run:2026-12-20-audio-live)
- [C] **Numpad voice pipeline C2S `0x3F` → S2C `0x2C` → `PlrVoiceEvent` verified live (`20/20` `net_voice`, `run:2026-12-20-audio-live`).** Pressing numpad keys sends C2S `0x3F` validated by `fn:sub_0054C070_Pkt3FSoundPhrase@0x0054C070` (`10/10` phrases in `0x19..0x20`), broadcast back via S2C `0x2C` (`fn:sub_0045E110_CltPkt2CPlaySound@0x0045E110` `[C]`) to `fn:sub_004CB9C0_PlrVoiceEvent@0x004CB9C0` (`10/10`: `g_PlayerVoiceTable[classId][+0x20] + 2 * (evt - 0x19)` → `SoundPlay`). `[I]` Unexercised network/gameplay hooks: S2C `0x2C` `Taunt`/`Flee`/hireling (`0x54..0x57`)/stinger (`0x5C`), `PlrVoiceEvent` refusal (`0x13..0x18`) & quest (`0x21..0x53`) lines, `!`-chat (`0x14`), and skill/missile/item/state hooks (including `ItemGetUseSound` `dropsound > 0` quirk). (fn:sub_0054C070_Pkt3FSoundPhrase@0x0054C070, fn:sub_004CB9C0_PlrVoiceEvent@0x004CB9C0, run:2026-12-20-audio-live)
- [C] **NPC greeting/goodbye/ambient variant selection and `.tbl`-to-speech pairing live in static code-image tables; `a1npc.txt`..`a5npc.txt` are completely dead.** `fn:sub_004E0590_SoundVariantPick@0x004E0590` (`27/27` emulated `run:2026-12-20-audio-emu`; `3/3` live modes `0`/`1` `run:2026-12-20-audio-live`; mode `2` emulated `[C]` only) resolves town NPC class IDs via `fn:sub_004E0370_NpcSpeechEntryGet@0x004E0370` into `29` entries at `data:g_NpcSpeechTable@0x0072AE28..0x0072B0E0`, rolling up to `20` retries to avoid repeating `lastPicked`. Scrolling dialogue (`fn:sub_004A10E0_NpcSpeechOpen@0x004A10E0`) looks up the paired `Sounds.txt` ID for a `.tbl` string index in the `864`-entry static table `data:g_SpeechTblPairs@0x0072B0E0..0x0072CBE0` via `fn:sub_004E0650_SpeechSoundFromTblKey@0x004E0650` (`7/7` emulated; `2/2` live Warriv `0→4336` & Akara `12→3500`, `speech_key_off1` fails `2`) and queues it on `g_ClientPlayer` with `delay = 5` ticks (observed live in `AUPLAY`). `[I]` `QuestSpeechOpen`, `0x004A0770` box wait, and zero-ref scan of `a1npc.txt`..`a5npc.txt`. (fn:sub_004E0590_SoundVariantPick@0x004E0590, fn:sub_004E0650_SpeechSoundFromTblKey@0x004E0650, run:2026-12-20-audio-emu, run:2026-12-20-audio-live)
- [I] **Act-transition `.bik` cinematics (boundary note).** `fn:sub_00482EF0_PlayCinematic@0x00482EF0` indexes an `8`-entry table at `data:g_CinematicTable@0x00721D94` (`d2_promo.bik`, `d2intro%s.bik`, `ACT02START%s.BIK`..`ACT04END%s.BIK`, `D2X_INTRO_%s.BIK`, `D2X_OUT_%s.BIK`), stops audio/music (`0x00481830`, `0x004DCA30`), opens `d2video`/`d2Xvideo` via `MPQ_OpenVideoArchives`, and invokes the Bink player boundary (`0x004F5D90`).

## Leads used

None. Written from `Game.exe` disassembly/decompilation, [client/0007](0007-isometric-projection-and-draw-order.md) (`FloorTileMaterial`), [client/0013](0013-sound-engine-and-spatial.md), [data/0006](../data/0006-loaded-tables-and-bundles.md), and `tools/audio_survey.py` (Plan 0081 Phase 1).

## Functions

| Address | Name | Role | Tag |
|---|---|---|---|
| `0x0045E110` | `sub_0045E110_CltPkt2CPlaySound` | S2C `0x2C` handler (`8` B); forwards `(unitType, guid, eventId)` to `0x004CBDE0` | C |
| `0x00468F80` | `sub_00468F80_HotkeyVoice0` | first of `8` numpad voice hotkey thunks (`0x00468F80..0x00468FF0`) sending C2S `0x3F` (`0x19..0x20`) | I |
| `0x00482EF0` | `sub_00482EF0_PlayCinematic` | act-transition `.bik` filename dispatch and Bink boundary (`g_CinematicTable`) | I |
| `0x004A0200` | `sub_004A0200_VoiceCaptionShow` | CJK (`lang ∈ {6, 7, 9}`) caption lookup for speech IDs `2 934..4 656` | I |
| `0x004A10E0` | `sub_004A10E0_NpcSpeechOpen` | opens NPC gossip/dialogue box for `.tbl` key and queues paired speech via `0x004E0650` (`delay = 5`) | I |
| `0x004A1320` | `sub_004A1320_QuestSpeechOpen` | opens quest-log speech box for `.tbl` key and queues paired speech via `0x004E0650` (`delay = 5`) | I |
| `0x004B4FD0` | `sub_004B4FD0_NpcInteractGoodbye` | NPC dialog close/interact hook calling `SoundVariantPick` (mode `2` goodbye / greeting) | I |
| `0x004B66B0` | `sub_004B66B0_ClientNpcMenuOpen` | opens town NPC menu and triggers greeting speech via `SoundVariantPick` (mode `0`) | I |
| `0x004C16D0` | `sub_004C16D0_ItemGetDropSoundAndFrame` | resolves item `dropsound` and `dropsfxframe` (base, Unique `+0x84`, Set `+0x82`) | I |
| `0x004C17F0` | `sub_004C17F0_ItemGetUseSound` | resolves item `usesound` (base `+0x126`, Unique `+0x86`, Set `+0x84`; gated on `dropsound > 0`) | I |
| `0x004C18B0` | `sub_004C18B0_ItemDropGroundSound` | plays `0xD8` (`item_flippy`) and delayed `dropsound` (vol `180`) on ground drop | I |
| `0x004C1D60` | `sub_004C1D60_ItemGetDropSound` | resolves item drop/cursor-place sound ID without `dropsfxframe` | I |
| `0x004C6140` | `sub_004C6140_CltSkillStart` | skill start hook: plays `stsound` (or `ItemCastSound`), weapon swing, `stsoundclass` | I |
| `0x004C6680` | `sub_004C6680_CltSkillDo` | skill do hook: plays `dosound` (`+0x100`) and `tgtsound` (`+0x10A`) | I |
| `0x004CA410` | `sub_004CA410_UnitGetMonSounds` | resolves `MonSounds` row for a monster unit (SuperUnique → `UMonSound` → `MonSound`) | I |
| `0x004CA560` | `sub_004CA560_UnitHitClassSounds` | decodes `unit+0xB0` (`hitClass` low/high nibbles) into physical + elemental impact sound IDs | I |
| `0x004CAD60` | `sub_004CAD60_FloorTileMaterial` | DT1 tile `flags16` → footstep material `1..6` ([client/0007](0007-isometric-projection-and-draw-order.md)) | I |
| `0x004CADB0` | `sub_004CADB0_UnitFloorMaterial` | resolves unit's floor material from `SoundEnviron.Material 1` overridden by `FloorTileMaterial` | I |
| `0x004CAEB0` | `sub_004CAEB0_UnitFootstepSoundSlot` | computes footstep `Sounds.txt` base slot from base + `4*(mat-1)` + `24*(running)` (`run:2026-12-20-audio-live`) | C |
| `0x004CAF60` | `sub_004CAF60_UnitFootstepTick` | per-frame footstep cadence (`FsCnt`/`FsOff`/`FsPrb`), debounce, volume scaling, `FootstepLayer` | I |
| `0x004CB2C0` | `sub_004CB2C0_MonStopActiveSounds` | stops all active `MonSounds` slots attached to a monster unit | I |
| `0x004CB460` | `sub_004CB460_UnitNeutralAndObjTick` | per-frame monster `Neutral` (`NeuTime`, `700` px) and object loop/mode sound tick | I |
| `0x004CB6A0` | `sub_004CB6A0_UnitAttackSound` | plays monster `Attack1/2` (`AttPrb`, `15`-tick voice gate) + `Weapon1/2` (animSpeed-scaled delay; `run:2026-12-20-audio-live`) | C |
| `0x004CB890` | `sub_004CB890_MonSkillSound` | plays `MonSounds.Skill1..4` (`+0x44..+0x50`) for modes `8..11` (`25`-tick cooldown on `0xA84`) | I |
| `0x004CB950` | `sub_004CB950_MonFleeSound` | plays `MonSounds.Flee` (`+0x78`) with `4`-tick cooldown and `6 + rng(3)` delay | I |
| `0x004CB9C0` | `sub_004CB9C0_PlrVoiceEvent` | dispatches player refusal (`0x13..0x18`), numpad (`0x19..0x20`, `run:2026-12-20-audio-live`), and quest (`0x21..0x53`) voice/stinger lines | C |
| `0x004CBDE0` | `sub_004CBDE0_CltUnitPlaySoundEvent` | dispatches S2C `0x2C` unit sound events (`Taunt`, `Flee`, NPC chatter, merc lines, stinger update, player voice) | I |
| `0x004CC160` | `sub_004CC160_UnitSoundPinToggle` | pins/unpins a monster's `MonSounds` (or object's `8` sound slots) in the sample cache | I |
| `0x004CC270` | `sub_004CC270_AreaEnterVoiceCheck` | plays one-time area-entry hero voice lines `62` ticks after entering a new level | I |
| `0x004CC380` | `sub_004CC380_MonInitSound` | plays `MonSounds.Init` (`+0x70`) on client monster spawn | I |
| `0x004CC410` | `sub_004CC410_UnitHitDeathSound` | plays `hitClass` impact SFX and monster `HitSound`/`DeathSound` (`run:2026-12-20-audio-live`) | C |
| `0x004CC5B0` | `sub_004CC5B0_UnitModeSoundDispatch` | mode-change audio dispatcher; applies `CvtMo`/`CvtTgt` (`CvtSk < 0`) and routes to attack/hit/skill/stop | I |
| `0x004CD540` | `sub_004CD540_ClientMissileCreate` | client missile creation: plays `Missiles.TravelSound` (`+0x12`) | I |
| `0x004D2D70` | `sub_004D2D70_CltMissileHit` | client missile hit: plays `Missiles.HitSound` (`+0x14`) and stops `TravelSound` | I |
| `0x004D9B20` | `sub_004D9B20_StateAddClient` | plays `States.onsound` (`+0x26`) when a client state is applied | I |
| `0x004D9C30` | `sub_004D9C30_StateRemoveClient` | plays `States.offsound` (`+0x28`) when a client state expires | I |
| `0x004DCA30` | `sub_004DCA30_MusicReset` | resets music/stinger state and zeroes `g_MusicResumeOffsets` | I |
| `0x004DCAA0` | `sub_004DCAA0_MusicTick` | per-frame music state machine (`75`-tick hysteresis, `Block 1..3` resume; `run:2026-12-20-audio-live`) | C |
| `0x004DCD40` | `sub_004DCD40_MusicStingerStart` | interrupts level music, saves `Block` resume offset, schedules quest stinger + hero voice line | I |
| `0x004DCE10` | `sub_004DCE10_MusicStingerUpdate` | updates/extends an active stinger's follow-up voice timer (S2C `0x2C` event `0x5C`) | I |
| `0x004DF6C0` | `sub_004DF6C0_SoundSetEaxEnv` | applies `SoundEnviron` EAX parameters when `g_SoundMode == 2` | I |
| `0x004E0370` | `sub_004E0370_NpcSpeechEntryGet` | maps `35` town NPC class IDs to `29` entries in `g_NpcSpeechTable` (`run:2026-12-20-audio-live`) | C |
| `0x004E0590` | `sub_004E0590_SoundVariantPick` | selects town NPC greeting/ambient/goodbye sound ID with TOD + `20`-retry dedup (`run:2026-12-20-audio-live`) | C |
| `0x004E0650` | `sub_004E0650_SpeechSoundFromTblKey` | looks up `Sounds.txt` ID for a `.tbl` string index in `g_SpeechTblPairs` (`run:2026-12-20-audio-live`) | C |
| `0x004E40A0` | `sub_004E40A0_ClientPlayerRange` | LCG draw on `[g_ClientPlayer+0x20]` (`n` power-of-2 mask else `% n`; `run:2026-12-20-audio-live`) | C |
| `0x004E4100` | `sub_004E4100_ClientPlayerRangeLoHi` | `lo + ClientPlayerRange(hi - lo + 1)` (`run:2026-12-20-audio-live`) | C |
| `0x004E4120` | `sub_004E4120_ClientPlayerRangeSym` | `ClientPlayerRange(2*n + 1) - n` (`run:2026-12-20-audio-live`) | C |
| `0x004E4180` | `sub_004E4180_CircularDist` | modular wrap distance `min(|a-b|, |a-b-p|, |a-b+p|)` for footstep phase detection | I |
| `0x004E4240` | `sub_004E4240_PinFootstepMaterial` | pins `6` footstep sound groups (`3` weight classes × walk/run) for a material `1..6` | I |
| `0x004E42E0` | `sub_004E42E0_SoundEnvTick` | per-frame ambient loop, ambient event RNG, footstep pinning (`run:2026-12-20-audio-live`) | C |
| `0x004F4F40` | `sub_004F4F40_MonSkillSoundById` | looks up `MonSounds.Skill1..4` from `MonStats.MonSound` (`+0x14`) by matching `MonStats` skill slots `0..3` | I |
| `0x00514710` | `sub_00514710_MenuMusicUpdate` | streams title/Battle.net chat playlist from `g_MenuMusicTable` / `g_MenuMusicTableExp` | I |
| `0x0054C070` | `sub_0054C070_Pkt3FSoundPhrase` | server C2S `0x3F` handler: validates `0x19 <= id <= 0x20`, sets `dwFlags1 |= 0x400` (`run:2026-12-20-audio-live`) | C |

| Address | Name | Role | Tag |
|---|---|---|---|
| `0x00721D94` | `g_CinematicTable` | `u32 count = 8` followed by `8 × 12`-byte `.bik` cinematic entries (`0x00721D98`) | I |
| `0x0072A008` | `g_PlayerVoiceTable` | `7`-element pointer table to per-class player voice & footstep base structs (`run:2026-12-20-audio-live`) | C |
| `0x0072AE24` | `g_SpeechEnabled` | `u32` flag gating `SpeechSoundFromTblKey` (`0` disables dialogue `.wav` playback; `run:2026-12-20-audio-live`) | C |
| `0x0072AE28` | `g_NpcSpeechTable` | `29 × 0x18`-byte town NPC speech table (`greet1, greet2, todBase, goodbye, lastPicked, lastTick`; `run:2026-12-20-audio-live`) | C |
| `0x0072B0E0` | `g_SpeechTblPairs` | `864 × 8`-byte static `{ s32 soundId; s32 tblKey; }` pairing table (`0x0072B0E0..0x0072CBE0`; `run:2026-12-20-audio-live`) | C |
| `0x0072F878` | `g_MenuMusicTable` | `8 × 8`-byte Classic title/chat music playlist (`options.wav` first) | I |
| `0x0072F8B8` | `g_MenuMusicTableExp` | `8 × 8`-byte Expansion title/chat music playlist (`introedit.wav` first) | I |
| `0x007C88B8` | `g_LastNeutralFrame` | global client frame of last monster `Neutral`/`Init` voice | I |
| `0x007C88BC` | `g_LastMonVoiceFrame` | global client frame of last monster attack/hit/death/flee voice (`15`-tick gate) | I |
| `0x007C88C0` | `g_NextNeutralDelay` | randomized tick interval before next global monster `Neutral` voice | I |
| `0x007C89D0` | `g_MusicLevelEnterTick` | `g_SoundTick` snapshot on entering current `levelId` (`75`-tick music hysteresis; `run:2026-12-20-audio-live`) | C |
| `0x007C89D8` | `g_CurrentSongId` | currently selected `SoundEnviron.Song` ID (`run:2026-12-20-audio-live`) | C |
| `0x007C8C7C` | `g_LastEnvLevelId` | last `levelId` whose footstep materials were pinned by `SoundEnvTick` | I |
| `0x007C8C88` | `g_CurAmbId` | active ambient loop sound ID tracked by `SoundEnvTick` (`run:2026-12-20-audio-live`) | C |
| `0x007C8C90` | `g_CurEventId` | active ambient random-event sound ID tracked by `SoundEnvTick` (`run:2026-12-20-audio-live`) | C |

## Walkthrough

```mermaid
flowchart LR
  subgraph unit["Unit & gameplay triggers"]
    mode["Mode change -> UnitModeSoundDispatch (0x004CC5B0)"] --> ms["MonSounds: Attack/Weapon, Hit/Death, Skill1..4"]
    tick["Per-frame unit tick -> UnitNeutralAndObjTick / UnitFootstepTick"] --> fs["Neutral + Footsteps (FloorTileMaterial + Material 1)"]
    net["S2C 0x2C (0x0045E110) / C2S 0x3F (0x0054C070)"] --> evt["CltUnitPlaySoundEvent (0x004CBDE0) -> PlrVoiceEvent (0x004CB9C0)"]
    comb["Skills / Missiles / Items / States / UI"] --> play["SoundPlay (0x004B9A00)"]
    ms --> play
    fs --> play
    evt --> play
  end
  subgraph env["Environment & speech"]
    envt["SoundEnvTick (0x004E42E0): Ambience, Rain, EAX, Event RNG, Pin Material 1..2"] --> play
    must["MusicTick (0x004DCAA0): 75t hysteresis, Block 1..3 resume, Stingers"] --> play
    npc["NpcSpeechOpen / QuestSpeechOpen -> SpeechSoundFromTblKey (0x004E0650, 864 pairs)"] --> play
    greet["ClientNpcMenuOpen / Goodbye -> SoundVariantPick (0x004E0590, 29 NPC rows)"] --> play
  end
```

### 1. `MonSounds` cues, timers, and animation triggers

- [C] **Column reality in 1.14d (`tbl:MonSounds.txt:Id`, `tools/audio_survey.py`).** `MonSounds.txt` (`141` rows, `monsounds.bin` `141 × 0x94` B) has `41` columns: `Id`, `Attack1`/`Att1Del`/`Att1Prb`, `Weapon1`/`Wea1Del`/`Wea1Vol`, `Attack2`/`Att2Del`/`Att2Prb`, `Weapon2`/`Wea2Del`/`Wea2Vol`, `HitSound`/`HitDelay`, `DeathSound`/`DeaDelay`, `Skill1..4`, `Footstep`, `FootstepLayer`, `FsCnt`, `FsOff`, `FsPrb`, `Neutral`, `NeuTime`, `Init`, `Taunt`, `Flee`, `CvtMo1..3`, `CvtSk1..3`, `CvtTgt1..3`, `EOL`. There are **no** `Fidget`, `InitDelay`, `HitPrb`, `DeaPrb`, or `Fs1..4` columns in 1.14d (`785` non-blank sound cells, `100%` valid `Sounds.txt` indices).
- [I] **Row lookup priority (`fn:sub_004CA410_UnitGetMonSounds@0x004CA410`).** For a monster (`unit->type == 1`):
  1. If SuperUnique (`0x004AE3A0` non-zero), reads `SuperUniques.MonSound` (`+0x18`) and returns `MonSounds[id]` (`0x00656F90`).
  2. Else if Champion or Unique (`0x004AE360` or `0x004AE380`) and `MonStats.UMonSound` (`+0x16` `s16`) `> 0`, returns `MonSounds[UMonSound]`.
  3. Otherwise returns `MonSounds[MonStats.MonSound]` (`+0x14` `s16`, via `0x00656FC0`).
  - **Quirk (`fn:sub_004F4F40_MonSkillSoundById@0x004F4F40`):** when a monster skill handler queries a skill sound by skill ID (matching against `MonStats+0x170[0..7]` and reading `Skill1..4` for slots `0..3`), it looks up `MonStats.MonSound` (`+0x14`) directly, bypassing `SuperUniques.MonSound` and `MonStats.UMonSound`.
- [I] **Mode dispatcher and `CvtMo`/`CvtSk`/`CvtTgt` (`fn:sub_004CC5B0_UnitModeSoundDispatch@0x004CC5B0`).** Called on mode transitions from `0x00480E70`, `0x00461250`, and `0x004AFF60`:
  - **Monsters (`type == 1`):** sequentially checks the three convert triples `(CvtMo1 +0x7C, CvtSk1 +0x80, CvtTgt1 +0x7D)`, `(CvtMo2 +0x84, CvtSk2 +0x88, CvtTgt2 +0x85)`, `(CvtMo3 +0x8C, CvtSk3 +0x90, CvtTgt3 +0x8D)`. Each rule replaces `mode = CvtTgt` **only if `mode == CvtMo` AND `CvtSk < 0`** (`-1`, i.e., mode-only conversion; rules with a skill ID are not evaluated here). Then routes `mode`:
    - `0` (`DT`), `3` (`GH`), `13` (`KN` / `0xD`): `fn:sub_004CC410_UnitHitDeathSound@0x004CC410`.
    - `4` (`A1`), `5` (`A2`): `fn:sub_004CB6A0_UnitAttackSound@0x004CB6A0(useDelay = 1)` (also invoked with `useDelay = 0` from animation event callback `0x004C9DB0` on frame event `3`).
    - `8..11` (`S1..S4`): `fn:sub_004CB890_MonSkillSound@0x004CB890` (`+0x44`, `+0x48`, `+0x4C`, `+0x50`). Contains a hardcoded `25`-tick (`0x19`) per-unit cooldown (`unit+0x7C`) specifically when the resolved sound ID equals `0xA84` (`2 692`).
    - `12` (`SQ`): `fn:sub_004CB2C0_MonStopActiveSounds@0x004CB2C0` stops every active `MonSounds` sound on the unit.
  - **Players (`type == 0`):** modes `0, 4, 19` → `UnitHitDeathSound`; modes `7, 8` (plus `15` for class `4` Barbarian and `16` for class `6` Assassin) → `UnitAttackSound(1)` (weapon swing sound via `0x004CA4C0`/`0x004CA500` and table `0x00727ED8`); mode `9` (block) → `0x004CB860` (`0x004CA810`); mode `12` (kick/throw) → `SoundPlay` (delay `4` for Assassin class `6`, `0` otherwise).
- [C] **Attack & weapon cues (`fn:sub_004CB6A0_UnitAttackSound@0x004CB6A0`, `run:2026-12-20-audio-live` `AUMATK`: `5` attack + `5` weapon cues matched).** Mode `4` selects `Attack1`/`Att1Del`/`Att1Prb` (`+0x04/+0x08/+0x0C`) and `Weapon1`/`Wea1Del`/`Wea1Vol` (`+0x10/+0x14/+0x18`); mode `5` (else) selects `Attack2`..`Wea2Vol` (`+0x1C..+0x30`).
  - **Voice roll (`[I]` `AttPrb`/`15`-tick gate not separately perturbed):** if `AttPrb < 100`, requires `(u32)(clientFrame - g_LastMonVoiceFrame@0x007C88BC) >= 15` (`> 0x0E`) AND `!IsSpeechPlaying@0x004B9E90()`. If `ClientPlayerRange(100) < AttPrb`, fades out the unit's `Neutral` loop (`0x004CB220(unit, 1)` over `6` ticks), calls `SoundPlay(Attack, unit, useDelay ? AttDel : 0, 0, 0)`, and updates `unit+0x7C` and `g_LastMonVoiceFrame`.
  - **Weapon swing (`[C]` `5/5` live):** always plays `Weapon1/2` with animation-rate-adjusted delay `(WeaDel * 256 + 128) / max((u32)(u16)unit->animSpeed (+0x4C), 1)` and sets initial volume to `WeaVol` via `0x004B9B50`.
- [C] **Hit & death cues (`fn:sub_004CC410_UnitHitDeathSound@0x004CC410`, `run:2026-12-20-audio-live` `AUMHD`: `1` hit + `4` death matched against `MonSounds`; `[I]` for `hitClass` impact SFX, frozen/shatter suppression, `0x2E9` double follow-up, and player hurt/death):**
  - Skips monsters carrying state `0x92` (`146`). Calls `fn:sub_004CA560_UnitHitClassSounds@0x004CA560(mode, &baseSfx, &elemSfx)`, which decodes `unit+0xB0` (`hitClass`: low nibble `1..12` = physical impact, high nibble `0x10..0xB0` = elemental/special impact) and queues both sounds (setting local player impact volume if `unit == g_ClientPlayer`).
  - On monster death (`mode == 0`), calls `MonStopActiveSounds@0x004CB2C0` and unpins the monster's cached sounds via `fn:sub_004CC160_UnitSoundPinToggle@0x004CC160`.
  - Suppresses vocal hurt/death if frozen (state `1`) or `hitClass & 0xF0 == 0xA0` (shatter).
  - For monsters: `mode ∈ {3, 13}` (gethit) requires `!IsSpeechPlaying@0x004B9E90()` and queues `HitSound` (`+0x34`) with `HitDelay` (`+0x38`); death queues `DeathSound` (`+0x3C`) with `DeaDelay` (`+0x40`). Special case: `DeathSound == 0x2E9` (`745`) additionally queues two follow-up sounds at delays `0x6A` (`106`) and `0xC1` (`193`) ticks.
  - For players: looks up `data:g_PlayerVoiceTable@0x0072A008[classId]` via `0x004CA3E0` (`entry[0]` = hurt with delay `2` if `!IsSpeechPlaying`; `entry[1]` = death with delay `1`).
- [I] **`Neutral`, `Init`, `Taunt`, and `Flee` (`fn:sub_004CB460_UnitNeutralAndObjTick@0x004CB460`, `fn:sub_004CC380_MonInitSound@0x004CC380`, `fn:sub_004CBDE0_CltUnitPlaySoundEvent@0x004CBDE0`, `fn:sub_004CB950_MonFleeSound@0x004CB950`):**
  - **`Neutral` (`fn:sub_004CB460_UnitNeutralAndObjTick@0x004CB460`, called per frame from `0x004B13A0`):** eligible for monsters in modes `1, 2, 15` (plus mode `8` for baseId `0x6E` Vulture Demon, mode `11` for `0x88` Willowisp). Fires `Neutral` (`+0x68`) when: not already playing on the unit (`0x004CA900 == 0`), `(u32)(frame - g_LastNeutralFrame@0x007C88B8) >= g_NextNeutralDelay@0x007C88C0`, both per-unit voice/neutral timers (`0x004CAB30`, `0x004CAB90`) `>= NeuTime` (`+0x6C`), outside town (`0x0061AB00 == 0`), within `700` px (`distSq < 490 000.0`, `0x004B9E10`), and `ClientPlayerRange(...) == 0`; updates `g_LastNeutralFrame`, unit neutral timer, and re-rolls `g_NextNeutralDelay = ClientPlayerRangeLoHi(...)`. The same function drives object (`type == 2`) ambient loops and mode-transition sounds from table `0x007295F8` (`classId <= 0x23C`) via `0x004CB3E0`/`0x004CB380`.
  - **`Init` (`fn:sub_004CC380_MonInitSound@0x004CC380`, called on client spawn from `0x00466360`):** if `Init` (`+0x70`) `!= 0`, unit is alive (`0x00464820 == 0`), and its neutral timer (`0x004CAB90`) is `0`, plays `Init` and updates `g_LastNeutralFrame` and `g_NextNeutralDelay`; else if initial mode `== 8`, calls `MonSkillSound`.
  - **`Taunt` (`+0x74`):** triggered by S2C `0x2C` event `0x10` in `fn:sub_004CBDE0_CltUnitPlaySoundEvent@0x004CBDE0` (`0x004CC014`).
  - **`Flee` (`+0x78`):** triggered by S2C `0x2C` event `0x11` → `fn:sub_004CB950_MonFleeSound@0x004CB950`, gated by `4`-tick (`> 3`) cooldown on `g_LastMonVoiceFrame@0x007C88BC`, queued with delay `6 + ClientPlayerRange(3)`.
- [I] **Footsteps and `FloorTileMaterial` (`fn:sub_004CAF60_UnitFootstepTick@0x004CAF60`).** Called per frame from `0x004B13A0` (monsters in modes `2`/`15`, plus `1` for class `0x0F` and `8` for class `0x6E`) and `0x00463390` (walking/running players):
  - **Cadence & debounce:** for players, `FsCnt = 2`, `FsOff = 0`, `FsPrb = 100`; for monsters, read from `MonSounds` (`+0x5C`, `+0x60`, `+0x64`). Computes `period = totalFrames (+0x48) / FsCnt` and debounces against `unit+0x84` by `>= (2 * totalFrames) / (3 * FsCnt * animSpeed)` ticks. Fires when `fn:sub_004E4180_CircularDist@0x004E4180(curFrame, FsOff, period)` is strictly smaller than at both `curFrame - animSpeed` and `curFrame + animSpeed`.
  - **Material lookup (`fn:sub_004CADB0_UnitFloorMaterial@0x004CADB0`):** starts from `SoundEnviron.Material 1` (`+0x1C`, falling back to `1` if not in `1..6`), then queries the DT1 floor tile `flags16 (+0x06)` at the unit's subtile through `fn:sub_004CAD60_FloorTileMaterial@0x004CAD60` (`[C]` I/O map in [client/0007](0007-isometric-projection-and-draw-order.md): `0x20 → 1` dirt, `0x08 → 2` wood, `0x10 → 3` stone, `0x40 → 4` shallow water, `0x80 → 6` mud/wet, `0x400 → 5` snow).
  - **[C] Slot formula (`fn:sub_004CAEB0_UnitFootstepSoundSlot@0x004CAEB0`, `400/400` live `AUFSTEP` across materials `1..3` and walk/run in `run:2026-12-20-audio-live`, `fstep_no_run24` fails `69`; materials `4..6` remain `[I]`):** `base` is `g_PlayerVoiceTable[classId][+0x28]` (`2 720` light / `2 768` medium / `2 816` heavy) for players or `MonSounds.Footstep` (`+0x54`) for monsters. Adds `4 * (material - 1)` when `material ∈ [2..6]`, plus `24` (`0x18`) if running (player mode `3` or monster mode `15`).
  - **Volume & `FootstepLayer`:** starts at `255` for `g_ClientPlayer` and `200` (`0xC8`) for other units, scaled by `(vol * 160) / 255` when elapsed ticks exceed `1.5×` the previous step interval. Then if `MonSounds.FootstepLayer` (`+0x58`) `!= 0` and `ClientPlayerRange(100) < FsPrb`, plays `FootstepLayer`.

### 2. `SoundEnviron` ambience, rain, EAX, music, stingers, and menu playlist

- [C] **`fn:sub_004E42E0_SoundEnvTick@0x004E42E0` (first step of `ClientSoundTick@0x00482C20`; ambient switches, footstep pinning, and `10/10` ambient-event client-seed RNG verified live in `run:2026-12-20-audio-live`, `env_evt_wrong_lo` fails `8`; `[I]` for `250`-tick day↔night crossfade, rain loop `64`, and EAX):**
  - Resolves `levelId = SoundGetPlayerLevelId@0x00481780()`, `envId = SoundGetPlayerSoundEnv@0x004817A0()` (`Levels.SoundEnv` `+0x21C`), `env = SoundEnvGetRow@0x00481920(envId)`, and `tod = TimeOfDayPhase(g_ClientAct)` (`0x0061C220`).
  - **Day vs night selection:** `tod ∈ {1, 2, 3}` (`(u32)(tod - 1) < 3`) chooses `Day Ambience` (`+0x04`) and `Day Event` (`+0x0C`); all other phases (`0`, `4`, …) choose `Night Ambience` (`+0x08`) and `Night Event` (`+0x10`).
  - **Ambient loop switch (`g_CurAmbId@0x007C8C88`):**
    - If `newAmb != g_CurAmbId` and the pair `{newAmb, g_CurAmbId}` equals `{env->DayAmbience, env->NightAmbience}` (same-zone day↔night transition), fades out the old loop over `250` ticks (`0xFA`, `fn:sub_004B9EF0_SoundFade@0x004B9EF0`), starts `newAmb` at volume `0`, and fades it in over `250` ticks.
    - Otherwise (level/environment change), stops all ambient loops (`52..71`, `0x34..0x47`, `0x004BA950`) and ambient one-shot events (`72..201`, `0x48..0xC9`, `0x004BA9D0`) outside the new target pair, then starts `newAmb` cleanly.
  - **Rain loop (`soundId = 64 = 0x40` `scene_rain`):** checks `IsRaining@0x00473C40` and `GetRainIntensity@0x00473C80`, starting handle `0x007C8C84` when intensity `> 0` and slewing its volume by `±6`/tick toward the target intensity, stopping it when volume hits `0` or rain ends.
  - **EAX hardware environment:** calls `fn:sub_004DF6C0_SoundSetEaxEnv@0x004DF6C0(envId)`, which submits `SoundEnviron+0x24..0x54` (`EAX Environ` through `EAX Air Absorb`) to the DirectSound/EAX listener when `g_SoundMode == 2`.
  - **Random ambient events (`g_CurEventId@0x007C8C90`, exact client-seed RNG draw order):**
    - When `eventSound != g_CurEventId`:
      1. `delay = env->EventDelay (+0x14) + ClientPlayerRangeSym(EventDelay / 3)` (draw 1);
      2. `lastTick = soundTick - ClientPlayerRange(delay)` (draw 2); `g_CurEventId = eventSound`.
    - When `(u32)(soundTick - lastTick) >= delay` and `SoundPlay(eventSound, NULL, 0, 0, 0)` returns a handle:
      1. `sign = ClientPlayerRange(2) ? +1 : -1` (draw 1);
      2. `x = sign * ClientPlayerRangeLoHi(450, 750)` (draw 2);
      3. `y = ClientPlayerRangeSym(100)` (draw 3);
      4. `SoundSetPosByHandle(h, x, y, 0)` (`0x004B99A0`);
      5. `delay = EventDelay + ClientPlayerRangeSym(EventDelay / 3)` (draw 4).
  - **Footstep cache pinning on level transition (`levelId != g_LastEnvLevelId@0x007C8C7C`):** clears pin refcounts across all footstep groups `0xAA0..0xB3C` (`2 720..2 876`, step `4`) via `SoundGroupPinClear@0x00482370`, then calls `fn:sub_004E4240_PinFootstepMaterial@0x004E4240` for `Material 1` (`+0x1C`) and `Material 2` (`+0x20`) whenever non-zero (pinning `6` groups per material: light/medium/heavy × walk/run).
- [C] **`fn:sub_004DCAA0_MusicTick@0x004DCAA0` & `[I]` `fn:sub_004DCA30_MusicReset@0x004DCA30` (`4` songs, two exact `75`-tick hysteresis switches `hyst_deltas = [75, 75]`, and `54/54` `Block 1..3` resume updates verified live in `run:2026-12-20-audio-live`, `mus_blk_drop_b1` fails `54`; `[I]` for stingers and `AreaEnterVoiceCheck`):**
  - **Zone hysteresis:** when `levelId != g_MusicLastLevelId@0x007C89DC`, records `g_MusicLevelEnterTick@0x007C89D0 = soundTick`. Reads `song = env->Song (+0x00)` (zeroed if outside `[g_MinSongId, g_MaxSongId]`). Updates `g_CurrentSongId@0x007C89D8 = song` only if `soundTick - g_MusicLevelEnterTick > 74` (`0x4A`, i.e., `75` ticks = `3.0` s at `25` fps), OR music/SFX slider is muted (`g_SoundSfxVol == 0 || g_SoundMusicVol == 0`), OR `g_CurrentSongId == 0`.
  - **Quest/boss stingers (`fn:sub_004DCD40_MusicStingerStart@0x004DCD40`, `fn:sub_004DCE10_MusicStingerUpdate@0x004DCE10`):** called by `PlrVoiceEvent@0x004CB9C0` for `11` quest event IDs (`0x21, 0x22, 0x23, 0x25, 0x32, 0x34, 0x42, 0x4B, 0x50, 0x52, 0x53`). Saves the current song's resume offset to `Block[param_2]` (or `0` when `param_2 == 0`), stops current music (`0x004BA8F0`), sets `g_StingerActive@0x007C89E4 = 1`, queues the stinger after `delay1` frames, queues the paired hero voice line after `delay2` frames (if player alive), and holds normal music suppressed until `duration` frames elapse (`0x004DCE10`, driven by S2C `0x2C` event `0x5C`, can reschedule the follow-up voice and extend suppression by `+50` frames).
  - **`Block 1..3` resume offsets:** every `125` ticks (`> 0x7D` past `0x007C89E0`) while the active song is playing, reads its stream position `pos = SoundHandleGetPos@0x004B9D50()` → `SoundBufGetPos@0x005159B0()` (`bytePos >> 2`, stereo 16-bit sample frames) and advances `g_MusicResumeOffsets[song - g_MinSongId]` to the next `Block` boundary: `0 <= pos < Block1 → Block1`, `Block1 <= pos < Block2 → Block2`, `Block2 <= pos < Block3 → Block3`, else `0`. When starting a song, passes `startOffset = g_MusicResumeOffsets[song - g_MinSongId]` and sets `flags = 2` (skip `Fade In`) iff no music was playing (`0x004B9C60 == 0`) and `startOffset == 0`.
  - **One-time area-entry hero voice (`fn:sub_004CC270_AreaEnterVoiceCheck@0x004CC270`):** called once per level change after `62` ticks (`soundTick - g_MusicLevelEnterTick > 0x3D`). Checks the visited-level array at `0x007C78B8[levelId]` and scans pointer table `0x0072A2C4..0x0072A310` (groups of up to `10` level IDs sharing one voice trigger, optional quest predicate at `+0x28`), marking all levels in the matched group visited and invoking `PlrVoiceEvent` if `>= 63` ticks (`> 0x3E`) elapsed since `player+0x7C` and no speech is playing (`0x004B9C20 == 0`).
- [I] **Title and Battle.net chat music playlist (`fn:sub_00514710_MenuMusicUpdate@0x00514710`).** Streams directly from two `8`-entry (`stride 8`, `{ const char *path; u32 played; }`) static tables selected by `0x00513AE0` (Expansion vs Classic):
  - `data:g_MenuMusicTable@0x0072F878` (Classic, `8` tracks): `data\global\music\common\options.wav`, `act1\caves.wav`, `act1\monastery.wav`, `act1\crypt.wav`, `act2\harem.wav`, `act2\tombs.wav`, `act3\spider.wav`, `act3\kurastsewer.wav`.
  - `data:g_MenuMusicTableExp@0x0072F8B8` (Expansion, `8` tracks): **`data\global\music\introedit.wav`**, `act5\icecaves.wav`, `act5\xtemple.wav`, `act2\desert.wav`, `act2\sewer.wav`, `act3\kurast.wav`, `act3\kurastsewer.wav`, `act4\diablo.wav`. This accounts for the single `d2xmusic.mpq` `.wav` (`introedit.wav`) not referenced by `Sounds.txt` in Phase 1 (`tools/audio_survey.py`).

### 3. Network (`0x2C`, `0x3F`) and gameplay sound triggers

- [I] **S2C `0x2C` (`fn:sub_0045E110_CltPkt2CPlaySound@0x0045E110` `[C]` in `net/0002` → `fn:sub_004CBDE0_CltUnitPlaySoundEvent@0x004CBDE0`):** `8`-byte packet (`+1 u8 unitType`, `+2 u32 guid`, `+6 u16 eventId`). `CltUnitPlaySoundEvent` looks up the client unit (`0x00463990`) and switches on `eventId`:
  - `0x0A`: plays sound with explicit volume (`0x004B9B50`).
  - `0x0C`: refreshes aura/skill stat timer (`0x00625D00`, `0x15E`) and plays `Skills.stsound` (`+0xFC`) if `> 0`.
  - `0x0D..0x0F`: direct `SoundPlay` (`0x0F` restricted to Rogue merc `classId == 0x10F`).
  - `0x10`: `MonSounds.Taunt` (`+0x74`, monster units only).
  - `0x11`: `fn:sub_004CB950_MonFleeSound@0x004CB950` (`MonSounds.Flee`).
  - `0x12`: town NPC ambient chatter — calls `SoundVariantPick(unit, mode = 1)` and plays on `g_ClientPlayer` with `flags = 1` (loop/stream flag path).
  - `0x54..0x57`: hireling responses (branching on Rogue `classId == 0x10F` vs non-Rogue mercs, sound IDs `0x1204..0x1211`), followed by CJK caption check `VoiceCaptionShow@0x004A0200`.
  - `0x5A`, `0x5B`, `0x5D`: scripted event sounds (`0x5B` played on `g_ClientPlayer`); `0x5C`: `MusicStingerUpdate@0x004DCE10`.
  - Any other event on a player unit (`*unit == 0`) falls through to `fn:sub_004CB9C0_PlrVoiceEvent@0x004CB9C0`:
    - Reads per-class struct `data:g_PlayerVoiceTable@0x0072A008[classId]` (`7` classes: Ama `0x00727EAC`, Sor `0x00729F84`, Nec `0x00729F2C`, Pal `0x00729F58`, Bar `0x00729F00`, Dru `0x00729FDC`, Asn `0x00729FB0`). Skips local player when `0x00463DF0 != 0`.
    - **[C] Numpad phrases `0x19..0x20` (`8` IDs, `10/10` live `AUVOICE` in `run:2026-12-20-audio-live`):** if `!IsSpeechPlaying@0x004B9E90()`, plays `classStruct[+0x20] + 2 * (eventId - 0x19)` (stepping by `2` because each phrase has a `Group Size = 2` pair in `Sounds.txt`).
    - **Quest/area voice lines `0x21..0x53` (`51` IDs):** computes `sid = classStruct[+0x24] + (eventId - 0x21)`. The `11` boss/quest milestones invoke `MusicStingerStart@0x004DCD40`; the rest queue `SoundPlay` (delay `0` for `0x26, 0x28..0x2C, 0x2E, 0x2F, 0x37, 0x38`, delay `12` (`0x0C`) for others), mark speech active (`0x004B9CA0`), and call `VoiceCaptionShow@0x004A0200`.
    - **Refusal lines `0x13..0x18` (`6` IDs):** maps to `classStruct` offsets `+0x08, +0x18, +0x0C, +0x10, +0x14, +0x1C` ("I can't carry any more", "Not enough mana", etc.), requires `!IsSpeechPlaying`, and enforces a `75`-tick (`0x4B`) cooldown (`0x007C88C4` / `0x007C88C8`) against repeating the same refusal ID.
- [C] **C2S `0x3F` (numpad voice phrases, `fn:sub_00468F80_HotkeyVoice0@0x00468F80`..`0x00468FF0` → `fn:sub_0054C070_Pkt3FSoundPhrase@0x0054C070`, `10/10` live `AUPKT3F` in `run:2026-12-20-audio-live`):** `8` identical `16`-byte client hotkey thunks (`0x00468F80`, `0x00468F90`, …, `0x00468FF0`: `mov edx, 0x19..0x20; mov cl, 0x3F; jmp 0x004785B0`) send the `3`-byte packet `0x3F <u16 id>`. On the server, `Pkt3FSoundPhrase@0x0054C070` validates `0x19 <= id <= 0x20` and `!(player->dwFlags1 & 0x400)` (`0x00553380`), writes `player+0x6E = id`, and sets `dwFlags1 |= 0x400`, which triggers the server update loop to broadcast S2C `0x2C`. `[I]` `!`-prefixed overhead chat goes through C2S `0x14` (`0x00549F90`), not `0x3F`.
- [I] **Skill, missile, item, state, and UI hooks (`fn:sub_004B9A00_SoundPlay@0x004B9A00`):**
  - **Skills:** `fn:sub_004C6140_CltSkillStart@0x004C6140` plays `Skills.stsound` (`+0xFC`, overridden by `ItemCastSound` `+0x122` when `param_1 != -1`, delayed by `swingFrame - 3` if flag byte `+0x05 & 0x20`), weapon swing if `+0x05 & 0x40`, and `Skills.stsoundclass` (`+0xFE`) only when the player's class matches `Skills.charclass` (`+0x0C`). `fn:sub_004C6680_CltSkillDo@0x004C6680` (and `CltSkillPrgSingle@0x004C6930` / `CltSkillPrgFinisher@0x004C6AC0`) play `Skills.dosound` (`+0x100`) and, on a valid target, `Skills.tgtsound` (`+0x10A`).
  - **Missiles:** `fn:sub_004CD540_ClientMissileCreate@0x004CD540` plays `Missiles.TravelSound` (`+0x12` `s16`, when `>= 0`); `fn:sub_004D2D70_CltMissileHit@0x004D2D70` plays `Missiles.HitSound` (`+0x14` `s16`, when `>= 0`) and stops `TravelSound` on the missile (`0x004BA790`) when `TravelSound >= 0` and playing.
  - **Items:** ground drop (`fn:sub_004C18B0_ItemDropGroundSound@0x004C18B0`) plays `0xD8` (`216`, `item_flippy`) immediately plus `fn:sub_004C16D0_ItemGetDropSoundAndFrame@0x004C16D0` (`Items.dropsound` `+0x124`, Unique `+0x84`, Set `+0x82`) delayed by `dropsfxframe` (`+0x128`, default `12` ticks) at volume `180` (`0xB4`). Cursor-place/equip uses `fn:sub_004C1D60_ItemGetDropSound@0x004C1D60`. Item consumption uses `fn:sub_004C17F0_ItemGetUseSound@0x004C17F0` (`Items.usesound` `+0x126`, Unique `+0x86`, Set `+0x84`) — **quirk:** each tier guards its `usesound` read with `dropsound > 0` (`+0x124`, Unique `+0x84`, Set `+0x82`), so an item row with `dropsound <= 0` returns `0` even if `usesound > 0`.
  - **States & UI:** `fn:sub_004D9B20_StateAddClient@0x004D9B20` plays `States.onsound` (`+0x26`); `fn:sub_004D9C30_StateRemoveClient@0x004D9C30` plays `States.offsound` (`+0x28`). UI clicks/cursor sounds (`1..15`, exempt from menu ducking per [client/0013](0013-sound-engine-and-spatial.md)) call `SoundPlay(id, NULL, 0, 0, 0)` directly.

### 4. NPC speech: greeting/goodbye/ambient, scrolling `.tbl` dialogue, and dead `a1npc..a5npc.txt`

- [C] **Town NPC greeting, ambient chatter, and goodbye (`fn:sub_004E0590_SoundVariantPick@0x004E0590`, `27/27` emulated cases, `run:2026-12-20-audio-emu`).** Called from `fn:sub_004B66B0_ClientNpcMenuOpen@0x004B66B0` (mode `0` greeting), `fn:sub_004CBDE0_CltUnitPlaySoundEvent@0x004CBDE0` case `0x12` (mode `1` ambient), and `fn:sub_004B4FD0_NpcInteractGoodbye@0x004B4FD0` (mode `2` goodbye):
  1. `fn:sub_004E0370_NpcSpeechEntryGet@0x004E0370` maps `35` town NPC monster class IDs through a switch/jump table (`0x004E04E0..0x004E058F`) to `29` `0x18`-byte structs at `data:g_NpcSpeechTable@0x0072AE28..0x0072B0E0`: `{ s32 greet1; s32 greet2; s32 todBase; s32 goodbye; s32 lastPicked; u32 lastTick; }`. Returns `0` for any other NPC class ID.
  2. **Mode `2` (goodbye):** returns `entry->goodbye` (`+0x0C`) immediately (no RNG draw, no `lastPicked` update).
  3. **Modes `0` and `1`:** reads `tod = TimeOfDayPhase(g_ClientAct)` (`0x0061C220`). Loops up to `20` (`0x14`) attempts:
     - Starts with `sid = entry->greet1` (`+0x00`).
     - In mode `0`, if `ClientPlayerRange(2) == 0`, sets `sid = entry->greet2` (`+0x04`).
     - If `ClientPlayerRange(3) == 0` OR `sid == 0`: if `entry->todBase != 0`, sets `sid = entry->todBase + todOff` where `todOff = 0` for `tod == 1` (morning), `1` for `tod ∈ {2, 3}` (day/afternoon), `2` for all other phases (night). (Verified by `var_tod_swap` negative control: `4` mismatches.)
     - Runs `pick = SoundGroupPick(sid)`.
     - Stops as soon as `pick != entry->lastPicked` (`+0x10`) or after `20` tries; stores `entry->lastPicked = pick` and returns `pick`. (Verified by `var_no_retry` negative control: `1` mismatch.)
- [C] **Scrolling gossip/quest dialogue `.tbl` ↔ `Sounds.txt` pairing (`fn:sub_004E0650_SpeechSoundFromTblKey@0x004E0650`, `7/7` emulated cases, `run:2026-12-20-audio-emu`).**
  - Both `fn:sub_004A10E0_NpcSpeechOpen@0x004A10E0` (NPC talk/gossip) and `fn:sub_004A1320_QuestSpeechOpen@0x004A1320` (quest-log replay) take a `u16` `.tbl` string index (`tblKey`):
    1. Fade out any previous speech (`0x004B9EF0(0, 4)` over `4` ticks), fetch the localized text via `STRTABLE_GetByIndex(tblKey)` → `0x004A05E0` → `0x004A0320` (line `0` optionally encodes an integer scroll rate, default `8`; scrolled by `(elapsedMs >> 2) * scrollRate` at `0x4800` per line in `0x0049D5A0`).
    2. Call `fn:sub_004E0650_SpeechSoundFromTblKey@0x004E0650(tblKey)`: if `data:g_SpeechEnabled@0x0072AE24 == 0`, returns `0` (`speech_ignore_en` negative control fails `1`); otherwise linearly scans the **`864`-entry static table `data:g_SpeechTblPairs@0x0072B0E0..0x0072CBE0`** (`struct { s32 soundId; s32 tblKey; }`, first `(3488, 14)`, last `(4611, 20175)`) and returns the matching `soundId` (or `0` if not present).
    3. `[C]` When `soundId != 0`, `NpcSpeechOpen` queues `SoundPlay(soundId, g_ClientPlayer, delay = 5, 0, 0)` (observed live for Warriv `4336` and Akara `3500` in `AUPLAY`, `run:2026-12-20-audio-live`). `[I]` The dialogue tick (`0x004A0770`) keeps the box open until **both** the audio handle finishes (or `g_SoundSfxVol == 0`) and text scrolling completes.
- [I] **CJK voice captions (`fn:sub_004A0200_VoiceCaptionShow@0x004A0200`).** For `LNG_GetLanguageIndex() ∈ {6, 7, 9}` (Japanese / Korean / Chinese) and `soundId ∈ [2 934, 4 656]`, scans `PTR_DAT_00722F1C[classId]` (`74` `{ u16 soundId; u16 tblKey; }` pairs per player class) or `0x00723750` (`6` monster pairs) to display a localized caption overlay (`0x0049F410`).
- [I] **`a1npc.txt`..`a5npc.txt` confirmed dead.** String scan of `Game.exe` (`0` matches for `a1npc`..`a5npc` or `local\docs`, matching [data/0006](../data/0006-loaded-tables-and-bundles.md)) and the static `864`-entry table at `data:g_SpeechTblPairs@0x0072B0E0` confirm that `a1npc.txt`..`a5npc.txt` are unused authoring artefacts completely superseded by `g_SpeechTblPairs` + `.tbl` string indices.

### 5. Act-transition `.bik` cinematic filename dispatch (boundary note)

- [I] **`fn:sub_00482EF0_PlayCinematic@0x00482EF0` and `data:g_CinematicTable@0x00721D94` (`8` entries, `12` B each starting at `0x00721D98`):**
  - Before video playback, stops active in-game audio (`0x00481830`), resets music (`fn:sub_004DCA30_MusicReset@0x004DCA30`), closes game MPQs (`0x004FAD70`), and opens `d2video.mpq` (`isExp = 0`) or `d2Xvideo.mpq` (`isExp = 1`, for indices `6` and `7`, and chained after index `5` when `0x007BC9D8 != 0`) via `MPQ_OpenVideoArchives`.
  - Resolves the `.bik` path from `{ u32 id; const char *fmt; u8 localized; u8 hasSizeFmt; u16 pad; }`:
    - `[0]` `d2_promo.bik` (`DATA\GLOBAL\video\`, unlocalized, no `%s`)
    - `[1]` `d2intro%s.bik`
    - `[2]` `ACT02START%s.BIK`
    - `[3]` `ACT03START%s.BIK`
    - `[4]` `ACT04START%s.BIK`
    - `[5]` `ACT04END%s.BIK`
    - `[6]` `D2X_INTRO_%s.BIK`
    - `[7]` `D2X_OUT_%s.BIK`
  - Entries `1..7` have `localized = 1` (`DATA\LOCAL\video\<lang>\` via `0x00482E30`) and `hasSizeFmt = 1` (`%s` = `"640x146"` when `0x007BC9D6 == 0`, `"640x292"` otherwise). Passes the resolved path to the Bink playback boundary `0x004F5D90` (out of scope per ADR-0041) and reopens game archives (`MPQ_OpenGameArchives`) on return.

## Evidence

- `Game.exe` (1.14d, sha256 `ab2d14e6…`): disassembly and decompilation of `0x00468F80..0x00468FF0`, `0x00482EF0`, `0x004A0200`, `0x004A10E0`, `0x004A1320`, `0x004B4FD0`, `0x004B66B0`, `0x004C16D0..0x004C1D60`, `0x004C6140`, `0x004C6680`, `0x004CA410..0x004CC5B0`, `0x004CD540`, `0x004D2D70`, `0x004D9B20`, `0x004D9C30`, `0x004DCA30..0x004DCE10`, `0x004DF6C0`, `0x004E0370..0x004E0650`, `0x004E4180..0x004E42E0`, `0x004F4F40`, `0x00514710`, `0x0054C070`, and static tables `0x00721D94`, `0x0072A008`, `0x0072AE24..0x0072CBE0`, `0x0072F878..0x0072F8F7`.
- `run:2026-12-20-audio-emu` in [`experiments.md`](experiments.md) (`tools/audio_model.py`, `variant_pick` `27/27`, `speech_tbl` `7/7`, `0` mismatches, `0` untraced reads/writes, `var_no_retry` / `var_tod_swap` / `speech_ignore_en` negative controls PASS).
- `run:2026-12-20-audio-live` in [`experiments.md`](experiments.md) (`tools/audio_model.py check-live`, `11 111/11 111` across `18` families, `0` mismatches, `16/16` live negative controls PASS, covering live `MonSounds`, footsteps, `SoundEnviron`, `MusicTick` `75`-tick hysteresis & `Block 1..3`, C2S `0x3F` → S2C `0x2C` → `PlrVoiceEvent`, `SoundVariantPick` modes `0`/`1`, and `SpeechSoundFromTblKey`).
- `tools/audio_survey.py` and `tools/gate/baselines/audio.txt` (Plan 0081 Phase 1 row/column/resolution counts).

## Open questions

- **Phase 3 (`--sound` harness):** **answered `[C]`** by `run:2026-12-20-audio-live` for town NPC greetings/gossip, `SoundEnviron` transitions & event RNG, `MusicTick` `75`-tick hysteresis & `Block 1..3` resume offsets, monster `Attack`/`Weapon`/`Hit`/`Death`/`Neutral` + footsteps (materials `1..3`), and C2S `0x3F` → S2C `0x2C` numpad voice playback (`0` mismatches). Remaining unexercised branches (day↔night crossfade, rain, EAX, stingers, `AreaEnterVoiceCheck`, mode `2` goodbye live, `CvtMo`, `Skill1..4`, materials `4..6`, skill/missile/item/state hooks, `.bik`) stay `[I]`.
- **Unmapped `MonSounds` / object tables:** the full per-class object sound table at `0x007295F8` (`573` slots) and area-entry table `0x0072A2C4..0x0072A310` can be extracted as data-table appendices if needed by Phase 4 (`client/audio.md`).
