"""Read-only parser for ESO MNF (MES2 v3) index files.

Layout per UESP's ESO Mod:MNF File Format notes, verified against real files.
Usage: python3 -I mnf.py path/to/file.mnf [out.json]
"""
import json, struct, sys, zlib


def parse(path):
    b = open(path, 'rb').read()
    assert b[:4] == b'MES2', 'not an MNF'
    ver = struct.unpack_from('<H', b, 4)[0]
    assert ver == 3, f'unsupported version {ver}'
    nfiles = struct.unpack_from('<I', b, 6)[0]
    types = struct.unpack_from(f'<{nfiles}H', b, 10)
    p = 10 + 2 * nfiles
    unk1, datasize = struct.unpack_from('<HI', b, p)
    p += 6
    end = p + datasize
    blocks = []
    while p < end:
        bid = struct.unpack_from('>H', b, p)[0]
        if bid == 0 and not any(b[p:min(end, p + 4096)]):
            break  # zero padding to the end of the data
        if bid == 0:  # signing block: DSA public key (DER) + 64-byte signature
            p += 4
            secs = []
            for _ in range(2):
                csize = struct.unpack_from('>I', b, p)[0]
                secs.append(b[p + 4:p + 4 + csize])
                p += 4 + csize
            blocks.append({'id': 0, 'raw': secs})
        elif bid == 3:
            fsz, c1, c2, c3 = struct.unpack_from('>IIII', b, p + 2)
            p += 18
            if c1 == c2 == c3 == 0:
                blocks.append({'id': 3, 'counts': (0, 0, 0)})
                continue
            secs = []
            for _ in range(3):
                usize, csize = struct.unpack_from('>II', b, p)
                data = zlib.decompress(b[p + 8:p + 8 + csize])
                assert len(data) == usize
                secs.append(data)
                p += 8 + csize
            blocks.append({'id': 3, 'counts': (c1, c2, c3), 'secs': secs})
        else:
            raise ValueError(f'unknown block id {bid} at {p}')
    return {'nfiles': nfiles, 'types': types, 'blocks': blocks, 'trailing': len(b) - end}


def records(block, endian='<'):
    """Section 3.3 file index records (20 bytes each)."""
    d = block['secs'][2]
    out = []
    for i in range(0, len(d), 20):
        usz, csz, h, off = struct.unpack_from(endian + 'IIII', d, i)
        a, c, unk = d[i + 16], d[i + 17], struct.unpack_from(endian + 'H', d, i + 18)[0]
        out.append((usz, csz, h, off, a, c, unk))
    return out


if __name__ == '__main__':
    m = parse(sys.argv[1])
    print('archives', m['nfiles'], 'blocks', [(x['id'], x.get('counts')) for x in m['blocks']],
          'trailing bytes', m['trailing'])
