"""Loads KiCad 9.0 appearance preferences and extracts icon PNG templates from images.tar.gz."""

from __future__ import annotations

from dataclasses import dataclass
import io
import json
from pathlib import Path
import tarfile
from typing import Iterable

import cv2
import numpy as np


DEFAULT_KICAD_CONFIG = Path.home() / ".config/kicad/9.0/kicad_common.json"
DEFAULT_IMAGES_TAR = Path("/usr/share/kicad/resources/images.tar.gz")


@dataclass(frozen=True)
class KiCadAppearance:
    toolbar_icon_size: int = 24
    icon_theme: int = 2  # 0=light, 1=dark, 2=follow system
    prefer_dark: bool | None = None  # None = try both


def read_kicad_appearance(config_path: Path = DEFAULT_KICAD_CONFIG) -> KiCadAppearance:
    """Read toolbar_icon_size and icon_theme from KiCad's kicad_common.json."""
    if not config_path.exists():
        return KiCadAppearance()
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
        app = data.get("appearance", {})
        size = int(app.get("toolbar_icon_size", 24))
        theme = int(app.get("icon_theme", 2))
        prefer_dark: bool | None
        if theme == 0:
            prefer_dark = False
        elif theme == 1:
            prefer_dark = True
        else:
            prefer_dark = None
        return KiCadAppearance(
            toolbar_icon_size=size,
            icon_theme=theme,
            prefer_dark=prefer_dark,
        )
    except Exception:
        return KiCadAppearance()


class IconArchive:
    """In-memory indexed reader for KiCad's /usr/share/kicad/resources/images.tar.gz."""

    def __init__(self, tar_path: Path = DEFAULT_IMAGES_TAR) -> None:
        self.tar_path = tar_path
        self._members: dict[str, bytes] | None = None

    def _ensure_loaded(self) -> dict[str, bytes]:
        if self._members is not None:
            return self._members
        members: dict[str, bytes] = {}
        if self.tar_path.exists():
            with tarfile.open(self.tar_path, "r:gz") as tf:
                for m in tf.getmembers():
                    if not m.isfile() or not m.name.endswith(".png"):
                        continue
                    key = m.name.lstrip("./")
                    f = tf.extractfile(m)
                    if f is not None:
                        members[key] = f.read()
        self._members = members
        return members

    def load_icon_variants(
        self,
        icon_stem: str,
        preferred_size: int = 24,
        prefer_dark: bool | None = None,
        extra_sizes: Iterable[int] = (24, 16, 32, 48),
    ) -> list[tuple[str, np.ndarray]]:
        """Return list of (filename, BGRA ndarray) candidate templates ordered by likelihood."""
        members = self._ensure_loaded()
        sizes = [preferred_size] + [s for s in extra_sizes if s != preferred_size]
        if prefer_dark is True:
            themes = ["_dark", ""]
        elif prefer_dark is False:
            themes = ["", "_dark"]
        else:
            themes = ["", "_dark"]

        candidate_names: list[str] = []
        for s in sizes:
            for t in themes:
                candidate_names.append(f"{icon_stem}{t}_{s}.png")
        for t in themes:
            candidate_names.append(f"{icon_stem}{t}.png")

        # Also catch icons like icon_eeschema_24_24.png or icon_eeschema_32.png
        results: list[tuple[str, np.ndarray]] = []
        seen: set[str] = set()
        for name in candidate_names:
            if name in members and name not in seen:
                seen.add(name)
                arr = np.frombuffer(members[name], dtype=np.uint8)
                img = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
                if img is not None:
                    if img.ndim == 2:
                        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
                    elif img.shape[2] == 3:
                        img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
                    results.append((name, img))
        return results
