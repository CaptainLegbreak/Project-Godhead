# Server architecture map

ESO is **server-authoritative**: the client is essentially a renderer +
input-sender, and nearly all gameplay logic lives on servers we have no code
for. Two separate servers are involved — a **lobby** (ports 24500-24507,
character select) and a **game/world** server (ports 24100-24131, in-world) —
with a handoff between them.

## Phases a local server would have to satisfy

| Phase | What the client does | What a server must provide | Difficulty |
|-------|----------------------|----------------------------|------------|
| 0 | Lobby handshake (authenticated DH) | A server-static DH keypair the client is pointed at (see `channel-crypto.md`) | Resolved (clean-room `eso_crypto.py`) |
| 1 | Validate session, request characters | A character roster (empty roster + "create" is the minimum) | Moderate (serialization) |
| 2 | Character create/select | Store + ack the character blob | Moderate (serialization) |
| 3 | World handoff | Tell client which game server; it reconnects | Low (same crypto again) |
| 4 | World entry / load | Stream position, state, zone, static objects | High (needs a world model) |
| 5 | Stand in a zone | Answer the periodic tick + movement input | High but bounded — the realistic near-term target |
| 6+ | Combat, AI, loot, quests, progression | Full game simulation | Multi-year; exists nowhere outside ZeniMax |

Phases 1-3 are protocol serialization (tedious, exacting). Phases 4-5 are where
real engineering starts. "Walk around an empty zone with your own character" is
a reachable milestone and a strong base for client-side rendering mods. "ESO
offline" is re-implementing the server simulation.

## Entry-flow events

The client event taxonomy (`data/events/`) gives the ordered sequence a server
must drive to get in-world:

```
CHARACTER_LIST_RECEIVED → CHARACTER_SELECTED_FOR_PLAY → PREPARE_FOR_JUMP
→ LINKED_WORLD_POSITION_CHANGED → ZONE_UPDATE → PLAYER_ACTIVATED
```

**Caveat:** `EVENT_*` names are the client's Lua/scripting event layer (largely
the public add-on API) — a map of what the client reacts to, not the secret
binary wire format underneath (message IDs, byte layouts). They are scaffolding
for understanding server requirements, not the protocol itself.
