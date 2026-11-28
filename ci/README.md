# Continuous integration

GitHub Actions does not run for this repository: the account is locked for billing, so
every push used to create a `smoke` and a `packages` run that failed after three seconds
with "The job was not started because your account is locked due to a billing issue."
While that is the case, nothing runs on push, and the checks are run by hand.

The workflow files are kept in `github-workflows/` (not in `.github/workflows/`, where
GitHub would pick them up) so the configuration is not lost. When the account is unlocked:

```sh
mkdir -p .github/workflows
git mv ci/github-workflows/*.yml .github/workflows/
git commit -m "Re-enable GitHub Actions"
```

## What each job did, and how to run it locally

| Workflow | Trigger | Local equivalent |
|---|---|---|
| `smoke.yml` | push, pull request | `./test/smoke.sh` |
| `registry.yml` | pull request touching `registry/**` | `python3 registry/validate.py registry/registry.json --online --base <old copy>` |
| `packages.yml` | push to `main` | `pkg/build.sh --native` (or in a container), then publish by hand — see `pkg/README.md` |
| `iso.yml` | `v*` tags, manual | `iso/build.sh` followed by the release checklist in `iso/README.md` |

`test/smoke.sh` is the gate that matters for a normal change: it runs the CLI in a
throwaway home, applies every theme, enables every plugin, checks the generated waybar and
Hyprland configuration, and exercises the installer dry run. Run it before every push.

The package repository is published by hand while Actions is off:

```sh
pkg/build.sh --native --sign <fingerprint>   # result in pkg/out/
gh release upload repo pkg/out/* --clobber
```

Signing needs the secret key in the local GPG keyring; on a machine that does not have it,
build unsigned (`pkg/build.sh --native`) and keep `SigLevel = Optional TrustAll` in the
`[yarch]` section, as `pkg/README.md` explains.
