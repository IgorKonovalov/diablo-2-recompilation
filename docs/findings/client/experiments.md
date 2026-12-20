# Client experiments

Experiment records for `docs/findings/client/` (ADR-0003, ADR-0015, ADR-0021).

## run:2026-12-20-cof-palette-emu

- **Question:** Do `Game.exe`'s own unmodified COF direction-remap (`0x00600E20`), low-dir snap (`0x00600CB0`), direction-major COF layer-order pointer (`0x004DB110`), item colour-shift map/code functions (`0x00600C20`, `0x0062A250`, `0x005038D0`), and monster `palshift.dat`/`randtransforms.dat`/`greenblood` selector and boss roll (`0x00477530`, `0x00477620`) match our Python models bit-for-bit, including fatal-assert guards and negative controls?
- **Setup:**
  - Pinned `workspace/install/app/game.exe` (`sha256: 631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`).
  - Ghidra headless p-code emulator (`tools/ghidra.sh emuboundary`, `EmuBoundary.java`, `-Xmx3G`, project copy `workspace/ghidra-r78p2a`).
  - Harness & independent models: `tools/cof_palette_emu.py` (seed `7820`).
  - Declared memory spec: `workspace/logs/r78p2a/mem.spec` (exact `.rdata`/`.text` tables `0x006E55A0..0x006E5DA0`, `0x006E5DA0..0x006E5DD0`, `0x00477608..0x00477618` loaded `const`, synthetic `MonStats`/`MonStats2`/`PalShiftIndex`/`DataTables` for `0x00477530`, `observe 0x00408090` for fatal assertions).
  - Kept outputs and hashes: `workspace/logs/r78p2a/{cases.txt,check.txt,dir_remap.bin,dir_snap.bin,emu.out,mem.spec,meta.json,mon_palshift_jt.bin,monstats.bin,monstats2.bin,palshift_idx.bin}`, verified with `(cd workspace/logs/r78p2a && sha256sum -c manifest.sha256)` (`11/11 OK`). Development run before declaring the 16-byte switch table at `0x00477608` is kept untouched in `workspace/logs/r78p2a/dev/`.
- **Procedure:**
  1. `python3 -I tools/cof_palette_emu.py generate --out-dir workspace/logs/r78p2a`
  2. `GHIDRA_HEADLESS_MAXMEM=3G GHIDRA_PROJ_DIR=/home/igor/Work/recompilcation-project/workspace/ghidra-r78p2a tools/ghidra.sh emuboundary workspace/logs/r78p2a/cases.txt workspace/logs/r78p2a/mem.spec > workspace/logs/r78p2a/emu.out`
  3. `python3 -I tools/cof_palette_emu.py check --out-dir workspace/logs/r78p2a`
  4. `(cd workspace/logs/r78p2a && sha256sum -c manifest.sha256)`
- **Observed** (copied from `workspace/logs/r78p2a/check.txt`):
  ```text
  total_cases=1417 checked=1417 mismatches=0
  untraced_reads=0 untraced_writes=0
    family=dir_remap        cases= 452 neg_assert=4 mismatches=0
    family=dir_snap         cases=  52 neg_assert=2 mismatches=0
    family=cof_order        cases=  25 neg_assert=0 mismatches=0
    family=item_get_shift   cases= 253 neg_assert=0 mismatches=0
    family=item_pack_code   cases= 230 neg_assert=0 mismatches=0
    family=item_from_code   cases= 256 neg_assert=0 mismatches=0
    family=mon_palshift     cases=  84 neg_assert=2 mismatches=0
    family=mon_rand_pick    cases=  65 neg_assert=0 mismatches=0
    mon_rand_pick_range=[9..38] distinct=30/30 outcomes_ge_30=18/64
  negative_controls:
    mutation=dir_no_round       mismatches=160 (PASS)
    mutation=cof_frame_major    mismatches=19 (PASS)
    mutation=item_allow_3_4     mismatches=84 (PASS)
    mutation=item_no_wrap8      mismatches=21 (PASS)
    mutation=mon_allow_01       mismatches=6 (PASS)
    mutation=mon_no_greenblood  mismatches=7 (PASS)
    mutation=mon_plus_8         mismatches=64 (PASS)
  ```
- **Conclusion:** Upgrades the I/O maps of `fn:sub_00600E20_DirRemap@0x00600E20`, `fn:sub_00600CB0_DirSnap@0x00600CB0`, `fn:sub_004DB110_CofOrderPtr@0x004DB110`, `fn:ITEMGFX_GetShiftMap@0x00600C20`, `fn:ITEMGFX_PackShiftCode@0x0062A250`, `fn:ITEMGFX_ShiftMapFromCode@0x005038D0`, `fn:sub_00477530_MonPalShiftGet@0x00477530`, and `fn:sub_00477620_MonRandTransformPick@0x00477620` to `[C]` (`run:2026-12-20-cof-palette-emu`, ADR-0015 over declared inputs/memory; caller wiring and live game state remain `[I]` until Plan 0078 Phase 3) in [0002-cof-compositing-and-palettes.md](0002-cof-compositing-and-palettes.md). Per review rule 14, ADR-0015 scratch emulation does not raise `re/symbols.csv` confidence rows.
