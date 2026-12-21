# Local server

Offline, local-only servers that reproduce the ESO login + lobby flow against a
client you own. They serve local data and connect to nothing.

- `eso_server.py` — local auth/realm server (HTTPS, port 8443). Implements the
  two-step auth flow (`/auth/bam` → 202 pending → `/auth/progress` → status 5),
  `/realm/public_realms`, and `/announcement`. Gets the client to the
  character-select screen against a localhost endpoint. Needs a local
  `cert.pem`/`key.pem` (self-signed; add your CA to the client's cert bundle).
- `eso_crypto.py` — clean-room crypto primitives: RFC-5114 1024-bit MODP DH,
  a from-scratch AES-256, SHA-256, and a server-static
  keypair + 128-byte public key. Run `python3 -I eso_crypto.py` for the self-tests
  (NIST FIPS-197 + SP800-38A vectors, DH symmetry, key derivation, and a full
  two-sided channel round-trip). Spec: `../docs/channel-crypto.md`.
- `eso_gameserver.py` — local lobby/game server on port 24507. Parses the client's
  `0x30` (5 DH public keys), derives `KeyDec/KeyEnc` exactly via
  `eso_crypto.LobbyChannel`, replies `0x13 + 0x08` (ephemeral public keys + the
  16-byte `V`), then attempts to decrypt client→server traffic, parses the NS envelope, and logs plaintext to
  `captures/v2_*_ctx_plain.txt` for `../tools/ingest_plaintext.py`. Persists one
  static keypair to `server_static_key.json` (gitignored). Two pairing details
  still default to the reference order and are one-line knobs at the top of the
  file (the client-public-key → index map `CKEY_WIRE_INDEX`, overridable via
  `ESO_CKEY_MAP`; and the `0x08` ephemeral-block order) — if the first frame does
  not decrypt to the `00 01` marker, permute these first. The full static-key path
  needs the client pointed at a server-static public key you hold
  (`../tools/eso_replace_pubkey.py`). Pure stdlib; offline; contacts nothing.
- `eso_protocol.py` — the ESO wire serialization primitives (big-endian
  byte-stream reader/writer: u8/u16/u32/u64, `[2B len][bytes]` strings,
  `[decomp][comp][zlib]` blocks) and the inner **message envelope**
  (`[Data_Size][NS_ver=1][streamID][size][opcode][payload]`). Run
  `python3 -I eso_protocol.py` for the round-trip self-tests, including the one
  known decrypted-message vector. The per-opcode payload layouts are the open work.
- `Platforms_local.xml` — client config pointing `login_service_url` at
  `https://127.0.0.1:8443`.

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

NB: the `KeyDec/KeyEnc = SHA256(static‖ephemeral)` + AES-CTR model in this file
predates the client disassembly and **does not match the client** (which uses
`SHA256(input)` + AES-**CFB**, with an input not on the wire — see
`../docs/channel-crypto.md`). The module is retained as a validated crypto toolkit
and a record of the earlier hypothesis.

Historically the intent was that a live run either brings up a real
decrypted channel or pinpoints which pairing assumption is off. Captures land in
`captures/` (gitignored), with passwords redacted. The full basis is in
`../docs/channel-crypto.md`.

**Not included:** the research-time MITM proxy (it intercepted the live service
and handled credentials) is intentionally kept out of this repo.
