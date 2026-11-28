# Plugins

A plugin is a directory that adds an optional feature to the desktop: a topbar module, a
widget on the desktop bar, a Hyprland bind or window rule, a command on `PATH`. The base
system stays small, and everything that not every user needs belongs in a plugin.

Yarch reads plugins from three places, in this order:

| Location | Owner | Used for |
|---|---|---|
| `~/.config/yarch/plugins/<name>/` | the user | the user's own plugins; wins over a built-in of the same name |
| `$YARCH_PATH/plugins/<name>/` (default `~/.local/share/yarch/plugins/<name>/`) | the project | the built-in plugins |
| `$YARCH_PATH/vendor/<name>/` | cloned by Yarch | plugins installed from a URL or from the registry |

`yarch plugin list` shows what is available and what is enabled. Enabled plugins are listed,
one per line, in `~/.config/yarch/plugins.txt`:

```
clipboard
weather
agent-usage https://example.com/someone/yarch-agent-usage.git
```

The order of that file is the order of the modules in the bar.

## Anatomy of a plugin

```
<name>/
  plugin.toml     required: what the plugin is and what it needs
  waybar.jsonc    module definitions, as { "custom/<name>": { ... } }; needed if plugin.toml has [[waybar]]
  waybar.css      styles for those modules, imported into the bars the plugin appears in
  bin/            scripts; the ones listed in `bin` are put on PATH
  hypr.lua        optional: binds, window rules and exec, using the same hl.* API as hyprland.lua
```

`<name>` is the directory name: lowercase letters, digits, `-` and `_`. A plugin that
only adds keybindings needs little more than `plugin.toml` and `hypr.lua`; the built-in
`clipboard` plugin also ships its `bin/clip-menu` script.

## plugin.toml reference

```toml
description = "Weather from wttr.in on the desktop bar"  # one line, shown in `yarch plugin list`
packages    = ["curl", "jq"]                           # optional: repo or AUR packages
bin         = ["my-script"]                           # optional: files in bin/ exposed on PATH

[[waybar]]                    # one table per module; repeat the table for more modules
bar    = "main"               # "main", "desktop", or the name of another base bar (*.jsonc)
slot   = "right"              # "left", "center" or "right"
module = "custom/my-module"  # the key in waybar.jsonc
before = "pulseaudio"         # optional anchor: place the module before this one
# after = "clock#big"         # or after this one; with neither, the module goes to the end of the slot
```

- **description** is a single line. Keep it short: it is the only thing most users read.
- **packages** lists what the plugin needs beyond the base system. `yarch plugin add`
  installs them with paru, and `yarch doctor` reports them when they are missing.
- **bin** names files in `bin/`. Each one is linked into `~/.local/bin`, so it can be run
  from a terminal too. Scripts that are only used by waybar, through `@plugin@`, do not need
  to be listed.
- **[[waybar]]** places a module in a bar. `bar` is the bar's base name (`main` is the top
  bar, `desktop` the desktop clock bar). `slot` picks one of the three sections. `module`
  must exist in `waybar.jsonc`; the registry check reports a missing one.
  `before` and `after` name a module already in that slot, such as `pulseaudio`,
  `clock#big`, or `cpu`. Use one or the other, not both.

## `waybar.jsonc` and `@plugin@`

`waybar.jsonc` holds module definitions in the same syntax as the base bars. It may contain
comments. Inside it, `@plugin@` is replaced by the absolute path of the plugin's directory
when `yarch apply` generates the bar's configuration:

```jsonc
{
  "custom/agent-usage": {
    "exec": "@plugin@/bin/agent-usage --waybar",
    "return-type": "json",
    "interval": 60,
    "signal": 13,
    "on-click": "@plugin@/bin/agent-usage click",
    "on-click-right": "xdg-open https://claude.ai/settings/usage"
  }
}
```

Always write scripts as `@plugin@/bin/<script>`. Waybar does not run with your shell's
`PATH`, so a bare command name may not be found.

Modules that print JSON set `"return-type": "json"` and print one line:
`{"text": "...", "tooltip": "...", "class": "..."}`. The tooltip is Pango markup, so escape
`&` and `<`. A module that refreshes on demand uses `"interval": "once"` plus
`"signal": N`, and the script refreshes it with `pkill -RTMIN+N waybar`.

## `hypr.lua`

`hypr.lua` is optional. It uses the same `hl.*` API as the base `hyprland.lua`: binds,
window rules and `exec`. The `clipboard` plugin binds its menu to `SUPER+V` and `SUPER+C`
this way, and `agent-usage` floats its summary window with a window rule:

```lua
hl.window_rule({
    name   = "float-ai-usage",
    match  = { class = "^dev\\.yarch\\.aiusage$" },
    float  = true,
    center = true,
    size   = { 620, 380 },
})
```

After changing it, run `yarch apply`. To check a config before reloading, use
`Hyprland --verify-config -c ~/.config/hypr/hyprland.lua`, and then `hyprctl configerrors`.

`@plugin@` is not substituted in `hypr.lua`, because the file is loaded as Lua, not
copied. Instead the global `yarch_plugin_dir` holds the plugin's own directory while the
file runs, wherever the plugin is installed:

```lua
local clip = yarch_plugin_dir .. "/bin/clip-menu"
hl.bind("SUPER + V", hl.dsp.exec_cmd(clip))
```

Read it into a local at the top of the file: the next plugin overwrites the global.

## Styling: use the palette, never colour literals

Plugin CSS must not contain colours. Use the theme palette, which waybar sees as named
colours (`@text`, `@text_dim`, `@text_faint`, `@bg`, `@bg_alt`, `@accent`, `@warn`,
`@error`, `@ok`, `@border`, `@track`, ...). Combine them with `alpha()` and `mix()`:

```css
#custom-my-module {
  margin: 6px 5px;
  padding: 0 9px;
  border-radius: 7px;
  background: alpha(@text, 0.06);
  color: @text_dim;
}
#custom-my-module:hover { background: alpha(@text, 0.13); }
#custom-my-module.warning  { background: alpha(@warn, 0.15); color: @warn; }
#custom-my-module.critical { background: alpha(@error, 0.18); color: @error; }
#custom-my-module.stale,
#custom-my-module.empty    { background: transparent; color: @text_faint; }
```

Why: every theme defines these names, so the module looks right in the light `retro`, in
the dark `retro-night`, and in a theme you have not seen yet. A literal colour looks right in
one theme only. Scripts can read the active palette from `~/.local/state/yarch/theme.json`
(the `agent-usage` tooltip does this). The full list of palette keys is in
[themes.md](themes.md).

## Recipe: a new topbar module

1. Create the plugin. `--bar`, `--slot` and `--description` are optional:

   ```
   yarch plugin new my-module --bar main --slot right --description "One line"
   ```

   This writes a skeleton into `~/.config/yarch/plugins/my-module/`.

2. Write `bin/my-module`. It must be fast and must never hang: put a timeout on every
   network call, and when the network is down print nothing or a neutral state instead of
   failing.

3. Define the module in `waybar.jsonc`. Set `"return-type": "json"` if the script prints JSON,
   and choose `interval` in seconds, or `"interval": "once"` plus `"signal"` for on-demand
   refresh.

4. Style it in `waybar.css` by its id, `#custom-my-module`, and by class for states. Use
   the palette tokens from the previous section. Right-hand modules usually use the padding
   `0 9px`.

5. Run the script by hand, then enable the plugin:

   ```
   ~/.config/yarch/plugins/my-module/bin/my-module
   yarch plugin add my-module
   yarch doctor
   ```

6. Look at the result. This captures the right half of the top bar:

   ```
   grim -g "960,0 960x60" ~/my-module.png
   ```

Run the script by hand before `yarch plugin add`: that command enables the plugin and
applies it, so a broken script shows up in the bar right away.

## CLI

```
yarch plugin list                                     list plugins; enabled ones are marked
yarch plugin new <name> [--bar main|desktop] [--slot left|center|right] [--description "..."]
yarch plugin add <name|id|git-url>                    enable and apply; installs packages
yarch plugin remove <name>                            disable and apply; the plugin directory stays
yarch plugin update [name]                            git pull for plugins installed from a URL
yarch apply [--no-reload]                             regenerate the state and reload the desktop
yarch bar restart                                     restart the bars
yarch doctor                                          exit 1 if anything is wrong
```

`yarch plugin add <id>` takes a registry id (`owner.name`) and installs the commit the
registry pins. See [registry/README.md](../registry/README.md).

Generated files live in `~/.local/state/yarch/`. Do not edit them; run `yarch apply`.

## Built-in plugins

**clipboard** keeps a clipboard history, using `cliphist` and `fuzzel`. `SUPER+V` and `SUPER+C`
open the history menu, and `SUPER+SHIFT+C` deletes the selected item. The `clip-menu` script
also takes `delete` and `wipe`. The plugin has no bar module; its binds live in its own
`hypr.lua`, and the floating window toggle is `SUPER+SHIFT+V` in the base config.

**weather** shows the current weather from wttr.in as a text module in the left section of
the desktop bar, after the big clock. It refreshes every 30 minutes. Set `WEATHER_CITY` to fix
the city.

**agent-usage** shows Claude Code and Antigravity (`agy`) usage in the top bar. Scrolling
switches the provider, a click opens a floating summary, and a right click opens the Claude
usage page. Claude usage comes from the status line data that Claude Code provides on every
reply, so the module makes no network request and does not read the OAuth token. The
Antigravity figures are fetched in the background and only when `agy` is logged in, because
an unauthenticated `agy` opens a browser. The same command works in a terminal as
`agent-usage`.

**streamers** shows whether the favorite streamers are live in the top bar. Twitch logins go
in `STREAMERS_TWITCH` (default `fefetamina,surskity11`), kick slugs in `STREAMERS_KICK`
(default `baianoTV`). The module reads the public channel pages, refreshes every 60 seconds,
and goes faint when none of the favorites is streaming. Set a variable to empty to drop a
platform from the list.

## Troubleshooting

- **The module does not appear.** Check that the `module` in `plugin.toml` matches the key in
  `waybar.jsonc` exactly, including the `custom/` prefix. Then run the generated `exec` line,
  which is in `~/.local/state/yarch/waybar/<bar>.jsonc`, in a terminal.
- **The bar disappeared.** Run `yarch bar restart`. If it does not come back, run the
  `waybar -c ... -s ...` command that `yarch` generated, in a terminal, to see the JSON or CSS
  error.
- **A script is fine but the bar shows stale output.** Edits to a script need no `apply`:
  waybar runs it again at its next `interval`. Use `pkill -RTMIN+N waybar` to force it.
- **A Hyprland bind or window rule does nothing.** Run `hyprctl configerrors`, and check the
  file with `Hyprland --verify-config -c ~/.config/hypr/hyprland.lua` before reloading.
- **`yarch doctor` reports a missing package.** Install it with paru, then run `yarch doctor`
  again.
- **You changed `plugin.toml` or `waybar.jsonc`.** Run `yarch apply`. Only scripts can be
  changed without it.
