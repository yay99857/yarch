#!/usr/bin/env bash
# Build the Yarch live ISO: archiso's releng profile + iso/profile/ on top, rebranded,
# with the Yarch packages built from this checkout and carried on the ISO as a pacman
# repository. Everything runs in a privileged Arch container.
# Output: iso/out/yarch-<date>-x86_64.iso and a .sha256 next to it.
#
#   iso/build.sh [--offline] [--config <yarch.conf>] [--repo-url <url>] [--signed]
#
#   --offline          also carry every Arch package an install can need, so the installer
#                      works without a network (a much bigger ISO)
#   --config <file>    embed a yarch.conf (preseeded answers) at /yarch.conf in the ISO
#   --repo-url <url>   where installed systems get Yarch package updates from
#                      (default: the "repo" release of the Yarch repository on GitHub)
#   --signed           that repository is signed: installed systems require signatures
#                      (needs pkg/yarch-keyring/yarch.gpg; see pkg/README.md)
#   --engine <name>    docker or podman (default: whichever is installed, podman first)
set -euo pipefail

# Container image that runs mkarchiso. Tags move; for reproducible builds pin a digest:
#   docker pull docker.io/archlinux/archlinux:latest
#   docker inspect --format '{{index .RepoDigests 0}}' docker.io/archlinux/archlinux:latest
# and paste the result here, e.g. BUILD_IMAGE="docker.io/archlinux/archlinux@sha256:<digest>".
BUILD_IMAGE="docker.io/archlinux/archlinux:latest"

REPO_URL="https://github.com/yay99857/yarch/releases/download/repo"
OFFLINE=0
SIGNED=no
CONFIG_FILE=""
ENGINE=""

ISO_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(dirname "$ISO_DIR")
OUT_DIR=$ISO_DIR/out

die() { printf 'build.sh: %s\n' "$*" >&2; exit 1; }
usage() { sed -n '2,17p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

while (($#)); do
    case "$1" in
        --offline) OFFLINE=1; shift ;;
        --signed) SIGNED=yes; shift ;;
        --repo-url) [[ $# -ge 2 ]] || die "--repo-url needs a value"; REPO_URL=$2; shift 2 ;;
        --config) [[ $# -ge 2 ]] || die "--config needs a value"; CONFIG_FILE=$2; shift 2 ;;
        --engine) [[ $# -ge 2 ]] || die "--engine needs a value"; ENGINE=$2; shift 2 ;;
        -h | --help) usage; exit 0 ;;
        *) usage >&2; die "unknown argument: $1" ;;
    esac
done

[[ "$REPO_URL" =~ ^https?://[^[:space:]\'\"]+$ ]] || die "invalid --repo-url: $REPO_URL"
if [[ "$SIGNED" == yes && ! -f $REPO_ROOT/pkg/yarch-keyring/yarch.gpg ]]; then
    die "--signed needs pkg/yarch-keyring/yarch.gpg (see pkg/README.md)"
fi
if [[ -n "$CONFIG_FILE" ]]; then
    [[ -f "$CONFIG_FILE" ]] || die "--config: no such file: $CONFIG_FILE"
    CONFIG_FILE=$(cd "$(dirname "$CONFIG_FILE")" && pwd)/$(basename "$CONFIG_FILE")
fi

if [[ -z "$ENGINE" ]]; then
    if command -v podman >/dev/null; then ENGINE=podman
    elif command -v docker >/dev/null; then ENGINE=docker
    else die "neither podman nor docker is installed"
    fi
fi
command -v "$ENGINE" >/dev/null || die "$ENGINE is not installed"

# Same version rule as pkg/build.sh, computed here because git refuses to read the
# read-only mount (owned by another user) inside the container.
PKGVER=$(tr -d '[:space:]' <"$REPO_ROOT/version")
if count=$(git -C "$REPO_ROOT" rev-list --count HEAD 2>/dev/null); then PKGVER+=".r$count"; fi

mkdir -p "$OUT_DIR"

MOUNTS=(-v "$REPO_ROOT:/src:ro" -v "$OUT_DIR:/out")
[[ -n "$CONFIG_FILE" ]] && MOUNTS+=(-v "$CONFIG_FILE:/yarch.conf:ro")

printf 'Building with %s in %s\n' "$ENGINE" "$BUILD_IMAGE"
printf '  yarch packages %s, offline: %s, updates from %s (signed: %s), yarch.conf: %s\n' \
    "$PKGVER" "$([[ $OFFLINE == 1 ]] && echo yes || echo no)" "$REPO_URL" "$SIGNED" "${CONFIG_FILE:-none}"

# --privileged: mkarchiso mounts proc/sys/dev inside the root it builds.
"$ENGINE" run --rm -i --privileged \
    "${MOUNTS[@]}" \
    -e YARCH_PKGVER="$PKGVER" \
    -e REPO_URL="$REPO_URL" \
    -e SIGNED="$SIGNED" \
    -e OFFLINE="$OFFLINE" \
    -e HAS_CONFIG="$([[ -n "$CONFIG_FILE" ]] && echo 1 || echo 0)" \
    -e HOST_UID="$(id -u)" \
    -e HOST_GID="$(id -g)" \
    "$BUILD_IMAGE" \
    bash -s <<'IN_CONTAINER'
set -euo pipefail
P=/tmp/profile
A=$P/airootfs
REPO=/tmp/yarch-repo

pacman -Syu --noconfirm --needed archiso fakeroot binutils

# The Yarch packages, from this checkout, as a pacman repository.
rm -rf "$REPO"
bash /src/pkg/build.sh --native --out "$REPO"

rm -rf "$P" /tmp/work
cp -r /usr/share/archiso/configs/releng "$P"

# Overlay our files on top of releng.
cp -a /src/iso/profile/airootfs/. "$A/"
cp /src/iso/profile/syslinux/splash.png "$P/syslinux/splash.png"

# The live system is Yarch too: yarch-system gives it the identity (os-release, issue).
printf '\n[yarch]\nSigLevel = Optional TrustAll\nServer = file://%s\n' "$REPO" >>"$P/pacman.conf"
# Extra live packages (comments and blank lines stripped).
sed -e 's/#.*//' -e 's/[[:space:]]*$//' -e '/^$/d' /src/iso/profile/packages.extra >>"$P/packages.x86_64"

# What the installer reads: where installed systems get updates from.
printf 'YARCH_REPO_URL=%s\nYARCH_SIGNED=%s\n' "$REPO_URL" "$SIGNED" >"$A/etc/yarch-iso.conf"

# The repository the installer installs from, carried on the ISO.
mkdir -p "$A/opt/yarch-repo"
cp "$REPO"/* "$A/opt/yarch-repo/"
if [[ "$OFFLINE" == 1 ]]; then
    # Every package any install can ask for, with dependencies, into the same repository.
    mkdir -p /tmp/offline-db
    mapfile -t wanted < <(bash "$A/usr/local/bin/yarch-install" --list-packages)
    [[ "$SIGNED" == yes ]] && wanted+=(yarch-keyring)
    pacman -Syw --noconfirm --config "$P/pacman.conf" --dbpath /tmp/offline-db \
        --cachedir "$A/opt/yarch-repo" "${wanted[@]}"
    rm -f "$A"/opt/yarch-repo/*.sig "$A"/opt/yarch-repo/yarch.db* "$A"/opt/yarch-repo/yarch.files*
    (cd "$A/opt/yarch-repo" && repo-add --quiet yarch.db.tar.gz ./*.pkg.tar.*)
    touch "$A/opt/yarch-repo/OFFLINE"
fi
if [[ "$HAS_CONFIG" == 1 ]]; then
    cp /yarch.conf "$A/yarch.conf"
fi

# Identity: the image, its boot menus and its directory on the medium say Yarch.
sed -i \
    -e 's|^iso_name=.*|iso_name="yarch"|' \
    -e 's|^iso_label="ARCH_|iso_label="YARCH_|' \
    -e 's|^iso_publisher=.*|iso_publisher="Yarch <https://github.com/yay99857/yarch>"|' \
    -e 's|^iso_application=.*|iso_application="Yarch Installer"|' \
    -e 's|^install_dir=.*|install_dir="yarch"|' \
    "$P/profiledef.sh"
grep -q '^iso_label="YARCH_' "$P/profiledef.sh" || { echo "profiledef.sh: iso_label not patched" >&2; exit 1; }
# The offline ISO gets its own file name, so it never overwrites the normal one.
[[ "$OFFLINE" == 1 ]] && sed -i 's|^iso_name=.*|iso_name="yarch-offline"|' "$P/profiledef.sh"
sed -i \
    -e 's/Arch Linux \(install\|live\) medium/Yarch Installer/g' \
    -e 's/Arch Linux/Yarch/g' \
    "$P"/syslinux/*.cfg "$P"/efiboot/loader/entries/*.conf "$P"/grub/*.cfg
if grep -rIl 'Arch Linux' "$P/syslinux" "$P/efiboot" "$P/grub"; then
    echo "boot menus still mention Arch Linux (files above)" >&2
    exit 1
fi
grep -rq 'Yarch Installer' "$P/efiboot/loader/entries" "$P/syslinux" "$P/grub" ||
    { echo "boot menus were not rebranded: releng changed, update iso/build.sh" >&2; exit 1; }
{
    # Use zstd for SquashFS: much faster than xz and avoids squashfs-tools 4.7.x xz uncompress error 9.
    echo "airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '12' '-b' '1M')"
    echo 'file_permissions+=('
    echo '  ["/usr/local/bin/yarch-install"]="0:0:755"'
    echo '  ["/root/.automated_script.sh"]="0:0:755"'
    [[ "$HAS_CONFIG" == 1 ]] && echo '  ["/yarch.conf"]="0:0:600"'
    echo ')'
} >>"$P/profiledef.sh"
bash -n "$P/profiledef.sh"

mkarchiso -v -w /tmp/work -o /out "$P"

cd /out
for iso in yarch-*.iso; do
    [[ -e "$iso.sha256" && "$iso.sha256" -nt "$iso" ]] || sha256sum "$iso" >"$iso.sha256"
done
chown "$HOST_UID:$HOST_GID" /out/yarch-*
ls -l /out
IN_CONTAINER

printf '\nDone: %s\n' "$OUT_DIR"
