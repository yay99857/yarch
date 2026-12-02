#!/usr/bin/env python3
"""Offline checks for a yarch checkout.

Standard library only, Python 3.11+ (uses tomllib). Never touches the network unless
--online is given, never runs plugin code, and writes nothing: it reads files and runs
`bash -n`, `python3 -m py_compile`-style compilation and the repository's own test scripts.

  yarch_check.py [--repo PATH] [--scope quick|registry|smoke|installer|all]
                 [--online] [--json] [--timeout SECONDS]
  yarch_check.py [--repo PATH] --plugin PATH [--json]

Scopes:
  quick      Python and bash syntax, built-in plugin manifests, themes, migrations,
             the version file and the offline registry check
  registry   registry/validate.py self-test and registry.json validation
  smoke      test/smoke.sh
  installer  test/installer-dry-run.sh
  all        every scope above

--plugin validates one plugin directory (a path, relative to the checkout or absolute)
and runs nothing else. Exit status: 0 when every check passed, 1 otherwise, 2 for a
bad command line.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import tomllib
from pathlib import Path

COLOR_KEYS = ("bg", "bg_alt", "view", "border", "text", "text_dim", "text_faint",
              "text_bright", "accent", "on_accent", "warn", "error", "ok", "track")
OPTIONAL_COLORS = ("shadow", "frame", "frame_inactive", "desk", "desktop")
TERMINAL_KEYS = ("background", "foreground", "cursor", "selection_background",
                 "selection_foreground")
HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
MIGRATION_RE = re.compile(r"^\d{10}\.sh$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-.][0-9A-Za-z.]+)?$")
SLOTS = {"left", "center", "right"}
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
SKIP_DIRS = {".git", "vendor", "node_modules", "out", "__pycache__", ".dsh", ".venv",
             ".ruff_cache", ".pytest_cache"}
MAX_DETAIL = 6000


class Check:
    """One named check: failures make it fail, warnings never do."""

    def __init__(self, name: str):
        self.name = name
        self.failed: list[str] = []
        self.notes: list[str] = []
        self.skipped = False

    def fail(self, message: str) -> None:
        self.failed.append(message)

    def warn(self, message: str) -> None:
        self.notes.append("warning: " + message)

    def note(self, message: str) -> None:
        self.notes.append(message)

    def skip(self, message: str) -> None:
        self.skipped = True
        self.note(message)

    @property
    def ok(self) -> bool:
        return not self.failed

    def result(self, started: float) -> dict:
        status = "skip" if self.skipped else ("pass" if self.ok else "fail")
        detail = "\n".join(self.failed + self.notes)
        if len(detail) > MAX_DETAIL:
            detail = detail[:MAX_DETAIL].rstrip() + "\n... (truncated)"
        return {
            "name": self.name,
            "status": status,
            "detail": detail,
            "duration_s": round(time.monotonic() - started, 2),
        }


def run(cmd: list[str], cwd: Path, timeout: float) -> tuple[int, str]:
    """Run a command, returning (exit code, combined output). 124 means timeout."""
    try:
        proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        err = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
        return 124, (out + err + f"\ntimed out after {timeout:.0f}s").strip()
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def parsable_jsonc(text: str) -> dict | list | None:
    """JSONC as waybar and yarch accept it: // and /* */ comments, trailing commas."""
    out: list[str] = []
    i, n = 0, len(text)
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
            if j < n and text[j] in "}]":
                i += 1
            else:
                out.append(c)
                i += 1
        else:
            out.append(c)
            i += 1
    try:
        return json.loads("".join(out))
    except ValueError:
        return None


def deep_merge(base: dict, over: dict) -> dict:
    merged = dict(base)
    for key, value in over.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def base_bars(repo: Path) -> dict[str, Path]:
    """Base bar name -> file, main being config.jsonc, as yarch apply resolves them."""
    bars: dict[str, Path] = {}
    folder = repo / "default" / "waybar"
    if folder.is_dir():
        for file in sorted(folder.glob("*.jsonc")):
            bars["main" if file.stem == "config" else file.stem] = file
    return bars


def iter_files(repo: Path):
    """Every regular file under the checkout, pruning build output and vendored copies."""
    for root, dirs, files in os.walk(repo):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        base = Path(root)
        for name in sorted(files):
            path = base / name
            try:
                if path.is_file() and not path.is_symlink():
                    yield path
            except OSError:
                continue


def check_version(repo: Path) -> Check:
    check = Check("version")
    file = repo / "version"
    if not file.is_file():
        check.fail("version: file missing")
        return check
    value = file.read_text().strip()
    if not VERSION_RE.fullmatch(value):
        check.fail(f"version: expected MAJOR.MINOR.PATCH, got {value!r}")
    elif file.read_text() != value + "\n":
        check.warn("version: file should be a single line ending in a newline")
    return check


def check_python(repo: Path) -> Check:
    check = Check("python-syntax")
    count = 0
    for file in iter_files(repo):
        if file.suffix != ".py" and file.name != "yarch":
            continue
        if file.name == "yarch" and "bin" not in file.parts:
            continue
        try:
            source = file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            check.fail(f"{file.relative_to(repo)}: cannot read ({exc})")
            continue
        try:
            compile(source, str(file), "exec")
        except SyntaxError as exc:
            check.fail(f"{file.relative_to(repo)}:{exc.lineno}: {exc.msg}")
        else:
            count += 1
    check.note(f"compiled {count} Python files")
    return check


def check_shell(repo: Path) -> Check:
    check = Check("shell-syntax")
    count = 0
    for file in iter_files(repo):
        try:
            if file.stat().st_size > 1_000_000:
                continue
            with file.open("rb") as handle:
                first = handle.readline(200).decode("utf-8", "replace")
            looks_like_script = file.suffix == ".sh" or (
                first.startswith("#!") and ("bash" in first or first.strip() == "#!/bin/sh"))
            if not looks_like_script:
                continue
        except OSError:
            continue
        code, output = run(["bash", "-n", str(file)], repo, 30)
        count += 1
        if code != 0:
            check.fail(f"{file.relative_to(repo)}:\n{output}")
    check.note(f"checked {count} shell scripts")
    return check


def check_migrations(repo: Path) -> Check:
    check = Check("migrations")
    folder = repo / "migrations"
    if not folder.is_dir():
        check.skip("migrations: folder missing")
        return check
    for file in sorted(folder.iterdir()):
        if file.name == "README.md":
            continue
        if not MIGRATION_RE.fullmatch(file.name):
            check.fail(f"migrations/{file.name}: name must be a 10-digit unix timestamp and .sh")
        elif not os.access(file, os.X_OK):
            check.fail(f"migrations/{file.name}: not executable")
    return check


def validate_plugin_dir(plugin: Path, repo: Path, check: Check) -> None:
    """Check one plugin directory against docs/plugins.md; records problems on `check`."""
    label = str(plugin.relative_to(repo)) if plugin.is_relative_to(repo) else str(plugin)
    manifest = plugin / "plugin.toml"
    if not manifest.is_file():
        check.fail(f"{label}: missing plugin.toml")
        return
    try:
        meta = tomllib.loads(manifest.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError) as exc:
        check.fail(f"{label}/plugin.toml: invalid TOML ({exc})")
        return
    if not isinstance(meta, dict):
        check.fail(f"{label}/plugin.toml: must be a TOML table")
        return
    if not NAME_RE.fullmatch(plugin.name):
        check.fail(f"{label}: directory name must be lowercase letters, digits, '-' and '_'")

    description = meta.get("description")
    if not isinstance(description, str) or not description.strip():
        check.fail(f"{label}/plugin.toml: description is required and must be one line")
    elif "\n" in description:
        check.fail(f"{label}/plugin.toml: description must be one line")
    elif len(description) > 200:
        check.warn(f"{label}/plugin.toml: description is longer than 200 characters")

    packages = meta.get("packages", [])
    if not isinstance(packages, list) or not all(isinstance(p, str) for p in packages):
        check.fail(f"{label}/plugin.toml: packages must be a list of package names")

    binaries = meta.get("bin", [])
    if not isinstance(binaries, list) or not all(isinstance(b, str) for b in binaries):
        check.fail(f"{label}/plugin.toml: bin must be a list of file names")
        binaries = []
    for name in binaries:
        if "/" in name or name in {"", ".", ".."}:
            check.fail(f"{label}/plugin.toml: bin entry {name!r} must be a file name in bin/")
            continue
        file = plugin / "bin" / name
        if not file.is_file():
            check.fail(f"{label}: bin entry '{name}' is missing from bin/")
        elif not os.access(file, os.X_OK):
            check.fail(f"{label}: bin/{name} is not executable")

    waybar = meta.get("waybar", [])
    if not isinstance(waybar, list):
        check.fail(f"{label}/plugin.toml: [[waybar]] entries must be tables")
        waybar = []
    defs: dict = {}
    defs_file = plugin / "waybar.jsonc"
    if waybar and not defs_file.is_file():
        check.fail(f"{label}: [[waybar]] needs a waybar.jsonc")
    if defs_file.is_file():
        parsed = parsable_jsonc(defs_file.read_text(encoding="utf-8"))
        if not isinstance(parsed, dict):
            check.fail(f"{label}/waybar.jsonc: must parse as an object of module definitions")
        else:
            defs = parsed
    bars = base_bars(repo)
    for index, entry in enumerate(waybar):
        where = f"{label}/plugin.toml: [[waybar]][{index}]"
        if not isinstance(entry, dict):
            check.fail(f"{where} must be a table")
            continue
        module = entry.get("module")
        if not isinstance(module, str) or not module:
            check.fail(f"{where}: 'module' is required")
            continue
        bar = entry.get("bar", "main")
        slot = entry.get("slot", "right")
        if not isinstance(bar, str) or not bar:
            check.fail(f"{where}: 'bar' must be a name")
        elif bar not in bars:
            check.fail(f"{where}: bar '{bar}' does not exist in default/waybar")
        if slot not in SLOTS:
            check.fail(f"{where}: invalid slot {slot!r}, use left, center or right")
        before, after = entry.get("before"), entry.get("after")
        if before is not None and after is not None:
            check.fail(f"{where}: use 'before' or 'after', not both")
        if module not in defs:
            check.fail(f"{label}: module '{module}' is not defined in waybar.jsonc")
        if not (plugin / "waybar.css").is_file():
            check.warn(f"{label}: [[waybar]] without waybar.css")
        anchor = before if before is not None else after
        if isinstance(anchor, str) and bar in bars:
            parsed_bar = parsable_jsonc(bars[bar].read_text(encoding="utf-8"))
            modules = parsed_bar.get(f"modules-{slot}", []) if isinstance(parsed_bar, dict) else []
            if anchor not in modules:
                check.warn(f"{where}: anchor '{anchor}' is not in the {slot} modules of bar '{bar}'")

    for defname, definition in defs.items():
        if isinstance(definition, dict):
            value = definition.get("exec")
            if isinstance(value, str) and value and "@plugin@" not in value:
                check.warn(f"{label}/waybar.jsonc: '{defname}' exec does not use @plugin@")

    hypr = plugin / "hypr.lua"
    if hypr.is_file() and not hypr.read_text(encoding="utf-8").strip():
        check.fail(f"{label}/hypr.lua: file is empty")


def check_plugins(repo: Path) -> Check:
    check = Check("plugins")
    folder = repo / "plugins"
    if not folder.is_dir():
        check.skip("plugins: folder missing")
        return check
    count = 0
    for plugin in sorted(folder.iterdir()):
        if not plugin.is_dir() or plugin.name.startswith("."):
            continue
        count += 1
        validate_plugin_dir(plugin, repo, check)
    check.note(f"validated {count} built-in plugins")
    return check


def load_theme_chain(folder: Path, name: str, seen: tuple[str, ...] = ()) -> tuple[dict, list[Path]]:
    """Return (effective theme table, chain of directories from base to child)."""
    if name in seen:
        raise ValueError(f"circular base inheritance involving '{name}'")
    directory = folder / name
    manifest = directory / "theme.toml"
    if not manifest.is_file():
        raise ValueError(f"base theme '{name}' not found")
    try:
        own = tomllib.loads(manifest.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError) as exc:
        raise ValueError(f"{name}/theme.toml: invalid TOML ({exc})") from exc
    base_name = own.get("base")
    effective = {k: v for k, v in own.items() if k not in ("description", "wallpapers", "base")}
    chain = [directory]
    if base_name:
        if not isinstance(base_name, str):
            raise ValueError(f"{name}/theme.toml: base must be a theme name")
        parent_effective, parent_chain = load_theme_chain(folder, base_name, seen + (name,))
        effective = deep_merge(parent_effective, effective)
        chain = parent_chain + chain
    return effective, chain


def wallpapers_for(theme_meta: dict, directory: Path, chain: list[Path]) -> list[Path]:
    """The theme's own wallpapers, falling back through its base chain like themes.py."""
    raw = theme_meta.get("wallpapers", "wallpapers")
    candidates: list[Path] = []
    if isinstance(raw, str):
        src = Path(os.path.expanduser(raw))
        candidates.append(src if src.is_absolute() else directory / src)
    for candidate in candidates:
        if candidate.is_file():
            return [candidate]
        if candidate.is_dir():
            images = sorted(p for p in candidate.iterdir()
                            if p.is_file() and p.suffix.lower() in IMAGES)
            if images:
                return images
    for parent in reversed(chain):
        if parent == directory:
            continue
        folder = parent / "wallpapers"
        if folder.is_dir():
            images = sorted(p for p in folder.iterdir()
                            if p.is_file() and p.suffix.lower() in IMAGES)
            if images:
                return images
    return []


def check_themes(repo: Path) -> Check:
    check = Check("themes")
    folder = repo / "themes"
    if not folder.is_dir():
        check.skip("themes: folder missing")
        return check
    count = 0
    for directory in sorted(folder.iterdir()):
        if not directory.is_dir() or directory.name.startswith("."):
            continue
        manifest = directory / "theme.toml"
        if not manifest.is_file():
            check.fail(f"themes/{directory.name}: missing theme.toml")
            continue
        count += 1
        label = f"themes/{directory.name}"
        try:
            own = tomllib.loads(manifest.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, OSError) as exc:
            check.fail(f"{label}/theme.toml: invalid TOML ({exc})")
            continue
        if not NAME_RE.fullmatch(directory.name):
            check.fail(f"{label}: directory name must be lowercase letters, digits, '-' and '_'")
        description = own.get("description")
        if not isinstance(description, str) or not description.strip():
            check.fail(f"{label}/theme.toml: description is required and must be one line")
        elif "\n" in description:
            check.fail(f"{label}/theme.toml: description must be one line")
        if own.get("scheme", "dark") not in ("dark", "light"):
            check.fail(f"{label}/theme.toml: scheme must be 'dark' or 'light'")
        try:
            effective, chain = load_theme_chain(folder, directory.name)
        except ValueError as exc:
            check.fail(f"{label}: {exc}")
            continue
        colors = effective.get("colors", {})
        if not isinstance(colors, dict):
            check.fail(f"{label}/theme.toml: [colors] must be a table")
            colors = {}
        missing = [key for key in COLOR_KEYS if key not in colors]
        if missing:
            check.fail(f"{label}/theme.toml: missing colours: {', '.join(missing)}")
        for key, value in colors.items():
            if not isinstance(value, str) or not HEX_RE.fullmatch(value):
                check.fail(f"{label}/theme.toml: colour '{key}' must be #RRGGBB")
            elif key not in COLOR_KEYS and key not in OPTIONAL_COLORS:
                check.warn(f"{label}/theme.toml: unknown colour '{key}'")
        terminal = effective.get("terminal", {})
        if not isinstance(terminal, dict):
            check.fail(f"{label}/theme.toml: [terminal] must be a table")
            terminal = {}
        for key in TERMINAL_KEYS:
            if key not in terminal:
                check.fail(f"{label}/theme.toml: [terminal] missing '{key}'")
            elif not isinstance(terminal[key], str) or not HEX_RE.fullmatch(terminal[key]):
                check.fail(f"{label}/theme.toml: terminal '{key}' must be #RRGGBB")
        palette = terminal.get("palette")
        if not isinstance(palette, list) or len(palette) != 16:
            check.fail(f"{label}/theme.toml: terminal palette must be a list of 16 colours")
        elif not all(isinstance(c, str) and HEX_RE.fullmatch(c) for c in palette):
            check.fail(f"{label}/theme.toml: terminal palette entries must be #RRGGBB")
        if not wallpapers_for(effective, directory, chain):
            check.fail(f"{label}: no wallpapers (set wallpapers = \"...\" or add images)")
        for css in directory.glob("*.css"):
            try:
                text = css.read_text(encoding="utf-8")
            except OSError:
                continue
            if re.search(r"#[0-9a-fA-F]{6}\b", text):
                check.warn(f"{label}/{css.name}: colour literal; use the palette names")
    check.note(f"validated {count} themes")
    return check


def check_registry(repo: Path, online: bool) -> Check:
    check = Check("registry")
    script = repo / "registry" / "validate.py"
    registry = repo / "registry" / "registry.json"
    if not script.is_file() or not registry.is_file():
        check.skip("registry: validator or registry.json missing")
        return check
    cmd = [sys.executable, "-I", str(script), str(registry)]
    if online:
        cmd.append("--online")
    code, output = run(cmd, repo, 300)
    if code != 0:
        check.fail(f"registry.json is invalid:\n{output}")
    else:
        check.note("registry.json is valid")
    return check


def check_registry_selftest(repo: Path) -> Check:
    check = Check("registry-self-test")
    script = repo / "registry" / "validate.py"
    if not script.is_file():
        check.skip("registry: validator missing")
        return check
    code, output = run([sys.executable, "-I", str(script), "--self-test"], repo, 120)
    if code != 0:
        check.fail(f"registry/validate.py --self-test failed:\n{output}")
    return check


def check_script(repo: Path, name: str, relative: str, timeout: float) -> Check:
    check = Check(name)
    script = repo / relative
    if not script.is_file():
        check.skip(f"{relative}: missing")
        return check
    code, output = run(["bash", str(script)], repo, timeout)
    if code != 0:
        tail = "\n".join(output.splitlines()[-40:])
        check.fail(f"{relative} failed (exit {code}):\n{tail}")
    else:
        check.note(f"{relative} passed")
    return check


def run_scope(repo: Path, scope: str, online: bool, timeout: float) -> list[dict]:
    results: list[dict] = []

    def add(name: str, factory) -> None:
        started = time.monotonic()
        try:
            check = factory()
        except Exception as exc:  # a broken check must not hide the others
            results.append({"name": name, "status": "fail",
                            "detail": f"check crashed: {exc}",
                            "duration_s": round(time.monotonic() - started, 2)})
            return
        results.append(check.result(started))

    if scope in ("quick", "all"):
        add("version", lambda: check_version(repo))
        add("python-syntax", lambda: check_python(repo))
        add("shell-syntax", lambda: check_shell(repo))
        add("migrations", lambda: check_migrations(repo))
        add("plugins", lambda: check_plugins(repo))
        add("themes", lambda: check_themes(repo))
        if scope == "quick":
            add("registry", lambda: check_registry(repo, online))
    if scope in ("registry", "all"):
        add("registry-self-test", lambda: check_registry_selftest(repo))
        add("registry", lambda: check_registry(repo, online))
    if scope in ("smoke", "all"):
        add("smoke", lambda: check_script(repo, "smoke", "test/smoke.sh", timeout))
    if scope in ("installer", "all"):
        add("installer-dry-run",
            lambda: check_script(repo, "installer-dry-run", "test/installer-dry-run.sh", timeout))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", default=".", help="checkout root (default: current directory)")
    parser.add_argument("--scope", default="quick",
                        choices=["quick", "registry", "smoke", "installer", "all"])
    parser.add_argument("--online", action="store_true",
                        help="fetch registry entries (network; registry check only)")
    parser.add_argument("--plugin", metavar="PATH",
                        help="validate one plugin directory instead of the checkout")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--timeout", type=float, default=900,
                        help="per-script timeout in seconds (default: 900)")
    args = parser.parse_args()

    repo = Path(args.repo).expanduser().resolve()
    if not (repo / "bin" / "yarch").is_file():
        print(f"yarch_check: {repo} is not a yarch checkout (no bin/yarch)", file=sys.stderr)
        return 2

    started = time.monotonic()
    if args.plugin:
        plugin = Path(args.plugin).expanduser()
        if not plugin.is_absolute():
            plugin = (repo / plugin).resolve()
        check = Check(f"plugin:{plugin.name}")
        if not plugin.is_dir():
            check.fail(f"{plugin}: not a plugin directory (expected a directory containing plugin.toml)")
        else:
            validate_plugin_dir(plugin, repo, check)
        results = [check.result(time.monotonic())]
        scope = "plugin"
    else:
        results = run_scope(repo, args.scope, args.online, args.timeout)
        scope = args.scope

    failed = [r for r in results if r["status"] == "fail"]
    skipped = [r for r in results if r["status"] == "skip"]
    passed = [r for r in results if r["status"] == "pass"]
    report = {
        "repo": str(repo),
        "scope": scope,
        "ok": not failed,
        "duration_s": round(time.monotonic() - started, 2),
        "checks": results,
        "summary": {"passed": len(passed), "failed": len(failed), "skipped": len(skipped)},
    }
    if args.json:
        json.dump(report, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print(f"{scope}: {len(passed)} passed, {len(failed)} failed, {len(skipped)} skipped "
              f"({report['duration_s']}s)")
        for result in results:
            print(f"  {result['status'].upper():4}  {result['name']} ({result['duration_s']}s)")
            for line in result["detail"].splitlines():
                print(f"        {line}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
