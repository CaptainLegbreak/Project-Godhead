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
import datetime, json, os, secrets, socket, struct, sys, threading, traceback, zlib

LISTEN_PORT = int(os.environ.get('ESO_GAME_PORT', '24507'))
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'captures')

# ── exact channel-key derivation (crypto resolved; see docs/channel-crypto.md) ──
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
# Zero-based block positions; override with env ESO_EPH_BLOCKS="dec:0,enc:4".
EPH_BLOCK = {'dec': 0, 'enc': 4}
KDF_VARIANT = ('minbe', 'static-first')     # the documented derivation (see eso_pairing.py)

# If neither knob decrypts, the server now finds the pairing itself (eso_pairing.search) on
# the first encrypted frame and saves it here, so the next run starts from the right one.
# Delete the file to go back to the defaults; the env vars above override it.
PAIRING_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pairing_detected.json')
AUTODETECT = os.environ.get('ESO_AUTODETECT', '1') != '0'
import eso_pairing   # noqa: E402  (brute-force pairing search; also an offline CLI)
import eso_lobby     # noqa: E402  (NS message reassembly, opcode handlers, replies)
ECHO = os.environ.get('ESO_ECHO', '0') == '1'   # diagnostic for tools/fake_client.py only


def _load_pairing_config():
    if os.path.exists(PAIRING_FILE) and not _envmap:
        try:
            with open(PAIRING_FILE) as f:
                d = json.load(f)
            CKEY_WIRE_INDEX.update({1: d['static_wire'], 2: d['dec_wire'], 3: d['ckey3_wire']})
            EPH_BLOCK.update({'dec': d['eph_dec_block'], 'enc': d['eph_enc_block']})
            KDF_VARIANT_OVERRIDE[:] = [tuple(d.get('kdf', KDF_VARIANT))]
            print(f'[pairing] loaded detected pairing from {PAIRING_FILE}')
        except Exception as e:
            print(f'[pairing] ignoring unreadable {PAIRING_FILE}: {e}')
    _eb = os.environ.get('ESO_EPH_BLOCKS', '')
    if _eb:
        EPH_BLOCK.update({k: int(v) for k, v in (p.split(':') for p in _eb.split(','))})
    assert set(EPH_BLOCK.values()) <= set(eso_pairing.EPH_BLOCKS) and EPH_BLOCK['dec'] != EPH_BLOCK['enc'], \
        f'bad ESO_EPH_BLOCKS {EPH_BLOCK} (blocks 0,1,3,4; block 2 is V)'


KDF_VARIANT_OVERRIDE = []
_load_pairing_config()


def kdf_variant():
    return KDF_VARIANT_OVERRIDE[0] if KDF_VARIANT_OVERRIDE else KDF_VARIANT


class Channel:
    """Per-connection channel keys + stateful AES-256-CTR ciphers. With the default
    pairing and KDF this is exactly eso_crypto.LobbyChannel."""

    def __init__(self, client_pubs, static_priv, eph_privs, V, static_wire, dec_wire,
                 ckey3_wire, eph_dec_block, eph_enc_block, variant):
        self.V = V
        self.static_wire, self.dec_wire, self.ckey3_wire = static_wire, dec_wire, ckey3_wire
        self.eph_dec_block, self.eph_enc_block, self.kdf = eph_dec_block, eph_enc_block, tuple(variant)
        shared_static = eso_crypto.dh_shared(client_pubs[static_wire], static_priv)
        self.key_dec = eso_pairing.kdf(
            shared_static, eso_crypto.dh_shared(client_pubs[dec_wire], eph_privs[eph_dec_block]), variant)
        self.key_enc = eso_pairing.kdf(
            shared_static, eso_crypto.dh_shared(client_pubs[ckey3_wire], eph_privs[eph_enc_block]), variant)
        self.cipher_dec = eso_crypto.AES256CTR(self.key_dec, V)
        self.cipher_enc = eso_crypto.AES256CTR(self.key_enc, V)

    def config(self):
        return {'static_wire': self.static_wire, 'dec_wire': self.dec_wire,
                'ckey3_wire': self.ckey3_wire, 'eph_dec_block': self.eph_dec_block,
                'eph_enc_block': self.eph_enc_block, 'kdf': list(self.kdf)}


class HandshakeDump:
    """Everything needed to redo the pairing search offline (eso_pairing.py <file>):
    the client's 0x30 publics, every server private key, V, and the first encrypted
    client frames. Written to captures/ (gitignored). Contains the local test static
    private key -- the same one already in server_static_key.json."""
    MAX_FRAMES, MAX_FRAME_BYTES = 4, 8192

    def __init__(self, path, uuid, ver, client_pubs, static_priv, static_pub, eph, V, ch):
        self.path = path
        self.d = {'format': eso_pairing.DUMP_FORMAT, 'uuid': uuid, 'client_version': ver,
                  'V': V.hex(), 'static_priv': '%x' % static_priv,
                  'static_pub': static_pub.to_bytes(128, 'big').hex(),
                  'client_pubs': [i2b(p).hex() for p in client_pubs],
                  'server_eph': {str(b): {'priv': '%x' % k[0], 'pub': i2b(k[1]).hex()}
                                 for b, k in eph.items()},
                  'configured': ch.config(), 'enc_frames': [], 'detection': None}
        self.save()

    def add_frame(self, payload):
        if len(self.d['enc_frames']) < self.MAX_FRAMES:
            self.d['enc_frames'].append(payload[:self.MAX_FRAME_BYTES].hex())
            self.save()

    def set_detection(self, result):
        self.d['detection'] = result
        self.save()

    def save(self):
        try:
            write_json_atomic(self.path, self.d)
        except Exception as e:
            log(f'  [dump] could not write {self.path}: {e}')

def load_or_create_static_keypair():
    """Persist ONE server-static keypair so the client patch and the server agree.
    File is gitignored (key material)."""
    if os.path.exists(STATIC_KEY_FILE):
        with open(STATIC_KEY_FILE) as f:
            d = json.load(f)
        return int(d['priv'], 16), int(d['pub'], 16)
    priv, pub = eso_crypto.gen_server_static_keypair()
    with open(STATIC_KEY_FILE, 'w') as f:
        json.dump({'priv': '%x' % priv, 'pub': '%x' % pub,
                   'fakepubkey_128': pub.to_bytes(128, 'big').hex()}, f, indent=2)
    log(f'  [static] generated server-static keypair -> {STATIC_KEY_FILE} (gitignored)')
    return priv, pub

def write_json_atomic(path, obj):
    """Write JSON via a temp file + rename, so readers never see a half-written file."""
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, path)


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

def detect_pairing(ch, payload, client_pubs, static_priv, eph_privs, dump):
    """The configured pairing did not decrypt the first frame: try all of them.
    Returns a new Channel positioned after `payload`, or None."""
    log('  [pairing] configured pairing gave no NS envelope; searching all pairings…')
    hits = eso_pairing.search(payload, client_pubs, static_priv, eph_privs, ch.V)
    win = eso_pairing.pick(hits)
    for h in hits[:6]:
        log(f'  [pairing]   candidate: {h.describe()}')
    if not hits:
        log('  [pairing] NO pairing decrypts the first frame. Most likely the client is not using '
            'our server-static key (pubkey patch lost the race: raise `watch --seconds`), or '
            'the IV/framing assumption differs. The handshake dump has everything to dig further.')
        dump.set_detection({'result': 'none'})
        return None
    if win is None:
        log(f'  [pairing] AMBIGUOUS: {len(hits)} equally plausible candidates; keeping the configured pairing.')
        dump.set_detection({'result': 'ambiguous', 'candidates': [h.as_dict() for h in hits]})
        return None
    ck3, enc_b = eso_pairing.enc_guess(win, ch.ckey3_wire, ch.eph_enc_block, len(client_pubs))
    new = Channel(client_pubs, static_priv, eph_privs, ch.V, win.static_wire, win.dec_wire,
                  ck3, win.eph_block, enc_b, win.kdf)
    assert new.key_dec == win.key_dec
    new.cipher_dec.decrypt(payload)                 # advance KeyDec past the first frame
    log(f'  [pairing] *** DETECTED: {win.describe()}')
    log(f'  [pairing] KeyEnc is a guess until the client answers a server frame: '
        f'CKEY3=wire{ck3}, ephEnc=0x08 block {enc_b}')
    log(f'  [pairing] saved to {os.path.basename(PAIRING_FILE)}; to pin instead: '
        f'{eso_pairing.env_hint(win, ck3, enc_b)}')
    try:
        write_json_atomic(PAIRING_FILE, dict(new.config(), detected_from=os.path.basename(dump.path)))
    except Exception as e:
        log(f'  [pairing] could not save {PAIRING_FILE}: {e}')
    dump.set_detection({'result': 'detected', 'winner': win.as_dict(), 'channel': new.config()})
    return new


def channel_loop(conn, ch, ts, client_pubs, static_priv, eph_privs, dump):
    """After 0x08: read client channel frames and decrypt client->server with KeyDec
    (AES-256-CTR, continuous counter seeded by int(V)). The first encrypted frame should
    decrypt to the NS envelope [4B Data_Size][00 01][2B streamID][4B size][2B opcode 0x41xx].
    If it doesn't, the server searches every key pairing for one that does (eso_pairing).
    Once the channel decrypts, the plaintext goes to an eso_lobby.Session, which splits it
    into messages, dispatches them to opcode handlers, and queues their replies; replies
    are sent one envelope per frame, encrypted with KeyEnc.
    Decrypted plaintext is written in tools/ingest_plaintext.py format (IN = client->server).
    If the client waits for the server to speak first, set ESO_DRIVE_HEX to a
    comma-separated plaintext probe; it is sent back encrypted with KeyEnc."""
    n = n_enc = 0
    raw = open(os.path.join(LOG_DIR, f'v2_{ts}_chan.bin'), 'wb')
    plain = open(os.path.join(LOG_DIR, f'v2_{ts}_ctx_plain.txt'), 'w')
    drive_pts = [bytes.fromhex(h) for h in os.environ.get('ESO_DRIVE_HEX', '').split(',') if h]
    sent_drive = False
    session = eso_lobby.Session(log=log, name=ts, echo=ECHO)
    validated = False                                # first frame decrypted to an envelope

    def send_plain(pt):
        conn.sendall(struct.pack('>I', len(pt)) + ch.cipher_enc.encrypt(pt))
        plain.write(f'OUT len={len(pt)} : {pt.hex()}\n')

    def do_drive(reason):
        for pt in drive_pts:
            send_plain(pt)
        if drive_pts:
            plain.flush(); log(f'  chan: drove {len(drive_pts)} frame(s) with KeyEnc [{reason}]')

    def flush_replies():
        out = session.take_outbox()
        for env in out:
            send_plain(env)
        if out:
            plain.flush(); log(f'  chan: sent {len(out)} reply envelope(s) with KeyEnc')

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
                n_enc += 1
                dump.add_frame(payload)
                pt = ch.cipher_dec.decrypt(payload)
                if n_enc == 1 and not eso_pairing.envelope_score(pt) and AUTODETECT:
                    found = detect_pairing(ch, payload, client_pubs, static_priv, eph_privs, dump)
                    if found:
                        ch = found
                        pt = eso_crypto.AES256CTR(ch.key_dec, ch.V).decrypt(payload)
                plain.write(f'IN  len={len(pt)} : {pt.hex()}\n'); plain.flush()
                marker = pt[4:6].hex() if len(pt) >= 6 else ''
                opcode = int.from_bytes(pt[12:14], 'big') if len(pt) >= 14 else 0
                log(f'  chan[{n}] client ENC {len(fr)}B -> pt[:16]={pt[:16].hex()}')
                if n_enc == 1 and marker == '0001':
                    validated = True
                    fields = (f'streamID={pt[6:8].hex()} size={int.from_bytes(pt[8:12],"big")} '
                              f'opcode={opcode:#06x} ') if len(pt) >= 14 else '(header continues in next frame) '
                    log(f'  *** NS ENVELOPE OK: NS_ver=0001 {fields}'
                        f'— CHANNEL DECRYPTED (KeyDec/CTR/IV=V validated)')
                elif n_enc == 1:
                    log('  chan: no 00 01 marker at +4 — pairing/IV/mode or framing off; '
                        f'offline: python eso_pairing.py {dump.path}')
                if validated:
                    session.feed(pt)
                    flush_replies()
            if not sent_drive and drive_pts:
                sent_drive = True; do_drive('after client frame'); conn.settimeout(120)
    except Exception as e:
        log(f'  chan error: {e}')
    finally:
        raw.close(); plain.close()
        if validated:
            for line in session.summary():
                log(line)

def handle(conn, addr):
    log(f'connection {addr}')
    os.makedirs(LOG_DIR, exist_ok=True)
    try:
        conn.settimeout(60)
        f = recv_client_frame(conn)
        if not f: log('  no frame'); return
        ts = datetime.datetime.now().strftime('%H%M%S_%f')
        with open(os.path.join(LOG_DIR, f'v2_{ts}_c30.bin'), 'wb') as cf:
            cf.write(f)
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
        V = secrets.token_bytes(16)                         # 16B IV, sent as 0x08 block index 2
        eph = {b: eso_crypto.gen_keypair() for b in eso_pairing.EPH_BLOCKS}   # one per 0x08 slot
        eph_privs = {b: k[0] for b, k in eph.items()}
        ch = Channel(client_pubs, static_priv, eph_privs, V,
                     CKEY_WIRE_INDEX[1], CKEY_WIRE_INDEX[2], CKEY_WIRE_INDEX[3],
                     EPH_BLOCK['dec'], EPH_BLOCK['enc'], kdf_variant())
        log(f'  derived KeyDec={ch.key_dec.hex()[:16]}… KeyEnc={ch.key_enc.hex()[:16]}… (AES-256-CTR IV=V)')
        log(f'  CKEY map (wire idx) 1:{CKEY_WIRE_INDEX[1]} 2:{CKEY_WIRE_INDEX[2]} 3:{CKEY_WIRE_INDEX[3]}  '
            f'0x08 eph blocks dec:{EPH_BLOCK["dec"]} enc:{EPH_BLOCK["enc"]}  V={V.hex()}')
        log(f'  server-static pub (patch into client via eso_replace_pubkey): {static_pub.to_bytes(128,"big").hex()[:24]}…')

        dump = HandshakeDump(os.path.join(LOG_DIR, f'v2_{ts}_handshake.json'),
                             uuid, ver, client_pubs, static_priv, static_pub, eph, V, ch)

        # 0x13 session-init: exact bytes from the real capture (deterministic)
        conn.sendall(server_frame(0x13, bytes.fromhex(
            '0000000000000001000001a260e05bef000000010000000000')))
        # 0x08: five blocks, V at index 2, a server ephemeral pub in each other slot
        # (2014 order, UNCONFIRMED vs retail: [ephDec, eph, V, eph, ephEnc])
        blocks = [V if b == eso_pairing.V_BLOCK else i2b(eph[b][1]) for b in range(5)]
        conn.sendall(server_frame(0x08, b'\x01\x00' + b''.join(make_block(b) for b in blocks)))
        log('  sent 0x13 + 0x08 (exact-key mode)')

        # Phase 2: read the encrypted channel, decrypt client->server with KeyDec (CTR)
        channel_loop(conn, ch, ts, client_pubs, static_priv, eph_privs, dump)
    except socket.timeout:
        log('  timeout (client sent nothing more)')
    except Exception as e:
        log(f'  error: {e}'); traceback.print_exc()
    finally:
        conn.close(); log('  closed')

def main():
    eso_crypto._selftest()
    load_or_create_static_keypair()     # create it now so the pubkey patcher can read it first
    print('ESO local game server — v4 exact-key (AES-256-CTR, IV=V; KeyDec/KeyEnc resolved)')
    print(f'listening on {LISTEN_PORT}; crypto self-tests OK; CKEY wire map {CKEY_WIRE_INDEX}; '
          f'0x08 eph blocks {EPH_BLOCK}; pairing auto-detect {"on" if AUTODETECT else "off"}; '
          f'{len(eso_lobby.HANDLERS)} lobby handler(s){"; ECHO ON (test only)" if ECHO else ""}\n')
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
        print(f'FATAL: {e}'); traceback.print_exc()
        if sys.stdin and sys.stdin.isatty():
            input('Enter...')        # keep a double-clicked console window open
        sys.exit(1)
