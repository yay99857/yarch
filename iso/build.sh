#!/usr/bin/env bash
# Build the Yarch live ISO: archiso's releng profile + iso/profile/ on top, built with
# mkarchiso inside a privileged Arch container. Output: iso/out/yarch-<date>-x86_64.iso
# and a .sha256 next to it.
#
#   iso/build.sh [--ref <git ref>] [--repo <url>] [--local] [--config <yarch.conf>]
#
#   --ref <ref>        git ref the installer checks out (default: main)
#   --repo <url>       git repo the installer clones (default: the Yarch repo)
#   --local            embed this working tree at /usr/share/yarch; the installer then
#                      installs from it instead of cloning (packages still come online)
#   --config <file>    embed a yarch.conf (preseeded answers) at /yarch.conf in the ISO
#   --engine <name>    docker or podman (default: whichever is installed, podman first)
set -euo pipefail

# Container image that runs mkarchiso. Tags move; for reproducible builds pin a digest:
#   docker pull docker.io/archlinux/archlinux:latest
#   docker inspect --format '{{index .RepoDigests 0}}' docker.io/archlinux/archlinux:latest
# and paste the result here, e.g. BUILD_IMAGE="docker.io/archlinux/archlinux@sha256:<digest>".
BUILD_IMAGE="docker.io/archlinux/archlinux:latest"

YARCH_REPO="https://github.com/yay99857/yarch.git"
YARCH_REF="main"
EMBED_LOCAL=0
CONFIG_FILE=""
ENGINE=""

ISO_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(dirname "$ISO_DIR")
OUT_DIR=$ISO_DIR/out

die() { printf 'build.sh: %s\n' "$*" >&2; exit 1; }
usage() { sed -n '2,15p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

while (($#)); do
    case "$1" in
        --ref) [[ $# -ge 2 ]] || die "--ref needs a value"; YARCH_REF=$2; shift 2 ;;
        --repo) [[ $# -ge 2 ]] || die "--repo needs a value"; YARCH_REPO=$2; shift 2 ;;
        --local) EMBED_LOCAL=1; shift ;;
        --config) [[ $# -ge 2 ]] || die "--config needs a value"; CONFIG_FILE=$2; shift 2 ;;
        --engine) [[ $# -ge 2 ]] || die "--engine needs a value"; ENGINE=$2; shift 2 ;;
        -h | --help) usage; exit 0 ;;
        *) usage >&2; die "unknown argument: $1" ;;
    esac
done

[[ "$YARCH_REF" =~ ^[A-Za-z0-9._/-]+$ ]] || die "invalid --ref: $YARCH_REF"
[[ "$YARCH_REPO" =~ ^[^[:space:]\'\"]+$ ]] || die "invalid --repo: $YARCH_REPO"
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

mkdir -p "$OUT_DIR"

MOUNTS=(-v "$REPO_ROOT:/src:ro" -v "$OUT_DIR:/out")
[[ -n "$CONFIG_FILE" ]] && MOUNTS+=(-v "$CONFIG_FILE:/yarch.conf:ro")

printf 'Building with %s in %s\n' "$ENGINE" "$BUILD_IMAGE"
printf '  repo %s @ %s, embed local tree: %s, yarch.conf: %s\n' \
    "$YARCH_REPO" "$YARCH_REF" "$([[ $EMBED_LOCAL == 1 ]] && echo yes || echo no)" "${CONFIG_FILE:-none}"

# --privileged: mkarchiso mounts proc/sys/dev inside the root it builds.
"$ENGINE" run --rm -i --privileged \
    "${MOUNTS[@]}" \
    -e YARCH_REPO="$YARCH_REPO" \
    -e YARCH_REF="$YARCH_REF" \
    -e EMBED_LOCAL="$EMBED_LOCAL" \
    -e HAS_CONFIG="$([[ -n "$CONFIG_FILE" ]] && echo 1 || echo 0)" \
    -e HOST_UID="$(id -u)" \
    -e HOST_GID="$(id -g)" \
    "$BUILD_IMAGE" \
    bash -s <<'IN_CONTAINER'
set -euo pipefail
P=/tmp/profile
A=$P/airootfs

pacman -Syu --noconfirm --needed archiso

rm -rf "$P" /tmp/work
cp -r /usr/share/archiso/configs/releng "$P"

# Overlay our files on top of releng.
cp -a /src/iso/profile/airootfs/. "$A/"

# Extra live packages (comments and blank lines stripped).
sed -e 's/#.*//' -e 's/[[:space:]]*$//' -e '/^$/d' /src/iso/profile/packages.extra >>"$P/packages.x86_64"

# Defaults the installer reads.
printf 'YARCH_REPO=%s\nYARCH_REF=%s\n' "$YARCH_REPO" "$YARCH_REF" >"$A/etc/yarch-iso.conf"

if [[ "$EMBED_LOCAL" == 1 ]]; then
    mkdir -p "$A/usr/share/yarch"
    tar -C /src --exclude=./iso/out --exclude=./iso/work -cf - . | tar -C "$A/usr/share/yarch" -xf -
fi
if [[ "$HAS_CONFIG" == 1 ]]; then
    cp /yarch.conf "$A/yarch.conf"
fi

# profiledef.sh: our identity, and permissions for our executables.
sed -i \
    -e 's|^iso_name=.*|iso_name="yarch"|' \
    -e 's|^iso_label="ARCH_|iso_label="YARCH_|' \
    -e 's|^iso_publisher=.*|iso_publisher="Yarch <https://github.com/yay99857/yarch>"|' \
    -e 's|^iso_application=.*|iso_application="Yarch Live/Installer"|' \
    "$P/profiledef.sh"
grep -q '^iso_label="YARCH_' "$P/profiledef.sh" || { echo "profiledef.sh: iso_label not patched" >&2; exit 1; }
{
    # Use zstd for SquashFS: much faster than xz and avoids squashfs-tools 4.7.x xz uncompress error 9.
    echo "airootfs_image_tool_options=('-comp' 'zstd' '-Xcompression-level' '12' '-b' '1M')"
    echo 'file_permissions+=('
    echo '  ["/usr/local/bin/yarch-install"]="0:0:755"'
    echo '  ["/root/.automated_script.sh"]="0:0:755"'
    [[ "$HAS_CONFIG" == 1 ]] && echo '  ["/yarch.conf"]="0:0:600"'
    if [[ "$EMBED_LOCAL" == 1 ]]; then
        # mkarchiso copies airootfs with --no-preserve=mode, so executables in the embedded
        # tree need explicit entries or they lose their x bit.
        (cd "$A" && find usr/share/yarch -type f -perm -u+x -not -path '*/.git/*') | while IFS= read -r f; do
            [[ "$f" =~ ^[A-Za-z0-9._/+-]+$ ]] || { echo "unsupported file name in tree: $f" >&2; exit 1; }
            printf '  ["/%s"]="0:0:755"\n' "$f"
        done
    fi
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
