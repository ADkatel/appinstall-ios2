"""iconfix.py - 修复 iOS 2 上因图标 PNG 格式导致的渲染问题。

背景：部分早期 App Store 包的图标是「CgBI + Adam7 隔行」PNG。iOS 2 的
SpringBoard 图标解码路径不处理 CgBI 里的隔行，画面会花掉。这里在打包前
把这类图标原地转成标准非隔行 RGBA PNG（像素不变，只换编码）。

只用标准库，因为发布包里的 python 是精简 embeddable 版，没有 Pillow。
"""
import os
import struct
import zlib

PNG_SIG = b"\x89PNG\r\n\x1a\n"
ADAM7 = [(0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
         (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)]


def _chunks(data):
    if data[:8] != PNG_SIG:
        return
    off = 8
    while off + 8 <= len(data):
        ln = struct.unpack(">I", data[off:off + 4])[0]
        typ = data[off + 4:off + 8]
        payload = data[off + 8:off + 8 + ln]
        if ln > len(data) - off - 12:
            return
        yield typ, payload
        off += 12 + ln
        if typ == b"IEND":
            return


def read_png(data):
    """返回 (w, h, depth, colortype, interlace, cgbi, idat)。"""
    w = h = depth = colortype = interlace = None
    cgbi = False
    idat = b""
    for typ, payload in _chunks(data):
        if typ == b"CgBI":
            cgbi = True
        elif typ == b"IHDR" and len(payload) >= 13:
            w, h, depth, colortype, cm, fm, interlace = struct.unpack(">IIBBBBB", payload)
        elif typ == b"IDAT":
            idat += payload
    return w, h, depth, colortype, interlace, cgbi, idat


def _unfilter(data, w, h, bpp=4):
    stride = w * bpp
    out = bytearray()
    prev = bytearray(stride)
    pos = 0
    for _ in range(h):
        if pos >= len(data):
            break
        f = data[pos]
        pos += 1
        line = bytearray(data[pos:pos + stride])
        pos += stride
        if len(line) < stride:
            line.extend(b"\0" * (stride - len(line)))
        if f == 1:
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif f == 4:
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                c = prev[i - bpp] if i >= bpp else 0
                bb = prev[i]
                p = a + bb - c
                pa, pb, pc = abs(p - a), abs(p - bb), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (bb if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        out += line
        prev = line
    return out


def decode_cgbi_rgba(data):
    """把 CgBI(8bit RGBA，任意隔行) 解成 RGBA 像素（未预乘处理）。

    返回 (w, h, bytes_rgba)。
    """
    w, h, depth, colortype, interlace, cgbi, idat = read_png(data)
    if not cgbi or depth != 8 or colortype != 6:
        return None
    raw = zlib.decompressobj(-15).decompress(idat)
    if interlace == 0:
        pix = _unfilter(raw, w, h)
    else:
        canvas = bytearray(w * h * 4)
        pos = 0
        for sx, sy, dx, dy in ADAM7:
            pw = (w - sx + dx - 1) // dx
            ph = (h - sy + dy - 1) // dy
            if pw <= 0 or ph <= 0:
                continue
            need = ph * (1 + pw * 4)
            chunk = raw[pos:pos + need]
            pos += need
            sub = _unfilter(chunk, pw, ph)
            for yy in range(ph):
                for xx in range(pw):
                    x = sx + xx * dx
                    y = sy + yy * dy
                    si = (yy * pw + xx) * 4
                    di = (y * w + x) * 4
                    canvas[di:di + 4] = sub[si:si + 4]
        pix = canvas
    # CgBI 是 BGRA 预乘；转成标准 RGBA（非预乘）
    out = bytearray(pix)
    for i in range(0, len(out), 4):
        b, g, r, a = out[i], out[i + 1], out[i + 2], out[i + 3]
        out[i] = r
        out[i + 1] = g
        out[i + 2] = b
        out[i + 3] = a
        if 0 < a < 255:
            out[i] = min(255, r * 255 // a)
            out[i + 1] = min(255, g * 255 // a)
            out[i + 2] = min(255, b * 255 // a)
    return w, h, bytes(out)


def encode_png_rgba(w, h, rgba):
    """标准 PNG：8bit RGBA，非隔行，filter=0。"""
    def chunk(typ, payload):
        return (struct.pack(">I", len(payload)) + typ + payload +
                struct.pack(">I", zlib.crc32(typ + payload) & 0xFFFFFFFF))

    rows = bytearray()
    stride = w * 4
    for y in range(h):
        rows.append(0)
        rows += rgba[y * stride:(y + 1) * stride]
    out = (PNG_SIG +
           chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(rows), 9)) +
           chunk(b"IEND", b""))
    return out


def fix_icon_file(path):
    """若 path 是 CgBI+隔行 PNG 则原地重写为标准非隔行 PNG。

    返回 True 表示已修改；False 表示无需处理或无法处理。
    """
    try:
        data = open(path, "rb").read()
    except OSError:
        return False
    try:
        w, h, depth, colortype, interlace, cgbi, _ = read_png(data)
    except Exception:
        return False
    if not cgbi or interlace != 1:
        return False
    decoded = decode_cgbi_rgba(data)
    if not decoded:
        return False
    w, h, rgba = decoded
    try:
        with open(path, "wb") as fh:
            fh.write(encode_png_rgba(w, h, rgba))
    except OSError:
        return False
    return True


def icon_path(app_dir, pl):
    """按 Info.plist 的 CFBundleIconFile 找图标文件；找不到再试常见名。"""
    candidates = []
    name = pl.get("CFBundleIconFile")
    if isinstance(name, str) and name.strip():
        candidates.append(name.strip())
        if not name.strip().lower().endswith(".png"):
            candidates.append(name.strip() + ".png")
    for n in ("Icon.png", "icon.png", "Icon-57.png", "Icon@2x.png"):
        if n not in candidates:
            candidates.append(n)
    for n in candidates:
        p = os.path.join(app_dir, n)
        if os.path.isfile(p):
            return p
    # 兜底：目录里任一 icon*.png
    try:
        for fn in os.listdir(app_dir):
            if fn.lower().startswith("icon") and fn.lower().endswith(".png"):
                return os.path.join(app_dir, fn)
    except OSError:
        pass
    return None


def fix_app_icon(app_dir, pl, verbose=True):
    """安装流程调用：修复 app 目录里的图标格式。返回 True 表示改过。"""
    p = icon_path(app_dir, pl)
    if not p:
        return False
    try:
        changed = fix_icon_file(p)
    except Exception:
        return False
    if changed and verbose:
        print("   图标格式：%s 是隔行 CgBI，已转为标准非隔行 PNG" % os.path.basename(p),
              flush=True)
    return changed
