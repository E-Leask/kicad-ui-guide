"""KiCad UI Guide: Hybrid AT-SPI2 + OpenCV icon-matching highlighter for KiCad 9.0."""

from .catalog import ActionEntry, resolve_action, search_actions
from .locator import LocateResult, locate_ui_target
from .overlay import clear_overlay, highlight_rect, highlight_target

__all__ = [
    "ActionEntry",
    "LocateResult",
    "resolve_action",
    "search_actions",
    "locate_ui_target",
    "highlight_rect",
    "highlight_target",
    "clear_overlay",
]
