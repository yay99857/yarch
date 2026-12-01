---
name: yarch-dev
description: Develop, test, and validate Yarch plugins, themes, and desktop configurations using `yarch dev` sandbox mode without affecting the live desktop session.
---

# Yarch Development (`yarch-dev`)

Use this skill when creating or modifying Yarch plugins, themes, or core CLI/desktop configs.

## 1. Isolated Sandbox Testing (`yarch dev`)

Always test changes in an isolated sandbox before touching the live desktop:

```sh
# Test apply with a copy of ~/.config/yarch (never reloads live bars/hyprland)
yarch dev

# Test from a clean config
yarch dev --clean

# Keep the temporary directory to inspect generated state files
yarch dev --keep

# Use a fixed sandbox directory
yarch dev --dir /tmp/yarch-sandbox apply

# Run any yarch subcommand inside the sandbox
yarch dev doctor
yarch dev theme set retro-95
```

Environment variables supported by `yarch` directly:
- `YARCH_CONFIG_DIR`: overrides `XDG_CONFIG_HOME` for `~/.config/yarch` and app overrides.
- `YARCH_STATE_DIR`: overrides `XDG_STATE_HOME/yarch` for generated desktop configs.
- `YARCH_PATH`: points to a local checkout (e.g. `/home/yay/www/yarch`).

## 2. Creating a Plugin

1. Scaffold a new plugin:
   ```sh
   yarch plugin new <name> --bar main --slot right --description "..."
   ```
   Plugins live in `~/.config/yarch/plugins/<name>/` (user) or `plugins/<name>/` (project).

2. Structure of `plugin.toml`:
   - Metadata: `name`, `description`, `packages` (optional Arch packages).
   - Waybar modules/styles: `waybar/` fragments (`config.jsonc`, `style.css`) and slot placement (`left`, `center`, `right`).
   - Hyprland rules/binds: `hypr/` Lua fragments.

3. Test the plugin in sandbox:
   ```sh
   yarch dev --keep plugin add <name>
   yarch dev --dir /tmp/yarch-sandbox doctor
   ```

## 3. Creating a Theme

1. Themes live in `~/.config/yarch/themes/<name>/` (user) or `themes/<name>/` (project).
2. A theme directory contains:
   - `theme.toml`: defines `base` (optional, e.g. `"retro"`) and the required color keys (`bg`, `bg_alt`, `view`, `border`, `text`, `text_dim`, `text_faint`, `text_bright`, etc.).
   - `wallpapers/`: image files for `yarch wallpaper`.
3. Test the theme in sandbox:
   ```sh
   yarch dev --keep theme set <name>
   ```

## 4. Verification

Before finishing any change to `bin/yarch` or `bin/yarch_cli/`:
```sh
bash test/smoke.sh
```
