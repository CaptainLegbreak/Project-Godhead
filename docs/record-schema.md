# Record schema — status

## What's solid

Table extraction is reliable: for every `FAFAEBEB`/`FBFBECEC` pair we can
decompress the stream, split it into per-record byte ranges via the `FBFBECEC`
index, and recover the **embedded name strings** correctly. The per-table name
inventories in `data/samples/` are trustworthy on that basis.

## What's NOT solved

The **field-level record schema** — i.e. decoding each record's binary fields
into typed, labelled values (IDs, cross-references, float parameters) — is not
decoded. A first pass assumed a uniform `[header][pascal-string name][float32
params]` layout; it held for a hand-picked record but **failed across the full
table** (headers are not a fixed length, and the trailing bytes do not parse as
a consistent float array). So:

- Treat `data/samples/*.txt` as **string inventories**, not schemas.
- Do not rely on any field offsets/types — they haven't been established.

## What it would take

Proper RE of the `FAFAEBEB` record format per table: determine the header
layout, how the `FBFBECEC` index's flags describe field types, and how records
cross-reference other tables (e.g. a creature in pair 30 pointing at an
animation set in pair 24 and attachment points in 25/26). This is real work and
is the prerequisite for *editing* records rather than just reading their names.

## Note on animations specifically

These tables hold animation *definitions/metadata* (names and parameters). The
actual motion/keyframe data is in Granny (`.gr2`) assets handled by
`granny2_x64.dll` — a separate, proprietary format. "Changing an animation's
motion" lives there, not in these data tables.
