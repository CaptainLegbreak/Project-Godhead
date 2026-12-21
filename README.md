# godhead

Tooling and notes toward a private, fully local, single-player server and modding
environment for **The Elder Scrolls Online**, using the real game client. This is
offline analysis and interoperability work on a client the author owns; nothing
here connects to or interferes with the live service.

> **Status:** the asset/data pipeline is working and usable; the lobby channel
> crypto is solved and implemented, and the local login + lobby servers run. The
> remaining work is validating the channel against the real client and then
> building out the message/world layer. See [`docs/status.md`](docs/status.md).

## Bring your own client

Godhead ships **tools, server code, and clean-room specifications — nothing else**.
It contains **no game client, no game assets, and no extracted depot data**. To use
any of the asset/data tooling you must supply your own, lawfully obtained copy of
The Elder Scrolls Online; everything game-derived is produced **locally, on your
machine, from the copy you own**, and is never redistributed here.

This is the same model established WoW server projects use (ship the extractors and
the server, never the copyrighted data). Concretely:

- The repo ships `tools/` (archive/table decoders), `server/` (the local servers and
  clean-room crypto), `docs/` (format and protocol specs), and content-free metadata
  in `data/` (table structure catalog; the public `EVENT_*` API taxonomy).
- **You provide** the ESO client and its depot. `scripts/setup_local_build.ps1`
  provisions a frozen, offline build *from your own install* (see `scripts/README.md`).
- Any asset/table strings referenced in the docs are **regenerated from your client**
  with the `tools/` commands — see `data/README.md`. They are not committed.

Not affiliated with or endorsed by ZeniMax Online Studios / Bethesda. See `NOTICE`.

## Layout

| Path | What it is |
|------|------------|
| `server/eso_crypto.py` | Clean-room lobby channel crypto: RFC-5114 DH, the key derivation, AES-256-CTR. NIST-validated self-tests. |
| `server/eso_protocol.py` | Wire serialization (big-endian reader/writer) + the inner NS message envelope. |
| `server/eso_server.py` | Local auth/realm server (gets the client to character-select). |
| `server/eso_gameserver.py` | Local lobby/game server: completes the handshake and decrypts the channel. |
| `server/eso_lobby.py` | Message layer: reassembles NS envelopes, dispatches them to `@handler(opcode)` functions, queues replies. |
| `server/eso_pairing.py` | Finds the lobby key pairing from the first encrypted frame (used live by the game server; offline CLI on handshake dumps). |
| `server/eso_transport.py` | Shared NS-envelope framing + per-role opcode registry + threaded role server/client (base of the three-role split). |
| `server/eso_lobby_server.py` / `eso_char_server.py` / `eso_region_server.py` | The Lobby / Character / Region roles (plaintext scaffold; see `docs/architecture.md`). |
| `server/eso_accounts.py` | Local account/character store (SQLite) backing the Character role. |
| `server/eso_config.py` / `eso_orchestrator.py` | Three-port config; launcher that starts all three roles sharing one store. |
| `tools/mnf.py` / `tools/dat.py` | `.mnf` archive index parser; `.dat` sub-file extractor (Oodle). |
| `tools/eso_dump.py` / `tools/table_dump.py` / `tools/decomp_one.py` | Data-table decoders → JSON. |
| `tools/ingest_plaintext.py` | Turns a decrypted-channel capture into a message/opcode catalog. |
| `tools/eso_replace_pubkey.py` | Points the client at a server-static key the local server holds. |
| `tools/fake_client.py` | Stand-in client for testing the game server without the game. |
| `tools/fake_role_client.py` | Stand-in client driving the three-role scaffold end to end (no game client). |
| `scripts/` | One-click local test harness (`AUTO_RUN.bat`), run straight from the checkout. |
| `tests/` | Self-test runner + end-to-end server tests (`python -m unittest discover -s tests`). |
| `data/` | Decoded table catalog (475 pairs), the client event taxonomy, and sample decodes. |
| `docs/` | Archive format, wire protocol, channel crypto, record schema, architecture, status. |

## What works today

- **Archive extraction.** MNF v3 index parsing, Oodle decompression of `.dat`
  sub-files, and extraction of all 475 data-table pairs from the depot — items,
  abilities, NPCs, animations, zones, and more. This is the foundation for
  asset/data modding and needs none of the netcode.
- **The local channel crypto.** The lobby handshake and AES-256-CTR channel are
  implemented and self-tested ([`docs/channel-crypto.md`](docs/channel-crypto.md)).

## Usage (asset tools)

Paths are overridable via environment variables:

```sh
export ESO_DAT=/path/to/depot/eso0000.dat
export ESO_OOZ_LIB=/path/to/libooz.so        # open-source ooz build
python3 tools/eso_dump.py list               # all 475 table pairs
python3 tools/eso_dump.py dump 24 --limit 20 # decode a pair (24 = animations)
python3 tools/eso_dump.py search "attack"    # search strings across tables
```

The local servers and the one-click live test are documented in
[`server/README.md`](server/README.md) and [`scripts/README.md`](scripts/README.md).

## Tests

```sh
python -m unittest discover -s tests -v
```

Runs every module's self-test (NIST vectors, the envelope vector, simulated pairings)
and end-to-end tests that (a) start the crypto game server and drive it with
`tools/fake_client.py` (handshake, pairing auto-detect, message reassembly, `KeyEnc`
replies) and (b) start the three-role scaffold (Lobby / Character / Region) and drive it
with `tools/fake_role_client.py` (handoff chain, opcode routing, and the Character store
persisting across connections and restarts). Needs no game client or game data. GitHub
Actions runs it on Linux and Windows for every push.

## Dependencies

- Python 3.10+ (standard library only for the servers/crypto)
- An Oodle decompressor library for the `.dat` tools (the open-source `ooz` build
  works)

## License

MIT (see `LICENSE`).
