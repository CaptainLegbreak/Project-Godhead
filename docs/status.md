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
- **Channel crypto — resolved and implemented.** RFC-5114 DH,
  `KeyDec/KeyEnc = SHA256(minBE(Shared_static)‖minBE(Shared_ephemeral))`,
  AES-256-CTR with IV=V (`docs/channel-crypto.md`). Implemented clean-room in
  `server/eso_crypto.py`, wired into the game server, and passing FIPS/NIST
  self-tests plus a two-sided dry run.

## Next milestone — first validated encrypted frame

Run the local test (`scripts/AUTO_RUN.bat`), install the server-static public key
with `tools/eso_replace_pubkey.py`, and get the game server to log
`*** NS ENVELOPE OK`. That one line validates the crypto model against the real
client (not just test vectors) — the last unproven assumption. The two pairing
knobs no longer need hand-permuting: if the configured pairing doesn't decode the
first frame, the server searches all of them (`server/eso_pairing.py`) and logs
`[pairing] *** DETECTED`. If nothing matches, the pubkey patch most likely lost the
race; the per-connection `captures/v2_<ts>_handshake.json` lets that run be analysed
offline. Tested end to end against `tools/fake_client.py` with non-default pairings.

## After that — the buildout (where the real remaining work is)

- **Catalog the lobby message stream** with `tools/ingest_plaintext.py` (decrypted
  traffic → message/opcode catalog).
- **Implement the lobby / character-select handlers** — character list, realm
  selection, enter-world request. This is the nearest point to "load into a
  server." The framework is in place (`server/eso_lobby.py`: stream reassembly,
  `@handler(opcode)` dispatch, `KeyEnc` replies, unhandled-opcode summaries); what's
  missing is the opcode meanings, which come from the catalog above.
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
