import gzip
import hashlib
import io
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tarfile
import tempfile
import unittest

from scripts import boot, firmware, preflight, ramdisk, verify_rootfs
from system.vendor import mapping

DTS = """/dts-v1/;
/ {
 compatible = "mediatek,MT6893";
 model = "CHOPIN";
 cpus {};
 chosen {};
 pinctrl {};
 dsi@1400e000 {
    panel1@0 { compatible = "xiaomi,k10a_test"; };
 };
};
"""


def fake_kernel():
    return bytes(56)+b"ARM\x64"+bytes(4096)


def fake_boot(dts=DTS):
    dtb = subprocess.check_output(["dtc", "-q", "-I", "dts", "-O", "dtb"], input=dts.encode())
    page = 4096
    head = bytearray(page)
    head[:8] = b"ANDROID!"
    struct.pack_into("<10I", head, 8, 0, 0x40080000, 0, 0x44000000, 0, 0, 0x40000100, page, 2, 123)
    struct.pack_into("<IQIIQ", head, 1632, 0, 0, boot.HEADER, len(dtb), 0x47c00000)
    rd = ramdisk.build({"init": (0o100755, b"stock", 0, 0)})
    return boot.assemble(head, gzip.compress(fake_kernel(), mtime=0), rd, dtb, page,
                         b"console=ttyS0 init=/system/bin/init skip_initramfs androidboot.hardware=mt6893")


def with_avb(raw):
    salt = b"1234"
    entry = bytearray(176)
    struct.pack_into(">QQQ32sIII", entry, 0, 2, 160, len(raw), b"sha256", 4, 4, 32)
    entry[132:172] = b"boot"+salt+hashlib.sha256(salt+raw).digest()
    vb = bytearray(256)
    struct.pack_into(">4sIIQQI", vb, 0, b"AVB0", 1, 0, 0, 192, 0)
    struct.pack_into(">QQ", vb, 96, 0, len(entry))
    vb.extend(entry+bytes(16))
    footer = struct.pack(">4sIIQQQ28x", b"AVBf", 1, 0, len(raw), len(raw), len(vb))
    return (raw+vb).ljust(65536-64, b"\0")+footer


class BootTest(unittest.TestCase):
    def test_valid_avb_and_corruption(self):
        data = with_avb(fake_boot())
        report, _ = boot.parse(data)
        self.assertEqual(report["avb"]["boot_digest_checked"], "sha256")
        bad = bytearray(data)
        bad[4096] ^= 1
        with self.assertRaisesRegex(ValueError, "digest"):
            boot.parse(bad)
        with self.assertRaises(ValueError):
            boot.parse(data[:-1])

    def test_reject_bad_header_sizes(self):
        for offset, value in ((40, 3), (36, 0), (8, 0xffffffff), (1648, 0), (1632, 1), (1644, 0)):
            data = bytearray(fake_boot())
            struct.pack_into("<I", data, offset, value)
            with self.assertRaises(ValueError):
                boot.parse(data)

    def test_reject_overlay_and_wrong_board(self):
        for dts in (DTS.replace("cpus", "fragment@0"), DTS.replace("k10a", "other"), DTS.replace("6893", "1234")):
            with self.assertRaises(ValueError):
                boot.parse(fake_boot(dts))

    def test_args(self):
        new = boot.cmdline("skip_initramfs rdinit=/bad init=/bad console=ttyS0", True)
        self.assertEqual(new, b"console=ttyS0 rdinit=/init net.ifnames=0 console=tty0")
        with self.assertRaises(ValueError):
            boot.cmdline("x"*1536, False)

    def test_magisk_roundtrip(self):
        exe = os.environ.get("MAGISKBOOT") or shutil.which("magiskboot")
        if not exe:
            self.skipTest("set MAGISKBOOT to exercise independent unpack")
        with tempfile.TemporaryDirectory() as tmp:
            stock, image, rd = [Path(tmp)/x for x in ("stock", "kernel", "rd")]
            stock.write_bytes(with_avb(fake_boot()))
            image.write_bytes(fake_kernel()+b"new")
            rd.write_bytes(ramdisk.build({"init": (0o100755, b"new", 0, 0)}))
            candidate, info = boot.pack(stock, image, rd, 65536, Path(exe))
            result, parts = boot.parse(candidate)
            self.assertIsNone(result["avb"])
            self.assertFalse(info["signed"])
            self.assertEqual(parts["ramdisk"], rd.read_bytes())
            self.assertEqual(gzip.decompress(parts["kernel"]), image.read_bytes())
            with self.assertRaisesRegex(ValueError, "capacity"):
                boot.pack(stock, image, rd, 4096, Path(exe))
            image.write_bytes(fake_kernel()+os.urandom(65536))
            with self.assertRaisesRegex(ValueError, "exceeds"):
                boot.pack(stock, image, rd, 65536, Path(exe))

    def test_newc(self):
        files = {"init": (0o100755, b"#!/bin/sh", 0, 0), "dev/console": (0o20600, b"", 5, 1)}
        data = ramdisk.build(files)
        self.assertEqual(ramdisk.unpack(data), files)
        self.assertEqual(data, ramdisk.build(files))
        with self.assertRaises(ValueError):
            ramdisk.unpack(gzip.compress(gzip.decompress(data) + b"extra"))


class SupplyTest(unittest.TestCase):
    def test_firmware(self):
        version = "V14.0.6.0.TKPMIXM"
        prefix = f"chopin_global_images_{version}_"
        url = f"https://cdnorg.d.miui.com/{version}/{prefix}sample.tgz"
        for bad in (url.replace("global_", ""), url.replace("chopin", "ares"),
                    url.replace("cdnorg.d.miui.com", "127.0.0.1"), url+"?secret=123"):
            with self.assertRaises(ValueError):
                firmware.resolve(bad, "a"*64)
        with tempfile.TemporaryDirectory() as tmp:
            source, dest = Path(tmp)/"input.tgz", Path(tmp)/"out"
            with tarfile.open(source, "w:gz") as tf:
                data = fake_boot()
                entry = tarfile.TarInfo(prefix+"13.0/images/boot.img")
                entry.size = len(data)
                tf.addfile(entry, io.BytesIO(data))
            meta = firmware.resolve(url, boot.sha(source.read_bytes()))
            firmware.extract(source, dest, meta)
            self.assertEqual(dest.read_bytes(), data)
            with self.assertRaises(ValueError):
                firmware.extract(source, dest, firmware.resolve(url, "0"*64))

    def test_private_archive(self):
        for name, data in (("etc/ssh/ssh_host_rsa_key", b""), ("home/user/.ssh/authorized_keys", b""),
                           ("etc/bad", b"-----BEGIN OPENSSH PRIVATE KEY-----\n"),
                           ("etc/machine-id", b"1234"), ("vendor/foo.ko", b"")):
            with tempfile.NamedTemporaryFile() as f:
                with tarfile.open(f.name, "w:gz") as tf:
                    entry = tarfile.TarInfo(name)
                    entry.size = len(data)
                    tf.addfile(entry, io.BytesIO(data))
                with self.assertRaisesRegex(ValueError, "unexpected|private key|machine id"):
                    verify_rootfs.check(f.name, False)

    def test_fastboot_fail_closed(self):
        ok = {"product":"chopin", "unlocked":"yes", "is-userspace":"no", "has-slot:boot":"yes",
              "has-slot:userdata":"no", "current-slot":"b", "partition-size:boot_b":"0x8000000",
              "partition-size:userdata":"0x400000000"}
        report = {"partition_bytes":134217728, "output":{"image_bytes":1024000}}
        preflight.audit(ok.get, report)
        for key in ok:
            with self.assertRaises(ValueError):
                preflight.audit({**ok, key:"unknown"}.get, report)

    def test_lp_readonly_geometry(self):
        geo = bytearray(struct.pack("<II32xIII", 0x616c4467, 52, 4096, 2, 4096))
        geo[8:40] = hashlib.sha256(geo).digest()
        size = 4096 * 1024
        tables = (struct.pack("<36sIIII", b"vendor_b", 1, 0, 1, 0) +
                  struct.pack("<QIQI", 512, 0, 2048, 0) +
                  struct.pack("<QIIQ36sI", 2048, 4096, 0, size, b"super", 0))
        h = bytearray(128)
        struct.pack_into("<IHHI", h, 0, 0x414c5030, 10, 0, 128)
        struct.pack_into("<I32s", h, 44, len(tables), hashlib.sha256(tables).digest())
        struct.pack_into("<12I", h, 80, 0, 1, 52, 52, 1, 24, 0, 0, 48, 76, 1, 64)
        h[12:44] = hashlib.sha256(h).digest()
        image = (bytes(4096)+geo).ljust(16384, b"\0")+h+tables
        self.assertEqual(mapping(io.BytesIO(image), size, "b"), [(2048, 512)])
        for content, slot in ((image, "a"), (image[:-1]+b"x", "b")):
            with self.assertRaises(ValueError):
                mapping(io.BytesIO(content), size, slot)
