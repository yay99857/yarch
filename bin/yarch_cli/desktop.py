"""Interactive desktop UX: hierarchical menu with icons, power menu, OSD and live keybinds."""
from yarch_cli.core import *
from yarch_cli.apps import cmd_apps, cmd_artcraft
from yarch_cli.themes import cmd_theme, cmd_wallpaper


# ── power menu ────────────────────────────────────────────────────────────────

POWER_ITEMS = [
    ("lock",     "Lock",      "system-lock-screen",
     lambda: spawn(["loginctl", "lock-session"]) if shutil.which("loginctl") else spawn(["hyprlock"])),
    ("suspend",  "Suspend",   "system-suspend",
     lambda: spawn(["systemctl", "suspend"])),
    ("logout",   "Log out",   "system-log-out",
     lambda: quiet(["hyprctl", "dispatch", "exit"])),
    ("reboot",   "Reboot",    "system-reboot",
     lambda: spawn(["systemctl", "reboot"])),
    ("shutdown", "Shut down", "system-shutdown",
     lambda: spawn(["systemctl", "poweroff"])),
]


def _power_menu(with_back=False):
    items = [(label, icon, fn) for _, label, icon, fn in POWER_ITEMS]
    if with_back:
        return _run_submenu("power  ", "Power...", items)
    actions = {label: fn for label, _, fn in items}
    entries = [(label, icon) for label, icon, _ in items]
    choice = fuzzel("power  ", "Choose action...", entries)
    if choice in actions:
        actions[choice]()
    return False


def cmd_power(args):
    action = getattr(args, "action", None) or "menu"
    for key, _, _, fn in POWER_ITEMS:
        if action == key:
            fn()
            return
    _power_menu(with_back=False)


# ── OSD (volume & brightness via swaync progress notification) ───────────────

def _osd_notify(tag, icon, label, value, muted=False):
    if not shutil.which("notify-send"):
        return
    title = f"{icon}  {label}"
    cmd = [
        "notify-send", "-a", "yarch", "-t", "1400",
        "-h", f"string:x-canonical-private-synchronous:yarch-osd-{tag}",
        "-h", f"int:value:{0 if muted else max(0, min(100, int(value)))}",
        title,
    ]
    quiet(cmd)


def _wpctl_volume():
    r = subprocess.run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"],
                       capture_output=True, text=True, timeout=3)
    if r.returncode != 0:
        return None, False
    text = r.stdout.strip()
    m = re.search(r"([0-9]+(?:\.[0-9]+)?)", text)
    pct = round(float(m.group(1)) * 100) if m else 0
    return pct, "MUTED" in text.upper()


def _osd_volume(delta):
    if not shutil.which("wpctl"):
        return
    if delta == "mute":
        quiet(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"])
    elif delta:
        arg = delta
        if delta.startswith("+"):
            arg = delta[1:] + "+"
        elif delta.startswith("-"):
            arg = delta[1:] + "-"
        quiet(["wpctl", "set-volume", "-l", "1", "@DEFAULT_AUDIO_SINK@", arg])
    pct, muted = _wpctl_volume()
    if pct is None:
        return
    if muted or pct == 0:
        icon = "󰝟"
        label = "Muted" if muted else "Volume  0%"
    else:
        icon = "󰕿" if pct < 34 else ("󰖀" if pct < 67 else "󰕾")
        label = f"Volume  {pct}%"
    _osd_notify("volume", icon, label, pct, muted=muted)


def _osd_brightness(delta):
    if not shutil.which("brightnessctl"):
        return
    if delta:
        arg = delta
        if delta.startswith("+"):
            arg = delta[1:] + "+"
        elif delta.startswith("-"):
            arg = delta[1:] + "-"
        r = quiet(["brightnessctl", "set", arg])
        if not r or r.returncode != 0:
            return
    r = subprocess.run(["brightnessctl", "-m"], capture_output=True, text=True, timeout=3)
    if r.returncode != 0:
        return
    parts = r.stdout.strip().split(",")
    pct = int(parts[3].rstrip("%")) if len(parts) >= 4 and parts[3].rstrip("%").isdigit() else 0
    icon = "󰃞" if pct < 34 else ("󰃟" if pct < 67 else "󰃠")
    _osd_notify("brightness", icon, f"Brightness  {pct}%", pct)


def cmd_osd(args):
    if args.kind == "volume":
        _osd_volume(args.delta or "")
    elif args.kind == "brightness":
        _osd_brightness(args.delta or "")


# ── live searchable keybinds ──────────────────────────────────────────────────

MOD_BITS = ((64, "SUPER"), (4, "CTRL"), (8, "ALT"), (1, "SHIFT"))
KEY_NAMES = {
    "slash": "/", "period": ".", "comma": ",", "grave": "`", "minus": "-",
    "equal": "=", "Return": "Enter", "Escape": "Esc", "space": "Space",
    "left": "Left", "right": "Right", "up": "Up", "down": "Down",
    "mouse_down": "Scroll Down", "mouse_up": "Scroll Up",
    "XF86AudioRaiseVolume": "Vol +", "XF86AudioLowerVolume": "Vol -",
    "XF86AudioMute": "Mute", "XF86AudioPlay": "Play / Pause",
    "XF86AudioNext": "Next Track", "XF86AudioPrev": "Prev Track",
    "XF86MonBrightnessUp": "Bright +", "XF86MonBrightnessDown": "Bright -",
}
DIR_WORDS = {"l": "left", "r": "right", "u": "up", "d": "down",
             "left": "left", "right": "right", "up": "up", "down": "down"}
LUA_DISPATCH_LABELS = {
    "close": "Close active window",
    "fullscreen": "Toggle fullscreen / maximize",
    "float": "Toggle floating window",
    "pseudo": "Toggle pseudo-tiling",
    "layout": "Toggle split direction",
    "focus": "Focus window or workspace",
    "move": "Move window",
    "resize": "Resize window",
    "exit": "Log out of Hyprland",
    "toggle_special": "Toggle scratchpad",
}
EXEC_LABELS = (
    ("fuzzel", "App launcher"),
    ("yarch menu", "Open Yarch menu"),
    ("yarch keybinds", "Search keybinds"),
    ("yarch theme menu", "Choose theme"),
    ("yarch theme next", "Next theme"),
    ("yarch wallpaper menu", "Visual wallpaper picker"),
    ("yarch wallpaper next", "Next wallpaper"),
    ("yarch power", "Power menu"),
    ("yarch osd volume +", "Volume up"),
    ("yarch osd volume -", "Volume down"),
    ("yarch osd volume mute", "Mute / unmute audio"),
    ("yarch osd brightness +", "Brightness up"),
    ("yarch osd brightness -", "Brightness down"),
    ("nmtui", "Wi-Fi manager"),
    ("blueman-manager", "Bluetooth manager"),
    ("swaync-client", "Toggle notification center"),
    ("hyprpicker", "Pick colour from screen"),
    ("loginctl lock-session", "Lock screen"),
    ("satty", "Screenshot region (annotate)"),
    ("grim - | wl-copy", "Screenshot full screen (copy)"),
    ("playerctl play-pause", "Media play / pause"),
    ("playerctl next", "Next media track"),
    ("playerctl previous", "Previous media track"),
    ("clip-menu delete", "Delete clipboard entry"),
    ("clip-menu", "Clipboard history"),
    ("ghostty", "Open terminal"),
    ("firefox", "Open browser"),
    ("thunar", "Open file manager"),
)
FALLBACK_COMBOS = {
    "SUPER + Enter": "Open terminal",
    "SUPER + Space": "App launcher",
    "SUPER + D": "App launcher",
    "SUPER + E": "Open file manager",
    "SUPER + B": "Open browser",
    "SUPER + N": "Wi-Fi manager",
    "SUPER + M": "Bluetooth manager",
    "SUPER + SHIFT + N": "Toggle notification center",
    "SUPER + ALT + Space": "Open Yarch menu",
    "SUPER + /": "Search keybinds",
    "SUPER + T": "Choose theme",
    "SUPER + SHIFT + T": "Next theme",
    "SUPER + W": "Next wallpaper",
    "SUPER + SHIFT + W": "Visual wallpaper picker",
    "SUPER + .": "Pick colour from screen",
    "SUPER + Esc": "Lock screen",
    "SUPER + SHIFT + E": "Power menu",
    "SUPER + SHIFT + R": "Reload Hyprland and topbar",
    "SUPER + SHIFT + S": "Screenshot region (annotate)",
    "Print": "Screenshot region (annotate)",
    "SHIFT + Print": "Screenshot full screen (copy)",
    "SUPER + V": "Clipboard history",
    "SUPER + C": "Clipboard history",
    "SUPER + SHIFT + C": "Delete clipboard entry",
    "SUPER + F": "Toggle fullscreen",
    "SUPER + SHIFT + M": "Toggle maximize",
    "SUPER + Left": "Focus window left",
    "SUPER + Right": "Focus window right",
    "SUPER + Up": "Focus window up",
    "SUPER + Down": "Focus window down",
    "SUPER + H": "Focus window left",
    "SUPER + L": "Focus window right",
    "SUPER + K": "Focus window up",
    "SUPER + SHIFT + Left": "Move window left",
    "SUPER + SHIFT + Right": "Move window right",
    "SUPER + SHIFT + Up": "Move window up",
    "SUPER + SHIFT + Down": "Move window down",
    "SUPER + CTRL + Left": "Resize window narrower",
    "SUPER + CTRL + Right": "Resize window wider",
    "SUPER + CTRL + Up": "Resize window shorter",
    "SUPER + CTRL + Down": "Resize window taller",
    "SUPER + `": "Toggle scratchpad",
    "SUPER + SHIFT + `": "Move window to scratchpad",
    "SUPER + Scroll Down": "Next workspace",
    "SUPER + Scroll Up": "Previous workspace",
    **{f"SUPER + {i}": f"Switch to workspace {i}" for i in range(1, 10)},
    **{f"SUPER + SHIFT + {i}": f"Move window to workspace {i}" for i in range(1, 10)},
    "Vol +": "Volume up (+5%)",
    "Vol -": "Volume down (-5%)",
    "Mute": "Mute / unmute audio",
    "Bright +": "Brightness up (+5%)",
    "Bright -": "Brightness down (-5%)",
    "Play / Pause": "Media play / pause",
    "Next Track": "Next media track",
    "Prev Track": "Previous media track",
}


def _format_combo(modmask, key):
    mods = [name for bit, name in MOD_BITS if modmask & bit]
    pretty = KEY_NAMES.get(key, key)
    return " + ".join([*mods, pretty]) if mods else pretty


def _describe_bind(b, combo):
    desc = (b.get("description") or "").strip()
    if desc:
        return desc
    disp = (b.get("dispatcher") or "").strip()
    arg = (b.get("arg") or "").strip()
    if disp == "exec":
        for needle, label in EXEC_LABELS:
            if needle in arg:
                return label
        if "/bin/yarch " in arg:
            return "yarch " + arg.split("/bin/yarch ", 1)[1]
        return arg or "Run command"
    if disp == "killactive":
        return "Close active window"
    if disp == "fullscreen":
        return "Toggle maximize" if arg == "1" else "Toggle fullscreen"
    if disp == "togglefloating":
        return "Toggle floating window"
    if disp == "pseudo":
        return "Toggle pseudo-tiling"
    if disp == "layoutmsg" and "togglesplit" in arg:
        return "Toggle split direction"
    if disp == "movefocus":
        return f"Focus window {DIR_WORDS.get(arg, arg)}"
    if disp == "movewindow":
        return f"Move window {DIR_WORDS.get(arg, arg)}"
    if disp == "resizeactive":
        return "Resize active window"
    if disp == "workspace":
        return f"Switch to workspace {arg}"
    if disp == "movetoworkspace":
        return f"Move window to workspace {arg}"
    if disp == "togglespecialworkspace":
        return f"Toggle scratchpad ({arg})" if arg else "Toggle scratchpad"
    if disp.startswith("HL.Dispatcher(") and disp.endswith(")"):
        name = disp[len("HL.Dispatcher("):-1]
        if combo in FALLBACK_COMBOS:
            return FALLBACK_COMBOS[combo]
        if name in LUA_DISPATCH_LABELS:
            return LUA_DISPATCH_LABELS[name]
        return f"{name.replace('_', ' ').capitalize()}"
    if disp.startswith("function:"):
        return FALLBACK_COMBOS.get(combo, "Custom Hyprland Lua action")
    return FALLBACK_COMBOS.get(combo, f"{disp} {arg}".strip() if arg else disp)


def _keybind_icon_and_rank(desc):
    low = desc.lower()
    if any(k in low for k in ("yarch menu", "keybind", "launcher")):
        return "preferences-system", 0
    if any(k in low for k in ("terminal", "browser", "file manager", "clipboard")):
        icon = ("utilities-terminal" if "terminal" in low else
                "edit-copy" if "clipboard" in low else "applications-system")
        return icon, 1
    if "theme" in low:
        return "preferences-desktop-theme", 2
    if "wallpaper" in low:
        return "preferences-desktop-wallpaper", 2
    if "screenshot" in low:
        return "applets-screenshooter", 3
    if "colour" in low or "color" in low:
        return "color-picker", 3
    if "wi-fi" in low or "wifi" in low:
        return "network-wireless", 4
    if "bluetooth" in low:
        return "bluetooth", 4
    if any(k in low for k in ("lock", "power", "log out")):
        return "system-lock-screen" if "lock" in low else "system-shutdown", 4
    if "reload" in low:
        return "view-refresh", 4
    if any(k in low for k in ("volume", "mute", "media", "track")):
        return "audio-speakers", 5
    if "brightness" in low:
        return "preferences-desktop-display", 5
    if any(k in low for k in ("workspace", "scratchpad")):
        return "preferences-desktop-display", 7
    return "input-keyboard", 6


def cmd_keybinds(args):
    if not (os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl")):
        from yarch_cli.apply import WELCOME
        print(WELCOME)
        return
    r = subprocess.run(["hyprctl", "binds", "-j"], capture_output=True, text=True, timeout=5)
    if r.returncode != 0:
        raise Problem("could not query Hyprland keybinds")
    binds = json.loads(r.stdout)
    rows, seen = [], set()
    for b in binds:
        key = b.get("key") or ""
        if not key or key.startswith("mouse:"):
            continue
        combo = _format_combo(int(b.get("modmask", 0)), key)
        if combo in seen:
            continue
        seen.add(combo)
        desc = _describe_bind(b, combo)
        icon, rank = _keybind_icon_and_rank(desc)
        disp = (b.get("dispatcher") or "").strip()
        arg = (b.get("arg") or "").strip()
        rows.append((rank, combo, desc, icon, disp, arg))
    rows.sort(key=lambda x: (x[0], x[2].lower(), x[1]))
    entries, actions = [], {}
    for _, combo, desc, icon, disp, arg in rows:
        label = f"{desc:<34}  {combo}"
        actions[label] = (disp, arg)
        entries.append((label, icon))
    choice = fuzzel("keys  ", "Search shortcuts...", entries,
                    extra_args=["--width", "66", "--lines", "18"])
    if choice in actions:
        disp, arg = actions[choice]
        if disp and not disp.startswith(("HL.Dispatcher(", "function:")):
            quiet(["hyprctl", "dispatch", disp, arg] if arg else ["hyprctl", "dispatch", disp])


# ── hierarchical Yarch menu (Omarchy-inspired, with Papirus icons & submenus) ─

def _run_submenu(prompt, placeholder, items):
    """Show a submenu with Papirus icons and a Back entry; returns True to go back."""
    actions, entries = {}, []
    for label, icon, fn in items:
        actions[label] = fn
        entries.append((label, icon))
    actions["Back"] = "__back__"
    entries.append(("Back", "go-previous"))
    choice = fuzzel(prompt, placeholder, entries)
    if not choice:
        return False
    action = actions.get(choice)
    if action == "__back__":
        return True
    if callable(action):
        return bool(action())
    return False


def _menu_appearance():
    return _run_submenu("appearance  ", "Theme & wallpaper...", [
        ("Theme  ·  pick palette & style", "preferences-desktop-theme",
         lambda: cmd_theme(argparse.Namespace(action="menu", name=None))),
        ("Wallpaper  ·  visual grid", "preferences-desktop-wallpaper",
         lambda: cmd_wallpaper(argparse.Namespace(action="menu", name=None, all=False, fuzzel=False))),
        ("All wallpapers  ·  themes & personal", "image-x-generic",
         lambda: cmd_wallpaper(argparse.Namespace(action="menu", name=None, all=True, fuzzel=False))),
        ("Random wallpaper", "media-playlist-shuffle",
         lambda: cmd_wallpaper(argparse.Namespace(action="random", name=None))),
        ("Next theme", "media-skip-forward",
         lambda: cmd_theme(argparse.Namespace(action="next", name=None))),
        ("Next wallpaper", "media-skip-forward",
         lambda: cmd_wallpaper(argparse.Namespace(action="next", name=None))),
    ])


def _menu_capture():
    shot_region = 'grim -g "$(slurp -d)" - | satty -f - --copy-command wl-copy --early-exit'
    shot_screen = 'grim - | wl-copy && notify-send -a yarch -t 1500 "Screenshot copied"'
    return _run_submenu("capture  ", "Screenshots & colour picker...", [
        ("Screenshot region  ·  select & annotate", "applets-screenshooter",
         lambda: spawn(["sh", "-c", shot_region])),
        ("Screenshot full screen  ·  copy", "accessories-screenshot",
         lambda: spawn(["sh", "-c", shot_screen])),
        ("Colour picker  ·  copy hex", "color-picker",
         lambda: spawn(["hyprpicker", "-a"])),
    ])


def _menu_setup():
    return _run_submenu("setup  ", "Connections, audio & shortcuts...", [
        ("Wi-Fi  ·  connect to a network", "network-wireless",
         lambda: spawn(["ghostty", "--class=dev.yarch.wifi", "-e", "nmtui-connect"])),
        ("Bluetooth  ·  manage devices", "bluetooth",
         lambda: spawn(["blueman-manager"])),
        ("Audio  ·  volume & outputs", "audio-speakers",
         lambda: spawn(["pavucontrol"])),
        ("Keyboard layout  ·  US by default", "input-keyboard",
         lambda: in_terminal("keyboard", "menu")),
        ("Keybinds  ·  search shortcuts", "input-keyboard",
         lambda: cmd_keybinds(argparse.Namespace())),
    ])


def _menu_install():
    return _run_submenu("install  ", "Apps & plugins...", [
        ("Recommended apps  ·  by category", "system-software-install",
         lambda: cmd_apps(argparse.Namespace(action="menu", apps=[]))),
        ("ArtCraft  ·  creative apps", "applications-graphics",
         lambda: cmd_artcraft(argparse.Namespace(action="menu", apps=[], reinstall=False))),
        ("Plugins  ·  list available", "plugins",
         lambda: in_terminal("plugin", "list")),
    ])


def _menu_system():
    from yarch_cli.apply import cmd_bar
    return _run_submenu("system  ", "Updates, diagnostics & bars...", [
        ("Update  ·  snapshot & system upgrade", "system-software-update",
         lambda: in_terminal("update")),
        ("Doctor  ·  check desktop health", "utilities-terminal",
         lambda: in_terminal("doctor")),
        ("Restart bars", "view-refresh",
         lambda: cmd_bar(argparse.Namespace(action="restart"))),
        ("Welcome sheet", "dialog-information",
         lambda: in_terminal("welcome")),
    ])


def cmd_menu(args):
    """The Yarch menu (SUPER+ALT+Space): hierarchical hub with icons and submenus."""
    top = [
        ("Appearance  ·  theme, wallpaper  ›",       "preferences-desktop-theme", _menu_appearance),
        ("Capture  ·  screenshot, colour picker  ›", "applets-screenshooter",    _menu_capture),
        ("Setup  ·  wi-fi, bluetooth, audio  ›",     "preferences-system",       _menu_setup),
        ("Install  ·  apps, ArtCraft, plugins  ›",   "system-software-install",  _menu_install),
        ("Keybinds  ·  search shortcuts",            "input-keyboard",
         lambda: cmd_keybinds(argparse.Namespace())),
        ("System  ·  update, doctor, bars  ›",       "applications-system",      _menu_system),
        ("Power  ·  lock, suspend, shut down  ›",    "system-shutdown",
         lambda: _power_menu(with_back=True)),
    ]
    actions = {label: fn for label, _, fn in top}
    entries = [(label, icon) for label, icon, _ in top]
    while True:
        choice = fuzzel("yarch  ", "Menu...", entries)
        if choice not in actions:
            return
        go_back = actions[choice]()
        if not go_back:
            return
