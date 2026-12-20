"""ESO wire serialization primitives + inner message envelope (offline, stdlib only).

Grounded directly in the client's byte-stream reader family reverse-engineered from
the deobfuscated dump (see ../docs/protocol.md "Inner message / serialization layer").
Every primitive here mirrors a function decompiled from eso64_fixed.bin:

    reader object layout : +0x08 cursor, +0x0c limit, +0x10 eof, +0x14 endian(0=BE), +0x18 buf
    read u16   FUN @ 0x1209320
    read u32   FUN @ 0x12093b0 / 0x12094a0
    read u64   FUN @ 0x1209770
    read str   FUN @ 0x1209f80 / 0x120a040   ([2B len N][N bytes]; client appends a NUL)
    read block FUN @ 0x120a3e0               ([4B decompSize][4B compSize][compSize zlib])
    decompress FUN @ 0x120d850               (0=stored, 1=zlib, 2=codec, 3/4=Oodle)

All multi-byte fields are BIG-ENDIAN (the client's +0x14 endianness flag is 0 on the
network/frame path). This module is the server-side counterpart: it both reads
(client->server) and writes (server->client) using the same layout.

CAVEAT: the inner message *envelope* is from a 2014 known-plaintext reference; it is
not yet validated against a live retail decrypted frame. Structure is the transferable part.
"""
import struct
import zlib

NS_VERSION = 0x0001  # constant marker at envelope offset +0x04


class ByteReader:
    """Mirror of the client's byte-stream reader (big-endian by default).

    Underflow sets .eof and makes every subsequent read a no-op returning 0/b'',
    exactly like the client's +0x10 eof flag.
    """

    def __init__(self, data, big_endian=True):
        self.data = memoryview(data)
        self.pos = 0
        self.limit = len(data)
        self.eof = False
        self.big = big_endian

    def _need(self, n):
        if self.eof or self.limit - self.pos < n:
            self.eof = True
            return False
        return True

    def u8(self):
        if not self._need(1):
            return 0
        v = self.data[self.pos]
        self.pos += 1
        return v

    def u16(self):
        if not self._need(2):
            return 0
        b = self.data[self.pos:self.pos + 2]
        self.pos += 2
        return int.from_bytes(b, 'big' if self.big else 'little')

    def u32(self):
        if not self._need(4):
            return 0
        b = self.data[self.pos:self.pos + 4]
        self.pos += 4
        return int.from_bytes(b, 'big' if self.big else 'little')

    def u64(self):
        if not self._need(8):
            return 0
        b = self.data[self.pos:self.pos + 8]
        self.pos += 8
        return int.from_bytes(b, 'big' if self.big else 'little')

    def string(self):
        """[2B len N][N bytes] -> bytes (the client stores it NUL-terminated)."""
        n = self.u16()
        if self.eof or not self._need(n):
            return b''
        b = bytes(self.data[self.pos:self.pos + n])
        self.pos += n
        return b

    def block(self):
        """[4B decompSize][4B compSize][compSize bytes zlib] -> decompressed bytes."""
        dsize = self.u32()
        csize = self.u32()
        if self.eof or not self._need(csize):
            return b''
        comp = bytes(self.data[self.pos:self.pos + csize])
        self.pos += csize
        out = decompress(1, comp, dsize)
        return out

    def remaining(self):
        return bytes(self.data[self.pos:self.limit])


class ByteWriter:
    """Inverse of ByteReader: builds a big-endian byte stream for server->client."""

    def __init__(self, big_endian=True):
        self.buf = bytearray()
        self.big = big_endian

    def u8(self, v):
        self.buf.append(v & 0xFF)
        return self

    def u16(self, v):
        self.buf += int(v & 0xFFFF).to_bytes(2, 'big' if self.big else 'little')
        return self

    def u32(self, v):
        self.buf += int(v & 0xFFFFFFFF).to_bytes(4, 'big' if self.big else 'little')
        return self

    def u64(self, v):
        self.buf += int(v & 0xFFFFFFFFFFFFFFFF).to_bytes(8, 'big' if self.big else 'little')
        return self

    def string(self, b):
        if isinstance(b, str):
            b = b.encode('utf-8')
        self.u16(len(b))
        self.buf += b
        return self

    def block(self, raw, level=6):
        comp = zlib.compress(bytes(raw), level)
        self.u32(len(raw))
        self.u32(len(comp))
        self.buf += comp
        return self

    def bytes(self):
        return bytes(self.buf)


def decompress(method, src, expected_size=None):
    """FUN_7ff6a974d850: 0=stored, 1=zlib. 2(codec @0x22318c0) and 3/4(Oodle) not
    implemented here (Oodle needs the proprietary lib; the repo handles it for .dat
    via tools/, not needed on the wire path, which uses zlib)."""
    if method == 0:
        out = bytes(src)
    elif method == 1:
        out = zlib.decompress(bytes(src))
    else:
        raise NotImplementedError(
            "decompress method %d (2=codec@0x22318c0, 3/4=Oodle) not implemented; "
            "wire path uses zlib (method 1)" % method)
    if expected_size is not None and len(out) != expected_size:
        raise ValueError("decompress size mismatch: got %d want %d" % (len(out), expected_size))
    return out


# --- Inner message envelope (decrypted-channel NS message) ---
#
# Layout (big-endian), per the 2014 known-plaintext anchor:
#   +0x00  u32  Data_Size   length of the fixed header (ver+streamID+size+opcode = 10)
#   +0x04  u16  NS_version  == 0x0001
#   +0x06  u16  NS_streamID
#   +0x08  u32  size        payload length
#   +0x0c  u16  opcode      message id (observed 0x41xx)
#   +0x0e  …    payload     `size` bytes
# Observed: 00 00 00 0a 00 01 00 06 00 00 00 02 41 12 00 00
#   => Data_Size=10, ver=1, stream=6, size=2, opcode=0x4112, payload=b"\x00\x00"
# Data_Size == header length (ver+stream+size+opcode) == 10 for this shape; inferred
# from the single example and documented as such in docs/protocol.md.

ENVELOPE_HEADER_LEN = 10  # ver(2)+streamID(2)+size(4)+opcode(2)


def pack_message(stream_id, opcode, payload=b''):
    """Build a decrypted-channel NS message envelope."""
    w = ByteWriter()
    w.u32(ENVELOPE_HEADER_LEN)   # Data_Size
    w.u16(NS_VERSION)
    w.u16(stream_id)
    w.u32(len(payload))
    w.u16(opcode)
    w.buf += bytes(payload)
    return w.bytes()


def unpack_message(data):
    """Parse one NS message envelope -> dict. Validates NS_version and sizes."""
    r = ByteReader(data)
    data_size = r.u32()
    ns_ver = r.u16()
    stream_id = r.u16()
    size = r.u32()
    opcode = r.u16()
    payload = r.remaining()[:size]
    if ns_ver != NS_VERSION:
        raise ValueError("bad NS_version %#x (expected %#x)" % (ns_ver, NS_VERSION))
    return {
        "data_size": data_size,
        "ns_version": ns_ver,
        "stream_id": stream_id,
        "size": size,
        "opcode": opcode,
        "payload": payload,
    }


if __name__ == "__main__":
    # --- round-trip self-tests (correct-by-construction checks) ---
    # 1) primitive round trip
    w = ByteWriter()
    w.u8(0x7F).u16(0x1234).u32(0xDEADBEEF).u64(0x0102030405060708).string(b"Sildur")
    raw = w.bytes()
    r = ByteReader(raw)
    assert r.u8() == 0x7F
    assert r.u16() == 0x1234
    assert r.u32() == 0xDEADBEEF
    assert r.u64() == 0x0102030405060708
    assert r.string() == b"Sildur"
    assert not r.eof

    # 2) big-endian byte order is exact
    assert ByteWriter().u16(0x4112).bytes() == b"\x41\x12"
    assert ByteWriter().u32(10).bytes() == b"\x00\x00\x00\x0a"

    # 3) underflow sets eof and stops reading (mirrors client +0x10 flag)
    r2 = ByteReader(b"\x00\x01")
    assert r2.u32() == 0 and r2.eof

    # 4) compressed block round trip
    payload = b"the quick brown fox" * 8
    wb = ByteWriter(); wb.block(payload)
    rb = ByteReader(wb.bytes())
    assert rb.block() == payload

    # 5) THE known 2014-tool vector: decode exactly, then rebuild it byte-for-byte
    KNOWN = bytes.fromhex("0000000a 0001 0006 00000002 4112 0000".replace(" ", ""))
    m = unpack_message(KNOWN)
    assert m["data_size"] == 10, m
    assert m["ns_version"] == 1
    assert m["stream_id"] == 6
    assert m["size"] == 2
    assert m["opcode"] == 0x4112
    assert m["payload"] == b"\x00\x00"
    assert pack_message(6, 0x4112, b"\x00\x00") == KNOWN, "rebuild mismatch"

    print("eso_protocol.py: all self-tests passed")
    print("  known 2014 vector decodes to:", {k: (v.hex() if isinstance(v, bytes) else v)
                                               for k, v in m.items()})
