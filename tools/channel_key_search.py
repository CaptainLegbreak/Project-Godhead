#!/usr/bin/env python3
r"""channel_key_search.py -- offline search for the lobby channel key (LOCAL / OFFLINE).

The lobby channel key is `key = SHA256(input)` (confirmed from the client image;
see docs/channel-crypto.md). `input` is a DH agreement result, possibly concatenated
with handshake-transcript bytes, in an unknown encoding. This tool reproduces, from
a single local-server capture, the key-derivation hypotheses that can be checked
offline and reports whether any of them decrypts the client's `0x11` channel frame.

It exists so that (a) the transcript-concatenation avenue is tested reproducibly and
(b) nobody repeats the searches already shown negative. It does NOT attempt to defeat
the client's anti-tamper protector or read client memory — those are out of scope.

Inputs (all from one connection, from your own run; captures are gitignored):
  --debug  a *_debug.txt with lines: V=..., client_pub0..4=..., server_priv0..3=...
  --frame  that session's v2_*_chan.bin (the client's 0x11 frame)

  python3 -I tools/channel_key_search.py --debug captures/v2_X_debug.txt --frame captures/v2_X_chan.bin
  python3 -I tools/channel_key_search.py --self-test     # no capture needed; proves the search works

A positive result prints `*** CANDIDATE` with the recipe; a negative prints that the
whole searched space is random (no structure). See docs/channel-key-search.md for the
space covered and the standing negative result.
"""
import argparse
import hashlib
import math
import os
import struct
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "..", "server")):
    if os.path.exists(os.path.join(_p, "eso_crypto.py")):
        sys.path.insert(0, _p)
        break
import eso_crypto  # noqa: E402

P = eso_crypto.P


# ── encodings of a DH agreement integer ──────────────────────────────────────────
def _be128(n): return n.to_bytes(128, "big")
def _min(n): return eso_crypto.min_be(n)
def _le128(n): return n.to_bytes(128, "little")
def _lemin(n): return eso_crypto.min_be(n)[::-1]
def _leword(n):
    b = _be128(n)
    return b"".join(b[i:i + 4][::-1] for i in range(0, 128, 4))


ENCODINGS = {"be128": _be128, "min": _min, "le128": _le128, "lemin": _lemin, "leword": _leword}


# ── AES-256-CFB-128 decrypt (block-encrypt from eso_crypto; CryptoPP CFB_Mode) ────
def cfb_decrypt(key, iv, data):
    out = bytearray()
    fb = iv
    for i in range(0, len(data) - (len(data) % 16), 16):
        ks = eso_crypto.aes256_encrypt_block(key, fb)
        blk = data[i:i + 16]
        out += bytes(a ^ b for a, b in zip(blk, ks))
        fb = blk
    return bytes(out)


def cfb_encrypt(key, iv, data):
    out = bytearray()
    fb = iv
    for i in range(0, len(data) - (len(data) % 16), 16):
        ks = eso_crypto.aes256_encrypt_block(key, fb)
        blk = data[i:i + 16]
        ct = bytes(a ^ b for a, b in zip(blk, ks))
        out += ct
        fb = ct
    return bytes(out)


def shannon(b):
    if not b:
        return 0.0
    from collections import Counter
    n = len(b)
    return -sum(v / n * math.log2(v / n) for v in Counter(b).values())


def gate(prefix):
    """Cheap pre-filter on a short decrypt. True NS plaintext (correct key, IV=V)
    shows the 00 01 marker in block 0; structured data also compresses the entropy
    even over a short window, though short-window entropy is noisy so the threshold
    is deliberately generous (random ~6.7 over 144B)."""
    reasons = []
    if prefix[4:6] == b"\x00\x01":
        reasons.append("NS_marker@4")
    if len(prefix) >= 144 and shannon(prefix[16:144]) < 6.0:
        reasons.append("low_prefix_entropy")
    return bool(reasons), reasons

def confirm(pt):
    """Full-length check for a gated candidate: NS marker and sub-random entropy."""
    reasons = []
    if pt[4:6] == b"\x00\x01":
        reasons.append("NS_marker@4")
    ent = shannon(pt)
    if len(pt) >= 512 and ent < 7.5:
        reasons.append(f"low_entropy={ent:.2f}")
    return bool(reasons), reasons


# ── capture parsing ──────────────────────────────────────────────────────────────
def parse_debug(path):
    d = {}
    with open(path, errors="ignore") as f:
        for ln in f:
            if ln[:1].isalpha() and "=" in ln and not ln.startswith("cand"):
                k, _, v = ln.strip().partition("=")
                d[k] = v
    V = bytes.fromhex(d["V"])
    cpub = [int(d[f"client_pub{i}"], 16) for i in range(5)]
    spriv = [int(d[f"server_priv{i}"], 16) for i in range(4) if f"server_priv{i}" in d]
    spub = [int(d[f"server_pub{i}"], 16) for i in range(4) if f"server_pub{i}" in d]
    return V, cpub, spriv, spub


def reassemble_ciphertext(frame):
    """Concatenate the raw bytes wrapped by the 15 zlib-STORED blocks in a 0x11 frame."""
    ct = bytearray()
    i = 0
    sizes = []
    while True:
        j = frame.find(b"\x78\x9c\x01", i)
        if j < 0:
            break
        ln = struct.unpack("<H", frame[j + 3:j + 5])[0]
        nlen = struct.unpack("<H", frame[j + 5:j + 7])[0]
        if (ln ^ 0xFFFF) != nlen:
            i = j + 1
            continue
        ct += frame[j + 7:j + 7 + ln]
        sizes.append(ln)
        i = j + 7 + ln
    return bytes(ct), sizes


# ── the search ───────────────────────────────────────────────────────────────────
def transcript_pieces(V, cpub, spub, uuid=b""):
    pieces = {"V": V}
    if uuid:
        pieces["uuid"] = uuid
    for i, x in enumerate(spub):
        pieces[f"spub{i}"] = _be128(x)
    for i, x in enumerate(cpub):
        pieces[f"cpub{i}"] = _be128(x)
    return pieces


def search(ct, V, cpub, spriv, spub, uuid=b"", ivs=None, report=print):
    ivs = ivs or {"V": V, "zero": bytes(16)}
    agreements = {(s, c): pow(cpub[c], spriv[s], P) for s in range(len(spriv)) for c in range(len(cpub))}
    pieces = transcript_pieces(V, cpub, spub, uuid)
    tried = 0
    hits = []
    for (s, c), ag in agreements.items():
        for en, fn in ENCODINGS.items():
            a = fn(ag)
            candidates = [("plain", a)]
            for pn, pv in pieces.items():
                candidates.append((f"pre:{pn}", pv + a))
                candidates.append((f"suf:{pn}", a + pv))
            for tag, inp in candidates:
                key = hashlib.sha256(inp).digest()
                for ivn, iv in ivs.items():
                    tried += 1
                    pre = cfb_decrypt(key, iv, ct[:160])
                    g, _ = gate(pre)
                    if not g:
                        continue
                    pt = cfb_decrypt(key, iv, ct)       # full decrypt only for gated candidates
                    ok, why = confirm(pt)
                    if ok:
                        rec = f"s{s}c{c}/{en}/{tag}/iv={ivn}"
                        hits.append((rec, why, pt[:32].hex()))
    report(f"searched {tried} key hypotheses over {len(ct)} ciphertext bytes")
    for rec, why, head in hits:
        report(f"  *** CANDIDATE {rec}  {why}  head={head}")
    if not hits:
        report("  no candidate: every decrypt is high-entropy (random) with no NS marker — NEGATIVE")
    return hits


# ── self-test: plant a known key, confirm the search finds it ─────────────────────
def _selftest():
    import secrets
    # a synthetic "client": 5 client keypairs, 4 server ephemerals, a V
    cpriv = [eso_crypto.gen_keypair() for _ in range(5)]
    spriv_pub = [eso_crypto.gen_keypair() for _ in range(4)]
    cpub = [p for _, p in cpriv]
    spriv = [k for k, _ in spriv_pub]
    spub = [p for _, p in spriv_pub]
    V = secrets.token_bytes(16)
    # the "true" recipe the search must discover: SHA256(V ‖ be128(agreement(server2, client3)))
    agreement = pow(spub[2], cpriv[3][0], P)           # client computes it its way
    assert agreement == pow(cpub[3], spriv[2], P)      # server derives the same
    true_key = hashlib.sha256(V + _be128(agreement)).digest()
    # a structured NS plaintext, encrypted with the true key under CFB IV=V
    plain = b"".join(struct.pack(">IHHIH", 10, 1, 6, 2, 0x4112) + b"\x00\x00" for _ in range(40))
    ct = cfb_encrypt(true_key, V, plain)
    assert cfb_decrypt(true_key, V, ct) == plain, "CFB self-inverse failed"
    hits = search(ct, V, cpub, spriv, spub, report=lambda *a: None)
    recipes = [h[0] for h in hits]
    assert any(r == "s2c3/be128/pre:V/iv=V" for r in recipes), f"search did not find the planted key: {recipes}"
    # and a genuinely random ciphertext yields no candidate
    rnd = secrets.token_bytes(len(ct))
    assert not search(rnd, V, cpub, spriv, spub, report=lambda *a: None), "false positive on random data"
    print("channel_key_search.py: self-test passed "
          "(planted key recovered; random data rejected)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--debug")
    ap.add_argument("--frame")
    ap.add_argument("--uuid", default="", help="optional UUID string from the 0x30 (adds it to the transcript pieces)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        _selftest()
        return 0
    if not (a.debug and a.frame):
        ap.error("need --debug and --frame (or --self-test)")
    V, cpub, spriv, spub = parse_debug(a.debug)
    if not spriv:
        print("this debug.txt has no server_priv* lines — the search needs the server's "
              "ephemeral private keys from that run.", file=sys.stderr)
        return 2
    with open(a.frame, "rb") as f:
        ct, sizes = reassemble_ciphertext(f.read())
    print(f"reassembled {len(ct)} ciphertext bytes from {len(sizes)} blocks {sizes}")
    hits = search(ct, V, cpub, spriv, spub, uuid=a.uuid.encode())
    return 0 if hits else 1


if __name__ == "__main__":
    sys.exit(main())
