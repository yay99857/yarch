#!/usr/bin/env bash
# Shared helpers for install/all.sh and install/steps/*.sh. Source it, do not run it.
# Every function that changes the system goes through `run`, so YARCH_DRY_RUN=1 turns
# the whole installer into a printout.

: "${YARCH_DRY_RUN:=0}"
: "${YARCH_VERBOSE:=0}"

say()  { printf 'yarch: %s\n' "$*"; }
warn() { printf 'yarch: warning: %s\n' "$*" >&2; }
die()  { printf 'yarch: error: %s\n' "$*" >&2; exit 1; }

is_dry_run() { [[ $YARCH_DRY_RUN == 1 ]]; }

# run <cmd> [args...]: execute, or in dry-run print the shell-quoted command.
run() {
    if is_dry_run; then
        local quoted
        printf -v quoted '%q ' "$@"
        printf '[dry-run] %s\n' "${quoted% }"
    else
        "$@"
    fi
}

# as_root <cmd> [args...]: like run, through sudo unless already root.
as_root() {
    if [[ $EUID -eq 0 ]]; then run "$@"; else run sudo "$@"; fi
}

# write_file <path> <content>: create a user file (parent dirs too), dry-run aware.
write_file() {
    if is_dry_run; then
        printf '[dry-run] write %s: %s\n' "$1" "${2//$'\n'/\\n}"
        return 0
    fi
    mkdir -p "$(dirname "$1")"
    printf '%s' "$2" >"$1"
}

# root_write <path> <content>: write a system file through sudo, dry-run aware.
root_write() {
    if is_dry_run; then
        printf '[dry-run] sudo write %s: %s\n' "$1" "${2//$'\n'/\\n}"
        return 0
    fi
    if [[ $EUID -eq 0 ]]; then
        printf '%s' "$2" >"$1"
    else
        printf '%s' "$2" | sudo tee "$1" >/dev/null
    fi
}

# list_packages <file>: package names, comments and blank lines stripped.
list_packages() {
    local file=$1 line
    [[ -r $file ]] || die "package list not found: $file"
    while IFS= read -r line || [[ -n $line ]]; do
        line=${line%%#*}
        line=${line//[[:space:]]/}
        [[ -n $line ]] && printf '%s\n' "$line"
    done <"$file"
}

# missing_packages <pkg>...: print the ones pacman does not consider installed.
missing_packages() {
    (($#)) || return 0
    pacman -T "$@" || true
}

yarch_log() { printf '%s/yarch/install.log' "${XDG_STATE_HOME:-$HOME/.local/state}"; }

# run_logged <step-script>: run one step in a fresh strict bash, append its output to the
# install log between timestamped markers, show a one-line status, return its status.
# With YARCH_VERBOSE=1 or YARCH_DRY_RUN=1 the step output is also shown, indented.
run_logged() {
    local step=$1 name log rc start
    name=$(basename "$step" .sh)
    name=${name#[0-9][0-9]-}
    log=$(yarch_log)
    mkdir -p "$(dirname "$log")"
    start=$(date +%s)
    printf '==> %s start %s (%s)\n' "$(date '+%F %T')" "$name" "$step" >>"$log"

    local -a cmd=(bash -eEuo pipefail -c '
        trap '\''printf "yarch: error: %s:%s: %s\n" "${BASH_SOURCE[0]:-?}" "$LINENO" "$BASH_COMMAND" >&2'\'' ERR
        source "$1"
        source "$2"
    ' "yarch-$name" "${BASH_SOURCE[0]}" "$step")

    set +e
    if [[ $YARCH_VERBOSE == 1 ]] || is_dry_run; then
        printf '==> %s\n' "$name"
        "${cmd[@]}" 2>&1 | while IFS= read -r line; do
            printf '%s\n' "$line" >>"$log"
            printf '    %s\n' "$line"
        done
        rc=${PIPESTATUS[0]}
    else
        printf '  %-14s' "$name"
        "${cmd[@]}" >>"$log" 2>&1
        rc=$?
    fi
    set -e

    printf '==> %s end %s status=%s (%ss)\n' "$(date '+%F %T')" "$name" "$rc" "$(($(date +%s) - start))" >>"$log"
    if ((rc == 0)); then
        if [[ $YARCH_VERBOSE == 1 ]] || is_dry_run; then printf '    ok\n'; else printf 'ok\n'; fi
    else
        if [[ $YARCH_VERBOSE == 1 ]] || is_dry_run; then printf '    FAILED (%s)\n' "$rc"; else printf 'FAILED (%s)\n' "$rc"; fi
    fi
    return "$rc"
}
