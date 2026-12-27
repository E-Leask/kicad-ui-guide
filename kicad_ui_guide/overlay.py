"""Click-through pulsing X11 highlight overlay + Pillow callout card for KiCad on X11 & Weston/Xwayland."""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from typing import Optional

from .locator import LocateResult, locate_ui_target


PID_FILE = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "kicad-ui-guide-overlay.pid"

BOLD_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
)
REGULAR_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)


def clear_overlay() -> bool:
    """Terminate any currently running highlight overlay process."""
    if not PID_FILE.exists():
        return False
    try:
        pid = int(PID_FILE.read_text(encoding="utf-8").strip())
    except Exception:
        PID_FILE.unlink(missing_ok=True)
        return False

    killed = False
    try:
        os.kill(pid, signal.SIGTERM)
        killed = True
        for _ in range(15):
            try:
                os.kill(pid, 0)
                time.sleep(0.02)
            except ProcessLookupError:
                break
    except ProcessLookupError:
        pass
    except Exception:
        pass
    PID_FILE.unlink(missing_ok=True)
    return killed


def highlight_rect(
    x: int,
    y: int,
    width: int,
    height: int,
    label: str = "",
    hint: str = "",
    hotkey: str = "",
    duration_sec: float = 10.0,
    blocking: bool = False,
) -> dict:
    """Display a pulsing click-through highlight box + callout around screen rect (x, y, width, height)."""
    clear_overlay()
    payload = {
        "x": int(x),
        "y": int(y),
        "width": max(int(width), 12),
        "height": max(int(height), 12),
        "label": label,
        "hint": hint,
        "hotkey": hotkey,
        "duration_sec": float(duration_sec),
    }

    if blocking:
        run_overlay_process(payload)
        return {"shown": True, "blocking": True, **payload}

    cmd = [
        sys.executable,
        "-m",
        "kicad_ui_guide.overlay_runner",
        json.dumps(payload),
    ]
    env = os.environ.copy()
    if not env.get("DISPLAY"):
        env["DISPLAY"] = ":0"
    pkg_root = str(Path(__file__).resolve().parent.parent)
    existing_pp = env.get("PYTHONPATH", "")
    if pkg_root not in existing_pp.split(os.pathsep):
        env["PYTHONPATH"] = f"{pkg_root}{os.pathsep}{existing_pp}" if existing_pp else pkg_root

    proc = subprocess.Popen(
        cmd,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    PID_FILE.write_text(str(proc.pid), encoding="utf-8")
    return {"shown": True, "pid": proc.pid, **payload}


def highlight_target(
    query: str,
    hint: str = "",
    editor: Optional[str] = None,
    window_title_contains: Optional[str] = None,
    duration_sec: float = 10.0,
    prefer_method: str = "auto",
    blocking: bool = False,
) -> dict:
    """Locate a KiCad UI element and highlight it on screen."""
    res: LocateResult = locate_ui_target(
        query=query,
        editor=editor,
        window_title_contains=window_title_contains,
        prefer_method=prefer_method,
    )
    if not res.found:
        return {
            "highlighted": False,
            "locate": res.to_dict(),
        }

    overlay_info = highlight_rect(
        x=res.x,
        y=res.y,
        width=res.width,
        height=res.height,
        label=res.label,
        hint=hint,
        hotkey=res.hotkey,
        duration_sec=duration_sec,
        blocking=blocking,
    )
    return {
        "highlighted": True,
        "locate": res.to_dict(),
        "overlay": overlay_info,
    }


def _load_font(candidates: tuple[str, ...], size: int):
    from PIL import ImageFont

    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _render_callout_bgrx(label: str, hotkey: str, hint: str) -> tuple[int, int, bytes]:
    """Render a crisp dark callout card with amber border into 32-bit BGRX bytes for X11 put_image."""
    from PIL import Image, ImageDraw

    title_font = _load_font(BOLD_FONT_CANDIDATES, 14)
    body_font = _load_font(REGULAR_FONT_CANDIDATES, 13)
    badge_font = _load_font(BOLD_FONT_CANDIDATES, 12)

    title_text = label or "KiCad Guide"
    hint_lines: list[str] = []
    if hint:
        words = hint.split()
        cur = ""
        for w in words:
            if len(cur) + len(w) + 1 <= 44:
                cur = f"{cur} {w}".strip()
            else:
                if cur:
                    hint_lines.append(cur)
                cur = w
        if cur:
            hint_lines.append(cur)

    dummy = Image.new("RGB", (1, 1))
    draw = ImageDraw.Draw(dummy)

    tb = draw.textbbox((0, 0), title_text, font=title_font)
    title_w, title_h = tb[2] - tb[0], tb[3] - tb[1]

    badge_w = 0
    badge_h = 0
    if hotkey:
        bb = draw.textbbox((0, 0), hotkey, font=badge_font)
        badge_w = (bb[2] - bb[0]) + 14
        badge_h = max((bb[3] - bb[1]) + 6, title_h + 2)

    header_w = title_w + (badge_w + 10 if hotkey else 0)
    header_h = max(title_h, badge_h)

    body_w = 0
    body_h = 0
    line_metrics: list[tuple[str, int]] = []
    for ln in hint_lines:
        lb = draw.textbbox((0, 0), ln, font=body_font)
        lw, lh = lb[2] - lb[0], lb[3] - lb[1]
        body_w = max(body_w, lw)
        line_metrics.append((ln, lh))
        body_h += lh + 5

    pad_x, pad_y = 14, 10
    gap = 6 if hint_lines else 0
    w = max(header_w, body_w) + pad_x * 2
    h = header_h + gap + body_h + pad_y * 2

    img = Image.new("RGB", (w, h), (26, 29, 36))
    draw = ImageDraw.Draw(img)

    # Outer accent border
    draw.rectangle([0, 0, w - 1, h - 1], outline=(255, 132, 0), width=2)
    draw.rectangle([2, 2, w - 3, h - 3], outline=(55, 60, 72), width=1)

    # Title
    draw.text((pad_x, pad_y), title_text, font=title_font, fill=(255, 212, 74))

    # Hotkey pill
    if hotkey:
        bx0 = pad_x + title_w + 10
        by0 = pad_y - 1
        bx1 = bx0 + badge_w
        by1 = by0 + badge_h
        draw.rounded_rectangle(
            [bx0, by0, bx1, by1],
            radius=4,
            fill=(56, 62, 76),
            outline=(255, 160, 40),
            width=1,
        )
        bb = draw.textbbox((0, 0), hotkey, font=badge_font)
        tx = bx0 + (badge_w - (bb[2] - bb[0])) // 2
        ty = by0 + (badge_h - (bb[3] - bb[1])) // 2 - 1
        draw.text((tx, ty), hotkey, font=badge_font, fill=(255, 255, 255))

    # Hint text
    cy = pad_y + header_h + gap
    for ln, lh in line_metrics:
        draw.text((pad_x, cy), ln, font=body_font, fill=(230, 234, 242))
        cy += lh + 5

    # Convert RGB -> 32-bit BGRX (standard X11 ZPixmap for 24-bit TrueColor)
    rgba = img.convert("RGBA")
    r, g, b, _ = rgba.split()
    bgra = Image.merge("RGBA", (b, g, r, Image.new("L", (w, h), 255)))
    return w, h, bgra.tobytes()


def run_overlay_process(cfg: dict) -> None:
    """Run pure X11 override-redirect pulsing hollow ring + callout card."""
    import select
    from Xlib import X, Xatom, display
    from Xlib.ext import shape

    if not os.environ.get("DISPLAY"):
        os.environ["DISPLAY"] = ":0"

    x = int(cfg["x"])
    y = int(cfg["y"])
    w = int(cfg["width"])
    h = int(cfg["height"])
    label = str(cfg.get("label", "")).strip()
    hint = str(cfg.get("hint", "")).strip()
    hotkey = str(cfg.get("hotkey", "")).strip()
    duration_sec = float(cfg.get("duration_sec", 10.0))

    d = display.Display()
    screen = d.screen()
    root = screen.root
    screen_w = screen.width_in_pixels
    screen_h = screen.height_in_pixels

    border = 4
    margin = 3
    box_x = max(0, x - margin - border)
    box_y = max(0, y - margin - border)
    box_w = w + (margin + border) * 2
    box_h = h + (margin + border) * 2

    # --- 1. Hollow click-through highlight ring ---
    ring = root.create_window(
        box_x,
        box_y,
        box_w,
        box_h,
        0,
        screen.root_depth,
        X.InputOutput,
        X.CopyFromParent,
        background_pixel=0xFF6B00,
        override_redirect=True,
        event_mask=X.ExposureMask,
    )
    try:
        wm_type = d.intern_atom("_NET_WM_WINDOW_TYPE")
        tooltip_type = d.intern_atom("_NET_WM_WINDOW_TYPE_TOOLTIP")
        ring.change_property(wm_type, Xatom.ATOM, 32, [tooltip_type])
    except Exception:
        pass

    hollow_rects = [
        (0, 0, box_w, border),
        (0, box_h - border, box_w, border),
        (0, border, border, max(1, box_h - 2 * border)),
        (box_w - border, border, border, max(1, box_h - 2 * border)),
    ]
    ring.shape_rectangles(shape.SO.Set, shape.SK.Bounding, 0, 0, 0, hollow_rects)
    ring.shape_rectangles(shape.SO.Set, shape.SK.Input, 0, 0, 0, [])
    ring_gc = ring.create_gc(foreground=0xFF6B00)
    ring.map()

    # --- 2. Optional callout card ---
    callout = None
    callout_gc = None
    callout_w = 0
    callout_h = 0
    callout_bytes = b""
    if label or hint or hotkey:
        callout_w, callout_h, callout_bytes = _render_callout_bgrx(label, hotkey, hint)
        cx = box_x + box_w // 2 - callout_w // 2
        cx = max(8, min(cx, screen_w - callout_w - 8))
        cy = box_y + box_h + 8
        if cy + callout_h > screen_h - 8:
            cy = max(8, box_y - callout_h - 8)

        callout = root.create_window(
            cx,
            cy,
            callout_w,
            callout_h,
            0,
            screen.root_depth,
            X.InputOutput,
            X.CopyFromParent,
            background_pixel=0x1A1D24,
            override_redirect=True,
            event_mask=X.ExposureMask | X.ButtonPressMask,
        )
        try:
            callout.change_property(wm_type, Xatom.ATOM, 32, [tooltip_type])
        except Exception:
            pass
        callout_gc = callout.create_gc()
        callout.map()

    def draw_callout() -> None:
        if callout is None or callout_gc is None:
            return
        callout.put_image(
            callout_gc,
            0,
            0,
            callout_w,
            callout_h,
            X.ZPixmap,
            screen.root_depth,
            0,
            callout_bytes,
        )

    def draw_ring(phase: float) -> None:
        t = 0.5 + 0.5 * math.sin(phase)
        r_c = 255
        g_c = int(85 + t * 135)
        b_c = int(0 + t * 20)
        pixel = (r_c << 16) | (g_c << 8) | b_c
        ring_gc.change(foreground=pixel)
        ring.fill_rectangle(ring_gc, 0, 0, box_w, box_h)

    running = [True]

    def handle_sig(*_args) -> None:
        running[0] = False

    signal.signal(signal.SIGTERM, handle_sig)
    signal.signal(signal.SIGINT, handle_sig)

    d.sync()
    draw_ring(0.0)
    draw_callout()
    d.flush()

    start_ts = time.monotonic()
    phase = 0.0
    prev_pressed = False
    xfd = d.fileno()

    try:
        while running[0]:
            elapsed = time.monotonic() - start_ts
            if elapsed >= duration_sec:
                break

            # Drain any X11 events (expose, click on callout to dismiss)
            while d.pending_events() > 0:
                ev = d.next_event()
                if ev.type == X.Expose:
                    if ev.window == ring:
                        draw_ring(phase)
                    elif callout is not None and ev.window == callout:
                        draw_callout()
                elif ev.type == X.ButtonPress:
                    if callout is not None and ev.window == callout:
                        running[0] = False
                        break

            if not running[0]:
                break

            # Animate pulsing ring
            phase += 0.35
            draw_ring(phase)
            d.flush()

            # Auto-dismiss when the user clicks the highlighted button (after 0.35s grace)
            if elapsed > 0.35:
                try:
                    ptr = root.query_pointer()
                    pressed = bool(ptr.mask & X.Button1Mask)
                    if pressed and not prev_pressed:
                        px, py = ptr.root_x, ptr.root_y
                        if (x - 8) <= px <= (x + w + 8) and (y - 8) <= py <= (y + h + 8):
                            time.sleep(0.12)
                            break
                    prev_pressed = pressed
                except Exception:
                    pass

            select.select([xfd], [], [], 0.06)
    finally:
        try:
            if callout is not None:
                callout.destroy()
            ring.destroy()
            d.sync()
        except Exception:
            pass
        try:
            d.close()
        except Exception:
            pass
