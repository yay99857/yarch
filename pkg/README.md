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
| `yarch-system` | what makes a machine Yarch: `os-release` and `issue`, `yarch-snapshot` with its pacman hook, the short GRUB menu helper, zram swap |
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

The GitHub release tagged `repo` is the repository:

```ini
[yarch]
Server = https://github.com/yay99857/yarch/releases/download/repo
```

GitHub Actions is off while the account is locked for billing (`ci/README.md`), so it is
built and uploaded by hand after a change that touches packages:

```sh
pkg/build.sh --native --sign 83C629F64D4744670E9EF2B8F03D2C700080CEE1
gh release upload repo pkg/out/* --clobber
```

The ISO installer writes that section into `/etc/pacman.conf` of the installed system.
If the URL does not answer during the install (nothing published yet), it writes the
section commented out, because a dead repository makes every `pacman -Syu` fail.

## Signing

Every package and the database are signed with the key
`83C629F64D4744670E9EF2B8F03D2C700080CEE1`, "Yarch packages
<yay99857@users.noreply.github.com>". Its public half is committed in `pkg/yarch-keyring/`
(`yarch.gpg` plus the trust entry `yarch-trusted`), so `yarch-keyring` is part of every
build and installed systems verify the repository with `SigLevel = Required
DatabaseOptional`.

`yarch-keyring`'s install script imports the key with `pacman-key --populate yarch`; the
ISO installer calls the same thing explicitly and only writes `Required` when the key is
really in the target keyring. Otherwise it writes `Optional TrustAll` and says so, because
requiring a signature from a key the system does not have turns every `pacman -Syu` into
an "unknown key" error. `yarch update` refreshes `archlinux-keyring` and re-populates the
Yarch key before upgrading, which also repairs an install that missed the import.

The secret half never enters the repository. It lives in `~/.gnupg` of the machine that
builds and in the repository secret `YARCH_GPG_KEY`, which `packages.yml` imports when
Actions runs again. Build like this:

```sh
pkg/build.sh --native --sign 83C629F64D4744670E9EF2B8F03D2C700080CEE1
iso/build.sh --signed        # installed systems get yarch-keyring
```

Sign every published build: installed systems verify signatures now, so an unsigned
upload is rejected instead of silently trusted. A machine installed before signing keeps
`SigLevel = Optional TrustAll` until `sudo pacman -S yarch-keyring` and the `Required
DatabaseOptional` line are applied to its `[yarch]` section by hand.

### Moving an installed system to the new key

The key changed on 2026-12-01: the old key `036CEC09…` no longer signs anything. A system
that already trusts only the old key refuses the new `[yarch]` packages with "unknown key"
until it trusts the new one. Run this once, as root, on each such machine:

```sh
curl -fsSL https://raw.githubusercontent.com/yay99857/yarch/main/pkg/yarch-keyring/yarch.gpg -o /tmp/yarch.gpg
gpg --show-keys /tmp/yarch.gpg        # must show 83C629F64D4744670E9EF2B8F03D2C700080CEE1
sudo pacman-key --add /tmp/yarch.gpg
sudo pacman-key --lsign-key 83C629F64D4744670E9EF2B8F03D2C700080CEE1
sudo pacman -Syu
```

The old key can stay in the keyring; it is harmless. `sudo pacman-key --delete 036CEC09D750C983EBB3E86DCAD55DE399854860`
removes it.
