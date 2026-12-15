import struct, sys, os, hashlib

MH_MAGIC = 0xfeedface
LC_CODE_SIGNATURE = 0x1d
CSMAGIC_EMBEDDED_SIGNATURE = 0xfade0cc0
CSMAGIC_CODEDIRECTORY = 0xfade0c02
CSMAGIC_REQUIREMENTS = 0xfade0c01
PAGE = 4096
CD_VERSION = 0x20001


def align(v, a=4):
    return (v + a - 1) & ~(a - 1)


def sha1(b):
    return hashlib.sha1(b).digest()


def build_requirements():
    return struct.pack('>III', CSMAGIC_REQUIREMENTS, 12, 0)


def _cd(code, ident, slots, code_limit=None):
    code_limit = code_limit if code_limit else len(code)
    n_code = (code_limit + PAGE - 1) // PAGE
    ident_b = ident.encode() + b'\0'
    ident_off = 44
    special_off = ident_off + len(ident_b)
    hash_off = special_off + len(slots) * 20
    out = bytearray()
    out += struct.pack('>IIIIIIIII', CSMAGIC_CODEDIRECTORY, 0, CD_VERSION, 0x0,
                       0, ident_off, len(slots), n_code, code_limit)
    out += struct.pack('>BBBB', 20, 1, 0, 12)
    out += struct.pack('>I', 0)
    out += ident_b
    out = out.ljust(special_off, b'\0')
    for h in slots:
        out += h
    out = out.ljust(hash_off, b'\0')
    for i in range(n_code):
        out += sha1(code[i * PAGE:(i + 1) * PAGE])
    struct.pack_into('>I', out, 4, len(out))
    struct.pack_into('>I', out, 16, hash_off)
    return bytes(out)


def _superblob(blobs):
    count = len(blobs)
    hdr_len = 12 + 8 * count
    index = b''
    body = b''
    for t, b in blobs:
        index += struct.pack('>II', t, hdr_len + len(body))
        body += b
    return struct.pack('>III', CSMAGIC_EMBEDDED_SIGNATURE, hdr_len + len(body), count) + index + body


def _find_cs(d):
    ncmds = struct.unpack('<I', d[16:20])[0]
    off = 28
    for _ in range(ncmds):
        cmd, sz = struct.unpack('<II', d[off:off + 8])
        if cmd == LC_CODE_SIGNATURE:
            return off, struct.unpack('<I', d[off + 8:off + 12])[0]
        off += sz
    return None, None


def sign(path, ident=None, info_plist=b''):
    """Simple signing for plain tools: 2 special slots (requirements, info plist)."""
    d = bytearray(open(path, 'rb').read())
    orig_len = len(d)
    if struct.unpack('<I', d[:4])[0] != MH_MAGIC:
        raise SystemExit('not a thin 32-bit little-endian Mach-O')
    cs_pos, cs_off = _find_cs(d)
    if cs_off is None:
        raise SystemExit('no LC_CODE_SIGNATURE')
    if ident is None:
        ident = os.path.splitext(os.path.basename(path))[0]
    code = bytearray(d[:cs_off])
    req = build_requirements()
    info_hash = sha1(info_plist) if info_plist else b'\0' * 20
    # file order: slot -2 then slot -1
    slots = [sha1(req), info_hash]
    blob = _superblob([(0, _cd(bytes(code), ident, slots)), (2, req)])
    ds = align(len(blob), 16)
    struct.pack_into('<II', code, cs_pos + 8, cs_off, ds)
    blob = _superblob([(0, _cd(bytes(code), ident, slots)), (2, req)])
    ds = align(len(blob), 16)
    out = bytearray(code) + blob
    out += b'\0' * (align(len(out), 16) - len(out))
    if len(out) < orig_len:
        out += b'\0' * (orig_len - len(out))
    struct.pack_into('<II', out, cs_pos + 8, cs_off, ds)
    open(path, 'wb').write(out)
    print('signed %s ident=%s codeLimit=%d blob=%d total=%d' %
          (path, ident, cs_off, len(blob), len(out)))


def sign_app(path, ident, info_plist, ent_blob, req_blob):
    """App signing: 5 special slots (info, requirements, resources, empty, entitlements)."""
    d = bytearray(open(path, 'rb').read())
    orig_len = len(d)
    if struct.unpack('<I', d[:4])[0] != MH_MAGIC:
        raise SystemExit('not a thin 32-bit little-endian Mach-O')
    cs_pos, cs_off = _find_cs(d)
    if cs_off is None:
        raise SystemExit('no LC_CODE_SIGNATURE')
    # align the signature start to a page boundary so that every hashed page is
    # a full page and the blob never overlaps the last hashed page
    limit = (cs_off + PAGE - 1) // PAGE * PAGE
    code = bytearray(d[:cs_off]) + b'\0' * (limit - cs_off)
    zero = b'\0' * 20
    has_ent = ent_blob is not None
    # Special slots are stored from -5 to -1 immediately before hashOffset.
    slots = [sha1(ent_blob) if has_ent else zero, zero, zero, sha1(req_blob), sha1(info_plist)]
    blobs_tail = [(2, req_blob)] + ([(5, ent_blob)] if has_ent else [])

    def make():
        return _superblob([(0, _cd(bytes(code), ident, slots, limit))] + blobs_tail)

    blob = make()
    ds = align(len(blob), 16)
    struct.pack_into('<II', code, cs_pos + 8, limit, ds)
    blob = make()
    ds = align(len(blob), 16)
    out = bytearray(code) + blob
    out += b'\0' * (align(len(out), 16) - len(out))
    if len(out) < orig_len:
        out += b'\0' * (orig_len - len(out))
    struct.pack_into('<II', out, cs_pos + 8, limit, ds)
    open(path, 'wb').write(out)
    print('signed-app %s ident=%s nSpecial=%d ent=%s blob=%d total=%d' %
          (path, ident, len(slots), has_ent, len(blob), len(out)))


if __name__ == '__main__':
    info = open(sys.argv[3], 'rb').read() if len(sys.argv) > 3 else b''
    sign(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None, info)
