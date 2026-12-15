# 越狱工具说明（iPod touch 2G / iPhone OS 2.2.1）

本目录收录两套工具，按设备类型选用：

| 工具 | 适用设备 | 用途 |
|---|---|---|
| **redsn0w 0.3** | **iPod touch 2G**、iPhone 2G/3G，固件 2.2.1 | 越狱 + 解锁引导，**iPod2,1 用这个** |
| **QuickPwn 2.2.5-2** | iPhone 2G / 3G / **iPod touch 1G**，固件 2.0.1 ~ 2.2.1 | 图形化越狱，不支持 iPod touch 2G |

---

## A. redsn0w 0.3（iPod touch 2G 2.2.1）

目录：`redsn0w-0.3\`（`redsn0w.exe` + `libusb0.dll` + `README.txt`，三个文件必须放在同一目录）

### 准备

- 原版固件：`iPod2,1_2.2.1_5H11a_Restore.ipsw`（越狱过程需要它）
- 数据线直连电脑，**不要经过 USB Hub**
- 关闭 iTunes（保留驱动即可）
- 如果 `redsn0w.exe` 无法启动，先安装驱动：设备管理器里让 iPod 使用 `libusb0` 驱动

### 步骤

1. 把 iPod 置于 **DFU 模式**：
   - 按住电源键 2 秒 → 不松手同时按住 Home 键 10 秒 → 松开电源键、继续按 Home 键 15 秒
   - 屏幕保持全黑即为 DFU（此时电脑会提示发现新硬件）
2. 双击 `redsn0w.exe`
3. 选择固件：指向 `iPod2,1_2.2.1_5H11a_Restore.ipsw`
4. 勾选 **Install Cydia**（需要包管理器）与 **Verbose boot**（可选项，便于观察启动）
5. 按向导进入下一步，工具会自动完成引导上传与越狱
6. 设备重启后桌面上出现 Cydia 即成功

### 越狱后

- 默认 root 密码：`alpine`
- 接着安装本包的 `deb/openssh-ios2_6.7p1-2_iphoneos-arm.deb`，SSH 通了才能用签名安装工具
- 安装方式：Cydia 本地安装 / 放进 `/var/root/Media/Cydia/AutoInstall/` 后重启 / `dpkg -i`

---

## B. QuickPwn 2.2.5-2

目录：`QuickPwn-2.2.5-2\`（单文件 `QuickPwn.exe` + `README.txt`）

仅适用于 **iPhone 2G / iPhone 3G / iPod touch 1G**。**iPod touch 2G 请勿使用**，用 redsn0w。

### 步骤

1. 用 iTunes 把设备恢复到对应固件（2.0.1 ~ 2.2.1）
2. 关闭 iTunes
3. 双击 `QuickPwn.exe`，按向导选择固件 ipsw
4. 勾选 Cydia（可选 Installer）
5. 按提示进入 DFU 模式，等待完成

---

## 常见问题

| 现象 | 处理 |
|---|---|
| redsn0w 提示找不到设备 | 确认在 DFU（屏幕全黑），换 USB 口，直连不用 Hub |
| redsn0w 卡在 "Waiting for device" | 缺 libusb 驱动，或设备在恢复模式而非 DFU |
| 越狱后白苹果 | 用 iTunes 恢复固件后重来，注意选对 ipsw |
| 越狱后再刷固件 | 需要重新越狱，SSH deb 也要重装 |
| Cydia 打不开/源失效 | 老设备源基本失效，直接 `dpkg -i` 装本地 deb 更可靠 |
