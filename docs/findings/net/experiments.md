# Experiments — net

## run:2026-12-20-netmsg

- **Question:** ([plan 0061](../../plans/done/0061-message-catalogue.md) Phase 2, `lane/r61p2`) Do live single-client in-game packets captured by read-only gdb breakpoints on `Game.exe` 1.14d match the packet-size tables, sizers, loopback batch framer, two-stage client dispatchers, and per-opcode wire layouts catalogued in [net/0001](0001-client-messages.md) and [net/0002](0002-server-messages.md) and implemented in `tools/netmsg.py` — with zero framing mismatches, zero decode errors, and zero unaccounted payload bytes across every captured packet?
- **Setup:**
  - **Binary & harness:** pinned `Game.exe` 1.14d (`workspace/runtime/game/game.exe`, sha256 `631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`) running under Wine on harness **Slot 1** (`DISPLAY=:8`, prefix `workspace/wineprefix-1`), one fresh single-player `-w -ns` process per session inside `systemd-run --user --scope -p MemoryMax=4G` (`tools/d2run.py`). Owner scope ruling (2026-12-19, Q2): single-client Slot 1 only; no two-client port-4000 session.
  - **Character save:** deterministic stock Expansion clvl 80 Normal Act IV Sorceress built by `python3 -I tools/d2s.py build tools/d2s_recipes/netmsg-sor.json` (recipe sha256 `cabf833c283c9cbc0d57ce342783bc59bc13d958bfbac679b677126868494da1`, output `NetMsgSor.d2s` 1,892 bytes, 43 items, checksum `0x9157B5EB`, sha256 `25179643bb43d5fd31b1f3a83c1ca7fa4f8291eac38cf4166f1a61aad4941f9a`, `d2s.py roundtrip` `0` diffs) on top of `workspace/samples/d2s-owner/smpsor-l50.d2s`. Unforced stock game data throughout (`0` memory patches, `0` modified MPQ/table inputs).
  - **Read-only gdb logger (ADR-0003):** `tools/gdb/netmsg.gdb` (`cea9fd5c9a027e54510e46324cc778bbef58e14f1b243453e7f018b8836096f1`) + `tools/gdb/netmsg.py` (`42eda2bcc2cdfa934654e67946d206c9cea163d5c9e838b25dd58f52f283ef87`), pure read-only inspection (`0` `write_memory` calls, `0` register assignments), emitting `RDY` on attach and logging:
    1. `CSZ`: `0x0052B119` & `0x0052B124` inside `SrvPacketFrame` (`fn:sub_0052B100_SrvPacketFrame@0x0052b100`) around `call 0x0052BC20` (`fn:sub_0052BC20_SrvPacketGetSize@0x0052bc20`) — available bytes, return flag, `*out_size`, and raw prefix bytes.
    2. `C2S` & `C2SR`: `0x0054D750` entry (`ECX = pGame`, `EDX = player`, `[esp+4] = pkt_buf`, `[esp+8] = pkt_len`, `Game+0xA8` frame) and `0x0054D81A` handler return (`EAX = rc`, `EBX = op`) of `SrvPacketDispatch` (`fn:sub_0054D750_SrvPacketDispatch@0x0054d750`).
    3. `S2C` & `S2CNULL`: `0x0053B280` entry (`EDI = client`, `[esp] = ret`, `[esp+4] = pkt_buf`, `[esp+8] = pkt_len`, outer `[ebp+4] = caller`) of `ClientQueuePacket` (`fn:sub_0053B280_ClientQueuePacket@0x0053b280`).
    4. `CLF`: `0x0052AEB0` entry (`ECX = batch_buf`, `EDX = batch_len`, `[ebp+4] = NetSendToClient caller`) of `CltLoopbackFrame` (`fn:sub_0052AEB0_CltLoopbackFrame@0x0052aeb0`).
    5. `CPD`: `0x0045F807` inside `CltPacketDispatch` (`fn:sub_0045F7B0_CltPacketDispatch@0x0045f7b0`) Stage-1 loop immediately after `call 0x0052B920` (`fn:sub_0052B920_CltPacketGetSize@0x0052b920`) — `EDI = pkt`, `ESI = avail`, `EAX = ret_ok`, `[ebp-0x1C] = out_sz`.
    6. `CDU`: `0x0045FAE0` inside `CltDeferredUnitDispatch` (`fn:sub_0045FA40_CltDeferredUnitDispatch@0x0045fa40`) Stage-2 per-unit queue drain at `call eax` (`row->f2(unit, slot)`) — `EAX = f2`, `ECX = unit`, `EDX = slot`, `[ebp-4] = out_sz`, `[0x007A5230] = stride`.
  - **Session runner & checker:** `tools/netmsg_sessions.py` (`b07c0c5e2806c9821537a4de56443e58a895c10b4e5379d52be0f42132c429d5`), `tools/netmsg.py` (`ef72812d056285abddd256201ac314ea907f029fa033def49970920de7af8c30` after Tier A audit label refinements; capture revision `d3f9eae85974ee67b92309c9e7ec2b11e9f97fd4de506d7adf77f8ce36dc9439` produces byte-identical `check-log` output), and `tools/test_netmsg.py` (`47fb2e0db839b05f020a83d904ed00b0cc453d2d93724dbbdf6f427aee9985a4`, 21 unit tests).
  - **Kept artefacts:** `workspace/logs/r61p2/` containing the three session logs, `.marks.tsv`, `.pilot.txt`, `.status.json`, nine `.png` stage captures, `check-netmsg.txt` (`b1be5bb45f40f8c86baa9aed046634f045fbafc2253213f564143292a2674331`), and 18-line `manifest.txt` (`72323c120de7466236d46a61867c0a6468b32934e555499e4ae7cf8edbe9efd6`, does not list itself; `(cd workspace/logs/r61p2 && sha256sum -c manifest.txt)` passes 18/18).
  - **Development run (uncited):** one preliminary smoke run (`--dev smoke --seed-base 6100`, 43 s, `0` decode errors, used to verify X11 button coordinates) archived in `workspace/logs/r61p2/dev/` with 9-line `dev-manifest.txt` (`57cbec76e89ccf6deacdab89537821f455042b171c6f4446e04dd9fb218c946d`; `(cd workspace/logs/r61p2/dev && sha256sum -c dev-manifest.txt)` passes 9/9).
- **Procedure:**
  ```sh
  python3 -I tools/slots.py status
  python3 -I tools/saves.py --slot 1 aside r61p2
  python3 -I tools/netmsg_sessions.py --slot 1 --run-id 2026-12-20-netmsg --seed-base 6101
  python3 -I tools/netmsg.py check-log \
    workspace/logs/r61p2/2026-12-20-netmsg-s1-6101-town_inv.log \
    workspace/logs/r61p2/2026-12-20-netmsg-s1-6102-npc_wp.log \
    workspace/logs/r61p2/2026-12-20-netmsg-s1-6103-combat_exit.log \
    --out workspace/logs/r61p2/check-netmsg.txt
  (cd workspace/logs/r61p2 && sha256sum -c manifest.txt)
  python3 -I tools/slots.py stop 1
  python3 -I tools/saves.py --slot 1 restore r61p2
  ```
- **Cases (ADR-0028):** `stage=NO_SHARING` (`tools/harness_runner.py`): **3 fresh Wine/Game.exe processes**, **1 case per process (position 1)**, clean save re-installed from `netmsg-sor.json` before every launch, `kept 3, rerun 0, failed 0, wall 319 s`:

  | Process / Case (position 1, fresh `-seed`) | Actions exercised | C2S pkts | C2S bytes | S2C calls | S2C pkts | S2C bytes | CSZ | CLF | CPD | CDU | Unflushed tail (B) | Errors |
  |---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
  | `6101-town_inv` (`-seed 6101`, Act IV Pandemonium Fortress) | Join, quest log `0x40`/`0x58`, spend stat `0x3A` & skill `0x3B`, hotkey bind `0x51` & select `0x3C`, inv/body/belt/merc moves (`0x18`–`0x1A`, `0x1C`–`0x1D`, `0x1F`, `0x21`, `0x24`–`0x26`, `0x28`–`0x2A`, `0x61`), Tome identify `0x20`/`0x37`, Horadric Cube transmute & close `0x4F`, weapon swap `0x60`, drop gold `0x50`, drop/pickup item `0x17`/`0x16`, overhead/local chat `0x15`, run/walk `0x03`/`0x01` | 52 | 401 | 649 | 703 | 8679 | 68 | 226 | 703 | 56 | 0 | 0 |
  | `6102-npc_wp` (`-seed 6102`, Act IV → Act I Rogue Encampment) | Join, Cain/Jamella/Halbu NPC walk-to & interact (`0x04`, `0x59`, `0x13`, `0x2F`, `0x38`, `0x31`, `0x32`, `0x33`, `0x35`, `0x30`), Pandemonium waypoint `0x13`/`0x49` (`0x63`) cross-act travel (`0x05`, `0x03`, `0x04`, `0x07`, `0x08`, `0x15`) to Rogue Encampment, Tome of Town Portal `0x20` (`0x82`, `0x60`, `0x51`), Akara trade open/close | 57 | 445 | 908 | 908 | 13186 | 86 | 244 | 908 | 194 | 0 | 0 |
  | `6103-combat_exit` (`-seed 6103`, Act IV → Cold Plains → Rogue Encampment) | Join, cross-act waypoint travel to Cold Plains (level 3), walk/run (`0x01`, `0x03`, `0x96`, `0x18`, `0x95`), Frozen Orb / Static Field / Fire Bolt casts (`0x0C`, `0x0F`, `0x05`, `0x07`, `0x4C`, `0x4D`, `0x23`), monster aggro/motion/attacks/kills/XP/drops (`0xAC`, `0x67`–`0x69`, `0x6B`–`0x6D`, `0x0C`, `0x11`, `0x1A`–`0x1C`, `0x65`, `0x9C`), portal to town, ESC → Save and Exit (`0x05`, `0x06`, `0xB0`, queue-0 `0x69`) | 69 | 526 | 925 | 952 | 12654 | 84 | 231 | 951 | 219 | 13 | 0 |
  | **Total** | — | **178** | **1372** | **2482** | **2563** | **34519** | **238** | **701** | **2562** | **469** | **13** | **0** |

- **Observed** (`workspace/logs/r61p2/check-netmsg.txt`, sha256 `b1be5bb4…`):
  ```text
  === NETMSG RUNTIME CAPTURE CHECK ===
  FILE 2026-12-20-netmsg-s1-6101-town_inv.log c2s_pkts=52 c2s_bytes=401 s2c_calls=649 s2c_pkts=703 s2c_bytes=8679 csz=68 clf=226 cpd=703 cdu=56 unflushed_tail=0 errors=0
  FILE 2026-12-20-netmsg-s1-6102-npc_wp.log c2s_pkts=57 c2s_bytes=445 s2c_calls=908 s2c_pkts=908 s2c_bytes=13186 csz=86 clf=244 cpd=908 cdu=194 unflushed_tail=0 errors=0
  FILE 2026-12-20-netmsg-s1-6103-combat_exit.log c2s_pkts=69 c2s_bytes=526 s2c_calls=925 s2c_pkts=952 s2c_bytes=12654 csz=84 clf=231 cpd=951 cdu=219 unflushed_tail=13 errors=0
  TOTAL files=3 c2s_packets=178 c2s_bytes=1372 c2s_distinct_opcodes=46 s2c_queue_calls=2482 s2c_framed_packets=2563 s2c_bytes=34519 s2c_distinct_opcodes=88 s2c_null_calls=0
  PIPELINE csz_calls=238 csz_mismatches=0 clf_batches=701 clf_flush_batches=697 clf_flush_bytes=34506 clf_direct06=0 clf_sys=4 cpd_packets=2562 cpd_mismatches=0 cdu_packets=469 cdu_mismatches=0
  ACCOUNTING c2s_declared_unread_pad_bytes=70 c2s_unaccounted_bytes=0 s2c_declared_unread_pad_bytes=1091 s2c_unaccounted_bytes=0 s2c_0x3e_calls_34b=3 s2c_0x3e_trailing_0x00=81 s2c_standalone_0x00=3 logerr=0 decode_errors=0
  ...
  === MET FUNCTIONS (c2s_handlers=46 s2c_builders=79 s2c_client_f0=67 s2c_client_f2=11) ===
  ...
  RESULT OK
  ```

  - **End-to-end byte accounting and framing parity:**
    - **C2S (`178` packets, `1,372` bytes, `46` distinct opcodes):** `SrvPacketGetSize` (`CSZ`) ran `238` times with `0` mismatches against `tools/netmsg.py:srv_packet_get_size` (`178` queue-1 in-game packets + `60` queue-0 system packets: `3` `0x67` 46 B join requests, `3` `0x6B` 1 B join-ready packets, `53` `0x6D` 13 B pings paired with `53` `S2C 0x8F` pongs, and `1` `0x69` 1 B game-leave packet on `combat_exit`). Every captured queue-1 packet decoded with `0` errors and `0` unaccounted bytes (`70` bytes across 11 opcodes fell strictly inside the already-declared `read_by_handler=False` padding slots), and all `178` handler invocations returned `EAX = 0` (`rc=0`).
    - **Observed client padding bytes on C2S packets:** `0x15` wrote `0x01` at `+1` (`chat_type_unused`) and `0x00` at the trailing byte `+len-1`; `0x2F` and `0x30` wrote `01 00 00 00` (`u32 = 1`, monster unit type) at `+1..+4` where the server handlers hardcode `unit_type = 1`; and `0x1A` (`+6..+8`), `0x1D` (`+6..+8`), `0x26` (`+9..+12`), `0x31` (`+7..+8`), `0x33` (`+11..+12`), `0x35` (`+11..+12`), and `0x49` (`+7..+8`) wrote `0x00` in every high/unused padding byte (`run:2026-12-20-netmsg`).
    - **S2C (`2,482` `ClientQueuePacket` calls → `2,563` framed packets, `34,519` bytes, `88` distinct opcodes):** every queued payload framed via `decode_s2c_stream` with `0` errors and `0` unaccounted bytes (`1,091` bytes across 29 opcodes fell strictly inside declared `read_by_handler=False` padding slots). `S2C 0x3E` (`SendItemStat3E`, `3` calls updating `stat_id = 70` quantity on tome/javelin/portal actions, each with `pkt[1] = 7`) pushed fixed `34` bytes per call to `ClientQueuePacket`, framing into `3` 7-byte `0x3E` packets plus `81` (`3 × 27`) trailing 1-byte `0x00` no-op packets (alongside `3` standalone 1-byte `0x00` join packets = `84` total `0x00` packets) (`run:2026-12-20-netmsg`).
    - **Observed uninitialized server stack bytes in S2C packets:** `0x2A` (`4` packets, 15 B) carried non-zero uninitialized server stack dwords at `+3..+6` (`03 3c/74/7c f6 26`), `0x21` (`1` packet, 12 B) carried `07 03` at `+10..+11`, `0x22` (`28` packets, 12 B) carried `0x26` at `+2` and `0x41` at `+10`, and `0x7E` (`3` packets, 5 B) carried `0xB8` at `+4`; `0x27` (`8` packets, 40 B) carried server-written `0x00`/`0x01` at `+7` unread by `CltPkt27NpcInfo`, and the remaining `19` of `29` unread S2C padding fields were all-zero (`run:2026-12-20-netmsg`).
    - **Loopback batch flush (`CLF`) and Stage-1 (`CPD`) / Stage-2 (`CDU`) parity:** `CltLoopbackFrame` received `701` batches: `697` `ClientFlushPackets` batches (`<= 512` B each, `34,506` B total, matching the byte-for-byte concatenation of the first `2,481` `ClientQueuePacket` writes) plus `4` direct `NetSendToClient` system batches (`3` 2-byte `af 00` join compression-negotiation packets from `0x0052B79B` and `1` 1-byte `b0` `SendGameEndB0` packet from `0x0053B236` on `combat_exit`). On `combat_exit`'s Save and Exit (`f=1412`), `SrvLeaveGame` queued `0x05` (1 B) and `0x06` (1 B), sent `0xB0` (1 B), flushed `05 06` via `ClientFlushPackets` (`0x005304A6`, dispatched as `CPD 950` and `CPD 951`), and *after* that final flush tore down the player's mercenary pet (`0x0057443D` → `fn:sub_0053CB30_SendSummonChange7A@0x0053cb30`), queuing `1` 13-byte `0x7A` packet (`S2C 925`, `unflushed_tail=13`) immediately before freeing `client` without a further flush (`2,562` `CPD` dispatches = `2,563 - 1`, `0` `CPD` mismatches). All `469` deferred unit packets across the `11` met `deferred_unit` opcodes (`0x0C`, `0x0D`, `0x0E`, `0x4C`, `0x4D`, `0x67`, `0x68`, `0x69`, `0x6B`, `0x6C`, `0x6D`) executed their Stage-2 `f2(unit, slot)` callback at `CDU` 1-for-1 (`469/469`, `stride = 26`, `0` mismatches) (`run:2026-12-20-netmsg`).

  - **Per-opcode C2S counts (`46` met opcodes, `178` packets, `1,372` bytes):**

    | Opcode | Name | Handler | Length (B) | Packets | Bytes | `rc=0` |
    |---|---|---|---|---:|---:|---:|
    | `0x01` | `WalkXY` | `sub_005497E0_Pkt01WalkXY` | `5` | 3 | 15 | 3 |
    | `0x03` | `RunXY` | `sub_005498D0_Pkt03RunXY` | `5` | 44 | 220 | 44 |
    | `0x04` | `RunToUnit` | `sub_00549920_Pkt04RunToUnit` | `9` | 10 | 90 | 10 |
    | `0x05` | `LeftSkillXY` | `sub_00549D00_Pkt05LeftSkillXY` | `5` | 5 | 25 | 5 |
    | `0x07` | `LeftSkillUnitNoWalk` | `sub_00549E00_Pkt07LeftSkillUnitNoWalk` | `9` | 1 | 9 | 1 |
    | `0x0C` | `RightSkillXY` | `sub_00549FC0_Pkt0CRightSkillXY` | `5` | 5 | 25 | 5 |
    | `0x0F` | `RightSkillXYHold` | `sub_0054A140_Pkt0FRightSkillXYAlt` | `5` | 11 | 55 | 11 |
    | `0x13` | `UnitInteract` | `sub_0054AA90_Pkt13UnitInteract` | `9` | 9 | 81 | 9 |
    | `0x15` | `ChatMessage` | `sub_0054A5D0_Pkt15ChatMessage` | `8..22` | 2 | 30 | 2 |
    | `0x16` | `UnitActionPickup` | `sub_0054AAD0_Pkt16UnitAction` | `13` | 1 | 13 | 1 |
    | `0x17` | `CursorDrop` | `sub_0054AB40_Pkt17CursorDrop` | `5` | 1 | 5 | 1 |
    | `0x18` | `CursorToPage` | `sub_0054ABB0_Pkt18CursorToPage` | `17` | 3 | 51 | 3 |
    | `0x19` | `PageToCursor` | `sub_0054ACD0_Pkt19PageToCursor` | `5` | 9 | 45 | 9 |
    | `0x1A` | `EquipCursor` | `sub_0054AD90_Pkt1AEquip` | `9` | 1 | 9 | 1 |
    | `0x1C` | `BodyToCursor` | `sub_0054AEC0_Pkt1CBodyToCursor` | `3` | 1 | 3 | 1 |
    | `0x1D` | `BodySwap` | `sub_0054AF50_Pkt1DBodySwap` | `9` | 1 | 9 | 1 |
    | `0x1F` | `PageSwap` | `sub_0054B0F0_Pkt1FPageSwap` | `17` | 2 | 34 | 2 |
    | `0x20` | `UseInvItem` | `sub_0054B1E0_Pkt20UseInvItem` | `13` | 3 | 39 | 3 |
    | `0x21` | `StackItems` | `sub_0054B300_Pkt21Stack` | `9` | 1 | 9 | 1 |
    | `0x24` | `BeltToCursor` | `sub_0054B450_Pkt24BeltToCursor` | `5` | 1 | 5 | 1 |
    | `0x25` | `BeltSwap` | `sub_0054B4E0_Pkt25BeltSwap` | `9` | 3 | 27 | 3 |
    | `0x26` | `UseBeltItem` | `sub_0054B560_Pkt26UseBeltItem` | `13` | 2 | 26 | 2 |
    | `0x28` | `SocketInsert` | `SOCK_PacketInsert` | `9` | 1 | 9 | 1 |
    | `0x29` | `ScrollToTome` | `sub_0054B710_Pkt29ScrollToTome` | `9` | 1 | 9 | 1 |
    | `0x2A` | `ItemToCube` | `sub_0054B790_Pkt2AItemToCube` | `9` | 1 | 9 | 1 |
    | `0x2F` | `NpcInit` | `sub_0054B930_Pkt2FNpcInit` | `9` | 5 | 45 | 5 |
    | `0x30` | `NpcCancel` | `sub_0054B9F0_Pkt30NpcCancel` | `9` | 5 | 45 | 5 |
    | `0x31` | `NpcQuestMessage` | `sub_0054BA90_Pkt31NpcMessage` | `9` | 1 | 9 | 1 |
    | `0x32` | `NpcBuy` | `sub_0054BAC0_Pkt32NpcBuy` | `17` | 2 | 34 | 2 |
    | `0x33` | `NpcSell` | `sub_0054BB20_Pkt33NpcSell` | `17` | 1 | 17 | 1 |
    | `0x35` | `NpcRepair` | `sub_0054BB60_Pkt35NpcRepair` | `17` | 1 | 17 | 1 |
    | `0x37` | `GambleIdentify` | `sub_0054BC30_Pkt37GambleIdentify` | `5` | 1 | 5 | 1 |
    | `0x38` | `NpcMenuAction` | `sub_0054BCA0_Pkt38NpcMenuAction` | `13` | 3 | 39 | 3 |
    | `0x3A` | `SpendStatPoint` | `sub_0054BD10_Pkt3ASpendStat` | `3` | 1 | 3 | 1 |
    | `0x3B` | `SpendSkillPoint` | `sub_0054BD90_Pkt3BSpendSkill` | `3` | 1 | 3 | 1 |
    | `0x3C` | `SelectSkill` | `sub_0054BE70_Pkt3CSelectSkill` | `9` | 11 | 99 | 11 |
    | `0x40` | `RequestQuestData` | `sub_0054C0C0_Pkt40RequestQuestData` | `1` | 1 | 1 | 1 |
    | `0x49` | `WaypointTravel` | `sub_0054C5D0_Pkt49WaypointTravel` | `9` | 3 | 27 | 3 |
    | `0x4B` | `RequestUnitUpdate` | `sub_0054C6D0_Pkt4BRequestUnitUpdate` | `9` | 4 | 36 | 4 |
    | `0x4F` | `InteractButton` | `sub_0054C7C0_Pkt4FButton` | `7` | 2 | 14 | 2 |
    | `0x50` | `DropGold` | `sub_0054C800_Pkt50DropGold` | `9` | 1 | 9 | 1 |
    | `0x51` | `BindHotkey` | `sub_0054C870_Pkt51BindHotkey` | `9` | 2 | 18 | 2 |
    | `0x58` | `QuestLogSeen` | `sub_0054C9C0_Pkt58QuestSeen` | `3` | 3 | 9 | 3 |
    | `0x59` | `AttractTownNpc` | `sub_0054CA10_Pkt59AttractTownNpc` | `17` | 5 | 85 | 5 |
    | `0x60` | `SwapWeapons` | `sub_0054CE70_SwapWeaponsReq` | `1` | 2 | 2 | 2 |
    | `0x61` | `MercEquipOrFeed` | `sub_0054D430_Pkt61MercItem` | `3` | 1 | 3 | 1 |
    | **Total** | — | — | — | **178** | **1372** | **178** |

  - **Per-opcode S2C counts (`88` met opcodes, `2,482` queue calls, `2,563` framed packets, `34,519` bytes):**

    | Opcode | Name | Stage | Client handler | Observed server builder(s) | Length (B) | Queue calls | Framed pkts | Bytes |
    |---|---|---|---|---|---|---:|---:|---:|
    | `0x00` | `GameLoading` | `noop` | `sub_0045C900_CltPktNoop` | `SendBytePacket:3` (+ `81` trailing `0x00` from `SendItemStat3E`) | `1` | 3 | 84 | 84 |
    | `0x01` | `GameFlags` | `immediate` | `sub_0045C8B0_CltPkt01GameFlags` | `SendGameFlags01:3` | `8` | 3 | 3 | 24 |
    | `0x02` | `LoadSuccessful` | `immediate` | `sub_0045C910_CltPkt02LoadDone` | `SendBytePacket:3` | `1` | 3 | 3 | 3 |
    | `0x03` | `LoadAct` | `immediate` | `sub_0045C8E0_PktLoadAct` | `SendLoadAct03:6` | `12` | 6 | 6 | 72 |
    | `0x04` | `LoadComplete` | `immediate` | `sub_0045C9A0_CltPkt04LoadActDone` | `SendBytePacket:6` | `1` | 6 | 6 | 6 |
    | `0x05` | `UnloadComplete` | `immediate` | `sub_0045CA30_CltPkt05UnloadDone` | `SendBytePacket:4` | `1` | 4 | 4 | 4 |
    | `0x06` | `GameExitSuccess` | `immediate` | `sub_0045CA60_CltPkt06GameExit` | `SendBytePacket:1` | `1` | 1 | 1 | 1 |
    | `0x07` | `MapRevealRoom` | `immediate` | `sub_0045CAB0_CltPkt07MapAdd` | `SendRoomLoad07:88` | `6` | 88 | 88 | 528 |
    | `0x08` | `MapHideRoom` | `immediate` | `sub_0045CB20_CltPkt08MapRemove` | `SendRoomUnload08:56` | `6` | 56 | 56 | 336 |
    | `0x0A` | `RemoveGroundUnit` | `immediate` | `sub_0045CC10_CltPkt0ARemoveUnit` | `ClientSendUnitPacket6:204`, `ClientSendRoomRemovals:1` | `6` | 204 | 204 | 1224 |
    | `0x0B` | `GameHandshake` | `immediate` | `sub_0045CC50_CltPkt0BHandshake` | `SendUnitPacket6:3` | `6` | 3 | 3 | 18 |
    | `0x0C` | `NpcGetHit` | `deferred_unit` | `sub_0045CC70_CltPkt0CNpcHit` | `SendNpcHit0C:2` | `9` | 2 | 2 | 18 |
    | `0x0D` | `PlayerStop` | `deferred_unit` | `sub_0045CCC0_CltPkt0DPlayerStop` | `SendPlayerStop0D:4` | `13` | 4 | 4 | 52 |
    | `0x0E` | `SetObjectState` | `deferred_unit` | `sub_0045CD10_CltPkt0EObjectState` | `SendObjectState0E:23` | `12` | 23 | 23 | 276 |
    | `0x11` | `ReportKill` | `immediate` | `sub_0045D0F0_CltPkt11ReportKill` | `SendReportKill11:6` | `8` | 6 | 6 | 48 |
    | `0x15` | `ReassignUnit` | `immediate` | `sub_0045D160_CltPkt15Reassign` | `SendReassign15:30` | `11` | 30 | 30 | 330 |
    | `0x18` | `PlayerLifeManaStamBits` | `immediate` | `sub_0045D9B0_CltPkt18LifeManaStam` | `SendLifeManaStam18:2` | `15` | 2 | 2 | 30 |
    | `0x1A` | `AddExpByte` | `immediate` | `sub_0045D780_CltPkt191FPlayerStat` | `SendExpGain1A1C:6` | `2` | 6 | 6 | 12 |
    | `0x1B` | `AddExpWord` | `immediate` | `sub_0045D780_CltPkt191FPlayerStat` | `SendExpGain1A1C:1` | `3` | 1 | 1 | 3 |
    | `0x1C` | `SetExpDword` | `immediate` | `sub_0045D780_CltPkt191FPlayerStat` | `SendExpGain1A1C:3` | `5` | 3 | 3 | 15 |
    | `0x1D` | `BaseAttributeByte` | `immediate` | `sub_0045D780_CltPkt191FPlayerStat` | `SendBaseAttr1D1F:62` | `3` | 62 | 62 | 186 |
    | `0x1E` | `BaseAttributeWord` | `immediate` | `sub_0045D780_CltPkt191FPlayerStat` | `SendBaseAttr1D1F:18` | `4` | 18 | 18 | 72 |
    | `0x1F` | `BaseAttributeDword` | `immediate` | `sub_0045D780_CltPkt191FPlayerStat` | `SendBaseAttr1D1F:40`, `SendByteOrGoldStat:7` | `6` | 47 | 47 | 282 |
    | `0x21` | `UpdateUnitSkill` | `immediate` | `sub_0045DCD0_CltPkt21UnitSkill` | `SendUnitSkill21:1` | `12` | 1 | 1 | 12 |
    | `0x22` | `UpdatePlayerItemSkillCount` | `immediate` | `sub_0045DDB0_CltPkt22ItemSkillCount` | `SendItemSkillCount22:28` | `12` | 28 | 28 | 336 |
    | `0x23` | `AssignActiveSkill` | `immediate` | `sub_0045DE10_CltPkt23SetSkill` | `SendSetSkill23:31` | `13` | 31 | 31 | 403 |
    | `0x26` | `ChatMessage` | `immediate` | `sub_0045DFC0_CltPkt26ChatMsg` | `SendChatMsg26:2` | `23..37` | 2 | 2 | 60 |
    | `0x27` | `NpcSpeechInfo` | `immediate` | `sub_0045E0A0_CltPkt27NpcInfo` | `SendNpcInfo27:8` | `40` | 8 | 8 | 320 |
    | `0x28` | `UpdateQuestInfo` | `immediate` | `sub_0045D370_CltPkt28NpcQuestRecord` | `SendQuestRecord:9` | `103` | 9 | 9 | 927 |
    | `0x29` | `UpdateGameQuestLog` | `immediate` | `sub_0045D3A0_CltPkt29GameQuestInfo` | `SendGameQuestInfo29:8` | `97` | 8 | 8 | 776 |
    | `0x2A` | `NpcTransactionResult` | `immediate` | `sub_0045E0D0_CltPkt2ANpcTransact` | `SendNpcTransact2A:4` | `15` | 4 | 4 | 60 |
    | `0x2C` | `PlayUnitSound` | `immediate` | `sub_0045E110_CltPkt2CPlaySound` | `SendPlaySound2C:10` | `8` | 10 | 10 | 80 |
    | `0x3E` | `UpdateItemStat` | `immediate` | `sub_0045E130_CltPkt3EItemStat` | `SendItemStat3E:3` | `7` | 3 | 3 | 21 |
    | `0x3F` | `UseStackableItem` | `immediate` | `sub_0045E220_CltPkt3FUseStackable` | `SendUseStackable3F:3` | `8` | 3 | 3 | 24 |
    | `0x42` | `ClearCursor` | `immediate` | `sub_0045E270_CltPkt42ClearCursor` | `SendClearCursor42:4` | `6` | 4 | 4 | 24 |
    | `0x47` | `Relator1` | `immediate` | `sub_0045E2A0_CltPkt47Relator1` | `SendRelator1_47:86` | `11` | 86 | 86 | 946 |
    | `0x48` | `Relator2` | `immediate` | `sub_0045E2D0_CltPkt48Relator2` | `SendRelator2_48:98` | `11` | 98 | 98 | 1078 |
    | `0x4C` | `UnitSkillOnTarget` | `deferred_unit` | `sub_0045DF00_CltPkt4CSkillCastUnit` | `SendSkillCastUnit4C99:8` | `16` | 8 | 8 | 128 |
    | `0x4D` | `UnitCastSkillXY` | `deferred_unit` | `sub_0045DF60_CltPkt4DSkillCastXY` | `SendSkillCastXY4D9A:1` | `17` | 1 | 1 | 17 |
    | `0x50` | `QuestMessage` | `immediate` | `sub_0045E370_CltPkt50QuestMsg` | `SendQuestMessage50:1` | `15` | 1 | 1 | 15 |
    | `0x51` | `AssignObject` | `immediate` | `sub_0045CBD0_CltPkt51AssignObject` | `SendAssignObject51:212` | `14` | 212 | 212 | 2968 |
    | `0x52` | `QuestLogInfo` | `immediate` | `sub_0045CC00_CltPkt52QuestLog` | `SendQuestLogInfo52:1` | `42` | 1 | 1 | 42 |
    | `0x53` | `ActLightClock` | `immediate` | `sub_0045E300_CltPkt53ActClock` | `ClientSendActClock:30` | `10` | 30 | 30 | 300 |
    | `0x59` | `AssignPlayer` | `immediate` | `sub_0045E4C0_CltPkt59AssignPlayer` | `SendAssignPlayer59:3` | `26` | 3 | 3 | 78 |
    | `0x5A` | `EventMessage` | `immediate` | `sub_0045E070_CltPkt5AEventMsg` | `SendEvent5A:3` | `40` | 3 | 3 | 120 |
    | `0x5B` | `PlayerInGame` | `immediate` | `sub_0045E4E0_CltPkt5BPlayerInGame` | `SendPlayerInGame5B:3` | `36` | 3 | 3 | 108 |
    | `0x5E` | `GameQuestAvailability` | `immediate` | `sub_0045E570_CltPkt5EGameQuestAvail` | `SendGameQuestAvail5E:3` | `38` | 3 | 3 | 114 |
    | `0x5F` | `PlayerClear` | `immediate` | `sub_0045E5D0_CltPkt5FPlayerClear` | `SendDwordPacket:3` | `5` | 3 | 3 | 15 |
    | `0x60` | `TownPortalState` | `immediate` | `sub_0045E610_CltPkt60TownPortalState` | `SendTownPortalState60:3` | `7` | 3 | 3 | 21 |
    | `0x63` | `OpenWaypointMenu` | `immediate` | `sub_0045E670_CltPkt63WaypointMenu` | `SendWaypointMenu63:3` | `21` | 3 | 3 | 63 |
    | `0x65` | `PlayerKillCount` | `immediate` | `sub_0045E6B0_CltPkt65PlayerKillCount` | `SendPlayerKillCount65:11` | `7` | 11 | 11 | 77 |
    | `0x67` | `NpcMove` | `deferred_unit` | `sub_0045CDE0_CltPkt67MonMove` | `SendMonMove67:152` | `16` | 152 | 152 | 2432 |
    | `0x68` | `NpcMoveToTarget` | `deferred_unit` | `sub_0045CE30_CltPkt68MonMoveTarget` | `SendMonMoveTarget68:25` | `21` | 25 | 25 | 525 |
    | `0x69` | `SetNpcMode` | `deferred_unit` | `sub_0045CEA0_CltPkt69MonState` | `SendMonState69:29` | `12` | 29 | 29 | 348 |
    | `0x6B` | `NpcActionXY` | `deferred_unit` | `sub_0045CF40_CltPkt6BMonActionXY` | `SendMonActionXY6B:2` | `16` | 2 | 2 | 32 |
    | `0x6C` | `NpcAttackTarget` | `deferred_unit` | `sub_0045CFB0_CltPkt6CMonAttackUnit` | `SendMonAttackUnit6C:5` | `16` | 5 | 5 | 80 |
    | `0x6D` | `NpcStop` | `deferred_unit` | `sub_0045D010_CltPkt6DMonStop` | `SendMonStop6D:218` | `10` | 218 | 218 | 2180 |
    | `0x75` | `PartyPlayerInfo` | `immediate` | `sub_0045E7E0_CltPkt75PartyPlayerInfo` | `SendPartyPlayerInfo75:1` | `13` | 1 | 1 | 13 |
    | `0x76` | `PlayerInProximity` | `immediate` | `sub_0045E050_CltPkt76PlayerOverfull` | `SendUnitPacket6:3` | `6` | 3 | 3 | 18 |
    | `0x77` | `TradeButtonAction` | `immediate` | `sub_0045E800_CltPkt77TradeUi` | `SendTrade77:1` | `2` | 1 | 1 | 2 |
    | `0x7A` | `SummonAction` | `immediate` | `sub_0045E860_CltPkt7ASummonChange` (0 `CPD` — post-final-flush) | `SendSummonChange7A:1` | `13` | 1 | 1 | 13 |
    | `0x7B` | `AssignSkillHotkey` | `immediate` | `sub_0045E8D0_CltPkt7BAssignHotkey` | `SendAssignHotkey7B:24` | `8` | 24 | 24 | 192 |
    | `0x7C` | `UseSpecialScroll` | `immediate` | `sub_0045E910_CltPkt7CUseSpecialItem` | `SendUnitPacket6:3` | `6` | 3 | 3 | 18 |
    | `0x7E` | `CMncfLogonCheck` | `immediate` | `sub_0045E970_CltPkt7ELogonCheck` | `SendLogonCheck7E:3` | `5` | 3 | 3 | 15 |
    | `0x7F` | `PartyMemberLoc` | `immediate` | `sub_0045E990_CltPkt7FPartyMemberLoc` | `ClientSendPartyUnit:3` | `10` | 3 | 3 | 30 |
    | `0x81` | `AssignMerc` | `immediate` | `sub_0045E890_CltPkt81MercAssign` | `SendMercAssign81:3` | `20` | 3 | 3 | 60 |
    | `0x82` | `PortalOwnership` | `immediate` | `sub_0045E9D0_CltPkt82PortalOwner` | `SendPortalOwner82:2` | `29` | 2 | 2 | 58 |
    | `0x8A` | `NpcWantsToInteract` | `immediate` | `sub_0045EA40_CltPkt8ANpcWantsInteract` | `SendNpcWantsInteract8A:117` | `6` | 117 | 117 | 702 |
    | `0x8D` | `AssignPlayerToParty` | `immediate` | `sub_0045EA90_CltPkt8DPlayerParty` | `BroadcastParty8D:3` | `7` | 3 | 3 | 21 |
    | `0x8F` | `Pong` | `immediate` | `sub_0045EB00_CltPkt8FPong` | `SendPong8F:53` | `33` | 53 | 53 | 1749 |
    | `0x94` | `BaseSkillLevels` | `immediate` | `sub_0045DD60_CltPkt94BaseSkills` | `SendBaseSkills94:3` | `72` | 3 | 3 | 216 |
    | `0x95` | `PlayerLifeManaBits` | `immediate` | `sub_0045DB20_CltPkt95LifeMana` | `SendLifeMana95:75` | `13` | 75 | 75 | 975 |
    | `0x96` | `WalkVerifyBits` | `immediate` | `sub_0045DC50_CltPkt96WalkVerify` | `SendWalkVerify96:13` | `9` | 13 | 13 | 117 |
    | `0x97` | `WeaponSwitch` | `immediate` | `sub_0045EAD0_CltPkt97WeaponSwitch` | `SendWeaponSwitch97:2` | `1` | 2 | 2 | 2 |
    | `0x9C` | `WorldItemAction` | `immediate` | `sub_0045EB10_CltPkt9CWorldItem` | `SendWorldItemAction9C:244`, `QueueRawPacket:120` | `20..40` | 244 | 244 | 6237 |
    | `0x9D` | `OwnedItemAction` | `immediate` | `sub_0045EC70_CltPkt9DOwnedItem` | `SendOwnedItemAction9D:74` | `25..54` | 74 | 74 | 2779 |
    | `0x9E` | `MercStatByte` | `immediate` | `sub_0045D540_CltPkt9EA2MercStat` | `SendMercStat9EA0:54` | `7` | 54 | 54 | 378 |
    | `0x9F` | `MercStatWord` | `immediate` | `sub_0045D540_CltPkt9EA2MercStat` | `SendMercStat9EA0:6` | `8` | 6 | 6 | 48 |
    | `0xA0` | `MercStatDword` | `immediate` | `sub_0045D540_CltPkt9EA2MercStat` | `SendMercStat9EA0:30` | `10` | 30 | 30 | 300 |
    | `0xA1` | `MercStatAddByte` | `immediate` | `sub_0045D540_CltPkt9EA2MercStat` | `SendMercStatDeltaA0A2:11` | `7` | 11 | 11 | 77 |
    | `0xA2` | `MercStatAddWord` | `immediate` | `sub_0045D540_CltPkt9EA2MercStat` | `SendMercStatDeltaA0A2:2` | `8` | 2 | 2 | 16 |
    | `0xA3` | `AuraStatEffect` | `immediate` | `sub_0045D5E0_CltPktA3AuraSkill` | `SendAuraSkillA3:1` | `24` | 1 | 1 | 24 |
    | `0xA7` | `DelayedState` | `immediate` | `sub_0045EDE0_CltPktA7DelayedState` | `SendDelayedStateA7:2` | `7` | 2 | 2 | 14 |
    | `0xA8` | `SetState` | `immediate` | `sub_0045EE20_CltPktA8SetState` | `SendStatePacketRaw:17`, `BuildSetStateA8:17` | `10..17` | 17 | 17 | 233 |
    | `0xA9` | `EndState` | `immediate` | `sub_0045EF60_CltPktA9EndState` | `SendEndStateA9:6` | `7` | 6 | 6 | 42 |
    | `0xAA` | `AddUnitStates` | `immediate` | `sub_0045EFA0_CltPktAAStateList` | `SendStatePacketRaw:67`, `BuildStateListAA:67` | `10..12` | 67 | 67 | 758 |
    | `0xAB` | `NpcHeal` | `immediate` | `sub_0045F120_CltPktABNpcHeal` | `SendNpcHealAB:2` | `7` | 2 | 2 | 14 |
    | `0xAC` | `AssignMonster` | `immediate` | `sub_0045F190_ClientMonAssign` | `MonUnitPacketBuild:64` | `14..25` | 64 | 64 | 1044 |
    | **Total** | — | — | — | — | — | **2482** | **2563** | **34519** |

- **Conclusion:**
  - **Raised to `[C]` (`run:2026-12-20-netmsg`):** the directly logged C2S framing/dispatch pipeline and size table (`g_SrvPacketSizes`, `SrvPacketFrame`, `SrvPacketGetSize`, `SrvProcessClientMessage`, `SrvPacketDispatch`), the directly logged S2C batching/loopback/two-stage dispatch pipeline and tables (`g_ClientPktHandlers`, `g_CltPacketSizes`, `ClientQueuePacket`, `ClientFlushPackets`, `NetSendToClient`, `CltLoopbackFrame`, `CltPacketGetSize`, `CltPacketDispatch`, `CltUnitQueueGrow`, `CltUnitQueuePush`, `CltDeferredUnitDispatch`, `BitWriteVarU32`, `SendGameEndB0`), and the wire layouts, byte lengths, and handler/builder dispatch of the **`46` met C2S opcodes** (`178` packets, `1,372` B) in [net/0001](0001-client-messages.md) and **`88` met S2C opcodes** (`2,482` queue calls / `2,563` framed packets, `34,519` B; client Stage-1/Stage-2 dispatch on `87` of `88`, server builder output only on post-final-flush `0x7A`) in [net/0002](0002-server-messages.md), raising **`215` symbols** (`212` functions and `3` tables) from `I` to `C` in `re/symbols.csv` (`run:2026-12-20-netmsg`).
  - **Kept at `[I]` (not separated or not reached in single-client Slot 1 runs):** unexercised C2S and S2C opcodes (multiplayer party/trade/hostility/corpse/resurrect, cheat/noop stubs, TCP stream framer `CltStreamFrame` `0x0052A8D0`, `SendKeepalive02` `0x0052D980`, `SendDirectExit06` `0x0053B240`, `ClientEnsureBatchSpace` `0x005392E0`'s `> 510`-byte overflow flush, client `CltPkt7ASummonChange` `0x0045E860`), unexercised handler refusal/disconnect branches (`> 516` B frame disconnect, negative `extra_len`, `508` B drain truncation, dead-mode `0x41` gate), and `C2S 0x4F`'s `param` word-swap order (`param == 0` in both logged `0x4F` packets) (`fn:sub_0054D750_SrvPacketDispatch@0x0054d750`, `fn:sub_0045F7B0_CltPacketDispatch@0x0045f7b0`, `run:2026-12-20-netmsg`).

## run:2026-12-20-net-huffman-emu

- **Question:** ([plan 0076](../../plans/done/0076-lan-wire-framing-and-handshake.md) Phase 2, `lane/r76p2`, [ADR-0015](../../adrs/0015-emulated-reproduction.md)) Do `Game.exe` 1.14d's own network Huffman table builder (`fn:sub_0040B0C0_HuffmanInit@0x0040B0C0` → `fn:sub_0040ADB0_HuffmanBuildTables@0x0040ADB0`), bit-level encoder/decoder (`fn:sub_0040B1B0_HuffmanCompress@0x0040B1B0`, `fn:sub_0040B260_HuffmanDecompress@0x0040B260`), S2C length-header framer & loopback/AF/flags bypass (`fn:sub_0052B330_NetSendToClient@0x0052B330`), and TCP receive-loop frame parser (`0x0052AC20..0x0052ACC9` inside `fn:sub_0052AB00_CltRecvThread@0x0052AB00`) match the independent Python reference codec in `tools/net_huffman_emu.py` bit-for-bit across all 256 byte values, edge lengths, header-switch boundary (`238`/`239` B compressed → `0xEF`/`0xF0F1`), max `0x208` batch, overflow guards, and concatenated multi-packet streams — with `0` unaccounted memory accesses?
- **Setup (ADR-0015 conditions 1–5):**
  - **Binary & emulator (conditions 1 & 2):** unmodified pinned `Game.exe` 1.14d (`workspace/runtime/game/game.exe`, sha256 `631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`) emulated via Ghidra `12.1.2` headless `analyzeHeadless` (`-Xmx3G`, `GHIDRA_PROJ_DIR=workspace/ghidra-r76p2`) running `re/ghidra_scripts/EmuBoundary.java` (`sha256: d516ae47ffdaeb57032e6293b778350513a5657e1d8a0b0c8334dbadc6ca0d72`). Zero runtime slots or Wine processes.
  - **Harness & reference codec:** `tools/net_huffman_emu.py` (`sha256: 319f76f430c68ce9201f568ac19a6bac70cfd00cd2b99d85aebcc06c3e5e7d6e`), deterministic seed `7602`.
  - **Declared memory read/write set (condition 3):**
    - Static `.data` read-only tables in `Game.exe`: `data:g_NetHuffBitLens@0x007076C0` (`0x007076C0..0x007077BF`, 256 B) and `data:g_NetHuffBitMasks@0x007077C0` (`0x007077C0..0x007077FF`, 64 B).
    - `.bss` runtime tables initialised by case 1 (`HuffmanInit`) and read by subsequent cases: `data:g_NetHuffDecPtrs@0x0075AFA0` (`0x0075AFA0..0x0075B39F`), `data:g_NetHuffDecPool@0x0075B3A0` (`0x0075B3A0..0x0075B69F`, 342 B populated), `data:g_NetHuffCodes@0x0075B6A0` (`0x0075B6A0..0x0075B79F`), stats counters (`0x0075B7A0..0x0075BFB7`), plus `0x00882B34..0x00882C6F` (`g_CltStreamBuf`, `g_NetMode`, `g_ServerHandle`) and emulated stack/buffer scratch windows declared in `workspace/logs/r76p2/mem.spec`.
    - Stubbed external calls at boundary stops: `fn:sub_006C03A0_FogServerSend@0x006C03A0` (wire capture boundary inside `NetSendToClient`), `fn:sub_0052B0E0_SrvOnLoopbackSend@0x0052B0E0` (loopback capture boundary), `fn:sub_0052A8D0_CltStreamFrame@0x0052A8D0` (decompressed output capture inside `CltRecvThread` loop), and `fn:sub_0040B130_HuffmanRecordStats@0x0040B130` (telemetry stub). Every memory access outside the declared read/write ranges is flagged by `EmuBoundary.java` and fails the checker.
  - **Independent disassembly cross-check (condition 5):** `r2` (`radare2`) independently verified the `rep movsd` (`0x0040B0DD`), bit-shift instructions (`0x0040B207`, `0x0040B290`, `0x0040B2BD`, `0x0040B2F5`), and `0xF0` header-width threshold (`0x0052AC20..0x0052AC68`) against Ghidra p-code lifting (`0` discrepancies).
  - **Kept artefacts:** `workspace/logs/r76p2/` containing `cases.txt`, `cases.meta.json`, `mem.spec`, `emu-out.txt`, `check-huffman-emu.txt`, and 5-line `manifest.sha256` (`sha256: 156e01f6152b01a6a4c57b8c6fb380a08b5dd48e1d7ee4138a57f00bb7592f31`; `(cd workspace/logs/r76p2 && sha256sum -c manifest.sha256)` passes 5/5).
  - **Development run (uncited):** one preliminary harness run (used to align 1-based `EmuBoundary` case indexing and non-overlapping `EBP` frames) archived in `workspace/logs/r76p2/dev/` with 5-line `dev-manifest.txt` (`sha256: 77c0f82b05cd79411e4c23578df8c43a8425c935d9cbd5435703ff5db5e1e3fc`).
- **Procedure:**
  ```sh
  python3 -I tools/net_huffman_emu.py gen --out-dir workspace/logs/r76p2 --seed 7602
  GHIDRA_PROJ_DIR=workspace/ghidra-r76p2 tools/ghidra.sh EmuBoundary.java \
    workspace/logs/r76p2/cases.txt workspace/logs/r76p2/mem.spec workspace/logs/r76p2/emu-out.txt
  python3 -I tools/net_huffman_emu.py check --out-dir workspace/logs/r76p2 \
    > workspace/logs/r76p2/check-huffman-emu.txt
  (cd workspace/logs/r76p2 && sha256sum -c manifest.sha256)
  ```
- **Cases (`87` cases across 8 groups, seed `7602`):**
  - `init` (`1`): `HuffmanInit@0x0040B0C0` verifying `EAX = 1`, all `256` entries of `g_NetHuffCodes`, all `256` decode-table pointers in `g_NetHuffDecPtrs`, and all `342` populated bytes of `g_NetHuffDecPool`.
  - `compress` (`31`) and `decompress` (`32`): lengths `0`, `1`, `2`, `3`, `0x02` (`GameLogonSuccess` → `02 5C`), every single byte value `0x00..0xFF` covered, all-zeros, all-`0x2F` (11-bit worst-case expansion), `238`/`239` B header boundary payloads, max `0x208` (520 B) batch, random seed-`7602` payloads, and trailing-zero bit-padding behaviour (including trailing `0x00` byte vs EOS-less stop at `in_len`).
  - `compress_ovf` (`3`) and `decompress_ovf` (`2`): output-buffer truncation / overflow guards returning `-1` (`0xFFFFFFFF`).
  - `netsend_loopback` (`2`): `NetSendToClient` with `g_NetMode = 1` (single-player loopback) routing raw uncompressed payload directly to `SrvOnLoopbackSend`.
  - `netsend_tcp` (`11`): `NetSendToClient` with `g_NetMode = 0` (TCP/IP), exercising 1-byte headers (`2..239`, compressed `1..238`), 2-byte headers (`0xF0F1..0xF40A`, compressed `239..1032`, verifying `total = 240` is never emitted), `flags == 0 && pkt[0] == 0xAF` raw bypass (`AF 01`), and `flags == 2` raw bypass.
  - `recv_loop` (`5`): `CltRecvThread` frame parser (`0x0052AC20..0x0052ACC9`) on 1-byte framed, 2-byte framed, concatenated multi-packet TCP buffers, and partial/split TCP reads.
- **Observed** (`workspace/logs/r76p2/check-huffman-emu.txt`, sha256 `5b556353…`):
  ```text
  === NET HUFFMAN & FRAMING ADR-0015 EMULATION CHECK ===
  SEED 7602 TOTAL_CASES 87 COUNTS {'init': 1, 'compress': 31, 'decompress': 32, 'compress_ovf': 3, 'decompress_ovf': 2, 'netsend_loopback': 2, 'netsend_tcp': 11, 'recv_loop': 5}
  INIT eax=0x1 pop=0 codes=256/256 dec_ptrs=256/256 dec_pool=342/342B OK
  TRACED_ACCESSES reads=4055 writes=2112 unaccounted_reads=0 unaccounted_writes=0
  NEGATIVE_CONTROLS lsb_first_mismatches=17 hdr_0x80_switch_mismatches=3 swapped_bitlen_mismatches=15
  ERRORS 0
  RESULT OK
  ```
- **Negative controls (ADR-0015):** mutating the Python reference to LSB-first bit packing produces `17` mismatches, changing the 1-byte/2-byte header switch threshold from `0xF0` to `0x80` produces `3` mismatches, and swapping two bit lengths in `g_NetHuffBitLens` produces `15` mismatches — confirming the checker catches bit-order, framing-threshold, and table-entry regressions (`run:2026-12-20-net-huffman-emu`).
- **Conclusion:**
  - **Raised to `[C]` (I/O maps under ADR-0015, `run:2026-12-20-net-huffman-emu`):** the canonical Huffman table construction (`g_NetHuffBitLens` + `g_NetHuffBitMasks` → `g_NetHuffCodes`, `g_NetHuffDecPtrs`, 342-byte `g_NetHuffDecPool`), MSB-first Huffman compression/decompression without an EOS symbol, buffer-overflow `-1` guards, 1-byte (`< 0xF0`) vs 2-byte (`>= 0xF0`, `((total >> 8) | 0xF0), total & 0xFF`) outer S2C framing, raw bypasses (`NetIsLoopback`, `flags == 0 && pkt[0] == 0xAF`, `flags == 2`), and TCP receive-loop multi-packet re-framing in [net/0004](0004-wire-framing-huffman.md).
  - **Kept at `[I]` (`fn:sub_0040B0C0_HuffmanInit@0x0040B0C0`, `fn:sub_006C3B50_FogSelectServerStart@0x006C3B50`, `run:2026-12-20-net-huffman-emu`):** symbol rows in `re/symbols.csv` remain `I` per ADR-0015 (emulation confirms pure input/output maps, not live call-site reachability), and the live two-client TCP/IP port-4000 wire path ([net/0005](0005-lan-join-handshake.md)) remains `[I]` pending Plan 0076 Phase 3's two-client loopback capture.

## run:2026-12-20-lan-wire

- **Question:** ([plan 0076](../../plans/done/0076-lan-wire-framing-and-handshake.md) Phase 3, `lane/r76p3`, [ADR-0008](../../adrs/0008-two-client-harness.md), [ADR-0042](../../adrs/0042-scope-lan-wire-framing-and-handshake.md)) In a live two-client offline LAN TCP/IP session over `127.0.0.1:4000` (host on slot 1, remote joiner on slot 2), does `tools/netmsg.py check-lan-wire` decode 100 % of both TCP half-streams (`C→S` raw `recv()` and `S→C` framed/Huffman `send()`) from first byte (`AF 01`) to socket close (`C2S 0x69` → `0xB3`/`0xB0`/`0x05`/`0x06` → `DISC`) with `0` framing errors, `0` Huffman bit-remainder errors, `0` unaccounted bytes, and byte-for-byte `.d2s` upload (`C2S 0x6C`) and save-back (`S2C 0xB3`) parity?
- **Precondition (port 4000, owner condition on ADR-0008).** Held as a *confirmed existing block* ([multiplayer/0001 § 5](../multiplayer/0001-cases.md#5-the-hosts-binding-and-the-port-4000-precondition) step 1): the owner's `sudo ufw status verbose` of 2026-11-10 (`workspace/logs/n67h/ufw-owner-2026-11-10.txt`: `Status: active`, `Default: deny (incoming)`, no ALLOW IN rule covering `4000/tcp`) with the 8-file no-root hash baseline `workspace/logs/n67h/ufw-baseline.sha256`. Before both the dev smoke run (`r76p3-smoke`) and the kept run (`r76p3-kept`), `tools/ufwcheck.sh` ran against that baseline and printed `UFW-OK` (`is-active active`, `is-enabled enabled`, `DEFAULT_INPUT_POLICY="DROP"`, `ENABLED=yes`, all 8 `/etc/default/ufw` and `/etc/ufw/*` sha256 `OK`; recorded in `workspace/logs/r76p3/ufw.log` and `workspace/logs/r76p3/dev/smoke/ufw.log`). No root command was run and no firewall rule was changed.
- **Setup:**
  - **Binary & harness:** unmodified pinned `Game.exe` 1.14d (`workspace/runtime/game/game.exe`, sha256 `631066c1649c4ea9ffe48bf97e24c00bca1f7a6759c21150f1a79982589adaaf`, image base `0x00400000`) on **Slot 1** (host, `DISPLAY=:8`, `workspace/wineprefix-1`, read-only gdb attached via `tools/d2run.py --seed 7603`, `two-host-normal.steps`) and **Slot 2** (remote joiner, `DISPLAY=:9`, `workspace/wineprefix-2`, unattached, `two-join.steps`), connected over `127.0.0.1:4000`. Both slots' saves were empty, set aside (`saves.py --slot N aside r76p3`) before launch, and cleanly stopped (`slots.py stop 2`, `stop 1`) and restored (`saves.py --slot N restore r76p3`: `0` files, sha256 match, aside removed) immediately after the session.
  - **Characters (stock Expansion Normal, deterministic `tools/mp_saves.py build` saves):** host `MpNovaHost.d2s` (`1,430` B, sha256 `1a3e95eb2b1f8c0e092b84a8f38e4bf01c397749f56a6a06e802f8c4e70b758e`, `5 × 255 + 155` B chunks) and joiner `MpTankJoin.d2s` (`1,430` B, sha256 `a3dc14460cbfb3f59323adcc4d3977ea6e236979f96d06a502670a83a362c9de`, `5 × 255 + 155` B chunks). Copies of both input saves (`in-host.d2s`, `in-join.d2s`) and both post-exit written saves (`out-host.d2s`, `out-join.d2s`) are kept in `workspace/logs/r76p3/`.
  - **Read-only gdb wire logger (ADR-0003):** `tools/gdb/net-lan-wire.gdb` (`d55103a8cf7ee252edbb6b3d35eea542103674c4acf5de27f2f65d0a7167bfec`) + `tools/gdb/net-lan-wire.py` (`4f4e79520d174d53b4d5c45cc3bdc04fa17abd8649983bf18172a77c63b9f180`), strictly read-only (`0` memory or register writes), logging: live process Huffman table hashes (`HUFFTBL`), `RDY`, `SRVSTART` (`0x006C3B50`), `CONN`/`DISC` (`0x0052B720`/`0x0052B750`), `NSEND` (`0x0052B330` uncompressed payload + flags + ret), `WTX` (`0x006C3410`/`0x006C3426` raw `ws2_32!send` TCP wire bytes), `WRX` (`0x006C3A68` raw `ws2_32!recv` TCP wire bytes), `CSTATE` (`0x005386D0`), `Q0` (`0x0053F100`), `CLTAF` (`0x0052AD01`), `25` live client-side `HuffmanDecompress` samples (`HDEC` at `0x0052AC79`/`0x0052AC7E`), one-shot reachability `HIT`s for `38` `net/framing` functions, and lightweight `PLRS`.
  - **Driver, checker & unit tests:** `workspace/logs/r76p3/run_lan.py`, `tools/netmsg.py` (`37db8569356a2d8e9880da77d18666df8414a1aadb447b3aca462210592f49d7`, `check-lan-wire`), and `tools/test_netmsg.py` (`02ac350996c9680dd3c933342d6e85dfa8e23396cbc4146c5a21d88b5d6dd99e`, `31` unit tests passing).
  - **Kept artefacts:** `workspace/logs/r76p3/` (`host.log`, `join.log`, `ufw.log`, `driver.stdout`, `host.out`, `join.out`, `run_lan.py`, `in-host.d2s`, `in-join.d2s`, `out-host.d2s`, `out-join.d2s`, `host-ingame-s1.png`, `join-ingame-s2.png`, `host-preexit-s1.png`, `join-preexit-s2.png`, `check-lan-wire.txt` sha256 `5c2f5b0ee3f870e8dd230775778d7e6ee531377599209d68f096a44c3d5d20bc`) hashed in 16-line `workspace/logs/r76p3/manifest.sha256` (`e84f03f0269ebcde41a18116d1f0de8ddee7a54909b7d51c988cf7eef3eee2a8`; `(cd workspace/logs/r76p3 && sha256sum -c manifest.sha256)` passes `16/16`).
  - **Development run (uncited):** one preliminary smoke session (`--mode smoke --seed 7600`) archived in `workspace/logs/r76p3/dev/smoke/` with 9-line `dev-manifest.sha256` (`a86173c7e645facf6b6ca7b475d29dcd0f5ee1d4d8c7d3f91a4a725f55de7317`; passes `9/9`). The smoke session uncovered the joiner's empty `cid=2` TCP reachability probe (before `cid=3` joins) and caught Phase 2's hex-addition typo `0xED5CCC50` → `0xED5DCC50` in `C2S 0x68`.
- **Procedure:**
  ```sh
  python3 -I workspace/logs/r76p3/run_lan.py --mode kept --out-dir workspace/logs/r76p3 --seed 7603
  python3 -I tools/netmsg.py check-lan-wire workspace/logs/r76p3/host.log \
    --host-in-d2s workspace/logs/r76p3/in-host.d2s \
    --join-in-d2s workspace/logs/r76p3/in-join.d2s \
    --host-out-d2s workspace/logs/r76p3/out-host.d2s \
    --join-out-d2s workspace/logs/r76p3/out-join.d2s \
    --out workspace/logs/r76p3/check-lan-wire.txt
  (cd workspace/logs/r76p3 && sha256sum -c manifest.sha256)
  ```
- **Observed** (`workspace/logs/r76p3/check-lan-wire.txt`, sha256 `5c2f5b0e…`):
  ```text
  === LAN TCP/IP WIRE CAPTURE CHECK (Plan 0076 Phase 3) ===
  LOG host.log hufftbl_ok=True srvstart={'port': 4000, 'netmode': 0} cltaf={'comp': 1, 'sock': 1312, 'conn': 1, 'sbuf': 62513564} hdec_checked=25 hdec_mismatches=0
  TOTAL clients=3 nsend_wtx_matched=396 nsend_post_disc_dropped=0 s2c_wire_bytes=12170 s2c_uncomp_bytes=18307 s2c_frames=396 (af=3 1b=376 2b=17) s2c_pkts=942 s2c_ops=62 s2c_unaccounted=0 c2s_wire_bytes=3854 c2s_pkts=99 c2s_ops=16 c2s_unaccounted=0 logerr=0 errors=0

  === PER-CLIENT STREAMS ===
  CLIENT cid=1 role=host cstates=[(0, 1), (1, 2), (2, 3), (3, 4)] wtx=233 s2c_wire=7037B s2c_uncomp=10642B (ratio=0.661, af=1, 1b=222, 2b=10, pkts=526, save_backs=2, unaccounted=0) wrx=45 c2s_wire=1963B c2s_pkts=46 upload_chunks=[255, 255, 255, 255, 255, 155] unaccounted=0
    C2S 0x67 CreateGame name='' type=2 class=1 char='MpNovaHost' flags=0x00100004 locale=0
  CLIENT cid=2 role=tcp_probe cstates=[] wtx=1 s2c_wire=2B s2c_uncomp=2B (ratio=1.000, af=1, 1b=0, 2b=0, pkts=1, save_backs=0, unaccounted=0) wrx=1 c2s_wire=0B c2s_pkts=0 upload_chunks=[] unaccounted=0
  CLIENT cid=3 role=joiner cstates=[(0, 1), (1, 2), (2, 3), (3, 4)] wtx=162 s2c_wire=5131B s2c_uncomp=7663B (ratio=0.670, af=1, 1b=154, 2b=7, pkts=415, save_backs=1, unaccounted=0) wrx=49 c2s_wire=1891B c2s_pkts=53 upload_chunks=[255, 255, 255, 255, 255, 155] unaccounted=0
    C2S 0x68 JoinGame token=1 ver=0x0E c1=0xED5DCC50 c2=0x91A519B6 class=1 char='MpTankJoin' locale=0

  === D2S TRANSFER CHECKS ===
  D2S host_upload_6c cid=1 ok=True got=1430B ref=1430B sha256=1a3e95eb2b1f8c0e chunks=[255, 255, 255, 255, 255, 155]
  D2S join_upload_6c cid=3 ok=True got=1430B ref=1430B sha256=a3dc14460cbfb3f5 chunks=[255, 255, 255, 255, 255, 155]
  D2S host_saveback_b3 cid=1 ok=True got=1430B ref=1430B sha256=5ab1aca732745675 chunks=[1430, 1430]
  D2S join_saveback_b3 cid=3 ok=True got=1430B ref=1430B sha256=951fe6d05570c9a5 chunks=[1430]
  ...
  NEGATIVE_CONTROLS corrupt_s2c_comp_byte_caught=True hdr_0x80_threshold_caught=True corrupt_c2s_0x6c_byte_caught=True
  RESULT OK
  ```
  - **Exact S2C wire framing & Huffman parity:** all `396/396` `NetSendToClient@0x0052B330` calls produced byte-identical `FogSelectSend` (`0x006C3410` → `ws2_32!send`) wire output matching `frame_s2c_tcp` (`3` raw `AF 01` bypasses, `376` 1-byte headers `< 0xF0`, `17` 2-byte headers `>= 0xF0` including `F0 F8` = 248 B, `F0 F9` = 249 B, `F0 FA` = 250 B, `F0 FF` = 255 B, `F1 00` = 256 B; `12,170` wire B → `18,307` uncompressed B = `0.665` overall ratio), decoding cleanly through `S2CStreamUnframer` into `942` S2C packets across `62` distinct opcodes (`0` framing errors, `0` Huffman bit-remainder errors, `0` unaccounted bytes). All `25/25` live client-side `HuffmanDecompress` calls (`HDEC`) matched `tools/netmsg.py:huffman_decompress` bit-for-bit, and all 5 live process memory tables (`g_NetHuffBitLens`, `g_NetHuffBitMasks`, `g_NetHuffCodes`, `g_NetHuffDecPtrs`, `g_NetHuffDecPool`) matched their expected SHA-256 digests (`HUFFTBL`).
  - **Exact C2S raw framing & `.d2s` upload/save-back parity:** all `3,854` raw `ws2_32!recv` bytes (`1,963` B host `cid=1`, `0` B probe `cid=2`, `1,891` B joiner `cid=3`) decoded into `99` C2S packets across `16` distinct opcodes (`0x67`, `0x68`, `0x69`, `0x6B`, `0x6C`, `0x6D` pre-game/system + `10` in-game opcodes `0x03`, `0x13`, `0x15`, `0x2F`, `0x30`, `0x31`, `0x40`, `0x58`, `0x59`, `0x60`) with `0` unaccounted bytes. Reassembled `C2S 0x6C` upload chunks (`[255, 255, 255, 255, 255, 155]` with 1-byte trailing uninitialized stack pad `0xBA`/`0x67`) matched `in-host.d2s` (`1a3e95eb…`) and `in-join.d2s` (`a3dc1446…`) byte-for-byte; reassembled `S2C 0xB3` save-back chunks matched `out-host.d2s` (`5ab1aca7…`, after `2` complete save-backs: throttled post-joiner-leave + host `0x69` exit) and `out-join.d2s` (`951fe6d0…`, drained on joiner `0x69` exit) byte-for-byte.
  - **Live refinements discovered & verified against the binary:**
    1. **Joiner TCP reachability probe (`cid=2`):** clicking OK in the TCP/IP Join Game IP box opens an initial TCP connection (`cid=2`) to port `4000`, receives raw `AF 01` (`2` B), sends `0` C2S bytes, and immediately closes (`WRX n=0`, `DISC cid=2`, synthetic `Q0 op=0x70`) before presenting the character-select screen; clicking OK on character select opens the actual game connection (`cid=3`) that sends `C2S 0x68` and enters the game.
    2. **`C2S 0x68` Expansion `mode_const1` carry correction:** `0x2185EDD6 + 0xCBD7DE7A mod 2^32 = 0xED5DCC50` (`0x00477F97..0x00477FA1`), correcting Phase 2's typo `0xED5CCC50` in [net/0005](0005-lan-join-handshake.md).
    3. **`C2S 0x67` `game_type` mapping correction:** local TCP/IP Host runs with `g_GameType = 8` and sends `game_type = 2` (`0x00477CB9..0x00477CE3`, matching ADR-0008's `game+0x6A == 2`), whereas `g_GameType = 0` sends `3` (SP) and `g_GameType = 6` sends `1` (Open Host).
    4. **Exact `C2S 0x69` exit wire order:** because `SrvLeaveGame69@0x005303D0` queues `0x05` and `0x06` into the client batch queue while sending `0xB3` and `0xB0` directly via `NetSendToClient(flags=0)` before the final `ClientFlushPackets` (`0x005304A6`), the actual S2C wire sequence on clean exit is `S2C 0xB3` (all remaining chunks) → `S2C 0xB0` (`03 20 80`) → flushed `S2C 0x05 0x06` (`03 61 08`) → `DISC` (`Q0 0x70`).
  - **Negative controls:** corrupting 1 compressed S2C byte (`corrupt_s2c_comp_byte_caught=True`), re-framing a 160-byte payload with a `0x80` header threshold instead of `0xF0` (`hdr_0x80_threshold_caught=True`), and mutating 1 byte of the `0x6C` `.d2s` upload (`corrupt_c2s_0x6c_byte_caught=True`) all fail `check-lan-wire` (verified both live in `check-lan-wire.txt` and in `tools/test_netmsg.py`).
- **Conclusion:**
  - **Raised to `[C]` (`run:2026-12-20-lan-wire`):** live S2C TCP framing (`AF 01` raw bypass, `0xF0` 1-/2-byte headers, static Huffman compression/decompression, `CltRecvThread` `0xAF` mode flip, raw uncompressed C2S stream over TCP) in [net/0004](0004-wire-framing-huffman.md); the full offline TCP port-4000 LAN join handshake (`FogSelectServerStart` on port `4000`, `cid=2` reachability probe, `C2S 0x67`/`0x68`/`0x6C`/`0x6B`/`0x6D`/`0x69`, synthetic `0x70`, `S2C 0xAF`/`0x01`/`0x00`/`0x02`/`0x03`/`0x04`/`0xB3`/`0xB0`/`0x05`/`0x06`, `client->state` `0 → 1 → 2 → 3 → 4`, `.d2s` upload and throttled + exit save-back parity) in [net/0005](0005-lan-join-handshake.md); and **`51` symbols** (`43` functions and `8` data tables/globals) raised `I → C` in `re/symbols.csv` (`fn:sub_0052B330_NetSendToClient@0x0052B330`, `fn:sub_006C03A0_FogServerSend@0x006C03A0`, `fn:sub_006C08A0_FogServerRecvFrame@0x006C08A0`, `fn:sub_005303D0_SrvLeaveGame69@0x005303D0`, `run:2026-12-20-lan-wire`).
  - **Kept at `[I]` (`fn:sub_0045C6D0_CltHandleJoinRejectB4@0x0045C6D0`, `fn:sub_0052E9B0_SrvHandleGameList6A@0x0052E9B0`, `run:2026-12-20-lan-wire`):** unreached refusal paths (`S2C 0xB4` reasons `0x01..0x1A`, `total_size >= 0x2000` cap, `0x6C` trailing empty chunk when `total_size % 255 == 0`, `>= 3` `0xB3` send-failure drop, `NetSendToClient` `flags == 2`, `0xAF 0x81` custom-table branch, `g_NetMode == 2` simulated-lag loopback, `0x6A`/`0xB2`, `0x6E`, `0x6F`, `0xB1`, IOCP server path, and the `10` `net/framing` symbols not directly hit on slot 1: `HuffmanInit`, `HuffmanBuildTables`, `CltSendJoinGame68`, `CltHandleJoinRejectB4`, `CltSendGameListQuery6A`, `SrvSendGameListB2`, `SrvHandleGameList6A`, `SrvHandleDrop6E`, `SrvOnLoopbackSend`, `CltSendLoopbackInitAF`).
