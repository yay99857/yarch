-- Your Hyprland config. The defaults (binds, rules, autostart) live in the Yarch project
-- and update with it; this file is yours and is never overwritten.

-- Apps used by the default binds. Uncomment to change.
-- yarch_user = { terminal = "ghostty", browser = "firefox", files = "dolphin" }

dofile((os.getenv("YARCH_PATH") or (os.getenv("HOME") .. "/.local/share/yarch")) .. "/default/hypr/yarch.lua")

-- Everything below runs after the defaults, so it wins. Monitors, extra binds, window rules:
-- hl.monitor({ output = "HDMI-A-1", mode = "1920x1080@75", position = "0x0", scale = 1 })
-- hl.bind("SUPER + A", hl.dsp.exec_cmd("my-app"))
