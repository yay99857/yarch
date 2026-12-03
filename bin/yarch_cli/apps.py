import tarfile
import tempfile

from yarch_cli.core import *
from yarch_cli.plugins import missing_packages

def artcraft_catalog():
    """[(id, github-repo, description)] from install/artcraft.apps, in file order."""
    if not ARTCRAFT.is_file():
        raise Problem(f"ArtCraft catalogue not found: {ARTCRAFT}")
    apps = []
    for n, line in enumerate(ARTCRAFT.read_text().splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = [x.strip() for x in line.split("|", 2)]
        if len(parts) != 3 or not NAME_RE.match(parts[0]) or parts[1].count("/") != 1:
            raise Problem(f"{ARTCRAFT}:{n}: expected 'id | owner/repo | description'")
        apps.append(tuple(parts))
    return apps


def artcraft_installed(app):
    return shutil.which(app) is not None


def github_latest(repo):
    """The latest release of a GitHub repository, as the API returns it."""
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "yarch"})
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            raise Problem(f"GitHub refused the request for {repo} (rate limit: wait an hour, "
                          "or set GITHUB_TOKEN)") from None
        raise Problem(f"no release found for {repo} (HTTP {e.code})") from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise Problem(f"cannot reach GitHub for {repo}: {getattr(e, 'reason', e)}") from None


def artcraft_package(app, repo):
    """Download the app's Arch package from its latest release, check its SHA-256 against
    the digest GitHub publishes for the asset, and return the local path."""
    release = github_latest(repo)
    suffix = f"-linux-{os.uname().machine}.pkg.tar.zst"
    asset = next((a for a in release.get("assets", []) if a["name"].endswith(suffix)), None)
    if asset is None:
        raise Problem(f"{app}: release {release.get('tag_name')} of {repo} has no *{suffix} package")
    digest = asset.get("digest") or ""
    if not digest.startswith("sha256:"):
        raise Problem(f"{app}: GitHub published no SHA-256 for {asset['name']}; refusing to install it unverified")
    want = digest.split(":", 1)[1]
    dest = CACHE / "artcraft" / asset["name"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not (dest.is_file() and hashlib.sha256(dest.read_bytes()).hexdigest() == want):
        info(f"{app}: downloading {asset['name']} ({asset['size'] // (1 << 20)} MiB)")
        part, sha = dest.with_name(dest.name + ".part"), hashlib.sha256()
        req = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": "yarch"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as out:
                while chunk := r.read(1 << 20):
                    sha.update(chunk)
                    out.write(chunk)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            part.unlink(missing_ok=True)
            raise Problem(f"{app}: download failed: {getattr(e, 'reason', e)}") from None
        if sha.hexdigest() != want:
            part.unlink(missing_ok=True)
            raise Problem(f"{app}: checksum mismatch for {asset['name']} (expected {want}, got {sha.hexdigest()})")
        part.replace(dest)
    return dest


def github_release_asset(repo, app):
    """Download the Linux tarball of a GitHub release, verified by its published SHA-256."""
    release = github_latest(repo)
    suffix = f"-linux-{os.uname().machine}.tar.gz"
    asset = next((a for a in release.get("assets", []) if a["name"].endswith(suffix)), None)
    if asset is None:
        raise Problem(f"{app}: release {release.get('tag_name')} of {repo} has no *{suffix} archive")
    digest = asset.get("digest") or ""
    if not digest.startswith("sha256:"):
        raise Problem(f"{app}: GitHub published no SHA-256 for {asset['name']}; refusing to install it unverified")
    want = digest.split(":", 1)[1]
    dest = CACHE / "apps" / asset["name"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and hashlib.sha256(dest.read_bytes()).hexdigest() == want:
        return dest
    info(f"{app}: downloading {asset['name']} ({asset['size'] // (1 << 20)} MiB)")
    part = dest.with_name(dest.name + ".part")
    sha = hashlib.sha256()
    req = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": "yarch"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as out:
            while chunk := r.read(1 << 20):
                sha.update(chunk)
                out.write(chunk)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        part.unlink(missing_ok=True)
        raise Problem(f"{app}: download failed: {getattr(e, 'reason', e)}") from None
    if sha.hexdigest() != want:
        part.unlink(missing_ok=True)
        raise Problem(f"{app}: checksum mismatch for {asset['name']} (expected {want}, got {sha.hexdigest()})")
    part.replace(dest)
    return dest


def github_install(app, repo):
    """Install a GitHub release's user-level tarball through its own install.sh."""
    if os.geteuid() == 0:
        raise Problem(f"{app}: a user-level GitHub installer cannot run as root")
    archive = github_release_asset(repo, app)
    with tempfile.TemporaryDirectory(prefix="yarch-app-") as tmp:
        root = Path(tmp).resolve()
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar.getmembers():
                target = (root / member.name).resolve()
                if not target.is_relative_to(root):
                    raise Problem(f"{app}: the archive contains an unsafe path")
                if member.issym() or member.islnk():
                    raise Problem(f"{app}: the archive contains a link")
            try:
                tar.extractall(root, filter="data")
            except TypeError:      # Python < 3.12 without the extraction filter
                tar.extractall(root)
        script = next((d / "install.sh" for d in sorted(root.iterdir())
                       if d.is_dir() and (d / "install.sh").is_file()), root / "install.sh")
        if not script.is_file():
            raise Problem(f"{app}: the release archive has no install.sh")
        if subprocess.run(["sh", str(script), "--no-autostart"], cwd=script.parent).returncode != 0:
            raise Problem(f"{app}: its installer failed")


def cmd_artcraft(args):
    catalog = artcraft_catalog()
    if args.action == "menu":
        # Pick one in the launcher; the install runs in a terminal (pacman asks for the password).
        labels = {f"{'●' if artcraft_installed(app) else '○'} {app}  ·  {desc}": app for app, _, desc in catalog}
        choice = fuzzel("install  ", "ArtCraft app", list(labels))
        if choice in labels:
            in_terminal("artcraft", "add", labels[choice])
        return
    if args.action == "list":
        width = max(len(app) for app, _, _ in catalog)
        for app, _, desc in catalog:
            print(f"{'●' if artcraft_installed(app) else '○'} {app:<{width}}  {desc}")
        return
    names = [n for arg in args.apps for n in re.split(r"[,\s]+", arg) if n]
    if not names:
        raise Problem("usage: yarch artcraft add <app...|all>   (see: yarch artcraft list)")
    repos = {app: repo for app, repo, _ in catalog}
    if "all" in names:
        names = list(repos)
    unknown = [n for n in names if n not in repos]
    if unknown:
        raise Problem(f"unknown ArtCraft app(s): {', '.join(unknown)}. Available: {', '.join(repos)}")
    names = list(dict.fromkeys(names))
    todo = [n for n in names if args.reinstall or not artcraft_installed(n)]
    for n in names:
        if n not in todo:
            info(f"{n}: already installed")
    if todo:
        if not shutil.which("pacman"):
            raise Problem("pacman not found: ArtCraft apps are installed as Arch packages")
        packages, failed = [], []
        for n in todo:
            try:
                packages.append(str(artcraft_package(n, repos[n])))
            except Problem as e:
                warn(str(e))
                failed.append(n)
        if packages:
            # One transaction, so shared dependencies come from the repositories once.
            cmd = ["pacman", "-U", "--needed", "--noconfirm", *packages]
            if subprocess.run(cmd if os.geteuid() == 0 else ["sudo", *cmd]).returncode != 0:
                raise Problem("pacman could not install the downloaded packages (they are kept in "
                              f"{CACHE / 'artcraft'})")
            for path in packages:
                Path(path).unlink(missing_ok=True)
        if failed:
            raise Problem(f"not installed: {', '.join(failed)}")
    from yarch_cli.system import agents_setup      # deferred: system imports this module
    agents_setup()


# ── recommended apps, by category ("Install apps" in the menu) ───────────────

def apps_catalog():
    """[(category, id, name, sources, actions, description)] from install/apps.apps."""
    if not APPS.is_file():
        raise Problem(f"app catalogue not found: {APPS}")
    apps = []
    for n, raw in enumerate(APPS.read_text().splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = [x.strip() for x in line.split("|")]
        if (len(parts) != 6 or not re.fullmatch(r"[A-Z][A-Za-z ]+", parts[0])
                or not NAME_RE.match(parts[1])):
            raise Problem(f"{APPS}:{n}: expected 'category | id | name | sources | actions | description'")
        category, app, name, sources, actions, desc = parts
        if not name or not desc:
            raise Problem(f"{APPS}:{n}: name and description cannot be empty")
        sources = sources.split()
        for source in sources:
            kind, _, value = source.partition(":")
            if kind not in ("repo", "aur", "artcraft", "github") or not value:
                raise Problem(f"{APPS}:{n}: invalid source '{source}'")
            if kind == "github" and not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", value):
                raise Problem(f"{APPS}:{n}: github source must be <owner>/<repo>")
        actions = [a.strip() for a in actions.split(",") if a.strip()]
        for action in actions:
            kind, _, value = action.partition(":")
            if kind not in ("service", "group") or not value:
                raise Problem(f"{APPS}:{n}: invalid action '{action}'")
        apps.append((category, app, name, sources, actions, desc))
    if not apps:
        raise Problem(f"{APPS}: no apps")
    return apps


def package_installed(name):
    r = quiet(["pacman", "-Qq", name])
    return bool(r and r.returncode == 0)


def in_repo(name):
    r = quiet(["pacman", "-Si", name])
    return bool(r and r.returncode == 0)


def app_installed(entry):
    """Installed when any package of any of its sources (or the ArtCraft app) is there."""
    for source in entry[3]:
        kind, _, value = source.partition(":")
        if kind == "github":
            if (Path.home() / ".local" / "bin" / entry[1]).is_file() or shutil.which(entry[1]):
                return True
            continue
        names = [value] if kind == "artcraft" else [p.strip() for p in value.split(",")]
        for name in names:
            if package_installed(name):
                return True
        if kind == "artcraft" and shutil.which(value):
            return True
    return False


def pacman_install(pkgs):
    if not pkgs:
        return
    cmd = ["pacman", "-S", "--needed", "--noconfirm", *pkgs]
    if subprocess.run(cmd if os.geteuid() == 0 else ["sudo", *cmd]).returncode != 0:
        raise Problem(f"pacman could not install: {' '.join(pkgs)}")


def aur_helper():
    """yay, building yay-bin from the AUR when it is missing."""
    if shutil.which("yay"):
        return "yay"
    if not shutil.which("makepkg"):
        raise Problem("no AUR helper and no makepkg: install base-devel (pacman -S base-devel), then retry")
    pacman_install(missing_packages(["base-devel", "git"]))
    build = CACHE / "apps" / "yay-bin"
    shutil.rmtree(build, ignore_errors=True)
    build.parent.mkdir(parents=True, exist_ok=True)
    if subprocess.run(["git", "clone", "--depth", "1",
                       "https://aur.archlinux.org/yay-bin.git", str(build)]).returncode != 0:
        raise Problem("could not clone yay-bin from the AUR")
    try:
        if subprocess.run(["makepkg", "-si", "--noconfirm"], cwd=build).returncode != 0:
            raise Problem("could not build yay-bin; install an AUR helper and retry")
    finally:
        shutil.rmtree(build, ignore_errors=True)
    return "yay"


def aur_install(pkgs):
    if not pkgs:
        return
    if os.geteuid() == 0:
        raise Problem("the AUR helper cannot run as root: install as your user")
    helper = aur_helper()
    if subprocess.run([helper, "-S", "--needed", "--noconfirm", *pkgs]).returncode != 0:
        raise Problem(f"{helper} could not install: {' '.join(pkgs)}")


# Per-app fixes that the catalogue cannot express. Written once, only when the
# user has no file of that name yet: an existing file belongs to the user.
APP_TWEAKS = {
    "brave": (
        "brave-flags.conf",
        "# Yarch: Brave's GPU process crashes on native Wayland with Mesa 26 and\n"
        "# Polaris (the process exits with SIGILL and Chromium then disables the\n"
        "# GPU). XWayland keeps hardware compositing and video decode working.\n"
        "--ozone-platform=x11\n",
        "XWayland keeps Brave's GPU compositing and video decode working",
    ),
}


def app_tweak(entry):
    """Write the app's per-user configuration, if it needs one and the user has none."""
    _category, app, name, *_rest = entry
    tweak = APP_TWEAKS.get(app)
    if not tweak:
        return
    filename, content, reason = tweak
    path = CONFIG / filename
    if path.exists():
        if "--ozone-platform=x11" not in path.read_text(errors="replace"):
            info(f"{name}: {path} exists; add --ozone-platform=x11 if video stutters")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    info(f"{name}: wrote {path} ({reason})")


def app_actions(entry):
    """systemctl/usermod work the app needs once it is installed."""
    _category, _app, name, _sources, actions, _desc = entry
    user = os.environ.get("USER") or HOME.name
    for action in actions:
        kind, _, value = action.partition(":")
        if kind == "service":
            cmd = ["systemctl", "enable", "--now", value]
        else:
            cmd = ["usermod", "-aG", value, user]
        run = cmd if os.geteuid() == 0 else ["sudo", *cmd]
        if subprocess.run(run).returncode != 0:
            warn(f"{name}: could not run {' '.join(cmd)}")
        elif kind == "group":
            info(f"{name}: {user} added to the '{value}' group (log out and in to use it)")


def install_app(entry):
    _category, _app, name, sources, actions, _desc = entry
    if app_installed(entry):
        info(f"{name}: already installed")
    else:
        errors = []
        installed = False
        for source in sources:
            kind, _, value = source.partition(":")
            try:
                if kind == "repo":
                    pkgs = [p.strip() for p in value.split(",") if in_repo(p.strip())]
                    if not pkgs:
                        continue
                    pacman_install(pkgs)
                elif kind == "artcraft":
                    cmd_artcraft(argparse.Namespace(action="add", apps=[value], reinstall=False))
                elif kind == "aur":
                    aur_install([value])
                elif kind == "github":
                    github_install(_app, value)
                installed = True
                break
            except Problem as e:
                warn(f"{name}: {e}")
                errors.append(str(e))
        if not installed:
            detail = "; ".join(errors) or ", ".join(sources)
            raise Problem(f"{name}: not installed (tried {detail})")
        info(f"{name}: installed")
    app_tweak(entry)
    app_actions(entry)


def cmd_apps(args):
    catalog = apps_catalog()
    entries = {e[1]: e for e in catalog}
    categories = list(dict.fromkeys(e[0] for e in catalog))
    if args.action == "list":
        width = max(len(e[2]) for e in catalog)
        for category in categories:
            print(f"{category}:")
            for entry in catalog:
                if entry[0] == category:
                    print(f"  {'●' if app_installed(entry) else '○'} "
                          f"{entry[2]:<{width}}  {entry[5]}")
        return
    if args.action == "menu":
        labels = {f"{c}  ·  {sum(1 for e in catalog if e[0] == c)} app(s)": c for c in categories}
        labels["All apps  ·  every category"] = "*"
        category = labels.get(fuzzel("install  ", "category", list(labels)))
        if not category:
            return
        shown = [e for e in catalog if category == "*" or e[0] == category]
        choices = {f"{'●' if app_installed(e) else '○'} {e[2]}  ·  {e[5]}": e[1] for e in shown}
        choice = fuzzel("install  ", "app" if category == "*" else category, list(choices))
        if choice in choices:
            # The install runs in a terminal: pacman (and an AUR helper) ask for the password.
            in_terminal("apps", "add", choices[choice])
        return
    names = [n for arg in args.apps for n in re.split(r"[,\s]+", arg) if n]
    if not names:
        raise Problem("usage: yarch apps add <id...>   (see: yarch apps list)")
    unknown = [n for n in names if n not in entries]
    if unknown:
        raise Problem(f"unknown app(s): {', '.join(unknown)}. Available: {', '.join(entries)}")
    for name in dict.fromkeys(names):
        install_app(entries[name])


# ── coding agents (Claude Code) ───────────────────────────────────────────────

