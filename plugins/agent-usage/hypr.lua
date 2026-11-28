-- The agent-usage summary (click the module) opens floating and centred.
hl.window_rule({
    name   = "float-ai-usage",
    match  = { class = "^dev\\.yarch\\.aiusage$" },
    float  = true,
    center = true,
    size   = { 620, 380 },
})
