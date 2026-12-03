import argparse
import configparser
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

HOME = Path.home()


def xdg(var, default):
    return Path(os.environ.get(var) or HOME / default)


CONFIG = Path(os.environ["YARCH_CONFIG_DIR"]) if os.environ.get("YARCH_CONFIG_DIR") else xdg("XDG_CONFIG_HOME", ".config")
DATA = xdg("XDG_DATA_HOME", ".local/share")
STATE = Path(os.environ["YARCH_STATE_DIR"]) if os.environ.get("YARCH_STATE_DIR") else xdg("XDG_STATE_HOME", ".local/state") / "yarch"


def project_root():
    """The project checkout: $YARCH_PATH, else the repo this script lives in."""
    if os.environ.get("YARCH_PATH"):
        return Path(os.environ["YARCH_PATH"])
    here = Path(os.path.realpath(__file__)).parent.parent.parent
    return here if (here / "default").is_dir() else DATA / "yarch"


ROOT = project_root()                 # project layer: defaults, built-in plugins and themes
USER = CONFIG / "yarch"               # user layer: choices, own plugins and themes, hooks
PACKAGED = not os.access(ROOT, os.W_OK)   # installed by pacman (/usr/share/yarch), not a checkout
# plugins cloned from a URL or from the registry: next to the checkout, or in the user's
# data directory when the project layer belongs to the package manager
VENDOR = DATA / "yarch" / "vendor" if PACKAGED else ROOT / "vendor"
PLUGIN_DIRS = (USER / "plugins", ROOT / "plugins", VENDOR)
THEME_DIRS = (USER / "themes", ROOT / "themes")
REGISTRY = ROOT / "registry" / "registry.json"
MIGRATIONS = ROOT / "migrations"
ENABLED = USER / "plugins.txt"
ARTCRAFT = ROOT / "install" / "artcraft.apps"   # catalogue of optional ArtCraft apps
APPS = ROOT / "install" / "apps.apps"           # recommended apps, by category (the menu)
AGENT_SKILLS = ROOT / "agents" / "claude" / "skills"
CACHE = xdg("XDG_CACHE_HOME", ".cache") / "yarch"


def base_file(app, name):
    """A base config file: the user's ~/.config/<app>/<name> if present, else the project default."""
    for candidate in (CONFIG / app / name, ROOT / "default" / app / name):
        if candidate.is_file():
            return candidate
    return None
WAYBAR_OUT = STATE / "waybar"
HYPR_OUT = STATE / "hypr" / "plugins.lua"
LINKS = STATE / "links.json"
BIN = HOME / ".local" / "bin"
HYPR_CONF = CONFIG / "hypr" / "hyprland.lua"

THEME_FILE = USER / "theme"
THEME_OUT = STATE / "theme.json"
HYPR_THEME_OUT = STATE / "hypr" / "theme.lua"
HYPRLOCK_OUT = STATE / "hypr" / "hyprlock.conf"
STARSHIP_OUT = STATE / "starship.toml"
BTOP_OUT = STATE / "btop" / "yarch.theme"
WALLPAPER = STATE / "wallpaper.png"
WALLPAPERS = STATE / "wallpapers.json"
USER_WALLPAPERS = USER / "wallpapers"
PICTURES_WALLPAPERS = HOME / "Pictures" / "wallpapers"
THUMB_CACHE = CACHE / "thumbs"
SWATCH_CACHE = CACHE / "swatches"
FUZZEL_OUT = STATE / "fuzzel" / "fuzzel.ini"
SWAYNC_OUT = STATE / "swaync" / "style.css"
IMAGES = (".png", ".jpg", ".jpeg", ".webp", ".gif")

SLOTS = ("left", "center", "right")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


class Problem(Exception):
    pass


def warn(msg):
    print(f"yarch: warning: {msg}", file=sys.stderr)


def info(msg):
    print(f"yarch: {msg}")


# ── JSONC ─────────────────────────────────────────────────────────────────────

def parse_jsonc(text, origin):
    """JSON with // and /* */ comments and trailing commas, as waybar accepts it."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
        elif c == ",":
            j = i + 1
            while j < n and text[j].isspace():
                j += 1
            if j < n and text[j] in "}]" :
                i += 1          # trailing comma
            else:
                out.append(c)
                i += 1
        else:
            out.append(c)
            i += 1
    try:
        return json.loads("".join(out))
    except json.JSONDecodeError as e:
        raise Problem(f"{origin}: invalid JSON ({e})")


# ── plugins ───────────────────────────────────────────────────────────────────

def deep_merge(base, over):
    out = dict(base)
    for key, value in over.items():
        out[key] = deep_merge(out[key], value) if isinstance(value, dict) and isinstance(out.get(key), dict) else value
    return out


def procs(name):
    """{pid: argv} of the processes with this name."""
    found = {}
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit():
            continue
        try:
            args = (proc / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if args and os.path.basename(args[0]) == name.encode():
            found[int(proc.name)] = [a.decode(errors="replace") for a in args]
    return found


def spawn(cmd):
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def quiet(cmd, **kw):
    try:
        return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, **kw)
    except (OSError, subprocess.SubprocessError):
        return None


def fuzzel(prompt, placeholder, options, extra_args=None):
    lines = []
    for item in options:
        if isinstance(item, tuple):
            label, icon = item
            lines.append(f"{label}\0icon\x1f{icon}" if icon else label)
        else:
            lines.append(item)
    cmd = ["fuzzel", "--config", str(FUZZEL_OUT), "--dmenu", "--prompt", prompt,
           "--placeholder", placeholder, "--match-mode=fzf", "--minimal-lines"]
    if extra_args:
        cmd.extend(extra_args)
    r = subprocess.run(cmd, input="\n".join(lines), capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


# ── generation ────────────────────────────────────────────────────────────────

def run_hook(event):
    """Run the user's ~/.config/yarch/hooks/<event> and <event>.d/*. A failing hook never stops yarch."""
    hooks = [USER / "hooks" / event]
    extra = USER / "hooks" / f"{event}.d"
    if extra.is_dir():
        hooks += sorted(extra.iterdir())
    for hook in hooks:
        if hook.is_file() and os.access(hook, os.X_OK) and hook.suffix != ".sample":
            try:
                if subprocess.run([str(hook)], env={**os.environ, "YARCH_PATH": str(ROOT)}).returncode != 0:
                    warn(f"hook {hook} failed")
            except OSError as e:
                warn(f"hook {hook}: {e}")


def cmd_hook(args):
    run_hook(args.event)


def version():
    try:
        number = (ROOT / "version").read_text().strip()
    except OSError:
        number = "unknown"
    r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                       capture_output=True, text=True)
    return f"{number} ({r.stdout.strip()})" if r.returncode == 0 and r.stdout.strip() else number


def cmd_version(args):
    print(version())


def in_terminal(*command):
    """Run a yarch subcommand in a new terminal that stays open until Enter is pressed."""
    if not shutil.which("ghostty"):
        raise Problem("ghostty is not installed: run it in a terminal: yarch " + " ".join(command))
    me = shlex.quote(str(ROOT / "bin" / "yarch"))
    script = f"{me} {' '.join(shlex.quote(c) for c in command)}; printf '\\nPress Enter to close. '; read _"
    subprocess.Popen(["ghostty", "--class=dev.yarch.menu", "-e", "sh", "-c", script], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


