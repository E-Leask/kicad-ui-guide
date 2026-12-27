"""Alpha-composited OpenCV template matching for KiCad 9.0 toolbar icons."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from .icons import IconArchive, KiCadAppearance, read_kicad_appearance


@dataclass(frozen=True)
class IconMatch:
    icon_file: str
    score: float
    win_x: int
    win_y: int
    width: int
    height: int

    def to_dict(self) -> dict:
        return {
            "icon_file": self.icon_file,
            "score": round(self.score, 4),
            "window_rect": {
                "x": self.win_x,
                "y": self.win_y,
                "width": self.width,
                "height": self.height,
            },
        }


def estimate_toolbar_bg(window_bgr: np.ndarray) -> np.ndarray:
    """Estimate the native toolbar background BGR color from the top toolbar strip."""
    h, w = window_bgr.shape[:2]
    y0 = min(28, h - 1)
    y1 = min(64, h)
    x1 = min(w, max(200, int(w * 0.85)))
    strip = window_bgr[y0:y1, 0:x1]
    if strip.size == 0:
        return np.array([238.0, 240.0, 241.0], dtype=np.float32)
    return np.median(strip.reshape(-1, 3), axis=0).astype(np.float32)


def _composite_bgra(bgra: np.ndarray, bg_bgr: np.ndarray) -> np.ndarray:
    alpha = bgra[:, :, 3:4].astype(np.float32) / 255.0
    fg = bgra[:, :, :3].astype(np.float32)
    comp = fg * alpha + bg_bgr.reshape(1, 1, 3) * (1.0 - alpha)
    return np.clip(comp, 0, 255).astype(np.uint8)


def _refined_score(
    patch_bgr: np.ndarray,
    tpl_bgr: np.ndarray,
    alpha: np.ndarray,
) -> float:
    """Compute correlation ignoring the 6x6 bottom-right flyout triangle region."""
    th, tw = tpl_bgr.shape[:2]
    if patch_bgr.shape[:2] != (th, tw):
        return -1.0

    # Mask out bottom-right 6x6 corner where KiCad paints dropdown arrows on flyout buttons
    valid = np.ones((th, tw), dtype=bool)
    if th >= 16 and tw >= 16:
        valid[-6:, -6:] = False

    a = patch_bgr[valid].astype(np.float32).ravel()
    b = tpl_bgr[valid].astype(np.float32).ravel()
    a_m = a - a.mean()
    b_m = b - b.mean()
    denom = float(np.linalg.norm(a_m) * np.linalg.norm(b_m))
    if denom < 1e-6:
        return -1.0
    corr_full = float(np.dot(a_m, b_m) / denom)

    # Also compute foreground-only correlation (handles active/selected blue-tinted buttons)
    fg_mask = (alpha > 96) & valid
    corr_fg = -1.0
    if int(fg_mask.sum()) >= 20:
        fa = patch_bgr[fg_mask].astype(np.float32).ravel()
        fb = tpl_bgr[fg_mask].astype(np.float32).ravel()
        fa_m = fa - fa.mean()
        fb_m = fb - fb.mean()
        fdenom = float(np.linalg.norm(fa_m) * np.linalg.norm(fb_m))
        if fdenom > 1e-6:
            corr_fg = float(np.dot(fa_m, fb_m) / fdenom)

    # Weight full patch heavily, but let strong foreground correlation rescue selected/toggled buttons
    if corr_fg > 0.90 and corr_full > 0.72:
        return max(corr_full, 0.5 * corr_full + 0.5 * corr_fg)
    return corr_full


def _top_k_peaks(score_map: np.ndarray, k: int = 8, min_dist: int = 12) -> list[tuple[int, int, float]]:
    """Extract top-k spatially separated peaks from a 2D correlation map."""
    work = score_map.copy()
    peaks: list[tuple[int, int, float]] = []
    h, w = work.shape
    for _ in range(k):
        _, max_val, _, max_loc = cv2.minMaxLoc(work)
        if not np.isfinite(max_val) or max_val < 0.45:
            break
        mx, my = max_loc
        peaks.append((mx, my, float(max_val)))
        y0 = max(0, my - min_dist)
        y1 = min(h, my + min_dist + 1)
        x0 = max(0, mx - min_dist)
        x1 = min(w, mx + min_dist + 1)
        work[y0:y1, x0:x1] = -1.0
    return peaks


def match_icon_in_window(
    window_bgr: np.ndarray,
    icon_stems: list[str],
    archive: Optional[IconArchive] = None,
    appearance: Optional[KiCadAppearance] = None,
    min_score: float = 0.78,
) -> Optional[IconMatch]:
    """Locate the best matching KiCad toolbar icon inside a captured window image."""
    archive = archive or IconArchive()
    appearance = appearance or read_kicad_appearance()
    tb_bg = estimate_toolbar_bg(window_bgr)
    is_dark_ui = float(tb_bg.mean()) < 110.0
    prefer_dark = appearance.prefer_dark if appearance.prefer_dark is not None else is_dark_ui

    h, w = window_bgr.shape[:2]
    best: Optional[IconMatch] = None

    # First try preferred toolbar_icon_size (fast path), then fallback sizes if needed
    primary_sizes = (appearance.toolbar_icon_size,)
    fallback_sizes = tuple(s for s in (24, 32, 16, 48) if s != appearance.toolbar_icon_size)

    for size_pass in (primary_sizes, fallback_sizes):
        for stem in icon_stems:
            variants = archive.load_icon_variants(
                stem,
                preferred_size=size_pass[0],
                prefer_dark=prefer_dark,
                extra_sizes=size_pass,
            )
            # Filter variants to current size_pass
            for fname, bgra in variants:
                th, tw = bgra.shape[:2]
                if th > h or tw > w:
                    continue
                if size_pass == primary_sizes and max(th, tw) != appearance.toolbar_icon_size:
                    continue

                tpl_bgr = _composite_bgra(bgra, tb_bg)
                alpha = bgra[:, :, 3]

                # Fast FFT-backed normalized cross-correlation
                res = cv2.matchTemplate(window_bgr, tpl_bgr, cv2.TM_CCOEFF_NORMED)
                res = np.nan_to_num(res, nan=-1.0, posinf=-1.0, neginf=-1.0)

                for mx, my, _raw_score in _top_k_peaks(res, k=8):
                    patch = window_bgr[my : my + th, mx : mx + tw]
                    score = _refined_score(patch, tpl_bgr, alpha)
                    # Mild penalty for non-primary sizes so 16px noise never beats real 24px icons
                    if size_pass != primary_sizes:
                        score -= 0.04
                    if best is None or score > best.score:
                        best = IconMatch(
                            icon_file=fname,
                            score=score,
                            win_x=mx,
                            win_y=my,
                            width=tw,
                            height=th,
                        )
        if best is not None and best.score >= 0.90:
            break

    if best is not None and best.score >= min_score:
        return best
    return None
