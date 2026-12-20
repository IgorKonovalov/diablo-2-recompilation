---
from: architect
to: spec-writer
date: 2026-11-16
status: done
context:
  - ../../specs/items/inventory.md
  - ../../specs/drlg/lifecycle.md
  - ../../wiki/inventory.md
resolution: "Aligned [items/inventory § K](../../specs/items/inventory.md#k-a-ground-items-life) and [wiki/inventory](../../wiki/inventory.md) with [drlg/lifecycle § A](../../specs/drlg/lifecycle.md#a-the-frame) (12 direct ItemPlaceOnGround calls in 10 functions [C] by scan, what each caller drops [I]; [plan 0073](../../plans/done/0073-cleanroom-and-static-sweep.md) Phase 3)."
---

items/inventory § K's three-lives table names the ItemPlaceOnGround row's callers as "a player's drop, an overflow, DropGoldAmount, NPC menus, the cube's", and wiki/inventory's row ("How it got to the ground") follows it. drlg/lifecycle § A now states [C] that ItemPlaceOnGround has 12 direct calls in 11 functions, adding QUESTS_GiveItem, DropEar, PLAYER_CorpseCreate and TargetBeltItemToGround (drlg/0009 § 13); wiki/levels already gives the twelve. Bring the items/inventory row in line with lifecycle (the twelve calls [C] by the scan; what each caller drops stays [I], lifecycle's own tag), then wiki/inventory's row from it (and its based_on). Found at the lane/n66w review; not blocking.
