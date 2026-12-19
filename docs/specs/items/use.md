---
spec: items/use
status: reviewed
target: Diablo II LoD 1.14d, Game.exe sha256 631066c1649c4ea9…
depends_on: [rng, data/calc, stats/aggregate, stats/states, items/inventory, quests/travel]
consumed_by: [items/inventory, stats/states, quests/travel, items/quest-drops, skills/catalogue]
tags: {C: 86, I: 47, L: 7}
updated: 2026-12-19
---

# Item use: the requests, the dispatch by use kind, potions and their draws

## Purpose

What the server does when a player uses an item. A client request (packet `0x20`, `0x26`, `0x27` or `0x61`) reaches the
item's use entry, chosen by a `Books` row or `Misc.pSpell`; the entry changes stats or lists, opens a menu or ends in an
identification; the request's handler then uses the item up or does not. This page also holds the gate every client
request passes and the order of requests in one drain. The scope is the server's outcomes, in game frames
([ADR-0025](../../adrs/0025-scope-item-use-inventory.md)). Slots, moves, pickup, drops and a ground item's life are
[items/inventory](inventory.md); the town portal's own body is [quests/travel § G](../quests/travel.md#g-town-portals).

```mermaid
flowchart LR
  req["request 0x20, 0x26, 0x27, 0x61"] --> gate["SrvPacketDispatch: the gate"]
  gate --> h["the handler's item tests"]
  h --> caller["PlayerUseInvItem, PlayerUseBeltItem,<br/>PlayerUseItemOnItem, MercGiveCursorItem"]
  caller --> iu["ItemUse: the kind"]
  iu --> entry["g_ItemUseFns entry 1..11"]
  entry --> caller2["the caller: use up, or not"]
```

## Entry points

| When | Function | Tag |
|---|---|---|
| Client packet `0x20`, use an inventory item (13 bytes: guid, x, y) | fn:sub_0054B1E0_Pkt20UseInvItem@0x0054B1E0 → fn:sub_0055E170_PlayerUseInvItem@0x0055E170 | [C] the handler and its call: 12 `PKT` `0x20` each run one `UP0` before their `PKR`, the handler is the packet table's row `0x20`, objdump reads its call (run:2026-11-04-inventory-2, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h)); the length and fields as § B |
| Client packet `0x26`, use a belt item (13 bytes: guid, the mercenary flag) | fn:sub_0054B560_Pkt26UseBeltItem@0x0054B560 → fn:sub_00562390_PlayerUseBeltItem@0x00562390 | [C] the handler and its call: 6 `PKT` `0x26`, five with a `UP0` before their `PKR` (one refused), row `0x26` of the table, objdump reads the call (run:2026-11-04-inventory-2, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h)); the length and fields as § B |
| Client packet `0x27`, an item on an item (9 bytes: target guid, used guid) | fn:sub_0054B280_Pkt27ItemOnItem@0x0054B280 → fn:sub_00561ED0_PlayerUseItemOnItem@0x00561ED0 | [I] |
| Client packet `0x61`, the mercenary button (3 bytes) | fn:sub_0054D430_Pkt61MercItem@0x0054D430 → fn:sub_0054D230_MercGiveCursorItem@0x0054D230 | [C] `Pkt61MercItem` to `MercGiveCursorItem` (122 cases, § B; run:2026-11-16-sweep2-s4e-emu) and `MercGiveCursorItem`'s type tests on 4 live requests (run:2026-11-15-sweep8-single, D5); [I] the identified and `0x100` checks and `CursorItemConsume` regardless of `ItemUse`'s return (0x0054D3FD–0x0054D406) |
| Skill do 113 reaches the first two as well ([skills/catalogue N3](../skills/catalogue.md)) | fn:sub_005BF3D0_SkillDo113UseBookScroll@0x005BF3D0 | [C] direct calls of both, read by objdump beside the first reading ([items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h)) |

## Inputs

### Tables

| Anchor | Used for |
|---|---|
| tbl:Misc.txt:pSpell | the use kind when no `Books` row gives one |
| tbl:Misc.txt:useable | required by packets `0x20` and `0x26` (§ I) |
| tbl:Misc.txt:len, tbl:Misc.txt:state, tbl:Misc.txt:stat1, tbl:Misc.txt:calc1 | the amount rules (§ F, § G) |
| tbl:Misc.txt:cstate1, tbl:Misc.txt:cstate2 | kind 6 |
| tbl:Misc.txt:spellicon, tbl:Books.txt:SpellIcon | the identify prompt's icon |
| tbl:Books.txt:pSpell, tbl:Books.txt:BookSkill, tbl:Books.txt:ScrollSkill | the kind and the skill argument of a tome or scroll |
| tbl:ItemStatCost.txt:ValShift, tbl:ItemStatCost.txt:maxstat | the amount's shift, the instant cap |

The rows per kind are [Misc § Item-use columns](../../tables/Misc.md#item-use-columns-plan-0060-phase-0). The `calc`
columns are bytecode ([data/calc](../data/calc.md)); `eval` below is `ITEMS_EvalCalc`, and a blank offset evaluates to 0.

### Runtime state

| State | Type | Source |
|---|---|---|
| user's seed | `unit+0x20`, Seed64 ([rng](../rng/README.md)) | the unit that uses the item; the mercenary when `0x26`'s flag or `0x61` makes it the user |
| game frame | i32, `Game+0xA8` | the current frame |
| item flag 4 | bit of the item's flags | "use mark": set by `ItemUse`, cleared by `InvClearUseMarks` |
| user's list of a state | the stat list `UNIT_FindStatListByState` returns | the running potion of that state |

### Constants

| Name | Value | Anchor | Tag |
|---|---|---|---|
| `g_ItemUseFns` | 31 `{test, use}` pairs; `use` in entries 1..11 only, `test` in entry 1 only | data:g_ItemUseFns@0x00741790, [Misc](../../tables/Misc.md#the-use-dispatch-pspell-selects-a-g_itemusefns-entry) | [C] |
| exempt opcodes | `0x14`, `0x15`, `0x3C`, `0x43`, `0x66` | 0x0054D7DC, run:2026-11-04-ground-emu, run:2026-11-04-lock-scan | [C] (ADR-0021, ADR-0029 § c): they reach the import's call |
| refused state, modes | state 54; modes 0 and `0x11` | fn:sub_0054D750_SrvPacketDispatch@0x0054D750, run:2026-11-04-ground-emu | [C] (ADR-0015) |
| request position reach | 50 per axis, as `u16`: refused when `abs(pos − u16(v)) > 50`, signed, with a 32-bit `neg`, so a difference of −2³¹ passes; `pos` is the static path's dwords for unit types 2, 4, 5, else the dynamic path's `u16`, 0 with no path; the 50 is the callers' `EBX` | fn:sub_00548EF0_PktPosFar@0x00548EF0, 0x0054B222, 0x0054B602 | [C] (ADR-0021) (family `pos`, 1 500 cases, run:2026-11-16-sweep2-s4e-emu, [items/0013 § 12](../../findings/items/0013-grids-belts-stacks.md#12-plan-0066-batch-s4e-part-3-the-request-handlers-and-the-pickup-under-emulation-run2026-11-16-sweep2-s4e-emu)) |

## Algorithm

### How to read the tags

The evidence for one statement can be of four kinds, and each is named at the statement.

- **`[C]` (ADR-0021)**, the use emulation (run:2026-11-03-use-emu) (7 320 cases, 11 families, 0 mismatches, 0 stops): the code's map from declared
  scratch bytes up to a named callee's entry. **The callee and everything after it are not covered**, "after, `[I]`". Not a
  run of the game, and not what the game stores at those offsets or when the code runs. A family's cases end at the
  entry's first callee, so 0 mismatches holds that far. [C] (fn:sub_005BF240_ItemUse@0x005BF240, run:2026-11-03-use-emu)
- **`[C]` (ADR-0021, ADR-0029 § c)**, the lock scan (run:2026-11-04-lock-scan): the gate's passes stop at the call instruction of an import,
  and nothing after that call is covered. [C] (0x0054D7DC, run:2026-11-04-lock-scan)
- **`[C]` live**, the second inventory run (run:2026-11-04-inventory-2) and the sweep-8 single-client run
  (run:2026-11-15-sweep8-single): 17 stock potion uses by one Sorceress in one process (one seed chain, no forced
  state), plus `h2` (4 separating blends across pairs of different tiers below the maximum, 6 fresh-list uses and 2
  maximum-mana frees) and `h3` (6 flagged `0x26` and 4 `0x61` hireling potion requests). In run:2026-11-04-inventory-2
  it rests on two different grounds: the **stored rate** of the 16 fresh-list uses
  on the **a-priori table** committed before the kept sessions; the **two draws, their seeds and the doubled amount** on the
  model evaluated **per case on the log's inputs**, so that check is of the code against its reading on inputs the log
  gives, not blind to them, and it says nothing of which inputs occur. [C] (run:2026-11-04-inventory-2,
  run:2026-11-15-sweep8-single, 0x005BE525, 0x005BE6CF)
- **`[I]`**: a code reading no case reaches, with the addresses read. (fn:sub_0055E170_PlayerUseInvItem@0x0055E170)

### A. The drain and the gate

```mermaid
flowchart TD
  op["opcode"] --> e0{"0, above 0x66,<br/>or empty row?"}
  e0 -->|yes| r3["return 3"]
  e0 -->|no| ex{"0x14, 0x15, 0x3C,<br/>0x43, 0x66?"}
  ex -->|yes| pass["IsBadCodePtr call,<br/>the row pushed"]
  ex -->|no| o41{"0x41?"}
  o41 -->|yes| m11{"mode 0x11?"}
  m11 -->|yes| pass
  m11 -->|no| r0["return 0"]
  o41 -->|no| st{"state 54, or<br/>mode 0 or 0x11?"}
  st -->|yes| r0
  st -->|no| pass
  pass --> after["after the call:<br/>not covered"]
```

```
A1. Drain (queue 1, FIFO, all clients and games):                    [C] queue 1 popped until −1, each message to SrvProcessClientMessage, its one call of SrvPacketDispatch, the return read by neither frame (0x0052D02C–0x0052D034, 0x0053F459, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h)); [I] FIFO, all clients and games, the lock (fn:sub_006BEAD0_NetQueuePop@0x006BEAD0, fn:sub_0053F3D0_SrvProcessClientMessage@0x0053F3D0, 0x0053F45E)
      while a packet pops:
        lock the client's game
        r: i32 ← SrvPacketDispatch(packet)
        ; r is discarded: the next instructions are mov ecx, esi; call 0x0052DA90, with no test of eax

A2. SrvPacketDispatch(op: u8, …) → i32:
      if op = 0 or op > 0x66 or row(op) is empty: return 3           [C] (ADR-0015) (family dispatch, fn:sub_0054D750_SrvPacketDispatch@0x0054D750, run:2026-11-04-ground-emu)
      if op ∈ {0x14, 0x15, 0x3C, 0x43, 0x66}: pass                   [C] (ADR-0021, ADR-0029 § c) (0x0054D7DC, run:2026-11-04-lock-scan)
      else if op = 0x41: pass if mode = 0x11, else return 0          [C] (ADR-0015) for the return; the pass as the line above, one case, state 0 (0x0054D7DC, run:2026-11-04-ground-emu)
      else if the player has state 54 or mode ∈ {0, 0x11}: return 0  [C] (ADR-0015) (fn:sub_0057EEC0_PlayerModeAllowed@0x0057EEC0, run:2026-11-04-ground-emu)
      else: pass                                                     [C] (ADR-0021, ADR-0029 § c) (0x0054D7DC, run:2026-11-04-lock-scan)
      pass: call IsBadCodePtr(row(op).fn)                            ; the emulated pass stops at this call
      if it returned non-zero: fatal                                 [I] (0x0054D7E6)
      return row(op).fn(…)                                           [C] (0x0054D818; run:2026-11-04-inventory-2: 178 `PKT` lines entered at their opcode's row of g_SrvPacketTable, return address 0x0054D81A, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h))
```

- A1. [I] **Two item requests in one drain run in arrival order, to completion, and see each other's results**: `0x17` then
  `0x16` on the same item finds it on the ground already; a second `0x19` finds a full cursor. Across clients it is arrival
  too. No item request is reordered, batched or rate-limited. Scope: `SrvProcessClientMessage`, `SrvPacketDispatch` and
  `PlayerModeAllowed`'s bodies, not each handler's whole closure. (fn:sub_0054D750_SrvPacketDispatch@0x0054D750,
  fn:sub_0053F3D0_SrvProcessClientMessage@0x0053F3D0, [items/0014 § 4](../../findings/items/0014-ground-items.md#4-one-drain))
- A1. [C] **A "refusal" return (2, 3) has no effect beyond the handler's own**: neither `SrvProcessClientMessage` nor the drain loop reads the dispatch's return. So in this spec a handler "returns 3" with
  nothing further, and whatever the handler already did stands. (0x0053F459, 0x0053F45E, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h))
- A1. [I] **What leaves the drain** is a pickup out of reach: it starts a walk, and the pickup runs in a later frame's mode
  pass ([items/inventory § I](inventory.md#i-pickup)). The other item handlers of §§ B and [items/inventory § D](inventory.md#d-the-requests),
  as read, do their moves in the handler; their callees' queued events and marks reach clients later and were not
  followed. (fn:sub_00548A50_InteractWalkTo@0x00548A50, 0x00580E73, 0x00553380)
- A2. [C] (ADR-0015) The refusals, 428 cases over each opcode 0..`0x68`, `0x80`, `0xFF` × mode 1, 0, `0x11` and state 54 at mode 6: control
  `nogate` fails 258, `noexempt` 15. (fn:sub_0054D750_SrvPacketDispatch@0x0054D750, run:2026-11-04-ground-emu)
- A2. [C] (ADR-0021, ADR-0029 § c) **The passes reach the `IsBadCodePtr` call with the opcode's table row pushed**, 106 of 106; the next
  row's word matches 0, and the 106 hold 91 distinct words. `0x41` in mode `0x11` is one case, at state 0. **After that call, all
  `[I]`: the import's result, the fatal branch, the handler's call.** The import (slot `0x006CC34C`, `KERNEL32!IsBadCodePtr`) is a
  stop at its call instruction: no value is given and nothing after it runs. What it does is not evidenced.
  (0x0054D7DC, run:2026-11-04-lock-scan, run:2026-11-04-ground-emu, data:g_SrvPacketTable@0x006E0D18)
- A2. [I] Not reached: `Game+0x1DC4` above 1, where the gate first overwrites that word with a callee's return (`0x00410A80`).
  (0x0054D7C0, 0x0054D7CE)
- A2. [C] The gate draws nothing on this path: `PlayerModeAllowed(1, 0, 0)` returns before its RNG line because its second
  argument is 0 (0x0057EEFB, 0x0057EFF2), and from there no draw is reachable; the
  player's seed is the same at every `PKR` and the next `PKT`, 175 of 175, which agrees. (0x0057EEFB, 0x0057EF75, run:2026-11-04-inventory-2, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h))

### B. The use requests

Each handler's tests, in order, before its caller function. All "returns" are discarded at the drain (A1).

| Packet | Tests | Tag and anchor |
|---|---|---|
| `0x20` | Length 13, else 3. `PktInvItemBad` (the item exists, mode 0, and `0x0063AD50` finds it with the player), then `PktPosFar` (each axis of the player's position within 50 of the packet's x and y, as `u16`); either's non-zero is returned. A refusal flagged by the use function returns 3 | [C] (ADR-0021) to `PlayerUseInvItem(guid, x, y, &flag)` (354 cases at the call; run:2026-11-16-sweep2-s4e-emu, [items/0013 § 12](../../findings/items/0013-grids-belts-stacks.md#12-plan-0066-batch-s4e-part-3-the-request-handlers-and-the-pickup-under-emulation-run2026-11-16-sweep2-s4e-emu)); [I] the 3 on a flagged refusal, after the call (fn:sub_00549150_PktInvItemBad@0x00549150, fn:sub_00548EF0_PktPosFar@0x00548EF0, 0x0054B222) |
| `0x26` | Length 13. Fields: guid (`+1`), flag (`+5`). The position tested and passed is the player's own, so for a player (a dynamic path) the distance test holds with any input; a unit on a static path with a coordinate above `0xFFFF` can fail it. `PktBeltItemBad` wants mode 2 and an owned item | [C] (ADR-0021) to `PlayerUseBeltItem` (493 cases at the call; control `spec_anypos` separates 127; run:2026-11-16-sweep2-s4e-emu, [items/0013 § 12](../../findings/items/0013-grids-belts-stacks.md#12-plan-0066-batch-s4e-part-3-the-request-handlers-and-the-pickup-under-emulation-run2026-11-16-sweep2-s4e-emu)); [I] a flagged refusal's 3 after the call (fn:sub_005492F0_PktBeltItemBad@0x005492F0, 0x0054B560) |
| `0x27` | Length 9. `+1` is the target, `+5` the used item; both must pass `PktOwnedItemBad`, `+1` first, which passes an owned item or else the player's cursor item | [C] (ADR-0021) to `PlayerUseItemOnItem` (577 cases at the call; control `owned_only` separates 26; run:2026-11-16-sweep2-s4e-emu, [items/0013 § 12](../../findings/items/0013-grids-belts-stacks.md#12-plan-0066-batch-s4e-part-3-the-request-handlers-and-the-pickup-under-emulation-run2026-11-16-sweep2-s4e-emu)); [I] a flagged refusal's 3 after the call (fn:sub_00549220_PktOwnedItemBad@0x00549220, 0x0054B280) |
| `0x61` | Length 3; expansion games only (`game+0x70`), else 3. Then `PlayerIsBusy` and `InteractIsPlayer` both non-zero return 3; no inventory returns 3. With a cursor item that is not a quest item (Items `+0x12A`; a quest item returns 0) the mercenary path runs; the player must have no used skill (the skill block at `player+0xA8` with a non-zero `+0x10` returns 0) and be alive (`UnitIsDead`, the `+0xC6` bit 0), and the pet alive: the unit of the first type-7 node whose bit 0 is clear, only when the pet-type count is above 7; its room must be in the player's room's near list (`0x0065A590`); each failure returns 0. With no cursor item a non-zero `u16` at `+1` is passed with the player to a second handler (`0x0054D130`), a zero returns 0 | [C] (ADR-0021) to `MercGiveCursorItem` (122 cases) and the second handler (30 cases; `0x0054D130`), family `merc`, 3 000 cases; each test's control separates (0x0054D430, fn:sub_0054D230_MercGiveCursorItem@0x0054D230, run:2026-11-16-sweep2-s4e-emu, [items/0013 § 16](../../findings/items/0013-grids-belts-stacks.md#16-plan-0066-batch-s4e-part-5c-the-mercenary-button-itemuse-after-its-entries-itemskillqtyadjust-and-the-routes-past-invitemremove-run2026-11-16-sweep2-s4e-emu)) |

### C. The dispatch: `ItemUse`

```mermaid
flowchart TD
  a["user type 0 or 1,<br/>item type 4?"] -->|no| ref["return 0"]
  a -->|yes| b{"book or scroll<br/>with a Books row?"}
  b -->|"yes, +0x04 > 0"| k1["kind ← Books +0x04,<br/>skill ← Books +0x0C"]
  b -->|"yes, +0x04 ≤ 0"| k2["kind ← pSpell,<br/>skill ← Books +0x0C"]
  b -->|no| k3["kind ← pSpell,<br/>skill ← −1"]
  k1 --> c{"kind in 1..30,<br/>slot not empty?"}
  k2 --> c
  k3 --> c
  c -->|no| r0["return 0"]
  c -->|yes| d{"a test, and<br/>flag 4 clear?"}
  d -->|yes| t["test(item, 0, x, y, skill)"]
  d -->|no| u["set flag 4;<br/>use(item, arg2, x, y, skill)"]
```

```
C1. ItemUse(user, item, arg2, x: i32, y: i32) → i32:                 [C] (ADR-0021) (all of C1a–C1e; fn:sub_005BF240_ItemUse@0x005BF240, 0x005BF27C–0x005BF2D1, run:2026-11-03-use-emu)
 C1a. if user is null, user.type ∉ {0, 1}, item is null or item.type ≠ 4: return 0
 C1b. skill: i32 ← −1;  kind: i32 ← none
      if ITEMS_UnitIsType(item, 18) or ITEMS_UnitIsType(item, 22):
        row ← Books[item suffix word +0x3E]
        if row exists:
          skill ← row[+0x0C]
          if row[+0x04] > 0: kind ← row[+0x04]                       ; a Books row wins over pSpell
 C1c. if kind = none: kind ← Misc[item].pSpell                       ; skill keeps +0x0C or −1
 C1d. if kind < 1 or kind ≥ 31 or the slot is empty: return 0
 C1e. if the slot has a test and item flag 4 is clear:
        ends at test(item, 0, x, y, skill)
      else:
        item flag 4 ← 1
        ends at use(item, arg2, x, y, skill)
C2. After either boundary:                                           [C] (ADR-0021) the marks and the returns, family `c2`, 2 500 cases with the stock entries run (run:2026-11-16-sweep2-s4e-emu, [items/0013 § 16](../../findings/items/0013-grids-belts-stacks.md#16-plan-0066-batch-s4e-part-5c-the-mercenary-button-itemuse-after-its-entries-itemskillqtyadjust-and-the-routes-past-invitemremove-run2026-11-16-sweep2-s4e-emu)); [I] message 0x7C and a use return other than 0 or 1 (0x005BF320–0x005BF34C, 0x005BF38C–0x005BF3B6)
      a test returning 0, or a use returning 0: InvClearUseMark, message 0x7C
      a test's non-zero leaves the marks
      after any test ItemUse returns 0;  otherwise the use's own return
      ; a test returning 0 is a branch no stock entry takes: kind 1's test returns 1 on both its paths (0x005BE16F)
```

- C1. [C] (ADR-0021) Family `dispatch`, 600 cases: 44 at the `test`, 226 at the `use` of 10 kinds, 330 refusals or empty slots. Only kind 1 has
  a test, and it returns 1 (§ H1). Kinds 4 and 12..30 hold no stock row; kind 4's `use` is an address in the table and the
  empty ones return 0. Kinds 2, 6, 9, 10 and 11 are reached only at their entry, through this family.
  (fn:sub_005BF240_ItemUse@0x005BF240, data:g_ItemUseFns@0x00741790, run:2026-11-03-use-emu)

### D. Consumption, in the callers

A use entry does not remove the item. The caller does, by `ItemUse`'s return. No emulated family enters these four
caller functions; live runs logged § F's potion outcomes and D3's and D5's hireling potion tests, and the rest is a
code reading.

```mermaid
flowchart TD
  iu["ItemUse(item, item, x, y)"] --> nz{"non-zero?"}
  nz -->|"yes, a book with a skill<br/>and stat 70 above 0"| bk["stat 70 − 1, messages,<br/>SkillQtyDec; no removal"]
  nz -->|"yes, anything else"| sk["SkillFindByOwner: quantity − 1;<br/>then the removal"]
  nz -->|no| q{"code ass, xyz,<br/>tr2 or toa?"}
  q -->|yes| qq["its own branch"]
  q -->|no| none["return 0,<br/>nothing used"]
```

```
D1. PlayerUseInvItem (packet 0x20), in order:                        [I] (all of D1; fn:sub_0055E170_PlayerUseInvItem@0x0055E170, 0x0055E170–0x0055E25D, 0x0055E263–0x0055E2F0)
      InvClearUseMarks(player)
      find the item;  a cursor item refuses
      mode 0 and useable, else the refuse flag
      a book with stat 70 below 1: return 0
      InteractIsPlayer non-zero: return 0
      r ← ItemUse(item, item, x, y)
      if r ≠ 0:
        if a book with a skill and stat 70 above 0:
          stat 70 ← stat 70 − 1; its messages; SkillQtyDec              ; no removal
        else:                                                           ; a scroll, a potion
          s ← SkillFindByOwner
          if s: quantity − 1; at 0 or below, cleared from the right hand when it is there
          InvItemConsume(item)
      if r = 0: the quest codes (D2);  any other code returns 0 with nothing used

D2. Quest codes, with r = 0 (not through pSpell):                    [I] (0x0055E263, 0x20737361, 0x207A7978, 0x20327274, 0x20616F74)
      ass  state 9/5:                 +1 stat 5
      xyz  state 20/5:                +0x1400 stat 7
      tr2  state 37/8 and not 37/7:   the resistance bonus
      toa  the stat reset
      each removes the item when it applies

D3. PlayerUseBeltItem (packet 0x26), in order:                       [I] (all of D3 except as tagged; fn:sub_00562390_PlayerUseBeltItem@0x00562390, 0x0056245B–0x0056249D, fn:sub_0055EDC0_BeltColumnShift@0x0055EDC0)
      clear marks;  find;  a cursor item refuses
      mode 2 and useable, else the flag
      InteractIsPlayer non-zero: return 0
      if the packet's flag, a player user and an expansion game:
        the item must be of type 76, 81 or 80, else 0                [C] (fn:sub_00562390_PlayerUseBeltItem@0x00562390, 0x00562453, 0x00562464–0x00562486, fn:ITEMS_UnitIsType@0x00629BB0, run:2026-11-15-sweep8-single) ; hpot (rpot by Equiv1), wpot, apot; not mpot, 77
        the pet of type 7, when there is one, becomes the user       [C] with a live hireling (run:2026-11-15-sweep8-single); [I] no pet (0x00562499)
      r ← ItemUse
      if r ≠ 0: the skill's quantity as in D1;  BeltItemConsume;  BeltColumnShift(x & 3)
      ; the shift moves each remaining item of that column down; the column's items stay at rows in their order

D4. PlayerUseItemOnItem (packet 0x27):                               [I] (all of D4; fn:sub_00561ED0_PlayerUseItemOnItem@0x00561ED0, 0x00561F60–0x005621F4)
      the marks are not cleared before ItemUse                       ; flag 4 from the first request stands
      a used item in the belt must be of type 22, else the flag
      if the target's mode is neither 0 nor 1:                       ; does not reach ItemUse
        a used item in the belt is removed anyway
        a book in the inventory loses a charge, floored at 0
        nothing is identified
      a book of 0 charges refuses
      r ← ItemUse(used, target, 0, 0)
      if r ≠ 0: use one up:
        a belt item: SkillQtyDec, BeltItemConsume                    ; the column is NOT shifted here
        a book: stat 70 − 1
        an inventory scroll: the removal
      the marks are cleared after the consumption and on the refusals

D5. MercGiveCursorItem (packet 0x61):                                [I] (all of D5 except as tagged; fn:sub_0054D230_MercGiveCursorItem@0x0054D230, 0x0054D3FD–0x0054D406, fn:sub_0055EEA0_CursorItemConsume@0x0055EEA0)
      with a cursor item identified, without flag 0x100, of type 76, 81 or 80:   [C] the type tests 76, 81, 80 in order on passing items (fn:sub_0054D230_MercGiveCursorItem@0x0054D230, fn:ITEMS_UnitIsType@0x00629BB0, run:2026-11-15-sweep8-single)
        ItemUse(item, item, 0, 0) with the mercenary as the user     ; EDX from the function's ECX
        CursorItemConsume(item)                                      ; whatever ItemUse returned
```

- D3, D5. [C] **Hireling potion types in play (H3).** In session `h3` (expansion game, hireling alive;
  run:2026-11-15-sweep8-single), flagged `0x26` requests tested types 76 (`hpot`), 81 (`wpot`) and 80 (`apot`) in that
  order, stopping at the first pass: `hp1` and `rvs` (`rpot`, `Equiv1` `hpot`) passed at 76, `wms` (shifted into box 1
  after `hp1`) passed at 81, `yps` passed at 80, each reaching `ItemUse` with the hireling (unit type 1) as user, and
  `mp1` (`mpot`, 77) failed all three twice and returned 0 without reaching `ItemUse` (6 flagged requests, 2 separating,
  0 mismatches, contradicting `src:arreat-summit-potions`). On `0x61` (each page-0 potion on the cursor, clicked on the
  hireling's portrait), `hp1` and `rvs` passed at 76, `wms` at `[76 F, 81 T]` and `yps` at `[76 F, 81 F, 80 T]`; the
  `mp1` click logged no `0x61` request and dropped the potion on the ground (`0x17`).
  (fn:sub_00562390_PlayerUseBeltItem@0x00562390, 0x00562453, fn:sub_0054D230_MercGiveCursorItem@0x0054D230,
  fn:ITEMS_UnitIsType@0x00629BB0, run:2026-11-15-sweep8-single,
  [items/0015](../../findings/items/0015-harness-inventory.md#plan-0065-phase-1-h2-and-h3-run2026-11-15-sweep8-single-lanen65h))
- D5. [I] **Why the `mp1` portrait click sent no `0x61`:** the client's own three-type test at 0x0049356E refusing
  `mpot` before any `0x61` request reaches the server ([items/0017 H3](../../findings/items/0017-community-cross-check.md#the-doubling)),
  so `MercGiveCursorItem`'s server refusal of `mpot` is behind the stock client. (0x0049356E,
  fn:sub_0054D230_MercGiveCursorItem@0x0054D230, run:2026-11-15-sweep8-single)

- D. [C] **What clears the marks.** `InvClearUseMarks` has 36 direct calls, 35 of them in 24 other functions (the raw scan; no abs32 reference): `PlayerUseInvItem` and `PlayerUseBeltItem` before `ItemUse` (D1, D3), `PlayerUseItemOnItem` only after it (D4), and the moves: `PickupToInv`, `PickupToCursor`, `CursorDrop`, `InvPlaceItem`, `InvItemToCursor`, `ItemEquip`, `BodyToCursor`, both body swaps, `EquipCursorAtSlot`, `PageSwapCursor`, `StackRequest`, `ScrollIntoTome`, `ItemToBelt`, `BeltToCursor`, `BeltSwapCursor`, `BeltOverflow`, `CubeDropEmptied`, `KeyConsume`, `PlayerSwapWeapons`, `ITEMS_InsertSocket`. So a first identify's mark stands only until the next of these, and a `0x27` after one of them finds flag 4 clear and takes the test again (C1e). [I] Which side of `ItemUse` each use request clears on and which request reaches each move: the calls were listed by target, and which request reaches each was not traced past those functions. (fn:sub_0055BF50_InvClearUseMarks@0x0055BF50, 0x0055E1C1, 0x00563627, 0x00563C47, 0x00560231, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h))

### E. The kinds

| Kind | Stock rows | Effect | Draws before the first callee | Tag |
|---|---|---|---|---|
| 1 | `isc`, `ibk` | Identify, two requests (§ H1) | 0 | [C] (ADR-0021) to the first callee (fn:sub_005BE130_ItemUseIdentifyTest@0x005BE130, fn:sub_005BE230_ItemUseIdentify@0x005BE230, run:2026-11-03-use-emu) |
| 2 | `tsc`, `tbk` | Town portal, player only; refused in town and on level 136 ([quests/travel G1](../quests/travel.md#g-town-portals)) | 0 in the entry's own body, direct calls; the opened portal's three draws are [quests/travel G2](../quests/travel.md#g-town-portals) | [C] objdump: no RNG call and no LCG operand in the body; the raw scan: no LCG constant in 0x005BE290..0x005BF240 (fn:ITEMUSE_TownPortal@0x005BE290, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h)) |
| 3 | `hp1`..`hp5`, `mp1`..`mp5` | A total spread over `len`, with a chance of double (§ F) | 2 per amount slot when vitality or energy is above 0 | [C] (ADR-0021) to the first callee, and live in the scope of § F (fn:sub_005BE3F0_ItemUsePotion@0x005BE3F0, run:2026-11-03-use-emu, run:2026-11-04-inventory-2) |
| 4 | none | The kind-3 loop without the class scale and the draws (§ F) | 0 | [C] (ADR-0021) to the first callee (fn:sub_005BE7B0_ItemUseStatPlain@0x005BE7B0, run:2026-11-03-use-emu) |
| 5 | `rvs`, `rvl` | A percent of the maximum, at once (§ G) | 0 | [C] (ADR-0021) to the first callee (fn:sub_005BEAC0_ItemUseRejuv@0x005BEAC0, run:2026-11-03-use-emu) |
| 6 | `yps`, `wms` | Clear `cstate1`, `cstate2`, then as kind 9 (§ H3) | 0 in the entry's own body, direct calls | [C] as kind 2 (fn:sub_005BEF90_ItemUseCure@0x005BEF90, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h)) |
| 7 | `box` | Opens the cube; never used up (§ H2) | 0 | [C] (ADR-0021) to the first callee (fn:sub_005BF0C0_ItemUseCube@0x005BF0C0, run:2026-11-03-use-emu) |
| 8 | `elx` | Adds the item's stat 71 (§ H4) | 0 | [C] (ADR-0021) to the first callee (fn:sub_005BF060_ItemUseElixir@0x005BF060, run:2026-11-03-use-emu) |
| 9 | `vps`, `hrb` | A timed state, with the group clear (§ H3) | 0 in the entry's own body, direct calls | [C] as kind 2 (fn:sub_005BEDA0_ItemUseTimedState@0x005BEDA0, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h)) |
| 10, 11 | none | Cast skill 47 at level 1 | not read | [I] (0x005BF170, 0x005BF1F0) |

### F. Kinds 3 and 4: the amount and the two draws

```mermaid
sequenceDiagram
  participant H as handler 0x20 or 0x26
  participant P as ItemUsePotion
  participant S as user's seed
  H->>P: ItemUse, kind 3
  P->>P: v ← eval(calc), << 8, class scale
  P->>S: draw 1 RangeB(n)
  S-->>P: r1
  P->>S: draw 2 Range(100)
  S-->>P: r2
  P->>P: r2 < r1 >> 1 doubles v
  P->>P: list: new or found, end
  P->>P: event 12 at the end (slot 0)
  P->>P: the rate on the list
  P-->>H: non-zero
  H->>H: the removal
```

```
F1. ItemUsePotion(item, arg2, x, y, skill), kind 3:                  [C] (ADR-0021) to the first of the boundaries in F's first note (all of F1a–F1f; fn:sub_005BE3F0_ItemUsePotion@0x005BE3F0, run:2026-11-03-use-emu)
 F1a. len: i32 ← eval(rec.len);  state: i32 ← rec.state;  rem: i32 ← 0;  L ← none
      if len > 0:
        if state < 1 or state ≥ nStates: return 0
        L ← UNIT_FindStatListByState(user, state)
        if L: rem ← L.end − frame                                    ; can be negative
 F1b. for k in 0 ..< 3:
        s: i32 ← rec.stat[k]
        if s < 0 or s ≥ nISC: break                                  ; kind 5 continues instead
        v: i32 ← eval(rec.calc[k])
        if s ∈ {26, 74}: v ← v << 8
        if s ∈ {8, 26}:  v ← PotionManaMul(user, v);  n: i32 ← stat(user, 1)   ; energy
        if s ∈ {6, 74}:  v ← PotionLifeMul(user, v);  n ← stat(user, 3)        ; vitality
 F1c.   if s ∈ {6, 8, 26, 74} and n > 0:                             ; draws even when v is 0
          r1: u32 ← RNG.RangeB(seed: user.seed, n: n)                ; draw#1
          r2: u32 ← RNG.Range(seed: user.seed, n: 100)               ; draw#2
          if (i32) r2 < (i32) (r1 >> 1): v ← v × 2                   ; r1 >> 1 logical
 F1d.   v ← v << isc[s].ValShift
        if v ≤ 0: continue
        if s ∈ {6, 74} and user is a player: v ← GolemHealShare(user, v)     ; § H5
 F1e.   if len < 1:                                                  ; instant: no stock row of kind 3
          if isc[s].maxstat < nISC and stat(s) + v > stat(maxstat): v ← stat(maxstat) − stat(s)
          UnitAddStat(user, s, v, 0)                                 ; boundary
 F1f.   else:
          end: i32 ← frame + rem + len
          if no L: L ← the new list (F2)                             ; STATLIST_Alloc is a boundary
          SetEnd(L, end)                                             ; bit 2 when end > 0
          old: i32 ← L.base(s)
          if k = 0: UnitQueueEvent(user, 12, end, 0, 0)              ; boundary
          if len + rem > 0: STATLIST_SetStat(L, s, (old × rem + v) ÷ (len + rem), 0)   ; boundary; truncating
F1g. After the loop, when stat 6 got an amount, on a player:         [I] (0x005BE6F0–0x005BE738)
      when |stat 352 − pct| > 4:  MsgLifePct;  stat 352 ← UnitLifePct    ; life × 128 ÷ max, 128 at full
      ; no stock potion of kind 3 names stat 6; both rejuvenations do
F1h. Returns 1 when any slot reached F1e's add or passed F1f's allocation, len + rem ≤ 0 included; else 0   [C] (ADR-0021) every amount ≤ 0 returns 0, and the 1 of a refill slot with len + rem ≤ 0 and no callee (family `potret`, 2 400 cases, run:2026-11-16-sweep2-s4e-emu, [items/0013 § 15](../../findings/items/0013-grids-belts-stacks.md#15-plan-0066-batch-s4e-part-5b-the-blood-golems-heal-the-doubling-draw-kind-3s-return-and-stackrequest-run2026-11-16-sweep2-s4e-emu)); [I] the 1 after a slot reached UnitAddStat or STATLIST_SetStat (0x005BE6D4, 0x005BE6DB, 0x005BE73D)
      ; an amount the class scale, the doubling or the shift takes to ≤ 0 as i32 counts as ≤ 0
      ; so every amount ≤ 0 returns 0: C2's clear and message 0x7C, and D1 uses nothing up. A null record or a bad state also returns 0 (0x005BE41C)

F2. A fresh list:                                                    [C] for a player user: 16 fresh lists with words 2, end, user type 0 at 0x005BE602 (UAL), then STATE_Set, the callback and LinkToUnit (run:2026-11-04-inventory-2, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h)); [I] the non-player branch (0x005BE5E8–0x005BE673)
      STATLIST_Alloc(game+0x1C, 2, end, user type, user id);  its state;  STATE_Set(user, state, 1)
      a non-player user: UNIT_CancelEvents(3, 0), event 3 at frame + 1
      the remove callback STATE_DefaultRemoveCB (0x0056E900);  STATLIST_LinkToUnit(user, list, 1)
      ; the loop goes on with rem = 0, so the rate is v ÷ len

F3. PotionLifeMul(user, v: i32) → i32:                               [C] (family classmul, to the return, fn:sub_0062A5D0_PotionLifeMul@0x0062A5D0, run:2026-11-03-use-emu)
      Amazon, Paladin, Assassin:                 v + (v >> 1)        ; arithmetic shift
      Barbarian, every non-player, a null unit:  2 × v
      others (Sorceress, Necromancer, Druid):    v
F4. PotionManaMul(user, v: i32) → i32:                               [C] (family classmul, to the return, fn:sub_0062A620_PotionManaMul@0x0062A620, run:2026-11-03-use-emu)
      Amazon, Paladin, Assassin:                 v + (v >> 1)        ; arithmetic shift
      Sorceress, Necromancer, Druid:             2 × v
      others (Barbarian), a non-player, a null unit:  v
```

Step notes:

- F1. [C] (ADR-0021) The map up to the first of `UnitAddStat` (`0x005BE5C7`), `STATLIST_Alloc` (`0x005BE607`), `UnitQueueEvent` (`0x005BE6B3`), `STATLIST_SetStat`
  (`0x005BE6D4`), the golem's heal, or the return (families `stat3`, `stat4`, `stat5`; kind 4 at its own sites). What each case saw: the
  arguments, the list's end and bit 2, the seed. **Controls:** `draw1` (one draw) and `nodraw` fail 905 cases each; `half` (`r2 < r1`) 51;
  `floordiv` 120 (negative rates, from declared base rates); `sar` 20 in `classmul` (negative odd amounts, no stock input). (fn:sub_005BE3F0_ItemUsePotion@0x005BE3F0, run:2026-11-03-use-emu)
- F1. [I] What the boundaries' callees do: every effect of `STATLIST_Alloc`, `UnitQueueEvent`, `STATLIST_SetStat`, `UnitAddStat`.
  (fn:sub_005BE3F0_ItemUsePotion@0x005BE3F0, 0x005BE607)
- F1c. [C] **Live: the two draws and the doubling, 17 of 17 stock uses of kind 3**: 12 `hp1` and 5 `mp1`, a Sorceress at vitality 165 and energy 150. Each
  use made exactly two draws on the user's seed, `RangeB(n)` then `Range(100)`, `n` the vitality for `hp1` and the energy for `mp1`. The seed before, `n`,
  `r1`, `r2`, the seed after draw 2 and at the return all equal the replay, and the amount after the test is the scaled total, doubled when
  `r2 < r1 >> 1`. The user's seed chains from each use's return to the next use's entry, so no other draw on it lies between the 17. Control `onedraw` fails the
  check. Ground: per-case replay on the log's inputs (see *How to read the tags*). Uses at frames 111 to 5 034, no golem. (run:2026-11-04-inventory-2, fn:sub_005BE3F0_ItemUsePotion@0x005BE3F0, 0x005BE525, 0x005BE53B, 0x005BE544)
- F1c. [C] **Doubling by rows, as run:** in run:2026-11-04-inventory-2 `hp1` shows both outcomes, 6 doubled and 6 not, and the replay's test agrees with the logged amount in all 12, while `mp1` shows the not-doubled outcome only, 5 of 5; in session `h2` (run:2026-11-15-sweep8-single, 10 kind-3 uses across `hp1`, `hp2`, `hp4`, `hp5`, `mp1`, `mp2`, `mp3` ×2, `mp4`, `mp5`) `hp2` and `mp4` each took the doubled branch once and the other eight were not doubled (`mp1` 6 of 6 not doubled in all), all matching the replay (`inventory_check.py`, 0 mismatches). (run:2026-11-04-inventory-2, run:2026-11-15-sweep8-single, 0x005BE544)
- F1c. [I] **The `mp1` doubled branch is not observed in a game** (a mana potion's doubled branch is observed on `mp4` in `h2`). For `mp1` itself it stays the code's map, `[C]` (ADR-0021) in F1: at `n` = 150 the draw's chance is about 37 %, and 0 in 6 has a chance of about 6 %. (fn:sub_005BE3F0_ItemUsePotion@0x005BE3F0, 0x005BE544)
- F1c. [C] (ADR-0021) **The chance** for `n`: the amount is doubled exactly when `r2 < r1 >> 1`, at each chosen `(r1, r2)` over 146 `n`, for players and non-players (family `double`, 3 000 cases; controls `le`, `half`, `swap`, `nodraw_nonplayer` separate). Counted over the pairs, that is `Σ min(100, r >> 1) ÷ (100 n)` over `r < n`: 2.0 % at 10, 5.76 % at 25, 12.0 % at 50, 24.5 % at 100, 37.0 % at 150, 40.75 % at 165, 49.5 % at 200, 79.8 % at 500. Each pair weighs as the generator's `low mod n` and `low mod 100` make it, so the formula is the uniform-pair count.
  A user whose stat (vitality for life, energy for mana) is 0 or below makes no draw and keeps its seed; on a non-player the stat is whatever its list holds. (tools/item_inventory.py `double_chance`, 0x005BE514–0x005BE53B, run:2026-11-16-sweep2-s4e-emu, [items/0013 § 15](../../findings/items/0013-grids-belts-stacks.md#15-plan-0066-batch-s4e-part-5b-the-blood-golems-heal-the-doubling-draw-kind-3s-return-and-stackrequest-run2026-11-16-sweep2-s4e-emu))
- F1f. [C] **Live: slot 0's stored rate, 16 fresh-list uses of 16**: `rate = total ÷ len`, truncated, with `total` 7 680 (`hp1`, not doubled) or 15 360 (doubled) and `len` 192: 40 or 80; `mp1`
  10 240 ÷ 128 = 80. The rate at the `SetStat` call was in the a-priori pair in all 16. The list's end was `frame + len`, and event 12 was queued with it. Scope: `hp1` and `mp1` of a Sorceress. (run:2026-11-04-inventory-2, 0x005BE6CF, 0x005BE602, 0x005BE6AE)
- F1f. [C] (ADR-0021) The division's truncation (`floordiv`) and `(old × rem + v) ÷ (len + rem)` are the map on a slot after the first, reached by a slot 0 whose amount is 0; the stock path's slot 0 reaches the same instructions past the queue call. (0x005BE6D4, run:2026-11-03-use-emu)
- F1f. [C] **Live: a second potion within the first's duration blends at `trunc((old × rem + v) ÷ (len + rem))`**, and
  **reaching full mana frees the `manapot` list (H2).** In session `h2` (`SweepPot`, Sorceress, life 300 of 6 000, mana
  100 of 3 000; run:2026-11-15-sweep8-single), four pairs of different tiers 1.2 s apart (`hp1 → hp4`, `hp5 → hp2`,
  `mp1 → mp4`, `mp5 → mp2`) each found the first potion's list alive (`rem > 0`), extended end to `frame + rem + len`
  and stored `trunc((old × rem + v) ÷ (len + rem))`, all 4 separating from `trunc(v ÷ len)` (0 mismatches), alongside 6
  fresh-list uses at `v ÷ len`; after mana regenerated to its maximum, `PLAYER_ManaRegenTick` freed the `manapot` list
  twice (`0x005807B7`) and the next mana potion found no list and allocated a fresh one. In run:2026-11-04-inventory-2,
  1 of 4 pairs (`hp1` at 111/153, life below maximum, `rem` 150) reused the same list with end 495 = 153 + 150 + 192
  (rate 40 either way), while the other three (`hp1` at 1272/1315 and 5001/5034, `mp1` at 2434/2476) had the meter at
  its maximum at the first use and allocated a new list at the second (stat 74 read its base 8 or stat 26 read 0 at
  entry). (fn:sub_005BE3F0_ItemUsePotion@0x005BE3F0, 0x005BE480, 0x005BE602, 0x005BE678–0x005BE6CF,
  fn:PLAYER_ManaRegenTick@0x005806F0, 0x005807B7, run:2026-11-15-sweep8-single, run:2026-11-04-inventory-2,
  [items/0015](../../findings/items/0015-harness-inventory.md#plan-0065-phase-1-h2-and-h3-run2026-11-15-sweep8-single-lanen65h))
  [I] For those two full-life pairs of run:2026-11-04-inventory-2, `LifeRegenTick` freeing the `healthpot` list at the
  cap ([stats/states E2](../stats/states.md), 0x00580650) was not logged directly in that run.
  (fn:sub_00580610_LifeRegenTick@0x00580610, 0x0058063E, 0x00580650)
- F1. [C] **Live: a potion is used at full life**: the list is allocated and the rate set, return 1; the amount is not refused. Scope: `hp1`, 1 case, stat 6 equal to stat 7 at the call. (run:2026-11-04-inventory-2, 0x005BE602)
- F1. [C] **Live: seeds across the request.** The 12 requests `0x20` and 5 of the 6 `0x26` that used a potion moved the player's seed; the game seed did not move across any request. The sixth `0x26` is the `rvs` of § G. Scope: the player's and the game's seeds around the handler, not other units' seeds. (run:2026-11-04-inventory-2, 0x0054B560)
- F3, F4. [C] 800 cases: all 7 classes, other classes and types, odd and negative amounts, a null unit. In a game only the Sorceress's factors ran (`v` life, `2v` mana). (fn:sub_0062A5D0_PotionLifeMul@0x0062A5D0, fn:sub_0062A620_PotionManaMul@0x0062A620, run:2026-11-03-use-emu)
- F. [I] **Stock totals**, in stored units (`calc1 << 8`, the class factor): `hp1` 30 gives 7 680 for a Sorceress, 11 520 for an Amazon, 15 360 for a Barbarian, i.e. 30, 45 or 60 life. The stored rate truncates: `hp3` (100, `len` 171) gives 25 600 ÷ 171 = 149 per frame, 25 479 over the 171 frames, 99 life and a remainder. Stock `ValShift` of stats 26 and 74 is blank, so 0. (tools/item_inventory.py, fn:sub_005BE3F0_ItemUsePotion@0x005BE3F0)
- F. [C] (ADR-0021) **Kind 4** (`ItemUseStatPlain`) is this loop without the class scale and the draws: 800 cases with the seed compared, no stock row. The controls that separate the draws are `stat3`'s, and `stat4` holds no golem case. (fn:sub_005BE7B0_ItemUseStatPlain@0x005BE7B0, run:2026-11-03-use-emu)
- F. [C] **Healing and mana potions do not run the group clear**: kind 3 has no call of `STATE_GroupClear` in its body or anywhere under it (2 003 functions), and `GroupClear`'s 9 callers by the raw scan hold none in kind 3 ([stats/states B3](../stats/states.md)). How the stored rate reaches life is [stats/states E2](../stats/states.md). (0x005BE3F0, 0x005BEE15, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h))

### G. Kind 5: rejuvenation

```
G1. ItemUseRejuv(item, arg2, x, y, skill):                           [C] (ADR-0021) to the first callee (all of G1; fn:sub_005BEAC0_ItemUseRejuv@0x005BEAC0, 0x005BEBC1–0x005BEC3E, run:2026-11-03-use-emu)
      for k in 0 ..< 3:
        s: i32 ← rec.stat[k];  calc: i32 ← eval(rec.calc[k])
        skip the slot (continue) for a bad stat, a stat with no maxstat, or calc ≤ 0
        max: i32 ← STATS_GetUnitStat(user, maxstat, 0)               ; raw, not UnitGetMaxHp
        v: i32 ← max if calc = 100 else MulDiv(max, calc, 100)
        if s ∈ {6, 74} and user is a player: v ← GolemHealShare(user, v)     ; § H5; before the cap, and no v > 0 test
        if current + v > max: v ← max − current
        UnitAddStat(user, s, v, 0)                                   ; boundary; no shift: stored stats and max are both << 8
G2. After the loop, when stat 6 got an amount, on a player, always:  [I] (0x005BED5E)
      MsgLifePct;  stat 352 ← UnitLifePct
G3. Returns 1 when any slot passed the tests, else 0:                [I] (0x005BED42, 0x005BED90)
      ; a stat at its maximum still adds v = 0 and returns 1, so a rejuvenation at full life is used up on this reading
```

- G1. [C] (ADR-0021) Stock `rvs` 35 and `rvl` 100 percent of life and of mana. Controls: `pctflat` fails 252, `nocap` 207, `no100` 28. No draw before the boundary. (fn:sub_005BEAC0_ItemUseRejuv@0x005BEAC0, run:2026-11-03-use-emu)
- G1. [I] `MulDiv` is `sub_00483360_MulDiv`, of three branches, so above `0x100000` it may be `(max ÷ 100) × calc`. A timed path exists with the same list code; no stock row has `len` here. (fn:sub_00483360_MulDiv@0x00483360, 0x005BEBC1)
- G1. [I] **A kind-5 use from the belt (`rvs`, `0x26`) did not move the player's seed**, 1 case; the entry hook is the kind-3 function, so no entry line exists for it. (run:2026-11-04-inventory-2, 0x0054B560, fn:sub_005BEAC0_ItemUseRejuv@0x005BEAC0)

### H. The other kinds

```
H1. Identify (kind 1) is two requests.
    Test (first request: ItemUse sees flag 4 clear):                 [C] (ADR-0021) (family idtest, 120; fn:sub_005BE130_ItemUseIdentifyTest@0x005BE130, 0x005BE165, run:2026-11-03-use-emu)
      set item flag 4 on the scroll or tome
      a book or scroll with no Books row: return 1, no message
      ends at the client lookup PlayerGetClient (0x005531C0)
    After that boundary:                                             [I] (0x005BE165, 0x0053D220)
      message 0x3F, the row's spell icon, the skill                  ; 0x53D220(icon, 0, 1, skill)
      returns 1                                                      ; so ItemUse returns 0 (C2): nothing is used up
    Use (second request, packet 0x27, flag 4 set):                   [C] (ADR-0021) (family idfn, 300; fn:sub_005BE230_ItemUseIdentify@0x005BE230, run:2026-11-03-use-emu)
      refuse while InteractIsPlayer: user +0x6C set, +0x68 type 0, and the unit found
      refuse an identified target
      refuse a target not in the user's inventory                    ; InvHoldsItem
      ends at ItemIdentify(target)
    ItemIdentify:                                                    [I] (fn:sub_00562590_ItemIdentify@0x00562590)
      fatal on flag 0x100000
      flag 0x10 through ItemIdentifyAttach;  flag 1 set;  flag 0x4000 cleared
      refresh;  close the event

H2. The cube (kind 7):                                               [C] (ADR-0021) (family cube, 300; fn:sub_005BF0C0_ItemUseCube@0x005BF0C0, run:2026-11-03-use-emu)
      busy: an interaction, a cursor item, or player data +0x4C
      not busy: ends at PlayerSetInteract(user, 4, cube guid)
      busy and the interaction is object class 0x10B: ends at PlayerClearInteract
      otherwise: return 0
    After:                                                           [I] (0x0055FA40)
      messages 0x11, 0x15;  InvBookSkillsRebuild (0x0055FA40), read as far as its walk of page-0 items
      returns 0, so PlayerUseInvItem falls to D2's codes and returns 0: the cube stays

H3. Kinds 6 and 9:                                                   [I] (fn:sub_005BEF90_ItemUseCure@0x005BEF90, fn:sub_005BEDA0_ItemUseTimedState@0x005BEDA0, 0x005BEE15)
    Kind 6, ItemUseCure:
      for each of cstate1, cstate2 (+0x9A) that is a valid state:
        the unit's list of that state is unlinked and freed;  the state cleared when set
      then ItemUseTimedState
      returns 1 when any named state was processed or the state applied
    Kind 9, ItemUseTimedState ([data/calc](../data/calc.md)):
      STATE_GroupClear runs here and only for kinds 6 and 9
      calc goes to the list as is: the value held for len frames

H4. The elixir (kind 8):                                             [C] (ADR-0021) (family elix, 200; fn:sub_005BF060_ItemUseElixir@0x005BF060, run:2026-11-03-use-emu)
      adds the ITEM's stat 71 to the stat numbered by the item's file index (ItemData +0x28)
        when that is a valid stat and the value is not 0
      reads neither stat1 nor calc1                                  ; elx's `experience`, 5 is not read

H5. Blood Golem share, from F1d, G1:                                  [C] (ADR-0021) (family golem, 300, and 27 + 11 cases of stat3, stat5; fn:sub_005BE3F0_ItemUsePotion@0x005BE3F0, fn:sub_005C6870_GolemHealShare@0x005C6870, run:2026-11-03-use-emu)
      for a positive life amount on a player:
        no pet of type 3 and class 0x122: return v
        p: i32 ← Skills[MonStats[pet.class][+0x170]][+0x15C]         ; a percent
        share: i32 ← v × p ÷ 100                                     ; truncating
        GolemHeal(share)                                             ; boundary; up to the golem's maximum
      the player keeps v − returned                                  [I] (fn:sub_005C5F10_GolemHeal@0x005C5F10)

H6. Keys have no use entry: KeyConsume(player):                      [C] (ADR-0021) (family key, 300; fn:sub_0055F140_KeyConsume@0x0055F140, run:2026-11-03-use-emu)
      the first item of type 41 on page 0 in the inventory;  none: return 0
      quantity − 1 above 0: ends at UnitAddStat(key, 70, −1, 0)
      else: ends at the removal InvItemConsume
      ; two callers: the chest (skipped for class 6) and a case of the object mode switch
```

- H1. [I] A first identify through D1 has `r` = 0, so it falls to D2's codes and returns 0 with nothing used. The second request is `0x27`, which does not clear the marks, so flag 4 from the first request stands. (0x0055E263, 0x00561F60, fn:sub_00561ED0_PlayerUseItemOnItem@0x00561ED0)
- H5. [C] (ADR-0021) `v = 0` sets the golem to full: `GolemHealShare`'s own branch calls `UnitSetStat(golem, 6, UnitGetMaxHp(golem), 0)` (190 of 190; 0x005C68AC, 0x005C68F0), not `GolemHeal`, which returns 0 with no call for a share ≤ 0; for a share > 0 `GolemHeal` sets `min(i32(life + share), max)` by a signed compare, so a sum past `2³¹ − 1` is stored wrapped, not capped (no stock golem comes near it). Kind 3 tests `v > 0` first; kind 5 has no such test, and reaches the call with `v = 0` only at a maximum of 0, no stock case. The returns after the set are step H5's last line. (fn:sub_005C6870_GolemHealShare@0x005C6870, fn:sub_005C5F10_GolemHeal@0x005C5F10, 0x005C68AC, 0x005BEC10, 0x005BE54E, family `golem`, 1 200 cases, run:2026-11-16-sweep2-s4e-emu, [items/0013 § 15](../../findings/items/0013-grids-belts-stacks.md#15-plan-0066-batch-s4e-part-5b-the-blood-golems-heal-the-doubling-draw-kind-3s-return-and-stackrequest-run2026-11-16-sweep2-s4e-emu))
- H6. [C] `key` has `useable` 0 (the `.txt` and the `.bin` at `+0x11D`) and no `pSpell`. Its callers by the raw scan: `OBJOP_Chest` (0x00585FB9, after its class-6 test) and the case at `0x00581DC1`. (fn:OBJOP_Chest@0x00585F60, 0x00581DC1, 0x00585FB1, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h))

### I. What the columns gate

- [I] **`useable` (`+0x11D`) is a required test of both use requests, `0x20` and `0x26`**, and it does not select a kind. Its absence sets the refuse flag, so the handler returns 3. A `useable` row with no `pSpell` (`hpo`, `rps`, …) passes the test and does nothing: `ItemUse` returns 0, and D1 returns 0 with nothing used unless the code is one of D2's four. (fn:sub_00628C20_ItemIsUseable@0x00628C20, 0x0055E212, 0x00562433)
- [C] (data) The counts behind it: the getter has 5 calls, 2 of them those requests', and `useable` has 10 `u8` matches. The gate itself stays the `[I]` above: no family of the use emulation (run:2026-11-03-use-emu) enters either handler. (`static.txt` of run:2026-11-03-use-emu, 0x0055E212, 0x00562433, [the a69 route](../../backlog/archive/2026-11-04-architect-reverser-a69-review-finding-notes.md))
- [C] **`belt` (`+0x130`), `durwarning` and `qntwarning` gate no use**: the raw scan finds `ItemBeltByte` at 3 sites (the client name builder, `BeltOverflow`, `BeltFreeSlot`), `ItemDurWarning` at none, `ItemQntWarning` at 1 (client), and no abs32 pointer to any of them, so no table holds them. `autobelt` gates only placement ([items/inventory § F](inventory.md#f-belts)). (fn:sub_00621ED0_ItemBeltByte@0x00621ED0, fn:sub_006297A0_ItemDurWarning@0x006297A0, fn:sub_00629800_ItemQntWarning@0x00629800, [items/0012 § 7](../../findings/items/0012-use-inventory.md#7-what-the-columns-gate), [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h))
- [C] `sub_0063C830_BeltBoxQuery` has one caller, `0x004979AD` in the client's item name builder, and no abs32 reference ([items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h)). [I] It tests `useable` and `belt` both 1 with size 1 × 1, so a client rule on this reading: out of scope. (fn:sub_0063C830_BeltBoxQuery@0x0063C830)

### J. Draws per seed

| Use | Draws | Seed | Tag |
|---|---|---|---|
| Kind 3 `hp1..5`, `mp1..5` | 2 per stat with an amount slot when vitality or energy > 0, else 0: one slot on all ten | the user's (`unit+0x20`) | [C] (ADR-0021) before the boundary; live for 17 uses of `hp1`, `mp1` (fn:sub_005BE3F0_ItemUsePotion@0x005BE3F0, run:2026-11-03-use-emu, run:2026-11-04-inventory-2) |
| Kinds 4, 5, 8, 1 (test and use), 7, a key | 0 | | [C] (ADR-0021) before the boundary, kind 4 no stock row (fn:sub_005BE7B0_ItemUseStatPlain@0x005BE7B0, fn:sub_005BEAC0_ItemUseRejuv@0x005BEAC0, fn:sub_005BF060_ItemUseElixir@0x005BF060, fn:sub_005BE130_ItemUseIdentifyTest@0x005BE130, fn:sub_005BF0C0_ItemUseCube@0x005BF0C0, fn:sub_0055F140_KeyConsume@0x0055F140, run:2026-11-03-use-emu) |
| Kinds 2, 6, 9 | 0 in the entry's own body | | [C] direct calls: objdump and the raw scan, § E (fn:sub_005BEDA0_ItemUseTimedState@0x005BEDA0, `rcg-summary.txt`, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h)) |
| The gate | 0 on this path | | [C] as A2 (0x0057EEFB, 0x0057EF75, run:2026-11-04-inventory-2, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h)) |

- [I] **No bound past the boundaries.** The counts hold only up to each entry's first callee, except the 17 live uses of § F, whose seed chain shows no other draw on the user's seed. Under the five use functions (`0x0055E000`, `0x0055E0D0`, `0x0055F140`, `0x00561E70`, `0x00562590`) and the entries 1, 2, 5, 6, 7, 9 lie 2 097..2 115 functions with 118 holding a seed step (119 under entry 3: its own), indirect calls unfollowed, the steps at depth 5 or more, among them the room population and level creation, which no reading here connects to a use. The narrow closures: test `0x005BE130` 559 functions and 0 with a step, entry 8 `0x005BF060` 574 and 0, `0x0055EDC0` 636 and 0. (`rcg-summary.txt` of run:2026-11-03-use-emu, fn:sub_005BF240_ItemUse@0x005BF240)

## Outputs

The user's stats or a stat list of a state with its end and event 12; the user's seed stepped 2 per amount slot of kind 3; the item used up or kept (§ D); client messages named above. A request's return value goes nowhere (A1).

## Worked example

Two stock `hp1` uses of a Sorceress at vitality 165, frames 111 and 909 of the second inventory run (run:2026-11-04-inventory-2) (session `pot`). [C] (run:2026-11-04-inventory-2; committed in `docs/findings/items/0016-predictions-main2-r2.pred`, first and fourth rows, and reproduced with `Unit.range` of `tools/item_inventory.py`; fn:sub_005BE3F0_ItemUsePotion@0x005BE3F0)

| | frame 111 | frame 909 |
|---|---|---|
| User's seed before (`low:high`) | `f5e5440f:0000029a` | `155642d6:207a7ff9` |
| `v` after `calc1 << 8` and the class factor | 30 << 8 = 7 680 | 7 680 |
| `RangeB(165)` → `r1`, seed after | 125, `094fd225:668fa88f` | 122, `5ef84ea7:08e64475` |
| `Range(100)` → `r2`, seed after | 88, `51cf2f08:03e24604` | 44, `c562baf8:279c7a52` |
| `r2 < r1 >> 1` | 88 < 62: no | 44 < 61: yes |
| `v` | 7 680 | 15 360 |
| Fresh list: end, rate | 111 + 192 = 303, 7 680 ÷ 192 = 40 | 909 + 192 = 1 101, 15 360 ÷ 192 = 80 |

## Reimplementation notes

- **`calc1` of a healing or mana potion is a total**, not a per-frame amount. It is scaled, maybe doubled and divided by `len`; the division truncates, so a potion can deliver less than its total. [C] (ADR-0021) (0x005BE6D4, run:2026-11-03-use-emu)
- **The draws come before the amount test and run for a zero amount too**, and they depend on the user's vitality or energy being above 0. Keep them. [C] (ADR-0021) (0x005BE514, run:2026-11-03-use-emu)
- **`elx` does not read its row's `stat1`, `calc1`.** [C] (ADR-0021) (fn:sub_005BF060_ItemUseElixir@0x005BF060, run:2026-11-03-use-emu)
- **A first identify request consumes nothing**; the second one, on an unidentified item in the user's inventory, does. `0x27` does not clear the marks first. [I] (0x00561F60, fn:sub_005BE130_ItemUseIdentifyTest@0x005BE130)
- **A belt scroll used on an item does not shift its column; every other belt use does**, and a used belt scroll on a target not in a grid is removed unused. [I] (0x00561F60–0x005621F4)
- **`0x61` consumes the cursor item whatever `ItemUse` returned.** [I] (0x0054D3FD–0x0054D406)
- **Don't refuse on a handler's "3" at the drain**: the return is discarded. [C] (0x0053F459, [items/experiments § S4a/S4b](../../findings/items/experiments.md#addendum-2026-11-15-plan-0066-batches-s4a-and-s4b-new-checks-over-the-kept-economy-and-inventory-logs-and-static-second-sources-lanen66h))

## Evidence

- How the statements above were read, by statement: the two grounds of the live uses, the `lane/p60b` check ([items/0016 § Mismatches](../../findings/items/0016-harness-inventory-run2.md#mismatches-and-what-failed-at-the-first-check)); A1: objdump and the raw scan; the queue drain of the pseudocode's A1: objdump and the raw scan; F2's fresh list after STATE_Set: read by objdump; A2: objdump reads the pushes 0, 0, 1 and the test at 0x0057EEFB jumping to 0x0057EFF2; F: objdump.
- [items/0012](../../findings/items/0012-use-inventory.md): requests, dispatch, kinds, columns, draws.
- [items/0014](../../findings/items/0014-ground-items.md) §§ Answer, 4: the gate and the drain; head: the imports of ADR-0029.
- [items/0015](../../findings/items/0015-harness-inventory.md#plan-0065-phase-1-h2-and-h3-run2026-11-15-sweep8-single-lanen65h)
  and [items/0017](../../findings/items/0017-community-cross-check.md): H2 (the blend of different tiers and the
  maximum-mana free) and H3 (hireling potion types on `0x26` and `0x61`).
- [items/0016](../../findings/items/0016-harness-inventory-run2.md): the live potion uses, and the ground of each live claim.
- [Misc § Item-use columns](../../tables/Misc.md#item-use-columns-plan-0060-phase-0), [Books](../../tables/Books.md).
- [ADR-0025](../../adrs/0025-scope-item-use-inventory.md), [ADR-0021](../../adrs/0021-observed-boundaries-in-emulation.md), [ADR-0029](../../adrs/0029-import-slots-and-import-boundaries-in-emulation.md).
- run:2026-11-03-use-emu, run:2026-11-04-ground-emu, run:2026-11-04-lock-scan, run:2026-11-04-inventory-2, run:2026-11-15-sweep8-single, run:2026-11-16-sweep2-s4e-emu.
- `tools/item_inventory.py`, `tools/sweep8_check.py`: the models the runs compare with.

## Open questions

- ~~**The blend** (F1f).~~ Answered by run:2026-11-15-sweep8-single (`h2`, F1f): 4 pairs of different tiers below the
  maximum each stored `trunc((old × rem + v) ÷ (len + rem))` (4 of 4 separating from `v ÷ len`), and 2 `manapot` frees
  at full mana were followed by a fresh list ([items/0015](../../findings/items/0015-harness-inventory.md#plan-0065-phase-1-h2-and-h3-run2026-11-15-sweep8-single-lanen65h)).
- ~~**A mana potion to the mercenary.**~~ Answered by run:2026-11-15-sweep8-single (`h3`, D3, D5): flagged `0x26` gave
  `hp1`, `rvs`, `yps` and `wms` to the hireling and refused `mp1` twice, contradicting `src:arreat-summit-potions`; on
  `0x61`, those four passed types 76, 81, 80 in order while clicking `mp1` on the portrait sent no `0x61` (dropped as
  `0x17`, behind the client check at 0x0049356E; a forged `0x61` for `mpot` was not sent).
- [L] src:d2dfg-blizzard: the columns `HealthPotionPercent` and `ManaPotionPercent` scale the amount by class. 1.14d's `charstats.txt` has no such column; the scale is the code of F3 and F4, so do not look for it in the table. ([items/0017 P3](../../findings/items/0017-community-cross-check.md#potions))
- [L] **Unrun potion cases** (items/0012 § 10 cases 2, 3, 7; case 5's `hp5` and `mp4`'s doubled branch ran in `h2`, F1c): an Amazon's and a Barbarian's factors in a game, mana for a Barbarian, `mp1`'s doubled branch, `rvl` on a maximum above 4 096 (`MulDiv`'s large branch).
- [L] **Unrun use cases** (items/0012 § 10 cases 8 to 20): the group clear on `yps`, `wms`, `vps`, `hrb`; the Blood Golem split; `isc` and `ibk` through both requests; a belt `isc` and `tsc`'s column shift; `box`; a `useable` row with no kind; a key on a chest and a door, an Assassin with none; a forged `0x61` refusal on the server and `CursorItemConsume` when `ItemUse` returns 0; a use while trading; `elx`; the four quest codes.
- [L] **A whole use's draws past the boundaries** (§ J), other than the 17 uses' seed chain: a seed comparison over each kind.
- [L] The case of the object mode switch at `0x00581DBC`: what it is for and whether a class test precedes it. The Assassin's skip is read at `0x00585FB1` for the chest only.
- [L] How `elx` reaches a player; its file index and stat 71 have no writer named.
- [L] `useable`'s remaining `u8` readers in `0x4xxxxx` stay unclassified: client code, out of scope (ADR-0025).
