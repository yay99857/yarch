#!/usr/bin/env bash
# Replaces releng's /root/.automated_script.sh, which root's ~/.zlogin runs on every login.
# Keeps releng's behaviour (run a script given as script=<path|url> on the kernel command
# line) and then starts the Yarch installer, on tty1 only and once per boot.
# Boot with yarch.noinstall on the kernel command line to get a plain root shell.

script_cmdline() {
    local param
    for param in $(</proc/cmdline); do
        case "${param}" in
            script=*)
                echo "${param#*=}"
                return 0
                ;;
        esac
    done
}

automated_script() {
    local script rt
    script="$(script_cmdline)"
    if [[ -n "${script}" && ! -x /tmp/startup_script ]]; then
        if [[ "${script}" =~ ^((http|https|ftp|tftp)://) ]]; then
            printf '%s: downloading %s\n' "$0" "${script}"
            systemd-run --pty --quiet -p Wants=network-online.target -p After=network-online.target \
                curl "${script}" --location --retry-connrefused --retry 10 --fail -s -o /tmp/startup_script
            rt=$?
        else
            cp "${script}" /tmp/startup_script
            rt=$?
        fi
        if [[ ${rt} -eq 0 ]]; then
            chmod +x /tmp/startup_script
            printf '%s: executing automated script\n' "$0"
            /tmp/startup_script
        fi
    fi
}

yarch_installer() {
    grep -qw 'yarch.noinstall' /proc/cmdline && return 0
    [[ -e /tmp/yarch-install.started ]] && return 0
    touch /tmp/yarch-install.started
    /usr/local/bin/yarch-install || true
    printf '\nYou are in the live root shell. Run yarch-install to start the installer again.\n'
}

if [[ $(tty) == "/dev/tty1" ]]; then
    automated_script
    yarch_installer
fi
