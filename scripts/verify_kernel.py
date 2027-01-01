"""Check resolved Kconfig, raw Image, release and the ABI exports we can check offline."""
from pathlib import Path
import os
import sys


def check(folder, profile, docker):
    config = (folder / "kernel.config").read_text().splitlines()
    files = ["common", profile] + (["docker"] if docker else [])
    wanted = {s for name in files for s in Path("config", name).read_text().split()}
    missing = sorted(s for s in wanted if f"CONFIG_{s}=y" not in config)
    if missing:
        raise ValueError(f"missing built-ins: {missing}")
    if ("CONFIG_CHOPIN_HEADLESS=y" in config) != (profile == "headless"):
        raise ValueError("headless policy mismatch")
    if "CONFIG_INITRAMFS_FORCE=y" in config or "CONFIG_CMDLINE_FORCE=y" in config:
        raise ValueError("forced built-in initramfs or command line")
    sha = (folder / "kernel.commit").read_text().strip()
    release = (folder / "kernel.release").read_text().strip()
    if release != "4.14.186-g" + sha[:9]:
        raise ValueError("wrong kernel release")
    image = (folder / "Image").read_bytes()
    if image[56:60] != b"ARM\x64" or b"Linux version " + release.encode() + b" " not in image:
        raise ValueError("bad ARM64 kernel image or version")
    exports = {line.split()[1] for line in (folder / "Module.symvers").read_text().splitlines() if line}
    absent = {"trace_idx", "trace_array", "module_layout"} - exports
    if absent:
        raise ValueError(f"missing vendor ABI symbols: {absent}")
    print(f"{release}: {len(wanted)} built-ins and {len(exports)} exports. Vendor binary ABI still unverified.")


if __name__ == "__main__":
    check(Path(sys.argv[1]), os.environ["CHOPIN_PROFILE"], os.environ["DOCKER"] == "true")
