#!/usr/bin/env python3
r"""eso_lobby.py -- message layer for the local lobby/game server.

Sits on top of the decrypted channel (server/eso_gameserver.py):

    decrypted C->S bytes --> MessageStream --> Message --> dispatch() --> @handler(opcode)
                                                                         |
    encrypted S->C frame <-- Session.flush() <-- Session.send(stream, opcode, payload)

* MessageStream reassembles NS envelopes from the continuous per-direction stream
  (a message can span frames, and a frame can hold several), and resyncs on the
  `00 01` marker after bytes it cannot parse, reporting them as gaps.
* dispatch() routes each Message to the handler registered for its opcode. Messages
  with no handler are logged the first time each (stream, opcode) appears, with a
  payload preview, and counted; the per-connection summary is logged at disconnect.
* Session holds per-connection state and an outgoing queue; handlers reply with
  session.send(...), and the server encrypts with KeyEnc when it flushes.

The opcode -> meaning map is NOT known yet (docs/protocol.md): 0x4112 is the only
observed opcode. Handlers get added here as the decrypted capture
(tools/ingest_plaintext.py) shows what each message is. To add one:

    @handler(0x41ab, 'character_list_request')
    def on_character_list(session, msg):
        r = eso_protocol.ByteReader(msg.payload)
        ...
        session.send(msg.stream_id, 0x41ac, reply_bytes)

The envelope layout itself is from a 2014 reference and unvalidated against retail,
so it lives in one place (MessageStream / pack) to change if the first capture
disagrees.

  python3 -I eso_lobby.py --self-test
"""
import collections
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import eso_protocol  # noqa: E402

HEADER_LEN = eso_protocol.ENVELOPE_HEADER_LEN      # 10: ver + streamID + size + opcode
PREFIX_LEN = 4 + HEADER_LEN                        # 14: Data_Size + header -> payload
MAX_PAYLOAD = 0x200000                             # 2 MiB sanity cap
MAX_DATA_SIZE = 0x200                              # plausibility bound for Data_Size


class Message:
    __slots__ = ('stream_id', 'opcode', 'payload', 'data_size', 'offset')

    def __init__(self, stream_id, opcode, payload, data_size=HEADER_LEN, offset=0):
        self.stream_id, self.opcode, self.payload = stream_id, opcode, bytes(payload)
        self.data_size, self.offset = data_size, offset

    @property
    def name(self):
        h = HANDLERS.get(self.opcode)
        return h.name if h else f'unknown_{self.opcode:04x}'

    def pack(self):
        return pack(self.stream_id, self.opcode, self.payload)

    def __repr__(self):
        return (f'Message(stream={self.stream_id}, opcode={self.opcode:#06x} {self.name}, '
                f'{len(self.payload)}B {self.payload[:16].hex()}{"…" if len(self.payload) > 16 else ""})')


def pack(stream_id, opcode, payload=b''):
    """One outgoing NS envelope (same layout as eso_protocol.pack_message)."""
    return eso_protocol.pack_message(stream_id, opcode, payload)


class Gap:
    """Bytes the stream could not parse as an envelope (skipped while resyncing)."""
    __slots__ = ('offset', 'data')

    def __init__(self, offset, data):
        self.offset, self.data = offset, bytes(data)

    def __repr__(self):
        return f'Gap(@{self.offset}, {len(self.data)}B {self.data[:16].hex()})'


class MessageStream:
    """Incremental NS-envelope parser for one direction of the channel."""

    def __init__(self):
        self.buf = bytearray()
        self.base = 0              # absolute stream offset of buf[0]

    def _plausible(self, i):
        b = self.buf
        if i + 6 > len(b):
            return None            # can't tell yet
        return (int.from_bytes(b[i:i + 4], 'big') <= MAX_DATA_SIZE
                and b[i + 4:i + 6] == b'\x00\x01')

    def feed(self, data):
        """Add decrypted bytes; return the complete Messages and Gaps now available."""
        self.buf += data
        out, i = [], 0
        while True:
            ok = self._plausible(i)
            if ok is None:
                break
            if not ok:
                j = i + 1
                while self._plausible(j) is False:
                    j += 1
                if self._plausible(j) is None and j + 6 > len(self.buf):
                    # the rest may be the start of a message: keep the last 5 bytes
                    j = max(i + 1, len(self.buf) - 5)
                    out.append(Gap(self.base + i, self.buf[i:j]))
                    i = j
                    break
                out.append(Gap(self.base + i, self.buf[i:j]))
                i = j
                continue
            if i + PREFIX_LEN > len(self.buf):
                break
            size = int.from_bytes(self.buf[i + 8:i + 12], 'big')
            if size > MAX_PAYLOAD:
                out.append(Gap(self.base + i, self.buf[i:i + 1]))
                i += 1
                continue
            end = i + PREFIX_LEN + size
            if end > len(self.buf):
                break              # wait for the rest of this message
            b = self.buf
            out.append(Message(int.from_bytes(b[i + 6:i + 8], 'big'),
                               int.from_bytes(b[i + 12:i + 14], 'big'),
                               b[i + PREFIX_LEN:end],
                               int.from_bytes(b[i:i + 4], 'big'), self.base + i))
            i = end
        del self.buf[:i]
        self.base += i
        return out

    @property
    def pending(self):
        return len(self.buf)


# ── handler registry ───────────────────────────────────────────────────────────────

class Handler:
    __slots__ = ('opcode', 'name', 'fn')

    def __init__(self, opcode, name, fn):
        self.opcode, self.name, self.fn = opcode, name, fn


HANDLERS = {}


def handler(opcode, name=None):
    """Register fn(session, msg) for an opcode. Re-registering replaces the old one."""
    def deco(fn):
        HANDLERS[opcode] = Handler(opcode, name or fn.__name__, fn)
        return fn
    return deco


class Session:
    """Per-connection state. `state` is free-form storage for handlers (account,
    selected realm/character, ...); `outbox` holds packed envelopes until flush()."""

    def __init__(self, log=print, name='session', echo=False):
        self.log, self.name = log, name
        # diagnostic (env ESO_ECHO=1): reply to every message with the same envelope, so
        # tools/fake_client.py can test the KeyEnc reply path. Never on for the real client.
        self.echo = echo
        self.state = {}
        self.outbox = []
        self.c2s = MessageStream()
        self.seen = collections.Counter()          # (stream_id, opcode) -> count
        self.unknown = collections.Counter()
        self.gap_bytes = 0
        self.errors = 0

    def send(self, stream_id, opcode, payload=b''):
        self.outbox.append(pack(stream_id, opcode, payload))

    def take_outbox(self):
        out, self.outbox = self.outbox, []
        return out

    def feed(self, decrypted):
        """Parse decrypted C->S bytes and dispatch every complete message."""
        for item in self.c2s.feed(decrypted):
            if isinstance(item, Gap):
                self.gap_bytes += len(item.data)
                self.log(f'  [lobby] gap: skipped {len(item.data)}B at +{item.offset} '
                         f'({item.data[:16].hex()}) while resyncing')
            else:
                dispatch(self, item)
                if self.echo:
                    self.send(item.stream_id, item.opcode, item.payload)

    def summary(self):
        lines = [f'  [lobby] {sum(self.seen.values())} message(s), '
                 f'{len(self.seen)} distinct (stream, opcode), {self.gap_bytes}B unparsed, '
                 f'{self.errors} handler error(s)']
        for (sid, op), n in sorted(self.seen.items()):
            h = HANDLERS.get(op)
            lines.append(f'  [lobby]   stream {sid:#06x} opcode {op:#06x} x{n}  '
                         f'{h.name if h else "(no handler)"}')
        return lines


def dispatch(session, msg):
    key = (msg.stream_id, msg.opcode)
    session.seen[key] += 1
    h = HANDLERS.get(msg.opcode)
    if h is None:
        session.unknown[key] += 1
        if session.unknown[key] == 1:
            session.log(f'  [lobby] unhandled {msg!r}')
        return
    try:
        h.fn(session, msg)
    except Exception as e:                       # a bad handler must not drop the connection
        session.errors += 1
        session.log(f'  [lobby] handler {h.name} raised {type(e).__name__}: {e} on {msg!r}')


# ── handlers ──────────────────────────────────────────────────────────────────────
# Only what is actually known goes here. Everything else shows up as "unhandled".

@handler(0x4112, 'anchor_4112')
def _on_4112(session, msg):
    """The one opcode seen in the 2014 known-plaintext vector; meaning unknown.
    Registered only so it is named in logs; it does nothing."""
    session.log(f'  [lobby] 0x4112 on stream {msg.stream_id} ({len(msg.payload)}B) — meaning unknown')


# ── self-test ─────────────────────────────────────────────────────────────────────

def _selftest():
    known = bytes.fromhex('0000000a00010006000000024112') + b'\x00\x00'
    # 1) one message, split at every possible point, reassembles identically
    for cut in range(len(known) + 1):
        ms = MessageStream()
        got = ms.feed(known[:cut]) + ms.feed(known[cut:])
        assert len(got) == 1 and isinstance(got[0], Message), (cut, got)
        m = got[0]
        assert (m.stream_id, m.opcode, m.payload) == (6, 0x4112, b'\x00\x00') and ms.pending == 0
        assert m.pack() == known
    # 2) several messages in one frame, then byte-by-byte
    a, b = pack(1, 0x4101, b'hello'), pack(2, 0x4102, b'')
    ms = MessageStream()
    assert [x.opcode for x in ms.feed(a + b + known)] == [0x4101, 0x4102, 0x4112]
    ms, got = MessageStream(), []
    for byte in (a + b):
        got += ms.feed(bytes([byte]))
    assert [x.opcode for x in got] == [0x4101, 0x4102]
    # 3) garbage before/between messages becomes a Gap; parsing resumes
    ms = MessageStream()
    got = ms.feed(b'\xde\xad\xbe\xef\x99' + a + b'\xff\xff\xff\xff\xff\xff\xff' + b)
    kinds = [type(x).__name__ for x in got]
    assert kinds == ['Gap', 'Message', 'Gap', 'Message'], kinds
    assert got[0].offset == 0 and got[1].offset == 5
    # 4) dispatch, unknown logging once, handler errors contained, replies queued
    logs = []
    s = Session(log=logs.append)

    @handler(0x4101, 'test_hello')
    def _hello(session, msg):
        session.state['hello'] = msg.payload
        session.send(msg.stream_id, 0x4199, b'reply')

    @handler(0x4102, 'test_boom')
    def _boom(session, msg):
        raise RuntimeError('boom')

    s.feed(a + b + pack(3, 0x4150, b'x') + pack(3, 0x4150, b'y'))
    assert s.state['hello'] == b'hello'
    assert s.take_outbox() == [pack(1, 0x4199, b'reply')] and s.outbox == []
    assert s.errors == 1 and any('test_boom raised RuntimeError' in l for l in logs)
    assert sum('unhandled' in l for l in logs) == 1 and s.unknown[(3, 0x4150)] == 2
    assert any('opcode 0x4150 x2' in l for l in s.summary())
    e = Session(log=lambda m: None, echo=True)
    e.feed(known)
    assert e.take_outbox() == [known]
    del HANDLERS[0x4101], HANDLERS[0x4102]
    print('eso_lobby.py: all self-tests passed (reassembly, resync, dispatch, replies)')


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        _selftest()
    else:
        print(__doc__)
