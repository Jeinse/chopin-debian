# 上游核查与边界

三个仓库的默认分支、远端引用、构建脚本、文档、适配相关源码、补丁及公开 Issue/PR 的核查基线如下。精确 SHA 见 config/lock.env。上游报告与本仓库真机状态分开记录。

| 仓库 | 版本与关键观察 |
|---|---|
| [debian-chopin-rootfs](https://github.com/Farrokhzadeh/debian-chopin-rootfs/tree/fc6a1be20d0d23c829c896ab4e56d6accec650f3) | main 为唯一分支。debootstrap minbase 加设备服务，原始归档按私有用途生成，会预装授权密钥和主机密钥。无完整 ramdisk 和原厂 DTB |
| [chopin-linux-kernel](https://github.com/Farrokhzadeh/chopin-linux-kernel/tree/c66062473215b88403e6eee127041a80bdeb5a7f) | main 同 v-main-35.1-c66062473215，默认 headless。dev 240476bde38e1e2a3afcc3788d81ad0ed41f4558 另有 0016–0024 等温控、供电、轮询改动。不采用 dev。README 旧示例中的 headless-power 未见于当前远端分支 |
| [ChopinKernels](https://github.com/ChopinKernels/kernel_xiaomi_chopin_android_S/tree/e42bf49925bc0eb8460d844823a1a06f10311fb9) | 唯一分支 S，4.14.186。顶层 build.sh 使用 ares_user_defconfig 且包含外部上传，regen_def.sh 指向 pissarro。均不执行，采用上层包装器和 chopin_user_defconfig |

## 为什么不能直接使用上游更新镜像

[上游 boot 记录](https://github.com/Farrokhzadeh/debian-chopin-rootfs/blob/fc6a1be20d0d23c829c896ab4e56d6accec650f3/docs/BOOT-IMAGE.md)说明已解锁设备使用 MagiskBoot v31.1 替换工作中 Debian 镜像的内核，保留旧 ramdisk、DTB 和 AVB 元数据后启动，Wi-Fi、SSH、Docker 可用。它没有演示从 MIUI 安装。其示例环境为全球版 V14.0.6.0.TKPMIXM，不能推定国行兼容。

原 init v1.1.1 依赖 BusyBox sh、mount、mdev、mkdir、sleep、readlink、cat、ln、ip、udhcpd、cp、chmod、chroot、grep、rm、switch_root 和救援路径中的 udhcpc、telnetd。它假设固定 userdata、UDC、tmpfs /dev 和曾经适配过的根目录，动态写入 udev 掩码及救援单元。本项目独立创建 newc、设备节点和所需 applet 链接，以 devtmpfs 为主，mdev 为后备。保留上游 /run/network-mode 接口和 USB 网卡优先选择，RNDIS 主机使用静态 IP，避免后台进程跨根残留。禁用网络救援，使用本地公钥和 SSH。

## 内核与设备集成

- compatibility 只应用 0001–0007。0001 恢复 trace_idx 和约 21 MiB 的 trace_array 供厂商模块使用，其余修正充电控制、限流、状态读取和日志。CI 运行上游充电策略模拟回归，检查 Module.symvers、版本后缀、MODVERSIONS 和配置。实际模块必须在设备侧核对 vermagic 并由内核校验符号 CRC。禁止 force load。内核配置固定 cgroup v1，适配 4.14 容器运行时。
- 原 defconfig 关闭 VT 和 devtmpfs。drivers/gpu/drm/mediatek/mtk_drm_fbdev.c 把 screen_base 和 screen_size 置空。仅开启 fbcon 有风险。补丁先核对 LK 扫描缓冲区地址、长度及 GEM 映射，保留 fbcon 正在使用的缓冲区。未经面板、刷新、挂起或热插拔实测。headless 跳过本补丁，启用上游 0008–0015，不改原厂 DTB。
- [Wi-Fi 记录](https://github.com/Farrokhzadeh/debian-chopin-rootfs/pull/3)有既有系统冷启动、断连恢复、DHCP 及 BT/WLAN 联合校准测试。上游 conninfra → connfem → wmt_chrdev_wifi → 可选 bt_drv_6893 → wlan_drv_gen4m 顺序保留。二进制 vendor_a 映射和触觉程序来源许可未明确，均不随包分发。使用本地只读 super LP 元数据解析和 nvdata，校准数据临时驻留设备 /run。LP 仅支持无进行中更新的单设备线性只读布局、ext4 vendor 和 nvdata。锁定上游并不自动授予其脚本的再分发许可，公开发布前应另行核实。
- [Battery Guard](https://github.com/Farrokhzadeh/debian-chopin-rootfs/issues/1) 和 [内核充电记录](https://github.com/Farrokhzadeh/chopin-linux-kernel/issues/2)有短时 5 V 保持数据，也报告重插后供电不足、QC3 持续小电流放电。60–65% 策略和 30–70% 后备不证明电池电气隔离。不要关闭温控、安全定时器或同时运行多个充电脚本。

## 固件证据

[国行原始发布索引](https://github.com/XiaomiFirmwareUpdater/miui-updates-tracker/blob/8ad50682be6de5842c4deadca2ab5d4dba7e00bc/data/latest.yml)用于定位小米官方源。V12.5.3.0.RKPCNXM 的 128 MiB 原厂 boot 为 v2，页 2048，gzip 内核和 ramdisk，bootopt=64S3,32N2,64N2。完整 200079 字节 DT 区域是 Android DT 表加 MT6893 基树。独立原厂 DTBO 含 CHOPIN、MT6891 与 K10A 节点。使用 fdtoverlay 临时合并核对，输出保留原始基树表，不刷 dtbo。社区构建的 chopin.dtb 顶层为 fragment，禁止当基树。

脚本检查 AVB footer、vbmeta 区间、描述符和存在的 boot 摘要，不认证厂商私钥签名。替换内核和 initramfs 后重算 v2 ID，仅输出页对齐的未签名镜像，不复制旧签名或修改验证策略。MagiskBoot 独立解包后比较三项内容。原厂签名链能否接受、Bootloader 是否追加 skip_initramfs、物理分区与槽位仍应现场验证。
