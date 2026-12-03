# Yarch website

The static site for Yarch. Plain HTML, one stylesheet, one small script — no build
step and no dependencies. Every link is relative, so the `site/` directory can be
served as-is from any host or opened from disk.

## Preview

```sh
python3 -m http.server 8000 -d site
# http://localhost:8000
```

## Pages

| File | What |
|---|---|
| `index.html` | Landing page: what Yarch is, features, themes, plugins, install. |
| `docs/index.html` | Documentation home and quick start. |
| `docs/install.html` | The ISO, the script for existing Arch systems, first boot, updates. |
| `docs/usage.html` | Keybinds, the `yarch` command, themes, plugins, apps, dotfiles. |
| `themes.html` | All 18 built-in themes, generated from the theme files. |
| `plugins.html` | The four built-in plugins and how to write one. |
| `assets/` | Stylesheet, script, favicon, wallpapers and theme thumbnails. |

## Theme cards

The gallery on `themes.html` is generated from `themes/*/theme.toml`, so the
descriptions and colours always match the distribution:

```sh
python3 site/tools/gen_theme_cards.py          # rewrite the cards
python3 site/tools/gen_theme_cards.py --check  # exit 1 if they are stale
```

Each card uses the theme's wallpaper thumbnail at
`site/assets/img/themes/<name>.webp`. To add a theme, build its thumbnail from one
of its wallpapers:

```sh
magick themes/<name>/wallpapers/<wallpaper>.png \
    -resize '880x495^' -gravity center -extent 880x495 -strip -quality 80 \
    site/assets/img/themes/<name>.webp
```

Then regenerate the cards. The hero illustration uses
`site/assets/img/desktop-matte-black.webp`, made the same way from the matte-black
wallpaper.

## Editing

- Colours, spacing and components live in `assets/css/style.css`; the tokens at the
  top follow the matte-black theme.
- `assets/js/site.js` only adds the copy buttons and the dark/light filter on the
  themes page; both pages work without it.
- House style: lowercase `yarch`, `SUPER`+`Key` in `<kbd>`, commands in `<code>`.

## Publishing

The site is live at **https://yay99857.github.io/yarch/**.

GitHub Pages serves the `gh-pages` branch, which holds this directory at its root
plus a `.nojekyll` file. GitHub Actions is not available on this account, so
publishing is a plain branch push:

```sh
site/publish.sh
```

That copies the committed `site/` tree into a fresh `gh-pages` commit and
force-pushes it; Pages rebuilds within a minute. Commit your changes to `site/`
first — the script refuses to publish a dirty tree.

The site can still be uploaded anywhere else as-is: it is static and every link
is relative.
