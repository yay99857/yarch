# Preflight: refuse to start on a system the installer cannot handle.
# Sourced by run_logged with common.sh already loaded.

command -v pacman >/dev/null || die "pacman not found: Yarch installs on Arch Linux (or an Arch derivative) only"
[[ $EUID -ne 0 ]] || die "run the installer as your normal user, not root; it calls sudo where needed"
user_only=${YARCH_USER_ONLY:-0}   # 1: the system side is done (ISO install); only this user's setup runs
[[ $user_only == 1 ]] || command -v sudo >/dev/null || die "sudo not found: install it and allow your user to use it (wheel group)"

arch=$(uname -m)
[[ $arch == x86_64 ]] || die "unsupported architecture $arch: Yarch supports x86_64 only"

[[ -x $YARCH_PATH/bin/yarch && -d $YARCH_PATH/install/steps ]] \
    || die "YARCH_PATH=$YARCH_PATH does not look like a Yarch checkout"

if [[ $user_only != 1 ]] && ! curl -fsS --head --max-time 10 -o /dev/null https://archlinux.org; then
    die "no internet: cannot reach https://archlinux.org (check the network, then rerun)"
fi

if ! command -v systemctl >/dev/null || [[ ! -d /run/systemd/system ]]; then
    warn "systemd is not running here: the services step will be skipped"
fi

say "preflight ok: $arch, user $(id -un), YARCH_PATH=$YARCH_PATH"
