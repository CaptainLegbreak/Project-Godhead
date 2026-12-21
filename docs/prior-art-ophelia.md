# Prior art: the 2014 ESO private-server scene (Ophelia / Heripsa / blar0)

This note records the community prior art on the first wave of Elder Scrolls
Online private servers (2013–2014) and ties it to this repo's current
reverse-engineering. It exists to answer one recurring question: *how far did the
original scene get, and does any of it transfer to the current client?*

**Source caveat.** Everything below that is attributed to a forum, blog, or
emulator is **unverified community/forum data**, not authoritative. These were
hobby projects discussed on game-hacking forums; threads contradict each other,
authors declined to share code, and nothing has been independently confirmed.
Treat the *protocol structure* as the transferable part and treat every specific
claim as "reported, not verified." No copyrighted client code or game-client
binary is reproduced here — only protocol facts and citations.

## Lineage

- **Ophelia Core** — the first known TESO private server
  (`teso.ophelia-core.com`, roughly late 2013 to early 2014). Its public test
  phase reportedly allowed character creation and let a player "access the
  world," but the world was empty: no other players and no NPCs. The project is
  now defunct.
  Sources (unverified community data):
  - OwnedCore thread "Ophelia-Core Private Server" —
    <https://www.ownedcore.com/forums/mmo/elder-scrolls-online/elder-scrolls-online-general/433419-ophelia-core-private-server.html>
  - elitepvpers thread "The Elder Scrolls Online Private Server by Ophelia Core" —
    <https://www.elitepvpers.com/forum/elder-scrolls-online/2872163-elder-scrolls-online-private-server-ophelia-core.html>

- **Heripsa** — a second, free server that reportedly continued from
  OpheliaCore's work and reached a final version 1.0.1 in December 2014.
  Source (unverified community data):
  - <http://heripsateso.blogspot.com/>

- **Injection vector.** The reported injection method was a DLL-hijack via
  `version.dll` — the same hijack family as this repo's `inject` /
  `tools/eso_replace_pubkey.py` tooling, which installs a server-static public
  key into the running client.

## Frame grammar (blar0's opcode doc)

Source (unverified community data): OwnedCore thread "Character Server ; Opcode ;
Doc" by **blar0**, posted Jan–Feb 2014, against client version
`eso.live.1.0.0.714440` —
<https://www.ownedcore.com/forums/mmo/elder-scrolls-online/elder-scrolls-online-general/458661-character-server-opcode-doc.html>.
Most fields in that doc were marked unknown.

The framing blar0 described:

- A 4-byte total length, then a header of:
  - `DATA_SIZE_INCLUDE_HEADER` (DWORD) — note this value differs depending on
    whether encryption is on or off
  - `NS_VERSION` (WORD)
  - `NS_STREAMID` (WORD)
  - `DATA_SIZE` (DWORD)
- Then the opcode (WORD), then the opcode data.

Two buffer sub-formats appear throughout:

- `TESO_BUFFER` = `size (WORD)` + data + a trailing null byte.
- `ZLIB_BUFFER` = `uncompressed size (DWORD)` + `compressed size (DWORD)` +
  compressed data.

## Opcode table (blar0, client 1.0.0)

Reported by blar0 for `eso.live.1.0.0.714440`; most meanings were partial or
unknown. Unverified community data.

| Server    | Opcode   | Direction       | Meaning (as reported) |
|-----------|----------|-----------------|------------------------|
| Lobby     | `0x2B10` | client → lobby  | First lobby packet: login, version, `KEYX_PUBLIC`, protocol, language |
| Lobby     | `0x2B12` | lobby → client  | Character-server details, including two QWORDs |
| Lobby     | `0x2B0D` | lobby → client  | Reply to a ping relayed from the character server |
| Region    | `0x0100` | client → region | First region packet; carries the same two QWORDs |
| Character | `0x0110` | client → char   | First packet: UID, language, `KEYX_PUBLIC`, region protocol, version, UUID |
| Character | `0x010A` | client → char   | Signals that communication is now encrypted |
| Character | `0x0114` | client → char   | Request world/region for a character ID (QWORD) |
| Character | `0x0115` | server → client | Character list + slot info |
| Character | `0x0116` | client → char   | Delete character by ID |
| Character | `0x0117` | client → char   | Create: alliance, class, sex, race, body/face, name |
| Character | `0x0118` | server → client | Create OK + character struct |
| Character | `0x0220` | client → char   | Ping; relayed to lobby → `0x2B0D` |
| Character | `0x0240` | —               | Unconfirmed |

Notes from the same doc:

- `KEYX_PUBLIC` values are sent as `ZLIB_BUFFER`s on **both** the lobby
  (`0x2B10`) and the character (`0x0110`) connections.
- Encryption is enabled after `0x010A`.
- Each service (lobby, region, character) runs on its own port.

## Mapping to our captures

The following is **this project's own analysis**, relating blar0's 2014 grammar
to the frames captured against the current client (see `docs/protocol.md` and
`docs/channel-crypto.md`):

- The `00 01 00 01` prefix in our frames is `NS_VERSION = 1` followed by
  `NS_STREAMID = 1` — i.e. blar0's `NS_VERSION` (WORD) + `NS_STREAMID` (WORD).
- Our `0x11` data frame's `[rawlen][storedlen][zlib]` blocks **are** blar0's
  `ZLIB_BUFFER`s (`uncompressed size (DWORD)` + `compressed size (DWORD)` +
  compressed data).
- Our `0x30` handshake frame, which carries five Diffie-Hellman public keys as
  zlib blocks, is `KEYX_PUBLIC` sent as `ZLIB_BUFFER`s — exactly as blar0 reported
  `KEYX_PUBLIC` being carried on the 1.0.0 lobby/character connections.
- Our inner opcodes `2b 30` / `2b 11` are the current-client analogues of blar0's
  `2bXX` lobby opcodes. The opcode *numbers* shifted between client 1.0.0 and the
  current build; the *grammar* did not.
- The repo's existing "NS envelope" / "NS_ver" vocabulary descends directly from
  blar0's `NS_VERSION` / `NS_STREAMID` naming.

## The historical delta (headline)

This is the single most useful finding for the project.

In the **1.0.0 (2014) client**, the key exchange was **on the wire**. A 2014
OwnedCore commenter stated that post-login packets could be decrypted without much
trouble once the public-key packets had been captured — i.e. the material needed
to derive the session keys travelled over the connection.

This repo's **current-client** reverse-engineering found the opposite. The channel
key derives from `SHA256(input1)`, but `input1` is **not reconstructable from the
wire**: it depends on an off-wire, client-side secret. (In the implemented model,
`KeyDec`/`KeyEnc = SHA256(minBE(Shared_static) ‖ minBE(Shared_ephemeral))`, where
`Shared_static` is computed against a baked server-static key the wire does not
reveal — see `docs/channel-crypto.md`.)

**Conclusion.** ZeniMax hardened the channel-key derivation sometime **after**
`eso.live.1.0.0.714440`, adding the off-wire client-side secret that is this
project's current blocker. `eso.live.1.0.0.714440` is ESO's initial launch-era
build (v1.0.0, around April 2014) — the same lineage as the Jan–Mar 2014 "live
beta" client that could be patched up to the launch build. This is why the 2014
toolsets reached character-select on old beta clients but **none** of them
transfer to the current client: they all assumed the key material was observable
on the wire, and on the current client it is not.

## Surviving code

The trail is cold. Summarising what the community threads report (unverified):

- blar0's Python server reportedly reached character-select, but only with an
  **old beta client**; a newer client broke it.
- The Ophelia author said he wrote his server in roughly two days and declined to
  share it.
- Heripsa was distributed at one point, but no live download link was recovered.

All of these targeted the **2014 handshake**. No distributable source has been
recovered. The richest surviving public artifact is **blar0's opcode doc itself**
(the frame grammar and opcode table reproduced above).

## Relevance to this repo

- The **character-select → enter-world** milestone maps to the character-server
  opcodes `0x0115` (character list), `0x0117` (create), `0x0118` (create OK), and
  `0x0114` (request world/region) — on a **separate connection with its own key
  exchange**. This is directly useful for the planned `eso_lobby.py` handler
  registry and for the eventual Lobby / Character / Region server split.
- Our current lobby frames (`2b30` / `2b11`) are the analogues of blar0's lobby
  ops, so the 2014 opcode table is a usable (if renumbered) map of what the client
  expects next after the handshake.

---

*All forum/blog/emulator material cited above is unverified community data,
reproduced here as protocol facts and historical context only. No copyrighted
code and no game-client binary are included in this repository.*
