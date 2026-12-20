"""Decompress and parse an ESO FAFAEBEB/FBFBECEC table pair into records.

Usage: python3 -I table_dump.py <dat_path> <pair_number> [--json out.json] [--limit N]

Reads the FA and FB file for the given pair from the dat archive,
decompresses all sub-records, pairs them with the FB index,
and auto-detects field types.
"""
import ctypes, json, pickle, struct, sys, zlib

# Load ooz
_lib = ctypes.CDLL('/home/claude/vendor/oozlinux/libooz.so')
_lib.ooz_decompress.restype = ctypes.c_int
_lib.ooz_decompress.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]


def oodle_decompress(raw, usz):
    buf = ctypes.create_string_buffer(usz + 256)
    n = _lib.ooz_decompress(raw, len(raw), buf, usz)
    if n != usz:
        return None
    return buf.raw[:usz]


def decompress_mnf_record(dat_data, rec):
    """Decompress a single MNF record from dat archive data."""
    usz, csz, h, off, ct, ai, unk2 = rec
    raw = dat_data[off:off + csz]
    if usz == csz and ct == 0:
        return raw
    if ct == 1 or (ct == 0 and len(raw) > 0 and raw[0] == 0x78):
        return zlib.decompress(raw)
    # Oodle
    return oodle_decompress(raw, usz)


def parse_fafaebeb(data):
    """Parse a FAFAEBEB data file into sub-records.
    Returns: (version, record_count, flags, list_of_decompressed_payloads)
    """
    assert data[:4] == b'\xfa\xfa\xeb\xeb', f'Not FAFAEBEB: {data[:4].hex()}'
    version, record_count, flags = struct.unpack('>III', data[4:16])

    payloads = []
    pos = 16
    for _ in range(record_count):
        if pos + 12 > len(data):
            break
        usize1, usize2, csize = struct.unpack('>III', data[pos:pos + 12])
        pos += 12
        if csize == 0:
            payloads.append(b'')
            continue
        compressed = data[pos:pos + csize]
        pos += csize
        try:
            payload = zlib.decompress(compressed)
        except zlib.error:
            payload = compressed  # stored?
        payloads.append(payload)

    return version, record_count, flags, payloads


def parse_fbfbecec(data):
    """Parse a FBFBECEC index file.
    Returns: list of (record_id, stream_offset) tuples
    """
    assert data[:4] == b'\xfb\xfb\xec\xec', f'Not FBFBECEC: {data[:4].hex()}'
    # 30-byte header, then 8-byte entries
    header = data[:30]
    entries = []
    pos = 30
    while pos + 8 <= len(data):
        rec_id, stream_off = struct.unpack('>II', data[pos:pos + 8])
        entries.append((rec_id, stream_off))
        pos += 8
    return entries


def strip_common_header(payload):
    """Strip the 21-byte common header from a sub-record payload.
    Header: record_id(4 BE) + 10 zero bytes + 0x01 flag + 6 zero bytes
    """
    if len(payload) < 21:
        return payload, None
    rec_id = struct.unpack('>I', payload[:4])[0]
    return payload[21:], rec_id


def analyze_field(data, offset, name=""):
    """Try to identify what a field at the given offset might be."""
    if offset + 4 > len(data):
        return None

    # Read as different types
    u32_le = struct.unpack_from('<I', data, offset)[0]
    u32_be = struct.unpack_from('>I', data, offset)[0]
    f32_le = struct.unpack_from('<f', data, offset)[0]
    u16_le = struct.unpack_from('<H', data, offset)[0]
    u16_be = struct.unpack_from('>H', data, offset)[0]

    results = {
        'offset': offset,
        'hex': data[offset:offset+4].hex(),
        'u32_le': u32_le,
        'u32_be': u32_be,
        'f32_le': round(f32_le, 6) if abs(f32_le) < 1e10 and f32_le == f32_le else None,
        'u16_le': u16_le,
        'u16_be': u16_be,
    }

    # Heuristics
    if 0.001 < abs(f32_le) < 10000 and f32_le == f32_le:
        results['likely'] = 'float_le'
    elif u32_le < 1000000:
        results['likely'] = 'uint32_le'
    elif u32_be < 1000000:
        results['likely'] = 'uint32_be'

    return results


def extract_string(data, offset, len_bytes=2, len_endian='>'):
    """Extract a length-prefixed string from data."""
    if len_bytes == 2:
        if offset + 2 > len(data):
            return None, offset
        slen = struct.unpack_from(f'{len_endian}H', data, offset)[0]
        offset += 2
    elif len_bytes == 1:
        if offset + 1 > len(data):
            return None, offset
        slen = data[offset]
        offset += 1
    else:
        return None, offset

    if offset + slen > len(data) or slen > 1000:
        return None, offset - len_bytes

    try:
        s = data[offset:offset + slen].decode('utf-8').rstrip('\x00')
        return s, offset + slen + (1 if offset + slen < len(data) and data[offset + slen] == 0 else 0)
    except UnicodeDecodeError:
        return None, offset - len_bytes


def auto_parse_record(payload):
    """Auto-detect and parse fields in a record payload."""
    if len(payload) < 4:
        return {'raw_hex': payload.hex(), 'size': len(payload)}

    result = {'size': len(payload)}
    pos = 0

    # Check for hash at start (4 bytes BE)
    hash_val = struct.unpack('>I', payload[:4])[0]
    result['hash'] = f'0x{hash_val:08x}'
    pos = 4

    # Try to find a string
    s, new_pos = extract_string(payload, pos, len_bytes=2, len_endian='>')
    if s and len(s) > 2:
        result['name'] = s
        pos = new_pos
    else:
        s, new_pos = extract_string(payload, pos, len_bytes=1)
        if s and len(s) > 2:
            result['name'] = s
            pos = new_pos

    # Parse remaining bytes as fields
    fields = []
    while pos + 4 <= len(payload):
        f = analyze_field(payload, pos)
        if f:
            fields.append(f)
        pos += 4

    if fields:
        result['fields'] = fields

    # Remaining bytes
    if pos < len(payload):
        result['trailing'] = payload[pos:].hex()

    return result


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('dat_path')
    parser.add_argument('pair', type=int)
    parser.add_argument('--json', dest='json_out')
    parser.add_argument('--limit', type=int, default=10)
    parser.add_argument('--raw', action='store_true', help='Show raw hex of payloads')
    args = parser.parse_args()

    # Load table info
    fa_tables = pickle.load(open('/tmp/eso_fa_arc0.pkl', 'rb'))
    fb_tables = pickle.load(open('/tmp/eso_fb_arc0.pkl', 'rb'))
    recs = pickle.load(open('/tmp/eso_records_fixed.pkl', 'rb'))

    # Find the requested pair
    fa_entry = None
    fb_entry = None
    for entry in fa_tables:
        p = (entry[0] - 1295688) // 2
        if p == args.pair:
            fa_entry = entry
            break
    for entry in fb_tables:
        p = (entry[0] - 1295688) // 2
        if p == args.pair:
            fb_entry = entry
            break

    if not fa_entry:
        print(f'Pair {args.pair} not found')
        sys.exit(1)

    fa_mnf_idx = fa_entry[0]
    fb_mnf_idx = fa_mnf_idx + 1  # FB follows FA

    fa_rec = recs[fa_mnf_idx]
    fb_rec = recs[fb_mnf_idx]

    print(f'Pair {args.pair}:')
    print(f'  FA: mnf={fa_mnf_idx} usz={fa_rec[0]:,} records={fa_entry[3]:,} flags=0x{fa_entry[4]:08x}')
    print(f'  FB: mnf={fb_mnf_idx} usz={fb_rec[0]:,}')

    # Read and decompress
    dat_data = open(args.dat_path, 'rb').read()

    fa_data = decompress_mnf_record(dat_data, fa_rec)
    fb_data = decompress_mnf_record(dat_data, fb_rec)

    if not fa_data or not fb_data:
        print('Decompression failed')
        sys.exit(1)

    # Parse
    version, rec_count, flags, payloads = parse_fafaebeb(fa_data)
    fb_entries = parse_fbfbecec(fb_data)

    print(f'  Decompressed: {len(payloads)} sub-records, {len(fb_entries)} FB entries')

    # Build the payload stream (strip 21-byte headers, concatenate)
    stream_parts = []
    record_ids = []
    for payload in payloads:
        stripped, rec_id = strip_common_header(payload)
        stream_parts.append(stripped)
        record_ids.append(rec_id)

    # Concatenate into payload stream
    payload_stream = b''.join(stream_parts)
    print(f'  Payload stream: {len(payload_stream):,} bytes')

    # Use FB entries to index into the stream
    records_out = []
    for idx, (fb_rec_id, fb_offset) in enumerate(fb_entries):
        if idx >= args.limit:
            break

        # Find the end of this record (start of next, or end of stream)
        if idx + 1 < len(fb_entries):
            next_offset = fb_entries[idx + 1][1]
        else:
            next_offset = len(payload_stream)

        rec_data = payload_stream[fb_offset:next_offset]
        parsed = auto_parse_record(rec_data)
        parsed['record_id'] = fb_rec_id
        parsed['stream_offset'] = fb_offset
        records_out.append(parsed)

        if not args.json_out:
            print(f'\n  Record {idx} (id={fb_rec_id}, off={fb_offset}, size={len(rec_data)}):')
            if 'name' in parsed:
                print(f'    name: {parsed["name"]}')
            if args.raw:
                print(f'    hex: {rec_data[:128].hex()}')
            if 'fields' in parsed:
                for f in parsed['fields'][:8]:
                    likely = f.get('likely', '?')
                    if likely == 'float_le':
                        print(f'    +{f["offset"]:3d}: {f["f32_le"]:12.4f}  (float)')
                    elif likely == 'uint32_le':
                        print(f'    +{f["offset"]:3d}: {f["u32_le"]:12d}  (uint32 LE)')
                    elif likely == 'uint32_be':
                        print(f'    +{f["offset"]:3d}: {f["u32_be"]:12d}  (uint32 BE)')
                    else:
                        print(f'    +{f["offset"]:3d}: {f["hex"]}')

    if args.json_out:
        with open(args.json_out, 'w') as f:
            json.dump(records_out, f, indent=2, default=str)
        print(f'\nWrote {len(records_out)} records to {args.json_out}')


if __name__ == '__main__':
    main()
