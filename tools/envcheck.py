"""envcheck.py - 环境自检：把目标机器上与工具链相关的一切探测出来并给出结论。

在陌生机器上出问题时，这份报告能直接定位是缺 Apple 服务、缺驱动、还是端口/设备问题。
"""
import os
import platform
import shutil
import socket
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def _run(cmd, timeout=10):
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = (r.stdout or b"") + (r.stderr or b"")
        for enc in ("utf-8", "gbk"):
            try:
                return r.returncode, out.decode(enc).strip()
            except UnicodeDecodeError:
                continue
        return r.returncode, out.decode("utf-8", "replace").strip()
    except Exception as exc:
        return -1, str(exc)


def _installed_apple_components():
    """读注册表里 Apple 相关组件的版本。"""
    items = []
    try:
        import winreg
    except ImportError:
        return items
    keys = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    seen = set()
    for root, path in keys:
        try:
            with winreg.OpenKey(root, path) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        name = winreg.EnumKey(k, i)
                        with winreg.OpenKey(k, name) as sub:
                            def val(field):
                                try:
                                    return winreg.QueryValueEx(sub, field)[0]
                                except OSError:
                                    return ""
                            disp = val("DisplayName")
                            if not disp or not any(t in disp for t in ("iTunes", "Apple", "Bonjour")):
                                continue
                            if disp in seen:
                                continue
                            seen.add(disp)
                            items.append((disp, val("DisplayVersion")))
                    except OSError:
                        continue
        except OSError:
            continue
    return sorted(items)


def _service_state(name_fragment):
    rc, out = _run(["sc", "query", "type=", "service", "state=", "all"])
    if rc != 0:
        return None
    blocks = out.split("SERVICE_NAME:")
    for b in blocks[1:]:
        head = b.splitlines()[0].strip()
        if name_fragment.lower() in head.lower():
            state = ""
            for line in b.splitlines():
                if "STATE" in line and ":" in line:
                    state = line.split(":", 1)[1].strip()
                    break
            return head, state
    return None


def _port_open(port, timeout=3):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except Exception:
        return False


def _devices():
    try:
        sys.path.insert(0, HERE)
        import usbmux
        r = usbmux.list_devices() or {}
        out = []
        for d in r.get("DeviceList", []):
            p = d.get("Properties", {})
            out.append((d.get("DeviceID"), p.get("SerialNumber"), p.get("ProductID")))
        return out
    except Exception as exc:
        return [("(枚举失败)", str(exc), "")]


def report(verbose=True):
    """返回 (结论字符串列表, 是否全部正常)。"""
    lines = []
    ok = True

    def add(text, good=None):
        nonlocal ok
        lines.append(text)
        if good is False:
            ok = False

    bundled = "tools" + os.sep + "python" in sys.executable.lower()
    add("系统      : %s (%s)" % (platform.platform(), platform.machine()))

    apple = _installed_apple_components()
    if apple:
        for name, ver in apple:
            add("Apple 组件: %s  %s" % (name, ver or "(版本未知)"))
    else:
        add("Apple 组件: 未发现 iTunes / Apple Mobile Device Support", good=False)

    svc = _service_state("Apple Mobile Device")
    if svc:
        add("AMDS 服务 : %s  %s" % (svc[0], svc[1]))
    else:
        add("AMDS 服务 : 未找到（Apple Mobile Device Service）", good=False)

    p27015 = _port_open(27015)
    add("usbmux    : 127.0.0.1:27015 %s" % ("可连接" if p27015 else "不可连接"), good=p27015)

    add("Python    : %s  (%s)" % (sys.version.split()[0],
                                  "包内自带" if bundled else sys.executable))

    for tool in ("plink.exe", "pscp.exe"):
        path = os.path.join(HERE, tool)
        if not os.path.exists(path):
            found = shutil.which(tool)
            if found:
                path = found
        if os.path.exists(path):
            rc, out = _run([path, "-V"])
            ver = out.splitlines()[0].strip() if out else "?"
            add("工具      : %-9s %s" % (tool, ver))
        else:
            add("工具      : %-9s 缺失" % tool, good=False)

    if p27015:
        devs = _devices()
        if devs and devs[0][0] != "(枚举失败)":
            add("设备      : 检测到 %d 台" % len(devs))
            for did, serial, pid in devs:
                add("            ID=%s  %s" % (did, serial))
        else:
            add("设备      : 未检测到已连接设备（插上并信任后再试）", good=False)
    else:
        add("设备      : 跳过（usbmux 不可用）", good=False)

    add("")
    add("结论      : %s" % ("环境就绪" if ok else "存在缺失项，见上"), good=ok)
    if verbose:
        for line in lines:
            print(line, flush=True)
    return lines, ok


if __name__ == "__main__":
    _, ok = report()
    raise SystemExit(0 if ok else 4)
