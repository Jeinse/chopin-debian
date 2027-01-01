# GitHub Actions 构建

在仓库 Actions 中运行 **Chopin Debian Experimental**。完整流程使用互相隔离的 Ubuntu 24.04 x86_64 托管 Runner。内核、RootFS、initramfs 并行构建，汇总任务重新校验后选择是否制作 boot。单独的 Kernel 和 RootFS 工作流用于排障。

| 输入 | 含义 |
|---|---|
| kernel_ref | 默认 config/lock.env 固定的 ChopinKernels 提交。可填仓库内分支或完整 40 位提交，记录实际提交。替换后须重新验证模块 ABI |
| debian | 当前只实现 12 Bookworm ARM64 |
| profile | compatibility 默认。headless 启用上游实验节电补丁，不保证显示或启动 |
| docker | 默认安装 Debian docker.io、containerd、runc 和 legacy iptables。关掉时内核仍兼容容器 |
| firmware | 留空只出组件。已锁定国行 V12.5.3.0.RKPCNXM。另有全球版 V14.0.6.0.TKPMIXM 整包哈希，全球版未完成打包验证。也支持同机同区官方 Fastboot .tgz 直链 |
| firmware_sha256 | 自定义 URL 必填完整压缩包 SHA-256。按已锁版本构建可留空 |
| boot_bytes | 由实测活动槽容量提供，十进制或 0x 十六进制。仅离线复核国行原厂包可按 footer 位置用 134217728，不代表真机已测 |
| bundle | 默认关闭。开启后要求固件和容量，生成含校验清单的 Experimental tar，只有人工 Recovery 材料 |
| publish | 默认关闭，需 bundle。仅 main 可以创建公开预发行，发布前须检查所有再分发权利 |
| kernel_run | 默认空。仅可复用同库 main 上成功的 Kernel 或曾经自行编译内核的整包运行，限定锁定源码、compatibility 和相同内核构建文件 |

复现实验使用以下参数。只能在核对设备地区后选用。不要把私有下载凭据、SSH 密钥、Wi-Fi 配置或带令牌的 URL 放入工作流输入。

```sh
gh workflow run build.yml --ref main -f debian=12 -f profile=compatibility -f docker=true \
  -f firmware=V12.5.3.0.RKPCNXM -f boot_bytes=134217728 -f bundle=true -f publish=false
gh run list --workflow build.yml
```

选择对应运行的 Artifacts。组件模式有 kernel/、debian/packages.tsv、rootfs.tar.gz、initramfs.cpio.gz、logs/、build-info.json、wifi-abi.json、SHA256SUMS、说明和只读检查工具。选择固件后另有 boot.img、boot-info.json、firmware.json。bundle 模式在外层 ZIP 中提供 chopin-Experimental.tar 和外层校验。保留期 14 天，及时下载。失败时查看各阶段日志，失败任务的零散文件不得作为完整包使用。

## 可复现范围

- config/lock.env 固定源码、包装器、RootFS、Proton Clang 提交、BusyBox deb、Magisk v31.1 APK、Debian 与 security 的快照时间。Actions 使用完整提交。缓存仅保留编译器并检查 Git 状态。构建记录脚本版本、内核配置、符号表、主机和目标包清单。Ubuntu Runner 软件随基础镜像变化，时间戳、文件顺序和软件包脚本也可改变 tar，不能保证所有文件逐位相同。
- 国行锁项仅读取官方压缩包开头包含 boot 和 dtbo 的部分，对两个完整文件分别校验 SHA-256。在 firmware.json 中区分参考压缩包 SHA-256 和本次实际校验范围 verified_scope。其他 URL 必须先核对整包 SHA-256，解包只读取指定路径的常规文件，不运行厂商脚本。不能用 OTA 增量、Recovery ZIP、单独镜像或社区 overlay 代替。需扩展布局时先增加独立测试。
- Debian 快照仍检查仓库签名，构建期间按快照范围关闭过期时间判断。系统交付前恢复官方在线源。上线前在隔离环境检查安全更新。老厂商内核存在维护风险，不要直接暴露公网。
- 上游 make check 和 make build 在一次性目录运行。QEMU 用户态、binfmt 和 chroot 只用于构建 ARM64 软件包。手机运行时 PID 1 是本机 systemd，没有 Android 用户空间或虚拟机。
- 本地维护者可以在 Linux 安装 Python 3.11+、ShellCheck、cpio、dtc、binutils 和 qemu-user-static，执行 make check。将官方已校验的 magiskboot 放在 PATH 可运行独立回读测试。make prepare 下载哈希锁定的工具并实际运行 ARM64 BusyBox。全量构建请使用 Actions，脚本要求干净工作目录和非 root 用户，RootFS 任务需要 sudo。
