# ADR-0041 — Audio dispatch, music, NPC speech and bitmap fonts enter scope

> **Status:** accepted (owner, 2026-12-20, with the approval of plans 0074–0081)
> **Date:** 2026-12-20
> **Amends:** [ADR-0002](0002-scope-creation-paths-and-enablers.md), [ADR-0005](0005-presentation-formats-tools-only.md) and [ADR-0014](0014-scope-game-simulation.md) (each excluded sound, music, speech and fonts)
> **Related plan(s):** [0077-bitmap-fonts-and-text-layout](../plans/done/0077-bitmap-fonts-and-text-layout.md), [0081-audio-music-and-npc-speech](../plans/done/0081-audio-music-and-npc-speech.md)

## Context

In [`docs/formats/README.md`](../formats/README.md) and [`docs/formats/mpq.md`](../formats/mpq.md), two complete media families shipped in the 1.14 archives remain marked out of scope:

1. **Bitmap fonts and glyph metrics:** 16 `.tbl` metric files and `default.map` under `data/local/font/latin/`, paired with 14 `.dc6` glyph atlases under `data/local/font/`. [`tbl.md`](../formats/tbl.md) explicitly stops short of font metric `.tbl` files, and `UNICODE_LoadFontMap` (`fn:UNICODE_LoadFontMap@0x00527790`) is only partially traced from string loading. Without font metrics, colour-escape parsing (`ÿc`) and word-wrap rules, client tooltip and panel layout ([plan 0080](../plans/done/0080-client-ui-tooltips-automap-prediction.md)) cannot compute exact line widths or box sizes.
2. **Audio, music and NPC speech:** 579 `.wav` files in `workspace/merged/`, five unmerged audio archives in `workspace/mpq/` (`d2sfx` 2 328 entries, `d2speech` 1 565, `d2music` 41, `d2xmusic` 10, `d2xtalk` 476), three excel tables (`Sounds`, `MonSounds`, `SoundEnviron`), and the runtime sound subsystem (`fn:sub_00481950_SoundTablesLoad@0x00481950`, `data:g_SoundsTable@0x007BC9A0`, `fn:sub_004B9A00_SoundPlay@0x004B9A00`, `fn:sub_004E42E0_SoundEnvTick@0x004E42E0`) already located during [`archaeology/0003`](../findings/archaeology/0003-sound-draws.md). Notably, `sounds.bin` stores only 2 bytes per row while `Sounds.txt` has 4 699 multi-column rows, meaning the client's sound metadata path in `Game.exe` has never been specified.

Video cutscenes (`d2video.mpq` 16 entries, `d2xvideo.mpq` 4 entries) are self-contained Bink/Smacker streams triggered only at act transitions and carry no interactive game logic.

## Decision

**Bitmap font metrics/text layout** and **audio, music and NPC speech dispatch** enter scope under the **Client** band of the research map, specified to the **engine boundary**:

1. **Bitmap fonts and text layout** ([plan 0077](../plans/done/0077-bitmap-fonts-and-text-layout.md), format doc `docs/formats/font-tbl.md` and spec row `client/fonts`): byte-exact format documentation and `tools/font_tbl.py` survey over all 16 font `.tbl` files, `default.map` and the 14 font `.dc6` atlases; runtime codepoint-to-glyph mapping, `ÿc` colour-code state machine, per-glyph width/height/kerning calculation, and line-wrapping, centering and clipping rules.
2. **Audio, music and NPC speech** ([plan 0081](../plans/done/0081-audio-music-and-npc-speech.md), spec row `client/audio`): hashed file-kind and path inventory check over the five audio MPQs (no `.wav` or game data in git); how `Game.exe` loads and indexes sound metadata (`data:g_SoundsTable@0x007BC9A0`, `sounds.bin`, `MonSounds`, `SoundEnviron.txt`); group variant picking (`fn:sub_00482680_SoundGroupPick@0x00482680`, `fn:sub_004E0590_SoundVariantPick@0x004E0590`) on the client sound seed; 2D distance attenuation, stereo pan, channel priority/eviction and cooldown timers; unit animation, skill, missile, combat, UI and S2C `0x2C` (`fn:sub_0045E110_CltPkt2CPlaySound@0x0045E110`) sound triggers; `SoundEnviron` ambient loops and act/zone music transitions; and NPC greeting/quest speech selection paired with scrolling dialogue `.tbl` text.

Out of scope stay **OS audio driver backends** (DirectSound buffer mixing, waveOut, hardware 3D audio APIs), **`.wav` PCM/ADPCM waveform compression internals** (standard RIFF WAVE containers played by any audio library), and **video container codecs** (`d2video.mpq` / `d2xvideo.mpq`, noted only by filename trigger at act transitions if met). Evidence follows [ADR-0001](0001-target-toolchain-evidence-sources.md): `[C]` requires byte-complete format surveys over every shipped file, p-code emulation ([ADR-0015](0015-emulated-reproduction.md)), or `--sound` gdb logging (`run:2026-11-04-sound-pair` method, [ADR-0003](0003-runtime-experiments.md)).

## Consequences

### Positive

- Closes the remaining undescribed `.tbl`, `.map` and `.wav` / audio-MPQ coverage gaps in [`docs/formats/README.md`](../formats/README.md) and [`docs/formats/mpq.md`](../formats/mpq.md).
- Gives [plan 0080](../plans/done/0080-client-ui-tooltips-automap-prediction.md) exact pixel-width and line-wrap primitives so tooltip and UI layout claims are arithmetic rather than approximations.
- Resolves how `Game.exe` reconciles 2-byte `sounds.bin` records with `data:g_SoundsTable@0x007BC9A0` and `Sounds.txt`, turning `Sounds.md`, `MonSounds.md` and `SoundEnviron.md` from data-only stubs into code-anchored specs.

### Negative

- **`--sound` runtime runs** require an audio sink inside the harness slot environment (already proven workable in `run:2026-11-04-sound-pair`, [`archaeology/0003`](../findings/archaeology/0003-sound-draws.md), where device words opened cleanly under `--sound`).
- **In-image sound tables** (if `g_SoundsTable` embeds per-row constants in `Game.exe`) must follow [ADR-0031](0031-constants-of-the-code-image.md): express exact mapping rules against `Sounds.txt` verified by a gate survey rather than dumping thousands of raw rows into Markdown.

### Neutral

- Server determinism claims are unaffected: [`archaeology/0003`](../findings/archaeology/0003-sound-draws.md) already established `[C]` that `--sound` vs `-ns` produces an identical server game-seed and unit-seed stream.
- All audio MPQ extracts remain strictly inside gitignored `workspace/mpq/`.

## Alternatives considered

**Specify fonts only and leave audio out.** Fonts are strictly needed by UI layout, whereas audio is leaf output; however, the audio tables (`Sounds`, `MonSounds`, `SoundEnviron`) and five MPQs are already extracted and partially symbolised in `archaeology/0003`, so leaving them out would leave the largest remaining block of shipped game data undocumented. Rejected per owner selection.

**Decode Bink/Smacker video streams (`d2video.mpq`, `d2xvideo.mpq`) and DirectSound mixing.** Both are third-party middleware codecs (RAD Game Tools / DirectX) with no Diablo II game rules inside them. Rejected as low-value middleware archaeology.
