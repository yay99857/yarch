# Login shell: make fish the user's login shell unless it already is.

# The ISO installer (YARCH_USER_ONLY=1) has already done this as root, from packages.
if [[ ${YARCH_USER_ONLY:-0} == 1 ]]; then
    say "done by the system installer: skipping"
    exit 0
fi

user=$(id -un)
current=$(getent passwd "$user" | cut -d: -f7)
if [[ ${current##*/} == fish ]]; then
    say "login shell is already fish ($current)"
    exit 0
fi

fish=$(command -v fish || true)
if [[ -z $fish ]]; then
    is_dry_run || die "fish is not installed (the packages step should have installed it)"
    fish=/usr/bin/fish
fi
if [[ -r /etc/shells ]] && ! grep -qx "$fish" /etc/shells && ! is_dry_run; then
    die "$fish is not listed in /etc/shells"
fi

say "changing login shell of $user from $current to $fish"
# Through sudo: as root chsh asks for no password, so this also works unattended (ISO install).
as_root chsh -s "$fish" "$user"
