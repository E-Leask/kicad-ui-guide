"""Command-line interface for KiCad UI Guide."""

from __future__ import annotations

import argparse
import json
import sys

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
from .mcp_server import main as run_mcp
from .overlay import clear_overlay, highlight_target
from .window import list_kicad_windows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kicad-ui-guide",
        description="Hybrid AT-SPI2 + OpenCV icon-matching UI button highlighter for KiCad 9.0",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_hl = sub.add_parser("highlight", help="Locate and highlight a KiCad UI element on screen")
    p_hl.add_argument("query", help="Action/button name, alias, or icon stem (e.g. 'route tracks', 'drc', 'F.Cu')")
    p_hl.add_argument("--hint", default="", help="Optional guidance text shown in the callout bubble")
    p_hl.add_argument("--editor", default=None, help="Target editor: pcbnew, eeschema, kicad, etc.")
    p_hl.add_argument("--duration", type=float, default=10.0, help="Auto-dismiss duration in seconds")
    p_hl.add_argument("--method", choices=("auto", "icon", "a11y"), default="auto")
    p_hl.add_argument("--blocking", action="store_true", help="Keep process running until overlay closes")

    p_loc = sub.add_parser("locate", help="Locate a KiCad UI element and print its coordinates as JSON")
    p_loc.add_argument("query")
    p_loc.add_argument("--editor", default=None)
    p_loc.add_argument("--method", choices=("auto", "icon", "a11y"), default="auto")

    sub.add_parser("clear", help="Dismiss any active highlight overlay")
    sub.add_parser("windows", help="List currently open KiCad windows")

    p_search = sub.add_parser("search", help="Search known KiCad actions and icon stems")
    p_search.add_argument("query", nargs="?", default="")
    p_search.add_argument("--editor", default=None)
    p_search.add_argument("--limit", type=int, default=20)

    p_a11y = sub.add_parser("a11y", help="Dump visible AT-SPI2 controls from open KiCad windows")
    p_a11y.add_argument("--editor", default=None)
    p_a11y.add_argument("--filter", default="")
    p_a11y.add_argument("--limit", type=int, default=50)

    sub.add_parser("project", help="Show the currently open KiCad project files")
    p_erc = sub.add_parser("erc", help="Run kicad-cli ERC on the active (or specified) schematic")
    p_erc.add_argument("schematic_file", nargs="?", default=None)
    p_drc = sub.add_parser("drc", help="Run kicad-cli DRC on the active (or specified) PCB")
    p_drc.add_argument("pcb_file", nargs="?", default=None)
    p_bom = sub.add_parser("bom", help="Export BOM from the active (or specified) schematic")
    p_bom.add_argument("schematic_file", nargs="?", default=None)
    p_cap = sub.add_parser("capture", help="Capture a screenshot of an open KiCad window")
    p_cap.add_argument("--editor", default=None)
    p_cap.add_argument("--output", default=None)

    sub.add_parser("mcp", help="Start stdio JSON-RPC 2.0 MCP server")

    args = parser.parse_args(argv)

    if args.cmd == "highlight":
        res = highlight_target(
            query=args.query,
            hint=args.hint,
            editor=args.editor,
            duration_sec=args.duration,
            prefer_method=args.method,
            blocking=args.blocking,
        )
        print(json.dumps(res, indent=2))
        return 0 if res.get("highlighted") else 1

    if args.cmd == "locate":
        res = locate_ui_target(query=args.query, editor=args.editor, prefer_method=args.method)
        print(json.dumps(res.to_dict(), indent=2))
        return 0 if res.found else 1

    if args.cmd == "clear":
        print(json.dumps({"cleared": clear_overlay()}))
        return 0

    if args.cmd == "windows":
        print(json.dumps([w.to_dict() for w in list_kicad_windows()], indent=2))
        return 0

    if args.cmd == "search":
        print(json.dumps(search_actions(query=args.query, editor=args.editor, limit=args.limit), indent=2))
        return 0

    if args.cmd == "a11y":
        nodes = list_a11y_nodes(editor=args.editor)
        if args.filter:
            ft = args.filter.lower()
            nodes = [n for n in nodes if ft in n.name.lower() or ft in n.description.lower() or ft in n.role.lower()]
        print(json.dumps([n.to_dict() for n in nodes[: args.limit]], indent=2))
        return 0

    if args.cmd == "project":
        print(json.dumps(get_active_kicad_project(), indent=2))
        return 0

    if args.cmd == "erc":
        print(json.dumps(run_kicad_erc(args.schematic_file), indent=2))
        return 0

    if args.cmd == "drc":
        print(json.dumps(run_kicad_drc(args.pcb_file), indent=2))
        return 0

    if args.cmd == "bom":
        print(json.dumps(export_kicad_bom(args.schematic_file), indent=2))
        return 0

    if args.cmd == "capture":
        print(json.dumps(capture_kicad_window_png(editor=args.editor, output_path=args.output), indent=2))
        return 0

    if args.cmd == "mcp":
        run_mcp()
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
