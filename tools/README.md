# tools/

## Archive / asset decoders (fully offline, no netcode)

These read a client you own and need none of the server work. An Oodle
decompressor library is required for the `.dat` tools (the open-source `ooz`
build works); set `ESO_OOZ_LIB` to it.

- `mnf.py` — parser for ESO `.mnf` archive index files (MES2 v3).
- `dat.py` — extractor for sub-files inside `.dat` archives (Oodle-decompressed).
- `eso_dump.py` — universal dumper for the `FAFAEBEB`/`FBFBECEC` data-table pairs
  → JSON. Resolves its catalog from `../data/eso_table_catalog.json`.
  `python3 eso_dump.py list` / `dump <n>` / `search <text>`.
- `table_dump.py` — earlier/alternate table dumper.
- `decomp_one.py` — single-record Oodle decompress helper (subprocess-isolated).

## Protocol

- `ingest_plaintext.py` — reads the game server's decrypted-plaintext capture
  (`captures/v2_*_ctx_plain.txt`), walks it with `eso_protocol.unpack_message`, and
  emits the `[direction → streamID → opcode]` message catalog, resyncing on the
  `00 01` marker. `python3 -I ingest_plaintext.py <log>` or `--self-test`.

- `fake_client.py` — a stand-in client for testing the game server without the game:
  sends a `0x30` with five DH publics, reads `0x13`/`0x08`, derives the keys and sends
  encrypted NS envelopes. Its pairing is configurable (`--static/--dec/--enc/--eph-dec/
  --eph-enc`), so auto-detect can be exercised against a non-default one. A test double:
  only the key exchange is meant to be faithful. `--split N` sends the messages as one
  stream cut into N-byte frames (reassembly test); `--expect-echo` checks the replies
  from a server started with `ESO_ECHO=1` (the `KeyEnc` path).

- `fake_role_client.py` — a stand-in client for the **three-role scaffold** (Lobby /
  Character / Region; `../server/eso_*_server.py`, `../docs/architecture.md`). Walks the
  whole handoff chain over the plaintext NS-envelope transport, so the Character server's
  opcode routing **and** the SQLite account store are exercised end to end with no game
  client. By default it starts its own in-process orchestrator on ephemeral ports; point
  it at live servers with `--lobby-port/--char-port/--region-port`. Not a crypto client —
  it does not and cannot speak the retail channel.

- `eso_replace_pubkey.py` — installs a server-static DH public key **you hold the
  private key for** into the running client, so a local server you own can complete
  the authenticated handshake (the client ships with a baked server-static public
  key; the local server needs one it can match). `emit` creates/prints the keypair
  and its 128-byte public value (shared with the server via `server_static_key.json`);
  `locate` scans the live process for the key slot; `write --offset 0x<found>`
  installs ours; `watch` does locate→write→re-assert automatically. A plain data
  write via the OS debug API — no code patching, no injection. Local only; needs
  Administrator for the process-memory access.
