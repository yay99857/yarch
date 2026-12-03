# Your fish config, seeded by Yarch and never overwritten. Everything here is guarded, so it
# keeps working if you remove one of the tools.
set -g fish_greeting
fish_add_path ~/.local/bin ~/.cargo/bin ~/go/bin

if command -q nvim
    set -gx EDITOR nvim
    set -gx VISUAL nvim
end
if command -q bat
    set -gx MANPAGER "sh -c 'col -bx | bat -l man -p'"
    set -gx BAT_THEME base16
end

if status is-interactive
    if not set -q STARSHIP_CONFIG; and test -f ~/.local/state/yarch/starship.toml
        set -gx STARSHIP_CONFIG ~/.local/state/yarch/starship.toml
    end
    command -q starship; and starship init fish | source
    command -q zoxide;   and zoxide init fish | source
    command -q direnv;   and direnv hook fish | source
    command -q mise;     and mise activate fish | source
    command -q fzf;      and fzf --fish | source

    if command -q eza
        alias ls 'eza --group-directories-first --icons=auto'
        alias ll 'eza -l --git --group-directories-first --icons=auto'
        alias la 'eza -la --git --group-directories-first --icons=auto'
        alias lt 'eza -T --level=2 --icons=auto'
    end
    command -q bat;     and alias cat 'bat -p'
    command -q lazygit; and alias lg lazygit
    command -q nvim;    and alias v nvim
    abbr -a g git
    abbr -a gs 'git status -sb'
    abbr -a gc 'git commit'
    abbr -a gp 'git push'
    command -q docker; and abbr -a dc 'docker compose'
end
