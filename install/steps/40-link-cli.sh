# Put the CLI on PATH: ~/.local/bin/yarch -> $YARCH_PATH/bin/yarch.

bindir=$HOME/.local/bin
link=$bindir/yarch
target=$YARCH_PATH/bin/yarch

# Installed as a package, the CLI is already on PATH as /usr/bin/yarch.
if [[ $(readlink -f "$(command -v yarch 2>/dev/null || true)" 2>/dev/null) == "$(readlink -f "$target")" && ! -e $link ]]; then
    say "yarch is already on PATH ($(command -v yarch))"
    exit 0
fi

[[ -d $bindir ]] || run mkdir -p "$bindir"

if [[ -L $link && $(readlink "$link") == "$target" ]]; then
    say "$link already points to $target"
else
    if [[ -e $link && ! -L $link ]]; then
        backup="$link.bak-$(date +%Y%m%d%H%M%S)"
        warn "$link is a regular file: moving it to $backup"
        run mv "$link" "$backup"
    fi
    run ln -sfn "$target" "$link"
fi

case ":$PATH:" in
    *":$bindir:"*) ;;
    *) say "note: $bindir is not on PATH in this shell (fish adds it by default; log in again)" ;;
esac
