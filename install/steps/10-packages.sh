# Packages from the official repositories: install only what is missing.
# base always, dev unless YARCH_SKIP_DEV=1, qt only with YARCH_WITH_QT=1.

# The ISO installer (YARCH_USER_ONLY=1) has already done this as root, from packages.
if [[ ${YARCH_USER_ONLY:-0} == 1 ]]; then
    say "done by the system installer: skipping"
    exit 0
fi

lists=(base)
[[ ${YARCH_SKIP_DEV:-0} == 1 ]] || lists+=(dev)
[[ ${YARCH_WITH_QT:-0} == 1 ]] && lists+=(qt)

pkgs=()
for list in "${lists[@]}"; do
    mapfile -t -O "${#pkgs[@]}" pkgs < <(list_packages "$YARCH_PATH/install/packages/$list.packages")
done
say "lists: ${lists[*]} (${#pkgs[@]} packages)"

mapfile -t missing < <(missing_packages "${pkgs[@]}")
if ((${#missing[@]} == 0)); then
    say "all packages already installed"
    exit 0
fi

say "missing ${#missing[@]}: ${missing[*]}"
# Arch does not support partial upgrades: sync and upgrade in the same transaction.
as_root pacman -Syu --needed --noconfirm "${missing[@]}"
