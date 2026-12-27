"""Zero-dependency JSON-RPC 2.0 stdio MCP server for KiCad UI highlighting and guidance."""

from __future__ import annotations

import json
import sys
from typing import Any

from .a11y import list_a11y_nodes
from .catalog import search_actions
from .kicad_project import (
    capture_kicad_window_png,
    export_kicad_bom,
    get_active_kicad_project,
    run_kicad_drc,
    run_kicad_erc,
)
from .locator import locate_ui_target
from .overlay import clear_overlay, highlight_rect, highlight_target
from .window import list_kicad_windows


SERVER_INFO = {
    "name": "kicad-ui-guide",
    "version": "0.1.0",
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "highlight_kicad_button",
        "description": (
            "Locate a KiCad 9.0 UI button, toolbar icon, menu, layer, or control on screen using "
            "hybrid OpenCV icon template matching + AT-SPI2 accessibility, and display a pulsing, "
            "click-through highlight ring and callout bubble pointing the user to it."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "Action name, button label, alias, or KiCad icon stem "
                        "(e.g., 'route tracks', 'drc', 'erc', 'add wire', 'add via', "
                        "'add filled zone', 'update pcb from schematic', 'F.Cu', 'Place')."
                    ),
                },
                "hint": {
                    "type": "string",
                    "description": "Short guidance message shown in the callout bubble below the highlighted button.",
                    "default": "",
                },
                "editor": {
                    "type": "string",
                    "enum": ["pcbnew", "eeschema", "kicad", "footprint_editor", "symbol_editor", "3d_viewer"],
                    "description": "Optional target KiCad editor window. If omitted, picks the active/best matching window.",
                },
                "duration_sec": {
                    "type": "number",
                    "description": "How long to keep the highlight visible before auto-dismissing (seconds).",
                    "default": 10.0,
                },
                "prefer_method": {
                    "type": "string",
                    "enum": ["auto", "icon", "a11y"],
                    "default": "auto",
                    "description": "Locator strategy preference (default: auto hybrid).",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "locate_kicad_button",
        "description": (
            "Locate a KiCad UI element on screen and return its coordinates, detection method, "
            "and confidence without showing an overlay."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "editor": {
                    "type": "string",
                    "enum": ["pcbnew", "eeschema", "kicad", "footprint_editor", "symbol_editor", "3d_viewer"],
                },
                "prefer_method": {
                    "type": "string",
                    "enum": ["auto", "icon", "a11y"],
                    "default": "auto",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "highlight_screen_rect",
        "description": "Directly highlight a known screen rectangle (x, y, width, height) with a pulsing overlay.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "x": {"type": "integer"},
                "y": {"type": "integer"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "label": {"type": "string", "default": ""},
                "hint": {"type": "string", "default": ""},
                "hotkey": {"type": "string", "default": ""},
                "duration_sec": {"type": "number", "default": 10.0},
            },
            "required": ["x", "y", "width", "height"],
        },
    },
    {
        "name": "clear_kicad_highlight",
        "description": "Immediately dismiss any active KiCad UI highlight overlay.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_kicad_windows",
        "description": "List all currently open, visible KiCad windows with their editor type, title, and geometry.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "search_kicad_actions",
        "description": "Search the built-in KiCad 9.0 action catalog and 630 icon stems to find exact action IDs and hotkeys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "default": ""},
                "editor": {"type": "string"},
                "limit": {"type": "integer", "default": 20},
            },
        },
    },
    {
        "name": "inspect_kicad_a11y",
        "description": "Inspect visible AT-SPI2 UI controls (menus, checkboxes, combo boxes, layers, tabs) on open KiCad windows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "editor": {"type": "string"},
                "filter_text": {"type": "string", "default": ""},
                "limit": {"type": "integer", "default": 60},
            },
        },
    },
    {
        "name": "get_active_kicad_project",
        "description": (
            "Detect the currently open KiCad 9.0 project (.kicad_pro, .kicad_sch, .kicad_pcb) "
            "from the running KiCad process or recent history, along with open editor windows."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {
                    "type": "string",
                    "description": "Optional explicit path to a project directory or .kicad_pro/.kicad_sch/.kicad_pcb file.",
                }
            },
        },
    },
    {
        "name": "run_kicad_erc",
        "description": "Run Electrical Rules Check (ERC) via kicad-cli on the active (or specified) schematic and return structured violations.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schematic_file": {
                    "type": "string",
                    "description": "Optional path to .kicad_sch. Omit to use the currently open KiCad project.",
                },
                "max_violations": {"type": "integer", "default": 50},
            },
        },
    },
    {
        "name": "run_kicad_drc",
        "description": "Run Design Rules Check (DRC) via kicad-cli on the active (or specified) PCB and return violations, unconnected nets, and parity issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "pcb_file": {
                    "type": "string",
                    "description": "Optional path to .kicad_pcb. Omit to use the currently open KiCad project.",
                },
                "schematic_parity": {"type": "boolean", "default": True},
                "max_violations": {"type": "integer", "default": 50},
            },
        },
    },
    {
        "name": "export_kicad_bom",
        "description": "Export the Bill of Materials (BOM) from the active (or specified) schematic as structured rows.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "schematic_file": {
                    "type": "string",
                    "description": "Optional path to .kicad_sch. Omit to use the currently open KiCad project.",
                }
            },
        },
    },
    {
        "name": "capture_kicad_window",
        "description": "Capture a live PNG screenshot of an open KiCad window (pcbnew, eeschema, kicad, 3d_viewer) and return the file path for visual inspection.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "editor": {
                    "type": "string",
                    "enum": ["pcbnew", "eeschema", "kicad", "footprint_editor", "symbol_editor", "3d_viewer"],
                },
                "output_path": {"type": "string"},
            },
        },
    },
]


def _handle_tool_call(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "highlight_kicad_button":
        return highlight_target(
            query=str(args["query"]),
            hint=str(args.get("hint", "")),
            editor=args.get("editor"),
            duration_sec=float(args.get("duration_sec", 10.0)),
            prefer_method=str(args.get("prefer_method", "auto")),
            blocking=False,
        )
    if name == "locate_kicad_button":
        return locate_ui_target(
            query=str(args["query"]),
            editor=args.get("editor"),
            prefer_method=str(args.get("prefer_method", "auto")),
        ).to_dict()
    if name == "highlight_screen_rect":
        return highlight_rect(
            x=int(args["x"]),
            y=int(args["y"]),
            width=int(args["width"]),
            height=int(args["height"]),
            label=str(args.get("label", "")),
            hint=str(args.get("hint", "")),
            hotkey=str(args.get("hotkey", "")),
            duration_sec=float(args.get("duration_sec", 10.0)),
            blocking=False,
        )
    if name == "clear_kicad_highlight":
        return {"cleared": clear_overlay()}
    if name == "list_kicad_windows":
        return {"windows": [w.to_dict() for w in list_kicad_windows()]}
    if name == "search_kicad_actions":
        return {
            "actions": search_actions(
                query=str(args.get("query", "")),
                editor=args.get("editor"),
                limit=int(args.get("limit", 20)),
            )
        }
    if name == "inspect_kicad_a11y":
        nodes = list_a11y_nodes(editor=args.get("editor"))
        ft = str(args.get("filter_text", "")).lower().strip()
        if ft:
            nodes = [
                n for n in nodes if ft in n.name.lower() or ft in n.description.lower() or ft in n.role.lower()
            ]
        limit = int(args.get("limit", 60))
        return {"count": len(nodes), "nodes": [n.to_dict() for n in nodes[:limit]]}
    if name == "get_active_kicad_project":
        return get_active_kicad_project(project_path=args.get("project_path"))
    if name == "run_kicad_erc":
        return run_kicad_erc(
            schematic_file=args.get("schematic_file"),
            max_violations=int(args.get("max_violations", 50)),
        )
    if name == "run_kicad_drc":
        return run_kicad_drc(
            pcb_file=args.get("pcb_file"),
            schematic_parity=bool(args.get("schematic_parity", True)),
            max_violations=int(args.get("max_violations", 50)),
        )
    if name == "export_kicad_bom":
        return export_kicad_bom(schematic_file=args.get("schematic_file"))
    if name == "capture_kicad_window":
        return capture_kicad_window_png(
            editor=args.get("editor"),
            output_path=args.get("output_path"),
        )
    raise ValueError(f"Unknown tool: {name}")


def _send(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue

        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        # Notifications have no id and require no response
        if req_id is None:
            continue

        try:
            if method == "initialize":
                proto = params.get("protocolVersion", "2024-11-05")
                _send(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "protocolVersion": proto,
                            "capabilities": {"tools": {}},
                            "serverInfo": SERVER_INFO,
                        },
                    }
                )
            elif method == "ping":
                _send({"jsonrpc": "2.0", "id": req_id, "result": {}})
            elif method == "tools/list":
                _send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
            elif method == "tools/call":
                tool_name = params.get("name", "")
                tool_args = params.get("arguments") or {}
                result_obj = _handle_tool_call(tool_name, tool_args)
                _send(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [
                                {
                                    "type": "text",
                                    "text": json.dumps(result_obj, indent=2),
                                }
                            ],
                            "isError": False,
                        },
                    }
                )
            else:
                _send(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32601, "message": f"Method not found: {method}"},
                    }
                )
        except Exception as exc:
            _send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps({"error": str(exc)})}],
                        "isError": True,
                    },
                }
            )


if __name__ == "__main__":
    main()
