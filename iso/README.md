# Yarch ISO

An Arch Linux live ISO that boots straight into a text installer. The installer erases
one disk, installs a base Arch system, then runs Yarch's own installer
(`install/all.sh`) for the new user inside `arch-chroot`.

```
iso/
  build.sh                 builds iso/out/yarch-<date>-x86_64.iso (+ .sha256) in a container
  test.sh                  boots an ISO in QEMU with a throwaway disk
  profile/                 overlay on top of archiso's releng profile (never a full copy)
    packages.extra         packages added to releng's packages.x86_64
    airootfs/etc/systemd/system/getty@tty1.service.d/autologin.conf   root autologin on tty1
    airootfs/root/.automated_script.sh                                starts the installer on tty1
    airootfs/usr/local/bin/yarch-install                              the installer
```

**Online install only.** The ISO carries no package cache or offline mirror: every package
is downloaded from the Arch mirrors during the install. That keeps the ISO at roughly
releng's size and the pipeline small, and you always get current packages. It is a
deliberate choice, not a missing feature.

## Build

Needs `podman` or `docker`; nothing else on the host. The build runs `mkarchiso` in a
privileged Arch container (`--privileged` is required by mkarchiso).

```sh
iso/build.sh                                   # installer clones github.com/yay99857/yarch @ main
iso/build.sh --ref v0.1.0                      # bake another default ref
iso/build.sh --repo https://example.org/fork.git --ref my-branch
iso/build.sh --local                           # embed this working tree at /usr/share/yarch
iso/build.sh --config ~/my-yarch.conf          # embed preseeded answers at /yarch.conf
```

What it does inside the container: `pacman -Syu archiso`, copy
`/usr/share/archiso/configs/releng`, copy `profile/airootfs/` over it, append
`packages.extra` to `packages.x86_64`, patch `profiledef.sh` (`iso_name="yarch"`,
`iso_label="YARCH_<yyyymm>"`, publisher, application, `file_permissions` for our
executables), write `/etc/yarch-iso.conf` with the repo and ref, then
`mkarchiso -v -w /tmp/work -o /out` and a `sha256sum` file. Output lands in `iso/out/`.

`--local` embeds the tree (including `.git`, if present, so `yarch update` keeps working).
The installer then copies it instead of cloning; packages are still downloaded.

The container image is pinned in one variable at the top of `build.sh`
(`BUILD_IMAGE`). It is a tag by default; the comment above it shows how to turn it into
a digest pin.

## Test in a VM

```sh
iso/test.sh                  # UEFI (OVMF), newest ISO in iso/out/, disk iso/out/test-disk.qcow2
iso/test.sh --bios           # legacy BIOS
iso/test.sh --fresh          # start from an empty disk
iso/test.sh --disk-only      # boot the installed system (use the same firmware mode)
iso/test.sh --res 2560x1440  # preferred guest resolution (default 1920x1080)
iso/test.sh --no-gl          # without 3D acceleration, if the window stays black
```

It needs `qemu-desktop` and, for UEFI, `edk2-ovmf` (it tells you if they are missing).
The target disk in the VM is `/dev/vda`.

To exercise the installer logic without a VM, run it on any Linux machine as a normal
user; it only reads `lsblk` and prints the commands it would run:

```sh
YARCH_FIRMWARE=uefi iso/profile/airootfs/usr/local/bin/yarch-install --dry-run
YARCH_CONF=./my-yarch.conf YARCH_FIRMWARE=bios iso/profile/airootfs/usr/local/bin/yarch-install --dry-run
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
by hand any time).

1. Checks firmware (UEFI or BIOS) and the network. Ethernet usually just works; for
   Wi-Fi it shows the `iwctl` commands and lets you open a shell.
2. Asks: keyboard layout (`us`), timezone (`UTC`), hostname (`yarch`), username,
   password (twice, hidden), target disk (from `lsblk`), LUKS encryption (`no`; if yes, a
   passphrase, Enter = the user password), optional dotfiles git URL.
3. Shows a summary and asks you to type `ERASE`. Nothing is written before that.
4. Partitions with `sgdisk`:
   - UEFI: 1 GiB ESP mounted at `/boot` + root. Bootloader: systemd-boot.
   - BIOS: 1 MiB `bios_grub` + 1 GiB ext4 `/boot` + root. Bootloader: GRUB. `/boot` is a
     separate unencrypted partition so GRUB never has to unlock LUKS2.
   - Root is ext4, optionally inside LUKS2 (`/dev/mapper/root`). The initramfs uses the
     systemd hooks (`sd-vconsole`, `sd-encrypt`) and the kernel gets
     `rd.luks.name=<uuid>=root root=/dev/mapper/root`.
5. `pacstrap -K /mnt base linux linux-firmware networkmanager sudo git` + CPU microcode
   (+ `grub` on BIOS), `genfstab -U`.
6. In the chroot: timezone, `en_US.UTF-8` locale, keymap in `/etc/vconsole.conf`,
   hostname, the user in `wheel` with sudo, root locked, NetworkManager enabled,
   `mkinitcpio -P`, bootloader.
7. Clones Yarch (or copies `/usr/share/yarch`) to `~/.local/share/yarch` as the user and
   runs `install/all.sh` there with `YARCH_PATH`, `YARCH_DOTFILES` and `YARCH_IN_CHROOT=1`
   set. For this step only the user gets passwordless sudo through
   `/etc/sudoers.d/99-yarch-install-temporary`; it is removed afterwards and by an exit
   trap on failure. If this step fails, the base system is still usable and you can rerun
   `~/.local/share/yarch/install/all.sh` after reboot.
8. Unmounts and tells you to reboot. The log is copied to `/var/log/yarch-install.log`.

Note for install steps: they run in a chroot, with no running systemd, D-Bus or Wayland.
`systemctl enable` works there, `systemctl start`/`--now` does not. `YARCH_IN_CHROOT=1`
is set so a step can tell.

## Unattended install: `yarch.conf`

The installer reads the first of `$YARCH_CONF`, `/yarch.conf` (inside the live system,
put there by `build.sh --config`) and `/run/archiso/bootmnt/yarch.conf` (the root of the
ISO filesystem). Plain `KEY=value` lines, `#` comments; the file is parsed, never
sourced. Every key is optional: what is set is not asked, what is missing is asked.

```sh
DISK=/dev/nvme0n1
USERNAME=alice
PASSWORD_HASH='$6$...'           # openssl passwd -6 ; or PASSWORD=plain-text
HOSTNAME=devbox
TIMEZONE=Europe/Berlin
KEYMAP=de
ENCRYPT=yes
LUKS_PASSWORD=...                # needed for ENCRYPT=yes with PASSWORD_HASH, else asked
DOTFILES=https://github.com/alice/dotfiles.git
AUTO_ERASE=yes                   # skip the typed ERASE confirmation (only with DISK set)
# REPO=... REF=... SOURCE=git|local   override the defaults baked in by build.sh
```

Without `AUTO_ERASE=yes` the installer still stops and asks for `ERASE`, so a preseeded
stick booted on the wrong machine does not silently wipe it. The file may hold
passwords: `build.sh` installs it with mode 0600, but the ISO image itself is readable by
anyone who has it, so keep a personal ISO private, and prefer `PASSWORD_HASH`.

## Personal dotfiles

Yarch holds nobody's personal configuration (see `docs/ARCHITECTURE.md`). Answer the
installer's dotfiles question, or set `DOTFILES=` in `yarch.conf`, and the URL is passed
to Yarch's installer as `YARCH_DOTFILES`, which applies it with chezmoi and records it.
A personal ISO is therefore just: `iso/build.sh --config my-yarch.conf` with your
`DOTFILES`, `USERNAME`, `KEYMAP` and so on. A private repo over SSH needs keys that the
fresh system does not have yet; use an HTTPS URL (public, or with a token) for the
install, or run `yarch dotfiles <url>` later.

## Deliberately not supported

- Offline install (no embedded package mirror; see above).
- Dual boot, or installing next to another OS: the whole disk is erased.
- Manual partitioning, btrfs, subvolumes, snapshots, swap partitions. Root is ext4.
- aarch64 or any architecture other than x86_64; 32-bit UEFI.
- Secure Boot (disable it in the firmware setup).

## Release checklist

1. `iso/build.sh --ref <tag>` from a clean checkout of that tag.
2. Boot it with `iso/test.sh --fresh` (UEFI, with and without encryption) and
   `iso/test.sh --bios --fresh`; log in and check that the desktop starts.
3. `cd iso/out && sha256sum -c yarch-*.iso.sha256`
4. `gpg --detach-sign --armor yarch-<date>-x86_64.iso` (produces `.iso.asc`).
5. Upload the `.iso`, `.iso.sha256` and `.iso.asc` to the release; note the ref and the
   `BUILD_IMAGE` used in the release notes.
