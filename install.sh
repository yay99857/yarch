#!/usr/bin/env bash
# Yarch bootstrap. Safe to pipe from curl:
#   curl -fsSL https://raw.githubusercontent.com/yay99857/yarch/main/install.sh | bash
# It installs git if missing, clones the repo to $YARCH_PATH (or fast-forwards an
# existing checkout) and execs install/all.sh. Everything else happens there.
#
# Environment: YARCH_REPO, YARCH_REF, YARCH_PATH, plus everything install/all.sh reads
# (YARCH_DOTFILES, YARCH_THEME, YARCH_DRY_RUN, YARCH_SKIP_AUR, ...).
set -euo pipefail

# Everything is inside main, called on the last line, so a truncated download runs nothing.
main() {
    local repo=${YARCH_REPO:-https://github.com/yay99857/yarch.git}
    local ref=${YARCH_REF:-main}
    local path=${YARCH_PATH:-$HOME/.local/share/yarch}
    local dry=${YARCH_DRY_RUN:-0}

    say() { printf 'yarch: %s\n' "$*"; }
    die() { printf 'yarch: error: %s\n' "$*" >&2; exit 1; }
    run() {
        if [[ $dry == 1 ]]; then
            local q; printf -v q '%q ' "$@"; printf '[dry-run] %s\n' "${q% }"
        else
            "$@"
        fi
    }

    command -v pacman >/dev/null || die "pacman not found: Yarch installs on Arch Linux only"
    [[ $EUID -ne 0 ]] || die "run this as your normal user, not root"

    if ! command -v git >/dev/null; then
        say "installing git"
        run sudo pacman -Syu --needed --noconfirm git
    fi

    if [[ -d $path/.git ]]; then
        say "updating $path ($ref)"
        run git -C "$path" fetch --quiet origin "$ref"
        run git -C "$path" merge --ff-only --quiet FETCH_HEAD \
            || die "$path has local changes or diverged from $ref; resolve it and rerun"
    elif [[ -e $path ]]; then
        die "$path exists but is not a git checkout; move it away or set YARCH_PATH"
    else
        say "cloning $repo ($ref) to $path"
        run mkdir -p "$(dirname "$path")"
        run git clone --quiet --branch "$ref" "$repo" "$path"
    fi

    if [[ ! -f $path/install/all.sh ]]; then
        [[ $dry == 1 ]] && { say "dry run: would now run $path/install/all.sh"; exit 0; }
        die "$path/install/all.sh not found"
    fi

    export YARCH_PATH=$path
    # Under `curl | bash` stdin is the script itself: give the installer the terminal.
    if [[ ! -t 0 ]] && { : </dev/tty; } 2>/dev/null; then
        exec bash "$path/install/all.sh" "$@" </dev/tty
    fi
    exec bash "$path/install/all.sh" "$@"
}

main "$@"
