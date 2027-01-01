# Chopin Debian Server · Experimental

为 Redmi Note 10 Pro 5G 国行与 POCO X3 GT（chopin，MT6891/MT6893）构建原生 Debian 12 ARM64 最小系统。内核 4.14.186，systemd 直接作为 PID 1，支持公钥 SSH、USB RNDIS、可选 Docker 和本地 tty1。没有桌面、Android 用户空间或常驻模拟器。

**本仓库没有真机启动记录。国行 V12.5.3.0.RKPCNXM 的原厂 Wi-Fi 模块与当前方案不兼容。首次验证请使用 USB 网络。格式化 userdata 将清空所有 Android 用户数据。**

## 在 GitHub 上构建

进入 [Actions → Chopin Debian Experimental](https://github.com/Jeinse/chopin-debian/actions/workflows/build.yml)，选择 Run workflow。默认每次从源码构建，使用 compatibility 配置，安装 Docker，不发布 Release。无需本地编译。

| 要做的事 | 输入项 |
|---|---|
| 只构建内核、RootFS、initramfs | 保持默认，不填固件 |
| 国行 Android 11 离线打包验证 | firmware 填 V12.5.3.0.RKPCNXM，boot_bytes 填 134217728，勾选 bundle。数值来自该版官方原始镜像的 AVB 末端，仍须对照实机容量 |
| 测试其他原厂固件 | 使用匹配设备的官方 Fastboot TGZ 直链、完整 SHA-256 和分区容量。具体条件见构建说明。国行与全球版必须分开 |
| 实验性节电构建 | 另开一次运行选择 headless，会关闭显示路径和部分硬件。先验证 compatibility 和独立回退 |

下载同次运行的 `chopin-Experimental`。有固件时包含独立生成的未签名 boot.img，完整原厂 DT 表保留。Recovery 方案使用带数值属主、ACL 和扩展属性的 rootfs.tar.gz。只有只读的 preflight.py，不提供自动写入脚本。**未确认实际分区、固件与引导策略时，不要刷入。**

## 验证范围

| 功能 | 本仓库证据 |
|---|---|
| 内核与根文件系统 | Actions 编译、配置、符号表、ARM64 ELF 与归档安全检查 |
| initramfs 与 boot | ARM64 BusyBox、newc、分区识别、F2FS 检查。国行官方 boot 与原厂 DTBO 离线解析，MagiskBoot 二次解包比对 |
| Wi-Fi | 国行 12.5.3 缺 connfem，符号 CRC 冲突。构建记录 wifi-abi.json，禁止强载或跨区借用驱动 |
| 启动、RNDIS、SSH、屏幕、键盘、容器、充电与温控 | 均待真机验证。上游其他固件的运行记录不计入本项目验收 |

- [构建参数、版本锁和复现](docs/build.md)
- [安装前检查、SSH 初始化、安全边界和回退](docs/install.md)
- [三个上游仓库、原厂镜像和模块兼容性](docs/upstream.md)
- [故障排查与实机反馈模板](docs/troubleshooting.md)

所有固件只从设备所有者有权使用的来源获取。仓库不包含原厂镜像、闭源模块、个人凭据或设备校准数据。内核及对应补丁遵循原项目 GPL-2.0 条款，Debian 软件包各自保留许可。上游设备脚本未统一明确授权，公开再分发前须自行核实权利。
