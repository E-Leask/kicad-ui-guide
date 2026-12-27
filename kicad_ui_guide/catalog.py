"""Curated KiCad 9.0 UI action catalog + fallback lookup against images.tar.gz icon stems."""

from __future__ import annotations

from dataclasses import dataclass, field
import difflib
import re
import tarfile
from pathlib import Path
from typing import Iterable


DEFAULT_IMAGES_TAR = Path("/usr/share/kicad/resources/images.tar.gz")


@dataclass(frozen=True)
class ActionEntry:
    id: str
    label: str
    icon: str
    editors: tuple[str, ...]
    hotkey: str = ""
    description: str = ""
    aliases: tuple[str, ...] = field(default_factory=tuple)
    a11y_names: tuple[str, ...] = field(default_factory=tuple)
    extra_icons: tuple[str, ...] = field(default_factory=tuple)

    @property
    def icon_stems(self) -> list[str]:
        stems = [self.icon, *self.extra_icons]
        return [s for i, s in enumerate(stems) if s and s not in stems[:i]]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "icon": self.icon,
            "extra_icons": list(self.extra_icons),
            "editors": list(self.editors),
            "hotkey": self.hotkey,
            "description": self.description,
            "aliases": list(self.aliases),
        }


# Curated high-frequency KiCad 9.0 actions across Project Manager, Schematic, and PCB Editors.
CURATED_ACTIONS: tuple[ActionEntry, ...] = (
    # --- Common / Project Manager ---
    ActionEntry(
        id="open_schematic_editor",
        label="Schematic Editor",
        icon="icon_eeschema",
        extra_icons=("icon_eeschema_24", "icon_eeschema_32"),
        editors=("kicad", "pcbnew"),
        description="Open the Schematic Editor",
        aliases=("schematic", "eeschema", "open schematic", "schematic editor"),
        a11y_names=("Schematic Editor", "Open Schematic Editor"),
    ),
    ActionEntry(
        id="open_pcb_editor",
        label="PCB Editor",
        icon="icon_pcbnew_24",
        extra_icons=("icon_pcbnew", "icon_pcbnew_32"),
        editors=("kicad", "eeschema"),
        description="Open the PCB Editor",
        aliases=("pcb", "pcbnew", "open pcb", "pcb editor", "board editor"),
        a11y_names=("PCB Editor", "Open PCB in board editor"),
    ),
    ActionEntry(
        id="open_symbol_editor",
        label="Symbol Editor",
        icon="module_editor",
        editors=("kicad", "eeschema"),
        description="Open the Symbol Editor",
        aliases=("symbol editor", "edit symbols"),
        a11y_names=("Symbol Editor",),
    ),
    ActionEntry(
        id="open_footprint_editor",
        label="Footprint Editor",
        icon="module_editor",
        editors=("kicad", "pcbnew"),
        description="Open the Footprint Editor",
        aliases=("footprint editor", "edit footprints"),
        a11y_names=("Footprint Editor",),
    ),
    ActionEntry(
        id="open_plugin_manager",
        label="Plugin and Content Manager",
        icon="icon_pcm",
        extra_icons=("icon_pcm_24",),
        editors=("kicad",),
        description="Install and manage KiCad plugins and libraries",
        aliases=("pcm", "plugins", "plugin manager", "content manager"),
        a11y_names=("Plugin and Content Manager",),
    ),
    ActionEntry(
        id="save",
        label="Save",
        icon="save",
        editors=("eeschema", "pcbnew", "kicad"),
        hotkey="Ctrl+S",
        description="Save current file",
        aliases=("save", "save board", "save schematic"),
        a11y_names=("Save",),
    ),
    ActionEntry(
        id="undo",
        label="Undo",
        icon="undo",
        editors=("eeschema", "pcbnew"),
        hotkey="Ctrl+Z",
        description="Undo last action",
        aliases=("undo",),
        a11y_names=("Undo",),
    ),
    ActionEntry(
        id="redo",
        label="Redo",
        icon="redo",
        editors=("eeschema", "pcbnew"),
        hotkey="Ctrl+Y",
        description="Redo last undone action",
        aliases=("redo",),
        a11y_names=("Redo",),
    ),
    ActionEntry(
        id="select_item",
        label="Select item(s)",
        icon="cursor",
        editors=("eeschema", "pcbnew"),
        hotkey="Esc",
        description="Default selection pointer tool",
        aliases=("select", "cursor", "pointer", "selection tool"),
        a11y_names=("Select item(s)", "Select"),
    ),
    ActionEntry(
        id="find",
        label="Find",
        icon="find",
        editors=("eeschema", "pcbnew"),
        hotkey="Ctrl+F",
        description="Find items in the current editor",
        aliases=("find", "search"),
        a11y_names=("Find",),
    ),
    ActionEntry(
        id="find_replace",
        label="Find and Replace",
        icon="find_replace",
        editors=("eeschema", "pcbnew"),
        hotkey="Ctrl+Alt+F",
        description="Find and replace text",
        aliases=("find and replace", "replace"),
        a11y_names=("Find and Replace",),
    ),
    ActionEntry(
        id="zoom_fit",
        label="Zoom to Fit",
        icon="zoom_fit_in_page",
        editors=("eeschema", "pcbnew"),
        hotkey="Home",
        description="Zoom to fit sheet or board",
        aliases=("zoom fit", "fit screen", "zoom to fit", "zoom page"),
        a11y_names=("Zoom to fit", "Zoom to Fit"),
    ),
    ActionEntry(
        id="zoom_in",
        label="Zoom In",
        icon="zoom_in",
        editors=("eeschema", "pcbnew"),
        hotkey="F1",
        description="Zoom in",
        aliases=("zoom in",),
        a11y_names=("Zoom In",),
    ),
    ActionEntry(
        id="zoom_out",
        label="Zoom Out",
        icon="zoom_out",
        editors=("eeschema", "pcbnew"),
        hotkey="F2",
        description="Zoom out",
        aliases=("zoom out",),
        a11y_names=("Zoom Out",),
    ),
    ActionEntry(
        id="toggle_grid",
        label="Show/Hide Grid",
        icon="grid",
        editors=("eeschema", "pcbnew"),
        description="Toggle grid visibility",
        aliases=("grid", "toggle grid", "show grid"),
        a11y_names=("Show Grid", "Grid"),
    ),
    ActionEntry(
        id="plot",
        label="Plot / Export Gerbers",
        icon="plot",
        editors=("eeschema", "pcbnew"),
        description="Open the Plot dialog (Gerbers/PDF/SVG)",
        aliases=("plot", "gerber", "export gerber", "gerbers", "fabrication"),
        a11y_names=("Plot",),
    ),
    ActionEntry(
        id="page_settings",
        label="Page Settings",
        icon="sheetset",
        editors=("eeschema", "pcbnew"),
        description="Configure page size and title block",
        aliases=("page settings", "sheet settings", "title block"),
        a11y_names=("Page Settings",),
    ),
    ActionEntry(
        id="board_setup",
        label="Board Setup / Schematic Setup",
        icon="config",
        editors=("pcbnew", "eeschema"),
        description="Configure design rules, stackup, net classes, and editor settings",
        aliases=("board setup", "setup", "design rules setup", "stackup", "schematic setup"),
        a11y_names=("Board Setup", "Schematic Setup"),
    ),
    ActionEntry(
        id="net_highlight",
        label="Highlight Net",
        icon="net_highlight",
        editors=("pcbnew",),
        hotkey="`",
        description="Highlight a net on the PCB",
        aliases=("highlight net", "net highlight", "trace net"),
        a11y_names=("Highlight Net",),
    ),
    ActionEntry(
        id="net_highlight_schematic",
        label="Highlight Net (Schematic)",
        icon="net_highlight_schematic",
        editors=("eeschema",),
        hotkey="`",
        description="Highlight a net in the Schematic Editor",
        aliases=("highlight schematic net", "schematic net highlight"),
        a11y_names=("Highlight Net",),
    ),
    ActionEntry(
        id="measure",
        label="Measure Distance",
        icon="measurement",
        editors=("pcbnew", "eeschema"),
        hotkey="Ctrl+Shift+M",
        description="Measure distance between two points",
        aliases=("measure", "ruler", "measurement", "distance"),
        a11y_names=("Measure", "Measure distance"),
    ),
    # --- Schematic Editor (eeschema) ---
    ActionEntry(
        id="add_symbol",
        label="Add a Symbol",
        icon="add_component",
        editors=("eeschema",),
        hotkey="A",
        description="Place a schematic symbol from libraries",
        aliases=("add symbol", "place symbol", "add component", "component", "symbol"),
        a11y_names=("Add a symbol", "Place Symbol"),
    ),
    ActionEntry(
        id="add_power",
        label="Add a Power Symbol",
        icon="add_power",
        editors=("eeschema",),
        hotkey="P",
        description="Place a power port (GND, VCC, +3V3, etc.)",
        aliases=("add power", "power symbol", "gnd", "vcc", "power port"),
        a11y_names=("Add a power port", "Add Power"),
    ),
    ActionEntry(
        id="add_wire",
        label="Add a Wire",
        icon="add_line",
        editors=("eeschema",),
        hotkey="W",
        description="Draw electrical wire connections",
        aliases=("wire", "add wire", "draw wire", "place wire"),
        a11y_names=("Add a wire", "Draw Wires"),
    ),
    ActionEntry(
        id="add_bus",
        label="Add a Bus",
        icon="add_bus",
        editors=("eeschema",),
        hotkey="B",
        description="Draw a multi-signal bus",
        aliases=("bus", "add bus", "draw bus"),
        a11y_names=("Add a bus",),
    ),
    ActionEntry(
        id="add_no_connect",
        label="Add a No-Connection Flag",
        icon="noconn",
        editors=("eeschema",),
        hotkey="Q",
        description="Mark an intentionally unconnected pin",
        aliases=("no connect", "no-connect", "noconn", "nc flag", "unconnected"),
        a11y_names=("Add a no-connection flag", "No Connection"),
    ),
    ActionEntry(
        id="add_junction",
        label="Add a Junction",
        icon="add_junction",
        editors=("eeschema",),
        hotkey="J",
        description="Add a wire junction dot",
        aliases=("junction", "add junction", "wire junction"),
        a11y_names=("Add a junction",),
    ),
    ActionEntry(
        id="add_label",
        label="Add a Net Label",
        icon="add_label",
        editors=("eeschema",),
        hotkey="L",
        description="Place a local net label",
        aliases=("label", "net label", "add label", "local label"),
        a11y_names=("Add a net label",),
    ),
    ActionEntry(
        id="add_global_label",
        label="Add a Global Label",
        icon="add_glabel",
        editors=("eeschema",),
        hotkey="Ctrl+L",
        description="Place a global net label across sheets",
        aliases=("global label", "glabel", "add global label"),
        a11y_names=("Add a global label",),
    ),
    ActionEntry(
        id="add_hierarchical_label",
        label="Add a Hierarchical Label",
        icon="add_hierarchical_label",
        editors=("eeschema",),
        hotkey="H",
        description="Place a hierarchical label for subsheets",
        aliases=("hierarchical label", "hlabel"),
        a11y_names=("Add a hierarchical label",),
    ),
    ActionEntry(
        id="add_hierarchical_sheet",
        label="Add a Hierarchical Sheet",
        icon="add_hierarchical_subsheet",
        editors=("eeschema",),
        hotkey="S",
        description="Create a hierarchical subsheet block",
        aliases=("hierarchical sheet", "subsheet", "add sheet"),
        a11y_names=("Add a hierarchical sheet",),
    ),
    ActionEntry(
        id="annotate_schematic",
        label="Fill in Schematic Symbol Reference Designators",
        icon="annotate",
        editors=("eeschema",),
        description="Automatically annotate R?, C?, U? reference designators",
        aliases=("annotate", "annotate schematic", "reference designators", "auto annotate"),
        a11y_names=("Fill in schematic symbol reference designators", "Annotate"),
    ),
    ActionEntry(
        id="run_erc",
        label="Electrical Rules Checker (ERC)",
        icon="erc",
        editors=("eeschema",),
        description="Run Electrical Rules Check on the schematic",
        aliases=("erc", "electrical rules check", "electrical rules checker", "check schematic"),
        a11y_names=("Perform electrical rules check", "ERC"),
    ),
    ActionEntry(
        id="assign_footprints",
        label="Assign Footprints",
        icon="icon_cvpcb_24",
        extra_icons=("icon_cvpcb",),
        editors=("eeschema",),
        description="Open Footprint Assignment Tool (CvPcb)",
        aliases=("assign footprints", "cvpcb", "footprint assignment"),
        a11y_names=("Run footprint assignment tool", "Assign Footprints"),
    ),
    ActionEntry(
        id="edit_symbol_fields",
        label="Edit Symbol Fields Table",
        icon="spreadsheet",
        editors=("eeschema",),
        description="Bulk edit component values, footprints, and BOM fields",
        aliases=("symbol fields", "fields table", "bulk edit", "spreadsheet", "bom table"),
        a11y_names=("Edit symbol fields", "Symbol Fields Table"),
    ),
    ActionEntry(
        id="generate_bom",
        label="Generate Bill of Materials (BOM)",
        icon="post_bom",
        editors=("eeschema",),
        description="Export Bill of Materials",
        aliases=("bom", "bill of materials", "export bom"),
        a11y_names=("Generate Bill of Materials", "BOM"),
    ),
    ActionEntry(
        id="simulator",
        label="SPICE Simulator",
        icon="simulator",
        editors=("eeschema",),
        description="Open the built-in SPICE circuit simulator",
        aliases=("simulate", "simulator", "spice", "ngspice"),
        a11y_names=("Show SPICE simulator", "Simulator"),
    ),
    ActionEntry(
        id="update_pcb_from_schematic",
        label="Update PCB from Schematic",
        icon="update_pcb_from_sch",
        editors=("eeschema", "pcbnew"),
        hotkey="F8",
        description="Sync schematic changes and footprints into the PCB",
        aliases=("update pcb", "update pcb from schematic", "sync pcb", "push to pcb", "f8"),
        a11y_names=("Update PCB with changes made to schematic", "Update PCB from Schematic"),
    ),
    # --- PCB Editor (pcbnew) ---
    ActionEntry(
        id="route_tracks",
        label="Route Tracks",
        icon="add_tracks",
        editors=("pcbnew",),
        hotkey="X",
        description="Interactively route copper traces",
        aliases=("route", "route tracks", "route single track", "add track", "trace", "draw trace", "copper track"),
        a11y_names=("Route tracks", "Route Single Track"),
    ),
    ActionEntry(
        id="route_diff_pair",
        label="Route Differential Pair",
        icon="ps_diff_pair",
        editors=("pcbnew",),
        hotkey="6",
        description="Route a differential signal pair (USB, HDMI, etc.)",
        aliases=("diff pair", "differential pair", "route diff pair", "usb routing"),
        a11y_names=("Route differential pair",),
    ),
    ActionEntry(
        id="tune_track_length",
        label="Tune Track Length",
        icon="ps_tune_length",
        extra_icons=("router_len_tuner",),
        editors=("pcbnew",),
        hotkey="7",
        description="Add meander/serpentine length tuning to a track",
        aliases=("tune length", "length tuning", "meander", "track length"),
        a11y_names=("Tune length of a single track",),
    ),
    ActionEntry(
        id="add_via",
        label="Add Free-Standing Via",
        icon="add_via",
        editors=("pcbnew",),
        hotkey="V",
        description="Place a free-standing via (or press V while routing)",
        aliases=("via", "add via", "place via", "stitching via"),
        a11y_names=("Add a free-standing via", "Add Via"),
    ),
    ActionEntry(
        id="add_filled_zone",
        label="Add a Filled Zone",
        icon="add_zone",
        editors=("pcbnew",),
        hotkey="Ctrl+Shift+Z",
        description="Draw a copper pour / ground plane zone",
        aliases=("zone", "filled zone", "copper pour", "ground plane", "gnd pour", "add zone"),
        a11y_names=("Add a filled zone", "Add Filled Zone"),
    ),
    ActionEntry(
        id="add_rule_area",
        label="Add a Rule Area (Keepout)",
        icon="add_keepout_area",
        editors=("pcbnew",),
        hotkey="Ctrl+Shift+K",
        description="Draw a keepout / DRC rule area",
        aliases=("keepout", "rule area", "add keepout", "add rule area"),
        a11y_names=("Add a rule area", "Keepout"),
    ),
    ActionEntry(
        id="add_footprint",
        label="Add a Footprint",
        icon="module",
        editors=("pcbnew",),
        hotkey="A",
        description="Place a footprint directly onto the PCB",
        aliases=("add footprint", "place footprint", "footprint"),
        a11y_names=("Add a footprint",),
    ),
    ActionEntry(
        id="run_drc",
        label="Design Rules Checker (DRC)",
        icon="erc",
        extra_icons=("drc",),
        editors=("pcbnew",),
        description="Run Design Rules Check to verify clearances and connectivity",
        aliases=("drc", "design rules check", "design rules checker", "check pcb", "check board"),
        a11y_names=("Show the design rules checker window", "DRC", "Design Rules Checker"),
    ),
    ActionEntry(
        id="open_3d_viewer",
        label="3D Viewer",
        icon="icon_3d",
        editors=("pcbnew",),
        hotkey="Alt+3",
        description="Open the 3D PCB preview window",
        aliases=("3d", "3d viewer", "3d view", "preview 3d"),
        a11y_names=("3D Viewer",),
    ),
    ActionEntry(
        id="add_graphic_line",
        label="Draw a Line",
        icon="add_graphical_segments",
        editors=("pcbnew", "eeschema"),
        hotkey="Ctrl+Shift+L",
        description="Draw a graphic line (e.g., on Edge.Cuts or Silkscreen)",
        aliases=("draw line", "graphic line", "edge cuts line", "board outline line"),
        a11y_names=("Draw a line",),
    ),
    ActionEntry(
        id="add_rectangle",
        label="Draw a Rectangle",
        icon="add_rectangle",
        editors=("pcbnew", "eeschema"),
        description="Draw a rectangle (commonly used for board outline on Edge.Cuts)",
        aliases=("rectangle", "draw rectangle", "add rectangle", "board outline box"),
        a11y_names=("Draw a rectangle",),
    ),
    ActionEntry(
        id="add_circle",
        label="Draw a Circle",
        icon="add_circle",
        editors=("pcbnew", "eeschema"),
        description="Draw a circle",
        aliases=("circle", "draw circle", "add circle"),
        a11y_names=("Draw a circle",),
    ),
    ActionEntry(
        id="add_arc",
        label="Draw an Arc",
        icon="add_arc",
        editors=("pcbnew", "eeschema"),
        description="Draw an arc",
        aliases=("arc", "draw arc", "add arc"),
        a11y_names=("Draw an arc",),
    ),
    ActionEntry(
        id="add_polygon",
        label="Draw a Polygon",
        icon="add_graphical_polygon",
        editors=("pcbnew", "eeschema"),
        description="Draw a graphical polygon",
        aliases=("polygon", "draw polygon", "add polygon"),
        a11y_names=("Draw a polygon",),
    ),
    ActionEntry(
        id="add_text",
        label="Add Text",
        icon="text",
        editors=("pcbnew", "eeschema"),
        hotkey="Ctrl+Shift+T",
        description="Add silkscreen or schematic text",
        aliases=("text", "add text", "silkscreen text"),
        a11y_names=("Add text", "Add a text item"),
    ),
    ActionEntry(
        id="add_dimension",
        label="Add Aligned Dimension",
        icon="add_aligned_dimension",
        editors=("pcbnew",),
        hotkey="Ctrl+Shift+H",
        description="Add a mechanical measurement dimension on the PCB",
        aliases=("dimension", "add dimension", "aligned dimension"),
        a11y_names=("Add an aligned linear dimension",),
    ),
    ActionEntry(
        id="set_grid_origin",
        label="Place Grid Origin",
        icon="grid_select_axis",
        editors=("pcbnew",),
        description="Set the relative grid origin point",
        aliases=("grid origin", "set origin", "origin"),
        a11y_names=("Place the grid origin point",),
    ),
    ActionEntry(
        id="toggle_ratsnest",
        label="Show/Hide Ratsnest",
        icon="general_ratsnest",
        editors=("pcbnew",),
        description="Toggle unrouted airwires (ratsnest)",
        aliases=("ratsnest", "airwires", "show ratsnest", "hide ratsnest"),
        a11y_names=("Show board ratsnest", "Ratsnest"),
    ),
    ActionEntry(
        id="toggle_zone_fill",
        label="Show Filled Areas of Zones",
        icon="show_zone",
        editors=("pcbnew",),
        description="Display copper zones as filled",
        aliases=("show zones", "filled zones", "zone display"),
        a11y_names=("Show filled areas of zones",),
    ),
    ActionEntry(
        id="python_console",
        label="Scripting Console",
        icon="py_script",
        editors=("pcbnew",),
        description="Open KiCad's embedded Python scripting console",
        aliases=("python", "console", "scripting console", "py console"),
        a11y_names=("Show the Python scripting console", "Scripting Console"),
    ),
)


_ICON_STEMS_CACHE: list[str] | None = None


def list_all_icon_stems(images_tar: Path = DEFAULT_IMAGES_TAR) -> list[str]:
    """Return sorted unique icon base names available in KiCad's images.tar.gz."""
    global _ICON_STEMS_CACHE
    if _ICON_STEMS_CACHE is not None and images_tar == DEFAULT_IMAGES_TAR:
        return _ICON_STEMS_CACHE
    if not images_tar.exists():
        return []
    stems: set[str] = set()
    with tarfile.open(images_tar, "r:gz") as tf:
        for member in tf.getmembers():
            name = member.name.lstrip("./")
            if not name.endswith(".png"):
                continue
            stem = re.sub(r"(_dark)?_\d+\.png$", "", name)
            stem = re.sub(r"(_dark)?\.png$", "", stem)
            if stem:
                stems.add(stem)
    result = sorted(stems)
    if images_tar == DEFAULT_IMAGES_TAR:
        _ICON_STEMS_CACHE = result
    return result


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def resolve_action(query: str, editor: str | None = None) -> ActionEntry | None:
    """Resolve a human query, alias, action ID, or raw icon stem to an ActionEntry."""
    q_norm = _normalize(query)
    if not q_norm:
        return None

    # 1. Exact ID / icon / alias / label match in curated actions
    candidates = [
        a for a in CURATED_ACTIONS if editor is None or editor in a.editors
    ]
    all_actions = candidates + [a for a in CURATED_ACTIONS if a not in candidates]

    for action in all_actions:
        keys = {
            _normalize(action.id),
            _normalize(action.label),
            _normalize(action.icon),
            *(_normalize(x) for x in action.aliases),
            *(_normalize(x) for x in action.a11y_names),
        }
        if q_norm in keys:
            return action

    # 2. Substring / token overlap scoring across curated actions
    q_tokens = set(q_norm.split())
    best_action: ActionEntry | None = None
    best_score = 0.0
    for action in CURATED_ACTIONS:
        editor_bonus = 0.15 if (editor and editor in action.editors) else 0.0
        search_fields = [action.id, action.label, action.icon, *action.aliases, *action.a11y_names]
        for field_val in search_fields:
            f_norm = _normalize(field_val)
            ratio = difflib.SequenceMatcher(None, q_norm, f_norm).ratio()
            f_tokens = set(f_norm.split())
            overlap = (
                len(q_tokens & f_tokens) / max(len(q_tokens | f_tokens), 1)
                if q_tokens
                else 0.0
            )
            score = max(ratio, overlap) + editor_bonus
            if score > best_score:
                best_score = score
                best_action = action

    if best_action is not None and best_score >= 0.72:
        return best_action

    # 3. Direct or fuzzy fallback against all ~630 icon stems in images.tar.gz
    stems = list_all_icon_stems()
    raw_stem = query.strip().lower().replace(" ", "_")
    if raw_stem in stems:
        return ActionEntry(
            id=raw_stem,
            label=raw_stem.replace("_", " ").title(),
            icon=raw_stem,
            editors=("eeschema", "pcbnew", "kicad"),
            description=f"Matched raw KiCad icon '{raw_stem}'",
        )

    close = difflib.get_close_matches(raw_stem, stems, n=1, cutoff=0.72)
    if close:
        stem = close[0]
        return ActionEntry(
            id=stem,
            label=stem.replace("_", " ").title(),
            icon=stem,
            editors=("eeschema", "pcbnew", "kicad"),
            description=f"Fuzzy-matched KiCad icon '{stem}'",
        )

    return None


def search_actions(query: str = "", editor: str | None = None, limit: int = 20) -> list[dict]:
    """Search curated KiCad actions and icon stems."""
    q_norm = _normalize(query)
    scored: list[tuple[float, ActionEntry]] = []
    for action in CURATED_ACTIONS:
        if editor and editor not in action.editors:
            continue
        if not q_norm:
            scored.append((1.0, action))
            continue
        haystack = " ".join(
            [action.id, action.label, action.icon, action.description, *action.aliases]
        ).lower()
        if q_norm in haystack:
            scored.append((1.0, action))
        else:
            ratio = difflib.SequenceMatcher(None, q_norm, _normalize(action.label)).ratio()
            if ratio >= 0.45:
                scored.append((ratio, action))

    scored.sort(key=lambda x: (-x[0], x[1].id))
    results = [a.to_dict() for _, a in scored[:limit]]

    if len(results) < limit and q_norm:
        seen_icons = {r["icon"] for r in results}
        for stem in list_all_icon_stems():
            if stem in seen_icons:
                continue
            if q_norm.replace(" ", "_") in stem or q_norm in stem.replace("_", " "):
                results.append(
                    {
                        "id": stem,
                        "label": stem.replace("_", " ").title(),
                        "icon": stem,
                        "editors": ["any"],
                        "hotkey": "",
                        "description": "KiCad built-in icon",
                        "aliases": [],
                    }
                )
                if len(results) >= limit:
                    break
    return results
