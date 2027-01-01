#!/usr/bin/python3
"""Strict subset of Android liblp. Only read local, single-device, linear A/B layouts."""
from hashlib import sha256
from pathlib import Path
import os
import re
import struct
import subprocess


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(blob, pos):
    expected = blob[pos:pos+32]
    need(sha256(blob[:pos] + bytes(32) + blob[pos+32:]).digest() == expected, "LP checksum")


def mapping(device, size, slot):
    """Return (physical sector, count) for the selected vendor partition."""
    need(slot in ("a", "b"), "missing slot")
    device.seek(4096)
    geo = device.read(4096)
    magic, length = struct.unpack_from("<II", geo)
    need(magic == 0x616c4467 and length == 52, "LP geometry")
    digest(geo[:length], 8)
    maximum, slots, block = struct.unpack_from("<III", geo, 40)
    need(2 <= slots <= 3 and 128 <= maximum <= 4194304 and block == 4096, "LP slot geometry")
    device.seek(12288 + maximum * (slot == "b"))
    data = device.read(maximum)
    magic, major, minor, n = struct.unpack_from("<IHHI", data)
    need(magic == 0x414c5030 and major == 10 and minor <= 2 and n in (128, 256), "LP header")
    digest(data[:n], 12)
    length, = struct.unpack_from("<I", data, 44)
    tables = data[n:n+length]
    need(len(tables) == length and sha256(tables).digest() == data[48:80], "LP tables")

    def rows(offset, width):
        start, count, stride = struct.unpack_from("<III", data, offset)
        need(width == stride and start + count * stride <= length, "LP descriptor")
        return [tables[i:i+stride] for i in range(start, start + count*stride, stride)]

    devices = rows(116, 64)
    need(len(devices) == 1, "multiple super devices")
    first, _, _, total, name, flags = struct.unpack("<QIIQ36sI", devices[0])
    need(name.rstrip(b"\0") == b"super" and flags == 0 and total == size and
         first*512 >= 12288 + 2*slots*maximum, "unexpected super device")
    extents = rows(92, 24)
    target = ("vendor_" + slot).encode()
    hits, selected, ranges = 0, [], []
    for row in rows(80, 52):
        name, attr, start, count, _ = struct.unpack("<36sIIII", row)
        active = name.rstrip(b"\0") == target
        if active:
            hits += 1
            need(attr == 1 and count, "vendor must be read-only and inactive updates are required")
        need(start + count <= len(extents), "LP extent index")
        for record in extents[start:start+count]:
            sectors, kind, base, source = struct.unpack("<QIQI", record)
            need(not kind and not source and sectors and first <= base and (base+sectors)*512 <= size,
                 "unsupported super extent")
            ranges.append((base, base+sectors))
            if active:
                selected.append((base, sectors))
    ranges.sort()
    need(all(a[1] <= b[0] for a, b in zip(ranges, ranges[1:])), "overlapping extents")
    need(hits == 1 and selected, "ambiguous vendor")
    return selected


def partition(label):
    found = []
    for node in Path("/sys/class/block").glob("sd*"):
        if not (node / "partition").exists() or "/usb" in str(node.resolve()):
            continue
        if f"PARTNAME={label}" in (node/"uevent").read_text().splitlines():
            dev = Path("/dev", node.name)
            st = dev.stat()
            need(dev.is_block_device() and (node/"dev").read_text().strip() ==
                 f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}", "device mismatch")
            found.append(dev)
    need(len(found) == 1, f"expected one {label}")
    return found[0]


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def mount_ro(dev, path):
    if not os.path.ismount(path):
        subprocess.run(["mount", "-t", "ext4", "-o", "ro,noload,nodev,nosuid,noexec", dev, path], check=True)
    need(os.stat(path).st_dev == Path(dev).stat().st_rdev and
         os.statvfs(path).f_flag & os.ST_RDONLY, "untrusted mount")


def main():
    slot = re.findall(r"(?:^|\s)androidboot.slot_suffix=_([ab])(?=\s|$)", Path("/proc/cmdline").read_text())
    need(len(slot) == 1, "ambiguous Android slot")
    superdev, nvdata = partition("super"), partition("nvdata")
    with superdev.open("rb") as device:
        extents = mapping(device, device.seek(0, 2), slot[0])
    name = "chopin-vendor-" + slot[0]
    table, start = [], 0
    devno = (Path("/sys/class/block")/superdev.name/"dev").read_text().strip()
    for base, count in extents:
        table.append(f"{start} {count} linear {devno} {base}")
        start += count
    spec = "\n".join(table)
    dev = Path("/dev/mapper") / name
    if not dev.exists():
        subprocess.run(["dmsetup", "create", name, "--readonly", "--table", spec], check=True)
    need(output("dmsetup", "table", name) == spec and output("blockdev", "--getro", dev) == "1",
         "incorrect mapping")
    mount_ro(dev, "/vendor")
    mount_ro(nvdata, "/mnt/nvdata")
    directory = Path("/vendor/lib/modules")
    for mod in ("conninfra", "connfem", "wmt_chrdev_wifi", "wlan_drv_gen4m", "bt_drv_6893"):
        path = directory / (mod+".ko")
        if mod == "bt_drv_6893" and not path.exists():
            continue
        need(path.resolve().is_relative_to(Path("/vendor")), "module outside vendor")
        # Linux 4.14 same_magic() ignores the release suffix only with symbol CRCs.
        magic = output("modinfo", "-F", "vermagic", path).split()
        need(magic[1:] == ["SMP", "preempt", "mod_unload", "modversions", "aarch64"] and
             magic[0].split("-")[0] == os.uname().release.split("-")[0], f"vermagic mismatch: {mod}")
        if magic[0] != os.uname().release:
            need("module_layout" in output("modprobe", "--show-modversions", path), f"no CRCs: {mod}")
    # insmod in the upstream startup script enforces symbol CRCs. Never use -f.


if __name__ == "__main__":
    main()
