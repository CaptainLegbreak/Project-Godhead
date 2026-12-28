# Record schema — status

## Verified collection links

[Pair 300 audit](pair300.md) documents the five child lists in pair 270,
the variable-length pair 300 body, and parent checks against pairs 299
and 301. Run [the read-only parser](../tools/audit300.py) on local exports.
The audit runs independently of the server and has no runtime dependencies beyond Python.

## Scope

The FA/FB record boundaries and embedded names are useful starting points.
A uniform header, Pascal string and trailing float array failed across the
full table. Use table-specific layouts and validate references against
both the collection list and the target record. Preserve unresolved bytes
when researching new fields. Other tables may use different layouts.

## Note on animations specifically

These tables hold animation *definitions/metadata* (names and parameters). The
actual motion/keyframe data is in Granny (`.gr2`) assets handled by
`granny2_x64.dll` — a separate, proprietary format. "Changing an animation's
motion" lives there, not in these data tables.
