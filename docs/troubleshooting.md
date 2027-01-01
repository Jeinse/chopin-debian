# 故障排查和实机记录

| 现象 | 检查与停止条件 |
|---|---|
| Actions 失败 | 打开失败步骤和对应 logs。核对锁定提交、Runner 磁盘、QEMU 注册、快照签名、官方 URL 和哈希。不要关闭校验。仅从成功的汇总任务取包 |
| 打包拒绝 DTB 或 AVB | 确认同版本完整 Fastboot ROM、原厂 DT 表和独立 dtbo。只支持既定 v2 布局，拒绝复合树、异常尾部或未知压缩。不要换成 Image.gz-dtb 或社区 chopin.dtb |
| 黑屏、回 Fastboot | 区分 Bootloader 拒绝、早期内核、init 和面板故障。回到独立 Recovery，保留现场，读 /sys/fs/pstore 下已有记录。若无可用 ramoops 或 UART，停在只读阶段，不能凭黑屏定位 |
| init 停止 | 控制台与 kmsg 查找 chopin: STOP。具备 pmsg0 时还尝试记录失败原因。检查唯一 userdata、F2FS 双超级块、挂载和 /etc/chopin-root 标记。绝不自动格式化或修复。重启后 /run 会丢失，pstore 不保证保留 |
| USB 无接口 | 检查数据线、手机 USB 角色、/sys/class/udc、configfs、/run/network-mode、/run/rndis-interface。只有唯一 UDC 才绑定。使用静态地址，排除电脑路由冲突。接入 OTG 网卡会优先使用外部 DHCP |
| SSH 拒绝 | 检查 /etc/chopin/owner.pub 的单行 Ed25519、公钥权限及属主，journalctl -b -u chopin-firstboot -u ssh。首次成功后种子公钥被移除。密钥丢失时在可信 Recovery 替换 poco 的 authorized_keys 并恢复数值属主和权限 |
| Wi-Fi 无法启动 | 查看 journalctl -b -u poco-wifi、/var/log/poco-wifi-start.log、dmesg 中的 Unknown symbol、disagrees about version、firmware 等。检查 slot_suffix、OTA 合并、只读 ext4 和本机 vendor 模块。禁止强载或移植他机校准 |
| 只有黑屏但 SSH 正常 | 检查 /proc/fb、/sys/class/graphics、/proc/consoles、systemctl status getty@tty1、/proc/bus/input/devices、dmesg 中 DSI 和 DRM 日志。先确认已给 poco 设置本地密码。OTG 键盘和 USB gadget 使用同一物理口 |
| Docker 无法启动 | 查看 journalctl -b -u docker -u containerd、/proc/cmdline、/proc/cgroups、findmnt -t cgroup、iptables -V。检查 overlay2 在当前 F2FS 上的 xattr 和 d_type。不要用关闭安全机制来掩盖问题 |
| 供电异常 | 检查 /run/poco-battery-guard/status.json 时间戳、journalctl -u poco-battery-guard、/sys/class/power_supply 和 thermal_zone 温度。USB 在线不代表输入功率充足。异常发热、鼓包、持续放电或保护告警时停止测试，安全断电 |

## 反馈模板

每条验证请注明机型、地区、完整固件、槽位、boot 和 userdata 大小、构建提交、运行 ID、组件哈希、启动方式与重复次数。按以下顺序单独记录通过、失败或未测，不要把 CI 通过记作硬件通过。

1. 引导到 systemd，挂载点和重启一致性，USB RNDIS 及 SSH。
2. Wi-Fi 模块及重连、屏幕 tty1、OTG 键盘和网卡。
3. Docker 容器、卷读写、网络、断电后文件系统检查。
4. 充电和放电、温度、重插、受控负载、长时稳定性，最后才对比 Headless。

可采集 `cat /run/chopin-init.log`、`journalctl -b -k`、`journalctl -b -p warning`、`systemctl --failed`。贴出必要片段前删除序列号、MAC、SSID、IP、密钥、令牌和设备专属数据。不要上传完整分区或 NVRAM。
