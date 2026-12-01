#!/usr/bin/env bash
# Smoke test: run the CLI against this checkout in a throwaway home. Touches nothing outside
# a temp dir and never talks to a running desktop. Usage: test/smoke.sh
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
home=$(mktemp -d)
trap 'rm -rf "$home"' EXIT
mkdir -p "$home/.config/yarch" "$home/.config/hypr"
cp "$root/config/hypr/hyprland.lua" "$home/.config/hypr/"
printf 'weather\nclipboard\n' > "$home/.config/yarch/plugins.txt"

yarch() {
    env -u WAYLAND_DISPLAY -u HYPRLAND_INSTANCE_SIGNATURE \
        HOME="$home" YARCH_PATH="$root" XDG_CONFIG_HOME="$home/.config" \
        XDG_STATE_HOME="$home/.local/state" XDG_DATA_HOME="$home/.local/share" \
        XDG_CACHE_HOME="$home/.cache" "${YARCH_BIN:-$root/bin/yarch}" "$@"
}

python3 -m py_compile "$root/bin/yarch"
find "$root" -name '*.sh' -not -path '*/vendor/*' -not -path '*/iso/out/*' -not -path '*/pkg/out/*' -print0 | xargs -0 -n1 bash -n
bash -n "$root/iso/profile/airootfs/usr/local/bin/yarch-install"
bash -n "$root/pkg/yarch-system/files/yarch-snapshot"
bash -n "$root/pkg/yarch-system/files/grub-single-entry"
bash -n "$root/pkg/yarch-keyring/yarch-keyring.install"
bash -n "$root/pkg/yarch-system/yarch-system.install"
yarch version
for theme in $(yarch theme list | awk '{print $2}'); do
    echo "$theme" > "$home/.config/yarch/theme"
    yarch apply --no-reload > /dev/null
    yarch doctor > /dev/null || { echo "doctor failed for theme $theme"; yarch doctor; exit 1; }
    python3 -c 'import json,sys; json.load(open(sys.argv[1]))' "$home/.local/state/yarch/theme.json"
    # every generated bar config must be valid JSON once the header comment is dropped
    for f in "$home"/.local/state/yarch/waybar/*.jsonc; do tail -n +2 "$f" | python3 -c 'import json,sys; json.load(sys.stdin)'; done
done
for plugin in $(yarch plugin list | awk '{print $2}'); do
    grep -qx "$plugin" "$home/.config/yarch/plugins.txt" || yarch plugin add "$plugin" --no-reload > /dev/null
done
yarch doctor > /dev/null || { echo "doctor failed with every plugin enabled"; yarch doctor; exit 1; }
# doctor finds an undefined name without running it (the bug that once broke login)
rm -rf "$home/broken" && mkdir -p "$home/broken" && cp -r "$root/bin" "$home/broken/"
printf '\ndef _probe():\n    return in_session()\n' >> "$home/broken/bin/yarch_cli/themes.py"
if YARCH_BIN="$home/broken/bin/yarch" yarch doctor > "$home/doctor.out" 2>&1; then echo "doctor missed an undefined name"; exit 1; fi
grep -q "'in_session', which is not defined" "$home/doctor.out"
# a failing login step is logged, and doctor reports it
( export HOME="$home" YARCH_PATH="$root" XDG_CONFIG_HOME="$home/.config" XDG_STATE_HOME="$home/.local/state" \
    XDG_DATA_HOME="$home/.local/share" XDG_CACHE_HOME="$home/.cache"
  python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); from yarch_cli.apply import logged; logged("probe", lambda: 1 / 0)' "$root/bin" )
grep -q 'ZeroDivisionError' "$home/.local/state/yarch/session.log"
if yarch doctor > /dev/null 2>&1; then echo "doctor ignored a failed login step"; exit 1; fi
rm -f "$home/.local/state/yarch/session.log"
yarch migrate --seed
[ -z "$(yarch migrate --pending)" ]
if command -v Hyprland > /dev/null; then
    mkdir -p "$home/run" && chmod 700 "$home/run"
    HOME="$home" YARCH_PATH="$root" XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-$home/run}" \
        Hyprland --verify-config -c "$home/.config/hypr/hyprland.lua" 2>&1 | grep -q 'config ok' \
        || { echo "Hyprland rejected the default config"; exit 1; }
fi
# optional apps and agents: the catalogue parses, and `agents` writes the yarch skill
# (and nothing ArtCraft-related when no app is installed) without touching the real home
[ "$(yarch artcraft list | wc -l)" -ge 10 ]
if yarch artcraft add no-such-app 2> /dev/null; then echo "artcraft accepted an unknown app"; exit 1; fi
# the recommended-apps catalogue: every category is there and every advertised app parses
yarch apps list | grep -q '^Creative:' || { echo "apps list has no Creative category"; exit 1; }
for app in ArtCraft Launcher OpenCode Antigravity Discord Docker Spotify Brave \
    'Visual Studio Code' Blender; do
    yarch apps list | grep -qF "$app" || { echo "apps list is missing: $app"; exit 1; }
done
if yarch apps add no-such-app 2> /dev/null; then echo "apps accepted an unknown app"; exit 1; fi
env -u CLAUDE_CONFIG_DIR PATH="/usr/bin:/bin" HOME="$home" YARCH_PATH="$root" "$root/bin/yarch" agents > /dev/null
[ -f "$home/.claude/skills/yarch/SKILL.md" ]
bash "$root/iso/profile/airootfs/usr/local/bin/yarch-install" --list-packages | grep -qx 'yarch-desktop' \
    || { echo "yarch-install --list-packages missing yarch-desktop"; exit 1; }
# the ISO installer: every disk mode and boot loader against a fake machine (no root, no
# real disk), and a real dry run over this machine's own disks when there are any
if ! bash "$root/test/installer-dry-run.sh" > "$home/installer.log" 2>&1; then
    echo "installer dry runs failed"; tail -20 "$home/installer.log"; exit 1
fi
if command -v lsblk > /dev/null; then
    disk=$(lsblk -dpbno NAME,SIZE 2> /dev/null | awk '$2 >= 17179869184 {print $1; exit}')
else
    disk=""
fi
if [ -n "$disk" ]; then
    conf=$home/yarch.conf
    printf 'KEYMAP=us\nTIMEZONE=UTC\nHOSTNAME=box\nUSERNAME=alice\nPASSWORD=pw\nENCRYPT=no\nLOCALE=pt_BR\nDOTFILES=\nAUTO_ERASE=yes\nMODE=erase\nDISK=%s\nBOOTLOADER=systemd-boot\n' \
        "$disk" > "$conf"
    YARCH_CONF="$conf" YARCH_FIRMWARE=uefi bash "$root/iso/profile/airootfs/usr/local/bin/yarch-install" --dry-run \
        < /dev/null > "$home/dry-run.log" 2>&1 || { echo "yarch-install dry run failed"; tail -5 "$home/dry-run.log"; exit 1; }
    grep -q 'yarch-snapshot create' "$home/dry-run.log" || { echo "yarch-install dry run did not take the first snapshot"; exit 1; }
    # BIOS + encryption + NVIDIA takes the other branches (BOOTLOADER appears twice: the
    # last line wins, which is the GRUB one).
    printf 'LUKS_PASSWORD=pw\nBOOTLOADER=grub\n' >> "$conf" && sed -i 's/^ENCRYPT=no/ENCRYPT=yes/' "$conf"
    YARCH_CONF="$conf" YARCH_FIRMWARE=bios YARCH_GPU="intel nvidia" bash "$root/iso/profile/airootfs/usr/local/bin/yarch-install" --dry-run \
        < /dev/null > "$home/dry-run.log" 2>&1 || { echo "yarch-install dry run (bios) failed"; tail -5 "$home/dry-run.log"; exit 1; }
    grep -q 'pacstrap .* grub .*nvidia-open' "$home/dry-run.log" || { echo "yarch-install dry run (bios) installs the wrong packages"; exit 1; }
fi
echo "smoke test passed"
