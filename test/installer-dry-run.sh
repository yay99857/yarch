#!/usr/bin/env bash
# Dry-run matrix for the ISO installer: every disk mode and boot loader, against a fake
# machine whose lsblk/parted describe one 500 GiB disk with an ESP, a Windows partition,
# a Linux one, a /boot and an old /home. Nothing real is read or written: only bash, the
# coreutils the installer already needs, and no root. Usage: test/installer-dry-run.sh
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
fail() { printf 'installer-dry-run: %s\n' "$*" >&2; exit 1; }

installer=$root/iso/profile/airootfs/usr/local/bin/yarch-install
[[ -f $installer ]] || fail "no installer at $installer"

# The installer validates the timezone and the locale against the system's own tables.
# Everything else about the fake machine comes from the commands below; on a machine
# without those tables (a minimal test container, git-bash on Windows) they are stubbed.
if [[ ! -f /usr/share/zoneinfo/UTC || ! -f /usr/share/i18n/SUPPORTED ]]; then
    sed -e "s|/usr/share/zoneinfo|$work/zoneinfo|g" \
        -e "s|/usr/share/i18n/SUPPORTED|$work/SUPPORTED|g" "$installer" > "$work/yarch-install"
    mkdir -p "$work/zoneinfo"
    : > "$work/zoneinfo/UTC"
    printf 'en_US.UTF-8 UTF-8\n' > "$work/SUPPORTED"
    installer=$work/yarch-install
fi

# ----------------------------------------------------------------------------- fake machine

mkdir -p "$work/bin"

cat > "$work/bin/lsblk" <<'FAKE'
#!/usr/bin/env bash
# /dev/sda: GPT, 500 GiB, sda1 ESP, sda2 Windows (ntfs), sda3 ext4, sda4 ext4 /boot,
# sda5 ext4 /home, ~195 GiB free. /dev/sdb: the live USB (excluded as the boot medium).
# FAKE_NO_ESP=1 drops the ESP and its partitions, for a disk that has none yet.
args="$*"
last="${!#}"
no_esp=${FAKE_NO_ESP:-0}
case "$args" in
    *"-dpbno NAME,TYPE,SIZE"*) printf '%s\n' "/dev/sda disk 536870912000" "/dev/sdb disk 16000000000" ;;
    *"-Pno NAME,TYPE,FSTYPE,LABEL,SIZE,PARTTYPE,PARTLABEL"*)
        case "$last" in
            /dev/sda)
                if ((no_esp)); then cat <<'EOF'
NAME="sda" TYPE="disk" FSTYPE="" LABEL="" SIZE="500G" PARTTYPE="" PARTLABEL=""
NAME="sda1" TYPE="part" FSTYPE="ntfs" LABEL="Windows" SIZE="200G" PARTTYPE="ebd0a0a2-b9e5-4433-87c0-68b6b72699c7" PARTLABEL="Basic data"
NAME="sda2" TYPE="part" FSTYPE="ext4" LABEL="Data" SIZE="100G" PARTTYPE="0fc63daf-8483-4772-8e79-3d69d8477de4" PARTLABEL="Data"
NAME="sda3" TYPE="part" FSTYPE="ext4" LABEL="boot" SIZE="2G" PARTTYPE="0fc63daf-8483-4772-8e79-3d69d8477de4" PARTLABEL="boot"
EOF
                else cat <<'EOF'
NAME="sda" TYPE="disk" FSTYPE="" LABEL="" SIZE="500G" PARTTYPE="" PARTLABEL=""
NAME="sda1" TYPE="part" FSTYPE="vfat" LABEL="SYSTEM" SIZE="512M" PARTTYPE="c12a7328-f81f-11d2-ba4b-00a0c93ec93b" PARTLABEL="EFI"
NAME="sda2" TYPE="part" FSTYPE="ntfs" LABEL="Windows" SIZE="200G" PARTTYPE="ebd0a0a2-b9e5-4433-87c0-68b6b72699c7" PARTLABEL="Basic data"
NAME="sda3" TYPE="part" FSTYPE="ext4" LABEL="Data" SIZE="100G" PARTTYPE="0fc63daf-8483-4772-8e79-3d69d8477de4" PARTLABEL="Data"
NAME="sda4" TYPE="part" FSTYPE="ext4" LABEL="boot" SIZE="2G" PARTTYPE="0fc63daf-8483-4772-8e79-3d69d8477de4" PARTLABEL="boot"
NAME="sda5" TYPE="part" FSTYPE="ext4" LABEL="home" SIZE="50G" PARTTYPE="0fc63daf-8483-4772-8e79-3d69d8477de4" PARTLABEL="home"
EOF
                fi
                ;;
            /dev/sdb) printf 'NAME="sdb1" TYPE="part" FSTYPE="iso9660" LABEL="YARCH" SIZE="15G" PARTTYPE="" PARTLABEL=""\n' ;;
        esac ;;
    *"-Pno NAME,UUID"*) printf 'NAME="sdb1" UUID="2026-11-28-00-00-00-00"\n' ;;
    *"-dpno SIZE,TRAN,MODEL"*)
        case "$last" in /dev/sda) printf '500G  sata  Fake SSD 500\n' ;; *) printf '15G  usb  Fake USB\n' ;; esac ;;
    *"-dno PTTYPE"*) printf 'gpt\n' ;;
    *"-dno LOG-SEC"*) printf '512\n' ;;
    *"-dno RM"*) case "$last" in /dev/sdb) printf '1\n' ;; *) printf '0\n' ;; esac ;;
    *"-dno SIZE"*) case "$last" in /dev/sda) printf '500G\n' ;; /dev/sdb) printf '15G\n' ;; *) printf '2G\n' ;; esac ;;
    *"-bno SIZE"*)
        case "$last" in
            /dev/sda) printf '536870912000\n' ;; /dev/sda1) printf '536870912\n' ;;
            /dev/sda2) printf '214748364800\n' ;; /dev/sda3) printf '107374182400\n' ;;
            /dev/sda4) printf '2147483648\n' ;; /dev/sda5) printf '53687091200\n' ;; *) printf '0\n' ;;
        esac ;;
    *"-no PKNAME"*) case "$last" in /dev/sdb1) printf 'sdb\n' ;; *) printf 'sda\n' ;; esac ;;
    *"-no FSTYPE"*)
        if ((no_esp)); then
            case "$last" in /dev/sda1) printf 'ntfs\n' ;; /dev/sda2|/dev/sda3) printf 'ext4\n' ;; esac
        else
            case "$last" in /dev/sda1) printf 'vfat\n' ;; /dev/sda2) printf 'ntfs\n' ;; /dev/sda3|/dev/sda4|/dev/sda5) printf 'ext4\n' ;; esac
        fi ;;
    *"-nro MOUNTPOINTS"*) exit 0 ;;
    *) printf 'lsblk: unhandled: %s\n' "$args" >&2; exit 1 ;;
esac
FAKE

cat > "$work/bin/parted" <<'FAKE'
#!/usr/bin/env bash
# The same disk as the fake lsblk, with the free region at the end (sectors).
[[ "$*" == *"print free"* ]] || exit 1
cat <<'EOF'
BYT;
/dev/sda:1048576000s:scsi:512:512:gpt:Fake SSD:;
1:2048s:1050623s:1048576s:fat32:SYSTEM:boot, esp;
2:1050624s:420480511s:419429888s:ntfs:Windows:msftdata;
3:420480512s:630282239s:209801728s:ext4:Data:;
4:630282240s:634476543s:4194304s:ext4:boot:;
5:634476544s:639421439s:104857600s:ext4:home:;
1:639421440s:1048573951s:409152512s:free;
EOF
FAKE

cat > "$work/bin/findmnt" <<'FAKE'
#!/usr/bin/env bash
# The live medium is the USB stick.
case "$*" in
    *"/run/archiso/bootmnt"*) printf '/dev/sdb1\n' ;;
    *) exit 1 ;;
esac
FAKE

# No network, no menus, no console keymaps: the installer asks nothing and stays offline.
for name in curl localectl timedatectl loadkeys; do
    printf '#!/usr/bin/env bash\nexit 1\n' > "$work/bin/$name"
done
chmod +x "$work/bin/"*

# ----------------------------------------------------------------------------- cases

common="KEYMAP=us
TIMEZONE=UTC
LOCALE=en_US.UTF-8
HOSTNAME=box
USERNAME=alice
PASSWORD=pw
ENCRYPT=no
DOTFILES=
GPU=auto
AUTO_ERASE=yes"

log=""
name=""

# answer NAME LINE: what to type when the installer asks something the file does not.
answer() { printf '%s\n' "$2" > "$work/answers-$1"; }

# start NAME FIRMWARE CONF [ENV=value...]: write the preseeded file and run the installer.
start() {
    name=$1
    local firmware=$2 conf=$3 input=/dev/null rc
    shift 3
    printf '%s\n' "$conf" > "$work/$name.conf"
    [[ -f $work/answers-$name ]] && input=$work/answers-$name
    printf '\n=== %s\n' "$name"
    env PATH="$work/bin:$PATH" YARCH_CONF="$work/$name.conf" YARCH_FIRMWARE="$firmware" \
        YARCH_GPU= "$@" bash "$installer" --dry-run > "$work/$name.log" 2>&1 < "$input"
    rc=$?
    log=$work/$name.log
    return $rc
}
run() {
    start "$@" || {
        tail -n 20 "$work/$name.log" >&2
        fail "$name: the installer exited non-zero (log: $work/$name.log)"
    }
}
run_fail() {
    if start "$@"; then fail "$name: the installer should have stopped"; fi
}
expect() { grep -q -- "$1" "$log" || fail "$name: expected in the output: $1"; }
reject() { if grep -q -- "$1" "$log"; then fail "$name: did not expect in the output: $1"; fi; }

# Erase, UEFI, systemd-boot (the default): one ESP at /boot, no GRUB anywhere.
run erase-sdboot uefi "$common
MODE=erase
DISK=/dev/sda
BOOTLOADER=systemd-boot"
expect 'bootctl install'
expect '/dev/sda1 2 GiB ESP (/boot)'
expect 'already holds: EFI Windows Linux'
expect 'not asking for /dev/sda'
reject 'grub-install'
reject 'efibootmgr'

# Erase, UEFI, no boot loader answer: the disk is wiped, so the machine is Yarch-only
# afterwards even though the disk holds Windows now; systemd-boot stays the default.
answer erase-default ""
run erase-default uefi "$common
MODE=erase
DISK=/dev/sda"
expect 'bootctl install'
expect '/dev/sda1 2 GiB ESP (/boot)'
reject 'grub-install'

# Erase, UEFI, GRUB: ESP at /efi, a separate /boot, os-prober and a menu.
run erase-grub uefi "$common
MODE=erase
DISK=/dev/sda
BOOTLOADER=grub"
expect 'grub-install --target=x86_64-efi --efi-directory=/efi --bootloader-id=YARCH'
expect '/dev/sda1 2 GiB ESP (/efi)'
expect 'fmask=0077'
expect '/dev/sda1 /mnt/efi'
expect 'mount --mkdir /dev/sda2 /mnt/boot'
expect 'efibootmgr'
expect 'os-prober'
expect 'GRUB_DISABLE_OS_PROBER=false'
expect 'GRUB_DISABLE_SUBMENU=y'
expect 'GRUB_DISABLE_RECOVERY=true'
expect '/usr/lib/yarch/grub-single-entry'
expect 'GRUB_CMDLINE_LINUX'
expect 'rootflags=subvol=@'
reject 'bootctl install'

# Erase, UEFI, GRUB with a preseeded Wi-Fi: the network is written for the installed
# system, so the first boot is online without asking for the passphrase again.
run erase-grub-wifi uefi "$common
MODE=erase
DISK=/dev/sda
BOOTLOADER=grub
WIFI_SSID=Yarch Test
WIFI_PASSWORD=s3cret+pass"
expect 'NetworkManager/system-connections/Yarch_Test.nmconnection'
expect 'ssid=Yarch Test'
expect 'key-mgmt=wpa-psk'
expect 'psk=s3cret+pass'

# Erase, BIOS: GRUB on i386-pc with a bios_grub partition and no ESP.
run erase-bios bios "$common
MODE=erase
DISK=/dev/sda
BOOTLOADER=grub"
expect '1 MiB bios_grub'
expect 'grub-install --target=i386-pc'
reject 'efibootmgr'
reject 'mkfs.fat'
reject 'bootctl install'

# Alongside: the existing partitions stay, only the free space is carved up.
run alongside uefi "$common
MODE=alongside
DISK=/dev/sda
ESP=/dev/sda1"
expect 'sgdisk -n 6:'
expect 'sgdisk -n 7:'
expect '/dev/sda1 ESP (/efi, kept)'
expect '/dev/sda1 /mnt/efi'
expect 'grub-install --target=x86_64-efi'
reject 'wipefs'
reject 'mkfs.fat'

# Alongside on a disk with no ESP yet: one is created in the free space and formatted.
run alongside-noesp uefi "$common
MODE=alongside
DISK=/dev/sda" FAKE_NO_ESP=1
expect 'No EFI system partition found'
expect 'ESP (/efi, new)'
expect 'mkfs.fat -F 32 -n EFI /dev/sda4'
expect 'grub-install --target=x86_64-efi'

# Manual: the chosen partitions, and never a new partition table.
answer manual no
run manual uefi "$common
MODE=manual
ESP=/dev/sda1
ROOT_PART=/dev/sda3
BOOT_PART=/dev/sda4"
expect 'mkfs.btrfs -f -L yarch /dev/sda3'
expect 'mkfs.ext4 -F -L boot /dev/sda4'
expect '/dev/sda4 /boot (formatted), /dev/sda3 root (formatted)'
expect '/dev/sda1 /mnt/efi'
reject 'wipefs'
reject 'sgdisk'
reject 'mkfs.fat'

# Manual, a kept /home: no @home subvolume, the partition is mounted as it is.
run manual-home uefi "$common
MODE=manual
ESP=/dev/sda1
ROOT_PART=/dev/sda3
BOOT_PART=/dev/sda4
HOME_PART=/dev/sda5"
expect 'mount --mkdir /dev/sda5 /mnt/home'
expect '/dev/sda5 /home (kept)'
reject 'subvolume create /mnt/@home'

# Manual, a Windows partition as root: the confirmation word is the device itself.
answer manual-ntfs no
run manual-ntfs uefi "$common
MODE=manual
ESP=/dev/sda1
ROOT_PART=/dev/sda2
BOOT_PART=/dev/sda4"
expect 'holds a Windows filesystem and is FORMATTED'
expect 'not asking for /dev/sda2'

# Alongside with too little free space: stop before anything is written.
run_fail alongside-tight uefi "$common
MODE=alongside
DISK=/dev/sda
ESP=/dev/sda1" YARCH_FREE_GIB=10
expect 'has 10 GiB of free space; Yarch needs 22 GiB'
reject 'sgdisk'

# 22 GiB is enough when the ESP already exists (2 GiB /boot + 20 GiB root).
run alongside-22 uefi "$common
MODE=alongside
DISK=/dev/sda
ESP=/dev/sda1" YARCH_FREE_GIB=22
expect 'sgdisk -n 6:'
expect 'sgdisk -n 7:'

# ... but not when the installer also has to create a 1 GiB ESP.
run_fail alongside-noesp-tight uefi "$common
MODE=alongside
DISK=/dev/sda" FAKE_NO_ESP=1 YARCH_FREE_GIB=22
expect 'Yarch needs 23 GiB'
expect '1 GiB for the new EFI system partition'
reject 'sgdisk'

# Nothing fits at all.
run_fail no-space uefi "$common
MODE=alongside
DISK=/dev/sda
ESP=/dev/sda1" YARCH_FREE_GIB=0
expect 'not enough free space'

# --detect: read-only, the disks and what is on them, the live medium left out.
name=detect
PATH="$work/bin:$PATH" YARCH_GPU= bash "$installer" --detect > "$work/detect.log" 2>&1 ||
    fail "--detect exited non-zero (see $work/detect.log)"
log=$work/detect.log
expect '^disk /dev/sda'
expect 'part /dev/sda1  512M  vfat (SYSTEM)  EFI system'
expect 'EFI Windows Linux'
reject '/dev/sdb1'

# The package list an offline ISO downloads must carry the boot loader and os-prober.
name=packages
bash "$installer" --list-packages > "$work/packages.log" 2>&1 || fail "--list-packages failed"
log=$work/packages.log
for pkg in grub efibootmgr os-prober ntfs-3g alsa-ucm-conf sof-firmware; do expect "^$pkg$"; done

printf '\ninstaller dry runs passed\n'
