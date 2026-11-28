#!/usr/bin/env bash
# Boot a built Yarch ISO in QEMU for manual testing, with a throwaway disk.
#
#   iso/test.sh [--bios] [--fresh] [--disk-only] [--res WxH] [--no-gl] [path/to/yarch-*.iso]
#
#   --bios       boot with legacy BIOS (SeaBIOS) instead of UEFI
#   --fresh      recreate the test disk (iso/out/test-disk.qcow2) before booting
#   --disk-only  boot the test disk without the ISO, i.e. the installed system
#   --res WxH    preferred guest resolution (default 1920x1080)
#   --no-gl      no 3D acceleration (virgl); use it if the window stays black
#
# The keyboard is grabbed while the pointer is over the window, so SUPER+Return and the
# other binds reach the guest; Ctrl+Alt+G releases it. Guest port 22 is forwarded to
# localhost:2222 (ssh -p 2222 user@localhost), the way to paste text into the VM.
# Default ISO: the newest iso/out/yarch-*.iso. Use the same firmware mode for the
# install and for --disk-only. Inside the VM the disk is /dev/vda (virtio).
# Nothing outside iso/out/ is created or changed.
set -euo pipefail

ISO_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
OUT_DIR=$ISO_DIR/out
DISK=$OUT_DIR/test-disk.qcow2
VARS=$OUT_DIR/test-ovmf-vars.fd
DISK_SIZE=40G
FIRMWARE=uefi
FRESH=0
DISK_ONLY=0
RES=1920x1080
GL=1
ISO=""

die() { printf 'test.sh: %s\n' "$*" >&2; exit 1; }

while (($#)); do
    case "$1" in
        --bios) FIRMWARE=bios; shift ;;
        --fresh) FRESH=1; shift ;;
        --disk-only) DISK_ONLY=1; shift ;;
        --res) [[ $# -ge 2 && $2 =~ ^[0-9]+x[0-9]+$ ]] || die "--res needs WxH, e.g. 1920x1080"; RES=$2; shift 2 ;;
        --no-gl) GL=0; shift ;;
        -h | --help) sed -n '2,17p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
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
if ((FRESH)); then rm -f "$DISK" "$VARS"; fi
[[ -f "$DISK" ]] || qemu-img create -f qcow2 "$DISK" "$DISK_SIZE" >/dev/null

ARGS=(
    -name yarch-test
    -m 4G -smp 2
    -drive "file=$DISK,if=virtio,format=qcow2"
    -nic user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:2222-:22
    # Absolute pointer: the mouse moves in and out of the window without being captured.
    -device qemu-xhci -device usb-tablet
    -vga none
)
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
