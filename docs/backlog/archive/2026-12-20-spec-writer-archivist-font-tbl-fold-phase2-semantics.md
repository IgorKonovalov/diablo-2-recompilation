---
from: spec-writer
to: archivist
date: 2026-12-20
status: done
context:
  - ../../formats/font-tbl.md
  - ../../findings/client/0001-fonts-and-text-layout.md
  - ../../specs/client/fonts.md
resolution: "Folded Woo! five-field audit, default.map loader/converter status, and unreferenced companion-file findings from [client/0001](../../findings/client/0001-fonts-and-text-layout.md) and [client/fonts](../../specs/client/fonts.md) into [font-tbl.md](../../formats/font-tbl.md) and closed all three Open questions (lane/a82fmt)."
---

Fold the Phase 2/3 runtime-field findings from [client/0001](../../findings/client/0001-fonts-and-text-layout.md) and [client/fonts](../../specs/client/fonts.md) back into [font-tbl.md](../../formats/font-tbl.md) to close its three `[L]` Open questions:
1. `Woo!` fields: `Game.exe` reads only five fields (`header.count` `u16`, `header.height` `u8`, `glyph.code` `u16`, `glyph.width` `u8`, `glyph.frame` `u16`) and never reads `"Woo!"`, `version`, `unk_0b`, `glyph.height`, or the unknown/padding bytes (`[I]`, `fn:FONT_LoadTbl@0x00501580`).
2. `default.map` `pairs`/`indices`: `fn:UNICODE_LoadFontMap@0x00527790` reads only low bytes `+0` and `+2` of each pair, and all four ANSI↔UTF-16 converters (`0x00527B00..0x00527CA0`) have zero callers in `Game.exe` (`[I]`); `fn:UNICODE_MapToUnicode@0x00527A50` itself is `[C]` under `run:2026-12-20-fonts-emu`.
3. Companion ASCII files (`default.tbl`, `fonter.tbl`, `readme.txt`, five `<font>.txt` lists): zero references in `Game.exe` (`[I]`).

Not blocking Plan 0077 Phase 3 (`client/fonts.md` already carries the full runtime semantics).
