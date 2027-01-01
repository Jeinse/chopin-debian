"""Run only after all stage log streams have closed."""
from pathlib import Path
import os
import hashlib
import json
import subprocess
from abi import assess

out = Path("dist")
info = {
    "status": "Experimental",
    "hardware_verified": False,
    "installation_approved": False,
    "signed": False,
    "wifi_abi": assess(out),
    "model": "chopin",
    "debian": "12/bookworm arm64",
    "project": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
    "actions_run": os.getenv("GITHUB_RUN_ID"),
    "attempt": os.getenv("GITHUB_RUN_ATTEMPT"),
    "profile": os.environ["CHOPIN_PROFILE"],
    "docker": os.environ["DOCKER"] == "true",
    "kernel_run": os.getenv("KERNEL_RUN") or os.getenv("GITHUB_RUN_ID"),
    "kernel_commit": (out/"kernel/kernel.commit").read_text().strip(),
    "release": (out/"kernel/kernel.release").read_text().strip(),
    "firmware": json.loads((out/"firmware.json").read_text()) if (out/"firmware.json").exists() else None,
    "boot_image": (out/"boot.img").exists(),
    "inputs": dict(row.split("=", 1) for row in (out/"lock.env").read_text().splitlines() if "=" in row),
}
(out/"build-info.json").write_text(json.dumps(info, indent=2)+"\n")
with (out/"SHA256SUMS").open("w") as manifest:
    for path in sorted(out.rglob("*")):
        if path.is_symlink():
            raise ValueError(path)
        if path.is_file() and path != out/"SHA256SUMS":
            with path.open("rb") as file:
                print(hashlib.file_digest(file, "sha256").hexdigest(), "  ", path.relative_to(out), sep="", file=manifest)
