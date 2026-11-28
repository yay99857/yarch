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
        XDG_CACHE_HOME="$home/.cache" "$root/bin/yarch" "$@"
}

python3 -m py_compile "$root/bin/yarch"
find "$root" -name '*.sh' -not -path '*/vendor/*' -print0 | xargs -0 -n1 bash -n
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
yarch migrate --seed
[ -z "$(yarch migrate --pending)" ]
if command -v Hyprland > /dev/null; then
    HOME="$home" YARCH_PATH="$root" Hyprland --verify-config -c "$home/.config/hypr/hyprland.lua" 2>&1 | grep -q 'config ok' \
        || { echo "Hyprland rejected the default config"; exit 1; }
fi
echo "smoke test passed"
