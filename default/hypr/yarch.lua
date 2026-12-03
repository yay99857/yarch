-- ─────────────────────────────────────────────
--  Yarch: Hyprland defaults
--  This file belongs to the project and updates with it. Do not edit it on a machine:
--  ~/.config/hypr/hyprland.lua loads it and then runs your own Lua, which wins.
--  Wiki: https://wiki.hypr.land/configuring/
-- ─────────────────────────────────────────────

-- Optional overrides, set in ~/.config/hypr/hyprland.lua BEFORE loading this file:
--   yarch_user = { terminal = "ghostty", browser = "firefox", files = "dolphin" }
local user     = yarch_user or {}
local home     = os.getenv("HOME")
-- This file's own project: a checkout in ~/.local/share/yarch, or /usr/share/yarch from the package.
local root     = os.getenv("YARCH_PATH") or (debug.getinfo(1, "S").source:match("^@(.*)/default/hypr/yarch%.lua$"))
                 or (home .. "/.local/share/yarch")
local terminal = user.terminal or "ghostty"
local browser  = user.browser or "firefox"
local files    = user.files or "thunar"          -- Thunar is in the base; override for another
local menu     = "fuzzel --config ~/.local/state/yarch/fuzzel/fuzzel.ini" -- base + theme colours
-- wallpaper, bars and notifications start through yarch, which merges defaults, theme and plugins
local yarch    = root .. "/bin/yarch "

-- The system keyboard layout: /etc/vconsole.conf carries XKBLAYOUT, XKBMODEL, XKBVARIANT and
-- XKBOPTIONS next to the console KEYMAP (the installer and `localectl set-x11-keymap` write
-- them). Without them the layout is US international. Override in ~/.config/hypr/hyprland.lua.
local function system_keyboard()
    local kb, f = {}, io.open("/etc/vconsole.conf", "r")
    if f then
        for line in f:lines() do
            local key, value = line:match('^%s*(XKB%u+)%s*=%s*"?([^"]*)"?%s*$')
            if key then kb[key] = value end
        end
        f:close()
    end
    if kb.XKBLAYOUT and kb.XKBLAYOUT ~= "" then
        return { layout = kb.XKBLAYOUT, model = kb.XKBMODEL or "", variant = kb.XKBVARIANT or "", options = kb.XKBOPTIONS or "" }
    end
    return { layout = "us", model = "", variant = "intl", options = "" }
end
local keyboard = system_keyboard()

-- ── monitors ─────────────────────────────────
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })

-- ── environment ──────────────────────────────
hl.env("XCURSOR_THEME", "Bibata-Modern-Classic")
hl.env("XCURSOR_SIZE", "22")
hl.env("HYPRCURSOR_THEME", "Bibata-Modern-Classic")
hl.env("HYPRCURSOR_SIZE", "22")
hl.env("QT_QPA_PLATFORM", "wayland;xcb")
hl.env("QT_QPA_PLATFORMTHEME", "kde")
hl.env("QT_WAYLAND_DISABLE_WINDOWDECORATION", "1")
hl.env("GDK_BACKEND", "wayland,x11,*")
hl.env("GTK_IM_MODULE", "simple") -- without it dead keys (accents) do not work in GTK apps such as Ghostty
hl.env("ELECTRON_OZONE_PLATFORM_HINT", "auto")
hl.env("MOZ_ENABLE_WAYLAND", "1")

-- ── autostart ────────────────────────────────
hl.on("hyprland.start", function()
    hl.exec_cmd("dbus-update-activation-environment --systemd --all")
    hl.exec_cmd(yarch .. "session start")
    hl.exec_cmd("systemctl --user start hyprpolkitagent")
    hl.exec_cmd("hypridle")
    hl.exec_cmd("nm-applet --indicator")
    hl.exec_cmd("wl-paste --type text --watch cliphist store")
    hl.exec_cmd("wl-paste --type image --watch cliphist store")
    hl.exec_cmd("hyprctl setcursor Bibata-Modern-Classic 22")
    hl.exec_cmd(root .. "/default/hypr/gtk-settings.sh")
end)

-- ── visual ───────────────────────────────────
hl.config({
    general = {
        gaps_in  = 6,
        gaps_out = 14,
        border_size = 1,
        col = {
            active_border   = "rgba(eba0b3ee)",
            inactive_border = "rgba(2a2838aa)",
        },
        resize_on_border = true,
        layout = "dwindle",
    },

    decoration = {
        rounding       = 0,
        active_opacity   = 1.0,
        inactive_opacity = 0.96,
        shadow = {
            enabled      = true,
            range        = 24,
            render_power = 3,
            color        = "rgba(05040acc)",
        },
        blur = {
            enabled  = true,
            size     = 6,
            passes   = 3,
            vibrancy = 0.17,
            noise    = 0.02,
        },
    },

    animations = { enabled = true },
    dwindle    = { preserve_split = true },

    misc = {
        disable_hyprland_logo    = true,
        disable_splash_rendering = true,
        force_default_wallpaper  = 0,
        background_color         = "rgb(12111b)",
        focus_on_activate        = true,
    },

    ecosystem = {
        no_update_news  = true,
        no_donation_nag = true,
    },

    input = {
        kb_layout    = keyboard.layout,
        kb_variant   = keyboard.variant,
        kb_model     = keyboard.model,
        kb_options   = keyboard.options,
        follow_mouse = 1,
        sensitivity  = 0,
        accel_profile = "flat",
        repeat_rate  = 40,
        repeat_delay = 280,
    },
})

-- smooth, fast animations
hl.curve("smooth", { type = "bezier", points = { {0.25, 1}, {0.5, 1} } })
hl.curve("quick",  { type = "bezier", points = { {0.15, 0}, {0.1, 1} } })
hl.curve("easy",   { type = "spring", mass = 1, stiffness = 238.1191, damping = 24.21279333 })

hl.animation({ leaf = "global",     enabled = true, speed = 10, bezier = "default" })
hl.animation({ leaf = "windowsIn",  enabled = true, speed = 4,  spring = "easy",   style = "popin 92%" })
hl.animation({ leaf = "windowsOut", enabled = true, speed = 2,  bezier = "quick",  style = "popin 92%" })
hl.animation({ leaf = "windows",    enabled = true, speed = 4,  spring = "easy" })
hl.animation({ leaf = "border",     enabled = true, speed = 6,  bezier = "smooth" })
hl.animation({ leaf = "fade",       enabled = true, speed = 3,  bezier = "quick" })
hl.animation({ leaf = "layers",     enabled = true, speed = 3,  bezier = "quick",  style = "fade" })
hl.animation({ leaf = "workspaces", enabled = true, speed = 3,  bezier = "smooth", style = "slidefade 12%" })

-- ── rules ────────────────────────────────────
hl.window_rule({ name = "suppress-maximize", match = { class = ".*" }, suppress_event = "maximize" })
hl.window_rule({
    name  = "fix-xwayland-drags",
    match = { class = "^$", title = "^$", xwayland = true, float = true, fullscreen = false, pin = false },
    no_focus = true,
})
hl.window_rule({
    name  = "float-utils",
    match = { class = "^(org.pulseaudio.pavucontrol|blueman-manager|nm-connection-editor|com.gabm.satty|xdg-desktop-portal-gtk|org.kde.polkit-kde-authentication-agent-1|hyprland-run)$" },
    float = true,
    center = true,
})

hl.window_rule({ name = "float-wifi", match = { class = "^dev\\.yarch\\.wifi$" }, float = true, center = true, size = { 640, 460 } })
hl.window_rule({ name = "float-wallpaper", match = { class = "^dev\\.yarch\\.wallpaper$" }, float = true, center = true, size = { 1040, 660 } })

hl.layer_rule({ name = "blur-bar",    match = { namespace = "^waybar$" },        blur = true, ignore_alpha = 0.3 })
hl.layer_rule({ name = "blur-notify", match = { namespace = "^swaync-.*$" },     blur = true, ignore_alpha = 0.3 })
hl.layer_rule({ name = "blur-menu",   match = { namespace = "^launcher$" },      blur = true, ignore_alpha = 0.3 })

-- ── binds ────────────────────────────────────
local mod = "SUPER"
local function bind(keys, dsp, desc, opts)
    local o = {}
    if type(desc) == "table" then
        for k, v in pairs(desc) do o[k] = v end
    else
        if opts then for k, v in pairs(opts) do o[k] = v end end
        if desc then o.desc = desc end
    end
    hl.bind(mod .. " + " .. keys, dsp, o)
end
local exec = hl.dsp.exec_cmd

bind("Return",         exec(terminal),                                          "Open terminal")
bind("Space",          exec(menu),                                              "App launcher")
bind("D",              exec(menu),                                              "App launcher")
bind("E",              exec(files),                                             "Open file manager")
bind("B",              exec(browser),                                           "Open browser")
bind("Q",              hl.dsp.window.close(),                                   "Close active window")
bind("F",              hl.dsp.window.fullscreen({ mode = "fullscreen" }),       "Toggle fullscreen")
bind("SHIFT + M",      hl.dsp.window.fullscreen({ mode = "maximized" }),        "Toggle maximize")
bind("N",              exec(terminal .. " --class=dev.yarch.wifi -e nmtui-connect"), "Wi-Fi manager")
bind("M",              exec("blueman-manager"),                                 "Bluetooth manager")
bind("SHIFT + V",      hl.dsp.window.float({ action = "toggle" }),              "Toggle floating window")
bind("P",              hl.dsp.window.pseudo(),                                  "Toggle pseudo-tiling")
bind("J",              hl.dsp.layout("togglesplit"),                            "Toggle split direction")
bind("SHIFT + N",      exec("swaync-client -t -sw"),                            "Toggle notification center")
bind("ALT + Space",    exec(yarch .. "menu"),                                   "Open Yarch menu")
bind("slash",          exec(yarch .. "keybinds"),                               "Search keybinds")
bind("T",              exec(yarch .. "theme menu"),                             "Choose theme")
bind("SHIFT + T",      exec(yarch .. "theme next"),                             "Next theme")
bind("W",              exec(yarch .. "wallpaper next"),                         "Next wallpaper")
bind("SHIFT + W",      exec(yarch .. "wallpaper menu"),                         "Visual wallpaper picker")
bind("period",         exec("hyprpicker -a"),                                   "Pick colour from screen")
bind("Escape",         exec("loginctl lock-session"),                           "Lock screen")
bind("SHIFT + E",      exec(yarch .. "power"),                                  "Power menu")
bind("SHIFT + R",      function()
    hl.dispatch(hl.dsp.reload_config())
    hl.dispatch(exec(yarch .. "bar restart"))
end, "Reload Hyprland and topbar")

-- screenshots
local shot = "grim -g \"$(slurp -d)\" - | satty -f - --copy-command wl-copy --early-exit"
hl.bind("Print",         exec(shot),                 { desc = "Screenshot region (annotate)" })
hl.bind("SHIFT + Print", exec("grim - | wl-copy"),   { desc = "Screenshot full screen (copy)" })
bind("SHIFT + S",        exec(shot),                 "Screenshot region (annotate)")

-- focus / move / resize
local dirs = { left = "left", right = "right", up = "up", down = "down", H = "left", L = "right", K = "up" }
for key, d in pairs(dirs) do
    bind(key, hl.dsp.focus({ direction = d }), "Focus window " .. d)
end
for _, d in ipairs({ "left", "right", "up", "down" }) do
    bind("SHIFT + " .. d, hl.dsp.window.move({ direction = d }), "Move window " .. d)
end
local rs = {
    left  = { -40, 0,   "Resize window narrower" },
    right = {  40, 0,   "Resize window wider" },
    up    = {  0, -40,  "Resize window shorter" },
    down  = {  0,  40,  "Resize window taller" },
}
for key, v in pairs(rs) do
    bind("CTRL + " .. key, hl.dsp.window.resize({ x = v[1], y = v[2], relative = true }), v[3], { repeating = true })
end

-- workspaces
for i = 1, 9 do
    bind(tostring(i),              hl.dsp.focus({ workspace = i }), "Switch to workspace " .. i)
    bind("SHIFT + " .. tostring(i), hl.dsp.window.move({ workspace = i }), "Move window to workspace " .. i)
end
bind("grave",          hl.dsp.workspace.toggle_special("scratch"),        "Toggle scratchpad")
bind("SHIFT + grave",  hl.dsp.window.move({ workspace = "special:scratch" }), "Move window to scratchpad")
bind("mouse_down",     hl.dsp.focus({ workspace = "e+1" }),               "Next workspace")
bind("mouse_up",       hl.dsp.focus({ workspace = "e-1" }),               "Previous workspace")

-- mouse
bind("mouse:272", hl.dsp.window.drag(),   { mouse = true, desc = "Move window (mouse)" })
bind("mouse:273", hl.dsp.window.resize(), { mouse = true, desc = "Resize window (mouse)" })

-- media / volume / brightness (OSD via swaync)
hl.bind("XF86AudioRaiseVolume",  exec(yarch .. "osd volume +5%"),     { locked = true, repeating = true, desc = "Volume up (+5%)" })
hl.bind("XF86AudioLowerVolume",  exec(yarch .. "osd volume -5%"),     { locked = true, repeating = true, desc = "Volume down (-5%)" })
hl.bind("XF86AudioMute",         exec(yarch .. "osd volume mute"),    { locked = true, desc = "Mute / unmute audio" })
hl.bind("XF86MonBrightnessUp",   exec(yarch .. "osd brightness +5%"), { locked = true, repeating = true, desc = "Brightness up (+5%)" })
hl.bind("XF86MonBrightnessDown", exec(yarch .. "osd brightness -5%"), { locked = true, repeating = true, desc = "Brightness down (-5%)" })
hl.bind("XF86AudioPlay",         exec("playerctl play-pause"),        { locked = true, desc = "Media play / pause" })
hl.bind("XF86AudioNext",         exec("playerctl next"),              { locked = true, desc = "Next media track" })
hl.bind("XF86AudioPrev",         exec("playerctl previous"),          { locked = true, desc = "Previous media track" })

-- VM / remote-desktop passthrough: forwards all SUPER+* binds into the focused window
_G.yarch_has_passthrough = true
hl.bind("CTRL + ALT + P", function()
    hl.dispatch(hl.dsp.submap("passthrough"))
    hl.dispatch(hl.dsp.exec_cmd('notify-send -a yarch -t 2000 "VM passthrough ON  (CTRL+ALT+P to exit)"'))
end, { desc = "Enter VM passthrough mode" })
hl.define_submap("passthrough", function()
    hl.bind("CTRL + ALT + P", function()
        hl.dispatch(hl.dsp.submap("reset"))
        hl.dispatch(hl.dsp.exec_cmd('notify-send -a yarch -t 2000 "VM passthrough OFF"'))
    end, { desc = "Exit VM passthrough mode" })
end)

-- ── theme and plugins (yarch) ────────────────
-- Generated by `yarch apply`: the active theme's hypr.lua and that of each enabled plugin.
for _, name in ipairs({ "theme.lua", "plugins.lua" }) do
    local path = home .. "/.local/state/yarch/hypr/" .. name
    local f = io.open(path)
    if f then
        f:close()
        dofile(path)
    end
end
