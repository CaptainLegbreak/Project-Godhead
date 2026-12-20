# scripts/ — one-click local live-test

`AUTO_RUN.bat` / `AUTO_RESTORE.bat` drive the full local test with no manual
mid-run steps: self-elevate → ensure the shared server-static keypair → apply the
localhost redirect → start the auth + game servers → start the pubkey patcher
(`watch`) → launch the client → restore the client config on exit. The crypto
basis is in `../docs/channel-crypto.md`.

## Layout on the test machine

Run `scripts\AUTO_RUN.bat` **straight from your repo checkout**: it finds `server\`
and `tools\` next to `scripts\`, so there is nothing to copy and a `git pull` is all an
update takes. Put your local TLS material in `server\` (all gitignored):

- `cert.pem` / `key.pem` (the auth server's certificate and key)
- `ca_cert.pem` (the CA appended to the client's cert bundle)

The bat checks for these and `Platforms_local.xml` before it touches the client.
Server output (`captures\`, `server_static_key.json`, `pairing_detected.json`) lands in
`server\`; the run logs (`auto_run_log.txt`, `*_server.log`, `watch.log`) in `scripts\`.

The older **flat layout** still works: if the bat finds no `..\server\` it expects every
`.py`, `Platforms_local.xml` and the TLS files in its own folder, as before.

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

The two pairing assumptions (`CKEY_WIRE_INDEX` and the `0x08` block order) are
searched automatically: look for `[pairing] *** DETECTED` in the game-server window.
The result is saved to `pairing_detected.json` and used on the next run. If the log
says `NO pairing decrypts the first frame`, the client is almost certainly not using
our server-static key — the remaining knob is the `watch` re-assert window (`--seconds`,
default 25): the client may populate the server-static-key slot right before it
connects, so a generous window is deliberate — raise it if the patch loses the
race. To dig into a failed run, send or keep `captures\v2_<ts>_handshake.json` and run
`python eso_pairing.py captures\v2_<ts>_handshake.json`. `ingest_plaintext.py` surfaces any NS envelopes in the raw plaintext even if
the framing differs.
