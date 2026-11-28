# Yarch plugin registry

The registry is an index of third-party plugins. It does not contain plugin code:
each entry points at a git repository and pins one reviewed commit. `yarch plugin add <id>`
clones that repository and installs exactly that commit into `$YARCH_PATH/vendor/<name>`.

Built-in plugins (`plugins/`) live in this repository and are not listed here.

## Files

| File | Purpose |
|---|---|
| `registry.json` | the index: `schema`, `plugins` (entries), `retired` (ids that may never be reused) |
| `validate.py` | standard-library validator, also used by CI; `--self-test` checks the validator itself |
| `README.md` | this guide |

## Entry format

```json
{
  "id": "owner.name",
  "name": "name",
  "repo": "https://example.com/owner/yarch-name",
  "commit": "0123456789abcdef0123456789abcdef01234567",
  "description": "One line shown by `yarch plugin list`",
  "tags": ["bar"],
  "added": "2026-11-01"
}
```

- `id`: `<owner>.<name>`, lowercase. `owner` is `[a-z0-9][a-z0-9-]*`. The part after the dot
  must equal `name`.
- `name`: the plugin directory name, `[a-z0-9][a-z0-9_-]*`. Unique across the registry.
- `repo`: an `https://` URL without credentials.
- `commit`: the full 40-character lowercase SHA of the reviewed commit. Branches and tags
  are not accepted: they can move after review.
- `description`: one line, at most 200 characters.
- `tags`: up to 10 lowercase words, for example `bar`, `widget`, `hyprland`.
- `added`: the date the entry was accepted, `YYYY-MM-DD`.

The top level has exactly three keys. `plugins` is sorted by `id`. An `id` appears at most once
and never in `retired`.

## Submitting a plugin

1. Make sure the plugin follows [docs/plugins.md](../docs/plugins.md): a `plugin.toml` at the
   repository root, and no `sudo`, no download-and-run, no hard-coded personal paths.
2. Pick the commit you want reviewed and copy its full SHA (`git rev-parse HEAD`).
3. Open a pull request that adds exactly one entry to `plugins` in `registry/registry.json`,
   keeping the list sorted by `id`.
4. Run `python3 registry/validate.py registry/registry.json` locally. Run
   `python3 registry/validate.py registry/registry.json --online --base <old copy>` to fetch
   your commit and check it the way the workflow in `ci/github-workflows/registry.yml` does.

A reviewer reads the code at the pinned commit before merging. Anything that changes the
code means a new pull request with a new SHA; the old commit stays pinned until then.

## What the registry workflow checks

`ci/github-workflows/registry.yml` is kept out of `.github/workflows/` because Actions is
off for this account (`ci/README.md`); it runs on pull requests that touch `registry/**`
once it is moved back. Run the same commands locally:

1. `validate.py --self-test`: the validator checks its own rules against known good and bad input.
2. `validate.py registry/registry.json`: schema, required fields, formats, uniqueness, sorting,
   and retired ids.
3. `validate.py --online --base <base branch copy>`: for each new or changed entry, shallow-fetch
   the pinned commit into a temporary directory and check that:
   - `plugin.toml` exists at the root and parses;
   - every `bin` entry is a file in `bin/`;
   - every `[[waybar]]` module is defined in `waybar.jsonc`;
   - the lint, which only warns, lists patterns such as `curl ... | sh`, `sudo`,
     `rm -rf /` and base64-decoded execution.

CI never runs plugin code. Files are read and grepped as data, and the checkout is discarded.
Lint warnings do not fail the check; a human reviewer decides what they mean.

## Trust model

Plugins run arbitrary code as the user. A plugin can read and change anything the user can,
and that is the whole point of a plugin system: there is no sandbox.

- The registry pins a reviewed commit. `yarch plugin add <id>` installs exactly that commit,
  and a later change in the plugin's repository does not reach the user until a pull request
  here updates the pin.
- The review is a reading of the code by a maintainer. It is not an audit and it does not
  cover the plugin's future history, its dependencies, or the packages it lists.
- A URL install (`yarch plugin add <git-url>`) is unreviewed. It installs whatever the URL
  points at, at whatever commit its default branch has. Use it only for code you have read
  yourself.

## Retiring a plugin

Retire a plugin when its repository is abandoned, when it is found to be malicious, or when its
owner asks. In one pull request:

1. Remove its entry from `plugins`.
2. Add its `id` to `retired`.

An id in `retired` may never be used again, by anyone, so that nobody can take over a name that
users may still have installed. Keep the list sorted. A retirement that is a security response
should land as soon as the problem is confirmed, with a note in the pull request.
