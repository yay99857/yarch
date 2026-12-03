#!/usr/bin/env bash
# Update stock v0.1.0 seed files (hyprlock, starship, fish, fastfetch) so existing installs
# pick up themed hyprlock/starship and the new fastfetch logo. Any file the user edited is
# left untouched.
set -euo pipefail

cfg=${XDG_CONFIG_HOME:-$HOME/.config}
src=${YARCH_PATH:?}/config

upgrade_stock() {
    local rel=$1 stock_sha=$2
    local dst=$cfg/$rel
    local new=$src/$rel
    [[ -f $dst && -f $new ]] || return 0
    local cur_sha new_sha
    cur_sha=$(sha256sum "$dst" | awk '{print $1}')
    new_sha=$(sha256sum "$new" | awk '{print $1}')
    if [[ $cur_sha == "$new_sha" ]]; then
        return 0
    fi
    if [[ $cur_sha == "$stock_sha" ]]; then
        cp -P "$new" "$dst"
        printf 'yarch: migrated %s\n' "$dst"
    else
        printf 'yarch: kept customized %s (compare with %s if you want the v0.2.0 update)\n' "$dst" "$new"
    fi
}

upgrade_stock "hypr/hyprlock.conf"      "3350636b72460a0b4fd1dc170f573c048611707bf72c5acf19e5717b64f8b372"
upgrade_stock "starship.toml"           "271d66946f8adf8c9c6b74eadc6ab7d3a011c965fb139671c99b80a6c9f94cb2"
upgrade_stock "fish/config.fish"        "16c541f3f52eb7fae060c66ade8444420ef2d421ef3f5e624748bb3947078d17"
upgrade_stock "fastfetch/logo.txt"      "e5c058c65c54384a1c1871e805c777a0c2d4204e945a431dd451cbf8a208920f"
upgrade_stock "fastfetch/config.jsonc"  "6ec485c6ac8f0d9e8c01e94282379cd393b3457ec1c20411eca0d23bc9109627"
