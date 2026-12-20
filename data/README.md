# data/ — structure and metadata only (bring your own client)

This folder ships **no game content**. Godhead distributes the *tools and the
structural analysis*; the actual table/asset strings come from **your own ESO
client**, which you extract locally. This mirrors how WoW server projects work:
ship the extractors and the server, never the copyrighted data.

## What's here

| File | What it is |
|------|------------|
| `eso_table_catalog.json` | Author-produced **metadata** about all 475 depot table pairs — pair index, record count, uncompressed size, flags, id range, and a human label. Carries no extracted strings. |
| `events/eso_events_*.txt` | The client's **public** `EVENT_*` taxonomy (the same names ZOS publishes in `ESOUIDocumentation.txt` for addon authors), grouped and counted. Public API surface, not depot content. |

## What is NOT here (regenerate it from your own install)

Worked-example string inventories (animation names, creature names, attachment
points, etc.) are **not committed** — they're ZOS-authored depot content. Produce
them yourself from the client you own:

```sh
export ESO_DAT=/path/to/your/depot/eso0000.dat
export ESO_OOZ_LIB=/path/to/libooz.so

# list every table pair (reads only your local depot)
python3 tools/eso_dump.py list

# regenerate the sample inventories the docs refer to:
python3 tools/eso_dump.py dump 24 --json  > animations_pair24.txt        # animations
python3 tools/eso_dump.py dump 30 --strings > creatures_pair30.txt       # creatures
python3 tools/eso_dump.py dump 25 --strings > attachment_points_a.txt
python3 tools/eso_dump.py dump 26 --strings > attachment_points_b.txt
```

Everything these commands emit is derived from your own copy of the game. Keep it
local; don't commit it back.
