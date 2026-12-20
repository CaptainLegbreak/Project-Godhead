#!/usr/bin/env python3
"""ESO local game-server — lobby handshake responder (v4, exact-key mode).

Crypto resolved (see docs/channel-crypto.md): the channel uses AES-256-CTR
(IV=V) with per-direction keys

  KeyDec = SHA-256( minBE(Shared_static) || minBE(Shared_ephemeral_dec) )   # client->server
  KeyEnc = SHA-256( minBE(Shared_static) || minBE(Shared_ephemeral_enc) )   # server->client

  Shared_static = pow(clientKey1_pub, OUR_server_static_priv, p)   # the unforgeable half
  Shared_eph_*  = pow(clientKey{2,3}_pub, OUR_server_ephemeral_priv, p)

Implemented in server/eso_crypto.py (clean-room; NIST-validated). This server derives the
two keys exactly (no brute force), emits the 0x08 ephemeral-pub blocks + V, then decrypts
client->server with KeyDec and parses the NS envelope [Data_Size|00 01|streamID|size|0x41xx].

The static path needs the client to trust OUR server-static pub — install our
public key with tools/eso_replace_pubkey.py (same keypair as server/server_static_key.json).

TWO ASSUMPTIONS still need a real retail 0x30 capture to confirm (see CKEY_WIRE_INDEX and
the 0x08 block order below): which client-pub wire position is which CKEY, and the 0x08
ephemeral-block pairing. Both default to the 2014 reference's order and are one-line knobs.

Pure stdlib + eso_crypto's pure-Python AES-256 (no deps). Offline/local; contacts nothing.
"""
import datetime, hashlib, os, secrets, socket, struct, sys, threading, traceback, zlib

LISTEN_PORT = 24507
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'captures')
PAIR_OFFSET = int(os.environ.get('ESO_PAIR_OFFSET', '0'))   # which client pub index pairs with server key 0

# ── RFC 5114 §2.1 : 1024-bit MODP group, 160-bit subgroup ──────────────────
P = int("B10B8F96A080E01DDE92DE5EAE5D54EC52C99FBCFB06A3C69A6A9DCA52D23B61"
        "6073E28675A23D189838EF1E2EE652C013ECB4AEA906112324975C3CD49B83BF"
        "ACCBDD7D90C4BD7098488E9C219A73724EFFD6FAE5644738FAA31A4FF55BCCC0"
        "A151AF5F0DC8B4BD45BF37DF365C1A65E68CFDA76D4DA708DF1FB2BC2E4A4371", 16)
Q = int("F518AA8781A8DF278ABA4E7D64B7CB9D49462353", 16)
G = int("A4D1CBD5C3FD34126765A442EFB99905F8104DD258AC507FD6406CFF14266D31"
        "266FEA1E5C41564B777E690F5504F213160217B4B01B886A5E91547F9E2749F4"
        "D7FBD7D3B9A92EE1909D0D2263F80A76A6A24C087A091F531DBF0A0169B6A28A"
        "D662A4D18E73AFA32D779D5918D08BC8858F4DCEF97C2A24855E6EEB22B3B2E5", 16)

# ── exact channel-key derivation (crypto resolved; see docs/channel-crypto.md) ──
import json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eso_crypto   # clean-room DH + SHA256(minBE(static)||minBE(ephemeral)) + AES-256-CTR

STATIC_KEY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'server_static_key.json')

# !!! UNCONFIRMED against a RETAIL 0x30 capture — these are the two assumptions to verify.
# The client sends 5 DH pubs (CKEY1..CKEY5). parse_0x30 returns them in wire-appearance
# order. The 2014 beta client's order of appearance was [CKEY3, CKEY5, CKEY2, CKEY1, CKEY4],
# giving this CKEY-index -> wire-index map. CKEY1 is static-paired; CKEY2 -> KeyDec
# (client->server); CKEY3 -> KeyEnc (server->client). If the retail 0x30 differs, change this
# ONE dict (override with env ESO_CKEY_MAP="1:3,2:2,3:0").
CKEY_WIRE_INDEX = {1: 3, 2: 2, 3: 0, 4: 4, 5: 1}
_envmap = os.environ.get('ESO_CKEY_MAP', '')
if _envmap:
    CKEY_WIRE_INDEX.update({int(k): int(v) for k, v in (p.split(':') for p in _envmap.split(','))})
# The server's 0x08 reply carries 5 blocks; block 3 is V (16B IV). The other four are server
# ephemeral pubs; the 2014 order was [ephDec, eph3, V, eph4, ephEnc], where ephDec pairs the
# client's CKEY2 (-> KeyDec) and ephEnc pairs CKEY3 (-> KeyEnc). ALSO UNCONFIRMED vs retail.

def load_or_create_static_keypair():
    """Persist ONE server-static keypair so the client patch and the server agree.
    File is gitignored (key material)."""
    if os.path.exists(STATIC_KEY_FILE):
        d = json.load(open(STATIC_KEY_FILE))
        return int(d['priv'], 16), int(d['pub'], 16)
    priv, pub = eso_crypto.gen_server_static_keypair()
    with open(STATIC_KEY_FILE, 'w') as f:
        json.dump({'priv': '%x' % priv, 'pub': '%x' % pub,
                   'fakepubkey_128': pub.to_bytes(128, 'big').hex()}, f, indent=2)
    log(f'  [static] generated server-static keypair -> {STATIC_KEY_FILE} (gitignored)')
    return priv, pub

# ── embedded pure-Python AES-256 (encrypt block; enough for CTR keystream) ──
_SBOX = bytes.fromhex(
 "637c777bf26b6fc53001672bfed7ab76ca82c97dfa5947f0add4a2af9ca472c0"
 "b7fd9326363ff7cc34a5e5f171d8311504c723c31896059a071280e2eb27b275"
 "09832c1a1b6e5aa0523bd6b329e32f8453d100ed20fcb15b6acbbe394a4c58cf"
 "d0efaafb434d338545f9027f503c9fa851a3408f929d38f5bcb6da2110fff3d2"
 "cd0c13ec5f974417c4a77e3d645d197360814fdc222a908846eeb814de5e0bdb"
 "e0323a0a4906245cc2d3ac629195e479e7c8376d8dd54ea96c56f4ea657aae08"
 "ba78252e1ca6b4c6e8dd741f4bbd8b8a703eb5664803f60e613557b986c11d9e"
 "e1f8981169d98e949b1e87e9ce5528df8ca1890dbfe6426841992d0fb054bb16")
def _xtime(a): return ((a << 1) ^ 0x1b) & 0xff if (a & 0x80) else (a << 1)
def _key_expansion_256(key):
    rcon = [0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1b,0x36,0x6c,0xd8,0xab,0x4d]
    w = [list(key[i*4:i*4+4]) for i in range(8)]
    i = 8
    while i < 60:
        t = list(w[i-1])
        if i % 8 == 0:
            t = t[1:]+t[:1]
            t = [_SBOX[b] for b in t]
            t[0] ^= rcon[i//8-1]
        elif i % 8 == 4:
            t = [_SBOX[b] for b in t]
        w.append([w[i-8][j]^t[j] for j in range(4)])
        i += 1
    return w
def _aes256_encrypt_block(key, block):
    w = _key_expansion_256(key)
    s = [list(block[c*4:c*4+4]) for c in range(4)]   # column-major state
    def add(rk):
        for c in range(4):
            for r in range(4): s[c][r] ^= rk[c][r]
    add(w[0:4])
    for rnd in range(1, 14):
        s2 = [[_SBOX[s[c][r]] for r in range(4)] for c in range(4)]        # SubBytes
        sr = [[s2[(c+r)%4][r] for r in range(4)] for c in range(4)]        # ShiftRows
        m = []                                                            # MixColumns
        for c in range(4):
            a = sr[c]
            m.append([_xtime(a[0])^(_xtime(a[1])^a[1])^a[2]^a[3],
                      a[0]^_xtime(a[1])^(_xtime(a[2])^a[2])^a[3],
                      a[0]^a[1]^_xtime(a[2])^(_xtime(a[3])^a[3]),
                      (_xtime(a[0])^a[0])^a[1]^a[2]^_xtime(a[3])])
        s = m
        add(w[rnd*4:rnd*4+4])
    s2 = [[_SBOX[s[c][r]] for r in range(4)] for c in range(4)]
    sr = [[s2[(c+r)%4][r] for r in range(4)] for c in range(4)]
    s = sr
    add(w[56:60])
    return bytes(s[c][r] for c in range(4) for r in range(4))
def _selftest_aes():
    k = bytes.fromhex("603deb1015ca71be2b73aef0857d77811f352c073b6108d72d9810a30914dff4")
    pt = bytes.fromhex("6bc1bee22e409f96e93d7e117393172a")
    ct = bytes.fromhex("f3eed1bdb5d2a03c064b5a7e3db181f8")
    assert _aes256_encrypt_block(k, pt) == ct, "AES-256 self-test FAILED"
def log(m):
    line = f'[{datetime.datetime.now():%H:%M:%S}] {m}'
    print(line); sys.stdout.flush()
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        with open(os.path.join(LOG_DIR, 'v2_server.log'), 'a') as _lf:
            _lf.write(line + '\n')
    except Exception:
        pass
def b2i(b): return int.from_bytes(b, 'big')
def i2b(x, n=128): return x.to_bytes(n, 'big')
def gen_keypair():
    priv = secrets.randbelow(Q - 1) + 1
    return priv, pow(G, priv, P)

# ── framing ──
def recv_exact(conn, n):
    buf = b''
    while len(buf) < n:
        c = conn.recv(n - len(buf))
        if not c: return None
        buf += c
    return buf
def recv_client_frame(conn):
    """client frame: [4B outer][00 01][00 01][4B inner][2b][op][payload]"""
    hdr = recv_exact(conn, 4)
    if not hdr: return None
    outer = struct.unpack('>I', hdr)[0]
    body = recv_exact(conn, outer)
    if not body: return None
    return hdr + body
def recv_server_style_frame(conn):
    """generic [4B len][payload] (client post-handshake frames)"""
    hdr = recv_exact(conn, 4)
    if not hdr: return None
    ln = struct.unpack('>I', hdr)[0]
    return hdr + (recv_exact(conn, ln) or b'')
def zblocks(payload):
    out, i = [], 0
    while True:
        j = payload.find(b'\x78\x9c', i)
        if j < 0: break
        try: out.append(zlib.decompressobj().decompress(payload[j:]))
        except Exception: pass
        i = j + 2
    return out
def make_block(data):
    comp = zlib.compress(data, 9)
    return struct.pack('>II', len(data), len(comp)) + comp
def server_frame(opcode, payload):
    inner = bytes([0x2b, opcode]) + payload
    return struct.pack('>I', len(inner)) + inner

def parse_0x30(frame):
    """returns (uuid, version, [5 client DH pubkeys as ints])"""
    inner = frame[12:]                      # skip 4B outer + 00 01 00 01 + 4B inner len
    assert inner[0] == 0x2b and inner[1] == 0x30, "not a 0x30 frame"
    od = inner[2:]
    ulen = struct.unpack('>H', od[0:2])[0]
    uuid = od[2:2+ulen].decode('ascii', 'replace'); p = 2+ulen
    p += 2                                   # 00 00
    vlen = struct.unpack('>H', od[p:p+2])[0]; p += 2
    ver = od[p:p+vlen].decode('ascii', 'replace'); p += vlen
    pubs = [b2i(b) for b in zblocks(od) if len(b) == 128]
    return uuid, ver, pubs

def channel_loop(conn, ch, V, dbg, ts):
    """After 0x08: read client channel frames and decrypt client->server with KeyDec
    (AES-256-CTR, continuous counter seeded by int(V)). The first encrypted frame should
    decrypt to the NS envelope [4B Data_Size][00 01][2B streamID][4B size][2B opcode 0x41xx].
    Decrypted plaintext is written in tools/ingest_plaintext.py format (IN = client->server).
    If the client waits for the server to speak first, set ESO_DRIVE_HEX to a
    comma-separated plaintext probe; it is sent back encrypted with KeyEnc."""
    n = 0
    raw = open(os.path.join(LOG_DIR, f'v2_{ts}_chan.bin'), 'wb')
    plain = open(os.path.join(LOG_DIR, f'v2_{ts}_ctx_plain.txt'), 'w')
    drive_pts = [bytes.fromhex(h) for h in os.environ.get('ESO_DRIVE_HEX', '').split(',') if h]
    sent_drive = False

    def do_drive(reason):
        for pt in drive_pts:
            conn.sendall(struct.pack('>I', len(pt)) + ch.cipher_enc.encrypt(pt))
            plain.write(f'OUT len={len(pt)} : {pt.hex()}\n')
        if drive_pts:
            plain.flush(); log(f'  chan: drove {len(drive_pts)} frame(s) with KeyEnc [{reason}]')

    conn.settimeout(8)
    try:
        while True:
            try:
                fr = recv_server_style_frame(conn)
            except socket.timeout:
                if not sent_drive and drive_pts:
                    sent_drive = True; do_drive('timeout'); conn.settimeout(120); continue
                log(f'  chan: idle after {n} frames'); break
            if not fr: log(f'  chan: client closed after {n} frames'); break
            n += 1; payload = fr[4:]; raw.write(fr)
            if payload[:4] == b'\x00\x01\x00\x01':           # plain (unencrypted) client frame
                op = payload[9] if len(payload) > 9 and payload[8] == 0x2b else -1
                log(f'  chan[{n}] client PLAIN {len(fr)}B op={op:#x}')
            else:                                            # encrypted channel bytes -> KeyDec/CTR
                pt = ch.cipher_dec.decrypt(payload)
                plain.write(f'IN  len={len(pt)} : {pt.hex()}\n'); plain.flush()
                marker = pt[4:6].hex() if len(pt) >= 6 else ''
                opcode = int.from_bytes(pt[12:14], 'big') if len(pt) >= 14 else 0
                log(f'  chan[{n}] client ENC {len(fr)}B -> pt[:16]={pt[:16].hex()}')
                if marker == '0001':
                    log(f'  *** NS ENVELOPE OK: NS_ver=0001 streamID={pt[6:8].hex()} '
                        f'size={int.from_bytes(pt[8:12],"big")} opcode={opcode:#06x} '
                        f'— CHANNEL DECRYPTED (KeyDec/CTR/IV=V validated)')
                else:
                    log('  chan: no 00 01 marker at +4 — pairing/IV/mode or framing off; '
                        'run tools/ingest_plaintext.py on the ctx_plain log to resync')
            if not sent_drive and drive_pts:
                sent_drive = True; do_drive('after client frame'); conn.settimeout(120)
    except Exception as e:
        log(f'  chan error: {e}')
    finally:
        raw.close(); plain.close()

def handle(conn, addr):
    log(f'connection {addr}')
    os.makedirs(LOG_DIR, exist_ok=True)
    try:
        conn.settimeout(60)
        f = recv_client_frame(conn)
        if not f: log('  no frame'); return
        ts = datetime.datetime.now().strftime('%H%M%S_%f')
        open(os.path.join(LOG_DIR, f'v2_{ts}_c30.bin'), 'wb').write(f)
        uuid, ver, client_pubs = parse_0x30(f)
        log(f'  0x30: uuid={uuid} ver={ver} client_pubs={len(client_pubs)}')
        if len(client_pubs) < 5:
            log(f'  parsed {len(client_pubs)} client pubs; need 5 (CKEY1..5) — framing/order problem'); return

        # ── exact channel-key derivation (crypto resolved) ──
        # Full static+ephemeral path (matches the 2014 reference). KeyDec/KeyEnc =
        # SHA256( minBE(Shared_static) || minBE(Shared_ephemeral) ); AES-256-CTR, IV=V.
        # Requires the client to trust OUR server-static pub (tools/eso_replace_pubkey.py,
        # same keypair as below).
        static_priv, static_pub = load_or_create_static_keypair()
        V = secrets.token_bytes(16)                         # 16B IV, sent as 0x08 block 3
        ck1 = client_pubs[CKEY_WIRE_INDEX[1]]               # static-paired
        ck2 = client_pubs[CKEY_WIRE_INDEX[2]]               # -> KeyDec (client->server)
        ck3 = client_pubs[CKEY_WIRE_INDEX[3]]               # -> KeyEnc (server->client)
        ep_3 = eso_crypto.gen_keypair()                     # extra eph (0x08 block 2)
        ep_4 = eso_crypto.gen_keypair()                     # extra eph (0x08 block 4)
        ch = eso_crypto.LobbyChannel(ck1, ck2, ck3, static_priv, V)
        log(f'  derived KeyDec={ch.key_dec.hex()[:16]}… KeyEnc={ch.key_enc.hex()[:16]}… (AES-256-CTR IV=V)')
        log(f'  CKEY map (wire idx) 1:{CKEY_WIRE_INDEX[1]} 2:{CKEY_WIRE_INDEX[2]} 3:{CKEY_WIRE_INDEX[3]}  V={V.hex()}')
        log(f'  server-static pub (patch into client via eso_replace_pubkey): {static_pub.to_bytes(128,"big").hex()[:24]}…')

        dbg = os.path.join(LOG_DIR, f'v2_{ts}_debug.txt')
        with open(dbg, 'w') as df:
            df.write(f'V={V.hex()}\nKeyDec={ch.key_dec.hex()}\nKeyEnc={ch.key_enc.hex()}\n')
            df.write(f'static_pub={static_pub.to_bytes(128,"big").hex()}\n')
            for nm, cp in (('CKEY1', ck1), ('CKEY2', ck2), ('CKEY3', ck3)):
                df.write(f'{nm}={i2b(cp).hex()}\n')
            for i, cp in enumerate(client_pubs):
                df.write(f'wire_pub{i}={i2b(cp).hex()}\n')

        # 0x13 session-init: exact bytes from the real capture (deterministic)
        conn.sendall(server_frame(0x13, bytes.fromhex(
            '0000000000000001000001a260e05bef000000010000000000')))
        # 0x08 blocks (2014 order, UNCONFIRMED vs retail): [ephDec, eph3, V, eph4, ephEnc]
        blocks = [i2b(ch.eph_pub_dec), i2b(ep_3[1]), V, i2b(ep_4[1]), i2b(ch.eph_pub_enc)]
        conn.sendall(server_frame(0x08, b'\x01\x00' + b''.join(make_block(b) for b in blocks)))
        log('  sent 0x13 + 0x08 (exact-key mode)')

        # Phase 2: read the encrypted channel, decrypt client->server with KeyDec (CTR)
        channel_loop(conn, ch, V, dbg, ts)
    except socket.timeout:
        log('  timeout (client sent nothing more)')
    except Exception as e:
        log(f'  error: {e}'); traceback.print_exc()
    finally:
        conn.close(); log('  closed')

def main():
    _selftest_aes()
    eso_crypto._selftest()
    print('ESO local game server — v4 exact-key (AES-256-CTR, IV=V; KeyDec/KeyEnc resolved)')
    print(f'listening on {LISTEN_PORT}; crypto self-tests OK; CKEY wire map {CKEY_WIRE_INDEX}\n')
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('0.0.0.0', LISTEN_PORT)); s.listen(5)
    try:
        while True:
            c, a = s.accept()
            threading.Thread(target=handle, args=(c, a), daemon=True).start()
    except KeyboardInterrupt: pass
    s.close()

if __name__ == '__main__':
    try: main()
    except Exception as e:
        print(f'FATAL: {e}'); traceback.print_exc(); input('Enter...')
