# Seed the user layer: copy $YARCH_PATH/config/** into ~/.config/** where the
# destination does not exist yet. Never overwrites: what is there belongs to the user.

src=$YARCH_PATH/config
dst=${XDG_CONFIG_HOME:-$HOME/.config}
theme=${YARCH_THEME:-minimal}

# The theme and plugin choices first, so YARCH_THEME wins over any seeded file.
if [[ -e $dst/yarch/theme ]]; then
    say "keeping $dst/yarch/theme ($(<"$dst/yarch/theme"))"
else
    [[ -d $YARCH_PATH/themes/$theme ]] || warn "theme '$theme' is not a built-in theme"
    write_file "$dst/yarch/theme" "$theme"$'\n'
fi

if [[ -e $dst/yarch/plugins.txt ]]; then
    say "keeping $dst/yarch/plugins.txt"
else
    write_file "$dst/yarch/plugins.txt" $'weather\nclipboard\n'
fi

copied=0 kept=0
if [[ -d $src ]]; then
    while IFS= read -r -d '' file; do
        target=$dst/${file#"$src"/}
        if [[ -e $target || -L $target ]]; then
            kept=$((kept + 1))
            continue
        fi
        run mkdir -p "$(dirname "$target")"
        run cp -P "$file" "$target"
        copied=$((copied + 1))
    done < <(find "$src" \( -type f -o -type l \) -print0 | sort -z)
fi
say "seeded $copied file(s), kept $kept existing"
