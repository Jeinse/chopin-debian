"""Fetch only named Xiaomi Fastboot archives. Never execute or extract paths from them."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile
from urllib.parse import urlsplit

LOCK = Path(__file__).resolve().parents[1]/"config/firmware.json"
HOSTS = {"cdnorg.d.miui.com", "bigota.d.miui.com", "hugeota.d.miui.com", "bn.d.miui.com"}
VERSION = r"V[0-9]+(?:\.[0-9]+){3}\.[RST]KP(?:CN|MI|ID|TR|TW)XM"
REGIONS = {"CN": "", "MI": "global_", "ID": "id_global_", "TR": "tr_global_", "TW": "tw_global_"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def resolve(value, digest):
    lock = json.loads(LOCK.read_text())
    record = {}
    if value in lock:
        record = lock[value]
        require(not digest or digest.lower() == record.get("sha256"), "firmware digest conflicts with lock")
        url, digest = record["url"], record.get("sha256", "")
    else:
        url = value
    u = urlsplit(url)
    require(u.scheme == "https" and u.netloc in HOSTS and not u.query and not u.fragment and
            url == "https://" + u.netloc + u.path, "provide an official HTTPS Fastboot URL or locked version")
    _, version, file = u.path.split("/")
    require(re.fullmatch(VERSION, version) and (value == url or version == value), "unsupported MIUI version")
    prefix = "chopin_" + REGIONS[version[-4:-2]] + "images_" + version + "_"
    require(file.startswith(prefix) and re.fullmatch(r"[A-Za-z0-9_.]+\.tgz", file) and ".." not in file,
            "device or region mismatch")
    if not record.get("prefix_bytes"):
        require(re.fullmatch(r"[a-fA-F0-9]{64}", digest), "SHA-256 required for URL")
    return {"url": url, "version": version, "region": version[-4:-2], "sha256": digest.lower(),
            "prefix": prefix, **record}


def extract(source, dest, record):
    partial = bool(record.get("prefix_bytes"))
    if not partial:
        with source.open("rb") as f:
            require(hashlib.file_digest(f, "sha256").hexdigest() == record["sha256"], "wrong stock SHA-256")
    found = {}
    with tarfile.open(source, "r|gz", bufsize=1024*1024) as tf:
        for item in tf:
            if not item.name.endswith(("/images/boot.img", "/images/dtbo.img")):
                continue
            parts = item.name.removeprefix("./").split("/")
            key = parts[-1].split(".")[0]
            require(len(parts) == 3 and parts[0].startswith(record["prefix"]) and
                    item.isfile() and 0 < item.size <= 256*1024**2 and key not in found, "ambiguous or wrong ROM")
            data = tf.extractfile(item).read()
            if partial:
                require(hashlib.sha256(data).hexdigest() == record[key+"_sha256"], "wrong "+key+" SHA-256")
            found[key] = data
            if partial and len(found) == 2:
                break
    require(found.get("boot", b"").startswith(b"ANDROID!"), "stock boot.img missing")
    if partial:
        require("dtbo" in found, "missing pinned DTBO")
    if "dtbo" in found:
        dest.with_name("dtbo.img").write_bytes(found["dtbo"])
    dest.write_bytes(found["boot"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--firmware", required=True)
    p.add_argument("--digest", default="")
    p.add_argument("--work", type=Path, required=True)
    args = p.parse_args()
    meta = resolve(args.firmware, args.digest)
    archive = args.work/"official.tgz"
    flags = []
    if meta.get("prefix_bytes"):
        flags = ["--range", "0-"+str(meta["prefix_bytes"]-1)]
        meta["verified_scope"] = "boot.img and dtbo.img individually, not entire archive"
    else:
        meta["verified_scope"] = "entire archive"
    subprocess.run(["curl", *flags, "--fail", "--silent", "--show-error", "--location", "--proto", "=https",
                    "--proto-redir", "=https", "--max-filesize", str(10*1024**3), "--retry", "4",
                    "-o", archive, meta["url"]], check=True)
    extract(archive, args.work/"stock.img", meta)
    (args.work/"firmware.json").write_text(json.dumps(meta, indent=2)+"\n")
