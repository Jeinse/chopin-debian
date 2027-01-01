#!/usr/bin/env python3
"""Read-only audit. No command here changes device state."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_files(folder):
    seen = set()
    for line in (folder/"SHA256SUMS").read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        path = folder/name
        require(re.fullmatch(r"[a-zA-Z0-9_./-]+", name) and name not in seen and
                path.resolve().is_relative_to(folder.resolve()) and not path.is_symlink(), "invalid manifest")
        with path.open("rb") as f:
            h = hashlib.sha256()
            for chunk in iter(lambda: f.read(1024*1024), b""):
                h.update(chunk)
        require(h.hexdigest() == digest, "SHA-256 mismatch: " + name)
        seen.add(name)
    require({"boot.img", "rootfs.tar.gz", "build-info.json", "boot-info.json", "initramfs.cpio.gz",
             "kernel/Module.symvers"} <= seen, "incomplete verification kit")
    return json.loads((folder/"boot-info.json").read_text())


def command(*args):
    return subprocess.run(["fastboot", *args], capture_output=True, text=True, timeout=15, check=True)


def getvar(key):
    p = command("getvar", key)
    matches = re.findall(r"^(?:\(bootloader\)\s*)?"+re.escape(key)+r":\s*(\S+)\s*$",
                         p.stderr+"\n"+p.stdout, re.M)
    require(len(matches) == 1, f"unknown {key}")
    return matches[0]


def audit(get, report):
    require(get("product") == "chopin", "wrong product")
    require(get("unlocked") == "yes", "bootloader not confirmed unlocked")
    require(get("is-userspace") == "no", "use bootloader fastboot")
    require(get("has-slot:boot") == "yes" and get("has-slot:userdata") == "no", "unknown slot layout")
    slot = get("current-slot")
    require(slot in ("a", "b"), "unknown slot")
    target = "boot_" + slot
    size = int(get("partition-size:"+target), 0)
    require(size == report["partition_bytes"] and 0 < report["output"]["image_bytes"] <= size, "boot capacity")
    userdata = int(get("partition-size:userdata"), 0)
    require(userdata > 0, "userdata unknown")
    print(f"Experimental | {target} {size} bytes | userdata {userdata} bytes")
    print("只读检查结束。尚未确认固件、AVB 策略、F2FS 或真机启动兼容性。没有写入设备。")


if __name__ == "__main__":
    try:
        base = Path(__file__).resolve().parent
        info = check_files(base)
        build = json.loads((base/"build-info.json").read_text())
        print("目标固件", build["firmware"]["version"], "Wi-Fi ABI", build.get("wifi_abi", "unverified"))
        if build.get("wifi_abi") == "blocked":
            print("该版原厂无线模块不兼容。请保留 USB 网络，不要强制加载模块。")
        if sys.argv[1:] == ["--files-only"]:
            print("SHA-256 OK，未访问设备。")
            sys.exit(0)
        require(len(sys.argv) == 1, "usage: python3 preflight.py [--files-only]")
        devices = command("devices").stdout.strip().splitlines()
        require(len(devices) == 1 and devices[0].split()[-1] == "fastboot", "connect exactly one fastboot device")
        audit(getvar, info)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"STOP: {exc}")
