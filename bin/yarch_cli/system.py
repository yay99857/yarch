from yarch_cli.core import *
from yarch_cli.apply import SESSION_LOG, apply, bar_commands, bars, build, in_session, running_bars
from yarch_cli.apps import artcraft_catalog, artcraft_installed, package_installed
from yarch_cli.plugins import load_enabled, missing_packages, cmd_plugin_update
from yarch_cli.themes import current_theme

def migration_marks():
    return STATE / "migrations"


def pending_migrations():
    if not MIGRATIONS.is_dir():
        return []
    return [m for m in sorted(MIGRATIONS.glob("*.sh")) if not (migration_marks() / m.name).exists()]


def cmd_migrate(args):
    """Run migrations/<unix-ts>.sh not yet marked as done for this user. Exit status 75 from a
    migration means "not now": it stays pending and the run continues."""
    pending = pending_migrations()
    if args.pending:
        for m in pending:
            print(m.name)
        return
    migration_marks().mkdir(parents=True, exist_ok=True)
    if args.seed:                     # fresh install: nothing to migrate from
        for m in pending:
            (migration_marks() / m.name).touch()
        return
    for m in pending:
        info(f"migration {m.name}")
        code = subprocess.run(["bash", "-euo", "pipefail", str(m)],
                              env={**os.environ, "YARCH_PATH": str(ROOT)}).returncode
        if code == 75:
            warn(f"{m.name} deferred")
            continue
        if code != 0:
            raise Problem(f"migration {m.name} failed with status {code}; fix it and run `yarch migrate`")
        (migration_marks() / m.name).touch()


def refresh_keyrings():
    """Update the pacman keyrings before an upgrade.

    An archlinux-keyring older than the mirrors is the usual cause of "unknown key" from
    `pacman -Syu`, and the [yarch] key lives in its own package: import both instead of
    leaving the user with a failed update."""
    if not shutil.which("pacman"):
        return
    sudo = [] if os.geteuid() == 0 else ["sudo"]
    # The keys that ship with archlinux-keyring and yarch-keyring can be trusted again
    # without the network, which is what gets an "unknown key" upgrade moving.
    keys = ["archlinux"]
    if Path("/usr/share/pacman/keyrings/yarch.gpg").is_file():
        keys.append("yarch")
    subprocess.run([*sudo, "pacman-key", "--populate", *keys],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if package_installed("archlinux-keyring"):
        if subprocess.run([*sudo, "pacman", "-Sy", "--needed", "--noconfirm",
                           "archlinux-keyring"]).returncode != 0:
            warn("could not refresh archlinux-keyring; trying the upgrade anyway")


def cmd_update(args):
    """Update the project layer, then let the NEW code migrate and apply.
    A checkout is pulled; a packaged install upgrades the whole system with pacman
    (on Yarch a snapshot is taken first, see yarch-snapshot)."""
    before = version()
    if (ROOT / ".git").exists():
        if subprocess.run(["git", "-C", str(ROOT), "pull", "--ff-only"]).returncode != 0:
            raise Problem("git pull failed (local changes in the project checkout?)")
    elif PACKAGED and shutil.which("pacman"):
        refresh_keyrings()
        cmd = ["pacman", "-Syu"]
        if subprocess.run(cmd if os.geteuid() == 0 else ["sudo", *cmd]).returncode != 0:
            raise Problem("pacman -Syu failed; nothing else was changed. If it mentions an "
                          "unknown key: sudo pacman-key --init && sudo pacman-key --populate "
                          "archlinux yarch")
    else:
        raise Problem(f"{ROOT} is neither a git checkout nor a packaged install; nothing to update")
    me = str(ROOT / "bin" / "yarch")
    for step in (["migrate"], ["apply"], ["hook", "post-update"]):
        if subprocess.run([me, *step]).returncode != 0:
            raise Problem(f"`yarch {' '.join(step)}` failed after the update")
    info(f"{before} -> {version()}")


def cmd_dotfiles(args):
    """Personal configuration lives in the user's own repo; yarch only records and applies it."""
    record = USER / "dotfiles"
    if not args.url:
        print(record.read_text().strip() if record.is_file() else "no dotfiles repo set (yarch dotfiles <git-url>)")
        return
    if not shutil.which("chezmoi"):
        raise Problem("chezmoi is not installed (it is in install/packages/dev.packages)")
    USER.mkdir(parents=True, exist_ok=True)
    record.write_text(args.url + "\n")
    if subprocess.run(["chezmoi", "init", "--apply", args.url]).returncode != 0:
        raise Problem("chezmoi could not apply the dotfiles repo")
    apply()


# ── ArtCraft apps (optional) ──────────────────────────────────────────────────

def claude_paths():
    """(config dir, config file) of Claude Code, honouring CLAUDE_CONFIG_DIR."""
    custom = os.environ.get("CLAUDE_CONFIG_DIR")
    if custom:
        return Path(custom), Path(custom) / ".claude.json"
    return HOME / ".claude", HOME / ".claude.json"


def agents_setup(force=False):
    """Give Claude Code the yarch skill and, for every installed ArtCraft app, the artcraft
    skill and the app's MCP server. Existing skills and servers are the user's: kept."""
    config_dir, config_file = claude_paths()
    apps = [app for app, _, _ in artcraft_catalog()
            if shutil.which(f"{app}-cli")] if ARTCRAFT.is_file() else []

    for src in sorted(AGENT_SKILLS.glob("*/SKILL.md")) if AGENT_SKILLS.is_dir() else []:
        name = src.parent.name
        if name == "artcraft" and not apps:
            continue
        dest = config_dir / "skills" / name / "SKILL.md"
        text = src.read_text()
        if dest.is_file() and dest.read_text() == text:
            continue
        if dest.exists() and not force:
            info(f"skill '{name}': kept your {dest} (yarch agents --force replaces it)")
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text)
        info(f"skill '{name}': written to {dest}")

    if not apps:
        return
    try:
        config = json.loads(config_file.read_text()) if config_file.is_file() else {}
        if not isinstance(config, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError) as e:
        warn(f"{config_file} is not readable JSON ({e}): MCP servers not registered")
        return
    servers = config.setdefault("mcpServers", {})
    added = []
    for app in apps:
        entry = {"type": "stdio", "command": f"{app}-cli", "args": ["mcp"]}
        if app not in servers or (force and servers[app] != entry):
            servers[app] = entry
            added.append(app)
    if added:
        tmp = config_file.with_name(config_file.name + ".yarch-tmp")
        config_file.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(config, indent=2) + "\n")
        tmp.replace(config_file)
        info(f"MCP servers registered in {config_file}: {', '.join(added)}")


def cmd_agents(args):
    agents_setup(force=args.force)


YARCH_KEY = "83C629F64D4744670E9EF2B8F03D2C700080CEE1"


def keyring_problem():
    """A [yarch] section that requires signatures needs the key in the keyring.

    This is the failure that turns `pacman -Syu` into "unknown key": catch it in doctor,
    where the fix can be printed, instead of during an update."""
    try:
        text = Path("/etc/pacman.conf").read_text()
    except OSError:
        return None
    section = re.search(r"^\[yarch\][^\n]*\n(.*?)(?=^\[|\Z)", text, re.M | re.S)
    if not section or "Required" not in section.group(1):
        return None
    if not Path("/usr/share/pacman/keyrings/yarch.gpg").is_file():
        return "[yarch] requires signatures but yarch-keyring is not installed " \
               "(sudo pacman -S yarch-keyring)"
    r = quiet(["pacman-key", "--list-keys", YARCH_KEY])
    if not (r and r.returncode == 0):
        return "the [yarch] signing key is missing from the keyring " \
               "(sudo pacman-key --populate yarch)"
    return None


def undefined_names():
    """Globals that a yarch_cli function loads but no module defines: a NameError waiting to
    happen, found without running the code."""
    import builtins, dis, importlib, pkgutil, types
    import yarch_cli

    def loads(code):
        for ins in dis.get_instructions(code):
            if ins.opname == "LOAD_GLOBAL":
                yield ins.argval
        for const in code.co_consts:
            if isinstance(const, types.CodeType):
                yield from loads(const)

    problems = []
    for info in pkgutil.iter_modules(yarch_cli.__path__):
        mod = importlib.import_module(f"yarch_cli.{info.name}")
        funcs = []
        for obj in vars(mod).values():
            if isinstance(obj, types.FunctionType) and obj.__module__ == mod.__name__:
                funcs.append((obj.__name__, obj.__code__))
            elif isinstance(obj, type) and obj.__module__ == mod.__name__:
                funcs += [(f"{obj.__name__}.{n}", v.__code__) for n, v in vars(obj).items()
                          if isinstance(v, types.FunctionType)]
        for name, code in funcs:
            for g in sorted(set(loads(code))):
                if g not in vars(mod) and not hasattr(builtins, g):
                    problems.append(f"yarch_cli/{info.name}.py: {name} uses '{g}', which is not defined")
    return problems


def cmd_doctor(args):
    problems = undefined_names()
    keyring = keyring_problem()
    if keyring:
        problems.append(keyring)
    if SESSION_LOG.is_file() and "Traceback" in SESSION_LOG.read_text():
        problems.append(f"the last login failed a step, see {SESSION_LOG}")
    plugins, errors = load_enabled(strict=False)
    problems += errors
    base = bars()
    if not base:
        problems.append("no base bar in default/waybar or ~/.config/waybar")
    for p in plugins:
        missing = missing_packages(p.packages)
        if missing:
            problems.append(f"plugin '{p.name}': missing packages {' '.join(missing)}")
        try:
            defs = p.waybar_defs()
        except Problem as e:
            problems.append(str(e))
            defs = {}
        for w in p.waybar:
            if w["bar"] not in base:
                problems.append(f"plugin '{p.name}': bar '{w['bar']}' does not exist")
            if w["module"] not in defs:
                problems.append(f"plugin '{p.name}': '{w['module']}' not defined in waybar.jsonc")
        if (p.dir / "bin").is_dir():
            for f in (p.dir / "bin").iterdir():
                if f.is_file() and not os.access(f, os.X_OK):
                    problems.append(f"plugin '{p.name}': bin/{f.name} is not executable")
    if not errors:
        try:
            for path, content in build(plugins, current_theme()).items():
                if not path.is_file() or path.read_text() != content:
                    problems.append(f"{path} is out of date, run `yarch apply`")
        except Problem as e:
            problems.append(str(e))
    if any(p.hypr for p in plugins):
        if not HYPR_CONF.is_file() or "yarch" not in HYPR_CONF.read_text():
            problems.append(f"{HYPR_CONF} does not load {HYPR_OUT}")
    if in_session():
        expected = {c[2] for c in bar_commands()}
        running = set(running_bars().values())
        if running != expected:
            problems.append("the running bars do not use the generated config, run `yarch bar restart`")
    for msg in problems:
        print(f"✗ {msg}")
    if not problems:
        print(f"✓ all good ({len(plugins)} plugin(s), {len(base)} bar(s))")
    return 1 if problems else 0


def cmd_dev(args):
    """Run a yarch command in an isolated temporary config/state sandbox."""
    import tempfile

    base_dir = Path(args.dir) if args.dir else Path(tempfile.mkdtemp(prefix="yarch-dev-"))
    cfg_dir = base_dir / "config"
    state_dir = base_dir / "state"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    state_dir.mkdir(parents=True, exist_ok=True)

    if not args.clean and (CONFIG / "yarch").is_dir() and not (cfg_dir / "yarch").exists():
        shutil.copytree(CONFIG / "yarch", cfg_dir / "yarch", symlinks=True)

    cmd_args = list(args.cmd) if args.cmd else ["apply", "--no-reload"]
    if cmd_args[0] == "apply" and "--no-reload" not in cmd_args:
        cmd_args.append("--no-reload")

    env = os.environ.copy()
    env["YARCH_CONFIG_DIR"] = str(cfg_dir)
    env["YARCH_STATE_DIR"] = str(state_dir)

    exe = Path(sys.argv[0]).resolve()
    try:
        r = subprocess.run([sys.executable, str(exe), *cmd_args], env=env)
        if args.keep or args.dir:
            info(f"sandbox kept at {base_dir}")
            info(f"  YARCH_CONFIG_DIR={cfg_dir}")
            info(f"  YARCH_STATE_DIR={state_dir}")
        return r.returncode
    finally:
        if not args.keep and not args.dir:
            shutil.rmtree(base_dir, ignore_errors=True)


