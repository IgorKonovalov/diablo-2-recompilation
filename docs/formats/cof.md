# COF composite descriptors (`.cof`)

Owned by `archivist`. Tooling only (ADR-0005): no research-map row, no spec. A COF file describes one
animation of a composite unit (a player class, monster or object) in one mode and weapon class: which
layers (components) take part, how many directions and frames it has, one byte per frame, and for
every direction and frame the order of the layers. The pixels themselves are in the layer DCCs
([dcc.md](dcc.md)).

The client also reads COFs from eight bundles ([cofbundle.md](cofbundle.md)). Parser: `tools/cof.py` (`survey`, `dump`, `compose`). **Sources: no lead; derived from data.** No
external document was fetched or read for this format, and nothing is registered in
[sources.md](../sources.md) (ADR-0007). The field names are ours. Layout rows are `[C]` when
`cof.py survey` reads all 3 512 files that way with every byte accounted for (evidence rules,
data-format claims). Runtime field meanings (`box0..box3`, `b1..b4`, `wclass`, `component`/part selection,
and direction-major back-to-front layer order) are now documented in
[client/0002 §§ 1–3](../findings/client/0002-cof-compositing-and-palettes.md#3-16-layer-composit-priority-walk-cof-headerlayer-fields-and-compcode-token-selection)
and [client/compositing §§ A–C](../specs/client/compositing.md#c-16-layer-composit-draw-priority-walk-cof-layer-bytes-and-compcode-tokens).
Composed images are not evidence.

## Files

- `[C]` **3 512** `.cof` files under `data/global/` in `workspace/merged/`, 1 688 271 bytes in total:
  `chars` 756 (`ai` 139, `am` 95, `ba` 150, `dz` 93, `ne` 94, `pa` 91, `so` 94), `monsters` 1 295,
  `objects` 1 461. They sit in `<unit dir>/cof/`. The seven `monsters/vm/cof/vm/*.cof` files sit one
  directory deeper.
- `[C]` Since plan 0009 Phase 1 (2026-10-11) the merged tree includes `d2char.mpq` ([mpq.md](mpq.md)).
  Its 524 COFs (the classic classes) add 430 files; the other 94 are the `chars/ne` COFs that
  `d2exp` re-ships, which come from `d2exp`. Surveyed alone, `cof.py survey workspace/mpq/d2char` gives
  `SURVEY cof files=524 layers=4342 frames=99360 errors=0 leftover_bytes=0`, with no bad order group.
- `[C]` Every count in this document is over all 3 512 files: the histograms come from
  `cof.py survey`, the file-name, layer-directory, frame-byte-per-file and order-reading counts from
  `cof.py tally` (re-tallied 2026-10-11, plan 0009 P1 review).
- `[C]` Every file name is `<token><mode><wclass>.cof`: the unit directory's 2-character token,
  a 2-character mode token and a 3-character weapon-class code (for example `ska11hs` =
  `sk` + `a1` + `1hs`, `ainuhth` = `ai` + `nu` + `hth`). The mode token is in the `Token` or `Code`
  column of `excel/plrmode.txt`, `monmode.txt` or `objmode.txt` in 3 510 files (the other two are
  `objects/ad/cof/ads0hth.cof` with `s0` and `chars/am/cof/amwk1hs.cof` with `wk`). The weapon class
  is a `Code` of `excel/weaponclass.txt` in 3 495 files (the other 17 use `mgk` 9 and `fgt` 8).
- `[C]` `cof.py survey` over all of them:
  `SURVEY cof files=3512 layers=11295 frames=242312 errors=0 leftover_bytes=9` (exit 0). Before
  `d2char` was merged it read `files=3082 layers=7727 frames=161768`, same errors and leftover bytes. `frames`
  sums `directions × frames_per_dir`. The 9 leftover bytes are in three files (below).

## Layout

Little-endian. Offsets from the start of the file. With `L` layers, `F` frames per direction and
`D` directions:

```
file size = 28 + 9·L + F + D·F·L          (3 509 files exactly; 3 files have 3 more bytes)
```

```mermaid
flowchart LR
  H["header (28 B)"] --> R["layer records (9 B × L)"] --> FB["frame bytes (F B)"] --> O["layer order (D × F × L B)"]
```

- `[C]` This size equation holds for 3 509 of 3 512 files (3 079 of the earlier 3 082), and every piece is then checked by its
  content (below): each layer record's weapon-class field ends in NUL, and each order group is a
  permutation of the file's layer components. A 2-, 4- or 8-byte layer record, or a missing frame
  block, breaks the equation on the first sample files (`fablhth`: L = 4, F = 5, D = 8, 229 bytes;
  `faa2hth`: L = 4, F = 15, D = 8, 559 bytes).

### Header (28 bytes)

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `0x00` | 1 | u8 | `layers` (L) | 1..11; 1 in 2 020 files, 8 in 454, 2 in 410, 9 in 312, 10 in 103 | `[C]` |
| `0x01` | 1 | u8 | `frames_per_dir` (F) | 56 distinct values; 1 in 919 files, 8 in 435, 16 in 224 | `[C]` |
| `0x02` | 1 | u8 | `directions` (D) | 1 (1 760 files), 8 (956), 16 (782), 4 (14) | `[C]` |
| `0x03` | 1 | u8 | `byte3` | 20 in all 3 512 files | layout `[C]`, meaning unknown |
| `0x04` | 1 | u8 | `byte4` | 0 (3 292), 1 (220) | layout `[C]`, meaning unknown |
| `0x05` | 3 | u8[3] | `bytes5_7` | 31 distinct triples: `f0 fd 7f` 1 254, `fc 12 00` 571, `9c 00 00` 469, `00 13 00` 369, … | layout `[C]`, meaning `[L]` (below) |
| `0x08` | 4 | s32 | `box0` | mostly negative (3 297), 0 in 147, positive 68; screen-space `xmin` relative to unit anchor (`fn:sub_004709A0_UnitScreenCull@0x004709A0`) | layout `[C]`, meaning `[I]` (below) |
| `0x0C` | 4 | s32 | `box1` | mostly positive (3 465), 0 in 44, negative 3; screen-space `xmax` (`fn:sub_004709A0_UnitScreenCull@0x004709A0`) | layout `[C]`, meaning `[I]` |
| `0x10` | 4 | s32 | `box2` | mostly negative (3 437), positive 73, 0 in 2; screen-space `ymin` (`fn:sub_004709A0_UnitScreenCull@0x004709A0`) | layout `[C]`, meaning `[I]` |
| `0x14` | 4 | s32 | `box3` | positive 3 189, 0 in 210, negative 113; screen-space `ymax` (`fn:sub_004709A0_UnitScreenCull@0x004709A0`) | layout `[C]`, meaning `[I]` |
| `0x18` | 4 | s32 | `rate` | 256 in 2 673 files, 128 in 149; 41 distinct values | layout `[C]`, meaning `[L]` (below) |

- `[I]` `box0..box3` (`s32[4]`) give the screen-space bounding box (`xmin, xmax, ymin, ymax`) relative to
  the unit's anchor point; read by screen culling `fn:sub_004709A0_UnitScreenCull@0x004709A0` and hit-box
  testing (`0x00470860`, padded `±16` px)
  ([client/0002 § 3](../findings/client/0002-cof-compositing-and-palettes.md#3-16-layer-composit-priority-walk-cof-headerlayer-fields-and-compcode-token-selection),
  [client/compositing § C3](../specs/client/compositing.md#c-16-layer-composit-draw-priority-walk-cof-layer-bytes-and-compcode-tokens)).
- `[L]` `rate` looks like an animation speed with 256 as the normal value. Playback is out of scope.
  No lead; derived from data.
- `[L]` `bytes5_7` vary with no visible relation to the rest of the file (`f0 fd 7f` looks like a
  memory address); the layout reads them as one unknown block. No lead; derived from data.

### Layer records (9 bytes × L, from `0x1C`)

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `+0x00` | 1 | u8 | `component` | 0..15; distinct within each file (all 3 512). Counts: 1 in 3 510 files, 8 in 1 320, 9 in 1 011, 0 in 989 | `[C]` |
| `+0x01` | 1 | u8 | `b1` | 1 (10 997 layers), 0 (298); `shadow` flag (`fn:sub_004DB090_CofLayerShadow@0x004DB090`, `fn:sub_00471620_UnitShadowDraw@0x00471620`, [client/compositing § C3](../specs/client/compositing.md#c-16-layer-composit-draw-priority-walk-cof-layer-bytes-and-compcode-tokens)) | layout `[C]`, meaning `[I]` |
| `+0x02` | 1 | u8 | `b2` | 1 (11 180), 0 (115); `selectable` flag (`fn:sub_004DB0D0_CofLayerSelectable@0x004DB0D0`, `fn:sub_004DB670_UnitLayerSelectable@0x004DB670`, [client/compositing § C3](../specs/client/compositing.md#c-16-layer-composit-draw-priority-walk-cof-layer-bytes-and-compcode-tokens)) | layout `[C]`, meaning `[I]` |
| `+0x03` | 1 | u8 | `b3` | 0 (10 586), 1 (708), 87 (1); `transparent` flag (`fn:sub_004DB050_CofLayerTransparent@0x004DB050`, `fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0`, [client/compositing § C3, § D3](../specs/client/compositing.md#c-16-layer-composit-draw-priority-walk-cof-layer-bytes-and-compcode-tokens)) | layout `[C]`, meaning `[I]` |
| `+0x04` | 1 | u8 | `b4` | 0 (5 893), 5 (4 701), 3 (652), 6 (29), 1 (15), 2 (3), 4 (2); `trans_type` blend mode `0..6` (default `5`) when `b3 ≠ 0` (`fn:sub_004DB140_CofLayerTransType@0x004DB140`, [client/compositing § C3, § D3](../specs/client/compositing.md#c-16-layer-composit-draw-priority-walk-cof-layer-bytes-and-compcode-tokens)) | layout `[C]`, meaning `[I]` |
| `+0x05` | 4 | char[4] | `wclass` | 3 characters + NUL (byte `+0x08` is 0 in all 11 295 records): `hth` 6 969, `1hs` 1 234, `1ht` 870, `2hs` 425, `2ht` 422, `stf` 383, `xbw` 369, `bow` 347, `1js` 105, `1ss` 73, `ht2` 35, `ht1` 28, `1st` 15, `mgk` 15, `1jt` 3, `att` 1, `eut` 1; copied into `struct:GfxCelDesc+0x28` (`fn:sub_004DB7B0_GfxDescFromUnit@0x004DB7B0`, [client/compositing § C3](../specs/client/compositing.md#c-16-layer-composit-draw-priority-walk-cof-layer-bytes-and-compcode-tokens)) | layout `[C]`, use `[I]` |

- `[C]` A layer's `wclass` is not always the file's: it equals the weapon class in the file name in
  7 839 of 11 295 layers. Of the other 3 456, 2 199 are `hth`, 643 `1hs` and 450 `1ht`.
- `[I]` **`component` indexes the 16 rows of `excel/composit.txt`** (`HD`, `TR`, `LG`, `RA`, `LA`,
  `RH`, `LH`, `SH`, `S1`..`S8`, cached at startup by `fn:sub_004DA790_GfxTokenTablesInit@0x004DA790`), and
  each row token names the layer's DCC directory (`<unit dir>/<token>/`), with special runtime handling for
  layers `14` (`S7`, recursive draw of attached missile/state-`143` unit) and `15` (`S8`, clears unit
  shift and applies `greenblood.dat` on `MonStats2.localBlood`) (`fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0`,
  [client/compositing § C2, § C4](../specs/client/compositing.md#c-16-layer-composit-draw-priority-walk-cof-layer-bytes-and-compcode-tokens)).
  On the data side (`cof.py tally`), for 11 130 of 11 295 layers a DCC named
  `<unit token><layer token><3 chars><mode><layer wclass>.dcc` exists in that directory (strict maximum
  in rows 0..9 and 11, tied in rows 10, 13, 14, behind in rows 12 and 15).
- `[I]` **DCC part (`compcode` / equipment) selection** (`fn:sub_004DB7B0_GfxDescFromUnit@0x004DB7B0`,
  [client/compositing § C4](../specs/client/compositing.md#c-16-layer-composit-draw-priority-walk-cof-layer-bytes-and-compcode-tokens)):
  players (`effType = 0`) use `ArmType` (`lit`/`med`/`hvy` from torso `Armor` `rArm..lSPad`) on armour layers
  `{1,2,3,4,8,9}` (forced to `lit` in `DT`/`DD`) and `fn:sub_004DAD80_PlrWeaponLayerOverride@0x004DAD80` /
  equipped `alternategfx` or `code` (fallback `"lit "`) on non-armour layers; monsters (`effType = 1`) use
  pre-rolled `MonsterData+0x04+c` via `fn:sub_00664860_MonComponentCode@0x00664860` (`MonStats2.HDv`..`S8v` →
  `compcode`, or `"lit "` in `DT`/`DD` unless `MonStats2.compositeDeath` is set); objects (`effType = 2`)
  always use `"lit "`.

### Frame bytes (F bytes)

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `0x1C + 9L` | F | u8[F] | `frame_byte` | 0 (34 193), 1 (430), 2 (147), 3 (4) | layout `[C]`, meaning `[L]` |

- `[C]` 2 947 files have no non-zero frame byte, 556 have one, 8 have two and one file has nine.
  Non-zero bytes occur mostly in attack, cast, skill and kick modes (`a1`, `a2`, `sc`, `s1`..`s4`,
  `kk`, `th`), usually in the middle of the animation (for example frame 10 of 16 in `ska11hs`).
- `[L]` A non-zero byte marks a frame where something happens (an attack connects, a missile
  leaves), with the value naming the kind of event. Data only, no code anchor. No lead; derived from
  data.

### Layer order (D × F × L bytes, the last bytes of the file)

| offset | size | type | name | meaning | tag |
|---|---|---|---|---|---|
| `size − D·F·L` | D·F·L | u8[D·F][L] | `order` | D·F groups of L bytes; each group is a permutation of the file's `component` values | `[C]` |

- `[C]` Every one of the 242 312 groups is a permutation of the layer components of its file. The
  parser rejects a file otherwise, and none is rejected.
- `[C]` **Group index = direction × F + frame (direction-major), drawn back-to-front (`order[0 ..< L]`).**
  `fn:sub_004DB110_CofOrderPtr@0x004DB110` returns `cof + 0x1C + 9·L + F + (dir·F + frame)·L` (`25/25`
  emulated in `run:2026-12-20-cof-palette-emu`, `1 200/1 200` live calls in `run:2026-12-20-client-visuals`,
  with frame-major mutations failing `19/24` emulated and `328/1 200` live; UI character-select
  `fn:sub_005032B0_UiCofOrderPtr@0x005032B0` uses the identical formula `[I]`), and
  `fn:sub_00470EC0_CompositeUnitDraw@0x00470EC0` walks `order[0 ..< L]` back-to-front (`1 444/1 444` live
  draws in `run:2026-12-20-client-visuals`,
  [client/compositing § C1–C2](../specs/client/compositing.md#c-16-layer-composit-draw-priority-walk-cof-layer-bytes-and-compcode-tokens)).
  On the data side (`cof.py tally`), direction-major order gives `20 820` frame-to-frame order changes across
  the corpus vs `92 927` under frame-major (`1 011` files favour direction-major, `1` favours frame-major,
  `monsters/45/cof/45dthth.cof`, `1` non-trivial tie, `2 499` trivial ties).

### Three files with 3 extra bytes

- `[C]` `objects/f9/cof/f9nuhth.cof`, `f9onhth.cof` and `f9ophth.cof` are byte-identical in
  content, 42 bytes long, with L = F = D = 1 (39 bytes expected). Their one layer has component 1
  (`TR`, and `objects/f9/tr/` holds the matching DCCs). The bytes after the layer record are
  `00 00 00 00 01`: the last byte is the order group (the component 1), and the parser takes the
  frame byte right after the layer record. That leaves 3 zero bytes no field accounts for. These are
  the survey's `leftover_bytes=9`. Whether they belong to the frame block or are padding cannot be
  told from the data, since all four bytes are zero.

## `animdata.d2` against the COF fields (data only)

Plan 0050 Phase 0. [animdata.md](animdata.md) holds a record per COF name with a frame count, a speed and one event byte
per frame. `python3 -I tools/animdata.py survey workspace/merged` joins each record name with the `.cof` of the same
name (case-insensitive, anywhere under `data/global/`) and compares three fields. This is a data comparison: which of
the two the game reads is plan 0050 Phase 1.1.

| `animdata.d2` field | COF field | Agree (of 3 500 joined names) |
|---|---|---:|
| `frames` | `frames_per_dir` (`0x01`) | 3 500 |
| `events[0..F)` (non-zero bytes and their frames) | frame bytes (`0x1C + 9L`, F bytes) | 3 500 |
| `speed` | `rate` (`0x18`) | 3 500 |

- `[C]` **The three fields carry the same values.** 3 500 of the 3 529 record names have a `.cof`; for each of them the
  frame count, the non-zero frame bytes (positions and values) and the speed equal the COF's. 30 of the joined names
  have two records or two `.cof` files (the `VM` monster's two COF directories, the `2Q` and `3D` tokens shared by a
  monster and an object, and the other duplicate records of [animdata § Layout](animdata.md#layout)); for those a field
  counts as agreeing when some record–file pair agrees, and every one does. Taking only the first record and the
  first file in the parser's directory walk, 6 names differ (`3DNUHTH`, `VMA1HTH`, `VMGHHTH`, `VMNUHTH`, `VMS1HTH`, `VMWLHTH`).
- `[C]` So the COF frame-byte values 1, 2 and 3 are the `animdata.d2` event bytes, and the COF `rate` with 256 as the
  common value is the `animdata.d2` `speed` (both `[L]` in meaning).
- `[C]` 29 record names have no `.cof` and 3 `.cof` names have no record (lists in [animdata § Lookup by name](animdata.md#lookup-by-name)).

## Composition (renderer heuristic, not game behaviour)

`cof.py compose <root> <unit dir> <mode> <wclass> [out] [--dirs …] [--frame N] [--part LAYER=PART,…]`
draws one frame of one direction:

1. Read `<unit dir>/cof/<token><mode><wclass>.cof`.
2. Take the order group `direction × F + frame`.
3. For each component in the group, map it to a directory through the `composit.txt` row order. Pick
   the DCC `<token><layer><part><mode><layer wclass>.dcc`, where `<part>` is the `--part` choice for
   that layer, else `lit`, else the first in name order. Decode the same direction (scaled if the DCC
   has a different direction count) and the same frame index (clamped).
4. Paste each layer's frame at its `xmin`/`ymin` box from [dcc.md](dcc.md), in group order, with
   index 0 transparent. Use palette `units`.
5. Write `<out>/units/<token>/<mode>_<dir>.png`, cropped to the union of the layer boxes.

- `[L]` Every choice above is a heuristic of `cof.py compose`: direction scaling, flat palette lookup, and
  no shadow or blend modes (`b1`..`b4` are ignored). For the game's actual direction mapping, layer walk,
  `b1`..`b4` flags, `.pl2` blend modes, and equipment/`MonStats2` part selection, see
  [client/compositing](../specs/client/compositing.md).

## Tools

- `python3 -I tools/cof.py survey workspace/merged`: parses every file, checks the size equation,
  the NUL-terminated weapon classes, distinct components and every order group, prints the
  histograms above, the direction-major/frame-major change counts and the `SURVEY` line. It exits 0
  iff there are no errors. Leftover bytes are printed as `NOTE` lines and pinned by the gate
  baseline. It takes under a second.
- `python3 -I tools/cof.py tally workspace/merged`: the data-only checks quoted above (file-name
  tokens, files per component, layer weapon class against the file name, layer-to-directory DCC
  hits per `composit.txt` row, non-zero frame bytes per file, per-file order reading). About 2 s.
- `python3 -I tools/cof.py dump <file.cof>`: header, layer records, frame bytes and the order groups
  per direction (hex component per layer).
- `python3 -I tools/cof.py compose …`: the heuristic composition above.
- `cof.compose_frame(...)` (library function): the same composition for one direction and frame, returned
  as an indexed canvas, with an optional layer filter and per-layer index remap (an item colour shift).
  Used by the item sheets ([README § Item sheets](README.md#item-sheets)).

## Open questions

- Answered `[C]`/`[I]` in [client/0002 § 3](../findings/client/0002-cof-compositing-and-palettes.md#3-16-layer-composit-priority-walk-cof-headerlayer-fields-and-compcode-token-selection)
  and [client/compositing § C](../specs/client/compositing.md#c-16-layer-composit-draw-priority-walk-cof-layer-bytes-and-compcode-tokens):
  direction-major back-to-front layer order (`[C]` `CofOrderPtr`, `CompositeUnitDraw`), `box0..box3`
  (screen-space cull/hit box, `[I]`), layer bytes `b1..b4` (`shadow`, `selectable`, `transparent`,
  `trans_type`, `[I]`), and `component` / `compcode` / equipment part selection (`[I]` `GfxDescFromUnit`).
- `[L]` What `byte3` (always 20), `byte4`, `bytes5_7`, `rate`, and the frame-byte values mean at runtime
  (note `rate` and `frame_byte` match `animdata.d2` `speed` and `events`, above).
- `[L]` What the 3 extra bytes in the three `objects/f9` files are, and whether the game reads them.
- **Not done (plan 0006 scope):** animation playback; timing is `animdata.d2` ([animdata.md](animdata.md), plan 0050);
  colour shifts, shadows and `.pl2` blend modes are now in [client/compositing](../specs/client/compositing.md).
