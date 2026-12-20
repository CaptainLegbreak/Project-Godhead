#!/usr/bin/env python3
r"""ingest_plaintext.py -- turn a decrypted-channel plaintext capture into a message catalog.

LOCAL / OFFLINE analysis of the owner's own capture. The local game server
(server/eso_gameserver.py) writes the decrypted channel plaintext to a log; this
tool parses that plaintext into the ESO inner-message catalog, so a successful
local run becomes the message catalog with no extra work.

INPUT -- the proxy's `ctx_plain.txt`, one buffer per line:

    IN  len=N : <hex>      # client->server plaintext (C2S)
    OUT len=N : <hex>      # server->client plaintext (S2C)

(IN/OUT and the "len=" are tolerated loosely; any line with a direction token and
a hex run is accepted. Garbled / partial lines are skipped with a note -- the
first real capture is expected to be messy.)

WHAT IT DOES
  - de-hexes each buffer, concatenates per direction (the channel is a continuous stream
    per direction, so this reassembles messages split across ProcessData calls),
  - walks each direction's stream as a sequence of inner message envelopes using
    server/eso_protocol.py (`unpack_message`), resyncing on the NS_version marker
    after any garbage,
  - emits a running catalog keyed [direction -> streamID -> opcode] with observed
    payload sizes/bytes, plus (optional) a raw per-message dump.

ENVELOPE (big-endian), from the 2014 known-plaintext anchor (docs/protocol.md):
  [4B Data_Size][2B NS_ver=0x0001][2B streamID][4B size][2B opcode=0x41xx][payload]

Everything read straight from the bytes is labelled OBSERVED. Anything this tool
guesses about payload structure is labelled INFERRED. Opcode meanings are NOT
known -- the catalog is the raw ground truth, not an interpretation.

USAGE
  python3 -I tools/ingest_plaintext.py captures/ctx_plain.txt
  python3 -I tools/ingest_plaintext.py captures/ctx_plain.txt --raw        # per-message dump too
  python3 -I tools/ingest_plaintext.py --self-test                         # no capture needed
"""
import argparse
import os
import re
import sys

# import the verified serialization module — resolve in BOTH the repo tree (tools/ + ../server)
# and a FLAT device folder (everything in one dir, e.g. C:\Users\Capta\Desktop\eso_local\).
_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "..", "server")):
    if os.path.exists(os.path.join(_p, "eso_protocol.py")):
        sys.path.insert(0, _p)
        break
import eso_protocol  # noqa: E402  (ByteReader, unpack_message, pack_message, NS_VERSION)

HEADER_LEN = eso_protocol.ENVELOPE_HEADER_LEN   # 10 (ver+streamID+size+opcode)
FIXED_PREFIX = 4 + HEADER_LEN                   # 14: Data_Size(4) + header(10) -> payload start
SANE_DATA_SIZE = range(4, 0x200)                # plausibility bound for Data_Size
SANE_PAYLOAD = 0x200000                         # 2 MiB payload sanity cap

_LINE = re.compile(r'\b(IN|OUT)\b.*?([0-9A-Fa-f]{4,})\s*$')


def parse_log(path):
    """Yield (direction, raw_bytes, lineno). Tolerant of junk; skips unusable lines."""
    skipped = 0
    with open(path, "r", errors="replace") as fh:
        for lineno, line in enumerate(fh, 1):
            m = _LINE.search(line)
            if not m:
                if line.strip():
                    skipped += 1
                continue
            direction = "C2S" if m.group(1) == "IN" else "S2C"
            hexrun = m.group(2)
            if len(hexrun) % 2:          # odd nibble -> drop the dangling one
                hexrun = hexrun[:-1]
            try:
                raw = bytes.fromhex(hexrun)
            except ValueError:
                skipped += 1
                continue
            if raw:
                yield direction, raw, lineno
    if skipped:
        print(f"[note] skipped {skipped} unparseable/partial line(s)", file=sys.stderr)


def _looks_like_envelope(buf, off):
    """Cheap plausibility gate used for resync: Data_Size sane + NS_version marker."""
    if off + FIXED_PREFIX > len(buf):
        return False
    ds = int.from_bytes(buf[off:off + 4], "big")
    ver = int.from_bytes(buf[off + 4:off + 6], "big")
    return ds in SANE_DATA_SIZE and ver == eso_protocol.NS_VERSION


def _resync(buf, off):
    """Scan forward for the next plausible envelope start; return index or len(buf)."""
    i = off + 1
    n = len(buf)
    while i + FIXED_PREFIX <= n:
        if _looks_like_envelope(buf, i):
            return i
        i += 1
    return n


def iter_messages(buf):
    """Walk a reassembled direction stream. Yields ('msg', dict) or ('gap', nbytes)."""
    off = 0
    n = len(buf)
    while off + FIXED_PREFIX <= n:
        if not _looks_like_envelope(buf, off):
            nxt = _resync(buf, off)
            yield ("gap", nxt - off)
            off = nxt
            continue
        size = int.from_bytes(buf[off + 8:off + 12], "big")
        if size > SANE_PAYLOAD or off + FIXED_PREFIX + size > n:
            # declared payload runs past what we captured -> truncated/garbled; resync
            nxt = _resync(buf, off)
            yield ("gap", nxt - off)
            off = nxt
            continue
        total = FIXED_PREFIX + size
        try:
            msg = eso_protocol.unpack_message(buf[off:off + total])
        except Exception:
            nxt = _resync(buf, off)
            yield ("gap", nxt - off)
            off = nxt
            continue
        msg["_abs_off"] = off
        msg["_total"] = total
        # OBSERVED anomaly flags (never silently "fix")
        flags = []
        if msg["data_size"] != HEADER_LEN:
            flags.append(f"Data_Size={msg['data_size']}!=header{HEADER_LEN}")
        if (msg["opcode"] & 0xFF00) != 0x4100:
            flags.append(f"opcode_hi={msg['opcode'] >> 8:#x}!=0x41")
        msg["_flags"] = flags
        yield ("msg", msg)
        off += total
    if off < n:
        yield ("gap", n - off)


def _infer_payload(samples):
    """Conservative, clearly-labelled guesses about a payload's shape. INFERRED only."""
    notes = []
    lens = sorted({len(p) for p in samples})
    notes.append(f"payload_len(s)={lens}")
    if lens == [0]:
        notes.append("empty payload (control/ack?)")
        return notes
    # constant leading u32 across all samples of equal length?
    if len(lens) == 1 and lens[0] >= 4:
        heads = {p[:4] for p in samples}
        if len(heads) == 1 and len(samples) > 1:
            notes.append(f"leading 4B constant = {next(iter(heads)).hex()}")
    # printable ascii run (>=4) anywhere in the first sample
    p0 = samples[0]
    run = b""
    best = b""
    for b in p0:
        if 0x20 <= b < 0x7F:
            run += bytes([b])
            if len(run) > len(best):
                best = run
        else:
            run = b""
    if len(best) >= 4:
        notes.append(f"ascii run: {best.decode('ascii', 'replace')!r}")
    return notes


def build_catalog(events):
    """events: list of (direction, msg). Returns ordered catalog dict."""
    cat = {}
    for direction, msg in events:
        key = (direction, msg["stream_id"], msg["opcode"])
        e = cat.setdefault(key, {"count": 0, "payloads": [], "flags": set()})
        e["count"] += 1
        if len(e["payloads"]) < 32:
            e["payloads"].append(msg["payload"])
        for f in msg["_flags"]:
            e["flags"].add(f)
    return cat


def render(cat, totals, raw_events, show_raw):
    out = []
    out.append("=== INGEST SUMMARY ===")
    out.append(f"messages parsed: {totals['msgs']}   gap bytes skipped: {totals['gap']}   "
               f"C2S bytes: {totals['C2S']}   S2C bytes: {totals['S2C']}")
    if totals["msgs"] == 0:
        out.append("")
        out.append("No inner message envelopes found. Either the capture is empty, or the")
        out.append("logged plaintext is at a different layer (e.g. still outer-framed /")
        out.append("compressed). Inspect the raw buffers (--raw) and confirm the swap logged")
        out.append("the decryptor output, not pre-decrypt bytes.")
        return "\n".join(out)

    out.append("")
    out.append("=== MESSAGE CATALOG (OBSERVED: dir / streamID / opcode) ===")
    out.append(f"{'dir':4} {'stream':8} {'opcode':8} {'count':>5}  payload")
    for (direction, stream, opcode) in sorted(cat):
        e = cat[(direction, stream, opcode)]
        lens = sorted({len(p) for p in e["payloads"]})
        sample = e["payloads"][0].hex() if e["payloads"] else ""
        if len(sample) > 48:
            sample = sample[:48] + "…"
        flag = ("  [" + "; ".join(sorted(e["flags"])) + "]") if e["flags"] else ""
        out.append(f"{direction:4} {stream:#06x}  {opcode:#06x}  {e['count']:>5}  "
                   f"len{lens} {sample}{flag}")
        for note in _infer_payload(e["payloads"]):
            out.append(f"{'':27}INFERRED: {note}")

    if show_raw:
        out.append("")
        out.append("=== RAW PER-MESSAGE DUMP (in capture order) ===")
        for direction, msg in raw_events:
            pl = msg["payload"].hex()
            if len(pl) > 96:
                pl = pl[:96] + f"…(+{len(msg['payload']) - 48}B)"
            fl = ("  [" + "; ".join(msg["_flags"]) + "]") if msg["_flags"] else ""
            out.append(f"{direction} off={msg['_abs_off']:#x} stream={msg['stream_id']:#06x} "
                       f"op={msg['opcode']:#06x} size={msg['size']} payload={pl}{fl}")
    return "\n".join(out)


def run(path, show_raw=False):
    streams = {"C2S": bytearray(), "S2C": bytearray()}
    for direction, raw, _ln in parse_log(path):
        streams[direction] += raw
    raw_events = []
    totals = {"msgs": 0, "gap": 0, "C2S": len(streams["C2S"]), "S2C": len(streams["S2C"])}
    for direction in ("C2S", "S2C"):
        for kind, val in iter_messages(bytes(streams[direction])):
            if kind == "msg":
                raw_events.append((direction, val))
                totals["msgs"] += 1
            else:
                totals["gap"] += val
    cat = build_catalog(raw_events)
    print(render(cat, totals, raw_events, show_raw))
    return totals, cat


# ---------------------------------------------------------------------------
def _synth_log(path):
    """Build a synthetic ctx_plain.txt from eso_protocol.pack_message (round-trip oracle)."""
    c2s = (eso_protocol.pack_message(0x0006, 0x4112, b"\x00\x00")
           + eso_protocol.pack_message(0x0006, 0x4112, b"")
           + eso_protocol.pack_message(0x000a, 0x41a0, bytes(range(16))))
    s2c = (eso_protocol.pack_message(0x0001, 0x4101, b"ChrisSildur")
           + b"\xde\xad\xbe\xef"                                   # garbage between messages
           + eso_protocol.pack_message(0x0001, 0x4101, b"Masterkoi"))
    with open(path, "w") as fh:
        # split C2S across two lines to exercise cross-buffer reassembly
        half = len(c2s) // 2
        fh.write(f"IN  len={half} : {c2s[:half].hex()}\n")
        fh.write(f"IN  len={len(c2s) - half} : {c2s[half:].hex()}\n")
        fh.write("GARBLED PARTIAL LINE ignore me zz\n")            # tolerance check
        fh.write(f"OUT len={len(s2c)} : {s2c.hex()}\n")


def _self_test():
    import tempfile
    d = tempfile.mkdtemp()
    p = os.path.join(d, "ctx_plain.txt")
    _synth_log(p)
    totals, cat = run(p, show_raw=True)
    assert totals["msgs"] == 5, f"expected 5 messages, got {totals['msgs']}"
    assert ("C2S", 0x0006, 0x4112) in cat and cat[("C2S", 0x0006, 0x4112)]["count"] == 2
    assert ("C2S", 0x000a, 0x41a0) in cat
    assert ("S2C", 0x0001, 0x4101) in cat and cat[("S2C", 0x0001, 0x4101)]["count"] == 2
    assert totals["gap"] == 4, f"expected 4 garbage bytes resynced, got {totals['gap']}"
    print("\ningest_plaintext.py: self-test PASSED (5 msgs recovered, 4B garbage resynced)")


def main():
    ap = argparse.ArgumentParser(description="parse a plaintext channel capture into a message catalog")
    ap.add_argument("logfile", nargs="?", help="proxy ctx_plain.txt")
    ap.add_argument("--raw", action="store_true", help="also print a per-message dump")
    ap.add_argument("--self-test", action="store_true", help="run the synthetic round-trip test")
    args = ap.parse_args()
    if args.self_test:
        _self_test()
        return
    if not args.logfile:
        ap.error("give a logfile, or --self-test")
    run(args.logfile, show_raw=args.raw)


if __name__ == "__main__":
    main()
