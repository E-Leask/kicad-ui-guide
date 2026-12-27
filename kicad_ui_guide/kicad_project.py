"""KiCad 9.0 active project discovery and kicad-cli ERC/DRC/BOM/screenshot helpers."""

from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
from typing import Any, Optional

import cv2

from .window import capture_window_bgr, list_kicad_windows, select_target_window


KICAD_JSON = Path.home() / ".config/kicad/9.0/kicad.json"


def _discover_from_proc() -> list[Path]:
    """Inspect running kicad/pcbnew/eeschema processes for open .kicad_pro/.kicad_sch/.kicad_pcb paths."""
    found: list[Path] = []
    proc_root = Path("/proc")
    if not proc_root.exists():
        return found

    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            cmdline_raw = (entry / "cmdline").read_bytes()
            if not cmdline_raw:
                continue
            args = [a.decode("utf-8", errors="replace") for a in cmdline_raw.split(b"\x00") if a]
            if not args:
                continue
            exe = Path(args[0]).name.lower()
            if exe not in ("kicad", "pcbnew", "eeschema"):
                continue
            try:
                cwd = Path(os.readlink(entry / "cwd"))
            except Exception:
                cwd = Path.home()
            for arg in args[1:]:
                if arg.startswith("-"):
                    continue
                if any(arg.endswith(ext) for ext in (".kicad_pro", ".kicad_pcb", ".kicad_sch")):
                    p = Path(arg)
                    if not p.is_absolute():
                        p = (cwd / p).resolve()
                    if p.exists() and p not in found:
                        found.append(p)
        except Exception:
            continue
    return found


def _discover_from_recent() -> list[Path]:
    """Read KiCad's recent file history from ~/.config/kicad/9.0/kicad.json."""
    if not KICAD_JSON.exists():
        return []
    try:
        data = json.loads(KICAD_JSON.read_text(encoding="utf-8"))
        hist = data.get("system", {}).get("file_history") or data.get("file_history") or []
        out: list[Path] = []
        for item in hist:
            p = Path(str(item)).expanduser()
            if p.exists() and p not in out:
                out.append(p)
        return out
    except Exception:
        return []


def _project_info_from_path(path: Path) -> dict[str, Any]:
    project_dir = path if path.is_dir() else path.parent
    stem = path.stem if path.is_file() else ""

    pro_files = sorted(project_dir.glob("*.kicad_pro"))
    pcb_files = sorted(project_dir.glob("*.kicad_pcb"))
    sch_files = sorted(project_dir.glob("*.kicad_sch"))

    main_pro = next((p for p in pro_files if p.stem == stem), pro_files[0] if pro_files else None)
    base_stem = main_pro.stem if main_pro else stem
    main_pcb = next((p for p in pcb_files if p.stem == base_stem), pcb_files[0] if pcb_files else None)
    main_sch = next((p for p in sch_files if p.stem == base_stem), sch_files[0] if sch_files else None)

    return {
        "project_name": base_stem or project_dir.name,
        "project_dir": str(project_dir),
        "project_file": str(main_pro) if main_pro else None,
        "schematic_file": str(main_sch) if main_sch else None,
        "pcb_file": str(main_pcb) if main_pcb else None,
        "all_schematics": [str(p) for p in sch_files],
        "all_pcbs": [str(p) for p in pcb_files],
    }


def get_active_kicad_project(project_path: Optional[str] = None) -> dict[str, Any]:
    """Return paths for the active (or specified) KiCad project plus open KiCad windows."""
    windows = [w.to_dict() for w in list_kicad_windows()]
    if project_path:
        p = Path(project_path).expanduser().resolve()
        if not p.exists():
            return {"found": False, "error": f"Path does not exist: {p}", "windows": windows}
        return {"found": True, "source": "explicit", **_project_info_from_path(p), "windows": windows}

    proc_paths = _discover_from_proc()
    if proc_paths:
        return {
            "found": True,
            "source": "running_process",
            **_project_info_from_path(proc_paths[0]),
            "windows": windows,
        }

    recent = _discover_from_recent()
    if recent:
        return {
            "found": True,
            "source": "recent_history",
            **_project_info_from_path(recent[0]),
            "windows": windows,
        }

    return {
        "found": False,
        "error": "Could not detect an open KiCad project from running processes or recent history.",
        "windows": windows,
    }


def _resolve_file(explicit_path: Optional[str], kind: str) -> Path:
    if explicit_path:
        p = Path(explicit_path).expanduser().resolve()
        if p.is_dir():
            info = _project_info_from_path(p)
            key = "schematic_file" if kind == "sch" else "pcb_file"
            if info.get(key):
                return Path(info[key])
        if p.exists():
            return p
        raise FileNotFoundError(f"File not found: {p}")

    active = get_active_kicad_project()
    key = "schematic_file" if kind == "sch" else "pcb_file"
    if active.get("found") and active.get(key):
        return Path(active[key])
    raise FileNotFoundError(f"No active KiCad {kind} file detected; pass schematic_file/pcb_file explicitly.")


def run_kicad_erc(schematic_file: Optional[str] = None, max_violations: int = 50) -> dict[str, Any]:
    """Run KiCad 9.0 Electrical Rules Check (ERC) via kicad-cli and return structured results."""
    sch = _resolve_file(schematic_file, "sch")
    with tempfile.TemporaryDirectory(prefix="kicad-erc-") as tmpdir:
        out_json = Path(tmpdir) / "erc.json"
        cmd = [
            "kicad-cli",
            "sch",
            "erc",
            "--format",
            "json",
            "--severity-all",
            "--output",
            str(out_json),
            str(sch),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if not out_json.exists():
            return {
                "ok": False,
                "schematic_file": str(sch),
                "returncode": proc.returncode,
                "stderr": proc.stderr.strip(),
            }
        report = json.loads(out_json.read_text(encoding="utf-8"))

    violations: list[dict[str, Any]] = []
    errors = 0
    warnings = 0
    for sheet in report.get("sheets", []):
        sheet_path = sheet.get("path", "/")
        for v in sheet.get("violations", []):
            sev = v.get("severity", "")
            if sev == "error":
                errors += 1
            elif sev == "warning":
                warnings += 1
            violations.append(
                {
                    "sheet": sheet_path,
                    "type": v.get("type"),
                    "severity": sev,
                    "description": v.get("description"),
                    "excluded": bool(v.get("excluded", False)),
                    "items": [
                        {"description": it.get("description"), "pos": it.get("pos")}
                        for it in v.get("items", [])
                    ],
                }
            )

    return {
        "ok": True,
        "schematic_file": str(sch),
        "summary": {
            "total": len(violations),
            "errors": errors,
            "warnings": warnings,
        },
        "violations": violations[:max_violations],
        "truncated": len(violations) > max_violations,
    }


def run_kicad_drc(
    pcb_file: Optional[str] = None,
    schematic_parity: bool = True,
    max_violations: int = 50,
) -> dict[str, Any]:
    """Run KiCad 9.0 Design Rules Check (DRC) via kicad-cli and return structured results."""
    pcb = _resolve_file(pcb_file, "pcb")
    with tempfile.TemporaryDirectory(prefix="kicad-drc-") as tmpdir:
        out_json = Path(tmpdir) / "drc.json"
        cmd = [
            "kicad-cli",
            "pcb",
            "drc",
            "--format",
            "json",
            "--severity-all",
            "--output",
            str(out_json),
        ]
        if schematic_parity:
            cmd.append("--schematic-parity")
        cmd.append(str(pcb))
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if not out_json.exists():
            return {
                "ok": False,
                "pcb_file": str(pcb),
                "returncode": proc.returncode,
                "stderr": proc.stderr.strip(),
            }
        report = json.loads(out_json.read_text(encoding="utf-8"))

    def _pack(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for v in items[:max_violations]:
            out.append(
                {
                    "type": v.get("type"),
                    "severity": v.get("severity"),
                    "description": v.get("description"),
                    "excluded": bool(v.get("excluded", False)),
                    "items": [
                        {"description": it.get("description"), "pos": it.get("pos")}
                        for it in v.get("items", [])
                    ],
                }
            )
        return out

    raw_violations = report.get("violations", [])
    raw_unconnected = report.get("unconnected_items", [])
    raw_parity = report.get("schematic_parity", [])

    errors = sum(1 for v in raw_violations if v.get("severity") == "error")
    warnings = sum(1 for v in raw_violations if v.get("severity") == "warning")

    return {
        "ok": True,
        "pcb_file": str(pcb),
        "summary": {
            "violations_total": len(raw_violations),
            "errors": errors,
            "warnings": warnings,
            "unconnected_items": len(raw_unconnected),
            "schematic_parity_issues": len(raw_parity),
        },
        "violations": _pack(raw_violations),
        "unconnected_items": _pack(raw_unconnected),
        "schematic_parity": _pack(raw_parity),
        "truncated": (
            len(raw_violations) > max_violations
            or len(raw_unconnected) > max_violations
            or len(raw_parity) > max_violations
        ),
    }


def export_kicad_bom(schematic_file: Optional[str] = None) -> dict[str, Any]:
    """Export Bill of Materials (BOM) from the active or specified schematic via kicad-cli."""
    sch = _resolve_file(schematic_file, "sch")
    with tempfile.TemporaryDirectory(prefix="kicad-bom-") as tmpdir:
        out_csv = Path(tmpdir) / "bom.csv"
        cmd = [
            "kicad-cli",
            "sch",
            "export",
            "bom",
            "--output",
            str(out_csv),
            str(sch),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if not out_csv.exists():
            return {
                "ok": False,
                "schematic_file": str(sch),
                "returncode": proc.returncode,
                "stderr": proc.stderr.strip(),
            }
        text = out_csv.read_text(encoding="utf-8", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
        return {
            "ok": True,
            "schematic_file": str(sch),
            "count": len(rows),
            "columns": reader.fieldnames or [],
            "rows": rows,
        }


def capture_kicad_window_png(
    editor: Optional[str] = None,
    output_path: Optional[str] = None,
) -> dict[str, Any]:
    """Capture a live screenshot of an open KiCad editor window to a PNG file."""
    windows = list_kicad_windows()
    win = select_target_window(windows, editor=editor)
    if win is None:
        return {"ok": False, "error": "No open KiCad window found."}

    bgr = capture_window_bgr(win)
    if output_path:
        out = Path(output_path).expanduser().resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
    else:
        out = Path(tempfile.gettempdir()) / f"kicad-window-{win.editor}.png"

    cv2.imwrite(str(out), bgr)
    return {
        "ok": True,
        "image_path": str(out),
        "window": win.to_dict(),
    }
