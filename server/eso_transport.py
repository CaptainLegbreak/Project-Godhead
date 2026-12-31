#!/usr/bin/env python3
r"""eso_transport.py -- shared framing + per-role opcode registry + TCP role server.

This is the common substrate for the three-role server split (Lobby / Character /
Region; see docs/architecture.md). It factors out, in one place:

  * the on-wire framing used between the scaffold's test client and each role
    server, and
  * a per-role opcode handler registry + dispatch (the same shape as the lobby
    channel's registry in server/eso_lobby.py, but one instance per role instead of
    a single module-global one, because each role owns a different opcode space).

FRAMING (honest scope).
Each role frame is a 4-byte big-endian total length followed by one NS message
envelope built by eso_protocol.pack_message():

    [4B total len][4B Data_Size][2B NS_version=1][2B streamID][4B size][2B opcode][payload]

That is exactly the repo's documented NS envelope (docs/protocol.md,
docs/prior-art-ophelia.md: 4B total len, NS_VERSION, NS_STREAMID, DATA_SIZE,
opcode), and payloads use the repo's TESO_BUFFER string primitive
(eso_protocol.ByteReader/Writer.string == [2B len][bytes]) and, where noted,
ZLIB_BUFFER (.block).

What this transport is NOT: it is a *plaintext, local* scaffold transport. It does
NOT implement the retail lobby channel's authenticated-DH + AES-256-CTR encryption
(that lives in server/eso_gameserver.py and is BLOCKED on an off-wire key; see
docs/channel-crypto.md). A real retail client cannot speak to these role servers;
the stand-in tools/fake_role_client.py can. Nothing here decrypts or completes the
retail channel.

  python3 -I eso_transport.py --self-test
"""
import collections
import os
import socket
import socketserver
import struct
import sys
import threading

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import eso_protocol  # noqa: E402

MAX_FRAME = 0x200000  # 2 MiB sanity cap on one framed envelope


# ── framing ──────────────────────────────────────────────────────────────────────

def recv_exact(fp, n):
    """Read exactly n bytes from a buffered file object, or None on clean EOF."""
    buf = bytearray()
    while len(buf) < n:
        chunk = fp.read(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return bytes(buf)


def read_frame(fp):
    """Read one [4B len][NS envelope] frame -> the envelope bytes, or None on EOF."""
    hdr = recv_exact(fp, 4)
    if hdr is None:
        return None
    (total,) = struct.unpack('>I', hdr)
    if total == 0 or total > MAX_FRAME:
        raise ValueError(f'implausible frame length {total}')
    return recv_exact(fp, total)


def frame(stream_id, opcode, payload=b''):
    """Build one wire frame: length prefix + NS envelope."""
    env = eso_protocol.pack_message(stream_id, opcode, payload)
    return struct.pack('>I', len(env)) + env


class Message:
    """One decoded NS message. `name` resolves against the registry that owns it."""
    __slots__ = ('stream_id', 'opcode', 'payload', 'registry')

    def __init__(self, stream_id, opcode, payload, registry=None):
        self.stream_id, self.opcode, self.payload = stream_id, opcode, bytes(payload)
        self.registry = registry

    @property
    def name(self):
        h = self.registry.get(self.opcode) if self.registry else None
        return h.name if h else f'unknown_{self.opcode:04x}'

    def __repr__(self):
        tail = '…' if len(self.payload) > 16 else ''
        return (f'Message(stream={self.stream_id}, opcode={self.opcode:#06x} {self.name}, '
                f'{len(self.payload)}B {self.payload[:16].hex()}{tail})')


# ── per-role handler registry (one instance per role) ──────────────────────────────

class Handler:
    __slots__ = ('opcode', 'name', 'fn')

    def __init__(self, opcode, name, fn):
        self.opcode, self.name, self.fn = opcode, name, fn


class Registry:
    """An opcode -> handler map for one role. Same shape as eso_lobby.py's module
    registry, but instantiable so Lobby/Character/Region each own their own."""

    def __init__(self, role):
        self.role = role
        self._handlers = {}

    def handler(self, opcode, name=None):
        def deco(fn):
            self._handlers[opcode] = Handler(opcode, name or fn.__name__, fn)
            return fn
        return deco

    def get(self, opcode):
        return self._handlers.get(opcode)

    def opcodes(self):
        return sorted(self._handlers)

    def dispatch(self, session, msg):
        session.seen[(msg.stream_id, msg.opcode)] += 1
        h = self._handlers.get(msg.opcode)
        if h is None:
            session.unknown[(msg.stream_id, msg.opcode)] += 1
            if session.unknown[(msg.stream_id, msg.opcode)] == 1:
                session.log(f'  [{self.role}] unhandled {msg!r}')
            return
        try:
            h.fn(session, msg)
        except Exception as e:                   # a bad handler must not drop the connection
            session.errors += 1
            session.log(f'  [{self.role}] handler {h.name} raised {type(e).__name__}: {e} on {msg!r}')


class Session:
    """Per-connection state for one role connection.

    `state` is free-form handler storage (resolved account, selected character, ...);
    `server` gives handlers the role server and its shared `context` (store, config,
    peer endpoints). Replies are queued with send() and flushed by the connection loop.
    """

    def __init__(self, server, log=print):
        self.server = server
        self.registry = server.registry
        self.context = server.context
        self.log = log
        self.state = {}
        self.outbox = []
        self.seen = collections.Counter()
        self.unknown = collections.Counter()
        self.errors = 0

    def send(self, stream_id, opcode, payload=b''):
        self.outbox.append(frame(stream_id, opcode, payload))

    def take_outbox(self):
        out, self.outbox = self.outbox, []
        return out

    def summary(self):
        lines = [f'  [{self.registry.role}] {sum(self.seen.values())} message(s), '
                 f'{len(self.seen)} distinct, {self.errors} handler error(s)']
        for (sid, op), n in sorted(self.seen.items()):
            h = self.registry.get(op)
            lines.append(f'  [{self.registry.role}]   stream {sid:#06x} opcode {op:#06x} x{n}  '
                         f'{h.name if h else "(no handler)"}')
        return lines


# ── threaded TCP role server ────────────────────────────────────────────────────────

class _RoleHandler(socketserver.StreamRequestHandler):
    disable_nagle_algorithm = True  # small frames, many a second: none may wait for the next

    def handle(self):
        srv = self.server.role_server
        session = Session(srv, log=srv.log)
        srv.log(f'[{srv.registry.role}] connection from {self.client_address}')
        try:
            while True:
                try:
                    env = read_frame(self.rfile)
                except ValueError as e:
                    srv.log(f'  [{srv.registry.role}] framing error: {e}; closing')
                    break
                except ConnectionError:
                    break  # the client went away without closing
                if env is None:
                    break
                try:
                    m = eso_protocol.unpack_message(env)
                except Exception as e:
                    srv.log(f'  [{srv.registry.role}] bad envelope: {e}; closing')
                    break
                msg = Message(m['stream_id'], m['opcode'], m['payload'], srv.registry)
                srv.registry.dispatch(session, msg)
                try:
                    for out in session.take_outbox():
                        self.wfile.write(out)
                    self.wfile.flush()
                except ConnectionError:
                    break
        finally:
            on_disconnect = srv.context.get('on_disconnect')
            if on_disconnect:
                on_disconnect(session)
            for line in session.summary():
                srv.log(line)


class _ThreadingTCPServer(socketserver.ThreadingTCPServer):
    # On Windows this flag would let a second server silently share the port.
    allow_reuse_address = os.name != 'nt'
    daemon_threads = True


class RoleServer:
    """A role (Lobby / Character / Region): a listen port + a Registry + shared context.

    context is a dict handlers read via session.context (the account store, the config,
    peer endpoints, ...). Start it with start() (background thread) or serve_forever().
    """

    def __init__(self, registry, host='127.0.0.1', port=0, context=None, log=None):
        self.registry = registry
        self.context = context if context is not None else {}
        self.log = log or (lambda *_: None)
        self._srv = _ThreadingTCPServer((host, port), _RoleHandler)
        self._srv.role_server = self
        self.host, self.port = self._srv.server_address
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._srv.serve_forever, daemon=True)
        self._thread.start()
        self.log(f'[{self.registry.role}] listening on {self.host}:{self.port} '
                 f'(opcodes: {", ".join(f"{op:#06x}" for op in self.registry.opcodes())})')
        return self

    def serve_forever(self):
        self.start()
        try:
            while True:
                threading.Event().wait(3600)
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()

    def stop(self):
        self._srv.shutdown()
        self._srv.server_close()


# ── client (shared by the test tool and the e2e tests) ──────────────────────────────

class RoleClient:
    """Minimal plaintext client for the scaffold role transport (a test double)."""

    def __init__(self, host='127.0.0.1', port=0, timeout=10):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.rfile = self.sock.makefile('rb')

    def send(self, opcode, payload=b'', stream_id=1):
        self.sock.sendall(frame(stream_id, opcode, payload))

    def recv(self):
        """Read one reply frame -> Message (or None on close)."""
        env = read_frame(self.rfile)
        if env is None:
            return None
        m = eso_protocol.unpack_message(env)
        return Message(m['stream_id'], m['opcode'], m['payload'])

    def request(self, opcode, payload=b'', stream_id=1):
        self.send(opcode, payload, stream_id)
        return self.recv()

    def close(self):
        try:
            self.rfile.close()
        finally:
            self.sock.close()


# ── TESO_BUFFER helpers (thin wrappers over the repo's primitives) ─────────────────

def write_str(w, s):
    """Write a TESO-style string field ([2B len][bytes]); see eso_protocol.ByteWriter."""
    return w.string(s)


def read_str(r):
    """Read a TESO-style string field -> str."""
    return r.string().decode('utf-8', 'replace')


# ── self-test ─────────────────────────────────────────────────────────────────────

def _selftest():
    # framing round-trips through pack/unpack
    f = frame(7, 0x0117, b'abc')
    assert f[:4] == struct.pack('>I', len(f) - 4)
    m = eso_protocol.unpack_message(f[4:])
    assert (m['stream_id'], m['opcode'], m['payload']) == (7, 0x0117, b'abc')

    # a role server with a real registry, context, echo + persistence + unknown handling
    reg = Registry('test')
    store = {'rows': []}

    @reg.handler(0x0101, 'echo')
    def _echo(session, msg):
        session.send(msg.stream_id, 0x0102, msg.payload)

    @reg.handler(0x0103, 'add')
    def _add(session, msg):
        r = eso_protocol.ByteReader(msg.payload)
        name = read_str(r)
        session.context['rows'].append(name)
        w = eso_protocol.ByteWriter()
        w.u8(len(session.context['rows']))
        session.send(msg.stream_id, 0x0104, w.bytes())

    @reg.handler(0x0109, 'boom')
    def _boom(session, msg):
        raise RuntimeError('boom')

    logs = []
    srv = RoleServer(reg, context=store, log=logs.append).start()
    try:
        c = RoleClient('127.0.0.1', srv.port)
        # echo
        r = c.request(0x0101, b'hello')
        assert (r.opcode, r.payload) == (0x0102, b'hello'), r
        # persistence via context
        w = eso_protocol.ByteWriter(); write_str(w, 'Hrothgar')
        r = c.request(0x0103, w.bytes())
        assert r.opcode == 0x0104 and r.payload == b'\x01', r
        w = eso_protocol.ByteWriter(); write_str(w, 'Zasha')
        r = c.request(0x0103, w.bytes())
        assert r.payload == b'\x02', r
        assert store['rows'] == ['Hrothgar', 'Zasha']
        # unknown opcode: no reply, logged once, connection survives
        c.send(0x7777, b'x')
        c.send(0x7777, b'y')
        r = c.request(0x0101, b'again')
        assert r.payload == b'again'
        # handler error is contained, connection survives
        c.send(0x0109)
        r = c.request(0x0101, b'ok')
        assert r.payload == b'ok'
        c.close()
    finally:
        srv.stop()
    assert sum('unhandled' in l for l in logs) == 1, logs
    assert any('boom raised RuntimeError' in l for l in logs), logs
    print('eso_transport.py: all self-tests passed (framing, registry, context, errors, unknowns)')


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        _selftest()
    else:
        print(__doc__)
