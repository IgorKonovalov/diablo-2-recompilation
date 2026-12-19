---
from: architect
to: spec-writer
date: 2026-11-17
status: done
context:
  - ../../plans/done/0070-redacted-public-export.md
  - ../../export/allow-hex.txt
resolution: "Done in lane/x14s: items 1-4 reworded (special's oracle sentence, collision's log-line names, inventory K1, stats, combat/README, sim/frame, missiles B1's constant in decimal with spelled bytes); item 5 kept as accepted, no plainer name. See [plan 0070 log](../../plans/done/0070-redacted-public-export.md)."
---

Review of lane/x13b (plan 0070, 2026-11-17): residue for a later export-wording pass, none of it blocking the pages now in the cut. (1) monsters/special: the *Inputs and oracles* sentence 'Phase 2 of plan 0018 replaced every special-path oracle of plan 0014 …' still drops (broken: plan references and tool paths in the claim); reword to the fact and move the tools to Evidence. (The review fixed § D's bullet, § H's MonPlace bullet, the two § J rows (STATE_Set named, the 540 and 175 calls described) and the worked example's 'Source:' sentences, whose log paths and lines moved to a new first Evidence bullet.) (2) drlg/collision: log-line names in claims outside the worked example (`SN` line, `COR`, `DC`, `MTT`, `MK0` lines in the entry table, § A's notes and § F5): say what the line records (the pass entry, a corpse mark, a tile placement), the tag keeps the run. (3) Published pages with process residue the cut keeps: items/inventory K1 'Run:2026-…' at a sentence start (the check misses it: archivist entry export-builder-sub-anchor-cells-and-run-case); monsters/stats' and combat/README's 'the architect's ruling'; sim/frame's 'the rows' `fn:`' in text. (4) skills/missiles B1: the seed constant 0x53454953 is a four-character code, which the allowlist keeps out (owner decision 2026-11-17): write it as rng/seeds does since the review, 'the constant 1397049683, whose four bytes spell `SEIS` high byte first'. (5) monsters/ai/README: 'the rev 5 AI run' was accepted at the review as naming the logger revision the run used; if a plainer name is found, use it consistently with ai/machinery.
