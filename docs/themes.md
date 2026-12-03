# Themes

A theme sets the palette, the shape of the windows and bars, the terminal colours and the
wallpapers. Yarch applies a theme to Hyprland, waybar, swaync, Ghostty, fuzzel, hyprlock,
starship, btop, GTK and Qt/KDE from one set of colours, so changing the theme changes the
whole desktop.

Themes are read from two places, the user's first:

| Location | Owner | Used for |
|---|---|---|
| `~/.config/yarch/themes/<name>/` | the user | the user's own themes; wins over a built-in of the same name |
| `$YARCH_PATH/themes/<name>/` (default `~/.local/share/yarch/themes/<name>/`) | the project | the built-in theme families and palettes |

The active theme's name is in `~/.config/yarch/theme`.

## Anatomy of a theme

```
<name>/
  theme.toml      required: description, scheme, wallpapers, colours, terminal, extras
  hypr.lua        optional: borders, rounding, shadow, blur, gaps; runs after the base hyprland.lua
  waybar.css      optional: the shape of the top bar
  waybar.<bar>.css  optional: the shape of another bar, e.g. waybar.desktop.css
  swaync.css      optional: the shape of notifications
  gtk.css         optional: extra rules for GTK apps
  wallpapers/     the wallpapers for the rotation
```

Files that a theme omits are inherited from its `base` theme. The colours always come from the
palette in `theme.toml`, never from literals in the CSS or Lua files: see "How the palette is
used" below.

## theme.toml reference

```toml
description = "Amber phosphor monitor, dark"       # one line
base        = "retro"                              # optional: inherit files from another theme
scheme      = "dark"                               # "dark" or "light"
wallpapers  = "wallpapers"                         # optional: folder with the images

[colors]
bg = "#241a0f"        # ... every required key, see below
# ...

[terminal]            # colours and options for the terminal
background = "#1a1208"
foreground = "#ffb000"
cursor = "#ffd27a"
selection_background = "#ffb000"
selection_foreground = "#1a1208"
opacity = 1.0
palette = ["#1a1208", "#ff5a3c", ...]   # 16 colours, ANSI order

[ghostty]             # extra keys written into the Ghostty config
background-blur = false

[gtk]                 # GTK theme and icon theme names
# theme = "..."
# icons = "..."

[fuzzel.border]       # one table per fuzzel section; its keys go into the generated fuzzel config
width = 2
radius = 0

[hyprlock]            # optional: lock screen rounding, blur and fonts
rounding = 0
blur_passes = 2
```

- **description**: one line.
- **base**: the name of the theme to inherit from. The child normally has only `theme.toml`
  (with its palette and terminal) and a `wallpapers/` folder; the shape comes from the base.
  The `retro-*` family works this way: the shape lives in `themes/retro/`, so changing it
  there changes every member.
- **scheme**: `dark` or `light`. It drives the GTK light/dark preference.
- **wallpapers**: a folder name relative to the theme, or an absolute or `~/` path to any
  folder, for example `wallpapers = "~/Pictures/wallpapers"`.

### `[colors]`

Every theme defines these keys. Values are `#rrggbb` hex colours.

| Key | Meaning |
|---|---|
| `bg` | background of bars, menus and windows |
| `bg_alt` | a second background: hover states, inactive fields |
| `view` | background of text views and lists |
| `border` | the "ink": borders and hard shadows |
| `text` | main text |
| `text_dim` | secondary text |
| `text_faint` | muted text, empty states |
| `text_bright` | emphasised text |
| `accent` | the highlight colour |
| `on_accent` | text on top of `accent` |
| `warn` | warning state |
| `error` | error state |
| `ok` | success state |
| `track` | empty part of a meter or progress bar |

Optional keys. When one is missing, Yarch derives it from the required keys:

| Key | Meaning |
|---|---|
| `shadow` | the hard shadow under windows and notifications |
| `frame` | border of the focused window |
| `frame_inactive` | border of unfocused windows |
| `desk` | text drawn over the wallpaper, such as the desktop clock |
| `desktop` | the colour behind the wallpaper |

On a dark theme, define `shadow`, `frame` and `desk` yourself. Otherwise the frame can
disappear into the dark background. `retro-amber` sets all of the optional keys; `retro` sets
only `desktop`.

## How the palette is used

| Consumer | How it reads the palette |
|---|---|
| waybar, swaync | `@define-color` names built from the `[colors]` keys: `@text`, `@bg`, `@border`, ... |
| Hyprland (`hypr.lua`) | `yarch.rgba("frame")`, `yarch.rgba("shadow")`, `yarch.rgb("desktop")`, ... |
| scripts | read `~/.local/state/yarch/theme.json` |
| Ghostty | `~/.config/ghostty/config` includes the generated `ghostty/theme`, built from `[terminal]` and `[ghostty]`; reloaded with SIGUSR2 |
| fuzzel | generated config (base plus colours); run it with `fuzzel --config ~/.local/state/yarch/fuzzel/fuzzel.ini` |
| GTK | `gsettings` for light/dark, theme and icons, plus the libadwaita colour names imported by `~/.config/gtk-{3,4}.0/gtk.css`; open GTK apps pick up new colours only when reopened |
| Qt/KDE (Dolphin) | a `Yarch-<theme>` colour scheme in `~/.local/share/color-schemes`, applied with `plasma-apply-colorscheme` |
| hyprlock | generated `~/.local/state/yarch/hypr/hyprlock.conf` (wallpaper, palette, rounding, blur), sourced by `~/.config/hypr/hyprlock.conf` |
| starship | generated `~/.local/state/yarch/starship.toml` with `[palettes.yarch]`, loaded via `STARSHIP_CONFIG` in fish |
| btop | generated `~/.local/state/yarch/btop/yarch.theme` (linked into `~/.config/btop/themes/yarch.theme` when btop is installed) |

In CSS, write the palette names and use functions on them:

```css
background: alpha(@bg, 0.9);
border-color: mix(@accent, @border, 0.5);
color: @text_dim;
```

Never write a colour literal (`#...`, `rgb(...)`) in a base or plugin CSS file. Theme Lua files
use `yarch.rgba` and `yarch.rgb` for the same reason.

## Adding a theme in the retro family

1. Create `~/.config/yarch/themes/<name>/`.
2. Write `theme.toml` with `base = "retro"`, a `description`, `scheme`, every key in
   `[colors]`, a `[terminal]` section and, if you want them, `[ghostty]` and `[fuzzel.*]`
   sections. Start from one of the built-in members of the family and change the colours.
3. Add a `wallpapers/` folder with at least one image, or set `wallpapers` to another folder.
4. Activate and look at it:

   ```
   yarch theme set <name>
   grim ~/<name>.png
   ```

   For a dark theme, set `shadow`, `frame` and `desk` as well (see above).

The retro shape is intentionally plain: square corners, a thick border and a hard shadow,
with no blur and no transparency. A theme that changes the shape as well as the palette should
not set `base = "retro"`; give it its own `hypr.lua`, `waybar.css` and `swaync.css`.
Window title bars, as in the retro reference, would need the `hyprbars` plugin through
`hyprpm`, which is not installed.

## User themes

Put your own theme in `~/.config/yarch/themes/<name>/`. It is found before a built-in of the
same name, so you can copy a built-in theme there and edit the copy. `yarch update` changes only
the project directory, so your copy is not touched.

## Wallpapers

A theme's wallpapers form a rotation, merged with any extra images you drop in
`~/.config/yarch/wallpapers/<theme>/`. Personal wallpapers in `~/.config/yarch/wallpapers/`
and `~/Pictures/wallpapers/` are also browsable from the visual picker (`Tab` to toggle
between the active theme and all wallpapers):

```
yarch wallpaper list
yarch wallpaper next | prev | random
yarch wallpaper menu [--all] [--fuzzel]
yarch wallpaper set <file>
```

`yarch wallpaper menu` (`SUPER+SHIFT+W`) opens a lightweight GTK4 visual grid with cached
thumbnails, live search, `Space` for live preview without closing, `Tab` for theme/all scope
and `Ctrl+R` for random (falling back to fuzzel with thumbnail icons if GTK4 is absent).

Transitions use `awww` (or `swww`) when installed, with automatic fallback to `swaybg`.
The current wallpaper is also kept at `~/.local/state/yarch/wallpaper.png` (first frame for
animated GIFs), which is what hyprlock shows. Do not edit that file; it is generated.

## Theme commands and shortcuts

```
yarch theme list
yarch theme current
yarch theme set <name>
yarch theme next
yarch theme menu
```

| Shortcut | Action |
|---|---|
| `SUPER+T` | theme menu (with colour swatches) |
| `SUPER+SHIFT+T` | next theme |
| `SUPER+W` | next wallpaper |
| `SUPER+SHIFT+W` | visual wallpaper picker |

After editing a theme file, run `yarch apply`.

## Built-in themes

Three visual families (`base = "modern"`, `"minimal"`, or `"retro"`):

**Modern family** (rounded corners, soft blur, floating translucent topbar):
- **modern**: slate glass with indigo accent. Dark. Base of the modern family.
- **catppuccin**: Catppuccin Mocha, dark pastel with mauve accent. Dark.
- **catppuccin-latte**: Catppuccin Latte, crisp daytime pastel. Light.
- **tokyo-night**: deep indigo and neon city lights. Dark.
- **rose-pine**: muted rose, pine and gold. Dark.
- **kanagawa**: sumi ink with wave blue and autumn gold. Dark.

**Minimal family** (matte surfaces, 1px hairline borders, flush slim topbar, no blur):
- **minimal**: matte charcoal with warm amber accent. Dark. Base of the minimal family.
- **gruvbox**: warm retro groove in earth tones and amber. Dark.
- **nord**: arctic polar night and frost blue. Dark.
- **everforest**: soft woodland green and warm parchment. Dark.
- **osaka-jade**: deep emerald ink with luminous jade accent. Dark.
- **matte-black**: pure obsidian with ember orange accent. Dark.

**Retro family** (square corners, thick borders, hard offset shadows, divided bar cells):
- **retro**: cream and ink with an orange accent. Light. Base of the retro family.
- **retro-mint**: mint green and coral. Light.
- **retro-95**: classic grey, navy blue and a turquoise desktop. Light.
- **retro-pink**: pastel pink and lilac. Light.
- **retro-ambar**: amber phosphor monitor, dark.
- **retro-night**: the retro theme inverted: charcoal with cream lines. Dark.
