#!/usr/bin/env python3
"""Repack an AOSP Boot Header v2 boot.img from a reference dump and new kernel."""

import argparse
import gzip
import hashlib
import os
import struct

TARGET_FSTABS = {
    "first_stage_ramdisk/fstab.mt6768",
    "system/etc/recovery.fstab",
}
EROFS_PARTITIONS = (
    "system /system ext4 ",
    "system_ext /system_ext ext4 ",
    "vendor /vendor ext4 ",
    "product /product ext4 ",
)


def align_up(size: int, page_size: int) -> int:
    return ((size + page_size - 1) // page_size) * page_size


def pad_to_page(blob: bytes, page_size: int) -> bytes:
    rem = len(blob) % page_size
    if rem == 0:
        return blob
    return blob + (b"\x00" * (page_size - rem))


def add_erofs_to_fstab(content: bytes) -> bytes:
    lines = content.decode("utf-8").splitlines()
    existing = set(lines)
    out_lines = []
    for line in lines:
        out_lines.append(line)
        if any(line.startswith(prefix) for prefix in EROFS_PARTITIONS):
            erofs_line = line.replace(" ext4 ", " erofs ", 1)
            if erofs_line not in existing:
                out_lines.append(erofs_line)
                existing.add(erofs_line)
    return ("\n".join(out_lines) + "\n").encode("utf-8")


def patch_ramdisk_fstab_erofs(ramdisk_gz: bytes) -> bytes:
    raw = gzip.decompress(ramdisk_gz)
    out = bytearray()
    patched = set()
    pos = 0
    saw_trailer = False

    while pos + 110 <= len(raw):
        hdr = raw[pos : pos + 110]
        if hdr[:6] != b"070701":
            raise ValueError(f"Unsupported CPIO magic at offset {pos}: {hdr[:6]!r}")

        filesize = int(hdr[54:62], 16)
        namesize = int(hdr[94:102], 16)
        name_start = pos + 110
        name = raw[name_start : name_start + namesize - 1].decode("utf-8", "ignore")
        data_start = (name_start + namesize + 3) & ~3
        data_end = data_start + filesize
        next_pos = (data_end + 3) & ~3

        if name == "TRAILER!!!":
            out.extend(raw[pos:data_end])
            rem = len(out) % 512
            if rem:
                out.extend(b"\x00" * (512 - rem))
            saw_trailer = True
            break

        if name in TARGET_FSTABS:
            new_data = add_erofs_to_fstab(raw[data_start:data_end])
            new_hdr = bytearray(hdr)
            new_hdr[54:62] = f"{len(new_data):08X}".encode("ascii")
            out.extend(new_hdr)
            out.extend(raw[name_start:data_start])
            out.extend(new_data)
            pad4 = (-len(new_data)) & 3
            if pad4:
                out.extend(b"\x00" * pad4)
            patched.add(name)
        else:
            out.extend(raw[pos:next_pos])

        pos = next_pos

    if not saw_trailer:
        raise RuntimeError("CPIO TRAILER!!! not found while patching ramdisk")
    missing = TARGET_FSTABS - patched
    if missing:
        raise RuntimeError(f"Missing fstab entries in ramdisk: {sorted(missing)}")

    return gzip.compress(bytes(out), compresslevel=9, mtime=0)


def compute_v2_id(kernel: bytes, ramdisk: bytes, second: bytes, recovery_dtbo: bytes, dtb: bytes) -> bytes:
    h = hashlib.sha1()
    for part in (kernel, ramdisk, second, recovery_dtbo, dtb):
        h.update(part)
        h.update(struct.pack("<I", len(part)))
    return h.digest() + (b"\x00" * 12)


def repack_boot(
    ref_dir: str,
    kernel_path: str,
    output_path: str,
    max_size: int,
    patch_fstab_erofs: bool = False,
) -> None:
    hdr = bytearray(open(os.path.join(ref_dir, "header.bin"), "rb").read())
    ramdisk = open(os.path.join(ref_dir, "ramdisk.gz"), "rb").read()
    dtb = open(os.path.join(ref_dir, "dtb.img"), "rb").read()
    kernel = open(kernel_path, "rb").read()

    if len(hdr) < 1660 or hdr[:8] != b"ANDROID!":
        raise ValueError("Invalid reference header.bin (missing ANDROID! magic)")

    _, _, _, _, s_sz, _, _, pg_sz, h_ver, _ = struct.unpack("<10I", hdr[8:48])
    if h_ver != 2:
        raise ValueError(f"Unsupported boot header version: {h_ver} (expected 2)")
    if pg_sz != 2048:
        raise ValueError(f"Unsupported page size: {pg_sz} (expected 2048)")
    if s_sz != 0:
        raise ValueError(f"Unexpected second stage size: {s_sz}")
    if len(kernel) == 0:
        raise ValueError("Kernel image is empty (0 bytes)")

    if patch_fstab_erofs:
        ramdisk = patch_ramdisk_fstab_erofs(ramdisk)

    hdr[8:12] = struct.pack("<I", len(kernel))
    hdr[16:20] = struct.pack("<I", len(ramdisk))
    hdr[1648:1652] = struct.pack("<I", len(dtb))
    hdr[576:608] = compute_v2_id(kernel, ramdisk, b"", b"", dtb)

    image = (
        bytes(hdr[:pg_sz])
        + pad_to_page(kernel, pg_sz)
        + pad_to_page(ramdisk, pg_sz)
        + pad_to_page(dtb, pg_sz)
    )

    if len(image) > max_size:
        raise ValueError(
            f"Repacked boot image ({len(image)} bytes) exceeds max partition size ({max_size} bytes)"
        )

    out_dir = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(out_dir, exist_ok=True)
    with open(output_path, "wb") as f:
        f.write(image)

    remaining = max_size - len(image)
    print(f"Repacked: {output_path}")
    print(f"  kernel : {len(kernel):,} bytes")
    print(f"  ramdisk: {len(ramdisk):,} bytes")
    print(f"  dtb    : {len(dtb):,} bytes")
    print(f"  total  : {len(image):,} bytes ({remaining:,} bytes free in {max_size // (1024 * 1024)} MB partition)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Repack Moto G31 boot.img (header v2)")
    parser.add_argument("--ref-dir", required=True, help="Directory with header.bin, ramdisk.gz, dtb.img")
    parser.add_argument("--kernel", required=True, help="Path to Image.gz kernel binary")
    parser.add_argument("--output", required=True, help="Output boot.img path")
    parser.add_argument("--max-size", type=int, default=33554432, help="Max partition size in bytes (default 32 MiB)")
    parser.add_argument(
        "--patch-fstab-erofs",
        action="store_true",
        help="Add dual erofs mount entries to first_stage_ramdisk/fstab.mt6768 and system/etc/recovery.fstab",
    )
    args = parser.parse_args()
    repack_boot(args.ref_dir, args.kernel, args.output, args.max_size, args.patch_fstab_erofs)


if __name__ == "__main__":
    main()
