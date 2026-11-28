# Yarch packages

Yarch is delivered as pacman packages from its own repository, `[yarch]`. The ISO
installs from them, and an installed system updates them with `pacman -Syu` (or
`yarch update`, which does that and then migrates and re-applies the desktop).

| Package | What it is |
|---|---|
| `yarch` | the project layer in `/usr/share/yarch` (CLI, defaults, themes, plugins, per-user setup) and `/usr/bin/yarch` |
| `yarch-desktop` | meta package: `yarch` plus everything in `install/packages/base.packages` and the cursor theme |
| `yarch-dev` | meta package: `install/packages/dev.packages` |
| `yarch-qt` | meta package: `install/packages/qt.packages` (optional) |
| `yarch-system` | what makes a machine Yarch: `os-release` and `issue`, `yarch-snapshot` with its pacman hook, zram swap |
| `bibata-modern-classic` | the cursor theme the defaults name, repackaged from upstream (`provides=bibata-cursor-theme`) |
| `yarch-keyring` | the repository's signing key; only built once a key exists (below) |

The meta packages read the lists in `install/packages/`, so those files stay the one
place where a package is added, with its reason.

`yarch-system` is only installed by the ISO. `install.sh` on somebody's existing Arch
system never pulls it in: it would rename their distribution.

## Build

```sh
pkg/build.sh                 # in a container (podman or docker); result in pkg/out/
pkg/build.sh --native        # on Arch, without a container
```

`pkg/out/` is a complete repository (`yarch.db` plus the packages). To try it:

```ini
# /etc/pacman.conf
[yarch]
SigLevel = Optional TrustAll
Server = file:///path/to/yarch/pkg/out
```

The version is the `version` file plus the commit count (`0.1.0.r42`), so every commit on
main is an upgrade for installed systems.

## Publishing

`.github/workflows/packages.yml` builds the repository on every push to main and uploads
it to the GitHub release tagged `repo`. That release is the repository:

```ini
[yarch]
Server = https://github.com/yay99857/yarch/releases/download/repo
```

The ISO installer writes that section into `/etc/pacman.conf` of the installed system.
If the URL does not answer during the install (nothing published yet), it writes the
section commented out, because a dead repository makes every `pacman -Syu` fail.

## Signing

Unsigned is the starting point: installed systems then use `SigLevel = Optional TrustAll`
for `[yarch]`, which means the repository is trusted as far as HTTPS and GitHub are.
To sign it:

1. Create a key that only signs packages, and keep its secret half out of the repository:
   `gpg --quick-generate-key "Yarch packages <you@example.org>" ed25519 sign never`
2. Export the public half into the keyring package and commit both files:
   ```sh
   gpg --export <fingerprint> > pkg/yarch-keyring/yarch.gpg
   echo "<fingerprint>:4:" > pkg/yarch-keyring/yarch-trusted
   ```
3. Add the secret key as the repository secret `YARCH_GPG_KEY`
   (`gpg --export-secret-keys --armor <fingerprint>`). The workflow then signs every
   package and the database, and builds `yarch-keyring`.
4. Build ISOs with `iso/build.sh --signed`: installed systems get `yarch-keyring` and
   `SigLevel = Required DatabaseOptional`.

Machines installed before that keep working unsigned until their `[yarch]` section is
changed by hand: `sudo pacman -S yarch-keyring`, then set the `SigLevel` above.
