# Key-binding files (`.key`)

Owned by `archivist`. Covers the **2** `.key` files shipped in `workspace/merged/` under
`data/local/cmd/eng/` (`default.key`, `1 126 B`; `defaultdebug.key`, `1 336 B`) and the per-character
saved `<char>.key` files written by the client alongside `<char>.d2s` (`1 142 B` in the 3 observed
harness saves).

**Sources:** no external lead; byte layouts were derived directly from the files in `workspace/merged/`
and the harness saves. Known client readers are cited from
[data/0006 § 5](../findings/data/0006-loaded-tables-and-bundles.md#5-lutdn1-the-colour-dat-files-the-key-maps-gatewaystxt-the-npc-dialogue-files-plan-item-5)
(`0x00469650`, `0x00469780`, `0x004698D0`); runtime action-ID names and dispatch are left to
[plan 0080](../plans/done/0080-client-ui-tooltips-automap-prediction.md) Phase 2c. Nothing is registered in
[sources.md](../sources.md). Field names are ours.

**Scope of the tags.** `[C]` rows describe the **bytes** across the 2 MPQ `.key` files
(`tools/keymap.py survey workspace/merged`, full-tier gate survey `keymap`, baseline
`tools/gate/baselines/keymap.txt`) and the 3 observed saved `<char>.key` files (`tools/keymap.py inspect`).
Where all observed values fit in a narrower width (leading zero bytes), the byte values are `[C]` and the
multi-byte width is `[I]` pending Phase 2c's code read.

Parser: `tools/keymap.py` (`inspect`, `survey`; unit tests in `tools/test_keymap.py`). Survey line:
`SURVEY keymap files=2 mpq_files=2 records=245 default_records=112 debug_records=133 default_actions=56 debug_actions=76 debug_prefix_eq_default=1 unbound=117 leftover_bytes=0 size_mismatches=0 bad_slots=0 errors=0`
(exit 0).

## Files

- `[C]` **2 MPQ `.key` files** under `data/local/cmd/eng/` (`tools/keymap.py survey workspace/merged`):
  - `default.key`: `1 126 B` (`6 B` header + `112 × 10 B` records, `0` leftover bytes, `56` distinct
    `action_id` values `0..54, 56`, two records per action).
  - `defaultdebug.key`: `1 336 B` (`6 B` header + `133 × 10 B` records, `0` leftover bytes, `76` distinct
    `action_id` values `0..75`). Its first `112` records are byte-for-byte identical to `default.key`
    (`debug_prefix_eq_default=1`); it appends 2 records for action `55` (`0x37`: `vk=0x0067` in slot `1`,
    `0xFFFF` in slot `0`) plus 19 single-slot (`slot=1`) records for actions `57..75` (`0x39..0x4B`).
- `[C]` **3 observed per-character saved `.key` files** (`smpsor.key` in `workspace/samples/d2s-owner/played/`
  and `workspace/wineprefix2/`, `seedtest.key` in `workspace/wineprefix/`): all three are byte-identical
  (`1 142 B` = `2 B` header `version=37` + `114 × 10 B` records, `0` leftover bytes, `57` distinct
  `action_id` values `0..56`, two records per action). Relative to `default.key`, the saved files add
  action `55` (`0x37`: `vk=0x0067`/`0xFFFF`) and rebind action `56` (`0x38`) from `0x0044`/`0x0044` to
  `0x001B`/`0xFFFF`.
- `[I]` `%s%s.key`, `default.key`, and `%s\CMD\%s\default.key` are read only by the client's key
  configuration (`0x00469650`, `0x00469780`, `0x004698D0`); `defaultdebug.key` is not named in the pinned
  `Game.exe` ([data/0006 § 5](../findings/data/0006-loaded-tables-and-bundles.md#5-lutdn1-the-colour-dat-files-the-key-maps-gatewaystxt-the-npc-dialogue-files-plan-item-5)).

## Binary layout

Little-endian. Offsets from the start of the file.

```mermaid
flowchart LR
  H1["MPQ header (6 B): WS + ver u16 + file_size u16"] --> R0["record 0 (10 B)"]
  H2["Save header (2 B): ver u16"] --> R0
  R0 --> R1["record 1 (10 B)"] --> Rn["... record N-1 (10 B)"]
```

### MPQ header (6 bytes, `default.key` and `defaultdebug.key`)

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `0x00` | 2 | char[2] | `magic` | `"WS"` (`57 53`) in both MPQ files (`tools/keymap.py survey`) | `[C]` |
| `0x02` | 2 | u16 | `version` | `36` (`0x0024`) in both MPQ files; high byte `0x00` (`tools/keymap.py survey`) | `[C]` bytes, `[I]` width |
| `0x04` | 2 | u16 | `file_size` | `1 126` (`0x0466`) in `default.key`, `1 336` (`0x0538`) in `defaultdebug.key`; equals exact file length (`size_mismatches=0`) | `[C]` |

### Per-character saved header (2 bytes, `<char>.key`)

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `0x00` | 2 | u16 | `version` | `37` (`0x0025`) in all 3 observed saved `.key` files; no `"WS"` magic and no `file_size`; high byte `0x00` (`tools/keymap.py inspect`) | `[C]` bytes, `[I]` width |

### Binding record (10 bytes, at `hdr_size + 10 × i`)

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `+0x00` | 4 | u32 | `action_id` | `0..54, 56` in `default.key`; `0..75` in `defaultdebug.key`; `0..56` in saved `.key` files; upper 3 bytes `0x00` in every record (`tools/keymap.py`) | `[C]` bytes, `[I]` width, `[L]` meaning |
| `+0x04` | 2 | u16 | `vk` | Win32 virtual-key codes (`0x0009`..`0x00DE`, e.g. `0x0041` `'A'`, `0x0070..0x007B` F1..F12, `0x0031..0x0034` `'1'..'4'`), synthetic codes `0x0100..0x0104`, or `0xFFFF` (`unbound=117` across both MPQ files) | `[C]` bytes, `[L]` synthetic codes |
| `+0x06` | 4 | u32 | `slot` | `0` or `1` in every record (`bad_slots=0`); every action in `default.key` and saved `.key` has one `slot=1` and one `slot=0` record; upper 3 bytes `0x00` (`tools/keymap.py`) | `[C]` bytes, `[I]` width, `[L]` primary/secondary meaning |

## Open questions

- `[L]` Exact mapping from `action_id` (`0..56`, plus `57..75` in `defaultdebug.key`) to client UI/input
  actions, confirmed field widths in `0x00469650`/`0x00469780`/`0x004698D0`, meaning of `slot` (`1` vs
  `0`) and synthetic key codes `0x0100..0x0104`, and why version `36` carries `"WS"` + `file_size` while
  version `37` omits them ([plan 0080](../plans/done/0080-client-ui-tooltips-automap-prediction.md) Phase 2c).
