#!/usr/bin/env python3
r"""fake_client.py -- a stand-in ESO client for testing the local game server without the game.

Speaks just enough of the lobby handshake to exercise server/eso_gameserver.py end to end:
sends a 0x30 with five DH publics, reads 0x13 + 0x08, derives the channel keys the way the
real client is believed to, and sends encrypted NS envelopes. The pairing it uses (which wire
position is static/dec/enc, which 0x08 block it pairs with) is configurable, so the server's
auto-detect can be tested against a "client" whose pairing differs from the server defaults.

It is a test double, not a reimplementation of the client: field values other than the keys
are placeholders.

  python3 -I fake_client.py                              # default (2014) pairing
  python3 -I fake_client.py --static 0 --dec 4 --enc 1 --eph-dec 3 --eph-enc 1
  python3 -I fake_client.py --port 24507 --host 127.0.0.1

Exit status 0 if the handshake completed and every frame was sent.
"""
import argparse
import json
import os
import socket
import struct
import sys
import zlib

_HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (_HERE, os.path.join(_HERE, "..", "server")):
    if os.path.exists(os.path.join(_p, "eso_crypto.py")):
        sys.path.insert(0, _p)
        break
import eso_crypto  # noqa: E402
import eso_pairing  # noqa: E402

SAMPLE_ENVELOPE = bytes.fromhex('0000000a00010006000000024112') + b'\x00\x00'


def envelope(stream_id, opcode, payload=b''):
    return struct.pack('>IHHIH', 10, 1, stream_id, len(payload), opcode) + payload


SAMPLE_MESSAGES = [SAMPLE_ENVELOPE, envelope(1, 0x4101, b'hello'), envelope(2, 0x4150, bytes(range(40)))]


def make_block(data):
    comp = zlib.compress(data)          # default level -> 78 9c header, as the client sends
    return struct.pack('>II', len(data), len(comp)) + comp


def zblocks(payload):
    """Inflate the [4B raw len][4B comp len][zlib] blocks in a frame payload."""
    out, i = [], 0
    while i + 8 <= len(payload):
        raw_len, comp_len = struct.unpack('>II', payload[i:i + 8])
        comp = payload[i + 8:i + 8 + comp_len]
        if len(comp) == comp_len and comp[:1] == b'\x78':
            try:
                d = zlib.decompress(comp)
                if len(d) == raw_len:
                    out.append(d)
                    i += 8 + comp_len
                    continue
            except zlib.error:
                pass
        i += 1
    return out


def build_0x30(pubs, uuid='00000000-fake-client', ver='godhead-test'):
    od = struct.pack('>H', len(uuid)) + uuid.encode() + b'\x00\x00'
    od += struct.pack('>H', len(ver)) + ver.encode()
    od += b''.join(make_block(p.to_bytes(128, 'big')) for p in pubs)
    inner = b'\x2b\x30' + od
    body = b'\x00\x01\x00\x01' + struct.pack('>I', len(inner)) + inner
    return struct.pack('>I', len(body)) + body


def recv_exact(sock, n):
    buf = b''
    while len(buf) < n:
        c = sock.recv(n - len(buf))
        if not c:
            raise ConnectionError('server closed the connection')
        buf += c
    return buf


def recv_frame(sock):
    ln = struct.unpack('>I', recv_exact(sock, 4))[0]
    return recv_exact(sock, ln)


class FakeClient:
    def __init__(self, server_static_pub, static_wire=3, dec_wire=2, enc_wire=0,
                 eph_dec_block=0, eph_enc_block=4, kdf_variant=eso_pairing.DEFAULT_KDF):
        self.server_static_pub = server_static_pub
        self.keys = [eso_crypto.gen_keypair() for _ in range(5)]      # (priv, pub), wire order
        self.static_wire, self.dec_wire, self.enc_wire = static_wire, dec_wire, enc_wire
        self.eph_dec_block, self.eph_enc_block, self.kdf = eph_dec_block, eph_enc_block, kdf_variant
        self.sock = None

    def connect(self, host='127.0.0.1', port=24507, timeout=10):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.sendall(build_0x30([p for _, p in self.keys]))
        f13 = recv_frame(self.sock)
        assert f13[:2] == b'\x2b\x13', f'expected 0x13, got {f13[:2].hex()}'
        f08 = recv_frame(self.sock)
        assert f08[:2] == b'\x2b\x08', f'expected 0x08, got {f08[:2].hex()}'
        blocks = zblocks(f08[4:])
        assert len(blocks) == 5, f'0x08 carried {len(blocks)} blocks'
        self.V = blocks[eso_pairing.V_BLOCK]
        assert len(self.V) == 16
        server_eph = {b: int.from_bytes(blocks[b], 'big') for b in eso_pairing.EPH_BLOCKS}
        s_static = eso_crypto.dh_shared(self.server_static_pub, self.keys[self.static_wire][0])
        # client encrypts C->S with the server's KeyDec, decrypts S->C with KeyEnc
        self.key_send = eso_pairing.kdf(
            s_static, eso_crypto.dh_shared(server_eph[self.eph_dec_block], self.keys[self.dec_wire][0]), self.kdf)
        self.key_recv = eso_pairing.kdf(
            s_static, eso_crypto.dh_shared(server_eph[self.eph_enc_block], self.keys[self.enc_wire][0]), self.kdf)
        self.c_send = eso_crypto.AES256CTR(self.key_send, self.V)
        self.c_recv = eso_crypto.AES256CTR(self.key_recv, self.V)
        return self

    def send(self, plaintext):
        ct = self.c_send.encrypt(plaintext)
        self.sock.sendall(struct.pack('>I', len(ct)) + ct)

    def recv(self):
        return self.c_recv.decrypt(recv_frame(self.sock))

    def close(self):
        if self.sock:
            self.sock.close()


def load_static_pub(path):
    with open(path) as f:
        return int(json.load(f)['pub'], 16)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=24507)
    ap.add_argument('--keyfile', default=None,
                    help='server_static_key.json (the server writes it on start); '
                         'default: next to this script, then ../server/')
    ap.add_argument('--static', type=int, default=3, help='wire position of the static-paired key')
    ap.add_argument('--dec', type=int, default=2, help='wire position of the C->S key')
    ap.add_argument('--enc', type=int, default=0, help='wire position of the S->C key')
    ap.add_argument('--eph-dec', type=int, default=0, help='0x08 block paired with the C->S key')
    ap.add_argument('--eph-enc', type=int, default=4, help='0x08 block paired with the S->C key')
    ap.add_argument('--frames', type=int, default=1, help='how many times to send the sample messages')
    ap.add_argument('--split', type=int, default=0, metavar='N',
                    help='send the messages as one byte stream cut into N-byte frames '
                         '(tests reassembly); default: one message per frame')
    ap.add_argument('--expect-echo', action='store_true',
                    help='expect the server (started with ESO_ECHO=1) to echo every message; '
                         'checks the KeyEnc reply path')
    a = ap.parse_args(argv)
    if a.keyfile is None:
        a.keyfile = next((p for p in (os.path.join(_HERE, 'server_static_key.json'),
                                      os.path.join(_HERE, '..', 'server', 'server_static_key.json'))
                          if os.path.exists(p)), 'server_static_key.json')
    c = FakeClient(load_static_pub(a.keyfile), a.static, a.dec, a.enc, a.eph_dec, a.eph_enc)
    c.connect(a.host, a.port)
    print(f'handshake done; V={c.V.hex()} key_send={c.key_send.hex()[:16]}…')
    msgs = SAMPLE_MESSAGES * a.frames
    if a.split:
        stream = b''.join(msgs)
        for i in range(0, len(stream), a.split):
            c.send(stream[i:i + a.split])
    else:
        for m in msgs:
            c.send(m)
    print(f'sent {len(msgs)} encrypted message(s)' + (f' in {a.split}-byte frames' if a.split else ''))
    rc = 0
    if a.expect_echo:
        for i, m in enumerate(msgs):
            got = c.recv()
            if got != m:
                print(f'echo {i}: MISMATCH (KeyEnc pairing differs?) got {got[:16].hex()} want {m[:16].hex()}')
                rc = 1
                break
        else:
            print(f'all {len(msgs)} echoes decrypted correctly with KeyEnc')
    c.close()
    return rc


if __name__ == '__main__':
    sys.exit(main())
