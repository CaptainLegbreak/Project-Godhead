# Local server

Offline, local-only servers that reproduce the ESO login + lobby flow against a
client you own. They serve local data and connect to nothing.

- `eso_server.py` — local auth/realm server (HTTPS, port 8443). Implements the
  two-step auth flow (`/auth/bam` → 202 pending → `/auth/progress` → status 5),
  `/realm/public_realms`, and `/announcement`. Gets the client to the
  character-select screen against a localhost endpoint. Needs a local
  `cert.pem`/`key.pem` (self-signed; add your CA to the client's cert bundle).
- `eso_crypto.py` — clean-room lobby channel crypto: RFC-5114 1024-bit MODP DH,
  the `KeyDec/KeyEnc = SHA256(minBE(Shared_static)‖minBE(Shared_ephemeral))`
  derivation, **AES-256-CTR with IV=V**, a from-scratch AES, and a server-static
  keypair + 128-byte public key. Run `python3 -I eso_crypto.py` for the self-tests
  (NIST FIPS-197 + SP800-38A CTR vectors, DH symmetry, key derivation, and a full
  two-sided channel round-trip). Spec: `../docs/channel-crypto.md`.
- `eso_gameserver.py` — local lobby/game server on port 24507. Parses the client's
  `0x30` (5 DH public keys), derives `KeyDec/KeyEnc` exactly via
  `eso_crypto.LobbyChannel`, replies `0x13 + 0x08` (ephemeral public keys + the
  16-byte `V`), then decrypts client→server traffic with `KeyDec` (continuous
  AES-256-CTR), parses the NS envelope, and logs plaintext to
  `captures/v2_*_ctx_plain.txt` for `../tools/ingest_plaintext.py`. Persists one
  static keypair to `server_static_key.json` (gitignored, created at startup). Two
  pairing details default to the reference order (`CKEY_WIRE_INDEX` / env
  `ESO_CKEY_MAP`, and the `0x08` ephemeral blocks / env `ESO_EPH_BLOCKS`). If the
  first frame does not decrypt, the server **finds the pairing itself**
  (`eso_pairing.py`), switches to it, and saves it to `pairing_detected.json` for the
  next run (env vars override it; `ESO_AUTODETECT=0` turns the search off; `ESO_GAME_PORT` changes the port). Every
  connection writes `captures/v2_<ts>_handshake.json` for offline re-analysis. The full static-key path
  needs the client pointed at a server-static public key you hold
  (`../tools/eso_replace_pubkey.py`). Pure stdlib; offline; contacts nothing.
- `eso_pairing.py` — the pairing search used above, also an offline CLI:
  `python3 -I eso_pairing.py captures/v2_<ts>_handshake.json` prints every candidate,
  the winner, and the env settings that pin it. `--self-test` runs it against
  simulated clients with random hidden pairings.
- `eso_lobby.py` — the message layer on top of the decrypted channel. Reassembles NS
  envelopes from the continuous stream (messages can span frames), resyncs on the
  `00 01` marker after unparseable bytes, and dispatches each message to the handler
  registered for its opcode with `@handler(0x41xx, 'name')`. Handlers reply with
  `session.send(stream, opcode, payload)`; the game server encrypts replies with
  `KeyEnc`, one envelope per frame. Unhandled opcodes are logged on first sight and
  summarised per connection. No real handlers yet: the opcode meanings come from the
  first decrypted capture. `ESO_ECHO=1` makes the server echo every message, for
  testing the reply path with `../tools/fake_client.py --expect-echo` only.
  `python3 -I eso_lobby.py --self-test`.
- `eso_protocol.py` — the ESO wire serialization primitives (big-endian
  byte-stream reader/writer: u8/u16/u32/u64, `[2B len][bytes]` strings,
  `[decomp][comp][zlib]` blocks) and the inner **message envelope**
  (`[Data_Size][NS_ver=1][streamID][size][opcode][payload]`). Run
  `python3 -I eso_protocol.py` for the round-trip self-tests, including the one
  known decrypted-message vector. The per-opcode payload layouts are the open work.
- `Platforms_local.xml` — client config pointing `login_service_url` at
  `https://127.0.0.1:8443`.

### Three-role split (scaffold)

A local, **plaintext** scaffold that mirrors the real ESO Lobby → Character →
Region topology and routes blar0's opcodes (`../docs/architecture.md`,
`../docs/prior-art-ophelia.md`). It does **not** implement the retail channel crypto
and cannot talk to a real client; it is driven by `../tools/fake_role_client.py`.

- `eso_transport.py` — shared NS-envelope framing + a per-role opcode registry +
  a threaded `RoleServer` + a test `RoleClient`. `--self-test`.
- `eso_config.py` — the three listen ports, host, and DB path (env-overridable). `--self-test`.
- `eso_lobby_server.py` — **Lobby** role: `0x2B10 → 0x2B12` handoff (hands the client the
  Character endpoint), `0x2B0D` ping. The real DH handshake stays in `eso_gameserver.py`
  (blocked on the channel key). `--self-test`.
- `eso_char_server.py` — **Character** role: `0x0110/0x010A` (key-exchange stubs) and
  `0x0115/0x0117/0x0118/0x0116/0x0114/0x0220`. List/create/delete persist against
  `eso_accounts.py`. `--self-test`.
- `eso_region_server.py` — **Region** role: `0x0100` world-handoff stub. `--self-test`.
- `eso_orchestrator.py` — launches all three sharing one store. `python3 -I eso_orchestrator.py`
  to run; `--self-test` to smoke-test on ephemeral ports.
- `eso_accounts.py` — local account/character store (SQLite, stdlib). `--self-test`.

## Live test (full encrypted channel)

1. `python eso_gameserver.py` once (creates `server_static_key.json`), or
   `python ../tools/eso_replace_pubkey.py emit`.
2. Start `eso_server.py` + `eso_gameserver.py`; point the client at localhost
   (`Platforms_local.xml`). Offline — no live-service contact.
3. Launch the client to login / character-select.
4. `python ../tools/eso_replace_pubkey.py locate`, then `… write --offset 0x<found>`
   so the client derives `Shared_static` against the keypair you hold.
5. The server's first decrypted client frame logs `*** NS ENVELOPE OK … opcode=0x41xx`.
6. `python ../tools/ingest_plaintext.py captures/v2_<ts>_ctx_plain.txt` → the message catalog.

The crypto is implemented and self-tested, so a live run either brings up a real
decrypted channel or pinpoints which pairing assumption is off. Captures land in
`captures/` (gitignored), with passwords redacted. The full basis is in
`../docs/channel-crypto.md`.

**Not included:** the research-time MITM proxy (it intercepted the live service
and handled credentials) is intentionally kept out of this repo.
