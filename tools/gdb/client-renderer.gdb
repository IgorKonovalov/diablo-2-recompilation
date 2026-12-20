# Client world renderer, wall/roof fade & light-grid logger (plan 0079 Phase 3):
# sources tools/gdb/pilot.py (PLR/RL/RRESEED/CB/WRP/MON for steering) and tools/gdb/client-renderer.py
# (RDY/RSTATE/PANEL/PM3/PICK/PROJ/FRAME/SORT/POPRECTS/POPSET/ROOFSNAP/WALLCUT/WALLSNAP/MAT/LSTAT/LIGHT/LACCUM/LCIRCLE/LSAMPLE).
# Strictly read-only: never writes game memory or registers (ADR-0003).
# Run via tools/d2run.py on slot 2, e.g.:
#   python3 -I tools/d2run.py --slot 2 --seed 7931 --gdb tools/gdb/client-renderer.gdb \
#       --steps tools/gdb/enter-normal.steps --after 600 --log workspace/logs/r79p3/run.log
# Check with:
#   python3 -I tools/renderer_model.py check-live workspace/logs/r79p3/*.log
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
source tools/gdb/client-renderer.py
continue
