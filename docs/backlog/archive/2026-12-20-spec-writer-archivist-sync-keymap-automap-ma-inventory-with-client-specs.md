---
from: spec-writer
to: archivist
date: 2026-12-20
status: done
context:
  - ../../formats/keymap.md
  - ../../formats/automap-ma.md
  - ../../tables/Inventory.md
  - ../../specs/client/ui.md
  - ../../specs/client/automap.md
resolution: Synced keymap.md, automap-ma.md and Inventory.md with reviewed client/ui and client/automap specs
---

Please sync the archivist format and table docs with the newly reviewed Plan 0080 Phase 4 specs (`client/ui` and `client/automap`), retiring the `[L]` open questions settled by Phases 2–3:

1. **`docs/formats/keymap.md`**: record the resolved `57` action IDs (`0..56`), `slot` (`1` primary / `0` secondary), synthetic mouse codes `0x0100..0x0104`, why shipped MPQ `default.key` (v36, `1 126` B) is rejected by `KeymapLoadDefaultFile@0x004698D0` (requiring v37, `1 146` B) and falls back to compiled-in `g_DefaultKeyBindings@0x00712220` writing v37 `<char>.key` (`1 142` B), and that `defaultdebug.key` actions `57..75` are compiled out (`docs/specs/client/ui.md § D`).
2. **`docs/formats/automap-ma.md`**: replace the `[L]` field names and open questions with the resolved `.map` header `{u32 version (== 12), u32 nextSlot (0..3), u32 seeds[4]}` (`4`-slot ring eviction), `.ma*` `32`-byte chained incremental header `{u32 next_block_offset, u32 layer_id, u32 extra_dc6_id, u32 act_misc_seed, u32 size0..3}` (`list2` gated on `act_misc_seed == S2C 0x03 +8`), `list0..3` roles (Floors / Walls / Objects+NPCs / Town panorama extras), and tile/unit coordinate projections (`MacroTileToIsoPx / 10` with `orient >= 16` `y += 24`, and unit `(+1, -3)`) (`docs/specs/client/automap.md §§ B–C`).
3. **`docs/tables/Inventory.md`**: close the `[L]` open question on `0x007A5218` (`data:g_InvResSet@0x007A5218`), which is written by `ClientSetResolution@0x0044BA20` (`0` for `640×480`, `1` for `800×600`, live-confirmed `1` at `800×600` in `docs/specs/client/ui.md § B`).

Not blocking Plan 0080 Phase 4 review.
