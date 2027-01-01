"""Stream the final archive before allowing it into the artifact directory."""
import sys
import tarfile
import re
from pathlib import PurePosixPath as P


def check(archive, docker):
    seen = set()
    required = {"etc/chopin-root", "etc/machine-id", "etc/shadow", "usr/sbin/sshd",
                "usr/local/libexec/chopin-firstboot", "usr/local/libexec/chopin-vendor",
                "etc/systemd/system/ssh.service.d/20-firstboot.conf",
                "etc/systemd/system/chopin-firstboot.service", "usr/lib/systemd/systemd",
                "usr/sbin/init", "usr/local/sbin/poco-wifi-start"}
    with tarfile.open(archive, "r|gz") as tf:
        for obj in tf:
            path = P(obj.name)
            name = str(path)
            if path.is_absolute() or ".." in path.parts or name in seen:
                raise ValueError(name)
            seen.add(name)
            if (path.name in {"authorized_keys", "authorized_keys2", "owner.pub", "WIFI", "random-seed",
                              "poco-dm-vendor-a", "haptic-periodic-aarch64", "qemu-aarch64-static"}
                    or path.name.startswith("ssh_host_") or path.suffix in {".ko", ".nvram"}
                    or name.endswith("wpa_supplicant-wlan0.conf") or ".ssh" in path.parts):
                raise ValueError(f"unexpected payload: {name}")
            if name == "etc/machine-id" and (obj.size or not obj.isfile()):
                raise ValueError("nonempty machine id")
            if name == "usr/sbin/init" and (not obj.issym() or not obj.linkname.endswith("/systemd/systemd")):
                raise ValueError("init is not systemd")
            if not obj.isfile():
                continue
            file = tf.extractfile(obj)
            if name == "etc/shadow":
                rows = {l.split(":")[0]: l.split(":")[1] for l in file.read().decode().splitlines()}
                if any(not rows[u].startswith(("!", "*")) for u in ("root", "poco")):
                    raise ValueError("unlocked password")
                continue
            first = file.read(65536)
            if name in ("usr/lib/systemd/systemd", "usr/sbin/sshd"):
                if first[:6] != b"\x7fELF\x02\x01" or first[18:20] != b"\xb7\0":
                    raise ValueError(f"not ARM64: {name}")
            if name == "etc/chopin-root" and first.strip() != b"chopin-debian-12-v1":
                raise ValueError("invalid root marker")
            if name.startswith(("etc/", "home/", "root/", "var/lib/", "tmp/")):
                data = first
                while data:
                    if re.search(rb"(?m)^-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----\r?$", data):
                        raise ValueError(f"private key: {name}")
                    chunk = file.read(65536)
                    data = data[-128:] + chunk if chunk else b""
    if required - seen:
        raise ValueError(f"missing: {required - seen}")
    if ("usr/sbin/dockerd" in seen or "usr/bin/dockerd" in seen) != docker:
        raise ValueError("Docker selection mismatch")
    print(f"checked {len(seen)} archive entries, Debian ARM64, locked accounts, Docker={docker}")


if __name__ == "__main__":
    check(sys.argv[1], sys.argv[2] == "true")
