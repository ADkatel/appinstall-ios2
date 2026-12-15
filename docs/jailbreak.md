# 越狱工具说明 / Jailbreak notes

## 中文

本工具链只处理 iPhone OS 2.x 的四款设备：iPhone 2G / 3G、iPod touch 1G / 2G。越狱工具本体不放在仓库里：开源发行包只附带 QuickPwn（网上不好找），redsn0w 是闭源第三方工具，请按上表链接从 GitHub 归档下载。下面也给出能找到的上游来源。

| 工具 | 适用设备 | 固件 | 来源 |
|---|---|---|---|
| **redsn0w 0.3** | iPod touch 2G（iPhone 2G/3G 也可用），**iPod2,1 用这个** | 2.2.1 | GitHub 归档：[streemline/redsn0w](https://github.com/streemline/redsn0w) → [`Windows/redsn0w-win_0.3.zip`](https://github.com/streemline/redsn0w/blob/master/Windows/redsn0w-win_0.3.zip) |
| **QuickPwn 2.2.5-2** | iPhone 2G / 3G、**iPod touch 1G**（不支持 iPod touch 2G） | 2.0.1 ~ 2.2.1 | 没有官方 GitHub 上游。iPhone Dev Team 当年闭源发布、原站已归档；发行包里的 `jailbreak/QuickPwn-2.2.5-2/` 是流传的那一版 |

### A. redsn0w 0.3（iPod touch 2G 2.2.1）

目录：私有完整包里的 `jailbreak/redsn0w-0.3/`。开源发行包不含它，请先从上面的链接下载 `redsn0w-win_0.3.zip`，解压得到这个目录。里面有 `redsn0w.exe`、`libusb0.dll`、`README.txt`，**三个文件必须放在同一目录**。

准备：

- 原版固件 `iPod2,1_2.2.1_5H11a_Restore.ipsw`（越狱过程要用）
- 数据线直连电脑，别过 USB Hub
- 关掉 iTunes（驱动留着就行）
- 如果 `redsn0w.exe` 起不来，先装驱动：设备管理器里让 iPod 用 `libusb0` 驱动

步骤：

1. 进 **DFU 模式**：按住电源键 2 秒 → 不松手同时按住 Home 键 10 秒 → 松开电源键、继续按 Home 键 15 秒。屏幕全黑、电脑提示发现新硬件就是 DFU。
2. 双击 `redsn0w.exe`
3. 选固件，指向 `iPod2,1_2.2.1_5H11a_Restore.ipsw`
4. 勾 **Install Cydia**（要包管理器）和 **Verbose boot**（可选）
5. 按向导走，工具会自己上传引导并完成越狱
6. 重启后桌面出现 Cydia 就成了

越狱之后：

- 默认 root 密码 `alpine`
- 接着装 `deb/openssh-ios2_6.7p1-2_iphoneos-arm.deb`。最省事的做法是用爱思助手（i4Tools）的文件管理把 deb 拷进 `/var/root/Media/Cydia/AutoInstall/`，重启后自动安装；Cydia 本地安装或 `dpkg -i` 也行
- SSH 通了才能用安装器

### B. QuickPwn 2.2.5-2

目录：`jailbreak/QuickPwn-2.2.5-2/`，一个 `QuickPwn.exe` 加 `README.txt`。

只适用于 **iPhone 2G / iPhone 3G / iPod touch 1G**，**iPod touch 2G 别用**，用 redsn0w。

步骤：

1. 先用 iTunes 把设备恢复到对应固件（2.0.1 ~ 2.2.1）
2. 关 iTunes
3. 双击 `QuickPwn.exe`，按向导选 ipsw
4. 勾 Cydia（Installer 可选）
5. 按提示进 DFU，等它完成

### 常见问题

| 现象 | 处理 |
|---|---|
| redsn0w 提示找不到设备 | 确认在 DFU（屏幕全黑），换 USB 口，直连不用 Hub |
| redsn0w 卡在 "Waiting for device" | 缺 libusb 驱动，或者设备在恢复模式而不是 DFU |
| 越狱后白苹果 | 用 iTunes 恢复固件重来，注意选对 ipsw |
| 越狱后刷固件 | 要重新越狱，OpenSSH 的 deb 也要重装 |
| Cydia 打不开 / 源失效 | 老设备源基本失效了，直接 `dpkg -i` 装本地 deb 更可靠 |

---

## English

This toolchain only handles four iPhone OS 2.x devices: iPhone 2G / 3G and iPod touch 1G / 2G. The jailbreak binaries are not in this repo: the open-source release only bundles QuickPwn (hard to find online); redsn0w is a closed-source third-party tool — download it from the GitHub archive link above. Upstream where one exists:

| Tool | Works on | Firmware | Source |
|---|---|---|---|
| **redsn0w 0.3** | iPod touch 2G (also iPhone 2G/3G); **use this for iPod2,1** | 2.2.1 | GitHub archive: [streemline/redsn0w](https://github.com/streemline/redsn0w) → [`Windows/redsn0w-win_0.3.zip`](https://github.com/streemline/redsn0w/blob/master/Windows/redsn0w-win_0.3.zip) |
| **QuickPwn 2.2.5-2** | iPhone 2G / 3G, **iPod touch 1G** (not iPod touch 2G) | 2.0.1–2.2.1 | No official GitHub upstream. Released closed-source by the iPhone Dev Team; original site is gone. The `jailbreak/QuickPwn-2.2.5-2/` in the release is that build |

### redsn0w 0.3 (iPod touch 2G, 2.2.1)

`jailbreak/redsn0w-0.3/` exists in the private full package. The open-source release omits it — download `redsn0w-win_0.3.zip` from the link above first and unzip it into that folder. It contains `redsn0w.exe`, `libusb0.dll` and `README.txt` — keep all three together.

Prep:

- Stock firmware `iPod2,1_2.2.1_5H11a_Restore.ipsw`
- Direct USB, no hub
- Close iTunes (keep the drivers)
- If redsn0w won't start, install the `libusb0` driver for the iPod in Device Manager

Steps:

1. Enter **DFU mode**: hold Sleep 2s → keep holding and add Home for 10s → release Sleep, keep Home 15s. Black screen + "new hardware" prompt means DFU.
2. Run `redsn0w.exe`
3. Point it at the 2.2.1 ipsw
4. Tick **Install Cydia** (and optionally **Verbose boot**)
5. Follow the wizard
6. After reboot, Cydia should be on the home screen

Afterwards:

- Default root password is `alpine`
- Install `deb/openssh-ios2_6.7p1-2_iphoneos-arm.deb`. The easiest route is to copy the deb into `/var/root/Media/Cydia/AutoInstall/` with 爱思助手 (i4Tools) and reboot — it installs on boot. Cydia local install or `dpkg -i` also work
- The installer needs SSH working

### QuickPwn 2.2.5-2

`jailbreak/QuickPwn-2.2.5-2/` has `QuickPwn.exe` and `README.txt`.

iPhone 2G / 3G and iPod touch 1G only — **not** iPod touch 2G.

1. Restore to 2.0.1–2.2.1 with iTunes
2. Close iTunes
3. Run `QuickPwn.exe`, pick the ipsw
4. Tick Cydia (Installer optional)
5. Follow the DFU prompts and wait

### Troubleshooting

| Problem | Fix |
|---|---|
| redsn0w doesn't see the device | Confirm DFU (black screen), try another USB port, no hub |
| Stuck at "Waiting for device" | Missing libusb driver, or the device is in recovery mode rather than DFU |
| Stuck on the Apple logo after jailbreak | Restore with iTunes and redo, check the ipsw |
| Reflashed later | Jailbreak again and reinstall the OpenSSH deb |
| Cydia won't load / old repos dead | Use `dpkg -i` with the local deb instead |
