# Yarch installer

Installs Yarch on an existing Arch Linux system (x86_64), as your normal user.

## Run

```sh
curl -fsSL https://raw.githubusercontent.com/yay99857/yarch/main/install.sh | bash
```

`install.sh` installs git if needed, clones the repo to `~/.local/share/yarch` (or
fast-forwards it) and runs `install/all.sh`. From a checkout you can run that directly:

```sh
bash install/all.sh                   # uses the checkout it lives in as YARCH_PATH
YARCH_DRY_RUN=1 bash install/all.sh   # print every command, change nothing
```

Progress is one line per step; full output goes to
`${XDG_STATE_HOME:-~/.local/state}/yarch/install.log` with start/end timestamps.

## Environment

| Variable | Default | Effect |
|---|---|---|
| `YARCH_PATH` | `~/.local/share/yarch` | where the project checkout lives |
| `YARCH_REPO` | `https://github.com/yay99857/yarch.git` | repo cloned by `install.sh` |
| `YARCH_REF` | `main` | branch cloned/updated by `install.sh` |
| `YARCH_THEME` | `minimal` | initial theme, written only if `~/.config/yarch/theme` is absent |
| `YARCH_DOTFILES` | empty | git URL applied with `yarch dotfiles <url>` (chezmoi) |
| `YARCH_ARTCRAFT` | empty | optional ArtCraft apps to install: ids from `artcraft.apps` separated by commas, or `all` |
| `YARCH_DRY_RUN` | `0` | `1` prints what would be done and changes nothing |
| `YARCH_SKIP_AUR` | `0` | `1` skips yay and `aur.packages` |
| `YARCH_SKIP_DEV` | `0` | `1` skips `dev.packages` |
| `YARCH_WITH_QT` | `0` | `1` also installs `qt.packages` (Qt theming and native Wayland) |
| `YARCH_VERBOSE` | `0` | `1` also shows step output on the terminal |
| `YARCH_USER_ONLY` | `0` | `1` runs only the per-user steps (seed, dotfiles, agents, apply) and never calls sudo. Set by the ISO installer, which installs the packages and does the system side itself; also the way to set up a second user on a Yarch machine: `YARCH_USER_ONLY=1 bash /usr/share/yarch/install/all.sh` |

## Recommended apps

`apps.apps` is the catalogue behind the "Install apps" entry of the Yarch menu
(SUPER+ALT+Space), one app per line (`category | id | name | sources | actions |
description`). `yarch apps list` prints it and `yarch apps add <id>` installs one from a
terminal; nothing is installed by the installer itself. A source is an official repository
package (`repo:`), an AUR package (`aur:`, with yay bootstrapped when missing), an
ArtCraft release (`artcraft:`), or a GitHub release archive (`github:<owner>/<repo>`),
tried in that order. The GitHub source downloads the latest `*-linux-<arch>.tar.gz`, checks
the SHA-256 GitHub publishes for it, and runs the archive's `install.sh --no-autostart` as
the user. The ArtCraft apps themselves are in `artcraft.apps`; the menu recommends only the
launcher.

One app gets a per-user tweak: installing **Brave** writes `~/.config/brave-flags.conf`
with `--ozone-platform=x11`. Its GPU process crashes on native Wayland with Mesa 26 on
Polaris cards; XWayland keeps hardware compositing and video decode working. An existing
file is never overwritten, so rerun `yarch apps add brave` after updating to create it.

## Optional ArtCraft apps

`artcraft.apps` is the catalogue of the ArtCraft creative apps (`id | GitHub repository |
description`). They are not in any pacman repository: `yarch artcraft add <app>` downloads the
Arch package from the app's latest GitHub release, checks its SHA-256 against the digest
GitHub publishes for that file, and installs it with `pacman -U`. The upstream `.sig` files are
not verified (their key is not shipped here), so the trust is in GitHub and the publisher's
account. `steps/65-artcraft.sh` does this for the ids in `YARCH_ARTCRAFT`; a failure there is
a warning, never a failed install. `steps/75-agents.sh` then runs `yarch agents`, which writes
the Claude Code skills from `agents/claude/skills/` and registers one MCP server per installed
app (see `docs/ARCHITECTURE.md`).

## Package lists

`packages/*.packages`: one name per line, `#` comments. `base` is the desktop, `dev`
the developer toolkit, `qt` optional Qt/KDE pieces, `aur` AUR-only packages. Only
official-repo names go in `base`, `dev` and `qt`, and every `base` entry needs a reason
that holds for nearly every user.

## Adding a step

Create `steps/NN-name.sh`; steps run in `NN` order. A step is sourced into a fresh
`bash -eEuo pipefail` with `helpers/common.sh` already loaded, so it can use `say`,
`warn`, `die`, `run`, `as_root`, `write_file`, `root_write`, `list_packages` and
`missing_packages`. Rules:

- No questions: read input from environment variables with defaults.
- Idempotent: check first, act only on what is missing, say what was kept.
- Every change goes through `run`/`as_root`/`write_file`/`root_write` so dry-run holds.
- `sudo` only through `as_root`, and only for pacman and systemctl (plus the greetd
  config file in `50-services.sh`).
- `exit 0` ends the step early as a success; any failing command fails it.

## Rerunning

Always safe. Packages already installed are skipped, files already in `~/.config` are
never overwritten, existing services, login manager and login shell are left alone.
After a failure, read the log, fix the cause and run the same command again.
