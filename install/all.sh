#!/usr/bin/env bash
# Yarch installer for an existing Arch system: runs install/steps/*.sh in order.
# Safe to rerun: every step only does what is still missing.
set -euo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

# YARCH_PATH: as given, else the checkout this script lives in (which is
# ~/.local/share/yarch when started by install.sh).
if [[ -z ${YARCH_PATH:-} ]]; then
    if [[ -x $here/../bin/yarch ]]; then
        YARCH_PATH=$(cd "$here/.." && pwd)
    else
        YARCH_PATH=$HOME/.local/share/yarch
    fi
fi
export YARCH_PATH
export YARCH_THEME=${YARCH_THEME:-minimal}
export YARCH_DRY_RUN=${YARCH_DRY_RUN:-0}
export YARCH_SKIP_AUR=${YARCH_SKIP_AUR:-0}
export YARCH_SKIP_DEV=${YARCH_SKIP_DEV:-0}
export YARCH_WITH_QT=${YARCH_WITH_QT:-0}
export YARCH_VERBOSE=${YARCH_VERBOSE:-0}
export YARCH_DOTFILES=${YARCH_DOTFILES:-}
# 1: packages, services and login shell are already in place (the ISO installer did them
# as root); run only the steps that set up this user. No sudo is used then.
export YARCH_USER_ONLY=${YARCH_USER_ONLY:-0}
export YARCH_ARTCRAFT=${YARCH_ARTCRAFT:-}

# shellcheck source=helpers/common.sh
source "$YARCH_PATH/install/helpers/common.sh"

log=$(yarch_log)
say "installing from $YARCH_PATH (log: $log)"
is_dry_run && say "dry run: nothing will be changed, commands are only printed"

mapfile -t steps < <(find "$YARCH_PATH/install/steps" -maxdepth 1 -name '[0-9][0-9]-*.sh' | sort)
((${#steps[@]})) || die "no steps found in $YARCH_PATH/install/steps"

for step in "${steps[@]}"; do
    if ! run_logged "$step"; then
        name=$(basename "$step" .sh)
        printf '\n' >&2
        die "step '${name#[0-9][0-9]-}' failed ($step). Details: $log. Fix it and rerun: the finished steps are skipped quickly."
    fi
    # Ask for the sudo password once, right after preflight, instead of mid-way.
    if [[ $step == */00-preflight.sh && ${YARCH_USER_ONLY:-0} != 1 ]] && ! is_dry_run; then
        # -n first: with passwordless sudo (the ISO install) "sudo -v" would still prompt.
        sudo -n true 2>/dev/null || sudo -v || die "sudo is needed for pacman and systemctl"
    fi
done

if is_dry_run; then
    printf '\nDry run complete: nothing was changed. Rerun without YARCH_DRY_RUN=1 to install.\n'
    exit 0
fi

cat <<EOF

Yarch is installed. What next:
  1. Reboot (or log out) and log in to Hyprland.
  2. Pick a theme:          yarch theme menu     (SUPER+T)
  3. Bring your dotfiles:   yarch dotfiles <git-url>
  4. Recommended apps:      yarch apps list     (or SUPER+ALT+Space, "Install apps")
  Check the setup any time: yarch doctor
EOF
