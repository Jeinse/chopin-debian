#!/usr/bin/env bash
# Executed by the patched upstream builder while binfmt and /dev are available.
set -euo pipefail
r=$1
[[ $r == "$WORK/debian/rootfs" && -d $r/etc/ssh ]] || exit 2
cd "$PROJECT"
put() { sudo install -D -m "$1" "system/$2" "$r/$3"; }
put 0755 firstboot usr/local/libexec/chopin-firstboot
put 0755 vendor.py usr/local/libexec/chopin-vendor
put 0644 chopin-firstboot.service etc/systemd/system/chopin-firstboot.service
put 0644 ssh.conf etc/systemd/system/ssh.service.d/20-firstboot.conf
printf 'chopin-debian-12-v1\n' | sudo tee "$r/etc/chopin-root" >/dev/null
sudo install -d -m 0700 "$r/etc/chopin"
sudo install -d -m 0755 "$r/mnt/vendor" "$r/mnt/nvdata" "$r/vendor"
sudo install -D -m 0755 "$WORK/busybox/bin/busybox" "$r/usr/local/libexec/busybox"
sudo ln -s /usr/local/libexec/busybox "$r/usr/sbin/mdev"
sudo systemctl --root="$r" set-default multi-user.target
if [[ $CHOPIN_PROFILE == compatibility ]]; then
    sudo systemctl --root="$r" enable getty@tty1.service
fi
if [[ $DOCKER == true ]]; then
    sudo systemctl --root="$r" enable containerd.service docker.service
fi
# Intentional host-side manifest, owned by the runner.
# shellcheck disable=SC2024
sudo chroot "$r" dpkg-query -W > "$WORK/packages.tsv"
sudo chroot "$r" dpkg --print-architecture | grep -Fx arm64
sudo chroot "$r" /bin/sh -ec 'test -x /sbin/init; test -x /lib/systemd/systemd; /lib/systemd/systemd --version'
# Host keys created by package postinst, random seeds and logs are per-device.
sudo find "$r/etc/ssh" -maxdepth 1 -name 'ssh_host_*' -delete
sudo rm -f "$r/var/lib/systemd/random-seed" "$r/etc/machine-info" "$r/etc/.pwd.lock"
sudo find "$r/var/log" -type f -exec truncate -s 0 {} +
sudo find "$r/etc" -name '*snakeoil*' -type f -delete
# Remove even empty enrollment directories before archiving. Never touch runner HOME.
sudo find "$r/root" "$r/home" -depth -path '*/.ssh*' -delete
