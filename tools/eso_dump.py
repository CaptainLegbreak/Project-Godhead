#!/usr/bin/env python3
"""Universal ESO data table dumper.

Decompresses FAFAEBEB/FBFBECEC table pairs from an ESO DAT archive
and dumps records to JSON with auto-detected field types.

Usage:
    python3 -I eso_dump.py list                     # List all 475 table pairs
    python3 -I eso_dump.py dump <pair> [options]     # Dump records from a pair
    python3 -I eso_dump.py search <text>             # Search for tables containing text
    python3 -I eso_dump.py info <pair>               # Detailed info about a pair

Options for dump:
    --dat PATH          Path to eso0000.dat (default: auto-detect)
    --limit N           Max records to dump (default: 20)
    --json PATH         Write JSON output to file
    --raw               Include raw hex in output
    --offset N          Start at record N
    --id ID             Dump specific record ID

Requires pickled state from previous scan:
    /tmp/eso_fa_arc0.pkl, /tmp/eso_fb_arc0.pkl, /tmp/eso_records_fixed.pkl
"""
import argparse, ctypes, json, os, pickle, struct, sys, zlib

# Paths (override via env). Catalog defaults to the repo's data/ dir.
_HERE = os.path.dirname(os.path.abspath(__file__))
FA_PKL = os.environ.get('ESO_FA_PKL', '/tmp/eso_fa_arc0.pkl')
FB_PKL = os.environ.get('ESO_FB_PKL', '/tmp/eso_fb_arc0.pkl')
RECS_PKL = os.environ.get('ESO_RECS_PKL', '/tmp/eso_records_fixed.pkl')
CATALOG = os.environ.get('ESO_CATALOG', os.path.join(_HERE, '..', 'data', 'eso_table_catalog.json'))
OOZ_LIB = os.environ.get('ESO_OOZ_LIB', '/home/claude/vendor/oozlinux/libooz.so')
DEFAULT_DAT = os.environ.get('ESO_DAT', '/mnt/user-data/uploads/The Elder Scrolls Online/depot/eso0000.dat')

# Oodle decompressor
_lib = None
def _get_lib():
    global _lib
    if _lib is None:
        _lib = ctypes.CDLL(OOZ_LIB)
        _lib.ooz_decompress.restype = ctypes.c_int
        _lib.ooz_decompress.argtypes = [ctypes.c_char_p, ctypes.c_size_t,
                                         ctypes.c_char_p, ctypes.c_size_t]
    return _lib


def decompress_record(dat_data, rec):
    usz, csz, h, off, ct, ai, unk2 = rec
    raw = dat_data[off:off + csz]
    if usz == csz and ct == 0:
        return raw
    if ct == 1 or (ct == 0 and len(raw) > 0 and raw[0] == 0x78):
        return zlib.decompress(raw)
    lib = _get_lib()
    buf = ctypes.create_string_buffer(usz + 256)
    n = lib.ooz_decompress(raw, csz, buf, usz)
    return buf.raw[:usz] if n == usz else None


def parse_fafaebeb(data):
    assert data[:4] == b'\xfa\xfa\xeb\xeb'
    ver, rc, flags = struct.unpack('>III', data[4:16])
    payloads = []
    pos = 16
    for _ in range(rc):
        u1, u2, cs = struct.unpack('>III', data[pos:pos + 12])
        pos += 12
        if cs == 0:
            payloads.append(b'')
            continue
        try:
            payloads.append(zlib.decompress(data[pos:pos + cs]))
        except zlib.error:
            payloads.append(data[pos:pos + cs])
        pos += cs
    return ver, rc, flags, payloads


def parse_fbfbecec(data):
    assert data[:4] == b'\xfb\xfb\xec\xec'
    entries = []
    pos = 30
    while pos + 8 <= len(data):
        entries.append(struct.unpack('>II', data[pos:pos + 8]))
        pos += 8
    return entries


def build_stream(payloads):
    parts = []
    for p in payloads:
        parts.append(p[21:] if len(p) >= 21 else p)
    return b''.join(parts)


def find_strings(data, max_scan=256):
    """Find readable strings in binary data."""
    strings = []
    for pos in range(min(len(data) - 3, max_scan)):
        for lb in [2, 1]:
            if lb == 2 and pos + 2 < len(data):
                slen = struct.unpack('>H', data[pos:pos + 2])[0]
                hdr = 2
            elif lb == 1:
                slen = data[pos]
                hdr = 1
            else:
                continue
            if 3 < slen < 200 and pos + hdr + slen <= len(data):
                try:
                    s = data[pos + hdr:pos + hdr + slen].decode('ascii')
                    if sum(c.isalnum() or c in '_ -./()' for c in s) > len(s) * 0.7:
                        strings.append((pos, hdr, s.rstrip('\x00')))
                except (UnicodeDecodeError, ValueError):
                    pass
    return strings


def parse_record(rec_data, pair_num):
    """Auto-parse a record into a dict of identified fields."""
    result = {'size': len(rec_data)}
    if len(rec_data) < 4:
        result['raw'] = rec_data.hex()
        return result

    # Find strings
    strings = find_strings(rec_data)
    if strings:
        result['strings'] = {f'@{pos}': s for pos, hdr, s in strings}

    # Parse as 4-byte fields
    fields = []
    for off in range(0, len(rec_data) - 3, 4):
        b4 = rec_data[off:off + 4]
        u32_le = struct.unpack_from('<I', rec_data, off)[0]
        f32_le = struct.unpack_from('<f', rec_data, off)[0]

        if 0.001 < abs(f32_le) < 100000 and f32_le == f32_le:
            fields.append((off, 'f32', round(f32_le, 4)))
        elif u32_le < 10000000:
            fields.append((off, 'u32', u32_le))
        else:
            fields.append((off, 'hex', b4.hex()))

    result['fields'] = {f'+{off}': f'{typ}:{val}' for off, typ, val in fields[:32]}
    return result


def get_pair_data(pair_num, fa_tables, recs):
    for entry in fa_tables:
        p = (entry[0] - 1295688) // 2
        if p == pair_num:
            return entry
    return None


# ── Commands ──

def cmd_list(args):
    fa_tables = pickle.load(open(FA_PKL, 'rb'))
    if os.path.exists(CATALOG):
        catalog = json.load(open(CATALOG))
        cat_map = {e['pair']: e for e in catalog}
    else:
        cat_map = {}

    print(f'{"Pair":>5} {"Records":>10} {"Size":>12} {"Avg":>6} {"Flags":>10}  Label')
    print('-' * 80)
    for entry in sorted(fa_tables, key=lambda x: x[3], reverse=True):
        pair = (entry[0] - 1295688) // 2
        mnf_i, rec, ver, rc, flags = entry
        cat = cat_map.get(pair, {})
        label = cat.get('label', '')
        strs = cat.get('sample_strings', [])
        if not label and strs:
            label = f'strings: {strs[0][:30]}'
        avg = rec[0] // max(rc, 1)
        print(f'{pair:5d} {rc:10,} {rec[0]:12,} {avg:6d} 0x{flags:08x}  {label}')


def cmd_dump(args):
    fa_tables = pickle.load(open(FA_PKL, 'rb'))
    recs = pickle.load(open(RECS_PKL, 'rb'))

    fa_entry = get_pair_data(args.pair, fa_tables, recs)
    if not fa_entry:
        print(f'Pair {args.pair} not found')
        sys.exit(1)

    dat_path = args.dat or DEFAULT_DAT
    dat_data = open(dat_path, 'rb').read()

    mnf_i = fa_entry[0]
    fa_data = decompress_record(dat_data, recs[mnf_i])
    fb_data = decompress_record(dat_data, recs[mnf_i + 1])

    if not fa_data or not fb_data:
        print('Decompression failed')
        sys.exit(1)

    ver, rc, flags, payloads = parse_fafaebeb(fa_data)
    fb_entries = parse_fbfbecec(fb_data)
    stream = build_stream(payloads)

    print(f'Pair {args.pair}: {rc:,} records, stream={len(stream):,} bytes, flags=0x{flags:08x}')

    output = []
    start = args.offset or 0

    for idx in range(start, min(start + args.limit, len(fb_entries))):
        rid, soff = fb_entries[idx]

        if args.id is not None and rid != args.id:
            continue

        end = fb_entries[idx + 1][1] if idx + 1 < len(fb_entries) else len(stream)
        rec_data = stream[soff:end]

        parsed = parse_record(rec_data, args.pair)
        parsed['record_id'] = rid
        parsed['index'] = idx

        if args.raw:
            parsed['raw_hex'] = rec_data[:256].hex()

        output.append(parsed)

        if not args.json:
            print(f'\n  [{idx}] id={rid} size={len(rec_data)}')
            if 'strings' in parsed:
                for k, v in parsed['strings'].items():
                    print(f'    {k}: "{v}"')
            if args.raw:
                print(f'    hex: {rec_data[:64].hex()}')

    if args.json:
        with open(args.json, 'w') as f:
            json.dump(output, f, indent=2, default=str)
        print(f'Wrote {len(output)} records to {args.json}')


def cmd_search(args):
    fa_tables = pickle.load(open(FA_PKL, 'rb'))
    recs = pickle.load(open(RECS_PKL, 'rb'))

    dat_path = DEFAULT_DAT
    if not os.path.exists(dat_path):
        print(f'DAT file not found at {dat_path}')
        sys.exit(1)
    dat_data = open(dat_path, 'rb').read()

    query = args.text.lower()
    print(f'Searching for "{args.text}" across all tables...\n')

    for entry in sorted(fa_tables, key=lambda x: x[0]):
        pair = (entry[0] - 1295688) // 2
        mnf_i = entry[0]

        try:
            fa_data = decompress_record(dat_data, recs[mnf_i])
            fb_data = decompress_record(dat_data, recs[mnf_i + 1])
            if not fa_data or not fb_data:
                continue

            _, rc, _, payloads = parse_fafaebeb(fa_data)
            fb_entries = parse_fbfbecec(fb_data)
            stream = build_stream(payloads)

            for idx in range(min(50, len(fb_entries))):
                rid, soff = fb_entries[idx]
                end = fb_entries[idx + 1][1] if idx + 1 < len(fb_entries) else len(stream)
                rec_data = stream[soff:end]
                strs = find_strings(rec_data)
                for pos, hdr, s in strs:
                    if query in s.lower():
                        print(f'  Pair {pair:3d} rec {idx} id={rid}: "{s}"')
        except Exception:
            continue


def cmd_info(args):
    fa_tables = pickle.load(open(FA_PKL, 'rb'))

    fa_entry = get_pair_data(args.pair, fa_tables, None)
    if not fa_entry:
        print(f'Pair {args.pair} not found')
        sys.exit(1)

    mnf_i, rec, ver, rc, flags = fa_entry
    print(f'Pair {args.pair}:')
    print(f'  MNF index:      {mnf_i}')
    print(f'  Version:        {ver}')
    print(f'  Record count:   {rc:,}')
    print(f'  Uncomp. size:   {rec[0]:,} bytes')
    print(f'  Comp. size:     {rec[1]:,} bytes')
    print(f'  Flags:          0x{flags:08x} ({flags})')
    print(f'  Avg rec size:   {rec[0] // max(rc, 1)} bytes')

    if os.path.exists(CATALOG):
        catalog = json.load(open(CATALOG))
        for e in catalog:
            if e['pair'] == args.pair:
                if 'label' in e:
                    print(f'  Label:          {e["label"]}')
                if e.get('sample_strings'):
                    print(f'  Sample strings: {e["sample_strings"][:5]}')
                if 'id_range' in e:
                    print(f'  ID range:       {e["id_range"]}')
                break


def main():
    p = argparse.ArgumentParser(description='ESO data table dumper')
    sub = p.add_subparsers(dest='cmd')

    sub.add_parser('list', help='List all table pairs')

    dp = sub.add_parser('dump', help='Dump records from a pair')
    dp.add_argument('pair', type=int)
    dp.add_argument('--dat')
    dp.add_argument('--limit', type=int, default=20)
    dp.add_argument('--json')
    dp.add_argument('--raw', action='store_true')
    dp.add_argument('--offset', type=int, default=0)
    dp.add_argument('--id', type=int)

    sp = sub.add_parser('search', help='Search for text across tables')
    sp.add_argument('text')

    ip = sub.add_parser('info', help='Info about a pair')
    ip.add_argument('pair', type=int)

    args = p.parse_args()
    if args.cmd == 'list':
        cmd_list(args)
    elif args.cmd == 'dump':
        cmd_dump(args)
    elif args.cmd == 'search':
        cmd_search(args)
    elif args.cmd == 'info':
        cmd_info(args)
    else:
        p.print_help()


if __name__ == '__main__':
    main()
