# godhead

Tooling and notes toward a private, fully local, single-player server and modding
environment for **The Elder Scrolls Online**, using the real game client. This is
offline analysis and interoperability work on a client the author owns; nothing
here connects to or interferes with the live service.

> **Status:** the asset/data pipeline is working and usable, and the local login +
> lobby servers run and reach character-select. The lobby channel's *structure* is
> mapped from the client image (DH group, `SHA256(input)` KDF, AES-256-**CFB**, the
> `0x11` frame), but the channel is **not solved**: the key derivation depends on a
> secret that isn't on the wire, so a wire-only local server cannot complete the
> encrypted channel. See [`docs/channel-crypto.md`](docs/channel-crypto.md) and
> [`docs/status.md`](docs/status.md) for the honest state and what's been ruled out.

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
| `server/eso_crypto.py` | Clean-room crypto primitives (RFC-5114 DH, SHA-256, AES-256; NIST-validated). NB: its CTR + static-key *model* predates the client RE and does not match the client — see `docs/channel-crypto.md`. |
| `server/eso_protocol.py` | Wire serialization (big-endian reader/writer) + the inner NS message envelope. |
| `server/eso_server.py` | Local auth/realm server (gets the client to character-select). |
| `server/eso_gameserver.py` | Local lobby/game server: completes the handshake and decrypts the channel. |
| `tools/mnf.py` / `tools/dat.py` | `.mnf` archive index parser; `.dat` sub-file extractor (Oodle). |
| `tools/eso_dump.py` / `tools/table_dump.py` / `tools/decomp_one.py` | Data-table decoders → JSON. |
| `tools/ingest_plaintext.py` | Turns a decrypted-channel capture into a message/opcode catalog. |
| `tools/eso_replace_pubkey.py` | (Legacy hypothesis) installs a server-static pubkey into the client. The client has **no** baked server-static channel pubkey, so this does not complete the channel — kept for the login-RSA path and history. |
| `tools/channel_key_search.py` | Offline search for the channel key from a local capture; `--self-test` proves it finds a planted key. Standing result: negative (`docs/channel-key-search.md`). |
| `scripts/` | One-click local test harness (`AUTO_RUN.bat`). |
| `data/` | Decoded table catalog (475 pairs), the client event taxonomy, and sample decodes. |
| `docs/` | Archive format, wire protocol, channel crypto, record schema, architecture, status. |

## What works today

- **Archive extraction.** MNF v3 index parsing, Oodle decompression of `.dat`
  sub-files, and extraction of all 475 data-table pairs from the depot — items,
  abilities, NPCs, animations, zones, and more. This is the foundation for
  asset/data modding and needs none of the netcode.
- **Channel structure mapped (not solved).** The handshake, the `SHA256(input)`
  KDF, the AES-256-CFB cipher, and the `0x11` frame are confirmed from the client
  image; the crypto primitives are implemented and self-tested. The channel key
  itself is **not derivable from wire data** — see
  [`docs/channel-crypto.md`](docs/channel-crypto.md).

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

## Dependencies

- Python 3.10+ (standard library only for the servers/crypto)
- An Oodle decompressor library for the `.dat` tools (the open-source `ooz` build
  works)

## License

MIT (see `LICENSE`).
