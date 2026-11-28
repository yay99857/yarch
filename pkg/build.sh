#!/usr/bin/env bash
# Build the Yarch packages into a pacman repository (pkg/out/ by default):
#   yarch, yarch-desktop, yarch-dev, yarch-qt, yarch-system, bibata-modern-classic,
#   and yarch-keyring when pkg/yarch-keyring/yarch.gpg exists.
#
#   pkg/build.sh [--out <dir>] [--sign <key id>] [--engine docker|podman] [--native]
#
#   --out <dir>     where the repository goes (default: pkg/out)
#   --sign <key>    sign the packages and the database with this GPG key (it must be in
#                   the keyring of whoever runs makepkg; see pkg/README.md)
#   --native        run makepkg right here instead of in a container: for CI and for
#                   iso/build.sh, which are already inside an Arch container. As root it
#                   builds through a throwaway "builder" user (makepkg refuses root).
#   --engine <e>    docker or podman (default: whichever is installed, podman first)
#
# The result is a directory pacman can use as it is:
#   [yarch]
#   Server = file:///path/to/pkg/out        (or the URL it is uploaded to)
set -euo pipefail

BUILD_IMAGE="docker.io/archlinux/archlinux:latest"
PKG_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SRC=$(dirname "$PKG_DIR")
OUT=$PKG_DIR/out
SIGN=""
NATIVE=0
ENGINE=""
PACKAGES=(yarch yarch-desktop yarch-dev yarch-qt yarch-system bibata-modern-classic)

die() { printf 'pkg/build.sh: %s\n' "$*" >&2; exit 1; }
usage() { sed -n '2,19p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

while (($#)); do
    case "$1" in
        --out) [[ $# -ge 2 ]] || die "--out needs a value"; OUT=$2; shift 2 ;;
        --sign) [[ $# -ge 2 ]] || die "--sign needs a value"; SIGN=$2; shift 2 ;;
        --engine) [[ $# -ge 2 ]] || die "--engine needs a value"; ENGINE=$2; shift 2 ;;
        --native) NATIVE=1; shift ;;
        -h | --help) usage; exit 0 ;;
        *) usage >&2; die "unknown argument: $1" ;;
    esac
done

# Version: the `version` file, plus the commit count so every push to main is an upgrade.
# YARCH_PKGVER overrides it (iso/build.sh passes the value computed on the host, because
# git refuses to read a checkout owned by another user inside the container).
pkgver() {
    local v count
    v=$(tr -d '[:space:]' <"$SRC/version")
    if count=$(git -C "$SRC" rev-list --count HEAD 2>/dev/null); then v+=".r$count"; fi
    printf '%s' "$v"
}
PKGVER=${YARCH_PKGVER:-$(pkgver)}
[[ "$PKGVER" =~ ^[A-Za-z0-9._+]+$ ]] || die "invalid package version: $PKGVER"

if ((!NATIVE)); then
    if [[ -z "$ENGINE" ]]; then
        if command -v podman >/dev/null; then ENGINE=podman
        elif command -v docker >/dev/null; then ENGINE=docker
        else die "neither podman nor docker is installed (or use --native on Arch)"
        fi
    fi
    [[ -z "$SIGN" ]] || die "--sign needs --native: the key lives in your keyring, not in the container"
    mkdir -p "$OUT"
    exec "$ENGINE" run --rm -i -v "$SRC:/src:ro" -v "$(cd "$OUT" && pwd):/out" \
        -e YARCH_PKGVER="$PKGVER" -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" "$BUILD_IMAGE" \
        bash -c 'pacman -Syu --noconfirm --needed fakeroot binutils >/dev/null &&
                 bash /src/pkg/build.sh --native --out /out && chown -R "$HOST_UID:$HOST_GID" /out'
fi

command -v makepkg >/dev/null || die "makepkg not found: --native needs Arch Linux"
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
[[ -f $PKG_DIR/yarch-keyring/yarch.gpg ]] && PACKAGES+=(yarch-keyring)

# The source tree may be read-only (a container mount): build in a scratch copy of pkg/.
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
cp -r "$PKG_DIR"/. "$WORK/"
rm -rf "$WORK/out"

AS_BUILDER=()
if ((EUID == 0)); then
    id builder >/dev/null 2>&1 || useradd -m builder
    chown -R builder "$WORK" "$OUT"
    chmod 755 "$WORK"
    AS_BUILDER=(runuser -u builder --)
fi

MAKEPKG=(makepkg --force --nodeps --clean --noconfirm)
[[ -n "$SIGN" ]] && MAKEPKG+=(--sign --key "$SIGN")

rm -f "$OUT"/*.pkg.tar.zst "$OUT"/*.pkg.tar.zst.sig "$OUT"/yarch.db* "$OUT"/yarch.files*
for pkg in "${PACKAGES[@]}"; do
    printf '==> %s\n' "$pkg"
    (cd "$WORK/$pkg" && "${AS_BUILDER[@]}" env YARCH_SRC="$SRC" YARCH_PKGVER="$PKGVER" \
        PKGDEST="$OUT" PKGEXT=.pkg.tar.zst BUILDDIR="$WORK/build" SRCDEST="$WORK/sources" \
        "${MAKEPKG[@]}")
done

REPO_ADD=(repo-add --quiet)
[[ -n "$SIGN" ]] && REPO_ADD+=(--sign --key "$SIGN")
(cd "$OUT" && "${AS_BUILDER[@]}" "${REPO_ADD[@]}" yarch.db.tar.gz ./*.pkg.tar.zst)
# A release asset cannot be a symlink: make the database names real files.
for f in yarch.db yarch.files; do
    if [[ -L $OUT/$f ]]; then cp --remove-destination "$(readlink -f "$OUT/$f")" "$OUT/$f"; fi
    if [[ -L $OUT/$f.sig ]]; then cp --remove-destination "$(readlink -f "$OUT/$f.sig")" "$OUT/$f.sig"; fi
done

printf '\nRepository ready in %s (version %s, %s):\n' "$OUT" "$PKGVER" \
    "$([[ -n "$SIGN" ]] && echo "signed with $SIGN" || echo unsigned)"
ls "$OUT"
