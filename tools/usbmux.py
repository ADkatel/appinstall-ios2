import socket, struct, plistlib, threading, sys

HOST = '127.0.0.1'
PORT = 27015
TAG = 1


def send_plist(sock, obj):
    global TAG
    data = plistlib.dumps(obj, fmt=plistlib.FMT_XML)
    hdr = struct.pack('<IIII', 16 + len(data), 1, 8, TAG)
    TAG += 1
    sock.sendall(hdr + data)
    return TAG - 1


def recv_exact(sock, n):
    buf = b''
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def recv_plist(sock):
    hdr = recv_exact(sock, 16)
    if not hdr:
        return None
    length, ver, typ, tag = struct.unpack('<IIII', hdr)
    payload = recv_exact(sock, length - 16)
    if payload is None:
        return None
    return plistlib.loads(payload)


def list_devices():
    s = socket.create_connection((HOST, PORT), timeout=5)
    send_plist(s, {'MessageType': 'ListDevices', 'ClientVersionString': 'usbmuxd-1.0',
                   'ProgName': 'AppSynciOS2'})
    r = recv_plist(s)
    s.close()
    return r


def dev_id(serial):
    r = list_devices()
    for d in (r or {}).get('DeviceList', []):
        if d.get('Properties', {}).get('SerialNumber', '').lower() == serial.lower():
            return d['DeviceID']
    return None


# 记录每个本地端口对应的监听 socket，便于"断开后立刻重连"时先把旧监听关掉，
# 否则旧转发器还占着端口，新的一次 bind 会失败（表现为"再连就找不到设备/连不上"）。
_LISTENERS = {}
_LISTENERS_LOCK = threading.Lock()


def stop_forward(local_port):
    """关掉指定本地端口的转发监听（若存在）。"""
    with _LISTENERS_LOCK:
        ls = _LISTENERS.pop(int(local_port), None)
    if ls is not None:
        try:
            ls.close()
        except Exception:
            pass
        return True
    return False


def is_listening(local_port):
    with _LISTENERS_LOCK:
        return int(local_port) in _LISTENERS


def forward(device_id, dev_port, local_port, serial=None):
    """把本地端口转发到设备的某个 TCP 端口（例如 22）

    serial 给出时，每次新建连接都会按序列号重新解析 DeviceID —— 设备断开重连后
    DeviceID 会变，缓存旧值会导致"再连就找不到设备"。
    """
    stop_forward(local_port)              # 端口被上一次转发占用时先释放
    ls = socket.socket()
    # Windows 上 SO_REUSEADDR 允许两个进程同时绑定同一端口，旧转发器会"吃掉"
    # 新连接；改用独占绑定，冲突时立即报错而不是静默失败。
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        ls.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        ls.bind(('127.0.0.1', local_port))
    except OSError as exc:
        try:
            ls.close()
        except Exception:
            pass
        raise RuntimeError("本地端口 %s 无法绑定（可能被其他程序占用）：%s"
                           % (local_port, exc))
    ls.listen(8)
    with _LISTENERS_LOCK:
        _LISTENERS[int(local_port)] = ls
    print('listening on 127.0.0.1:%d -> device %d port %d' % (local_port, device_id, dev_port),
          flush=True)

    def pump(a, b):
        try:
            while True:
                d = a.recv(65536)
                if not d:
                    break
                b.sendall(d)
        except Exception:
            pass
        try:
            b.shutdown(socket.SHUT_WR)
        except Exception:
            pass

    while True:
        try:
            conn, addr = ls.accept()
        except OSError:
            break          # 监听 socket 被 stop_forward 关掉了
        try:
            cur = device_id
            if serial:
                cur = dev_id(serial)
                if cur is None:
                    conn.close()
                    continue
            s = socket.create_connection((HOST, PORT), timeout=5)
            net_port = struct.unpack('>H', struct.pack('<H', dev_port))[0]
            send_plist(s, {'MessageType': 'Connect', 'DeviceID': cur,
                           'PortNumber': net_port, 'ProgName': 'fwd'})
            r = recv_plist(s)
            if not r or r.get('MessageType') != 'Result' or r.get('Number') != 0:
                conn.close()
                s.close()
                continue
        except Exception:
            conn.close()
            continue
        threading.Thread(target=pump, args=(s, conn), daemon=True).start()
        threading.Thread(target=pump, args=(conn, s), daemon=True).start()


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'list'
    if mode == 'list':
        r = list_devices()
        for d in (r or {}).get('DeviceList', []):
            p = d.get('Properties', {})
            print('DeviceID=%s  UDID=%s  PID=%s' % (d.get('DeviceID'), p.get('SerialNumber'),
                                                    p.get('ProductID')))
    else:
        target = sys.argv[2]
        dev = int(target) if target.isdigit() and len(target) < 10 else dev_id(target)
        forward(dev, int(sys.argv[3]), int(sys.argv[4]), None if target.isdigit() and len(target) < 10 else target)
