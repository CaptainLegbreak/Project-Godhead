# Lobby channel crypto

How the lobby/game server (plain TCP, port 24507) establishes its encrypted
channel with the client. This document is the **honest current state** of the
channel reverse-engineering: what is confirmed from the client image, what has
been ruled out by testing, and the open blocker. Everything here is for a local
server talking to a client you own.

> **Status: the channel is NOT solved.** No run has ever produced a decrypted
> channel frame. The key-derivation model this repo's code was first written
> against (AES-CTR with a patched server-static pubkey) is **contradicted by the
> client disassembly** (see below) and is retained in `server/eso_crypto.py` only
> as a self-tested crypto toolkit and a record of the earlier hypothesis — it does
> not match the client. Read this before writing more netcode.

## Handshake (confirmed)

1. **Client → server `0x30`** — a UUID, a version string, and five 1024-bit DH
   public keys, freshly generated each connection. (All five differ every session,
   so there is **no static key on the wire**.)
2. **Server → client `0x13` + `0x08`** — a session-init frame, then the `0x08`
   payload: `01 00` followed by five length-prefixed blocks in the order
   **`[pub, pub, V, pub, pub]`** — four server ephemeral public keys and the
   16-byte IV `V` as the middle block.
3. **Client → server `0x11`** — the channel-setup frame (see below). The client
   then waits for a valid encrypted server reply and closes after ~0–7 s when it
   does not get one.

## DH group (confirmed)

RFC 5114 1024-bit MODP group, 160-bit subgroup (group 22). `P`/`Q`/`G` are stored
**little-endian** in the client (RVAs in `KDF_FINDINGS` of the RE bundle) and match
the RFC constants. The other baked blobs near them are Montgomery/Barrett
precompute, **not** secrets and **not** a server static key.

## Key derivation (confirmed from the client image)

From Ghidra analysis of the channel-setup function (`eso64` RVA `0x123a820`):

```
key1 = SHA256(input1)      # 32-byte digest used directly as an AES-256 key
key2 = SHA256(input2)
```

Plain SHA-256, standard IV, **no salt, no HMAC, no counter**. Two ciphers are
built (send and recv) into the channel context. `input1`/`input2` are CryptoPP
byte-objects the handshake handler fills with a DH agreement result; they are
allocated, hashed once, then zeroed and freed (transient).

## Cipher (confirmed)

**CryptoPP `CFB_Mode<AES-256>`, IV = `V`.** (Not CTR — the CTR model elsewhere in
this repo's earlier code is wrong for this client.) In CFB a wrong IV corrupts only
the first 16 bytes, so a correct *key* would still show structure from byte 16 on;
it never has in testing, which points at the key input, not the IV.

## `0x11` channel-setup frame (confirmed structure)

```
[4B outer_len][00 01 00 01][4B inner_len][2b 11][4B count=15]
then `count` messages, each:
   [framing descriptor][4B rawlen][4B storedlen][zlib-STORED stream wrapping rawlen bytes]
```

The zlib streams are **STORED** (`78 9c 01 <LEN-LE16> <~LEN-LE16> <raw>`), i.e. not
really compressed — they wrap the raw bytes. Concatenating the 15 decompressed
payloads (observed rawlens e.g. `[80, 314, 102, 106, 202×11]`) gives the
**AES-CFB ciphertext** for the client→server direction (~2.8 KB). The decompressed
payloads are high-entropy (≈7.93 bits/byte) — encrypted, as expected.

## The blocker (what is NOT yet known)

`key = SHA256(input)` where **`input` is not reconstructable from the bytes the
server sees on the wire.** This is the one unknown, and it is load-bearing: without
the exact `input` bytes, a local server cannot derive the channel key and cannot
answer the client.

### Ruled out by testing (do not repeat these)

- `SHA256(single ephemeral agreement)` in encodings {be128, min, le128, lemin,
  leword} × 4 server ephemerals × 5 client pubs, under CFB-128 / CFB-8 / OFB / CBC /
  ECB, IV ∈ {V, 0, prepended}. (~6000 variants.)
- `SHA256(combination of the 4 ephemeral agreements)`: concat forward/reverse,
  pairwise, XOR, sum mod P, both client-key subsets, big/little-endian.
- The **28 AES-256 key schedules captured live** from the client at `0x11`-send do
  not decrypt any block under any of the above modes — i.e. the channel key is not
  among the AES keys the client had resident at that moment (they belong to other
  cipher instances).
- **Transcript-concatenation** (`channel_key_search.py`, this repo): for the real
  local-server capture, all 20 ephemeral agreements × 5 encodings, each with every
  single transcript element (`V`, the UUID ascii/raw, each of the 4 server pubs,
  each of the 5 client pubs) placed as prefix **or** suffix, under CFB with IV ∈
  {V, 0} — 5000 keys. **Negative:** every decrypt keeps full-length entropy ≈7.93
  (identical to the raw ciphertext), and none produces the `00 01` NS marker at
  offset 4. See `docs/channel-key-search.md`.

### What this means

The SHA-256 input depends on data not present in the handshake transcript — most
consistently a **client-side secret** and/or an agreement against a **server
static private key that only ZeniMax holds**. Note there is no baked server-static
*public* key in the client to substitute (only P/Q/G), so the 2014-era
"patch the server pubkey" trick — which targeted the **login RSA**, a different
subsystem — does not apply to this channel. A faithful man-in-the-middle local
server therefore cannot complete this channel from wire data alone.

The remaining avenues all require work on the user's own machine against their own
client, and are the **user's decision**, not something this repo automates:

1. **Runtime read** of `input1`/`input2` at the setup call (`rdx` on entry to
   `0x123a820`) during a live handshake — reads the exact bytes that are hashed,
   which resolves the encoding immediately. Requires getting past the client's
   anti-tamper protector; the RE bundle's notes cover its behavior.
2. **Degenerate-ephemeral probe** (`server/eso_degen.py`, documented there): the
   client accepts a server ephemeral public of `1`, collapsing that agreement to a
   known constant, so a live run can confirm the input *encoding* with the
   agreement value pinned — useful only once (1) has narrowed the input layout.
3. Treat the channel as out of reach for a wire-only server and build on the layers
   that do not need it (assets/data, auth, the message framework) — see
   `status.md`.

## Inner message envelope (for when the channel is readable)

Once a direction's plaintext is in hand, it is a sequence of NetworkService (NS)
messages, big-endian:

```
[4B Data_Size][2B NS_version=0x0001][2B streamID][4B size][2B opcode (0x41xx)][payload]
```

The only observed opcode anchor is `0x4112` (from a 2014 reference). Per-opcode
payload layouts are unrecovered. `server/eso_lobby.py` frames and routes these once
plaintext exists; `tools/ingest_plaintext.py` catalogs a decrypted capture.
