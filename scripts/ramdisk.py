"""Build reproducible Linux newc with real device entries, without root or a base image."""
import argparse
import gzip
import hashlib
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile

BASE = Path(__file__).resolve().parents[1] / "ramdisk"
EPOCH = 0


def align(data, n=4):
    return data + bytes(-len(data) % n)


def tree(binary):
    applets = (BASE/"applets").read_text().split()
    exe = stat.S_IFREG | 0o755
    files = {d: (stat.S_IFDIR | 0o755, b"", 0, 0)
             for d in "bin sbin dev proc sys run etc newroot".split()}
    files["dev/console"] = (stat.S_IFCHR | 0o600, b"", 5, 1)
    files["dev/null"] = (stat.S_IFCHR | 0o666, b"", 1, 3)
    files["dev/kmsg"] = (stat.S_IFCHR | 0o600, b"", 1, 11)
    files["init"] = (exe, (BASE/"init").read_bytes(), 0, 0)
    files["bin/busybox"] = (exe, binary.read_bytes(), 0, 0)
    for a in applets:
        name = "sbin/mdev" if a == "mdev" else "bin/" + a
        files[name] = (stat.S_IFLNK | 0o777, b"/bin/busybox", 0, 0)
    return files


def build(files):
    data = bytearray()
    for i, (name, (mode, raw, major, minor)) in enumerate(
            [*files.items(), ("TRAILER!!!", (0, b"", 0, 0))], start=1):
        path = name.encode() + b"\0"
        fields = [i, mode, 0, 0, 2 if stat.S_ISDIR(mode) else 1, EPOCH, len(raw),
                  0, 0, major, minor, len(path), 0]
        header = b"070701" + b"".join(f"{n:08x}".encode() for n in fields)
        data.extend(align(header + path))
        data.extend(align(raw))
    return gzip.compress(align(bytes(data), 512), mtime=0)


def unpack(blob):
    data = gzip.decompress(blob)
    off, result = 0, {}
    while data[off:off+6] == b"070701":
        f = [int(data[i:i+8], 16) for i in range(off+6, off+110, 8)]
        off += 110
        if f[2] or f[3] or f[11] < 2 or data[off+f[11]-1]:
            raise ValueError("bad owner/name")
        name = data[off:off+f[11]-1].decode()
        off = (off + f[11] + 3) & ~3
        if name == "TRAILER!!!":
            if f[6] or any(data[off:]):
                raise ValueError("trailing data")
            return result
        if name in result or name.startswith("/") or ".." in name.split("/"):
            raise ValueError("bad cpio path")
        result[name] = (f[1], data[off:off+f[6]], f[9], f[10])
        off = (off + f[6] + 3) & ~3
    raise ValueError("incomplete newc")


def verify(binary, blob):
    files = unpack(blob)
    if files != tree(binary):
        raise ValueError("ramdisk content mismatch")
    hdr = files["bin/busybox"][1]
    if hdr[:6] != b"\x7fELF\x02\x01" or hdr[18:20] != b"\xb7\0":
        raise ValueError("BusyBox must be AArch64 ELF")
    if b"INTERP" in subprocess.check_output(["readelf", "-l", binary]):
        raise ValueError("BusyBox must be static")
    raw = gzip.decompress(blob)
    listing = subprocess.check_output(["cpio", "-it", "--quiet"], input=raw).decode().splitlines()
    if listing != list(files):
        raise ValueError("cpio listing mismatch")
    qemu = shutil.which("qemu-aarch64-static") or shutil.which("qemu-aarch64")
    with tempfile.TemporaryDirectory() as tmp:
        # Extract regular files only. Verify char devices via newc metadata.
        subprocess.run(["cpio", "-id", "--quiet", "bin/busybox", "init"], cwd=tmp, input=raw, check=True)
        bb = [qemu, "./bin/busybox"]
        applets = set(subprocess.check_output(bb+["--list"], cwd=tmp).decode().splitlines())
        missing = set((BASE/"applets").read_text().split()) - applets
        if missing:
            raise ValueError(f"missing BusyBox applets: {missing}")
        subprocess.run(bb+["sh", "-n", "./init"], cwd=tmp, check=True)
        # Execute real ash functions against simulated sysfs, never against disks.
        source = (BASE/"init").read_text().rsplit("\nmain\n", 1)[0]
        probe = source + '\nfind_userdata "$1"\n'
        # User-mode QEMU cannot directly follow guest execve without binfmt.
        # Use host tools for external commands in the mock, QEMU for ash.
        probe = probe.replace("export PATH=/bin:/sbin", "export PATH=/usr/bin:/bin")
        root = Path(tmp)/"blocks"
        root.mkdir()
        for name, label, code in [("sda1", "metadata", 1), ("sdd9", "userdata", 0),
                                  ("sde10", "userdata", 2)]:
            node = root/name
            node.mkdir()
            (node/"partition").touch()
            (node/"uevent").write_text("PARTNAME="+label+"\n")
            p = subprocess.run(bb+["sh", "-c", probe, "probe", root], cwd=tmp, capture_output=True)
            if p.returncode != code or (not code and p.stdout != b"/dev/sdd9\n"):
                raise ValueError(f"partition test: {p}")
        check = source.replace("export PATH=/bin:/sbin", "export PATH=/usr/bin:/bin")+'\nf2fs_check "$1"\n'
        for first, second, code in [(0, 0, 0), (8, 8, 0), (8, 0, 1), (0x2000, 0x2000, 1), (1, 1, 1)]:
            buf = bytearray(8192)
            for offset, flags in [(1024, first), (5120, second)]:
                buf[offset:offset+4] = (0xf2f52010).to_bytes(4, "little")
                buf[offset+2180:offset+2184] = flags.to_bytes(4, "little")
            (Path(tmp)/"probe.fs").write_bytes(buf)
            p = subprocess.run(bb+["sh", "-c", check, "probe", "probe.fs"], cwd=tmp)
            if p.returncode != code:
                raise ValueError("F2FS feature gate")
    print("Verified ARM64 BusyBox, applets, ash, cpio and partition selection", hashlib.sha256(blob).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    opts = parser.parse_args()
    packed = build(tree(opts.binary))
    verify(opts.binary, packed)
    opts.output.write_bytes(packed)
