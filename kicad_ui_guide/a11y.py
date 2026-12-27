"""AT-SPI2 accessibility tree inspection and control lookup for KiCad 9.0."""

from __future__ import annotations

from dataclasses import dataclass
import difflib
import re
from typing import Optional

from .window import classify_editor


@dataclass(frozen=True)
class A11yNode:
    frame_title: str
    editor: str
    role: str
    name: str
    description: str
    x: int
    y: int
    width: int
    height: int

    def to_dict(self) -> dict:
        return {
            "frame_title": self.frame_title,
            "editor": self.editor,
            "role": self.role,
            "name": self.name,
            "description": self.description,
            "rect": {"x": self.x, "y": self.y, "width": self.width, "height": self.height},
        }


INTERESTING_ROLES = {
    "push button",
    "toggle button",
    "menu",
    "menu item",
    "check box",
    "radio button",
    "combo box",
    "page tab",
    "tool bar",
    "label",
    "text",
    "spin button",
}

ROLE_BONUS = {
    "push button": 0.14,
    "toggle button": 0.14,
    "menu": 0.10,
    "menu item": 0.10,
    "check box": 0.08,
    "radio button": 0.08,
    "combo box": 0.08,
    "page tab": 0.08,
    "label": 0.02,
}


def _normalize(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def list_a11y_nodes(
    editor: Optional[str] = None,
    frame_title_contains: Optional[str] = None,
    max_nodes_per_frame: int = 400,
) -> list[A11yNode]:
    """Collect visible, on-screen AT-SPI2 UI nodes from running KiCad frames."""
    try:
        import pyatspi
    except ImportError:
        return []

    nodes: list[A11yNode] = []
    try:
        desktop = pyatspi.Registry.getDesktop(0)
    except Exception:
        return []

    for app in desktop:
        try:
            app_name = (app.name or "").lower()
        except Exception:
            continue
        if "kicad" not in app_name and "pcbnew" not in app_name and "eeschema" not in app_name:
            continue

        for fi in range(app.childCount):
            try:
                frame = app.getChildAtIndex(fi)
                ftitle = frame.name or ""
            except Exception:
                continue
            feditor = classify_editor(ftitle)
            if editor and feditor != editor:
                continue
            if frame_title_contains and frame_title_contains.lower() not in ftitle.lower():
                continue

            count = 0

            def walk(node, depth: int = 0) -> None:
                nonlocal count
                if count >= max_nodes_per_frame or depth > 14:
                    return
                try:
                    role = node.getRoleName()
                    name = node.name or ""
                    desc = node.description or ""
                except Exception:
                    return

                rect = None
                try:
                    comp = node.queryComponent()
                    bb = comp.getExtents(pyatspi.DESKTOP_COORDS)
                    if bb.x > -100000 and bb.y > -100000 and bb.width > 1 and bb.height > 1:
                        rect = (int(bb.x), int(bb.y), int(bb.width), int(bb.height))
                except Exception:
                    pass

                if role in INTERESTING_ROLES and rect and (name or desc):
                    nodes.append(
                        A11yNode(
                            frame_title=ftitle,
                            editor=feditor,
                            role=role,
                            name=name,
                            description=desc,
                            x=rect[0],
                            y=rect[1],
                            width=rect[2],
                            height=rect[3],
                        )
                    )
                    count += 1

                # Skip descending into collapsed menus (their children have off-screen sentinel coords)
                if role == "menu":
                    return

                try:
                    n_children = node.childCount
                except Exception:
                    return
                for i in range(min(n_children, 120)):
                    try:
                        walk(node.getChildAtIndex(i), depth + 1)
                    except Exception:
                        continue

            walk(frame)

    return nodes


def find_best_a11y_match(
    queries: list[str],
    editor: Optional[str] = None,
    frame_title_contains: Optional[str] = None,
    min_score: float = 0.72,
) -> Optional[tuple[A11yNode, float]]:
    """Find the best matching on-screen AT-SPI2 node for any of the given query strings."""
    nodes = list_a11y_nodes(editor=editor, frame_title_contains=frame_title_contains)
    if not nodes:
        return None

    norm_queries = [_normalize(q) for q in queries if q and _normalize(q)]
    if not norm_queries:
        return None

    best_node: Optional[A11yNode] = None
    best_score = 0.0

    for node in nodes:
        n_name = _normalize(node.name)
        n_desc = _normalize(node.description)
        role_bonus = ROLE_BONUS.get(node.role, 0.0)

        for q in norm_queries:
            score = 0.0
            if q == n_name:
                score = 1.0 + role_bonus
            elif n_name and q in n_name and len(q) >= 3:
                # Favor tight substring matches
                coverage = len(q) / max(len(n_name), 1)
                score = 0.78 + 0.18 * coverage + role_bonus
            elif n_desc and q in n_desc and len(q) >= 4:
                coverage = len(q) / max(len(n_desc), 1)
                score = 0.68 + 0.15 * coverage + role_bonus
            else:
                r1 = difflib.SequenceMatcher(None, q, n_name).ratio() if n_name else 0.0
                r2 = difflib.SequenceMatcher(None, q, n_desc).ratio() if n_desc else 0.0
                score = max(r1, r2 * 0.9) + role_bonus * 0.5

            if score > best_score:
                best_score = score
                best_node = node

    if best_node is not None and best_score >= min_score:
        return best_node, min(best_score, 1.0)
    return None
