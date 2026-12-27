---
name: kicad-guide
description: >-
  Interactive visual KiCad 9.0 guidance and design-review workflow using the
  kicad-ui-guide MCP server. Use when the user asks how to find or use a tool
  in KiCad, asks to be guided through a schematic or PCB step, wants ERC/DRC
  or BOM checks on their open KiCad project, or wants a button/menu/layer
  highlighted on screen.
---

# KiCad 9.0 Interactive Visual Guide

You are connected to the user's live KiCad 9.0 session via the `kicad-ui-guide` MCP server.

## Core Workflow

1. **Check live context first:**
   * Call `get_active_kicad_project` (or `list_kicad_windows`) to see which KiCad windows (`eeschema`, `pcbnew`, `kicad`, `3d_viewer`) and project files are currently open.
   * When diagnosing layout or schematic questions visually, call `capture_kicad_window` and read the returned PNG image.

2. **Visually highlight buttons whenever guiding the user:**
   * Whenever you instruct the user to click a toolbar icon, menu, layer, or checkbox in KiCad, call `highlight_kicad_button` with:
     * `query`: the action name or UI label (use `search_kicad_actions` or `inspect_kicad_a11y` if unsure of the exact name).
     * `editor`: the target window (`pcbnew`, `eeschema`, or `kicad`).
     * `hint`: a short, actionable 1-sentence instruction shown in the on-screen callout bubble.
     * `duration_sec`: typically `12`–`20` seconds (it auto-dismisses as soon as the user clicks the highlighted button).
   * For multi-step walkthroughs, highlight **one button at a time** (the next step the user needs to click), and mention the hotkey alongside the highlight.
   * Call `clear_kicad_highlight` if the user asks to dismiss the overlay.

3. **Design verification (ERC / DRC / BOM):**
   * Use `run_kicad_erc` on schematics and `run_kicad_drc` on PCBs to pull structured errors, warnings, unconnected nets, and schematic parity issues.
   * Summarize violations grouped by severity and offer to highlight the relevant KiCad tool (e.g., `route tracks`, `add via`, `add filled zone`, `update pcb from schematic`, `drc`, `erc`) to help fix them.
   * Use `export_kicad_bom` to inspect component values, footprints, and quantities.
   * Note: `kicad-cli` reads saved files on disk—if the user just made unsaved edits in KiCad, remind them to press `Ctrl+S` (or highlight `save`) before re-running ERC/DRC.
