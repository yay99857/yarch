"""Lightweight GTK4 visual wallpaper selector for Yarch.

Opens a theme-matched floating grid window with cached thumbnails, live search,
keyboard navigation, live preview (Space), and Theme / All scope switching.
Falls back cleanly (returns False) when GTK4 / PyGObject is not available.
"""
from concurrent.futures import ThreadPoolExecutor
import random
from yarch_cli.core import *
from yarch_cli.themes import all_wallpapers, show_wallpaper, thumbnail_for

try:
    import gi
    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gio, GLib, Gtk
    HAS_GTK4 = True
except (ImportError, ValueError):
    Gdk = Gio = GLib = Gtk = None
    HAS_GTK4 = False


THUMB_W = 240
THUMB_H = 135


def picker_css(theme):
    """Build GTK4 CSS from the active theme's palette and corner radius."""
    colors_file = STATE / "colors.css"
    palette = colors_file.read_text() if colors_file.is_file() else (
        "".join(f"@define-color {k} {v};\n" for k, v in theme.colors.items())
    )
    hl = theme.meta.get("hyprlock") or {}
    fb = (theme.meta.get("fuzzel") or {}).get("border") or {}
    radius = int(fb.get("radius", hl.get("rounding", 8)))
    card_radius = max(0, radius)
    thumb_radius = max(0, radius - 2)
    return palette + f"""
window.yarch-wall-win {{
    background-color: @bg;
    color: @text;
}}
.yarch-wall-bar {{
    padding: 12px 14px 10px 14px;
    border-bottom: 1px solid @border;
    background-color: @bg;
}}
.yarch-wall-search {{
    background-color: @view;
    color: @text_bright;
    border: 1px solid @border;
    border-radius: {card_radius}px;
    padding: 4px 10px;
    font-family: "IBM Plex Mono", monospace;
    font-size: 13px;
}}
.yarch-wall-search:focus-within {{
    border-color: @accent;
}}
.yarch-wall-btn {{
    background-color: @bg_alt;
    color: @text_dim;
    border: 1px solid @border;
    border-radius: {card_radius}px;
    padding: 4px 12px;
    font-family: "IBM Plex Mono", monospace;
    font-size: 12px;
    font-weight: 600;
}}
.yarch-wall-btn:hover {{
    color: @text_bright;
    border-color: @accent;
}}
.yarch-wall-btn:checked {{
    background-color: @accent;
    color: @on_accent;
    border-color: @accent;
}}
.yarch-wall-count {{
    color: @text_faint;
    font-family: "IBM Plex Mono", monospace;
    font-size: 11px;
}}
.yarch-wall-grid {{
    padding: 14px;
    background-color: @bg;
}}
flowboxchild.yarch-wall-cell {{
    padding: 6px;
    border-radius: {card_radius}px;
    border: 2px solid transparent;
    background-color: @view;
    transition: border-color 120ms ease, background-color 120ms ease;
}}
flowboxchild.yarch-wall-cell:hover {{
    background-color: @bg_alt;
    border-color: @border;
}}
flowboxchild.yarch-wall-cell:selected {{
    background-color: @bg_alt;
    border-color: @accent;
}}
flowboxchild.yarch-wall-cell.active-wall {{
    border-color: @accent;
}}
.yarch-wall-frame {{
    border-radius: {thumb_radius}px;
    background-color: @bg_alt;
    border: 1px solid @border;
}}
.yarch-wall-title {{
    color: @text;
    font-family: "IBM Plex Mono", monospace;
    font-size: 12px;
    font-weight: 600;
    margin-top: 6px;
}}
.yarch-wall-meta {{
    color: @text_dim;
    font-family: "IBM Plex Mono", monospace;
    font-size: 10px;
}}
.yarch-wall-footer {{
    padding: 7px 14px;
    border-top: 1px solid @border;
    background-color: @bg;
    color: @text_faint;
    font-family: "IBM Plex Mono", monospace;
    font-size: 11px;
}}
"""


def run_picker(theme, current, show_all=False):
    """Launch the GTK4 visual wallpaper picker. Returns True if it ran, False to fall back."""
    if not HAS_GTK4 or not os.environ.get("WAYLAND_DISPLAY") and not os.environ.get("DISPLAY"):
        return False

    state = {
        "scope_all": bool(show_all),
        "current": current.resolve() if current else None,
        "entries": [],
        "query": "",
        "generation": 0,
    }
    pool = ThreadPoolExecutor(max_workers=4)

    app = Gtk.Application(application_id="dev.yarch.wallpaper",
                          flags=Gio.ApplicationFlags.NON_UNIQUE)

    def on_activate(application):
        css = Gtk.CssProvider()
        css.load_from_data(picker_css(theme).encode("utf-8"))
        display = Gdk.Display.get_default()
        if display:
            Gtk.StyleContext.add_provider_for_display(
                display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

        win = Gtk.ApplicationWindow(application=application, title="Yarch Wallpapers")
        win.set_default_size(1040, 660)
        win.set_decorated(False)
        win.add_css_class("yarch-wall-win")

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        win.set_child(root)

        # ── top bar ──
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        bar.add_css_class("yarch-wall-bar")
        root.append(bar)

        search = Gtk.SearchEntry()
        search.set_placeholder_text("Filter wallpapers...")
        search.set_hexpand(True)
        search.add_css_class("yarch-wall-search")
        bar.append(search)

        btn_theme = Gtk.ToggleButton(label=theme.name)
        btn_theme.add_css_class("yarch-wall-btn")
        btn_theme.set_active(not state["scope_all"])
        bar.append(btn_theme)

        btn_all = Gtk.ToggleButton(label="all")
        btn_all.add_css_class("yarch-wall-btn")
        btn_all.set_group(btn_theme)
        btn_all.set_active(state["scope_all"])
        bar.append(btn_all)

        btn_rand = Gtk.Button(label="random")
        btn_rand.add_css_class("yarch-wall-btn")
        bar.append(btn_rand)

        count_lbl = Gtk.Label(label="")
        count_lbl.add_css_class("yarch-wall-count")
        bar.append(count_lbl)

        # ── grid ──
        scroller = Gtk.ScrolledWindow()
        scroller.set_vexpand(True)
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        root.append(scroller)

        flow = Gtk.FlowBox()
        flow.add_css_class("yarch-wall-grid")
        flow.set_valign(Gtk.Align.START)
        flow.set_homogeneous(True)
        flow.set_min_children_per_line(2)
        flow.set_max_children_per_line(4)
        flow.set_column_spacing(12)
        flow.set_row_spacing(12)
        flow.set_selection_mode(Gtk.SelectionMode.SINGLE)
        flow.set_activate_on_single_click(False)
        scroller.set_child(flow)

        # ── footer hints ──
        footer = Gtk.Label(
            label="Enter / double-click: apply   ·   Space: live preview   ·   Tab: theme / all   ·   Ctrl+R: random   ·   Esc: close"
        )
        footer.set_xalign(0.0)
        footer.add_css_class("yarch-wall-footer")
        root.append(footer)

        def visible_cells():
            q = state["query"]
            out = []
            for cell, path, group in state["entries"]:
                hay = f"{path.stem} {group}".lower()
                if not q or all(tok in hay for tok in q.split()):
                    out.append((cell, path, group))
            return out

        def update_count():
            n = len(visible_cells())
            count_lbl.set_label(f"{n} image{'s' if n != 1 else ''}")

        def filter_fn(child):
            q = state["query"]
            if not q:
                return True
            hay = getattr(child, "_search_key", "")
            return all(tok in hay for tok in q.split())

        flow.set_filter_func(filter_fn)

        def mark_active(path):
            resolved = path.resolve()
            state["current"] = resolved
            for cell, p, _ in state["entries"]:
                if p.resolve() == resolved:
                    cell.add_css_class("active-wall")
                else:
                    cell.remove_css_class("active-wall")

        def apply_path(path, close=True):
            show_wallpaper(path, remember=theme.name)
            mark_active(path)
            if close:
                win.close()

        def selected_path():
            sel = flow.get_selected_children()
            if sel:
                return getattr(sel[0], "_wall_path", None)
            vis = visible_cells()
            return vis[0][1] if vis else None

        def load_thumb(gen, picture, path):
            thumb = thumbnail_for(path, f"{THUMB_W}x{THUMB_H}") or path

            def finish():
                if gen == state["generation"] and picture.get_parent() is not None:
                    picture.set_filename(str(thumb))
                return False

            GLib.idle_add(finish)

        def populate():
            state["generation"] += 1
            gen = state["generation"]
            while True:
                child = flow.get_first_child()
                if child is None:
                    break
                flow.remove(child)
            state["entries"].clear()

            items = all_wallpapers(theme) if state["scope_all"] else [(w, theme.name) for w in theme.wallpapers()]
            active_cell = None
            for path, group in items:
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)

                frame = Gtk.Box()
                frame.add_css_class("yarch-wall-frame")
                frame.set_size_request(THUMB_W, THUMB_H)
                frame.set_overflow(Gtk.Overflow.HIDDEN)

                pic = Gtk.Picture()
                pic.set_size_request(THUMB_W, THUMB_H)
                pic.set_content_fit(Gtk.ContentFit.COVER)
                pic.set_can_shrink(True)
                frame.append(pic)
                card.append(frame)

                is_cur = state["current"] is not None and path.resolve() == state["current"]
                title = Gtk.Label(label=("● " if is_cur else "") + path.stem)
                title.set_xalign(0.0)
                title.set_ellipsize(3)  # PANGO_ELLIPSIZE_END
                title.add_css_class("yarch-wall-title")
                card.append(title)

                if state["scope_all"]:
                    meta = Gtk.Label(label=group)
                    meta.set_xalign(0.0)
                    meta.set_ellipsize(3)
                    meta.add_css_class("yarch-wall-meta")
                    card.append(meta)

                cell = Gtk.FlowBoxChild()
                cell.set_child(card)
                cell.add_css_class("yarch-wall-cell")
                if is_cur:
                    cell.add_css_class("active-wall")
                    active_cell = cell
                cell._wall_path = path
                cell._search_key = f"{path.stem} {group}".lower()
                flow.append(cell)
                state["entries"].append((cell, path, group))
                pool.submit(load_thumb, gen, pic, path)

            flow.invalidate_filter()
            update_count()
            if active_cell is not None:
                flow.select_child(active_cell)
            elif state["entries"]:
                flow.select_child(state["entries"][0][0])

        def on_search_changed(_entry):
            state["query"] = search.get_text().strip().lower()
            flow.invalidate_filter()
            vis = visible_cells()
            if vis:
                flow.select_child(vis[0][0])
            update_count()

        def on_search_activate(_entry):
            p = selected_path()
            if p:
                apply_path(p, close=True)

        def on_child_activated(_flow, child):
            p = getattr(child, "_wall_path", None)
            if p:
                apply_path(p, close=True)

        def on_scope_toggled(btn):
            if not btn.get_active():
                return
            want_all = btn is btn_all
            if want_all != state["scope_all"]:
                state["scope_all"] = want_all
                populate()

        def pick_random():
            vis = visible_cells()
            if not vis:
                return
            pool_items = [x for x in vis if not state["current"] or x[1].resolve() != state["current"]] or vis
            cell, path, _ = random.choice(pool_items)
            flow.select_child(cell)
            apply_path(path, close=False)

        def on_key(_ctrl, keyval, _keycode, modifiers):
            ctrl = bool(modifiers & Gdk.ModifierType.CONTROL_MASK)
            if keyval == Gdk.KEY_Escape:
                win.close()
                return True
            if keyval == Gdk.KEY_Tab:
                if state["scope_all"]:
                    btn_theme.set_active(True)
                else:
                    btn_all.set_active(True)
                return True
            if ctrl and keyval in (Gdk.KEY_r, Gdk.KEY_R):
                pick_random()
                return True
            if ctrl and keyval in (Gdk.KEY_f, Gdk.KEY_F):
                search.grab_focus()
                return True
            in_search = search.has_focus() or (win.get_focus() is not None and win.get_focus().is_ancestor(search))
            if in_search and keyval == Gdk.KEY_Down:
                vis = visible_cells()
                if vis:
                    flow.select_child(vis[0][0])
                    vis[0][0].grab_focus()
                return True
            if not in_search:
                if keyval == Gdk.KEY_space:
                    p = selected_path()
                    if p:
                        apply_path(p, close=False)
                    return True
                if keyval in (Gdk.KEY_slash,):
                    search.grab_focus()
                    return True
                if keyval in (Gdk.KEY_r, Gdk.KEY_R):
                    pick_random()
                    return True
            return False

        search.connect("search-changed", on_search_changed)
        search.connect("activate", on_search_activate)
        flow.connect("child-activated", on_child_activated)
        btn_theme.connect("toggled", on_scope_toggled)
        btn_all.connect("toggled", on_scope_toggled)
        btn_rand.connect("clicked", lambda _b: pick_random())

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        key_ctrl.connect("key-pressed", on_key)
        win.add_controller(key_ctrl)

        populate()
        win.present()
        search.grab_focus()

    app.connect("activate", on_activate)
    try:
        app.run([])
    finally:
        pool.shutdown(wait=False)
    return True
