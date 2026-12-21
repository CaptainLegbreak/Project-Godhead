# Status & roadmap

Honest state of the project, so nobody plans around false hope.

## Done and working

- **Archive / asset pipeline.** MNF v3 index parsing, Oodle `.dat` decompression,
  and extraction of all 475 `FAFAEBEB`/`FBFBECEC` data-table pairs → JSON, with a
  catalog. Enough to start client-side asset/data work; needs none of the netcode.
- **Login / auth.** The two-step auth flow, realm list, and announcement are
  reproduced by `server/eso_server.py`; the client reaches character-select
  against a localhost endpoint.
- **Frame + serialization layers.** The outer frame format and the inner NS
  message envelope are mapped and round-trip-tested (`server/eso_protocol.py`).
- **Channel crypto structure — mapped from the client image.** RFC-5114 DH group,
  `key = SHA256(input)`, AES-256-**CFB** (IV=V), and the `0x11` frame format are all
  confirmed from the disassembly (`docs/channel-crypto.md`). The crypto primitives
  (DH, SHA-256, AES) are implemented clean-room in `server/eso_crypto.py` and pass
  FIPS/NIST self-tests.

## Blocked — the channel key (the honest headline)

A local server **cannot complete the encrypted channel from wire data alone.** The
key is `SHA256(input)` where `input` is not reconstructable from the handshake the
server sees. Searched and ruled out: ephemeral agreements in all encodings/modes,
their combinations, the 28 live in-memory AES keys, and (new) single-element
transcript concatenations — `tools/channel_key_search.py`, 4600 hypotheses, all
random; see `docs/channel-key-search.md`. No run has produced `NS ENVELOPE OK`.

The input almost certainly includes a secret not on the wire (a client-side static
key, or a server static key only ZeniMax holds). The remaining avenues — a runtime
read of the hash input in the client past its anti-tamper protector, or the
degenerate-ephemeral probe (`server/eso_degen.py`) to confirm the *encoding* — are
work on your own machine and your call; this repo does not automate them. Treat the
channel as out of reach for a wire-only server until the input is known, and build
the layers below that do not depend on it.

## After that — the buildout (where the real remaining work is)

- **Catalog the lobby message stream** with `tools/ingest_plaintext.py` (decrypted
  traffic → message/opcode catalog).
- **Implement the lobby / character-select handlers** — character list, realm
  selection, enter-world request. This is the nearest point to "load into a
  server."
- **World entry.** Respond to the enter-world sequence so a character loads into a
  zone — i.e. implement enough of the world/zone server messages (entity/object
  state, spawn, movement) to satisfy the client's load sequence. Long horizon.
- **Gameplay systems** (combat, inventory, NPCs, quests) are further still, and
  exist nowhere outside the original servers.

## Framing

- **Achievable now:** client-side asset/data work (models, animations, textures,
  data tables) — independent of the netcode.
- **Reachable milestone:** a character standing in an empty zone against a local
  server.
- **Long-horizon:** re-implementing enough server simulation for actual play.

## Scope / safety

- Local and offline only. Nothing here contacts or interferes with the live
  service; the research-time MITM proxy is intentionally not in this repo.
- Everything operates on a client the author owns.
