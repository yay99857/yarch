#!/usr/bin/env bash
# Boot a built Yarch ISO in QEMU for manual testing, with a throwaway disk.
#
#   iso/test.sh [--bios] [--fresh] [--disk-only] [--dual] [--res WxH] [--no-gl] [path/to/yarch-*.iso]
#
#   --bios       boot with legacy BIOS (SeaBIOS) instead of UEFI
#   --fresh      recreate the test disk (iso/out/test-disk.qcow2) before booting
#   --disk-only  boot the test disk without the ISO, i.e. the installed system
#   --dual       add a fake Windows disk (GPT: ESP with Windows' boot loader, 20 GiB NTFS,
#                free space), so the installer's dual boot paths can be tried: it must
#                warn about the disk, and "alongside" must install next to it
#   --res WxH    preferred guest resolution (default 1920x1080)
#   --no-gl      no 3D acceleration (virgl); use it if the window stays black
#
# The keyboard is grabbed while the pointer is over the window, so SUPER+Return and the
# other binds reach the guest; Ctrl+Alt+G releases it. Guest port 22 is forwarded to
# localhost:2222 (ssh -p 2222 user@localhost), the way to paste text into the VM.
# Default ISO: the newest iso/out/yarch-*.iso. Use the same firmware mode for the
# install and for --disk-only. Inside the VM the disks are /dev/vda (the install target)
# and, with --dual, /dev/vdb (the fake Windows disk). --dual needs sgdisk, mkfs.vfat and
# mtools (gptfdisk, dosfstools, mtools). Nothing outside iso/out/ is created or changed.
set -euo pipefail

ISO_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
OUT_DIR=$ISO_DIR/out
DISK=$OUT_DIR/test-disk.qcow2
WINDOWS_DISK=$OUT_DIR/test-windows.img
VARS=$OUT_DIR/test-ovmf-vars.fd
DISK_SIZE=40G
WINDOWS_DISK_SIZE=60G
FIRMWARE=uefi
FRESH=0
DISK_ONLY=0
DUAL=0
RES=1920x1080
GL=1
ISO=""

die() { printf 'test.sh: %s\n' "$*" >&2; exit 1; }

while (($#)); do
    case "$1" in
        --bios) FIRMWARE=bios; shift ;;
        --fresh) FRESH=1; shift ;;
        --disk-only) DISK_ONLY=1; shift ;;
        --dual) DUAL=1; shift ;;
        --res) [[ $# -ge 2 && $2 =~ ^[0-9]+x[0-9]+$ ]] || die "--res needs WxH, e.g. 1920x1080"; RES=$2; shift 2 ;;
        --no-gl) GL=0; shift ;;
        -h | --help) awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "${BASH_SOURCE[0]}"; exit 0 ;;
        -*) die "unknown option: $1" ;;
        *) ISO=$1; shift ;;
    esac
done

command -v qemu-system-x86_64 >/dev/null ||
    die "qemu-system-x86_64 not found. Arch: sudo pacman -S qemu-desktop edk2-ovmf (Debian/Ubuntu: qemu-system-x86 ovmf; Fedora: qemu-kvm edk2-ovmf)"
command -v qemu-img >/dev/null || die "qemu-img not found (Arch: qemu-img, part of qemu-desktop)"

if ((!DISK_ONLY)); then
    if [[ -z "$ISO" ]]; then
        ISO=$(ls -t "$OUT_DIR"/yarch-*.iso 2>/dev/null | head -n1 || true)
        [[ -n "$ISO" ]] || die "no ISO in $OUT_DIR; run iso/build.sh first or pass a path"
    fi
    [[ -f "$ISO" ]] || die "no such ISO: $ISO"
fi

mkdir -p "$OUT_DIR"
if ((FRESH)); then rm -f "$DISK" "$VARS" "$WINDOWS_DISK"; fi
[[ -f "$DISK" ]] || qemu-img create -f qcow2 "$DISK" "$DISK_SIZE" >/dev/null

# --dual: a bare Windows disk, so "alongside" and the Windows warnings can be tried. It is
# a plain GPT image with a FAT32 ESP holding Windows' boot loader, a 20 GiB NTFS-typed
# partition (never formatted: nothing reads it) and the rest free for Yarch.
if ((DUAL)) && ((!DISK_ONLY)) && { ((FRESH)) || [[ ! -f "$WINDOWS_DISK" ]]; }; then
    for tool in sgdisk mkfs.vfat mcopy mmd; do
        command -v "$tool" >/dev/null ||
            die "--dual needs $tool (Arch: sudo pacman -S gptfdisk dosfstools mtools)"
    done
    printf 'Creating the fake Windows disk %s\n' "$WINDOWS_DISK"
    esp=$OUT_DIR/test-windows-esp.img
    rm -f "$WINDOWS_DISK" "$esp"
    truncate -s "$WINDOWS_DISK_SIZE" "$WINDOWS_DISK" || die "could not create $WINDOWS_DISK"
    sgdisk -n 1:0:+512M -t 1:ef00 -c 1:ESP -n 2:0:+20G -t 2:0700 -c 2:Windows "$WINDOWS_DISK" >/dev/null ||
        die "sgdisk could not put a partition table on $WINDOWS_DISK"
    truncate -s 512M "$esp"
    mkfs.vfat -F 32 -n SYSTEM "$esp" >/dev/null
    printf 'a stand-in for bootmgfw.efi\n' > "$OUT_DIR/bootmgfw.efi"
    mmd -i "$esp" ::/EFI ::/EFI/Microsoft ::/EFI/Microsoft/Boot
    mcopy -i "$esp" "$OUT_DIR/bootmgfw.efi" ::/EFI/Microsoft/Boot/bootmgfw.efi
    # sgdisk lines the first partition up on 1 MiB; copy the ESP into it.
    dd if="$esp" of="$WINDOWS_DISK" bs=1M seek=1 conv=notrunc status=none
    rm -f "$esp" "$OUT_DIR/bootmgfw.efi"
elif ((DUAL)) && [[ ! -f "$WINDOWS_DISK" ]]; then
    die "--dual: no $WINDOWS_DISK yet; run once without --disk-only to create it"
fi

ARGS=(
    -name yarch-test
    -m 4G -smp 2
    -drive "file=$DISK,if=virtio,format=qcow2"
    -nic user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:2222-:22
    # Absolute pointer: the mouse moves in and out of the window without being captured.
    -device qemu-xhci -device usb-tablet
    -vga none
)
((DUAL)) && ARGS+=(-drive "file=$WINDOWS_DISK,if=virtio,format=raw")
if ((GL)); then
    ARGS+=(-device "virtio-vga-gl,xres=${RES%x*},yres=${RES#*x}" -display gtk,gl=on,show-cursor=on,grab-on-hover=on)
else
    ARGS+=(-device "virtio-vga,xres=${RES%x*},yres=${RES#*x}" -display gtk,show-cursor=on,grab-on-hover=on)
fi
if [[ -e /dev/kvm && -w /dev/kvm ]]; then
    ARGS+=(-enable-kvm -cpu host)
else
    echo "test.sh: /dev/kvm not usable, running without KVM (slow)" >&2
fi
if ((!DISK_ONLY)); then
    ARGS+=(-drive "file=$ISO,media=cdrom,readonly=on" -boot order=d,menu=on)
fi

if [[ "$FIRMWARE" == uefi ]]; then
    CODE="" TEMPLATE=""
    for pair in \
        /usr/share/edk2/x64/OVMF_CODE.4m.fd:/usr/share/edk2/x64/OVMF_VARS.4m.fd \
        /usr/share/edk2-ovmf/x64/OVMF_CODE.fd:/usr/share/edk2-ovmf/x64/OVMF_VARS.fd \
        /usr/share/OVMF/OVMF_CODE_4M.fd:/usr/share/OVMF/OVMF_VARS_4M.fd \
        /usr/share/OVMF/OVMF_CODE.fd:/usr/share/OVMF/OVMF_VARS.fd \
        /usr/share/edk2/ovmf/OVMF_CODE.fd:/usr/share/edk2/ovmf/OVMF_VARS.fd; do
        if [[ -f "${pair%%:*}" && -f "${pair#*:}" ]]; then
            CODE=${pair%%:*} TEMPLATE=${pair#*:}
            break
        fi
    done
    [[ -n "$CODE" ]] ||
        die "OVMF (UEFI firmware) not found. Arch: sudo pacman -S edk2-ovmf (Debian/Ubuntu: ovmf; Fedora: edk2-ovmf), or use --bios"
    # Writable copy of the UEFI variable store, so boot entries survive between runs.
    [[ -f "$VARS" ]] || cp "$TEMPLATE" "$VARS"
    ARGS+=(
        -drive "if=pflash,format=raw,readonly=on,file=$CODE"
        -drive "if=pflash,format=raw,file=$VARS"
    )
fi

printf 'Booting %s (%s), disk %s\n' "${ISO:-installed system}" "$FIRMWARE" "$DISK"
exec qemu-system-x86_64 "${ARGS[@]}"
