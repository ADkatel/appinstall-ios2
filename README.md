# appinstall-ios2 — iPhone OS 2.x 应用安装工具链

> 发行包文件名保持 `AppSync_iOS2.zip` 不变。

面向 **iPhone OS 2.x（armv6）** 老设备的 Windows 工具：不依赖 AppSync 补丁，用 ad-hoc 签名 + dpkg 直接把 IPA 装进 `/Applications`，并处理好存档目录、图标、版本兼容等老系统坑。

支持机型（**只处理这四款**，其它机型连上不碰）：

| 机型 | 标识 |
|---|---|
| iPhone 2G | `iPhone1,1` |
| iPhone 3G | `iPhone1,2` |
| iPod touch 1G | `iPod1,1` |
| iPod touch 2G | `iPod2,1` |

## 特性

- **USB 直连**：走 usbmux（`127.0.0.1:27015`），不需要 Wi-Fi，不需要 OpenSSH 以外的任何设备端组件
- **ad-hoc 重签名**：内置精简签名器，不需要证书；自动处理 entitlements
- **批量安装 / 卸载**：多选 IPA 依次处理，最后统一刷新桌面
- **存档目录修正**：应用的 `Documents/Library/tmp` 软链到 `/var/mobile/AppData/<bundle-id>/`，`/var/mobile/Documents` 归 `mobile` 可写
- **版本兼容检查**：读取 `MinimumOSVersion`，高于设备系统时拒绝安装（`--force-compat` 可强制）
- **自动修复隔行图标**：个别早期包的图标是 `CgBI + Adam7` 隔行 PNG，iOS 2 的 SpringBoard 解不了会花屏；打包前自动转成标准非隔行 PNG（像素不变）
- **界面**：设备列表、隧道心跳自愈、环境检查、可搜索/可排序的应用列表、上传进度条（按阶段显示百分比或滚动）
- **设备记忆**：初始化状态按序列号记在运行目录的 `state.json`（不进发布 zip），升级工具不会丢

## 目录结构

```
tools/install_ipa.py      安装器（签名 + 装包 + 存档目录修正 + 兼容检查 + 图标修复）
tools/appsync_gui.py      图形界面
tools/iconfix.py          图标 PNG 格式修复（CgBI 隔行 → 标准 PNG）
tools/ldid_lite.py        精简 ad-hoc 签名器
tools/usbmux.py           USB 端口转发（usbmux）
tools/afc2.py             SSH 不通时的文件读取通道（AFC2）
tools/envcheck.py         环境自检
tools/applog.py           日志初始化
tools/plink.exe pscp.exe  PuTTY 工具（Apache/MIT 许可，见文末）
deb/openssh-ios2*.deb     设备端 OpenSSH 包（装应用的 SSH 通道）
打开自签工具.bat          启动界面
docs/jailbreak.md         越狱步骤（redsn0w / QuickPwn / DFU 说明）
```

> 完整发布包（含精简 Python 3.9、越狱工具、OpenSSH deb）见 GitHub Releases 的 `AppSync_iOS2.zip`；仓库里只放源码和必要依赖。

## 运行要求

- Windows 10/11（x64）
- **Apple Mobile Device Service**（iTunes 或单独装 Apple Mobile Device Support），`127.0.0.1:27015` 可连接即可；iTunes 10.7 实测最稳
- Python 3.9+（仅用标准库；发布 zip 内自带精简 Python）
- 不需要任何第三方 Python 包

## 快速开始

1. 设备越狱（DFU、redsn0w / QuickPwn 步骤见 [docs/jailbreak.md](docs/jailbreak.md)；越狱工具本体在发行包的 `jailbreak/` 里，不随仓库分发）
2. 安装 `deb/openssh-ios2*.deb`（Cydia / 文件管理器 / `dpkg -i` 均可），默认 `root / alpine`
3. 双击 `打开自签工具.bat`
4. 选设备 → 选 IPA（可多选）→ 点「启动 USB 隧道」→ 点「签名并安装」

命令行等价：

```
python tools\install_ipa.py a.ipa b.ipa          # 批量安装
python tools\install_ipa.py --list               # 列出本工具装的应用
python tools\install_ipa.py --uninstall app-com.xxx.yyy
python tools\install_ipa.py --init --force       # 重新初始化设备
python tools\install_ipa.py --env                # 环境检查
python tools\install_ipa.py a.ipa --force-compat # 忽略版本检查强制装
python tools\usbmux.py list                      # 列设备
python tools\usbmux.py fwd <序列号> 22 2223      # 手动起隧道
```

## 安装器对一个 IPA 做了什么

1. 解包 IPA，读取 `Info.plist`
2. 读取原签名信息（requirements / entitlements）
3. 兼容检查：`MinimumOSVersion` 高于设备系统 → 默认拒绝；`--force-compat` 可强制
4. 移除 `SignerIdentity` / `SignerPkgName` / `CydiaInstalled` 等破解包标记
5. 图标格式修复：`CgBI + Adam7` 隔行 PNG → 标准非隔行 PNG
6. ad-hoc 重签名，打成 `app-<bundle-id>` deb，通过 SSH 通道推送到设备，`dpkg -i`（后台执行，防 USB 断线丢失）
7. 校验 dpkg 记录 + 可执行文件存在；修正属主和存档软链；刷新桌面

设备端约束与原因：

- 应用装 `/Applications`（User 容器在这类越狱设备上 SpringBoard 会拒绝启动）
- **不使用** AppSync 补丁（替换 libmis / MobileInstallation）——实测会导致应用被内核杀、甚至开机黑苹果
- 部分 IPA 本身就无法启动（取决于二进制），与安装器无关

## 图标说明

iOS 2 的 SpringBoard **不做圆角遮罩**，系统图标圆角是烘焙在 PNG 里的。本项目**不改动应用图标的图案**。

唯一自动处理的是**格式问题**：早期个别 App Store 包的图标是 `CgBI + Adam7` 隔行 PNG，iOS 2 解不了会显示花屏。经统计全设备仅 iBeer、MX Mayhem 两个图标属于这种格式；转换后正常。

## 设备记忆

`state.json` 放在工具运行目录根（`AppSync_iOS2/state.json`），不在 `tools/` 里，也不打进 zip：

- 升级/覆盖 `tools/` 不会丢
- 不同副本、不同电脑互不干扰
- 记录里带初始化流程版本号，只有初始化/安装层逻辑改动需要重新初始化

## 排错

| 现象 | 处理 |
|---|---|
| 连不上设备 | 设备上 `ps ax \| grep sshd`；`cat /var/log/sshd.log` |
| sshd 起不来 | 脚本 CRLF 换行会导致 `/dev/null\r` 报错，必须用 LF |
| 端口 22 不通但 2222 通 | 换端口；工具支持 `--local-port` 和备用监听 |
| SSH 完全不通 | `python tools\afc2.py cat /var/log/sshd.log` 读设备日志 |
| 应用能玩但没存档 | `python tools\install_ipa.py --init --force`，确认 `/var/mobile/Documents` 属主是 `mobile` |
| 上传进度 100% 后停一会 | 正常：dpkg 在设备端解包很慢，界面会切到「设备安装」滚动状态 |
| 图标花屏 | 安装器会自动修隔行 PNG；老应用重装一次即可 |

## 许可

MIT。`plink.exe` / `pscp.exe` 来自 PuTTY 项目（MIT 许可）。
