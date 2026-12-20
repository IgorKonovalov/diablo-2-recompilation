---
from: spec-writer
to: archivist
date: 2026-12-20
status: done
context:
  - ../../formats/item-palette.md
  - ../../formats/palette.md
  - ../../formats/cof.md
  - ../../specs/client/compositing.md
resolution: "Synced [item-palette.md](../../formats/item-palette.md), [palette.md](../../formats/palette.md), and [cof.md](../../formats/cof.md) with [client/0002](../../findings/client/0002-cof-compositing-and-palettes.md) and [client/compositing](../../specs/client/compositing.md), raising resolved runtime notes and open questions (lane/a82fmt)."
---

Sync the `[L]` runtime-interpretation notes and open questions in [item-palette.md](../../formats/item-palette.md), [palette.md](../../formats/palette.md), and [cof.md](../../formats/cof.md) with the reviewed Plan 0078 specification [client/compositing](../../specs/client/compositing.md) and finding [client/0002](../../findings/client/0002-cof-compositing-and-palettes.md):

- **`item-palette.md`**: raise the `[L]` pre-palette remap & index-0 question (resolved `[I]` by `fn:sub_00608540_RleBlit@0x00608540` — literal pixel `0` is remapped, shift runs before light when opaque and is dropped when both light and blend are non-null) and link the `[C]` ADR-0015 / live corroboration of `ITEMGFX_GetShiftMap` / `ITEMGFX_PackShiftCode` / `ITEMGFX_ShiftMapFromCode` (types `3`/`4` `NULL`, type `8` wrap).
- **`palette.md`**: replace the `[L]` "read in Plan 0078 Phase 2a" runtime-role notes on `.pl2` sub-tables (`light_levels`, `alpha_blends`, `additive_blend`, `mult_blend`, `hue_vars`, `extra_blend`, `text_colors`/`text_shifts`), `PALETTE_LoadAct`'s `peFlags = 0x05` on `base_palette`, `palshift.dat` slots `0..7`, `randtransforms.dat` (`8..37` + `ClientMonCreate` `>= 30 → 2` clamp), and `greenblood.dat` with links to [client/compositing](../../specs/client/compositing.md).
- **`cof.md`**: link [client/compositing](../../specs/client/compositing.md) for the resolved meanings of `box0..box3`, layer bytes `b1..b4` (`shadow`, `selectable`, `transparent`, `trans_type`), direction-major back-to-front layer order (`[C]` `CofOrderPtr`), and `compcode`/equipment part selection.

Not blocking Plan 0078 Phase 4.
