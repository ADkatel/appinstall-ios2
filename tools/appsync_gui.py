"""AppSync iOS2 - GUI installer / uninstaller for iOS 2.x devices."""
import os
import queue
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
CREATE_NO_WINDOW = 0x08000000
SUBPROC_FLAGS = CREATE_NO_WINDOW if os.name == "nt" else 0
sys.path.insert(0, HERE)
import usbmux as U  # noqa: E402

INSTALLER = os.path.join(HERE, "install_ipa.py")


def _dec(b):
    if not b:
        return ""
    for enc in ("utf-8", "gbk"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode("utf-8", "replace")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("AppSync iOS2 v1.6 - 安装 / 卸载工具")
        self.geometry("800x680")
        self.q = queue.Queue()
        self.log_file = ""
        try:
            import applog
            self.log_file, _ = applog.install("gui")
            self.q.put("日志文件: %s" % self.log_file)
        except Exception as exc:
            self.q.put("（日志文件初始化失败：%s）" % exc)
        self.tunnel_started = False
        self.tunnel_target = None
        self.devices = {}
        self._build()
        self.after(100, self._drain)
        self.after(10000, self._watch_tunnel)
        self.refresh_devices()
        self.after(600, self.check_env)

    def _build(self):
        pad = {"padx": 8, "pady": 4}

        top = ttk.LabelFrame(self, text="1. 设备与文件")
        top.pack(fill="x", **pad)
        ttk.Label(top, text="设备：").grid(row=0, column=0, sticky="w", padx=6, pady=4)
        self.dev_var = tk.StringVar()
        self.dev_box = ttk.Combobox(top, textvariable=self.dev_var, width=52, state="readonly")
        self.dev_box.grid(row=0, column=1, columnspan=2, sticky="we", padx=6)
        ttk.Button(top, text="刷新", width=8, command=self.refresh_devices).grid(row=0, column=3, padx=6)

        ttk.Label(top, text="IPA 文件：").grid(row=1, column=0, sticky="w", padx=6, pady=4)
        self.ipa_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.ipa_var, width=52).grid(row=1, column=1, columnspan=2, sticky="we", padx=6)
        ttk.Button(top, text="浏览…", width=8, command=self.pick_ipa).grid(row=1, column=3, padx=6)

        ttk.Label(top, text="本地端口：").grid(row=2, column=0, sticky="w", padx=6, pady=4)
        self.port_var = tk.StringVar(value="2223")
        ttk.Entry(top, textvariable=self.port_var, width=10).grid(row=2, column=1, sticky="w", padx=6)

        ttk.Label(top, text="root 密码：").grid(row=3, column=0, sticky="w", padx=6, pady=4)
        self.pw_var = tk.StringVar(value="alpine")
        self.pw_entry = ttk.Entry(top, textvariable=self.pw_var, width=16, show="*")
        self.pw_entry.grid(row=3, column=1, sticky="w", padx=6)
        self.show_pw = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text="显示密码", variable=self.show_pw,
                        command=self.toggle_pw).grid(row=3, column=2, sticky="w", padx=4)
        self.devinfo_label = ttk.Label(top, text="设备信息：启动 USB 隧道后显示", foreground="#555")
        self.devinfo_label.grid(row=4, column=0, columnspan=4, sticky="w", padx=6, pady=(0, 4))
        top.columnconfigure(1, weight=1)

        mid = ttk.LabelFrame(self, text="2. 操作")
        mid.pack(fill="x", **pad)
        ttk.Button(mid, text="启动 USB 隧道", command=self.start_tunnel).pack(side="left", padx=8, pady=8)
        ttk.Button(mid, text="初始化设备", command=self.init_device).pack(side="left", padx=4, pady=8)
        ttk.Button(mid, text="环境检查", command=self.check_env).pack(side="left", padx=4, pady=8)
        self.force_compat = tk.BooleanVar(value=False)
        ttk.Checkbutton(mid, text="允许不兼容版本", variable=self.force_compat).pack(side="left", padx=6)
        self.btn_install = ttk.Button(mid, text="签名并安装", command=self.install)
        self.btn_install.pack(side="left", padx=8, pady=8)
        self.tunnel_label = ttk.Label(mid, text="隧道：未启动", foreground="#a00")
        self.tunnel_label.pack(side="left", padx=12)

        appsbox = ttk.LabelFrame(self, text="3. 已装应用（可卸载）")
        appsbox.pack(fill="both", expand=True, **pad)

        bar = ttk.Frame(appsbox)
        bar.pack(fill="x", padx=6, pady=(6, 0))
        ttk.Label(bar, text="搜索：").pack(side="left")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self.filter_apps())
        ttk.Entry(bar, textvariable=self.search_var, width=28).pack(side="left", padx=4)
        ttk.Button(bar, text="清空", width=6,
                   command=lambda: self.search_var.set("")).pack(side="left")
        self.count_label = ttk.Label(bar, text="")
        self.count_label.pack(side="left", padx=8)

        wrap = ttk.Frame(appsbox)
        wrap.pack(side="left", fill="both", expand=True, padx=6, pady=6)
        self.apptree = ttk.Treeview(wrap, columns=("name", "pkg", "ver"),
                                    show="headings", height=7, selectmode="extended")
        self._sort_col = None
        self._sort_rev = False
        self.apptree.heading("name", text="应用名称", command=lambda: self.sort_by("name"))
        self.apptree.heading("pkg", text="包名", command=lambda: self.sort_by("pkg"))
        self.apptree.heading("ver", text="版本", command=lambda: self.sort_by("ver"))
        self.apptree.column("name", width=190, anchor="w")
        self.apptree.column("pkg", width=270, anchor="w")
        self.apptree.column("ver", width=80, anchor="w")
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.apptree.yview)
        self.apptree.configure(yscrollcommand=vsb.set)
        self.apptree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.apptree.bind("<Double-1>", lambda e: self.uninstall_app())
        self._apps_all = []

        btns = ttk.Frame(appsbox)
        btns.pack(side="right", fill="y", padx=6, pady=6)
        ttk.Button(btns, text="刷新列表", width=10, command=self.list_apps).pack(pady=3)
        ttk.Button(btns, text="卸载选中", width=10, command=self.uninstall_app).pack(pady=3)

        pbox = ttk.Frame(self)
        pbox.pack(fill="x", **pad)
        self.pbar = ttk.Progressbar(pbox, mode="determinate", maximum=100)
        self.pbar.pack(side="left", fill="x", expand=True, padx=(6, 6))
        self.plabel = ttk.Label(pbox, text="空闲", width=24)
        self.plabel.pack(side="left", padx=(0, 6))

        logbox = ttk.LabelFrame(self, text="4. 日志")
        logbox.pack(fill="both", expand=True, **pad)
        self.log = tk.Text(logbox, height=14, wrap="word", font=("Consolas", 9))
        self.log.pack(fill="both", expand=True, side="left")
        sb = ttk.Scrollbar(logbox, command=self.log.yview)
        sb.pack(side="right", fill="y")
        self.log.configure(yscrollcommand=sb.set)
        ttk.Button(self, text="清空日志", width=10,
                   command=lambda: self.log.delete("1.0", "end")).pack(anchor="e", padx=10)

        self.status = ttk.Label(self, text="就绪", relief="sunken", anchor="w")
        self.status.pack(fill="x", side="bottom")

    # ---------------- helpers ----------------
    def say(self, text):
        self.q.put(text)
        try:
            import applog
            applog.note(text)
        except Exception:
            pass

    def _drain(self):
        try:
            while True:
                line = self.q.get_nowait()
                self.log.insert("end", line + "\n")
                self.log.see("end")
                self.status.configure(text=line[:110])
        except queue.Empty:
            pass
        self.after(100, self._drain)

    def toggle_pw(self):
        self.pw_entry.configure(show="" if self.show_pw.get() else "*")

    def pick_ipa(self):
        ps = filedialog.askopenfilenames(title="选择 ipa（可多选）",
                                         filetypes=[("iOS 应用", "*.ipa"), ("所有文件", "*.*")])
        if ps:
            self.ipa_var.set(";".join(ps))

    # 本工具只面向 iOS 2 世代的四款设备（usbmux ProductID -> 显示名）
    SUPPORTED_PID = {4753: "iPhone 2G", 4754: "iPhone 3G",
                     4755: "iPod touch 1G", 4757: "iPod touch 2G"}

    def refresh_devices(self):
        try:
            r = U.list_devices()
        except Exception as e:
            self.say("枚举设备失败：%s" % e)
            return
        items = []
        self.devices = {}
        skipped = []
        for d in (r or {}).get("DeviceList", []):
            props = d.get("Properties", {})
            serial = props.get("SerialNumber", "")
            pid = props.get("ProductID")
            name = self.SUPPORTED_PID.get(pid)
            if not name:
                skipped.append("PID=%s %s…" % (pid, serial[:12]))
                continue
            ver = U.device_ios_version(serial)
            if ver:
                try:
                    if int(str(ver).split(".")[0]) >= 3:
                        skipped.append("%s %s…（iOS %s）" % (name, serial[:12], ver))
                        continue
                except ValueError:
                    pass
            label = "%s (%s)" % (name, serial)
            if ver:
                label += " · iOS %s" % ver
            items.append(label)
            self.devices[label] = serial
        self.dev_box["values"] = items
        if items:
            if self.dev_var.get() not in items:
                self.dev_var.set(items[0])
            self.say("检测到 %d 台支持的设备" % len(items))
        else:
            self.say("未检测到支持的设备（仅 iPhone 2G / 3G、iPod touch 1G / 2G，iOS 2.x）")
        if skipped:
            self.say("已忽略 %d 台不支持的设备：%s" % (len(skipped), "；".join(skipped)))

    def serial(self):
        label = self.dev_var.get()
        if label in self.devices:
            return self.devices[label]
        messagebox.showwarning("提示", "请先选择设备")
        return None

    # ---------------- actions ----------------
    def _watch_tunnel(self):
        """每 10 秒确认隧道还在；失效就自动重建，避免看起来像 SSH 断了。"""
        try:
            if self.tunnel_started:
                try:
                    port = int(self.port_var.get())
                except ValueError:
                    port = 0
                if port and not self._verify_ssh(port, tries=1):
                    self.say("[隧道] 连接已失效，自动重建…")
                    self.tunnel_started = False
                    self.start_tunnel()
        except Exception:
            pass
        self.after(10000, self._watch_tunnel)

    def start_tunnel(self):
        serial = self.serial()
        if not serial:
            return
        try:
            port = int(self.port_var.get())
        except ValueError:
            messagebox.showwarning("提示", "端口必须是数字")
            return

        if self.tunnel_started:
            if self.tunnel_target == (serial, port):
                self.say("隧道已在运行")
                return
            U.stop_forward(self.tunnel_target[1])
            self.tunnel_started = False

        def worker():
            try:
                # usbmux 走 Apple Mobile Device Service 的 127.0.0.1:27015，
                # 没装 iTunes / Apple Mobile Device Support 就一定连不上，先明确提示
                try:
                    with socket.create_connection(("127.0.0.1", 27015), timeout=3):
                        pass
                except Exception:
                    self.tunnel_label.configure(text="隧道：缺少 Apple 服务", foreground="#a00")
                    self.say("[失败] 未检测到 Apple Mobile Device Service（端口 27015）")
                    self.say("       请安装 iTunes 或 Apple Mobile Device Support 后重试。")
                    return
                dev = U.dev_id(serial)
                if dev is None:
                    # 设备刚重连时 usbmux 列表可能还没就绪，重试一次再报错
                    time.sleep(1.2)
                    dev = U.dev_id(serial)
                if dev is None:
                    self.say("[失败] 设备未找到（%s…），已刷新设备列表，请重试" % serial[:12])
                    self.tunnel_label.configure(text="隧道：设备未找到", foreground="#a00")
                    self.after(0, self.refresh_devices)
                    return
                self.say("建立隧道：设备 %s… 端口 22 -> 本地 %d" % (serial[:12], port))
                # 先把上一次的监听关掉，避免"断开再连"时端口被旧转发器占用
                try:
                    U.stop_forward(port)
                except Exception:
                    pass
                terr = {}
                def _fwd():
                    try:
                        U.forward(dev, 22, port, serial)
                    except Exception as exc:
                        terr["err"] = exc
                listener = threading.Thread(target=_fwd, daemon=True)
                listener.start()
                time.sleep(1.5)
                if "err" in terr:
                    self.tunnel_started = False
                    self.tunnel_label.configure(text="隧道：端口被占用", foreground="#a00")
                    self.say("[失败] 隧道建立失败：%s" % terr["err"])
                    self.say("       该端口可能被旧的转发进程占着；换一个本地端口，"
                             "或结束占用该端口的 python 进程后再试。")
                    return
                # 真正验证 SSH 是否可用，而不是假定成功后报“运行中”
                ok = listener.is_alive() and self._verify_ssh(port)
                if ok and listener.is_alive():
                    self.tunnel_target = (serial, port)
                    self.tunnel_started = True
                    self.tunnel_label.configure(text="隧道：运行中（SSH 已连通）", foreground="#070")
                    self.say("[OK] SSH 已连通，设备数据目录将自动修正")
                    self._show_device_info(port, serial)
                    self._run(["--init"])
                else:
                    self.tunnel_started = False
                    self.tunnel_label.configure(text="隧道：SSH 未连通", foreground="#a00")
                    self.say("[失败] 端口 %d 上没有 SSH 响应。" % port)
                    self.say("       请确认设备已安装 openssh-ios2，且 22/2222 端口在监听。")
            except Exception as e:
                self.tunnel_started = False
                self.tunnel_label.configure(text="隧道：失败", foreground="#a00")
                self.say("[失败] 隧道建立失败：%s" % e)

        threading.Thread(target=worker, daemon=True).start()

    def check_env(self):
        """探测系统、Apple 组件版本、usbmux 端口、设备列表，结果同时写入日志"""
        self.say("=== 环境检查 ===")
        self._run(["--env"], on_done=self.refresh_devices)

    def init_device(self):
        """手动初始化：数据目录、属主、服务状态逐项检查并输出"""
        if not self.tunnel_started:
            messagebox.showwarning("提示", "请先启动 USB 隧道并确认 SSH 已连通")
            return
        self.say("=== 初始化设备（强制重做）===")
        self._run(["--init", "--force"], on_done=self.list_apps)

    def _verify_ssh(self, port, tries=3):
        for _ in range(tries):
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=4) as s:
                    s.settimeout(4)
                    data = s.recv(64)
                    if data.startswith(b"SSH-"):
                        return True
            except Exception:
                pass
            time.sleep(1.5)
        return False

    def _show_device_info(self, port, serial):
        """在设备信息标签里显示 机型 / iOS 版本 / 根分区剩余空间。"""
        cmd = [sys.executable, INSTALLER, "--info", "--local-port", str(port),
               "--password", self.pw_var.get()]
        if serial:
            cmd += ["--serial", serial]
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        try:
            r = subprocess.run(cmd, capture_output=True, env=env, creationflags=SUBPROC_FLAGS)
            txt = _dec(r.stdout + r.stderr).strip()
            txt = " ".join(x.strip() for x in txt.splitlines() if x.strip())
            if txt:
                self.say(txt)
                self.after(0, lambda t=txt: self.devinfo_label.configure(text=t))
        except Exception as e:
            self.say("读取设备信息失败：%s" % e)

    # ---------------- 进度显示 ----------------
    def _phase(self, text, value=0, busy=False):
        self.plabel.configure(text=text)
        if busy:
            self.pbar.configure(mode="indeterminate")
            self.pbar.start(14)
        else:
            self.pbar.stop()
            self.pbar.configure(mode="determinate", value=value)

    def _set_progress(self, pct):
        self.pbar.configure(mode="determinate", value=pct)
        self.plabel.configure(text="推送到设备 %d%%" % pct)

    def _progress_finish(self):
        self.pbar.stop()
        self.pbar.configure(mode="determinate", value=100)
        self.plabel.configure(text="完成")

    def _run(self, args, on_done=None):
        serial = self.devices.get(self.dev_var.get())
        port = self.port_var.get().strip()
        if "--env" not in args and self.tunnel_started and self.tunnel_target != (serial, int(port) if port.isdigit() else None):
            self.say("[失败] 当前设备或端口已更改，请重新启动 USB 隧道")
            self.btn_install.state(["!disabled"])
            return

        def worker():
            cmd = [sys.executable, INSTALLER] + args + ["--progress", "--local-port", port,
                                                        "--password", self.pw_var.get()]
            if serial:
                cmd += ["--serial", serial]
            try:
                if self.force_compat.get():
                    cmd.append("--force-compat")
            except Exception:
                pass

            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            try:
                p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 env=env, creationflags=SUBPROC_FLAGS)
                phase = None
                for raw in p.stdout:
                    line = _dec(raw).rstrip()
                    if line.startswith("PROGRESS\t"):
                        try:
                            pct = int(line.split("\t")[1])
                        except (IndexError, ValueError):
                            continue
                        self.after(0, lambda v=pct: self._set_progress(v))
                        continue
                    if line.startswith("PHASE\t"):
                        phase = line.split("\t", 1)[1].strip()
                        if phase == "推送":
                            self.after(0, lambda: self._phase("推送到设备 0%", 0))
                        elif phase == "完成":
                            self.after(0, self._progress_finish)
                        else:
                            self.after(0, lambda ph=phase: self._phase(ph + "…", 0, busy=True))
                        continue
                    if line.startswith("["):
                        if line.startswith("[5/6]"):
                            phase = "push"
                            self.after(0, lambda: self._phase("推送到设备 0%", 0))
                        elif line.startswith("[6/6]") or line.startswith("[OK] 安装校验通过"):
                            phase = "dpkg"
                            self.after(0, lambda: self._phase("设备端处理中…", 0, busy=True))
                        elif phase is None and line.startswith("[1/6]"):
                            phase = "prep"
                            self.after(0, lambda: self._phase("解包与签名…", 0, busy=True))
                    self.say(line)
                if p.wait() == 0:
                    self.after(0, self._progress_finish)
                else:
                    self.after(0, lambda: self._phase("操作失败，请查看日志"))
                    self.say("[失败] 操作退出码 %d" % p.returncode)
            except Exception as e:
                self.after(0, lambda: self._phase("操作失败，请查看日志"))
                self.say("失败：%s" % e)
            if on_done:
                self.after(0, on_done)
        threading.Thread(target=worker, daemon=True).start()

    def install(self):
        raw = self.ipa_var.get().strip()
        files = [p for p in raw.split(";") if p and os.path.isfile(p)]
        if not files:
            messagebox.showwarning("提示", "请选择有效的 ipa 文件")
            return
        if not self.tunnel_started and not messagebox.askyesno("提示", "隧道还没启动，仍要继续吗？"):
            return
        self.btn_install.state(["disabled"])
        self.say("=== 开始处理 %d 个应用 ===" % len(files))
        self._run(files, on_done=lambda: (self.btn_install.state(["!disabled"]), self.list_apps()))

    def list_apps(self):
        def clear():
            self.apptree.delete(*self.apptree.get_children())
            self._apps_all = []
        self.after(0, clear)

        def collect():
            cmd = [sys.executable, INSTALLER, "--list", "--local-port", self.port_var.get().strip()]
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            try:
                cmd += ["--password", self.pw_var.get()]
                result = subprocess.run(cmd, capture_output=True, env=env, creationflags=SUBPROC_FLAGS)
                if result.returncode:
                    self.say("[失败] 读取应用列表失败：" + _dec(result.stdout + result.stderr).strip())
                    return
                out = result.stdout
                rows = []
                for line in _dec(out).splitlines():
                    if line.startswith("APP\t"):
                        parts = line.split("\t")
                        if len(parts) >= 4:
                            rows.append((parts[3], parts[1], parts[2]))   # 名称, 包名, 版本
                self.after(0, lambda: self._set_apps(rows))
                self.say("已刷新已装应用列表（%d 个）" % len(rows))
            except Exception as e:
                self.say("列出失败：%s" % e)

        threading.Thread(target=collect, daemon=True).start()

    def _set_apps(self, rows):
        self._apps_all = rows
        self.filter_apps()

    def sort_by(self, col):
        """点表头排序：同一列再点一次切换升降序。"""
        if self._sort_col == col:
            self._sort_rev = not self._sort_rev
        else:
            self._sort_col = col
            self._sort_rev = False
        for c, base in (("name", "应用名称"), ("pkg", "包名"), ("ver", "版本")):
            label = base + (" ▼" if (c == self._sort_col and self._sort_rev)
                            else (" ▲" if c == self._sort_col else ""))
            self.apptree.heading(c, text=label)
        self.filter_apps()

    def filter_apps(self):
        """按搜索框过滤（匹配应用名称或包名，忽略大小写）"""
        if not hasattr(self, "apptree"):
            return
        key = (self.search_var.get() or "").strip().lower()
        self.apptree.delete(*self.apptree.get_children())
        rows = list(self._apps_all)
        if self._sort_col is not None:
            idx = {"name": 0, "pkg": 1, "ver": 2}[self._sort_col]
            rows.sort(key=lambda r: (r[idx] or "").lower(), reverse=self._sort_rev)
        shown = 0
        for name, pkg, ver in rows:
            if key and key not in name.lower() and key not in pkg.lower():
                continue
            self.apptree.insert("", "end", values=(name, pkg, ver))
            shown += 1
        total = len(self._apps_all)
        if hasattr(self, "count_label"):
            self.count_label.configure(
                text=("共 %d 个，显示 %d 个" % (total, shown)) if key else ("共 %d 个" % total))

    def uninstall_app(self):
        sel = self.apptree.selection()
        if not sel:
            messagebox.showwarning("提示", "请先在列表里选中应用（可按住 Ctrl 多选）")
            return
        pkgs = []
        names = []
        for item in sel:
            vals = self.apptree.item(item, "values")
            if vals and len(vals) >= 2:
                names.append(vals[0])
                pkgs.append(vals[1])
        if not pkgs:
            return
        msg = "确定卸载以下 %d 个应用？\n\n%s" % (len(pkgs), "\n".join(names))
        if not messagebox.askyesno("确认", msg):
            return
        self.say("卸载 %d 个应用 …" % len(pkgs))
        self._run(["--uninstall"] + pkgs, on_done=self.list_apps)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        r = U.list_devices()
        print("devices:", len((r or {}).get("DeviceList", [])))
        for d in (r or {}).get("DeviceList", []):
            print(" ", d.get("DeviceID"), d.get("Properties", {}).get("SerialNumber"))
        sys.exit(0)
    App().mainloop()
