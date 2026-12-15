# appinstall-ios2

iPhone OS 2.x 的 Windows 应用安装工具。USB 直连，ad-hoc 签名后打成 deb，用 dpkg 装进 /Applications。

---

## 简体中文

### 为什么安装、卸载都得连着电脑

iPhone OS 2.x 的内核对代码签名查得很严：签名不对或没签名的二进制，加载时会被内核直接杀掉。这个系统上又没有可靠的应用放行机制——替换 libmis 或 MobileInstallation 的 AppSync 补丁，实测会让 ad-hoc 应用被内核杀掉，甚至开机卡苹果 logo。所以第三方应用只能走“固化”的方式：在电脑上重新做 ad-hoc 签名、打成 deb，用 dpkg 装进 /Applications。设备本身没有安装入口，装和卸都靠这台电脑完成。

这也是本工具存在的原因：USB 直连设备，签名、打包、安装、卸载一条龙。

### 前置条件

1. 设备已越狱，步骤见 docs/jailbreak.md
2. 设备上装了 OpenSSH 插件，即 deb 目录下的 openssh-ios2_6.7p1-2_iphoneos-arm.deb（工具全程通过 USB 隧道走 SSH 操作设备）。常见做法是用爱思助手 i4Tools 把 deb 放进 /var/root/Media/Cydia/AutoInstall/ 然后重启，设备会自动装好；用 Cydia 或 dpkg -i 也可以。默认账号 root，密码 alpine
3. 电脑上有 Apple Mobile Device Service（iTunes 或单独装 Apple Mobile Device Support）。iTunes 10.7、12 都试过，跟 iTunes 版本没关系，只要 127.0.0.1:27015 连得上就行

### 支持的设备

只处理下面四款机型，其它机型连上会直接跳过，不做任何改动：

| 机型 | 型号标识 |
|---|---|
| iPhone 2G | iPhone1,1 |
| iPhone 3G | iPhone1,2 |
| iPod touch 1G | iPod1,1 |
| iPod touch 2G | iPod2,1 |

### 下载

去 Releases 下载最新版本的 AppSync_iOS2_版本号.zip。里面带了精简 Python 3.9、plink 和 pscp、OpenSSH deb 和 QuickPwn；redsn0w 不在开源包内，按下面「越狱工具」的上游链接下载。解压后双击 打开自签工具.bat 即可使用。每个版本改了什么写在对应的 Release 里。

仓库 tools 目录下是同一份安装器源码，想自己跑需要 Python 3.9 以上（只用标准库），plink 和 pscp 也在 tools 目录里。

### 界面操作

- 先点「刷新」选设备，再点「浏览…」选 IPA（可以多选）
- 点「启动 USB 隧道」，连上之后点「签名并安装」；多个包依次处理，最后统一刷新桌面
- 下方是已装应用列表：搜索框、点表头排序（应用名称、包名、版本）、Ctrl 多选卸载、双击卸载
- 进度条按阶段切换：解包、签名、打包时是滚动条；推送到设备显示 0 到 100 的真实百分比；设备端 dpkg 解包时又是滚动条
- 「允许不兼容版本」复选框等同于命令行参数 --force-compat

### 命令行

```
python tools\install_ipa.py a.ipa b.ipa          # 批量安装
python tools\install_ipa.py --list               # 列出本工具装的应用
python tools\install_ipa.py --uninstall app-com.xxx.yyy
python tools\install_ipa.py --init --force       # 重新初始化设备
python tools\install_ipa.py --env                # 环境检查
python tools\install_ipa.py a.ipa --force-compat # 忽略版本检查
python tools\usbmux.py list                      # 列出设备
python tools\usbmux.py fwd 序列号 22 2223        # 手动起隧道
```

### 对 IPA 做了什么

1. 解包，读 Info.plist
2. 兼容检查：MinimumOSVersion 高于设备系统就拒绝，除非加 --force-compat
3. 去掉 SignerIdentity、SignerPkgName、CydiaInstalled 这类破解标记
4. 图标格式修复（见下文）
5. 读取原签名，重新做 ad-hoc 签名并处理 entitlements
6. 打成 app-包名 的 deb，经 SSH 通道传到设备，后台执行 dpkg -i（USB 断线也不会打断安装）
7. 校验 dpkg 记录和可执行文件，修正属主与存档软链，刷新桌面

### 设备初始化

工具连上设备后会做一次初始化检查，结果按序列号记住（初始化逻辑版本变化或手动点「初始化设备」时会重做）：

- 建立 /var/mobile/Documents（属主 mobile）和 /var/mobile/AppData
- 检查 sshd 的日志文件与进程
- 确认 /Library/Keychains 指向 /private/var/Keychains：iOS 2 的 Security.framework 通过这个路径找钥匙串数据库，缺了它所有钥匙串读写都会报 -25291

### 存档

应用装在 /Applications（User 容器在这类越狱设备上 SpringBoard 会拒绝启动），但数据目录做了软链：

```
/Applications/App.app/Documents -> /var/mobile/AppData/包名/Documents
/Applications/App.app/Library   -> /var/mobile/AppData/包名/Library
/Applications/App.app/tmp       -> /var/mobile/AppData/包名/tmp
```

初始化时还会把 /var/mobile/Documents 的属主设为 mobile。PvZ 这类游戏要这两件事都做到才能正常存档。重装只覆盖 .app，存档不受影响。

### 图标

iOS 2 的 SpringBoard 不做圆角遮罩，系统图标的圆角是烘焙在 PNG 里的。这个工具不改应用图标的图案，方图就保持方图。

唯一自动处理的是格式问题：测试的机器上只有极少数图标是 CgBI 加 Adam7 隔行 PNG（iBeer、MX Mayhem），iOS 2 解码会花屏。安装器打包前会把它们转成标准非隔行 PNG，尺寸、像素内容不变。

### 设备记忆

初始化状态按序列号记在工具运行目录根的 state.json 里（不在 tools 目录里，也不打进 zip）。升级或覆盖 tools 不会丢，不同副本、不同电脑互不干扰。记录里带初始化流程版本号，只有初始化或安装层逻辑改动才需要重新初始化。

### 日志

tools/logs 目录下有两种：install 开头的日志记录命令行和安装动作（执行的命令与返回码），gui 开头的日志是界面自己的输出。

### 实测过的坑

- 替换 libmis 或 MobileInstallation 的 AppSync 补丁不要用：实测会导致 ad-hoc 应用被内核杀掉，甚至开机卡苹果 logo
- 应用要装 /Applications，装进 /var/mobile/Applications/UUID 这样的容器目录会被 SpringBoard 拒绝启动
- 不是所有 IPA 都能跑：同一套签名、同一个路径下，有的能启动有的会被内核 SIGKILL，取决于二进制自身
- sshd-start.sh 带 CRLF 换行会导致 sshd 起不来（/dev/null 后面多了 \r）
- launchd 的 StandardErrorPath 必须是文件，指向目录会导致任务拒绝启动
- 有些游戏把图标角标写成 0，iOS 2 的 SpringBoard 也会画一个空圆点；这是系统行为，工具不处理

### 越狱工具

| 工具 | 适用 | 来源 |
|---|---|---|
| redsn0w 0.3 | iPod touch 2G（iPhone 2G、3G 也可用），固件 2.2.1 | GitHub 归档 [streemline/redsn0w](https://github.com/streemline/redsn0w)，Windows 版在 [Windows/redsn0w-win_0.3.zip](https://github.com/streemline/redsn0w/blob/master/Windows/redsn0w-win_0.3.zip) |
| QuickPwn 2.2.5-2 | iPhone 2G、3G、iPod touch 1G，固件 2.0.1 到 2.2.1 | 没有官方 GitHub 上游（iPhone Dev Team 当年闭源发布，原站已归档）；网上不好找，所以随开源发行包附带 |

redsn0w 是闭源第三方工具，不随开源包分发，按上表链接下载。DFU 步骤和注意事项见 docs/jailbreak.md。

### 许可

MIT。plink 和 pscp 来自 PuTTY 项目（MIT 许可）。

---

## English

### Why installing and uninstalling both need a PC

iPhone OS 2.x enforces code signing strictly: an unsigned or mis-signed binary gets killed by the kernel when it is loaded. There is no reliable app-allowance mechanism on this system either — the AppSync patch that replaces libmis or MobileInstallation got ad-hoc apps killed in our tests and once left a device stuck on the Apple logo. So third-party apps have to be “baked in”: re-signed ad-hoc on a PC, packed as a deb and installed into /Applications with dpkg. The device itself has no installer; both installing and removing are done from the PC.

That is what this tool does over USB: sign, pack, install, uninstall.

### Prerequisites

1. The device is jailbroken — see docs/jailbreak.md
2. The OpenSSH package is installed on the device, i.e. openssh-ios2_6.7p1-2_iphoneos-arm.deb under deb/ (the tool drives the device over SSH through a USB tunnel). A common way is to drop the deb into /var/root/Media/Cydia/AutoInstall/ with i4Tools (爱思助手) and reboot; Cydia or dpkg -i works too. Default login is root / alpine
3. Apple Mobile Device Service is running on the PC (iTunes, or Apple Mobile Device Support alone). Both iTunes 10.7 and 12 have been used; it is independent of the iTunes version — all that matters is 127.0.0.1:27015 being reachable

### Supported devices

Only these four models are handled. Any other model is ignored (the tool makes no changes):

| Device | Model ID |
|---|---|
| iPhone 2G | iPhone1,1 |
| iPhone 3G | iPhone1,2 |
| iPod touch 1G | iPod1,1 |
| iPod touch 2G | iPod2,1 |

### Download

Get the latest AppSync_iOS2_version.zip from Releases. It bundles a trimmed Python 3.9, plink and pscp, the OpenSSH deb and QuickPwn; redsn0w is not in the open-source package — get it from the upstream link under “Jailbreak tools” below. Unzip and double-click 打开自签工具.bat. What changed in each version is written in the matching Release.

The repo’s tools folder has the same installer source. Running from source needs Python 3.9 or newer (standard library only); plink and pscp are in tools too.

### GUI

- Click “刷新” to pick the device, then “浏览…” to choose IPA files (multi-select works)
- Click “启动 USB 隧道” (start USB tunnel), then “签名并安装” (sign and install). Packages are processed in sequence, followed by one SpringBoard refresh
- The installed-apps list below supports search, header-click sorting (name, bundle id, version), Ctrl multi-select and double-click to uninstall
- The progress bar changes per stage: indeterminate while unpacking, signing and packing; a real 0–100 percentage while uploading; indeterminate again during dpkg on the device
- The “允许不兼容版本” checkbox is the same as the --force-compat option

### CLI

```
python tools\install_ipa.py a.ipa b.ipa
python tools\install_ipa.py --list
python tools\install_ipa.py --uninstall app-com.xxx.yyy
python tools\install_ipa.py --init --force
python tools\install_ipa.py --env
python tools\install_ipa.py a.ipa --force-compat
python tools\usbmux.py list
python tools\usbmux.py fwd serial 22 2223
```

### What the installer does

1. Extracts the IPA and reads Info.plist
2. Checks MinimumOSVersion against the device OS; refuses unless --force-compat is given
3. Strips SignerIdentity, SignerPkgName and CydiaInstalled
4. Icon format fix (see below)
5. Reads the original signature, re-signs ad-hoc and rewrites entitlements
6. Builds an app-bundleid deb, uploads it over the SSH channel and runs dpkg -i detached (a USB drop does not kill the install)
7. Verifies the dpkg record and executable, fixes ownership and data symlinks, refreshes SpringBoard

### Device initialisation

After connecting, the tool runs an init check and remembers the result per serial number (it is redone when the init logic version changes or you press the init button):

- Creates /var/mobile/Documents (owned by mobile) and /var/mobile/AppData
- Checks the sshd log file and process
- Ensures /Library/Keychains points at /private/var/Keychains: iOS 2's Security.framework looks for the keychain database through that path, and without it every keychain call returns -25291

### Saves

Apps go into /Applications (user containers in /var/mobile/Applications/ are refused by SpringBoard on these jailbroken devices), but data dirs are symlinked:

```
/Applications/App.app/Documents -> /var/mobile/AppData/bundleid/Documents
/Applications/App.app/Library   -> /var/mobile/AppData/bundleid/Library
/Applications/App.app/tmp       -> /var/mobile/AppData/bundleid/tmp
```

Init also chowns /var/mobile/Documents to mobile. Games like PvZ need both to keep saves. Reinstalling only overwrites the .app; saves are untouched.

### Icons

SpringBoard on iOS 2 does not mask icons — the rounded corners are baked into Apple’s PNGs. This tool does not alter icon artwork; square icons stay square.

The only automatic handling is a format fix: on the machines we tested, only a handful of icons are CgBI + Adam7 interlaced PNGs (iBeer, MX Mayhem), which iOS 2 decodes into garbage. The installer converts them to standard non-interlaced PNGs before packing — same dimensions, same pixels.

### Device state

Per-device init state lives in state.json at the tool’s root (not inside tools, and not shipped in the zip). Updating or overwriting tools keeps it; separate copies or computers do not interfere. The record carries an init-revision number, so re-initialisation is only needed when that layer changes.

### Logs

Under tools/logs there are two kinds: install-*.log records installer runs (commands and return codes), gui-*.log is the GUI’s own output.

### Known pitfalls (all observed on hardware)

- Do not use the AppSync patch that replaces libmis or MobileInstallation. It got ad-hoc apps killed by the kernel and once left a device stuck on the Apple logo
- Apps must be installed in /Applications; user-container installs will not launch
- Some IPAs simply do not boot (kernel SIGKILL), depending on the binary itself
- A CRLF sshd-start.sh breaks sshd (a \r ends up after /dev/null)
- launchd’s StandardErrorPath must be a file, not a directory
- Some games write a zero icon badge; iOS 2’s SpringBoard still draws a dot for it. That is system behaviour and we leave it alone

### Jailbreak tools

| Tool | Works on | Where from |
|---|---|---|
| redsn0w 0.3 | iPod touch 2G (also iPhone 2G and 3G), firmware 2.2.1 | GitHub archive [streemline/redsn0w](https://github.com/streemline/redsn0w), Windows build at [Windows/redsn0w-win_0.3.zip](https://github.com/streemline/redsn0w/blob/master/Windows/redsn0w-win_0.3.zip) |
| QuickPwn 2.2.5-2 | iPhone 2G, 3G, iPod touch 1G, firmware 2.0.1 to 2.2.1 | No official GitHub upstream (iPhone Dev Team released it closed-source; the original site is gone). Hard to find online, so it ships with the open-source release |

redsn0w is a closed-source third-party tool and is not redistributed in the open-source package — download it from the link above. DFU steps and notes are in docs/jailbreak.md.

### License

MIT. plink and pscp come from the PuTTY project (MIT license).
