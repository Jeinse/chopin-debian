# Chopin Debian Server · Experimental

面向 Redmi Note 10 Pro 5G / POCO X3 GT（chopin）的原生 Debian 12 ARM64 服务器。使用 GitHub Actions 交叉编译 4.14.186、构建 systemd 根文件系统和独立 BusyBox initramfs，可按原厂 boot v2 生成未签名候选镜像。**尚未真机验证。格式化 userdata 会清空所有 Android 用户数据。**

打开 Actions → Chopin Debian Experimental → Run workflow。默认 compatibility、Docker 开启、不发布。留空固件只构建组件。需要匹配地区的原厂 Fastboot ROM、SHA-256 和 boot 槽分区的实测容量才能打包。没有自动刷写、AVB 修改或解锁功能。

- [构建与版本锁](docs/build.md)
- [安装、验收与回退](docs/install.md)
- [上游证据和实现差异](docs/upstream.md)
- [故障排查](docs/troubleshooting.md)
