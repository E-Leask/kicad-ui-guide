"""Standalone subprocess entry point for rendering the X11 highlight overlay."""

import json
import sys

from .overlay import run_overlay_process


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(2)
    cfg = json.loads(sys.argv[1])
    run_overlay_process(cfg)


if __name__ == "__main__":
    main()
