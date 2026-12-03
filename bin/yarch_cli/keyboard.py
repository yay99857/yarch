"""Keyboard layout: the console keymap and the XKB layout the desktop reads.

The installer writes both into /etc/vconsole.conf. This keeps them in sync when
the layout is changed later, and applies the change to the running session.

  yarch keyboard                    what is active now
  yarch keyboard set <keymap>       e.g. us, br-abnt2, de-latin1
  yarch keyboard menu               pick from the full, searchable list
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

from yarch_cli.core import Problem, fuzzel, info

VCONSOLE = Path("/etc/vconsole.conf")
KBD_MODEL_MAP = Path("/usr/share/systemd/kbd-model-map")

# Shown before the rest of the list: US is the default, the others cover most
# non-US keyboards. Everything else is one search away.
COMMON = ("us", "br-abnt2", "de-latin1", "fr", "es", "it", "pt-latin1", "uk")


def keymaps():
    """Every console keymap the system knows, sorted."""
    try:
        result = subprocess.run(["localectl", "list-keymaps"], capture_output=True, text=True)
    except OSError:
        return []
    return sorted(line.strip() for line in result.stdout.splitlines() if line.strip())


def xkb_for(keymap):
    """(layout, model, variant) for a console keymap, from systemd's own table.

    Unknown keymaps fall back to "us", exactly as the installer does. Generic PC
    models are dropped: only a model that matters (abnt2, jp106...) is kept.
    """
    layout, model, variant = "us", "", ""
    try:
        for line in KBD_MODEL_MAP.read_text().splitlines():
            fields = line.split()
            if len(fields) >= 2 and fields[0] == keymap:
                layout = fields[1]
                model = fields[2] if len(fields) > 2 else ""
                variant = fields[3] if len(fields) > 3 else ""
                break
    except OSError:
        pass
    layout = "us" if layout in ("", "-") else layout
    model = "" if model == "-" or model.startswith("pc10") else model
    variant = "" if variant == "-" else variant
    return layout, model, variant


def _values():
    values = {}
    try:
        text = VCONSOLE.read_text()
    except OSError:
        return values
    for line in text.splitlines():
        match = re.match(r'\s*([A-Za-z0-9_]+)\s*=\s*"?([^"]*)"?\s*$', line)
        if match:
            values[match.group(1)] = match.group(2)
    return values


def current():
    """What is active: the console keymap plus the desktop layout/variant/model."""
    values = _values()
    keymap = values.get("KEYMAP") or "us"
    layout, model, variant = xkb_for(keymap)
    return {
        "keymap": keymap,
        "layout": values.get("XKBLAYOUT") or layout,
        "model": values.get("XKBMODEL", model),
        "variant": values.get("XKBVARIANT", variant),
        "options": values.get("XKBOPTIONS", ""),
    }


def _write_vconsole(keymap, layout, model, variant, options):
    """Replace KEYMAP and the XKB* keys the desktop reads; keep everything else."""
    try:
        lines = VCONSOLE.read_text().splitlines()
    except OSError:
        lines = []
    managed = {"KEYMAP", "XKBLAYOUT", "XKBMODEL", "XKBVARIANT", "XKBOPTIONS"}
    kept = [line for line in lines if line.split("=", 1)[0].strip() not in managed]
    wanted = [f"KEYMAP={keymap}", f"XKBLAYOUT={layout}"]
    if model:
        wanted.append(f"XKBMODEL={model}")
    if variant:
        wanted.append(f"XKBVARIANT={variant}")
    if options:
        wanted.append(f"XKBOPTIONS={options}")
    text = "\n".join(kept + wanted) + "\n"

    if os.geteuid() == 0:
        VCONSOLE.parent.mkdir(parents=True, exist_ok=True)
        VCONSOLE.write_text(text)
        return
    try:
        result = subprocess.run(["sudo", "tee", str(VCONSOLE)], input=text, text=True,
                                stdout=subprocess.DEVNULL)
    except FileNotFoundError:
        raise Problem("sudo is not installed; run this as root")
    if result.returncode != 0:
        raise Problem(f"could not write {VCONSOLE}")


def _apply_live(layout, model, variant, options):
    """Tell the running Hyprland session, when there is one."""
    if not shutil.which("hyprctl"):
        return
    for key, value in (("input:kb_layout", layout), ("input:kb_model", model),
                       ("input:kb_variant", variant), ("input:kb_options", options)):
        subprocess.run(["hyprctl", "keyword", key, value],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def set_keymap(keymap):
    keymap = (keymap or "").strip()
    if not keymap:
        raise Problem("usage: yarch keyboard set <keymap>")
    available = keymaps()
    if available and keymap not in available:
        raise Problem(f"unknown keymap '{keymap}' (list them with: localectl list-keymaps)")

    layout, model, variant = xkb_for(keymap)
    options = current()["options"]
    _write_vconsole(keymap, layout, model, variant, options)

    sudo = [] if os.geteuid() == 0 else ["sudo"]
    try:
        subprocess.run([*sudo, "loadkeys", keymap],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except FileNotFoundError:
        pass
    _apply_live(layout, model, variant, options)

    desktop = layout + (f"/{variant}" if variant else "")
    detail = f"desktop {desktop}" + (f", model {model}" if model else "")
    info(f"keyboard: {keymap} ({detail})")


def _menu():
    available = keymaps()
    if not available:
        raise Problem("no keymaps found (is localectl available?)")
    now = current()["keymap"]
    ordered = []
    for name in (*COMMON, now):
        if name in available and name not in ordered:
            ordered.append(name)
    ordered += [name for name in available if name not in ordered]
    return fuzzel("keyboard  ", f"{now}  ·  type to search", ordered)


def cmd_keyboard(args):
    """Show, set or pick the console keymap; the desktop layout follows it."""
    if args.action == "set":
        set_keymap(args.keymap)
    elif args.action == "menu":
        choice = _menu()
        if choice:
            set_keymap(choice)
    else:
        now = current()
        desktop = now["layout"] + (f"/{now['variant']}" if now["variant"] else "")
        print(f"console  {now['keymap']}")
        print(f"desktop  {desktop}" + (f"  model {now['model']}" if now["model"] else ""))
