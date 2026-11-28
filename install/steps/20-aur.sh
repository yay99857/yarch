# AUR: bootstrap paru (from paru-bin) when no helper exists, then install aur.packages.

# The ISO installer (YARCH_USER_ONLY=1) has already done this as root, from packages.
if [[ ${YARCH_USER_ONLY:-0} == 1 ]]; then
    say "done by the system installer: skipping"
    exit 0
fi

if [[ ${YARCH_SKIP_AUR:-0} == 1 ]]; then
    say "YARCH_SKIP_AUR=1: skipping AUR packages"
    exit 0
fi

mapfile -t pkgs < <(list_packages "$YARCH_PATH/install/packages/aur.packages")
mapfile -t missing < <(missing_packages "${pkgs[@]}")
if ((${#missing[@]} == 0)); then
    say "AUR packages already installed"
    exit 0
fi

helper=""
for h in paru yay; do
    if command -v "$h" >/dev/null; then helper=$h; break; fi
done

if [[ -z $helper ]]; then
    mapfile -t tools < <(missing_packages base-devel git)
    if ((${#tools[@]})); then
        say "building paru-bin needs: ${tools[*]}"
        as_root pacman -Syu --needed --noconfirm "${tools[@]}"
    fi
    build="${XDG_CACHE_HOME:-$HOME/.cache}/yarch/paru-bin"
    say "no AUR helper found: building paru-bin in $build"
    run rm -rf "$build"
    run git clone --depth 1 https://aur.archlinux.org/paru-bin.git "$build"
    run bash -c 'cd "$1" && makepkg -si --noconfirm' makepkg "$build"
    run rm -rf "$build"
    helper=paru
fi

say "installing with $helper: ${missing[*]}"
run "$helper" -S --needed --noconfirm "${missing[@]}"
