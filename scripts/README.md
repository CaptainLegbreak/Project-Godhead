# scripts/ — one-click local live-test

`AUTO_RUN.bat` / `AUTO_RESTORE.bat` drive the full local test with no manual
mid-run steps: self-elevate → ensure the shared server-static keypair → apply the
localhost redirect → start the auth + game servers → start the pubkey patcher
(`watch`) → launch the client → restore the client config on exit. The crypto
basis is in `../docs/channel-crypto.md`.

## Layout on the test machine

The bats expect every `.py` they call to sit **in one folder** alongside them
(the server and tool scripts use same-dir imports, so a flat copy works with no
`PYTHONPATH`). Copy these into that folder:

- `server/eso_crypto.py`, `server/eso_gameserver.py`, `server/eso_protocol.py`,
  `server/eso_server.py`, `server/Platforms_local.xml`
- `tools/eso_replace_pubkey.py`, `tools/ingest_plaintext.py`
- `scripts/AUTO_RUN.bat`, `scripts/AUTO_RESTORE.bat`
- your local TLS material (`cert.pem` / `key.pem` and the CA you appended to the
  client's cert bundle)

`server_static_key.json` is generated on first run (`eso_replace_pubkey.py emit`)
and is **never committed** — it is key material. The server and the patcher read
that one file so the public key installed into the client matches the server's
private key.

Set the `CLIENT` path at the top of `AUTO_RUN.bat` to your client folder.

## Launching the client (Steam note)

ESO's client is a Steam build: launched directly it runs `SteamAPI_Init` at
startup and exits within a few seconds if the Steam client isn't running, so
**Steam must be running and logged in** (Offline Mode is fine — nothing contacts
the live service) and the bat launches the client **from its own folder** so Steam
resolves its context. If the client exits immediately with no window, that's the
Steam-init path, not the server.

## Run

Double-click `AUTO_RUN.bat` (it elevates itself). Log in with anything, pick the
realm, reach character-select. The game-server window logs
`*** NS ENVELOPE OK ... opcode=0x41xx` when the client's first channel frame
decrypts under `KeyDec`. Then:

```
python ingest_plaintext.py captures\v2_<timestamp>_ctx_plain.txt
```

## If it doesn't decrypt (what to tune)

The two pairing assumptions (the game server's `CKEY_WIRE_INDEX`, env
`ESO_CKEY_MAP`, and the `0x08` block order) are the likeliest culprits — permute
them and re-run. The other knob is the `watch` re-assert window (`--seconds`,
default 25): the client may populate the server-static-key slot right before it
connects, so a generous window is deliberate — raise it if the patch loses the
race. `ingest_plaintext.py` surfaces any NS envelopes in the raw plaintext even if
the framing differs.
