"""Compare stock module metadata with this build, without loading or distributing modules."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

REQUIRED = ("conninfra", "connfem", "wmt_chrdev_wifi", "wlan_drv_gen4m")
OPTIONAL = ("bt_drv_6893", "bt_drv")


def scan(directory):
    modules = {}
    for name in REQUIRED + OPTIONAL:
        module = directory/(name+".ko")
        if not module.exists():
            continue
        vermagic = subprocess.check_output(["modinfo", "-F", "vermagic", module], text=True).strip()
        versions = subprocess.check_output(["modprobe", "--show-modversions", module], text=True)
        modules[name] = {"vermagic": vermagic, "sha256": hashlib.sha256(module.read_bytes()).hexdigest(),
                         "versions": {line.split()[1]: line.split()[0] for line in versions.splitlines()}}
    return modules


def check(symvers, modules):
    kernel = {line.split()[1]: line.split()[0] for line in symvers.read_text().splitlines()}
    missing = sorted(set(REQUIRED)-set(modules))
    blocked = bool(missing)
    result = {}
    for name, meta in modules.items():
        versions = meta["versions"]
        common = versions.keys() & kernel.keys()
        different = sorted(k for k in common if kernel[k] != versions[k])
        # Dependencies may come from other modules. Do not count those as CRC failures.
        result[name] = {"sha256": meta["sha256"], "vermagic": meta["vermagic"],
                        "module_layout": versions.get("module_layout"), "compared": len(common),
                        "mismatch_count": len(different), "mismatched": different,
                        "outside_symvers": sorted(versions.keys() - common)}
        if name in REQUIRED and (different or "module_layout" not in common):
            blocked = True
    return {"status": "blocked" if blocked else "unverified", "missing_required": missing,
            "kernel_module_layout": kernel.get("module_layout"), "modules": result}


def assess(folder):
    source = folder/"firmware.json"
    version = json.loads(source.read_text())["version"] if source.exists() else ""
    profile = Path("config/abi")/(version+".json")
    result = {"status": "unverified", "reason": "no matching reference modules"}
    if profile.is_file():
        reference = json.loads(profile.read_text())
        # Bind an ABI reference to the exact official ROM, not just a filename.
        fw = json.loads(source.read_text())
        if (fw.get("sha256") == reference["archive_sha256"] or
                (fw.get("boot_sha256") == reference["boot_sha256"] and
                 fw.get("dtbo_sha256") == reference["dtbo_sha256"])):
            result = check(folder/"kernel/Module.symvers", reference["modules"])
            result["reference_archive_sha256"] = reference["archive_sha256"]
    if result["status"] == "blocked":
        print("::warning::Stock Wi-Fi ABI mismatch. Use USB networking. Do not force-load modules.")
    (folder/"wifi-abi.json").write_text(json.dumps(result, indent=2)+"\n")
    return result["status"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("modules", type=Path)
    ap.add_argument("symvers", type=Path)
    args = ap.parse_args()
    print(json.dumps(check(args.symvers, scan(args.modules)), indent=2))
