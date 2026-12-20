# LAN TCP/IP port-4000 wire-framing and pre-game handshake capture logger
# (Plan 0076 Phase 3, ADR-0003 / ADR-0008 / ADR-0042).
# Pure read-only breakpoints: never writes game memory or registers.
# Attached to the HOST (slot 1) only; joiner runs unattached on slot 2.
set pagination off
set debuginfod enabled off
set confirm off
set width 0
set auto-solib-add off
set displaced-stepping off
set print thread-events off
set print inferior-events off
handle all nostop noprint pass
source tools/gdb/net-lan-wire.py
continue
