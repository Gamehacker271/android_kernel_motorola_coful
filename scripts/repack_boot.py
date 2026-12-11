#!/usr/bin/env python3
"""Repack an AOSP Boot Header v2 boot.img from a reference dump and new kernel."""

import argparse
import hashlib
import os
import struct


def align_up(size: int, page_size: int) -> int:
    return ((size + page_size - 1) // page_size) * page_size


def pad_to_page(blob: bytes, page_size: int) -> bytes:
    rem = len(blob) % page_size
    if rem == 0:
        return blob
    return blob + (b"\x00" * (page_size - rem))


def compute_v2_id(kernel: bytes, ramdisk: bytes, second: bytes, recovery_dtbo: bytes, dtb: bytes) -> bytes:
    h = hashlib.sha1()
    for part in (kernel, ramdisk, second, recovery_dtbo, dtb):
        h.update(part)
        h.update(struct.pack("<I", len(part)))
    return h.digest() + (b"\x00" * 12)


def repack_boot(ref_dir: str, kernel_path: str, output_path: str, max_size: int) -> None:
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
    args = parser.parse_args()
    repack_boot(args.ref_dir, args.kernel, args.output, args.max_size)


if __name__ == "__main__":
    main()
