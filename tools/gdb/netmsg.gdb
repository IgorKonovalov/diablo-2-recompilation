# In-game message layer runtime capture logger (Plan 0061 Phase 2, ADR-0003 / ADR-0026).
# Pure read-only breakpoints: never writes game memory or registers.
# Sources tools/gdb/pilot.py (navigation lines for tools/d2pilot.py) and tools/gdb/netmsg.py,
# driven by tools/netmsg_sessions.py and checked by `python3 -I tools/netmsg.py check-log`.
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
source tools/gdb/netmsg.py
continue
