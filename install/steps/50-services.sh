# Services: network, bluetooth, a login manager (only if none is set), PipeWire user units.
# Units are enabled, not started: starting NetworkManager next to another network
# daemon could drop the connection mid-install. They come up on the next boot.

# The ISO installer (YARCH_USER_ONLY=1) has already done this as root, from packages.
if [[ ${YARCH_USER_ONLY:-0} == 1 ]]; then
    say "done by the system installer: skipping"
    exit 0
fi

# Inside the ISO installer's chroot (YARCH_IN_CHROOT=1) systemd is not running, but
# `systemctl enable` only creates symlinks and works offline, so the step still applies.
if ! command -v systemctl >/dev/null; then
    say "no systemctl: skipping services"
    exit 0
fi
if [[ ! -d /run/systemd/system && ${YARCH_IN_CHROOT:-0} != 1 ]]; then
    say "systemd is not running: skipping services"
    exit 0
fi

enable_system() {
    if systemctl is-enabled --quiet "$1" 2>/dev/null; then
        say "$1 already enabled"
    else
        as_root systemctl enable "$1"
    fi
}

enable_system NetworkManager.service
enable_system bluetooth.service

if [[ -e /etc/systemd/system/display-manager.service ]]; then
    say "a display manager is already enabled ($(readlink -f /etc/systemd/system/display-manager.service)): leaving it"
else
    # greetd ships a config that runs agreety; point it at tuigreet + Hyprland.
    # A config the user already changed is left alone.
    cfg=/etc/greetd/config.toml
    if [[ ! -e $cfg ]] || grep -q 'agreety' "$cfg"; then
        root_write "$cfg" '[terminal]
vt = 1

[default_session]
command = "tuigreet --time --remember --asterisks --cmd start-hyprland"
user = "greeter"
'
    fi
    enable_system greetd.service
fi

# PipeWire: Arch enables these globally; enable per user only if that was undone.
for unit in pipewire.socket pipewire-pulse.socket wireplumber.service; do
    if systemctl --user is-enabled --quiet "$unit" 2>/dev/null \
        || systemctl --global is-enabled --quiet "$unit" 2>/dev/null; then
        say "$unit already enabled"
    elif [[ -n ${XDG_RUNTIME_DIR:-} ]]; then
        run systemctl --user enable "$unit"
    else
        as_root systemctl --global enable "$unit"
    fi
done
