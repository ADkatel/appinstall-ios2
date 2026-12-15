"""Minimal AFC (afc2) client over usbmux+lockdown+TLS for iOS 2.x.

usage:
  python afc2.py ls /path
  python afc2.py cat /path
  python afc2.py stat /path
  python afc2.py put <local> <remote>
"""
import os
import plistlib
import socket
import ssl
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usbmux as U

# 可用环境变量 IOS_SERIAL 指定设备；留空则取第一台已连接设备
SERIAL = os.environ.get("IOS_SERIAL", "").strip().lower()


def pick_serial():
    if SERIAL:
        return SERIAL
    devs = U.list_devices().get("DeviceList", [])
    if devs:
        return devs[0].get("Properties", {}).get("SerialNumber", "").lower()
    return ""
LOCKDIR = r"C:\ProgramData\Apple\Lockdown"
AFC_MAGIC = b"CFA6LPAA"


def htons(p):
    return ((p & 0xFF) << 8) | ((p >> 8) & 0xFF)


def send_pl(s, obj):
    d = plistlib.dumps(obj, fmt=plistlib.FMT_XML)
    s.sendall(struct.pack(">I", len(d)) + d)


def recv_pl(s, timeout=8):
    s.settimeout(timeout)
    h = b""
    while len(h) < 4:
        c = s.recv(4 - len(h))
        if not c:
            return None
        h += c
    n = struct.unpack(">I", h)[0]
    b = b""
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            break
        b += c
    return plistlib.loads(b)


def dev_id():
    target = pick_serial()
    for d in U.list_devices().get("DeviceList", []):
        if d.get("Properties", {}).get("SerialNumber", "").lower() == target:
            return d["DeviceID"]


def mux(port):
    s = socket.create_connection((U.HOST, U.PORT), timeout=8)
    U.send_plist(s, {"MessageType": "Connect", "DeviceID": dev_id(),
                     "PortNumber": htons(port), "ProgName": "afc"})
    r = U.recv_plist(s)
    if not r or r.get("Number") != 0:
        raise RuntimeError("mux connect failed %r" % (r,))
    return s


def afc_port(service="com.apple.afc2"):
    pair = plistlib.load(open(os.path.join(LOCKDIR, pick_serial() + ".plist"), "rb"))
    td = tempfile.mkdtemp()
    cert = os.path.join(td, "c.pem")
    key = os.path.join(td, "k.pem")
    open(cert, "wb").write(pair["HostCertificate"])
    open(key, "wb").write(pair["HostPrivateKey"])

    s = mux(62078)
    send_pl(s, {"Label": "x", "Request": "QueryType"})
    recv_pl(s)
    send_pl(s, {"Label": "x", "Request": "StartSession", "HostID": pair.get("HostID")})
    r = recv_pl(s)
    if r and r.get("EnableSessionSSL"):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        ctx.minimum_version = ssl.TLSVersion.TLSv1
        ctx.maximum_version = ssl.TLSVersion.TLSv1
        ctx.set_ciphers("ALL:@SECLEVEL=0")
        ctx.load_cert_chain(cert, key)
        s = ctx.wrap_socket(s, server_side=False)
    send_pl(s, {"Label": "x", "Request": "StartService", "Service": service})
    r = recv_pl(s)
    s.close()
    if not r or r.get("Error"):
        raise RuntimeError("StartService(%s): %r" % (service, r))
    return r["Port"]


class AFC:
    def __init__(self, sock):
        self.s = sock
        self.n = 0

    def _raw(self, n):
        b = b""
        while len(b) < n:
            c = self.s.recv(n - len(b))
            if not c:
                break
            b += c
        return b

    def req(self, op, payload=b""):
        self.n += 1
        total = 40 + len(payload)
        self.s.sendall(AFC_MAGIC + struct.pack("<QQQQ", total, total, self.n, op) + payload)
        h = self._raw(40)
        if len(h) < 40:
            raise RuntimeError("afc short reply")
        total, this, num, rop = struct.unpack("<QQQQ", h[8:40])
        data = self._raw(total - 40) if total > 40 else b""
        return rop, data

    def ls(self, path):
        op, d = self.req(3, path.encode() + b"\0")
        return [x.decode("utf-8", "replace") for x in d.split(b"\0") if x]

    def stat(self, path):
        op, d = self.req(10, path.encode() + b"\0")
        return struct.unpack("<13Q", d[:104]) if len(d) >= 104 else d

    def open(self, path, mode=1):
        op, d = self.req(13, path.encode() + b"\0" + struct.pack("<Q", mode))
        return d

    def read_all(self, path, limit=1 << 22):
        h = self.open(path)
        out = b""
        while len(out) < limit:
            op, d = self.req(15, h + struct.pack("<Q", 1 << 16))
            if not d:
                break
            out += d
        self.req(20, h)
        return out

    def write_all(self, path, data):
        # mode 4 = O_WRONLY|O_CREAT|O_TRUNC in AFC terms
        op, _ = self.req(6, path.encode() + b"\0")   # delete if exists (ignore errors)
        h = self.open(path, 4)
        off = 0
        while off < len(data):
            chunk = data[off:off + (1 << 16)]
            self.req(16, h + chunk)
            off += len(chunk)
        self.req(20, h)


def client():
    return AFC(mux(afc_port()))


if __name__ == "__main__":
    cmd = sys.argv[1]
    a = client()
    if cmd == "ls":
        for n in a.ls(sys.argv[2]):
            print(n)
    elif cmd == "cat":
        sys.stdout.buffer.write(a.read_all(sys.argv[2]))
    elif cmd == "stat":
        print(a.stat(sys.argv[2]))
    elif cmd == "put":
        a.write_all(sys.argv[3], open(sys.argv[2], "rb").read())
        print("wrote", sys.argv[3])
