"""Decompress a single record from an ESO DAT file and print its first N bytes as hex.
Usage: python3 -I decomp_one.py <dat_path> <offset> <csz> <usz> <compress_type> [nbytes]
Outputs hex of first nbytes of decompressed data to stdout, or 'ERROR: ...' on failure.
"""
import ctypes, struct, sys, zlib

def main():
    dat_path = sys.argv[1]
    offset = int(sys.argv[2])
    csz = int(sys.argv[3])
    usz = int(sys.argv[4])
    ct = int(sys.argv[5])
    nbytes = int(sys.argv[6]) if len(sys.argv) > 6 else 64

    with open(dat_path, 'rb') as f:
        f.seek(offset)
        raw = f.read(csz)

    if usz == csz and ct == 0:
        data = raw
    elif ct == 1 or (ct == 0 and len(raw) > 0 and raw[0] == 0x78):
        data = zlib.decompress(raw)
    else:
        # Oodle
        lib = ctypes.CDLL('/home/claude/vendor/oozlinux/libooz.so')
        lib.ooz_decompress.restype = ctypes.c_int
        lib.ooz_decompress.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]
        buf = ctypes.create_string_buffer(usz + 256)
        n = lib.ooz_decompress(raw, csz, buf, usz)
        if n != usz:
            print(f'ERROR: ooz returned {n}, expected {usz}')
            sys.exit(1)
        data = buf.raw[:usz]

    sys.stdout.write(data[:nbytes].hex())

if __name__ == '__main__':
    main()
