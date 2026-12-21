#!/usr/bin/env python3
r"""eso_pairing.py -- find the lobby key pairing from the client's first encrypted frame.

Two handshake details are unconfirmed against a retail client (docs/channel-crypto.md):

  1. which of the 5 client DH publics in 0x30 (wire order) is CKEY1 (static-paired) and
     which is CKEY2 (-> KeyDec, client->server), and
  2. which of the server's four ephemeral publics in the 0x08 reply (blocks 0,1,3,4;
     block 2 is V) the client pairs with CKEY2.

The server holds every private key involved, so instead of guessing and relaunching the
client, it can try every combination against the first encrypted client frame and keep
the one that decrypts to an NS envelope (the `00 01` marker at +4). That is
5 x 4 x 4 = 80 pairings, times a few KDF encodings: well under a second in pure Python.

KeyEnc (server->client) cannot be confirmed from client traffic alone; after a KeyDec
hit the server keeps the configured CKEY3 / ephEnc position (or the nearest unused one)
and labels it a guess.

Used two ways:
  * by server/eso_gameserver.py, live, when the configured pairing does not decrypt;
  * offline, on the handshake dump the server writes for every connection:

      python3 -I eso_pairing.py captures/v2_<ts>_handshake.json
      python3 -I eso_pairing.py --self-test

Stdlib only; offline; contacts nothing.
"""
import itertools
import json
import os
import secrets
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import eso_crypto  # noqa: E402

V_BLOCK = 2                      # 0x08 block 2 carries the 16-byte IV
EPH_BLOCKS = (0, 1, 3, 4)        # 0x08 blocks that carry server ephemeral publics
DUMP_FORMAT = 1

# KDF variants. 'minbe/static-first' is the documented derivation; the others are cheap
# alternates (same DH results, different hashing) tried so a near-miss still shows up.
KDF_VARIANTS = (
    ('minbe', 'static-first'),
    ('fixed128', 'static-first'),
    ('minbe', 'eph-first'),
    ('fixed128', 'eph-first'),
)
DEFAULT_KDF = KDF_VARIANTS[0]


def _enc(n, how):
    return eso_crypto.min_be(n) if how == 'minbe' else n.to_bytes(128, 'big')


def kdf(shared_static, shared_eph, variant=DEFAULT_KDF):
    import hashlib
    how, order = variant
    a, b = _enc(shared_static, how), _enc(shared_eph, how)
    return hashlib.sha256(a + b if order == 'static-first' else b + a).digest()


def envelope_score(pt):
    """Plausibility of `pt` as the start of an NS envelope stream.
    Returns 0 if the 00 01 marker is missing, else 1..4 (higher = more plausible)."""
    if len(pt) < 6 or pt[4:6] != b'\x00\x01':
        return 0
    score = 1
    n = len(pt)
    data_size = int.from_bytes(pt[0:4], 'big')
    if 4 <= data_size <= n:
        score += 1
    if n >= 12 and int.from_bytes(pt[8:12], 'big') <= n:
        score += 1
    if n >= 14 and pt[12] == 0x41:          # observed opcode form 0x41xx
        score += 1
    return score


class Candidate:
    __slots__ = ('static_wire', 'dec_wire', 'eph_block', 'kdf', 'key_dec', 'score', 'preview')

    def __init__(self, static_wire, dec_wire, eph_block, kdf_variant, key_dec, score, preview):
        self.static_wire, self.dec_wire, self.eph_block = static_wire, dec_wire, eph_block
        self.kdf, self.key_dec, self.score, self.preview = kdf_variant, key_dec, score, preview

    def describe(self):
        return (f'static=wire{self.static_wire} dec=wire{self.dec_wire} '
                f'ephDec=0x08 block {self.eph_block} kdf={self.kdf[0]}/{self.kdf[1]} '
                f'score={self.score}/4 pt[:16]={self.preview.hex()}')

    def as_dict(self):
        return {'static_wire': self.static_wire, 'dec_wire': self.dec_wire,
                'eph_block': self.eph_block, 'kdf': list(self.kdf),
                'key_dec': self.key_dec.hex(), 'score': self.score,
                'pt_preview': self.preview.hex()}


def search(first_payload, client_pubs, static_priv, eph_privs, V, kdf_variants=KDF_VARIANTS):
    """Try every pairing against the first encrypted client payload.

    client_pubs : list of the client's DH publics (ints) in 0x30 wire order.
    eph_privs   : {0x08 block index: server ephemeral private key (int)}.
    Returns candidates with a marker hit, best first."""
    probe = first_payload[:16]
    shared_static = {i: eso_crypto.dh_shared(cp, static_priv) for i, cp in enumerate(client_pubs)}
    shared_eph = {(i, b): eso_crypto.dh_shared(cp, ep)
                  for i, cp in enumerate(client_pubs) for b, ep in eph_privs.items()}
    hits, seen = [], set()
    for s, d in itertools.permutations(range(len(client_pubs)), 2):
        for b in eph_privs:
            for variant in kdf_variants:
                key = kdf(shared_static[s], shared_eph[(d, b)], variant)
                # minBE and fixed-128 encodings coincide for full-width values: keep the first
                if (s, d, b, key) in seen:
                    continue
                seen.add((s, d, b, key))
                if not envelope_score(eso_crypto.AES256CTR(key, V).decrypt(probe)):
                    continue
                pt = eso_crypto.AES256CTR(key, V).decrypt(first_payload)
                hits.append(Candidate(s, d, b, variant, key, envelope_score(pt), pt[:16]))
    # best score first; ties prefer the documented KDF
    hits.sort(key=lambda c: (-c.score, c.kdf != DEFAULT_KDF))
    return hits


def pick(hits):
    """The winning candidate, or None if there is none or the top is ambiguous."""
    if not hits:
        return None
    top = [h for h in hits if h.score == hits[0].score]
    if len(top) == 1:
        return top[0]
    documented = [h for h in top if h.kdf == DEFAULT_KDF]
    return documented[0] if len(documented) == 1 else None


def enc_guess(win, ckey3_wire, eph_enc_block, n_pubs=5):
    """Best guess for the KeyEnc pairing after a KeyDec hit (unconfirmable from C->S).
    Keeps the configured positions unless they collide with the detected ones; for the
    0x08 block, falls back to the mirror of the detected dec block (2014: dec 0 <-> enc 4)."""
    used = {win.static_wire, win.dec_wire}
    if ckey3_wire in used:
        ckey3_wire = next(i for i in range(n_pubs) if i not in used)
    if eph_enc_block == win.eph_block:
        mirror = 4 - win.eph_block
        eph_enc_block = mirror if mirror in EPH_BLOCKS and mirror != win.eph_block else \
            next(b for b in EPH_BLOCKS if b != win.eph_block)
    return ckey3_wire, eph_enc_block


def env_hint(win, ckey3_wire, eph_enc_block):
    """The env settings that pin this pairing for later runs."""
    return (f'ESO_CKEY_MAP=1:{win.static_wire},2:{win.dec_wire},3:{ckey3_wire}  '
            f'ESO_EPH_BLOCKS=dec:{win.eph_block},enc:{eph_enc_block}')


# ── handshake dump (written by the server per connection; read here offline) ──────────

def load_dump(path):
    with open(path) as f:
        d = json.load(f)
    if d.get('format') != DUMP_FORMAT:
        raise ValueError(f'{path}: unsupported dump format {d.get("format")!r}')
    return {
        'client_pubs': [int(h, 16) for h in d['client_pubs']],
        'static_priv': int(d['static_priv'], 16),
        'eph_privs': {int(b): int(v['priv'], 16) for b, v in d['server_eph'].items()},
        'V': bytes.fromhex(d['V']),
        'frames': [bytes.fromhex(h) for h in d.get('enc_frames', [])],
        'configured': d.get('configured', {}),
        'raw': d,
    }


def analyze_dump(path, out=print):
    d = load_dump(path)
    if not d['frames']:
        out('No encrypted client frames in this dump: the client never sent channel data.')
        out('Check that 0x13/0x08 reached the client and that it did not disconnect first.')
        return None
    if len(d['client_pubs']) < 2:
        out(f'Only {len(d["client_pubs"])} client public key(s) parsed from 0x30; cannot search.')
        return None
    hits = search(d['frames'][0], d['client_pubs'], d['static_priv'], d['eph_privs'], d['V'])
    if not hits:
        out('No pairing decrypts the first frame to an NS envelope.')
        out('Most likely the client is not using our server-static key (the pubkey patch '
            'lost the race: raise `watch --seconds`), or the IV/framing assumption differs.')
        return None
    out(f'{len(hits)} candidate(s):')
    for h in hits:
        out('  ' + h.describe())
    win = pick(hits)
    if win is None:
        out('Ambiguous: several candidates score equally. More frames are needed to decide.')
        return None
    cfg = d['configured']
    ck3, enc_b = enc_guess(win, int(cfg.get('ckey3_wire', 0)), int(cfg.get('eph_enc_block', 4)),
                           len(d['client_pubs']))
    out(f'WINNER: {win.describe()}')
    out(f'KeyEnc guess (unconfirmed): CKEY3=wire{ck3}, ephEnc=0x08 block {enc_b}')
    out(f'Pin it: {env_hint(win, ck3, enc_b)}')
    return win


# ── self-test: a simulated client with a random hidden pairing ────────────────────────

def _simulate(static_wire, dec_wire, eph_block, variant=DEFAULT_KDF, plaintext=None):
    ss_priv, ss_pub = eso_crypto.gen_server_static_keypair()
    client = [eso_crypto.gen_keypair() for _ in range(5)]          # (priv, pub) in wire order
    eph = {b: eso_crypto.gen_keypair() for b in EPH_BLOCKS}
    V = secrets.token_bytes(16)
    # the client's view: static share vs our static pub, eph share vs the 0x08 block it pairs
    c_static = eso_crypto.dh_shared(ss_pub, client[static_wire][0])
    c_eph = eso_crypto.dh_shared(eph[eph_block][1], client[dec_wire][0])
    key = kdf(c_static, c_eph, variant)
    pt = plaintext or bytes.fromhex('0000000a00010006000000024112') + b'\x00\x00'
    payload = eso_crypto.AES256CTR(key, V).encrypt(pt)
    return payload, [p for _, p in client], ss_priv, {b: k[0] for b, k in eph.items()}, V, key


def _selftest():
    import random
    rng = random.Random(1234)
    for _ in range(6):
        s, d = rng.sample(range(5), 2)
        b = rng.choice(EPH_BLOCKS)
        payload, pubs, sp, ep, V, key = _simulate(s, d, b)
        win = pick(search(payload, pubs, sp, ep, V))
        assert win and (win.static_wire, win.dec_wire, win.eph_block) == (s, d, b), \
            f'pairing not recovered for {(s, d, b)}'
        assert win.key_dec == key
    # alternate KDF encoding is found too
    payload, pubs, sp, ep, V, key = _simulate(1, 4, 3, ('fixed128', 'eph-first'))
    win = pick(search(payload, pubs, sp, ep, V))
    assert win and win.kdf[1] == 'eph-first' and win.key_dec == key
    # a frame under an unknown key finds nothing
    junk = eso_crypto.AES256CTR(secrets.token_bytes(32), V).encrypt(b'\x00' * 32)
    assert all(h.score < 4 for h in search(junk, pubs, sp, ep, V))
    # enc guess avoids collisions
    c = Candidate(3, 0, 4, DEFAULT_KDF, b'', 4, b'')
    assert enc_guess(c, 0, 4) == (1, 0)
    print('eso_pairing.py: all self-tests passed (pairing recovery, KDF variants, enc guess)')


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0
    if argv[0] == '--self-test':
        _selftest()
        return 0
    return 0 if analyze_dump(argv[0]) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
