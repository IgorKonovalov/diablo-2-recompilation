# MPQ archives: set, names, precedence, merged tree

Owned by `archivist`. Covers Plan 0001 Phase 3. Gameplay data is taken from the **1.14b reference
archives**, not from the 1.14d install's MPQs. Their `data/global/` content is byte-identical,
and this way the install's localisation and its extra `TreasureClass.txt` stay out
([installer.md § MPQ integrity](installer.md#mpq-integrity-comparison-with-the-114b-reference)).

The container itself (header v1, hash and block tables, sector compression) is read with StormLib
through `smpq` 1.7 / StormLib 9.40 (ADR-0001 toolchain). No parser of our own is needed so far.

## Archive set

| name in `workspace/mpq/` | reference file | size | sha256 | entries | named | unnamed |
|---|---|---:|---|---:|---:|---:|
| `d2data` | `1.14b-d2/Common/d2data.mpq` | 267642202 | `99e53768ddb87ca70b54529ff15043aaa71353cc250e757ae20e9c3d002ca431` | 10814 | 10814 | 0 |
| `d2char` | `1.14b-d2/Common/d2char.mpq` | 263369609 | `8b6a08d39f7262912f1e96e21417bc352c684ba4f6f3f4537e290da7f3b5a37d` | 10008 | 10008 | 0 |
| `d2music` | `1.14b-d2/Common/d2music.mpq` | 348433635 | `5c367f95694cd45a60dc0c02ed9d7c349c05b0f701be787c172087544ddd2e65` | 41 | 41 | 0 |
| `d2sfx` | `1.14b-d2/Common/d2sfx.mpq` | 48927126 | `737d128b3e81526c630503a435b56c70bbdaee2e76d39df4efb025e721432aba` | 2328 | 2328 | 0 |
| `d2speech` | `1.14b-d2/Common/d2speech.mpq` | 163021838 | `7a238f808be9fbc74da55c98dc629ab7fac9a4f40c537cec3c1b042fa45d211a` | 1565 | 1565 | 0 |
| `d2video` | `1.14b-d2/Common/d2video.mpq` | 441697807 | `7bf1bbcd6e73a415775444ff78e1bfcce83ca1af75c52b1f33998526e6e186b6` | 16 | 16 | 0 |
| `patch_d2-classic` | `1.14b-d2/Common/patch_d2.mpq` | 8118927 | `67572c2d9a6ea5844fb66f48a1dd017505615600087fe9192b60b23fb9f7e8f1` | 1146 | 1142 | 4 |
| `d2exp` | `1.14b-d2lod/Common/d2exp.mpq` | 250156780 | `04e35bffeae8d9959042832055702f8b5b4567ca5505ff1df0cf3fd6d5beb6c2` | 9851 | 9851 | 0 |
| `d2xmusic` | `1.14b-d2lod/Common/d2xmusic.mpq` | 54691647 | `4aae5a0c456236693226380d062daa3f5cd36a90a9010d036a7da0ba132f71a1` | 10 | 10 | 0 |
| `d2xtalk` | `1.14b-d2lod/Common/d2xtalk.mpq` | 60278192 | `305a35331629e7054c34682774e18398f5cbcbed293ddf0ce3c16e25c3f0463c` | 476 | 476 | 0 |
| `d2xvideo` | `1.14b-d2lod/Common/d2xvideo.mpq` | 110685575 | `209c7a250e2117bac2720e40f0c3687549678cf5e993e5f74a6dbb2914c97591` | 4 | 4 | 0 |
| `patch_d2` | `1.14b-d2lod/Common/patch_d2.mpq` | 3915305 | `81470b762c497a8fcaf9a09990c0e869a4175395ef1fae13bd85cfec7b688ddc` | 209 | 209 | 0 |

- `[C]` The set matches the 11 Blizzard MPQs of the 1.14d install one for one by name. The
  reference set has two `patch_d2.mpq`, one per installer. Installing LoD over classic replaces the
  file, so the LoD one is what a 1.14 LoD install holds (the 1.14d install's `patch_D2.mpq` carries
  the LoD reference's content, installer.md). The classic patch is extracted for completeness
  and **never merged**.
- `[L]` `Game.exe` names more archives than ship: `d2kfixup.mpq` (`0x006DC738`) and `d2delta.mpq`
  (`0x006DC748`) appear in the same string block as `patch_d2.mpq` (`0x006DC728`), `d2data.mpq`
  (`0x006DC770`) and the others. `d2exp.mpq` sits apart at `0x006CD3A0`. `[I]` The game opens both
  whenever present, at priority 1000 after `d2data`, so each would override only `d2data`
  ([data/0002](../findings/data/0002-mpq-precedence.md#answer-summary)). Neither ships, so they change nothing here.

## File names

- `[C]` Every archive except the two `patch_d2.mpq` carries a complete internal `(listfile)`:
  `smpq -l` names every hash-table entry.
- `[C]` Both `patch_d2.mpq` have **no usable listfile**. Names are recovered with a candidate
  list built by `tools/mpq_dump.py names` from every local archive's own listfile (the reference
  set and the 1.14d install's MPQs), plus three derived sets: each `data\global\excel\` name with
  both `.txt` and `.bin`, each `data\local\<kind>\<lang>\` name with every language code, and
  `data\global\items\<x>.dc6` for every `invfile`, `uniqueinvfile`, `setinvfile` and `flippyfile`
  cell of `weapons`, `armor`, `misc`, `uniqueitems` and `setitems` (`--excel`, read from the merged
  tree). No community listfile was needed. Recovery: **209/209 (LoD)** and 1142/1146 (classic).
  When candidates differ only in case, the one first in (lower-case, code-point) order is kept, so
  the listfile and the manifest's original-name column are stable from run to run.
- `[C]` **Every LoD-patch entry is named.** The item-art set named the last five (2026-10-11):
  `data\global\items\inv{toa,tes,ceh,bet,fed}.dc6` (457, 397, 397, 397, 397 bytes), which before
  sat unnamed as `File00000205..209.dc6` and were skipped by the merge. The same set names five
  classic-patch entries; its last 4 unnamed entries are not merged (the classic patch never is).
- `[C]` smpq's `-L` resolves only names written with **backslashes** (`data\global\…`).
  Forward-slash names silently resolve 0 entries. `candidates-listfile.txt` is written that way.
- `[C]` Name case is inconsistent across and within archives (`data/` and `Data/` both occur in
  d2data; `RarePrefix.txt` next to `rareprefix.bin`). MPQ name hashing ignores case, so the merged
  tree lowercases every path and the manifest keeps the original spelling.
  Archive paths therefore compare case-insensitively: the specs and tables write `LvlMaze.txt` and `Act1/Outdoors/BorderMiddle.ds1`, and the merged tree and any sandbox built from it hold `lvlmaze.txt` and `act1/outdoors/bordermiddle.ds1` `[C]`; a reader that opens files by the spec's spelling must fold case (plan 0064 S4 row 22).

## Precedence and the merged tree

`workspace/merged/` is built by copying d2data → d2char → d2exp → patch_d2 (LoD) in that order, so
a later archive overwrites an earlier one.

- `[I]` The order matches the game: priorities `patch_d2` 5000 > `d2exp` 3000 > `d2data`/`d2char` 1000, first
  hit wins, so the effective precedence for `data\global\…` is patch_d2 > d2exp > d2char > d2data, the merge
  order. Loose files on disk are consulted only under `-direct`, and then before every MPQ
  ([data/0002](../findings/data/0002-mpq-precedence.md#answer-summary)).
- `[I]` **Tie order inside the 1000 band.** Among equal priorities the later-opened archive is searched
  first, and `d2char` is opened (`MPQ_OpenGameArchives`, `0x004FAEC0`) after `d2data`
  (`MPQ_OpenCoreArchives`, `0x004FAB90`), so `d2char` outranks `d2data`. The merge therefore copies
  `d2char` after `d2data` ([data/0002](../findings/data/0002-mpq-precedence.md#answer-summary), insertion at
  `0x0041B95B`). `[C]` The two archives share no path (0 `d2data`→`d2char` overrides in
  `overrides.txt`), so the tie order changes no file of the merged tree today.
- `[C]` The merged tree is internally consistent: every one of its 87 excel `.txt`/`.bin` pairs
  agrees on record count ([tables/README.md](../tables/README.md)). That shows the merge doesn't
  contradict itself. It says nothing about the order the *game* uses.
- `[C]` Result: **30,488 files** (`data/global` 29,972, `data/local` 515, `data/iamexpansion` 1).
  Origins: d2data 10,626, d2char 9,914, d2exp 9,739, patch_d2 209 (the five item icons above are
  new paths, so no override changed). **394 overrides**: d2data→d2exp 187,
  d2exp→patch_d2 112, d2char→d2exp 94, d2data→patch_d2 1. 317 change content and 77 are byte-identical
  re-ships. By area: excel 146, tiles 113, `chars/ne` COFs 94 (37 changed, 57 identical), ui 14,
  items 4, palette 2, sfx 1, `chars_cof.d2` 1, `animdata.d2` 1.
- `[C]` `d2char` (10,008 entries, all under `data/global/chars/{am,ba,ne,pa,so}/`) adds 9,914 files
  (per class, COF and DCC together: `ba` 2,645, `pa` 2,003, `am` 1,919, `so` 1,727, `ne` 1,620): 430
  `.cof` and 9,484 `.dcc`. Its other 94
  are the `chars/ne` COFs that `d2exp` re-ships and that therefore come from `d2exp`. Adding it
  changed no path that the tree held before (every one of the 20,569 earlier manifest rows was
  identical in path, origin, size and sha256; 47 `patch_d2` rows later changed only the case of
  `original_name`, through the deterministic tie-break of the five-icon follow-up below), and every survey baseline other than `cof` and `dcc` reproduced unchanged.
- Not merged: d2sfx, d2speech, d2music, d2video, d2x{music,talk,video} (audio and video, no excel,
  map or sprite data the tools read), and patch_d2-classic. They stay extracted under `workspace/mpq/`.
  `d2char` was left out until 2026-10-11 (plan 0009 Phase 1).

### Audio MPQ path sets and overlaps

Surveyed by `tools/audio_survey.py` (Plan 0081 Phase 1, [ADR-0041](../adrs/0041-scope-audio-speech-and-fonts.md); checked by `python3 -I tools/gate.py --full=audio`):

- `[C]` **Archive path roots and extensions** (`tools/audio_survey.py`, `workspace/merged/data/global/sfx/` and `workspace/mpq/{d2sfx,d2speech,d2music,d2xmusic,d2xtalk}/`):
  - `workspace/merged/data/global/sfx/`: `579` `.wav` (`574` from `d2exp`, `5` from `patch_d2`; `0` `.wav` elsewhere in `workspace/merged/`; the `1` `sfx` override in `overrides.txt` is `data/global/sfx/item/gem.wav`, `d2exp` → `patch_d2`, content changed).
  - `d2sfx`: `2 328` `.wav`, all under `data/global/sfx/`.
  - `d2speech`: `1 565` `.wav`, all under `data/local/sfx/`.
  - `d2music`: `41` entries — `33` `.wav` under `data/global/music/` and `8` `.bik` video files under `data/local/video/`.
  - `d2xmusic`: `10` `.wav`, all under `data/global/music/`.
  - `d2xtalk`: `476` `.wav`, all under `data/local/sfx/`.
- `[C]` **Union and overlaps** (`tools/audio_survey.py`): `4 991` `.wav` entries across the six trees resolve to `4 989` distinct `.wav` paths, with exactly `2` cross-archive overlap pairs:
  1. `data/global/sfx/item/gem.wav` (`merged` vs `d2sfx`): `31 370 B` in both, byte-identical (`patch_d2`'s copy restores `d2sfx`'s bytes over `d2exp`'s).
  2. `data/local/sfx/act4/amazon/ama_act4_free_izual.wav` (`d2speech` vs `d2xtalk`): content differs (`106 752 B` in `d2speech` vs `79 584 B` in `d2xtalk`).
- `[L]` The runtime MPQ open priority among the five audio archives (which copy of `ama_act4_free_izual.wav` wins) is traced in Plan 0081 Phase 2.

## Regenerate

```bash
R=workspace/reference/extracted
python3 -I tools/mpq_dump.py names workspace/mpq/candidates-listfile.txt --excel workspace/merged/data/global/excel $R/*/Common/*.mpq workspace/install/app/*.mpq
python3 -I tools/mpq_dump.py extract workspace/mpq/candidates-listfile.txt workspace/mpq $R   # ~1 min, 3.0 GB
python3 -I tools/mpq_dump.py merge workspace/mpq workspace/merged workspace/logs             # ~1.0 GB
```

Outputs: `workspace/mpq/counts.tsv`, `workspace/logs/merged-manifest.tsv` (path, archive,
original name, size, sha256; sha256 of the manifest itself as of 2026-10-11:
`b22abd9f02cbf82ed42ce0824c9622bcce621e2f266e596a11df395ecfc50bdf`), `workspace/logs/overrides.txt`.
A rebuild that gives a different manifest hash means the inputs or the tool changed.
`--excel` reads the item tables from an existing merged tree. On a first build from scratch, run
`names` without it, `extract` and `merge`, then the three steps again with it.

## Open questions

- Answered `[I]`: archive open order and priority, including `d2kfixup.mpq` and `d2delta.mpq`, in
  [data/0002](../findings/data/0002-mpq-precedence.md#answer-summary).
- `[L]` Whether 1.14d's real `patch_d2.mpq` equals 1.14b LoD's (installer.md, *Remaining gap*).
