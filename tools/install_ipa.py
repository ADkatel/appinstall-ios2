def _learn_hostkey_of(conn, text):
    import re as _re
    m = _re.search(r"(SHA256:[A-Za-z0-9+/=]+)", text or "")
    if m:
        conn.hostkey = m.group(1)
        try:
            open(HOSTKEY_FILE, "w").write(conn.hostkey)
        except Exception:
            pass
        return True
    return False

"""install_ipa.py - install / uninstall iOS apps on a jailbroken iOS 2.x device.

Apps are installed as real dpkg packages (name = "app-" + bundle id), so they can be
removed with dpkg / Cydia like any other package.

Usage:
  python install_ipa.py <file.ipa|App.app>   [--local-port 2223] [--password alpine]
  python install_ipa.py --list               [--local-port 2223]
  python install_ipa.py --uninstall <package> [--local-port 2223]
"""
import argparse
import hashlib
import io
import os
import plistlib
import shlex
import uuid
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass
import ldid_lite as L

CREATE_NO_WINDOW = 0x08000000
SUBPROC_FLAGS = CREATE_NO_WINDOW if os.name == "nt" else 0

FORCE_COMPAT = False   # --force-compat：忽略 MinimumOSVersion 检查

INIT_REV = 2   # 初始化流程版本：改动初始化/安装层时 +1，旧缓存自动失效

# 本工具只针对 iOS 2 世代的四款设备；其它机型连接上不做任何处理
SUPPORTED_MODELS = ("iPod1,1", "iPod2,1", "iPhone1,1", "iPhone1,2")

PREFIX = "app-"
HERE = os.path.dirname(os.path.abspath(__file__))
HOSTKEY_FILE = os.path.join(HERE, "hostkey.txt")


def _tool(name):
    local = os.path.join(HERE, name)
    if os.path.exists(local):
        return local
    # 找不到就交给系统 PATH（把 plink.exe / pscp.exe 放进 tools/ 或 PATH 均可）
    return name


PLINK = _tool("plink.exe")
PSCP = _tool("pscp.exe")


class ConnError(RuntimeError):
    """SSH/SCP 传输层失败"""


class Conn:
    def __init__(self, port, password, serial=None):
        self.port = str(port)
        self.pw = password
        self.serial = serial
        self.hostkey = ""
        self.progress = None      # 上传进度回调：func(percent)
        if os.path.exists(HOSTKEY_FILE):
            try:
                self.hostkey = open(HOSTKEY_FILE).read().strip()
            except Exception:
                pass

    def _base(self, tool):
        args = [tool, "-P", self.port, "-l", "root", "-pw", self.pw, "-batch"]
        if self.hostkey:
            args += ["-hostkey", self.hostkey]
        return args

    def _learn(self, text):
        m = re.search(r"(SHA256:[A-Za-z0-9+/=]+)", text or "")
        if m:
            self.hostkey = m.group(1)
            try:
                open(HOSTKEY_FILE, "w").write(self.hostkey)
            except Exception:
                pass
            return True
        return False

    def sh(self, cmd):
        r = subprocess.run(self._base(PLINK) + ["127.0.0.1", cmd], capture_output=True, creationflags=SUBPROC_FLAGS)
        out = _dec(r.stdout) + _dec(r.stderr)
        # 换设备后缓存的 hostkey 会不匹配：清掉重学一次
        if "Host key not in manually configured list" in out:
            self.hostkey = ""
            try:
                if os.path.exists(HOSTKEY_FILE):
                    os.remove(HOSTKEY_FILE)
            except Exception:
                pass
            r = subprocess.run(self._base(PLINK) + ["127.0.0.1", cmd], capture_output=True, creationflags=SUBPROC_FLAGS)
            out = _dec(r.stdout) + _dec(r.stderr)
            if _learn_hostkey_of(self, out):
                r = subprocess.run(self._base(PLINK) + ["127.0.0.1", cmd], capture_output=True, creationflags=SUBPROC_FLAGS)
                out = _dec(r.stdout) + _dec(r.stderr)
        elif r.returncode != 0 and "host key" in out.lower() and self._learn(out):
            r = subprocess.run(self._base(PLINK) + ["127.0.0.1", cmd], capture_output=True, creationflags=SUBPROC_FLAGS)
            out = _dec(r.stdout) + _dec(r.stderr)
        # 传输层失败必须显式报错，不能让上层当成功
        for bad in ("FATAL ERROR", "Connection refused", "Connection timed out",
                    "Network error", "Connection aborted"):
            if bad in out:
                raise ConnError(out.strip())
        return r.returncode, out



    def put(self, local, remote, on_progress=None, chunk=262144):
        """通过 SSH 通道写文件，自己控制分块以便回报进度。

        pscp 的进度只在终端里显示，重定向到管道时就消失，所以这里直接
        用 plink 的 stdin 推流：速度与 scp 同级，进度由已发送字节数得出。
        """
        size = os.path.getsize(local)
        cmd = "cat > '%s'" % remote
        proc = subprocess.Popen(self._base(PLINK) + ["127.0.0.1", cmd],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, creationflags=SUBPROC_FLAGS)
        sent = 0
        last = -1
        with open(local, "rb") as fh:
            while True:
                block = fh.read(chunk)
                if not block:
                    break
                try:
                    proc.stdin.write(block)
                except Exception as exc:
                    raise ConnError("上传中断：%s" % exc)
                sent += len(block)
                if on_progress and size:
                    pct = int(sent * 100 / size)
                    if pct != last:
                        last = pct
                        on_progress(pct)
        proc.stdin.close()
        proc.wait()
        if proc.returncode != 0:
            err = _dec(proc.stderr.read() if proc.stderr else b"")
            raise ConnError(err.strip() or "上传失败")

    def scp(self, local, remote, recursive=False):
        args = self._base(PSCP)
        if recursive:
            args.append("-r")
        args += [local, "root@127.0.0.1:" + remote]
        if self.progress:
            return self._scp_with_progress(args, local, remote, recursive)
        r = subprocess.run(args, capture_output=True, creationflags=SUBPROC_FLAGS)
        out = _dec(r.stdout) + _dec(r.stderr)
        if r.returncode != 0 and "host key" in out.lower() and self._learn(out):
            args = self._base(PSCP)
            if recursive:
                args.append("-r")
            args += [local, "root@127.0.0.1:" + remote]
            subprocess.run(args, check=True, capture_output=True, creationflags=SUBPROC_FLAGS)

    def _scp_with_progress(self, args, local, remote, recursive=False):
        """流式读取 pscp 的进度输出，回调 self.progress(百分比)。

        pscp 用 \\r 刷新同一行，这里按 \\r 和 \\n 切分，只取百分比，不额外占用带宽。
        """
        proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                creationflags=SUBPROC_FLAGS)
        buf = b""
        last = -1
        while True:
            chunk = proc.stderr.read(256)
            if not chunk:
                break
            buf += chunk
            while b"\r" in buf or b"\n" in buf:
                sep = b"\r" if (b"\r" in buf and (b"\n" not in buf or
                                                  buf.index(b"\r") < buf.index(b"\n"))) else b"\n"
                line, buf = buf.split(sep, 1)
                text = line.decode("utf-8", "replace")
                m = re.search(r"(\d{1,3})%", text)
                if m:
                    pct = int(m.group(1))
                    if pct != last:
                        last = pct
                        self.progress(pct)
        proc.wait()
        out_bytes = proc.stdout.read() if proc.stdout else b""
        err = _dec(out_bytes) + _dec(buf)
        if proc.returncode != 0:
            if "host key" in err.lower() and self._learn(err):
                args2 = list(args)
                idx = args2.index("-batch")
                args2[idx + 1:idx + 1] = ["-hostkey", self.hostkey]
                subprocess.run(args2, capture_output=True, creationflags=SUBPROC_FLAGS)
                return
            raise ConnError(err.strip() or "scp 失败")


def _dec(b):
    if not b:
        return ""
    for enc in ("utf-8", "gbk"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", "replace")


# ------------------------------------------------------------------ ipa / mach-o

def extract(src, workdir):
    if src.lower().endswith(".app"):
        dst = os.path.join(workdir, os.path.basename(src))
        shutil.copytree(src, dst)
        return dst
    root = os.path.abspath(workdir)
    with zipfile.ZipFile(src) as z:
        for member in z.infolist():
            target = os.path.abspath(os.path.join(root, member.filename))
            # 防止 ../ 路径穿越写出工作目录（恶意 ipa）
            if not target.startswith(root + os.sep) and target != root:
                raise SystemExit("ipa 内含非法路径：%s" % member.filename)
        z.extractall(workdir)
    payload = os.path.join(workdir, "Payload")
    if not os.path.isdir(payload):
        raise SystemExit("ipa 里没有 Payload 目录")
    apps = [d for d in os.listdir(payload) if d.endswith(".app")]
    if not apps:
        raise SystemExit("Payload 里没有 .app")
    return os.path.join(payload, apps[0])


def signature_blobs(path):
    d = open(path, "rb").read()
    magic = struct.unpack("<I", d[:4])[0]
    if magic in (0xcafebabe, 0xbebafeca):
        raise SystemExit("这是 fat（多架构）Mach-O，本工具只处理 armv6 thin 二进制：%s" % path)
    if magic in (0xfeedfacf, 0xcffaedfe):
        raise SystemExit("这是 64 位 Mach-O，iOS 2.x 跑不了这种二进制：%s" % path)
    ncmds = struct.unpack("<I", d[16:20])[0]
    off = 28
    cs_off = cs_size = None
    for _ in range(ncmds):
        cmd, sz = struct.unpack("<II", d[off:off + 8])
        if cmd == 0x1d:
            cs_off, cs_size = struct.unpack("<II", d[off + 8:off + 16])
        off += sz
    out = {}
    if cs_off is None:
        return out
    sb = d[cs_off:cs_off + cs_size]
    _, _, count = struct.unpack(">III", sb[:12])
    for i in range(count):
        t, o = struct.unpack(">II", sb[12 + 8 * i:20 + 8 * i])
        _, l2 = struct.unpack(">II", sb[o:o + 8])
        out[t] = sb[o:o + l2]
    return out


# ------------------------------------------------------------------ deb helpers

def _ar(name, payload):
    hdr = "%-16s%-12s%-6s%-6s%-8s%-10s`\n" % (name, str(int(time.time())), "0", "0", "100644",
                                               str(len(payload)))
    out = io.BytesIO()
    out.write(hdr.encode())
    out.write(payload)
    if len(payload) % 2:
        out.write(b"\n")
    return out.getvalue()


def _tar_dir(root):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", format=tarfile.GNU_FORMAT) as t:
        for r, ds, fs in os.walk(root):
            for d in ds:
                p = os.path.join(r, d)
                rel = "./" + os.path.relpath(p, root).replace("\\", "/") + "/"
                ti = tarfile.TarInfo(rel)
                ti.type = tarfile.DIRTYPE
                ti.mode = 0o755
                ti.uid = ti.gid = 0
                ti.uname = ti.gname = "root"
                ti.mtime = int(time.time())
                t.addfile(ti)
        for r, ds, fs in os.walk(root):
            for f in fs:
                p = os.path.join(r, f)
                rel = "./" + os.path.relpath(p, root).replace("\\", "/")
                ti = t.gettarinfo(p, rel)
                ti.mode = os.stat(p).st_mode & 0o777
                ti.uid = ti.gid = 0
                ti.uname = ti.gname = "root"
                ti.mtime = int(time.time())
                with open(p, "rb") as fh:
                    t.addfile(ti, fh)
    return buf.getvalue()


def _ctrl_tar(control, postinst=None, postrm=None):
    buf = io.BytesIO()
    items = [("./control", control.encode(), 0o644)]
    if postinst:
        items.append(("./postinst", postinst.encode(), 0o755))
    if postrm:
        items.append(("./postrm", postrm.encode(), 0o755))
    with tarfile.open(fileobj=buf, mode="w:gz", format=tarfile.GNU_FORMAT) as t:
        for name, d, mode in items:
            ti = tarfile.TarInfo(name)
            ti.size = len(d)
            ti.mode = mode
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = "root"
            ti.mtime = int(time.time())
            t.addfile(ti, io.BytesIO(d))
    return buf.getvalue()


def build_deb(app_dir, bundle_id, display_name, version, out_path, exe_name=None):
    stage = tempfile.mkdtemp(prefix="deb_")
    # 应用本体放 /private/var 大分区（8GB 机型这里 7GB 空），不放 500MB 的
    # 系统分区 /。目录不选 /var/mobile/Applications：SpringBoard 会把它当成
    # User 应用再注册一遍，导致同一个 bundle id 在 System/User 里出现两条。
    # 由 postinst 在 /Applications 建软链指回来，SpringBoard 照旧只从那里扫。
    apps_dir = os.path.join(stage, "private", "var", "mobile", "AppData", bundle_id)
    os.makedirs(apps_dir, exist_ok=True)
    target = os.path.join(apps_dir, os.path.basename(app_dir))
    shutil.copytree(app_dir, target)
    # Documents/Library/tmp 属于应用数据，由 postinst 建成指向 /var/mobile/AppData 的软链。
    # 打进包里会让 dpkg 用真实目录覆盖软链，既破坏存档隔离，也可能导致升级失败。
    for d in ("Documents", "Library", "tmp"):
        p = os.path.join(target, d)
        if os.path.isdir(p) and not os.path.islink(p):
            shutil.rmtree(p, ignore_errors=True)
    # normalise modes: executable 755, everything else 644, dirs 755
    for r, ds, fs in os.walk(target):
        try:
            os.chmod(r, 0o755)
        except Exception:
            pass
        for f in fs:
            fp = os.path.join(r, f)
            try:
                os.chmod(fp, 0o755 if (exe_name and f == exe_name) else 0o644)
            except Exception:
                pass
    total = sum(os.path.getsize(os.path.join(r, f)) for r, ds, fs in os.walk(target) for f in fs)
    pkg_name = (PREFIX + bundle_id).lower()
    safe_version = re.sub(r"[^0-9A-Za-z.+~:-]", ".", str(version)).strip(".") or "1.0"
    control = (
        "Package: %s\nName: %s\nVersion: %s-1\nArchitecture: iphoneos-arm\n"
        "Section: Applications\nPriority: optional\nDepends: firmware\n"
        "Installed-Size: %d\nMaintainer: AppSync iOS2\n"
        "Description: %s (installed by AppSync iOS2)\n"
    ) % (pkg_name, display_name, safe_version, max(1, total // 1024), display_name)
    app_base = os.path.basename(app_dir)
    data_dir = "/private/var/mobile/AppData/%s" % bundle_id
    app_path = "/private/var/mobile/AppData/%s/%s" % (bundle_id, app_base)
    postinst = f"""#!/bin/sh
set -e
APP={shlex.quote(app_path)}
DATA={shlex.quote(data_dir)}
mkdir -p "$DATA/Documents" "$DATA/Library" "$DATA/tmp"
chmod 755 "$DATA" "$DATA/Documents" "$DATA/Library" "$DATA/tmp"
chmod 755 "$APP" "$APP"/{shlex.quote(exe_name or '')}
for d in Documents Library tmp; do
    src="$APP/$d"
    dst="$DATA/$d"
    if [ -L "$src" ]; then
        if ! [ "$src" -ef "$dst" ]; then
            echo "Unexpected link: $src" >&2
            exit 1
        fi
    elif [ -d "$src" ]; then
        backup="$APP/.$d.before-appsync"
        if [ -e "$backup" ] || [ -L "$backup" ]; then
            echo "Existing backup: $backup" >&2
            exit 1
        fi
        existing=$(ls -A "$dst")
        incoming=$(ls -A "$src")
        if [ -n "$existing" ] && [ -n "$incoming" ]; then
            echo "Save conflict: $src and $dst" >&2
            exit 1
        fi
        cp -a "$src/." "$dst/"
        mv "$src" "$backup"
        if ! ln -s "$dst" "$src"; then
            mv "$backup" "$src"
            exit 1
        fi
    else
        ln -s "$dst" "$src"
    fi
    test -d "$src"
    chown -h mobile:mobile "$src"
done
chown mobile:mobile "$(dirname "$APP")"
chown -R mobile:mobile "$DATA" "$APP"
LINK={shlex.quote('/Applications/' + app_base)}
# SpringBoard 照旧从 /Applications 扫描：这里放一个指向大分区实体的软链
if [ -L "$LINK" ]; then
    rm -f "$LINK"
elif [ -e "$LINK" ]; then
    rm -rf "$LINK"
fi
ln -s "$APP" "$LINK"
chown -h mobile:mobile "$LINK"
"""
    postrm = f"""#!/bin/sh
LINK={shlex.quote('/Applications/' + app_base)}
if [ -L "$LINK" ]; then
    rm -f "$LINK"
fi
exit 0
"""
    with open(out_path, "wb") as f:
        f.write(b"!<arch>\n")
        f.write(_ar("debian-binary", b"2.0\n"))
        f.write(_ar("control.tar.gz", _ctrl_tar(control, postinst, postrm)))
        f.write(_ar("data.tar.gz", _tar_dir(stage)))
    shutil.rmtree(stage, ignore_errors=True)
    return out_path


# ------------------------------------------------------------------ commands

def normalise_entitlements(ent_blob, bundle_id):
    """Return an entitlements blob that an ad-hoc signature can satisfy.

    App Store binaries carry identifiers like "<TEAMID>.<bundle id>" and capability
    entitlements (push, iCloud, private APIs) that require an Apple-issued
    certificate chain. With an ad-hoc signature the kernel kills the process, so:

      * every "TEAMID.something" string is rewritten without the team prefix
      * application-identifier is forced to the plain bundle id
      * capability / private entitlements are dropped
    """
    import re
    CSMAGIC_ENTITLEMENTS = 0xfade7171
    TEAM = re.compile(r"^[A-Z0-9]{10}\.(.+)$")

    plist = {}
    if ent_blob:
        body = ent_blob[8:] if struct.unpack(">I", ent_blob[:4])[0] == CSMAGIC_ENTITLEMENTS else ent_blob
        try:
            plist = plistlib.loads(body)
        except Exception:
            plist = {}
        if not isinstance(plist, dict):
            plist = {}

    def fix(value):
        if isinstance(value, str):
            m = TEAM.match(value)
            return m.group(1) if m else value
        if isinstance(value, list):
            return [fix(v) for v in value]
        if isinstance(value, dict):
            return {k: fix(v) for k, v in value.items()}
        return value

    drop_exact = {
        "com.apple.developer.team-identifier",
        "aps-environment",
        "dynamic-codesigning",
        "com.apple.developer.default-data-protection",
    }
    drop_prefix = (
        "com.apple.developer.ubiquity",
        "com.apple.private.",
        "com.apple.developer.icloud",
        "com.apple.developer.associated-domains",
        "com.apple.developer.in-app-payments",
        "com.apple.developer.networking.",
    )

    cleaned = {}
    for key, value in plist.items():
        if key in drop_exact or key.startswith(drop_prefix):
            continue
        cleaned[key] = fix(value)
    cleaned["application-identifier"] = bundle_id

    body = plistlib.dumps(cleaned, fmt=plistlib.FMT_XML)
    return struct.pack(">II", CSMAGIC_ENTITLEMENTS, len(body) + 8) + body


# 设备初始化状态放在用户目录，而不是发布包内：升级/覆盖 tools 目录不会丢记录。
def _state_dir():
    """状态文件放在"当前运行目录"的根下，而不是用户目录或包内 tools 目录：

    - 不放在 tools\ 里：升级/覆盖 tools 不会丢掉记录；
    - 不放在 %APPDATA%：不同副本/不同电脑之间互不干扰；
    - 打包时排除该文件，zip 里是干净的原版。
    """
    d = os.path.dirname(HERE) if os.path.basename(HERE).lower() == "tools" else HERE
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return d


STATE_FILE = os.path.join(_state_dir(), "state.json")
LEGACY_STATE_FILE = os.path.join(HERE, "state.json")
OLD_APPDATA_STATE = os.path.join(os.environ.get("APPDATA") or "", "AppSync_iOS2", "state.json")


def _state_load():
    """读取状态：优先运行目录；否则尝试旧位置（tools 内、%APPDATA%）并迁移过来。"""
    import json
    for path in (STATE_FILE, LEGACY_STATE_FILE, OLD_APPDATA_STATE):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                if path != STATE_FILE and data:
                    _state_save(data)          # 迁移到运行目录
                return data
        except Exception:
            continue
    return {}


def _state_save(data):
    try:
        import json
        with open(STATE_FILE, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _state_get(serial, key, default=None):
    return _state_load().get(serial, {}).get(key, default)


def _state_set(serial, **kw):
    if not serial:
        return
    data = _state_load()
    entry = data.get(serial, {})
    entry.update(kw)
    if kw.get("initialized"):
        entry.setdefault("ts", time.strftime("%Y-%m-%d %H:%M:%S"))
    data[serial] = entry
    _state_save(data)


def _state_drop(serial):
    """删除该设备的记录：未完成/已失效时不留半成品状态。"""
    if not serial:
        return
    data = _state_load()
    if serial in data:
        data.pop(serial, None)
        _state_save(data)


def _quick_prepared(conn):
    """轻量校验：两个目录存在且属主是 mobile，钥匙串路径也在。"""
    try:
        rc, out = conn.sh("ls -ld /var/mobile/Documents /var/mobile/AppData 2>/dev/null; "
                          "[ -e /Library/Keychains/keychain-2.db ] && echo keychain-ok")
    except ConnError:
        raise
    lines = [l for l in out.splitlines() if "mobile mobile" in l]
    return len(lines) >= 2 and "keychain-ok" in out



def version_tuple(text):
    """把 "2.2.1" 这类版本串转成可比较的元组。"""
    parts = re.findall(r"\d+", str(text or ""))
    return tuple(int(x) for x in parts[:4]) if parts else (0,)


def device_model(conn):
    """读取机型标识（iPod1,1 / iPod2,1 / iPhone1,1 / iPhone1,2 等），缓存到 conn。"""
    cached = getattr(conn, "_device_model", None)
    if cached is not None:
        return cached
    rc, out = conn.sh("uname -m")
    if rc or not out.strip():
        raise ConnError(out.strip() or "无法读取机型")
    model = out.strip().splitlines()[0].strip()
    conn._device_model = model
    return model


def device_ios_version(conn):
    """读取设备系统版本（缓存到 conn 上，避免重复调用）。"""
    cached = getattr(conn, "_ios_version", None)
    if cached is not None:
        return cached
    ver = ""
    for cmd in ("sw_vers -productVersion",
                "grep -A1 ProductVersion /System/Library/CoreServices/SystemVersion.plist"):
        try:
            rc, out = conn.sh(cmd)
        except ConnError:
            break
        if rc:
            continue
        for line in out.splitlines():
            m = re.search(r"(\d+\.\d+(?:\.\d+)?)", line)
            if m:
                ver = m.group(1)
                break
        if ver:
            break
    conn._ios_version = ver
    return ver


MODEL_LABELS = {
    "iPhone1,1": "iPhone 2G",
    "iPhone1,2": "iPhone 3G",
    "iPod1,1": "iPod touch 1G",
    "iPod2,1": "iPod touch 2G",
}


def device_free_kb(conn, path="/"):
    """指定路径所在文件系统的剩余空间，单位 KB；读不到返回 None。"""
    rc, out = conn.sh("df -k " + shlex.quote(path))
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0].startswith("/dev/"):
            try:
                return int(parts[-3])
            except ValueError:
                pass
    return None


def device_label(conn):
    """给用户看的设备摘要：机型 + iOS 版本 + 两个分区剩余空间。"""
    model = device_model(conn)
    name = MODEL_LABELS.get(model, "")
    head = "%s (%s)" % (name, model) if name else model
    parts = [head]
    ver = device_ios_version(conn)
    if ver:
        parts.append("iOS " + ver)
    sys_kb = device_free_kb(conn, "/")
    if sys_kb is not None:
        parts.append("系统分区余 %.1f MB" % (sys_kb / 1024.0))
    app_kb = device_free_kb(conn, "/private/var")
    if app_kb is not None:
        parts.append("应用分区余 %.1f GB" % (app_kb / 1048576.0))
    return " / ".join(parts)


def dir_size_kb(path, skip_top=()):
    total = 0
    base = os.path.abspath(path)
    for root, dirs, files in os.walk(path):
        if os.path.abspath(root) == base and skip_top:
            dirs[:] = [d for d in dirs if d not in skip_top]
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    return (total + 1023) // 1024



def prep_device(conn, verbose=False, serial=None, force=False):
    """初始化设备：数据目录、属主、SSH 服务状态，逐项检查并报告。

    按设备序列号缓存「已初始化」，同一台设备再次连接时只做轻量校验，
    通过即跳过完整初始化；force=True 或校验不通过才完整执行。
    """
    if serial and not force and _state_get(serial, "initialized") and _state_get(serial, "init_rev") == INIT_REV:
        if _quick_prepared(conn):
            if verbose:
                print("  [跳过] 该设备已初始化（%s），目录与属主正常"
                      % _state_get(serial, "ts", "?"), flush=True)
            return True
        if verbose:
            print("  [重做] 缓存的初始化状态已失效，重新执行", flush=True)
        _state_set(serial, initialized=False)
    steps = [
        ("修复钥匙串路径",
         "mkdir -p /Library && [ -e /Library/Keychains/keychain-2.db ] "
         "|| ln -sfn /private/var/Keychains /Library/Keychains",
         "[ -e /Library/Keychains/keychain-2.db ] && echo keychain-ok", "keychain-ok"),
        ("建立 HOME 数据目录",
         "mkdir -p /var/mobile/Documents && chown -R mobile:mobile /var/mobile/Documents "
         "&& chmod 755 /var/mobile/Documents",
         "ls -ld /var/mobile/Documents", "mobile mobile"),
        ("建立 AppData 目录",
         "mkdir -p /var/mobile/AppData && chown -R mobile:mobile /var/mobile/AppData "
         "&& chmod 755 /var/mobile/AppData",
         "ls -ld /var/mobile/AppData", "mobile mobile"),
        ("检查 sshd 日志文件",
         "[ -d /var/log/sshd.log ] && rm -rf /var/log/sshd.log; [ -f /var/log/sshd.log ] || : > /var/log/sshd.log",
         "[ -f /var/log/sshd.log ] && echo file-ok", "file-ok"),
        ("检查 sshd 进程",
         "true",
         "ps ax | grep '[s]shd -D' | head -1", "sshd"),
    ]
    all_ok = True
    for name, do, check, expect in steps:
        if do != "true":
            try:
                rc, result = conn.sh(do)
                if rc:
                    raise SystemExit("初始化失败：%s %s" % (name, result.strip()))
            except ConnError:
                raise
        rc, out = conn.sh(check)
        ok = rc == 0 and expect in out
        all_ok = all_ok and ok
        if verbose:
            print("  %s  %s" % ("[OK]  " if ok else "[失败]", name), flush=True)
    # 端口自检
    rc, ports = conn.sh("(exec 3<>/dev/tcp/127.0.0.1/22) 2>/dev/null && echo 22-open; "
                        "(exec 3<>/dev/tcp/127.0.0.1/2222) 2>/dev/null && echo 2222-open")
    opened = re.findall(r"(\d+)-open", ports)
    if verbose:
        print("  端口监听：%s" % (", ".join(opened) if opened else "无"), flush=True)

    # 只有在「所有项目通过 + 至少一个 SSH 端口在监听」时才落盘记录。
    # 中途断线（ConnError）会直接向上抛、不写状态；任何一项失败也删除旧记录，
    # 避免留下"半初始化"的假状态。
    complete = bool(all_ok and opened)


    if serial:
        if complete:
            _state_set(serial, initialized=True, init_rev=INIT_REV,
                       ts=time.strftime("%Y-%m-%d %H:%M:%S"))
        else:
            _state_drop(serial)
    if verbose and not complete:
        print("  [未完成] 不记录初始化状态，下次连接会重新执行", flush=True)
    return complete


def verify_install(conn, pkg, remote_app, exe_name, tries=5):
    """回读设备确认安装结果；连接中断时重试，直到能确认或超时。"""
    for attempt in range(tries):
        try:
            rc, out = conn.sh("dpkg -s " + shlex.quote(pkg))
            if rc or "Status: install ok installed" not in out.splitlines():
                return False
            path = shlex.quote(remote_app + "/" + exe_name)
            rc, _ = conn.sh("test -x " + path)
            return rc == 0
        except ConnError:
            if attempt == tries - 1:
                raise
            time.sleep(2 + attempt)
    return False


def check_dpkg_state(conn, verbose=True):
    """安装/卸载前检查设备状态：是否有 dpkg 在跑、有无半安装包。

    返回 True 表示可以安全操作；False 表示应中止（例如 Cydia 正在安装）。
    """
    running = ""
    try:
        rc, out = conn.sh("ps ax | grep '[d]pkg' | head -3")
        running = out.strip()
    except ConnError:
        raise

    rc, out = conn.sh("ls -A /var/lib/dpkg/updates")
    if rc:
        raise SystemExit("无法检查 dpkg 更新目录")
    pending = str(len(out.strip().splitlines()))
    rc, out = conn.sh("dpkg -l")
    if rc or not out.strip():
        raise SystemExit("无法检查 dpkg 包状态")
    broken = []
    for line in out.splitlines():
        parts = line.split()
        # 设备上没有 awk，统一在主机侧解析：
        # 正常格式为 "ii  <name>  <version>  <desc>"，第二列是包名
        if len(parts) >= 2 and parts[0] not in ("ii", "rc") and parts[1].startswith(PREFIX):
            broken.append("%s %s" % (parts[0], parts[1]))

    if verbose:
        print("   设备状态：dpkg %s，待应用更新 %s，异常包 %d"
              % ("运行中" if running else "空闲",
                 pending, len(broken)), flush=True)

    if running:
        print("   [中止] 设备上还有 dpkg 在运行（可能是 Cydia 正在安装）：", flush=True)
        for line in running.splitlines()[:3]:
            print("          " + line.strip(), flush=True)
        print("          请等它结束后再试，避免破坏包数据库。", flush=True)
        return False

    if pending not in ("0", ""):
        print("   [中止] /var/lib/dpkg/updates 里还有 %s 项未应用（上次安装被中断）" % pending, flush=True)
        print("          请先在设备上执行 dpkg --configure -a，或重启后再试。", flush=True)
        return False

    if broken:
        print("   [警告] 存在非正常状态的包（不会自动处理）：", flush=True)
        for line in broken[:5]:
            print("          " + line.strip(), flush=True)

    return True


def do_install(src, conn, respring=True):
    work = tempfile.mkdtemp(prefix="ipainst_")
    try:
        _do_install_inner(src, conn, respring, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _do_install_inner(src, conn, respring, work):
    print("[1/6] 解包 %s" % os.path.basename(src), flush=True)
    print("PHASE\t解包", flush=True)
    app = extract(src, work)
    info = os.path.join(app, "Info.plist")
    if not os.path.isfile(info):
        raise SystemExit("ipa 里没有 Info.plist：%s" % app)
    pl = plistlib.load(open(info, "rb"))

    # 版本兼容性检查：MinimumOSVersion 高于设备系统时默认拒绝安装，
    # 因为这类应用在旧系统上必然启动失败（--force-compat 可强制安装）。
    min_os = str(pl.get("MinimumOSVersion") or "").strip()
    if min_os:
        dev_os = device_ios_version(conn)
        if not dev_os and not FORCE_COMPAT:
            raise SystemExit("无法确认设备系统版本")
        if dev_os and version_tuple(min_os) > version_tuple(dev_os):
            if FORCE_COMPAT:
                print("   [警告] 要求 iOS %s，设备是 %s —— 已按 --force-compat 强制安装"
                      % (min_os, dev_os), flush=True)
            else:
                print("[失败] 版本不兼容：该应用要求 iOS %s，设备是 iOS %s" % (min_os, dev_os), flush=True)
                print("       如确要安装（大概率无法运行），加 --force-compat 参数。", flush=True)
                raise SystemExit(4)
        elif dev_os:
            print("   版本检查：要求 iOS %s，设备 %s ✓" % (min_os, dev_os), flush=True)

    # 破解包常带 SignerIdentity 标记，会让 SpringBoard 误判签名来源，必须去掉
    stripped = False
    for key in ("SignerIdentity", "SignerPkgName", "CydiaInstalled"):
        if key in pl:
            del pl[key]
            stripped = True
    if stripped:
        with open(info, "wb") as fh:
            plistlib.dump(pl, fh)
        print("   已移除 SignerIdentity 等破解标记", flush=True)
    exe_name = pl.get("CFBundleExecutable")
    if not exe_name:
        raise SystemExit("Info.plist 缺少 CFBundleExecutable")
    bundle_id = pl.get("CFBundleIdentifier", "unknown")
    display = pl.get("CFBundleDisplayName") or pl.get("CFBundleName") or os.path.basename(app)
    version = pl.get("CFBundleVersion", "1.0")
    if not isinstance(bundle_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+-]*", bundle_id) or "CFBundleIdentifier" not in pl:
        raise SystemExit("无效或缺失的 CFBundleIdentifier")
    if not isinstance(exe_name, str) or os.path.basename(exe_name) != exe_name or exe_name in (".", "..") or ":" in exe_name:
        raise SystemExit("无效的 CFBundleExecutable")
    display = " ".join(str(display).splitlines())
    exe = os.path.join(app, exe_name)

    # 图标格式修复：个别早期包的图标是 CgBI+Adam7 隔行 PNG，iOS 2 的 SpringBoard
    # 解不了会花屏。打包前原地转成标准非隔行 PNG，像素内容不变。
    try:
        import iconfix
        iconfix.fix_app_icon(app, pl)
    except Exception as exc:
        print("   [警告] 图标格式检查跳过：%s" % exc, flush=True)

    print("[2/6] 读取原签名 (requirements / entitlements)", flush=True)
    print("PHASE\t读取签名", flush=True)
    blobs = signature_blobs(exe)
    req = blobs.get(2)
    ent = blobs.get(5)
    if req is None:
        req = struct.pack(">III", 0xfade0c01, 12, 0)
    ent = normalise_entitlements(ent, bundle_id)

    print("[3/6] 重签名 %s" % exe_name, flush=True)
    print("PHASE\t重签名", flush=True)
    L.sign_app(exe, bundle_id, open(info, "rb").read(), ent, req)

    print("[4/6] 打包 %s%s_%s" % (PREFIX, bundle_id, version), flush=True)
    print("PHASE\t打包", flush=True)
    deb = os.path.join(work, "app.deb")
    build_deb(app, bundle_id, display, version, deb, exe_name)

    print("[5/6] 推送到设备", flush=True)
    print("PHASE\t推送", flush=True)

    # 应用分区空间预检：应用现在装在 /private/var（大分区）上；
    # 系统分区 / 只有 500MB，放系统自带的 /Applications，不再往那里塞第三方应用。
    app_kb = dir_size_kb(app, ("Documents", "Library", "tmp"))
    free_kb = device_free_kb(conn, "/private/var")
    if free_kb is not None and free_kb < app_kb + 1024:
        print("   [失败] 应用分区（/private/var）空间不足：应用解压后约 %.1f MB，只剩 %.1f MB。"
              % (app_kb / 1024.0, free_kb / 1024.0), flush=True)
        print("          请先在设备上卸载不用的应用腾出空间再试。", flush=True)
        print("          本次未向设备推送任何文件，设备未被改动。", flush=True)
        raise SystemExit(5)

    app_name = os.path.basename(app)
    remote_app = "/private/var/mobile/AppData/%s/%s" % (bundle_id, app_name)
    # 不再预先删除旧版本：dpkg 会覆盖升级。预删会导致 scp/dpkg 失败时旧版本直接消失。
    if not check_dpkg_state(conn):
        raise SystemExit(1)
    if not prep_device(conn, serial=getattr(conn, "serial", None)):
        raise SystemExit("初始化未通过，已停止安装")
    remote_deb = "/tmp/appsync_" + uuid.uuid4().hex + ".deb"
    conn.put(deb, remote_deb, on_progress=conn.progress)

    pkg = (PREFIX + bundle_id).lower()
    # 老设备解包大包很慢：按 deb 体积给足时间（1800 秒起步，每 MB 再加 4 秒）
    deb_mb = os.path.getsize(deb) / (1024.0 * 1024.0)
    install_timeout = max(1800, int(deb_mb * 4))
    try:
        print("PHASE\t设备安装", flush=True)
        rc, out = run_detached(conn, "dpkg -i %s" % remote_deb, cleanup=remote_deb,
                               timeout=install_timeout)
    except ConnError as exc:
        print("", flush=True)
        print("[中断] 安装过程中与设备的连接断开了：%s" % str(exc).splitlines()[0], flush=True)
        print("       设备上的 dpkg 可能仍在执行。请重新插好设备、重连隧道后：", flush=True)
        print("       1) 先点「刷新列表」确认包状态", flush=True)
        print("       2) 若列表里没有该应用，重新执行一次安装即可（dpkg 可覆盖重装）", flush=True)
        raise SystemExit(1)
    for line in out.strip().splitlines():
        print("   " + line, flush=True)
    if rc == 124:
        print("[超时] 等待设备端 dpkg 超过 %d 秒，设备上的安装可能仍在继续。" % install_timeout, flush=True)
        print("       等一会儿点「刷新列表」确认；如果没有装好，再安装一次即可（dpkg 可覆盖）。", flush=True)
        raise SystemExit(1)
    if rc != 0:
        if "No space left on device" in out:
            print("[失败] 根分区空间不足（No space left on device），dpkg 解包失败。", flush=True)
            print("       应用解压后约 %.1f MB；请先卸载不用的应用腾出空间后重跑（dpkg 可覆盖重装）。"
                  % (app_kb / 1024.0), flush=True)
        else:
            print("[失败] dpkg 返回 %d，安装未完成（设备端可能半安装，重跑一次安装即可覆盖）" % rc, flush=True)
        raise SystemExit(1)

    # 回读设备状态验证，而不是假定成功
    if not verify_install(conn, pkg, remote_app, exe_name):
        print("[失败] 校验未通过：包记录或可执行文件不符，请重连后再试一次", flush=True)
        raise SystemExit(1)
    print("[OK] 安装校验通过（包 %s，文件存在）" % pkg, flush=True)

    if respring:
        respring_now(conn)
    print("已安装：%s -> %s%s (%s)" % (src, PREFIX, bundle_id, display), flush=True)


def respring_now(conn):
    """刷新应用注册表并重启 SpringBoard（批量操作时只在最后调用一次）"""
    print("PHASE\t刷新桌面", flush=True)
    rc, out = conn.sh("rm -f /var/mobile/Library/Caches/com.apple.mobile.installation.plist && killall -9 SpringBoard")
    if rc:
        raise SystemExit("桌面刷新请求失败：" + out.strip())
    print("已请求刷新桌面", flush=True)


def run_detached(conn, cmd, timeout=1800, tag=None, cleanup=None):
    """每次操作使用独立结果文件，超时（秒）后后台任务仍可能在运行。"""
    tag = tag or "/tmp/appsync_job_" + uuid.uuid4().hex
    done = tag + ".done"
    log = tag + ".log"
    job = f"{cmd} > {log} 2>&1; result=$?; "
    if cleanup:
        job += "rm -f " + shlex.quote(cleanup) + "; "
    job += f'echo "$result" > {done}.tmp && mv {done}.tmp {done}'
    rc, out = conn.sh("nohup sh -c " + shlex.quote(job) + " </dev/null >/dev/null 2>&1 &")
    if rc:
        return rc, out
    for _ in range(timeout):
        rc, out = conn.sh(f"if [ -f {done} ]; then cat {done}; fi")
        if rc:
            return rc, out
        if out.strip():
            if not re.fullmatch(r"[0-9]{1,3}", out.strip()):
                return 125, "无法确认后台任务结果：" + out.strip()
            _, logtxt = conn.sh(f"tail -5 {log} 2>/dev/null")
            conn.sh(f"rm -f {log} {done}")
            return int(out.strip()), logtxt
        time.sleep(1)
    return 124, "超时，设备端操作可能仍在运行"


def do_list(conn):
    rc, out = conn.sh("dpkg -l")
    if rc or not out.strip():
        raise SystemExit("读取包列表失败")
    lines = [line for line in out.splitlines() if re.match(r"^ii\s+app-", line)]
    if not lines:
        print("设备上没有通过本工具安装的应用")
        return
    print("已安装（%d 个）：" % len(lines))
    for l in lines:
        parts = l.split()
        if len(parts) < 3:
            continue
        pkg, ver = parts[1], parts[2]
        # dpkg 的短描述里带着安装时写入的显示名，形如 "PES2010 (installed by AppSync iOS2)"
        desc = " ".join(parts[3:]) if len(parts) > 3 else ""
        name = desc.split(" (installed by")[0].strip() or pkg
        print("  %-40s %-10s %s" % (name, ver, pkg))
        # 机器可读行，供 GUI 解析
        print("APP\t%s\t%s\t%s" % (pkg, ver, name))


def do_migrate(conn):
    """把旧布局（/Applications 下的真实 .app 目录）迁到 /private/var 大分区，并在 /Applications 下重建入口软链。"""
    rc, out = conn.sh("ls -d /Applications/*.app 2>/dev/null")
    apps = [x.strip() for x in out.splitlines() if x.strip().endswith(".app")]
    migrated = 0
    for app in apps:
        q = shlex.quote(app)
        rc, kindout = conn.sh(
            "if [ -L %s ]; then echo LINK; elif [ -d %s ]; then echo DIR; else echo NONE; fi" % (q, q))
        kind = kindout.strip().splitlines()[-1] if kindout.strip() else ""
        if kind != "DIR":
            continue
        name = os.path.basename(app)
        sh = ("t=$(readlink %s/Documents 2>/dev/null || ls -l %s/Documents 2>/dev/null | sed 's/.* -> //'); " % (q, q)
              + "bid=$(echo \"$t\" | sed -n 's#^/private/var/mobile/AppData/\\([^/]*\\)/.*#\\1#p'); "
              + "if [ -z \"$bid\" ]; then bid=$(sed -n '/CFBundleIdentifier/{n;s/.*<string>\\(.*\\)<\\/string>.*/\\1/p;}' %s/Info.plist 2>/dev/null | sed -n 1p | tr -d ' \\r'); fi; echo \"$bid\"" % q)
        rc, out2 = conn.sh(sh)
        bid = ""
        for line in out2.splitlines():
            if line.strip():
                bid = line.strip()
                break
        if not bid:
            print("   [跳过] %s：读不到 bundle id" % name, flush=True)
            continue
        dest = "/private/var/mobile/AppData/%s/%s" % (bid, name)
        dq = shlex.quote(dest)
        cmd = ("mkdir -p %s && if [ -e %s ] || [ -L %s ]; then echo DEST_EXISTS; "
               "else mv %s %s && ln -s %s %s && chown -h mobile:mobile %s && chown -R mobile:mobile %s && echo MOVED; fi") % (
            shlex.quote("/private/var/mobile/AppData/%s" % bid), dq, dq, q, dq, dq, q, q, dq)
        rc, out3 = conn.sh(cmd)
        if "MOVED" in out3:
            migrated += 1
            print("   [OK] %s -> %s" % (name, dest), flush=True)
        else:
            last = out3.strip().splitlines()[-1] if out3.strip() else "?"
            print("   [失败] %s：%s" % (name, last), flush=True)
    print("[完成] 迁移 %d 个应用" % migrated, flush=True)
    if migrated:
        respring_now(conn)


def do_uninstall(package, conn, respring=True):
    if not package.startswith(PREFIX):
        package = PREFIX + package
    pkg = package.lower()
    if not re.fullmatch(r"app-[a-z0-9][a-z0-9.+-]*", pkg):
        raise SystemExit("无效的应用包名")
    if not check_dpkg_state(conn):
        raise SystemExit(1)
    print("PHASE\t卸载", flush=True)
    rc, out = run_detached(conn, "dpkg -r %s" % pkg, timeout=900)
    for line in out.strip().splitlines():
        print("   " + line, flush=True)

    # 回读确认包记录已消失，不能只看 dpkg 的输出
    if rc:
        raise SystemExit("卸载未完成：dpkg 返回 %d" % rc)
    rc, listing = conn.sh("dpkg -l")
    if rc or not listing.strip():
        raise SystemExit("无法确认卸载结果：读取包列表失败")
    for line in listing.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[1] == pkg and fields[0] not in ("rc", "pn", "un"):
            raise SystemExit("卸载未完成：包状态为 " + fields[0])
    print("[OK] 已卸载：%s" % pkg, flush=True)
    if respring:
        respring_now(conn)


def main():
    try:
        import applog
        applog.install("install", [])
    except Exception:
        pass
    try:
        _main()
    except ConnError as e:
        first = str(e).splitlines()[0] if str(e) else "未知错误"
        print("[失败] 无法连接设备：%s" % first, flush=True)
        print("       检查：设备是否已装 openssh-ios2、端口是否正确、隧道是否已启动", flush=True)
        raise SystemExit(2)
    except SystemExit:
        raise
    except Exception as e:
        print("[失败] %s" % e, flush=True)
        raise SystemExit(3)


def _main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", nargs="*")
    ap.add_argument("--local-port", default="2223")
    ap.add_argument("--password", default="alpine")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--prep", action="store_true")
    ap.add_argument("--init", dest="do_init", action="store_true")
    ap.add_argument("--env", action="store_true")
    ap.add_argument("--serial", default=None)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--force-compat", action="store_true",
                    help="忽略 MinimumOSVersion 检查，强制安装不兼容的应用")
    ap.add_argument("--progress", action="store_true",
                    help="输出机器可读的进度行（供 GUI 显示进度条）")
    ap.add_argument("--info", action="store_true",
                    help="显示当前设备摘要（机型 / iOS 版本 / 根分区剩余空间）")
    ap.add_argument("--migrate", action="store_true",
                    help="把旧布局的应用本体从 /Applications 迁到 /private/var 并重建软链")
    ap.add_argument("--uninstall", nargs="+")
    args = ap.parse_args()
    globals()["FORCE_COMPAT"] = bool(getattr(args, "force_compat", False))
    conn = Conn(args.local_port, args.password, args.serial)
    if getattr(args, "progress", False):
        def _cb(pct):
            print("PROGRESS\t%d" % pct, flush=True)
        conn.progress = _cb

    if args.env:
        import envcheck
        envcheck.report()
        return

    # 机型限制：本工具只面向 iOS 2 世代的四款设备，其它机型连接上不做任何处理
    try:
        model = device_model(conn)
    except ConnError as exc:
        print("[失败] 无法连接设备：%s" % str(exc).splitlines()[0], flush=True)
        raise SystemExit(1)
    if model not in SUPPORTED_MODELS:
        print("[跳过] 机型 %s 不在支持列表（%s），本工具不做任何改动"
              % (model, " / ".join(SUPPORTED_MODELS)), flush=True)
        raise SystemExit(2)

    # 先报设备身份：机型 / iOS 版本 / 根分区剩余空间，任何操作都能一眼看清
    try:
        print("[设备] %s" % device_label(conn), flush=True)
    except ConnError:
        pass
    if getattr(args, "info", False):
        return

    if args.do_init or args.prep:
        print("初始化设备：", flush=True)
        ok = prep_device(conn, verbose=True, serial=args.serial, force=args.force)
        if not ok:
            print("[失败] 设备数据目录修正失败", flush=True)
            raise SystemExit(2)
        print("[OK] 初始化完成", flush=True)
    elif args.list:
        do_list(conn)
    elif getattr(args, "migrate", False):
        do_migrate(conn)
    elif args.uninstall:
        total = len(args.uninstall)
        for i, pkg in enumerate(args.uninstall, 1):
            print("=== [%d/%d] 卸载 %s ===" % (i, total, pkg), flush=True)
            do_uninstall(pkg, conn, respring=False)
        respring_now(conn)
        print("[OK] 批量卸载完成：%d 个" % total, flush=True)
    elif args.src:
        total = len(args.src)
        ok_count = 0
        for i, path in enumerate(args.src, 1):
            print("=== [%d/%d] 安装 %s ===" % (i, total, os.path.basename(path)), flush=True)
            do_install(path, conn, respring=False)
            ok_count += 1
        respring_now(conn)
        print("[OK] 批量安装完成：%d/%d 个" % (ok_count, total), flush=True)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
