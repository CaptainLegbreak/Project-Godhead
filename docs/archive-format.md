# ESO archive format notes

## MNF (MES2 v3) index

- The `.mnf` file is the index; `.dat` files hold the data.
- **Critical v3 detail:** in the per-record block, bytes 16 and 17 are swapped
  relative to the naive layout — `CompressType = byte17`, `ArchiveIndex =
  byte16`. (Confirmed against UESP's `EsoMnffile.cpp`, lines ~137-142.) Getting
  this wrong makes archive indices and compression types nonsensical.
- After the swap, `archive_index` values 0-255 map to `eso0000.dat` …
  `eso0255.dat`.

## DAT sub-files

- Every `game0000.dat` / `eso0000.dat` sub-file begins with an Oodle header
  byte `0x8c`. The record's `compress_type` field reads 0 for all of them, so
  **detect Oodle by the header byte, not the field.**
- Decompress with an Oodle decompressor (open-source `ooz` works). Decompressing
  a record against the wrong archive triggers an `ooz` assertion/SIGABRT, so
  filter records to the correct archive first; `decomp_one.py` isolates each
  decompress in a subprocess to contain crashes.

## Data tables (`FAFAEBEB` / `FBFBECEC`)

- The depot archive (`eso0000.dat`) holds **475** table pairs, ~2.3M records,
  ~196 MB uncompressed.
- Each pair is a `FAFAEBEB` data table + a `FBFBECEC` index. `eso_dump.py`
  decompresses, parses, and dumps records to JSON with auto-detected field
  types. `eso_table_catalog.json` catalogs all 475 with content probes.
- **Not** in `game0000.dat` — those sub-files are DSA-signed UI assets, a
  different thing.

### Identified tables (partial)

| Pair | Contents |
|------|----------|
| 0, 4 | Largest tables (~156K records each) — item/record databases |
| 24 | Animations (`c_attackauto03`, `c_stagger`, `m_gather01`) |
| 25, 26 | Bone / FX attachment points (`mshBn_weapon_R`, `FX_Hand_R`) |
| 30 | Creature definitions (e.g. Giantbat) |
| 46 | Dungeon instances (Vaults of Madness, Volenfell) |
| 50 | Pets / companions |
| 75 | Zones/interiors with a navigation graph (~11,259 rooms) |
| 274 | Worldspace coordinates (WW/WY markers) |
| 388 | VFX / material floats |
