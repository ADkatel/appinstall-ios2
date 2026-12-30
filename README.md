# appinstall-ios2

[中文](README.md) | [English](README.en.md)

面向 iPhone OS 2.x 的 Windows 应用安装工具。通过 USB 隧道连接已越狱设备，对 IPA 执行 ad-hoc 重签名、打包为 deb，再由设备端 `dpkg` 安装。应用本体放在 `/private/var` 大分区，`/Applications` 下放一个指过去的软链入口。

## 项目状态

| 项目 | 说明 |
|---|---|
| 目标系统 | iPhone OS 2.x |
| 支持设备 | iPhone 2G、iPhone 3G、iPod touch 1G、iPod touch 2G |
| 主机环境 | Windows；发布包内置精简 Python 3.9、plink 与 pscp |
| 设备连接 | usbmux / USB 隧道至 SSH（默认 `root` / `alpine`） |
| 安装位置 | `/private/var/mobile/AppData/<包名>/`（`/Applications` 下为入口软链） |
| 当前版本 | 见 [Releases](https://github.com/ADkatel/appinstall-ios2/releases) |
| 许可 | MIT |

## 设计背景

iPhone OS 2.x 内核对代码签名执行严格校验：未签名或签名无效的二进制在加载时会被内核终止。该系统同样缺少可靠的应用放行机制；在实机测试中，替换 `libmis` 或 `MobileInstallation` 的 AppSync 补丁会导致 ad-hoc 应用被内核终止，严重时设备会停留在 Apple logo。

因此，第三方应用的可行路径是在 PC 上完成 ad-hoc 签名、打包为 deb，再通过 `dpkg` 安装至 `/Applications`。设备本身不提供安装入口，安装与卸载均由 PC 工具完成。

本项目通过 USB 隧道访问设备，在主机侧完成签名与打包，在设备侧完成安装与卸载。

## 工作流

```text
Windows PC
  -> usbmux / USB 隧道 -> SSH
  -> IPA 解析 -> 兼容性检查 -> ad-hoc 重签名 -> deb 打包
  -> 上传至设备 -> dpkg -i -> /private/var/mobile/AppData/<包名>/（/Applications 下软链）
```

## 前置条件

1. 设备已完成越狱，步骤见 [docs/jailbreak.md](docs/jailbreak.md)。
2. 设备已安装 OpenSSH 插件，即 `deb/openssh-ios2_6.7p1-2_iphoneos-arm.deb`。工具通过 USB 隧道上的 SSH 与设备通信。常见安装方式包括：使用爱思助手 i4Tools 将 deb 放入 `/var/root/Media/Cydia/AutoInstall/` 后重启，或通过 Cydia、`dpkg -i` 安装。默认账号为 `root`，默认密码为 `alpine`。
3. PC 上正在运行 Apple Mobile Device Service（iTunes 或单独安装 Apple Mobile Device Support）。已在 iTunes 10.7 与 iTunes 12 环境下测试；具体 iTunes 版本不影响使用，关键是 `127.0.0.1:27015` 可以连接。

## 支持的设备

工具仅处理以下机型。其他机型连接后会被忽略，不会执行任何改动。

| 机型 | 型号标识 |
|---|---|
| iPhone 2G | `iPhone1,1` |
| iPhone 3G | `iPhone1,2` |
| iPod touch 1G | `iPod1,1` |
| iPod touch 2G | `iPod2,1` |

## 下载与运行

请从 [Releases](https://github.com/ADkatel/appinstall-ios2/releases) 下载最新版本的 `AppSync_iOS2_<版本>.zip`。发布包包含精简 Python 3.9、plink、pscp、OpenSSH deb 与 QuickPwn；`redsn0w` 不在开源发布包内，需要按“越狱工具”一节的上游链接单独获取。

解压后双击 `打开自签工具.bat` 即可启动。各版本变更记录见对应的 Release。

仓库的 `tools/` 目录包含同一份安装器源码。从源码运行时需要 Python 3.9 或更高版本，且只使用标准库；`plink` 与 `pscp` 同样位于 `tools/` 目录。

## 图形界面

- 点击“刷新”选择设备，再点击“浏览…”选择 IPA；支持多选。
- 点击“启动 USB 隧道”；连接建立后点击“签名并安装”。多个安装包会依次处理，最后统一刷新一次桌面。
- 下方已安装应用列表支持搜索、点击表头排序（应用名称、包名、版本）、Ctrl 多选卸载，以及双击卸载。
- 进度条按阶段切换：解包、签名与打包阶段为滚动条；上传至设备阶段显示 0–100 的真实百分比；设备端 `dpkg` 解包阶段再次切换为滚动条。
- “允许不兼容版本”复选框等同于命令行参数 `--force-compat`。
- 设备下拉框下面会显示设备摘要：机型、iOS 版本、系统分区与应用分区剩余空间（启动 USB 隧道后刷新）。
- 设备下拉框只列出受支持的设备：iPhone 2G / 3G、iPod touch 1G / 2G，且系统为 iOS 2.x。iPhone 3GS 及以后机型、iOS 3 及以上的设备会被过滤掉，不出现在列表里（按 usbmux ProductID + lockdown 的 ProductVersion 判断）。

## 命令行

```text
python tools\install_ipa.py a.ipa b.ipa          # 批量安装
python tools\install_ipa.py --list               # 列出本工具安装的应用
python tools\install_ipa.py --info               # 显示设备摘要（机型 / iOS 版本 / 分区剩余空间）
python tools\install_ipa.py --migrate            # 旧布局应用迁到 /private/var 并重建入口软链
python tools\install_ipa.py --uninstall app-com.xxx.yyy
python tools\install_ipa.py --init --force       # 重新初始化设备
python tools\install_ipa.py --env                # 环境检查
python tools\install_ipa.py a.ipa --force-compat # 忽略版本检查
python tools\usbmux.py list                      # 列出设备
python tools\usbmux.py fwd 序列号 22 2223        # 手动建立隧道
```

## 安装器处理流程

1. 解包 IPA，读取 `Info.plist`。
2. 检查 `MinimumOSVersion` 与设备系统的兼容性；高于设备系统时拒绝安装，除非指定 `--force-compat`。
3. 移除 `SignerIdentity`、`SignerPkgName`、`CydiaInstalled` 等标记。
4. 修复图标格式（见“图标处理”）。
5. 读取原始签名，重新执行 ad-hoc 签名并处理 entitlements。
6. 生成 `app-<包名>` 的 deb（实体放 `/private/var` 大分区，`/Applications` 下由 postinst 建软链）；推送前先读设备摘要并检查应用分区剩余空间，不够就直接报出来。经 SSH 通道上传至设备，并在后台执行 `dpkg -i`。USB 连接中断不会打断设备端的安装进程。
7. 校验 `dpkg` 记录与可执行文件，修正属主及存档符号链接，最后刷新 SpringBoard。

## 设备初始化

工具连接设备后会执行一次初始化检查，并按设备序列号记录结果。初始化逻辑版本变更或手动执行“初始化设备”时会重新检查。

- 创建 `/var/mobile/Documents`（属主为 `mobile`）与 `/var/mobile/AppData`。
- 检查 `sshd` 的日志文件与进程状态。
- 确认 `/Library/Keychains` 指向 `/private/var/Keychains`。iOS 2 的 Security.framework 通过该路径访问钥匙串数据库；缺少该链接时，钥匙串读写会返回 `-25291`。

## 数据与存档

iPhone OS 2.x 的闪存分两个区：系统分区 `/` 只有 500 MB（iPhone 3G 2.2.1 刷完只剩约 13 MB），大头的空间在用户数据分区 `/private/var`。应用本体现在放在大分区，`/Applications` 下只放一个指过去的软链——SpringBoard 仍从 `/Applications` 扫描；直接装进 `/var/mobile/Applications` 容器会被当成 User 应用重复注册、拒绝启动：

```text
/private/var/mobile/AppData/<包名>/App.app               应用本体
/Applications/App.app -> /private/var/mobile/AppData/<包名>/App.app   入口软链
/Applications/App.app/Documents -> /var/mobile/AppData/<包名>/Documents
/Applications/App.app/Library   -> /var/mobile/AppData/<包名>/Library
/Applications/App.app/tmp       -> /var/mobile/AppData/<包名>/tmp
```

初始化时还会将 `/var/mobile/Documents` 的属主设为 `mobile`。部分游戏（例如 PvZ）依赖上述两项条件才能正常存档。重装仅覆盖 `.app`，不会影响存档。安装前会打印设备摘要（机型 / iOS 版本 / 两个分区剩余空间）并预检应用解压后是否放得下。

v1.4 之前安装的应用仍在旧布局（`.app` 实体在 `/Applications`，数据目录软链到 `/var`）。用 `--migrate` 可一次性把它们迁到新布局：扫描 `/Applications/*.app` 中的真实目录，`mv` 到 `/private/var/mobile/AppData/<包名>/`，并在原位置重建软链，完成后刷新桌面。迁移不改 dpkg 记的旧文件清单，不影响应用运行。

## 图标处理

iOS 2 的 SpringBoard 不执行圆角遮罩；系统图标的圆角已烘焙在 PNG 中。本工具不修改应用图标的图案，方形图标保持方形。

工具自动处理的唯一图标问题是格式兼容性：在测试环境中，极少数图标使用 CgBI 与 Adam7 隔行 PNG（例如 iBeer、MX Mayhem），iOS 2 解码时会出现花屏。安装器会在打包前将其转换为标准非隔行 PNG，尺寸与像素内容保持不变。

## 设备状态与日志

初始化状态按序列号记录在工具运行目录根部的 `state.json` 中（位于 `tools/` 之外，也不包含在发布 zip 中）。升级或覆盖 `tools/` 不会丢失该状态；不同副本、不同电脑之间互不影响。记录包含初始化流程版本号，仅在初始化或安装层逻辑变更时需要重新初始化。

`tools/logs/` 下包含两类日志：

- `install-*.log`：命令行与安装动作，包括执行的命令及返回码；
- `gui-*.log`：图形界面的输出。

## 已知限制与实机问题

- **不建议使用替换 `libmis` 或 `MobileInstallation` 的 AppSync 补丁。** 实机测试中，该补丁会导致 ad-hoc 应用被内核终止，严重时设备会停留在 Apple logo。
- 应用本体要放 `/private/var` 大分区，`/Applications` 下放入口软链；直接安装到 `/var/mobile/Applications/<UUID>` 这类容器目录时，SpringBoard 会把它当成 User 应用重复注册并拒绝启动。
- 签名与安装路径一致的情况下，不同 IPA 的可执行性仍可能不同；部分二进制会被内核以 `SIGKILL` 终止，具体取决于二进制自身。
- `sshd-start.sh` 使用 CRLF 换行会导致 `sshd` 无法启动（`/dev/null` 后多出 `\r`）。
- `launchd` 的 `StandardErrorPath` 必须指向文件；指向目录会导致任务拒绝启动。
- 部分游戏将图标角标写为 0 时，iOS 2 的 SpringBoard 仍会绘制空圆点。这是系统行为，本工具不介入。

## 越狱工具

| 工具 | 适用设备 / 固件 | 来源 |
|---|---|---|
| redsn0w 0.3 | iPod touch 2G（iPhone 2G、3G 也可使用），固件 2.2.1 | GitHub 归档 [streemline/redsn0w](https://github.com/streemline/redsn0w)；Windows 版见 [Windows/redsn0w-win_0.3.zip](https://github.com/streemline/redsn0w/blob/master/Windows/redsn0w-win_0.3.zip) |
| QuickPwn 2.2.5-2 | iPhone 2G、3G、iPod touch 1G，固件 2.0.1 至 2.2.1 | 无官方 GitHub 上游（iPhone Dev Team 当时以闭源方式发布，原站点已不可用）；因此随开源发布包附带 |

`redsn0w` 是闭源第三方工具，不随本项目发布包分发，请按上表链接获取。DFU 步骤与注意事项见 [docs/jailbreak.md](docs/jailbreak.md)。

## 许可

本项目采用 MIT License；见 [LICENSE](LICENSE)。`plink` 与 `pscp` 来自 PuTTY 项目，使用 MIT License。
