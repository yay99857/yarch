# Personal dotfiles: applied with chezmoi through the CLI when YARCH_DOTFILES is set.

if [[ -z ${YARCH_DOTFILES:-} ]]; then
    say "no YARCH_DOTFILES set: add your own later with 'yarch dotfiles <git-url>'"
    exit 0
fi

run "$YARCH_PATH/bin/yarch" dotfiles "$YARCH_DOTFILES"
