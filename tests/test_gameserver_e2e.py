"""End-to-end tests of the local game server against tools/fake_client.py.

No game client or game data is involved. Each test copies the server modules into a
temporary folder (the flat layout scripts/AUTO_RUN.bat also supports), starts
eso_gameserver.py there on a free port, and drives it with the stand-in client.

Covers: the handshake, KeyDec decryption, pairing auto-detect (and reuse on the next
start), the handshake dump, message reassembly across frames, and KeyEnc replies.

    python -m unittest discover -s tests -v
"""
import glob
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import fake_client  # noqa: E402  (also puts server/ on sys.path)
import eso_crypto  # noqa: E402


def read_json(path):
    """The file's JSON, or None if it is missing or mid-write."""
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def detection(path):
    return ((read_json(path) or {}).get('detection') or {}).get('result')


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class GameServer:
    """eso_gameserver.py running in a scratch folder."""

    def __init__(self, workdir, port, echo=True):
        self.workdir, self.port = workdir, port
        env = dict(os.environ, ESO_GAME_PORT=str(port), ESO_ECHO='1' if echo else '0',
                   PYTHONUNBUFFERED='1')
        for k in ('ESO_CKEY_MAP', 'ESO_EPH_BLOCKS', 'ESO_AUTODETECT', 'ESO_DRIVE_HEX'):
            env.pop(k, None)
        self.out = open(os.path.join(workdir, 'stdout.log'), 'ab')
        self.proc = subprocess.Popen([sys.executable, '-I', 'eso_gameserver.py'], cwd=workdir,
                                     env=env, stdin=subprocess.DEVNULL, stdout=self.out,
                                     stderr=subprocess.STDOUT)
        deadline = time.time() + 60
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError('game server exited:\n' + self.log())
            if os.path.exists(os.path.join(workdir, 'server_static_key.json')):
                try:
                    socket.create_connection(('127.0.0.1', port), timeout=1).close()
                    return
                except OSError:
                    pass
            time.sleep(0.1)
        raise RuntimeError('game server did not start:\n' + self.log())

    def static_pub(self):
        return fake_client.load_static_pub(os.path.join(self.workdir, 'server_static_key.json'))

    def log(self):
        p = os.path.join(self.workdir, 'stdout.log')
        if not os.path.exists(p):
            return ''
        with open(p, errors='replace') as f:
            return f.read()

    def dumps(self):
        return sorted(glob.glob(os.path.join(self.workdir, 'captures', '*_handshake.json')))

    def wait_for(self, predicate, timeout=20):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if predicate():
                return True
            time.sleep(0.1)
        return False

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        self.out.close()


class GameServerE2E(unittest.TestCase):
    def setUp(self):
        self.workdir = tempfile.mkdtemp(prefix='godhead-e2e-')
        for f in glob.glob(os.path.join(ROOT, 'server', '*.py')):
            shutil.copy(f, self.workdir)
        self.servers = []

    def tearDown(self):
        for s in self.servers:
            if s.proc.poll() is None:
                s.stop()
        shutil.rmtree(self.workdir, ignore_errors=True)

    def start(self, **kw):
        s = GameServer(self.workdir, free_port(), **kw)
        self.servers.append(s)
        return s

    def session(self, srv, msgs, split=0, **pairing):
        """Run one fake-client connection; return the echoed plaintexts."""
        c = fake_client.FakeClient(pairing.pop('static_pub', None) or srv.static_pub(), **pairing)
        c.connect('127.0.0.1', srv.port)
        try:
            if split:
                stream = b''.join(msgs)
                for i in range(0, len(stream), split):
                    c.send(stream[i:i + split])
            else:
                for m in msgs:
                    c.send(m)
            return [c.recv() for _ in msgs] if srv_echoes(srv) else []
        finally:
            c.close()

    def last_dump(self, srv, count):
        self.assertTrue(srv.wait_for(lambda: len(srv.dumps()) >= count), srv.log())
        path = srv.dumps()[count - 1]
        self.assertTrue(srv.wait_for(lambda: (read_json(path) or {}).get('enc_frames')), srv.log())
        return read_json(path)

    def test_default_pairing_split_frames_and_echo(self):
        srv = self.start()
        msgs = fake_client.SAMPLE_MESSAGES * 2
        echoed = self.session(srv, msgs, split=7)
        self.assertEqual(echoed, msgs, 'KeyEnc replies did not round-trip')
        d = self.last_dump(srv, 1)
        self.assertIsNone(d['detection'], 'default pairing should not need detection')
        self.assertFalse(os.path.exists(os.path.join(self.workdir, 'pairing_detected.json')))
        self.assertTrue(srv.wait_for(lambda: '6 message(s), 3 distinct' in srv.log()), srv.log())

    def test_autodetect_then_reuse_on_restart(self):
        # static at wire 0, KeyDec at wire 4 paired with 0x08 block 3: not the defaults.
        # KeyEnc uses what the server will guess (wire 1, block 4) so echoes verify it too.
        pairing = dict(static_wire=0, dec_wire=4, enc_wire=1, eph_dec_block=3, eph_enc_block=4)
        srv = self.start()
        msgs = fake_client.SAMPLE_MESSAGES
        self.assertEqual(self.session(srv, msgs, **pairing), msgs)
        self.last_dump(srv, 1)
        self.assertTrue(srv.wait_for(lambda: detection(srv.dumps()[0]) == 'detected'), srv.log())
        saved = read_json(os.path.join(self.workdir, 'pairing_detected.json'))
        self.assertEqual((saved['static_wire'], saved['dec_wire'], saved['eph_dec_block']), (0, 4, 3))
        self.assertIn('[pairing] *** DETECTED', srv.log())

        # offline analysis of the dump agrees
        r = subprocess.run([sys.executable, '-I', 'eso_pairing.py', srv.dumps()[0]],
                           cwd=self.workdir, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('ESO_CKEY_MAP=1:0,2:4,3:1', r.stdout)

        # restart: the saved pairing is loaded, so no search is needed
        srv.stop()
        srv2 = self.start()
        self.assertEqual(self.session(srv2, msgs, **pairing), msgs)
        d2 = self.last_dump(srv2, 2)
        self.assertIsNone(d2['detection'])
        self.assertEqual(d2['configured']['static_wire'], 0)
        self.assertIn('loaded detected pairing', srv2.log())

    def test_client_without_our_static_key(self):
        # what a lost pubkey-patch race looks like: nothing decrypts, and the log says why
        srv = self.start(echo=False)
        other = eso_crypto.gen_server_static_keypair()[1]
        self.session(srv, [fake_client.SAMPLE_ENVELOPE], static_pub=other)
        self.last_dump(srv, 1)
        self.assertTrue(srv.wait_for(lambda: detection(srv.dumps()[0]) == 'none'), srv.log())
        self.assertIn('NO pairing decrypts the first frame', srv.log())
        self.assertFalse(os.path.exists(os.path.join(self.workdir, 'pairing_detected.json')))


def srv_echoes(srv):
    return '; ECHO ON' in srv.log()


if __name__ == '__main__':
    unittest.main()
