import random
from yarch_cli.core import *

COLOR_KEYS = ("bg", "bg_alt", "view", "border", "text", "text_dim", "text_faint", "text_bright",
              "accent", "on_accent", "warn", "error", "ok", "track")


class Theme:
    """A theme may declare `base = "other"`: it inherits the base theme's theme.toml and files
    (hypr.lua, waybar.css...) and only redefines what changes, usually the palette."""

    def __init__(self, name, _seen=()):
        self.name = name
        self.dir = next((d / name for d in THEME_DIRS if (d / name / "theme.toml").is_file()), None)
        if self.dir is None:
            raise Problem(f"theme '{name}' not found in {' or '.join(str(d) for d in THEME_DIRS)}")
        manifest = self.dir / "theme.toml"
        try:
            own = tomllib.loads(manifest.read_text())
        except tomllib.TOMLDecodeError as e:
            raise Problem(f"{manifest}: invalid TOML ({e})")
        self.base = None
        if own.get("base"):
            if own["base"] in _seen + (name,):
                raise Problem(f"{manifest}: circular inheritance in 'base'")
            self.base = Theme(own["base"], _seen + (name,))
        inherited = {k: v for k, v in (self.base.meta if self.base else {}).items()
                     if k not in ("description", "wallpapers", "base")}
        self.meta = deep_merge(inherited, own)
        self.description = self.meta.get("description", "")
        self.scheme = self.meta.get("scheme", "dark")
        self.colors = dict(self.meta.get("colors", {}))
        # optional colours, derived when the theme does not define them
        c = self.colors
        if all(k in c for k in COLOR_KEYS):
            c.setdefault("shadow", c["border"])                  # hard shadow of boxes and windows
            c.setdefault("frame", c["bg"])                       # frame of the active window
            c.setdefault("frame_inactive", c["text_faint"])
            c.setdefault("desk", c["view"] if self.scheme == "light" else c["text_bright"])  # text over the wallpaper
            c.setdefault("desktop", c["bg_alt"])                 # background colour behind the wallpaper
        missing = [k for k in COLOR_KEYS if k not in self.colors]
        if missing:
            raise Problem(f"{manifest}: missing colours in [colors]: {', '.join(missing)}")
        for key, value in self.colors.items():
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(value)):
                raise Problem(f"{manifest}: colour '{key}' must be #RRGGBB")
        self.terminal = dict(self.meta.get("terminal", {}))

    def file(self, name):
        f = self.dir / name
        if f.is_file():
            return f
        return self.base.file(name) if self.base else None

    def wallpapers(self):
        found, seen = [], set()
        # user additions for this theme come first (~/.config/yarch/wallpapers/<theme>/)
        user_dir = USER_WALLPAPERS / self.name
        if user_dir.is_dir():
            for p in sorted(user_dir.iterdir()):
                if p.is_file() and p.suffix.lower() in IMAGES:
                    key = p.resolve()
                    if key not in seen:
                        seen.add(key)
                        found.append(p)
        src = Path(os.path.expanduser(self.meta.get("wallpapers", "wallpapers")))
        src = src if src.is_absolute() else self.dir / src
        own = ([src] if src.is_file() else
               sorted(p for p in src.iterdir() if p.is_file() and p.suffix.lower() in IMAGES)
               if src.is_dir() else [])
        for p in own:
            key = p.resolve()
            if key not in seen:
                seen.add(key)
                found.append(p)
        return found or (self.base.wallpapers() if self.base else [])


def themes():
    names = set()
    for base in THEME_DIRS:
        if base.is_dir():
            names.update(p.name for p in base.iterdir() if (p / "theme.toml").is_file())
    return sorted(names)


def current_theme():
    names = themes()
    if not names:
        return None
    try:
        name = THEME_FILE.read_text().strip()
    except OSError:
        name = ""
    return Theme(name if name in names else names[0])


def rgb(color):
    return ",".join(str(int(color[i:i + 2], 16)) for i in (1, 3, 5))


def hypr_rgba(color, alpha="ff"):
    return f"rgba({color[1:]}{alpha})"


def hyprlock_conf(t):
    """Generate hyprlock configuration styled with the active theme's palette."""
    c = t.colors
    hl = t.meta.get("hyprlock") or {}
    dark = t.scheme != "light"
    rounding = hl.get("rounding", 10)
    blur_passes = hl.get("blur_passes", 3)
    blur_size = hl.get("blur_size", 6)
    brightness = hl.get("brightness", 0.70 if dark else 0.85)
    outline = hl.get("outline_thickness", 2)
    font_mono = hl.get("font_family", "IBM Plex Mono")
    font_time = hl.get("time_font_family", "Inter Light")
    date_color = hypr_rgba(c["desk"] if not dark else c["text_dim"], "ee")
    time_color = hypr_rgba(c["desk"], "ff")
    outer = hypr_rgba(c["accent"], "dd")
    inner = hypr_rgba(c["bg"], "e6")
    font_col = hypr_rgba(c["text"], "ff")
    check_col = hypr_rgba(c["ok"], "ff")
    fail_col = hypr_rgba(c["error"], "ff")
    placeholder_hex = c["text_faint"][1:]
    return (
        f"# GENERATED by yarch: theme '{t.name}'. Do not edit: run `yarch apply`.\n"
        "general {\n"
        "    hide_cursor = true\n"
        "    grace = 2\n"
        "}\n"
        "background {\n"
        "    monitor =\n"
        f"    path = {WALLPAPER}\n"
        f"    color = {hypr_rgba(c['desktop'])}\n"
        f"    blur_passes = {blur_passes}\n"
        f"    blur_size = {blur_size}\n"
        f"    brightness = {brightness}\n"
        "}\n"
        "label {\n"
        "    monitor =\n"
        '    text = cmd[update:60000] date +"%A %d %B" | tr a-z A-Z | sed \'s/./& /g\'\n'
        f"    color = {date_color}\n"
        "    font_size = 13\n"
        f"    font_family = {font_mono}\n"
        "    position = 0, 230\n"
        "    halign = center\n"
        "    valign = center\n"
        "}\n"
        "label {\n"
        "    monitor =\n"
        "    text = $TIME\n"
        f"    color = {time_color}\n"
        "    font_size = 120\n"
        f"    font_family = {font_time}\n"
        "    position = 0, 110\n"
        "    halign = center\n"
        "    valign = center\n"
        "}\n"
        "input-field {\n"
        "    monitor =\n"
        "    size = 280, 46\n"
        f"    outline_thickness = {outline}\n"
        f"    rounding = {rounding}\n"
        f"    outer_color = {outer}\n"
        f"    inner_color = {inner}\n"
        f"    font_color = {font_col}\n"
        f"    check_color = {check_col}\n"
        f"    fail_color = {fail_col}\n"
        f'    placeholder_text = <span foreground="##{placeholder_hex}">password</span>\n'
        "    fade_on_empty = false\n"
        "    dots_size = 0.22\n"
        "    position = 0, -60\n"
        "    halign = center\n"
        "    valign = center\n"
        "}\n"
    )


def starship_conf(t):
    """Merge the base starship.toml with the active theme's [palettes.yarch]."""
    c = t.colors
    src = CONFIG / "starship.toml"
    if not src.is_file():
        src = ROOT / "default" / "starship" / "starship.toml"
    base = src.read_text() if src.is_file() else 'palette = "yarch"\n'
    # strip any fallback or previously generated [palettes.yarch] section
    base = re.sub(r"(?ms)^(?:#[^\n]*palette[^\n]*\n)?\[palettes\.yarch\].*?(?=^\[|\Z)", "", base)
    marker = "# GENERATED by yarch: palette"
    palette_lines = [
        f"\n{marker} of theme '{t.name}'.",
        "[palettes.yarch]",
        *(f'{k} = "{v}"' for k, v in c.items()),
        "",
    ]
    return base.rstrip() + "\n" + "\n".join(palette_lines)


def btop_theme(t):
    """Generate a btop++ theme from the active Yarch palette."""
    c = t.colors
    term = t.terminal
    pal = term.get("palette") or []
    bg = term.get("background", c["bg"])
    fg = term.get("foreground", c["text"])
    cyan = pal[6] if len(pal) > 6 else c["accent"]
    blue = pal[4] if len(pal) > 4 else c["accent"]
    magenta = pal[5] if len(pal) > 5 else c["accent"]
    entries = {
        "main_bg": bg,
        "main_fg": fg,
        "title": c["text_bright"],
        "hi_fg": c["accent"],
        "selected_bg": c["accent"],
        "selected_fg": c["on_accent"],
        "inactive_fg": c["text_faint"],
        "graph_text": c["text_dim"],
        "meter_bg": c["track"],
        "proc_misc": cyan,
        "cpu_box": c["border"],
        "mem_box": c["border"],
        "net_box": c["border"],
        "proc_box": c["border"],
        "div_line": c["border"],
        "temp_start": c["ok"],
        "temp_mid": c["warn"],
        "temp_end": c["error"],
        "cpu_start": c["ok"],
        "cpu_mid": c["warn"],
        "cpu_end": c["error"],
        "free_start": c["ok"],
        "free_mid": cyan,
        "free_end": blue,
        "cached_start": blue,
        "cached_mid": cyan,
        "cached_end": magenta,
        "available_start": c["ok"],
        "available_mid": c["warn"],
        "available_end": c["error"],
        "used_start": c["warn"],
        "used_mid": c["accent"],
        "used_end": c["error"],
        "download_start": blue,
        "download_mid": cyan,
        "download_end": c["ok"],
        "upload_start": magenta,
        "upload_mid": c["accent"],
        "upload_end": c["warn"],
        "process_start": c["ok"],
        "process_mid": c["warn"],
        "process_end": c["error"],
    }
    return (
        f"# GENERATED by yarch: theme '{t.name}'. Do not edit: run `yarch apply`.\n"
        + "".join(f'theme[{k}]="{v}"\n' for k, v in entries.items())
    )


def theme_files(t):
    """Files generated from the theme: {path: content}."""
    c, files = t.colors, {}
    files[THEME_OUT] = json.dumps({"name": t.name, "scheme": t.scheme, "colors": c,
                                   "terminal": t.terminal}, indent=2) + "\n"
    files[STATE / "colors.css"] = (
        f"/* GENERATED by yarch: palette of theme '{t.name}'. */\n"
        + "".join(f"@define-color {k} {v};\n" for k, v in c.items()))

    # the theme's hypr.lua reads the palette via `yarch.rgba("frame")`, `yarch.rgb("desktop")`
    hypr = t.file("hypr.lua")
    files[HYPR_THEME_OUT] = (
        f"-- GENERATED by yarch: theme '{t.name}'.\n"
        f"yarch = {{ name = {json.dumps(t.name)}, scheme = {json.dumps(t.scheme)}, colors = {{\n"
        + "".join(f"    {k} = {json.dumps(v[1:])},\n" for k, v in c.items())
        + "} }\n"
        'function yarch.rgba(name, alpha) return "rgba(" .. yarch.colors[name] .. (alpha or "ff") .. ")" end\n'
        'function yarch.rgb(name) return "rgb(" .. yarch.colors[name] .. ")" end\n'
        + (f"dofile({json.dumps(str(hypr))})\n" if hypr else ""))

    files[HYPRLOCK_OUT] = hyprlock_conf(t)
    files[STARSHIP_OUT] = starship_conf(t)
    files[BTOP_OUT] = btop_theme(t)

    term = t.terminal
    lines = [f"# GENERATED by yarch: theme '{t.name}'. Do not edit: run `yarch apply`."]
    for key, option in (("background", "background"), ("foreground", "foreground"),
                        ("cursor", "cursor-color"), ("selection_background", "selection-background"),
                        ("selection_foreground", "selection-foreground"), ("opacity", "background-opacity")):
        if key in term:
            lines.append(f"{option} = {term[key]}")
    lines += [f"palette = {i}={color}" for i, color in enumerate(term.get("palette", []))]
    lines += [f"{k} = {str(v).lower() if isinstance(v, bool) else v}"
              for k, v in (t.meta.get("ghostty") or {}).items()]
    files[STATE / "ghostty" / "theme"] = "\n".join(lines) + "\n"
    # the whole terminal config: project default + theme. ~/.config/ghostty/config includes this.
    default = base_file("ghostty", "yarch.conf")
    files[STATE / "ghostty" / "config"] = ((default.read_text() if default else "")
                                           + "\n".join(lines) + "\n")

    ini = configparser.ConfigParser(interpolation=None, strict=False)
    ini.optionxform = str
    base = base_file("fuzzel", "fuzzel.ini")
    if base:
        ini.read_string(base.read_text())
    hexa = lambda color, alpha="ff": color[1:] + alpha
    palette = {"background": hexa(c["bg"], "f5"), "text": hexa(c["text"]), "prompt": hexa(c["accent"]),
               "placeholder": hexa(c["text_faint"]), "input": hexa(c["text_bright"]),
               "match": hexa(c["accent"]), "counter": hexa(c["text_dim"]), "selection": hexa(c["bg_alt"]),
               "selection-text": hexa(c["text_bright"]), "selection-match": hexa(c["accent"]),
               "border": hexa(c["border"])}
    gtk_meta = t.meta.get("gtk") or {}
    icon_theme = gtk_meta.get("icons", "Papirus-Dark" if t.scheme != "light" else "Papirus-Light")
    for section, values in [("main", {"icon-theme": icon_theme}), ("colors", palette), *(t.meta.get("fuzzel") or {}).items()]:
        if not ini.has_section(section):
            ini.add_section(section)
        for key, value in values.items():
            ini.set(section, key, str(value))
    out = [f"# GENERATED by yarch from {base} and theme '{t.name}'."]
    for section in ini.sections():
        out.append(f"\n[{section}]")
        out += [f"{k}={v}" for k, v in ini.items(section)]
    files[FUZZEL_OUT] = "\n".join(out) + "\n"

    swaync = [STATE / "colors.css", base_file("swaync", "base.css"), t.file("swaync.css")]
    files[SWAYNC_OUT] = ("/* GENERATED by yarch. */\n"
                         + "".join(f'@import "{p}";\n' for p in swaync if p))

    # libadwaita / adw-gtk3 named colours, imported by ~/.config/gtk-{3,4}.0/gtk.css
    gtk = {"window_bg_color": c["bg"], "window_fg_color": c["text"], "view_bg_color": c["view"],
           "view_fg_color": c["text"], "headerbar_bg_color": c["bg_alt"], "headerbar_fg_color": c["text"],
           "headerbar_backdrop_color": c["bg"], "headerbar_border_color": c["border"],
           "sidebar_bg_color": c["bg_alt"], "sidebar_fg_color": c["text"],
           "sidebar_backdrop_color": c["bg"], "card_bg_color": c["view"], "card_fg_color": c["text"],
           "popover_bg_color": c["view"], "popover_fg_color": c["text"],
           "dialog_bg_color": c["bg"], "dialog_fg_color": c["text"],
           "accent_color": c["accent"], "accent_bg_color": c["accent"], "accent_fg_color": c["on_accent"],
           "destructive_color": c["error"], "destructive_bg_color": c["error"],
           "destructive_fg_color": c["on_accent"], "success_color": c["ok"], "warning_color": c["warn"],
           "error_color": c["error"], "borders": c["border"]}
    files[STATE / "gtk" / "colors.css"] = (
        f"/* GENERATED by yarch: theme '{t.name}'. */\n"
        + "".join(f"@define-color {k} {v};\n" for k, v in gtk.items())
        + (t.file("gtk.css").read_text() if t.file("gtk.css") else ""))
    return files


def kde_scheme(t):
    """KDE/Qt colour scheme (Dolphin etc.) in the .colors format."""
    c = t.colors

    def group(bg, alt, fg=None):
        return {"BackgroundNormal": rgb(bg), "BackgroundAlternate": rgb(alt),
                "ForegroundNormal": rgb(fg or c["text"]), "ForegroundInactive": rgb(c["text_dim"]),
                "ForegroundActive": rgb(c["accent"]), "ForegroundLink": rgb(c["accent"]),
                "ForegroundVisited": rgb(c["text_dim"]), "ForegroundNegative": rgb(c["error"]),
                "ForegroundNeutral": rgb(c["warn"]), "ForegroundPositive": rgb(c["ok"]),
                "DecorationFocus": rgb(c["accent"]), "DecorationHover": rgb(c["accent"])}

    groups = {"Colors:Window": group(c["bg"], c["bg_alt"]), "Colors:View": group(c["view"], c["bg"]),
              "Colors:Button": group(c["bg_alt"], c["bg"]), "Colors:Tooltip": group(c["bg"], c["bg_alt"]),
              "Colors:Header": group(c["bg_alt"], c["bg"]),
              "Colors:Complementary": group(c["bg_alt"], c["bg"]),
              "Colors:Selection": group(c["accent"], c["accent"], c["on_accent"])}
    groups["Colors:Selection"]["ForegroundInactive"] = rgb(c["on_accent"])
    groups["WM"] = {"activeBackground": rgb(c["bg_alt"]), "activeForeground": rgb(c["text"]),
                    "inactiveBackground": rgb(c["bg"]), "inactiveForeground": rgb(c["text_dim"])}
    name = f"Yarch-{t.name}"
    groups["General"] = {"ColorScheme": name, "Name": name}
    groups["KDE"] = {"contrast": "4"}
    return name, "".join(f"[{g}]\n" + "".join(f"{k}={v}\n" for k, v in vals.items()) + "\n"
                          for g, vals in groups.items())


# ── thumbnails & swatches ─────────────────────────────────────────────────────

def thumbnail_for(path, size="320x180"):
    """Return a cached PNG thumbnail for an image (supports PNG/JPG/WebP/GIF)."""
    if not shutil.which("magick"):
        return None
    p = Path(path).resolve()
    try:
        st = p.stat()
    except OSError:
        return None
    key = hashlib.sha256(f"{p}:{st.st_mtime_ns}:{st.st_size}:{size}".encode()).hexdigest()[:16]
    out = THUMB_CACHE / f"{key}.png"
    if out.is_file():
        return out
    THUMB_CACHE.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.png")
    r = quiet(["magick", f"{p}[0]", "-thumbnail", f"{size}^", "-gravity", "center",
               "-extent", size, "-strip", str(tmp)])
    if r and r.returncode == 0 and tmp.is_file():
        tmp.replace(out)
        return out
    tmp.unlink(missing_ok=True)
    return None


def swatch_for(t):
    """Generate a small 4-stripe palette swatch icon for the theme menu."""
    if not shutil.which("magick"):
        return None
    c = t.colors
    stripes = (c["bg"], c["bg_alt"], c["accent"], c["text"], c["border"])
    digest = hashlib.sha256(":".join(stripes).encode()).hexdigest()[:12]
    out = SWATCH_CACHE / f"{t.name}-{digest}.png"
    if out.is_file():
        return out
    SWATCH_CACHE.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp.png")
    cmd = [
        "magick", "-size", "48x48", f"xc:{c['border']}",
        "-fill", c["bg"], "-draw", "rectangle 2,2 12,45",
        "-fill", c["bg_alt"], "-draw", "rectangle 13,2 23,45",
        "-fill", c["accent"], "-draw", "rectangle 24,2 34,45",
        "-fill", c["text"], "-draw", "rectangle 35,2 45,45",
        str(tmp),
    ]
    r = quiet(cmd)
    if r and r.returncode == 0 and tmp.is_file():
        tmp.replace(out)
        return out
    tmp.unlink(missing_ok=True)
    return None


# ── wallpapers ────────────────────────────────────────────────────────────────

def wallpaper_state():
    try:
        return json.loads(WALLPAPERS.read_text())
    except (OSError, ValueError):
        return {}


def theme_wallpaper(t):
    """The wallpaper chosen for the theme, or its first one."""
    chosen = wallpaper_state().get(t.name)
    if chosen and Path(chosen).is_file():
        return Path(chosen)
    walls = t.wallpapers()
    return walls[0] if walls else None


def all_wallpapers(active_theme=None):
    """Return [(path, group_label)] across the active theme, user folders and every installed theme."""
    items, seen = [], set()

    def add(p, label):
        try:
            key = p.resolve()
        except OSError:
            return
        if key not in seen and p.is_file() and p.suffix.lower() in IMAGES:
            seen.add(key)
            items.append((p, label))

    if active_theme:
        for w in active_theme.wallpapers():
            add(w, active_theme.name)

    for folder, label in ((USER_WALLPAPERS, "personal"), (PICTURES_WALLPAPERS, "Pictures")):
        if not folder.is_dir():
            continue
        for p in sorted(folder.iterdir()):
            if p.is_file():
                add(p, label)
            elif p.is_dir() and folder == PICTURES_WALLPAPERS:
                for sub in sorted(p.iterdir()):
                    if sub.is_file():
                        add(sub, p.name)

    for name in themes():
        if active_theme and name == active_theme.name:
            continue
        try:
            t = Theme(name)
        except Problem:
            continue
        for w in t.wallpapers():
            add(w, name)

    return items


def wallpaper_backend():
    """Prefer awww or swww (smooth transitions + GIF/WebP), falling back to swaybg."""
    for name in ("awww", "swww"):
        if shutil.which(name) and shutil.which(f"{name}-daemon"):
            return name
    if shutil.which("swaybg"):
        return "swaybg"
    return None


def ensure_wallpaper_daemon(backend):
    daemon = f"{backend}-daemon"
    if not procs(daemon):
        spawn([daemon])
        for _ in range(30):
            r = quiet([backend, "query"])
            if r and r.returncode == 0:
                return True
            time.sleep(0.05)
    return True


def cursor_transition_pos():
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"):
        try:
            r = subprocess.run(["hyprctl", "cursorpos"], capture_output=True, text=True, timeout=2)
            parts = [p.strip() for p in r.stdout.strip().split(",")]
            if r.returncode == 0 and len(parts) == 2 and all(p.isdigit() for p in parts):
                return f"{parts[0]},{parts[1]}"
        except (OSError, subprocess.SubprocessError):
            pass
    return "0.5,0.5"


def show_wallpaper(path, remember=None, transition=True):
    """Point STATE/wallpaper.png at the image and apply it via awww/swww (smooth) or swaybg."""
    from yarch_cli.apply import in_session      # deferred: apply imports this module
    WALLPAPER.parent.mkdir(parents=True, exist_ok=True)
    target = Path(path).resolve()
    same = WALLPAPER.is_symlink() and Path(os.readlink(WALLPAPER)) == target
    if not same:
        WALLPAPER.unlink(missing_ok=True)
        if target.suffix.lower() == ".png" or not shutil.which("magick"):
            WALLPAPER.symlink_to(target)
        else:   # hyprlock and swaybg read it by the .png name; [0] grabs first frame of animated GIFs
            quiet(["magick", f"{target}[0]", str(WALLPAPER)])
    if remember:
        state = wallpaper_state()
        state[remember] = str(target)
        WALLPAPERS.write_text(json.dumps(state, indent=2) + "\n")
    if not in_session():
        return
    backend = wallpaper_backend()
    if backend in ("awww", "swww"):
        for pid in procs("swaybg"):
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        ensure_wallpaper_daemon(backend)
        cmd = [backend, "img", str(target),
               "--transition-type", "grow" if transition else "none",
               "--transition-duration", "0.6", "--transition-fps", "60",
               "--transition-pos", cursor_transition_pos()]
        r = quiet(cmd)
        if r and r.returncode == 0:
            return
    if not shutil.which("swaybg"):
        return
    old = procs("swaybg")
    if same and old:
        return
    spawn(["swaybg", "-i", str(WALLPAPER), "-m", "fill"])
    time.sleep(0.4)
    for pid in old:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass


def link_btop_theme():
    """Expose the generated btop theme in ~/.config/btop/themes/yarch.theme when safe."""
    if not (shutil.which("btop") or (CONFIG / "btop").is_dir()):
        return
    dest = CONFIG / "btop" / "themes" / "yarch.theme"
    target = str(BTOP_OUT)
    if dest.is_symlink():
        if os.readlink(dest) == target:
            return
        if str(STATE) in os.readlink(dest):
            dest.unlink()
        else:
            return
    elif dest.exists():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.symlink_to(target)


def theme_live(t):
    """Theme effects outside the generated files: wallpaper, GTK, Qt, btop, terminal, notifications."""
    from yarch_cli.apply import in_session, start_swaync   # deferred: apply imports this module
    wall = theme_wallpaper(t)
    if wall:
        show_wallpaper(wall)
    link_btop_theme()
    dark = t.scheme != "light"
    gtk = t.meta.get("gtk") or {}
    if shutil.which("gsettings"):
        g = ["gsettings", "set", "org.gnome.desktop.interface"]
        quiet(g + ["color-scheme", "prefer-dark" if dark else "prefer-light"])
        quiet(g + ["gtk-theme", gtk.get("theme", "adw-gtk3-dark" if dark else "adw-gtk3")])
        quiet(g + ["icon-theme", gtk.get("icons", "Papirus-Dark" if dark else "Papirus-Light")])
    name, scheme = kde_scheme(t)
    target = DATA / "color-schemes" / f"{name}.colors"
    if not target.is_file() or target.read_text() != scheme:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(scheme)
        other = "BreezeDark" if dark else "BreezeLight"      # forces a reload of the same name
        quiet(["plasma-apply-colorscheme", other])
    quiet(["plasma-apply-colorscheme", name])
    quiet(["kwriteconfig6", "--file", "kdeglobals", "--group", "Icons", "--key", "Theme",
           gtk.get("icons", "Papirus-Dark" if dark else "Papirus-Light")])
    if in_session():
        for pid in procs("ghostty"):
            os.kill(pid, signal.SIGUSR2)          # Ghostty reloads its config
        start_swaync()


def set_theme(name):
    from yarch_cli.apply import apply            # deferred: apply imports this module
    if name not in themes():
        raise Problem(f"theme '{name}' does not exist. Available: {', '.join(themes()) or 'none'}")
    THEME_FILE.parent.mkdir(parents=True, exist_ok=True)
    THEME_FILE.write_text(name + "\n")
    apply()
    run_hook("theme-set")
    quiet(["notify-send", "-a", "yarch", "-t", "1800", f"Theme: {name}"])


def cmd_theme(args):
    names, now = themes(), current_theme()
    if args.action == "list":
        width = max((len(n) for n in names), default=0)
        for name in names:
            t = Theme(name)
            tag = "light" if t.scheme == "light" else "dark "
            print(f"{'●' if now and name == now.name else '○'} {name:<{width}}  [{tag}]  {t.description}")
    elif args.action == "current":
        print(now.name if now else "")
    elif args.action == "set":
        if not args.name:
            raise Problem("usage: yarch theme set <name>")
        set_theme(args.name)
    elif args.action == "next":
        if names:
            set_theme(names[(names.index(now.name) + 1) % len(names)])
    elif args.action == "menu":
        labels, entries = {}, []
        for n in names:
            t = Theme(n)
            label = f"{n}  ·  {t.description}"
            labels[label] = n
            entries.append((label, swatch_for(t)))
        choice = fuzzel("theme  ", now.name if now else "", entries)
        if choice in labels:
            set_theme(labels[choice])


def fuzzel_wallpaper_menu(theme, now, show_all=False):
    items = all_wallpapers(theme) if show_all else [(w, theme.name) for w in theme.wallpapers()]
    if not items:
        raise Problem(f"theme '{theme.name}' has no wallpapers")
    labels, entries = {}, []
    for w, group in items:
        label = f"{w.stem}  ·  {group}" if show_all else w.stem
        if label in labels:
            label = f"{label} ({w.parent.name})"
        labels[label] = w
        entries.append((label, thumbnail_for(w, "96x96")))
    choice = fuzzel("wallpaper  ", now.stem if now else "", entries)
    if choice in labels:
        show_wallpaper(labels[choice], remember=theme.name)


def cmd_wallpaper(args):
    theme = current_theme()
    if not theme:
        raise Problem("no theme installed")
    walls, now = theme.wallpapers(), theme_wallpaper(theme)
    if args.action == "set":
        if not args.name or not Path(args.name).expanduser().is_file():
            raise Problem("usage: yarch wallpaper set <image file>")
        show_wallpaper(Path(args.name).expanduser(), remember=theme.name)
        return
    if args.action == "menu":
        show_all = getattr(args, "all", False)
        use_fuzzel = getattr(args, "fuzzel", False)
        if not use_fuzzel:
            try:
                from yarch_cli.wallpaper_picker import run_picker
                if run_picker(theme, now, show_all=show_all):
                    return
            except Exception as e:
                warn(f"visual wallpaper picker unavailable ({e}), falling back to fuzzel")
        fuzzel_wallpaper_menu(theme, now, show_all=show_all)
        return
    if not walls:
        raise Problem(f"theme '{theme.name}' has no wallpapers")
    if args.action == "list":
        for w in walls:
            print(f"{'●' if now and w.resolve() == now.resolve() else '○'} {w}")
        return
    if args.action == "random":
        pool = [w for w in walls if not now or w.resolve() != now.resolve()] or walls
        show_wallpaper(random.choice(pool), remember=theme.name)
        return
    resolved = [w.resolve() for w in walls]
    i = resolved.index(now.resolve()) if now and now.resolve() in resolved else -1
    choice = walls[(i + (1 if args.action == "next" else -1)) % len(walls)]
    show_wallpaper(choice, remember=theme.name)
