#!/usr/bin/env python3
r"""eso_crypto.py -- clean-room ESO lobby channel crypto (offline, stdlib only).

!!! MODEL CAVEAT (added after the client disassembly; see ../docs/channel-crypto.md)
    The key-derivation and cipher MODEL in this file --
    KeyDec/KeyEnc = SHA256(minBE(static) || minBE(ephemeral)), AES-256-CTR, IV=V,
    with a patched server-static pubkey -- was the ORIGINAL hypothesis and is
    CONTRADICTED by the client image: the client uses key = SHA256(input) with a
    single input (no static||ephemeral split), AES-256-**CFB** (not CTR), and has no
    baked server-static channel pubkey to patch. The input is not reconstructable
    from wire data (channel UNSOLVED). This module is kept as a correct, self-tested
    crypto toolkit (DH, AES block, CTR, SHA-256 via hashlib) and as a record of the
    earlier model -- NOT as a description of the live channel. For the confirmed
    facts and the CFB-based offline search, see ../docs/channel-crypto.md and
    ../tools/channel_key_search.py.


Implements the lobby handshake key agreement and channel cipher for a LOCAL server
talking to the owner's own client. Written from our own static RE of the current
build (see docs/channel-crypto.md) and cross-checked against the algorithm described
by a 2014 reference emulator; this is our own implementation (no third-party code).

VERIFIED AGAINST THE CURRENT BUILD (eso64_fixed.bin):
  - DH group = RFC-5114 1024-bit MODP, 160-bit subgroup (p/g/q match .rdata constants).
  - Channel key = SHA256( minBE(Shared_static) || minBE(Shared_ephemeral) ), 32 bytes
    => AES-256. Shared_static = pow(clientKey1_pub, serverStaticPriv, p) (the
    unforgeable half); the ephemeral halves use clientKey2/clientKey3.
    (handshake handler 0xaf8640; combine fn 0x123b030; key length 0x20.)
  - Channel cipher = AES-256-**CTR**, IV = V (the 16-byte value the server sends as
    the 3rd block of its 0x08 reply); the 128-bit counter is seeded with int(V) big-
    endian and incremented by 1 per block. (CONFIRMED by the mode policy:
    SeekToIteration 0x2268130 does a big-endian per-byte counter add; OperateKeystream
    0x22681b0 batches counter-block encryptions and carries; CipherResynchronize
    0x22682f0 copies IV into the counter register.)

Direction convention (server side, matches the 2014 reference):
  KeyDec decrypts client->server (client encrypts with it);
  KeyEnc encrypts server->client (client decrypts with it).

CAVEAT: unvalidated end-to-end against a live retail channel until a plaintext
capture or a real handshake confirms it; the math and mode are grounded in the
disassembly above. The static half is unforgeable, so a working local server also
needs the client to trust OUR server-static pubkey (see tools/eso_replace_pubkey.py).
"""
import hashlib
import os
import secrets
import struct

# --- RFC-5114 1024-bit MODP group (matches the client's .rdata hex constants) ---
P = 0xB10B8F96A080E01DDE92DE5EAE5D54EC52C99FBCFB06A3C69A6A9DCA52D23B616073E28675A23D189838EF1E2EE652C013ECB4AEA906112324975C3CD49B83BFACCBDD7D90C4BD7098488E9C219A73724EFFD6FAE5644738FAA31A4FF55BCCC0A151AF5F0DC8B4BD45BF37DF365C1A65E68CFDA76D4DA708DF1FB2BC2E4A4371
G = 0xA4D1CBD5C3FD34126765A442EFB99905F8104DD258AC507FD6406CFF14266D31266FEA1E5C41564B777E690F5504F213160217B4B01B886A5E91547F9E2749F4D7FBD7D3B9A92EE1909D0D2263F80A76A6A24C087A091F531DBF0A0169B6A28AD662A4D18E73AFA32D779D5918D08BC8858F4DCEF97C2A24855E6EEB22B3B2E5
Q = 0xF518AA8781A8DF278ABA4E7D64B7CB9D49462353


def min_be(n):
    """Minimal big-endian byte encoding of a non-negative int (the client's 'Dump')."""
    if n == 0:
        return b"\x00"
    length = (n.bit_length() + 7) // 8
    return n.to_bytes(length, "big")


def dh_shared(other_pub, my_priv):
    """DH agreement in the RFC-5114 group."""
    return pow(other_pub, my_priv, P)


def derive_key(shared_static, shared_ephemeral):
    """Channel key = SHA256( minBE(static) || minBE(ephemeral) )  -> 32 bytes (AES-256)."""
    return hashlib.sha256(min_be(shared_static) + min_be(shared_ephemeral)).digest()


def gen_keypair(priv_bits=160):
    """Ephemeral/static keypair in the group. priv in [2, q-1]; pub = g^priv mod p.
    The client's DH privs are 160-bit (subgroup order q); use the same width."""
    priv = 2 + secrets.randbelow(Q - 3)
    if priv_bits != 160:
        priv = 2 + secrets.randbelow((1 << priv_bits) - 3)
    return priv, pow(G, priv, P)


def gen_server_static_keypair():
    """A FRESH server-static keypair (NOT the dead 2014 key). Returns (priv, pub)."""
    while True:
        priv, pub = gen_keypair(priv_bits=160)
        if (pub.bit_length() + 7) // 8 == 128:   # full 1024-bit pub, no leading-zero ambiguity
            return priv, pub


def fake_pubkey_bytes(pub):
    """The 128-byte fixed big-endian encoding of our server-static pub, for the client
    patch (StaticOtherPublicKey). Also returns the minimal-BE form the KDF would hash."""
    return pub.to_bytes(128, "big"), min_be(pub)


# ===================== clean-room AES-256 (encrypt block) =====================
_SBOX = bytes.fromhex(
    "637c777bf26b6fc53001672bfed7ab76ca82c97dfa5947f0add4a2af9ca472c0"
    "b7fd9326363ff7cc34a5e5f171d8311504c723c31896059a071280e2eb27b275"
    "09832c1a1b6e5aa0523bd6b329e32f8453d100ed20fcb15b6acbbe394a4c58cf"
    "d0efaafb434d338545f9027f503c9fa851a3408f929d38f5bcb6da2110fff3d2"
    "cd0c13ec5f974417c4a77e3d645d197360814fdc222a908846eeb814de5e0bdb"
    "e0323a0a4906245cc2d3ac629195e479e7c8376d8dd54ea96c56f4ea657aae08"
    "ba78252e1ca6b4c6e8dd741f4bbd8b8a703eb5664803f60e613557b986c11d9e"
    "e1f8981169d98e949b1e87e9ce5528df8ca1890dbfe6426841992d0fb054bb16")
_RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36,
         0x6c, 0xd8, 0xab, 0x4d]


def _xtime(a):
    a <<= 1
    if a & 0x100:
        a ^= 0x11b
    return a & 0xFF


def _mul(a, b):
    r = 0
    for _ in range(8):
        if b & 1:
            r ^= a
        b >>= 1
        a = _xtime(a)
    return r


def _key_expansion(key):
    assert len(key) == 32          # AES-256
    nk, nr = 8, 14
    w = [list(key[4 * i:4 * i + 4]) for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[b] for b in t]
            t[0] ^= _RCON[i // nk - 1]
        elif i % nk == 4:
            t = [_SBOX[b] for b in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return w


def aes256_encrypt_block(key, block):
    assert len(block) == 16
    w = _key_expansion(key)
    s = [list(block[c * 4:c * 4 + 4]) for c in range(4)]   # column-major

    def add_round_key(rnd):
        for c in range(4):
            for r in range(4):
                s[c][r] ^= w[rnd * 4 + c][r]
    add_round_key(0)
    for rnd in range(1, 14):
        s2 = [[_SBOX[s[c][r]] for r in range(4)] for c in range(4)]        # SubBytes
        s3 = [[s2[(c + r) % 4][r] for r in range(4)] for c in range(4)]    # ShiftRows
        for c in range(4):                                                 # MixColumns
            a = s3[c]
            s[c] = [_mul(a[0], 2) ^ _mul(a[1], 3) ^ a[2] ^ a[3],
                    a[0] ^ _mul(a[1], 2) ^ _mul(a[2], 3) ^ a[3],
                    a[0] ^ a[1] ^ _mul(a[2], 2) ^ _mul(a[3], 3),
                    _mul(a[0], 3) ^ a[1] ^ a[2] ^ _mul(a[3], 2)]
        add_round_key(rnd)
    s2 = [[_SBOX[s[c][r]] for r in range(4)] for c in range(4)]
    s3 = [[s2[(c + r) % 4][r] for r in range(4)] for c in range(4)]
    for c in range(4):                       # final-round AddRoundKey (onto shifted state)
        for r in range(4):
            s3[c][r] ^= w[14 * 4 + c][r]
    return bytes(s3[c][r] for c in range(4) for r in range(4))


class AES256CTR:
    """AES-256 in CTR mode with the 128-bit counter seeded by int(IV) big-endian,
    incremented by 1 per block (matches the current build's CTR policy).

    STATEFUL: the keystream position advances across process() calls, so a single
    cipher object decrypts/encrypts a continuous per-direction channel stream spread
    over many frames (as the client's CryptoPP CTR object does). Use seek()/reset()
    to reposition if needed."""

    def __init__(self, key, iv):
        assert len(key) == 32 and len(iv) == 16
        self.key = key
        self.ctr0 = int.from_bytes(iv, "big")
        self._pos = 0                       # keystream byte offset

    def reset(self):
        self._pos = 0

    def seek(self, pos):
        self._pos = pos

    def process(self, data):                # CTR: encrypt == decrypt
        n = len(data)
        if n == 0:
            return b""
        start = self._pos
        first_block = start // 16
        last_block = (start + n - 1) // 16
        ks = bytearray()
        ctr = self.ctr0 + first_block
        for _ in range(first_block, last_block + 1):
            ks += aes256_encrypt_block(self.key, (ctr & ((1 << 128) - 1)).to_bytes(16, "big"))
            ctr += 1
        off = start % 16
        seg = ks[off:off + n]
        self._pos += n
        return bytes(a ^ b for a, b in zip(data, seg))

    encrypt = process
    decrypt = process


class LobbyChannel:
    """Server-side channel keys/ciphers for one connection.

    client_key{1,2,3}_pub : the client's DH publics (Key1=static-paired, Key2->Dec, Key3->Enc).
    server_static_priv    : our fresh server-static private key.
    V                     : the 16-byte IV the server chose and sent as 0x08 block 3.
    (eph_priv_dec/enc default to fresh ephemerals; their pubs go back in the 0x08 reply.)
    """

    def __init__(self, client_key1_pub, client_key2_pub, client_key3_pub,
                 server_static_priv, V, eph_priv_dec=None, eph_priv_enc=None):
        self.eph_priv_dec, self.eph_pub_dec = (eph_priv_dec, pow(G, eph_priv_dec, P)) \
            if eph_priv_dec else gen_keypair()
        self.eph_priv_enc, self.eph_pub_enc = (eph_priv_enc, pow(G, eph_priv_enc, P)) \
            if eph_priv_enc else gen_keypair()
        shared_static = dh_shared(client_key1_pub, server_static_priv)
        shared_dec = dh_shared(client_key2_pub, self.eph_priv_dec)
        shared_enc = dh_shared(client_key3_pub, self.eph_priv_enc)
        self.key_dec = derive_key(shared_static, shared_dec)   # client->server
        self.key_enc = derive_key(shared_static, shared_enc)   # server->client
        self.V = V
        self.cipher_dec = AES256CTR(self.key_dec, V)
        self.cipher_enc = AES256CTR(self.key_enc, V)


# ================================= self-tests =================================
def _selftest():
    # 1) AES-256 single block (NIST FIPS-197 C.3 AES-256 test vector)
    k = bytes.fromhex("000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f")
    pt = bytes.fromhex("00112233445566778899aabbccddeeff")
    ct = bytes.fromhex("8ea2b7ca516745bfeafc49904b496089")
    assert aes256_encrypt_block(k, pt) == ct, "AES-256 block vector FAILED"

    # 2) AES-256-CTR against NIST SP800-38A F.5.5
    ck = bytes.fromhex("603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4")
    civ = bytes.fromhex("f0f1f2f3f4f5f6f7f8f9fafbfcfdfeff")
    cpt = bytes.fromhex("6bc1bee22e409f96e93d7e117393172a"
                        "ae2d8a571e03ac9c9eb76fac45af8e51"
                        "30c81c46a35ce411e5fbc1191a0a52ef"
                        "f69f2445df4f9b17ad2b417be66c3710")
    cct = bytes.fromhex("601ec313775789a5b7a7f504bbf3d228"
                        "f443e3ca4d62b59aca84e990cacaf5c5"
                        "2b0930daa23de94ce87017ba2d84988d"
                        "dfc9c58db67aada613c2dd08457941a6")
    c = AES256CTR(ck, civ)
    assert c.encrypt(cpt) == cct, "AES-256-CTR NIST vector FAILED"
    assert AES256CTR(ck, civ).decrypt(cct) == cpt, "CTR decrypt FAILED"
    # stateful: streaming in uneven chunks must equal the one-shot result (counter carries)
    cs = AES256CTR(ck, civ)
    streamed = cs.encrypt(cpt[:7]) + cs.encrypt(cpt[7:33]) + cs.encrypt(cpt[33:])
    assert streamed == cct, "AES-256-CTR streaming/stateful FAILED"

    # 3) DH agreement symmetry + key derivation determinism
    sp, spub = gen_server_static_keypair()
    cp, cpub = gen_keypair()
    assert dh_shared(cpub, sp) == dh_shared(spub, cp), "DH agreement asymmetric"
    s_static = dh_shared(cpub, sp)
    s_eph = gen_keypair()[1]
    assert derive_key(s_static, s_eph) == hashlib.sha256(min_be(s_static) + min_be(s_eph)).digest()

    # 4) FakePubKey encodings
    fixed, mini = fake_pubkey_bytes(spub)
    assert len(fixed) == 128 and int.from_bytes(fixed, "big") == spub
    assert mini == min_be(spub)

    # 5) full channel: server and a stand-in client derive matching keys & round-trip
    ss_priv, ss_pub = gen_server_static_keypair()
    ck1 = gen_keypair(); ck2 = gen_keypair(); ck3 = gen_keypair()       # client (priv,pub)
    V = secrets.token_bytes(16)
    ed = gen_keypair(); ee = gen_keypair()
    ch = LobbyChannel(ck1[1], ck2[1], ck3[1], ss_priv, V,
                      eph_priv_dec=ed[0], eph_priv_enc=ee[0])
    # client mirror: static share = pow(ss_pub, ck1_priv); eph shares vs server eph pubs
    c_static = dh_shared(ss_pub, ck1[0])
    c_dec = derive_key(c_static, dh_shared(ch.eph_pub_dec, ck2[0]))     # client decrypts S->C? no:
    c_enc = derive_key(c_static, dh_shared(ch.eph_pub_enc, ck3[0]))
    assert c_dec == ch.key_dec and c_enc == ch.key_enc, "client/server key mismatch"
    msg = b"PLAYER_ACTIVATED test payload \x00\x01\x41\x12"
    assert AES256CTR(ch.key_enc, V).decrypt(ch.cipher_enc.encrypt(msg)) == msg
    print("eso_crypto.py: all self-tests passed "
          "(AES-256 FIPS-197, AES-256-CTR SP800-38A, DH, key-derivation, full channel)")


if __name__ == "__main__":
    _selftest()
