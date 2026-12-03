-- minimal: sharp matte surfaces, 1px hairline borders, tight gaps, no blur.
-- Colours come from the active theme's palette (also serves themes with base = "minimal").
hl.config({
    general = {
        gaps_in     = 4,
        gaps_out    = 8,
        border_size = 1,
        col = {
            active_border   = yarch.rgba("frame", "ee"),
            inactive_border = yarch.rgba("frame_inactive", "88"),
        },
    },
    decoration = {
        rounding         = 4,
        active_opacity   = 1.0,
        inactive_opacity = 1.0,
        shadow = {
            enabled        = true,
            sharp          = false,
            range          = 14,
            render_power   = 3,
            offset         = "0 2",
            color          = yarch.rgba("shadow", "77"),
            color_inactive = yarch.rgba("shadow", "33"),
        },
        blur = { enabled = false },
    },
    misc = { background_color = yarch.rgb("desktop") },
})
