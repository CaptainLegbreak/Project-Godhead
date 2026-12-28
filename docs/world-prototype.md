# Independent Region world prototype

This branch extends the three-role stand-in client flow with a small authoritative
world. It is an original local protocol for Godhead research. It does not implement
retail ESO Region messages, coordinate units, maps, collision, or combat.

## Flow

1. The Character role checks that the selected character belongs to the connected
   account and issues a random, single-use handoff pair, valid for 60 seconds.
2. Region `0x0100` consumes that pair and associates the connection with its
   character. A replay or unknown pair gets a negative acknowledgment.
3. The stand-in client sends `0x7001` with three signed 32-bit integer coordinates.
   Region validates a maximum 10-unit change per axis per update and persists the
   position in SQLite. These local bounds are only test controls; they are not a
   velocity model.
4. The stand-in client polls `0x7002` for positions of online characters in the
   same zone. Connections are removed from the online set when they close.

The `world_positions` table uses the existing character ID as a foreign key, so a
deleted character's position is removed by SQLite cascade. The account and world
state share the same SQLite database. No extracted game data is stored.

## Reproduce

```sh
python -m unittest discover -s tests -p test_world_e2e.py -v
python -m unittest discover -s tests -v
python tools/fake_role_client.py
```

The dedicated tests use two simultaneous Region clients, confirm each can see the
other's state, reject handoff replay and a large move, verify account ownership,
then restart the orchestrator and read the persisted position. The full suite also
exercises the earlier character and transport behavior.

## Limits

`0x7001` and `0x7002` are reserved here only for the independent client. Polling
provides a simple synchronization baseline; later updates can add tick scheduling,
movement time budgets, collision, interest management, and push replication. A
server bound to a LAN interface currently has no authentication or encryption, so
the stand-in protocol should only be run on a trusted LAN.

## First-login spawn

`ESO_WORLD_SPAWN=x,y,z` (or `Config(spawn=(x, y, z))`) sets where a character
stands the first time it enters. Later logins use the saved position. The
independent Amaranth client treats one Region unit as 0.1 m, so the 10-unit limit
is one metre per update.
