# Pair 300 collection audit

Run from the repository root with Python 3.9 or later. The audit reads four local
JSON exports and writes a report to standard output. Keep exports and reports
outside the checkout. No client, server or network connection is needed.

```sh
python tools/audit300.py /path/to/exports
python -m unittest discover -s tools -p test_audit300.py
```

Supply pair270_raw_records.json, pair299_raw_records.json, pair300_raw_records.json
and pair301_raw_records.json. Each is a JSON array of objects with integer
`id`, hex `body` starting at record byte 21, and optional `len` including the
21-byte prefix. The caller supplies these exports. Add `--labels` for local
inspection of label text. Latin-1 preserves the bytes reversibly.

## Layout observed in the benchmark exports

Offsets are relative to the body. Integers below are unsigned big-endian.
Pair numbers are catalog indices for this dataset. Recheck them on new builds.

Pair 270 has four lists starting at +30, targeting 299, 301, 300 and 274 in
order. After a four-byte scalar comes a fifth list targeting 440 and a
four-byte trailer. Each list has a u32 count followed by that many u32 IDs.
Pairs 299, 300 and 301 carry the parent ID at +4.

| Pair 300 offset | Observed field |
|---|---|
| 0, 4 | Timestamp candidate and parent ID, both u32 |
| 8, 9 | Category byte and u32 scalar |
| 13, 17 | u32 parameter count N and N four-byte words |
| 17 + 4N | u16 byte length followed by the label |
| After label, T+1, T+5, T+13 | References to 301, 299 and 301 respectively |
| T+23, T+27 | u32 count followed by 14-byte blocks |
| After blocks | At least 56 bytes. The parser preserves the entire tail |

T is the first byte after the label. Zero references are skipped. The scalar
often takes round values consistent with a delay, but units and execution
order remain unknown. The labels suggest scripted events. A validated join
does not establish scene playback, a worldspace assignment or a model ID.

## Reproduction baseline

Of 163,157 pair 300 records, 117 carried labels and nine had longer trailers.
The 160,635 parent-listed IDs included 11 missing records. All 160,624 present
records agreed with the listing parent. Another 2,533 records were unlisted,
including 2,461 with parent zero. The following checks cover listed records only.

| Link | Nonzero references | Same parent in both lists and target body | Missing targets |
|---|---:|---:|---:|
| Primary 301 | 160,624 | 160,621 | 3 |
| Optional 299 | 146,523 | 146,517 | 6 |
| Secondary 301 | 10,465 | 10,464 | 1 |

Missing IDs and ownership mismatches are separate counters. A missing target
does not establish why that record was absent. Counts describe one export
and are deliberately excluded from parser assertions.
