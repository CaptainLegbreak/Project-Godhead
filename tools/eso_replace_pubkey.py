#!/usr/bin/env python3
r"""eso_replace_pubkey.py -- point the client at OUR server-static pubkey (LOCAL/OFFLINE).

Make the client trust a server-static DH public key whose PRIVATE key our local server
holds, so the local server can complete the authenticated (non-ephemeral) handshake with
a client we own. Pure data write via the OS debug API -- no code patch, no injection.

How the current build stores it:
  The server-static public key is a cert-wrapped composite loaded at runtime from the
  client's archive VFS and populated on connect (it is absent before a lobby connection).
  It is not a flat buffer at a fixed offset, so the exact location of the 1024-bit value
  inside the composite is confirmed at runtime with `locate`; `write` installs ours there.

The alternative is a static archive repack (replace the resource's cert bytes with our
pubkey offline, via tools/mnf.py). This tool is the runtime path: it needs the client
running, but needs no archive/cert work.

Modes (default --keyfile = server/server_static_key.json, the SAME file the server uses):
  emit     create the shared server-static keypair if absent (else reuse it); print FakePubKey.
  locate   attach, follow the holder, and scan for the embedded pubkey (valid group element).
  write    attach and overwrite 128 bytes at <holder_ptr + offset> with our FakePubKey.

Usage (Windows, as Administrator, against your local-test client):
  python eso_replace_pubkey.py emit                      # create/show the shared keypair
  python eso_replace_pubkey.py locate                    # find the pubkey offset at runtime
  python eso_replace_pubkey.py write --offset 0x<found>  # (or --addr 0x<abs>) apply our pubkey
  # the server auto-creates the same server/server_static_key.json on first run, so you can
  # also just run the server once and then 'locate'/'write'.
"""
import argparse
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
# Resolve eso_crypto in BOTH the repo tree (tools/ + ../server/) and a FLAT device folder
# (everything in one dir, e.g. C:\Users\Capta\Desktop\eso_local\).
for _p in (_HERE, os.path.join(_HERE, "..", "server")):
    if os.path.exists(os.path.join(_p, "eso_crypto.py")):
        sys.path.insert(0, _p)
        break
import eso_crypto  # noqa: E402

HOLDER_PTR_RVA = 0x3b769b0     # .data pointer -> static-key composite (null-static target)
COMPOSITE_RVA  = 0x3b769c0     # composite base the handshake handler reads (+0x10..+0x90)
DEFAULT_PROC   = "eso64_local.exe"
# The ONE keypair shared with the server (eso_gameserver.py persists it next to eso_crypto).
# Co-locating with eso_crypto makes this correct in both the repo and the flat device layout.
SHARED_KEY = os.path.join(os.path.dirname(os.path.abspath(eso_crypto.__file__)),
                          "server_static_key.json")


# ---------- offline key material (shared with the server) ----------
def do_emit(args):
    # Reuse the server's keypair if it already exists (keeps client-patch and server in sync);
    # otherwise create it in the shared JSON file the server also reads.
    if os.path.exists(args.keyfile):
        priv, pub = _load_key(args.keyfile)
        print("[i] using existing shared keypair %s" % args.keyfile)
    else:
        priv, pub = eso_crypto.gen_server_static_keypair()
        os.makedirs(os.path.dirname(os.path.abspath(args.keyfile)), exist_ok=True)
        with open(args.keyfile, "w") as fh:
            json.dump({"priv": "%x" % priv, "pub": "%x" % pub,
                       "fakepubkey_128": pub.to_bytes(128, "big").hex()}, fh, indent=2)
        print("[+] wrote %s (key material; gitignored)" % args.keyfile)
    fixed, mini = eso_crypto.fake_pubkey_bytes(pub)
    print("[+] FakePubKey (128B fixed BE) -- write this into the client's StaticOtherPublicKey:")
    print("    " + fixed.hex())
    print("[i] the server loads the SAME file (server/server_static_key.json) as its static priv,")
    print("    so Shared_static matches on both sides. minimal-BE(Dump) len=%d" % len(mini))


def _load_key(path):
    """Accept the server's JSON keyfile or a simple priv=/pub= text file."""
    txt = open(path).read().strip()
    if txt.startswith("{"):
        d = json.loads(txt)
        priv = int(d["priv"], 16)
        pub = int(d.get("pub") or format(pow(eso_crypto.G, priv, eso_crypto.P), "x"), 16)
        return priv, pub
    priv = pub = None
    for line in txt.splitlines():
        line = line.strip()
        if line.startswith("priv="):
            priv = int(line[5:], 16)
        elif line.startswith("pub="):
            pub = int(line[4:], 16)
    if priv is None:
        sys.exit("no priv in keyfile; run the server once (creates server_static_key.json) or 'emit'")
    if pub is None:
        pub = pow(eso_crypto.G, priv, eso_crypto.P)
    return priv, pub


# ---------- runtime (Windows) ----------
def _win():
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class PROCESSENTRY32(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_void_p),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_char * 260)]

    class MODULEENTRY32(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("th32ModuleID", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("GlblcntUsage", wintypes.DWORD),
                    ("ProccntUsage", wintypes.DWORD), ("modBaseAddr", ctypes.POINTER(ctypes.c_byte)),
                    ("modBaseSize", wintypes.DWORD), ("hModule", wintypes.HMODULE),
                    ("szModule", ctypes.c_char * 256), ("szExePath", ctypes.c_char * 260)]
    return ctypes, wintypes, k32, PROCESSENTRY32, MODULEENTRY32


def _attach(proc, wait_secs=0):
    """Find proc (optionally waiting up to wait_secs), resolve its module base, open it for
    RW. Exits with a clear ADMIN message if OpenProcess is denied."""
    import time
    ctypes, wintypes, k32, PE32, ME32 = _win()
    want = proc.lower().encode()
    pid = None
    deadline = time.time() + wait_secs
    while True:
        snap = k32.CreateToolhelp32Snapshot(0x2, 0)
        e = PE32(); e.dwSize = ctypes.sizeof(e)
        ok = k32.Process32First(snap, ctypes.byref(e))
        while ok:
            if e.szExeFile.lower() == want:
                pid = e.th32ProcessID; break
            ok = k32.Process32Next(snap, ctypes.byref(e))
        k32.CloseHandle(snap)
        if pid is not None or time.time() >= deadline:
            break
        time.sleep(0.3)
    if pid is None:
        sys.exit("process %s not found (start the local-test client first)" % proc)
    base = None
    for _ in range(80):                      # module list can lag a fresh process
        snap = k32.CreateToolhelp32Snapshot(0x8 | 0x10, pid)
        m = ME32(); m.dwSize = ctypes.sizeof(m)
        ok = k32.Module32First(snap, ctypes.byref(m))
        while ok:
            if m.szModule.lower() == want:
                base = ctypes.cast(m.modBaseAddr, ctypes.c_void_p).value; break
            ok = k32.Module32Next(snap, ctypes.byref(m))
        k32.CloseHandle(snap)
        if base is not None:
            break
        time.sleep(0.1)
    h = k32.OpenProcess(0x10 | 0x20 | 0x8 | 0x400, False, pid)
    if not h:
        sys.exit("OpenProcess failed: %d — run this window AS ADMINISTRATOR "
                 "(ReadProcessMemory/WriteProcessMemory require it)." % ctypes.get_last_error())
    return ctypes, k32, h, base, pid


def _rpm(ctypes, k32, h, addr, n):
    buf = (ctypes.c_byte * n)(); got = ctypes.c_size_t()
    if not k32.ReadProcessMemory(h, ctypes.c_void_p(addr), buf, n, ctypes.byref(got)):
        return None
    return bytes(buf[:got.value])


def _wpm(ctypes, k32, h, addr, data):
    buf = (ctypes.c_byte * len(data)).from_buffer_copy(data); wrote = ctypes.c_size_t()
    ok = k32.WriteProcessMemory(h, ctypes.c_void_p(addr), buf, len(data), ctypes.byref(wrote))
    return bool(ok) and wrote.value == len(data)


def _find_candidates(ctypes, k32, h, base):
    """Scan the static-key holder/composite (and one level of its pointers) for 128-byte values
    that are valid RFC-5114 group elements (1 < x < p, ~full width) and are NOT the group
    constants g/p/q. The embedded server-static pubkey Integer is such a value.
    Returns (holder_ptr, composite_ptr, [(abs_addr, first16hex), ...])."""
    P, G, Q = eso_crypto.P, eso_crypto.G, eso_crypto.Q
    skip = {G, P, Q}
    ptr = _rpm(ctypes, k32, h, base + HOLDER_PTR_RVA, 8)
    comp = _rpm(ctypes, k32, h, base + COMPOSITE_RVA, 8)
    holder = int.from_bytes(ptr, "little") if ptr else 0
    comp_v = int.from_bytes(comp, "little") if comp else 0
    roots = [v for v in (holder, comp_v) if v]
    found, addrs, seen = [], set(), set()
    for _ in range(2):                       # composite + one level of embedded pointers
        nxt = []
        for r in roots:
            if r in seen or r < 0x10000:
                continue
            seen.add(r)
            region = _rpm(ctypes, k32, h, r, 0x400)
            if not region:
                continue
            for off in range(0, len(region) - 128):
                x = int.from_bytes(region[off:off + 128], "big")
                if 1 < x < P and (x.bit_length() + 7) // 8 >= 120 and x not in skip:
                    a = r + off
                    if a not in addrs:
                        addrs.add(a); found.append((a, region[off:off + 16].hex()))
            for off in range(0, len(region) - 8, 8):
                p = int.from_bytes(region[off:off + 8], "little")
                if base + 0x4000000 < p < 0x7fffffffffff:
                    nxt.append(p)
        roots = nxt
    return holder, comp_v, found


def do_locate(args):
    if sys.platform != "win32":
        sys.exit("run on Windows against the running client")
    ctypes, k32, h, base, pid = _attach(args.proc)
    print("[*] pid %d base %#x" % (pid, base))
    holder, comp_v, cands = _find_candidates(ctypes, k32, h, base)
    print("[*] [0x3b769b0] holder ptr = %#x   [0x3b769c0] composite = %#x" % (holder, comp_v))
    if holder == 0 and comp_v == 0:
        print("[!] static key not loaded yet -- reach the lobby/character-select first, then re-run.")
    elif not cands:
        print("[!] no 128-byte group-element candidate found in the holder region.")
    else:
        for a, h16 in cands:
            print("[+] candidate pubkey @ %#x : %s..." % (a, h16))
        print("[i] 'write --addr 0x<candidate>' applies our FakePubKey there; 'watch' auto-applies.")
    k32.CloseHandle(h)


def do_write(args):
    if sys.platform != "win32":
        sys.exit("run on Windows against the running client")
    priv, pub = _load_key(args.keyfile)
    fixed, _ = eso_crypto.fake_pubkey_bytes(pub)
    ctypes, k32, h, base, pid = _attach(args.proc)
    if args.addr is not None:
        target = args.addr
    else:
        ptr = _rpm(ctypes, k32, h, base + HOLDER_PTR_RVA, 8)
        holder = int.from_bytes(ptr, "little") if ptr else 0
        if not holder:
            sys.exit("holder is null; reach the lobby first or pass --addr")
        if args.offset is None:
            sys.exit("pass --offset (from 'locate') or an absolute --addr")
        target = holder + args.offset
    if _wpm(ctypes, k32, h, target, fixed):
        print("[+] wrote 128-byte FakePubKey at %#x" % target)
    else:
        sys.exit("WriteProcessMemory failed: %d (run as Administrator)" % ctypes.get_last_error())
    print("[i] server uses the same keypair (server_static_key.json) so Shared_static matches.")
    k32.CloseHandle(h)


def do_watch(args):
    """AUTO-PATCH (no manual mid-run steps): wait for the client, and the moment the static-key
    composite is populated, write our FakePubKey into every group-element candidate (excl.
    g/p/q) and KEEP re-asserting the write for a generous window, to win the race if the client
    (re)populates the composite just before the handshake connect. Admin required."""
    if sys.platform != "win32":
        sys.exit("run on Windows against the running client")
    import time
    priv, pub = _load_key(args.keyfile)
    fixed, _ = eso_crypto.fake_pubkey_bytes(pub)
    print("[*] watch: waiting for %s (up to %ds)..." % (args.proc, args.wait))
    ctypes, k32, h, base, pid = _attach(args.proc, wait_secs=args.wait)
    print("[*] attached pid %d base %#x; FakePubKey %s..." % (pid, base, fixed[:8].hex()))
    print("[*] re-assert for %.1fs @ %dms after first write (tune --seconds/--interval if the "
          "race is lost)" % (args.seconds, int(args.interval * 1000)))
    targets, first_write = set(), None
    end = time.time() + args.wait + args.seconds + 120     # overall safety cap
    try:
        while time.time() < end:
            _, _, cands = _find_candidates(ctypes, k32, h, base)
            for a, h16 in cands:
                if a not in targets:
                    targets.add(a)
                    print("[+] candidate @ %#x (%s...) -> writing FakePubKey" % (a, h16))
            wrote_any = any(_wpm(ctypes, k32, h, a, fixed) for a in list(targets))
            if wrote_any and first_write is None:
                first_write = time.time()
                print("[+] first write done; holding for %.1fs" % args.seconds)
                if len(targets) > 1:
                    print("[!] %d candidates found; writing ALL (excl. g/p/q). If the client "
                          "crashes/rejects, run 'locate' and 'write --addr' on the real one."
                          % len(targets))
            if first_write and time.time() - first_write > args.seconds:
                break
            time.sleep(args.interval)
    except KeyboardInterrupt:
        pass
    finally:
        k32.CloseHandle(h)
    print("[*] watch done — held FakePubKey on %d address(es)." % len(targets) if first_write
          else "[!] watch exited WITHOUT patching (composite never populated, or not admin).")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("emit", "locate", "write", "watch"):
        sp = sub.add_parser(name)
        sp.add_argument("--keyfile", default=SHARED_KEY,
                        help="shared server/client keypair (default: server/server_static_key.json)")
        sp.add_argument("--proc", default=DEFAULT_PROC)
        if name == "write":
            sp.add_argument("--offset", type=lambda x: int(x, 0), default=None,
                            help="byte offset of the pubkey within the holder object (from 'locate')")
            sp.add_argument("--addr", type=lambda x: int(x, 0), default=None,
                            help="absolute address to write (overrides holder+offset)")
        if name == "watch":
            sp.add_argument("--wait", type=float, default=180.0,
                            help="seconds to wait for the client process (default 180)")
            sp.add_argument("--seconds", type=float, default=20.0,
                            help="re-assert window after the first write — keep GENEROUS to win "
                                 "the pre-connect race (default 20)")
            sp.add_argument("--interval", type=float, default=0.2,
                            help="re-assert/scan interval in seconds (default 0.2)")
    args = ap.parse_args()
    {"emit": do_emit, "locate": do_locate, "write": do_write, "watch": do_watch}[args.cmd](args)


if __name__ == "__main__":
    main()
