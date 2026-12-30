# appinstall-ios2

[中文](README.md) | [English](README.en.md)

A Windows application installer for iPhone OS 2.x. It connects to a jailbroken device over a USB tunnel, re-signs IPA packages ad-hoc, and installs them with the device-side `dpkg`. The app bundle lives on the large `/private/var` partition; `/Applications` holds a symlink to it as the entry point.

## Project status

| Item | Description |
|---|---|
| Target OS | iPhone OS 2.x |
| Supported devices | iPhone 2G, iPhone 3G, iPod touch 1G, iPod touch 2G |
| Host environment | Windows; the release bundles a trimmed Python 3.9, plink and pscp |
| Device connection | usbmux / USB tunnel to SSH (default `root` / `alpine`) |
| Installation path | `/private/var/mobile/AppData/<bundleid>/` (with an entry symlink under `/Applications`) |
| Current version | See [Releases](https://github.com/ADkatel/appinstall-ios2/releases) |
| License | MIT |

## Design background

iPhone OS 2.x enforces code signing strictly: an unsigned or invalidly signed binary is terminated by the kernel when it is loaded. The system also lacks a reliable application-allowance mechanism. In hardware testing, an AppSync patch that replaced `libmis` or `MobileInstallation` caused ad-hoc applications to be terminated by the kernel and, in more severe cases, left the device stuck at the Apple logo.

The viable path for third-party applications is therefore to perform ad-hoc signing and deb packaging on a PC, then install the package into `/Applications` with `dpkg`. The device provides no installation UI; both installation and removal are performed by this PC tool.

This project accesses the device through a USB tunnel, performs signing and packaging on the host, and executes installation and removal on the device.

## Workflow

```text
Windows PC
  -> usbmux / USB tunnel -> SSH
  -> IPA parsing -> compatibility check -> ad-hoc re-signing -> deb packaging
  -> upload to device -> dpkg -i -> /private/var/mobile/AppData/<bundleid>/ (symlink in /Applications)
```

## Requirements

1. The device is jailbroken; see [docs/jailbreak.md](docs/jailbreak.md).
2. OpenSSH is installed on the device, i.e. `deb/openssh-ios2_6.7p1-2_iphoneos-arm.deb`. The tool communicates with the device over SSH through a USB tunnel. A common installation method is to place the deb in `/var/root/Media/Cydia/AutoInstall/` with i4Tools (爱思助手) and reboot; Cydia or `dpkg -i` can also be used. The default login is `root` / `alpine`.
3. Apple Mobile Device Service is running on the PC (provided by iTunes or by Apple Mobile Device Support alone). The tool has been tested with iTunes 10.7 and iTunes 12. The specific iTunes version does not matter; the requirement is that `127.0.0.1:27015` is reachable.

## Supported devices

Only the models below are supported. Any other model is ignored without changes.

| Device | Model ID |
|---|---|
| iPhone 2G | `iPhone1,1` |
| iPhone 3G | `iPhone1,2` |
| iPod touch 1G | `iPod1,1` |
| iPod touch 2G | `iPod2,1` |

## Download and run

Download the latest `AppSync_iOS2_<version>.zip` from [Releases](https://github.com/ADkatel/appinstall-ios2/releases). The release bundles a trimmed Python 3.9, plink, pscp, the OpenSSH deb and QuickPwn. `redsn0w` is not included in the open-source release package and must be obtained separately from the upstream link under “Jailbreak tools”.

Extract the archive and double-click `打开自签工具.bat` to start the tool. Release notes for each version are provided in the corresponding Release.

The `tools/` directory contains the same installer source. Running from source requires Python 3.9 or newer and uses the standard library only; `plink` and `pscp` are also present in `tools/`.

## Graphical interface

- Click “刷新” to select the device, then “浏览…” to choose IPA files; multiple selection is supported.
- Click “启动 USB 隧道” to establish the tunnel, then “签名并安装” to sign and install. Packages are processed sequentially, followed by one SpringBoard refresh.
- The installed-applications list supports search, sorting by clicking a column header (application name, bundle ID, version), Ctrl multi-selection for uninstall, and double-click to uninstall.
- The progress indicator changes by stage: indeterminate during extraction, signing and packaging; an actual 0–100 percentage during upload; indeterminate again while `dpkg` extracts the package on the device.
- The “允许不兼容版本” checkbox is equivalent to the `--force-compat` command-line option.
- Below the device drop-down a summary appears after the USB tunnel starts: model, iOS version and the free space on both partitions.
- The device drop-down only lists supported devices: iPhone 2G / 3G and iPod touch 1G / 2G running iOS 2.x. iPhone 3GS and later models, and devices on iOS 3 or newer, are filtered out (decided from the usbmux ProductID plus the lockdown ProductVersion).

## Command line

```text
python tools\install_ipa.py a.ipa b.ipa          # batch install
python tools\install_ipa.py --list               # list applications installed by this tool
python tools\install_ipa.py --info               # show device summary (model / iOS version / free space)
python tools\install_ipa.py --migrate            # move old-layout apps to /private/var and rebuild entry symlinks
python tools\install_ipa.py --uninstall app-com.xxx.yyy
python tools\install_ipa.py --init --force       # re-initialise the device
python tools\install_ipa.py --env                # environment check
python tools\install_ipa.py a.ipa --force-compat # bypass the version check
python tools\usbmux.py list                      # list devices
python tools\usbmux.py fwd serial 22 2223        # open a tunnel manually
```

## Installer pipeline

1. Extract the IPA and read `Info.plist`.
2. Check `MinimumOSVersion` against the device OS; installation is refused when the package requires a newer system unless `--force-compat` is specified.
3. Remove marked fields such as `SignerIdentity`, `SignerPkgName` and `CydiaInstalled`.
4. Fix icon formats (see “Icon handling”).
5. Read the original signature, re-sign the application ad-hoc and rewrite entitlements.
6. Build an `app-<bundleid>` deb (the bundle itself goes to the large `/private/var` partition, with a symlink created under `/Applications` by postinst); before uploading, the device summary is printed and the free space on the application partition is checked, and the install is stopped early when it does not fit. Upload it over SSH and run `dpkg -i` in the background. A dropped USB connection does not interrupt the device-side installation.
7. Verify the `dpkg` record and executable, correct ownership and save-data symlinks, then refresh SpringBoard.

## Device initialisation

After connecting, the tool performs an initialisation check and records the result per device serial number. The check is repeated when the initialisation-logic revision changes or when “初始化设备” is selected manually.

- Create `/var/mobile/Documents` (owned by `mobile`) and `/var/mobile/AppData`.
- Check the `sshd` log file and process.
- Verify that `/Library/Keychains` points to `/private/var/Keychains`. On iOS 2, Security.framework locates the keychain database through this path; without the link, keychain reads and writes return `-25291`.

## Saves and application data

The flash is split in two: the system partition `/` is only 500 MB (about 13 MB free on an iPhone 3G after a fresh 2.2.1 restore), while the space is on the user-data partition `/private/var`. The app bundle now lives on the big partition and `/Applications` holds a symlink to it, so SpringBoard still scans `/Applications`; installing straight into a `/var/mobile/Applications` container makes SpringBoard register the app as a User app as well and refuse to launch it:

```text
/private/var/mobile/AppData/<bundleid>/App.app               the real bundle
/Applications/App.app -> /private/var/mobile/AppData/<bundleid>/App.app   entry symlink
/Applications/App.app/Documents -> /var/mobile/AppData/<bundleid>/Documents
/Applications/App.app/Library   -> /var/mobile/AppData/<bundleid>/Library
/Applications/App.app/tmp       -> /var/mobile/AppData/<bundleid>/tmp
```

Initialisation also sets the owner of `/var/mobile/Documents` to `mobile`. Some games, such as PvZ, require both conditions to save data correctly. Reinstallation replaces only the `.app` bundle; existing saves are retained. Before an install the tool prints a device summary (model / iOS version / free space on both partitions) and pre-checks whether the extracted app fits.

Apps installed before v1.4 still use the old layout (the real `.app` under `/Applications`, data dirs symlinked to `/var`). `--migrate` moves them to the new layout in one pass: it scans `/Applications/*.app` for real directories, `mv`s them to `/private/var/mobile/AppData/<bundleid>/` and recreates the entry symlink in place, then refreshes SpringBoard. The migration does not touch the old dpkg file list and does not affect the apps.

## Icon handling

SpringBoard on iOS 2 does not apply a corner mask; the rounded corners of system icons are baked into the PNGs. This tool does not modify icon artwork; square icons remain square.

The only automatic icon fix concerns format compatibility: in the test environment, a small number of icons use CgBI with Adam7 interlaced PNGs (for example, iBeer and MX Mayhem), which iOS 2 decodes into visual corruption. The installer converts those images to standard non-interlaced PNGs before packaging, preserving the dimensions and pixel content.

## Device state and logs

Per-device initialisation state is stored in `state.json` at the root of the tool runtime directory (outside `tools/` and not shipped in the release zip). Updating or overwriting `tools/` does not remove the state; separate copies and computers do not interfere with each other. The record contains an initialisation-revision number, so re-initialisation is needed only when the initialisation or installation layer changes.

Two kinds of logs are written under `tools/logs/`:

- `install-*.log`: command-line and installation actions, including executed commands and return codes;
- `gui-*.log`: output from the graphical interface.

## Known limitations and hardware findings

- **Avoid AppSync patches that replace `libmis` or `MobileInstallation`.** In hardware testing, such patches caused ad-hoc applications to be terminated by the kernel and, in more severe cases, left the device stuck at the Apple logo.
- The app bundle must live on the `/private/var` data partition with an entry symlink under `/Applications`; installing straight into a `/var/mobile/Applications/<UUID>` container makes SpringBoard register the app as a User app as well and refuse to launch it.
- Even with the same signature and installation path, some IPAs still fail to execute; the kernel may terminate them with `SIGKILL`, depending on the binary itself.
- A `sshd-start.sh` with CRLF line endings prevents `sshd` from starting (an extra `\r` appears after `/dev/null`).
- `launchd`'s `StandardErrorPath` must point to a file; pointing it to a directory causes the job to be rejected.
- When some games write a zero icon badge, iOS 2's SpringBoard still draws an empty dot. This is system behaviour and is not altered by the tool.

## Jailbreak tools

| Tool | Devices / firmware | Source |
|---|---|---|
| redsn0w 0.3 | iPod touch 2G (also usable with iPhone 2G and 3G), firmware 2.2.1 | GitHub archive [streemline/redsn0w](https://github.com/streemline/redsn0w); Windows build at [Windows/redsn0w-win_0.3.zip](https://github.com/streemline/redsn0w/blob/master/Windows/redsn0w-win_0.3.zip) |
| QuickPwn 2.2.5-2 | iPhone 2G, 3G and iPod touch 1G, firmware 2.0.1 to 2.2.1 | No official GitHub upstream (the iPhone Dev Team released it as closed source; the original site is no longer available). It is therefore included with the open-source release package. |

`redsn0w` is a closed-source third-party tool and is not distributed with this project's release package. Obtain it from the link above. DFU steps and notes are in [docs/jailbreak.md](docs/jailbreak.md).

## License

This project is released under the MIT License; see [LICENSE](LICENSE). `plink` and `pscp` come from the PuTTY project and are distributed under the MIT License.
