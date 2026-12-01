from yarch_cli.core import *

class Plugin:
    def __init__(self, name, path, url=None):
        self.name, self.dir, self.url = name, path, url
        manifest = path / "plugin.toml"
        if not manifest.is_file():
            raise Problem(f"plugin '{name}': missing {manifest}")
        try:
            self.meta = tomllib.loads(manifest.read_text())
        except tomllib.TOMLDecodeError as e:
            raise Problem(f"{manifest}: invalid TOML ({e})")
        self.description = self.meta.get("description", "")
        self.packages = list(self.meta.get("packages", []))
        self.bin = list(self.meta.get("bin", []))
        self.waybar = list(self.meta.get("waybar", []))
        for w in self.waybar:
            if "module" not in w:
                raise Problem(f"{manifest}: [[waybar]] without 'module'")
            w.setdefault("bar", "main")
            w.setdefault("slot", "right")
            if w["slot"] not in SLOTS:
                raise Problem(f"{manifest}: invalid slot '{w['slot']}', use {'/'.join(SLOTS)}")

    @property
    def hypr(self):
        f = self.dir / "hypr.lua"
        return f if f.is_file() else None

    @property
    def css(self):
        f = self.dir / "waybar.css"
        return f if f.is_file() else None

    def waybar_defs(self):
        f = self.dir / "waybar.jsonc"
        if not f.is_file():
            return {}
        text = f.read_text().replace("@plugin@", str(self.dir))
        defs = parse_jsonc(text, str(f))
        if not isinstance(defs, dict):
            raise Problem(f"{f}: must be an object {{ \"module\": {{...}} }}")
        return defs


def plugin_dir(name):
    for base in PLUGIN_DIRS:
        if (base / name / "plugin.toml").is_file():
            return base / name
    return None


def available():
    names = set()
    for base in PLUGIN_DIRS:
        if base.is_dir():
            names.update(p.name for p in base.iterdir() if (p / "plugin.toml").is_file())
    return sorted(names)


def registry_entry(plugin_id):
    try:
        data = json.loads(REGISTRY.read_text())
    except (OSError, ValueError):
        raise Problem(f"cannot read the plugin registry at {REGISTRY}")
    for entry in data.get("plugins", []):
        if entry.get("id") == plugin_id:
            return entry
    raise Problem(f"'{plugin_id}' is not in the plugin registry")


def read_enabled():
    """List of [(name, url|None)] in file order; the order decides the position in the bar."""
    entries = []
    if ENABLED.is_file():
        for line in ENABLED.read_text().splitlines():
            line = line.split("#", 1)[0].split()
            if line:
                entries.append((line[0], line[1] if len(line) > 1 else None))
    return entries


def write_enabled(entries):
    ENABLED.parent.mkdir(parents=True, exist_ok=True)
    head = "# Enabled yarch plugins, one per line: <name> [git-url]\n"
    body = "".join(f"{n} {u}\n" if u else f"{n}\n" for n, u in entries)
    ENABLED.write_text(head + body)


def clone(name, source):
    """Fetch a plugin into vendor/. `source` is a git URL, or `registry:<id>` for a registry
    plugin, which is checked out at the commit the registry reviewed (never at HEAD)."""
    VENDOR.mkdir(parents=True, exist_ok=True)
    target = VENDOR / name
    if source.startswith("registry:"):
        entry = registry_entry(source.removeprefix("registry:"))
        info(f"fetching {entry['id']} at {entry['commit'][:12]}")
        steps = [["git", "init", "-q", str(target)],
                 ["git", "-C", str(target), "fetch", "-q", "--depth", "1", entry["repo"], entry["commit"]],
                 ["git", "-C", str(target), "checkout", "-q", "FETCH_HEAD"]]
    else:
        info(f"cloning {source}")
        steps = [["git", "clone", "-q", "--depth", "1", source, str(target)]]
    for step in steps:
        if subprocess.run(step).returncode != 0:
            shutil.rmtree(target, ignore_errors=True)
            raise Problem(f"could not fetch {source}")


def load_enabled(strict=True):
    """Load the enabled plugins. With strict=False, also return the errors."""
    plugins, errors = [], []
    for name, url in read_enabled():
        try:
            path = plugin_dir(name)
            if path is None and url:
                clone(name, url)
                path = plugin_dir(name)
            if path is None:
                raise Problem(f"plugin '{name}' is enabled but not found in {' or '.join(str(d) for d in PLUGIN_DIRS[:2])}")
            plugins.append(Plugin(name, path, url))
        except Problem as e:
            if strict:
                raise
            errors.append(str(e))
    return (plugins, errors) if not strict else plugins


def missing_packages(pkgs):
    if not pkgs or not shutil.which("pacman"):
        return []
    r = subprocess.run(["pacman", "-T", *pkgs], capture_output=True, text=True)
    return r.stdout.split()


# ── themes ────────────────────────────────────────────────────────────────────

# Colours every theme defines in [colors]. They become @define-color in the waybar and
# swaync CSS, and the fuzzel, GTK and Qt palettes are derived from them.

def cmd_list(args):
    enabled = dict(read_enabled())
    names = sorted(set(available()) | set(enabled))
    if not names:
        info("no plugins found")
        return
    width = max(len(n) for n in names)
    for name in names:
        path = plugin_dir(name)
        try:
            desc = Plugin(name, path).description if path else "(not installed)"
        except Problem as e:
            desc = f"(broken: {e})"
        mark = "●" if name in enabled else "○"
        origin = "  [git]" if path and path.parent == VENDOR else ""
        print(f"{mark} {name:<{width}}  {desc}{origin}")


def name_from_url(url):
    name = url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git").removeprefix("yarch-")
    name = name.lower()
    if not NAME_RE.match(name):
        raise Problem(f"could not derive a plugin name from '{url}'")
    return name


def cmd_add(args):
    entries = read_enabled()
    target = args.plugin
    is_url = "://" in target or target.startswith("git@")
    if is_url:
        name, url = name_from_url(target), target
        warn("installing from a URL: this code is not reviewed by the registry and runs as you")
    elif plugin_dir(target) is None and re.fullmatch(r"[a-z0-9-]+\.[a-z0-9_-]+", target):
        name, url, is_url = registry_entry(target)["name"], f"registry:{target}", True
    else:
        name, url = target, None
    if name in dict(entries):
        info(f"'{name}' is already enabled")
    else:
        if is_url and plugin_dir(name) is None:
            clone(name, url)
        path = plugin_dir(name)
        if path is None:
            raise Problem(f"plugin '{name}' does not exist. Available: {', '.join(available()) or 'none'}")
        plugin = Plugin(name, path, url)
        missing = missing_packages(plugin.packages)
        if missing:
            if sys.stdin.isatty():
                helper = shutil.which("yay")   # covers the AUR
                subprocess.run([helper, "-S", "--needed", *missing] if helper
                               else ["sudo", "pacman", "-S", "--needed", *missing])
                missing = missing_packages(plugin.packages)
            if missing:
                warn(f"missing packages for '{name}': {' '.join(missing)}")
        entries.append((name, url))
        write_enabled(entries)
        info(f"'{name}' enabled")
    from yarch_cli.apply import apply
    apply(reload=not args.no_reload)


def cmd_remove(args):
    entries = read_enabled()
    if args.plugin not in dict(entries):
        raise Problem(f"'{args.plugin}' is not enabled")
    write_enabled([e for e in entries if e[0] != args.plugin])
    vendored = VENDOR / args.plugin
    if vendored.is_dir():
        shutil.rmtree(vendored)
    info(f"'{args.plugin}' disabled")
    from yarch_cli.apply import apply
    apply(reload=not args.no_reload)


def cmd_new(args):
    name = args.plugin
    if not NAME_RE.match(name):
        raise Problem("plugin name: lowercase letters, digits, '-' and '_'")
    if plugin_dir(name):
        raise Problem(f"plugin '{name}' already exists in {plugin_dir(name)}")
    d = USER / "plugins" / name      # new plugins are the user's own
    (d / "bin").mkdir(parents=True)
    css_id = "custom-" + name
    (d / "plugin.toml").write_text(f'''description = "{args.description or name}"
packages = ["jq"]        # pacman packages the plugin needs
# bin = ["{name}"]       # scripts in bin/ to expose in ~/.local/bin

[[waybar]]
bar = "{args.bar}"            # main = config.jsonc; or the name of another *.jsonc bar
slot = "{args.slot}"          # left | center | right
module = "custom/{name}"
# before = "cpu"         # or after = "...": position relative to another module
''')
    (d / "waybar.jsonc").write_text(f'''// waybar module definitions. @plugin@ becomes the path of this folder.
{{
  "custom/{name}": {{
    "exec": "@plugin@/bin/{name}",
    "return-type": "json",
    "interval": 60
  }}
}}
''')
    (d / "waybar.css").write_text(f"#{css_id} {{\n  padding: 0 9px;\n  color: #b9b7cf;\n}}\n")
    script = d / "bin" / name
    script.write_text(f'''#!/usr/bin/env bash
# Output in waybar's JSON format: text, tooltip, class.
jq -cn --arg text "{name}" --arg tooltip "plugin {name}" '{{text: $text, tooltip: $tooltip, class: "ok"}}'
''')
    script.chmod(0o755)
    info(f"created {d}")
    print(f"  edit bin/{name}, then: yarch plugin add {name}")
    print("  Hyprland binds and rules: create a hypr.lua in the plugin folder")


def cmd_plugin_update(args):
    """Refresh vendored plugins: URL plugins fast-forward, registry plugins move to the pinned commit."""
    targets = [(n, u) for n, u in read_enabled() if u and (not args.plugin or n == args.plugin)]
    if not targets:
        info("no vendored plugins to update")
        return
    for name, source in targets:
        if source.startswith("registry:"):
            shutil.rmtree(VENDOR / name, ignore_errors=True)
            clone(name, source)
        else:
            subprocess.run(["git", "-C", str(VENDOR / name), "pull", "--ff-only"])
    from yarch_cli.apply import apply
    apply()


