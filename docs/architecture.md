# Server architecture — the three-role split

ESO is **server-authoritative**: the client is essentially a renderer +
input-sender, and nearly all gameplay logic lives on servers we have no code for.
The retail service is split across **separate services with a handoff between
them**, each on its own port and each running its own key exchange (see
`prior-art-ophelia.md`, blar0's 2014 opcode doc). This repo mirrors that topology
with three local role servers:

```
   client ──0x2B10──▶  LOBBY  ──0x2B12──▶ client        "character server is at host:port"
                         │  (0x2B0D ping reply)
   client ──0x0110/… ─▶ CHARACTER ──0x0118/0x0115─▶ client   create / list characters
                         │  (0x0114 request world)
   client ──0x0100────▶ REGION                           world handoff (stub)
```

The split is implemented as:

| File | Role |
|------|------|
| `server/eso_transport.py` | Shared NS-envelope **framing** + a per-role **opcode registry** + a threaded TCP `RoleServer` + a test `RoleClient`. |
| `server/eso_lobby_server.py` | **LobbyServer** — handshake-then-handoff role. |
| `server/eso_char_server.py` | **CharacterServer** — character select, backed by `server/eso_accounts.py`. |
| `server/eso_region_server.py` | **RegionServer** — world-handoff endpoint (stub). |
| `server/eso_config.py` | The three ports, bind host, and DB path (env-overridable). |
| `server/eso_orchestrator.py` | Launcher — starts all three, sharing one account store. |
| `tools/fake_role_client.py` | Stand-in client that walks the whole chain (no game client). |

> **Scope, stated plainly.** This is a **scaffold + opcode-routing layer**. The three
> role servers speak a **plaintext, local** transport to the stand-in client. They do
> **not** implement the retail lobby channel's authenticated-DH + AES-256-CTR
> encryption, they do **not** talk to a real retail ESO client, and they do **not**
> decrypt the lobby channel. That remains **blocked on an off-wire client secret**
> (`channel-crypto.md`). A retail client cannot connect to these role servers.

## Port map

Local scaffold ports (overridable by env; blar0 confirms each service has its own
port but not which numbers the current client uses):

| Role | Default port | Env var | Transport |
|------|--------------|---------|-----------|
| Lobby | 24500 | `ESO_LOBBY_PORT` | plaintext NS-envelope |
| Character | 24510 | `ESO_CHAR_PORT` | plaintext NS-envelope |
| Region | 24520 | `ESO_REGION_PORT` | plaintext NS-envelope |

Also: `ESO_HOST` (bind/advertise host, default `127.0.0.1`) and `ESO_DB_PATH`
(account/character SQLite DB, default `server/eso_local.db`, gitignored). The
separate crypto-handshake lobby server (`server/eso_gameserver.py`, port 24507) and
the auth/realm HTTP server (`server/eso_server.py`, port 8443) are unchanged.

## Framing

Every role frame is a 4-byte big-endian total length followed by one NS message
envelope (`server/eso_protocol.py`):

```
[4B total len][4B Data_Size][2B NS_version=1][2B streamID][4B size][2B opcode][payload]
```

This is the repo's documented NS envelope (`protocol.md`; and `prior-art-ophelia.md`:
4B total len, `NS_VERSION`, `NS_STREAMID`, `DATA_SIZE`, opcode). String fields use the
repo's `TESO_BUFFER` primitive (`ByteReader/Writer.string` = `[2B len][bytes]`), and
compressed blobs use `ZLIB_BUFFER` (`.block`). The per-role registry in
`eso_transport.py` is the same shape as the lobby channel's registry in
`server/eso_lobby.py`, but one instance per role (each role owns a different opcode
space) instead of a single module-global one.

## Opcode ownership

Opcode numbers and directions are from **`prior-art-ophelia.md`** (blar0's 2014 doc
for `eso.live.1.0.0.714440`; grammar transfers, numbers shifted on the current build).
Payload *layouts* below are this project's **local scaffold formats** — the retail
layouts for these messages are not known.

### Lobby (`eso_lobby_server.py`)

| Opcode | Dir (blar0) | Handler | Status |
|--------|-------------|---------|--------|
| `0x2B10` | client → lobby | `lobby_connect`: read account, reply `0x2B12` | login/`KEYX_PUBLIC` fields **STUB** |
| `0x2B12` | lobby → client | character-server host/port + two handoff QWORDs | **REAL** handoff (local) |
| `0x2B0D` | lobby → client | `lobby_ping_reply`: pong (relayed ping) | **STUB** (local approximation) |

### Character (`eso_char_server.py`)

| Opcode | Dir (blar0) | Handler | Status |
|--------|-------------|---------|--------|
| `0x0110` | client → char | `char_connect`: resolve/create account | **STUB** (`KEYX_PUBLIC`/key exchange not done) |
| `0x010A` | client → char | `char_enable_encryption` | **STUB** (scaffold stays plaintext) |
| `0x0115` | char → client | `character_list`: roster from the store | **REAL** (SQLite) |
| `0x0117` | client → char | `character_create`: persist | **REAL** (SQLite) |
| `0x0118` | char → client | create result (OK / error message) | **REAL** |
| `0x0116` | client → char | `character_delete`: delete | **REAL** (SQLite) |
| `0x0114` | client → char | `request_world`: return Region endpoint | **REAL** endpoint, QWORDs **STUB** |
| `0x0220` | client → char | `char_ping`: relayed-pong `0x2B0D` | **STUB** |

`0x0117` accepts name, race, class, alliance, sex (0 male, 1 female), look (a small number the client picks a body
with) and level. `0x0115` returns them, each entry ending with `u8` sex, `u8` look and `u16` the world the character
was last in (0 for a new one), then nine `u16`: the models of what is worn, as in `0x7004`. Older saves gain these columns when they are opened.

### Region (`eso_region_server.py`)

| Opcode | Dir (blar0) | Handler | Status |
|--------|-------------|---------|--------|
| `0x0100` | client → region | `region_first`: read two QWORDs, ack | **STUB** world handoff |

## Status table (REAL / STUB / BLOCKED)

| Piece | Status | Note |
|-------|--------|------|
| NS-envelope framing / transport | **REAL** | `eso_transport.py`, round-trip tested |
| Per-role opcode registry + dispatch | **REAL** | unknown-opcode + handler-error containment tested |
| Three-port config + orchestrator | **REAL** | distinct ports, shared store |
| Account/character store (SQLite) | **REAL** | `eso_accounts.py`; persists across connections and restarts |
| Character list / create / delete (`0x0115/0x0117/0x0118/0x0116`) | **REAL** | backed by the store, exercised end to end by `fake_role_client.py` |
| Lobby → Character handoff (`0x2B10→0x2B12`) | **REAL** (local) | advertises the live Character port; handoff QWORDs are placeholders |
| Character → Region handoff (`0x0114` → `0x0100`) | **REAL** endpoint / **STUB** payload | endpoint is live; QWORD meaning unknown |
| Ping relay (`0x0220` → `0x2B0D`) | **STUB** | local approximation; no cross-connection relay |
| Region / world entry (`0x0100`) | **STUB** | accepts handoff, enters no world (`status.md`) |
| `0x0110` / `0x010A` per-role key exchange + encryption | **STUB / BLOCKED** | not implemented; see the open question below |
| Retail lobby channel (`0x30`/`0x13`/`0x08`, AES-256-CTR) | **BLOCKED-ON-CHANNEL-KEY** | `eso_gameserver.py`; off-wire secret (`channel-crypto.md`) |
| Talking to a real retail client | **BLOCKED-ON-CHANNEL-KEY** | depends on the above |

## An open question (not a solved path)

blar0's doc shows `KEYX_PUBLIC` on **both** the lobby connection (`0x2B10`) and the
**character** connection (`0x0110`) — i.e. the Character and Region services each run
their **own** key exchange, separate from the lobby channel. A local server controls
**both** sides of those character/region exchanges. So **if** a client ever reached
these role servers, their key exchange *might* be more tractable than the lobby channel
(whose block is an off-wire secret baked into the client).

This is explicitly an **untested, open question, not a solved path**:

- Nothing here has been run against a retail client; the only clients are the stand-ins.
- Reaching the Character/Region connections at all still requires getting past the
  lobby channel first, which is blocked (`channel-crypto.md`).
- Whether the current client's character/region handshakes carry the same off-wire
  hardening as the lobby channel is **unknown**. Do not read this as "the character
  server is solvable."

## Phases a local server would have to satisfy

| Phase | What the client does | What a server must provide | Status here |
|-------|----------------------|----------------------------|-------------|
| 0 | Lobby handshake (authenticated DH) | Server-static DH keypair the client is pointed at (`channel-crypto.md`) | **BLOCKED** on off-wire key |
| 1 | Validate session, request characters | A character roster | **REAL** (scaffold store) |
| 2 | Character create/select | Store + ack the character | **REAL** (scaffold store) |
| 3 | World handoff | Tell the client which game server | **REAL** (scaffold) / layout stub |
| 4 | World entry / load | Stream position, state, zone, objects | **STUB** (none) |
| 5 | Stand in a zone | Answer the tick + movement input | not started — the realistic near-term target |
| 6+ | Combat, AI, loot, quests | Full simulation | multi-year; exists nowhere outside ZeniMax |

Phases 1–3 are protocol serialization; the scaffold above implements a *local* form of
them so the flow can be exercised. Phases 4–5 are where real engineering starts.

### Entry-flow events

The client event taxonomy (`data/events/`) gives the ordered sequence a server must
drive to get in-world:

```
CHARACTER_LIST_RECEIVED → CHARACTER_SELECTED_FOR_PLAY → PREPARE_FOR_JUMP
→ LINKED_WORLD_POSITION_CHANGED → ZONE_UPDATE → PLAYER_ACTIVATED
```

**Caveat:** `EVENT_*` names are the client's Lua/scripting event layer (largely the
public add-on API) — a map of what the client reacts to, not the secret binary wire
format underneath. Scaffolding for understanding server requirements, not the protocol.

## Running it

```sh
python3 -I server/eso_orchestrator.py            # start all three (default/env ports)
python3 -I tools/fake_role_client.py             # self-contained end-to-end demo
python3 -I tools/fake_role_client.py --lobby-port 24500   # drive the running orchestrator
python -m unittest discover -s tests -v          # full suite (incl. roles e2e)
```
