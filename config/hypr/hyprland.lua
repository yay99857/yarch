-- Your Hyprland config. The defaults (binds, rules, autostart) live in the Yarch project
-- and update with it; this file is yours and is never overwritten.

-- Apps used by the default binds. Uncomment to change (the file manager is Thunar).
-- yarch_user = { terminal = "ghostty", browser = "firefox", files = "dolphin" }

-- The project is a checkout in ~/.local/share/yarch, or /usr/share/yarch when installed as a package.
local function yarch_project()
    local checkout = os.getenv("HOME") .. "/.local/share/yarch"
    local f = io.open(checkout .. "/default/hypr/yarch.lua", "r")
    if f then f:close() return checkout end
    return "/usr/share/yarch"
end
dofile((os.getenv("YARCH_PATH") or yarch_project()) .. "/default/hypr/yarch.lua")

-- Everything below runs after the defaults, so it wins. Monitors, extra binds, window rules:
-- hl.monitor({ output = "HDMI-A-1", mode = "1920x1080@75", position = "0x0", scale = 1 })
-- hl.bind("SUPER + A", hl.dsp.exec_cmd("my-app"))
