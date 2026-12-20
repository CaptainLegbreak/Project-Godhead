# Lobby channel crypto

How the lobby/game server (plain TCP, port 24507) establishes its encrypted
channel with the client, via an authenticated Diffie-Hellman handshake. This is
the spec as implemented clean-room in `server/eso_crypto.py` (self-tested against
NIST FIPS-197 and SP800-38A vectors, DH symmetry, and a full two-sided channel
round-trip). Everything here is for a local server talking to a client you own.

## Handshake

1. **Client → server `0x30`** — a UUID, a version string, and five 1024-bit DH
   public keys (CKEY1…CKEY5), freshly generated each connection.
2. **Server → client `0x13` + `0x08`** — a session-init frame, then the server's
   ephemeral public keys and a 16-byte value `V`, carried as five blocks.
3. After `0x08` the channel is encrypted.

## DH group

RFC 5114 1024-bit MODP group with a 160-bit subgroup (`p`, `g`, `q` per the spec;
they match the constants in the client).

## Keys

Two per-direction AES-256 keys:

```
KeyDec = SHA256( minBE(Shared_static) ‖ minBE(Shared_ephemeral_dec) )   # client → server
KeyEnc = SHA256( minBE(Shared_static) ‖ minBE(Shared_ephemeral_enc) )   # server → client
```

where `minBE(x)` is `x` as big-endian bytes with leading zero bytes stripped, and

```
Shared_static      = pow(CKEY1_pub, server_static_priv,    p)   # the authenticated half
Shared_ephemeral_* = pow(CKEY2/3_pub, server_ephemeral_priv, p)
```

`Shared_static` is the half a local server cannot forge without the baked
server-static private key — see **Server-static key** below.

## Cipher

**AES-256-CTR, IV = V.** The 128-bit counter is seeded with `int(V)` big-endian
and incremented by one per block; the keystream is a continuous stream per
direction.

## Inner message envelope

Once decrypted, the plaintext is a sequence of NetworkService (NS) messages, all
big-endian:

```
[4B Data_Size][2B NS_version=0x0001][2B streamID][4B size][2B opcode (0x41xx)][payload]
```

The first observed message is opcode `0x4112` on streamID 6. Per-opcode payload
layouts are the open work (see `protocol.md` and `status.md`).

## Server-static key

The client ships with a baked server-static public key, and the authenticated
half of the agreement (`Shared_static`) is computed against it. A local server you
own cannot produce the matching private key, so it instead points the client at a
server-static keypair it holds: `tools/eso_replace_pubkey.py` installs a public key
(whose private key `server/eso_gameserver.py` holds, via `server/server_static_key.json`)
into the running client. With that in place, both sides derive identical
`KeyDec`/`KeyEnc`.

## Two pairing assumptions (pending a live retail capture)

Two details default to a 2014 reference's ordering and are one-line knobs in
`eso_gameserver.py`:

1. **Which client public-key wire position maps to which role** —
   `CKEY_WIRE_INDEX` (env `ESO_CKEY_MAP`). CKEY1 = static-paired, CKEY2 → KeyDec,
   CKEY3 → KeyEnc.
2. **The `0x08` ephemeral-block order.**

You no longer permute these by hand. If the configured pairing does not decrypt the
first encrypted client frame, the game server tries every combination
(`server/eso_pairing.py`: 5 static positions x 4 KeyDec positions x 4 `0x08` blocks,
plus alternate KDF encodings) and switches to the one that yields an NS envelope. It
saves the result to `server/pairing_detected.json` and loads it on the next start.

The search only sees client->server traffic, so it confirms **KeyDec** (CKEY1, CKEY2 and
the ephDec block). **KeyEnc** stays a guess (configured CKEY3 / ephEnc, moved off any
detected position) until the client is seen answering a server frame.

Every connection also writes `captures/v2_<ts>_handshake.json` (client publics, all
server private keys, V, the first encrypted frames), so a failed live run can be
re-analysed offline with `python3 -I server/eso_pairing.py <dump>`. No candidate at all
almost always means the client is not using our server-static key (the pubkey patch
lost the race). `tools/ingest_plaintext.py` will still surface any envelopes in the raw
plaintext.
