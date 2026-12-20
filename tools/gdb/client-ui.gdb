# Client UI, tooltips, automap, keymap & prediction logger (Plan 0080 Phase 3):
# sources tools/gdb/pilot.py (PLR/RL/RRESEED/CB/WRP/MON for steering) and tools/gdb/client-ui.py.
# Strictly read-only: never writes game memory or registers (ADR-0003).
# Run via tools/d2run.py on slot 2, e.g.:
#   python3 -I tools/d2run.py --slot 2 --seed 8031 --gdb tools/gdb/client-ui.gdb \
#       --steps tools/gdb/enter-normal.steps --after 300 --log workspace/logs/r80p3/run.log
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
source tools/gdb/client-ui.py
continue
