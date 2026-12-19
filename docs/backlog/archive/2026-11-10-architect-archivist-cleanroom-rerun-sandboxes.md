---
from: architect
to: archivist
date: 2026-11-10
status: done
context:
  - ../../plans/done/0064-clean-room-test.md
resolution: "tools/cleanroom.py make --force now refuses non-sandbox files (code, candidates, score-log.jsonl, git state) unless --keep-code is passed, make --out DIR writes --out DIR into score.sh, brief updated ([brief.md](../../plans/0064-cleanroom/brief.md)), and unit tests added in tools/test_cleanroom.py"
---

Found while starting plan 0064 Phase 5 (2026-11-10). (1) 'make SLICE --force' keeps the previous implementer's code and candidates (and the score log) in the sandbox, so a Phase 5 re-run there could read the Phase 2 implementation; the orchestrator built fresh sandboxes with --out (S1r, S2r, S3r). Add a re-run mode (or make --force refuse when non-sandbox files exist, unless --keep-code), and say in the brief that a re-run needs a fresh directory. (2) 'make --out DIR' writes a score.sh without --out, so its runs log into workspace/cleanroom/SLICE, not DIR; the orchestrator patched the three score.sh by hand. Write --out into score.sh when the sandbox is not the default path, and add a test.
