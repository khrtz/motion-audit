from __future__ import annotations

import numpy as np

from motion_audit import Clip


def write_flat_bvh(clip: Clip, path: str, unit: float = 100.0) -> None:
    """Write a clip as a BVH whose joints all hang off the root and carry only position
    channels (so the world positions come back exactly). ``unit``: file units per metre."""
    p = np.asarray(clip.positions) * unit
    root = p[:, 0]
    lines = ["HIERARCHY", f"ROOT {clip.joint_names[0]}", "{", "  OFFSET 0 0 0",
             "  CHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation"]
    for n in clip.joint_names[1:]:
        lines += [f"  JOINT {n}", "  {", "    OFFSET 0 0 0", "    CHANNELS 3 Xposition Yposition Zposition",
                  "    End Site", "    {", "      OFFSET 0 1 0", "    }", "  }"]
    lines += ["}", "MOTION", f"Frames: {len(p)}", f"Frame Time: {1.0 / clip.fps:.10f}"]
    for f in range(len(p)):
        vals = list(root[f]) + [0.0, 0.0, 0.0]
        for j in range(1, p.shape[1]):
            vals += list(p[f, j] - root[f])
        lines.append(" ".join(f"{v:.6f}" for v in vals))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
