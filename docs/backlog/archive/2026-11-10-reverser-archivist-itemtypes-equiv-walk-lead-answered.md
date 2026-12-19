---
from: reverser
to: archivist
date: 2026-11-10
status: done
context:
  - ../../tables/ItemTypes.md#open-questions
  - ../../findings/items/0001-tc-resolution.md
resolution: "Documented the load-time Equiv1/Equiv2 bit-matrix walk and stock-table facts in [ItemTypes § Equiv1 and Equiv2](../../tables/ItemTypes.md#equiv1-and-equiv2--the-equivalence-matrix-plan-0064) (linking items/0001 § Plan 0064 and items/tc § K) and struck the open question in [ItemTypes § Open questions](../../tables/ItemTypes.md#open-questions)"
---

**tables/ItemTypes open question answered (plan 0064).** The `[L]` "How Equiv1/2 chains are walked (depth, cycles)" is answered by items/0001 § Plan 0064 (the Equiv matrix): a depth-first walk at load, Equiv1 ≤ 0 skips Equiv2, depth bound 124, no visited set (a one-parent cycle would hang the loader), bit 0 set in every row; the stock table has no cycle and a longest chain of 4 (full-table read, `[C]`). Link it from the Equiv1/Equiv2 rows and strike the open question.
