"""``motion-audit clip.bvh``: audit clips from the command line."""
from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import replace

from .audit import audit
from .loaders import load
from .thresholds import DEFAULT


def _vec(s: str) -> list[float]:
    v = [float(x) for x in s.split(",")]
    if len(v) != 3:
        raise argparse.ArgumentTypeError("expected x,y,z")
    return v


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="motion-audit", description="Numeric quality checks for animation clips.")
    ap.add_argument("files", nargs="+", help=".bvh, .gltf or .glb files")
    ap.add_argument("--animation", help="glTF: animation name or index (default: the first)")
    ap.add_argument("--fps", type=float, default=30.0, help="glTF: sampling rate (default 30)")
    ap.add_argument("--scale", type=float, help="BVH: file units to metres (default: guess cm or m)")
    ap.add_argument("--skeleton", default="auto", help="auto, mixamo, ual or roles (default auto)")
    ap.add_argument("--loop", action="store_true", help="the clip is a loop (last frame repeats the first)")
    ap.add_argument("--open-loop", action="store_true",
                    help="the clip is a loop whose last frame does not repeat the first")
    ap.add_argument("--root-velocity", type=_vec, metavar="X,Y,Z",
                    help="in-place clip: velocity (m/s) the game moves the character at")
    ap.add_argument("--expect-speed", type=float, help="speed (m/s) the game moves the character at (speed_match gate)")
    ap.add_argument("--contact-height", type=float, default=DEFAULT.contact_height_m,
                    help=f"planted-foot height tolerance in m (default {DEFAULT.contact_height_m})")
    ap.add_argument("--details", action="store_true", help="print per-check details")
    ap.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    a = ap.parse_args(argv)

    th = replace(DEFAULT, contact_height_m=a.contact_height)
    ok = True
    reports = []
    for f in a.files:
        kw: dict[str, object] = {"skeleton": a.skeleton, "loop": a.loop or a.open_loop, "loop_closed": not a.open_loop}
        if a.root_velocity is not None:
            kw["root_velocity"] = a.root_velocity
        if f.lower().endswith(".bvh"):
            if a.scale is not None:
                kw["scale"] = a.scale
        else:
            kw["fps"] = a.fps
            if a.animation is not None:
                kw["animation"] = int(a.animation) if a.animation.isdigit() else a.animation
        clip = load(f, **kw)
        rep = audit(clip, th, expected_speed=a.expect_speed)
        ok = ok and rep.passed
        reports.append(rep)
    if a.json:
        print(json.dumps([r.to_dict() for r in reports], default=float, indent=1))
    else:
        print("\n".join(r.to_markdown(details=a.details) for r in reports))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
