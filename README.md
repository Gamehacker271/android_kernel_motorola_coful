# Custom Kernel for Motorola Moto G31 (`coful` / `cofud`)

Custom Linux `4.19.191` kernel built with **AOSP Clang r383902 / LLD** for the Motorola Moto G31 (MediaTek Helio G85 / `MT6768`).

## Device & Kernel Specs
- **Devices:** Motorola Moto G31 (`coful` / `cofud`)
- **SoC:** MediaTek Helio G85 (`MT6768` / `MT6769V/CZ`, 6× Cortex-A55 + 2× Cortex-A75)
- **Kernel release:** `4.19.191-g8d7f445cecef` (`LOCALVERSION="-g8d7f445cecef"`)
- **Toolchain:** AOSP Clang r383902 (`LLVM=1 LLVM_IAS=1 LD=ld.lld`)
- **Config fragments:** `k69v1_64_k419_defconfig` + `moto-k69v1_64.config` + `moto-mt6768.config` + `mt6768_defconfig.config` + `moto-k69v1_64-{coful,cofud}.config`

## Features (as of Build #19)
- **Filesystems:**
  - **EROFS** (`CONFIG_EROFS_FS=y`, LZ4 + SELinux xattrs) for read-only logical partitions (`system`, `system_ext`, `vendor`, `product`).
  - **F2FS** (`CONFIG_F2FS_FS=y`) with optional compression (`CONFIG_F2FS_FS_COMPRESSION=y`: `LZO` / `LZ4` / `ZSTD`).
  - **NTFS** read/write (`CONFIG_NTFS_FS=y`, `CONFIG_NTFS_RW=y`) for USB OTG drives.
- **Recovery / Boot:**
  - **LZMA Ramdisk** (`CONFIG_RD_LZMA=y`) to fit kernel + TWRP/recovery inside the 32 MiB `boot` partition.
- **Root:**
  - **BakaSU (`v1.0.0+` / `fb554f32`)** in Manual Hook mode (`CONFIG_KSU_MANUAL_HOOK=y`, multi-manager support).
- **Android 16 / 17 Compatibility:**
  - **`epoll_pwait2` syscall backport (`__NR_epoll_pwait2 = 441`, arm64 + compat 32-bit)** — eliminates the need to patch `BLASTBufferQueue.cpp` on Android 16 and Android 17 ROMs.
  - **`clone3` syscall backport (`__NR_clone3 = 435`, arm64 + compat 32-bit, `CLONE_CLEAR_SIGHAND`, `HAVE_COPY_THREAD_TLS`)** — required by Android 17 QPR2's native `zygote_next` / Google Chrome sandbox.
  - **Linux 5.8/5.9 capabilities backport (`CAP_PERFMON = 38`, `CAP_BPF = 39`, `CAP_CHECKPOINT_RESTORE = 40`, `CAP_LAST_CAP = 40` + SELinux `COMMON_CAP2_PERMS`)** — prevents `zygote-child` `SIGABRT` (`PR_CAPBSET_READ(38)` → `-EINVAL`) on Android 17 QPR2.
  - Per-file `genfscon` SELinux labeling support for `bpffs`.
  - `CONFIG_SECURITY_SELINUX_DEVELOP=y` for Android 13 `SetupSelinux()`.
- **Networking:**
  - **TCP BBR** (`CONFIG_TCP_CONG_BBR=y`, default `"bbr"`) + **Fair Queue (`fq`)** pacing qdisc (`CONFIG_NET_SCH_FQ=y`).
  - **WireGuard `1.0.0`** built in-kernel (`CONFIG_WIREGUARD=y`).
  - **IPv4 TTL & IPv6 HL targets** (`CONFIG_IP_NF_TARGET_TTL=y`, `CONFIG_IP6_NF_TARGET_HL=y`).
- **Memory:**
  - **ZRAM** with `lzo`, `[lz4]` (default), and `zstd` (`CONFIG_CRYPTO_ZSTD=y`).
  - **ZRAM Writeback** (`CONFIG_ZRAM_WRITEBACK=y`).
- **USB & Charging:**
  - **USB Fast Charge (900 mA on PC USB ports)** enabled by default and toggleable via `/sys/kernel/fast_charge/force_fast_charge` (`1` = 900 mA, `0` = stock 500 mA).
  - **USB HID** (`CONFIG_USB_CONFIGFS_F_HID=y`).
  - **DriveDroid / CD-ROM mass storage** (`CONFIG_USB_CONFIGFS_MASS_STORAGE=y` + `cdrom`).

## Vendor Module ABI Safety Notes
`coful` loads **22 prebuilt stock vendor kernel modules** (`.ko`: Wi-Fi, Bluetooth, GPS, FM Radio, Touch, Fingerprint, Audio, Charger, FPSGO, etc.) with exact `vermagic`:

```text
4.19.191-g8d7f445cecef SMP preempt mod_unload modversions aarch64
```

To keep **100% `CONFIG_MODVERSIONS=y` and `PREL32` ksymtab compatibility**, do **not**:
- Enable `CONFIG_LTO_CLANG` (on Linux 4.19 arm64 it unsets `HAVE_ARCH_PREL32_RELOCATIONS`, changing `struct kernel_symbol` from 8 B to 16 B and causing an immediate kernel panic in `load_module`).
- Change `LOCALVERSION="-g8d7f445cecef"` or `CONFIG_HZ=300`.
- Apply `SUSFS` patches that alter `struct inode` / `struct task_struct`.
- Disable `CONFIG_DEBUG_LIST`, `CONFIG_SCHED_DEBUG`, `CONFIG_SCHEDSTATS`, or `CONFIG_ARM64_SVE`.

## Building & Flashing

### Automated Builds (GitHub Actions)
Pushes to `main` (excluding `README.md` and `Documentation/**`) or manual `workflow_dispatch` runs (`coful` / `cofud`) automatically build and publish a GitHub Release containing:
- `AnyKernel3-moto-g31-<variant>-build-<N>.zip` — flash via TWRP or `adb sideload` (kernel-only swap, preserves existing ramdisk).
- `boot-<variant>.img` — flash via `fastboot flash boot boot-<variant>.img`.
- `Image.gz` — raw compressed kernel image for DeviceTree prebuilt updates.
- `kernel.config` — full resolved `.config` used for the build.

### Flashing Examples
```bash
# Via AOSP/LineageOS recovery or TWRP sideload
adb sideload AnyKernel3-moto-g31-coful-build-19.zip

# Or via fastboot (boot image)
fastboot flash boot boot-coful.img
```

### Toggling USB Fast Charge
```bash
# Disable (revert to stock 500 mA USB current limit)
echo 0 > /sys/kernel/fast_charge/force_fast_charge

# Enable (900 mA PC USB current limit, default)
echo 1 > /sys/kernel/fast_charge/force_fast_charge
```
