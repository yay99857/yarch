# Yarch maintainer

A DeepSeek Harness bundle for the people who maintain the yarch distribution. It turns
the repository's conventions into agent tools: inspect a checkout, run the checks that
matter before a commit, validate or scaffold a plugin or theme, and read the playbook.

It has two halves: five tools for chat and one dashboard page in
**Settings → Yarch** (account menu → Settings). It is maintainer tooling, not part of the
distro. The source lives in `tooling/` so it is never shipped by the `yarch` package,
the ISO or the pacman repository.

## Tools

| Tool | What it does |
|---|---|
| `yarch_status` | Version, branch, HEAD, dirty files, ahead/behind, recent commits, counts of plugins/themes/migrations/registry entries, available build tooling and the newest ISO/package artifacts. Read-only. |
| `yarch_check` | Offline checks: Python and bash syntax, plugin manifests, theme manifests, migrations, the version file and the registry schema; optionally `test/smoke.sh`, `test/installer-dry-run.sh`, or everything. |
| `yarch_validate_plugin` | Validate one plugin directory, including `[[waybar]]` modules and their anchors, before merging or submitting it to the registry. |
| `yarch_scaffold` | Create a built-in plugin (`plugins/<name>`) or theme (`themes/<name>`) with the right files and permissions. Refuses to overwrite unless `force: true`; `dry_run: true` prints the plan. |
| `yarch_guide` | Read the playbook section for overview, checks, plugins, themes, packages/ISO, or release. |

## Dashboard

Open the account menu at the sidebar foot → **Settings** → **Yarch**. The page is available
with or without an open chat session and shows:

- the checkout (version, branch, HEAD, upstream divergence, working tree);
- counts of built-in plugins, themes, migrations and registry entries;
- build readiness (native/container packages, ISO build and test, shellcheck);
- the newest ISO and package artifacts, the last commits and changed files;
- the checks: **Quick checks** and **All checks** run the same scopes as `yarch_check` and
  render each check with its result, duration and failure excerpt.

The page reads two Host routes registered by this bundle:

| Route | Body | Answer |
|---|---|---|
| `POST /api/yarch/status` | `{}` | the structured checkout status |
| `POST /api/yarch/check` | `{"scope": "quick"}` | the same report the tool returns |

Both routes accept only a same-origin `POST` from a page this server serves and write
nothing. They add no rows to a chat log, so the dashboard does not need a session command.
The page is Web-only: a deployment without the `webServer` service still gets the chat
tools, but the Settings page reports that its data route is unavailable.

## Install

The bundle is an ordinary local package directory. In the DSH Web GUI open
**Plugins** → **Add plugin**, or install it from the plugin manager with the absolute path
of this directory. Installation links the checkout, so edits here are live after the
plugin reloads.

The tools find the checkout by walking up from the current working directory. Set
`YARCH_REPO=/path/to/yarch`, or pass `repo` to a tool, to manage a different checkout.

## Standalone checks

`scripts/yarch_check.py` is also useful without DSH:

```sh
python3 tooling/dsh-yarch-maintainer/scripts/yarch_check.py --scope quick
python3 tooling/dsh-yarch-maintainer/scripts/yarch_check.py --scope all --json
python3 tooling/dsh-yarch-maintainer/scripts/yarch_check.py --plugin plugins/weather
```

Exit status is 0 when every check passed, 1 otherwise. It reads files and runs `bash -n`
and the repository's test scripts; it never runs plugin code and never writes.

## Limits

- The dashboard is read-only and Web-only. It does not build packages or ISOs;
  `yarch_status` and the page report whether podman, docker, makepkg, mkarchiso and QEMU
  are available, and the playbook gives the build commands.
- The registry check is offline by default. `--online` (or `online: true`) fetches pinned
  commits and needs the network.
- Scaffolding writes only into the project layer. It does not enable the plugin or switch
  the theme on the running desktop.
