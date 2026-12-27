# KiCad UI Guide (`kicad-ui-guide`)

A **hybrid AT-SPI2 + OpenCV icon-matching** UI button highlighter and **MCP server** for **KiCad 9.0 on Debian Linux** (works on both native X11 and Weston/Xwayland).

Designed to plug into any existing KiCad AI assistant or MCP workflow (such as `KiCAD-MCP-Server`, `KiPilot`, `KiCad-AI-Assistant`, Claude Desktop, Cursor, or Antigravity) to add live **"highlight this button"** visual guidance.

## How It Works (Option 3 Hybrid Architecture)

1. **Toolbar buttons (`wxAuiToolBar`) → OpenCV Icon Template Matching**
   * Reads your active `toolbar_icon_size` and `icon_theme` from `~/.config/kicad/9.0/kicad_common.json`.
   * Loads the exact matching PNG icon templates directly from KiCad's built-in `/usr/share/kicad/resources/images.tar.gz` (630 unique icon stems in light/dark themes across 16–64px).
   * Composites icons onto the live toolbar background color, runs FFT-accelerated `TM_CCOEFF_NORMED`, and refines scores while ignoring KiCad's bottom-right flyout dropdown triangles and active-button highlight fills.
2. **Menus, Checkboxes, Layers, Combo Boxes & Project Manager tiles → AT-SPI2 Accessibility**
   * Queries KiCad's live AT-SPI2 accessibility tree (`pyatspi`) for controls that aren't toolbar icons (e.g., `Place`, `Route`, `F.Cu`, `Footprints`, `Track: use netclass width`).
3. **Overlay → Pure X11 `override_redirect` + `ShapeBounding` / `ShapeInput`**
   * Renders a pulsing hollow ring around the exact button and a dark callout card with the action name, hotkey badge, and hint text.
   * Uses X11 `ShapeInput` (empty input region) so clicks pass straight through to KiCad without stealing focus, and auto-dismisses when you click the highlighted button, click the callout, or wait for timeout.

## Requirements (Debian / KiCad 9.0)

```bash
sudo apt-get install -y python3-opencv python3-numpy python3-pyatspi python3-xlib python3-pil x11-utils
```

## Quick CLI Usage

```bash
# Highlight a toolbar button in PCB Editor
PYTHONPATH="$PWD" python3 -m kicad_ui_guide.cli highlight "route tracks" \
  --editor pcbnew \
  --hint "Click here (or press X) to start routing copper traces"

# Highlight a Schematic Editor button
PYTHONPATH="$PWD" python3 -m kicad_ui_guide.cli highlight "add wire" \
  --editor eeschema \
  --hint "Press W or click here to draw wires"

# Highlight a menu or layer via AT-SPI2
PYTHONPATH="$PWD" python3 -m kicad_ui_guide.cli highlight "F.Cu" --editor pcbnew

# Locate without displaying an overlay
PYTHONPATH="$PWD" python3 -m kicad_ui_guide.cli locate "drc" --editor pcbnew

# Clear any active highlight
PYTHONPATH="$PWD" python3 -m kicad_ui_guide.cli clear
```

## Wiring Into Antigravity CLI (`agy`)

This repo includes a native Antigravity CLI plugin ([antigravity-plugin/](antigravity-plugin/)) that bundles the MCP server config and a `kicad-guide` skill so `agy` automatically inspects your open KiCad project, runs ERC/DRC/BOM checks, and highlights buttons on screen while guiding you:

```bash
chmod +x antigravity-plugin/install.sh
./antigravity-plugin/install.sh
agy plugin list
```

Inside an `agy` session, run `/mcp` to view/restart the `kicad` MCP server (or `agy plugin disable kicad-guide` to turn it off).

## Wiring Into Other MCP Clients / Plugins

### 1. Any MCP Client (Claude Desktop, Cursor, Antigravity, KiCad-AI-Assistant)

Add this entry alongside your existing KiCad MCP server (`KiCAD-MCP-Server`, `KiPilot`, etc.):

```json
{
  "mcpServers": {
    "kicad-ui-guide": {
      "command": "/usr/bin/python3",
      "args": ["-m", "kicad_ui_guide.mcp_server"],
      "env": {
        "PYTHONPATH": "/path/to/kicad-ui-guide",
        "DISPLAY": ":0"
      }
    }
  }
}
```

Available MCP tools (12 total):
* **Visual UI Guidance:**
  * `highlight_kicad_button(query, hint?, editor?, duration_sec?, prefer_method?)`
  * `locate_kicad_button(query, editor?, prefer_method?)`
  * `highlight_screen_rect(x, y, width, height, label?, hint?, hotkey?, duration_sec?)`
  * `clear_kicad_highlight()`
  * `list_kicad_windows()`
  * `search_kicad_actions(query?, editor?, limit?)`
  * `inspect_kicad_a11y(editor?, filter_text?, limit?)`
* **KiCad Project & `kicad-cli` Inspection:**
  * `get_active_kicad_project(project_path?)`
  * `run_kicad_erc(schematic_file?, max_violations?)`
  * `run_kicad_drc(pcb_file?, schematic_parity?, max_violations?)`
  * `export_kicad_bom(schematic_file?)`
  * `capture_kicad_window(editor?, output_path?)`

### 2. Direct Python Import (inside an existing Python plugin)

```python
import sys
sys.path.append("/path/to/kicad-ui-guide")
from kicad_ui_guide import highlight_target, clear_overlay

result = highlight_target(
    "drc",
    hint="Run Design Rules Check before exporting Gerbers",
    editor="pcbnew",
    duration_sec=12.0,
)
```
