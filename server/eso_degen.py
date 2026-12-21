#!/usr/bin/env python3
r"""eso_degen.py -- degenerate-ephemeral probe for the lobby channel (UNVERIFIED).

Purpose: narrow the unknown SHA-256 *input encoding* for the channel key, given that
the key itself is blocked (docs/channel-crypto.md). This does NOT solve the channel
and has NOT been confirmed against a live client — it is a probe to run once the
input *layout* is otherwise known, or to gather a clean data point.

Idea (from the RE notes): the client accepts a degenerate server ephemeral public of
`1` with no validation. If the server sends `pub = 1` in a `0x08` ephemeral slot, the
DH agreement for that slot collapses to the constant `1` (`pow(1, x, P) == 1`) on both
sides. With the agreement value pinned to a known constant and `V` pinned to a fixed
IV, the only remaining unknown in `key = SHA256(input)` for that slot is the *encoding*
of the agreement and any transcript bytes mixed in — a far smaller space, and one a
single live run can disambiguate by which encoding decrypts the resulting `0x11` frame.

IMPORTANT, read before using:
- This is for a client you own, offline. It changes nothing on any live service.
- It is UNVERIFIED: no run has confirmed the client accepts `pub=1` *and* proceeds to
  send a channel frame, nor that the resulting input matches a `SHA256(encoding(1))`
  recipe. Treat a decrypt as real only if it shows the NS `00 01` marker.
- Sending `pub=1` is a deliberately weak/degenerate key. Never do anything like this
  against a real server or a key you don't own; here both ends are yours and local.

What this module provides:
- `degenerate_0x08_blocks(V)`: the five `0x08` blocks with every ephemeral pub set to
  `1` and `V` in the middle slot, for a game server running in probe mode.
- `known_constant_inputs(V, transcript)`: the SHA-256 inputs to try when the agreement
  is the constant `1` (encodings of 1, alone and with transcript bytes).
- `sweep_known_constant(ct, V, transcript)`: AES-CFB-decrypt a reassembled `0x11`
  ciphertext under those keys and report any that yields NS structure.

Wire it into server/eso_gameserver.py behind an explicit env flag (e.g. ESO_DEGEN=1)
so it is never on by default. A live confirmation is the user's step on their machine.

  python3 -I eso_degen.py --self-test
"""
import hashlib
import os
import struct
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import eso_crypto  # noqa: E402

V_BLOCK = 2  # 0x08 block index carrying V


def _be128(n): return n.to_bytes(128, "big")


def degenerate_0x08_blocks(V):
    """Five 0x08 blocks: ephemeral pubs all = 1 (degenerate), V in the middle slot.
    The server still sends real, well-formed 128-byte blocks; only the value is weak."""
    one = _be128(1)
    return [V if b == V_BLOCK else one for b in range(5)]


def _encodings_of(n):
    be = _be128(n)
    return {
        "be128": be,
        "min": eso_crypto.min_be(n),
        "le128": n.to_bytes(128, "little"),
        "lemin": eso_crypto.min_be(n)[::-1],
        "leword": b"".join(be[i:i + 4][::-1] for i in range(0, 128, 4)),
        "raw1": b"\x01",  # the agreement literally serialized as the byte 0x01
    }


def known_constant_inputs(V, transcript=None):
    """SHA-256 inputs to try when the agreement is the constant 1.
    transcript: optional dict {name: bytes} of handshake bytes to mix in."""
    transcript = transcript or {}
    out = {}
    for en, enc in _encodings_of(1).items():
        out[f"agree={en}"] = enc
        for tn, tv in transcript.items():
            out[f"{tn}+agree={en}"] = tv + enc
            out[f"agree={en}+{tn}"] = enc + tv
    return out


def _cfb_decrypt(key, iv, data):
    out = bytearray()
    fb = iv
    for i in range(0, len(data) - (len(data) % 16), 16):
        ks = eso_crypto.aes256_encrypt_block(key, fb)
        blk = data[i:i + 16]
        out += bytes(a ^ b for a, b in zip(blk, ks))
        fb = blk
    return bytes(out)


def _cfb_encrypt(key, iv, data):
    out = bytearray()
    fb = iv
    for i in range(0, len(data) - (len(data) % 16), 16):
        ks = eso_crypto.aes256_encrypt_block(key, fb)
        blk = data[i:i + 16]
        ct = bytes(a ^ b for a, b in zip(blk, ks))
        out += ct
        fb = ct
    return bytes(out)


def sweep_known_constant(ct, V, transcript=None, report=print):
    """Try the known-constant keys against a reassembled 0x11 ciphertext.
    A hit (NS 00 01 marker) would pin the encoding; absence is inconclusive here
    (the real input may still involve a secret not modeled)."""
    hits = []
    for name, inp in known_constant_inputs(V, transcript).items():
        key = hashlib.sha256(inp).digest()
        for ivn, iv in (("V", V), ("zero", bytes(16))):
            pt = _cfb_decrypt(key, iv, ct)
            if pt[4:6] == b"\x00\x01":
                hits.append((f"{name}/iv={ivn}", pt[:32].hex()))
    for rec, head in hits:
        report(f"  *** degen candidate {rec} head={head}")
    if not hits:
        report("  no degenerate-constant key produced an NS marker (inconclusive)")
    return hits


def _selftest():
    import secrets
    V = secrets.token_bytes(16)
    blocks = degenerate_0x08_blocks(V)
    assert blocks[V_BLOCK] == V and all(b == _be128(1) for i, b in enumerate(blocks) if i != V_BLOCK)
    # pow(1, x, P) collapses to 1 on both sides
    assert pow(1, secrets.randbelow(1 << 160), eso_crypto.P) == 1
    # if the client's input were SHA256(be128(1)) under CFB IV=V, the sweep must find it
    key = hashlib.sha256(_be128(1)).digest()
    plain = b"".join(struct.pack(">IHHIH", 10, 1, 6, 2, 0x4112) + b"\x00\x00" for _ in range(20))
    ct = _cfb_encrypt(key, V, plain)
    hits = sweep_known_constant(ct, V, report=lambda *a: None)
    assert any(h[0] == "agree=be128/iv=V" for h in hits), hits
    # random ciphertext -> no hit
    assert not sweep_known_constant(secrets.token_bytes(len(ct)), V, report=lambda *a: None)
    print("eso_degen.py: self-test passed (degenerate blocks + known-constant sweep)")


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        _selftest()
    else:
        print(__doc__)
