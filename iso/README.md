# Yarch ISO

The Yarch install medium: it boots ("Yarch Installer" in the boot menu) straight into the
installer. The installer writes Yarch to a disk: btrfs with bootable snapshots, optional
encryption, the Yarch packages, drivers for the graphics card it finds, and the desktop
set up for the new user. A disk can be used three ways, asked first: **erase** it (the
default), install **alongside** the systems already on it (into free space), or choose
partitions by hand (**manual**). The installed system is "Yarch" in its boot menu,
`os-release` and login prompt.

```
iso/
  build.sh                 builds iso/out/yarch-<date>-x86_64.iso (+ .sha256) in a container
  test.sh                  boots an ISO in QEMU with a throwaway disk
  profile/                 overlay on top of archiso's releng profile (never a full copy)
    packages.extra         packages added to releng's packages.x86_64
    syslinux/splash.png    background of the BIOS boot menu
    airootfs/etc/hostname, motd                                       the live system's name and greeting
    airootfs/etc/systemd/system/getty@tty1.service.d/autologin.conf   root autologin on tty1
    airootfs/root/.automated_script.sh                                starts the installer on tty1
    airootfs/usr/local/bin/yarch-install                              the installer
```

The ISO carries the Yarch packages (built from the checkout it was built from, see
[pkg/README.md](../pkg/README.md)) as a pacman repository in `/opt/yarch-repo`. Arch
packages come from the mirrors during the install, so you always get current ones; build
with `--offline` to carry those too and install without a network.

## Build

Needs `podman` or `docker`; nothing else on the host. The build runs `mkarchiso` in a
privileged Arch container (`--privileged` is required by mkarchiso).

```sh
iso/build.sh                                   # the normal ISO
iso/build.sh --offline                         # carries every package: no network needed, much bigger
iso/build.sh --config ~/my-yarch.conf          # embed preseeded answers at /yarch.conf
iso/build.sh --repo-url https://example.org/yarch-repo   # where installed systems get Yarch updates
iso/build.sh --signed                          # that repository is signed (pkg/README.md, "Signing")
```

What it does inside the container: build the packages with `pkg/build.sh --native`, copy
`/usr/share/archiso/configs/releng`, copy `profile/airootfs/` over it, add the `[yarch]`
repository and `packages.extra` to the profile, copy the repository to `/opt/yarch-repo`
(with `--offline`: download every package `yarch-install --list-packages` names, with
dependencies, into it), write `/etc/yarch-iso.conf`, rebrand (`profiledef.sh`: name, label
`YARCH_<yyyymm>`, publisher, `install_dir`; every boot menu entry; the splash), then
`mkarchiso -v -w /tmp/work -o /out` and a `sha256sum` file. Output lands in `iso/out/`.
The build stops if a boot menu still says "Arch Linux", so a change in releng is noticed.

The container image is pinned in one variable at the top of `build.sh`
(`BUILD_IMAGE`). It is a tag by default; the comment above it shows how to turn it into
a digest pin.

## Test in a VM

```sh
iso/test.sh                  # UEFI (OVMF), newest ISO in iso/out/, disk iso/out/test-disk.qcow2
iso/test.sh --bios           # legacy BIOS
iso/test.sh --fresh          # start from an empty disk
iso/test.sh --dual           # add a fake Windows disk (see "Dual boot")
iso/test.sh --disk-only      # boot the installed system (use the same firmware mode)
iso/test.sh --res 2560x1440  # preferred guest resolution (default 1920x1080)
iso/test.sh --no-gl          # without 3D acceleration, if the window stays black
```

It needs `qemu-desktop` and, for UEFI, `edk2-ovmf` (it tells you if they are missing).
The target disk in the VM is `/dev/vda`; with `--dual` the fake Windows disk is `/dev/vdb`.

To exercise the installer logic without a VM, run it on any Linux machine as a normal
user; it only reads `lsblk` and `/sys` and prints the commands it would run:

```sh
iso/profile/airootfs/usr/local/bin/yarch-install --detect        # disks, systems, free space
YARCH_FIRMWARE=uefi iso/profile/airootfs/usr/local/bin/yarch-install --dry-run
YARCH_CONF=./my-yarch.conf YARCH_FIRMWARE=bios YARCH_GPU="intel nvidia" \
    iso/profile/airootfs/usr/local/bin/yarch-install --dry-run
test/installer-dry-run.sh        # every mode and boot loader against a fake machine, no disk
```

## Write to a USB stick

This overwrites the whole stick. Check the device name twice with `lsblk`; writing to
the wrong device destroys its data.

```sh
lsblk                                      # find the stick, e.g. /dev/sdX (not a partition)
sha256sum -c iso/out/yarch-*.iso.sha256
sudo dd if=iso/out/yarch-2026.11.28-x86_64.iso of=/dev/sdX bs=4M conv=fsync oflag=direct status=progress
# or: sudo cp iso/out/yarch-2026.11.28-x86_64.iso /dev/sdX && sync
```

## What the installer does

On tty1 root is logged in automatically and `yarch-install` starts (boot with
`yarch.noinstall` on the kernel command line for a plain live shell; run `yarch-install`
by hand any time). The questions are menus (gum): arrow keys, type to search in the long
lists. `yarch-install --plain` asks the same things as plain text.

1. Checks firmware (UEFI or BIOS), CPU and graphics cards, and reads the partitions of
   every disk, so it can say what is already installed on them.
2. Asks, in this order:
   - **Keyboard**: US by default. The common layouts come first in a searchable list
     that still holds every keymap. The desktop layout follows the console keymap
     (systemd's `kbd-model-map`: `br-abnt2` becomes layout `br` model `abnt2`,
     `us-acentos` becomes `us` variant `intl`). Change it later with
     `yarch keyboard menu`.
   - **Network**: ethernet just works. Without it there is a Wi-Fi menu: pick the network,
     type the passphrase. That network is saved for the installed system (also when the
     live system was joined from a shell), password included. A shell is one choice away
     for anything unusual (802.1X, WWAN).
   - **Disk use**: `erase`, `alongside` or `manual` (see "Dual boot" below).
   - **Disk**: from the list of whole disks, never the install medium itself. Each one
     shows what is already on it (`[Windows]`, `[Linux]`, `[removable]`), and a disk that
     holds another system is not preselected while another disk can be picked (when it is
     the only one, the typed confirmation is still its device name). In `alongside` the
     disk must have at least 22 GiB of free space (23 GiB if the installer also has to
     create the ESP); in `manual` the ESP, the root and the `/boot` are picked from the
     list of existing partitions.
   - **Boot loader**: systemd-boot (Yarch only) or GRUB (also starts the other systems),
     UEFI only. BIOS always uses GRUB, and `alongside` and `manual` always use GRUB.
   - **User**: name and password (twice, hidden).
   - **Encryption**: LUKS2, yes by default; the passphrase can be the user password.
   - **Hostname**, **timezone** (preselected from the network's public address), and
     **regional formats** (preselected from the timezone's country; the language stays
     English, only dates, numbers, currency, paper and units follow the choice).
   - Optional: a dotfiles git URL.
3. Shows a summary (what is erased, what is kept, what is formatted) and asks you to type
   `ERASE` (or the disk's device name when that disk holds another system, or `INSTALL`
   in the other modes). Nothing is written before that, and nothing is asked after it:
   from here on there is one progress line per stage, and the full output is in
   `/tmp/yarch-install.log`.
4. Partitions with `sgdisk` (never in `manual`, and in `alongside` only in the free space):
   - Erase + UEFI + systemd-boot: 2 GiB ESP mounted at `/boot` + root.
   - Erase + UEFI + GRUB: 2 GiB ESP at `/efi` + 2 GiB ext4 `/boot` + root.
   - Erase + BIOS: 1 MiB `bios_grub` + 2 GiB ext4 `/boot` + root.
   - `alongside`: the ESP that is already there (or a new 1 GiB one) + a new `/boot` +
     a new root, all inside the largest free region.
   - `manual`: the chosen ESP (kept), `/boot` (formatted ext4) and root (formatted btrfs),
     plus an existing `/home` if you asked to keep one.
   - `/boot` is a separate unencrypted partition whenever GRUB is used, so GRUB never has
     to unlock LUKS2. Root is btrfs (`noatime,compress=zstd`), optionally inside LUKS2,
     with subvolumes `@` (/), `@home`, `@log` (/var/log), `@pkg` (the pacman cache) and
     `@snapshots` (/.snapshots). `/boot` has room for the kernels of the snapshots.
5. `pacstrap`: `base linux linux-firmware btrfs-progs sudo networkmanager`, CPU microcode,
   `yarch yarch-desktop yarch-system yarch-dev`, `grub os-prober ntfs-3g efibootmgr` when
   GRUB is the boot loader, the SOF audio firmware on Intel HDA laptops, and the graphics
   drivers: Intel `vulkan-intel intel-media-driver libva-intel-driver`, AMD `vulkan-radeon
   libva-mesa-driver`, NVIDIA from the GTX 16 / RTX 20 series on `nvidia-open nvidia-utils
   libva-nvidia-driver` (with the modules in the initramfs), older NVIDIA `vulkan-nouveau
   libva-mesa-driver`. Nothing is compiled.
6. Configures: fstab, timezone, locales, `/etc/vconsole.conf` (console keymap and the
   `XKB*` keys the desktop reads), hostname, the `[yarch]` repository in
   `/etc/pacman.conf` (and its signing key, imported into the target keyring when the
   repository is signed), the Wi-Fi profile, the user (`wheel`, sudo, fish), root locked,
   greetd, NetworkManager, Bluetooth, time sync and `fstrim.timer` enabled, zram swap.
7. Initramfs with the systemd hooks (`sd-vconsole`, `sd-encrypt`), `/etc/kernel/cmdline`
   (`root=... rootflags=subvol=@ rw`, plus `rd.luks.name=<uuid>=root` when encrypted) and
   the boot loader: systemd-boot with one entry ("Yarch"), or GRUB with one "Yarch" entry
   per kernel (`GRUB_DISABLE_SUBMENU=y`, `GRUB_DISABLE_RECOVERY=true`,
   `GRUB_DISABLE_BOOTNEXT=true`), a menu timeout of
   5 s, "UEFI Firmware Settings", Windows from os-prober (plus a chainload entry on the ESP
   when os-prober cannot read a hibernated Windows) and the "Yarch snapshots" submenu.
8. Runs the per-user steps of `install/all.sh` as the new user (`YARCH_USER_ONLY=1`: seed
   `~/.config`, dotfiles, agent skills, `yarch apply`), with no sudo involved. If this
   fails the system still boots; rerun `bash /usr/share/yarch/install/all.sh` after reboot.
9. Takes the first snapshot ("fresh install"), unmounts and offers to reboot. The log is copied to `/var/log/yarch-install.log`.

The first login opens a short welcome sheet with the key binds (`yarch welcome`).

Note for install steps: they run in a chroot, with no running systemd, D-Bus or Wayland.
`YARCH_IN_CHROOT=1` is set so a step can tell.

## Snapshots and rollback

`yarch-system` installs a pacman hook that runs `yarch-snapshot create` before every
upgrade or removal. A snapshot is a btrfs snapshot of `@` plus a copy of the kernel and
initramfs of that moment in `/boot/yarch/`, plus a boot menu entry ("Yarch snapshot N"
in systemd-boot, a "Yarch snapshots" submenu in GRUB). The newest 5 are kept.

When an update breaks the system: reboot, pick the snapshot in the boot menu, check that
it is fine, then make it permanent:

```sh
sudo yarch-snapshot rollback      # the snapshot booted right now becomes the system
reboot
sudo yarch-snapshot clean         # delete the broken root that was kept aside
```

`yarch-snapshot list|create|delete|rollback <id>` work from the normal system too.
`/home`, logs and the package cache are separate subvolumes and are never rolled back.

## Dual boot and manual partitioning

Three ways to use a disk, asked before anything else. Only one of them destroys a system
that is already installed, and the installer tries hard to make that visible:

- **erase** (default): one whole disk is wiped and Yarch gets all of it. The disk picker
  shows what each disk holds (`[Windows]`, `[Linux]`, `[removable]`), a disk with another
  system on it is not preselected while there is another disk to pick, the summary lists
  what is about to be destroyed, and the typed confirmation becomes the disk's device name
  (`/dev/nvme0n1`) instead of `ERASE`. That is the one change of wording, and it is the one
  that stops a wrong Enter.
- **alongside**: the systems on the disk stay. Yarch goes into the largest free region:
  a new 2 GiB `/boot`, a new btrfs root, and the EFI system partition that is already
  there (never formatted), or a new 1 GiB one if the disk has none. The installer does not
  shrink partitions for you: make the room first (Windows: Disk Management, "Shrink
  Volume"; Linux: `resize2fs` then `parted`), then install. Fewer than 22 GiB of free
  space (23 GiB when the installer also has to create the ESP) and it stops and says so.
- **manual**: choose the ESP (kept as it is), the partition to format as `/boot`, the
  partition to format as the root, and optionally an existing `/home` to keep (never
  formatted). No partition table is touched. A partition that still holds a Windows
  filesystem is called out in the summary, and the confirmation word becomes that
  partition's device name.

Dual boot is GRUB's job: `alongside` and `manual` always use it, and UEFI `erase` offers
it (systemd-boot stays the default for a Yarch-only machine). GRUB gets `os-prober` and
`ntfs-3g` (os-prober needs it to read an NTFS Windows), so every other system on the
machine appears in its menu, and the ESP is shared, so Windows keeps booting from it.
Boot order is left to the firmware: the Yarch entry is added and,
on most machines, becomes the default; GRUB then starts Windows from its own menu. Two
Windows details matter:

- **Shut Windows down completely** before installing (not "restart", not hibernate).
  Windows' Fast Startup keeps its filesystem hibernated, and os-prober cannot read a
  hibernated Windows. The installer then adds a chainload entry for
  `\EFI\Microsoft\Boot\bootmgfw.efi` so the menu still works; if Windows is missing
  later, shut it down fully and run `sudo grub-mkconfig -o /boot/grub/grub.cfg`.
- **BitLocker**: if the Windows volume is encrypted, have the recovery key at hand. The
  installer only reads partition tables and mounts the ESP read-only, but a firmware
  change can make BitLocker ask for recovery on the next Windows boot.

The Yarch snapshots keep working in every mode: GRUB gets a "Yarch snapshots" submenu
from `/boot/grub/custom.cfg`, which `yarch-snapshot` rewrites, so the menu never has to be
regenerated after a kernel update.

`iso/test.sh --dual` builds a fake Windows disk (GPT, a FAT32 ESP with Windows' boot
loader, a 20 GiB NTFS-typed partition, ~39 GiB free) as `/dev/vdb`, so all of this can be
tried in the VM: the installer must show `[Windows]`, refuse a preselected OS disk, and
install alongside it; after the install, the GRUB menu must list Windows. `--dual` needs
`gptfdisk`, `dosfstools` and `mtools`.

## Unattended install: `yarch.conf`

The installer reads the first of `$YARCH_CONF`, `/yarch.conf` (inside the live system,
put there by `build.sh --config`) and `/run/archiso/bootmnt/yarch.conf` (the root of the
ISO filesystem). Plain `KEY=value` lines, `#` comments; the file is parsed, never
sourced. Every key is optional: what is set is not asked, what is missing is asked.

```sh
# Erase one disk (the default mode)
MODE=erase
DISK=/dev/nvme0n1
BOOTLOADER=grub                  # systemd-boot | grub (UEFI only; BIOS is always GRUB)

# Or install next to what is already there, into free space
# MODE=alongside
# DISK=/dev/nvme0n1
# ESP=/dev/nvme0n1p1             # an existing ESP to reuse; omit to create one

# Or choose the partitions yourself
# MODE=manual
# ESP=/dev/nvme0n1p1             # kept as it is
# ROOT_PART=/dev/nvme0n1p5       # formatted btrfs (20 GiB or more)
# BOOT_PART=/dev/nvme0n1p6       # formatted ext4 (1 GiB or more)
# HOME_PART=/dev/nvme0n1p7       # optional, kept as it is

USERNAME=alice
PASSWORD_HASH='$6$...'           # openssl passwd -6 ; or PASSWORD=plain-text
HOSTNAME=devbox
TIMEZONE=Europe/Berlin
LOCALE=de_DE.UTF-8               # regional formats; the language stays en_US
KEYMAP=de
ENCRYPT=yes
LUKS_PASSWORD=...                # needed for ENCRYPT=yes with PASSWORD_HASH, else asked
DOTFILES=https://github.com/alice/dotfiles.git
AUTO_ERASE=yes                   # skip the typed confirmation; see below

# Never asked; these only exist here:
# WIFI_SSID=... WIFI_PASSWORD=...          join this network when there is no ethernet
# XKB_LAYOUT=us XKB_VARIANT=intl XKB_MODEL=   desktop keyboard, instead of deriving it from KEYMAP
# GPU=auto|intel|amd|nvidia|nouveau|none   graphics drivers (auto: by the cards found)
# DEV=no                                   leave out yarch-dev (the developer toolkit)
# QT=yes                                   add yarch-qt (Qt theming, Dolphin); not on --offline ISOs
# REPO_URL=https://...                     where the installed system gets Yarch updates
```

Without `AUTO_ERASE=yes` the installer still stops and asks for `ERASE` (or the device
name, or `INSTALL`), so a preseeded stick booted on the wrong machine does not silently
wipe it. `AUTO_ERASE=yes` only takes effect when the file also pins everything the install
acts on: `DISK` in `erase` and `alongside`, and `ROOT_PART` + `BOOT_PART` (and `ESP` on
UEFI) in `manual`. The file may hold passwords: `build.sh` installs it with mode 0600,
but the ISO image itself is readable by anyone who has it, so keep a personal ISO private,
and prefer `PASSWORD_HASH`.

## Personal dotfiles

Yarch holds nobody's personal configuration (see `docs/ARCHITECTURE.md`). Answer the
installer's dotfiles question, or set `DOTFILES=` in `yarch.conf`, and the URL is passed
to Yarch's installer as `YARCH_DOTFILES`, which applies it with chezmoi and records it.
A personal ISO is therefore just: `iso/build.sh --config my-yarch.conf` with your
`DOTFILES`, `USERNAME`, `KEYMAP` and so on. A private repo over SSH needs keys that the
fresh system does not have yet; use an HTTPS URL (public, or with a token) for the
install, or run `yarch dotfiles <url>` later.

## Optional apps

The installer asks nothing about optional software. After the first login,
SUPER+ALT+Space opens the Yarch menu (`yarch menu`): themes, wallpapers, "Install apps"
and "Update". "Install apps" asks for a category first, then for the app: the ArtCraft
Launcher and Blender, OpenCode, Visual Studio Code and Antigravity, Discord, Spotify,
Brave, Docker (the catalogue is `install/apps.apps`). The individual ArtCraft apps are
installed by the launcher, or with `yarch artcraft add <app>`. The first login also opens
a welcome sheet that says so.

## Deliberately not supported

- Shrinking a partition to make room: `alongside` uses free space that is already there,
  and `manual` uses partitions that already exist.
- Other root filesystems (root is always btrfs), swap partitions (swap is zram), `/boot`
  inside LUKS2 (GRUB would have to unlock it).
- A graphical installer.
- aarch64 or any architecture other than x86_64; 32-bit UEFI.
- Secure Boot (disable it in the firmware setup). Doing it properly means unified kernel
  images signed with the machine's own keys, which does not fit the per-snapshot kernel
  copies yet.
- NVIDIA cards older than the GTX 16 series with the proprietary driver: they get nouveau.

## Release checklist

1. Tag the version; `iso/build.sh --signed` from a clean checkout of that tag. Actions is
   off while the account is locked for billing (`ci/README.md`); the `iso.yml` workflow
   kept there builds and attaches the ISO for `v*` tags once Actions runs again.
2. Boot it with `iso/test.sh --fresh` (UEFI, with and without encryption) and
   `iso/test.sh --bios --fresh`; log in, check that the desktop starts, that SUPER+E opens
   the file manager, and run `sudo yarch-snapshot create test`, reboot into that snapshot
   from the boot menu. Install once joined to Wi-Fi and check that the installed system
   reconnects on its own. In the GRUB menu, check that it lists one "Yarch" entry, Windows
   (when there is one), "UEFI Firmware Settings" and the "Yarch snapshots" submenu, not an
   "Advanced options" list. After first boot, `sudo pacman -Syu` must work (the [yarch]
   signing key is already in the keyring).
   Then `iso/test.sh --dual --fresh` (UEFI): install `alongside` next to the fake Windows
   disk with GRUB, reboot into the installed system (`--dual --disk-only`) and check that
   the menu lists Windows and the snapshots.
3. `cd iso/out && sha256sum -c yarch-*.iso.sha256`
4. `gpg --detach-sign --armor yarch-<date>-x86_64.iso` (produces `.iso.asc`).
5. Upload the `.iso`, `.iso.sha256` and `.iso.asc` to the release; note the tag and the
   `BUILD_IMAGE` used in the release notes.
