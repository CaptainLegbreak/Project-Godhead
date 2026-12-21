# Offline channel-key search — standing negative result

`tools/channel_key_search.py` tests, against a real local-server capture, every
channel-key hypothesis that can be checked from wire data. This records what it
covers and the result, so the space is not re-searched by hand.

## Why this is checkable offline

The channel key is `key = SHA256(input)` (confirmed; `docs/channel-crypto.md`). For
a *local* server run we hold the server's ephemeral **private** keys, so we can
compute every DH agreement the client could have formed with our `0x08` ephemerals,
try each plausible `input` encoding, AES-CFB-decrypt the client's `0x11` frame, and
check whether the result is structured (the NS `00 01` marker, or entropy well
below the ~7.93 bits/byte of the raw ciphertext).

## Space covered

For one capture (`V`, 5 client pubs, 4 server ephemeral privates, the `0x11` frame):

- 20 ephemeral agreements (4 server ephemerals × 5 client pubs).
- 5 integer encodings each: `be128`, `min` (minimal big-endian), `le128`, `lemin`,
  `leword` (byte-swapped 32-bit words).
- `input` = the encoded agreement alone, or with one transcript element placed as a
  **prefix** or a **suffix**: `V`, the UUID, each of the 4 server pubs, each of the
  5 client pubs.
- Cipher AES-256-CFB-128, IV ∈ {`V`, zero}.

≈4600 key hypotheses per capture.

## Result

**Negative.** Every decrypt keeps full-length entropy ≈7.93 bits/byte — identical
to the raw ciphertext — and none yields the NS marker. This is on top of the
earlier, separately-recorded negatives (single and combined ephemeral agreements in
all encodings and modes; the 28 live in-memory AES keys). See
`docs/channel-crypto.md` → *The blocker*.

## Trust in the negative

`--self-test` constructs a synthetic client whose key is a *known* transcript
recipe (`SHA256(V ‖ be128(agreement))`), encrypts structured NS data with it, and
asserts the search **recovers that exact recipe** and **rejects random ciphertext**.
So a real hit, had one existed in the searched space, would have been found.

## What is NOT covered (and why)

- Multi-element transcript concatenations and orderings beyond a single prefix/suffix
  (combinatorial; the single-element pass already covers the CryptoPP-idiomatic
  cases, and the earlier agreement-combination pass covers multi-agreement inputs).
- Any `input` containing a secret **not on the wire** — a client-side static key, or
  an agreement against a server static private key. This is the suspected real case,
  and no offline search can reach it: it needs a runtime read of the hash input in
  the client (see `docs/channel-crypto.md` → avenues), which is work on the user's
  own machine and their decision, not something this repo automates.

## Reproduce

```sh
python3 -I tools/channel_key_search.py --self-test
python3 -I tools/channel_key_search.py \
    --debug  captures/v2_<ts>_debug.txt \
    --frame  captures/v2_<ts>_chan.bin \
    --uuid   <uuid-from-0x30>
```

(Captures are gitignored — bring your own from a local run.)
