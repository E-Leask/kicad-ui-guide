"""Hybrid Option 3 locator: combines AT-SPI2 accessibility lookup + OpenCV KiCad icon matching."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .a11y import find_best_a11y_match
from .catalog import ActionEntry, resolve_action
from .icons import IconArchive, read_kicad_appearance
from .matcher import match_icon_in_window
from .window import KiCadWindow, capture_window_bgr, list_kicad_windows, select_target_window


@dataclass(frozen=True)
class LocateResult:
    found: bool
    method: str  # "opencv_icon" | "at_spi" | "none"
    confidence: float
    x: int = 0
    y: int = 0
    width: int = 0
    height: int = 0
    label: str = ""
    hotkey: str = ""
    window_title: str = ""
    editor: str = ""
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "found": self.found,
            "method": self.method,
            "confidence": round(self.confidence, 4),
            "rect": {
                "x": self.x,
                "y": self.y,
                "width": self.width,
                "height": self.height,
            },
            "label": self.label,
            "hotkey": self.hotkey,
            "window_title": self.window_title,
            "editor": self.editor,
            "detail": self.detail,
        }


_SHARED_ARCHIVE = IconArchive()


def locate_ui_target(
    query: str,
    editor: Optional[str] = None,
    window_title_contains: Optional[str] = None,
    prefer_method: str = "auto",  # "auto" | "icon" | "a11y"
    min_icon_score: float = 0.78,
    min_a11y_score: float = 0.72,
) -> LocateResult:
    """Locate a KiCad UI button/control on screen using hybrid AT-SPI2 + OpenCV icon matching."""
    windows = list_kicad_windows()
    if not windows:
        return LocateResult(
            found=False,
            method="none",
            confidence=0.0,
            detail="No visible KiCad X11 windows found on DISPLAY.",
        )

    # First resolve action against catalog (using editor hint if provided)
    win: Optional[KiCadWindow] = select_target_window(
        windows, editor=editor, title_contains=window_title_contains
    )
    active_editor = editor or (win.editor if win else None)
    action: Optional[ActionEntry] = resolve_action(query, editor=active_editor)

    # If the user didn't pass an explicit editor and the resolved action belongs to a specific open window, switch to it
    if editor is None and window_title_contains is None and action is not None:
        if win is None or win.editor not in action.editors:
            for ed in action.editors:
                candidate = select_target_window(windows, editor=ed)
                if candidate is not None and candidate.editor == ed:
                    win = candidate
                    active_editor = ed
                    break

    if win is None:
        return LocateResult(
            found=False,
            method="none",
            confidence=0.0,
            detail="Could not select a target KiCad window.",
        )

    display_label = action.label if action else query
    hotkey = action.hotkey if action else ""

    # --- Strategy 1: OpenCV Icon Template Matching (primary for wxAuiToolBar buttons) ---
    icon_result: Optional[LocateResult] = None
    _icon_err = ""
    if prefer_method in ("auto", "icon") and action is not None and action.icon:
        try:
            bgr = capture_window_bgr(win)
            appearance = read_kicad_appearance()
            match = match_icon_in_window(
                bgr,
                icon_stems=action.icon_stems,
                archive=_SHARED_ARCHIVE,
                appearance=appearance,
                min_score=min_icon_score,
            )
            if match is not None:
                # Pad slightly around the 24x24 icon so the highlight frames the whole button nicely
                pad = 4
                icon_result = LocateResult(
                    found=True,
                    method="opencv_icon",
                    confidence=match.score,
                    x=win.x + match.win_x - pad,
                    y=win.y + match.win_y - pad,
                    width=match.width + pad * 2,
                    height=match.height + pad * 2,
                    label=display_label,
                    hotkey=hotkey,
                    window_title=win.title,
                    editor=win.editor,
                    detail=f"Matched icon {match.icon_file} at score {match.score:.3f}",
                )
        except Exception as exc:
            icon_result = None
            _icon_err = str(exc)
    else:
        _icon_err = ""

    # If icon match is very high confidence and user didn't force a11y, return immediately
    if icon_result is not None and icon_result.confidence >= 0.88 and prefer_method != "a11y":
        return icon_result

    # --- Strategy 2: AT-SPI2 Accessibility Lookup (menus, checkboxes, combos, layers, project manager tiles) ---
    a11y_result: Optional[LocateResult] = None
    if prefer_method in ("auto", "a11y"):
        a11y_queries = [query]
        if action is not None:
            a11y_queries.extend(action.a11y_names)
            a11y_queries.append(action.label)
        match_a11y = find_best_a11y_match(
            a11y_queries,
            editor=win.editor,
            frame_title_contains=window_title_contains,
            min_score=min_a11y_score,
        )
        if match_a11y is not None:
            node, score = match_a11y
            a11y_result = LocateResult(
                found=True,
                method="at_spi",
                confidence=score,
                x=node.x,
                y=node.y,
                width=node.width,
                height=node.height,
                label=node.name or display_label,
                hotkey=hotkey,
                window_title=node.frame_title or win.title,
                editor=node.editor or win.editor,
                detail=f"Matched AT-SPI2 [{node.role}] {node.name!r} (score {score:.3f})",
            )

    # Pick best between icon_result and a11y_result
    if icon_result and a11y_result:
        return icon_result if icon_result.confidence >= a11y_result.confidence else a11y_result
    if icon_result:
        return icon_result
    if a11y_result:
        return a11y_result

    return LocateResult(
        found=False,
        method="none",
        confidence=0.0,
        label=display_label,
        hotkey=hotkey,
        window_title=win.title,
        editor=win.editor,
        detail=(
            f"Target {query!r} not found on window {win.title!r} via icon matching or AT-SPI2."
            + (f" Icon error: {_icon_err}" if _icon_err else "")
        ),
    )
