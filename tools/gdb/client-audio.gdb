# Client audio live corroboration logger (Plan 0081 Phase 3, ADR-0003).
# Sources tools/gdb/pilot.py (PLR/RL/CB/MON for d2pilot.py) and
# tools/gdb/client-audio.py (strictly read-only audio engine/spatial/MonSounds/music/speech logger).
# Never writes game memory or registers.
set pagination off
set debuginfod enabled off
set confirm off
set width 0
set auto-solib-add off
set displaced-stepping off
set print thread-events off
set print inferior-events off
handle all nostop noprint pass
source tools/gdb/pilot.py
source tools/gdb/client-audio.py
continue
