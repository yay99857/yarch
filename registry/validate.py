#!/usr/bin/env python3
"""Validate registry/registry.json and, optionally, the plugins it pins.

Standard library only, Python 3.11+.

  validate.py [REGISTRY]                   structural checks (default: registry.json next to this file)
  validate.py REGISTRY --online            also fetch each entry's pinned commit and check it
  validate.py REGISTRY --online --base OLD only the entries that are new or changed versus OLD
  validate.py --self-test                  run the validator against built-in good and bad cases

Exit status: 0 when valid, 1 when a problem was found, 2 for bad command-line usage.
Lint warnings (--online only) are printed but never change the exit status.

The online check never runs plugin code: it fetches the commit into a temporary
directory, reads plugin.toml and waybar.jsonc as data, and greps the files.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from urllib.parse import urlparse

SCHEMA = 1
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_REGISTRY = os.path.join(HERE, "registry.json")

TOP_KEYS = {"schema", "plugins", "retired"}
ENTRY_KEYS = {"id", "name", "repo", "commit", "description", "tags", "added"}
ID_RE = re.compile(r"([a-z0-9][a-z0-9-]*)\.([a-z0-9][a-z0-9_-]*)")
NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]*")
TAG_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
COMMIT_RE = re.compile(r"[0-9a-f]{40}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
BAR_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
SLOTS = {"left", "center", "right"}
MAX_FILE_BYTES = 512 * 1024

# Lint patterns: warnings only. They flag what a reviewer must look at, nothing more.
LINT_PATTERNS = [
    (re.compile(r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba|z|da)?sh\b"),
     "download piped into a shell"),
    (re.compile(r"\bsudo\s"),
     "sudo (plugins run as the user and must not need root)"),
    (re.compile(r"\brm\s+-[a-zA-Z]*[rR][a-zA-Z]*\s+/(\s|\*|$)"),
     "rm -r on the filesystem root"),
    (re.compile(r"\bbase64\s+(-d|--decode|-D)\b[^|]*\|\s*(sudo\s+)?(ba|z|da)?sh\b"),
     "base64-decoded content piped into a shell"),
    (re.compile(r"\b(eval|exec)\b.*\bbase64\b|\bbase64\b.*\|\s*(python3?|perl|node)\b"),
     "base64-decoded content executed"),
]


def valid_id(value):
    return isinstance(value, str) and ID_RE.fullmatch(value) is not None


def validate_registry(data):
    """Return a list of human-readable problems; an empty list means valid."""
    problems = []
    if not isinstance(data, dict):
        return ["top level must be a JSON object"]
    for key in sorted(set(data) - TOP_KEYS):
        problems.append(f"unknown top-level key '{key}'")
    for key in sorted(TOP_KEYS - set(data)):
        problems.append(f"missing top-level key '{key}'")

    schema = data.get("schema")
    if type(schema) is not int or schema != SCHEMA:
        problems.append(f"schema must be the integer {SCHEMA}, got {schema!r}")

    retired = data.get("retired", [])
    retired_ids = set()
    if not isinstance(retired, list):
        problems.append("'retired' must be a list of ids")
        retired = []
    for i, rid in enumerate(retired):
        if not valid_id(rid):
            problems.append(f"retired[{i}]: not a valid id: {rid!r}")
        elif rid in retired_ids:
            problems.append(f"retired[{i}]: duplicate id '{rid}'")
        else:
            retired_ids.add(rid)

    plugins = data.get("plugins", [])
    if not isinstance(plugins, list):
        problems.append("'plugins' must be a list")
        return problems

    seen_ids, seen_names = set(), set()
    prev_id = None
    for i, entry in enumerate(plugins):
        where = f"plugins[{i}]"
        if not isinstance(entry, dict):
            problems.append(f"{where}: must be an object")
            continue
        for key in sorted(ENTRY_KEYS - set(entry)):
            problems.append(f"{where}: missing field '{key}'")
        for key in sorted(set(entry) - ENTRY_KEYS):
            problems.append(f"{where}: unknown field '{key}'")

        eid = entry.get("id")
        name = entry.get("name")
        label = eid if isinstance(eid, str) else where

        if not valid_id(eid):
            problems.append(f"{where}: id must be lowercase owner.name, got {eid!r}")
        else:
            if prev_id is not None and eid < prev_id:
                problems.append(f"{label}: plugins are not sorted by id (after '{prev_id}')")
            prev_id = eid
            if eid in seen_ids:
                problems.append(f"{label}: duplicate id")
            seen_ids.add(eid)
            if eid in retired_ids:
                problems.append(f"{label}: id is retired and may not be reused")
            suffix = ID_RE.fullmatch(eid).group(2)
            if isinstance(name, str) and name != suffix:
                problems.append(f"{label}: id suffix '{suffix}' must equal name '{name}'")

        if not (isinstance(name, str) and NAME_RE.fullmatch(name)):
            problems.append(f"{label}: name must match [a-z0-9][a-z0-9_-]*, got {name!r}")
        elif name in seen_names:
            problems.append(f"{label}: duplicate name '{name}'")
        else:
            seen_names.add(name)

        repo = entry.get("repo")
        ok_repo = False
        if isinstance(repo, str) and not re.search(r"\s", repo):
            parts = urlparse(repo)
            ok_repo = (parts.scheme == "https" and bool(parts.hostname)
                       and "@" not in parts.netloc)
        if not ok_repo:
            problems.append(f"{label}: repo must be an https URL without credentials, got {repo!r}")

        commit = entry.get("commit")
        if not (isinstance(commit, str) and COMMIT_RE.fullmatch(commit)):
            problems.append(f"{label}: commit must be a full 40-character lowercase hex SHA")

        description = entry.get("description")
        if not (isinstance(description, str) and description.strip()
                and "\n" not in description and len(description) <= 200):
            problems.append(f"{label}: description must be one non-empty line of at most 200 characters")

        tags = entry.get("tags")
        if not isinstance(tags, list) or len(tags) > 10 or not all(
                isinstance(t, str) and TAG_RE.fullmatch(t) for t in tags):
            problems.append(f"{label}: tags must be a list (at most 10) of lowercase words")

        added = entry.get("added")
        try:
            if not (isinstance(added, str) and DATE_RE.fullmatch(added)):
                raise ValueError
            datetime.date.fromisoformat(added)
        except ValueError:
            problems.append(f"{label}: added must be a valid date YYYY-MM-DD, got {added!r}")
    return problems


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- online checks

def strip_jsonc(text):
    """Remove // and /* */ comments outside strings, then trailing commas (JSONC)."""
    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
        elif c == '"':
            in_str = True
            out.append(c)
            i += 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j == -1 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j == -1 else j + 2
        else:
            out.append(c)
            i += 1
    text = "".join(out)

    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
        elif c == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1
                continue
        out.append(c)
        i += 1
    return "".join(out)


def is_regular_file(path):
    return os.path.isfile(path) and not os.path.islink(path)


def check_plugin_tree(root):
    """Check a fetched plugin directory. Returns (problems, warnings)."""
    problems, warnings = [], []
    toml_path = os.path.join(root, "plugin.toml")
    if not is_regular_file(toml_path):
        return ["no plugin.toml at the repository root"], warnings
    try:
        with open(toml_path, "rb") as f:
            meta = tomllib.load(f)
    except tomllib.TOMLDecodeError as ex:
        return [f"plugin.toml does not parse: {ex}"], warnings

    description = meta.get("description")
    if not (isinstance(description, str) and description.strip()):
        problems.append("plugin.toml: description is missing")
    for key in ("packages", "bin"):
        value = meta.get(key, [])
        if not (isinstance(value, list) and all(isinstance(v, str) for v in value)):
            problems.append(f"plugin.toml: {key} must be a list of strings")
            meta[key] = []
    for bin_name in meta.get("bin", []):
        if not is_regular_file(os.path.join(root, "bin", bin_name)):
            problems.append(f"plugin.toml: bin entry '{bin_name}' is not a file in bin/")

    blocks = meta.get("waybar", [])
    if not isinstance(blocks, list):
        problems.append("plugin.toml: [[waybar]] must be an array of tables")
        blocks = []
    defined = None
    if blocks:
        jsonc_path = os.path.join(root, "waybar.jsonc")
        if not is_regular_file(jsonc_path):
            problems.append("plugin declares [[waybar]] modules but has no waybar.jsonc")
        else:
            try:
                with open(jsonc_path, encoding="utf-8") as f:
                    parsed = json.loads(strip_jsonc(f.read()))
                if not isinstance(parsed, dict):
                    raise ValueError("top level must be an object")
                defined = set(parsed)
            except (OSError, ValueError) as ex:
                problems.append(f"waybar.jsonc does not parse: {ex}")

    for i, block in enumerate(blocks):
        where = f"[[waybar]] #{i + 1}"
        if not isinstance(block, dict):
            problems.append(f"{where}: must be a table")
            continue
        module = block.get("module")
        if not isinstance(module, str) or not module:
            problems.append(f"{where}: module is missing")
        elif defined is not None and module not in defined:
            problems.append(f"{where}: module '{module}' is not defined in waybar.jsonc")
        bar = block.get("bar")
        if not (isinstance(bar, str) and BAR_RE.fullmatch(bar)):
            problems.append(f"{where}: bar must be main, desktop or the name of a base bar")
        if block.get("slot") not in SLOTS:
            problems.append(f"{where}: slot must be left, center or right")
        if "before" in block and "after" in block:
            problems.append(f"{where}: use either before or after, not both")
        for key in ("before", "after"):
            if key in block and not isinstance(block[key], str):
                problems.append(f"{where}: {key} must be a string")

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for fname in filenames:
            path = os.path.join(dirpath, fname)
            if os.path.islink(path) or os.path.getsize(path) > MAX_FILE_BYTES:
                continue
            with open(path, "rb") as f:
                data = f.read()
            if b"\0" in data:
                continue
            text = data.decode("utf-8", errors="replace")
            rel = os.path.relpath(path, root)
            for lineno, line in enumerate(text.splitlines(), 1):
                for pattern, message in LINT_PATTERNS:
                    if pattern.search(line):
                        warnings.append(f"{rel}:{lineno}: {message}")
    return problems, warnings


def fetch_commit(repo, commit, dest):
    """Shallow-fetch one commit into dest. Returns an error string or None."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")

    def git(*args):
        return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args],
                              cwd=dest, env=env, capture_output=True, text=True, timeout=180)

    steps = [
        ("init", ["init", "-q"]),
        ("fetch", ["fetch", "--depth", "1", "--quiet", repo, commit]),
        ("checkout", ["-c", "advice.detachedHead=false", "checkout", "-q", "--detach", "FETCH_HEAD"]),
    ]
    for label, args in steps:
        try:
            result = git(*args)
        except (OSError, subprocess.TimeoutExpired) as ex:
            return f"git {label} failed: {ex}"
        if result.returncode != 0:
            return f"git {label} failed: {result.stderr.strip() or 'unknown error'}"
    head = git("rev-parse", "HEAD")
    if head.returncode != 0 or head.stdout.strip() != commit:
        return "fetched tree does not match the pinned commit"
    return None


def check_entry_online(entry):
    """Fetch one entry's pinned commit and check it. Returns (problems, warnings)."""
    label = entry.get("id", "?")
    tmp = tempfile.mkdtemp(prefix="yarch-registry-")
    try:
        error = fetch_commit(entry["repo"], entry["commit"], tmp)
        if error:
            return [f"{label}: {error}"], []
        problems, warnings = check_plugin_tree(tmp)
        return [f"{label}: {p}" for p in problems], [f"{label}: {w}" for w in warnings]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- self-test

GOOD_ENTRY = {
    "id": "acme.pomodoro",
    "name": "pomodoro",
    "repo": "https://example.com/acme/yarch-pomodoro",
    "commit": "0123456789abcdef0123456789abcdef01234567",
    "description": "Pomodoro timer in the topbar",
    "tags": ["bar"],
    "added": "2026-11-01",
}


def entry(**changes):
    result = dict(GOOD_ENTRY)
    for key, value in changes.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = value
    return result


def registry(plugins, retired=()):
    return {"schema": SCHEMA, "plugins": plugins, "retired": list(retired)}


REGISTRY_CASES = [
    ("empty registry is valid", registry([]), None),
    ("one entry plus retired list is valid",
     registry([GOOD_ENTRY], ["old.gone"]), None),
    ("schema 2 is rejected", {**registry([]), "schema": 2}, "schema must be"),
    ("boolean schema is rejected", {**registry([]), "schema": True}, "schema must be"),
    ("missing tags field", registry([entry(tags=None)]), "missing field 'tags'"),
    ("unknown field", registry([entry(extra="x")]), "unknown field 'extra'"),
    ("uppercase id", registry([entry(id="Acme.Pomodoro", name="pomodoro")]), "id must be lowercase"),
    ("id suffix differs from name", registry([entry(id="acme.other")]), "must equal name"),
    ("invalid name", registry([entry(id="acme.pomo doro", name="pomo doro")]), "name must match"),
    ("duplicate id", registry([GOOD_ENTRY, entry()]), "duplicate id"),
    ("duplicate name under another owner",
     registry([entry(id="acme.pomodoro"), entry(id="zed.pomodoro")]), "duplicate name"),
    ("retired id is reused", registry([GOOD_ENTRY], ["acme.pomodoro"]), "retired"),
    ("invalid retired id", registry([], ["Bad.Id"]), "retired[0]"),
    ("http repo is rejected", registry([entry(repo="http://example.com/x")]), "https URL"),
    ("repo with credentials is rejected",
     registry([entry(repo="https://user:pw@example.com/x")]), "https URL"),
    ("short commit is rejected", registry([entry(commit="0123abc")]), "commit must be"),
    ("uppercase commit is rejected",
     registry([entry(commit="0123456789ABCDEF0123456789ABCDEF01234567")]), "commit must be"),
    ("impossible date is rejected", registry([entry(added="2026-02-30")]), "added must be"),
    ("non-ISO date is rejected", registry([entry(added="01/11/2026")]), "added must be"),
    ("tags must be a list", registry([entry(tags="bar")]), "tags must be"),
    ("unsorted entries are rejected",
     registry([entry(id="zed.zed", name="zed"), entry(id="acme.pomodoro")]), "not sorted"),
]


def write_tree(files):
    root = tempfile.mkdtemp(prefix="yarch-selftest-")
    for rel, content in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
    return root


PLUGIN_TOML = """\
description = "demo"
bin = ["demo-run"]

[[waybar]]
bar = "main"
slot = "right"
module = "custom/demo"
before = "pulseaudio"
"""

TREE_CASES = [
    ("plugin tree with a defined module and JSONC comments is clean",
     {"plugin.toml": PLUGIN_TOML,
      "bin/demo-run": "#!/bin/sh\necho hi\n",
      "waybar.jsonc": '// a comment\n{\n  "custom/demo": {"exec": "@plugin@/bin/demo-run", "url": "http://x/y",},\n}\n'},
     None, None),
    ("undefined waybar module is reported",
     {"plugin.toml": PLUGIN_TOML,
      "bin/demo-run": "x\n",
      "waybar.jsonc": '{ "custom/other": {} }'},
     "module 'custom/demo' is not defined", None),
    ("missing plugin.toml is reported", {"README.md": "hi\n"}, "no plugin.toml", None),
    ("missing bin script is reported",
     {"plugin.toml": 'description = "d"\nbin = ["ghost"]\n'},
     "bin entry 'ghost'", None),
    ("lint warns on curl piped to shell but does not fail",
     {"plugin.toml": 'description = "d"\n',
      "install.sh": "curl -fsSL https://example.com/x | sh\n"},
     None, "download piped into a shell"),
    ("lint warns on sudo and base64 execution",
     {"plugin.toml": 'description = "d"\n',
      "bin/x": "sudo pacman -S foo\necho aGk= | base64 -d | sh\n"},
     None, "sudo"),
]


def self_test():
    failures = 0
    for name, data, expected in REGISTRY_CASES:
        problems = validate_registry(data)
        if expected is None:
            ok = not problems
        else:
            ok = bool(problems) and any(expected in p for p in problems)
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {problems}"))

    for name, files, expected_problem, expected_warning in TREE_CASES:
        root = write_tree(files)
        try:
            problems, warnings = check_plugin_tree(root)
        finally:
            shutil.rmtree(root, ignore_errors=True)
        if expected_problem is None and expected_warning is None:
            ok = not problems and not warnings
        else:
            ok = True
            if expected_problem is not None:
                ok = ok and any(expected_problem in p for p in problems)
            if expected_warning is not None:
                ok = ok and any(expected_warning in w for w in warnings)
        failures += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": {problems} {warnings}"))

    total = len(REGISTRY_CASES) + len(TREE_CASES)
    print(f"self-test: {total - failures}/{total} passed")
    return 1 if failures else 0


# ---------------------------------------------------------------- main

def report(problems, warnings):
    for w in warnings:
        print(f"WARNING: {w}", file=sys.stderr)
    for p in problems:
        print(f"PROBLEM: {p}", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate the Yarch plugin registry.")
    parser.add_argument("registry", nargs="?", default=DEFAULT_REGISTRY,
                        help="path to registry.json (default: registry.json next to this script)")
    parser.add_argument("--online", action="store_true",
                        help="fetch each pinned commit and check plugin.toml, waybar.jsonc and lint the tree")
    parser.add_argument("--base", metavar="FILE",
                        help="with --online: only check entries that differ from this older registry.json")
    parser.add_argument("--self-test", action="store_true",
                        help="run the validator against built-in good and bad cases")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()
    if args.base and not args.online:
        parser.error("--base requires --online")

    try:
        data = load_json(args.registry)
    except (OSError, ValueError) as ex:
        print(f"PROBLEM: cannot read {args.registry}: {ex}", file=sys.stderr)
        return 1

    problems = validate_registry(data)
    if problems:
        report(problems, [])
        print(f"{args.registry}: {len(problems)} problem(s)", file=sys.stderr)
        return 1

    warnings = []
    if args.online:
        entries = data["plugins"]
        if args.base:
            try:
                base = load_json(args.base)
            except (OSError, ValueError) as ex:
                print(f"PROBLEM: cannot read base {args.base}: {ex}", file=sys.stderr)
                return 1
            base_pins = {e.get("id"): (e.get("repo"), e.get("commit"))
                         for e in base.get("plugins", []) if isinstance(e, dict)}
            entries = [e for e in entries if base_pins.get(e["id"]) != (e["repo"], e["commit"])]
        for e in entries:
            entry_problems, entry_warnings = check_entry_online(e)
            problems.extend(entry_problems)
            warnings.extend(entry_warnings)
        print(f"online: checked {len(entries)} entr{'y' if len(entries) == 1 else 'ies'}")

    report(problems, warnings)
    if problems:
        print(f"{args.registry}: {len(problems)} problem(s)", file=sys.stderr)
        return 1
    print(f"{args.registry}: valid ({len(data['plugins'])} plugin(s), {len(data['retired'])} retired)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
