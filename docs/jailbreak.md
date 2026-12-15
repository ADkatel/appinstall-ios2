# 越狱工具说明 / Jailbreak notes

## 中文

这个工具链只处理 iPhone OS 2.x 的四款设备：iPhone 2G、iPhone 3G、iPod touch 1G、iPod touch 2G。越狱工具本体不放在仓库里，开源发行包只附带 QuickPwn（网上不好找）；redsn0w 是闭源第三方工具，请从下面的 GitHub 归档链接下载。

| 工具 | 适用设备 | 固件 | 来源 |
|---|---|---|---|
| redsn0w 0.3 | iPod touch 2G（iPhone 2G、3G 也可用），iPod2,1 用这个 | 2.2.1 | GitHub 归档 [streemline/redsn0w](https://github.com/streemline/redsn0w)，Windows 版在 [Windows/redsn0w-win_0.3.zip](https://github.com/streemline/redsn0w/blob/master/Windows/redsn0w-win_0.3.zip) |
| QuickPwn 2.2.5-2 | iPhone 2G、3G、iPod touch 1G（不支持 iPod touch 2G） | 2.0.1 到 2.2.1 | 没有官方 GitHub 上游。iPhone Dev Team 当年闭源发布，原站已归档；发行包里的 jailbreak/QuickPwn-2.2.5-2 是流传的那一版 |

### A. redsn0w 0.3（iPod touch 2G 2.2.1）

私有完整包里已经有 jailbreak/redsn0w-0.3 目录。开源发行包不含它，请先从上面的链接下载 redsn0w-win_0.3.zip，解压得到同样的目录。里面有 redsn0w.exe、libusb0.dll、README.txt，三个文件必须放在同一目录。

准备：

- 原版固件 iPod2,1_2.2.1_5H11a_Restore.ipsw（越狱过程要用）
- 数据线直连电脑，别过 USB Hub
- 关掉 iTunes（驱动留着就行）
- 如果 redsn0w.exe 起不来，先装驱动：设备管理器里让 iPod 用 libusb0 驱动

步骤：

1. 进 DFU 模式：按住电源键 2 秒，不松手同时按住 Home 键 10 秒，松开电源键、继续按 Home 键 15 秒。屏幕全黑、电脑提示发现新硬件就是 DFU。
2. 双击 redsn0w.exe
3. 选固件，指向 iPod2,1_2.2.1_5H11a_Restore.ipsw
4. 勾选 Install Cydia（要包管理器）和 Verbose boot（可选）
5. 按向导走，工具会自己上传引导并完成越狱
6. 重启后桌面出现 Cydia 就成了

越狱之后：

- 默认 root 密码 alpine
- 接着装 deb 目录下的 openssh-ios2_6.7p1-2_iphoneos-arm.deb。最省事的做法是用爱思助手 i4Tools 的文件管理把 deb 拷进 /var/root/Media/Cydia/AutoInstall/，重启后自动安装；用 Cydia 装或 dpkg -i 也行
- SSH 通了才能用安装器

### B. QuickPwn 2.2.5-2

目录是 jailbreak/QuickPwn-2.2.5-2，里面一个 QuickPwn.exe 加一个 README.txt。

只适用于 iPhone 2G、iPhone 3G、iPod touch 1G，iPod touch 2G 别用，用 redsn0w。

步骤：

1. 先用 iTunes 把设备恢复到对应固件（2.0.1 到 2.2.1）
2. 关掉 iTunes
3. 双击 QuickPwn.exe，按向导选 ipsw
4. 勾选 Cydia（Installer 可选）
5. 按提示进 DFU，等它完成

### 常见问题

| 现象 | 处理 |
|---|---|
| redsn0w 提示找不到设备 | 确认在 DFU（屏幕全黑），换 USB 口，直连不用 Hub |
| redsn0w 卡在 Waiting for device | 缺 libusb 驱动，或者设备在恢复模式而不是 DFU |
| 越狱后白苹果 | 用 iTunes 恢复固件重来，注意选对 ipsw |
| 越狱后又刷了固件 | 要重新越狱，OpenSSH 的 deb 也要重装 |
| Cydia 打不开、源失效 | 老设备的源基本失效了，直接 dpkg -i 装本地 deb 更可靠 |

---

## English

This toolchain only handles four iPhone OS 2.x devices: iPhone 2G, iPhone 3G, iPod touch 1G and iPod touch 2G. The jailbreak binaries are not in this repo. The open-source release only bundles QuickPwn (hard to find online); redsn0w is a closed-source third-party tool — download it from the GitHub archive link below.

| Tool | Works on | Firmware | Source |
|---|---|---|---|
| redsn0w 0.3 | iPod touch 2G (also iPhone 2G and 3G); use this for iPod2,1 | 2.2.1 | GitHub archive [streemline/redsn0w](https://github.com/streemline/redsn0w), Windows build at [Windows/redsn0w-win_0.3.zip](https://github.com/streemline/redsn0w/blob/master/Windows/redsn0w-win_0.3.zip) |
| QuickPwn 2.2.5-2 | iPhone 2G, 3G, iPod touch 1G (not iPod touch 2G) | 2.0.1 to 2.2.1 | No official GitHub upstream. Released closed-source by the iPhone Dev Team; the original site is gone. The build in the release under jailbreak/QuickPwn-2.2.5-2 is that version |

### redsn0w 0.3 (iPod touch 2G, 2.2.1)

The private full package already has the jailbreak/redsn0w-0.3 folder. The open-source release omits it — download redsn0w-win_0.3.zip from the link above first and unzip it into the same folder. It contains redsn0w.exe, libusb0.dll and README.txt; keep all three together.

Prep:

- Stock firmware iPod2,1_2.2.1_5H11a_Restore.ipsw (the jailbreak needs it)
- Direct USB, no hub
- Close iTunes (keep the drivers)
- If redsn0w.exe will not start, install the libusb0 driver for the iPod in Device Manager

Steps:

1. Enter DFU mode: hold Sleep for 2 seconds, keep holding and add Home for 10 seconds, then release Sleep and keep Home for 15 seconds. A black screen and a "new hardware" prompt mean DFU.
2. Double-click redsn0w.exe
3. Point it at iPod2,1_2.2.1_5H11a_Restore.ipsw
4. Tick Install Cydia (you need a package manager) and optionally Verbose boot
5. Follow the wizard; it uploads the ramdisk and finishes the jailbreak
6. After reboot, Cydia should be on the home screen

Afterwards:

- The default root password is alpine
- Install openssh-ios2_6.7p1-2_iphoneos-arm.deb from the deb folder. The easiest way is to copy the deb into /var/root/Media/Cydia/AutoInstall/ with i4Tools (爱思助手) and reboot — it installs on boot. Installing from Cydia or running dpkg -i also works
- SSH has to work before the installer can do anything

### QuickPwn 2.2.5-2

The folder is jailbreak/QuickPwn-2.2.5-2, containing QuickPwn.exe and README.txt.

Only for iPhone 2G, iPhone 3G and iPod touch 1G. Do not use it on iPod touch 2G; use redsn0w there.

Steps:

1. Restore the device to the matching firmware (2.0.1 to 2.2.1) with iTunes
2. Close iTunes
3. Double-click QuickPwn.exe and pick the ipsw in the wizard
4. Tick Cydia (Installer is optional)
5. Follow the DFU prompts and wait for it to finish

### Troubleshooting

| Problem | Fix |
|---|---|
| redsn0w cannot find the device | Confirm it is in DFU (black screen), try another USB port, no hub |
| Stuck at "Waiting for device" | Missing libusb driver, or the device is in recovery mode rather than DFU |
| Stuck on the Apple logo after jailbreak | Restore with iTunes and redo, make sure the ipsw is correct |
| Reflashed the firmware later | Jailbreak again and reinstall the OpenSSH deb |
| Cydia will not load or its repos are dead | Install the local deb with dpkg -i instead |
