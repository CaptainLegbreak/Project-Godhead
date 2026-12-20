# ESO login & game-server protocol notes

All captures below were taken locally, from the author's own client/session.
UUIDs and account identifiers in examples are redacted/generic.

## Endpoints (HTTP/1.1 over TLS, ALPN http/1.1, no SNI)

Root: `https://live-services.elderscrollsonline.com`

- `GET  /announcement/announcement?message_type=...` — MOTD, no auth.
- `POST /auth/bam` — email/password login (also `/auth/steam`, `/auth/psn`, …).
- `POST /auth/progress` — poll until auth resolves.
- `POST /realm/public_realms` — realm list.
- `POST /login_queue/reservation` — world reservation.
- `GET  /log/collect_esoclienterror?logmessage=...` — client error reporting.

Response envelope: `<zos_platform_response>…<result_code>N</result_code>
<result_message>…</result_message></zos_platform_response>`. `result_code`
2000 = success.

## Login is a two-step (pending → poll) flow

1. `POST /auth/bam` (or `/auth/steam`) → **HTTP 202**, `result_message
   "Authentication Pending"`, body carries a session `uuid`,
   `callback_interval_ms` (2000), `queue_position`, `queue_eta_sec`.
2. `POST /auth/progress` with that `uuid` → final result, carried as a
   `<status>` code:

| status | meaning |
|--------|---------|
| 1 | unknown session; re-poll slower |
| 2 | go to realm selection (client-side) |
| 3 | login incorrect |
| 4 | in queue / reservation waiting; keep polling |
| 5 | success + auto-connect reservation |
| 6 | reservation failed |
| 10 | OTP required |

Returning a *final* answer directly from `/auth/bam` (instead of 202→poll)
makes the client reject it — the two-step shape is required.

### Status 5 success payload (shape)

`response.state_data.data` contains `auth_result` (uuid, access_flags,
account_name, email, user_id, repeated `entitlements`), `auth_data`
(email_address, language, realm_id, …), a `reservation_result`
(`connectAddress`, `connectPort`, `realm_id`, `depot_id`, `realm_name`,
`succeeded`), and an `eta` block. Note `connectPort`/`connectAddress` are
camelCase.

## Realm list (`POST /realm/public_realms`)

Request: form param `uuid`. Response: one `<realm>` element per realm with a
large field set (`realm_id`, `realm_name`, `realm_status`, `depot_id`,
`protocol_version`, `major/minor_version`, `build_changelist`, etc.). NA =
`realm_id` 4000 "NA Megaserver", EU = 4001 "EU Megaserver", both `depot_id`
4000. `connect_address`/`connect_port` are **not** here — they arrive only in
the status-5 `reservation_result`.

(Protocol envelope/status tables corroborated by Zane Van Iperen's public
"ESO Login Server" spec; the live endpoints themselves were also captured
directly.)

## Game-server (lobby) binary protocol — ports 24500-24507

After status 5 the client opens a raw TCP connection (not HTTP, not TLS) to
the reserved game server and speaks a custom binary protocol.

### Frame

```
[4B BE total_len] [2B 0x0001] [2B 0x0001] [4B BE inner_len] '+' (0x2b) [opcode] [payload]
```

### Opcodes observed

- `0x30` **handshake**: `[00][uuidlen=0x24][uuid 36][00 00][verlen=0x17][version
  "eso.live.12.1.7.3318083"][00]` then a 4-byte constant `02 b7 d5 d4` and
  **five zlib blocks** (each 128 bytes decompressed). Block framing:
  `[4B decomp_size][4B comp_size][zlib…]`.
- `0x11` **data**: `[4B block_count]` then blocks. First block
  `[4B decomp][4B comp][zlib]`; subsequent blocks carry a 24-byte header
  `[8B flags][00 02][6B 0][4B decomp][4B comp]` then zlib. `block_count`
  matches the number of zlib blocks exactly.

### Handshake crypto

- The five client key blocks are **fresh every connection** (compared across 6
  sessions — all differ), so there is no fixed client key to replay.
- The server replies with its own key blocks (sizes 128,128,16,128,128) and the
  exchange is **authenticated Diffie-Hellman**: the client holds a CryptoPP
  `DL_PublicKeyImpl<DL_GroupParameters_DSA>` and verifies a signature from the
  server. A local server cannot forge that without ZeniMax's private key, so it
  instead points the client at a server-static key it holds (see
  `channel-crypto.md` and `../tools/eso_replace_pubkey.py`).
- Failure surfaces as client error 334 ("Lost lobby connection") /
  `GLOBAL_ERROR_CODE_GLOBBY_ENCRYPTION_KEY_FAILURE`.

### Error codes seen during bring-up

| client error | meaning |
|--------------|---------|
| 201 (7:4:256:*) | login response rejected (seen before the 2-step flow was correct) |
| 301 (3:3:736:10061) | game server connection refused (nothing listening on 24507) |
| 334 (3:1:*) | lost lobby connection (handshake/crypto not satisfied) |

## Inner message / serialization layer (static RE from the client dump)

The offsets below reference the client's own parser code. Everything here is read
**statically from that code** and is correct-by-construction; it has **not** yet
been validated against live decrypted traffic. The channel crypto that gates that
validation is specified in `channel-crypto.md`.

### The byte-stream reader object

Every field read goes through one small reader object. Its layout (confirmed by
decompiling the whole reader family):

| off | type | meaning |
|-----|------|---------|
| +0x08 | u32 | cursor (current read position) |
| +0x0c | u32 | limit / end of buffer |
| +0x10 | u8  | eof/error flag — set to 1 on underflow; all readers no-op once set |
| +0x14 | u32 | **endianness**: `0` ⇒ big-endian, non-zero ⇒ little-endian |
| +0x18 | ptr | buffer base |

The outer frame (protocol.md above) is big-endian, matching `+0x14 == 0`.

### Reader primitives (the serialization library)

Each reader honours `+0x14` and returns the number of bytes consumed (used for
the end-of-message size check, below).

| primitive | RVA | wire | notes |
|-----------|-----|------|-------|
| read u8   | inline (`buf[cursor++]`) | 1B | also several tiny helpers |
| read u16  | `0x1209320` | 2B BE | |
| read u32  | `0x12093b0`, `0x12094a0` | 4B BE | two near-identical entry points |
| read u64  | `0x1209770` | 8B BE | |
| read string (std::string) | `0x1209f80` | `[2B BE len N][N bytes]` | client appends a NUL (the `+1`) |
| read string (ptr/len view) | `0x120a040` | `[2B BE len N][N bytes]` | writes `{len@+0, ptr@+0x10}` |
| read compressed block | `0x120a3e0` | `[4B BE decompSize][4B BE compSize][compSize bytes]` | decompresses via method 1 (zlib) |
| decompress(method,dst,cap,src,len) | `0x120d850` | — | `0`=stored(memcpy), `1`=zlib, `2`=codec@`0x22318c0`, `3/4`=Oodle |

Codecs present in the image: **Oodle** (Kraken/Mermaid/Selkie/Leviathan,
`0x318d064`+), **zlib** (`inflate` @ `0x22297f0`). A base64 decoder lives at
`0x1232bb0` (used by one base64+zlib grid/bitmap message handler at `0x1227f00`).

### Generated per-message deserializers

The actual message/record parsers are **generated** functions — hundreds of them
in RVA `0x23e0000 … 0x249c000`, each called from two sites in the `0x20cxxxx`
region (a handler wrapper that supplies the reader, output struct and flags).
Every one follows the same shape:

```
read u32 declaredSize          ; expected payload byte count
[ if (flags>>3 & 1): read a compressed block and switch the reader to it ]
read field, read field, …      ; each typed read returns its byte count
return (declaredSize == sum-of-bytes-read)   ; built-in size validation
```

**Worked example — `FUN_7ff6aa92ad40` @ `0x23ead40`** (a "game data" record;
error string "Error while loading game data."), fields in wire order:

| # | reader | → struct off | wire |
|---|--------|--------------|------|
| 1 | u32 | (declaredSize) | 4B BE total-size guard |
| — | *(if flag bit3)* compressed-block swap | | |
| 2 | u32 | +0x20 | 4B BE |
| 3 | string | +0x08 | `[2B len][bytes]` |
| 4 | u32 | +0x28 | 4B BE, masked `&0xfdf` into a u16 field |
| 5 | u32 | (type sel) | `1`→set 0x1000, `2`→set 0x2000 bit in +0x28 |
| 6 | u16 | +0x26 | 2B BE |
| 7 | u64 | +0x18 | 8B BE |
| 8 | u32 | +0x40 | 4B BE |
| 9 | u8  | +0x44 | 1B enum 0..3 |
| 10 | *(if flag bit2)* string(view) | +0x30 | `[2B len][bytes]` |

(This is a data/definition-load record, shown as a method demonstration — not an
entry-flow lobby message. The same primitives drive every message.)

### What the generated parsers + `0x223exxx` class actually are (correction)

> **Correction (verified against `tools/mnf.py` + the install on disk).** An earlier
> pass called `FUN_7ff6aa77ffb0` @ `0x223ffb0` a "network message-definition loader"
> and its `u16` table a "message-ID list." **That was wrong.** That loader parses the
> ordinary **ESO MNF archive manifest** — the exact same `MES2` v3 format `tools/mnf.py`
> already implements:
>
> | `mnf.py` field | `FUN_7ff6aa77ffb0` read | meaning |
> |----------------|-------------------------|---------|
> | `MES2` (4) | magic `0x3253454d` | archive magic |
> | `u16 ver == 3` | `u16 == 3` | format version |
> | `u32 nfiles` | count | # file entries |
> | `u16 types[nfiles]` | `count × u16` → BST | per-file **type** codes (not message IDs) |
> | `u16 unk + u32 datasize` | flags + size | block section size |
> | block data | blob → hashmap | the file index (block id 0 sign, id 3 records) |
>
> The headers are byte-identical (`16 + 2·n`). So `0x223exxx` (class vtable `0x34e4228`,
> ctor `FUN_7ff6aa77e830`) is the **MNF archive / resource loader**, and `FUN_7ff6aa77eca0`
> @ `0x223eca0` is "look a resource up in the archive index → decompress → hand to a
> per-type load handler." The install confirms it: the only `MES2 .mnf` files on disk are
> archive manifests (`depot/eso.mnf`, `game/client/game.mnf`, `vo_*/esoaudio*.mnf`) — there
> is **no** networking message-definition `.mnf`.

The hundreds of generated field-parsers in `0x23e0000..0x249c000` are therefore the
**game-data record deserializers** (they carry the string "Error while loading game
data."), i.e. the field-level schema for the archive data tables — see
`record-schema.md`, whose open "field-level record schema" problem these parsers
directly answer. They are **not** confirmed to be the live lobby/world wire messages
(the lobby handler cluster uses a *different* serialization family — see below). The
reader primitives documented above are still exactly right and are shared wire
conventions (big-endian, length-prefixed strings) used by both subsystems.

### The lobby/world netcode is a separate cluster (and the inner dispatch is post-decrypt)

The `LobbyTCPHandler` recv/handshake code lives in RVA `0xaf5000..0xaf9000` (handshake
handler `0xaf8640`, response handler `0xaf8790`; crypto-doc base `0x140000000`). That
cluster calls its **own** serialization helpers (`0x120aa80`, the `0x1236xxx` buffer/
crypto ops, Agree `0x1237280`) and makes **zero** calls to the generated-parser BE
readers — i.e. the netcode and the archive/game-data layer are distinct. There is **no
cleartext `0x41xx` opcode switch** anywhere (verified). The inner message dispatch
happens **after the channel decrypt**, so it does not materialise as a static switch
without a live connection.

**Consequence for the server:** the full opcode → field-layout *catalog* cannot be
pulled offline from this dump. It requires either the channel key + a live capture (so
the decrypted `[streamID][opcode][payload]` stream can be read — see the envelope below),
or a client dump taken while a lobby/world connection is live. What *is* recoverable and
correct-by-construction now is the **message envelope** and the **serialization
primitives** (both below).

### Inner message envelope (the decrypted-channel message header)

Once the 0x11 channel blocks are decrypted + inflated, the plaintext stream is a
sequence of **NetworkService (NS) messages** with this envelope (all multi-byte
fields big-endian, matching the reader primitives above):

```
offset  size  field         notes
0x00    4     Data_Size     BE u32 — total envelope length from here (or payload len; see note)
0x04    2     NS_version    BE u16 — constant 0x0001 marker
0x06    2     NS_streamID   BE u16 — multiplexed channel / network-view id
0x08    4     size          BE u32 — payload size
0x0c    2     opcode        BE u16 — message id, observed form 0x41xx
0x0e    …     payload       `size` bytes
```

Provenance: the decrypted-message format from a 2014 ESO server-emulator reference,
the one known-plaintext anchor. Worked example from that reference:

```
00 00 00 0a | 00 01 | 00 06 | 00 00 00 02 | 41 12 | 00 00
Data_Size=10  ver=1   stream=6  size=2        op=0x4112  payload=00 00
```

**Caveats (honest):** (1) this is a 2014 *beta* capture — treat the *structure* as
the transferable part; retail field widths could differ and are **unvalidated**
against a retail decrypted frame (no channel key yet). (2) `Data_Size` vs `size`
semantics (whole-envelope vs payload-only) is inferred from the single example.
(3) The opcode → message-type mapping is **not** recovered — `0x4112` is the only
concrete opcode we have, and even its meaning is unknown. The envelope is enough to
*frame and route* messages for a local server; the per-opcode payload layouts remain
the open work, gated on the channel key / a live capture.
