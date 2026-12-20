# ADR-0042 — LAN TCP/IP wire framing, stream compression and port-4000 pre-game handshake enter scope; Battle.net and auth stay strictly out

> **Status:** accepted (owner, 2026-12-20, with the approval of plans 0074–0081)
> **Date:** 2026-12-20
> **Amends:** [ADR-0002](0002-scope-creation-paths-and-enablers.md), [ADR-0014](0014-scope-game-simulation.md) and [ADR-0026](0026-scope-in-game-message-layer.md) (which stopped at the uncompressed in-game message payload layer)
> **Related plan(s):** [0076-lan-wire-framing-and-handshake](../plans/done/0076-lan-wire-framing-and-handshake.md)

## Context

[ADR-0026](0026-scope-in-game-message-layer.md) and [plan 0061](../plans/done/0061-message-catalogue.md) specified [`net/messages`](../specs/net/messages.md): all 103 client-to-server slots (`0x00..0x66`) and all 175 server-to-client slots (`0x00..0xAE`), their payload layouts, queue-1 drain and `0x208`-byte S2C batching. In single-player loopback, frames pass uncompressed in memory, whereas over TCP/IP ([ADR-0008](0008-two-client-harness.md), TCP port 4000) the open-server thread wraps batched S2C payloads in a prefix header and static Huffman bit stream, and a joining client exchanges a pre-game handshake (game query/join, `.d2s` save transfer and validation, initial seed/act/difficulty setup) before the in-game `0x00..0x66` / `0x00..0xAE` dispatch takes over.

Without that thin LAN wire layer, a clean-room server or client implementing [`net/messages`](../specs/net/messages.md) cannot interoperate over localhost TCP port 4000 with a stock 1.14d instance or a second clean-room peer, nor can `tools/netmsg.py` decode raw loopback pcap captures without gdb hooks inside the process.

At the same time, the project's standing non-negotiables forbid touching copy protection, CD keys, Battle.net authentication, closed-realm protocols (`gateways.txt`, `realms.bin`) or Warden. Local TCP/IP ("Other Multiplayer → TCP/IP Game" on port 4000, already exercised in [ADR-0008](0008-two-client-harness.md) under the loopback firewall rule) uses none of those systems: it runs completely offline between two local game instances using local `.d2s` files.

## Decision

The **LAN TCP/IP wire framing and port-4000 pre-game handshake** enter scope as row `net/framing` under Simulation ([plan 0076](../plans/done/0076-lan-wire-framing-and-handshake.md)), strictly limited to offline local TCP/IP games:

1. **Stream framing and Huffman compression:** the outer TCP stream packet header (length prefix and header bytes), the static Huffman codeword/tree table in `Game.exe` (documented under [ADR-0031](0031-constants-of-the-code-image.md) with a gate survey), bit-level compression (`ClientFlushPackets` wire path) and decompression, packet boundary splitting, and how single-player in-memory loopback bypasses compression.
2. **TCP port-4000 pre-game and join handshake:** host socket listener and LAN game-info query/reply (if present on port 4000), client join request, `.d2s` character save chunking, upload, server-side load/validation and periodic/leave save-back, initial game-state handshake messages, and the exact transition point into the in-game [`net/messages`](../specs/net/messages.md) queues (`fn:sub_0054D750_SrvPacketDispatch@0x0054D750`, `fn:sub_0045F7B0_CltPacketDispatch@0x0045F7B0`).

**Strictly out of scope and off-limits** remain Battle.net (`gateways.txt`, `realms.bin`, MCP/BNCS/realm protocols), CD-key handling, copy protection, account authentication, encryption, NAT/internet discovery, and Warden. Runtime evidence uses [ADR-0008](0008-two-client-harness.md)'s two-client local loopback harness (port 4000 closed to non-loopback interfaces before hosting) and p-code emulation ([ADR-0015](0015-emulated-reproduction.md)) of the Huffman codec.

## Consequences

### Positive

- Completes the local wire stack from TCP port 4000 connect through `.d2s` upload into [`net/messages`](../specs/net/messages.md) and save-on-leave, enabling wire-level interoperability testing and standalone `pcap` decoding in `tools/netmsg.py`.
- Small, self-contained binary surface adjacent to functions already mapped in [plan 0061](../plans/done/0061-message-catalogue.md) (`fn:sub_0052E320_ClientFlushPackets@0x0052E320`, `fn:sub_0053B280_ClientQueuePacket@0x0053B280`).
- Preserves the bright-line prohibition on Battle.net, auth, CD-key and Warden code.

### Negative

- **Two-client harness setup ([ADR-0008](0008-two-client-harness.md)).** Live wire verification requires both non-zero harness slots (slots 1 and 2, staying within the 2-game memory cap) and verifying the port-4000 non-loopback firewall precondition before hosting.
- **Static Huffman table representation.** A 256-symbol Huffman table exceeds 20 rows, so its table doc must follow [ADR-0031](0031-constants-of-the-code-image.md) (checked by a survey against `Game.exe`) and X6 export rules if exported.

### Neutral

- Message arrival timing and OS TCP socket congestion/retransmission remain external inputs ([ADR-0022](0022-scope-server-frame.md)): the spec defines byte-stream framing, codec state and handshake state transitions, not wall-clock network latency.

## Alternatives considered

**Keep ADR-0026's boundary at uncompressed in-game payloads.** That suffices when a reimplementation uses its own transport, but prevents wire-level testing against a stock local TCP/IP peer or decoding raw port-4000 streams. Rejected per owner selection.

**Include Battle.net or closed-realm handshake protocols.** Violates the project's non-negotiable rule against Battle.net auth, realm and copy-protection reverse engineering, and carries zero offline preservation value. Rejected unconditionally.
