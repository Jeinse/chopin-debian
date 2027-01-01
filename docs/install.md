# 国行首次安装与回退 · Experimental

**本项目尚无真机首次安装记录。格式化 userdata 会永久清除全部 Android 应用、照片、文件、密钥及内部存储。解锁本身也可能清空数据。** 首次实验面向能独立恢复原厂系统的测试者。请勿在唯一可用手机上尝试。

> **国行 12.5.3 的限制**　原厂 vendor 的模块集合和符号版本与当前方案不符。此版本跳过无线配置，使用 USB。不要通过忽略 CRC、替换其他地区 vendor、写入他机校准或直接升级来规避。确认新固件内核和模块组合前保留原系统。

## 先收集只读证据

1. 在 MIUI 关于手机中核对完整版本、Android 大版本、机型与地区。国行 V12.5.3.0.RKPCNXM 对应 Android 11。不要换用 POCO 全球版、其他机型或单独混入新版 vendor。无需为这次构建升级。若以后升级，请先按小米官方支持路径完成同地区升级和重启，排除未完成的虚拟 A/B 合并，重新记录版本并重新构建。
2. 将个人数据、双重认证恢复方法、同版本完整官方线刷包、可用的恢复工具保存在另一台电脑。确认 Bootloader 已解锁，设备随时能独立进入 bootloader Fastboot 和可信 Recovery。没有独立恢复路径就停止。
3. 保存两槽 boot、dtbo、vbmeta、存在时的 vendor_boot 等分区的**本机原始备份**和哈希，验证可读、可回退。备份和设备标识不要发到公开仓库。不要修改 GPT、preloader、super、metadata、NVRAM、nvdata、persist 或其他校准及安全分区。禁止运行原厂包中的全量刷写或上锁脚本来安装 Debian。
4. 下载 Actions 的 `chopin-Experimental`，解压外层 ZIP。若有 tar，先校验外层 SHA256SUMS，再将 tar 解到另一个空目录。在包根目录校验内层清单。Linux 使用 `sha256sum -c SHA256SUMS`。Windows 可在 WSL 校验，或用 Python 3.10+ 跑下述只读检查。校验值只能核对传输一致性，另须核对仓库来源、提交、运行 ID 和设备固件。

可先执行 `python3 preflight.py --files-only` 验证包内容，无需连接设备。现场仅连接一台设备，使用 Google Platform Tools。以下命令没有写入操作。Windows 将 python3 换成 py -3。

```sh
fastboot getvar product
fastboot getvar unlocked
fastboot getvar is-userspace
fastboot getvar current-slot
fastboot getvar has-slot:boot
fastboot getvar has-slot:userdata
fastboot getvar partition-size:boot_a
fastboot getvar partition-size:boot_b
fastboot getvar partition-size:userdata
python3 preflight.py
```

必须核对 product=chopin、unlocked=yes、is-userspace=no、有槽 boot、无槽 userdata、当前槽 a 或 b、实际活动 boot 容量与 boot-info.json 一致。某些 Fastboot 不支持全部变量，缺值时检查会停止。禁止把未知当成通过。比较 firmware.json、boot-info.json 与本机备份。国行原厂包的 boot 文件长度为 134217728 字节，这个数值不代替手机读数。

## 首次部署的条件

当前产物提供 Recovery 解包材料和只读 Fastboot 检查。**不要直接刷 boot.img**。它是未签名中间镜像，未验证 Bootloader、AVB、原厂独立 DTBO 选择、A/B 重试机制和当前 Recovery。保留另一槽 boot 不能恢复已格式化的共享 userdata。没有已验证的临时加载路径和回退测试，就停在上面的只读步骤。不要在完整 MIUI userdata 上试跑，不要用 Android 自带的清除数据代替安装 F2FS。

以下是具备上述条件后在独立 Linux Recovery 中的人工实验流程，供现场审核。没有 install.sh、install.bat 或 userdata 裸镜像。

- 在 Recovery 再核对分区。用 `lsblk -o NAME,MAJ:MIN,SIZE,FSTYPE,PARTLABEL,MOUNTPOINTS`、`cat /proc/mounts`、`cat /sys/class/block/sd*/uevent` 核实唯一内置 UFS 分区 PARTNAME=userdata，排除 USB 磁盘、dm 加密映射、OTA 快照和挂载占用。编号可能随设备变化。核对设备容量和主次设备号，不能仅凭路径判断。
- **破坏性边界**。只有备份已恢复演练、目标唯一且未挂载、测试者明确确认清空 Android 全部用户数据时，才可在 Recovery 对该分区新建普通 F2FS。使用能明确控制特性的 mkfs.f2fs，禁用 Android 加密、压缩、casefold、配额、分区设备和新特性预设。不要关闭硬件保护。用 dump.f2fs 和匹配工具离线检查，两个超级块必须一致。允许掩码 0x0b6c，零特性可用。旧内核是否接受仍须在现场验证。此处不提供未经验证的格式化指令。
- 将核准的新 F2FS 挂载至 /mnt/debian。根文件系统归档和公钥应提前放在 Recovery 的独立存储，例如 /external。GNU tar 必须支持 numeric-owner、xattrs、ACL，不能用 Android 文件管理器直接复制。避免将未审核的归档以 root 解包。

在可信电脑创建或选用独立的 Ed25519 密钥。仅传送单行公钥，**不要复制私钥**。以下解包命令只适用于已经确认的空挂载点，以 Recovery root 身份执行。

```sh
set -eu
cd /external
mountpoint -q /mnt/debian
test "$(findmnt -n -o FSTYPE --target /mnt/debian)" = f2fs
test ! -e /mnt/debian/etc
tar --numeric-owner --acls --xattrs --xattrs-include='*' -xzpf rootfs.tar.gz -C /mnt/debian
ssh-keygen -lf owner.pub
install -o 0 -g 0 -m 0600 owner.pub /mnt/debian/etc/chopin/owner.pub
sync
umount /mnt/debian
```

不要将含个人密钥或校准数据的内容打包上传。后续需现场确认该 Bootloader 是否接受临时启动自制镜像。未确认前不写 boot，不改 vbmeta、签名策略、槽状态或防回滚设置。先测试临时启动，失败立即回到 Recovery。不支持临时启动的设备需单独制定与实际槽位和签名政策相符的验证方案。

## 首次联网与验收

- 接数据线到可信电脑，等待 USB RNDIS 枚举。电脑端手动设 10.200.0.2/24，无网关和 DNS。手机固定 10.200.0.1/24。这里没有 DHCP 服务器。OTG 有线网卡是另一条路径，它在启动时优先，向路由器获取 DHCP 租约。
- 设备首次引导为 poco 写入本地公钥并创建独立 SSH host keys。无有效公钥时 SSH 不启动，root 和 poco 密码均锁定，没有通用登录口令。通过独立串口或可信 Recovery 读取设备 /etc/ssh/ssh_host_ed25519_key.pub 的指纹，核对后执行 `ssh -i ~/.ssh/chopin_ed25519 poco@10.200.0.1`。poco 有免密 sudo，应视作管理员。
- 确认 `uname -r`、`ps -p 1 -o comm=`、`findmnt /`、`systemctl --failed` 和 `ip -br addr`。记录冷启动和二次重启。先建立备用访问途径，再配置 Wi-Fi 或换 OTG。
- 在 SSH 中用 `sudo passwd poco` 设置设备本地强口令后，tty1 才可用口令登录。SSH 仍限公钥。换 OTG 键盘时 RNDIS 会中断。使用 compatibility，检查 /dev/fb0、/dev/tty1 和 USB 角色。无桌面或图形服务器。
- 仅对后续已经确认 ABI 兼容的固件配置 Wi-Fi。只允许使用本机当前槽的只读 vendor 和本机 nvdata。确认本地法规区域，参考上游示例在设备私下创建 /etc/wpa_supplicant/wpa_supplicant-wlan0.conf，权限 0600。设置真实的 country，移除示例占位网络，使用 `sudo poco-wifi add "SSID"` 和 `sudo poco-wifi apply`，连接后 `sudo poco-wifi confirm`。确认 DHCP、DNS、断连恢复和冷启动。不要在命令行写口令。
- Docker 开启时检查 `sudo docker info`、`findmnt -t cgroup`，联网后可用受信任的 ARM64 镜像测试容器、卷和桥接网络。检查温度和电池保护后再测试负载，避免无人值守。Headless 放到最后单独测试。

## 回退

临时引导失败时使用独立按键路径返回 Bootloader 或 Recovery。若曾由现场人员写入 boot，确认槽位后仅恢复**同机、同版本、同槽**的已核验原始 boot。其他未变分区保持原状。userdata 改为 Debian 后，回到 MIUI 还需由匹配的原厂恢复环境重新初始化 Android 数据分区，然后从机外备份恢复个人数据。这会再次清除 userdata。不要在有自制镜像或分区不一致时锁定 Bootloader。无法确认当前槽、版本或防回滚限制时，停止写入并寻求厂商支持。
