"""X11 window discovery and pixel capture for KiCad 9.0 (works on X11 & Weston/Xwayland)."""

from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Optional

import numpy as np
from Xlib import X, Xatom, display


@dataclass(frozen=True)
class KiCadWindow:
    wid: int
    title: str
    editor: str  # pcbnew | eeschema | symbol_editor | footprint_editor | 3d_viewer | kicad | other
    x: int
    y: int
    width: int
    height: int
    is_active: bool = False

    def to_dict(self) -> dict:
        return {
            "wid": hex(self.wid),
            "title": self.title,
            "editor": self.editor,
            "rect": {"x": self.x, "y": self.y, "width": self.width, "height": self.height},
            "is_active": self.is_active,
        }


def classify_editor(title: str) -> str:
    t = title.lower()
    if "pcb editor" in t or "pcbnew" in t:
        return "pcbnew"
    if "schematic editor" in t or "eeschema" in t:
        return "eeschema"
    if "footprint editor" in t:
        return "footprint_editor"
    if "symbol editor" in t:
        return "symbol_editor"
    if "3d viewer" in t:
        return "3d_viewer"
    if "gerber viewer" in t:
        return "gerber_viewer"
    if "kicad" in t:
        return "kicad"
    return "other"


def _get_utf8_wm_name(d: display.Display, win) -> str:
    net_wm_name = d.intern_atom("_NET_WM_NAME")
    utf8_string = d.intern_atom("UTF8_STRING")
    try:
        prop = win.get_full_property(net_wm_name, utf8_string)
        if prop and prop.value:
            if isinstance(prop.value, bytes):
                return prop.value.decode("utf-8", errors="replace")
            return str(prop.value)
    except Exception:
        pass
    try:
        name = win.get_wm_name()
        if isinstance(name, bytes):
            return name.decode("utf-8", errors="replace")
        if name:
            return str(name)
    except Exception:
        pass
    return ""


def _get_active_window_id(d: display.Display, root) -> int:
    try:
        atom = d.intern_atom("_NET_ACTIVE_WINDOW")
        prop = root.get_full_property(atom, Xatom.WINDOW)
        if prop and prop.value:
            return int(prop.value[0])
    except Exception:
        pass
    return 0


def list_kicad_windows() -> list[KiCadWindow]:
    """List all viewable KiCad X11 windows with exact screen coordinates."""
    if not os.environ.get("DISPLAY"):
        os.environ["DISPLAY"] = ":0"
    d = display.Display()
    try:
        root = d.screen().root
        active_id = _get_active_window_id(d, root)
        results: list[KiCadWindow] = []
        seen_ids: set[int] = set()

        def walk(w) -> None:
            if w.id in seen_ids:
                return
            seen_ids.add(w.id)
            try:
                attrs = w.get_attributes()
                if attrs.map_state == X.IsViewable:
                    cls = w.get_wm_class()
                    title = _get_utf8_wm_name(d, w)
                    cls_str = " ".join(cls).lower() if cls else ""
                    is_kicad = (
                        "kicad" in cls_str
                        or "pcbnew" in cls_str
                        or "eeschema" in cls_str
                        or any(
                            k in title.lower()
                            for k in (
                                "kicad",
                                "pcb editor",
                                "schematic editor",
                                "symbol editor",
                                "footprint editor",
                                "3d viewer",
                            )
                        )
                    )
                    if is_kicad and title:
                        geom = w.get_geometry()
                        if geom.width >= 200 and geom.height >= 150:
                            abs_pos = root.translate_coords(w, 0, 0)
                            results.append(
                                KiCadWindow(
                                    wid=w.id,
                                    title=title,
                                    editor=classify_editor(title),
                                    x=int(abs_pos.x),
                                    y=int(abs_pos.y),
                                    width=int(geom.width),
                                    height=int(geom.height),
                                    is_active=(w.id == active_id),
                                )
                            )
            except Exception:
                pass
            try:
                for child in w.query_tree().children:
                    walk(child)
            except Exception:
                pass

        walk(root)
        return results
    finally:
        d.close()


def select_target_window(
    windows: list[KiCadWindow],
    editor: Optional[str] = None,
    title_contains: Optional[str] = None,
) -> Optional[KiCadWindow]:
    """Pick the best matching KiCad window."""
    if not windows:
        return None
    filtered = windows
    if title_contains:
        tc = title_contains.lower()
        by_title = [w for w in filtered if tc in w.title.lower()]
        if by_title:
            filtered = by_title
    if editor:
        by_ed = [w for w in filtered if w.editor == editor]
        if by_ed:
            filtered = by_ed

    # Priority: active window first, then pcbnew/eeschema, then symbol/footprint, then kicad, then 3d_viewer
    priority = {
        "pcbnew": 5,
        "eeschema": 5,
        "footprint_editor": 4,
        "symbol_editor": 4,
        "kicad": 3,
        "gerber_viewer": 2,
        "3d_viewer": 1,
        "other": 0,
    }
    filtered.sort(
        key=lambda w: (
            1 if w.is_active else 0,
            priority.get(w.editor, 0),
            w.width * w.height,
        ),
        reverse=True,
    )
    return filtered[0]


def capture_window_bgr(win: KiCadWindow) -> np.ndarray:
    """Capture the X11 window client contents as an OpenCV BGR uint8 array."""
    if not os.environ.get("DISPLAY"):
        os.environ["DISPLAY"] = ":0"
    d = display.Display()
    try:
        xwin = d.create_resource_object("window", win.wid)
        geom = xwin.get_geometry()
        raw = xwin.get_image(0, 0, geom.width, geom.height, X.ZPixmap, 0xFFFFFFFF)
        arr = np.frombuffer(raw.data, dtype=np.uint8)
        expected = geom.height * geom.width * 4
        if arr.size == expected:
            img = arr.reshape((geom.height, geom.width, 4))
            return img[:, :, :3].copy()
        # Fallback for 24-bit packed
        img = arr.reshape((geom.height, geom.width, 3))
        return img.copy()
    finally:
        d.close()
