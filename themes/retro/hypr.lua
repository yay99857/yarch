-- retro: thick frame, square corners, hard offset shadow, no blur or transparency.
-- Colours come from the active theme's palette (this file also serves themes with base = "retro").
hl.config({
    general = {
        gaps_in     = 6,
        gaps_out    = 16,
        border_size = 3,
        col = { active_border = yarch.rgba("frame"), inactive_border = yarch.rgba("frame_inactive") },
    },
    decoration = {
        rounding         = 0,
        active_opacity   = 1.0,
        inactive_opacity = 1.0,
        shadow = {
            enabled        = true,
            sharp          = true,
            range          = 6,
            render_power   = 1,
            offset         = "6 6",
            color          = yarch.rgba("shadow"),
            color_inactive = yarch.rgba("shadow", "99"),
        },
        blur = { enabled = false },
    },
    misc = { background_color = yarch.rgb("desktop") },
})
