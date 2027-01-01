"""Narrow, unsigned Android boot v2 builder. No signing or device operations."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import zlib

HEADER = 1660
MAGIC = b"ANDROID!"
ARM = b"ARM\x64"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def align(n, page):
    return (n + page - 1) // page * page


def single_fdt(blob, external=False):
    """Accept a direct FDT or Xiaomi's single uncompressed Android DT table v0."""
    if blob[:4] == b"\xd7\xb7\xab\x1e":
        _, total, hdr, entry, count, entries, page, version = struct.unpack_from(">8I", blob)
        need((hdr, entry, count, entries, version) == (32, 32, 1, 32, 0)
             and page in (2048, 4096) and total <= len(blob), "invalid Android DT table")
        length, pos = struct.unpack_from(">II", blob, entries)
        need(pos == 64 and pos+length == total, "invalid Android DT extent")
        # External DTBO may have a vendor certificate. It is never repacked.
        need(external or total == len(blob), "unexpected boot DT suffix")
        return blob[pos:total]
    return blob


def device_tree(blob, dtbo=None):
    """Apply the separate SKU overlay only to a disposable validation copy."""
    fdt = single_fdt(blob)
    magic, n, _, _, _, version = struct.unpack_from(">6I", fdt)
    need(magic == 0xd00dfeed and version == 17 and 40 <= n <= len(fdt) and
         not any(fdt[n:]), "unsupported DTB bundle, padding or header")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"tree.dtb"
        path.write_bytes(fdt)
        subprocess.run(["dtc", "-q", "-q", "-I", "dtb", "-O", "dts", "-o", "/dev/null", path], check=True)

        def prop(*args):
            r = subprocess.run(["fdtget", *args[:1], path, *args[1:]], capture_output=True, text=True)
            return r.stdout.strip() if not r.returncode else None

        nodes = set((prop("-l", "/") or "").splitlines())
        need({"cpus", "chosen", "pinctrl", "dsi@1400e000"} <= nodes and
             not any(x.startswith("fragment@") or x in {"__fixups__", "__local_fixups__"} for x in nodes),
             "incomplete DTB or overlay")
        soc = prop("-ts", "/", "compatible") or ""
        need(re.search("mt689[13]", soc, re.I), "not MT6891/3")
        if dtbo is not None:
            overlay = Path(tmp)/"panel.dtbo"
            overlay.write_bytes(single_fdt(dtbo, external=True))
            model = subprocess.check_output(["fdtget", "-ts", overlay, "/", "model"], text=True)
            need(model.strip().lower() == "chopin", "wrong external DTBO model")
            merged = Path(tmp)/"probe.dtb"
            subprocess.run(["fdtoverlay", "-i", path, "-o", merged, overlay], check=True)
            path = merged
        panels = [prop("-ts", "/dsi@1400e000/"+x, "compatible") or "" for x in ("panel1@0", "panel2@1")]
        need(any("k10a_" in s.lower() for s in panels), "no K10A panel")
        return {"sha256": sha(blob), "size": len(blob), "compatible": soc, "panels": panels,
                "android_dt_table": fdt != blob, "dtbo_sha256": sha(dtbo) if dtbo is not None else None,
                "bootargs": prop("-ts", "/chosen", "bootargs")}


def avb(data, end):
    if data[-64:-60] != b"AVBf":
        need(not any(data[end:]), "unrecognized tail or corrupt AVB footer")
        return None
    major, minor, original, offset, size = struct.unpack_from(">IIQQQ", data, len(data)-60)
    need(major == 1 and end <= original <= offset and offset+size <= len(data)-64 and size >= 256,
         "invalid AVB bounds")
    vb = data[offset:offset+size]
    need(vb[:4] == b"AVB0", "missing vbmeta")
    auth, aux, algo = struct.unpack_from(">QQI", vb, 12)
    need(256+auth+aux == size, "bad vbmeta size")
    desc, length = struct.unpack_from(">QQ", vb, 96)
    need(desc+length <= aux and not any(data[end:offset]), "opaque trailer or invalid descriptors")
    flags, = struct.unpack_from(">I", vb, 120)
    info = {"version": [major, minor], "original_image_size": original, "vbmeta_offset": offset,
            "vbmeta_size": size, "vbmeta_sha256": sha(vb), "algorithm": algo, "flags": flags,
            "signature_verified": False}
    descriptors = vb[256+auth+desc:256+auth+desc+length]
    while descriptors:
        tag, remaining = struct.unpack_from(">QQ", descriptors)
        need(16+remaining <= len(descriptors) and remaining % 8 == 0, "bad descriptor")
        item, descriptors = descriptors[:16+remaining], descriptors[16+remaining:]
        if tag == 2:  # AvbHashDescriptor
            image_size, alg, plen, slen, dlen = struct.unpack_from(">Q32sIII", item, 16)
            need(132+plen+slen+dlen <= len(item), "hash descriptor overflow")
            if item[132:132+plen] == b"boot":
                algo = alg.rstrip(b"\0").decode()
                need(algo in {"sha256", "sha512"} and image_size == original, "boot hash geometry")
                salt = item[132+plen:132+plen+slen]
                expected = item[132+plen+slen:132+plen+slen+dlen]
                need(hashlib.new(algo, salt+data[:image_size]).digest() == expected, "stock AVB digest")
                info["boot_digest_checked"] = algo
    return info


def parse(data, dtbo=None):
    need(len(data) >= HEADER and data[:8] == MAGIC, "not Android boot")
    ks, ka, rs, ra, ss, sa, tags, page, version, osver = struct.unpack_from("<10I", data, 8)
    recovery, roff, header, ds, da = struct.unpack_from("<IQIIQ", data, 1632)
    need(version == 2 and header == HEADER and page in (2048, 4096, 8192, 16384), "require boot header v2")
    need(ks and rs and ds and not ss and not recovery and not roff, "unsupported section layout")
    need(not any(data[HEADER:page]), "unrecognized header extension")
    cmd = (data[64:576]+data[608:1632]).rstrip(b"\0").decode("ascii")
    need(all(32 <= ord(c) < 127 for c in cmd), "malformed cmdline")
    pos, parts, offsets = page, {}, {}
    for name, size in (("kernel", ks), ("ramdisk", rs), ("dtb", ds)):
        finish = align(pos+size, page)
        need(finish <= len(data) and not any(data[pos+size:finish]), f"invalid {name} size or padding")
        offsets[name] = pos
        parts[name], pos = data[pos:pos+size], finish
    report = dict(version=version, page_size=page, header_size=header, os_version=osver,
                  name=data[48:64].rstrip(b"\0").decode("ascii"), cmdline=cmd, offsets=offsets,
                  kernel_addr=ka, ramdisk_addr=ra, second_addr=sa, tags_addr=tags, dtb_addr=da,
                  image_bytes=len(data), used_bytes=pos, avb=avb(data, pos),
                  dtb=device_tree(parts["dtb"], dtbo), id=data[576:608].hex())
    for name in ("kernel", "ramdisk"):
        raw = parts[name]
        fmt = ("gzip" if raw.startswith(b"\x1f\x8b") else "lz4-legacy" if raw.startswith(b"\x02\x21\x4c\x18")
               else "lz4" if raw.startswith(b"\x04\x22\x4d\x18") else "raw")
        report[name] = {"size": len(raw), "sha256": sha(raw), "format": fmt}
    return report, parts


def cmdline(stock, tty):
    # Never copy Android PID 1 or an instruction to discard the external initrd.
    need(not any(c in stock for c in ['"', "'", "\\"]) and "--" not in stock.split(),
         "ambiguous kernel arguments")
    remove = {"init", "rdinit", "skip_initramfs", "noinitrd", "net.ifnames", "systemd.unit",
              "systemd.unified_cgroup_hierarchy", "root", "rootfstype", "rootflags", "rootwait"}
    args = [arg for arg in stock.split() if arg.split("=")[0] not in remove]
    args.extend(["rdinit=/init", "net.ifnames=0"])
    if tty and not any(x.startswith("console=tty0") for x in args):
        args.append("console=tty0")
    new = " ".join(args).encode()
    need(len(new) < 1536, "command line too long")
    return new


def assemble(header, kernel, ramdisk, dtb, page, cmd):
    h = bytearray(header[:page])
    struct.pack_into("<I", h, 8, len(kernel))
    struct.pack_into("<I", h, 16, len(ramdisk))
    struct.pack_into("<I", h, 1648, len(dtb))
    h[64:576] = cmd[:512].ljust(512, b"\0")
    h[608:1632] = cmd[512:].ljust(1024, b"\0")
    # AOSP mkbootimg v2 ID includes zero lengths for second and recovery_dtbo.
    digest = hashlib.sha1(usedforsecurity=False)
    for payload in (kernel, ramdisk, b"", b"", dtb):
        digest.update(payload)
        digest.update(struct.pack("<I", len(payload)))
        h.extend(payload)
        h.extend(bytes(-len(h) % page))
    h[576:608] = digest.digest().ljust(32, b"\0")
    return bytes(h)


def independent(tool, image, dtb, expected=None):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        subprocess.run([tool.resolve(), "unpack", "-h", image.resolve()], cwd=root, check=True)
        need((root/"dtb").read_bytes() == dtb, "MagiskBoot DTB mismatch")
        need(not (root/"kernel_dtb").exists(), "appended DTB requires separate validation")
        kernel = (root/"kernel").read_bytes()
        cpio = (root/"ramdisk.cpio").read_bytes()
        need(kernel[56:60] == ARM and cpio.startswith(b"07070"), "unsupported kernel or CPIO")
        if expected is not None:
            need(expected == (kernel, cpio), "MagiskBoot payload mismatch")


def pack(stock, image, ramdisk, capacity, tool, tty=True, dtbo=None):
    raw = stock.read_bytes()
    need(0 < len(raw) <= capacity <= 256*1024**2, "invalid boot capacity")
    before, parts = parse(raw, dtbo)
    page = before["page_size"]
    need(capacity % page == 0, "unaligned partition")
    if before["avb"]:
        need(len(raw) == capacity, "footer ending differs from declared partition size")
    reference = assemble(raw, parts["kernel"], parts["ramdisk"], parts["dtb"],
                         page, before["cmdline"].encode())
    need(reference == raw[:len(reference)], "stock v2 ID or layout mismatch")
    independent(tool, stock, parts["dtb"])
    kernel = image.read_bytes()
    need(kernel[56:60] == ARM, "need raw ARM64 Image")
    mode = before["kernel"]["format"]
    if mode == "gzip":
        stream = zlib.decompressobj(31)
        stream.decompress(parts["kernel"])
        need(stream.eof and not any(stream.unused_data), "opaque kernel trailer")
        encoded = gzip.compress(kernel, compresslevel=9, mtime=0)
    elif mode == "raw":
        encoded = kernel
    else:
        raise ValueError("unsupported stock kernel compression")
    rd = ramdisk.read_bytes()
    want = gzip.decompress(rd)
    need(want.startswith(b"070701") and b"TRAILER!!!\0" in want, "invalid initramfs")
    boot = assemble(raw, encoded, rd, parts["dtb"], page, cmdline(before["cmdline"], tty))
    need(len(boot) <= capacity, "candidate exceeds boot partition")
    # Unsigned experimental intermediate. Never attach stale vbmeta or a stock footer.
    after, payload = parse(boot, dtbo)
    for field in ("version", "header_size", "page_size", "kernel_addr", "ramdisk_addr", "dtb_addr",
                  "tags_addr", "second_addr", "os_version", "name", "dtb"):
        need(before[field] == after[field], "changed " + field)
    need(not after["avb"] and payload == dict(kernel=encoded, ramdisk=rd, dtb=parts["dtb"]),
         "bad repack")
    with tempfile.TemporaryDirectory() as tmp:
        candidate = Path(tmp)/"boot.img"
        candidate.write_bytes(boot)
        independent(tool, candidate, parts["dtb"], (kernel, want))
    return boot, dict(status="Experimental", device_verified=False, signed=False, stock=before,
                      output=after, partition_bytes=capacity, stock_sha256=sha(raw), output_sha256=sha(boot))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    for arg in ("stock", "kernel", "ramdisk", "magiskboot", "output"):
        ap.add_argument(arg, type=Path)
    ap.add_argument("--capacity", type=lambda s: int(s, 0), required=True)
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--dtbo", type=Path)
    a = ap.parse_args()
    blob, report = pack(a.stock, a.kernel, a.ramdisk, a.capacity, a.magiskboot, not a.headless,
                        a.dtbo.read_bytes() if a.dtbo else None)
    a.output.mkdir(parents=True, exist_ok=True)
    (a.output/"boot-info.json").write_text(json.dumps(report, indent=2)+"\n")
    (a.output/"boot.img").write_bytes(blob)
