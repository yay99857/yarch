#!/usr/bin/env python3
"""Regenerate the theme cards in site/themes.html from themes/*/theme.toml.

The theme page shows the real palettes, descriptions and wallpapers, so it is
generated from the theme files instead of being edited by hand.

    python3 site/tools/gen_theme_cards.py          # rewrite the cards
    python3 site/tools/gen_theme_cards.py --check  # exit 1 if they are stale
"""

from __future__ import annotations

import html
import re
import sys
import tomllib
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "site" / "themes.html"
THEMES = ROOT / "themes"

START = "<!-- cards:start -->"
END = "<!-- cards:end -->"


def esc(value: str) -> str:
    return html.escape(value, quote=True)


def fold(text: str) -> str:
    """Lowercase and drop accents, so "Rosé Pine" matches "rose-pine"."""
    text = unicodedata.normalize("NFKD", text)
    return re.sub(r"[^a-z0-9]", "", text.encode("ascii", "ignore").decode().lower())


def tagline(description: str, name: str) -> str:
    """Drop the leading theme name: "Matte Black, pure obsidian" -> "Pure obsidian"."""
    if "," in description:
        head, rest = description.split(",", 1)
        normalized_name = fold(name)
        if normalized_name and normalized_name in fold(head):
            description = rest.strip()
    return description[:1].upper() + description[1:] if description else description


def card(name: str, theme: dict) -> str:
    colors = theme["colors"]
    scheme = theme.get("scheme", "dark")
    bg = colors["bg"]
    bg_alt = colors["bg_alt"]
    text = colors["text"]
    dim = colors.get("text_dim") or text
    accent = colors["accent"]
    line = colors.get("border") or accent
    swatches = [bg, bg_alt, accent, text, colors.get("ok") or text, colors.get("error") or text]

    style = (
        f"--p-bg:{esc(bg)};--p-bg2:{esc(bg_alt)};--p-text:{esc(text)};"
        f"--p-dim:{esc(dim)};--p-accent:{esc(accent)};--p-line:{esc(line)}"
    )
    description = esc(tagline(theme.get("description", ""), name))
    swatch_html = "".join(f'<i style="background:{esc(c)}"></i>' for c in swatches)

    return f'''        <article class="tcard" id="theme-{esc(name)}" data-scheme="{esc(scheme)}" style="{style}">
          <div class="tcard-shot" style="background-image:url('assets/img/themes/{esc(name)}.webp')">
            <div class="tbar" aria-hidden="true"><span class="tmenu">▲</span><span class="tws on"></span><span class="tws"></span><span class="tws"></span><span class="tclock">18:02</span></div>
            <div class="twin" aria-hidden="true">
              <div class="ttitle">ghostty</div>
              <div class="tbody"><span><b>~</b> yarch theme set</span><span class="dim">{esc(name)} · {esc(scheme)}</span><span><b>~</b> <i class="caret"></i></span></div>
            </div>
          </div>
          <div class="tcard-meta">
            <div class="tcard-head"><h3>{esc(name)}</h3><span class="scheme">{esc(scheme)}</span></div>
            <p>{description}</p>
            <div class="swatches" aria-hidden="true">{swatch_html}</div>
          </div>
        </article>'''


def build() -> str:
    cards = []
    for path in sorted(THEMES.glob("*/theme.toml")):
        name = path.parent.name
        with path.open("rb") as handle:
            theme = tomllib.load(handle)
        cards.append(card(name, theme))
    if not cards:
        raise SystemExit("no themes found in themes/")
    return "\n".join(cards)


def main() -> int:
    check = "--check" in sys.argv[1:]
    page = PAGE.read_text(encoding="utf-8")
    if START not in page or END not in page:
        raise SystemExit(f"markers not found in {PAGE}")

    head, rest = page.split(START, 1)
    _, tail = rest.split(END, 1)
    updated = f"{head}{START}\n{build()}\n{END}{tail}"

    if check:
        if updated != page:
            print("the theme cards are stale: run site/tools/gen_theme_cards.py")
            return 1
        print("theme cards are up to date")
        return 0

    if updated == page:
        print("theme cards are already up to date")
        return 0

    PAGE.write_text(updated, encoding="utf-8")
    print(f"wrote {PAGE.relative_to(ROOT)} ({len(list(THEMES.glob('*/theme.toml')))} themes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
