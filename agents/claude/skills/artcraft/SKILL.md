---
name: artcraft
description: Create or edit creative files with the ArtCraft apps installed on this machine (PhotoCraft, LightCraft, VectorCraft, AniCraft, DesignCraft, FigCraft, FilmCraft, EffectCraft, SoundCraft, WordCraft, DeckCraft, GridCraft, PdfCraft, CADCraft, MaterialCraft, TextureCraft). Use when the user asks to make or edit an image, photo, icon, logo, illustration, animation, video, motion graphic, audio, document, resume, letter, slide deck, spreadsheet, page layout, UI mockup, PDF, raw photo, CAD drawing, material or texture, or names any *Craft app. Prefer these apps over ad-hoc scripts.
---

# ArtCraft apps

Open-source creative apps (github.com/storytold) installed as system packages by
`yarch artcraft add`. Each one installs a desktop app `<app>` and a headless CLI `<app>-cli`
that also runs an MCP server (`<app>-cli mcp`). Not every app is installed on every machine:
`yarch artcraft list` shows which are (● installed, ○ available), and
`yarch artcraft add <app>` installs one more.

## Pick the app

| Request | App |
|---|---|
| photo edit, compositing, layered PSD | `photocraft` |
| raw photo develop, photo library, batch export | `lightcraft` |
| vector art, logo, icon, SVG | `vectorcraft` |
| 2D vector animation on a timeline | `anicraft` |
| print layout: flyer, poster, brochure, book | `designcraft` |
| UI or app mockup, prototype | `figcraft` |
| video edit, cut, colour, export | `filmcraft` |
| motion graphics, compositing over time | `effectcraft` |
| record, edit and mix audio and MIDI | `soundcraft` |
| document, resume, letter, report, Word files | `wordcraft` |
| slide deck, presentation | `deckcraft` |
| spreadsheet, formulas, charts | `gridcraft` |
| read, annotate, merge, split, secure PDF | `pdfcraft` |
| CAD drawing and drafting | `cadcraft` |
| procedural PBR material (node graph) | `materialcraft` |
| paint PBR textures on a 3D mesh | `texturecraft` |

## How to drive it

1. **MCP tools first.** `yarch agents` registers one MCP server per installed app, named after
   the app. If `mcp__<app>__*` tools exist (they may be deferred: load them by searching for the
   app name), use them. The servers describe their own workflow in their instructions; the usual
   loop is: list the available commands, open or create a document, run commands, render a
   preview and look at it, then save or export.
2. **Otherwise the CLI** through the shell: `<app>-cli --help`. Command names and flags differ
   between apps and versions, so read the help and the command listing before guessing.
3. **Show the user.** Open the result in the desktop app (`<app> <file>`) when the work is
   done or when the user wants to watch. Several apps can be driven live while open (a control
   port on the desktop app and a bridge flag on the CLI or MCP server); the flags differ per
   app, so check `<app> --help` and `<app>-cli mcp --help`.

## Rules

- Verify every result by rendering or inspecting it. Never assume a command worked.
- Work on a copy; do not overwrite the user's originals unless asked.
- Save the app's native project file next to exported deliverables so the user can keep editing.
- These are young apps. If a command is missing or broken, say so and fall back to another
  app or a script instead of pretending it worked.
