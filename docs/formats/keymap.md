# Key-binding files (`.key`)

Owned by `archivist`. Covers the **2** `.key` files shipped in `workspace/merged/` under
`data/local/cmd/eng/` (`default.key`, `1 126 B`; `defaultdebug.key`, `1 336 B`) and the per-character
saved `<char>.key` files written by the client alongside `<char>.d2s` (`1 142 B` in the 3 observed
harness saves).

**Sources:** no external lead; byte layouts were derived directly from the files in `workspace/merged/`
and the harness saves. Known client readers are cited from
[data/0006 § 5](../findings/data/0006-loaded-tables-and-bundles.md#5-lutdn1-the-colour-dat-files-the-key-maps-gatewaystxt-the-npc-dialogue-files-plan-item-5),
[client/0011 § 4](../findings/client/0011-ui-panels-and-input.md#4-defaultkey--charkey-format-upgrade-and-57-action-dispatch-table),
and [client/ui § D](../specs/client/ui.md#d-keymapinit-v36v37-defaultkey-fallback-mouse-codes-and-57-action-table).
Nothing is registered in [sources.md](../sources.md). Field names follow the recovered client
struct (`data:g_KeyBindings@0x007A6F90`).

**Scope of the tags.** `[C]` rows describe the **bytes** across the 2 MPQ `.key` files
(`tools/keymap.py survey workspace/merged`, full-tier gate survey `keymap`, baseline
`tools/gate/baselines/keymap.txt`), the 3 observed saved `<char>.key` files (`tools/keymap.py inspect`),
and runtime widths/semantics corroborated by ADR-0015 p-code emulation
(`run:2026-12-20-ui-prediction-emu`) and live gdb capture (`run:2026-12-20-client-ui-live`). Remaining
static-only reader/writer checks and per-action dispatch handlers are tagged `[I]`.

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
  configuration (`fn:sub_00469650_KeymapLoadCharFile@0x00469650`,
  `fn:sub_00469780_KeymapSaveDefaultFile@0x00469780`,
  `fn:sub_004698D0_KeymapLoadDefaultFile@0x004698D0`); `defaultdebug.key` has `0` references in the
  pinned `Game.exe`, and `data:g_KeyActionTable@0x00712698` has exactly `57` entries (`0..56`), so
  debug actions `57..75` (`0x39..0x4B`) are compiled out of 1.14d
  ([data/0006 § 5](../findings/data/0006-loaded-tables-and-bundles.md#5-lutdn1-the-colour-dat-files-the-key-maps-gatewaystxt-the-npc-dialogue-files-plan-item-5),
  [client/0011 § 4.1](../findings/client/0011-ui-panels-and-input.md#41-why-shipped-defaultkey-v36-upgrades-to-charkey-v37)).
- `[C]` **Why shipped MPQ `default.key` (v36) is rejected and falls back to v37:** `fn:sub_0046AAE0_KeymapInit@0x0046AAE0`
  first tries `<char>.key` via `fn:sub_00469650_KeymapLoadCharFile@0x00469650` (requiring exact size
  `0x476` = `1 142` B: `2` B `version == 0x25` (`37`) + `114 × 10` B records, all `57` actions `0..56`
  present, and no duplicate non-`0xFFFF` VKs; `[C]` live load/save `run:2026-12-20-client-ui-live`, `[I]`
  duplicate-VK validation details `0x00469650`). On miss or invalid `<char>.key`,
  `fn:sub_004698D0_KeymapLoadDefaultFile@0x004698D0` tries `default.key` (`[C]` live fallback
  `run:2026-12-20-client-ui-live`; `[I]` MPQ v36 size/version check `0x004698D0`), requiring
  `magic == "WS"`, `version == 0x25` (`37`), and `file_size == 0x47A` (`1 146` B = `6` B header +
  `114 × 10` B). Because shipped MPQ `default.key` is still v36 (`1 126` B, `112` records),
  `0x004698D0` rejects it; `KeymapInit` copies compiled-in v37 `data:g_DefaultKeyBindings@0x00712220`
  (`114 × 10` B, adding action `55` Num7 `"Retreat!"` and binding action `56` to `Esc` `0x001B`), writes
  `<char>.key` (`1 142` B, v37, omitting `"WS"` and `file_size`), and writes v37 `default.key`
  (`1 146` B, with `"WS"` + `version=37` + `file_size=1146`) via
  `fn:sub_00469780_KeymapSaveDefaultFile@0x00469780` (`[I]`).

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
| `0x00` | 2 | char[2] | `magic` | `"WS"` (`57 53`) in both MPQ files (`tools/keymap.py survey`); required by `fn:sub_004698D0_KeymapLoadDefaultFile@0x004698D0` and written by `fn:sub_00469780_KeymapSaveDefaultFile@0x00469780` | `[C]` bytes, `[I]` reader/writer check |
| `0x02` | 2 | u16 | `version` | `36` (`0x0024`) in both MPQ files (`tools/keymap.py survey`); `0x004698D0` requires `37` (`0x0025`) so MPQ v36 is rejected | `[C]` bytes, `[I]` `u16` check (`0x004698D0`) |
| `0x04` | 2 | u16 | `file_size` | `1 126` (`0x0466`) in `default.key`, `1 336` (`0x0538`) in `defaultdebug.key` (`size_mismatches=0`); `0x004698D0` requires `1 146` (`0x047A`) for v37 | `[C]` bytes, `[I]` `u16` check (`0x004698D0`) |

### Per-character saved header (2 bytes, `<char>.key`)

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `0x00` | 2 | u16 | `version` | `37` (`0x0025`) in all 3 observed saved `.key` files (`tools/keymap.py inspect`); no `"WS"` magic and no `file_size` (`fn:sub_00469650_KeymapLoadCharFile@0x00469650` checks `version == 37` and exact file length `0x476` = `1 142` B, `run:2026-12-20-client-ui-live`) | `[C]` |

### Binding record (10 bytes, at `hdr_size + 10 × i`)

Matches the live `10`-byte runtime entry `{u32 actionId, u16 vk, u32 slot}` in `data:g_KeyBindings@0x007A6F90` and `data:g_DefaultKeyBindings@0x00712220`.

| offset | size | type | name | observed | tag |
|---|---|---|---|---|---|
| `+0x00` | 4 | u32 | `action_id` | `0..54, 56` in `default.key`; `0..75` in `defaultdebug.key` (`57..75` compiled out); `0..56` (`57` actions) in saved `.key` files and `data:g_KeyActionTable@0x00712698` (`fn:sub_00469AA0_KeymapGetVk@0x00469AA0`, `fn:sub_00469C20_KeymapRebind@0x00469C20`, `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`) | `[C]` layout/range, `[I]` compiled-out `57..75` |
| `+0x04` | 2 | u16 | `vk` | Win32 virtual-key codes (`0x0009`..`0x00DE`, e.g. `0x0041` `'A'`, `0x0070..0x007B` F1..F12, `0x0031..0x0034` `'1'..'4'`), synthetic mouse codes `0x0100..0x0104`, or `0xFFFF` (`unbound=117` across both MPQ files); validated by `fn:sub_00469AE0_KeymapIsBindableVk@0x00469AE0` and synced by `fn:sub_004694A0_KeymapSyncMouseCodes@0x004694A0` (`run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`) | `[C]` |
| `+0x06` | 4 | u32 | `slot` | `1` = primary binding, `0` = secondary binding (`bad_slots=0`); every action in `default.key` and saved `.key` has one `slot=1` and one `slot=0` record (`fn:sub_00469AA0_KeymapGetVk@0x00469AA0`, `fn:sub_00469C20_KeymapRebind@0x00469C20`, `run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`) | `[C]` |

### Synthetic mouse key codes (`0x0100..0x0104`)

`[C]` Five non-Win32 `vk` codes represent extra mouse buttons and scroll wheel events, synced into cached callback pointers by `fn:sub_004694A0_KeymapSyncMouseCodes@0x004694A0` (`run:2026-12-20-ui-prediction-emu`, `run:2026-12-20-client-ui-live`; string keys `[I]` `0x0046A280`):

| `vk` | String key | Meaning | Default binding (`0x00712220`) | Wheel constraint |
|---:|---|---|---:|---|
| `0x0100` | `KeyMButton` | Middle Mouse (Mouse 3) | Action `7` (Automap, `slot=0`) | — |
| `0x0101` | `Key4Button` | Mouse 4 (`XBUTTON1`) | Action `37` (Show Items, `slot=0`) | — |
| `0x0102` | `Key5Button` | Mouse 5 (`XBUTTON2`) | Action `35` (Toggle Run, `slot=0`) | — |
| `0x0103` | `KeyWheelUp` | Mouse Wheel Up | Action `39` (Prev Skill, `slot=1`) | Stripped (`0xFFFF`) if `fn_keyup != NULL` |
| `0x0104` | `KeyWheelDown` | Mouse Wheel Down | Action `40` (Next Skill, `slot=1`) | Stripped (`0xFFFF`) if `fn_keyup != NULL` |

### Resolved `57` action IDs (`0..56`, `data:g_KeyActionTable@0x00712698`)

`[I]` Each entry in `data:g_KeyActionTable@0x00712698` is `12` B `{fn_keydown, fn_keyup, allowInMode2}` with default bindings in `data:g_DefaultKeyBindings@0x00712220` (`0x00468940..0x00469223`, [client/ui § D](../specs/client/ui.md#d-keymapinit-v36v37-defaultkey-fallback-mouse-codes-and-57-action-table)):

| `action_id` | Default `slot=1` / `slot=0` | Behaviour |
|---:|---|---|
| `0..6` | `A/C`, `I/B`, `P`, `M`, `Q`, `Enter`, `H` | Toggle Character (`0x02`), Inventory (`0x01`), Party (`0x16` MP), Msg Log (`0x18`), Quest Log (`0x0F`), Chat (`0x05`), Help (`0x21`) |
| `7..11` | `Tab/Mouse3`, `F9`, `F10`, `F11`, `F12` | Toggle Automap (`0x0A`), Center Automap, Cycle Fade, Toggle Party, Toggle Party Names |
| `12..13` | `T`, `S` | Toggle Skill Tree (`0x04`), Toggle Skill Speed-Bar Popup (`0x03`) |
| `14..21` | `F1..F8` | Skill Hotkeys `1..8` (slots `0..7`) |
| `22` | `` ` `` (`0xC0`) | Toggle Expanded Belt (`0x1F`) |
| `23..26` | `1..4` | Use Belt Slots `1..4` |
| `27..33` | `Num0..Num6` | Player Voice Lines `0x19..0x1F` (`C2S 0x3F`) |
| `34..37` | `Ctrl`, `R/Mouse5`, `Shift`, `Alt/Mouse4` | Hold Run (`fn_keyup`), Toggle Run/Walk, Hold Stand Still (`fn_keyup`), Hold Show Ground Items (`0x0D`, `fn_keyup`) |
| `38..41` | `Space`, `WheelUp`, `WheelDown`, `N` | Clear Screen, Prev/Next Right-Hand Skill, Clear On-Screen Messages |
| `42` | `PrtSc` (`0x2C`) | Screenshot (`fn_keyup` only; `fn_keydown == 0`) |
| `43..45` | `Z`, `W`, `V` | Toggle Portraits (`0x23`), Weapon Swap (`C2S 0x60`), Toggle Mini-Automap Corner |
| `46..53` | `—` | Skill Hotkeys `9..16` (slots `8..15`; slot `8` works in Classic, `9..15` Expansion-only) |
| `54..56` | `O`, `Num7`, `Esc` | Toggle Hireling Inv (`0x24`, Exp), Voice `0x20` `"Retreat!"` (added in v37), Hard-locked `Esc` (close panels else `0x09`; `action_id >= 56` locked by `KeymapRebind`) |

## Open questions

- None (`[L]` open questions retired and settled by [client/0011 § 4](../findings/client/0011-ui-panels-and-input.md#4-defaultkey--charkey-format-upgrade-and-57-action-dispatch-table) and [client/ui § D](../specs/client/ui.md#d-keymapinit-v36v37-defaultkey-fallback-mouse-codes-and-57-action-table)). Remaining `[I]` items in the spec are static-only details: MPQ v36 size/version check & `KeymapSaveDefaultFile` (`0x004698D0`, `0x00469780`), duplicate-VK validation details (`0x00469650`), compiled-out `defaultdebug.key` actions `57..75` (`data:g_KeyActionTable@0x00712698`), and per-action dispatch handlers (`0x00468940..0x00469223`).
