"""Read sub-files out of ESO DAT archives using an MNF index (read-only).

Compression type (last word of each MNF record): 0 = stored, 1 = zlib,
4 and 8 = Oodle (decoded with the open-source ooz reimplementation).
"""
import ctypes, zlib

_lib = ctypes.CDLL('/home/claude/vendor/oozlinux/libooz.so')
_lib.ooz_decompress.restype = ctypes.c_int
_lib.ooz_decompress.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]


def decode(raw, usize, ctype):
    if ctype == 0:
        return raw
    if ctype == 1:
        return zlib.decompress(raw)
    buf = ctypes.create_string_buffer(usize + 256)  # ooz may write past the end
    n = _lib.ooz_decompress(raw, len(raw), buf, usize)
    if n != usize:
        raise ValueError(f'oodle decode returned {n}, expected {usize}')
    return buf.raw[:usize]


def read(f, rec):
    usz, csz, _h, off, *_rest = rec
    ctype = rec[6]
    f.seek(off)
    return decode(f.read(csz), usz, ctype)


def kind(data):
    """Rough file-type label from leading bytes."""
    h = data[:16]
    for magic, name in [(b'DDS ', 'dds texture'), (b'ZOSFT', 'zosft name table'), (b'ANFT', 'anft'),
                        (b'__ffx', 'ffx effect'), (b'RIFF', 'riff audio'), (b'GR2', 'gr2'),
                        (b'\xb8\x67\xb0\xca', 'gr2 model/anim'), (b'\x29\xde\x6c\xc0', 'gr2 model/anim'),
                        (b'<?xml', 'xml'), (b'PES2', 'dat'), (b'\x1bLua', 'lua bytecode'),
                        (b'BKHD', 'wwise bank'), (b'OTTO', 'otf font'), (b'\x00\x01\x00\x00', 'ttf font'),
                        (b'\x89PNG', 'png'), (b'EFTB', 'eftb')]:
        if h.startswith(magic):
            return name
    if h[4:8] == b'XV4 ' or h[:4] == b'XV4 ':
        return 'xv4 texture'
    try:
        t = data[:200].decode('utf-8')
        if all(c.isprintable() or c in '\r\n\t' for c in t):
            return 'text'
    except UnicodeDecodeError:
        pass
    return 'unknown:' + h[:8].hex()
