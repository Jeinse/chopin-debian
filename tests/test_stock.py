import json
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

from scripts import abi, boot, firmware, preflight


def table(fdt):
    return struct.pack(">10I24x", 0xd7b7ab1e, len(fdt)+64, 32, 32, 1, 32, 2048, 0,
                       len(fdt), 64) + fdt


def dtc(text):
    return subprocess.check_output(["dtc", "-@", "-q", "-I", "dts", "-O", "dtb"], input=text.encode())


class StockTest(unittest.TestCase):
    def test_external_android_table(self):
        base = table(dtc("""/dts-v1/; / {
            compatible = "mediatek,MT6893";
            cpus {}; chosen {}; pinctrl {};
            dsi@1400e000 { panel1@0 { compatible = "generic"; }; };
        };"""))
        overlay = table(dtc("""/dts-v1/; /plugin/;
            / { model = "CHOPIN";
               fragment@0 { target-path = "/dsi@1400e000/panel1@0";
                  __overlay__ { compatible = "k10a_unit_test"; }; };
            };"""))
        with self.assertRaises(ValueError):
            boot.device_tree(base)
        result = boot.device_tree(base, overlay)
        self.assertEqual(result["sha256"], boot.sha(base))
        self.assertTrue(result["android_dt_table"])
        with self.assertRaises(ValueError):
            boot.device_tree(base, overlay.replace(b"CHOPIN", b"WRONG!"))
        with self.assertRaises(ValueError):
            boot.single_fdt(base[:16]+struct.pack(">I", 2)+base[20:])

    def test_reference_binding(self):
        lock = json.loads(Path("config/abi/V12.5.3.0.RKPCNXM.json").read_text())
        source = firmware.resolve("V12.5.3.0.RKPCNXM", "")
        self.assertEqual(source["sha256"], lock["archive_sha256"])
        self.assertEqual(source["region"], "CN")
        self.assertEqual(firmware.resolve("V14.0.6.0.TKPMIXM", "")["region"], "MI")
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp)/"Module.symvers"
            f.write_text("0xaf65797c module_layout vmlinux EXPORT_SYMBOL\n")
            result = abi.check(f, lock["modules"])
            self.assertEqual(result["status"], "blocked")
            self.assertEqual(result["missing_required"], ["connfem"])
            self.assertEqual(result["modules"]["conninfra"]["mismatched"], ["module_layout"])


    def test_manifest_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base/"kernel").mkdir()
            files = ["boot.img", "rootfs.tar.gz", "build-info.json", "boot-info.json", "initramfs.cpio.gz",
                     "kernel/Module.symvers"]
            for name in files:
                (base/name).write_bytes(b"{}")
            for spaces in ("  ", " "):
                text = "".join(boot.sha(b"{}")+spaces+f+"\n" for f in files)
                (base/"SHA256SUMS").write_text(text)
                self.assertEqual(preflight.check_files(base), {})
            (base/"boot.img").write_bytes(b"broken")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                preflight.check_files(base)
